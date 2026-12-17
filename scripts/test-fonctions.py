#!/usr/bin/env python3
"""test-fonctions.py — Teste CHAQUE fonction de CHAQUE outil Open WebUI et attend une reponse precise (./stack test-fonctions).

Complete eval-agents.py : celui-ci verifie ce que l'IA DECIDE de faire (choix des outils, arguments) ; ici on
verifie que chaque fonction, appelee directement avec des arguments connus, renvoie bien ce qu'on attend.
Aucun LLM n'est necessaire : le test est rapide, deterministe, et pointe la fonction fautive.

Cas de test : openwebui-tools/tests.json. Chaque cas appelle UNE fonction :
  id        identifiant unique                          "searxng-rechercher"
  outil     id de l'outil (manifest.json)               "searxng_search"
  fonction  methode du Tools / inlet|outlet / action    "rechercher_web"
  args      arguments (les __user__, __event_emitter__... sont fournis automatiquement)
  attendu   criteres, tous facultatifs, tous a respecter :
              contient   [textes]  tous presents dans la reponse (sans casse)
              un_parmi   [textes]  au moins un present
              regex      [motifs]  tous trouves (re.I | re.S)
              absent     [textes]  aucun present
              type       "str" | "dict" | "list"
              min_longueur  n      longueur minimale de la reponse
              chemins    {"messages.0.content": "texte"|true}  pour une reponse dict/list (true = existe)
              evenements [motifs]  motifs trouves dans les evenements emis (statuts, messages)
              appels     [motifs]  motifs trouves dans les __event_call__ (ex. telechargement navigateur)
              succes     bool      reponse JSON (Fileshed) dont le champ « success » vaut cette valeur
              envois     [{...}]   fichiers produits (avec "simuler_envoi") : {"nom": motif, "entete": "PK"|"%PDF",
                                   "min_taille": n, "texte": [textes presents dans le fichier], "entrees": [noms zip]}
              exception  motif     la fonction DOIT lever cette exception (sinon une exception = echec)
  capture   {"nom": "regex a groupe"}  retient un morceau de la reponse ; reutilisable plus loin avec {{nom}}
            ({{unique}} = suffixe aleatoire propre a la session, pour nommer les objets de test)
  si        ["col"]   ignore le cas si cette valeur n'a pas ete capturee (donnee absente de l'installation)
  nettoyage true = supprime ce que le cas precedent a cree (execute meme si un cas avant a echoue)
  lent      true = ignore sans --lent (GPU, generation, telechargement)
  requires  services necessaires (defaut : ceux de l'outil dans manifest.json)
  fixtures  {"fid": "contrat.pdf"}  fichiers de test envoyes a Open WebUI avant le cas (et supprimes apres) ; leur
            identifiant est disponible en {{fid}}. Fichiers : contrat.pdf, notes.md, voix.mp3 (synthese Kokoro)
  joints    ["fid"]   les passe comme fichiers joints a la conversation (__files__)
  simuler_envoi true = le fichier produit n'est pas televerse dans Open WebUI mais controle (documents Office, video)
  limite    secondes (defaut 120)
  _note     explication libre

Fonctions volontairement non testees : cle "ignores" {"outil.fonction": "raison"} (la raison est obligatoire).
Une fonction est aussi consideree couverte si un cas de openwebui-tools/../openwebui-agents/evals.json l'appelle.

Usage :
  test-fonctions.py                    tout ce qui est testable (services actifs)
  test-fonctions.py searxng_search ...  seulement ces outils
  test-fonctions.py --lent             inclut les cas lents (generation d'images, etc.)
  test-fonctions.py --couverture       controle STATIQUE (sans Docker) : toute fonction a un cas ou une exclusion,
                                       tout cas vise une fonction et des arguments qui existent (utilise en CI)
  test-fonctions.py --sonder OUTIL FONCTION ['{"arg": 1}']   appelle une fonction et affiche la reponse brute
  test-fonctions.py --json chemin      ecrit le detail (defaut : data/evals/fonctions-<date>.json)
Code de retour : 0 si tout passe, 1 sinon.
"""
import argparse
import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import uuid
import warnings
from datetime import datetime

