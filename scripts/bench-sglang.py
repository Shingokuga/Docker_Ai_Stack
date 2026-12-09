#!/usr/bin/env python3
"""bench-sglang.py — banc d'essai SGLang : concurrence x contexte, avec mesure GPU / VRAM / RAM.

Pour chaque palier de --seqs (ex. 5 10 15) :
  1. attend que le GPU redescende a --temp-max (40 C par defaut) ;
  2. RECONSTRUIT le conteneur sglang (docker compose up --force-recreate) avec VLLM_MAX_NUM_SEQS=<palier>
     et VLLM_MAX_MODEL_LEN=<--ctx> passes par l'environnement (le .env n'est PAS modifie) ;
  3. test de chauffe, puis serie A (contexte court) et serie B (contexte long), N requetes simultanees ;
  4. echantillonne en continu : temperature, puissance, VRAM du process sglang et totale, RAM du conteneur et de l'hote.
Sortie : data/evals/bench-sglang-<date>.json et .md. A la fin, le conteneur est remis a la configuration du .env.

Usage : scripts/bench-sglang.py [--seqs 5 10 15] [--ctx 232000] [--ctx-a 2000] [--ctx-b 40000]
"""
import argparse
import json
import os
import random
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DC = ["docker", "compose", "--env-file", "versions.env", "--env-file", ".env"]
CONTENEUR = "ustack-sglang-1"
MOTS = ("projet client contrat reunion budget equipe livraison qualite marche offre prix delai service document "
        "analyse rapport decision risque process outil donnee serveur agent mail devis facture atelier chantier "
        "cuisine bois machine stock fournisseur planning objectif resultat strategie vente").split()


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw).stdout.strip()


def gpu():
    ligne = sh(["nvidia-smi", "--query-gpu=temperature.gpu,memory.used,memory.total,power.draw,utilization.gpu",
                "--format=csv,noheader,nounits"]).split("\n")[0]
    t, u, tot, p, ut = [float(x) for x in ligne.split(",")]
    return {"temp": t, "vram_totale_utilisee": u, "vram_totale": tot, "watts": p, "util": ut}


def pids_sglang():
    sortie = sh(["docker", "top", CONTENEUR, "-eo", "pid"]).split("\n")[1:]
    return {x.strip() for x in sortie if x.strip()}


