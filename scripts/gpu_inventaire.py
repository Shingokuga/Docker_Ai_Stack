#!/usr/bin/env python3
"""Inventaire des cartes NVIDIA et moteur d'inference recommande (installation multi-GPU).

Lit toutes les cartes (pas seulement la premiere) avec nvidia-smi : nom, VRAM, architecture (compute capability)
et version du pilote, puis recommande le moteur du modele de chat :

  - basalt : toutes les cartes sont des Blackwell « pro / grand public » (sm_120, sm_121 : RTX 50xx, RTX Pro 6000,
             RTX 6000D, GB10) et le pilote est >= 580. Basalt ne tourne sur aucune autre architecture.
  - sglang : toutes les cartes sont des cartes de centre de donnees Hopper (H100, H200, sm_90) ou Blackwell
             datacenter (B200, B300, sm_100 / sm_103).
             Aussi : Ada, Ampere, cartes melangees, Blackwell pro avec un pilote trop ancien pour Basalt.
  - actuel : aucune carte, ou cartes d'avant Ampere : ni Basalt ni SGLang, install.sh garde son choix habituel.

Usage :
  gpu_inventaire.py            resume lisible
  gpu_inventaire.py --json     inventaire complet en JSON
  gpu_inventaire.py --env      lignes CLE=valeur pour .env
  gpu_inventaire.py --csv F    lit un faux inventaire (meme format que nvidia-smi ci-dessous) au lieu de la machine

Format lu : nvidia-smi --query-gpu=index,name,memory.total,compute_cap,driver_version --format=csv,noheader,nounits
Sans carte ou sans nvidia-smi : 0 carte, moteur « actuel » (install.sh decide comme avant).
"""
import argparse
import json
import subprocess
import sys

REQUETE = "index,name,memory.total,compute_cap,driver_version"
PILOTE_MIN_BASALT = 580
# Familles que SGLang sait servir (Ampere et apres).
SGLANG_FAMILLES = {"ampere", "ada", "hopper", "blackwell-dc", "blackwell-pro"}

# Repli quand le pilote ne sait pas donner compute_cap : architecture deduite du nom (le plus precis d'abord).
NOMS_ARCH = [
    # Ada pro en tete : « RTX 5000 Ada » contient « RTX 50 », qui designe sinon une Blackwell grand public.
    ("RTX 6000 ADA", "8.9"), ("RTX 5000 ADA", "8.9"), ("RTX 4500 ADA", "8.9"), ("RTX 4000 ADA", "8.9"),
    ("GB10", "12.1"),
    ("RTX PRO 6000", "12.0"), ("RTX 6000D", "12.0"), ("RTX 50", "12.0"), ("RTX PRO 5000", "12.0"),
    ("RTX PRO 4500", "12.0"), ("RTX PRO 4000", "12.0"),
    ("B300", "10.3"), ("GB300", "10.3"), ("B200", "10.0"), ("GB200", "10.0"),
    ("H200", "9.0"), ("GH200", "9.0"), ("H100", "9.0"), ("H800", "9.0"), ("H20", "9.0"),
    ("L40", "8.9"), ("L4", "8.9"), ("RTX 40", "8.9"), ("RTX 6000 ADA", "8.9"), ("RTX 5000 ADA", "8.9"),
    ("A100", "8.0"), ("A800", "8.0"), ("A30", "8.0"),
    ("A40", "8.6"), ("A10", "8.6"), ("RTX 30", "8.6"), ("RTX A6000", "8.6"), ("RTX A5000", "8.6"),
]


def famille(cc):
    """Famille d'architecture a partir de la compute capability ('12.0' -> 'blackwell-pro')."""
    try:
        majeur, mineur = (int(x) for x in cc.split(".")[:2])
    except (ValueError, AttributeError):
        return "inconnue"
    if majeur == 12:
        return "blackwell-pro"
    if majeur == 10 or (majeur == 11):
        return "blackwell-dc"
    if majeur == 9:
        return "hopper"
    if majeur == 8 and mineur == 9:
        return "ada"
    if majeur == 8:
        return "ampere"
    return "ancienne"


def arch_depuis_nom(nom):
    n = nom.upper()
    for motif, cc in NOMS_ARCH:
        if motif in n:
            return cc
    return ""


def lire_lignes(texte):
    cartes = []
    for ligne in texte.splitlines():
        champs = [c.strip() for c in ligne.split(",")]
        if len(champs) < 3 or not champs[0].isdigit():
            continue
        index, nom, vram = champs[0], champs[1], champs[2]
        cc = champs[3] if len(champs) > 3 else ""
        pilote = champs[4] if len(champs) > 4 else ""
        if not cc or cc.startswith("[") or cc.lower() in ("n/a", "not supported"):
            cc = arch_depuis_nom(nom)
        try:
            vram_mib = int(float(vram))
        except ValueError:
            vram_mib = 0
        cartes.append({
            "index": int(index),
            "nom": nom,
            "vram_mib": vram_mib,
            "compute_cap": cc,
            "famille": famille(cc),
            "pilote": pilote,
        })
    return cartes


