#!/usr/bin/env python3
"""client.py — instances Open WebUI des clients (une par client), sur les services partages du proprietaire.

    ./stack client creer <nom> [--url https://chat.client.fr] [--email admin@client.fr] [--rpm N] [--tpm N]
    ./stack client liste
    ./stack client maj <nom ...|--tous> [--pilote <nom> [--pilote-seul]]   par vagues : le pilote d'abord, puis les autres
    ./stack client retour <nom>                            revient a la version d'avant la derniere mise a jour
    ./stack client limites <nom> [--rpm N] [--tpm N]       limites LiteLLM de la cle du client (0 = aucune)
    ./stack client supprimer <nom> --oui                   efface l'instance ET ses donnees (RGPD : fin de contrat)

Une instance = un clone du depot (CLIENTS_DIR/<nom>), son .env (sans aucun secret du proprietaire), son Postgres, son
Qdrant, son Open WebUI, une cle LiteLLM « instance-<nom> » (consommation par client). Les services partages
(LiteLLM, SearXNG, Docling, ComfyUI, voix, studio video) sont joints par le reseau « partage_net ».
Caddy ecrit un fichier par client dans caddy/clients/ : https://<identifiant>.<domaine> (8 caracteres aleatoires, sans le
nom du client ; --url pour imposer une adresse) -> Open WebUI du client.
Le registre est data/clients.json (chemin, URL, version courante et precedente, pilote).
"""
import argparse
import importlib.util
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRE = os.path.join(ROOT, "data", "clients.json")
SERVICES_PARTAGES = ["litellm", "searxng", "docling-serve", "comfyui", "kokoro", "whisper", "stt", "tts", "diarization",
                     "studio-video", "voix-fr", "llama-vision", "bge-rerank"]
# Reglages recopies du .env du proprietaire (jamais un secret : mots de passe, cles, jetons)
RECOPIE = re.compile(r"^(TZ|WEBUI_NAME|BASE_DOMAIN|HTTPS_PORT_SUFFIX|HTTP_PORT|RESEAU_PARTAGE|KOKORO_VOICE_DEFAULT|AGENTS_EPINGLES|"
                     r"STT_URL|TTS_URL|TTS_MODEL|TTS_VOICE|WHISPER_LANGUAGE|"
                     r"RAG_[A-Z_]+|ENABLE_[A-Z_]+|MEMORIES_[A-Z_]+|DEFAULT_USER_ROLE|CHAT_RETENTION_[A-Z_]+|"
                     r"IMG_[A-Z_]+)$")
SECRET = re.compile(r"(KEY|PASSWORD|SECRET|TOKEN)")

spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_a, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _a


def info(m): print("ℹ  " + m)
def ok(m): print("✅ " + m)
def echec(m): print("❌ " + m, file=sys.stderr)


def lire_env(chemin):
    env = {}
    with open(chemin, encoding="utf-8") as f:
        for l in f:
            l = l.rstrip("\n")
            if l and not l.startswith("#") and "=" in l:
                k, v = l.split("=", 1)
                env[k] = v
    return env


def registre():
    try:
        with open(REGISTRE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def sauver(reg):
    os.makedirs(os.path.dirname(REGISTRE), exist_ok=True)
    with open(REGISTRE, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=2)
    os.chmod(REGISTRE, 0o600)


def sh(args, cwd, **kw):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, **kw)


def compose(dossier, *args, **kw):
    return sh(["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", *args], dossier, **kw)


def commit(dossier):
    return sh(["git", "rev-parse", "--short", "HEAD"], dossier).stdout.strip()


def litellm():
    env = cwt.read_env()
    ip = cwt.container_ip("litellm")
    if not ip or not env.get("LITELLM_MASTER_KEY"):
        raise SystemExit("LiteLLM n'est pas demarre (ou LITELLM_MASTER_KEY manque).")
    return cwt.WebUI("http://%s:4000" % ip, env["LITELLM_MASTER_KEY"])


