#!/usr/bin/env python3
"""bench-variantes.py — compare des reglages SGLang (conteneur RECONSTRUIT a chaque variante).

Variantes (cumulatives) : 0 reference | 1 + --no-ple-offload-embedding | 2 + --moe-runner-backend flashinfer_cutlass
                          | 3 + cache de prefixes (radix) actif.
Par variante : demarrage, VRAM, RAM (conteneur + RSS du scheduler), debit en UNE requete, test de repetition d'un
contexte de 20 000 tokens (effet du cache de prefixes), 10 questions de controle (qualite), serie A (2 000 tok) et
serie B (39 000 tok) a N requetes simultanees, chauffe GPU. Sortie : data/evals/bench-variantes-<date>.{json,md}.
Les reglages passent par SGLANG_EXTRA_ARGS / SGLANG_RADIX_ARG (docker-compose.yml) : le .env n'est pas modifie.
A la fin, le conteneur est remis a la configuration du .env.
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
s = importlib.util.spec_from_file_location("bench", os.path.join(ROOT, "scripts", "bench-sglang.py"))
B = importlib.util.module_from_spec(s)
s.loader.exec_module(B)

VARIANTES = [
    {"id": 0, "nom": "Reference (reglage actuel)", "extra": "", "radix": None},
    {"id": 1, "nom": "+ PLE en VRAM (--no-ple-offload-embedding)", "extra": "--no-ple-offload-embedding", "radix": None},
    {"id": 2, "nom": "+ MoE flashinfer_cutlass", "extra": "--no-ple-offload-embedding --moe-runner-backend flashinfer_cutlass", "radix": None},
    {"id": 10, "nom": "MoE flashinfer_cutlass seul (PLE en RAM, 0,59)", "extra": "--moe-runner-backend flashinfer_cutlass", "radix": None},
    {"id": 11, "nom": "cutlass + cache de prefixes actif (PLE en RAM, 0,59)",
     "extra": "--moe-runner-backend flashinfer_cutlass --hybrid-cache-checkpoints-level 2", "radix": ""},
    {"id": 12, "nom": "PLE en VRAM seul (0,64 : 0,59 ne laisse pas de place au cache)", "extra": "--no-ple-offload-embedding", "radix": None, "util": 0.64},
    {"id": 13, "nom": "PLE en VRAM + cutlass (0,64)", "extra": "--no-ple-offload-embedding --moe-runner-backend flashinfer_cutlass", "radix": None, "util": 0.64},
    {"id": 14, "nom": "PLE en VRAM seul (0,68, diagnostic)", "extra": "--no-ple-offload-embedding", "radix": None, "util": 0.68},
    {"id": 15, "nom": "PLE en VRAM seul (0,72, diagnostic)", "extra": "--no-ple-offload-embedding", "radix": None, "util": 0.72},
    {"id": 16, "nom": "Meilleure base + KV fp8_e4m3", "extra": "--moe-runner-backend flashinfer_cutlass --hybrid-cache-checkpoints-level 2 --kv-cache-dtype fp8_e4m3", "radix": ""},
    {"id": 17, "nom": "Meilleure base + KV fp8 + verification triton", "extra": "--moe-runner-backend flashinfer_cutlass --hybrid-cache-checkpoints-level 2 --kv-cache-dtype fp8_e4m3 --linear-attn-verify-backend triton", "radix": ""},
    {"id": 3, "nom": "+ cache de prefixes actif", "extra": "--no-ple-offload-embedding --moe-runner-backend flashinfer_cutlass --hybrid-cache-checkpoints-level 2",
     "radix": ""},
]

QUESTIONS = [
    ("Combien font 17 multiplie par 23 ? Reponds uniquement par le nombre.", ["391"]),
    ("Quelle est la capitale de l'Australie ? Un seul mot.", ["canberra"]),
    ("Combien de jours dans une annee bissextile ? Reponds par le nombre.", ["366"]),
    ("Traduis en anglais : « la facture est payee ». Reponds par la phrase seule.", ["invoice", "paid"]),
    ("Quel est le symbole chimique de l'or ?", ["au"]),
    ("Dans un contrat, que signifie « force majeure » ? Reponds en une phrase.", ["impr", "independ", "irresist", "evenement", "événement"]),
    ("Ecris en Python une fonction qui renvoie le carre de x, sur une ligne.", ["def", "x"]),
    ("Combien font 144 divise par 12 ? Reponds uniquement par le nombre.", ["12"]),
    ("Quel est le contraire de « rapide » ? Un seul mot.", ["lent"]),
    ("Donne le mois qui suit mars. Un seul mot.", ["avril"]),
]


def attendre_pret_strict(t0, delai=1500):
    while time.time() - t0 < delai:
        etat = B.sh(["docker", "inspect", "-f", "{{.State.Health.Status}} {{.RestartCount}} {{.State.Status}}", B.CONTENEUR]).split()
        if etat and etat[0] == "healthy":
            return round(time.time() - t0)
        if len(etat) > 1 and etat[1] != "0":
            return None  # plante et redemarre : la variante ne tient pas
        time.sleep(5)
    return None


def reconstruire(var, seqs, ctx, util):
    env = dict(os.environ, VLLM_MAX_NUM_SEQS=str(seqs), VLLM_MAX_MODEL_LEN=str(ctx), VLLM_GPU_MEMORY_UTIL=str(util),
               SGLANG_EXTRA_ARGS=var["extra"])
    if var["radix"] is not None:
        env["SGLANG_RADIX_ARG"] = var["radix"]
    t0 = time.time()
    subprocess.run(B.DC + ["up", "-d", "--force-recreate", "--no-deps", "sglang"], cwd=ROOT, env=env, capture_output=True, text=True)
    return attendre_pret_strict(t0)


def rss_scheduler_mo():
    sortie = B.sh(["docker", "top", B.CONTENEUR, "-eo", "rss,comm"]).split("\n")[1:]
    return max([int(l.split()[0]) // 1024 for l in sortie if "sched" in l] or [0])


def une_requete(ip, ratio, n=4):
    debits = []
    for i in range(n):
        r = B.requete(ip, B.texte(int(300 / ratio), 700 + i) + "\nEcris un long texte detaille.", 512, i)
        if not r["erreur"] and r["ttft"]:
            debits.append(r["sortie"] / max(r["duree"] - r["ttft"], 0.01))
    debits.sort()
    return {"median_tok_s": round(debits[len(debits) // 2], 1) if debits else None, "max_tok_s": round(debits[-1], 1) if debits else None}


def repetition(ip, ratio):
    prompt = B.texte(int(20000 / ratio), 4242) + "\nResume en une phrase."
    r1 = B.requete(ip, prompt, 16, 0)
    r2 = B.requete(ip, prompt, 16, 0)
    return {"ttft_1ere_s": round(r1["ttft"] or 0, 2), "ttft_2eme_s": round(r2["ttft"] or 0, 2), "tokens": r1["entree"]}


def controle_qualite(ip):
    import urllib.request
    bons, details = 0, []
    for q, attendus in QUESTIONS:
        corps = {"model": "chat", "messages": [{"role": "user", "content": q}], "max_tokens": 200, "temperature": 0.0,
                 "chat_template_kwargs": {"enable_thinking": False}}
        req = urllib.request.Request("http://%s:8000/v1/chat/completions" % ip, json.dumps(corps).encode(), {"Content-Type": "application/json"})
        try:
            rep = json.loads(urllib.request.urlopen(req, timeout=120).read())
            txt = (rep["choices"][0]["message"].get("content") or "").lower()
        except Exception as e:
            txt = "ERREUR " + str(e)[:60]
        ok = any(a in txt for a in attendus)
        bons += ok
        details.append({"q": q[:40], "ok": ok, "rep": txt[:60]})
    return {"bonnes": bons, "sur": len(QUESTIONS), "echecs": [d for d in details if not d["ok"]]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seqs", type=int, default=10)
    ap.add_argument("--ctx", type=int, default=262144)
    ap.add_argument("--util", type=float, default=0.59)
    ap.add_argument("--variantes", type=int, nargs="+", default=[0, 1, 2, 3])
    a = ap.parse_args()

    ech = B.Echantillonneur()
    ech.start()
    tot = B.gpu()["vram_totale"]
    rapport = {"date": datetime.now().isoformat(timespec="seconds"), "config": vars(a), "budget_vram_mo": round(tot * 0.6), "variantes": []}
    sortie = os.path.join(ROOT, "data", "evals", "bench-variantes-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    for var in [v for v in VARIANTES if v["id"] in a.variantes]:
        print("\n=== Variante %d : %s ===" % (var["id"], var["nom"]), flush=True)
        t = B.attendre_froid(40)
        print("GPU a %d C ; reconstruction..." % t, flush=True)
        res = {"id": var["id"], "nom": var["nom"], "args": var["extra"], "util": var.get("util", a.util), "radix_actif": var["radix"] is not None}
        res["demarrage_s"] = reconstruire(var, a.seqs, a.ctx, var.get("util", a.util))
        if not res["demarrage_s"]:
            res["erreur"] = "le conteneur ne devient pas sain (plante ou delai)"
            r_ = subprocess.run(["docker", "logs", "--tail", "12", B.CONTENEUR], capture_output=True, text=True)
            res["fin_log"] = (r_.stdout + r_.stderr)[-700:]
            rapport["variantes"].append(res)
            print("ECHEC :", res["erreur"], flush=True)
            json.dump(rapport, open(sortie + ".json", "w"), ensure_ascii=False, indent=1)
            continue
        res.update(B.infos_demarrage())
        time.sleep(5)
        ip = B.ip_sglang()
        ratio = B.calibrer(ip)
        res["repos"] = {"vram_sglang_mo": B.vram_sglang(), "ram_conteneur_mo": B.ram_conteneur_mo(), "rss_scheduler_mo": rss_scheduler_mo()}
        B.serie("chauffe", ip, 3, 3, 500, ratio, 64, ech)
        t0 = time.time()
        res["une_requete"] = une_requete(ip, ratio)
        print("1 requete :", res["une_requete"], flush=True)
        res["repetition_20k"] = repetition(ip, ratio)
        print("repetition 20k :", res["repetition_20k"], flush=True)
        res["qualite"] = controle_qualite(ip)
        print("qualite :", res["qualite"]["bonnes"], "/", res["qualite"]["sur"], flush=True)
        res["serie_a"] = B.serie("A contexte court", ip, a.seqs, a.seqs * 2, 2000, ratio, 256, ech)
        res["serie_b"] = B.serie("B contexte long", ip, a.seqs, a.seqs, 39000, ratio, 256, ech)
        print("A :", res["serie_a"]["debit_global_tok_s"], "tok/s ; B :", res["serie_b"]["debit_global_tok_s"], "tok/s, TTFT", res["serie_b"]["ttft_median_s"], flush=True)
        res["pic"] = ech.resume(t0)
        res["rss_scheduler_charge_mo"] = rss_scheduler_mo()
        rapport["variantes"].append(res)
        json.dump(rapport, open(sortie + ".json", "w"), ensure_ascii=False, indent=1)

    print("\nRestauration de la configuration du .env...", flush=True)
    B.attendre_froid(40, 600)
    subprocess.run(B.DC + ["up", "-d", "--force-recreate", "--no-deps", "sglang"], cwd=ROOT, capture_output=True)
    rapport["restaure_en_s"] = B.attendre_pret(time.time())
    ech.stop = True
    json.dump(rapport, open(sortie + ".json", "w"), ensure_ascii=False, indent=1)
    print("Termine :", sortie + ".json", flush=True)


if __name__ == "__main__":
    sys.exit(main())
