"""Service de diarisation (qui parle quand) : pyannote/speaker-diarization-3.1, sur CPU.

Contrat identique à l'ancien service audio.cpp, pour que l'outil Open WebUI
`whisper_diarization` ne change pas :
  POST /v1/audio/transcriptions/details   (multipart : file = WAV ; model = ignoré)
  -> {"speaker_turns": [{"start_sample", "end_sample", "speaker_id"}], "sample_rate": 16000}

Le token Hugging Face (HF_TOKEN, saisi par install.sh) ne sert qu'au premier téléchargement
des modèles gated ; ensuite le cache (HF_HOME, volume data/diarization) suffit.

États de /health :
  disabled : pas de token -> service sain, diarisation désactivée (aucune erreur)
  loading  : téléchargement ou chargement des modèles en cours
  ready    : diarisation disponible
  error    : token refusé ou conditions non acceptées -> HTTP 503 avec le motif
"""

import contextlib
import io
import logging
import os
import threading

import compat  # noqa: F401 - compatibilite torchaudio, doit preceder pyannote
import numpy as np
import soundfile as sf
import torch
import torchaudio.functional as taf
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

PIPELINE_ID = os.environ.get("DIAR_PIPELINE", "pyannote/speaker-diarization-3.1")
TOKEN = (os.environ.get("HF_TOKEN") or "").strip() or None
SR = 16000
MAX_OCTETS = int(os.environ.get("DIAR_MAX_OCTETS", str(200 * 1024 * 1024)))
torch.set_num_threads(int(os.environ.get("DIAR_THREADS", "4")))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s diarisation: %(message)s")
log = logging.getLogger("diarisation")

MOTIF_SANS_TOKEN = "HUGGING_FACE_TOKEN absent du .env : diarisation désactivée"
ETAT = {"status": "disabled" if TOKEN is None else "loading",
        "detail": MOTIF_SANS_TOKEN if TOKEN is None else None}
_pipeline = None
_verrou = threading.Lock()

CONSEIL = (
    "Acceptez les conditions de pyannote/speaker-diarization-3.1 et de pyannote/segmentation-3.0 "
    "sur huggingface.co avec le compte qui a créé le token, puis relancez : "
    "docker compose restart diarization"
)


@contextlib.contextmanager
def chargement_poids_confiance():
    """Les checkpoints pyannote sont des pickles : torch >= 2.6 refuse de les charger par defaut
    (weights_only=True). Ce contournement n'est actif QUE pendant le chargement des modeles,
    depuis les depots officiels pyannote (acces gated, token du client). Il ne couvre pas l'inference."""
    original = torch.load

    def _load(*args, **kwargs):
        kwargs["weights_only"] = False  # lightning passe weights_only=True explicitement
        return original(*args, **kwargs)

    torch.load = _load
    try:
        yield
    finally:
        torch.load = original


def _charger():
    global _pipeline
    try:
        from pyannote.audio import Pipeline

        log.info("chargement de %s (premier démarrage : téléchargement, puis cache)", PIPELINE_ID)
        with chargement_poids_confiance():
            pipe = Pipeline.from_pretrained(PIPELINE_ID, use_auth_token=TOKEN)
        if pipe is None:
            # pyannote n'echoue pas : il affiche « Could not download » et renvoie None
            raise RuntimeError("Pipeline.from_pretrained a renvoye None (token absent ou refuse, "
                               "ou depot gated sans acces)")
        _pipeline = pipe
        ETAT.update(status="ready", detail=None)
        log.info("diarisation prête")
    except Exception as e:  # le motif exact est remonté dans /health
        motif = f"{type(e).__name__}: {e} — {CONSEIL}"
        ETAT.update(status="error", detail=motif)
        log.error("chargement impossible : %s", motif)


if TOKEN is not None:
    threading.Thread(target=_charger, name="chargement-pyannote", daemon=True).start()

app = FastAPI(title="diarisation pyannote")


@app.get("/health")
def health():
    code = 503 if ETAT["status"] == "error" else 200
    return JSONResponse({"status": ETAT["status"], "model": PIPELINE_ID, "detail": ETAT["detail"]},
                        status_code=code)


def _lire_audio(octets: bytes) -> torch.Tensor:
    donnees, sr = sf.read(io.BytesIO(octets), dtype="float32", always_2d=True)
    mono = np.ascontiguousarray(donnees.mean(axis=1))
    onde = torch.from_numpy(mono).unsqueeze(0)
    if sr != SR:
        onde = taf.resample(onde, sr, SR)
    return onde


def _diariser(onde: torch.Tensor) -> list:
    with _verrou:
        sortie = _pipeline({"waveform": onde, "sample_rate": SR})
    annotation = getattr(sortie, "speaker_diarization", sortie)
    return [
        {"start_sample": int(round(seg.start * SR)),
         "end_sample": int(round(seg.end * SR)),
         "speaker_id": str(label)}
        for seg, _, label in annotation.itertracks(yield_label=True)
    ]


@app.post("/v1/audio/transcriptions/details")
async def details(file: UploadFile = File(...), model: str = Form("")):
    if ETAT["status"] != "ready":
        motif = ETAT["detail"] or "modèle en cours de chargement"
        raise HTTPException(status_code=503,
                            detail=f"diarisation indisponible ({ETAT['status']}) : {motif}")
    octets = await file.read()
    if len(octets) > MAX_OCTETS:
        raise HTTPException(status_code=413, detail="fichier trop volumineux")
    try:
        onde = _lire_audio(octets)
    except Exception as e:
        raise HTTPException(status_code=415, detail=f"audio illisible (WAV attendu) : {e}")
    if onde.shape[-1] == 0:
        return {"speaker_turns": [], "sample_rate": SR, "model": PIPELINE_ID}
    tours = await run_in_threadpool(_diariser, onde)
    return {"speaker_turns": tours, "sample_rate": SR, "model": PIPELINE_ID}
