#!/usr/bin/env python3
"""Garde-fou sur scripts/graft-mtp-head.py.

Le graft du head MTP (voir le module) est appele par scripts/download-vllm-model.py a
chaque installation client. Un detail d URL a deja casse le script en silence :
« refs/pr/3 » ecrit avec des slashes litteraux renvoie 404 sur Hugging Face, il faut
« refs%2Fpr%2F3 ». Le script echouait donc sur toute installation cliente, et rien
ne le signalait : la CI tourne en --no-gpu (le modele vLLM n est pas telecharge),
donc le graft n y est jamais exerce.

Ce test verifie ce qui peut l etre sans reseau : l encodage des URLs et la presence
des deux sources de repli.

Usage : python3 scripts/test-graft-mtp.py
"""

import os
import re
import sys
import urllib.parse

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(RACINE, 'scripts', 'graft-mtp-head.py')

ECHECS = []


def ok(msg):
    print('OK  ' + msg)


def ko(msg):
    print('KO  ' + msg)
    ECHECS.append(msg)


with open(SCRIPT, encoding='utf-8') as f:
    source = f.read()

# 1. la revision doit etre encodee dans l URL.
if 'urllib.parse.quote' not in source:
    ko('l URL n est pas encodee : refs/pr/3 avec des slashes litteraux renvoie 404')
else:
    ok('la revision est encodee (urllib.parse.quote)')

# 2. les URLs produites doivent contenir la forme encodee.
m = re.search(r'def url\(([^)]*)\):\n(.*?)\n\n', source, re.S)
if not m:
    ko('fonction url() introuvable')
else:
    corps = m.group(2)
    if 'quote(' in corps and "safe=''" in corps:
        ok('url() utilise quote(..., safe=\'\') : la barre oblique est bien encodee')
    else:
        ko('url() n encode pas la revision : ' + corps.strip().replace(chr(10), ' | ')[:110])

# 3. le resultat attendu : refs%2Fpr%2F3, et non refs/pr/3.
encode = urllib.parse.quote('refs/pr/3', safe='')
if encode != 'refs%2Fpr%2F3':
    ko('encode inattendu : ' + encode)
else:
    ok('refs/pr/3 s encode en ' + encode)

if 'resolve/refs/pr/3/' in source:
    ko('une URL avec des slashes litteraux est encore presente dans le script')
else:
    ok('aucune URL avec des slashes litteraux dans le script')

# 4. les deux sources de repli doivent etre presentes (le PR peut etre fusionne).
if "'main', GRAFT" in source:
    ok('repli sur la branche main present')
else:
    ko('pas de repli sur la branche main : le graft casserait si le PR etait fusionne')

# 5. le graft doit etre appele par le flux de telechargement.
DL = os.path.join(RACINE, 'scripts', 'download-vllm-model.py')
with open(DL, encoding='utf-8') as f:
    dl = f.read()
if 'greffer_mtp(' in dl and 'scripts/graft-mtp-head.py' in dl:
    ok('download-vllm-model.py appelle le graft')
else:
    ko('download-vllm-model.py n appelle pas le graft : il ne serait jamais applique')

# 6. le graft ne doit s executer qu apres la verification de l index des poids.
if dl.index('verifier_index_poids(cible)') < dl.index('greffer_mtp(repo, cible)'):
    ok('le graft s execute apres la verification complete de l index')
else:
    ko('le graft s execute avant la verification de l index des poids')

print('')
if ECHECS:
    print('%d controle(s) en echec' % len(ECHECS))
    sys.exit(1)
print('Tous les controles du graft MTP sont valides')