# TODO — suite du 1er déploiement client (2026-11-29)

Légende : [x] fait et vérifié · [ ] à faire · [?] décision Kévin

## 1. Embeddings / RAG — FAIT
- [x] `embeddinggemma` (768d) retiré de la config LiteLLM et de `.env` (EMBED_MODEL vide par défaut).
      Reste commenté dans `config/litellm/config.yaml` pour les déploiements existants en 768d.
- [x] `RAG_EMBEDDING_MODEL` par défaut = `bge-m3` (était `embeddinggemma`).
- [x] Reranker exposé dans LiteLLM : `bge-reranker-v2-m3` via le fournisseur `jina_ai`
      (poste sur `/v1/rerank`, payload `{model, query, documents}` → `{results:[{index, relevance_score}]}`
      = contrat llama.cpp ; `cohere/` posterait sur `/v2/rerank`, incompatible).
- [x] Ollama conservé : il sert toujours au modèle de décision n8n (`DECISION_MODEL`).

## 2. Open WebUI — FAIT
- [x] Modèle principal renommé « Mon agent principal » (`WEBUI_MAIN_MODEL_NAME` pour changer le libellé).
- [x] Modèles d'embeddings masqués du sélecteur (`is_active=false` sur des modèles « workspace »).
- [x] `IMG_OPENWEBUI` 0.12.5 → 0.13.5, testé en VM : migrations de base OK, scripts MCP et
      renommage rejoués, **24/24 tests** de `test-stack.sh` au vert. Licence identique (sha256).

## 3. Portainer / n8n — FAIT
- [x] Compte admin Portainer créé automatiquement (`POST /api/users/admin/init` + en-tête `X-Setup-Token`
      lu dans les logs). Fini l'écran « New Portainer installation » et le blocage « timed out » à 5 min.
- [x] Compte propriétaire n8n créé automatiquement (`POST /rest/owner/setup`).
- [x] Récap de fin d'install avec adresses **et** identifiants de chaque service (`./stack identifiants`).

## 4. SearXNG — FAIT
- [x] Config perso de Kévin portée (272 moteurs, 176 désactivés) dans `config/searxng/settings.yml`.
      `secret_key` neutralisé : il vient de `${SEARXNG_SECRET}` (l'env prime sur le yaml dans SearXNG).
      `debug` et `enable_metrics` repassés à false (le fichier source était en mode dev).
- [x] Vérifié en VM : healthy, recherche « meteo paris » → 40 résultats (google cse, brave).

## 5. Versions des images — décision appliquée
- [x] **Pas de `latest`** : tout reste figé dans `versions.env`, avec le tag exact de chaque image.
- [x] Montée de version outillée : `./stack update` (sauvegarde de `versions.env`, pull, recréation,
      `test-stack.sh`, **rollback automatique** si le test de santé échoue) et `--dry-run` pour simuler.
- [x] Contrôle mensuel automatique posé (job OpenClaw `64e5b7b9-335e-40f9-88ac-d07cd95e777b`,
      cron `17 9 1 * *` Europe/Paris) : `scripts/monthly-version-check.sh` — lecture seule,
      compare chaque image de `versions.env` aux tags des registres et signale les versions
      plus récentes. Aucun changement appliqué, aucun conteneur touché.

## 6. Modèle principal — Inkling-2-Mini (à faire)
- [ ] Remplacer le modèle principal (actuellement Qwen3.5-9B, alias `chat`) par **Inkling-2-Mini**
      (`https://huggingface.co/unsloth/Inkling-2-Mini-GGUF`, licence Apache-2.0, ~2,4 k downloads).
      Quantifs disponibles : UD-IQ1_M (8,0 Go) … UD-Q4_K_M (16,6 Go) … UD-Q8_K_XL (22,9 Go).
- [ ] **⚠️ BLOQUANT VÉRIFIÉ** : l'architecture du GGUF est `inkling2_loop`, qui n'existe que dans la
      PR llama.cpp **#32695 (ouverte, non mergée)** — l'image `ghcr.io/ggml-org/llama.cpp:server-cuda-b11206`
      utilisée par la stack contient **0 occurrence de « inkling »** dans son binaire `llama-server`.
      → impossible de le charger en l'état : il faut une image llama.cpp buildée depuis la PR,
      ou attendre le merge. **Décision à prendre avant de|下载.**
- [ ] Le modèle principal affiche un mauvais libellé (« OpenRouter », « Claude Sonnet 4 ») dans les
      interfaces : le nom vient du catalogue de l'UI, pas de la stack. Le renommage du modèle
      (`Mon agent principal`) et le changement de modèle ci-dessus règlent le fond du problème.

## 7. Reste de la session
- [x] Archive de transfert régénérée (`~/Docker_stack_universelle-transfer.tar.gz`, sans `data/` ni `.env`).
- [x] `.gitignore` durci (`.env.*` sauf `.env.example`) + backup `.env` sorti du dossier du dépôt.
- [x] Commits poussés sur `main` (branche de déploiement client).
- [ ] **Génération d'image NVFP4 à tester en vrai** : l'image ComfyUI de la stack est
      **linux/amd64 uniquement** (le DGX est arm64) → à tester sur une machine client x86_64
      avec carte Blackwell. `BennyDaBall/Qwen-Image-2.1-NVFP4` (4,2 Go) est le modèle retenu ;
      `./stack modele-image int8` reste le repli universel.
