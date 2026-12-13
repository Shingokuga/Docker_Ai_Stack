#!/usr/bin/env python3
"""rapport-quotidien.py — dossier « Administration » + rapport d'exploitation chaque matin dans Open WebUI.

    ./stack rapport-quotidien           cree ou met a jour (idempotent)
    ./stack rapport-quotidien --maintenant   lance aussi un rapport tout de suite

Cree, pour le compte administrateur de .env :
- le modele « Rapport quotidien » = fonction pipe rapport_quotidien (openwebui-tools/rapport_quotidien.py,
  deployee par ./stack outils), sans LLM : chiffres exacts, aucune charge GPU ; visible des seuls admins ;
- le dossier « Administration » ;
- l'automatisation native « Rapport d'exploitation » : chaque jour a RAPPORT_HEURE (07:00, heure de Paris),
  une nouvelle conversation dans le dossier, avec le rapport des dernieres 24 h (Langfuse + LiteLLM).
"""
import datetime
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _argv

MODELE = "rapport_quotidien"  # id de la fonction pipe
DOSSIER = "Administration"
AUTOMATISATION = "Rapport d'exploitation"


def main():
    env = cwt.read_env()
    if (env.get("STACK", "") or "").strip().lower() == "test" and "--test" not in sys.argv:
        print("STACK=test : instance de test — rapport-quotidien ne cree pas l'automation ici "
              "(reserver a la prod/clients). Utiliser --test pour forcer.", file=sys.stderr)
        return 0
    ip = cwt.container_ip("open-webui")
    if not ip:
        print("Open WebUI n'est pas demarre.", file=sys.stderr)
        return 1
    base = "http://%s:8080" % ip
    api = cwt.WebUI(base, cwt.login(base, env["WEBUI_ADMIN_EMAIL"], env["WEBUI_ADMIN_PASSWORD"]))

    # 1. Modele = la fonction pipe rapport_quotidien (sans LLM). Fiche de modele pour la reserver aux admins
    #    (aucun droit d'acces accorde) ; l'ancien modele « rapport-quotidien » (LLM + outil) est supprime :
    #    les automatisations ne transmettent pas les outils d'un modele.
    api.call("POST", "/api/v1/models/model/delete", {"id": "rapport-quotidien"})
    api.call("GET", "/api/models")  # rafraichit la liste des modeles (sinon « Model not found » au 1er passage)
    fiche = {"id": MODELE, "name": "Rapport quotidien", "base_model_id": None,
             "meta": {"description": "Rapport d'exploitation chiffre, sans IA (administrateurs). Ex. : « 48 h », « 7 jours »."},
             "params": {}, "access_grants": [], "is_active": True}
    st, existant = api.call("GET", "/api/v1/models/model?id=" + MODELE)
    st, r = api.call("POST", "/api/v1/models/model/update" if st == 200 and existant else "/api/v1/models/create", fiche)
    print("Modele « Rapport quotidien » (admins) : %s" % ("OK" if st == 200 else "%s %s" % (st, str(r)[:200])))
    if st != 200:
        return 1

    # 2. Dossier
    st, dossiers = api.call("GET", "/api/v1/folders/")
    dossier = next((d for d in (dossiers if isinstance(dossiers, list) else []) if d["name"] == DOSSIER and not d.get("parent_id")), None)
    if not dossier:
        st, dossier = api.call("POST", "/api/v1/folders/", {"name": DOSSIER})
    print("Dossier « %s » : %s" % (DOSSIER, "OK" if dossier and dossier.get("id") else dossier))

    # 3. Automatisation quotidienne
    h, mn = (env.get("RAPPORT_HEURE") or "07:00").split(":")
    debut = datetime.date.today().strftime("%Y%m%d")  # annee en dur = automation morte ; partir de la date du jour
    rrule = "DTSTART;TZID=Europe/Paris:%sT%02d%02d00\nRRULE:FREQ=DAILY" % (debut, int(h), int(mn))
    form = {"name": AUTOMATISATION, "folder_id": dossier["id"], "is_active": True,
            "data": {"prompt": "Rapport des dernieres 24 h.", "model_id": MODELE, "rrule": rrule,
                     "target": {"type": "chat", "new_chat": True}}}
    st, autos = api.call("GET", "/api/v1/automations/list")
    autos = autos.get("items", autos) if isinstance(autos, dict) else autos
    auto = next((a for a in (autos or []) if a.get("name") == AUTOMATISATION), None)
    if auto:
        st, auto = api.call("POST", "/api/v1/automations/%s/update" % auto["id"], form)
    else:
        st, auto = api.call("POST", "/api/v1/automations/create", form)
    if st != 200:
        print("Automatisation refusee : %s %s" % (st, str(auto)[:300]), file=sys.stderr)
        return 1
    prochaines = [datetime.datetime.fromtimestamp(n / 1e9).strftime("%d/%m %H:%M") for n in (auto.get("next_runs") or [])[:3]]
    print("Automatisation « %s » : OK ; prochains passages : %s" % (AUTOMATISATION, ", ".join(prochaines) or "?"))
    if "--maintenant" in sys.argv:
        st, r = api.call("POST", "/api/v1/automations/%s/run" % auto["id"])
        print("Rapport lance maintenant : %s" % ("OK" if st == 200 else "%s %s" % (st, str(r)[:200])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
