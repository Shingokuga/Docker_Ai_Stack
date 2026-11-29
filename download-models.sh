#!/usr/bin/env bash
# download-models.sh — Télécharge les modèles pour la stack universelle
# Utilise .env pour les paramètres. Ne télécharge pas les images Docker.

info() { echo "ℹ  $*"; }
ok() { echo "✅ $*"; }
warn() { echo "⚠️  $*"; }
die() { echo "❌ $*"; exit 1; }

# Choisit la variante du modèle de diffusion ComfyUI. Écrit « nvfp4 » ou « int8 » sur stdout.
#   - COMFYUI_DIFFUSION_VARIANT=nvfp4|int8 (environnement ou .env) force le choix ;
#   - sinon NVFP4 si la carte est Blackwell (compute capability ≥ 10 : RTX 50xx, B200, GB10…),
#     car seules ces cartes ont les noyaux FP4 matériels ; int8 officiel pour les autres (RTX 30/40…).
select_comfyui_variant() {
    local forced="${COMFYUI_DIFFUSION_VARIANT:-}"
    [ -z "$forced" ] && forced=$(read_env "COMFYUI_DIFFUSION_VARIANT" "")
    case "$forced" in
        nvfp4|int8) echo "ℹ  Variante ComfyUI imposée : $forced" >&2; echo "$forced"; return 0 ;;
    esac
    local cap major
    cap=$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader 2>/dev/null | head -1 | tr -d ' ')
    major="${cap%%.*}"
    if [ -n "$major" ] && [ "$major" -ge 10 ] 2>/dev/null; then
        echo "ℹ  Carte Blackwell (compute capability $cap) : modèle de diffusion NVFP4" >&2
        echo "nvfp4"
    else
        echo "ℹ  Carte non Blackwell (compute capability ${cap:-inconnue}) : modèle de diffusion int8 officiel" >&2
        echo "int8"
    fi
}

# -------------------------------------------------------
# Lecture de .env clé par clé (pas de source)
# -------------------------------------------------------
read_env() {
    local key="$1" default="$2"
    if [ -f .env ]; then
        local val
        val=$(/usr/bin/grep -E "^${key}=" .env | /usr/bin/head -1 | /usr/bin/cut -d'=' -f2-)
        if [ -n "$val" ]; then
            echo "$val"
            return
        fi
    fi
    echo "$default"
}

write_env() {
    local key="$1" value="$2"
    if [ -f .env ]; then
        if /usr/bin/grep -qE "^${key}=" .env; then
            python3 -c "
import re
with open('.env', 'r') as f:
    content = f.read()
content = re.sub(r'^${key}=.*', '${key}=${value}', content, flags=re.MULTILINE)
with open('.env', 'w') as f:
    f.write(content)
"
        else
            echo "${key}=${value}" >> .env
        fi
    else
        echo "${key}=${value}" >> .env
    fi
}

# -------------------------------------------------------
# Téléchargement avec reprise et vérification SHA-256
# -------------------------------------------------------

