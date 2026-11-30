#!/usr/bin/env python3
"""Test du prompt des agents : une base de connaissances non rattachee ne doit pas
laisser le prompt ordonner a l agent d y chercher.

Verifie :
- base rattachee -> le prompt est inchange
- base declaree mais non rattachee -> le prompt dit explicitement qu elle est indisponible

Usage : python3 scripts/test-agents-prompt.py
"""

import importlib.util
import os
import sys
import tempfile

ICI = os.path.dirname(os.path.abspath(__file__))


def charger():
    spec = importlib.util.spec_from_file_location(
        "cwa", os.path.join(ICI, "create-webui-agents.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FauxAPI:
    """Capture le systeme envoye a Open WebUI."""

    def __init__(self):
        self.prompts = []

    def call(self, meth, chemin, corps=None, **kwargs):
        if meth == "GET":
            return 200, {"id": "agent-test"}
        if isinstance(corps, dict) and "params" in corps:
            self.prompts.append(corps["params"]["system"])
        return 200, {"id": "agent-test"}


def main():
    mod = charger()
    kb_defs = {"video-remotion": {"id": "video-remotion",
                               "name": "Video · Remotion",
                               "description": "d"}}
    agent = {"id": "vd", "name": "VD", "base_model": "chat",
             "prompt": "prompt.md", "description": "d",
             "knowledge": ["video-remotion"], "tools": [],
             "tags": [], "suggestions": []}
    tmp = tempfile.mkdtemp()
    base = "Cherche dans « Video · Remotion » les details d API."
    with open(os.path.join(tmp, "prompt.md"), "w", encoding="utf-8") as f:
        f.write(base)

    api = FauxAPI()
    mod.sync_agent(api, agent, tmp, {"video-remotion": "kb1"}, kb_defs, [], set())
    mod.sync_agent(api, agent, tmp, {}, kb_defs, [], set())

    echecs = 0
    if len(api.prompts) != 2:
        print("ECHEC : 2 prompts attendus, %d recu(s)" % len(api.prompts))
        return 1
    if api.prompts[0].strip() != base:
        print("ECHEC : le prompt a ete modifie alors que la base est rattachee")
        echecs += 1
    else:
        print("OK  base rattachee : prompt inchange")
    if "indisponibles" not in api.prompts[1]:
        print("ECHEC : le prompt ne signale pas la base non rattachee")
        echecs += 1
    elif "Video · Remotion" not in api.prompts[1]:
        print("ECHEC : le prompt ne nomme pas la base indisponible")
        echecs += 1
    else:
        print("OK  base non rattachee : le prompt la signale")
    if echecs:
        print("%d verification(s) en echec" % echecs)
        return 1
    print("Test du prompt des agents : OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
