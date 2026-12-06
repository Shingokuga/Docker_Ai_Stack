#!/usr/bin/env python3
"""canal-admin.py — canal « admin » d'Open WebUI : alertes de la stack et rapport, a cote de Telegram.

    ./stack canal-admin           cree le canal prive « admin » et son webhook (idempotent), ecrit CANAL_ADMIN_WEBHOOK dans .env
    ./stack canal-admin --test    y poste un message de test

Le canal est PRIVE (acces : l'administrateur seulement, aucun groupe). `./stack surveillance` y poste chaque alerte.
Instance client : refuse (le canal d'exploitation est celui du proprietaire).
"""
import importlib.util
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_a, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _a
NOM = "admin"


def ecrire_env(cle, valeur):
    chemin = os.path.join(ROOT, ".env")
    texte = open(chemin, encoding="utf-8").read()
    ligne = "%s=%s" % (cle, valeur)
    if re.search(r"(?m)^%s=" % re.escape(cle), texte):
        texte = re.sub(r"(?m)^%s=.*$" % re.escape(cle), lambda _: ligne, texte)
    else:
        texte = texte.rstrip("\n") + "\n\n# Canal d'administration d'Open WebUI (./stack canal-admin)\n" + ligne + "\n"
    open(chemin, "w", encoding="utf-8").write(texte)
    os.chmod(chemin, 0o600)


def poster(base, chemin, texte):
    req = urllib.request.Request(base + chemin, method="POST", data=json.dumps({"content": texte}).encode(),
                                 headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=20).status


def main():
    env = cwt.read_env()
    if env["INSTANCE_ROLE"] == "client":
        print("Instance client : pas de canal d'administration du proprietaire.", file=sys.stderr)
        return 1
    ip = cwt.container_ip("open-webui")
    if not ip:
        print("Open WebUI n'est pas demarre.", file=sys.stderr)
        return 1
    base = "http://%s:8080" % ip
    api = cwt.WebUI(base, cwt.login(base, env["WEBUI_ADMIN_EMAIL"], env["WEBUI_ADMIN_PASSWORD"]))
    st, conf = api.call("GET", "/api/v1/auths/admin/config")
    if st == 200 and not conf.get("ENABLE_CHANNELS"):
        print("Canaux desactives : ./stack durcir les active (ENABLE_CHANNELS).", file=sys.stderr)
        return 1
    if "--test" in sys.argv:
        chemin = env.get("CANAL_ADMIN_WEBHOOK")
        if not chemin:
            print("Pas encore de canal : ./stack canal-admin", file=sys.stderr)
            return 1
        print("Message de test : HTTP %s" % poster(base, chemin, "Test : le canal « admin » recoit les alertes de la stack."))
        return 0

    st, canaux = api.call("GET", "/api/v1/channels/")
    canal = next((c for c in (canaux if isinstance(canaux, list) else []) if c.get("name") == NOM), None)
    if not canal:
        st, canal = api.call("POST", "/api/v1/channels/create", {
            "name": NOM, "description": "Alertes de la stack et rapports d'exploitation (administrateurs).",
            "is_private": True, "access_grants": []})
        if st != 200 or not canal:
            print("Creation du canal refusee : %s %s" % (st, canal), file=sys.stderr)
            return 1
        print("Canal « %s » cree (prive)" % NOM)
    st, hooks = api.call("GET", "/api/v1/channels/%s/webhooks" % canal["id"])
    hook = (hooks or [None])[0] if isinstance(hooks, list) else None
    if not hook:
        st, hook = api.call("POST", "/api/v1/channels/%s/webhooks/create" % canal["id"], {"name": "Stack"})
        if st != 200 or not hook:
            print("Creation du webhook refusee : %s %s" % (st, hook), file=sys.stderr)
            return 1
    chemin = "/api/v1/channels/webhooks/%s/%s" % (hook["id"], hook["token"])
    ecrire_env("CANAL_ADMIN_WEBHOOK", chemin)
    print("OK : canal « %s », webhook enregistre dans .env (CANAL_ADMIN_WEBHOOK)." % NOM)
    return 0


if __name__ == "__main__":
    sys.exit(main())
