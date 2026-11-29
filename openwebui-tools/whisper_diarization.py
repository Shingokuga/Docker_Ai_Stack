"""
title: Transcription + diarisation des locuteurs
author: Stack Universelle AI
version: 2.1.0
description: Transcrit un fichier audio ou video et identifie les locuteurs (qui parle quand). Combine Whisper (texte) et la diarisation pyannote (tours de parole), en local ; le service de diarisation a besoin d'un token Hugging Face dans .env.
requirements: httpx, pydantic
"""

import subprocess

import httpx
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://whisper:8000", description="URL interne de speaches (Whisper)")
        MODELE: str = Field(default="Systran/faster-whisper-large-v3", description="Modele Whisper (WHISPER_MODEL)")
        DIAR_URL: str = Field(default="http://diarization:8010", description="URL interne du service de diarisation (pyannote)")
        DIAR_MODELE: str = Field(default="pyannote_3_1", description="Modele de diarisation (champ ignore par le service pyannote)")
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

    def _vers_16k(self, donnees: bytes) -> bytes:
        """Le modele de diarisation exige du 16 kHz mono. ffmpeg est present dans l image Open WebUI."""
        try:
            p = subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
                 "-ar", "16000", "-ac", "1", "-f", "wav", "pipe:1"],
                input=donnees, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return b""
        if p.returncode != 0 or not p.stdout:
            return b""
        return p.stdout

    def _tours_de_parole(self, c, donnees: bytes):
        """Tours de parole (qui parle quand) renvoyes par le service de diarisation."""
        wav = self._vers_16k(donnees)
        if not wav:
            return None
        try:
            r = c.post(
                self.valves.DIAR_URL.rstrip("/") + "/v1/audio/transcriptions/details",
                data={"model": self.valves.DIAR_MODELE},
                files={"file": ("audio.wav", wav, "audio/wav")},
            )
        except (httpx.HTTPError, OSError):
            return None
        if r.status_code != 200:
            return None
        try:
            rep = r.json()
        except ValueError:
            return None
        tours = rep.get("speaker_turns")
        if not tours:
            return None
        freq = float(rep.get("sample_rate") or 16000)
        return [
            {
                "debut": float(t.get("start_sample") or 0) / freq,
                "fin": float(t.get("end_sample") or 0) / freq,
                "locuteur": t.get("speaker_id") or "",
            }
            for t in tours
        ]

    def _formater(self, rep, tours) -> str:
        """Segments horodates, avec le locuteur quand la diarisation est disponible."""
        segments = rep.get("segments") or []
        if not segments:
            return rep.get("text", "")
        noms, lignes = {}, []
        for seg in segments:
            contenu = (seg.get("text") or "").strip()
            if not contenu:
                continue
            debut = float(seg.get("start") or 0)
            fin = float(seg.get("end") or 0)
            milieu = (debut + fin) / 2
            qui = seg.get("speaker") or seg.get("speaker_label") or ""
            if not qui and tours:
                # le locuteur du tour qui couvre le mieux ce segment
                for t in tours:
                    if t["debut"] <= milieu < t["fin"]:
                        qui = t["locuteur"]
                        break
            if qui and qui not in noms:
                noms[qui] = "Locuteur " + str(len(noms) + 1)
            etiquette = noms.get(qui, qui)
            lignes.append(
                "[" + self._horodatage(debut) + " -> " + self._horodatage(fin) + "] "
                + (etiquette + " : " if etiquette else "") + contenu
            )
        return "\n".join(lignes) if lignes else rep.get("text", "")

    async def transcrire_audio(self, url: str, langue: str = "", __user__: dict = None, __event_emitter__=None) -> str:
        """
        Transcrit en texte la parole d'un fichier audio ou video (mp3, wav, m4a, mp4...) accessible par adresse,
        en distinguant les locuteurs quand la diarisation est disponible.

        :param url: L'adresse complete (http ou https) du fichier audio ou video.
        :param langue: La langue parlee (fr, en...) ou vide pour utiliser la preference de l'utilisateur.
        :return: Le texte transcrit, un segment par ligne avec ses horodatages et le locuteur, ou un message d'erreur.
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
                    await __event_emitter__({"type": "status", "data": {"description": "Transcription et diarisation en cours...", "done": False}})
                donnees = {"model": self.valves.MODELE, "response_format": "verbose_json"}
                if langue:
                    donnees["language"] = langue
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
                tours = self._tours_de_parole(c, dl.content) if self.valves.SEGMENTS else None
                texte = self._formater(rep, tours) if self.valves.SEGMENTS else rep.get("text", "")
                if tours is None:
                    texte = texte + "\n\n(Diarisation indisponible : les locuteurs ne sont pas distingues.)"
        except httpx.HTTPStatusError as e:
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Echec", "done": True}})
            return "Erreur de transcription (" + str(e.response.status_code) + ") : " + e.response.text[:300]
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur de transcription : " + str(e)
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Transcription terminee", "done": True}})
        return texte or "Aucune parole detectee dans ce fichier."
