#!/usr/bin/env bash
# monthly-version-check.sh — Controle mensuel des versions d images de la stack.
#
# LECTURE SEULE : ne modifie ni versions.env, ni les conteneurs, ni les images.
# S appuie sur la commande testee du repo : ./stack update --dry-run
# (lecture des registres + simulation, aucune ecriture).
#
# Sortie : rapport lisible sur stdout. Retour 0 toujours, pour que le job
# distingue « rien de neuf » d une erreur.
#
# Usage : bash scripts/monthly-version-check.sh

set -uo pipefail
cd "$(dirname "$0")/.."

TIMEOUT="${VERSION_CHECK_TIMEOUT:-600}"
OUT="/tmp/ustack-version-check.$$"
trap 'rm -f "$OUT"' EXIT

echo "Controle des versions — $(date '+%Y-%m-%d %H:%M')"
echo "=============================================="

if [ ! -f versions.env ]; then
    echo "versions.env introuvable : controle impossible."
    exit 0
fi

timeout "$TIMEOUT" ./stack update --dry-run >"$OUT" 2>&1
rc=$?

if [ "$rc" -eq 124 ]; then
    echo "Delai depasse (${TIMEOUT}s) : controle incomplet."
    exit 0
fi

# Les lignes « • service (VAR) : image -> image » sont les mises a jour disponibles.
updates=$(grep -E '\-> ' "$OUT" | sed 's/^ *//' || true)

echo "Images declarees : $(grep -cE '^IMG_' versions.env)"
echo ""

if [ -z "$updates" ]; then
    echo "Aucune version plus recente detectee."
    echo "(registres injoignables ignores ; detail : ./stack update --dry-run)"
    exit 0
fi

echo "Versions plus recentes detectees :"
printf '%s\n' "$updates"
echo ""
echo "Pour les appliquer : sur une machine de test, ./stack update --dry-run puis ./stack update"
echo "(sauvegarde de versions.env, pull, recreation, test de sante, rollback automatique)."
exit 0