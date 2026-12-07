"""Service TTS : Pocket TTS (Kyutai) en francais, CPU. API compatible OpenAI POST /v1/audio/speech.

- Poids : depot NON gated kyutai/pocket-tts-without-voice-cloning (aucun token HF) ; pas de clonage de voix :
  seules les voix du catalogue (par defaut « estelle », francaise) sont utilisables.
- Texte : normalise avant synthese (chiffres, prix, heures, dates, telephones, markdown) par normaliser.py.
- Formats : wav, mp3, pcm (24 kHz mono 16 bits, envoye au fil de l'eau : la premiere parole part en ~0,2 s).
- Le modele n'est pas thread-safe : TTS_INSTANCES copies, une par synthese simultanee ; les autres attendent.
- Licence des poids CC BY 4.0 (attribution Kyutai : docs/LICENCES.md). Usages interdits : usurpation de voix,
  desinformation. Voir https://huggingface.co/kyutai/pocket-tts.
"""
import io
import logging
import os
import queue
import re
import subprocess
import threading
import time
import wave

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel

from normaliser import normaliser

log = logging.getLogger("tts")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

INSTANCES = max(1, int(os.environ.get("TTS_INSTANCES", "1")))
THREADS = max(1, int(os.environ.get("TTS_THREADS", "2")))
LANGUE = os.environ.get("TTS_LANGUE", "french")
VOIX_DEFAUT = os.environ.get("TTS_VOIX_DEFAUT", "estelle")
ATTENTE_MAX = float(os.environ.get("TTS_ATTENTE_MAX", "60"))  # secondes d'attente d'une instance libre
MAX_CARACTERES = int(os.environ.get("TTS_MAX_CARACTERES", "8000"))
# Catalogue du depot sans clonage (languages/french/embeddings). Seule estelle est une voix francaise native ; les
# autres sont des timbres d'autres langues lisant du francais : a ecouter avant de les proposer.
VOIX = ["estelle", "alba", "anna", "azelma", "bill_boerst", "caro_davy", "charles", "cosette", "daan", "eponine",
        "eve", "fantine", "george", "giovanni", "jane", "javert", "jean", "juergen", "lola", "marius", "mary",
        "michael", "paul", "peter_yearsley", "rafael", "stuart_bell", "vera"]

etat = {"etat": "loading", "detail": "demarrage"}
libres = queue.Queue()
SR = 24000


class Instance:
    def __init__(self, modele):
        self.modele = modele
        self.voix = {}

    def etat_voix(self, nom):
        if nom not in self.voix:
            self.voix[nom] = self.modele.get_state_for_audio_prompt(nom)
        return self.voix[nom]


def preparer():
    try:
        import torch
        torch.set_num_threads(THREADS)
        from pocket_tts import TTSModel
        for i in range(INSTANCES):
            etat["detail"] = "chargement de l'instance %d/%d" % (i + 1, INSTANCES)
            # Sans HF_TOKEN (jamais fourni a ce service) le depot protege est inaccessible : la bibliotheque prend
            # alors les poids du depot sans clonage (has_voice_cloning = False). On refuse tout autre cas.
            inst = Instance(TTSModel.load_model(language=LANGUE))
            if getattr(inst.modele, "has_voice_cloning", True):
                raise RuntimeError("poids avec clonage charges (un HF_TOKEN est-il present ?) : refuse")
            inst.etat_voix(VOIX_DEFAUT)
            list(inst.modele.generate_audio_stream(inst.etat_voix(VOIX_DEFAUT), "Bonjour."))  # prechauffage
            libres.put(inst)
        etat.update(etat="ready", detail="%d instances x %d threads" % (INSTANCES, THREADS))
        log.info("pret : %s", etat["detail"])
    except Exception as e:  # noqa: BLE001
        log.exception("echec du demarrage")
        etat.update(etat="error", detail=str(e)[:300])


