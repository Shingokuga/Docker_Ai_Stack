# Top 10 améliorations produit — angle vente (décembre 2026)

Ciblage : PME et professions réglementées **francophones** (juridique, comptable, agence,
direction commerciale). Chaque ligne = un argument de vente, avec l'acquis existant de la stack
et le petit plus à faire. Fondé sur l'inventaire réel (`openwebui-tools/manifest.json`,
`openwebui-agents/manifest.json`, `scripts/`).

| # | Argument de vente | Déjà dans la stack | Amélioration à faire (effort) |
|---|---|---|---|
| 1 | **« Votre IA chez vous : aucune donnée ne sort »** (souveraineté, pas d'abonnement cloud, RGPD/AI Act) | 100 % auto-hébergé (LiteLLM + modèles locaux, Qdrant, Langfuse), filtres `donnees_sensibles` + `moderation_images` | Pack « conformité » chiffré : registre de traitement auto + attestation d'hébergement. (moyen) |
| 2 | **« Des assistants qui parlent votre métier »** | Agents **juridique**, **commercial**, **marketing**, DA, video-director, avec bases de connaissances métier | Rendre les agents **paramétrables par client** (charte, ton, templates) sans code. (moyen) |
| 3 | **« Vos factures saisies et contrôlées en 10 s »** | `extraire_facture`, `exporter_factures_excel`, `verifier_identifiants` (SIREN/SIRET/TVA/IBAN) | Chaîne **facture → comptabilité** (export FEC / intégration compta). (lourd) |
| 4 | **« Une stack surveillée toute seule, alerte sur Telegram »** | `surveillance.py` (5 min, n8n→Telegram), `audit-nocturne`, `etat_de_la_stack` | **Supervision applicative** : sonder les `/health` des services dans `surveillance` (qdrant, searxng, docling, whisper, tts…). (facile) |
| 5 | **« Un poste de travail, pas un chat »** | Gmail (brouillons), agenda CalDAV, stockage S3, Fileshed versionné, Office/PDF natifs | **Cas d'usage packagés** (« réunion → CR → mails → agenda ») démontrables en démo. (moyen) |
| 6 | **« Zéro hallucination sur vos propres documents »** | RAG Qdrant + bge-embed/rerank, `convertir_document` (PDF/scan/Office) | **Citations cliquables** source→page dans les réponses (référence visible). (moyen) |
| 7 | **« Vos process répétitifs s'automatisent »** | n8n (workflows + alertes), automatisations Open WebUI | Catalogue de **workflows prêts à l'emploi** par métier (relance, tri, rapport). (moyen) |
| 8 | **« Une plateforme, tous vos clients »** | Déploiement multi-clients (`client.py`, `cle-instance.py`, `./stack maj`), isolation test/prod (`STACK`) | **Provisioning en 1 commande** + tableau de bord parc (déjà `parc.py`). (facile→moyen) |
| 9 | **« Créez images, voix, musique, vidéo sur place »** | ComfyUI, Kokoro/whisper (voix), génération musique/effets, video-director | **Chartes de marque** appliquées auto (logo, couleurs, typographie) aux visuels. (moyen) |
| 10 | **« La stack s'améliore pendant que vous dormez »** | `audit-nocturne`, `eval-hebdo`, `lecons` (auto-apprentissage), veille | **Rapport valeur mensuel** client (usage, économies, gains de temps) — argument de renouvellement. (moyen) |

## Hiérarchie pour la vente
- **Arguments de clôture immédiats** (déjà démontrables) : #1 souveraineté, #2 agents métier,
  #4 supervision, #8 multi-clients.
- **Différenciateurs à renforcer vite** : #4 (supervision applicative, **facile**), #8
  (provisioning, **facile→moyen**), #6 (citations, fort impact perçu).
- **Chantiers à vendre en roadmap client** : #3 (comptabilité), #9 (chartes), #10 (rapport valeur).

## Prochain pas concret recommandé
#4 supervision applicative : brancher la liste de services de `stack_health.py` dans
`surveillance.py` (sonde `/health` par service, alerte au changement d'état). Faible effort,
aligné sur la demande « supervision importante », et argument de vente direct (« on surveille
chaque brique, pas seulement les conteneurs »).
