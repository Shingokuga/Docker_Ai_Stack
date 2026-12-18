#!/usr/bin/env python3
"""create-webui-tools.py — Cree dans Open WebUI un outil par service ACTIF de la stack.

Enchaine apres install.sh (et relancable : ./stack outils). Idempotent :
- un outil existant est mis a jour (le code suit le depot) ;
- les valves deja renseignees par l'administrateur ne sont PAS ecrasees (seules les valves vides
  sont remplies depuis .env) ; les valves listees dans "refresh" sont toujours recalculees ;
- les outils sont partages en lecture avec tous les utilisateurs, sauf ceux marques « acces: admin » dans le
  manifeste (Docker, LiteLLM, S3, n8n... : ils exposent l'infrastructure ou des donnees de tous les comptes),
  lisibles par les seuls administrateurs (Open WebUI les retire alors des agents pour les autres comptes) ;
  les droits passent par /tools/id/<id>/access/update (la mise a jour d'un outil ignore access_grants) ; ils sont rattaches aux agents par
  create-webui-agents.py (et retires du modele principal, qui n'a pas de prompt d'orchestration) ;
- les fonctions (filtres, actions) sont activees et rendues globales.

Sources : openwebui-tools/*.py (un fichier par outil) + openwebui-tools/manifest.json.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS_DIR = os.path.join(ROOT, "openwebui-tools")
MAIN_MODEL_ID = "chat"
ONLY = [a for a in sys.argv[1:] if not a.startswith("-")]


def info(m): print("ℹ  " + m)
def ok(m): print("✅ " + m)
def warn(m): print("⚠️  " + m)
def err(m): print("❌ " + m, file=sys.stderr)


def read_env():
    env = {}
    with open(os.path.join(ROOT, ".env"), encoding="utf-8") as f:
        for ligne in f:
            ligne = ligne.rstrip("\n")
            if ligne and not ligne.startswith("#") and "=" in ligne:
                k, v = ligne.split("=", 1)
                env[k] = v
    # INSTANCE_ROLE : proprietaire (defaut, ton instance) ou client (instance d'un client, dont un compte peut etre
    # admin et donc lire les valves). Voir instance_client() et SECRETS_PROPRIETAIRE.
    env["INSTANCE_ROLE"] = (env.get("INSTANCE_ROLE") or "proprietaire").strip().lower()
    # Cle LiteLLM utilisee par Open WebUI et ses outils : celle de l'instance (./stack cle-instance), sinon la maitre
    # (jamais la maitre sur une instance client).
    env["LITELLM_CLE_OI"] = env.get("LITELLM_INSTANCE_KEY") or (
        "" if env["INSTANCE_ROLE"] == "client" else env.get("LITELLM_MASTER_KEY", ""))
    env["INSTANCE_NOM"] = env.get("INSTANCE_NOM") or "principale"
    # adresse publique d'Open WebUI (liens de partage dans les signalements)
    env["URL_PUBLIQUE_OI"] = env.get("WEBUI_URL_PUBLIC") or "https://chat-ai.%s%s" % (env.get("BASE_DOMAIN") or "local", env.get("HTTPS_PORT_SUFFIX", ""))
    return env


# Secrets du proprietaire de la stack : jamais ecrits dans une valve d'une instance client (un admin de l'instance
# lit les valves en clair, meme masquees a l'ecran).
SECRETS_PROPRIETAIRE = {"LITELLM_MASTER_KEY", "QDRANT_API_KEY", "N8N_API_KEY", "PORTAINER_API_KEY", "S3_ROOT_USER",
                        "S3_ROOT_PASSWORD", "LANGFUSE_INIT_PROJECT", "LANGFUSE_INIT_PROJECT_SECRET_KEY",
                        "LANGFUSE_INIT_PROJECT_PUBLIC_KEY", "POSTGRES_PASSWORD", "WEBUI_SECRET_KEY"}


def instance_client(env):
    return env.get("INSTANCE_ROLE") == "client"


def retirer_cle_maitre(api, ep, t, env):
    """Valves d'un outil installe mais ignore : une valve sur la cle maitre passe a la cle d'instance (ou est videe
    sur une instance client)."""
    maitre = env.get("LITELLM_MASTER_KEY")
    if not maitre:
        return
    code, actuelles = api.call("GET", ep + "/id/" + t["id"] + "/valves")
    if code != 200 or not isinstance(actuelles, dict):
        return
    nouvelles = {k: (env.get("LITELLM_CLE_OI", "") if v == maitre else v) for k, v in actuelles.items()}
    if nouvelles != actuelles:
        api.call("POST", ep + "/id/" + t["id"] + "/valves/update", nouvelles)


def compose(*args):
    return subprocess.run(
        ["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", *args],
        cwd=ROOT, capture_output=True, text=True,
    )


def _instance_test():
    """(env, cid) si STACK=test : cid = conteneur de l'instance de test, resolu par NOM (autre projet compose),
    avec le meme verrou echec-ferme que scripts/webui_common.py (projet attendu impose). Sinon ({}, None) :
    comportement exact precedent (checkout prod, projet compose de base)."""
    try:
        with open(os.path.join(ROOT, ".env"), encoding="utf-8") as f:
            env = dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l and not l.startswith("#"))
    except OSError:
        return {}, None
    if (env.get("STACK", "") or "").strip().lower() != "test":
        return env, None
    nom = env.get("TEST_OWUI_CONTAINER", "ustack-owui-test")
    cid = subprocess.run(["docker", "ps", "-q", "-f", "name=^" + nom + "$"], capture_output=True, text=True).stdout.split()
    if not cid:
        return env, None
    proj = subprocess.run(["docker", "inspect", "-f", '{{ index .Config.Labels "com.docker.compose.project" }}', cid[0]],
                          capture_output=True, text=True).stdout.strip()
    if proj not in {"ustack-owui-test", env.get("TEST_OWUI_PROJECT", "ustack-owui-test")}:
        err("STACK=test actif mais le conteneur « " + nom + " » est du projet « " + (proj or "(inconnu)")
            + " » (attendu : ustack-owui-test) : refus (verrou echec-ferme).")
        raise SystemExit(1)
    return env, cid[0]


def active_services():
    actifs = set(compose("ps", "--services", "--status", "running").stdout.split())
    # Machine de test (STACK=test) : l'Open WebUI cible est l'instance de test (autre projet compose) ;
    # on la considere active si son conteneur tourne (mememe logique que scripts/webui_common.py).
    _env_t, _cid_t = _instance_test()
    if _cid_t:
        actifs.add("open-webui")
    # Instance client (./stack client) : les services GPU et de recherche sont ceux du proprietaire, dans SON projet
    # compose. SERVICES_PARTAGES (liste) et PROPRIETAIRE_DIR sont ecrits dans le .env du client.
    try:
        with open(os.path.join(ROOT, ".env"), encoding="utf-8") as f:
            env = dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l and not l.startswith("#"))
    except OSError:
        env = {}
    partages = [s for s in (env.get("SERVICES_PARTAGES") or "").split(",") if s]
    if partages and env.get("PROPRIETAIRE_DIR"):
        r = subprocess.run(["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", "ps", "--services",
                            "--status", "running"], cwd=env["PROPRIETAIRE_DIR"], capture_output=True, text=True)
        actifs |= set(r.stdout.split()) & set(partages)
    return actifs


def config_taches(api):
    """Config des appels caches du modele (titres, etiquettes, suivis...) : (chemin, config) ou (None, None).
    Open WebUI 0.14 l'a deplacee de /api/v1/tasks/config vers /api/v1/system_model/config (/api/v1/tasks sert
    desormais aux taches des dossiers) ; on essaie la nouvelle adresse puis l'ancienne (0.13.x)."""
    for chemin in ("/api/v1/system_model/config", "/api/v1/tasks/config"):
        try:
            st, conf = api.call("GET", chemin)
        except (ValueError, urllib.error.URLError, OSError):  # 0.14 : page HTML (JSON invalide) a l'ancienne adresse
            continue
        if st == 200 and isinstance(conf, dict) and "ENABLE_TITLE_GENERATION" in conf:
            return chemin, conf
    return None, None


