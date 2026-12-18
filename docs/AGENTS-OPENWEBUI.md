# Agents Open WebUI

À la fin de `install.sh`, la stack crée dans Open WebUI des **modèles prêts à l'emploi**, branchés à leurs connaissances, leurs méthodes et leurs outils.

| Agent | Ensemble | Ce qu'il fait |
|---|---|---|
| **Video Director** | owner, clients | Vidéos programmatiques (HyperFrames) : brief, storyboard, composition, plan sonore, contrôle, livraison |
| **Directeur Artistique** | owner + clients | Images : prompts structurés, cohérence de marque, génération locale, livraison image + prompt |
| **Automatisation n8n** | clients | Workflows n8n : JSON complet, gestion d'erreur, idempotence, diagnostic des exécutions en échec |
| **Compte rendu de réunion** | clients | Transcription puis compte rendu structuré : date et participants, décisions, actions, questions ouvertes |
| **Commercial** | clients | Prospection et vente : discovery, qualification MEDDPICC, offre, proposition, outbound par signal, pipeline, expansion de compte |
| **Marketing** | clients | Visibilité et demande qualifiée : SEO, contenu, LinkedIn, e-mailing, social, citations par l'IA |
| **Juridique & Conformité** | clients | Contrats clause par clause, RGPD, intake client, conformité |
| **Données publiques** | clients | Chiffres des données ouvertes de data.gouv.fr (prix immobiliers, population, revenus), entreprises SIRENE (sans dirigeants, sans celles qui refusent la prospection) et risques Géorisques d'une commune, chaque chiffre avec producteur, fichier et date. Outils : l'outil natif `donnees_publiques` (`./stack outils` : code commune, prix dans une rue avec les ventes autour, dossier d'une adresse avec risques Géorisques à l'adresse et ventes dans un rayon, comptage sur tout un fichier, entreprises, fiche SIREN avec annonces BODACC, risques d'une commune) et le serveur MCP distant `https://mcp.data.gouv.fr/mcp`, à connecter dans Réglages admin > Outils (type MCP, sans authentification, identifiant `datagouv`) ; interpréteur de code actif par défaut, plafond de 60 tours d'appels ; skill `bien-utiliser-datagouv` injecté dans chaque prompt (socle court : code commune lu, liens autorisés, erreurs connues) ; base « Données publiques · Fiches » (`openwebui-agents/donnees-publiques/fiches/`, un fichier par type de question, son sommaire est ajouté au prompt par `sommaire_base` : l'agent lit la fiche utile en un appel `view_file`) ; questions de suivi coupées pour cet agent (`questions_suivi: false`, appliqué par `loader.js`) et mémoire, notes et conversations passées non exposées |

Tous reposent sur le **modèle de chat de la stack** (`chat`), avec leur prompt système, **3 suggestions**, leurs bases de connaissances, leurs skills et leurs outils.

> **Sept agents** au total. Les trois agents métier (Commercial, Marketing, Juridique) sont **en anglais** : les skills d'origine viennent du dépôt GitHub « agency agents » et l'anglais est plus efficace pour le modèle. Leurs prompts demandent malgré tout de **répondre en français**.

Tout vit dans un script à part, relançable et modifiable sans réinstaller : **`./stack agents`**.

## Ce qui est créé

| Brique | Contenu | Où c'est stocké |
|---|---|---|
| **9 bases de connaissances** | 244 documents au total : Vidéo · Remotion (101), Vidéo · HyperFrames (100), Vidéo · Son, montage et livraison (3), Direction artistique & images (5), Automatisation n8n (3), Comptes rendus de réunion (1), Commercial & vente (8), Marketing & contenu (19), Juridique & conformité (4) | **Qdrant** (embeddings BGE-M3, via LiteLLM) |
| **58 skills** | 28 méthodes du Video Director + 2 écrites pour la stack (`plan-sonore`, `livraison-qa`) + 5 de direction artistique + 1 n8n + 1 compte rendu + 21 métier (commercial, marketing, juridique) | Open WebUI (Skills) |
| **1 outil** | `video_preflight` : contrôle statique d'une composition HyperFrames et d'un storyboard | Open WebUI (Tools) |
| **7 modèles** | « Video Director », « Directeur Artistique », « Automatisation n8n », « Compte rendu de réunion », « Commercial », « Marketing », « Juridique & Conformité » | Open WebUI (Models) |

Le modèle reçoit aussi, **s'ils tournent**, les outils de la stack : recherche web, génération d'images (ComfyUI), voix (Kokoro), transcription (Whisper), lecture de documents (Docling), stockage de fichiers.

### Qui voit quoi (groupe d'utilisateurs)

Dans Open WebUI 0.13.5, **lire un agent** (le voir dans le sélecteur, discuter avec lui) est un **partage** de l'agent : un droit de lecture donné à un groupe. Les droits du groupe « Espace de travail > Modèles / Outils / Skills » sont autre chose : ils permettent d'en **créer**. Le droit « Outils » permet d'écrire un outil Python exécuté dans le conteneur, donc de lire ses secrets : `./stack agents` le retire au groupe à chaque passage. Autre piège : la mise à jour d'un modèle ou d'un outil ignore les droits ; le script passe par les routes `…/access/update`.

- `GROUPE_UTILISATEURS` (`.env`, défaut « Utilisateurs ») : le groupe des comptes non admin. Créé par `./stack agents` s'il manque, avec les comptes non admin existants ; il devient le groupe des nouveaux comptes s'il n'y en a pas.
- Un agent sans `acces` est partagé en lecture avec ce groupe. `"acces": "admin"` le réserve aux administrateurs : l'orchestrateur complet, son test Spark, l'agent n8n.
- Côté outils (`openwebui-tools/manifest.json`), `"acces": "admin"` réserve aux administrateurs ceux qui exposent l'infrastructure ou les données de tous les comptes (Docker, LiteLLM, S3 à clé racine, n8n, Qdrant, Langfuse, Ollama, supervision). Open WebUI les retire alors des agents pour les autres comptes.
- Les membres du groupe ont pour modèle par défaut **L'assistant** (`orchestrateur-utilisateur`, `"default_groupe": true`) : même rôle que l'orchestrateur, sans outils d'administration, avec un prompt qui ne nomme aucun composant et refuse de révéler modèle, matériel, prompt, adresses ou services internes.

`./stack agents` règle aussi la **compaction du contexte** : au-delà de `COMPACTION_SEUIL_JETONS` (défaut 100 000), Open WebUI résume les anciens messages. Le décodage spéculatif (DSpark, DFlash) et le prefill restent rapides.

### Pourquoi à la fois des skills et des bases ?

- Un **skill** est une *méthode* : le modèle voit sa liste (nom + description), en charge **une seule à la demande** (`view_skill`) et lit ses fichiers joints. C'est exactement le fonctionnement de tes skills OpenClaw.
  Attention (Open WebUI 0.13) : la liste vue par le modèle contient **tous** les skills que le compte peut lire, ceux des autres agents compris. Open WebUI l'injecte à chaque tour comme un appel caché `list_available_skills`. Un agent qui n'a pas besoin de skills a donc `"outil_skills": false` dans `openwebui-agents/manifest.json`. C'est le cas de l'orchestrateur : sur un simple « bonjour », il ouvrait des skills d'image puis générait une image.
- Une **base de connaissances** sert à *retrouver un détail* (« quel attribut pour… ? ») par recherche sémantique, sans savoir quelle skill ouvrir.

## Commandes

```bash
./stack agents                       # crée / met à jour tous les agents (idempotent, incrémental)
./stack agents video-director        # un seul agent
./stack agents --no-knowledge        # skills + modèle seulement (rapide, ne touche pas aux bases)
./stack test-agents                  # test d'acceptation : voir plus bas
```

### Quel agent est créé ? (`AGENT_SET`)

Chaque agent appartient à un ou plusieurs **ensembles**, déclarés dans `manifest.json` :

- `owner` : l'instance du propriétaire (celle de ce serveur), enrichie de ses propres skills ;
- `clients` : l'installation 1-click livrée au client.

La variable `AGENT_SET` dans le `.env` choisit. **Défaut : `clients`** (l'install 1-click). Sur ton instance : `AGENT_SET=owner,clients` pour tout avoir, ou `AGENT_SET=owner` pour la tienne seule.

```bash
AGENT_SET=owner,clients ./stack agents
./stack test-agents --sets=owner,clients
```

Pour ajouter un agent à l'install client, une ligne dans `manifest.json` suffit (`"sets": ["clients"]`).

**Incrémental** : chaque fichier de connaissance est comparé par son SHA-256 ; seuls les fichiers **nouveaux, modifiés ou supprimés** sont renvoyés. Sans changement dans le dépôt, `./stack agents` ne fait rien (quelques secondes). Un skill n'est mis à jour que si son contenu a changé.

**Le dépôt fait foi** : un agent modifié à la main dans l'interface est écrasé au prochain `./stack agents`. Pour un changement durable, modifie le dépôt.

## Arborescence

```
openwebui-agents/
  manifest.json                  # bases + agents (modèle de base, outils, suggestions, sondes de test, ensembles)
  imports.json                   # skills OpenClaw à importer, par agent (outil mainteneur)
  video-director/
    prompt.md                    # prompt système (tiré de l'AGENTS.md du Video Director, adapté au chat)
    skills.json                  # index : id, description, base (kb), origine (openclaw | own)
    skills/<id>/SKILL.md         # + fichiers joints (.md)
openwebui-tools/video_preflight.py
scripts/create-webui-agents.py   # crée / met à jour (le script à modifier)
scripts/test-webui-agents.py     # test d'acceptation
scripts/sync-video-knowledge.py  # OUTIL MAINTENEUR : recopie les skills depuis OpenClaw
scripts/webui_common.py          # connexion et appels Open WebUI partagés
```

## Mettre à jour le savoir-faire (côté mainteneur)

Deux scripts, tous deux **hors du périmètre client** (ils tournent sur ta machine, pas chez le client) :

```bash
# 1. les skills du Video Director -> openwebui-agents/video-director/
python3 scripts/sync-video-knowledge.py     # depuis ~/.openclaw/agents/remotion-director/workspace/skills

# 2. n'importe quel skill OpenClaw -> l'agent de ton choix (imports.json fait foi)
python3 scripts/import-agent-skills.py      # tous les agents
python3 scripts/import-agent-skills.py --agent directeur-artistique

git diff --stat openwebui-agents            # vérifier ce qui a changé
./stack agents                              # sur chaque machine : ne renvoie que la différence
```

**`imports.json`** déclare, pour chaque agent, les skills à importer et d'où ils viennent :

```json
"directeur-artistique": {
  "kb": "direction-artistische",
  "skills": [
    {"id": "design-image-prompt-engineer", "source": "division-design"},
    {"id": "qwen-image-2.1-prompting", "source": "workshop"}
  ]
}
```

Les sources sont des racines de skills OpenClaw (`main`, `workshop`, `video`, `division-design`, `division-pm`, …). Tu peux y ajouter n'importe quelle racine : il suffit de pointer `source` vers un dossier de skills.

La synchronisation **nettoie** les skills avant de les copier :
- balises de télémétrie (`hyperframes events`, `hyperframes usage`) supprimées ;
- section de promotion de l'application de bureau supprimée ;
- chemins personnels, adresses IP locales, `omnivoice`, `DGX`/`GB10`/`NVFP4`, `~/.config/openclaw` supprimés ;
- commandes CLI d'un outil local **remplacées par l'équivalent outil Open WebUI** (ex. `python3 scripts/n8n_api.py list-workflows` → `# equivalent lister_workflows()`) ;
- **id de skill normalisés** : Open WebUI n'accepte que `[a-z0-9_-]` (un point est refusé) ;
- descriptions raccourcies (et réécrites pour les 13 skills Remotion, trop laconiques à l'origine).

**Exclus volontairement** (ils dépendent de CLI ou d'un environnement que le client n'a pas) : `media-use` (centré sur un compte HeyGen), `ajout-sonore`, `earshot`, `real-sound`. Les deux skills maison `plan-sonore` et `livraison-qa` reprennent leur doctrine utile (niveaux sonores, licences, Definition of Done) sans rien exécuter. Ils reviendront avec un conteneur de rendu.

Les skills « maison » (`origin: "own"` dans `skills.json`) ne sont **jamais** touchés par la synchronisation.

## Ajouter un autre agent

1. Créer `openwebui-agents/<dossier>/` avec `prompt.md`, `skills.json` et `skills/<id>/SKILL.md`.
2. Déclarer ses bases et l'agent dans `manifest.json` (modèle de base, outils, 3 suggestions, une « sonde » de test par base).
3. `./stack agents <id>` puis `./stack test-agents <id>`.

### Un agent qui en lance d'autres (`subagents`) : l'outil `lancer_agent`

L'outil natif d'Open WebUI 0.13, `delegate_task`, pose deux problèmes :
- l'agent lancé reçoit **les outils de celui qui délègue**, pas les siens (`utils/subagents.py` copie `tool_ids` du
  parent). Un Video Director lancé par l'orchestrateur n'avait pas le studio : il se rabattait sur Fileshed (sans ffmpeg
  ni node) et concluait « studio indisponible ». Il portait aussi, à chaque appel du modèle, les 86 fonctions de
  l'orchestrateur (~15 000 tokens de descriptions, dont ~8 000 pour Fileshed) au lieu de ses 33 (~5 500) ;
- `model_id` y est facultatif et vient en dernier : le modèle l'oubliait environ 4 fois sur 10 et se déléguait à
  lui-même.

`openwebui-tools/lancer_agent.py` appelle le même moteur (conversation à part, lien pour suivre, rapport qui revient
seul) avec deux différences : l'agent est le **premier paramètre, obligatoire** (un identifiant inconnu renvoie la liste
des agents installés), et l'agent lancé reçoit **les outils de son propre modèle**, comme s'il était ouvert directement.
Il garde les contrôles de `delegate_task` (sous-agents activés, permission `features.subagents`, pas de récursion).

`./stack agents` rattache `lancer_agent` aux agents qui ont des `subagents` et leur retire alors `delegate_task`
(`meta.builtinTools.subagents = false`) : une seule façon de déléguer. Si l'outil manque, `delegate_task` reste en
secours, avec un avertissement. `meta.subagents` reste renseigné : Core y vérifie l'agent demandé.

L'outil dépend de `open_webui.utils.subagents.delegate` (Open WebUI 0.13.5). Si sa signature change, il le dit au lieu
d'échouer en silence ; les cas `orch-delegation` et `orch-delegue-video` de `./stack eval` le vérifient en réel (le
second relit la conversation de l'agent lancé : il doit utiliser le studio, sans Fileshed).

Dans l'agent lancé, le découpage en sous-tâches passe par `run_sub_agent` / `run_parallel_sub_agents` (outil `sub_agent`) :
des copies de l'agent, avec ses outils, dans des contextes séparés, dont seul le rapport revient. Le Video Director s'en
sert au-delà de 15 s ou de 3 plans (son prompt, et `hyperframes/references/film.md` adapté par
`scripts/sync-video-knowledge.py`).

## Le test d'acceptation (`./stack test-agents`)

Il interroge **Open WebUI**, pas les fichiers :
- chaque base existe et contient **tous** ses documents ;
- chaque base répond à une **vraie recherche sémantique** (la « sonde » du manifeste) avec du contenu pertinent ;
- chaque skill existe, est actif, avec ses fichiers joints ;
- le modèle existe sur le bon modèle de base, avec son prompt identique au dépôt, ses suggestions, ses bases, ses skills et ses outils.

## Les trois niveaux de test

| Commande | Ce qu'elle vérifie | Durée | LLM |
|---|---|---|---|
| `./stack test-agents` | la **configuration** : bases, skills, prompt, outils rattachés | secondes | non |
| `./stack test-fonctions` | **chaque fonction** de chaque outil, filtre et action, appelée avec des arguments connus ; une réponse précise est attendue | 1 à 3 min | non |
| `./stack eval` | ce que l'**agent décide** : quelles fonctions il appelle, avec quels arguments | plusieurs min | oui |

### `./stack test-fonctions` : chaque fonction, une réponse attendue

Les cas sont dans [openwebui-tools/tests.json](../openwebui-tools/tests.json) ; le format et tous les critères
(`contient`, `regex`, `absent`, `chemins`, `envois`, `succes`, `evenements`…) sont décrits en tête de
[scripts/test-fonctions.py](../scripts/test-fonctions.py). Chaque fonction est exécutée **dans le conteneur Open WebUI**,
avec le code et les valves réellement installés, comme le ferait un agent.

- Les cas **enchaînent** des scénarios (créer, relire, renommer, zipper, supprimer) et se nettoient eux-mêmes ; les
  valeurs uniques (`{{unique}}`) et les identifiants capturés (`capture`) passent d'un cas au suivant.
- Les outils dont le service est éteint sont **ignorés**, pas en échec. Les cas lents (génération d'image,
  rendu vidéo, appel au LLM) demandent `--lent`.
- Les fichiers de test (PDF, note Markdown, voix MP3 synthétisée par Kokoro) sont envoyés à Open WebUI puis supprimés.
- Les documents produits (Word, PDF, Excel, PowerPoint) sont **ouverts et contrôlés** : en-tête, structure, texte.
- `./stack test-fonctions --couverture` (aussi lancé par la CI, sans Docker) échoue si une fonction n'a **ni cas ni
  exclusion motivée**, ou si un cas vise une fonction ou un argument qui n'existe plus. Ajouter une fonction à un outil
  oblige donc à écrire son test.
- Pour écrire un cas : `./stack test-fonctions --sonder OUTIL FONCTION '{"arg": 1}'` affiche la réponse brute.
- Les fonctions de sous-agents (`run_sub_agent`, `run_parallel_sub_agents`) ne peuvent pas être appelées hors d'une
  vraie conversation : elles sont couvertes par `./stack eval`.

**Règle :** à chaque bug corrigé dans un outil, ajouter le cas qui l'aurait attrapé.

### Où sont les tests et leurs résultats

| | Fichier |
|---|---|
| Cas de test des fonctions (208) | `openwebui-tools/tests.json` |
| Moteur de test des fonctions | `scripts/test-fonctions.py` |
| Cas d'évaluation des agents (29) | `openwebui-agents/evals.json` + `scripts/eval-agents.py` |
| **Résultats (un fichier JSON par exécution)** | `data/evals/fonctions-*.json` et `data/evals/AAAAMMJJ-*.json` |
| **Rapport lisible (tableau, détail de chaque cas, historique)** | `data/evals/index.html` |

`./stack rapport --ouvrir` ouvre le rapport dans le navigateur. Il est aussi régénéré à la fin de `./stack test-fonctions`
et de `./stack eval`. Le dossier `data/` n'est pas versionné : les résultats restent sur la machine qui a lancé les tests.
Les conversations de `./stack eval` sont rangées dans Open WebUI, dossier « Evaluation des agents - date » ; les tests de
fonctions, eux, ne laissent rien dans Open WebUI (fichiers de test supprimés à la fin).

## L'outil `video_preflight`

Deux fonctions, en Python standard, sans dépendance :

- `verifier_composition_hyperframes(html)` : contrôle statique contre le **contrat officiel HyperFrames** — éléments chronométrés (`clip`, `data-start`, `data-duration`), timeline enregistrée dans `window.__timelines`, interdits (`Date.now`, `fetch`, timers, `repeat: -1`), médias (`muted`, `<audio>` avec `id`, pas de `crossorigin`), chemins d'assets, **cibles GSAP introuvables**, API Remotion mélangée.
- `verifier_storyboard(texte)` : chaque plan est chronométré, minutage cumulé, écart avec la durée demandée, fenêtres `reads` qui se chevauchent, **temps de lecture** de chaque texte (0,5 s + 0,3 s par mot ; dernière ligne ≥ 2 s ; « voulu » dans le segment pour un compteur qui défile).
- Dans les compositions, il signale aussi les erreurs déjà vécues en production : placeholder laissé par un sous-run (`/*SCRIPT*/`, `TODO`), `fromTo` répété sans `immediateRender: false`, `tl.set(…, {opacity: 0}, 0)`.

Les retours d'expérience complets (brief, contrat de composition, sous-runs, lecture du rapport `check`, recette son, QA) sont dans la skill `retex-video`, que le prompt du Video Director fait lire avant le brief.

Validé sur les **exemples HTML réels des skills** : 0 faux positif. Le contrôle est **partiel** et le dit : il ne remplace pas `npx hyperframes check --json` sur la machine de l'utilisateur.

### Le récapitulatif de fin d'installation

`install.sh` liste les agents créés dans le récapitulatif final (nom, bases, nombre de skills, outils), pour que le client sache ce qu'il a sous la main. La même commande, à la main :

```bash
python3 scripts/show-agents.py
```

## Provenance des skills

Les skills importes depuis OpenClaw ont deux origines distinctes :

- **Les skills maison** (`origin: "own"`) : ecrits pour la stack (`plan-sonore`, `livraison-qa`) ou repris du Video Director. Ils ne sont jamais ecrases par un import.
- **Les skills importes** (`origin: "openclaw"`) : copies depuis les workspaces OpenClaw, dont les **skills de divisions metier**, tous issus du depot GitHub **agency agents** (series division-design, division-sales, division-marketing, division-project-management...). Ils restent **en anglais**, volontairement : c est la langue des skills d origine et celle qui donne le meilleur resultat sur un modele anglophone.

Les skills importes sont **ecrases a chaque import** : le depot fait foi. Une retouche faite dans l interface Open WebUI est perdue au prochain `./stack agents`.

## Limites à connaître

- **Le chat n'a ni terminal ni rendu.** Le Video Director écrit les fichiers complets, les fait contrôler, donne les commandes exactes de rendu et raisonne sur ce que l'utilisateur lui rapporte. Il ne prétend jamais avoir rendu, vu ou écouté quoi que ce soit. Un conteneur de rendu optionnel (profil `video`) permettrait de fermer la boucle ; il reste à décider (licence Remotion, GPU).
- **Mode natif des outils requis** : les skills et les bases sont lus par le modèle via des outils intégrés d'Open WebUI. Le modèle de chat doit donc savoir appeler des outils (c'est le cas de Qwen 3.x servi avec `--jinja`).
- **Non testé en réel ici** : la qualité des réponses du modèle (pas de modèle de chat GPU en VM). Ce qui est vérifié : indexation, recherche sémantique, skills, modèle et outil.
- **Ne change pas le modèle d'embeddings après déploiement** : toutes les bases (et celles des clients) sont indexées avec BGE-M3.
- **Recherche hybride desactivee sans reranker.** Open WebUI 0.13.5 renvoie 400 sur toute requete de connaissance quand la recherche hybride est active et que le reranker externe est injoignable (bug `TypeError: NoneType vs float`). Comme le reranker est un service **GPU**, le RAG aurait ete casse chez un client sans GPU. `create-webui-agents.py` desactive donc la recherche hybride quand le reranker ne repond pas, et la reactive quand il repond.
- **Le skill n8n importe** decrit une procedure CLI qui n existe pas chez le client : l importeur la convertit en appels d outil (`lister_workflows()`, `changer_etat_workflow()`, `dernieres_executions()`, `declencher_webhook()`).
- **Diarisation vocale** : l outil de transcription de la stack ne fait pas encore de diarisation (locuteurs). Le modele de diarisation repere sur Hugging Face n est pas encore branche ; l agent Compte rendu de reunion le signale et demande la transcription au client en attendant.
