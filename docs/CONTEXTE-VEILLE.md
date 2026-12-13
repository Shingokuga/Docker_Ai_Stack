# Contexte partagé — Veille & améliorations stack

> Fichier lu **en premier** par chaque sous-agent de la veille. But : ne jamais relire la
> transcription brute de la nocturne (40 Ko+) à chaque sous-agent. Chacun ajoute un **bloc
> compact** en fin de document (jamais de copier-coller de la conversation entière).

## État de la stack (résumé permanent — tenir à jour)
- Open WebUI v0.14, ~30 outils, 20 filtres, 8 actions, 2 pipes (`rapport_quotidien`, `veille`),
  agents spécialisés (orchestrateur + métier : commercial, juridique, marketing, DA, video-director…).
- Modèles via LiteLLM (basculables), RAG (Qdrant + bge-embed/rerank), observabilité (Langfuse).
- Automatisations : n8n (workflows), `audit-nocturne` (audit LLM nocturne), `surveillance`
  (watchdog 5 min → n8n → Telegram), `eval-hebdo`, `lecons`, `parc`, `purge`.
- Supervision existante : `scripts/surveillance.py` (conteneurs/GPU/disque/modèle/sauvegarde),
  `openwebui-tools/stack_health.py` (`etat_de_la_stack`, sonde ~15 services applicatifs).

## Décisions / corrections déjà actées (ne pas re-proposer)
- Visibilité dépôt en automatisation : **corrigé** (machine liée + patch `sub_agent` héritage
  `machine_id`). Les sous-agents lisent le dépôt via `list_files`/`read_file`/`glob_search`/
  `grep_search`/`run_command`.
- `etat_de_la_stack` **existe** (outil) — l'idée restante = l'exposer en supervision applicative.
- Whitelist Fileshed `rg`/`file`/`xxd` : **sans objet** (binaires absents de l'image).
- `rustfs_storage` : bug double-encodage SigV4 **corrigé**.
- Bac à sable : ne monte plus que `git ls-files` (plus de `.env*`/`data`/`.git` exposés).
- Isolation test/prod : flag `STACK` + `COMPOSE_ENV_FILES` scopé à la prod.

## Top 10 produit (vente)
Voir `docs/PRODUIT-TOP10-2026-12.md`.

## Blocs des sous-agents (ajouts compacts ci-dessous)
<!-- SA-1 … -->
