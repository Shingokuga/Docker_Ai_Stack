#!/usr/bin/env python3
"""matin.py — le « matin de KM » : une page a 08:30, muette si tout est vert.

Agrège ce qui merite un regard ce matin, sans rien inventer (lit l'etat deja mesure/stocke) :
  - services : problems de sante en cours (lus dans data/surveillance/etat.json, ecrit par la surveillance)
  - incidents : incidents OUVERTS dans fleet.db
  - factures : factures IMPAYEES ECHUES dans comptes.db
  - echeances : licences a echeance / rappels de preavis (J-75) dans les N prochains jours (fleet.db)
  - acces : cles d'acces inactives depuis N jours (fleet.db)
  - patchs : stacks dont le dernier patch date de plus de N jours (fleet.db)

    ./stack matin                 la page (rien si tout est vert)
    ./stack matin --tout          force l'affichage meme si tout est vert
    ./stack matin --jours 30      fenetre echeances / seuil acces / seuil patch (defaut 30)
    ./stack matin --json          sortie machine (pour une automation)

Code de sortie : 0 = tout vert, 1 = au moins une rubrique rouge (pratique pour un condition n8n/cron).
"""
import argparse
import datetime
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exploitation_db as edb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ETAT = os.path.join(ROOT, "data", "surveillance", "etat.json")


def _d(s):
    try:
        return datetime.date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def _lire(chemin):
    """Ouvre une base d'exploitation en LECTURE seule ; None si elle n'existe pas encore.
    matin.py ne cree jamais de table : le schema appartient a fleet.py / comptes.py (source unique)."""
    if not os.path.exists(chemin):
        return None
    con = sqlite3.connect("file:" + chemin + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _q(con, sql, args=()):
    """Requete tolérante : [] si la table n'existe pas encore (base fraiche, rien a signaler)."""
    if con is None:
        return []
    try:
        return [dict(r) for r in con.execute(sql, args)]
    except sqlite3.OperationalError:
        return []


def services():
    if not os.path.exists(ETAT):
        return None  # pas mesure
    try:
        etat = json.load(open(ETAT, encoding="utf-8"))
    except (ValueError, OSError):
        return None
    pb = etat.get("problemes", {})
    return [{"cle": k, "niveau": v[0], "message": v[1]} for k, v in pb.items()]


def incidents(con):
    return _q(con, "SELECT client,date,niveau,resume FROM incidents WHERE statut='ouvert' ORDER BY date DESC")


def factures(con):
    auj = datetime.date.today().isoformat()
    out = _q(con, "SELECT numero,client,ttc,echeance FROM factures WHERE paye_le IS NULL "
                  "AND echeance IS NOT NULL AND echeance<=? ORDER BY echeance", (auj,))
    for d in out:
        ech = _d(d["echeance"])
        d["retard_jours"] = (datetime.date.today() - ech).days if ech else None
    return out


def echeances(con, jours):
    auj = datetime.date.today(); h = auj + datetime.timedelta(days=jours)
    q = ("SELECT coalesce(ct.client, st.client) AS client,"
         " coalesce(ct.licence_fin, st.licence_fin) AS licence_fin,"
         " coalesce(ct.preavis_jours, st.preavis_jours, 60) AS preavis FROM contrats ct"
         " FULL OUTER JOIN stacks st ON st.client = ct.client"
         " WHERE coalesce(ct.licence_fin, st.licence_fin) IS NOT NULL")
    lignes = []
    for c in _q(con, q):
        fin = _d(c["licence_fin"])
        if not fin:
            continue
        rappel = fin - datetime.timedelta(days=(c["preavis"] or 60) + 15)
        if fin < auj:
            lignes.append({"client": c["client"], "type": "licence EN RETARD", "date": c["licence_fin"], "dans": (fin - auj).days})
        elif fin <= h:
            lignes.append({"client": c["client"], "type": "licence fin", "date": c["licence_fin"], "dans": (fin - auj).days})
        elif rappel <= h:
            lignes.append({"client": c["client"], "type": "rappel preavis", "date": rappel.isoformat(), "dans": (rappel - auj).days})
    lignes.sort(key=lambda x: x["dans"])
    return lignes


def acces(con, jours):
    seuil = (datetime.date.today() - datetime.timedelta(days=jours)).isoformat()
    return _q(con, "SELECT client,cle,derniere_vue,cree_le FROM acces WHERE statut='inactif' "
                   "OR (derniere_vue IS NULL AND cree_le<?) OR (derniere_vue IS NOT NULL AND derniere_vue<?)", (seuil, seuil))


def patchs(con, jours):
    seuil = (datetime.date.today() - datetime.timedelta(days=jours)).isoformat()
    return _q(con, "SELECT client,derniere_patch FROM stacks WHERE derniere_patch IS NOT NULL AND derniere_patch<? "
                   "ORDER BY derniere_patch", (seuil,))


def main():
    p = argparse.ArgumentParser(prog="matin", description="Le matin de KM : une page, muet si tout est vert.")
    p.add_argument("--db-fleet"); p.add_argument("--db-comptes")
    p.add_argument("--jours", type=int, default=30)
    p.add_argument("--tout", action="store_true", help="afficher meme si tout est vert")
    p.add_argument("--json", action="store_true")
    a = p.parse_args()

    fcon = _lire(edb.chemin_db("fleet", a.db_fleet))
    ccon = _lire(edb.chemin_db("comptes", a.db_comptes))

    rubriques = {
        "services": services(),
        "incidents": incidents(fcon),
        "factures": factures(ccon),
        "echeances": echeances(fcon, a.jours),
        "acces": acces(fcon, a.jours),
        "patchs": patchs(fcon, a.jours),
    }
    rouge = {k: v for k, v in rubriques.items() if v}  # None (non mesure) ou [] = vert
    if a.json:
        print(json.dumps(rubriques, ensure_ascii=False, indent=2))
        return 1 if rouge else 0

    if not rouge and not a.tout:
        return 0  # tout vert : silence

    print("☀  Matin de KM — " + datetime.date.today().strftime("%A %d %B %Y"))
    titres = {"services": "Services", "incidents": "Incidents ouverts", "factures": "Factures en retard",
              "echeances": "Échéances (licences / préavis)", "acces": "Accès inactifs", "patchs": "Patchs en attente"}
    for cle, titre in titres.items():
        v = rubriques[cle]
        if v is None:
            print("\n%s : non mesure (aucun etat de surveillance)" % titre); continue
        if not v:
            print("\n%s : ✅" % titre); continue
        print("\n%s : ⚠️  %d" % (titre, len(v)))
        for it in v:
            if cle == "services":
                print("   - [%s] %s : %s" % (it["niveau"], it["cle"], it["message"]))
            elif cle == "incidents":
                print("   - %s (%s, %s) %s" % (it["client"], it["date"], it["niveau"], it["resume"] or ""))
            elif cle == "factures":
                print("   - %s — %s : %s EUR (échéance %s, %s j de retard)" % (it["numero"], it["client"], it["ttc"], it["echeance"], it["retard_jours"]))
            elif cle == "echeances":
                print("   - %s : %s le %s (dans %s j)" % (it["client"], it["type"], it["date"], it["dans"]))
            elif cle == "acces":
                print("   - %s : clé %s (dernière vue %s)" % (it["client"], it["cle"], it["derniere_vue"] or "jamais"))
            elif cle == "patchs":
                print("   - %s : dernier patch %s" % (it["client"], it["derniere_patch"]))
    return 1 if rouge else 0


if __name__ == "__main__":
    sys.exit(main())
