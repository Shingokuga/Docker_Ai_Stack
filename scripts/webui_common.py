"""webui_common.py — fonctions communes aux scripts qui pilotent Open WebUI (agents, base de connaissances).

Importe par create-webui-agents.py et test-webui-agents.py. (create-webui-tools.py garde ses copies :
il est stable et valide, on ne le touche pas.)
"""
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRANT_ALL_READ = [{"principal_type": "user", "principal_id": "*", "permission": "read"}]


def info(m): print("ℹ  " + m, flush=True)
def ok(m): print("✅ " + m, flush=True)
def warn(m): print("⚠️  " + m, flush=True)
def err(m): print("❌ " + m, flush=True)


def read_env():
    env = {}
    with open(os.path.join(ROOT, ".env"), encoding="utf-8") as f:
        for ligne in f:
            ligne = ligne.rstrip("\n")
            if ligne and not ligne.startswith("#") and "=" in ligne:
                k, v = ligne.split("=", 1)
                env[k] = v
    return env


def compose(*args):
    return subprocess.run(
        ["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", *args],
        cwd=ROOT, capture_output=True, text=True,
    )


def _owner_env():
    """(dir, env) des services PARTAGES quand ils tournent dans un AUTRE projet compose que le notre.
    - Instance client (./stack client) : PROPRIETAIRE_DIR = repo du proprietaire, SERVICES_PARTAGES = liste.
    - Machine de test (STACK=test) : le checkout dev (projet ustack-test) ne lance AUCUN service lourd ;
      litellm/comfyui/etc. sont ceux de la prod. On les resout depuis PROPRIETAIRE_DIR (repo prod) declare
      dans le .env dev. Le compose tourne avec le .env PROPRE au proprietaire (jamais celui du demandeur,
      dont COMPOSE_PROJECT_NAME pointerait sur le mauvais projet)."""
    try:
        with open(os.path.join(ROOT, ".env"), encoding="utf-8") as f:
            env = dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l and not l.startswith("#"))
    except OSError:
        env = {}
    partages = [s.strip() for s in (env.get("SERVICES_PARTAGES") or "").split(",") if s.strip()]
    proprio = env.get("PROPRIETAIRE_DIR")
    return (proprio, partages) if (proprio and partages and os.path.isdir(proprio)) else (None, [])


def active_services(env=None):
    actifs = set(compose("ps", "--services", "--status", "running").stdout.split())
    # En STACK=test, l'Open WebUI cible est l'instance de test (autre projet compose) : le service
    # « open-webui » n'est pas lance dans le projet de base, mais l'agent en a besoin pour etre deploye.
    # On le considere actif si le conteneur de test tourne. Sans cela, ./stack agents / test-agents / eval
    # ignoreraient tous les agents en dev (requires: open-webui non satisfait).
    if env is None:
        env = read_env()
    if stack_mode(env) == "test" and _container_by_name(env.get("TEST_OWUI_CONTAINER", TEST_OWUI_CONTAINER)):
        actifs.add(target_openwebui(env)[0])
        actifs.add("open-webui")
    # Instance client (./stack client) et machine de test (STACK=test) : les services partages (GPU, recherche,
    # embeddings…) sont dans un AUTRE projet compose (celui du proprietaire / de la prod). On les ajoute s'ils tournent.
    proprio, partages = _owner_env()
    if proprio:
        r = subprocess.run(["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", "ps", "--services",
                            "--status", "running"], cwd=proprio, capture_output=True, text=True)
        actifs |= set(r.stdout.split()) & set(partages)
    return actifs


def container_ip(service):
    cid = compose("ps", "-q", service).stdout.split()
    if not cid:
        # Service partage : il tourne dans un autre projet compose (repo du proprietaire / prod). On le resout
        # depuis ce projet, avec SON .env (jamais le notre, dont COMPOSE_PROJECT_NAME pointerait ailleurs).
        # Le service « open-webui » n'est jamais dans SERVICES_PARTAGES : il reste garde-foue vers la prod.
        proprio, partages = _owner_env()
        if proprio and service in partages:
            cid = subprocess.run(["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", "ps", "-q", service],
                                 cwd=proprio, capture_output=True, text=True).stdout.split()
    if not cid:
        return None
    r = subprocess.run(
        ["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", cid[0]],
        capture_output=True, text=True,
    )
    return (r.stdout.split() or [None])[0]  # une IP par reseau : la premiere suffit (joignable depuis l hote)


