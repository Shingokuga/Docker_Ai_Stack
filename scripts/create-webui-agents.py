#!/usr/bin/env python3
"""create-webui-agents.py — Cree dans Open WebUI les agents declares dans openwebui-agents/manifest.json.

Enchaine apres create-webui-tools.py (install.sh) et se relance a la demande : ./stack agents [id].
Pour chaque agent :
  1. BASES DE CONNAISSANCES (stockees dans Qdrant) : une base par groupe de skills, synchronisee de
     facon INCREMENTALE (seuls les fichiers nouveaux / modifies / supprimes sont envoyes) ;
  2. SKILLS : un skill Open WebUI par skill du depot (SKILL.md + fichiers joints), mis a jour seulement
     si leur contenu a change ;
  3. MODELE : « Video Director », fonde sur le modele de chat de la stack, avec son prompt systeme
     (<dossier>/prompt.md), ses 3 suggestions, ses bases, ses skills et ses outils.

Droits : un agent « acces: admin » n'est lisible que par les administrateurs ; les autres sont partages en lecture avec le
groupe des comptes non admin (GROUPE_UTILISATEURS du .env, cree au besoin). Le script regle aussi la compaction du
contexte (COMPACTION_SEUIL_JETONS, defaut 100 000).

Idempotent : sans changement dans le depot, rien n'est renvoye. Un agent modifie a la main dans
l'interface est ECRASE par la version du depot (le depot fait foi) ; les outils/valves ne sont pas touches.

Usage : create-webui-agents.py [id-agent ...] [--no-knowledge]
"""
import argparse
import base64
import hashlib
import json
import os
import sys
import re
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webui_common import (GRANT_ALL_READ, ROOT, assurer_groupe, attendre_embeddings, connect, err, grant_groupe, info, items,  # noqa: E402
                          ok, poser_droits, probe, probe_embeddings, read_env, regler_compaction, warn)

AGENTS_DIR = os.path.join(ROOT, "openwebui-agents")
ICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#1f2937"/>'
    '<rect x="11" y="27" width="42" height="25" rx="3" fill="#f59e0b"/>'
    '<path d="M11 24 L16 13 L26 13 L21 24 Z M27 24 L32 13 L42 13 L37 24 Z M43 24 L48 13 L53 13 L53 24 Z" fill="#f9fafb"/>'
    '<circle cx="32" cy="40" r="6" fill="#1f2937"/></svg>'
)
ICON = "data:image/svg+xml;base64," + base64.b64encode(ICON_SVG.encode()).decode()


# Icone par defaut des modeles sans icone propre (agents sans icone.png, pipes, modeles de base). Open WebUI 0.13
# refuse les images SVG des modeles (il affiche alors son logo) : il faut un PNG.
ICONE_DEFAUT = os.path.join(ROOT, "openwebui-ui", "marque", "icone-modeles.png")


def png_data_url(chemin):
    if os.path.isfile(chemin):
        with open(chemin, "rb") as f:
            return "data:image/png;base64," + base64.b64encode(f.read()).decode()
    return None


def icone_agent(agent_dir):
    """Icone propre a l'agent : icone.png dans son dossier (carre, 256 px suffisent : affichee a 40 px, stockee en
    base64 dans la fiche du modele). Absente : icone par defaut (ICONE_DEFAUT), sinon l'ancienne icone commune.
    Reappliquee a chaque ./stack agents."""
    return png_data_url(os.path.join(agent_dir, "icone.png")) or png_data_url(ICONE_DEFAUT) or ICON


def icones_par_defaut(api, deja):
    """Donne ICONE_DEFAUT aux autres modeles (pipes comme rapport_quotidien et veille, modeles de base) qui n'ont pas
    d'icone utilisable (aucune, SVG refuse, ou logo d'origine). Une icone choisie a la main n'est jamais remplacee.
    Un modele sans fiche (pipe) en recoit une sans droit de lecture : il reste aux administrateurs, comme avant."""
    icone = png_data_url(ICONE_DEFAUT)
    if not icone:
        return True
    code, rep = api.call("GET", "/api/models")
    if code != 200:
        warn("Icones par defaut : liste des modeles illisible (" + str(code) + ")")
        return False
    poses, ok_ = 0, True
    for m in items(rep):
        mid = m.get("id")
        if not mid or mid in deja:
            continue
        code, fiche = api.call("GET", "/api/v1/models/model?id=" + urllib.parse.quote(mid))
        if code == 200 and isinstance(fiche, dict) and fiche.get("id") == mid:
            meta = dict(fiche.get("meta") or {})
            actuelle = meta.get("profile_image_url") or ""
            if actuelle.startswith("data:image/png") or actuelle.startswith("data:image/jpeg") or actuelle.startswith("data:image/webp") or actuelle.startswith("http"):
                continue
            meta["profile_image_url"] = icone
            corps = {"id": mid, "name": fiche.get("name") or mid, "base_model_id": fiche.get("base_model_id"),
                     "meta": meta, "params": fiche.get("params") or {}, "is_active": fiche.get("is_active", True),
                     "access_grants": [{"principal_type": g["principal_type"], "principal_id": g["principal_id"],
                                        "permission": g["permission"]} for g in (fiche.get("access_grants") or [])]}
            code, rep2 = api.call("POST", "/api/v1/models/model/update", corps)
        else:
            corps = {"id": mid, "name": m.get("name") or mid, "meta": {"profile_image_url": icone}, "params": {},
                     "is_active": True, "access_grants": []}
            code, rep2 = api.call("POST", "/api/v1/models/create", corps)
        if code == 200:
            poses += 1
        else:
            ok_ = False
            warn("Icone par defaut refusee pour « " + mid + " » : " + str(code) + " " + str(rep2)[:120])
    ok("Icone par defaut posee sur %d modele(s) sans icone" % poses)
    return ok_


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ fichiers du depot
def skill_files(skill_dir):
    """{chemin relatif: texte} pour tous les fichiers d'un skill (SKILL.md inclus)."""
    out = {}
    for d, dn, fn in os.walk(skill_dir):
        dn.sort()
        for f in sorted(fn):
            p = os.path.join(d, f)
            with open(p, encoding="utf-8") as fh:
                out[os.path.relpath(p, skill_dir).replace(os.sep, "/")] = fh.read()
    return out


def kb_documents(skills_dir, skills):
    """Documents d'une base : tous les fichiers des skills du groupe, dedoublonnes par contenu.

    Un meme fichier existe souvent dans plusieurs skills (le routeur remotion-best-practices embarque une
    copie des autres). On garde l'exemplaire le moins profond (sa skill d'origine) : une recherche ne doit
    pas renvoyer trois fois le meme texte. Nom du document = <skill>--<chemin avec -->."""
    candidats = []
    for ordre, s in enumerate(skills):
        for rel, texte in skill_files(os.path.join(skills_dir, s["id"])).items():
            data = texte.encode("utf-8")
            candidats.append((rel.count("/"), ordre, s["id"], rel, hashlib.sha256(data).hexdigest(), data))
    candidats.sort(key=lambda c: (c[0], c[1], c[3]))
    vus, docs = set(), {}
    for _, _, sid, rel, sha, data in candidats:
        if sha in vus or not data.strip():
            continue
        vus.add(sha)
        docs[sid + "--" + rel.replace("/", "--")] = (data, sha)
    return docs