warnings.filterwarnings("ignore", category=SyntaxWarning)  # outils tiers (ast.parse) : echappements sans effet

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webui_common import ROOT, connect, container_ip, err, info, ok, warn, read_env, _owui_container_id  # noqa: E402

TOOLS_DIR = os.path.join(ROOT, "openwebui-tools")
MANIFEST = os.path.join(TOOLS_DIR, "manifest.json")
TESTS = os.path.join(TOOLS_DIR, "tests.json")
EVALS = os.path.join(ROOT, "openwebui-agents", "evals.json")
CLASSES = {"tool": "Tools", "filter": "Filter", "action": "Action", "pipe": "Pipe"}
LIGNE = "@@RES@@ "

# --------------------------------------------------------------------------- execution DANS le conteneur Open WebUI
HARNAIS = r'''
import asyncio, inspect, json, re, sys, time, traceback, types, uuid

req = json.load(sys.stdin)
sortie = lambda d: print("@@RES@@ " + json.dumps(d, ensure_ascii=False, default=str), flush=True)
try:
    mod = types.ModuleType("outil_test")
    sys.modules["outil_test"] = mod  # certains outils retrouvent leur module par sys.modules[__name__]
    exec(compile(req["source"], req["id"], "exec"), mod.__dict__)
    inst = getattr(mod, req["classe"])()
    if req["valves"]:
        inst.valves = getattr(mod, req["classe"]).Valves(**req["valves"])
except BaseException as e:
    sortie({"id": "*", "chargement": traceback.format_exc().strip().splitlines()[-1]})
    sys.exit(0)

evenements, appels = [], []
async def emetteur(ev):
    evenements.append(ev)
async def appeleur(ev):
    appels.append(ev)
    return None

envois = []
async def faux_envoi(*a, **k):
    """Remplace joindre_fichier / _joindre : au lieu de televerser dans Open WebUI, garde le fichier produit pour verification."""
    import io, zipfile
    octets = [v for v in a if isinstance(v, (bytes, bytearray))][0]
    chaines = [v for v in a if isinstance(v, str)]
    nom, mime = chaines[0], chaines[1] if len(chaines) > 1 else ""
    info = {"nom": nom, "mime": mime, "taille": len(octets), "entete": bytes(octets[:4]).decode("latin-1")}
    if zipfile.is_zipfile(io.BytesIO(octets)):
        z = zipfile.ZipFile(io.BytesIO(octets))
        info["entrees"] = z.namelist()[:60]
        texte = " ".join(re.sub(r"<[^>]+>", " ", z.read(n).decode("utf-8", "replace")) for n in z.namelist()
                         if n.endswith(".xml") and "/theme/" not in n and "styles" not in n)[:20000]
        info["texte"] = re.sub(r"\s+", " ", texte)
    envois.append(info)
    return {"id": "fichier-test", "url": "/api/v1/files/fichier-test/content", "name": nom, "content_type": mime, "size": len(octets)}

chat_id = "test-" + uuid.uuid4().hex[:8]
INJECTE = {
    "__user__": req["user"], "__event_emitter__": emetteur, "__event_call__": appeleur,
    "__chat_id__": chat_id, "__message_id__": "msg-" + uuid.uuid4().hex[:8],
    "__metadata__": {"chat_id": chat_id, "message_id": "msg-test", "model": {"id": "chat"}},
    "__model__": {"id": "chat", "name": "chat", "info": {"meta": {"capabilities": {"vision": False}}}},
    "__files__": [], "__id__": req["id"], "__request__": types.SimpleNamespace(base_url="http://localhost:8080/", headers={}),
}
captures = {"unique": uuid.uuid4().hex[:6]}
captures.update({k: v["id"] for k, v in (req.get("fichiers") or {}).items()})

def substituer(v):
    if isinstance(v, str):
        def rempl(m):
            if m.group(1) not in captures:
                raise KeyError(m.group(1))
            return str(captures[m.group(1)])
        return re.sub(r"\{\{(\w+)\}\}", rempl, v)
    if isinstance(v, list):
        return [substituer(x) for x in v]
    if isinstance(v, dict):
        return {k: substituer(x) for k, x in v.items()}
    return v

def serialiser(r):
    """Reponse d'une fonction -> (type, valeur JSON). HTMLResponse (Visual Toolkit) -> son HTML."""
    if isinstance(r, (str, int, float, bool)) or r is None:
        return ("str" if isinstance(r, str) else type(r).__name__), r
    if hasattr(r, "body") and hasattr(r, "media_type"):
        corps = r.body.decode("utf-8", "replace") if isinstance(r.body, (bytes, bytearray)) else str(r.body)
        return "html", corps
    if isinstance(r, tuple) and r and hasattr(r[0], "body"):
        t, v = serialiser(r[0])
        return "html", v + " " + json.dumps([x for x in r[1:]], default=str, ensure_ascii=False)
    try:
        return ("dict" if isinstance(r, dict) else "list" if isinstance(r, (list, tuple)) else type(r).__name__), \
            json.loads(json.dumps(r, default=str))
    except Exception:
        return type(r).__name__, repr(r)[:2000]

async def un_cas(cas):
    del evenements[:]; del appels[:]; del envois[:]
    if cas.get("simuler_envoi"):
        for nom_fn in ("joindre_fichier", "_joindre"):
            if hasattr(mod, nom_fn):
                setattr(mod, nom_fn, faux_envoi)
    debut = time.time()
    res = {"id": cas["id"]}
    try:
        manque = [v for v in cas.get("si", []) if v not in captures]
        if manque:
            res["ignore"] = "donnee absente sur cette installation : " + ", ".join(manque)
            return sortie(res)
        args = substituer(cas.get("args", {}))
        fn = getattr(inst, cas["fonction"])
        params = inspect.signature(fn).parameters
        kw = {k: v for k, v in INJECTE.items() if k in params}
        if cas.get("joints") and "__files__" in params:
            kw["__files__"] = [req["fichiers"][n] for n in cas["joints"]]
        kw.update(args)
        r = fn(**kw)
        if inspect.isawaitable(r):
            r = await asyncio.wait_for(r, cas.get("limite", 120))
        res["type"], res["resultat"] = serialiser(r)
        for nom, motif in (cas.get("capture") or {}).items():
            m = re.search(motif, res["resultat"] if isinstance(res["resultat"], str) else json.dumps(res["resultat"], ensure_ascii=False), re.I | re.S)
            if m:
                captures[nom] = m.group(1) if m.groups() else m.group(0)
    except KeyError as e:
        res["variable_absente"] = str(e)
    except BaseException as e:
        res["exception"] = type(e).__name__ + ": " + str(e)[:300]
        res["trace"] = traceback.format_exc().strip().splitlines()[-3:]
    res["duree"] = round(time.time() - debut, 2)
    res["evenements"] = json.loads(json.dumps(evenements, default=str))[:30]
    res["appels"] = json.loads(json.dumps(appels, default=str))[:10]
    res["envois"] = json.loads(json.dumps(envois, default=str))
    res["captures"] = {k: v for k, v in captures.items()}
    sortie(res)

async def tout():
    for cas in req["cas"]:
        await un_cas(cas)

asyncio.run(tout())
'''


