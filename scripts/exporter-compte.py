#!/usr/bin/env python3
"""exporter-compte.py — export de toutes les donnees d'un compte (droit d'acces et portabilite, RGPD art. 15 et 20).

    ./stack exporter-compte <email>

Produit $SAUVEGARDES_DIR/exports/<email>-<date>.zip (mode 600) contenant :
  compte.json            profil (nom, e-mail, role, dates)
  conversations.json     toutes les conversations (format d'export d'Open WebUI)
  memoires.json, notes.json, dossiers.json, connaissances.json
  fichiers/              les fichiers televerses ou generes (originaux)
  fileshed/              l'espace de travail Fileshed, s'il existe
  LISEZMOI.txt           ce que contient l'archive
A remettre a la personne par un canal sur ; l'archive contient des donnees personnelles.
"""
import importlib.util
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _argv

CODE = r'''
import asyncio, json, os, sys, zipfile, datetime
uid, sortie = sys.argv[1], sys.argv[2]
from sqlalchemy import text
from open_webui.internal.db import get_async_db_context
def ligne(r):
    d = dict(r._mapping)
    return {k: (v.isoformat() if isinstance(v, (datetime.date, datetime.datetime)) else v) for k, v in d.items()}
async def main():
    async with get_async_db_context() as s:
        q = lambda sql: s.execute(text(sql), {"u": uid})
        compte = [ligne(r) for r in (await q('select id, name, email, role, created_at, updated_at, last_active_at from "user" where id = :u')).all()]
        chats = [ligne(r) for r in (await q("select id, title, chat, created_at, updated_at, folder_id, archived from chat where user_id = :u order by created_at")).all()]
        memoires = [ligne(r) for r in (await q("select id, content, created_at, updated_at from memory where user_id = :u")).all()]
        notes = [ligne(r) for r in (await q("select id, title, data, created_at, updated_at from note where user_id = :u")).all()]
        dossiers = [ligne(r) for r in (await q("select id, name, parent_id, created_at from folder where user_id = :u")).all()]
        conn = [ligne(r) for r in (await q("select id, name, description, created_at from knowledge where user_id = :u")).all()]
        fichiers = (await q("select id, filename, path from file where user_id = :u")).all()
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        for nom, d in (("compte", compte), ("conversations", chats), ("memoires", memoires), ("notes", notes),
                       ("dossiers", dossiers), ("connaissances", conn)):
            z.writestr(nom + ".json", json.dumps(d, ensure_ascii=False, indent=1, default=str))
        n = 0
        for fid, nom, p in fichiers:
            if p and os.path.isfile(p):
                z.write(p, "fichiers/%s_%s" % (fid[:8], os.path.basename(nom or p))); n += 1
        fs = "/app/backend/data/user_files/users/" + uid
        for racine, _, noms in os.walk(fs):
            for x in noms:
                z.write(os.path.join(racine, x), "fileshed/" + os.path.relpath(os.path.join(racine, x), fs))
        z.writestr("LISEZMOI.txt", "Export de vos donnees (%s).\n%d conversation(s), %d memoire(s), %d note(s), %d dossier(s), "
                   "%d base(s) de connaissances, %d fichier(s).\nLes fichiers .json (format JSON standard) se lisent avec "
                   "un editeur de texte ou tout outil de traitement de donnees.\n"
                   % (datetime.date.today().isoformat(), len(chats), len(memoires), len(notes), len(dossiers), len(conn), n))
    print("EXPORT %d %d %d %d" % (len(chats), len(memoires), len(notes), n))
asyncio.run(main())
'''


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if not args:
        print(__doc__)
        return 2
    email = args[0].lower()
    env = cwt.read_env()
    base = "http://%s:8080" % cwt.container_ip("open-webui")
    adm = cwt.WebUI(base, cwt.login(base, env["WEBUI_ADMIN_EMAIL"], env["WEBUI_ADMIN_PASSWORD"]))
    st, r = adm.call("GET", "/api/v1/users/?page=1&query=" + email)
    users = r.get("users", r) if isinstance(r, dict) else r
    u = next((x for x in users or [] if x.get("email", "").lower() == email), None)
    if not u:
        print("Aucun compte avec l'adresse %s." % email, file=sys.stderr)
        return 1
    cid = cwt.compose("ps", "-q", "open-webui").stdout.split()[0]
    tmp = "/tmp/export-%s.zip" % u["id"]
    p = subprocess.run(["docker", "exec", "-i", "-w", "/app/backend", cid, "python3", "-", u["id"], tmp],
                       input=CODE, capture_output=True, text=True, timeout=900)
    ligne = [l for l in p.stdout.splitlines() if l.startswith("EXPORT ")]
    if not ligne:
        print("Echec : " + (p.stderr or p.stdout)[-600:], file=sys.stderr)
        return 1
    dossier = os.path.join(os.path.expanduser(env.get("SAUVEGARDES_DIR") or "~/sauvegardes-ustack"), "exports")
    os.makedirs(dossier, exist_ok=True)
    os.chmod(dossier, 0o700)
    dest = os.path.join(dossier, "%s-%s.zip" % (email.replace("@", "_at_"), time.strftime("%Y-%m-%d_%H%M")))
    subprocess.run(["docker", "cp", "%s:%s" % (cid, tmp), dest], check=True, capture_output=True)
    subprocess.run(["docker", "exec", cid, "rm", "-f", tmp])
    os.chmod(dest, 0o600)
    c, mem, notes, f = ligne[0].split()[1:]
    print("Export de %s : %s conversation(s), %s memoire(s), %s note(s), %s fichier(s)\n-> %s (%d Ko, mode 600)"
          % (email, c, mem, notes, f, dest, os.path.getsize(dest) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
