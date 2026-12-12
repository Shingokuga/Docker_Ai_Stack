#!/usr/bin/env bash
# Sauvegarde quotidienne A CHAUD (aucun service arrete).
#
#   scripts/sauvegarde.sh                    sauvegarde + rotation
#   scripts/sauvegarde.sh --verifier [DIR]   test de restauration (derniere sauvegarde par defaut)
#   scripts/sauvegarde.sh --cron             installe la tache cron quotidienne (SAUVEGARDE_HEURE, 03:30)
#
# Destination : $SAUVEGARDES_DIR/quotidiennes/AAAA-MM-JJ_HHMM (defaut ~/sauvegardes-ustack, hors du depot).
# Mettre SAUVEGARDES_DIR sur le NAS quand il existera.
#   postgres.sql.gz        toutes les bases (Open WebUI, n8n, LiteLLM, Langfuse) : pg_dumpall
#   qdrant/<collection>.snapshot   snapshots via l'API (fichiers, connaissances, memoires)
#   fichiers.tar.gz        data/{dossier Open WebUI reel (open-webui-14...) + open-webui (sans cache), studio-video/projets, comfyui/output, comfyui/input, n8n, n8n_shared}
#   langfuse.tar.gz        data/s3 (seulement si SAUVEGARDE_LANGFUSE=true ; ClickHouse : sauvegarde-pre-maj.sh)
#   open-webui.txt         base et dossier Open WebUI reellement sauvegardes (lus par --verifier)
#   versions.env, .env, depot.txt (commit git)
# Rotation : SAUVEGARDE_GARDER (defaut 7) quotidiennes + les sauvegardes du dimanche des 4 dernieres semaines.
# Restauration complete : voir docs/SAUVEGARDES.md.
set -euo pipefail
cd "$(dirname "$0")/.."

