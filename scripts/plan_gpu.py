#!/usr/bin/env python3
"""Planificateur multi-GPU : arbre de decision moteur -> modele -> placement, en questions (install.sh) ou sans question.

Ordre des questions (chaque reponse a sa valeur par defaut, a confirmer) :
  1. politique de licences    apache | permissive | ouverte
  2. moteur                   basalt | sglang (seuls ceux que les cartes et la licence autorisent)
  3. profil                   debit (beaucoup d'utilisateurs) | puissance (le plus gros modele qui tient)
  3b. images                  non | partagee | dediee (combien de cartes, une instance ComfyUI par carte)
                              + memoire ComfyUI : auto | highvram | gpu-only. Avant le modele : ces cartes lui sont retirees.
  4. modele                   menu filtre par licence, moteur et VRAM ; recommandation selon le profil
  5. precision                variantes du modele qui tiennent sur ces cartes
  6. mode                     Basalt : pool | peer | split | seule ; SGLang : copies | tp
  7. nombre de cartes         pour le modele (le reste peut aller a l'image)
  8. requetes simultanees     par copie, et contexte en tokens
  9. second modele            s'il reste des cartes : memes questions (4 a 8) ; le plan dit lequel est rapide / puissant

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


# Explication de chaque mode, affichee entre parentheses dans les questions et dans le plan.
MODES = {
    "pool": "une copie complete du modele par carte ; Basalt repartit les requetes : le plus de debit",
    "peer": "une seule copie ; la carte principale calcule, les autres tiennent des experts ou des couches : pour un gros modele",
    "split": "une seule copie ; les couches sont reparties entre les cartes : pour un gros modele",
    "seule": "une seule carte, une partie des experts en RAM : lent, en dernier recours",
    "copies": "une copie complete du modele par carte, derriere un routeur : le plus de debit",
    "tp": "chaque copie est repartie sur plusieurs cartes (tensor parallel) : pour un modele trop gros pour une carte",
}
# Images (ComfyUI). Un processus ComfyUI fait tourner un modele sur UNE carte : plusieurs cartes dediees = une instance
# par carte (plusieurs images en parallele). Repartir un modele d'image sur plusieurs cartes demande des extensions
# tierces : pas propose ici.
IMAGES = {
    "non": "pas de generation d'images",
    "partagee": "ComfyUI sur une carte du modele de chat : moins de place pour le contexte",
    "dediee": "une ou plusieurs cartes rien que pour les images (une instance ComfyUI par carte)",
}
# Modes memoire de ComfyUI (comfy/cli_args.py). --normalvram n'existe plus et --lowvram est sans effet avec la gestion
# dynamique de la VRAM (le defaut) : seuls ces trois choix changent quelque chose.
IMAGE_MEMOIRES = {
    "auto": "gestion dynamique de ComfyUI, modeles decharges en RAM apres usage (reglage actuel de la stack)",
    "highvram": "les modeles d'image restent en VRAM entre deux images : plus rapide, carte dediee",
    "gpu-only": "tout reste sur la carte, encodeurs de texte compris : le plus rapide, grande carte dediee",
}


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


def recommander_modele(cat, inv, politique, moteur, profil, exclure=()):
    """Debit : le premier modele rapide qui tient sur UNE carte (pool / copies sur toutes les cartes).
    Puissance : le plus gros modele (en poids) qui a un placement, sans experts en RAM si possible."""
    candidats = {m["id"]: m for m in modeles_autorises(cat, politique, moteur) if m["id"] not in exclure}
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


def sous_inventaire(inv, nombre):
    """Inventaire limite aux premieres cartes (les dernieres vont aux images)."""
    return gi.inventaire(inv["cartes"][:nombre])


def valider_image(inv, choix):
    """(mode, cartes reservees aux images, memoire) ; leve PlanInvalide si incoherent."""
    n = inv["nombre"]
    image = choix.get("image") or "non"
    if image == "oui":  # raccourci : une carte dediee s'il y en a plusieurs, sinon partagee
        image = "dediee" if n > 1 else "partagee"
    if image not in IMAGES:
        raise PlanInvalide(f"images : {' / '.join(IMAGES)}")
    reservees = 0
    if image == "dediee":
        reservees = choix.get("image_cartes") or 1
        if n < 2:
            raise PlanInvalide("une seule carte : les images ne peuvent qu'etre partagees avec le modele de chat")
        if not 1 <= reservees <= n - 1:
            raise PlanInvalide(f"images dediees : entre 1 et {n - 1} carte(s) (il faut en laisser au modele de chat)")
    memoire = choix.get("image_memoire") or ("highvram" if image == "dediee" else "auto")
    if memoire not in IMAGE_MEMOIRES:
        raise PlanInvalide(f"memoire ComfyUI : {' / '.join(IMAGE_MEMOIRES)}")
    if image == "partagee" and memoire != "auto":
        raise PlanInvalide(f"{memoire} garde la VRAM occupee : seulement sur une carte dediee aux images")
    return image, reservees, memoire


def placer_modele(cat, cartes_dispo, politique, moteur, c, quoi="modele"):
    """Valide un modele sur des cartes disponibles (les premieres sont prises) et renvoie son bloc de plan.
    c : {modele, precision, mode, cartes, tp, requetes, contexte}."""
    inv = gi.inventaire(cartes_dispo)
    if not inv["nombre"]:
        raise PlanInvalide(f"{quoi} : aucune carte disponible")
    if moteur not in cm.moteurs_possibles(cat, inv, politique):
        raise PlanInvalide(f"moteur {moteur} impossible ici (cartes : {', '.join(inv['familles']) or 'aucune'}, politique {politique})")
    modeles = {m["id"]: m for m in modeles_autorises(cat, politique, moteur)}
    m = modeles.get(c["modele"])
    if not m:
        raise PlanInvalide(f"{quoi} {c['modele']} absent ou interdit par la politique {politique} avec {moteur}")
    modes = modes_possibles(cat, m, moteur, inv, c["precision"])
    if not modes:
        raise PlanInvalide(f"{m['nom']} en {c['precision']} ne tient pas sur ces cartes avec {moteur}")
    mode = c["mode"]
    if mode not in modes:
        raise PlanInvalide(f"mode {mode} impossible pour {m['nom']} {c['precision']} (possibles : {', '.join(modes)})")
    mini, maxi, pas = modes[mode]
    cartes = c["cartes"]
    if not mini <= cartes <= maxi:
        raise PlanInvalide(f"{quoi}, {mode} : entre {mini} et {maxi} cartes (demande : {cartes})")
    if mode == "tp":
        tp = c.get("tp") or pas
        if tp < pas or tp & (tp - 1) or cartes % tp:
            raise PlanInvalide(f"tp {tp} invalide : puissance de 2, au moins {pas}, et diviseur du nombre de cartes ({cartes})")
        copies, cartes_par_copie = cartes // tp, tp
    elif mode in ("pool", "copies"):
        copies, cartes_par_copie = cartes, 1
    else:
        copies, cartes_par_copie = 1, cartes
    requetes = c["requetes"]
    if requetes < 1 or (moteur == "basalt" and requetes > MAX_RUNNING_BASALT):
        raise PlanInvalide(f"requetes simultanees par copie : entre 1 et {MAX_RUNNING_BASALT if moteur == 'basalt' else 'illimite'}")
    contexte = c["contexte"]
    if not 2048 <= contexte <= m["contexte_max"]:
        raise PlanInvalide(f"contexte entre 2048 et {m['contexte_max']} tokens pour {m['nom']}")
    placement = next(p for p in cm.placements(cat, m, moteur, inv) if p["precision"] == c["precision"])
    return {
        "modele": {"id": m["id"], "nom": m["nom"], "licence": m["licence"], "precision": c["precision"],
                   "variante": placement["variante"], "depot": placement["depot"], "poids_go": placement["vram_poids_go"]},
        "mode": mode,
        "mode_explication": MODES[mode],
        "cartes_modele": [x["index"] for x in cartes_dispo[:cartes]],
        "cartes_par_copie": cartes_par_copie,
        "copies": copies,
        "requetes_par_copie": requetes,
        "requetes_totales": requetes * copies,
        "contexte": contexte,
        "notes": [n for n in placement["notes"] if "libre" not in n],
    }


SECOND_CLES = ("modele", "precision", "mode", "cartes", "tp", "requetes", "contexte")


def construire_plan(cat, inv_total, choix):
    """Valide les choix et renvoie le plan. Leve PlanInvalide avec un message clair sinon.
    choix["second"] (facultatif) : un second modele sur les cartes libres, meme moteur, cartes distinctes
    (Basalt 0.7.3 : un second serveur ; SGLang : des serveurs de plus). Un routeur choisit ensuite rapide / puissant."""
    image, reservees, memoire = valider_image(inv_total, choix) if inv_total["nombre"] else ("non", 0, "auto")
    politique, moteur = choix["politique"], choix["moteur"]
    toutes = inv_total["cartes"]
    pour_chat = toutes[:len(toutes) - reservees] if reservees else toutes
    principal = placer_modele(cat, pour_chat, politique, moteur, choix)

    indices = [c["index"] for c in toutes]
    cartes_modele = principal["cartes_modele"]
    cartes_image = indices[len(indices) - reservees:] if reservees else ([cartes_modele[0]] if image == "partagee" else [])
    notes = principal.pop("notes")
    if image == "partagee":
        notes.append("images : ComfyUI partage la carte %d avec le modele (moins de place pour le contexte)" % cartes_image[0])

    second, routage = None, None
    s = choix.get("second")
    if s:
        if s["modele"] == principal["modele"]["id"]:
            raise PlanInvalide("second modele identique au premier : donnez plutot plus de cartes au premier")
        restantes = [c for c in pour_chat if c["index"] not in cartes_modele]
        if image == "partagee":
            restantes = [c for c in restantes if c["index"] not in cartes_image]
        if not restantes:
            raise PlanInvalide("second modele : plus aucune carte libre")
        second = placer_modele(cat, restantes, politique, moteur, s, quoi="second modele")
        notes += [f"second modele : {n}" for n in second.pop("notes")]
        rapide, puissant = sorted((principal["modele"], second["modele"]), key=lambda x: x["poids_go"])
        routage = {"rapide": rapide["id"], "puissant": puissant["id"]}
        if moteur == "basalt":
            # Basalt 0.7.3 ne garde qu'un modele charge par serveur (max-loaded-models n'est pas encore publie) :
            # deux serveurs, chacun sur ses cartes, sinon chaque changement de modele recharge des dizaines de Go.
            notes.append("Basalt : deux serveurs, un par modele, chacun sur ses cartes")
    occupees = set(cartes_modele) | set(cartes_image) | set(second["cartes_modele"] if second else [])
    libres = [i for i in indices if i not in occupees]
    plan = {
        "version": 1,
        "politique": politique,
        "moteur": moteur,
        "profil": choix.get("profil"),
        **principal,
        "second_modele": second,
        "routage": routage,
        "image": {"mode": image, "cartes": cartes_image,
                  "instances": len(cartes_image) if image == "dediee" else (1 if image == "partagee" else 0),
                  "memoire": memoire if image != "non" else None},
        "cartes_libres": libres,
        "inventaire": {"nombre": inv_total["nombre"], "modele": inv_total["modele"], "familles": inv_total["familles"]},
        "notes": notes,
    }
    return plan


def resume(plan):
    lignes = [
        f"Moteur : {plan['moteur']}   politique de licences : {plan['politique']}",
        f"Modele : {plan['modele']['nom']} ({plan['modele']['licence']}), {plan['modele']['precision']} : {plan['modele']['variante']}",
        f"Placement : {plan['mode']} ({plan['mode_explication']})",
        f"            {plan['copies']} copie(s) x {plan['cartes_par_copie']} carte(s)  -> cartes {plan['cartes_modele']}",
        f"Capacite : {plan['requetes_par_copie']} requetes par copie = {plan['requetes_totales']} simultanees, contexte {plan['contexte']} tokens",
    ]
    s = plan.get("second_modele")
    if s:
        lignes += [
            f"Second modele : {s['modele']['nom']} ({s['modele']['licence']}), {s['modele']['precision']} : {s['modele']['variante']}",
            f"            {s['mode']} ({s['mode_explication']})",
            f"            {s['copies']} copie(s) x {s['cartes_par_copie']} carte(s)  -> cartes {s['cartes_modele']}, "
            f"{s['requetes_totales']} requetes simultanees, contexte {s['contexte']} tokens",
            f"Routage : rapide = {plan['routage']['rapide']}, puissant = {plan['routage']['puissant']} "
            "(le routeur choisira selon la question)",
        ]
    im = plan["image"]
    if im["mode"] == "dediee":
        lignes.append(f"Images (ComfyUI) : {im['instances']} instance(s), une par carte -> cartes {im['cartes']}, memoire {im['memoire']}")
    elif im["mode"] == "partagee":
        lignes.append(f"Images (ComfyUI) : partagee avec le modele, carte {im['cartes']}, memoire {im['memoire']}")
    else:
        lignes.append("Images : non")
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


def choisir(titre, options, defaut, deja=None):
    """Liste les options (une par ligne, avec leur explication entre parentheses) puis pose une question courte."""
    if deja:
        return deja
    if len(options) == 1:
        return next(iter(options))
    print(f"\n{titre} :")
    for cle, texte in options.items():
        print(f"  {cle:<10} ({texte})")
    return demander(titre, list(options), defaut)


POLITIQUES_TEXTE = {
    "apache": "Apache 2.0 seulement : aucune obligation hors mention de licence ; exclut Basalt (MIT) et DeepSeek (MIT)",
    "permissive": "Apache 2.0 + MIT/BSD : rien a payer, rien a demander",
    "ouverte": "tout le catalogue, y compris les licences propres d'editeur (a lire avant de livrer)",
}
PROFILS_TEXTE = {
    "debit": "beaucoup d'utilisateurs en meme temps : un modele rapide, une copie par carte",
    "puissance": "le plus gros modele qui tient, pour les taches lourdes",
}


def interactif(cat, inv, pre):
    print(f"\nCartes detectees : {inv['nombre']} x {inv['modele']} ({inv['raison']})")
    politique = choisir("Politique de licences", POLITIQUES_TEXTE, "permissive", pre.politique)
    moteurs = cm.moteurs_possibles(cat, inv, politique)
    if not moteurs:
        raise PlanInvalide("aucun moteur possible (pas de carte compatible, ou Basalt exclu par la licence sur des cartes qu'il est seul a servir)")
    textes_moteurs = {"basalt": "Blackwell pro : rapide, peu de VRAM, demarre en ~25 s (MIT)",
                      "sglang": "toutes cartes depuis Ampere, recettes officielles multi-cartes (Apache 2.0)"}
    moteur = choisir("Moteur", {k: textes_moteurs[k] for k in moteurs}, moteurs[0], pre.moteur)
    profil = choisir("Profil", PROFILS_TEXTE, "debit", pre.profil)

    # Images d'abord : les cartes qui leur sont reservees ne sont plus proposees au modele.
    n = inv["nombre"]
    possibles = ["non", "partagee"] + (["dediee"] if n > 1 else [])
    image = choisir("Generation d'images (ComfyUI)", {k: IMAGES[k] for k in possibles}, "dediee" if n > 1 else "partagee", pre.image)
    if image == "oui":
        image = "dediee" if n > 1 else "partagee"
    image_cartes, image_memoire = 0, "auto"
    if image == "dediee":
        image_cartes = pre.image_cartes or demander(f"Cartes dediees aux images (1 a {n - 1}, une instance ComfyUI par carte)", defaut=1, entier=True)
        image_memoire = choisir("Memoire ComfyUI", IMAGE_MEMOIRES, "highvram", pre.image_memoire)
    if image == "dediee" and not 1 <= image_cartes <= n - 1:
        raise PlanInvalide(f"images dediees : entre 1 et {n - 1} carte(s)")
    inv_total, inv = inv, (sous_inventaire(inv, n - image_cartes) if image_cartes else inv)
    if image_cartes:
        print(f"  -> il reste {inv['nombre']} carte(s) pour le modele de chat")

    pre_principal = {k: getattr(pre, k) for k in SECOND_CLES}
    c = questions_modele(cat, inv, politique, moteur, profil, pre_principal)
    choix = {"politique": politique, "moteur": moteur, "profil": profil, **c,
             "image": image, "image_cartes": image_cartes, "image_memoire": image_memoire, "second": None}

    # Second modele sur les cartes libres : un routeur choisira ensuite entre rapidite et puissance.
    libres = inv["cartes"][c["cartes"]:]
    if libres and pre.second_modele != "non":
        autre = "puissance" if profil == "debit" else "debit"
        textes = {"oui": f"un second modele sur les {len(libres)} carte(s) libre(s) ; un routeur enverra chaque question "
                         "au modele rapide ou au modele puissant",
                  "non": "les cartes restent libres"}
        if choisir(f"Second modele sur les {len(libres)} carte(s) libre(s)", textes, "oui",
                   "oui" if pre.second_modele else None) == "oui":
            pre_second = {k: getattr(pre, "second_" + k) for k in SECOND_CLES}
            if pre_second["modele"] == "auto":
                pre_second["modele"] = None
            choix["second"] = questions_modele(cat, gi.inventaire(libres), politique, moteur, autre, pre_second,
                                               exclure=(c["modele"],), titre="Second modele")
    return choix


def questions_modele(cat, inv, politique, moteur, profil, pre, exclure=(), titre="Modele"):
    """Modele, precision, mode, cartes, tp, requetes, contexte sur les cartes de inv. pre : reponses deja donnees."""
    modeles = [m for m in modeles_autorises(cat, politique, moteur) if m["id"] not in exclure]
    recommande = recommander_modele(cat, inv, politique, moteur, profil, exclure)
    print(f"\n{titre} : modeles possibles avec {moteur} sur {inv['nombre']} carte(s) :")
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
    if pre["modele"]:
        mid = pre["modele"]
    else:
        n = demander("Numero du modele", [str(i) for i in range(1, len(menu) + 1)], menu.index(recommande) + 1 if recommande in menu else 1)
        mid = menu[int(n) - 1]
    m = next((x for x in modeles if x["id"] == mid), None)
    if m is None:
        raise PlanInvalide(f"modele {mid} absent, interdit par la politique {politique} ou deja choisi")

    vs = variantes_placables(cat, m, moteur, inv)
    if not vs:
        raise PlanInvalide(f"{m['nom']} ne tient pas sur ces cartes avec {moteur}")
    precisions = [v["precision"] for v in vs]
    if pre["precision"]:
        precision = pre["precision"]
    elif len(precisions) == 1:
        precision = precisions[0]
    else:
        print("\nPrecisions (de la meilleure qualite a la plus compressee) :")
        for v in vs:
            note = f"  ({'; '.join(x for x in v['notes'] if 'libre' not in x)})" if any("libre" not in x for x in v["notes"]) else ""
            print(f"  {v['precision']:<8} {v['vram_poids_go']:>6} Go  {v['mode']} {v['cartes_par_copie']} carte(s){note}")
        precision = demander("Precision", precisions, precision_par_defaut(vs, profil))

    modes = modes_possibles(cat, m, moteur, inv, precision)
    if not modes:
        raise PlanInvalide(f"{m['nom']} en {precision} ne tient pas sur ces cartes avec {moteur}")
    defaut_mode = "pool" if "pool" in modes else "copies" if "copies" in modes else next(iter(modes))
    textes = {}
    for k, (mini, maxi, pas) in modes.items():
        bornes = f"{mini} a {maxi} cartes" + (f" par groupes de {pas}" if k == "tp" else "")
        textes[k] = f"{MODES[k]} ; {bornes}"
    if len(modes) == 1 and not pre["mode"]:
        k = next(iter(modes))
        print(f"\nMode de placement : {k} ({textes[k]})")
    mode = choisir("Mode de placement", textes, defaut_mode, pre["mode"])
    if mode not in modes:
        raise PlanInvalide(f"mode {mode} impossible pour {m['nom']} {precision} (possibles : {', '.join(modes)})")
    mini, maxi, pas = modes[mode]
    defaut_cartes = maxi if mode in ("pool", "copies", "tp") else mini
    cartes = pre["cartes"] or demander(f"Nombre de cartes pour ce modele ({mini} a {maxi})", defaut=defaut_cartes, entier=True)
    tp = None
    if mode == "tp":
        tp = pre["tp"] or demander("Cartes par copie (tp)", defaut=pas, entier=True)
    requetes = pre["requetes"] or demander("Requetes simultanees par copie", defaut=REQUETES_DEFAUT[moteur], entier=True)
    contexte = pre["contexte"] or demander("Contexte (tokens)", defaut=min(CONTEXTE_DEFAUT, m["contexte_max"]), entier=True)
    return {"modele": mid, "precision": precision, "mode": mode, "cartes": cartes, "tp": tp,
            "requetes": requetes, "contexte": contexte}


def sans_question(cat, inv_total, a):
    image = a.image or "non"
    if image == "oui":
        image = "dediee" if inv_total["nombre"] > 1 else "partagee"
    image_cartes = (a.image_cartes or 1) if image == "dediee" else 0
    if image_cartes and inv_total["nombre"] < 2:
        raise PlanInvalide("une seule carte : les images ne peuvent qu'etre partagees avec le modele de chat")
    if image_cartes and not 1 <= image_cartes <= inv_total["nombre"] - 1:
        raise PlanInvalide(f"images dediees : entre 1 et {inv_total['nombre'] - 1} carte(s)")
    inv = sous_inventaire(inv_total, inv_total["nombre"] - image_cartes) if image_cartes else inv_total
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
    cartes = a.cartes or (maxi if mode in ("pool", "copies", "tp") else mini)
    choix = {"politique": politique, "moteur": moteur, "profil": profil, "modele": mid, "precision": precision,
             "mode": mode, "cartes": cartes, "tp": a.tp or (pas if mode == "tp" else None),
             "requetes": a.requetes or REQUETES_DEFAUT[moteur],
             "contexte": a.contexte or min(CONTEXTE_DEFAUT, m["contexte_max"]),
             "image": image, "image_cartes": image_cartes, "image_memoire": a.image_memoire, "second": None}
    if a.second_modele and a.second_modele != "non":
        libres = inv["cartes"][cartes:]
        if not libres:
            raise PlanInvalide("second modele : plus aucune carte libre (donnez moins de cartes au premier avec --cartes)")
        inv_l = gi.inventaire(libres)
        autre = "puissance" if profil == "debit" else "debit"
        sid = a.second_modele
        if sid == "auto":
            sid = recommander_modele(cat, inv_l, politique, moteur, autre, exclure=(mid,))
            if not sid:
                raise PlanInvalide(f"second modele : aucun autre modele ne tient sur les {len(libres)} carte(s) libre(s)")
        sm = next((x for x in cat["modeles"] if x["id"] == sid), None)
        if sm is None:
            raise PlanInvalide(f"second modele inconnu : {sid}")
        svs = variantes_placables(cat, sm, moteur, inv_l)
        if not svs:
            raise PlanInvalide(f"second modele : {sm['nom']} ne tient pas sur les {len(libres)} carte(s) libre(s)")
        sprec = a.second_precision or precision_par_defaut(svs, autre)
        smodes = modes_possibles(cat, sm, moteur, inv_l, sprec)
        smode = a.second_mode or ("pool" if "pool" in smodes else "copies" if "copies" in smodes else next(iter(smodes), "?"))
        smini, smaxi, spas = smodes.get(smode, (0, 0, 1))
        choix["second"] = {"modele": sid, "precision": sprec, "mode": smode,
                           "cartes": a.second_cartes or (smaxi if smode in ("pool", "copies", "tp") else smini),
                           "tp": a.second_tp or (spas if smode == "tp" else None),
                           "requetes": a.second_requetes or REQUETES_DEFAUT[moteur],
                           "contexte": a.second_contexte or min(CONTEXTE_DEFAUT, sm["contexte_max"])}
    return choix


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
    p.add_argument("--image", choices=("non", "partagee", "dediee", "oui"))
    p.add_argument("--image-cartes", type=int)
    p.add_argument("--image-memoire", choices=tuple(IMAGE_MEMOIRES))
    p.add_argument("--second-modele", help="second modele sur les cartes libres : ID, auto (recommande) ou non")
    p.add_argument("--second-precision")
    p.add_argument("--second-mode", choices=("pool", "peer", "split", "seule", "copies", "tp"))
    p.add_argument("--second-cartes", type=int)
    p.add_argument("--second-tp", type=int)
    p.add_argument("--second-requetes", type=int)
    p.add_argument("--second-contexte", type=int)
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
                for k in ("politique", "moteur", "profil", "image", "image_cartes", "image_memoire", *SECOND_CLES,
                          *("second_" + x for x in SECOND_CLES)):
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