def limites(rpm, tpm):
    d = {}
    if rpm is not None:
        d["rpm_limit"] = rpm or None
    if tpm is not None:
        d["tpm_limit"] = tpm or None
    return d


def attendre_ok(dossier, service="open-webui", delai=600):
    fin = time.time() + delai
    while time.time() < fin:
        r = compose(dossier, "ps", service, "--format", "{{.Health}}")
        if r.stdout.strip() == "healthy":
            return True
        time.sleep(5)
    return False


def deployer(dossier):
    """Outils, agents et modeles de demande de l'instance, depuis SON dossier (meme scripts que le proprietaire)."""
    code = 0
    for script in ("durcir-openwebui.py", "create-webui-tools.py", "create-webui-agents.py", "create-webui-prompts.py"):
        chemin = os.path.join(dossier, "scripts", script)
        if not os.path.exists(chemin):
            continue
        r = subprocess.run([sys.executable, chemin], cwd=dossier)
        if r.returncode != 0:
            echec("%s a echoue (code %d)" % (script, r.returncode))
            code = 1
    return code


def completer_requis(dossier):
    """docker-compose.yml est lu en entier (extends) : ses variables obligatoires doivent avoir une valeur, meme pour des
    services absents de l'instance. Valeur factice « inutilise » (jamais un secret du proprietaire)."""
    chemin = os.path.join(dossier, ".env")
    env = lire_env(chemin)
    with open(os.path.join(dossier, "docker-compose.yml"), encoding="utf-8") as f:
        requis = set(re.findall(r"\$\{(\w+):\?", f.read()))
    with open(os.path.join(dossier, "versions.env"), encoding="utf-8") as f:
        requis -= {l.split("=", 1)[0] for l in f if "=" in l}
    manque = sorted(k for k in requis if k not in env)
    if manque:
        with open(chemin, "a", encoding="utf-8") as f:
            f.write("# variables exigees par docker-compose.yml, sans usage dans une instance client\n")
            for k in manque:
                f.write("%s=inutilise\n" % k)


def aligner_partages(dossier):
    """La liste des services partages suit celle du proprietaire (un service ajoute, ex. stt/tts, devient visible des
    outils de l'instance au prochain ./stack client maj). Ecriture sur place : le .env garde ses droits (0600)."""
    chemin = os.path.join(dossier, ".env")
    with open(chemin, encoding="utf-8") as f:
        lignes = f.read().splitlines()
    voulue = "SERVICES_PARTAGES=" + ",".join(SERVICES_PARTAGES)
    nouvelles = [voulue if l.startswith("SERVICES_PARTAGES=") else l for l in lignes]
    if voulue not in nouvelles:
        nouvelles.append(voulue)
    if nouvelles != lignes:
        with open(chemin, "r+", encoding="utf-8") as f:
            f.seek(0)
            f.write("\n".join(nouvelles) + "\n")
            f.truncate()


PORTE_CLES = os.path.join(ROOT, "data", "comfyui-porte", "cles.json")


def porte_cles(modifier):
    """Lit, modifie (fonction modifier(dict)) et reecrit data/comfyui-porte/cles.json : {empreinte SHA-256 de la cle: client}.
    La porte (comfyui-porte) relit le fichier a chaque requete : rien a redemarrer."""
    import hashlib
    os.makedirs(os.path.dirname(PORTE_CLES), exist_ok=True)
    try:
        with open(PORTE_CLES, encoding="utf-8") as f:
            cles = json.load(f)
    except (OSError, ValueError):
        cles = {}
    modifier(cles, lambda c: hashlib.sha256(c.encode()).hexdigest())
    tmp = PORTE_CLES + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cles, f, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, PORTE_CLES)


def cle_porte_creer(nom):
    """Cle ComfyUI du client (une par instance), enregistree par empreinte cote porte ; renvoie la cle en clair."""
    cle = "porte-" + secrets.token_urlsafe(32)

    def ajouter(cles, h):
        for k in [k for k, v in cles.items() if v == nom]:
            del cles[k]
        cles[h(cle)] = nom
    porte_cles(ajouter)
    return cle


