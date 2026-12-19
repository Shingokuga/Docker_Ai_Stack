#!/usr/bin/env python3
"""guide-interface.py — donnees de l'interface (guide, tuiles, menu « ? ») et bandeaux d'Open WebUI.

    ./stack interface            (lance aussi a la fin de ./stack agents)

1. Ecrit openwebui-ui/marque/guide.json (ignore par git, propre a chaque installation) :
   - agents : ceux de l'ensemble installe (AGENT_SET), avec ce qu'ils font, leurs exemples, leurs skills, et
     « admin » pour ceux que seuls les administrateurs voient. Le guide les montre tous.
   - prompts : les modeles de demande (openwebui-prompts/prompts.json), pour les tuiles de la page d'accueil.
   - skills : les skills metier qui ont un titre francais (openwebui-agents/skills-titres.json), pour les tuiles.
   - liens : adresses LAN de n8n et Portainer (menu « ? » des administrateurs), calculees depuis .env comme
     scripts/liens-outils.sh. Aucune sur une instance client hebergee (INSTANCE_ROLE=client) : ces outils sont
     ceux du proprietaire.
   Copie les icones des agents dans openwebui-ui/marque/agents/<id>.png.
   Le dossier marque est monte DANS le dossier static servi par Open WebUI : un fichier reecrit ici est servi
   aussitot, sans redemarrage.
2. Pose les bandeaux d'Open WebUI (fonction native, visibles de tous, en lecture seule) :
   - le guide : lien vers /static/aide.html, non masquable ;
   - les nouveautes : openwebui-ui/nouveautes.md s'il n'est pas vide, masquable ; un nouveau texte le fait
     reapparaitre (identifiant = empreinte du texte).
   Les bandeaux poses a la main dans Reglages admin > Interface sont gardes.
"""
import hashlib
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webui_common import ROOT, connect, err, info, ok, read_env, warn  # noqa: E402

MARQUE = os.path.join(ROOT, "openwebui-ui", "marque")
AGENTS_DIR = os.path.join(ROOT, "openwebui-agents")
PREFIXE_BANDEAU = "ustack-"
THEMES = {"réunion": "Réunions", "mail": "E-mails", "vente": "Vente", "marketing": "Marketing", "image": "Images",
          "finance": "Finance", "juridique": "Juridique", "rh": "Ressources humaines", "projet": "Projets",
          "rédaction": "Rédaction", "stratégie": "Stratégie et gestion", "recherche": "Recherche et analyse",
          "réseaux-sociaux": "Réseaux sociaux", "productivité": "Productivité personnelle"}


def charger(chemin):
    with open(chemin, encoding="utf-8") as f:
        return json.load(f)


def liens(env):
    if env.get("INSTANCE_ROLE") == "client":
        return {}
    base = env.get("BASE_DOMAIN") or "local"
    sfx = env.get("HTTPS_PORT_SUFFIX") or ""
    res = {"n8n": "https://automatisation.%s%s" % (base, sfx), "portainer": "https://admin.%s%s" % (base, sfx)}
    try:
        import modules as _modules
        actifs = _modules.modules_actifs()
        if "automatisations" not in actifs:
            res.pop("n8n")
    except (ImportError, OSError, ValueError):
        pass
    return res


