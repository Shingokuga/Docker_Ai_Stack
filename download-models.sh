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
    cap=$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader 2>/dev/null | head -1 | tr -d ' ' || true)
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
# Modeles de chat GGUF (repli llama.cpp), sans version « Uncensored / Heretic » : garde-fous d'origine.
# Palier L : Inkling-2-Mini (Apache-2.0, unsloth) ; paliers M et S : Qwen3.5-9B officiel (Apache-2.0, unsloth).
EXPECTED_HASHES["Qwen3.5-9B-Q4_K_M.gguf"]="03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8"
EXPECTED_HASHES["mmproj-qwen35-9b-F16.gguf"]="f70dc3509053962b0d0d3ee8a7eacebf5d60aa560cad78254ae8698516ae029f"
EXPECTED_HASHES["qwen_image_2.1_int8_convrot.safetensors"]="cb74113cb03faecd79611b01fd7fd642f0aa60d6f0b95086abee214d75eaa57d"
EXPECTED_HASHES["qwen_image_2.1_nvfp4.safetensors"]="4fdbaec94c19f7b8888f1e1ddbae05354c014492f9b2547b1cd8dca0ce923526"
EXPECTED_HASHES["qwen3vl_8b_bf16.safetensors"]="68bdc82bc1b66851162ae656225e7e2068166b603db19bd5d5a3b90eb12669a9"
EXPECTED_HASHES["qwen3.5_9b_qwen_image_2.1_pe_t2i.int8_convrot.safetensors"]="9182abae56fe05459840a86d22abd21f972061c92fce032630af680c8c5178d3"
EXPECTED_HASHES["qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot.safetensors"]="32707d01b427e488af252b95c551989aad59f9fec611a694f5db6bde7f0f1f6c"
EXPECTED_HASHES["qwen_image_2.1_vae_bf16.safetensors"]="bb21f7473051e1ac368515dd3f2e15cd44d7a11748ee8823e1ddca3e4876b7c9"
# Edition d'image Qwen-Image-Edit-2511 (Apache-2.0), seulement si COMFYUI_IMAGE_EDIT=true
EXPECTED_HASHES["qwen_image_edit_2511_fp8mixed.safetensors"]="c9fdc158e46d3b61ef75f21ae866ca2fe808bf4a53643120d1c1e87c19280a4e"
EXPECTED_HASHES["qwen_image_edit_2511_int8_convrot.safetensors"]="11b5af5ac601821d73930c84846c9a158e67177356daf927ce1c8d10f3963829"
EXPECTED_HASHES["qwen_2.5_vl_7b_fp8_scaled.safetensors"]="cb5636d852a0ea6a9075ab1bef496c0db7aef13c02350571e388aea959c5c0b4"
EXPECTED_HASHES["qwen_image_vae.safetensors"]="a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f"
EXPECTED_HASHES["Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors"]="22226e8d05d354bb356627d428809f5afd7819399b077238a2b70a82883a904f"
# Audio (COMFYUI_AUDIO=true) : ACE-Step 1.5 XL Turbo (musique, Apache-2.0) et Stable Audio 3 (effets et nappes,
# Stable Audio Community License). Le DiT ACE-Step existe en NVFP4 (3,1 Go, carte Blackwell, conversion
# tierce sjoe1244, MIT) et en BF16 officiel (10 Go, toute carte) ; les workflows chargent le lien
# « acestep_v1.5_xl_turbo.safetensors ».
EXPECTED_HASHES["acestep_v1.5_xl_turbo_nvfp4.safetensors"]="e4a8b304367841ca3190c383005957d347f36110ff68749f4e26f803d0f43237"
EXPECTED_HASHES["acestep_v1.5_xl_turbo_bf16.safetensors"]="86a1afb0a1f711f0e3304ff65d874df3ae6783db683dcf982513fb9b6d14ae71"
EXPECTED_HASHES["qwen_0.6b_ace15.safetensors"]="fd4590c82153b8ddb67e15a2e7aaa8afa8b83a858c8a9b82a4831063156aa7a7"
EXPECTED_HASHES["qwen_4b_ace15.safetensors"]="ffe5ffb855086c2ab55e467e9859fb01894781020a0376484dd19de166b79873"
EXPECTED_HASHES["ace_1.5_vae.safetensors"]="6de92e3a862acd287e08b024ac90f0783a8635451b728721a33ff03565bcb2bb"
EXPECTED_HASHES["stable_audio_3_medium.safetensors"]="48d9c65e290e7bcd5194e0633bfc2424a59ee9683f5c2d58762d997b7d8ce0b5"
# MiniMax H3 Image (COMFYUI_H3_IMAGE=true) : GGUF UD-Q4_K_XL d'Unsloth (13,6 Go), VAE image fp16 et encodeur de texte
# Qwen3-VL 32B NVFP4 AWQ (Comfy-Org, 15,7 Go). Licence MiniMax-H3-Image : voir docs/LICENCES.md.
EXPECTED_HASHES["minimax_h3_image_pruned-UD-Q4_K_XL.gguf"]="90616d8cef7d4c234485c17ba63db85db1cbe38f50400e66e704060c2494ffdd"
EXPECTED_HASHES["minimax_h3_image_vae_fp16.safetensors"]="d80e9c2e5cfc9844869961ff5a58c9a9e52182df6bfb30b26018dd7f348721af"
EXPECTED_HASHES["qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"]="35a88d51044231fe332301d7a62aa81e3f2cba62febeb446e2c1e3e0ef76f2c6"
EXPECTED_HASHES["t5gemma_b_b_ul2.safetensors"]="1e1eba25be8872edb0d3c6335c6658fd6388e7b14b60da6e454e404cfcd8150e"
# Pipeline « petite carte » (profil petite-carte, optionnel) : Spark-X2.6-4B + DSpark (Apache-2.0, XHToken)
# et LFM3-VL-2B (LFM Open License v1.0 : usage commercial pour les entites < 10 M$ de CA annuel)
EXPECTED_HASHES["Spark-X2.6-4B-Q4_K_M.gguf"]="91cb2811aebb47ac916aa619d27d4cdd7f4143106b7917accb8ead4cd7f5cbd9"
EXPECTED_HASHES["Spark-X2.6-4B-DSpark.gguf"]="5f460ae36413609e3d1dd02ab6b5ac73ce0b7401569d934dce6e01116084f4b7"
EXPECTED_HASHES["LFM3-VL-2B-QAD-Q4_0.gguf"]="621c455376cb96a20891697deb9975c6fb47dd5ea98ed3ad1f3b7e8f24f0b1e6"
EXPECTED_HASHES["mmproj-LFM3-VL-2B-F16.gguf"]="1d8e6e58eefc093e09d6332f081516e1ddbd5b35cfca7f35463fb270db230b1e"
# RAG : embeddings BGE-M3 (MIT) et reranker BGE-reranker-v2-m3 (Apache-2.0)
EXPECTED_HASHES["bge-m3-q8_0.gguf"]="aa473d51f451a22f0fcf39ba3330c14bed38a385712b1113440f69df4047a173"
EXPECTED_HASHES["bge-reranker-v2-m3-Q8_0.gguf"]="a43c7c9b11a4c1517e5bf95151960e1621d1b72f7a493364b01e386cf1aaa1d3"
# Inkling 2 Mini (Thinking Machines Lab, Apache 2.0), GGUF unsloth (lfs.sha256 de l'API Hugging Face)
EXPECTED_HASHES["Inkling-2-Mini-UD-Q4_K_M.gguf"]="78fcedcf93c5d1bfe83e225513b71392bb52259be0eaa5f8899c856a2e5834ae"
EXPECTED_HASHES["mmproj-inkling2mini-F16.gguf"]="3bff75ffeb2d6e0371ba7bd42e30d26a7d98aea681fa44b03b5a20891cfa2c5f"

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

    # Edition d'image : Qwen-Image-Edit-2511 (workflow comfyui/workflows/image-edit-2511.json).
    # ~31 Go de plus, active par defaut (COMFYUI_IMAGE_EDIT=false dans .env pour s'en passer). Meme choix de variante que
    # ci-dessus : Blackwell -> fp8mixed (celle du workflow officiel), sinon int8 convrot ; les deux
    # font 20,5 Go. Le workflow charge « qwen_image_edit_2511.safetensors », un lien vers la variante.
    local edit_flag
    edit_flag=$(read_env "COMFYUI_IMAGE_EDIT" "true")
    if [ "${COMFYUI_IMAGE_EDIT:-$edit_flag}" = "true" ]; then
        info "Edition d'image activee (COMFYUI_IMAGE_EDIT=true) : modeles Qwen-Image-Edit-2511..."
        mkdir -p "${MODELS_DIR}/loras"
        local edit_file
        if [ "$variant" = "nvfp4" ]; then
            edit_file="qwen_image_edit_2511_fp8mixed.safetensors"
        else
            edit_file="qwen_image_edit_2511_int8_convrot.safetensors"
        fi
        local edit_urls=(
            "https://huggingface.co/Comfy-Org/Qwen-Image-Edit_ComfyUI/resolve/main/split_files/diffusion_models/${edit_file}|diffusion_models/${edit_file}"
            "https://huggingface.co/Comfy-Org/HunyuanVideo_1.5_repackaged/resolve/main/split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors|text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors"
            "https://huggingface.co/Comfy-Org/Qwen-Image_ComfyUI/resolve/main/split_files/vae/qwen_image_vae.safetensors|vae/qwen_image_vae.safetensors"
            "https://huggingface.co/lightx2v/Qwen-Image-Edit-2511-Lightning/resolve/main/Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors|loras/Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors"
        )
        local entree
        for entree in "${edit_urls[@]}"; do
            if download_file "${entree%%|*}" "${MODELS_DIR}/${entree##*|}" "Edition d'image (${entree##*/})"; then
                download_count=$((download_count + 1))
            else
                missing_count=$((missing_count + 1))
            fi
        done
        if [ -f "${MODELS_DIR}/diffusion_models/${edit_file}" ]; then
            ln -sfn "$edit_file" "${MODELS_DIR}/diffusion_models/qwen_image_edit_2511.safetensors"
            ok "Modele d'edition actif : qwen_image_edit_2511.safetensors -> ${edit_file}"
        fi
    else
        info "Edition d'image desactivee (COMFYUI_IMAGE_EDIT=false dans .env) : modeles Qwen-Image-Edit-2511 non telecharges"
    fi

    # Audio : ACE-Step 1.5 XL Turbo (musique, avec ou sans paroles) + Stable Audio 3 (effets, nappes, one-shots).
    # ~23 Go de plus en NVFP4 (~30 Go avec le DiT BF16), active par defaut (COMFYUI_AUDIO=false dans .env pour s'en passer).
    # Workflows : comfyui/workflows/audio-ace-step-1-5-xl-turbo.json et audio-stable-audio-3.json.
    local audio_flag
    audio_flag=$(read_env "COMFYUI_AUDIO" "true")
    if [ "${COMFYUI_AUDIO:-$audio_flag}" = "true" ]; then
        info "Audio actif (COMFYUI_AUDIO=true) : ACE-Step 1.5 XL Turbo + Stable Audio 3..."
        mkdir -p "${MODELS_DIR}/checkpoints"
        # DiT ACE-Step : NVFP4 (3,1 Go, conversion tierce, carte Blackwell obligatoire) sur Blackwell,
        # sinon le BF16 officiel (10 Go). Le workflow charge le lien « acestep_v1.5_xl_turbo.safetensors ».
        local ace_file ace_url
        if [ "$variant" = "nvfp4" ]; then
            ace_file="acestep_v1.5_xl_turbo_nvfp4.safetensors"
            ace_url="https://huggingface.co/sjoe1244/ACE-Step-v1.5-xl-turbo-nvfp4/resolve/main/${ace_file}"
        else
            ace_file="acestep_v1.5_xl_turbo_bf16.safetensors"
            ace_url="https://huggingface.co/Comfy-Org/ACE-Step-1.5/resolve/main/split_files/diffusion_models/${ace_file}"
        fi
        # qwen_0.6b_ace15 : encodeur de texte (tags + paroles) ; qwen_4b_ace15 : planificateur (codes audio
        # generes par le LLM, qualite superieure) ; t5gemma_b_b_ul2 : encodeur de texte de Stable Audio 3.
        local audio_urls=(
            "${ace_url}|diffusion_models/${ace_file}"
            "https://huggingface.co/Comfy-Org/ACE-Step-1.5/resolve/main/split_files/text_encoders/qwen_0.6b_ace15.safetensors|text_encoders/qwen_0.6b_ace15.safetensors"
            "https://huggingface.co/Comfy-Org/ACE-Step-1.5/resolve/main/split_files/text_encoders/qwen_4b_ace15.safetensors|text_encoders/qwen_4b_ace15.safetensors"
            "https://huggingface.co/Comfy-Org/ACE-Step-1.5/resolve/main/split_files/vae/ace_1.5_vae.safetensors|vae/ace_1.5_vae.safetensors"
            "https://huggingface.co/Comfy-Org/stable-audio-3/resolve/main/checkpoints/stable_audio_3_medium.safetensors|checkpoints/stable_audio_3_medium.safetensors"
            "https://huggingface.co/Comfy-Org/stable-audio-3/resolve/main/text_encoders/t5gemma_b_b_ul2.safetensors|text_encoders/t5gemma_b_b_ul2.safetensors"
        )
        local entree
        for entree in "${audio_urls[@]}"; do
            if download_file "${entree%%|*}" "${MODELS_DIR}/${entree##*|}" "Audio (${entree##*/})"; then
                download_count=$((download_count + 1))
            else
                missing_count=$((missing_count + 1))
            fi
        done
        if [ -f "${MODELS_DIR}/diffusion_models/${ace_file}" ]; then
            ln -sfn "$ace_file" "${MODELS_DIR}/diffusion_models/acestep_v1.5_xl_turbo.safetensors"
            ok "Modele audio actif : acestep_v1.5_xl_turbo.safetensors -> ${ace_file}"
        fi
    else
        info "Audio desactive (COMFYUI_AUDIO=false) : modeles ACE-Step et Stable Audio 3 non telecharges"
    fi

    # MiniMax H3 Image (GGUF UD-Q4_K_XL, ~30 Go avec l'encodeur de texte) : actif par defaut, la licence
    # MiniMax demande une autorisation au-dela de 1 M$ de chiffre d'affaires (docs/LICENCES.md).
    # Workflow : comfyui/workflows/image-minimax-h3.json. Le noeud ComfyUI-GGUF est installe par
    # scripts/install-comfyui-gguf.sh.
    local h3_flag
    h3_flag=$(read_env "COMFYUI_H3_IMAGE" "true")
    if [ "${COMFYUI_H3_IMAGE:-$h3_flag}" = "true" ]; then
        info "MiniMax H3 Image actif (COMFYUI_H3_IMAGE=true) : GGUF UD-Q4_K_XL + VAE + encodeur Qwen3-VL 32B..."
        mkdir -p "${MODELS_DIR}/unet"
        local h3_urls=(
            "https://huggingface.co/unsloth/MiniMax-H3-Image-GGUF/resolve/main/minimax_h3_image_pruned-UD-Q4_K_XL.gguf|unet/minimax_h3_image_pruned-UD-Q4_K_XL.gguf"
            "https://huggingface.co/Comfy-Org/MiniMax-H3-Image/resolve/main/vae/minimax_h3_image_vae_fp16.safetensors|vae/minimax_h3_image_vae_fp16.safetensors"
            "https://huggingface.co/Comfy-Org/MiniMax-H3/resolve/main/text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors|text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors"
        )
        local entree
        for entree in "${h3_urls[@]}"; do
            if download_file "${entree%%|*}" "${MODELS_DIR}/${entree##*|}" "MiniMax H3 (${entree##*/})"; then
                download_count=$((download_count + 1))
            else
                missing_count=$((missing_count + 1))
            fi
        done
        bash "$(dirname "$0")/scripts/install-comfyui-gguf.sh" "$(dirname "${MODELS_DIR}")" \
            && ok "Noeud ComfyUI-GGUF pret (redemarrer ComfyUI : docker restart comfyui)" \
            || warn "Installation de ComfyUI-GGUF echouee : scripts/install-comfyui-gguf.sh"
    else
        info "MiniMax H3 Image desactive (COMFYUI_H3_IMAGE=false) : GGUF non telecharge, la generation d'images exige alors le workflow Qwen (image-qwen-2-1.json)"
    fi

    echo ""
    echo "📊 Statistiques du téléchargement ComfyUI :"
    echo "  Téléchargés: $download_count"
    echo "  Manquants: $missing_count"
    return $missing_count
}

