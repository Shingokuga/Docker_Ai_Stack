#!/usr/bin/env python3
"""purge-donnees.py — durees de conservation (RGPD, minimisation), passage quotidien.

    ./stack purge              simulation : ce qui serait supprime
    ./stack purge --appliquer  supprime
    ./stack purge --cron       installe la tache quotidienne (04:30, avec --appliquer)

Regles (surchargeables dans .env) :
- CONSERVATION_CHATS_JOURS=180 : conversation sans activite depuis 6 mois -> supprimee (avec son partage).
  Jamais : les conversations EPINGLEES, les notes, les memoires (c'est la que le modele range ce qui dure).
  Les fichiers joints a ces conversations partent aussi, sauf s'ils servent a une base de connaissances ou a
  une conversation gardee (disque + vecteurs).
- CONSERVATION_IMAGES_JOURS=30 : images de ComfyUI (output, input) plus vieilles -> supprimees. Les images
  deja livrees dans une conversation y restent jusqu'a la purge de la conversation.
0 = regle desactivee.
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

CODE = r'''
import asyncio, json, sys, time
jours, appliquer = int(sys.argv[1]), sys.argv[2] == "1"
from sqlalchemy import text
from open_webui.internal.db import get_async_db_context
async def main():
    limite = int(time.time()) - jours * 86400
    async with get_async_db_context() as s:
        chats = (await s.execute(text("select id from chat where updated_at < :l and not coalesce(pinned, false)"), {"l": limite})).scalars().all()
        fichiers = []
        if chats:
            fichiers = (await s.execute(text(
                "select distinct cf.file_id from chat_file cf where cf.chat_id = any(:c) "
                "and cf.file_id not in (select file_id from knowledge_file) "
                "and cf.file_id not in (select file_id from chat_file where not (chat_id = any(:c)))"), {"c": list(chats)})).scalars().all()
    if appliquer and chats:
        from open_webui.models.chats import Chats
        from open_webui.models.files import Files
        from open_webui.retrieval.vector.factory import VECTOR_DB_CLIENT
        from open_webui.storage.provider import Storage
        for c in chats:
            await Chats.delete_shared_chat_by_chat_id(c)
            await Chats.delete_chat_by_id(c)
        for f in fichiers:
            m = await Files.get_file_by_id(f)
            if m and m.path:
                try:
                    r = Storage.delete_file(m.path)
                    if asyncio.iscoroutine(r): await r
                except Exception:
                    pass
            try:
                r = VECTOR_DB_CLIENT.delete_collection(collection_name="file-" + f)
                if asyncio.iscoroutine(r): await r
            except Exception:
                pass
            await Files.delete_file_by_id(f)
    print("PURGE " + json.dumps({"chats": len(chats), "fichiers": len(fichiers)}))
asyncio.run(main())
'''


def main():
    env = cwt.read_env()
    appliquer = "--appliquer" in sys.argv
    if "--cron" in sys.argv:
        ligne = "30 4 * * * cd %s && python3 scripts/purge-donnees.py --appliquer >> %s/purge-donnees.log 2>&1 # ustack-purge" % (ROOT, os.path.expanduser("~"))
        cron = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
        nouveau = "".join(l + "\n" for l in cron.splitlines() if "# ustack-purge" not in l) + ligne + "\n"
        subprocess.run(["crontab", "-"], input=nouveau, text=True, check=True)
        print("Tache installee : " + ligne)
        return 0
    j_chats = int(env.get("CONSERVATION_CHATS_JOURS") or 180)
    j_images = int(env.get("CONSERVATION_IMAGES_JOURS") or 30)
    verbe = "supprime" if appliquer else "a supprimer (simulation)"
    if j_chats > 0:
        cid = cwt.compose("ps", "-q", "open-webui").stdout.split()
        if cid:
            p = subprocess.run(["docker", "exec", "-i", "-w", "/app/backend", cid[0], "python3", "-", str(j_chats), "1" if appliquer else "0"],
                               input=CODE, capture_output=True, text=True, timeout=1800)
            l = [x for x in p.stdout.splitlines() if x.startswith("PURGE ")]
            if l:
                r = json.loads(l[0][6:])
                print("Conversations sans activite depuis %d jours (hors epinglees) : %d %s, %d fichier(s) joint(s)" % (j_chats, r["chats"], verbe, r["fichiers"]))
            else:
                print("Purge des conversations en echec : " + (p.stderr or p.stdout)[-400:], file=sys.stderr)
                return 1
    if j_images > 0:
        cid = cwt.compose("ps", "-q", "comfyui").stdout.split() or subprocess.run(["docker", "ps", "-q", "-f", "name=^comfyui$"], capture_output=True, text=True).stdout.split()
        if cid:
            n = 0
            for d in ("output", "input"):
                p = subprocess.run(["docker", "exec", cid[0], "sh", "-c",
                                    "find /root/ComfyUI/%s -type f \\( -iname '*.png' -o -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.webp' \\) -mtime +%d %s -print | wc -l"
                                    % (d, j_images, "-delete" if appliquer else "")], capture_output=True, text=True)
                n += int((p.stdout.strip() or "0").splitlines()[-1])
            print("Images ComfyUI de plus de %d jours : %d %s" % (j_images, n, verbe))
    return 0


if __name__ == "__main__":
    sys.exit(main())
