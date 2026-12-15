#!/usr/bin/env python3
"""Plan GPU (plan_gpu.py) -> fichiers de configuration. Ne demarre rien, n'ecrit que dans --sortie.

    appliquer_plan_gpu.py plan.json                       resume de ce qui serait genere
    appliquer_plan_gpu.py plan.json --sortie DOSSIER      ecrit les fichiers ci-dessous dans DOSSIER

Fichiers generes (meme arborescence que le depot, a recopier a l'installation) :
  docker-compose.gpu.yml           surcharge compose : chaque service sur SES cartes (device_ids), une instance par copie
                                   SGLang, un serveur Basalt par modele, une instance ComfyUI par carte image
  data/basalt[-N]/basalt_config.json   un serveur Basalt par modele (0.7.3 ne garde qu'un modele charge a la fois)
  litellm-modeles.yaml             entrees model_list : « chat » (rapide) et « chat-puissant » s'il y a deux modeles
  plan.env                         valeurs a reporter dans .env (COMFYUI_URLS, ...)

Numerotation des cartes : dans un conteneur, nvidia-smi ne voit que ses device_ids, numerotees a partir de 0. Les listes
« gpu » de Basalt et --tp de SGLang sont donc ecrites en numeros locaux (0..k-1), et le compose porte les numeros reels.
"""
import argparse
import json
import os
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import catalogue_modeles as cm  # noqa: E402

ALIAS_RAPIDE, ALIAS_PUISSANT = "chat", "chat-puissant"
# Memoire ComfyUI (plan_gpu.IMAGE_MEMOIRES) -> CLI_ARGS. auto = reglage actuel de la stack (carte partagee).
COMFYUI_ARGS = {
    "auto": "--cache-none --vram-headroom ${COMFYUI_VRAM_HEADROOM:-2}",
    "highvram": "--highvram",
    "gpu-only": "--gpu-only",
}
# Echantillonnage par defaut de l'entree « chat » actuelle (config/litellm/config.yaml, mesure du 11/12/2026).
ECHANTILLONNAGE = {"temperature": 0.7, "top_p": 0.8}


class ConfigInvalide(ValueError):
    pass


def _modele_cat(cat, mid):
    for m in cat["modeles"]:
        if m["id"] == mid:
            return m
    raise ConfigInvalide(f"modele {mid} absent du catalogue")


def blocs_modeles(plan):
    """[(bloc, alias)] : le modele principal, puis le second s'il existe. Avec deux modeles, le rapide garde « chat »
    (les agents et Open WebUI le visent deja) et le puissant prend « chat-puissant »."""
    principal = {k: plan[k] for k in ("modele", "mode", "cartes_modele", "cartes_par_copie", "copies",
                                      "requetes_par_copie", "contexte")}
    second = plan.get("second_modele")
    if not second:
        return [(principal, ALIAS_RAPIDE)]
    rapide = plan["routage"]["rapide"]
    paires = [(b, ALIAS_RAPIDE if b["modele"]["id"] == rapide else ALIAS_PUISSANT) for b in (principal, second)]
    # Le rapide d'abord : il prend le service existant (alias reseau « vllm », que vise LLM_API_BASE pour « chat »).
    return sorted(paires, key=lambda p: p[1] != ALIAS_RAPIDE)


def _nom(base, i):
    return base if i == 0 else f"{base}-{i + 1}"


# ---------------------------------------------------------------- Basalt

def config_basalt(cat, bloc, alias, service):
    """basalt_config.json d'un serveur : un modele, ses cartes en numeros locaux au conteneur."""
    m = _modele_cat(cat, bloc["modele"]["id"])
    b = m["basalt"]
    fichier = bloc["modele"]["variante"]
    if not fichier.endswith(".basalt"):
        raise ConfigInvalide(f"{m['nom']} : variante {fichier} n'est pas un pack Basalt")
    n = len(bloc["cartes_modele"])
    entree = {"model": f"/models/basalt/{fichier}", "alias": alias, "gpu": ",".join(str(i) for i in range(n))}
    mode = bloc["mode"]
    if n > 1:
        if mode not in ("pool", "peer", "split"):
            raise ConfigInvalide(f"mode {mode} sur {n} cartes : Basalt attend pool, peer ou split")
        entree["gpu-mode"] = mode
    entree["max-context"] = bloc["contexte"]
    if bloc["requetes_par_copie"] > 1:          # 1 = le defaut ; ERNIE et GLM refusent l'option
        entree["max-running"] = bloc["requetes_par_copie"]
    if b.get("images"):
        entree["vision"] = "dynamic"
    entree["fit-max-tokens"] = True
    if b.get("kv"):
        entree["kv"] = b["kv"]
    if m["id"] == "qwen4-35b-a3b":
        entree["script-filter"] = "auto"        # comme config/basalt/qwen4.json (fragments chinois en francais)
    hotes = [service, f"{service}:8000"]
    if service == "basalt":
        hotes = ["vllm", "vllm:8000"] + hotes   # alias reseau historique du service
    return {"version": 2, "models": [entree],
            "server": {"port": 8000, "health-loading": "503", "allowed-host": hotes}}


