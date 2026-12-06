# RGPD : données personnelles dans la stack

À qui s'adresse ce document : à l'exploitant de la stack (toi), pour répondre à un client ou à une personne qui exerce ses droits. Il dit où sont les données, ce que la stack fournit et ce qui reste à décider. Ce n'est pas un avis juridique.

## Rôles

| Situation | Client | Exploitant de la stack |
|---|---|---|
| Instance hébergée sur ton serveur | responsable de traitement | **sous-traitant** (art. 28) : contrat de sous-traitance obligatoire |
| Stack installée chez le client, maintenue par toi | responsable de traitement | sous-traitant pour la maintenance (accès aux données) |

Une instance Open WebUI par client : les données d'un client ne sont jamais dans la base d'un autre.

## Où sont les données

| Lieu | Contenu personnel | Effacé par `supprimer-compte` |
|---|---|---|
| Postgres, base `openwebui` | compte, conversations, mémoires, notes, dossiers, retours, agenda | oui |
| `data/open-webui/uploads` | fichiers téléversés et générés | oui |
| Qdrant | vecteurs des fichiers, des bases de connaissances et des mémoires | oui |
| `data/open-webui/user_files` (Fileshed) | espace de travail de l'utilisateur | oui |
| `data/studio-video/projets/<id>` | projets vidéo | oui |
| `data/comfyui/output` | images générées (sans lien vers le compte) | non : purge par date à prévoir |
| Langfuse (ClickHouse, S3) | **contenu complet des échanges avec le modèle**, sans identité de l'utilisateur | non (voir « À décider ») |
| LiteLLM, journaux de consommation | jetons, durée, clé d'instance ; pas de contenu | sans objet |
| Sauvegardes (`SAUVEGARDES_DIR`) | copie de tout ce qui précède | non : disparaît avec la rotation (28 jours au plus) |

Sorties vers l'extérieur : la **recherche web** (SearXNG) transmet les requêtes de recherche aux moteurs publics ; les **alertes Telegram** ne contiennent que des noms de services et des chiffres. Les modèles (chat, images, voix) tournent sur la machine : aucune conversation n'est envoyée à un fournisseur d'IA.

## Droits des personnes

| Droit | Commande | Délai légal |
|---|---|---|
| Accès, portabilité (art. 15, 20) | `./stack exporter-compte <email>` → archive zip (conversations, mémoires, notes, dossiers, fichiers, Fileshed) dans `SAUVEGARDES_DIR/exports`, mode 600 | 1 mois |
| Effacement (art. 17) | `./stack supprimer-compte <email>` (simulation), puis `--confirmer` | 1 mois |
| Rectification | l'utilisateur modifie son profil, ses mémoires et ses notes lui-même | 1 mois |

Après un effacement, prévenir la personne que les sauvegardes en gardent une copie jusqu'à leur rotation (28 jours au plus), et qu'aucune restauration ne sera faite sans nouvel effacement.

## Sécurité (art. 32) : ce qui est en place

- Comptes créés par l'administrateur uniquement (inscription fermée), comptes en attente par défaut.
- Isolation entre comptes vérifiée par `./stack test-isolation` (API et outils).
- Les utilisateurs ne peuvent pas modifier le prompt système ni les paramètres des agents.
- CORS limité aux adresses de l'instance ; HTTPS (Caddy, tunnel).
- Secrets contrôlés (`./stack controle-secrets`), `.env` en 600, aucun secret dans git.
- Sauvegardes quotidiennes chiffrées par les droits du système (dossier 700), restauration testée (`./stack sauvegarde --verifier`).
- Surveillance et alertes (`./stack surveillance`).

## À décider (exploitant)

1. **Contenu des échanges dans Langfuse.** Aujourd'hui, chaque prompt et chaque réponse y sont copiés, sans lien vers le compte : impossible de les retrouver pour une personne donnée, donc de les effacer à sa demande. Deux options :
   - `turn_off_message_logging: true` dans `litellm_settings` : Langfuse ne garde plus que les chiffres (jetons, latence, erreurs), plus aucun contenu. Recommandé pour les instances clients.
   - garder le contenu (utile pour déboguer les agents) et fixer une durée de conservation courte des traces (7 à 30 jours).
2. **Durée de conservation des conversations.** Open WebUI ne supprime rien de lui-même. À fixer avec chaque client (par exemple 12 mois après la dernière activité), puis automatiser la purge.
3. **Images générées** (`data/comfyui/output`) : purge au-delà d'une durée à fixer.

## Modèles

### Registre des traitements (à remplir par le client, avec ton aide)

| Rubrique | Contenu type |
|---|---|
| Finalité | assistance par IA aux collaborateurs : rédaction, analyse de documents, création d'images et de vidéos |
| Personnes concernées | collaborateurs du client ; personnes citées dans les documents et conversations |
| Données | identité professionnelle (nom, e-mail), contenu des conversations et documents |
| Destinataires | collaborateurs habilités ; sous-traitant : <ton entreprise> (hébergement, maintenance) |
| Transferts hors UE | aucun (modèles locaux) ; recherche web : requêtes envoyées aux moteurs publics |
| Durées | conversations : <à fixer> ; sauvegardes : 28 jours au plus ; traces techniques : <à fixer> |
| Sécurité | voir la section « Sécurité » ci-dessus |

### Mention d'information (à afficher aux utilisateurs, par exemple en bannière Open WebUI)

> Cet assistant fonctionne sur un serveur dédié : vos conversations et vos fichiers ne sont pas envoyés à un fournisseur d'IA externe. Ils sont conservés <durée> et sauvegardés 28 jours au plus. Les recherches web passent par des moteurs publics. Pour consulter, exporter ou effacer vos données : <contact>.

### Contrat de sous-traitance (art. 28) : points à couvrir

Objet et durée ; nature des données ; instructions documentées du client ; confidentialité des personnes habilitées ; mesures de sécurité (section ci-dessus) ; sous-traitants ultérieurs (aucun, ou l'hébergeur de la machine) ; aide pour les demandes des personnes (`exporter-compte`, `supprimer-compte`) ; notification des violations sans délai (sous 48 h, pour que le client tienne ses 72 h) ; restitution ou effacement des données en fin de contrat ; droit d'audit.
