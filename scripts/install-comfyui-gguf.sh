#!/usr/bin/env bash
# Installe le noeud ComfyUI-GGUF (city96) dans data/comfyui/custom_nodes et le prepare pour MiniMax H3 Image.
#
# Le GGUF d'Unsloth declare l'architecture « hyvid » (reconnue par ComfyUI-GGUF) mais ne porte pas les
# metadonnees que ComfyUI lit dans un safetensors (config.transformer.pdd_sigmas) : sans elles, le chargement
# echoue (« missing 1 required positional argument: 'pdd_sigmas' »). Ce script ajoute donc au noeud la lecture
# d'un fichier compagnon « <modele>.gguf.json », et ecrit celui du modele H3.
# Idempotent. Usage : scripts/install-comfyui-gguf.sh [dossier_data_comfyui]
set -euo pipefail

DATA="${1:-$(dirname "$0")/../data/comfyui}"
NODE="${DATA}/custom_nodes/ComfyUI-GGUF"
COMMIT="6ea2651e"

if [ ! -d "${NODE}/.git" ]; then
    git clone https://github.com/city96/ComfyUI-GGUF.git "$NODE"
    git -C "$NODE" checkout "$COMMIT"
fi

python3 - "$NODE/loader.py" <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
if "Sidecar" in s:
    sys.exit(0)
old = '        "metadata": get_gguf_metadata(reader)\n    }\n'
new = old + '''    # Sidecar "<fichier>.gguf.json" : metadonnees safetensors absentes du GGUF (ex. MiniMax H3 : pdd_sigmas)
    sidecar = str(path) + ".json"
    if os.path.isfile(sidecar):
        import json
        with open(sidecar, encoding="utf-8") as fh:
            extra["metadata"].update(json.load(fh))
'''
if old not in s:
    sys.exit("loader.py : motif introuvable, version de ComfyUI-GGUF differente de celle attendue")
open(p, "w", encoding="utf-8").write(s.replace(old, new, 1))
PY

# Metadonnees de MiniMax H3 Image (copiees de l'en-tete du safetensors Comfy-Org : 6 pas distilles)
mkdir -p "${DATA}/models/unet"
cat > "${DATA}/models/unet/minimax_h3_image_pruned-UD-Q4_K_XL.gguf.json" <<'JSON'
{"config": "{\"transformer\": {\"pdd_steps\": 6, \"pdd_sigmas\": [1.0, 0.9675236940383911, 0.8875485062599182, 0.75, 0.5327739119529724, 0.23200887441635132, 0.0]}}"}
JSON

# Dependance Python du noeud (le conteneur la garde dans /root/.local)
if docker ps --format '{{.Names}}' 2>/dev/null | grep -qx comfyui; then
    docker exec comfyui pip3 install --quiet --user gguf sentencepiece protobuf || true
    echo "ComfyUI-GGUF pret : redemarrer ComfyUI (docker restart comfyui)"
fi