# Table des sommes SHA-256 attendues (nom de fichier → hash)
# Sources : lfs.oid de l'API Hugging Face
declare -A EXPECTED_HASHES
EXPECTED_HASHES["Qwen3.8-27B-TurboFCFusion-735-882-Here-Uncen-NEO-CODER-MAX-MTP-Q4_K_M.gguf"]="bc7a6cf2bcc78d1190aaf04d1ab1c5cb845b6ff23aa0e7d24fe0d2ea6d3a7c7c"
EXPECTED_HASHES["mmproj-qwen38-27b-F16.gguf"]="82e620db8cb83267e9775e5aad3e8d8aa5af7ace825e94c52d3d730eb35af88a"
EXPECTED_HASHES["Qwen3.5-9B-The-Defiant-Fable-Uncnr-Heretic-NEO-MAX-MTP-Q4_K_M.gguf"]="d7eb4fac9389d53fa576f64a6ff53e914a00bc7705dc354d1065887565147320"
EXPECTED_HASHES["mmproj-qwen35-9b-F16.gguf"]="f70dc3509053962b0d0d3ee8a7eacebf5d60aa560cad78254ae8698516ae029f"
EXPECTED_HASHES["qwen_image_2.1_int8_convrot.safetensors"]="cb74113cb03faecd79611b01fd7fd642f0aa60d6f0b95086abee214d75eaa57d"
EXPECTED_HASHES["qwen_image_2.1_nvfp4.safetensors"]="4fdbaec94c19f7b8888f1e1ddbae05354c014492f9b2547b1cd8dca0ce923526"
EXPECTED_HASHES["qwen3vl_8b_bf16.safetensors"]="68bdc82bc1b66851162ae656225e7e2068166b603db19bd5d5a3b90eb12669a9"
EXPECTED_HASHES["qwen3.5_9b_qwen_image_2.1_pe_t2i.int8_convrot.safetensors"]="9182abae56fe05459840a86d22abd21f972061c92fce032630af680c8c5178d3"
EXPECTED_HASHES["qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot.safetensors"]="32707d01b427e488af252b95c551989aad59f9fec611a694f5db6bde7f0f1f6c"
EXPECTED_HASHES["qwen_image_2.1_vae_bf16.safetensors"]="bb21f7473051e1ac368515dd3f2e15cd44d7a11748ee8823e1ddca3e4876b7c9"
# RAG : embeddings BGE-M3 (MIT) et reranker BGE-reranker-v2-m3 (Apache-2.0)
EXPECTED_HASHES["bge-m3-q8_0.gguf"]="aa473d51f451a22f0fcf39ba3330c14bed38a385712b1113440f69df4047a173"
EXPECTED_HASHES["bge-reranker-v2-m3-Q8_0.gguf"]="a43c7c9b11a4c1517e5bf95151960e1621d1b72f7a493364b01e386cf1aaa1d3"
# Diarisation : Nemotron-3-Diarization en GGUF (audio.cpp), sans token Hugging Face
EXPECTED_HASHES["nemotron-3-diarization-q8_0.gguf"]="9a737455bd10123bcf1e036d9a0b07b6e8c42e7d0dd1a5ee4141dc386db46d0b"

# Vérifie l'intégrité SHA-256 d'un fichier. Retourne 0 si OK, 1 sinon.
# Écrit un fichier <nom>.sha256 pour éviter de recalculer à chaque relance.
verify_file_hash() {
    local dest="$1"
    local basename
    basename=$(basename "$dest")
    # Strip .part extension for hash lookup
    local lookup_name="${basename%.part}"
    local expected="${EXPECTED_HASHES[$lookup_name]}"
    local sha_file="${dest}.sha256"

    # Si pas de somme attendue, avertir mais ne pas bloquer
    if [ -z "$expected" ]; then
        warn "Aucune somme de référence pour $basename : intégrité non vérifiée"
        return 0
    fi

    # Si le fichier .sha256 existe déjà et correspond, pas besoin de recalculer
    if [ -f "$sha_file" ]; then
        local recorded
        recorded=$(cat "$sha_file")
        if [ "$recorded" = "$expected" ]; then
            return 0
        fi
        # .sha256 présent mais différent → le fichier a probablement changé, recalculer
    fi

    # Calculer la somme
    local actual
    actual=$(sha256sum "$dest" | /usr/bin/cut -d' ' -f1)

    if [ "$actual" = "$expected" ]; then
        echo "$expected" > "$sha_file"
        return 0
    else
        warn "Écart SHA-256 pour $basename :"
        warn "  attendu : $expected"
        warn "  obtenu  : $actual"
        return 1
    fi
}