# --- Isolation test/prod (flag additif STACK, lu depuis .env non suivi) -------------------------------
# STACK absent/« prod »  -> comportement actuel EXACT (le checkout prod « main » cible « ustack »).
# STACK=test             -> l'Open WebUI cible est FORCEMENT l'instance de test (ustack-owui-test),
#                            jamais l'Open WebUI de prod (ustack-open-webui-1 / base « openwebui »).
# Les services lourds/CPU partages (GPU, stt, tts, docling…) restent resolus comme avant : seul le
# ciblage de l'instance Open WebUI change.
TEST_OWUI_CONTAINER = "ustack-owui-test"   # conteneur nomme de l'instance de test
TEST_OWUI_PROJECT = "ustack-owui-test"      # projet attendu en mode test (allowlist du garde-fou)


def stack_mode(env=None):
    env = env if env is not None else read_env()
    return (env.get("STACK", "") or "").strip().lower()


def target_openwebui(env=None):
    """Retourne (service, project) de l'Open WebUI a cibler. Defaut = (open-webui, None) = actuel."""
    env = env if env is not None else read_env()
    if stack_mode(env) == "test":
        return env.get("TEST_OWUI_SERVICE", "open-webui-test"), env.get("TEST_OWUI_PROJECT", "ustack-owui-test")
    return "open-webui", None


def _container_by_name(name):
    cid = subprocess.run(["docker", "ps", "-q", "-f", "name=^" + name + "$"],
                         capture_output=True, text=True).stdout.split()
    return cid[0] if cid else None


def _container_project(cid):
    r = subprocess.run(
        ["docker", "inspect", "-f", '{{ index .Config.Labels "com.docker.compose.project" }}', cid],
        capture_output=True, text=True)
    return r.stdout.strip()


def _owui_container_id(env):
    """id du conteneur Open WebUI cible (test forcé via nom de conteneur, sinon via compose)."""
    if stack_mode(env) == "test":
        return _container_by_name(env.get("TEST_OWUI_CONTAINER", TEST_OWUI_CONTAINER))
    service, _project = target_openwebui(env)
    cid = compose("ps", "-q", service).stdout.split()
    return cid[0] if cid else None


def _guard_not_prod(env, cid):
    """Avec STACK=test, exige que la cible appartienne au projet de test (allowlist, échec-fermé).
    Un inspect qui échoue (projet vide) ou une cible hors projet de test est refusé : mieux que
    refuser seulement « ustack », cela couvre tout projet de prod renommé."""
    if stack_mode(env) != "test":
        return
    projets_test = {TEST_OWUI_PROJECT, env.get("TEST_OWUI_PROJECT", TEST_OWUI_PROJECT)}
    proj = _container_project(cid)
    if proj not in projets_test:
        err("STACK=test actif mais la cible Open WebUI est du projet « " + (proj or "(inconnu)")
            + " » (attendu : " + "/".join(sorted(projets_test)) + ") : refus (verifie le .env / le nom de conteneur de test).")
        raise SystemExit(1)


def openwebui_db(env=None):
    """Nom de la base openwebui REELLEMENT utilisee par le conteneur (lu dans DATABASE_URL).
    Une maj d'Open WebUI peut creer une nouvelle base (ex. v0.14 -> openwebui14) : ne jamais coder
    « openwebui » en dur, sinon les requetes SQL touchent une ancienne base et echouent silencieusement."""
    env = env if env is not None else read_env()
    cid = _owui_container_id(env)
    if not cid and stack_mode(env) == "test":
        # Echec-ferme : en mode test, ne JAMAIS retomber sur le nom de la base de prod.
        err("STACK=test actif mais aucun conteneur Open WebUI de test resolu (" + env.get("TEST_OWUI_CONTAINER", TEST_OWUI_CONTAINER)
            + ") : refus d'utiliser la base par defaut (celle de prod).")
        raise SystemExit(1)
    if cid:
        _guard_not_prod(env, cid)
        r = subprocess.run(["docker", "inspect", "-f", "{{range .Config.Env}}{{println .}}{{end}}", cid],
                           capture_output=True, text=True)
        for ligne in r.stdout.splitlines():
            if ligne.startswith("DATABASE_URL="):
                m = re.search(r"/([A-Za-z0-9_-]+)(?:\?|$)", ligne.split("=", 1)[1].strip())
                if m:
                    return m.group(1)
    return "openwebui"


def login(base, email, password):
    """Open WebUI limite les connexions (429) : on patiente et on reessaie plutot que d'echouer."""
    token = os.environ.get("WEBUI_TOKEN")
    if token:
        return token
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