def dir_documents(dossier):
    """Documents d'une base alimentee par un dossier de fichiers .md/.txt (ex. guide d'utilisation)."""
    docs = {}
    for f in sorted(os.listdir(dossier)):
        if f.endswith((".md", ".txt")):
            with open(os.path.join(dossier, f), "rb") as fh:
                data = fh.read()
            if data.strip():
                docs[f] = (data, hashlib.sha256(data).hexdigest())
    return docs


def documents_base(kb, skills_dir, index):
    if kb.get("docs_dir_racine"):  # base propre a l'installation (ex. data/lecons/valides, ecrite par ./stack lecons)
        dossier = os.path.join(ROOT, kb["docs_dir_racine"])
        try:
            os.makedirs(dossier, exist_ok=True)
        except OSError:
            # Instance client : data/ appartient a root (cree par Docker pour Postgres) et le dossier n'a pas pu etre cree.
            # Une instance cliente n'a pas de lecons du proprietaire : base vide, pas d'echec.
            return {}
        return dir_documents(dossier)
    if kb.get("docs_dir"):
        return dir_documents(os.path.join(AGENTS_DIR, kb["docs_dir"]))
    return kb_documents(skills_dir, [s for s in index if s["kb"] == kb["kb"]])


# ------------------------------------------------------------------ bases de connaissances
def echantillon(docs, nom):
    """KB_ECHANTILLON=<pourcentage> (.env, VM de test : install.sh --bases-echantillon) : n'indexer qu'une part fixe
    des documents de chaque base (au moins 1, toujours les memes : ordre alphabetique). Sans GPU, l'indexation
    complete prend pres d'une heure. Jamais chez un client : ses agents perdraient l'essentiel de leurs sources."""
    try:
        pct = float(read_env().get("KB_ECHANTILLON") or 0)
    except ValueError:
        pct = 0
    if not docs or pct <= 0 or pct >= 100:
        return docs
    garder = sorted(docs)[:max(1, int(round(len(docs) * pct / 100.0)))]
    info("« " + nom + " » : echantillon de test " + str(len(garder)) + "/" + str(len(docs)) + " documents (KB_ECHANTILLON="
         + str(int(pct) if pct == int(pct) else pct) + " %)")
    return {f: docs[f] for f in garder}


def find_kb(api, name):
    for chemin in ("/api/v1/knowledge/search?query=" + urllib.parse.quote(name), "/api/v1/knowledge/"):
        code, rep = api.call("GET", chemin)
        if code == 200:
            for k in items(rep):
                if k.get("name") == name:
                    return k["id"]
    return None


def ensure_kb(api, kb):
    kid = find_kb(api, kb["name"])
    if kid:
        return kid
    code, rep = api.call("POST", "/api/v1/knowledge/create",
                         {"name": kb["name"], "description": kb["description"], "access_grants": GRANT_ALL_READ})
    if code == 200 and isinstance(rep, dict) and rep.get("id"):
        return rep["id"]
    err("Base « " + kb["name"] + " » non creee (" + str(code) + ") : " + str((rep or {}).get("detail", rep))[:200]
        + ". Verifie que le service d'embeddings (bge-embed) tourne.")
    return None


