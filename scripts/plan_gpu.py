#!/usr/bin/env python3
"""Planificateur multi-GPU : arbre de decision moteur -> modele -> placement, en questions (install.sh) ou sans question.

Ordre des questions (chaque reponse a sa valeur par defaut, a confirmer) :
  1. politique de licences    apache | permissive | ouverte
  2. moteur                   basalt | sglang (seuls ceux que les cartes et la licence autorisent)
  3. profil                   debit (beaucoup d'utilisateurs) | puissance (le plus gros modele qui tient)
  4. modele                   menu filtre par licence, moteur et VRAM ; recommandation selon le profil
  5. precision                variantes du modele qui tiennent sur ces cartes
  6. mode                     Basalt : pool | peer | split | seule ; SGLang : copies | tp
  7. nombre de cartes         pour le modele (le reste peut aller a l'image)
  8. requetes simultanees     par copie, et contexte en tokens
  9. cartes libres            image (ComfyUI) ou rien

Usage :
  plan_gpu.py --interactif --sortie plan.json                     questions dans le terminal
  plan_gpu.py --politique permissive --moteur basalt --profil debit --sortie plan.json   sans question
  options : --modele ID --precision P --mode M --cartes N --requetes R --contexte C --image oui|non --csv F (faux inventaire)

Le plan (JSON) dit quelles cartes servent a quoi ; il ne demarre rien. La verification fine de la memoire (cache KV)
se fait au moment d'appliquer le plan (basalt --gpu-plan) et par la calibration.
"""
import argparse
import json
import math
import os
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import catalogue_modeles as cm  # noqa: E402
import gpu_inventaire as gi  # noqa: E402

REQUETES_DEFAUT = {"basalt": 32, "sglang": 32}
CONTEXTE_DEFAUT = 32768
MAX_RUNNING_BASALT = 64
PROFILS = ("debit", "puissance")
MODELES_DEBIT = ("qwen4-35b-a3b", "qwen3.6-35b-a3b", "gemma-4-26b-a4b", "inkling-2-mini")


class PlanInvalide(ValueError):
    pass


# ---------------------------------------------------------------- arbre de decision (fonctions pures)

def modeles_autorises(cat, politique, moteur):
    return [m for m in cat["modeles"] if cm.licence_autorisee(m["licence"], politique) and m.get(moteur)]


def variantes_placables(cat, m, moteur, inv):
    """Placements par precision (le meilleur placement de chaque variante), dans l'ordre du catalogue."""
    vus, sortie = set(), []
    for p in cm.placements(cat, m, moteur, inv):
        if p["precision"] not in vus:
            vus.add(p["precision"])
            sortie.append(p)
    return sortie


def recommander_modele(cat, inv, politique, moteur, profil):
    """Debit : le premier modele rapide qui tient sur UNE carte (pool / copies sur toutes les cartes).
    Puissance : le plus gros modele (en poids) qui a un placement, sans experts en RAM si possible."""
    candidats = {m["id"]: m for m in modeles_autorises(cat, politique, moteur)}
    if profil == "debit":
        for mid in MODELES_DEBIT:
            m = candidats.get(mid)
            if m and any(p["cartes_par_copie"] == 1 and p["mode"] in ("pool", "copies") for p in variantes_placables(cat, m, moteur, inv)):
                return mid
    meilleurs = []
    for m in candidats.values():
        for p in variantes_placables(cat, m, moteur, inv):
            en_ram = any("en RAM" in n for n in p["notes"])
            meilleurs.append((not en_ram, p["vram_poids_go"], m["id"]))
    if not meilleurs:
        return None
    return max(meilleurs)[2]


def precision_par_defaut(vs, profil):
    """Debit : la plus legere qui tient sur une carte. Puissance : la meilleure qualite sans experts en RAM."""
    if profil == "debit":
        def lent(v):
            return any("Marlin" in n for n in v["notes"])
        une = [v["precision"] for v in vs if v["cartes_par_copie"] == 1 and not lent(v)]
        une = une or [v["precision"] for v in vs if v["cartes_par_copie"] == 1]
        return une[-1] if une else vs[-1]["precision"]
    sans_ram = [v["precision"] for v in vs if not any("en RAM" in n for n in v["notes"])]
    return sans_ram[0] if sans_ram else vs[0]["precision"]


