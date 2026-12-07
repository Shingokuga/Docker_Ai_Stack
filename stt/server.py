"""Service STT : Parakeet Ultra int8 (sherpa-onnx, CPU) + reprise Whisper des passages douteux + correction LLM.

API OpenAI : POST /v1/audio/transcriptions (multipart : file, [response_format=json|text|srt|verbose_json],
[glossaire=oui|non], [asynchrone=oui]) ; GET /v1/audio/transcriptions/{job} pour le mode asynchrone ; GET /health.

Chaine : ffmpeg (16 kHz mono) -> VAD Silero (coupes AUX SILENCES, segments <= 15 s) -> file d'attente de chunks
repartis sur N processus Parakeet (STT_WORKERS x STT_THREADS) -> tri de confiance -> les segments douteux repartent
vers le service whisper (s'il est configure) -> correction du jargon par le LLM local si un glossaire est rempli.
Conception : docs/PIPELINE-STT.md.
"""
import asyncio
import concurrent.futures as cf
import logging
import multiprocessing
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request
import uuid
import wave

import httpx
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse

log = logging.getLogger("stt")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

CACHE = os.environ.get("STT_CACHE", "/cache")
WORKERS = max(1, int(os.environ.get("STT_WORKERS", "2")))
THREADS = max(1, int(os.environ.get("STT_THREADS", "4")))
CHUNK_MAX = float(os.environ.get("STT_CHUNK_SECONDES", "15"))
WHISPER_URL = os.environ.get("STT_WHISPER_URL", "").rstrip("/")  # http://whisper:8000/v1 ; vide = pas de passe 2
LLM_URL = os.environ.get("STT_LLM_URL", "").rstrip("/")  # http://litellm:4000/v1 ; vide = pas de correction
LLM_KEY = os.environ.get("STT_LLM_KEY", "none")
LLM_MODEL = os.environ.get("STT_LLM_MODEL", "chat")
LLM_TIMEOUT = float(os.environ.get("STT_LLM_TIMEOUT", "40"))
MAX_BYTES = int(os.environ.get("STT_MAX_MO", "2048")) * 1024 * 1024
SR = 16000

# Modeles : revisions figees (versions.env fait foi pour les images ; ici les poids)
PARAKEET_REPO = "csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-ultra-int8"
PARAKEET_REV = "402e1190ce85b9793118ee223db21fb0d12f52db"
PARAKEET_FILES = ["encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt"]
VAD_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"
DIR_MODELE = os.path.join(CACHE, "parakeet-ultra-int8")
FICHIER_VAD = os.path.join(CACHE, "silero_vad.onnx")
FICHIER_GLOSSAIRE = os.path.join(CACHE, "glossaire.txt")

etat = {"etat": "loading", "detail": "demarrage"}
pool = None
travaux = {}  # job_id -> {"etat": ..., "resultat": ...} (memoire, 50 derniers)
verrou_travaux = threading.Lock()
http_whisper = None


# ---------------------------------------------------------------- processus Parakeet
_rec = None


def _init_worker(threads):
    global _rec
    import sherpa_onnx
    _rec = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=os.path.join(DIR_MODELE, "encoder.int8.onnx"), decoder=os.path.join(DIR_MODELE, "decoder.int8.onnx"),
        joiner=os.path.join(DIR_MODELE, "joiner.int8.onnx"), tokens=os.path.join(DIR_MODELE, "tokens.txt"),
        model_type="nemo_transducer", num_threads=threads)


def _decoder(octets):
    """Un chunk float32 16 kHz -> (texte, jetons, horodatages des jetons en s depuis le debut du chunk).
    Execute dans un processus du pool."""
    a = np.frombuffer(octets, dtype=np.float32)
    s = _rec.create_stream()
    s.accept_waveform(SR, a)
    _rec.decode_stream(s)
    r = s.result
    return r.text.strip(), list(r.tokens), [float(x) for x in r.timestamps]


