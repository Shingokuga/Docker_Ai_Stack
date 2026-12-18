#!/usr/bin/env bash
# install.sh — Installation de la stack universelle AI
# Point d'entrée unique pour installer la stack : prérequis, configuration, secrets, téléchargement des modèles, démarrage.
# Les paquets système et Docker doivent déjà être installés (voir bootstrap.sh).
#
# Options :
#   --yes          Mode sans interaction (utilise les variables d'environnement BASE_DOMAIN, ADMIN_EMAIL, ENABLE_COMFYUI, GPU_TIER, EXTRACTEUR_PDF)
#   --config-only  S'arrête après la validation de la configuration (ne télécharge, ne crée et ne lance rien d'autre)
#   --no-gpu       MODE TEST (VM sans carte graphique, jamais pour un client) : ne démarre que les services sans GPU,
#                  et AUCUN backend de modèle (ni llama-server, ni vLLM, ni SGLang, ni ComfyUI)
#   --bases-echantillon[=N]  MODE TEST : n'indexe que N % (defaut 5) des documents de chaque base de connaissances
#                  (KB_ECHANTILLON dans .env, garde aussi par ./stack upgrade). Avec --no-gpu : installation bien plus rapide.
#   --acces-distant=<cle.pub>  VOLONTAIRE (avec l'accord du client) : autorise la cle SSH publique de l'exploitant
#                  (restreinte, depuis Tailscale seulement), installe le serveur SSH et Tailscale, pour les mises a jour
#                  a distance (./stack parc maj). Retrait : bash scripts/acces-distant.sh retirer
#   --acces-distant-serveur=<url>  avec --acces-distant : serveur Headscale de l'exploitant (cle d'inscription : TS_AUTHKEY=...)
#   --skip-agents  N'indexe pas les connaissances (installation rapide ; à faire plus tard : ./stack agents)
#   --modules=<choix>  Modules à installer (config/modules.json) : minimal, standard, premium, ou une liste
#                  (ex. images,voix,agent-commercial). Sans cette option : menu à cocher (Espace) ; avec --yes, MODULES
#                  du .env (vide = installation complète historique). Changer plus tard : ./stack modules
info() { echo "ℹ  $*"; }
ok() { echo "✅ $*"; }
warn() { echo "⚠️  $*"; }
err() { echo "❌ $*" >&2; }

YES_MODE=0
CONFIG_ONLY=0
NO_GPU=0
KB_ECHANTILLON=""
ACCES_DISTANT=""
SKIP_AGENTS=0
MODULES_CHOIX=""
MODULES_DONNE=0
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE:-$0}")" && pwd)"
ORIG_ARGS=("$@")
SUDO=""
[ "$(id -u)" -ne 0 ] && SUDO="sudo"
GPU_OK="${PREREQ_GPU_OK:-0}"

# Toute erreur non gérée affiche sa ligne et sa commande (plus jamais d'arrêt muet).
on_error() {
    local code=$? line="$1" cmd="$2"
    echo "" >&2
    err "Installation interrompue (code $code) à la ligne $line de install.sh :"
    err "  $cmd"
    err "Relancez simplement : bash install.sh   (l'installation reprend là où elle s'est arrêtée)"
    exit "$code"
}

parse_args() {
    for arg in "$@"; do
        case "$arg" in
            --yes) YES_MODE=1 ;;
            --config-only) CONFIG_ONLY=1 ;;
            --no-gpu) NO_GPU=1 ;;
            --bases-echantillon) KB_ECHANTILLON=5 ;;
            --bases-echantillon=*) KB_ECHANTILLON="${arg#*=}" ;;
            --acces-distant=*) ACCES_DISTANT="${arg#*=}"; ACCES_DISTANT="${ACCES_DISTANT/#\~/$HOME}"; ACCES_DISTANT=$(realpath -m "$ACCES_DISTANT") ;;
            --acces-distant-serveur=*) export TS_LOGIN_SERVER="${arg#*=}" ;;
            --acces-distant) err "--acces-distant=<fichier .pub> : chemin de la cle publique de l'exploitant"; exit 2 ;;
        --skip-agents) SKIP_AGENTS=1 ;;
            --modules=*) MODULES_CHOIX="${arg#*=}"; MODULES_DONNE=1 ;;
        esac
    done
}

# -------------------------------------------------------
# a) Vérification des prérequis
# -------------------------------------------------------
verify_prereqs() {
    info "Vérification des prérequis système..."

    # Docker
    if ! command -v docker >/dev/null 2>&1; then
        err "docker non trouvé. Lancez bootstrap.sh d'abord."
        exit 1
    fi
    ok "docker trouvé"

    # docker compose v2
    # ATTENTION : ne PAS ecrire `x=$(cmd)` puis `if [ $? -ne 0 ]`.
    # Avec `set -euo pipefail` (active dans main), l affectation echouee ARRETE le script
    # AVANT le test, et `2>&1` avale le message d erreur -> arret muet, exit 1.
    # La forme `if ! x=$(cmd 2>&1); then` teste le statut de l affectation sans declencher set -e.
    local compose_version
    if ! compose_version=$(docker compose version 2>&1); then
        err "docker compose v2 non trouvé ou indisponible : $compose_version"
        err "Sur Ubuntu/Debian, le plugin se pose avec l un de ces paquets :"
        err "  sudo apt install docker-compose-v2      # depot Ubuntu"
        err "  sudo apt install docker-compose-plugin  # depot officiel docker.com"
        err "ou relancez : bash bootstrap.sh (il installe Docker + le plugin compose)."
        exit 1
    fi
    ok "docker compose v2 trouvé : $compose_version"

    # Docker socket reachable
    if ! docker info >/dev/null 2>&1; then
        err "Le démon Docker n'est pas joignable (socket inactif ou permissions)."
        exit 1
    fi
    ok "Docker socket joignable"

    # Groupe docker (exact match, pas de sous-chaîne)
    if [ "$(id -u)" -eq 0 ]; then
        ok "Groupe docker OK (root)"
    elif id -nG | tr ' ' '\n' | grep -qx docker; then
        ok "Groupe docker OK"
    else
        warn "Vous n'êtes pas dans le groupe docker. Lancez bootstrap.sh ou : sudo usermod -aG docker $USER"
    fi

    # FFmpeg (requis par HyperFrames / montage vidéo / audio). Jamais bloquant : un avertissement suffit.
    if ! command -v ffmpeg >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1; then
        warn "ffmpeg non trouvé. Installation automatique..."
        $SUDO apt-get update -qq >/dev/null 2>&1 || true
        $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ffmpeg >/dev/null 2>&1 || true
    fi
    if command -v ffmpeg >/dev/null 2>&1; then
        ok "ffmpeg trouvé : $(ffmpeg -version 2>/dev/null | head -1)"
    else
        warn "ffmpeg absent : HyperFrames et le montage vidéo ne fonctionneront pas. Installation manuelle : sudo apt install ffmpeg"
    fi

    # Git (requis pour les mises à jour)
    if ! command -v git >/dev/null 2>&1; then
        info "git non trouvé. Installation automatique..."
        if command -v apt-get >/dev/null 2>&1; then
            $SUDO apt-get update -qq >/dev/null 2>&1 || true
            $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq git >/dev/null 2>&1 || true
        fi
        if command -v git >/dev/null 2>&1; then
            ok "git installé : $(git --version 2>/dev/null | head -1)"
        else
            err "git non trouvé et l'installation automatique a échoué."
            err "Installez git manuellement : sudo apt install git"
            exit 1
        fi
    else
        ok "git trouvé : $(git --version 2>/dev/null | head -1)"
    fi

    ok "Prérequis vérifiés"
}


# -------------------------------------------------------
# a2) Configuration du dépôt git (pour les mises à jour)
# -------------------------------------------------------
setup_git() {
    info "Configuration du dépôt git..."

    local repo_dir="$REPO_ROOT"
    local git_dir="$repo_dir/.git"

    # Vérifier si c'est déjà un dépôt git
    if [ -d "$git_dir" ]; then
        ok "Dépôt git existant détecté"
        # Vérifier si un remote est configuré
        if git remote list 2>/dev/null | grep -q origin; then
            ok "Remote origin déjà configuré"
            return 0
        fi
    fi

    # Initialiser le dépôt si nécessaire
    if [ ! -d "$git_dir" ]; then
        info "Initialisation du dépôt git..."
        git init -q "$repo_dir" 2>/dev/null || {
            warn "Impossible d'initialiser le dépôt git"
            return 1
        }
    fi

    # Configurer le remote origin
    local repo_url="https://github.com/Shingokuga/Docker_Ai_Stack.git"
    info "Configuration du remote origin : $repo_url"
    git remote add origin "$repo_url" 2>/dev/null ||         git remote set-url origin "$repo_url"

    # Vérifier si on peut se connecter
    if git ls-remote --exit-code "$repo_url" HEAD >/dev/null 2>&1; then
        ok "Connexion au dépôt GitHub réussie"
    else
        warn "Impossible de se connecter au dépôt GitHub (reseau ? token ?)"
        warn "Les mises a jour via ./stack upgrade ne fonctionneront pas tant que la connexion n'est pas etablie."
        warn "Vous pouvez : 1) verifier le reseau 2) configurer un token GitHub 3) attendre la connexion"
    fi

    # Setup git identity si absente
    if [ -z "$(git config user.email 2>/dev/null)" ]; then
        git config user.email "install@stack-universelle.local"
        info "Identite git configuree : install@stack-universelle.local"
    fi

    ok "Configuration git terminee"
}