def lire_machine():
    try:
        sortie = subprocess.run(
            ["nvidia-smi", f"--query-gpu={REQUETE}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=30,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    if sortie.returncode != 0:
        # Pilote ancien qui refuse compute_cap : on redemande sans, l'architecture vient alors du nom.
        try:
            sortie = subprocess.run(
                ["nvidia-smi", "--query-gpu=index,name,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=30,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return []
        if sortie.returncode != 0:
            return []
    return lire_lignes(sortie.stdout)


def pilote_majeur(pilote):
    try:
        return int(pilote.split(".")[0])
    except (ValueError, AttributeError):
        return 0


def recommander(cartes):
    """Renvoie (moteur, raison)."""
    if not cartes:
        return "actuel", "aucune carte NVIDIA detectee"
    familles = {c["famille"] for c in cartes}
    if familles == {"blackwell-pro"}:
        pilotes = [pilote_majeur(c["pilote"]) for c in cartes]
        if all(p >= PILOTE_MIN_BASALT for p in pilotes):
            return "basalt", "toutes les cartes sont des Blackwell pro/grand public (sm_120/121)"
        if any(p == 0 for p in pilotes):
            return "sglang", "Blackwell pro, mais version du pilote illisible : Basalt demande le pilote >= 580"
        return "sglang", f"Blackwell pro, mais pilote < {PILOTE_MIN_BASALT} : mettre a jour le pilote pour Basalt"
    if familles <= SGLANG_FAMILLES:
        if familles <= {"hopper", "blackwell-dc"}:
            return "sglang", "cartes de centre de donnees (H100/H200, B200/B300) : Basalt ne les prend pas en charge"
        if len(familles) > 1:
            return "sglang", "cartes d'architectures differentes (" + ", ".join(sorted(familles)) + ") : Basalt exige que des Blackwell pro"
        return "sglang", f"cartes {next(iter(familles))} : Basalt ne les prend pas en charge"
    return "actuel", "cartes trop anciennes ou inconnues (avant Ampere) : ni Basalt ni SGLang, choix habituel"


def inventaire(cartes):
    moteur, raison = recommander(cartes)
    noms = sorted({c["nom"] for c in cartes})
    vrams = [c["vram_mib"] for c in cartes]
    return {
        "nombre": len(cartes),
        "homogene": len(noms) <= 1,
        "modele": noms[0] if len(noms) == 1 else " + ".join(noms),
        "familles": sorted({c["famille"] for c in cartes}),
        "vram_min_mib": min(vrams) if vrams else 0,
        "vram_totale_mib": sum(vrams),
        "moteur_recommande": moteur,
        "raison": raison,
        "cartes": cartes,
    }


def lignes_env(inv):
    # Valeurs sans espaces ni guillemets a risque pour .env : le modele garde ses espaces, il est entre guillemets.
    modele = inv["modele"].replace('"', "")
    return [
        f"GPU_COUNT={inv['nombre']}",
        f'GPU_MODELE="{modele}"',
        f"GPU_FAMILLE={'+'.join(inv['familles']) or 'aucune'}",
        f"GPU_VRAM_MIB={inv['vram_min_mib']}",
        f"GPU_VRAM_TOTALE_MIB={inv['vram_totale_mib']}",
        f"MOTEUR_RECOMMANDE={inv['moteur_recommande']}",
    ]


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--csv", help="faux inventaire au format nvidia-smi (tests)")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--json", action="store_true")
    g.add_argument("--env", action="store_true")
    a = p.parse_args()

    if a.csv:
        with open(a.csv, encoding="utf-8") as f:
            cartes = lire_lignes(f.read())
    else:
        cartes = lire_machine()
    inv = inventaire(cartes)

    if a.json:
        print(json.dumps(inv, ensure_ascii=False, indent=2))
    elif a.env:
        print("\n".join(lignes_env(inv)))
    else:
        print(f"Cartes : {inv['nombre']}" + (f" x {inv['modele']}" if inv["homogene"] and inv["nombre"] else f" ({inv['modele']})" if inv["nombre"] else ""))
        for c in inv["cartes"]:
            print(f"  GPU {c['index']} : {c['nom']}, {c['vram_mib'] / 1024:.0f} Go, sm_{c['compute_cap'].replace('.', '') or '?'} ({c['famille']}), pilote {c['pilote'] or '?'}")
        if inv["nombre"]:
            print(f"VRAM totale : {inv['vram_totale_mib'] / 1024:.0f} Go")
        print(f"Moteur recommande : {inv['moteur_recommande']} ({inv['raison']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
