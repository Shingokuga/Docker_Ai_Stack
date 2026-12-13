#!/usr/bin/env python3
"""test-sub-agent-machine-id.py — verrou anti-régression du repli machine_id dans
openwebui-tools/sub_agent.py (resolve_terminal_id_from_request_and_metadata).

Open WebUI 0.14 écrit metadata['machine_id'] (et non plus terminal_id) ; le sous-agent doit
résoudre la machine depuis machine_id tout en gardant terminal_id prioritaire. Sans ce repli,
les sous-agents ne chargent plus les outils machine et ne voient pas le dépôt.

Usage : python3 scripts/test-sub-agent-machine-id.py   (0 = OK, 1 = échec)
"""
import ast
import asyncio
import json
import os
import sys
import typing

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "openwebui-tools", "sub_agent.py")


def _load_resolver():
    tree = ast.parse(open(SRC, encoding="utf-8").read())
    fn = next((n for n in tree.body
               if isinstance(n, ast.AsyncFunctionDef) and n.name == "resolve_terminal_id_from_request_and_metadata"), None)
    if fn is None:
        raise SystemExit("❌ fonction resolve_terminal_id_from_request_and_metadata introuvable")
    mod = ast.Module(body=[fn], type_ignores=[])
    ns = {"json": json, "Any": object, "Optional": typing.Optional, "Request": object}
    exec(compile(ast.fix_missing_locations(mod), "<test>", "exec"), ns)
    return ns["resolve_terminal_id_from_request_and_metadata"]


class _Req:
    def __init__(self, body):
        self._b = body

    async def body(self):
        return json.dumps(self._b) if self._b is not None else None


async def _main():
    resolve = _load_resolver()
    cas = [
        ("metadata machine_id", await resolve(request=None, metadata={"machine_id": "open-terminal"}), "open-terminal"),
        ("terminal_id prioritaire sur machine_id", await resolve(request=None, metadata={"terminal_id": "legacy", "machine_id": "m"}), "legacy"),
        ("body machine_id", await resolve(request=_Req({"machine_id": "m-body"}), metadata={}), "m-body"),
        ("nested metadata machine_id", await resolve(request=_Req({"metadata": {"machine_id": "m-nest"}}), metadata={}), "m-nest"),
        ("body terminal_id > metadata machine_id", await resolve(request=_Req({"terminal_id": "t1"}), metadata={"machine_id": "m1"}), "t1"),
        ("rien -> vide", await resolve(request=None, metadata={}), ""),
    ]
    echecs = 0
    for nom, obtenu, attendu in cas:
        ok = obtenu == attendu
        print(("✅ " if ok else "❌ ") + "%-38s -> %r (attendu %r)" % (nom, obtenu, attendu))
        if not ok:
            echecs += 1
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
