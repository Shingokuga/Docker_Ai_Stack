#!/usr/bin/env bash
# ensure-prereqs.sh — Met la machine en état de faire tourner la stack, QUEL QUE SOIT l'existant.
# Idempotent : on peut le relancer autant de fois qu'on veut. Appelé par install.sh.
#
# Ce qu'il gère tout seul :
#   - outils de base (curl, python3, openssl, git, jq, ss)
#   - Docker absent              -> installation (script officiel get.docker.com)
#   - démon Docker arrêté        -> démarrage + activation au boot
#   - plugin « docker compose » v2 absent (Docker installé via docker.io / docker-compose v1)
#                                -> paquet apt adapté, sinon binaire officiel
#   - utilisateur hors groupe docker -> ajout au groupe (install.sh se relance avec le groupe actif)
#   - GPU NVIDIA : pilote présent  -> nvidia-container-toolkit + runtime Docker
#                  pilote absent   -> installation du pilote (redémarrage nécessaire)
#
# Sortie : écrit des clés KEY=VALUE dans le fichier passé en 1er argument (lu par install.sh) :
#   GPU_OK=0|1          le GPU est utilisable par Docker
#   NEED_REBOOT=0|1     un pilote vient d'être installé : redémarrer puis relancer install.sh
#   NEED_SG_DOCKER=0|1  l'utilisateur vient d'être ajouté au groupe docker
set -uo pipefail

OUT="${1:-/dev/null}"
: > "$OUT" 2>/dev/null || OUT=/dev/null

info() { echo "ℹ  $*"; }
ok()   { echo "✅ $*"; }
warn() { echo "⚠️  $*"; }
err()  { echo "❌ $*" >&2; }
emit() { echo "$1=$2" >> "$OUT"; }

GPU_OK=0; NEED_REBOOT=0; NEED_SG_DOCKER=0
YES_MODE="${YES_MODE:-0}"

# ---------- sudo ----------
# On ne demande les droits administrateur que si un privilege est REELLEMENT necessaire.
# Sur une machine deja preparee (docker present et actif, utilisateur dans le groupe
# docker, compose v2 present, runtime NVIDIA present), rien de tout cela n est
# necessaire : exiger un mot de passe rendait une reinstallation impossible en
# mode non interactif, alors que la machine etait deja prete.
SUDO=""
SUDO_DEMANDE=0
if [ "$(id -u)" -ne 0 ]; then
    # Besoin reel de root ? On le determine avant de demander quoi que ce soit.
    besoin_sudo=0
    command -v docker >/dev/null 2>&1 || besoin_sudo=1
    if [ "$besoin_sudo" -eq 0 ]; then
        docker info >/dev/null 2>&1 || besoin_sudo=1
    fi
    if [ "$besoin_sudo" -eq 0 ]; then
        id -nG | tr ' ' '\n' | grep -qx docker || besoin_sudo=1
    fi
    if [ "$besoin_sudo" -eq 0 ]; then
        docker compose version >/dev/null 2>&1 || besoin_sudo=1
    fi
    if [ "$besoin_sudo" -eq 1 ]; then
        if ! command -v sudo >/dev/null 2>&1; then
            err "sudo est introuvable : lancez install.sh en root ou installez sudo."
            exit 1
        fi
        SUDO="sudo"
        info "Des privileges administrateur sont necessaires (une seule demande de mot de passe)."
        if ! sudo -v; then
            err "Impossible d'obtenir les droits sudo."
            exit 1
        fi
        # garder le ticket sudo vivant pendant toute l'installation
        ( while kill -0 "$PPID" 2>/dev/null; do sudo -n true 2>/dev/null; sleep 50; done ) >/dev/null 2>&1 &
    else
        info "Machine deja preparee : aucun privilege administrateur necessaire."
    fi
fi

HAS_APT=0
command -v apt-get >/dev/null 2>&1 && HAS_APT=1
APT_UPDATED=0
apt_update() {
    [ "$HAS_APT" -eq 1 ] || return 1
    if [ "$APT_UPDATED" -eq 0 ]; then
        $SUDO env DEBIAN_FRONTEND=noninteractive apt-get update -q >/dev/null 2>&1 || true
        APT_UPDATED=1
    fi
}
apt_install() {
    [ "$HAS_APT" -eq 1 ] || return 1
    apt_update
    $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -q "$@" >/dev/null 2>&1
}
pkg_installed() { dpkg -s "$1" >/dev/null 2>&1; }