def container_ip(service):
    cid = compose("ps", "-q", service).stdout.split()
    if not cid:
        # STACK=test : l'Open WebUI cible est l'instance de test (autre projet compose), resolu par nom de
        # conteneur (verrou echec-ferme dans _instance_test). Jamais le conteneur « open-webui » de la prod.
        _env_t, _cid_t = _instance_test()
        if _cid_t and service == "open-webui":
            cid = [_cid_t]
    if not cid:
        # Instance client : le service partage tourne dans le projet du proprietaire (PROPRIETAIRE_DIR, .env du client)
        try:
            with open(os.path.join(ROOT, ".env"), encoding="utf-8") as f:
                proprio = dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l and not l.startswith("#")).get("PROPRIETAIRE_DIR")
        except OSError:
            proprio = None
        if proprio and os.path.isdir(proprio):
            cid = subprocess.run(["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", "ps", "-q", service],
                                 cwd=proprio, capture_output=True, text=True).stdout.split()
    if not cid:
        return None
    r = subprocess.run(
        ["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", cid[0]],
        capture_output=True, text=True,
    )
    return (r.stdout.split() or [None])[0]  # une IP par reseau : la premiere suffit (joignable depuis l hote)


class WebUI:
    def __init__(self, base, token):
        self.base, self.token = base, token

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base + path, data=data, method=method,
            headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                raw = r.read().decode("utf-8", "replace")
                return r.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                return e.code, json.loads(raw)
            except ValueError:
                return e.code, {"detail": raw[:300]}
        except (urllib.error.URLError, OSError) as e:
            return 0, {"detail": str(e)}