def phrases(jetons, temps, decalage, fin_bloc):
    """Decoupe un bloc (jusqu'a 15 s) en segments courts : fin de phrase, pause de plus de 0,7 s ou 10 s atteintes.
    Indispensable a la diarisation (un locuteur par segment) et aux sous-titres. [(debut, fin, texte)]"""
    if not jetons or len(jetons) != len(temps):
        return []
    sortie, courant, debut = [], "", None
    for i, (j, t) in enumerate(zip(jetons, temps)):
        if debut is None:
            debut = t
        courant += j
        suivant = temps[i + 1] if i + 1 < len(temps) else None
        coupe = suivant is None or j.rstrip().endswith((".", "?", "!", "…")) or suivant - t > 0.7 or t - debut > 10
        if coupe and courant.strip():
            fin = min(suivant, t + 0.6) if suivant is not None else min(fin_bloc - decalage, t + 0.6)
            sortie.append((round(decalage + debut, 2), round(decalage + max(fin, t), 2), courant.strip()))
            courant, debut = "", None
    return sortie


# ---------------------------------------------------------------- telechargements
def _telecharger(url, dest):
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "stt-service"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    os.replace(tmp, dest)


def preparer():
    """Telecharge les modeles (une fois), recopie le glossaire modele, lance le pool, prechauffe."""
    global pool
    try:
        os.makedirs(DIR_MODELE, exist_ok=True)
        for nom in PARAKEET_FILES:
            dest = os.path.join(DIR_MODELE, nom)
            if not os.path.isfile(dest):
                etat["detail"] = "telechargement " + nom
                log.info("telechargement %s", nom)
                _telecharger("https://huggingface.co/%s/resolve/%s/%s" % (PARAKEET_REPO, PARAKEET_REV, nom), dest)
        if not os.path.isfile(FICHIER_VAD):
            etat["detail"] = "telechargement du VAD"
            _telecharger(VAD_URL, FICHIER_VAD)
        if not os.path.isfile(FICHIER_GLOSSAIRE):
            shutil.copyfile(os.path.join(os.path.dirname(__file__), "glossaire-exemple.txt"), FICHIER_GLOSSAIRE)
        etat["detail"] = "chargement de %d processus" % WORKERS
        ctx = multiprocessing.get_context("spawn")
        pool = cf.ProcessPoolExecutor(max_workers=WORKERS, mp_context=ctx, initializer=_init_worker, initargs=(THREADS,))
        # le pool ne demarre ses processus qu'a la demande : on les force tous (chacun charge le modele)
        for f in [pool.submit(_decode_vide) for _ in range(WORKERS * 2)]:
            f.result()
        etat.update(etat="ready", detail="%d processus x %d threads" % (WORKERS, THREADS))
        log.info("pret : %d processus x %d threads", WORKERS, THREADS)
    except Exception as e:  # noqa: BLE001
        log.exception("echec du demarrage")
        etat.update(etat="error", detail=str(e)[:300])


def _decode_vide():
    return _decoder(np.zeros(SR, dtype=np.float32).tobytes())[0]


# ---------------------------------------------------------------- audio
def vers_pcm(chemin):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", chemin, "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True)
    if r.returncode != 0 or not r.stdout:
        raise HTTPException(400, "audio illisible : " + r.stderr.decode("utf-8", "replace")[:200])
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def decouper(a):
    """VAD Silero : [(debut_s, fin_s)] coupes aux silences, segments <= CHUNK_MAX."""
    import sherpa_onnx
    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = FICHIER_VAD
    cfg.silero_vad.threshold = 0.45
    cfg.silero_vad.min_silence_duration = 0.35
    cfg.silero_vad.min_speech_duration = 0.2
    cfg.silero_vad.max_speech_duration = CHUNK_MAX
    cfg.sample_rate = SR
    cfg.num_threads = 1
    vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=60)
    fen = cfg.silero_vad.window_size
    segs = []

    def vider():
        while not vad.empty():
            s = vad.front
            segs.append((s.start / SR, (s.start + len(s.samples)) / SR))
            vad.pop()

    for i in range(0, len(a) - fen + 1, fen):
        vad.accept_waveform(a[i:i + fen])
        vider()
    vad.flush()
    vider()
    # Regroupement : des segments tres courts manquent de contexte pour le modele. On colle les voisins tant que
    # le bloc reste <= CHUNK_MAX (la coupe tombe toujours sur un silence de la VAD, jamais en fenetre fixe).
    blocs = []
    for d, f in segs:
        if blocs and f - blocs[-1][0] <= CHUNK_MAX:
            blocs[-1] = (blocs[-1][0], f)
        else:
            blocs.append((d, f))
    return blocs