def vram_sglang():
    pids = pids_sglang()
    total = 0
    for ligne in sh(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"]).split("\n"):
        if "," in ligne:
            pid, mem = [x.strip() for x in ligne.split(",")]
            if pid in pids:
                total += int(mem)
    return total


def ram_conteneur_mo():
    cid = sh(["docker", "inspect", "-f", "{{.Id}}", CONTENEUR])
    for chemin in ("/sys/fs/cgroup/system.slice/docker-%s.scope/memory.current" % cid,
                   "/sys/fs/cgroup/docker/%s/memory.current" % cid):
        try:
            return int(open(chemin).read()) // (1024 * 1024)
        except OSError:
            pass
    return 0


def ram_hote_mo():
    for ligne in open("/proc/meminfo"):
        if ligne.startswith("MemAvailable"):
            dispo = int(ligne.split()[1]) // 1024
        if ligne.startswith("MemTotal"):
            tot = int(ligne.split()[1]) // 1024
    return tot - dispo


class Echantillonneur(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.points, self.stop = [], False

    def run(self):
        while not self.stop:
            try:
                g = gpu()
                g.update({"t": time.time(), "vram_sglang": vram_sglang(), "ram_conteneur": ram_conteneur_mo(),
                          "ram_hote_utilisee": ram_hote_mo()})
                self.points.append(g)
            except Exception:
                pass
            time.sleep(1.5)

    def resume(self, depuis):
        pts = [p for p in self.points if p["t"] >= depuis]
        if not pts:
            return {}
        mx = lambda k: max(p[k] for p in pts)
        moy = lambda k: round(sum(p[k] for p in pts) / len(pts), 1)
        return {"temp_max": mx("temp"), "watts_max": mx("watts"), "watts_moy": moy("watts"), "util_moy": moy("util"),
                "vram_sglang_max_mo": mx("vram_sglang"), "vram_totale_max_mo": mx("vram_totale_utilisee"),
                "ram_conteneur_max_mo": mx("ram_conteneur"), "ram_hote_max_mo": mx("ram_hote_utilisee")}


def attendre_froid(temp_max, delai=1800):
    debut = time.time()
    while gpu()["temp"] > temp_max and time.time() - debut < delai:
        time.sleep(10)
    return gpu()["temp"]


def ip_sglang():
    return sh(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", CONTENEUR]).split()[0]


UTIL = [None]


def reconstruire(seqs, ctx):
    env = dict(os.environ, VLLM_MAX_NUM_SEQS=str(seqs), VLLM_MAX_MODEL_LEN=str(ctx))
    if UTIL[0]:
        env["VLLM_GPU_MEMORY_UTIL"] = str(UTIL[0])
    t0 = time.time()
    subprocess.run(DC + ["up", "-d", "--force-recreate", "--no-deps", "sglang"], cwd=ROOT, env=env,
                   capture_output=True, text=True)
    return attendre_pret(t0)


def attendre_pret(t0, delai=2400):
    while time.time() - t0 < delai:
        etat = sh(["docker", "inspect", "-f", "{{.State.Health.Status}}", CONTENEUR])
        if etat == "healthy":
            return round(time.time() - t0)
        time.sleep(5)
    return None


def infos_demarrage():
    r = subprocess.run(["docker", "logs", CONTENEUR], capture_output=True, text=True)
    log = r.stdout + "\n" + r.stderr
    out = {}
    for ligne in (log or "").splitlines():
        if "max_total_num_tokens=" in ligne:
            out["ligne_capacite"] = ligne.split("] ", 1)[-1][:260]
        if "max_mamba_cache_size" in ligne:
            out["ligne_mamba"] = ligne.split("] ", 1)[-1][:260]
    return out


def texte(mots, graine):
    r = random.Random(graine)
    return " ".join(r.choice(MOTS) for _ in range(mots))


def requete(ip, prompt, sortie, graine_id):
    corps = {"model": "chat", "messages": [{"role": "user", "content": prompt}], "max_tokens": sortie,
             "temperature": 0.0, "ignore_eos": True, "stream": True, "stream_options": {"include_usage": True},
             "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request("http://%s:8000/v1/chat/completions" % ip, json.dumps(corps).encode(),
                                 {"Content-Type": "application/json"})
    t0 = time.time()
    ttft, usage, erreur = None, {}, None
    try:
        with urllib.request.urlopen(req, timeout=3000) as rep:
            for brut in rep:
                ligne = brut.decode("utf-8", "ignore").strip()
                if not ligne.startswith("data:") or ligne.endswith("[DONE]"):
                    continue
                d = json.loads(ligne[5:])
                if ttft is None and d.get("choices") and (d["choices"][0].get("delta") or {}).get("content", d["choices"][0].get("delta", {}).get("reasoning_content")):
                    ttft = time.time() - t0
                if d.get("usage"):
                    usage = d["usage"]
    except Exception as e:
        erreur = str(e)[:150]
    return {"duree": time.time() - t0, "ttft": ttft, "entree": usage.get("prompt_tokens", 0),
            "sortie": usage.get("completion_tokens", 0), "erreur": erreur}


def calibrer(ip):
    r = requete(ip, texte(1000, 1) + "\nResume.", 1, 0)
    return max(r["entree"], 1) / 1000.0  # tokens par mot


def serie(nom, ip, n_simultanes, n_total, tokens_entree, ratio, sortie, ech):
    mots = int(tokens_entree / ratio)
    t0 = time.time()
    resultats, verrou, suivant = [], threading.Lock(), [0]

    def ouvrier():
        while True:
            with verrou:
                i = suivant[0]
                suivant[0] += 1
            if i >= n_total:
                return
            resultats.append(requete(ip, texte(mots, 100 + i) + "\nResume ce texte en detail.", sortie, i))

    fils = [threading.Thread(target=ouvrier) for _ in range(n_simultanes)]
    [f.start() for f in fils]
    [f.join() for f in fils]
    duree = time.time() - t0
    ok = [r for r in resultats if not r["erreur"]]
    ttfts = sorted(r["ttft"] for r in ok if r["ttft"])
    sorties = sum(r["sortie"] for r in ok)
    # debit de generation par requete : tokens / (duree - ttft)
    debits = [r["sortie"] / max(r["duree"] - (r["ttft"] or 0), 0.01) for r in ok if r["sortie"]]
    res = {"serie": nom, "requetes": n_total, "simultanees": n_simultanes, "echecs": len(resultats) - len(ok),
           "erreurs": sorted({r["erreur"] for r in resultats if r["erreur"]})[:3],
           "duree_s": round(duree, 1), "tokens_entree_par_req": round(sum(r["entree"] for r in ok) / max(len(ok), 1)),
           "tokens_sortie_total": sorties, "debit_global_tok_s": round(sorties / duree, 1),
           "debit_par_req_tok_s_moy": round(sum(debits) / max(len(debits), 1), 1),
           "ttft_median_s": round(ttfts[len(ttfts) // 2], 1) if ttfts else None,
           "ttft_max_s": round(ttfts[-1], 1) if ttfts else None}
    res.update(ech.resume(t0))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seqs", type=int, nargs="+", default=[5, 10, 15])
    ap.add_argument("--ctx", type=int, default=232000)
    ap.add_argument("--util", type=float, default=None, help="VLLM_GPU_MEMORY_UTIL (defaut : .env)")
    ap.add_argument("--ctx-a", type=int, default=2000)
    ap.add_argument("--ctx-b", type=int, default=40000)
    ap.add_argument("--sortie", type=int, default=256)
    ap.add_argument("--temp-max", type=float, default=40)
    ap.add_argument("--restaurer", action="store_true", default=True)
    a = ap.parse_args()
    UTIL[0] = a.util

    ech = Echantillonneur()
    ech.start()
    tot = gpu()["vram_totale"]
    budget = round(tot * 0.6)
    print("VRAM totale %d MiB ; budget 0,6 = %d MiB" % (tot, budget), flush=True)
    rapport = {"date": datetime.now().isoformat(timespec="seconds"), "ctx": a.ctx, "util": a.util, "vram_totale_mo": tot,
               "budget_vram_mo": budget, "paliers": []}
    for n in a.seqs:
        print("\n=== palier %d requetes simultanees (ctx %d) ===" % (n, a.ctx), flush=True)
        t = attendre_froid(a.temp_max)
        print("GPU a %d C, reconstruction..." % t, flush=True)
        pret = reconstruire(n, a.ctx)
        palier = {"seqs": n, "gpu_temp_avant_c": t, "demarrage_s": pret}
        if not pret:
            palier["erreur"] = "conteneur non pret"
            rapport["paliers"].append(palier)
            continue
        palier.update(infos_demarrage())
        ip = ip_sglang()
        time.sleep(5)
        palier["vram_sglang_au_repos_mo"] = vram_sglang()
        ratio = calibrer(ip)
        print("pret en %d s ; %.2f tokens/mot ; chauffe..." % (pret, ratio), flush=True)
        palier["chauffe"] = serie("chauffe", ip, min(n, 3), 3, 500, ratio, 64, ech)
        palier["serie_a"] = serie("A contexte court", ip, n, n * 2, a.ctx_a, ratio, a.sortie, ech)
        print("A :", json.dumps(palier["serie_a"], ensure_ascii=False), flush=True)
        palier["serie_b"] = serie("B contexte long", ip, n, n, a.ctx_b, ratio, a.sortie, ech)
        print("B :", json.dumps(palier["serie_b"], ensure_ascii=False), flush=True)
        palier["vram_sglang_apres_mo"] = vram_sglang()
        palier["gpu_temp_fin_c"] = gpu()["temp"]
        rapport["paliers"].append(palier)
        json.dump(rapport, open(sortie_json(), "w"), ensure_ascii=False, indent=1)

    if a.restaurer:
        print("\nRestauration de la configuration du .env...", flush=True)
        attendre_froid(a.temp_max, 600)
        subprocess.run(DC + ["up", "-d", "--force-recreate", "--no-deps", "sglang"], cwd=ROOT, capture_output=True)
        rapport["restaure_en_s"] = attendre_pret(time.time())
    ech.stop = True
    json.dump(rapport, open(sortie_json(), "w"), ensure_ascii=False, indent=1)
    ecrire_md(rapport)
    print("\nTermine :", sortie_json(), flush=True)


_SORTIE = [None]


def sortie_json():
    if not _SORTIE[0]:
        d = os.path.join(ROOT, "data", "evals")
        os.makedirs(d, exist_ok=True)
        _SORTIE[0] = os.path.join(d, "bench-sglang-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    return _SORTIE[0]


def ecrire_md(r):
    b = r["budget_vram_mo"]
    L = ["# Banc d'essai SGLang", "", "Contexte %d ; VRAM totale %d MiB ; budget 0,6 = %d MiB." % (r["ctx"], r["vram_totale_mo"], b), "",
         "| Requetes simultanees | Demarrage | VRAM sglang repos | VRAM sglang max | vs budget | Temp max | Watts max | RAM conteneur max | RAM hote max |",
         "|---|---|---|---|---|---|---|---|---|"]
    for p in r["paliers"]:
        if "serie_a" not in p:
            L.append("| %d | %s | echec | | | | | | |" % (p["seqs"], p.get("erreur")))
            continue
        sa, sb = p["serie_a"], p["serie_b"]
        vmax = max(sa.get("vram_sglang_max_mo", 0), sb.get("vram_sglang_max_mo", 0))
        L.append("| %d | %s s | %d | %d | %+d | %s | %s | %s | %s |" % (
            p["seqs"], p["demarrage_s"], p["vram_sglang_au_repos_mo"], vmax, vmax - b,
            max(sa.get("temp_max", 0), sb.get("temp_max", 0)), max(sa.get("watts_max", 0), sb.get("watts_max", 0)),
            max(sa.get("ram_conteneur_max_mo", 0), sb.get("ram_conteneur_max_mo", 0)),
            max(sa.get("ram_hote_max_mo", 0), sb.get("ram_hote_max_mo", 0))))
    L += ["", "| Requetes simultanees | Serie | Echecs | Debit global tok/s | Debit/requete tok/s | TTFT median s | TTFT max s | Duree s |",
          "|---|---|---|---|---|---|---|---|"]
    for p in r["paliers"]:
        for k in ("serie_a", "serie_b"):
            if k in p:
                s = p[k]
                L.append("| %d | %s (%d tok entree) | %d | %s | %s | %s | %s | %s |" % (
                    p["seqs"], s["serie"], s["tokens_entree_par_req"], s["echecs"], s["debit_global_tok_s"],
                    s["debit_par_req_tok_s_moy"], s["ttft_median_s"], s["ttft_max_s"], s["duree_s"]))
    L += ["", "## Capacite du cache a chaque palier", ""]
    for p in r["paliers"]:
        L.append("- %d : %s" % (p["seqs"], p.get("ligne_capacite", "?")))
        L.append("  %s" % p.get("ligne_mamba", ""))
    open(sortie_json().replace(".json", ".md"), "w").write("\n".join(L) + "\n")


if __name__ == "__main__":
    sys.exit(main())
