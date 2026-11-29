#!/usr/bin/env bash
# trust-ca.sh — Fait reconnaître l'autorité de certification interne de Caddy (sites *.local)
# par cette machine : magasin système (curl, wget, Python…), Chrome / Chromium / Brave
# (base NSS ~/.pki/nssdb) et Firefox (chaque profil, y compris la version snap).
# Idempotent : remplace l'ancienne autorité si Caddy en a généré une nouvelle.
# Usage : bash scripts/trust-ca.sh   (ou ./stack certificat)
set -uo pipefail
cd "$(dirname "$0")/.."

info() { echo "ℹ  $*"; }
ok()   { echo "✅ $*"; }
warn() { echo "⚠️  $*"; }
err()  { echo "❌ $*" >&2; }

NICK="Stack Universelle (Caddy local CA)"
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"
TARGET_USER="${SUDO_USER:-$(id -un)}"
TARGET_HOME=$(getent passwd "$TARGET_USER" | cut -d: -f6)
[ -n "$TARGET_HOME" ] || TARGET_HOME="$HOME"

data_dir=$(/usr/bin/grep -m1 '^DATA_DIR=' .env 2>/dev/null | cut -d= -f2-) || data_dir=""
data_dir="${data_dir:-./data}"
CA_SRC="$data_dir/caddy/pki/authorities/local/root.crt"

# Caddy crée son autorité au premier démarrage : on lui laisse un peu de temps
for _ in $(seq 1 30); do
    $SUDO test -s "$CA_SRC" && break
    sleep 2
done
if ! $SUDO test -s "$CA_SRC"; then
    err "Certificat racine introuvable ($CA_SRC). Caddy tourne-t-il ? (./stack ps caddy)"
    exit 1
fi

TMP_CA=$(mktemp --suffix=.crt)
trap 'rm -f "$TMP_CA"' EXIT
$SUDO cat "$CA_SRC" > "$TMP_CA"
FP=$(openssl x509 -in "$TMP_CA" -noout -fingerprint -sha256 2>/dev/null | cut -d= -f2)
info "Autorité Caddy : $(openssl x509 -in "$TMP_CA" -noout -subject 2>/dev/null | sed 's/^subject=//') ($FP)"

# ---------- 1. magasin système ----------
if [ "${TRUST_SKIP_SYSTEM:-0}" != "1" ]; then
    if [ -d /usr/local/share/ca-certificates ] && command -v update-ca-certificates >/dev/null 2>&1; then
        $SUDO install -m 0644 "$TMP_CA" /usr/local/share/ca-certificates/stack-universelle-caddy.crt
        $SUDO update-ca-certificates >/dev/null 2>&1 && ok "Autorité ajoutée au magasin système" \
            || warn "update-ca-certificates a échoué"
    else
        warn "Magasin système non géré sur cette distribution (update-ca-certificates absent)"
    fi
fi

# ---------- 2. outil certutil (NSS) ----------
if ! command -v certutil >/dev/null 2>&1; then
    info "Installation de certutil (libnss3-tools)..."
    $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -q libnss3-tools >/dev/null 2>&1 || true
fi
if ! command -v certutil >/dev/null 2>&1; then
    warn "certutil indisponible : les navigateurs ne sont pas configurés (importez http://certificat.<domaine>/root.crt à la main)"
    exit 0
fi

# exécuter certutil en tant que l'utilisateur propriétaire du profil
as_user() {
    if [ "$(id -un)" = "$TARGET_USER" ]; then "$@"; else $SUDO -u "$TARGET_USER" "$@"; fi
}
add_to_db() {
    local db="$1" label="$2"
    as_user certutil -D -n "$NICK" -d "sql:$db" >/dev/null 2>&1 || true   # ancienne version
    if as_user certutil -A -n "$NICK" -t "C,," -i "$TMP_CA" -d "sql:$db" >/dev/null 2>&1; then
        ok "Autorité ajoutée : $label"
        count=$((count + 1))
    else
        warn "Échec d'ajout : $label ($db)"
    fi
}
chmod 0644 "$TMP_CA"
count=0

# ---------- 3. Chrome / Chromium / Brave / Edge (NSS partagé) ----------
NSSDB="$TARGET_HOME/.pki/nssdb"
if [ ! -f "$NSSDB/cert9.db" ]; then
    as_user mkdir -p "$NSSDB"
    as_user certutil -N --empty-password -d "sql:$NSSDB" >/dev/null 2>&1 || true
fi
[ -f "$NSSDB/cert9.db" ] && add_to_db "$NSSDB" "Chrome / Chromium / Brave / Edge"
# Chromium en snap a sa propre base
for db in "$TARGET_HOME"/snap/chromium/current/.pki/nssdb; do
    [ -f "$db/cert9.db" ] && add_to_db "$db" "Chromium (snap)"
done

# ---------- 4. Firefox (un magasin par profil, deb ou snap) ----------
for prof in "$TARGET_HOME"/.mozilla/firefox/*/ "$TARGET_HOME"/snap/firefox/common/.mozilla/firefox/*/; do
    [ -f "$prof/cert9.db" ] || continue
    add_to_db "${prof%/}" "Firefox ($(basename "$prof"))"
done

if [ "$count" -eq 0 ]; then
    warn "Aucun navigateur trouvé à configurer. Ouvrez-en un une fois, puis relancez : ./stack certificat"
else
    ok "Redémarrez le navigateur (fermez toutes ses fenêtres) : l'alerte « connexion non privée » disparaîtra."
fi
exit 0
