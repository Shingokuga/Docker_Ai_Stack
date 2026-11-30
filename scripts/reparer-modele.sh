#!/bin/bash
# Repare une installation dont le telechargement du modele vLLM est incomplet.
#
# Contexte : le manifeste des fichiers de modeles peut avoir derive de l amont (shards
# et/ou fichiers tokenizer manquants). vLLM refuse alors de demarrer avec :
#   ReasoningConfig : failed to tokenize reasoning strings : reasoning_start_str=''
#   (le tokenizer ne contient pas les jetons de raisonnement : <think>).
#
# Usage :
#   bash scripts/reparer-modele.sh [--ctx 256000] [--archive /chemin/archive.tar.gz] [--url http://...]
#
# --archive   archive de la stack a extraire par-dessus l installation existante
#             (les fichiers .env et data/ ne sont pas dans l archive : ils sont conserves).
# --url       telecharge l archive depuis cette URL puis l extrait (equivalent de --archive).
set -u

CTX=256000
ARCHIVE=""
URL=""
while [ $# -gt 0 ]; do
  case "$1" in
    --ctx) CTX="$2"; shift 2 ;;
    --archive) ARCHIVE="$2"; shift 2 ;;
    --url) URL="$2"; shift 2 ;;
    *) echo "option inconnue : $1" >&2; exit 2 ;;
  esac
done

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
echo "=== repertoire : $(pwd) ==="

if [ -n "$URL" ]; then
  echo "=== telechargement de l archive depuis $URL ==="
  dest="$HOME/Docker_stack_universelle-transfer.tar.gz"
  if command -v curl >/dev/null 2>&1; then
    curl -fSL --max-time 600 -o "$dest" "$URL" || { echo "echec du telechargement" >&2; exit 1; }
  else
    wget -q -O "$dest" "$URL" || { echo "echec du telechargement" >&2; exit 1; }
  fi
  echo "   archive : $(du -h "$dest" | cut -f1)"
  ARCHIVE="$dest"
fi

if [ -n "$ARCHIVE" ]; then
  echo "=== extraction de l archive par-dessus (.env et data/ conserves) ==="
  tar xzf "$ARCHIVE" --strip-components=1 -C . || exit 1
  echo "   fichiers : $(ls -A | wc -l)"
fi

echo "=== contexte du modele : $CTX tokens ==="
python3 - "$CTX" <<'PYEOF'
import re
import sys
import pathlib

ctx = sys.argv[1]
p = pathlib.Path('.env')
s = p.read_text(encoding='utf-8') if p.exists() else ''
if re.search(r'^VLLM_MAX_MODEL_LEN=', s, re.M):
    s = re.sub(r'^VLLM_MAX_MODEL_LEN=.*$', 'VLLM_MAX_MODEL_LEN=' + ctx, s, flags=re.M)
else:
    s += '\nVLLM_MAX_MODEL_LEN=' + ctx + '\n'
p.write_text(s, encoding='utf-8')
print('   VLLM_MAX_MODEL_LEN=' + ctx + ' ecrit dans .env')
PYEOF

echo "=== telechargement des fichiers manquants du modele ==="
python3 scripts/download-vllm-model.py --ctx "$CTX" || { echo "echec du telechargement" >&2; exit 1; }

echo "=== redemarrage du service vllm ==="
docker compose --env-file versions.env --env-file .env --profile vllm --profile comfyui up -d vllm || exit 1
sleep 15
echo "--- journaux du service vllm ---"
docker logs --tail 40 ustack-vllm-1 2>&1 | grep -iE 'error|reasoning|startup|Uvicorn|Traceback|Application startup' | tail -8

echo "=== test du chat via LiteLLM (routage vers vLLM) ==="
KEY=$(grep '^LITELLM_MASTER_KEY=' .env | cut -d= -f2-)
curl -s -m 180 -X POST http://127.0.0.1:4000/v1/chat/completions \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -d '{"model":"chat","messages":[{"role":"user","content":"reponds en trois mots"}]}' | head -c 700
echo

echo "=== test de la stack ==="
./test-stack.sh --wait 600 2>&1 | tail -40
