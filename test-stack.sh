#!/usr/bin/env bash
# test-stack.sh — Test de santé de tous les services de la stack
# Vérifie la parsabilité du compose, l'état réel des conteneurs et les points d'accès HTTP.
# Attend automatiquement que tous les conteneurs soient healthy (timeout configurable).
# Les ports sont lus depuis .env/versions.env et testés dynamiquement.
set -euo pipefail

cd "$(dirname "$0")"

# Parse arguments
WAIT_SECONDS=600  # Default timeout for waiting on healthy containers
while [[ $# -gt 0 ]]; do
    case "$1" in
        --wait)
            WAIT_SECONDS="$2"
            shift 2
            ;;
        *)
            shift
            ;;
    esac
done

# Lecture clé par clé depuis .env (pas de source pour éviter les caractères spéciaux)
get_env() {
    local key="$1"
    local default="$2"
    # Check .env first, then versions.env
    for envfile in .env versions.env; do
        if [ -f "$envfile" ]; then
            local val
            val=$(/usr/bin/grep -m1 "^${key}=" "$envfile" | cut -d'=' -f2-)
            if [ -n "$val" ]; then
                echo "$val"
                return 0
            fi
        fi
    done
    echo "$default"
}

NO_GPU=$(get_env NO_GPU "0")
BASE_DOMAIN=$(get_env BASE_DOMAIN "local")
HTTP_PORT=$(get_env HTTP_PORT "80")
HTTPS_PORT=$(get_env HTTPS_PORT "443")
COMPOSE_PROFILES=$(get_env COMPOSE_PROFILES "")

info() { echo "ℹ  $*"; }
ok() { echo "✅ $*"; }
fail() { echo "❌ $*"; }

PASS=0
FAIL=0
TOTAL=0

# 1. Vérification que le compose est parsable et ne contient pas d'erreurs de configuration
info "Vérification de la configuration compose (./stack config)..."
if ! ./stack config > /dev/null 2>&1; then
    fail "Compose non parsable ou variables d'environnement manquantes"
    PS_JSON=""
else
    ok "Configuration compose valide"
fi

# Fonction pour extraire les conteneurs et leur état depuis ./stack ps -a
parse_containers() {
    local ps_json
    ps_json=$("./stack" ps -a --format json 2>/dev/null || echo "")

    if [ -z "$ps_json" ]; then
        echo ""
        return
    fi

    if command -v jq >/dev/null 2>&1; then
        echo "$ps_json" | jq -r '[.Service, .Name, .State, .Health, (.ExitCode // 0)] | join("\t")'
    else
        echo "$ps_json" | python3 -c "
import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        obj = json.loads(line)
        service = obj.get('Service', 'unknown')
        name = obj.get('Name', 'unknown')
        state = obj.get('State', 'unknown')
        health = obj.get('Health', '')
        exit_code = obj.get('ExitCode', 0)
        print(f'{service}\t{name}\t{state}\t{health}\t{exit_code}')
    except json.JSONDecodeError:
        pass
"
    fi
}

# Presence d un service dans CONTAINER_DATA (colonnes separees par une tabulation).
# awk avec un separateur explicite : un octet tabulation ecrit en dur dans le source
# est invisible et fragile (un editeur ou sed -i peut le perdre), et la forme
# deux-slash-t passee a grep designe la lettre t, pas une tabulation.
service_present() {
    awk -F'\t' -v svc="$1" '$1 == svc { found = 1 } END { print found + 0 }' <<< "$CONTAINER_DATA"
}
# 2. Attendre que tous les conteneurs soient stables (healthy)
info "Attente stabilisation conteneurs (max ${WAIT_SECONDS}s)..."
ELAPSED=0
PS_JSON=""
CONTAINER_DATA=""

