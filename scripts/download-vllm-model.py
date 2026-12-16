#!/usr/bin/env python3
"""
Telecharge le modele vLLM (safetensors) adapte a la carte.

Le modele est choisi sur le BUDGET vLLM de la carte (voir scripts/vllm_models.py) :
  - ComfyUI actif  : vLLM garde 60 %, ComfyUI 40 % -> Inkling, ou un Qwen3.5 sur les petites cartes
  - ComfyUI absent : un modele plus gros peut prendre la carte (Qwen3.8-Flash-Next, 97,5 %)
Defaut des cartes assez grandes : Qwen4-35B-A3B (SGLang + DFlash2, ~25 Go de VRAM) ; sinon Qwen3.8-27B.
Sont comptes : les poids en VRAM, le cache KV (contexte x requetes) et 1,5 Go d activations.

Chaque fichier est verifie par SHA-256 ; un fichier deja present et valide n est pas retelecharge.
Les empreintes deja calculees sont gardees dans .empreintes-sha256.json (taille + date) : une reinstallation ne
relit plus les dizaines de Go de poids ; --reverifier force le recalcul complet.

Usage :
  python3 scripts/download-vllm-model.py              # carte et ComfyUI detectes
  python3 scripts/download-vllm-model.py --dry-run    # indique le choix sans telecharger
  python3 scripts/download-vllm-model.py --vram-gb 96 --no-comfyui
"""
import argparse
import json
import hashlib
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vllm_models import MODELS, choisir, vram_requise_go, part_vllm, compatible


def arch_machine():
    # Architecture de la machine cliente : le conteneur b12x (Flash-Next) est amd64 uniquement.
    import platform
    m = platform.machine().lower()
    return "amd64" if m in ("x86_64", "amd64") else ("arm64" if m in ("aarch64", "arm64") else m)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CTX_PAR_DEFAUT = 32768
REQUETES_PAR_DEFAUT = 3
# Palier XL (RTX PRO 6000 96 Go, 6000D 85,6 Go...) : reglage mesure le 2026-12-09 (scripts/bench-variantes.py, variante 17).
# Qwen4 + SGLang, 10 requetes simultanees, contexte 262 144, 59 % de la carte (ComfyUI garde le reste : sa charge
# la plus lourde, la video MiniMax, monte a ~31 Go). Le cache KV est un pool commun (744 000 tokens a 85,6 Go) :
# l estimation « contexte x requetes » de vram_requise_go ne s applique pas ici.
XL_VRAM_MIN_GO = 80.0
XL_CTX = 262144
XL_SEQS = 10
XL_PART = 0.59
XL_REPO = "RadixArk/Qwen4-35B-A3B-NVFP4"


def info(m):
    print("i  " + m, flush=True)


def ok(m):
    print("OK  " + m, flush=True)


def warn(m):
    print("!!  " + m, flush=True)


def err(m):
    print("XX  " + m, file=sys.stderr, flush=True)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloc in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(bloc)
    return h.hexdigest()


# Cache des empreintes : relire 40 Go de poids a chaque installation pour retrouver des empreintes deja connues prend
# plusieurs minutes. Le fichier CACHE_EMPREINTES, a cote des poids, note pour chaque fichier sa taille, sa date de
# modification (ns) et son SHA-256 ; l'empreinte n'est recalculee que si la taille ou la date a change.
# --reverifier ignore le cache (controle complet, ex. apres un doute sur le disque).
CACHE_EMPREINTES = ".empreintes-sha256.json"
REVERIFIER = False


