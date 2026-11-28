#!/usr/bin/env bash
# fix-compose-v2.sh — Repare l absence du plugin Docker Compose v2 sur la machine cible.
#
# Symptome : `bash install.sh` s arrete NET apres « ✅ docker trouve » (aucun message
# d erreur). Cause : `docker compose version` echoue (plugin v2 absent) et install.sh
# evaluait `$?` APRES une affectation, donc `set -e` tuait le script en silence.
#
# Usage : bash scripts/fix-compose-v2.sh

set -uo pipefail

echo "==================== FIX COMPOSE V2 ===================="

if docker compose version >/dev/null 2>&1; then
  echo "OK : docker compose v2 est deja disponible :"
  docker compose version
  echo "=========================================================="
  exit 0
fi

echo "Plugin docker compose v2 MANQUANT."
echo "Version de compose (v1 ?) : $(docker-compose --version 2>&1 | head -1 || echo 'absente')"
echo
echo "--- Tentative 1 : plugin officiel docker.com ---"
if command -v apt-get >/dev/null 2>&1; then
  SUDO="sudo"
  if $SUDO apt-get update -qq >/dev/null 2>&1 \
     && $SUDO apt-get install -y docker-compose-plugin >/dev/null 2>&1; then
    echo "OK : docker-compose-plugin installe."
    docker compose version
    echo "=========================================================="
    exit 0
  fi

  echo "--- Tentative 2 : paquet Ubuntu docker-compose-v2 ---"
  if $SUDO apt-get install -y docker-compose-v2 >/dev/null 2>&1; then
    echo "OK : docker-compose-v2 installe."
    docker compose version
    echo "=========================================================="
    exit 0
  fi
fi

echo "--- Tentative 3 : binaire officiel dans ~/.docker/cli-plugins (pas de sudo) ---"
case "$(uname -m)" in
  x86_64|amd64) ASSET="docker-compose-linux-x86_64" ;;
  aarch64|arm64) ASSET="docker-compose-linux-aarch64" ;;
  *) ASSET="" ;;
esac

if [ -n "$ASSET" ]; then
  mkdir -p "$HOME/.docker/cli-plugins"
  URL="https://github.com/docker/compose/releases/latest/download/$ASSET"
  echo "Telechargement : $URL"
  if curl -fsSL "$URL" -o "$HOME/.docker/cli-plugins/docker-compose"; then
    chmod +x "$HOME/.docker/cli-plugins/docker-compose"
    if docker compose version; then
      echo "OK : plugin installe dans ~/.docker/cli-plugins"
      echo "=========================================================="
      exit 0
    fi
  fi
  echo "Telechargement echoue (pas de reseau ?)."
else
  echo "Architecture non geree : $(uname -m)"
fi

echo
echo "ECHEC : aucune methode n a reussi."
echo "Telechargement manuel : https://github.com/docker/compose/releases"
echo "  mkdir -p ~/.docker/cli-plugins"
echo "  curl -SL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64 -o ~/.docker/cli-plugins/docker-compose"
echo "  chmod +x ~/.docker/cli-plugins/docker-compose"
echo "=========================================================="
exit 1