# ---------- 1. outils de base ----------
need_pkgs=""
command -v curl    >/dev/null 2>&1 || need_pkgs="$need_pkgs curl"
command -v python3 >/dev/null 2>&1 || need_pkgs="$need_pkgs python3"
command -v openssl >/dev/null 2>&1 || need_pkgs="$need_pkgs openssl"
command -v git     >/dev/null 2>&1 || need_pkgs="$need_pkgs git"
command -v jq      >/dev/null 2>&1 || need_pkgs="$need_pkgs jq"
command -v ss      >/dev/null 2>&1 || need_pkgs="$need_pkgs iproute2"
command -v lspci   >/dev/null 2>&1 || need_pkgs="$need_pkgs pciutils"
[ -f /etc/ssl/certs/ca-certificates.crt ] || need_pkgs="$need_pkgs ca-certificates"
if [ -n "$need_pkgs" ]; then
    info "Installation des outils manquants :$need_pkgs"
    if apt_install $need_pkgs; then ok "Outils installés"; else
        err "Installation impossible de :$need_pkgs"; exit 1; fi
else
    ok "Outils de base présents"
fi

# ---------- 2. Docker Engine ----------
if ! command -v docker >/dev/null 2>&1; then
    info "Docker absent — installation (script officiel get.docker.com, 2 à 5 min)..."
    if curl -fsSL https://get.docker.com -o /tmp/get-docker.sh && $SUDO sh /tmp/get-docker.sh >/tmp/get-docker.log 2>&1; then
        ok "Docker installé"
    else
        err "Échec de l'installation de Docker (journal : /tmp/get-docker.log)"
        tail -15 /tmp/get-docker.log >&2 2>/dev/null
        exit 1
    fi
else
    ok "Docker présent : $(docker --version 2>/dev/null | head -1)"
fi

# ---------- 3. démon Docker ----------
if ! $SUDO docker info >/dev/null 2>&1; then
    info "Démon Docker arrêté — démarrage..."
    $SUDO systemctl enable --now docker >/dev/null 2>&1 || $SUDO service docker start >/dev/null 2>&1 || true
    for _ in $(seq 1 15); do $SUDO docker info >/dev/null 2>&1 && break; sleep 2; done
fi
if $SUDO docker info >/dev/null 2>&1; then
    ok "Démon Docker actif"
    $SUDO systemctl enable docker >/dev/null 2>&1 || true
else
    err "Le démon Docker ne démarre pas. Diagnostic : sudo systemctl status docker"
    exit 1
fi

# ---------- 4. plugin Docker Compose v2 ----------
compose_ok() { $SUDO docker compose version >/dev/null 2>&1; }
if compose_ok; then
    ok "Docker Compose v2 présent : $($SUDO docker compose version 2>/dev/null | head -1)"
else
    info "Plugin « docker compose » v2 absent — installation..."
    # a) paquet cohérent avec l'origine de Docker
    if pkg_installed docker-ce || pkg_installed docker-ce-cli; then
        apt_install docker-compose-plugin || true
    elif pkg_installed docker.io; then
        apt_install docker-compose-v2 || true
    else
        apt_install docker-compose-plugin || apt_install docker-compose-v2 || true
    fi
    # b) repli : binaire officiel, installé pour tout le système
    if ! compose_ok; then
        case "$(uname -m)" in
            x86_64|amd64)  arch=x86_64 ;;
            aarch64|arm64) arch=aarch64 ;;
            armv7l)        arch=armv7 ;;
            *)             arch="" ;;
        esac
        if [ -n "$arch" ]; then
            info "Paquet indisponible — téléchargement du binaire officiel docker compose ($arch)..."
            url="https://github.com/docker/compose/releases/latest/download/docker-compose-linux-$arch"
            if curl -fsSL "$url" -o /tmp/docker-compose.bin; then
                $SUDO mkdir -p /usr/local/lib/docker/cli-plugins
                $SUDO install -m 0755 /tmp/docker-compose.bin /usr/local/lib/docker/cli-plugins/docker-compose
                rm -f /tmp/docker-compose.bin
            fi
        fi
    fi
    if compose_ok; then
        ok "Docker Compose v2 installé : $($SUDO docker compose version 2>/dev/null | head -1)"
    else
        err "Impossible d'installer le plugin docker compose v2 (ni apt ni binaire officiel)."
        exit 1
    fi
