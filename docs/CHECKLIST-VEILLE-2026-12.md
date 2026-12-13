# Checklist veille — améliorations (source : automatisation « Veille quotidienne stack KM Consult », 13/12/2026)

Exhaustif, dédupliqué, drapeaux effort/bénéfice conservés `[facile|moyen|lourd]/[fort|moyen|faible]`.
Cases `[x]` = déjà traité dans la session de déc. 2026 (voir docs/ROADMAP + docs/PRODUIT-TOP10).
Référentiels : `docs/ROADMAP-AMELIORATIONS-2026-12.md`, `docs/PRODUIT-TOP10-2026-12.md`, `docs/CONTEXTE-VEILLE.md`.

## A. Outils & briques techniques
- [ ] `[moyen/fort]` **OpenAPI Tool Server unique** — une surface (santé, S3, qdrant, n8n, factures, agenda) au lieu d'outils isolés : une auth, une doc, réutilisable par client. Direction officielle post-Pipelines.
- [ ] `[moyen/fort]` **MCP server « KM Consult »** sur la brique comptable (`extraire_facture` / `verifier_identifiants` / `exporter_factures_excel`) — réutilisable hors Open WebUI, vendable en briques.
- [ ] `[prévu]` **MCP Qonto** (comptes/banque) — à brancher un de ces jours pour alimenter une vraie source de factures/dépenses (aujourd'hui `comptes.db` = saisie manuelle seule ; `extraction_factures` lit à la demande mais ne remplit pas le ledger).
- [ ] `[moyen/moyen]` **MCP server Fileshed** — zones storage/documents avec modes owner/group/owner_ro pour agents externes.
- [x] `[moyen/fort]` **Auditer/tuer les Pipelines** — vérifié : pas de dette de pipelines (2 pipes + 20 filtres = fonctions natives). Décision C-4 close.
- [x] `[facile/fort]` **Tool « sante-stack » callable** — exposer l'état des services. → déjà un outil natif (`stack_health.etat_de_la_stack`) ; **complété** en ajoutant une rubrique « Services » (pur code, valve `special:health`) au **pipe natif `rapport_quotidien`** (rapport d'exploitation quotidien, dossier Administration) au lieu de créer un nouveau script. La sonde `/health` de `surveillance.py` (e86a070) couvre l'alerting temps réel.
- [ ] `[moyen/moyen]` **Tool « docker-ps » via API Portainer** — répondre « quel conteneur a redémarré 3 fois cette nuit ? » (sandbox = réseau coupé).
- [ ] `[moyen/moyen]` **Tool « qdrant-doctor »** — stats/collection, points orphelins vs KB, vecteurs sans document source.
- [x] `[facile/moyen]` **Réparer `lister_objets` / `lire_texte`** — bug réel : clé du bucket `langfuse` listée puis « introuvable ». Livrer un Tool S3 boto3 (upload/download/delete/presigned). → **Cause réelle trouvée et corrigée** : `lister_objets` ne paginait pas et plafonnait à 200 objets **sans avertir** (le bucket langfuse en a ~5200) → le modèle ne voyait que 200 clés, en devinait au-delà → « introuvable ». Fix : pagination par `continuation`, avertissement `[Liste tronquee…]`, 404 explicite, limite 1→1000 (`rustfs_storage.py` v1.1.0, test régression `s3-objets-tronque`). Reproduit/corrigé EN DIRECT sur le vrai bucket langfuse (page 2 distincte, objet page 2 relu). Le « Tool S3 boto3 complet » (upload/download/delete/pré-signés) = élargissement à faire à la demande.
- [ ] `[facile/moyen]` **Rétention bucket `langfuse`** — events OTel bruts 5-33 Ko qui pourrissent. Règle MinIO (expiration + transition).
- [ ] `[moyen/fort]` **Pipeline events OTel** — n8n parse `s3://langfuse/events/otel/**` → coût/tokens/latence/modèle dans ClickHouse → agrégat journalier. Prérequis du coût par agent.
- [ ] `[moyen/moyen]` **Tool « coût-d'une-conversation »** — croiser OTel × prix LiteLLM = coût réel par agent.
- [ ] `[moyen/moyen]` **Routeur de modèles via LiteLLM** — un petit modèle local classe (code/extraction/image/tool-calling) et route. Il manque la politique.
- [ ] `[moyen/moyen]` **Tester ZAYA1.5-8B-Diffusion** en rôle « orchestrateur d'outils » (1,3 B actif, ~×2,1).
- [ ] `[moyen/moyen]` **Tester Grafana O11y-1 Flash** sur la stack (ClickHouse + OTel + 18 services).
- [ ] `[moyen/moyen]` **A/B embeddings+rerank sans risque** — dupliquer la collection qdrant, modèle nouvelle gén., comparer recall@k avant bascule.
- [ ] `[moyen/moyen]` **Harness ASR maison** — corpus = CR de réunion du bucket + enregistrements clients ; mesurer WER + diarisation en interne.
- [ ] `[moyen/faible]` **Tool détourage BiRefNet direct** — exposer « détoure-moi ce produit » au lieu de `modifier_image`.
- [ ] `[moyen/moyen]` **Budget de « thinking » par profil de modèle** — payer le raisonnement sur la revue de contrat seulement.
- [ ] `[facile/moyen]` **Combler la whitelist sandbox** — `yq`, `rg`, `pandoc`, `file`, `xxd` absents ; `ls`/`realpath` absents de `uploads`.
- [ ] `[moyen/moyen]` **Surveiller Qwen-SVG** — format unifié multimodal local (vision/vidéo/texte/audio).