def modes_possibles(cat, m, moteur, inv, precision):
    """Modes valides pour une variante : {mode: (cartes_min, cartes_max, pas)}. pas = tp (SGLang) ou 1."""
    n = inv["nombre"]
    placements = [p for p in cm.placements(cat, m, moteur, inv) if p["precision"] == precision]
    if not placements:
        return {}
    besoin = _besoin_cartes(cat, m, moteur, inv, precision)
    modes = {}
    if moteur == "basalt":
        b = m["basalt"]
        if besoin <= 1:
            modes["pool"] = (1, n, 1)
        for mode in ("peer", "split"):
            maxi = min(b["modes"].get(mode, 0), n)
            mini = max(2, besoin)
            if maxi >= mini:
                modes[mode] = (mini, maxi, 1)
            elif maxi >= 2 and b.get("experts_en_ram"):
                modes[mode] = (2, maxi, 1)
        if n == 1 and besoin > 1 and b.get("experts_en_ram"):
            modes["seule"] = (1, 1, 1)
    else:
        if besoin <= 1:
            modes["copies"] = (1, n, 1)
        tp = 2
        while tp <= n:
            if tp >= besoin:
                modes.setdefault("tp", (tp, n, tp))
            tp *= 2
    return modes


def _besoin_cartes(cat, m, moteur, inv, precision):
    carte_go = inv["vram_min_mib"] * 1.048576 / 1000
    utile = carte_go * cm.PART_POIDS[moteur]
    for v in cm._variantes(m, moteur, set(inv["familles"]), cat):
        if v["precision"] == precision:
            return max(1, math.ceil(v["vram_go"] / utile))
    return 10 ** 6


def construire_plan(cat, inv, choix):
    """Valide les choix et renvoie le plan. Leve PlanInvalide avec un message clair sinon."""
    politique, moteur = choix["politique"], choix["moteur"]
    if moteur not in cm.moteurs_possibles(cat, inv, politique):
        raise PlanInvalide(f"moteur {moteur} impossible ici (cartes : {', '.join(inv['familles']) or 'aucune'}, politique {politique})")
    modeles = {m["id"]: m for m in modeles_autorises(cat, politique, moteur)}
    m = modeles.get(choix["modele"])
    if not m:
        raise PlanInvalide(f"modele {choix['modele']} absent ou interdit par la politique {politique} avec {moteur}")
    modes = modes_possibles(cat, m, moteur, inv, choix["precision"])
    if not modes:
        raise PlanInvalide(f"{m['nom']} en {choix['precision']} ne tient pas sur ces cartes avec {moteur}")
    mode = choix["mode"]
    if mode not in modes:
        raise PlanInvalide(f"mode {mode} impossible pour {m['nom']} {choix['precision']} (possibles : {', '.join(modes)})")
    mini, maxi, pas = modes[mode]
    cartes = choix["cartes"]
    if not mini <= cartes <= maxi:
        raise PlanInvalide(f"{mode} : entre {mini} et {maxi} cartes (demande : {cartes})")
    if mode == "tp":
        tp = choix.get("tp") or pas
        if tp < pas or tp & (tp - 1) or cartes % tp:
            raise PlanInvalide(f"tp {tp} invalide : puissance de 2, au moins {pas}, et diviseur du nombre de cartes ({cartes})")
        copies, cartes_par_copie = cartes // tp, tp
    elif mode in ("pool", "copies"):
        copies, cartes_par_copie = cartes, 1
    else:
        copies, cartes_par_copie = 1, cartes
    requetes = choix["requetes"]
    if requetes < 1 or (moteur == "basalt" and requetes > MAX_RUNNING_BASALT):
        raise PlanInvalide(f"requetes simultanees par copie : entre 1 et {MAX_RUNNING_BASALT if moteur == 'basalt' else 'illimite'}")
    contexte = choix["contexte"]
    if not 2048 <= contexte <= m["contexte_max"]:
        raise PlanInvalide(f"contexte entre 2048 et {m['contexte_max']} tokens pour {m['nom']}")

    indices = [c["index"] for c in inv["cartes"]]
    cartes_modele = indices[:cartes]
    libres = indices[cartes:]
    image = choix.get("image", "non") == "oui"
    placement = next(p for p in cm.placements(cat, m, moteur, inv) if p["precision"] == choix["precision"])
    variante = placement["variante"]
    notes = [n for n in placement["notes"] if "libre" not in n]
    if image and not libres:
        notes.append("image : aucune carte libre, ComfyUI partagera une carte du modele (moins de place pour le contexte)")
    return {
        "version": 1,
        "politique": politique,
        "moteur": moteur,
        "profil": choix.get("profil"),
        "modele": {"id": m["id"], "nom": m["nom"], "licence": m["licence"], "precision": choix["precision"],
                   "variante": variante, "depot": placement["depot"]},
        "mode": mode,
        "cartes_modele": cartes_modele,
        "cartes_par_copie": cartes_par_copie,
        "copies": copies,
        "requetes_par_copie": requetes,
        "requetes_totales": requetes * copies,
        "contexte": contexte,
        "image": {"active": image, "cartes": libres[:1] if image and libres else ([cartes_modele[0]] if image else [])},
        "cartes_libres": libres[1:] if image and libres else libres,
        "inventaire": {"nombre": inv["nombre"], "modele": inv["modele"], "familles": inv["familles"]},
        "notes": notes,
    }


