#!/usr/bin/env python3
"""controle-secrets.py — secrets de .env trop faibles ou restes a leur valeur d'exemple (n'affiche aucune valeur).

    ./stack controle-secrets

Variables controlees : celles dont le nom contient PASSWORD, SECRET, KEY, SALT ou TOKEN (hors cles d'API
de services externes laissees vides). Signale : valeur identique a .env.example, moins de 16 caracteres,
mot courant (changeme, password, admin...), meme valeur partagee par plusieurs variables, droits de .env
differents de 600. Code de sortie 1 si un probleme est trouve. A lancer avant chaque installation client.
"""
import os
import re
import stat
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOTIF = re.compile(r"PASSWORD|SECRET|_KEY$|_KEY_|SALT|TOKEN")
FAIBLES = re.compile(r"^(change[-_]?me|password|motdepasse|admin|secret|test|demo|example|123456|azerty|qwerty)", re.I)
# Identifiants publics ou non secrets malgre leur nom
IGNORER = {"LANGFUSE_INIT_PROJECT_PUBLIC_KEY", "LITELLM_INSTANCE_KEY"}


def lire(chemin):
    env = {}
    if os.path.exists(chemin):
        for ligne in open(chemin, encoding="utf-8"):
            ligne = ligne.strip()
            if ligne and not ligne.startswith("#") and "=" in ligne:
                k, v = ligne.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def main():
    env, exemple = lire(os.path.join(ROOT, ".env")), lire(os.path.join(ROOT, ".env.example"))
    problemes = []
    mode = stat.S_IMODE(os.stat(os.path.join(ROOT, ".env")).st_mode)
    if mode != 0o600:
        problemes.append(".env a les droits %o (attendu 600 : chmod 600 .env)" % mode)
    vus = {}
    for k, v in sorted(env.items()):
        if not MOTIF.search(k) or k in IGNORER or not v or v.lower() == "none" or v.startswith("${"):
            continue
        if exemple.get(k) and v == exemple[k]:
            problemes.append("%s : valeur identique a .env.example" % k)
        elif FAIBLES.match(v):
            problemes.append("%s : mot courant" % k)
        elif len(v) < 16:
            problemes.append("%s : trop court (%d caracteres, minimum 16)" % (k, len(v)))
        vus.setdefault(v, []).append(k)
    for v, cles in vus.items():
        if len(cles) > 1:
            problemes.append("meme valeur partagee par : " + ", ".join(cles))
    n = sum(1 for k, v in env.items() if MOTIF.search(k) and k not in IGNORER and v)
    for p in problemes:
        print("A CORRIGER  " + p)
    print("%d secret(s) controle(s), %d probleme(s)" % (n, len(problemes)))
    return 1 if problemes else 0


if __name__ == "__main__":
    sys.exit(main())
