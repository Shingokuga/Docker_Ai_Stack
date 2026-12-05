"""
title: Controle video (HyperFrames / storyboard)
author: Stack Universelle AI
version: 1.1.0
description: Controle statique d'une composition HyperFrames (contrat officiel) et d'un storyboard chronometre, sans rien installer. Rattrape les erreurs classiques avant le rendu.
requirements:
"""

import re
from html.parser import HTMLParser

NUM = r"-?\d+(?:\.\d+)?"
TWEEN = re.compile(r"\.(?:to|from|fromTo|set)\(\s*(?:\"([^\"]+)\"|'([^']+)')\s*,([^;]*)")


class _Collecte(HTMLParser):
    """Releve les balises (avec leur ligne) et le texte des <script>."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []      # (balise, attrs{}, ligne)
        self.scripts = []   # (texte, ligne)
        self._script = None

    def handle_starttag(self, tag, attrs):
        d = {k: (v if v is not None else "") for k, v in attrs}
        self.tags.append((tag, d, self.getpos()[0]))
        if tag == "script":
            self._script = [self.getpos()[0], []]

    def handle_endtag(self, tag):
        if tag == "script" and self._script is not None:
            self.scripts.append(("".join(self._script[1]), self._script[0]))
            self._script = None

    def handle_data(self, data):
        if self._script is not None:
            self._script[1].append(data)


def _nombre(valeur):
    try:
        return float(str(valeur).strip().rstrip("s"))
    except ValueError:
        return None


def _ligne(texte, position):
    return texte.count("\n", 0, position) + 1


def _sans_commentaires(code):
    """Retire les commentaires JS en gardant les numeros de ligne (un commentaire n'est pas du code)."""
    code = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), code, flags=re.S)
    return re.sub(r"(^|\s)//[^\n]*", r"\1", code)