## B. Pipelines, automatisations & orchestration
- [ ] `[moyen/fort]` **Pattern « check en code, LLM que si l'état change » partout** — CVE, CHANGELOG, échéances, incidents, disque, mail. Python + `state` + webhook n8n.
- [ ] `[moyen/fort]` **Watchdog des 18 services en automation** — poll healthchecks, tuple up/down dans `state`, LLM réveillé que sur transition.
- [ ] `[moyen/fort]` **Programmatic Tool Calling sur la chaîne factures** — extraire→vérifier→exporter en un programme (fin des 4 allers-retours payés).
- [ ] `[moyen/fort]` **PTC sur le RAG web** — rechercher→N×lire→synthèse en un programme.
- [ ] `[moyen/fort]` **PTC sur l'audit SEO / prospection** — SearXNG→20 pages→extraction→tableau. Tool Permissions = Ask sur écritures.
- [ ] `[moyen/fort]` **Contrat de fichier entre agents** — `storage/deals/<client>/01..04` avec en-tête imposé ; relais par disque, pas copier-coller.
- [ ] `[moyen/moyen]` **CalDAV bidirectionnel** (au lieu du one-way) — le commercial repose ses RDV dans l'iCloud/Nextcloud client + lit l'agenda.
- [ ] `[moyen/moyen]` **Écrire dans n8n** — brancher l'API n8n en écriture (l'automatiseur déploie, teste, relit, corrige).
- [ ] `[moyen/moyen]` **Industrialiser le mode usine du sous-run** — un sous-run par étape, vagues de 2-4 pour N prospects / 80 contrats. Cadre : plafond + rapport consolidé.
- [ ] `[retex]` **Tool « état des chantiers »** — lister les projets sans rendu (`projects/*/renders/` vides) = détecter les chantiers morts.

