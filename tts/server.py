"""Service TTS : Pocket TTS (Kyutai) en francais, CPU. API compatible OpenAI POST /v1/audio/speech.

- Poids : depot NON gated kyutai/pocket-tts-without-voice-cloning (aucun token HF) ; pas de clonage de voix :
  seules les voix du catalogue (par defaut « estelle », francaise) sont utilisables.
- Texte : normalise avant synthese (chiffres, prix, heures, dates, telephones, markdown) par normaliser.py.
- Formats : wav, mp3, pcm (24 kHz mono 16 bits, envoye au fil de l'eau : la premiere parole part en ~0,2 s).
- Le modele n'est pas thread-safe : TTS_INSTANCES copies, chacune dans son PROCESSUS (worker.py ; en threads le GIL
  limitait a ~2x), une par synthese simultanee ; les autres attendent.
- Licence des poids CC BY 4.0 (attribution Kyutai : docs/LICENCES.md). Usages interdits : usurpation de voix,
  desinformation. Voir https://huggingface.co/kyutai/pocket-tts.
"""
import io
import logging
import multiprocessing
import os
import queue
import re
import subprocess
import threading
import time
import wave

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel

from normaliser import normaliser
from worker import boucle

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
ctx = multiprocessing.get_context("spawn")  # pas de fork : torch n'y survit pas


class Instance:
    """Un processus worker (worker.py) et son tube."""

    def __init__(self):
        self.conn = None
        self.proc = None
        self.mort = False
        self.fini = True
        self.verrou = threading.Lock()

    def demarrer(self):
        """Lance le processus ; rend le tube a lire pour attendre « pret »."""
        self.conn, enfant = ctx.Pipe()
        self.proc = ctx.Process(target=boucle, args=(enfant, LANGUE, THREADS, VOIX_DEFAUT), daemon=True)
        self.proc.start()
        enfant.close()
        self.mort = False

    def attendre_pret(self, delai=600):
        if not self.conn.poll(delai):
            raise RuntimeError("worker : chargement trop long")
        m = self.conn.recv()
        if m[0] != "pret":
            raise RuntimeError(m[1] if len(m) > 1 else "worker en erreur")


def preparer():
    try:
        instances = [Instance() for _ in range(INSTANCES)]
        etat["detail"] = "chargement de %d instances" % INSTANCES
        for i in instances:  # chargees en parallele (un processus chacune)
            i.demarrer()
        for i in instances:
            i.attendre_pret()
            libres.put(i)
        etat.update(etat="ready", detail="%d instances x %d threads (processus separes)" % (INSTANCES, THREADS))
        log.info("pret : %s", etat["detail"])
    except Exception as e:  # noqa: BLE001
        log.exception("echec du demarrage")
        etat.update(etat="error", detail=str(e)[:300])


def _remplacer(inst):
    """Un worker est mort : on le releve en tache de fond, puis on le rend disponible."""
    try:
        try:
            inst.proc.kill()
        except Exception:  # noqa: BLE001
            pass
        inst.demarrer()
        inst.attendre_pret()
        libres.put(inst)
        log.warning("worker relance")
    except Exception:  # noqa: BLE001
        log.exception("worker non relance : une instance de moins")


def _rendre(inst):
    if inst.mort or not inst.proc.is_alive():
        threading.Thread(target=_remplacer, args=(inst,), daemon=True).start()
    else:
        libres.put(inst)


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


def _envoyer(inst, nom_voix, texte):
    inst.fini = False
    inst.conn.send(("dire", nom_voix, texte))


def _bloc(inst):
    """Prochain bloc int16 (24 kHz mono), ou None a la fin. Verrou : _terminer attend un bloc en cours de lecture."""
    with inst.verrou:
        if inst.fini:
            return None
        try:
            x = inst.conn.recv()
        except (EOFError, OSError):
            inst.mort = inst.fini = True
            raise HTTPException(500, "worker de synthese interrompu, reessayez")
        if x is None:
            inst.fini = True
            return None
        if isinstance(x, tuple):
            inst.fini = True
            raise HTTPException(500, "synthese : " + str(x[1]))
        return x


def _terminer(inst):
    """Rend l'instance. Si la synthese n'est pas finie (client parti), la stoppe et vide le tube d'abord."""
    with inst.verrou:
        if not inst.fini:
            try:
                inst.conn.send(("stop",))
                while True:
                    x = inst.conn.recv()
                    if x is None or isinstance(x, tuple):
                        break
            except (EOFError, OSError):
                inst.mort = True
            inst.fini = True
    _rendre(inst)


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

    if fmt == "pcm":  # flux : la lecture commence avant la fin de la synthese
        async def gen():
            premier = True
            try:
                _envoyer(inst, nom, texte)
                while True:
                    bloc = await run_in_threadpool(_bloc, inst)
                    if bloc is None:
                        break
                    if premier:
                        log.info("premier bloc en %.2f s (%d caracteres)", time.time() - t0, len(texte))
                        premier = False
                    yield bloc
            finally:  # fin normale, client parti (annulation) ou erreur : on stoppe la synthese et on rend l'instance
                threading.Thread(target=_terminer, args=(inst,), daemon=True).start()
        return StreamingResponse(gen(), media_type="audio/L16; rate=24000; channels=1")

    try:
        _envoyer(inst, nom, texte)
        blocs = []
        while True:
            bloc = _bloc(inst)
            if bloc is None:
                break
            blocs.append(bloc)
        pcm = b"".join(blocs)
    finally:
        _terminer(inst)
    if not pcm:
        raise HTTPException(500, "aucun audio genere")
    log.info("%d caracteres -> %.1f s d'audio en %.2f s", len(texte), len(pcm) / 2 / SR, time.time() - t0)
    if fmt == "wav":
        return Response(_wav(pcm), media_type="audio/wav")
    if fmt in ("mp3", "mpeg"):
        return Response(_mp3(pcm), media_type="audio/mpeg")
    raise HTTPException(400, "format non pris en charge : %s (wav, mp3, pcm)" % fmt)
