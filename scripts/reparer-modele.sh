#!/bin/bash
# Repare une installation dont le telechargement du modele vLLM est incomplet.
#
# Contexte : le manifeste des fichiers de modeles peut avoir derive de l amont (shards
# et/ou fichiers tokenizer manquants). vLLM refuse alors de demarrer avec :
#   ReasoningConfig : failed to tokenize reasoning strings : reasoning_start_str=''
# (le tokenizer n a pas les jetons de raisonnement : <think>).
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

# Serveur de chat : sglang (famille qwen4) ou vllm, selon le profil actif dans .env.
SVC=vllm
case ",$(grep '^COMPOSE_PROFILES=' .env | cut -d= -f2)," in *,sglang,*) SVC=sglang ;; esac
DC="docker compose --env-file versions.env --env-file .env --profile $SVC --profile comfyui"

echo "=== contexte du modele : $CTX tokens ==="
python3 - "$CTX" <<'PYEOF'
import re
import sys
import pathlib

ctx = sys.argv[1]
p = pathlib.Path('.env')
s = p.read_text(encoding='utf-8') if p.exists() else ''


def poser(cle, valeur):
    global s
    if re.search('^' + cle + '=', s, re.M):
        s = re.sub('^' + cle + '=.*$', cle + '=' + valeur, s, flags=re.M)
    else:
        s += '\n' + cle + '=' + valeur + '\n'


# Contexte du modele : le choix de l utilisateur est respecte par la selection du modele.
poser('VLLM_MAX_MODEL_LEN', ctx)

# Routage du chat vers le backend ACTIF.
# Sans cela, une installation anterieure au routage par os.environ/ garde l ancienne cible
# (llama-server) alors que le service llama-server ne demarre pas en profil vLLM : le chat echoue
# en « Connection error » meme avec le modele complet.
def lire(cle, defaut=''):
    m = re.search('^' + cle + '=(.*)$', s, re.M)
    return m.group(1).strip() if m else defaut


backend = lire('LLM_BACKEND', 'llamacpp')
# basalt et sglang (plan multi-GPU) repondent aussi sous l'alias reseau vllm
attendu = 'http://vllm:8000/v1' if backend in ('vllm', 'basalt', 'sglang') else 'http://llama-server:8080/v1'
actuel = lire('LLM_API_BASE')
if actuel != attendu:
    poser('LLM_API_BASE', attendu)
    print('   LLM_API_BASE recale sur %s (backend %s)' % (attendu, backend))
else:
    print('   LLM_API_BASE deja correct (%s)' % attendu)

p.write_text(s, encoding='utf-8')
print('   VLLM_MAX_MODEL_LEN=' + ctx + ' ecrit dans .env')
PYEOF

echo "=== telechargement des fichiers manquants du modele ==="
python3 scripts/download-vllm-model.py --ctx "$CTX" || { echo "echec du telechargement" >&2; exit 1; }

echo "=== redemarrage du service vllm ==="
$DC up -d $SVC || exit 1
sleep 15
echo "--- journaux du service vllm ---"
docker logs --tail 40 ustack-vllm-1 2>&1 | grep -iE 'error|reasoning|startup|Uvicorn|Traceback|Application startup' | tail -8

echo "=== redemarrage de litellm ==="
# La config de litellm est montee en bind-mount : elle n est lue qu au demarrage du
# conteneur. Sans ce redemarrage, litellm garde l ancienne config (routage force sur
# llama-server) et le chat reste casse meme avec le modele reparé.
$DC restart litellm || exit 1
sleep 20

echo "=== test du chat via LiteLLM (routage vers vLLM) ==="
# Le port 4000 de litellm n est pas publie sur l hote (expose seulement) : le test passe
# par le conteneur open-webui, qui joint litellm sur le reseau interne.
KEY=$(grep '^LITELLM_MASTER_KEY=' .env | cut -d= -f2-)
$DC exec -T -e LITELLM_KEY="$KEY" open-webui python3 - <<'PYEOF' 2>&1 | tail -6
import json
import os
import urllib.error
import urllib.request

req = urllib.request.Request(
    "http://litellm:4000/v1/chat/completions",
    data=json.dumps({"model": "chat",
                    "messages": [{"role": "user", "content": "reponds en trois mots"}]}).encode(),
    headers={"Authorization": "Bearer " + os.environ["LITELLM_KEY"],
             "Content-Type": "application/json"},
    method="POST")
try:
    print(urllib.request.urlopen(req, timeout=180).read().decode()[:700])
except urllib.error.HTTPError as e:
    print("HTTP " + str(e.code) + " : " + e.read().decode()[:500])
except Exception as e:
    print("ERREUR : " + type(e).__name__ + " : " + str(e)[:300])
PYEOF
echo

echo "=== test de la stack ==="
./test-stack.sh --wait 600 2>&1 | tail -40
