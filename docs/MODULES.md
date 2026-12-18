# Installation modulaire

La stack s'installe par **modules** : on ne met chez le client que ce dont il a besoin. Le catalogue est dans
`config/modules.json` ; le choix est écrit dans `.env` (`MODULES=`).

## Le socle (toujours installé)

Open WebUI, LiteLLM, le modèle de chat (choisi selon la carte graphique), embeddings et reranker, recherche web
simple (SearXNG), lecture de documents (Docling), Postgres, Redis, Qdrant, Caddy, les deux orchestrateurs et les
outils documents (Word, PDF, Excel, PowerPoint, factures).

**Les outils de l'administrateur sont toujours installés, quel que soit le choix** : supervision (Langfuse,
ClickHouse, rapport quotidien), état de la stack, Portainer, bac à sable de code (Open Terminal). Seul ce qui apporte
du métier au client est un module. Metabase reste à part, comme avant (`./stack bi`).

## Les modules

| Catégorie | Modules |
|---|---|
| Capacités | Lecture des PDF par la vision · Images · Musique, sons et vidéo (avec Video Director) · Voix · Comptes rendus de réunion · Automatisations (n8n) · Navigation web |
| Agents métiers | Commercial · Marketing · Juridique & Conformité · Données publiques · Directeur Artistique |
| Modèles de demande | une case par section (Réunions, E-mails, Vente, Marketing, Images, Juridique, RH, Finance, Projets, Rédaction, Recherche, Stratégie, Réseaux sociaux, Productivité) |

Un module qui en demande un autre le coche avec lui (Musique et vidéo → Images et Voix ; Comptes rendus → Voix ;
Directeur Artistique → Images). Sans carte graphique, les modules qui en ont besoin sont grisés.

## Prérèglages

| Prérèglage | Contenu |
|---|---|
| `minimal` | le socle seul : chat, recherche web simple, lecture de documents (Docling) |
| `standard` | socle + images, voix, réunions, automatisations, navigation, agents métiers, tous les modèles de demande |
| `premium` | tout : standard + musique et vidéo, lecture des PDF par la vision |

## Commandes

```bash
bash install.sh                       # menu à cocher (Espace), m / s / p pour un prérèglage, Entrée pour valider
bash install.sh --modules=standard    # sans menu (aussi : --yes --modules=premium)
bash install.sh --modules=images,voix,agent-commercial,modeles-vente

./stack modules                       # changer après l'installation : menu, puis services démarrés ou arrêtés,
                                      # outils, agents et modèles de demande mis à jour
./stack modules liste                 # ce qui est installé
./stack modules grille standard       # grille de prix d'un choix (ou des modules installés, sans argument)
./stack modules grille premium --sortie devis.md
```

## Ce qui s'adapte tout seul

- **Services** : chaque module a son profil Docker (`COMPOSE_PROFILES` est recalculé ; le backend de chat n'est pas
  touché).
- **Agents** : un agent dont le module n'est pas installé n'est pas créé (il est retiré s'il existait).
- **Orchestrateurs** : leur prompt ne cite que les agents et les fonctions installés (tableau des agents, commandes,
  fonctions). Sans aucun agent métier, la délégation disparaît. Pour qu'un paragraphe dépende d'un module, l'entourer
  de `<!-- si:<module> -->` … `<!-- fin:<module> -->` (`si:agents` = au moins un agent métier installé).
- **Outils, boutons du chat, modèles de demande, guide d'accueil** : seulement ceux des modules installés.
- **Voix** : sans le module Voix, la dictée et la lecture passent par le navigateur.
- **Images** : sans le module Images, la génération d'images d'Open WebUI est coupée.

## Stack installée avant les modules

`MODULES` vide ou absent = **installation complète d'avant** : rien ne s'arrête. Au premier `./stack` après la mise à
jour, les services qui démarraient toujours (n8n, studio vidéo, voix, diarisation, Obscura)
sont ajoutés à `COMPOSE_PROFILES`, puisqu'ils ont maintenant un profil.

## Mail et agenda

Plus de module : l'agenda est intégré à Open WebUI (synchronisation CalDAV dans les deux sens) et le mail se
branche par les connecteurs. Les outils maison `mail_imap` et `agenda_caldav` ne sont plus installés quand `MODULES` est
choisi ; une stack installée avant les modules les garde.

## Prix

La grille lit `config/tarifs.json` (montants HT, **fichier perso jamais versionné** : il ne part pas chez le client).
Modèle : `config/tarifs.exemple.json`. Sans ce fichier, la grille affiche les modules sans prix.