class WebUI:
    def __init__(self, base, token):
        self.base, self.token = base, token

    def call(self, method, path, body=None, timeout=120):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base + path, data=data, method=method,
            headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json"},
        )
        return self._send(req, timeout)

    def upload(self, filename, contenu, params="", metadata=None, timeout=300, content_type="text/markdown"):
        """POST multipart /api/v1/files/ (octets bruts). metadata : dict JSON optionnel."""
        frontiere = "----ustack" + uuid.uuid4().hex
        morceaux = []

        def champ(nom, valeur):
            morceaux.append(("--" + frontiere + "\r\nContent-Disposition: form-data; name=\"" + nom + "\"\r\n\r\n").encode()
                            + valeur.encode() + b"\r\n")

        if metadata is not None:
            champ("metadata", json.dumps(metadata))
        morceaux.append(("--" + frontiere + "\r\nContent-Disposition: form-data; name=\"file\"; filename=\""
                         + filename.replace("\"", "") + "\"\r\nContent-Type: " + content_type + "\r\n\r\n").encode()
                        + contenu + b"\r\n")
        morceaux.append(("--" + frontiere + "--\r\n").encode())
        req = urllib.request.Request(
            self.base + "/api/v1/files/" + params, data=b"".join(morceaux), method="POST",
            headers={"Authorization": "Bearer " + self.token,
                     "Content-Type": "multipart/form-data; boundary=" + frontiere},
        )
        return self._send(req, timeout)

    @staticmethod
    def _send(req, timeout):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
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


def probe(service, chemin="/health", delai=4, port=80):
    """Un service du compose repond-il ? (adresse IP du conteneur, pas le nom : le script tourne sur l'hote).
    Le port doit etre celui du conteneur (bge-rerank ecoute sur 8080, pas sur 80)."""
    ip = container_ip(service)
    if not ip:
        return False
    try:
        with urllib.request.urlopen("http://" + ip + ":" + str(port) + chemin, timeout=delai) as r:
            return r.status < 400
    except (urllib.error.URLError, OSError, ValueError):
        return False


def probe_embeddings(env, delai=25):
    """Le service d embeddings (LiteLLM -> bge-m3) repond-il vraiment ?

    C est par la que passent les embeddings du RAG. Sans lui, indexer une base de connaissances
    echoue fichier par fichier, chaque echec attendant le timeout du service. On interroge donc
    la vraie chaine AVANT d indexer, pour dire clairement ce qui manque."""
    ip = container_ip("litellm")
    if not ip:
        return False
    cle = env.get("LITELLM_INSTANCE_KEY") or env.get("LITELLM_MASTER_KEY", "")
    corps = json.dumps({"model": env.get("RAG_EMBEDDING_MODEL", "bge-m3"), "input": "test"}).encode()
    req = urllib.request.Request(
        "http://" + ip + ":4000/v1/embeddings", data=corps, method="POST",
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + cle},
    )
    try:
        with urllib.request.urlopen(req, timeout=delai) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


def attendre_embeddings(env, delai=25, secondes=600):
    """Attend que la chaine d embeddings reponde.

    LiteLLM applique ses migrations Prisma au premier demarrage : le service met plusieurs minutes
    a repondre (et redemarre en boucle tant que la migration n est pas finie). Sans attente,
    l indexation echoue base par base (chaque echec attend le timeout) ou pire : les agents sont
    crees SANS leurs bases, ce qui vide silencieusement leurs connaissances.

    Retourne True si la chaine a repondu, False au bout du delai.
    """
    waited = 0
    while True:
        if probe_embeddings(env, delai=delai):
            return True
        if waited >= secondes:
            return False
        if waited == 0:
            info("Service d embeddings pas encore pret (LiteLLM demarre et applique ses migrations) : "
                 "attente jusqu a %d s..." % secondes)
        time.sleep(10)
        waited += 10


def items(reponse):
    """Les listes d'Open WebUI sont soit un tableau, soit {items: [...]} / {data: [...]}."""
    if isinstance(reponse, list):
        return reponse
    if isinstance(reponse, dict):
        for cle in ("items", "data", "knowledge", "models"):
            if isinstance(reponse.get(cle), list):
                return reponse[cle]
    return []


