#!/usr/bin/env python3
"""check-versions-fast.py — Controle des versions d images, LECTURE SEULE et rapide.

Interroge les registres en parallele (Docker Hub, ghcr.io) et compare les tags disponibles a
ceux declares dans versions.env. Ne modifie RIEN : ni versions.env, ni les conteneurs, ni les
images. Pensé pour un job mensuel : une a deux secondes.

Filtrage par FORME du tag : on ne propose que des tags de la meme famille que celui installe
(pas de "nightly" a la place d une release, pas de changement de variante CUDA). Les tags
ambigus (SearXNG date+hash, ComfyUI nightly, llama.cpp bNNNNN) sont traites a part.

Politique appliquee : la stack reste dans la LIGNE MAJEURE de ses services (PostgreSQL 18,
Redis 8, n8n 3.x...). Un majeur disponible est signale separement, jamais propose.

Usage : python3 scripts/check-versions-fast.py [--timeout 12] [--json]
"""
import concurrent.futures
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSIONS = os.path.join(ROOT, "versions.env")
UA = {"User-Agent": "ustack-version-check/1.0"}


def lire_versions():
    out = {}
    with open(VERSIONS, encoding="utf-8") as f:
        for ligne in f:
            ligne = ligne.strip()
            if ligne and not ligne.startswith("#") and "=" in ligne:
                k, v = ligne.split("=", 1)
                if k.startswith("IMG_") and v:
                    out[k] = v
    return out


def decomposer(ref):
    """(registre, repo, tag) a partir d une reference d image."""
    ref = ref.strip()
    tag = "latest"
    if "@" in ref:
        # repo:tag@sha256:... (versions.env) : l'empreinte fige le contenu, le TAG donne la version a comparer
        ref, empreinte = ref.split("@", 1)
        tag = empreinte
    if ":" in ref.split("/")[-1]:
        base, tag = ref.rsplit(":", 1)
        ref = base
    if "/" not in ref:
        return "docker.io", "library/" + ref, tag
    premier = ref.split("/")[0]
    if "." in premier or ":" in premier or premier == "localhost":
        registre = premier
        repo = "/".join(ref.split("/")[1:])
    else:
        registre, repo = "docker.io", ref
    if registre == "docker.io" and not repo.startswith("library/") and "/" not in repo:
        repo = "library/" + repo
    return registre, repo, tag


