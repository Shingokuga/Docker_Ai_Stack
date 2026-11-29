#!/usr/bin/env python3
"""
Telecharge les modeles vLLM (safetensors) du palier adapte a la carte.

vLLM ne lit pas le GGUF : il faut les poids safetensors d'un depot Hugging Face.
Chaque fichier est verifie par SHA-256 (empreintes figees dans vllm_models.py) ;
un fichier deja present et valide n'est pas retelecharge.

Usage :
  python3 scripts/download-vllm-model.py            # palier automatique (GPU_TIER du .env)
  python3 scripts/download-vllm-model.py --tier L   # palier force
  python3 scripts/download-vllm-model.py --all     # tous les paliers (tests)
"""
import argparse
import hashlib
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vllm_models import MODELS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def info(m):
    print("ℹ  " + m)


def ok(m):
    print("✅ " + m)


def warn(m):
    print("⚠️  " + m)


def err(m):
    print("❌ " + m, file=sys.stderr)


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


def telecharger_palier(tier, data_dir):
    spec = MODELS[tier]
    repo = spec["repo"]
    cible = os.path.join(data_dir, "models", spec["dir"])
    os.makedirs(cible, exist_ok=True)
    info("Modele vLLM (palier %s) : %s" % (tier, repo))
    total = sum(taille for _, taille in spec["files"].values())
    info("Poids a telecharger : %.1f Go" % (total / 1e9))
    echecs = []
    for nom, (attendu, taille) in sorted(spec["files"].items()):
        dest = os.path.join(cible, nom)
        if os.path.isfile(dest) and os.path.getsize(dest) == taille and sha256(dest) == attendu:
            continue
        url = "https://huggingface.co/%s/resolve/main/%s" % (repo, nom)
        if telecharger(url, dest, attendu, taille):
            print("   ✅ %s (%.1f Mo)" % (nom, taille / 1e6))
        else:
            echecs.append(nom)
    if echecs:
        err("%d fichier(s) manquant(s) pour le palier %s" % (len(echecs), tier))
        return 1, None
    ok("Modele vLLM palier %s pret : %s" % (tier, cible))
    return 0, spec["dir"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", choices=sorted(MODELS), help="force un palier")
    ap.add_argument("--all", action="store_true", help="telecharge tous les paliers")
    args = ap.parse_args()

    data_dir = lire_env("DATA_DIR", "./data")
    if not os.path.isabs(data_dir):
        data_dir = os.path.join(ROOT, data_dir)
    os.makedirs(os.path.join(data_dir, "models"), exist_ok=True)

    paliers = sorted(MODELS) if args.all else [args.tier or lire_env("GPU_TIER", "M").upper() or "M"]
    if paliers[0] not in MODELS:
        err("Palier inconnu : %s" % paliers[0])
        return 1

    rc = 0
    for palier in paliers:
        code, dossier = telecharger_palier(palier, data_dir)
        rc = rc or code
        if dossier and palier == paliers[0]:
            # Ecrit le dossier du modele dans le .env pour que le service vllm le trouve.
            chemin = os.path.join(ROOT, ".env")
            if os.path.isfile(chemin):
                with open(chemin, encoding="utf-8") as f:
                    lignes = f.read().splitlines()
                trouve = False
                for i, l in enumerate(lignes):
                    if l.startswith("VLLM_MODEL_DIR="):
                        lignes[i] = "VLLM_MODEL_DIR=" + dossier
                        trouve = True
                if not trouve:
                    lignes.append("VLLM_MODEL_DIR=" + dossier)
                with open(chemin, "w", encoding="utf-8") as f:
                    f.write("\n".join(lignes) + "\n")
                ok("VLLM_MODEL_DIR=" + dossier + " (ecrit dans .env)")
    return rc


if __name__ == "__main__":
    sys.exit(main())
