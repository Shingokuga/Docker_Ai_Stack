#!/usr/bin/env python3
"""bench-charge-mixte.py — charge mixte : discussions courtes en continu PENDANT des rendus image, video et HyperFrames.

Reconstruit sglang (10 requetes simultanees, 0,59, ctx 262144 par defaut ; le .env n'est pas modifie), puis :
  phase 0 (repos)     : 30 s de discussions seules = reference ;
  phase 1 (charge)    : memes discussions + 1 clip video MiniMax H3 + 2 images + 1 rendu HyperFrames (projet du studio) ;
  phase 2             : controles d'OOM (conteneurs, journaux ComfyUI, noyau).
Mesure en continu VRAM (sglang / totale / ComfyUI), RAM (hote / conteneurs), temperature, puissance.
Sortie : data/evals/bench-mixte-<date>.json et .md. A la fin le conteneur est remis a la configuration du .env.
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from datetime import datetime
from unittest.mock import MagicMock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def charger(nom, chemin, doubles=()):
    for m in doubles:
        sys.modules.setdefault(m, MagicMock())
    s = importlib.util.spec_from_file_location(nom, os.path.join(ROOT, chemin))
    mod = importlib.util.module_from_spec(s)
    s.loader.exec_module(mod)
    return mod


B = charger("bench", "scripts/bench-sglang.py")
CV = charger("cv", "openwebui-tools/comfyui_video.py", ("httpx", "pydantic", "fastapi", "starlette"))
CI = charger("ci", "openwebui-tools/comfyui_images.py", ("httpx", "pydantic", "fastapi", "starlette"))


def ip(conteneur):
    return B.sh(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", conteneur]).split()[0]


def http_json(url, corps=None, timeout=60):
    req = urllib.request.Request(url, json.dumps(corps).encode() if corps is not None else None,
                                 {"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def comfy_job(base, wf, nom, res):
    t0 = time.time()
    res[nom] = {"debut": t0}
    try:
        pid = http_json(base + "/prompt", {"prompt": wf, "client_id": str(uuid.uuid4())})["prompt_id"]
        while time.time() - t0 < 1500:
            h = http_json(base + "/history/" + pid)
            if pid in h:
                st = h[pid].get("status", {})
                res[nom]["statut"] = st.get("status_str")
                if st.get("status_str") == "error":
                    res[nom]["erreur"] = json.dumps(st.get("messages", []))[-400:]
                break
            time.sleep(3)
        else:
            res[nom]["statut"] = "delai"
    except Exception as e:
        res[nom]["statut"] = "exception"
        res[nom]["erreur"] = str(e)[:300]
    res[nom]["duree_s"] = round(time.time() - t0, 1)


def rendu_hyperframes(res):
    t0 = time.time()
    r = subprocess.run(["docker", "exec", "ustack-studio-video-1", "sh", "-c",
                        "cd /projets/consulting-ai-pitch-demo && timeout 1500 hyperframes render --output /tmp/bench-charge.mp4 2>&1 | tail -5; "
                        "echo EXIT=$?; ls -la /tmp/bench-charge.mp4 2>&1; rm -f /tmp/bench-charge.mp4"],
                       capture_output=True, text=True)
    res["hyperframes"] = {"duree_s": round(time.time() - t0, 1), "sortie": r.stdout[-500:], "ok": "bench-charge.mp4" in r.stdout and "No such file" not in r.stdout}


class Discussions:
    """N travailleurs qui posent des questions en boucle ; chaque requete est datee pour decouper par phase."""

    def __init__(self, ip_sglang, n_courts, n_longs, ratio):
        self.ip, self.n_courts, self.n_longs, self.ratio = ip_sglang, n_courts, n_longs, ratio
        self.recs, self.arret, self.fils = [], False, []

    def boucle(self, mots, sortie, graine):
        i = 0
        while not self.arret:
            i += 1
            t = time.time()
            r = B.requete(self.ip, B.texte(mots, graine * 1000 + i) + "\nReponds en quelques phrases.", sortie, i)
            r["t"] = t
            r["type"] = "court" if mots < 800 else "long"
            self.recs.append(r)

    def demarrer(self):
        for k in range(self.n_courts):
            self.fils.append(threading.Thread(target=self.boucle, args=(int(400 / self.ratio), 128, k), daemon=True))
        for k in range(self.n_longs):
            self.fils.append(threading.Thread(target=self.boucle, args=(int(20000 / self.ratio), 128, 50 + k), daemon=True))
        [f.start() for f in self.fils]

    def arreter(self):
        self.arret = True
        [f.join(timeout=120) for f in self.fils]

    def stats(self, debut, fin, type_):
        rs = [r for r in self.recs if debut <= r["t"] < fin and r["type"] == type_]
        ok = [r for r in rs if not r["erreur"] and r["ttft"]]
        if not ok:
            return {"requetes": len(rs), "echecs": len(rs)}
        tt = sorted(r["ttft"] for r in ok)
        deb = sorted(r["sortie"] / max(r["duree"] - r["ttft"], 0.01) for r in ok if r["sortie"])
        p = lambda v, q: round(v[min(len(v) - 1, int(len(v) * q))], 2)
        return {"requetes": len(rs), "echecs": len(rs) - len(ok), "ttft_median_s": p(tt, 0.5), "ttft_p95_s": p(tt, 0.95),
                "ttft_max_s": round(tt[-1], 2), "debit_tok_s_median": p(deb, 0.5), "debit_tok_s_p5": p(deb, 0.05)}


def controles_oom():
    out = {}
    for c in ("ustack-sglang-1", "comfyui", "ustack-studio-video-1", "ustack-open-webui-1"):
        e = B.sh(["docker", "inspect", "-f", "{{.State.OOMKilled}} restarts={{.RestartCount}} {{.State.Status}}", c])
        out[c] = e
    out["comfyui_logs_oom"] = B.sh(["bash", "-c", "docker logs --since 40m comfyui 2>&1 | grep -ciE 'out of memory|OutOfMemory|CUDA error'"])
    out["noyau_oom"] = B.sh(["bash", "-c", "journalctl -k --since '40 min ago' --no-pager 2>/dev/null | grep -ciE 'out of memory|oom-kill|killed process'"]) or "illisible"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seqs", type=int, default=10)
    ap.add_argument("--ctx", type=int, default=262144)
    ap.add_argument("--util", type=float, default=0.59)
    ap.add_argument("--courts", type=int, default=8)
    ap.add_argument("--longs", type=int, default=2)
    ap.add_argument("--repos-s", type=int, default=30)
    ap.add_argument("--videos", type=int, default=1, help="clips MiniMax lances en meme temps")
    a = ap.parse_args()
    B.UTIL[0] = a.util

    ech = B.Echantillonneur()
    ech.start()
    tot = B.gpu()["vram_totale"]
    rapport = {"date": datetime.now().isoformat(timespec="seconds"), "config": vars(a), "vram_totale_mo": tot,
               "budget_vram_mo": round(tot * 0.6)}
    print("temperature de depart", B.attendre_froid(40), flush=True)
    print("reconstruction sglang...", flush=True)
    rapport["demarrage_s"] = B.reconstruire(a.seqs, a.ctx)
    if not rapport["demarrage_s"]:
        print("sglang non pret")
        return 1
    rapport.update(B.infos_demarrage())
    time.sleep(5)
    ipsg = B.ip_sglang()
    ratio = B.calibrer(ipsg)
    rapport["vram_sglang_repos_mo"] = B.vram_sglang()
    comfy = "http://%s:8188" % ip("comfyui").split()[0] if False else "http://%s:8188" % B.sh(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", "comfyui"]).split()[0]
    # le serveur ComfyUI n'est joignable que sur certains reseaux : essayer chaque adresse
    for adr in B.sh(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", "comfyui"]).split():
        try:
            urllib.request.urlopen("http://%s:8188/system_stats" % adr, timeout=5)
            comfy = "http://%s:8188" % adr
            break
        except Exception:
            continue
    print("ComfyUI :", comfy, "| chauffe puis repos %d s" % a.repos_s, flush=True)
    B.serie("chauffe", ipsg, 3, 3, 500, ratio, 32, ech)

    d = Discussions(ipsg, a.courts, a.longs, ratio)
    t_repos = time.time()
    d.demarrer()
    time.sleep(a.repos_s)

    t_charge = time.time()
    res = {}
    wf_video = CV.workflow("A calm lake at sunrise, slow camera pan, mist over the water, birds flying", "16:9 (Widescreen)",
                           0.4, 10, 1234, None, True)
    wf_img = json.loads(json.dumps(CI.WORKFLOW))
    wf_img["5"]["inputs"]["prompt"] = "A bespoke oak kitchen in a bright workshop, warm light, photorealistic"
    wf_img["13"]["inputs"]["megapixels"] = 2.0
    wf_img2 = json.loads(json.dumps(wf_img)); wf_img2["7"]["inputs"]["seed"] = 99
    jobs = [threading.Thread(target=comfy_job, args=(comfy, CV.workflow("A calm lake at sunrise, slow camera pan, mist over the water, birds flying" if k == 0 else "A busy city street at night, rain, neon reflections, slow dolly forward", "16:9 (Widescreen)", 0.4, 10, 1234 + k, None, True), "video_minimax" + ("" if k == 0 else "_%d" % (k + 1)), res)) for k in range(a.videos)]
    jobs += [
            threading.Thread(target=comfy_job, args=(comfy, wf_img, "image_1", res)),
            threading.Thread(target=comfy_job, args=(comfy, wf_img2, "image_2", res)),
            threading.Thread(target=rendu_hyperframes, args=(res,))]
    print("CHARGE : video + 2 images + rendu HyperFrames, avec %d discussions en parallele" % (a.courts + a.longs), flush=True)
    [j.start() for j in jobs]
    [j.join() for j in jobs]
    t_fin = time.time()
    time.sleep(10)
    d.arreter()
    rapport["travaux_lourds"] = res
    rapport["repos"] = {"mesures": ech.resume(t_repos), "courts": d.stats(t_repos, t_charge, "court"), "longs": d.stats(t_repos, t_charge, "long")}
    rapport["charge"] = {"duree_s": round(t_fin - t_charge), "mesures": ech.resume(t_charge),
                         "courts": d.stats(t_charge, t_fin, "court"), "longs": d.stats(t_charge, t_fin, "long")}
    pts = [p for p in ech.points if t_charge <= p["t"] <= t_fin]
    rapport["charge"]["vram_hors_sglang_max_mo"] = max((p["vram_totale_utilisee"] - p["vram_sglang"] for p in pts), default=0)
    rapport["charge"]["vram_totale_max_mo"] = max((p["vram_totale_utilisee"] for p in pts), default=0)
    rapport["controles"] = controles_oom()
    print(json.dumps(rapport, ensure_ascii=False, indent=1)[:3000], flush=True)

    print("Restauration de la configuration du .env...", flush=True)
    B.attendre_froid(40, 600)
    subprocess.run(B.DC + ["up", "-d", "--force-recreate", "--no-deps", "sglang"], cwd=ROOT, capture_output=True)
    rapport["restaure_en_s"] = B.attendre_pret(time.time())
    ech.stop = True
    sortie = os.path.join(ROOT, "data", "evals", "bench-mixte-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    json.dump(rapport, open(sortie + ".json", "w"), ensure_ascii=False, indent=1)
    print("Termine :", sortie + ".json", flush=True)


if __name__ == "__main__":
    sys.exit(main())