download_file() {
    local url="$1" dest="$2" label="$3"
    local dirname
    dirname=$(dirname "$dest")
    mkdir -p "$dirname"

    if [ -f "$dest" ]; then
        info "Déjà téléchargé: $label ($dest)"
        # Vérifier l'intégrité quand même
        if ! verify_file_hash "$dest"; then
            warn "$label est corrompu. Le fichier va être supprimé et retéléchargé."
            rm -f "$dest"
            rm -f "${dest}.part"
        else
            return 0
        fi
    fi

    info "Téléchargement: $label"
    local part="${dest}.part"

    # Progression : -# si stderr est un terminal, sinon -sS
    local curl_flags="-fL -C - --retry 5 --retry-delay 5"
    if [ -t 2 ]; then
        curl_flags="$curl_flags -#"
    else
        curl_flags="$curl_flags -sS"
    fi

    if curl $curl_flags -o "$part" "$url"; then
        # Vérifier l'intégrité du fichier téléchargé avant de le mettre en place
        local actual
        actual=$(sha256sum "$part" | /usr/bin/cut -d' ' -f1)
        local basename
        basename=$(basename "$dest")
        local expected="${EXPECTED_HASHES[$basename]}"

        if [ -z "$expected" ]; then
            warn "Aucune somme de référence pour $basename : intégrité non vérifiée"
            mv "$part" "$dest"
            ok "$label"
            return 0
        fi

        if [ "$actual" = "$expected" ]; then
            mv "$part" "$dest"
            echo "$expected" > "${dest}.sha256"
            ok "$label"
            return 0
        else
            warn "$label a été téléchargé mais est corrompu."
            warn "  attendu : $expected"
            warn "  obtenu  : $actual"
            rm -f "$part"
            return 1
        fi
    else
        local code=$?
        warn "Échec du téléchargement de $label (code $code)"
        return $code
    fi
}

# -------------------------------------------------------
# Modèles GGUF (chat + vision) — via Hugging Face Hub
# -------------------------------------------------------
download_gguf() {
    local data_dir="$1"
    local repo_gguf="$2"
    local llm_gguf="$3"
    local llm_mmproj="$4"
    local gpu_tier="$5"
    local download_count=0
    local missing_count=0

    info "Téléchargement des modèles GGUF..."
    info "Repo HF: $repo_gguf"
    info "Fichier GGUF: $llm_gguf"
    info "Fichier mmproj: $llm_mmproj"

    # Télécharger le GGUF principal
    if download_file "https://huggingface.co/${repo_gguf}/resolve/main/${llm_gguf}" "${data_dir}/models/${llm_gguf}" "Modèle LLM ($llm_gguf)"; then
        download_count=$((download_count + 1))
    else
        missing_count=$((missing_count + 1))
    fi

    # Télécharger le mmproj depuis le même repo (nom HF : mmproj-F16.gguf pour les deux paliers)
    if download_file "https://huggingface.co/${repo_gguf}/resolve/main/mmproj-F16.gguf" "${data_dir}/models/${llm_mmproj}" "Modèle mmproj ($llm_mmproj)"; then
        download_count=$((download_count + 1))
    else
        missing_count=$((missing_count + 1))
    fi

    # Vérifier que les deux fichiers sont présents
    if [ ! -f "${data_dir}/models/${llm_gguf}" ]; then
        warn "Fichier GGUF manquant: ${llm_gguf}"
        missing_count=$((missing_count + 1))
    else
        ok "Fichier GGUF présent: ${llm_gguf}"
    fi

    if [ ! -f "${data_dir}/models/${llm_mmproj}" ]; then
        warn "Fichier mmproj manquant: ${llm_mmproj}"
        missing_count=$((missing_count + 1))
    else
        ok "Fichier mmproj présent: ${llm_mmproj}"
    fi

    echo ""
    echo "📊 Statistiques du téléchargement GGUF :"
    echo "  Téléchargés: $download_count"
    echo "  Manquants: $missing_count"
    return $missing_count
}

# -------------------------------------------------------
# RAG : BGE-M3 (embeddings 1024 dims) + BGE-reranker-v2-m3 (reranker)
# -------------------------------------------------------
download_rag_models() {
    local data_dir="$1"
    local missing_count=0

    info "Téléchargement des modèles RAG (embeddings + reranker)..."

    # Embeddings multilingues BGE-M3 (dense, 1024 dims, pooling CLS)
    if download_file "https://huggingface.co/ggml-org/bge-m3-Q8_0-GGUF/resolve/main/bge-m3-q8_0.gguf" \
        "${data_dir}/models/bge-m3-q8_0.gguf" "Modèle embeddings BGE-M3 (bge-m3-q8_0.gguf)"; then
        ok "bge-m3-q8_0.gguf"
    else
        missing_count=$((missing_count + 1))
    fi

    # Reranker BGE-reranker-v2-m3 (cross-encoder, endpoint /v1/rerank)
    if download_file "https://huggingface.co/gpustack/bge-reranker-v2-m3-GGUF/resolve/main/bge-reranker-v2-m3-Q8_0.gguf" \
        "${data_dir}/models/bge-reranker-v2-m3-Q8_0.gguf" "Modèle reranker BGE-reranker-v2-m3 (bge-reranker-v2-m3-Q8_0.gguf)"; then
        ok "bge-reranker-v2-m3-Q8_0.gguf"
    else
        missing_count=$((missing_count + 1))
    fi

    for f in bge-m3-q8_0.gguf bge-reranker-v2-m3-Q8_0.gguf; do
        if [ ! -f "${data_dir}/models/${f}" ]; then
            warn "Fichier GGUF manquant: ${f}"
            missing_count=$((missing_count + 1))
        else
            ok "Fichier GGUF présent: ${f}"
        fi
    done

    echo ""
    echo "📊 Modèles RAG manquants : $missing_count"
    return $missing_count
}