fi

# ---------- 5. groupe docker ----------
if [ "$(id -u)" -ne 0 ]; then
    if ! id -nG "$USER" 2>/dev/null | tr ' ' '\n' | grep -qx docker; then
        info "Ajout de $USER au groupe docker..."
        $SUDO groupadd -f docker
        $SUDO usermod -aG docker "$USER"
        ok "$USER ajouté au groupe docker"
    fi
    # le groupe est dans /etc/group mais pas encore actif dans cette session ?
    if ! docker info >/dev/null 2>&1; then
        NEED_SG_DOCKER=1
    fi
fi

# ---------- 6. GPU NVIDIA ----------
has_nvidia_hw=0
if command -v lspci >/dev/null 2>&1 && lspci 2>/dev/null | grep -qi 'nvidia'; then has_nvidia_hw=1; fi
[ -e /dev/nvidia0 ] && has_nvidia_hw=1
command -v nvidia-smi >/dev/null 2>&1 && has_nvidia_hw=1

if [ "$has_nvidia_hw" -eq 0 ]; then
    info "Aucun GPU NVIDIA détecté — la stack tournera en mode sans GPU"
elif ! nvidia-smi >/dev/null 2>&1; then
    warn "Carte NVIDIA détectée mais pilote absent ou inactif."
    do_driver=1
    if [ "$YES_MODE" -ne 1 ] && [ -t 0 ]; then
        read -r -p "Installer le pilote NVIDIA maintenant ? (redémarrage requis ensuite) [O/n] : " ans
        case "${ans:-o}" in [nN]*) do_driver=0 ;; esac
    fi
    if [ "$do_driver" -eq 1 ] && [ "$HAS_APT" -eq 1 ]; then
        apt_install ubuntu-drivers-common || true
        if command -v ubuntu-drivers >/dev/null 2>&1 && $SUDO ubuntu-drivers install >/tmp/nvidia-driver.log 2>&1; then
            ok "Pilote NVIDIA installé"
            NEED_REBOOT=1
        else
            warn "Installation du pilote échouée (journal : /tmp/nvidia-driver.log) — poursuite sans GPU"
        fi
    else
        warn "Poursuite sans GPU"
    fi
else
    ok "GPU NVIDIA : $(nvidia-smi --query-gpu=name,driver_version --format=csv,noheader 2>/dev/null | head -1)"
    if ! $SUDO docker info --format '{{json .Runtimes}}' 2>/dev/null | grep -q '"nvidia"'; then
        info "Installation de nvidia-container-toolkit (accès GPU pour Docker)..."
        if ! command -v nvidia-ctk >/dev/null 2>&1; then
            apt_install gnupg || true
            curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
                | $SUDO gpg --dearmor --yes -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
            curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
                | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
                | $SUDO tee /etc/apt/sources.list.d/nvidia-container-toolkit.list >/dev/null
            APT_UPDATED=0
            apt_install nvidia-container-toolkit || true
        fi
        if command -v nvidia-ctk >/dev/null 2>&1; then
            $SUDO nvidia-ctk runtime configure --runtime=docker >/dev/null 2>&1
            $SUDO systemctl restart docker
            for _ in $(seq 1 15); do $SUDO docker info >/dev/null 2>&1 && break; sleep 2; done
        fi
    fi
    if $SUDO docker info --format '{{json .Runtimes}}' 2>/dev/null | grep -q '"nvidia"'; then
        ok "Runtime NVIDIA configuré dans Docker"
        GPU_OK=1
    else
        warn "Runtime NVIDIA indisponible dans Docker — poursuite sans GPU"
    fi
fi

# ---------- 7. espace disque ----------
free_gb=$(df -Pk . 2>/dev/null | awk 'NR==2 {print int($4/1048576)}')
if [ -n "$free_gb" ] && [ "$free_gb" -lt 40 ]; then
    warn "Espace disque libre faible : ${free_gb} Go (≈40 Go conseillés pour images + modèles)"
fi

emit GPU_OK "$GPU_OK"
emit NEED_REBOOT "$NEED_REBOOT"
emit NEED_SG_DOCKER "$NEED_SG_DOCKER"
ok "Machine prête"
exit 0
