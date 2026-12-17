#!/usr/bin/env python3
"""test-webui-tools.py — Test de fumee des outils Open WebUI (./stack test-outils).

Pour chaque outil dont les services sont actifs : charge son code DANS le conteneur Open WebUI,
avec les valves reellement enregistrees, puis appelle sa fonction « smoke » (lecture seule).
Un outil est en echec si la reponse commence par « Erreur » ou « Configuration manquante ».
Code de retour : 0 si tout passe, 1 sinon.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
ONLY = [a for a in sys.argv[1:] if not a.startswith("-")] if "--call" not in sys.argv else []

HARNAIS = r"""
import asyncio, json, sys, types
req = json.load(sys.stdin)
mod = types.ModuleType("tool")
exec(compile(req["source"], "tool", "exec"), mod.__dict__)
t = mod.Tools()
if req["valves"]:
    t.valves = mod.Tools.Valves(**req["valves"])
res = asyncio.run(getattr(t, req["method"])(**req["args"]))
print(json.dumps({"result": res if isinstance(res, (str, int, float, list, dict)) else "<" + type(res).__name__ + ">"}, ensure_ascii=False))
"""


def compose(*a):
    return subprocess.run(["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", *a],
                          cwd=ROOT, capture_output=True, text=True)


def read_env():
    env = {}
    for l in open(os.path.join(ROOT, ".env"), encoding="utf-8"):
        l = l.rstrip("\n")
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1)
            env[k] = v
    return env


def _instance_test(env):
    """cid du conteneur de l'instance de test si STACK=test (resolu par NOM, autre projet compose), sinon "".
    Memme verrou echec-ferme que scripts/webui_common.py : projet attendu impose, jamais la prod."""
    if (env.get("STACK", "") or "").strip().lower() != "test":
        return ""
    nom = env.get("TEST_OWUI_CONTAINER", "ustack-owui-test")
    cid = subprocess.run(["docker", "ps", "-q", "-f", "name=^" + nom + "$"], capture_output=True, text=True).stdout.split()
    if not cid:
        return ""
    proj = subprocess.run(["docker", "inspect", "-f", '{{ index .Config.Labels "com.docker.compose.project" }}', cid[0]],
                          capture_output=True, text=True).stdout.strip()
    if proj not in {"ustack-owui-test", env.get("TEST_OWUI_PROJECT", "ustack-owui-test")}:
        print("❌ STACK=test actif mais « %s » est du projet « %s » (attendu : ustack-owui-test) : refus." % (nom, proj or "(inconnu)"))
        raise SystemExit(1)
    return cid[0]


def main():
    env = read_env()
    manifest = json.load(open(os.path.join(ROOT, "openwebui-tools", "manifest.json"), encoding="utf-8"))
    active = set(compose("ps", "--services", "--status", "running").stdout.split())
    cid = (compose("ps", "-q", "open-webui").stdout.split() or [""])[0]
    cid_test = _instance_test(env)
    if cid_test:
        # Machine de test (STACK=test) : l'instance de test (autre projet compose) tient lieu d'Open WebUI ;
        # les services partages (GPU, recherche...) sont ceux du proprietaire (PROPRIETAIRE_DIR).
        cid = cid_test
        active.add("open-webui")
        partages = [s for s in (env.get("SERVICES_PARTAGES") or "").split(",") if s]
        proprio = env.get("PROPRIETAIRE_DIR")
        if partages and proprio and os.path.isdir(proprio):
            r = subprocess.run(["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", "ps", "--services",
                                "--status", "running"], cwd=proprio, capture_output=True, text=True)
            active |= set(r.stdout.split()) & set(partages)
    if not cid:
        print("❌ Open WebUI n'est pas demarre.")
        return 1
    ip = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", cid],
                        capture_output=True, text=True).stdout.split()[0]
    base = "http://" + ip + ":8080"
    # WEBUI_TOKEN : evite de se reconnecter a chaque appel (Open WebUI limite les tentatives de login)
    token = os.environ.get("WEBUI_TOKEN", "")
    for essai in range(8):
        if token:
            break
        rq = urllib.request.Request(base + "/api/v1/auths/signin", method="POST",
                                    data=json.dumps({"email": env["WEBUI_ADMIN_EMAIL"], "password": env["WEBUI_ADMIN_PASSWORD"]}).encode(),
                                    headers={"Content-Type": "application/json"})
        try:
            token = json.loads(urllib.request.urlopen(rq, timeout=30).read())["token"]
        except urllib.error.HTTPError as e:
            if e.code != 429 or essai == 7:
                raise
            print("ℹ  Open WebUI limite les connexions (429) : nouvel essai dans 30 s...")
            import time
            time.sleep(30)

    def get(path):
        r = urllib.request.Request(base + path, headers={"Authorization": "Bearer " + token})
        return json.loads(urllib.request.urlopen(r, timeout=60).read())

    # Appel libre d'une fonction : test-webui-tools.py --call <outil> <fonction> ['{"arg": 1}']
    if "--call" in sys.argv:
        i = sys.argv.index("--call")
        outil, fonction = sys.argv[i + 1], sys.argv[i + 2]
        args = json.loads(sys.argv[i + 3]) if len(sys.argv) > i + 3 else {}
        source = get("/api/v1/tools/id/" + outil)["content"]
        valves = get("/api/v1/tools/id/" + outil + "/valves") or {}
        req = {"source": source, "valves": valves, "method": fonction, "args": args}
        p = subprocess.run(["docker", "exec", "-i", cid, "python3", "-c", HARNAIS],
                           input=json.dumps(req), capture_output=True, text=True, timeout=300)
        if p.returncode != 0:
            print("PLANTAGE : " + (p.stderr.strip().splitlines() or ["?"])[-1])
            return 1
        res = json.loads(p.stdout.strip().splitlines()[-1])["result"]
        print(res if isinstance(res, str) else json.dumps(res, ensure_ascii=False))
        return 0

    presents = {t["id"] for t in get("/api/v1/tools/")}
    # Filtres et actions sont des « fonctions » d'Open WebUI : leur liste est a part de celle des outils
    fonctions = {f["id"]: f for f in get("/api/v1/functions/")}
    echecs, ok_n, ignores = 0, 0, 0
    for t in manifest["tools"]:
        if ONLY and t["id"] not in ONLY:
            continue
        if any(s not in active for s in t["requires"]):
            print("⏭  %-26s service inactif" % t["id"]); ignores += 1; continue
        if t["id"] not in (fonctions if t.get("type") in ("filter", "action", "pipe") else presents):
            print("❌ %-26s absent d'Open WebUI (lance ./stack outils)" % t["id"]); echecs += 1; continue
        if t.get("type") in ("filter", "action", "pipe"):
            # Pas de harnais pour les fonctions : on verifie qu'elles sont presentes et actives
            if fonctions[t["id"]].get("is_active", True):
                print("✅ %-26s fonction presente et active" % t["id"]); ok_n += 1
            else:
                print("❌ %-26s fonction presente mais inactive (lance ./stack outils)" % t["id"]); echecs += 1
            continue
        if not t.get("smoke"):
            print("⏭  %-26s pas de test automatique (action necessitant un fichier)" % t["id"]); ignores += 1; continue
        source = get("/api/v1/tools/id/" + t["id"])["content"]
        try:
            valves = get("/api/v1/tools/id/" + t["id"] + "/valves") or {}
        except Exception:
            valves = {}
        req = {"source": source, "valves": valves, "method": t["smoke"]["method"], "args": t["smoke"]["args"]}
        p = subprocess.run(["docker", "exec", "-i", cid, "python3", "-c", HARNAIS],
                           input=json.dumps(req), capture_output=True, text=True, timeout=180)
        if p.returncode != 0:
            print("❌ %-26s plantage : %s" % (t["id"], (p.stderr.strip().splitlines() or ["?"])[-1][:140])); echecs += 1; continue
        res = json.loads(p.stdout.strip().splitlines()[-1])["result"]
        brut = res if isinstance(res, str) else json.dumps(res)
        bas = brut.lower()
        if bas.startswith(("erreur", "configuration manquante", "docling injoignable", "comfyui injoignable")) or "injoignable" in bas[:80]:
            print("❌ %-26s %s" % (t["id"], brut.replace("\n", " ")[:150])); echecs += 1
        else:
            print("✅ %-26s %s" % (t["id"], brut.replace("\n", " | ")[:110])); ok_n += 1
    print("")
    print("Resultat : %d OK, %d en echec, %d ignore(s)" % (ok_n, echecs, ignores))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
