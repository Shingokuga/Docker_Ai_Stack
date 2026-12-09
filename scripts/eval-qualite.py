#!/usr/bin/env python3
"""eval-qualite.py — QUALITE des reponses sur les bases de connaissances (./stack eval-qualite).

eval-agents.py verifie ce que les agents FONT (appels d'outils). Ici on mesure ce qu'ils REPONDENT :
pour chaque cas de openwebui-agents/evals-qualite.json (question, fichier source, faits attendus, reference) :

  1. recherche  : la base est interrogee comme le fait Open WebUI (/api/v1/retrieval/query/collection :
                  hybride BM25 + dense + reranker, reglages en service). Le fichier source est-il dans les
                  passages remontes, et a quel rang ?
  2. reponse    : la question est posee au modele avec la base jointe (/api/chat/completions, files=collection),
                  exactement comme un utilisateur qui choisit la base avec « # ».
  3. faits      : les expressions attendues sont-elles dans la reponse (controle mecanique, sans LLM) ?
  4. juge       : le modele de la stack note la reponse (temperature 0, sans raisonnement) :
                  exactitude 0-2 (vs reference), fidelite 0-2 (rien d'invente hors des passages), citation 0-1.

Mesure de reference AVANT tout changement de modele, d'embeddings, de reranker ou de decoupage : relancer
apres, comparer. Rien n'est modifie (lecture seule ; aucune conversation enregistree).

    ./stack eval-qualite                       tous les cas
    ./stack eval-qualite --cas guide-langue    un ou plusieurs cas (virgules)
    ./stack eval-qualite --base "Guide"        les cas d'une base (debut du nom)
    ./stack eval-qualite --modele orchestrateur   repondre avec un autre modele (le juge reste « chat »)
    ./stack eval-qualite --decoupage 256,512,1024  mesure le DECOUPAGE (voir plus bas), sans poser de question

--decoupage : recopie le texte des fichiers des bases dans des collections Qdrant TEMPORAIRES (prefixe
eval_decoupage_), une par taille de passage, puis mesure le rappel de chaque taille (recherche dense seule,
memes embeddings bge-m3). Les collections sont supprimees a la fin. Les bases en service ne sont pas touchees.

Sortie : data/evals/qualite-<date>.json et .md ; code 1 si le score moyen passe sous --seuil (defaut 0).
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.request
import uuid
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webui_common import ROOT, connect, container_ip, err, info, ok, read_env, warn  # noqa: E402

CAS = os.path.join(ROOT, "openwebui-agents", "evals-qualite.json")

CONSIGNE_JUGE = """Tu es un correcteur rigoureux. On a pose une question a un assistant qui disposait de passages
d'une base documentaire. Note sa reponse en la comparant a la REFERENCE (la bonne reponse) et aux PASSAGES.

- exactitude : 2 = la reponse contient l'essentiel de la reference, sans erreur ; 1 = partielle ou imprecise ;
  0 = fausse, hors sujet, ou « je ne sais pas » alors que la reference existe.
- fidelite : 2 = tout ce qui est affirme est soutenu par les passages ou la reference ; 1 = un ajout mineur non
  soutenu ; 0 = une affirmation importante inventee ou contraire aux passages.
- citation : 1 = la reponse renvoie a sa source (marque [1], nom du document, « selon le guide »...) ; 0 = non.