while [ "$ELAPSED" -lt "$WAIT_SECONDS" ]; do
    PS_JSON=$(./stack ps -a --format json 2>/dev/null || echo "")
    CONTAINER_DATA=$(parse_containers)

    UNSTABLE=0
    UNSTABLE_NAMES=""

    while IFS=$'\t' read -r service name state health exit_code; do
        # Skip empty lines
        [ -z "$service" ] && continue
        # Sans GPU, les backends de modeles n'ont aucun modele a charger : leur echec est normal, pas une panne
        if [ "$NO_GPU" = "1" ]; then
            case "$service" in llama-server|llama-spark|llama-vision|vllm|vllm-b12x|vllm-inkling|sglang|comfyui) continue ;; esac
        fi

        state_lower=$(echo "$state" | tr '[:upper:]' '[:lower:]')
        health_lower=$(echo "$health" | tr '[:upper:]' '[:lower:]')

        # Containers that exited successfully are OK
        if [ "$state_lower" = "exited" ] && [ "$exit_code" = "0" ]; then
            continue
        fi

        # Containers that are starting/restarting are unstable
        if [ "$state_lower" = "starting" ] || [ "$state_lower" = "restarting" ]; then
            UNSTABLE=$((UNSTABLE + 1))
            UNSTABLE_NAMES="${UNSTABLE_NAMES} ${name}"
        fi

        # Containers that are healthy are OK
        if [ "$health_lower" = "healthy" ]; then
            continue
        fi

        # Healthcheck pas encore tranche (« starting ») : on attend, sinon un service qui ne demarrera jamais passe pour sain
        if [ "$health_lower" = "starting" ]; then
            UNSTABLE=$((UNSTABLE + 1))
            UNSTABLE_NAMES="${UNSTABLE_NAMES} ${name}"
        fi

        # Containers that are unhealthy are unstable
        if [ "$health_lower" = "unhealthy" ]; then
            UNSTABLE=$((UNSTABLE + 1))
            UNSTABLE_NAMES="${UNSTABLE_NAMES} ${name}"
        fi
    done <<< "$CONTAINER_DATA"

    if [ "$UNSTABLE" -eq 0 ]; then
        ok "Tous les conteneurs sont stables (${ELAPSED}s)"
        break
    fi

    info "Conteneurs instables:${UNSTABLE_NAMES} (${ELAPSED}s/${WAIT_SECONDS}s)"
    sleep 10
    ELAPSED=$((ELAPSED + 10))
done

if [ "$ELAPSED" -ge "$WAIT_SECONDS" ]; then
    info "Timeout atteinte (${WAIT_SECONDS}s). État actuel des conteneurs instables:${UNSTABLE_NAMES}"
    # Continue with whatever state we have
    PS_JSON=$(./stack ps -a --format json 2>/dev/null || echo "")
    CONTAINER_DATA=$(parse_containers)
fi

# Analyser l'état des conteneurs
if [ -n "$CONTAINER_DATA" ]; then
    while IFS=$'\t' read -r service name state health exit_code; do
        # Skip empty lines
        [ -z "$service" ] && continue
        # Sans GPU, les backends de modeles n'ont aucun modele a charger : leur echec est normal, pas une panne
        if [ "$NO_GPU" = "1" ]; then
            case "$service" in llama-server|llama-spark|llama-vision|vllm|vllm-b12x|vllm-inkling|sglang|comfyui) continue ;; esac
        fi

        state_lower=$(echo "$state" | tr '[:upper:]' '[:lower:]')
        health_lower=$(echo "$health" | tr '[:upper:]' '[:lower:]')

        TOTAL=$((TOTAL + 1))

        if [ "$health_lower" = "unhealthy" ]; then
            fail "Service $service ($name) : unhealthy"
            FAIL=$((FAIL + 1))
        elif [ "$health_lower" = "starting" ]; then
            fail "Service $service ($name) : demarrage non termine (healthcheck sans verdict apres l'attente)"
            FAIL=$((FAIL + 1))
        elif [ "$state_lower" = "restarting" ]; then
            fail "Service $service ($name) : redémarrage en boucle"
            FAIL=$((FAIL + 1))
        elif [ "$state_lower" = "exited" ]; then
            if [ "$exit_code" != "0" ] && [ -n "$exit_code" ]; then
                fail "Service $service ($name) : terminé code $exit_code"
                FAIL=$((FAIL + 1))
            else
                ok "Service $service ($name) : terminé normalement (code 0)"
                PASS=$((PASS + 1))
            fi
        else
            ok "Service $service ($name) : $state"
            PASS=$((PASS + 1))
        fi
    done <<< "$CONTAINER_DATA"
