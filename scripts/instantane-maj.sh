#!/usr/bin/env bash
# Instantane des donnees juste AVANT une mise a jour, et retour exact a cet instantane si la mise a jour echoue.
#
#   bash scripts/instantane-maj.sh creer              -> derniere ligne : INSTANTANE=<dossier>
#   bash scripts/instantane-maj.sh restaurer <dossier>
#   bash scripts/instantane-maj.sh liste
#
# Pourquoi : une nouvelle version d'Open WebUI (ou de LiteLLM, n8n, Langfuse...) MIGRE sa base au demarrage, sans
# retour possible. Remettre l'ancienne image ne suffit pas : elle ne sait pas lire une base deja migree. Il faut
# remettre les donnees d'avant la migration. Ce script le fait :
#   creer     : un dump par base Postgres (pg_dump -Fc) + le dossier data/open-webui (sans le cache), a chaud,
#               dans $SAUVEGARDES_DIR/avant-maj/AAAA-MM-JJ_HHMMSS (defaut ~/sauvegardes-ustack) ; garde les 3 derniers.
#   restaurer : arrete les services applicatifs (pas Postgres, pas les modeles sur GPU), recree chaque base a
#               l'identique depuis son dump, remet data/open-webui, puis relance ce qui tournait.
# Autonome : s'execute depuis la racine d'une installation, meme ancienne (./stack parc maj l'envoie par SSH :
# ssh hote "cd <chemin> && bash -s -- creer" < scripts/instantane-maj.sh).
# Les vecteurs (Qdrant) et ClickHouse ne sont pas migres par ces mises a jour : la sauvegarde quotidienne les couvre.
set -euo pipefail

DC=(docker compose --env-file versions.env --env-file .env)
[ -f .env ] && [ -f versions.env ] || { echo "❌ lancer depuis la racine de l'installation (.env et versions.env)" >&2; exit 2; }
val() { { grep -E "^$1=" "$2" 2>/dev/null || true; } | tail -1 | cut -d= -f2- | sed -e "s/^[\"']//" -e "s/[\"']\$//"; }
DATA_DIR=$(val DATA_DIR .env); DATA_DIR=${DATA_DIR:-./data}
DATA_ABS=$(cd "$DATA_DIR" && pwd)
SAUV=$(val SAUVEGARDES_DIR .env); SAUV=${SAUV:-$HOME/sauvegardes-ustack}
SAUV=${SAUV/#\~/$HOME}
RACINE="$SAUV/avant-maj"
PGU=$(val POSTGRES_USER .env); PGU=${PGU:-postgres}
IMG=$(val IMG_POSTGRES versions.env)
# services jamais arretes par la restauration : la base elle-meme, et les modeles (longs a recharger sur GPU)
GARDER=" postgres basalt sglang vllm vllm-b12x vllm-inkling llama-server llama-spark llama-vision comfyui bge-embed bge-rerank "

pg() { "${DC[@]}" ps -q postgres 2>/dev/null | head -1; }
root() { docker run --rm --user 0 --entrypoint sh -v "$DATA_ABS:/data" -v "$1:/sauv" "$IMG" -c "$2"; }

creer() {
    local cid dest db n=0
    cid=$(pg); [ -n "$cid" ] || { echo "❌ Postgres n'est pas demarre" >&2; exit 1; }
    dest="$RACINE/$(date +%F_%H%M%S)"
    mkdir -p "$dest"; chmod 700 "$RACINE" "$dest"
    for db in $(docker exec "$cid" psql -U "$PGU" -d postgres -tAc \
                "SELECT datname FROM pg_database WHERE NOT datistemplate AND datname <> 'postgres' ORDER BY 1"); do
        docker exec "$cid" pg_dump -U "$PGU" -Fc "$db" > "$dest/db-$db.dump"
        docker exec -i "$cid" pg_restore -l < "$dest/db-$db.dump" >/dev/null \
            || { echo "❌ dump illisible : $db" >&2; exit 1; }
        n=$((n + 1))
    done
    if [ -d "$DATA_ABS/open-webui" ]; then
        root "$dest" "tar -C /data -czf /sauv/open-webui.tar.gz --exclude=open-webui/cache open-webui && chmod 600 /sauv/open-webui.tar.gz && chown $(id -u):$(id -g) /sauv/open-webui.tar.gz"
    fi
    git rev-parse HEAD > "$dest/commit.txt" 2>/dev/null || true
    cp versions.env "$dest/versions.env"
    echo "💾 instantane : $n base(s) + fichiers Open WebUI ($(du -sh "$dest" | cut -f1)) dans $dest"
    # rotation : les 3 plus recents
    ls -1d "$RACINE"/*/ 2>/dev/null | sort | head -n -3 | while read -r vieux; do rm -rf "$vieux"; done
    echo "INSTANTANE=$dest"
}

restaurer() {
    local dest="${1:?usage: restaurer <dossier>}" cid s f db
    [ -d "$dest" ] || { echo "❌ instantane introuvable : $dest" >&2; exit 1; }
    ls "$dest"/db-*.dump >/dev/null 2>&1 || { echo "❌ aucun dump dans $dest" >&2; exit 1; }
    "${DC[@]}" up -d postgres >/dev/null
    for _ in $(seq 1 30); do cid=$(pg); [ -n "$cid" ] && docker exec "$cid" pg_isready -q -U "$PGU" && break; sleep 2; done
    local -a arretes=()
    for s in $("${DC[@]}" ps --services --status running --status restarting); do
        [[ "$GARDER" == *" $s "* ]] || arretes+=("$s")
    done
    if ((${#arretes[@]})); then
        echo "arret pendant la restauration : ${arretes[*]}"
        "${DC[@]}" stop "${arretes[@]}" >/dev/null
    fi
    for f in "$dest"/db-*.dump; do
        db=$(basename "$f" .dump); db=${db#db-}
        docker exec "$cid" psql -v ON_ERROR_STOP=1 -q -U "$PGU" -d postgres -c "DROP DATABASE IF EXISTS \"$db\" WITH (FORCE)"
        docker exec -i "$cid" pg_restore -U "$PGU" -C -d postgres < "$f"
        echo "   ✅ base $db restauree"
    done
    if [ -f "$dest/open-webui.tar.gz" ]; then
        root "$dest" "find /data/open-webui -mindepth 1 -maxdepth 1 ! -name cache -exec rm -rf {} + ; tar -C /data -xzf /sauv/open-webui.tar.gz"
        echo "   ✅ fichiers Open WebUI restaures"
    fi
    if ((${#arretes[@]})); then
        "${DC[@]}" up -d "${arretes[@]}" >/dev/null 2>&1 || "${DC[@]}" up -d >/dev/null 2>&1 || true
    fi
    echo "✅ donnees remises a l'etat de $(basename "$dest")"
}

case "${1:-}" in
    creer) creer ;;
    restaurer) restaurer "${2:-}" ;;
    liste) ls -1d "$RACINE"/*/ 2>/dev/null || echo "(aucun instantane)" ;;
    *) sed -n '2,16p' "$0" 2>/dev/null || true; exit 2 ;;
esac
