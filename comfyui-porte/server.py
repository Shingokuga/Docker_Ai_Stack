"""comfyui-porte — porte d'entree de ComfyUI pour les instances clientes (reseau partage_net).

ComfyUI n'a ni comptes ni cles : sur un reseau partage, n'importe quel client y lit l'historique et les images de tous les
autres (essai du 2026-12-09 : 61 travaux d'autres utilisateurs lisibles). Cette porte :
  - exige une cle par client (Authorization: Bearer ...), listee par empreinte SHA-256 dans cles.json ;
  - ne laisse un client lire que SES travaux (/history) et SES fichiers (/view) ;
  - prefixe les images televersees (/upload/image) du client : un client ne peut pas utiliser le fichier d'un autre ;
  - limite le nombre de travaux en attente par client (equite) ;
  - refuse /interrupt, /free et tout ce qui n'est pas dans la liste ci-dessous.
Le proprietaire (ses utilisateurs internes) joint toujours ComfyUI directement, sur le reseau interne : rien ne change pour lui.
"""
import asyncio
import hashlib
import json
import os
import re
import time

import aiohttp
from aiohttp import web

COMFY = os.environ.get("COMFYUI_URL", "http://comfyui:8188").rstrip("/")
CLES = os.environ.get("PORTE_CLES", "/data/cles.json")
REGISTRE = os.environ.get("PORTE_REGISTRE", "/registre/registre.jsonl")
MAX_ATTENTE = int(os.environ.get("PORTE_MAX_ATTENTE", "4"))      # travaux en cours + en file, par client
MAX_UPLOAD = int(os.environ.get("PORTE_MAX_UPLOAD_MO", "40")) * 1024 * 1024
MAX_PROMPT = 4 * 1024 * 1024
PREFIXE = re.compile(r"(?:^|/)c-([0-9a-f]{8})_")

_cles = {"mtime": 0.0, "map": {}}
pids = {}        # prompt_id -> client
fichiers = {}    # nom de fichier (sortie ou televerse) -> client
resolus = set()  # prompt_id dont les fichiers de sortie sont connus


def charger_registre():
    try:
        with open(REGISTRE, encoding="utf-8") as f:
            for l in f:
                try:
                    e = json.loads(l)
                except ValueError:
                    continue
                (pids if e["t"] == "p" else fichiers)[e["id"]] = e["c"]
                if e["t"] == "r":
                    resolus.add(e["id"])
    except OSError:
        pass