app = FastAPI(title="tts")


@app.on_event("startup")
def demarrage():
    threading.Thread(target=preparer, daemon=True).start()


@app.get("/health")
def health():
    if etat["etat"] != "ready":
        return JSONResponse({"status": etat["etat"], "detail": etat["detail"]},
                            status_code=200 if etat["etat"] == "loading" else 503)
    return {"status": "ready", "detail": etat["detail"], "libres": libres.qsize(), "voix_defaut": VOIX_DEFAUT}


@app.get("/v1/audio/voices")
def voix():
    return {"voices": VOIX}


class Demande(BaseModel):
    input: str
    voice: str = ""
    model: str = ""
    response_format: str = "mp3"
    speed: float = 1.0


def _flux_pcm(instance, nom_voix, texte, arret):
    """Genere des blocs int16 (24 kHz mono) au fil de l'eau."""
    for c in instance.modele.generate_audio_stream(instance.etat_voix(nom_voix), texte, stop=arret):
        a = c.detach().cpu().numpy().reshape(-1) if hasattr(c, "detach") else np.asarray(c).reshape(-1)
        yield (np.clip(a, -1, 1) * 32767).astype("<i2").tobytes()


def _wav(pcm):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm)
    return b.getvalue()


def _mp3(pcm):
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", "-codec:a",
                        "libmp3lame", "-b:a", "96k", "-f", "mp3", "-"], input=pcm, capture_output=True)
    if r.returncode != 0:
        raise HTTPException(500, "encodage mp3 : " + r.stderr.decode("utf-8", "replace")[:200])
    return r.stdout


def _prendre():
    try:
        return libres.get(timeout=ATTENTE_MAX)
    except queue.Empty:
        raise HTTPException(503, "toutes les voix sont occupees, reessayez")


@app.post("/v1/audio/speech")
def parler(d: Demande):
    if etat["etat"] != "ready":
        raise HTTPException(503, "service en demarrage : " + etat["detail"])
    brut = (d.input or "").strip()
    if not brut:
        raise HTTPException(400, "texte vide")
    if len(brut) > MAX_CARACTERES:
        raise HTTPException(400, "texte trop long (%d caracteres max)" % MAX_CARACTERES)
    nom = (d.voice or "").strip().lower()
    if nom not in VOIX:  # voix d'une autre synthese (Open WebUI envoie celle de Kokoro) : la voix par defaut
        nom = VOIX_DEFAUT
    texte = normaliser(brut)
    if not texte:
        raise HTTPException(400, "rien a dire apres nettoyage du texte")
    fmt = (d.response_format or "mp3").lower()
    t0 = time.time()
    inst = _prendre()
    arret = threading.Event()

    if fmt == "pcm":  # flux : la lecture commence avant la fin de la synthese
        def gen():
            premier = True
            try:
                for bloc in _flux_pcm(inst, nom, texte, arret):
                    if premier:
                        log.info("premier bloc en %.2f s (%d caracteres)", time.time() - t0, len(texte))
                        premier = False
                    yield bloc
            finally:  # fin normale, ou client parti : on stoppe la synthese et on rend l'instance
                arret.set()
                libres.put(inst)
        return StreamingResponse(gen(), media_type="audio/L16; rate=24000; channels=1")

    try:
        pcm = b"".join(_flux_pcm(inst, nom, texte, arret))
    finally:
        libres.put(inst)
    if not pcm:
        raise HTTPException(500, "aucun audio genere")
    log.info("%d caracteres -> %.1f s d'audio en %.2f s", len(texte), len(pcm) / 2 / SR, time.time() - t0)
    if fmt == "wav":
        return Response(_wav(pcm), media_type="audio/wav")
    if fmt in ("mp3", "mpeg"):
        return Response(_mp3(pcm), media_type="audio/mpeg")
    raise HTTPException(400, "format non pris en charge : %s (wav, mp3, pcm)" % fmt)