# --------------------------------------------------------------------------- analyse statique
def charger_manifest():
    with open(MANIFEST, encoding="utf-8") as f:
        return json.load(f)


def charger_tests():
    with open(TESTS, encoding="utf-8") as f:
        return json.load(f)


def fonctions_exposees(outil):
    """{nom: {"args": [...], "kwargs": bool}} — ce qu'Open WebUI expose a l'IA, sans lancer le code.

    Tools : toutes les methodes publiques ; Filter : inlet / outlet ; Action : action ; Pipe : pipe.
    Les autres methodes publiques d'un filtre ou d'une action ("exposee": False) peuvent etre testees mais ne sont pas exigees."""
    classe = CLASSES[outil.get("type", "tool")]
    chemin = os.path.join(TOOLS_DIR, outil["file"])
    with open(chemin, encoding="utf-8") as f:
        arbre = ast.parse(f.read())
    sortie = {}
    for n in arbre.body:
        if isinstance(n, ast.ClassDef) and n.name == classe:
            for f in n.body:
                if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) or f.name.startswith("_"):
                    continue
                exposee = not ((classe == "Filter" and f.name not in ("inlet", "outlet", "stream"))
                               or (classe == "Action" and f.name != "action")
                               or (classe == "Pipe" and f.name not in ("pipe", "pipes")))
                a = [x.arg for x in f.args.posonlyargs + f.args.args + f.args.kwonlyargs if x.arg != "self"]
                sortie[f.name] = {"args": a, "kwargs": f.args.kwarg is not None, "exposee": exposee}
    return sortie


