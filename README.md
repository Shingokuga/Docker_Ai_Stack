# Docker Stack Universelle

Stack auto-hébergée de 26 services Docker Compose (25 sans le profil optionnel comfyui) pour l'IA : chat, API, LLM local, RAG avec embeddings multilingues et reranker, TTS, transcription, conversion de documents, génération d'images, navigateur headless, base vectorielle, stockage, automatisation et suivi des appels LLM. Déployable en un clic sur une machine Ubuntu vierge.

## Services

| Service | Description |
|---|---|
| Caddy | Reverse proxy HTTPS |
| Open WebUI | Interface chat unifiée |
| LiteLLM | API et routage des modèles |
| llama-server | LLM local (llama.cpp) — repli, profil `llamacpp` |
| vllm | LLM local (vLLM, NVIDIA) — MTP, profil `vllm` |
| bge-embed | Embeddings RAG multilingues BGE-M3 (1024 dims, llama.cpp) |
| bge-rerank | Reranker RAG BGE-reranker-v2-m3 (llama.cpp) |
| Ollama + Ollama-init | Embeddings et modèle de décision |
| STT (Parakeet) | Voix vers texte (dictée, réunions) ; Whisper reprend les passages douteux |
| TTS (Pocket TTS) | Texte vers voix française (voix estelle) ; Kokoro en repli |
| Whisper | Transcription de secours et reprise des passages douteux |
| Kokoro | Synthèse vocale de repli |
| Docling | Conversion de documents |
| ComfyUI | Génération d'images (profil optionnel) |
| Obscura + Obscura-MCP | Navigateur headless et serveur MCP |
| SearXNG | Recherche web |
| Qdrant | Base vectorielle |
| PostgreSQL | Base de données |
| Redis | Cache |
| ClickHouse + Langfuse (web/worker) | Suivi des appels LLM |
| S3 (RustFS) + S3-init | Stockage objet |
| n8n + n8n-worker | Automatisation |
| Portainer | Administration Docker |

## Installation

**Machine vierge (Ubuntu 22.04 ou 24.04) :**
```bash
bash bootstrap.sh
```
Installe Docker, le toolkit NVIDIA si un GPU est détecté, clone le dépôt et lance l'installation.

**Docker déjà installé :**
```bash
cd Docker_stack_universelle
./install.sh
```

`install.sh` crée `.env` et génère les secrets — ne pas préparer ce fichier à la main.

**Options communes :**
- `--yes` — sans questions
- `--no-gpu` — 17 services sans GPU, aucun modèle téléchargé
- `--config-only` — s'arrête après la validation de la configuration

Détails et architecture : [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)

## Commandes utiles

```bash
./stack agents            # crée ou met à jour les agents Open WebUI (bases, skills, modèles)
./stack test-agents       # test d'acceptation des agents
./stack outils             # crée ou met à jour les outils (un par service actif)
./stack test-outils        # test de fumée des outils
./stack test-fonctions    # teste CHAQUE fonction de chaque outil et vérifie sa réponse (--lent : génération d'images, rendu vidéo)
./stack rapport --ouvrir  # tableau de tous les résultats de tests (data/evals/index.html)
./stack eval              # rejoue des demandes aux agents et vérifie les fonctions qu'ils appellent (nécessite le LLM)
./stack check-versions    # contrôle des versions d'images dans les registres (lecture seule, ~2 s)
./stack identifiants       # affiche les accès et mots de passe
./stack marque-pages      # dossier de marque-pages à importer dans le navigateur (--ouvrir : ouvre les pages)
./stack llm status         # état du modèle principal (Qwen) et d'Inkling-2-Mini
./stack llm inkling        # éteint Qwen, allume Inkling-2-Mini
./stack llm qwen           # éteint Inkling (ou Flash-Next), rallume Qwen
./stack llm flash          # éteint Qwen et ComfyUI, allume Qwen3.8-Flash-Next (audit de nuit)
./stack audit-nocturne --cron   # audit d'amélioration chaque nuit à 01:30, rapport dans Open WebUI
```

> ⚠️ **N'appelez pas `docker compose` en direct.** Les versions des images vivent dans
> `versions.env`, pas dans `.env` : sans les deux fichiers, l'interpolation échoue
> (`error while interpolating services.s3.image: required variable IMG_S3 is missing`).
> Passez par `./stack`, qui fournit les bons `--env-file`, ou écrivez explicitement
> `docker compose --env-file versions.env --env-file .env ...`.

**Agents prêts à l'emploi** dans le sélecteur de modèles d'Open WebUI : *Video Director*,
*Directeur Artistique*, *Automatisation n8n*, *Compte rendu de réunion*. Chacun avec ses
bases de connaissances (Qdrant), ses skills, ses outils et 3 suggestions de prompts.
Détail : [docs/AGENTS-OPENWEBUI.md](docs/AGENTS-OPENWEBUI.md).

## Adresses

En supposant `<hôte>.<BASE_DOMAIN>` :

| Sous-domaine | Service |
|---|---|
| chat-ai | Open WebUI |
| automatisation | n8n |
| suivi-ia | Langfuse |
| admin | Portainer |
| documents | Docling |
| api | LiteLLM |
| stockage | Console S3 |
| images | ComfyUI (profil optionnel) |
| certificat | Certificat racine (via HTTP) |

## Backend du modèle de chat : vLLM ou llama.cpp

Le modèle principal est servi par **vLLM** (serveur NVIDIA) ou par **llama.cpp**, au choix à l'installation.

