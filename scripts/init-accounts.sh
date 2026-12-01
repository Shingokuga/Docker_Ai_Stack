#!/usr/bin/env bash
# init-accounts.sh — Crée automatiquement les comptes administrateur de Portainer et n8n.
# Appelé en fin d'install.sh ; relançable : ./stack comptes
#
# Portainer : POST /api/users/admin/init  (Username, Password + en-tête X-Setup-Token
#             lu dans les logs du conteneur : « setup_token=… »)
#             200 = créé · 409 = déjà fait
# n8n       : POST /rest/owner/setup     (email, firstName, lastName, password)
#             200 = créé · 400 « Instance owner already setup » = déjà fait
#
# Les appels HTTP passent par python3 sur l'hôte, vers l'IP du conteneur sur le
# réseau Docker : aucune dépendance à curl/shell dans les images (la plupart
# n'en ont pas).
set -uo pipefail
cd "$(dirname "$0")/.."

info() { echo "ℹ  $*"; }
ok()   { echo "✅ $*"; }
warn() { echo "⚠️  $*"; }
err()  { echo "❌ $*" >&2; }

env_get() { /usr/bin/grep -m1 "^$1=" .env 2>/dev/null | cut -d= -f2- || true; }

[ -f .env ] || { err ".env introuvable : lancez d'abord bash install.sh"; exit 1; }

PORTAINER_USER=$(env_get PORTAINER_ADMIN_USERNAME); PORTAINER_USER="${PORTAINER_USER:-admin}"
PORTAINER_PASS=$(env_get PORTAINER_ADMIN_PASSWORD)
N8N_EMAIL=$(env_get N8N_ADMIN_EMAIL)
N8N_PASS=$(env_get N8N_ADMIN_PASSWORD)

compose() { docker compose --env-file versions.env --env-file .env "$@"; }

# IP du conteneur sur le réseau ai_net
container_ip() {
    local cid
    cid=$(compose ps -q "$1" 2>/dev/null | head -1)
    [ -n "$cid" ] || return 1
    docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' "$cid" 2>/dev/null | awk '{print $1}'  # une IP par reseau : la premiere
}

# Appel HTTP : api <ip> <port> <methode> <chemin> [json] [header...]
api() {
    local ip="$1" port="$2" meth="$3" path="$4" json="$5"
    shift 5
    local hdrs=()
    local h
    for h in "$@"; do hdrs+=("$h"); done
    IP="$ip" PORT="$port" METH="$meth" PATH_="$path" JSON="$json" \
    HDRS="$(printf '%s\n' "$@")" \
    python3 - <<'PYEOF'
import json, os, urllib.error, urllib.request

ip, port, meth = os.environ["IP"], os.environ["PORT"], os.environ["METH"]
path, body = os.environ["PATH_"], os.environ["JSON"]
hdrs = [h for h in os.environ.get("HDRS", "").split("\n") if h.strip()]

req = urllib.request.Request(f"http://{ip}:{port}{path}", method=meth)
req.add_header("Content-Type", "application/json")
for h in hdrs:
    name, _, value = h.partition(":")
    # .strip() indispensable : sans lui la valeur garde l espace apres « : »
    # et Portainer rejette le jeton (« Invalid or missing setup token »).
    req.add_header(name.strip(), value.strip())
data = body.encode() if body else None
try:
    with urllib.request.urlopen(req, data=data, timeout=20) as r:
        print(r.read().decode("utf-8", "replace"))
except urllib.error.HTTPError as e:
    print(e.read().decode("utf-8", "replace"))
except Exception as e:
    print(f"ERREUR_RESEAU {type(e).__name__}: {e}")
PYEOF
}

# ---------------- Portainer ----------------
init_portainer() {
    local ip token body resp
    if ! ip=$(container_ip portainer); then
        warn "Portainer n'est pas démarré : compte admin non créé."
        return 1
    fi
    if [ -z "$PORTAINER_PASS" ]; then
        warn "PORTAINER_ADMIN_PASSWORD absent du .env : compte admin non créé."
        return 1
    fi
    local cid
    cid=$(compose ps -q portainer 2>/dev/null | head -1)
    # jeton de setup : journalisé au démarrage du conteneur
    # Le jeton est journalise a chaque demarrage : on prend le plus recent.
    token=$(/usr/bin/docker logs "$cid" 2>&1 | /usr/bin/grep -oE 'setup_token=[a-f0-9]+' | tail -1 | cut -d= -f2)
    if [ -z "$token" ]; then
        warn "Jeton de setup Portainer introuvable dans les logs : compte admin non créé."
        warn "Créez-le à la main sur https://admin.<domaine>/ dans les 5 minutes qui suivent le démarrage."
        return 1
    fi
    body=$(printf '{"Username":"%s","Password":"%s"}' "$PORTAINER_USER" "$PORTAINER_PASS")
    resp=$(api "$ip" 9000 POST "/api/users/admin/init" "$body" "X-Setup-Token: $token")
    if echo "$resp" | /usr/bin/grep -q '"Username"'; then
        ok "Portainer : compte administrateur créé (identifiant $PORTAINER_USER)"
        return 0
    fi
    if echo "$resp" | /usr/bin/grep -qi 'already exists'; then
        ok "Portainer : compte administrateur déjà créé"
        return 0
    fi
    warn "Portainer : création du compte admin non aboutie -> $(echo "$resp" | head -c 160)"
    return 1
}

# ---------------- n8n ----------------
init_n8n() {
    local ip body resp
    if ! ip=$(container_ip n8n); then
        warn "n8n n'est pas démarré : compte propriétaire non créé."
        return 1
    fi
    if [ -z "$N8N_PASS" ]; then
        warn "N8N_ADMIN_PASSWORD absent du .env : compte propriétaire non créé."
        return 1
    fi
    [ -z "$N8N_EMAIL" ] && N8N_EMAIL=$(env_get WEBUI_ADMIN_EMAIL)
    body=$(printf '{"email":"%s","firstName":"Admin","lastName":"Stack","password":"%s"}' "$N8N_EMAIL" "$N8N_PASS")
    resp=$(api "$ip" 5678 POST "/rest/owner/setup" "$body")
    if echo "$resp" | /usr/bin/grep -q '"isOwner":true'; then
        ok "n8n : compte propriétaire créé ($N8N_EMAIL)"
        return 0
    fi
    if echo "$resp" | /usr/bin/grep -qi 'already setup\|already exists'; then
        ok "n8n : compte propriétaire déjà créé"
        return 0
    fi
    warn "n8n : création du compte propriétaire non aboutie -> $(echo "$resp" | head -c 160)"
    return 1
}

info "Création des comptes administrateur (Portainer, n8n)..."
rc=0
init_portainer || rc=1
init_n8n || rc=1
exit $rc
