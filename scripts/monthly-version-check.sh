#!/usr/bin/env bash
# monthly-version-check.sh — Controle mensuel des versions d images de la stack.
#
# LECTURE SEULE : ne modifie ni versions.env, ni les conteneurs, ni les images.
# S appuie sur scripts/check-versions-fast.py : registres interroges en parallele,
# comparaison par FORME de tag, ligne majeure respecte (un majeur est signale,
# jamais propose). Duree : une a deux secondes.
#
# Sortie : rapport lisible sur stdout. Retour 0 toujours, pour que le job
# distingue « rien de neuf » d une erreur.
#
# Usage : bash scripts/monthly-version-check.sh

set -uo pipefail
cd "$(dirname "$0")/.."

OUT="/tmp/ustack-version-check.$$"
trap 'rm -f "$OUT"' EXIT

if [ ! -f versions.env ]; then
    echo "versions.env introuvable : controle impossible."
    exit 0
fi

echo "Controle des versions — $(date '+%Y-%m-%d %H:%M')"
echo "=============================================="

timeout "${VERSION_CHECK_TIMEOUT:-120}" python3 scripts/check-versions-fast.py >"$OUT" 2>&1
rc=$?

if [ "$rc" -eq 124 ]; then
    echo "Delai depasse : controle incomplet."
    exit 0
fi
if [ "$rc" -ne 0 ]; then
    echo "Controle impossible (code $rc) :"
    cat "$OUT"
    exit 0
fi

cat "$OUT"
echo ""
echo "Pour appliquer : sur une machine de test, ./stack update --dry-run puis ./stack update"
echo "(sauvegarde de versions.env, pull, recreation, test de sante, rollback automatique)."
exit 0