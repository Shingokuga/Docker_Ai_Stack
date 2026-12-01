"""Voix francaise locale (service voix-fr) : NeuTTS Nano French, API compatible OpenAI /v1/audio/speech.

- Modele : neuphonic/neutts-nano-french-q8-gguf (depot Hugging Face soumis a acceptation : HF_TOKEN requis au
  premier demarrage), codec neuphonic/neucodec. Telecharges dans le volume /cache (HF_HOME).
- Voix : un extrait de reference par voix, dans /app/voix/<nom>.wav + <nom>.txt (texte exact de l'extrait) ;
  ajouter une voix = deposer ces deux fichiers dans le volume /voix (prioritaire). Fournies : juliette (FR).
- Le modele a un contexte de 2048 jetons : le texte est decoupe en phrases, puis les morceaux sont recolles avec
  un court silence.
- Licence NeuTTS Open License v1.0 : usage commercial gratuit seulement sous 5 M$ de chiffre d'affaires annuel
  (docs/LICENCES.md). Sorties tatouees (watermark Perth) par la bibliotheque.
"""

import io
import os
import re
import threading
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

MODELE = os.environ.get("NEUTTS_BACKBONE", "neuphonic/neutts-nano-french-q8-gguf")
CODEC = os.environ.get("NEUTTS_CODEC", "neuphonic/neucodec")
VOIX_DEFAUT = os.environ.get("VOIX_DEFAUT", "juliette")
DOSSIERS_VOIX = [Path("/voix"), Path("/app/voix")]
MAX_CARACTERES = 6000
TAILLE_MORCEAU = 220

app = FastAPI(title="Voix francaise (NeuTTS)")
_tts = None
_refs = {}
_verrou = threading.Lock()


_erreur = None


def _moteur():
    global _tts, _erreur
    if _tts is None:
        try:
            from neutts import NeuTTS
            _tts = NeuTTS(backbone_repo=MODELE, backbone_device="cpu", codec_repo=CODEC, codec_device="cpu")
            _erreur = None
        except Exception as e:  # le plus souvent : HF_TOKEN absent ou licence non acceptee sur Hugging Face
            _erreur = type(e).__name__ + " : " + str(e)[:300]
            raise HTTPException(503, "modele NeuTTS non charge (" + _erreur + "). Verifie HF_TOKEN dans .env et "
                                     "accepte la licence sur https://huggingface.co/" + MODELE)
    return _tts


@app.on_event("startup")
def _prechauffer():
    def charger():
        try:
            with _verrou:
                _moteur()
        except Exception:
            pass
    threading.Thread(target=charger, daemon=True).start()


def _voix(nom: str):
    nom = (nom or VOIX_DEFAUT).strip().lower()
    if not re.match(r"^[a-z0-9_-]{1,40}$", nom):
        raise HTTPException(400, "nom de voix invalide")
    if nom in _refs:
        return _refs[nom]
    for d in DOSSIERS_VOIX:
        wav, txt = d / (nom + ".wav"), d / (nom + ".txt")
        if wav.is_file() and txt.is_file():
            codes = _moteur().encode_reference(str(wav))
            _refs[nom] = (codes, txt.read_text(encoding="utf-8").strip())
            return _refs[nom]
    raise HTTPException(404, "voix inconnue : " + nom + " (disponibles : " + ", ".join(_liste_voix()) + ")")


def _liste_voix():
    noms = set()
    for d in DOSSIERS_VOIX:
        if d.is_dir():
            noms |= {p.stem for p in d.glob("*.wav") if (d / (p.stem + ".txt")).is_file()}
    return sorted(noms)


def _morceaux(texte: str):
    phrases = re.split(r"(?<=[.!?…;:])\s+", re.sub(r"\s+", " ", texte).strip())
    courant = ""
    for ph in phrases:
        if courant and len(courant) + len(ph) + 1 > TAILLE_MORCEAU:
            yield courant
            courant = ph
        else:
            courant = (courant + " " + ph).strip()
    if courant:
        yield courant


class Demande(BaseModel):
    input: str
    voice: str = ""
    model: str = "neutts"
    response_format: str = "wav"
    speed: float = 1.0


@app.get("/health")
def sante():
    return {"ok": True, "modele_charge": _tts is not None, "erreur": _erreur, "voix": _liste_voix()}


@app.get("/v1/audio/voices")
def voix():
    return {"voices": _liste_voix()}


@app.post("/v1/audio/speech")
def parler(d: Demande):
    texte = (d.input or "").strip()
    if not texte:
        raise HTTPException(400, "texte vide")
    if len(texte) > MAX_CARACTERES:
        raise HTTPException(400, "texte trop long (" + str(MAX_CARACTERES) + " caracteres max par appel)")
    with _verrou:  # un seul calcul a la fois (CPU)
        tts = _moteur()
        codes, ref_texte = _voix(d.voice)
        silence = np.zeros(int(tts.sample_rate * 0.18), dtype=np.float32)
        parties = []
        for m in _morceaux(texte):
            parties += [np.asarray(tts.infer(m, codes, ref_texte), dtype=np.float32), silence]
    audio = np.concatenate(parties[:-1]) if parties else silence
    tampon = io.BytesIO()
    if (d.response_format or "wav").lower() == "mp3":
        sf.write(tampon, audio, tts.sample_rate, format="MP3")
        return Response(tampon.getvalue(), media_type="audio/mpeg")
    sf.write(tampon, audio, tts.sample_rate, format="WAV", subtype="PCM_16")
    return Response(tampon.getvalue(), media_type="audio/wav")
