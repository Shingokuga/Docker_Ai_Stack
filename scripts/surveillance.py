#!/usr/bin/env python3
"""surveillance.py — controle de la stack toutes les 5 minutes ; alerte seulement quand l'etat CHANGE.

    ./stack surveillance            un passage (ce que fait la tache cron)
    ./stack surveillance --etat     affiche l'etat sans alerter
    ./stack surveillance --test     envoie une alerte de test
    ./stack surveillance --cron     installe la tache (toutes les 5 minutes)

Controles : conteneurs (malsain, redemarrage en boucle, arret anormal, service qui s'arrete), GPU (pilote
joignable, temperature), disque (racine et sauvegardes), modele de chat (vrai appel d'un jeton via LiteLLM),
ComfyUI (joignable ; faux manque de memoire « Requested 4 bytes » -> redemarrage automatique), derniere
sauvegarde (moins de 26 h si la tache est installee).

Alertes : POST JSON sur le webhook n8n « ustack-alertes » (workflow « Alertes de la stack » -> Telegram,
cree par scripts/n8n-alertes.py). Si n8n ne repond pas, l'alerte reste dans data/surveillance/alertes.log.
Etat courant (pour l'interface ou d'autres outils) : data/surveillance/etat.json.
Historique (une ligne JSON par passage, ~30 jours) : data/surveillance/historique.jsonl ; lu par l'outil
« Supervision de la stack » (tendance, veille) monte en lecture seule dans Open WebUI.
"""
import fcntl
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("cwt", os.path.join(ROOT, "scripts", "create-webui-tools.py"))
cwt = importlib.util.module_from_spec(spec)
_argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cwt)
sys.argv = _argv

DOSSIER = os.path.join(ROOT, "data", "surveillance")
ETAT = os.path.join(DOSSIER, "etat.json")
JOURNAL = os.path.join(DOSSIER, "alertes.log")
HISTORIQUE = os.path.join(DOSSIER, "historique.jsonl")
VERROU = os.path.join(DOSSIER, ".historique.lock")
HISTORIQUE_JOURS = 30  # duree gardee ; purge des que la plus vieille ligne depasse 31 jours (une reecriture par jour, pas a chaque passage)
TEMP_MAX = 85
DISQUE_MIN_POURCENT = 10
FAUX_OOM = "would exceed allowed memory"
# Moteurs du modele de chat, interchangeables sur le meme port/alias (docs/BASALT.md) : un seul tourne a la fois.
MOTEURS_CHAT = ("sglang", "basalt")


def sh(*cmd, timeout=60):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (subprocess.TimeoutExpired, OSError) as e:
        return subprocess.CompletedProcess(cmd, 1, "", str(e))