def appelees_par_evals():
    """Fonctions citees par les cas de evals.json (couverture de comportement, deja testee avec le LLM)."""
    try:
        with open(EVALS, encoding="utf-8") as f:
            cas = json.load(f)["cas"]
    except (OSError, ValueError, KeyError):
        return set()
    return {a for c in cas for a in (c.get("appels", []) + c.get("un_parmi", []))}


def controle_couverture(verbeux=True):
    """Retourne la liste des problemes (vide = tout est couvert)."""
    manifest, tests = charger_manifest(), charger_tests()
    cas, ignores = tests.get("cas", []), tests.get("ignores", {})
    problemes = []
    outils = {t["id"]: t for t in manifest["tools"]}
    exposees = {i: fonctions_exposees(t) for i, t in outils.items()}

    vus = set()
    par_fonction = {}
    for c in cas:
        for cle in ("id", "outil", "fonction"):
            if not c.get(cle):
                problemes.append("cas sans « %s » : %s" % (cle, json.dumps(c, ensure_ascii=False)[:80]))
        if c.get("id") in vus:
            problemes.append("identifiant en double : " + str(c.get("id")))
        vus.add(c.get("id"))
        o, f = c.get("outil"), c.get("fonction")
        if o not in outils:
            problemes.append("%s : outil inconnu « %s »" % (c.get("id"), o)); continue
        if f not in exposees[o]:
            problemes.append("%s : %s n'a pas de fonction « %s » (a-t-elle ete renommee ?)" % (c.get("id"), o, f)); continue
        sig = exposees[o][f]
        if not sig["kwargs"]:
            for a in c.get("args", {}):
                if a not in sig["args"]:
                    problemes.append("%s : %s.%s n'a pas d'argument « %s » (arguments : %s)"
                                     % (c.get("id"), o, f, a, ", ".join(x for x in sig["args"] if not x.startswith("__"))))
        if "attendu" not in c and not c.get("nettoyage"):
            problemes.append("%s : aucun « attendu » (un test sans attente ne prouve rien)" % c.get("id"))
        par_fonction.setdefault((o, f), []).append(c["id"])

    for cle, raison in ignores.items():
        o, _, f = cle.partition(".")
        if o not in exposees or f not in exposees[o]:
            problemes.append("ignores : « %s » n'existe plus (a retirer)" % cle)
        if not str(raison).strip():
            problemes.append("ignores : « %s » sans raison" % cle)

    evals = appelees_par_evals()
    total = couvert = 0
    for o, fns in exposees.items():
        for f, sig in fns.items():
            if not sig["exposee"]:
                continue
            total += 1
            if (o, f) in par_fonction or (o + "." + f) in ignores:
                couvert += 1
            elif f in evals:
                couvert += 1  # testee par le comportement des agents
            else:
                problemes.append("non couverte : %s.%s (ajouter un cas dans tests.json ou une exclusion motivee dans « ignores »)" % (o, f))
    if verbeux:
        info("%d fonction(s) exposee(s) dans %d outil(s) ; %d cas ; %d exclusion(s) motivee(s) ; %d couverte(s)"
             % (total, len(outils), len(cas), len(ignores), couvert))
    return problemes


