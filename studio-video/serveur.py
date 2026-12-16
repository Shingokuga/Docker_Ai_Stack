"""Studio video : execute pour l'agent Video Director les commandes de fabrication d'une video.

Pas de terminal libre : une liste fermee de programmes (HyperFrames, earshot, ffmpeg/ffprobe, Openverse) et,
pour chacun, de sous-commandes et d'options. Pas de shell (liste d'arguments), chemins limites au dossier du
projet, aucun acces reseau demande par l'agent (URL refusees, sauf `hyperframes capture`).
Projets : /projets/<utilisateur>/<projet>/ (volume). Appels authentifies par STUDIO_VIDEO_CLE (Open WebUI).
"""

import base64
import json
import os
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

RACINE = Path(os.environ.get("STUDIO_PROJETS", "/projets"))
CLE = os.environ.get("STUDIO_VIDEO_CLE", "")
VOIX_URL = os.environ.get("VOIX_URL", "http://voix-fr:8000").rstrip("/")
VOIX_SECOURS_URL = os.environ.get("VOIX_SECOURS_URL", "").rstrip("/")  # service tts : voix off si voix-fr est absent
OPENVERSE = "/app/openverse_audio.py"
MAX_LECTURE = 200_000
MAX_SORTIE = 8000

ID_UTILISATEUR = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
ID_PROJET = re.compile(r"^[a-z0-9][a-z0-9-]{0,59}$")
CHEMIN_CACHE = re.compile(r"[=:,;|'\"\s(][/~]")
# ffmpeg / ffprobe : file:, concat:, pipe:, tcp:, subfile:... (un nom de protocole suivi de « : »)
PROTOCOLE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")

# Sous-commandes autorisees. Absentes = refusees : preview/present/share/publish/open (pas d'ecran, rien ne sort),
# cloud/lambda/cloudrun/billing/templates (services payants ou distants), upgrade/update/skills/clean/browser
# (l'outil est fige a la construction de l'image).
HF_SOUS_COMMANDES = {
    "init", "add", "catalog", "capture", "lint", "check", "validate", "beats", "audio", "inspect", "keyframes",
    "snapshot", "media-treatment", "normalize-audio", "grade-compare", "compare", "diff", "measure", "info",
    "compositions", "timeline", "history", "docs", "render", "transcribe", "tts", "models", "doctor",
}
# Options qui envoient quelque chose dehors ou changent le moteur de rendu.
HF_OPTIONS_REFUSEES = ("--describe", "--docker", "--skill", "--gpu")
EARSHOT_SOUS_COMMANDES = {"measure", "timeline", "rank", "kit", "sfx", "realness", "describe", "doctor", "compare", "beats"}
DELAIS = {"render": 1800, "check": 900, "snapshot": 600, "transcribe": 900, "tts": 600, "capture": 300}

app = FastAPI(title="Studio video")


def autorise(authorization: str = Header(default="")):
    if not CLE or authorization != "Bearer " + CLE:
        raise HTTPException(401, "cle invalide")


def _dossier_utilisateur(utilisateur: str) -> Path:
    if not ID_UTILISATEUR.match(utilisateur or ""):
        raise HTTPException(400, "identifiant d'utilisateur invalide")
    d = RACINE / utilisateur
    d.mkdir(parents=True, exist_ok=True)
    return d


def _projet(utilisateur: str, projet: str, creer: bool = False) -> Path:
    if not ID_PROJET.match(projet or ""):
        raise HTTPException(400, "nom de projet invalide : minuscules, chiffres et tirets (ex. koala-vie)")
    d = _dossier_utilisateur(utilisateur) / projet
    if creer:
        d.mkdir(parents=True, exist_ok=True)
    elif not d.is_dir():
        raise HTTPException(404, "projet introuvable : " + projet + " (cree-le avec hyperframes init)")
    return d


def _chemin(projet: Path, relatif: str) -> Path:
    rel = (relatif or "").strip()
    if not rel or rel.startswith("/") or "\\" in rel or any(p == ".." for p in rel.split("/")):
        raise HTTPException(400, "chemin invalide (relatif au projet, sans ..) : " + rel)
    p = (projet / rel).resolve()
    if p != projet.resolve() and projet.resolve() not in p.parents:
        raise HTTPException(400, "chemin hors du projet : " + rel)
    return p


