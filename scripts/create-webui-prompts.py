#!/usr/bin/env python3
"""create-webui-prompts.py — synchronise les prompts (modeles de demandes) de openwebui-prompts/prompts.json.

    ./stack prompts

Chaque prompt est tape dans le chat avec « / » (ex. /devis) et ouvre un formulaire a remplir ({{champ}}).
Partages en lecture avec tous les utilisateurs. Idempotent : cree, met a jour si le texte a change ; le depot fait foi.
Supprime seulement les commandes listees dans « retires » (les prompts crees a la main restent).
Source : scripts/prompts-source.py genere prompts.json.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webui_common import GRANT_ALL_READ, ROOT, connect, err, info, items, ok, warn  # noqa: E402


def main():
    with open(os.path.join(ROOT, "openwebui-prompts", "prompts.json"), encoding="utf-8") as f:
        donnees = json.load(f)
    voulus = donnees["prompts"]
    # Modules (config/modules.json) : seules les sections choisies sont installees ; les autres sont retirees.
    try:
        import modules as _modules
        hors = _modules.toutes_sections() - _modules.sections_actives()
    except (ImportError, OSError, ValueError) as e:
        warn("modules : catalogue illisible (" + str(e) + "), toutes les sections sont installees")
        hors = set()
    exclus = [p for p in voulus if p.get("tags") and p["tags"][0] in hors]
    voulus = [p for p in voulus if p not in exclus]
    api, _ = connect()
    code, rep = api.call("GET", "/api/v1/prompts/")
    existants = {p["command"].lstrip("/"): p for p in items(rep)} if code == 200 else {}
    echecs = 0
    for p in voulus:
        corps = {"command": p["command"], "name": p["name"], "content": p["content"], "tags": p.get("tags") or [],
                 "access_grants": GRANT_ALL_READ, "commit_message": "synchronisation depuis le depot"}
        cur = existants.get(p["command"])
        if cur is None:
            code, rep = api.call("POST", "/api/v1/prompts/create", corps)
            action = "cree"
        elif cur.get("content") != p["content"] or cur.get("name") != p["name"]:
            code, rep = api.call("POST", "/api/v1/prompts/id/%s/update" % cur["id"], corps)
            action = "mis a jour"
        else:
            action, code, rep = "inchange", 200, cur
        if code != 200 or not rep:
            err("/%s : echec (HTTP %s) %s" % (p["command"], code, str(rep)[:150]))
            echecs += 1
            continue
        pid = rep.get("id") or (cur or {}).get("id")
        if action != "inchange" and pid:
            api.call("POST", "/api/v1/prompts/id/%s/access/update" % pid, {"access_grants": GRANT_ALL_READ})
        info("/%s : %s" % (p["command"], action))
    for commande in list(donnees.get("retires", [])) + [p["command"] for p in exclus]:
        cur = existants.get(commande)
        if cur:
            code, _ = api.call("DELETE", "/api/v1/prompts/id/%s/delete" % cur["id"])
            info("/%s : supprime (retire du depot ou module non installe)" % commande) if code == 200 else err("/%s : suppression en echec" % commande)
    (warn if echecs else ok)("%d prompt(s) synchronise(s)%s" % (len(voulus) - echecs, ", %d en echec" % echecs if echecs else ""))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
