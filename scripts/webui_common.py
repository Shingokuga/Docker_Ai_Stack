"""webui_common.py — fonctions communes aux scripts qui pilotent Open WebUI (agents, base de connaissances).

Importe par create-webui-agents.py et test-webui-agents.py. (create-webui-tools.py garde ses copies :
il est stable et valide, on ne le touche pas.)
"""
import json
import os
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


def active_services():
    return set(compose("ps", "--services", "--status", "running").stdout.split())


def container_ip(service):
    cid = compose("ps", "-q", service).stdout.split()
    if not cid:
        return None
    r = subprocess.run(
        ["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", cid[0]],
        capture_output=True, text=True,
    )
    return (r.stdout.split() or [None])[0]  # une IP par reseau : la premiere suffit (joignable depuis l hote)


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
    cle = env.get("LITELLM_MASTER_KEY", "")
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
    active = active_services()
    if "open-webui" not in active:
        err("Open WebUI n'est pas demarre : relance cette commande une fois la stack lancee.")
        raise SystemExit(1)
    ip = container_ip("open-webui")
    if not ip:
        err("Adresse du conteneur open-webui introuvable.")
        raise SystemExit(1)
    base = "http://" + ip + ":8080"
    try:
        token = login(base, env.get("WEBUI_ADMIN_EMAIL", ""), env.get("WEBUI_ADMIN_PASSWORD", ""))
    except (urllib.error.URLError, KeyError, ValueError, OSError) as e:
        err("Connexion a Open WebUI impossible (" + str(e) + "). Verifie WEBUI_ADMIN_EMAIL / WEBUI_ADMIN_PASSWORD.")
        raise SystemExit(1)
    return WebUI(base, token), active
