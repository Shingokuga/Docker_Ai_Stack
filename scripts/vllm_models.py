#!/usr/bin/env python3
# Modeles vLLM (serveur NVIDIA) : poids safetensors + empreinte SHA-256 de chaque fichier.
# vLLM ne lit pas le GGUF : chaque modele est un depot Hugging Face de safetensors.
#
# Le modele est choisi sur le BUDGET vLLM (part de la carte reservee a vLLM, 60 %), pas sur la
# VRAM brute : poids + cache KV (contexte x requetes concurrentes) + activations.
# Du plus gros au plus petit : le premier qui tient est retenu.
#
# "famille" = jeu d options vLLM (config/vllm/<famille>.yaml) : Inkling n a ni les parseurs
# ni le speculator des Qwen.
#
# KV_KO : Ko de cache KV par token et par sequence, ESTIMATION PRUDENTE (toutes les couches
# comptees ; les modeles hybrides ou a fenetre glissante en utilisent moins en reel).

ACTIVATIONS_GO = 1.5

MODELS = {
    "thinkingmachines/Inkling-2-Mini": {
        "dir": "Inkling-2-Mini",
        "family": "inkling",
        "desc": "Inkling 2 Mini, MoE 26B (3,5B actifs), NVFP4, Apache-2.0, speculator DSpark inclus",
        "poids_go": 20.16,
        "kv_ko": 192,
        "files": {
            "chat_template.jinja": ("53a9035f3255945704b5857657cfb00c1165090c0641c4f782a0cbf268cc16dc", 6868),
            "config.json": ("a7a349601f0984c4abf999c480ef775d8567d21f5f84b4e8a3e035b44f288dc2", 2722),
            "generation_config.json": ("a08737c07a65a8fdf69f7cf086576210e5aad4b241437090b26d7b0c4f7905f7", 98),
            "hf_quant_config.json": ("7c656207d3ce37879c7be209a036b0dde43bf01f78159bff06880b868ed57143", 67924),
            "model-00001-of-00001.safetensors": ("65e60f51aa1284d4fb022584908c315270334d991828bb774af60584523539d1", 19526019168),
            "model.safetensors.index.json": ("c1631065b7b00787993522dddc66a68b3abee869192977fb3dcb796e63bc5838", 109300),
            "mtp.safetensors": ("7c3b651317f01f73bcf4e1dceba66ef8b7e1a1eac6bc171e882e690a4b10a1d2", 635801416),
            "processor_config.json": ("d7350adce18c8be4b607f261c8f0f7eabbf720bb7aaf648a43d4f8372bbacc2d", 461),
            "special_tokens_map.json": ("c16f44b3594563d82743ddb0417a2be1bfe3e2000dfad2da4b8f32554593e1a0", 529),
            "tokenizer.json": ("7f332727f9a3f093dd452a39cc978e6757627e5dad1b0673aa4e75174f236dd6", 26178678),
            "tokenizer_config.json": ("bf09342d285139fd37ce10c70878af1d52cb390e9901e10248654293a80ee636", 13235),
        },
    },
    "cyankiwi/Qwen3.5-9B-AWQ-4bit": {
        "dir": "Qwen3.5-9B-AWQ-4bit",
        "family": "qwen",
        "desc": "Qwen3.5 9B AWQ 4 bits, tetes MTP",
        "poids_go": 9.07,
        "kv_ko": 64,
        "files": {
            "chat_template.jinja": ("a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715", 7756),
            "config.json": ("253e45b0c2b5716f70601423ed2b47cba6ec196ca036bf1a8d7bfe29e5901279", 12385),
            "generation_config.json": ("a33e6e9d6ec02519266a2b1d6eb573cb2bd83e46a021a6d59ab605f86aecaf3a", 120),
            "model-00001-of-00003.safetensors": ("13a023add7c4fa37636fd28b15ba80511d9041a331d7a610560b553cac9a0de8", 3456160672),
            "model-00002-of-00003.safetensors": ("c837545c600ace6064c8009fc7ae917cb0ab9c96747174df813aec1cb28bb61d", 5362274088),
            "model-00003-of-00003.safetensors": ("b03792cfc8278a228b3b452edb57625b5c6a2a1e77b860d21395d474c03968ea", 250154144),
            "model.safetensors.index.json": ("e30ff429e9bff176210e8ff17438c6e3b3fc8d1b9a58a288065666cfe2f61310", 114495),
            "preprocessor_config.json": ("27225450ac9c6529872ee1924fcb0962ff5634834f817040f444118116f4e516", 390),
            "tokenizer.json": ("5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42", 12807982),
            "tokenizer_config.json": ("316230d6a809701f4db5ea8f8fc862bc3a6f3229c937c174e674ff3ca0a64ac8", 16710),
            "video_preprocessor_config.json": ("7768af27c1fafa9cc9011c1dc20067e03f8915e03b63504550e11d5066986d13", 385),
            "vocab.json": ("ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003", 6722759),
        },
    },
    "cyankiwi/Qwen3.5-4B-AWQ-4bit": {
        "dir": "Qwen3.5-4B-AWQ-4bit",
        "family": "qwen",
        "desc": "Qwen3.5 4B AWQ 4 bits, tetes MTP, pour les petites cartes",
        "poids_go": 4.04,
        "kv_ko": 64,
        "files": {
            "chat_template.jinja": ("a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715", 7756),
            "config.json": ("6ab1e4f1d1695f687accde679fee33835b848b1825f1948a3d558c1a399bb7dc", 11865),
            "generation_config.json": ("a33e6e9d6ec02519266a2b1d6eb573cb2bd83e46a021a6d59ab605f86aecaf3a", 120),
            "model-00001-of-00001.safetensors": ("902477edf53bc6768bd1f212dd1866856fd5a0627def06887780c95900ffb013", 4040461440),
            "model.safetensors.index.json": ("bb34e4b964f43d96d97866f7f438019315359784721a44886d7d2e7737317114", 111479),
            "preprocessor_config.json": ("27225450ac9c6529872ee1924fcb0962ff5634834f817040f444118116f4e516", 390),
            "tokenizer.json": ("5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42", 12807982),
            "tokenizer_config.json": ("316230d6a809701f4db5ea8f8fc862bc3a6f3229c937c174e674ff3ca0a64ac8", 16710),
            "video_preprocessor_config.json": ("7768af27c1fafa9cc9011c1dc20067e03f8915e03b63504550e11d5066986d13", 385),
            "vocab.json": ("ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003", 6722759),
        },
    },
}

