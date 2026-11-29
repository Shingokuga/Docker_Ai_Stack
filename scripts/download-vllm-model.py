#!/usr/bin/env python3
"""
Telecharge le modele vLLM (safetensors) adapte a la carte.

Choix du modele : calcule sur le BUDGET vLLM (60 % de la carte, l autre 40 % va a ComfyUI),
pas sur la VRAM brute. Sont comptes les poids, le cache KV (longueur de contexte x nombre de
requetes concurrentes) et ~1,5 Go d activations. Voir scripts/vllm_models.py.

Chaque fichier est verifie par SHA-256 (empreintes figees dans vllm_models.py) ; un fichier
deja present et valide n est pas retelecharge. La revision du depot est figee elle aussi.

Usage :
  python3 scripts/download-vllm-model.py             # detection automatique de la carte
  python3 scripts/download-vllm-model.py --vram-gb 16 # VRAM forcee
  python3 scripts/download-vllm-model.py --all        # tous les modeles (tests)
"""
import argparse
import hashlib
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vllm_models import MODELS, choisir, vram_requise_go

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PART_VLLM = 0.6
CTX_PAR_DEFAUT = 32768
REQUETES_PAR_DEFAUT = 3


def info(m):
    print("i  " + m, flush=True)


def ok(m):
    print("OK  " + m, flush=True)


def warn(m):
    print("!!  " + m, flush=True)


def err(m):
    print("XX  " + m, file=sys.stderr, flush=True)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloc in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(bloc)
    return h.hexdigest()


def lire_env(key, defaut=""):
    chemin = os.path.join(ROOT, ".env")
    if not os.path.isfile(chemin):
        return defaut
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            ligne = ligne.strip()
            if ligne.startswith(key + "="):
                return ligne.split("=", 1)[1]
    return defaut


def vram_go():
    """VRAM de la carte, en Go (0 si inconnue)."""
    r = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        try:
            return int(r.stdout.strip().splitlines()[0]) / 1024.0
        except ValueError:
            pass
    return 0.0


def telecharger(url, dest, attendu, taille):
    """Telecharge un fichier et verifie son SHA-256 (reprend si partiel)."""
    if os.path.isfile(dest):
        if os.path.getsize(dest) == taille and sha256(dest) == attendu:
            return True
        os.remove(dest)
    part = dest + ".part"
    cmd = ["curl", "-fL", "-C", "-", "--retry", "5", "--retry-delay", "5",
           "--connect-timeout", "30", "-o", part, url]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.isfile(part):
        err("Echec du telechargement : " + os.path.basename(dest))
        return False
    if sha256(part) != attendu:
        err("SHA-256 incorrect pour " + os.path.basename(dest))
        os.remove(part)
        return False
    os.replace(part, dest)
    return True


def telecharger_modele(repo, data_dir):
    spec = MODELS[repo]
    cible = os.path.join(data_dir, "models", spec["dir"])
    os.makedirs(cible, exist_ok=True)
    info("Modele vLLM : " + repo)
    info("Poids : %.1f Go dans %s" % (spec["poids_go"], cible))
    echecs = []
    for nom, (attendu, taille) in sorted(spec["files"].items()):
        dest = os.path.join(cible, nom)
        if os.path.isfile(dest) and os.path.getsize(dest) == taille and sha256(dest) == attendu:
            continue
        url = "https://huggingface.co/%s/resolve/main/%s" % (repo, nom)
        if telecharger(url, dest, attendu, taille):
            print("    OK %s (%.1f Mo)" % (nom, taille / 1e6), flush=True)
        else:
            echecs.append(nom)
    if echecs:
        err("%d fichier(s) manquant(s) pour %s" % (len(echecs), repo))
        return 1
    ok("Modele pret : " + cible)
    return 0


def ecrire_env(cle, valeur):
    chemin = os.path.join(ROOT, ".env")
    if not os.path.isfile(chemin):
        return
    with open(chemin, encoding="utf-8") as f:
        lignes = f.read().splitlines()
    trouve = False
    for i, l in enumerate(lignes):
        if l.startswith(cle + "="):
            lignes[i] = cle + "=" + valeur
            trouve = True
    if not trouve:
        lignes.append(cle + "=" + valeur)
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(chr(10).join(lignes) + chr(10))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vram-gb", type=float, help="VRAM de la carte en Go (detectee sinon)")
    ap.add_argument("--ctx", type=int, default=CTX_PAR_DEFAUT, help="longueur de contexte visee")
    ap.add_argument("--seqs", type=int, default=REQUETES_PAR_DEFAUT, help="requetes concurrentes")
    ap.add_argument("--all", action="store_true", help="telecharge tous les modeles (tests)")
    ap.add_argument("--dry-run", action="store_true", help="indique le modele retenu sans rien telecharger")
    args = ap.parse_args()

    data_dir = lire_env("DATA_DIR", "./data")
    if not os.path.isabs(data_dir):
        data_dir = os.path.join(ROOT, data_dir)
    os.makedirs(os.path.join(data_dir, "models"), exist_ok=True)

    vram = args.vram_gb if args.vram_gb else vram_go()
    if not vram:
        warn("VRAM de la carte inconnue : estimation d apres le palier GPU_TIER du .env")
        palier = lire_env("GPU_TIER", "M").upper()
        vram = {"S": 8.0, "M": 16.0, "L": 48.0}.get(palier, 16.0)

    info("VRAM detectee : %.0f Go — budget vLLM : %.1f Go (%.0f %% reserve a ComfyUI)" % (vram, vram * PART_VLLM, (1 - PART_VLLM) * 100))

    if args.all:
        rc = 0
        for repo in MODELS:
            rc = rc or telecharger_modele(repo, data_dir)
        return rc

    repo, ctx = choisir(vram, args.ctx, args.seqs, PART_VLLM)
    if not repo:
        err("Aucun modele ne tient dans %.1f Go de budget vLLM (VRAM %.0f Go)." % (vram * PART_VLLM, vram))
        err("Le backend vLLM n est pas possible sur cette carte : utilisez llama.cpp (--no-gpu).")
        return 1

    info("Modele retenu : %s (%.1f Go de poids, contexte %d, %d requetes concurrentes)" % (repo, MODELS[repo]["poids_go"], ctx, args.seqs))
    info("VRAM requise : %.1f Go / budget %.1f Go" % (vram_requise_go(repo, ctx, args.seqs), vram * PART_VLLM))
    if args.dry_run:
        return 0
    rc = telecharger_modele(repo, data_dir)
    if rc == 0:
        ecrire_env("VLLM_MODEL_DIR", MODELS[repo]["dir"])
        ecrire_env("VLLM_FAMILY", MODELS[repo]["family"])
        ecrire_env("VLLM_MAX_MODEL_LEN", str(ctx))
        ok("VLLM_MODEL_DIR=%s et VLLM_MAX_MODEL_LEN=%d ecrits dans .env" % (MODELS[repo]["dir"], ctx))
    return rc


if __name__ == "__main__":
    sys.exit(main())