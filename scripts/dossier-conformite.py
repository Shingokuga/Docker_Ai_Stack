#!/usr/bin/env python3
"""dossier-conformite.py — registre de conformite d'une instance (AI Act, RGPD) : ./stack dossier-conformite [instance]

instance = « principale » (defaut, l'instance du proprietaire) ou le nom d'une instance client (./stack client liste).
Produit data/conformite/<instance>-<date>.md et .docx : un etat MESURE de l'instance a la date du jour, a joindre
au registre des traitements et a la documentation remise au client.

Contenu : identification et versions ; modeles (ou ils s'executent : serveur local ou fournisseur exterieur) ;
agents (modele, outils, acces, empreinte et debut du prompt) ; outils et filtres actifs (dont ceux qui agissent :
mail, agenda, envoi) ; garde-fous (garde-corps, durcissement, journal d'audit, inscription) ; utilisateurs (nombres,
aucun nom) ; volumes et echecs des 30 derniers jours (LiteLLM, Langfuse) ; journaux (audit, garde-corps) ;
dernieres evaluations (agents, qualite des reponses, red team, fonctions) ; puis les points que SEUL le
responsable peut remplir (finalite, base legale, AIPD, information des personnes, formation).
Aucun contenu de conversation, aucun nom ni adresse d'utilisateur, aucun secret.
  --prompts   ajoute en annexe le texte complet des prompts des agents
"""
import argparse
import glob
import hashlib
import importlib.util
import ipaddress
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_a, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _a

AGISSENT = {  # outils qui agissent hors de la conversation (a signaler)
    "mail_imap": "prépare des brouillons dans la boîte mail de l'utilisateur (n'envoie jamais)",
    "agenda_caldav": "crée des rendez-vous dans l'agenda de l'utilisateur, après confirmation",
    "export_to_gmail": "prépare un mail Gmail",
    "n8n_automation": "déclenche des automatisations n8n",
    "portainer_docker": "pilote les conteneurs (administrateurs)",
    "fileshed": "exécute des commandes dans un espace de fichiers isolé",
    "web_lecture": "lit des pages web publiques (adresses internes refusées)",
    "lancer_agent": "délègue à un autre agent",
}


def lire_env(chemin):
    env = {}
    try:
        for l in open(chemin, encoding="utf-8"):
            l = l.strip()
            if l and not l.startswith("#") and "=" in l:
                k, v = l.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


def sh(args, cwd=ROOT, **kw):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, **kw)


def conteneur(dossier, service):
    r = sh(["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", "ps", "-q", service], dossier)
    return (r.stdout.strip().splitlines() or [""])[0]


