# Roadmap améliorations — décembre 2026

Source : veille nocturne « Veille quotidienne stack KM Consult » du 13/12/2026 (01:15),
confrontée au code réel de `/home/kevin/Docker_stack_test` (branche `dev`). Chaque ligne
porte une preuve `fichier:ligne` ou une observation conteneur. Périmètre de cette passe :
**instance de test `ustack-owui-test` uniquement** — la prod `ustack-open-webui-1` n'a pas
été touchée (consigne explicite).

---

## 0. Fait — visibilité du dépôt pour l'orchestrateur (corrigé en test)

**Symptôme nocturne :** la vague 2 (brainstorming interne) a été rendue sans une seule
lecture du dépôt ; tout ce qui touche une version était marqué `[hypothèse, code non lu]`.

**Cause racine (2 points, prouvées) :**
1. L'automatisation n'avait **aucune machine liée** (`action.machine = null`) : l'orchestrateur
   racine ne recevait pas les tools machine.
2. Le middleware Open WebUI 0.14 écrit `metadata['machine_id']` (clé nouvelle), mais
   `openwebui-tools/sub_agent.py` ne lisait que la clé legacy `terminal_id`
   (`resolve_terminal_id_from_request_and_metadata`) : les sous-agents n'héritaient jamais
   de la machine.

**Correctif :**
- Liaison `action.machine = {"server_id":"open-terminal","cwd":"/home/user"}` sur l'automation.
- Patch de `sub_agent.py` : `machine_id` accepté en repli de `terminal_id` (metadata, body,
  metadata imbriqué). Rétro-compatible (`terminal_id` garde la priorité).

**Preuve :** middleware pose `metadata['machine_id']` (`middleware.py:2770`, jamais retiré) ;
`execute_tool_call` injecte `__metadata__ = metadata` (`middleware.py:3634`) ; le patch déployé
sur la test le résout en `terminal_id` → le sous-agent charge les tools machine. Chat direct
`machine_id=open-terminal` → `run_command` appelé. Automation de test liée à la machine → run
`success`, chat porteur de `machine_id`.

**État prod (13/12, après restauration)** : la prod `ustack-open-webui-1` a été **remise à son état d'origine** (automatisation nocturne : `machine=null`, brief 4176 caractères, schedule 01:15 actif ; `sub_agent` et `rustfs_storage` revenus au contenu des fichiers du repo `Docker_stack_universelle`). **Aucun de ces correctifs n'est en prod** — ils vivent dans les fichiers dev de `Docker_stack_test`, en attente du commit dev puis du merge main par Kevin. **Runtime test `ustack-owui-test`** : contient les correctifs validés (sub_agent, rustfs_storage patchés ; orchestrateur avec section machine ; commercial/juridique/marketing avec `extraction_factures`/`mail_imap`). Smoke tests OK sur la test (import sub_agent, lister_buckets, verifier_identifiants).

---

## 1. Corrections d'affirmations de la veille (fausses ou à nuancer)

| Affirmation de la veille | Verdict | Preuve |
|---|---|---|
| « `etat_de_la_stack` n'est ni un Tool ni un endpoint » | **FAUX** — c'est bien un outil | `openwebui-tools/stack_health.py` ; manifest orchestrateur ; prompt orchestrateur (tableau des fonctions) |
| « `/home/user/stack-test` est inaccessible car non monté » | **PARTIEL** — monté en lecture seule dans le conteneur `open-terminal` (prod), mais la machine n'était pas liée à l'automation ni héritée par les sous-agents | montage `:ro` du conteneur sandbox ; voir §0 |
| « Les agents ont cherché dans Fileshed et reçu `PATH_ESCAPE` » | **VRAI mais symptôme** — Fileshed est chrooté au stockage utilisateur, le dépôt n'y est pas ; la vraie cause est l'absence de machine (§0) | `openwebui-tools/Fileshed.py` (zones chrootées, erreurs `Absolute paths forbidden`) |

L'idée valide qui subsiste derrière `etat_de_la_stack` : l'exposer en **endpoint watchdog**
(n8n / automation de survie) et pas seulement en tool d'agent. → voir §3 chantiers.

---

## 1bis. Sécurité — exposition du dépôt dans le bac à sable (corrigé, prod)

**Constat (13/12)** : le bac à sable `open-terminal` (prod) montait **tout** le dossier
`Docker_stack_test` en `:ro`. Le `.env` était masqué par un leurre (`empty.env`), mais
`.env.terminal-test` (avec `OPEN_TERMINAL_API_KEY`), `data/` et `.git/` restaient lisibles ;
une sauvegarde `.env.bak-*` (vrais secrets) avait même été rendue visible par erreur.