# -------------------------------------------------------
# b) Détection du palier GPU
# -------------------------------------------------------
detect_gpu_tier() {
    local vram_mb=""

    # Essayer nvidia-smi — capturer dans une variable pour tester le code de retour
    # (ne pas utiliser de pipe car pipefail n'est pas toujours actif)
    local nvidia_output
    if command -v nvidia-smi >/dev/null 2>&1; then
        if nvidia_output=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null) && [ -n "$nvidia_output" ]; then
            vram_mb=$(echo "$nvidia_output" | head -1 | tr -d ' ')
        else
            echo "ℹ  nvidia-smi a échoué — palier S par défaut" >&2
            echo "S"
            return
        fi
    else
        echo "ℹ  nvidia-smi absent — palier S par défaut" >&2
        echo "S"
        return
    fi

    # Vérifier si c'est un nombre valide
    if ! [ "$vram_mb" -gt 0 ] 2>/dev/null; then
        # Retirer les unités éventuelles (MiB)
        if [ -n "$vram_mb" ]; then
            vram_mb=$(echo "$vram_mb" | tr -d 'MiB' | tr -d ' ')
        fi
        if ! [ "$vram_mb" -gt 0 ] 2>/dev/null; then
            # Fallback sur /proc/meminfo
            if [ -f /proc/meminfo ]; then
                local mem_kb
                mem_kb=$(/usr/bin/grep -m1 '^MemTotal:' /proc/meminfo | /usr/bin/awk '{print $2}')
                if [ -n "$mem_kb" ]; then
                    vram_mb=$(( mem_kb / 1024 ))
                    echo "ℹ  Mémoire système détectée : ${vram_mb} MB" >&2
                fi
            fi
        fi
    else
        echo "ℹ  VRAM détectée : ${vram_mb} MB" >&2
    fi

    # Si toujours pas de valeur, palier S
    if ! [ "$vram_mb" -gt 0 ] 2>/dev/null; then
        echo "ℹ  Impossible de détecter la mémoire — palier S par défaut" >&2
        echo "S"
        return
    fi

    # Paliers : L ≥ 24 Go, M ≥ 8 Go, sinon S
    if [ "$vram_mb" -ge 24576 ]; then
        echo "ℹ  Palier GPU détecté : L (≥24 Go)" >&2
        echo "L"
    elif [ "$vram_mb" -ge 8192 ]; then
        echo "ℹ  Palier GPU détecté : M (8 à 24 Go)" >&2
        echo "M"
    else
        echo "ℹ  Palier GPU détecté : S (<8 Go)" >&2
        echo "S"
    fi
}

# -------------------------------------------------------
# Helpers: read/write .env safely (no sed, no string concat)
# -------------------------------------------------------
get_env() {
    local key="$1"
    local val=""
    if [ -f .env ]; then
        # `|| val=""` : une clé absente ne doit pas arrêter le script (set -e + pipefail)
        val=$(/usr/bin/grep -m1 "^${key}=" .env 2>/dev/null | /usr/bin/cut -d'=' -f2-) || val=""
    fi
    echo "$val"
}

set_env() {
    local key="$1"
    local value="$2"
    # Pass value via environment variable to avoid shell injection
    ENV_SET_KEY="$key" ENV_SET_VALUE="$value" python3 -c '
import os
key = os.environ["ENV_SET_KEY"]
value = os.environ["ENV_SET_VALUE"]
path = ".env"
lines = []
found = False
if os.path.exists(path):
    with open(path, "r") as f:
        for line in f:
            if line.startswith(key + "="):
                lines.append(f"{key}={value}\n")
                found = True
            else:
                lines.append(line)
if not found:
    lines.append(f"{key}={value}\n")
with open(path, "w") as f:
    f.writelines(lines)
'
}

# -------------------------------------------------------
# b2) Compute services without GPU (for --no-gpu mode)
# -------------------------------------------------------
non_gpu_services() {
    # Returns sorted list of services that neither require GPU nor depend (transitively) on GPU services
    # Tous les profils sont listes (comfyui, llamacpp, vllm) : un service sous profil
    # doit etre vu ici, sinon il serait compte a tort comme « sans GPU ».
    ./stack --profile comfyui --profile llamacpp --profile vllm --profile sglang --profile basalt config --format json 2>/dev/null | python3 -c '
import json, sys

raw = sys.stdin.read()
try:
    config = json.loads(raw)
except json.JSONDecodeError as e:
    sys.stderr.write(f"parse error: {e}\n")
    sys.exit(1)

services = config.get("services", {})

# Profils reserves aux services GPU (chat GPU, ComfyUI) : sans carte ils ne demarrent pas.
# llama-server n a pas de reservation GPU explicite : sans cette regle il serait classe sans GPU.
GPU_PROFILES = {"llamacpp", "vllm", "vllm-b12x", "sglang", "basalt", "comfyui"}

def has_gpu(svc):
    if GPU_PROFILES & set(svc.get("profiles") or []):
        return True
    try:
        devices = svc["deploy"]["resources"]["reservations"]["devices"]
    except (KeyError, TypeError):
        return False
    return len(devices) > 0

# Identify direct GPU services
gpu_services = set()
for name, svc in services.items():
    if has_gpu(svc):
        gpu_services.add(name)

# Transitively mark services that depend on GPU services
marked = set(gpu_services)
changed = True
while changed:
    changed = False
    for name, svc in services.items():
        if name in marked:
            continue
        deps = svc.get("depends_on", {})
        if isinstance(deps, list):
            dep_names = deps
        else:
            dep_names = list(deps.keys())
        for dep in dep_names:
            if dep in marked:
                marked.add(name)
                changed = True
                break

# Backends de modeles (llama.cpp, vLLM, SGLang, ComfyUI) : sans carte graphique ils ne servent a rien et echouent
# au demarrage (aucun modele), meme sans reservation du GPU dans le compose.
MODELES = {"llama-server", "llama-spark", "llama-vision", "vllm", "vllm-b12x", "vllm-inkling", "sglang", "basalt", "comfyui"}
result = sorted(s for s in services if s not in marked and s not in MODELES)
for s in result:
    print(s)
'
}

# -------------------------------------------------------
# c) Questions interactives ou mode --yes
# -------------------------------------------------------
# Token Hugging Face (diarisation pyannote) : saisie MASQUEE, jamais affichee ni journalisee.
# Ecrit dans .env (droits 600). Deja renseigne : aucune nouvelle question.
ask_hf_token() {
    local existant
    existant=$(get_env HUGGING_FACE_TOKEN)
    if [ -n "${HUGGING_FACE_TOKEN:-}" ]; then
        set_env HUGGING_FACE_TOKEN "$HUGGING_FACE_TOKEN"
    elif [ -z "$existant" ] && [ $YES_MODE -eq 0 ]; then
        echo ""
        info "Diarisation des locuteurs (pyannote) : token Hugging Face requis."
        info "  1. Creez un token (droit lecture) : https://huggingface.co/settings/tokens"
        info "  2. Acceptez les conditions de pyannote/speaker-diarization-3.1 et de pyannote/segmentation-3.0"
        info "  Entree sans rien saisir = passer (la diarisation restera desactivee)."
        local saisie=""
        read -r -s -p "Token Hugging Face (saisie masquee) : " saisie || true
        echo ""
        if [ -n "$saisie" ]; then
            if [[ "$saisie" =~ ^hf_[A-Za-z0-9]{20,}$ ]]; then
                set_env HUGGING_FACE_TOKEN "$saisie"
                ok "Token enregistre dans .env (droits 600, non affiche)"
            else
                warn "Format inattendu (un token commence par hf_) : token non enregistre."
            fi
        fi
        saisie=""
    fi
    if [ -f .env ]; then chmod 600 .env; fi
}