# -------------------------------------------------------
# Pipeline « petite carte » : Spark-X2.6-4B + DSpark, LFM3-VL-2B (~6,3 Go)
# Telecharge si COMPOSE_PROFILES contient petite-carte, ou a la demande (--petite-carte-only,
# utilise par « ./stack petite-carte installer »).
# -------------------------------------------------------
download_petite_carte_models() {
    local data_dir="$1"
    local manquants=0 entree
    info "Modeles « petite carte » : Spark-X2.6-4B + DSpark (llama.cpp), LFM3-VL-2B (vision)..."
    local fichiers=(
        "https://huggingface.co/XHToken/Spark-X2.6-4B-GGUF/resolve/main/Spark-X2.6-4B-Q4_K_M.gguf|Spark-X2.6-4B-Q4_K_M.gguf"
        "https://huggingface.co/XHToken/Spark-X2.6-4B-DSpark-GGUF/resolve/main/Spark-X2.6-4B-DSpark.gguf|Spark-X2.6-4B-DSpark.gguf"
        "https://huggingface.co/LiquidAI/LFM3-VL-2B-GGUF/resolve/main/LFM3-VL-2B-QAD-Q4_0.gguf|LFM3-VL-2B-QAD-Q4_0.gguf"
        "https://huggingface.co/LiquidAI/LFM3-VL-2B-GGUF/resolve/main/mmproj-LFM3-VL-2B-F16.gguf|mmproj-LFM3-VL-2B-F16.gguf"
    )
    for entree in "${fichiers[@]}"; do
        if ! download_file "${entree%%|*}" "${data_dir}/models/${entree##*|}" "Petite carte (${entree##*|})"; then
            manquants=$((manquants + 1))
        fi
    done
    return $manquants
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
    
    # Détection Blackwell (compute capability >= 10 : RTX 50xx, B200, GB10...)
    local cap major
    cap=$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader 2>/dev/null | head -1 | tr -d ' ' || true)
    major="${cap%%.*}"
    if [ -n "$major" ] && [ "$major" -ge 10 ] 2>/dev/null; then
        info "Carte Blackwell détectée (compute capability $cap)"
    else
        info "Carte non-Blackwell détectée (compute capability ${cap:-inconnue})"
    fi

    # Migration : les anciennes installations ont un modele « Uncensored / Heretic » (DavidAU) dans .env ;
    # on le retire pour reprendre la selection ci-dessous (modeles aux garde-fous d'origine).
    case "$llm_gguf" in
        *Uncen*|*Uncnr*|*Heretic*)
            info "Ancien modele retire (version sans garde-fous) : $llm_gguf"
            llm_gguf=""
            llm_mmproj=""
            ;;
    esac
    if [ -z "$llm_gguf" ]; then
        if [ "$gpu_tier" = "L" ]; then
            # Carte 24 Go et plus : Inkling-2-Mini (16,6 Go en Q4 ; llama.cpp le charge depuis b12843, arch inkling2)
            llm_gguf="Inkling-2-Mini-UD-Q4_K_M.gguf"
        else
            # Paliers M et S : Qwen3.5-9B officiel (5,7 Go en Q4)
            llm_gguf="Qwen3.5-9B-Q4_K_M.gguf"
        fi
        info "LLM_GGUF défini automatiquement: $llm_gguf"
    fi
    write_env "LLM_GGUF" "$llm_gguf"

    if [ -z "$llm_mmproj" ]; then
        if [ "$llm_gguf" = "Inkling-2-Mini-UD-Q4_K_M.gguf" ]; then
            llm_mmproj="mmproj-inkling2mini-F16.gguf"
        else
            llm_mmproj="mmproj-qwen35-9b-F16.gguf"
        fi
        info "LLM_MMPROJ défini automatiquement: $llm_mmproj"
    fi
    write_env "LLM_MMPROJ" "$llm_mmproj"

    # Déterminer le repo Hugging Face selon le modèle
    local repo_gguf
    if [ "$llm_gguf" = "Inkling-2-Mini-UD-Q4_K_M.gguf" ]; then
        repo_gguf="unsloth/Inkling-2-Mini-GGUF"
    else
        repo_gguf="unsloth/Qwen3.5-9B-GGUF"
    fi
    info "Repo HF: $repo_gguf"

    # Mode --select-only : le modele vLLM (safetensors) est choisi par Python ;
    # le GGUF (repli llama.cpp) aussi. On ecrit tout dans .env, pas de telechargement.
    if [ "$select_only" = 1 ]; then
        local backend
        backend=$(read_env "LLM_BACKEND" "llamacpp")
        local vram_gb
        vram_gb=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | head -1 | LC_ALL=C awk '{print $1 * 1048576 / 1e9}' 2>/dev/null || echo "")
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
                # Remplace le profil vllm (ou vllm-b12x, sglang) par llamacpp, sans toucher aux autres.
                local profils_corriges
                profils_corriges=$(read_env "COMPOSE_PROFILES" "")
                profils_corriges=$(echo "$profils_corriges" | sed -e 's/\bvllm-b12x\b/llamacpp/g' -e 's/\bsglang\b/llamacpp/g' -e 's/\bvllm\b/llamacpp/g')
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
                llm_gguf="Inkling-2-Mini-UD-Q4_K_M.gguf"
            else
                llm_gguf="Qwen3.5-9B-Q4_K_M.gguf"
            fi
            write_env "LLM_GGUF" "$llm_gguf"
            ok "LLM_GGUF (repli llama.cpp)=${llm_gguf}"
        fi
        if [ -z "$llm_mmproj" ]; then
            if [ "$gpu_tier" = "L" ]; then
                llm_mmproj="mmproj-inkling2mini-F16.gguf"
            else
                llm_mmproj="mmproj-qwen35-9b-F16.gguf"
            fi
            write_env "LLM_MMPROJ" "$llm_mmproj"
            ok "LLM_MMPROJ (repli llama.cpp)=${llm_mmproj}"
        fi
        exit 0
    fi

    # Mode --petite-carte-only : seulement Spark + DSpark + LFM3-VL (« ./stack petite-carte installer »)
    if [ "${1:-}" = "--petite-carte-only" ]; then
        download_petite_carte_models "$data_dir"
        return $?
    fi

    # Mode --comfyui-only : seulement les modèles ComfyUI (utilisé par « ./stack modele-image »)
    if [ "${1:-}" = "--comfyui-only" ]; then
        download_comfyui_models "$data_dir" "$compose_profiles"
        exit $?
    fi

    # Mode --rag-only : seulement embeddings + reranker (CPU, utile aussi sans GPU)
    if [ "${1:-}" = "--rag-only" ]; then
        download_rag_models "$data_dir"
        exit $?
    fi

    # Télécharger les modèles GGUF
    if [ -n "$(read_env GPU_PLAN "")" ]; then
        # Plan multi-GPU (./stack gpu) : les poids du plan (packs Basalt ou depots SGLang), verifies.
        info "Plan multi-GPU : telechargement des poids du plan ($(read_env GPU_PLAN ""))"
        if ! python3 scripts/multi_gpu.py telecharger; then
            die "Poids du plan multi-GPU incomplets : relancez ./stack gpu telecharger (reprise automatique)."
        fi
    elif [ "$(read_env LLM_BACKEND llamacpp)" = "vllm" ]; then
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

    # Diarisation : rien a telecharger ici (service diarization : pyannote, token HF dans .env).
    if [ -z "$(read_env HUGGING_FACE_TOKEN "")" ]; then
        warn "HUGGING_FACE_TOKEN absent : la diarisation des locuteurs restera desactivee."
    fi

    # Télécharger les modèles ComfyUI (si profil activé)
    if ! download_comfyui_models "$data_dir" "$compose_profiles"; then
        warn "Certains fichiers ComfyUI manquent."
    fi

    # Pipeline « petite carte » (si profil petite-carte active)
    if echo "$compose_profiles" | /usr/bin/grep -q "petite-carte"; then
        if ! download_petite_carte_models "$data_dir"; then
            warn "Certains fichiers « petite carte » manquent : ./stack petite-carte installer"
        fi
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