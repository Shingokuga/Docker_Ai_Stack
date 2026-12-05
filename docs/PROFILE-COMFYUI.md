# Profil ComfyUI — Génération d'images et de sons

## Description

Le profil `comfyui` déploie [ComfyUI](https://github.com/comfyanonymous/ComfyUI) via l'image communautaire `yanwk/comfyui-boot:nightly`, pré-installée avec les dépendances GPU, les custom nodes et l'interface workflow. Les modèles sont fournis via le volume `/models` (téléchargés par `download-models.sh`).

## Lancement

```bash
# Lancer uniquement ComfyUI
./stack --profile comfyui up -d

# Lancer la stack complète + ComfyUI
./stack up -d
```

## Modèles

Les modèles Qwen-Image 2.1 sont téléchargés automatiquement par `download-models.sh` (empreintes SHA-256 vérifiées) :

- **Modèle de diffusion** → `/models/diffusion_models/`, variante choisie selon la carte :
  - `qwen_image_2.1_nvfp4.safetensors` (4,2 Go, BennyDaBall/Qwen-Image-2.1-NVFP4) — carte **Blackwell** (RTX 50xx, B200, GB10)
  - `qwen_image_2.1_int8_convrot.safetensors` (7,3 Go, Comfy-Org officiel) — toute autre carte NVIDIA
  - `qwen_image_2.1.safetensors` : lien vers la variante active, c'est lui que chargent les workflows
- **Encodeurs de texte** (Comfy-Org) → `/models/text_encoders/` : `qwen3vl_8b_bf16`, `qwen3.5_9b_qwen_image_2.1_pe_t2i.int8_convrot`, `qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot`
- **VAE** (Comfy-Org) → `/models/vae/` : `qwen_image_2.1_vae_bf16`

### Modèles audio (`COMFYUI_AUDIO=true`, défaut)

Musique et effets sonores, ~23 Go de plus en NVFP4 (~30 Go avec le DiT BF16). `COMFYUI_AUDIO=false` dans `.env` pour s'en passer, puis `./stack outils` retire l'outil.

- **ACE-Step 1.5 XL Turbo** (musique, avec ou sans paroles, Apache-2.0) :
  - DiT → `/models/diffusion_models/` : `acestep_v1.5_xl_turbo_nvfp4.safetensors` (3,1 Go, conversion tierce sjoe1244, MIT) sur carte **Blackwell**, sinon `acestep_v1.5_xl_turbo_bf16.safetensors` (10 Go, Comfy-Org) ; `acestep_v1.5_xl_turbo.safetensors` est le lien chargé par le workflow.
  - Encodeur de texte `qwen_0.6b_ace15` et **planificateur** `qwen_4b_ace15` (LLM qui génère les codes audio, meilleure structure ; désactivable par la valve `PLANIFICATEUR`) → `/models/text_encoders/` ; VAE `ace_1.5_vae` → `/models/vae/`.
- **Stable Audio 3 Medium** (effets, ambiances, one-shots, nappes ; Stability AI Community License) : `stable_audio_3_medium` → `/models/checkpoints/`, encodeur `t5gemma_b_b_ul2` → `/models/text_encoders/`. Pas la variante « base », réservée au fine-tuning.

### MiniMax H3 Image (`COMFYUI_H3_IMAGE=true`, actif par défaut : modèle de génération d'images de la stack)

Image de 4 à 20 Mpx native (jusqu'à ~16 Mpx), texte lisible dans l'image, distillé en **6 étapes, CFG 1, euler + simple**. Licence propre à MiniMax : voir `docs/LICENCES.md`. ~30 Go.

- GGUF `minimax_h3_image_pruned-UD-Q4_K_XL.gguf` (13,6 Go, Unsloth) → `/models/unet/`, chargé par le noeud **ComfyUI-GGUF** (`UnetLoaderGGUF`).
- VAE `minimax_h3_image_vae_fp16.safetensors` → `/models/vae/`.
- Encodeur de texte `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` (15,7 Go, Comfy-Org, carte Blackwell ; sinon `..._int8_convrot`) → `/models/text_encoders/`, type de `CLIPLoader` « minimax ».
- Le GGUF ne porte pas la configuration (`pdd_sigmas`) que ComfyUI lit dans un safetensors : `scripts/install-comfyui-gguf.sh` installe le noeud, lui ajoute la lecture d'un fichier compagnon `<modele>.gguf.json` et écrit celui du modèle. Redémarrer ComfyUI ensuite.
- Mesuré sur RTX 6000D : 6 étapes en 5 s, image 1536² en 10 s, 2048² en 14 s (chargement du GGUF inclus après le premier appel).

### Changer de modèle selon la carte

```bash
./stack modele-image            # affiche le modèle actif et les choix
./stack modele-image auto       # NVFP4 sur Blackwell, int8 sinon (défaut)
./stack modele-image nvfp4      # force NVFP4 (carte Blackwell obligatoire)
./stack modele-image int8       # force int8 officiel (toute carte NVIDIA)
```

La commande enregistre le choix dans `.env` (`COMFYUI_DIFFUSION_VARIANT`), télécharge la variante si besoin, met à jour le lien et redémarre ComfyUI. Les workflows n'ont pas à être modifiés.

## Workflows

Les workflows fournis sont dans `comfyui/workflows/` :

- `text-to-image.json` — Génération d'image à partir de texte avec MiniMax H3 Image (GGUF UD-Q4_K_XL, 6 étapes, CFG 1, 2 Mpx par défaut) ; copie embarquée dans l'outil `comfyui_images` et dans la génération native d'Open WebUI
- `image-qwen-2-1.json` — Ancien workflow texte vers image Qwen-Image 2.1 (repli, usage non commercial seulement : voir `docs/LICENCES.md`)
- `image-to-image.json` — Modification d'image existante
- `audio-ace-step-1-5-xl-turbo.json` — Musique (ACE-Step 1.5 XL Turbo, 8 étapes, MP3 V0) ; copie embarquée dans l'outil `comfyui_audio`
- `audio-stable-audio-3.json` — Effet sonore, ambiance ou nappe (Stable Audio 3, 8 étapes LCM, MP3 V0) ; copie embarquée dans l'outil `comfyui_audio`

`scripts/test-comfyui-workflows.py` vérifie que les copies embarquées dans les outils restent identiques à ces fichiers.

Importez-les dans l'interface ComfyUI via `Load` ou utilisez l'API `/api/prompt`.

## API

ComfyUI expose une API REST complète sur `http://comfyui:8188` (interne uniquement, accessible via Caddy à `https://images.${BASE_DOMAIN}`) :

- `GET /api/system_stats` — Statistiques système et VRAM
- `POST /api/prompt` — Soumettre un workflow
- `GET /api/queue` — Statut de la file d'attente
- `GET /api/history` — Historique des générations

Exemple d'appel API :

```bash
# Soumettre un workflow
curl -X POST http://comfyui:8188/api/prompt \
  -H "Content-Type: application/json" \
  -d @comfyui/workflows/text-to-image.json

# Vérifier le statut
curl -s http://comfyui:8188/api/queue | jq .
```

## Stockage des outputs

Les images générées sont stockées dans `data/comfyui/output/` et accessibles via Caddy à `https://images.${BASE_DOMAIN}/output/`.

## Custom nodes

Les custom nodes sont installés dans `data/comfyui/custom_nodes/`. Pour ajouter un custom node :

```bash
# Exemple : installer un custom node depuis GitHub
docker exec comfyui git clone https://github.com/user/custom-node /comfyui/custom_nodes/custom-node
docker restart comfyui
```

## Logs

```bash
./stack logs -f comfyui
```

## Dépannage

### VRAM insuffisante

Si vous rencontrez des erreurs de mémoire VRAM, ajoutez `--lowvram` ou `--medvram` à `COMFYUI_START_COMMAND` dans `docker-compose.yml` :

```yaml
COMFYUI_START_COMMAND: "python /comfyui/main.py --listen 0.0.0.0 --port 8188 --lowvram"
```

### Erreurs de dépendances

Si les custom nodes ont des problèmes de dépendances :

```bash
docker exec comfyui pip install <package>
```

## Arrêt

```bash
# Arrêter uniquement ComfyUI
./stack --profile comfyui down

# Arrêter toute la stack
./stack down
```