# Reglages passes par l'environnement (ex. VLLM_MAX_MODEL_LEN=131072 bash install.sh) : ecrits dans .env
# pour que chaque client ait son contexte sans modifier un fichier suivi par git.
apply_env_overrides() {
    local v
    if [ -n "${VLLM_MAX_MODEL_LEN:-}" ]; then
        if [[ "$VLLM_MAX_MODEL_LEN" =~ ^[0-9]+$ ]] && [ "$VLLM_MAX_MODEL_LEN" -ge 2048 ]; then
            set_env VLLM_MAX_MODEL_LEN "$VLLM_MAX_MODEL_LEN"
            ok "Contexte vLLM fixe a $VLLM_MAX_MODEL_LEN tokens (VLLM_MAX_MODEL_LEN)"
        else
            warn "VLLM_MAX_MODEL_LEN invalide ($VLLM_MAX_MODEL_LEN) : valeur du .env conservee"
        fi
    fi
    for v in VLLM_MAX_NUM_SEQS; do
        if [ -n "${!v:-}" ] && [[ "${!v}" =~ ^[0-9]+$ ]]; then set_env "$v" "${!v}"; fi
    done
}

# Modules : menu a cocher (scripts/modules.py), ou --modules=, ou MODULES du .env (mode --yes).
choisir_modules() {
    local sans_gpu=""
    [ $NO_GPU -eq 1 ] && sans_gpu="--sans-gpu"
    if [ $MODULES_DONNE -eq 1 ]; then
        # valide le choix tout de suite (module inconnu -> arret avant toute modification)
        MODULES="$MODULES_CHOIX" python3 -c 'import os,sys; sys.path.insert(0,"scripts"); import modules as m; m.developper(os.environ["MODULES"])' \
            || { err "--modules=$MODULES_CHOIX : module inconnu (liste : ./stack modules liste)"; exit 2; }
        return 0
    fi
    if [ $YES_MODE -eq 1 ]; then
        MODULES_CHOIX=$(get_env MODULES)
        return 0
    fi
    local fichier
    fichier=$(mktemp)
    info "Choix des modules : cochez avec Espace, validez avec Entrée (m / s / p : minimal, standard, premium)."
    if python3 scripts/modules.py menu --sortie "$fichier" $sans_gpu; then
        MODULES_CHOIX=$(head -n1 "$fichier")
    else
        MODULES_CHOIX=$(get_env MODULES)
        warn "Menu des modules annule : ${MODULES_CHOIX:-installation complete} conserve."
    fi
    rm -f "$fichier"
}

ask_config() {
    info "Configuration de la stack..."

    # Domaine
    local env_base_domain
    env_base_domain=$(get_env BASE_DOMAIN)
    if [ $YES_MODE -eq 1 ]; then
        BASE_DOMAIN="${BASE_DOMAIN:-${env_base_domain:-local}}"
    else
        local domain_hint="${env_base_domain:-local}"
        info "Entrez le domaine de base (ex: exemple.com) ou 'local' (adresses chat-ai.local, etc. ; voir le conseil /etc/hosts affiché à la fin) :"
        read -r -e -p "Domaine (${domain_hint}) : " -i "$domain_hint" BASE_DOMAIN
    fi

    # Email admin
    local env_admin_email
    env_admin_email=$(get_env WEBUI_ADMIN_EMAIL)
    if [ $YES_MODE -eq 1 ]; then
        ADMIN_EMAIL="${ADMIN_EMAIL:-${env_admin_email:-admin@stack.local}}"
    else
        local email_hint="${env_admin_email:-admin@stack.local}"
        info "Entrez l'email de l'administrateur pour Open WebUI et Langfuse :"
        read -r -e -p "Email admin (${email_hint}) : " -i "$email_hint" ADMIN_EMAIL
    fi

    # Modules (config/modules.json) : menu a cocher, ou --modules=, ou MODULES du .env en mode --yes.
    # Vide = installation complete historique (anciennes questions ComfyUI et PDF ci-dessous).
    choisir_modules
    if [ -n "$MODULES_CHOIX" ]; then
        local actifs
        actifs=",$(MODULES="$MODULES_CHOIX" python3 -c 'import os,sys; sys.path.insert(0,"scripts"); import modules as m; print(",".join(sorted(m.developper(os.environ["MODULES"]) or [])))'),"
        if [[ "$actifs" == *,images,* ]] && [ $NO_GPU -eq 0 ]; then COMFYUI_ENABLED=1; else COMFYUI_ENABLED=0; fi
        if [[ "$actifs" == *,lecture-vision,* ]] && [ $NO_GPU -eq 0 ]; then EXTRACTEUR_PDF=vlm; else EXTRACTEUR_PDF=docling; fi
    fi

    # ComfyUI
    local env_compose_profiles
    env_compose_profiles=$(get_env COMPOSE_PROFILES)
    local comfyui_hint="non"
    # Jeton exact : COMPOSE_PROFILES=vllm,comfyui doit aussi compter comme ComfyUI actif.
    if [[ ",$env_compose_profiles," == *,comfyui,* ]]; then
        comfyui_hint="oui"
    fi
    if [ -n "$MODULES_CHOIX" ]; then
        :  # deja decide par les modules
    elif [ $YES_MODE -eq 1 ]; then
        if [ "${ENABLE_COMFYUI:-}" = "1" ] || [ "${ENABLE_COMFYUI:-}" = "true" ]; then
            COMFYUI_ENABLED=1
        elif [ "${ENABLE_COMFYUI:-}" = "0" ] || [ "${ENABLE_COMFYUI:-}" = "false" ]; then
            COMFYUI_ENABLED=0
        else
            if [[ ",$env_compose_profiles," == *,comfyui,* ]]; then
                COMFYUI_ENABLED=1
            else
                COMFYUI_ENABLED=0
            fi
        fi
    elif [ $NO_GPU -eq 1 ]; then
        # sans GPU : ComfyUI n a pas de sens, on ne pose pas la question
        COMFYUI_ENABLED=0
    else
        info "Installer ComfyUI ? (~41 Go de modèles supplémentaires)"
        read -r -p "ComfyUI (oui/non) [${comfyui_hint}] : " COMFYUI_ENABLED
        COMFYUI_ENABLED="${COMFYUI_ENABLED:-$comfyui_hint}"
        if [[ "${COMFYUI_ENABLED,,}" =~ ^(o|oui|y|yes|1|true)$ ]]; then
            COMFYUI_ENABLED=1
        else
            COMFYUI_ENABLED=0
        fi
    fi

    # Lecture des PDF des bases de connaissances : Docling (classique, sans GPU) ou modele de chat en vision (page par page)
    local env_pdf
    env_pdf=$(get_env EXTRACTEUR_PDF)
    if [ -n "$MODULES_CHOIX" ]; then
        :  # deja decide par les modules (lecture-vision -> vlm)
    elif [ $YES_MODE -eq 1 ]; then
        EXTRACTEUR_PDF="${EXTRACTEUR_PDF:-${env_pdf:-docling}}"
    elif [ $NO_GPU -eq 1 ]; then
        EXTRACTEUR_PDF="docling"
    else
        local pdf_hint="${env_pdf:-docling}"
        info "Lecture des PDF : docling (extraction classique, rapide) ou vlm (le modele de chat lit chaque page : plus fidele sur les tableaux et captures d'ecran, ~3 s de GPU par page)"
        read -r -p "PDF (docling/vlm) [${pdf_hint}] : " EXTRACTEUR_PDF
        EXTRACTEUR_PDF="${EXTRACTEUR_PDF:-$pdf_hint}"
    fi
    EXTRACTEUR_PDF=$(echo "$EXTRACTEUR_PDF" | tr '[:upper:]' '[:lower:]')
    if [ "$EXTRACTEUR_PDF" != "vlm" ]; then
        EXTRACTEUR_PDF="docling"
    fi

    # Backend du modele de chat : vLLM (NVIDIA) ou llama.cpp (GGUF)
    local env_llm_backend
    env_llm_backend=$(get_env LLM_BACKEND)
    local llm_hint="llamacpp"
    if [ "$env_llm_backend" = "vllm" ]; then
        llm_hint="vllm"
    fi
    if [ $YES_MODE -eq 1 ]; then
        if [ "${ENABLE_VLLM:-}" = "1" ] || [ "${ENABLE_VLLM:-}" = "true" ]; then
            LLM_BACKEND="vllm"
        elif [ "${ENABLE_VLLM:-}" = "0" ] || [ "${ENABLE_VLLM:-}" = "false" ]; then
            LLM_BACKEND="llamacpp"
        else
            # .env peut ne pas encore exister (première installation) : on retombe sur
            # llamacpp. Sans ce défaut, LLM_BACKEND restait vide, et COMPOSE_PROFILES aussi.
            LLM_BACKEND="${env_llm_backend:-llamacpp}"
        fi
    elif [ $NO_GPU -eq 1 ]; then
        # sans GPU : pas de chat local (decision du 29/11), donc pas de question sur le backend
        LLM_BACKEND="llamacpp"
    else
        info "Backend du modele de chat :"
        info "  vllm     : serveur NVIDIA (MTP, prefix caching, requetes concurrentes) - recommande"
        info "  llamacpp : llama.cpp sur GGUF, plus sobre en VRAM"
        read -r -p "Backend (vllm/llamacpp) [${llm_hint}] : " LLM_BACKEND
        LLM_BACKEND="${LLM_BACKEND:-$llm_hint}"
        if [[ "${LLM_BACKEND,,}" =~ ^(v|vllm|1|true|oui|yes)$ ]]; then
            LLM_BACKEND="vllm"
        else
            LLM_BACKEND="llamacpp"
        fi
    fi
    if [ "$LLM_BACKEND" = "vllm" ] && [ "$NO_GPU" -eq 1 ]; then
        warn "Mode --no-gpu : vLLM necessite une carte NVIDIA, retour au backend llama.cpp."
        LLM_BACKEND="llamacpp"
    fi

    # GPU Tier
    if [ $NO_GPU -eq 1 ]; then
        GPU_TIER="S"
        info "Mode --no-gpu : GPU_Tier forcé à S"
    else
        local env_gpu_tier
        env_gpu_tier=$(get_env GPU_TIER)
        if [ $YES_MODE -eq 1 ]; then
            if [ -n "${GPU_TIER:-}" ]; then
                : # Use env var
            elif [ -n "$env_gpu_tier" ]; then
                GPU_TIER="$env_gpu_tier"
            else
                GPU_TIER=$(detect_gpu_tier)
            fi
        else
            local detected
            if [ -n "$env_gpu_tier" ]; then
                detected="$env_gpu_tier"
            else
                detected=$(detect_gpu_tier)
            fi
            info "Palier GPU détecté : $detected"
            read -r -e -p "Palier GPU (M/S/L) — S=<8Go, M=8-24Go, L=≥24Go : " -i "$detected" GPU_TIER
        fi
        GPU_TIER=$(echo "$GPU_TIER" | tr '[:lower:]' '[:upper:]')
        while [[ "$GPU_TIER" != "S" && "$GPU_TIER" != "M" && "$GPU_TIER" != "L" ]]; do
            if [ $YES_MODE -eq 1 ]; then
                warn "GPU_Tier invalide ($GPU_TIER) — forcé à S"
                GPU_TIER="S"
                break
            fi
            warn "Palier GPU invalide : $GPU_TIER (doit être S, M ou L)"
            read -r -e -p "Palier GPU (M/S/L) — S=<8Go, M=8-24Go, L=≥24Go : " -i "S" GPU_TIER
            GPU_TIER=$(echo "$GPU_TIER" | tr '[:lower:]' '[:upper:]')
        done
    fi
}

