#!/usr/bin/env python3
"""Tests de scripts/multi_gpu.py dans un depot factice (dossier temporaire) : rien n'est ecrit dans le vrai depot."""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(ICI)
sys.path.insert(0, ICI)
import gpu_inventaire as gi  # noqa: E402
import multi_gpu as mg  # noqa: E402

res = []


def ok(titre, cond, detail=""):
    res.append(bool(cond))
    print(f"{'OK ' if cond else 'ECHEC'} {titre}" + (f" : {detail}" if detail and not cond else ""))


PRO = gi.inventaire(gi.lire_lignes("\n".join(f"{i}, NVIDIA RTX PRO 6000 Blackwell Server Edition, 97887, 12.0, 590.10" for i in range(8))))


def depot_factice(env_extra="", sans_data_dir=False):
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "config", "litellm"))
    shutil.copy(os.path.join(DEPOT, "config", "litellm", "config.yaml"), os.path.join(d, "config", "litellm"))
    lignes = open(os.path.join(DEPOT, ".env.example"), encoding="utf-8").read().splitlines()
    if sans_data_dir:
        lignes = [l for l in lignes if not l.startswith("DATA_DIR=")]
    lignes = [l for l in lignes if not l.startswith("COMPOSE_PROFILES=")] + ["COMPOSE_PROFILES=vllm,comfyui,voix-fr,terminal"]
    with open(os.path.join(d, ".env"), "w") as f:
        f.write("\n".join(lignes) + "\n" + env_extra)
    os.chmod(os.path.join(d, ".env"), 0o600)
    return d


def creer_cle_factice(d):
    """Comme client.cle_porte_creer, mais dans le depot factice."""
    def creer(nom):
        cle = "porte-cle-interne-de-test-0123456789"
        chemin = os.path.join(d, "data", "comfyui-porte", "cles.json")
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        json.dump({hashlib.sha256(cle.encode()).hexdigest(): nom}, open(chemin, "w"))
        return cle
    return creer


# 1. 8 cartes, puissance + 2 cartes images + second modele
d = depot_factice()
mg.configurer(d, PRO, ["--profil", "puissance", "--image", "dediee", "--image-cartes", "2", "--second-modele", "auto"],
              interactif=False, creer_cle=creer_cle_factice(d))
env = mg.lire_env(os.path.join(d, ".env"))
ok("fichiers ecrits : plan, surcharge, config LiteLLM, deux basalt_config",
   all(os.path.exists(os.path.join(d, f)) for f in ("config/gpu/plan.json", "docker-compose.gpu.yml", "config/litellm/config.gpu.yaml",
                                                     "data/basalt/basalt_config.json", "data/basalt-2/basalt_config.json")))
ok(".env : backend basalt, LLM_API_BASE vllm, COMPOSE_FILE avec la surcharge, GPU_PLAN",
   env["LLM_BACKEND"] == "basalt" and env["LLM_API_BASE"] == "http://vllm:8000/v1"
   and env["COMPOSE_FILE"] == "docker-compose.yml:docker-compose.gpu.yml" and env["GPU_PLAN"] == "config/gpu/plan.json", env.get("COMPOSE_FILE"))
ok(".env : profils = basalt + comfyui, vllm retire, voix-fr et terminal gardes",
   env["COMPOSE_PROFILES"] == "basalt,comfyui,voix-fr,terminal", env["COMPOSE_PROFILES"])
ok(".env : llama-server en repli CPU (LLAMA_NGL=0)", env["LLAMA_NGL"] == "0")
ok("deux instances d'images : outils internes par la porte, cle « interne »",
   env["COMFYUI_BASE_URL"] == "http://comfyui-porte:8188" and env["COMFYUI_PORTE_KEY"].startswith("porte-cle-interne"))
ok(".env garde ses droits 600", stat.S_IMODE(os.stat(os.path.join(d, ".env")).st_mode) == 0o600)
ok("une cle par variable (pas de doublon)", open(os.path.join(d, ".env")).read().count("\nCOMPOSE_PROFILES=") == 1)

