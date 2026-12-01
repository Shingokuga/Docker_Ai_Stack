#!/usr/bin/env bash
# marque-pages.sh — Cree le dossier de marque-pages de la stack, a importer dans le navigateur.
# Appele en fin d'install.sh ; relancable a tout moment : ./stack marque-pages [--ouvrir]
#
# Produit caddy/certificat/marque-pages.html (format standard « Netscape bookmarks », importable dans
# Chrome, Edge, Firefox, Brave, Safari). Servi par Caddy : http://certificat.<domaine>/marque-pages.html,
# pour l'importer depuis N'IMPORTE QUEL poste. Ne contient QUE des adresses, jamais d'identifiant :
# les navigateurs synchronisent les marque-pages dans leur nuage.
#
# --ouvrir : ouvre aussi les pages dans le navigateur de CETTE machine (session graphique seulement).
set -uo pipefail
export LC_ALL=C.UTF-8
cd "$(dirname "$0")/.."

env_get() { /usr/bin/grep -m1 "^$1=" .env 2>/dev/null | cut -d= -f2- || true; }
[ -f .env ] || { echo "❌ .env introuvable : lancez d'abord bash install.sh" >&2; exit 1; }

OUVRIR=0
[ "${1:-}" = "--ouvrir" ] && OUVRIR=1

DOM=$(env_get BASE_DOMAIN); DOM="${DOM:-local}"
SFX=$(env_get HTTPS_PORT_SUFFIX)
HP=$(env_get HTTP_PORT); HTTP_SFX=""; [ -n "$HP" ] && [ "$HP" != "80" ] && HTTP_SFX=":$HP"
NO_GPU=$(env_get NO_GPU)
PROFILES=$(env_get COMPOSE_PROFILES)
url() { echo "https://$1.$DOM$SFX"; }

# Libelle|adresse. Chat AI a la racine du dossier, le reste dans « Administration ».
PRINCIPAL=("Chat AI|$(url chat-ai)")
ADMIN=(
    "Langfuse (suivi des appels IA)|$(url suivi-ia)"
    "LiteLLM (API, interface)|$(url api)/ui"
    "n8n (automatisation)|$(url automatisation)"
    "Portainer (Docker)|$(url admin)"
    "Console S3 (RustFS)|$(url stockage)"
)
[ "$NO_GPU" != "1" ] && ADMIN+=("Documents (Docling)|$(url documents)")
[[ "$PROFILES" == *comfyui* ]] && ADMIN+=("ComfyUI (postes administrateur)|$(url images)")
ADMIN+=("Certificat racine (autres postes)|http://certificat.$DOM$HTTP_SFX")

esc() { local s="$1"; s="${s//&/&amp;}"; s="${s//</&lt;}"; s="${s//>/&gt;}"; s="${s//\"/&quot;}"; printf '%s' "$s"; }
lien() { printf '%s<DT><A HREF="%s">%s</A>\n' "$1" "$(esc "${2#*|}")" "$(esc "${2%%|*}")"; }

SORTIE=caddy/certificat/marque-pages.html
mkdir -p caddy/certificat
{
    echo '<!DOCTYPE NETSCAPE-Bookmark-file-1>'
    echo '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">'
    echo '<TITLE>Marque-pages</TITLE>'
    echo '<H1>Marque-pages</H1>'
    echo '<DL><p>'
    printf '    <DT><H3>%s</H3>\n' "$(esc "Stack IA ($DOM)")"
    echo '    <DL><p>'
    for l in "${PRINCIPAL[@]}"; do lien '        ' "$l"; done
    echo '        <DT><H3>Administration</H3>'
    echo '        <DL><p>'
    for l in "${ADMIN[@]}"; do lien '            ' "$l"; done
    echo '        </DL><p>'
    echo '    </DL><p>'
    echo '</DL><p>'
} > "$SORTIE.tmp" && mv "$SORTIE.tmp" "$SORTIE"
chmod 644 "$SORTIE"

echo ""
echo "🔖 Marque-pages de la stack (un dossier « Stack IA ($DOM) », sans mot de passe) :"
echo "  Fichier sur ce serveur : $(pwd)/$SORTIE"
echo "  À télécharger depuis n'importe quel poste : http://certificat.$DOM$HTTP_SFX/marque-pages.html"
echo "  Import : Chrome/Edge → Favoris → Importer ; Firefox → Ctrl+Maj+O → Importer et sauvegarder"
echo "           → Importer des données depuis un fichier HTML."
echo "  Ensuite, clic droit sur le dossier → « Ouvrir tout » pour ouvrir toutes les pages d'un coup."

# Ouverture directe : seulement dans une session graphique locale (pas en SSH), pour l'utilisateur
# reel (pas root, sinon le navigateur s'ouvrirait sous root).
[ "$OUVRIR" -eq 1 ] || exit 0
if [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || [ -n "${SSH_CONNECTION:-}" ] || ! command -v xdg-open >/dev/null; then
    echo "  (Pas de session graphique sur cette machine : ouverture des pages ignorée.)"
    exit 0
fi
QUI="${SUDO_USER:-$(id -un)}"
if [ "$QUI" = "root" ]; then
    echo "  (Lancé en root : ouverture des pages ignorée.)"
    exit 0
fi
ouvrir() {
    if [ "$(id -un)" = "$QUI" ]; then xdg-open "$1" >/dev/null 2>&1 &
    else sudo -u "$QUI" env DISPLAY="${DISPLAY:-}" WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-}" \
         XDG_RUNTIME_DIR="/run/user/$(id -u "$QUI")" xdg-open "$1" >/dev/null 2>&1 &
    fi
    sleep 1   # laisse le premier onglet ouvrir la fenetre : les suivants s'y ajoutent
}
for l in "${PRINCIPAL[@]}" "${ADMIN[@]}"; do
    case "$l" in *certificat*) continue ;; esac
    ouvrir "${l#*|}"
done
echo "  Pages ouvertes dans le navigateur de cette machine."