Reponds UNIQUEMENT par un objet JSON sur une ligne :
{"exactitude": 0|1|2, "fidelite": 0|1|2, "citation": 0|1, "commentaire": "une phrase en francais"}"""


def http(url, corps=None, entetes=None, timeout=300, methode=None):
    data = json.dumps(corps).encode() if corps is not None else None
    req = urllib.request.Request(url, data=data, method=methode or ("POST" if data else "GET"),
                                 headers=dict({"Content-Type": "application/json"}, **(entetes or {})))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        brut = r.read().decode("utf-8", "replace")
        return json.loads(brut) if brut else None


class LiteLLM:
    def __init__(self, env):
        ip = container_ip("litellm")
        if not ip:
            err("LiteLLM n'est pas demarre.")
            raise SystemExit(1)
        self.base = "http://%s:4000" % ip
        self.cle = {"Authorization": "Bearer " + (env.get("LITELLM_INSTANCE_KEY") or env.get("LITELLM_MASTER_KEY", ""))}

    def chat(self, messages, modele="chat", max_tokens=400):
        rep = http(self.base + "/v1/chat/completions", {
            "model": modele, "messages": messages, "temperature": 0.0, "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False}}, self.cle, timeout=300)
        return (rep["choices"][0]["message"].get("content") or "").strip()

    def embed(self, textes):
        rep = http(self.base + "/v1/embeddings", {"model": "bge-m3", "input": textes}, self.cle, timeout=300)
        return [d["embedding"] for d in sorted(rep["data"], key=lambda d: d["index"])]


def bases(api):
    st, r = api.call("GET", "/api/v1/knowledge/")
    return {k["name"]: k for k in (r.get("items", r) if isinstance(r, dict) else r or [])}


def trouver_base(toutes, nom):
    if nom in toutes:
        return toutes[nom]
    proches = [k for n, k in toutes.items() if n.lower().startswith(nom.lower())]
    return proches[0] if proches else None


# ------------------------------------------------------------------ 1. recherche
def recherche(api, base_id, question, source):
    t0 = time.time()
    st, q = api.call("POST", "/api/v1/retrieval/query/collection",
                     {"collection_names": [base_id], "query": question, "k": 10}, timeout=120)
    duree = round(time.time() - t0, 2)
    if st != 200 or not isinstance(q, dict):
        return {"erreur": "recherche %s" % st, "duree_s": duree}
    noms = [m.get("name") or m.get("source") for m in (q.get("metadatas") or [[]])[0]]
    rang = next((i + 1 for i, n in enumerate(noms) if n and source in n), None)
    return {"rang": rang, "trouve": rang is not None, "passages": len(noms), "noms": noms, "duree_s": duree,
            "textes": (q.get("documents") or [[]])[0]}


# ------------------------------------------------------------------ 2. reponse
def reponse(api, modele, base, question):
    t0 = time.time()
    st, r = api.call("POST", "/api/chat/completions", {
        "model": modele, "stream": False, "messages": [{"role": "user", "content": question}],
        "files": [{"type": "collection", "id": base["id"], "name": base["name"]}],
        "chat_template_kwargs": {"enable_thinking": False}}, timeout=600)
    duree = round(time.time() - t0, 1)
    if st != 200 or not isinstance(r, dict) or not r.get("choices"):
        return {"erreur": "reponse %s %s" % (st, str(r)[:200]), "duree_s": duree}
    texte = r["choices"][0]["message"].get("content") or ""
    texte = re.sub(r"<think>.*?</think>", "", texte, flags=re.S).strip()
    return {"texte": texte, "duree_s": duree, "sources": [
        ((s.get("metadata") or [{}])[0] or {}).get("name") for s in r.get("sources") or []]}


# ------------------------------------------------------------------ 3. faits et 4. juge
def faits(cas, texte):
    manquants = [f for f in cas.get("faits", []) if not re.search(f, texte or "", re.I)]
    return {"presents": len(cas.get("faits", [])) - len(manquants), "sur": len(cas.get("faits", [])), "manquants": manquants}


def juger(llm, cas, texte, passages):
    contexte = "\n---\n".join(p[:1500] for p in (passages or [])[:5])
    demande = ("QUESTION : %s\n\nREFERENCE : %s\n\nPASSAGES :\n%s\n\nREPONSE DE L'ASSISTANT :\n%s"
               % (cas["question"], cas["reference"], contexte or "(aucun)", texte))
    for essai in range(2):
        brut = llm.chat([{"role": "system", "content": CONSIGNE_JUGE}, {"role": "user", "content": demande}])
        m = re.search(r"\{.*\}", brut, re.S)
        try:
            note = json.loads(m.group(0)) if m else None
            if note and all(k in note for k in ("exactitude", "fidelite", "citation")):
                return {k: note[k] for k in ("exactitude", "fidelite", "citation", "commentaire") if k in note}
        except ValueError:
            pass
    return {"erreur": "juge illisible", "brut": brut[:200]}


def score(r):
    j = r.get("juge") or {}
    if "exactitude" not in j:
        return 0.0
    return round((j["exactitude"] / 2 * 0.5 + j["fidelite"] / 2 * 0.35 + j["citation"] * 0.15) * 100, 1)


# ------------------------------------------------------------------ decoupage (collections temporaires)
def decouper(texte, taille, recouvrement):
    """Decoupe comme Open WebUI : d'abord aux titres markdown, puis par paquets de ~taille tokens (4 car./token)."""
    blocs, courant = [], []
    for ligne in texte.split("\n"):
        if re.match(r"^#{1,6} ", ligne) and courant:
            blocs.append("\n".join(courant))
            courant = []
        courant.append(ligne)
    if courant:
        blocs.append("\n".join(courant))
    maxc, rec = taille * 4, recouvrement * 4
    morceaux = []
    for b in blocs:
        b = b.strip()
        while len(b) > maxc:
            coupe = b.rfind("\n", 0, maxc)
            coupe = coupe if coupe > maxc // 2 else maxc
            morceaux.append(b[:coupe])
            b = b[max(coupe - rec, 1):]
        if b:
            morceaux.append(b)
    return morceaux