# -------------------------------------------------------
# d) Création de .env et génération des secrets
# -------------------------------------------------------
create_env() {
    if [ -f .env ]; then
        info ".env existe déjà — mise à jour de la configuration..."
        # Ajoute les clés apparues dans .env.example depuis la création du .env
        # (ex. RAG_*, PORTAINER_ADMIN_*, HTTPS_PORT_SUFFIX) : sans cela un .env
        # d une installation antérieure resterait incomplet.
        local added=0 line k
        while IFS= read -r line; do
            case "$line" in ''|'#'*) continue ;; esac
            case "$line" in *=*) ;; *) continue ;; esac
            k="${line%%=*}"
            if ! grep -qE "^${k}=" .env; then
                printf '%s\n' "$line" >> .env
                added=$((added + 1))
            fi
        done < .env.example
        [ "$added" -gt 0 ] && ok "$added variable(s) ajoutée(s) au .env (nouvelles dans .env.example)"
    else
        info "Copie de .env.example vers .env"
        cp .env.example .env
    fi

    # Écrire les réponses dans .env de manière sécurisée
    set_env BASE_DOMAIN "$BASE_DOMAIN"
    set_env WEBUI_ADMIN_EMAIL "$ADMIN_EMAIL"
    set_env LANGFUSE_INIT_USER_EMAIL "$ADMIN_EMAIL"
    set_env GPU_TIER "$GPU_TIER"
    set_env NO_GPU "$NO_GPU"
    [ -n "${KB_ECHANTILLON:-}" ] && set_env KB_ECHANTILLON "$KB_ECHANTILLON"
    set_env EXTRACTEUR_PDF "$EXTRACTEUR_PDF"
    set_env LLM_BACKEND "$LLM_BACKEND"
    if [ "$LLM_BACKEND" = "vllm" ]; then
        set_env LLM_API_BASE "http://vllm:8000/v1"
        # llama.cpp reste un repli, mais sur CPU : la VRAM revient entiere a vLLM.
        set_env LLAMA_NGL "0"
    else
        set_env LLM_API_BASE "http://llama-server:8080/v1"
        set_env LLAMA_NGL "99"
    fi
    # Profils compose : un seul backend de chat actif (aucun sans GPU), plus ComfyUI si demande (GPU).
    if [ $NO_GPU -eq 1 ]; then
        COMFYUI_ENABLED=0
    fi
    local profiles=""
    if [ $NO_GPU -eq 0 ]; then
        profiles="$LLM_BACKEND"
    fi
    if [ "$COMFYUI_ENABLED" -eq 1 ]; then
        profiles="${profiles:+$profiles,}comfyui"
    fi
    # Voix francaise NeuTTS (studio video) : le paquet neutts n'existe que pour x86_64
    if [ "$(uname -m)" = "x86_64" ]; then
        profiles="${profiles:+$profiles,}voix-fr"
    fi
    # Bac a sable de code (Open Terminal, administrateur seul) : actif par defaut
    profiles="${profiles:+$profiles,}terminal"
    set_env TERMINAL_PROFIL propose
    set_env COMPOSE_PROFILES "$profiles"
    # Modules : recalcule les profils qu'ils gerent (images, voix, n8n, supervision...) et leurs reglages ;
    # sans choix (installation historique), ajoute les profils des services autrefois toujours demarres.
    if [ -n "$MODULES_CHOIX" ]; then
        local sg=""
        [ $NO_GPU -eq 1 ] && sg="--sans-gpu"
        python3 scripts/modules.py appliquer "$MODULES_CHOIX" $sg
    else
        python3 scripts/modules.py migrer
    fi
    COMPOSE_PROFILES=$(get_env COMPOSE_PROFILES)

    # Sélection des modèles via download-models.sh --select-only
    info "Sélection des modèles selon GPU_TIER=$GPU_TIER..."
    if ! bash download-models.sh --select-only; then
        err "Sélection des modèles échouée (download-models.sh --select-only)."
        exit 1
    fi

    # Le backend peut avoir changé pendant la sélection (repli llama.cpp si aucun modèle
    # vLLM ne tient sur la carte) : on relit ce qui a été réellement écrit.
    LLM_BACKEND=$(get_env LLM_BACKEND "$LLM_BACKEND")
    COMPOSE_PROFILES=$(get_env COMPOSE_PROFILES "$COMPOSE_PROFILES")

    # Lire les modèles sélectionnés dans .env
    LLM_GGUF=$(/usr/bin/grep -m1 '^LLM_GGUF=' .env | /usr/bin/cut -d'=' -f2-)
    LLM_MMPROJ=$(/usr/bin/grep -m1 '^LLM_MMPROJ=' .env | /usr/bin/cut -d'=' -f2-)

    # Générer les secrets si nécessaire
    if [ -f scripts/gen-secrets.sh ]; then
        info "Génération des secrets..."
        bash scripts/gen-secrets.sh
        ok "Secrets générés"
        chmod 600 .env
        python3 scripts/controle-secrets.py || warn "Secrets à corriger dans .env (voir ci-dessus) avant d'ouvrir l'instance"
    else
        warn "scripts/gen-secrets.sh manquant — secrets non générés"
    fi

    # Récapitulatif
    echo ""
    echo "=============================================="
    echo "Récapitulatif de configuration"
    echo "=============================================="
    echo "Domaine : $BASE_DOMAIN"
    echo "Email admin : $ADMIN_EMAIL"
    echo "Palier GPU : $GPU_TIER"
    if [ $NO_GPU -eq 1 ]; then
        echo "Chat : aucun (pas de GPU)"
    else
        echo "Backend du chat : $LLM_BACKEND"
    fi
    if [ $NO_GPU -eq 1 ]; then
        :
    elif [ "$LLM_BACKEND" = "vllm" ]; then
        # vLLM : modèle safetensors choisi selon la carte (budget = 60 % de la VRAM), pas un GGUF.
        # Guillemets DOUBLES : avec des guillemets simples, $vllm_opts et $vram_gb seraient
        # passes en litteral a python3, qui rejette alors l argument inconnu (recapitulatif vide).
        local vram_gb vllm_opts="--dry-run"
        vram_gb=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | head -1 | LC_ALL=C awk '{print $1 * 1048576 / 1e9}' 2>/dev/null || echo "")
        # if et non [ ] && : sous set -e, un test vide termine le script
        if [ -n "$vram_gb" ]; then vllm_opts="$vllm_opts --vram-gb $vram_gb"; fi
        if [ "$COMFYUI_ENABLED" -eq 1 ]; then vllm_opts="$vllm_opts --comfyui"; else vllm_opts="$vllm_opts --no-comfyui"; fi
        echo "Modèle LLM : $(python3 scripts/download-vllm-model.py $vllm_opts 2>/dev/null | /usr/bin/grep 'Modele retenu' | /usr/bin/sed 's/^i  Modele retenu : //' || true)"
        echo "(le GGUF $LLM_GGUF ne sert qu'au repli llama.cpp)"
    else
        echo "Modèle LLM : $LLM_GGUF"
        echo "Modèle vision : $LLM_MMPROJ"
    fi
    echo "ComfyUI : $([ "$COMFYUI_ENABLED" -eq 1 ] && echo "activé" || echo "désactivé")"
    echo "Modules : $(get_env MODULES)"
    [ -n "$(get_env MODULES)" ] || echo "          (vide : installation complète historique)"
    echo "COMPOSE_PROFILES : $COMPOSE_PROFILES"
    echo "=============================================="
    echo ""

    if [ $YES_MODE -eq 0 ]; then
        read -r -p "Confirmez-vous cette configuration ? (o/n) : " confirm
        case "$confirm" in
            [oO]|yes|Yes|YES) ;;
            *)
                err "Installation annulée par l'utilisateur."
                exit 1
                ;;
        esac
    fi

    if [ $NO_GPU -eq 1 ]; then
        echo ""
        echo "Mode sans GPU : seuls llama-server (modèle de chat) et comfyui (images) ne sont pas démarrés."
        echo "  Whisper, Kokoro, Docling, embeddings et reranker tournent sur CPU : bases de connaissances,"
        echo "  transcription et voix restent disponibles. Il n'y a simplement pas de modèle de chat local."
        echo ""
    fi
}

