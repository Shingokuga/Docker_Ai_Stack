#!/usr/bin/env bash
# Sauvegarde complete des donnees AVANT une mise a jour majeure (PostgreSQL, Redis, n8n, ClickHouse...).
#
#   scripts/sauvegarde-pre-maj.sh                 sauvegarde (arrete les services hors GPU, ne les relance pas)
#   scripts/sauvegarde-pre-maj.sh --restaurer DIR remet les donnees de DIR (retour arriere complet)
#
# Contenu de la sauvegarde (dans ~/sauvegardes-ustack/AAAA-MM-JJ_HHMM, hors du depot) :
#   postgres.sql.gz   dump logique de toutes les bases (pg_dumpall) : sert a restaurer dans une AUTRE version
#   donnees.tar.gz    copie brute de data/{postgres,redis,clickhouse,n8n,n8n_shared,s3} : retour arriere exact
#   versions.env, .env
# Les modeles (data/models) ne sont pas copies.
set -euo pipefail
cd "$(dirname "$0")/.."

DC=(docker compose --env-file versions.env --env-file .env)
DATA_DIR=$(grep -E '^DATA_DIR=' .env | tail -1 | cut -d= -f2- || true)
DATA_DIR=${DATA_DIR:-./data}
DOSSIERS=(postgres redis clickhouse n8n n8n_shared s3)
GPU_SERVICES=" basalt sglang vllm vllm-b12x vllm-inkling llama-server comfyui "

# Image deja presente sur la machine, utilisee en root pour lire/ecrire les dossiers (uid 999, 101, 10001...).
IMAGE=$(grep -E '^IMG_POSTGRES=' versions.env | cut -d= -f2)
root() { docker run --rm --user 0 --entrypoint "$1" -v "$PWD/$DATA_DIR:/data" -v "$2:/sauv" "$IMAGE" "${@:3}"; }

arreter_hors_gpu() {
    local s a_arreter=()
    for s in $("${DC[@]}" ps --services --status running); do
        [[ "$GPU_SERVICES" == *" $s "* ]] || a_arreter+=("$s")
    done
    if ((${#a_arreter[@]})); then
        echo "arret : ${a_arreter[*]}"
        "${DC[@]}" stop "${a_arreter[@]}" >/dev/null
    fi
}

if [[ "${1:-}" == "--restaurer" ]]; then
    SAUV=$(realpath "${2:?usage: --restaurer DOSSIER}")
    [[ -f "$SAUV/donnees.tar.gz" ]] || { echo "donnees.tar.gz introuvable dans $SAUV" >&2; exit 1; }
    echo "ATTENTION : remplace data/{${DOSSIERS[*]// /,}} par la sauvegarde $SAUV"
    read -r -p "Taper OUI pour continuer : " rep; [[ "$rep" == "OUI" ]] || exit 1
    arreter_hors_gpu
    root sh "$SAUV" -c "cd /data && rm -rf ${DOSSIERS[*]} && tar xzf /sauv/donnees.tar.gz"
    cp "$SAUV/versions.env" versions.env
    echo "Restaure. Redemarrer avec : ./stack up   (et remettre le code sur la version precedente : git checkout)"
    exit 0
fi

SAUV="${SAUVEGARDES_DIR:-$HOME/sauvegardes-ustack}/$(date +%F_%H%M)"
mkdir -p "$SAUV"; chmod 700 "$SAUV"
echo "Sauvegarde dans $SAUV"

# 1. Dump logique (services en marche : coherent a l'instant T)
if "${DC[@]}" ps --services --status running | grep -qx postgres; then
    "${DC[@]}" exec -T postgres pg_dumpall -U postgres | gzip > "$SAUV/postgres.sql.gz"
    echo "dump SQL : $(du -h "$SAUV/postgres.sql.gz" | cut -f1)"
else
    echo "postgres arrete : pas de dump SQL (seule la copie brute sera faite)"
fi
[[ -s "$SAUV/postgres.sql.gz" ]] || echo "AVERTISSEMENT : dump SQL vide" >&2

# 2. Copie brute, services arretes (sinon fichiers incoherents)
arreter_hors_gpu
existants=(); for d in "${DOSSIERS[@]}"; do [[ -d "$DATA_DIR/$d" ]] && existants+=("$d"); done
root tar "$SAUV" czf /sauv/donnees.tar.gz -C /data "${existants[@]}"
cp versions.env "$SAUV/versions.env"; cp .env "$SAUV/.env"; chmod 600 "$SAUV/.env"

# 3. Controle : l'archive se relit et le dump contient bien les bases
root tar "$SAUV" tzf /sauv/donnees.tar.gz >/dev/null
if [[ -s "$SAUV/postgres.sql.gz" ]]; then
    bases=$(zcat "$SAUV/postgres.sql.gz" | grep -E '^CREATE DATABASE ' || true)
    for b in n8n litellm langfuse openwebui; do
        grep -q "^CREATE DATABASE $b " <<<"$bases" || echo "AVERTISSEMENT : base $b absente du dump" >&2
    done
fi
echo "OK : $(du -sh "$SAUV" | cut -f1) dans $SAUV"
echo "Les services hors GPU sont arretes ; la mise a jour peut commencer."