# ---------------------------------------------------------------- SGLang

def commande_sglang(cat, bloc, alias, tp):
    m = _modele_cat(cat, bloc["modele"]["id"])
    s = m["sglang"]
    depot = bloc["modele"]["depot"]
    dossier = depot.rsplit("/", 1)[-1]
    mots = ["python3", "-m", "sglang.launch_server",
            "--model-path", f"/models/{dossier}", "--served-model-name", alias,
            "--host", "0.0.0.0", "--port", "8000", "--trust-remote-code",
            "--tp-size", str(tp),
            "--mem-fraction-static", "0.85",          # cartes dediees : plus de VLLM_GPU_MEMORY_UTIL partage avec ComfyUI
            "--context-length", str(bloc["contexte"]),
            "--max-running-requests", str(bloc["requetes_par_copie"])]
    if s.get("ep") and tp > 1:
        mots += ["--ep-size", str(tp)]               # recette DeepSeek / ERNIE : experts repartis comme l'attention
    if m["id"] == "qwen4-35b-a3b" and dossier == "Qwen4-35B-A3B-NVFP4":
        # Reglages mesures du service sglang actuel (docker-compose.yml), sans le DFLASH : son brouillon n'est
        # telecharge que pour l'installation mono-carte.
        mots += ["--moe-runner-backend", "flashinfer_cutlass", "--hybrid-cache-checkpoints-level", "2",
                 "--kv-cache-dtype", "fp8_e4m3", "--linear-attn-verify-backend", "triton",
                 "--qsa-indexer-dtype", "fp8_e4m3", "--linear-attn-prefill-backend", "flashinfer",
                 "--linear-attn-decode-backend", "flashinfer", "--mamba-ssm-dtype", "bfloat16"]
    parseurs = s.get("parseurs") or {}
    if parseurs.get("raisonnement") and parseurs["raisonnement"] != "auto":
        mots += ["--reasoning-parser", parseurs["raisonnement"]]
    if parseurs.get("outils"):
        mots += ["--tool-call-parser", parseurs["outils"]]
    return mots


# ---------------------------------------------------------------- services

def services(cat, plan):
    """Liste des serveurs a lancer : dict(service, base, cartes, alias, ...). Le premier de chaque famille reprend le
    service existant du compose (basalt, sglang, comfyui), les suivants l'etendent (extends)."""
    moteur = plan["moteur"]
    sortie = []
    if moteur == "basalt":
        for i, (bloc, alias) in enumerate(blocs_modeles(plan)):
            nom = _nom("basalt", i)
            sortie.append({"service": nom, "base": "basalt", "cartes": bloc["cartes_modele"], "alias": alias,
                           "basalt_config": config_basalt(cat, bloc, alias, nom), "modele": bloc["modele"]["id"]})
    elif moteur == "sglang":
        k = 0
        for bloc, alias in blocs_modeles(plan):
            tp = bloc["cartes_par_copie"]
            for c in range(bloc["copies"]):
                cartes = bloc["cartes_modele"][c * tp:(c + 1) * tp]
                sortie.append({"service": _nom("sglang", k), "base": "sglang", "cartes": cartes, "alias": alias,
                               "commande": commande_sglang(cat, bloc, alias, tp), "modele": bloc["modele"]["id"]})
                k += 1
    else:
        raise ConfigInvalide(f"moteur inconnu : {moteur}")
    im = plan["image"]
    if im["mode"] != "non":
        args = COMFYUI_ARGS[im["memoire"] or "auto"]
        for i, carte in enumerate(im["cartes"]):
            sortie.append({"service": _nom("comfyui", i), "base": "comfyui", "cartes": [carte], "cli_args": args})
    utilisees = [c for s in sortie if s["base"] != "comfyui" for c in s["cartes"]]
    if len(utilisees) != len(set(utilisees)):
        raise ConfigInvalide(f"une carte est donnee a deux serveurs de chat : {utilisees}")
    return sortie


def _q(v):
    return json.dumps(v, ensure_ascii=False)


