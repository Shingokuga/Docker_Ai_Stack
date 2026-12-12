#!/usr/bin/env python3
"""test-conseil-conversations.py — Harnais d'iteration du conseil d'experts (tool `conseil`).

5 conversations reelles (une par agent rattache : orchestrateur, assistant, juridique, commercial,
marketing), envoyees en paralle via l'API de chat, rangees dans « Evaluation des agents / <date> »,
puis verification des CRITERES STRICTS sur les SORTIES BRUTES du tool dans l'historique des chats
(le texte final de l'agent est une reformulation, jamais un critere). Usage :
python3 scripts/test-conseil-conversations.py [filtre] — le filtre (restreint a un agent,
ex. « juridique ») permet d'iterer vite sur un cas isole. Code de retour 1 si un critere echoue.
Methodologie complete : voir AGENTS.md section « Tests en iteration ».

Criteres par conversation (sur la sortie brute du tool `conseil`) :
  - « ## Verdict »present (toujours)
  - « Verdict majoritaire »present UNIQUEMENT si la question propose des options explicites
  - « rang moyen »present (tableau de classement agregé, pas « illisibles »)
  - classements non conformes écartés <= 1
  - l'agent a appelle le tool `conseil`
Le texte final de l'agent est informatif (il reformule), jamais un critere d'echec.
Sortie : un PASS/FAIL global. Code retour 1 si un critere echoue."""
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import references  # noqa: E402  (extraction des sorties brutes des outils)
from webui_common import connect, info, items, ok, openwebui_db, warn  # noqa: E402

LIMITE = 1500  # s par conversation


def _sql(requete):
    r = subprocess.run(["docker", "compose", "exec", "-T", "postgres", "sh", "-c",
                        'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d %s -tA' % openwebui_db()],
                       input=requete, cwd=ROOT, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:200])
    return r.stdout.strip()


def dossier(api, nom, parent_id=None):
    """Dossier de conversations d'Open WebUI (le cree au besoin), sous parent_id ou a la racine.
    Meme mecanisme que eval-agents.py : la meta a null masque les sous-dossiers dans la barre laterale."""
    code, rep = api.call("GET", "/api/v1/folders/")
    for f in items(rep) if code == 200 else []:
        if f.get("name") == nom and (f.get("parent_id") or None) == parent_id:
            return f["id"]
    code, rep = api.call("POST", "/api/v1/folders/", {"name": nom, "parent_id": parent_id})
    fid = (rep or {}).get("id") if code == 200 else None
    if fid:
        try:
            _sql("update folder set meta = '{\"background_image_url\":null,\"icon\":\"\"}', "
                 "data = '{\"description\":\"\",\"model_ids\":[],\"machine_id\":null,\"working_directory\":null,"
                 "\"system_prompt\":\"\",\"files\":[]}' where id = '%s';" % fid)
        except (RuntimeError, OSError, subprocess.TimeoutExpired):
            pass
    return fid


def model(api, mid):
    code, rep = api.call("GET", "/api/models")
    for m in items(rep) if code == 200 else []:
        if m.get("id") == mid:
            return m
    raise RuntimeError("modele introuvable : " + mid)