def controles(env, precedent):
    """{cle: (niveau, message)} des problemes en cours ; niveau = critique | alerte. + infos (actions faites)."""
    pb, infos, en_marche = {}, [], []
    # 1. Conteneurs
    r = cwt.compose("ps", "-a", "--format", "{{.Service}}|{{.State}}|{{.Health}}|{{.ExitCode}}")
    for ligne in r.stdout.split():
        svc, etat, sante, code = (ligne.split("|") + ["", "", ""])[:4]
        if etat == "running":
            en_marche.append(svc)
            if sante == "unhealthy":
                pb["conteneur:" + svc] = ("alerte", "Service %s en mauvaise sante (healthcheck en echec)" % svc)
        elif etat == "restarting":
            pb["conteneur:" + svc] = ("critique", "Service %s redemarre en boucle" % svc)
        elif etat in ("exited", "dead") and code not in ("0", ""):
            pb["conteneur:" + svc] = ("critique", "Service %s arrete (code %s)" % (svc, code))
    for svc in precedent.get("en_marche", []):
        if svc not in en_marche and "conteneur:" + svc not in pb:
            pb["conteneur:" + svc] = ("alerte", "Service %s ne tourne plus (il tournait au controle precedent)" % svc)
    # Un moteur de chat qui tourne rend l'arret de l'autre normal (bascule volontaire SGLang <-> Basalt).
    moteur = next((m for m in MOTEURS_CHAT if m in en_marche), None)
    if moteur:
        for autre in MOTEURS_CHAT:
            if autre != moteur:
                pb.pop("conteneur:" + autre, None)
    # 1bis. Sante APPLICATIVE des services (les /health HTTP que le healthcheck Docker ne couvre pas).
    # Complement de la regle des conteneurs : un service peut etre « running/healthy » au sens Docker
    # mais ne plus repondre sur son endpoint applicatif. Liste derivee de SERVICES_PAR_DEFAUT de
    # openwebui-tools/stack_health.py (source de verite des endpoints), avec les EXCLUSIONS deliberees :
    # comfyui (règle propre plus bas), portainer et kokoro (non alertes ici). CLE = nom de service Docker
    # reel (attendu par container_ip), pas le nom d'affichage : d'ou langfuse-web / docling-serve / open-webui.
    SERVICES_SANTE = {
        "open-webui":   ("http://%s:8080/health", "critique"),
        "litellm":      ("http://%s:4000/health/liveliness", "critique"),
        "qdrant":       ("http://%s:6333/healthz", "critique"),
        "s3":           ("http://%s:9000/health", "critique"),
        "clickhouse":   ("http://%s:8123/ping", "critique"),
        "ollama":       ("http://%s:11434/api/tags", "alerte"),
        "llama-server": ("http://%s:8080/health", "alerte"),
        "bge-embed":    ("http://%s:8080/health", "alerte"),
        "bge-rerank":   ("http://%s:8080/health", "alerte"),
        "n8n":          ("http://%s:5678/healthz", "alerte"),
        "langfuse-web": ("http://%s:3000/api/public/health", "alerte"),
        "searxng":      ("http://%s:8080/healthz", "alerte"),
        "docling-serve": ("http://%s:5001/health", "alerte"),
        "whisper":      ("http://%s:8000/health", "alerte"),
        "stt":          ("http://%s:8000/health", "alerte"),
        "tts":          ("http://%s:8000/health", "alerte"),
    }
    def _sonde(nom, modele, niveau):
        """-> (nom, probleme ou None, vivant, ms) ; None si le service n'existe pas dans ce projet."""
        ip = cwt.container_ip(nom)
        if not ip:
            return None  # service absent de CE projet : deja couvert par la regle conteneurs
        t0 = time.monotonic()
        ms = lambda: int((time.monotonic() - t0) * 1000)  # noqa: E731
        try:
            code = urllib.request.urlopen(modele % ip, timeout=3).getcode()
            if code >= 500:
                return (nom, (niveau, "Service %s : /health repond HTTP %s (degrade)" % (nom, code)), False, ms())
        except urllib.error.HTTPError as e:
            if e.code < 500:  # 4xx = service VIVANT qui refuse l'endpoint (auth/deplace) : alerte, pas panne
                return (nom, ("alerte", "Service %s vivant mais endpoint de sante refuse (HTTP %s)" % (nom, e.code)), True, ms())
            return (nom, (niveau, "Service %s : /health repond HTTP %s (degrade)" % (nom, e.code)), False, ms())
        except Exception as e:
            return (nom, (niveau, "Service %s injoignable sur son endpoint de sante (%s)" % (nom, type(e).__name__)), False, None)
        return (nom, None, True, ms())
    # Sondage concurrent + timeout court : le pire cas reste ~3-4 s (sinon 16 x timeout en serie = ~1 min,
    # risque de chevauchement des passages cron de 5 min et d'ecriture concurrente de etat.json).
    # mesures = ce que l'historique garde : {service: [vivant 1/0, latence ms ou None]}, disques, modele de chat.
    mesures = {"services": {svc: [1, None] for svc in en_marche}, "disque": {}, "modele_ms": None}
    with ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(lambda n: _sonde(n, *SERVICES_SANTE[n]), list(SERVICES_SANTE)):
            if res:
                nom, probleme, vivant, ms = res
                mesures["services"][nom] = [1 if vivant else 0, ms]
                if probleme:
                    pb["sante:" + nom] = probleme
    # 2. GPU
    g = sh("nvidia-smi", "--query-gpu=temperature.gpu,memory.used,memory.total,power.draw", "--format=csv,noheader,nounits")
    gpu = {}
    if g.returncode != 0:
        msg = (g.stdout + g.stderr).strip()[:200]
        pb["gpu"] = ("critique", "Carte graphique injoignable (nvidia-smi : %s). Pilote mis a jour sans redemarrage ?" % msg)
    else:
        try:
            t, used, total, watts = [float(x) for x in g.stdout.strip().split(",")[:4]]
        except ValueError:
            # « [N/A] » ou sortie tronquee : ne pas faire planter toute la surveillance pour une valeur illisible
            pb["gpu:lecture"] = ("alerte", "Lecture de nvidia-smi illisible : %r" % g.stdout.strip()[:120])
        else:
            gpu = {"temperature": t, "vram_mo": used, "vram_total_mo": total, "watts": watts}
            if t >= TEMP_MAX:
                pb["gpu:temperature"] = ("alerte", "Carte graphique a %d C (seuil %d C)" % (t, TEMP_MAX))
    # 2b. SGLang a court de memoire GPU : le moteur reessaie ses allocations (« CUDACachingAllocator ... OOM ») et
    # chaque reponse ralentit (82 s au lieu de 5 s le 2026-12-07). Cause : de tres longues conversations gonflent les
    # tampons que PyTorch ne rend jamais ; seul un redemarrage libere la carte.
    if "sglang" in en_marche:
        lg = sh("docker", "compose", "logs", "--since", "6m", "--no-log-prefix", "sglang", timeout=30)
        n = (lg.stdout + lg.stderr).count("CUDACachingAllocator")
        if n >= 3:
            pb["gpu:sglang-memoire"] = ("alerte", "SGLang manque de memoire GPU (%d alertes d'allocation en 6 min) : les reponses ralentissent. "
                                                  "Le redemarrer : docker compose restart sglang (3-4 min). Contexte plafonne par VLLM_MAX_MODEL_LEN." % n)
    # 3. Disques
    for nom, chemin in (("racine", "/"), ("sauvegardes", os.path.expanduser(env.get("SAUVEGARDES_DIR") or "~/sauvegardes-ustack"))):
        if os.path.isdir(chemin):
            u = shutil.disk_usage(chemin)
            libre = 100 * u.free / u.total
            mesures["disque"][nom] = round(100 - libre, 1)
            if libre < DISQUE_MIN_POURCENT:
                pb["disque:" + nom] = ("alerte", "Disque %s presque plein : %.0f %% libre (%d Go)" % (nom, libre, u.free // 2**30))
    # 4. Modele de chat : un vrai appel d'un jeton (detecte SGLang bloque, pas seulement arrete)
    ip = cwt.container_ip("litellm")
    if ip and moteur:
        cle = env.get("LITELLM_INSTANCE_KEY") or env.get("LITELLM_MASTER_KEY", "")
        req = urllib.request.Request("http://%s:4000/v1/chat/completions" % ip, method="POST",
                                     data=json.dumps({"model": "chat", "max_tokens": 1,
                                                      "messages": [{"role": "user", "content": "ok"}]}).encode(),
                                     headers={"Authorization": "Bearer " + cle, "Content-Type": "application/json"})
        t0 = time.time()
        try:
            urllib.request.urlopen(req, timeout=90).read()
            mesures["modele_ms"] = int((time.time() - t0) * 1000)
            if time.time() - t0 > 60:
                pb["modele"] = ("alerte", "Le modele de chat repond tres lentement (%.0f s pour un jeton)" % (time.time() - t0))
        except Exception as e:
            pb["modele"] = ("critique", "Le modele de chat ne repond plus (%s). Les utilisateurs recoivent une erreur." % type(e).__name__)
    # (moteur arrete : deja signale par la regle des conteneurs)
    # 5. ComfyUI : faux manque de memoire -> redemarrage automatique (vu le 2026-12-06 apres un reboot)
    if "comfyui" in en_marche:
        logs = sh("docker", "logs", "--since", "6m", "comfyui")
        if FAUX_OOM in (logs.stdout + logs.stderr) and "Currently allocated     : 0 bytes" in (logs.stdout + logs.stderr):
            sh("docker", "restart", "comfyui", timeout=180)
            infos.append(("alerte", "ComfyUI bloque (faux manque de memoire GPU) : redemarre automatiquement. "
                                    "Les images en cours ont echoue, les suivantes fonctionnent."))
    # 6. Sauvegarde : seulement si la tache est installee
    cron = sh("crontab", "-l").stdout
    if "# ustack-sauvegarde" in cron:
        racine = os.path.join(os.path.expanduser(env.get("SAUVEGARDES_DIR") or "~/sauvegardes-ustack"), "quotidiennes")
        bonnes = [d for d in (os.listdir(racine) if os.path.isdir(racine) else [])
                  if not os.path.exists(os.path.join(racine, d, "ECHEC"))]
        recente = max((os.path.getmtime(os.path.join(racine, d)) for d in bonnes), default=0)
        if time.time() - recente > 26 * 3600:
            pb["sauvegarde"] = ("alerte", "Aucune sauvegarde reussie depuis plus de 26 h")
    # 7a. Audit de nuit en cours (scripts/audit-nocturne.py) : Basalt change de modele (Qwen4 -> Flash-Next) puis revient ;
    # le conteneur redemarre deux fois, VOLONTAIREMENT. Le drapeau expire apres 8 h (audit plante sans nettoyer : l'alerte revient).
    drapeau = os.path.join(ROOT, "data", "audit-nocturne", "en-cours")
    if os.path.exists(drapeau) and time.time() - os.path.getmtime(drapeau) < 8 * 3600:
        for cle in ("conteneur:basalt", "modele"):
            pb.pop(cle, None)
    # 7. Le garde des taches cron (scripts/garde-crons.py) tourne-t-il ? Il surveille toutes les autres taches,
    # y compris celle-ci : on se surveille mutuellement.
    if "# ustack-garde-crons" in cron:
        try:
            fin = json.load(open(os.path.join(DOSSIER, "crons", "garde-crons.json")))["fin"]
            if time.time() - fin > 40 * 60:
                pb["garde-crons"] = ("alerte", "Le garde des taches cron n'a pas tourne depuis %d min" % ((time.time() - fin) // 60))
        except (OSError, ValueError, KeyError):
            pass  # pas encore execute depuis l'enveloppe
    # Conteneurs en panne = services « hors » dans l'historique (apres les exclusions volontaires : bascule de
    # moteur, audit de nuit), pour que l'uptime ne compte pas une bascule volontaire comme une panne.
    for cle in pb:
        if cle.startswith("conteneur:"):
            mesures["services"][cle.split(":", 1)[1]] = [0, None]
    return pb, infos, en_marche, gpu, mesures


def historiser(pb, gpu, mesures, maintenant=None):
    """Ajoute une ligne a historique.jsonl ; purge au-dela de HISTORIQUE_JOURS. Ne fait jamais echouer la surveillance.

    Verrou exclusif (flock) : deux passages cron qui se chevauchent ecrivent l'un apres l'autre ; la purge
    reecrit dans un fichier temporaire puis le remplace (os.replace, atomique) : un lecteur ne voit jamais
    un fichier a moitie ecrit."""
    t = int(maintenant or time.time())
    ligne = {"t": t, "date": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)),
             "services": mesures.get("services", {}), "modele_ms": mesures.get("modele_ms"),
             "disque": mesures.get("disque", {}), "gpu": gpu or {}, "problemes": sorted(pb)}
    try:
        os.makedirs(DOSSIER, exist_ok=True)
        with open(VERROU, "a") as verrou:
            fcntl.flock(verrou, fcntl.LOCK_EX)
            with open(HISTORIQUE, "a", encoding="utf-8") as f:
                f.write(json.dumps(ligne, ensure_ascii=False, separators=(",", ":")) + "\n")
            with open(HISTORIQUE, encoding="utf-8") as f:
                premiere = f.readline()
            try:
                vieille = json.loads(premiere).get("t", t)
            except ValueError:
                vieille = 0  # premiere ligne illisible : purger pour assainir
            if t - vieille > (HISTORIQUE_JOURS + 1) * 86400:
                limite = t - HISTORIQUE_JOURS * 86400
                garde = []
                with open(HISTORIQUE, encoding="utf-8") as f:
                    for l in f:
                        try:
                            if json.loads(l).get("t", 0) >= limite:
                                garde.append(l)
                        except ValueError:
                            continue  # ligne tronquee (disque plein, coupure) : ecartee
                tmp = HISTORIQUE + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.writelines(garde)
                os.replace(tmp, HISTORIQUE)
    except OSError as e:
        print("historique non ecrit : %s" % e, file=sys.stderr)


def envoyer(env, alertes):
    """alertes : [(niveau, message)] -> n8n ; journal local si n8n ne repond pas."""
    if not alertes:
        return
    os.makedirs(DOSSIER, exist_ok=True)
    instance = env.get("INSTANCE_NOM") or "principale"
    texte = "\n".join({"critique": "🔴 ", "alerte": "🟠 ", "retabli": "✅ ", "info": "ℹ️ "}.get(n, "") + m for n, m in alertes)
    corps = {"instance": instance, "texte": "Stack « %s »\n%s" % (instance, texte),
             "alertes": [{"niveau": n, "message": m} for n, m in alertes], "date": time.strftime("%Y-%m-%d %H:%M:%S"),
             "t": int(time.time())}  # t (epoch) : lu par l'outil de supervision, dont le fuseau peut differer de l'hote
    ok = False
    ip = cwt.container_ip("n8n")
    if ip:
        req = urllib.request.Request("http://%s:5678/webhook/ustack-alertes" % ip, method="POST",
                                     data=json.dumps(corps).encode(), headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=20).read()
            ok = True
        except Exception as e:
            corps["n8n"] = "non envoye : %s" % e
    # canal « admin » d'Open WebUI (./stack canal-admin) : en plus de Telegram, jamais a la place
    chemin = env.get("CANAL_ADMIN_WEBHOOK")
    oi = cwt.container_ip("open-webui") if chemin else None
    if oi:
        try:
            urllib.request.urlopen(urllib.request.Request(
                "http://%s:8080%s" % (oi, chemin), method="POST", data=json.dumps({"content": corps["texte"]}).encode(),
                headers={"Content-Type": "application/json"}), timeout=20).read()
        except Exception as e:
            corps["canal"] = "non envoye : %s" % e
    with open(JOURNAL, "a", encoding="utf-8") as f:
        f.write(json.dumps(corps, ensure_ascii=False) + "\n")
    print(("envoye a n8n" if ok else "n8n indisponible, journal local") + " :\n" + texte)


def main():
    env = cwt.read_env()
    if "--cron" in sys.argv:
        ligne = "*/5 * * * * cd %s && python3 scripts/surveillance.py >> %s/surveillance.log 2>&1 # ustack-surveillance" % (ROOT, os.path.expanduser("~"))
        cron = sh("crontab", "-l").stdout
        nouveau = "".join(l + "\n" for l in cron.splitlines() if "# ustack-surveillance" not in l) + ligne + "\n"
        subprocess.run(["crontab", "-"], input=nouveau, text=True, check=True)
        print("Tache installee : " + ligne)
        return 0
    if "--test" in sys.argv:
        envoyer(env, [("info", "Alerte de test : la chaine surveillance -> n8n -> Telegram fonctionne.")])
        return 0
    try:
        precedent = json.load(open(ETAT)) if os.path.exists(ETAT) else {}
    except ValueError:
        precedent = {}  # etat.json illisible (ecriture interrompue) : repartir de zero plutot que ne plus rien surveiller
    pb, infos, en_marche, gpu, mesures = controles(env, precedent)
    if "--etat" in sys.argv:
        print(json.dumps({"problemes": pb, "gpu": gpu, "services": len(en_marche)}, indent=1, ensure_ascii=False))
        return 0
    anciens = precedent.get("problemes", {})
    alertes = [tuple(v) for k, v in pb.items() if k not in anciens] + infos
    alertes += [("retabli", "Retabli : " + v[1]) for k, v in anciens.items() if k not in pb]
    envoyer(env, alertes)
    os.makedirs(DOSSIER, exist_ok=True)
    # fichier temporaire + os.replace : un lecteur (outil Open WebUI, veille) ne lit jamais un etat a moitie ecrit
    with open(ETAT + ".tmp", "w") as f:
        json.dump({"date": time.strftime("%Y-%m-%d %H:%M:%S"), "t": int(time.time()), "problemes": pb, "en_marche": en_marche, "gpu": gpu},
                  f, indent=1, ensure_ascii=False)
    os.replace(ETAT + ".tmp", ETAT)
    historiser(pb, gpu, mesures)
    if not alertes:
        print("%s : RAS (%d services, %d probleme(s) en cours)" % (time.strftime("%H:%M"), len(en_marche), len(pb)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
