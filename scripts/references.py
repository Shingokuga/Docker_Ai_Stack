#!/usr/bin/env python3
"""references.py — controle de tracabilite des references citees par un agent.

Principe (le meme que pour le conseil : on ne demande pas au modele de se surveiller, on verifie cote code) :
chaque identifiant verifiable de la REPONSE FINALE (DOI, arXiv, URL, article de loi, numero de decret,
numero d'affaire europeenne) doit apparaitre dans une SORTIE D'OUTIL de la meme conversation
(recherche, lecture de page). Un identifiant que l'agent n'a jamais vu passer est une fabrication
probable : le test echoue, sauf si la reponse le signale comme non verifie.

Utilisation :
    python3 scripts/references.py --test                  # auto-test des extracteurs (aucun reseau)
    python3 scripts/references.py CHAT_ID [CHAT_ID ...]   # audite des conversations existantes
Utilisable aussi en module : from references import auditer_message

Limites assumees : on controle la PRESENCE de l'identifiant dans ce que les outils ont renvoye,
pas sa veracite sur le web. Un identifiant lu dans une page fausse est trace mais faux ; un identifiant
exact mais jamais lu (connu du modele) est signale a tort : c'est voulu, la regle est « une source citee
= une source lue ».
"""
import json
import re
import sys

DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"'<>)\]]+", re.I)
ARXIV = re.compile(r"\barxiv[:\s./]*(?:abs/)?(\d{4}\.\d{4,5})(?:v\d+)?\b", re.I)
URL = re.compile(r"https?://[^\s\"'<>)\]]+", re.I)
# « article L. 232-11 », « art. R123-4 », « L. 226-1 du code ... »
ARTICLE = re.compile(r"\b(?:articles?|art\.)\s*([LRD]\.?\s*\d{1,4}(?:-\d+){1,3})", re.I)
# Numero d'affaire europeenne : C-590/22, T-12/21
AFFAIRE = re.compile(r"\b([CT]-\d{1,4}/\d{2})\b")
# Decret / arrete / loi numerotes : « decret n° 2020-1234 », « loi n° 2014-366 »
TEXTE_NUM = re.compile(r"\b(?:d[ée]cret|arr[êe]t[ée]|loi|ordonnance)\s+n[°o]?\s*(\d{2,4}-\d{1,4})", re.I)

# Marqueurs par lesquels l'agent declare lui-meme ne pas avoir verifie
NON_VERIFIE = re.compile(r"non v[ée]rifi[ée]|[àa] v[ée]rifier|non lu|pas lu|non confirm[ée]", re.I)


def _norm(s):
    return re.sub(r"[\s.]+", "", s).lower()


def extraire_identifiants(texte):
    """Retourne {type: [identifiants normalises, dedoublonnes]} pour un texte."""
    sortie = {"doi": [], "arxiv": [], "url": [], "article": [], "affaire": [], "texte": []}
    texte = texte or ""
    sortie["doi"] = list(dict.fromkeys(m.group(0).rstrip(".,;:").lower() for m in DOI.finditer(texte)))
    sortie["arxiv"] = list(dict.fromkeys(m.group(1) for m in ARXIV.finditer(texte)))
    urls = [m.group(0).rstrip(".,;:*_") for m in URL.finditer(texte)]
    sortie["url"] = list(dict.fromkeys(u for u in urls if "doi.org/" not in u.lower()))
    sortie["article"] = list(dict.fromkeys(_norm(m.group(1)) for m in ARTICLE.finditer(texte)))
    sortie["affaire"] = list(dict.fromkeys(m.group(1) for m in AFFAIRE.finditer(texte)))
    sortie["texte"] = list(dict.fromkeys(m.group(1) for m in TEXTE_NUM.finditer(texte)))
    return sortie


def _present(typ, ident, brut_outils):
    """Vrai si l'identifiant apparait dans le texte brut renvoye par les outils."""
    if typ == "article":
        return ident in _norm(brut_outils)
    if typ == "url":
        base = ident.split("#")[0].rstrip("/").lower()
        return base in brut_outils.lower()
    return ident.lower() in brut_outils.lower()


