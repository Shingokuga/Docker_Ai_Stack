#!/usr/bin/env python3
"""durcir-openwebui.py — impose les reglages de securite d'Open WebUI sur une instance EN SERVICE.

Les variables d'environnement d'Open WebUI ne servent qu'au premier demarrage : ensuite la base garde
sa valeur. Ce script remet les bonnes valeurs par l'API d'administration. Idempotent.

    ./stack durcir            applique et affiche ce qui change
    ./stack durcir --simuler  affiche seulement

Reglages (surchargeables dans .env) :
- ENABLE_SIGNUP=false, DEFAULT_USER_ROLE=pending : comptes par invitation ;
- PENDING_USER_OVERLAY_TITLE / _CONTENT : message en francais vu par un compte en attente ;
- WEBUI_URL = WEBUI_URL_PUBLIC : adresse utilisee dans les liens de partage et les notifications ;
- permissions des non-admins (par defaut ET dans chaque groupe, car Open WebUI retient la plus permissive) :
  chat.system_prompt et chat.params coupes : seul l'admin modifie le prompt systeme et les reglages des agents ;
  workspace.knowledge ouvert : chacun cree ses bases de connaissances (OWUI_BASES_UTILISATEURS=false pour couper).
- appels caches du modele apres chaque reponse (Reglages admin > Interface) : titre, etiquettes et questions de
  suivi actifs ; autocompletion pendant la frappe coupee (1,2 s a chaque pause de frappe). Le modele des taches
  est le modele de base de l'agent choisi (sinon chaque appel embarquait tout le prompt de l'agent : ~7 000 tokens,
  mesure du 2026-12-10). Reglages : OWUI_ETIQUETTES, OWUI_SUIVIS, OWUI_AUTOCOMPLETION, OWUI_MODELE_TACHES dans .env.
- taille maximale d'un fichier envoye : OWUI_TAILLE_MAX_FICHIER_MO (vide = pas de limite imposee) ;
- indexation par lots : RAG_EMBEDDING_BATCH_SIZE=32 passages par requete, RAG_EMBEDDING_CONCURRENT_REQUESTS=4.
Le CORS (CORS_ALLOW_ORIGIN) et le journal d'audit (AUDIT_LOG_LEVEL) sont des variables d'environnement : docker-compose.yml.
"""
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
sys_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = sys_argv

SIMULER = "--simuler" in sys.argv

# Permissions imposees aux non-admins, quel que soit le groupe. workspace.knowledge : chacun peut creer ses bases de
# connaissances (RAG sur ses documents, « Retenir cette reponse », « Pages web ») — decision du 2026-12-10 ;
# OWUI_BASES_UTILISATEURS=false dans .env pour le reserver a l'admin.
PERMISSIONS = {"chat": {"system_prompt": False, "params": False},
               "workspace": {"knowledge": (os.environ.get("OWUI_BASES_UTILISATEURS") or cwt.read_env().get("OWUI_BASES_UTILISATEURS")
                                           or "true").lower() != "false"}}

TITRE = "Compte en attente de validation"
MESSAGE = ("Votre compte a bien été créé. Il sera activé par l'administrateur ; vous recevrez une confirmation. "
           "Pour toute question, contactez votre interlocuteur habituel.")


def a_corriger(perms):
    return {(sec, k): v for sec, cles in PERMISSIONS.items() for k, v in cles.items()
            if ((perms or {}).get(sec) or {}).get(k, True) != v}


def appliquer(perms):
    perms = json.loads(json.dumps(perms or {}))
    for sec, cles in PERMISSIONS.items():
        perms.setdefault(sec, {}).update(cles)
    return perms


def permissions(api):
    """Coupe les permissions de PERMISSIONS dans les permissions par defaut et dans chaque groupe."""
    erreurs = 0
    st, defaut = api.call("GET", "/api/v1/users/default/permissions")
    cibles = [("permissions par defaut", defaut, lambda p: api.call("POST", "/api/v1/users/default/permissions", p))]
    st, groupes = api.call("GET", "/api/v1/groups/")
    for g in groupes if isinstance(groupes, list) else []:
        form = {"name": g["name"], "description": g.get("description") or "", "data": g.get("data"),
                "parent_group_id": g.get("parent_group_id")}
        cibles.append(("groupe « %s »" % g["name"], g.get("permissions"),
                       lambda p, gid=g["id"], f=form: api.call("POST", "/api/v1/groups/id/%s/update" % gid, dict(f, permissions=p))))
    for nom, perms, ecrire in cibles:
        diff = a_corriger(perms)
        if not diff:
            continue
        print("%-30s %s" % (nom, ", ".join("%s.%s -> %s" % (sec, k, v) for (sec, k), v in diff.items())))
        if SIMULER:
            continue
        st, rep = ecrire(appliquer(perms))
        if st != 200:
            print("ECHEC %s : %s %s" % (nom, st, str(rep)[:200]), file=sys.stderr)
            erreurs = 1
    return erreurs