def envoyer(api, modele, texte, dossier_id):
    aid, uid = str(uuid.uuid4()), str(uuid.uuid4())
    meta = (modele.get("info") or {}).get("meta") or modele.get("meta") or {}
    now = datetime.now()
    user_message = {"id": uid, "parentId": None, "childrenIds": [aid], "role": "user", "content": texte,
                    "files": [], "timestamp": int(time.time()), "models": [modele["id"]]}
    corps = {
        "stream": True, "model": modele["id"], "params": {},
        "tool_ids": list(meta.get("toolIds") or []),
        "features": {"voice": False, "image_generation": False, "video_generation": False,
                     "code_interpreter": False, "web_search": False, "memory": False},
        "variables": {"{{USER_NAME}}": "TestConseil", "{{CURRENT_DATE}}": now.strftime("%Y-%m-%d"),
                      "{{CURRENT_TIME}}": now.strftime("%H:%M:%S"), "{{CURRENT_DATETIME}}": now.strftime("%Y-%m-%d %H:%M:%S"),
                      "{{CURRENT_WEEKDAY}}": now.strftime("%A"), "{{CURRENT_TIMEZONE}}": "Europe/Paris",
                      "{{USER_LANGUAGE}}": "fr-FR", "{{USER_LOCATION}}": "Unknown"},
        "session_id": "test-conseil5-" + uuid.uuid4().hex[:8], "parent_id": None, "folder_id": dossier_id,
        "message_ids": [{"model_id": modele["id"], "message_id": aid, "modelIdx": 0}],
        "user_message": user_message,
        "background_tasks": {"title_generation": False, "tags_generation": False, "follow_up_generation": False},
    }
    code, rep = api.call("POST", "/api/chat/completions", corps, timeout=120)
    if code != 200 or not isinstance(rep, dict) or not rep.get("chat_id"):
        raise RuntimeError("envoi refuse (%s) : %s" % (code, str(rep)[:200]))
    return rep["chat_id"], aid


def attendre(api, chat_id, aid):
    t0 = time.time()
    while time.time() - t0 < LIMITE:
        time.sleep(5)
        code, c = api.call("GET", "/api/v1/chats/" + chat_id)
        if code != 200:
            continue
        msg = (((c or {}).get("chat") or {}).get("history") or {}).get("messages", {}).get(aid) or {}
        if msg.get("done") or msg.get("error"):
            return msg, time.time() - t0, True
    return {}, time.time() - t0, False


def appels(msg):
    return [o.get("name") for o in (msg.get("output") or [])
            if isinstance(o, dict) and o.get("type") == "function_call"]


# (modele, nom, question, vote_attendu)
CAS = [
    ("orchestrateur", "Orchestrateur (sans options)",
     "CONSEIL : Mon agence web de 6 personnes doit choisir sa priorite 2027. Fais-moi une analyse complete "
     "et tranche : qu'est-ce qu'on doit faire en priorite absolue ? C'est une question de jugement, pas "
     "besoin de recherche : decide.", False),
    ("orchestrateur-utilisateur", "Assistant (options A/B/C - vote)",
     "Je dirige une petite agence web. Deux clients m'offrent beaucoup de travail l'an prochain : "
     "Options : A. un gros client industriel qui paye bien mais exige l'exclusivite et des delais courts ; "
     "B. trois clients PME reguliers, plus petits mais stables ; C. un mix des deux. Tranche pour moi.", True),
    ("juridique", "Juridique (marqueur CONSEIL, options)",
     "CONSEIL : mon client propose un contrat avec clause de responsabilite « totale et sans limite ». "
     "Options : A. signer en l'etat ; B. negocier un plafond de responsabilite avant signature ; "
     "C. refuser le contrat. Que me conseilles-tu ?\n\n"
     "Le contrat n'est pas joint, analyse la clause telle que decrite.", True),
    ("commercial", "Commercial (marqueur CONSEIL, sans options)",
     "CONSEIL : ma PME de services informatique perd des contrats face a un concurrent qui casse les prix "
     "de 30 %. Faut-il suivre sur les prix ou monter en gamme ? Aide-moi a trancher, "
     "je veux une recommandation claire.", False),
    ("marketing", "Marketing (marqueur CONSEIL, sans options)",
     "CONSEIL : notre cabinet de conseil B2B doit choisir ou concentrer son effort de acquisition en 2027 : "
     "le contenu expert (SEO, lent mais durable) ou la prospection directe (rapide mais couteux). "
     "Aide-moi a decidir avec une recommandation assumee.", False),
]


