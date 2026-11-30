#!/usr/bin/env python3
"""Regenere (ou verifie) le manifeste des fichiers de modeles vLLM depuis Hugging Face.

Pourquoi : le manifeste etait fige a la main et a derive. Pour Qwen3.8-27B-NVFP4-QAD il
manquait 22 shards sur 64 ET tous les fichiers tokenizer (tokenizer.json, vocab.json,
tokenizer_config.json). Sans eux, vLLM construit un tokenizer vide : encode("<think>") renvoie []
et le serveur refuse de demarrer (ReasoningConfig : failed to tokenize reasoning strings).

Usage :
  python3 scripts/refresh-model-manifest.py           # reecrit scripts/vllm_models.py
  python3 scripts/refresh-model-manifest.py --check   # verifie seulement (CI, code 1 si ecart)

Les empreintes : les fichiers LFS donnent leur sha256 via l API HF ; les petits fichiers non-LFS
sont telecharges une fois pour calculer leur sha256 (le blobId de l API est un sha1 git).
"""

import argparse
import hashlib
import json
import os
import sys
import urllib.request

ICI = os.path.dirname(os.path.abspath(__file__))
FICHIER = os.path.join(ICI, "vllm_models.py")

# Fichiers sans utilite pour faire tourner le modele.
EXCLUS = (".gitattributes", "README.md", "recipe.yaml", ".eval_results/", "original/")

DQ = chr(34)


def api(repo):
    with urllib.request.urlopen("https://huggingface.co/api/models/%s?blobs=true" % repo, timeout=60) as r:
        return json.load(r)


def sha256_fichier(url, taille_max=64 * 1024 * 1024):
    h = hashlib.sha256()
    n = 0
    with urllib.request.urlopen(url, timeout=180) as r:
        while True:
            bloc = r.read(1024 * 1024)
            if not bloc:
                break
            h.update(bloc)
            n += len(bloc)
            if n > taille_max:
                break
    return h.hexdigest(), n


def wanted(nom):
    return not any(nom.startswith(x) or nom == x for x in EXCLUS)


def fichiers_du_repo(repo, cache):
    """{nom: (sha256, taille)} pour tous les fichiers utiles du depot."""
    d = api(repo)
    out = {}
    for s in d.get("siblings", []):
        nom = s["rfilename"]
        if not wanted(nom):
            continue
        lfs = s.get("lfs") or {}
        sha = lfs.get("sha256")
        taille = lfs.get("size") or s.get("size")
        if not sha:
            # Petit fichier non-LFS : l API ne donne qu un sha1 git, on calcule le sha256.
            url = "https://huggingface.co/%s/resolve/main/%s" % (repo, nom)
            cle = (repo, nom)
            if cle not in cache:
                cache[cle] = sha256_fichier(url)
            sha, taille = cache[cle]
        out[nom] = (sha, int(taille))
    return out


def bloc_manifeste(entrees, indent):
    lignes = []
    for n, (s, t) in sorted(entrees.items()):
        lignes.append(indent + DQ + n + DQ + ": (" + DQ + s + DQ + ", " + str(t) + "),")
    return chr(10).join(lignes)


def trouver_bloc(lignes, repo):
    """(debut, fin) des lignes du bloc files du modele, ou None."""
    cle = DQ + repo + DQ + ": {"
    i_modele = None
    for i, l in enumerate(lignes):
        if l.strip() == cle:
            i_modele = i
            break
    if i_modele is None:
        return None
    i_files = None
    for i in range(i_modele, min(i_modele + 60, len(lignes))):
        if lignes[i].strip() == DQ + "files" + DQ + ": {":
            i_files = i
            break
    if i_files is None:
        return None
    # fin du bloc : premiere ligne indentee exactement comme la cle "files" et terminant par },
    indent_fiche = len(lignes[i_files]) - len(lignes[i_files].lstrip(" "))
    for k in range(i_files + 1, len(lignes)):
        l = lignes[k]
        if not l.strip():
            continue
        ind = len(l) - len(l.lstrip(" "))
        if ind < indent_fiche:
            return None
        if ind == indent_fiche and l.strip().startswith("}"):
            return i_files, k
    return None


