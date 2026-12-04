#!/usr/bin/env python3
"""rapport-tests.py — Rapport lisible de tous les tests (./stack rapport).

Lit les resultats enregistres dans data/evals/ :
  fonctions-*.json   ./stack test-fonctions   (chaque fonction de chaque outil)
  AAAAMMJJ-*.json    ./stack eval             (comportement des agents)
et ecrit data/evals/index.html : un fichier unique, sans reseau, a ouvrir dans le navigateur.

Contenu : synthese, tableau par outil (le detail de chaque cas se deplie : arguments envoyes, reponse attendue,
reponse recue), couverture des fonctions, evaluations d'agents, historique de toutes les executions.
Regenere automatiquement a la fin de chaque test.

Usage : rapport-tests.py [--ouvrir]
"""
import glob
import html
import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOSSIER = os.path.join(ROOT, "data", "evals")
SORTIE = os.path.join(DOSSIER, "index.html")
e = html.escape


def lire(chemin):
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def date_de(d, chemin):
    for cle in ("date", "debut"):
        try:
            return datetime.fromisoformat(d[cle])
        except (KeyError, ValueError, TypeError):
            pass
    return datetime.fromtimestamp(os.path.getmtime(chemin))


def charger_executions():
    fonctions, agents = [], []
    for chemin in glob.glob(os.path.join(DOSSIER, "*.json")):
        d = lire(chemin)
        if not isinstance(d, dict) or "cas" not in d:
            continue
        d["_fichier"] = os.path.basename(chemin)
        d["_date"] = date_de(d, chemin)
        (fonctions if os.path.basename(chemin).startswith("fonctions-") else agents).append(d)
    fonctions.sort(key=lambda x: x["_date"])
    agents.sort(key=lambda x: x["_date"])
    return fonctions, agents


def statut_cas(c):
    if c.get("statut"):
        return c["statut"]
    return "reussi" if c.get("ok") else "echec"


def env():
    valeurs = {}
    try:
        with open(os.path.join(ROOT, ".env"), encoding="utf-8") as f:
            for l in f:
                l = l.strip()
                if l and not l.startswith("#") and "=" in l:
                    k, v = l.split("=", 1)
                    valeurs[k] = v
    except OSError:
        pass
    return valeurs


def charger_description():
    """Outils du manifeste, fonctions exposees, exclusions : pour la couverture."""
    try:
        spec = importlib.util.spec_from_file_location("test_fonctions", os.path.join(ROOT, "scripts", "test-fonctions.py"))
        tf = importlib.util.module_from_spec(spec)
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        spec.loader.exec_module(tf)
        manifest, tests = tf.charger_manifest(), tf.charger_tests()
        exposees = {t["id"]: {f: s for f, s in tf.fonctions_exposees(t).items() if s["exposee"]} for t in manifest["tools"]}
        return {"outils": {t["id"]: t for t in manifest["tools"]}, "exposees": exposees,
                "ignores": tests.get("ignores", {}), "evals": tf.appelees_par_evals(), "cas": tests.get("cas", [])}
    except Exception:  # le rapport reste utile sans la couverture
        return None


ICONES = {"reussi": "✓", "echec": "✗", "ignore": "–"}


def badge(statut):
    s = {"REUSSI": "reussi", "ECHEC": "echec", "ERREUR": "echec", "IGNORE": "ignore"}.get(statut, statut)
    libelles = {"reussi": "réussi", "echec": "échec", "ignore": "ignoré"}
    return '<span class="b %s">%s %s</span>' % (s, ICONES.get(s, "?"), libelles.get(s, e(str(statut))))


def jolie(v, limite=900):
    t = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=1)
    return t if len(t) <= limite else t[:limite] + " […]"