def vrai(env, cle, defaut):
    return env.get(cle, defaut).strip().lower() in ("1", "true", "oui", "yes")


def modele_taches(api, env, conf):
    """Modele des taches cachees. Un agent (modele d'espace de travail) comme modele des taches fait envoyer
    tout son prompt systeme a chaque titre/etiquette/suivi (orchestrateur : ~35 000 caracteres pour 5 mots) :
    on prend son modele de base. OWUI_MODELE_TACHES dans .env impose un modele precis."""
    voulu = {}
    st, rep = api.call("GET", "/api/models")
    modeles = {m.get("id"): m for m in ((rep or {}).get("data") or [])} if st == 200 and isinstance(rep, dict) else {}
    impose = (env.get("OWUI_MODELE_TACHES") or "").strip()
    for cle in ("SYSTEM_MODEL", "SYSTEM_MODEL_EXTERNAL"):
        actuel = conf.get(cle) or ""
        if impose:
            cible = impose if impose in modeles else ""
            if not cible:
                print("OWUI_MODELE_TACHES=%s : modele inconnu, %s laisse tel quel" % (impose, cle), file=sys.stderr)
        else:
            base = ((modeles.get(actuel) or {}).get("info") or {}).get("base_model_id") or ""
            cible = base if base in modeles else ""
        if cible and cible != actuel:
            voulu[cle] = cible
    return voulu


def taches(api, env):
    """Appels caches du modele : titre, etiquettes et questions de suivi actifs ; autocompletion pendant la frappe
    coupee (un appel a chaque pause de frappe). Le modele des taches est le modele de base, pas un agent."""
    voulu = {
        "ENABLE_TITLE_GENERATION": vrai(env, "OWUI_TITRES", "true"),
        "ENABLE_TAGS_GENERATION": vrai(env, "OWUI_ETIQUETTES", "true"),
        "ENABLE_FOLLOW_UP_GENERATION": vrai(env, "OWUI_SUIVIS", "true"),
        "ENABLE_AUTOCOMPLETE_GENERATION": vrai(env, "OWUI_AUTOCOMPLETION", "false"),
    }
    chemin, conf = cwt.config_taches(api)
    if chemin is None:
        print("Lecture des taches impossible (ni /api/v1/system_model/config ni /api/v1/tasks/config)", file=sys.stderr)
        return 1
    voulu.update(modele_taches(api, env, conf))
    changes = {k: v for k, v in voulu.items() if conf.get(k) != v}
    for k, v in changes.items():
        print("%-30s %r -> %r" % (k, conf.get(k), v))
    if not changes or SIMULER:
        return 0
    conf.update(changes)
    st, rep = api.call("POST", chemin + "/update", conf)
    st, relu = api.call("GET", chemin)
    restes = [k for k, v in voulu.items() if (relu or {}).get(k) != v]
    if restes:
        print("ECHEC taches : non applique : " + ", ".join(restes), file=sys.stderr)
        return 1
    return 0


def fichiers(api, env):
    """Taille maximale d'un fichier envoye (chat et bases de connaissances), en Mo : Open WebUI refuse alors le
    fichier des le depot avec un message clair (« ne doit pas depasser N Mo »). Utile derriere un proxy qui coupe
    les gros envois (Cloudflare : 100 Mo par requete) ; vide = reglage laisse tel quel (sans limite par defaut)."""
    brut = (env.get("OWUI_TAILLE_MAX_FICHIER_MO") or "").strip()
    if not brut:
        return 0
    try:
        voulu = int(brut)
        if voulu <= 0:
            raise ValueError
    except ValueError:
        print("OWUI_TAILLE_MAX_FICHIER_MO=%s : entier positif attendu, reglage laisse tel quel" % brut, file=sys.stderr)
        return 1
    st, conf = api.call("GET", "/api/v1/retrieval/config")
    if st != 200 or not isinstance(conf, dict):
        print("Lecture de la taille maximale des fichiers impossible : %s" % st, file=sys.stderr)
        return 1
    actuel = conf.get("FILE_MAX_SIZE")
    if str(actuel) == str(voulu):
        return 0
    print("%-30s %r -> %r" % ("FILE_MAX_SIZE", actuel, voulu))
    if SIMULER:
        return 0
    st, rep = api.call("POST", "/api/v1/retrieval/config/update", {"FILE_MAX_SIZE": voulu})
    st2, relu = api.call("GET", "/api/v1/retrieval/config")
    if st != 200 or str((relu or {}).get("FILE_MAX_SIZE")) != str(voulu):
        print("ECHEC taille maximale des fichiers : %s %s" % (st, str(rep)[:200]), file=sys.stderr)
        return 1
    return 0


