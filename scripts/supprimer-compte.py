#!/usr/bin/env python3
"""supprimer-compte.py — suppression COMPLETE d'un compte (droit a l'effacement, RGPD art. 17).

    ./stack supprimer-compte <email>              simulation : inventaire de ce qui sera efface
    ./stack supprimer-compte <email> --confirmer  efface

Open WebUI 0.13.5 ne supprime avec le compte que ses chats, groupes, commentaires, notifications et cles
d'API : fichiers (base, disque, vecteurs), memoires (base, vecteurs), notes, dossiers, bases de
connaissances, retours, partages... restent. Ce script efface d'abord tout cela, puis le compte :
- fichiers : stockage disque + vecteurs Qdrant (file-<id>) ; bases de connaissances : vecteurs ;
  memoires : vecteurs (user-memory-<id>) ;
- toutes les lignes des tables de donnees personnelles (TABLES ci-dessous) ;
- l'espace Fileshed (user_files/users/<id>) et les projets du studio video (projets/<id>) ;
- le compte lui-meme (API d'administration).
Les elements de CONFIGURATION crees par le compte (modeles, outils, fonctions, groupes, canaux, prompts,
skills) ne sont pas effaces : ils sont signales, a traiter a la main. Les comptes administrateurs sont refuses.
Langfuse et LiteLLM ne recoivent pas l'identite des utilisateurs : rien a y effacer.
"""
import importlib.util
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _argv

TABLES = ["api_key", "auth_session", "automation", "calendar", "calendar_event", "calendar_event_attendee",
          "channel_member", "chat", "chat_file", "chat_message", "chat_view_state", "chatidtag", "comment",
          "comment_reaction", "document", "feedback", "file", "folder", "folder_view_state", "group_member",
          "knowledge", "knowledge_directory", "knowledge_file", "memory", "message", "message_reaction", "note",
          "notification", "oauth_session", "pinned_note", "resource_tag", "shared_chat", "tag"]
CONFIG = ["app", "channel", "channel_file", "channel_webhook", "function", "group", "model", "prompt", "skill", "tool"]

