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

Les versions sont définies dans `versions.env`:

```bash
# 1. Modifier versions.env avec les nouvelles versions
nano versions.env

# 2. Puller les nouvelles images
./stack pull

# 3. Redéployer
./stack up -d
```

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


## Audit d'amélioration de nuit : `./stack audit-nocturne`

```bash
./stack audit-nocturne --cron           # installe la tâche (AUDIT_HEURE du .env, 01:30 par défaut)
./stack audit-nocturne --maintenant     # lance un audit tout de suite
./stack audit-nocturne --etat           # tâche installée, dernier rapport
./stack audit-nocturne --retirer-cron
```

À l'heure dite : Qwen4 et ComfyUI s'éteignent, **Qwen3.8-Flash-Next** démarre (`./stack llm flash`, chargement jusqu'à 15 min), neuf agents explorent le dépôt **en lecture seule** (agents et prompts, outils, infrastructure, modèles, exploitation, tests, sécurité, expérience, veille web via SearXNG) et notent leurs constats, puis une synthèse écrit le rapport (priorités impact/effort, gains rapides, chantiers, veille sourcée).

- **Rapport** : `data/audit-nocturne/AAAA-MM-JJ.md` (+ `.json` des constats bruts) et une conversation par nuit dans le dossier Open WebUI **« Rapports d'amélioration »** (compte administrateur de `.env`).
- **Retour du chat garanti** : Qwen4 est rallumé (et ComfyUI s'il tournait) dans tous les cas, échec ou délai dépassé compris. Délai total : `AUDIT_DUREE_MAX_MIN` (180). Pendant l'audit le chat est indisponible ; la surveillance est mise en sourdine (`data/audit-nocturne/en-cours`, expire après 8 h).
- **Garde-fous** : aucun outil d'écriture ; `.env`, `data/`, `.git/` illisibles ; secrets masqués ; pages web internes refusées.
- Flash-Next n'est pas branché sur LiteLLM : le script l'interroge directement (port 8000 du conteneur `vllm-b12x`).
- Réglages `.env` facultatifs : `AUDIT_HEURE`, `AUDIT_DUREE_MAX_MIN`, `AUDIT_AGENTS_PARALLELES` (3), `AUDIT_ETAPES_MAX` (30).
- ⚠️ Prévoir qu'il ne chevauche pas la sauvegarde (03:30) ni l'évaluation hebdomadaire des agents (dimanche 04:00, elle a besoin du chat) : l'audit rend le chat avant 04:30 au plus tard avec 180 min ; réduire `AUDIT_DUREE_MAX_MIN` à 120 si besoin.
