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

    # Rafraîchi EN PLACE (on ne renomme jamais le dossier racine) : le bac à sable monte ce
    # dossier en bind :ro ; un rename changerait l'inode et le conteneur verrait un miroir vide
    # jusqu'à sa recréation. On copie donc fichier par fichier, puis on purge le non-suivi.
    os.makedirs(MIRROR, exist_ok=True)
    tracked = set(files)
    for f in files:
        src = os.path.join(REPO, f)
        dst = os.path.join(MIRROR, f)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    # Purge : tout ce qui traîne dans le miroir et n'est plus suivi par git disparaît.
    for root, dirs, fnames in os.walk(MIRROR, topdown=False):
        for name in fnames:
            rel = os.path.relpath(os.path.join(root, name), MIRROR)
            if rel not in tracked:
                os.remove(os.path.join(root, name))
        for name in dirs:
            p = os.path.join(root, name)
            if os.path.relpath(p, MIRROR) not in tracked and not os.listdir(p):
                os.rmdir(p)
    print("✅ miroir %s : %d fichiers suivis (depuis %s)" % (MIRROR, len(files), REPO))
    return 0


if __name__ == "__main__":
    sys.exit(main())