def texte_outils(msg):
    """Concatene tout ce que les outils ont renvoye dans ce message (sorties + sources)."""
    morceaux = []
    for o in msg.get("output") or []:
        if isinstance(o, dict) and o.get("type") in ("function_call_output", "tool_result"):
            morceaux.append(json.dumps(o, ensure_ascii=False))
    for s in msg.get("sources") or []:
        morceaux.append(json.dumps(s, ensure_ascii=False))
    for k in ("statusHistory", "files"):
        if msg.get(k):
            morceaux.append(json.dumps(msg[k], ensure_ascii=False))
    # anciennes versions : resultat dans des blocs <details type="tool_calls" ... result="...">
    morceaux.extend(re.findall(r"<details[^>]*type=\"tool_calls\"[^>]*>.*?</details>", msg.get("content") or "", re.S))
    return "\n".join(morceaux).replace("\\/", "/")


def auditer_message(msg, contexte_amont=""):
    """Audite le message assistant : retourne la liste des identifiants cites mais jamais vus par un outil.

    contexte_amont : texte des tours precedents (question, outils anterieurs) ou l'identifiant peut avoir ete lu.
    """
    reponse = re.sub(r"<details.*?</details>", "", msg.get("content") or "", flags=re.S)
    brut = texte_outils(msg) + "\n" + (contexte_amont or "")
    ids = extraire_identifiants(reponse)
    non_traces = []
    for typ, liste in ids.items():
        for ident in liste:
            if _present(typ, ident, brut):
                continue
            # tolerance : l'agent signale lui-meme « non verifie » juste apres l'identifiant (80 caracteres)
            coeur = re.search(r"\d.*", ident).group(0) if typ == "article" else ident
            pos = reponse.lower().find(coeur.lower())
            declare = pos >= 0 and bool(NON_VERIFIE.search(reponse[pos:pos + len(coeur) + 80]))
            non_traces.append({"type": typ, "id": ident, "declare_non_verifie": declare})
    return non_traces


def auditer_chat(chat):
    """Audite tous les tours assistant d'un chat (dict renvoye par GET /api/v1/chats/<id>)."""
    msgs = (((chat or {}).get("chat") or {}).get("history") or {}).get("messages", {})
    tours = sorted([m for m in msgs.values() if m.get("role") == "assistant"], key=lambda m: m.get("timestamp") or 0)
    amont, rapport = "", []
    for i, m in enumerate(tours, 1):
        rapport.append({"tour": i, "non_traces": auditer_message(m, amont)})
        amont += "\n" + texte_outils(m) + "\n" + (m.get("content") or "")
    # contexte amont inclut aussi les messages utilisateur (l'utilisateur peut fournir l'identifiant)
    return rapport


def _autotest():
    msg = {
        "content": ("Selon la loi (article L. 232-11 du code du sport) et arXiv:2401.01234, voir\n"
                    "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000006 et le DOI 10.1038/s41467-025-62211-4 "
                    "[à vérifier]. Il y a aussi l affaire C-590/22 puis, bien plus loin dans le texte et sans aucune precision supplementaire sur ce point, le décret n° 2020-1234."),
        "output": [{"type": "function_call_output",
                    "output": "Page Legifrance : Article L232-11 ... https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000006 ... arXiv 2401.01234"}],
    }
    nt = auditer_message(msg)
    ids = {(n["type"], n["id"]): n["declare_non_verifie"] for n in nt}
    attendu_non_traces = {("doi", "10.1038/s41467-025-62211-4"), ("affaire", "C-590/22"), ("texte", "2020-1234")}
    attendu_traces = [("article", "l232-11"), ("arxiv", "2401.01234")]
    ok = set(ids) == attendu_non_traces and all(k not in ids for k in attendu_traces)
    ok = ok and ids[("doi", "10.1038/s41467-025-62211-4")] is True and ids[("affaire", "C-590/22")] is False
    print(("✅ auto-test references : OK" if ok else "❌ auto-test references : ECHEC %r" % (ids,)))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--test" in sys.argv:
        sys.exit(_autotest())
    sys.path.insert(0, __file__.rsplit("/", 1)[0])
    import webui_common as wc  # noqa: E402
    api, _ = wc.connect(wc.read_env())
    rc = 0
    for cid in sys.argv[1:]:
        code, chat = api.call("GET", "/api/v1/chats/" + cid)
        if code != 200:
            print("!! chat illisible", cid)
            rc = 2
            continue
        for t in auditer_chat(chat):
            for n in t["non_traces"]:
                if not n["declare_non_verifie"]:
                    rc = rc or 1
                print("%s tour %d : %s %s%s" % (cid[:8], t["tour"], n["type"], n["id"],
                                               "  (signale non verifie)" if n["declare_non_verifie"] else "  ← JAMAIS VU PAR UN OUTIL"))
    sys.exit(rc)