## C. Agents métier — nouveaux
- [ ] `[moyen/fort]` **Facturation électronique & Factur-X** — cas d'usage n°1 TPE-PME (39 %), 80 % de la brique codée. 5-8 k€ + volumétrie.
- [ ] `[facile/fort]` **Classification documentaire & plan de classement** — le backend de tous les agents. Meilleur ratio effort/bénéfice.
- [ ] `[facile/fort]` **Comptabilité amont : lettrage & relance client** — J+1/J+15/J+30/mise en demeure, brouillons.
- [ ] `[moyen/fort]` **Ops / SRE de la stack** — candidat Grafana O11y-1, veille permanente via automations. Interne puis contrat 10 k€/an.
- [ ] `[moyen/fort]` **Support client N1 / after-sales** — RAG doc produit + tickets, triage, réponse sourcée, escalade.
- [ ] `[moyen/fort]` **Migration Pipelines → Tools/MCP/Pipe Functions** — agent de la dette de sécurité, se vend en urgence.
- [ ] `[lourd/fort]` **Marchés publics / appel d'offres (candidat)** — RC+AE+DUME, critères éliminatoires, mémoire technique. 8-15 k€. Formulaires 2026 à vérifier.
- [ ] `[moyen/moyen]` **Marché public côté acheteur (collectivité)** — CCTP, notation, analyse des offres, rapport.
- [ ] `[moyen/fort]` **BTP : devis, DPGF et sous-traitance** — quantitatif→bordereau, comparaison ligne à ligne, manques.
- [ ] `[moyen/moyen]` **Immobilier / gestion locative** — bail, clauses, état des lieux, relance impayés.
- [ ] `[moyen/moyen]` **Industrie / Qualité (ISO 9001, 45001)** — revue doc, arbre des causes, plan d'actions, matrice risques.
- [ ] `[moyen/fort]` **Santé / HDS** — CR consultation, structuration, codage PMSI/CCAM (à vérifier). Argument « 100 % local ».
- [ ] `[moyen/moyen]` **Veille concurrentielle, tarifaire et réglementaire** — hash d'état (prix, BOAMP, JO, CNIL). Meilleure marge du catalogue.
- [ ] `[moyen/moyen]` **RH & recrutement** — tri/qualif CV, trame + CR d'entretien (whisper+diarisation), onboarding. Vendre couplé au juridique.
- [ ] `[moyen/moyen]` **Traduction & terminologie souveraine** — Bilge, glossaire client persistant, docs/contrats/sous-titrage.
- [ ] `[facile/moyen]` **Avant-vente technique / architecte SI** — cartographie, schéma cible, audit de dette, chiffrage.
- [ ] `[lourd/moyen]` **Conformité IA / AI Act** — cartographie, classification risque, doc technique, AIA. Échéances à vérifier.
- [ ] `[lourd/faible]` `[farfelu]` **Agent « procureur » interne** — attaque une production avant envoi. Revue contradictoire devis >20 k€.
- [ ] `[lourd/faible]` `[farfelu]` **Agent « mock client »** — dirigeant de TPE hostile pour entraîner les argumentaires.

## D. Amélioration des agents existants
- [x] `[facile/fort]` **Brancher outils facture sur juridique et commercial** — valves `extraire_facture`/`verifier_identifiants` (QW-1, commit 40faef3).
- [x] `[facile/fort]` **Brancher brouillons mail sur commercial et marketing** — `mail_rechercher`/`mail_lire`/`mail_creer_brouillon`, jamais d'envoi auto (QW-2, commit 40faef3).
- [x] `[facile/fort]` **Brancher agenda + créneaux libres sur commercial et juridique** — fin de prospection = RDV ; côté juridique = échéances de procédure. → `agenda_caldav` (creneaux_libres + creer_rendez_vous, confirmation obligatoire) ajouté aux tools de commercial et juridique + documenté dans leurs prompts (a22eebe).
- [x] `[facile/fort]` **Exiger la citation au paragraphe dans le prompt du juridique** — règle « Cite every clause by its location » (article/page/paragraphe + citation exacte) ajoutée au prompt ; installable (sets clients), prêt merge.
- [x] `[facile/fort]` **Réparer la contradiction du directeur artistique** — son prompt interdisait « avoir regardé une image » alors que `vision_images`/`voir_image` est branché. → corrigé (prompt l.9 : vérifier avec `voir_image` avant de livrer) ; installable (agent `sets: owner,clients`), prêt merge.
- [ ] `[moyen/fort]` **Mémoire de projet par client (« Folder only »)** — un dossier = un client, mémoire cloisonnée ; aligner sur l'arborescence Fileshed.
- [ ] `[moyen/fort]` **Séparer KB méthode et KB client dans le partage par équipe** — les KB méthode ne sortent jamais d'une équipe interne (défense IP).
- [ ] `[moyen/moyen]` **Carte des voix opt-in pour compte-rendu-reunion** — carte locale par client, opt-in et purgeable (gain vs re-confirmation hebdo).
- [x] `[facile/moyen]` **Donner un Definition of Done aux agents métier** — copier le modèle video-director : 4-6 cases avec preuve attendue. → DoD 5 cases ajoutée à commercial, marketing, juridique (EN) + compte-rendu, directeur-artistique (FR) ; chaque case exige une preuve (source lue, nom confirmé, image vue, référence vérifiée) + auto-revue. Déploiement effectif au prochain `./stack agents` sur la prod (le test dev bloque sur le gate embeddings — voir fix `active_services` STACK-aware).
- [ ] `[facile/moyen]` **Enrichir « Leçons pour LLM » par agent** — section par outil métier + « cite la leçon appliquée » (boucle vérifiable).
- [ ] `[moyen/moyen]` **Brancher ComfyUI (9 déc.) sur DA / video-director** — BiRefNet, Bria Upscale Exact, fond supprimé ; talking avatar/Viggle avec clause de consentement à l'image.