def cle_porte_retirer(nom):
    porte_cles(lambda cles, h: [cles.pop(k) for k in [k for k, v in cles.items() if v == nom]])


def aligner_porte(dossier, nom):
    """Le .env d'une instance a la cle et l'adresse de la porte ComfyUI (instances creees avant la porte comprises)."""
    chemin = os.path.join(dossier, ".env")
    env = lire_env(chemin)
    lignes = []
    if not env.get("COMFYUI_PORTE_KEY"):
        lignes.append("COMFYUI_PORTE_KEY=" + cle_porte_creer(nom))
    if env.get("COMFYUI_BASE_URL") != "http://comfyui-porte:8188":
        lignes.append("COMFYUI_BASE_URL=http://comfyui-porte:8188")
    if lignes:
        with open(chemin, "r+", encoding="utf-8") as f:
            contenu = [l for l in f.read().splitlines() if not l.startswith("COMFYUI_BASE_URL=")]
            f.seek(0)
            f.write("\n".join(contenu + lignes) + "\n")
            f.truncate()


def caddy_recharger():
    r = cwt.compose("exec", "-T", "caddy", "caddy", "reload", "--config", "/etc/caddy/Caddyfile")
    return r.returncode == 0


def clients_dir():
    env = cwt.read_env()
    return os.path.abspath(os.environ.get("CLIENTS_DIR") or env.get("CLIENTS_DIR") or os.path.join(ROOT, "..", "ustack-clients"))