def http_json(url, timeout, headers=None):
    req = urllib.request.Request(url, headers=dict(UA, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, OSError, ValueError):
        return None


def tags_docker_hub(repo, timeout):
    data = http_json("https://hub.docker.com/v2/repositories/" + repo + "/tags?page_size=100", timeout)
    if not data:
        return None
    return [t["name"] for t in data.get("results", [])]


def tags_ghcr(repo, timeout):
    tok = http_json("https://ghcr.io/token?scope=repository:" + repo + ":pull&service=ghcr.io", timeout)
    if not tok or "token" not in tok:
        return None
    entetes = {"Authorization": "Bearer " + tok["token"]}
    data = http_json("https://ghcr.io/v2/" + repo + "/tags/list?n=300", timeout, entetes)
    if not data:
        return None
    return data.get("tags") or []


def tags_pour(registre, repo, timeout):
    if registre == "ghcr.io":
        return tags_ghcr(repo, timeout)
    if registre in ("docker.langfuse.com", "docker.n8n.io"):
        # Ces registres relaient Docker Hub : on interroge la source publique.
        return tags_docker_hub(repo, timeout)
    if registre == "docker.io":
        return tags_docker_hub(repo, timeout)
    return None


RX = [
    ("semver-cu", re.compile(r"^v?(\d+)\.(\d+)\.(\d+)-cu(\d+)$")),
    ("semver-cuda", re.compile(r"^v?(\d+)\.(\d+)\.(\d+)-cuda-(\d+)\.(\d+)$")),
    ("semver-cuda3", re.compile(r"^v?(\d+)\.(\d+)\.(\d+)-cuda-(\d+)\.(\d+)\.(\d+)$")),
    ("semver4", re.compile(r"^(\d+)\.(\d+)\.(\d+)\.(\d+)$")),
    ("build-prefixe", re.compile(r"^(server-[a-z0-9]+)-b(\d+)$")),
    ("date-hash", re.compile(r"^(\d{4})\.(\d{2})\.(\d{2})-[0-9a-f]{7,}$")),
    ("date", re.compile(r"^(\d{4})\.(\d{2})\.(\d{2})$")),
    ("nightly", re.compile(r"^nightly-(\d{8})-[0-9a-z]+$")),
    ("build", re.compile(r"^b(\d+)$")),
    ("semver", re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")),
    ("majeur", re.compile(r"^v?(\d+)\.(\d+)$")),
    ("semver-variante", re.compile(r"^v?(\d+)\.(\d+)\.(\d+)-[0-9a-z]+$")),
]


def famille(tag):
    """(nom de famille, tuple de comparaison, variante) pour un tag."""
    for nom, rx in RX:
        m = rx.match(tag)
        if not m:
            continue
        groupes = m.groups()
        if nom == "semver-cu":
            return nom, (int(groupes[0]), int(groupes[1]), int(groupes[2])), "cu" + groupes[3]
        if nom == "semver-cuda":
            return nom, (int(groupes[0]), int(groupes[1]), int(groupes[2])), "cuda-" + groupes[3] + "." + groupes[4]
        if nom == "semver-cuda3":
            return nom, (int(groupes[0]), int(groupes[1]), int(groupes[2])), "cuda-" + groupes[3] + "." + groupes[4] + "." + groupes[5]
        if nom == "semver4":
            return nom, tuple(int(x) for x in groupes), ""
        if nom == "build-prefixe":
            return nom, (int(groupes[1]),), groupes[0]
        if nom == "date-hash":
            return nom, (int(groupes[0] + groupes[1] + groupes[2]),), ""
        if nom == "date":
            return nom, (int(groupes[0] + groupes[1] + groupes[2]),), ""
        if nom == "nightly":
            return nom, (int(groupes[0]),), ""
        if nom == "build":
            return nom, (int(groupes[0]),), ""
        if nom == "semver":
            return nom, tuple(int(x) for x in groupes), ""
        if nom == "majeur":
            return nom, (int(groupes[0]), int(groupes[1])), ""
        if nom == "semver-variante":
            return nom, tuple(int(x) for x in groupes), ""
    return "inconnu", (), ""


def controler(nom, ref, timeout):
    # Empreinte SANS tag (repo@sha256:...) : aucune version lisible a comparer, on ne la signale pas.
    # Avec tag (repo:tag@sha256:...), on compare le tag ; l'empreinte est retiree de la proposition.
    if "@sha256:" in ref and ":" not in ref.split("@", 1)[0].split("/")[-1]:
        return {"nom": nom, "actuel": ref, "statut": "epingle par empreinte", "candidats": [], "majeurs": []}
    registre, repo, tag = decomposer(ref)
    tags = tags_pour(registre, repo, timeout)
    if not tags:
        return {"nom": nom, "actuel": ref, "statut": "registre injoignable", "candidats": [], "majeurs": []}
    fam_tag, val_tag, var_tag = famille(tag)
    if fam_tag == "inconnu":
        return {"nom": nom, "actuel": ref, "statut": "forme de tag inconnue", "candidats": [], "majeurs": []}
    candidats, majeurs = [], []
    for t in tags:
        if t == tag:
            continue
        fam, val, var = famille(t)
        if fam != fam_tag or fam == "inconnu":
            continue
        if var != var_tag:
            continue
        if val <= val_tag:
            continue
        # Politique de la stack : on reste dans la ligne MAJEURE. Un majeur est signale a part.
        if fam in ("semver", "semver-cu", "semver-cuda", "semver-cuda3", "semver-variante", "semver4") and val[0] != val_tag[0]:
            majeurs.append(t)
            continue
        if fam == "majeur" and val[0] != val_tag[0]:
            majeurs.append(t)
            continue
        # Meme date, hash different : c est un rebuild, pas une version plus recente.
        if fam == "date-hash" and val[0] == val_tag[0]:
            continue
        candidats.append(t)
    candidats.sort(key=lambda t: famille(t)[1])
    propose = None
    if candidats:
        sans_empreinte = ref.split("@", 1)[0]
        prefixe = sans_empreinte.rsplit(":", 1)[0] if ":" in sans_empreinte.split("/")[-1] else sans_empreinte
        # nouvelle version = nouveau tag ; son empreinte est a fixer dans versions.env (puis scripts/verrou-images.py)
        propose = prefixe + ":" + candidats[-1] + ("  (+ empreinte @sha256 a fixer)" if "@sha256:" in ref else "")
    return {
        "nom": nom, "actuel": ref, "statut": "mise a jour disponible" if candidats else "a jour",
        "candidats": candidats[-5:], "propose": propose, "majeurs": majeurs[-3:],
    }


def main():
    timeout = 12
    sortie_json = False
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == "--timeout" and i + 1 < len(args):
            timeout = int(args[i + 1])
        if a == "--json":
            sortie_json = True
    if not os.path.isfile(VERSIONS):
        print("versions.env introuvable : controle impossible.")
        return 0
    versions = lire_versions()
    resultats = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        taches = {nom: pool.submit(controler, nom, ref, timeout) for nom, ref in versions.items()}
        for nom, fut in taches.items():
            try:
                resultats.append(fut.result())
            except Exception as e:
                resultats.append({"nom": nom, "actuel": versions[nom], "statut": "erreur: " + str(e)[:80], "candidats": [], "majeurs": []})
    resultats.sort(key=lambda r: r["nom"])
    if sortie_json:
        print(json.dumps(resultats, ensure_ascii=False, indent=2))
        return 0
    print("Controle des versions — " + datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
    print("=" * 46)
    print("Images declarees : " + str(len(versions)))
    print("")
    maj = 0
    for r in resultats:
        if r["statut"] == "mise a jour disponible":
            maj += 1
            print("  • " + r["nom"] + " : " + r["actuel"] + " -> " + str(r["propose"]))
        elif r["statut"] != "a jour":
            print("  • " + r["nom"] + " : " + r["statut"])
    if any(r.get("majeurs") for r in resultats):
        print("")
        print("Majeurs disponibles (NON appliques : la stack reste dans sa ligne majeure) :")
        for r in resultats:
            for m in r.get("majeurs", []):
                print("  - " + r["nom"] + " : " + str(m))
    print("")
    if maj:
        print(str(maj) + " image(s) avec une version plus recente.")
        print("Appliquer : sur une machine de test, ./stack update --dry-run puis ./stack update")
    else:
        print("Aucune version plus recente detectee.")
        print("(registres injoignables ignores ; detail : ./stack check-versions --json)")
    return 0


if __name__ == "__main__":
    sys.exit(main())