#!/usr/bin/env python3
"""test-modules.py — installation modulaire (config/modules.json, scripts/modules.py), sans rien demarrer.

    python3 scripts/test-modules.py

Verifie : prereglages et dependances, installation historique (MODULES vide ou absent : rien ne s'arrete),
profils compose, reglages .env, ecriture du .env (cle en double), filtrage des outils/agents/sections, et le
prompt des orchestrateurs selon les modules (premium = identique a aujourd'hui).
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

ICI = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(ICI)
sys.path.insert(0, ICI)
import modules as M  # noqa: E402

echecs = 0


def verifier(cond, msg):
    global echecs
    print(("OK  " if cond else "ECHEC : ") + msg)
    if not cond:
        echecs += 1


cat = M.catalogue()
ids = {m["id"] for m in cat["modules"]}

# --- catalogue coherent
for m in cat["modules"]:
    for r in m.get("requiert", []):
        verifier(r in ids, "%s : dependance %s connue" % (m["id"], r)) if r not in ids else None
man_agents = {a["id"] for a in json.load(open(os.path.join(ROOT, "openwebui-agents", "manifest.json")))["agents"]}
man_outils = {t["id"] for t in json.load(open(os.path.join(ROOT, "openwebui-tools", "manifest.json")))["tools"]}
inconnus = [a for m in cat["modules"] for a in m.get("agents", []) if a not in man_agents]
verifier(not inconnus, "agents des modules presents dans le manifeste des agents %s" % (inconnus or ""))
inconnus = [o for m in cat["modules"] for o in m.get("outils", []) if o not in man_outils]
verifier(not inconnus, "outils des modules presents dans le manifeste des outils %s" % (inconnus or ""))
prompts = json.load(open(os.path.join(ROOT, "openwebui-prompts", "prompts.json")))["prompts"]
sans_module = sorted({p["tags"][0] for p in prompts if p.get("tags")} - M.toutes_sections(cat))
verifier(not sans_module, "chaque section de modeles de demande a son module %s" % (sans_module or ""))

# --- prereglages et dependances
mini, std, prem = (M.developper(x, cat) for x in ("minimal", "standard", "premium"))
verifier(mini == set(), "minimal = socle seul")
verifier(prem == ids, "premium = tous les modules")
verifier(mini < std < prem, "minimal < standard < premium")
verifier("musique-video" not in std and "images" in std, "standard : images oui, musique et video non")
verifier({"images", "voix"} <= M.developper("musique-video", cat), "musique-video entraine images et voix")
verifier(M.developper("", cat) is None and M.developper(None, cat) is None, "MODULES vide = installation historique")
try:
    M.developper("images,nimporte", cat)
    verifier(False, "module inconnu refuse")
except ValueError:
    verifier(True, "module inconnu refuse")
verifier(M.valeur_de(std, cat) == "standard" and M.valeur_de({"voix"}, cat) == "voix", "valeur lisible (prereglage ou liste)")

# --- variable absente / vide : tout reste actif
for env in ({}, {"MODULES": ""}):
    verifier(M.modules_actifs(env, cat) == ids and not M.agents_exclus(env, cat) and not M.outils_exclus(env, cat)
             and M.sections_actives(env, cat) == M.toutes_sections(cat), "MODULES %s : tous les modules, rien d'exclu"
             % ("absent" if not env else "vide"))
    p = M.calculer_profils(dict(env, COMPOSE_PROFILES="vllm,comfyui,terminal"), cat)
    verifier(p[:3] == ["vllm", "comfyui", "terminal"] and set(cat["historique"]["profils"]) <= set(p),
             "installation historique : profils existants gardes + services autrefois toujours demarres")
    verifier(M.reglages_env(env, cat) == {}, "installation historique : aucun reglage .env impose")

# --- choix explicite
p = M.calculer_profils({"MODULES": "minimal", "COMPOSE_PROFILES": "vllm,comfyui,terminal,automatisations"}, cat)
verifier(p == ["vllm", "terminal"], "minimal : backend de chat et bac a sable (administrateur) gardes, profils des modules retires (%s)" % p)
admin = {"stack_health", "langfuse_tracing", "rapport_quotidien", "portainer_docker", "litellm_gateway"}
verifier(not (admin & M.outils_exclus({"MODULES": "minimal"}, cat)), "minimal : outils de l'administrateur jamais exclus")
p = M.calculer_profils({"MODULES": "images,automatisations", "COMPOSE_PROFILES": "llamacpp"}, cat)
verifier(p == ["llamacpp", "comfyui", "automatisations"], "liste : profils dans l'ordre (%s)" % p)
verifier(M.reglages_env({"MODULES": "premium"}, cat) == {"EXTRACTEUR_PDF": "vlm", "COMFYUI_AUDIO": "true"},
         "premium : PDF lus par la vision, audio actif")
verifier(M.reglages_env({"MODULES": "standard"}, cat) == {"EXTRACTEUR_PDF": "docling", "COMFYUI_AUDIO": "false"},
         "standard : Docling, pas d'audio")
verifier(M.agents_exclus({"MODULES": "standard"}, cat) == {"video-director"}, "standard : seul Video Director exclu")
verifier("conseil" not in M.outils_exclus({"MODULES": "agent-commercial"}, cat),
         "outil partage (conseil) garde si un module qui l'utilise est actif")
verifier({"mail_imap", "agenda_caldav", "conseil", "donnees_publiques"} <= M.outils_exclus({"MODULES": "minimal"}, cat),
         "minimal : outils mail, agenda, conseil, donnees publiques exclus")
verifier({"mail_imap", "agenda_caldav"} <= M.outils_exclus({"MODULES": "premium"}, cat),
         "premium : outils mail et agenda maison remplaces par Open WebUI (non installes)")
verifier(M.sections_actives({"MODULES": "images"}, cat) == set(), "sans module de modeles : aucune section")

# --- ecriture du .env : toutes les occurrences, droits conserves, cle ajoutee si absente
with tempfile.TemporaryDirectory() as d:
    f = os.path.join(d, ".env")
    with open(f, "w") as h:
        h.write("A=1\nCOMPOSE_PROFILES=\n# COMPOSE_PROFILES=commentaire\nCOMPOSE_PROFILES=vllm\nB=2")
    os.chmod(f, 0o600)
    M.poser_env({"COMPOSE_PROFILES": "x,y", "MODULES": "standard"}, f)
    txt = open(f).read()
    verifier(txt == "A=1\nCOMPOSE_PROFILES=x,y\n# COMPOSE_PROFILES=commentaire\nCOMPOSE_PROFILES=x,y\nB=2\nMODULES=standard\n",
             "poser_env : cle en double remplacee partout, commentaire intact, nouvelle cle ajoutee")
    verifier(oct(os.stat(f).st_mode & 0o777) == "0o600", "poser_env : droits du .env conserves")

# --- grille de prix (avec ou sans config/tarifs.json)
g = M.grille(M.developper("standard", cat), cat)
verifier("| Socle |" in g and "**Total**" in g and "Images" in g, "grille : socle, modules et total")

# --- compose : services de chaque prereglage (lecture seule)
def services(profils):
    r = subprocess.run(["docker", "compose", "--env-file", "versions.env", "--env-file", ".env" if os.path.exists(os.path.join(ROOT, ".env")) else ".env.example", "config", "--services"],
                       cwd=ROOT, capture_output=True, text=True,
                       env=dict(os.environ, COMPOSE_PROFILES=",".join(profils), POSTGRES_PASSWORD="x"))
    return set(r.stdout.split()) if r.returncode == 0 else None


s_min = services(M.calculer_profils({"MODULES": "minimal", "COMPOSE_PROFILES": "terminal"}, cat))  # install.sh pose terminal
if s_min is None:
    print("--  docker compose config indisponible (variables) : controle des services saute")
else:
    verifier(set(cat["socle"]["services"]) <= s_min, "minimal : tout le socle demarre")
    trop = s_min & {"n8n", "studio-video", "comfyui", "stt", "tts", "obscura", "diarization"}
    verifier(not trop, "minimal : aucun service de module %s" % (sorted(trop) or ""))
    verifier({"langfuse-web", "clickhouse", "portainer"} <= s_min, "minimal : outils de l'administrateur gardes (Langfuse, ClickHouse, Portainer)")
    s_prem = services(M.calculer_profils({"MODULES": "premium", "COMPOSE_PROFILES": ""}, cat))
    verifier({"n8n", "langfuse-web", "studio-video", "comfyui", "stt", "tts", "obscura", "portainer"} <= s_prem,
             "premium : services des modules presents")

# --- prompt des orchestrateurs selon les modules
spec = importlib.util.spec_from_file_location("cwa", os.path.join(ICI, "create-webui-agents.py"))
cwa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cwa)
manifest = json.load(open(os.path.join(ROOT, "openwebui-agents", "manifest.json")))
orch = [a for a in manifest["agents"] if a["id"] == "orchestrateur"][0]
brut = cwa.lire_prompt(orch, os.path.join(ROOT, "openwebui-agents", orch["dir"]))
tous_outils = [t for x in orch["tools"] for t in (x if isinstance(x, list) else [x])]
cwa.AGENTS_METIER = {a for m in cat["modules"] for a in m.get("agents", [])}
cwa.MODULES_CONNUS = ids


def rendu(valeur, outils):
    env = {"MODULES": valeur}
    cwa.MODULES_ACTIFS = M.modules_actifs(env, cat)
    cwa.AGENTS_PRESENTS = man_agents - M.agents_exclus(env, cat)
    return cwa.filtrer_prompt(brut, outils)


sans_balises = "\n".join(l for l in brut.split("\n") if not l.strip().startswith("<!-- si:") and not l.strip().startswith("<!-- fin:"))
import re  # noqa: E402
verifier(rendu("premium", tous_outils) == re.sub(r"\n{3,}", "\n\n", sans_balises), "premium : prompt identique (balises retirees seulement)")
socle = ["searxng_search", "docling_documents", "fileshed", "documents_office", "extraction_factures", "web_lecture",
         "vision_images", "lancer_agent", "sub_agent", "stack_health", "rustfs_storage"]
r = rendu("minimal", socle)
verifier("`generer_image`" not in r and "`generer_musique`" not in r and "`video-director`" not in r
         and "`commercial`" not in r and "Directeur Artistique" not in r and "obscura_" not in r,
         "minimal : ni images, ni musique, ni agents, ni navigateur dans le prompt")
verifier("`rechercher_web`" in r and "`creer_document_word`" in r and "`convertir_document`" in r,
         "minimal : recherche web, documents et lecture gardes")
verifier("<!--" not in r and "| Agent | `agent` | Pour |" not in r, "minimal : ni balise, ni tableau d'agents vide")
std_outils = socle + ["comfyui_images", "whisper_diarization", "kokoro_voice", "n8n_automation", "server:mcp:obscura",
                      "conseil"]
r = rendu("standard", std_outils)
verifier("`generer_image`" in r and "`video-director`" not in r and "`generer_musique`" not in r
         and "`commercial`" in r and "`directeur-artistique`" in r, "standard : images et agents metier, sans video ni musique")
verifier("`transcrire_audio`" in r, "standard : transcription gardee (fonction d'un des deux outils de transcription)")

print("\n%s" % ("Test des modules : OK" if not echecs else "%d verification(s) en echec" % echecs))
sys.exit(1 if echecs else 0)
