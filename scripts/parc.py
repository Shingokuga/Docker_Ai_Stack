#!/usr/bin/env python3
"""parc.py — tableau de bord du parc : mes clients hebergés et les installations locales chez les clients.

    ./stack parc                         etat de toutes les installations (version, services, utilisateurs, derniere vue)
    ./stack parc ajouter <nom> --ssh utilisateur@hote [--chemin ~/Docker_stack_universelle]
                                          declare une installation locale (cle de battement de coeur generee)
    ./stack parc deployer <nom>          en SSH : ecrit PARC_URL/PARC_NOM/PARC_CLE dans le .env du client et pose le cron
    ./stack parc maj <nom>... | --tous   en SSH : ./stack upgrade chez le client (retour arriere automatique en cas d'echec)
    ./stack parc maj --verifier          en SSH : ./stack upgrade --check (rien n'est modifie)
    ./stack parc ping [--hotes]          envoie le battement de coeur (cron : --cron) ; --hotes = aussi mes clients heberges
    ./stack parc workflow                cree/met a jour le workflow n8n « Parc des installations »
    ./stack parc enregistrer             copie l'etat dans Postgres (bi.parc_*) pour le tableau Metabase « Parc des clients »
                                          (fait aussi par ping --hotes, donc toutes les 5 minutes sur mon serveur)

Principe : chaque installation envoie toutes les 5 minutes un battement de coeur (nom, version, services en panne,
utilisateurs actifs sur 30 jours, disque) au webhook n8n public /webhook/ustack-parc, avec SA cle. AUCUN secret et
AUCUN contenu de conversation ne part. n8n garde le dernier etat, alerte (webhook « ustack-alertes », Telegram et
canal admin) : silence de plus de 15 min, service en panne, 40 puis 50 utilisateurs actifs (licence Open WebUI :
au-dela de 50, il faut vider WEBUI_NAME ou prendre la licence entreprise). Les mises a jour se font en SSH, depuis chez moi.
Exposer sur Internet UNIQUEMENT /webhook/ustack-parc (voir caddy/Caddyfile, bloc parc.{$BASE_DOMAIN}) ; l'etat
(webhook ustack-parc-etat, cle PARC_ADMIN) n'est lu que par ce script, en local.
"""
import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FICHIER = os.path.join(ROOT, "data", "parc.json")
CLIENTS = os.path.join(ROOT, "data", "clients.json")
ENV = os.path.join(ROOT, ".env")
NOM_WORKFLOW = "Parc des installations"
SILENCE_MIN = 15
SEUILS = (40, 50)


def lire_env(chemin=ENV):
    env = {}
    try:
        with open(chemin, encoding="utf-8") as f:
            for l in f:
                l = l.strip()
                if l and not l.startswith("#") and "=" in l:
                    k, v = l.split("=", 1)
                    env[k] = v.strip().strip("'\"")
    except OSError:
        pass
    return env


def ajouter_env(cle, valeur):
    with open(ENV, "a", encoding="utf-8") as f:  # meme fichier, droits conserves
        f.write("%s=%s\n" % (cle, valeur))


def lire_json(chemin, defaut):
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defaut


def registre():
    return lire_json(FICHIER, {}).get("installations", {})


def sauver(inst):
    os.makedirs(os.path.dirname(FICHIER), exist_ok=True)
    with open(FICHIER, "w", encoding="utf-8") as f:
        json.dump({"installations": inst}, f, ensure_ascii=False, indent=2)
    os.chmod(FICHIER, 0o600)


def ip_n8n():
    r = subprocess.run(["docker", "compose", "ps", "-q", "n8n"], cwd=ROOT, capture_output=True, text=True)
    cid = r.stdout.strip().splitlines()[0] if r.stdout.strip() else ""
    if not cid:
        return None
    r = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", cid],
                       capture_output=True, text=True)
    ips = r.stdout.split()
    return ips[0] if ips else None


def synchroniser_hebergees():
    """Ajoute au registre mon install et mes clients heberges (une cle chacun) ; True si le registre a change."""
    inst, change = registre(), False
    env = lire_env()
    moi = env.get("INSTANCE_NOM") or "principale"
    voulus = {moi: {"type": "serveur", "chemin": ROOT}}
    for nom, c in lire_json(CLIENTS, {}).items():
        voulus["client-" + nom] = {"type": "heberge", "chemin": c.get("dossier", "")}
    for nom, d in voulus.items():
        if nom not in inst:
            inst[nom] = dict(d, cle=secrets.token_urlsafe(24))
            change = True
        elif inst[nom].get("chemin") != d["chemin"]:
            inst[nom]["chemin"], change = d["chemin"], True
    if change:
        sauver(inst)
    return change