def trouver_poids(lignes, repo):
    """Index de la ligne poids_go du modele, ou None."""
    cle = DQ + repo + DQ + ": {"
    i_modele = None
    for i, l in enumerate(lignes):
        if l.strip() == cle:
            i_modele = i
            break
    if i_modele is None:
        return None
    for i in range(i_modele, min(i_modele + 60, len(lignes))):
        if lignes[i].strip().startswith(DQ + "poids_go" + DQ):
            return i
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verifier sans reecrire")
    args = ap.parse_args()

    sys.path.insert(0, ICI)
    import vllm_models

    cache = {}
    source = open(FICHIER, encoding="utf-8").read()
    ecarts = []
    nouveaux = {}
    poids = {}
    for repo in vllm_models.MODELS:
        upstream = fichiers_du_repo(repo, cache)
        local = dict(vllm_models.MODELS[repo]["files"])
        manquants = sorted(set(upstream) - set(local))
        en_trop = sorted(set(local) - set(upstream))
        differents = sorted(n for n in set(local) & set(upstream)
                           if tuple(local[n]) != tuple(upstream[n]))
        # poids_go : derive de la somme des tailles (le nombre fige a la main etait faux).
        reel = round(sum(t for _, t in upstream.values()) / 1e9, 2)
        poids[repo] = reel
        declare = vllm_models.MODELS[repo].get("poids_go")
        if declare is None or abs(declare - reel) > 0.02:
            differents = differents + ["poids_go (%s Go declare, %.2f Go reel)" % (declare, reel)]
        if manquants or en_trop or differents:
            ecarts.append(repo)
            print("%s :" % repo)
            if manquants:
                print("   manquants (%d) : %s" % (len(manquants), ", ".join(manquants[:8])))
            if en_trop:
                print("   en trop (%d) : %s" % (len(en_trop), ", ".join(en_trop[:8])))
            if differents:
                print("   differents (%d) : %s" % (len(differents), ", ".join(differents[:8])))
        nouveaux[repo] = upstream

    if args.check:
        if ecarts:
            print("")
            print("Le manifeste ne correspond plus a Hugging Face pour %d modele(s)." % len(ecarts))
            print("Regenerer : python3 scripts/refresh-model-manifest.py")
            return 1
        print("Manifeste a jour (%d modeles)" % len(nouveaux))
        return 0

    if not ecarts:
        print("Manifeste deja a jour (%d modeles)" % len(nouveaux))
        return 0

    lignes = source.split(chr(10))
    for repo in vllm_models.MODELS:
        plage = trouver_bloc(lignes, repo)
        if plage is None:
            print("bloc files introuvable : %s" % repo)
            return 1
        i_files, k = plage
        indent = lignes[i_files][:len(lignes[i_files]) - len(lignes[i_files].lstrip(" "))] + "    "
        nouvelles = bloc_manifeste(nouveaux[repo], indent).split(chr(10))
        lignes[i_files + 1:k] = nouvelles

        # poids_go : valeur derivee de la somme des tailles.
        i_poids = trouver_poids(lignes, repo)
        if i_poids is not None:
            ligne = lignes[i_poids]
            prefixe = ligne[:len(ligne) - len(ligne.lstrip(" "))]
            lignes[i_poids] = prefixe + DQ + "poids_go" + DQ + ": " + str(poids[repo]) + ","

    open(FICHIER, "w", encoding="utf-8").write(chr(10).join(lignes))
    print("Manifeste regenere pour %d modele(s)." % len(nouveaux))
    return 0


if __name__ == "__main__":
    sys.exit(main())
