# Pipeline de conversation vocale — STT + LLM + TTS Pocket TTS en streaming

> **Document destiné à un agent IA implémenteur.** Objectif : créer le service de
> **conversation vocale temps réel** de la stack (micro → voix de l'agent), en cascade
> STT → LLM → TTS, avec streaming bout-en-bout. Le pipeline STT hors-ligne (fichiers)
> est décrit dans `docs/PIPELINE-STT.md` ; celui-ci réutilise ses modèles pour la
> transcription temps réel. Recherches validées décembre 2026. Ne pas improviser
> d'autres modèles sans replacement mesuré.

---

## 1. Mission

Créer un service **`conversation-vocale/`** (FastAPI + WebSocket, comme `voix-fr/`) qui :

1. Écoute le micro du client (WebSocket), détecte la fin de tour (VAD + silence).
2. Transcrit via **STT temps réel** (Parakeet Ultra ou faster-whisper, cf. PIPELINE-STT.md).
3. Envoie la transcription au **LLM de la stack** (endpoint OpenAI-compatible existant, ~100 tokens/s).
4. Synthétise la réponse via **Pocket TTS français**, en streaming par clauses.
5. Rend la première parole en **< 1 s** après la fin du tour utilisateur (cible), gère le **barge-in** (l'utilisateur interrompt l'agent en parlant).

**Pocket TTS ne fait PAS de LLM.** C'est un modèle texte→audio pur. Le LLM reste le
modèle existant de la stack (vLLM/litellm/ollama). Ne jamais chercher à « faire thinking »
dans le TTS.

```
┌─────────── client (navigateur / app) ───────────┐
│  micro ──► WebSocket binaire (PCM 16 kHz)        │
│  haut-parleur ◄── WebSocket (PCM 24 kHz, frames) │
└──────────────┬───────────────────────▲──────────┘
               ▼                       │
   [1] VAD endpointing (Silero)        │
       silence ≥ 400 ms = fin de tour  │
               │                       │
               ▼                       │
   [2] STT — Parakeet Ultra int8       │
       (sherpa-onnx, déjà prévu        │
        dans PIPELINE-STT.md)          │
               │ texte                  │
               ▼                       │
   [3] LLM stack — endpoint OpenAI     │
       compatible, stream=true         │
       (~100 tok/s)                    │
               │ tokens                │
               ▼                       │
   [4] Chunker : découpe aux CLAUSES   │
       (virgules, points), ≥ 3 mots     │
               │ texte partiel          │
               ▼                       │
   [5] TTS — Pocket TTS french_24l     │
       streaming, frames ~80 ms        │
               │ PCM 24 kHz            │
               └───────────────────────┘
```

Règle d'or du streaming : **rien n'attend la fin**. Le LLM n'attend pas la fin de sa
réponse, le chunker n'attend pas la fin du flux LLM, le TTS n'attend pas la fin du
texte. Chaque étage pousse dès qu'il a quelque phrase.

---

## 2. Modèles à télécharger

| Rôle | Dépôt / lien | Taille | Licence |
|---|---|---|---|
| **TTS principal** | <https://huggingface.co/kyutai/pocket-tts> (poids **gated** : formulaire HF + acceptation, même mécanisme que `HF_TOKEN` déjà utilisé par `diarization/`) | ~400 Mo | CC BY 4.0 (poids), MIT (code) |
| TTS sans clonage (si on n'a pas besoin de cloner) | <https://huggingface.co/kyutai/pocket-tts-without-voice-cloning> (non gated) | ~400 Mo | MIT |
| Voix FR préréglée `estelle` + catalogue | <https://huggingface.co/kyutai/tts-voices> | quelques Mo par voix | license par voix (voir dépôt) |
| Code / CLI / serveur | <https://github.com/kyutai-labs/pocket-tts> · rapport technique : <https://kyutai.org/pocket-tts-technical-report/> | — | MIT |
| STT temps réel | voir `docs/PIPELINE-STT.md` §2 (Parakeet Ultra int8, csukuangfj) | ~650 Mo | CC-BY-4.0 |
| VAD | `silero_vad.onnx` — voir PIPELINE-STT.md §2 | ~2 Mo | MIT |
| LLM | **existant dans la stack** — endpoint OpenAI-compatible du `.env` (variable du stack, ex. `DECISION_MODEL` / endpoint litellm) | — | — |

### Commandes

```bash
# Poids Pocket TTS (gated : HF_TOKEN + acceptance du formulaire une fois)
hf download kyutai/pocket-tts --local-dir data/models/pocket-tts

# Catalogue de voix (estelle = voix française fournie)
hf download kyutai/tts-voices --local-dir data/models/tts-voices

# ou sans clonage du tout (poids non gated, licence MIT) :
hf download kyutai/pocket-tts-without-voice-cloning --local-dir data/models/pocket-tts
```

### Dépendances Python

```
pocket-tts          # pip install pocket-tts (Python 3.10–3.14, PyTorch ≥ 2.5, version CPU suffit)
sherpa-onnx         # STT (déjà requis par PIPELINE-STT.md)
fastapi, uvicorn    # WebSocket
```

Option de secours si Pocket TTS bloque (licence gated refusée, etc.) : **Phonon 40M-fr**
(<https://huggingface.co/gradium/phonon-40m-fr>, CC BY-NC 4.0 — **non commercial**,
TTFA 30–100 ms) ou **Kokoro** avec la voix `ff_siwis` (Apache 2.0, français médiocre).
Ne pas utiliser de modèle EN avec une voix FR : le checkpoint décide des phonèmes, pas
la voix (« comment puis-je vous aider » lu en phonèmes anglais = test échoué, micdrop 10/2026).

---

## 3. Contraintes POCKET TTS (à ne pas violer)

1. **Langue** : démarrer avec `--language french` (variante rapide) ; pour la qualité,
   `french_24l` (24 couches, plus lent mais toujours < 1× realtime sur un cœur — mesuré
   2,97× realtime sur Ryzen 12 cœurs en mono-thread, 6× annoncé sur M4).
2. **Sortie 24 kHz mono** — ne pas rataher vers 16 kHz pour la lecture (le 16 kHz est
   pour le micro/STT, pas pour la voix de l'agent).
3. **Streaming natif** : le serveur `pocket-tts serve` sort du PCM par frames (~80 ms).
   TTFA annoncé ~200 ms modèle chargé. Toujours préchauffer le modèle au démarrage
   (chargement ~13 s sinon, comme NeuTTS dans `voix-fr`).
4. **Pas d'insertion de silence par le texte** : limitation documentée. Pour marquer
   une pause, couper le texte en deux requêtes et insérer du silence côté client, ou
   utiliser la ponctuation comme le modèle la gère.
5. **Clonage** : la qualité de l'échantillon est reproduite telle quelle (bruit
   inclus) — nettoyer/cleaner l'échantillon avant clonage (5 s suffisent, 3–15 s idéal,
   mono, parole continue). La licence interdit le clonage **sans consentement explicite
   et légal** : n'exposer le clonage qu'à l'opérateur de la stack, jamais via l'API
   publique du service.
6. **Licence** : CC BY 4.0 = attribution Kyutai requise (prévoir la mention dans
   `docs/LICENCES.md` comme fait pour NeuTTS).    consignes d'usages interdits jointes
   (pas de deepfake, pas de désinformation).
7. **Linux** : pas de problème d'encodage (le bug `UnicodeDecodeError`/cp1252 ne vise
   que Windows). Sur cette stack (Linux/Docker) : rien à faire.

