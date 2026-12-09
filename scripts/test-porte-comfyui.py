#!/usr/bin/env python3
"""test-porte-comfyui.py — la porte ComfyUI isole les clients (a lancer apres ./stack up, ComfyUI actif).

    python3 scripts/test-porte-comfyui.py

Cree deux cles jetables (A et B) dans data/comfyui-porte/cles.json, puis, depuis un conteneur du reseau partage :
- sans cle ou avec une mauvaise cle : 401 ; ComfyUI lui-meme n'est pas joignable ;
- /interrupt, /free, /userdata : refuses ; /system_stats ne montre ni RAM ni chemins ;
- A televerse une image (nom prefixe) : A la relit, B non, et B ne peut pas l'utiliser dans un travail ;
- B ne voit aucun travail des autres (/history), ne peut telecharger aucun fichier qui n'est pas a lui.
Les cles jetables sont retirees a la fin. Code 1 en cas de fuite.
"""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cl", os.path.join(ROOT, "scripts", "client.py"))
cl = importlib.util.module_from_spec(spec)
_a, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cl)
sys.argv = _a

SONDE = r'''
import json, os, socket, urllib.request
B = "http://comfyui-porte:8188"
A, K = os.environ["KA"], os.environ["KB"]
ko = []
def req(path, key, data=None, h=None, m=None):
    hh = {"Authorization": "Bearer " + key} if key else {}
    hh.update(h or {})
    r = urllib.request.Request(B + path, data, hh, method=m)
    try:
        with urllib.request.urlopen(r, timeout=15) as f: return f.status, f.read()
    except urllib.error.HTTPError as e: return e.code, e.read()
    except Exception as e: return 0, str(e).encode()
def verifie(nom, ok):
    print(("OK  " if ok else "ECHEC ") + nom)
    if not ok: ko.append(nom)
verifie("sans cle : 401", req("/history", "")[0] == 401)
verifie("mauvaise cle : 401", req("/history", "porte-mauvaise-0123456789abc")[0] == 401)
try:
    socket.gethostbyname("comfyui"); verifie("ComfyUI n'est pas resolu sur partage_net", False)
except OSError:
    verifie("ComfyUI n'est pas resolu sur partage_net", True)
verifie("/interrupt refuse", req("/interrupt", A, b"{}", {"Content-Type": "application/json"}, "POST")[0] == 403)
verifie("/free refuse", req("/free", A, b"{}", {"Content-Type": "application/json"}, "POST")[0] == 403)
verifie("/userdata refuse", req("/userdata?dir=workflows", A)[0] == 403)
s, b = req("/system_stats", A)
verifie("/system_stats sans RAM ni chemins", s == 200 and b"\"ram_total\"" not in b and b"argv" not in b)
bd = "xxB"
png = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cfc0f01f0005000201a5f645400000000049454e44ae426082")
corps = ("--%s\r\nContent-Disposition: form-data; name=\"image\"; filename=\"t.png\"\r\nContent-Type: image/png\r\n\r\n" % bd).encode() + png + \
        ("\r\n--%s\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\ninput\r\n--%s--\r\n" % (bd, bd)).encode()
s, b = req("/upload/image", A, corps, {"Content-Type": "multipart/form-data; boundary=" + bd})
nom = json.loads(b)["name"] if s == 200 else ""
verifie("A televerse : nom prefixe", s == 200 and nom.startswith("c-"))
verifie("A relit son fichier", req("/view?filename=%s&type=input" % nom, A)[0] == 200)
verifie("B ne relit pas le fichier de A", req("/view?filename=%s&type=input" % nom, K)[0] == 404)
wf = json.dumps({"prompt": {"1": {"class_type": "LoadImage", "inputs": {"image": nom}}}, "client_id": "abcdefgh-1234"}).encode()
verifie("B ne peut pas utiliser le fichier de A", req("/prompt", K, wf, {"Content-Type": "application/json"})[0] == 403)
verifie("B ne voit aucun travail (historique vide)", json.loads(req("/history", K)[1] or b"{}") == {})
verifie("B ne telecharge pas un fichier qui n'est pas a lui", req("/view?filename=MiniMax-H3-Image_00001_.png&type=output", K)[0] == 404)
verifie("traversee de dossier refusee", req("/view?filename=../../etc/passwd&type=output", A)[0] == 400)
print("RESULTAT", "FUITE" if ko else "OK")
raise SystemExit(1 if ko else 0)
'''


def main():
    ka, kb = "porte-test-a-" + os.urandom(8).hex(), "porte-test-b-" + os.urandom(8).hex()
    cl.porte_cles(lambda c, h: c.update({h(ka): "test-a", h(kb): "test-b"}))
    try:
        reseau = cl.cwt.read_env().get("RESEAU_PARTAGE") or "ustack_partage_net"
        r = subprocess.run(["docker", "run", "--rm", "--network", reseau, "-e", "KA=" + ka, "-e", "KB=" + kb, "--entrypoint", "python3",
                            "python:3.12-slim", "-c", SONDE], capture_output=True, text=True)
        print(r.stdout + r.stderr)
        return r.returncode
    finally:
        cl.porte_cles(lambda c, h: [c.pop(k) for k in [k for k, v in c.items() if v in ("test-a", "test-b")]])


if __name__ == "__main__":
    sys.exit(main())
