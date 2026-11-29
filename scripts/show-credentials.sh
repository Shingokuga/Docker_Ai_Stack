#!/usr/bin/env bash
# show-credentials.sh — Affiche les adresses ET les identifiants de chaque service de la stack.
# Appelé en fin d'install.sh ; relançable à tout moment : ./stack identifiants
# Lit uniquement .env (rien n'est modifié). N'affiche que les services réellement installés.
set -uo pipefail
export LC_ALL=C.UTF-8   # printf compte les caractères (accents) et non les octets : colonnes alignées
cd "$(dirname "$0")/.."

env_get() { /usr/bin/grep -m1 "^$1=" .env 2>/dev/null | cut -d= -f2- || true; }

[ -f .env ] || { echo "❌ .env introuvable : lancez d'abord bash install.sh" >&2; exit 1; }

DOM=$(env_get BASE_DOMAIN); DOM="${DOM:-local}"
SFX=$(env_get HTTPS_PORT_SUFFIX)
HP=$(env_get HTTP_PORT); HTTP_SFX=""; [ -n "$HP" ] && [ "$HP" != "80" ] && HTTP_SFX=":$HP"
NO_GPU=$(env_get NO_GPU)
PROFILES=$(env_get COMPOSE_PROFILES)

url()  { echo "https://$1.$DOM$SFX"; }
row()  { local pad=$((22 - ${#1})); [ "$pad" -lt 1 ] && pad=1; printf '  %s%*s%s\n' "$1" "$pad" '' "$2"; }
head() { echo ""; echo "▸ $1"; }

echo ""
echo "=============================================="
echo "🔑 Adresses et identifiants"
echo "=============================================="

head "Chat AI (Open WebUI) — compte administrateur"
row "Adresse"      "$(url chat-ai)"
row "Email"        "$(env_get WEBUI_ADMIN_EMAIL)"
row "Mot de passe" "$(env_get WEBUI_ADMIN_PASSWORD)"

head "Langfuse (suivi des appels IA)"
row "Adresse"      "$(url suivi-ia)"
row "Email"        "$(env_get LANGFUSE_INIT_USER_EMAIL)"
row "Mot de passe" "$(env_get LANGFUSE_INIT_USER_PASSWORD)"

head "API LiteLLM"
row "Adresse API"  "$(url api)/v1"
row "Clé API"      "$(env_get LITELLM_MASTER_KEY)"
row "Interface"    "$(url api)/ui   (identifiant : admin, mot de passe : la clé API ci-dessus)"

head "n8n (automatisation)"
row "Adresse"      "$(url automatisation)"
NP=$(env_get N8N_ADMIN_PASSWORD)
if [ -n "$NP" ]; then
    row "Email"        "$(env_get N8N_ADMIN_EMAIL)"
    row "Mot de passe" "$NP"
else
    row "Compte"       "à créer au 1er accès : vous choisissez l'email et le mot de passe du propriétaire"
fi

head "Portainer (administration Docker)"
row "Adresse"      "$(url admin)"
PP=$(env_get PORTAINER_ADMIN_PASSWORD)
if [ -n "$PP" ]; then
    row "Identifiant"  "admin"
    row "Mot de passe" "$PP"
else
    row "Compte"       "à créer au 1er accès, dans les 5 minutes qui suivent le démarrage (sinon : ./stack restart portainer)"
fi

head "Console S3 (RustFS, stockage de fichiers)"
row "Adresse"      "$(url stockage)"
row "Identifiant"  "$(env_get S3_ROOT_USER)"
row "Mot de passe" "$(env_get S3_ROOT_PASSWORD)"

if [ "$NO_GPU" != "1" ]; then
    head "Documents (Docling)"
    row "Adresse"  "$(url documents)"
    row "Accès"    "libre, sans identifiant"
fi
if [[ "$PROFILES" == *comfyui* ]]; then
    head "ComfyUI (images)"
    row "Adresse"  "$(url images)"
    row "Accès"    "libre, sans identifiant"
fi

head "Certificat racine (pour les AUTRES postes)"
row "Adresse"      "http://certificat.$DOM$HTTP_SFX/root.crt"

echo ""
echo "Ces identifiants sont dans le fichier .env : confidentiel, ne pas le partager."
echo "Pour les réafficher : ./stack identifiants"
echo ""
