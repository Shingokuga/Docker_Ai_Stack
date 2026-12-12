# Guide de déploiement

## Backend du modèle de chat : vLLM ou llama.cpp

Au moment de l'installation, le stack demande quel serveur sert le modèle principal.

| | vLLM | llama.cpp |
|---|---|---|
| Format du modèle | safetensors | GGUF |
| Décodage spéculatif | MTP (3 tokens) | draft-mtp (GGUF) |
| Requêtes concurrentes | 3 | 2 |
| Cache KV | FP8 | FP16 |
| VRAM | 60 % de la carte | 99 % du modèle |
| Sans GPU | impossible | repli CPU possible |

**Répartition de la VRAM : 0,6 pour vLLM, 0,4 pour ComfyUI**, quelle que soit la carte.
vLLM réserve sa part au démarrage (`--gpu-memory-utilization 0.6`) ; ComfyUI démarre **après**
(il ne trouve que 40 % de libre) et rend la mémoire quand il ne travaille pas
(`--disable-smart-memory` : les modèles repartent en RAM ; `--cache-none` : aucun résultat n'est
conservé). La répartition est donc identique sur une RTX 5080 (16 Go) et sur une RTX Pro (96 Go).

**Deux services GPU seulement** : `vllm` (modèle principal) et `comfyui` (images).
`llama-server` est un repli **CPU** : il ne réserve pas la carte.

Le modèle vLLM est choisi sur le **budget vLLM** (60 % de la carte), pas sur la VRAM brute :
le calcul compte les poids, le cache KV (longueur de contexte × requêtes concurrentes) et
~1,5 Go d'activations. Sur une 5080, 9,6 Go de budget ne suffisent pas pour le 9B :
le modèle est donc réduit automatiquement.

| Carte | VRAM | Budget vLLM | Modèle retenu | Poids | Contexte |
|---|---|---|---|---|---|
| RTX 5080 | 17,2 Go | 10,3 Go | Qwen3.5-4B-AWQ-4bit | 4,0 Go | 32 768 |
| RTX 5090 | 34,4 Go | 20,6 Go | Qwen3.8-27B-NVFP4-QAD | 13,2 Go | 32 768 |
| RTX 6000D | 62,5 Go | 37,5 Go | Qwen4-35B-A3B-NVFP4 (SGLang) | 26,7 Go | 32 768 |
| RTX PRO 6000, avec ou sans ComfyUI | 103 Go | 61,8 Go | Qwen4-35B-A3B-NVFP4 (SGLang) | 26,7 Go | 32 768 |

