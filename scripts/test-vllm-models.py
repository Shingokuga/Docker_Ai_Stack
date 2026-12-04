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
    # BF16 (le brouillon DFlash2 l exige) : 2 * 2 kv_heads * 256 * 10 couches a attention complete * 2 octets
    "RadixArk/Qwen4-35B-A3B-NVFP4": 20,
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
    # Qwen3.8-27B pour la RTX 5090 (decision du 2026-12-01) ; Qwen4-35B-A3B des 60 Go (decision du 2026-12-04)
    (59599, True, 'Qwen4-35B-A3B-NVFP4'),       # RTX 6000D, 60 Go
    (85651, True, 'Qwen4-35B-A3B-NVFP4'),       # RTX 6000D, 90 Go (carte du proprietaire)
    (98304, True, 'Qwen4-35B-A3B-NVFP4'),       # RTX PRO 6000, 96 Go
    (98304, False, 'Qwen4-35B-A3B-NVFP4'),      # RTX PRO 6000 sans ComfyUI
]


# (Mio, ComfyUI, modele attendu, contexte) : contextes longs choisis par l'utilisateur (VLLM_MAX_MODEL_LEN)
CASES_CTX = [
    (85651, True, 'Qwen4-35B-A3B-NVFP4', 256000),   # RTX 6000D, 90 Go, contexte 256k
    (85651, True, 'Qwen4-35B-A3B-NVFP4', 131072),
]

# (Mio, ComfyUI, contexte demande, contexte retenu) : le contexte est reduit par paliers, pas d'un coup a 16k
CASES_REDUIT = [
    (59599, True, 256000, 131072),   # RTX 6000D 60 Go : 256k ne tient pas, 128k oui
    (32768, True, 256000, 32768),    # RTX 5090 32 Go : le 27B laisse peu de place au cache KV
    (16384, True, 256000, 65536),    # RTX 5080 16 Go : le 4B a un cache plus leger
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
    for mio, comfyui, attendu, ctx_voulu in CASES_CTX:
        vram = mio * 1048576 / 1e9
        repo, ctx, part = choisir(vram, ctx_voulu, 3, comfyui, arch='amd64')
        obtenu = MODELS[repo]['dir'] if repo else None
        if obtenu != attendu or ctx != ctx_voulu:
            print('ECHEC contexte %d sur %d Mio : %s/%s obtenu, %s attendu' % (ctx_voulu, mio, obtenu, ctx, attendu))
            echecs += 1
        else:
            print('OK  %6d Mio contexte %-6d -> %-24s part %.3f (%.1f Go requis)' % (
                mio, ctx, obtenu, part, vram_requise_go(repo, ctx, 3)))
    for mio, comfyui, ctx_voulu, ctx_attendu in CASES_REDUIT:
        repo, ctx, part = choisir(mio * 1048576 / 1e9, ctx_voulu, 3, comfyui, arch='amd64')
        if ctx != ctx_attendu:
            print('ECHEC reduction %d Mio : %s retenu, %s attendu (demande %d)' % (mio, ctx, ctx_attendu, ctx_voulu))
            echecs += 1
        else:
            print('OK  %6d Mio contexte demande %d -> retenu %d' % (mio, ctx_voulu, ctx))
    if echecs:
        print('%d verification(s) en echec' % echecs)
        return 1
    print('Toutes les verifications passent')
    return 0


if __name__ == '__main__':
    sys.exit(main())