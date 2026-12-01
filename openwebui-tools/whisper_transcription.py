"""
title: Transcription audio + diarisation (Whisper)
author: Stack Universelle AI
version: 1.2.0
description: Transcrit en texte un fichier audio ou video joint a la conversation ou accessible par adresse, via Whisper (speaches, local). Produit des segments horodates + identification des locuteurs quand la diarisation est active (token HF requis pour pyannote/speaker-diarization-3.1).
requirements: httpx, pydantic
"""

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

    async def transcrire_audio(self, url: str = "", langue: str = "", fichier: str = "", fichier_id: str = "",
                               __files__: list = None, __user__: dict = None, __event_emitter__=None) -> str:
        """
        Transcrit en texte la parole d'un fichier audio ou video (mp3, wav, m4a, mp4...) joint a la conversation
        ou accessible par adresse.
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
