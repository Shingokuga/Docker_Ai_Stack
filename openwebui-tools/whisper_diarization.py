"""
title: Transcription + diarisation des locuteurs
author: Stack Universelle AI
version: 3.0.0
description: Transcrit un fichier audio ou video et identifie les locuteurs (qui parle quand). Combine le service stt (texte, segments courts horodates) et la diarisation pyannote (tours de parole), en local ; le service de diarisation a besoin d'un token Hugging Face dans .env.
requirements: httpx, pydantic
"""

import asyncio
import subprocess

import httpx
from pydantic import BaseModel, Field


# ---------------------------------------------------------------- fichiers joints a la conversation
# Open WebUI passe aux outils les fichiers joints au message (__files__). On lit leur contenu dans son
# stockage (local ou S3) : l'utilisateur n'a pas a fournir d'adresse.

def _nom_joint(f) -> str:
    d = f.get("file") or {}
    return f.get("name") or d.get("filename") or (d.get("meta") or {}).get("name") or ""


def _id_joint(f):
    return f.get("id") or (f.get("file") or {}).get("id")


def _choisir_joint(fichiers, nom: str, extensions):
    """Le fichier joint demande (nom exact puis partiel, sans casse), sinon le DERNIER joint du bon type."""
    joints = [f for f in (fichiers or []) if isinstance(f, dict) and _id_joint(f)
              and f.get("type") not in ("collection", "folder", "web_search", "url")]
    if nom:
        n = nom.strip().lower()
        trouves = [f for f in joints if _nom_joint(f).lower() == n] or [f for f in joints if n in _nom_joint(f).lower()]
        return trouves[-1] if trouves else None
    bons = [f for f in joints if _nom_joint(f).lower().rsplit(".", 1)[-1] in extensions]
    return bons[-1] if bons else None


async def _lire_joint(f):
    """(nom, octets) d'un fichier joint, lu dans le stockage d'Open WebUI."""
    import asyncio
    import inspect
    from open_webui.models.files import Files
    from open_webui.storage.provider import Storage

    modele = Files.get_file_by_id(_id_joint(f))
    if inspect.isawaitable(modele):
        modele = await modele
    if not modele or not getattr(modele, "path", None):
        raise ValueError("fichier joint introuvable dans Open WebUI")
    chemin = await asyncio.to_thread(Storage.get_file, modele.path)

    def lire():
        with open(chemin, "rb") as h:
            return h.read()

    return (getattr(modele, "filename", "") or _nom_joint(f) or "fichier"), await asyncio.to_thread(lire)


def _lister_joints(fichiers) -> str:
    noms = [_nom_joint(f) for f in (fichiers or []) if isinstance(f, dict) and _id_joint(f)]
    return ", ".join(n for n in noms if n) or "aucun"

AUDIO_EXTENSIONS = {"mp3", "wav", "m4a", "mp4", "ogg", "oga", "opus", "webm", "flac", "aac", "mov", "mkv", "mpeg", "mpga", "wma", "amr"}


