#!/usr/bin/env python3
"""cle-instance.py — cle LiteLLM dediee a cette instance Open WebUI (au lieu de la cle maitre).

    ./stack cle-instance [nom]        cree ou reutilise la cle « instance-<nom> » (nom : INSTANCE_NOM, sinon « principale »)
    ./stack cle-instance --liste      cles d'instance existantes, consommation du jour
    ./stack cle-instance --simuler    affiche sans rien changer

- LiteLLM : cle virtuelle key_alias=instance-<nom>, SANS limite de requetes simultanees par cle : LiteLLM
  rejetterait (429) au lieu de faire attendre. La limite est GLOBALE, dans SGLang (VLLM_MAX_NUM_SEQS,
  --max-running-requests) : au-dela, les requetes attendent leur tour, toutes instances confondues.
  La consommation (jetons, requetes) est comptee par cle dans la base LiteLLM, sans plafond pour l'instant.
- Nombre de cles d'instance : illimite (une par client, creation automatisable) ; LITELLM_MAX_INSTANCES > 0 pose un plafond.
- .env : LITELLM_INSTANCE_KEY=<cle> (ajoutee ou remplacee).
- Open WebUI (base) : la connexion au modele et les embeddings du RAG passent de la cle maitre a la cle
  d'instance. Les valves des outils suivent au prochain ./stack outils (lance a la fin).
La cle maitre reste reservee a l'administration (outil litellm, scripts).
"""
import importlib.util
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _argv

SIMULER = "--simuler" in sys.argv
ARGS = [a for a in sys.argv[1:] if not a.startswith("-")]


def ecrire_env(cle, valeur):
    chemin = os.path.join(ROOT, ".env")
    with open(chemin, encoding="utf-8") as f:
        texte = f.read()
    ligne = "%s=%s" % (cle, valeur)
    if re.search(r"(?m)^%s=" % re.escape(cle), texte):
        texte = re.sub(r"(?m)^%s=.*$" % re.escape(cle), lambda _: ligne, texte)
    else:
        texte = texte.rstrip("\n") + "\n\n# Cle LiteLLM de cette instance (./stack cle-instance)\n" + ligne + "\n"
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(texte)
    os.chmod(chemin, 0o600)


