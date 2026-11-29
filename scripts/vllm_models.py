#!/usr/bin/env python3
"""
Modeles vLLM (serveur NVIDIA) : poids safetensors + empreinte SHA-256 de chaque fichier.

vLLM ne lit pas le GGUF : chaque modele est un depot Hugging Face de safetensors.
Une revision est figee par modele : le telechargement est reproductible.

Le choix du modele depend du BUDGET vLLM (part de la carte reservee a vLLM),
pas de la VRAM brute : poids + cache KV (ctx x requetes) + activations.
"""

# Ko de cache KV par token et par sequence (2 * kv_heads * head_dim * couches, KV en FP8).
# ESTIMATION PRUDENTE : ces modeles sont hybrides (1 couche sur 4 en attention complete), le cache
# reel est environ 4 fois plus petit ; on compte toutes les couches pour ne jamais surdimensionner.
KV_KO_PAR_TOKEN = {
    "nvidia/Qwen3.6-35B-A3B-NVFP4": 40,
    "Qwen/Qwen3.6-27B-FP8": 128,
    "cyankiwi/Qwen3.5-9B-AWQ-4bit": 64,
    "cyankiwi/Qwen3.5-4B-AWQ-4bit": 64,
}

# Memoire d activations reservee (evite que vLLM s ecrase au demarrage)
ACTIVATIONS_GO = 1.5

