#!/usr/bin/env python3
"""Tests de scripts/plan_gpu.py : arbre de decision et validation des plans (aucun GPU necessaire)."""
import argparse
import os
import subprocess
import sys
import tempfile

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import catalogue_modeles as cm  # noqa: E402
import gpu_inventaire as gi  # noqa: E402
import plan_gpu as pg  # noqa: E402


def inv(n, nom, vram, cc, pilote="590.10"):
    return gi.inventaire(gi.lire_lignes("\n".join(f"{i}, {nom}, {vram}, {cc}, {pilote}" for i in range(n))))


PRO = inv(8, "NVIDIA RTX PRO 6000 Blackwell Server Edition", 97887, "12.0")
B200 = inv(8, "NVIDIA B200", 183359, "10.0")
H100 = inv(8, "NVIDIA H100 80GB HBM3", 81559, "9.0")
ICI_1 = inv(1, "NVIDIA RTX 6000D", 85651, "12.0")
cat = cm.charger()
res = []


def ok(titre, cond, detail=""):
    res.append(bool(cond))
    print(f"{'OK ' if cond else 'ECHEC'} {titre}" + (f" : {detail}" if detail and not cond else ""))


def args(**kw):
    base = dict(politique=None, moteur=None, profil=None, modele=None, precision=None, mode=None, cartes=None,
                tp=None, requetes=None, contexte=None, image=None, image_cartes=None, image_memoire=None)
    base.update({"second_" + k: None for k in pg.SECOND_CLES})
    base.update(kw)
    return argparse.Namespace(**base)


def plan(inventaire, **kw):
    return pg.construire_plan(cat, inventaire, pg.sans_question(cat, inventaire, args(**kw)))


def refuse(inventaire, **kw):
    try:
        plan(inventaire, **kw)
    except pg.PlanInvalide as e:
        return str(e)
    return None


# Recommandations de l'arbre
p = plan(PRO, profil="debit", image="oui")
ok("8 x RTX Pro 6000, debit + image : Basalt pool Qwen4 sur 7 cartes, image sur la 8e",
   p["moteur"] == "basalt" and p["modele"]["id"] == "qwen4-35b-a3b" and p["mode"] == "pool" and p["copies"] == 7
   and p["image"]["cartes"] == [7] and p["requetes_totales"] == 224, p)
p = plan(PRO, profil="debit")
ok("8 x RTX Pro 6000, debit sans image : 8 copies x 32 = 256 requetes", p["copies"] == 8 and p["requetes_totales"] == 256, p)
p = plan(PRO, profil="puissance")
ok("8 x RTX Pro 6000, puissance : DeepSeek IQ2 en peer (sans experts en RAM)",
   p["modele"]["id"] == "deepseek-v4.1-flash" and p["modele"]["precision"] == "iq2_xxs" and p["mode"] == "peer", p)
p = plan(PRO, profil="puissance", politique="apache")
ok("8 x RTX Pro 6000, politique apache : SGLang (Basalt est MIT), pas de DeepSeek",
   p["moteur"] == "sglang" and p["modele"]["id"] != "deepseek-v4.1-flash", p)
p = plan(B200, profil="puissance")
ok("8 x B200, puissance : SGLang DeepSeek FP8, tp 4 x 2 copies",
   p["moteur"] == "sglang" and p["modele"]["id"] == "deepseek-v4.1-flash" and p["cartes_par_copie"] == 4 and p["copies"] == 2, p)
p = plan(H100, profil="debit")
ok("8 x H100, debit : Qwen4 FP8 (pas le NVFP4 lent en Marlin), 8 copies",
   p["modele"]["precision"] == "fp8" and p["copies"] == 8, p)
p = plan(ICI_1, image="oui")
ok("cette machine + image : Qwen4 Basalt, ComfyUI partage la carte 0 (signale), memoire auto",
   p["moteur"] == "basalt" and p["image"]["mode"] == "partagee" and p["image"]["cartes"] == [0]
   and p["image"]["memoire"] == "auto" and any("partage la carte" in n for n in p["notes"]), p)
