#!/usr/bin/env python3
"""Tests de scripts/appliquer_plan_gpu.py : plan GPU -> compose, basalt_config.json, LiteLLM (aucun GPU necessaire).

Avec Docker present, deux verifications reelles en plus, en lecture seule (rien ne demarre) :
  - docker compose config fond la surcharge generee dans docker-compose.yml ;
  - l'analyseur de configuration de Basalt 0.7.3 (image ustack-basalt, sans GPU ni reseau) lit les basalt_config.json.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(ICI)
sys.path.insert(0, ICI)
import appliquer_plan_gpu as ap  # noqa: E402
import catalogue_modeles as cm  # noqa: E402
import gpu_inventaire as gi  # noqa: E402
import plan_gpu as pg  # noqa: E402

cat = cm.charger()
res = []


def ok(titre, cond, detail=""):
    res.append(bool(cond))
    print(f"{'OK ' if cond else 'ECHEC'} {titre}" + (f" : {detail}" if detail and not cond else ""))


def inv(n, nom, vram, cc):
    return gi.inventaire(gi.lire_lignes("\n".join(f"{i}, {nom}, {vram}, {cc}, 590.10" for i in range(n))))


PRO = inv(8, "NVIDIA RTX PRO 6000 Blackwell Server Edition", 97887, "12.0")
B200 = inv(8, "NVIDIA B200", 183359, "10.0")
H100 = inv(8, "NVIDIA H100 80GB HBM3", 81559, "9.0")
UNE = inv(1, "NVIDIA RTX 6000D", 85651, "12.0")


def plan(inventaire, **kw):
    base = dict(politique=None, moteur=None, profil=None, modele=None, precision=None, mode=None, cartes=None,
                tp=None, requetes=None, contexte=None, image=None, image_cartes=None, image_memoire=None)
    base.update({"second_" + k: None for k in pg.SECOND_CLES})
    base.update(kw)
    a = argparse.Namespace(**base)
    return pg.construire_plan(cat, inventaire, pg.sans_question(cat, inventaire, a))


BASE_LITELLM = open(os.path.join(DEPOT, "config", "litellm", "config.yaml"), encoding="utf-8").read()


def generer(p):
    contenu, svcs = ap.fichiers(cat, p, BASE_LITELLM)
    return contenu, {s["service"]: s for s in svcs}


# 8 x RTX Pro 6000 : DeepSeek peer + Qwen4 pool + une carte image
p_pro = plan(PRO, profil="puissance", image="dediee", second_modele="auto")
f_pro, s = generer(p_pro)
rapide = json.loads(f_pro["data/basalt/basalt_config.json"])["models"][0]
puissant = json.loads(f_pro["data/basalt-2/basalt_config.json"])["models"][0]
ok("deux modeles Basalt : deux serveurs, le rapide garde le service « basalt » (alias reseau vllm)",
   s["basalt"]["alias"] == "chat" and s["basalt-2"]["alias"] == "chat-puissant", list(s))
ok("Qwen4 pool sur les cartes reelles 4,5,6 = cartes locales 0,1,2 du conteneur",
   s["basalt"]["cartes"] == [4, 5, 6] and rapide["gpu"] == "0,1,2" and rapide["gpu-mode"] == "pool", rapide)
ok("DeepSeek peer sur 0-3, kv fp8 (seules valeurs fp8/fp16 acceptees), pas de script-filter",
   puissant["gpu"] == "0,1,2,3" and puissant["gpu-mode"] == "peer" and puissant["kv"] == "fp8"
   and "script-filter" not in puissant, puissant)
ok("max-running = requetes par copie, max-context = contexte du plan",
   rapide["max-running"] == 32 and rapide["max-context"] == 32768, rapide)
ok("allowed-host : vllm seulement sur le premier serveur",
   "vllm" in json.loads(f_pro["data/basalt/basalt_config.json"])["server"]["allowed-host"]
   and "vllm" not in json.loads(f_pro["data/basalt-2/basalt_config.json"])["server"]["allowed-host"])
ok("pas de max-loaded-models (refuse par Basalt 0.7.3)", "max-loaded-models" not in json.dumps(f_pro))
ok("ComfyUI sur la carte 7 en highvram", s["comfyui"]["cartes"] == [7] and s["comfyui"]["cli_args"] == "--highvram")
compose = f_pro["docker-compose.gpu.yml"]
ok("surcharge : basalt-2 etend basalt, sans l'alias vllm, avec son propre /data",
   "service: basalt" in compose and "ai_net: {}" in compose and "basalt-2:/data" in compose, compose)
lite = f_pro["config/gpu/litellm-modeles.yaml"]
ok("LiteLLM : chat -> basalt, chat-puissant -> basalt-2",
   "model_name: chat\n" in lite and "api_base: http://basalt:8000/v1" in lite
   and "model_name: chat-puissant" in lite and "api_base: http://basalt-2:8000/v1" in lite, lite)
ok("plan.env : moteur, COMPOSE_FILE avec la surcharge, une instance d'images",
   "LLM_BACKEND=basalt" in f_pro["config/gpu/plan.env"] and "COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml" in f_pro["config/gpu/plan.env"]
   and "IMAGES_INSTANCES=1" in f_pro["config/gpu/plan.env"], f_pro["config/gpu/plan.env"])
cg = f_pro["config/litellm/config.gpu.yaml"]
ok("config.gpu.yaml : chat -> basalt, chat-puissant -> basalt-2, plus d'LLM_API_BASE pour chat, inkling garde",
   "api_base: http://basalt:8000/v1" in cg and "model_name: chat-puissant" in cg and "os.environ/LLM_API_BASE" not in cg
   and "model_name: inkling" in cg and "model_name: bge-m3" in cg, cg[:900])
ok("config.gpu.yaml : chat-puissant se replie sur chat", '{"chat-puissant": ["chat"]}' in cg)
ok("une seule instance d'images : la porte garde COMFYUI_URL (pas de COMFYUI_URLS)", "COMFYUI_URLS" not in f_pro["docker-compose.gpu.yml"])
ok("surcharge : LiteLLM lit config.gpu.yaml", "/app/config.gpu.yaml" in f_pro["docker-compose.gpu.yml"])

# Une seule carte (cette machine) + image partagee : la config d'aujourd'hui
f1, s1 = generer(plan(UNE, image="partagee"))
c1 = json.loads(f1["data/basalt/basalt_config.json"])["models"][0]
ok("une carte : gpu 0 sans gpu-mode (refuse sur une carte), alias chat", c1["gpu"] == "0" and "gpu-mode" not in c1
   and c1["alias"] == "chat", c1)
ok("une carte : ComfyUI partage la carte 0 avec le reglage actuel",
   s1["comfyui"]["cartes"] == [0] and s1["comfyui"]["cli_args"].startswith("--cache-none"), s1["comfyui"])
ok("une carte : pas de chat-puissant", "chat-puissant" not in f1["config/gpu/litellm-modeles.yaml"])

# 2 cartes images gpu-only : deux instances ComfyUI
f2, s2 = generer(plan(PRO, image="dediee", image_cartes=2, image_memoire="gpu-only"))
ok("deux cartes images : comfyui (6) et comfyui-2 (7), container_name propre, gpu-only",
   s2["comfyui"]["cartes"] == [6] and s2["comfyui-2"]["cartes"] == [7] and "container_name: comfyui-2" in f2["docker-compose.gpu.yml"]
   and s2["comfyui-2"]["cli_args"] == "--gpu-only", list(s2))
ok("deux instances : la porte les recoit (COMFYUI_URLS dans la surcharge)", 'COMFYUI_URLS: "http://comfyui:8188,http://comfyui-2:8188"' in f2["docker-compose.gpu.yml"])
ok("deux instances : IMAGES_INSTANCES=2", "IMAGES_INSTANCES=2" in f2["config/gpu/plan.env"])

# 8 x B200 : SGLang DeepSeek FP8, 2 copies tp 4
f3, s3 = generer(plan(B200, profil="puissance"))
cmd = " ".join(s3["sglang"]["commande"])
ok("B200 : deux serveurs SGLang de 4 cartes", s3["sglang"]["cartes"] == [0, 1, 2, 3] and s3["sglang-2"]["cartes"] == [4, 5, 6, 7])
ok("B200 : tp 4, ep 4, parseur d'outils deepseekv41, poids /models/DeepSeek-V4.1-Flash-1017",
   "--tp-size 4" in cmd and "--ep-size 4" in cmd and "--tool-call-parser deepseekv41" in cmd
   and "/models/DeepSeek-V4.1-Flash-1017 " in cmd and "--reasoning-parser" not in cmd, cmd)
ok("B200 : LiteLLM, deux deploiements sous le meme nom chat (repartition)",
   f3["config/gpu/litellm-modeles.yaml"].count("model_name: chat\n") == 2, f3["config/gpu/litellm-modeles.yaml"])
ok("B200 : routing_strategy least-busy", "routing_strategy: least-busy" in f3["config/litellm/config.gpu.yaml"])

# 8 x H100 debit : 8 copies Qwen4 FP8
f4, s4 = generer(plan(H100, profil="debit"))
c4 = " ".join(s4["sglang-8"]["commande"])
ok("H100 : 8 serveurs d'une carte, Qwen4 FP8 sans les reglages NVFP4 ni --ep-size",
   len([x for x in s4 if x.startswith("sglang")]) == 8 and s4["sglang-8"]["cartes"] == [7] and "--tp-size 1" in c4
   and "/models/Qwen4-35B-A3B-FP8" in c4 and "flashinfer_cutlass" not in c4 and "--ep-size" not in c4, c4)

# Une requete a la fois : pas de max-running (ERNIE et GLM refusent l'option)
f5, _ = generer(plan(PRO, requetes=1))
ok("requetes 1 : max-running absent", "max-running" not in f5["data/basalt/basalt_config.json"])
p6 = plan(PRO, modele="ernie-5.5-flash", precision="mxfp4", mode="peer", cartes=4, requetes=1)
c6 = json.loads(generer(p6)[0]["data/basalt/basalt_config.json"])["models"][0]
ok("ERNIE : pas de vision (texte seul), kv fp8", "vision" not in c6 and c6["kv"] == "fp8", c6)

# Une carte donnee deux fois : refus
p7 = json.loads(json.dumps(p_pro))
p7["second_modele"]["cartes_modele"] = [3, 4]
try:
    generer(p7)
    ok("carte en double refusee", False)
except ap.ConfigInvalide as e:
    ok("carte en double refusee", "deux serveurs" in str(e))

# ---------------------------------------------------------------- verifications reelles (lecture seule)
docker = shutil.which("docker")
if not docker:
    print("(docker absent : verifications compose et Basalt sautees)")
else:
    # Les secrets obligatoires du compose (${X:?...}) sont vides dans .env.example : valeur factice pour chacun.
    import re
    obligatoires = set(re.findall(r"\$\{([A-Z0-9_]+):\?", open(os.path.join(DEPOT, "docker-compose.yml")).read()))
    env_factice = {**os.environ, **{v: "factice" for v in obligatoires}}
    with tempfile.TemporaryDirectory() as d:
        for nom, contenu in (("pro", f_pro), ("b200", f3)):
            dossier = os.path.join(d, nom)
            for chemin, texte in contenu.items():
                os.makedirs(os.path.dirname(os.path.join(dossier, chemin)), exist_ok=True)
                open(os.path.join(dossier, chemin), "w").write(texte)
            # extends: file est relatif a la surcharge : on lui met docker-compose.yml a cote (lien).
            os.symlink(os.path.join(DEPOT, "docker-compose.yml"), os.path.join(dossier, "docker-compose.yml"))
            env = [a for f in ("versions.env", ".env.example") for a in ("--env-file", os.path.join(DEPOT, f))]
            r = subprocess.run([docker, "compose", "--project-directory", DEPOT, *env, "-f", os.path.join(DEPOT, "docker-compose.yml"),
                                "-f", os.path.join(dossier, "docker-compose.gpu.yml"), "--profile", "basalt", "--profile", "sglang",
                                "--profile", "comfyui", "config", "--format", "json"],
                               capture_output=True, text=True, timeout=120, env=env_factice)
            if r.returncode:
                ok(f"compose {nom} : surcharge acceptee", False, r.stderr[-800:])
                continue
            svc = json.loads(r.stdout)["services"]

            def cartes(n):
                devs = svc[n]["deploy"]["resources"]["reservations"]["devices"]
                return [x.get("device_ids") for x in devs], [x.get("count") for x in devs]
            if nom == "pro":
                ok("compose pro : device_ids remplacent count: all",
                   cartes("basalt") == ([["4", "5", "6"]], [None]) and cartes("basalt-2") == ([["0", "1", "2", "3"]], [None])
                   and cartes("comfyui") == ([["7"]], [None]), (cartes("basalt"), cartes("basalt-2")))
                ok("compose pro : alias vllm sur basalt seulement",
                   svc["basalt"]["networks"]["ai_net"]["aliases"] == ["vllm"] and not (svc["basalt-2"]["networks"]["ai_net"] or {}).get("aliases"))
                ok("compose pro : ComfyUI en --highvram", svc["comfyui"]["environment"]["CLI_ARGS"] == "--highvram")
            else:
                ok("compose b200 : deux sglang, commandes generees",
                   cartes("sglang-2") == ([["4", "5", "6", "7"]], [None]) and "--tp-size 4" in svc["sglang-2"]["command"][-1])
        image = subprocess.run([docker, "image", "inspect", "ustack-basalt:0.7.3"], capture_output=True).returncode == 0
        if not image:
            print("(image ustack-basalt:0.7.3 absente : analyse Basalt sautee)")
        for serveur in ("basalt", "basalt-2") if image else ():
            r = subprocess.run([docker, "run", "--rm", "--network", "none", "-v", f"{os.path.join(d, 'pro', 'data', serveur)}:/data:ro",
                                "--entrypoint", "/opt/basalt/.venv/bin/python3", "ustack-basalt:0.7.3", "-c",
                                "import sys; sys.path.insert(0, '/opt/basalt')\nfrom serve import config as c\n"
                                "[print(' '.join(x[1])) for x in c.model_settings(c.build_parser(), ['--config', '/data/basalt_config.json'])]"],
                               capture_output=True, text=True, timeout=120)
            ok(f"Basalt 0.7.3 lit data/{serveur}/basalt_config.json", r.returncode == 0 and "--gpu-mode" in r.stdout,
               r.stdout[-300:] + r.stderr[-500:])

print(f"\n{sum(res)}/{len(res)} reussis")
sys.exit(0 if all(res) else 1)
