#!/usr/bin/env python3
"""init-api-keys.py — Cree les cles API de Portainer et de n8n pour les outils Open WebUI.

Appele apres init-accounts.sh (et relancable : ./stack cles-api). Idempotent : une cle deja presente
dans .env et encore valide n'est pas recreee. Bibliotheque standard uniquement.

Portainer : declare l'environnement Docker « local » s'il n'existe pas, puis cree un jeton
            d'acces (POST /api/users/{id}/tokens) -> PORTAINER_API_KEY
n8n       : se connecte (POST /rest/login) puis cree une cle (POST /rest/api-keys) -> N8N_API_KEY
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.path.join(ROOT, ".env")


def info(m): print("ℹ  " + m)
def ok(m): print("✅ " + m)
def warn(m): print("⚠️  " + m)


def read_env():
    env = {}
    for l in open(ENV_FILE, encoding="utf-8"):
        l = l.rstrip("\n")
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1)
            env[k] = v
    return env


def set_env(key, value):
    lignes = open(ENV_FILE, encoding="utf-8").read().split("\n")
    for i, l in enumerate(lignes):
        if l.startswith(key + "="):
            lignes[i] = key + "=" + value
            break
    else:
        if lignes and lignes[-1] == "":
            lignes.insert(len(lignes) - 1, key + "=" + value)
        else:
            lignes.append(key + "=" + value)
    open(ENV_FILE, "w", encoding="utf-8").write("\n".join(lignes))


def container_ip(service):
    r = subprocess.run(["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", "ps", "-q", service],
                       cwd=ROOT, capture_output=True, text=True)
    cid = r.stdout.split()
    if not cid:
        return None
    r = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", cid[0]],
                       capture_output=True, text=True)
    return (r.stdout.split() or [None])[0]  # une IP par reseau : la premiere suffit (joignable depuis l hote)


def http(method, url, body=None, headers=None, raw=None, ctype="application/json", opener=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    h = dict(headers or {})
    if data is not None:
        h["Content-Type"] = ctype
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with (opener or urllib.request.build_opener()).open(req, timeout=60) as r:
            txt = r.read().decode("utf-8", "replace")
            return r.status, (json.loads(txt) if txt.strip().startswith(("{", "[")) else txt), r.headers
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(txt), e.headers
        except ValueError:
            return e.code, txt, e.headers
    except (urllib.error.URLError, OSError) as e:
        return 0, str(e), {}


def multipart(champs):
    b = "----ustack" + uuid.uuid4().hex
    corps = b""
    for k, v in champs.items():
        corps += ("--" + b + "\r\nContent-Disposition: form-data; name=\"" + k + "\"\r\n\r\n" + str(v) + "\r\n").encode()
    corps += ("--" + b + "--\r\n").encode()
    return corps, "multipart/form-data; boundary=" + b


def portainer(env):
    ip = container_ip("portainer")
    if not ip:
        warn("Portainer non demarre : cle API non creee.")
        return
    base = "http://" + ip + ":9000"
    user, pw = env.get("PORTAINER_ADMIN_USERNAME") or "admin", env.get("PORTAINER_ADMIN_PASSWORD", "")
    cle = env.get("PORTAINER_API_KEY", "")
    if cle:
        code, _, _ = http("GET", base + "/api/users/me", headers={"X-API-Key": cle})
        if code == 200:
            ok("Portainer : cle API deja valide")
            return
    if not pw:
        warn("PORTAINER_ADMIN_PASSWORD absent du .env : cle API non creee.")
        return
    code, rep, _ = http("POST", base + "/api/auth", {"Username": user, "Password": pw})
    if code != 200 or not isinstance(rep, dict) or "jwt" not in rep:
        warn("Portainer : connexion impossible (" + str(code) + ") — le compte admin existe-t-il ? (./stack comptes)")
        return
    jwt = rep["jwt"]
    auth = {"Authorization": "Bearer " + jwt}
    # environnement Docker local : non cree par /api/users/admin/init
    code, eps, _ = http("GET", base + "/api/endpoints", headers=auth)
    if code == 200 and isinstance(eps, list) and not eps:
        corps, ct = multipart({"Name": "local", "EndpointCreationType": 1})
        code, rep, _ = http("POST", base + "/api/endpoints", headers=auth, raw=corps, ctype=ct)
        if code in (200, 201):
            ok("Portainer : environnement Docker « local » declare")
        else:
            warn("Portainer : environnement local non cree (" + str(code) + ") : " + str(rep)[:150])
    code, moi, _ = http("GET", base + "/api/users/me", headers=auth)
    uid = (moi or {}).get("Id") if isinstance(moi, dict) else None
    if not uid:
        warn("Portainer : identifiant utilisateur introuvable.")
        return
    code, rep, _ = http("POST", base + "/api/users/" + str(uid) + "/tokens", {"password": pw, "description": "openwebui-tools"}, headers=auth)
    if code in (200, 201) and isinstance(rep, dict) and rep.get("rawAPIKey"):
        set_env("PORTAINER_API_KEY", rep["rawAPIKey"])
        ok("Portainer : cle API creee (PORTAINER_API_KEY)")
    else:
        warn("Portainer : cle API non creee (" + str(code) + ") : " + str(rep)[:150])


def n8n(env):
    ip = container_ip("n8n")
    if not ip:
        warn("n8n non demarre : cle API non creee.")
        return
    base = "http://" + ip + ":5678"
    cle = env.get("N8N_API_KEY", "")
    if cle:
        code, _, _ = http("GET", base + "/api/v1/workflows?limit=1", headers={"X-N8N-API-KEY": cle})
        if code == 200:
            ok("n8n : cle API deja valide")
            return
    email = env.get("N8N_ADMIN_EMAIL") or env.get("WEBUI_ADMIN_EMAIL", "")
    pw = env.get("N8N_ADMIN_PASSWORD", "")
    if not (email and pw):
        warn("N8N_ADMIN_EMAIL / N8N_ADMIN_PASSWORD absents du .env : cle API non creee.")
        return
    # Le cookie de session est marque « Secure » (n8n est declare en HTTPS derriere Caddy) :
    # un CookieJar le refuserait en HTTP interne, on le renvoie donc nous-memes.
    code, rep, hdrs = http("POST", base + "/rest/login", {"emailOrLdapLoginId": email, "password": pw})
    if code != 200:
        warn("n8n : connexion impossible (" + str(code) + ") : " + str(rep)[:150] + " — le compte existe-t-il ? (./stack comptes)")
        return
    cookies = []
    for c in (hdrs.get_all("Set-Cookie") if hasattr(hdrs, "get_all") else []) or []:
        cookies.append(c.split(";", 1)[0])
    session = {"Cookie": "; ".join(cookies), "browser-id": uuid.uuid4().hex}
    if not cookies:
        warn("n8n : aucun cookie de session recu a la connexion.")
        return
    code, sc, _ = http("GET", base + "/rest/api-keys/scopes", headers=session)
    scopes = sc.get("data") if isinstance(sc, dict) else None
    corps = {"label": "openwebui-tools-" + uuid.uuid4().hex[:6], "scopes": scopes or [], "expiresAt": None}
    code, rep, _ = http("POST", base + "/rest/api-keys", corps, headers=session)
    data = rep.get("data") if isinstance(rep, dict) else None
    raw = (data or {}).get("rawApiKey")
    if code in (200, 201) and raw:
        set_env("N8N_API_KEY", raw)
        ok("n8n : cle API creee (N8N_API_KEY)")
    else:
        warn("n8n : cle API non creee (" + str(code) + ") : " + str(rep)[:200])


def main():
    env = read_env()
    info("Creation des cles API (Portainer, n8n) pour les outils Open WebUI...")
    portainer(env)
    n8n(read_env())
    return 0


if __name__ == "__main__":
    sys.exit(main())
