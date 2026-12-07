# Pipeline STT haute précision — Parakeet Ultra + Whisper fallback + correction LLM

> **Document destiné à un agent IA implémenteur.** Objectif : créer un service de
> transcription (STT) CPU-only, rapide ET précis, intégré à la stack universelle.
> Suivre ce document à la lettre : les choix de modèles, les liens et les pièges
> listés ont été validés par recherche (décembre 2026). Ne pas improviser d'autres
> modèles sans replacement mesuré.

---

## 1. Mission

Créer un service **`stt/`** (FastAPI, comme `voix-fr/` et `diarization/`) qui :

1. Transcrit des fichiers audio (réunions de plusieurs heures, messages vocaux) en français et 25 langues européennes.
2. Atteint un **débit agrégé > 100× realtime** sur la machine hôte (48 threads CPU, pas de GPU pour ce service).
3. Garde une **haute précision derrière** : vocabulaire technique, termes métier, audio bruité.
4. Réutilise le service `diarization/` existant (pyannote 3.1) pour le « qui parle quand ».

Philosophie du pipeline : **« Parakeet la vitesse, Whisper la sécurité, le LLM la précision lexicale. »**

```
Upload audio
   │
   ▼
[1] Normalisation ffmpeg ──► WAV 16 kHz mono + normalisation de gain
   │
   ▼
[2] VAD Silero ──► segments de parole ≤ 20 s (découpés AUX SILENCES, jamais en fenêtre fixe)
   │
   ├──────────────► [3] Diarisation (service existant diarization/) ──►SpeakerTurns
   │
   ▼
[4] PASS 1 — Parakeet Ultra int8 (sherpa-onnx), N workers parallèles
   │
   ▼
[5] Tri de confiance par segment (heuristiques, §6)
   │
   ├── segments douteux (~5–15 %) ──► [6] PASS 2 — faster-whisper large-v3-turbo int8 (batché, initial_prompt = glossaire)
   │
   ▼
[7] Correction lexicale LLM local (glossaire + contexte) ──► texte final
   │
   ▼
[8] Assemblage : texte + horodatages + locuteurs ──► JSON + SRT
```

---

## 2. Modèles à télécharger

Télécharger dans le volume cache existant (`data/models` monté en `/models` dans les services, ou `HF_HOME` comme `voix-fr`). Licences et liens vérifiés le 2026-12-07.

| Rôle | Dépôt / lien | Taille | Licence |
|---|---|---|---|
| **ASR passe 1** (principal) | <https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-ultra-int8> | ~650 Mo | CC-BY-4.0 |
| ASR passe 1 — variante v3 (secours si Ultra KO) | <https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8> | ~670 Mo | CC-BY-4.0 |
| **ASR passe 2** (fallback précision) | <https://huggingface.co/Systran/faster-whisper-large-v3-turbo> | ~1,6 Go | MIT |
| VAD (Silero ONNX) | <https://github.com/snakers4/silero-vad/blob/master/src/silero_vad/data/silero_vad.onnx> | ~2 Mo | MIT |
| Diarisation | **déjà en place** : `pyannote/speaker-diarization-3.1` via le service `diarization/` (HF_TOKEN requis une fois) | — | gated |
| Correction lexicale | **LLM local déjà dans la stack** (endpoint litellm/ollama/vLLM existant, variable `.env` du stack) | — | — |

### Commandes de téléchargement

```bash
# Passe 1 : Parakeet Ultra int8 pour sherpa-onnx (encoder/decoder/joiner .int8.onnx + tokens.txt)
hf download csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-ultra-int8 \
  --local-dir data/models/parakeet-ultra-int8

# Secours : Parakeet v3 int8 (même layout, au cas où)
hf download csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8 \
  --local-dir data/models/parakeet-v3-int8

# Passe 2 : faster-whisper télécharge le modèle tout seul au premier run
# (repo Systran/faster-whisper-large-v3-turbo, cache HF_HOME) — rien à faire.
```

Archive tarball équivalente si `hf` n'est pas installé :
<https://github.com/k2-fsa/sherpa-onnx/releases> → `sherpa-onnx-nemo-parakeet-tdt-0.6b-ultra-int8.tar.bz2`.

### Dépendances Python du service

```
sherpa-onnx        # runtime ONNX du passe 1 (pip install sherpa-onnx)
faster-whisper     # passe 2 (CTranslate2, int8)
soundfile, numpy   # I/O audio
fastapi, uvicorn   # API (comme voix-fr)
```

Optionnel (audio très bruité, à ne pas activer par défaut) :
<https://huggingface.co/gagni/granite-speech-5.0-470m-turboctc-onnx> (IBM, int8, RTFx ~36, WER FR ~7,2 %) — troisième avis de vote en cas de doute.

---

## 3. Contraintes PARAKEET (à ne pas violer)

Source : carte du modèle csukuangfj + benchmarks marmalade-stt-android.

