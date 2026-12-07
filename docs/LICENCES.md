# Inventaire des licences — Stack universelle

Vérifié le 2026-11-02 : licences des dépôts GitHub avec `gh api repos/<propriétaire>/<dépôt>/license -f ref=<ref épinglée>` (champ spdx_id), licences des modèles avec `curl -s https://huggingface.co/api/models/<dépôt>` (champs license, license_name, base_model), tags d'images avec `docker manifest inspect` (linux/amd64, vérifiés le 2026-11-01).

**⚠️ Qwen-Image 2.1 et sa copie Comfy-Org/Qwen-Image-2.1, téléchargée par `download-models.sh`, sont déclarées `other / qwen-research` ; le texte de la licence contient « FOR NON-COMMERCIAL PURPOSES ONLY ». Voir la section « Restrictions d'usage commercial ».**

Les licences sont lues à la ref épinglée dans `versions.env`, `docker-compose.yml` ou `Dockerfile.comfyui`. Quand GitHub renvoie NOASSERTION, la cellule Licence donne le nom de la licence personnalisée et le lien pointe vers l'URL brute du texte.

## Composants de la stack

| Composant | Version | Licence | Lien | Obligation pour intégrateur |
|-----------|---------|---------|------|----------------------------|
| PostgreSQL | 17.11 | PostgreSQL License (texte du fichier COPYRIGHT ; gh api : NOASSERTION) | [COPYRIGHT](https://raw.githubusercontent.com/postgres/postgres/REL_17_11/COPYRIGHT) | Aucune restriction d'usage commercial |
| Redis | 7.4.12 | Redis Source Available License v2 (RSALv2) ou Server Side Public License v1 (SSPLv1), au choix ; gh api : NOASSERTION | [LICENSE.txt](https://raw.githubusercontent.com/redis/redis/7.4.12/LICENSE.txt) | Voir Q3 (RSALv2 et SSPLv1 : restrictions de mise à disposition comme service) |
| Qdrant | v1.20.0 | Apache-2.0 | [LICENSE](https://raw.githubusercontent.com/qdrant/qdrant/v1.20.0/LICENSE) | Aucune restriction d'usage commercial |
| Ollama | 0.40.13 | MIT | [LICENSE](https://raw.githubusercontent.com/ollama/ollama/v0.40.13/LICENSE) | Aucune restriction d'usage commercial |
| llama.cpp | server-cuda-b11206 | MIT | [LICENSE](https://raw.githubusercontent.com/ggml-org/llama.cpp/b11206/LICENSE) | Aucune restriction d'usage commercial |
| LiteLLM | v1.106.6 | MIT hors répertoire enterprise/ (BerriAI Enterprise license, enterprise/LICENSE.md) ; gh api : NOASSERTION | [LICENSE](https://raw.githubusercontent.com/BerriAI/litellm/v1.106.6/LICENSE) | Voir Obligations détaillées (répertoire enterprise/) |
| Open WebUI | v0.13.5 | Open WebUI License : BSD-3-Clause (clause marque) ; gh api : NOASSERTION | [LICENSE](https://raw.githubusercontent.com/open-webui/open-webui/v0.13.5/LICENSE) | Voir clause marque (50 utilisateurs), Q2 |
| n8n | 2.45.6 | Sustainable Use License 1.0, fichiers .ee. sous n8n Enterprise License (LICENSE_EE.md) ; gh api : NOASSERTION | [LICENSE.md](https://raw.githubusercontent.com/n8n-io/n8n/n8n@2.45.6/LICENSE.md) | Distribution gratuite et non commerciale uniquement (voir Q1) |
| Docling | v1.38.2 | MIT | [LICENSE (docling-serve)](https://raw.githubusercontent.com/docling-project/docling-serve/v1.38.2/LICENSE) | Aucune restriction d'usage commercial |
| Kokoro-FastAPI | v0.9.1 | Apache-2.0 | [LICENSE](https://raw.githubusercontent.com/remsky/Kokoro-FastAPI/v0.9.1/LICENSE) | Aucune restriction d'usage commercial |
| Speaches | 0.8.3 | MIT | [LICENSE](https://raw.githubusercontent.com/speaches-ai/speaches/v0.8.3/LICENSE) | Aucune restriction d'usage commercial |
| ClickHouse | 25.12.11.4 | Apache-2.0 | [LICENSE](https://raw.githubusercontent.com/ClickHouse/ClickHouse/v25.12.11.4-stable/LICENSE) | Aucune restriction d'usage commercial |
| RustFS | 1.0.4 | Apache-2.0 | [LICENSE](https://raw.githubusercontent.com/rustfs/rustfs/1.0.4/LICENSE) | Aucune restriction d'usage commercial |
| aws-cli | 2.39.2 | Apache License, Version 2.0 (notice en tête du fichier LICENSE.txt) ; gh api : NOASSERTION | [LICENSE.txt](https://raw.githubusercontent.com/aws/aws-cli/2.39.2/LICENSE.txt) | Aucune restriction d'usage commercial |
| Langfuse | 4.72.0 | MIT Expat hors répertoires ee/ (Langfuse Enterprise license, ee/LICENSE) ; gh api : NOASSERTION | [LICENSE](https://raw.githubusercontent.com/langfuse/langfuse/v4.72.0/LICENSE) | Voir Obligations détaillées (répertoires ee/) |
| SearXNG | 2026.10.30 | AGPL-3.0 | [LICENSE](https://raw.githubusercontent.com/searxng/searxng/1cd13d98d65a58f1126fa5bb5c77e42c0ea625f3/LICENSE) | Voir obligations AGPL (Q4) |
| Portainer CE | 2.45.3 | Zlib | [LICENSE](https://raw.githubusercontent.com/portainer/portainer/2.45.3/LICENSE) | Trois restrictions dans le texte Zlib (voir Obligations détaillées) |
| Caddy | 2.11.7 | Apache-2.0 | [LICENSE](https://raw.githubusercontent.com/caddyserver/caddy/v2.11.7/LICENSE) | Aucune restriction d'usage commercial |
| Obscura | 0.2.5 | Apache-2.0 | [LICENSE](https://raw.githubusercontent.com/h4ckf0r0day/obscura/v0.2.5/LICENSE) | Aucune restriction d'usage commercial (voir Q5) |
| ComfyUI | nightly-20261030 | GPL-3.0 | [LICENSE](https://raw.githubusercontent.com/comfyanonymous/ComfyUI/b5a432157de6b8884f81104cd02926adf4d597e4/LICENSE) | Voir obligations GPL (Q4) |
| Studio vidéo (image construite localement, studio-video/Dockerfile) : HyperFrames CLI | 0.9.38 | Apache-2.0 (package.json) | [npm](https://www.npmjs.com/package/hyperframes/v/0.9.38) | Aucune restriction d'usage commercial. Télémétrie coupée ; commandes cloud refusées par le studio |
| Studio vidéo : earshot | v0.4.1 | MIT | [LICENSE](https://raw.githubusercontent.com/Leonxlnx/earshot/v0.4.1/LICENSE) | Aucune restriction d'usage commercial. Banque de sons fournie avec le paquet |
| Studio vidéo : FFmpeg (build statique BtbN, variante gpl) | n8.0.1 | GPL-3.0 (build « gpl ») | [FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds) | Utilisé sans modification, image construite sur la machine du client (pas de redistribution de binaire par l'intégrateur) ; voir Q4 |
| Studio vidéo : chrome-headless-shell (Chrome for Testing) | stable à la construction | Conditions de Google Chrome for Testing / Chromium (BSD-3-Clause et tiers) | [Chrome for Testing](https://googlechromelabs.github.io/chrome-for-testing/) | Téléchargé à la construction de l'image, non redistribué |
| Voix française (image construite localement, voix-fr/Dockerfile) : paquet neutts | 1.4.1 | Dépôt neuphonic/neutts : NeuTTS Open License v1.0 (fichier LICENSE) | [LICENSE](https://raw.githubusercontent.com/neuphonic/neutts/main/LICENSE) | Voir Q8 (seuil de chiffre d'affaires) |
| Transcription (image construite localement, stt/Dockerfile) : sherpa-onnx | 2.0.3 | Apache-2.0 | [repo](https://github.com/k2-fsa/sherpa-onnx) | Aucune obligation particulière |
| Voix (image construite localement, tts/Dockerfile) : pocket-tts | 4.0.1 | MIT | [repo](https://github.com/kyutai-labs/pocket-tts) | Aucune obligation particulière |
| ComfyUI-Docker (image yanwk/comfyui-boot) | nightly-20261030-b1aa558 | Mulan Public License, Version 2 (Mulan PubL v2) ; gh api : NOASSERTION | [LICENSE](https://raw.githubusercontent.com/YanWenKun/ComfyUI-Docker/b1aa558f82c544b6a5dd0a8cbc56b06897e8e98e/LICENSE) | Voir Obligations détaillées |

- ComfyUI : aucun tag n'est épinglé, l'image déployée est `yanwk/comfyui-boot:nightly-20261030-b1aa558` (`docker-compose.yml`) ; le lien lit LICENSE au dernier commit de master avant le 2026-10-31 (`gh api -X GET repos/Comfy-Org/ComfyUI/commits -f sha=master -f until=2026-10-30T23:59:59Z -f per_page=1` → b5a432157de6b8884f81104cd02926adf4d597e4).
- Docling : le composant déployé est docling-serve (`ghcr.io/docling-project/docling-serve-cu128:v1.38.2`) ; la licence est lue dans docling-project/docling-serve.
- SearXNG : le dépôt n'a pas de tag Git (`git ls-remote --tags https://github.com/searxng/searxng | wc -l` → 0) ; la licence est lue au commit 1cd13d98d65a58f1126fa5bb5c77e42c0ea625f3 de l'image `searxng/searxng:2026.10.30-1cd13d98d`.

## Composants ComfyUI (custom nodes)

| Composant | Version | Licence | Lien | Obligation pour intégrateur |
|-----------|---------|---------|------|----------------------------|
| ComfyUI-Manager | non épinglé (branche main) | GPL-3.0 | [LICENSE.txt](https://raw.githubusercontent.com/Comfy-Org/ComfyUI-Manager/4e4077b0a557d2dbde36b6d5dd30f6dee9f0f641/LICENSE.txt) | Voir obligations GPL (Q4) |
| ComfyUI-GGUF | 6ea2651e | Apache-2.0 | [LICENSE](https://raw.githubusercontent.com/city96/ComfyUI-GGUF/6ea2651e7df66d7585f6ffee804b20e92fb38b8a/LICENSE) | Aucune restriction |
| ComfyUI-KJNodes | 2747d76e | GPL-3.0 | [LICENSE](https://raw.githubusercontent.com/kijai/ComfyUI-KJNodes/2747d76e9855f296e3dabe5ae1d44742c5f7eaff/LICENSE) | Voir obligations GPL (Q4) |
| ComfyUI-VideoHelperSuite | 993082e4 | GPL-3.0 | [LICENSE](https://raw.githubusercontent.com/Kosinkadink/ComfyUI-VideoHelperSuite/993082e4f2473bf4acaf06f51e33877a7eb38960/LICENSE) | Voir obligations GPL (Q4) |
| ComfyUI-LTXVideo | 531512f7 | LTX-2 Community License Agreement ; gh api : NOASSERTION | [LICENSE](https://raw.githubusercontent.com/Lightricks/ComfyUI-LTXVideo/531512f7286963dc7aff1fd8bf5556e95eae03af/LICENSE) | Licence propriétaire, voir conditions |

- Source : `Dockerfile.comfyui`. Aucun fichier du dépôt, hors ce document, ne le référence (`grep -rn 'Dockerfile\.comfyui' . --exclude-dir=.git --exclude=LICENCES.md` → aucune ligne) : `docker-compose.yml` déploie l'image `yanwk/comfyui-boot`.
- ComfyUI-Manager n'y est pas épinglé : le lien lit la branche par défaut main au commit 4e4077b0a557d2dbde36b6d5dd30f6dee9f0f641 (2026-11-01).

## Modèles Hugging Face

Licence = valeurs `license` / `license_name` de l'API Hugging Face (`cardData`), telles quelles (null = champ absent). Base = `base_model` remonté jusqu'au modèle de base.

| Modèle | Licence | Base | Lien |
|--------|---------|------|------|
| unsloth/Inkling-2-Mini-GGUF | apache-2.0 / null | thinkingmachines/Inkling-2-Mini (apache-2.0) | [repo](https://huggingface.co/unsloth/Inkling-2-Mini-GGUF) |
| thinkingmachines/Inkling-2-Mini | apache-2.0 / null | aucun base_model déclaré | [repo](https://huggingface.co/thinkingmachines/Inkling-2-Mini) |
| unsloth/Qwen3.5-9B-GGUF | apache-2.0 / null | Qwen/Qwen3.5-9B (apache-2.0) | [repo](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) |
| Comfy-Org/Qwen-Image-Edit_ComfyUI (qwen_image_edit_2511) | apache-2.0 | Qwen/Qwen-Image-Edit-2511 (apache-2.0) | [repo](https://huggingface.co/Qwen/Qwen-Image-Edit-2511) |
| lightx2v/Qwen-Image-Edit-2511-Lightning | apache-2.0 / null | Qwen/Qwen-Image-Edit-2511 (apache-2.0) | [repo](https://huggingface.co/lightx2v/Qwen-Image-Edit-2511-Lightning) |
| Comfy-Org/ACE-Step-1.5 (DiT BF16, qwen_0.6b_ace15, qwen_4b_ace15, ace_1.5_vae) | apache-2.0 / null | ACE-Step 1.5 (apache-2.0) | [repo](https://huggingface.co/Comfy-Org/ACE-Step-1.5) |
| sjoe1244/ACE-Step-v1.5-xl-turbo-nvfp4 | mit / null | ACE-Step 1.5 XL Turbo (apache-2.0) | [repo](https://huggingface.co/sjoe1244/ACE-Step-v1.5-xl-turbo-nvfp4) |
| unsloth/MiniMax-H3-Image-GGUF (UD-Q4_K_XL), Comfy-Org/MiniMax-H3-Image (VAE), Comfy-Org/MiniMax-H3 (encodeur Qwen3-VL 32B) | other (minimax-h3-image-community-license-agreement) / null | MiniMaxAI/MiniMax-H3-Image | [licence](https://huggingface.co/MiniMaxAI/MiniMax-H3-Image/blob/main/LICENSE) |
| Comfy-Org/stable-audio-3 (stable_audio_3_medium, t5gemma_b_b_ul2) | other / stable-audio-community | Stability AI Community License : usage commercial gratuit sous 1 M$ de chiffre d'affaires annuel (inscription auprès de Stability AI pour un usage commercial), au-delà licence entreprise ; les sons générés appartiennent à l'utilisateur | [repo](https://huggingface.co/Comfy-Org/stable-audio-3) · [licence](https://huggingface.co/stabilityai/stable-audio-open-1.0/blob/main/LICENSE.md) |
| XHToken/Spark-X2.6-4B-GGUF et XHToken/Spark-X2.6-4B-DSpark-GGUF (profil petite-carte, optionnel) | apache-2.0 / null | XHToken/Spark-X2.6-4B (apache-2.0) | [repo](https://huggingface.co/XHToken/Spark-X2.6-4B) |
| LiquidAI/LFM3-VL-2B-GGUF (profil petite-carte, optionnel) | other / lfm1.0 (LFM Open License v1.0) | LiquidAI/LFM3-1.7B-Base | [repo](https://huggingface.co/LiquidAI/LFM3-VL-2B) |
| Qwen/Qwen-Image-2.1 | other / qwen-research | aucun base_model déclaré | [repo](https://huggingface.co/Qwen/Qwen-Image-2.1) |
| Comfy-Org/Qwen-Image-2.1 | other / qwen-research | Qwen/Qwen-Image-2.1 (other / qwen-research) | [repo](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) |
| BennyDaBall/Qwen-Image-2.1-NVFP4 | other / qwen-research-license | Comfy-Org/Qwen-Image-2.1 (other / qwen-research) | [repo](https://huggingface.co/BennyDaBall/Qwen-Image-2.1-NVFP4) |
| neuphonic/neutts-nano-french-q8-gguf (voix-fr ; dépôt soumis à acceptation, HF_TOKEN) | other (NeuTTS Open License v1.0) | neuphonic/neutts-nano-french | [repo](https://huggingface.co/neuphonic/neutts-nano-french-q8-gguf) |
| csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-ultra-int8 (stt ; poids de Moondream post-entraînés sur NVIDIA parakeet-tdt-0.6b-v3, export sherpa-onnx) | cc-by-4.0 | moondream/parakeet-ultra, nvidia/parakeet-tdt-0.6b-v3 | [repo](https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-ultra-int8) |
| kyutai/pocket-tts-without-voice-cloning (tts ; poids non gated, sans clonage de voix) | cc-by-4.0 | Kyutai | [repo](https://huggingface.co/kyutai/pocket-tts-without-voice-cloning) |
| neuphonic/neucodec (voix-fr) | apache-2.0 | aucun base_model déclaré | [repo](https://huggingface.co/neuphonic/neucodec) |
| laion/larger_clap_general et MIT/ast-finetuned-audioset-10-10-0.4593 (earshot, studio-video, téléchargés au premier usage) | apache-2.0 / bsd-3-clause | — | [CLAP](https://huggingface.co/laion/larger_clap_general) · [AST](https://huggingface.co/MIT/ast-finetuned-audioset-10-10-0.4593) |
| ggml-org/bge-m3-Q8_0-GGUF | mit / null | BAAI/bge-m3 (mit / null) | [repo](https://huggingface.co/ggml-org/bge-m3-Q8_0-GGUF) |
| gpustack/bge-reranker-v2-m3-GGUF | apache-2.0 / null | BAAI/bge-reranker-v2-m3 (apache-2.0 / null) | [repo](https://huggingface.co/gpustack/bge-reranker-v2-m3-GGUF) |

## Restrictions d'usage commercial

**⚠️ Licence `other / qwen-research` : le texte contient « FOR NON-COMMERCIAL PURPOSES ONLY » et « without obtaining a separate commercial license ».**

| Dépôt Hugging Face | license | license_name | base_model | Fichiers téléchargés par download-models.sh |
|--------------------|---------|--------------|------------|---------------------------------------------|
| Qwen-Image 2.1 : Qwen/Qwen-Image-2.1 | other | qwen-research | aucun déclaré | 0 |
| Comfy-Org/Qwen-Image-2.1 | other | qwen-research | Qwen/Qwen-Image-2.1 | 4 |
| BennyDaBall/Qwen-Image-2.1-NVFP4 | other | qwen-research-license | Comfy-Org/Qwen-Image-2.1 | 1 (cartes Blackwell uniquement) |

- Valeurs relevées avec `curl -s https://huggingface.co/api/models/<dépôt> | jq '.cardData | {license, license_name, base_model}'`.
- `download-models.sh` (fonction `download_comfyui_models`, active quand `COMPOSE_PROFILES` contient `comfyui`) télécharge ses 5 fichiers depuis Comfy-Org/Qwen-Image-2.1 uniquement (l'ancien dépôt abenzerps/Qwen-Image-2.1-Uncensored-Quantized a été supprimé de Hugging Face le 2026-11-29 et n'est plus utilisé), aucun depuis Qwen/Qwen-Image-2.1 (`grep -c 'huggingface.co/Qwen/' download-models.sh` → 0).
- Texte complet : Qwen RESEARCH LICENSE AGREEMENT, Release Date: September 20, 2026 (https://huggingface.co/Qwen/Qwen-Image-2.1/raw/main/LICENSE). L'article 1.i de ce texte définit Non-Commercial (dernière citation ci-dessous).
- Autres composants dont la licence pose des conditions d'usage ou de distribution : n8n (Q1), Open WebUI (Q2), Redis (Q3), GPL et AGPL (Q4), ComfyUI-LTXVideo, LiteLLM, Langfuse et ComfyUI-Docker (Obligations détaillées).

> "You are granted a non-exclusive, worldwide, non-transferable and royalty-free limited license under our intellectual property or other rights owned by us embodied in the Materials to use, reproduce, distribute, copy, create derivative works of, and make modifications to the Materials FOR NON-COMMERCIAL PURPOSES ONLY." — source: https://huggingface.co/Qwen/Qwen-Image-2.1/raw/main/LICENSE
> "You shall not use the Materials for any commercial purpose without obtaining a separate commercial license from us." — source: https://huggingface.co/Qwen/Qwen-Image-2.1/raw/main/LICENSE
> "If you wish to use the Materials commercially, you shall request a license from us at model-business@notice.qwencloud.com." — source: https://huggingface.co/Qwen/Qwen-Image-2.1/raw/main/LICENSE
> ""Non-Commercial" shall mean for research or evaluation purposes only." — source: https://huggingface.co/Qwen/Qwen-Image-2.1/raw/main/LICENSE

## Obligations détaillées

Les clauses de n8n, d'Open WebUI, de Redis, de la GPL, de l'AGPL, d'Obscura et des modèles sont citées dans « Restrictions d'usage commercial » et dans « Questions d'intégrateur ». Ci-dessous : les autres textes.

### LTX-2 Community License

- ComfyUI-LTXVideo au commit 531512f7 : LTX-2 Community License Agreement (date du texte : January 5, 2026) ; `gh api` : NOASSERTION.

> "By using or distributing any portion or element of LTX-2, you agree to be bound by this Agreement." — source: https://raw.githubusercontent.com/Lightricks/ComfyUI-LTXVideo/531512f7286963dc7aff1fd8bf5556e95eae03af/LICENSE

### Portainer CE — Zlib

- `gh api -X GET repos/portainer/portainer/license -f ref=2.45.3 --jq .license.spdx_id` → Zlib.

> "Permission is granted to anyone to use this software for any purpose, including commercial applications, and to alter it and redistribute it freely, subject to the following restrictions:" — source: https://raw.githubusercontent.com/portainer/portainer/2.45.3/LICENSE
> "The origin of this software must not be misrepresented; you must not claim that you wrote the original software." — source: https://raw.githubusercontent.com/portainer/portainer/2.45.3/LICENSE
> "Altered source versions must be plainly marked as such, and must not be misrepresented as being the original software." — source: https://raw.githubusercontent.com/portainer/portainer/2.45.3/LICENSE
> "This notice may not be removed or altered from any source distribution." — source: https://raw.githubusercontent.com/portainer/portainer/2.45.3/LICENSE

### LiteLLM, Langfuse, n8n : parties hors licence principale

- LiteLLM `v1.106.6` : le fichier LICENSE annonce que le contenu du répertoire enterprise/ relève de la licence définie dans enterprise/LICENSE ; au tag, le répertoire existe (`gh api "repos/BerriAI/litellm/contents/enterprise?ref=v1.106.6" --jq '.[].name'` liste LICENSE.md) et la licence s'intitule BerriAI Enterprise license. Contenu de l'image `ghcr.io/berriai/litellm:v1.106.6` : non vérifié.
- Langfuse `v4.72.0` : le contenu des répertoires ee/ relève de `ee/LICENSE` (Langfuse Enterprise license). Contenu des images : non vérifié.
- n8n `n8n@2.45.6` : les fichiers dont le nom contient .ee. ne sont pas sous la Sustainable Use License et relèvent de la n8n Enterprise License (LICENSE_EE.md). Contenu de l'image `docker.n8n.io/n8nio/n8n:2.45.6` : non vérifié.

> "Content outside of the above mentioned directories or restrictions above is available under the MIT license as defined below." — source: https://raw.githubusercontent.com/BerriAI/litellm/v1.106.6/LICENSE
> "Subject to the foregoing, it is forbidden to copy, merge, publish, distribute, sublicense, and/or sell the Software." — source: https://raw.githubusercontent.com/BerriAI/litellm/v1.106.6/enterprise/LICENSE.md
> "Certain parts of the periphery of Langfuse are commercially licensed and governed by this Enterprise License." — source: https://raw.githubusercontent.com/langfuse/langfuse/v4.72.0/ee/LICENSE
> "Source code files that contain ".ee." in their filename or ".ee" in their dirname are NOT licensed under the Sustainable Use License." — source: https://raw.githubusercontent.com/n8n-io/n8n/n8n@2.45.6/LICENSE.md

### ComfyUI-Docker (image yanwk/comfyui-boot) — Mulan PubL v2

- `yanwk/comfyui-boot:nightly-20261030-b1aa558` (`docker-compose.yml`) : la description Docker Hub (`curl -s https://hub.docker.com/v2/repositories/yanwk/comfyui-boot/ | jq -r .full_description | head -3`) renvoie vers `https://github.com/YanWenKun/ComfyUI-Docker` ; `b1aa558` est un commit de ce dépôt (`gh api repos/YanWenKun/ComfyUI-Docker/commits/b1aa558 --jq .sha` → b1aa558f82c544b6a5dd0a8cbc56b06897e8e98e).
- `gh api -X GET repos/YanWenKun/ComfyUI-Docker/license -f ref=b1aa558f82c544b6a5dd0a8cbc56b06897e8e98e` → NOASSERTION, fichier `LICENSE` (texte chinois et anglais, Mulan Public License, Version 2) : c'est la licence du dépôt qui construit l'image, pas celle de ComfyUI (GPL-3.0, voir Q4).

> "Distribute (or Distribution) means the act of making the Contribution or Derivative Work available to others through any medium, and using the Contribution or Derivative Work to provide online services to users, such as the act of providing online services through a cloud service platform built using Contributions or Derivative Works." — source: https://raw.githubusercontent.com/YanWenKun/ComfyUI-Docker/b1aa558f82c544b6a5dd0a8cbc56b06897e8e98e/LICENSE

## Questions d'intégrateur

### Q1 n8n

- Licence lue au tag `n8n@2.45.6`, fichier `LICENSE.md` : Sustainable Use License, Version 1.0 (`gh api` : NOASSERTION).
- Usage pour ses propres besoins internes : la section Limitations n'autorise l'usage ou la modification que pour les besoins métier internes de l'utilisateur, ou pour un usage non commercial ou personnel (première citation).
- Distribution à des tiers : la même section ne l'autorise que si elle est gratuite et à des fins non commerciales (deuxième citation).
- Le contenu qui n'est pas exclu relève de la Sustainable Use License (troisième citation) ; la section No Other Rights exclut toute licence autre que celles expressément accordées (quatrième citation).
- Ce que le texte ne tranche pas : le cas d'un intégrateur qui exploite n8n pour un client. introuvable : aucune occurrence, insensible à la casse, de integrator, consult, customer, client, resell, host, saas ; commande : `curl -s https://raw.githubusercontent.com/n8n-io/n8n/n8n@2.45.6/LICENSE.md | grep -c -i -E 'integrator|consult|customer|client|resell|host|saas'` → 0.

> "You may use or modify the software only for your own internal business purposes or for non-commercial or personal use." — source: https://raw.githubusercontent.com/n8n-io/n8n/n8n@2.45.6/LICENSE.md
> "You may distribute the software or provide it to others only if you do so free of charge for non-commercial purposes." — source: https://raw.githubusercontent.com/n8n-io/n8n/n8n@2.45.6/LICENSE.md
> "Content outside of the above mentioned files or restrictions is available under the "Sustainable Use License" as defined below." — source: https://raw.githubusercontent.com/n8n-io/n8n/n8n@2.45.6/LICENSE.md
> "These terms do not imply any licenses other than those expressly granted in these terms." — source: https://raw.githubusercontent.com/n8n-io/n8n/n8n@2.45.6/LICENSE.md

#### FAQ officielle de n8n (lue le 2026-12-06)

La FAQ de la licence (<https://docs.n8n.io/n8n-community-license/community-license/license-faq.md>) répond au cas de l'intégrateur que le texte ne tranche pas. Critère : **qui peut créer ou modifier les workflows**, pas le nombre de clients ni le chiffre d'affaires.

> "Consulting and automation services are explicitly permitted under the Sustainable Use License. The key condition is that n8n remains your internal tool, where clients receive outputs, not access."

> "Can I install and manage n8n on a client's own server? Yes, provided that you are not *also* hosting for them."

Application à la stack :

| Cas | Verdict de la FAQ | Condition dans la stack |
|---|---|---|
| Stack installée **chez le client** (son serveur), workflows faits et maintenus par nous, facturés en prestation | autorisé | ne pas *aussi* héberger n8n pour ce client |
| Instance hébergée **sur notre machine** pour un client | autorisé si le client ne reçoit que les résultats | le client n'a **aucun compte n8n** ; l'outil `n8n_automation` est réservé aux admins (`acces: admin`) ; l'interface `automatisation.<domaine>` reste protégée par le compte propriétaire n8n, jamais donné au client |
| Le client crée ou modifie lui-même des workflows n8n | **interdit** sans licence commerciale | ne jamais lui ouvrir l'éditeur n8n |
| Stack vendue comme produit avec n8n chez le client | zone grise selon la FAQ (exemple « document processing tool ») : « Confirm your architecture with license@n8n.io before launch » | **écrire à license@n8n.io** avant le premier client payant (programme partenaire multi-instances en préparation chez n8n) |

### Q2 Open WebUI

- Licence lue au tag `v0.13.5` (fichier identique a v0.12.5 : sha256 5f1bd74c48bf13ab), fichier `LICENSE` : Open WebUI License (`gh api` : NOASSERTION) ; clauses 1 à 3 : redistribution du code source et en binaire, non-utilisation des noms du titulaire et des contributeurs pour promouvoir les produits dérivés sans permission écrite préalable ; clause 4 : marque.
- Clause 4 : interdit d'altérer, retirer, masquer ou remplacer la marque « Open WebUI » dans tout déploiement ou distribution, sauf trois exceptions (citation ci-dessous).
- Seuil de l'exception (i) : le nombre total d'utilisateurs finaux (personnes physiques ayant un accès direct à l'application) ne dépasse pas cinquante (50) sur toute période glissante de trente (30) jours ; exception (ii) : permission écrite préalable du titulaire ; exception (iii) : licence entreprise dûment signée.
- Dans ce dépôt : aucun réglage de marque n'est défini ; commande : `grep -rn -i -E 'WEBUI_NAME|favicon|custom\.css' . --exclude-dir=.git --exclude=LICENCES.md | wc -l` → 0.

> "Notwithstanding any other provision of this License, and as a material condition of the rights granted herein, licensees are strictly prohibited from altering, removing, obscuring, or replacing any "Open WebUI" branding, including but not limited to the name, logo, or any visual, textual, or symbolic identifiers that distinguish the software and its interfaces, in any deployment or distribution, except in the following circumstances: (i) deployments or distributions where the total number of end users (defined as individual natural persons with direct access to the application) does not exceed fifty (50) within any rolling thirty (30) day period; (ii) the licensee has obtained specific prior written permission from the copyright holder; or (iii) where the licensee has obtained a duly executed enterprise license expressly permitting such modification." — source: https://raw.githubusercontent.com/open-webui/open-webui/v0.13.5/LICENSE

### Q3 Redis

- Licence lue au tag `7.4.12`, fichier `LICENSE.txt` (`gh api` : NOASSERTION) : double licence Redis Source Available License v2 (RSALv2) ou Server Side Public License v1 (SSPLv1), au choix de l'utilisateur (première citation).
- RSALv2, section Limitations : interdit de mettre à disposition de tiers la fonctionnalité du Software ou d'une version modifiée comme service, ou de la distribuer de façon à la rendre disponible à des tiers ; le paragraphe suivant précise ce que couvre cette mise à disposition (deuxième et troisième citations).
- SSPLv1, article 13 « Offering the Program as a Service » : mettre la fonctionnalité du Program à disposition de tiers comme service impose de rendre le Service Source Code disponible par téléchargement réseau, à tous, sans frais, sous les termes de la licence (quatrième citation).
- Dans ce dépôt : image `redis:7.4.12` (`versions.env`), service `redis` avec `expose: "6379"` et sans clé `ports` (`docker-compose.yml`) ; si cet usage entre dans les textes cités n'est pas tranché ici.
- Alternative libre citée : Valkey (valkey-io/valkey), tag `8.1.11` ; `docker manifest inspect valkey/valkey:8.1.11` → code 0, linux/amd64 présent ; licence lue dans `COPYING` (pas de fichier LICENSE à la racine du tag) : BSD-3-Clause, ligne `SPDX-License-Identifier: BSD-3-Clause` (texte de la licence : cinquième citation) ; le README du tag décrit l'origine du projet (sixième citation) ; compatibilité technique avec les clients de la stack non testée.

> "Starting on March 20th, 2024, Redis follows a dual-licensing model with all Redis project code contributions under version 7.4 and subsequent releases governed by the Redis Software Grant and Contributor License Agreement. After this date, contributions are subject to the user's choice of the Redis Source Available License v2 (RSALv2) or the Server Side Public License v1 (SSPLv1), as follows:" — source: https://raw.githubusercontent.com/redis/redis/7.4.12/LICENSE.txt
> "You may not make the functionality of the Software or a Modified version available to third parties as a service or distribute the Software or a Modified version in a manner that makes the functionality of the Software available to third parties." — source: https://raw.githubusercontent.com/redis/redis/7.4.12/LICENSE.txt
> "Making the functionality of the Software or Modified version available to third parties includes, without limitation, enabling third parties to interact with the functionality of the Software or Modified version in distributed form or remotely through a computer network, offering a product or service, the value of which entirely or primarily derives from the value of the Software or Modified version, or offering a product or service that accomplishes for users the primary purpose of the Software or Modified version." — source: https://raw.githubusercontent.com/redis/redis/7.4.12/LICENSE.txt
> "If you make the functionality of the Program or a modified version available to third parties as a service, you must make the Service Source Code available via network download to everyone at no charge, under the terms of this License." — source: https://raw.githubusercontent.com/redis/redis/7.4.12/LICENSE.txt
> "Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:" — source: https://raw.githubusercontent.com/valkey-io/valkey/8.1.11/COPYING
> "This project was forked from the open source Redis project right before the transition to their new source available licenses." — source: https://raw.githubusercontent.com/valkey-io/valkey/8.1.11/README.md

### Q4 GPL et AGPL

- Licences lues : ComfyUI = GPL-3.0 (`gh api` : GPL-3.0), SearXNG = AGPL-3.0 (`gh api` : AGPL-3.0) ; les deux séries de citations ci-dessous commencent par le titre officiel de chaque texte.
- Installer et exécuter sans modifier : l'article 2 « Basic Permissions » de la GPL-3.0 et de l'AGPL-3.0 contient la même phrase sur l'exécution du programme non modifié ; l'article 0 « Definitions » de la GPL-3.0 exclut du « convey » la simple interaction par réseau sans transfert de copie.
- Livrer une image Docker construite par nous : GPL-3.0 article 4 « Conveying Verbatim Copies », article 5 « Conveying Modified Source Versions » (alinéa c : licence de l'ensemble) et article 6 « Conveying Non-Source Forms » (Corresponding Source) ; l'AGPL-3.0 porte les mêmes numéros et titres pour 4, 5 et 6.
- AGPL-3.0 article 13 « Remote Network Interaction; Use with the GNU General Public License » : l'obligation vise le cas « if you modify the Program » (dernière citation) ; l'article 13 de la GPL-3.0 s'intitule « Use with the GNU Affero General Public License ».
- Dans ce dépôt : `docker-compose.yml` ne contient aucune clé `build:` (`grep -c -E '^\s+build:' docker-compose.yml` → 0), SearXNG et ComfyUI y sont des images tierces, `Dockerfile.comfyui` n'est référencé nulle part (`grep -rn 'Dockerfile\.comfyui' . --exclude-dir=.git --exclude=LICENCES.md` → aucune ligne). introuvable : le mot docker dans les deux textes (`curl -s https://raw.githubusercontent.com/comfyanonymous/ComfyUI/b5a432157de6b8884f81104cd02926adf4d597e4/LICENSE | grep -c -i docker` → 0 ; `curl -s https://raw.githubusercontent.com/searxng/searxng/1cd13d98d65a58f1126fa5bb5c77e42c0ea625f3/LICENSE | grep -c -i docker` → 0) : ces textes ne tranchent pas le cas d'une image Docker.

> "GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007" — source: https://raw.githubusercontent.com/comfyanonymous/ComfyUI/b5a432157de6b8884f81104cd02926adf4d597e4/LICENSE
> "This License explicitly affirms your unlimited permission to run the unmodified Program." — source: https://raw.githubusercontent.com/comfyanonymous/ComfyUI/b5a432157de6b8884f81104cd02926adf4d597e4/LICENSE
> "Mere interaction with a user through a computer network, with no transfer of a copy, is not conveying." — source: https://raw.githubusercontent.com/comfyanonymous/ComfyUI/b5a432157de6b8884f81104cd02926adf4d597e4/LICENSE
> "You may convey verbatim copies of the Program's source code as you receive it, in any medium, provided that you conspicuously and appropriately publish on each copy an appropriate copyright notice; keep intact all notices stating that this License and any non-permissive terms added in accord with section 7 apply to the code; keep intact all notices of the absence of any warranty; and give all recipients a copy of this License along with the Program." — source: https://raw.githubusercontent.com/comfyanonymous/ComfyUI/b5a432157de6b8884f81104cd02926adf4d597e4/LICENSE
> "You must license the entire work, as a whole, under this License to anyone who comes into possession of a copy." — source: https://raw.githubusercontent.com/comfyanonymous/ComfyUI/b5a432157de6b8884f81104cd02926adf4d597e4/LICENSE
> "You may convey a covered work in object code form under the terms of sections 4 and 5, provided that you also convey the machine-readable Corresponding Source under the terms of this License, in one of these ways:" — source: https://raw.githubusercontent.com/comfyanonymous/ComfyUI/b5a432157de6b8884f81104cd02926adf4d597e4/LICENSE
> "GNU AFFERO GENERAL PUBLIC LICENSE Version 3, 19 November 2007" — source: https://raw.githubusercontent.com/searxng/searxng/1cd13d98d65a58f1126fa5bb5c77e42c0ea625f3/LICENSE
> "This License explicitly affirms your unlimited permission to run the unmodified Program." — source: https://raw.githubusercontent.com/searxng/searxng/1cd13d98d65a58f1126fa5bb5c77e42c0ea625f3/LICENSE
> "Notwithstanding any other provision of this License, if you modify the Program, your modified version must prominently offer all users interacting with it remotely through a computer network (if your version supports such interaction) an opportunity to receive the Corresponding Source of your version by providing access to the Corresponding Source from a network server at no charge, through some standard or customary means of facilitating copying of software." — source: https://raw.githubusercontent.com/searxng/searxng/1cd13d98d65a58f1126fa5bb5c77e42c0ea625f3/LICENSE

### Q5 Obscura

- Dépôt source : https://github.com/h4ckf0r0day/obscura (`gh api repos/h4ckf0r0day/obscura` : description « The headless browser for AI agents and web scraping », branche par défaut main, non archivé, non fork) ; la description Docker Hub de `h4ckf0r0day/obscura` renvoie vers ce dépôt.
- Version déployée : image `h4ckf0r0day/obscura:0.2.5` (`versions.env`) ; tag Git `v0.2.5` ; `docker manifest inspect h4ckf0r0day/obscura:0.2.5` → code 0, linux/amd64 et linux/arm64.
- Licence : Apache-2.0 (`gh api -X GET repos/h4ckf0r0day/obscura/license -f ref=v0.2.5` → Apache-2.0, fichier `LICENSE`) ; le Cargo.toml du tag déclare `license = "Apache-2.0"` et le README, section License, indique « Apache 2.0 ».
- Le fichier LICENSE est le texte Apache License, Version 2.0, January 2004, avec le champ `Copyright [yyyy] [name of copyright owner]` de l'annexe non rempli ; `gh api "repos/h4ckf0r0day/obscura/contents/?ref=v0.2.5" --jq '.[].name' | grep -c -i notice` → 0 (aucun fichier NOTICE à la racine).

> "Licensed under the Apache License, Version 2.0" — source: https://raw.githubusercontent.com/h4ckf0r0day/obscura/v0.2.5/LICENSE
> "Subject to the terms and conditions of this License, each Contributor hereby grants to You a perpetual, worldwide, non-exclusive, no-charge, royalty-free, irrevocable copyright license to reproduce, prepare Derivative Works of, publicly display, publicly perform, sublicense, and distribute the Work and such Derivative Works in Source or Object form." — source: https://raw.githubusercontent.com/h4ckf0r0day/obscura/v0.2.5/LICENSE

### Q6 Modèles de chat GGUF (depuis le 2026-12-01)

- Les modèles DavidAU (« Uncensored / Heretic », garde-fous retirés) ne sont plus utilisés : `download-models.sh` télécharge `unsloth/Inkling-2-Mini-GGUF` (palier L) ou `unsloth/Qwen3.5-9B-GGUF` (paliers M et S), tous deux apache-2.0, bases thinkingmachines/Inkling-2-Mini et Qwen/Qwen3.5-9B (apache-2.0).
- Licences relevées avec `curl -s https://huggingface.co/api/models/<dépôt>` (cardData.license) le 2026-12-01.

> "Licensed under the Apache License, Version 2.0" — source: https://huggingface.co/Qwen/Qwen3.8-27B/raw/main/LICENSE
> "Licensed under the Apache License, Version 2.0" — source: https://huggingface.co/Qwen/Qwen3.5-9B/raw/main/LICENSE
> "You are granted a non-exclusive, worldwide, non-transferable and royalty-free limited license under our intellectual property or other rights owned by us embodied in the Materials to use, reproduce, distribute, copy, create derivative works of, and make modifications to the Materials FOR NON-COMMERCIAL PURPOSES ONLY." — source: https://huggingface.co/Qwen/Qwen-Image-2.1/raw/main/LICENSE

À faire valider par un juriste.


### Q7 LFM3-VL-2B (profil petite-carte, optionnel)

- Licence LFM Open License v1.0 (texte : https://huggingface.co/LiquidAI/LFM3-VL-2B/raw/main/LICENSE), relevée le 2026-12-01.
- Article 5 « Commercial Use Limitation » : l'usage commercial n'est accordé qu'aux entités dont le chiffre d'affaires annuel est inférieur au seuil (« Threshold » : 10 millions de dollars US). Une entité au-delà du seuil n'est pas licenciée pour un usage commercial.
- Conséquence : à vérifier pour l'intégrateur ET pour chaque client qui fait tourner le modèle. Le profil `petite-carte` n'est pas activé par défaut.

### Q8 Voix française NeuTTS (service voix-fr) et musique du studio vidéo

- Licence NeuTTS Open License v1.0 (texte : https://raw.githubusercontent.com/neuphonic/neutts/main/LICENSE, « Last Updated: 11 December 2025 »), relevée le 2026-12-01.
- Article 1 : « "Threshold" shall mean annual revenue of 5 million United States dollars ($5,000,000) or more. » Article 5 : l'usage commercial du modèle, de ses dérivés **et de ses sorties** (« Outputs », donc les voix off produites) n'est accordé que si l'entité qui l'utilise ne dépasse pas ce seuil ; au-delà, une licence payante de Neuphonic est nécessaire.
- Conséquence : à vérifier pour l'intégrateur ET pour chaque client qui fait tourner la voix (chiffre d'affaires annuel < 5 M$). Au-delà : la voix off du studio se replie sur Kokoro (Apache-2.0, `hyperframes tts --voice ff_siwis`), à indiquer au client.
- Le dépôt Hugging Face est soumis à acceptation : le client (ou l'intégrateur) accepte la licence avec son compte et renseigne `HUGGING_FACE_TOKEN` dans `.env`. Les sorties sont tatouées (watermark Perth) par la bibliothèque.
- Musique Openverse : licences CC0 ou CC BY par défaut. CC BY impose de **créditer l'auteur** là où la vidéo est publiée : le studio écrit le crédit dans `assets/CREDITS.md` et l'agent le rappelle dans son rapport de livraison.

### Q9 Transcription (stt) et voix (tts)

- **Attribution obligatoire (CC BY 4.0)** : Parakeet — « NVIDIA parakeet-tdt-0.6b-v3 » (NVIDIA) post-entraîné en « Parakeet Ultra » (Moondream), export sherpa-onnx de csukuangfj ; Pocket TTS — « Pocket TTS » (Kyutai). À citer dans toute documentation ou page « à propos » livrée aux clients.
- Usage commercial autorisé pour les deux. Pocket TTS : usages interdits par Kyutai = usurpation de voix ou clonage sans consentement, désinformation, contenus illicites. Cette stack n'utilise que les poids **sans clonage** et n'accepte que les voix du catalogue : aucun clonage possible par l'API.
- Les voix du catalogue Kyutai (estelle, etc.) ont chacune leur propre licence : https://huggingface.co/kyutai/tts-voices (à relire avant de proposer une autre voix qu'estelle à un client).
- Relevé le 2026-12-07.

## MiniMax H3 Image (`COMFYUI_H3_IMAGE=true`, actif par défaut : génération d'images de la stack)

Licence : MiniMax-H3-Image Community License Agreement. Le GGUF, le VAE et l'encodeur de texte sont des dérivés du modèle, soumis à la même licence.

- Au-delà du seuil de chiffre d'affaires ou pour une mise à disposition à des tiers, une **autorisation écrite de MiniMax** est requise (section IV de la licence ; formulaire : <https://platform.minimax.io/console/license>). Le propriétaire de la machine déclare en avoir reçu une ; la pièce est à conserver hors du dépôt.
- Afficher « MiniMax-H3-Image » dans l'interface qui en expose les résultats, respecter le territoire applicable et les garde-fous demandés pour la génération destinée à des tiers : relire le texte de la licence avant d'ouvrir le modèle à d'autres utilisateurs.
- Le modèle est le générateur d'images par défaut : workflow `comfyui/workflows/text-to-image.json`, outil `comfyui_images` et génération native d'Open WebUI. Qwen-Image 2.1 (`image-qwen-2-1.json`) reste téléchargé en repli, mais sa licence est non commerciale.
