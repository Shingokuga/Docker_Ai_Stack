"""Extracteur de documents pour Open WebUI (moteur « externe », PUT /process).

- Image (png, jpeg, webp, tiff, bmp) : le modele de chat (LiteLLM) la decrit avec exactitude (zones, textes, liens),
  seule (l'OCR Docling n'est ajoute que si EXTRACTEUR_IMAGES_OCR=1).
- PDF : par defaut transmis a Docling. Avec EXTRACTEUR_PDF=vlm, chaque page est rendue en image et le modele de chat
  (vision) en transcrit exactement le texte en Markdown, en decrivant les images ; Docling ne sert plus que de secours
  (document illisible, trop de pages, modele indisponible). Utile quand Docling perd des tableaux mele de captures.
- Tout le reste (Word, tableur...) : transmis a Docling comme avant.
Si le modele vision est indisponible ou ne repond rien, l'image retombe sur l'OCR (Docling) : le televersement n'echoue pas pour autant.
"""
import asyncio, base64, io, json, logging, os, threading, time, urllib.parse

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


def _entier(nom, defaut, mini, maxi):
    try:
        return max(mini, min(maxi, int(os.environ.get(nom) or defaut)))
    except ValueError:
        return defaut


# PDF : « docling » (defaut, sans GPU ni modele de vision) ou « vlm » (le modele de chat lit chaque page)
PDF_MODE = (os.environ.get("EXTRACTEUR_PDF") or "docling").strip().lower()
# pages lues en meme temps par le modele : un nombre (« 5 ») ou une part des places du moteur (« 50% » : la moitie des
# requetes simultanees de Basalt/llama.cpp, lue sur /props), pour laisser le reste aux utilisateurs
PDF_PARALLELE = (os.environ.get("EXTRACTEUR_PDF_PARALLELE") or "50%").strip()
PDF_PARALLELE_REPLI = 3                                              # si le nombre de places du moteur est inconnu
LLM_API_BASE = (os.environ.get("LLM_API_BASE") or "").strip()      # moteur de chat (hors LiteLLM) : lecture de /props
PDF_COTE_MAX = _entier("EXTRACTEUR_PDF_COTE_MAX", 1800, 800, 4000)   # taille d'une page rendue (px, grand cote)
PDF_MAX_TOKENS = _entier("EXTRACTEUR_PDF_MAX_TOKENS", 4000, 500, 16000)
PDF_PAGES_MAX = _entier("EXTRACTEUR_PDF_PAGES_MAX", 400, 1, 5000)    # au-dela : Docling (borne le temps de lecture)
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