def login(base, email, password):
    """Open WebUI limite les connexions (429) : on patiente et on reessaie plutot que d'echouer."""
    import time
    for essai in range(8):
        req = urllib.request.Request(
            base + "/api/v1/auths/signin", method="POST",
            data=json.dumps({"email": email, "password": password}).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())["token"]
        except urllib.error.HTTPError as e:
            if e.code != 429 or essai == 7:
                raise
            info("Open WebUI limite les connexions (429) : nouvel essai dans 30 s...")
            time.sleep(30)


def resolve(valeur, env, active, manifest):
    """env:VAR | env:VAR?defaut | tpl:...{VAR}... | special:health | litteral"""
    if valeur == "special:health":
        svc = {lab: url for name, (lab, url) in manifest["health_services"].items() if name in active}
        return json.dumps(svc)
    if valeur.startswith("env:"):
        # env:VAR  ou  env:VAR?defaut (valeur par defaut si la variable est absente ou vide du .env)
        nom, _, defaut = valeur[4:].partition("?")
        return env.get(nom) or defaut
    if valeur.startswith("tpl:"):
        out = valeur[4:]
        for k, v in env.items():
            out = out.replace("{" + k + "}", v)
        return out
    return valeur


def map_valves(tool_id, valves, env):
    """Mapper les variables d'Open WebUI vers .env (WEBUI_<TOOL_ID>_<VALVE>)"""
    if not valves:
        return valves
    mapped = {}
    for k, v in valves.items():
        if isinstance(v, str) and v.startswith("env:"):
            # Format standard : env:VAR_NAME
            mapped[k] = env.get(v[4:], "")
        else:
            # Mapper vers .env : WEBUI_<TOOL_ID>_<VALVE>
            env_key = f"WEBUI_{tool_id.upper()}_{k.upper()}"
            mapped[k] = env.get(env_key, v if isinstance(v, str) else str(v))
    return mapped


IMAGE_CONNECTION_ID = "comfyui-qwen"
# Ou Open WebUI ecrit chaque valeur dans comfyui/workflows/text-to-image.json (meme workflow que l'outil
# comfyui_images : MiniMax H3 Image). Le prompt et la taille vont dans le noeud de conditionnement (la taille
# remplace le selecteur de resolution) ; pas de lot (n) : le workflow produit une image.
# L'identifiant « comfyui-qwen » est conserve (historique) pour ne pas orpheliner la connexion existante.
IMAGE_NODES = [
    {"type": "prompt", "key": "prompt", "node_ids": ["5"]},
    {"type": "width", "key": "width", "node_ids": ["5"]},
    {"type": "height", "key": "height", "node_ids": ["5"]},
    {"type": "seed", "key": "seed", "node_ids": ["7"]},
]
# Edition (comfyui/workflows/image-edit-2511.json, Qwen-Image-Edit-2511) : Open WebUI envoie l'image a ComfyUI
# et met son nom dans le LoadImage 41 ; l'instruction va dans l'encodeur positif.
EDIT_NODES = [
    {"type": "image", "key": "image", "node_ids": ["41"]},
    {"type": "prompt", "key": "prompt", "node_ids": ["151"]},
    {"type": "seed", "key": "seed", "node_ids": ["169"]},
]


