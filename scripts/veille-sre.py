#!/usr/bin/env python3
"""veille-sre.py — veille continue de la stack dans Open WebUI : ne parle que si quelque chose CHANGE.

    ./stack veille-sre               cree ou met a jour (idempotent)
    ./stack veille-sre --maintenant  lance aussi un passage tout de suite

Cree, pour le compte administrateur de .env, dans le dossier « Administration » :
- l'automatisation native « Veille SRE » de type CODE (Open WebUI 0.14, bac a sable, sans LLM) : toutes les
  VEILLE_SRE_MINUTES (15 par defaut) elle appelle l'outil « Supervision de la stack » (stack_health.veille),
  compare la signature des problemes en cours avec celle du passage precedent (state de l'automatisation) et :
    - rien n'a change  -> silence (aucune conversation creee) ;
    - un changement    -> une conversation avec les nouveaux problemes, les retablissements et l'etat courant,
                          affichee par le modele « Rapport quotidien » (pipe sans LLM, aucune charge GPU).
Complete l'alerte Telegram de ./stack surveillance par une vue dans l'interface ; ne la remplace pas.
Prerequis : ./stack outils (stack_health 1.1+, rapport_quotidien 1.3+), ./stack rapport-quotidien (modele),
et la surveillance installee (./stack surveillance --cron) dont le dossier est monte dans Open WebUI.
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webui_common import connect, read_env, stack_mode  # noqa: E402

DOSSIER = "Administration"
AUTOMATISATION = "Veille SRE"
MODELE = "rapport_quotidien"  # pipe sans LLM : affiche tel quel le message prefixe [veille-sre]
OUTIL = "stack_health"

# Execute par Open WebUI dans son bac a sable (Monty) : sous-ensemble de Python, aucun acces fichier/reseau,
# seulement call_tool sur l'outil approuve a l'enregistrement. Ne rien renvoyer = garder l'etat, rester muet.
CODE = '''r = await call_tool("stack_health.veille", {})
avant = (state or {}).get("problemes") or {}
apres = r.get("problemes") or {}
if r.get("signature") == (state or {}).get("signature", ""):
    return None
nouveaux = [k for k in sorted(apres) if k not in avant]
partis = [k for k in sorted(avant) if k not in apres]
lignes = ["[veille-sre]", "**Veille SRE : changement detecte**", ""]
if nouveaux:
    lignes.append("Nouveaux problemes :")
    for k in nouveaux:
        lignes.append("- " + str(apres[k][1] if len(apres[k]) > 1 else k))
if partis:
    lignes.append("Retablis :")
    for k in partis:
        lignes.append("- " + str(avant[k][1] if len(avant[k]) > 1 else k))
lignes.append("")
lignes.append(r.get("texte", ""))
return {"state": {"signature": r.get("signature", ""), "problemes": apres}, "prompt": "\\n".join(lignes)}
'''


def main():
    env = read_env()
    if stack_mode(env) == "test" and "--test" not in sys.argv:
        print("STACK=test : instance de test — veille-sre ne cree pas l'automation ici "
              "(reserver a la prod/clients). Utiliser --test pour forcer.", file=sys.stderr)
        return 0
    # connect() est sensible a STACK et echec-ferme : en test il cible forcement l'instance de test
    # (ustack-owui-test), jamais l'Open WebUI de prod.
    api, _actifs = connect(env)

    # 1. Prerequis : l'outil (fonction veille) et le modele d'affichage. Sans eux, l'enregistrement est refuse
    #    (« No tool ... you can use ») ou chaque passage echouerait.
    st, outil = api.call("GET", "/api/v1/tools/id/" + OUTIL)
    if st != 200 or "def veille" not in str((outil or {}).get("content", "")):
        print("Outil « %s » absent ou trop ancien (fonction veille) : lancer d'abord ./stack outils." % OUTIL, file=sys.stderr)
        return 1
    st, fiche = api.call("GET", "/api/v1/models/model?id=" + MODELE)
    if st != 200:
        print("Modele « %s » introuvable : lancer d'abord ./stack rapport-quotidien." % MODELE, file=sys.stderr)
        return 1

    # 2. Dossier
    st, dossiers = api.call("GET", "/api/v1/folders/")
    dossier = next((d for d in (dossiers if isinstance(dossiers, list) else []) if d["name"] == DOSSIER and not d.get("parent_id")), None)
    if not dossier:
        st, dossier = api.call("POST", "/api/v1/folders/", {"name": DOSSIER})
    print("Dossier « %s » : %s" % (DOSSIER, "OK" if dossier and dossier.get("id") else dossier))

    # 3. Automatisation de type code, toutes les N minutes (5 a 1440 ; la surveillance passe toutes les 5 min)
    try:
        minutes = max(5, min(int(env.get("VEILLE_SRE_MINUTES") or 15), 1440))
    except ValueError:
        minutes = 15
    debut = datetime.date.today().strftime("%Y%m%d")  # annee en dur = automation morte ; partir de la date du jour
    rrule = "DTSTART;TZID=Europe/Paris:%sT000000\nRRULE:FREQ=MINUTELY;INTERVAL=%d" % (debut, minutes)
    form = {"name": AUTOMATISATION, "folder_id": dossier["id"], "is_active": True,
            "data": {"triggers": [{"type": "schedule", "rrule": rrule}],
                     "action": {"type": "code", "code": CODE, "model_id": MODELE,
                                "target": {"type": "chat", "new_chat": True}}}}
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
    print("Automatisation « %s » (toutes les %d min) : OK ; prochains passages : %s" % (AUTOMATISATION, minutes, ", ".join(prochaines) or "?"))
    if "--maintenant" in sys.argv:
        st, r = api.call("POST", "/api/v1/automations/%s/run" % auto["id"])
        print("Veille lancee maintenant : %s" % ("OK" if st == 200 else "%s %s" % (st, str(r)[:200])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