# --------------------------------------------------------------------------- jugement
def en_texte(r):
    return r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)


def chemin_valeur(obj, chemin):
    for p in chemin.split("."):
        if isinstance(obj, list):
            try:
                obj = obj[int(p)]
            except (ValueError, IndexError):
                return False, None
        elif isinstance(obj, dict) and p in obj:
            obj = obj[p]
        else:
            return False, None
    return True, obj


def juger(cas, res):
    """Retourne la liste des ecarts (vide = le cas passe)."""
    caps = res.get("captures", {})

    def sub(v):
        if isinstance(v, str):
            return re.sub(r"\{\{(\w+)\}\}", lambda m: str(caps.get(m.group(1), m.group(0))), v)
        if isinstance(v, list):
            return [sub(x) for x in v]
        if isinstance(v, dict):
            return {k: sub(x) for k, x in v.items()}
        return v

    att = sub(cas.get("attendu", {}))
    if res.get("variable_absente"):
        return ["depend d'une valeur non capturee (« %s ») : un cas precedent a echoue" % res["variable_absente"]]
    if "exception" in res:
        motif = att.get("exception")
        if motif and re.search(motif, res["exception"], re.I | re.S):
            return []
        return ["exception : " + res["exception"]]
    if att.get("exception"):
        return ["exception attendue (« %s ») mais la fonction a repondu" % att["exception"]]
    r = res.get("resultat")
    texte = en_texte(r)
    bas = texte.lower()
    ecarts = []
    if att.get("type") and res.get("type") != att["type"]:
        ecarts.append("type %s au lieu de %s" % (res.get("type"), att["type"]))
    if att.get("min_longueur") and len(texte) < att["min_longueur"]:
        ecarts.append("reponse trop courte (%d < %d)" % (len(texte), att["min_longueur"]))
    for t in att.get("contient", []):
        if t.lower() not in bas:
            ecarts.append("« %s » absent" % t)
    if att.get("un_parmi") and not any(t.lower() in bas for t in att["un_parmi"]):
        ecarts.append("aucun de %s" % att["un_parmi"])
    for m in att.get("regex", []):
        if not re.search(m, texte, re.I | re.S):
            ecarts.append("motif /%s/ introuvable" % m)
    for t in att.get("absent", []):
        if t.lower() in bas:
            ecarts.append("« %s » ne devrait pas apparaitre" % t)
    objet = r
    if isinstance(r, str) and (att.get("chemins") or "succes" in att):
        try:
            objet = json.loads(r)
        except ValueError:
            objet = None
    if "succes" in att:
        if not isinstance(objet, dict) or objet.get("success") is not att["succes"]:
            ecarts.append("success=%s attendu" % att["succes"])
    for chemin, valeur in att.get("chemins", {}).items():
        trouve, v = chemin_valeur(objet, chemin)
        if not trouve:
            ecarts.append("chemin %s absent" % chemin)
        elif valeur is not True and str(valeur).lower() not in en_texte(v).lower():
            ecarts.append("%s ne contient pas « %s »" % (chemin, valeur))
    ev = json.dumps(res.get("evenements", []), ensure_ascii=False)
    for m in att.get("evenements", []):
        if not re.search(m, ev, re.I | re.S):
            ecarts.append("evenement /%s/ non emis" % m)
    ap = json.dumps(res.get("appels", []), ensure_ascii=False)
    for m in att.get("appels", []):
        if not re.search(m, ap, re.I | re.S):
            ecarts.append("appel navigateur /%s/ non emis" % m)
    for attendu_envoi in att.get("envois", []):
        envois = res.get("envois", [])
        trouve = None
        for e in envois:
            if re.search(attendu_envoi.get("nom", ""), e.get("nom", ""), re.I):
                trouve = e; break
        if trouve is None:
            ecarts.append("fichier /%s/ non produit (produits : %s)" % (attendu_envoi.get("nom"), [e["nom"] for e in envois]))
            continue
        if attendu_envoi.get("entete") and not trouve["entete"].startswith(attendu_envoi["entete"]):
            ecarts.append("%s : entete %r au lieu de %r" % (trouve["nom"], trouve["entete"], attendu_envoi["entete"]))
        if trouve["taille"] < attendu_envoi.get("min_taille", 1):
            ecarts.append("%s : %d octets seulement" % (trouve["nom"], trouve["taille"]))
        for t in attendu_envoi.get("texte", []):
            if t.lower() not in trouve.get("texte", "").lower():
                ecarts.append("%s : « %s » absent du contenu" % (trouve["nom"], t))
        for n in attendu_envoi.get("entrees", []):
            if n not in trouve.get("entrees", []):
                ecarts.append("%s : entree %s absente de l'archive" % (trouve["nom"], n))
    return ecarts