def connect(env=None):
    """Retourne (api, active) ou leve SystemExit avec un message clair."""
    env = env or read_env()
    active = active_services(env)
    cid = _owui_container_id(env)
    if not cid:
        if stack_mode(env) == "test":
            err("Instance de test « " + env.get("TEST_OWUI_CONTAINER", TEST_OWUI_CONTAINER)
                + " » non trouvee : relance-la (projet ustack-owui-test).")
        else:
            err("Open WebUI n'est pas demarre : relance cette commande une fois la stack lancee.")
        raise SystemExit(1)
    _guard_not_prod(env, cid)
    ip = (subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", cid],
                         capture_output=True, text=True).stdout.split() or [None])[0]
    if not ip:
        err("Adresse du conteneur Open WebUI introuvable.")
        raise SystemExit(1)
    base = "http://" + ip + ":8080"
    try:
        token = login(base, env.get("WEBUI_ADMIN_EMAIL", ""), env.get("WEBUI_ADMIN_PASSWORD", ""))
    except (urllib.error.URLError, KeyError, ValueError, OSError) as e:
        err("Connexion a Open WebUI impossible (" + str(e) + "). Verifie WEBUI_ADMIN_EMAIL / WEBUI_ADMIN_PASSWORD.")
        raise SystemExit(1)
    return WebUI(base, token), active


# ------------------------------------------------------------------ groupe d'utilisateurs et droits de lecture
# Dans Open WebUI 0.13.5, LIRE un modele (le voir dans le selecteur, discuter avec) est un PARTAGE du modele
# (access_grants : principal user/group + permission read). Les droits du groupe « Espace de travail > Modeles /
# Outils / Skills » sont autre chose : ils permettent d'en CREER. Le droit « Outils » permet d'ecrire un outil
# Python execute dans le conteneur open-webui, donc de lire ses variables (cle LiteLLM, mot de passe Postgres) :
# il reste reserve aux administrateurs. Autre piege : /models/model/update et /tools/id/<id>/update ignorent
# access_grants ; seules les routes .../access/update les remplacent.
GROUPE_DEFAUT = "Utilisateurs"
ESPACE_DE_TRAVAIL_FERME = {
    "models": False, "knowledge": False, "prompts": False, "tools": False, "skills": False,
    "models_import": False, "models_export": False, "models_hidden": False, "prompts_import": False,
    "prompts_export": False, "tools_import": False, "tools_export": False, "skills_import": False, "skills_export": False,
}


def grant_groupe(gid):
    return [{"principal_type": "group", "principal_id": gid, "permission": "read"}]


def assurer_groupe(api, env, modeles_par_defaut=None):
    """Groupe des comptes non administrateurs (GROUPE_UTILISATEURS du .env, defaut « Utilisateurs »).
    Cree s'il manque, avec les comptes non admin deja la (pour qu'aucun ne perde ses agents) ; devient le groupe
    des nouveaux comptes s'il n'y en a pas. A chaque passage : droits d'espace de travail retires, modele par defaut
    du groupe. Retourne son id, ou None (les agents restent alors ouverts a tous, avec un avertissement)."""
    nom = (env.get("GROUPE_UTILISATEURS") or GROUPE_DEFAUT).strip()
    code, rep = api.call("GET", "/api/v1/groups/")
    if code != 200:
        err("Groupes illisibles (" + str(code) + ") : agents laisses ouverts a tous les comptes")
        return None
    groupe = next((g for g in items(rep) if (g.get("name") or "").strip() == nom), None)
    cree = False
    if not groupe:
        code, groupe = api.call("POST", "/api/v1/groups/create", {"name": nom, "description": "Comptes non administrateurs : agents de l'instance, sans outils d'administration.",
                                                                    "permissions": {"workspace": dict(ESPACE_DE_TRAVAIL_FERME)}})
        if code != 200 or not isinstance(groupe, dict) or not groupe.get("id"):
            err("Groupe « " + nom + " » non cree (" + str(code) + ") : " + str((groupe or {}).get("detail", groupe))[:160])
            return None
        cree = True
        code, rep = api.call("GET", "/api/v1/users/?page=1")
        non_admins = [u["id"] for u in items(rep) if u.get("role") in ("user", "pending")] if code == 200 else []
        if not non_admins and isinstance(rep, dict):
            non_admins = [u["id"] for u in (rep.get("users") or []) if u.get("role") in ("user", "pending")]
        if non_admins:
            api.call("POST", "/api/v1/groups/id/" + groupe["id"] + "/users/add", {"user_ids": non_admins})
        ok("Groupe « " + nom + " » cree (" + str(len(non_admins)) + " compte(s) non admin ajoute(s))")
    gid = groupe["id"]

    perms = dict(groupe.get("permissions") or {})
    workspace = dict(perms.get("workspace") or {})
    ouverts = sorted(k for k, v in workspace.items() if v and k in ESPACE_DE_TRAVAIL_FERME)
    perms["workspace"] = {**workspace, **ESPACE_DE_TRAVAIL_FERME}
    data = dict(groupe.get("data") or {})
    config = dict(data.get("config") or {})
    if modeles_par_defaut:
        config["default_models"] = list(modeles_par_defaut)
    data["config"] = config
    if ouverts or data != (groupe.get("data") or {}):
        corps = {"name": groupe["name"], "description": groupe.get("description") or "", "permissions": perms, "data": data}
        if groupe.get("parent_group_id"):
            corps["parent_group_id"] = groupe["parent_group_id"]
        code, rep = api.call("POST", "/api/v1/groups/id/" + gid + "/update", corps)
        if code != 200:
            err("Groupe « " + nom + " » non mis a jour (" + str(code) + ") : " + str((rep or {}).get("detail", rep))[:160])
        else:
            if ouverts:
                ok("Groupe « " + nom + " » : droits d'espace de travail retires (" + ", ".join(ouverts) + ")")
            if modeles_par_defaut:
                ok("Groupe « " + nom + " » : modele par defaut " + ", ".join(modeles_par_defaut))

    code, conf = api.call("GET", "/api/v1/auths/admin/config")
    if code == 200 and isinstance(conf, dict) and not conf.get("DEFAULT_GROUP_ID"):
        code, _ = api.call("POST", "/api/v1/auths/admin/config", dict(conf, DEFAULT_GROUP_ID=gid))
        if code == 200:
            ok("Groupe « " + nom + " » : groupe des nouveaux comptes")
    elif not cree and isinstance(conf, dict) and conf.get("DEFAULT_GROUP_ID") not in (None, "", gid):
        info("Les nouveaux comptes vont dans un autre groupe que « " + nom + " » (Reglages admin > General) : ils ne verront aucun agent.")
    return gid