MODELS = {
    "nvidia/Qwen3.6-35B-A3B-NVFP4": {
        "dir": "Qwen3.6-35B-A3B-NVFP4",
        "poids_go": 23.42,
        "files": {
            "chat_template.jinja": ("e84f32a23fdda27689f868aa4a1a5621f41133e51a48d7f3efcbea2839574259", 7764),
            "config.json": ("58aefa1c9eff7989f431d748f2ddec39446cb1fd2a69acc46e285c6a37b0cecc", 58110),
            "configuration.json": ("c1b09db419119513247e9b8b912c4b9897106c9b20c6cada7e107d993c5435eb", 58),
            "generation_config.json": ("e70c136c1b78ddc1fb0905bac8e733a4dc448d4f852a5dd75143fffc70be550e", 202),
            "hf_quant_config.json": ("75fe7cc8d5836b58734e05ee67423a4ce91d602aaad45c8173a1b7597cd57663", 35085),
            "model-00001-of-00003.safetensors": ("07141c2db92e47bc08777132cd1a0323faf300eab3a7d7c111bc2bf075fda050", 10006877608),
            "model-00002-of-00003.safetensors": ("6dea9c759a0f941cf9e1cc1501216b0e107966a66c90425050e212efbd053f02", 10003595752),
            "model-00003-of-00003.safetensors": ("9758875fc55e49561165f4a44342b654c123c3e25c6811b34abb83553fb1a164", 3413864960),
            "model.safetensors.index.json": ("d67403a4e9793c0ba8a136baf14b3b76ec7b32c822267978084895e07ebd8a3e", 13726227),
            "preprocessor_config.json": ("27225450ac9c6529872ee1924fcb0962ff5634834f817040f444118116f4e516", 390),
            "tokenizer.json": ("5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42", 12807982),
            "tokenizer_config.json": ("5186f0defcd7f232382c7f0aebcd2252d073bb921ab240e407b7ae8745d2b29b", 16718),
            "video_preprocessor_config.json": ("7768af27c1fafa9cc9011c1dc20067e03f8915e03b63504550e11d5066986d13", 385),
            "vocab.json": ("ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003", 6722759),
        },
    },
    "Qwen/Qwen3.6-27B-FP8": {
        "dir": "Qwen3.6-27B-FP8",
        "poids_go": 16.38,
        "files": {
            "chat_template.jinja": ("1b8361565cc35d47551d342214cff341c0f1a9685ce529c7ce31de0ed3616248", 7816),
            "config.json": ("885e6830f8d6883fefd63e3608c267452da2e6ce353a3494f42a7aa3d70c8434", 51346),
            "configuration.json": ("2d4464e2ead06bc9bc718c781309ad1e7baded626d66e8dcdc8b469ba185faf0", 51),
            "generation_config.json": ("e70c136c1b78ddc1fb0905bac8e733a4dc448d4f852a5dd75143fffc70be550e", 202),
            "layers-0.safetensors": ("5a6c052e37a754549e8f81c6fb32b050419f0fc2f71598817e08d0446b3f309d", 383865448),
            "layers-1.safetensors": ("9a2efd1048386e560c8241c7b972e213b516f0cbeafc4de6f486bd7faddb8c39", 383865448),
            "layers-10.safetensors": ("ebc4fd84671c2ac2d8d7b8da3707ed5d30738771a22eecc883d707521ed513a0", 383865472),
            "layers-11.safetensors": ("9daf0f0b763489c0869061669293f93213d6060b1b0c88061b53bb97f9082cd6", 372313760),
            "layers-12.safetensors": ("922729fcaedaece39e7b0fba137e3b900fbc3fe6bd8a85b16a215658be86938f", 383865472),
            "layers-13.safetensors": ("61c0a820b09d58e45e516c56532007155b0fd214c11fa8906640c9217da95c84", 383865472),
            "layers-14.safetensors": ("c2faab3a2ecddde0e762b3870c75f6fd83886edbabbd99ac40d641122d29e652", 383865472),
            "layers-15.safetensors": ("e75fbe4de60c0420912b91f379c29c95a49644feee6fe8a0bd3dd638ae07ea2b", 372313760),
            "layers-16.safetensors": ("84776e1d0a62c40730a4bc0f0e2c68242ba9a6150975d8992747fb6ecc0ebfcc", 383865472),
            "layers-17.safetensors": ("c7e32717b97f9553d62734f01bed4cc970dcf6bd3d5ba67c7704290656523d7e", 383865472),
            "layers-18.safetensors": ("1c6aed5f416dee34bb7ccfc322e0aa33f192b40afeab4b69fce784b2b349e253", 383865472),
            "layers-19.safetensors": ("63e1b8af41de9851ed279f9d4f42566febf81d13ae47e469ea1009a26c6b64e0", 372313760),
            "layers-2.safetensors": ("c2709097f77e8ec7204f908f54d7b84343139163e600815789124cbf15a709c6", 383865448),
            "layers-20.safetensors": ("c5945b2e40f3d97cb01d0cedcb60ea36f61ab585179ab0c02fdeec3d360f724d", 383865472),
            "layers-21.safetensors": ("c8a7696ad5cd1be016cfc553351ee4b588f3d972084dd47028db8dba9b113870", 383865472),
            "layers-22.safetensors": ("08481a6a46057d0bcdcd2598d4f67d5f821725fc483800cd360c2d7047907e08", 383865472),
            "layers-23.safetensors": ("13b2ba6536c77330fa1c40e91c4c707d5086803299e0f57dd03142bb28faaaa4", 372313760),
            "layers-24.safetensors": ("0f7855ee6b018e707d015f445f7e8b9542003104dbd0436e83e8c0dec73bdd17", 383865472),
            "layers-25.safetensors": ("fe49c034e095263e51b391895ccb5098741e06d75a6788769beb72fd50708846", 383865472),
            "layers-26.safetensors": ("14f086ff505e9df89c2fb938c947b0d023f6f19d3cecdc7f03a70caf36ea6ed4", 383865472),
            "layers-27.safetensors": ("4fa89a43e7196b18e6c67478aeedc1b3ab4853fa3bc4305d4ac73341b70e7e24", 372313760),
            "layers-28.safetensors": ("f10aecd4f9800052bbf1ad2cca939eb44dc205d42ff546096ce9212bd6eae411", 383865472),
            "layers-29.safetensors": ("633058fe6f1ec434c79e5c50d04c83b1955d52ca1889b1adca0e2db1cad9fa16", 383865472),
            "layers-3.safetensors": ("a874cf17d3480894aa13eb34568e1025f10c4d6b96f483cd93be583849312a0f", 372313744),
            "layers-30.safetensors": ("f9af47cefbdb300129c25eee1127c50629d9a2eba7f862a58a430a2cb378cf55", 383865472),
            "layers-31.safetensors": ("2a2e87f569b5da06a87b83df628cb27f491f3dbed55ca82054820cb382cffd2e", 372313760),
            "layers-32.safetensors": ("ca63c9dc522a1f0efd39e2cd7f5fb0efdb4274eabce5c15cc9aab11463cb3bb8", 383865472),
            "layers-33.safetensors": ("bb8eb220efa6a599a4ee29914d59ca26fe13fe64ec6f9a5ccff300432abc572b", 383865472),
            "layers-34.safetensors": ("6e08147ff5c8e0d5d7207d62ede78d6194f1453165cfab940743ff327bb0e6e5", 383865472),
            "layers-35.safetensors": ("f4391ffd8245e648eeaad69954721f106ea0423a56f9abee921d3d2880d98c03", 372313760),
            "layers-36.safetensors": ("5b077d63785d5c2b20ab5c0b8895b08941af08bb5685a1b6a5a3292c3eac638f", 383865472),
            "layers-37.safetensors": ("d38c28d8c86cc147e5edc1935dec46687a6b3a8bc0d712e829003dd9cd4fab7d", 383865472),
            "layers-38.safetensors": ("1628a41fa5d3dbcf2ffde423530a9e94e7228e247e922e2269bd348071a76365", 383865472),
            "layers-39.safetensors": ("889c827bbff3fa6b78558dcdfd24670894b8a450395ec418e7a4f3202789e0b1", 372313760),
            "layers-4.safetensors": ("9eb31d85023776894347a56101ee067f369d0d3c024f1331f5c7cba1f45b6df4", 383865448),
            "layers-40.safetensors": ("5f90d2b2d16e5c51a078f21eed843d80c22af71401669577d274ea7f2c1ce95f", 383865472),
            "layers-41.safetensors": ("80877a16835f7311a112ad0bbaf1d19997142ea3e1df95ffe446fd52ad1f80d8", 383865472),
            "layers-42.safetensors": ("c1bf34d1a3e4d36b342c5c680bb12c4ce74f02530dff33b735fad27470ef2594", 383865472),
            "layers-43.safetensors": ("10eceff499a24e0072a40b960671f00fc5012d7451f22cb6883f358e085ce276", 372313760),
            "layers-44.safetensors": ("673543b94e59003265ae648bba11389c6735ee3264ec164108b6db99f1219587", 383865472),
            "layers-45.safetensors": ("77b8c7a9cc451a378ee8d6927ce1c4b9664adb83c4786440eec099591dc98f32", 383865472),
            "layers-46.safetensors": ("9ee06b8029b7812644bd5fb01b8bfea7b640353769d094ae59d8c82d986a8b7b", 383865472),
            "layers-47.safetensors": ("6a8e0ddb389485965cd30bd0a90d1be5e1acb65cb6311ce337199f268c3120f6", 372313760),
        },
    },
    "cyankiwi/Qwen3.5-9B-AWQ-4bit": {
        "dir": "Qwen3.5-9B-AWQ-4bit",
        "poids_go": 9.07,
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
        "poids_go": 4.04,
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


def kv_go(repo, ctx, seqs):
    # Cache KV occupe en Go pour une longueur de contexte et un nombre de requetes.
    ko = KV_KO_PAR_TOKEN[repo]
    return ko * 1024.0 * ctx * seqs / (1024.0 ** 3)


def vram_requise_go(repo, ctx, seqs):
    # VRAM totale necessaire : poids + cache KV + activations.
    return MODELS[repo]["poids_go"] + kv_go(repo, ctx, seqs) + ACTIVATIONS_GO


def choisir(vram_go, ctx, seqs, fraction):
    # Choisit le plus gros modele qui tient dans le budget vLLM (fraction de la carte).
    # Renvoie (repo, ctx_effectif) ou (None, 0) si rien ne tient.
    ordre = (
        "nvidia/Qwen3.6-35B-A3B-NVFP4",
        "Qwen/Qwen3.6-27B-FP8",
        "cyankiwi/Qwen3.5-9B-AWQ-4bit",
        "cyankiwi/Qwen3.5-4B-AWQ-4bit",
    )
    budget = vram_go * fraction
    for repo in ordre:
        if vram_requise_go(repo, ctx, seqs) <= budget:
            return repo, ctx
    # Aucun modele ne tient avec le contexte demande : on reduit le contexte.
    for repo in ordre:
        for c in (16384, 8192, 4096, 2048):
            if vram_requise_go(repo, c, seqs) <= budget:
                return repo, c
    return None, 0

