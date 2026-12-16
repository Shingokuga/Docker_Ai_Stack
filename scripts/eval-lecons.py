#!/usr/bin/env python3
"""eval-lecons.py — mesure si la base « Leçons pour LLM » fait baisser les erreurs d'outils (./stack eval-lecons).

    ./stack eval-lecons                 rejoue la serie « erreurs » (openwebui-agents/evals.json), compte les erreurs, compare au passage precedent
    ./stack eval-lecons --cas a,b       seulement certains cas (ids sans le prefixe « err- » acceptes)
    ./stack eval-lecons --historique    affiche les mesures passees sans rien rejouer
    ./stack eval-lecons --dernier       reaffiche le tableau recapitulatif du dernier passage complet (aussi : data/evals/dernier-recapitulatif.txt)
    ./stack eval-lecons --cron          pose le cron quotidien (05 h 00, apres la relecture des conversations de 03 h 50)

Principe : ~65 situations choisies pour provoquer des erreurs d'outils (fichier absent, parametre faux, commande refusee,
outil qui n'existe pas...). Chaque jour on rejoue LES MEMES. Pas de critere de reussite : on compte, dans les conversations
enregistrees, les appels d'outils en echec (meme detecteur que ./stack lecons). La base « Leçons pour LLM » grossit entre
deux passages ; si elle sert, le nombre d'echecs par appel baisse. Chaque passage note le nombre de fiches validees.
Resultats : data/lecons/mesures.json. Les conversations de la serie alimentent aussi la relecture de nuit.
"""
import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from webui_common import connect, info, read_env, warn  # noqa: E402

spec = importlib.util.spec_from_file_location("lecons", os.path.join(ROOT, "scripts", "lecons.py"))
lecons = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lecons)
_sp = importlib.util.spec_from_file_location("eval_agents", os.path.join(ROOT, "scripts", "eval-agents.py"))
ea = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(ea)
ea_cellule, ea_barre = ea.cellule, ea.barre

MESURES = os.path.join(lecons.DOSSIER, "mesures.json")


