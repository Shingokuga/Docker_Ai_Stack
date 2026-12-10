#!/usr/bin/env python3
"""test-webui-agents.py — Test d'acceptation des agents Open WebUI (./stack test-agents).

Pour chaque agent du manifeste, verifie dans Open WebUI (pas dans les fichiers) :
  - chaque base de connaissances existe, contient bien tous ses documents, et repond a une VRAIE recherche
    semantique (la « sonde » du manifeste) avec le bon contenu ;
  - chaque skill existe, est actif, avec ses fichiers joints ;
  - le modele existe, sur le bon modele de base, avec son prompt, ses suggestions, ses bases, ses skills
    et ses outils.
Sortie : une ligne par controle ; code de retour 1 si un controle echoue.
"""
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webui_common import ROOT, connect, items, read_env  # noqa: E402
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("cwa", os.path.join(os.path.dirname(os.path.abspath(__file__)), "create-webui-agents.py"))
cwa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cwa)

echecs = []


def check(condition, ok_msg, ko_msg):
    print(("✅ " if condition else "❌ ") + (ok_msg if condition else ko_msg), flush=True)
    if not condition:
        echecs.append(ko_msg)
    return condition


def main():
    only = [a for a in sys.argv[1:] if not a.startswith("-")]
    ens_arg = next((a for a in sys.argv[1:] if a.startswith("--sets=")), None)
    manifest = cwa.load_json(os.path.join(cwa.AGENTS_DIR, "manifest.json"))
    kb_defs = {k["id"]: k for k in manifest["knowledge"]}
    api, active = connect(read_env())
    code, rep = api.call("GET", "/api/v1/tools/")
    outils = {t["id"] for t in items(rep)} if code == 200 else set()

    env = read_env()
    sets = [s.strip() for s in ((ens_arg.split("=", 1)[1]) if ens_arg else env.get("AGENT_SET", "clients")).split(",") if s.strip()]
    for agent in manifest["agents"]:
        if only and agent["id"] not in only:
            continue
        if agent.get("sets") and not (set(agent["sets"]) & set(sets)):
            print("ℹ  agent « " + agent["name"] + " » ignore (ensemble " + ", ".join(agent["sets"]) + ")")
            continue
        if any(s not in active for s in agent.get("requires", [])):
            print("ℹ  agent « " + agent["name"] + " » ignore (service inactif)")
            continue
        print("\n▸ " + agent["name"])
        agent_dir = os.path.join(cwa.AGENTS_DIR, agent["dir"])
        skills_dir = os.path.join(agent_dir, "skills")
        index = cwa.load_json(os.path.join(agent_dir, "skills.json"))["skills"]

        # --- bases de connaissances
        kb_ids = {}
        for kid in agent.get("knowledge", []):
            kb = kb_defs[kid]
            docs = cwa.echantillon(cwa.documents_base(kb, skills_dir, index), kb["name"])
            reel = cwa.find_kb(api, kb["name"])
            if not check(bool(reel), "base « " + kb["name"] + " » presente", "base « " + kb["name"] + " » ABSENTE (./stack agents)"):
                continue
            kb_ids[kid] = reel
            code, rep = api.call("GET", "/api/v1/knowledge/" + reel + "/files?page=1")
            total = rep.get("total") if isinstance(rep, dict) and "total" in rep else len(items(rep))
            check(code == 200 and total == len(docs), "  " + str(total) + "/" + str(len(docs)) + " documents indexes",
                  "  « " + kb["name"] + " » : " + str(total) + " documents pour " + str(len(docs)) + " attendus (code " + str(code) + ")")
            # base echantillonnee (VM de test) : le document vise par la sonde n'y est pas forcement
            sonde = None if env.get("KB_ECHANTILLON") else kb.get("probe")
            if sonde:
                code, rep = api.call("POST", "/api/v1/retrieval/query/collection",
                                     {"collection_names": [reel], "query": sonde["query"], "k": 4}, timeout=180)
                docs_trouves = []
                if code == 200 and isinstance(rep, dict):
                    for lot in rep.get("documents") or []:
                        docs_trouves.extend(lot if isinstance(lot, list) else [lot])
                texte = " ".join(str(d) for d in docs_trouves).lower()
                check(any(e.lower() in texte for e in sonde["expect"]),
                      "  recherche semantique : « " + sonde["query"][:55] + "... » -> contenu pertinent (" + str(len(docs_trouves)) + " extraits)",
                      "  recherche semantique sans resultat pertinent (code " + str(code) + ", " + str(len(docs_trouves)) + " extraits) : " + sonde["query"][:60])

        # --- skills
        manquants, inactifs, sans_fichiers = [], [], []
        for s in index:
            code, rep = api.call("GET", "/api/v1/skills/id/" + s["id"])
            if code != 200 or not isinstance(rep, dict):
                manquants.append(s["id"])
                continue
            if not rep.get("is_active", True):
                inactifs.append(s["id"])
            attendus = len(cwa.skill_files(os.path.join(skills_dir, s["id"]))) - 1
            code, fich = api.call("GET", "/api/v1/skills/id/" + s["id"] + "/files")
            if attendus and code == 200 and len(items(fich) or (fich or {}).get("files", []) or []) < attendus:
                sans_fichiers.append(s["id"])
        check(not manquants and not inactifs, str(len(index)) + " skills presents et actifs",
              "skills manquants/inactifs : " + ", ".join(manquants + inactifs))
        check(not sans_fichiers, "fichiers joints des skills presents", "skills sans leurs fichiers joints : " + ", ".join(sans_fichiers))

        # --- modele
        code, m = api.call("GET", "/api/v1/models/model?id=" + urllib.parse.quote(agent["id"]))
        if not check(code == 200 and isinstance(m, dict) and m.get("id") == agent["id"],
                     "modele « " + agent["name"] + " » present", "modele « " + agent["name"] + " » ABSENT (./stack agents)"):
            continue
        meta = m.get("meta") or {}
        morceaux = []
        for nom in [agent["prompt"]] + list(agent.get("prompt_extra") or []):
            with open(os.path.join(agent_dir, nom), encoding="utf-8") as f:
                morceaux.append(f.read().strip())
        prompt = "\n\n".join(morceaux)
        check(m.get("base_model_id") == agent["base_model"], "  modele de base : " + str(m.get("base_model_id")),
              "  modele de base " + str(m.get("base_model_id")) + " au lieu de " + agent["base_model"])
        systeme = (m.get("params") or {}).get("system", "").strip()
        # Le prompt deploye est celui du depot, suivi eventuellement d une note signalant les bases
        # non rattachees (voir create-webui-agents.py) : on compare le debut, pas l egalite stricte.
        check(systeme.startswith(prompt), "  prompt systeme identique au depot (" + str(len(prompt)) + " car.)",
              "  prompt systeme different du depot")
        non_rattachees = [k for k in agent.get("knowledge", []) if k not in kb_ids]
        if non_rattachees:
            noms = [kb_defs[k]["name"] for k in non_rattachees]
            check("indisponibles" in systeme and all(n in systeme for n in noms),
                  "  prompt signale les " + str(len(noms)) + " base(s) non rattachee(s)",
                  "  prompt ne signale pas les bases non rattachees : " + ", ".join(noms))
        for cap, val in (agent.get("capabilities") or {}).items():
            check((meta.get("capabilities") or {}).get(cap, True) == val, "  capacite " + cap + " = " + str(val),
                  "  capacite " + cap + " differente de " + str(val) + " (./stack agents)")
        check(len(meta.get("suggestion_prompts") or []) == len(agent.get("suggestions", [])),
              "  " + str(len(meta.get("suggestion_prompts") or [])) + " suggestions de prompts", "  suggestions de prompts manquantes")
        ids_savoir = {k.get("id") for k in meta.get("knowledge") or []}
        check(ids_savoir == set(kb_ids.values()) and len(ids_savoir) == len(agent.get("knowledge", [])),
              "  " + str(len(ids_savoir)) + " bases de connaissances rattachees", "  bases rattachees incorrectes : " + str(ids_savoir))
        attendus = len(index) + len(cwa.skills_references(api, agent))
        check(len(meta.get("skillIds") or []) == attendus, "  " + str(len(meta.get("skillIds") or [])) + " skills rattaches",
              "  skills rattaches : " + str(len(meta.get("skillIds") or [])) + "/" + str(attendus))
        if agent.get("subagents"):
            sa = ((meta.get("subagents") or {}).get("model_ids")) or []
            attendus_sa = cwa.sous_agents_disponibles(api, agent)
            check(set(sa) == set(attendus_sa) and sa, "  " + str(len(sa)) + " sous-agent(s) : " + ", ".join(sa),
                  "  sous-agents " + str(sa) + " au lieu de " + str(attendus_sa))
            code, conf = api.call("GET", "/api/v1/configs/subagents")
            check(code == 200 and (conf or {}).get("ENABLE_SUBAGENTS"), "  sous-agents actives dans les reglages",
                  "  sous-agents DESACTIVES dans les reglages (Reglages admin > Sous-agents)")
        voulus, absents = cwa.outils_voulus(agent, outils)
        check(set(meta.get("toolIds") or []) == set(voulus), "  " + str(len(voulus)) + " outils rattaches : " + ", ".join(voulus),
              "  outils rattaches " + str(meta.get("toolIds")) + " au lieu de " + str(voulus))
        if absents:
            print("ℹ  outils non rattaches (service inactif) : " + ", ".join(absents))

    print("")
    if echecs:
        print("Resultat : " + str(len(echecs)) + " controle(s) en echec")
        return 1
    print("Resultat : tous les controles passent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