# -------------------------------------------------------
# a0) Préparation automatique de la machine (Docker, compose v2, groupe, GPU)
# -------------------------------------------------------
run_prereqs() {
    if [ "${SKIP_PREREQS:-0}" = "1" ]; then
        info "Préparation machine déjà faite (relance avec le groupe docker actif)"
    else
        info "Préparation de la machine (installe ou répare ce qui manque)..."
        local out
        out=$(mktemp)
        if ! YES_MODE=$YES_MODE bash "$REPO_ROOT/scripts/ensure-prereqs.sh" "$out"; then
            rm -f "$out"
            err "La préparation de la machine a échoué (voir le message ci-dessus)."
            exit 1
        fi
        local need_reboot=0 need_sg=0
        GPU_OK=$(/usr/bin/grep -m1 '^GPU_OK=' "$out" | cut -d= -f2) || GPU_OK=0
        need_reboot=$(/usr/bin/grep -m1 '^NEED_REBOOT=' "$out" | cut -d= -f2) || need_reboot=0
        need_sg=$(/usr/bin/grep -m1 '^NEED_SG_DOCKER=' "$out" | cut -d= -f2) || need_sg=0
        rm -f "$out"

        if [ "${need_reboot:-0}" = "1" ]; then
            echo ""
            ok "Pilote NVIDIA installé. Redémarrez l'ordinateur, puis relancez : bash install.sh"
            exit 0
        fi
        if [ "${need_sg:-0}" = "1" ] && [ "${INSTALL_REEXEC:-0}" != "1" ]; then
            info "Relance de l'installation avec le groupe docker actif (pas besoin de se reconnecter)..."
            local cmd
            cmd="INSTALL_REEXEC=1 SKIP_PREREQS=1 PREREQ_GPU_OK=${GPU_OK:-0} bash $(printf '%q' "$REPO_ROOT/install.sh")"
            local a
            for a in "${ORIG_ARGS[@]+"${ORIG_ARGS[@]}"}"; do cmd="$cmd $(printf '%q' "$a")"; done
            trap - ERR
            exec sg docker -c "$cmd"
        fi
    fi

    if [ "$NO_GPU" -eq 0 ] && [ "${GPU_OK:-0}" != "1" ]; then
        warn "GPU NVIDIA non utilisable par Docker : installation en mode SANS GPU"
        warn "(chat, voix, documents et RAG GPU désactivés ; relancez install.sh une fois le GPU prêt)"
        NO_GPU=1
    fi
}

# -------------------------------------------------------
# d2) Ports HTTP/HTTPS : repli automatique si 80/443 sont déjà pris
# -------------------------------------------------------
port_in_use() {
    ss -Hltn 2>/dev/null | awk '{print $4}' | /usr/bin/grep -Eq "[:.]$1\$"
}
port_is_ours() {
    local proj
    proj=$(get_env COMPOSE_PROJECT_NAME); proj="${proj:-ustack}"
    docker ps --filter "label=com.docker.compose.project=$proj" --format '{{.Ports}}' 2>/dev/null \
        | /usr/bin/grep -Eq ":$1->"
}
pick_port() {
    local p
    for p in "$@"; do
        if ! port_in_use "$p" || port_is_ours "$p"; then
            echo "$p"
            return 0
        fi
    done
    return 1
}
port_owner() {
    $SUDO ss -Hltnp "sport = :$1" 2>/dev/null | /usr/bin/grep -o 'users:(("[^"]*"' | head -1 | cut -d'"' -f2
}
choose_ports() {
    local want_http want_https http https
    want_http=$(get_env HTTP_PORT);   want_http="${want_http:-80}"
    want_https=$(get_env HTTPS_PORT); want_https="${want_https:-443}"

    if ! http=$(pick_port "$want_http" 80 8080 8081 8082 8880 18080); then
        err "Aucun port HTTP libre trouvé (essayés : 80 8080 8081 8082 8880 18080)."
        exit 1
    fi
    if ! https=$(pick_port "$want_https" 443 8443 8444 8445 9443 18443); then
        err "Aucun port HTTPS libre trouvé (essayés : 443 8443 8444 8445 9443 18443)."
        exit 1
    fi
    if [ "$http" != "$want_http" ]; then
        warn "Port $want_http déjà utilisé par « $(port_owner "$want_http" || true) » : la stack utilisera le port $http"
    fi
    if [ "$https" != "$want_https" ]; then
        warn "Port $want_https déjà utilisé par « $(port_owner "$want_https" || true) » : la stack utilisera le port $https"
    fi
    set_env HTTP_PORT "$http"
    set_env HTTPS_PORT "$https"
    if [ "$https" = "443" ]; then
        set_env HTTPS_PORT_SUFFIX ""
    else
        set_env HTTPS_PORT_SUFFIX ":$https"
    fi
    ok "Ports retenus : HTTP $http, HTTPS $https"
}