1. **Jamais de clip entier > ~20 s.** Un clip de 184 s décodé d'un bloc monté à 37,65 % WER ; découpé aux silences en chunks de 15 s : 9,54 %. Le découpe VAD est **obligatoire**, pas une optimisation.
2. **Ajouter 0,3 s de silence à la fin de chaque chunk** avant décodage, sinon le dernier mot peut être coupé (en allemand ça déraillait en anglais ; le français aussi peut en suffer).
3. **Normaliser le gain en entrée** : le frontend sherpa-onnx a un bug sur l'audio très faible (<https://github.com/k2-fsa/sherpa-onnx/issues/4024>). Faire `ffmpeg -af loudnorm` ou au minimum un peak normalization.
4. **Pas de détection de langue fiable** : Parakeet transcrit sans dire quelle langue il a entendue. Pour un signal « langue », utiliser le passage Whisper ou un LID à part.
5. Entrée attendue : **16 kHz mono float32**, pas de stéréo.

Extrait d'inférence de référence (API sherpa-onnx) :

```python
import sherpa_onnx, soundfile as sf

recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
    encoder="data/models/parakeet-ultra-int8/encoder.int8.onnx",
    decoder="data/models/parakeet-ultra-int8/decoder.int8.onnx",
    joiner="data/models/parakeet-ultra-int8/joiner.int8.onnx",
    tokens="data/models/parakeet-ultra-int8/tokens.txt",
    model_type="nemo_transducer",
    num_threads=4,          # voir §5 : peu de threads par worker !
)
audio, sr = sf.read("chunk.wav", dtype="float32", always_2d=True)
stream = recognizer.create_stream()
stream.accept_waveform(16000, audio[:, 0])
recognizer.decode_stream(stream)
print(stream.result.text)
```

---

## 4. Contraintes FASTER-WHISPER (passe 2)

