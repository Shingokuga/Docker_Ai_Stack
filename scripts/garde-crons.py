#!/usr/bin/env python3
"""garde-crons.py — surveille les taches cron de la stack (qui surveille les surveillants).

    ./stack garde-crons           un passage : enveloppe les taches, controle, alerte si l'etat CHANGE
    ./stack garde-crons --etat    affiche l'etat de chaque tache sans alerter
    ./stack garde-crons --cron    installe la tache (toutes les 10 minutes)

Chaque tache « # ustack-NOM » du crontab est enveloppee par scripts/cron-garde.sh (qui note son code de sortie et
l'heure dans data/surveillance/crons/NOM.json). Ce script alerte si une tache a ECHOUE (code != 0) ou n'a PAS TOURNE
depuis plus de la duree prevue (cron mort, script plante avant la fin, machine eteinte). Il s'enveloppe lui-meme et
surveillance.py controle son battement de coeur : les deux se surveillent mutuellement.
Les alertes partent par le meme canal que surveillance.py (n8n -> Telegram, journal local si n8n est arrete).
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sp = importlib.util.spec_from_file_location("surveillance", os.path.join(ROOT, "scripts", "surveillance.py"))
surv = importlib.util.module_from_spec(sp)
_argv, sys.argv = sys.argv, sys.argv[:1]
sp.loader.exec_module(surv)
sys.argv = _argv

DOSSIER = os.path.join(ROOT, "data", "surveillance", "crons")
ETAT = os.path.join(DOSSIER, "_etat.json")
H = 3600
# Duree maximale sans execution reussie, par tache (au-dela : alerte). Une tache inconnue = 26 h.
MAX_SANS_EXECUTION = {
    "surveillance": 20 * 60, "parc": 20 * 60, "garde-crons": 40 * 60,
    "sauvegarde": 26 * H, "purge": 26 * H, "lecons": 26 * H, "eval-lecons": 26 * H,
    "eval-hebdo": 8 * 24 * H, "audit-nocturne": 26 * H,
}
LIGNE = re.compile(r"^(?P<debut>.*? cd \S+ && )(?P<cmd>.*?)(?P<fin> >> \S+ 2>&1 # ustack-(?P<nom>[\w-]+))\s*$")


def crontab():
    r = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def envelopper():
    """Ajoute l'enveloppe aux lignes « # ustack-NOM » qui n'en ont pas (les installateurs la perdent s'ils reecrivent la ligne)."""
    lignes, change = crontab().splitlines(), False
    for i, l in enumerate(lignes):
        m = LIGNE.match(l)
        if m and "cron-garde.sh" not in l:
            lignes[i] = "%sscripts/cron-garde.sh %s -- %s%s" % (m["debut"], m["nom"], m["cmd"], m["fin"])
            change = True
    if change:
        subprocess.run(["crontab", "-"], input="\n".join(lignes) + "\n", text=True, check=True)
    return change


def taches():
    return sorted({m["nom"] for l in crontab().splitlines() if (m := LIGNE.match(l))})


def etat_taches(etat):
    """{nom: (probleme ou None, resume)}. etat['vue'][nom] = date a laquelle on a vu la tache enveloppee la 1re fois."""
    now, sortie = time.time(), {}
    for nom in taches():
        etat.setdefault("vue", {}).setdefault(nom, now)
        chemin = os.path.join(DOSSIER, nom + ".json")
        try:
            hb = json.load(open(chemin))
        except (OSError, ValueError):
            hb = None
        limite = MAX_SANS_EXECUTION.get(nom, 26 * H)
        if hb is None:
            ref = etat["vue"][nom]
            pb = "Tache « %s » : aucune execution constatee depuis %d h" % (nom, (now - ref) // H) if now - ref > limite else None
            sortie[nom] = (pb, "jamais executee depuis l'enveloppe")
            continue
        age = now - hb["fin"]
        resume = "derniere fin il y a %d min, code %s" % (age // 60, hb["code"])
        if hb["code"] != 0:
            sortie[nom] = ("Tache « %s » en ECHEC (code %s, il y a %d min) : voir son journal dans ~/" % (nom, hb["code"], age // 60), resume)
        elif age > limite:
            sortie[nom] = ("Tache « %s » n'a pas tourne depuis %.1f h (attendue toutes les %.1f h au plus)" % (nom, age / H, limite / H), resume)
        else:
            sortie[nom] = (None, resume)
    return sortie


def main():
    env = surv.cwt.read_env()
    if "--cron" in sys.argv:
        ligne = "*/10 * * * * cd %s && scripts/cron-garde.sh garde-crons -- python3 scripts/garde-crons.py >> %s/garde-crons.log 2>&1 # ustack-garde-crons" % (ROOT, os.path.expanduser("~"))
        nouveau = "".join(l + "\n" for l in crontab().splitlines() if "# ustack-garde-crons" not in l) + ligne + "\n"
        subprocess.run(["crontab", "-"], input=nouveau, text=True, check=True)
        print("Tache installee : " + ligne)
        return 0
    if "--etat" not in sys.argv and envelopper():
        print("enveloppe posee sur les taches cron")
    etat = json.load(open(ETAT)) if os.path.exists(ETAT) else {}
    res = etat_taches(etat)
    if "--etat" in sys.argv:
        for nom, (pb, resume) in res.items():
            print("%-14s %s  %s" % (nom, "OK  " if pb is None else "ALERTE", pb or resume))
        return 0
    actuels = {n: pb for n, (pb, _) in res.items() if pb}
    anciens = etat.get("alertes", {})
    alertes = [("alerte", pb) for n, pb in actuels.items() if anciens.get(n) != pb and n not in anciens]
    alertes += [("retabli", "Retabli : tache « %s » de nouveau a l'heure" % n) for n in anciens if n not in actuels and n in res]
    surv.envoyer(env, alertes)
    os.makedirs(DOSSIER, exist_ok=True)
    etat["alertes"] = actuels
    json.dump(etat, open(ETAT, "w"), indent=1, ensure_ascii=False)
    if not alertes:
        print("%s : RAS (%d tache(s) surveillee(s), %d en alerte)" % (time.strftime("%H:%M"), len(res), len(actuels)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