# -------------------------------------------------------
# d3) Noms locaux (*.local) dans /etc/hosts — bloc idempotent
# -------------------------------------------------------
setup_local_hosts() {
    local dom
    dom=$(get_env BASE_DOMAIN)
    # vrai domaine (ex. ai.client.fr) : c'est le DNS qui s'en charge
    if [[ "$dom" == *.* ]] && [[ "$dom" != *.local ]]; then
        return 0
    fi
    [ -f caddy/hostnames.txt ] || return 0
    local names="" h
    while IFS= read -r h || [ -n "$h" ]; do
        [ -z "$h" ] && continue
        [[ "$h" =~ ^# ]] && continue
        names="$names $h.$dom"
    done < caddy/hostnames.txt
    local line="127.0.0.1$names"
    if /usr/bin/grep -qxF "$line" /etc/hosts; then
        ok "Noms locaux déjà présents dans /etc/hosts"
        return 0
    fi
    local tmp
    tmp=$(mktemp)
    awk '/^# >>> stack-universelle/{skip=1} !skip{print} /^# <<< stack-universelle/{skip=0}' /etc/hosts > "$tmp"
    printf '# >>> stack-universelle (géré par install.sh)\n%s\n# <<< stack-universelle\n' "$line" >> "$tmp"
    cat "$tmp" | $SUDO tee /etc/hosts >/dev/null
    rm -f "$tmp"
    ok "Noms locaux ajoutés à /etc/hosts ($dom)"
}

# -------------------------------------------------------
# e) Validation de la configuration
# -------------------------------------------------------
validate_config() {
    info "Validation de la configuration..."

    # Vérifier que les variables obligatoires ne sont pas vides
    local missing=0
    if [ -z "$BASE_DOMAIN" ]; then missing=1; fi
    if [ -z "$ADMIN_EMAIL" ]; then missing=1; fi
    if [ -z "$GPU_TIER" ]; then missing=1; fi
    if [ -z "$LLM_GGUF" ]; then missing=1; fi

    if [ $missing -eq 1 ]; then
        err "Une ou plusieurs variables obligatoires sont vides."
        exit 1
    fi

    # Vérifier la syntaxe du compose
    if ! docker compose --env-file versions.env --env-file .env config -q; then
        err "La configuration compose est invalide. Vérifiez les variables d'environnement."
        exit 1
    fi
    ok "Configuration valide"
    return 0
}

# -------------------------------------------------------
# f) Téléchargement des modèles
# -------------------------------------------------------
download_models() {
    # data/ peut avoir été créé par root (bind mount Docker d'un essai précédent) : on le reprend
    local data_dir
    data_dir=$(get_env DATA_DIR); data_dir="${data_dir:-./data}"
    $SUDO mkdir -p "$data_dir/models"
    $SUDO chown "$(id -u):$(id -g)" "$data_dir" "$data_dir/models"

    if [ $NO_GPU -eq 1 ]; then
        info "Mode --no-gpu : pas de modèle de chat ; téléchargement des modèles RAG (CPU)"
        bash download-models.sh --rag-only || warn "Modèles RAG incomplets : relancez bash install.sh"
        return 0
    fi
    if [ -f download-models.sh ]; then
        info "Téléchargement des modèles..."
        if ! bash download-models.sh; then
            err "Téléchargement des modèles échoué. Vérifiez que tous les fichiers sont présents."
            exit 1
        fi
        ok "Modèles téléchargés"
    else
        warn "download-models.sh manquant — téléchargement des modèles ignoré"
    fi
}

# -------------------------------------------------------
# g) Création des répertoires de données
# -------------------------------------------------------
create_data_dirs() {
    info "Création des répertoires de données..."

    local run_as=""
    if [ "$(id -u)" -ne 0 ]; then
        run_as="sudo"
    fi

    local DATA_DIR="$(get_env DATA_DIR)"
    if [ -z "$DATA_DIR" ]; then
        DATA_DIR="./data"
    fi
    # Chemin relatif → racine du dépôt
    if [[ "$DATA_DIR" != /* ]]; then
        DATA_DIR="$REPO_ROOT/$DATA_DIR"
    fi
    export DATA_DIR

    $run_as mkdir -p "$DATA_DIR"
    $run_as mkdir -p "$DATA_DIR/postgres"
    $run_as chown -R 999:999 "$DATA_DIR/postgres"
    $run_as mkdir -p "$DATA_DIR/redis"
    $run_as mkdir -p "$DATA_DIR/qdrant"
    $run_as mkdir -p "$DATA_DIR/ollama"
    $run_as mkdir -p "$DATA_DIR/models"
    $run_as mkdir -p "$DATA_DIR/open-webui"
    $run_as mkdir -p "$DATA_DIR/n8n"
    $run_as chown -R 1000:1000 "$DATA_DIR/n8n"
    $run_as mkdir -p "$DATA_DIR/n8n_shared"
    $run_as chown -R 1000:1000 "$DATA_DIR/n8n_shared"
    $run_as mkdir -p "$DATA_DIR/portainer"
    $run_as mkdir -p "$DATA_DIR/caddy"
    $run_as mkdir -p "$DATA_DIR/whisper"
    $run_as chown -R 1000:1000 "$DATA_DIR/whisper"
    $run_as mkdir -p "$DATA_DIR/stt"
    $run_as chown -R 1000:1000 "$DATA_DIR/stt"
    $run_as mkdir -p "$DATA_DIR/tts"
    $run_as chown -R 1000:1000 "$DATA_DIR/tts"
    $run_as mkdir -p "$DATA_DIR/clickhouse/data"
    $run_as chown -R 101:101 "$DATA_DIR/clickhouse/data"
    $run_as mkdir -p "$DATA_DIR/clickhouse/logs"
    $run_as chown -R 101:101 "$DATA_DIR/clickhouse/logs"
    $run_as mkdir -p "$DATA_DIR/s3"
    $run_as chown -R 10001:10001 "$DATA_DIR/s3"

    # Bases d'exploitation (fleet.db / comptes.db, via ./stack fleet et ./stack facturation) : dossier
    # edite par l'utilisateur (pas un service). Sans ceci, le premier « ./stack fleet init » creerait le
    # dossier en root et serait ensuite non edite. Le code relit EXPLOITATION_DIR, a defaut DATA_DIR.
    local EXPLOITATION_DIR="$(get_env EXPLOITATION_DIR)"; EXPLOITATION_DIR="${EXPLOITATION_DIR:-$DATA_DIR}"
    if [[ "$EXPLOITATION_DIR" != /* ]]; then EXPLOITATION_DIR="$REPO_ROOT/$EXPLOITATION_DIR"; fi
    $run_as mkdir -p "$EXPLOITATION_DIR/exploitation"
    if [ "$(id -u)" -ne 0 ]; then $run_as chown -R "$(id -u):$(id -g)" "$EXPLOITATION_DIR/exploitation" 2>/dev/null || true; fi

    # Surveillance (scripts/surveillance.py, cron de l'utilisateur) : dossier monte en lecture seule dans Open WebUI
    # (outil « Supervision de la stack », veille SRE). Chemin fixe dans le depot, cree AVANT le demarrage : sinon
    # Docker le creerait en root et la surveillance ne pourrait plus y ecrire.
    $run_as mkdir -p "$REPO_ROOT/data/surveillance"
    if [ "$(id -u)" -ne 0 ]; then $run_as chown -R "$(id -u):$(id -g)" "$REPO_ROOT/data/surveillance" 2>/dev/null || true; fi

    # ComfyUI : ne créer ses dossiers que si le profil est activé.
    # Les chemins de montage correspondent à ceux lus par ComfyUI (/root/ComfyUI/...).
    local COMPOSE_PROFILES="$(get_env COMPOSE_PROFILES)"
    if [[ "$COMPOSE_PROFILES" == *"comfyui"* ]]; then
        $run_as mkdir -p "$DATA_DIR/comfyui/models"
        # Le montage remplace tout /root/ComfyUI/models : on recreate la structure
        # standard attendue par ComfyUI (sinon les sous-dossiers de modeles
        # manquants et les loaders ne trouvent rien).
        for d in audio_encoders background_removal checkpoints clip clip_vision configs controlnet detection diffusers diffusion_models embeddings frame_interpolation geometry_estimation gligen hypernetworks latent_upscale_models loras model_patches optical_flow photomaker style_models text_encoders unet upscale_models vae vae_approx; do
            $run_as mkdir -p "$DATA_DIR/comfyui/models/$d"
        done
        $run_as mkdir -p "$DATA_DIR/comfyui/custom_nodes"
        $run_as mkdir -p "$DATA_DIR/comfyui/input"
        $run_as mkdir -p "$DATA_DIR/comfyui/output"
        $run_as mkdir -p "$DATA_DIR/comfyui/temp"
        $run_as mkdir -p "$DATA_DIR/comfyui/user"
        # ComfyUI tourne en root dans cette image et les montages masquent les
        # droits de l image : les dossiers doivent rester accessibles en ecriture
        # par root ET par l utilisateur (download-models.sh ecrit en non-root).
        # chown sur l utilisateur courant plutot que chmod 777 : on garde des
        # droits restricts (seuls l utilisateur et root peuvent ecrire).
        if [ "$(id -u)" -ne 0 ]; then
            $run_as chown -R "$(id -u):$(id -g)" "$DATA_DIR/comfyui" 2>/dev/null || true
        fi
    fi

    ok "Répertoires de données créés"
}

# -------------------------------------------------------
# h0) PostgreSQL : démarré seul, puis réaligné sur .env (mot de passe + bases)
# -------------------------------------------------------
# Une base déjà initialisée (data/postgres copié, ou installation précédente) garde le
# mot de passe de sa création et ignore POSTGRES_PASSWORD : litellm, n8n, langfuse et
# open-webui échouent alors à s'y connecter. On teste la connexion réseau avec le mot
# de passe du .env et, s'il est refusé, on le réaligne via le socket local (trust).
compose() { docker compose --env-file versions.env --env-file .env "$@"; }

wait_healthy() {
    local svc="$1" timeout="${2:-180}" waited=0 cid status
    while [ "$waited" -lt "$timeout" ]; do
        cid=$(compose ps -q "$svc" 2>/dev/null) || cid=""
        if [ -n "$cid" ]; then
            status=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid" 2>/dev/null) || status=""
            case "$status" in healthy|running) return 0 ;; esac
        fi
        sleep 3; waited=$((waited + 3))
    done
    return 1
}

prepare_postgres() {
    info "Démarrage de PostgreSQL et Redis..."
    compose up -d postgres redis
    if ! wait_healthy postgres 180; then
        show_failures
        err "PostgreSQL ne démarre pas (journaux ci-dessus)."
        exit 1
    fi
    local pw
    pw=$(get_env POSTGRES_PASSWORD)
    if compose exec -T -e PGPASSWORD="$pw" postgres sh -c 'psql -h "$(hostname -i | cut -d" " -f1)" -U postgres -d postgres -tAc "select 1"' >/dev/null 2>&1; then
        ok "PostgreSQL : mot de passe conforme au .env"
    else
        warn "PostgreSQL : base existante avec un autre mot de passe (ancienne installation ou data/ copié) — réalignement sur le .env"
        if ! [[ "$pw" =~ ^[A-Za-z0-9_-]+$ ]]; then
            err "POSTGRES_PASSWORD contient des caractères spéciaux : utilisez un mot de passe hexadécimal (comme celui généré)."
            exit 1
        fi
        if printf "ALTER USER postgres PASSWORD '%s';\n" "$pw" | compose exec -T postgres psql -U postgres -d postgres -v ON_ERROR_STOP=1 >/dev/null; then
            ok "PostgreSQL : mot de passe réaligné"
        else
            err "Impossible de réaligner le mot de passe PostgreSQL."
            exit 1
        fi
    fi
    # bases applicatives (le script d'init ne tourne qu'à la toute première création)
    if compose exec -T postgres bash /docker-entrypoint-initdb.d/init-databases.sh >/dev/null; then
        ok "PostgreSQL : bases n8n, litellm, langfuse, openwebui présentes"
    else
        warn "Vérification des bases PostgreSQL impossible"
    fi
}

# Affiche l'état et les derniers journaux de chaque conteneur en échec (plus d'erreur sans explication)
show_failures() {
    echo "" >&2
    err "Conteneurs en échec :"
    local line name state
    while IFS='|' read -r name state; do
        [ -z "$name" ] && continue
        case "$state" in *unhealthy*|*Exited*|*Restarting*|*Dead*|*Created*) ;; *) continue ;; esac
        echo "" >&2
        echo "----- $name : $state — 30 dernières lignes -----" >&2
        docker logs --tail 30 "$name" 2>&1 | sed 's/^/    /' >&2
    done < <(compose ps -a --format '{{.Name}}|{{.Status}}' 2>/dev/null | /usr/bin/grep -v 'init' || true)
    echo "" >&2
}

compose_up_or_explain() {
    if ! compose up -d "$@"; then
        show_failures
        err "Le démarrage a échoué : la cause est dans les journaux ci-dessus."
        err "Une fois corrigé, relancez : bash install.sh"
        exit 1
    fi
}

# -------------------------------------------------------
# h) Pull et démarrage de la stack
# -------------------------------------------------------
start_stack() {
    if [ $NO_GPU -eq 1 ]; then
        info "Mode --no-gpu : démarrage des services sans GPU uniquement..."
        local services
        services=$(non_gpu_services)
        local service_list
        service_list=$(echo "$services" | tr '\n' ' ' | xargs)

        # diarization est construit localement (pas d image distante) : il sort de la liste du pull
        local pull_list
        pull_list=$(echo "$service_list" | tr ' ' '\n' | /usr/bin/grep -vE '^(diarization|stt|tts|studio-video|voix-fr|terminal-reseau)$' | xargs)
        info "Pull des images pour les services sans GPU..."
        ./stack pull $pull_list
        info "Construction des images de voix (diarisation, transcription, synthese) : environ 10 min la premiere fois (PyTorch CPU). Les suivantes sont en cache."
        compose build diarization stt tts
    info "Construction du studio video et de la voix francaise : environ 15 min la premiere fois (navigateur, PyTorch CPU)."
    compose build studio-video
    if [[ ",$(get_env COMPOSE_PROFILES)," == *,voix-fr,* ]]; then compose build voix-fr; fi
    if [[ ",$(get_env COMPOSE_PROFILES)," == *,terminal,* ]]; then compose build terminal-reseau; fi
        prepare_postgres
        info "Démarrage des services sans GPU..."
        compose_up_or_explain $service_list
        ok "Services sans GPU démarrés !"
        return 0
    fi

    info "Pull des images (peut prendre quelques minutes)..."
    if ! docker compose --env-file versions.env --env-file .env pull --ignore-buildable; then
        err "Échec du pull d'au moins une image. Vérifiez les tags dans versions.env."
        exit 1
    fi
    ok "Images téléchargées"
    info "Construction des images de voix (diarisation, transcription, synthese) : environ 10 min la premiere fois (PyTorch CPU). Les suivantes sont en cache."
    compose build diarization stt tts
    info "Construction du studio video et de la voix francaise : environ 15 min la premiere fois (navigateur, PyTorch CPU)."
    compose build studio-video
    if [[ ",$(get_env COMPOSE_PROFILES)," == *,voix-fr,* ]]; then compose build voix-fr; fi
    if [[ ",$(get_env COMPOSE_PROFILES)," == *,terminal,* ]]; then compose build terminal-reseau; fi

    prepare_postgres
    info "Démarrage de la stack..."
    compose_up_or_explain
    ok "Stack démarrée !"
}

# -------------------------------------------------------
# h2) Faire reconnaître l'autorité HTTPS interne de Caddy (fin de l'alerte navigateur)
# -------------------------------------------------------
trust_local_ca() {
    info "Installation du certificat racine de la stack (système + navigateurs)..."
    if bash scripts/trust-ca.sh; then
        return 0
    fi
    warn "Certificat non installé automatiquement — relancez plus tard : ./stack certificat"
    return 0
}

# -------------------------------------------------------
# h3) Comptes administrateur Portainer et n8n (créés sans intervention)
# -------------------------------------------------------
init_accounts() {
    info "Création des comptes administrateur (Portainer, n8n)..."
    if bash scripts/init-accounts.sh; then
        return 0
    fi
    warn "Comptes non créés automatiquement —crefaire à la main : ./stack comptes"
    return 0
}

# -------------------------------------------------------
# h4) Outils Open WebUI : un outil par service actif (cles API + creation + test)
# -------------------------------------------------------
create_webui_tools() {
    info "Creation des outils Open WebUI (un par service actif)..."
    python3 scripts/init-api-keys.py || warn "Cles API Portainer/n8n non creees : relancez ./stack cles-api"
    if python3 scripts/create-webui-tools.py; then
        info "Test des outils..."
        python3 scripts/test-webui-tools.py || warn "Certains outils echouent : voir ./stack test-outils"
    else
        warn "Outils non crees automatiquement : relancez ./stack outils"
    fi
    return 0
}

# -------------------------------------------------------
# Agents Open WebUI : bases de connaissances (Qdrant), skills, modele (ex. Video Director)
# Script a part (scripts/create-webui-agents.py) : modifiable et relancable seul (./stack agents)
# -------------------------------------------------------
create_webui_agents() {
    # SKIP_AGENTS=1 : saute l'indexation (longue). Relancer ./stack agents plus tard.
    if [ "${SKIP_AGENTS:-0}" = "1" ]; then
        warn "Indexation des connaissances sautee (--skip-agents) : lancez ./stack agents quand vous voulez"
        return 0
    fi
    info "Creation des agents Open WebUI (bases de connaissances, skills, modele)..."
    # Duree reelle mesuree : ~11 s par document sur 4 CPU (bge-embed tourne en CPU, -ngl 0 :
    # le GPU n'accelere pas l'indexation). 329 documents => environ 1 h.
    local nb_docs
    nb_docs=$(/usr/bin/find openwebui-agents -type f \( -name '*.md' -o -name '*.txt' \) 2>/dev/null | wc -l | tr -d ' ')
    # Mesure : 11 s/document sur 4 CPU. llama.cpp utilise tous les coeurs : l'indexation divise
    # le temps avec le nombre de coeurs (plafonne a 32 pour ne pas surestimer).
    local n_cpu
    n_cpu=$(nproc 2>/dev/null || echo 4)
    [ "$n_cpu" -lt 1 ] && n_cpu=1
    [ "$n_cpu" -gt 32 ] && n_cpu=32
    local minutes=$(( nb_docs * 11 * 4 / (n_cpu * 60) + 1 ))
    info "Indexation de ${nb_docs} documents dans Qdrant : environ ${minutes} min sur ${n_cpu} core(s) (CPU, bge-embed n'utilise pas le GPU)."
    info "Pour ne pas attendre : Ctrl+C, puis ./stack agents quand vous voulez."
    # LiteLLM applique ses migrations au 1er demarrage (plusieurs minutes sur une machine chargee) :
    # on attend les services RAG avant la sonde, sinon les bases ne sont pas indexees.
    local svc
    for svc in litellm bge-embed bge-rerank; do
        wait_healthy "$svc" 900 || warn "$svc pas pret apres 15 min : relancez ./stack agents plus tard"
    done
    if python3 scripts/create-webui-agents.py; then
        info "Test des agents..."
        python3 scripts/test-webui-agents.py || warn "Certains controles d'agents echouent : voir ./stack test-agents"
    else
        warn "Agents non crees (ou partiellement) : relancez ./stack agents"
    fi
    return 0
}

# -------------------------------------------------------
# i) Configuration de Open WebUI
# -------------------------------------------------------
wait_webui() {
    local timeout="${WEBUI_WAIT_SECONDS:-300}"
    local interval=5
    local elapsed=0
    local attempt=0

    info "Attente d'Open WebUI (timeout ${timeout}s)..."

    while [ $elapsed -lt $timeout ]; do
        attempt=$((attempt + 1))
        if ./stack exec -T open-webui curl -fsS http://localhost:8080/health >/dev/null 2>&1; then
            ok "Open WebUI prêt après $attempt essai(s) (${elapsed}s)"
            return 0
        fi
        printf "."
        sleep "$interval"
        elapsed=$((elapsed + interval))
    done

    echo ""
    warn "Open WebUI pas prêt après ${timeout}s (${attempt} essais)"
    return 1
}

configure_webui() {
    if [ -f scripts/configure-openwebui.sh ]; then
        if ! wait_webui; then
            warn "Configurez plus tard avec : bash scripts/configure-openwebui.sh"
            return 0
        fi
        info "Configuration de Open WebUI (compte admin + outils MCP)..."
        if bash scripts/configure-openwebui.sh; then
            ok "Open WebUI configuré"
        else
            warn "Échec de configuration — relancez plus tard : bash scripts/configure-openwebui.sh"
            return 0
        fi
    else
        warn "scripts/configure-openwebui.sh manquant — configuration WebUI ignorée"
    fi
}

# -------------------------------------------------------
# j) Récapitulatif final
# -------------------------------------------------------
final_summary() {
    echo ""
    echo "=============================================="
    echo "Installation terminée !"
    echo "=============================================="
    echo ""
    if [ -n "$(get_env MODULES)" ]; then
        echo "Modules installés ($(get_env MODULES)) — changer plus tard : ./stack modules"
        python3 scripts/modules.py grille || true
        echo ""
    fi

    # Read hostnames and map to labels
    declare -A HOST_LABELS=(
        [chat-ai]="Chat AI"
        [automatisation]="n8n Automation"
        [suivi-ia]="Langfuse Monitoring"
        [admin]="Portainer Admin"
        [documents]="Documents (Docling)"
        [metabase]="Tableaux de bord (Metabase)"
        [api]="API LiteLLM"
        [stockage]="Console S3 (RustFS)"
        [certificat]="Certificat racine"
        [images]="ComfyUI Images"
    )

    echo "🌐 URLs de la stack :"
    local hosts=""
    if [ -f caddy/hostnames.txt ]; then
        while IFS= read -r host || [ -n "$host" ]; do
            # Skip empty lines and comments
            [ -z "$host" ] && continue
            [[ "$host" =~ ^# ]] && continue
            
            local label="${HOST_LABELS[$host]:-$host}"
            local scheme="https"
            if [ "$host" = "certificat" ]; then
                scheme="http"
            fi
            # Skip documents and images in no-gpu mode
            if [ $NO_GPU -eq 1 ]; then
                if [ "$host" = "documents" ] || [ "$host" = "images" ]; then
                    continue
                fi
            fi
            local port_part=""
            if [ "$scheme" = "https" ]; then
                port_part=$(get_env HTTPS_PORT_SUFFIX)
            else
                local hp
                hp=$(get_env HTTP_PORT)
                [ -n "$hp" ] && [ "$hp" != "80" ] && port_part=":$hp"
            fi
            echo "  $label : ${scheme}://${host}.${BASE_DOMAIN}${port_part}"
            hosts="${hosts} ${host}.${BASE_DOMAIN}"
        done < caddy/hostnames.txt
    fi
    echo ""

    # Browser warning about self-signed cert
    echo "Certificat HTTPS : installé automatiquement sur CETTE machine (système, Chrome, Firefox)."
    echo "Redémarrez le navigateur s'il était ouvert. En cas d'alerte : ./stack certificat"
    echo "Sur un AUTRE poste, importez le certificat racine :"
    local cert_port
    cert_port=$(get_env HTTP_PORT)
    if [ -n "$cert_port" ] && [ "$cert_port" != "80" ]; then cert_port=":$cert_port"; else cert_port=""; fi
    echo "  http://certificat.${BASE_DOMAIN}${cert_port}/root.crt"
    echo ""

    # Adresses + identifiants de chaque service
    bash scripts/show-credentials.sh || warn "Affichage des identifiants impossible : ils sont dans le fichier .env"

    # Dossier de marque-pages a importer (et ouverture des pages si session graphique locale)
    bash scripts/marque-pages.sh --ouvrir || warn "Marque-pages non generes : ./stack marque-pages"

    # Agents Open WebUI : modeles prets a l'emploi (bases, skills, suggestions)
    python3 scripts/show-agents.py || true

    # Local domain /etc/hosts advice
    if [[ "$BASE_DOMAIN" != *.* ]] || [[ "$BASE_DOMAIN" == *.local ]]; then
        local lan_ip
        lan_ip=$(hostname -I 2>/dev/null | awk '{print $1}') || lan_ip=""
        echo "Noms locaux : déjà ajoutés automatiquement dans /etc/hosts de CETTE machine."
        echo "Pour ouvrir la stack depuis un AUTRE poste, ajoutez dans son fichier hosts :"
        echo "  ${lan_ip:-<IP_de_cette_machine>}${hosts}"
        echo ""
    fi

    # Final advice
    echo "Pour vérifier la stack : ./test-stack.sh"
    echo "Pour voir les logs : ./stack logs -f"
    if [[ "$(get_env COMPOSE_PROFILES)" == *comfyui* ]]; then
        echo "Pour changer le modèle d'image (selon la carte) : ./stack modele-image auto|nvfp4|int8"
    fi
}

# -------------------------------------------------------
# Main
# -------------------------------------------------------
# Threads des services de voix (transcription, synthese, diarisation) calcules pour CETTE machine : une part
# (CPU_POURCENT_VOIX, defaut 75 %) de ses threads, bornee par ses coeurs physiques et sa RAM. Valeurs absentes
# seulement : une valeur deja dans .env (ou passee en surcharge) est gardee. Detail et recalcul : ./stack cpu
adapt_voice_threads() {
    if python3 scripts/cpu-voix.py; then
        ok "Threads des services de voix adaptes a la machine"
    else
        warn "Calcul des threads de voix impossible : valeurs prudentes de docker-compose.yml (./stack cpu pour recommencer)"
    fi
}

main() {
    parse_args "$@"
    set -Eeuo pipefail
    trap 'on_error $LINENO "$BASH_COMMAND"' ERR
    cd "$REPO_ROOT"

    echo "=============================================="
    echo "Stack Universelle AI — Installation"
    echo "=============================================="
    echo ""

    run_prereqs
    verify_prereqs
    # tot : la connexion Tailscale se fait pendant qu'on est devant la machine, et une cle invalide arrete tout de suite
    [ -n "$ACCES_DISTANT" ] && bash scripts/acces-distant.sh poser "$ACCES_DISTANT"
    setup_git
    ask_config
    create_env
    apply_env_overrides
    adapt_voice_threads
    ask_hf_token
    choose_ports
    setup_local_hosts
    validate_config

    if [ $CONFIG_ONLY -eq 1 ]; then
        ok "Mode --config-only : arrêt après validation"
        return 0
    fi

    download_models
    create_data_dirs
    start_stack
    trust_local_ca
    init_accounts
    configure_webui
    create_webui_tools
    create_webui_agents
    final_summary
    if [ -n "$ACCES_DISTANT" ]; then echo ""; bash scripts/acces-distant.sh etat; fi
}

if [ "${BASH_SOURCE}" = "$0" ]; then
    main "$@"
fi