def noter(t, id_, client):
    d = pids if t == "p" else fichiers
    if d.get(id_) == client:
        return
    d[id_] = client
    try:
        os.makedirs(os.path.dirname(REGISTRE), exist_ok=True)
        with open(REGISTRE, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": t, "id": id_, "c": client}) + "\n")
    except OSError:
        pass


def identifiant(client):
    return hashlib.sha256(client.encode()).hexdigest()[:8]


def client_de(request):
    """Nom du client d'apres la cle, ou None."""
    jeton = request.headers.get("Authorization", "")
    if not jeton.startswith("Bearer ") or len(jeton) < 20:
        return None
    try:
        m = os.stat(CLES).st_mtime
        if m != _cles["mtime"]:
            with open(CLES, encoding="utf-8") as f:
                _cles.update(mtime=m, map=json.load(f))
    except (OSError, ValueError):
        return None
    return _cles["map"].get(hashlib.sha256(jeton[7:].encode()).hexdigest())


@web.middleware
async def garde(request, handler):
    if request.path == "/porte/sante":
        return await handler(request)
    client = client_de(request)
    if not client:
        return web.json_response({"error": "cle absente ou invalide"}, status=401)
    request["client"] = client
    return await handler(request)


async def comfy_json(session, chemin, **kw):
    async with session.get(COMFY + chemin, **kw) as r:
        return r.status, (await r.json(content_type=None) if r.status == 200 else None)


def enregistrer_sorties(client, pid, histo):
    entree = (histo or {}).get(pid) or {}
    for sortie in (entree.get("outputs") or {}).values():
        for cle in ("images", "gifs", "audio", "video", "videos"):
            for f in sortie.get(cle) or []:
                if isinstance(f, dict) and f.get("filename"):
                    noter("f", f["filename"], client)
    if (entree.get("status") or {}).get("completed") or (entree.get("status") or {}).get("status_str") in ("success", "error"):
        resolus.add(pid)


async def sorties_du_client(session, client):
    """Fichiers de sortie des travaux termines du client (resolus a la demande)."""
    for pid in [p for p, c in pids.items() if c == client and p not in resolus][-100:]:
        try:
            s, h = await comfy_json(session, "/history/" + pid, timeout=aiohttp.ClientTimeout(total=10))
            if s == 200:
                enregistrer_sorties(client, pid, h)
        except aiohttp.ClientError:
            pass


def chaines(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from chaines(v)
    elif isinstance(o, list):
        for v in o:
            yield from chaines(v)


async def prompt(request):
    client = request["client"]
    corps = await request.read()
    if len(corps) > MAX_PROMPT:
        return web.json_response({"error": "trop gros"}, status=413)
    try:
        data = json.loads(corps)
    except ValueError:
        return web.json_response({"error": "json invalide"}, status=400)
    moi = identifiant(client)
    for s in chaines(data.get("prompt")):
        m = PREFIXE.search(s)
        if m and m.group(1) != moi:
            return web.json_response({"error": "fichier d'un autre client"}, status=403)
    session = request.app["session"]
    try:
        s, q = await comfy_json(session, "/queue", timeout=aiohttp.ClientTimeout(total=10))
        if s == 200:
            actifs = [e[1] for e in (q.get("queue_running") or []) + (q.get("queue_pending") or []) if len(e) > 1]
            if sum(1 for p in actifs if pids.get(p) == client) >= MAX_ATTENTE:
                return web.json_response({"error": "trop de travaux en attente pour ce client (%d)" % MAX_ATTENTE}, status=429)
    except aiohttp.ClientError:
        pass
    async with session.post(COMFY + "/prompt", data=corps, headers={"Content-Type": "application/json"}) as r:
        texte = await r.read()
        if r.status == 200:
            try:
                noter("p", json.loads(texte)["prompt_id"], client)
            except (ValueError, KeyError):
                pass
        return web.Response(body=texte, status=r.status, content_type="application/json")


async def historique(request):
    client = request["client"]
    pid = request.match_info.get("pid")
    session = request.app["session"]
    if pid:
        if pids.get(pid) != client:
            return web.json_response({})
        s, h = await comfy_json(session, "/history/" + pid)
        if s == 200:
            enregistrer_sorties(client, pid, h)
        return web.json_response(h or {}, status=s)
    s, h = await comfy_json(session, "/history", params={"max_items": "300"})
    h = {p: v for p, v in (h or {}).items() if pids.get(p) == client}
    for p in h:
        enregistrer_sorties(client, p, h)
    return web.json_response(h)


async def view(request):
    client = request["client"]
    nom = request.query.get("filename", "")
    sous = request.query.get("subfolder", "")
    type_ = request.query.get("type", "output")
    if not nom or ".." in nom or ".." in sous or nom.startswith("/") or sous.startswith("/"):
        return web.Response(status=400)
    session = request.app["session"]
    possede = fichiers.get(nom) == client
    if not possede and type_ in ("output", "temp"):
        await sorties_du_client(session, client)
        possede = fichiers.get(nom) == client
    if type_ == "input":
        possede = PREFIXE.match(nom) and PREFIXE.match(nom).group(1) == identifiant(client) or fichiers.get(nom) == client
    if not possede:
        return web.Response(status=404)
    async with session.get(COMFY + "/view", params=dict(request.query)) as r:
        reponse = web.StreamResponse(status=r.status, headers={"Content-Type": r.headers.get("Content-Type", "application/octet-stream")})
        await reponse.prepare(request)
        async for morceau in r.content.iter_chunked(65536):
            await reponse.write(morceau)
        return reponse


async def televerser(request):
    client = request["client"]
    lecteur = await request.multipart()
    form = aiohttp.FormData()
    taille = 0
    prefixe = "c-%s_" % identifiant(client)
    async for part in lecteur:
        if part.filename is not None:
            nom = os.path.basename(part.filename)
            nom = nom if nom.startswith(prefixe) else prefixe + nom
            contenu = bytearray()
            while True:
                bloc = await part.read_chunk(65536)
                if not bloc:
                    break
                taille += len(bloc)
                if taille > MAX_UPLOAD:
                    return web.json_response({"error": "fichier trop gros"}, status=413)
                contenu += bloc
            form.add_field(part.name, bytes(contenu), filename=nom, content_type=part.headers.get("Content-Type", "application/octet-stream"))
        else:
            valeur = (await part.read()).decode("utf-8", "replace")
            if part.name == "subfolder" and valeur:
                return web.json_response({"error": "sous-dossier interdit"}, status=400)
            form.add_field(part.name, valeur)
    async with request.app["session"].post(COMFY + "/upload/image", data=form) as r:
        texte = await r.read()
        if r.status == 200:
            try:
                noter("f", json.loads(texte)["name"], client)
            except (ValueError, KeyError):
                pass
        return web.Response(body=texte, status=r.status, content_type="application/json")


async def file_attente(request):
    """Compteurs seulement : jamais le contenu des travaux des autres."""
    s, q = await comfy_json(request.app["session"], "/queue")
    q = q or {}
    vide = lambda: [0, "-", {}, {}, []]
    return web.json_response({"queue_running": [vide() for _ in q.get("queue_running") or []],
                              "queue_pending": [vide() for _ in q.get("queue_pending") or []]})


async def stats(request):
    """Version et carte seulement (l'outil etat_comfyui les affiche) : ni RAM de la machine, ni chemins, ni arguments."""
    s, d = await comfy_json(request.app["session"], "/system_stats")
    d = d or {}
    gpu = [{k: x.get(k) for k in ("name", "vram_total", "vram_free")} for x in d.get("devices") or []]
    return web.json_response({"system": {"comfyui_version": (d.get("system") or {}).get("comfyui_version")}, "devices": gpu}, status=s)


async def transmettre_get(request):
    """Lecture seule de la description des noeuds (object_info) : sans donnees d'utilisateurs."""
    async with request.app["session"].get(COMFY + request.path_qs) as r:
        return web.Response(body=await r.read(), status=r.status, content_type="application/json")


async def ws(request):
    client_id = request.query.get("clientId", "")
    if not re.fullmatch(r"[0-9A-Za-z-]{8,64}", client_id):
        return web.Response(status=400)
    cote_client = web.WebSocketResponse(max_msg_size=0)
    await cote_client.prepare(request)
    try:
        async with request.app["session"].ws_connect(COMFY.replace("http", "ws", 1) + "/ws?clientId=" + client_id, max_msg_size=0) as amont:
            async def montant():
                async for m in cote_client:
                    if m.type == aiohttp.WSMsgType.TEXT:
                        await amont.send_str(m.data)
            async def descendant():
                async for m in amont:
                    if m.type == aiohttp.WSMsgType.TEXT:
                        await cote_client.send_str(m.data)
                    elif m.type == aiohttp.WSMsgType.BINARY:
                        await cote_client.send_bytes(m.data)
            await asyncio.wait([asyncio.ensure_future(montant()), asyncio.ensure_future(descendant())], return_when=asyncio.FIRST_COMPLETED)
    except aiohttp.ClientError:
        pass
    await cote_client.close()
    return cote_client


async def sante(request):
    return web.json_response({"ok": True})


async def refuser(request):
    return web.json_response({"error": "interdit"}, status=403)


async def demarrer(app):
    app["session"] = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600))


async def arreter(app):
    await app["session"].close()


def creer_app():
    app = web.Application(middlewares=[garde], client_max_size=MAX_UPLOAD + 1024 * 1024)
    app.router.add_get("/porte/sante", sante)
    app.router.add_post("/prompt", prompt)
    app.router.add_get("/history", historique)
    app.router.add_get("/history/{pid}", historique)
    app.router.add_get("/view", view)
    app.router.add_post("/upload/image", televerser)
    app.router.add_get("/queue", file_attente)
    app.router.add_get("/system_stats", stats)
    app.router.add_get("/api/system_stats", stats)
    app.router.add_get("/object_info", transmettre_get)
    app.router.add_get("/object_info/{noeud}", transmettre_get)
    app.router.add_get("/ws", ws)
    app.router.add_route("*", "/{tail:.*}", refuser)
    app.on_startup.append(demarrer)
    app.on_cleanup.append(arreter)
    return app


if __name__ == "__main__":
    charger_registre()
    web.run_app(creer_app(), port=8188, access_log=None)
