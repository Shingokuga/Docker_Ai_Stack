import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "openwebui-agents", "manifest.json")

if not os.path.isfile(MANIFEST):
    sys.exit(0)

env = {}
p = os.path.join(ROOT, ".env")
if os.path.isfile(p):
    for ligne in open(p, encoding="utf-8"):
        ligne = ligne.rstrip("\n")
        if ligne and not ligne.startswith("#") and "=" in ligne:
            k, v = ligne.split("=", 1)
            env[k] = v

ensembles = [s.strip() for s in env.get("AGENT_SET", "clients").split(",") if s.strip()]
manifest = json.load(open(MANIFEST, encoding="utf-8"))
kbs = {k["id"]: k for k in manifest["knowledge"]}

agents = []
for a in manifest["agents"]:
    if a.get("sets") and not (set(a["sets"]) & set(ensembles)):
        continue
    d = os.path.join(ROOT, "openwebui-agents", a["dir"])
    n_skills = 0
    idx = os.path.join(d, "skills.json")
    if os.path.isfile(idx):
        n_skills = len(json.load(open(idx, encoding="utf-8"))["skills"])
    agents.append((a, n_skills))

if not agents:
    sys.exit(0)

print("")
print("\U0001F916 Agents Open WebUI (dans le selecteur de modeles) :")
for a, n_skills in agents:
    bases = [kbs[k]["name"] for k in a.get("knowledge", []) if k in kbs]
    outils = ", ".join(t if isinstance(t, str) else "/".join(t) for t in a.get("tools", [])) or "aucun"
    print("  - " + a["name"] + " : " + a["description"][:110])
    print("      bases : " + (", ".join(bases) or "aucune") + "  |  skills : " + str(n_skills) + "  |  outils : " + outils)
if "owner" not in ensembles and "clients" in ensembles:
    print("      (ensemble clients ; AGENT_SET=owner ajoute les agents de ton instance)")