# ------------------------------------------------------------------ creer
def creer(a):
    nom = a.nom
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,19}", nom):
        echec("Nom invalide : 2 a 20 caracteres, minuscules, chiffres et tirets.")
        return 1
    reg = registre()
    dossier = os.path.join(clients_dir(), nom)
    if nom in reg or os.path.exists(dossier):
        echec("Le client « %s » existe deja (%s)." % (nom, dossier))
        return 1
    env_p = cwt.read_env()
    reseau = env_p.get("RESEAU_PARTAGE") or "ustack_partage_net"
    if sh(["docker", "network", "inspect", reseau], ROOT).returncode != 0:
        echec("Le reseau partage « %s » n'existe pas : lancez ./stack up (il est cree avec la stack ; LiteLLM et les services "
              "partages y sont rattaches au prochain demarrage)." % reseau)
        return 1
    domaine = env_p.get("BASE_DOMAIN") or "local"
    # Adresse publique = un identifiant aleatoire, sans le nom du client (on ne devine pas qui est client chez vous)
    ident = secrets.token_hex(4)
    url = (a.url or "https://%s.%s%s" % (ident, domaine, env_p.get("HTTPS_PORT_SUFFIX", ""))).rstrip("/")
    hote = re.sub(r"^https?://", "", url).split("/")[0].split(":")[0]
    mel = a.email or "admin@%s.invalid" % nom
    mdp = secrets.token_urlsafe(18)

    # 1. cle LiteLLM du client (consommation et limites par client)
    ll = litellm()
    st, rep = ll.call("POST", "/key/generate", dict({"key_alias": "instance-" + nom, "metadata": {"instance": nom, "cree_par": "stack client"}},
                                                    **limites(a.rpm, a.tpm)))
    if st != 200 or not rep.get("key"):
        echec("Creation de la cle LiteLLM refusee : %s %s" % (st, rep))
        return 1
    cle = rep["key"]
    ok("Cle LiteLLM « instance-%s » creee" % nom)

    # 2. dossier du client : clone du depot (memes scripts, memes outils, memes agents)
    branche = sh(["git", "rev-parse", "--abbrev-ref", "HEAD"], ROOT).stdout.strip() or "main"
    os.makedirs(os.path.dirname(dossier), exist_ok=True)
    r = sh(["git", "clone", "--quiet", "--branch", branche, ROOT, dossier], ROOT)
    if r.returncode != 0:
        echec("Clone impossible : " + r.stderr.strip()[:200])
        ll.call("POST", "/key/delete", {"key_aliases": ["instance-" + nom]})
        return 1
    shutil.copy(os.path.join(ROOT, "versions.env"), os.path.join(dossier, "versions.env"))
    # data/ doit exister AVANT le demarrage : sinon Docker le cree en root (volume de Postgres) et les scripts de
    # l'instance (base « Lecons », agents) ne peuvent plus y ecrire.
    os.makedirs(os.path.join(dossier, "data", "lecons", "valides"), exist_ok=True)

    # 3. .env du client : reglages non secrets du proprietaire + secrets PROPRES au client
    lignes = ["# Instance client « %s » — genere par ./stack client creer. Aucun secret du proprietaire." % nom,
              "COMPOSE_PROJECT_NAME=ustack-" + nom, "COMPOSE_FILE=docker-compose.client.yml",
              "INSTANCE_ROLE=client", "INSTANCE_NOM=" + nom, "WEBUI_URL_PUBLIC=" + url,
              "PROPRIETAIRE_DIR=" + ROOT, "SERVICES_PARTAGES=" + ",".join(SERVICES_PARTAGES),
              "LITELLM_INSTANCE_KEY=" + cle, "COMFYUI_PORTE_KEY=" + cle_porte_creer(nom),
              "COMFYUI_BASE_URL=http://comfyui-porte:8188", "POSTGRES_PASSWORD=" + secrets.token_hex(24),
              "QDRANT_API_KEY=" + secrets.token_urlsafe(32), "WEBUI_SECRET_KEY=" + secrets.token_urlsafe(32),
              "WEBUI_ADMIN_EMAIL=" + mel, "WEBUI_ADMIN_PASSWORD=" + mdp]
    deja = {l.split("=", 1)[0] for l in lignes}
    for k, v in env_p.items():
        if RECOPIE.match(k) and not SECRET.search(k) and k not in deja:
            lignes.append("%s=%s" % (k, v))
    chemin_env = os.path.join(dossier, ".env")
    with open(chemin_env, "w", encoding="utf-8") as f:
        f.write("\n".join(lignes) + "\n")
    os.chmod(chemin_env, 0o600)

    completer_requis(dossier)

    # 4. Caddy : un fichier par client
    with open(os.path.join(ROOT, "caddy", "clients", nom + ".caddy"), "w", encoding="utf-8") as f:
        f.write("%s {\n    tls internal\n    encode zstd gzip\n    header {\n        -Server\n        X-Content-Type-Options nosniff\n"
                "        Referrer-Policy no-referrer\n    }\n    reverse_proxy oi-%s:8080\n}\n" % (hote, nom))
    if not caddy_recharger():
        info("Caddy non recharge (arrete ?) : le client sera joignable au prochain demarrage de Caddy.")

    # 5. demarrage, puis outils/agents/modeles de demande
    info("Demarrage (premiere fois : creation de la base, une minute ou deux)...")
    r = compose(dossier, "up", "-d")
    if r.returncode != 0:
        echec("Demarrage refuse : " + (r.stderr.strip().splitlines() or [""])[-1])
        return 1
    if not attendre_ok(dossier):
        echec("Open WebUI du client n'est pas pret apres 10 min : docker compose logs dans %s" % dossier)
        return 1
    reg[nom] = {"dossier": dossier, "url": url, "email": mel, "cree": time.strftime("%Y-%m-%d"), "version": commit(dossier),
                "precedente": "", "pilote": False}
    sauver(reg)
    code = deployer(dossier)
    print()
    ok("Client « %s » pret : %s" % (nom, url))
    print("   Administrateur : %s   mot de passe : %s   (aussi dans %s)" % (mel, mdp, chemin_env))
    print("   DNS / tunnel : %s doit pointer vers ce serveur (Caddy, port 443)." % hote)
    return code