def embeddings(api, env):
    """Indexation : par defaut Open WebUI envoie UN passage par requete et sans limite de requetes simultanees ;
    une grosse indexation inonde LiteLLM (2026-12-06 : 10 800 requetes en une heure, 4 400 refusees). On envoie
    des lots (RAG_EMBEDDING_BATCH_SIZE, 32) et au plus RAG_EMBEDDING_CONCURRENT_REQUESTS requetes a la fois (4 =
    emplacements du serveur bge-embed)."""
    voulu = {"RAG_EMBEDDING_BATCH_SIZE": int(env.get("RAG_EMBEDDING_BATCH_SIZE", "32")),
             "RAG_EMBEDDING_CONCURRENT_REQUESTS": int(env.get("RAG_EMBEDDING_CONCURRENT_REQUESTS", "4"))}
    st, conf = api.call("GET", "/api/v1/retrieval/embedding")
    if st != 200 or not isinstance(conf, dict):
        print("Lecture des reglages d'indexation impossible : %s" % st, file=sys.stderr)
        return 1
    diff = {k: v for k, v in voulu.items() if conf.get(k) != v}
    for k, v in diff.items():
        print("%-30s %r -> %r" % (k, conf.get(k), v))
    if not diff or SIMULER:
        return 0
    conf.update(diff)
    st, rep = api.call("POST", "/api/v1/retrieval/embedding/update", conf)
    st2, relu = api.call("GET", "/api/v1/retrieval/embedding")
    restes = [k for k, v in voulu.items() if (relu or {}).get(k) != v]
    if st != 200 or restes:
        print("ECHEC reglages d'indexation : %s %s" % (st, str(rep)[:200]), file=sys.stderr)
        return 1
    return 0


def main():
    env = cwt.read_env()
    voulu = {
        "ENABLE_SIGNUP": env.get("ENABLE_SIGNUP", "false").lower() == "true",
        "DEFAULT_USER_ROLE": env.get("DEFAULT_USER_ROLE", "pending"),
        "PENDING_USER_OVERLAY_TITLE": env.get("PENDING_USER_OVERLAY_TITLE", TITRE),
        "PENDING_USER_OVERLAY_CONTENT": env.get("PENDING_USER_OVERLAY_CONTENT", MESSAGE),
    }
    # Canaux (salons partages ; seuls les admins creent un canal standard) : actives par defaut, ENABLE_CHANNELS=false pour couper
    voulu["ENABLE_CHANNELS"] = env.get("ENABLE_CHANNELS", "true").lower() == "true"
    if env.get("WEBUI_URL_PUBLIC"):
        voulu["WEBUI_URL"] = env["WEBUI_URL_PUBLIC"]

    ip = cwt.container_ip("open-webui")
    if not ip:
        print("Open WebUI n'est pas demarre.", file=sys.stderr)
        return 1
    base = "http://" + ip + ":8080"
    api = cwt.WebUI(base, cwt.login(base, env.get("WEBUI_ADMIN_EMAIL", ""), env.get("WEBUI_ADMIN_PASSWORD", "")))
    st, conf = api.call("GET", "/api/v1/auths/admin/config")
    if st != 200:
        print("Lecture de la configuration impossible : %s %s" % (st, conf), file=sys.stderr)
        return 1

    erreurs = permissions(api) | taches(api, env) | embeddings(api, env) | fichiers(api, env)
    changes = {k: v for k, v in voulu.items() if conf.get(k) != v}
    for k, v in changes.items():
        print("%-30s %r -> %r" % (k, conf.get(k), v))
    if not changes:
        print("OK : reglages generaux deja conformes")
        return erreurs
    if SIMULER:
        print("(simulation : rien n'est modifie)")
        return 0
    conf.update(changes)
    st, rep = api.call("POST", "/api/v1/auths/admin/config", conf)
    if st != 200:
        print("Ecriture refusee : %s %s" % (st, rep), file=sys.stderr)
        return 1
    st, relu = api.call("GET", "/api/v1/auths/admin/config")
    restes = [k for k, v in voulu.items() if relu.get(k) != v]
    if restes:
        print("ECHEC : non applique : " + ", ".join(restes), file=sys.stderr)
        return 1
    print("OK : %d reglage(s) applique(s)" % len(changes))
    return erreurs


if __name__ == "__main__":
    sys.exit(main())