# --------------------------------------------------------------------------- execution
def lancer(cid, outil, source, valves, user, cas, delai, fichiers=None):
    req = {"id": outil["id"], "classe": CLASSES[outil.get("type", "tool")], "source": source,
           "valves": valves, "user": user, "cas": cas, "fichiers": fichiers or {}}
    p = subprocess.run(["docker", "exec", "-i", cid, "python3", "-c", HARNAIS], input=json.dumps(req),
                       capture_output=True, text=True, timeout=delai)
    res = []
    for ligne in p.stdout.splitlines():
        if ligne.startswith(LIGNE):
            try:
                res.append(json.loads(ligne[len(LIGNE):]))
            except ValueError:
                pass
    return res, p


def code_et_valves(api, outil):
    """(code source, valves enregistrees) d'un outil. Filtres et actions sont des « fonctions » d'Open WebUI."""
    base = "/api/v1/" + ("tools" if outil.get("type", "tool") == "tool" else "functions") + "/id/" + outil["id"]
    code, t = api.call("GET", base)
    if code != 200 or not isinstance(t, dict) or "content" not in t:
        return None, {}
    code, v = api.call("GET", base + "/valves")
    return t["content"], (v if code == 200 and isinstance(v, dict) else {})


def fabriquer_fixture(nom):
    """Octets du fichier de test."""
    if nom == "voix.mp3":
        ip = container_ip("kokoro")
        if not ip:
            raise RuntimeError("kokoro n'est pas demarre")
        corps = json.dumps({"model": "kokoro", "voice": "ff_siwis", "response_format": "mp3",
                            "input": "Bonjour, ceci est un test de transcription automatique."}).encode()
        rq = urllib.request.Request("http://" + ip + ":8880/v1/audio/speech", data=corps,
                                    headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(rq, timeout=120) as r:
            return r.read()
    spec = importlib.util.spec_from_file_location("eval_agents", os.path.join(ROOT, "scripts", "eval-agents.py"))
    ea = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ea)
    return ea.FIXTURES[nom]()


MIMES = {"pdf": "application/pdf", "md": "text/markdown", "mp3": "audio/mpeg"}


def televerser_fixture(api, var, nom):
    """Envoie la fixture dans Open WebUI sans l'indexer ; renvoie l'element « fichier joint »."""
    octets = fabriquer_fixture(nom)
    code, rep = api.upload(nom, octets, "?process=false", content_type=MIMES.get(nom.rsplit(".", 1)[-1], "application/octet-stream"))
    if code != 200 or not isinstance(rep, dict) or not rep.get("id"):
        raise RuntimeError("televersement de %s refuse (%s) : %s" % (nom, code, str(rep)[:120]))
    return {"type": "file", "file": rep, "id": rep["id"], "url": "/api/v1/files/" + rep["id"], "name": nom,
            "status": "uploaded", "size": len(octets)}


def ecrire_rapport():
    """Regenere data/evals/index.html (scripts/rapport-tests.py) ; un echec du rapport n'invalide pas les tests."""
    try:
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "rapport-tests.py")], capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            info("rapport : " + (r.stdout.strip().splitlines() or ["data/evals/index.html"])[-1])
        else:
            warn("rapport non genere : " + (r.stderr.strip().splitlines() or ["?"])[-1])
    except (OSError, subprocess.TimeoutExpired) as e:
        warn("rapport non genere : " + str(e))


