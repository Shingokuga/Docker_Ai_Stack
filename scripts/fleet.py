#!/usr/bin/env python3
"""fleet.py — inventaire du parc client (stacks, incidents, acces, contrats) dans fleet.db.

Base d'exploitation : <DATA_DIR>/exploitation/fleet.db (override --db). « Qui est encore en n8n 2.x ? »
devient une requete (versions) au lieu de quarante conversations.

  ./stack fleet init
  ./stack fleet stack-add <client> [--n8n TAG --openwebui TAG --vram Go --branche B --patch AAAA-MM-JJ --licence-fin AAAA-MM-JJ --preavis 60 --note ...]
  ./stack fleet stacks [--client C]
  ./stack fleet versions                 # versions livrees par client (n8n / open-webui)
  ./stack fleet incident-add <client> <critique|alerte|info> <resume> [--ouvert]
  ./stack fleet incidents [--client C] [--ouverts]
  ./stack fleet incident-close <id>
  ./stack fleet acces-add <client> <cree_le AAAA-MM-JJ> [--vue AAAA-MM-JJ] [--actif/--inactif] [--note ...]
  ./stack fleet acces [--client C] [--inactifs J]     # acces inactifs depuis J jours (defaut 90)
  ./stack fleet contrat-add <client> [--licence-fin AAAA-MM-JJ --preavis 60 --redevance EUR --note ...]
  ./stack fleet contrats [--client C]
  ./stack fleet echeances [--jours 90]   # licences a echeance + rappels de preavis (J-75) dans les N prochains jours
  ./stack fleet export [--json]          # dump JSON pour archivage versionne (documents/)
"""
import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exploitation_db as edb

SCHEMA = """
CREATE TABLE IF NOT EXISTS stacks (
  id INTEGER PRIMARY KEY, client TEXT NOT NULL, tag_owui TEXT, branche_n8n TEXT,
  versions_lock_sha TEXT, vram_go REAL, derniere_patch TEXT, licence_fin TEXT,
  preavis_jours INTEGER DEFAULT 60, note TEXT, maj TEXT,
  UNIQUE(client));
CREATE TABLE IF NOT EXISTS incidents (
  id INTEGER PRIMARY KEY, client TEXT NOT NULL, date TEXT NOT NULL,
  niveau TEXT NOT NULL, resume TEXT, statut TEXT DEFAULT 'ouvert',
  notifie_client_le TEXT, cloture_le TEXT);
CREATE TABLE IF NOT EXISTS acces (
  id INTEGER PRIMARY KEY, client TEXT NOT NULL, cle TEXT, cree_le TEXT,
  derniere_vue TEXT, statut TEXT DEFAULT 'actif', note TEXT,
  UNIQUE(client, cle));
CREATE TABLE IF NOT EXISTS contrats (
  id INTEGER PRIMARY KEY, client TEXT NOT NULL UNIQUE, licence_fin TEXT,
  preavis_jours INTEGER DEFAULT 60, redevance_eur REAL, note TEXT);
"""


def aujourdhui():
    return datetime.date.today().isoformat()