def appel_n8n(methode, chemin, corps=None):
    ip, cle = ip_n8n(), lire_env().get("N8N_API_KEY")
    if not ip or not cle:
        raise RuntimeError("n8n arrete ou N8N_API_KEY absente")
    req = urllib.request.Request("http://%s:5678/api/v1%s" % (ip, chemin), method=methode,
                                 data=json.dumps(corps).encode() if corps is not None else None,
                                 headers={"X-N8N-API-KEY": cle, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:300]


CODE_ENREGISTRER = r"""
const CLES = __CLES__;
const SEUILS = __SEUILS__;
const sd = $getWorkflowStaticData('global'); sd.parc = sd.parc || {};
const b = $input.first().json.body || {};
const nom = String(b.nom || '');
if (!nom || !CLES[nom] || CLES[nom] !== b.cle) return [];
const prev = sd.parc[nom] || {};
const out = [];
const actifs = Number(b.actifs_30j) || 0;
const atteints = SEUILS.filter(s => actifs >= s);
for (const s of atteints) if (!(prev.seuils || []).includes(s)) out.push(actifs + ' utilisateurs actifs sur 30 jours (seuil ' + s + '). Licence Open WebUI : au-dela de 50, vider WEBUI_NAME ou prendre la licence entreprise.');
const ko = Array.isArray(b.services_ko) ? b.services_ko.map(String) : [];
if (ko.length && ko.join() !== (prev.ko || []).join()) out.push('service(s) en panne : ' + ko.join(', '));
if (!ko.length && (prev.ko || []).length) out.push('services retablis');
if (prev.silence) out.push('repond de nouveau');
if (Number(b.disque_pct) >= 90 && !(prev.disque_alerte)) out.push('disque plein a ' + b.disque_pct + ' %');
sd.parc[nom] = { version: String(b.version || ''), services_total: b.services_total, ko, utilisateurs: b.utilisateurs,
  actifs_30j: actifs, disque_pct: b.disque_pct, vu: Date.now(), silence: false, seuils: atteints, disque_alerte: Number(b.disque_pct) >= 90,
  infos: (b.infos && typeof b.infos === 'object' && !Array.isArray(b.infos)) ? b.infos : {} };
return out.map(t => ({ json: { texte: 'Parc « ' + nom + ' » : ' + t } }));
"""

CODE_SILENCES = r"""
const CLES = __CLES__;
const sd = $getWorkflowStaticData('global'); sd.parc = sd.parc || {};
const out = [];
for (const nom of Object.keys(CLES)) {
  const p = sd.parc[nom];
  if (!p || p.silence) continue;
  if (Date.now() - p.vu > __SILENCE__ * 60000) {
    p.silence = true;
    out.push({ json: { texte: 'Parc « ' + nom + ' » : plus de nouvelles depuis plus de __SILENCE__ minutes' } });
  }
}
return out;
"""

CODE_ETAT = r"""
const sd = $getWorkflowStaticData('global'); sd.parc = sd.parc || {};
const h = $input.first().json.headers || {};
if (h['x-parc-admin'] !== __ADMIN__) return [{ json: { erreur: 'refuse' } }];
return [{ json: { parc: sd.parc, maintenant: Date.now() } }];
"""


def corps_workflow(inst, admin):
    cles = json.dumps({n: d["cle"] for n, d in inst.items()})
    sub = lambda c: (c.replace("__CLES__", cles).replace("__SEUILS__", json.dumps(list(SEUILS)))
                     .replace("__SILENCE__", str(SILENCE_MIN)).replace("__ADMIN__", json.dumps(admin)))
    envoi = {"id": "alerte", "name": "Envoyer l'alerte", "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2,
             "position": [760, 100], "onError": "continueRegularOutput",
             "parameters": {"method": "POST", "url": "http://localhost:5678/webhook/ustack-alertes", "sendBody": True,
                            "bodyParameters": {"parameters": [{"name": "texte", "value": "={{ $json.texte }}"}]}}}
    return {
        "name": NOM_WORKFLOW,
        "nodes": [
            {"id": "ping", "name": "Battement de coeur", "type": "n8n-nodes-base.webhook", "typeVersion": 2,
             "position": [0, 0], "webhookId": "ustack-parc",
             "parameters": {"httpMethod": "POST", "path": "ustack-parc", "responseMode": "onReceived", "options": {}}},
            {"id": "enreg", "name": "Enregistrer", "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [380, 0],
             "parameters": {"jsCode": sub(CODE_ENREGISTRER)}},
            {"id": "tic", "name": "Toutes les 5 minutes", "type": "n8n-nodes-base.scheduleTrigger", "typeVersion": 1.2,
             "position": [0, 200], "parameters": {"rule": {"interval": [{"field": "minutes", "minutesInterval": 5}]}}},
            {"id": "silences", "name": "Silences", "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [380, 200],
             "parameters": {"jsCode": sub(CODE_SILENCES)}},
            envoi,
            {"id": "etat", "name": "Etat (lecture locale)", "type": "n8n-nodes-base.webhook", "typeVersion": 2,
             "position": [0, 400], "webhookId": "ustack-parc-etat",
             "parameters": {"httpMethod": "GET", "path": "ustack-parc-etat", "responseMode": "lastNode", "options": {}}},
            {"id": "lire", "name": "Lire l'etat", "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [380, 400],
             "parameters": {"jsCode": sub(CODE_ETAT)}},
        ],
        "connections": {
            "Battement de coeur": {"main": [[{"node": "Enregistrer", "type": "main", "index": 0}]]},
            "Enregistrer": {"main": [[{"node": "Envoyer l'alerte", "type": "main", "index": 0}]]},
            "Toutes les 5 minutes": {"main": [[{"node": "Silences", "type": "main", "index": 0}]]},
            "Silences": {"main": [[{"node": "Envoyer l'alerte", "type": "main", "index": 0}]]},
            "Etat (lecture locale)": {"main": [[{"node": "Lire l'etat", "type": "main", "index": 0}]]},
        },
        "settings": {"executionOrder": "v1"},
    }


def admin_cle():
    env = lire_env()
    if not env.get("PARC_ADMIN"):
        cle = secrets.token_urlsafe(24)
        ajouter_env("PARC_ADMIN", cle)
        return cle
    return env["PARC_ADMIN"]


def workflow(_a=None):
    synchroniser_hebergees()
    inst, admin = registre(), admin_cle()
    corps = corps_workflow(inst, admin)
    st, lst = appel_n8n("GET", "/workflows?limit=250")
    existant = next((w for w in (lst.get("data") if isinstance(lst, dict) else []) if w["name"] == NOM_WORKFLOW), None)
    if existant:
        # les donnees accumulees (static data) sont conservees par n8n lors d'une mise a jour du workflow
        st, rep = appel_n8n("PUT", "/workflows/" + existant["id"], corps)
        wid = existant["id"]
    else:
        st, rep = appel_n8n("POST", "/workflows", corps)
        wid = rep.get("id") if isinstance(rep, dict) else None
    if st not in (200, 201):
        print("❌ ecriture du workflow refusee : %s %s" % (st, rep), file=sys.stderr)
        return 1
    st, rep = appel_n8n("POST", "/workflows/%s/activate" % wid)
    print("✅ workflow « %s » %s et %s" % (NOM_WORKFLOW, "mis a jour" if existant else "cree",
                                          "actif" if st == 200 else "NON active (%s %s)" % (st, rep)))
    return 0


def etat_distant():
    ip = ip_n8n()
    if not ip:
        return None
    req = urllib.request.Request("http://%s:5678/webhook/ustack-parc-etat" % ip,
                                 headers={"X-Parc-Admin": lire_env().get("PARC_ADMIN", "")})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            rep = json.loads(r.read() or b"null")
        if isinstance(rep, list):
            rep = rep[0] if rep else {}
        return rep if "parc" in rep else None
    except (urllib.error.URLError, OSError, ValueError):
        return None


def depuis(ms, maintenant):
    s = max(0, int((maintenant - ms) / 1000))
    return "%d s" % s if s < 90 else "%d min" % (s // 60) if s < 7200 else "%d h" % (s // 3600) if s < 172800 else "%d j" % (s // 86400)


def tableau(_a=None):
    synchroniser_hebergees()
    inst = registre()
    reponse = etat_distant()
    etat = (reponse or {}).get("parc", {})
    maintenant = (reponse or {}).get("maintenant", time.time() * 1000)
    if reponse is None:
        print("⚠️  etat des battements indisponible (workflow absent ou n8n arrete) : ./stack parc workflow\n")
    print("%-22s %-9s %-9s %-12s %-14s %-8s %s" % ("INSTALLATION", "TYPE", "VERSION", "UTILISATEURS", "VUE IL Y A", "DISQUE", "ETAT"))
    for nom, d in sorted(inst.items()):
        e = etat.get(nom)
        if not e:
            print("%-22s %-9s %-9s %-12s %-14s %-8s %s" % (nom, d["type"], "?", "?", "jamais", "?", "⚪ aucun battement"))
            continue
        vu = maintenant - e["vu"]
        etat_txt = "🔴 silence" if e.get("silence") or vu > SILENCE_MIN * 60000 else \
            ("🟠 " + ", ".join(e.get("ko", []))) if e.get("ko") else "🟢 ok"
        act = e.get("actifs_30j", "?")
        flag = " ⚠️ proche de 50" if isinstance(act, int) and act >= SEUILS[0] else ""
        print("%-22s %-9s %-9s %-12s %-14s %-8s %s%s" % (nom, d["type"], e.get("version", "?"), "%s actifs" % act,
                                                         depuis(e["vu"], maintenant), "%s %%" % e.get("disque_pct", "?"), etat_txt, flag))
    return 0


# ---------------------------------------------------------------- collecte et envoi

def collecter(dossier):
    def sh(*cmd, **kw):
        return subprocess.run(cmd, cwd=dossier, capture_output=True, text=True, timeout=60, **kw)
    donnees = {"version": sh("git", "rev-parse", "--short", "HEAD").stdout.strip() or "?"}
    ko, total = [], 0
    r = sh("docker", "compose", "ps", "-a", "--format", "json")
    for l in r.stdout.splitlines():
        try:
            c = json.loads(l)
        except ValueError:
            continue
        total += 1
        if c.get("State") == "exited" and c.get("ExitCode") == 0:
            continue  # tache terminee normalement
        if c.get("State") != "running" or c.get("Health") == "unhealthy":
            ko.append(c.get("Service", "?"))
    donnees.update(services_total=total, services_ko=sorted(set(ko)))
    db = "openwebui"  # base reellement utilisee par open-webui (une maj peut en creer une nouvelle, ex. v0.14)
    cid = sh("docker", "compose", "ps", "-q", "open-webui").stdout.split()
    if cid:
        m = re.search(r"DATABASE_URL=\S*?/([A-Za-z0-9_-]+)(?:\?|\s|$)",
                      sh("docker", "inspect", "-f", "{{range .Config.Env}}{{println .}}{{end}}", cid[0]).stdout)
        if m:
            db = m.group(1)
    r = sh("docker", "compose", "exec", "-T", "postgres", "sh", "-c",
           ('psql -U "$POSTGRES_USER" -d %s -tAc "select count(*), count(*) filter (where last_active_at > '
            "extract(epoch from now() - interval '30 days')) from \\\"user\\\"\"" % db))
    try:
        a, b = r.stdout.strip().split("|")
        donnees.update(utilisateurs=int(a), actifs_30j=int(b))
    except ValueError:
        donnees.update(utilisateurs=None, actifs_30j=None)
    u = shutil.disk_usage(dossier)
    donnees["disque_pct"] = round(100 * u.used / u.total)
    donnees["infos"] = infos_installation(dossier, sh)
    return donnees


def infos_installation(dossier, sh):
    """Details pour le tableau de bord du parc : versions, GPU, derniere sauvegarde, derniere mise a jour.
    Rien de secret, aucun contenu : des versions, des nombres et des dates."""
    infos = {}
    r = sh("git", "rev-parse", "--abbrev-ref", "HEAD")
    infos["branche"] = r.stdout.strip() or None
    env = lire_env(os.path.join(dossier, "versions.env"))
    img = env.get("IMG_OPENWEBUI", "")
    infos["open_webui"] = img.split(":", 1)[1].split("@")[0] if ":" in img else None
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,temperature.gpu,utilization.gpu",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20)
        gpus = []
        for l in r.stdout.strip().splitlines():
            n, mu, mt, te, ut = [x.strip() for x in l.split(",")]
            gpus.append({"nom": n, "vram_pct": round(100 * float(mu) / float(mt)) if float(mt) else None,
                         "temp": int(float(te)), "util_pct": int(float(ut))})
        infos["gpu"] = gpus or None
    except (OSError, ValueError, subprocess.SubprocessError):
        infos["gpu"] = None
    env_l = lire_env(os.path.join(dossier, ".env"))
    sauv = os.path.expanduser(env_l.get("SAUVEGARDES_DIR") or "~/sauvegardes-ustack")
    try:
        quot = os.path.join(sauv, "quotidiennes")
        noms = sorted(d for d in os.listdir(quot) if os.path.isdir(os.path.join(quot, d)))
        infos["derniere_sauvegarde"] = noms[-1] if noms else None
    except OSError:
        infos["derniere_sauvegarde"] = None
    try:
        with open(os.path.join(dossier, ".derniere-maj.json"), encoding="utf-8") as f:
            m = json.load(f)
        infos["derniere_maj"] = {k: m.get(k) for k in ("date", "resultat", "de", "vers")}
    except (OSError, ValueError):
        infos["derniere_maj"] = None
    return infos


def envoyer(url, nom, cle, donnees):
    corps = dict(donnees, nom=nom, cle=cle)
    req = urllib.request.Request(url, method="POST", data=json.dumps(corps).encode(),
                                 headers={"Content-Type": "application/json",
                                          # Cloudflare refuse (erreur 1010) le « Python-urllib » par defaut
                                          "User-Agent": "ustack-parc/1"})
    try:
        urllib.request.urlopen(req, timeout=20).read()
        return True
    except (urllib.error.URLError, OSError) as e:
        print("❌ %s : envoi impossible (%s)" % (nom, e), file=sys.stderr)
        return False


def ping(a):
    env = lire_env()
    if a.cron:
        ligne = "*/5 * * * * cd %s && python3 scripts/parc.py ping%s >> %s/parc.log 2>&1 # ustack-parc" % (
            ROOT, " --hotes" if a.hotes else "", os.path.expanduser("~"))
        cron = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
        nouveau = "".join(l + "\n" for l in cron.splitlines() if "# ustack-parc" not in l) + ligne + "\n"
        subprocess.run(["crontab", "-"], input=nouveau, text=True)
        print("✅ cron pose (toutes les 5 minutes)")
        return 0
    ok = True
    if a.hotes:  # mon serveur et mes clients heberges : envoi direct au n8n local
        if synchroniser_hebergees():
            workflow()
        ip = ip_n8n()
        if not ip:
            print("❌ n8n arrete", file=sys.stderr)
            return 1
        url = "http://%s:5678/webhook/ustack-parc" % ip
        for nom, d in registre().items():
            if d["type"] in ("serveur", "heberge") and os.path.isdir(d.get("chemin", "")):
                ok &= envoyer(url, nom, d["cle"], collecter(d["chemin"]))
        time.sleep(2)  # laisser n8n enregistrer les battements
        ok &= enregistrer() == 0  # tableau de bord « Parc des clients » (Metabase)
    elif env.get("PARC_URL") and env.get("PARC_CLE") and env.get("PARC_NOM"):
        ok = envoyer(env["PARC_URL"], env["PARC_NOM"], env["PARC_CLE"], collecter(ROOT))
    else:
        print("PARC_URL, PARC_NOM et PARC_CLE absents du .env : rien a envoyer (./stack parc deployer <nom> depuis chez moi).")
    return 0 if ok else 1


# ---------------------------------------------------------------- installations locales (SSH)

def ssh(d, commande, **kw):
    return subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", d["ssh"], commande],
                          capture_output=True, text=True, **kw)


def ajouter(a):
    inst = registre()
    if a.nom in inst:
        print("❌ « %s » existe deja." % a.nom, file=sys.stderr)
        return 1
    inst[a.nom] = {"type": "local", "ssh": a.ssh, "chemin": a.chemin, "cle": secrets.token_urlsafe(24)}
    sauver(inst)
    print("✅ installation « %s » declaree." % a.nom)
    if workflow() != 0:
        return 1
    print("Etape suivante : ./stack parc deployer %s   (necessite l'acces SSH par cle et le code a jour chez le client)" % a.nom)
    return 0


def url_publique():
    """Adresse ou les installations des clients envoient leur battement de coeur : PARC_URL_PUBLIQUE, sinon
    parc.<domaine public> deduit de WEBUI_URL_PUBLIC (chat-ai.exemple.fr -> parc.exemple.fr), sinon parc.<BASE_DOMAIN>
    si ce n'est pas un domaine local. Jamais parc.local : un client ne peut pas le joindre."""
    env = lire_env()
    if env.get("PARC_URL_PUBLIQUE"):
        return env["PARC_URL_PUBLIQUE"]
    hote = urllib.parse.urlparse(env.get("WEBUI_URL_PUBLIC", "")).hostname or ""
    domaine = hote.split(".", 1)[1] if hote.count(".") >= 2 else ""
    if not domaine and env.get("BASE_DOMAIN", "local") not in ("local", "localhost", ""):
        domaine = env["BASE_DOMAIN"]
    return "https://parc.%s/webhook/ustack-parc" % domaine if domaine else None


def deployer(a):
    d = registre().get(a.nom)
    if not d or d["type"] != "local":
        print("❌ installation locale inconnue : %s" % a.nom, file=sys.stderr)
        return 1
    url = url_publique()
    if not url:
        print("❌ adresse publique du parc inconnue : mettre PARC_URL_PUBLIQUE dans le .env "
              "(ex. https://parc.consulting-ai.eu/webhook/ustack-parc)", file=sys.stderr)
        return 1
    ch = d["chemin"]
    script = (
        'cd %(ch)s || exit 3; for kv in "PARC_URL=%(url)s" "PARC_NOM=%(nom)s" "PARC_CLE=%(cle)s"; do k=${kv%%%%=*}; '
        'if grep -q "^$k=" .env; then sed -i "s|^$k=.*|$kv|" .env; else echo "$kv" >> .env; fi; done; '
        '(crontab -l 2>/dev/null | grep -v "# ustack-parc"; echo "*/5 * * * * cd %(ch)s && python3 scripts/parc.py ping >> $HOME/parc.log 2>&1 # ustack-parc") | crontab -; '
        'python3 scripts/parc.py ping' % {"ch": ch, "url": url, "nom": a.nom, "cle": d["cle"]})
    r = ssh(d, script)
    print((r.stdout + r.stderr).strip()[-600:])
    print("✅ battement de coeur en place chez %s" % a.nom if r.returncode == 0 else "❌ echec (code %d) : le code du client est-il a jour ?" % r.returncode)
    return r.returncode


def maj(a):
    inst = registre()
    noms = sorted(n for n, d in inst.items() if d["type"] == "local") if a.tous else a.noms
    if not noms:
        print("Preciser des installations locales, ou --tous.", file=sys.stderr)
        return 1
    code = 0
    for nom in noms:
        d = inst.get(nom)
        if not d or d["type"] != "local":
            print("❌ %s : pas une installation locale (clients heberges : ./stack client maj)" % nom, file=sys.stderr)
            code = 1
            continue
        print("→ %s%s" % (nom, " (verification seulement)" if a.verifier else ""))
        if a.verifier:
            r = ssh(d, "cd %s && ./stack upgrade --check" % d["chemin"], timeout=600)
            print("\n".join("   " + l for l in (r.stdout + r.stderr).strip().splitlines()[-12:]))
            code |= r.returncode != 0
            continue
        # 1. instantane des donnees chez le client, avec le script de MA version (envoye par SSH) : la protection
        #    ne depend pas de la version installee chez lui (un ancien ./stack upgrade ne sait pas restaurer les bases)
        with open(os.path.join(ROOT, "scripts", "instantane-maj.sh"), encoding="utf-8") as f:
            script = f.read()
        r = ssh(d, "cd %s && bash -s -- creer" % d["chemin"], input=script, timeout=1800)
        instantane = next((l.split("=", 1)[1] for l in r.stdout.splitlines() if l.startswith("INSTANTANE=")), None)
        if r.returncode != 0 or not instantane:
            print("❌ %s : instantane des donnees impossible, mise a jour NON lancee\n%s" % (nom, (r.stdout + r.stderr)[-600:]))
            code = 1
            break
        print("   💾 instantane : %s" % instantane)
        # 1b. dossiers de donnees des services plus recents que l'installation (stt, tts : utilisateur 1000). L'ancien
        #     ./stack du client ne les prepare pas : Docker les creerait en root et ces services planteraient.
        prep = ('cd %s && D=$(grep -E "^DATA_DIR=" .env | tail -1 | cut -d= -f2-); D=${D:-./data}; '
                'I=$(grep -E "^IMG_POSTGRES=" versions.env | cut -d= -f2-); A=$(cd "$D" && pwd) || exit 0; '
                'for d in stt tts; do [ "$(stat -c %%u "$A/$d" 2>/dev/null)" = 1000 ] || '
                'docker run --rm --user 0 --entrypoint sh -v "$A:/data" "$I" -c "mkdir -p /data/$d && chown 1000:1000 /data/$d"; done'
                % d["chemin"])
        ssh(d, prep, timeout=600)
        # 2. mise a jour
        test = "STACK_UPGRADE_ECHEC_TEST=1 " if a.echec_test else ""
        # La mise a jour est conduite par le ./stack de la version CIBLE (extrait de la branche suivie), pas par celui
        # installe chez le client : ainsi un client a une ancienne version beneficie de toutes les protections
        # recentes (instantane + restauration, dossiers de donnees, mode sans GPU), et bash ne relit pas ./stack
        # pendant que git le remplace. Le fichier temporaire est a la racine (le script s'y place) et supprime ensuite.
        pilote = ('cd %(ch)s && up=$(git rev-parse --abbrev-ref --symbolic-full-name "@{u}") && '
                  'git fetch --quiet "${up%%%%/*}" && git show "$up:stack" > .stack-maj.sh && '
                  '%(test)sbash .stack-maj.sh upgrade; rc=$?; rm -f .stack-maj.sh; exit $rc' % {"ch": d["chemin"], "test": test})
        r = ssh(d, pilote, timeout=3600)
        sortie = (r.stdout + r.stderr).strip()
        # le bruit de docker compose (« Container x Started ») noie les messages utiles : on ne garde que ceux-ci
        lignes = [l for l in sortie.splitlines() if not re.match(r"\s*(Container|Network|Volume|Image)\s", l)]
        print("\n".join("   " + l for l in lignes[-(60 if r.returncode else 14):]))
        if r.returncode != 0:
            code = 1
            print("❌ %s : echec (code %d) : code et images remis par le client" % (nom, r.returncode))
            if "donnees remises a l'etat" not in sortie:
                # ancien ./stack upgrade chez le client : il a remis les images, pas les donnees -> on les remet
                print("   ↩️  restauration des donnees depuis l'instantane (depuis chez moi)")
                r2 = ssh(d, "cd %s && bash -s -- restaurer %s" % (d["chemin"], instantane), input=script, timeout=1800)
                print("\n".join("   " + l for l in (r2.stdout + r2.stderr).strip().splitlines()[-8:]))
                if r2.returncode != 0:
                    print("❌ %s : RESTAURATION DES DONNEES EN ECHEC : intervenir (instantane : %s)" % (nom, instantane))
            resultat = "annulee"
        else:
            print("✅ %s" % nom)
            resultat = "reussie"
        # 3. trace + battement de coeur immediat : le tableau « Parc des clients » le montre aussitot
        trace = json.dumps({"date": time.strftime("%Y-%m-%d %H:%M"), "resultat": resultat, "instantane": instantane})
        ssh(d, "cd %s && cat > .derniere-maj.json && (python3 scripts/parc.py ping >/dev/null 2>&1 || true)" % d["chemin"],
            input=trace, timeout=120)
        time.sleep(2)
        enregistrer()
        if r.returncode != 0:
            print("   Les installations suivantes ne sont PAS mises a jour (une a la fois).")
            break
    return code


# ---------------------------------------------------------------- tableau de bord (Metabase, schema bi)

PARC_DDL = """
CREATE SCHEMA IF NOT EXISTS bi;
CREATE TABLE IF NOT EXISTS bi.parc_etat (
    nom text PRIMARY KEY, type text, etat text, version text, branche text, open_webui text,
    services_total int, services_ko text, utilisateurs int, actifs_30j int, disque_pct int,
    gpu text, vram_pct int, gpu_temp int, derniere_sauvegarde text, derniere_maj text,
    vu timestamptz, enregistre_le timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS bi.parc_historique (
    nom text NOT NULL, vu timestamptz NOT NULL, etat text, version text, open_webui text, services_ko text,
    actifs_30j int, disque_pct int, vram_pct int, gpu_temp int, PRIMARY KEY (nom, vu));
COMMENT ON TABLE bi.parc_etat IS 'Dernier etat de chaque installation (./stack parc enregistrer, battements de coeur)';
COMMENT ON TABLE bi.parc_historique IS 'Un battement de coeur par ligne (sans contenu, sans secret)';
DO $$ BEGIN IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'metabase_lecture') THEN
  GRANT USAGE ON SCHEMA bi TO metabase_lecture;
  GRANT SELECT ON bi.parc_etat, bi.parc_historique TO metabase_lecture; END IF; END $$;
"""


def sql_val(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def psql_litellm(sql):
    r = subprocess.run(["docker", "compose", "--env-file", "versions.env", "--env-file", ".env", "exec", "-T", "postgres",
                        "sh", "-c", 'psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d litellm'],
                       cwd=ROOT, input=sql, capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-400:])


def enregistrer(_a=None):
    """Copie l'etat du parc (n8n) dans Postgres (bi.parc_etat + bi.parc_historique) pour Metabase."""
    reponse = etat_distant()
    if reponse is None:
        print("❌ etat des battements indisponible (n8n arrete ou workflow absent : ./stack parc workflow)", file=sys.stderr)
        return 1
    etat, maintenant = reponse.get("parc", {}), reponse.get("maintenant", time.time() * 1000)
    lignes = [PARC_DDL]
    for nom, d in sorted(registre().items()):
        e = etat.get(nom)
        if not e:
            lignes.append("INSERT INTO bi.parc_etat (nom, type, etat) VALUES (%s, %s, 'jamais vu') ON CONFLICT (nom) DO "
                          "UPDATE SET type = EXCLUDED.type, etat = EXCLUDED.etat, enregistre_le = now();"
                          % (sql_val(nom), sql_val(d["type"])))
            continue
        silence = e.get("silence") or maintenant - e["vu"] > SILENCE_MIN * 60000
        ko = ", ".join(e.get("ko") or [])
        etat_txt = "silence" if silence else ("panne" if ko else "ok")
        inf = e.get("infos") or {}
        g = (inf.get("gpu") or [{}])[0] or {}
        m = inf.get("derniere_maj") or {}
        maj = ("%s le %s" % (m.get("resultat"), m.get("date"))) if m.get("resultat") else None
        vu = "to_timestamp(%s)" % (e["vu"] / 1000.0)
        v = {"nom": nom, "type": d["type"], "etat": etat_txt, "version": e.get("version"), "branche": inf.get("branche"),
             "open_webui": inf.get("open_webui"), "services_total": e.get("services_total"), "services_ko": ko or None,
             "utilisateurs": e.get("utilisateurs"), "actifs_30j": e.get("actifs_30j"), "disque_pct": e.get("disque_pct"),
             "gpu": g.get("nom"), "vram_pct": g.get("vram_pct"), "gpu_temp": g.get("temp"),
             "derniere_sauvegarde": inf.get("derniere_sauvegarde"), "derniere_maj": maj}
        cols = list(v) + ["vu"]
        vals = [sql_val(x) for x in v.values()] + [vu]
        lignes.append("INSERT INTO bi.parc_etat (%s) VALUES (%s) ON CONFLICT (nom) DO UPDATE SET %s, enregistre_le = now();"
                      % (", ".join(cols), ", ".join(vals), ", ".join("%s = EXCLUDED.%s" % (c, c) for c in cols if c != "nom")))
        if not silence:
            h = ["nom", "etat", "version", "open_webui", "services_ko", "actifs_30j", "disque_pct", "vram_pct", "gpu_temp"]
            lignes.append("INSERT INTO bi.parc_historique (%s, vu) VALUES (%s, %s) ON CONFLICT DO NOTHING;"
                          % (", ".join(h), ", ".join(sql_val(v[k]) for k in h), vu))
    lignes.append("DELETE FROM bi.parc_etat WHERE nom NOT IN (%s);" % (", ".join(sql_val(n) for n in registre()) or "''"))
    lignes.append("DELETE FROM bi.parc_historique WHERE vu < now() - interval '400 days';")
    try:
        psql_litellm("\n".join(lignes))
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        print("❌ enregistrement dans Postgres impossible : %s" % e, file=sys.stderr)
        return 1
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.set_defaults(f=tableau)
    sp = ap.add_subparsers(dest="cmd")
    sp.add_parser("etat").set_defaults(f=tableau)
    sp.add_parser("workflow").set_defaults(f=workflow)
    p = sp.add_parser("ajouter"); p.add_argument("nom"); p.add_argument("--ssh", required=True)
    p.add_argument("--chemin", default="~/Docker_stack_universelle"); p.set_defaults(f=ajouter)
    p = sp.add_parser("deployer"); p.add_argument("nom"); p.set_defaults(f=deployer)
    p = sp.add_parser("maj"); p.add_argument("noms", nargs="*"); p.add_argument("--tous", action="store_true")
    p.add_argument("--verifier", action="store_true")
    p.add_argument("--echec-test", action="store_true", help="simule un echec apres la mise a jour (VM de test) : verifie le retour arriere complet")
    p.set_defaults(f=maj)
    p = sp.add_parser("ping"); p.add_argument("--hotes", action="store_true"); p.add_argument("--cron", action="store_true")
    p.set_defaults(f=ping)
    sp.add_parser("enregistrer").set_defaults(f=enregistrer)
    a = ap.parse_args()
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
