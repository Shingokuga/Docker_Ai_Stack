#!/usr/bin/env python3
"""modules.py — installation modulaire de la stack (catalogue : config/modules.json).

    ./stack modules                 menu a cocher (Espace), puis applique et (re)demarre ce qu'il faut
    ./stack modules liste           modules actifs et disponibles
    ./stack modules grille [CHOIX]  grille de prix (config/tarifs.json, perso) ; CHOIX = prereglage ou liste
    ./stack modules appliquer CHOIX ecrit MODULES et COMPOSE_PROFILES dans .env, sans rien demarrer
    python3 scripts/modules.py menu --sortie FICHIER   (install.sh) ecrit le choix dans FICHIER

MODULES (.env) : prereglage (minimal, standard, premium) ou liste d'identifiants separes par des virgules.
Vide ou absent = stack installee avant les modules : tout reste actif (aucun service ne s'arrete).
Les autres scripts lisent les modules actifs par modules_actifs() / agents_exclus() / outils_exclus() /
sections_actives().
"""
import fnmatch
import json
import os
import platform
import subprocess
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOGUE = os.path.join(ROOT, "config", "modules.json")
TARIFS = os.path.join(ROOT, "config", "tarifs.json")
ENV = os.path.join(ROOT, ".env")


# ---------------------------------------------------------------- lecture
def catalogue():
    with open(CATALOGUE, encoding="utf-8") as f:
        return json.load(f)


def lire_env(chemin=ENV):
    env = {}
    try:
        with open(chemin, encoding="utf-8") as f:
            for l in f:
                l = l.rstrip("\n")
                if "=" in l and not l.lstrip().startswith("#"):
                    k, v = l.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


