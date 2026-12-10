"""
title: Synthese vocale
author: Stack Universelle AI
version: 2.1.0
description: Transforme un texte en voix avec le service tts de la stack (Pocket TTS francais, local, CPU ; chiffres, dates et prix lus correctement) et affiche un lecteur audio dans le chat. Les textes longs sont decoupes aux fins de phrase et synthetises en parallele par les instances du service. Identifiant kokoro_voice garde pour les agents existants.
requirements: httpx, pydantic
"""

import asyncio
import base64
import re

import httpx
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://tts:8000", description="URL interne du service de voix (tts ; http://kokoro:8880 = Kokoro)")
        MODELE: str = Field(default="pocket-tts", description="Modele envoye au service (kokoro si BASE_URL pointe Kokoro)")
        VOIX_PAR_DEFAUT: str = Field(default="estelle", description="Voix utilisee si aucune n'est precisee")
        MAX_CARACTERES: int = Field(default=20000, description="Longueur maximale du texte a lire")
        TIMEOUT: float = Field(default=300.0, description="Delai maximal de synthese d'un morceau (secondes)")
        PARALLELISME: int = Field(default=4, description="Morceaux synthetises en meme temps (= TTS_INSTANCES du .env ; 1 = pas de decoupage)")
        MOTS_PAR_MORCEAU: int = Field(default=60, description="Taille cible d'un morceau en mots entiers (60 mots ~ 20 s de voix), coupe aux fins de phrase")

    def __init__(self):
        self.valves = self.Valves()

    async def lister_voix(self, __event_emitter__=None) -> str:
        """
        Liste les voix disponibles pour la synthese vocale. La voix francaise native est « estelle » (par defaut) ;
        les autres sont des timbres d'autres langues qui lisent le francais.

        :return: Les noms de voix, ou un message d'erreur.
        """
        try:
            async with httpx.AsyncClient(timeout=20.0) as c:
                r = await c.get(self.valves.BASE_URL.rstrip("/") + "/v1/audio/voices")
                r.raise_for_status()
                voix = r.json().get("voices", [])
        except (httpx.HTTPError, ValueError) as e:
            return "Erreur du service de voix : " + str(e)
        # Kokoro renvoie des dictionnaires ({"id": "af_alloy", ...}) ; d'anciennes versions, des chaines.
        noms = [v.get("id") or v.get("name") or "" if isinstance(v, dict) else str(v) for v in voix]
        return ", ".join(n for n in noms if n) or "Aucune voix."

    @staticmethod
    def _decouper(texte: str, cible: int, maxi: int = 0) -> list:
        """Coupe en morceaux d'environ `cible` MOTS (60 mots ~ 20 s de voix), toujours entre deux mots, de preference
        a une fin de phrase. Une phrase plus longue que `maxi` mots (1,5 x cible par defaut) est coupee a une virgule,
        sinon entre deux mots."""
        maxi = maxi or int(cible * 1.5)
        phrases = []
        for para in re.split(r"\n+", texte):
            phrases += [p.split() for p in re.split(r"(?<=[.!?\u2026:;])\s+", para) if p.strip()]
        morceaux, cour = [], []
        for mots in phrases:
            while len(mots) > maxi:
                virg = [i for i, m in enumerate(mots[:maxi]) if m.endswith((",", ";", ":"))]
                k = (virg[-1] + 1) if virg and virg[-1] + 1 >= cible // 2 else maxi
                tete, mots = mots[:k], mots[k:]
                if cour and len(cour) + len(tete) > cible:
                    morceaux.append(" ".join(cour))
                    cour = []
                cour += tete
            if cour and len(cour) + len(mots) > cible:
                morceaux.append(" ".join(cour))
                cour = []
            cour += mots
        if cour:
            morceaux.append(" ".join(cour))
        return morceaux

    async def _synthese(self, c, sem, texte: str, voix: str) -> bytes:
        """Un morceau -> PCM 24 kHz mono 16 bits. Attend une place (file d'attente) ; reessaie si le service est sature."""
        async with sem:
            for essai in range(3):
                r = await c.post(
                    self.valves.BASE_URL.rstrip("/") + "/v1/audio/speech",
                    json={"model": self.valves.MODELE, "input": texte, "voice": voix or self.valves.VOIX_PAR_DEFAUT, "response_format": "pcm"},
                )
                if r.status_code == 503 and essai < 2:
                    await asyncio.sleep(2 + 3 * essai)
                    continue
                r.raise_for_status()
                return r.content
        return b""

    @staticmethod
    async def _mp3(pcm: bytes) -> bytes:
        p = await asyncio.create_subprocess_exec(
            "ffmpeg", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "-",
            "-codec:a", "libmp3lame", "-b:a", "96k", "-f", "mp3", "-",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        out, err = await p.communicate(pcm)
        if p.returncode != 0 or not out:
            raise RuntimeError("encodage mp3 : " + err.decode("utf-8", "replace")[:200])
        return out

    async def lire_a_voix_haute(self, texte: str, voix: str = "", __event_emitter__=None):
        """
        Lit un texte a voix haute et affiche un lecteur audio. A utiliser quand l'utilisateur demande
        d'entendre un texte, de le lire ou d'en faire un audio. Les textes longs sont decoupes et synthetises
        en parallele : inutile de les raccourcir.

        :param texte: Le texte a prononcer.
        :param voix: Le nom de la voix (voir lister_voix), ou vide pour la voix par defaut.
        :return: Un lecteur audio integre, ou un message d'erreur.
        """
        texte = texte.strip()
        if not texte:
            return "Aucun texte a lire."
        if len(texte) > self.valves.MAX_CARACTERES:
            return "Texte trop long (" + str(len(texte)) + " caracteres, maximum " + str(self.valves.MAX_CARACTERES) + ")."
        voix = (voix or "").strip()
        if voix:
            # Nom de voix absent du catalogue (invente ou d'un autre moteur, ex. « af_heart » de Kokoro) : le service le
            # remplacerait sans rien dire. On lit avec la voix par defaut et on le signale.
            try:
                async with httpx.AsyncClient(timeout=10) as c:
                    r = await c.get(self.valves.BASE_URL.rstrip("/") + "/v1/audio/voices")
                    r.raise_for_status()
                    catalogue = {(v.get("id") or v.get("name") or "") if isinstance(v, dict) else str(v)
                                 for v in r.json().get("voices", [])}
            except (httpx.HTTPError, ValueError):
                catalogue = set()
            if catalogue and voix not in catalogue:
                if __event_emitter__:
                    await __event_emitter__({"type": "status", "data": {"description": "Voix « %s » inconnue : lue avec la voix par defaut (%s)" % (voix, self.valves.VOIX_PAR_DEFAUT), "done": False}})
                voix = ""
        par = max(1, self.valves.PARALLELISME)
        # Morceaux de ~20 s (60 mots), mais jamais moins de 30 mots (~10 s : en dessous l'intonation se perd) ; un texte
        # court est reparti sur les places libres. Les morceaux en surnombre attendent leur tour (file d'attente).
        nb = len(texte.split())
        cible = max(30, min(self.valves.MOTS_PAR_MORCEAU, -(-nb // par)))
        morceaux = self._decouper(texte, cible) if par > 1 else [texte]
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Synthese vocale (" + str(len(morceaux)) + " morceaux)...", "done": False}})
        try:
            sem = asyncio.Semaphore(par)
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as c:
                pcm = b"".join(await asyncio.gather(*[self._synthese(c, sem, m, voix) for m in morceaux]))
            if not pcm:
                raise RuntimeError("aucun audio genere")
            audio = await self._mp3(pcm)
        except (httpx.HTTPError, RuntimeError) as e:
            if __event_emitter__:
                await __event_emitter__({"type": "status", "data": {"description": "Echec", "done": True}})
            return "Erreur du service de voix : " + str(e) + ". Verifie que le service tts est demarre (./stack ps tts)."
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Audio pret", "done": True}})
        b64 = base64.b64encode(audio).decode()
        html = '<audio controls autoplay style="width:100%" src="data:audio/mpeg;base64,' + b64 + '"></audio>'
        return HTMLResponse(content=html, headers={"Content-Disposition": "inline"})