def resume(plan):
    lignes = [
        f"Moteur : {plan['moteur']}   politique de licences : {plan['politique']}",
        f"Modele : {plan['modele']['nom']} ({plan['modele']['licence']}), {plan['modele']['precision']} : {plan['modele']['variante']}",
        f"Placement : {plan['mode']}, {plan['copies']} copie(s) x {plan['cartes_par_copie']} carte(s)  -> cartes {plan['cartes_modele']}",
        f"Capacite : {plan['requetes_par_copie']} requetes par copie = {plan['requetes_totales']} simultanees, contexte {plan['contexte']} tokens",
    ]
    if plan["image"]["active"]:
        lignes.append(f"Image (ComfyUI) : carte {plan['image']['cartes']}")
    if plan["cartes_libres"]:
        lignes.append(f"Cartes libres : {plan['cartes_libres']}")
    for n in plan["notes"]:
        lignes.append(f"  ! {n}")
    return "\n".join(lignes)


# ---------------------------------------------------------------- questions

def demander(question, choix=None, defaut=None, entier=False):
    while True:
        suffixe = f" [{defaut}]" if defaut is not None else ""
        try:
            r = input(f"{question}{suffixe} : ").strip()
        except EOFError:
            r = ""
        if not r and defaut is not None:
            r = str(defaut)
        if entier:
            try:
                return int(r)
            except ValueError:
                print("  -> un nombre entier")
                continue
        if choix is None or r in choix:
            return r
        print(f"  -> au choix : {' / '.join(choix)}")


