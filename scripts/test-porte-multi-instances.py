#!/usr/bin/env python3
"""Test de comfyui-porte avec plusieurs instances ComfyUI (multi-GPU), sans ComfyUI ni GPU.

    python3 scripts/test-porte-multi-instances.py

Lance, dans l'image ustack-comfyui-porte:1 (aiohttp, sans reseau), deux faux ComfyUI et la porte de comfyui-porte/server.py,
puis verifie : repartition des travaux, prefixe d'instance des sorties, historique et fichiers retrouves sur la bonne
instance, file d'attente et cartes regroupees, websocket des deux instances, instance arretee, isolation des clients, et
qu'une seule instance (sans COMFYUI_URLS) ne change rien.
"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BANC = r'''
import asyncio, hashlib, importlib, json, os, sys, tempfile
import aiohttp
from aiohttp import web

res = []
def ok(titre, cond, detail=""):
    res.append(bool(cond))
    print(("OK  " if cond else "ECHEC ") + titre + ("" if cond or not detail else " : " + str(detail)[:400]), flush=True)

class FauxComfy:
    """Un ComfyUI minimal : /prompt garde le travail en file, /history le rend termine avec une sortie."""
    def __init__(self, port, nom):
        self.port, self.nom, self.travaux, self.fichiers, self.ws = port, nom, {}, {}, []
    async def prompt(self, r):
        d = await r.json()
        pid = "%s-%d" % (self.nom, len(self.travaux) + 1)
        self.travaux[pid] = d
        prefixe = next((n["inputs"]["filename_prefix"] for n in d["prompt"].values() if "filename_prefix" in n.get("inputs", {})), "x")
        nom = prefixe.rsplit("/", 1)[-1] + "_00001_.png"
        self.fichiers[nom] = b"PNG-" + self.nom.encode()
        self.travaux[pid]["_sortie"] = nom
        for w in [w for w in self.ws if not w.closed]:
            await w.send_str(json.dumps({"type": "executing", "data": {"prompt_id": pid, "de": self.nom}}))
        return web.json_response({"prompt_id": pid, "number": len(self.travaux)})
    async def queue(self, r):
        return web.json_response({"queue_running": [], "queue_pending": [[i, p, {}, {}, []] for i, p in enumerate(self.travaux)]})
    async def history(self, r):
        pid = r.match_info.get("pid")
        h = {p: {"outputs": {"9": {"images": [{"filename": t["_sortie"], "subfolder": "", "type": "output"}]}},
                 "status": {"completed": True, "status_str": "success"}} for p, t in self.travaux.items()}
        return web.json_response({pid: h[pid]} if pid in h else ({} if pid else h))
    async def view(self, r):
        n = r.query.get("filename")
        return web.Response(body=self.fichiers[n], content_type="image/png") if n in self.fichiers else web.Response(status=404)
    async def stats(self, r):
        return web.json_response({"system": {"comfyui_version": "0.4", "ram_total": 1}, "devices": [{"name": "carte " + self.nom, "vram_total": 1, "vram_free": 1}]})
    async def upload(self, r):
        form = await r.post()
        return web.json_response({"name": form["image"].filename, "subfolder": "", "type": "input"})
    async def wsh(self, r):
        w = web.WebSocketResponse()
        await w.prepare(r)
        self.ws.append(w)
        await w.send_str(json.dumps({"type": "status", "data": {"de": self.nom}}))
        async for _ in w:
            pass
        return w
    async def demarrer(self):
        app = web.Application()
        app.router.add_post("/prompt", self.prompt); app.router.add_get("/queue", self.queue)
        app.router.add_get("/history", self.history); app.router.add_get("/history/{pid}", self.history)
        app.router.add_get("/view", self.view); app.router.add_get("/system_stats", self.stats)
        app.router.add_post("/upload/image", self.upload); app.router.add_get("/ws", self.wsh)
        self.runner = web.AppRunner(app); await self.runner.setup()
        self.site = web.TCPSite(self.runner, "127.0.0.1", self.port); await self.site.start()
    async def arreter(self):
        await self.runner.cleanup()

def charger_porte(urls, dossier):
    os.environ["COMFYUI_URL"] = urls[0]
    os.environ["COMFYUI_URLS"] = ",".join(urls) if len(urls) > 1 else ""
    os.environ["PORTE_CLES"] = os.path.join(dossier, "cles.json")
    os.environ["PORTE_REGISTRE"] = os.path.join(dossier, "registre.jsonl")
    sys.path.insert(0, "/porte")
    import server
    return importlib.reload(server)

CLE_A, CLE_B = "porte-cle-du-client-A-0123456789", "porte-cle-du-client-B-0123456789"
def h(c): return {"Authorization": "Bearer " + c}

def travail(prefixe="ComfyUI"):
    return {"prompt": {"3": {"class_type": "KSampler", "inputs": {}}, "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefixe}}}}

async def lancer_porte(server, port):
    app = server.creer_app()
    runner = web.AppRunner(app); await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    return runner

async def main():
    dossier = tempfile.mkdtemp()
    json.dump({hashlib.sha256(CLE_A.encode()).hexdigest(): "A", hashlib.sha256(CLE_B.encode()).hexdigest(): "B"},
              open(os.path.join(dossier, "cles.json"), "w"))
    c1, c2 = FauxComfy(9101, "un"), FauxComfy(9102, "deux")
    await c1.demarrer(); await c2.demarrer()
    server = charger_porte(["http://127.0.0.1:9101", "http://127.0.0.1:9102"], dossier)
    porte = await lancer_porte(server, 9100)
    P = "http://127.0.0.1:9100"
    async with aiohttp.ClientSession() as s:
        # websocket ouvert avant les travaux : il doit recevoir les messages des deux instances
        ws = await s.ws_connect(P + "/ws?clientId=client-test-1234", headers=h(CLE_A))
        r1 = await (await s.post(P + "/prompt", json=travail(), headers=h(CLE_A))).json()
        r2 = await (await s.post(P + "/prompt", json=travail("images/ComfyUI"), headers=h(CLE_A))).json()
        ok("deux travaux : un par instance (la moins chargee)", r1["prompt_id"].startswith("un") and r2["prompt_id"].startswith("deux"), (r1, r2))
        p1 = c1.travaux[r1["prompt_id"]]["prompt"]["9"]["inputs"]["filename_prefix"]
        p2 = c2.travaux[r2["prompt_id"]]["prompt"]["9"]["inputs"]["filename_prefix"]
        ok("sorties prefixees par instance (i1_, i2_), sous-dossier garde", p1 == "i1_ComfyUI" and p2 == "images/i2_ComfyUI", (p1, p2))
        recus = []
        try:
            while len(recus) < 4:
                m = await asyncio.wait_for(ws.receive(), 3)
                recus.append(json.loads(m.data)["data"].get("de"))
        except asyncio.TimeoutError:
            pass
        ok("websocket : messages des deux instances", "un" in recus and "deux" in recus, recus)
        await ws.close()
        hist = await (await s.get(P + "/history/" + r2["prompt_id"], headers=h(CLE_A))).json()
        ok("historique d'un travail lu sur son instance", r2["prompt_id"] in hist, hist)
        tout = await (await s.get(P + "/history", headers=h(CLE_A))).json()
        ok("historique complet regroupe des deux instances", set(tout) == {r1["prompt_id"], r2["prompt_id"]}, list(tout))
        sortie = hist[r2["prompt_id"]]["outputs"]["9"]["images"][0]["filename"]
        rv = await s.get(P + "/view", params={"filename": sortie, "type": "output"}, headers=h(CLE_A))
        ok("fichier de l'instance 2 servi (essai sur l'instance 1 puis la 2)", rv.status == 200 and await rv.read() == b"PNG-deux", rv.status)
        ok("isolation : B ne voit ni l'historique ni le fichier de A",
           await (await s.get(P + "/history", headers=h(CLE_B))).json() == {}
           and (await s.get(P + "/view", params={"filename": sortie, "type": "output"}, headers=h(CLE_B))).status == 404)
        q = await (await s.get(P + "/queue", headers=h(CLE_A))).json()
        ok("file d'attente : compteurs des deux instances, sans contenu", len(q["queue_pending"]) == 2 and q["queue_pending"][0][1] == "-", q)
        st = await (await s.get(P + "/system_stats", headers=h(CLE_A))).json()
        ok("cartes des deux instances, sans RAM", [d["name"] for d in st["devices"]] == ["carte un", "carte deux"] and '"ram_total"' not in json.dumps(st), st)
        ok("registre : instance de chaque travail notee",
           any('"t": "i"' in l and r2["prompt_id"] in l for l in open(os.path.join(dossier, "registre.jsonl"))))
        await c2.arreter()
        r3 = await s.post(P + "/prompt", json=travail(), headers=h(CLE_A))
        ok("instance 2 arretee : le travail part sur l'instance 1", r3.status == 200 and (await r3.json())["prompt_id"].startswith("un"))
        st = await s.get(P + "/system_stats", headers=h(CLE_A))
        ok("instance 2 arretee : /system_stats repond encore", st.status == 200)
    await porte.cleanup()

    # Une seule instance : comportement d'avant (aucun prefixe, rien de plus dans le registre)
    dossier1 = tempfile.mkdtemp()
    os.replace(os.path.join(dossier, "cles.json"), os.path.join(dossier1, "cles.json"))
    server = charger_porte(["http://127.0.0.1:9101"], dossier1)
    ok("sans COMFYUI_URLS : une instance, COMFYUI_URL", server.INSTANCES == ["http://127.0.0.1:9101"])
    porte = await lancer_porte(server, 9103)
    async with aiohttp.ClientSession() as s:
        r = await (await s.post("http://127.0.0.1:9103/prompt", json=travail(), headers=h(CLE_A))).json()
        ok("une instance : filename_prefix inchange", c1.travaux[r["prompt_id"]]["prompt"]["9"]["inputs"]["filename_prefix"] == "ComfyUI")
    ok("une instance : pas d'entree d'instance au registre", not any('"t": "i"' in l for l in open(os.path.join(dossier1, "registre.jsonl"))))
    await porte.cleanup(); await c1.arreter()
    print("\n%d/%d reussis" % (sum(res), len(res)))
    sys.exit(0 if all(res) else 1)

asyncio.run(main())
'''


def main():
    with tempfile.TemporaryDirectory() as d:
        banc = os.path.join(d, "banc.py")
        with open(banc, "w") as f:
            f.write(BANC)
        os.chmod(d, 0o755)
        os.chmod(banc, 0o644)
        r = subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", "nobody",
                            "-v", os.path.join(ROOT, "comfyui-porte") + ":/porte:ro", "-v", d + ":/banc:ro",
                            "--entrypoint", "python", "ustack-comfyui-porte:1", "-u", "/banc/banc.py"], timeout=180)
        return r.returncode


if __name__ == "__main__":
    sys.exit(main())
