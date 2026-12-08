"""Processus de synthese : une copie du modele Pocket TTS, un processus par instance (le GIL empeche les copies d'un
meme processus d'aller de pair : 4 instances en threads ~ 2x, en processus ~ 4x).

Protocole (tube duplex avec server.py) : le serveur envoie ("dire", voix, texte) ou ("stop",) ; le worker repond
« ("pret",) » une fois charge, puis des blocs int16 (bytes) et None en fin de synthese, ou ("erreur", message).
"""
import threading


def boucle(conn, langue, threads, voix_defaut):
    try:
        import numpy as np
        import torch
        torch.set_num_threads(threads)
        from pocket_tts import TTSModel
        modele = TTSModel.load_model(language=langue)
        # Sans HF_TOKEN (jamais fourni a ce service) le depot protege est inaccessible : la bibliotheque prend
        # alors les poids du depot sans clonage (has_voice_cloning = False). On refuse tout autre cas.
        if getattr(modele, "has_voice_cloning", True):
            raise RuntimeError("poids avec clonage charges (un HF_TOKEN est-il present ?) : refuse")
        voix = {}

        def etat(nom):
            if nom not in voix:
                voix[nom] = modele.get_state_for_audio_prompt(nom)
            return voix[nom]

        list(modele.generate_audio_stream(etat(voix_defaut), "Bonjour."))  # prechauffage
        conn.send(("pret",))
    except Exception as e:  # noqa: BLE001
        conn.send(("erreur", str(e)[:300]))
        return
    while True:
        try:
            msg = conn.recv()
        except (EOFError, OSError):
            return
        if msg[0] != "dire":  # « stop » arrive apres la fin de la synthese : ignore
            continue
        arret = threading.Event()
        try:
            for c in modele.generate_audio_stream(etat(msg[1]), msg[2], stop=arret):
                a = c.detach().cpu().numpy().reshape(-1) if hasattr(c, "detach") else np.asarray(c).reshape(-1)
                conn.send((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())
                if conn.poll():  # le serveur demande l'arret (client parti)
                    conn.recv()
                    arret.set()
                    break
        except Exception as e:  # noqa: BLE001
            conn.send(("erreur", str(e)[:300]))
            continue
        conn.send(None)