def chunk(a, debut, fin):
    """Segment avec 0,15 s de contexte reel de chaque cote (la VAD coupe serre), normalise, + 0,3 s de silence final."""
    i0, i1 = max(0, int((debut - 0.15) * SR)), min(len(a), int((fin + 0.15) * SR))
    c = a[i0:i1]
    crete = float(np.max(np.abs(c))) if len(c) else 0.0
    if 1e-4 < crete < 0.3:  # audio faible : bogue connu du frontend sherpa-onnx (issue 4024)
        c = c * min(0.7 / crete, 30.0)
    return np.concatenate([c, np.zeros(int(0.3 * SR), dtype=np.float32)]).astype(np.float32)


# ---------------------------------------------------------------- tri de confiance
def _boucle(mots):
    for n in range(1, 5):
        for i in range(len(mots) - n * 3 + 1):
            motif = mots[i:i + n]
            if mots[i + n:i + 2 * n] == motif and mots[i + 2 * n:i + 3 * n] == motif:
                return True
    return False


def douteux(texte, duree, nb_segments):
    """Raison pour laquelle le segment repart vers Whisper, ou None."""
    mots = re.findall(r"[\wÀ-ÿ'’-]+", texte.lower())
    if not mots:
        return "vide" if duree >= 2 else None  # un souffle ou un bruit bref : rien a reprendre
    if duree > 2 and (len(mots) / duree > 5.0 or len(mots) / duree < 0.6):
        return "debit"
    if _boucle(mots):
        return "boucle"
    return None


# ---------------------------------------------------------------- passe 2 : service whisper
def _wav(a):
    import io
    pcm = (np.clip(a, -1, 1) * 32767).astype("<i2").tobytes()
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm)
    return b.getvalue()


def whisper(a, glossaire):
    if not WHISPER_URL:
        return None
    data = {"model": "whisper-1", "response_format": "json", "language": "fr", "temperature": "0"}
    if glossaire:
        data["prompt"] = ", ".join(glossaire)[:800]
    try:
        r = http_whisper.post(WHISPER_URL + "/audio/transcriptions", data=data,
                              files={"file": ("chunk.wav", _wav(a), "audio/wav")})
        if r.status_code == 200:
            return (r.json().get("text") or "").strip() or None
        log.warning("whisper %s : %s", r.status_code, r.text[:150])
    except Exception as e:  # noqa: BLE001
        log.warning("whisper injoignable : %s", str(e)[:150])
    return None


# ---------------------------------------------------------------- glossaire + correction LLM
def lire_glossaire():
    try:
        with open(FICHIER_GLOSSAIRE, encoding="utf-8") as f:
            return [l.strip() for l in f if l.strip() and not l.lstrip().startswith("#")]
    except OSError:
        return []


def _trigrammes(s):
    s = re.sub(r"\W+", "", s.lower())
    return {s[i:i + 3] for i in range(len(s) - 2)} or {s}


