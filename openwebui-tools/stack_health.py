"""
title: Supervision de la stack
author: Stack Universelle AI
version: 1.0.0
description: Verifie en un appel que tous les services actifs de la stack repondent (etat et temps de reponse).
requirements: httpx, pydantic
"""

import asyncio
import json
import time

import httpx
from pydantic import BaseModel, Field

SERVICES_PAR_DEFAUT = {
    "open-webui": "http://open-webui:8080/health",
    "litellm": "http://litellm:4000/health/liveliness",
    "llama-server": "http://llama-server:8080/health",
    "bge-embed": "http://bge-embed:8080/health",
    "bge-rerank": "http://bge-rerank:8080/health",
    "ollama": "http://ollama:11434/api/tags",
    "qdrant": "http://qdrant:6333/healthz",
    "n8n": "http://n8n:5678/healthz",
    "langfuse": "http://langfuse-web:3000/api/public/health",
    "searxng": "http://searxng:8080/healthz",
    "portainer": "http://portainer:9000/api/system/status",
    "s3": "http://s3:9000/health",
    "clickhouse": "http://clickhouse:8123/ping",
    "docling": "http://docling-serve:5001/health",
    "kokoro": "http://kokoro:8880/health",
    "whisper": "http://whisper:8000/health",
    "stt": "http://stt:8000/health",
    "tts": "http://tts:8000/health",
    "comfyui": "http://comfyui:8188/api/system_stats",
}


class Tools:
    class Valves(BaseModel):
        SERVICES: str = Field(
            default=json.dumps(SERVICES_PAR_DEFAUT),
            description="JSON {nom: url_de_sante}. Renseigne automatiquement avec les services actifs a l'installation.",
        )
        TIMEOUT: float = Field(default=6.0, description="Delai maximal par service (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    async def _sonder(self, client: httpx.AsyncClient, nom: str, url: str) -> str:
        debut = time.monotonic()
        try:
            r = await client.get(url)
            ms = int((time.monotonic() - debut) * 1000)
            return ("OK     " if r.status_code < 400 else "ERREUR ") + nom.ljust(14) + " " + str(r.status_code) + " en " + str(ms) + " ms"
        except httpx.HTTPError as e:
            return "HORS    " + nom.ljust(14) + " injoignable (" + type(e).__name__ + ")"

    async def etat_de_la_stack(self, __event_emitter__=None) -> str:
        """
        Verifie l'etat de tous les services de la stack (chat, passerelle, base vectorielle, automatisations, etc.).
        A utiliser quand l'utilisateur demande si tout fonctionne ou quand quelque chose ne repond pas.

        :return: Une ligne par service (OK, ERREUR ou HORS) avec son temps de reponse.
        """
        try:
            services = json.loads(self.valves.SERVICES)
        except ValueError:
            return "La Valve SERVICES n'est pas un JSON valide."
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Verification de " + str(len(services)) + " services...", "done": False}})
        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
            lignes = await asyncio.gather(*[self._sonder(c, n, u) for n, u in services.items()])
        pannes = [l for l in lignes if not l.startswith("OK")]
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Termine", "done": True}})
        return ("Tout fonctionne (" + str(len(lignes)) + " services)." if not pannes else str(len(pannes)) + " service(s) en difficulte sur " + str(len(lignes)) + ".") + "\n" + "\n".join(sorted(lignes))
