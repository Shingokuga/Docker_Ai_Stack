#!/usr/bin/env bash
# Acces SSH de l'exploitant a cette installation, pour les mises a jour a distance (./stack parc maj chez l'exploitant).
# VOLONTAIRE : rien n'est fait sans cette commande (ou install.sh --acces-distant=<cle.pub>).
#
#   bash scripts/acces-distant.sh poser <cle.pub>   autorise CETTE cle publique (celle de l'exploitant, apportee sur
#                                                   cle USB), restreinte ; installe le serveur SSH et Tailscale au besoin
#   bash scripts/acces-distant.sh retirer           retire l'acces (cle supprimee, Tailscale deconnecte)
#   bash scripts/acces-distant.sh etat              ce qui est en place
#
# La cle est posee dans ~/.ssh/authorized_keys avec :
#   restrict                  : ni redirection de port, ni agent, ni terminal graphique (les mises a jour n'en ont pas besoin)
#   from="<reseau>"           : acceptee seulement depuis le reseau Tailscale (100.64.0.0/10 et fd7a:115c:a1e0::/48).
#                               Autre voie d'acces (VPN du client, redirection de port) : ACCES_DISTANT_DEPUIS=<adresses>
#                               (liste separee par des virgules), ou ACCES_DISTANT_DEPUIS=partout pour retirer la limite.
# Tailscale : la machine sort vers Tailscale, aucun port n'est ouvert sur la box. TS_AUTHKEY=<cle> pour une connexion
# sans navigateur ; TS_LOGIN_SERVER=https://hs.exemple.fr pour un serveur Headscale auto-heberge (au lieu de tailscale.com) ; ACCES_DISTANT_TAILSCALE=0 pour ne pas l'installer (autre voie d'acces).
# Aucune cle privee n'est creee ni lue ici.
set -euo pipefail

MARQUE="ustack-acces-distant"
AK="$HOME/.ssh/authorized_keys"
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"
DEPUIS="${ACCES_DISTANT_DEPUIS:-100.64.0.0/10,fd7a:115c:a1e0::/48}"
TS="${ACCES_DISTANT_TAILSCALE:-1}"
RACINE=$(cd "$(dirname "$0")/.." && pwd)

ok() { echo "✅ $*"; }
info() { echo "ℹ  $*"; }
err() { echo "❌ $*" >&2; }

lire_cle() {
    local f="$1" ligne
    [ -f "$f" ] || { err "fichier introuvable : $f"; exit 1; }
    if grep -q "PRIVATE KEY" "$f"; then
        err "$f est une cle PRIVEE : elle ne doit jamais quitter le serveur de l'exploitant. Donner le fichier .pub."
        exit 1
    fi
    ligne=$(grep -Em1 '^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh.com) [A-Za-z0-9+/=]+' "$f" || true)
    [ -n "$ligne" ] || { err "$f ne contient pas de cle publique SSH (ligne « ssh-ed25519 AAAA... »)"; exit 1; }
    if command -v ssh-keygen >/dev/null && ! ssh-keygen -l -f <(echo "$ligne") >/dev/null 2>&1; then
        err "cle publique illisible dans $f"; exit 1
    fi
    # type + cle, sans le commentaire d'origine (remplace par la marque, qui permet de la retrouver et la retirer)
    echo "$ligne" | awk '{print $1" "$2}'
}

serveur_ssh() {
    if ! command -v sshd >/dev/null 2>&1 && [ ! -x /usr/sbin/sshd ]; then
        info "installation du serveur SSH (openssh-server)"
        $SUDO apt-get install -y -qq openssh-server >/dev/null
    fi
    $SUDO systemctl enable --now ssh >/dev/null 2>&1 || $SUDO systemctl enable --now sshd >/dev/null 2>&1 || true
    ok "serveur SSH actif"
}

tailscale_up() {
    if ! command -v tailscale >/dev/null 2>&1; then
        info "installation de Tailscale"
        curl -fsSL https://tailscale.com/install.sh | $SUDO sh >/dev/null
    fi
    if tailscale ip -4 >/dev/null 2>&1; then
        ok "Tailscale deja connecte"
    else
        local args=(up --hostname "ustack-$(hostname -s)")
        [ -n "${TS_LOGIN_SERVER:-}" ] && args+=(--login-server "$TS_LOGIN_SERVER")
        [ -n "${TS_AUTHKEY:-}" ] && args+=(--authkey "$TS_AUTHKEY")
        info "connexion a Tailscale : ouvrez l'adresse affichee et connectez-vous avec le compte de l'EXPLOITANT"
        $SUDO tailscale "${args[@]}"
    fi
}

poser() {
    local cle options
    cle=$(lire_cle "${1:?usage: poser <cle.pub>}")
    if [ "$DEPUIS" = "partout" ]; then options="restrict"; else options="restrict,from=\"$DEPUIS\""; fi
    serveur_ssh
    mkdir -p "$HOME/.ssh"; chmod 700 "$HOME/.ssh"; touch "$AK"; chmod 600 "$AK"
    # une seule ligne a nous : l'ancienne (autre cle ou autres restrictions) est remplacee
    { grep -v " $MARQUE\$" "$AK" || true; echo "$options $cle $MARQUE"; } > "$AK.tmp" && mv "$AK.tmp" "$AK"
    ok "cle de l'exploitant autorisee ($options)"
    [ "$TS" = "1" ] && tailscale_up
    etat
}

retirer() {
    if [ -f "$AK" ] && grep -q " $MARQUE\$" "$AK"; then
        grep -v " $MARQUE\$" "$AK" > "$AK.tmp" || true
        mv "$AK.tmp" "$AK"; chmod 600 "$AK"
        ok "cle de l'exploitant retiree"
    else
        info "aucune cle de l'exploitant en place"
    fi
    if command -v tailscale >/dev/null 2>&1 && tailscale ip -4 >/dev/null 2>&1; then
        $SUDO tailscale down && ok "Tailscale deconnecte (pour le rebrancher : sudo tailscale up)"
    fi
}

etat() {
    local ip=""
    if [ -f "$AK" ] && grep -q " $MARQUE\$" "$AK"; then
        ok "acces de l'exploitant : AUTORISE ($(grep " $MARQUE\$" "$AK" | awk '{print $1}'))"
    else
        info "acces de l'exploitant : aucun"
        return 0
    fi
    command -v tailscale >/dev/null 2>&1 && ip=$(tailscale ip -4 2>/dev/null | head -1 || true)
    [ -n "$ip" ] && ok "Tailscale : $ip" || info "Tailscale : non connecte"
    echo ""
    echo "A recopier chez l'exploitant, dans ~/.ssh/config :"
    echo "    Host <nom-du-client>"
    echo "        HostName ${ip:-<adresse de cette machine>}"
    echo "        User $(id -un)"
    echo "        IdentityFile ~/.ssh/ustack-parc"
    echo "        IdentitiesOnly yes"
    echo "puis : ./stack parc ajouter <nom-du-client> --ssh <nom-du-client> --chemin '${RACINE/#$HOME/\~}'"
}

case "${1:-}" in
    poser) poser "${2:-}" ;;
    retirer) retirer ;;
    etat) etat ;;
    *) sed -n '2,19p' "$0"; exit 2 ;;
esac