**Correctif appliqué** : `OPEN_TERMINAL_SANDBOX_DIR` pointe désormais sur un **miroir des
fichiers suivis par git** (`scripts/sync-sandbox-mirror.py` → `stack-test-tracked`), et le
leurre `empty.env` est retiré. Le bac à sable ne voit plus que le code suivi : `.env*`,
`data/`, `*.bak*`, `.git` **absents** ; conteneur recréé, `healthy`.

**Entretien** : relancer `python3 scripts/sync-sandbox-mirror.py` après chaque changement de
code (le montage `:ro` reflète le contenu sans recréer le conteneur). À brancher en nocturne/CI
pour que la veille lise toujours la dernière version.

---

## 2. Quick wins (gains < 1 h, à valider un par un sur la test)

Préalable constant : **nommer les fonctions dans le `prompt.md` de l'agent**, sinon l'agent
refuse de les appeler (règle « les SEULES fonctions qui existent »).

| # | Gain | Fichiers | Statut |
|---|---|---|---|
| QW-1 | `extraction_factures` (`extraire_facture`, `verifier_identifiants`, `exporter_factures_excel`) → agents **juridique** + **commercial** | `openwebui-agents/manifest.json` + `prompt.md` des 2 agents | **fait (test)** — manifest + prompts + toolIds déployés sur `ustack-owui-test` |
| QW-2 | `mail_imap` (`mail_non_lus`, `mail_rechercher`, `mail_lire`, `mail_creer_brouillon` — brouillon seulement) → **commercial** + **marketing** | idem | **fait (test)** — idem |
| QW-3 | Whitelist Fileshed : ajouter `rg`, `file`, `xxd` **si présents** dans l'image open-webui (vérifier par `docker exec` avant de promettre) | `openwebui-tools/Fileshed.py` | **sans objet** — `rg`/`file`/`xxd`/`yq`/`pandoc` absents de l'image (vérifié `docker exec ustack-owui-test` : seuls `ls`, `realpath`, `jq` présents). Rien ajouté, conformément à la règle « ne pas promettre un binaire absent ». |
| QW-4 | Bug `lister_objets`/`lire_texte` (clé listée dans le bucket `langfuse` mais « introuvable ») : corriger l'encodage clés/préfixes + cas de test | `openwebui-tools/rustfs_storage.py`, `openwebui-tools/tests.json` | **fait (test)** — cause : double-encodage de l'URI canonique SigV4 (`_s3` encode le chemin, `_signer` re-encode `u.path`). Fix : `_signer` reçoit le chemin **brut** (`chemin=`) et ne quote qu'une fois. Vérifié : clés simples inchangées (non-régression), clés à caractère spécial non plus double-encodées. Déployé sur `ustack-owui-test`. |

---

## 3. Chantiers (effort > 1 h, à cadrer séparément)

- **C-1 Watchdog stack** : exposer `etat_de_la_stack` (`openwebui-tools/stack_health.py`) en
  endpoint surveillé (n8n `scripts/n8n-alertes.py` ou automation dédiée) au lieu d'un simple
  tool d'agent. Dédupliquer avec `scripts/audit-nocturne.py` (audit 01:00) pour que la veille
  01:15 ne refasse pas le même travail.
- **C-2 Héritage machine des sous-agents — consolidation** : le patch `sub_agent.py` est une
  boucherie du fossé legacy `terminal_id` ↔ v0.14 `machine_id`. À remonter/upstream ou à
  assumer comme correctif local documenté, et à test-verrouiller (`openwebui-tools/tests.json`).
- **C-3 Contexte partagé des veilles** : instaurer un fichier de contexte unique que chaque
  sous-agent lit en premier (au lieu de relire la transcription brute 40 Ko+), pour la vague 2.
- **C-4 Dette Pipelines** : vérifier si `openwebui-tools/` contient encore des pipe/filter
  hérités du dépôt `open-webui/pipelines` (archivé) et planifier leur solde.

---

## 4. Écartés (avec raison)

- **Tool server `stack-ro`** (`server:openapi:stack-ro`) : approche abandonnée au profit de la
  machine native + patch `sub_agent`. La machine est le mécanisme v0.14 prévu pour les
  automatisations ; un tool server openapi n'est pas garanti résolu côté serveur pour les
  sous-agents. L'expérimentation a été retirée.
- **Brancher le bac à sable sur les agents clients** : risqué (accès dépôt), hors périmètre.

---

## 5. Validation

- `python3 scripts/test-webui-agents.py` et `python3 scripts/test-webui-tools.py` après chaque
  quick win.
- `./stack agents` sans avertissement « outil absent » pour les nouvelles entrées de manifest.
- Chaque ligne de cette roadmap relue : preuve `fichier:ligne` ou observation conteneur.
