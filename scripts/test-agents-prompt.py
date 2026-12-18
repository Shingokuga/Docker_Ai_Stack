#!/usr/bin/env python3
"""Test des agents (sans Open WebUI, avec un faux client) :
- une base de connaissances non rattachee ne doit pas laisser le prompt ordonner a l agent d y chercher ;
- le modele de base d'un agent doit etre lisible par ses lecteurs (sinon « Model not found » pour les comptes non admin) ;
- les droits de l'agent suivent « acces » (groupe des non-admins, ou administrateurs seulement).

Verifie :
- base rattachee -> le prompt est inchange
- base declaree mais non rattachee -> le prompt dit explicitement qu elle est indisponible
- modele de base sans droit -> mis a jour avec la lecture ouverte, sans perdre ses autres droits
- modele de base absent -> cree avec la lecture ouverte ; deja ouvert -> aucun appel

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
    """Capture le systeme envoye a Open WebUI, et les appels d'ecriture. `modeles` : {id: modele} pour les
    lectures de /api/v1/models/model?id=... (sinon, reponse generique : l'agent n'existe pas encore)."""

    def __init__(self, modeles=None):
        self.prompts = []
        self.ecritures = []
        self.modeles = modeles

    def call(self, meth, chemin, corps=None, **kwargs):
        if meth == "GET":
            if self.modeles is not None and chemin.startswith("/api/v1/models/model?id="):
                m = self.modeles.get(chemin.split("=", 1)[1])
                return (200, m) if m else (404, {"detail": "absent"})
            return 200, {"id": "agent-test"}
        self.ecritures.append((chemin, corps))
        if isinstance(corps, dict) and "system" in (corps.get("params") or {}):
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
    # --- outil_skills false : outil skills d'Open WebUI retire (pas de liste cachee list_available_skills)
    def builtin(extra):
        api = FauxAPI()
        mod.sync_agent(api, dict(agent, knowledge=[], **extra), tmp, {}, kb_defs, [], set())
        corps = [c for ch, c in api.ecritures if ch.endswith(("/update", "/create")) and c.get("params")]
        return (corps[0]["meta"].get("builtinTools") if corps else "aucun envoi")

    # tools et models coupes pour tous les agents (aucun agent ne cree d'outil ni ne modifie un modele)
    partout = {"subagents": False, "tools": False, "models": False}
    if builtin({"outil_skills": False}) == dict(partout, skills=False) and builtin({}) == partout:
        print("OK  outil_skills false : builtinTools.skills a false, et seulement pour cet agent ; delegate_task, tools et models retires partout")
    else:
        print("ECHEC : outil_skills mal applique : %r / %r" % (builtin({"outil_skills": False}), builtin({})))
        echecs += 1
    # --- modele de base lisible par les lecteurs de l'agent (route access/update : la mise a jour ignore les droits)
    ouvert = [{"principal_type": "user", "principal_id": "*", "permission": "read"}]
    groupe = [{"principal_type": "group", "principal_id": "g-users", "permission": "read"}]
    autre = {"principal_type": "group", "principal_id": "g1", "permission": "write", "id": "x"}
    cles = lambda gs: {(x["principal_type"], x["principal_id"], x["permission"]) for x in gs}  # noqa: E731

    def maj(modeles, grants):
        api = FauxAPI(modeles)
        mod.ouvrir_modele_de_base(api, "chat", grants)
        return api.ecritures

    e = maj({"chat": {"id": "chat", "name": "Chat", "meta": {"hidden": True}, "params": {}, "is_active": True,
                      "access_grants": [autre]}}, groupe)
    if len(e) == 1 and e[0][0] == "/api/v1/models/model/access/update" \
            and cles(e[0][1]["access_grants"]) == {("group", "g-users", "read"), ("group", "g1", "write")}:
        print("OK  modele de base sans droit : lecture du groupe ajoutee par access/update, autres droits conserves")
    else:
        print("ECHEC : modele de base sans droit mal mis a jour : %r" % (e,))
        echecs += 1

    e = maj({}, ouvert)
    if e and e[0][0].endswith("/create") and e[0][1]["access_grants"] == ouvert and e[0][1]["meta"] == {"hidden": True}:
        print("OK  modele de base absent : cree, lecture ouverte, masque du selecteur")
    else:
        print("ECHEC : modele de base absent mal cree : %r" % (e,))
        echecs += 1

    e = maj({"chat": {"id": "chat", "name": "Chat", "meta": {}, "params": {}, "is_active": True, "access_grants": ouvert + groupe}}, groupe)
    if not e:
        print("OK  modele de base deja ouvert : aucun appel")
    else:
        print("ECHEC : modele de base deja ouvert modifie quand meme : %r" % (e,))
        echecs += 1

    if maj({}, []):
        print("ECHEC : agent reserve aux admins : le modele de base ne doit pas etre touche")
        echecs += 1
    else:
        print("OK  agent reserve aux admins : modele de base non touche")

    # --- droits de l'agent : groupe, admin seulement, ou tous si pas de groupe ; poses par access/update
    def droits(extra, gid):
        api = FauxAPI()
        mod.sync_agent(api, dict(agent, knowledge=[], **extra), tmp, {}, kb_defs, [], set(), gid)
        return [c["access_grants"] for ch, c in api.ecritures if ch == "/api/v1/models/model/access/update" and c.get("id") == "vd"]

    if droits({}, "g-users") == [groupe] and droits({"acces": "admin"}, "g-users") == [[]] and droits({}, None) == [ouvert]:
        print("OK  droits de l'agent : groupe / administrateurs seulement / tous sans groupe, poses par access/update")
    else:
        print("ECHEC : droits de l'agent : %r / %r / %r" % (droits({}, "g-users"), droits({"acces": "admin"}, "g-users"), droits({}, None)))
        echecs += 1

    # --- pieds communs : Fileshed (fonctions + passage de fichiers) et astuce de recherche web
    def prompt_avec(outils, texte):
        with open(os.path.join(tmp, "p2.md"), "w", encoding="utf-8") as f:
            f.write(texte)
        return mod.lire_prompt(dict(agent, prompt="p2.md", knowledge=[], tools=outils), tmp)

    sans = prompt_avec([], "Agent nu.")
    nu = prompt_avec(["fileshed", "searxng_search"], "Agent nu.")
    deja = prompt_avec([["x", "fileshed"], "searxng_search"], "`shed_import` ... `lire_page_web` ...")
    attendu = [
        (sans == "Agent nu.", "sans outil : prompt inchange"),
        ("shed_import(" in nu and "Passer un fichier à un autre agent" in nu, "fileshed : fonctions shed_* + regle de passage de fichiers"),
        ("lite.duckduckgo.com/lite/?q=" in nu and "- `lire_page_web(url, question)`" in nu, "recherche web : astuce + declaration de lire_page_web"),
        ("shed_import(" not in deja and "Passer un fichier à un autre agent" in deja, "fileshed deja decrit : seule la regle de passage est ajoutee"),
        ("- `lire_page_web(url, question)`" not in deja and "lite.duckduckgo.com" in deja, "lire_page_web deja decrit : pas de declaration en double"),
    ]
    for bon, nom in attendu:
        print(("OK  " if bon else "ECHEC : ") + nom)
        echecs += 0 if bon else 1

    if echecs:
        print("%d verification(s) en echec" % echecs)
        return 1
    print("Test du prompt des agents : OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
