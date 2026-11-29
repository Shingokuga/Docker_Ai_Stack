# Agents Open WebUI — « Video Director »

À la fin de `install.sh`, la stack crée dans Open WebUI un **modèle prêt à l'emploi**, branché à ses connaissances, ses méthodes et ses outils. Le premier est **Video Director**, qui conçoit des vidéos programmatiques (HyperFrames ou Remotion).

Tout vit dans un script à part, relançable et modifiable sans réinstaller : **`./stack agents`**.

## Ce qui est créé

| Brique | Contenu | Où c'est stocké |
|---|---|---|
| **3 bases de connaissances** | « Vidéo · Remotion » (101 documents), « Vidéo · HyperFrames » (100), « Vidéo · Son, montage et livraison » (3) | **Qdrant** (embeddings BGE-M3, via LiteLLM) |
| **30 skills** | 28 méthodes reprises du Video Director + 2 écrites pour la stack (`plan-sonore`, `livraison-qa`) | Open WebUI (Skills) |
| **1 outil** | `video_preflight` : contrôle statique d'une composition HyperFrames et d'un storyboard | Open WebUI (Tools) |
| **1 modèle** | « Video Director », fondé sur le modèle de chat de la stack, avec son prompt, **3 suggestions**, ses bases, ses skills et ses outils | Open WebUI (Models) |

Le modèle reçoit aussi, **s'ils tournent**, les outils de la stack : recherche web, génération d'images (ComfyUI), voix (Kokoro), transcription (Whisper), lecture de documents (Docling), stockage de fichiers.

### Pourquoi à la fois des skills et des bases ?

- Un **skill** est une *méthode* : le modèle voit sa liste (nom + description), en charge **une seule à la demande** (`view_skill`) et lit ses fichiers joints. C'est exactement le fonctionnement de tes skills OpenClaw.
- Une **base de connaissances** sert à *retrouver un détail* (« quel attribut pour… ? ») par recherche sémantique, sans savoir quelle skill ouvrir.

## Commandes

```bash
./stack agents                       # crée / met à jour tous les agents (idempotent, incrémental)
./stack agents video-director        # un seul agent
./stack agents --no-knowledge        # skills + modèle seulement (rapide, ne touche pas aux bases)
./stack test-agents                  # test d'acceptation : voir plus bas
```

**Incrémental** : chaque fichier de connaissance est comparé par son SHA-256 ; seuls les fichiers **nouveaux, modifiés ou supprimés** sont renvoyés. Sans changement dans le dépôt, `./stack agents` ne fait rien (quelques secondes). Un skill n'est mis à jour que si son contenu a changé.

**Le dépôt fait foi** : un agent modifié à la main dans l'interface est écrasé au prochain `./stack agents`. Pour un changement durable, modifie le dépôt.

## Arborescence

```
openwebui-agents/
  manifest.json                  # bases + agents (modèle de base, outils, suggestions, sondes de test)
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

```bash
python3 scripts/sync-video-knowledge.py     # recopie + nettoie depuis ~/.openclaw/agents/remotion-director/workspace/skills
git diff --stat openwebui-agents            # vérifier ce qui a changé
./stack agents                              # sur chaque machine : ne renvoie que la différence
```

La synchronisation **nettoie** les skills avant de les copier :
- balises de télémétrie (`hyperframes events`, `hyperframes usage`) supprimées ;
- section de promotion de l'application de bureau supprimée ;
- descriptions raccourcies (et réécrites pour les 13 skills Remotion, trop laconiques à l'origine).

**Exclus volontairement** (ils dépendent de CLI ou d'un environnement que le client n'a pas) : `media-use` (centré sur un compte HeyGen), `ajout-sonore`, `earshot`, `real-sound`. Les deux skills maison `plan-sonore` et `livraison-qa` reprennent leur doctrine utile (niveaux sonores, licences, Definition of Done) sans rien exécuter. Ils reviendront avec un conteneur de rendu.

Les skills « maison » (`origin: "own"` dans `skills.json`) ne sont **jamais** touchés par la synchronisation.

## Ajouter un autre agent

1. Créer `openwebui-agents/<dossier>/` avec `prompt.md`, `skills.json` et `skills/<id>/SKILL.md`.
2. Déclarer ses bases et l'agent dans `manifest.json` (modèle de base, outils, 3 suggestions, une « sonde » de test par base).
3. `./stack agents <id>` puis `./stack test-agents <id>`.

## Le test d'acceptation (`./stack test-agents`)

Il interroge **Open WebUI**, pas les fichiers :
- chaque base existe et contient **tous** ses documents ;
- chaque base répond à une **vraie recherche sémantique** (la « sonde » du manifeste) avec du contenu pertinent ;
- chaque skill existe, est actif, avec ses fichiers joints ;
- le modèle existe sur le bon modèle de base, avec son prompt identique au dépôt, ses suggestions, ses bases, ses skills et ses outils.

## L'outil `video_preflight`

Deux fonctions, en Python standard, sans dépendance :

- `verifier_composition_hyperframes(html)` : contrôle statique contre le **contrat officiel HyperFrames** — éléments chronométrés (`clip`, `data-start`, `data-duration`), timeline enregistrée dans `window.__timelines`, interdits (`Date.now`, `fetch`, timers, `repeat: -1`), médias (`muted`, `<audio>` avec `id`, pas de `crossorigin`), chemins d'assets, **cibles GSAP introuvables**, API Remotion mélangée.
- `verifier_storyboard(texte)` : chaque plan est chronométré, minutage cumulé, écart avec la durée demandée, fenêtres `reads` qui se chevauchent.

Validé sur les **exemples HTML réels des skills** : 0 faux positif. Le contrôle est **partiel** et le dit : il ne remplace pas `npx hyperframes check --json` sur la machine de l'utilisateur.

## Limites à connaître

- **Le chat n'a ni terminal ni rendu.** Le Video Director écrit les fichiers complets, les fait contrôler, donne les commandes exactes de rendu et raisonne sur ce que l'utilisateur lui rapporte. Il ne prétend jamais avoir rendu, vu ou écouté quoi que ce soit. Un conteneur de rendu optionnel (profil `video`) permettrait de fermer la boucle ; il reste à décider (licence Remotion, GPU).
- **Mode natif des outils requis** : les skills et les bases sont lus par le modèle via des outils intégrés d'Open WebUI. Le modèle de chat doit donc savoir appeler des outils (c'est le cas de Qwen 3.x servi avec `--jinja`).
- **Non testé en réel ici** : la qualité des réponses du modèle (pas de modèle de chat GPU en VM). Ce qui est vérifié : indexation, recherche sémantique, skills, modèle et outil.
- **Ne change pas le modèle d'embeddings après déploiement** : toutes les bases (et celles des clients) sont indexées avec BGE-M3.
