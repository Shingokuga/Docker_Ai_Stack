#!/usr/bin/env bash
# Enveloppe d'une tache cron : lance la commande, garde son code de sortie, et note un « battement de coeur »
# dans data/surveillance/crons/<NOM>.json (debut, fin, code). scripts/garde-crons.py lit ces fichiers et alerte
# si une tache a echoue ou n'a pas tourne depuis trop longtemps.
#
#   scripts/cron-garde.sh NOM -- commande [arguments...]
set -u
NOM=${1:?usage : cron-garde.sh NOM -- commande}; shift
[[ "${1:-}" == "--" ]] && shift
DIR="$(cd "$(dirname "$0")/.." && pwd)/data/surveillance/crons"
mkdir -p "$DIR" 2>/dev/null || true
debut=$(date +%s)
"$@"
code=$?
printf '{"debut": %s, "fin": %s, "code": %s}\n' "$debut" "$(date +%s)" "$code" > "$DIR/$NOM.json.tmp" 2>/dev/null \
    && mv "$DIR/$NOM.json.tmp" "$DIR/$NOM.json" 2>/dev/null
exit "$code"
