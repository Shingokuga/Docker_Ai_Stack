#!/usr/bin/env python3
"""Installation multi-GPU : cartes -> plan (questions) -> fichiers -> .env -> poids. Appele par install.sh et ./stack gpu.

    ./stack gpu                      etat : cartes vues, plan en place, serveurs
    ./stack gpu configurer           pose les questions, ecrit le plan, les fichiers et le .env (rien ne demarre)
    ./stack gpu configurer --sans-question [options de plan_gpu.py]    idem, valeurs par defaut ou imposees
    ./stack gpu telecharger          telecharge les poids du plan (packs Basalt ou depots SGLang), verifies
    ./stack gpu retirer              revient a l'installation sur une carte (retire la surcharge du .env)

Fichiers ecrits (aucun n'est suivi par git) : config/gpu/plan.json, docker-compose.gpu.yml, config/litellm/config.gpu.yaml,
<DATA_DIR>/basalt[-N]/basalt_config.json. Le .env recoit : LLM_BACKEND (basalt|sglang), LLM_API_BASE, COMPOSE_FILE (le
compose lit alors la surcharge a chaque commande), COMPOSE_PROFILES (moteur + comfyui), GPU_PLAN ; et, avec plusieurs
instances d'images, COMFYUI_BASE_URL / COMFYUI_PORTE_KEY : les outils internes passent par comfyui-porte qui repartit.
Option de test : --racine DOSSIER (depot ou ecrire), --csv F (faux inventaire nvidia-smi).
"""
import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import urllib.request

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import appliquer_plan_gpu as ap  # noqa: E402
import catalogue_modeles as cm  # noqa: E402
import gpu_inventaire as gi  # noqa: E402
import plan_gpu as pg  # noqa: E402

PROFILS_CHAT = {"llamacpp", "vllm", "vllm-b12x", "sglang", "basalt"}
PORTE_INTERNE = "interne"          # nom de la cle comfyui-porte des outils de l'instance principale
PLAN = "config/gpu/plan.json"


# ---------------------------------------------------------------- .env (lecture et ecriture en place)

def lire_env(chemin):
    env = {}
    try:
        with open(chemin, encoding="utf-8") as f:
            for l in f:
                if "=" in l and not l.lstrip().startswith("#"):
                    k, v = l.rstrip("\n").split("=", 1)
                    env[k.strip()] = v
    except OSError:
        pass
    return env


def ecrire_env(chemin, valeurs, retirer=()):
    """Remplace ou ajoute les cles (droits du fichier gardes : .env est en 600) ; retire les cles de `retirer`."""
    with open(chemin, encoding="utf-8") as f:
        lignes = f.read().splitlines()
    vues, sortie = set(), []
    for l in lignes:
        k = l.split("=", 1)[0].strip() if "=" in l and not l.lstrip().startswith("#") else None
        if k in retirer:
            continue
        if k in valeurs:
            sortie.append(f"{k}={valeurs[k]}")
            vues.add(k)
        else:
            sortie.append(l)
    sortie += [f"{k}={v}" for k, v in valeurs.items() if k not in vues]
    with open(chemin, "r+", encoding="utf-8") as f:
        f.write("\n".join(sortie) + "\n")
        f.truncate()


def profils(actuels, moteur, images):
    """COMPOSE_PROFILES : le moteur du plan remplace tout serveur de chat ; comfyui selon les images ; le reste garde."""
    garde = [p for p in (x.strip() for x in actuels.split(",")) if p and p not in PROFILS_CHAT and p != "comfyui"]
    return ",".join([moteur] + (["comfyui"] if images else []) + garde)


def dossier_data(racine, env):
    return env.get("DATA_DIR") or "./data"


# ---------------------------------------------------------------- comfyui-porte : cle des outils internes

def module_client():
    spec = importlib.util.spec_from_file_location("client_stack", os.path.join(ICI, "client.py"))
    m = importlib.util.module_from_spec(spec)
    garde, sys.argv = sys.argv, sys.argv[:1]
    try:
        spec.loader.exec_module(m)
    finally:
        sys.argv = garde
    return m


