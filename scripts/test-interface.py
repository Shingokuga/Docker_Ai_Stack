#!/usr/bin/env python3
"""test-interface.py — non-regression de openwebui-ui/loader.js dans un vrai navigateur.

    ./stack test-interface

Le loader depend de la structure de la page d'Open WebUI (#input-menu-button, div.self-end, detail des appels
d'outils) et intercepte fetch : une mise a jour d'Open WebUI peut casser les boutons sans aucune erreur visible.
Ce test lance Chromium sans ecran (image Playwright, IMG_PLAYWRIGHT dans versions.env, telechargee au premier
lancement, ~2 Go) sur le reseau de la stack, connecte le compte administrateur et verifie : loader charge,
boutons poses et visibles, menu Image, raccourci Alt+Maj+W, filter_ids ajoutes a l'envoi (requete interceptee :
rien n'est genere), entrees d'outils lisibles. Code de sortie 0 si tout passe.
"""
import importlib.util
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _argv


def image():
    with open(os.path.join(ROOT, "versions.env")) as f:
        for ligne in f:
            if ligne.startswith("IMG_PLAYWRIGHT="):
                return ligne.split("=", 1)[1].strip()
    raise SystemExit("IMG_PLAYWRIGHT absent de versions.env")


def main():
    env = cwt.read_env()
    base = "http://%s:8080" % cwt.container_ip("open-webui")
    jwt = cwt.login(base, env["WEBUI_ADMIN_EMAIL"], env["WEBUI_ADMIN_PASSWORD"])
    cid = cwt.compose("ps", "-q", "open-webui").stdout.split()[0]
    reseaux = subprocess.run(["docker", "inspect", "-f", "{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}", cid],
                             capture_output=True, text=True).stdout.split()
    reseau = next((r for r in reseaux if r.endswith("ai_net")), reseaux[0])
    img = image()
    if subprocess.run(["docker", "image", "inspect", img], capture_output=True).returncode != 0:
        print("Telechargement de %s (une fois)..." % img)
        subprocess.run(["docker", "pull", "-q", img], check=True)
    # Sans GPU (VM de test) : pas de ComfyUI, donc pas de bouton Image ; ses controles sont ignores, pas en echec
    sans_image = "1" if env.get("NO_GPU") == "1" else ""
    p = subprocess.run(["docker", "run", "--rm", "--network", reseau, "-e", "URL_OI=http://open-webui:8080", "-e", "JWT",
                        "-e", "SANS_IMAGE=" + sans_image,
                        "-v", os.path.join(ROOT, "scripts", "test-interface.mjs") + ":/test.mjs:ro", img, "node", "/test.mjs"],
                       env=dict(os.environ, JWT=jwt), capture_output=True, text=True, timeout=300)
    controles = []
    for ligne in p.stdout.splitlines():
        if ligne.startswith("{"):
            controles.append(json.loads(ligne))
    if not controles or "FIN" not in p.stdout:
        print("Echec du navigateur : " + (p.stderr or p.stdout)[-800:], file=sys.stderr)
        return 1
    for c in controles:
        print("%s  %s%s" % ("OK " if c["ok"] else "ECHEC", c["nom"], (" : " + c["detail"]) if c["detail"] else ""))
    ko = [c for c in controles if not c["ok"]]
    print("Interface (loader.js) : %d/%d controles reussis" % (len(controles) - len(ko), len(controles)))
    return 1 if ko else 0


if __name__ == "__main__":
    sys.exit(main())
