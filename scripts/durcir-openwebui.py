#!/usr/bin/env python3
"""durcir-openwebui.py — impose les reglages de securite d'Open WebUI sur une instance EN SERVICE.

Les variables d'environnement d'Open WebUI ne servent qu'au premier demarrage : ensuite la base garde
sa valeur. Ce script remet les bonnes valeurs par l'API d'administration. Idempotent.

    ./stack durcir            applique et affiche ce qui change
    ./stack durcir --simuler  affiche seulement

Reglages (surchargeables dans .env) :
- ENABLE_SIGNUP=false, DEFAULT_USER_ROLE=pending : comptes par invitation ;
- PENDING_USER_OVERLAY_TITLE / _CONTENT : message en francais vu par un compte en attente ;
- WEBUI_URL = WEBUI_URL_PUBLIC : adresse utilisee dans les liens de partage et les notifications.
Le CORS (CORS_ALLOW_ORIGIN) est une variable d'environnement non persistante : docker-compose.yml.
"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
sys_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = sys_argv

SIMULER = "--simuler" in sys.argv

TITRE = "Compte en attente de validation"
MESSAGE = ("Votre compte a bien été créé. Il sera activé par l'administrateur ; vous recevrez une confirmation. "
           "Pour toute question, contactez votre interlocuteur habituel.")


def main():
    env = cwt.read_env()
    voulu = {
        "ENABLE_SIGNUP": env.get("ENABLE_SIGNUP", "false").lower() == "true",
        "DEFAULT_USER_ROLE": env.get("DEFAULT_USER_ROLE", "pending"),
        "PENDING_USER_OVERLAY_TITLE": env.get("PENDING_USER_OVERLAY_TITLE", TITRE),
        "PENDING_USER_OVERLAY_CONTENT": env.get("PENDING_USER_OVERLAY_CONTENT", MESSAGE),
    }
    if env.get("WEBUI_URL_PUBLIC"):
        voulu["WEBUI_URL"] = env["WEBUI_URL_PUBLIC"]

    ip = cwt.container_ip("open-webui")
    if not ip:
        print("Open WebUI n'est pas demarre.", file=sys.stderr)
        return 1
    base = "http://" + ip + ":8080"
    api = cwt.WebUI(base, cwt.login(base, env.get("WEBUI_ADMIN_EMAIL", ""), env.get("WEBUI_ADMIN_PASSWORD", "")))
    st, conf = api.call("GET", "/api/v1/auths/admin/config")
    if st != 200:
        print("Lecture de la configuration impossible : %s %s" % (st, conf), file=sys.stderr)
        return 1

    changes = {k: v for k, v in voulu.items() if conf.get(k) != v}
    for k, v in changes.items():
        print("%-30s %r -> %r" % (k, conf.get(k), v))
    if not changes:
        print("OK : deja conforme")
        return 0
    if SIMULER:
        print("(simulation : rien n'est modifie)")
        return 0
    conf.update(changes)
    st, rep = api.call("POST", "/api/v1/auths/admin/config", conf)
    if st != 200:
        print("Ecriture refusee : %s %s" % (st, rep), file=sys.stderr)
        return 1
    st, relu = api.call("GET", "/api/v1/auths/admin/config")
    restes = [k for k, v in voulu.items() if relu.get(k) != v]
    if restes:
        print("ECHEC : non applique : " + ", ".join(restes), file=sys.stderr)
        return 1
    print("OK : %d reglage(s) applique(s)" % len(changes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