else
    info "Aucun conteneur trouvé"
fi

# Vérifier les services requis sans GPU
if [ "$NO_GPU" = "1" ]; then
    # En mode sans GPU, docling-serve et comfyui sont optionnels
    for service in docling-serve comfyui; do
        has_service=$(service_present "$service")
        if [ "$has_service" -eq 0 ]; then
            info "Service $service : ignoré (service non démarré, mode sans GPU)"
        fi
    done
else
    # En mode GPU, tous les services doivent être présents
    for service in docling-serve comfyui; do
        has_service=$(service_present "$service")
        if [ "$has_service" -eq 0 ]; then
            TOTAL=$((TOTAL + 1))
            fail "Service $service : service absent"
            FAIL=$((FAIL + 1))
        fi
    done
fi

# Le backend de chat doit TOURNER : son absence ne doit pas etre toleree.
# (llama-server si profil llamacpp, vllm si profil vllm, vllm-b12x si profil vllm-b12x, sglang si profil sglang).
# Sans ce controle, une stack dont le chat n'a pas demarre passait le test.
if [ "$NO_GPU" != "1" ]; then
    chat_service=""
    case ",${COMPOSE_PROFILES}," in
        *,llamacpp,*) chat_service="llama-server" ;;
        *,vllm-b12x,*) chat_service="vllm-b12x" ;;
        *,sglang,*) chat_service="sglang" ;;
        *,vllm,*) chat_service="vllm" ;;
    esac
    if [ -n "$chat_service" ]; then
        has_chat=$(service_present "$chat_service")
        if [ "$has_chat" -eq 0 ]; then
            TOTAL=$((TOTAL + 1))
            fail "Backend de chat $chat_service (profil : $COMPOSE_PROFILES) : service absent"
            FAIL=$((FAIL + 1))
        else
            TOTAL=$((TOTAL + 1))
            ok "Backend de chat $chat_service : present"
            PASS=$((PASS + 1))
        fi
    else
        info "Backend de chat : aucun profil de chat actif ($COMPOSE_PROFILES) — controle ignore"
    fi
else
    info "Backend de chat : ignore (mode sans GPU)"
fi

# 3. Vérification des points d'accès HTTP pour les services critiques
# Sites lus depuis le Caddyfile (noms de domaine <nom>.{$BASE_DOMAIN})
info "Vérification des points d'accès HTTP (ports ${HTTP_PORT}/${HTTPS_PORT})..."

# Extract site names from Caddyfile (only those ending with .{$BASE_DOMAIN})
SITE_NAMES=$(/usr/bin/grep -oP '^[a-z][a-z0-9-]*\.\{\$BASE_DOMAIN\}' caddy/Caddyfile 2>/dev/null | sed 's/\.{$BASE_DOMAIN}//' | sort -u)