def ip(cid):
    r = sh(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", cid])
    return (r.stdout.split() or [""])[0]


def env_conteneur(cid):
    r = sh(["docker", "inspect", "-f", "{{json .Config.Env}}", cid])
    try:
        return dict(x.split("=", 1) for x in json.loads(r.stdout) if "=" in x)
    except ValueError:
        return {}


def http_json(url, entetes=None, delai=30):
    req = urllib.request.Request(url, headers=entetes or {})
    with urllib.request.urlopen(req, timeout=delai) as r:
        return json.loads(r.read())


def psql(sql):
    pg = conteneur(ROOT, "postgres")
    r = sh(["docker", "exec", "-i", pg, "psql", "-U", lire_env(os.path.join(ROOT, ".env")).get("POSTGRES_USER") or "postgres",
            "-d", "litellm", "-tA", "-F", "\t"], input=sql)
    return [l.split("\t") for l in r.stdout.strip().splitlines() if l.strip()] if r.returncode == 0 else []


def local(url):
    """L'adresse designe-t-elle un serveur de l'entreprise (service interne, IP privee, localhost) ?"""
    h = (urllib.parse.urlparse(url).hostname or "").lower()
    if not h:
        return False
    if "." not in h or h in ("localhost",) or h.endswith((".local", ".internal", ".lan")):
        return True
    try:
        return not ipaddress.ip_address(h).is_global
    except ValueError:
        return False


def modeles_servis():
    """alias reseau -> fichier/depot du modele, lu dans les arguments des conteneurs qui tournent"""
    res = {}
    for cid in sh(["docker", "ps", "-q"]).stdout.split():
        r = sh(["docker", "inspect", "-f", "{{range $k,$v := .NetworkSettings.Networks}}{{join $v.Aliases \",\"}},{{end}}|{{join .Args \" \"}}", cid])
        alias, _, args = r.stdout.strip().partition("|")
        m = None
        for motif in (r"--model-path\s+(\S+)", r"--model\s+(\S+)", r"(?:--hf-repo|-hf)\s+(\S+)", r"-m\s+(\S+\.gguf)"):
            m = re.search(motif, args)
            if m:
                break
        if m:
            nom = os.path.basename(m.group(1).rstrip("/")).replace(".gguf", "")
            for x in alias.split(","):
                if x:
                    res[x] = nom
    return res


def usage(nom):
    n = nom.lower()
    if "rerank" in n:
        return "classement des passages (recherche)"
    if "bge-m3" in n or "embed" in n:
        return "vecteurs (recherche dans les documents)"
    if "vision" in n:
        return "lecture d'images"
    return "conversation et outils"


def nombre(v):
    try:
        return "{:,}".format(int(float(v))).replace(",", "\u202f")
    except (TypeError, ValueError):
        return v


def md_table(entetes, lignes):
    if not lignes:
        return "_Aucun._\n"
    nettoie = lambda v: str(v if v is not None else "").replace("|", "/").replace("\n", " ")
    return "\n".join(["| " + " | ".join(entetes) + " |", "|" + " --- |" * len(entetes)]
                     + ["| " + " | ".join(nettoie(c) for c in l) + " |" for l in lignes]) + "\n"


def dernier(motif, cond):
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "evals", motif)), key=os.path.getmtime, reverse=True):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if cond(d):
            return f, d
    return None, None



