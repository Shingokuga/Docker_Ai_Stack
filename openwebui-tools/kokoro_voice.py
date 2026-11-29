"""
title: Synthese vocale (Kokoro)
author: Stack Universelle AI
version: 1.0.1
description: Transforme un texte en voix avec Kokoro (local, GPU) et affiche un lecteur audio dans le chat.
requirements: httpx, pydantic
"""

import base64

import httpx
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://kokoro:8880", description="URL interne de Kokoro")
        VOIX_PAR_DEFAUT: str = Field(default="ff_siwis", description="Voix utilisee si aucune n'est precisee")
        MAX_CARACTERES: int = Field(default=2000, description="Longueur maximale du texte a lire")
        TIMEOUT: float = Field(default=120.0, description="Delai maximal de synthese (secondes)")

    def __init__(self):
        self.valves = self.Valves()

    async def lister_voix(self, __event_emitter__=None) -> str:
        """
        Liste les voix disponibles pour la synthese vocale (francais, anglais, etc.).

        :return: Les noms de voix, ou un message d'erreur.
        """
        try:
            async with httpx.AsyncClient(timeout=20.0) as c:
                r = await c.get(self.valves.BASE_URL.rstrip("/") + "/v1/audio/voices")
                r.raise_for_status()
                voix = r.json().get("voices", [])
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur Kokoro : " + str(e)
        # Kokoro renvoie des dictionnaires ({"id": "af_alloy", ...}) ; d'anciennes versions, des chaines.
        noms = [v.get("id") or v.get("name") or "" if isinstance(v, dict) else str(v) for v in voix]
        return ", ".join(n for n in noms if n) or "Aucune voix."

    async def lire_a_voix_haute(self, texte: str, voix: str = "", __event_emitter__=None):
        """
        Lit un texte a voix haute et affiche un lecteur audio. A utiliser quand l'utilisateur demande
        d'entendre un texte, de le lire ou d'en faire un audio.

        :param texte: Le texte a prononcer.
        :param voix: Le nom de la voix (voir lister_voix), ou vide pour la voix par defaut.
        :return: Un lecteur audio integre, ou un message d'erreur.
        """
        texte = texte.strip()
        if not texte:
            return "Aucun texte a lire."
        if len(texte) > self.valves.MAX_CARACTERES:
            return "Texte trop long (" + str(len(texte)) + " caracteres, maximum " + str(self.valves.MAX_CARACTERES) + ")."
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Synthese vocale...", "done": False}})
        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
                r = await c.post(
                    self.valves.BASE_URL.rstrip("/") + "/v1/audio/speech",
                    json={"model": "kokoro", "input": texte, "voice": voix or self.valves.VOIX_PAR_DEFAUT, "response_format": "mp3"},
                )
                r.raise_for_status()
                audio = r.content
        except httpx.HTTPError as e:
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Echec", "done": True}})
            return "Erreur Kokoro : " + str(e) + ". Verifie le nom de la voix et que le service kokoro est demarre."
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Audio pret", "done": True}})
        b64 = base64.b64encode(audio).decode()
        html = '<audio controls autoplay style="width:100%" src="data:audio/mpeg;base64,' + b64 + '"></audio>'
        return HTMLResponse(content=html, headers={"Content-Disposition": "inline"})
