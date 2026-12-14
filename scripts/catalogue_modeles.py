#!/usr/bin/env python3
"""Catalogue des modeles de chat (config/modeles-catalogue.json) : licences, moteur et placement sur les cartes.

Fonctions utilisees par le planificateur multi-GPU (a venir) :
  charger()                              catalogue lu et verifie
  classe_licence(licence)                apache | permissive | a_lire
  licence_autorisee(licence, politique)  politique = apache | permissive | ouverte
  moteurs_possibles(inv, politique)      moteurs que la machine et la politique autorisent (basalt d'abord)
  placements(modele, moteur, inv)        facons de faire tenir le modele : copies par carte ou modele reparti

Ce module ne calcule que la place des POIDS. Le cache KV (contexte x requetes simultanees) est l'affaire du
planificateur, avec les chiffres mesures par la calibration ; ici une marge fixe est gardee par carte.

En ligne de commande :
  catalogue_modeles.py                         liste du catalogue
  catalogue_modeles.py --politique apache      modeles autorises par une politique
  catalogue_modeles.py --placements [--csv F]  placements possibles sur cette machine (ou un faux inventaire)
"""
import argparse
import json
import math
import os
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
CHEMIN = os.path.join(RACINE, "config", "modeles-catalogue.json")

PERMISSIVES = {"MIT", "BSD-2-Clause", "BSD-3-Clause", "Zlib", "ISC"}
POLITIQUES = ("apache", "permissive", "ouverte")

# Part de chaque carte que le moteur peut prendre pour les poids (le reste : cache KV, activations, autres services).
PART_POIDS = {"basalt": 0.80, "sglang": 0.75}


def charger(chemin=CHEMIN):
    with open(chemin, encoding="utf-8") as f:
        cat = json.load(f)
    erreurs = verifier(cat)
    if erreurs:
        raise ValueError("catalogue invalide :\n  " + "\n  ".join(erreurs))
    return cat


def verifier(cat):
    """Liste des erreurs de structure (vide si tout va bien)."""
    err = []
    ids = set()
    precisions = set(cat.get("precisions_sglang", {})) - {"_doc"}
    for m in cat.get("modeles", []):
        mid = m.get("id", "?")
        if mid in ids:
            err.append(f"{mid} : id en double")
        ids.add(mid)
        if not m.get("licence"):
            err.append(f"{mid} : licence manquante")
        if not (m.get("basalt") or m.get("sglang")):
            err.append(f"{mid} : aucun moteur")
        b = m.get("basalt")
        if b:
            if not b.get("packs"):
                err.append(f"{mid} : basalt sans pack")
            if not b.get("modes"):
                err.append(f"{mid} : basalt sans mode")
            for p in b.get("packs", []):
                if not p.get("go", 0) > 0:
                    err.append(f"{mid} : pack {p.get('fichier')} sans taille")
        s = m.get("sglang")
        if s:
            for v in s.get("variantes", []):
                if not v.get("go", 0) > 0:
                    err.append(f"{mid} : variante {v.get('depot')} sans taille")
                if v.get("precision") not in precisions:
                    err.append(f"{mid} : precision {v.get('precision')} inconnue de precisions_sglang")
    return err


def classe_licence(licence):
    if licence == "Apache-2.0":
        return "apache"
    if licence in PERMISSIVES:
        return "permissive"
    return "a_lire"


def licence_autorisee(licence, politique):
    """apache : Apache-2.0 seul ; permissive : + MIT/BSD ; ouverte : tout (les licences propres restent a lire)."""
    if politique not in POLITIQUES:
        raise ValueError(f"politique inconnue : {politique}")
    classe = classe_licence(licence)
    if politique == "apache":
        return classe == "apache"
    if politique == "permissive":
        return classe in ("apache", "permissive")
    return True


def moteurs_possibles(cat, inv, politique):
    """Moteurs que les cartes et la politique autorisent, Basalt en premier (plus rapide, moins de VRAM)."""
    familles = set(inv.get("familles") or [])
    if not familles or inv.get("nombre", 0) == 0:
        return []
    possibles = []
    for nom in ("basalt", "sglang"):
        mot = cat["moteurs"][nom]
        if not licence_autorisee(mot["licence"], politique):
            continue
        if not familles <= set(mot["familles"]):
            continue
        if nom == "basalt":
            pilotes = [_pilote(c.get("pilote")) for c in inv.get("cartes", [])]
            if not pilotes or min(pilotes) < mot.get("pilote_min", 0):
                continue
        possibles.append(nom)
    return possibles


def _pilote(texte):
    try:
        return int(str(texte).split(".")[0])
    except ValueError:
        return 0


def _vram_variante(v):
    """VRAM des poids : celle mesuree dans vllm_models quand elle existe (une partie peut rester en RAM)."""
    if v.get("vllm_models"):
        try:
            sys.path.insert(0, ICI)
            import vllm_models
            return vllm_models.MODELS[v["depot"]]["vram_go"]
        except (ImportError, KeyError):
            pass
    return v["go"]


