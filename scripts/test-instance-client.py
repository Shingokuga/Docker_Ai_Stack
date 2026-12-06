#!/usr/bin/env python3
"""test-instance-client.py — INSTANCE_ROLE=client : aucun secret du proprietaire dans une instance client.

    python3 scripts/test-instance-client.py

Hors ligne (faux Open WebUI qui enregistre les appels de create-webui-tools.py). Verifie :
- sans LITELLM_INSTANCE_KEY, le deploiement refuse de continuer ;
- les outils d'administration (acces admin) ne sont pas installes, et supprimes s'ils existaient ;
- aucune valve envoyee ne contient un secret du proprietaire (cle maitre LiteLLM, S3, n8n, Portainer...) ;
- une valve qui contenait deja la cle maitre est videe ;
- en mode proprietaire, rien ne change (les outils d'administration sont installes).
"""
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _argv

with open(os.path.join(ROOT, "openwebui-tools", "manifest.json"), encoding="utf-8") as f:
    MANIFEST = json.load(f)
ADMIN = {t["id"] for t in MANIFEST["tools"] if t.get("acces") == "admin"}
SECRETS = {k: "SECRET-" + k for k in cwt.SECRETS_PROPRIETAIRE}


class FauxAPI:
    def __init__(self, base, token):
        self.appels = []
        FauxAPI.dernier = self

    def call(self, methode, chemin, corps=None):
        self.appels.append((methode, chemin, corps))
        if methode == "GET" and chemin in ("/api/v1/tools/", "/api/v1/functions/"):
            return 200, [{"id": "portainer_docker"}, {"id": "moderation_images"}]
        if methode == "GET" and chemin.endswith("/valves"):
            # une valve deja remplie avec la cle maitre (instance convertie)
            return 200, {"MODERATION_CLE": SECRETS["LITELLM_MASTER_KEY"]} if "moderation_images" in chemin else {}
        if methode == "POST" and chemin.endswith(("/create", "/update")) and isinstance(corps, dict) and "id" in corps:
            return 200, {"id": corps["id"]}
        if methode == "GET" and chemin.startswith("/api/v1/functions/id/"):
            return 200, {"is_active": True, "is_global": True}
        return 200, {}


def lancer(role, cle_instance):
    env = dict(SECRETS, WEBUI_ADMIN_EMAIL="a@b.c", WEBUI_ADMIN_PASSWORD="x", INSTANCE_ROLE=role,
               LITELLM_INSTANCE_KEY=cle_instance, BASE_DOMAIN="exemple.fr")
    lire = cwt.read_env
    cwt.read_env = lambda: _completer(lire, env)
    # tous les services requis par le manifeste sont "actifs"
    cwt.active_services = lambda: {s for t in MANIFEST["tools"] for s in t["requires"]}
    cwt.container_ip = lambda nom: "10.0.0.1"
    cwt.login = lambda *a: "jeton"
    cwt.WebUI = FauxAPI
    FauxAPI.dernier = None
    sortie = open(os.devnull, "w")
    vrai, vrai_err, sys.stdout, sys.stderr = sys.stdout, sys.stderr, sortie, sortie
    try:
        code = cwt.main()
    except SystemExit as e:
        code = e.code
    finally:
        sys.stdout, sys.stderr = vrai, vrai_err
        cwt.read_env = lire
    return code, (FauxAPI.dernier.appels if FauxAPI.dernier else [])


def _completer(lire, env):
    # read_env lit le vrai .env ; on part d'un env vide et on reapplique ses calculs sur notre env de test
    e = dict(env)
    e["INSTANCE_ROLE"] = (e.get("INSTANCE_ROLE") or "proprietaire").strip().lower()
    e["LITELLM_CLE_OI"] = e.get("LITELLM_INSTANCE_KEY") or ("" if e["INSTANCE_ROLE"] == "client" else e["LITELLM_MASTER_KEY"])
    e["INSTANCE_NOM"] = "test"
    e["URL_PUBLIQUE_OI"] = "https://chat-ai.exemple.fr"
    return e


def main():
    echecs = 0

    def t(nom, ok, detail=""):
        nonlocal echecs
        print(("OK  " if ok else "ECHEC ") + nom + (" : " + detail if detail and not ok else ""))
        echecs += 0 if ok else 1

    code, appels = lancer("client", "")
    t("client sans cle d'instance : refus", code == 1 and not any(m == "POST" for m, _, _ in appels))

    code, appels = lancer("client", "cle-instance-client")
    crees = {c["id"] for m, ch, c in appels if m == "POST" and isinstance(c, dict) and "content" in c}
    t("client : aucun outil d'administration installe", not (crees & ADMIN), ", ".join(sorted(crees & ADMIN)))
    t("client : outil d'administration existant supprime",
      any(m == "DELETE" and "portainer_docker" in ch for m, ch, _ in appels))
    valeurs = [v for m, ch, c in appels if m == "POST" and ch.endswith("/valves/update") for v in c.values()]
    fuites = [v for v in valeurs if isinstance(v, str) and any(s in v for s in SECRETS.values())]
    t("client : aucun secret du proprietaire dans les valves", not fuites, str(fuites[:3]))
    t("client : la cle d'instance est bien posee", "cle-instance-client" in valeurs)
    mod = [c for m, ch, c in appels if m == "POST" and ch == "/api/v1/functions/id/moderation_images/valves/update"]
    t("client : valve deja remplie avec la cle maitre videe ou remplacee",
      bool(mod) and mod[0].get("MODERATION_CLE") != SECRETS["LITELLM_MASTER_KEY"], str(mod[:1]))

    code, appels = lancer("proprietaire", "cle-instance")
    crees = {c["id"] for m, ch, c in appels if m == "POST" and isinstance(c, dict) and "content" in c}
    t("proprietaire : outils d'administration installes", ADMIN <= crees, ", ".join(sorted(ADMIN - crees)))

    print("Instance client : %s" % ("OK" if not echecs else "%d echec(s)" % echecs))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