def donnees(env):
    manifest = charger(os.path.join(AGENTS_DIR, "manifest.json"))
    titres = charger(os.path.join(AGENTS_DIR, "skills-titres.json"))["titres"]
    sets = {s.strip() for s in (env.get("AGENT_SET") or "clients").split(",") if s.strip()}
    os.makedirs(os.path.join(MARQUE, "agents"), exist_ok=True)
    agents, skills, vus = [], [], set()
    try:  # modules (config/modules.json) : agents, sections de modeles et liens des modules installes seulement
        import modules as _modules
        exclus, hors = _modules.agents_exclus(), _modules.toutes_sections() - _modules.sections_actives()
    except (ImportError, OSError, ValueError):
        exclus, hors = set(), set()
    for a in manifest["agents"]:
        if a.get("sets") and not (set(a["sets"]) & sets) or a.get("interne") or a["id"] in exclus:
            continue
        dossier = os.path.join(AGENTS_DIR, a["dir"])
        icone = os.path.join(dossier, "icone.png")
        if os.path.isfile(icone):
            shutil.copyfile(icone, os.path.join(MARQUE, "agents", a["id"] + ".png"))
        index = os.path.join(dossier, "skills.json")
        siennes = []
        if os.path.isfile(index):
            for s in charger(index)["skills"]:
                if s["id"] in titres:
                    siennes.append(titres[s["id"]])
                    if s["id"] not in vus:
                        vus.add(s["id"])
                        skills.append({"id": s["id"], "titre": titres[s["id"]], "agent": a["name"]})
        agents.append({"id": a["id"], "nom": a["name"], "description": a.get("description", ""),
                       "limites": a.get("limites", ""), "validation": a.get("validation", ""),
                       "admin": a.get("acces") == "admin", "icone": os.path.isfile(icone),
                       "exemples": [" — ".join(s["title"]) if isinstance(s["title"], list) else s["title"]
                                    for s in a.get("suggestions", [])], "skills": siennes,
                       "entree": bool(a.get("default") or a.get("default_groupe"))})
    prompts = []
    for p in charger(os.path.join(ROOT, "openwebui-prompts", "prompts.json"))["prompts"]:
        tags = p.get("tags") or []
        if tags and tags[0] in hors:
            continue
        prompts.append({"commande": p["command"], "nom": p["name"],
                        "theme": THEMES.get(tags[0], tags[0].capitalize()) if tags else "Divers",
                        # mots de la recherche de l'accueil : etiquettes + debut du texte du modele
                        "mots": " ".join(tags + [(p.get("content") or "")[:300]]).replace("\n", " ")})
    return {"genere": time.strftime("%Y-%m-%d %H:%M"), "agents": agents, "prompts": prompts, "skills": skills,
            "liens": liens(env)}


def ecrire(d):
    chemin = os.path.join(MARQUE, "guide.json")
    tmp = chemin + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, chemin)  # le dossier est monte (pas le fichier) : remplacer le fichier est sans risque
    ok("Guide de l'interface : %d agent(s), %d modele(s) de demande, %d skill(s) en tuiles"
       % (len(d["agents"]), len(d["prompts"]), len(d["skills"])))


def bandeaux(env):
    nom = (env.get("WEBUI_NAME") or "").strip() or "la plateforme"
    voulus = [{"id": PREFIXE_BANDEAU + "guide", "type": "info", "title": "",
               "content": "📘 Qui fait quoi dans %s ? [Le guide des agents et des outils](/static/aide.html)" % nom,
               "dismissible": False, "timestamp": int(time.time())}]
    chemin = os.path.join(ROOT, "openwebui-ui", "nouveautes.md")
    if os.path.isfile(chemin):
        texte = " ".join(l.strip() for l in open(chemin, encoding="utf-8")
                         if l.strip() and not l.lstrip().startswith("#")).strip()
        if texte:
            empreinte = hashlib.sha256(texte.encode()).hexdigest()[:10]
            voulus.append({"id": PREFIXE_BANDEAU + "nouveautes-" + empreinte, "type": "success", "title": "",
                           "content": "✨ Nouveau : " + texte, "dismissible": True, "timestamp": int(time.time())})
    api, _ = connect(env)
    code, actuels = api.call("GET", "/api/v1/configs/banners")
    if code != 200 or not isinstance(actuels, list):
        err("Bandeaux illisibles (" + str(code) + ")")
        return False
    a_la_main = [b for b in actuels if not str(b.get("id", "")).startswith(PREFIXE_BANDEAU)]
    # Un bandeau inchange garde son horodatage : Open WebUI ne le refait pas apparaitre a ceux qui l'ont masque.
    anciens = {b["id"]: b for b in actuels}
    for b in voulus:
        if b["id"] in anciens and anciens[b["id"]].get("content") == b["content"]:
            b["timestamp"] = anciens[b["id"]].get("timestamp", b["timestamp"])
    code, rep = api.call("POST", "/api/v1/configs/banners", {"banners": a_la_main + voulus})
    if code != 200:
        err("Bandeaux refuses : %s %s" % (code, str(rep)[:150]))
        return False
    ok("Bandeaux : guide%s" % (" + nouveautes" if len(voulus) > 1 else ""))
    return True


def main():
    env = read_env()
    ecrire(donnees(env))
    try:
        return 0 if bandeaux(env) else 1
    except SystemExit:
        raise
    except Exception as e:  # Open WebUI arrete : le guide est ecrit, les bandeaux attendront le prochain passage
        warn("Bandeaux non poses (Open WebUI injoignable ?) : " + str(e)[:150])
        return 1


if __name__ == "__main__":
    sys.exit(main())