def cle_interne_a_nous(racine, env):
    """La cle COMFYUI_PORTE_KEY du .env est-elle celle « interne » posee par ce script ? (une instance cliente a la sienne)"""
    cle = env.get("COMFYUI_PORTE_KEY") or ""
    try:
        with open(os.path.join(racine, dossier_data(racine, env), "comfyui-porte", "cles.json"), encoding="utf-8") as f:
            return bool(cle) and json.load(f).get(hashlib.sha256(cle.encode()).hexdigest()) == PORTE_INTERNE
    except (OSError, ValueError):
        return False


# ---------------------------------------------------------------- configurer

def configurer(racine, inv, plan_args, interactif, creer_cle=None, plan=None):
    """Plan (questions ou non) -> fichiers -> .env. Renvoie le plan. creer_cle(nom) -> cle en clair (comfyui-porte).
    plan : plan deja fait (reinstallation qui le garde) : seuls les fichiers et le .env sont refaits."""
    cat = cm.charger()
    a = pg_parser().parse_args(plan_args)
    while plan is None:
        choix = pg.interactif(cat, inv, a) if interactif else pg.sans_question(cat, inv, a)
        try:
            plan = pg.construire_plan(cat, inv, choix)
        except pg.PlanInvalide as e:
            if not interactif:
                raise
            print(f"\n  -> {e}\n  On reprend.\n")
            for k in vars(a):
                setattr(a, k, None)
            continue
        print("\n=== Plan GPU ===\n" + pg.resume(plan))
        if interactif and pg.demander("\nConfirmer ce plan ?", ("o", "n"), "o") != "o":
            print("On reprend.\n")
            plan = None
            continue
    env_chemin = os.path.join(racine, ".env")
    env = lire_env(env_chemin)
    data = dossier_data(racine, env)
    with open(os.path.join(racine, "config", "litellm", "config.yaml"), encoding="utf-8") as f:
        base = f.read()
    contenu, svcs = ap.fichiers(cat, plan, base, data.removeprefix("./"))
    contenu[PLAN] = json.dumps(plan, ensure_ascii=False, indent=2) + "\n"
    for chemin, texte in contenu.items():
        cible = os.path.join(racine, chemin)
        os.makedirs(os.path.dirname(cible), exist_ok=True)
        with open(cible, "w", encoding="utf-8") as f:
            f.write(texte)
    valeurs = {k: v for k, v in ap.valeurs_env(plan, svcs).items() if k != "IMAGES_INSTANCES"}
    images = [s for s in svcs if s["base"] == "comfyui"]
    valeurs["COMPOSE_PROFILES"] = profils(env.get("COMPOSE_PROFILES", ""), plan["moteur"], bool(images))
    valeurs["LLAMA_NGL"] = "0"          # llama-server ne reste qu'un repli sur CPU : les cartes sont au plan
    valeurs["GPU_TIER"] = "L"
    if len(images) > 1:
        # Plusieurs instances ComfyUI : seule la porte les repartit ; les outils internes y passent avec leur cle.
        valeurs["COMFYUI_BASE_URL"] = "http://comfyui-porte:8188"
        if not cle_interne_a_nous(racine, env):
            valeurs["COMFYUI_PORTE_KEY"] = (creer_cle or module_client().cle_porte_creer)(PORTE_INTERNE)
    elif cle_interne_a_nous(racine, env):
        valeurs["COMFYUI_BASE_URL"] = ""          # une instance : retour au lien direct (cle interne laissee inactive)
        valeurs["COMFYUI_PORTE_KEY"] = ""
    ecrire_env(env_chemin, valeurs)
    print("\nServeurs :\n" + ap.resume(svcs))
    print("\nEcrit : " + ", ".join(sorted(contenu)))
    return plan


def pg_parser():
    """Les options de plan_gpu.py (memes noms), sans --interactif/--csv/--sortie."""
    p = argparse.ArgumentParser(prog="./stack gpu configurer --sans-question")
    for o in ("politique", "moteur", "profil", "modele", "precision", "mode", "image", "image-memoire",
              "second-modele", "second-precision", "second-mode"):
        p.add_argument("--" + o)
    for o in ("cartes", "tp", "requetes", "contexte", "image-cartes", "second-cartes", "second-tp",
              "second-requetes", "second-contexte"):
        p.add_argument("--" + o, type=int)
    return p


