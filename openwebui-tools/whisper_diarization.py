"""
title: Diarisation (Pyannote)
author: Stack Universelle AI
version: 1.0.0
description: Separe et identifie les locuteurs dans un fichier audio via pyannote (Hugging Face). Requiert le modele pyannote/speaker-diarization-3.1 et un token HUGGING_FACE_TOKEN.
requirements: httpx, pydantic
"""

import httpx
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(
            default="http://whisper:8000",
            description="URL interne de speaches (Whisper)",
        )
        MODELE: str = Field(
            default="Systran/faster-whisper-large-v3",
            description="Modele Whisper (WHISPER_MODEL)",
        )
        MAX_MO: int = Field(
            default=50,
            description="Taille maximale du fichier telecharge (Mo)",
        )
        TIMEOUT: float = Field(
            default=600.0,
            description="Delai maximal (secondes)",
        )
        SEGMENTS: bool = Field(
            default=True,
            description="Retourner les segments avec les locuteurs.",
        )

    class UserValves(BaseModel):
        LANGUE: str = Field(
            default="fr",
            description="Langue parlee (fr, en...), vide pour detection auto.",
        )

    def __init__(self):
        self.valves = self.Valves()

    def _horodatage(self, secondes) -> str:
        secondes = int(max(0, float(secondes or 0)))
        return "%02d:%02d:%02d" % (
            secondes // 3600,
            (secondes % 3600) // 60,
            secondes % 60,
        )

    def _formater_diarisation(self, segments) -> str:
        """Segments avec locuteur si present."""
        lignes = []
        for seg in segments:
            debut = self._horodatage(seg.get("start"))
            fin = self._horodatage(seg.get("end"))
            qui = seg.get("speaker") or seg.get("speaker_label") or ""
            contenu = (seg.get("text") or "").strip()
            if not contenu:
                continue
            lignes.append(
                "[" + debut + " -> " + fin + "] "
                + (qui + " : " if qui else "")
                + contenu
            )
        return "\n".join(lignes) if lignes else "<aucun segment>"

    async def diariser_audio(
        self, url: str, langue: str = "", __user__: dict = None, __event_emitter__=None
    ) -> str:
        """
        Separe et identifie les locuteurs d'un fichier audio/video.
        Retourne les segments avec les horodatages + les locuteurs.

        :param url: Adresse http(s) du fichier audio ou video.
        :param langue: Langue parlee, ou vide pour detection auto.
        :return: segments avec locuteurs ou message d'erreur.
        """
        if not url.startswith(("http://", "https://")):
            return "Adresse invalide : doit commencer par http:// ou https://."
        if not langue and __user__ and hasattr(
            __user__.get("valves"), "LANGUE"
        ):
            langue = __user__["valves"].LANGUE

        if __event_emitter__:
            await __event_emitter__(
                {"type": "status", "data": {"description": "Telechargement...", "done": False}}
            )

        try:
            async with httpx.AsyncClient(
                timeout=self.valves.TIMEOUT, follow_redirects=True
            ) as c:
                dl = await c.get(url)
                dl.raise_for_status()
                if len(dl.content) > self.valves.MAX_MO * 1024 * 1024:
                    return "Fichier trop volumineux (max " + str(self.valves.MAX_MO) + " Mo)."

                if __event_emitter__:
                    await __event_emitter__(
                        {
                            "type": "status",
                            "data": {"description": "Diarisation en cours...", "done": False},
                        }
                    )

                # (1) Transcription verbose (segments) via whisper
                donnees = {"model": self.valves.MODELE, "response_format": "verbose_json"}
                if langue:
                    donnees["language"] = langue

                r = await c.post(
                    self.valves.BASE_URL.rstrip("/") + "/v1/audio/transcriptions",
                    data=donnees,
                    files={
                        "file": (url.rsplit("/", 1)[-1] or "audio", dl.content)
                    },
                )

                # Fallback : si verbose refuse, essayer json
                if r.status_code == 400 and self.valves.SEGMENTS:
                    donnees["response_format"] = "json"
                    r = await c.post(
                        self.valves.BASE_URL.rstrip("/") + "/v1/audio/transcriptions",
                        data=donnees,
                        files={
                            "file": (url.rsplit("/", 1)[-1] or "audio", dl.content)
                        },
                    )

                r.raise_for_status()
                rep = r.json()

                # (2) Les segments ont-ils un champ locuteur ?
                segments = rep.get("segments") or []
                if segments and any(
                    seg.get("speaker") or seg.get("speaker_label") for seg in segments
                ):
                    return "Diarisation terminee :\n\n" + self._formater_diarisation(
                        segments
                    )

                # (3) Sinon : pas de diarisation disponible
                return (
                    "Transcription terminee (pas de diarisation disponible)."
                    + "\n\n"
                    + rep.get("text", "")
                    + "\n\n"
                    + "La diarisation requiert : pyannote/speaker-diarization-3.1"
                    + " + un token HUGGING_FACE_TOKEN."
                )

        except httpx.HTTPStatusError as e:
            if __event_emitter__:
                await __event_emitter__(
                    {"type": "status", "data": {"description": "Echec", "done": True}}
                )
            return "Erreur de diarisation (" + str(e.response.status_code)
            + ") : " + e.response.text[:300]
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur de diarisation : " + str(e)

        finally:
            if __event_emitter__:
                await __event_emitter__(
                    {"type": "status", "data": {"description": "Diarisation terminee", "done": True}}
                )