# -------------------------------------------------------
# Diarisation : Nemotron-3-Diarization (GGUF) — qui parle quand
# -------------------------------------------------------
download_diarization_model() {
    local data_dir="$1"
    local missing_count=0
    local file="${DIARIZATION_GGUF:-nemotron-3-diarization-q8_0.gguf}"

    info "Telechargement du modele de diarisation..."
    if download_file "https://huggingface.co/audio-cpp/Nemotron-3-Diarization-GGUF/resolve/main/${file}" \
        "${data_dir}/models/${file}" "Modele de diarisation (${file})"; then
        ok "${file}"
    else
        missing_count=$((missing_count + 1))
    fi

    if [ ! -f "${data_dir}/models/${file}" ]; then
        warn "Fichier de diarisation manquant: ${file}"
        missing_count=$((missing_count + 1))
    else
        ok "Fichier de diarisation present: ${file}"
    fi

    echo ""
    echo "📊 Modeles de diarisation manquants : $missing_count"
    return $missing_count
}

# -------------------------------------------------------
# ComfyUI: modèles Qwen-Image 2.1 (seulement si profil comfyui)
# -------------------------------------------------------
download_comfyui_models() {
    local data_dir="$1"
    local compose_profiles="$2"

    if [ -z "$compose_profiles" ] || ! echo "$compose_profiles" | /usr/bin/grep -q "comfyui"; then
        info "Profil comfyui non activé (COMPOSE_PROFILES='${compose_profiles:-<vide>}')"
        return 0
    fi

    info "Téléchargement des modèles ComfyUI (Qwen-Image 2.1)..."

    local MODELS_DIR="${data_dir}/comfyui/models"
    local HF_COMFY="https://huggingface.co/Comfy-Org/Qwen-Image-2.1/resolve/main"

    mkdir -p "${MODELS_DIR}/diffusion_models"
    mkdir -p "${MODELS_DIR}/text_encoders"
    mkdir -p "${MODELS_DIR}/vae"

    local download_count=0
    local missing_count=0

    # Modèle de diffusion : variante choisie selon la carte (voir select_comfyui_variant).
    #   nvfp4 : BennyDaBall/Qwen-Image-2.1-NVFP4, conversion NVFP4 native ComfyUI du checkpoint
    #           officiel Comfy-Org BF16 (4,2 Go). Vrais noyaux FP4 : carte Blackwell requise.
    #   int8  : Comfy-Org/Qwen-Image-2.1 officiel, int8 convrot (7,3 Go), toute carte NVIDIA.
    # Les workflows chargent « qwen_image_2.1.safetensors », un lien vers la variante retenue.
    # (L'ancien qwen-image-2.1-UC-NVFP4 venait d'un dépôt supprimé de Hugging Face le 2026-11-29.)
    local variant diff_file diff_url
    variant=$(select_comfyui_variant)
    if [ "$variant" = "nvfp4" ]; then
        diff_file="qwen_image_2.1_nvfp4.safetensors"
        diff_url="https://huggingface.co/BennyDaBall/Qwen-Image-2.1-NVFP4/resolve/main/diffusion_models/${diff_file}"
    else
        diff_file="qwen_image_2.1_int8_convrot.safetensors"
        diff_url="${HF_COMFY}/diffusion_models/${diff_file}"
    fi
    if download_file "$diff_url" "${MODELS_DIR}/diffusion_models/${diff_file}" "Diffusion model ($variant : ${diff_file})"; then
        download_count=$((download_count + 1))
        ln -sfn "$diff_file" "${MODELS_DIR}/diffusion_models/qwen_image_2.1.safetensors"
        ok "Modèle actif pour les workflows : qwen_image_2.1.safetensors -> ${diff_file}"
    else
        missing_count=$((missing_count + 1))
    fi

    # Text encoders
    if download_file "${HF_COMFY}/text_encoders/qwen3vl_8b_bf16.safetensors" "${MODELS_DIR}/text_encoders/qwen3vl_8b_bf16.safetensors" "Text encoder (qwen3vl_8b_bf16)"; then
        download_count=$((download_count + 1))
    else
        missing_count=$((missing_count + 1))
    fi

    if download_file "${HF_COMFY}/text_encoders/qwen3.5_9b_qwen_image_2.1_pe_t2i.int8_convrot.safetensors" "${MODELS_DIR}/text_encoders/qwen3.5_9b_qwen_image_2.1_pe_t2i.int8_convrot.safetensors" "Text encoder t2i (qwen3.5_9b_qwen_image_2.1_pe_t2i)"; then
        download_count=$((download_count + 1))
    else
        missing_count=$((missing_count + 1))
    fi

    if download_file "${HF_COMFY}/text_encoders/qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot.safetensors" "${MODELS_DIR}/text_encoders/qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot.safetensors" "Text encoder i2i (qwen3.5_9b_qwen_image_2.1_pe_i2i)"; then
        download_count=$((download_count + 1))
    else
        missing_count=$((missing_count + 1))
    fi

    # VAE
    if download_file "${HF_COMFY}/vae/qwen_image_2.1_vae_bf16.safetensors" "${MODELS_DIR}/vae/qwen_image_2.1_vae_bf16.safetensors" "VAE (qwen_image_2.1_vae_bf16)"; then
        download_count=$((download_count + 1))
    else
        missing_count=$((missing_count + 1))
    fi

    echo ""
    echo "📊 Statistiques du téléchargement ComfyUI :"
    echo "  Téléchargés: $download_count"
    echo "  Manquants: $missing_count"
    return $missing_count
}