p = plan(PRO, image="dediee", image_cartes=2, image_memoire="gpu-only")
ok("8 x RTX Pro 6000, images sur 2 cartes dediees : 6 copies Qwen4, 2 instances ComfyUI (cartes 6 et 7), gpu-only",
   p["copies"] == 6 and p["image"]["cartes"] == [6, 7] and p["image"]["instances"] == 2 and p["image"]["memoire"] == "gpu-only", p)
p = plan(PRO, image="dediee")
ok("images dediees sans precision : 1 carte, highvram par defaut", p["image"]["cartes"] == [7] and p["image"]["memoire"] == "highvram", p)
p = plan(PRO, profil="puissance", image="dediee", image_cartes=3)
ok("puissance + 3 cartes images : DeepSeek tient encore sur les 5 cartes restantes", p["modele"]["id"] == "deepseek-v4.1-flash"
   and max(p["cartes_modele"]) < 5 and p["image"]["cartes"] == [5, 6, 7], p)
ok("chaque plan explique son mode", bool(plan(PRO)["mode_explication"]))

# Choix imposes valides
p = plan(H100, modele="qwen4-35b-a3b", precision="bf16", mode="tp", cartes=8, tp=2)
ok("8 x H100, Qwen4 BF16 tp 2 sur 8 cartes : 4 copies", p["copies"] == 4 and p["cartes_par_copie"] == 2, p)
p = plan(PRO, modele="deepseek-v4.1-flash", precision="iq2_xxs", mode="peer", cartes=5)
ok("DeepSeek peer sur 5 cartes accepte", p["cartes_modele"] == [0, 1, 2, 3, 4], p)

# Refus clairs
ok("peer sur 9 cartes refuse", "entre 4 et 5" in (refuse(PRO, modele="deepseek-v4.1-flash", precision="iq2_xxs", mode="peer", cartes=9) or ""))
ok("pool pour DeepSeek refuse (ne tient pas sur une carte)", "mode pool impossible" in (refuse(PRO, modele="deepseek-v4.1-flash", precision="iq2_xxs", mode="pool") or ""))
ok("tp 3 refuse", "tp 3 invalide" in (refuse(H100, modele="qwen4-35b-a3b", precision="bf16", mode="tp", cartes=6, tp=3) or ""))
ok("DeepSeek refuse en politique apache", "interdit" in (refuse(PRO, politique="apache", moteur="sglang", modele="deepseek-v4.1-flash") or "")
   or "absent" in (refuse(PRO, politique="apache", moteur="sglang", modele="deepseek-v4.1-flash") or ""))
ok("Basalt refuse sur B200", "impossible ici" in (refuse(B200, moteur="basalt") or ""))
ok("70 requetes par copie refusees sous Basalt (max 64)", "entre 1 et 64" in (refuse(PRO, requetes=70) or ""))
ok("contexte au-dela du maximum du modele refuse", "contexte entre" in (refuse(PRO, modele="qwen3.6-35b-a3b", contexte=500000) or ""))
ok("aucune carte : refus", refuse(gi.inventaire([])) is not None)
ok("highvram sur carte partagee refuse", "carte dediee" in (refuse(ICI_1, image="partagee", image_memoire="highvram") or ""))
ok("images dediees sur 8 cartes sur 8 refuse", "entre 1 et 7" in (refuse(PRO, image="dediee", image_cartes=8) or ""))
ok("images dediees sur une machine a 1 carte refuse", "une seule carte" in (refuse(ICI_1, image="dediee") or ""))

# Second modele sur les cartes libres (routeur rapide / puissant)
p = plan(PRO, profil="puissance", image="dediee", second_modele="auto")
ok("puissance + image + second auto : DeepSeek peer [0-3], Qwen4 pool sur [4,5,6], image [7], plus rien de libre",
   p["modele"]["id"] == "deepseek-v4.1-flash" and p["cartes_modele"] == [0, 1, 2, 3]
   and p["second_modele"]["modele"]["id"] == "qwen4-35b-a3b" and p["second_modele"]["mode"] == "pool"
   and p["second_modele"]["cartes_modele"] == [4, 5, 6] and p["image"]["cartes"] == [7] and p["cartes_libres"] == [], p)