def _variantes(m, moteur, familles, cat):
    if moteur == "basalt":
        b = m.get("basalt") or {}
        return [{"nom": p["fichier"], "depot": b.get("depot"), "precision": p["precision"], "vram_go": p["go"]}
                for p in b.get("packs", [])]
    s = m.get("sglang") or {}
    prec = cat.get("precisions_sglang", {})
    sortie = []
    for v in s.get("variantes", []):
        ok = familles <= set(prec.get(v["precision"], []))
        lent = False
        if not ok and v["precision"] == "nvfp4" and familles <= set(prec.get("nvfp4-marlin", [])):
            ok, lent = True, True
        if ok:
            sortie.append({"nom": v["depot"], "depot": v["depot"], "precision": v["precision"],
                           "vram_go": _vram_variante(v), "lent": lent})
    return sortie


def placements(cat, m, moteur, inv):
    """Facons de faire tenir le modele sur les cartes, de la meilleure precision a la plus compressee.

    Chaque placement : variante, mode, cartes_par_copie, copies, vram_poids_go, notes.
    - Une copie tient sur une carte : mode « pool » (Basalt) ou copies derriere un routeur (SGLang).
    - Sinon : le modele est reparti sur plusieurs cartes (Basalt peer/split, SGLang tp), et les cartes restantes
      font d'autres copies si elles suffisent.
    """
    n = inv.get("nombre", 0)
    carte_go = inv.get("vram_min_mib", 0) * 1.048576 / 1000  # MiB -> Go (10^9 octets), comme les tailles HF
    if n == 0 or carte_go <= 0:
        return []
    familles = set(inv.get("familles") or [])
    utile = carte_go * PART_POIDS[moteur]
    sortie = []
    for v in _variantes(m, moteur, familles, cat):
        besoin = math.ceil(v["vram_go"] / utile) if v["vram_go"] > 0 else 1
        notes = []
        if v.get("lent"):
            notes.append("NVFP4 sans support natif sur ces cartes (repli Marlin, plus lent)")
        if moteur == "basalt":
            b = m["basalt"]
            modes = b.get("modes", {})
            # Tient sur une carte : mode pool (un moteur par carte), valable pour tout modele d'une carte.
            if besoin <= 1:
                sortie.append(_pl(v, "pool", 1, n, notes))
                continue
            # Repartition : peer d'abord (moins de trafic entre cartes), sinon split.
            choix = None
            for mode in ("peer", "split"):
                maxi = min(modes.get(mode, 0), n)
                if maxi >= max(besoin, 2):
                    choix = (mode, max(besoin, 2))
                    break
            if choix is None and b.get("experts_en_ram"):
                # Experts en RAM : le modele demarre avec moins de VRAM, au prix de la vitesse.
                maxi = max([min(modes.get(m_, 0), n) for m_ in ("peer", "split")] + [1])
                choix = ("peer" if maxi >= 2 and modes.get("peer") else "split" if maxi >= 2 else "seule", maxi)
                ram = v["vram_go"] - maxi * utile
                notes.append(f"~{ram:.0f} Go d'experts en RAM : plus lent")
            if choix is None:
                continue
            mode, cartes = choix
            # Une seule copie d'un modele reparti : on ne sait pas encore si Basalt combine pool et peer/split.
            if n > cartes:
                notes.append(f"{n - cartes} carte(s) libre(s) pour un autre modele ou l'image")
            sortie.append(_pl(v, mode, cartes, 1, notes))
        else:
            # SGLang : tp en puissance de 2, copies avec les cartes restantes.
            tp = 1
            while tp < besoin:
                tp *= 2
            if tp > n:
                continue
            mode = "copies" if tp == 1 else "tp"
            sortie.append(_pl(v, mode, tp, n // tp, notes))
    return sortie


def _pl(v, mode, cartes, copies, notes):
    return {"variante": v["nom"], "depot": v["depot"], "precision": v["precision"], "mode": mode,
            "cartes_par_copie": cartes, "copies": copies, "vram_poids_go": round(v["vram_go"], 1),
            "notes": list(notes)}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--politique", choices=POLITIQUES, default="ouverte")
    p.add_argument("--placements", action="store_true", help="placements possibles sur la machine")
    p.add_argument("--csv", help="faux inventaire nvidia-smi (voir gpu_inventaire.py)")
    a = p.parse_args()
    cat = charger()
    modeles = [m for m in cat["modeles"] if licence_autorisee(m["licence"], a.politique)]
    if not a.placements:
        print(f"Politique {a.politique} : {len(modeles)}/{len(cat['modeles'])} modeles")
        for m in modeles:
            mot = [x for x in ("basalt", "sglang") if m.get(x)]
            print(f"  {m['nom']:<28} {m['licence']:<28} {'+'.join(mot)}")
        return 0

    sys.path.insert(0, ICI)
    import gpu_inventaire as gi
    if a.csv:
        with open(a.csv, encoding="utf-8") as f:
            cartes = gi.lire_lignes(f.read())
    else:
        cartes = gi.lire_machine()
    inv = gi.inventaire(cartes)
    moteurs = moteurs_possibles(cat, inv, a.politique)
    print(f"{inv['nombre']} carte(s) {inv['modele']}, politique {a.politique}, moteurs : {', '.join(moteurs) or 'aucun'}")
    for moteur in moteurs:
        print(f"\n== {moteur}")
        for m in modeles:
            for pl in placements(cat, m, moteur, inv):
                note = f"  ({'; '.join(pl['notes'])})" if pl["notes"] else ""
                print(f"  {m['nom']:<28} {pl['precision']:<8} {pl['vram_poids_go']:>6} Go  {pl['mode']:<6}"
                      f" {pl['cartes_par_copie']} carte(s) x {pl['copies']} copie(s){note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
