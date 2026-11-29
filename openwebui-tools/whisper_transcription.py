"""
title: Transcription audio + diarisation (Whisper)
author: Stack Universelle AI
version: 1.0.0
description: Transcrit en texte un fichier audio ou video accessible par adresse, via Whisper (speaches, local). Produit des segments horodates + identification des locuteurs quand la diarisation est active (token HF requis pour pyannote/speaker-diarization-3.1).
requirements: httpx, pydantic
"""

import httpx
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://whisper:8000", description="URL interne de speaches (Whisper)")
        MODELE: str = Field(default="Systran/faster-whisper-large-v3", description="Modele Whisper (WHISPER_MODEL)")
        MAX_MO: int = Field(default=50, description="Taille maximale du fichier telecharge (Mo)")
        TIMEOUT: float = Field(default=600.0, description="Delai maximal d'une transcription (secondes)")
        SEGMENTS: bool = Field(default=True, description="Retourner les segments horodates (et les locuteurs si le service les fournit)")

    class UserValves(BaseModel):
        LANGUE: str = Field(default="fr", description="Langue parlee (fr, en...), vide pour detection automatique")

    def __init__(self):
        self.valves = self.Valves()

    def _horodatage(self, secondes) -> str:
        secondes = int(max(0, float(secondes or 0)))
        return "%02d:%02d:%02d" % (secondes // 3600, (secondes % 3600) // 60, secondes % 60)

    def _formater(self, rep) -> str:
        """Segments horodates, avec le locuteur quand le service en fournit un (diarisation)."""
        segments = rep.get("segments") or []
        if not segments:
            return rep.get("text", "")
        lignes = []
        for seg in segments:
            debut = self._horodatage(seg.get("start"))
            fin = self._horodatage(seg.get("end"))
            qui = seg.get("speaker") or seg.get("speaker_label") or ""
            contenu = (seg.get("text") or "").strip()
            if not contenu:
                continue
            lignes.append("[" + debut + " -> " + fin + "] " + (qui + " : " if qui else "") + contenu)
        return "\n".join(lignes) if lignes else rep.get("text", "")

    async def transcrire_audio(self, url: str, langue: str = "", __user__: dict = None, __event_emitter__=None) -> str:
        """
        Transcrit en texte la parole d'un fichier audio ou video (mp3, wav, m4a, mp4...) accessible par adresse.
        A utiliser quand l'utilisateur fournit un lien vers un enregistrement a retranscrire.

        :param url: L'adresse complete (http ou https) du fichier audio ou video.
        :param langue: La langue parlee (fr, en...) ou vide pour utiliser la preference de l'utilisateur.
        :return: Le texte transcrit, un segment par ligne avec ses horodatages (et le locuteur si la
                 diarisation est active), ou un message d'erreur.
        """
        if not url.startswith(("http://", "https://")):
            return "Adresse invalide : elle doit commencer par http:// ou https://."
        if not langue and __user__ and hasattr(__user__.get("valves"), "LANGUE"):
            langue = __user__["valves"].LANGUE
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Telechargement du fichier...", "done": False}})
        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT, follow_redirects=True) as c:
                dl = await c.get(url)
                dl.raise_for_status()
                if len(dl.content) > self.valves.MAX_MO * 1024 * 1024:
                    return "Fichier trop volumineux (maximum " + str(self.valves.MAX_MO) + " Mo)."
                if __event_emitter__:
                    await __event_emitter__({"type": "status", "data": {"description": "Transcription en cours...", "done": False}})
                donnees = {"model": self.valves.MODELE, "response_format": "json"}
                if langue:
                    donnees["language"] = langue
                if self.valves.SEGMENTS:
                    # segments horodates : indispensable pour un compte rendu de reunion verifiable.
                    # Le service peut refuser ce format : on retombe alors sur le texte simple.
                    donnees["response_format"] = "verbose_json"
                r = await c.post(
                    self.valves.BASE_URL.rstrip("/") + "/v1/audio/transcriptions",
                    data=donnees,
                    files={"file": (url.rsplit("/", 1)[-1] or "audio", dl.content)},
                )
                if r.status_code == 400 and self.valves.SEGMENTS:
                    donnees["response_format"] = "json"
                    r = await c.post(
                        self.valves.BASE_URL.rstrip("/") + "/v1/audio/transcriptions",
                        data=donnees,
                        files={"file": (url.rsplit("/", 1)[-1] or "audio", dl.content)},
                    )
                r.raise_for_status()
                rep = r.json()
                texte = self._formater(rep) if self.valves.SEGMENTS else rep.get("text", "")
        except httpx.HTTPStatusError as e:
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Echec", "done": True}})
            return "Erreur de transcription (" + str(e.response.status_code) + ") : " + e.response.text[:300]
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur de transcription : " + str(e)
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Transcription terminee", "done": True}})
        return texte or "Aucune parole detectee dans ce fichier."