lire_env() { grep -E "^$1=" .env 2>/dev/null | tail -1 | cut -d= -f2- || true; }
DC=(docker compose --env-file versions.env --env-file .env)
DATA_DIR=$(lire_env DATA_DIR); DATA_DIR=${DATA_DIR:-./data}
RACINE=$(lire_env SAUVEGARDES_DIR); RACINE=${RACINE:-${SAUVEGARDES_DIR:-$HOME/sauvegardes-ustack}}
RACINE="${RACINE/#\~/$HOME}/quotidiennes"
GARDER=$(lire_env SAUVEGARDE_GARDER); GARDER=${GARDER:-7}
LANGFUSE=$(lire_env SAUVEGARDE_LANGFUSE); LANGFUSE=${LANGFUSE:-false}
IMAGE=$(grep -E '^IMG_POSTGRES=' versions.env | cut -d= -f2)
# Conteneur root jetable (image deja presente) : lit les fichiers appartenant a d'autres uid.
root() { local dest=$1; shift; docker run --rm --user 0 --entrypoint "$1" -v "$PWD/$DATA_DIR:/data:ro" -v "$dest:/sauv" "$IMAGE" "${@:2}"; }
actif() { "${DC[@]}" ps --services --status running 2>/dev/null | grep -qx "$1"; }
log() { echo "[$(date +%T)] $*"; }
# Base et dossier de donnees REELLEMENT utilises par Open WebUI (lus sur le conteneur qui tourne).
# Une maj peut creer une nouvelle base / un nouveau dossier (v0.14 : openwebui14, data/open-webui-14) :
# ne jamais coder « openwebui » ni « open-webui » en dur (AGENTS.md §8), sinon la sauvegarde rate les donnees vivantes.
OWUI_DB=openwebui; OWUI_DIR=open-webui
resoudre_owui() {
    local cid url src racine
    cid=$("${DC[@]}" ps -q open-webui 2>/dev/null | head -1)
    [[ -n "$cid" ]] || return 0
    url=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$cid" | grep -m1 '^DATABASE_URL=' || true)
    if [[ "$url" =~ /([A-Za-z0-9_-]+)(\?.*)?$ ]]; then OWUI_DB=${BASH_REMATCH[1]}; fi
    src=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/app/backend/data"}}{{.Source}}{{end}}{{end}}' "$cid")
    racine=$(realpath "$DATA_DIR" 2>/dev/null || echo "$DATA_DIR")
    if [[ -n "$src" && "$src" == "$racine"/* && "${src#"$racine"/}" != */* ]]; then OWUI_DIR=${src#"$racine"/}; fi
}

if [[ "${1:-}" == "--cron" ]]; then
    HEURE=$(lire_env SAUVEGARDE_HEURE); HEURE=${HEURE:-03:30}
    ligne="${HEURE#*:} ${HEURE%%:*} * * * cd $PWD && scripts/sauvegarde.sh >> $HOME/sauvegardes-ustack.log 2>&1 # ustack-sauvegarde"
    { crontab -l 2>/dev/null | grep -v '# ustack-sauvegarde' || true; echo "$ligne"; } | crontab -
    echo "Tache installee : $ligne"; exit 0
fi

if [[ "${1:-}" == "--verifier" ]]; then
    SAUV=${2:-$(for d in $(ls -d "$RACINE"/*/ 2>/dev/null | sort -r); do [[ -e "$d/ECHEC" ]] || { echo "$d"; break; }; done)}
    SAUV=$(realpath "${SAUV:?aucune sauvegarde dans $RACINE}")
    log "verification de $SAUV"
    erreurs=0
    gzip -t "$SAUV/postgres.sql.gz" && log "dump SQL lisible" || { log "ERREUR dump SQL"; erreurs=1; }
    root "$SAUV" tar tzf /sauv/fichiers.tar.gz >/dev/null && log "archive fichiers lisible" || { log "ERREUR archive"; erreurs=1; }
    # Restauration reelle du dump dans un Postgres jetable (aucun lien avec la stack).
    nom="ustack-verif-sauvegarde-$$"
    docker run -d --rm --name "$nom" -e POSTGRES_PASSWORD=verif "$IMAGE" >/dev/null
    trap 'docker rm -f "$nom" >/dev/null 2>&1 || true' EXIT
    for _ in $(seq 60); do docker exec "$nom" pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done
    sleep 2
    zcat "$SAUV/postgres.sql.gz" | docker exec -i "$nom" psql -q -U postgres -d postgres >/dev/null 2>"$SAUV/.verif-erreurs.log" || true
    # Base Open WebUI notee a la sauvegarde (open-webui.txt) ; a defaut, celle d'avant la v0.14.
    vdb=openwebui; [[ -s "$SAUV/open-webui.txt" ]] && vdb=$(sed -n 's/^db=//p' "$SAUV/open-webui.txt")
    n=$(docker exec "$nom" psql -tA -U postgres -d "$vdb" -c 'select count(*) from "user"' 2>/dev/null || echo "")
    c=$(docker exec "$nom" psql -tA -U postgres -d "$vdb" -c 'select count(*) from chat' 2>/dev/null || echo "")
    if [[ -n "$n" && -n "$c" && "$c" -gt 0 ]]; then log "restauration Postgres OK : base $vdb : $n comptes, $c conversations Open WebUI"
    else log "ERREUR : base $vdb non restauree ou sans conversation (voir $SAUV/.verif-erreurs.log)"; erreurs=1; fi
    # Les fichiers de l'instance active doivent etre dans l'archive.
    vdir=open-webui; [[ -s "$SAUV/open-webui.txt" ]] && vdir=$(sed -n 's/^dir=//p' "$SAUV/open-webui.txt")
    # (liste complete puis grep : « grep -q » ferme le tube tot et fait echouer tar sous pipefail)
    liste=$(root "$SAUV" tar tzf /sauv/fichiers.tar.gz | cut -d/ -f1 | sort -u)
    if grep -qx "$vdir" <<<"$liste"; then log "archive fichiers : $vdir/ present"
    else log "ERREUR : $vdir/ absent de l'archive fichiers"; erreurs=1; fi
    for b in n8n litellm langfuse; do
        t=$(docker exec "$nom" psql -tA -U postgres -d "$b" -c "select count(*) from information_schema.tables where table_schema='public'" 2>/dev/null || echo 0)
        ((t > 0)) && log "base $b : $t tables" || { log "ERREUR : base $b vide"; erreurs=1; }
    done
    # Restauration reelle des snapshots dans un Qdrant jetable, puis comptage des points.
    nomq="ustack-verif-qdrant-$$"
    docker run -d --rm --name "$nomq" "$(grep -E '^IMG_QDRANT=' versions.env | cut -d= -f2)" >/dev/null
    trap 'docker rm -f "$nom" "$nomq" >/dev/null 2>&1 || true' EXIT
    ipq=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$nomq")
    for _ in $(seq 30); do curl -sf "http://$ipq:6333/healthz" >/dev/null && break; sleep 1; done
    for s in "$SAUV"/qdrant/*.snapshot; do
        col=$(basename "$s" .snapshot)
        if curl -sf -X POST "http://$ipq:6333/collections/$col/snapshots/upload?wait=true" -F "snapshot=@$s" >/dev/null; then
            pts=$(curl -sf "http://$ipq:6333/collections/$col" | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["points_count"])')
            log "qdrant $col restauree : $pts points"
        else log "ERREUR : snapshot $col non restaurable"; erreurs=1; fi
    done
    ((erreurs == 0)) && { log "VERIFICATION OK"; rm -f "$SAUV/.verif-erreurs.log"; } || log "VERIFICATION EN ECHEC"
    exit "$erreurs"
fi

SAUV="$RACINE/$(date +%F_%H%M)"
mkdir -p "$SAUV/qdrant"; chmod 700 "$RACINE" "$SAUV"
log "sauvegarde dans $SAUV"
resoudre_owui
printf 'db=%s\ndir=%s\n' "$OWUI_DB" "$OWUI_DIR" > "$SAUV/open-webui.txt"
log "Open WebUI : base $OWUI_DB, dossier $DATA_DIR/$OWUI_DIR"
echec() { log "ECHEC : $*"; touch "$SAUV/ECHEC"; exit 1; }

# 1. Postgres (coherent a l'instant T, service en marche)
actif postgres || echec "postgres arrete"
"${DC[@]}" exec -T postgres pg_dumpall -U postgres | gzip > "$SAUV/postgres.sql.gz"
bases=$(zcat "$SAUV/postgres.sql.gz" | grep -E '^CREATE DATABASE ' || true)
for b in "$OWUI_DB" n8n litellm langfuse; do
    grep -qE "^CREATE DATABASE \"?$b\"? " <<<"$bases" || echec "base $b absente du dump"
done
log "postgres : $(du -h "$SAUV/postgres.sql.gz" | cut -f1)"

# 2. Qdrant : snapshot par collection via l'API (depuis open-webui, qui a curl et la cle), puis suppression cote serveur
if actif qdrant && actif open-webui; then
    q() { "${DC[@]}" exec -T open-webui sh -c "curl -sf -H \"api-key: \$QDRANT_API_KEY\" $*"; }
    for col in $(q http://qdrant:6333/collections | python3 -c 'import json,sys; print(" ".join(c["name"] for c in json.load(sys.stdin)["result"]["collections"]))'); do
        snap=$(q -X POST "http://qdrant:6333/collections/$col/snapshots?wait=true" | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"]["name"])')
        q "http://qdrant:6333/collections/$col/snapshots/$snap" > "$SAUV/qdrant/$col.snapshot"
        q -X DELETE "http://qdrant:6333/collections/$col/snapshots/$snap" >/dev/null || true
        [[ -s "$SAUV/qdrant/$col.snapshot" ]] || echec "snapshot $col vide"
        log "qdrant $col : $(du -h "$SAUV/qdrant/$col.snapshot" | cut -f1)"
    done
else
    log "AVERTISSEMENT : qdrant ou open-webui arrete, pas de snapshot"
fi

# 3. Fichiers des utilisateurs
dossiers=()
for d in "$OWUI_DIR" open-webui studio-video/projets comfyui/output comfyui/input n8n n8n_shared; do
    [[ -d "$DATA_DIR/$d" && " ${dossiers[*]:-} " != *" $d "* ]] && dossiers+=("$d")
done
root "$SAUV" tar czf /sauv/fichiers.tar.gz --exclude="$OWUI_DIR/cache" --exclude=open-webui/cache -C /data "${dossiers[@]}" \
    || echec "archive des fichiers"
log "fichiers : $(du -h "$SAUV/fichiers.tar.gz" | cut -f1) (${dossiers[*]})"
if [[ "$LANGFUSE" == "true" && -d "$DATA_DIR/s3" ]]; then
    root "$SAUV" tar czf /sauv/langfuse.tar.gz -C /data s3 || echec "archive langfuse"
    log "langfuse (s3) : $(du -h "$SAUV/langfuse.tar.gz" | cut -f1)"
fi
root "$SAUV" chown -R "$(id -u):$(id -g)" /sauv
cp versions.env "$SAUV/"; cp .env "$SAUV/.env"; chmod 600 "$SAUV/.env"
git rev-parse HEAD > "$SAUV/depot.txt" 2>/dev/null || true
log "OK : $(du -sh "$SAUV" | cut -f1)"

# 4. Rotation : les GARDER plus recentes + celles du dimanche des 28 derniers jours. Les echecs partent en premier.
mapfile -t toutes < <(ls -d "$RACINE"/*/ 2>/dev/null | sort -r)
garde=0
for d in "${toutes[@]}"; do
    d=${d%/}; nom=$(basename "$d"); jour=${nom%%_*}
    [[ -e "$d/ECHEC" && "$d" != "$SAUV" ]] && { rm -rf "$d"; continue; }
    if ((garde < GARDER)); then garde=$((garde + 1)); continue; fi
    if [[ $(date -d "$jour" +%u 2>/dev/null) == 7 && $(date -d "$jour" +%s) -ge $(date -d '28 days ago' +%s) ]]; then continue; fi
    log "rotation : suppression de $nom"; rm -rf "$d"
done