def verifier_brut(api, chat_id, vote_attendu):
    """Criteres sur la sortie brute du tool dans le chat. Retourne (criteres, details)."""
    code, c = api.call("GET", "/api/v1/chats/" + chat_id)
    # SORTIES BRUTES DES OUTILS UNIQUEMENT (AGENTS.md §7) : chercher dans tout le JSON du chat validerait aussi le texte
    # de l'agent et la question de l'utilisateur, qui reformulent « Verdict » sans que l'outil l'ait produit.
    msgs = (((c or {}).get("chat") or {}).get("history") or {}).get("messages", {})
    brute = "\n".join(references.texte_outils(m) for m in msgs.values() if m.get("role") == "assistant")
    if not brute.strip():
        return {"sortie_outil_presente": False}, {"rejets": 0}
    rej = re.search(r"\((\d) classement", brute)
    n_rejets = int(rej.group(1)) if rej else 0
    crit = {
        "verdict": "## Verdict" in brute,
        "vote": ("Verdict majoritaire" in brute) if vote_attendu else True,
        "classement": ("rang moyen" in brute) and ("illisibles" not in brute),
        "rejets_le_1": n_rejets <= 1,
    }
    details = {"rejets": n_rejets}
    return crit, details


def un_cas(api, mid, nom, texte, vote_attendu, dossier_id, rapport, verrou):
    try:
        m = model(api, mid)
        chat_id, aid = envoyer(api, m, texte, dossier_id)
        msg, duree, fini = attendre(api, chat_id, aid)
        ap = appels(msg)
        a_conseil = "conseil" in ap
        crit, details = ({}, {})
        if a_conseil:
            crit, details = verifier_brut(api, chat_id, vote_attendu)
        echecs = [k for k, v in crit.items() if not v] if crit else ["conseil_non_appelle"]
        ligne = {"cas": nom, "chat_id": chat_id, "duree_s": round(duree, 1), "fini": fini,
                 "conseil_appelle": a_conseil, "criteres": crit, "details": details,
                 "echecs": echecs}
        with verrou:
            rapport.append(ligne)
        if not fini:
            warn("%s : pas termine en %d s" % (nom, LIMITE))
        elif echecs:
            warn("%s : ECHEC %s (rejets=%s)" % (nom, echecs, details.get("rejets")))
        else:
            ok("%s : PASS en %.0f s (rejets=%s)" % (nom, duree, details.get("rejets")))
    except Exception as e:
        with verrou:
            rapport.append({"cas": nom, "erreur": str(e)[:200], "echecs": ["exception"]})
        warn("%s : %s" % (nom, str(e)[:160]))


def main():
    filtre = (sys.argv[1] or "").lower() if len(sys.argv) > 1 else ""
    api, _ = connect()
    racine = dossier(api, "Evaluation des agents")
    sous = dossier(api, datetime.now().strftime("%Y-%m-%d %H:%M"), parent_id=racine)
    info("conversations rangees dans « Evaluation des agents / %s »" % datetime.now().strftime("%Y-%m-%d %H:%M"))
    rapport, verrou = [], threading.Lock()
    fils = []
    for mid, nom, texte, vote in CAS:
        if filtre and filtre not in nom.lower() and filtre not in mid:
            continue
        th = threading.Thread(target=un_cas, args=(api, mid, nom, texte, vote, sous, rapport, verrou))
        th.start()
        fils.append(th)
        time.sleep(2)
    for th in fils:
        th.join()
    ordre = {nom: i for i, (_, nom, _, _) in enumerate(CAS)}
    rapport.sort(key=lambda r: ordre.get(r["cas"], 99))
    n_echecs = sum(1 for r in rapport if r.get("echecs"))
    print("\n===== BILAN =====")
    for r in rapport:
        statut = "PASS" if not r.get("echecs") else "ECHEC " + str(r.get("echecs"))
        print("%-45s %6.0f s  %s" % (r["cas"], r.get("duree_s") or 0, statut))
    print("GLOBAL : %s (%d/%d)" % ("PASS" if n_echecs == 0 else "ECHEC",
                                   len(rapport) - n_echecs, len(rapport)))
    print(json.dumps(rapport, ensure_ascii=False, indent=1))
    sys.exit(1 if n_echecs else 0)


if __name__ == "__main__":
    main()