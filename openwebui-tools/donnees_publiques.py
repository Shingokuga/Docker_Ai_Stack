"""
title: Données publiques (calculs, entreprises, risques)
author: Stack Universelle AI
version: 1.2.0
description: Complète l'outil data.gouv.fr (MCP) : code commune officiel, comptage et classement sur tout un fichier, lecture avec plusieurs filtres, prix de l'immobilier dans une rue, dossier d'une adresse (risques et ventes autour), entreprises d'une commune par code d'activité (sans celles qui refusent la prospection), fiche d'entreprise par SIREN avec ses annonces BODACC, risques d'une commune (Géorisques). Services publics sans clé.
requirements: httpx, pydantic
"""

import json
import math
import re
import time
from typing import Optional
from urllib.parse import quote

import httpx
from pydantic import BaseModel, Field

# Code officiel géographique (INSEE) : « Liste des communes, arrondissements municipaux, communes déléguées et
# communes associées au 01/01/2026 » (jeu 58c984b088ee386cdb1261f3). À mettre à jour au millésime suivant.
COG_COMMUNES = "c5800591-813b-4ce2-9a3f-739a9c5d9558"
# Demandes de valeurs foncières géolocalisées (data.gouv.fr d'après DGFiP, jeu 5cc1b94a634f4165e96436c1) :
# fichier unique sur 5 ans (juillet 2021 - juin 2026). À remplacer à la publication suivante.
DVF_5ANS = "d7933994-2c66-4131-a4da-cf7cd18040a4"
DVF_PERIODE = "juillet 2021 à juin 2026"
# Statistiques DVF (jeu 64998de5926530ebcecc7b15), fichier « totales » : médianes par commune.
DVF_STATS = "851d342f-9c96-41c1-924a-11a7a7aae8a6"
# Paris, Lyon, Marseille : DVF est codé par arrondissement.
VILLES_ARRONDISSEMENTS = {"75056": "Paris (75101 à 75120)", "69123": "Lyon (69381 à 69389)", "13055": "Marseille (13201 à 13216)"}
MOTS_VOIE = {"RUE", "AVENUE", "AV", "BOULEVARD", "BD", "PLACE", "PL", "CHEMIN", "CHE", "IMPASSE", "IMP", "ALLEE", "ALL",
             "QUAI", "QUA", "ROUTE", "RTE", "COURS", "CRS", "PROMENADE", "PROM", "SQUARE", "SQ", "PASSAGE", "PAS", "RES",
             "RESIDENCE", "LOTISSEMENT", "LOT", "DE", "DU", "DES", "LA", "LE", "LES", "L", "D", "ET", "AUX", "AU"}
ABREV_VOIE = {"RUE": "RUE", "AVENUE": "AV", "AV": "AV", "BOULEVARD": "BD", "BD": "BD", "PLACE": "PL", "PL": "PL",
              "CHEMIN": "CHE", "CHE": "CHE", "IMPASSE": "IMP", "IMP": "IMP", "ALLEE": "ALL", "ALL": "ALL", "QUAI": "QUAI",
              "ROUTE": "RTE", "RTE": "RTE", "COURS": "CRS", "CRS": "CRS"}


def mots_voie(texte):
    """« Rue de l'Église » -> ['RUE', 'DE', 'L', 'EGLISE'] (majuscules, sans accents, SAINT -> ST)."""
    import unicodedata
    t = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().upper()
    mots = re.findall(r"[A-Z0-9]+", t)
    return [{"SAINT": "ST", "SAINTE": "STE"}.get(m, m) for m in mots]


def mediane(valeurs):
    v = sorted(valeurs)
    n = len(v)
    if not n:
        return None
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def quartile(valeurs, q):
    v = sorted(valeurs)
    if not v:
        return None
    i = (len(v) - 1) * q
    b = int(i)
    return v[b] + (v[min(b + 1, len(v) - 1)] - v[b]) * (i - b)


TYPES_COMMUNE = {"COM": "commune", "ARM": "arrondissement municipal", "COMD": "commune déléguée", "COMA": "commune associée"}

# Opérateurs de filtre (texte « colonne opérateur valeur ») -> suffixe de l'API tabulaire de data.gouv.fr.
# Les bornes >= et <= sont incluses (greater/less), > et < exclues.
OPERATEURS = [(">=", "greater"), ("<=", "less"), ("!=", "differs"), (">", "strictly_greater"), ("<", "strictly_less"),
              ("~", "contains"), ("=", "exact")]

_CACHE: dict = {}
_CACHE_DUREE = 1800


def lire_filtres(texte):
    """« code_commune = 35238 ; type_local = Maison ; date_mutation >= 2025-01-01 ; type_local dans Maison,Appartement »
    -> [(colonne, operateur_api, valeur)]. Lève ValueError sur un morceau illisible."""
    sortie = []
    for morceau in [m.strip() for m in re.split(r"[;\n]", texte or "") if m.strip()]:
        # Les noms de colonnes peuvent contenir espaces et accents (« Code INSEE de la commune »).
        # l'operateur est le PREMIER symbole du morceau (a position egale, le plus long : « >= » avant « > »)
        trouves = [(morceau.find(sym), -len(sym), sym, op) for sym, op in OPERATEURS if morceau.find(sym) > 0]
        m = re.search(r"\s(dans|in)\s", morceau, re.I)
        if m and (not trouves or m.start() < min(trouves)[0]):
            col, val = morceau[:m.start()].strip(), morceau[m.end():].strip()
            if not col or not val:
                raise ValueError(morceau)
            sortie.append((col, "in", ",".join(v.strip() for v in val.split(","))))
            continue
        if not trouves:
            raise ValueError(morceau)
        pos, _, sym, op = min(trouves)
        col, val = morceau[:pos].strip(), morceau[pos + len(sym):].strip().strip("\"'")
        if not col or not val:
            raise ValueError(morceau)
        sortie.append((col, op, val))
    return sortie


def parametres_filtres(filtres):
    return {"%s__%s" % (c, op): v for c, op, v in filtres}


def format_nombre(x):
    """12345.678 -> « 12 345,68 » (écriture française)."""
    if isinstance(x, float):
        x = round(x, 2)
        if x == int(x):
            x = int(x)
        else:
            return "{:,.2f}".format(x).replace(",", " ").replace(".", ",")
    if isinstance(x, int):
        return "{:,}".format(x).replace(",", " ")
    return str(x)


