"""
title: Agenda (CalDAV)
author: Stack Universelle AI
version: 1.0.0
description: Lit l'agenda de l'utilisateur, trouve des creneaux libres et cree des rendez-vous, sur tout agenda CalDAV (Nextcloud, iCloud, Fastmail, Infomaniak, SOGo, Zimbra, Radicale). Chaque utilisateur branche SON agenda dans les reglages de l'outil. Aucune creation sans confirmation explicite.
requirements: httpx, pydantic
"""

# Google Agenda et Outlook n'acceptent plus de mot de passe en CalDAV (OAuth obligatoire) : pour eux, passer par
# n8n (noeuds Google Calendar / Outlook). iCloud : mot de passe pour application (appleid.apple.com).
# Les identifiants sont dans les reglages PERSONNELS de l'outil (UserValves) : chacun ne voit que son agenda.
# Aucune bibliotheque CalDAV : requetes WebDAV (PROPFIND, REPORT, PUT) et iCalendar ecrits a la main, l'expansion
# des evenements recurrents est demandee au serveur (<C:expand>).

import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urljoin
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel, Field

NS = {"d": "DAV:", "c": "urn:ietf:params:xml:ns:caldav"}
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


# ---------------------------------------------------------------- iCalendar (testable sans serveur)
def _deplier(ics: str) -> list:
    """Lignes iCalendar depliees (RFC 5545 3.1 : une ligne qui commence par un espace continue la precedente)."""
    lignes = []
    for l in ics.replace("\r\n", "\n").split("\n"):
        if l[:1] in (" ", "\t") and lignes:
            lignes[-1] += l[1:]
        else:
            lignes.append(l)
    return lignes