def poser_droits(api, ressource, rid, grants, nom=""):
    """Remplace les droits de lecture d'un modele ou d'un outil (les routes de mise a jour les ignorent).
    ressource : 'model' ou 'tool'. grants = [] : administrateurs seulement."""
    if ressource == "model":
        code, rep = api.call("POST", "/api/v1/models/model/access/update", {"id": rid, "access_grants": grants})
    else:
        code, rep = api.call("POST", "/api/v1/tools/id/" + rid + "/access/update", {"access_grants": grants})
    if code != 200:
        err("Droits de « " + (nom or rid) + " » non poses (" + str(code) + ") : " + str((rep or {}).get("detail", rep))[:160])
        return False
    return True


def regler_compaction(api, env):
    """Compaction du contexte (Reglages admin > Discussions) : au-dela de COMPACTION_SEUIL_JETONS (defaut 100 000), Open
    WebUI resume les anciens messages de la conversation. Un contexte court garde le decodage speculatif efficace
    (DSpark, DFlash) et le prefill rapide. Le plafond (token_cap) borne les reglages par modele : il doit rester >= seuil."""
    try:
        seuil = int(env.get("COMPACTION_SEUIL_JETONS") or 100000)
    except ValueError:
        seuil = 100000
    code, conf = api.call("GET", "/api/v1/chats/config")
    if code != 200 or not isinstance(conf, dict):
        err("Compaction non reglee : configuration des discussions illisible (" + str(code) + ")")
        return False
    if conf.get("ENABLE_CONTEXT_COMPACTION") and conf.get("CONTEXT_COMPACTION_TOKEN_THRESHOLD") == seuil \
            and (conf.get("CONTEXT_COMPACTION_TOKEN_CAP") or 0) >= seuil:
        return True
    corps = {k: v for k, v in conf.items() if not k.startswith("DEFAULT_") and k != "TOOL_SEARCH_EMBEDDING_MODEL"}
    corps.update(ENABLE_CONTEXT_COMPACTION=True, CONTEXT_COMPACTION_TOKEN_THRESHOLD=seuil,
                 CONTEXT_COMPACTION_TOKEN_CAP=max(seuil, conf.get("CONTEXT_COMPACTION_TOKEN_CAP") or 0))
    code, rep = api.call("POST", "/api/v1/chats/config", corps)
    if code != 200:
        err("Compaction non reglee (" + str(code) + ") : " + str((rep or {}).get("detail", rep))[:160])
        return False
    ok("Compaction du contexte : au-dela de " + format(seuil, ",").replace(",", " ") + " jetons")
    return True
