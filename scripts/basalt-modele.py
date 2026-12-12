#!/usr/bin/env python3
"""basalt-modele.py — change le modele servi par Basalt sous l'alias « chat » (meme port, meme alias reseau « vllm »).

    ./stack basalt qwen4      Qwen4-35B-A3B NVFP4 (modele de chat habituel, ~22 Go de VRAM)
    ./stack basalt flash      Qwen3.8-Flash-Next NVFP4-DQ6_K (audit de nuit, ~48 Go de VRAM, experts en RAM)
    ./stack basalt status     modele charge et sante

Copie config/basalt/<modele>.json dans data/basalt/basalt_config.json puis redemarre le conteneur (chargement : ~30 s).
LiteLLM n'a rien a changer : le modele « chat » est celui que Basalt sert. Voir docs/BASALT.md.
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIGS = {"qwen4": "qwen4.json", "flash": "flash-next.json"}
CIBLE = os.path.join(ROOT, "data", "basalt", "basalt_config.json")


def sh(*cmd, timeout=120):
    try:
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    except (subprocess.TimeoutExpired, OSError) as e:
        return subprocess.CompletedProcess(cmd, 1, "", str(e))


def conteneur():
    r = sh("docker", "compose", "--env-file", "versions.env", "--env-file", ".env", "--profile", "basalt", "ps", "-aq", "basalt")
    return (r.stdout.split() or [None])[0]


def ip(cid):
    r = sh("docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", cid)
    return (r.stdout.split() or [None])[0]


def etat(cid):
    """(modele charge ?, nom du fichier modele) ou (False, None)."""
    a = ip(cid)
    if not a:
        return False, None
    try:
        h = json.load(urllib.request.urlopen("http://%s:8000/health" % a, timeout=5))
        m = json.load(urllib.request.urlopen("http://%s:8000/v1/models" % a, timeout=5))
        return bool(h.get("loaded")), (m.get("data") or [{}])[0].get("id")
    except Exception:
        return False, None


def actuel():
    try:
        return json.load(open(CIBLE))["models"][0]["model"]
    except (OSError, ValueError, KeyError, IndexError):
        return None


def basculer(nom, delai=900):
    if nom not in CONFIGS:
        print("modele inconnu : %s (attendu : %s)" % (nom, ", ".join(CONFIGS)), file=sys.stderr)
        return 2
    source = os.path.join(ROOT, "config", "basalt", CONFIGS[nom])
    pack = json.load(open(source))["models"][0]["model"]
    if not os.path.exists(os.path.join(ROOT, "data", "models", "basalt", os.path.basename(pack))):
        print("pack absent : data/models/basalt/%s" % os.path.basename(pack), file=sys.stderr)
        return 1
    cid = conteneur()
    if not cid:
        print("conteneur basalt introuvable : docker compose --profile basalt up -d basalt", file=sys.stderr)
        return 1
    charge, _ = etat(cid)
    try:
        identique = json.load(open(CIBLE)) == json.load(open(source))
    except (OSError, ValueError):
        identique = False
    if charge and actuel() == pack and identique:
        print("deja sur %s" % nom)
        return 0
    os.makedirs(os.path.dirname(CIBLE), exist_ok=True)
    shutil.copyfile(source, CIBLE + ".tmp")
    os.replace(CIBLE + ".tmp", CIBLE)
    t0 = time.time()
    r = sh("docker", "restart", cid, timeout=180)
    if r.returncode != 0:
        print("redemarrage impossible : %s" % r.stderr.strip(), file=sys.stderr)
        return 1
    while time.time() - t0 < delai:
        charge, _ = etat(cid)
        if charge:
            print("%s charge en %d s" % (nom, time.time() - t0))
            return 0
        if sh("docker", "inspect", "-f", "{{.State.Running}}", cid).stdout.strip() != "true":
            print("le conteneur basalt s'est arrete : docker logs %s" % cid[:12], file=sys.stderr)
            return 1
        time.sleep(3)
    print("pas charge apres %d s : docker logs %s" % (delai, cid[:12]), file=sys.stderr)
    return 1


def main():
    cible = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cible == "status":
        cid = conteneur()
        charge, nom = etat(cid) if cid else (False, None)
        pack = os.path.basename(actuel() or "?")
        print("Basalt : %s, pack %s%s" % ("charge" if charge else "pas pret", pack, " (alias %s)" % nom if nom else ""))
        return 0
    return basculer(cible)


if __name__ == "__main__":
    sys.exit(main())