def _echapper(t: str) -> str:
    return (t or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _desechapper(t: str) -> str:
    return re.sub(r"\\([\\;,nN])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), t or "")


def lire_date_ics(valeur: str, params: str, tz: ZoneInfo):
    """DTSTART/DTEND -> (datetime local, journee_entiere)."""
    valeur = valeur.strip()
    if "VALUE=DATE" in params.upper() or re.fullmatch(r"\d{8}", valeur):
        d = datetime.strptime(valeur[:8], "%Y%m%d")
        return d.replace(tzinfo=tz), True
    m = re.search(r"TZID=([^;:]+)", params)
    dt = datetime.strptime(valeur.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
    if valeur.endswith("Z"):
        return dt.replace(tzinfo=timezone.utc).astimezone(tz), False
    try:
        zone = ZoneInfo(m.group(1).strip('"')) if m else tz
    except Exception:
        zone = tz
    return dt.replace(tzinfo=zone).astimezone(tz), False


def _duree_ics(v: str) -> timedelta:
    m = re.fullmatch(r"([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", v.strip())
    if not m:
        return timedelta(0)
    s, w, d, h, mi, se = m.groups()
    td = timedelta(weeks=int(w or 0), days=int(d or 0), hours=int(h or 0), minutes=int(mi or 0), seconds=int(se or 0))
    return -td if s == "-" else td


def evenements_ics(ics: str, tz: ZoneInfo) -> list:
    """[{uid, titre, debut, fin, journee, lieu, description}] des VEVENT d'un texte iCalendar."""
    res, courant = [], None
    for l in _deplier(ics):
        if l == "BEGIN:VEVENT":
            courant = {}
        elif l == "END:VEVENT" and courant is not None:
            if "debut" in courant:
                if "fin" not in courant:
                    courant["fin"] = courant["debut"] + (courant.pop("_duree", None) or (timedelta(days=1) if courant.get("journee") else timedelta(0)))
                courant.pop("_duree", None)
                res.append(courant)
            courant = None
        elif courant is not None and ":" in l:
            nom_params, valeur = l.split(":", 1)
            nom, _, params = nom_params.partition(";")
            nom = nom.upper()
            if nom == "UID":
                courant["uid"] = valeur
            elif nom == "SUMMARY":
                courant["titre"] = _desechapper(valeur)
            elif nom == "LOCATION":
                courant["lieu"] = _desechapper(valeur)
            elif nom == "DESCRIPTION":
                courant["description"] = _desechapper(valeur)[:300]
            elif nom == "DTSTART":
                courant["debut"], courant["journee"] = lire_date_ics(valeur, params, tz)
            elif nom == "DTEND":
                courant["fin"], _ = lire_date_ics(valeur, params, tz)
            elif nom == "DURATION":
                courant["_duree"] = _duree_ics(valeur)
            elif nom == "STATUS" and valeur.upper() == "CANCELLED":
                courant["annule"] = True
    return [e for e in res if not e.get("annule")]


def ics_evenement(uid: str, titre: str, debut: datetime, fin: datetime, lieu: str = "", description: str = "") -> str:
    utc = lambda d: d.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Stack Universelle//Agenda//FR", "CALSCALE:GREGORIAN",
              "BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + utc(datetime.now(timezone.utc)),
              "DTSTART:" + utc(debut), "DTEND:" + utc(fin), "SUMMARY:" + _echapper(titre)]
    if lieu:
        lignes.append("LOCATION:" + _echapper(lieu))
    if description:
        lignes.append("DESCRIPTION:" + _echapper(description))
    lignes += ["END:VEVENT", "END:VCALENDAR", ""]
    return "\r\n".join(lignes)


def creneaux_libres(occupes: list, jour_debut: date, jours: int, duree: timedelta, h_debut: str, h_fin: str,
                    tz: ZoneInfo, pas_minutes: int = 30, maintenant: Optional[datetime] = None, max_creneaux: int = 12,
                    week_end: bool = False) -> list:
    """Creneaux [(debut, fin)] de la duree voulue, dans les heures ouvrees, hors evenements occupes."""
    maintenant = maintenant or datetime.now(tz)
    hd, hf = [datetime.strptime(h, "%H:%M").time() for h in (h_debut, h_fin)]
    res = []
    for i in range(jours):
        j = jour_debut + timedelta(days=i)
        if j.weekday() >= 5 and not week_end:
            continue
        t, fin_j = datetime.combine(j, hd, tz), datetime.combine(j, hf, tz)
        if t < maintenant:  # pas de creneau dans le passe : prochain pas a partir de maintenant
            ecart = (maintenant - t).total_seconds() / 60
            t += timedelta(minutes=pas_minutes * -(-ecart // pas_minutes))
        while t + duree <= fin_j:
            conflit = next((e for e in occupes if e["debut"] < t + duree and e["fin"] > t), None)
            if conflit:
                t = max(t + timedelta(minutes=pas_minutes), conflit["fin"])
                reste = (t - datetime.combine(j, hd, tz)).total_seconds() / 60 % pas_minutes
                if reste:
                    t += timedelta(minutes=pas_minutes - reste)
                continue
            res.append((t, t + duree))
            if len(res) >= max_creneaux:
                return res
            t += duree
    return res


def lire_quand(texte: str, tz: ZoneInfo) -> Optional[datetime]:
    """« 2026-12-15 14:30 », « 2026-12-15T14:30 », « 15/12/2026 14h30 », « 15/12 14:30 » -> datetime local."""
    t = (texte or "").strip().lower().replace("h", ":")
    for f in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(t.rstrip(":") if f.endswith("%M") and t.endswith(":") else t, f).replace(tzinfo=tz)
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2})?", t)
    if m:
        auj = datetime.now(tz)
        d = datetime(auj.year, int(m.group(2)), int(m.group(1)), int(m.group(3)), int(m.group(4) or 0), tzinfo=tz)
        return d if d.date() >= auj.date() else d.replace(year=auj.year + 1)
    return None


def _fmt(d: datetime, journee: bool = False) -> str:
    base = "%s %02d/%02d" % (JOURS[d.weekday()], d.day, d.month)
    return base if journee else base + " %02dh%02d" % (d.hour, d.minute)


# ---------------------------------------------------------------- CalDAV
class Calendrier:
    def __init__(self, url: str, utilisateur: str, mot_de_passe: str, delai: float = 20.0):
        self.url, self.auth, self.delai = url.rstrip("/") + "/", (utilisateur, mot_de_passe), delai

    async def _req(self, c, methode, url, corps="", profondeur="0", entetes=None):
        h = {"Content-Type": "application/xml; charset=utf-8", "Depth": profondeur}
        h.update(entetes or {})
        return await c.request(methode, url, content=corps.encode("utf-8"), headers=h)

    async def trouver(self, c) -> str:
        """URL de la collection d'agenda : l'URL donnee si c'est un agenda, sinon le premier agenda de l'utilisateur."""
        corps = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop>'
                 '<d:resourcetype/><d:current-user-principal/><c:calendar-home-set/></d:prop></d:propfind>')
        r = await self._req(c, "PROPFIND", self.url, corps)
        if r.status_code in (401, 403):
            raise PermissionError("identifiant ou mot de passe refuse par le serveur d'agenda")
        if r.status_code >= 400:
            raise ValueError("le serveur d'agenda repond %d a %s" % (r.status_code, self.url))
        x = ET.fromstring(r.content)
        if x.find(".//d:resourcetype/c:calendar", NS) is not None:
            return self.url
        maison = x.find(".//c:calendar-home-set/d:href", NS)
        if maison is None:
            principal = x.find(".//d:current-user-principal/d:href", NS)
            if principal is None:
                raise ValueError("aucun agenda trouve a cette adresse : donne l'adresse complete de l'agenda")
            r = await self._req(c, "PROPFIND", urljoin(self.url, principal.text), corps)
            maison = ET.fromstring(r.content).find(".//c:calendar-home-set/d:href", NS)
            if maison is None:
                raise ValueError("dossier des agendas introuvable")
        base = urljoin(self.url, maison.text)
        r = await self._req(c, "PROPFIND", base, corps, profondeur="1")
        for rep in ET.fromstring(r.content).findall("d:response", NS):
            if rep.find(".//d:resourcetype/c:calendar", NS) is not None:
                return urljoin(base, rep.find("d:href", NS).text)
        raise ValueError("aucun agenda dans ce compte")

    async def evenements(self, debut: datetime, fin: datetime, tz: ZoneInfo) -> list:
        utc = lambda d: d.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        corps = ('<?xml version="1.0"?><c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                 '<d:prop><c:calendar-data><c:expand start="%s" end="%s"/></c:calendar-data></d:prop>'
                 '<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT">'
                 '<c:time-range start="%s" end="%s"/></c:comp-filter></c:comp-filter></c:filter></c:calendar-query>'
                 % (utc(debut), utc(fin), utc(debut), utc(fin)))
        async with httpx.AsyncClient(auth=self.auth, timeout=self.delai, follow_redirects=True) as c:
            url = await self.trouver(c)
            r = await self._req(c, "REPORT", url, corps, profondeur="1")
            if r.status_code >= 400:
                raise ValueError("lecture de l'agenda refusee (%d)" % r.status_code)
        evs = []
        for d in ET.fromstring(r.content).findall(".//c:calendar-data", NS):
            evs += evenements_ics(d.text or "", tz)
        evs = [e for e in evs if e["fin"] > debut and e["debut"] < fin]
        return sorted(evs, key=lambda e: e["debut"])

    async def creer(self, ics: str, uid: str) -> str:
        async with httpx.AsyncClient(auth=self.auth, timeout=self.delai, follow_redirects=True) as c:
            url = await self.trouver(c) + uid + ".ics"
            r = await c.put(url, content=ics.encode("utf-8"),
                            headers={"Content-Type": "text/calendar; charset=utf-8", "If-None-Match": "*"})
            if r.status_code not in (200, 201, 204):
                raise ValueError("creation refusee par le serveur d'agenda (%d)" % r.status_code)
            return url


class Tools:
    class Valves(BaseModel):
        FUSEAU: str = Field(default="Europe/Paris", description="Fuseau horaire des dates affichees et saisies")
        HEURES_OUVREES: str = Field(default="09:00-18:00", description="Plage des creneaux proposes")
        DELAI: float = Field(default=20.0, description="Delai maximal d'une requete au serveur d'agenda (secondes)")

    class UserValves(BaseModel):
        CALDAV_URL: str = Field(default="", description="Adresse CalDAV de votre agenda (ex. https://cloud.exemple.fr/remote.php/dav/calendars/moi/personal/)")
        CALDAV_UTILISATEUR: str = Field(default="", description="Identifiant de connexion a l'agenda")
        CALDAV_MOT_DE_PASSE: str = Field(default="", description="Mot de passe (de preference un mot de passe d'application)",
                                         json_schema_extra={"input": {"type": "password"}})

    def __init__(self):
        self.valves = self.Valves()

    def _tz(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.valves.FUSEAU)
        except Exception:
            return ZoneInfo("Europe/Paris")

    def _calendrier(self, user: Optional[dict]):
        uv = (user or {}).get("valves")
        get = (lambda k: getattr(uv, k, "")) if uv is not None and not isinstance(uv, dict) else (lambda k: (uv or {}).get(k, ""))
        url, ident, mdp = (get("CALDAV_URL") or "").strip(), get("CALDAV_UTILISATEUR") or "", get("CALDAV_MOT_DE_PASSE") or ""
        if not url:
            return None
        if not url.startswith(("https://", "http://")):
            raise ValueError("l'adresse de l'agenda doit commencer par https://")
        return Calendrier(url, ident, mdp, self.valves.DELAI)

    NON_CONFIGURE = ("Ton agenda n'est pas encore branche. Dis a l'utilisateur : menu Outils (icone en bas de la zone de "
                     "saisie) > Agenda > roue dentee, puis renseigner l'adresse CalDAV, l'identifiant et un mot de passe "
                     "d'application (Nextcloud, iCloud, Fastmail, Infomaniak...). Google Agenda et Outlook ne "
                     "fonctionnent pas en CalDAV : il faut passer par une automatisation n8n.")

    async def agenda_evenements(self, debut: str = "", fin: str = "", recherche: str = "", __user__: dict = None) -> str:
        """
        Liste les rendez-vous de l'agenda de l'utilisateur sur une periode (par defaut : aujourd'hui et les 7 jours suivants).

        :param debut: Debut de la periode, « AAAA-MM-JJ » (ou vide pour aujourd'hui).
        :param fin: Fin de la periode, « AAAA-MM-JJ » incluse (ou vide pour debut + 7 jours).
        :param recherche: Mot a chercher dans le titre ou le lieu (ou vide pour tout).
        :return: La liste des rendez-vous, un par ligne.
        """
        try:
            cal = self._calendrier(__user__)
        except ValueError as e:
            return "Agenda mal configure : " + str(e)
        if not cal:
            return self.NON_CONFIGURE
        tz = self._tz()
        d0 = lire_quand(debut, tz) if debut else datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)
        d1 = (lire_quand(fin, tz) + timedelta(days=1)) if fin else (d0 + timedelta(days=8))
        if not d0 or not d1 or d1 <= d0:
            return "Periode invalide : donne les dates au format AAAA-MM-JJ."
        try:
            evs = await cal.evenements(d0, d1, tz)
        except (PermissionError, ValueError) as e:
            return "Agenda inaccessible : " + str(e) + "."
        except httpx.HTTPError as e:
            return "Serveur d'agenda injoignable (" + type(e).__name__ + ")."
        if recherche.strip():
            r = recherche.strip().lower()
            evs = [e for e in evs if r in (e.get("titre") or "").lower() or r in (e.get("lieu") or "").lower()]
        if not evs:
            return "Aucun rendez-vous du %s au %s%s." % (_fmt(d0, True), _fmt(d1 - timedelta(days=1), True),
                                                      (" contenant « %s »" % recherche) if recherche else "")
        lignes = ["- %s%s : %s%s" % (_fmt(e["debut"], e.get("journee")),
                                     "" if e.get("journee") else "-%02dh%02d" % (e["fin"].hour, e["fin"].minute),
                                     e.get("titre") or "(sans titre)", (" — " + e["lieu"]) if e.get("lieu") else "")
                  for e in evs[:60]]
        return "%d rendez-vous du %s au %s :\n%s" % (len(evs), _fmt(d0, True), _fmt(d1 - timedelta(days=1), True), "\n".join(lignes))

    async def agenda_creneaux_libres(self, duree_minutes: int = 60, a_partir_du: str = "", jours: int = 5,
                                     heures: str = "", __user__: dict = None) -> str:
        """
        Trouve les creneaux LIBRES de l'agenda de l'utilisateur pour un rendez-vous (jours ouvres, heures de bureau).

        :param duree_minutes: Duree du rendez-vous en minutes (defaut 60).
        :param a_partir_du: Premier jour a examiner, « AAAA-MM-JJ » (ou vide pour aujourd'hui).
        :param jours: Nombre de jours a examiner (defaut 5, maximum 30).
        :param heures: Plage horaire « HH:MM-HH:MM » (ou vide pour les heures ouvrees reglees, 09:00-18:00).
        :return: Les creneaux libres, du plus proche au plus lointain.
        """
        try:
            cal = self._calendrier(__user__)
        except ValueError as e:
            return "Agenda mal configure : " + str(e)
        if not cal:
            return self.NON_CONFIGURE
        tz = self._tz()
        jours = max(1, min(int(jours or 5), 30))
        duree = timedelta(minutes=max(5, min(int(duree_minutes or 60), 600)))
        plage = (heures or self.valves.HEURES_OUVREES).strip()
        if not re.fullmatch(r"\d{1,2}:\d{2}-\d{1,2}:\d{2}", plage):
            return "Plage horaire invalide : format HH:MM-HH:MM."
        h_debut, h_fin = plage.split("-")
        d0 = (lire_quand(a_partir_du, tz) if a_partir_du else datetime.now(tz)).replace(hour=0, minute=0, second=0, microsecond=0)
        try:
            occupes = await cal.evenements(d0, d0 + timedelta(days=jours), tz)
        except (PermissionError, ValueError) as e:
            return "Agenda inaccessible : " + str(e) + "."
        except httpx.HTTPError as e:
            return "Serveur d'agenda injoignable (" + type(e).__name__ + ")."
        libres = creneaux_libres(occupes, d0.date(), jours, duree, h_debut, h_fin, tz)
        if not libres:
            return "Aucun creneau libre de %d min sur ces %d jours (%s)." % (duree.seconds // 60, jours, plage)
        return "Creneaux libres de %d min :\n%s\nPropose-en 2 ou 3 a l'utilisateur ; ne cree rien sans son accord." % (
            duree.seconds // 60, "\n".join("- %s-%02dh%02d" % (_fmt(a), b.hour, b.minute) for a, b in libres))

    async def agenda_creer_rendez_vous(self, titre: str, debut: str, duree_minutes: int = 60, lieu: str = "",
                                       description: str = "", confirme: bool = False, __user__: dict = None,
                                       __event_call__=None) -> str:
        """
        Cree un rendez-vous dans l'agenda de l'utilisateur. Demande TOUJOURS son accord avant : une fenetre de
        confirmation s'ouvre ; sans elle, appelle d'abord avec confirme=false, montre le recapitulatif, et ne
        rappelle avec confirme=true qu'apres un « oui » explicite de l'utilisateur.

        :param titre: Titre du rendez-vous (ex. « Rendez-vous Durand SARL »).
        :param debut: Date et heure de debut, « AAAA-MM-JJ HH:MM » (heure de Paris).
        :param duree_minutes: Duree en minutes (defaut 60).
        :param lieu: Lieu ou lien de visio (ou vide).
        :param description: Notes (ou vide).
        :param confirme: true seulement apres l'accord explicite de l'utilisateur.
        :return: Le recapitulatif a faire valider, ou la confirmation de creation.
        """
        try:
            cal = self._calendrier(__user__)
        except ValueError as e:
            return "Agenda mal configure : " + str(e)
        if not cal:
            return self.NON_CONFIGURE
        tz = self._tz()
        d0 = lire_quand(debut, tz)
        if not d0 or len((debut or "").strip()) <= 10:
            return "Date de debut invalide : format « AAAA-MM-JJ HH:MM »."
        if not (titre or "").strip():
            return "Donne un titre au rendez-vous."
        d1 = d0 + timedelta(minutes=max(5, min(int(duree_minutes or 60), 1440)))
        recap = "« %s », %s-%02dh%02d%s" % (titre.strip(), _fmt(d0), d1.hour, d1.minute, (" — " + lieu) if lieu else "")
        if d0 < datetime.now(tz) - timedelta(minutes=5):
            return "Ce creneau est dans le passe (%s) : verifie la date avec l'utilisateur." % recap
        if __event_call__ is not None:
            try:
                rep = await __event_call__({"type": "confirmation", "data": {
                    "title": "Ajouter a votre agenda ?", "message": recap}})
            except Exception:
                rep = None
            if rep is None and not confirme:
                return "A confirmer par l'utilisateur : " + recap + ". Demande-lui son accord, puis rappelle avec confirme=true."
            if rep is not None:
                confirme = rep is True or (isinstance(rep, dict) and rep.get("value") is True)
                if not confirme:
                    return "L'utilisateur a refuse : rien n'a ete cree. Demande-lui ce qu'il faut changer."
        if not confirme:
            return "A confirmer par l'utilisateur : " + recap + ". Demande-lui son accord, puis rappelle avec confirme=true."
        try:
            occupes = await cal.evenements(d0, d1, tz)
            uid = str(uuid.uuid4())
            await cal.creer(ics_evenement(uid, titre.strip(), d0, d1, lieu, description), uid)
        except (PermissionError, ValueError) as e:
            return "Rendez-vous non cree : " + str(e) + "."
        except httpx.HTTPError as e:
            return "Serveur d'agenda injoignable (" + type(e).__name__ + ") : rendez-vous non cree."
        conflits = ", ".join("« %s » (%s)" % (e.get("titre") or "sans titre", _fmt(e["debut"], e.get("journee"))) for e in occupes)
        return "Rendez-vous cree dans l'agenda : %s.%s" % (recap, (" Attention, il chevauche : " + conflits + ".") if conflits else "")
