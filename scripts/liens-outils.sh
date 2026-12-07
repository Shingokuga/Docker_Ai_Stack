#!/usr/bin/env bash
# liens-outils.sh — Cree « Lien-de-connexion-a-vos-outils.html » a la racine de la stack : une page
# unique avec les adresses des outils utiles a l'entreprise (pas les outils techniques).
# Relancable : ./stack liens. Ne contient que des adresses : jamais de mot de passe ni d'identifiant.
# Open WebUI : adresse publique si WEBUI_URL_PUBLIC est rempli ; les autres outils : adresses LAN (BASE_DOMAIN).
set -uo pipefail
export LC_ALL=C.UTF-8
cd "$(dirname "$0")/.."

env_get() { /usr/bin/grep -m1 "^$1=" .env 2>/dev/null | cut -d= -f2- || true; }
[ -f .env ] || { echo "❌ .env introuvable : lancez d'abord bash install.sh" >&2; exit 1; }

BASE=$(env_get BASE_DOMAIN); BASE="${BASE:-local}"
SFX=$(env_get HTTPS_PORT_SUFFIX)
# Open WebUI : son adresse publique si WEBUI_URL_PUBLIC est rempli. Tous les autres outils : adresse LAN
# https://<sous-domaine>.<BASE_DOMAIN> (.local par defaut, y compris chez un client).
CHAT_URL=$(env_get WEBUI_URL_PUBLIC); CHAT_URL="${CHAT_URL:-https://chat-ai.$BASE$SFX}"
N8N_URL="https://automatisation.$BASE$SFX"
NOM_STACK="$(env_get ENTREPRISE_NOM)"
TITRE="Lien de connexion à vos outils"
SORTIE="Lien-de-connexion-a-vos-outils.html"

url() { echo "https://$1.$BASE$SFX"; }

esc() { local s="$1"; s="${s//&/&amp;}"; s="${s//</&lt;}"; s="${s//>/&gt;}"; s="${s//\"/&quot;}"; printf '%s' "$s"; }

# Titre | description | adresse
OUTILS=(
    "Chat IA|Discuter avec les assistants, rédiger, analyser vos documents, préparer vos réunions.|$CHAT_URL"
    "Automatisation|Créer vos enchaînements : courriels, tâches, suivi clients, rappels.|$N8N_URL"
)
[ "$(env_get COMFYUI_UI_PUBLIC)" = "true" ] && OUTILS+=("Création d'images|Générer et retoucher des images.|$(url images)")

cartes() {
    for o in "${OUTILS[@]}"; do
        IFS='|' read -r titre desc adr <<< "$o"
        printf '      <a class="carte" href="%s" target="_blank" rel="noopener">\n' "$(esc "$adr")"
        printf '        <h2>%s</h2>\n        <p>%s</p>\n        <span class="adresse">%s</span>\n' \
            "$(esc "$titre")" "$(esc "$desc")" "$(esc "$adr")"
        printf '      </a>\n'
    done
}

{
cat <<'EOF'
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lien de connexion à vos outils</title>
<style>
  :root { --fond:#f5f6f8; --carte:#ffffff; --texte:#1d2330; --discret:#5b6474; --accent:#2a6df4; --bord:#e2e5eb; }
  @media (prefers-color-scheme: dark) {
    :root { --fond:#14171d; --carte:#1d2230; --texte:#eef1f6; --discret:#9aa3b2; --accent:#6d9bff; --bord:#2c3445; }
  }
  * { box-sizing: border-box; }
  body { margin:0; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; background:var(--fond); color:var(--texte); }
  main { max-width: 880px; margin: 0 auto; padding: 48px 24px; }
  h1 { font-size: 1.9rem; margin: 0 0 8px; }
  .intro { color: var(--discret); margin: 0 0 32px; line-height: 1.5; }
  .grille { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); }
  .carte { display:block; background:var(--carte); border:1px solid var(--bord); border-radius:12px; padding:20px;
           text-decoration:none; color:inherit; transition: border-color .15s, transform .15s; }
  .carte:hover, .carte:focus-visible { border-color: var(--accent); transform: translateY(-2px); outline: none; }
  .carte h2 { font-size: 1.1rem; margin: 0 0 8px; color: var(--accent); }
  .carte p { margin: 0 0 14px; line-height: 1.45; color: var(--texte); font-size: .95rem; }
  .adresse { font-size: .8rem; color: var(--discret); word-break: break-all; }
  .pied { margin-top: 40px; color: var(--discret); font-size: .85rem; line-height: 1.5; }
</style>
</head>
<body>
<main>
EOF
echo "  <h1>$(esc "$TITRE")</h1>"
if [ -n "$NOM_STACK" ]; then
    echo "  <p class=\"intro\">Vos outils $(esc "$NOM_STACK"). Cliquez sur un outil pour l'ouvrir, puis connectez-vous avec votre compte.</p>"
else
    echo '  <p class="intro">Cliquez sur un outil pour l’ouvrir, puis connectez-vous avec votre compte.</p>'
fi
echo '  <div class="grille">'
cartes
echo '  </div>'
cat <<'EOF'
  <p class="pied">Pas de compte ? Demandez-le à votre administrateur. Ne partagez jamais votre mot de passe.
  Ajoutez cette page à vos favoris pour la retrouver facilement.</p>
</main>
</body>
</html>
EOF
} > "$SORTIE.tmp" && mv "$SORTIE.tmp" "$SORTIE"

echo "📄 Page de connexion aux outils : $(pwd)/$SORTIE"
echo "   Adresses : $(for o in "${OUTILS[@]}"; do IFS='|' read -r _ _ a <<< "$o"; printf '%s ' "$a"; done)"
