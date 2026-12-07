#!/usr/bin/env python3
"""cpu-voix.py — adapte les threads des services de voix (transcription, synthese, diarisation) a la machine.

    ./stack cpu                 affiche la machine, le budget et les valeurs ; complete les valeurs absentes de .env
    ./stack cpu 60              CPU_POURCENT_VOIX=60 puis recalcule TOUT
    ./stack cpu --recalculer    recalcule tout avec le pourcentage actuel (apres un changement de machine)

Un seul reglage : CPU_POURCENT_VOIX (defaut 75) = part des threads logiques de la machine que chaque service de voix
peut occuper pendant qu'il travaille. Ces services sont au repos l'essentiel du temps (ils ne calculent que pendant
une dictee, une lecture ou une transcription) : on peut leur donner beaucoup, sans les additionner.

Valeurs ecrites dans .env (calculees ici, sur l'hote : vrais coeurs physiques, vraie memoire) :
  STT_WORKERS x STT_THREADS   processus Parakeet en parallele x threads de chacun (stt). ~1,1 Go de RAM par processus :
                              au plus un quart de la RAM. Mesure (24 coeurs / 48 threads) : 8x5 = 20 min d'audio en 25 s.
  WHISPER_CPU_THREADS         Whisper (reprise des passages douteux, outils) : au plus le nombre de coeurs PHYSIQUES
                              (au-dela, CTranslate2 ralentit : 24 threads = 15 s, 36 = 21 s, 48 = 23 s mesures), max 24.
  TTS_INSTANCES, TTS_THREADS  syntheses simultanees (une copie du modele, ~0,5 Go chacune) x threads (2 suffisent).
  DIAR_THREADS                diarisation (pyannote), max 4.
Lance par install.sh (valeurs absentes seulement) et ./stack upgrade ; une valeur deja presente n'est jamais changee
sans --recalculer ou un nouveau pourcentage. Prise en compte : docker compose up -d stt tts whisper diarization.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = os.path.join(ROOT, ".env")
CLES = ["STT_WORKERS", "STT_THREADS", "WHISPER_CPU_THREADS", "TTS_INSTANCES", "TTS_THREADS", "DIAR_THREADS"]
POURCENT_DEFAUT = 75


def machine():
    logiques = os.cpu_count() or 2
    physiques = 0
    try:
        r = subprocess.run(["lscpu", "-p=core,socket"], capture_output=True, text=True, timeout=10)
        physiques = len({l for l in r.stdout.splitlines() if l and not l.startswith("#")})
    except (OSError, subprocess.SubprocessError):
        pass
    if not physiques:
        try:
            with open("/proc/cpuinfo", encoding="utf-8") as f:
                blocs = f.read().split("\n\n")
            paires = set()
            for b in blocs:
                coeur = re.search(r"core id\s*:\s*(\d+)", b)
                if coeur:
                    socle = re.search(r"physical id\s*:\s*(\d+)", b)
                    paires.add((socle.group(1) if socle else "0", coeur.group(1)))
            physiques = len(paires)
        except OSError:
            pass
    physiques = min(max(1, physiques or logiques // 2 or 1), logiques)
    ram_go = 8.0
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            ram_go = int(re.search(r"MemTotal:\s*(\d+)", f.read()).group(1)) / 1024 / 1024
    except (OSError, AttributeError):
        pass
    return logiques, physiques, ram_go


def calculer(logiques, physiques, ram_go, pourcent):
    budget = max(1, logiques * pourcent // 100)
    # stt : 5 threads par processus quand la machine le permet (meilleur compromis mesure), sinon moins ;
    # le nombre de processus est borne par la RAM (un quart, ~1,1 Go chacun) et par 12 (au-dela, aucun gain mesure).
    t0 = 5 if budget >= 10 else max(1, budget // 2)
    ram_max = max(1, int(ram_go * 0.25 / 1.1))
    workers = max(1, min(budget // t0, ram_max, 12))
    threads = max(1, min(5 if budget >= 10 else budget, budget // workers))
    return {
        "STT_WORKERS": workers,
        "STT_THREADS": threads,
        "WHISPER_CPU_THREADS": max(1, min(physiques, budget, 24)),
        "TTS_INSTANCES": max(1, min(4, budget // 6)),
        "TTS_THREADS": 2 if budget >= 2 else 1,
        "DIAR_THREADS": max(1, min(4, budget // 4)),
    }, budget


PROFIL_WHISPER_MIN_RAM = 24   # Go
PROFIL_WHISPER_MIN_THREADS = 12


def avec_whisper(logiques, ram_go):
    """Whisper (~3 Go, reprise des passages douteux) : seulement sur les machines assez grandes."""
    return ram_go >= PROFIL_WHISPER_MIN_RAM and logiques >= PROFIL_WHISPER_MIN_THREADS


def profils_voix(lignes, whisper):
    """COMPOSE_PROFILES : ajoute ou retire « whisper » ; kokoro n'est plus demarre par defaut (remplace par tts)."""
    courants = [p for p in (valeur(lignes, "COMPOSE_PROFILES") or "").split(",") if p]
    voulus = [p for p in courants if p != "whisper"] + (["whisper"] if whisper else [])
    return ",".join(voulus) if voulus != courants else None


