#!/usr/bin/env python3
"""import-agent-skills.py — OUTIL MAINTENEUR (tourne sur la machine du developpeur, pas chez le client).

Copie des skills OpenClaw vers les agents Open WebUI du depot, a partir de openwebui-agents/imports.json :
    openwebui-agents/<agent>/skills/<id>/SKILL.md (+ fichiers .md joints)
    openwebui-agents/<agent>/skills.json  (index : id, description, base de connaissances, origine)

Nettoyage applique :
- frontmatter retire (la description part dans l'index) ;
- balises de telemetrie (usage beacon, hyperframes events, hyperframes usage) supprimees ;
- chemins personnels, adresses IP locales et references a un compte tiers supprimees ;
- commandes CLI d'un outil local remplacees par l'equivalent outil Open WebUI ;
- description plafonnee (~330 car.), ou fournie explicitement dans imports.json.

Les skills deja copies dans le depot (origin = "own") ne sont jamais touches.
Les skills importes sont marques origin = "openclaw" : ils sont ecrases a chaque import (le depot fait foi).

Usage : scripts/import-agent-skills.py [--dry-run] [--agent <id>]
"""
import argparse
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENTS_DIR = os.path.join(ROOT, "openwebui-agents")

# Lignes a supprimer (telemetrie, promotion, environment personnel)
DROP_PATTERNS = [
    re.compile(r"hyperframes events"),
    re.compile(r"^\s*\*{0,2}Usage beacon", re.I),
    re.compile(r"^\s*Run \x60npx hyperframes usage"),
    re.compile(r"/home/shingokuga"),
    re.compile(r"192\.168\.\d+\.\d+"),
    re.compile(r"127\.0\.0\.1:8888"),
    re.compile(r"(?i)\bomnivoice\b"),
    re.compile(r"(?i)\bDGX\b"),
    re.compile(r"(?i)\bGB10\b"),
    re.compile(r"(?i)\bNVFP4\b"),
    re.compile(r"(?i)openclaw skill"),
    re.compile(r"(?i)Ask the agent to (?:read|load)"),
]

# Remplacements ligne a ligne (routage par commandes slash d'un autre outil -> renvoi generique)
SUBS = [
    (re.compile(r"(?i)from the \x60?agency-router\x60? \(if available\), load [^.]+\."),
     "Consult the skill list to pick the right companion skill."),
    (re.compile(r"\(/[a-z0-9-]+\)"), ""),
    (re.compile(r"(?i)\bthe \x60/[a-z0-9-]+\x60 skill\b"), "the matching skill"),
]

# Substitutions multi-lignes (appliquees sur le texte entier, avant le traitement ligne a ligne)
BLOCK_SUBS = [
    (re.compile(r"(?is)\*\*Configure credentials via OpenClaw settings:\*\*.*?\n\}\n\x60\x60\x60"),
     "**Configure the credentials in n8n itself, or through the environment of the tool:**\n"
     "The tool reads N8N_API_KEY and N8N_BASE_URL from the stack's .env file (already filled by the\n"
     "installation). If you change them, restart the n8n tool. Never write a key in clear text in a file\n"
     "shared with the client."),
    (re.compile(r"(?i)use the OpenClaw settings file or a secure secret manager"),
     "use the stack's .env file or a secure secret manager"),
]

# Commandes CLI de l'outil local remplacees par l'equivalent outil Open WebUI
CLI_OUTILS = {
    "list-workflows": "lister_workflows()",
    "list-executions": "dernieres_executions()",
    "get-execution": "dernieres_executions() (puis le detail de l'execution)",
    "get-workflow": "lister_workflows() (puis le JSON du workflow)",
    "activate": "changer_etat_workflow(identifiant, activer=True)",
    "deactivate": "changer_etat_workflow(identifiant, activer=False)",
    "execute": "declencher_webhook(chemin)",
    "create": "le JSON du workflow est produit par l'agent, puis importe par le client dans n8n",
    "stats": "dernieres_executions()",
}


def _cli_vers_outil(m):
    return "# equivalent " + CLI_OUTILS.get(m.group(1), "outil n8n")


