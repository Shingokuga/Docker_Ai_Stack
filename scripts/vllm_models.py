#!/usr/bin/env python3
# vLLM models: safetensors SHA-256 hashes + metadata
#
# Models selected by vLLM budget (GPU memory fraction).
# Budget = VRAM * part. With ComfyUI: part=0.6; without: model min.
# family = vLLM config (config/vllm/<family>.yaml).
# kv_ko = KB KV cache per token per sequence (conservative).
# vram_go = weights in VRAM (PLE offload for Qwen3.8).
# part_min = min GPU memory fraction this model needs.
# comfyui_ok = False = cannot share GPU with ComfyUI.

ACTIVATIONS_GO = 1.5
PART_VLLM_AVEC_COMFYUI = 0.6

MODELS = {
    "nvidia/Qwen3.8-Flash-Next-FP4-Local": {
        "dir": "Qwen3.8-Flash-Next-FP4-Local",
        "family": "qwen38",
        "desc": "Qwen3.8-Flash-Next FP4 (NVIDIA) MoE 512 experts MTP PLE offloaded to RAM",
        "poids_go": 102.19,
        "vram_go": 73.2,
        "kv_ko": 12,
        "part_min": 0.975,
        "comfyui_ok": False,
        "files": {
            "chat_template.jinja": ("c3cf9e34abf4f9e36c2d72165aa9c132d3e2a725b6c2586aaa3a8af9d7a81041", 8952),
            "config.json": ("b50dbc52a0c83b0cd2a44a372c1fb6b5e0e6827d22f2611c97d4d030f92f6b28", 75217),
            "generation_config.json": ("e70c136c1b78ddc1fb0905bac8e733a4dc448d4f852a5dd75143fffc70be550e", 202),
            "merges.txt": ("a9d356d7bdf1ef4949e3e748e95b8e10ad9d4e2e838eddc38a0a7b6b94d1db8d", 3353259),
            "model.safetensors.index.json": ("5fa166bbb1cf25adda455117563efa72a2072272001f459eedece131ffc913e1", 47280974),
            "preprocessor_config.json": ("27225450ac9c6529872ee1924fcb0962ff5634834f817040f444118116f4e516", 390),
            "tensors/model-00001-of-00021.safetensors": ("ebf3648c5f4cd1f24e79789e7803498dc4e74cb52515cc515b2d22cf8161953b", 5000643504),
            "tensors/model-00002-of-00021.safetensors": ("79a643fc5c024089cecd32ca27dc43e671cbec70ff3628b728909b7656ac43ec", 5002792096),
            "tensors/model-00003-of-00021.safetensors": ("c45f942203db4c7f5a1071700b93b908495cc790271acddfff39091c2b953923", 5002927400),
            "tensors/model-00004-of-00021.safetensors": ("071ab9cf963ca0f1a6a194b4cec485f5de18ef9804da915b2e6abd0eb0c707af", 5003194672),
            "tensors/model-00005-of-00021.safetensors": ("f80d17870eb1d36917257494770984953476583c57737f61fdbd341c957b9715", 5003151448),
            "tensors/model-00006-of-00021.safetensors": ("3e9183d4ebb267fa92429184d5132d302cb1a98fd049149e5d01dccd4ca65795", 5002892148),
            "tensors/model-00007-of-00021.safetensors": ("aa1ad959c4d62e0bc4600fd0b57cc2939b463e9fb53dc01020e188552b52ce5a", 5002907708),
            "tensors/model-00008-of-00021.safetensors": ("0b18844027be74b84b240f23bf3a744bc29b35de0bd384f41c40cd85e6339326", 5003103756),
            "tensors/model-00009-of-00021.safetensors": ("2d0b6c66790c17f8b1fdcf442f541778c8f0a381aca26c11b9d7cfcf7c96f2f0", 5002976316),
            "tensors/model-00010-of-00021.safetensors": ("3ed9bd73745aebf6dc136f437b67d6b9fc3d38d25ad84300b399164bc87a72b7", 5002834136),
            "tensors/model-00011-of-00021.safetensors": ("4936ff28c6cc8b66653ddb9cae28bc284569a1a2f7116819a017dc1a0e517ed8", 5002685828),
            "tensors/model-00012-of-00021.safetensors": ("dd7df5a6ff73e9960412243f744eab9ec35f4be40da5bb158dc4ba8796b33742", 5002912920),
            "tensors/model-00013-of-00021.safetensors": ("28a455c8ea4ebaa847fb4cbed2bc1de9eff0b501dd3f848a3a3cfc38778e8500", 5003237060),
            "tensors/model-00014-of-00021.safetensors": ("6941676e685abf9817d9c48a17fdeda20b2b72d16217555252aa4c602b7f98b8", 4845006312),
            "tensors/model-00015-of-00021.safetensors": ("2a1129b5acfc24a45bf402aa63dcef08b531aedfdaf5233c65fd3d12dc303fdd", 4860574920),
            "tensors/model-00016-of-00021.safetensors": ("635e97fbad78fa988647d407e2b58e55d551ef94d798c9b6fb5550de25e86429", 4950031028),
            "tensors/model-00017-of-00021.safetensors": ("bf60d564d89a805b67f8be5f2847a1b1567a70dbc23d19754395c127568474ad", 4950030896),
            "tensors/model-00018-of-00021.safetensors": ("c5bde22f9364e82eb25973456795592fdcb4b158bc2095898979a2566bf4c562", 4950030896),
            "tensors/model-00019-of-00021.safetensors": ("da3dc3b4f428f5b9dd53362691043d0242f48d03adca9b7b553bd9f3a1e96350", 4950030904),
            "tensors/model-00020-of-00021.safetensors": ("4978bb6b8480cfc02d3c8bc84ba86202889f5f10d090bb17c21fee663cea7683", 4950030904),
            "tensors/model-00021-of-00021.safetensors": ("48203838f2c76921bddbf1cc51d20a23858c128821a21add55fa1778e5e25283", 2700016864),
            "tokenizer.json": ("0997f410c57a1f4e53b09e4be8f4a172d90edd9564368fb0847030937229b9f3", 12809320),
            "tokenizer_config.json": ("b11349aafa7cdc6a320767cf7ceb29ed82f7eda5d65e8e0819e76f0ce947bf27", 17928),
            "video_preprocessor_config.json": ("7768af27c1fafa9cc9011c1dc20067e03f8915e03b63504550e11d5066986d13", 385),
            "vocab.json": ("ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003", 6722759),
        },
    },
    "thinkingmachines/Inkling-2-Mini": {
        "dir": "Inkling-2-Mini",
        "family": "inkling",
        "desc": "Inkling 2 Mini MoE 26B 3.5B actif NVFP4 Apache-2.0 DSpark speculator",
        "poids_go": 20.16,
        "vram_go": 20.2,
        "kv_ko": 192,
        "part_min": 0.6,
        "comfyui_ok": True,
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
        "desc": "Qwen3.5 9B AWQ 4 bits MTP",
        "poids_go": 9.07,
        "vram_go": 9.1,
        "kv_ko": 64,
        "part_min": 0.6,
        "comfyui_ok": True,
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
        "desc": "Qwen3.5 4B AWQ 4 bits MTP petites cartes",
        "poids_go": 4.04,
        "vram_go": 4.0,
        "kv_ko": 64,
        "part_min": 0.6,
        "comfyui_ok": True,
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

ORDRE = (
    "nvidia/Qwen3.8-Flash-Next-FP4-Local",
    "thinkingmachines/Inkling-2-Mini",
    "cyankiwi/Qwen3.5-9B-AWQ-4bit",
    "cyankiwi/Qwen3.5-4B-AWQ-4bit",
)


def kv_go(repo, ctx, seqs):
    return MODELS[repo]["kv_ko"] * 1024.0 * ctx * seqs / 1e9


def vram_requise_go(repo, ctx, seqs):
    return MODELS[repo]["vram_go"] + kv_go(repo, ctx, seqs) + ACTIVATIONS_GO


def part_vllm(repo, comfyui):
    if comfyui:
        return PART_VLLM_AVEC_COMFYUI
    return max(PART_VLLM_AVEC_COMFYUI, MODELS[repo]["part_min"])


def choisir(vram_go, ctx, seqs, comfyui=True, fraction=None):
    for repo in ORDRE:
        m = MODELS[repo]
        if comfyui and not m["comfyui_ok"]:
            continue
        part = part_vllm(repo, comfyui)
        if fraction is not None and not comfyui:
            part = max(part, fraction)
        budget = vram_go * part
        for c in sorted({ctx, 16384}, reverse=True):
            if c <= ctx and vram_requise_go(repo, c, seqs) <= budget:
                return repo, c, part
    for repo in ORDRE:
        m = MODELS[repo]
        if comfyui and not m["comfyui_ok"]:
            continue
        part = part_vllm(repo, comfyui)
        for c in (8192, 4096, 2048):
            if vram_requise_go(repo, c, seqs) <= vram_go * part:
                return repo, c, part
    return None, 0, 0
