#!/usr/bin/env python3
"""eval-hebdo.py — evaluation complete des agents, une fois par semaine, bilan sur Telegram.

    ./stack eval-hebdo            une passe complete (ce que fait la tache cron)
    ./stack eval-hebdo --cron     installe la tache (dimanche 04:00)

Rejoue tous les cas de openwebui-agents/evals.json (scripts/eval-agents.py), resultat dans
data/evals/hebdo-AAAA-MM-JJ.json, puis compare a la semaine precedente. Envoie par la meme chaine que la
surveillance (n8n -> Telegram) : un bilan court chaque semaine ; une ALERTE si le taux de reussite baisse
de 10 points ou plus, ou si des cas qui reussissaient echouent (regressions, listees).
"""
import glob
import importlib.util
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("surv", os.path.join(ROOT, "scripts", "surveillance.py"))
surv = importlib.util.module_from_spec(spec)
_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(surv)
sys.argv = _argv


def lire(chemin):
    d = json.load(open(chemin))
    statuts = {c["cas"]: c.get("statut") for c in d.get("cas", [])}
    joues = d.get("joues") or 0
    return {"taux": round(100 * (d.get("reussis") or 0) / joues) if joues else 0, "reussis": d.get("reussis"),
            "joues": joues, "statuts": statuts}


def main():
    if "--cron" in sys.argv:
        ligne = "0 4 * * 0 cd %s && python3 scripts/eval-hebdo.py >> %s/eval-hebdo.log 2>&1 # ustack-eval-hebdo" % (ROOT, os.path.expanduser("~"))
        cron = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
        nouveau = "".join(l + "\n" for l in cron.splitlines() if "# ustack-eval-hebdo" not in l) + ligne + "\n"
        subprocess.run(["crontab", "-"], input=nouveau, text=True, check=True)
        print("Tache installee : " + ligne)
        return 0
    env = surv.cwt.read_env()
    precedents = sorted(glob.glob(os.path.join(ROOT, "data", "evals", "hebdo-*.json")))
    chemin = os.path.join(ROOT, "data", "evals", "hebdo-%s.json" % time.strftime("%Y-%m-%d"))
    t0 = time.time()
    p = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "eval-agents.py"), "--json", chemin], cwd=ROOT)
    duree = round((time.time() - t0) / 60)
    if not os.path.exists(chemin):
        surv.envoyer(env, [("critique", "Evaluation hebdomadaire des agents : echec du lancement (code %s)" % p.returncode)])
        return 1
    r = lire(chemin)
    alertes = []
    ligne = "Evaluation des agents : %d %% (%s/%s cas) en %d min" % (r["taux"], r["reussis"], r["joues"], duree)
    precedent = [x for x in precedents if x != chemin]
    if precedent:
        a = lire(precedent[-1])
        ligne += " ; semaine precedente %d %%" % a["taux"]
        regressions = sorted(c for c, s in r["statuts"].items() if s != "REUSSI" and a["statuts"].get(c) == "REUSSI")
        if r["taux"] <= a["taux"] - 10 or regressions:
            alertes.append(("alerte", ligne + (". Cas qui reussissaient et echouent : " + ", ".join(regressions) if regressions else "")))
    if not alertes:
        echecs = sorted(c for c, s in r["statuts"].items() if s != "REUSSI")
        alertes.append(("info", ligne + (". En echec : " + ", ".join(echecs) if echecs else ".")))
    surv.envoyer(env, alertes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