def corriger(texte, glossaire):
    """Le LLM local corrige uniquement les termes du glossaire mal transcrits. Echec ou doute : texte inchange."""
    if not (LLM_URL and glossaire and texte.strip()):
        return texte
    tri = _trigrammes(texte)
    gl = sorted(glossaire, key=lambda t: -len(_trigrammes(t) & tri) / len(_trigrammes(t)))[:150]
    systeme = ("Tu corriges la transcription automatique d'un enregistrement en francais. Remplace UNIQUEMENT les mots "
               "mal transcrits qui sont manifestement un terme de la liste ci-dessous (meme prononciation), en "
               "t'appuyant sur le contexte. Ne reformule rien, ne resume pas, ne traduis pas, ne corrige ni la "
               "grammaire ni la ponctuation. Reponds par le texte corrige seul, sans commentaire.\n\nGlossaire :\n"
               + "\n".join(gl))
    sortie, morceaux = [], re.findall(r".{1,2000}(?:\s|$)", texte, flags=re.S) or [texte]
    for m in morceaux:
        try:
            r = httpx.post(LLM_URL + "/chat/completions", timeout=LLM_TIMEOUT,
                           headers={"Authorization": "Bearer " + LLM_KEY},
                           json={"model": LLM_MODEL, "temperature": 0, "max_tokens": 1200,
                                 "chat_template_kwargs": {"enable_thinking": False},
                                 "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": m}]})
            out = (r.json()["choices"][0]["message"]["content"] or "").strip() if r.status_code == 200 else ""
        except Exception as e:  # noqa: BLE001
            log.warning("correction LLM abandonnee : %s", str(e)[:150])
            out = ""
        # garde-fou : une sortie vide ou de longueur tres differente est une reformulation, pas une correction
        sortie.append(out if out and 0.8 <= len(out) / max(1, len(m.strip())) <= 1.25 else m)
    return "".join(sortie).strip() if len(morceaux) == 1 else " ".join(s.strip() for s in sortie)


# ---------------------------------------------------------------- chaine complete
def transcrire(chemin, utiliser_glossaire=True):
    t0 = time.time()
    a = vers_pcm(chemin)
    duree = len(a) / SR
    segs = decouper(a)
    gl = lire_glossaire() if utiliser_glossaire else []
    chunks = [chunk(a, d, f) for d, f in segs]
    # file d'attente : tous les chunks partent d'un coup, le pool les distribue aux processus libres
    futs = [pool.submit(_decoder, c.tobytes()) for c in chunks]
    resultats = [f.result() for f in futs]
    textes = [r[0] for r in resultats]
    sortie, nb_p2 = [], 0
    pour_p2 = {}
    for i, ((d, f), t) in enumerate(zip(segs, textes)):
        raison = douteux(t, f - d, len(segs))
        if raison and WHISPER_URL:
            pour_p2[i] = raison
    for i, raison in pour_p2.items():
        log.info("segment %d (%.1f-%.1f s) douteux (%s) : %r", i, segs[i][0], segs[i][1], raison, textes[i][:80])
    if pour_p2:  # reprise en parallele (le service whisper a ses propres threads)
        with cf.ThreadPoolExecutor(max_workers=3) as ex:
            res = dict(zip(pour_p2, ex.map(lambda i: whisper(chunks[i], gl), pour_p2)))
        for i, t2 in res.items():
            if t2:
                textes[i] = t2
                nb_p2 += 1
    blocs = []  # texte par bloc (sert au texte complet)
    for i, ((d, f), t) in enumerate(zip(segs, textes)):
        if not t:
            continue
        blocs.append(t)
        repris = i in pour_p2 and t != resultats[i][0]
        # le chunk commence 0,15 s avant le segment (contexte) : les horodatages des jetons partent de la
        fins = [] if repris else phrases(resultats[i][1], resultats[i][2], max(0.0, d - 0.15), f)
        if fins:
            sortie += [{"start": a, "end": b, "text": x, "pass": 1} for a, b, x in fins]
        else:
            sortie.append({"start": round(d, 2), "end": round(f, 2), "text": t, "pass": 2 if repris else 1})
    texte = " ".join(blocs)
    t_llm = time.time()
    final = corriger(texte, gl)
    if final != texte:
        log.info("correction LLM appliquee (%.1f s)", time.time() - t_llm)
    log.info("%.0f s d'audio -> %d segments, %d repris par whisper, %.1f s (x%.0f temps reel)", duree, len(segs), nb_p2,
             time.time() - t0, duree / max(0.01, time.time() - t0))
    return {"text": final, "language": "fr", "duration": round(duree, 2), "segments": sortie}


