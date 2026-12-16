#!/usr/bin/env python3
"""rangement-documentaire.py — rangement quotidien du Fileshed de l'agent, dans Open WebUI.

    ./stack rangement               cree ou met a jour (idempotent)
    ./stack rangement --maintenant  lance aussi un rangement tout de suite

Cree, pour le compte administrateur de .env :
- le dossier « Administration » (s'il n'existe pas) ;
- l'automatisation native « Rangement documentaire » : chaque jour a RANGEMENT_HEURE
  (05:00, heure de Paris), une nouvelle conversation avec « L'orchestrateur » range la racine
  de son Fileshed (zones storage et documents) : les fichiers non classes sont classes selon un
  plan de classement generique et deplaces dans des dossiers categories, avec un court rapport
  final. La logique de rangement vit dans le prompt : aucun outil supplementaire. L'automatisation
  herite des outils du modele (Fileshed compris) : Open WebUI 0.14 transmet les toolIds du modele.
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webui_common import connect, read_env, stack_mode  # noqa: E402

DOSSIER = "Administration"
AUTOMATISATION = "Rangement documentaire"
MODELE = "orchestrateur"  # id du modele « L'orchestrateur » (cree par ./stack agents) : l'automatisation
# tourne avec ce modele et herite de ses outils (Fileshed, stockage…) via les toolIds de sa fiche.

PROMPT = """Rangement quotidien du Fileshed — tâche de fond : ne pose aucune question, n'attends aucune validation, tout est tracé et réversible.

1. État des lieux : liste les fichiers À LA RACINE des zones « storage » et « documents » (shed_tree zone="storage" depth=1, puis shed_tree zone="documents" depth=1). Ne descends pas dans les sous-dossiers. Ne traite que des fichiers, jamais des dossiers existants.

2. Plan de classement — arborescence à 2 niveaux « Catégorie / Sous-dossier », à la racine de chaque zone :
   - « Administratif » : Courriers & scans / Démarches & formalités / Modèles & trames
   - « Factures & paiements » : Par année (2025, 2026…) / Devis / Notes de frais
   - « Commercial » : Clients / Prospects / Propositions & offres
   - « Marketing & communication » : Publications & réseaux / Supports & plaquettes / Campagnes
   - « Médias & création » : Images / Audio & musique / Vidéo & motion
   - « Web & digital » : Pages & sites / Dashboards & démos
   - « Juridique » : Contrats / CGV & mentions légales / RGPD & conformité
   - « Comptabilité » : Pièces comptables / Bilans & déclarations / Banque
   - « Ressources humaines » : Recrutement & CV / Contrats & paie
   - « Projets » : Par projet / Livrables / Cahiers des charges
   - « Technique & fichiers de travail » : Scripts & code / Données & exports / Brouillons & tests / Notes