def charger():
    try:
        with open(MESURES, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def nb_fiches():
    try:
        with open(lecons.FICHIER_VALIDE, encoding="utf-8") as f:
            return len(re.findall(r"^## ", f.read(), re.M))
    except OSError:
        return 0


def nettoyer_projets_test():
    """Supprime dans studio-video les projets que la serie « erreurs » y cree (test-err-*, mon-projet-ete-*),
    pour ne pas les accumuler d'un passage a l'autre (et ne plus voir « le projet existe deja » au relancement).
    Meilleur effort : n'interrompt ni ne fait echouer l'evaluation."""
    script = """
import os, re, shutil
racine = "/projets"
motifs = [re.compile(r"^test-err-[a-z0-9]+$"), re.compile(r"^mon-projet-ete-[0-9]+$")]
supprimes = []
if os.path.isdir(racine):
    for utilisateur in os.listdir(racine):
        dossier = os.path.join(racine, utilisateur)
        if not os.path.isdir(dossier):
            continue
        for projet in os.listdir(dossier):
            chemin = os.path.join(dossier, projet)
            if os.path.isdir(chemin) and any(m.match(projet) for m in motifs):
                shutil.rmtree(chemin, ignore_errors=True)
                supprimes.append(utilisateur + "/" + projet)
print("NETTOYE " + ",".join(supprimes))
"""
    try:
        r = subprocess.run(["docker", "compose", "exec", "-T", "studio-video", "python3", "-c", script],
                           cwd=ROOT, capture_output=True, text=True, timeout=120)
        ligne = next((l for l in (r.stdout or "").splitlines() if l.startswith("NETTOYE ")), "")
        noms = [x for x in ligne[len("NETTOYE "):].split(",") if x]
        if noms:
            info("studio-video : %d projet(s) de test supprime(s) (%s%s)" % (
                len(noms), ", ".join(noms[:5]), ", ..." if len(noms) > 5 else ""))
    except Exception as e:  # noqa: BLE001
        warn("nettoyage studio-video non effectue : %s" % str(e)[:120])


def compter(api, rapport):
    """Echecs d'outils dans les conversations d'un rapport eval-agents."""
    cas_res, par_outil = [], {}
    for c in rapport.get("cas", []):
        if not c.get("conversation"):
            continue
        code, rep = api.call("GET", "/api/v1/chats/" + c["conversation"].split("/c/")[-1])
        msgs = ((((rep or {}).get("chat") or {}).get("history") or {}).get("messages") or {}) if code == 200 else {}
        appels, echecs, detail = 0, 0, []
        for m in msgs.values():
            if m.get("role") != "assistant" or not isinstance(m.get("output"), list):
                continue
            for nom, args, texte, motif in lecons.evenements(m["output"]):
                appels += 1
                if motif:
                    echecs += 1
                    par_outil[nom] = par_outil.get(nom, 0) + 1
                    detail.append("%s : %s" % (nom, lecons.nettoyer(texte, 90)))
        cas_res.append({"cas": c["cas"], "agent": c.get("agent"), "appels": appels, "echecs": echecs,
                        "duree_s": c.get("duree_s"), "detail": detail[:4]})
    return cas_res, par_outil


def recapitulatif(m, rapport):
    """Une ligne par cas : 🟢 aucune erreur d'outil, 🟠 des erreurs d'outil, 🔴 reponse en panne, ⚪ ignore."""
    statuts = {c["cas"]: c for c in (rapport or {}).get("cas", [])}
    lignes = ["╔══ SÉRIE « ERREURS » — %s — %d fiche(s) en base " % (m["date"], m["fiches"]) + "═" * 18]
    n = {"🟢": 0, "🟠": 0, "🔴": 0, "⚪": 0}
    for c in m["cas"]:
        st = statuts.get(c["cas"], {})
        if st.get("statut") == "ERREUR" or any(not x["ok"] and x["critere"] == "reponse terminee" for x in st.get("criteres", [])):
            ic = "🔴"
        elif c["echecs"]:
            ic = "🟠"
        else:
            ic = "🟢"
        n[ic] += 1
        lignes.append("║ %s  %-24s %-32s %2d appel(s)  %2d échec(s)  %4s s" % (
            ic, (c.get("agent") or "")[:24], c["cas"].replace("err-", "")[:32], c["appels"], c["echecs"], int(c.get("duree_s") or 0)))
        for dtl in c.get("detail", [])[:2]:
            lignes.append("║        ↳ " + dtl[:100])
    n["⚪"] = sum(1 for c in (rapport or {}).get("cas", []) if c.get("statut") == "IGNORE")
    lignes.append("╠" + "═" * 70)
    lignes.append("║ 🟢 %d sans erreur   🟠 %d avec erreur(s)   🔴 %d en panne   ⚪ %d ignoré(s)   — %d cas"
                  % (n["🟢"], n["🟠"], n["🔴"], n["⚪"], len(m["cas"]) + n["⚪"]))
    lignes.append("║ %s" % resume(m))
    lignes.append("╚" + "═" * 70)
    return "\n".join(lignes)


def tableau_lecons(m, rapport, precedent=None):
    """Page de bilan Markdown : 🟢 aucune erreur d'outil, 🟠 des erreurs, 🔴 reponse en panne."""
    statuts = {c["cas"]: c for c in (rapport or {}).get("cas", [])}
    lignes, n = [], {"🟢": 0, "🟠": 0, "🔴": 0}
    for c in sorted(m["cas"], key=lambda c: -c["echecs"]):
        st = statuts.get(c["cas"], {})
        panne = st.get("statut") == "ERREUR" or any(not x["ok"] and x["critere"] == "reponse terminee" for x in st.get("criteres", []))
        ic = "🔴" if panne else ("🟠" if c["echecs"] else "🟢")
        n[ic] += 1
        lignes.append("| %s | %s | %s | %d | %d | %d s | %s | %s |" % (
            ic, ea_cellule((c.get("agent") or ""), 22), ea_cellule(c["cas"].replace("err-", ""), 36), c["appels"], c["echecs"],
            int(c.get("duree_s") or 0), ea_cellule(" · ".join(c.get("detail", [])[:2]), 110), ea.lien(st)))
    taux = 100.0 * m["echecs"] / max(1, m["appels"])
    tete = "🟢" if not m["echecs"] else ("🟠" if taux < 15 else "🔴")
    l = ["# 📊 Erreurs d'outils — %s" % m["date"], "",
         "## %s %.1f %% d'appels en échec  `%s`" % (tete, taux, ea_barre(m["appels"] - m["echecs"], m["appels"])), "",
         "| 🟢 Sans erreur | 🟠 Avec erreur(s) | 🔴 En panne | Appels d'outils | Échecs | 📚 Fiches en base |", "|:-:|:-:|:-:|:-:|:-:|:-:|",
         "| **%d** | **%d** | **%d** | %d | **%d** | %d |" % (n["🟢"], n["🟠"], n["🔴"], m["appels"], m["echecs"], m["fiches"]), ""]
    if precedent:
        d = m["echecs"] - precedent["echecs"]
        tp = 100.0 * precedent["echecs"] / max(1, precedent["appels"])
        l += ["**%s Évolution vs passage du %s :** %+d échec(s), taux %.1f %% → %.1f %%, %+d fiche(s) en base." % (
            "📉" if d < 0 else ("📈" if d > 0 else "➖"), precedent["date"], d, tp, taux, m["fiches"] - precedent["fiches"]), ""]
    if m["par_outil"]:
        l += ["| Outil en échec | Échecs |", "|---|:-:|"] + ["| `%s` | %d |" % (o, k) for o, k in list(m["par_outil"].items())[:8]] + [""]
    l += ["| | Agent | Cas | Appels | Échecs | Durée | Erreur d'outil | Conversation |", "|:-:|---|---|:-:|:-:|--:|---|:-:|"] + lignes
    return "\n".join(l)


def dernier(_a=None):
    ms = [x for x in charger() if not x.get("partiel")]
    if not ms:
        print("Aucune mesure complète : ./stack eval-lecons")
        return 1
    dossier = os.path.join(ROOT, "data", "evals")
    rapports = sorted(f for f in os.listdir(dossier) if f.startswith("lecons-")) if os.path.isdir(dossier) else []
    rapport = None
    if rapports:
        try:
            with open(os.path.join(dossier, rapports[-1]), encoding="utf-8") as f:
                rapport = json.load(f)
        except (OSError, ValueError):
            pass
    print(recapitulatif(ms[-1], rapport))
    return 0


def resume(m):
    return "%d echec(s) sur %d appel(s) d'outils (%.1f %%), %d cas, %d fiche(s) dans la base" % (
        m["echecs"], m["appels"], 100.0 * m["echecs"] / max(1, m["appels"]), m["cas_joues"], m["fiches"])


def historique(_a=None):
    ms = charger()
    if not ms:
        print("Aucune mesure : ./stack eval-lecons")
        return 0
    print("%-17s %-7s %-8s %-8s %-9s %s" % ("DATE", "CAS", "APPELS", "ECHECS", "TAUX", "FICHES EN BASE"))
    for m in ms:
        print("%-17s %-7d %-8d %-8d %-8.1f%% %d" % (m["date"], m["cas_joues"], m["appels"], m["echecs"], 100.0 * m["echecs"] / max(1, m["appels"]), m["fiches"]))
    return 0


def cron(_a):
    ligne = "0 5 * * * cd %s && python3 scripts/eval-lecons.py >> %s/eval-lecons.log 2>&1 # ustack-eval-lecons" % (ROOT, os.path.expanduser("~"))
    cr = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
    nouveau = "".join(l + "\n" for l in cr.splitlines() if "# ustack-eval-lecons" not in l) + ligne + "\n"
    subprocess.run(["crontab", "-"], input=nouveau, text=True)
    print("✅ cron pose : passage quotidien à 05 h 00")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cas")
    ap.add_argument("--historique", action="store_true")
    ap.add_argument("--dernier", action="store_true", help="reaffiche le tableau recapitulatif du dernier passage complet")
    ap.add_argument("--cron", action="store_true")
    a = ap.parse_args()
    if a.historique:
        return historique()
    if a.dernier:
        return dernier()
    if a.cron:
        return cron(a)
    rapport_json = os.path.join(ROOT, "data", "evals", "lecons-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
    cmd = [sys.executable, os.path.join(ROOT, "scripts", "eval-agents.py"), "--serie", "erreurs", "--garder", "--json", rapport_json]
    if a.cas:
        cmd += ["--cas", ",".join(x if x.startswith("err-") else "err-" + x for x in a.cas.split(","))]
    subprocess.run(cmd, cwd=ROOT)  # code de sortie ignore : aucun critere, seul le comptage compte
    nettoyer_projets_test()  # efface les projets de test crees par le passage (meilleur effort, jamais bloquant)
    try:
        with open(rapport_json, encoding="utf-8") as f:
            rapport = json.load(f)
    except (OSError, ValueError):
        print("❌ pas de rapport : l'evaluation n'a pas abouti.", file=sys.stderr)
        return 1
    api, _ = connect(read_env())
    cas_res, par_outil = compter(api, rapport)
    m = {"date": time.strftime("%Y-%m-%d %H:%M"), "fiches": nb_fiches(), "cas_joues": len(cas_res),
         "appels": sum(c["appels"] for c in cas_res), "echecs": sum(c["echecs"] for c in cas_res),
         "par_outil": dict(sorted(par_outil.items(), key=lambda x: -x[1])), "cas": cas_res,
         "partiel": bool(a.cas)}
    mesures = charger()
    precedent = next((x for x in reversed(mesures) if not x.get("partiel")), None)
    mesures.append(m)
    os.makedirs(os.path.dirname(MESURES), exist_ok=True)
    with open(MESURES, "w", encoding="utf-8") as f:
        json.dump(mesures, f, ensure_ascii=False, indent=1)
    print("\n" + recapitulatif(m, rapport))
    try:  # le tableau dans Open WebUI ; les conversations d'evaluation sont CONSERVEES (liens dans le tableau)
        ea.publier_tableau(api, "📊 %s 🟢 %d 🟠 %d — erreurs d'outils" % (m["date"][5:], sum(1 for c in m["cas"] if not c["echecs"]), sum(1 for c in m["cas"] if c["echecs"])),
                           tableau_lecons(m, rapport, None if a.cas else precedent), rapport.get("dossier"))
    except Exception as e:  # noqa: BLE001
        print("tableau non publie dans Open WebUI : %s" % e, file=sys.stderr)
    os.makedirs(os.path.join(ROOT, "data", "evals"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "evals", "dernier-recapitulatif.txt"), "w", encoding="utf-8") as f:
        f.write(recapitulatif(m, rapport) + "\n")
    print("\nÉchecs par outil :")
    for outil, n in list(m["par_outil"].items())[:8]:
        print("   %3d  %s" % (n, outil))
    if precedent and not a.cas:
        d = m["echecs"] - precedent["echecs"]
        print("== Passage precedent (%s) : %s\n== Evolution : %+d echec(s) ; %+d fiche(s) en base" % (
            precedent["date"], resume(precedent), d, m["fiches"] - precedent["fiches"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