def _d(s):
    """date.fromisoformat sur, ou None si absent/mal forme (une date invalide ne doit pas tuer tout un rapport)."""
    try:
        return datetime.date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def main():
    p = argparse.ArgumentParser(prog="fleet", description="Inventaire du parc client (fleet.db).")
    p.add_argument("--db", help="chemin de la base (defaut <DATA_DIR>/exploitation/fleet.db)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="creer/verifier les tables")

    s = sub.add_parser("stack-add", help="ajouter/mettre a jour une stack client")
    s.add_argument("client")
    s.add_argument("--owui", dest="tag_owui"); s.add_argument("--n8n", dest="branche_n8n")
    s.add_argument("--sha", dest="versions_lock_sha"); s.add_argument("--vram", type=float)
    s.add_argument("--patch", dest="derniere_patch"); s.add_argument("--licence-fin", dest="licence_fin")
    s.add_argument("--preavis", type=int); s.add_argument("--note")

    s = sub.add_parser("stacks"); s.add_argument("--client")

    sub.add_parser("versions", help="versions livrees par client")

    s = sub.add_parser("incident-add"); s.add_argument("client"); s.add_argument("niveau"); s.add_argument("resume")
    s.add_argument("--notifie", dest="notifie_client_le")

    s = sub.add_parser("incidents"); s.add_argument("--client"); s.add_argument("--ouverts", action="store_true")
    s = sub.add_parser("incident-close"); s.add_argument("id", type=int)

    s = sub.add_parser("acces-add"); s.add_argument("client"); s.add_argument("cree_le")
    s.add_argument("--cle"); s.add_argument("--vue"); s.add_argument("--inactif", action="store_true"); s.add_argument("--note")
    s = sub.add_parser("acces"); s.add_argument("--client"); s.add_argument("--inactifs", type=int, default=90)

    s = sub.add_parser("contrat-add"); s.add_argument("client")
    s.add_argument("--licence-fin", dest="licence_fin"); s.add_argument("--preavis", type=int)
    s.add_argument("--redevance", type=float); s.add_argument("--note")
    s = sub.add_parser("contrats"); s.add_argument("--client")

    s = sub.add_parser("echeances"); s.add_argument("--jours", type=int, default=90)
    s = sub.add_parser("export"); s.add_argument("--json", action="store_true")

    a = p.parse_args()
    con = edb.ouvrir(edb.chemin_db("fleet", a.db), SCHEMA)

    if a.cmd == "init":
        print("fleet.db pret :", edb.chemin_db("fleet", a.db)); return
    if a.cmd == "stack-add":
        con.execute("""INSERT INTO stacks(client,tag_owui,branche_n8n,versions_lock_sha,vram_go,derniere_patch,licence_fin,preavis_jours,note,maj)
                       VALUES(?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(client) DO UPDATE SET tag_owui=coalesce(excluded.tag_owui,tag_owui),
                         branche_n8n=coalesce(excluded.branche_n8n,branche_n8n),
                         versions_lock_sha=coalesce(excluded.versions_lock_sha,versions_lock_sha),
                         vram_go=coalesce(excluded.vram_go,vram_go), derniere_patch=coalesce(excluded.derniere_patch,derniere_patch),
                         licence_fin=coalesce(excluded.licence_fin,licence_fin), preavis_jours=coalesce(excluded.preavis_jours,preavis_jours),
                         note=coalesce(excluded.note,note), maj=excluded.maj""",
                    (a.client, a.tag_owui, a.branche_n8n, a.versions_lock_sha, a.vram, a.derniere_patch,
                     a.licence_fin, a.preavis, a.note, aujourdhui()))
        con.commit(); print("stack enregistre :", a.client); return
    if a.cmd == "stacks":
        q = "SELECT client,branche_n8n,tag_owui,vram_go,derniere_patch,licence_fin,preavis_jours FROM stacks"
        args = []
        if a.client: q += " WHERE client=?"; args = [a.client]
        print(edb.tabulate(con.execute(q + " ORDER BY client", args))); return
    if a.cmd == "versions":
        print(edb.tabulate(con.execute("SELECT client,branche_n8n AS n8n,tag_owui AS open_webui,versions_lock_sha AS sha FROM stacks ORDER BY client")))
        return
    if a.cmd == "incident-add":
        con.execute("INSERT INTO incidents(client,date,niveau,resume,notifie_client_le) VALUES(?,?,?,?,?)",
                    (a.client, aujourdhui(), a.niveau, a.resume, a.notifie_client_le)); con.commit(); print("incident enregistre"); return
    if a.cmd == "incidents":
        q = "SELECT id,client,date,niveau,resume,statut FROM incidents"; args = []; w = []
        if a.client: w.append("client=?"); args.append(a.client)
        if a.ouverts: w.append("statut='ouvert'")
        if w: q += " WHERE " + " AND ".join(w)
        print(edb.tabulate(con.execute(q + " ORDER BY date DESC", args))); return
    if a.cmd == "incident-close":
        cur = con.execute("UPDATE incidents SET statut='clos', cloture_le=? WHERE id=?", (aujourdhui(), a.id)); con.commit()
        if cur.rowcount == 0:
            print("aucun incident id=%s" % a.id); sys.exit(1)
        print("incident", a.id, "clos"); return
    if a.cmd == "acces-add":
        con.execute("""INSERT INTO acces(client,cle,cree_le,derniere_vue,statut,note) VALUES(?,?,?,?,?,?)
                       ON CONFLICT(client,cle) DO UPDATE SET derniere_vue=coalesce(excluded.derniere_vue,derniere_vue),
                         statut=excluded.statut, cree_le=coalesce(excluded.cree_le,cree_le), note=coalesce(excluded.note,note)""",
                    (a.client, a.cle, a.cree_le, a.vue, "inactif" if a.inactif else "actif", a.note))
        con.commit(); print("acces enregistre"); return
    if a.cmd == "acces":
        seuil = (datetime.date.today() - datetime.timedelta(days=a.inactifs)).isoformat()
        q = ("SELECT id,client,cle,cree_le,derniere_vue,statut,"
             "CASE WHEN statut='inactif' THEN 'marque inactif'"
             " WHEN derniere_vue IS NULL AND cree_le<? THEN 'jamais vue'"
             " WHEN derniere_vue IS NOT NULL AND derniere_vue<? THEN 'vue ancienne'"
             " ELSE '' END AS motif FROM acces"); args = [seuil, seuil]; w = []
        if a.client: w.append("client=?"); args.append(a.client)
        if a.inactifs is not None:
            w.append("(statut='inactif' OR (derniere_vue IS NULL AND cree_le<?) OR (derniere_vue IS NOT NULL AND derniere_vue<?))")
            args += [seuil, seuil]
        if w: q += " WHERE " + " AND ".join(w)
        print(edb.tabulate(con.execute(q + " ORDER BY client", args))); return
    if a.cmd == "contrat-add":
        con.execute("""INSERT INTO contrats(client,licence_fin,preavis_jours,redevance_eur,note) VALUES(?,?,?,?,?)
                       ON CONFLICT(client) DO UPDATE SET licence_fin=coalesce(excluded.licence_fin,licence_fin),
                         preavis_jours=coalesce(excluded.preavis_jours,preavis_jours),
                         redevance_eur=coalesce(excluded.redevance_eur,redevance_eur), note=coalesce(excluded.note,note)""",
                    (a.client, a.licence_fin, a.preavis, a.redevance, a.note)); con.commit(); print("contrat enregistre"); return
    if a.cmd == "contrats":
        q = "SELECT client,licence_fin,preavis_jours,redevance_eur,note FROM contrats"
        args = []
        if a.client: q += " WHERE client=?"; args = [a.client]
        print(edb.tabulate(con.execute(q + " ORDER BY client", args))); return
    if a.cmd == "echeances":
        auj = datetime.date.today(); h = auj + datetime.timedelta(days=a.jours)
        # contrats = source de verite ; a defaut on reprend licence_fin/preavis saisis via stack-add (stacks).
        q = ("SELECT coalesce(ct.client, st.client) AS client,"
             " coalesce(ct.licence_fin, st.licence_fin) AS licence_fin,"
             " coalesce(ct.preavis_jours, st.preavis_jours, 60) AS preavis,"
             " ct.redevance_eur AS redevance FROM contrats ct"
             " FULL OUTER JOIN stacks st ON st.client = ct.client"
             " WHERE coalesce(ct.licence_fin, st.licence_fin) IS NOT NULL")
        lignes = []
        for c in con.execute(q).fetchall():
            fin = _d(c["licence_fin"])
            if not fin:
                continue
            rappel = fin - datetime.timedelta(days=(c["preavis"] or 60) + 15)  # J-75 pour preavis 60
            if fin < auj:
                lignes.append({"client": c["client"], "type": "licence EN RETARD", "date": c["licence_fin"],
                               "dans_jours": (fin - auj).days, "redevance_eur": c["redevance"]})
            elif fin <= h:
                lignes.append({"client": c["client"], "type": "licence fin", "date": c["licence_fin"],
                               "dans_jours": (fin - auj).days, "redevance_eur": c["redevance"]})
            if rappel < auj and fin >= auj:
                lignes.append({"client": c["client"], "type": "preavis DEPASSE", "date": rappel.isoformat(),
                               "dans_jours": (rappel - auj).days, "redevance_eur": c["redevance"]})
            elif rappel <= h:
                lignes.append({"client": c["client"], "type": "rappel preavis", "date": rappel.isoformat(),
                               "dans_jours": (rappel - auj).days, "redevance_eur": c["redevance"]})
        lignes.sort(key=lambda d: d["dans_jours"])
        print(edb.tabulate(lignes, ["client", "type", "date", "dans_jours", "redevance_eur"]) if lignes else "(aucune echeance dans %d jours)" % a.jours)
        return
    if a.cmd == "export":
        tables = ("stacks", "incidents", "acces", "contrats")
        if a.json:
            out = {t: [dict(r) for r in con.execute("SELECT * FROM %s" % t)] for t in tables}
            print(json.dumps(out, ensure_ascii=False, indent=2))
        else:
            for t in tables:
                print("## %s" % t)
                print(edb.tabulate(con.execute("SELECT * FROM %s" % t)))
                print()
        return


if __name__ == "__main__":
    main()