ok("routage : rapide = Qwen4, puissant = DeepSeek",
   p["routage"] == {"rapide": "qwen4-35b-a3b", "puissant": "deepseek-v4.1-flash"}, p.get("routage"))
ok("Basalt a deux modeles : deux serveurs (0.7.3 ne garde qu un modele charge)", any("deux serveurs" in n for n in p["notes"]), p["notes"])
p = plan(PRO, profil="debit", cartes=4, second_modele="auto")
ok("debit sur 4 cartes + second auto : un modele plus lourd sur les 4 autres, classe puissant",
   p["copies"] == 4 and p["second_modele"] and p["second_modele"]["modele"]["id"] != "qwen4-35b-a3b"
   and p["routage"]["rapide"] == "qwen4-35b-a3b" and min(p["second_modele"]["cartes_modele"]) == 4, p)
p = plan(PRO, profil="puissance", second_modele="gemma-4-26b-a4b", second_cartes=2)
ok("second modele impose sur 2 des 4 cartes libres : 2 cartes restent libres",
   p["second_modele"]["cartes_modele"] == [4, 5] and p["cartes_libres"] == [6, 7], p)
ok("sans --second-modele : pas de second modele ni de routage", plan(PRO)["second_modele"] is None and plan(PRO)["routage"] is None)
ok("second modele identique refuse", "identique" in (refuse(PRO, profil="debit", cartes=4, second_modele="qwen4-35b-a3b") or ""))
ok("second modele sans carte libre refuse", "plus aucune carte libre" in (refuse(PRO, profil="debit", second_modele="auto") or ""))
ok("second modele sur trop de cartes refuse", "second modele" in (refuse(PRO, profil="puissance", second_modele="qwen4-35b-a3b", second_cartes=9) or ""))

# Bout en bout : questions avec reponses envoyees, plan ecrit
with tempfile.TemporaryDirectory() as d:
    csv = os.path.join(d, "pro.csv")
    with open(csv, "w") as f:
        f.write("\n".join(f"{i}, NVIDIA RTX PRO 6000 Blackwell Server Edition, 97887, 12.0, 590.10" for i in range(8)))
    sortie = os.path.join(d, "plan.json")
    # Premiere tentative impossible (peer sur 9 cartes) -> on reprend, puis valeurs par defaut.
    # ordre : politique, moteur, profil, images, cartes images, memoire, modele, precision, mode, cartes, requetes, contexte
    reponses = "permissive\nbasalt\npuissance\ndediee\n1\nhighvram\n\n\npeer\n9\n32\n32768\n" + "\n" * 14 + "o\n"
    r = subprocess.run([sys.executable, os.path.join(ICI, "plan_gpu.py"), "--interactif", "--csv", csv, "--sortie", sortie],
                       input=reponses, capture_output=True, text=True, timeout=60)
    ok("questions : un choix impossible fait reprendre, puis le plan est ecrit",
       r.returncode == 0 and "On reprend" in r.stdout and os.path.exists(sortie), r.stdout[-600:] + r.stderr[-300:])
    # Puissance avec image dediee, toutes les valeurs par defaut : DeepSeek sur 4 cartes, puis second modele propose.
    os.remove(sortie)
    reponses = "permissive\nbasalt\npuissance\ndediee\n1\nhighvram\n" + "\n" * 6 + "oui\n" + "\n" * 6 + "o\n"
    r = subprocess.run([sys.executable, os.path.join(ICI, "plan_gpu.py"), "--interactif", "--csv", csv, "--sortie", sortie],
                       input=reponses, capture_output=True, text=True, timeout=60)
    import json
    pj = json.load(open(sortie)) if os.path.exists(sortie) else {}
    ok("questions : second modele propose sur les cartes libres, rapide/puissant dans le plan",
       r.returncode == 0 and "Second modele sur les 3 carte(s) libre(s)" in r.stdout
       and (pj.get("routage") or {}).get("rapide") == "qwen4-35b-a3b", r.stdout[-900:] + r.stderr[-300:])

print(f"\n{sum(res)}/{len(res)} reussis")
sys.exit(0 if all(res) else 1)