def main():
    env = cwt.read_env()
    maitre = env.get("LITELLM_MASTER_KEY", "")
    ip = cwt.container_ip("litellm")
    if not ip or not maitre:
        print("LiteLLM n'est pas demarre ou LITELLM_MASTER_KEY manque.", file=sys.stderr)
        return 1
    ll = cwt.WebUI("http://%s:4000" % ip, maitre)
    st, liste = ll.call("GET", "/key/list?return_full_object=true&size=100")
    if st != 200:
        print("Lecture des cles LiteLLM impossible : %s %s" % (st, liste), file=sys.stderr)
        return 1
    cles = [k for k in (liste.get("keys") or []) if isinstance(k, dict) and str(k.get("key_alias") or "").startswith("instance-")]

    if "--liste" in sys.argv:
        for k in cles:
            print("%-28s limite/cle=%s  depense=%s  creee=%s" % (k["key_alias"], k.get("max_parallel_requests"),
                                                                k.get("spend"), str(k.get("created_at"))[:10]))
        print("%d cle(s) d'instance (plafond : %s)" % (len(cles), env.get("LITELLM_MAX_INSTANCES") or "aucun"))
        return 0

    nom = re.sub(r"[^a-z0-9-]+", "-", (ARGS[0] if ARGS else env.get("INSTANCE_NOM") or "principale").lower()).strip("-")
    alias = "instance-" + nom
    maxi = int(env.get("LITELLM_MAX_INSTANCES") or 0)  # 0 = illimite
    parallele = int(env.get("LITELLM_PARALLELE") or 0)  # 0 = pas de limite par cle
    actuelle = env.get("LITELLM_INSTANCE_KEY", "")
    existante = next((k for k in cles if k["key_alias"] == alias), None)

    cle = None
    if existante and actuelle:
        st, inf = ll.call("GET", "/key/info?key=" + actuelle)
        if st == 200 and (inf.get("info") or {}).get("key_alias") == alias:
            cle = actuelle
            print("Cle %s deja en place (.env)" % alias)
            voulu = parallele if parallele > 0 else None
            if (inf.get("info") or {}).get("max_parallel_requests") != voulu and not SIMULER:
                st, r = ll.call("POST", "/key/update", {"key": cle, "max_parallel_requests": voulu})
                print("Limite par cle : %s (%s)" % (voulu or "aucune", "OK" if st == 200 else "ECHEC %s %s" % (st, r)))
    if cle is None:
        if not existante and maxi > 0 and len(cles) >= maxi:
            print("Refus : deja %d cles d'instance (%s), maximum LITELLM_MAX_INSTANCES=%d."
                  % (len(cles), ", ".join(k["key_alias"] for k in cles), maxi), file=sys.stderr)
            return 1
        if SIMULER:
            print("(simulation) creerait la cle %s (max_parallel_requests=%d) et l'ecrirait dans .env" % (alias, parallele))
            return 0
        if existante:  # secret perdu (absent de .env) : on la remplace
            ll.call("POST", "/key/delete", {"key_aliases": [alias]})
        corps = {"key_alias": alias, "metadata": {"instance": nom, "cree_par": "stack cle-instance"}}
        if parallele > 0:
            corps["max_parallel_requests"] = parallele
        st, rep = ll.call("POST", "/key/generate", corps)
        if st != 200 or not rep.get("key"):
            print("Creation refusee : %s %s" % (st, rep), file=sys.stderr)
            return 1
        cle = rep["key"]
        ecrire_env("LITELLM_INSTANCE_KEY", cle)
        print("Cle %s creee (max_parallel_requests=%d) et ecrite dans .env" % (alias, parallele))

    # Open WebUI : remplacer la cle maitre par la cle d'instance la ou elle est enregistree en base.
    oi_ip = cwt.container_ip("open-webui")
    if not oi_ip:
        print("Open WebUI arrete : configuration a refaire plus tard (./stack cle-instance)", file=sys.stderr)
        return 1
    base = "http://%s:8080" % oi_ip
    api = cwt.WebUI(base, cwt.login(base, env["WEBUI_ADMIN_EMAIL"], env["WEBUI_ADMIN_PASSWORD"]))
    st, oc = api.call("GET", "/openai/config")
    cles_oi = oc.get("OPENAI_API_KEYS") or []
    if maitre in cles_oi:
        oc["OPENAI_API_KEYS"] = [cle if k == maitre else k for k in cles_oi]
        if not SIMULER:
            st, r = api.call("POST", "/openai/config/update", oc)
            print("Open WebUI, connexion LiteLLM : cle d'instance (%s)" % ("OK" if st == 200 else "ECHEC %s %s" % (st, r)))
    st, emb = api.call("GET", "/api/v1/retrieval/embedding")
    if (emb.get("openai_config") or {}).get("key") == maitre:
        emb["openai_config"]["key"] = cle
        corps = {k: v for k, v in emb.items() if k != "status"}
        if not SIMULER:
            st, r = api.call("POST", "/api/v1/retrieval/embedding/update", corps)
            print("Open WebUI, embeddings du RAG : cle d'instance (%s)" % ("OK" if st == 200 else "ECHEC %s %s" % (st, r)))

    # Verification : la cle d'instance repond.
    st, r = cwt.WebUI("http://%s:4000" % ip, cle).call("GET", "/v1/models")
    print("Controle : la cle d'instance liste %s modele(s) (HTTP %s)" % (len((r or {}).get("data") or []), st))
    if SIMULER:
        return 0
    print("Valves des outils : ./stack outils")
    return subprocess.call([sys.executable, os.path.join(ROOT, "scripts", "create-webui-tools.py")])


if __name__ == "__main__":
    sys.exit(main())