def temps(s):
    if s is None:
        return "—"
    return "%.1f s" % s if s < 90 else "%d min %02d s" % (s // 60, s % 60)


def carte(titre, valeur, sous="", classe=""):
    return '<div class="carte %s"><div class="v">%s</div><div class="t">%s</div><div class="s">%s</div></div>' % (classe, valeur, e(titre), sous)


def section_fonctions(run, desc):
    cas = run["cas"]
    par_outil = {}
    for c in cas:
        par_outil.setdefault(c["outil"], []).append(c)
    lignes = []
    ordre = sorted(par_outil, key=lambda o: (all(statut_cas(c) != "echec" for c in par_outil[o]), o))
    for oid in ordre:
        liste = par_outil[oid]
        n = {k: sum(1 for c in liste if statut_cas(c) == k) for k in ("reussi", "echec", "ignore")}
        nom = (desc["outils"].get(oid, {}).get("name") if desc else None) or oid
        nfn = len((desc or {}).get("exposees", {}).get(oid, {})) if desc else len({c["fonction"] for c in liste})
        global_statut = "echec" if n["echec"] else ("reussi" if n["reussi"] else "ignore")
        detail = []
        for c in sorted(liste, key=lambda c: (statut_cas(c) != "echec", c["id"])):
            st = statut_cas(c)
            corps = ""
            if st != "reussi" or c.get("resultat"):
                corps += '<dl>'
                if c.get("raison"):
                    corps += "<dt>Raison</dt><dd>%s</dd>" % e(c["raison"])
                if c.get("ecarts"):
                    corps += "<dt>Écarts</dt><dd class='err'>%s</dd>" % e(" ; ".join(c["ecarts"]))
                if c.get("args"):
                    corps += "<dt>Arguments envoyés</dt><dd><pre>%s</pre></dd>" % e(jolie(c["args"], 600))
                if c.get("attendu"):
                    corps += "<dt>Réponse attendue</dt><dd><pre>%s</pre></dd>" % e(jolie(c["attendu"], 700))
                if c.get("resultat"):
                    corps += "<dt>Réponse reçue</dt><dd><pre>%s</pre></dd>" % e(jolie(c["resultat"], 900))
                if c.get("note"):
                    corps += "<dt>Note</dt><dd>%s</dd>" % e(c["note"])
                corps += "</dl>"
            detail.append(
                '<details class="cas %s"%s><summary>%s <code>%s</code> <span class="fn">%s</span><span class="d">%s</span></summary>%s</details>'
                % (st, " open" if st == "echec" else "", badge(st), e(c["id"]), e(c["fonction"]), temps(c.get("duree")), corps))
        lignes.append(
            '<tr class="%s"><td><details%s><summary><b>%s</b> <code>%s</code></summary><div class="liste">%s</div></details></td>'
            '<td class="n">%s</td><td class="n%s">%d</td><td class="n%s">%d</td><td class="n%s">%d</td><td>%s</td></tr>'
            % (global_statut, " open" if n["echec"] else "", e(nom), e(oid), "".join(detail), nfn,
               " ok" if n["reussi"] else " zero", n["reussi"], " ko" if n["echec"] else " zero", n["echec"],
               " sk" if n["ignore"] else " zero", n["ignore"], badge(global_statut)))
    return ('<table class="tab"><thead><tr><th>Outil</th><th class="n">Fonctions</th><th class="n">Réussis</th><th class="n">Échecs</th>'
            '<th class="n">Ignorés</th><th>État</th></tr></thead><tbody>%s</tbody></table>' % "".join(lignes))


def section_couverture(run, desc):
    if not desc:
        return "<p class='vide'>Couverture indisponible (manifest.json ou tests.json illisible).</p>"
    statuts = {}
    for c in (run or {}).get("cas", []):
        cle = (c["outil"], c["fonction"])
        st = statut_cas(c)
        ancien = statuts.get(cle)
        statuts[cle] = "echec" if "echec" in (st, ancien) else ("reussi" if "reussi" in (st, ancien) else "ignore")
    avec_cas = {(c["outil"], c["fonction"]) for c in desc["cas"]}
    total = couverts = 0
    non_couvertes, par_evals, exclues = [], [], []
    for oid, fns in desc["exposees"].items():
        for f in fns:
            total += 1
            if (oid, f) in avec_cas:
                couverts += 1
            elif oid + "." + f in desc["ignores"]:
                couverts += 1; exclues.append((oid, f, desc["ignores"][oid + "." + f]))
            elif f in desc["evals"]:
                couverts += 1; par_evals.append((oid, f))
            else:
                non_couvertes.append((oid, f))
    sortie = '<p><b>%d / %d</b> fonctions exposées à l\'IA ont un test.</p>' % (couverts, total)
    if non_couvertes:
        sortie += '<p class="err">Sans test : %s</p>' % e(", ".join(o + "." + f for o, f in non_couvertes))
    if par_evals:
        sortie += "<h3>Couvertes par l'évaluation des agents</h3><p>%s</p>" % " ".join("<code>%s.%s</code>" % (e(o), e(f)) for o, f in par_evals)
    if exclues:
        sortie += "<h3>Exclusions motivées</h3><ul>%s</ul>" % "".join("<li><code>%s.%s</code> — %s</li>" % (e(o), e(f), e(r)) for o, f, r in exclues)
    return sortie


def section_agents(run, base):
    if not run:
        return "<p class='vide'>Aucune évaluation d'agents enregistrée. Lance <code>./stack eval</code>.</p>"
    lignes = []
    for c in sorted(run["cas"], key=lambda c: (c.get("statut") == "REUSSI", c.get("cas", ""))):
        lien = ""
        if c.get("conversation"):
            lien = '<a href="%s%s">ouvrir</a>' % (e(base), e(c["conversation"])) if base else e(c["conversation"])
        appels = ", ".join(a.get("nom", "?") for a in c.get("appels", []))
        extra = ""
        criteres = c.get("criteres") or []
        if criteres:
            items = "".join('<li class="%s">%s %s%s</li>' % ("ok" if k.get("ok") else "ko", "✓" if k.get("ok") else "✗", e(k.get("critere", "")),
                                                              (" — " + e(k["detail"])) if k.get("detail") else "") for k in criteres)
            extra = "<details%s><summary>%d critère(s)</summary><ul>%s</ul></details>" % (
                " open" if c.get("statut") not in ("REUSSI", "IGNORE") else "", len(criteres), items)
        if c.get("detail"):
            extra += "<div class='err'>%s</div>" % e(c["detail"])
        lignes.append("<tr><td>%s</td><td><code>%s</code></td><td><b>%s</b></td><td class='n'>%s</td><td class='appels'>%s%s</td><td>%s</td></tr>"
                      % (badge(c.get("statut", "?")), e(c.get("agent", "")), e(c.get("cas", "")), temps(c.get("duree_s")),
                         (e(appels) + "<br>") if appels else "", extra or ("—" if not appels else ""), lien))
    return ('<table class="tab"><thead><tr><th>État</th><th>Agent</th><th>Cas</th><th class="n">Durée</th><th>Fonctions appelées</th><th>Conversation</th></tr></thead>'
            "<tbody>%s</tbody></table>" % "".join(lignes))


def historique(fonctions, agents):
    lignes = []
    for r in fonctions:
        n = r.get("reussis", 0) + r.get("echecs", 0)
        lignes.append((r["_date"], "Fonctions", r.get("commit", ""), r.get("reussis", 0), r.get("echecs", 0), r.get("ignores", 0),
                       r.get("duree_s"), r["_fichier"], " (partiel : %s)" % ", ".join(r["outils_choisis"]) if r.get("outils_choisis") else "", n))
    for r in agents:
        lignes.append((r["_date"], "Agents", "", r.get("reussis", 0), r.get("joues", 0) - r.get("reussis", 0), r.get("ignores", 0),
                       sum(c.get("duree_s") or 0 for c in r["cas"]), r["_fichier"], "", r.get("joues", 0)))
    lignes.sort(key=lambda x: x[0], reverse=True)
    corps = []
    for d, genre, commit, ok_, ko, sk, duree, fichier, partiel, n in lignes:
        pct = int(100 * ok_ / n) if n else 0
        corps.append('<tr><td>%s</td><td>%s%s</td><td><code>%s</code></td><td class="n%s">%d</td><td class="n%s">%d</td><td class="n%s">%d</td>'
                     '<td><div class="barre" title="%d %%"><i style="width:%d%%"></i></div></td><td class="n">%s</td><td><a href="%s">%s</a></td></tr>'
                     % (d.strftime("%d/%m/%Y %H:%M"), genre, e(partiel), e(commit), " ok" if ok_ else " zero", ok_, " ko" if ko else " zero", ko,
                        " sk" if sk else " zero", sk, pct, pct, temps(duree), e(fichier), e(fichier)))
    return ('<table class="tab"><thead><tr><th>Date</th><th>Type</th><th>Version</th><th class="n">Réussis</th><th class="n">Échecs</th><th class="n">Ignorés</th>'
            '<th>Taux</th><th class="n">Durée</th><th>Fichier</th></tr></thead><tbody>%s</tbody></table>' % "".join(corps))


CSS = """
:root{--fond:#f6f7f9;--carte:#fff;--texte:#1d2330;--doux:#667085;--bord:#e1e5ec;--ok:#16794a;--okf:#e3f4ea;--ko:#b42318;--kof:#fde8e6;--sk:#8a6a00;--skf:#fdf3d4;--acc:#2f5fd0}
@media(prefers-color-scheme:dark){:root{--fond:#12151b;--carte:#1b2029;--texte:#e6e9ef;--doux:#9aa3b2;--bord:#2b3240;--ok:#5fd39b;--okf:#14382a;--ko:#ff8a80;--kof:#42201d;--sk:#f1c75b;--skf:#3b3216;--acc:#8ab0ff}}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;background:var(--fond);color:var(--texte)}
main{max-width:1180px;margin:0 auto;padding:28px 20px 60px}h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:38px 0 12px}h3{font-size:15px;margin:18px 0 6px}
.sous{color:var(--doux);margin:0 0 22px}code{font:12.5px ui-monospace,monospace;background:var(--fond);padding:1px 5px;border-radius:4px}
a{color:var(--acc)}.cartes{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}
.carte{background:var(--carte);border:1px solid var(--bord);border-radius:10px;padding:14px 16px}.carte .v{font-size:30px;font-weight:700;line-height:1.1}
.carte .t{color:var(--doux);font-size:13px;margin-top:2px}.carte .s{color:var(--doux);font-size:12px}.carte.ko .v{color:var(--ko)}.carte.ok .v{color:var(--ok)}
.tab{width:100%;border-collapse:collapse;background:var(--carte);border:1px solid var(--bord);border-radius:10px;overflow:hidden}
.tab th,.tab td{padding:9px 12px;border-bottom:1px solid var(--bord);text-align:left;vertical-align:top}.tab th{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--doux);background:var(--fond)}
.tab .n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.ok{color:var(--ok)}.ko{color:var(--ko)}.sk{color:var(--sk)}.zero{color:var(--doux);opacity:.55}
.b{display:inline-block;padding:1px 9px;border-radius:99px;font-size:12px;font-weight:600;white-space:nowrap}
.b.reussi{background:var(--okf);color:var(--ok)}.b.echec{background:var(--kof);color:var(--ko)}.b.ignore{background:var(--skf);color:var(--sk)}
summary{cursor:pointer}.liste{margin:8px 0 4px 4px}.cas{border-left:3px solid var(--bord);margin:4px 0;padding:2px 0 2px 10px}.cas.echec{border-color:var(--ko)}.cas.reussi{border-color:var(--ok)}
.cas summary{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}.cas .fn{color:var(--doux);font-size:12.5px}.cas .d{margin-left:auto;color:var(--doux);font-size:12px}
dl{margin:6px 0 8px;font-size:13px}dt{color:var(--doux);font-weight:600;margin-top:6px}dd{margin:2px 0}pre{margin:0;white-space:pre-wrap;word-break:break-word;background:var(--fond);padding:8px 10px;border-radius:6px;font:12px/1.45 ui-monospace,monospace;max-height:240px;overflow:auto}
.err{color:var(--ko)}.vide{color:var(--doux)}.barre{width:90px;height:8px;background:var(--kof);border-radius:99px;overflow:hidden}.barre i{display:block;height:100%;background:var(--ok)}
.appels{font-size:12.5px;color:var(--doux);max-width:420px}ul{margin:6px 0 0 18px;padding:0}li{margin:2px 0}
"""


def main():
    fonctions, agents = charger_executions()
    desc = charger_description()
    e_env = env()
    base = ("https://chat-ai.%s%s" % (e_env.get("BASE_DOMAIN", ""), e_env.get("HTTPS_PORT_SUFFIX", ""))) if e_env.get("BASE_DOMAIN") else ""

    completes = [r for r in fonctions if not r.get("outils_choisis")]
    run_f = completes[-1] if completes else (fonctions[-1] if fonctions else None)
    run_a = agents[-1] if agents else None

    cartes = []
    if run_f:
        total = run_f.get("reussis", 0) + run_f.get("echecs", 0)
        cartes.append(carte("Fonctions testées", "%d / %d" % (run_f.get("reussis", 0), total),
                            "réussies — %s%s" % (run_f["_date"].strftime("%d/%m/%Y %H:%M"), " (inclut les cas lents)" if run_f.get("lent") else ""),
                            "ko" if run_f.get("echecs") else "ok"))
        cartes.append(carte("Échecs", str(run_f.get("echecs", 0)), "au dernier passage complet", "ko" if run_f.get("echecs") else "ok"))
        cartes.append(carte("Ignorés", str(run_f.get("ignores", 0)), "service éteint ou cas lent"))
    if run_a:
        cartes.append(carte("Évaluation des agents", "%d / %d" % (run_a.get("reussis", 0), run_a.get("joues", 0)),
                            "cas réussis — %s" % run_a["_date"].strftime("%d/%m/%Y %H:%M"), "ok" if run_a.get("reussis") == run_a.get("joues") else "ko"))
    if desc:
        total = sum(len(v) for v in desc["exposees"].values())
        cartes.append(carte("Couverture", "%d fonctions" % total, "dans %d outils, filtres et actions" % len(desc["exposees"])))

    corps = ['<h1>Rapport des tests</h1><p class="sous">Généré le %s — fichiers bruts dans <code>data/evals/</code></p>' % datetime.now().strftime("%d/%m/%Y à %H:%M"),
             '<div class="cartes">%s</div>' % "".join(cartes)]
    corps.append("<h2>Fonctions des outils — dernier passage complet</h2>")
    corps.append(section_fonctions(run_f, desc) if run_f else "<p class='vide'>Aucun test enregistré. Lance <code>./stack test-fonctions</code>.</p>")
    corps.append("<h2>Couverture</h2>" + section_couverture(run_f, desc))
    corps.append("<h2>Évaluation des agents — dernier passage</h2>" + section_agents(run_a, base))
    corps.append("<h2>Historique</h2>" + (historique(fonctions, agents) if (fonctions or agents) else "<p class='vide'>Rien pour l'instant.</p>"))

    os.makedirs(DOSSIER, exist_ok=True)
    with open(SORTIE, "w", encoding="utf-8") as f:
        f.write('<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                "<title>Rapport des tests</title><style>%s</style></head><body><main>%s</main></body></html>" % (CSS, "".join(corps)))
    print(SORTIE)
    if "--ouvrir" in sys.argv:
        subprocess.run(["xdg-open", SORTIE], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