# ---------------------------------------------------------------- retirer

def retirer(racine):
    env_chemin = os.path.join(racine, ".env")
    env = lire_env(env_chemin)
    valeurs = {}
    if cle_interne_a_nous(racine, env):
        valeurs.update(COMFYUI_BASE_URL="", COMFYUI_PORTE_KEY="")
    ecrire_env(env_chemin, valeurs, retirer=("COMPOSE_FILE", "GPU_PLAN"))
    surcharge = os.path.join(racine, "docker-compose.gpu.yml")
    if os.path.exists(surcharge):
        os.replace(surcharge, surcharge + ".retire")
    print("Surcharge multi-GPU retiree (docker-compose.gpu.yml -> .retire, COMPOSE_FILE enleve du .env).")
    print("Relancez ./install.sh pour choisir le modele d'une installation sur une carte.")


# ---------------------------------------------------------------- telecharger

def arbre_hf(depot, jeton=None):
    """[(chemin, taille, sha256 ou None)] des fichiers du depot (API Hugging Face, recursive)."""
    req = urllib.request.Request(f"https://huggingface.co/api/models/{depot}/tree/main?recursive=true",
                                 headers={"Authorization": "Bearer " + jeton} if jeton else {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return [(f["path"], f.get("size", 0), (f.get("lfs") or {}).get("oid")) for f in json.load(r) if f.get("type") == "file"]


def a_telecharger(plan):
    """[(depot, dossier relatif a <DATA_DIR>/models, fichiers voulus ou None = tout le depot)] du plan."""
    sortie = []
    blocs = [plan] + ([plan["second_modele"]] if plan.get("second_modele") else [])
    for b in blocs:
        m = b["modele"]
        if plan["moteur"] == "basalt":
            sortie.append((m["depot"], "basalt", [m["variante"]]))
        else:
            sortie.append((m["depot"], m["depot"].rsplit("/", 1)[-1], None))
    return sortie


def sha256(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 24), b""):
            h.update(bloc)
    return h.hexdigest()


def telecharger_fichier(depot, nom, dest, taille, attendu, jeton=None):
    """curl avec reprise (-C -) ; SHA-256 verifie quand Hugging Face le donne (fichiers LFS), sinon la taille."""
    if os.path.isfile(dest) and os.path.getsize(dest) == taille:
        temoin = dest + ".sha256"
        if not attendu or (os.path.isfile(temoin) and open(temoin).read().strip() == attendu):
            return True
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".part"
    cmd = ["curl", "-fL", "-C", "-", "--retry", "5", "--retry-delay", "5", "--connect-timeout", "30", "-o", part,
           f"https://huggingface.co/{depot}/resolve/main/{nom}"]
    if jeton:
        cmd[1:1] = ["-H", "Authorization: Bearer " + jeton]
    if subprocess.run(cmd).returncode != 0 or not os.path.isfile(part):
        print(f"ECHEC telechargement : {depot}/{nom}", file=sys.stderr)
        return False
    if os.path.getsize(part) != taille or (attendu and sha256(part) != attendu):
        print(f"ECHEC verification (taille ou SHA-256) : {depot}/{nom}", file=sys.stderr)
        os.remove(part)
        return False
    os.replace(part, dest)
    if attendu:
        with open(dest + ".sha256", "w") as f:
            f.write(attendu + "\n")
    return True


def telecharger(racine, plan, essai=False):
    env = lire_env(os.path.join(racine, ".env"))
    jeton = env.get("HUGGING_FACE_TOKEN") or None
    modeles = os.path.join(racine, dossier_data(racine, env), "models")
    taches = []
    for depot, dossier, voulus in a_telecharger(plan):
        for nom, taille, sha in arbre_hf(depot, jeton):
            if (voulus is None and not nom.startswith(".")) or (voulus and nom in voulus):
                taches.append((depot, nom, os.path.join(modeles, dossier, nom), taille, sha))
    reste = sum(t for _, _, d, t, _ in taches if not (os.path.isfile(d) and os.path.getsize(d) == t))
    os.makedirs(modeles, exist_ok=True)
    libre = shutil.disk_usage(modeles).free
    print(f"Poids du plan : {len(taches)} fichier(s), {reste / 1e9:.1f} Go a telecharger, {libre / 1e9:.1f} Go libres")
    if essai:
        for depot, nom, dest, taille, _ in taches:
            print(f"  {depot}/{nom} -> {os.path.relpath(dest, racine)} ({taille / 1e9:.1f} Go)")
    if reste > libre * 0.95:
        print("Espace disque insuffisant.", file=sys.stderr)
        return 1
    if essai:
        return 0
    echecs = [n for d, n, dest, t, s in taches if not telecharger_fichier(d, n, dest, t, s, jeton)]
    if echecs:
        print(f"{len(echecs)} fichier(s) manquant(s) : relancez ./stack gpu telecharger (la reprise est automatique).", file=sys.stderr)
        return 1
    print("Poids prets.")
    return 0


# ---------------------------------------------------------------- etat

def etat(racine, inv):
    print(f"Cartes : {inv['nombre']} x {inv['modele']} ({inv['raison']})")
    chemin = os.path.join(racine, PLAN)
    env = lire_env(os.path.join(racine, ".env"))
    if not os.path.exists(chemin) or not env.get("COMPOSE_FILE"):
        print("Pas de plan multi-GPU actif (installation sur une carte)." + ("" if inv["nombre"] < 2 else
              "  ./stack gpu configurer pour repartir les cartes."))
        return 0
    plan = json.load(open(chemin, encoding="utf-8"))
    print("\n" + pg.resume(plan))
    _, svcs = ap.fichiers(cm.charger(), plan)
    print("\nServeurs :\n" + ap.resume(svcs))
    return 0


def inventaire(csv):
    if csv:
        with open(csv, encoding="utf-8") as f:
            return gi.inventaire(gi.lire_lignes(f.read()))
    return gi.inventaire(gi.lire_machine())


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("commande", nargs="?", default="etat", choices=("etat", "configurer", "telecharger", "retirer", "nombre"))
    p.add_argument("--racine", default=os.path.dirname(ICI))
    p.add_argument("--csv")
    p.add_argument("--sans-question", action="store_true")
    p.add_argument("--essai", action="store_true", help="telecharger : liste sans telecharger")
    p.add_argument("--depuis-plan", action="store_true", help="configurer : garder config/gpu/plan.json, refaire fichiers et .env")
    a, reste = p.parse_known_args(argv)
    if a.commande == "nombre":                 # pour install.sh : combien de cartes NVIDIA
        print(inventaire(a.csv)["nombre"])
        return 0
    if a.commande == "retirer":
        retirer(a.racine)
        return 0
    if a.commande == "telecharger":
        chemin = os.path.join(a.racine, PLAN)
        if not os.path.exists(chemin):
            print("Aucun plan : ./stack gpu configurer d'abord.", file=sys.stderr)
            return 1
        return telecharger(a.racine, json.load(open(chemin, encoding="utf-8")), a.essai)
    inv = inventaire(a.csv)
    if a.commande == "etat":
        return etat(a.racine, inv)
    if inv["nombre"] < 1:
        print("Aucune carte NVIDIA visible (nvidia-smi).", file=sys.stderr)
        return 1
    garde = None
    if a.depuis_plan:
        try:
            garde = json.load(open(os.path.join(a.racine, PLAN), encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"Plan illisible ({PLAN}) : {e}", file=sys.stderr)
            return 1
        if garde.get("inventaire", {}).get("nombre") != inv["nombre"]:
            print(f"Le plan a ete fait pour {garde.get('inventaire', {}).get('nombre')} carte(s), la machine en a {inv['nombre']} : "
                  "./stack gpu configurer", file=sys.stderr)
            return 1
    try:
        configurer(a.racine, inv, reste, interactif=not a.sans_question and garde is None, plan=garde)
    except pg.PlanInvalide as e:
        print(f"Plan impossible : {e}", file=sys.stderr)
        return 2
    except ap.ConfigInvalide as e:
        print(f"Configuration impossible : {e}", file=sys.stderr)
        return 2
    print("\nEnsuite : ./stack gpu telecharger (poids), puis ./stack upgrade (ou ./install.sh) pour demarrer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
