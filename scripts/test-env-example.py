#!/usr/bin/env python3
"""Garde-fou sur .env.example :

- aucune cle en double (docker compose lit la DERNIERE occurrence, get_env la PREMIERE :
  un doublon peut donc faire diverger la valeur vues par les deux, silencieusement) ;
- toute variable obligatoire du compose est declaree quelque part : .env.example (configurable
  par le client), versions.env (images epinglees) ou le compose lui-meme.

Usage : python3 scripts/test-env-example.py
"""

import os
import re
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_EX = os.path.join(RACINE, '.env.example')
VERSIONS = os.path.join(RACINE, 'versions.env')
COMPOSE = os.path.join(RACINE, 'docker-compose.yml')


def cles_de(chemin):
    out = set()
    if not os.path.isfile(chemin):
        return out
    with open(chemin, encoding='utf-8') as f:
        for l in f:
            m = re.match(r'^([A-Z][A-Z0-9_]*)=', l)
            if m:
                out.add(m.group(1))
    return out


def main():
    echecs = 0
    with open(ENV_EX, encoding='utf-8') as f:
        lignes = f.read().split('\n')

    # 1) cles en double dans .env.example
    cles = {}
    for i, l in enumerate(lignes, 1):
        m = re.match(r'^([A-Z][A-Z0-9_]*)=', l)
        if m:
            cles.setdefault(m.group(1), []).append(i)
    doublons = {k: v for k, v in cles.items() if len(v) > 1}
    if doublons:
        for k, v in sorted(doublons.items()):
            print('ECHEC cle en double : %s (lignes %s)' % (k, ', '.join(str(x) for x in v)))
        echecs += 1
    else:
        print('OK  aucune cle en double dans .env.example (%d cles)' % len(cles))

    # 2) variables obligatoires du compose
    with open(COMPOSE, encoding='utf-8') as f:
        compose = f.read()

    # $$ est un echappement compose (litteral $) : on ignore ces occurrences.
    # ${VAR:-defaut} : defaut -> sans risque. ${VAR:?err} et ${VAR} : obligatoire.
    requises = set()
    for brut in re.findall(r'(?<!\$)\$\{([^}]*)\}', compose):
        if ':-' in brut:
            continue
        nom = brut.split(':', 1)[0].split('?', 1)[0].strip()
        if re.fullmatch(r'[A-Z][A-Z0-9_]*', nom):
            requises.add(nom)

    declarees = cles_de(ENV_EX) | cles_de(VERSIONS)
    # Variables declarees dans le compose lui-meme (environment: d'un service).
    declarees |= set(re.findall(r'^\s+([A-Z][A-Z0-9_]*):', compose, re.M))

    manquantes = sorted(v for v in requises if v not in declarees)
    if manquantes:
        print('ECHEC variables obligatoires du compose non declarees : %s' % ', '.join(manquantes))
        echecs += 1
    else:
        print('OK  les %d variables obligatoires du compose sont toutes declarees' % len(requises))

    if echecs:
        print('%d verification(s) en echec' % echecs)
        return 1
    print('Test de .env.example : OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