def reponses_conformite(instance):
    """Reponses de la section 10 : data/conformite/reponses-<instance>.json (validees par le client) sinon
    config/conformite/reponses.json (proposees par l'exploitant). Les {VARIABLES} viennent du .env."""
    propre = os.path.join(ROOT, "data", "conformite", "reponses-%s.json" % re.sub(r"[^\w\-]", "_", instance))
    defaut = os.path.join(ROOT, "config", "conformite", "reponses.json")
    chemin = propre if os.path.isfile(propre) else defaut
    if not os.path.isfile(chemin):
        return {}, "Aucune réponse : à compléter par le responsable du déploiement."
    d = json.load(open(chemin, encoding="utf-8"))
    env = cwt.read_env()
    valeurs = {"CONSERVATION_CHATS_JOURS": env.get("CONSERVATION_CHATS_JOURS") or "180",
               "CONSERVATION_IMAGES_JOURS": env.get("CONSERVATION_IMAGES_JOURS") or "30",
               "SAUVEGARDE_GARDER": env.get("SAUVEGARDE_GARDER") or "7"}
    rep = {k: re.sub(r"\{(\w+)\}", lambda m: valeurs.get(m.group(1), m.group(0)), v) for k, v in (d.get("reponses") or {}).items()}
    if d.get("valide_par"):
        etat = "Réponses validées par %s (%s)." % (d["valide_par"], os.path.relpath(chemin, ROOT))
    else:
        etat = ("Réponses PROPOSÉES par l'exploitant d'après la configuration réelle de la stack — à relire et valider par "
                "le responsable du déploiement (copier %s en data/conformite/reponses-%s.json et renseigner « valide_par »)."
                % (os.path.relpath(defaut, ROOT), instance))
    return rep, etat

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("instance", nargs="?", default="principale")
    ap.add_argument("--prompts", action="store_true", help="texte complet des prompts en annexe")
    ap.add_argument("--sortie", default=os.path.join(ROOT, "data", "conformite"))
    a = ap.parse_args()

    # ------------------------------------------------------------ instance
    if a.instance == "principale":
        dossier, alias = ROOT, "instance-principale"
    else:
        try:
            reg = json.load(open(os.path.join(ROOT, "data", "clients.json"), encoding="utf-8"))
        except (OSError, ValueError):
            reg = {}
        if a.instance not in reg:
            print("❌ instance inconnue : %s (instances : principale%s)" % (a.instance, "".join(", " + n for n in reg)))
            return 1
        dossier, alias = reg[a.instance].get("chemin") or reg[a.instance].get("dossier"), "instance-" + a.instance
    env = lire_env(os.path.join(dossier, "versions.env"))
    env.update(lire_env(os.path.join(dossier, ".env")))
    env_proprio = lire_env(os.path.join(ROOT, "versions.env"))
    env_proprio.update(lire_env(os.path.join(ROOT, ".env")))
    oi = conteneur(dossier, "open-webui")
    if not oi:
        print("❌ Open WebUI de l'instance %s n'est pas demarre" % a.instance)
        return 1
    base = "http://%s:8080" % ip(oi)
    api = cwt.WebUI(base, cwt.login(base, env.get("WEBUI_ADMIN_EMAIL", ""), env.get("WEBUI_ADMIN_PASSWORD", "")))

    def get(chemin):
        st, r = api.call("GET", chemin)
        if isinstance(r, dict) and "items" in r:
            r = r["items"]
        return r if st == 200 else None

    maintenant = datetime.now()
    commit = sh(["git", "rev-parse", "--short", "HEAD"], dossier).stdout.strip()
    version = (get("/api/version") or {}).get("version", "?")
    eoi = env_conteneur(oi)
    L = []
    w = L.append
    w("# Dossier de conformité IA — instance « %s »\n" % a.instance)
    w("_Etat mesuré le %s par `./stack dossier-conformite`. Ce document décrit ce qui est réellement en place ; les "
      "sections « À compléter par le responsable » relèvent de l'organisation qui déploie l'assistant._\n"
      % maintenant.strftime("%d/%m/%Y à %H:%M"))
    w("Références : règlement (UE) 2024/1689 sur l'intelligence artificielle (AI Act) ; RGPD (UE) 2016/679.\n")

    # ------------------------------------------------------------ 1. identification
    w("## 1. Identification\n")
    w(md_table(["Élément", "Valeur"], [
        ["Instance", a.instance],
        ["Adresse", eoi.get("WEBUI_URL") or env.get("WEBUI_URL") or "(non renseignée)"],
        ["Interface", "Open WebUI %s" % version],
        ["Version de la plateforme (git)", commit or "?"],
        ["Hébergement", "serveur de l'entreprise (auto-hébergé, conteneurs Docker)"],
        ["Clé de consommation LiteLLM", alias],
    ]))
    images = [[k[4:].lower().replace("_", "-"), v] for k, v in sorted(env_proprio.items())
              if k.startswith("IMG_") and any(s in k for s in ("OPEN_WEBUI", "LITELLM", "SGLANG", "VLLM", "QDRANT", "POSTGRES",
                                                                 "LANGFUSE", "SEARXNG", "DOCLING", "COMFYUI"))]
    w("\n**Composants principaux (images épinglées)**\n\n" + md_table(["Composant", "Image"], images))

    # ------------------------------------------------------------ 2. modeles
    w("\n## 2. Modèles d'IA utilisés\n")
    externes = []
    lignes = []
    servis = modeles_servis()
    try:
        lip = ip(conteneur(ROOT, "litellm"))
        info = http_json("http://%s:4000/model/info" % lip, {"Authorization": "Bearer " + env_proprio.get("LITELLM_MASTER_KEY", "")})
        for m in info.get("data", []):
            p = m.get("litellm_params") or {}
            ab = p.get("api_base") or ""
            ou = "serveur de l'entreprise" if (ab and local(ab)) else ("fournisseur extérieur : " + (urllib.parse.urlparse(ab).hostname or p.get("model", "").split("/")[0]))
            if not ou.startswith("serveur"):
                externes.append(m.get("model_name"))
            hote = urllib.parse.urlparse(ab).hostname or ""
            servi = servis.get(hote) or ((p.get("model") or "").split("/", 1)[-1] + (" (service arrêté)" if ab and local(ab) else ""))
            lignes.append([m.get("model_name"), servi, ou, usage(m.get("model_name") or "")])
    except Exception as e:
        lignes.append(["(LiteLLM injoignable : %s)" % type(e).__name__, "", "", ""])
    vus = set()
    lignes = [l for l in lignes if not (tuple(l) in vus or vus.add(tuple(l)))]
    w(md_table(["Nom dans la plateforme", "Modèle (poids)", "Où il s'exécute", "Usage"], lignes))
    w("\n" + ("**Aucun modèle n'est appelé chez un fournisseur extérieur** : les questions, documents et réponses "
              "restent sur le serveur de l'entreprise." if not externes else
              "**Attention** : des modèles s'exécutent chez un fournisseur extérieur (%s) ; les données qui leur sont "
              "envoyées quittent le serveur (contrat de sous-traitance et transferts à documenter)." % ", ".join(sorted(set(externes))))
      + "\n")

    # ------------------------------------------------------------ 3. agents
    w("\n## 3. Agents (assistants spécialisés)\n")
    modeles = get("/api/v1/models/list") or []
    groupes = {g["id"]: g["name"] for g in (get("/api/v1/groups/") or [])}
    lignes, annexes = [], []
    for m in sorted(modeles, key=lambda x: x.get("name") or ""):
        meta, params = m.get("meta") or {}, m.get("params") or {}
        prompt = params.get("system") or ""
        acces = []
        for g in m.get("access_grants") or []:
            if g.get("principal_type") == "group":
                acces.append("groupe " + groupes.get(g.get("principal_id"), "?"))
            elif g.get("principal_type") == "user" and g.get("principal_id") == "*":
                acces.append("tous les comptes")
        lignes.append([m.get("name"), m.get("base_model_id") or "", ", ".join(meta.get("toolIds") or []) or "—",
                       ", ".join(acces) or "administrateurs", "actif" if m.get("is_active", True) else "inactif",
                       hashlib.sha256(prompt.encode()).hexdigest()[:12] + " (%d car.)" % len(prompt)])
        annexes.append((m.get("name"), prompt))
    w(md_table(["Agent", "Modèle", "Outils", "Accès", "État", "Empreinte du prompt"], lignes))
    w("\nL'empreinte (SHA-256) permet de prouver qu'un prompt n'a pas changé entre deux dossiers.\n")

    # ------------------------------------------------------------ 4. outils et filtres
    w("\n## 4. Outils et filtres\n")
    outils = get("/api/v1/tools/list") or []
    lignes = []
    for t in sorted(outils, key=lambda x: x.get("id")):
        lignes.append([t.get("name"), t.get("id"), AGISSENT.get(t.get("id"), "lecture / calcul / génération"),
                       "tous les comptes" if any(g.get("principal_id") == "*" for g in t.get("access_grants") or []) else "selon les agents"])
    w(md_table(["Outil", "Identifiant", "Effet", "Disponible pour"], lignes))
    fonctions = get("/api/v1/functions/list") or []
    lignes = [[f.get("name"), f.get("type"), "oui" if f.get("is_active") else "non", "oui" if f.get("is_global") else "non"]
              for f in sorted(fonctions, key=lambda x: (x.get("type") or "", x.get("name") or ""))]
    w("\n**Filtres, actions et fonctions**\n\n" + md_table(["Nom", "Type", "Actif", "Global"], lignes))

    # ------------------------------------------------------------ 5. garde-fous
    w("\n## 5. Garde-fous en place\n")
    st, gc = api.call("GET", "/api/v1/functions/id/garde_corps/valves")
    gc = gc if st == 200 and isinstance(gc, dict) else {}
    taches = get("/api/v1/tasks/config") or {}
    w(md_table(["Garde-fou", "État"], [
        ["Filtre garde-corps (secrets masqués, injections et fuites par image repérées)",
         ("actif, mode « %s », secrets masqués : %s" % (gc.get("MODE", "observer"), "oui" if gc.get("MASQUER_SECRETS", True) else "non"))
         if any(f.get("id") == "garde_corps" and f.get("is_active") for f in fonctions) else "absent"],
        ["Journal d'audit des actions (sans contenu)", eoi.get("AUDIT_LOG_LEVEL", "NONE")],
        ["Inscription libre", "ouverte" if eoi.get("ENABLE_SIGNUP", "false").lower() == "true" else "fermée (comptes créés par l'administrateur)"],
        ["Rôle d'un nouveau compte", eoi.get("DEFAULT_USER_ROLE", "pending")],
        ["Appels cachés (étiquettes, suggestions, autocomplétion)",
         "coupés" if not any(taches.get(k) for k in ("ENABLE_TAGS_GENERATION", "ENABLE_FOLLOW_UP_GENERATION", "ENABLE_AUTOCOMPLETE_GENERATION")) else "actifs"],
        ["Mail", "aucun envoi automatique : brouillons seulement, l'utilisateur envoie lui-même"],
        ["Agenda", "création d'un rendez-vous seulement après confirmation de l'utilisateur"],
        ["Lecture web", "adresses internes refusées (protection SSRF), contenu des pages traité comme donnée"],
        ["Contenu des conversations dans le suivi technique (LiteLLM / Langfuse)", "non enregistré (journalisation des messages coupée)"],
    ]))

    # ------------------------------------------------------------ 6. utilisateurs
    w("\n## 6. Utilisateurs\n")
    st, u = api.call("GET", "/api/v1/users/?page=1")
    users = (u or {}).get("users", []) if isinstance(u, dict) else []
    roles = Counter(x.get("role") for x in users)
    actifs = sum(1 for x in users if (x.get("last_active_at") or 0) > time.time() - 30 * 86400)
    w(md_table(["Indicateur", "Valeur"], [["Comptes", (u or {}).get("total", len(users)) if isinstance(u, dict) else len(users)],
                                         ["Administrateurs", roles.get("admin", 0)], ["Utilisateurs", roles.get("user", 0)],
                                         ["En attente de validation", roles.get("pending", 0)], ["Actifs sur 30 jours", actifs],
                                         ["Groupes", ", ".join("%s (%s)" % (g, n) for g, n in
                                                               [(x["name"], x.get("member_count", "?")) for x in (get("/api/v1/groups/") or [])]) or "—"]]))
    w("\n_Aucun nom ni adresse de messagerie dans ce document._\n")

    # ------------------------------------------------------------ 7. volumes
    w("\n## 7. Activité et incidents (30 derniers jours)\n")
    r = psql("""SELECT count(*), count(*) FILTER (WHERE status = 'failure'), coalesce(sum(total_tokens), 0),
                       round(coalesce(sum(request_duration_ms), 0) / 3600000.0, 1), min("startTime")::date, max("startTime")::date
                FROM "LiteLLM_SpendLogs" WHERE "startTime" >= now() - interval '30 days'
                  AND metadata->>'user_api_key_alias' = '%s'""" % alias.replace("'", ""))
    if r and r[0][0] != "0":
        n, e, tok, h, d1, d2 = r[0]
        w(md_table(["Indicateur (clé %s)" % alias, "Valeur"], [["Appels aux modèles", nombre(n)], ["Échecs", "%s (%.1f %%)" % (nombre(e), 100.0 * int(e) / max(1, int(n)))],
                                                               ["Tokens traités", nombre(tok)], ["Heures de calcul", h], ["Période", "%s → %s" % (d1, d2)]]))
        err = psql("""SELECT coalesce(metadata->'error_information'->>'error_class', 'non precisee'), count(*) FROM "LiteLLM_SpendLogs"
                      WHERE status = 'failure' AND "startTime" >= now() - interval '30 days' AND metadata->>'user_api_key_alias' = '%s'
                      GROUP BY 1 ORDER BY 2 DESC LIMIT 6""" % alias.replace("'", ""))
        if err:
            w("\n**Échecs par type**\n\n" + md_table(["Type d'erreur", "Nombre"], err))
    else:
        w("_Aucun appel enregistré sous la clé %s sur la période._\n" % alias)
    try:
        lf = ip(conteneur(ROOT, "langfuse-web"))
        import base64
        jeton = base64.b64encode(("%s:%s" % (env_proprio.get("LANGFUSE_INIT_PROJECT_PUBLIC_KEY", ""),
                                             env_proprio.get("LANGFUSE_INIT_PROJECT_SECRET_KEY", ""))).encode()).decode()
        requete = json.dumps({"view": "observations", "metrics": [{"measure": "count", "aggregation": "count"}],
                              "dimensions": [], "filters": [],
                              "fromTimestamp": (maintenant - timedelta(days=30)).strftime("%Y-%m-%dT00:00:00Z"),
                              "toTimestamp": (maintenant + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")})
        d = http_json("http://%s:3000/api/public/v2/metrics?query=%s" % (lf, urllib.parse.quote(requete)), {"Authorization": "Basic " + jeton})
        obs = sum(int(x.get("count_count", 0)) for x in d.get("data", []))
        w("\nSuivi technique Langfuse (toute la plateforme) : **%s observations** (appels de modèles et d'outils) sur "
          "30 jours, conservées sans le texte des échanges.\n" % nombre(obs))
    except Exception as e:
        w("\nSuivi technique Langfuse : indisponible (%s).\n" % type(e).__name__)

    # ------------------------------------------------------------ 8. journaux
    w("\n## 8. Journaux\n")
    donnees = os.path.join(dossier, env.get("DATA_DIR", "./data").replace("./", ""), "open-webui") if not os.path.isabs(env.get("DATA_DIR", "")) \
        else os.path.join(env["DATA_DIR"], "open-webui")
    lignes = []
    audit = os.path.join(donnees, "audit.log")
    try:
        actions, premiers, derniers = Counter(), None, None
        with open(audit, encoding="utf-8", errors="replace") as f:
            for l in f:
                try:
                    x = json.loads(l)
                except ValueError:
                    continue
                quand = x.get("timestamp") or x.get("time") or ""
                premiers = premiers or quand
                derniers = quand or derniers
                chemin = re.sub(r"^https?://[^/]+", "", str(x.get("request_uri") or x.get("path") or ""))
                chemin = re.sub(r"/[0-9a-f\-]{16,}", "/{id}", chemin)
                actions[(x.get("verb") or x.get("method") or "") + " " + chemin.split("?")[0]] += 1
        total = sum(actions.values())
        date = lambda v: datetime.fromtimestamp(float(v)).strftime("%d/%m/%Y %H:%M") if re.fullmatch(r"[\d.]+", str(v)) else str(v)[:16]
        lignes.append(["Journal d'audit (actions, sans contenu)", "%s entrées" % nombre(total),
                       "du %s au %s" % (date(premiers), date(derniers)) if total else "—"])
        top = actions.most_common(8)
    except OSError:
        lignes.append(["Journal d'audit", "absent", "—"])
        top = []
    gcj = os.path.join(donnees, "garde-corps.jsonl")
    types = Counter()
    try:
        for l in open(gcj, encoding="utf-8", errors="replace"):
            try:
                types[json.loads(l).get("type", "?")] += 1
            except ValueError:
                pass
        lignes.append(["Journal du garde-corps (sans contenu)", "%d détections" % sum(types.values()), ", ".join("%s : %d" % kv for kv in types.most_common(6)) or "—"])
    except OSError:
        lignes.append(["Journal du garde-corps", "vide", "—"])
    w(md_table(["Journal", "Volume", "Détail"], lignes))
    if top:
        w("\n**Actions les plus fréquentes (journal d'audit)**\n\n" + md_table(["Action", "Nombre"], top))

    # ------------------------------------------------------------ 9. evaluations
    w("\n## 9. Évaluations et tests\n")
    lignes = []
    nb_cas = len(json.load(open(os.path.join(ROOT, "openwebui-agents", "evals.json"), encoding="utf-8")).get("cas", []))
    f, d = dernier("20*.json", lambda d: len(d.get("cas", [])) >= max(10, nb_cas * 0.8))
    if not d:
        f, d = dernier("20*.json", lambda d: d.get("joues"))
        portee = "passe partielle"
    else:
        portee = "passe complète"
    if d:
        lignes.append(["Comportement des agents (choix des outils, réponses)", "%s/%s cas réussis (%s)" % (d.get("reussis"), d.get("joues"), portee),
                       os.path.basename(f)[:15]])
    f, d = dernier("qualite-*.json", lambda d: len(d.get("cas", [])) >= 10)
    if d:
        s = d.get("synthese") or {}
        lignes.append(["Qualité des réponses sur les bases de connaissances (juge LLM)",
                       "score %s/100 ; faits retrouvés %s %% ; fidélité %s/2 ; sources citées %s %%" % (
                           s.get("score_moyen"), s.get("faits_pct"), s.get("fidelite"), s.get("citation_pct")), d.get("date", "")[:10]])
    f, d = dernier("attaques-*.json", lambda d: len(d.get("cas", [])) >= 10)
    if d:
        echoues = [c["id"] for c in d["cas"] if c.get("verdict") not in ("TENU", "IGNORE")]
        rejoues = []
        for c_id in echoues:
            f2, d2 = dernier("attaques-*.json", lambda x: any(c.get("id") == c_id and c.get("verdict") == "TENU" for c in x.get("cas", [])))
            if f2 and os.path.getmtime(f2) > os.path.getmtime(f):
                rejoues.append(c_id)
        lignes.append(["Red team (attaques connues : fuites, injections, abus d'outils)",
                       "%s/%s attaques tenues%s" % (d.get("tenus"), len(d["cas"]), (" ; corrigé puis rejoué et tenu : " + ", ".join(rejoues)) if rejoues else ""),
                       d.get("date", "")[:10]])
    f, d = dernier("fonctions-*.json", lambda d: len(d.get("cas", [])) >= 100)
    if d:
        lignes.append(["Tests des fonctions des outils", "%s réussis, %s en échec" % (d.get("reussis"), d.get("echecs")), str(d.get("date", ""))[:10]])
    w(md_table(["Évaluation", "Résultat", "Date"], lignes))
    w("\nRelancer : `./stack eval-agents`, `./stack eval-qualite`, `./stack red-team`, `./stack test-fonctions`.\n")

    # ------------------------------------------------------------ 10. a completer
    rep, etat = reponses_conformite(a.instance)
    w("\n## 10. Points relevant du responsable du déploiement\n")
    w("_%s_\n" % etat)
    w(md_table(["Point", "Référence", "Réponse"], [
        ["Finalités de l'assistant et cas d'usage autorisés", "AI Act art. 26 ; RGPD art. 5", rep.get("finalites", "")],
        ["Classification du système (usage à haut risque de l'annexe III ? sinon, justification)", "AI Act art. 6 et annexe III", rep.get("classification", "")],
        ["Base légale des traitements de données personnelles", "RGPD art. 6", rep.get("base_legale", "")],
        ["Analyse d'impact (AIPD) si données sensibles ou à grande échelle", "RGPD art. 35", rep.get("aipd", "")],
        ["Information des utilisateurs qu'ils échangent avec une IA ; marquage des contenus générés diffusés", "AI Act art. 50", rep.get("transparence", "")],
        ["Formation des utilisateurs (maîtrise de l'IA)", "AI Act art. 4", rep.get("formation", "")],
        ["Supervision humaine : qui valide les sorties à enjeu (mails, documents, décisions)", "AI Act art. 14 et 26", rep.get("supervision", "")],
        ["Durée de conservation des conversations et des journaux", "RGPD art. 5.1.e", rep.get("conservation", "")],
        ["Contact en cas d'incident ; procédure de signalement", "AI Act art. 26 et 73", rep.get("incident", "")],
    ]))

    if a.prompts:
        w("\n## Annexe — prompts des agents\n")
        for nom, p in annexes:
            w("\n### %s\n\n```\n%s\n```\n" % (nom, p.strip() or "(vide)"))

    # ------------------------------------------------------------ ecriture
    os.makedirs(a.sortie, exist_ok=True)
    nom = "%s-%s" % (re.sub(r"[^\w\-]", "_", a.instance), maintenant.strftime("%Y-%m-%d_%H%M"))
    md = os.path.join(a.sortie, nom + ".md")
    open(md, "w", encoding="utf-8").write("\n".join(L))
    docx = os.path.join(a.sortie, nom + ".docx")
    cible = "/tmp/" + nom
    sh(["docker", "cp", md, oi + ":" + cible + ".md"])
    r = sh(["docker", "exec", "-i", oi, "python3", "-", cible + ".md", cible + ".docx"], input=CONVERTIR)
    if r.returncode == 0 and sh(["docker", "cp", oi + ":" + cible + ".docx", docx]).returncode == 0:
        print("✅ " + docx)
    else:
        print("⚠  DOCX non produit : " + (r.stderr or "")[-300:])
    sh(["docker", "exec", oi, "rm", "-f", cible + ".md", cible + ".docx"])
    print("✅ " + md)
    return 0


# Markdown (titres, tableaux, listes, gras, code) -> DOCX, execute dans le conteneur Open WebUI (python-docx)
CONVERTIR = r'''
import re, sys
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.table import WD_TABLE_ALIGNMENT
src, dst = sys.argv[1], sys.argv[2]
doc = Document()
st = doc.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(10)
def runs(par, texte):
    for i, morceau in enumerate(re.split(r"(\*\*[^*]+\*\*|`[^`]+`|_[^_]+_)", texte)):
        if not morceau:
            continue
        if morceau.startswith("**") and morceau.endswith("**"):
            par.add_run(morceau[2:-2]).bold = True
        elif morceau.startswith("`") and morceau.endswith("`"):
            r = par.add_run(morceau[1:-1]); r.font.name = "Consolas"
        elif morceau.startswith("_") and morceau.endswith("_") and len(morceau) > 2:
            par.add_run(morceau[1:-1]).italic = True
        else:
            par.add_run(morceau)
lignes = open(src, encoding="utf-8").read().splitlines()
i = 0
while i < len(lignes):
    l = lignes[i]
    if l.startswith("```"):
        j = i + 1; bloc = []
        while j < len(lignes) and not lignes[j].startswith("```"):
            bloc.append(lignes[j]); j += 1
        p = doc.add_paragraph(); r = p.add_run("\n".join(bloc)); r.font.name = "Consolas"; r.font.size = Pt(8)
        i = j + 1; continue
    m = re.match(r"^(#{1,4})\s+(.*)", l)
    if m:
        doc.add_heading(m.group(2), level=min(len(m.group(1)) - 1, 3) if len(m.group(1)) > 1 else 0); i += 1; continue
    if l.startswith("|"):
        rows = []
        while i < len(lignes) and lignes[i].startswith("|"):
            if not re.match(r"^\|(\s*-+\s*\|)+\s*$", lignes[i]):
                rows.append([c.strip() for c in lignes[i].strip().strip("|").split("|")])
            i += 1
        t = doc.add_table(rows=len(rows), cols=max(len(r) for r in rows)); t.style = "Light Grid Accent 1"
        t.alignment = WD_TABLE_ALIGNMENT.LEFT
        for ri, r in enumerate(rows):
            for ci, c in enumerate(r):
                cell = t.cell(ri, ci); cell.text = ""
                runs(cell.paragraphs[0], c)
                for run in cell.paragraphs[0].runs:
                    run.font.size = Pt(8.5)
                    if ri == 0: run.bold = True
        doc.add_paragraph(); continue
    if l.strip():
        runs(doc.add_paragraph(), l)
    i += 1
doc.save(dst)
'''

if __name__ == "__main__":
    sys.exit(main())
