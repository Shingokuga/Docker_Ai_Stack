#!/usr/bin/env python3
"""sync-sandbox-mirror.py — reconstruit un MIROIR des fichiers suivis par git du dépôt,
pour que le bac à sable « open-terminal » n'expose que le code suivi (jamais .env*, data/,
*.bak*, .git/), même si le dépôt complet est monté en lecture seule.

Usage :
  python3 scripts/sync-sandbox-mirror.py [REPO] [MIRROR]
  REPO   par défaut : racine du dépôt (parent de scripts/).
  MIRROR par défaut : /home/kevin/open-terminal-sandbox/stack-test-tracked

Le miroir est reconstruit intégralement à chaque exécution (les fichiers supprimés du
dépôt disparaissent aussi). À lancer après chaque changement de code, puis recréer le
bac à sable si le chemin du miroir a changé (il ne change pas d'habitude : seul son
contenu est rafraîchi, le montage :ro le reflète déjà).
"""
import os
import subprocess
import sys
import shutil

REPO = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIRROR = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else "/home/kevin/open-terminal-sandbox/stack-test-tracked"


def main():
    if not os.path.isdir(os.path.join(REPO, ".git")):
        print("❌ %s n'est pas un dépôt git" % REPO)
        return 1
    r = subprocess.run(["git", "-C", REPO, "ls-files", "-z"], capture_output=True, text=True)
    if r.returncode != 0:
        print("❌ git ls-files a échoué : " + (r.stderr.strip()[:200] or "?"))
        return 1
    files = [f for f in r.stdout.split("\0") if f]
    if not files:
        print("❌ aucun fichier suivi (dépôt vide ?) — abandon (ne pas vider le miroir)")
        return 1

    # Miroir reconstruit ailleurs puis déplacé : jamais de fenêtre où le bac à sable voit un miroir vide.
    tmp = MIRROR + ".new"
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    os.makedirs(tmp)
    # Copie des fichiers suivis uniquement, arborescence préservée (tar depuis REPO).
    p = subprocess.run(["tar", "-cf", "-", "--null", "-T", "-"], input=("\0".join(files) + "\0").encode(),
                       cwd=REPO, capture_output=True)
    if p.returncode != 0:
        print("❌ tar (lecture des fichiers suivis) : " + (p.stderr.decode("utf-8", "replace").strip()[:200] or "?"))
        return 1
    u = subprocess.run(["tar", "-xf", "-", "-C", tmp], input=p.stdout, capture_output=True)
    if u.returncode != 0:
        print("❌ tar (écriture du miroir) : " + (u.stderr.decode("utf-8", "replace").strip()[:200] or "?"))
        return 1

    old = MIRROR + ".old"
    if os.path.exists(old):
        shutil.rmtree(old)
    if os.path.isdir(MIRROR):
        os.rename(MIRROR, old)
    os.rename(tmp, MIRROR)
    shutil.rmtree(old, ignore_errors=True)
    print("✅ miroir %s : %d fichiers suivis (depuis %s)" % (MIRROR, len(files), REPO))
    return 0


if __name__ == "__main__":
    sys.exit(main())