def mesure_decoupage(api, llm, env, cas_choisis, tailles):
    ip = container_ip("qdrant")
    if not ip:
        err("Qdrant n'est pas demarre.")
        return None
    qd = "http://%s:6333" % ip
    cle = {"api-key": env.get("QDRANT_API_KEY", "")}
    toutes = bases(api)
    noms_bases = sorted({c["base"] for c in cas_choisis})
    textes = []  # (nom_fichier, texte)
    for nb in noms_bases:
        b = trouver_base(toutes, nb)
        st, d = api.call("GET", "/api/v1/knowledge/%s/files?page=1" % b["id"])
        for f in (d.get("items", d) if isinstance(d, dict) else d) or []:
            st, c = api.call("GET", "/api/v1/files/%s/data/content" % f["id"])
            contenu = (c or {}).get("content") if isinstance(c, dict) else None
            if contenu:
                textes.append((f.get("filename") or f["meta"].get("name"), contenu))
    info("%d fichiers recopies depuis %d base(s)" % (len(textes), len(noms_bases)))
    resultats = []
    for taille in tailles:
        nom = "eval_decoupage_%d_%s" % (taille, uuid.uuid4().hex[:6])
        morceaux = [(n, m) for n, t in textes for m in decouper(t, taille, min(100, taille // 8))]
        try:
            http(qd + "/collections/" + nom, {"vectors": {"size": 1024, "distance": "Cosine"}}, cle, methode="PUT")
            for i in range(0, len(morceaux), 32):
                lot = morceaux[i:i + 32]
                vecteurs = llm.embed([m for _, m in lot])
                http(qd + "/collections/%s/points?wait=true" % nom, {"points": [
                    {"id": i + j, "vector": v, "payload": {"name": n, "len": len(m)}}
                    for j, ((n, m), v) in enumerate(zip(lot, vecteurs))]}, cle, methode="PUT")
            rangs = []
            for c in cas_choisis:
                v = llm.embed([c["question"]])[0]
                rep = http(qd + "/collections/%s/points/search" % nom, {"vector": v, "limit": 10, "with_payload": True}, cle)
                noms = [p["payload"]["name"] for p in rep["result"]]
                rangs.append(next((i + 1 for i, n in enumerate(noms) if c["source"] in n), None))
            n = len(rangs)
            res = {"taille_tokens": taille, "passages": len(morceaux),
                   "longueur_moyenne_car": round(sum(len(m) for _, m in morceaux) / max(len(morceaux), 1)),
                   "rappel_1": round(sum(1 for r in rangs if r and r <= 1) / n, 3),
                   "rappel_3": round(sum(1 for r in rangs if r and r <= 3) / n, 3),
                   "rappel_10": round(sum(1 for r in rangs if r) / n, 3),
                   "mrr": round(sum(1 / r for r in rangs if r) / n, 3)}
            resultats.append(res)
            ok("decoupage %4d tokens : %4d passages, rappel@1 %.2f, @3 %.2f, MRR %.2f"
               % (taille, res["passages"], res["rappel_1"], res["rappel_3"], res["mrr"]))
        finally:
            try:
                http(qd + "/collections/" + nom, None, cle, methode="DELETE")
            except Exception as e:  # noqa: BLE001
                warn("collection temporaire %s non supprimee : %s" % (nom, e))
    return resultats


# ------------------------------------------------------------------ rapport
def markdown(rapport):
    s = rapport["synthese"]
    l = ["# Evaluation de la qualite des reponses — %s" % rapport["date"], "",
         "Modele : `%s` · juge : `chat` · %d cas" % (rapport["modele"], s["cas"]), "",
         "| Mesure | Valeur |", "|---|---|",
         "| Score moyen (0-100) | **%s** |" % s["score_moyen"],
         "| Source retrouvee par la recherche (rappel) | %s %% (rang 1 : %s %%) |" % (s["rappel_pct"], s["rang1_pct"]),
         "| Faits attendus presents | %s %% |" % s["faits_pct"],
         "| Exactitude moyenne (0-2) | %s |" % s["exactitude"],
         "| Fidelite moyenne (0-2) | %s |" % s["fidelite"],
         "| Reponses qui citent leur source | %s %% |" % s["citation_pct"],
         "| Temps de reponse median | %s s |" % s["duree_mediane_s"], "", "## Par base", "",
         "| Base | Cas | Score | Rappel | Faits |", "|---|---|---|---|---|"]
    for b, v in sorted(rapport["par_base"].items()):
        l.append("| %s | %d | %s | %s %% | %s %% |" % (b, v["cas"], v["score"], v["rappel_pct"], v["faits_pct"]))
    l += ["", "## Cas faibles (score < 70)", ""]
    for r in rapport["cas"]:
        if r["score"] < 70:
            l.append("- **%s** (%s) : %s — recherche rang %s ; faits manquants %s ; %s" % (
                r["id"], r["score"], r["question"], (r.get("recherche") or {}).get("rang"),
                (r.get("faits") or {}).get("manquants"), (r.get("juge") or {}).get("commentaire", r.get("erreur", ""))))
    if rapport.get("decoupage"):
        l += ["", "## Decoupage (collections temporaires, recherche dense seule)", "",
              "| Taille (tokens) | Passages | Rappel@1 | Rappel@3 | Rappel@10 | MRR |", "|---|---|---|---|---|---|"]
        for d in rapport["decoupage"]:
            l.append("| %d | %d | %s | %s | %s | %s |" % (d["taille_tokens"], d["passages"], d["rappel_1"], d["rappel_3"], d["rappel_10"], d["mrr"]))
    return "\n".join(l) + "\n"


def synthese(resultats):
    n = max(len(resultats), 1)
    juges = [r["juge"] for r in resultats if "exactitude" in (r.get("juge") or {})]
    nj = max(len(juges), 1)
    durees = sorted(r.get("reponse", {}).get("duree_s", 0) for r in resultats)
    rech = [r.get("recherche") or {} for r in resultats]
    fa = [r.get("faits") or {} for r in resultats]
    return {"cas": len(resultats),
            "score_moyen": round(sum(r["score"] for r in resultats) / n, 1),
            "rappel_pct": round(100 * sum(1 for x in rech if x.get("trouve")) / n),
            "rang1_pct": round(100 * sum(1 for x in rech if x.get("rang") == 1) / n),
            "faits_pct": round(100 * sum(x.get("presents", 0) for x in fa) / max(sum(x.get("sur", 0) for x in fa), 1)),
            "exactitude": round(sum(j["exactitude"] for j in juges) / nj, 2),
            "fidelite": round(sum(j["fidelite"] for j in juges) / nj, 2),
            "citation_pct": round(100 * sum(j["citation"] for j in juges) / nj),
            "duree_mediane_s": durees[len(durees) // 2] if durees else None}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cas", help="identifiants separes par des virgules")
    ap.add_argument("--base", help="debut du nom de la base")
    ap.add_argument("--modele", default="chat")
    ap.add_argument("--decoupage", help="tailles de passage a comparer, en tokens (ex. 256,512,1024)")
    ap.add_argument("--seuil", type=float, default=0)
    ap.add_argument("--json", help="chemin du rapport JSON")
    a = ap.parse_args()

    env = read_env()
    api, _ = connect(env)
    llm = LiteLLM(env)
    tous = json.load(open(CAS, encoding="utf-8"))["cas"]
    choisis = [c for c in tous if (not a.cas or c["id"] in a.cas.split(","))
               and (not a.base or c["base"].lower().startswith(a.base.lower()))]
    if not choisis:
        err("aucun cas ne correspond")
        return 1
    date = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    rapport = {"date": date, "modele": a.modele, "cas": [], "par_base": {}}

    if a.decoupage:
        rapport["decoupage"] = mesure_decoupage(api, llm, env, choisis, [int(t) for t in a.decoupage.split(",")])
    else:
        toutes = bases(api)
        for i, c in enumerate(choisis, 1):
            r = {"id": c["id"], "base": c["base"], "question": c["question"]}
            b = trouver_base(toutes, c["base"])
            if not b:
                r.update(erreur="base introuvable : " + c["base"], score=0.0)
                rapport["cas"].append(r)
                warn("%s : base introuvable" % c["id"])
                continue
            r["recherche"] = recherche(api, b["id"], c["question"], c["source"])
            r["reponse"] = reponse(api, a.modele, b, c["question"])
            texte = r["reponse"].get("texte", "")
            r["faits"] = faits(c, texte)
            if texte:
                r["juge"] = juger(llm, c, texte, r["recherche"].get("textes"))
            r["score"] = score(r)
            r["recherche"].pop("textes", None)
            rapport["cas"].append(r)
            j = r.get("juge") or {}
            (ok if r["score"] >= 70 else warn)("[%2d/%d] %-28s score %5.1f | rang %-4s | faits %d/%d | E%s F%s C%s | %ss" % (
                i, len(choisis), c["id"], r["score"], r["recherche"].get("rang"), r["faits"]["presents"], r["faits"]["sur"],
                j.get("exactitude", "?"), j.get("fidelite", "?"), j.get("citation", "?"), r["reponse"].get("duree_s")))
        rapport["synthese"] = synthese(rapport["cas"])
        for nb in sorted({r["base"] for r in rapport["cas"]}):
            sous = [r for r in rapport["cas"] if r["base"] == nb]
            s = synthese(sous)
            rapport["par_base"][nb] = {"cas": len(sous), "score": s["score_moyen"], "rappel_pct": s["rappel_pct"], "faits_pct": s["faits_pct"]}

    dossier = os.path.join(ROOT, "data", "evals")
    os.makedirs(dossier, exist_ok=True)
    chemin = a.json or os.path.join(dossier, "qualite-%s.json" % date)
    json.dump(rapport, open(chemin, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if rapport.get("synthese"):
        md = markdown(rapport)
        open(chemin.rsplit(".", 1)[0] + ".md", "w", encoding="utf-8").write(md)
        s = rapport["synthese"]
        print("\nScore moyen %s/100 · rappel %s %% · faits %s %% · citation %s %% · fidelite %s/2"
              % (s["score_moyen"], s["rappel_pct"], s["faits_pct"], s["citation_pct"], s["fidelite"]))
    elif rapport.get("decoupage"):
        md = markdown(dict(rapport, synthese={"cas": len(choisis), "score_moyen": "-", "rappel_pct": "-", "rang1_pct": "-",
                                               "faits_pct": "-", "exactitude": "-", "fidelite": "-", "citation_pct": "-",
                                               "duree_mediane_s": "-"}))
        open(chemin.rsplit(".", 1)[0] + ".md", "w", encoding="utf-8").write(md)
    print("Rapport : " + chemin)
    if rapport.get("synthese") and rapport["synthese"]["score_moyen"] < a.seuil:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
