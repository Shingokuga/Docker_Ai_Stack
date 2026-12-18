#!/usr/bin/env bash
set -euo pipefail

# Configure-openwebui.sh
# Configure les serveurs MCP (Obscura, Context7) dans Open WebUI via l'API admin.
# Idempotent : fusionne par info.id, ne supprime jamais les connexions existantes.
#
# Routes utilisées :
# POST /api/v1/auths/signin          -> {token}
# GET  /api/v1/configs/tool_servers  -> {"TOOL_SERVER_CONNECTIONS":[...]}
# POST /api/v1/configs/tool_servers  -> {"TOOL_SERVER_CONNECTIONS":[...]} (fusion par info.id)
#
# Connexions configurées :
# - obscura     : http://obscura-mcp:3000/mcp (navigateur)
# - context7    : https://mcp.context7.com/mcp (documentation, si clé)
#
# Prérequis : jq installé (par bootstrap.sh)

REPO="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
cd "$REPO"

ENV_FILE=".env"
if [[ ! -f "$ENV_FILE" ]]; then
    echo "ERREUR: $ENV_FILE introuvable" >&2
    exit 1
fi

ok()   { echo "✅ $*"; }
warn() { echo "⚠️  $*" >&2; }
err()  { echo "❌ $*" >&2; }

get_env() {
    grep "^$1=" "$ENV_FILE" | cut -d= -f2- | head -1 || true
}

WEBUI_ADMIN_EMAIL=$(get_env WEBUI_ADMIN_EMAIL)
WEBUI_ADMIN_PASSWORD=$(get_env WEBUI_ADMIN_PASSWORD)
OBSCURA_MCP_TOKEN=$(get_env OBSCURA_MCP_TOKEN)
CONTEXT7_API_KEY=$(get_env CONTEXT7_API_KEY)

if [[ -z "$WEBUI_ADMIN_EMAIL" || -z "$WEBUI_ADMIN_PASSWORD" ]]; then
    echo "ERREUR: WEBUI_ADMIN_EMAIL ou WEBUI_ADMIN_PASSWORD non défini dans .env" >&2
    exit 1
fi

if [[ -z "$OBSCURA_MCP_TOKEN" ]]; then
    echo "ERREUR: OBSCURA_MCP_TOKEN absent ou vide dans .env" >&2
    exit 1
fi

echo "Connexion à Open WebUI..."

# Méthode: curl via le réseau Docker (le plus sûr)
exec_cmd() {
    ./stack exec -T open-webui curl -s -k -X "$1" \
        -H "Authorization: Bearer $2" \
        -H "Content-Type: application/json" \
        ${3:+"-d" "$3"} \
        "$4"
}

exec_cmd_noauth() {
    ./stack exec -T open-webui curl -s -k -X "$1" \
        -H "Content-Type: application/json" \
        ${2:+"-d" "$2"} \
        "$3"
}