---

## 4. Implémentation du streaming en cascade

### 4.1 Endpointing (fin de tour)

- Silero VAD sur le flux micro (déjà prévu côté STT).
- Fin de tour = **VAD off + 400 ms de silence** (paramètre `CONV_SILENCE_MS`, défaut 400).
- Pendant que l'utilisateur parle : **préfill spéculatif du LLM possible** (optionnel,
  avancement : envoyer au LLM le début de transcription dès que le VAD repasse on/off
  partiel) — à Activer seulement si le budget de latence le justifie.

### 4.2 Chunking par clauses (le levier n°1 de latence)

Mesuré (data-agent-voice, 09/2026) : découper à la **première clause** plutôt qu'à la
phrase divise le TTFA par ~2 (500–750 ms → 206–258 ms sur Kokoro ; même effet avec
Pocket TTS).

```python
def clause_chunks(stream_tokens):
    buf, words = "", 0
    for tok in stream_tokens:                 # tokens du LLM au fil de l'eau
        buf += tok
        words += 1 if tok.strip() else 0
        # coupe à ponctuation forte, mais jamais avant 3 mots
        if words >= 3 and any(p in buf[-2:] for p in ",;:!.?"):
            yield buf.strip(); buf, words = "", 0
    if buf.strip():
        yield buf.strip()
```

