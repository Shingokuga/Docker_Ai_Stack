"""
title: Voir une image (petites cartes)
author: Stack Universelle AI
version: 1.3.0
description: Pour les modeles sans vision (Spark-X2.6-4B sur petite carte) : regarde une image avec LFM3-VL-2B (jointe, generee, modifiee, capture d'ecran renvoyee par un outil comme le navigateur Obscura, ou image a une adresse web) et la decrit, ou repond a une question precise a son sujet.
requirements: httpx, pydantic
"""

# Complement du filtre vision_relais : le filtre ne decrit que les images que l'utilisateur joint a son message.
# Les images generees ou modifiees, et les captures renvoyees par un outil (navigateur Obscura...), n'arrivent
# pas au modele : pour un modele declare sans vision, Open WebUI 0.13.5 remplace les images des resultats
# d'outils par « [image] » (strip_tool_images). Ici, le modele les regarde a la demande, en posant sa question.
# Ou les trouver : les fichiers des messages (historique) et la table chat_file, ou Open WebUI rattache les
# images d'outils des leur creation (upload_image -> insert_chat_files) : visibles au milieu d'une tache.

import asyncio
import base64
import inspect
import re

from pydantic import BaseModel, Field

REGLES_VISION = (
    "Regles : decris uniquement ce qui est visible dans l'image. N'invente rien et n'interprete pas : pas de "
    "detail que tu supposes (matiere, texture, partie cachee, intention, marque) sans le voir clairement. Si un "
    "element est flou, petit, cache ou ambigu, ecris « incertain » a cote. Si tu ne peux pas repondre d'apres "
    "l'image, reponds « je ne vois pas ». Pour un nombre d'objets, compte-les un par un en indiquant leur position."
)
CONSIGNE = (
    "Decris cette image en francais, precisement : ce qu'elle montre (sujet, objets, personnes et leurs "
    "actions), le texte lisible recopie mot pour mot, les couleurs, la disposition, le style (photo, dessin, "
    "capture d'ecran, schema, document scanne). S'il s'agit d'un document ou d'un tableau, recopie son contenu. "
    "Pas de preambule.\n\n" + REGLES_VISION
)


def _id_fichier(f: dict):
    if f.get("id"):
        return f["id"]
    m = re.search(r"/api/v1/files/([^/]+)/content", str(f.get("url") or ""))
    return m.group(1) if m else None


async def _ids_images(chat_id) -> list:
    """Ids des images de la conversation (jointes, generees, renvoyees par un outil), de la plus ancienne a la
    plus recente."""
    from open_webui.models.chats import Chats
    from open_webui.models.files import Files

    ids = []
    chat = Chats.get_chat_by_id(chat_id)
    chat = await chat if inspect.isawaitable(chat) else chat
    if chat:
        messages = ((chat.chat or {}).get("history") or {}).get("messages") or {}
        for m in messages.values():
            for f in m.get("files") or []:
                if isinstance(f, dict):
                    fid = _id_fichier(f)
                    if fid and fid not in ids:
                        ids.append(fid)
    # Images rattachees a la conversation mais pas (encore) aux messages : captures d'outils en cours de tache.
    try:
        from sqlalchemy import select
        from open_webui.internal.db import get_async_db_context
        from open_webui.models.chats import ChatFile

        async with get_async_db_context() as session:
            r = await session.execute(select(ChatFile.file_id).filter_by(chat_id=chat_id))
            for fid in r.scalars().all():
                if fid and fid not in ids:
                    ids.append(fid)
    except Exception:
        pass
    if not ids:
        return []
    fichiers = Files.get_files_by_ids(ids)
    fichiers = await fichiers if inspect.isawaitable(fichiers) else fichiers
    images = [f for f in fichiers or []
              if str(((f.meta or {}).get("content_type")) or "").startswith("image/")
              or re.search(r"\.(png|jpe?g|webp|gif|bmp)$", f.filename or "", re.I)]
    images.sort(key=lambda f: f.created_at or 0)
    return [f.id for f in images]


async def _image_web(url: str):
    """Image a une adresse web publique, en data: URL. Refuse le reseau interne (services de la stack)."""
    import ipaddress
    import socket
    from urllib.parse import urlparse

    import httpx

    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return None, "adresse invalide (http ou https attendu)"
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, u.hostname, None)
    except Exception:
        return None, "nom de domaine introuvable"
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            return None, "adresse du reseau interne refusee"
    async with httpx.AsyncClient(timeout=30, follow_redirects=False) as c:
        r = await c.get(url, headers={"User-Agent": "Mozilla/5.0"})
    if r.status_code != 200:
        return None, "la page a repondu " + str(r.status_code)
    ct = (r.headers.get("content-type") or "").split(";")[0].strip()
    if not ct.startswith("image/"):
        return None, "ce n'est pas une image (" + (ct or "type inconnu") + ")"
    if len(r.content) > 15_000_000:
        return None, "image trop lourde"
    return "data:" + ct + ";base64," + base64.b64encode(r.content).decode(), None


async def _data_url(fid: str):
    from open_webui.models.files import Files
    from open_webui.storage.provider import Storage

    f = Files.get_file_by_id(fid)
    f = await f if inspect.isawaitable(f) else f
    if not f or not getattr(f, "path", None):
        return None
    chemin = await asyncio.to_thread(Storage.get_file, f.path)

    def lire():
        with open(chemin, "rb") as h:
            return h.read()

    octets = await asyncio.to_thread(lire)
    ct = ((getattr(f, "meta", None) or {}).get("content_type")) or "image/png"
    return "data:" + ct + ";base64," + base64.b64encode(octets).decode()


