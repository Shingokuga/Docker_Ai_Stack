#!/usr/bin/env python3
"""comptes.py — facturation et pilotage du CA (comptes.db), « CA par ligne ».

Base d'exploitation : <DATA_DIR>/exploitation/comptes.db (override --db). Une ligne par facture :
on sait ce que rapporte CHAQUE agent, pas juste le CA du mois.

  ./stack comptes init
  ./stack comptes add <numero> <client> --date AAAA-MM-JJ --agent A --type licence|BC|jour-homme|autre \
        --ht EUR [--tva 0.20] [--ttc EUR] [--echeance AAAA-MM-JJ] [--paye AAAA-MM-JJ] [--note ...]
        (si --ttc absent, ttc = ht * (1 + tva))
  ./stack comptes list [--client C] [--annee 2026] [--payees|--impayees]
  ./stack comptes ca [--par agent|client|type] [--annee 2026]   # total TTC (defaut : par agent)
  ./stack comptes mensuel [--annee 2026]                        # CA facture par mois
  ./stack comptes relances [--jours 0]                          # impayees echues (echeance passee), avec anciennete
  ./stack comptes export [--json]
"""
import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exploitation_db as edb

SCHEMA = """
CREATE TABLE IF NOT EXISTS factures (
  id INTEGER PRIMARY KEY, numero TEXT UNIQUE, client TEXT NOT NULL, agent TEXT, type TEXT,
  date_emission TEXT, ht REAL, tva REAL DEFAULT 0.20, ttc REAL, echeance TEXT, paye_le TEXT, note TEXT);
"""


def aujourdhui():
    return datetime.date.today().isoformat()


def _date(val, champ):
    """Valide une date AAAA-MM-JJ a l'ecriture (une date mal formee fausserait tri et rapports)."""
    if val is None:
        return None
    try:
        return datetime.date.fromisoformat(val).isoformat()
    except ValueError:
        raise SystemExit("date invalide pour %s : %r (attendu AAAA-MM-JJ)" % (champ, val))


def _ttc(a):
    if a.ttc is not None:
        return a.ttc
    if a.ht is None:
        return None  # aucun montant fourni (re-add) : ne ecrase pas le ttc existant (coalesce preserve)
    return round(a.ht * (1 + a.tva), 2)