def sync_kb(api, kid, name, docs):
    manifest = [{"filename": fn, "path": "", "checksum": sha, "size": len(data)} for fn, (data, sha) in docs.items()]
    code, diff = api.call("POST", "/api/v1/knowledge/" + kid + "/sync/diff", {"manifest": manifest}, timeout=120)
    if code != 200 or not isinstance(diff, dict):
        err("« " + name + " » : comparaison impossible (" + str(code) + ") : " + str((diff or {}).get("detail", diff))[:200])
        return False
    ajout, modif, suppr = diff.get("added", []), diff.get("modified", []), diff.get("deleted", [])
    a_envoyer = [x["filename"] for x in ajout + modif]
    perimes = [x["stale_file_id"] for x in modif] + [x["file_id"] for x in suppr]
    if not a_envoyer and not perimes:
        ok("« " + name + " » a jour (" + str(diff.get("unmodified_count", len(docs))) + " documents)")
        return True
    info("« " + name + " » : " + str(len(ajout)) + " nouveau(x), " + str(len(modif)) + " modifie(s), "
         + str(len(suppr)) + " supprime(s) — indexation dans Qdrant...")

    ids, echecs, t0 = [], [], time.time()
    for n, fn in enumerate(a_envoyer, 1):
        rep = None
        for essai in range(3):
            # extraction synchrone : l'ajout par lot reutilise le contenu extrait a l'upload
            code, rep = api.upload(fn, docs[fn][0], "?process=true&process_in_background=false")
            if code == 200 and isinstance(rep, dict) and rep.get("id"):
                break
            time.sleep(2 * (essai + 1))
        else:
            echecs.append(fn + " : envoi refuse (" + str((rep or {}).get("detail", rep))[:120] + ")")
            continue
        ids.append(rep["id"])
        if n % 40 == 0:
            info("  " + str(n) + "/" + str(len(a_envoyer)) + " fichiers envoyes")
    # Nettoyage AVANT l'ajout : Open WebUI refuse un document dont le contenu existe deja dans la
    # collection (meme contenu, nom different = renommage). Sans cet ordre, un skill renomme est
    # rejete comme doublon alors que son ancien nom n'est pas encore supprime.
    if perimes:
        api.call("POST", "/api/v1/knowledge/" + kid + "/sync/cleanup", {"file_ids": perimes, "dir_ids": []}, timeout=300)
    # indexation (calcul des embeddings) par lots : un echec n'arrete pas les autres lots
    for i in range(0, len(ids), 10):
        lot = ids[i:i + 10]
        code, rep = api.call("POST", "/api/v1/knowledge/" + kid + "/files/batch/add",
                             [{"file_id": f} for f in lot], timeout=1800)
        if code != 200:
            echecs.append("lot " + str(i // 10 + 1) + " : " + str((rep or {}).get("detail", rep))[:160])
        else:
            # Open WebUI repond 200 meme quand il retire des fichiers qu'il n'a pas pu indexer :
            # la seule preuve est la liste des fichiers effectivement rattaches a la base.
            acceptes = {f.get("id") for f in ((rep or {}).get("files") or [])}
            ids_rejetes = [f for f in lot if f not in acceptes]
            if ids_rejetes:
                echecs.append(str(len(ids_rejetes)) + " fichier(s) du lot " + str(i // 10 + 1) + " non indexe(s)")
        if (i // 10 + 1) % 5 == 0:
            info("  " + str(min(i + 10, len(ids))) + "/" + str(len(ids)) + " fichiers indexes")
    code, rep = api.call("GET", "/api/v1/knowledge/" + kid + "/files?page=1")
    total = rep.get("total") if isinstance(rep, dict) and "total" in rep else None
    if total != len(docs):
        echecs.append("la base contient " + str(total) + " document(s) pour " + str(len(docs)) + " attendus")
    for e in echecs[:5]:
        warn("« " + name + " » : " + e)
    if echecs:
        warn("« " + name + " » : " + str(len(echecs)) + " echec(s) ; relance ./stack agents pour reessayer.")
        return False
    ok("« " + name + " » : " + str(len(a_envoyer)) + " document(s) indexe(s) en " + str(int(time.time() - t0)) + " s")
    return True


# ------------------------------------------------------------------ skills
def sync_skills(api, skills_dir, skills):
    """Cree / met a jour les skills ; retourne les ids disponibles dans Open WebUI."""
    dispo, echecs, crees, majs, inchanges = [], [], 0, 0, 0
    for s in skills:
        fichiers = skill_files(os.path.join(skills_dir, s["id"]))
        # Open WebUI exige SKILL.md a la racine de la liste des fichiers (le contenu en derive)
        joints = [{"path": p, "content": t} for p, t in sorted(fichiers.items())]
        empreinte = hashlib.sha256(json.dumps([s["name"], s["description"], joints], ensure_ascii=False,
                                               sort_keys=True).encode()).hexdigest()[:12]
        etiquette = "sha:" + empreinte
        corps = {"id": s["id"], "name": s["name"], "description": s["description"],
                 "files": joints, "meta": {"tags": [s["kb"], etiquette]}, "is_active": True}
        code, actuel = api.call("GET", "/api/v1/skills/id/" + s["id"])
        if code == 200 and isinstance(actuel, dict) and actuel.get("id") == s["id"]:
            if etiquette in ((actuel.get("meta") or {}).get("tags") or []) and actuel.get("is_active", True):
                inchanges += 1
                dispo.append(s["id"])
                continue
            # Open WebUI 0.13.5 : mise a jour des fichiers d'un skill = verrou optimiste (expected_version_id,
            # la version lue juste avant). Un skill sans version (cree avant) est supprime puis recree, meme id.
            if actuel.get("version_id"):
                corps["expected_version_id"] = actuel["version_id"]
                code, rep = api.call("POST", "/api/v1/skills/id/" + s["id"] + "/update", corps, timeout=300)
            else:
                api.call("DELETE", "/api/v1/skills/id/" + s["id"] + "/delete")
                corps["access_grants"] = GRANT_ALL_READ
                code, rep = api.call("POST", "/api/v1/skills/create", corps, timeout=300)
            verbe = "maj"
        else:
            corps["access_grants"] = GRANT_ALL_READ
            code, rep = api.call("POST", "/api/v1/skills/create", corps, timeout=300)
            verbe = "cree"
        if code == 200 and isinstance(rep, dict) and rep.get("id"):
            dispo.append(s["id"])
            if verbe == "cree":
                crees += 1
            else:
                majs += 1
        else:
            echecs.append(s["id"] + " (" + str(code) + ") : " + str((rep or {}).get("detail", rep))[:160])
    for e in echecs:
        warn("skill " + e)
    (warn if echecs else ok)("Skills : " + str(crees) + " cree(s), " + str(majs) + " mis a jour, " + str(inchanges)
                             + " inchange(s)" + (", " + str(len(echecs)) + " EN ECHEC" if echecs else ""))
    return dispo


# ------------------------------------------------------------------ modele
def outils_voulus(agent, outils_dispo):
    """Outils a rattacher. Une entree peut etre une liste d'alternatives : on garde la PREMIERE
    disponible, jamais deux. Ex. ["whisper_diarization", "whisper_transcription"] : les deux exposent
    transcrire_audio ; cochees ensemble, Open WebUI renomme l'une et le prompt ne colle plus.
    Retourne (rattaches, absents)."""
    rattaches, absents = [], []
    for t in agent.get("tools", []):
        choix = t if isinstance(t, list) else [t]
        trouve = next((c for c in choix if c in outils_dispo), None)
        if trouve:
            rattaches.append(trouve)
        else:
            absents.append(" ou ".join(choix))
    return rattaches, absents


def skills_references(api, agent):
    """Skills d'un AUTRE agent (deja crees dans Open WebUI) que cet agent utilise aussi, sans copie."""
    dispo = []
    for sid in agent.get("skill_refs", []):
        code, rep = api.call("GET", "/api/v1/skills/id/" + sid)
        if code == 200 and isinstance(rep, dict) and rep.get("id") == sid:
            dispo.append(sid)
        else:
            info("skill de reference absent, non attache : " + sid + " (cree par un autre agent : ./stack agents)")
    return dispo


def sous_agents_disponibles(api, agent):
    """Agents que cet agent peut lancer avec l'outil natif delegate_task (meta.subagents.model_ids).
    Seuls ceux qui existent dans Open WebUI (crees avant lui, ensemble AGENT_SET actif) sont gardes."""
    dispo = []
    for mid in agent.get("subagents", []):
        code, rep = api.call("GET", "/api/v1/models/model?id=" + urllib.parse.quote(mid))
        if code == 200 and isinstance(rep, dict) and rep.get("id") == mid:
            dispo.append(mid)
    return dispo


def activer_sous_agents(api):
    """Reglages admin > Sous-agents : interrupteur global, desactive par defaut dans Open WebUI 0.13.5.
    Sans lui, l'outil delegate_task n'est propose a aucun modele."""
    code, conf = api.call("GET", "/api/v1/configs/subagents")
    if code != 200 or not isinstance(conf, dict):
        err("Sous-agents : configuration illisible (" + str(code) + ")")
        return False
    if conf.get("ENABLE_SUBAGENTS"):
        return True
    corps = dict(conf, ENABLE_SUBAGENTS=True, SUBAGENTS_SYSTEM_PROMPT=conf.get("SUBAGENTS_SYSTEM_PROMPT") or "")
    code, rep = api.call("POST", "/api/v1/configs/subagents", corps)
    if code != 200:
        err("Sous-agents non actives (" + str(code) + ") : " + str((rep or {}).get("detail", rep))[:160])
        return False
    ok("Sous-agents actives (Reglages admin > Sous-agents)")
    return True


def lire_prompt(agent, agent_dir):
    """Prompt systeme du depot : prompt.md, suivi des complements « prompt_extra » de cet agent
    (ex. orchestrateur-spark : meme prompt que L'orchestrateur + consignes propres au modele sans vision)."""
    morceaux = []
    for nom in [agent["prompt"]] + list(agent.get("prompt_extra") or []):
        with open(os.path.join(agent_dir, nom), encoding="utf-8") as f:
            morceaux.append(f.read().strip())
    if "lecons-llm" in (agent.get("knowledge") or []):
        morceaux.append(PIED_LECONS)
    texte = "\n\n".join(morceaux)
    outils = set()
    for t in agent.get("tools") or []:
        outils.update(t if isinstance(t, list) else [t])
    # Fileshed : tout agent qui l'a recoit la regle de passage de fichiers entre agents, et la liste des fonctions
    # shed_* si son prompt ne les decrit pas deja (sinon « la seule liste qui existe » lui ferait refuser l'outil).
    if "fileshed" in outils:
        texte += "\n\n" + (PIED_FICHIERS if "`shed_import`" in texte else PIED_FILESHED_FONCTIONS + "\n\n" + PIED_FICHIERS)
    # Recherche web : astuce de contournement quand SearXNG est en panne, commune a tous les agents qui cherchent.
    if "searxng_search" in outils:
        texte += "\n\n" + (PIED_WEB if "lire_page_web" in texte else PIED_WEB_LECTURE + "\n" + PIED_WEB)
    return texte


PIED_FILESHED_FONCTIONS = (
    "## Fileshed — fonctions disponibles (s'ajoutent à ta liste de fonctions)\n"
    "`shed_import(import_all=true)` copie les fichiers joints à la conversation dans la zone `uploads` · "
    "`shed_tree(zone, path, depth)` · `shed_read(zone, path)` · `shed_create_file(zone, path, content)` (texte brut seulement) · "
    "`shed_rename(zone, old_path, new_path)` · `shed_move_uploads_to_storage(src, dest)` · `shed_delete(zone, path)` "
    "(seulement sur demande explicite) · `shed_zip` / `shed_unzip` · `shed_exec(zone, cmd, args)` (commandes simples : `ls`, `mkdir`, `cp`, `wc`…) · "
    "`shed_link_create(zone, path)` (lien de téléchargement à donner à chaque livraison de fichier) · `shed_help(howto)`. "
    "Zones : `uploads` (fichiers joints, lecture seule), `storage` (espace de travail libre), `documents` (versionné). "
    "Les chemins sont relatifs à la zone, sans son nom : `zone=\"storage\", path=\"projets/notes.md\"`, jamais `path=\"storage/projets/notes.md\"`. "
    "Fileshed n'écrit que du texte : jamais pour fabriquer un Word, un PDF, un Excel ou un PowerPoint.")

PIED_FICHIERS = (
    "## Passer un fichier à un autre agent (ou en recevoir un)\n"
    "Les agents de l'utilisateur partagent le **même Fileshed** : c'est le seul moyen fiable de se passer un fichier. "
    "Recopier un contenu long dans une consigne ou une réponse le tronque ou le déforme.\n"
    "- **Tu transmets** : écris le fichier dans la zone `storage` (`shed_create_file`) ou range-le (`shed_move_uploads_to_storage`), "
    "puis donne dans ta consigne ou ta réponse le **chemin exact** et la zone (`storage` · `projets/client/brief.md`). "
    "Vérifie qu'il existe (`shed_tree` ou `shed_read`) avant d'annoncer qu'il est déposé.\n"
    "- **Tu reçois** un chemin : lis-le avec `shed_read(zone, path)` ; s'il est introuvable, `shed_tree` pour le chercher, "
    "et dis-le si tu ne le trouves pas. N'invente jamais le contenu d'un fichier que tu n'as pas lu.\n"
    "- Un fichier **joint à la conversation** est lu avec l'outil de lecture de documents ; `shed_import` seulement pour le ranger ou le manipuler.")

PIED_WEB_LECTURE = (
    "- `lire_page_web(url, question)` — lit une page web ou un PDF en ligne (texte propre, sans menus).")

PIED_WEB = (
    "## Recherche web : si SearXNG ne donne rien\n"
    "Si `rechercher_web` (SearXNG) renvoie des résultats hors sujet, vides ou des erreurs de moteurs suspendus : "
    "ne conclus pas sur un échec. Contourne avec `lire_page_web` en demandant directement une page de résultats, "
    "une requête à la fois :\n"
    "- `https://lite.duckduckgo.com/lite/?q=MOTS-CLES` (le plus fiable)\n"
    "- `https://search.marginalia.nu/search?query=MOTS-CLES` (bonus, sites de niche)\n"
    "- `https://www.qwant.com/?q=MOTS-CLES`\n"
    "Encode les accents en `%C3%A9` etc. Lis la page, garde les titres + URLs utiles, puis `lire_page_web` sur chaque "
    "URL retenue pour lire l'article en entier. Cite les URLs réellement lues.")


# Ajoute a tout agent rattache a la base « Lecons pour LLM » (./stack lecons) : sans cette consigne, un agent ne pense
# pas a la consulter (mesure du 2026-12-08 : base remplie, aucune baisse des erreurs d'outils). L'agent mentionne la
# lecon qu'il applique : c'est la trace verifiable que la base sert (eval-lecons ne mesure que la baisse des erreurs,
# pas que les lecons sont effectivement lues et appliquees).
PIED_LECONS = (
    "## Leçons déjà apprises sur les outils\n"
    "Avant ton premier appel d'un outil que tu n'as pas encore utilisé dans cette conversation (surtout `executer_video`, "
    "`shed_exec`, `voir_image`, le stockage, `lancer_agent`, `ask_user`), et APRÈS toute erreur d'outil, cherche son nom "
    "dans la base de connaissances « Leçons pour LLM » : elle dit comment éviter les erreurs déjà rencontrées. "
    "Applique la leçon avant de réessayer ; ne réessaie jamais le même appel à l'identique. "
    "Quand une leçon t'a évité une erreur, mentionne-la brièvement (titre ou « réf. … ») dans ta réponse : "
    "c'est la trace qui montre que la base est réellement utile.")


def ouvrir_modele_de_base(api, base_id, grants):
    """Un compte non administrateur ne peut utiliser un agent que s'il peut aussi LIRE son modele de base : Open WebUI
    0.13.5 remonte toute la chaine base_model_id (access_control.has_base_model_access) et refuse au premier maillon
    sans droit, ou sans ligne en base, par « Model not found ». Le modele « chat » n'a au depart aucun droit : tous les
    agents repondaient « Model not found » aux collegues. On lui ajoute les droits de lecture de l'agent (il reste
    masque du selecteur ; sans outil ni prompt, il peut moins que lui), et on le cree s'il n'existe pas encore.
    grants vide (agent reserve aux administrateurs) : rien a ouvrir."""
    if not grants:
        return True
    cle = lambda g: (g.get("principal_type"), g.get("principal_id"), g.get("permission"))  # noqa: E731
    code, m = api.call("GET", "/api/v1/models/model?id=" + urllib.parse.quote(base_id))
    if code == 200 and isinstance(m, dict) and m.get("id") == base_id:
        actuels = [{"principal_type": g["principal_type"], "principal_id": g["principal_id"], "permission": g["permission"]}
                   for g in (m.get("access_grants") or [])]
        manquants = [g for g in grants if cle(g) not in {cle(a) for a in actuels}]
        if not manquants:
            return True
        ok_ = poser_droits(api, "model", base_id, actuels + manquants, base_id)
        verbe = "ouvert en lecture"
    else:
        corps = {"id": base_id, "name": base_id, "meta": {"hidden": base_id == MAIN_MODEL_ID}, "params": {}, "is_active": True,
                 "access_grants": grants}
        code, rep = api.call("POST", "/api/v1/models/create", corps)
        ok_ = code == 200
        if not ok_:
            err("Modele de base « " + base_id + " » non enregistre (" + str(code) + ") : " + str((rep or {}).get("detail", rep))[:160])
        verbe = "enregistre (lecture ouverte)"
    if not ok_:
        err("Les comptes non administrateurs recevront « Model not found » sur les agents fondes sur « " + base_id + " ».")
        return False
    ok("Modele de base « " + base_id + " » " + verbe + " (les agents qui reposent dessus sont utilisables par leurs lecteurs)")
    return True


def droits_agent(agent, gid):
    """Lecture de l'agent : administrateurs seulement (acces: admin), sinon le groupe des comptes non admin (tous les
    comptes si le groupe n'a pas pu etre cree)."""
    if agent.get("acces") == "admin":
        return []
    return grant_groupe(gid) if gid else GRANT_ALL_READ


def sommaire_fiches(api, kid, nom):
    """Sommaire d'une base de fiches (un fichier = une question) a la fin du prompt : le modele voit les questions
    couvertes et lit la bonne fiche en un appel view_file, sans lister la base. Base illisible : rien (pas d'echec)."""
    fiches, page = [], 1
    while page <= 10:
        code, rep = api.call("GET", "/api/v1/knowledge/" + kid + "/files?page=" + str(page))
        lot = (rep or {}).get("items") or [] if code == 200 and isinstance(rep, dict) else []
        fiches += [(f.get("filename") or "", f.get("id")) for f in lot if f.get("id")]
        if not lot or len(fiches) >= ((rep or {}).get("total") or 0):
            break
        page += 1
    if not fiches:
        return ""
    lignes = ["- " + re.sub(r"\.(md|txt)$", "", n) + " → `" + i + "`" for n, i in sorted(fiches)]
    return ("\n\n## Fiches pratiques (base « " + nom + " »)\n\nChaque fiche répond à un type de question : appels exacts, "
            "jeux vérifiés, pièges, exemple vérifié. **Avant tout autre appel**, si la question correspond à une fiche, "
            "lis-la avec `view_file(file_id=\"<identifiant>\")` puis suis-la. Aucune ne correspond : lis « Trouver un jeu "
            "de données qui n'est pas dans les fiches ».\n\n" + "\n".join(lignes))


# ---- Modules (config/modules.json) : le prompt ne parle que de ce qui est installe ----
TOOLS_DIR = os.path.join(ROOT, "openwebui-tools")
AGENTS_PRESENTS = None  # ids des agents crees dans cette instance (main) ; None = pas de filtrage des agents
MODULES_ACTIFS = None   # modules actifs (scripts/modules.py) ; None = catalogue absent
AGENTS_METIER = set()   # agents rattaches a un module (ceux que l'orchestrateur peut deleguer)
MODULES_CONNUS = set()  # identifiants du catalogue


def fonctions_des_outils():
    """{fonction: ids des outils qui l'exposent} pour tous les outils du depot (methodes publiques de la classe Tools), plus les
    fonctions du navigateur MCP Obscura (prefixe obscura_)."""
    res = {}
    try:
        with open(os.path.join(TOOLS_DIR, "manifest.json"), encoding="utf-8") as f:
            outils = json.load(f)["tools"]
    except (OSError, ValueError, KeyError):
        return res
    for t in outils:
        try:
            with open(os.path.join(TOOLS_DIR, t["file"]), encoding="utf-8") as f:
                source = f.read()
        except OSError:
            continue
        m = re.search(r"^class Tools\b.*?(?=^class |\Z)", source, re.S | re.M)
        if not m:
            continue
        for nom in re.findall(r"^    (?:async )?def ([a-z][a-z0-9_]*)\(\s*self", m.group(0), re.M):
            res.setdefault(nom, set()).add(t["id"])
    return res


FONCTIONS = None
_BALISE = re.compile(r"^<!--\s*(si|fin):([a-z0-9-]+)\s*-->\s*$")


def filtrer_prompt(texte, outils_rattaches):
    """Retire du prompt ce qui n'est pas installe ici :
    - blocs <!-- si:X --> ... <!-- fin:X --> : gardes si X est un module actif, ou pour X = agents s'il reste au moins
      un agent metier ; les balises elles-memes sont toujours retirees ;
    - une ligne qui cite `<id>` d'un agent absent (tableau des agents, delegation) ;
    - une ligne dont toutes les fonctions citees (`nom`) appartiennent a des outils non rattaches a cet agent."""
    global FONCTIONS
    if FONCTIONS is None:
        FONCTIONS = fonctions_des_outils()
    rattaches = set(outils_rattaches)
    absentes = {f for f, ts in FONCTIONS.items() if not (ts & rattaches)}
    absentes |= {f for f in re.findall(r"`(obscura_[a-z_]+)`", texte)} if "server:mcp:obscura" not in rattaches else set()
    agents_absents = set()
    if AGENTS_PRESENTS is not None:
        agents_absents = {a for a in AGENTS_METIER if a not in AGENTS_PRESENTS}
    sortie, garder = [], [True]
    parent_retire = False
    for ligne in texte.split("\n"):
        b = _BALISE.match(ligne.strip())
        if b:
            if b.group(1) == "si":
                x = b.group(2)
                # module inconnu du catalogue (renomme, ou passe dans le socle) : le bloc est garde
                ok_ = (bool(AGENTS_METIER & (AGENTS_PRESENTS or AGENTS_METIER)) if x == "agents"
                       else (MODULES_ACTIFS is None or x in MODULES_ACTIFS or x not in MODULES_CONNUS))
                garder.append(garder[-1] and ok_)
            elif len(garder) > 1:
                garder.pop()
            continue
        if not garder[-1]:
            continue
        # sous-puce d'une puce retiree : retiree avec elle
        if ligne.startswith("  ") and ligne.lstrip().startswith("- ") and parent_retire:
            continue
        if not ligne.startswith(" "):
            parent_retire = False
        cites = re.findall(r"`([a-z][a-z0-9_-]*)[`(]", ligne)  # `nom` ou `nom(parametres)`
        fonctions = [c for c in cites if c in FONCTIONS or c.startswith("obscura_")]
        if ligne.startswith("|"):
            # ligne de tableau : on juge sur la premiere colonne (la fonction ou l'agent decrit)
            premiere = re.findall(r"`([a-z][a-z0-9_-]*)[`(]", ligne.split("|")[1] if ligne.count("|") > 1 else "")
            if any(c in agents_absents or (c in absentes) for c in premiere):
                continue
        elif ligne.startswith("- « ") and fonctions and fonctions[0] in absentes:
            # commande courte (« demande » : fonction) dont la fonction principale n'est pas installee
            parent_retire = True
            continue
        if any(c in agents_absents for c in cites) or (fonctions and all(c in absentes for c in fonctions)):
            parent_retire = not ligne.startswith(" ")
            continue
        sortie.append(ligne)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(sortie))


def sync_agent(api, agent, agent_dir, kb_ids, kb_defs, skill_ids, outils_dispo, gid=None):
    prompt = lire_prompt(agent, agent_dir)
    outils, absents_outils = outils_voulus(agent, outils_dispo)
    # Aucun agent metier installe (prereglage minimal) : rien a deleguer, l'outil lancer_agent (dont la description
    # cite les agents) n'est pas rattache, et la delegation native est coupee plus bas.
    sans_agents = AGENTS_PRESENTS is not None and not (AGENTS_METIER & AGENTS_PRESENTS)
    if sans_agents:
        outils = [o for o in outils if o != "lancer_agent"]
    try:
        import modules as _modules
        hors_modules = _modules.outils_exclus()
    except (ImportError, OSError, ValueError):
        hors_modules = set()
    absents_outils = [t for t in absents_outils if not set(t.split(" ou ")) <= hors_modules]
    prompt = filtrer_prompt(prompt, outils)
    sous_agents = sous_agents_disponibles(api, agent) if agent.get("subagents") else []
    for t in absents_outils:
        info("outil absent, non attache : " + t + " (service inactif ?). ./stack outils puis ./stack agents l'ajoutera.")
    savoirs = [{"id": kb_ids[k], "name": kb_defs[k]["name"], "description": kb_defs[k]["description"], "type": "collection"}
               for k in agent.get("knowledge", []) if k in kb_ids]
    # Un prompt qui cite une base non rattachee ordonne a l agent de chercher dans le vide
    # (indexation sautee, embeddings indisponibles, install --no-knowledge). On le dit clairement.
    absentes = [kb_defs[k]["name"] for k in agent.get("knowledge", []) if k not in kb_ids]
    if absentes:
        prompt += ("\n\n> **Bases de connaissances indisponibles dans cette instance** : "
                   + ", ".join('« ' + n + ' »' for n in absentes)
                   + ". Ne cherche pas dedans. Appuie-toi sur tes skills, sur les fichiers qui y sont joints "
                   + "et sur la recherche web.")
    if agent.get("sommaire_base") in kb_ids:
        prompt += sommaire_fiches(api, kb_ids[agent["sommaire_base"]], kb_defs[agent["sommaire_base"]]["name"])
    corps = {
        "id": agent["id"], "name": agent["name"], "base_model_id": agent["base_model"], "is_active": True,
        "params": {"system": prompt},
        "meta": {
            "description": agent["description"], "profile_image_url": icone_agent(agent_dir),
            "suggestion_prompts": [{"title": s["title"], "content": s["content"]} for s in agent.get("suggestions", [])],
            "tags": [{"name": t} for t in agent.get("tags", [])],
            "knowledge": savoirs, "toolIds": outils, "skillIds": skill_ids,
        },
        "access_grants": droits_agent(agent, gid),
    }
    if agent.get("subagents"):
        # meta.subagents reste necessaire : Core y verifie l'agent demande, meme via lancer_agent.
        corps["meta"]["subagents"] = {"model_ids": sous_agents}
        # delegate_task natif donne a l'agent lance les outils du DELEGANT (Open WebUI 0.13 : un Video Director lance
        # par l'orchestrateur n'avait pas le studio) et son model_id est facultatif. L'outil lancer_agent lui donne
        # SES outils, avec l'agent obligatoire : quand il est rattache, on retire delegate_task pour qu'il n'y ait
        # qu'une facon de deleguer. Sans lui, delegate_task reste (mieux qu'aucune delegation).
        if "lancer_agent" in outils or sans_agents:
            corps["meta"]["builtinTools"] = {"subagents": False}
        else:
            warn("outil lancer_agent absent : delegation par delegate_task (l'agent lance aura les outils de « "
                 + agent["name"] + " », pas les siens). ./stack outils puis ./stack agents.")
    # Aucun agent ne garde delegate_task (decision du 2026-12-06) : il se delegue a lui-meme. lancer_agent et sub_agent
    # sont des outils a part, non concernes.
    corps["meta"].setdefault("builtinTools", {})["subagents"] = False
    # Aucun agent ne peut creer d'outil ni modifier un modele (dont le sien) : outils integres « tools » et « models »
    # d'Open WebUI. Decision du 2026-12-18 : a rouvrir au cas par cas, sur retour d'utilisateurs.
    corps["meta"]["builtinTools"]["tools"] = False
    corps["meta"]["builtinTools"]["models"] = False
    # outil_skills false : Open WebUI 0.13 injecte a chaque tour un appel cache list_available_skills avec TOUS les
    # skills lisibles par le compte (ceux des autres agents compris, ~19 000 caracteres) : sur un « bonjour »,
    # l'orchestrateur enchainait view_skill puis generer_image. Sans l'outil, ni liste ni view_skill ; et sans skillIds,
    # rien n'est injecte a la place dans le prompt systeme.
    if agent.get("outil_skills") is False:
        corps["meta"]["builtinTools"] = {**corps["meta"].get("builtinTools", {}), "skills": False}
        if skill_ids and not agent.get("skills_injectes"):
            warn("« " + agent["name"] + " » : outil_skills false, les skills rattaches (" + ", ".join(skill_ids)
                 + ") seraient injectes en entier dans chaque prompt : retire-les du manifeste.")
    # Capacites declarees (ex. orchestrateur-spark : vision false). Les autres restent a leur defaut (actives).
    # vision false : Open WebUI remplace les images des resultats d'outils par « [image] » au lieu de les envoyer
    # a un modele qui ne sait pas les lire (llama.cpp sans mmproj rejetterait toute la requete).
    if agent.get("capabilities"):
        corps["meta"]["capabilities"] = dict(agent["capabilities"])
    # Fonctionnalites actives des l'ouverture d'une conversation avec cet agent (ex. ["code_interpreter"] : les calculs
    # passent par du vrai code, jamais de tete). L'utilisateur peut toujours les couper dans la barre de saisie.
    if agent.get("features_defaut"):
        corps["meta"]["defaultFeatureIds"] = list(agent["features_defaut"])
    # Plafond de tours d'appels d'outils par reponse, lu par le filtre global plafond_appels_outils (sans lui, c'est le
    # reglage d'Open WebUI : 1024). Absent = aucun plafond propre a cet agent.
    if agent.get("max_appels_outils"):
        corps["meta"]["max_tool_calls"] = int(agent["max_appels_outils"])
    # Questions de suivi : Open WebUI n'a qu'un reglage global ; « suivis » false est lu par openwebui-ui/loader.js,
    # qui retire la demande de questions de suivi a l'envoi d'un message a cet agent.
    if agent.get("questions_suivi") is False:
        corps["meta"]["suivis"] = False
    # Outils integres d'Open WebUI inutiles a l'agent (ex. memoire : appel en plus a chaque tour, et souvenirs
    # personnels qui n'ont rien a faire dans une recherche de donnees publiques).
    for outil in agent.get("outils_integres_coupes", []):
        corps["meta"].setdefault("builtinTools", {})[outil] = False
    if agent.get("interne"):
        # Agent d'usage interne (appele par l'interface, ex. le bouton Reformuler) : absent du selecteur, sans aucun
        # outil integre (il ne fait que reecrire un texte).
        corps["meta"]["hidden"] = True
        corps["meta"]["builtinTools"] = {k: False for k in ("time", "memory", "chats", "notes", "knowledge", "channels",
                                                           "web_search", "image_generation", "code_interpreter", "skills",
                                                           "subagents")}
    code, actuel = api.call("GET", "/api/v1/models/model?id=" + urllib.parse.quote(agent["id"]))
    if code == 200 and isinstance(actuel, dict) and actuel.get("id") == agent["id"]:
        code, rep = api.call("POST", "/api/v1/models/model/update", corps)
        verbe = "mis a jour"
    else:
        code, rep = api.call("POST", "/api/v1/models/create", corps)
        verbe = "cree"
        if code != 200:  # existe peut-etre sans etre visible via GET : on retente en mise a jour
            code, rep = api.call("POST", "/api/v1/models/model/update", corps)
            verbe = "mis a jour"
    if code == 200 and not poser_droits(api, "model", agent["id"], corps["access_grants"], agent["name"]):
        return False
    if code == 200:
        ok("Modele « " + agent["name"] + " » " + verbe + " : " + str(len(savoirs)) + " base(s), " + str(len(skill_ids))
           + " skill(s), " + str(len(outils)) + " outil(s), " + str(len(corps["meta"]["suggestion_prompts"])) + " suggestions"
           + ((", " + str(len(corps["meta"]["subagents"]["model_ids"])) + " sous-agent(s)") if "subagents" in corps["meta"] else "")
           + (", administrateurs seulement" if not corps["access_grants"] else ""))
        return ouvrir_modele_de_base(api, agent["base_model"], corps["access_grants"])
    err("Modele « " + agent["name"] + " » refuse (" + str(code) + ") : " + str((rep or {}).get("detail", rep))[:240])
    return False


MAIN_MODEL_ID = "chat"


def definir_par_defaut(api, agent_id):
    """L'agent devient le modele par defaut des nouvelles conversations (Reglages admin > Modeles) et
    passe en tete du selecteur. Le modele principal « chat » est MASQUE (meta.hidden), pas desactive :
    tous les agents reposent sur lui (base_model_id = chat), le desactiver les casserait."""
    code, conf = api.call("GET", "/api/v1/configs/models")
    if code != 200 or not isinstance(conf, dict):
        err("Modele par defaut non regle : configuration illisible (" + str(code) + ")")
        return False
    ordre = [m for m in (conf.get("MODEL_ORDER_LIST") or []) if m != agent_id]
    # Agents epingles par defaut dans la colonne de gauche (chaque utilisateur peut ensuite epingler/desepingler les siens) :
    # AGENTS_EPINGLES (.env, identifiants separes par des virgules), defaut = l'agent par defaut + les agents metier.
    epingles = (read_env().get("AGENTS_EPINGLES") or ",".join(
        [agent_id, "directeur-artistique", "video-director", "compte-rendu-reunion", "commercial", "marketing",
         "juridique"]))
    voulu = dict(conf, DEFAULT_MODELS=agent_id, MODEL_ORDER_LIST=([agent_id] + ordre) if ordre else None,
                 DEFAULT_PINNED_MODELS=epingles)
    if voulu != conf:
        code, rep = api.call("POST", "/api/v1/configs/models", voulu)
        if code != 200:
            err("Modele par defaut non regle (" + str(code) + ") : " + str((rep or {}).get("detail", rep))[:160])
            return False
    ok("Modele par defaut : « " + agent_id + " »")

    code, m = api.call("GET", "/api/v1/models/model?id=" + MAIN_MODEL_ID)
    if code != 200 or not isinstance(m, dict) or m.get("id") != MAIN_MODEL_ID:
        info("Modele principal « " + MAIN_MODEL_ID + " » introuvable : rien a masquer")
        return True
    meta = dict(m.get("meta") or {})
    if meta.get("hidden"):
        return True
    meta["hidden"] = True
    corps = {"id": MAIN_MODEL_ID, "name": m.get("name") or MAIN_MODEL_ID, "meta": meta, "params": m.get("params") or {},
             "is_active": m.get("is_active", True),
             "access_grants": [{"principal_type": g["principal_type"], "principal_id": g["principal_id"],
                                "permission": g["permission"]} for g in (m.get("access_grants") or [])]}
    if m.get("base_model_id"):
        corps["base_model_id"] = m["base_model_id"]
    code, rep = api.call("POST", "/api/v1/models/model/update", corps)
    if code != 200:
        err("Modele principal non masque (" + str(code) + ") : " + str((rep or {}).get("detail", rep))[:160])
        return False
    ok("Modele principal « " + corps["name"] + " » masque du selecteur (les agents reposent toujours sur lui)")
    return True


def ensure_rag_usable(api, env):
    """Open WebUI 0.13.5 : si la recherche hybride est active mais que le reranker externe est
    injoignable, la requete echoue en 400 (TypeError NoneType vs float dans le tri des scores).
    Le reranker est un service GPU : chez un client sans GPU (palier S) il n'est pas demarre, et TOUT
    le RAG serait casse. On desactive donc la recherche hybride quand le reranker ne repond pas, et on
    la reactive quand il repond (meilleure qualite des resultats)."""
    ns = api.call("GET", "/api/v1/configs/namespace/rag")[1] or {}
    actuel = ns.get("rag.enable_hybrid_search")
    rerank_ok = probe("bge-rerank", "/health", port=8080)
    veut = str(env.get("ENABLE_RAG_HYBRID_SEARCH", "true")).lower() in ("1", "true", "yes") and rerank_ok
    if actuel == veut:
        return veut
    code, rep = api.call("POST", "/api/v1/configs/import", {"config": {"rag.enable_hybrid_search": veut}}, timeout=60)
    if code == 200:
        if veut:
            ok("Recherche hybride activee (reranker joignable)")
        else:
            warn("Reranker indisponible : recherche hybride desactivee (le RAG reste operationnel en recherche vectorielle simple)")
    else:
        err("Impossible de regler la recherche hybride (" + str(code) + ") : " + str((rep or {}).get("detail", rep))[:160])
    return veut


def retirer_agents_exclus(api, exclus):
    """Module retire (./stack modules) : l'agent disparait du selecteur. Les conversations restent ; ./stack agents
    le recree si le module revient."""
    for aid in sorted(exclus):
        code, fiche = api.call("GET", "/api/v1/models/model?id=" + urllib.parse.quote(aid))
        if code != 200 or not isinstance(fiche, dict) or fiche.get("id") != aid:
            continue  # absent : rien a retirer
        code, _ = api.call("POST", "/api/v1/models/model/delete", {"id": aid})
        if code == 200:
            info("agent « " + aid + " » retire (module non installe)")
        else:
            warn("agent « " + aid + " » : retrait refuse (" + str(code) + ")")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("agents", nargs="*")
    ap.add_argument("--no-knowledge", action="store_true", help="ne touche pas aux bases (rapide)")
    ap.add_argument("--sets", help="ensembles d'agents a creer (defaut : AGENT_SET du .env, sinon 'clients')")
    args = ap.parse_args()

    manifest = load_json(os.path.join(AGENTS_DIR, "manifest.json"))
    kb_defs = {k["id"]: k for k in manifest["knowledge"]}
    env = read_env()
    api, active = connect(env)
    code, rep = api.call("GET", "/api/v1/tools/")
    outils_dispo = {t["id"] for t in items(rep)} if code == 200 else set()

    sets = [s.strip() for s in (args.sets or env.get("AGENT_SET", "clients")).split(",") if s.strip()]
    info("Ensembles d'agents : " + ", ".join(sets))
    resultat = 0 if regler_compaction(api, env) else 1
    defaut_groupe = [a["id"] for a in manifest["agents"] if a.get("default_groupe") and (not a.get("sets") or set(a["sets"]) & set(sets))]
    gid = assurer_groupe(api, env, defaut_groupe[:1])
    global AGENTS_PRESENTS, MODULES_ACTIFS, AGENTS_METIER, MODULES_CONNUS
    try:
        import modules as mods_
        cat_ = mods_.catalogue()
        MODULES_ACTIFS = mods_.modules_actifs(cat=cat_)
        exclus = mods_.agents_exclus(cat=cat_)
        AGENTS_METIER = {a for m in cat_["modules"] for a in m.get("agents", [])}
        MODULES_CONNUS = {m["id"] for m in cat_["modules"]}
    except (ImportError, OSError, ValueError) as e:
        warn("modules : catalogue illisible (" + str(e) + "), tous les agents sont crees")
        exclus = set()
    AGENTS_PRESENTS = {a["id"] for a in manifest["agents"]
                       if not (a.get("sets") and not (set(a["sets"]) & set(sets))) and a["id"] not in exclus
                       and not [s for s in a.get("requires", []) if s not in active]}
    if exclus and not args.agents:
        retirer_agents_exclus(api, exclus)
    for agent in manifest["agents"]:
        if args.agents and agent["id"] not in args.agents:
            continue
        if agent.get("sets") and not (set(agent["sets"]) & set(sets)):
            info("Agent « " + agent["name"] + " » ignore (ensemble " + ", ".join(agent["sets"]) + ")")
            continue
        if agent["id"] in exclus:
            info("agent « " + agent["name"] + " » ignore (module non installe, ./stack modules)")
            continue
        manque = [s for s in agent.get("requires", []) if s not in active]
        if manque:
            info("agent « " + agent["name"] + " » ignore (service inactif : " + ", ".join(manque) + ")")
            continue
        info("Agent « " + agent["name"] + " »")
        ensure_rag_usable(api, env)
        agent_dir = os.path.join(AGENTS_DIR, agent["dir"])
        skills_dir = os.path.join(agent_dir, "skills")
        index = load_json(os.path.join(agent_dir, "skills.json"))["skills"]

        kb_ids = {}
        # Sans service d embeddings, indexer une base echoue fichier par fichier (chaque echec attend
        # le timeout). On attend le demarrage du service (LiteLLM : migrations Prisma, plusieurs
        # minutes) puis on verifie une fois pour toutes : on cree l agent sans ses bases plutot que
        # de laisser l installation trainer.
        embeddings_ok = attendre_embeddings(env) if agent.get("knowledge") else True
        if not embeddings_ok:
            warn("Service d embeddings indisponible : pas de (re)indexation des bases de connaissances. Les bases deja existantes restent rattachees a l agent ; relancez ./stack agents quand le service embeddings est demarre.")
        for kid in agent.get("knowledge", []):
            if not embeddings_ok:
                # on ne peut pas indexer, mais on ne DETACHE jamais une base deja rattachee
                # (sinon une panne passagere des embeddings pendant une mise a jour viderait les agents)
                existant = find_kb(api, kb_defs[kid]["name"])
                if existant:
                    kb_ids[kid] = existant
                continue
            kb = kb_defs[kid]
            docs = echantillon(documents_base(kb, skills_dir, index), kb["name"])
            if args.no_knowledge:
                existant = find_kb(api, kb["name"])
                if existant:
                    kb_ids[kid] = existant
                continue
            reel = ensure_kb(api, kb)
            if not reel:
                resultat = 1
                continue
            kb_ids[kid] = reel
            if not sync_kb(api, reel, kb["name"], docs):
                resultat = 1
        skill_ids = sync_skills(api, skills_dir, index) if index else []
        if len(skill_ids) < len(index):
            resultat = 1
        skill_ids += [s for s in skills_references(api, agent) if s not in skill_ids]
        if not sync_agent(api, agent, agent_dir, kb_ids, kb_defs, skill_ids, outils_dispo, gid):
            resultat = 1
        elif agent.get("default") and not definir_par_defaut(api, agent["id"]):
            resultat = 1
        if agent.get("subagents") and not activer_sous_agents(api):
            resultat = 1
    if not args.agents:  # passage complet : les autres modeles recoivent l'icone par defaut
        if not icones_par_defaut(api, {a["id"] for a in manifest["agents"]}):
            resultat = 1
        # guide de l'interface (agents, tuiles, menu « ? ») et bandeaux : scripts/guide-interface.py
        import subprocess
        if subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "guide-interface.py")]).returncode != 0:
            resultat = 1
        # transcription / voix : adresse du service stt dans la config audio d'Open WebUI (scripts/config-voix.py)
        if subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "config-voix.py")]).returncode != 0:
            resultat = 1
    return resultat


if __name__ == "__main__":
    sys.exit(main())