def distance_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def analyser_ventes(lignes, type_bien=""):
    """Lignes DVF -> (nombre de ventes, ventes retenues pour le prix au m², ventes écartées par motif).
    Une vente (id_mutation) occupe une ligne par local ; on ne garde que celles d'un seul logement."""
    ventes = {}
    for l in lignes:
        ventes.setdefault(l.get("id_mutation"), []).append(l)
    retenues, ecartees = [], {"sans logement (terrain, local, dépendance seule)": 0, "plusieurs logements vendus ensemble": 0,
                              "pas une vente": 0, "prix ou surface manquant": 0, "prix au m² hors norme": 0}
    for ls in ventes.values():
        nature = ls[0].get("nature_mutation") or ""
        logements = [l for l in ls if l.get("type_local") in ("Appartement", "Maison")]
        if not nature.startswith("Vente"):
            ecartees["pas une vente"] += 1
            continue
        if not logements:
            ecartees["sans logement (terrain, local, dépendance seule)"] += 1
            continue
        if len(logements) > 1:
            ecartees["plusieurs logements vendus ensemble"] += 1
            continue
        lg = logements[0]
        prix, surf = ls[0].get("valeur_fonciere"), lg.get("surface_reelle_bati")
        if not prix or not surf:
            ecartees["prix ou surface manquant"] += 1
            continue
        m2 = prix / surf
        if not 300 <= m2 <= 30000:
            ecartees["prix au m² hors norme"] += 1
            continue
        retenues.append({"date": ls[0].get("date_mutation") or "", "type": lg["type_local"], "prix": prix, "surface": surf,
                         "m2": m2, "pieces": lg.get("nombre_pieces_principales"), "vefa": "futur" in nature,
                         "voie": lg.get("adresse_nom_voie") or "",
                         "numero": "%s%s" % (lg.get("adresse_numero") or "", (" " + lg["adresse_suffixe"]) if lg.get("adresse_suffixe") else "")})
    tv = (type_bien or "").strip().capitalize()
    if tv in ("Appartement", "Maison"):
        retenues = [r for r in retenues if r["type"] == tv]
    return len(ventes), retenues, ecartees


def bloc_ventes(retenues, ecartees, st, nombre, avec_voie):
    out = []
    ecart_txt = ", ".join("%d %s" % (n, k) for k, n in ecartees.items() if n)
    if ecart_txt:
        out.append("Écartées : %s." % ecart_txt)
    for t in ("Appartement", "Maison"):
        rs = [r for r in retenues if r["type"] == t]
        if not rs:
            continue
        m2s = [r["m2"] for r in rs]
        out.append("\n**%s** : %d vente%s ; médiane %s €/m²%s ; prix médian %s € ; surface médiane %s m²." % (
            t + "s", len(rs), "s" if len(rs) > 1 else "", format_nombre(round(mediane(m2s))),
            " (la moitié des ventes entre %s et %s €/m²)" % (format_nombre(round(quartile(m2s, .25))), format_nombre(round(quartile(m2s, .75)))) if len(rs) >= 4 else "",
            format_nombre(round(mediane([r["prix"] for r in rs]))), format_nombre(round(mediane([r["surface"] for r in rs])))))
        if len(rs) < 5:
            out.append("Moins de 5 ventes : médiane peu fiable, montre plutôt les ventes une par une.")
        ref = (st or {}).get("med_prix_m2_whole_%s" % t.lower())
        if ref:
            out.append("Repère commune (Statistiques DVF, toutes les ventes de %s de la commune) : médiane %s €/m² sur %s ventes." % (
                "maisons" if t == "Maison" else "appartements", format_nombre(ref), format_nombre(st.get("nb_ventes_whole_%s" % t.lower()) or 0)))
        annees = {}
        for r in rs:
            annees.setdefault(r["date"][:4], []).append(r["m2"])
        if len(annees) > 1:
            out.append("| Année | Ventes | Médiane €/m² |\n|---|---|---|")
            for a in sorted(annees):
                out.append("| %s | %d | %s |" % (a, len(annees[a]), format_nombre(round(mediane(annees[a])))))
    recentes = sorted(retenues, key=lambda r: r["date"], reverse=True)[:max(1, min(20, int(nombre or 10)))]
    if recentes:
        out.append("\nDernières ventes :\n| Date | Adresse | Bien | Pièces | Surface | Prix | €/m² |\n|---|---|---|---|---|---|---|")
        for r in recentes:
            adresse = ("%s %s" % (r["numero"], r["voie"] if avec_voie else "")).strip() or "—"
            out.append("| %s | %s | %s%s | %s | %s m² | %s € | %s |" % (
                "/".join(reversed(r["date"].split("-"))), adresse, r["type"], " (neuf, VEFA)" if r["vefa"] else "",
                r["pieces"] if r["pieces"] is not None else "—", format_nombre(r["surface"]), format_nombre(r["prix"]),
                format_nombre(round(r["m2"]))))
    return out