def lire(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read().splitlines()


def valeur(lignes, cle):
    for l in lignes:
        if l.startswith(cle + "="):
            return l.split("=", 1)[1].strip()
    return None


def ecrire(lignes, valeurs):
    """Remplace sur place (ou ajoute en fin de fichier) ; le fichier garde ses droits (0600)."""
    restantes = dict(valeurs)
    sortie = []
    for l in lignes:
        cle = l.split("=", 1)[0] if "=" in l and not l.startswith("#") else None
        if cle in restantes:
            sortie.append("%s=%s" % (cle, restantes.pop(cle)))
        else:
            sortie.append(l)
    if restantes:
        sortie.append("# Threads des services de voix, calcules pour cette machine par ./stack cpu (scripts/cpu-voix.py)")
        sortie += ["%s=%s" % (k, v) for k, v in restantes.items()]
    with open(ENV, "r+", encoding="utf-8") as f:  # meme fichier (inode, droits) : pas de remplacement
        f.seek(0)
        f.write("\n".join(sortie) + "\n")
        f.truncate()


def main(args):
    if not os.path.isfile(ENV):
        print("❌ .env absent : lancez d'abord l'installation.", file=sys.stderr)
        return 1
    lignes = lire(ENV)
    recalculer = "--recalculer" in args
    nombres = [a for a in args if a.isdigit()]
    pourcent = valeur(lignes, "CPU_POURCENT_VOIX")
    if nombres:
        pourcent, recalculer = nombres[0], True
    try:
        pourcent = min(100, max(10, int(pourcent or POURCENT_DEFAUT)))
    except ValueError:
        pourcent = POURCENT_DEFAUT
    logiques, physiques, ram_go = machine()
    voulues, budget = calculer(logiques, physiques, ram_go, pourcent)
    a_ecrire = {"CPU_POURCENT_VOIX": pourcent} if valeur(lignes, "CPU_POURCENT_VOIX") != str(pourcent) else {}
    for k, v in voulues.items():
        actuelle = valeur(lignes, k)
        if actuelle is None or (recalculer and actuelle != str(v)):
            a_ecrire[k] = v
    # Whisper optionnel : decide une fois (cle absente) ou a chaque --recalculer
    if valeur(lignes, "VOIX_WHISPER") is None or recalculer:
        w = avec_whisper(logiques, ram_go)
        a_ecrire["VOIX_WHISPER"] = "oui" if w else "non"
        a_ecrire["STT_WHISPER_URL"] = "http://whisper:8000/v1" if w else ""
        nouveaux = profils_voix(lignes, w)
        if nouveaux is not None:
            a_ecrire["COMPOSE_PROFILES"] = nouveaux
    if a_ecrire:
        ecrire(lignes, a_ecrire)
    lignes = lire(ENV)
    print("Machine : %d threads logiques, %d coeurs physiques, %.0f Go de RAM" % (logiques, physiques, ram_go))
    print("Budget voix : %d%% des threads = %d threads par service quand il travaille" % (pourcent, budget))
    print("  %-20s %s (Whisper : %s ; >= %d Go de RAM et %d threads)" % ("VOIX_WHISPER", valeur(lignes, "VOIX_WHISPER"),
          "demarre" if valeur(lignes, "VOIX_WHISPER") == "oui" else "non demarre", PROFIL_WHISPER_MIN_RAM, PROFIL_WHISPER_MIN_THREADS))
    for k in CLES:
        v = valeur(lignes, k)
        note = "" if v == str(voulues[k]) else "  (valeur conservee ; calcul : %s, --recalculer pour l'appliquer)" % voulues[k]
        print("  %-20s %s%s" % (k, v, note))
    if a_ecrire:
        print("✅ .env mis a jour (%s). Prise en compte : docker compose up -d stt tts whisper diarization"
              % ", ".join(sorted(a_ecrire)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