def _verifier_args(args: list, url_permise: bool = False, protocoles: bool = False) -> list:
    propres = []
    for a in args:
        a = str(a)
        if "\x00" in a or "\n" in a:
            raise HTTPException(400, "argument invalide")
        if "://" in a and not url_permise:
            raise HTTPException(400, "adresse refusee dans un argument : " + a[:80])
        if a.startswith("/") or ".." in a.split("/") or a.startswith("~"):
            raise HTTPException(400, "chemin absolu ou .. refuse : " + a[:80])
        # chemin absolu ou remontee caches dans une valeur (movie=/x, file:/x, concat:a|/b, ../ apres un =)
        if CHEMIN_CACHE.search(a) or re.search(r"(^|[=:,;|'\"\s(])\.\.(/|$)", a):
            raise HTTPException(400, "chemin absolu ou .. refuse dans : " + a[:80])
        if protocoles and PROTOCOLE.match(a):
            raise HTTPException(400, "protocole refuse (fichiers du projet uniquement) : " + a[:80])
        for opt in ("-o=/", "--output=/", "--out=/", "--dest=/"):
            if a.startswith(opt):
                raise HTTPException(400, "chemin absolu refuse : " + a[:80])
        propres.append(a)
    return propres


def _environnement() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("STUDIO_VIDEO_CLE",)}
    env.update({"HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_SKIP_SKILLS": "1", "CI": "1"})
    chemin_shell = Path("/opt/headless-shell-path")
    if chemin_shell.exists():
        env["PRODUCER_HEADLESS_SHELL_PATH"] = chemin_shell.read_text().strip()
    return env


