#!/usr/bin/env python3
"""Tests de config/modeles-catalogue.json et scripts/catalogue_modeles.py (aucun GPU necessaire)."""
import importlib.util
import os
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)


def charger_module(nom, fichier):
    spec = importlib.util.spec_from_file_location(nom, os.path.join(ICI, fichier))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cm = charger_module("catalogue_modeles", "catalogue_modeles.py")
gi = charger_module("gpu_inventaire", "gpu_inventaire.py")


def inv(n, nom, vram, cc, pilote="590.10"):
    return gi.inventaire(gi.lire_lignes("\n".join(f"{i}, {nom}, {vram}, {cc}, {pilote}" for i in range(n))))


RTX6000D = inv(1, "NVIDIA RTX 6000D", 85651, "12.0")
PRO6000x8 = inv(8, "NVIDIA RTX PRO 6000 Blackwell Server Edition", 97887, "12.0")
B200x8 = inv(8, "NVIDIA B200", 183359, "10.0")
H100x8 = inv(8, "NVIDIA H100 80GB HBM3", 81559, "9.0")
T4 = inv(1, "Tesla T4", 15360, "7.5")

cat = cm.charger()
M = {m["id"]: m for m in cat["modeles"]}
resultats = []


def verifie(titre, condition, detail=""):
    resultats.append(bool(condition))
    print(f"{'OK ' if condition else 'ECHEC'} {titre}" + (f" : {detail}" if detail and not condition else ""))


def pl(modele, moteur, inventaire, precision):
    for p in cm.placements(cat, M[modele], moteur, inventaire):
        if p["precision"] == precision:
            return p
    return None


# Structure
verifie("catalogue valide", not cm.verifier(cat), cm.verifier(cat))
verifie("chaque modele a une licence", all(m.get("licence") for m in cat["modeles"]))
verifie("les depots marques vllm_models existent dans scripts/vllm_models.py",
        all(v["depot"] in __import__("vllm_models").MODELS
            for m in cat["modeles"] if m.get("sglang") for v in m["sglang"]["variantes"] if v.get("vllm_models")))

# Licences
apache = {m["id"] for m in cat["modeles"] if cm.licence_autorisee(m["licence"], "apache")}
permissive = {m["id"] for m in cat["modeles"] if cm.licence_autorisee(m["licence"], "permissive")}
verifie("politique apache : ni DeepSeek (MIT) ni licences propres", not apache & {"deepseek-v4.1-flash", "qwen3.8-flash-next", "hy4-flash"})
verifie("politique apache : Qwen4 autorise", "qwen4-35b-a3b" in apache)
verifie("politique permissive : DeepSeek (MIT) autorise", "deepseek-v4.1-flash" in permissive)
verifie("politique permissive : pas de licence propre (Qwen community, Tencent)", not permissive & {"qwen3.8-flash-next", "hy4-flash"})
verifie("politique ouverte : tout le catalogue", all(cm.licence_autorisee(m["licence"], "ouverte") for m in cat["modeles"]))

# Moteurs
verifie("RTX 6000D, permissive : basalt puis sglang", cm.moteurs_possibles(cat, RTX6000D, "permissive") == ["basalt", "sglang"])
verifie("RTX 6000D, apache : Basalt (MIT) exclu", cm.moteurs_possibles(cat, RTX6000D, "apache") == ["sglang"])
verifie("8 x B200 : sglang seul", cm.moteurs_possibles(cat, B200x8, "permissive") == ["sglang"])
verifie("8 x H100 : sglang seul", cm.moteurs_possibles(cat, H100x8, "permissive") == ["sglang"])
verifie("T4 (avant Ampere) : aucun moteur", cm.moteurs_possibles(cat, T4, "ouverte") == [])
verifie("Blackwell pro, pilote 575 : pas de Basalt",
        cm.moteurs_possibles(cat, inv(2, "NVIDIA GeForce RTX 5090", 32607, "12.0", "575.51"), "permissive") == ["sglang"])

# Placements
p = pl("qwen4-35b-a3b", "basalt", PRO6000x8, "nvfp4")
verifie("8 x RTX Pro 6000, Basalt, Qwen4 NVFP4 : pool, 8 copies d'une carte",
        p and p["mode"] == "pool" and p["copies"] == 8 and p["cartes_par_copie"] == 1, p)
p = pl("qwen4-35b-a3b", "sglang", RTX6000D, "nvfp4")
verifie("RTX 6000D, SGLang, Qwen4 NVFP4 : VRAM mesuree reprise de vllm_models (26,7 Go)", p and p["vram_poids_go"] == 26.7, p)
p = pl("qwen4-35b-a3b", "sglang", B200x8, "nvfp4")
verifie("8 x B200, SGLang, Qwen4 NVFP4 natif : 8 copies, pas de note de lenteur", p and p["copies"] == 8 and not p["notes"], p)
p = pl("qwen4-35b-a3b", "sglang", H100x8, "nvfp4")
verifie("8 x H100, SGLang, Qwen4 NVFP4 : repli Marlin signale", p and any("Marlin" in n for n in p["notes"]), p)
p = pl("qwen4-35b-a3b", "sglang", H100x8, "bf16")
verifie("8 x H100, SGLang, Qwen4 BF16 (114 Go) : tp 2 x 4 copies", p and p["mode"] == "tp" and p["cartes_par_copie"] == 2 and p["copies"] == 4, p)
p = pl("deepseek-v4.1-flash", "sglang", PRO6000x8, "fp8")
verifie("8 x RTX Pro 6000, SGLang, DeepSeek FP8 : tp 8 (comme la recette SGLang TP8)", p and p["mode"] == "tp" and p["cartes_par_copie"] == 8, p)
p = pl("deepseek-v4.1-flash", "sglang", B200x8, "fp8")
verifie("8 x B200, SGLang, DeepSeek FP8 (510 Go) : tp 4 x 2 copies", p and p["cartes_par_copie"] == 4 and p["copies"] == 2, p)
p = pl("deepseek-v4.1-flash", "basalt", PRO6000x8, "iq2_xxs")
verifie("8 x RTX Pro 6000, Basalt, DeepSeek IQ2 (286 Go) : peer sur 4 cartes, 4 libres",
        p and p["mode"] == "peer" and p["cartes_par_copie"] == 4 and any("4 carte(s) libre" in n for n in p["notes"]), p)
p = pl("deepseek-v4.1-flash", "basalt", PRO6000x8, "nvfp4")
verifie("8 x RTX Pro 6000, Basalt, DeepSeek NVFP4 (428 Go) : 5 cartes max, experts en RAM chiffres",
        p and p["cartes_par_copie"] == 5 and any("Go d'experts en RAM" in n for n in p["notes"]), p)
p = pl("deepseek-v4.1-flash", "basalt", RTX6000D, "iq1_m")
verifie("1 carte, Basalt, DeepSeek : mode « seule », experts en RAM", p and p["mode"] == "seule" and p["cartes_par_copie"] == 1, p)
verifie("1 carte, SGLang, DeepSeek : impossible", pl("deepseek-v4.1-flash", "sglang", RTX6000D, "fp8") is None)
verifie("Hy4-flash : pas de placement SGLang (pas de variante)", cm.placements(cat, M["hy4-flash"], "sglang", B200x8) == [])
verifie("aucune carte : aucun placement", cm.placements(cat, M["qwen4-35b-a3b"], "sglang", gi.inventaire([])) == [])

print(f"\n{sum(resultats)}/{len(resultats)} reussis")
sys.exit(0 if all(resultats) else 1)