def interactif(cat, inv, pre):
    print(f"\nCartes detectees : {inv['nombre']} x {inv['modele']} ({inv['raison']})")
    politique = pre.politique or demander(
        "Politique de licences (apache = Apache 2.0 seul ; permissive = + MIT/BSD ; ouverte = tout, licences propres a lire)",
        cm.POLITIQUES, "permissive")
    moteurs = cm.moteurs_possibles(cat, inv, politique)
    if not moteurs:
        raise PlanInvalide("aucun moteur possible (pas de carte compatible, ou Basalt exclu par la licence sur des cartes qu'il est seul a servir)")
    moteur = pre.moteur or (moteurs[0] if len(moteurs) == 1 else demander("Moteur", moteurs, moteurs[0]))
    profil = pre.profil or demander("Profil (debit = beaucoup d'utilisateurs ; puissance = le plus gros modele)", PROFILS, "debit")

    modeles = modeles_autorises(cat, politique, moteur)
    recommande = recommander_modele(cat, inv, politique, moteur, profil)
    print(f"\nModeles possibles avec {moteur} :")
    menu = []
    for m in modeles:
        vs = variantes_placables(cat, m, moteur, inv)
        if not vs:
            continue
        menu.append(m["id"])
        meilleur = vs[0]
        marque = "  <- recommande" if m["id"] == recommande else ""
        print(f"  {len(menu)}. {m['nom']:<28} {m['licence']:<26} {meilleur['vram_poids_go']:>6} Go  {meilleur['mode']} "
              f"{meilleur['cartes_par_copie']} carte(s){marque}")
    if not menu:
        raise PlanInvalide("aucun modele ne tient sur ces cartes")
    if pre.modele:
        mid = pre.modele
    else:
        n = demander("Numero du modele", [str(i) for i in range(1, len(menu) + 1)], menu.index(recommande) + 1 if recommande in menu else 1)
        mid = menu[int(n) - 1]
    m = next(x for x in modeles if x["id"] == mid)

    vs = variantes_placables(cat, m, moteur, inv)
    precisions = [v["precision"] for v in vs]
    if pre.precision:
        precision = pre.precision
    elif len(precisions) == 1:
        precision = precisions[0]
    else:
        print("\nPrecisions (de la meilleure qualite a la plus compressee) :")
        for v in vs:
            note = f"  ({'; '.join(x for x in v['notes'] if 'libre' not in x)})" if any("libre" not in x for x in v["notes"]) else ""
            print(f"  {v['precision']:<8} {v['vram_poids_go']:>6} Go  {v['mode']} {v['cartes_par_copie']} carte(s){note}")
        precision = demander("Precision", precisions, precision_par_defaut(vs, profil))

    modes = modes_possibles(cat, m, moteur, inv, precision)
    print("\nModes de placement :")
    explications = {
        "pool": "une copie complete par carte, Basalt repartit les requetes (le plus de debit)",
        "peer": "une copie : la carte principale calcule, les autres tiennent des experts ou des couches",
        "split": "une copie : les couches sont reparties entre les cartes",
        "seule": "une seule carte, une partie des experts en RAM (lent)",
        "copies": "une copie complete par carte, derriere un routeur (le plus de debit)",
        "tp": "chaque copie est repartie sur plusieurs cartes (tensor parallel)",
    }
    for mode, (mini, maxi, pas) in modes.items():
        bornes = f"{mini} a {maxi} cartes" + (f", par {pas}" if mode == "tp" else "")
        print(f"  {mode:<7} {bornes:<22} {explications[mode]}")
    defaut_mode = "pool" if "pool" in modes else "copies" if "copies" in modes else next(iter(modes))
    mode = pre.mode or demander("Mode", list(modes), defaut_mode)
    mini, maxi, pas = modes[mode]
    image = pre.image or demander("Generation d'images (ComfyUI)", ("oui", "non"), "oui")
    defaut_cartes = maxi if mode in ("pool", "copies", "tp") else mini
    if image == "oui" and mode in ("pool", "copies") and maxi > 1:
        defaut_cartes = maxi - 1  # une carte pour l'image
    cartes = pre.cartes or demander(f"Nombre de cartes pour le modele ({mini} a {maxi})", defaut=defaut_cartes, entier=True)
    tp = None
    if mode == "tp":
        tp = pre.tp or demander("Cartes par copie (tp)", defaut=pas, entier=True)
    requetes = pre.requetes or demander("Requetes simultanees par copie", defaut=REQUETES_DEFAUT[moteur], entier=True)
    contexte = pre.contexte or demander("Contexte (tokens)", defaut=min(CONTEXTE_DEFAUT, m["contexte_max"]), entier=True)
    return {"politique": politique, "moteur": moteur, "profil": profil, "modele": mid, "precision": precision,
            "mode": mode, "cartes": cartes, "tp": tp, "requetes": requetes, "contexte": contexte, "image": image}