def _reponse(donnees: dict) -> str:
    """Reponse de LFM3-VL. Modele qui raisonne (<think>) : si la reponse finale est vide (raisonnement coupe),
    on rend la fin du raisonnement plutot que rien."""
    message = ((donnees.get("choices") or [{}])[0].get("message") or {})
    texte = (message.get("content") or "").strip()
    if texte:
        return texte
    raisonnement = (message.get("reasoning_content") or "").strip()
    if raisonnement:
        return "(reponse incomplete, fin du raisonnement du modele de vision) ..." + raisonnement[-1500:]
    return ""


class Tools:
    class Valves(BaseModel):
        VISION_URL: str = Field(default="http://litellm:4000/v1", description="API compatible OpenAI (LiteLLM)")
        VISION_CLE: str = Field(default="", description="Cle de l'API (LITELLM_MASTER_KEY)")
        VISION_MODELE: str = Field(default="vision", description="Modele de vision (LFM3-VL-2B, service llama-vision)")
        TIMEOUT: float = Field(default=180.0, description="Delai maximal d'une lecture (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    async def voir_image(
        self,
        question: str = "",
        image: int = -1,
        url: str = "",
        __chat_id__: str = None,
        __metadata__: dict = None,
        __event_emitter__=None,
    ) -> str:
        """
        Regarde une image et la decrit, ou repond a une question precise a son sujet. Tu n'as pas de vision :
        appelle cet outil de toi-meme des que tu dois voir quelque chose, pas seulement quand l'utilisateur le
        demande. Images de la conversation : jointes, generees, modifiees, et captures d'ecran ou images
        renvoyees par un outil (navigateur Obscura...), qui t'apparaissent comme « [image] ». Ou image a une
        adresse web (parametre url).

        :param question: Ce que tu cherches a savoir, en francais (ex. "La page affiche-t-elle une erreur ou un formulaire de connexion ?") ; vide = description complete.
        :param image: Le numero de l'image dans la conversation : -1 = la plus recente (defaut, ex. la capture qu'un outil vient de renvoyer), -2 = l'avant-derniere, 1 = la premiere.
        :param url: L'adresse web (http/https) d'une image a regarder, a la place d'une image de la conversation.
        :return: Ce que montre l'image, lu par le modele de vision.
        """

        async def statut(t, fini=False):
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": t, "done": fini}})

        if url.strip():
            try:
                data_url, erreur = await _image_web(url.strip())
            except Exception as e:
                data_url, erreur = None, type(e).__name__
            if not data_url:
                return "Image a l'adresse " + url.strip() + " illisible : " + str(erreur) + "."
            origine = "l'image " + url.strip()
        else:
            ids = await _ids_images(__chat_id__ or (__metadata__ or {}).get("chat_id"))
            if not ids:
                return "Aucune image dans cette conversation."
            i = image - 1 if image > 0 else len(ids) + image
            if not 0 <= i < len(ids):
                return "Il n'y a que " + str(len(ids)) + " image(s) dans la conversation."
            data_url = await _data_url(ids[i])
            if not data_url:
                return "Image illisible (fichier introuvable dans le stockage d'Open WebUI)."
            origine = "l'image " + str(i + 1) + " sur " + str(len(ids))
        await statut("Je regarde l'image...")
        q = question.strip()
        consigne = (q + "\n\nReponds en francais, d'apres l'image seule.\n\n" + REGLES_VISION) if q else CONSIGNE
        # Si la reponse revient vide (raisonnement trop long), une seule relance, plus courte.
        relance = ((q + "\n\nReponds en une ou deux phrases, d'apres l'image seule. Si tu ne sais pas, "
                    "reponds « je ne vois pas ».") if q else
                   "Decris cette image en francais en trois phrases : sujet, elements principaux, texte lisible. "
                   "N'invente rien.")
        entetes = {"Authorization": "Bearer " + self.valves.VISION_CLE} if self.valves.VISION_CLE else {}
        try:
            import httpx

            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
                for tentative, texte_consigne in enumerate((consigne, relance)):
                    # Image avant la consigne (ordre de la fiche LFM3-VL). 4096 jetons : raisonnement (plafonne a
                    # 2048 par le serveur, --reasoning-budget) + reponse. Echantillonnage : celui du serveur.
                    corps = {"model": self.valves.VISION_MODELE, "max_tokens": 4096,
                             "messages": [{"role": "user", "content": [
                                 {"type": "image_url", "image_url": {"url": data_url}},
                                 {"type": "text", "text": texte_consigne}]}]}
                    r = await c.post(self.valves.VISION_URL.rstrip("/") + "/chat/completions", json=corps, headers=entetes)
                    r.raise_for_status()
                    texte = _reponse(r.json())
                    if texte and not texte.startswith("(reponse incomplete"):
                        break
                    if tentative == 0:
                        await statut("Réponse vide, je reformule...")
        except Exception as e:
            await statut("Lecture impossible", True)
            return ("Lecture de l'image impossible (" + type(e).__name__ + ") : le service de vision "
                    "(llama-vision) est-il demarre ? ./stack petite-carte demarrer")
        await statut("Image lue", True)
        return ("Ce que montre " + origine + " (lu par le modele de vision) :\n" + (texte or "(aucune description)"))
