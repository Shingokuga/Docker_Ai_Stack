"""
title: Voir une image (petites cartes)
author: Stack Universelle AI
version: 1.0.0
description: Pour les modeles sans vision (Spark-X2.6-4B sur petite carte) : regarde une image de la conversation (jointe, generee ou modifiee) avec LFM3-VL-2B et la decrit, ou repond a une question precise a son sujet.
requirements: httpx, pydantic
"""

# Complement du filtre vision_relais : le filtre ne decrit que les images que l'utilisateur joint a son message.
# Les images generees ou modifiees sont attachees a la reponse de l'assistant et n'arrivent jamais au modele :
# sans cet outil, Spark repond qu'il ne peut pas les voir. Ici, il les regarde a la demande, en posant sa question.

import asyncio
import base64
import inspect
import re

from pydantic import BaseModel, Field

CONSIGNE = (
    "Decris cette image en francais, precisement et sans interpretation : ce qu'elle montre (sujet, objets, "
    "personnes et leurs actions), le texte lisible recopie mot pour mot, les couleurs, la disposition, le "
    "style (photo, dessin, capture d'ecran, schema, document scanne). S'il s'agit d'un document ou d'un "
    "tableau, recopie son contenu. Pas de preambule."
)


def _id_fichier(f: dict):
    if f.get("id"):
        return f["id"]
    m = re.search(r"/api/v1/files/([^/]+)/content", str(f.get("url") or ""))
    return m.group(1) if m else None


async def _ids_images(chat_id) -> list:
    """Ids des images jointes ou generees dans la conversation, dans l'ordre chronologique."""
    from open_webui.models.chats import Chats

    chat = Chats.get_chat_by_id(chat_id)
    chat = await chat if inspect.isawaitable(chat) else chat
    if not chat:
        return []
    messages = ((chat.chat or {}).get("history") or {}).get("messages") or {}
    ids = []
    for m in sorted(messages.values(), key=lambda m: m.get("timestamp") or 0):
        for f in m.get("files") or []:
            if not isinstance(f, dict):
                continue
            ct = str(f.get("content_type") or ((f.get("file") or {}).get("meta") or {}).get("content_type") or "")
            fid = _id_fichier(f)
            if fid and fid not in ids and (f.get("type") == "image" or ct.startswith("image/")):
                ids.append(fid)
    return ids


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


class Tools:
    class Valves(BaseModel):
        VISION_URL: str = Field(default="http://litellm:4000/v1", description="API compatible OpenAI (LiteLLM)")
        VISION_CLE: str = Field(default="", description="Cle de l'API (LITELLM_MASTER_KEY)")
        VISION_MODELE: str = Field(default="vision", description="Modele de vision (LFM3-VL-2B, service llama-vision)")
        TIMEOUT: float = Field(default=120.0, description="Delai maximal d'une lecture (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    async def voir_image(
        self,
        question: str = "",
        image: int = -1,
        __chat_id__: str = None,
        __metadata__: dict = None,
        __event_emitter__=None,
    ) -> str:
        """
        Regarde une image de la conversation (jointe par l'utilisateur, generee ou modifiee) et la decrit, ou
        repond a une question precise a son sujet. A utiliser des que l'utilisateur demande ce que montre une
        image, ce qu'il y a dessus, de verifier un resultat, ou de lire un texte, un tableau ou un schema.

        :param question: La question sur l'image, en francais (vide = description complete).
        :param image: Le numero de l'image dans la conversation : -1 = la derniere (defaut), -2 = l'avant-derniere, 1 = la premiere.
        :return: Ce que montre l'image, lu par le modele de vision.
        """

        async def statut(t, fini=False):
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": t, "done": fini}})

        ids = await _ids_images(__chat_id__ or (__metadata__ or {}).get("chat_id"))
        if not ids:
            return "Aucune image dans cette conversation."
        i = image - 1 if image > 0 else len(ids) + image
        if not 0 <= i < len(ids):
            return "Il n'y a que " + str(len(ids)) + " image(s) dans la conversation."
        data_url = await _data_url(ids[i])
        if not data_url:
            return "Image illisible (fichier introuvable dans le stockage d'Open WebUI)."
        await statut("Je regarde l'image...")
        consigne = (question.strip() + "\n\nReponds en francais, precisement, d'apres l'image seule.") if question.strip() else CONSIGNE
        corps = {"model": self.valves.VISION_MODELE, "temperature": 0.1, "max_tokens": 700,
                 "messages": [{"role": "user", "content": [{"type": "text", "text": consigne},
                                                           {"type": "image_url", "image_url": {"url": data_url}}]}]}
        entetes = {"Authorization": "Bearer " + self.valves.VISION_CLE} if self.valves.VISION_CLE else {}
        try:
            import httpx

            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
                r = await c.post(self.valves.VISION_URL.rstrip("/") + "/chat/completions", json=corps, headers=entetes)
                r.raise_for_status()
                texte = (((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        except Exception as e:
            await statut("Lecture impossible", True)
            return ("Lecture de l'image impossible (" + type(e).__name__ + ") : le service de vision "
                    "(llama-vision) est-il demarre ? ./stack petite-carte demarrer")
        await statut("Image lue", True)
        return ("Ce que montre l'image " + str(i + 1) + " sur " + str(len(ids)) + " (lu par le modele de vision) :\n"
                + (texte or "(aucune description)"))
