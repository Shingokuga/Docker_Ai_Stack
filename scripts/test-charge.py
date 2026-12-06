#!/usr/bin/env python3
"""test-charge.py — N requetes simultanees sur le modele de chat, mesures GPU pendant le test.

    ./stack test-charge 5 10          paliers (defaut : 1 5 10)
    ./stack test-charge 5 --jetons 800

Chaque requete passe par LiteLLM avec la cle de l'instance (comme Open WebUI) et demande un texte long.
Mesures par palier : temps avant le premier jeton (attente en file comprise), duree totale, jetons/s par
requete et cumules ; GPU echantillonne toutes les 0,5 s : VRAM, puissance, temperature, utilisation.
Resultats : data/evals/charge-<date>.json
"""
import importlib.util
import json
import os
import statistics
import subprocess
import sys
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _argv

args = sys.argv[1:]
JETONS = 600
if "--jetons" in args:
    i = args.index("--jetons"); JETONS = int(args[i + 1]); del args[i:i + 2]
PALIERS = [int(a) for a in args if a.isdigit()] or [1, 5, 10]
SUJETS = ["la logistique du dernier kilometre", "la gestion de tresorerie d'une PME", "le recrutement d'un developpeur",
          "la prospection commerciale B2B", "un plan de formation interne", "la conformite RGPD d'un site web",
          "l'organisation d'un salon professionnel", "la migration vers le cloud", "un tableau de bord RH",
          "la fidelisation client en e-commerce"]


class Echantillons(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.stop, self.points = False, []

    def run(self):
        while not self.stop:
            r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,power.draw,temperature.gpu,utilization.gpu",
                                "--format=csv,noheader,nounits"], capture_output=True, text=True)
            try:
                v = [float(x) for x in r.stdout.strip().split(",")]
                self.points.append({"t": time.time(), "vram": v[0], "watts": v[1], "temp": v[2], "util": v[3]})
            except ValueError:
                pass
            time.sleep(0.5)


def requete(base, cle, i, res):
    corps = json.dumps({"model": "chat", "stream": True, "max_tokens": JETONS, "temperature": 0.7,
                        "stream_options": {"include_usage": True},
                        "messages": [{"role": "user", "content": "Ecris un guide pratique detaille d'environ 500 mots sur "
                                      + SUJETS[i % len(SUJETS)] + ", en paragraphes."}]}).encode()
    req = urllib.request.Request(base + "/v1/chat/completions", data=corps, method="POST",
                                 headers={"Authorization": "Bearer " + cle, "Content-Type": "application/json"})
    t0 = time.time(); premier = None; jetons = 0; erreur = None
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            for ligne in r:
                ligne = ligne.decode("utf-8", "replace").strip()
                if not ligne.startswith("data:") or ligne == "data: [DONE]":
                    continue
                d = json.loads(ligne[5:])
                delta = ((d.get("choices") or [{}])[0].get("delta") or {}) if d.get("choices") else {}
                if premier is None and (delta.get("content") or delta.get("reasoning_content")):
                    premier = time.time()
                if d.get("usage"):
                    jetons = d["usage"].get("completion_tokens") or jetons
    except Exception as e:
        erreur = type(e).__name__ + " " + str(e)[:150]
    fin = time.time()
    res[i] = {"attente_1er_jeton": round((premier or fin) - t0, 2), "duree": round(fin - t0, 2), "jetons": jetons,
              "jetons_s": round(jetons / max(fin - (premier or t0), 0.01), 1), "erreur": erreur}


def main():
    env = cwt.read_env()
    cle = env.get("LITELLM_INSTANCE_KEY") or env.get("LITELLM_MASTER_KEY")
    base = "http://%s:4000" % cwt.container_ip("litellm")
    seq = subprocess.run(["docker", "inspect", "--format", "{{join .Args \" \"}}",
                          cwt.compose("ps", "-q", "sglang").stdout.strip()], capture_output=True, text=True).stdout
    lim = seq.split("--max-running-requests")[1].split()[0] if "--max-running-requests" in seq else "?"
    print("SGLang --max-running-requests %s ; %d jetons max par reponse" % (lim, JETONS))
    bilan = {"max_running_requests": lim, "jetons_max": JETONS, "paliers": []}
    for n in PALIERS:
        ech = Echantillons(); ech.start(); time.sleep(1.5)
        repos = ech.points[-1] if ech.points else {}
        res = [None] * n
        fils = [threading.Thread(target=requete, args=(base, cle, i, res)) for i in range(n)]
        t0 = time.time()
        for f in fils: f.start()
        for f in fils: f.join()
        mur = time.time() - t0
        time.sleep(1); ech.stop = True; ech.join()
        pts = [p for p in ech.points if p["t"] >= t0]
        ok = [r for r in res if not r["erreur"]]
        p = {"requetes": n, "erreurs": [r["erreur"] for r in res if r["erreur"]], "duree_totale": round(mur, 1),
             "attente_1er_jeton": {"min": min(r["attente_1er_jeton"] for r in res), "max": max(r["attente_1er_jeton"] for r in res)},
             "jetons_s_par_requete": round(statistics.mean(r["jetons_s"] for r in ok), 1) if ok else 0,
             "jetons_s_cumules": round(sum(r["jetons"] for r in ok) / mur, 1),
             "gpu": {"repos": repos,
                     "vram_max": max((x["vram"] for x in pts), default=0), "watts_max": max((x["watts"] for x in pts), default=0),
                     "watts_moyen": round(statistics.mean(x["watts"] for x in pts), 0) if pts else 0,
                     "temp_max": max((x["temp"] for x in pts), default=0), "util_moyenne": round(statistics.mean(x["util"] for x in pts), 0) if pts else 0},
             "detail": res}
        bilan["paliers"].append(p)
        g = p["gpu"]
        print("%2d req : %5.1f s au total | 1er jeton %4.1f-%4.1f s | %5.1f jet/s par req, %6.1f cumules | VRAM %d->%d Mo | %d W moy, %d W max | %d->%d C | util %d%% | erreurs %d"
              % (n, mur, p["attente_1er_jeton"]["min"], p["attente_1er_jeton"]["max"], p["jetons_s_par_requete"], p["jetons_s_cumules"],
                 repos.get("vram", 0), g["vram_max"], g["watts_moyen"], g["watts_max"], repos.get("temp", 0), g["temp_max"], g["util_moyenne"], len(p["erreurs"])))
        time.sleep(5)
    os.makedirs(os.path.join(ROOT, "data", "evals"), exist_ok=True)
    chemin = os.path.join(ROOT, "data", "evals", "charge-" + time.strftime("%Y-%m-%d_%H%M%S") + ".json")
    json.dump(bilan, open(chemin, "w"), indent=1, ensure_ascii=False)
    print("detail : " + os.path.relpath(chemin, ROOT))
    return 0 if all(not p["erreurs"] for p in bilan["paliers"]) else 1


if __name__ == "__main__":
    sys.exit(main())