# -------------------------------------------------------
# Main
# -------------------------------------------------------
main() {
    set -euo pipefail

    cd "$(dirname "${BASH_SOURCE[0]}")"

    local select_only=0
    if [ "${1:-}" = "--select-only" ] || [ "${SELECT_ONLY:-}" = "1" ]; then
        select_only=1
    fi

    # Lecture de la configuration
    local data_dir
    data_dir=$(read_env "DATA_DIR" "./data")
    local llm_gguf
    llm_gguf=$(read_env "LLM_GGUF" "")
    local llm_mmproj
    llm_mmproj=$(read_env "LLM_MMPROJ" "")
    local gpu_tier
    gpu_tier=$(read_env "GPU_TIER" "M")
    local compose_profiles
    compose_profiles=$(read_env "COMPOSE_PROFILES" "")

    info "DATA_DIR: $data_dir"
    info "GPU_TIER: $gpu_tier"
    info "COMPOSE_PROFILES: ${compose_profiles:-<non défini>}"
    info "LLM_GGUF: ${llm_gguf:-<non défini>}"
    info "LLM_MMPROJ: ${llm_mmproj:-<non défini>}"

    # Détermination des fichiers selon le GPU tier (si non déjà définis)
    # On écrit dans .env ICI : le bloc --select-only plus loin ne réécrit que si la variable
    # est vide, donc sans cette écriture .env gardait LLM_GGUF vide et la validation échouait.
    if [ -z "$llm_gguf" ]; then
        if [ "$gpu_tier" = "L" ]; then
            llm_gguf="Qwen3.8-27B-TurboFCFusion-735-882-Here-Uncen-NEO-CODER-MAX-MTP-Q4_K_M.gguf"
        else
            llm_gguf="Qwen3.5-9B-The-Defiant-Fable-Uncnr-Heretic-NEO-MAX-MTP-Q4_K_M.gguf"
        fi
        info "LLM_GGUF défini automatiquement: $llm_gguf"
    fi
    write_env "LLM_GGUF" "$llm_gguf"

    if [ -z "$llm_mmproj" ]; then
        if [ "$gpu_tier" = "L" ]; then
            llm_mmproj="mmproj-qwen38-27b-F16.gguf"
        else
            llm_mmproj="mmproj-qwen35-9b-F16.gguf"
        fi
        info "LLM_MMPROJ défini automatiquement: $llm_mmproj"
    fi
    write_env "LLM_MMPROJ" "$llm_mmproj"

    # Déterminer le repo Hugging Face selon le GPU tier
    local repo_gguf
    if [ "$gpu_tier" = "L" ]; then
        repo_gguf="DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF"
    else
        repo_gguf="DavidAU/Qwen3.5-9B-The-Defiant-Fable-Uncensored-Heretic-NEO-IMATRIX-MAX-MTP-GGUF"
    fi

    # Mode --select-only : le modele vLLM (safetensors) est choisi par Python ;
    # le GGUF (repli llama.cpp) aussi. On ecrit tout dans .env, pas de telechargement.
    if [ "$select_only" = 1 ]; then
        local backend
        backend=$(read_env "LLM_BACKEND" "llamacpp")
        local vram_gb
        vram_gb=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | head -1 | awk '{print $1 * 1048576 / 1e9}' 2>/dev/null || echo "")
        # --select : le script choisit le modele et ecrit le .env (aucun telechargement ici).
        local vllm_opts=""
        # if et non [ ] && : sous set -e, un test vide termine le script
        if [ -n "$vram_gb" ]; then vllm_opts="$vllm_opts --vram-gb $vram_gb"; fi
        if echo "$compose_profiles" | /usr/bin/grep -q "comfyui"; then vllm_opts="$vllm_opts --comfyui"; else vllm_opts="$vllm_opts --no-comfyui"; fi
        if [ "$backend" = "vllm" ]; then
            # --select : choisit le modele et ecrit le .env (sans telecharger les poids).
            # La sortie Python reste visible : une erreur doit etre lisible, jamais masquee.
            local vllm_log
            vllm_log=$(mktemp)
            if ! python3 scripts/download-vllm-model.py $vllm_opts --select > "$vllm_log" 2>&1; then
                warn "Selection du modele vLLM impossible :"
                while IFS= read -r ligne; do
                    if [ -n "$ligne" ]; then warn "  $ligne"; fi
                done < "$vllm_log"
                rm -f "$vllm_log"
                # Repli sur llama.cpp : il fonctionne sur toute carte, et meme sans GPU.
                # L installation ne doit pas echouer ici : le reste de la stack est valide.
                warn "Repli sur le backend llama.cpp (modele GGUF)."
                write_env "LLM_BACKEND" "llamacpp"
                write_env "LLM_API_BASE" "http://llama-server:8080/v1"
                write_env "LLAMA_NGL" "99"
                # Remplace le profil vllm (ou vllm-b12x) par llamacpp, sans toucher aux autres.
                local profils_corriges
                profils_corriges=$(read_env "COMPOSE_PROFILES" "")
                profils_corriges=$(echo "$profils_corriges" | sed -e 's/\bvllm-b12x\b/llamacpp/g' -e 's/\bvllm\b/llamacpp/g')
                write_env "COMPOSE_PROFILES" "$profils_corriges"
            else
                while IFS= read -r ligne; do
                    case "$ligne" in
                        "OK  "*) ok "${ligne#OK  }" ;;
                        "i  "*) info "${ligne#i  }" ;;
                        "!!  "*) warn "${ligne#!!  }" ;;
                    esac
                done < "$vllm_log"
                rm -f "$vllm_log"
            fi
        fi
        if [ -z "$llm_gguf" ]; then
            if [ "$gpu_tier" = "L" ]; then
                llm_gguf="Qwen3.8-27B-TurboFCFusion-735-882-Here-Uncen-NEO-CODER-MAX-MTP-Q4_K_M.gguf"
            else
                llm_gguf="Qwen3.5-9B-The-Defiant-Fable-Uncnr-Heretic-NEO-MAX-MTP-Q4_K_M.gguf"
            fi
            write_env "LLM_GGUF" "$llm_gguf"
            ok "LLM_GGUF (repli llama.cpp)=${llm_gguf}"
        fi
        if [ -z "$llm_mmproj" ]; then
            if [ "$gpu_tier" = "L" ]; then
                llm_mmproj="mmproj-qwen38-27b-F16.gguf"
            else
                llm_mmproj="mmproj-qwen35-9b-F16.gguf"
            fi
            write_env "LLM_MMPROJ" "$llm_mmproj"
            ok "LLM_MMPROJ (repli llama.cpp)=${llm_mmproj}"
        fi
        exit 0
    fi

    # Mode --comfyui-only : seulement les modèles ComfyUI (utilisé par « ./stack modele-image »)
    if [ "${1:-}" = "--comfyui-only" ]; then
        download_comfyui_models "$data_dir" "$compose_profiles"
        exit $?
    fi

    # Mode --diarization-only : seulement le modele de diarisation (CPU, sans token HF)
    if [ "${1:-}" = "--diarization-only" ]; then
        download_diarization_model "$data_dir"
        exit $?
    fi

    # Mode --rag-only : seulement embeddings + reranker (CPU, utile aussi sans GPU)
    if [ "${1:-}" = "--rag-only" ]; then
        download_rag_models "$data_dir"
        exit $?
    fi

    # Télécharger les modèles GGUF
    if [ "$(read_env LLM_BACKEND llamacpp)" = "vllm" ]; then
        # Backend vLLM : les poids sont des safetensors (vLLM ne lit pas le GGUF).
        # Le palier du modele suit le GPU_TIER ; le reste de la stack est identique.
        info "Backend vLLM : telechargement du modele safetensors (palier $gpu_tier)"
        # Le modele est choisi sur le BUDGET vLLM (60 % de la carte), pas sur le palier.
        if ! python3 scripts/download-vllm-model.py; then
            die "Modele vLLM incomplet : le service vllm ne pourra pas demarrer."
        fi
    else
        if ! download_gguf "$data_dir" "$repo_gguf" "$llm_gguf" "$llm_mmproj" "$gpu_tier"; then
            die "Certains fichiers GGUF manquent."
        fi
    fi

    # Télécharger les modèles RAG (embeddings BGE-M3 + reranker)
    if ! download_rag_models "$data_dir"; then
        die "Certains fichiers GGUF RAG manquent."
    fi

    # Diarisation : pyannote/speaker-diarization-3.1 (gated — nécessite un token HF)
    # NON BRANCHE : speaches (Whisper) ne fait pas de diarisation, et aucun service pyannote n'existe encore
    # dans la stack. Ici on ne fait que signaler le prerequis (token HF + acceptation des conditions).
    # L'utilisateur doit définir HUGGING_FACE_TOKEN dans .env et accepter les conditions sur HF.
    info "Diarisation : pyannote/speaker-diarization-3.1 (gated, token HF requis)"
    if [ -z "${HUGGING_FACE_TOKEN:-}" ]; then
        warn "HUGGING_FACE_TOKEN n'est pas défini dans .env."
        warn "  La diarisation sera indisponible jusqu'à ce que le token soit configuré."
        warn "  Obtenir un token : https://huggingface.co/settings/tokens"
    fi

    # Télécharger le modèle de diarisation (CPU, sans token HF)
    if ! download_diarization_model "$data_dir"; then
        warn "Modèle de diarisation manquant : la diarisation des locuteurs sera indisponible."
    fi

    # Télécharger les modèles ComfyUI (si profil activé)
    if ! download_comfyui_models "$data_dir" "$compose_profiles"; then
        warn "Certains fichiers ComfyUI manquent."
    fi

    echo ""
    echo "📋 Modèles disponibles :"
    echo "  Chat: $llm_gguf (via llama-server)"
    echo "  Vision: $llm_mmproj"
    echo "  Embeddings RAG: bge-m3-q8_0.gguf (1024 dims)"
    echo "  Reranker RAG: bge-reranker-v2-m3-Q8_0.gguf"
    echo "  Diarisation: pyannote/speaker-diarization-3.1 (gated, token HF requis)"
}

# Run main only if executed directly (not sourced)
if [ "$BASH_SOURCE" = "$0" ]; then
    main "$@"
fi