- **vLLM** — décodeage spéculatif MTP, prefix caching, prefill par blocs, 3 requêtes concurrentes,
  cache KV en FP8, pas de CPU offload. L'image est officielle et multi-arch (amd64 + arm64) :
  un `docker compose pull` suffit chez le client.
- **llama.cpp** — plus sobre en VRAM, sert de repli (CPU possible).

La **VRAM est répartie 0,6 / 0,4** entre vLLM et ComfyUI, quelle que soit la carte :
vLLM prend 60 % (`--gpu-memory-utilization 0.6`), ComfyUI démarre après et garde 40 %, puis rend
la mémoire quand il ne travaille pas. **Deux services GPU seulement** : `vllm` et `comfyui`.
Le modèle téléchargé est choisi sur le **budget vLLM** (60 % de la carte) : 4B sur une RTX 5080, **Qwen3.8-27B** sur la RTX 5090, **Qwen4-35B-A3B** (SGLang + DFlash2) à partir de 60 Go (RTX 6000D, RTX PRO 6000…) ; Inkling-2-Mini à la demande (`./stack llm inkling`) (voir `docs/DEPLOYMENT.md`).

Changer de backend se fait dans `.env` (`LLM_BACKEND`, `LLM_API_BASE`), sans toucher au
`docker-compose.yml` — donc `./stack upgrade` reste possible.

## Deux modèles au choix : Qwen ou Inkling-2-Mini

`vllm-inkling` sert **Inkling-2-Mini** (Apache 2.0) sur le port 8001, à côté du modèle
principal Qwen. Les deux ne tiennent pas en VRAM en même temps : on éteint l'un avant
d'allumer l'autre.

```bash
./stack llm status     # qui tourne en ce moment
./stack llm inkling    # Qwen s'éteint, Inkling démarre
./stack llm qwen       # Inkling s'éteint, Qwen repart
```

Inkling est un modèle hybride convolution + attention glissante : son cache KV est très
gourmand. Sur une RTX PRO 6000 (86 Go), 65536 tokens demandent ~18,9 Go de cache KV pour
19 Go de poids — il faut donc `VLLM_INKLING_GPU_MEM_UTIL=0.60` (60 % de la carte). En
dessous, le moteur refuse de démarrer (`ValueError: ... KV cache is needed`).

| Variable | Défaut | Rôle |
|---|---|---|
| `VLLM_INKLING_GPU_MEM_UTIL` | `0.60` | part de VRAM pour Inkling |
| `VLLM_INKLING_MAX_MODEL_LEN` | `65536` | contexte maximal, en tokens |
| `VLLM_INKLING_MAX_NUM_SEQS` | `2` | requêtes concurrentes |

Passer à 256000 tokens demanderait ~74 Go de cache KV : ne tient pas sur une carte de
86 Go, poids compris.

### Exposer Inkling dans Open WebUI et OpenClaw

**Open WebUI** : LiteLLM expose Inkling sous le nom `inkling` (`config/litellm/config.yaml`),
donc il apparait automatiquement dans le selecteur de modeles d'Open WebUI — qui lit ses
modeles dans LiteLLM (`OPENAI_API_BASE_URL`). Rien d'autre a faire.

**OpenClaw** : le provider se declare dans `~/.openclaw/openclaw.json` :

```json
"inkling": {
  "baseUrl": "http://<serveur>:8001/v1",
  "api": "openai-completions",
  "apiKey": "no-api-key",
  "models": [
    { "id": "inkling", "name": "Inkling-2-Mini-NVFP4", "api": "openai-completions",
      "reasoning": true, "input": ["text"], "contextWindow": 65536, "maxTokens": 32768 }
  ]
}
```

Trois reglages sont indispensables, sinon le modele reste invisible (verifie : provider
declare + allowlist + alias, et le modele n apparait toujours pas dans le selecteur) :

1. **Allowlist** — `"inkling/*"` dans `agents.defaults.modelPolicy.allow`, **et** dans le
   `modelPolicy.allow` de chaque agent qui en possede un (`agents.entries.<id>.modelPolicy`) :
   une politique propre a un agent **prime** sur le defaut, et suffit a masquer le modele.
2. **Alias** — `agents.defaults.models["inkling/inkling"].alias = "inkling"`, sans quoi le
   modele n'apparait pas dans le selecteur (`openclaw models aliases list` pour verifier).
3. **Fallback** — `"inkling/inkling"` dans `agents.defaults.model.fallbacks` et dans celui de
   chaque agent : le modele prend alors le relais automatiquement quand le modele principal
   est eteint (c'est le cas pendant un usage en alternance Qwen / Inkling).

## Prérequis

- Ubuntu 22.04 ou 24.04
- Docker et Compose v2 (installés par `bootstrap.sh`)
- GPU NVIDIA conseillé (vLLM pour le modèle principal, ou llama.cpp en repli)
- Espace disque et mémoire : voir [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)
- Pour les outils Open WebUI : voir [docs/OPEN-WEBUI-OUTILS.md](docs/OPEN-WEBUI-OUTILS.md)

## Documentation

- [Déploiement](docs/DEPLOYMENT.md)
- [Guide utilisateur](docs/USERS-GUIDE.md)
- [Profil ComfyUI](docs/PROFILE-COMFYUI.md)
- [Dépannage](docs/TROUBLESHOOTING.md)
- [Architecture](docs/ARCHITECTURE.md)
- [API](docs/API-REFERENCE.md)