# Execute DANS open-webui : vecteurs, fichiers sur disque, lignes en base.
CODE = r'''
import asyncio, json, os, shutil, sys
uid, effacer = sys.argv[1], sys.argv[2] == "1"
TABLES, CONFIG = json.loads(sys.argv[3]), json.loads(sys.argv[4])
from sqlalchemy import text
from open_webui.internal.db import get_async_db_context
async def main():
    rapport = {"lignes": {}, "config": {}, "fichiers_disque": 0, "vecteurs": 0}
    async with get_async_db_context() as s:
        existantes = set((await s.execute(text("select table_name from information_schema.columns where column_name='user_id' and table_schema='public'"))).scalars().all())
        for t in TABLES + CONFIG:
            if t in existantes:
                n = (await s.execute(text('select count(*) from "%s" where user_id = :u' % t), {"u": uid})).scalar()
                if n:
                    rapport["config" if t in CONFIG else "lignes"][t] = n
        fichiers = (await s.execute(text("select id, path from file where user_id = :u"), {"u": uid})).all()
        connaissances = (await s.execute(text("select id from knowledge where user_id = :u"), {"u": uid})).scalars().all()
    rapport["fichiers_disque"] = sum(1 for _, p in fichiers if p)
    if effacer:
        from open_webui.retrieval.vector.factory import VECTOR_DB_CLIENT
        from open_webui.storage.provider import Storage
        collections = ["file-" + f for f, _ in fichiers] + list(connaissances) + ["user-memory-" + uid]
        for c in collections:
            try:
                r = VECTOR_DB_CLIENT.delete_collection(collection_name=c)
                if asyncio.iscoroutine(r): await r
                rapport["vecteurs"] += 1
            except Exception:
                pass
        for _, p in fichiers:
            if p:
                try:
                    r = Storage.delete_file(p)
                    if asyncio.iscoroutine(r): await r
                except Exception:
                    pass
        async with get_async_db_context() as s:
            for t in rapport["lignes"]:
                await s.execute(text('delete from "%s" where user_id = :u' % t), {"u": uid})
            await s.commit()
        d = "/app/backend/data/user_files/users/" + uid
        if os.path.isdir(d):
            shutil.rmtree(d); rapport["fileshed"] = "efface"
    else:
        pass
    rapport.setdefault("fileshed", "present" if os.path.isdir("/app/backend/data/user_files/users/" + uid) else "absent")
    print("RAPPORT " + json.dumps(rapport))
asyncio.run(main())
'''


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if not args:
        print(__doc__)
        return 2
    email, confirmer = args[0].lower(), "--confirmer" in sys.argv
    env = cwt.read_env()
    ip = cwt.container_ip("open-webui")
    base = "http://%s:8080" % ip
    adm = cwt.WebUI(base, cwt.login(base, env["WEBUI_ADMIN_EMAIL"], env["WEBUI_ADMIN_PASSWORD"]))
    st, r = adm.call("GET", "/api/v1/users/?page=1&query=" + email)
    users = r.get("users", r) if isinstance(r, dict) else r
    u = next((x for x in users or [] if x.get("email", "").lower() == email), None)
    if not u:
        print("Aucun compte avec l'adresse %s." % email, file=sys.stderr)
        return 1
    if u.get("role") == "admin":
        print("Refus : %s est administrateur (retirer d'abord le role admin)." % email, file=sys.stderr)
        return 1
    uid = u["id"]
    print("Compte : %s <%s> (%s, role %s)" % (u.get("name"), email, uid, u.get("role")))
    cid = cwt.compose("ps", "-q", "open-webui").stdout.split()[0]
    p = subprocess.run(["docker", "exec", "-i", "-w", "/app/backend", cid, "python3", "-", uid, "1" if confirmer else "0",
                        json.dumps(TABLES), json.dumps(CONFIG)], input=CODE, capture_output=True, text=True, timeout=600)
    ligne = [l for l in p.stdout.splitlines() if l.startswith("RAPPORT ")]
    if not ligne:
        print("Echec dans Open WebUI : " + (p.stderr or p.stdout)[-600:], file=sys.stderr)
        return 1
    rap = json.loads(ligne[0][8:])
    projets = os.path.join(ROOT, "data", "studio-video", "projets", uid)
    print("Donnees personnelles : " + (", ".join("%s %d" % kv for kv in sorted(rap["lignes"].items())) or "aucune"))
    print("Fichiers sur disque : %d ; Fileshed : %s ; projets video : %s" % (
        rap["fichiers_disque"], rap.get("fileshed"), "presents" if os.path.isdir(projets) else "aucun"))
    if rap["config"]:
        print("A TRAITER A LA MAIN (configuration creee par ce compte, non effacee) : "
              + ", ".join("%s %d" % kv for kv in sorted(rap["config"].items())))
    if not confirmer:
        print("\nSimulation : rien n'est efface. Pour effacer : ./stack supprimer-compte %s --confirmer" % email)
        return 0
    if os.path.isdir(projets):
        sv = cwt.compose("ps", "-q", "studio-video").stdout.split()
        if sv:
            subprocess.run(["docker", "exec", sv[0], "rm", "-rf", "/projets/" + uid], check=False)
    st, rep = adm.call("DELETE", "/api/v1/users/" + uid)
    if st != 200:
        print("Donnees effacees, mais suppression du compte refusee : %s %s" % (st, rep), file=sys.stderr)
        return 1
    # Verification : plus aucune ligne, plus de dossiers
    p = subprocess.run(["docker", "exec", "-i", "-w", "/app/backend", cid, "python3", "-", uid, "0", json.dumps(TABLES), json.dumps([])],
                       input=CODE, capture_output=True, text=True, timeout=300)
    reste = json.loads([l for l in p.stdout.splitlines() if l.startswith("RAPPORT ")][0][8:])
    restes = reste["lignes"]
    if restes or reste.get("fileshed") == "present" or os.path.isdir(projets):
        print("ATTENTION, il reste : %s %s %s" % (restes, reste.get("fileshed"), "projets video" if os.path.isdir(projets) else ""))
        return 1
    print("Compte %s et toutes ses donnees effaces (%d vecteurs/collections supprimes)." % (email, rap["vecteurs"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