class Tools:
    class Valves(BaseModel):
        BASE_URL: str = Field(default="http://stt:8000", description="URL interne du service de transcription (stt ; http://whisper:8000 = Whisper seul)")
        MODELE: str = Field(default="whisper-1", description="Modele (ignore par stt ; utilise si BASE_URL pointe Whisper)")
        DIAR_URL: str = Field(default="http://diarization:8010", description="URL interne du service de diarisation (pyannote)")
        DIAR_MODELE: str = Field(default="pyannote_3_1", description="Modele de diarisation (champ ignore par le service pyannote)")
        MAX_MO: int = Field(default=500, description="Taille maximale du fichier telecharge (Mo)")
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

    async def _tours_de_parole(self, c, donnees: bytes):
        """Tours de parole (qui parle quand) renvoyes par le service de diarisation."""
        wav = await asyncio.to_thread(self._vers_16k, donnees)  # ffmpeg bloquant : hors de la boucle d'evenements
        if not wav:
            return None
        try:
            r = await c.post(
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

    async def transcrire_audio(self, url: str = "", langue: str = "", fichier: str = "", fichier_id: str = "",
                               __files__: list = None, __user__: dict = None, __event_emitter__=None) -> str:
        """
        Transcrit en texte la parole d'un fichier audio ou video (mp3, wav, m4a, mp4...) joint a la conversation
        ou accessible par adresse, en distinguant les locuteurs quand la diarisation est disponible.
        A utiliser quand l'utilisateur fournit un enregistrement a retranscrire.

        :param url: L'adresse complete (http ou https) du fichier, ou vide si le fichier est joint a la conversation.
        :param langue: La langue parlee (fr, en...) ou vide pour utiliser la preference de l'utilisateur.
        :param fichier: Le nom du fichier joint a transcrire (ex. "reunion.m4a"), ou vide pour le dernier audio ou video joint.
        :param fichier_id: L'identifiant d'un enregistrement deja stocke dans Open WebUI (envoye dans une autre conversation), donne par chercher_fichiers, ou vide.
        :return: Le texte transcrit, un segment par ligne avec ses horodatages (et le locuteur si la
                 diarisation est active), ou un message d'erreur.
        """
        joint = None
        if fichier_id.strip():
            # Enregistrement d'une autre conversation (chercher_fichiers) : seulement ceux de l'utilisateur.
            import inspect
            from open_webui.models.files import Files

            modele = Files.get_file_by_id(fichier_id.strip())
            modele = await modele if inspect.isawaitable(modele) else modele
            if not modele:
                return "Aucun fichier avec l'identifiant " + fichier_id + " : utilise chercher_fichiers pour le trouver."
            if (__user__ or {}).get("role") != "admin" and modele.user_id != (__user__ or {}).get("id"):
                return "Ce fichier appartient a un autre utilisateur."
            joint = {"id": modele.id, "name": getattr(modele, "filename", "") or "audio"}
        elif url:
            if not url.startswith(("http://", "https://")):
                return "Adresse invalide : elle doit commencer par http:// ou https://."
        else:
            joint = _choisir_joint(__files__, fichier, AUDIO_EXTENSIONS)
            if not joint:
                return ("Aucun enregistrement a transcrire : donne son adresse ou joins-le a la conversation (fichiers joints : "
                        + _lister_joints(__files__) + ").")
        if not langue and __user__ and hasattr(__user__.get("valves"), "LANGUE"):
            langue = __user__["valves"].LANGUE
        if __event_emitter__:
            await __event_emitter__({"type": "status", "data": {"description": "Telechargement du fichier...", "done": False}})
        try:
            async with httpx.AsyncClient(timeout=self.valves.TIMEOUT, follow_redirects=True) as c:
                if joint:
                    try:
                        nom, contenu = await _lire_joint(joint)
                    except Exception as e:
                        return "Lecture du fichier joint impossible : " + str(e) + "."
                else:
                    dl = await c.get(url)
                    dl.raise_for_status()
                    nom, contenu = (url.rsplit("/", 1)[-1] or "audio"), dl.content
                if len(contenu) > self.valves.MAX_MO * 1024 * 1024:
                    return "Fichier trop volumineux (maximum " + str(self.valves.MAX_MO) + " Mo)."
                if __event_emitter__:
                    await __event_emitter__({"type": "status", "data": {"description": "Transcription et diarisation en cours...", "done": False}})
                donnees = {"model": self.valves.MODELE, "response_format": "verbose_json"}
                if langue:
                    donnees["language"] = langue
                r = await c.post(
                    self.valves.BASE_URL.rstrip("/") + "/v1/audio/transcriptions",
                    data=donnees,
                    files={"file": (nom, contenu)},
                )
                if r.status_code == 400 and self.valves.SEGMENTS:
                    donnees["response_format"] = "json"
                    r = await c.post(
                        self.valves.BASE_URL.rstrip("/") + "/v1/audio/transcriptions",
                        data=donnees,
                        files={"file": (nom, contenu)},
                    )
                r.raise_for_status()
                rep = r.json()
                tours = await self._tours_de_parole(c, contenu) if self.valves.SEGMENTS else None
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
