"""
title: Vision relais (petites cartes)
author: Stack Universelle AI
version: 1.2.0
description: Pour les modeles sans vision (Spark-X2.6-4B sur petite carte) : chaque image jointe est decrite par un petit modele de vision (LFM3-VL-2B) et remplacee par sa description. Sans effet sur les autres modeles.
requirements: httpx, pydantic
"""

# Pipeline « petite carte » : le modele principal (Spark-X2.6-4B, texte seul) ne voit pas les images. Ce filtre
# les fait decrire par LFM3-VL-2B (service llama-vision, via LiteLLM « vision ») et remplace chaque image par
# « [Image jointe n — description automatique : ...] ». Il ne s'applique qu'aux modeles de la valve MODELES :
# sur une grosse carte, le modele principal voit les images lui-meme, LFM ne servirait a rien.
# Les descriptions sont mises en cache (empreinte de l'image) : une image n'est decrite qu'une fois par
# conversation, meme si l'historique est renvoye a chaque message.

import hashlib
import sys
import types
from typing import Optional

from pydantic import BaseModel, Field

_C = sys.modules.get("_vision_relais_cache")
if _C is None:
    _C = types.ModuleType("_vision_relais_cache")
    _C.CACHE = {}
    sys.modules["_vision_relais_cache"] = _C
CACHE = _C.CACHE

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


async def _image_en_data_url(url: str) -> Optional[str]:
    """data: URL telle quelle ; /api/v1/files/<id>/content lu dans le stockage d'Open WebUI."""
    if url.startswith("data:"):
        return url
    import re

    m = re.search(r"/api/v1/files/([^/]+)/content", url or "")
    if not m:
        return None
    import asyncio
    import base64
    import inspect
    from open_webui.models.files import Files
    from open_webui.storage.provider import Storage

    f = Files.get_file_by_id(m.group(1))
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


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=-5, description="Passe avant les autres filtres (apres la moderation)")
        MODELES: str = Field(default="spark,orchestrateur-spark",
                             description="Modeles SANS vision concernes, separes par des virgules (id Open WebUI)")
        VISION_URL: str = Field(default="http://litellm:4000/v1", description="API compatible OpenAI (LiteLLM)")
        VISION_CLE: str = Field(default="", description="Cle de l'API (LITELLM_MASTER_KEY)", json_schema_extra={"input": {"type": "password"}})
        VISION_MODELE: str = Field(default="vision", description="Modele de vision (LFM3-VL-2B, service llama-vision)")
        TIMEOUT: float = Field(default=180.0, description="Delai maximal d'une description (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    def _concerne(self, body: dict, model: Optional[dict]) -> bool:
        ids = {x.strip() for x in self.valves.MODELES.split(",") if x.strip()}
        candidats = {body.get("model") or "", (model or {}).get("id") or ""}
        info = (model or {}).get("info") or {}
        candidats.add(info.get("base_model_id") or "")
        return bool(ids & candidats)

    async def _decrire(self, data_url: str) -> str:
        cle = hashlib.sha256(data_url.encode()).hexdigest()
        if cle in CACHE:
            return CACHE[cle]
        import httpx

        # Image avant la consigne (ordre de la fiche LFM3-VL). 4096 jetons : raisonnement (plafonne a 2048 par le
        # serveur, --reasoning-budget) + reponse. Echantillonnage : celui du serveur (reglages de la fiche).
        corps = {"model": self.valves.VISION_MODELE, "max_tokens": 4096,
                 "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": data_url}},
                                                           {"type": "text", "text": CONSIGNE}]}]}
        entetes = {"Authorization": "Bearer " + self.valves.VISION_CLE} if self.valves.VISION_CLE else {}
        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
                r = await c.post(self.valves.VISION_URL.rstrip("/") + "/chat/completions", json=corps, headers=entetes)
                r.raise_for_status()
                texte = _reponse(r.json())
        except Exception as e:
            return "(description indisponible : " + type(e).__name__ + " ; le service de vision est-il demarre ?)"
        texte = texte.strip() or "(aucune description)"
        if len(CACHE) > 500:
            CACHE.clear()
        CACHE[cle] = texte
        return texte

    async def inlet(self, body: dict, __user__: Optional[dict] = None, __model__: Optional[dict] = None,
                    __event_emitter__=None) -> dict:
        if not self._concerne(body, __model__):
            return body
        n = 0
        for message in body.get("messages") or []:
            contenu = message.get("content") if isinstance(message, dict) else None
            if not isinstance(contenu, list):
                continue
            nouveau = []
            for part in contenu:
                if isinstance(part, dict) and part.get("type") == "image_url":
                    n += 1
                    url = (part.get("image_url") or {}).get("url") if isinstance(part.get("image_url"), dict) else part.get("image_url")
                    data_url = await _image_en_data_url(str(url or ""))
                    if __event_emitter__:
                        await __event_emitter__({"type": "status", "data": {"description": "Lecture de l'image " + str(n) + "...", "done": False}})
                    description = await self._decrire(data_url) if data_url else "(image illisible)"
                    nouveau.append({"type": "text", "text": "[Image jointe " + str(n) + " — description automatique : " + description + "]"})
                else:
                    nouveau.append(part)
            # tout en texte : un modele sans vision ne doit plus recevoir de partie image
            message["content"] = "\n\n".join(p.get("text", "") for p in nouveau if isinstance(p, dict) and p.get("type") == "text")
        if n and __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": str(n) + " image(s) decrite(s)", "done": True}})
        return body
