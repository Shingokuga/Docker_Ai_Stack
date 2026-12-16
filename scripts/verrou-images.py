#!/usr/bin/env python3
"""verrou-images.py — genere compose-images.lock : service -> image@empreinte, SANS aucun secret.

    python3 scripts/verrou-images.py              regenere compose-images.lock (apres un changement de versions.env)
    python3 scripts/verrou-images.py --verifier   code 1 si le verrou n'est plus a jour ou si une image de registre
                                                  n'a pas d'empreinte (a lancer avant de livrer une release)

Ne lit de « docker compose config » (tous profils) QUE le champ image de chaque service : la config resolue contient
les secrets de .env, elle n'est jamais ecrite ni affichee. Chaque valeur est controlee (forme d'une reference d'image)
avant ecriture : une valeur inattendue arrete tout.
Images construites localement (build:) : pas d'empreinte de registre possible, listees a part (« build-local »).
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERROU = os.path.join(ROOT, "compose-images.lock")
REF = re.compile(r"^[a-z0-9][a-z0-9._/:-]*(@sha256:[0-9a-f]{64})?$")
EMPREINTE = re.compile(r"@sha256:[0-9a-f]{64}$")
ENTETE = """# compose-images.lock — images de TOUS les services (tous profils) : service -> image@empreinte.
# Genere par scripts/verrou-images.py depuis docker-compose.yml + versions.env. NE PAS editer a la main.
# Aucun secret : seul le champ « image » de chaque service est extrait de la config resolue.
# registre    = image de registre figee par empreinte (ce qui a ete teste = ce qui tourne)
# build-local = image construite sur la machine (Dockerfile du depot) : pas d'empreinte de registre
# SANS-EMPREINTE = image de registre non figee (a corriger : versions.env ou docker-compose.yml)
"""


def lignes():
    # .env d'abord (variables obligatoires de la config), versions.env EN DERNIER : il gagne toujours, meme si un
    # .env local redefinit des IMG_* (le verrou decrit la release, pas une machine).
    env_files = []
    if os.path.exists(os.path.join(ROOT, ".env")):
        env_files += ["--env-file", ".env"]
    env_files += ["--env-file", "versions.env"]
    r = subprocess.run(["docker", "compose", *env_files, "--profile", "*", "config", "--format", "json"],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        # message d'erreur seul (premiere ligne) : jamais la config
        sys.exit("docker compose config en echec : %s" % (r.stderr.strip().splitlines() or ["?"])[0][:200])
    services = json.loads(r.stdout).get("services", {})
    sortie = []
    for nom in sorted(services):
        image = services[nom].get("image") or ""
        if not REF.match(image):
            sys.exit("Valeur d'image inattendue pour le service %s : arret (rien n'est ecrit)." % nom)
        if services[nom].get("build"):
            genre = "build-local"
        elif EMPREINTE.search(image):
            genre = "registre"
        else:
            genre = "SANS-EMPREINTE"
        sortie.append("%-24s %-15s %s" % (nom, genre, image))
    return sortie


def main():
    contenu = ENTETE + "\n".join(lignes()) + "\n"
    if "--verifier" in sys.argv:
        actuel = open(VERROU).read() if os.path.exists(VERROU) else ""
        sans = [l.split()[0] for l in contenu.splitlines() if not l.startswith("#") and " SANS-EMPREINTE " in l]
        if sans:
            print("Images de registre sans empreinte : " + ", ".join(sans))
        if actuel != contenu:
            print("compose-images.lock n'est plus a jour : python3 scripts/verrou-images.py")
        return 1 if (sans or actuel != contenu) else 0
    with open(VERROU + ".tmp", "w") as f:
        f.write(contenu)
    os.replace(VERROU + ".tmp", VERROU)
    print("compose-images.lock : %d services" % (contenu.count("\n") - ENTETE.count("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
