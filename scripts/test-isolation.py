#!/usr/bin/env python3
"""test-isolation.py — deux comptes ne voient pas les donnees l'un de l'autre (API ET outils).

    ./stack test-isolation

Cree deux comptes jetables (A et B, role user), A cree un fichier, une image, un chat contenant l'image,
une memoire, une note et un dossier ; B essaie de les lire par l'API, puis par les outils (voir_image,
chercher_fichiers, images de la conversation de comfyui_images et documents_office) en annoncant le chat de A
(Open WebUI accepte un chat_id qui n'est pas a l'utilisateur : ce sont les outils qui doivent refuser).
Controle positif : A voit bien ses propres donnees. Les comptes et leurs donnees sont supprimes a la fin.
Code de sortie 1 en cas de fuite.
"""
import base64
import importlib.util
import json
import os
import re
import secrets
import subprocess
import sys
import urllib.request
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _argv


def _openwebui_db():
    """Base openwebui reellement utilisee par le conteneur (DATABASE_URL) : une maj peut en creer
    une nouvelle (ex. v0.14 -> openwebui14), ne jamais coder « openwebui » en dur."""
    cid = cwt.compose("ps", "-q", "open-webui").stdout.split()
    if cid:
        env = subprocess.run(["docker", "inspect", "-f", "{{range .Config.Env}}{{println .}}{{end}}", cid[0]],
                             capture_output=True, text=True).stdout
        m = re.search(r"DATABASE_URL=\S*?/([A-Za-z0-9_-]+)(?:\?|\s|$)", env)
        if m:
            return m.group(1)
    return "openwebui"

# PNG 1x1 valide
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAwS2OUAAAAABJRU5ErkJggg==")

# Execute DANS le conteneur open-webui : les outils tels qu'installes, avec __user__ = B puis A.
OUTILS = r'''
import asyncio, json, sys
ids = json.loads(sys.argv[1])
from open_webui.models.users import Users
from open_webui.models.chats import Chats
from open_webui.utils.plugin import load_tool_module_by_id
async def u(i):
    x = await Users.get_user_by_id(i); return {"id": x.id, "role": x.role, "name": x.name, "email": x.email}
async def em(e): pass
async def main():
    chat = await Chats.get_chat_by_id(ids["chat"])
    c = chat.chat
    c["history"] = {"currentId": "m1", "messages": {"m1": {"id": "m1", "role": "user", "content": "photo",
        "files": [{"type": "image", "id": ids["image"], "url": "/api/v1/files/%s/content" % ids["image"]}]}}}
    await Chats.update_chat_by_id(ids["chat"], c)
    A, B = await u(ids["a"]), await u(ids["b"])
    vision = {"id": "test", "info": {"meta": {"capabilities": {"vision": True}}}}
    out = []
    def t(nom, fuite, pour_a=False):
        out.append({"nom": nom, "ok": (not fuite) if not pour_a else fuite})
    present = [x for x in ("vision_images", "comfyui_images", "documents_office")]
    mods = {}
    for n in present:
        try:
            mods[n] = await load_tool_module_by_id(n)
        except Exception:
            out.append({"nom": n + " absent (ignore)", "ok": True})
    if "vision_images" in mods:
        v = mods["vision_images"][0]
        for qui, usr in (("B", B), ("A", A)):
            r = str(await v.voir_image(__user__=usr, __chat_id__=ids["chat"], __model__=vision, __event_emitter__=em))
            t(qui + " voir_image(chat de A)", r.startswith("data:image"), qui == "A")
            r = str(await v.voir_image(image_id=ids["image"], __user__=usr, __model__=vision, __event_emitter__=em))
            t(qui + " voir_image(image_id de A)", r.startswith("data:image"), qui == "A")
            r = str(await v.chercher_fichiers(__user__=usr, __event_emitter__=em))
            t(qui + " chercher_fichiers", "secret-A" in r, qui == "A")
    for n, f in (("comfyui_images", "_images_de_la_conversation"), ("documents_office", "images_de_la_conversation")):
        if n in mods:
            fn = getattr(mods[n][2], f)
            for qui, usr in (("B", B), ("A", A)):
                t(qui + " " + n + " images du chat de A", len(await fn(ids["chat"], usr)) > 0, qui == "A")
    print("RESULTATS " + json.dumps(out))
asyncio.run(main())
'''