# ------------------------------------------------------------------ liste / limites
def liste(a):
    reg = registre()
    if not reg:
        print("Aucun client. ./stack client creer <nom>")
        return 0
    for nom, c in sorted(reg.items()):
        r = compose(c["dossier"], "ps", "open-webui", "--format", "{{.Status}}") if os.path.isdir(c["dossier"]) else None
        etat = (r.stdout.strip() or "arrete") if r else "dossier absent"
        print("%-16s %-40s %s  version %s%s  [%s]" % (nom, c["url"], c["cree"], c.get("version", "?"),
                                                     " (pilote)" if c.get("pilote") else "", etat))
    return 0


def regler_limites(a):
    if a.nom not in registre():
        echec("Client inconnu : " + a.nom)
        return 1
    ll = litellm()
    st, inf = ll.call("GET", "/key/info?key=" + lire_env(os.path.join(registre()[a.nom]["dossier"], ".env"))["LITELLM_INSTANCE_KEY"])
    if a.rpm is None and a.tpm is None:
        i = (inf or {}).get("info") or {}
        print("%s : rpm=%s tpm=%s depense=%s" % (a.nom, i.get("rpm_limit"), i.get("tpm_limit"), i.get("spend")))
        return 0
    corps = dict({"key": lire_env(os.path.join(registre()[a.nom]["dossier"], ".env"))["LITELLM_INSTANCE_KEY"]}, **limites(a.rpm, a.tpm))
    st, rep = ll.call("POST", "/key/update", corps)
    (ok if st == 200 else echec)("Limites de %s : %s" % (a.nom, "mises a jour" if st == 200 else "%s %s" % (st, rep)))
    return 0 if st == 200 else 1


# ------------------------------------------------------------------ maj / retour
def mettre_a_jour_un(nom, c):
    d = c["dossier"]
    avant = commit(d)
    r = sh(["git", "pull", "--quiet", "--ff-only"], d)
    if r.returncode != 0:
        echec("%s : git pull refuse : %s" % (nom, r.stderr.strip()[:200]))
        return False
    shutil.copy(os.path.join(ROOT, "versions.env"), os.path.join(d, "versions.env"))
    completer_requis(d)
    aligner_partages(d)
    aligner_porte(d, nom)
    r = compose(d, "up", "-d", "--remove-orphans")
    if r.returncode == 0 and "openwebui-ui/" in sh(["git", "diff", "--name-only", avant, "HEAD"], d).stdout:
        compose(d, "restart", "open-webui")  # le dossier statique est copie au demarrage : sinon ancien loader.js
    if r.returncode != 0 or not attendre_ok(d, delai=300):
        echec("%s : demarrage apres mise a jour echoue : ./stack client retour %s" % (nom, nom))
        c["precedente"], c["version"] = avant, commit(d)
        return False
    if deployer(d) != 0:
        echec("%s : outils/agents en echec : ./stack client retour %s" % (nom, nom))
        c["precedente"], c["version"] = avant, commit(d)
        return False
    c["precedente"], c["version"] = avant, commit(d)
    ok("%s : %s -> %s" % (nom, avant, c["version"]))
    return True


def maj(a):
    reg = registre()
    noms = list(reg) if a.tous else (a.noms or ([a.pilote] if a.pilote else []))
    inconnus = [n for n in noms if n not in reg]
    if inconnus or not noms:
        echec("Indiquez des clients existants ou --tous (inconnus : %s)." % ", ".join(inconnus or ["aucun nom"]))
        return 1
    if a.pilote:
        if a.pilote not in reg:
            echec("Pilote inconnu : " + a.pilote)
            return 1
        for n in reg:
            reg[n]["pilote"] = (n == a.pilote)
        noms = [a.pilote] + [n for n in noms if n != a.pilote]
    else:
        noms.sort(key=lambda n: not reg[n].get("pilote"))  # le pilote enregistre passe en premier
    for n in noms:
        if not mettre_a_jour_un(n, reg[n]):
            sauver(reg)
            echec("Arret de la vague : les clients suivants ne sont PAS mis a jour (%s)." % ", ".join(noms[noms.index(n) + 1:]) or "aucun")
            return 1
        sauver(reg)
        if a.pilote_seul and n == a.pilote:
            info("Pilote « %s » a jour. Verifiez-le, puis : ./stack client maj --tous" % n)
            return 0
    return 0


