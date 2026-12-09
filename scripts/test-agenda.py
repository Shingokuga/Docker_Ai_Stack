#!/usr/bin/env python3
"""test-agenda.py — teste l'outil Agenda (CalDAV) contre un VRAI serveur CalDAV jetable (./stack test-agenda).

Un serveur Radicale temporaire est lance sur le reseau interne (conteneur « agenda-test-<id> », supprime a la fin),
l'outil openwebui-tools/agenda_caldav.py est execute DANS le conteneur open-webui (memes bibliotheques qu'en
service) avec un utilisateur dont les reglages personnels pointent vers ce serveur. Verifie : decouverte de
l'agenda a partir de l'adresse du compte, liste vide, refus sans confirmation, creation, relecture, creneaux libres
qui evitent le rendez-vous, evenement recurrent developpe par le serveur, dates invalides.
Aucun agenda reel n'est touche. Code 1 si un controle echoue.
"""
import json
import os
import subprocess
import sys
import time
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESEAU = os.environ.get("AGENDA_TEST_RESEAU", "ustack_ai_net")
OWUI = os.environ.get("AGENDA_TEST_OWUI", "ustack-open-webui-1")

SONDE = r'''
import asyncio, importlib.util, json, sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
spec = importlib.util.spec_from_file_location("ag", "/tmp/agenda_caldav.py"); ag = importlib.util.module_from_spec(spec); spec.loader.exec_module(ag)
import httpx
BASE = sys.argv[1]
tz = ZoneInfo("Europe/Paris")
t = ag.Tools()
user = {"id": "u", "role": "user", "valves": {"CALDAV_URL": BASE + "/test/", "CALDAV_UTILISATEUR": "test", "CALDAV_MOT_DE_PASSE": "x"}}
res = {}
async def main():
    async with httpx.AsyncClient(auth=("test", "x")) as c:
        r = await c.request("MKCALENDAR", BASE + "/test/travail/")
        res["mkcalendar"] = r.status_code
        demain = (datetime.now(tz) + timedelta(days=1)).date()
        while demain.weekday() >= 5:
            demain += timedelta(days=1)
        lundi_rec = demain - timedelta(days=0)
        ics = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:test\r\nBEGIN:VEVENT\r\nUID:rec-1\r\nDTSTAMP:20260101T000000Z\r\n"
               "DTSTART;TZID=Europe/Paris:%sT080000\r\nDTEND;TZID=Europe/Paris:%sT083000\r\nRRULE:FREQ=DAILY;COUNT=10\r\n"
               "SUMMARY:Point quotidien\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n") % (lundi_rec.strftime("%Y%m%d"), lundi_rec.strftime("%Y%m%d"))
        r = await c.put(BASE + "/test/travail/rec-1.ics", content=ics.encode(), headers={"Content-Type": "text/calendar"})
        res["put_recurrent"] = r.status_code
    jour = demain.strftime("%Y-%m-%d")
    res["liste_initiale"] = await t.agenda_evenements(debut=jour, fin=jour, __user__=user)
    res["sans_confirmation"] = await t.agenda_creer_rendez_vous("RDV Durand SARL", jour + " 10:00", 90, lieu="Visio", __user__=user)
    res["creation"] = await t.agenda_creer_rendez_vous("RDV Durand SARL", jour + " 10:00", 90, lieu="Visio", confirme=True, __user__=user)
    res["liste_apres"] = await t.agenda_evenements(debut=jour, fin=jour, __user__=user)
    res["recherche"] = await t.agenda_evenements(debut=jour, fin=jour, recherche="durand", __user__=user)
    res["creneaux"] = await t.agenda_creneaux_libres(duree_minutes=60, a_partir_du=jour, jours=1, heures="08:00-13:00", __user__=user)
    res["chevauchement"] = await t.agenda_creer_rendez_vous("Autre", jour + " 10:30", 30, confirme=True, __user__=user)
    res["refus_dialogue"] = await t.agenda_creer_rendez_vous("Refuse", jour + " 15:00", 30, __user__=user, __event_call__=refuse)
    res["date_invalide"] = await t.agenda_creer_rendez_vous("X", "demain", confirme=True, __user__=user)
    res["passe"] = await t.agenda_creer_rendez_vous("X", "2020-01-06 10:00", confirme=True, __user__=user)
    res["trois_jours"] = await t.agenda_evenements(debut=jour, fin=(demain + timedelta(days=2)).strftime("%Y-%m-%d"), __user__=user)
    res["jour"] = jour
async def refuse(d):
    return False
asyncio.run(main())
print(json.dumps(res, ensure_ascii=False))
'''