HTTP_DEADLINE=$(( $(date +%s) + (WAIT_SECONDS < 120 ? WAIT_SECONDS : 120) ))
if command -v curl >/dev/null 2>&1; then
    check_http() {
        local name="$1"
        local timeout=10
        TOTAL=$((TOTAL + 1))

        local http_code
        # Reprises : juste apres un demarrage ou un redemarrage, une application met parfois plusieurs
        # dizaines de secondes a repondre (502/503/000). Fenetre partagee par tous les sites (HTTP_DEADLINE).
        while :; do
            http_code=$(curl -sk -L --max-time "$timeout" \
                --resolve "${name}.${BASE_DOMAIN}:${HTTPS_PORT}:127.0.0.1" \
                -o /dev/null -w "%{http_code}" \
                "https://${name}.${BASE_DOMAIN}/" 2>/dev/null) || http_code="000"
            if [ "$http_code" -ge 200 ] && [ "$http_code" -lt 400 ]; then break; fi
            [ "$(date +%s)" -ge "$HTTP_DEADLINE" ] && break
            sleep 5
        done

        if [ "$http_code" -ge 200 ] && [ "$http_code" -lt 400 ]; then
            ok "HTTP $name : code $http_code"
            PASS=$((PASS + 1))
        else
            fail "HTTP $name : code $http_code"
            FAIL=$((FAIL + 1))
        fi
    }

    check_certificat() {
        local name="certificat"
        local timeout=10
        TOTAL=$((TOTAL + 1))

        local http_code
        # le port doit figurer dans l URL ET dans le --resolve : sinon la
        # requete part sur le port 80 (par defaut) au lieu du port reellement publie
        local cert_url="http://${name}.${BASE_DOMAIN}"
        [ "$HTTP_PORT" != "80" ] && cert_url="${cert_url}:${HTTP_PORT}"
        http_code=$(curl -s --max-time "$timeout" \
            --resolve "${name}.${BASE_DOMAIN}:${HTTP_PORT}:127.0.0.1" \
            -o /dev/null -w "%{http_code}" \
            "${cert_url}/root.crt" 2>/dev/null) || http_code="000"

        if [ "$http_code" = "200" ]; then
            ok "Certificat /root.crt : code $http_code"
            PASS=$((PASS + 1))
        else
            fail "Certificat /root.crt : code $http_code"
            FAIL=$((FAIL + 1))
        fi
    }

    # Test each site defined in Caddyfile
    for site_name in $SITE_NAMES; do
        # Skip documents/images if their backend services aren't running
        if [ "$site_name" = "documents" ]; then
            has_service=$(service_present "docling-serve")
            if [ "$has_service" -eq 0 ]; then
                info "HTTP documents : ignoré (docling-serve non démarré)"
                continue
            fi
        fi
        if [ "$site_name" = "images" ]; then
            has_service=$(service_present "comfyui")
            if [ "$has_service" -eq 0 ]; then
                info "HTTP images : ignoré (comfyui non démarré)"
                continue
            fi
        fi
        # Metabase : profil « bi » facultatif, son site Caddy existe toujours
        if [ "$site_name" = "metabase" ] && [ "$(service_present "metabase")" -eq 0 ]; then
            info "HTTP metabase : ignoré (profil bi non actif)"
            continue
        fi
        # Battements de coeur : le site n'accepte QUE le POST du webhook, tout le reste = 404 voulu.
        # Un 404 prouve que Caddy sert bien ce site (une panne donnerait 000 ou 502).
        if [ "$site_name" = "parc" ]; then
            TOTAL=$((TOTAL + 1))
            http_code=$(curl -sk --max-time 10 --resolve "parc.${BASE_DOMAIN}:${HTTPS_PORT}:127.0.0.1" \
                -o /dev/null -w "%{http_code}" "https://parc.${BASE_DOMAIN}/" 2>/dev/null) || http_code="000"
            if [ "$http_code" = "404" ]; then
                ok "HTTP parc : code $http_code (attendu : seul le POST du webhook est ouvert)"
                PASS=$((PASS + 1))
            else
                fail "HTTP parc : code $http_code (attendu 404)"
                FAIL=$((FAIL + 1))
            fi
            continue
        fi
        check_http "$site_name"
    done

    # Test certificate endpoint separately (http://certificat.local)
    check_certificat
fi

echo ""
echo "=============================================="
echo "Résultats des tests"
echo "=============================================="
echo "Total:  $TOTAL"
echo "OK:     $PASS"
echo "Échecs: $FAIL"
echo ""

if [ $FAIL -gt 0 ]; then
    echo "❌ Certains tests ont échoué"
    exit 1
else
    echo "✅ Tous les tests ont réussi"
    exit 0
fi
