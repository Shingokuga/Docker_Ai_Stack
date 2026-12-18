#!/usr/bin/env python3
"""config-voix.py — aligne la config audio d'Open WebUI (transcription, voix) sur le .env / docker-compose.

Open WebUI range ces reglages en base apres le premier demarrage : changer une variable d'environnement ne
suffit plus. Ce script lit la config, remplace l'adresse STT par STT_URL (defaut http://stt:8000/v1) et la voix par TTS_URL /
TTS_MODEL / TTS_VOICE (defaut le service tts, voix estelle), puis ecrit si quelque chose differe. Lance a la fin de ./stack agents ; sans effet si deja a jour.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webui_common import connect, err, info, ok, read_env  # noqa: E402


def main():
    env = read_env()
    api, _ = connect(env)
    code, cfg = api.call("GET", "/api/v1/audio/config")
    if code != 200 or "stt" not in cfg:
        err("Config audio illisible (%s)" % code)
        return 1
    voulu_stt = env.get("STT_URL") or "http://stt:8000/v1"
    voulu_tts = {"OPENAI_API_BASE_URL": env.get("TTS_URL") or "http://tts:8000/v1",
                 "MODEL": env.get("TTS_MODEL") or "pocket-tts", "VOICE": env.get("TTS_VOICE") or "estelle"}
    stt, tts = cfg["stt"], cfg["tts"]
    changes = []
    # Modules : sans le module Voix (services stt et tts absents), la dictee et la lecture passent par le navigateur
    # (moteurs « web » d'Open WebUI) au lieu d'appeler des services qui n'existent pas.
    try:
        import modules as _modules
        voix = "voix" in _modules.modules_actifs()
    except (ImportError, OSError, ValueError):
        voix = True
    if not voix:
        for nom, bloc, moteur in (("transcription", stt, "web"), ("voix", tts, "")):
            if bloc.get("ENGINE") != moteur:
                bloc["ENGINE"] = moteur
                changes.append(nom + " -> navigateur (module Voix non installe)")
        voulu_stt, voulu_tts = stt.get("OPENAI_API_BASE_URL"), {}
    else:
        for nom, bloc in (("transcription", stt), ("voix", tts)):
            if bloc.get("ENGINE") != "openai":
                bloc["ENGINE"] = "openai"
                changes.append(nom + " -> service de la stack")
    if stt.get("OPENAI_API_BASE_URL") != voulu_stt:
        stt["OPENAI_API_BASE_URL"] = voulu_stt
        changes.append("transcription -> " + voulu_stt)
    for cle, val in voulu_tts.items():
        if tts.get(cle) != val:
            tts[cle] = val
            changes.append("voix %s -> %s" % (cle.lower(), val))
    if not changes:
        info("Voix : transcription et synthese deja alignees (%s, %s)" % (voulu_stt, voulu_tts.get("OPENAI_API_BASE_URL", "navigateur")))
        return 0
    code, rep = api.call("POST", "/api/v1/audio/config/update", cfg)
    if code != 200:
        err("Config audio refusee : %s %s" % (code, str(rep)[:150]))
        return 1
    ok("Voix : " + " ; ".join(changes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