def _srt(segments):
    def h(t):
        ms = int(round(t * 1000))
        return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)
    return "\n".join("%d\n%s --> %s\n%s\n" % (i + 1, h(s["start"]), h(s["end"]), s["text"]) for i, s in enumerate(segments))


def _repondre(res, fmt):
    if fmt == "text":
        return PlainTextResponse(res["text"])
    if fmt == "srt":
        return PlainTextResponse(_srt(res["segments"]))
    if fmt == "verbose_json":
        return JSONResponse(res)
    return JSONResponse({"text": res["text"]})


# ---------------------------------------------------------------- API
app = FastAPI(title="stt")


@app.on_event("startup")
def demarrage():
    global http_whisper
    http_whisper = httpx.Client(timeout=120)
    threading.Thread(target=preparer, daemon=True).start()


@app.get("/health")
def health():
    if etat["etat"] != "ready":
        return JSONResponse({"status": etat["etat"], "detail": etat["detail"]}, status_code=200 if etat["etat"] == "loading" else 503)
    return {"status": "ready", "detail": etat["detail"], "whisper": bool(WHISPER_URL), "glossaire": len(lire_glossaire())}


async def _sauver(fichier):
    suffixe = os.path.splitext(fichier.filename or "")[1][:8] or ".bin"
    fd, chemin = tempfile.mkstemp(suffix=suffixe, dir="/tmp")
    taille = 0
    with os.fdopen(fd, "wb") as f:
        while True:
            bloc = await fichier.read(1 << 20)
            if not bloc:
                break
            taille += len(bloc)
            if taille > MAX_BYTES:
                f.close()
                os.unlink(chemin)
                raise HTTPException(413, "fichier trop volumineux")
            f.write(bloc)
    return chemin


def _travail(job, chemin, gl):
    try:
        res = transcrire(chemin, gl)
        with verrou_travaux:
            travaux[job] = {"etat": "termine", "resultat": res}
    except Exception as e:  # noqa: BLE001
        log.exception("travail %s en echec", job)
        with verrou_travaux:
            travaux[job] = {"etat": "erreur", "detail": str(getattr(e, "detail", e))[:300]}
    finally:
        os.unlink(chemin)


@app.post("/v1/audio/transcriptions")
async def transcriptions(file: UploadFile = File(...), response_format: str = Form("json"), glossaire: str = Form("oui"),
                         asynchrone: str = Form("non"), model: str = Form(""), language: str = Form(""),
                         prompt: str = Form(""), temperature: str = Form("")):
    if etat["etat"] != "ready":
        raise HTTPException(503, "service en demarrage : " + etat["detail"])
    chemin = await _sauver(file)
    avec_gl = glossaire.lower() not in ("non", "no", "false", "0")
    if asynchrone.lower() in ("oui", "yes", "true", "1"):
        job = uuid.uuid4().hex
        with verrou_travaux:
            travaux[job] = {"etat": "en_cours"}
            for ancien in list(travaux)[:-50]:
                travaux.pop(ancien, None)
        threading.Thread(target=_travail, args=(job, chemin, avec_gl), daemon=True).start()
        return {"job_id": job}
    try:
        res = await asyncio.to_thread(transcrire, chemin, avec_gl)
    finally:
        os.unlink(chemin)
    return _repondre(res, response_format)


@app.get("/v1/audio/transcriptions/{job}")
def etat_travail(job: str, response_format: str = "verbose_json"):
    with verrou_travaux:
        t = travaux.get(job)
    if not t:
        raise HTTPException(404, "travail inconnu")
    if t["etat"] == "termine":
        return _repondre(t["resultat"], response_format)
    return {"etat": t["etat"], "detail": t.get("detail", "")}