- Minimum 3 mots par clause (éviter « Non. » isolé qui hache la prosodie).
- Les ponctuations fortes (`.` `!` `?`) coupent même sous 3 mots si le buffer dépasse
  ~12 mots (anti-bloquant sur phrases sans virgules).

### 4.3 Barge-in (interruption)

- Le VAD client détecte que l'utilisateur **repasse à la parole pendant que l'agent
  parle** → le service envoie un signal `{"event": "barge_in"}` :
  1. vider la file TTS (tuer le synthé en cours, vider le buffer WebSocket),
  2. annuler la génération LLM en cours (annuler la requête stream),
  3. réinitialiser l'état de conversation (le texte déjà prononcé est conservé dans
     l'historique comme « agent a dit … »).
- Sans barge-in, la conversation est unusable en pratique.

### 4.4 Phrases fixes pré-rendues (option, gain 0 ms)

Les acquiescements et formules fixes (« Bien sûr », « Un instant », reformulations de
refus) sont connus d'avance : les pré-rendre en WAV au démarrage (0 ms de latence,
garanti verbatim) et les jouer depuis le cache avant même la première clause du LLM.
Pattern déjà utilisé dans data-agent-voice (`DAV_PRERENDERED_ACK`).

### 4.5 Concurrence (48 threads)

- Pocket TTS : ~2 cœurs par flux, RTFx 3–6 → **8 à 12 conversations simultanées** sur
  cette machine (config `CONV_MAX_SESSIONS`, défaut 8). Chaque session = un worker TTS
  (process ou thread) ; les poids sont chargés une fois par worker.
- STT temps réel : 1 worker Parakeet par conversation active suffit (chunks courts).
- Ne pas mettre `num_threads` au maximum : un flux TTS par cœur physiques suffit, le
  reste va au LLM (qui est déjà servi par vLLM sur GPU dans la stack).

---

## 5. Contrat API du service

S'inspirer de `voix-fr/serveur.py` (FastAPI, `/health`, volume cache `HF_HOME`).

```
GET  /health                        -> loading | ready | error (motif)

POST /v1/audio/speech               (compatibilité voix-fr existante, NON streaming)
     {model, input, voice, response_format}
     -> PCM/WAV (le client attend tout le fichier ; usage batch only)

WS   /ws/conversation               (endpoint principal, binaire + JSON)
     client → serveur :
       {"type": "audio", "data": <PCM 16 kHz mono, frames>}      # flux micro continu
       {"type": "start"} / {"type": "stop"}                      # début/fin de session
       {"type": "interrupt"}                                     # barge-in client
     serveur → client :
       {"type": "transcript", "text": "...", "final": true}      # STT (feedback)
       {"type": "llm_token", "text": "..."}                      # optionnel (debug)
       {"type": "audio", "data": <PCM 24 kHz mono, frames>}      # voix de l'agent
       {"type": "barge_in"}                                      # agent stoppé par l'utilisateur
       {"type": "turn_end", "user_text": "...", "agent_text": "..."}
```

- Frames audio : 80 ms (1920 samples à 24 kHz) pour coller au cadencement natif de
  Pocket TTS ; le client les buffer (~200 ms) puis joue en continu.