3. Pour chaque fichier trouvé à la racine :
   - Catégorise-le d'après son nom ; ne lis le contenu (shed_read) que si le nom ne suffit pas et que c'est un fichier texte.
   - La catégorie et le sous-dossier doivent correspondre à l'USAGE du fichier. Si tu hésites entre deux entrées, ou si le nom ne donne aucun indice clair, laisse le fichier à la racine plutôt que de choisir au hasard.
   - Fichiers binaires (images, Office, PDF, archives, .db…) : classe-les d'après leur nom seulement ; sans indice clair, laisse-les à la racine. Ne tente pas de les lire ni de les convertir.
   - Place le fichier dans « Catégorie/Sous-dossier » quand le sous-dossier s'applique clairement, sinon directement dans « Catégorie/ ».
   - Déplace le fichier avec shed_rename (zone, old_path, new_path) : il crée les dossiers parents si besoin. N'utilise jamais shed_exec mv ni shed_exec mkdir (ce dernier refuse les « & » dans les chemins).
   - Un fichier du même nom existe déjà : choisis un nom libre en ajoutant « -1 », « -2 »… (shed_rename refuse d'écraser).

4. Interdits : ne supprime jamais rien ; ne déplace jamais un dossier existant ; ne touche jamais un fichier déjà dans un sous-dossier ; ne modifie jamais le contenu d'un fichier.

5. Rapport final, court, en français :
   - « Déplacés (N) : » une ligne par fichier, « nom → zone : Catégorie/Sous-dossier »
   - « Laissés à la racine (N) : » nom + raison (ne liste cette rubrique que s'il y en a)
   - S'il n'y avait rien à ranger : réponds uniquement « Rien à ranger. »"""


def main():
    env = read_env()
    if stack_mode(env) == "test" and "--test" not in sys.argv:
        print("STACK=test : instance de test — rangement ne cree pas l'automation ici "
              "(reserver a la prod/clients). Utiliser --test pour forcer.", file=sys.stderr)
        return 0
    # connect() est sensible a STACK et echec-ferme : en test il cible forcement l'instance de test
    # (ustack-owui-test), jamais l'Open WebUI de prod.
    api, _actifs = connect(env)

    # 1. Le modele « L'orchestrateur » doit exister (cree par ./stack agents) : l'automatisation
    #    tourne avec ses outils Fileshed. Sans lui, chaque passage echouerait.
    st, fiche = api.call("GET", "/api/v1/models/model?id=" + MODELE)
    if st != 200:
        print("Modele « %s » introuvable : lancer d'abord ./stack agents (ou ./stack openwebui)." % MODELE,
              file=sys.stderr)
        return 1

    # 2. Dossier
    st, dossiers = api.call("GET", "/api/v1/folders/")
    dossier = next((d for d in (dossiers if isinstance(dossiers, list) else []) if d["name"] == DOSSIER and not d.get("parent_id")), None)
    if not dossier:
        st, dossier = api.call("POST", "/api/v1/folders/", {"name": DOSSIER})
    print("Dossier « %s » : %s" % (DOSSIER, "OK" if dossier and dossier.get("id") else dossier))

    # 3. Automatisation quotidienne
    h, mn = (env.get("RANGEMENT_HEURE") or "05:00").split(":")
    debut = datetime.date.today().strftime("%Y%m%d")  # annee en dur = automation morte ; partir de la date du jour
    rrule = "DTSTART;TZID=Europe/Paris:%sT%02d%02d00\nRRULE:FREQ=DAILY" % (debut, int(h), int(mn))
    form = {"name": AUTOMATISATION, "folder_id": dossier["id"], "is_active": True,
            "data": {"triggers": [{"type": "schedule", "rrule": rrule}],
                     "action": {"type": "prompt", "prompt": PROMPT, "model_id": MODELE,
                                "target": {"type": "chat", "new_chat": True}}}}
    st, autos = api.call("GET", "/api/v1/automations/list")
    autos = autos.get("items", autos) if isinstance(autos, dict) else autos
    auto = next((a for a in (autos or []) if a.get("name") == AUTOMATISATION), None)
    if auto:
        st, auto = api.call("POST", "/api/v1/automations/%s/update" % auto["id"], form)
    else:
        st, auto = api.call("POST", "/api/v1/automations/create", form)
    if st != 200:
        print("Automatisation refusee : %s %s" % (st, str(auto)[:300]), file=sys.stderr)
        return 1
    prochaines = [datetime.datetime.fromtimestamp(n / 1e9).strftime("%d/%m %H:%M") for n in (auto.get("next_runs") or [])[:3]]
    print("Automatisation « %s » : OK ; prochains passages : %s" % (AUTOMATISATION, ", ".join(prochaines) or "?"))
    if "--maintenant" in sys.argv:
        st, r = api.call("POST", "/api/v1/automations/%s/run" % auto["id"])
        print("Rangement lance maintenant : %s" % ("OK" if st == 200 else "%s %s" % (st, str(r)[:200])))
    return 0


if __name__ == "__main__":
    sys.exit(main())