def desactiver_generation_images(api, problemes):
    """Module Images non installe : la connexion ComfyUI de la stack est retiree des reglages Images (le bouton
    « Image » du chat disparait), les connexions ajoutees a la main restent."""
    code, conf = api.call("GET", "/api/v1/images/config")
    if code != 200 or not isinstance(conf, dict):
        return
    autres = [c for c in (conf.get("IMAGE_CONNECTIONS") or []) if c.get("id") != IMAGE_CONNECTION_ID]
    if len(autres) == len(conf.get("IMAGE_CONNECTIONS") or []) and not (conf.get("ENABLE_IMAGE_GENERATION") and not autres):
        return
    corps = dict(conf, IMAGE_CONNECTIONS=autres)
    if not autres:
        corps.update(ENABLE_IMAGE_GENERATION=False, ENABLE_IMAGE_EDIT=False)
    for cle in ("IMAGE_GENERATION_DEFAULT_MODEL", "IMAGE_EDIT_DEFAULT_MODEL"):
        if str(corps.get(cle) or "").startswith(IMAGE_CONNECTION_ID + ":"):
            corps[cle] = ""
    code, rep = api.call("POST", "/api/v1/images/config/update", corps)
    if code != 200:
        problemes.append(("generation d'images", "desactivation refusee (" + str(code) + ")"))
    else:
        info("Module Images non installe : generation d'images native retiree")


def configurer_generation_images(api, env, problemes):
    """Reglages admin > Images : generation native d'Open WebUI branchee sur ComfyUI / MiniMax H3 Image.

    Une connexion « comfyui-qwen » (recreee a l'identique a chaque passage : le depot fait foi), sans
    modele impose (le workflow fixe le modele). Modification d'image : sauf si COMFYUI_IMAGE_EDIT=false
    (modeles Qwen-Image-Edit-2511 telecharges par ./stack modele-image), avec image-edit-2511.json."""
    chemin = os.path.join(ROOT, "comfyui", "workflows", "text-to-image.json")
    try:
        with open(chemin, encoding="utf-8") as f:
            workflow = json.load(f)
    except (OSError, ValueError) as e:
        problemes.append(("generation d'images", "workflow illisible (" + str(e) + ")"))
        return
    manquants = [n for noeud in IMAGE_NODES for n in noeud["node_ids"] if n not in workflow]
    if manquants:
        problemes.append(("generation d'images", "noeuds absents du workflow : " + ", ".join(manquants)))
        return
    edition = str(env.get("COMFYUI_IMAGE_EDIT", "true")).lower() == "true"
    workflow_edition = None
    if edition:
        try:
            with open(os.path.join(ROOT, "comfyui", "workflows", "image-edit-2511.json"), encoding="utf-8") as f:
                workflow_edition = json.load(f)
        except (OSError, ValueError) as e:
            problemes.append(("edition d'images", "workflow illisible (" + str(e) + ")"))
            edition = False
    code, conf = api.call("GET", "/api/v1/images/config")
    if code != 200 or not isinstance(conf, dict):
        problemes.append(("generation d'images", "configuration illisible (" + str(code) + ")"))
        return
    connexion = {
        "id": IMAGE_CONNECTION_ID, "name": "MiniMax H3 Image (ComfyUI)", "type": "comfyui",
        "url": env.get("COMFYUI_BASE_URL") or "http://comfyui:8188", "key": env.get("COMFYUI_PORTE_KEY") or "",
        "config": {"enable": True, "auth_type": "none",
                   "capabilities": {"image_generation": True, "image_edit": edition},
                   "model_ids": [], "size": "1024x1024",
                   "workflow": json.dumps(workflow, ensure_ascii=False), "nodes": IMAGE_NODES},
    }
    if edition:
        connexion["config"]["edit_workflow"] = json.dumps(workflow_edition, ensure_ascii=False)
        connexion["config"]["edit_nodes"] = EDIT_NODES
    autres = [c for c in (conf.get("IMAGE_CONNECTIONS") or []) if c.get("id") != IMAGE_CONNECTION_ID]
    defaut = conf.get("IMAGE_GENERATION_DEFAULT_MODEL") or ""
    if not defaut or defaut.split(":", 1)[0] not in {c.get("id") for c in autres}:
        defaut = IMAGE_CONNECTION_ID + ":"
    corps = dict(conf, ENABLE_IMAGE_GENERATION=True, IMAGE_GENERATION_DEFAULT_MODEL=defaut,
                 IMAGE_CONNECTIONS=autres + [connexion])
    corps.setdefault("ENABLE_IMAGE_PROMPT_GENERATION", False)
    corps["ENABLE_IMAGE_EDIT"] = edition
    if edition:
        defaut_edit = corps.get("IMAGE_EDIT_DEFAULT_MODEL") or ""
        if not defaut_edit or defaut_edit.split(":", 1)[0] not in {c.get("id") for c in autres}:
            corps["IMAGE_EDIT_DEFAULT_MODEL"] = IMAGE_CONNECTION_ID + ":"
    code, rep = api.call("POST", "/api/v1/images/config/update", corps)
    if code != 200:
        problemes.append(("generation d'images", "configuration refusee (" + str(code) + ") : "
                          + str((rep or {}).get("detail", rep))[:200]))
        return
    ok("Generation d'images native activee : ComfyUI / MiniMax H3 Image (" + connexion["url"] + ")"
       + (" ; modification d'image : Qwen-Image-Edit-2511" if edition else " ; modification d'image desactivee (COMFYUI_IMAGE_EDIT)"))