class Tools:
    class Valves(BaseModel):
        TABULAIRE_URL: str = Field(default="https://tabular-api.data.gouv.fr/api/resources",
                                   description="API tabulaire de data.gouv.fr")
        ENTREPRISES_URL: str = Field(default="https://recherche-entreprises.api.gouv.fr",
                                     description="API Recherche d'entreprises (DINUM, sans clé)")
        GEORISQUES_URL: str = Field(default="https://georisques.gouv.fr/api/v1", description="API Géorisques (sans clé)")
        ADRESSE_URL: str = Field(default="https://api-adresse.data.gouv.fr", description="Base adresse nationale (géocodage, sans clé)")
        BODACC_URL: str = Field(default="https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/annonces-commerciales/records",
                                description="Annonces du BODACC (DILA, sans clé)")
        TIMEOUT: float = Field(default=30.0, description="Délai maximal d'un appel (secondes)")
        PAGES_MAX: int = Field(default=40, description="Pages de 50 lues au plus pour un comptage par catégorie")

    def __init__(self):
        self.valves = self.Valves()

    # ------------------------------------------------------------------ outils internes
    async def _statut(self, emit, texte, fini=False):
        if emit:
            await emit({"type": "status", "data": {"description": texte, "done": fini}})

    async def _get(self, url, params=None):
        # Une valeur None = drapeau sans « = » (l'API tabulaire refuse « colonne__groupby= »)
        morceaux = []
        for k, v in sorted((params or {}).items()):
            morceaux.append(quote(str(k), safe="_-.") if v is None else "%s=%s" % (quote(str(k), safe="_-."), quote(str(v), safe=",-.:")))
        cle = url + "?" + "&".join(morceaux)
        v = _CACHE.get(cle)
        if v and time.time() - v[0] < _CACHE_DUREE:
            return v[1]
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT, follow_redirects=True,
                                     headers={"User-Agent": "stack-universelle-donnees-publiques/1.0"}) as c:
            r = await c.get(cle)
        if r.status_code == 404:
            raise LookupError("introuvable (404)")
        if r.status_code >= 400:
            detail = r.text[:300]
            try:
                j = r.json()
                errs = j.get("errors") or []
                if errs:
                    detail = (errs[0].get("detail") or {}).get("message") if isinstance(errs[0].get("detail"), dict) else str(errs[0])
            except Exception:
                pass
            raise RuntimeError("erreur %s : %s" % (r.status_code, detail))
        j = r.json()
        if len(_CACHE) > 300:
            for k in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:100]:
                _CACHE.pop(k, None)
        _CACHE[cle] = (time.time(), j)
        return j

    def _url_tab(self, resource_id):
        if not re.fullmatch(r"[0-9a-fA-F-]{36}", (resource_id or "").strip()):
            raise ValueError("identifiant de fichier invalide : donne le « resource_id » (36 caractères) lu avec "
                             "datagouv_list_dataset_resources")
        return "%s/%s/data/" % (self.valves.TABULAIRE_URL.rstrip("/"), resource_id.strip())

    # ------------------------------------------------------------------ code commune
    async def code_commune(self, nom: str, departement: str = "", __event_emitter__=None) -> str:
        """
        Donne le code officiel (INSEE) d'une commune, lu dans le Code officiel géographique. À appeler AVANT
        tout filtre ou lien qui utilise un code commune : ne jamais écrire un code de mémoire.
        :param nom: nom de la commune, avec accents (ex. « Bègles », « Valence »)
        :param departement: code du département pour départager des homonymes (ex. « 26 »), facultatif
        :return: code(s) trouvé(s), avec département et type (commune, arrondissement, commune déléguée)
        """
        await self._statut(__event_emitter__, "Code officiel de « %s »" % nom)
        url = self._url_tab(COG_COMMUNES)
        try:
            j = await self._get(url, {"LIBELLE__exact": nom.strip(), "page_size": 50})
            lignes = j.get("data") or []
            if not lignes:
                j = await self._get(url, {"LIBELLE__contains": nom.strip(), "page_size": 50})
                lignes = j.get("data") or []
        except Exception as e:
            return "Lecture du Code officiel géographique impossible (%s). Utilise datagouv_query_resource_data sur le jeu 58c984b088ee386cdb1261f3." % e
        if departement:
            lignes = [l for l in lignes if str(l.get("DEP") or "") == departement.strip()] or lignes
        await self._statut(__event_emitter__, "Code commune lu", True)
        if not lignes:
            return "Aucune commune nommée « %s » dans le Code officiel géographique 2026. Vérifie l'orthographe (accents, tirets)." % nom
        out = ["Code officiel géographique (INSEE, public), communes au 01/01/2026 — %d résultat(s) :" % len(lignes)]
        for l in lignes[:20]:
            parent = (" ; rattachée à la commune %s" % l["COMPARENT"]) if l.get("COMPARENT") else ""
            out.append("- %s : code %s, département %s, %s%s" % (l.get("LIBELLE"), l.get("COM"), l.get("DEP") or "?",
                                                                 TYPES_COMMUNE.get(l.get("TYPECOM"), l.get("TYPECOM")), parent))
        if len(lignes) > 1:
            out.append("Plusieurs lignes : prends celle du bon département. Une commune déléguée fait partie de sa commune "
                       "de rattachement (ce n'est pas une commune voisine).")
        return "\n".join(out)

    # ------------------------------------------------------------------ comptage par catégorie
    async def compter_par_categorie(self, resource_id: str, colonne: str, filtres: str = "", mesure: str = "",
                                    calcul: str = "somme", nombre: int = 20, __event_emitter__=None) -> str:
        """
        Compte (ou additionne) sur TOUT un fichier CSV/XLSX de data.gouv.fr, regroupé par une colonne, et classe
        les catégories de la plus grande à la plus petite. À utiliser pour « les principales », « le classement »,
        « combien par … », au lieu de lire des pages d'exemple.
        :param resource_id: identifiant du fichier (resource_id lu avec datagouv_list_dataset_resources)
        :param colonne: colonne de regroupement, nom exact lu dans un aperçu (ex. « genre_bota »)
        :param filtres: facultatif, « colonne = valeur » séparés par « ; ». Opérateurs : = != > >= < <= ~ (contient), « dans » (liste séparée par des virgules). Ex. « code_commune = 35238 ; date_mutation >= 2025-01-01 »
        :param mesure: facultatif, colonne numérique à additionner ou moyenner au lieu de compter les lignes
        :param calcul: avec mesure : « somme » ou « moyenne »
        :param nombre: nombre de catégories affichées (les autres sont résumées)
        :return: classement complet avec nombres et parts, total et nombre de catégories
        """
        try:
            url = self._url_tab(resource_id)
            params = parametres_filtres(lire_filtres(filtres))
        except ValueError as e:
            return "Filtre ou identifiant illisible : %s. Forme attendue : « colonne = valeur ; colonne >= valeur »." % e
        if mesure:
            op = {"somme": "sum", "moyenne": "avg"}.get((calcul or "somme").strip().lower())
            if not op:
                return "calcul doit valoir « somme » ou « moyenne »."
            cle_val = "%s__%s" % (mesure, op)
        else:
            cle_val = "%s__count" % colonne
        await self._statut(__event_emitter__, "Comptage par « %s » sur tout le fichier" % colonne)
        groupes, page = [], 1
        try:
            while page <= self.valves.PAGES_MAX:
                p = dict(params, page=page, page_size=50)
                p["%s__groupby" % colonne] = None
                p[cle_val] = None
                j = await self._get(url, p)
                lot = j.get("data") or []
                groupes += lot
                if len(lot) < 50 or not (j.get("links") or {}).get("next"):
                    break
                page += 1
            total_lignes = (await self._get(url, dict(params, page_size=1))).get("meta", {}).get("total")
        except Exception as e:
            return ("Comptage impossible (%s). Vérifie le nom exact de la colonne dans un aperçu (page_size=3) ; certains "
                    "fichiers n'acceptent pas le regroupement : compte alors chaque catégorie avec un filtre exact." % e)
        incomplet = page > self.valves.PAGES_MAX
        if not mesure:
            # le compte d'une colonne ignore ses cases vides : on compte la catégorie vide à part
            try:
                vides = (await self._get(url, dict(params, page_size=1, **{"%s__isnull" % colonne: None}))).get("meta", {}).get("total")
            except Exception:
                vides = None
        valeurs = [(g.get(colonne), g.get(cle_val) or 0) for g in groupes if g.get(colonne) not in (None, "")]
        valeurs.sort(key=lambda x: -(x[1] or 0))
        additionnable = not mesure or (calcul or "somme").strip().lower() == "somme"  # une moyenne ne s'additionne pas
        somme = sum(v for _, v in valeurs) if additionnable else None
        await self._statut(__event_emitter__, "Comptage terminé : %d catégories" % len(valeurs), True)
        if not valeurs:
            return "Aucune catégorie : le filtre ne garde aucune ligne, ou la colonne est vide."
        libelle = "nombre de lignes" if not mesure else ("somme de %s" % mesure if additionnable else "moyenne de %s" % mesure)
        out = ["Fichier %s, regroupé par « %s » (%s)%s." % (resource_id, colonne, libelle,
                                                           (", filtres : " + filtres) if filtres else ""),
               "Lignes concernées : %s ; catégories renseignées : %d%s." % (
                   format_nombre(total_lignes) if total_lignes is not None else "?", len(valeurs),
                   ("" if mesure or vides is None else " ; lignes sans valeur dans « %s » : %s" % (colonne, format_nombre(vides))))]
        if incomplet:
            out.append("ATTENTION : plus de %d catégories, classement partiel." % (self.valves.PAGES_MAX * 50))
        out.append("")
        out.append("| Rang | %s | %s | Part |" % (colonne, "Nombre" if not mesure else libelle.capitalize()))
        out.append("|---|---|---|---|")
        for i, (cat, v) in enumerate(valeurs[:max(1, nombre)], 1):
            part = ("%.1f %%" % (100.0 * v / somme)).replace(".", ",") if somme else "—"
            out.append("| %d | %s | %s | %s |" % (i, cat, format_nombre(v), part))
        reste = valeurs[max(1, nombre):]
        if reste and len(reste) <= 10:
            # peu de petites categories : on les montre (un regroupement ou un total peut en avoir besoin)
            for i, (cat, v) in enumerate(reste, max(1, nombre) + 1):
                part = ("%.1f %%" % (100.0 * v / somme)).replace(".", ",") if somme else "—"
                out.append("| %d | %s | %s | %s |" % (i, cat, format_nombre(v), part))
            reste = []
        if reste:
            out.append("| | %d autres catégories | %s | %s |" % (
                len(reste), format_nombre(sum(v for _, v in reste)) if somme else "—",
                ("%.1f %%" % (100.0 * sum(v for _, v in reste) / somme)).replace(".", ",") if somme else "—"))
        if somme:
            out.append("Total des catégories renseignées : %s (les parts sont calculées sur ce total)." % format_nombre(somme))
        return "\n".join(out)

    # ------------------------------------------------------------------ lecture multi-filtres
    async def lire_lignes(self, resource_id: str, filtres: str = "", colonnes: str = "", tri: str = "",
                          page: int = 1, nombre: int = 20, __event_emitter__=None) -> str:
        """
        Lit les lignes d'un fichier CSV/XLSX de data.gouv.fr avec PLUSIEURS filtres à la fois (et un intervalle de
        dates), en ne gardant que les colonnes utiles. Donne aussi le nombre total de lignes qui correspondent.
        :param resource_id: identifiant du fichier (resource_id lu avec datagouv_list_dataset_resources)
        :param filtres: « colonne = valeur » séparés par « ; ». Opérateurs : = != > >= < <= ~ (contient), « dans » (liste). Ex. « code_commune = 35238 ; type_local = Maison ; date_mutation >= 2025-01-01 ; date_mutation <= 2025-06-30 »
        :param colonnes: facultatif, colonnes à garder, séparées par des virgules
        :param tri: facultatif, « colonne » (croissant) ou « -colonne » (décroissant)
        :param page: page de résultats (à partir de 1)
        :param nombre: lignes par page (50 au plus)
        :return: total de lignes correspondantes et lignes de la page demandée
        """
        try:
            url = self._url_tab(resource_id)
            params = parametres_filtres(lire_filtres(filtres))
        except ValueError as e:
            return "Filtre ou identifiant illisible : %s. Forme attendue : « colonne = valeur ; colonne >= valeur »." % e
        params.update(page=max(1, int(page)), page_size=max(1, min(50, int(nombre))))
        colonnes, tri = colonnes or "", tri or ""
        if colonnes.strip():
            params["columns"] = ",".join(c.strip() for c in colonnes.split(",") if c.strip())
        if tri.strip():
            t = tri.strip()
            params["%s__sort" % t.lstrip("-")] = "desc" if t.startswith("-") else "asc"
        await self._statut(__event_emitter__, "Lecture filtrée du fichier")
        try:
            j = await self._get(url, params)
        except Exception as e:
            return "Lecture impossible (%s). Vérifie les noms exacts des colonnes dans un aperçu (page_size=3)." % e
        lignes = j.get("data") or []
        total = (j.get("meta") or {}).get("total")
        await self._statut(__event_emitter__, "Lecture terminée", True)
        out = ["Fichier %s%s : %s ligne(s) correspondent ; page %s (%d ligne(s))." % (
            resource_id, (" (filtres : %s)" % filtres) if filtres else "", format_nombre(total) if total is not None else "?",
            params["page"], len(lignes))]
        if lignes and "id_mutation" in lignes[0]:
            out.append("Une vente (id_mutation) peut occuper plusieurs lignes (plusieurs lots ou locaux) : compte les ventes par "
                       "id_mutation distinct, pas par ligne.")
        if total and total > params["page"] * params["page_size"]:
            out.append("Il reste des lignes : page suivante = %d. Pour un total ou un classement, utilise compter_par_categorie "
                       "plutôt que de tout lire." % (params["page"] + 1))
        for i, l in enumerate(lignes, 1):
            l = {k: v for k, v in l.items() if k != "__id" and v not in (None, "")}
            out.append("%d. " % i + " | ".join("%s: %s" % (k, v) for k, v in l.items()))
        return "\n".join(out)

    # ------------------------------------------------------------------ entreprises
    def _resume_entreprise(self, r, commune="", activites=()):
        s = r.get("siege") or {}
        etabs = [e for e in (r.get("matching_etablissements") or []) if not commune or e.get("commune") == commune]
        # l'etablissement qui a le code d'activite demande d'abord (sinon on afficherait celui d'une autre activite)
        etabs.sort(key=lambda e: 0 if not activites or e.get("activite_principale") in activites else 1)
        e = etabs[0] if etabs else s
        comp = r.get("complements") or {}
        marques = [n for k, n in (("est_rge", "RGE"), ("est_ess", "ESS"), ("est_qualiopi", "Qualiopi"),
                                  ("est_bio", "bio"), ("est_service_public", "service public")) if comp.get(k)]
        return "%s — SIREN %s — %s — activité %s%s — créé le %s%s%s" % (
            r.get("nom_complet") or "?", r.get("siren"), e.get("adresse") or "adresse non diffusée",
            e.get("activite_principale") or r.get("activite_principale") or "?",
            (" (NAF 2025 : %s)" % e.get("activite_principale_naf25")) if e.get("activite_principale_naf25") else "",
            e.get("date_creation") or r.get("date_creation") or "?",
            ("" if e is s else " (établissement, SIRET %s)" % e.get("siret")),
            (" — " + ", ".join(marques)) if marques else "")

    async def prix_rue(self, code_commune: str, rue: str, type_bien: str = "", nombre: int = 10, rayon_m: int = 0,
                       __event_emitter__=None) -> str:
        """
        Prix de vente dans UNE rue (ventes notariées DVF sur 5 ans) : médiane du prix au m² par type de bien et par année,
        dernières ventes, et comparaison avec la médiane de la commune. Trouve la voie à partir d'un nom approximatif.
        Pour Paris, Lyon, Marseille, donne le code de l'arrondissement.
        :param code_commune: code INSEE de la commune (lu avec code_commune), ex. 34172
        :param rue: nom de la voie tel que l'utilisateur le donne, ex. « rue Foch », « avenue de Lodève »
        :param type_bien: « Appartement », « Maison » ou vide pour les deux
        :param nombre: nombre de dernières ventes à lister (20 au plus)
        :param rayon_m: ajoute les ventes dans ce rayon autour de la rue (50 à 1000 m) ; 0 = automatique (200 m si la rue a moins de 5 ventes)
        :return: statistiques de la rue, dernières ventes et sources ; ou la liste des voies possibles
        """
        code = (code_commune or "").strip().upper()
        if not re.fullmatch(r"\d{5}|2[AB]\d{3}", code):
            return "Code commune invalide : « %s ». Lis-le d'abord avec code_commune." % code_commune
        if code in VILLES_ARRONDISSEMENTS:
            return ("Pour %s, les ventes sont classées par arrondissement : donne le code de l'arrondissement (%s), "
                    "lu avec code_commune." % (code, VILLES_ARRONDISSEMENTS[code]))
        mots = mots_voie(rue)
        utiles = [m for m in mots if m not in MOTS_VOIE]
        if not utiles:
            return "Nom de voie trop vague : « %s ». Donne au moins un mot du nom (ex. « Foch »)." % rue
        type_voulu = next((ABREV_VOIE[m] for m in mots if m in ABREV_VOIE), None)
        url = self._url_tab(DVF_5ANS)
        await self._statut(__event_emitter__, "Recherche de la voie « %s »" % rue)
        try:
            p = {"code_commune__exact": code, "adresse_nom_voie__contains": max(utiles, key=len), "page_size": 50,
                 "adresse_nom_voie__groupby": None, "adresse_nom_voie__count": None}
            voies = [(g.get("adresse_nom_voie"), g.get("adresse_nom_voie__count") or 0)
                     for g in (await self._get(url, p)).get("data") or [] if g.get("adresse_nom_voie")]
        except Exception as e:
            return "Lecture des ventes impossible (%s)." % e
        if not voies:
            return ("Aucune vente enregistrée de %s dans une voie contenant « %s » dans la commune %s. Vérifie "
                    "l'orthographe ou le code commune ; carte : https://explore.data.gouv.fr/fr/immobilier?onglet=carte"
                    "&filtre=tous&code=%s&niveau=commune" % (DVF_PERIODE, max(utiles, key=len), code, code))
        exactes = [v for v in voies if all(u in mots_voie(v[0]) for u in utiles)]
        if len(exactes) > 1 and type_voulu:
            exactes = [v for v in exactes if mots_voie(v[0])[:1] == [type_voulu]] or exactes
        avertissement = ""
        if len(exactes) == 1:
            voie = exactes[0][0]
        elif len(exactes) == 0 and len(voies) == 1:
            voie = voies[0][0]
            avertissement = ("ATTENTION : aucune voie ne s'appelle « %s » dans les ventes de cette commune ; la seule voie "
                             "qui contient « %s » est « %s ». Les chiffres ci-dessous portent sur CETTE voie : dis-le à "
                             "l'utilisateur.\n" % (rue, max(utiles, key=len), voie))
        else:
            liste = exactes or voies
            return ("Plusieurs voies possibles pour « %s » (lignes de vente sur %s) : %s. Rappelle prix_rue avec le nom "
                    "exact choisi, ou demande à l'utilisateur laquelle." % (
                        rue, DVF_PERIODE, " ; ".join("%s (%d)" % v for v in sorted(liste, key=lambda x: -x[1])[:15])))
        await self._statut(__event_emitter__, "Lecture des ventes de « %s »" % voie)
        cols = "id_mutation,date_mutation,nature_mutation,valeur_fonciere,adresse_numero,adresse_suffixe,type_local," \
               "surface_reelle_bati,nombre_pieces_principales,adresse_nom_voie,latitude,longitude"
        try:
            lignes = await self._lire_tout(url, {"code_commune__exact": code, "adresse_nom_voie__exact": voie, "columns": cols})
        except Exception as e:
            return "Lecture des ventes impossible (%s)." % e
        try:
            st = ((await self._get(self._url_tab(DVF_STATS), {"code_geo__exact": code})).get("data") or [{}])[0]
        except Exception:
            st = {}
        nb_ventes, retenues, ecartees = analyser_ventes(lignes, type_bien)
        out = [avertissement + "Ventes de « %s » (commune %s), %s : %d ventes distinctes dans le fichier, %d retenues "
               "pour le prix au m² (une seule maison ou un seul appartement, surface connue)." % (
                   voie, code, DVF_PERIODE, nb_ventes, len(retenues))]
        out += bloc_ventes(retenues, ecartees, st, nombre, False)
        # Rue trop peu vendue : ventes dans un rayon autour de la rue (centre = moyenne des points de vente de la rue)
        rayon = int(rayon_m or 0) or (200 if len(retenues) < 5 else 0)
        points = [(l.get("latitude"), l.get("longitude")) for l in lignes if l.get("latitude") and l.get("longitude")]
        if rayon and points:
            rayon = max(50, min(1000, rayon))
            lat = sum(p[0] for p in points) / len(points)
            lon = sum(p[1] for p in points) / len(points)
            dlat, dlon = rayon / 111320.0, rayon / (111320.0 * math.cos(math.radians(lat)))
            await self._statut(__event_emitter__, "Ventes dans un rayon de %d m" % rayon)
            try:
                zone = await self._lire_tout(url, {"latitude__greater": round(lat - dlat, 6), "latitude__less": round(lat + dlat, 6),
                                                   "longitude__greater": round(lon - dlon, 6), "longitude__less": round(lon + dlon, 6),
                                                   "columns": cols})
            except Exception as e:
                zone = None
                out.append("\nVentes autour de la rue : lecture impossible (%s)." % e)
            if zone is not None:
                zone = [l for l in zone if l.get("latitude") and l.get("longitude")
                        and distance_m(lat, lon, l["latitude"], l["longitude"]) <= rayon]
                nz, rz, ez = analyser_ventes(zone, type_bien)
                out.append("\n### Autour de la rue : rayon de %d m\n%d ventes distinctes dans ce rayon (%s), %d retenues pour le prix au m². "
                           "Ce rayon est mesuré depuis le centre des ventes de la rue." % (rayon, nz, DVF_PERIODE, len(rz)))
                out += bloc_ventes(rz, ez, {}, nombre, True)
        out.append("\nSources : Demandes de valeurs foncières géolocalisées (data.gouv.fr d'après DGFiP, public), fichier "
                   "%s ; repère commune : Statistiques DVF (data.gouv.fr). Le prix est celui de l'acte (hors frais de "
                   "notaire) ; une dépendance (cave, parking) vendue avec le logement est incluse dans le prix. "
                   "Carte : https://explore.data.gouv.fr/fr/immobilier?onglet=carte&filtre=tous&code=%s&niveau=commune" % (
                       DVF_5ANS, code))
        await self._statut(__event_emitter__, "Ventes lues", True)
        return "\n".join(out)

    async def _lire_tout(self, url, params):
        lignes, page = [], 1
        while page <= self.valves.PAGES_MAX:
            lot = (await self._get(url, dict(params, page=page, page_size=50))).get("data") or []
            lignes += lot
            if len(lot) < 50:
                break
            page += 1
        return lignes

    async def dossier_adresse(self, adresse: str, rayon_m: int = 200, type_bien: str = "", nombre: int = 10,
                              __event_emitter__=None) -> str:
        """
        Dossier d'une adresse précise pour un bien immobilier : adresse officielle (Base adresse nationale), risques À
        CETTE ADRESSE (Géorisques : inondation, argile, séisme, radon, pollution des sols, sites industriels…, avec le lien
        du rapport officiel) et ventes dans un rayon autour du point (DVF, 5 ans), avec le repère de la commune.
        :param adresse: adresse complète, ex. « 41 rue de Ferran, Montpellier »
        :param rayon_m: rayon des ventes autour de l'adresse, 50 à 1000 m (200 par défaut)
        :param type_bien: « Appartement », « Maison » ou vide pour les deux
        :param nombre: nombre de dernières ventes à lister (20 au plus)
        :return: adresse reconnue, risques à l'adresse, ventes autour, liens officiels
        """
        if not (adresse or "").strip():
            return "Donne une adresse (numéro, voie, commune)."
        await self._statut(__event_emitter__, "Adresse officielle")
        try:
            feats = (await self._get(self.valves.ADRESSE_URL.rstrip("/") + "/search/", {"q": adresse.strip(), "limit": 3})).get("features") or []
        except Exception as e:
            return "Adresse introuvable (service d'adresses indisponible : %s)." % e
        if not feats or (feats[0].get("properties") or {}).get("score", 0) < 0.5:
            return ("Adresse non reconnue : « %s ». Propositions : %s. Redemande l'adresse exacte (numéro, voie, commune)." % (
                adresse, " ; ".join((f.get("properties") or {}).get("label", "") for f in feats) or "aucune"))
        pr, (lon, lat) = feats[0]["properties"], feats[0]["geometry"]["coordinates"]
        code = pr.get("citycode") or ""
        out = ["Adresse reconnue : **%s** (code commune %s ; précision : %s, score %.2f)." % (
            pr.get("label"), code, {"housenumber": "numéro", "street": "voie seulement", "municipality": "commune seulement"}.get(pr.get("type"), pr.get("type")),
            pr.get("score") or 0)]
        if pr.get("type") != "housenumber":
            out.append("ATTENTION : le numéro n'a pas été trouvé ; risques et ventes portent sur le point de la %s." % (
                "voie" if pr.get("type") == "street" else "commune"))
        # Risques à l'adresse
        await self._statut(__event_emitter__, "Risques à l'adresse (Géorisques)")
        try:
            rap = await self._get(self.valves.GEORISQUES_URL.rstrip("/") + "/resultats_rapport_risque", {"latlon": "%s,%s" % (lon, lat)})
            noms = {"inondation": "Inondation", "remonteeNappe": "Remontée de nappe", "risqueCotier": "Submersion marine / côtier",
                    "seisme": "Séisme", "mouvementTerrain": "Mouvement de terrain", "reculTraitCote": "Recul du trait de côte",
                    "retraitGonflementArgile": "Retrait-gonflement des argiles", "avalanche": "Avalanche", "feuForet": "Feu de forêt",
                    "eruptionVolcanique": "Éruption volcanique", "cyclone": "Cyclone", "radon": "Radon",
                    "icpe": "Installations industrielles (ICPE)", "nucleaire": "Nucléaire",
                    "canalisationsMatieresDangereuses": "Canalisations de matières dangereuses", "pollutionSols": "Pollution des sols",
                    "ruptureBarrage": "Rupture de barrage", "risqueMinier": "Risque minier"}
            lignes = []
            for groupe in ("risquesNaturels", "risquesTechnologiques"):
                for k, v in (rap.get(groupe) or {}).items():
                    if isinstance(v, dict) and v.get("present"):
                        lignes.append("| %s | %s |" % (noms.get(k, k), v.get("libelleStatutAdresse") or "?"))
            out.append("\n### Risques à l'adresse (Géorisques)\n| Risque | Statut à l'adresse |\n|---|---|\n" + "\n".join(lignes)
                       if lignes else "\nRisques à l'adresse : aucun risque signalé par Géorisques.")
            out.append("Les statuts sont ceux de Géorisques, recopiés tels quels (« Risque Existant », « Risque non Connu », "
                       "« Risque Inconnu »…). Rapport officiel : %s" % (rap.get("url") or
                       "https://www.georisques.gouv.fr/mes-risques/connaitre-les-risques-pres-de-chez-moi"))
        except Exception as e:
            out.append("\nRisques à l'adresse : lecture impossible (%s). Lien : "
                       "https://www.georisques.gouv.fr/mes-risques/connaitre-les-risques-pres-de-chez-moi" % e)
        # Ventes autour du point
        rayon = max(50, min(1000, int(rayon_m or 200)))
        dlat, dlon = rayon / 111320.0, rayon / (111320.0 * math.cos(math.radians(lat)))
        await self._statut(__event_emitter__, "Ventes dans un rayon de %d m" % rayon)
        cols = ("id_mutation,date_mutation,nature_mutation,valeur_fonciere,adresse_numero,adresse_suffixe,type_local,"
                "surface_reelle_bati,nombre_pieces_principales,adresse_nom_voie,latitude,longitude")
        try:
            zone = await self._lire_tout(self._url_tab(DVF_5ANS), {
                "latitude__greater": round(lat - dlat, 6), "latitude__less": round(lat + dlat, 6),
                "longitude__greater": round(lon - dlon, 6), "longitude__less": round(lon + dlon, 6), "columns": cols})
            zone = [l for l in zone if l.get("latitude") and l.get("longitude") and distance_m(lat, lon, l["latitude"], l["longitude"]) <= rayon]
            try:
                st = ((await self._get(self._url_tab(DVF_STATS), {"code_geo__exact": code})).get("data") or [{}])[0] if code else {}
            except Exception:
                st = {}
            nz, rz, ez = analyser_ventes(zone, type_bien)
            out.append("\n### Ventes dans un rayon de %d m (%s)\n%d ventes distinctes, %d retenues pour le prix au m² "
                       "(une seule maison ou un seul appartement, surface connue)." % (rayon, DVF_PERIODE, nz, len(rz)))
            out += bloc_ventes(rz, ez, st, nombre, True)
        except Exception as e:
            out.append("\nVentes autour : lecture impossible (%s)." % e)
        out.append("\nSources : Base adresse nationale (IGN, public) ; Géorisques (ministère de la Transition écologique, public) ; "
                   "Demandes de valeurs foncières géolocalisées (data.gouv.fr d'après DGFiP, public), fichier %s. "
                   "Prix de l'acte hors frais de notaire. Carte des ventes : "
                   "https://explore.data.gouv.fr/fr/immobilier?onglet=carte&filtre=tous&code=%s&niveau=commune" % (DVF_5ANS, code))
        await self._statut(__event_emitter__, "Dossier prêt", True)
        return "\n".join(out)

    async def entreprises(self, code_commune: str = "", code_activite: str = "", departement: str = "",
                          code_postal: str = "", texte: str = "", actives: bool = True, page: int = 1,
                          nombre: int = 25, __event_emitter__=None) -> str:
        """
        Liste les entreprises (répertoire SIRENE, INSEE, via l'API Recherche d'entreprises de l'État) d'un territoire,
        par code d'activité APE/NAF : nom, SIREN, adresse de l'établissement, activité, date de création, labels (RGE…).
        Les entreprises qui s'opposent à la prospection commerciale sont retirées de la liste (et comptées).
        Ne sert pas à chercher une personne : pas de dirigeants, pas de recherche par nom de particulier.
        :param code_commune: code officiel de la commune (lu avec code_commune), ex. « 74010 »
        :param code_activite: code APE/NAF, ex. « 43.22A » (plusieurs : séparés par des virgules)
        :param departement: code de département, ex. « 74 » (si pas de commune)
        :param code_postal: code postal, facultatif
        :param texte: mots du nom ou de l'activité, facultatif
        :param actives: True = établissements en activité seulement
        :param page: page de résultats (à partir de 1)
        :param nombre: entreprises par page (25 au plus)
        :return: nombre total, liste de la page, et lien vers l'annuaire officiel
        """
        if not (code_commune or departement or code_postal or texte or code_activite):
            return "Donne au moins un critère : code_commune, departement, code_postal, code_activite ou texte."
        params = {"page": max(1, int(page)), "per_page": max(1, min(25, int(nombre)))}
        if code_commune:
            params["code_commune"] = code_commune.strip()
        if departement:
            params["departement"] = departement.strip()
        if code_postal:
            params["code_postal"] = code_postal.strip()
        if code_activite:
            params["activite_principale"] = code_activite.replace(" ", "")
        if texte:
            params["q"] = texte.strip()
        if actives:
            params["etat_administratif"] = "A"
        await self._statut(__event_emitter__, "Recherche d'entreprises (SIRENE)")
        try:
            j = await self._get(self.valves.ENTREPRISES_URL.rstrip("/") + "/search", params)
        except Exception as e:
            return "API Recherche d'entreprises indisponible (%s). Lien à donner : https://annuaire-entreprises.data.gouv.fr/" % e
        res = j.get("results") or []
        gardees = [r for r in res if not r.get("opposition_diffusion_commerciale")]
        await self._statut(__event_emitter__, "%s entreprise(s) trouvée(s)" % j.get("total_results"), True)
        out = ["Répertoire SIRENE (INSEE, public), API Recherche d'entreprises (DINUM) — critères : %s." % ", ".join(
            "%s=%s" % (k, v) for k, v in params.items() if k not in ("page", "per_page")),
            "Total : %s entreprise(s) ; page %s sur %s." % (j.get("total_results"), j.get("page"), j.get("total_pages"))]
        if len(gardees) < len(res):
            out.append("%d entreprise(s) de cette page retirée(s) : opposition à la prospection commerciale (à ne pas démarcher)."
                       % (len(res) - len(gardees)))
        for i, r in enumerate(gardees, 1):
            out.append("%d. %s" % (i, self._resume_entreprise(r, params.get("code_commune", ""),
                                                              tuple(params.get("activite_principale", "").split(",")) if params.get("activite_principale") else ())))
        out.append("Code APE = activité principale déclarée : une entreprise peut exercer ce métier sous un autre code. "
                   "Au 1er janvier 2027, SIRENE passe à la NAF 2025 (équivalent indiqué entre parenthèses quand il existe).")
        out.append("Fiche de chaque entreprise : https://annuaire-entreprises.data.gouv.fr/entreprise/<SIREN>")
        return "\n".join(out)

    async def fiche_entreprise(self, siren: str, __event_emitter__=None) -> str:
        """
        Fiche d'une entreprise par son SIREN (9 chiffres) ou SIRET (14 chiffres) : dénomination, activité, siège,
        date de création, en activité ou cessée (et date), catégorie, effectif, labels. Source : SIRENE (INSEE).
        :param siren: numéro SIREN ou SIRET, espaces acceptés
        :return: la fiche, et le lien vers l'annuaire officiel
        """
        num = re.sub(r"\D", "", siren or "")
        if len(num) not in (9, 14):
            return "Un SIREN a 9 chiffres (un SIRET 14) : « %s » n'en a que %d." % (siren, len(num))
        await self._statut(__event_emitter__, "Fiche SIRENE %s" % num)
        try:
            j = await self._get(self.valves.ENTREPRISES_URL.rstrip("/") + "/search", {"q": num, "per_page": 5})
        except Exception as e:
            return "API Recherche d'entreprises indisponible (%s). Lien : https://annuaire-entreprises.data.gouv.fr/entreprise/%s" % (e, num[:9])
        r = next((x for x in j.get("results") or [] if x.get("siren") == num[:9]), None)
        await self._statut(__event_emitter__, "Fiche lue", True)
        if not r:
            return ("Aucune entreprise diffusible avec le SIREN %s (numéro faux, ou entreprise non diffusible). Lien : "
                    "https://annuaire-entreprises.data.gouv.fr/entreprise/%s" % (num[:9], num[:9]))
        s = r.get("siege") or {}
        etat = {"A": "en activité", "C": "cessée"}.get(r.get("etat_administratif"), r.get("etat_administratif"))
        comp = r.get("complements") or {}
        lignes = [
            "Répertoire SIRENE (INSEE, public), via l'API Recherche d'entreprises (DINUM) :",
            "- Dénomination : %s%s" % (r.get("nom_complet"), (" (sigle %s)" % r["sigle"]) if r.get("sigle") else ""),
            "- SIREN : %s" % r.get("siren"),
            "- État : %s%s" % (etat, (" depuis le %s" % r["date_fermeture"]) if r.get("date_fermeture") else ""),
            "- Création : %s" % (r.get("date_creation") or "?"),
            "- Activité principale (APE) : %s%s ; section %s" % (
                r.get("activite_principale"), (" — NAF 2025 : %s" % r["activite_principale_naf25"]) if r.get("activite_principale_naf25") else "",
                r.get("section_activite_principale")),
            "- Siège : %s%s" % (s.get("adresse") or "non diffusé", " (SIRET %s)" % s.get("siret") if s.get("siret") else ""),
            "- Catégorie : %s ; tranche d'effectif (code INSEE) : %s ; nature juridique (code) : %s" % (
                r.get("categorie_entreprise") or "?", r.get("tranche_effectif_salarie") or "non renseignée", r.get("nature_juridique") or "?"),
            "- Établissements : %s ouverts sur %s" % (r.get("nombre_etablissements_ouverts"), r.get("nombre_etablissements")),
        ]
        marques = [n for k, n in (("est_rge", "RGE"), ("est_ess", "ESS"), ("est_qualiopi", "Qualiopi"), ("est_association", "association"),
                                  ("est_entrepreneur_individuel", "entrepreneur individuel"), ("est_service_public", "service public")) if comp.get(k)]
        if marques:
            lignes.append("- Particularités : " + ", ".join(marques))
        if r.get("opposition_diffusion_commerciale"):
            lignes.append("- S'oppose à la prospection commerciale : ne pas démarcher.")
        lignes += await self._annonces_bodacc(r.get("siren"), __event_emitter__)
        lignes.append("Fiche officielle : https://annuaire-entreprises.data.gouv.fr/entreprise/%s" % r.get("siren"))
        return "\n".join(lignes)

    async def _annonces_bodacc(self, siren, emit=None):
        """Annonces légales du BODACC de l'entreprise : nombre par famille, procédures collectives en détail, 5 dernières."""
        if not siren:
            return []
        await self._statut(emit, "Annonces légales (BODACC)")
        url = self.valves.BODACC_URL
        filtre = 'registre like "%s"' % siren
        try:
            fam = (await self._get(url, {"where": filtre, "group_by": "familleavis_lib",
                                         "select": "familleavis_lib,count(*) as n"})).get("results") or []
            dernieres = (await self._get(url, {"where": filtre, "order_by": "dateparution desc", "limit": 5,
                                               "select": "dateparution,familleavis_lib,jugement,tribunal"})).get("results") or []
            coll = (await self._get(url, {"where": filtre + ' and familleavis="collective"', "order_by": "dateparution desc",
                                          "limit": 10, "select": "dateparution,jugement,tribunal,url_complete"})).get("results") or []
        except Exception as e:
            return ["- Annonces BODACC : lecture impossible (%s). Lien : https://www.bodacc.fr/" % e]
        if not fam:
            return ["- Annonces BODACC : aucune annonce trouvée pour ce SIREN."]

        def nature(j):
            try:
                d = json.loads(j) if isinstance(j, str) else (j or {})
                return "%s%s" % (d.get("nature") or d.get("famille") or "", (" (jugement du %s)" % d["date"]) if d.get("date") else "")
            except Exception:
                return ""
        out = ["- Annonces BODACC : " + ", ".join("%s %d" % (f.get("familleavis_lib"), f.get("n") or 0)
                                                 for f in sorted(fam, key=lambda f: -(f.get("n") or 0)))]
        if coll:
            out.append("- **Procédures collectives publiées** :")
            out += ["  - %s : %s — %s%s" % (c.get("dateparution"), nature(c.get("jugement")) or "procédure collective", c.get("tribunal") or "",
                                            (" — " + c["url_complete"]) if c.get("url_complete") else "") for c in coll]
        else:
            out.append("- Aucune procédure collective publiée au BODACC.")
        out.append("- Dernières annonces : " + " ; ".join("%s %s%s" % (d.get("dateparution"), d.get("familleavis_lib"),
                                                                      (" — " + nature(d.get("jugement"))) if nature(d.get("jugement")) else "")
                                                         for d in dernieres))
        out.append("- Toutes les annonces : https://www.bodacc.fr/ (recherche par SIREN %s)" % siren)
        return out

    # ------------------------------------------------------------------ risques
    async def risques_commune(self, code_insee: str, __event_emitter__=None) -> str:
        """
        Risques d'une commune selon Géorisques (ministère de la Transition écologique, BRGM) : risques recensés,
        zone de sismicité, potentiel radon, arrêtés de catastrophe naturelle (nombre, types, derniers), installations
        classées pour l'environnement (dont Seveso). Échelle de la commune, pas d'une adresse précise.
        :param code_insee: code officiel de la commune (lu avec code_commune), ex. « 33039 »
        :return: synthèse sourcée, avec liens Géorisques
        """
        code = (code_insee or "").strip().upper()
        if not re.fullmatch(r"(\d{5}|2[AB]\d{3})", code):
            return "Code commune invalide « %s » : 5 caractères (ex. 33039, 2A004). Lis-le avec code_commune." % code_insee
        await self._statut(__event_emitter__, "Géorisques : commune %s" % code)
        base = self.valves.GEORISQUES_URL.rstrip("/")
        out, erreurs = [], []

        async def lire(chemin, params):
            try:
                return await self._get(base + chemin, params)
            except Exception as e:
                erreurs.append("%s (%s)" % (chemin, e))
                return None

        rq = await lire("/gaspar/risques", {"code_insee": code})
        data = (rq or {}).get("data") or []
        nom = data[0].get("libelle_commune") if data else code
        out.append("Géorisques (public : ministère de la Transition écologique / BRGM), commune %s (%s) :" % (nom, code))
        if data:
            risques = [d.get("libelle_risque_long") for x in data for d in x.get("risques_detail") or []]
            out.append("- Risques recensés (base GASPAR) : " + ("; ".join(risques) if risques else "aucun"))
        elif rq is not None:
            out.append("- Risques recensés (base GASPAR) : aucun risque listé")
        sis = await lire("/zonage_sismique", {"code_insee": code})
        if sis and sis.get("data"):
            out.append("- Zone de sismicité : %s" % sis["data"][0].get("zone_sismicite"))
        rad = await lire("/radon", {"code_insee": code})
        if rad and rad.get("data"):
            out.append("- Potentiel radon : catégorie %s (1 = faible, 3 = significatif)" % rad["data"][0].get("classe_potentiel"))
        cat, page, arretes = None, 1, []
        while page <= 10:
            cat = await lire("/gaspar/catnat", {"code_insee": code, "page_size": 100, "page": page})
            if not cat:
                break
            arretes += cat.get("data") or []
            if page >= (cat.get("total_pages") or 1):
                break
            page += 1
        if cat is not None:
            types = {}
            for a in arretes:
                types[a.get("libelle_risque_jo")] = types.get(a.get("libelle_risque_jo"), 0) + 1

            def date_cle(a):
                d = (a.get("date_publication_arrete") or "00/00/0000").split("/")
                return d[2] + d[1] + d[0] if len(d) == 3 else ""
            recents = sorted(arretes, key=date_cle, reverse=True)[:5]
            out.append("- Arrêtés de catastrophe naturelle : %d au total%s" % (
                len(arretes), (" — " + "; ".join("%s : %d" % (k, v) for k, v in sorted(types.items(), key=lambda x: -x[1]))) if types else ""))
            for a in recents:
                out.append("  - %s, événement du %s au %s, arrêté publié le %s" % (
                    a.get("libelle_risque_jo"), a.get("date_debut_evt"), a.get("date_fin_evt"), a.get("date_publication_arrete")))
        ic = await lire("/installations_classees", {"code_insee": code, "page_size": 100})
        if ic is not None:
            inst = ic.get("data") or []
            seveso = {}
            for x in inst:
                seveso[x.get("statutSeveso") or "non renseigné"] = seveso.get(x.get("statutSeveso") or "non renseigné", 0) + 1
            out.append("- Installations classées pour l'environnement : %s%s" % (
                ic.get("results", len(inst)), (" (statut Seveso : " + ", ".join("%s %d" % kv for kv in seveso.items()) + ")") if seveso else ""))
        out.append("Liens : https://georisques.gouv.fr/api/v1/gaspar/risques?code_insee=%s ; pour une adresse précise (zonage des plans "
                   "de prévention, argiles) : https://www.georisques.gouv.fr/mes-risques/connaitre-les-risques-pres-de-chez-moi" % code)
        if erreurs:
            out.append("Non lu (service indisponible) : " + "; ".join(erreurs))
        await self._statut(__event_emitter__, "Géorisques lu", True)
        return "\n".join(out)