**Qwen4-35B-A3B** (RadixArk, NVFP4, 3 Md de paramètres actifs) est retenu par défaut à partir des cartes de 60 Go (RTX 6000D, RTX PRO 6000…) :
il tourne sur **SGLang** (service `sglang`, profil `sglang` à la place de `vllm`) avec le brouillon DFlash2. Ses ~47 Go de poids n'occupent
que ~25 Go de VRAM (la table d'embeddings n-gram reste en RAM : prévoir ~32 Go de RAM libre). Mesuré sur RTX 6000D : ~195 tok/s sur du code,
~110 tok/s en prose. **Qwen3.8-27B** (quantification NVIDIA) reste retenu pour la RTX 5090. Aucun
modèle « Uncensored / Heretic ». **Inkling-2-Mini** reste disponible (`./stack llm inkling`) mais n'est pas
retenu automatiquement : malgré ses 3,5 milliards de paramètres actifs, il demande **plus** de mémoire de
carte que le 27B (20 Go de poids, cache KV lourd).

**Qwen3.8-Flash-Next-FP4-Local** exige 97,5 % de la carte : il ne partage pas la carte avec ComfyUI
et tourne dans le conteneur communautaire `ghcr.io/local-inference-lab/vllm` (**amd64 uniquement**,
CUDA 13.4, kernels B12x / sm_120a). Avec ComfyUI activé, la sélection revient à Qwen3.8-27B-NVFP4-QAD
à 0,6 / 0,4.

Inkling utilise son speculator DSpark ; les Qwen leurs têtes MTP. Chaque modèle a sa configuration
de serveur (`config/vllm/*.yaml`). Tous les fichiers sont vérifiés par SHA-256 (`scripts/vllm_models.py`,
valeurs de cache KV mesurées sur les `config.json`).
Un modèle déjà téléchargé et valide n'est pas retéléchargé. La révision du dépôt HF est figée
par modèle : le téléchargement est reproductible.

Si aucune carte ne convient (moins de ~7 Go de VRAM), le script refuse et l'installation
oriente vers `llama.cpp`.

Changer de backend après coup : éditer `LLM_BACKEND` et `LLM_API_BASE` dans `.env`, puis
`./stack up -d`. `docker-compose.yml` n'est jamais à modifier (il bloque `./stack upgrade`).

## Réinstaller proprement (tout supprimer)

Les conteneurs (ClickHouse, Redis, Open WebUI…) laissent des fichiers **root** dans `data/` : un
`rm -rf` fait par l’utilisateur échoue alors sur ces fichiers. La commande prévue pour ça :

```bash
./stack clean --all      # arrête tout, supprime volumes + data/ + le dépôt
```

Si `sudo` n’est pas disponible, le reste peut se faire à la main :

```bash
docker compose --env-file versions.env --env-file .env \
  --profile comfyui --profile llamacpp --profile vllm --profile vllm-b12x down -v --remove-orphans
sudo rm -rf ~/Docker_stack_universelle
```

## Prérequis système

| Ressource | Minimum | Recommandé | Notes |
|-----------|---------|------------|-------|
| OS | Ubuntu 22.04 LTS / 24.04 LTS | Ubuntu 24.04 LTS | Utilisateur avec sudo |
| GPU NVIDIA | — | GPU NVIDIA | Optionnel |
| Pilote NVIDIA | — | ≥ 570 | Images cu128 ; avertissement si < 570 |
| Disque SSD | ~25 Go | 500 Go+ | Voir détails ci-dessous |
| Mémoire vive | Non mesurée | Non mesurée | Non testée |

### Disque (mesuré le 31/10, taille des fichiers)

| Palier | GGUF + mmproj | ComfyUI (optionnel) | Total estimé |
|--------|---------------|---------------------|--------------|
| L | 17,3 Go (Inkling-2-Mini Q4 + mmproj) | +41,3 Go (+31 Go édition) | ~17 Go ou ~89 Go |
| M / S | 6,6 Go (Qwen3.5-9B Q4 + mmproj) | +41,3 Go (+31 Go édition) | ~7 Go ou ~79 Go |

Au premier démarrage, ollama-init télécharge kev:9b-q4_K_M (5,6 Go ; rien sans GPU), le service whisper télécharge large-v3 (3,1 Go), et download-models.sh récupère les modèles RAG : bge-m3-q8_0.gguf (0,6 Go) et bge-reranker-v2-m3-Q8_0.gguf (0,6 Go). Les poids des images Docker n'ont pas été mesurés.

**Diarisation (pyannote)** : au premier install, `install.sh` demande le token Hugging Face (saisie masquée, écrit dans `.env` en droits 600, jamais affiché). Acceptez les conditions de `pyannote/speaker-diarization-3.1` et `pyannote/segmentation-3.0` avec le compte du token ; le service `diarization` télécharge ses modèles au premier démarrage. Sans token, la stack tourne et la diarisation reste désactivée.

**Contexte du modèle (par client)** : `VLLM_MAX_MODEL_LEN` dans `.env` (défaut 32768). Plus il est long, plus le cache KV prend de VRAM ; la sélection du modèle en tient compte. Si la valeur demandée est trop grande pour la carte, `install.sh` retient le plus long palier qui tient (256k, 128k, 64k, 32k, 16k) et l'indique par un avertissement. À l'installation : `VLLM_MAX_MODEL_LEN=131072 bash install.sh`. Après installation : modifier `.env`, puis `./stack up -d vllm`. Ne pas modifier `docker-compose.yml` : cela bloque `./stack upgrade`.

### Pipeline « petite carte » (optionnel, en test)

Profil `petite-carte` : **Spark-X2.6-4B** (Apache-2.0, 3,5 Go en Q4) accéléré par son **DSpark** (décodage
spéculatif, 1,25 Go), servi par llama.cpp (service `llama-spark`, modèle LiteLLM `spark`), et **LFM3-VL-2B**
(1,5 Go, service `llama-vision`, modèle `vision`) qui décrit les images pour Spark, qui n'a pas de vision
(filtre Open WebUI `vision_relais` pour les images jointes, et outil `voir_image` pour les images générées
ou modifiées et les questions précises ; sans effet sur les autres modèles). LFM3-VL raisonne avant de répondre : il est
servi avec les réglages de sa fiche (QAD-Q4_0, `temp 0.1`, `top-k 50`, `repeat-penalty 1.1`) et un raisonnement
plafonné (`--reasoning-budget 2048`), sinon une question difficile renvoie une réponse vide. Spark est déclaré en anglais et
chinois : sa qualité en français est à évaluer (`./stack eval orchestrateur-spark`). Licence de LFM3-VL :
voir `docs/LICENCES.md` (Q7, seuil de 10 M$ de chiffre d'affaires).

`llama-spark` tourne sur le **llama.cpp de XHToken** (`llama-spark/Dockerfile`, commit figé `SPARK_LLAMA_REF` dans `versions.env`),
construit localement par `creer` pour l'architecture CUDA de la carte (`SPARK_CUDA_ARCH`, détectée ; 120
pour Blackwell RTX 5090 / PRO 6000). Le llama.cpp officiel charge Spark mais pas son draft DSpark (erreur
`tensor 'blk.0.attn_q_norm.weight' not found`) ; revenir à l'image officielle quand il le gérera.

```bash
./stack petite-carte installer   # télécharge les 4 fichiers (~6,2 Go, SHA-256 vérifiés)
./stack petite-carte creer       # construit llama.cpp (XHToken), crée les conteneurs à l'arrêt (Portainer)
./stack petite-carte demarrer    # démarre + crée vision_relais, voir_image et « L'orchestrateur (Spark, test) »
./stack petite-carte arreter
```

### Paliers GPU

Le palier détermine le modèle GGUF chargé. Détection automatique basée sur la mémoire GPU (`nvidia-smi`) :

| Palier | Condition | Modèle |
|--------|-----------|--------|
| L | ≥ 24 Go VRAM | Inkling-2-Mini (unsloth, Q4_K_M) |
| M | ≥ 8 Go VRAM | Qwen3.5-9B officiel (unsloth, Q4_K_M) |
| S | < 8 Go VRAM ou sans GPU | Qwen3.5-9B officiel (unsloth, Q4_K_M) |

Aucun modèle « Uncensored / Heretic » : les modèles gardent les garde-fous de leur éditeur. Une ancienne
installation qui en avait un dans `.env` le remplace automatiquement au prochain `./stack upgrade`.

Si `nvidia-smi` indique [N/A] pour la VRAM (mémoire unifiée), la mémoire système est utilisée. Sans `nvidia-smi`, palier S.

---

## Étape 1 : Bootstrap

`bootstrap.sh` prépare une machine vierge :

- `apt update` + `apt upgrade` complet ; si un redémarrage est requis, il s'arrête et indique la commande à relancer
- Installation de git, git-lfs, curl, ca-certificates, jq
- Installation de Docker depuis le dépôt docker.com
- Si `nvidia-smi` existe : avertissement si pilote < 570, installation de nvidia-container-toolkit, configuration du runtime Docker (redémarrage de Docker uniquement si le runtime n'était pas configuré)
- Ajout de l'utilisateur au groupe docker
- Clone ou mise à jour du dépôt
- Lancement de `install.sh` avec les arguments transmis

### Variables d'environnement de bootstrap.sh

| Variable | Défaut | Usage |
|----------|--------|-------|
| `STACK_REPO_URL` | `https://github.com/Shingokuga/Docker_Ai_Stack.git` | URL du dépôt |
| `STACK_BRANCH` | `main` | Branche à cloner |
| `STACK_DIR` | `$HOME/Docker_Ai_Stack` | Répertoire de destination |
| `GITHUB_TOKEN` | — | Dépôt privé (voir ci-dessous) |
| `BOOTSTRAP_YES` | — | Si `=1`, mode non interactif |

```bash
# Machine vierge, dépôt public
bash bootstrap.sh

# Mode non interactif, sans GPU
bash bootstrap.sh --yes --no-gpu

# Dépôt privé
export GITHUB_TOKEN="ghp_xxx"
STACK_REPO_URL=https://github.com/org/private-stack.git bash bootstrap.sh
```

### Dépôt privé avec GITHUB_TOKEN

Le jeton est envoyé en en-tête HTTP Authorization, jamais dans l'URL. Le dépôt ne contient aucun fichier LFS. Le jeton doit avoir un accès en lecture seule sur le dépôt (fine-grained recommandé). La procédure détaillée se trouve dans l'en-tête de `bootstrap.sh`.

---

## Étape 2 : install.sh

`install.sh` configure et lance la stack.

### Options

| Option | Effet |
|--------|-------|
| `--yes` | Mode non interactif (utilise les variables d'environnement) |
| `--no-gpu` | Palier S, aucun modèle GGUF téléchargé, seuls les 17 services sans GPU démarrent |
| `--config-only` | Crée/mise à jour `.env`, génère les secrets, valide la configuration compose, mais ne télécharge ni ne démarre |

### Ordre d'exécution

1. Vérification des prérequis (docker, compose v2, groupe docker)
2. Questions interactives (domaine, e-mail admin, ComfyUI, palier GPU)
3. Création ou mise à jour de `.env` (copie de `.env.example` si absent)
4. Choix des modèles selon le palier
5. Génération des secrets
6. Récapitulatif et confirmation
7. Validation de la configuration compose (`--config-only` s'arrête ici)
8. Téléchargement des modèles
9. Création des répertoires `data/`
10. Pull et démarrage des services
11. Attente de Open WebUI (300 s par défaut, configurable via `WEBUI_WAIT_SECONDS`)
12. Configuration de Open WebUI (outils MCP)
13. Récapitulatif des adresses

### Mode --yes (variables d'environnement)

En mode `--yes`, les valeurs sont lues dans cet ordre de priorité :

| Paramètre | Variable d'env | .env | Défaut si absent |
|-----------|----------------|------|-----------------|
| Domaine | `BASE_DOMAIN` | `BASE_DOMAIN` | `local` |
| E-mail admin | `ADMIN_EMAIL` | `WEBUI_ADMIN_EMAIL` | `admin@<domaine>` |
| ComfyUI | `ENABLE_COMFYUI` (1/0) | `COMPOSE_PROFILES=comfyui` | non activé |
| Palier GPU | `GPU_TIER` | `GPU_TIER` | détection automatique |

```bash
# Déploiement non interactif complet
BASE_DOMAIN=ai.entreprise.fr ADMIN_EMAIL=admin@entreprise.fr GPU_TIER=L \
ENABLE_COMFYUI=1 bash install.sh --yes

# Configuration seule, sans téléchargement ni démarrage
bash install.sh --config-only

# Sans GPU (17 services, pas de modèle GGUF)
bash install.sh --yes --no-gpu
```

### Services sans GPU (--no-gpu)

Les 6 services GPU suivants ne démarrent pas avec `--no-gpu` : comfyui, docling-serve, kokoro, llama-server, ollama, whisper. Les 17 autres services fonctionnent sans GPU.

---

## Profil comfyui

Le seul profil compose est `comfyui`. Il n'est pas inclus dans un `up -d` standard.

### Activation

```bash
# Via .env (recommandé)
echo 'COMPOSE_PROFILES=comfyui' >> .env
./stack up -d

# Via ligne de commande
./stack --profile comfyui up -d
```

### Comportement mesuré

- `up -d` sans profil : ne démarre pas les services à profil
- `--profile comfyui` : ajoute les services comfyui aux autres services
- `down` : arrête et supprime tous les services du projet (tous profils)
- `stop <service>` : n'arrête que le service spécifié

### Services GPU du profil comfyui

Le service `comfyui` (5 fichiers, ~41,3 Go) est le seul service supplémentaire du profil. Les 5 autres services GPU (docling-serve, kokoro, llama-server, ollama, whisper) font partie de la stack principale et ne nécessitent pas de profil.

---

## Studio vidéo et voix française

L'agent **Video Director** fabrique ses vidéos jusqu'au MP4 dans le service `studio-video` (outil Open WebUI
`studio_video`), comme un agent avec terminal, mais sans terminal libre.

| Service | Rôle | Image |
|---|---|---|
| `studio-video` | HyperFrames 0.9.38 (init, check, snapshot, render…), navigateur de rendu, ffmpeg figé, earshot (mesure et banque de sons, CPU), Openverse (musique libre) | construite localement (`studio-video/Dockerfile`) |
| `voix-fr` (profil `voix-fr`) | Voix off française NeuTTS Nano French (CPU), API `/v1/audio/speech` | construite localement (`voix-fr/Dockerfile`) |

- **Profil `voix-fr`** : ajouté automatiquement à `COMPOSE_PROFILES` sur x86_64 (par `install.sh`, ou une seule fois par
  `./stack upgrade`, qui note `VOIXFR_PROFIL=propose` : retiré à la main, il n'est pas remis).
- **Construction** : `install.sh` et `./stack upgrade` construisent les deux images (environ 15 min la première fois :
  navigateur, PyTorch CPU, compilation de llama-cpp-python). À la main : `./stack build studio-video voix-fr`, puis
  `./stack up -d studio-video voix-fr` et `./stack openwebui` (outil et prompt de l'agent).
- **Sécurité** : liste fermée de programmes et de sous-commandes (pas de `publish`, `cloud`, `share`, `preview`,
  `--describe`…), pas de shell, chemins limités au projet, URL refusées (sauf `hyperframes capture`). Réseau
  `studio_net` seul (avec Open WebUI) : le studio n'atteint ni ComfyUI (la génération d'images reste modérée) ni les
  bases. Clé `STUDIO_VIDEO_CLE` (générée par `scripts/gen-secrets.sh`, ajoutée par `./stack upgrade`).
- **Projets** : `data/studio-video/projets/<id utilisateur>/<projet>/` ; rendus dans `renders/<projet>-v<N>.mp4`.
  Le MP4 final est joint à la réponse de l'agent (fichiers Open WebUI).
- **Premier usage** : earshot télécharge ses modèles (CLAP, AST, ~2,5 Go) dans `data/studio-video/cache`.
- **Voix** : `HUGGING_FACE_TOKEN` requis, avec la licence NeuTTS acceptée sur
  https://huggingface.co/neuphonic/neutts-nano-french-q8-gguf (usage commercial gratuit seulement sous 5 M$ de CA
  annuel, `docs/LICENCES.md` Q8). Sans jeton, l'agent se replie sur Kokoro (`ff_siwis`). Voix fournie : `juliette` ;
  ajouter une voix = un extrait propre de 3 à 15 s `data/voix-fr/voix/<nom>.wav` + son texte exact `<nom>.txt`.
- **Limites** : voix-fr sur x86_64 uniquement (le paquet neutts n'existe pas pour ARM) ; rendu HyperFrames seulement (Remotion : fichiers écrits par l'agent, rendu sur une autre machine) ;
  `STUDIO_MEM_LIMIT` / `STUDIO_CPUS` et `VOIXFR_MEM_LIMIT` / `VOIXFR_CPUS` dans `.env` pour borner les ressources.
- **Diagnostic** : `./stack logs studio-video`, `./stack logs voix-fr` ; santé : `curl` depuis open-webui sur
  `http://studio-video:8000/sante` et `http://voix-fr:8000/health` (indique si le modèle de voix est chargé).

## Gestion de la stack

`./stack` est un wrapper autour de `docker compose` utilisant les fichiers `versions.env` et `.env`.

### Commandes principales

```bash
# Démarrer
./stack up -d

# Démarrer un service spécifique
./stack up -d open-webui

# Redémarrer un service (relit .env)
./stack up -d <service>

# Arrêter un service
./stack stop <service>

# Arrêter tout le projet
./stack down

# Logs
./stack logs -f
./stack logs -f open-webui

# Statut des conteneurs
./stack ps

# Pull des nouvelles images
./stack pull
```

### Note sur restart vs up

`./stack restart` ne relit pas `.env` (mesuré). Pour appliquer une modification de `.env`, utiliser `./stack up -d <service>`.

---

## Mise à jour

Le dépôt ne contient aucun fichier LFS.

### Mise à jour de la stack

```bash
# Voie recommandée : ./stack update (images) et ./stack upgrade (dépôt) — sauvegarde, test de santé, rollback automatique.
# Voie manuelle (sans retour arrière) :

# 1. Mettre à jour le dépôt
git pull

# 2. Modifier les versions si nécessaire
nano versions.env

# 3. Pull des nouvelles images
./stack pull

# 4. Redéployer
./stack up -d
```

### Mise à jour d'une installation faite depuis une archive

Une installation extraite d'une archive `.tar.gz` n'a pas de dépôt git : `./stack upgrade` refuse
("ce dossier n'est pas un dépôt git"). La mise à jour consiste à extraire la nouvelle archive **par-dessus**
l'existante : l'archive ne contient que les fichiers suivis par git, donc `.env` et `data/` ne sont pas
touchés (le secret et les données sont conservés).

```bash
cd ~/Docker_stack_universelle
tar xzf ~/Docker_stack_universelle-transfer.tar.gz --strip-components=1 -C .
./stack outils      # met à jour le code des outils (correctifs)
./stack agents     # réindexe les connaissances modifiées
./stack test-outils
```

`./stack upgrade` reste la voie normale pour une installation clonée depuis Git.

### Mise à jour d'un seul service

```bash
./stack pull <service>
./stack up -d <service>
```

### Modification de .env

```bash
nano .env
./stack up -d  # Applique à tous les services
```

---

## Tests

### test-stack.sh

Pour chaque hôte défini dans `caddy/hostnames.txt`, `test-stack.sh` effectue une requête HTTPS de 5 secondes (certificat interne accepté ; l'hôte `certificat` est testé en HTTP sur `/root.crt`). Le script retourne le code 1 s'au moins un hôte échoue.

```bash
./test-stack.sh
```

### Vérification des conteneurs

`test-stack.sh` ne teste pas l'état des conteneurs. Pour cela :

```bash
./stack ps
```

### Hôtes testés

chat-ai, automatisation, suivi-ia, admin, documents, api, stockage, certificat, images (si profil comfyui).

---

## Adresses

| Service | URL |
|---------|-----|
| Chat IA | `https://chat-ai.<BASE_DOMAIN>` |
| Automatisation | `https://automatisation.<BASE_DOMAIN>` |
| Suivi IA | `https://suivi-ia.<BASE_DOMAIN>` |
| Admin | `https://admin.<BASE_DOMAIN>` |
| Documents | `https://documents.<BASE_DOMAIN>` |
| API | `https://api.<BASE_DOMAIN>` |
| Stockage | `https://stockage.<BASE_DOMAIN>` |
| Certificat | `https://certificat.<BASE_DOMAIN>` |
| Images (ComfyUI) | `https://images.<BASE_DOMAIN>` |

---

## Scripts annexes

### Téléchargement des modèles seul

`./download-models.sh` peut être utilisé seul pour télécharger les modèles sans redéployer la stack.

### Génération des secrets

Les secrets sont générés automatiquement par `install.sh`. Le script `scripts/gen-secrets.sh` peut être utilisé pour les régénérer.

### Vérification de l'installation

```bash
./test-stack.sh --wait 120     # contrôles de santé de tous les services (37 contrôles)
python3 scripts/surveillance.py --etat    # problèmes en cours (conteneurs, GPU, disque, modèle)
python3 scripts/garde-crons.py --etat     # état de chaque tâche planifiée (sauvegarde, purge, évaluations…)
```