1. `WhisperModel("large-v3-turbo", device="cpu", compute_type="int8", cpu_threads=…, num_workers=…)`.
2. **Batching** : utiliser `BatchedInferencePipeline` avec `batch_size=16` pour le débit (c'est 3–4× plus rapide que le décodage séquentiel sur CPU).
3. `initial_prompt` : injecter le **glossaire technique** (~224 tokens max). Whisper conditionne le décodage dessus et orthographie mieux `kubectl`, `Docker_stack`, etc. Attention : le prompt peut provoquer des hallucinations sur les silences — ne l'utiliser QUE sur les segments déjà identifiés comme contenant de la parole (passage VAD).
4. `vad_filter=True` déjà fait en amont : passer `vad_filter=False` au modèle pour ne pas double-travailler.
5. Threads : voir §5. Ne **jamais** mettre `cpu_threads=48`.

---

## 5. Parallélisation sur 48 threads (crucial)

Le threading intra-transcription **sature vers 4–8 threads** (modèles memory-bound ; confirmé ggml-org/whisper.cpp#200, #3194 et docs CTranslate2). La stratégie gagnante est le **parallélisme horizontal** :

- **Passe 1 (sherpa-onnx)** : un recognizer par processus, `num_threads=4`, **8 à 12 workers** en parallèle (via `multiprocessing` ou `concurrent.futures.ProcessPoolExecutor`). Chunks répartis en file d'attente (work queue) entre workers.
- **Passe 2 (faster-whisper)** : `num_workers=8`, `cpu_threads=4` (règle CTranslate2 : `inter_threads × intra_threads ≤ cœurs physiques` ; ici 24 cœurs physiques max ⇒ 8×4=32 OK, 12×4=48 à la limite).
- **Diarisation** : service existant, `DIAR_THREADS=4` — le laisser tourner en parallèle des passes ASR (cœurs différents).
- Budget cible : passe 1 ≈ 24–32 threads, passe 2 ≈ 32 threads pics, diarisation 4 threads. Le total ne doit pas écraser la machine (le LLM de correction tourne pendant ce temps).

Règle simple à implémenter : `N_WORKERS = nb_cores_physiques / threads_par_worker`, configurable via `.env` (`STT_WORKERS=8`, `STT_THREADS_PER_WORKER=4`).

---

## 6. Tri de confiance (quand relancer en passe 2)

Parakeet TDT en greedy ne fournit pas de logprobs fiables via sherpa-onnx. Utiliser ces heuristiques, un segment part en passe 2 si **une seule** est vraie :

| Signal | Seuil | Signification |
|---|---|---|
| Débit de mots | > 4 mots/s ou < 1 mot/s sur un segment > 2 s | découpe ratée ou hallucination |
| Boucle de décodeur | n-gramme (n≤4) répété ≥ 3 fois consécutivement | loop classique des transducers |
| Segment vide | VAD actif sur le chunk mais sortie vide | mot avalé |
| Glossaire mal appairé | terme du glossaire détecté phonétiquement mais orthographié différemment (ex. « kube ctl », « doôcker ») | jargon mal transcrit |
| Code-switching | ≥ 3 mots anglais dans un segment attendu FR | Whisper gère mieux les mixtes |
| Durée anormale | segment 0,3–1 s isolé après découpe | onset coupé |

Objectif : **< 15 % des segments en passe 2**. Au-delà, le seuillage est trop sévère (ou le chunking est mauvais).

---

## 7. Correction lexicale par LLM (passe 3)

- Endpoint : réutiliser le LLM local de la stack (litellm/ollama — variable d'env du stack, ex. `DECISION_MODEL` / endpoint OpenAI-compatible existant). **Aucun appel cloud.**
- Prompt système : *« Tu corriges la transcription d'une réunion. Remplace uniquement les termes techniques mal transcrits en te basant sur le glossaire ci-dessous et sur le contexte. Ne reformule rien d'autre, ne résume pas, ne traduis pas. »
- Glossaire : fichier `stt/glossaire.txt`, une entrée par ligne, maintenu par l'utilisateur. Charger les 100–200 entrées les plus pertinentes par segment (matching TF-IDF simple suffit) pour tenir dans le contexte.
- Traité par chunks de ~2000 caractères pour rester rapide.
- Coût : texte pur, donc négligeable à côté de l'ASR. C'est ce passage qui « sauve » le jargon (`kubectl`→« QBTL » corrigé).

---

## 8. API du service (contrat)

S'inspirer de `voix-fr/serveur.py` et `diarization/server.py` (mêmes conventions : FastAPI, `/health` avec états `loading`/`ready`/`error`, volume cache).

```
POST /v1/audio/transcriptions        multipart : file, [glossaire=oui/non], [diarisation=oui/non]
  -> {"text": "...", "language": "fr",
      "segments": [{"start": 0.0, "end": 3.2, "speaker": "SPEAKER_00", "text": "...", "pass": 1|2, "confidence": 0.0-1.0}],
      "srt": "..."}
GET  /health                         -> loading | ready | error (motif)
```

- Fichiers ≤ 2 Go acceptés (2 h d'audio 16 kHz mono ≈ 460 Mo en WAV).
- Job asynchrone recommandé pour > 10 min d'audio : `POST /v1/audio/transcriptions` renvoie `{"job_id": ...}`, puis `GET /v1/audio/transcriptions/{job_id}`.
- Modèle Parakeet Ultra chargé UNE fois par worker au démarrage (préchauffement au startup, comme `voix-fr`).

---

## 9. Cas d'usage de référence (à tester à la livraison)

1. **Réunion 2 h** (plusieurs locuteurs, FR) : durée totale < 10 min sur la machine 48 threads ; sortie SRT horodatée avec locuteurs ; zéro segment vide.
2. **Vocal technique 30 s** « déploie le kube ctl sur le doecker stack… » : après correction LLM, sortie = « déploie le kubectl sur le Docker stack… » (ou terme exact du glossaire).
3. **Audio bruité** (conférence avec ventilateur) : le segment doit automatiquement passer en passe 2 (signal « débit de mots » ou « boucle ») et le WER doit chuter vs passe 1 seule.
4. **Chunking** : vérifier qu'aucun chunk envoyé à Parakeet ne dépasse 20 s et que chacun porte 0,3 s de silence terminal.

---

## 10. Interdits (erreurs déjà observées ailleurs)

- ❌ `-t 48` / `cpu_threads=48` / `num_threads=48` sur un seul job : plus LENT qu'à 8 threads.
- ❌ Découpe en fenêtres fixes de 30 s : couper aux silences (VAD) uniquement.
- ❌ Passer un clip long entier à Parakeet.
- ❌ `initial_prompt` Whisper sur du silence (hallucinations).
- ❌ Export sherpa-onnx int8 de Qwen3-ASR : WER FR dégradé à 14 % (vs 4,6 % en bf16 PyTorch) — ne pas l'utiliser.
- ❌ Vosk / Moonshine : obsolètes (WER 2×–4× Whisper).
- ❌ Appel cloud pour la correction lexicale : tout doit rester local.

---

## 11. Références (traçabilité)

- Package sherpa-onnx Parakeet Ultra (contrat, limites, évaluation FLEURS) : <https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-ultra-int8>
- Modèle d'origine : <https://huggingface.co/moondream/parakeet-ultra> · base NVIDIA : <https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3>
- Benchmarks threading whisper.cpp : <https://github.com/ggml-org/whisper.cpp/issues/200> · <https://github.com/ggml-org/whisper.cpp/issues/3194>
- Docs parallélisation CTranslate2 : <https://opennmt.net/CTranslate2/parallel.html> · <https://opennmt.net/CTranslate2/performance.html>
- Benchmarks WER FR multilingue (TypeWhisper, OpenCaptions, Handy) : <https://docs.opencaptions.app/project/speech-model-benchmarks/> · <https://models.handy.computer/languages/fr/>
- Pièges Parakeet (découpe, padding, boucles) : <https://github.com/maxwhipw/marmalade-stt-android/blob/main/docs/benchmarks/2026-09-host-wer.md>