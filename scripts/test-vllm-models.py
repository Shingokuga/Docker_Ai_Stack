#!/usr/bin/env python3
"""
Test du dimensionnement des modeles vLLM : les valeurs de cache KV sont figees ici pour
detecter toute regression (elles viennent des config.json des depots Hugging Face).

  python3 scripts/test-vllm-models.py
"""
import sys, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vllm_models import MODELS, choisir, vram_requise_go

# Ko de cache KV par token et par sequence, mesure sur config.json de chaque depot.
# 2 * kv_heads * head_dim * (couches a attention complete uniquement) : ces modeles sont
# hybrides (Gated DeltaNet), une couche sur N porte tout le cache KV.
KV_ATTENDU = {
    "nvidia/Qwen3.8-Flash-Next-FP4-Local": 12,
    "nvidia/Qwen3.8-27B-NVFP4-QAD": 32,
    "thinkingmachines/Inkling-2-Mini": 48,
    "cyankiwi/Qwen3.5-9B-AWQ-4bit": 16,
    "cyankiwi/Qwen3.5-4B-AWQ-4bit": 16,
}

# Ce que la selection doit donner, en VRAM decimal (nvidia-smi rend des Mio).
CASES = [
    (16384, True, 'Qwen3.5-4B-AWQ-4bit'),      # RTX 5080, 16 Go
    (32768, True, 'Qwen3.8-27B-NVFP4-QAD'),       # RTX 5090, 32 Go
    (59599, True, 'Qwen3.8-27B-NVFP4-QAD'),       # RTX 6000D, 60 Go
    (85651, True, 'Qwen3.8-27B-NVFP4-QAD'),       # RTX 6000D, 90 Go (carte du proprietaire)
    (98304, True, 'Qwen3.8-27B-NVFP4-QAD'),       # RTX PRO 6000, 96 Go
    (98304, False, 'Qwen3.8-Flash-Next-FP4-Local'),  # RTX PRO 6000 sans ComfyUI : Flash-Next
]


def test_virgule_decimale():
    """mawk en locale fr ecrit 89,8116 : --vram-gb doit l'accepter (sinon repli silencieux sur llama.cpp)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'dvm', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'download-vllm-model.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for texte, attendu in (('89,8116', 89.8116), ('89.8116', 89.8116), (' 60 ', 60.0)):
        if abs(mod.nombre(texte) - attendu) > 1e-9:
            print('ECHEC nombre(%r) = %r, %r attendu' % (texte, mod.nombre(texte), attendu))
            return 1
    print('OK  --vram-gb accepte la virgule decimale')
    return 0


def main():
    echecs = test_virgule_decimale()
    for repo, attendu in KV_ATTENDU.items():
        reel = MODELS[repo]['kv_ko']
        if reel != attendu:
            print('ECHEC cache KV %s : %s Ko attendu, %s reel' % (repo, attendu, reel))
            echecs += 1
    for mio, comfyui, attendu in CASES:
        vram = mio * 1048576 / 1e9
        repo, ctx, part = choisir(vram, 32768, 3, comfyui, arch='amd64')
        obtenu = MODELS[repo]['dir'] if repo else None
        if obtenu != attendu:
            print('ECHEC selection %d Mio (comfyui=%s) : %s attendu, %s obtenu' % (mio, comfyui, attendu, obtenu))
            echecs += 1
        else:
            print('OK  %6d Mio -> %-28s ctx %-6d part %.3f (%.1f Go requis)' % (
                mio, obtenu, ctx, part, vram_requise_go(repo, ctx, 3)))
    if echecs:
        print('%d verification(s) en echec' % echecs)
        return 1
    print('Toutes les verifications passent')
    return 0


if __name__ == '__main__':
    sys.exit(main())