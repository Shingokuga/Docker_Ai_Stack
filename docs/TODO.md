# TODO — retours du 1er déploiement client (2026-11-29)

Légende : [ ] à faire · [?] décision Kévin attendue

## 1. Embeddings / RAG
- [?] **Supprimer embeddinggemma** (768d, Ollama) de la config LiteLLM, du .env (`EMBED_MODEL`) et du `ollama pull`.
      Le RAG utilise déjà bge-m3 (1024d) + bge-rerank. Ollama sert encore au modèle de décision n8n `DECISION_MODEL=kev:9b` :
      garder Ollama pour ça seul, ou le retirer aussi ?
- [ ] Défaut de `RAG_EMBEDDING_MODEL` dans docker-compose.yml : `embeddinggemma` -> `bge-m3`.
- [?] **Reranker dans LiteLLM** : aujourd'hui Open WebUI appelle bge-rerank en direct (`http://bge-rerank:8080/v1/rerank`), sans passer par LiteLLM.
      L'exposer aussi dans LiteLLM (`/rerank`) pour n8n / API client + traces Langfuse ?

## 2. Open WebUI
- [ ] Renommer le modèle `chat` en **« Mon agent principal »** (nom affiché, réglé par configure-openwebui.sh ; l'id technique reste `chat`).
- [ ] Masquer les modèles d'embeddings (`bge-m3`, `embeddinggemma`) du sélecteur de chat.
- [ ] Monter `IMG_OPENWEBUI` 0.12.5 -> dernière version (0.13.x), après test en VM (migrations de base).

## 3. Portainer
- [ ] Créer le compte admin **automatiquement** à l'install (API `POST /api/users/admin/init`, pas besoin de Playwright),
      mot de passe généré dans le .env (`PORTAINER_ADMIN_PASSWORD`) et affiché dans le récap.
      Supprime l'écran « New Portainer installation » et le blocage « timed out » au bout de 5 min.

- [ ] Créer aussi le compte propriétaire **n8n** automatiquement (aujourd'hui : écran de création au 1er accès, l'install ne le fait pas).
      Même principe que Portainer : mot de passe généré dans le .env, affiché dans le récap.
- [x] Récap de fin d'install avec adresses + identifiants de chaque service (fait : scripts/show-credentials.sh, relançable par ./stack identifiants).
      Affiche déjà PORTAINER_ADMIN_PASSWORD dès que cette variable existe dans le .env.

## 4. SearXNG
- [ ] Reprendre la config de Kévin (Montage_docker_stack, 2710 lignes, 272 moteurs) **sans copier le fichier tel quel** :
      il contient des secrets (secret_key, clés de moteurs). Garder la sélection de moteurs/formats, mettre les secrets en variables .env.

## 5. Versions des images (latest ou figées ?)
- [?] Recommandation : **ne pas mettre `latest`** (chaque client aurait une version différente, mises à jour non testées, retour arrière impossible).
      À la place : versions figées dans versions.env + montée de version régulière testée en VM, puis `./stack update` chez les clients
      (commande déjà présente : vérifie les nouvelles versions, option `--same-major-only`, retour arrière).
      Option : un contrôle mensuel automatique qui propose les montées de version.

## 6. Reste de la session
- [ ] Pousser les commits locaux sur GitHub (ed65d23 -> 7a4a1df, non poussés).
- [ ] Tester la vraie génération d'image NVFP4 dans ComfyUI.