def _executer(cmd: list, cwd: Path, delai: int, journal: Path = None) -> dict:
    debut = time.time()
    try:
        p = subprocess.run(cmd, cwd=str(cwd), env=_environnement(), capture_output=True, text=True,
                           timeout=delai, stdin=subprocess.DEVNULL)
        code, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        code = -1
        out = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        err = "delai depasse (" + str(delai) + " s)"
    if journal is not None:
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text(out + "\n--- stderr ---\n" + err)
    return {
        "commande": " ".join(cmd[:1] + [c for c in cmd[1:]]).replace("/app/openverse_audio.py", "openverse"),
        "code_sortie": code,
        "duree_s": round(time.time() - debut, 1),
        "sortie": out[-MAX_SORTIE:],
        "erreurs": err[-MAX_SORTIE // 2:],
        "tronque": len(out) > MAX_SORTIE,
    }


class Base(BaseModel):
    utilisateur: str
    projet: str = ""


class Commande(Base):
    outil: str
    args: list = []


class Ecriture(Base):
    chemin: str
    contenu: str = ""
    base64: str = ""


class Lecture(Base):
    chemin: str


class Voix(Base):
    texte: str
    fichier: str
    voix: str = "juliette"


class Images(Base):
    video: str
    instants: list = []
    largeur: int = 960


class Planche(Base):
    dossier: str


def _planche(d: Path, images: list) -> str:
    """Assemble jusqu'a 9 images en une planche PNG (base64) : une seule image a montrer au modele."""
    images = [i for i in images if i.is_file()][:9]
    if not images:
        return ""
    tmp = d / ".qa" / "planche"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for n, i in enumerate(images, 1):
        _executer(["ffmpeg", "-v", "error", "-y", "-i", i.relative_to(d).as_posix(), "-vf",
                   "scale=640:360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2:color=black",
                   (tmp / ("%02d.jpg" % n)).relative_to(d).as_posix()], d, 60)
    cols = 1 if len(images) == 1 else (2 if len(images) <= 4 else 3)
    rangs = -(-len(images) // cols)
    sortie = d / ".qa" / "planche.png"
    _executer(["ffmpeg", "-v", "error", "-y", "-i", ".qa/planche/%02d.jpg", "-vf",
               "tile=" + str(cols) + "x" + str(rangs) + ":padding=6:color=white", "-frames:v", "1",
               "-map_metadata", "-1", ".qa/planche.png"], d, 60)
    return base64.b64encode(sortie.read_bytes()).decode() if sortie.is_file() else ""


@app.post("/planche", dependencies=[Depends(autorise)])
def planche(b: Planche):
    d = _projet(b.utilisateur, b.projet)
    dossier = _chemin(d, b.dossier)
    if not dossier.is_dir():
        raise HTTPException(404, "dossier introuvable : " + b.dossier)
    # les planches de revue que HyperFrames fabrique deja (review-*.jpg) ne sont pas des images du film
    images = sorted([p for p in dossier.rglob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg")
                     and not p.name.startswith("review-")])
    return {"images": [p.relative_to(d).as_posix() for p in images[:9]], "planche_base64": _planche(d, images)}


@app.get("/sante")
def sante():
    return {"ok": True, "hyperframes": shutil.which("hyperframes") is not None, "ffmpeg": shutil.which("ffmpeg") is not None,
            "earshot": shutil.which("earshot") is not None}


@app.post("/projets", dependencies=[Depends(autorise)])
def projets(b: Base):
    d = _dossier_utilisateur(b.utilisateur)
    lignes = []
    for p in sorted(d.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.is_dir():
            rendus = sorted(p.glob("renders/*.mp4"))
            lignes.append({"projet": p.name, "modifie": time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime)),
                           "dernier_rendu": rendus[-1].name if rendus else None})
    return {"projets": lignes}


@app.post("/fichiers", dependencies=[Depends(autorise)])
def fichiers(b: Base):
    d = _projet(b.utilisateur, b.projet)
    sortie = []
    for p in sorted(d.rglob("*")):
        rel = p.relative_to(d).as_posix()
        if p.is_file() and not rel.startswith((".hyperframes/", "node_modules/", ".cache/", ".qa/")):
            sortie.append({"chemin": rel, "octets": p.stat().st_size})
        if len(sortie) >= 400:
            break
    return {"projet": b.projet, "fichiers": sortie}


@app.post("/lire", dependencies=[Depends(autorise)])
def lire(b: Lecture):
    p = _chemin(_projet(b.utilisateur, b.projet), b.chemin)
    if not p.is_file():
        raise HTTPException(404, "fichier introuvable : " + b.chemin)
    texte = p.read_bytes()[:MAX_LECTURE].decode("utf-8", errors="replace")
    return {"chemin": b.chemin, "contenu": texte, "tronque": p.stat().st_size > MAX_LECTURE}


@app.post("/ecrire", dependencies=[Depends(autorise)])
def ecrire(b: Ecriture):
    d = _projet(b.utilisateur, b.projet, creer=True)
    p = _chemin(d, b.chemin)
    p.parent.mkdir(parents=True, exist_ok=True)
    if b.base64:
        p.write_bytes(base64.b64decode(b.base64))
    else:
        p.write_text(b.contenu, encoding="utf-8")
    return {"chemin": b.chemin, "octets": p.stat().st_size}


@app.get("/brut", dependencies=[Depends(autorise)])
def brut(utilisateur: str, projet: str, chemin: str):
    p = _chemin(_projet(utilisateur, projet), chemin)
    if not p.is_file():
        raise HTTPException(404, "fichier introuvable : " + chemin)
    return FileResponse(str(p))


@app.post("/commande", dependencies=[Depends(autorise)])
def commande(b: Commande):
    outil = (b.outil or "").strip()
    args = [str(a) for a in (b.args or [])]
    if outil == "hyperframes":
        if not args or args[0] not in HF_SOUS_COMMANDES:
            raise HTTPException(400, "sous-commande hyperframes non autorisee. Autorisees : " + ", ".join(sorted(HF_SOUS_COMMANDES)))
        for a in args:
            if any(a == o or a.startswith(o + "=") for o in HF_OPTIONS_REFUSEES):
                raise HTTPException(400, "option refusee (envoi externe ou moteur force) : " + a)
        sous = args[0]
        if sous == "init":
            # init cree le dossier du projet : il tourne dans le dossier de l'utilisateur.
            if not ID_PROJET.match(b.projet or ""):
                raise HTTPException(400, "nom de projet invalide : minuscules, chiffres et tirets")
            cwd = _dossier_utilisateur(b.utilisateur)
            if (cwd / b.projet).exists():
                raise HTTPException(409, "le projet existe deja : " + b.projet)
            reste = _verifier_args([a for a in args[1:] if a != b.projet])
            cmd = ["hyperframes", "init", b.projet, "--non-interactive", "--skip-skills"] + \
                  [a for a in reste if a not in ("--non-interactive", "--skip-skills")]
            return _executer(cmd, cwd, 300)
        d = _projet(b.utilisateur, b.projet)
        reste = _verifier_args(args[1:], url_permise=(sous == "capture"))
        journal = None
        if sous == "render":
            n = len(list((d / "renders").glob("*.mp4"))) + 1 if (d / "renders").is_dir() else 1
            if not any(a in ("-o", "--output") or a.startswith(("-o=", "--output=")) for a in reste):
                reste += ["-o", "renders/" + b.projet + "-v" + str(n) + ".mp4"]
            journal = d / "renders" / (b.projet + "-v" + str(n) + ".log")
        return _executer(["hyperframes", sous] + reste, d, DELAIS.get(sous, 300), journal)
    if outil == "earshot":
        if not args or args[0] not in EARSHOT_SOUS_COMMANDES:
            raise HTTPException(400, "sous-commande earshot non autorisee. Autorisees : " + ", ".join(sorted(EARSHOT_SOUS_COMMANDES)))
        d = _projet(b.utilisateur, b.projet)
        return _executer(["earshot"] + _verifier_args(args), d, 900)
    if outil in ("ffprobe", "ffmpeg"):
        d = _projet(b.utilisateur, b.projet)
        reste = _verifier_args(args, protocoles=True)
        if outil == "ffmpeg":
            reste = ["-hide_banner", "-nostdin"] + [a for a in reste if a not in ("-hide_banner", "-nostdin")]
        return _executer([outil] + reste, d, 900)
    if outil == "openverse":
        d = _projet(b.utilisateur, b.projet)
        reste = [a for a in _verifier_args(args) if not a.startswith("--project")]
        return _executer(["python3", OPENVERSE] + reste + ["--project", "."], d, 300)
    raise HTTPException(400, "outil inconnu : " + outil + " (hyperframes, earshot, ffmpeg, ffprobe, openverse)")


@app.post("/voix", dependencies=[Depends(autorise)])
def voix(b: Voix):
    d = _projet(b.utilisateur, b.projet)
    p = _chemin(d, b.fichier)
    if p.suffix.lower() != ".wav":
        raise HTTPException(400, "le fichier de voix doit finir par .wav")
    if not (b.texte or "").strip():
        raise HTTPException(400, "le texte de la voix off est vide : rien a synthetiser, fournis un texte")
    def synthese(url, modele, voix):
        corps = json.dumps({"model": modele, "voice": voix, "input": b.texte, "response_format": "wav"}).encode()
        req = urllib.request.Request(url + "/v1/audio/speech", data=corps, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            return r.read()

    voix_utilisee = b.voix
    try:
        donnees = synthese(VOIX_URL, "neutts", b.voix)
    except Exception as e:
        if not VOIX_SECOURS_URL:
            raise HTTPException(502, "service de voix indisponible (" + type(e).__name__ + ") : utilise hyperframes tts "
                                     "(Kokoro, voix ff_siwis) en repli")
        # voix-fr absent : la voix francaise du service tts (le nom de voix de NeuTTS n'y existe pas -> estelle)
        try:
            donnees, voix_utilisee = synthese(VOIX_SECOURS_URL, "pocket-tts", "estelle"), "estelle (voix de secours)"
        except Exception as e2:
            raise HTTPException(502, "services de voix indisponibles (" + type(e).__name__ + ", " + type(e2).__name__
                                     + ") : utilise hyperframes tts (Kokoro, voix ff_siwis) en repli")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(donnees)
    sonde = _executer(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", b.fichier], d, 60)
    return {"fichier": b.fichier, "octets": len(donnees), "duree_s": sonde["sortie"].strip(), "voix": voix_utilisee}


@app.post("/images", dependencies=[Depends(autorise)])
def images(b: Images):
    d = _projet(b.utilisateur, b.projet)
    video = _chemin(d, b.video)
    if not video.is_file():
        raise HTTPException(404, "video introuvable : " + b.video)
    sonde = _executer(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", b.video], d, 60)
    try:
        duree = float(sonde["sortie"].strip())
    except ValueError:
        raise HTTPException(400, "duree illisible : " + sonde["erreurs"][:200])
    instants = [float(t) for t in (b.instants or [])][:8] or [round(duree * f, 2) for f in (0.1, 0.35, 0.6, 0.9)]
    sortie = []
    qa = d / ".qa"
    qa.mkdir(exist_ok=True)
    for t in instants:
        t = max(0.0, min(t, max(duree - 0.05, 0.0)))
        nom = ".qa/t" + ("%g" % t) + ".jpg"
        _executer(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", b.video, "-frames:v", "1",
                   "-vf", "scale=" + str(int(b.largeur)) + ":-2", nom], d, 60)
        f = d / nom
        if f.is_file():
            sortie.append({"instant_s": t, "fichier": nom})
    return {"video": b.video, "duree_s": duree, "images": sortie,
            "planche_base64": _planche(d, [d / i["fichier"] for i in sortie])}
