#!/usr/bin/env python3
"""Test des workflows ComfyUI (CI) : sans ComfyUI ni Open WebUI.

Un outil Open WebUI tient en un seul fichier : openwebui-tools/comfyui_images.py et comfyui_audio.py embarquent
une COPIE des workflows de comfyui/workflows/. Ce test verifie :
- que chaque copie est identique au fichier du depot (sinon une correction du workflow n'arrive pas dans l'outil) ;
- que chaque lien [noeud, sortie] pointe vers un noeud existant ;
- que les noeuds vises par le code (constantes NOEUD_* / EDIT_*, et les noeuds de la generation native
  d'Open WebUI dans create-webui-tools.py) existent avec l'entree attendue.

Usage : python3 scripts/test-comfyui-workflows.py
"""
import ast
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
echecs = []


def check(ok, msg):
    print(("OK  " if ok else "ECHEC ") + msg)
    if not ok:
        echecs.append(msg)


def liens_valides(nom, wf):
    mauvais = [(nid, k, v) for nid, n in wf.items() for k, v in n.get("inputs", {}).items()
               if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and v[0] not in wf]
    check(not mauvais, nom + " : tous les liens pointent vers un noeud existant" + (" " + str(mauvais[:3]) if mauvais else ""))


def constantes_et_workflows(chemin):
    """Valeurs des affectations de niveau module (constantes str et workflows json.loads(r'''...'''))."""
    arbre = ast.parse(open(chemin, encoding="utf-8").read())
    consts, wfs = {}, {}
    for n in arbre.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            nom, v = n.targets[0].id, n.value
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                consts[nom] = v.value
            elif isinstance(v, ast.Call) and getattr(v.func, "attr", "") == "loads" and v.args and isinstance(v.args[0], ast.Constant):
                wfs[nom] = json.loads(v.args[0].value)
    return consts, wfs


def main():
    outil = os.path.join(ROOT, "openwebui-tools", "comfyui_images.py")
    consts, wfs = constantes_et_workflows(outil)
    depot = {
        "WORKFLOW": os.path.join(ROOT, "comfyui", "workflows", "text-to-image.json"),
        "WORKFLOW_EDITION": os.path.join(ROOT, "comfyui", "workflows", "image-edit-2511.json"),
    }
    for nom, chemin in depot.items():
        with open(chemin, encoding="utf-8") as f:
            fichier = json.load(f)
        check(nom in wfs, nom + " present dans comfyui_images.py")
        if nom in wfs:
            check(wfs[nom] == fichier, nom + " identique a " + os.path.relpath(chemin, ROOT))
        liens_valides(os.path.basename(chemin), fichier)

    t2i, edit = wfs.get("WORKFLOW", {}), wfs.get("WORKFLOW_EDITION", {})
    attendus = [
        (t2i, "NOEUD_PROMPT", "on_false"), (t2i, "NOEUD_REECRITURE", "prompt"), (t2i, "NOEUD_FORMAT", "aspect_ratio"),
        (t2i, "NOEUD_SAMPLER", "seed"),
        (edit, "EDIT_IMAGE1", "image"), (edit, "EDIT_POSITIF", "prompt"), (edit, "EDIT_NEGATIF", "prompt"),
        (edit, "EDIT_RAPIDE", "value"), (edit, "EDIT_SAMPLER", "seed"), (edit, "EDIT_ECHELLE", "image"),
    ]
    for wf, const, entree in attendus:
        nid = consts.get(const)
        check(nid in wf and entree in wf[nid]["inputs"], const + " = " + str(nid) + " a une entree « " + entree + " »")

    # Generation et edition natives d'Open WebUI (create-webui-tools.py) : memes workflows, noeuds mappes
    spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
    cwt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cwt)
    for nom, wf, noeuds in (("IMAGE_NODES", t2i, cwt.IMAGE_NODES), ("EDIT_NODES", edit, getattr(cwt, "EDIT_NODES", []))):
        check(bool(noeuds), nom + " defini dans create-webui-tools.py")
        for n in noeuds:
            for nid in n["node_ids"]:
                check(nid in wf and n["key"] in wf[nid]["inputs"], nom + " : noeud " + nid + " a une entree « " + n["key"] + " »")

    # Generation de sons (comfyui_audio.py) : copies des workflows audio, noeuds pilotes par le code
    consts_a, wfs_a = constantes_et_workflows(os.path.join(ROOT, "openwebui-tools", "comfyui_audio.py"))
    for nom, fichier_wf in (("WORKFLOW_MUSIQUE", "audio-ace-step-1-5-xl-turbo.json"), ("WORKFLOW_SFX", "audio-stable-audio-3.json")):
        chemin = os.path.join(ROOT, "comfyui", "workflows", fichier_wf)
        with open(chemin, encoding="utf-8") as f:
            fichier = json.load(f)
        check(nom in wfs_a, nom + " present dans comfyui_audio.py")
        if nom in wfs_a:
            check(wfs_a[nom] == fichier, nom + " identique a " + os.path.relpath(chemin, ROOT))
        liens_valides(fichier_wf, fichier)
    mus, sfx = wfs_a.get("WORKFLOW_MUSIQUE", {}), wfs_a.get("WORKFLOW_SFX", {})
    for wf, const, entrees in (
        (mus, "MUSIQUE_TEXTE", ("tags", "lyrics", "seed", "bpm", "duration", "timesignature", "language", "keyscale", "generate_audio_codes")),
        (mus, "MUSIQUE_LATENT", ("seconds",)), (mus, "MUSIQUE_SAMPLER", ("seed", "steps")), (mus, "MUSIQUE_SAUVEGARDE", ("filename_prefix",)),
        (sfx, "SFX_TEXTE", ("text",)), (sfx, "SFX_LATENT", ("seconds",)), (sfx, "SFX_SAMPLER", ("seed", "steps")),
        (sfx, "SFX_SAUVEGARDE", ("filename_prefix",)),
    ):
        nid = consts_a.get(const)
        for entree in entrees:
            check(nid in wf and entree in wf[nid]["inputs"], const + " = " + str(nid) + " a une entree « " + entree + " »")

    # MiniMax H3 Image (GGUF) : workflow autonome (pas encore dans un outil Open WebUI), liens et reglages distilles
    chemin = os.path.join(ROOT, "comfyui", "workflows", "image-minimax-h3.json")
    with open(chemin, encoding="utf-8") as f:
        h3 = json.load(f)
    liens_valides("image-minimax-h3.json", h3)
    ks = next((n for n in h3.values() if n["class_type"] == "KSampler"), {}).get("inputs", {})
    check((ks.get("steps"), ks.get("cfg"), ks.get("sampler_name"), ks.get("scheduler")) == (6, 1.0, "euler", "simple"),
          "image-minimax-h3.json : KSampler distille (6 pas, CFG 1, euler, simple)")
    cond = next((n for n in h3.values() if n["class_type"] == "MiniMaxH3ImageConditioning"), {}).get("inputs", {})
    check(cond.get("width", 1) % 32 == 0 and cond.get("height", 1) % 32 == 0, "image-minimax-h3.json : taille multiple de 32")

    if echecs:
        print(str(len(echecs)) + " controle(s) en echec")
        return 1
    print("Test des workflows ComfyUI : OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