- Historique de conversation : conservé côté serveur par `session_id` (la boucle
  STT→LLM doit réinjecter l'historique au LLM à chaque tour).

---

## 6. Tests de recette (à exécuter à la livraison)

1. **Latence perçue** : du silence final (fin de tour) à la première parole audible,
   mesurée côté client (onset detector RMS > 0,01, cf. Coval) : **p50 < 1 s, p95 < 1,5 s**
   sur 20 tours. Logger chaque tour (transcript, ttfa_ms, tokens LLM).
2. **Prononciation FR** (les cas qui cassent en premier — micdrop 10/2026) :
   - liaison : « comment puis-je vous aider aujourd'hui ? »
   - date+heure : « 12 mars à 14 h 30 »
   - prix : « 71,50 € » · nombre BE/FR : « 71 » → soixante-et-onze
   - numéro FR en paires : « 06 12 34 56 78 »
   - mot anglais dans phrase FR : « ouvrez le fichier README.md »
   Vérification automatique : round-trip Whisper (transcrire la voix de l'agent,
   comparer au texte émis, WER < 5 % sur ces phrases).
3. **Barge-in** : parler pendant que l'agent parle → l'audio coupe en < 300 ms, le
   LLM est annulé (pas de tokens fantômes dans les logs), l'historique garde la phrase
   interrompue.
4. **Concurrency** : 8 sessions simultanées qui parlent tour à tour → aucune session
   ne dépasse RTFx 1 (pas de décalage audio croissant).
5. **Redémarrage** : `/health` passe `loading` → `ready` ; le poids gated se recharge
   depuis le cache sans nouveau formulaire.

---

## 7. Interdits

- ❌ Attendre la réponse LLM complète avant le premier appel TTS (tue la latence).
- ❌ Chunker par phrases entières au lieu des clauses.
- ❌ Utiliser un modèle TTS anglais (Phonon 31M, Kokoro EN, Chatterbox…) avec du texte
  ou une voix FR : phonèmes anglais garantis.
- ❌ HTTP requête/réponse pour la conversation (le WS est obligatoire ; HTTP attend la
  phrase complète — mesuré : TTFA multiplié par le length de la réponse).
- ❌ Exposer le clonage de voix sans contrôle de consentement (licence Pocket TTS).
- ❌ Omettre l'attribution Kyutai (CC BY 4.0) dans `docs/LICENCES.md`.
- ❌ Appel cloud : STT, LLM et TTS restent 100 % locaux (RGPD, cf. docs/RGPD.md).

---

## 8. Références (traçabilité)

- Pocket TTS (repo, licence, variantes `french_24l`, limites) : <https://github.com/kyutai-labs/pocket-tts>
- Poids gated : <https://huggingface.co/kyutai/pocket-tts> · sans clonage : <https://huggingface.co/kyutai/pocket-tts-without-voice-cloning> · voix : <https://huggingface.co/kyutai/tts-voices>
- Rapport technique Kyutai (WER 1,84 % LibriSpeech, 6× realtime M4, 2 cœurs) : <https://kyutai.org/pocket-tts-technical-report/>
- Benchmark latence TTS open source (VART/FTTS, NeuTTS vs Kokoro vs Piper…) : <https://picovoice.ai/docs/benchmark/tts/>
- TTS latency boards (TTFA, leading silence = 25 % du TTFA) : <https://www.coval.ai/blog/time-to-first-audio-ttfa-benchmark/> · <https://benchmarks.coval.ai/tts>
- Bench CPU (tts-bench, Ryzen 9950X3D) : <https://5uck1ess.github.io/tts-bench/speed.html>
- Chunking par clauses + phrases pré-rendues (mesures M4 Max) : <https://calvinchengx.github.io/data-agent-voice/docs/08-voice-models/>
- Pièges FR ( Phonon vs modèle EN, normalisation nombres/dates) : <https://micdrop.dev/blog/french-text-to-speech-voice-agent>
- Alternative non commerciale la plus rapide : <https://huggingface.co/gradium/phonon-40m-fr> (CC BY-NC 4.0)
- TTS conversation-native (anglais, à tester si le FR cloné Vui tient) : <https://huggingface.co/fluxions/vui>
- STT du pipeline : `docs/PIPELINE-STT.md` (même dépôt)