def main():
    env = read_env()
    with open(os.path.join(TOOLS_DIR, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)

    if instance_client(env) and not env.get("LITELLM_INSTANCE_KEY"):
        err("INSTANCE_ROLE=client sans LITELLM_INSTANCE_KEY : la cle maitre LiteLLM finirait chez le client. "
            "Lance d'abord ./stack cle-instance.")
        return 1

    active = active_services()
    if "open-webui" not in active:
        err("Open WebUI n'est pas demarre : outils non crees. Relance ./stack outils plus tard.")
        return 1
    ip = container_ip("open-webui")
    if not ip:
        err("Adresse du conteneur open-webui introuvable.")
        return 1
    base = "http://" + ip + ":8080"
    try:
        token = login(base, env.get("WEBUI_ADMIN_EMAIL", ""), env.get("WEBUI_ADMIN_PASSWORD", ""))
    except (urllib.error.URLError, KeyError, ValueError, OSError) as e:
        err("Connexion a Open WebUI impossible (" + str(e) + "). Verifie WEBUI_ADMIN_EMAIL / WEBUI_ADMIN_PASSWORD.")
        return 1
    api = WebUI(base, token)

    # Open WebUI v0.13.5 : /api/v1/functions/ pour filters et actions,
    # /api/v1/tools/ pour les tools
    def endpoint_for(t):
        typ = t.get("type", "tool")
        if typ in ("filter", "action", "pipe"):
            return "/api/v1/functions"
        else:
            return "/api/v1/tools"
    
    # Récupérer les existants sur les 2 endpoints
    ids_existants = set()
    for ep in ["/api/v1/tools/", "/api/v1/functions/"]:
        code, existants = api.call("GET", ep)
        if code == 200 and isinstance(existants, list):
            ids_existants.update(t["id"] for t in existants)

    info("Services actifs : " + ", ".join(sorted(s for s in active if not s.endswith("-init"))))
    crees, majs, ignores, problemes, ids_actifs = [], [], [], [], []
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import modules as _modules
        exclus_modules = _modules.outils_exclus()
    except (ImportError, OSError, ValueError) as e:
        warn("modules : catalogue illisible (" + str(e) + "), aucun outil exclu")
        exclus_modules = set()

    for t in manifest["tools"]:
        if ONLY and t["id"] not in ONLY:
            continue
        manquants = [s for s in t["requires"] if s not in active]
        if instance_client(env) and t.get("acces") == "admin":
            # outils d'administration (Docker, LiteLLM, S3, Langfuse...) : jamais sur une instance client
            if t["id"] in ids_existants:
                code, _ = api.call("DELETE", endpoint_for(t) + "/id/" + t["id"] + "/delete")
                ignores.append((t["name"], "instance client : outil d'administration supprime" if code == 200
                                else "instance client : suppression refusee (" + str(code) + ")"))
            else:
                ignores.append((t["name"], "instance client : outil d'administration non installe"))
            continue
        if t["id"] in exclus_modules:
            # outil d'un module non installe (./stack modules) : retire s'il existait
            if t["id"] in ids_existants:
                code, _ = api.call("DELETE", endpoint_for(t) + "/id/" + t["id"] + "/delete")
                ignores.append((t["name"], "module non installe : outil supprime" if code == 200 else "module non installe : suppression refusee (" + str(code) + ")"))
            else:
                ignores.append((t["name"], "module non installe"))
            continue
        drapeau = t.get("si_env")
        if drapeau and str(env.get(drapeau, "true")).strip().lower() == "false":
            if t["id"] in ids_existants:
                code, _ = api.call("DELETE", endpoint_for(t) + "/id/" + t["id"] + "/delete")
                ignores.append((t["name"], drapeau + "=false : outil supprime" if code == 200 else drapeau + "=false : suppression refusee (" + str(code) + ")"))
            else:
                ignores.append((t["name"], drapeau + "=false"))
            continue
        if manquants:
            ignores.append((t["name"], "service inactif : " + ", ".join(manquants)))
            if t["id"] in ids_existants:
                # outil deja installe mais service arrete : on retire quand meme la cle maitre de ses valves
                retirer_cle_maitre(api, endpoint_for(t), t, env)
            continue
        with open(os.path.join(TOOLS_DIR, t["file"]), encoding="utf-8") as f:
            source = f.read()
        ep = endpoint_for(t)
        droits = [] if t.get("acces") == "admin" else [{"principal_type": "user", "principal_id": "*", "permission": "read"}]
        corps = {
            "id": t["id"], "name": t["name"], "content": source,
            "meta": {"description": t["description"]},
            "access_grants": droits,
        }
        if t["id"] in ids_existants:
            code, rep = api.call("POST", ep + "/id/" + t["id"] + "/update", corps)
            verbe = "mis a jour"
        else:
            code, rep = api.call("POST", ep + "/create", corps)
            verbe = "cree"
        if code != 200 or not isinstance(rep, dict) or "id" not in rep:
            problemes.append((t["name"], "creation refusee (" + str(code) + ") : " + str((rep or {}).get("detail", rep))[:200]))
            continue
        if ep == "/api/v1/tools":
            code, rep_d = api.call("POST", ep + "/id/" + t["id"] + "/access/update", {"access_grants": droits})
            if code != 200:
                problemes.append((t["name"], "droits non poses (" + str(code) + ") : " + str((rep_d or {}).get("detail", rep_d))[:160]))
            elif not droits:
                info("« " + t["name"] + " » : administrateurs seulement")

        # valves : on ne remplit que les valves vides, sauf celles marquees "refresh"
        code, actuelles = api.call("GET", ep + "/id/" + t["id"] + "/valves")
        actuelles = actuelles if (code == 200 and isinstance(actuelles, dict)) else {}
        nouvelles, vides = dict(actuelles), []
        if instance_client(env):
            # une valve qui contiendrait deja un secret du proprietaire (instance convertie) est videe
            secrets = {env[k] for k in SECRETS_PROPRIETAIRE if env.get(k)}
            nouvelles = {k: ("" if v in secrets else v) for k, v in nouvelles.items()}
        for cle, brut in t.get("valves", {}).items():
            # Mapper vers .env : WEBUI_<TOOL_ID>_<VALVE>
            env_key = f"WEBUI_{t['id'].upper()}_{cle.upper()}"
            valeur = env.get(env_key, "")
            if not valeur:
                valeur = resolve(brut, env, active, manifest)
            if instance_client(env) and isinstance(brut, str) and (
                    (brut.startswith("env:") and brut[4:] in SECRETS_PROPRIETAIRE)
                    or any("{" + k + "}" in brut for k in SECRETS_PROPRIETAIRE)):
                problemes.append((t["name"], "valve " + cle + " : secret du proprietaire, non ecrit (instance client)"))
                continue
            # Si la valeur est vide, on ne l'ajoute pas (l'outil utilisera son default)
            if not valeur:
                continue
            # Migration : une valve encore sur la cle maitre passe a la cle d'instance.
            migration = brut == "env:LITELLM_CLE_OI" and actuelles.get(cle) == env.get("LITELLM_MASTER_KEY") != valeur
            if cle in t.get("refresh", []) or actuelles.get(cle) in (None, "") or migration:
                nouvelles[cle] = valeur
        if nouvelles != actuelles:
            code, _ = api.call("POST", ep + "/id/" + t["id"] + "/valves/update", nouvelles)
            if code != 200:
                problemes.append((t["name"], "valves non enregistrees (" + str(code) + ")"))
        (crees if verbe == "cree" else majs).append(t["name"])
        ids_actifs.append(t["id"])
        if vides:
            problemes.append((t["name"], "valve(s) sans valeur dans .env : " + ", ".join(vides)))

    # Fonctions (filtres et actions) : Open WebUI les cree INACTIVES. Une fonction inactive n'existe
    # pour aucun modele. On les active et on les rend globales (filtre applique a tous les modeles,
    # boutons d'action sous chaque reponse). Les routes /toggle inversent l'etat : on lit d'abord.
    fonctions = [t["id"] for t in manifest["tools"] if t.get("type") in ("filter", "action", "pipe") and t["id"] in ids_actifs]
    pipes = {t["id"] for t in manifest["tools"] if t.get("type") == "pipe"}
    if fonctions:
        code, liste = api.call("GET", "/api/v1/functions/")
        etat = {f["id"]: f for f in (liste if isinstance(liste, list) else (liste or {}).get("items", []))}
        for fid in fonctions:
            f = etat.get(fid) or {}
            # un pipe est un modele : actif, jamais « global » (ce reglage concerne filtres et actions)
            for champ, route in ((("is_active", "/toggle"),) if fid in pipes else (("is_active", "/toggle"), ("is_global", "/toggle/global"))):
                if f.get(champ):
                    continue
                code, rep = api.call("POST", "/api/v1/functions/id/" + fid + route)
                if code != 200 or not (rep or {}).get(champ):
                    problemes.append((fid, champ + " non active (" + str(code) + ")"))
        ok(str(len(fonctions)) + " fonction(s) actives et globales : " + ", ".join(fonctions))

    if "comfyui_images" in exclus_modules:
        desactiver_generation_images(api, problemes)
    elif "comfyui" in active and (not ONLY or "comfyui_images" in ONLY):
        configurer_generation_images(api, env, problemes)

    # Le modele principal (« Mon agent principal ») n'est PAS un orchestrateur : sans prompt systeme,
    # 18 outils coches le font deviner des noms de fonctions et partir dans tous les sens. Les outils
    # sont rattaches aux agents (openwebui-agents/manifest.json, dont « L'orchestrateur ») ; on retire
    # du modele principal ceux que les versions precedentes de ce script y avaient coches.
    ids_manifeste = {t["id"] for t in manifest["tools"]}
    code, liste = api.call("GET", "/api/v1/models/all")
    items = liste if isinstance(liste, list) else (liste or {}).get("data", [])
    modele = next((m for m in items if m.get("id") == MAIN_MODEL_ID), None)
    if modele and set((modele.get("meta") or {}).get("toolIds") or []) & ids_manifeste:
        meta = dict(modele.get("meta") or {})
        meta["toolIds"] = [i for i in (meta.get("toolIds") or []) if i not in ids_manifeste]
        maj = {"id": modele["id"], "name": modele.get("name") or modele["id"], "meta": meta, "params": modele.get("params") or {}}
        if modele.get("base_model_id"):
            maj["base_model_id"] = modele["base_model_id"]
        code, _ = api.call("POST", "/api/v1/models/model/update", maj)
        if code == 200:
            ok("Outils retires du modele principal « " + str(maj["name"]) + " » (ils sont sur les agents)")
        else:
            problemes.append(("modele principal", "retrait des outils refuse (" + str(code) + ")"))

    print("")
    if crees:
        ok(str(len(crees)) + " outil(s) cree(s) : " + ", ".join(crees))
    if majs:
        ok(str(len(majs)) + " outil(s) mis a jour : " + ", ".join(majs))
    for nom, raison in ignores:
        info("ignore : " + nom + " (" + raison + ")")
    for nom, raison in problemes:
        warn(nom + " : " + raison)
    return 1 if any("refusee" in r or "non enregistrees" in r for _, r in problemes) else 0


if __name__ == "__main__":
    sys.exit(main())
