"""Extracteur de documents pour Open WebUI (moteur « externe », PUT /process).

- Image (png, jpeg, webp, tiff, bmp) : le modele de chat (LiteLLM) la decrit avec exactitude (zones, textes, liens),
  seule (l'OCR Docling n'est ajoute que si EXTRACTEUR_IMAGES_OCR=1).
- Tout le reste (PDF, Word, tableur...) : transmis a Docling comme avant.
Si le modele vision est indisponible ou ne repond rien, l'image retombe sur l'OCR (Docling) : le televersement n'echoue pas pour autant.
"""
import asyncio, base64, io, json, logging, os, urllib.parse

import aiohttp
from aiohttp import web
from PIL import Image

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("extracteur")

DOCLING = (os.environ.get("DOCLING_URL") or "http://docling-serve:5001").rstrip("/")
LITELLM = (os.environ.get("LITELLM_URL") or "http://litellm:4000/v1").rstrip("/")
CLE = os.environ.get("EXTRACTEUR_CLE") or ""            # cle LiteLLM de l'instance : sert aussi a authentifier Open WebUI
MODELE = os.environ.get("EXTRACTEUR_MODELE") or "chat"
VLM_ACTIF = (os.environ.get("EXTRACTEUR_IMAGES_VLM") or "1") != "0"
OCR_AVEC_VLM = (os.environ.get("EXTRACTEUR_IMAGES_OCR") or "0") == "1"   # 1 : ajoute aussi le texte lu par OCR (Docling)
try:
    MAX_TOKENS = int(os.environ.get("EXTRACTEUR_MAX_TOKENS") or 2500)   # reflexion comprise ; description visee : ~1000 jetons
except ValueError:
    MAX_TOKENS = 2500
try:
    COTE_MAX = int(os.environ.get("EXTRACTEUR_IMAGE_COTE_MAX") or 1568)  # borne le cout (jetons d'image)
except ValueError:
    COTE_MAX = 1568
IMAGES = ("image/png", "image/jpeg", "image/jpg", "image/webp", "image/tiff", "image/bmp", "image/gif")

PROMPT = (
    "Decris avec exactitude cette image, en francais, pour qu'elle soit retrouvee par une recherche de texte.\n"
    "1. Resume en une phrase ce que montre l'image et son but (miniature, capture d'ecran, schema, photo, document...).\n"
    "2. Liste les zones de l'image (haut, centre, bas, bulles, encadres, logos...) et ce que contient chacune.\n"
    "3. Recopie MOT POUR MOT tout le texte visible, y compris les petits textes, bulles, etiquettes, mentions en bas.\n"
    "4. Explique les liens entre les elements (fleches, legendes, ordre de lecture, ce qui repond a quoi).\n"
    "5. Note chiffres, noms, couleurs et visages ou objets utiles.\n"
    "N'invente rien. Reste sous 600 mots."
)


def _preparer_image(data: bytes) -> str:
    im = Image.open(io.BytesIO(data))
    im = im.convert("RGB")
    im.thumbnail((COTE_MAX, COTE_MAX))
    tampon = io.BytesIO()
    im.save(tampon, "PNG")
    return "data:image/png;base64," + base64.b64encode(tampon.getvalue()).decode()


async def _docling(session, data: bytes, nom: str, mime: str) -> str:
    form = aiohttp.FormData()
    form.add_field("files", data, filename=nom, content_type=mime or "application/octet-stream")
    async with session.post(DOCLING + "/v1/convert/file", data=form, timeout=aiohttp.ClientTimeout(total=900)) as r:
        corps = await r.text()
        if r.status >= 300:
            raise RuntimeError("Docling %s : %s" % (r.status, corps[:300]))
    doc = (json.loads(corps).get("document") or {})
    return (doc.get("md_content") or "").replace("\f", "\n\n")


async def _decrire(session, data: bytes) -> str:
    url_image = await asyncio.to_thread(_preparer_image, data)
    corps = {"model": MODELE, "max_tokens": MAX_TOKENS, "temperature": 0.2,
             "messages": [{"role": "user", "content": [{"type": "text", "text": PROMPT},
                                                       {"type": "image_url", "image_url": {"url": url_image}}]}]}
    async with session.post(LITELLM + "/chat/completions", json=corps, headers={"Authorization": "Bearer " + CLE},
                            timeout=aiohttp.ClientTimeout(total=300)) as r:
        texte = await r.text()
        if r.status >= 300:
            raise RuntimeError("LiteLLM %s : %s" % (r.status, texte[:300]))
    return (json.loads(texte)["choices"][0]["message"].get("content") or "").strip()


async def traiter(request: web.Request) -> web.Response:
    if CLE and request.headers.get("Authorization", "") != "Bearer " + CLE:
        return web.json_response({"detail": "non autorise"}, status=401)
    data = await request.read()
    if not data:
        return web.json_response({"detail": "fichier vide"}, status=400)
    mime = (request.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    nom = urllib.parse.unquote(request.headers.get("X-Filename") or "fichier")
    session = request.app["session"]
    meta = {"source": nom, "extracteur": "docling"}

    if mime in IMAGES and VLM_ACTIF:
        description, ocr = "", ""
        try:
            description = await _decrire(session, data)
        except Exception as e:
            log.warning("description impossible pour %s : %s", nom, e)
        # OCR : en plus de la description seulement si demande ; sinon en secours quand la description a echoue
        if OCR_AVEC_VLM or not description:
            try:
                ocr = (await _docling(session, data, nom, mime)).strip()
            except Exception as e:
                log.warning("OCR impossible pour %s : %s", nom, e)
        if ocr.startswith("<No text content found>"):
            ocr = ""
        morceaux = []
        if description:
            morceaux.append("## Description de l'image\n\n" + description)
            meta["extracteur"] = "vlm:%s" % MODELE
        if ocr:
            morceaux.append("## Texte lu par OCR\n\n" + ocr)
        if not morceaux:
            return web.json_response({"detail": "aucun contenu lisible dans l'image"}, status=422)
        return web.json_response({"page_content": "\n\n".join(morceaux), "metadata": meta})

    try:
        texte = await _docling(session, data, nom, mime)
    except Exception as e:
        log.error("Docling : %s", e)
        return web.json_response({"detail": str(e)}, status=502)
    return web.json_response({"page_content": texte or "<No text content found>", "metadata": meta})


async def sante(request: web.Request) -> web.Response:
    return web.json_response({"ok": True, "modele": MODELE, "images_vlm": VLM_ACTIF})


async def demarrer(app):
    app["session"] = aiohttp.ClientSession()


async def arreter(app):
    await app["session"].close()


def main():
    app = web.Application(client_max_size=600 * 1024 * 1024)
    app.router.add_put("/process", traiter)
    app.router.add_get("/sante", sante)
    app.on_startup.append(demarrer)
    app.on_cleanup.append(arreter)
    web.run_app(app, host="0.0.0.0", port=8090, print=None)


if __name__ == "__main__":
    main()
