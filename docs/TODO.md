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

## 6. Modèle principal — Inkling-2-Mini
- [x] **Inkling-2-Mini est le modèle principal du backend vLLM** (Kevin, 2026-11-29), pour toute carte dont
      le budget vLLM (60 % de la VRAM) le permet : dépôt officiel `thinkingmachines/Inkling-2-Mini`
      (Apache-2.0, non gated, MoE 26B / 3,5B actifs, NVFP4 natif, 20,2 Go, speculator DSpark inclus
      dans `mtp.safetensors`). Config : `config/vllm/inkling.yaml` (recette officielle
      https://recipes.vllm.ai/thinkingmachines/Inkling-2-Mini) : `--reasoning-parser inkling`,
      `--tool-call-parser inkling`, `--speculative-config dspark` (7 tokens).
      Sélection : voir `scripts/vllm_models.py` (Inkling si ça tient, sinon Qwen3.5 9B puis 4B).
      Inkling a besoin d'environ 40 Go de budget à 32K de contexte x 3 requêtes (estimation prudente),
      soit une carte d'environ 67 Go ; à 16K de contexte, environ 51 Go de carte.
- [x] **Image vLLM : nightly figée par empreinte** (`versions.env`, `IMG_VLLM`). Inkling exige vLLM >= 0.35,
      pas encore publié (dernière release : v0.34.0). À remplacer par `vllm/vllm-openai:v0.35.x` dès sa sortie.
- [ ] **NON vérifié en exécution** : le service vllm n'a jamais démarré (hôte de test arm64, sans carte).
      Le nightly exige un pilote NVIDIA qui supporte CUDA 13.x : à contrôler sur le serveur.
      Cartes vérifiées par Thinking Machines : GB200, B300, GB300, H100, H200, DGX Spark. Les RTX 50xx /
      RTX PRO (Blackwell grand public, SM120) ne sont PAS dans cette liste.
- [x] **Côté llama.cpp (GGUF)** : toujours bloqué — l'architecture `inkling2_loop` n'existe que dans la PR
      llama.cpp #32695 (non mergée). Le repli llama.cpp reste sur le modèle GGUF Qwen existant.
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

## 8. Agents Open WebUI (1er deploiement client) — FAIT
- [x] **7 agents prets a l'emploi** dans le selecteur de modeles d'Open WebUI, tous sur le modele de chat
      de la stack, avec prompt systeme, 3 suggestions, bases de connaissances, skills et outils :
      *Video Director* (owner+clients), *Directeur Artistique* (owner+clients), *Automatisation n8n* (clients),
      *Compte rendu de reunion* (clients), et les trois metiers **en anglais** (skills d origine du depot
      GitHub « agency agents ») : *Commercial*, *Marketing*, *Juridique & Conformite* (clients).
      Leurs prompts demandent malgre tout de repondre en francais.
- [x] **Bases de connaissances dans Qdrant** (embeddings BGE-M3 via LiteLLM) : 9 bases, 244 documents.
      Une par groupe de skills. Synchronisation **incrementale** (SHA-256) : seul le different est renvoye.
- [x] **58 skills** : 28 methodes du Video Director + 2 ecrites pour la stack (plan-sonore, livraison-qa)
      + 5 de direction artistique + 1 n8n + 1 compte rendu + 21 metier. Nettoyage automatique a l'import
      (telemetrie, chemins personnels, IP locales, CLI d'un outil local -> appels d'outil OI).
      Ecarts : `baserow-api` (pipeline Lead Factory personnel) et `token-optimizer` (specifique OpenClaw)
      exclus ; skills chinois (Weibo, Douyin, Xiaohongshu...) exclus de la selection marketing.
- [x] `AGENT_SET` dans le `.env` : `owner` (instance du proprietaire) / `clients` (install 1-click).
- [x] Test d'acceptation (`./stack test-agents`) : recherche semantique reelle sur chaque base, skills,
      modeles, prompt identique au depot, suggestions, outils. Verifie y compris apres redemarrage.

## 9. Corrections issues des tests — FAIT
- [x] **RAG casse sans GPU** : Open WebUI 0.13.5 renvoie 400 sur toute requete de connaissance quand la
      recherche hybride est active et que le reranker est injoignable (`TypeError: NoneType vs float`).
      Le reranker est un service GPU -> le RAG etait mort chez un client sans GPU. La recherche hybride
      se desactive maintenant d'elle-meme quand le reranker ne repond pas.
- [x] **Ramage silencieux** : sans service d embeddings, l'indexation echouait fichier par fichier
      (chaque echec attendait le timeout). Une sonde interroge la vraie chaine avant d'indexer.
- [x] **Skill renomme rejete comme doublon** : le nettoyage des fichiers perimes doit avoir lieu AVANT
      l'ajout, pas apres.
- [x] **Ajout par lot trompeur** : `files/batch/add` repond 200 meme en retirant des fichiers non
      indexes -> la liste des fichiers reellement rattaches est desormais comparee.
- [x] **Commande morte** : `./stack versions` existait deja (images + conteneurs) ; le controle des
      registres est donc `./stack check-versions`.

## 10. Controle mensuel des versions — FAIT
- [x] `scripts/check-versions-fast.py` : **lecture seule**, registres interroges en parallele,
      **21 images en 1,4 s** (l'ancien `./stack update --dry-run` depassait 3 min).
- [x] Comparaison par FORME du tag : pas de changement de variante CUDA, pas de `nightly` a la place
      d'une release, pas de rebuild a date identique. La stack reste dans sa **ligne majeure** :
      les majeurs (ClickHouse 26, PostgreSQL 18/19, Redis 8) sont signales, jamais proposes.
- [x] Job mensuel : automation OpenClaw `64e5b7b9-335e-40f9-88ac-d07cd95e777b` (cron `17 9 1 * *`)
      qui appelle `scripts/monthly-version-check.sh`, desormais adosse au controleur rapide ;
      + `.github/workflows/versions.yml` (cron le 1er du mois, ouvre une issue).

## 11. Restes — a faire
- [x] **Mode `--no-gpu`** : plus de limite de ce cote. Seuls `llama-server` (LLM principal) et `comfyui`
      reservent le GPU ; embeddings, reranker, Whisper, Kokoro, Docling et Ollama tournent sur CPU.
      Sans GPU il manque seulement le modele de chat local (a voir : voie CPU pour le chat).
- [x] **Diarisation : pyannote/speaker-diarization-3.1 sur CPU, token Hugging Face saisi a l install.**
      Service `diarization` construit localement (`diarization/` : base python epinglee par empreinte,
      torch CPU). Nemotron / audio.cpp retire. Le token est saisi masque par `install.sh` et ecrit dans
      `.env` (droits 600). Sans token : service sain, diarisation desactivee. Validation reelle
      (telechargement des modeles gated + diarisation d'un audio) a faire avec le token et les conditions
      acceptees sur les pages pyannote/speaker-diarization-3.1 et pyannote/segmentation-3.0.
- [x] **Directeur Artistique chez les clients** : passe en ensembles `owner` + `clients` (decision Kevin,
      les clients sont livres avec du materiel GPU ; seule la generation d'image passe par ComfyUI/GPU,
      le reste - HyperFrames, ffmpeg - tourne sur CPU).
- [ ] **Modele principal Inkling-2-Mini** : toujours bloque (voir section 6).
- [ ] **Generation d'image NVFP4** : a tester sur une machine x86_64 avec carte Blackwell.

## 12. Passage au CPU, ./stack upgrade et dimensionnement (2026-11-29)
- [x] **GPU reserve au LLM principal et a ComfyUI** (decision Kevin). Images CPU figees dans `versions.env`
      (amd64 + arm64) : `IMG_LLAMA_CPU` (embeddings + reranker), docling-serve-cpu, kokoro-fastapi-cpu, speaches `-cpu`.
- [x] **`./stack upgrade`** : mise a jour d une installation en un geste (git ff-only, nouvelles variables `.env`,
      pull des images figees, recreation, test de sante, outils + agents), **rollback automatique** si le test
      echoue, controle d espace disque (10 Go, `STACK_UPGRADE_MIN_GB`), nettoyage des anciennes images.
      `--check` simule sans rien modifier. Valide en VM (saut de version complet). Defauts trouves et corriges
      pendant les essais : pull des images GPU en --no-gpu, modele de chat telecharge a tort, tests HTTP sans
      reprise, disque plein, rollback silencieux, bases de connaissances detachees si embeddings en panne.
- [x] Mesures CPU (VM arm64, 4 vCPU) : Kokoro ~4x temps reel (9,3 s d audio en 2,2 s) ; Whisper large-v3
      transcrit exactement la phrase test, 14,8 s pour 9,3 s d audio une fois charge (~1,6x plus lent que le
      temps reel) ; Whisper occupe jusqu a ~6,6 Go de RAM une fois charge.
- [ ] **Dimensionnement RAM** : une VM de 8 Go ne tient pas la stack avec les services CPU (OOM kernel sur
      Whisper et LiteLLM). Mesure au repos : LiteLLM 1,0 Go, Langfuse worker 0,9, Docling 0,8, Open WebUI 0,7,
      ClickHouse 0,7, BGE x2 ~0,9, n8n x2 0,6, + Whisper (jusqu a 6,6) + Kokoro (1,5 a 2). A trancher : RAM
      minimale vendue (>= 32 Go conseille) et `mem_limit` par service pour qu un service ne prive pas les autres.
- [x] **LLM principal en vLLM** : integre, a la demande de Kevin.
      * Image **officielle et multi-arch** (`vllm/vllm-openai:v0.33.0`, linux/amd64 + linux/arm64) : pas
        d image maison a construire, un `docker compose pull` suffit sur les machines clients.
      * Reglages repris de la config de reference : MTP (3 tokens speculatifs), prefix caching,
        prefill par blocs, `--async-scheduling`, cache KV en FP8, 3 requetes concurrentes, **pas de CPU
        offload**, parseurs d appels d outils (`qwen3_xml`) et de raisonnement (`qwen3`).
      * **Repartition VRAM : 0,6 pour vLLM / 0,4 pour ComfyUI**, quel que soit la nombre de VRAM.
        vLLM : `--gpu-memory-utilization 0.6`. ComfyUI : `--reserve-vram` calcule au demarrage sur la
        VRAM reelle de la carte (le flag n est ajoute que s il existe dans la version installee).
      * Modele choisi sur le **budget vLLM** (60 % de la carte), pas sur la VRAM brute :
        calcul poids + cache KV (ctx x requetes) + 1,5 Go d activations.
        5080 (16 Go, budget 9,6) -> 4B-AWQ (4,0 Go, ctx 16384) ;
        5090 (32 Go, budget 19,2) -> 9B-AWQ (9,1 Go, ctx 32768) ;
        RTX PRO 6000 (96 Go, budget 57,6) -> Inkling-2-Mini (20,2 Go, ctx 32768) — voir section 6.
        Tous ont des tetes MTP. SHA-256 par fichier dans `scripts/vllm_models.py`, telecharge par
        `scripts/download-vllm-model.py` (detecte la carte, refuse si rien ne tient).
        **Correction d un defaut de dimensionnement** : les seuils initiaux etaient cales sur la VRAM
        brute, mais vLLM ne recoit que 60 % -> le modele L (23,4 Go) ne rentrait pas sur une 5090.
      * Bascule de backend par `.env` (`LLM_BACKEND`, `LLM_API_BASE`) : LiteLLM lit `os.environ/LLM_API_BASE`
        (**verifie** : `chat -> http://vllm:8000/v1`), donc aucun `docker-compose.yml` a modifier.
      * `llama-server` passe en profil `llamacpp` (repli CPU, `LLAMA_NGL=0` quand vLLM est actif).
        Migration des installs existants : `ensure_chat_profile` ajoute le profil manquant a l upgrade.
      * **NON VERIFIE en execution** : le service vllm n a pas ete demarre (image CUDA non disponible sur
        l hote arm64 de test). Options et flags valides contre le code de l image (`EngineArgs` : 18/20).
        A valider sur une machine client NVIDIA (5080 / 5090 / RTX Pro).
- [ ] **Indexation des bases de connaissances sur CPU** : non mesuree (VM trop petite pour tenir indexation + services).


## 8. Installation rapide (sans indexation) — À FAIRE

- [ ] **Pouvoir lancer une installation complète en écartant les étapes longues.**
      Aujourd'hui, `--skip-agents` saute déjà l'indexation des bases de connaissances
      (Qdrant, 329 documents, ~11 s/document sur CPU = ~1 h). Mais l'option n'est pas
      documentée pour le client, et les autres étapes longues restent dans le chemin
      critique sans aucun moyen de les reporter :
      - **Téléchargement des modèles** (vLLM ~20 Go, ComfyUI ~39 Go, RAG bge-m3/bge-rerank)
        : `download-models.sh` est lancé inconditionnellement par `install.sh`.
      - **Build de l'image de diarisation** (pyannote) : ~10 min au premier lancement
        (téléchargement de PyTorch), annoncé mais non reportable.
      - **Migration des bases LiteLLM** au premier démarrage (plusieurs minutes).
      - **Indexation des agents** : déjà couverte par `--skip-agents`, mais la reprise
        (`./stack agents`) n'est pas proposée en fin d'installation d'une façon que le
        client utilisera réellement.
      Cible : une option unique (par exemple `--quick` ou `--defer-heavy`) qui saute
      ou reporte tout cela, affiche les commandes exactes pour finir chaque étape plus
      tard, et laisse la stack fonctionnelle (chat, images, RAG des bases existantes).
      Contrainte : l'installation reste un clic pour le client (voir l'en-tête de
      `install.sh`) — le chemin rapide est une option, pas le défaut.

- [ ] **Estimation de durée fiable affichée avant le téléchargement** : l'installation
      annonce déjà la durée de l'indexation ; il faut la même chose pour les
      téléchargements de modèles (par fichier et total), pour que le client sache à
      quoi s'attendre.

- [ ] **Verification sha256 des poids a chaque installation (~5 min)** : mesure sur le
      serveur du proprietaire, `download-vllm-model.py` relit les 64 shards (19 Go) pour
      controler leurs empreintes a chaque execution : ~74 Go lus (4 passes), 5 min sur NVMe.
      C est l etape longue la moins visible de l installation. Pistes :
      - sidecar de verification (empreinte + taille + mtime par fichier), comme le
        cache d apt ou de pip : on ne relit que ce qui a change ;
      - ou verification par lot, en arriere-plan, pendant que la stack demarre.
      A traiter avec l option d installation rapide (section ci-dessus).
