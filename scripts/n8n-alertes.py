#!/usr/bin/env python3
"""n8n-alertes.py — cree (ou met a jour) le workflow n8n « Alertes de la stack » : webhook -> Telegram.

    ./stack alertes-n8n

Le webhook POST /webhook/ustack-alertes recoit les alertes de scripts/surveillance.py (champ « texte »)
et les envoie sur Telegram. A FAIRE UNE FOIS dans n8n (automatisation.<domaine>) :
  1. ouvrir le workflow « Alertes de la stack » ; noeud Telegram : choisir/creer l'identifiant
     (jeton du bot donne par @BotFather) et remplacer TON_CHAT_ID par l'identifiant de la conversation ;
  2. activer le workflow (interrupteur en haut a droite) ;
  3. ./stack surveillance --test : le message doit arriver sur Telegram.
Idempotent : relancer ne touche pas a l'identifiant ni au chat ID deja renseignes.
"""
import importlib.util
import json
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _argv

NOM = "Alertes de la stack"


def appel(base, cle, methode, chemin, corps=None):
    req = urllib.request.Request(base + chemin, method=methode, data=json.dumps(corps).encode() if corps is not None else None,
                                 headers={"X-N8N-API-KEY": cle, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:300]


def main():
    env = cwt.read_env()
    ip = cwt.container_ip("n8n")
    if not ip or not env.get("N8N_API_KEY"):
        print("n8n arrete ou N8N_API_KEY absente.", file=sys.stderr)
        return 1
    base, cle = "http://%s:5678/api/v1" % ip, env["N8N_API_KEY"]
    st, lst = appel(base, cle, "GET", "/workflows?limit=250")
    existant = next((w for w in (lst.get("data") if isinstance(lst, dict) else []) if w["name"] == NOM), None)

    telegram = {"id": "telegram", "name": "Telegram", "type": "n8n-nodes-base.telegram", "typeVersion": 1.2,
                "position": [460, 0],
                "parameters": {"chatId": "TON_CHAT_ID", "text": "={{ $json.body.texte }}",
                               "additionalFields": {"appendAttribution": False}}}
    if existant:  # garder l'identifiant et le chat ID deja renseignes
        st, wf = appel(base, cle, "GET", "/workflows/" + existant["id"])
        ancien = next((n for n in wf.get("nodes", []) if n.get("type") == "n8n-nodes-base.telegram"), None)
        if ancien:
            telegram["parameters"]["chatId"] = ancien.get("parameters", {}).get("chatId", "TON_CHAT_ID")
            if ancien.get("credentials"):
                telegram["credentials"] = ancien["credentials"]
    corps = {
        "name": NOM,
        "nodes": [
            {"id": "webhook", "name": "Alerte recue", "type": "n8n-nodes-base.webhook", "typeVersion": 2,
             "position": [0, 0], "webhookId": "ustack-alertes",
             "parameters": {"httpMethod": "POST", "path": "ustack-alertes", "responseMode": "onReceived", "options": {}}},
            telegram,
        ],
        "connections": {"Alerte recue": {"main": [[{"node": "Telegram", "type": "main", "index": 0}]]}},
        "settings": {"executionOrder": "v1"},
    }
    if existant:
        st, rep = appel(base, cle, "PUT", "/workflows/" + existant["id"], corps)
        wid = existant["id"]
    else:
        st, rep = appel(base, cle, "POST", "/workflows", corps)
        wid = rep.get("id") if isinstance(rep, dict) else None
    if st not in (200, 201):
        print("Ecriture du workflow refusee : %s %s" % (st, rep), file=sys.stderr)
        return 1
    print("Workflow « %s » %s (id %s)" % (NOM, "mis a jour" if existant else "cree", wid))
    if telegram.get("credentials") and telegram["parameters"]["chatId"] != "TON_CHAT_ID":
        st, rep = appel(base, cle, "POST", "/workflows/%s/activate" % wid)
        print("Activation : " + ("OK" if st == 200 else "%s %s" % (st, rep)))
    else:
        print("A faire dans n8n : identifiant Telegram + chat ID dans le noeud Telegram, puis activer le workflow."
              "\nEnsuite : ./stack surveillance --test")
    return 0


if __name__ == "__main__":
    sys.exit(main())