# 2. Reconfiguration : une seule carte images -> retour au lien direct (la cle etait la notre)
mg.configurer(d, PRO, ["--profil", "debit", "--image", "dediee"], interactif=False, creer_cle=creer_cle_factice(d))
env = mg.lire_env(os.path.join(d, ".env"))
ok("reconfiguration a 1 instance : COMFYUI_BASE_URL et la cle interne videes",
   env["COMFYUI_BASE_URL"] == "" and env["COMFYUI_PORTE_KEY"] == "", (env["COMFYUI_BASE_URL"], env["COMFYUI_PORTE_KEY"]))
ok("reconfiguration sans second modele : chat seul dans LiteLLM",
   "chat-puissant" not in open(os.path.join(d, "config/litellm/config.gpu.yaml")).read())

# 3. Sans images : comfyui retire des profils
mg.configurer(d, PRO, ["--image", "non"], interactif=False)
ok("sans images : profil comfyui retire", mg.lire_env(os.path.join(d, ".env"))["COMPOSE_PROFILES"] == "basalt,voix-fr,terminal")

# 4. Retirer
mg.retirer(d)
env = mg.lire_env(os.path.join(d, ".env"))
ok("retirer : COMPOSE_FILE et GPU_PLAN enleves, surcharge mise de cote",
   "COMPOSE_FILE" not in env and "GPU_PLAN" not in env and os.path.exists(os.path.join(d, "docker-compose.gpu.yml.retire"))
   and not os.path.exists(os.path.join(d, "docker-compose.gpu.yml")))

# 5. Cle d'une instance cliente : jamais touchee
d2 = depot_factice("COMFYUI_BASE_URL=http://comfyui-porte:8188\nCOMFYUI_PORTE_KEY=porte-cle-du-client-dupont\n")
mg.configurer(d2, PRO, ["--image", "dediee"], interactif=False)
env = mg.lire_env(os.path.join(d2, ".env"))
ok("cle d'un client gardee (une instance d'images)",
   env["COMFYUI_PORTE_KEY"] == "porte-cle-du-client-dupont" and env["COMFYUI_BASE_URL"] == "http://comfyui-porte:8188")

# 6. Variable absente (client frais sans DATA_DIR) : ./data
d3 = depot_factice(sans_data_dir=True)
mg.configurer(d3, PRO, [], interactif=False)
ok("DATA_DIR absent : configs Basalt dans ./data", os.path.exists(os.path.join(d3, "data/basalt/basalt_config.json")))

# 7. Telechargement : ce qu'il faut (sans reseau)
plan = json.load(open(os.path.join(d, "config/gpu/plan.json")))
plan2 = mg.pg.construire_plan(mg.cm.charger(), PRO, mg.pg.sans_question(mg.cm.charger(), PRO, mg.pg_parser().parse_args(
    ["--profil", "puissance", "--second-modele", "auto"])))
ok("a telecharger (Basalt) : le pack de chaque modele dans models/basalt",
   mg.a_telecharger(plan2) == [("jesdga/DeepSeek-V4.1-Flash-1017-Basalt", "basalt", ["DeepSeek-V4.1-Flash-1017-UD-IQ2_XXS.basalt"]),
                               ("jesdga/Qwen4-35B-A3B-Basalt", "basalt", ["Qwen4-35B-A3B-NVFP4.basalt"])], mg.a_telecharger(plan2))
B200 = gi.inventaire(gi.lire_lignes("\n".join(f"{i}, NVIDIA B200, 183359, 10.0, 590.10" for i in range(8))))
p3 = mg.pg.construire_plan(mg.cm.charger(), B200, mg.pg.sans_question(mg.cm.charger(), B200, mg.pg_parser().parse_args(["--profil", "puissance"])))
ok("a telecharger (SGLang) : tout le depot dans models/<nom du depot>",
   mg.a_telecharger(p3) == [("deepseek-ai/DeepSeek-V4.1-Flash-1017", "DeepSeek-V4.1-Flash-1017", None)], mg.a_telecharger(p3))

