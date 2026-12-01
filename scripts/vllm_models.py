#!/usr/bin/env python3
# Modeles vLLM (serveur NVIDIA) : poids safetensors + empreinte SHA-256 de chaque fichier.
# vLLM ne lit pas le GGUF : chaque modele est un depot Hugging Face de safetensors.
#
# Le choix se fait sur le BUDGET vLLM (part de la carte reservee a vLLM) : poids en VRAM +
# cache KV (contexte x requetes concurrentes) + 1,5 Go d activations.
# part_min = fraction minimale de la carte exigee par ce modele.
# comfyui_ok = False : ce modele ne peut pas partager la carte avec ComfyUI.
# arch = None : disponible partout ; sinon architecture requise (le conteneur b12x est amd64).
#
# kv_ko = KB de cache KV par token et par sequence.
# Mesure sur config.json : 2 * kv_heads * head_dim * (couches a attention COMPLETE uniquement).
# Ces modeles sont hybrides (Gated DeltaNet) : une couche sur N porte tout le cache KV.
# Compter toutes les couches surestimait d un facteur 4 (ou sous-estimait).

ACTIVATIONS_GO = 1.5
PART_VLLM_AVEC_COMFYUI = 0.6

MODELS = {
    "nvidia/Qwen3.8-Flash-Next-FP4-Local": {
        "dir": "Qwen3.8-Flash-Next-FP4-Local",
        "family": "qwen38",
        "desc": "Qwen3.8-Flash-Next FP4 local NVIDIA, MoE 512 experts, table PLE offloadee en RAM (conteneur b12x)",
        "poids_go": 102.26,
        "vram_go": 73.2,
        "kv_ko": 12,
        "part_min": 0.975,
        "comfyui_ok": False,
        "arch": "amd64",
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
    "nvidia/Qwen3.8-27B-NVFP4-QAD": {
        "dir": "Qwen3.8-27B-NVFP4-QAD",
        "family": "qwen27b",
        "desc": "Qwen3.8-27B NVFP4 QAD NVIDIA, MoE 64 couches, tetes MTP",
        "poids_go": 19.92,
        "vram_go": 13.2,
        "kv_ko": 32,
        "part_min": 0.6,
        "comfyui_ok": True,
        "arch": None,
        "files": {
            "LICENSE": ("bbedc3fda3305820b977265f01b8619d87570a6739de3a5582c3464840f1e57a", 11544),
            "chat_template.jinja": ("c3cf9e34abf4f9e36c2d72165aa9c132d3e2a725b6c2586aaa3a8af9d7a81041", 8952),
            "config.json": ("c278c65559459f9f1beaf18f4fe8fd03ff8385986d77fb884be8eccf57d72fb6", 101574),
            "generation_config.json": ("0ceb40dd22663ead8d1122e21c5bec9fc703da974485a7e493b301e382fa7f57", 244),
            "hf_quant_config.json": ("ab3d512a1b841e4d05ad961c92b9a488e7cff9564993fee984414e7e047fdd71", 67758),
            "merges.txt": ("a9d356d7bdf1ef4949e3e748e95b8e10ad9d4e2e838eddc38a0a7b6b94d1db8d", 3353259),
            "model-00001-of-00064.safetensors": ("c8e85668c61d0c7c7d2df6f2b3cdcfb3acf7f7787bd482178280ea9100af1663", 3731132920),
            "model-00002-of-00064.safetensors": ("25dc0d5a5ff2661f6da9cc686656a5b147a3abba05e9226f7b36110d2b21b78f", 266837960),
            "model-00003-of-00064.safetensors": ("f34ad04adf5e31d69c4da1ea4d95bba5abe7e37ea29444cdb68d30fe97242ffb", 266837960),
            "model-00004-of-00064.safetensors": ("170dc48f667a90a17b8eb7ba2e0b168f15d9f8a12fd5a2d39b9d4638f336b500", 255287632),
            "model-00005-of-00064.safetensors": ("b197f6858ddf44ff9d35f24c7b962731b2272df1c09a3bb11b58ca2cca6dabff", 266837960),
            "model-00006-of-00064.safetensors": ("a295f4be3dad929a9f0bf75d307e448984fd59972e05ca1dde899e05848b9aa4", 266837960),
            "model-00007-of-00064.safetensors": ("3dcf9fa6ca1f79f896f228060a614e03a7d0928393316dd8b2fcf35bcbbb8921", 216375640),
            "model-00008-of-00064.safetensors": ("991fd2b8bbd5bbb9cc1d8d7072e1a30686b3bfc4005a6e8d8c3dfd5e1d08718d", 255287632),
            "model-00009-of-00064.safetensors": ("c98482877b8061ef271c4517dbad457ecd9c9e32bf5a6fb631f93687c6767333", 216375640),
            "model-00010-of-00064.safetensors": ("e4f87ea3518bbe5ce65bc426006c26fd7936beae3915e482a5bf12f96ebaf5ba", 216375640),
            "model-00011-of-00064.safetensors": ("09ae68b9c97717d787f4760ac1805d6056a806776848fca0ec6532533d99bfbf", 216375672),
            "model-00012-of-00064.safetensors": ("18d29de9fb9ceb0f6823dfbec3b9a8bd179325d171aeedced8269c9b7089e9b5", 255287664),
            "model-00013-of-00064.safetensors": ("aa14a2dbc6f0e48ef54f568e3c6c27337c89d8631c84356456a266f2c04d7d05", 216375672),
            "model-00014-of-00064.safetensors": ("f9911e6966cb50101f314aff655b92264e64ad49d64a50ebb98c71eb09ef1f21", 216375672),
            "model-00015-of-00064.safetensors": ("3516c3507f3b53ccb470e2a0546740a2d2198eb40c816cef01cc2220b781d819", 216375672),
            "model-00016-of-00064.safetensors": ("343b367b5072d9af0587f111addb1a68bd54f7d23592f27c51fbd3a8dad1e01e", 255287664),
            "model-00017-of-00064.safetensors": ("4d2170cab1aa763c6093b5596aea6bb7233cd0f56be485826aae2508d99c96ac", 216375672),
            "model-00018-of-00064.safetensors": ("98aac4f6d5b054616e22d2a1dd1edbca77b272ae96c34c79d51d78503870a4d6", 216375672),
            "model-00019-of-00064.safetensors": ("fa7063038bb801973b4224e0c6af556fa48acc8a74b589d94b84717758b6ef40", 216375672),
            "model-00020-of-00064.safetensors": ("12ee9e8ea3705c0e76c1bf07812b12eae7452da01388c47d68fead8bc3555279", 255287664),
            "model-00021-of-00064.safetensors": ("0c5e5c01a9f63a4b9934645b0f83c455ca7fa73271c13172d5ecb1d1c9ddfae1", 216375672),
            "model-00022-of-00064.safetensors": ("d8f64f3b12a44eb90ac3f632ff3193e212e01326c57bb071f108ab70857ea529", 216375672),
            "model-00023-of-00064.safetensors": ("251f3415ba91e0044de7e4db6b318738572d9e8f00675c55769d8992a58b673c", 216375672),
            "model-00024-of-00064.safetensors": ("f8bfe854f15914b6865d728a1d2b3072c4e8ed569ddcdf3eeb0d40a5144be8ea", 255287664),
            "model-00025-of-00064.safetensors": ("b46895194cc958bd82b2e843e5b930c1a49cd2d78520e7dd13b242c557033e97", 216375672),
            "model-00026-of-00064.safetensors": ("7d97539e2923a063146bee23db15e7a70bdf6dab8b31004284360bb02dd0429b", 216375672),
            "model-00027-of-00064.safetensors": ("72f4774f920c4197d7b94547a0be6f1f2f0e38289d0040f6f5d4cd3e5a3ba356", 216375672),
            "model-00028-of-00064.safetensors": ("38ce333851fee8b2ec6e62019e33210fafdf10745eecf69f5fa9318188d78b3d", 255287664),
            "model-00029-of-00064.safetensors": ("0de6594d2e810ef3879ebe134f8109d8dca0de6782ab37711493e97c4a9d7d0f", 216375672),
            "model-00030-of-00064.safetensors": ("d8eff241493b9e8806846952ad24875d02b87e28dfde6cc770ed39030a8cc852", 216375672),
            "model-00031-of-00064.safetensors": ("88814c5935da4dd8c46374f0523312130fb1ae6b50813320096491fbc0d15b9c", 216375672),
            "model-00032-of-00064.safetensors": ("883b235767951e40748c48a6a0f874c15867599795c3a170a4c9f32a6bc24f95", 255287664),
            "model-00033-of-00064.safetensors": ("77aefe065c9dde76b3d2e6cdb08e14f53955fc3ba18abde57860b84854b6de90", 216375672),
            "model-00034-of-00064.safetensors": ("fe9e8dea7488f086de2301d891d73c08e8ca73a2d33f6dfb8cf887879c039371", 216375672),
            "model-00035-of-00064.safetensors": ("4eb16eafcbaf5c42d77d9a841b4697c63e0decd2a0de9790dcc59538f1d34e84", 216375672),
            "model-00036-of-00064.safetensors": ("e38a7684430eea85c8022bf2f2ae5010fcd964b91ce216b4e304eeff6a74d8d6", 255287664),
            "model-00037-of-00064.safetensors": ("bef17a77ef537feafcb891e6600e05868ccdde25482f02583523cf0297fd2299", 216375672),
            "model-00038-of-00064.safetensors": ("b79a957f3d43375063534df61f7a838ce17b33ebc0850e9f98d74b7a0d18e89e", 216375672),
            "model-00039-of-00064.safetensors": ("afe3ff2888073d63c9b3f852e090eb32f73ff1a8b1496555c07da141eb0b4288", 216375672),
            "model-00040-of-00064.safetensors": ("31649e987a6674857a8e777fb7677a49493ac4a146a8f6e63249d5e7d99ba218", 255287664),
            "model-00041-of-00064.safetensors": ("db7be98cfd4cec24a7503b0dd72715ff90af0ac59f4fd07973c0fc19626f8b1c", 216375672),
            "model-00042-of-00064.safetensors": ("1982d0b384f5303da45c7dba09b11301029181753d202b9aac5811a016ceab9d", 216375672),
            "model-00043-of-00064.safetensors": ("4b67807ebdb6aef6d9a66fedd3c39f1ca981fcb009a407e504299bb0aea59b3f", 216375672),
            "model-00044-of-00064.safetensors": ("575293ca9d181837b72265c405292ec6b488c67dd2ae0c6c84db6b9fa756444a", 255287664),
            "model-00045-of-00064.safetensors": ("fe7693222844201f7e86c0f3c6138244a0ae519c727c5176e5208a5dbd7f6da4", 216375672),
            "model-00046-of-00064.safetensors": ("531ab6d60b193367b8da99bae2ad893244bc43152c9772584c821f1ee8b3d8a5", 216375672),
            "model-00047-of-00064.safetensors": ("70b63286a2e89853b5c2c5fcd912941b02d2b80e2077206cfb1218b00732a190", 216375672),
            "model-00048-of-00064.safetensors": ("adc33e637955ed8d5b7c4ec7329b37902b2a6fe57d04fe16a8c08fc31e1dee44", 255287664),
            "model-00049-of-00064.safetensors": ("97776408787a46d5066f9243afafa3669ac435601a2424e16d8e0013114c6eb0", 216375672),
            "model-00050-of-00064.safetensors": ("77afc5227e3c70d0e135077a6012a4f1c470ce256039bb1aa27a52a8e30b6e17", 216375672),
            "model-00051-of-00064.safetensors": ("497f661b4fbe6e7069da67ad9e884d5cd54a66402283fe6f9550186d3da5b111", 216375672),
            "model-00052-of-00064.safetensors": ("3eaa1d0d177f7ef012a206395b3edc784cb7e99b4e1997c48b7f8b5c591dc855", 255287664),
            "model-00053-of-00064.safetensors": ("13872a6be282b2035d914562912d9e32e04c0822041fb9cc7acbcc7d474609be", 216375672),
            "model-00054-of-00064.safetensors": ("39e326fce381fa6746b4ec0e57da3166f8c053dbd3f80be21f3eb6ba74a09424", 216375672),
            "model-00055-of-00064.safetensors": ("a959f466e82eabd0b302c139eaff58f19662e48aa052bfa84d74d8f53d88a5eb", 216375672),
            "model-00056-of-00064.safetensors": ("cb4536a2f49c0c2119e591af882989c492137dad549d4b50c031af0a0c249e75", 255287664),
            "model-00057-of-00064.safetensors": ("ca77b90b543b5c99d991f0866ca1e429ffac2841a5ae7aa4a9797eda761a7788", 216375672),
            "model-00058-of-00064.safetensors": ("073bc41ef69badef813ae9c58cfc746fc62b281897c82b886d82b860b0c52d72", 266837992),
            "model-00059-of-00064.safetensors": ("f87f5a0d8c3de779ab3aec5362d23dbdb0a5999ab23645af2156c4970c911e07", 266837992),
            "model-00060-of-00064.safetensors": ("49479717bd97cce9566192f7b83785a77e3bfc031d08165be2567109dbae8e3a", 255287664),
            "model-00061-of-00064.safetensors": ("3b0143665aa535dc6c3cf15bfab34d2b2567448aa081fa37a8d6296f39bc88ea", 266837992),
            "model-00062-of-00064.safetensors": ("658040cbeea981a05362bff9bba760580a857a07043ca770416e2114fc5bf217", 266837992),
            "model-00063-of-00064.safetensors": ("a6b042b2d0f19cf69affe3ebdc6e2f8477fcf98f6ae374707307b67af0262046", 266837992),
            "model-00064-of-00064.safetensors": ("7e8660228b7d6e0c6d990a42a6d295ff01d264509b564cc1ebf82e70cdf3c217", 1714971640),
            "model.safetensors.index.json": ("d9d8af94fbb6e0d5c697b168236f8a4451eb9e1471f65a0051bbbe4b1f5a3d8b", 236474),
            "preprocessor_config.json": ("3a159dfec9978a186a72ba085e0ad6a050f3968d8b364218d7bd13f5c89381f2", 443),
            "tokenizer.json": ("0997f410c57a1f4e53b09e4be8f4a172d90edd9564368fb0847030937229b9f3", 12809320),
            "tokenizer_config.json": ("b11349aafa7cdc6a320767cf7ceb29ed82f7eda5d65e8e0819e76f0ce947bf27", 17928),
            "video_preprocessor_config.json": ("7768af27c1fafa9cc9011c1dc20067e03f8915e03b63504550e11d5066986d13", 385),
            "vocab.json": ("ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003", 6722759),
        },
    },
    "thinkingmachines/Inkling-2-Mini": {
        "dir": "Inkling-2-Mini",
        "family": "inkling",
        "desc": "Inkling 2 Mini MoE 26B 3,5B actifs NVFP4 Apache-2.0, speculator DSpark inclus",
        "poids_go": 20.19,
        "vram_go": 20.2,
        "kv_ko": 48,
        "part_min": 0.6,
        "comfyui_ok": True,
        "arch": None,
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
            "tiktoken/tokenizer.model": ("f170372dd655728909228220d77cf6b8104a59f38a91262a7d2c4027906ec0d8", 3386494),
            "tokenizer.json": ("7f332727f9a3f093dd452a39cc978e6757627e5dad1b0673aa4e75174f236dd6", 26178678),
            "tokenizer_config.json": ("bf09342d285139fd37ce10c70878af1d52cb390e9901e10248654293a80ee636", 13235),
        },
    },
    "cyankiwi/Qwen3.5-9B-AWQ-4bit": {
        "dir": "Qwen3.5-9B-AWQ-4bit",
        "family": "qwen",
        "desc": "Qwen3.5 9B AWQ 4 bits, tetes MTP",
        "poids_go": 9.09,
        "vram_go": 9.1,
        "kv_ko": 16,
        "part_min": 0.6,
        "comfyui_ok": True,
        "arch": None,
        "files": {
            "LICENSE": ("bbedc3fda3305820b977265f01b8619d87570a6739de3a5582c3464840f1e57a", 11544),
            "chat_template.jinja": ("a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715", 7756),
            "config.json": ("253e45b0c2b5716f70601423ed2b47cba6ec196ca036bf1a8d7bfe29e5901279", 12385),
            "generation_config.json": ("a33e6e9d6ec02519266a2b1d6eb573cb2bd83e46a021a6d59ab605f86aecaf3a", 120),
            "merges.txt": ("a9d356d7bdf1ef4949e3e748e95b8e10ad9d4e2e838eddc38a0a7b6b94d1db8d", 3353259),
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
        "poids_go": 4.06,
        "vram_go": 4.0,
        "kv_ko": 16,
        "part_min": 0.6,
        "comfyui_ok": True,
        "arch": None,
        "files": {
            "LICENSE": ("bbedc3fda3305820b977265f01b8619d87570a6739de3a5582c3464840f1e57a", 11544),
            "chat_template.jinja": ("a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715", 7756),
            "config.json": ("6ab1e4f1d1695f687accde679fee33835b848b1825f1948a3d558c1a399bb7dc", 11865),
            "generation_config.json": ("a33e6e9d6ec02519266a2b1d6eb573cb2bd83e46a021a6d59ab605f86aecaf3a", 120),
            "merges.txt": ("a9d356d7bdf1ef4949e3e748e95b8e10ad9d4e2e838eddc38a0a7b6b94d1db8d", 3353259),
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

# Qwen3.8-27B (quantification NVIDIA) en tete pour les grosses cartes (RTX 5090, RTX 6000D, RTX PRO 6000) :
# decision du 2026-12-01. Inkling-2-Mini (Apache-2.0) vient ensuite : il demande PLUS de memoire que le
# 27B NVFP4 (20 Go de poids, cache KV lourd), il n'est donc jamais retenu a sa place. Plus petits : Qwen3.5
# officiel en AWQ 4 bits. Aucun modele « Uncensored / Heretic ».
ORDRE = (
    "nvidia/Qwen3.8-27B-NVFP4-QAD",
    "thinkingmachines/Inkling-2-Mini",
    "nvidia/Qwen3.8-Flash-Next-FP4-Local",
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


def compatible(repo, arch):
    # Un modele exigeant une architecture precise n est propose que sur cette architecture.
    exige = MODELS[repo]["arch"]
    return exige is None or arch is None or exige == arch


def choisir(vram_go, ctx, seqs, comfyui=True, fraction=None, arch=None):
    # Plus gros modele qui tient dans le budget vLLM. Renvoie (repo, ctx, part) ou (None, 0, 0).
    budget = vram_go * fraction if fraction else None
    for repo in ORDRE:
        m = MODELS[repo]
        if comfyui and not m["comfyui_ok"]:
            continue
        if not compatible(repo, arch):
            continue
        part = part_vllm(repo, comfyui)
        if fraction is not None and not comfyui:
            part = max(part, fraction)
        if budget is None:
            budget = vram_go * part
        # Le contexte demande, puis des paliers decroissants : on garde le plus long qui tient.
        paliers = sorted({ctx, 16384} | {c for c in (262144, 131072, 65536, 32768) if c < ctx}, reverse=True)
        for c in paliers:
            if c <= ctx and vram_requise_go(repo, c, seqs) <= budget:
                return repo, c, part
    for repo in ORDRE:
        m = MODELS[repo]
        if comfyui and not m["comfyui_ok"]:
            continue
        if not compatible(repo, arch):
            continue
        part = part_vllm(repo, comfyui)
        for c in (8192, 4096, 2048):
            if vram_requise_go(repo, c, seqs) <= vram_go * part:
                return repo, c, part
    return None, 0, 0