# Du plus gros au plus petit
ORDRE = (
    "thinkingmachines/Inkling-2-Mini",
    "cyankiwi/Qwen3.5-9B-AWQ-4bit",
    "cyankiwi/Qwen3.5-4B-AWQ-4bit",
)


def kv_go(repo, ctx, seqs):
    # Cache KV en Go pour une longueur de contexte et un nombre de requetes concurrentes.
    return MODELS[repo]["kv_ko"] * 1024.0 * ctx * seqs / (1024.0 ** 3)


def vram_requise_go(repo, ctx, seqs):
    # VRAM necessaire : poids + cache KV + activations.
    return MODELS[repo]["poids_go"] + kv_go(repo, ctx, seqs) + ACTIVATIONS_GO


def choisir(vram_go, ctx, seqs, fraction):
    # Plus gros modele qui tient dans le budget vLLM. Renvoie (repo, ctx) ou (None, 0).
    budget = vram_go * fraction
    # 1re passe : chaque modele, du plus gros au plus petit, au contexte demande puis a 16K
    # (en dessous de 16K un agent n est plus utilisable : mieux vaut un modele plus petit).
    for repo in ORDRE:
        for c in sorted({ctx, 16384}, reverse=True):
            if c <= ctx and vram_requise_go(repo, c, seqs) <= budget:
                return repo, c
    # 2e passe : dernier recours, contexte reduit.
    for repo in ORDRE:
        for c in (16384, 8192, 4096, 2048):
            if vram_requise_go(repo, c, seqs) <= budget:
                return repo, c
    return None, 0

