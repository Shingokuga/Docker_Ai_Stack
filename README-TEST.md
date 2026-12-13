# Instance de test (branche dev) — Open WebUI SEUL

La prod (`/home/kevin/Docker_stack_universelle`) fait tourner tous les services. L'instance de test ne lance
**qu'un seul conteneur** : l'Open WebUI de la branche dev, branché sur les services de la prod.

## Règle absolue

Ne jamais lancer `./stack up`, `docker compose up` (fichier principal) ni aucun autre service depuis ce dossier.
Le 12/12/2026, un `./stack up` ici a démarré une 2e copie de postgres, redis, n8n, s3… sur les dossiers de
données de la prod : deux serveurs sur les mêmes fichiers. Résultat : base n8n corrompue (reconstruite, historique
des exécutions perdu), doublons dans LiteLLM. Sauvegardes : `~/sauvegardes-pg/`.

## Lancer / arrêter

```bash
cd /home/kevin/Docker_stack_test
docker compose -p ustack-owui-test -f docker-compose.owui-test.yml up -d     # lancer / appliquer un changement
docker compose -p ustack-owui-test -f docker-compose.owui-test.yml down      # arrêter
docker logs -f ustack-owui-test                                              # journaux
```

## Bac à sable de code (Open Terminal) — en essai

Deux conteneurs de plus dans le projet de test : `terminal-reseau` (pare-feu de sortie, porte le réseau) et
`open-terminal` (le bac à sable), sur un réseau `code_net` propre au test. Nom réseau : **`terminal-isole`**
(`open-terminal` est déjà pris sur ai_net par le projet séparé `/home/kevin/open-terminal-sandbox`).

`COMPOSE_ENV_FILES` (shell) pointe vers les fichiers de la PROD : les 2 variables du terminal
(`IMG_OPEN_TERMINAL`, `OPEN_TERMINAL_API_KEY`) sont dans `.env.terminal-test` (ignoré par git), à ajouter :

```bash
export COMPOSE_ENV_FILES="$COMPOSE_ENV_FILES,$PWD/.env.terminal-test"
docker compose -p ustack-owui-test -f docker-compose.owui-test.yml up -d --no-build   # --no-build : ne pas
# reconstruire ustack-crawl4ai-parefeu:1, image partagée avec le crawl4ai de la prod
```

Open WebUI test : Admin > Réglages > Intégrations > Open Terminal, URL `http://terminal-isole:8000`,
clé = `OPEN_TERMINAL_API_KEY` de `.env.terminal-test`.

## Ce qui est séparé de la prod

| | Prod | Test |
|---|---|---|
| Conteneur | `ustack-open-webui-1` | `ustack-owui-test` |
| Nom réseau | `open-webui` | `open-webui-test` |
| Base postgres (même serveur) | `openwebui14` | `openwebui-test` |
| Collections Qdrant (même serveur) | préfixe `owui14` | préfixe `owuitest` |
| Fichiers | `data/open-webui` (prod) | `./data-test/open-webui` |
| UI (loader.js, CSS, aide…) | fichiers de main | fichiers de ce dossier (dev) |

Tout le reste est **celui de la prod** : LiteLLM (donc le modèle chat), TTS, STT, ComfyUI, recherche, docling, n8n…

## Accès

Tunnel Cloudflare (même tunnel que la prod) : `chat-ai-test.consulting-ai.eu` → **`http://open-webui-test:8080`**
(le tunnel tourne dans un conteneur sur `ustack_ai_net` : `localhost` y désigne le conteneur du tunnel lui-même).

## Modifier l'UI, les prompts, les agents

Les fichiers `openwebui-ui/*` sont montés en direct : `docker restart ustack-owui-test` suffit.
Prompts, agents, outils : ils vivent dans la base `openwebui-test`. Les scripts de création (`scripts/create-webui-*.py`)
doivent viser l'instance de test, jamais la prod (vérifier l'URL/clé qu'ils utilisent avant de les lancer).

## Workflow git (règle de l'utilisateur)

- Ce dossier est sur la branche **dev**. On y itère, on commite et on pousse sur **dev**, jamais sur main.
- **main** n'avance qu'après test validé par l'utilisateur et sur son feu vert explicite (fast-forward depuis dev).
- Dossier de la prod : `/home/kevin/Docker_stack_universelle`, sur la branche **main**. Il ne se modifie pas depuis ici.
- Ne jamais commiter `docker-compose.owui-test.yml`, `README-TEST.md`, `data-test/`, `.env.terminal-test` (propres à cette instance).
- Modèle de chat Basalt (Qwen4 / Flash-Next) : `./stack basalt flash|qwen4|status`, à lancer depuis le dossier de la prod.