## E. Exploitation, maintenance & parc
- [x] `[facile/fort]` **`fleet.db` SQLite dans storage** — 4 tables (stacks, incidents, acces, contrats). « Qui est en n8n 2.x ? » = une requête. → `scripts/fleet.py`, `./stack parc` (base `<DATA_DIR>/exploitation/fleet.db`).
- [ ] `[facile/fort]` **`versions.lock` par client commité dans documents/** — tags Docker exacts + hashes poids, écrit à chaque livraison. Base clause pénalité 3×. *(fleet.db stocke `versions_lock_sha`/tags ; le commit git du lockfile reste à automatiser.)*
- [ ] `[facile/fort]` **Figer la branche n8n** — tag explicite, jamais `:latest` + CHANGELOG de montée dans documents/.
- [ ] `[facile/fort]` **Pin par digest + lockfile** — `image@sha256:…` + `docker compose config` versionné. Rollback déterministe.
- [ ] `[moyen/fort]` **Murs de montée de version testés** — monter open-webui/n8n/comfyui sur instance jetable, diff valves/outils avant prod.
- [ ] `[moyen/fort]` **Sauvegardes : le trou béant** — `pg_dump` + `clickhouse-backup` + snapshot qdrant + `rclone` vers 2ᵉ bucket, manifeste daté.
- [ ] `[facile/fort]` **Test de restauration trimestriel journalisé** — date/périmètre/résultat dans `fleet.db`. Un backup non testé n'est pas un backup.
- [ ] `[lourd/fort]` **Prometheus + Grafana + OTel Collector + node_exporter/cAdvisor** — scrape de ressources (VRAM, queue Ollama, file n8n, taille qdrant).
- [ ] `[moyen/moyen]` **Alerting GPU spécifique** — VRAM utilisée/libre, température, attente file ComfyUI vs Ollama (contention structurelle).
- [ ] `[moyen/fort]` **Automation « CVE ciblée » en code** — advisories × versions `fleet.db`, LLM réveillé que si CVE touche une version déployée.
- [ ] `[moyen/fort]` **Runbook de tournée de patch versionné + rollback** — pré/postflight, tag de retour, via Headscale ; chaque tournée = 1 commit + 1 ligne `fleet.db`.
- [ ] `[moyen/fort]` **Clés Headscale = objet de conformité** — inventaire + alerte inactive >90 j + journal de début de session partagé client (art. 28).
- [ ] `[moyen/fort]` **Fiche de santé hebdo dans le dossier client** — `etat-stack.md` auto-généré (versions, disque, GPU, incidents, patchs).
- [ ] `[moyen/fort]` **Un groupe Fileshed par client** — 0 groupe créé aujourd'hui, zone `documents` vide ; `etat-stack.md`, `incidents/`, `livrables/`, `comptes/` partagés.
- [ ] `[lourd/fort]` `[farfelu]` **Jumeaux de stack par type de client** — cabinet/artisan/clinique patchés d'abord pour mesurer la dérive. Sert aussi de démo.

## F. Comptes, facturation & pilotage
- [ ] `[facile/fort]` **`comptes.db` « CA par ligne »** — une ligne par facture (client, agent, type, HT/TVA/TTC, échéance, payé) + classeur Excel mensuel. CA par agent.
- [ ] `[moyen/fort]` **`affaires` : du BC numéroté aux jours consommés** — alerte 80 % jours + prix de revient réel d'un agent.
- [ ] `[facile/fort]` **Relances en 3 temps avec pénalités calculées** — J-3/J+1/J+15/J+30, intérêts + 40 € ; brouillon, jamais d'envoi auto.
- [ ] `[facile/fort]` **Préavis 60 j comme événement d'agenda à J-75** — par client, recréé à chaque renouvellement, dans les deux sens.
- [ ] `[facile/fort]` **Automation « échéancier contrats »** — lit `fleet.db`, prompt que si échéance J-90/J-60/J-30, prépare le brouillon.
- [ ] `[moyen/fort]` **Facturation électronique appliquée à TES factures** — prix unitaires + quantités obligatoires (leçon dossier SJ Services).
- [ ] `[moyen/moyen]` **`tresorerie.md` versionné avec provisionnement** — low/base/high + ligne « provision aléas juridiques ».
- [ ] `[moyen/fort]` `[farfelu]` **« Le contrat qui se facture tout seul »** — J-30 anniversaire : facture PDF + dépôt + mail préparé + échéance, Kevin valide.
- [ ] `[facile/moyen]` **Dossier expert-comptable « zéro question »** — `documents/comptabilite/2026/` git-versionné, PDF mensuel + `synthese.md`.
- [ ] `[facile/moyen]` **`exporter_factures_excel` en bout de chaîne d'achat** — facture fournisseur → classeur pré-contrôlé (HT+TVA=TTC, SIREN, IBAN).

## G. Qualité, sécurité & conformité
- [ ] `[lourd/fort]` **KM-Bench : jeu de tâches interne** — 20-40 tâches réelles versionnées dans `documents/bench/`, rejouées à chaque changement modèle/prompt/version.
- [ ] `[moyen/fort]` **Prompts et workflows n8n en git + « golden answers »** — 5 sorties de référence par agent + diff sémantique, rollback = `git checkout`.
- [ ] `[moyen/fort]` **Quality gate par agent évaluateur** — rejoue la sortie avant livraison (sources, calculs, format).
- [ ] `[moyen/fort]` **Journal d'incidents normalisé + alerte de délai contractuel** — `incidents/AAAA-MM-slug.md` ; délai 48/72 h encore `[À REMPLIR]` (annexe Sécurité 5.1, charte 5.2).
- [ ] `[facile/fort]` **`documents/rgpd/<client>/` + liste écrite des exceptions au « rien ne sort »** — poids HF, moteurs SearXNG, images Docker, télémétrie. Annexe Modèles 2.3 à écrire.
- [ ] `[moyen/fort]` **Licence n8n : veille + « canari »** — `licences/n8n.md` + garde-fou refusant un devis « n8n » sans case « avis avocat = OK, date ».
- [ ] `[facile/moyen]` **Checklist d'ouverture de compte client** — MFA, rôles, clé Headscale nommée, compte de service, session horodatée.
- [ ] `[moyen/moyen]` **« Dossier de conformité client » auto-assemblé et daté** — DPA + charte + annexe + licences + MFA en un PDF commité au renouvellement.
- [ ] `[moyen/fort]` **`documents/` comme seule source de vérité contractuelle** — zone git vide aujourd'hui ; commit = clause datée opposable.
- [ ] `[lourd/faible]` `[farfelu]` **La stack qui s'auto-documente** — propose une leçon « Leçons pour LLM » depuis logs/échecs, validée par un humain avant entrée.

## H. Offre commerciale & modèles de vente
- [ ] `[moyen/fort]` **Agent en forfait, pas en licence** — « agent + N automatisations en veille » au mois (récurrent sans support).
- [ ] `[moyen/fort]` **Agent « mesure d'impact »** — avant/après chronométré sur 3 tâches, re-mesuré J+30/J+90, `valeur-livree.md` signé.
- [ ] `[moyen/fort]` **Agent « adoption & formation interne »** — observe les usages, détecte les prompts ratés, forme, rapport d'adoption.
- [ ] `[moyen/fort]` **La formation comme produit** — 2×2 h + quiz + mémo par agent, versionné dans `documents/formation/`, réutilisé d'un client à l'autre.
- [ ] `[facile/fort]` **Packager par secteur, pas par agent** — Pack Cabinet comptable / BTP / Collectivité.
- [ ] `[moyen/moyen]` **Multi-tenant par équipe client** — une équipe = un client, KB étanches, quotas, mémoire projet par dossier.
- [ ] `[facile/moyen]` **Vendre le `conseil` comme ligne de devis** — marqueur `CONSEIL :` existant, coût réel (7 appels) donc facturé.
- [ ] `[moyen/moyen]` **Rétention vs cession traduite dans les artefacts** — manifeste de livraison (prompts, skills, KB, workflows) pour rendre la clause IP applicable.
- [ ] `[moyen/fort]` **Vendre la souveraineté avec les chiffres publics** — 53 % peur données, 39 % incidents, 19 % paient ; adossé page Sovereign AI + CNIL (à re-vérifier).
- [x] `[facile/fort]` **Le « matin de KM » à 08:30** — une page : factures en retard, échéances 30 j, incidents, patchs, accès inactifs, RDV. Silence si tout vert. → **outil PERSO du propriétaire** (`scripts/matin.py`, gitignoré, jamais livré au client) ; agrège surveillance + fleet.db + comptes.db ; lancer par `python3 scripts/matin.py` (ou cron). RDV à brancher via CalDAV.
- [x] `[facile/fort]` **Pack d'ouverture + « une page par agent »** — ce qu'il fait, ce qu'il ne sait pas faire, quel humain valide (AI Act art. 4.3 `[À REMPLIR]`). → Bouton flottant « Mes agents » (à gauche du « ? ») + liste déroulante + fiche par agent (`openwebui-ui/mes-agents.html`, CSS idem `aide.html`) ; champs `limites` + `validation` ajoutés aux 9 agents du manifest et exposés dans `guide.json` ; monté prod+test. Ébauche AI Act à valider par le dirigeant. Testé Playwright sur instance de test (captures).
- [ ] `[moyen/fort]` **Comité de pile mensuel 30 min + « scorecard de renouvellement » à J-90** — TCO + valeur mesurée + incidents résolus + roadmap.

## I. Ce que la veille n'a PAS couvert (à traiter en premier)
- [ ] MCP, LangGraph, CrewAI, pydantic-ai (aucune donnée).
- [ ] Releases SearXNG ; nouveaux embeddings/rerank locaux.
- [ ] r/LocalLLaMA et r/selfhosted (bloqués 403 → passer par SearXNG catégorie social media ou miroir).
- [ ] Page Sovereign AI d'Open WebUI (`docs.openwebui.com/enterprise/sovereign-ai`, jamais lue).
- [ ] Contenu des events OTel du bucket `langfuse` (listés, jamais lus — bug `lire_texte`).

## J. Mouvements d'infrastructure (hors veille, pilotés dans cette session)
- [x] Rendre le dépôt lisible par l'orchestrateur/sous-agents (repli `machine_id`, brief dépôt-via-machine) — e5fd14d/0535ce8/40faef3.
- [x] Flag `STACK` + garde-fou anti-prod dans `webui_common.py` — d451eff.
- [x] Fix double-encodage SigV4 `rustfs_storage.py` — cd6180d.
- [x] Bac à sable open-terminal → miroir `git ls-files` (plus de `.env`/`data`/`.git` exposés).
- [x] `~/.bashrc` : `COMPOSE_ENV_FILES` scopé à la prod (fini la fuite test→prod).
- [x] Sonde de santé applicative `/health` dans `surveillance.py` (#4) — e86a070.
- [ ] Sortir l'automatisation de veille **hors de la prod** (instance de test / modèle dédié hors pointe) — action prod/OWUI, côté utilisateur.