def sans_question(cat, inv, a):
    politique = a.politique or "permissive"
    moteurs = cm.moteurs_possibles(cat, inv, politique)
    if not moteurs:
        raise PlanInvalide("aucun moteur possible sur ces cartes")
    moteur = a.moteur or moteurs[0]
    profil = a.profil or "debit"
    mid = a.modele or recommander_modele(cat, inv, politique, moteur, profil)
    if not mid:
        raise PlanInvalide("aucun modele ne tient sur ces cartes")
    m = next((x for x in cat["modeles"] if x["id"] == mid), None)
    if m is None:
        raise PlanInvalide(f"modele inconnu : {mid}")
    vs = variantes_placables(cat, m, moteur, inv)
    if not vs:
        raise PlanInvalide(f"{m['nom']} ne tient pas sur ces cartes avec {moteur}")
    precision = a.precision or precision_par_defaut(vs, profil)
    modes = modes_possibles(cat, m, moteur, inv, precision)
    if not modes:
        raise PlanInvalide(f"{m['nom']} en {precision} ne tient pas sur ces cartes")
    mode = a.mode or ("pool" if "pool" in modes else "copies" if "copies" in modes else next(iter(modes)))
    mini, maxi, pas = modes.get(mode, (0, 0, 1))
    image = a.image or "non"
    cartes = a.cartes or (maxi - 1 if image == "oui" and mode in ("pool", "copies") and maxi > 1 else maxi if mode in ("pool", "copies", "tp") else mini)
    return {"politique": politique, "moteur": moteur, "profil": profil, "modele": mid, "precision": precision,
            "mode": mode, "cartes": cartes, "tp": a.tp or (pas if mode == "tp" else None),
            "requetes": a.requetes or REQUETES_DEFAUT[moteur],
            "contexte": a.contexte or min(CONTEXTE_DEFAUT, m["contexte_max"]), "image": image}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--interactif", action="store_true")
    p.add_argument("--csv", help="faux inventaire nvidia-smi (tests)")
    p.add_argument("--sortie", help="fichier du plan (JSON)")
    p.add_argument("--politique", choices=cm.POLITIQUES)
    p.add_argument("--moteur", choices=("basalt", "sglang"))
    p.add_argument("--profil", choices=PROFILS)
    p.add_argument("--modele")
    p.add_argument("--precision")
    p.add_argument("--mode", choices=("pool", "peer", "split", "seule", "copies", "tp"))
    p.add_argument("--cartes", type=int)
    p.add_argument("--tp", type=int)
    p.add_argument("--requetes", type=int)
    p.add_argument("--contexte", type=int)
    p.add_argument("--image", choices=("oui", "non"))
    a = p.parse_args()

    cat = cm.charger()
    if a.csv:
        with open(a.csv, encoding="utf-8") as f:
            inv = gi.inventaire(gi.lire_lignes(f.read()))
    else:
        inv = gi.inventaire(gi.lire_machine())
    try:
        while True:
            choix = interactif(cat, inv, a) if a.interactif else sans_question(cat, inv, a)
            try:
                plan = construire_plan(cat, inv, choix)
            except PlanInvalide as e:
                if not a.interactif:
                    raise
                print(f"\n  -> {e}\n  On reprend.\n")
                for k in ("politique", "moteur", "profil", "modele", "precision", "mode", "cartes", "tp", "requetes", "contexte", "image"):
                    setattr(a, k, None)  # les valeurs passees en option ont mene ici : on repose toutes les questions
                continue
            print("\n=== Plan GPU ===\n" + resume(plan))
            if a.interactif and demander("\nConfirmer ce plan ?", ("o", "n"), "o") != "o":
                print("On reprend.\n")
                continue
            break
    except PlanInvalide as e:
        print(f"Plan impossible : {e}", file=sys.stderr)
        return 2
    if a.sortie:
        with open(a.sortie, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)
        print(f"\nPlan ecrit : {a.sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