# Connexion
login_json=$(jq -n --arg e "$WEBUI_ADMIN_EMAIL" --arg p "$WEBUI_ADMIN_PASSWORD" '{email:$e,password:$p}')
login_resp=$(exec_cmd_noauth POST "$login_json" "http://localhost:8080/api/v1/auths/signin")
token=$(echo "$login_resp" | jq -r '.token // empty' 2>/dev/null || true)
if [[ -z "$token" ]]; then
    echo "ERREUR: Connexion échouée" >&2
    # Extraire le détail si la réponse est un objet JSON valide
    detail=$(echo "$login_resp" | jq -r '
        if type == "object" then
            if .detail then
                if (.detail | type) == "string" then .detail
                elif (.detail | type) == "array" then
                    [.detail[] | if .msg then .msg elif type == "string" then . else "erreur inconnue" end] | join("; ")
                else "erreur inconnue" end
            else "réponse inattendue" end
        else "réponse inattendue" end' 2>/dev/null || true)
    if [[ -z "$detail" ]]; then
        detail="réponse inattendue"
    fi
    echo "$detail" >&2
    exit 1
fi

echo "Connecté. Configuration des serveurs MCP..."

# Récupérer la liste existante des connexions MCP (objet avec TOOL_SERVER_CONNECTIONS)
existing=$(exec_cmd GET "$token" "" "http://localhost:8080/api/v1/configs/tool_servers")

# Valider la réponse du GET : doit être un objet JSON avec TOOL_SERVER_CONNECTIONS en tableau
if ! echo "$existing" | jq -e 'type == "object" and (.TOOL_SERVER_CONNECTIONS | type == "array")' >/dev/null 2>&1; then
    echo "ERREUR: lecture de la configuration Open WebUI impossible" >&2
    detail=$(echo "$existing" | jq -r '
        if type == "object" then
            if .detail then
                if (.detail | type) == "string" then .detail
                elif (.detail | type) == "array" then
                    [.detail[] | if .msg then .msg elif type == "string" then . else "erreur inconnue" end] | join("; ")
                else "erreur inconnue" end
            else "réponse inattendue" end
        else "réponse inattendue" end' 2>/dev/null || true)
    if [[ -z "$detail" ]]; then
        detail="réponse inattendue"
    fi
    echo "$detail" >&2
    exit 1
fi

existing_list=$(echo "$existing" | jq -c '.TOOL_SERVER_CONNECTIONS' 2>/dev/null || true)
if [[ -z "$existing_list" || "$existing_list" == "null" ]]; then
    existing_list="[]"
fi

# Construire les connexions MCP avec type "mcp" (requis par l'API)
obscura_conn=$(jq -n \
    --arg key "$OBSCURA_MCP_TOKEN" \
    '{url: "http://obscura-mcp:3000/mcp", path: "", auth_type: "bearer", key: $key, type: "mcp", config: {enable: true}, info: {id: "obscura", name: "Navigateur (Obscura)"}}')

if [[ -n "$CONTEXT7_API_KEY" ]]; then
    context7_conn=$(jq -n \
        --arg key "$CONTEXT7_API_KEY" \
        '{url: "https://mcp.context7.com/mcp", path: "", auth_type: "bearer", key: $key, type: "mcp", config: {enable: true}, info: {id: "context7", name: "Documentation (Context7)"}}')
else
    context7_conn=$(jq -n \
        '{url: "https://mcp.context7.com/mcp", path: "", auth_type: "bearer", key: "", type: "mcp", config: {enable: false}, info: {id: "context7", name: "Documentation (Context7)"}}')
fi

# Module Navigation non installe (config/modules.json) : pas de service obscura-mcp, la connexion est retiree.
navigation=1
if [ -f "$REPO/scripts/modules.py" ] && [[ ",$(python3 "$REPO/scripts/modules.py" actifs 2>/dev/null)," != *,navigation,* ]]; then
    navigation=0
    echo "ℹ  Module Navigation non installe : connexion MCP Obscura retiree"
fi

# Fusion par info.id en jq : garder les connexions existantes dont l'id n'est pas obscura/context7
merged=$(jq -n \
    --argjson existing "$existing_list" \
    --argjson obscura "$obscura_conn" \
    --argjson context7 "$context7_conn" \
    --argjson nav "$navigation" \
    '[$existing[] | select(.info.id != "obscura" and .info.id != "context7")] + (if $nav == 1 then [$obscura] else [] end) + [$context7]')

# POST avec le corps objet (TOOL_SERVER_CONNECTIONS)
resp=$(exec_cmd POST "$token" "$(jq -n --argjson list "$merged" '{TOOL_SERVER_CONNECTIONS: $list}')" "http://localhost:8080/api/v1/configs/tool_servers")

# Vérifier que le POST a été accepté
if ! echo "$resp" | jq -e 'type == "object" and (.TOOL_SERVER_CONNECTIONS | type == "array")' >/dev/null 2>&1; then
    echo "ERREUR: Open WebUI a refusé la configuration" >&2
    # Extraire les messages d'erreur sans exposer .input ni la réponse brute
    detail_msgs=$(echo "$resp" | jq -r '
        if type == "object" then
            if .detail then
                if (.detail | type) == "string" then .detail
                elif (.detail | type) == "array" then
                    [.detail[] | if .msg then .msg elif type == "string" then . else "erreur inconnue" end] | join("; ")
                else "erreur inconnue" end
            else "réponse inattendue" end
        else "réponse inattendue" end' 2>/dev/null || true)
    if [[ -z "$detail_msgs" ]]; then
        detail_msgs="réponse inattendue"
    fi
    echo "$detail_msgs" >&2
    exit 1
fi

echo "Configuration envoyée."

# Vérification finale
final=$(exec_cmd GET "$token" "" "http://localhost:8080/api/v1/configs/tool_servers")
echo "Connexions MCP configurées:"
echo "$final" | jq -r '.TOOL_SERVER_CONNECTIONS[] | "\(.info.id): \(.info.name) (enable: \(.config.enable))"' 2>/dev/null || true


# -------------------------------------------------------
# Modèles : renommage du modèle principal + masquage des embeddings
# -------------------------------------------------------
# Open WebUI liste les modèles de base fournis par LiteLLM (/api/models/base).
# Pour renommer « chat » en « Mon agent principal » et cacher les modèles
# d'embeddings du sélecteur, on crée des modèles « workspace » qui portent
# le même id : ils remplacent l'entrée de base dans le sélecteur, et
# is_active=false les retire de la liste.
MAIN_MODEL_NAME="${WEBUI_MAIN_MODEL_NAME:-Mon agent principal}"

# Etat d activation d un modèle workspace : "true", "false" ou "absent"
# Etat d activation d un modele workspace : "true", "false" ou "absent"
# (jq : l operateur // renvoie la valeur de droite quand celle de gauche vaut false)
model_active() {
    local list v
    list=$(exec_cmd GET "$token" "" "http://localhost:8080/api/v1/models/all")
    list=$(echo "$list" | jq -c 'if type == "object" and (.data | type) == "array" then .data elif type == "array" then . else [] end' 2>/dev/null || echo '[]')
    v=$(echo "$list" | jq -r --arg i "$1" '(map(select(.id == $i)) | .[0].is_active) | if . == null then "absent" else tostring end' 2>/dev/null)
    [ -z "$v" ] && v="absent"
    echo "$v"
}

# Cache un modele du selecteur (meta.hidden) en le laissant ACTIF (utilisable par les agents).
masquer_sans_desactiver() {
    local hid="$1" cur courant body
    cur=$(model_active "$hid")
    if [ "$cur" = "absent" ]; then
        body=$(jq -n --arg id "$hid" '{id: $id, name: $id, meta: {hidden: true}, params: {}}')
        exec_cmd POST "$token" "$body" "http://localhost:8080/api/v1/models/create" >/dev/null
    else
        if [ "$cur" = "false" ]; then
            exec_cmd POST "$token" "" "http://localhost:8080/api/v1/models/model/toggle?id=$hid" >/dev/null
        fi
        courant=$(exec_cmd GET "$token" "" "http://localhost:8080/api/v1/models/model?id=$hid")
        body=$(echo "$courant" | jq -c --arg id "$hid" '{id: $id, name: (.name // $id), meta: ((.meta // {}) + {hidden: true}), params: (.params // {})}' 2>/dev/null)
        if [ -n "$body" ]; then
            exec_cmd POST "$token" "$body" "http://localhost:8080/api/v1/models/model/update" >/dev/null
        fi
    fi
    if [ "$(model_active "$hid")" = "true" ]; then
        ok "Modele de chat secondaire cache du selecteur (reste actif pour les agents) : $hid"
    else
        warn "Modele $hid : masquage sans desactivation non confirme"
    fi
}

configure_models() {
    local base base_list name mid body resp cur hid
    base=$(exec_cmd GET "$token" "" "http://localhost:8080/api/models/base")
    base_list=$(echo "$base" | jq -c 'if type == "object" and (.data | type) == "array" then .data elif type == "array" then . else [] end' 2>/dev/null || echo '[]')
    if [ "$base_list" = "[]" ]; then
        warn "Liste des modeles de base illisible : renommage ignore"
        return 0
    fi

    # 1. Renommage du modele principal
    name=$(echo "$base_list" | jq -r --arg n "$MAIN_MODEL_NAME" '(map(select(.id == $n)) | .[0].name) // $n' 2>/dev/null)
    [ -z "$name" ] && name="$MAIN_MODEL_NAME"

    mid=$(model_active "chat")
    if [ "$mid" != "absent" ]; then
        # On garde meta et params existants : les vider effacerait le masquage du selecteur
        # (meta.hidden, pose par create-webui-agents.py quand l orchestrateur est le modele par defaut).
        cur=$(exec_cmd GET "$token" "" "http://localhost:8080/api/v1/models/model?id=chat")
        body=$(echo "$cur" | jq -c --arg name "$name" '{id: "chat", name: $name, meta: (.meta // {}), params: (.params // {})}' 2>/dev/null)
        [ -z "$body" ] && body=$(jq -n --arg id "chat" --arg name "$name" '{id: $id, name: $name, meta: {}, params: {}}')
        resp=$(exec_cmd POST "$token" "$body" "http://localhost:8080/api/v1/models/model/update")
    else
        body=$(jq -n --arg id "chat" --arg name "$name" '{id: $id, name: $name, meta: {}, params: {}}')
        resp=$(exec_cmd POST "$token" "$body" "http://localhost:8080/api/v1/models/create")
    fi
    if echo "$resp" | jq -e 'type == "object" and has("id")' >/dev/null 2>&1; then
        ok "Modele principal renomme : « $name »"
    else
        warn "Renommage du modele principal non abouti"
    fi

    # 1b. Images dans les bases de connaissances. Open WebUI refuse toute image (« File type image/png is not
    #     supported ») tant que la liste des types d images lus par le moteur d extraction est vide ; et ce reglage,
    #     une fois enregistre en base (null a la 1re ouverture), prime sur la variable d environnement : il faut
    #     donc le poser par l API. On ne change rien si l administrateur a deja choisi une liste.
    types_img="${CONTENT_EXTRACTION_SUPPORTED_MEDIA_MIME_TYPES:-image/png,image/jpeg,image/webp,image/tiff,image/bmp}"
    rcfg=$(exec_cmd GET "$token" "" "http://localhost:8080/api/v1/retrieval/config")
    if echo "$rcfg" | jq -e 'type == "object" and ((.CONTENT_EXTRACTION_SUPPORTED_MEDIA_MIME_TYPES // []) | length == 0)' >/dev/null 2>&1; then
        body=$(jq -n --arg t "$types_img" '{CONTENT_EXTRACTION_SUPPORTED_MEDIA_MIME_TYPES: ($t | split(",") | map(gsub("^ +| +$"; "")) | map(select(length > 0)))}')
        resp=$(exec_cmd POST "$token" "$body" "http://localhost:8080/api/v1/retrieval/config/update")
        if echo "$resp" | jq -e 'type == "object" and ((.CONTENT_EXTRACTION_SUPPORTED_MEDIA_MIME_TYPES // []) | length > 0)' >/dev/null 2>&1; then
            ok "Images acceptees dans les bases de connaissances (texte lu par OCR)"
        else
            warn "Images dans les bases de connaissances : reglage non applique (Admin > Parametres > Documents)"
        fi
    fi

    # 1c. Extraction des documents par le service « extracteur » : une image est decrite par le modele de chat, le
    #     reste est transmis a Docling. Reglage enregistre en base (prime sur l environnement) : pose par l API, et
    #     seulement si le moteur est encore Docling ou vide (un autre choix de l administrateur est respecte).
    cle_ext="${LITELLM_INSTANCE_KEY:-${LITELLM_MASTER_KEY:-}}"
    url_ext="${EXTRACTEUR_URL:-http://extracteur:8090}"
    if [ -n "$cle_ext" ] && echo "$rcfg" | jq -e 'type == "object" and ((.CONTENT_EXTRACTION_ENGINE // "") as $m | $m == "" or $m == "docling")' >/dev/null 2>&1; then
        body=$(jq -n --arg u "$url_ext" --arg k "$cle_ext" '{CONTENT_EXTRACTION_ENGINE: "external", EXTERNAL_DOCUMENT_LOADER_URL: $u, EXTERNAL_DOCUMENT_LOADER_API_KEY: $k}')
        resp=$(exec_cmd POST "$token" "$body" "http://localhost:8080/api/v1/retrieval/config/update")
        if echo "$resp" | jq -e 'type == "object" and .CONTENT_EXTRACTION_ENGINE == "external"' >/dev/null 2>&1; then
            ok "Extraction des documents : images decrites par le modele de chat, le reste par Docling"
        else
            warn "Extraction des documents : reglage non applique (Admin > Parametres > Documents)"
        fi
    fi

    # 2. Masquage des modeles d embeddings (ce ne sont pas des modeles de chat)
    #    Les modeles de chat SECONDAIRES (spark, inkling) sont seulement caches du selecteur (meta.hidden) :
    #    desactives, ils casseraient les agents qui reposent sur eux (« L'orchestrateur (Spark, test) »).
    for hid in $(echo "$base_list" | jq -r '.[] | select(.id != "chat") | .id' 2>/dev/null); do
        case " ${MODELES_CHAT_SECONDAIRES:-spark inkling} " in
            *" $hid "*)
                masquer_sans_desactiver "$hid"
                continue
                ;;
        esac
        cur=$(model_active "$hid")
        if [ "$cur" = "absent" ]; then
            body=$(jq -n --arg id "$hid" '{id: $id, name: $id, meta: {}, params: {}}')
            exec_cmd POST "$token" "$body" "http://localhost:8080/api/v1/models/create" >/dev/null
            cur=$(model_active "$hid")
        fi
        if [ "$cur" != "false" ]; then
            exec_cmd POST "$token" "" "http://localhost:8080/api/v1/models/model/toggle?id=$hid" >/dev/null
        fi
        cur=$(model_active "$hid")
        if [ "$cur" = "false" ]; then
            ok "Modele d embeddings masque dans le selecteur : $hid"
        else
            warn "Masquage du modele $hid non confirme (is_active=$cur)"
        fi
    done
}

echo "Configuration des modeles (renommage + masquage)..."
configure_models

echo "Configuration terminee."