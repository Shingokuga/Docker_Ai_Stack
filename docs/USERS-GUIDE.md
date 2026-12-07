# Guide utilisateur

## Accès et certificat

Chaque service est accessible en HTTPS sur un sous-domaine de `<hôte>.<BASE_DOMAIN>` (BASE_DOMAIN est défini dans le fichier `.env`, valeur par défaut `local`). Caddy utilise un certificat TLS interne auto-signé.

Pour installer le certificat racine dans votre navigateur :

```
http://certificat.<BASE_DOMAIN>/root.crt
```

Si vous n'utilisez pas DNS, ajoutez une entrée dans le fichier `hosts` de votre poste. Cette étape est conseillée en fin d'installation.

Sans adresse publique (internes au réseau Docker uniquement) : stt, tts, whisper, kokoro, searxng, ollama, qdrant.

## Open WebUI

**Adresse** : `https://chat-ai.<BASE_DOMAIN>`

Chat IA avec LLM local, recherche web et outils MCP.

**Connexion** : compte admin créé au premier démarrage. Les credentials sont les valeurs de `WEBUI_ADMIN_EMAIL` et `WEBUI_ADMIN_PASSWORD` dans `.env`.

**Fonctionnalités configurées** :

- **Voix** : dictée et transcription par le service `stt` (Parakeet ; un vocal de 30 s en 1 à 2 s), lecture à voix haute par le service `tts` (Pocket TTS, voix française `estelle`). Bouton ✨ à gauche du micro : remet au propre un texte dicté.
- **Recherche web** : activée, moteur SearXNG.
- **RAG** : embeddings `bge-m3` (multilingue, 1024 dims) via LiteLLM, base vectorielle Qdrant, reranker `bge-reranker-v2-m3` (recherche hybride BM25 + vectorielle, puis rescoring).
- **Outils MCP** : Obscura (navigateur) ; Context7 (documentation technique, uniquement si `CONTEXT7_API_KEY` est renseignée dans `.env`). La configuration et l'utilisation des outils MCP sont détaillées dans `docs/OPEN-WEBUI-OUTILS.md`.

## ComfyUI

**Adresse** : `https://images.<BASE_DOMAIN>` (uniquement si `COMPOSE_PROFILES=comfyui` est défini dans `.env`)

Génération d'images IA avec MiniMax H3 Image.

Les workflows au format API sont fournis dans le dépôt :

- `comfyui/workflows/text-to-image.json` — génération à partir de texte
- `comfyui/workflows/image-to-image.json` — modification d'image (2 images en entrée ; le workflow peut en recevoir jusqu'à 10)

Ces fichiers ne sont pas montés dans le conteneur. Les images générées sont écrites dans le répertoire `data/comfyui/output` sur le serveur (pas de route web dédiée).

Détails d'interface : à vérifier. API : voir `docs/PROFILE-COMFYUI.md`.

## Voix (stt, tts, Whisper, Kokoro)

Services internes sans adresse publique, utilisés par Open WebUI, les outils des agents et le studio vidéo.
Conception et mesures : `docs/PIPELINE-STT.md`, `docs/PIPELINE-CONVERSATION-VOCALE.md`.

### stt (transcription)

**Adresse interne** : `http://stt:8000`

- `POST /v1/audio/transcriptions` — multipart `file`, `response_format` = `json` | `text` | `srt` | `verbose_json` (segments courts horodatés), `glossaire` = `oui` | `non`, `asynchrone` = `oui` (renvoie un `job_id`)
- `GET /v1/audio/transcriptions/{job_id}` — résultat d'un travail asynchrone
- Glossaire métier : `data/stt/glossaire.txt` (un terme par ligne) : Whisper et le LLM local s'en servent pour corriger le jargon.

### tts (synthèse vocale)

**Adresse interne** : `http://tts:8000`

- `POST /v1/audio/speech` — `{"input": "...", "voice": "estelle", "response_format": "mp3" | "wav" | "pcm"}` (`pcm` : 24 kHz, envoyé au fil de l'eau)
- `GET /v1/audio/voices` — voix du catalogue (pas de clonage de voix)
- Chiffres, prix, heures, dates et téléphones sont écrits en lettres avant lecture.

### Whisper et Kokoro (repli)

`http://whisper:8000` (reprise des passages douteux du service stt) et `http://kokoro:8880` restent démarrés.
Revenir à eux dans Open WebUI : `STT_URL`, `TTS_URL`, `TTS_MODEL`, `TTS_VOICE` dans `.env` (voir `.env.example`), puis `./stack agents`.

### Threads

`./stack cpu` affiche et adapte les threads de ces services à la machine (`CPU_POURCENT_VOIX`, défaut 75 %).

## Docling

**Adresse** : `https://documents.<BASE_DOMAIN>`

Extraction de contenu de documents (OCR, PDF, etc.).

- `POST /v1/convert/source` — convertir un document

## API LiteLLM

**Adresse** : `https://api.<BASE_DOMAIN>/v1`

Passerelle OpenAI-compatible pour les modèles chat et embeddings.

**Authentification** : en-tête `Authorization: Bearer <LITELLM_MASTER_KEY>` (clé définie dans `.env`).

**Modèles exposés** : `chat` (LLM local), `embeddinggemma` (embeddings 768d, Ollama) et `bge-m3` (embeddings 1024d, llama.cpp).

Les corps de requête complets ne sont pas listés ici ; voir `docs/API-REFERENCE.md`.

## Stockage S3 (RustFS)

**Adresse** : `https://stockage.<BASE_DOMAIN>`

Console web de stockage objet compatible S3 (RustFS).

**Connexion** : les credentials sont les valeurs de `S3_ROOT_USER` et `S3_ROOT_PASSWORD` dans `.env`.

## Langfuse

**Adresse** : `https://suivi-ia.<BASE_DOMAIN>`

Monitoring et traçage des applications IA.

**Connexion** : compte admin créé à l'initialisation. Les credentials sont les valeurs de `LANGFUSE_INIT_USER_EMAIL` et `LANGFUSE_INIT_USER_PASSWORD` dans `.env`. L'inscription de nouveaux utilisateurs est désactivée.

## n8n

**Adresse** : `https://automatisation.<BASE_DOMAIN>`

Automation et orchestration de workflows.

Aucun compte n'est pré-créé par la stack. Le premier accès demande de créer un compte utilisateur (comportement standard de n8n).

## SearXNG

Service interne sans adresse publique, utilisé comme moteur de recherche web par Open WebUI.

## Portainer

**Adresse** : `https://admin.<BASE_DOMAIN>`

Administration de l'infrastructure Docker.

Aucun compte n'est pré-créé par la stack. Le premier accès demande de créer un compte utilisateur (comportement standard de Portainer).