def retour(a):
    reg = registre()
    c = reg.get(a.nom)
    if not c or not c.get("precedente"):
        echec("Rien a restaurer pour « %s » (aucune mise a jour enregistree)." % a.nom)
        return 1
    d = c["dossier"]
    r = sh(["git", "checkout", "--quiet", c["precedente"]], d)
    if r.returncode != 0:
        echec("Retour impossible : " + r.stderr.strip()[:200])
        return 1
    compose(d, "up", "-d", "--remove-orphans")
    attendre_ok(d, delai=300)
    code = deployer(d)
    c["version"], c["precedente"] = commit(d), ""
    sauver(reg)
    ok("%s : retour a la version %s" % (a.nom, c["version"]))
    return code


# ------------------------------------------------------------------ supprimer
def supprimer(a):
    reg = registre()
    c = reg.get(a.nom)
    if not c:
        echec("Client inconnu : " + a.nom)
        return 1
    if not a.oui:
        echec("Efface l'instance « %s » ET toutes ses donnees (conversations, fichiers, base). Relancez avec --oui." % a.nom)
        return 1
    d = c["dossier"]
    if os.path.isdir(d):
        compose(d, "down", "-v", "--remove-orphans")
        # Postgres et Qdrant ecrivent leurs fichiers sous un autre utilisateur : on les efface depuis un conteneur
        img = lire_env(os.path.join(ROOT, "versions.env")).get("IMG_POSTGRES")
        if img and os.path.isdir(os.path.join(d, "data")):
            sh(["docker", "run", "--rm", "-v", os.path.join(d, "data") + ":/d", "--entrypoint", "sh", img, "-c",
                "rm -rf /d/* /d/.[!.]* 2>/dev/null; true"], ROOT)
        shutil.rmtree(d, ignore_errors=True)
        if os.path.isdir(d):
            echec("Le dossier %s n'a pas pu etre efface entierement : supprimez-le a la main (sudo rm -rf)." % d)
            return 1
    try:
        os.remove(os.path.join(ROOT, "caddy", "clients", a.nom + ".caddy"))
        caddy_recharger()
    except OSError:
        pass
    cle_porte_retirer(a.nom)
    try:
        litellm().call("POST", "/key/delete", {"key_aliases": ["instance-" + a.nom]})
    except SystemExit:
        info("LiteLLM arrete : supprimez la cle « instance-%s » plus tard (./stack cle-instance --liste)." % a.nom)
    del reg[a.nom]
    sauver(reg)
    ok("Client « %s » supprime (donnees, cle LiteLLM, adresse)." % a.nom)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("creer"); p.add_argument("nom"); p.add_argument("--url"); p.add_argument("--email")
    p.add_argument("--rpm", type=int); p.add_argument("--tpm", type=int); p.set_defaults(f=creer)
    sp.add_parser("liste").set_defaults(f=liste)
    p = sp.add_parser("limites"); p.add_argument("nom"); p.add_argument("--rpm", type=int); p.add_argument("--tpm", type=int)
    p.set_defaults(f=regler_limites)
    p = sp.add_parser("maj"); p.add_argument("noms", nargs="*"); p.add_argument("--tous", action="store_true")
    p.add_argument("--pilote"); p.add_argument("--pilote-seul", action="store_true"); p.set_defaults(f=maj)
    p = sp.add_parser("retour"); p.add_argument("nom"); p.set_defaults(f=retour)
    p = sp.add_parser("supprimer"); p.add_argument("nom"); p.add_argument("--oui", action="store_true"); p.set_defaults(f=supprimer)
    a = ap.parse_args()
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