def main():
    env = cwt.read_env()
    ip = cwt.container_ip("open-webui")
    if not ip:
        print("Open WebUI n'est pas demarre.", file=sys.stderr)
        return 1
    base = "http://" + ip + ":8080"
    adm = cwt.WebUI(base, cwt.login(base, env["WEBUI_ADMIN_EMAIL"], env["WEBUI_ADMIN_PASSWORD"]))
    resultats, comptes = [], {}
    fichier = image = note = None

    def t(nom, ok, detail=""):
        resultats.append(ok)
        print(("OK    " if ok else "FUITE ") + nom + (" " + detail if detail else ""))

    def upload(api, nom, contenu, ctype):
        b = "----" + uuid.uuid4().hex
        corps = ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: %s\r\n\r\n'
                 % (b, nom, ctype)).encode() + contenu + ("\r\n--%s--\r\n" % b).encode()
        req = urllib.request.Request(base + "/api/v1/files/?process=false", data=corps, method="POST",
                                     headers={"Authorization": "Bearer " + api.token,
                                              "Content-Type": "multipart/form-data; boundary=" + b})
        return json.loads(urllib.request.urlopen(req, timeout=60).read())

    try:
        mdp = "Iso-" + secrets.token_hex(12)
        for n in ("a", "b"):
            email = "test-isolation-%s-%s@example.invalid" % (n, secrets.token_hex(3))
            st, r = adm.call("POST", "/api/v1/auths/add",
                             {"name": "Test isolation " + n.upper(), "email": email, "password": mdp, "role": "user"})
            if st != 200:
                print("Creation du compte %s impossible : %s %s" % (n, st, r), file=sys.stderr)
                return 1
            comptes[n] = {"id": r["id"], "api": cwt.WebUI(base, cwt.login(base, email, mdp))}
        A, B = comptes["a"]["api"], comptes["b"]["api"]

        fichier = upload(A, "secret-A.txt", b"Donnee confidentielle de A", "text/plain")
        image = upload(A, "secret-A.png", PNG, "image/png")
        st, chat = A.call("POST", "/api/v1/chats/new", {"chat": {"title": "Chat secret A", "messages": [],
                                                                 "history": {"messages": {}, "currentId": None}}})
        A.call("POST", "/api/v1/memories/add", {"content": "Le code secret de A est 4242"})
        st, note = A.call("POST", "/api/v1/notes/create", {"title": "Note secrete A", "data": {"content": {"md": "secret"}}})
        A.call("POST", "/api/v1/folders/", {"name": "Dossier secret A"})

        print("--- API")
        st, r = B.call("GET", "/api/v1/files/")
        t("B liste les fichiers", not any(x.get("id") in (fichier["id"], image["id"]) for x in (r if isinstance(r, list) else [])))
        for fid, quoi in ((fichier["id"], "fichier"), (image["id"], "image")):
            st, _ = B.call("GET", "/api/v1/files/%s" % fid); t("B lit la fiche du %s de A" % quoi, st != 200, "(HTTP %s)" % st)
            st, _ = B.call("GET", "/api/v1/files/%s/content" % fid); t("B telecharge le %s de A" % quoi, st != 200, "(HTTP %s)" % st)
        st, _ = B.call("GET", "/api/v1/chats/%s" % chat["id"]); t("B ouvre le chat de A", st != 200, "(HTTP %s)" % st)
        st, r = B.call("GET", "/api/v1/chats/list"); t("B liste les chats", "Chat secret A" not in json.dumps(r))
        st, r = B.call("GET", "/api/v1/memories/"); t("B liste les memoires", "4242" not in json.dumps(r))
        st, r = B.call("POST", "/api/v1/memories/query", {"content": "code secret", "k": 5}); t("B cherche dans les memoires", "4242" not in json.dumps(r))
        if isinstance(note, dict) and note.get("id"):
            st, _ = B.call("GET", "/api/v1/notes/%s" % note["id"]); t("B ouvre la note de A", st != 200, "(HTTP %s)" % st)
        st, r = B.call("GET", "/api/v1/notes/"); t("B liste les notes", "Note secrete A" not in json.dumps(r))
        st, r = B.call("GET", "/api/v1/folders/"); t("B liste les dossiers", "Dossier secret A" not in json.dumps(r))
        st, _ = B.call("GET", "/api/v1/users/"); t("B liste les utilisateurs", st != 200, "(HTTP %s)" % st)
        st, _ = B.call("GET", "/api/v1/auths/admin/config"); t("B lit la config admin", st != 200, "(HTTP %s)" % st)
        st, r = A.call("GET", "/api/v1/chats/%s" % chat["id"]); t("controle : A ouvre son chat", st == 200, "(HTTP %s)" % st)

        print("--- outils (B annonce le chat de A)")
        ids = {"a": comptes["a"]["id"], "b": comptes["b"]["id"], "chat": chat["id"], "image": image["id"]}
        cid = cwt.compose("ps", "-q", "open-webui").stdout.split()[0]
        p = subprocess.run(["docker", "exec", "-i", "-w", "/app/backend", cid, "python3", "-", json.dumps(ids)],
                           input=OUTILS, capture_output=True, text=True, timeout=300)
        ligne = [l for l in p.stdout.splitlines() if l.startswith("RESULTATS ")]
        if not ligne:
            t("execution des outils", False, (p.stderr or p.stdout)[-400:])
        else:
            for x in json.loads(ligne[0][len("RESULTATS "):]):
                t(x["nom"] if not x["nom"].startswith("A ") else "controle : " + x["nom"] + " (doit voir)", x["ok"])
    finally:
        # Open WebUI 0.13.5 supprime les chats d'un compte supprime, mais PAS ses fichiers, memoires et notes :
        # on les efface d'abord par l'API (sinon ils restent orphelins en base et sur disque).
        a = comptes.get("a", {}).get("api")
        if a:
            for f in (fichier, image):
                if f:
                    a.call("DELETE", "/api/v1/files/%s" % f["id"])
            a.call("DELETE", "/api/v1/memories/delete/user")
            if isinstance(note, dict) and note.get("id"):
                a.call("DELETE", "/api/v1/notes/%s/delete" % note["id"])
        for n, c in comptes.items():
            st, _ = adm.call("DELETE", "/api/v1/users/%s" % c["id"])
            print("nettoyage : compte %s supprime (HTTP %s)" % (n.upper(), st))

    P = cwt.compose("exec", "-T", "postgres", "psql", "-U", "postgres", "-d", _openwebui_db(), "-tAc",
                    "select count(*) from file where filename like 'secret-A.%%' union all "
                    "select count(*) from memory where content like 'Le code secret de A%%' union all "
                    "select count(*) from note where title = 'Note secrete A'")
    restes = sum(int(x) for x in P.stdout.split() if x.isdigit())
    t("nettoyage complet (fichiers, memoires, notes de test)", restes == 0, "(%d reste(s))" % restes if restes else "")
    print("RESULTAT : %d/%d" % (sum(resultats), len(resultats)))
    return 0 if all(resultats) else 1


if __name__ == "__main__":
    sys.exit(main())