def sh(*a, **k):
    return subprocess.run(list(a), capture_output=True, text=True, **k)


def main():
    nom = "agenda-test-" + uuid.uuid4().hex[:6]
    r = sh("docker", "run", "-d", "--rm", "--name", nom, "--network", RESEAU, "python:3.12-slim", "sh", "-c",
           "pip install -q radicale==3.* >/dev/null 2>&1 && python -m radicale --auth-type none "
           "--storage-filesystem-folder /tmp/r --server-hosts 0.0.0.0:5232")
    if r.returncode:
        print("lancement de Radicale impossible :", r.stderr.strip()[:300])
        return 1
    echecs = []
    try:
        base = "http://%s:5232" % nom
        for _ in range(60):
            if sh("docker", "exec", OWUI, "python3", "-c",
                  "import httpx,sys; sys.exit(0 if httpx.get('%s/.web/', timeout=2).status_code < 500 else 1)" % base).returncode == 0:
                break
            time.sleep(2)
        else:
            print("Radicale ne repond pas")
            return 1
        sh("docker", "cp", os.path.join(ROOT, "openwebui-tools", "agenda_caldav.py"), OWUI + ":/tmp/agenda_caldav.py")
        r = sh("docker", "exec", "-i", OWUI, "python3", "-", base, input=SONDE)
        if r.returncode:
            print(r.stderr[-1500:])
            return 1
        res = json.loads(r.stdout.strip().splitlines()[-1])

        def verifier(nom_, ok, detail=""):
            print(("✅ " if ok else "❌ ") + nom_ + ("" if ok else "  — " + str(detail)[:300]))
            if not ok:
                echecs.append(nom_)

        verifier("agenda cree et evenement recurrent depose", res["mkcalendar"] in (201, 200) and res["put_recurrent"] in (201, 204), res)
        verifier("decouverte depuis l'adresse du compte + recurrence developpee", "Point quotidien" in res["liste_initiale"], res["liste_initiale"])
        verifier("recurrence developpee par le serveur (3 jours = 3 occurrences)", res["trois_jours"].count("Point quotidien") == 3, res["trois_jours"])
        verifier("rien cree sans confirmation", "A confirmer" in res["sans_confirmation"], res["sans_confirmation"])
        verifier("creation apres confirmation", res["creation"].startswith("Rendez-vous cree"), res["creation"])
        verifier("relecture du rendez-vous", "RDV Durand SARL" in res["liste_apres"] and "Visio" in res["liste_apres"], res["liste_apres"])
        verifier("recherche par mot", "Durand" in res["recherche"] and "Point quotidien" not in res["recherche"], res["recherche"])
        cr = res["creneaux"]
        verifier("creneaux libres evitent 8h-8h30 et 10h-11h30",
                 "08h30-09h30" in cr and "11h30-12h30" in cr and "10h00" not in cr and "08h00-" not in cr, cr)
        verifier("chevauchement signale", "chevauche" in res["chevauchement"], res["chevauchement"])
        verifier("refus dans la fenetre de confirmation", "refuse" in res["refus_dialogue"], res["refus_dialogue"])
        verifier("date invalide refusee", "invalide" in res["date_invalide"], res["date_invalide"])
        verifier("date passee refusee", "passe" in res["passe"], res["passe"])
    finally:
        sh("docker", "rm", "-f", nom)
        sh("docker", "exec", OWUI, "rm", "-f", "/tmp/agenda_caldav.py")
    print("\n%s : %d controle(s) en echec" % ("ECHEC" if echecs else "OK", len(echecs)))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
