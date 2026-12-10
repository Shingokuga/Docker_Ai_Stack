#!/usr/bin/env python3
"""metabase-init.py — tableaux de bord d'usage, de cout et d'echecs de l'IA dans Metabase (./stack bi).

Prerequis : profil « bi » actif (COMPOSE_PROFILES=...,bi puis ./stack up) et secrets METABASE_* dans .env
(scripts/gen-secrets.sh). Idempotent : peut etre relance a volonte.

1. Postgres : base « metabase » (donnees internes de Metabase) et son compte ; dans la base litellm, schema « bi »
   avec la vue bi.appels (date, client = alias de la cle LiteLLM, modele, statut, classe d'erreur, tokens, duree,
   cout estime) et la table bi.tarifs ; compte « metabase_lecture » qui ne lit QUE le schema bi (jamais les tables
   de LiteLLM, ni aucun contenu de conversation).
2. Metabase : compte administrateur (WEBUI_ADMIN_EMAIL / METABASE_ADMIN_PASSWORD), connexion « Usage IA », collection
   « Stack IA » et tableau de bord « Usage et cout de l'IA » (indicateurs 30 jours, appels par jour, tokens par
   modele, par client, par client et par mois, par modele, temps de reponse, erreurs).
3. Verification : chaque question est executee ; code 1 si l'une echoue.

Les modeles locaux ne coutent rien a l'appel : le cout estime vient de bi.tarifs (euros par million de tokens en
entree / en sortie — par defaut le prix public du meme modele chez son editeur, ce que le client paierait en API —
ou euros par heure de calcul : electricite + amortissement du GPU).
  ./stack bi --tarif chat=0.35 --tarif bge-m3=0.05     (euros par heure de calcul)
  ./stack bi --tarif-tokens gpt-5=1.25/10              (euros par million de tokens entree/sortie)
  ./stack bi --refaire                                 (recree le tableau de bord et ses questions)
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLEAU = "Usage et coût de l'IA"
COLLECTION = "Stack IA"
CONNEXION = "Usage IA (LiteLLM)"


def ok(m):
    print("✅ " + m)


def info(m):
    print("ℹ  " + m)


def erreur(m):
    print("❌ " + m)


def lire_env():
    env = {}
    for nom in ("versions.env", ".env"):
        try:
            for l in open(os.path.join(ROOT, nom), encoding="utf-8"):
                l = l.strip()
                if l and not l.startswith("#") and "=" in l:
                    k, v = l.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
        except OSError:
            pass
    return env


def conteneur(service):
    r = subprocess.run(["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", "--profile", "bi",
                        "ps", "-q", service], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip().splitlines()[0] if r.stdout.strip() else ""


def psql(cid, user, base, sql):
    r = subprocess.run(["docker", "exec", "-i", cid, "psql", "-v", "ON_ERROR_STOP=1", "-U", user, "-d", base, "-tA"],
                       input=sql, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-600:])
    return r.stdout.strip()


VUE = r'''
CREATE SCHEMA IF NOT EXISTS bi;
CREATE TABLE IF NOT EXISTS bi.tarifs (
    modele text PRIMARY KEY,
    eur_par_million_entree numeric NOT NULL DEFAULT 0,
    eur_par_million_sortie numeric NOT NULL DEFAULT 0,
    eur_par_heure numeric NOT NULL DEFAULT 0,
    note text
);
COMMENT ON TABLE bi.tarifs IS 'Tarifs pour le cout estime (./stack bi --tarif modele=euros_par_heure, --tarif-tokens modele=entree/sortie)';
INSERT INTO bi.tarifs (modele, note)
  SELECT DISTINCT model_group, 'modele vu dans LiteLLM' FROM public."LiteLLM_SpendLogs" WHERE coalesce(model_group, '') <> ''
  ON CONFLICT (modele) DO NOTHING;
CREATE OR REPLACE VIEW bi.appels AS
SELECT
    s."startTime"                                                     AS debut,
    s."startTime"::date                                               AS jour,
    coalesce(nullif(s.metadata->>'user_api_key_alias', ''), nullif(t.key_alias, ''), 'sans alias (cle maitre)') AS client,
    coalesce(nullif(s.model_group, ''), nullif(s.model, ''), 'inconnu') AS modele,
    s.call_type                                                       AS type_appel,
    CASE WHEN s.status = 'failure' THEN 'echec' ELSE 'reussi' END     AS statut,
    nullif(s.metadata->'error_information'->>'error_class', '')       AS erreur,
    s.prompt_tokens                                                   AS tokens_entree,
    s.completion_tokens                                               AS tokens_sortie,
    s.total_tokens                                                    AS tokens,
    coalesce(s.request_duration_ms, (extract(epoch FROM (s."endTime" - s."startTime")) * 1000)::int) AS duree_ms,
    s.spend                                                           AS cout_declare,
    (s.prompt_tokens / 1e6 * coalesce(p.eur_par_million_entree, 0)
     + s.completion_tokens / 1e6 * coalesce(p.eur_par_million_sortie, 0)
     + coalesce(s.request_duration_ms, 0) / 3.6e6 * coalesce(p.eur_par_heure, 0)
     + s.spend)                                                       AS cout_estime
FROM public."LiteLLM_SpendLogs" s
LEFT JOIN public."LiteLLM_VerificationToken" t ON t.token = s.api_key
LEFT JOIN bi.tarifs p ON p.modele = coalesce(nullif(s.model_group, ''), s.model);
COMMENT ON VIEW bi.appels IS 'Un appel LiteLLM par ligne, SANS contenu de conversation';
'''

# (cle, titre, affichage, requete, reglages d'affichage, (col, ligne, largeur, hauteur))
QUESTIONS = [
    ("kpi_appels", "Appels (30 jours)", "scalar",
     "SELECT count(*) AS \"Appels\" FROM bi.appels WHERE debut >= now() - interval '30 days'", {}, (0, 1, 6, 3)),
    ("kpi_echecs", "Taux d'échec (30 jours, %)", "scalar",
     "SELECT round(100.0 * count(*) FILTER (WHERE statut = 'echec') / nullif(count(*), 0), 1) AS \"Taux d'echec\" "
     "FROM bi.appels WHERE debut >= now() - interval '30 days'", {}, (6, 1, 6, 3)),
    ("kpi_heures", "Heures de calcul (30 jours)", "scalar",
     "SELECT round(sum(duree_ms) / 3600000.0, 1) AS \"Heures\" FROM bi.appels WHERE debut >= now() - interval '30 days'",
     {}, (12, 1, 6, 3)),
    ("kpi_cout", "Coût estimé (30 jours, €)", "scalar",
     "SELECT round(sum(cout_estime)::numeric, 2) AS \"Cout estime\" FROM bi.appels WHERE debut >= now() - interval '30 days'",
     {}, (18, 1, 6, 3)),
    ("jour", "Appels par jour : réussis et échecs", "bar",
     "SELECT jour AS \"Jour\", count(*) FILTER (WHERE statut = 'reussi') AS \"Reussis\", "
     "count(*) FILTER (WHERE statut = 'echec') AS \"Echecs\" FROM bi.appels WHERE debut >= now() - interval '30 days' "
     "GROUP BY 1 ORDER BY 1",
     {"graph.dimensions": ["Jour"], "graph.metrics": ["Reussis", "Echecs"], "stackable.stack_type": "stacked"}, (0, 4, 12, 6)),
    ("tokens_modele", "Tokens par jour et par modèle", "line",
     "SELECT jour AS \"Jour\", modele AS \"Modele\", sum(tokens) AS \"Tokens\" FROM bi.appels "
     "WHERE debut >= now() - interval '30 days' GROUP BY 1, 2 ORDER BY 1",
     {"graph.dimensions": ["Jour", "Modele"], "graph.metrics": ["Tokens"]}, (12, 4, 12, 6)),
    ("client", "Par client (clé LiteLLM), 30 jours", "table",
     "SELECT client AS \"Client\", count(*) AS \"Appels\", count(*) FILTER (WHERE statut = 'echec') AS \"Echecs\", "
     "round(100.0 * count(*) FILTER (WHERE statut = 'echec') / count(*), 1) AS \"% echec\", "
     "sum(tokens_entree) AS \"Tokens entree\", sum(tokens_sortie) AS \"Tokens sortie\", "
     "round(sum(duree_ms) / 3600000.0, 2) AS \"Heures de calcul\", round(sum(cout_estime)::numeric, 2) AS \"Cout estime (EUR)\" "
     "FROM bi.appels WHERE debut >= now() - interval '30 days' GROUP BY 1 ORDER BY 2 DESC", {}, (0, 10, 24, 5)),
    ("client_mois", "Par client et par mois (facturation)", "table",
     "SELECT to_char(date_trunc('month', debut), 'YYYY-MM') AS \"Mois\", client AS \"Client\", count(*) AS \"Appels\", "
     "sum(tokens) AS \"Tokens\", round(sum(duree_ms) / 3600000.0, 2) AS \"Heures de calcul\", "
     "round(sum(cout_estime)::numeric, 2) AS \"Cout estime (EUR)\" FROM bi.appels GROUP BY 1, 2 ORDER BY 1 DESC, 3 DESC",
     {}, (0, 15, 12, 6)),
    ("modele", "Par modèle, 30 jours", "table",
     "SELECT modele AS \"Modele\", count(*) AS \"Appels\", count(*) FILTER (WHERE statut = 'echec') AS \"Echecs\", "
     "sum(tokens_entree) AS \"Tokens entree\", sum(tokens_sortie) AS \"Tokens sortie\", "
     "round(sum(cout_estime)::numeric, 2) AS \"Cout estime (EUR)\" FROM bi.appels "
     "WHERE debut >= now() - interval '30 days' GROUP BY 1 ORDER BY 2 DESC", {}, (12, 15, 12, 6)),
    ("latence", "Temps de réponse par modèle (secondes, 7 jours)", "table",
     "SELECT modele AS \"Modele\", count(*) AS \"Appels reussis\", "
     "round((percentile_cont(0.5) WITHIN GROUP (ORDER BY duree_ms) / 1000.0)::numeric, 2) AS \"Median\", "
     "round((percentile_cont(0.95) WITHIN GROUP (ORDER BY duree_ms) / 1000.0)::numeric, 2) AS \"95e centile\", "
     "round((max(duree_ms) / 1000.0)::numeric, 1) AS \"Maximum\" FROM bi.appels "
     "WHERE statut = 'reussi' AND debut >= now() - interval '7 days' GROUP BY 1 ORDER BY 2 DESC", {}, (0, 21, 12, 5)),
    ("erreurs_type", "Échecs par type d'erreur, 30 jours", "table",
     "SELECT coalesce(erreur, 'non precisee') AS \"Erreur\", modele AS \"Modele\", count(*) AS \"Echecs\", "
     "max(debut) AS \"Dernier\" FROM bi.appels WHERE statut = 'echec' AND debut >= now() - interval '30 days' "
     "GROUP BY 1, 2 ORDER BY 3 DESC", {}, (12, 21, 12, 5)),
    ("erreurs", "Derniers échecs (sans contenu)", "table",
     "SELECT debut AS \"Date\", client AS \"Client\", modele AS \"Modele\", type_appel AS \"Type\", "
     "coalesce(erreur, 'non precisee') AS \"Erreur\" FROM bi.appels WHERE statut = 'echec' ORDER BY debut DESC LIMIT 100",
     {}, (0, 26, 24, 5)),
]
TEXTE = ("**Usage, coût et échecs de l'IA** — une ligne de LiteLLM par appel, sans aucun contenu de conversation. "
         "« Client » = alias de la clé LiteLLM (une clé par instance client). Coût estimé = tarifs de `bi.tarifs` "
         "(par défaut : prix public du modèle au million de tokens, ex. Qwen4-35B-A3B chez Alibaba Cloud 0,06 $ / 0,36 $ ; "
         "`./stack bi --tarif-tokens chat=0.052/0.31`, ou euros par heure de calcul avec `--tarif`).")


TABLEAU_PARC = "Parc des clients"
TEXTE_PARC = ("**Parc des clients** — une ligne par installation (mon serveur, mes clients hébergés, les installations "
              "chez les clients). Mis à jour toutes les 5 minutes par les battements de cœur (`./stack parc`) : versions, "
              "services en panne, utilisateurs actifs, disque, GPU, dernière sauvegarde et dernière mise à jour. "
              "Aucun contenu de conversation, aucun secret. Silence = plus de nouvelles depuis 15 minutes.")
VU = "round(extract(epoch FROM now() - vu) / 60)"
QUESTIONS_PARC = [
    ("parc_total", "Installations", "scalar", "SELECT count(*) AS \"Installations\" FROM bi.parc_etat", {}, (0, 1, 6, 3)),
    ("parc_alerte", "En alerte (panne, silence, jamais vu)", "scalar",
     "SELECT count(*) AS \"En alerte\" FROM bi.parc_etat WHERE etat <> 'ok'", {}, (6, 1, 6, 3)),
    ("parc_actifs", "Utilisateurs actifs (30 jours, tout le parc)", "scalar",
     "SELECT coalesce(sum(actifs_30j), 0) AS \"Actifs\" FROM bi.parc_etat", {}, (12, 1, 6, 3)),
    ("parc_locaux", "Installations chez les clients", "scalar",
     "SELECT count(*) AS \"Chez les clients\" FROM bi.parc_etat WHERE type = 'local'", {}, (18, 1, 6, 3)),
    ("parc_etat", "État du parc", "table",
     "SELECT CASE etat WHEN 'ok' THEN '🟢 ok' WHEN 'panne' THEN '🟠 panne' WHEN 'silence' THEN '🔴 silence' "
     "ELSE '⚪ ' || etat END AS \"État\", nom AS \"Installation\", type AS \"Type\", " + VU + " AS \"Vu il y a (min)\", "
     "version AS \"Version\", branche AS \"Branche\", open_webui AS \"Open WebUI\", coalesce(services_ko, '') AS \"En panne\", "
     "actifs_30j AS \"Actifs 30 j\", utilisateurs AS \"Comptes\", disque_pct AS \"Disque %\", gpu AS \"GPU\", "
     "vram_pct AS \"VRAM %\", gpu_temp AS \"GPU °C\", derniere_sauvegarde AS \"Dernière sauvegarde\", "
     "derniere_maj AS \"Dernière mise à jour\" FROM bi.parc_etat ORDER BY (etat = 'ok'), nom", {}, (0, 4, 24, 7)),
    ("parc_actifs_courbe", "Utilisateurs actifs par installation", "line",
     "SELECT date_trunc('hour', vu) AS \"Heure\", nom AS \"Installation\", max(actifs_30j) AS \"Actifs\" "
     "FROM bi.parc_historique WHERE vu >= now() - interval '30 days' GROUP BY 1, 2 ORDER BY 1",
     {"graph.dimensions": ["Heure", "Installation"], "graph.metrics": ["Actifs"]}, (0, 11, 12, 6)),
    ("parc_disque", "Disque utilisé par installation (%)", "line",
     "SELECT date_trunc('hour', vu) AS \"Heure\", nom AS \"Installation\", max(disque_pct) AS \"Disque %\" "
     "FROM bi.parc_historique WHERE vu >= now() - interval '30 days' GROUP BY 1, 2 ORDER BY 1",
     {"graph.dimensions": ["Heure", "Installation"], "graph.metrics": ["Disque %"]}, (12, 11, 12, 6)),
    ("parc_incidents", "Pannes vues (7 jours)", "table",
     "SELECT nom AS \"Installation\", services_ko AS \"En panne\", min(vu) AS \"Depuis\", max(vu) AS \"Jusqu'à\", "
     "count(*) AS \"Battements\" FROM bi.parc_historique WHERE etat <> 'ok' AND vu >= now() - interval '7 days' "
     "GROUP BY 1, 2 ORDER BY 3 DESC", {}, (0, 17, 24, 5)),
]


class Metabase:
    def __init__(self, base):
        self.base, self.session = base.rstrip("/"), None

    def appel(self, methode, chemin, corps=None, delai=120):
        donnees = json.dumps(corps).encode() if corps is not None else None
        req = urllib.request.Request(self.base + chemin, data=donnees, method=methode,
                                     headers={"Content-Type": "application/json",
                                              **({"X-Metabase-Session": self.session} if self.session else {})})
        try:
            with urllib.request.urlopen(req, timeout=delai) as r:
                brut = r.read()
                return r.status, (json.loads(brut) if brut else None)
        except urllib.error.HTTPError as e:
            brut = e.read()
            try:
                return e.code, json.loads(brut)
            except ValueError:
                return e.code, brut.decode("utf-8", "replace")[:300]


def ip_conteneur(cid):
    r = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", cid],
                       capture_output=True, text=True)
    return r.stdout.split()[0] if r.stdout.split() else ""


def liste(r):
    return r.get("data", []) if isinstance(r, dict) else (r or [])


def creer_tableau(mb, col, db, nom, texte, questions, refaire):
    """Cree (ou reprend) un tableau de bord et ses questions. Retourne (id, {titre: id de carte}) ou None."""
    st, tableaux = mb.appel("GET", "/api/dashboard/?f=all")
    existant = next((d for d in liste(tableaux) if d.get("name") == nom and d.get("collection_id") == col["id"]
                     and not d.get("archived")), None)
    if existant and not refaire:
        info("tableau « %s » deja present (--refaire pour le recreer)" % nom)
        st, detail = mb.appel("GET", "/api/dashboard/%d" % existant["id"])
        return existant["id"], {dc["card"]["name"]: dc["card_id"] for dc in (detail.get("dashcards") or []) if dc.get("card_id")}
    if existant:
        st, detail = mb.appel("GET", "/api/dashboard/%d" % existant["id"])
        for dc in detail.get("dashcards") or []:
            if dc.get("card_id"):
                mb.appel("PUT", "/api/card/%d" % dc["card_id"], {"archived": True})
        mb.appel("PUT", "/api/dashboard/%d" % existant["id"], {"archived": True})
    cartes, dashcards = {}, [{"id": -1, "card_id": None, "row": 0, "col": 0, "size_x": 24, "size_y": 2,
                              "parameter_mappings": [],
                              "visualization_settings": {"virtual_card": {"name": None, "display": "text",
                                                                           "visualization_settings": {},
                                                                           "dataset_query": {}, "archived": False},
                                                         "text": texte}}]
    for i, (cle, titre, aff, sql, reglages, (x, y, l, h)) in enumerate(questions):
        st, carte = mb.appel("POST", "/api/card", {
            "name": titre, "display": aff, "visualization_settings": reglages, "collection_id": col["id"],
            "dataset_query": {"type": "native", "native": {"query": sql, "template-tags": {}}, "database": db["id"]}})
        if st != 200:
            erreur("question « %s » : %s %s" % (titre, st, str(carte)[:300]))
            return None
        cartes[titre] = carte["id"]
        dashcards.append({"id": -(i + 2), "card_id": carte["id"], "row": y + 1, "col": x, "size_x": l, "size_y": h,
                          "parameter_mappings": [], "visualization_settings": {}})
    st, t = mb.appel("POST", "/api/dashboard", {"name": nom, "collection_id": col["id"], "description": "Cree par ./stack bi"})
    st, r = mb.appel("PUT", "/api/dashboard/%d" % t["id"], {"dashcards": dashcards})
    if st != 200:
        erreur("mise en page du tableau « %s » : %s %s" % (nom, st, str(r)[:300]))
        return None
    ok("tableau de bord « %s » : %d questions" % (nom, len(questions)))
    return t["id"], cartes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tarif", action="append", default=[], help="modele=euros_par_heure_de_calcul")
    ap.add_argument("--tarif-tokens", action="append", default=[], help="modele=euros_entree/euros_sortie par million")
    ap.add_argument("--refaire", action="store_true", help="recreer le tableau de bord et ses questions")
    a = ap.parse_args()
    env = lire_env()
    manquants = [k for k in ("METABASE_DB_PASSWORD", "METABASE_LECTURE_PASSWORD", "METABASE_ADMIN_PASSWORD",
                             "WEBUI_ADMIN_EMAIL") if not env.get(k)]
    if manquants:
        erreur("variables absentes du .env : %s (lance scripts/gen-secrets.sh)" % ", ".join(manquants))
        return 1
    pg = conteneur("postgres")
    if not pg:
        erreur("Postgres n'est pas demarre")
        return 1
    u = env.get("POSTGRES_USER") or "postgres"

    # ---------------------------------------------------------------- 1. Postgres
    for role, mdp in (("metabase", env["METABASE_DB_PASSWORD"]), ("metabase_lecture", env["METABASE_LECTURE_PASSWORD"])):
        psql(pg, u, "postgres", "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '%s') THEN "
                               "CREATE ROLE %s LOGIN PASSWORD '%s'; ELSE ALTER ROLE %s LOGIN PASSWORD '%s'; END IF; END $$;"
             % (role, role, mdp, role, mdp))
    if psql(pg, u, "postgres", "SELECT 1 FROM pg_database WHERE datname = 'metabase'") != "1":
        psql(pg, u, "postgres", "CREATE DATABASE metabase OWNER metabase")
    psql(pg, u, "litellm", VUE)
    spec = importlib.util.spec_from_file_location("parc", os.path.join(ROOT, "scripts", "parc.py"))
    parc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parc)
    psql(pg, u, "litellm", parc.PARC_DDL)  # tables du parc (remplies par ./stack parc toutes les 5 min)
    psql(pg, u, "litellm", "GRANT CONNECT ON DATABASE litellm TO metabase_lecture; "
                           "GRANT USAGE ON SCHEMA bi TO metabase_lecture; "
                           "GRANT SELECT ON ALL TABLES IN SCHEMA bi TO metabase_lecture; "
                           "REVOKE CONNECT ON DATABASE metabase FROM PUBLIC;")
    for t in a.tarif:
        m, _, v = t.partition("=")
        psql(pg, u, "litellm", "INSERT INTO bi.tarifs (modele, eur_par_heure) VALUES ('%s', %s) ON CONFLICT (modele) "
                               "DO UPDATE SET eur_par_heure = EXCLUDED.eur_par_heure"
             % (m.replace("'", ""), float(v)))
        ok("tarif %s : %s EUR par heure de calcul" % (m, float(v)))
    for t in a.tarif_tokens:
        m, _, v = t.partition("=")
        e, _, s = v.partition("/")
        psql(pg, u, "litellm", "INSERT INTO bi.tarifs (modele, eur_par_million_entree, eur_par_million_sortie) VALUES "
                               "('%s', %s, %s) ON CONFLICT (modele) DO UPDATE SET eur_par_million_entree = "
                               "EXCLUDED.eur_par_million_entree, eur_par_million_sortie = EXCLUDED.eur_par_million_sortie"
             % (m.replace("'", ""), float(e), float(s or e)))
        ok("tarif %s : %s / %s EUR par million de tokens" % (m, float(e), float(s or e)))
    # Le compte de lecture ne doit PAS lire les tables de LiteLLM
    fuite = subprocess.run(["docker", "exec", "-e", "PGPASSWORD=" + env["METABASE_LECTURE_PASSWORD"], pg, "psql", "-h",
                            "127.0.0.1", "-U", "metabase_lecture", "-d", "litellm", "-tAc",
                            'SELECT count(*) FROM public."LiteLLM_SpendLogs"'], capture_output=True, text=True)
    if fuite.returncode == 0:
        erreur("le compte metabase_lecture lit les tables de LiteLLM : droits a corriger")
        return 1
    n = psql(pg, u, "litellm", "SELECT count(*) FROM bi.appels")
    ok("Postgres : base metabase, schema bi (%s appels), compte en lecture seule limite au schema bi" % n)

    # ---------------------------------------------------------------- 2. Metabase
    mb_cid = conteneur("metabase")
    if not mb_cid:
        info("Metabase n'est pas demarre : ajoute « bi » a COMPOSE_PROFILES dans .env, lance ./stack up, puis relance ./stack bi")
        return 0
    mb = Metabase("http://%s:3000" % ip_conteneur(mb_cid))
    for _ in range(90):
        try:
            st, r = mb.appel("GET", "/api/health", delai=5)
            if st == 200:
                break
        except OSError:
            pass
        time.sleep(4)
    else:
        erreur("Metabase ne repond pas (docker logs %s)" % mb_cid[:12])
        return 1
    st, prop = mb.appel("GET", "/api/session/properties")
    if prop.get("has-user-setup") is False and prop.get("setup-token"):
        st, r = mb.appel("POST", "/api/setup", {
            "token": prop["setup-token"],
            "user": {"email": env["WEBUI_ADMIN_EMAIL"], "password": env["METABASE_ADMIN_PASSWORD"],
                     "first_name": "Administrateur", "last_name": "Stack"},
            "prefs": {"site_name": "Stack IA", "site_locale": "fr"}})
        if st != 200:
            erreur("creation du compte administrateur : %s %s" % (st, str(r)[:300]))
            return 1
        mb.session = r["id"]
        ok("compte administrateur Metabase cree : %s" % env["WEBUI_ADMIN_EMAIL"])
    else:
        st, r = mb.appel("POST", "/api/session", {"username": env["WEBUI_ADMIN_EMAIL"], "password": env["METABASE_ADMIN_PASSWORD"]})
        if st != 200:
            erreur("connexion a Metabase refusee (%s) : le mot de passe administrateur a-t-il change ?" % st)
            return 1
        mb.session = r["id"]
    # Aucun envoi vers Metabase (en plus des variables d'environnement)
    for cle, val in (("anon-tracking-enabled", False), ("check-for-updates", False)):
        mb.appel("PUT", "/api/setting/" + cle, {"value": val})

    st, bases = mb.appel("GET", "/api/database")
    db = next((d for d in liste(bases) if d.get("name") == CONNEXION), None)
    details = {"host": "postgres", "port": 5432, "dbname": "litellm", "user": "metabase_lecture",
               "password": env["METABASE_LECTURE_PASSWORD"], "ssl": False,
               "schema-filters-type": "inclusion", "schema-filters-patterns": "bi"}
    if not db:
        st, db = mb.appel("POST", "/api/database", {"engine": "postgres", "name": CONNEXION, "details": details,
                                                    "is_full_sync": True, "auto_run_queries": True})
        if st != 200:
            erreur("connexion a la base litellm : %s %s" % (st, str(db)[:300]))
            return 1
        ok("connexion « %s » creee (compte metabase_lecture, schema bi)" % CONNEXION)
    else:
        mb.appel("PUT", "/api/database/%d" % db["id"], {"details": details})
    mb.appel("POST", "/api/database/%d/sync_schema" % db["id"])
    # La base d'exemple de Metabase n'a rien a faire ici
    for d in liste(bases):
        if d.get("is_sample"):
            mb.appel("DELETE", "/api/database/%d" % d["id"])

    st, cols = mb.appel("GET", "/api/collection")
    col = next((c for c in liste(cols) if c.get("name") == COLLECTION and not c.get("archived")), None)
    if not col:
        st, col = mb.appel("POST", "/api/collection", {"name": COLLECTION, "color": "#509EE3",
                                                       "description": "Tableaux de bord de la stack (crees par ./stack bi)"})
    cartes, liens = {}, []
    for nom_tableau, texte, questions in ((TABLEAU, TEXTE, QUESTIONS), (TABLEAU_PARC, TEXTE_PARC, QUESTIONS_PARC)):
        r = creer_tableau(mb, col, db, nom_tableau, texte, questions, a.refaire)
        if r is None:
            return 1
        tableau_id, c = r
        cartes.update(c)
        liens.append((nom_tableau, tableau_id))

    # ---------------------------------------------------------------- 3. Verification
    echecs = 0
    for titre, cid in cartes.items():
        st, res = mb.appel("POST", "/api/card/%d/query" % cid, {}, delai=180)
        lignes = ((res or {}).get("data") or {}).get("rows") if isinstance(res, dict) else None
        if st not in (200, 202) or (isinstance(res, dict) and res.get("error")) or lignes is None:
            erreur("« %s » : %s" % (titre, (res.get("error") if isinstance(res, dict) else str(res))[:200]))
            echecs += 1
        else:
            apercu = lignes[0] if len(lignes) == 1 and len(lignes[0]) == 1 else "%d ligne(s)" % len(lignes)
            print("   · %-48s %s" % (titre, apercu[0] if isinstance(apercu, list) else apercu))
    domaine = env.get("BASE_DOMAIN", "local")
    print()
    (ok if not echecs else erreur)("%d question(s) en echec sur %d" % (echecs, len(cartes)))
    for nom_tableau, tableau_id in liens:
        info("« %s » : https://metabase.%s/dashboard/%d" % (nom_tableau, domaine, tableau_id))
    info("compte %s, mot de passe METABASE_ADMIN_PASSWORD du .env" % env["WEBUI_ADMIN_EMAIL"])
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