def compose_surcharge(svcs):
    """docker-compose.gpu.yml : !override remplace les listes (sinon compose ajouterait device_ids a count: all)."""
    lignes = ["# Genere par scripts/appliquer_plan_gpu.py depuis le plan GPU : ne pas modifier a la main.",
              "# Utilisation : docker compose -f docker-compose.yml -f docker-compose.gpu.yml ...", "services:"]
    for s in svcs:
        nom, base = s["service"], s["base"]
        lignes.append(f"  {nom}:")
        if nom != base:
            lignes += ["    extends:", "      file: docker-compose.yml", f"      service: {base}"]
            if base == "comfyui":
                lignes.append(f"    container_name: {nom}")
            # l'alias reseau historique « vllm » reste au premier serveur seulement
            if base in ("basalt", "sglang"):
                lignes += ["    networks: !override", "      ai_net: {}"]
        lignes += ["    deploy:", "      resources:", "        reservations:", "          devices: !override",
                   "            - driver: nvidia",
                   f"              device_ids: {_q([str(c) for c in s['cartes']])}",
                   "              capabilities: [gpu]"]
        if base == "basalt":
            if nom != base:
                lignes += ["    volumes: !override",
                           "      - ${DATA_DIR:-./data}/models:/models:ro",
                           f"      - ${{DATA_DIR:-./data}}/{nom}:/data"]
        elif base == "sglang":
            lignes += ["    command: !override", "      - bash", "      - -c",
                       "      - " + _q("exec " + " ".join(s["commande"]))]
        elif base == "comfyui":
            lignes += ["    environment:", f"      CLI_ARGS: {_q(s['cli_args'])}"]
    return "\n".join(lignes) + "\n"


def litellm_modeles(svcs):
    """Entrees model_list : un deploiement par serveur ; les copies d'un meme modele partagent le nom (LiteLLM repartit)."""
    lignes = ["# Genere par scripts/appliquer_plan_gpu.py : entrees a placer dans model_list de config/litellm/config.yaml.",
              "# Plusieurs entrees du meme model_name = repartition de charge LiteLLM (router_settings.routing_strategy).",
              "model_list:"]
    for s in svcs:
        if s["base"] == "comfyui":
            continue
        lignes += [f"  - model_name: {s['alias']}", "    litellm_params:", f"      model: openai/{s['alias']}",
                   f"      api_base: http://{s['service']}:8000/v1", "      api_key: none"]
        lignes += [f"      {k}: {v}" for k, v in ECHANTILLONNAGE.items()]
    return "\n".join(lignes) + "\n"


def plan_env(plan, svcs):
    comfy = [f"http://{s['service']}:8188" for s in svcs if s["base"] == "comfyui"]
    lignes = ["# Genere par scripts/appliquer_plan_gpu.py : valeurs a reporter dans .env.",
              f"GPU_PLAN_MOTEUR={plan['moteur']}",
              "COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml"]
    if comfy:
        lignes.append("COMFYUI_URLS=" + ",".join(comfy))
    if plan.get("routage"):
        lignes += [f"LLM_ALIAS_RAPIDE={ALIAS_RAPIDE}", f"LLM_ALIAS_PUISSANT={ALIAS_PUISSANT}"]
    return "\n".join(lignes) + "\n"


def fichiers(cat, plan):
    """{chemin relatif: contenu} de tout ce qui est genere."""
    svcs = services(cat, plan)
    sortie = {"docker-compose.gpu.yml": compose_surcharge(svcs), "litellm-modeles.yaml": litellm_modeles(svcs),
              "plan.env": plan_env(plan, svcs)}
    for s in svcs:
        if s.get("basalt_config"):
            sortie[f"data/{s['service']}/basalt_config.json"] = json.dumps(s["basalt_config"], ensure_ascii=False, indent=1) + "\n"
    return sortie, svcs


def resume(svcs):
    lignes = []
    for s in svcs:
        quoi = s.get("alias") and f"{s['modele']} sous le nom « {s['alias']} »" or f"ComfyUI ({s['cli_args']})"
        lignes.append(f"  {s['service']:<12} cartes {s['cartes']}  {quoi}")
    return "\n".join(lignes)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("plan")
    p.add_argument("--sortie", help="dossier ou ecrire les fichiers (rien n'est ecrit sans)")
    a = p.parse_args()
    with open(a.plan, encoding="utf-8") as f:
        plan = json.load(f)
    try:
        contenu, svcs = fichiers(cm.charger(), plan)
    except ConfigInvalide as e:
        print(f"Configuration impossible : {e}", file=sys.stderr)
        return 2
    print("Serveurs :\n" + resume(svcs))
    if a.sortie:
        for chemin, texte in contenu.items():
            cible = os.path.join(a.sortie, chemin)
            os.makedirs(os.path.dirname(cible) or ".", exist_ok=True)
            with open(cible, "w", encoding="utf-8") as f:
                f.write(texte)
        print("\nEcrit dans %s :\n  %s" % (a.sortie, "\n  ".join(sorted(contenu))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