def tarifs():
    try:
        with open(TARIFS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def par_id(cat):
    return {m["id"]: m for m in cat["modules"]}


def developper(valeur, cat=None):
    """Prereglage ou liste -> ensemble de modules (dependances comprises). Vide -> None (installation historique)."""
    cat = cat or catalogue()
    valeur = (valeur or "").strip()
    if not valeur:
        return None
    ids = [m["id"] for m in cat["modules"]]
    choisis = set()
    for brut in valeur.split(","):
        x = brut.strip()
        if not x:
            continue
        if x in cat["prereglages"]:
            for motif in cat["prereglages"][x]["modules"]:
                choisis |= set(fnmatch.filter(ids, motif))
        elif x in ids:
            choisis.add(x)
        elif any(fnmatch.fnmatch(i, x) for i in ids):
            choisis |= set(fnmatch.filter(ids, x))
        else:
            raise ValueError("module inconnu : " + x)
    return avec_dependances(choisis, cat)


def avec_dependances(choisis, cat):
    mods = par_id(cat)
    pile, res = list(choisis), set()
    while pile:
        m = pile.pop()
        if m in res:
            continue
        res.add(m)
        pile.extend(mods[m].get("requiert", []))
    return res


def modules_actifs(env=None, cat=None):
    """Modules actifs selon MODULES du .env ; installation historique (vide) = tous."""
    cat = cat or catalogue()
    env = lire_env() if env is None else env
    res = developper(env.get("MODULES", ""), cat)
    return {m["id"] for m in cat["modules"]} if res is None else res


def _hors(cle, env=None, cat=None):
    cat = cat or catalogue()
    actifs = modules_actifs(env, cat)
    dedans, dehors = set(), set()
    for m in cat["modules"]:
        (dedans if m["id"] in actifs else dehors).update(m.get(cle, []))
    return dehors - dedans  # un element partage par un module actif reste (ex. outil conseil)


def agents_exclus(env=None, cat=None):
    return _hors("agents", env, cat)


def outils_exclus(env=None, cat=None):
    """Outils des modules non installes, plus les outils abandonnes (remplaces par Open WebUI) des que MODULES est
    choisi ; installation historique (MODULES vide) : seulement ce que _hors donne (rien)."""
    cat = cat or catalogue()
    env = lire_env() if env is None else env
    res = _hors("outils", env, cat)
    if developper(env.get("MODULES", ""), cat) is not None:
        res |= set(cat.get("outils_abandonnes", {}).get("outils", []))
    return res


def sections_actives(env=None, cat=None):
    cat = cat or catalogue()
    actifs = modules_actifs(env, cat)
    return {s for m in cat["modules"] if m["id"] in actifs for s in m.get("sections", [])}


def toutes_sections(cat=None):
    cat = cat or catalogue()
    return {s for m in cat["modules"] for s in m.get("sections", [])}


def profils_geres(cat):
    return {p for m in cat["modules"] for p in m.get("profils", [])}


def profils_de(mods, cat):
    res = []
    for m in cat["modules"]:
        if m["id"] in mods:
            for p in m.get("profils", []):
                if p == "voix-fr" and platform.machine() != "x86_64":
                    continue  # paquet neutts : x86_64 seulement
                if p not in res:
                    res.append(p)
    return res


def calculer_profils(env, cat):
    """COMPOSE_PROFILES a ecrire : jetons non geres par les modules gardes (backend de chat...), jetons geres
    recalcules. Installation historique : on ajoute seulement les profils autrefois toujours demarres."""
    actuels = [p for p in (env.get("COMPOSE_PROFILES") or "").split(",") if p.strip()]
    mods = developper(env.get("MODULES", ""), cat)
    if mods is None:
        res = list(actuels)
        for p in cat["historique"]["profils"]:
            if p not in res:
                res.append(p)
        return res
    geres = profils_geres(cat)
    res = [p for p in actuels if p not in geres]
    for p in profils_de(mods, cat):
        if p not in res:
            res.append(p)
    return res


def reglages_env(env, cat):
    """Reglages .env poses par les modules (ex. EXTRACTEUR_PDF). Installation historique : aucun."""
    mods = developper(env.get("MODULES", ""), cat)
    if mods is None:
        return {}
    res = {}
    for m in cat["modules"]:
        res.update(m.get("env", {}) if m["id"] in mods else m.get("env_sinon", {}))
    return res


# ---------------------------------------------------------------- ecriture du .env
def poser_env(cles, chemin=ENV):
    """Remplace ou ajoute des cles dans .env (droits conserves), sans toucher au reste."""
    with open(chemin, encoding="utf-8") as f:
        lignes = f.readlines()
    vues = set()
    for i, l in enumerate(lignes):
        k = l.split("=", 1)[0].strip()
        # toutes les occurrences : un .env peut contenir une cle en double (la derniere fait foi pour compose)
        if "=" in l and not l.lstrip().startswith("#") and k in cles:
            lignes[i] = "%s=%s\n" % (k, cles[k])
            vues.add(k)
    for k, v in cles.items():
        if k not in vues:
            if lignes and not lignes[-1].endswith("\n"):
                lignes[-1] += "\n"
            lignes.append("%s=%s\n" % (k, v))
    with open(chemin, "r+", encoding="utf-8") as f:
        f.seek(0)
        f.writelines(lignes)
        f.truncate()


def appliquer(valeur=None, sans_gpu=False, silencieux=False):
    """Ecrit MODULES (si donne), COMPOSE_PROFILES et les reglages des modules dans .env. Retourne (avant, apres)."""
    cat = catalogue()
    env = lire_env()
    avant = [p for p in (env.get("COMPOSE_PROFILES") or "").split(",") if p.strip()]
    cles = {}
    if valeur is not None:
        mods = developper(valeur, cat)
        if mods is not None and sans_gpu:
            gpu = {m["id"] for m in cat["modules"] if m.get("gpu")}
            retires = sorted(mods & gpu)
            if retires and not silencieux:
                print("⚠️  Sans carte graphique, modules retires : " + ", ".join(retires))
            mods = {m for m in mods if m not in gpu}
            mods = {m for m in mods if not (set(par_id(cat)[m].get("requiert", [])) - mods)}
            valeur = ",".join(sorted(mods)) if mods else "minimal"
        cles["MODULES"] = valeur
        env["MODULES"] = valeur
    apres = calculer_profils(env, cat)
    cles["COMPOSE_PROFILES"] = ",".join(apres)
    cles.update(reglages_env(env, cat))
    poser_env(cles)
    if not silencieux:
        print("✅ MODULES=" + (env.get("MODULES") or "(installation complete historique)"))
        print("✅ COMPOSE_PROFILES=" + cles["COMPOSE_PROFILES"])
    return avant, apres


# ---------------------------------------------------------------- grille de prix
def euros(x):
    return ("%d" % x if float(x).is_integer() else "%.2f" % x).replace(".", ",") if x is not None else "—"


def grille(mods, cat=None, sortie=None):
    cat = cat or catalogue()
    t = tarifs()
    lignes = []
    mods = sorted(mods, key=lambda i: [m["id"] for m in cat["modules"]].index(i))
    dev = (t or {}).get("devise", "€")
    tot_i = tot_m = 0
    def ligne(nom, cle):
        nonlocal tot_i, tot_m
        p = ((t or {}).get("modules", {}).get(cle) if cle != "socle" else (t or {}).get("socle")) or {}
        i, m = p.get("installation"), p.get("mensuel")
        tot_i += i or 0
        tot_m += m or 0
        lignes.append("| %s | %s | %s |" % (nom, euros(i), euros(m)))
    ligne(cat["socle"]["nom"], "socle")
    mm = par_id(cat)
    for categorie in cat["categories"]:
        for i in mods:
            if mm[i]["categorie"] == categorie["id"]:
                nom = mm[i]["nom"] if categorie["id"] != "modeles" else "Modèles de demande : " + mm[i]["nom"]
                ligne(nom, i)
    texte = ["| Élément | Installation (%s HT) | Mensuel (%s HT) |" % (dev, dev), "|---|---:|---:|"] + lignes
    texte.append("| **Total** | **%s** | **%s** |" % (euros(tot_i), euros(tot_m)))
    gpu = [mm[i]["nom"] for i in mods if mm[i].get("gpu")]
    disque = sum(mm[i].get("disque_go", 0) for i in mods)
    pied = []
    if gpu:
        pied.append("Carte graphique nécessaire pour : " + ", ".join(gpu) + ".")
    if disque:
        pied.append("Disque supplémentaire pour les modèles : environ %d Go." % disque)
    if t is None:
        pied.append("Prix absents : créez config/tarifs.json (voir config/tarifs.exemple.json).")
    elif t.get("note"):
        pied.append(t["note"])
    doc = "\n".join(texte + [""] + pied)
    if sortie:
        with open(sortie, "w", encoding="utf-8") as f:
            f.write("# Modules installés — %s\n\n%s\n" % (date.today().isoformat(), doc))
    return doc


# ---------------------------------------------------------------- menu a cocher
def menu(choix_initial, cat=None, sans_gpu=False):
    """Liste a cocher dans le terminal (curses, sans dependance). Retourne l'ensemble choisi, ou None si annule."""
    import curses
    cat = cat or catalogue()
    mm = par_id(cat)
    choisis = set(choix_initial)
    lignes = []  # (type, valeur)
    for c in cat["categories"]:
        lignes.append(("titre", c["nom"]))
        for m in cat["modules"]:
            if m["categorie"] == c["id"]:
                lignes.append(("module", m["id"]))
    selectionnables = [i for i, (t, _) in enumerate(lignes) if t == "module"]
    t = tarifs()

    def bloque(mid):
        return sans_gpu and mm[mid].get("gpu")

    def cocher(mid, oui):
        if oui:
            if bloque(mid):
                return
            for d in avec_dependances({mid}, cat):
                if not bloque(d):
                    choisis.add(d)
        else:
            choisis.discard(mid)
            change = True
            while change:  # retire ce qui dependait du module decoche
                change = False
                for x in list(choisis):
                    if set(mm[x].get("requiert", [])) - choisis:
                        choisis.discard(x)
                        change = True

    def totaux():
        if not t:
            return ""
        i = (t.get("socle") or {}).get("installation", 0) or 0
        m = (t.get("socle") or {}).get("mensuel", 0) or 0
        for x in choisis:
            p = t.get("modules", {}).get(x) or {}
            i += p.get("installation", 0) or 0
            m += p.get("mensuel", 0) or 0
        return "  Total : %s %s installation, %s %s/mois" % (euros(i), t.get("devise", "€"), euros(m), t.get("devise", "€"))

    def boucle(ecran):
        curses.curs_set(0)
        pos, haut = 0, 0
        message = ""
        while True:
            ecran.erase()
            h, w = ecran.getmaxyx()
            entete = ["Modules à installer — Espace : cocher/décocher   Entrée : valider   q : annuler",
                      "Prérèglages : m = minimal, s = standard, p = premium" + ("   (sans carte graphique : modules GPU grisés)" if sans_gpu else ""),
                      "Le socle (chat, recherche web simple, lecture de documents) est toujours installé." + totaux()]
            for k, l in enumerate(entete):
                ecran.addnstr(k, 0, l, w - 1, curses.A_BOLD if k == 0 else 0)
            zone = h - len(entete) - 3
            cible = selectionnables[pos]
            if cible < haut:
                haut = cible - 1 if cible > 0 and lignes[cible - 1][0] == "titre" else cible
            if cible >= haut + zone:
                haut = cible - zone + 1
            haut = max(0, haut)
            for k, (typ, val) in enumerate(lignes[haut:haut + zone]):
                y = len(entete) + 1 + k
                if typ == "titre":
                    ecran.addnstr(y, 0, "— " + val + " —", w - 1, curses.A_UNDERLINE)
                    continue
                m = mm[val]
                coche = "[x]" if val in choisis else ("[-]" if bloque(val) else "[ ]")
                prix = ""
                if t and t.get("modules", {}).get(val):
                    p = t["modules"][val]
                    dev = t.get("devise", "€")
                    prix = "  (%s %s + %s %s/mois)" % (euros(p.get("installation")), dev, euros(p.get("mensuel")), dev)
                req = ("  nécessite : " + ", ".join(mm[r]["nom"] for r in m["requiert"])) if m.get("requiert") else ""
                texte = "  %s %s%s%s%s" % (coche, m["nom"], prix, req, (" — " + m["description"]) if m.get("description") else "")
                attr = curses.A_REVERSE if haut + k == cible else (curses.A_DIM if bloque(val) else 0)
                ecran.addnstr(y, 0, texte, w - 1, attr)
            if message:
                ecran.addnstr(h - 1, 0, message, w - 1, curses.A_BOLD)
            ecran.refresh()
            c = ecran.getch()
            message = ""
            if c in (curses.KEY_DOWN, ord("j")):
                pos = min(pos + 1, len(selectionnables) - 1)
            elif c in (curses.KEY_UP, ord("k")):
                pos = max(pos - 1, 0)
            elif c == curses.KEY_NPAGE:
                pos = min(pos + 10, len(selectionnables) - 1)
            elif c == curses.KEY_PPAGE:
                pos = max(pos - 10, 0)
            elif c == ord(" "):
                mid = lignes[selectionnables[pos]][1]
                if bloque(mid):
                    message = "Ce module a besoin d'une carte graphique."
                else:
                    cocher(mid, mid not in choisis)
            elif c in (ord("m"), ord("s"), ord("p")):
                nom = {ord("m"): "minimal", ord("s"): "standard", ord("p"): "premium"}[c]
                choisis.clear()
                for x in developper(nom, cat):
                    if not bloque(x):
                        choisis.add(x)
                choisis.difference_update({x for x in list(choisis) if set(mm[x].get("requiert", [])) - choisis})
                message = "Prérèglage « %s » appliqué." % nom
            elif c in (10, 13, curses.KEY_ENTER):
                return set(choisis)
            elif c in (ord("q"), 27):
                return None

    return curses.wrapper(boucle)


def menu_texte(choix_initial, cat=None, sans_gpu=False):
    """Repli sans curses (terminal non interactif ou trop petit) : numeros a basculer."""
    cat = cat or catalogue()
    mm = par_id(cat)
    choisis = set(choix_initial)
    ordre = [m["id"] for m in cat["modules"] if not (sans_gpu and m.get("gpu"))]
    while True:
        for n, mid in enumerate(ordre, 1):
            print("%3d [%s] %s" % (n, "x" if mid in choisis else " ", mm[mid]["nom"]))
        r = input("Numeros a basculer (ex. 3 7), m/s/p pour un prereglage, Entree pour valider : ").strip()
        if not r:
            return avec_dependances(choisis, cat)
        if r in ("m", "s", "p"):
            choisis = developper({"m": "minimal", "s": "standard", "p": "premium"}[r], cat) - (
                {m["id"] for m in cat["modules"] if m.get("gpu")} if sans_gpu else set())
            continue
        for x in r.split():
            if x.isdigit() and 1 <= int(x) <= len(ordre):
                choisis ^= {ordre[int(x) - 1]}


def valeur_de(mods, cat):
    """Ensemble -> valeur MODULES lisible : nom du prereglage s'il correspond exactement, sinon la liste."""
    for nom in ("minimal", "standard", "premium"):
        if developper(nom, cat) == set(mods):
            return nom
    return ",".join(m["id"] for m in cat["modules"] if m["id"] in mods)


# ---------------------------------------------------------------- application a une stack qui tourne
def stack_test(env):
    return (env.get("STACK") or "").strip().lower() == "test"


def demarrer(avant, apres):
    """Arrete les services des profils retires, demarre ceux des profils ajoutes, puis outils, agents, modeles."""
    env = lire_env()
    if stack_test(env):
        print("ℹ  STACK=test : aucun service demarre ni arrete ici (instance de test). .env mis a jour seulement.")
        return 0
    base = ["docker", "compose", "--env-file", "versions.env", "--env-file", ".env"]
    retires = [p for p in avant if p not in apres]
    if retires:
        prof = []
        for p in retires:
            prof += ["--profile", p]
        r = subprocess.run(base + prof + ["config", "--services"], cwd=ROOT, capture_output=True, text=True)
        actifs = set(subprocess.run(base + ["config", "--services"], cwd=ROOT, capture_output=True, text=True).stdout.split())
        a_arreter = [s for s in r.stdout.split() if s not in actifs]
        if a_arreter:
            print("ℹ  Arret des services retires : " + ", ".join(a_arreter))
            subprocess.run(base + prof + ["rm", "-sf"] + a_arreter, cwd=ROOT)
    print("ℹ  Demarrage des services des modules actifs…")
    rc = subprocess.run(base + ["up", "-d"], cwd=ROOT).returncode
    for etape in (["scripts/create-webui-tools.py"], ["scripts/create-webui-agents.py"], ["scripts/create-webui-prompts.py"]):
        rc |= subprocess.run([sys.executable] + etape, cwd=ROOT).returncode
    return rc


# ---------------------------------------------------------------- ligne de commande
def main(argv):
    cat = catalogue()
    cmd = argv[0] if argv else "menu"
    args = argv[1:]
    env = lire_env()
    sans_gpu = "--sans-gpu" in args
    args = [a for a in args if a != "--sans-gpu"]
    sortie = None
    if "--sortie" in args:
        i = args.index("--sortie")
        sortie = args[i + 1]
        del args[i:i + 2]

    if cmd == "liste":
        actifs = modules_actifs(env, cat)
        print("MODULES=" + (env.get("MODULES") or "(vide : installation complete historique)"))
        for c in cat["categories"]:
            print("\n" + c["nom"])
            for m in cat["modules"]:
                if m["categorie"] == c["id"]:
                    print("  [%s] %-28s %s" % ("x" if m["id"] in actifs else " ", m["id"], m["nom"]))
        print("\nPrereglages : " + ", ".join(cat["prereglages"]))
        return 0
    if cmd == "grille":
        mods = developper(args[0], cat) if args else modules_actifs(env, cat)
        print(grille(mods or set(), cat, sortie))
        if sortie:
            print("\n✅ Grille ecrite dans " + sortie)
        return 0
    if cmd == "actifs":
        print(",".join(sorted(modules_actifs(env, cat))))
        return 0
    if cmd == "profils":
        e = dict(env)
        if args:
            e["MODULES"] = args[0]
        print(",".join(calculer_profils(e, cat)))
        return 0
    if cmd == "migrer":
        # Appele par ./stack a chaque commande : installation historique sans les nouveaux profils -> on les ajoute.
        if (env.get("MODULES") or "").strip() or not os.path.exists(ENV):
            return 0
        if calculer_profils(env, cat) != [p for p in (env.get("COMPOSE_PROFILES") or "").split(",") if p.strip()]:
            appliquer(None, silencieux=True)
        return 0
    if cmd == "appliquer":
        if not args:
            print("Usage : modules.py appliquer <minimal|standard|premium|liste>", file=sys.stderr)
            return 2
        appliquer(args[0], sans_gpu=sans_gpu)
        return 0
    if cmd == "menu":
        depart = developper(env.get("MODULES", ""), cat)
        if depart is None:
            depart = developper("standard", cat)
        if sans_gpu:
            depart = {m for m in depart if not par_id(cat)[m].get("gpu")}
        try:
            choix = menu(depart, cat, sans_gpu) if sys.stdin.isatty() else menu_texte(depart, cat, sans_gpu)
        except Exception:  # terminal trop petit ou sans curses
            choix = menu_texte(depart, cat, sans_gpu)
        if choix is None:
            print("Annule : rien n'a change.")
            return 1
        valeur = valeur_de(choix, cat)
        print("\nModules choisis : " + valeur + "\n")
        print(grille(choix, cat))
        if sortie:  # install.sh : il ecrit lui-meme le .env
            with open(sortie, "w", encoding="utf-8") as f:
                f.write(valeur + "\n")
            return 0
        if input("\nAppliquer maintenant (services demarres ou arretes, agents et modeles mis a jour) ? (o/n) : ").strip().lower() not in ("o", "oui"):
            print("Rien n'a change.")
            return 1
        avant, apres = appliquer(valeur, sans_gpu=sans_gpu)
        return demarrer(avant, apres)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