class Tools:
    def __init__(self):
        pass

    async def verifier_composition_hyperframes(self, html: str, __event_emitter__=None) -> str:
        """
        Controle statique d'une composition HyperFrames (le contenu d'un fichier HTML) contre le contrat
        officiel : elements chronometres (clip, data-start, data-duration), timeline enregistree dans
        window.__timelines, interdits (Date.now, fetch, timers, repeat -1), medias (muted, audio avec id,
        pas de crossorigin), chemins d'assets, cibles GSAP introuvables, API Remotion melangee.
        A appeler apres avoir ecrit ou modifie une composition, puis corriger chaque ERREUR.
        Ce controle est partiel : il ne remplace pas la commande locale « npx hyperframes check --json ».

        :param html: Le contenu complet du fichier HTML a controler (index.html ou une sous-composition).
        :return: La liste des ERREURS et AVERTISSEMENTS avec leur ligne, ou un constat d'absence de probleme.
        """
        if not html or not html.strip():
            return "Aucun contenu a controler : passe le code HTML complet dans le parametre html."
        c = _Collecte()
        try:
            c.feed(html)
            c.close()
        except Exception as e:  # le parseur est tolerant ; on ne plante jamais sur du HTML bancal
            return "HTML illisible (" + str(e) + ")."

        erreurs, avert = [], []

        def err(ligne, msg):
            erreurs.append("ERREUR      ligne " + str(ligne) + " : " + msg)

        def warn(ligne, msg):
            avert.append("AVERTISSEMENT ligne " + str(ligne) + " : " + msg)

        ids = {a.get("id") for _, a, _ in c.tags if a.get("id")}
        est_template = any(t == "template" for t, _, _ in c.tags)
        code = _sans_commentaires("\n".join(t for t, _ in c.scripts))

        # Remotion melange (regle « un projet = un framework »)
        if re.search(r"useCurrentFrame|<Composition\b|AbsoluteFill|from\s+['\"]remotion['\"]|\binterpolate\(|<Sequence\b", html):
            err(1, "API Remotion detectee dans un projet HyperFrames. Un projet = un seul framework.")

        # 1. elements chronometres
        for tag, a, ln in c.tags:
            classes = a.get("class", "").split()
            nom = "<" + tag + (" id=\"" + a["id"] + "\"" if a.get("id") else "") + ">"
            if "clip" in classes:
                for cle in ("data-start", "data-duration"):
                    if cle not in a:
                        err(ln, nom + " a la classe clip mais pas " + cle + " (en secondes).")
                    elif _nombre(a[cle]) is None and not a[cle].startswith(("var(", "{")):
                        err(ln, nom + " : " + cle + "=\"" + a[cle] + "\" n'est pas un nombre de secondes.")
            elif "data-start" in a and "data-composition-id" not in a:
                warn(ln, nom + " a data-start mais pas la classe clip : tout element chronometre doit avoir class=\"clip\".")

        # 2/3. racine, timeline
        # un hote (data-composition-src) monte une sous-composition dont la timeline vit dans un autre fichier
        tous = [(a["data-composition-id"], a, ln) for _, a, ln in c.tags
                if a.get("data-composition-id") and "data-composition-src" not in a]
        # une scene inline portant class="clip" (schema slideshow) n'a pas sa propre timeline : la racine pilote
        comps = [x for x in tous if "clip" not in x[1].get("class", "").split()]
        hotes = any("data-composition-src" in a for _, a, _ in c.tags)
        if not tous:
            if ("__timelines" in code or not est_template) and not hotes:
                err(1, "Aucun data-composition-id : chaque composition doit en declarer un.")
        elif not comps:
            if not est_template and not re.search(r"window\.__timelines\s*(\[[^\]]+\])?\s*=", code):
                err(tous[0][2], "Aucune timeline enregistree : ajoute window.__timelines[\"<id>\"] = tl.")
        else:
            racine = comps[0]
            if not est_template and "data-duration" not in racine[1]:
                warn(racine[2], "La racine (data-composition-id=\"" + racine[0] + "\") n'a pas de data-duration : c'est elle qui fixe la duree de la video.")
            for cid, _, ln in comps:
                m = re.search(r"window\.__timelines\s*\[\s*[\"']" + re.escape(cid) + r"[\"']\s*\]\s*=\s*(\w+)", code)
                if not m:
                    err(ln, "Timeline non enregistree : ajoute window.__timelines[\"" + cid + "\"] = tl apres les tweens.")
                    continue
                var = m.group(1)
                apres = re.search(r"\b" + re.escape(var) + r"\.(?:to|from|fromTo|set|add|call|addLabel)\(", code[m.end():])
                if apres:
                    warn(_ligne(code, m.start()), "Des tweens sont ajoutes a " + var + " APRES son enregistrement : enregistre la timeline en dernier.")
        for m in re.finditer(r"gsap\.timeline\(([^)]*)\)", code):
            if "paused" not in m.group(1):
                warn(_ligne(code, m.start()), "gsap.timeline() sans paused: true : la timeline doit etre en pause (le moteur la pilote image par image).")

        # 4. interdits
        interdits = [
            (r"Date\.now\(", err, "Date.now() interdit : tout doit dependre du temps de la timeline."),
            (r"\bfetch\(|XMLHttpRequest", err, "Requete reseau interdite pendant le rendu : mets la ressource dans assets/."),
            (r"\bsetTimeout\(|\bsetInterval\(", err, "Timer interdit : utilise la timeline GSAP."),
            (r"requestAnimationFrame\(", warn, "requestAnimationFrame : le rendu avance image par image, evite les boucles animees hors timeline."),
            (r"repeat\s*:\s*-1", err, "repeat: -1 interdit : donne une duree finie a l'animation."),
            (r"Math\.random\(", warn, "Math.random() non seede : le rendu doit etre identique a chaque fois (utilise un generateur seede)."),
        ]
        for rx, f, msg in interdits:
            for m in re.finditer(rx, code):
                f(_ligne(code, m.start()) + 0, msg)

        # 5. display/visibility/autoAlpha sur un .clip + cibles GSAP introuvables
        for m in TWEEN.finditer(code):
            cible = m.group(1) or m.group(2)
            args = m.group(3)
            ln = _ligne(code, m.start())
            for sel in [s.strip() for s in cible.split(",")]:
                if re.fullmatch(r"#[\w-]+", sel) and sel[1:] not in ids:
                    err(ln, "Cible GSAP \"" + sel + "\" introuvable dans ce fichier" + (" (peut etre dans une autre sous-composition)" if est_template else "") + ".")
                if re.search(r"\b(display|visibility|autoAlpha)\s*:", args):
                    clip = False
                    if re.fullmatch(r"#[\w-]+", sel):
                        clip = any(a.get("id") == sel[1:] and "clip" in a.get("class", "").split() for _, a, _ in c.tags)
                    elif sel == ".clip":
                        clip = True
                    if clip:
                        err(ln, "display/visibility/autoAlpha anime sur un .clip (" + sel + ") : anime un enfant, jamais le clip.")

        # 6. erreurs de production deja vecues (retours d'experience) : placeholders laisses par un sous-run, fromTo repetes
        # sans baseline (gsap_repeated_fromto_without_baseline au check), tl.set(..., 0) qui cache au depart
        # (gsap_timeline_set_initial_hide). Les placeholders se cherchent dans le code BRUT (commentaires compris).
        brut = "\n".join(t for t, _ in c.scripts)
        for m in re.finditer(r"/\*\s*(?:SCRIPT|TODO|PLACEHOLDER|FIXME|A COMPLETER)\s*\*/|\bPLACEHOLDER\b|\bTODO\b|\bFIXME\b", brut):
            err(_ligne(brut, m.start()), "Placeholder « " + m.group(0) + " » : la composition n'est pas finie (un sous-run a laisse un trou). Ecris le code manquant.")
        vus = {}
        for m in re.finditer(r"\.fromTo\(\s*(?:\"([^\"]+)\"|'([^']+)')\s*,", code):
            cible = m.group(1) or m.group(2)
            vus.setdefault(cible, []).append(m)
        for cible, occ in vus.items():
            for m in occ[1:]:
                fin = code.find(");", m.end())
                corps = code[m.end(): fin if fin > 0 else m.end() + 800]
                if not re.search(r"immediateRender\s*:\s*false", corps):
                    warn(_ligne(code, m.start()), "fromTo repete sur " + cible + " sans immediateRender: false : seul le PREMIER fromTo d'un element "
                         "(le plus tot sur la timeline) garde le rendu immediat, les suivants (sortie...) portent immediateRender: false "
                         "(sinon gsap_repeated_fromto_without_baseline au check, et l'element saute a l'etat de depart de la sortie).")
        for m in re.finditer(r"\.set\(\s*(?:\"[^\"]+\"|'[^']+')\s*,\s*\{[^}]*\b(?:opacity|autoAlpha)\s*:\s*0\b[^}]*\}\s*,\s*0\s*\)", code):
            warn(_ligne(code, m.start()), "tl.set(..., {opacity: 0}, 0) pour cacher au depart : utilise un fromTo d'entree (immediateRender par defaut) "
                 "ou l'opacite de depart en CSS (sinon gsap_timeline_set_initial_hide au check).")

        # 7/8. medias
        for tag, a, ln in c.tags:
            if tag == "video" and "muted" not in a and a.get("data-has-audio") != "true":
                err(ln, "<video> sans muted et sans data-has-audio=\"true\" : ajoute l'un ou l'autre (la piste son est un <audio> separe).")
            if tag == "audio" and not a.get("id"):
                err(ln, "<audio> sans id : il est ignore du mixage.")
            if tag in ("video", "audio") and "crossorigin" in a:
                err(ln, "<" + tag + "> avec crossorigin : interdit sur les medias.")
            for cle in ("src", "poster", "href"):
                v = a.get(cle, "")
                if v.startswith("/") and not v.startswith("//"):
                    err(ln, cle + "=\"" + v + "\" : pas de / initial, ecris assets/... (aussi dans les sous-compositions).")
                elif re.match(r"https?://", v) and tag in ("img", "video", "audio", "source", "link"):
                    warn(ln, cle + " distant (" + v[:60] + ") : tout doit etre local, copie la ressource dans assets/.")
        for m in re.finditer(r"\b(?:video|audio|media|vid|aud)\w*\.(?:play|pause)\(|\.currentTime\s*=", code):
            err(_ligne(code, m.start()), "Ne jamais lancer, mettre en pause ni deplacer un media : le moteur s'en charge.")

        corps = erreurs + avert
        titre = "Controle statique HyperFrames : " + str(len(erreurs)) + " erreur(s), " + str(len(avert)) + " avertissement(s)."
        pied = ("Controle partiel (regles 1, 2, 3, 4, 5, 7, 8, 10 du contrat, plus placeholders et baselines GSAP). Il ne remplace pas "
                "« hyperframes check --json » avant le rendu (stacking, occlusion des textes, temps de lecture mesure).")
        if not corps:
            return titre + " Rien a signaler.\n" + pied
        return titre + "\n" + "\n".join(corps) + "\n" + pied

    async def verifier_storyboard(self, texte: str, __event_emitter__=None) -> str:
        """
        Controle un storyboard au format STORYBOARD.md (frontmatter puis un titre « ## Frame N - Titre » par
        plan, avec des puces « - duration: 4s », « - reads: ... (0.4-1.2s) », « - sound: ... »).
        Verifie que chaque plan est chronometre, calcule le temps de depart de chaque plan, compare la
        somme a la duree demandee, detecte les fenetres de lecture qui se chevauchent et verifie que chaque
        texte reste assez longtemps pour etre lu (0,5 s + 0,3 s par mot ; la derniere ligne du film au moins 2 s).

        :param texte: Le storyboard complet en Markdown.
        :return: Le minutage plan par plan puis les ERREURS et AVERTISSEMENTS.
        """
        if not texte or not texte.strip():
            return "Aucun storyboard : passe le Markdown complet dans le parametre texte."
        lignes = texte.splitlines()
        globaux = {}
        i = 0
        if lignes and lignes[0].strip() == "---":
            for i in range(1, len(lignes)):
                if lignes[i].strip() == "---":
                    break
                if ":" in lignes[i]:
                    k, v = lignes[i].split(":", 1)
                    globaux[k.strip()] = v.strip().strip("\"'")
            i += 1
        plans = []
        for n in range(i, len(lignes)):
            ligne = lignes[n]
            m = re.match(r"^#{2,3}\s*(?:Frame|Beat|Scene)\s*(\d+)?\s*[-—–:]*\s*(.*)$", ligne, re.I)
            if m:
                plans.append({"num": m.group(1) or str(len(plans) + 1), "titre": m.group(2).strip(), "cles": {}, "ligne": n + 1})
                continue
            b = re.match(r"^\s*[-*]\s*([A-Za-z_][\w]*)\s*:\s*(.*)$", ligne)
            if b and plans:
                plans[-1]["cles"][b.group(1).lower()] = b.group(2).strip()
        if not plans:
            return "Aucun plan detecte : chaque plan doit commencer par un titre « ## Frame 1 - Titre » (ou Beat / Scene)."

        erreurs, avert, tableau = [], [], []
        total = 0.0
        for p in plans:
            d = _nombre(p["cles"].get("duration", ""))
            if d is None:
                erreurs.append("ERREUR      plan " + p["num"] + " (ligne " + str(p["ligne"]) + ") : pas de duration chronometree (ex. « - duration: 4s »).")
                tableau.append("Plan " + p["num"] + " - " + p["titre"] + " : duree manquante")
                continue
            debut = total
            total += d
            tableau.append("Plan " + p["num"] + " - " + p["titre"] + " : " + format(debut, ".1f") + " -> " + format(total, ".1f") + " s (" + format(d, "g") + " s)")
            fen = []
            for segment in p["cles"].get("reads", "").split(";"):
                for a, b in re.findall(r"\(\s*(" + NUM + r")\s*[-–]\s*(" + NUM + r")\s*s?\s*\)", segment):
                    a, b = float(a), float(b)
                    fen.append((a, b))
                    texte = re.search(r"[\"“«]([^\"”»]+)[\"”»]", segment)
                    if not texte or re.search(r"\bvoulu\b", segment, re.I):
                        continue
                    mots = len(texte.group(1).split())
                    besoin = max(0.4, 0.5 + 0.3 * mots)
                    if b - a + 1e-6 < besoin:
                        erreurs.append("ERREUR      plan " + p["num"] + " : « " + texte.group(1)[:50] + " » (" + str(mots) + " mot(s)) visible "
                                       + format(b - a, "g") + " s, il faut au moins " + format(besoin, ".1f") + " s pour le lire (0,5 + 0,3 x mots). "
                                       "Allonge le plan ou coupe le texte ; si c'est voulu (compteur qui defile), ecris « voulu » dans le segment.")
            fen.sort()
            for (a1, b1), (a2, b2) in zip(fen, fen[1:]):
                if a2 < b1:
                    erreurs.append("ERREUR      plan " + p["num"] + " : fenetres reads qui se chevauchent (" + str(a1) + "-" + str(b1) + " et " + str(a2) + "-" + str(b2) + " s).")
            if fen and fen[-1][1] > d + 0.01:
                avert.append("AVERTISSEMENT plan " + p["num"] + " : une fenetre reads finit a " + str(fen[-1][1]) + " s, apres la fin du plan (" + format(d, "g") + " s).")

        dernier = plans[-1]
        fen_fin = [f for seg in dernier["cles"].get("reads", "").split(";") if not re.search(r"\bvoulu\b", seg, re.I)
                   for f in re.findall(r"\(\s*(" + NUM + r")\s*[-–]\s*(" + NUM + r")\s*s?\s*\)", seg)]
        if fen_fin and float(fen_fin[-1][1]) - float(fen_fin[-1][0]) < 2:
            avert.append("AVERTISSEMENT plan " + dernier["num"] + " : la derniere ligne du film reste moins de 2 s ; elle doit rester figee au moins 2 s jusqu'a la fin.")

        voulu = _nombre(globaux.get("duration", ""))
        if voulu is None:
            avert.append("AVERTISSEMENT frontmatter : pas de duration globale (ex. « duration: 22s »).")
        elif voulu and abs(total - voulu) > 0.1 * voulu:
            avert.append("AVERTISSEMENT duree : la somme des plans fait " + format(total, ".1f") + " s pour " + format(voulu, "g") + " s demandees (ecart > 10 %). Ajuste les plans ou la duree.")
        if total > 15:
            for p in plans:
                if "sound" not in p["cles"]:
                    avert.append("AVERTISSEMENT plan " + p["num"] + " : pas de sound (un film de plus de 15 s qui raconte a une musique et des effets sur les actions visibles, ou un silence voulu).")
                if "reads" not in p["cles"]:
                    avert.append("AVERTISSEMENT plan " + p["num"] + " : pas de reads (ce que le spectateur doit comprendre, avec ses fenetres de temps).")
        for k in ("format",):
            if k not in globaux:
                avert.append("AVERTISSEMENT frontmatter : pas de " + k + " (ex. « format: 1920x1080 »).")

        titre = "Controle du storyboard : " + str(len(plans)) + " plan(s), " + format(total, ".1f") + " s au total, " + str(len(erreurs)) + " erreur(s), " + str(len(avert)) + " avertissement(s)."
        return titre + "\n" + "\n".join(tableau) + ("\n" + "\n".join(erreurs + avert) if erreurs or avert else "\nRien a signaler.")