# 8. Telechargement d'un fichier : reprise, verification, temoin
with tempfile.TemporaryDirectory() as t:
    src = os.path.join(t, "src.bin")
    open(src, "wb").write(b"x" * 1000)
    dest = os.path.join(t, "m", "pack.basalt")
    vrai = hashlib.sha256(b"x" * 1000).hexdigest()
    orig = mg.subprocess.run

    def faux_curl(cmd, **kw):
        shutil.copy(src, cmd[cmd.index("-o") + 1])
        return subprocess.CompletedProcess(cmd, 0)
    mg.subprocess.run = faux_curl
    try:
        ok("fichier telecharge et verifie (SHA-256), temoin ecrit",
           mg.telecharger_fichier("x/y", "pack.basalt", dest, 1000, vrai) and open(dest + ".sha256").read().strip() == vrai)
        ok("mauvais SHA-256 : refuse, fichier partiel efface",
           not mg.telecharger_fichier("x/y", "autre.basalt", os.path.join(t, "m", "autre.basalt"), 1000, "0" * 64)
           and not os.path.exists(os.path.join(t, "m", "autre.basalt.part")))
        mg.subprocess.run = lambda *a, **k: (_ for _ in ()).throw(AssertionError("ne doit pas retelecharger"))
        ok("deja present et verifie : pas de nouveau telechargement", mg.telecharger_fichier("x/y", "pack.basalt", dest, 1000, vrai))
    finally:
        mg.subprocess.run = orig

# 9. Questions de bout en bout (sous-processus, faux inventaire)
d4 = depot_factice()
with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
    f.write("\n".join(f"{i}, NVIDIA RTX PRO 6000 Blackwell Server Edition, 97887, 12.0, 590.10" for i in range(8)))
reponses = "permissive\nbasalt\ndebit\ndediee\n1\nhighvram\n" + "\n" * 12 + "o\n"
r = subprocess.run([sys.executable, os.path.join(ICI, "multi_gpu.py"), "configurer", "--racine", d4, "--csv", f.name],
                   input=reponses, capture_output=True, text=True, timeout=60)
ok("questions : plan ecrit et .env mis a jour", r.returncode == 0 and mg.lire_env(os.path.join(d4, ".env")).get("LLM_BACKEND") == "basalt",
   r.stdout[-600:] + r.stderr[-400:])
r = subprocess.run([sys.executable, os.path.join(ICI, "multi_gpu.py"), "etat", "--racine", d4, "--csv", f.name], capture_output=True, text=True)
ok("etat : resume du plan et des serveurs", r.returncode == 0 and "basalt" in r.stdout and "Serveurs" in r.stdout, r.stdout[-400:])
avant = open(os.path.join(d4, "config/gpu/plan.json")).read()
os.remove(os.path.join(d4, "docker-compose.gpu.yml"))
r = subprocess.run([sys.executable, os.path.join(ICI, "multi_gpu.py"), "configurer", "--depuis-plan", "--racine", d4, "--csv", f.name],
                   capture_output=True, text=True, stdin=subprocess.DEVNULL)
ok("--depuis-plan : plan garde, fichiers refaits, aucune question", r.returncode == 0 and open(os.path.join(d4, "config/gpu/plan.json")).read() == avant
   and os.path.exists(os.path.join(d4, "docker-compose.gpu.yml")), r.stdout[-300:] + r.stderr[-300:])
with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f1:
    f1.write("0, NVIDIA RTX PRO 6000 Blackwell Server Edition, 97887, 12.0, 590.10")
r = subprocess.run([sys.executable, os.path.join(ICI, "multi_gpu.py"), "configurer", "--depuis-plan", "--racine", d4, "--csv", f1.name],
                   capture_output=True, text=True, stdin=subprocess.DEVNULL)
ok("--depuis-plan sur une machine qui n'a plus le meme nombre de cartes : refuse", r.returncode == 1 and "8 carte(s)" in r.stderr, r.stderr)
r = subprocess.run([sys.executable, os.path.join(ICI, "multi_gpu.py"), "nombre", "--csv", f.name], capture_output=True, text=True)
ok("nombre : 8", r.stdout.strip() == "8", r.stdout)

for x in (d, d2, d3, d4):
    shutil.rmtree(x, ignore_errors=True)
print(f"\n{sum(res)}/{len(res)} reussis")
sys.exit(0 if all(res) else 1)