def _cache(dossier):
    try:
        with open(os.path.join(dossier, CACHE_EMPREINTES), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _noter_cache(path, empreinte):
    dossier, nom = os.path.split(path)
    st = os.stat(path)
    c = _cache(dossier)
    c[nom] = {"taille": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": empreinte}
    tmp = os.path.join(dossier, CACHE_EMPREINTES + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(c, f, indent=1, sort_keys=True)
        os.replace(tmp, os.path.join(dossier, CACHE_EMPREINTES))
    except OSError:
        pass  # dossier en lecture seule : on recalculera la prochaine fois


def sha256_cache(path):
    """SHA-256 d'un fichier, lu dans le cache si le fichier n'a pas change depuis le dernier calcul."""
    dossier, nom = os.path.split(path)
    st = os.stat(path)
    e = _cache(dossier).get(nom)
    if not REVERIFIER and e and e.get("taille") == st.st_size and e.get("mtime_ns") == st.st_mtime_ns and e.get("sha256"):
        return e["sha256"]
    empreinte = sha256(path)
    _noter_cache(path, empreinte)
    return empreinte


def lire_env(key, defaut=""):
    chemin = os.path.join(ROOT, ".env")
    if not os.path.isfile(chemin):
        return defaut
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            ligne = ligne.strip()
            if ligne.startswith(key + "="):
                return ligne.split("=", 1)[1]
    return defaut


def ecrire_env(cle, valeur):
    chemin = os.path.join(ROOT, ".env")
    if not os.path.isfile(chemin):
        return
    with open(chemin, encoding="utf-8") as f:
        lignes = f.read().splitlines()
    trouve = False
    for i, l in enumerate(lignes):
        if l.startswith(cle + "="):
            lignes[i] = cle + "=" + valeur
            trouve = True
    if not trouve:
        lignes.append(cle + "=" + valeur)
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(chr(10).join(lignes) + chr(10))


def nombre(texte):
    """Accepte la virgule decimale (locale fr : mawk ecrit 89,8116)."""
    return float(str(texte).strip().replace(",", "."))


def vram_go(fallback_tier="L"):
    # VRAM de la carte en Go DECIMAUX (nvidia-smi donne des Mio : x 1,048576).
    # Fallback : estimer d'après le palier GPU_TIER si nvidia-smi échoue (pilote non chargé).
    r = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        try:
            return int(r.stdout.strip().splitlines()[0]) * 1048576 / 1e9
        except ValueError:
            pass
    # Fallback par palier (Go décimaux approximatifs)
    return {"S": 8.0, "M": 16.0, "L": 60.0}.get(fallback_tier.upper(), 16.0)


def comfyui_actif():
    return "comfyui" in [p.strip() for p in lire_env("COMPOSE_PROFILES", "").split(",")]


def part_manuelle():
    """Part de VRAM imposee par le client dans .env (VLLM_GPU_MEMORY_UTIL), ou None.

    Un reglage manuel plus petit que ce que le modele exige est refuse (il ne demarrerait pas),
    un reglage plus grand est respecte : ComfyUI recoit alors la part restante.
    """
    brut = lire_env("VLLM_GPU_MEMORY_UTIL", "").strip()
    if not brut:
        return None
    try:
        valeur = float(brut.replace(",", "."))
    except ValueError:
        return None
    if not (0.05 <= valeur <= 1.0):
        return None
    return valeur


def decider_util(part, manuel=None):
    """(util vLLM, part ComfyUI, avertissement) : les deux parts font toujours 1,0.

    part : part calculee par le choix du modele (0,6 avec ComfyUI, part_min sinon).
    manuel : valeur du .env, si elle est exploitable.
    """
    if manuel is None:
        return part, round(1.0 - part, 3), None
    if manuel + 1e-9 < part:
        return part, round(1.0 - part, 3), (
            "VLLM_GPU_MEMORY_UTIL=%.3f dans le .env est trop petit pour ce modele (il exige %.3f) : "
            "la valeur calculee est conservee." % (manuel, part))
    return round(manuel, 3), round(1.0 - manuel, 3), None


def telecharger(url, dest, attendu, taille):
    # Telecharge un fichier et verifie son SHA-256 (reprend si partiel).
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.isfile(dest):
        if os.path.getsize(dest) == taille and sha256_cache(dest) == attendu:
            return True
        os.remove(dest)
    part = dest + ".part"
    cmd = ["curl", "-fL", "-C", "-", "--retry", "5", "--retry-delay", "5",
           "--connect-timeout", "30", "-o", part, url]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.isfile(part):
        err("Echec du telechargement : " + os.path.basename(dest))
        return False
    if sha256(part) != attendu:
        err("SHA-256 incorrect pour " + os.path.basename(dest))
        os.remove(part)
        return False
    os.replace(part, dest)
    _noter_cache(dest, attendu)  # verifie a l'instant : inutile de le relire a la prochaine installation
    return True


def deja_la(dest, attendu, taille, sha_alternatif=None):
    """Le fichier est-il deja la, avec la bonne empreinte ?

    sha_alternatif : empreinte acceptée en plus de celle du manifeste. Utilisé pour
    model.safetensors.index.json, que le graft MTP modifie (il doit pointer vers le
    shard de graft) : son empreinte diffère alors du manifeste, sans quoi le fichier
    serait retéléchargé à chaque installation, puis re-grafté.
    """
    if not (os.path.isfile(dest) and os.path.getsize(dest) == taille):
        return False
    s = sha256_cache(dest)
    return s == attendu or (sha_alternatif is not None and s == sha_alternatif)


def verifier_index_poids(cible):
    """Verifie que tous les shards declares par model.safetensors.index.json sont presents.

    Defense contre un manifeste incomplet : le fichier d index du depot fait autorite (il liste
    tous les shards). Sans cette verification, un modele a moitie telecharge pouvait etre annonce
    « pret » — c est exactement ce qui est arrive avec Qwen3.8-27B-NVFP4-QAD (22 shards sur 64
    manquants, plus les fichiers tokenizer : vLLM refusait de demarrer).

    Retourne la liste des shards manquants.
    """
    index = os.path.join(cible, "model.safetensors.index.json")
    if not os.path.isfile(index):
        return []
    try:
        with open(index, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    shards = sorted(set(data.get("weight_map", {}).values()))
    manquants = [s for s in shards if not os.path.isfile(os.path.join(cible, s))]
    if manquants:
        err("Index des poids : %d shard(s) declare(s) mais absent(s) du dossier :" % len(manquants))
        for s in manquants[:6]:
            err("    - " + s)
        if len(manquants) > 6:
            err("    ... et %d autre(s)" % (len(manquants) - 6))
    return manquants


def greffer_mtp(repo, cible):
    """Greffe les tenseurs MTP manquants (checkpoint NVIDIA incomplet).

    Certains checkpoints Qwen3.8 NVFP4 de NVIDIA declarent mtp_num_hidden_layers dans
    config.json mais ne fournissent pas les quatre tenseurs du head MTP. vLLM charge le
    modele sans avertissement, laisse ces poids non initialises : le drafter ne propose
    jamais un bon jeton, l acceptation du decodage speculatif tombe a zero et le debit
    est degrade d un tiers.

    On delega a scripts/graft-mtp-head.py, qui telecharge le shard de graft publie dans
    la revision refs/pr/3 du depot Hugging Face et met l index a jour. Sans impact si le
    modele n a pas de head MTP ou si le graft est deja en place.
    """
    if repo != "nvidia/Qwen3.8-27B-NVFP4-QAD":
        return
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "graft-mtp-head.py")
    if not os.path.isfile(script):
        return
    rc = subprocess.run([sys.executable, script, cible, "--applier"],
                       capture_output=True, text=True)
    for ligne in (rc.stdout or "").splitlines():
        print("    " + ligne, flush=True)
    if rc.returncode != 0:
        warn("Greffe MTP non applique : le decodage speculatif restera inactif.")


def telecharger_modele(repo, data_dir):
    spec = MODELS[repo]
    cible = os.path.join(data_dir, "models", spec["dir"])
    os.makedirs(cible, exist_ok=True)
    info("Modele vLLM : " + repo)
    info("Poids : %.1f Go sur disque dans %s" % (spec["poids_go"], cible))
    a_telecharger = [(n, h, t) for n, (h, t) in sorted(spec["files"].items())
                     if not (os.path.isfile(os.path.join(cible, n)) and os.path.getsize(os.path.join(cible, n)) == t)]
    besoin = sum(t for _, _, t in a_telecharger)
    libre = shutil.disk_usage(cible).free
    if besoin > libre * 0.95:
        err("Espace disque insuffisant : %.1f Go a telecharger, %.1f Go libres." % (besoin / 1e9, libre / 1e9))
        return 1
    echecs = []
    # L index des poids peut avoir ete modifie par le graft MTP : son empreinte
    # differe alors du manifeste. Le sidecar note par le graft permet de l accepter,
    # sans quoi l index serait retelecharge a chaque installation.
    sha_graft = None
    sidecar = os.path.join(cible, '.mtp-graft.sha256')
    if os.path.isfile(sidecar):
        with open(sidecar, encoding='utf-8') as f:
            sha_graft = f.read().strip() or None
    for nom, (attendu, taille) in sorted(spec["files"].items()):
        dest = os.path.join(cible, nom)
        if deja_la(dest, attendu, taille, sha_graft if nom.endswith('.index.json') else None):
            continue
        url = "https://huggingface.co/%s/resolve/main/%s" % (repo, nom)
        if telecharger(url, dest, attendu, taille):
            print("    OK %s (%.1f Mo)" % (nom, taille / 1e6), flush=True)
        else:
            echecs.append(nom)
    if echecs:
        err("%d fichier(s) manquant(s) pour %s" % (len(echecs), repo))
        return 1
    # Le modele n est « pret » que si TOUS les shards declares par l index sont la.
    manquants = verifier_index_poids(cible)
    if manquants:
        err("Modele incomplet : %d shard(s) manquant(s). Relancez le telechargement." % len(manquants))
        return 1
    # Le head MTP peut manquer dans le checkpoint (4 tenseurs). Sans eux, le decodage
    # speculatif ne propose jamais un bon jeton : acceptation a zero et debit degrade.
    greffer_mtp(repo, cible)
    ok("Modele pret : " + cible)
    # Brouillon de decodage speculatif dans un depot separe (Qwen4 : DFlash2).
    draft = spec.get("draft")
    if draft:
        return telecharger_modele(draft, data_dir)
    return 0


# Basalt (https://github.com/jesdga95/basalt, MIT) : moteur principal du modele Qwen4 sur les cartes Blackwell
# (RTX PRO 6000, RTX 50xx, DGX Spark : capacite de calcul >= 12.0). Demarrage ~25 s, ~2,4x moins de VRAM, 2,3 a 2,5x
# plus rapide que SGLang (docs/BASALT.md). Le pack est un seul fichier, a empreinte verifiee.
# Sur les autres cartes (Hopper, Ada, Ampere, B200 : capacite < 12.0) on garde SGLang. MOTEUR_CHAT=sglang|basalt force.
BASALT_DEPOT = "jesdga/Qwen4-35B-A3B-Basalt"
BASALT_PACK = "Qwen4-35B-A3B-NVFP4.basalt"
BASALT_PACK_SHA256 = "09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0"
BASALT_PACK_TAILLE = 34384266513


def capacite_calcul():
    # Capacite de calcul CUDA de la premiere carte (12.0 = Blackwell station de travail), None si inconnue.
    r = subprocess.run(["nvidia-smi", "--query-gpu=compute_cap", "--format=csv,noheader"],
                       capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        try:
            return float(r.stdout.strip().splitlines()[0])
        except ValueError:
            pass
    return None


def choisir_moteur(famille):
    """'basalt' ou 'sglang' pour la famille qwen4 ; None pour les autres familles (vLLM)."""
    if famille != "qwen4":
        return None
    voulu = lire_env("MOTEUR_CHAT", "auto").strip().lower()
    if voulu in ("sglang", "basalt"):
        return voulu
    cc = capacite_calcul()
    return "basalt" if (cc is not None and cc >= 12.0 and arch_machine() == "amd64") else "sglang"


def preparer_basalt(data_dir, telecharger_pack=True):
    # Pack du modele (verifie par SHA-256) et configuration initiale. Une config deja la n'est jamais ecrasee :
    # ./stack basalt qwen4|flash la gere ensuite.
    config = os.path.join(data_dir, "basalt", "basalt_config.json")
    if not os.path.isfile(config):
        os.makedirs(os.path.dirname(config), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, "config", "basalt", "qwen4.json"), config)
        ok("Configuration Basalt ecrite : " + config)
    if not telecharger_pack:
        return 0
    dest = os.path.join(data_dir, "models", "basalt", BASALT_PACK)
    if deja_la(dest, BASALT_PACK_SHA256, BASALT_PACK_TAILLE):
        ok("Pack Basalt deja la : " + BASALT_PACK)
        return 0
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    libre = shutil.disk_usage(os.path.dirname(dest)).free
    if BASALT_PACK_TAILLE > libre * 0.95:
        err("Espace disque insuffisant : %.1f Go a telecharger, %.1f Go libres." % (BASALT_PACK_TAILLE / 1e9, libre / 1e9))
        return 1
    info("Pack Basalt : %.1f Go (%s)" % (BASALT_PACK_TAILLE / 1e9, BASALT_DEPOT))
    url = "https://huggingface.co/%s/resolve/main/%s" % (BASALT_DEPOT, BASALT_PACK)
    if not telecharger(url, dest, BASALT_PACK_SHA256, BASALT_PACK_TAILLE):
        return 1
    ok("Pack Basalt pret : " + dest)
    return 0


def appliquer_profil(famille, moteur=None):
    # Un seul serveur de chat NVIDIA a la fois :
    #   qwen38 -> conteneur communautaire (service vllm-b12x)
    #   qwen4  -> Basalt sur Blackwell (service basalt), sinon SGLang (service sglang) ; les deux repondent
    #             sous le nom reseau « vllm »
    #   autres -> service vllm
    profils = [p.strip() for p in lire_env("COMPOSE_PROFILES", "").split(",") if p.strip()]
    cible = {"qwen38": "vllm-b12x", "qwen4": moteur or "sglang"}.get(famille, "vllm")
    serveurs = {"vllm", "vllm-b12x", "sglang", "basalt"}
    nouveau = [cible if p in serveurs else p for p in profils]
    if cible not in nouveau:
        nouveau.insert(0, cible)
    ecrire_env("COMPOSE_PROFILES", ",".join(dict.fromkeys(nouveau)))
    # llama.cpp et un autre vLLM ne doivent pas tourner en meme temps.
    return cible


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vram-gb", type=nombre, help="VRAM de la carte en Go decimaux (detectee sinon)")
    # Le contexte vient de VLLM_MAX_MODEL_LEN (.env) : une valeur choisie par l'utilisateur n'est plus ecrasee.
    try:
        ctx_env = int(lire_env("VLLM_MAX_MODEL_LEN", str(CTX_PAR_DEFAUT)))
    except ValueError:
        ctx_env = CTX_PAR_DEFAUT
    ap.add_argument("--ctx", type=int, default=ctx_env, help="longueur de contexte visee (defaut : VLLM_MAX_MODEL_LEN du .env, sinon %d)" % CTX_PAR_DEFAUT)
    ap.add_argument("--seqs", type=int, default=REQUETES_PAR_DEFAUT, help="requetes concurrentes")
    ap.add_argument("--no-comfyui", action="store_true", help="suppose ComfyUI absent")
    ap.add_argument("--comfyui", action="store_true", help="suppose ComfyUI actif")
    ap.add_argument("--all", action="store_true", help="telecharge tous les modeles (tests)")
    ap.add_argument("--dry-run", action="store_true", help="indique le modele retenu, sans telecharger ni ecrire")
    ap.add_argument("--select", action="store_true", help="choisit le modele et ecrit le .env, sans telecharger")
    ap.add_argument("--reverifier", action="store_true", help="recalcule toutes les empreintes (ignore le cache)")
    args = ap.parse_args()
    global REVERIFIER
    REVERIFIER = args.reverifier

    data_dir = lire_env("DATA_DIR", "./data")
    if not os.path.isabs(data_dir):
        data_dir = os.path.join(ROOT, data_dir)
    os.makedirs(os.path.join(data_dir, "models"), exist_ok=True)

    if args.all:
        rc = 0
        for repo in MODELS:
            rc = rc or telecharger_modele(repo, data_dir)
        return rc

    vram = args.vram_gb if args.vram_gb else vram_go(fallback_tier=lire_env("GPU_TIER", "L"))
    if not vram:
        warn("VRAM de la carte inconnue : estimation d apres le palier GPU_TIER du .env")
        palier = lire_env("GPU_TIER", "L").upper()
        vram = {"S": 8.0, "M": 16.0, "L": 60.0}.get(palier, 16.0)
    comfyui = True if args.comfyui else (False if args.no_comfyui else comfyui_actif())

    info("VRAM : %.1f Go, ComfyUI %s" % (vram, "actif" if comfyui else "absent"))
    arch = arch_machine()
    # Un modele deja configure dans .env est conserve s il tient : une reinstallation ne doit
    # jamais changer de modele, de profil ni de part VRAM sans que l utilisateur le demande.
    repo = ctx = part = None
    conserve = lire_env("VLLM_MODEL_DIR", "").strip()
    repo_conserve = next((r for r, m in MODELS.items() if m["dir"] == conserve), None)
    if repo_conserve and not args.all and compatible(repo_conserve, arch):
        p = part_vllm(repo_conserve, comfyui)
        if vram_requise_go(repo_conserve, args.ctx, args.seqs) <= vram * p:
            repo, ctx, part = repo_conserve, args.ctx, p
            info("Modele deja choisi dans .env conserve : %s" % conserve)
    # Palier XL : carte >= 80 Go avec ComfyUI. Contexte et simultanes choisis par le client (.env) sont respectes ;
    # les valeurs par defaut du depot (32 768 / 3) sont remplacees par celles du palier.
    xl = comfyui and vram >= XL_VRAM_MIN_GO and compatible(XL_REPO, arch) and repo in (None, XL_REPO)
    if xl:
        repo = XL_REPO
        ctx = args.ctx if args.ctx > CTX_PAR_DEFAUT else XL_CTX
        seqs_env = lire_env("VLLM_MAX_NUM_SEQS", "").strip()
        args.seqs = int(seqs_env) if seqs_env.isdigit() and int(seqs_env) != REQUETES_PAR_DEFAUT else XL_SEQS
        manuel = part_manuelle()
        part = manuel if manuel and abs(manuel - 0.6) > 1e-9 else XL_PART  # 0,6 = valeur par defaut du depot
        info("Palier XL (%.0f Go) : Qwen4, %d requetes simultanees, contexte %d, %.0f %% de la carte" % (vram, args.seqs, ctx, part * 100))
    if repo is None:
        repo, ctx, part = choisir(vram, args.ctx, args.seqs, comfyui, arch=arch)
    info("Architecture : %s" % arch)
    if not repo:
        err("Aucun modele ne tient sur %.1f Go de VRAM%s." % (vram, " (ComfyUI actif : vLLM n a que 60 %)" if comfyui else ""))
        err("Le backend vLLM n est pas possible sur cette carte : utilisez llama.cpp (--no-gpu).")
        return 1

    spec = MODELS[repo]
    info("Modele retenu : %s (%.1f Go sur disque, %.1f Go en VRAM, contexte %d, %d requetes concurrentes)" % (repo, spec["poids_go"], spec["vram_go"], ctx, args.seqs))
    if xl:
        info("Budget vLLM : %.1f Go (%.1f %% de la carte) ; cache KV commun a toutes les requetes (mesure : ~744 000 tokens a 85,6 Go)" % (vram * part, part * 100))
    else:
        info("VRAM requise : %.1f Go / budget %.1f Go (%.1f %% de la carte)" % (vram_requise_go(repo, ctx, args.seqs), vram * part, part * 100))
    if args.dry_run:
        return 0
    # --select : on ecrit la configuration sans telecharger les poids.
    rc = 0
    moteur = choisir_moteur(spec["family"])
    if moteur == "basalt":
        info("Moteur de chat : Basalt (carte Blackwell) ; le pack remplace les poids SGLang")
        rc = preparer_basalt(data_dir, telecharger_pack=not args.select)
    elif not args.select:
        rc = telecharger_modele(repo, data_dir)
    if rc == 0:
        ecrire_env("VLLM_MODEL_DIR", spec["dir"])
        ecrire_env("VLLM_FAMILY", spec["family"])
        if ctx < args.ctx:
            warn("Contexte demande %d tokens trop grand pour cette carte : %d retenu (modele %s). "
                 "Pour un autre compromis, ajustez VLLM_MAX_MODEL_LEN dans .env." % (args.ctx, ctx, spec["dir"]))
        ecrire_env("VLLM_MAX_MODEL_LEN", str(ctx))
        # Les deux parts (vLLM / ComfyUI) sont ecrites ensemble : elles doivent toujours faire 1,0.
        # Un reglage manuel de VLLM_GPU_MEMORY_UTIL dans le .env est respecte s il est compatible.
        if xl:
            ecrire_env("VLLM_MAX_NUM_SEQS", str(args.seqs))
            util, part_comfyui, avert = part, round(1.0 - part, 3), None
        else:
            util, part_comfyui, avert = decider_util(part if part > 0.6 else 0.6, part_manuelle())
        if avert:
            warn(avert)
        ecrire_env("VLLM_GPU_MEMORY_UTIL", "%.3f" % util)
        ecrire_env("VLLM_COMFYUI_VRAM_SHARE", "%.3f" % part_comfyui)
        service = appliquer_profil(spec["family"], moteur)
        ok("VLLM_MODEL_DIR=%s, famille %s, service %s, vLLM %.1f %% / ComfyUI %.1f %% de la carte (ecrits dans .env)"
           % (spec["dir"], spec["family"], service, util * 100, part_comfyui * 100))
    return rc


if __name__ == "__main__":
    sys.exit(main())