def utilisateur_test(api):
    code, u = api.call("GET", "/api/v1/auths/")
    if code != 200 or not u:
        return {"id": "test", "name": "Test", "email": "test@example.com", "role": "admin"}
    return {k: u.get(k) for k in ("id", "name", "email", "role")} | {"valves": {}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("outils", nargs="*", help="limiter a ces outils (ids du manifest)")
    ap.add_argument("--lent", action="store_true", help="inclut les cas marques « lent »")
    ap.add_argument("--couverture", action="store_true", help="controle statique seulement (sans Docker)")
    ap.add_argument("--sonder", nargs="+", metavar=("OUTIL", "FONCTION"), help="appelle une fonction, affiche la reponse")
    ap.add_argument("--json", help="fichier de resultats")
    ap.add_argument("--apercu", type=int, default=90, help="longueur de la reponse affichee (defaut 90 ; plus pour diagnostiquer)")
    a = ap.parse_args()

    if a.couverture:
        problemes = controle_couverture()
        for p in problemes:
            err(p)
        if not problemes:
            ok("couverture complete : chaque fonction a un test (ou une exclusion motivee)")
        return 1 if problemes else 0

    manifest = charger_manifest()
    outils = {t["id"]: t for t in manifest["tools"]}
    api, active = connect()
    # Conteneur pour docker exec : CELUI QUE connect() vient de garde-fouler (instance de test si STACK=test,
    # jamais l'Open WebUI de prod). Le compose brut viserait le projet de base, pas l'instance de test.
    ip_cid = _owui_container_id(read_env())
    if not ip_cid:
        err("Conteneur Open WebUI introuvable : tests impossibles.")
        return 1
    user = utilisateur_test(api)

    def contexte(oid):
        return code_et_valves(api, outils[oid])

    if a.sonder:
        oid, fn = a.sonder[0], a.sonder[1]
        args = json.loads(a.sonder[2]) if len(a.sonder) > 2 else {}
        if oid not in outils:
            err("outil inconnu : " + oid); return 1
        source, valves = contexte(oid)
        if source is None:
            err("outil absent d'Open WebUI (./stack outils)"); return 1
        res, p = lancer(ip_cid, outils[oid], source, valves, user, [{"id": "sonde", "fonction": fn, "args": args}], 600)
        if not res:
            print(p.stdout[-1500:], p.stderr[-1500:]); return 1
        r = res[0]
        if r.get("chargement"):
            print("CHARGEMENT IMPOSSIBLE : " + r["chargement"]); return 1
        print(json.dumps({k: v for k, v in r.items() if k != "id"}, ensure_ascii=False, indent=2))
        return 0

    problemes = controle_couverture()
    for p in problemes:
        warn(p)

    tests = charger_tests()
    par_outil = {}
    for c in tests["cas"]:
        par_outil.setdefault(c["outil"], []).append(c)
    echecs = reussis = ignores = 0
    detail = []
    debut_total = time.time()

    def noter(c, oid, statut, ecarts=None, r=None, raison=None):
        """Enregistre le cas dans le rapport (reussi / echec / ignore), avec ce qui etait envoye, attendu et recu."""
        detail.append({
            "id": c["id"], "outil": oid, "fonction": c["fonction"], "statut": statut, "ok": statut == "reussi",
            "ecarts": ecarts or [], "raison": raison, "duree": (r or {}).get("duree"),
            "args": json.dumps(c.get("args", {}), ensure_ascii=False)[:600], "attendu": c.get("attendu", {}),
            "resultat": en_texte((r or {}).get("resultat", (r or {}).get("exception", "")))[:2000] if r else "",
            "note": c.get("_note"), "lent": bool(c.get("lent")),
        })

    for oid, cas in par_outil.items():
        if a.outils and oid not in a.outils:
            continue
        outil = outils.get(oid)
        if not outil:
            continue
        a_lancer = []
        for c in cas:
            sv = [s for s in c.get("requires", outil["requires"]) if s not in active]
            if sv:
                raison = "service inactif : " + ", ".join(sv)
                print("⏭  %-34s %s" % (c["id"], raison)); ignores += 1; noter(c, oid, "ignore", raison=raison)
            elif c.get("lent") and not a.lent:
                print("⏭  %-34s lent (relancer avec --lent)" % c["id"]); ignores += 1
                noter(c, oid, "ignore", raison="cas lent : relancer avec --lent")
            else:
                a_lancer.append(c)
        if not a_lancer:
            continue

        def echec_groupe(raison):
            nonlocal echecs
            for c in a_lancer:
                err("%-34s %s" % (c["id"], raison)); noter(c, oid, "echec", [raison])
            echecs += len(a_lancer)

        source, valves = contexte(oid)
        if source is None:
            echec_groupe("outil absent d'Open WebUI (lance ./stack outils)")
            continue
        delai = sum(c.get("limite", 120) for c in a_lancer) + 60
        besoin = {}
        for c in a_lancer:
            besoin.update(c.get("fixtures", {}))
        fichiers = {}
        try:
            for var, nom in besoin.items():
                fichiers[var] = televerser_fixture(api, var, nom)
        except (RuntimeError, OSError) as e:
            echec_groupe("fichier de test impossible : %s" % e)
            for f in fichiers.values():
                api.call("DELETE", "/api/v1/files/" + f["id"])
            continue
        try:
            res, p = lancer(ip_cid, outil, source, valves, user, a_lancer, delai, fichiers)
        except subprocess.TimeoutExpired:
            echec_groupe("delai depasse")
            continue
        finally:
            for f in fichiers.values():
                api.call("DELETE", "/api/v1/files/" + f["id"])
        par_id = {r["id"]: r for r in res}
        if "*" in par_id:
            echec_groupe("chargement de l'outil impossible : %s" % par_id["*"].get("chargement"))
            continue
        for c in a_lancer:
            r = par_id.get(c["id"])
            if r is None:
                raison = "aucune reponse du harnais (%s)" % (p.stderr.strip().splitlines() or ["?"])[-1][:120]
                err("%-34s %s" % (c["id"], raison)); echecs += 1; noter(c, oid, "echec", [raison])
                continue
            if r.get("ignore"):
                print("⏭  %-34s %s" % (c["id"], r["ignore"])); ignores += 1; noter(c, oid, "ignore", r=r, raison=r["ignore"])
                continue
            ecarts = juger(c, r)
            apercu = en_texte(r.get("resultat", r.get("exception", ""))).replace("\n", " ")[:a.apercu]
            if ecarts:
                err("%-34s %s | recu : %s" % (c["id"], " ; ".join(ecarts)[:300], apercu)); echecs += 1
                noter(c, oid, "echec", ecarts, r)
            else:
                ok("%-34s %5.1fs  %s" % (c["id"], r.get("duree", 0), apercu)); reussis += 1
                noter(c, oid, "reussi", r=r)

    print("")
    bilan = "Bilan : %d reussi(s), %d en echec, %d ignore(s)" % (reussis, echecs, ignores)
    (err if echecs else ok)(bilan)
    maintenant = datetime.now()
    chemin = a.json or os.path.join(ROOT, "data", "evals", "fonctions-" + maintenant.strftime("%Y-%m-%d_%H%M%S") + ".json")
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    git = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump({"type": "fonctions", "date": maintenant.isoformat(timespec="seconds"), "commit": git,
                   "duree_s": round(time.time() - debut_total, 1), "lent": a.lent, "outils_choisis": a.outils,
                   "reussis": reussis, "echecs": echecs, "ignores": ignores,
                   "couverture_manquante": problemes, "cas": detail}, f, ensure_ascii=False, indent=1)
    info("detail : " + os.path.relpath(chemin, ROOT))
    ecrire_rapport()
    return 1 if (echecs or problemes) else 0


if __name__ == "__main__":
    sys.exit(main())
