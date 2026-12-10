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
- appels caches du modele apres chaque reponse (Reglages admin > Interface) : etiquettes, questions de suivi et
  autocompletion pendant la frappe sont coupes ; chacun relance le modele avec ~7 000 tokens de contexte
  (mesure du 2026-12-10 : 0,9 s + 2,3 s par message, et 1,2 s a chaque pause de frappe). Le titre est garde.
  Pour les remettre : OWUI_ETIQUETTES=true, OWUI_SUIVIS=true, OWUI_AUTOCOMPLETION=true dans .env.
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


def taches(api, env):
    """Coupe les appels caches du modele (etiquettes, suivis, autocompletion) ; le titre reste."""
    voulu = {
        "ENABLE_TITLE_GENERATION": vrai(env, "OWUI_TITRES", "true"),
        "ENABLE_TAGS_GENERATION": vrai(env, "OWUI_ETIQUETTES", "false"),
        "ENABLE_FOLLOW_UP_GENERATION": vrai(env, "OWUI_SUIVIS", "false"),
        "ENABLE_AUTOCOMPLETE_GENERATION": vrai(env, "OWUI_AUTOCOMPLETION", "false"),
    }
    st, conf = api.call("GET", "/api/v1/tasks/config")
    if st != 200 or not isinstance(conf, dict):
        print("Lecture des taches impossible : %s" % st, file=sys.stderr)
        return 1
    changes = {k: v for k, v in voulu.items() if conf.get(k) != v}
    for k, v in changes.items():
        print("%-30s %r -> %r" % (k, conf.get(k), v))
    if not changes or SIMULER:
        return 0
    conf.update(changes)
    st, rep = api.call("POST", "/api/v1/tasks/config/update", conf)
    st, relu = api.call("GET", "/api/v1/tasks/config")
    restes = [k for k, v in voulu.items() if (relu or {}).get(k) != v]
    if restes:
        print("ECHEC taches : non applique : " + ", ".join(restes), file=sys.stderr)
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

    erreurs = permissions(api) | taches(api, env) | embeddings(api, env)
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
