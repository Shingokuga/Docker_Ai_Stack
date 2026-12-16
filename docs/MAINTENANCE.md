# Guide de maintenance

## Sauvegarde

### Sauvegarde quotidienne : `./stack sauvegarde`

Sauvegarde **à chaud**, sans arrêter de service. Durée mesurée : environ 1 minute pour 2 Go.

```bash
./stack sauvegarde              # sauvegarde + rotation
./stack sauvegarde --verifier   # test de restauration de la dernière sauvegarde
./stack sauvegarde --cron       # installe la tâche quotidienne (SAUVEGARDE_HEURE, 03:30 par défaut)
```

Destination : `$SAUVEGARDES_DIR/quotidiennes/AAAA-MM-JJ_HHMM` (par défaut `~/sauvegardes-ustack`, hors du dépôt, mode 700). Pour passer sur un NAS, il suffit de changer `SAUVEGARDES_DIR` dans `.env`.

| Fichier | Contenu | Méthode |
|---|---|---|
| `postgres.sql.gz` | bases `openwebui`, `n8n`, `litellm`, `langfuse` | `pg_dumpall` (cohérent à l'instant T) |
| `qdrant/<collection>.snapshot` | vecteurs des fichiers, connaissances, mémoires | snapshot par l'API Qdrant |
| `fichiers.tar.gz` | `open-webui` (sans `cache`), `studio-video/projets`, `comfyui/output`, `comfyui/input`, `n8n`, `n8n_shared` | archive lue par un conteneur root jetable |
| `langfuse.tar.gz` | `s3` (traces Langfuse) | seulement si `SAUVEGARDE_LANGFUSE=true` |
| `.env`, `versions.env`, `depot.txt` | secrets, versions des images, commit git | copie (`.env` en 600) |

Non inclus : les modèles (`data/models`, `data/comfyui/models`, retéléchargeables avec `download-models.sh`), Redis (files d'attente) et ClickHouse (statistiques Langfuse). ClickHouse et le S3 sont copiés par `scripts/sauvegarde-pre-maj.sh`, qui arrête les services.

**Rotation** : les `SAUVEGARDE_GARDER` plus récentes (7 par défaut), plus celles du dimanche des 4 dernières semaines. Une sauvegarde en échec est marquée par un fichier `ECHEC` et supprimée à la passe suivante.

**Test de restauration** (`--verifier`) : relit les archives, restaure le dump dans un Postgres jetable (compte les comptes et conversations Open WebUI, les tables de chaque base), restaure chaque snapshot dans un Qdrant jetable et compte les points. Code de sortie 1 en cas d'échec. Le lancer après chaque changement de version de Postgres ou de Qdrant.

### Restaurer

Arrêter d'abord les services qui écrivent : `docker compose --env-file versions.env --env-file .env stop open-webui n8n n8n-worker litellm langfuse-web langfuse-worker`.

1. **Postgres** (sur une base vide : nouvelle installation, ou `data/postgres` déplacé) :
   `zcat SAUV/postgres.sql.gz | docker compose --env-file versions.env --env-file .env exec -T postgres psql -U postgres`
2. **Qdrant**, pour chaque collection :
   `curl -X POST "http://127.0.0.1:6333/collections/<collection>/snapshots/upload?priority=snapshot" -H "api-key: $QDRANT_API_KEY" -F "snapshot=@SAUV/qdrant/<collection>.snapshot"`
3. **Fichiers** (en root, car les dossiers appartiennent aux uid des conteneurs) :
   `docker run --rm --user 0 --entrypoint tar -v "$PWD/data:/data" -v SAUV:/sauv:ro <IMG_POSTGRES> xzf /sauv/fichiers.tar.gz -C /data`
4. `./stack up`, puis vérifier une conversation, un fichier et une image.

### Dossiers à sauvegarder

Les données critiques sont dans les dossiers suivants (relatifs à `DATA_DIR`, par défaut `./data`):

| Dossier | Service | Contenu |
|---------|---------|---------|
| `data/postgres` | PostgreSQL | Bases de données n8n, Langfuse, LiteLLM, Open WebUI |
| `data/redis` | Redis | File d'attente n8n, Langfuse, cache LiteLLM |
| `data/qdrant` | Qdrant | Vecteurs pour RAG |
| `data/ollama` | Ollama | Modèles LLM locaux |
| `data/models` | llama-server | Modèles GGUF |
| `data/open-webui` | Open WebUI | Fichiers de l'application (la base est dans Postgres) |
| `data/n8n` | n8n | Workflows et exécutions |
| `data/n8n_shared` | n8n | Fichiers partagés |
| `data/portainer` | Portainer | Configuration Portainer |
| `data/caddy` | Caddy | Certificats TLS |
| `data/comfyui` | ComfyUI | Modèles, output, custom nodes |
| `data/whisper` | Whisper | Cache HuggingFace |
| `data/clickhouse` | ClickHouse | Traces Langfuse |
| `data/s3` | RustFS (S3) | Stockage objets |

`data/postgres` est en mode 700, propriétaire utilisateur interne du conteneur. Une sauvegarde par copie de fichiers exige root et la stack arrêtée. Copier les fichiers d'une base en marche n'est pas cohérent. C'est pourquoi `./stack sauvegarde` passe par `pg_dumpall`.

## Monitoring et alertes

### Surveillance : `./stack surveillance`

Contrôle toutes les 5 minutes (tâche cron : `./stack surveillance --cron`) ; **alerte seulement quand l'état change** (un message à l'apparition d'un problème, un « Rétabli » à sa disparition).

| Contrôle | Alerte |
|---|---|
| Conteneurs | malsain, redémarrage en boucle, arrêté avec un code d'erreur, service qui tournait et ne tourne plus |
| GPU | `nvidia-smi` en erreur (pilote mis à jour sans redémarrage), température ≥ 85 °C |
| Disques | racine ou dossier de sauvegarde sous 10 % libres |
| Modèle de chat | vrai appel d'un jeton via LiteLLM : pas de réponse, ou plus de 60 s |
| ComfyUI | faux manque de mémoire (« Requested 4 bytes ») : **redémarrage automatique** puis message |
| Sauvegarde | aucune sauvegarde réussie depuis 26 h (si la tâche de sauvegarde est installée) |

Envoi : webhook n8n `ustack-alertes`, workflow « Alertes de la stack » créé par `./stack alertes-n8n` (webhook → Telegram). Une fois : dans n8n, renseigner l'identifiant Telegram (jeton du bot de @BotFather) et le chat ID dans le nœud Telegram, activer le workflow, puis `./stack surveillance --test`. Tant que n8n ne répond pas, les alertes restent dans `data/surveillance/alertes.log`. État courant : `data/surveillance/etat.json`.

### Supervision basique

```bash
# Vérifier l'état des conteneurs
./stack ps

# Consulter les logs d'un service
./stack logs -f service-name

# Tester la stack
./test-stack.sh
```

### GPU

```bash
# Vérifier l'utilisation GPU
nvidia-smi
```

## Logs

### Consulter les logs

```bash
# Logs d'un service spécifique
./stack logs -f open-webui

# Logs de tous les services
./stack logs

# Dernières lignes
./stack logs --tail=100 service-name
```

### Rotation

La rotation des logs est déjà configurée dans `docker-compose.yml` pour les 24 services : driver `json-file`, `max-size` 10 Mo, `max-file` 3.

## Mises à jour

### Mise à jour des versions des images

**Voie recommandée** (sauvegarde automatique, test de santé, retour arrière si ça casse) :

```bash
./stack update --dry-run     # voir ce qui changerait
./stack update               # mise à jour des images, avec rollback automatique en cas d'échec
./stack upgrade --check      # mise à jour de l'installation elle-même (code du dépôt), puis sans --check
```

Sur un client : `./stack parc maj <client>` depuis l'instance principale, jamais `./stack upgrade` à la main.

**Voie manuelle** (à éviter : aucun retour arrière automatique). Les versions sont définies dans `versions.env`:

```bash
# 1. Modifier versions.env avec les nouvelles versions
nano versions.env

# 2. Puller les nouvelles images
./stack pull

# 3. Redéployer
./stack up -d
```

### Versions figées par empreinte (`versions.env` + `compose-images.lock`)

Chaque image de registre est écrite `repo:tag@sha256:<empreinte>` dans `versions.env`. Docker tire l'**empreinte** :
le tag n'est là que pour la lecture. Un tag déplacé par l'éditeur, ou un registre compromis, ne change donc rien à ce
qui tourne : deux installations de la même version ont des images identiques à l'octet près, et un retour arrière
remet exactement le contenu d'avant.

`compose-images.lock` (commité) liste, pour chaque service de tous les profils, l'image réellement utilisée :
`registre` (figée par empreinte) ou `build-local` (construite depuis un Dockerfile du dépôt, sans empreinte de
registre). Il ne contient aucun secret : seul le champ `image` de la configuration est extrait.

**Changer la version d'une image** (sur la machine de test, jamais en prod directement) :

```bash
./stack maj                                   # liste les nouvelles versions (« + empreinte @sha256 a fixer »)
docker pull ghcr.io/ORG/IMAGE:NOUVEAU_TAG     # tirer le nouveau tag
docker image inspect -f '{{range .RepoDigests}}{{println .}}{{end}}' ghcr.io/ORG/IMAGE:NOUVEAU_TAG
#   -> recopier l'empreinte du MEME depot (repo@sha256:...) : c'est l'empreinte d'index multi-architecture
nano versions.env                             # IMG_X=repo:NOUVEAU_TAG@sha256:<empreinte>  (tag ET empreinte)
python3 scripts/verrou-images.py              # regenere compose-images.lock
python3 scripts/verrou-images.py --verifier   # code 0 = verrou a jour, aucune image de registre sans empreinte
./stack update --dry-run && ./stack update    # test, avec retour arriere automatique en cas d'echec
```

Committer ensemble `versions.env` et `compose-images.lock`. Ne jamais changer le tag sans l'empreinte : l'ancienne
empreinte gagnerait et l'image ne changerait pas. Une image écrite en dur dans `docker-compose.yml` (ex. profil
`vllm-qwen4`) suit la même règle. `verrou-images.py` se lance sur une machine installée (il lui faut un `.env`).

Le `.env` d'une machine ne doit **pas** redéfinir de `IMG_*` : chargé après `versions.env`, il l'emporterait (sans
empreinte) et `./stack doctor` signalerait des écarts.

Changer `versions.env` (ne serait-ce qu'en ajoutant des empreintes) fait **recréer** les conteneurs concernés au
prochain `./stack upgrade` : coupure de quelques secondes à quelques minutes par service, même si l'image est la même.

### Revenir en arrière après une mise à jour

**Automatique, pendant `./stack upgrade`** : si le test de santé (étape 5) échoue, l'upgrade remet tout seul le code
(`git reset` sur le commit d'avant), `.env`, `versions.env`, et — si des images changeaient — les **données**
(instantané des bases Postgres et du dossier Open WebUI pris juste avant la recréation), puis relance les conteneurs.
Le dossier de sauvegarde temporaire est affiché et conservé.

**À la main, si un problème apparaît APRÈS un upgrade réussi** (test de santé passé, mais une fonction cassée) :

```bash
cat .derniere-maj.json                         # {"de": "<ancien commit>", "vers": "<nouveau>"}
bash scripts/instantane-maj.sh liste           # instantanés de données d'avant mise à jour (3 derniers gardés)
git reset --hard <ancien commit>               # code + versions.env + compose-images.lock d'avant
./stack up -d                                  # recrée les conteneurs sur les images d'avant (empreintes)
# seulement si une base a été migrée par la nouvelle version (Open WebUI, LiteLLM, n8n, Langfuse...) :
bash scripts/instantane-maj.sh restaurer ~/sauvegardes-ustack/avant-maj/<AAAA-MM-JJ_HHMMSS>
./stack openwebui --sans-test                  # remet outils, fonctions et agents de l'ancienne version
```

Limites : restaurer un instantané **efface** ce qui a été écrit depuis (conversations, fichiers déposés) ; l'instantané
n'existe que si `versions.env` changeait dans cet upgrade (sinon aucune base n'a été migrée, `git reset` + `./stack up -d`
suffisent). Les vecteurs (Qdrant) et ClickHouse ne sont pas dans l'instantané : la sauvegarde quotidienne les couvre.
Une image d'avant supprimée par le nettoyage (`docker image prune`) est simplement re-téléchargée : son empreinte garantit
que c'est la même.

### Mise à jour des configurations

Après modification de `.env`, recréez le conteneur :

```bash
# Modifier la configuration
nano .env

# Recréer le conteneur (recharge les variables d'environnement)
./stack up -d service-name
```

`./stack restart` ne relit pas les variables d'environnement : il redémarre simplement le conteneur avec la même configuration.

### Mise à jour des modèles

```bash
# Télécharger les modèles
./download-models.sh

# Recréer llama-server (recharge les modèles GGUF)
./stack up -d llama-server
```

## Nettoyage

### Images orphelines

```bash
docker image prune -f
```

Attention : `docker image prune` supprime les images inutilisées de tout l'hôte, pas seulement de cette stack.

## Données personnelles (RGPD)

Export et effacement complet d'un compte, inventaire des données, points à décider : [RGPD.md](RGPD.md).