def main():
    p = argparse.ArgumentParser(prog="comptes", description="Facturation et CA par ligne (comptes.db).")
    p.add_argument("--db", help="chemin de la base (defaut <DATA_DIR>/exploitation/comptes.db)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="creer/verifier la table")

    s = sub.add_parser("add", help="ajouter une facture")
    s.add_argument("numero"); s.add_argument("client")
    s.add_argument("--agent"); s.add_argument("--type", dest="type_")
    s.add_argument("--date", dest="date_emission"); s.add_argument("--ht", type=float)
    s.add_argument("--tva", type=float, default=0.20); s.add_argument("--ttc", type=float)
    s.add_argument("--echeance"); s.add_argument("--paye"); s.add_argument("--note")

    s = sub.add_parser("list"); s.add_argument("--client"); s.add_argument("--annee", type=int)
    s.add_argument("--payees", action="store_true"); s.add_argument("--impayees", action="store_true")

    s = sub.add_parser("ca"); s.add_argument("--par", choices=["agent", "client", "type"], default="agent")
    s.add_argument("--annee", type=int)

    s = sub.add_parser("mensuel"); s.add_argument("--annee", type=int)

    s = sub.add_parser("relances"); s.add_argument("--jours", type=int, default=0)

    sub.add_parser("export").add_argument("--json", action="store_true")
    a = p.parse_args()
    con = edb.ouvrir(edb.chemin_db("comptes", a.db), SCHEMA)

    if a.cmd == "init":
        print("comptes.db pret :", edb.chemin_db("comptes", a.db)); return
    if a.cmd == "add":
        existe = con.execute("SELECT 1 FROM factures WHERE numero=?", (a.numero,)).fetchone()
        if not existe and a.ht is None and a.ttc is None:
            p.error("nouvelle facture : il faut --ht ou --ttc (sinon elle serait enregistree comme 0 EUR)")
        date_em = _date(a.date_emission or (None if existe else aujourdhui()), "date")
        con.execute("""INSERT INTO factures(numero,client,agent,type,date_emission,ht,tva,ttc,echeance,paye_le,note)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(numero) DO UPDATE SET client=excluded.client,
                         agent=coalesce(excluded.agent,agent), type=coalesce(excluded.type,type),
                          date_emission=coalesce(excluded.date_emission,date_emission), ht=coalesce(excluded.ht,ht), tva=excluded.tva,
                         ttc=coalesce(excluded.ttc,ttc), echeance=coalesce(excluded.echeance,echeance),
                         paye_le=coalesce(excluded.paye_le,paye_le), note=coalesce(excluded.note,note)""",
                    (a.numero, a.client, a.agent, a.type_, date_em,
                     a.ht, a.tva, _ttc(a), _date(a.echeance, "echeance"), _date(a.paye, "paye"), a.note))
        con.commit(); print("facture enregistree :", a.numero); return
    if a.cmd == "list":
        q = "SELECT numero,client,agent,type,date_emission,ht,ttc,echeance,paye_le FROM factures"; args = []; w = []
        if a.client: w.append("client=?"); args.append(a.client)
        if a.annee: w.append("substr(date_emission,1,4)=?"); args.append(str(a.annee))
        if a.payees: w.append("paye_le IS NOT NULL")
        if a.impayees: w.append("paye_le IS NULL")
        if w: q += " WHERE " + " AND ".join(w)
        print(edb.tabulate(con.execute(q + " ORDER BY date_emission", args))); return
    if a.cmd == "ca":
        col = {"agent": "agent", "client": "client", "type": "type"}[a.par]
        q = "SELECT coalesce(%s,'(sans)') AS %s, count(*) AS nb, round(sum(ttc),2) AS ttc FROM factures" % (col, col)
        args = []
        if a.annee: q += " WHERE substr(date_emission,1,4)=?"; args = [str(a.annee)]
        q += " GROUP BY %s ORDER BY ttc DESC" % col
        print(edb.tabulate(con.execute(q, args)))
        tot = con.execute("SELECT round(sum(ttc),2) FROM factures" + (" WHERE substr(date_emission,1,4)=?" if a.annee else ""), args).fetchone()[0]
        print("TOTAL TTC :", tot, "(%s)" % (a.annee or "toutes annees")); return
    if a.cmd == "mensuel":
        q = "SELECT substr(date_emission,1,7) AS mois, count(*) AS nb, round(sum(ttc),2) AS ttc FROM factures"
        args = []
        if a.annee: q += " WHERE substr(date_emission,1,4)=?"; args = [str(a.annee)]
        q += " GROUP BY mois ORDER BY mois"
        print(edb.tabulate(con.execute(q, args))); return
    if a.cmd == "relances":
        auj = datetime.date.today()
        seuil = (auj - datetime.timedelta(days=a.jours)).isoformat()  # impayees echues depuis >= N jours
        q = ("SELECT numero,client,agent,ttc,echeance FROM factures WHERE paye_le IS NULL "
             "AND echeance IS NOT NULL AND echeance<=? ORDER BY echeance")
        rows = []
        for r in con.execute(q, (seuil,)):
            ech = datetime.date.fromisoformat(r["echeance"])
            impayee = {k: r[k] for k in r.keys()}
            impayee["retard_jours"] = (auj - ech).days
            rows.append(impayee)
        print(edb.tabulate(rows, ["numero", "client", "agent", "ttc", "echeance", "retard_jours"]) if rows else "(aucune impayee echue depuis %d jours)" % a.jours)
        return
    if a.cmd == "export":
        rows = [dict(r) for r in con.execute("SELECT * FROM factures")]
        if a.json:
            print(json.dumps({"factures": rows}, ensure_ascii=False, indent=2))
        else:
            print(edb.tabulate(con.execute("SELECT numero,client,agent,type,date_emission,ht,tva,ttc,echeance,paye_le FROM factures ORDER BY date_emission")))
        return


if __name__ == "__main__":
    main()
