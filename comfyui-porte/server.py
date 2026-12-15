"""comfyui-porte — porte d'entree de ComfyUI pour les instances clientes (reseau partage_net).

ComfyUI n'a ni comptes ni cles : sur un reseau partage, n'importe quel client y lit l'historique et les images de tous les
autres (essai du 2026-12-09 : 61 travaux d'autres utilisateurs lisibles). Cette porte :
  - exige une cle par client (Authorization: Bearer ...), listee par empreinte SHA-256 dans cles.json ;
  - ne laisse un client lire que SES travaux (/history) et SES fichiers (/view) ;
  - prefixe les images televersees (/upload/image) du client : un client ne peut pas utiliser le fichier d'un autre ;
  - limite le nombre de travaux en attente par client (equite) ;
  - refuse /interrupt, /free et tout ce qui n'est pas dans la liste ci-dessous.
Le proprietaire (ses utilisateurs internes) joint toujours ComfyUI directement, sur le reseau interne : rien ne change pour lui.

Plusieurs instances ComfyUI (multi-GPU, une par carte) : COMFYUI_URLS liste leurs adresses. La porte envoie chaque travail a
l'instance la moins chargee, retient laquelle l'a pris (registre), et regroupe file d'attente, historique et websocket. Les
instances partagent les dossiers input/output : une sortie se lit sur n'importe laquelle. Pour que deux instances ne
numerotent pas le meme fichier en meme temps, chaque filename_prefix recoit le prefixe de son instance (i1_, i2_...). Dans
ce cas les utilisateurs internes passent aussi par la porte, avec leur propre cle (COMFYUI_BASE_URL / COMFYUI_PORTE_KEY).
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
# Instances ComfyUI, separees par des virgules ; absente ou vide : la seule instance COMFYUI_URL (installation a une carte).
INSTANCES = [u.strip().rstrip("/") for u in os.environ.get("COMFYUI_URLS", "").split(",") if u.strip()] or [COMFY]
CLES = os.environ.get("PORTE_CLES", "/data/cles.json")
REGISTRE = os.environ.get("PORTE_REGISTRE", "/registre/registre.jsonl")
MAX_ATTENTE = int(os.environ.get("PORTE_MAX_ATTENTE", "4"))      # travaux en cours + en file, par client
MAX_UPLOAD = int(os.environ.get("PORTE_MAX_UPLOAD_MO", "40")) * 1024 * 1024
MAX_PROMPT = 4 * 1024 * 1024
PREFIXE = re.compile(r"(?:^|/)c-([0-9a-f]{8})_")

_cles = {"mtime": 0.0, "map": {}}
pids = {}        # prompt_id -> client
ou = {}          # prompt_id -> instance qui l'execute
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
                if e["t"] == "i":
                    ou[e["id"]] = e["c"]
                    continue
                (pids if e["t"] == "p" else fichiers)[e["id"]] = e["c"]
                if e["t"] == "r":
                    resolus.add(e["id"])
    except OSError:
        pass


def noter(t, id_, client):
    d = pids if t == "p" else ou if t == "i" else fichiers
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


async def comfy_json(session, chemin, base=None, **kw):
    async with session.get((base or INSTANCES[0]) + chemin, **kw) as r:
        return r.status, (await r.json(content_type=None) if r.status == 200 else None)


async def toutes(session, chemin, **kw):
    """[(instance, reponse JSON)] des instances qui repondent (une instance arretee ne bloque pas les autres)."""
    kw.setdefault("timeout", aiohttp.ClientTimeout(total=10))

    async def une(base):
        try:
            s, d = await comfy_json(session, chemin, base, **kw)
            return (base, d) if s == 200 else None
        except (aiohttp.ClientError, asyncio.TimeoutError):
            return None
    return [r for r in await asyncio.gather(*(une(b) for b in INSTANCES)) if r]


def instance_de(pid):
    return ou.get(pid) if ou.get(pid) in INSTANCES else None


def prefixer_sorties(data, base):
    """filename_prefix de chaque noeud de sortie precede de l'instance (i1_, i2_...) : deux instances qui ecrivent dans le
    meme dossier ne prennent jamais le meme numero de fichier. Rien ne change avec une seule instance."""
    if len(INSTANCES) < 2:
        return data
    marque = "i%d_" % (INSTANCES.index(base) + 1)
    for noeud in (data.get("prompt") or {}).values():
        entrees = noeud.get("inputs") if isinstance(noeud, dict) else None
        if isinstance(entrees, dict) and isinstance(entrees.get("filename_prefix"), str):
            v = entrees["filename_prefix"]
            tete, _, nom = v.rpartition("/")
            entrees["filename_prefix"] = (tete + "/" if tete else "") + (nom if nom.startswith(marque) else marque + nom)
    return data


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
        for base, h in await historique_de(session, pid):
            enregistrer_sorties(client, pid, h)


async def historique_de(session, pid):
    """[(instance, historique)] du travail : sur son instance si elle est connue, sinon sur toutes."""
    base = instance_de(pid)
    if base:
        try:
            s, h = await comfy_json(session, "/history/" + pid, base, timeout=aiohttp.ClientTimeout(total=10))
            return [(base, h)] if s == 200 else []
        except (aiohttp.ClientError, asyncio.TimeoutError):
            return []
    return [(b, h) for b, h in await toutes(session, "/history/" + pid) if h]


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
    files = await toutes(session, "/queue")
    actifs = [e[1] for _, q in files for e in (q.get("queue_running") or []) + (q.get("queue_pending") or []) if len(e) > 1]
    if sum(1 for p in actifs if pids.get(p) == client) >= MAX_ATTENTE:
        return web.json_response({"error": "trop de travaux en attente pour ce client (%d)" % MAX_ATTENTE}, status=429)
    # L'instance la moins chargee parmi celles qui repondent (a egalite, la premiere) ; aucune ne repond : la premiere,
    # qui renverra elle-meme l'erreur.
    charge = {b: len(q.get("queue_running") or []) + len(q.get("queue_pending") or []) for b, q in files}
    base = min(charge, key=lambda b: (charge[b], INSTANCES.index(b))) if charge else INSTANCES[0]
    if len(INSTANCES) > 1:
        corps = json.dumps(prefixer_sorties(data, base)).encode()
    async with session.post(base + "/prompt", data=corps, headers={"Content-Type": "application/json"}) as r:
        texte = await r.read()
        if r.status == 200:
            try:
                pid = json.loads(texte)["prompt_id"]
                noter("p", pid, client)
                if len(INSTANCES) > 1:
                    noter("i", pid, base)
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
        trouve = await historique_de(session, pid)
        h = trouve[0][1] if trouve else {}
        enregistrer_sorties(client, pid, h)
        return web.json_response(h or {})
    h = {}
    for _, morceau in await toutes(session, "/history", params={"max_items": "300"}):
        h.update(morceau or {})
    h = {p: v for p, v in h.items() if pids.get(p) == client}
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
    # Dossiers partages : la premiere instance qui a le fichier le sert (une instance arretee est sautee).
    for base in INSTANCES:
        try:
            async with session.get(base + "/view", params=dict(request.query)) as r:
                if r.status == 404 and base != INSTANCES[-1]:
                    continue
                reponse = web.StreamResponse(status=r.status, headers={"Content-Type": r.headers.get("Content-Type", "application/octet-stream")})
                await reponse.prepare(request)
                async for morceau in r.content.iter_chunked(65536):
                    await reponse.write(morceau)
                return reponse
        except aiohttp.ClientConnectionError:
            if base == INSTANCES[-1]:
                raise
    return web.Response(status=404)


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
    # Dossier input partage : une instance suffit, toutes voient le fichier.
    async with request.app["session"].post(INSTANCES[0] + "/upload/image", data=form) as r:
        texte = await r.read()
        if r.status == 200:
            try:
                noter("f", json.loads(texte)["name"], client)
            except (ValueError, KeyError):
                pass
        return web.Response(body=texte, status=r.status, content_type="application/json")


async def file_attente(request):
    """Compteurs seulement : jamais le contenu des travaux des autres."""
    files = [q for _, q in await toutes(request.app["session"], "/queue")]
    vide = lambda: [0, "-", {}, {}, []]
    return web.json_response({"queue_running": [vide() for q in files for _ in q.get("queue_running") or []],
                              "queue_pending": [vide() for q in files for _ in q.get("queue_pending") or []]})


async def stats(request):
    """Version et carte seulement (l'outil etat_comfyui les affiche) : ni RAM de la machine, ni chemins, ni arguments."""
    reponses = [d or {} for _, d in await toutes(request.app["session"], "/system_stats")]
    if not reponses:
        return web.json_response({"error": "ComfyUI injoignable"}, status=502)
    gpu = [{k: x.get(k) for k in ("name", "vram_total", "vram_free")} for d in reponses for x in d.get("devices") or []]
    version = (reponses[0].get("system") or {}).get("comfyui_version")
    return web.json_response({"system": {"comfyui_version": version}, "devices": gpu})


async def transmettre_get(request):
    """Lecture seule de la description des noeuds (object_info) : sans donnees d'utilisateurs."""
    async with request.app["session"].get(INSTANCES[0] + request.path_qs) as r:
        return web.Response(body=await r.read(), status=r.status, content_type="application/json")


async def ws(request):
    client_id = request.query.get("clientId", "")
    if not re.fullmatch(r"[0-9A-Za-z-]{8,64}", client_id):
        return web.Response(status=400)
    cote_client = web.WebSocketResponse(max_msg_size=0)
    await cote_client.prepare(request)
    # Un websocket vers CHAQUE instance, meme clientId : la progression d'un travail vient de l'instance qui l'execute.
    session = request.app["session"]
    amonts = []
    for base in INSTANCES:
        try:
            amonts.append(await session.ws_connect(base.replace("http", "ws", 1) + "/ws?clientId=" + client_id, max_msg_size=0))
        except aiohttp.ClientError:
            pass
    try:
        if amonts:
            async def montant():
                async for m in cote_client:
                    if m.type == aiohttp.WSMsgType.TEXT:
                        for a in amonts:
                            await a.send_str(m.data)

            async def descendant(amont):
                async for m in amont:
                    if m.type == aiohttp.WSMsgType.TEXT:
                        await cote_client.send_str(m.data)
                    elif m.type == aiohttp.WSMsgType.BINARY:
                        await cote_client.send_bytes(m.data)
            taches = [asyncio.ensure_future(montant())] + [asyncio.ensure_future(descendant(a)) for a in amonts]
            # Fin quand le client part, ou quand TOUTES les instances ont coupe.
            en_cours = set(taches)
            while taches[0] in en_cours and len(en_cours) > 1:
                _, en_cours = await asyncio.wait(en_cours, return_when=asyncio.FIRST_COMPLETED)
            for x in en_cours:
                x.cancel()
    except aiohttp.ClientError:
        pass
    finally:
        for a in amonts:
            await a.close()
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