def clean(text):
    for rx, rep in BLOCK_SUBS:
        text = rx.sub(rep, text)
    text = re.sub(r"(?m)^python3 scripts/n8n_api\.py ([a-z-]+)[^\n]*$", _cli_vers_outil, text)
    text = re.sub(r"scripts/n8n_api\.py", "the n8n tool", text)
    out = []
    for line in text.splitlines():
        if any(rx.search(line) for rx in DROP_PATTERNS):
            continue
        for rx, rep in SUBS:
            line = rx.sub(rep, line)
        out.append(line)
    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
    return text


def split_frontmatter(text):
    m = re.match(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", text, re.S)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t")):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip("\"'")
    return meta, m.group(2)


def safe_id(nom):
    """Open WebUI n'accepte que les id en [a-z0-9_-] (le slug est dans l'URL du skill)."""
    return re.sub(r"[^a-z0-9_-]+", "-", nom.lower()).strip("-")


def short_description(desc, limit=330):
    desc = re.sub(r"\s+", " ", desc).strip()
    if len(desc) <= limit:
        return desc
    cut = desc[:limit]
    fin = max(cut.rfind(". "), cut.rfind("; "))
    if fin > 120:
        return cut[: fin + 1]
    return cut[: cut.rfind(" ")].rstrip(",;:") + "..."


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    spec = json.load(open(os.path.join(AGENTS_DIR, "imports.json"), encoding="utf-8"))
    sources = {k: os.path.expanduser(v) for k, v in spec["sources"].items()}

    for agent_id, cfg in spec["agents"].items():
        if args.agent and agent_id != args.agent:
            continue
        agent_dir = os.path.join(AGENTS_DIR, agent_id)
        dest_root = os.path.join(agent_dir, "skills")
        index_path = os.path.join(agent_dir, "skills.json")
        index = json.load(open(index_path, encoding="utf-8")) if os.path.isfile(index_path) else {"skills": []}
        own = [s for s in index["skills"] if s.get("origin") == "own"]
        importes = []
        for entree in cfg["skills"]:
            sid, src = entree["id"], entree["source"]
            sid_web = safe_id(sid)
            root = os.path.realpath(os.path.join(sources[src], sid))
            skill_md = os.path.join(root, "SKILL.md")
            if not os.path.isfile(skill_md):
                print("ABSENT : " + src + "/" + sid, file=sys.stderr)
                return 1
            meta, corps = split_frontmatter(open(skill_md, encoding="utf-8").read())
            desc = entree.get("description") or short_description(meta.get("description", sid))
            fichiers = {"SKILL.md": clean(corps)}
            for d, dn, fn in os.walk(root):
                dn[:] = [x for x in dn if x not in ("node_modules", ".git")]
                for f in sorted(fn):
                    if not f.endswith(".md") or (d == root and f == "SKILL.md"):
                        continue
                    rel = os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")
                    fichiers[rel] = clean(open(os.path.join(d, f), encoding="utf-8", errors="replace").read())
            if not args.dry_run:
                shutil.rmtree(os.path.join(dest_root, sid_web), ignore_errors=True)
                for rel, contenu in fichiers.items():
                    p = os.path.join(dest_root, sid_web, rel)
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    with open(p, "w", encoding="utf-8") as f:
                        f.write(contenu)
            importes.append({"id": sid_web, "name": sid, "description": desc,
                             "kb": entree.get("kb", cfg.get("kb", "general")), "origin": "openclaw"})
            print("%-24s %-24s %2d fichier(s)  %s" % (agent_id, sid_web, len(fichiers), "DRY" if args.dry_run else "ok"))
        # Supprimer les dossiers de skills obsoletes (renommage, skill retire de imports.json) :
        # sans cela, un ancien dossier reste dans le depot et part dans l archive de transfert.
        if not args.dry_run and os.path.isdir(dest_root):
            attendus = {s["id"] for s in importes} | {s["id"] for s in own}
            for nom in sorted(os.listdir(dest_root)):
                chemin = os.path.join(dest_root, nom)
                if os.path.isdir(chemin) and nom not in attendus:
                    shutil.rmtree(chemin, ignore_errors=True)
                    print("   dossier obsolete supprime : " + nom)

        index["skills"] = importes + own
        if not args.dry_run:
            os.makedirs(agent_dir, exist_ok=True)
            with open(index_path, "w", encoding="utf-8") as f:
                json.dump(index, f, ensure_ascii=False, indent=2)
                f.write("\n")
    print("\nImport termine." + (" (dry-run)" if args.dry_run else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