PROMPT_PAGE = (
    "Transcris exactement le texte de cette page en Markdown, tel qu'il est ecrit (titres, listes, tableaux, numeros "
    "d'etapes, valeurs et unites). Pour chaque image, schema ou capture d'ecran, ajoute a sa place UNE description tres "
    "courte (15 mots maximum), juste pour situer le texte. Si la page est presque uniquement composee d'images, decris-les "
    "plus en detail (ce qu'elles montrent, textes et legendes visibles). "
    "N'ajoute aucun commentaire ; ignore les filigranes et les en-tetes de page repetes."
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


async def _vlm(session, url_image: str, prompt: str, max_tokens: int, temperature: float = 0.2) -> str:
    corps = {"model": MODELE, "max_tokens": max_tokens, "temperature": temperature,
             "messages": [{"role": "user", "content": [{"type": "text", "text": prompt},
                                                       {"type": "image_url", "image_url": {"url": url_image}}]}]}
    async with session.post(LITELLM + "/chat/completions", json=corps, headers={"Authorization": "Bearer " + CLE},
                            timeout=aiohttp.ClientTimeout(total=300)) as r:
        texte = await r.text()
        if r.status >= 300:
            raise RuntimeError("LiteLLM %s : %s" % (r.status, texte[:300]))
    return (json.loads(texte)["choices"][0]["message"].get("content") or "").strip()


async def _decrire(session, data: bytes) -> str:
    url_image = await asyncio.to_thread(_preparer_image, data)
    return await _vlm(session, url_image, PROMPT, MAX_TOKENS)


async def _parallelisme(session) -> int:
    """Nombre de pages lues en meme temps : fixe, ou en % des places (total_slots) du moteur de chat."""
    brut = PDF_PARALLELE
    try:
        if not brut.endswith("%"):
            return max(1, min(16, int(brut)))
        part = float(brut[:-1])
    except ValueError:
        log.warning("EXTRACTEUR_PDF_PARALLELE=%r invalide : %d", brut, PDF_PARALLELE_REPLI)
        return PDF_PARALLELE_REPLI
    racine = LLM_API_BASE.rstrip("/")
    racine = racine[:-3] if racine.endswith("/v1") else racine
    places = 0
    if racine:
        try:
            async with session.get(racine + "/props", timeout=aiohttp.ClientTimeout(total=3)) as r:
                places = int((await r.json(content_type=None)).get("total_slots") or 0)
        except Exception:
            places = 0
    return max(1, min(16, int(places * part / 100))) if places > 0 else PDF_PARALLELE_REPLI


def _sans_balises(texte: str) -> str:
    """Le modele entoure parfois sa reponse de ```markdown ... ``` : on retire l'enveloppe."""
    t = texte.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        if t.rstrip().endswith("```"):
            t = t.rstrip()[:-3]
    return t.strip()


def _rendre_page(doc, verrou, i: int):
    """(image PNG en data-URL, texte natif de la page) ; pdfium n'est pas thread-safe : un seul rendu a la fois."""
    with verrou:
        page = doc[i]
        try:
            largeur, hauteur = page.get_size()
            echelle = min(PDF_COTE_MAX / max(largeur, hauteur, 1.0), 4.0)
            im = page.render(scale=echelle).to_pil().convert("RGB")
            tp = page.get_textpage()
            try:
                natif = (tp.get_text_range() or "").strip()
            finally:
                tp.close()
        finally:
            page.close()
    tampon = io.BytesIO()
    im.save(tampon, "PNG")
    return "data:image/png;base64," + base64.b64encode(tampon.getvalue()).decode(), natif


async def _pdf_par_pages(session, data: bytes, nom: str):
    """Markdown du PDF lu page par page par le modele de vision, ou None si on doit se rabattre sur Docling."""
    import pypdfium2 as pdfium
    try:
        doc = pdfium.PdfDocument(data)
    except Exception as e:
        log.warning("PDF illisible par pdfium (%s) : %s -> Docling", nom, e)
        return None
    try:
        n = len(doc)
        if n == 0 or n > PDF_PAGES_MAX:
            log.info("PDF %s : %d pages (limite %d) -> Docling", nom, n, PDF_PAGES_MAX)
            return None
        parallele = await _parallelisme(session)
        verrou, sem = threading.Lock(), asyncio.Semaphore(parallele)
        debut = time.time()

        async def page(i):
            async with sem:
                url, natif = await asyncio.to_thread(_rendre_page, doc, verrou, i)
                texte = ""
                for essai, attente in enumerate((0, 3, 8)):
                    if attente:
                        await asyncio.sleep(attente)
                    try:
                        texte = _sans_balises(await _vlm(session, url, PROMPT_PAGE, PDF_MAX_TOKENS, 0.1))
                        if texte:
                            return i, texte, "vlm"
                    except Exception as e:
                        log.warning("page %d de %s, essai %d : %s", i + 1, nom, essai + 1, e)
                return i, natif, "texte"      # secours : texte natif du PDF (sans la mise en forme)

        resultats = sorted(await asyncio.gather(*(page(i) for i in range(n))))
        lues = sum(1 for _, _, src in resultats if src == "vlm")
        log.info("PDF %s : %d pages, %d lues par le modele (%d a la fois), %d en texte natif, %.0f s", nom, n, lues, parallele, n - lues, time.time() - debut)
        if lues == 0:
            return None
        return "\n\n".join("## Page %d\n\n%s" % (i + 1, texte) for i, texte, _ in resultats if texte), n, lues
    finally:
        doc.close()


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

    if PDF_MODE == "vlm" and (mime == "application/pdf" or nom.lower().endswith(".pdf")):
        try:
            lu = await _pdf_par_pages(session, data, nom)
        except Exception as e:
            log.warning("lecture page par page impossible pour %s : %s -> Docling", nom, e)
            lu = None
        if lu:
            meta.update({"extracteur": "vlm-pdf:%s" % MODELE, "pages": lu[1], "pages_lues_par_le_modele": lu[2]})
            return web.json_response({"page_content": lu[0], "metadata": meta})

    try:
        texte = await _docling(session, data, nom, mime)
    except Exception as e:
        log.error("Docling : %s", e)
        return web.json_response({"detail": str(e)}, status=502)
    return web.json_response({"page_content": texte or "<No text content found>", "metadata": meta})


async def sante(request: web.Request) -> web.Response:
    return web.json_response({"ok": True, "modele": MODELE, "images_vlm": VLM_ACTIF, "pdf": PDF_MODE})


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
