# Rapport Open WebUI Plugins — 2026-11-30

## Lien 1 : run_sub_agent
- **Nom** : run_sub_agent
- **Type** : tool
- **Description** : Délègue une tâche à un sous-agent qui tourne dans un contexte isolé, exécute autonomement ses outils (web, mémoire, fichiers, knowledge, MCP, terminal, etc.) dans une boucle jusqu'à MAX_ITERATIONS, et ne renvoie que le résultat final au modèle principal pour garder le contexte de la conversation propre.
- **Code** : trop long (fichier sub_agent.py)
- **Dépendances** : Open WebUI >= 0.9.6, function calling natif, optionnel MCP/Open Terminal/skills
- **Intégration** : Importer le fichier sub_agent.py comme outil Python dans Open WebUI. Configurer les Valves (DEFAULT_MODEL, MAX_ITERATIONS, toggles ENABLE_*_TOOLS).
- **Risques** : Exigence stricte du function calling natif. Bug de hang MCP v0.9.0-0.9.1 (corrigé v0.9.2). Le sous-agent ne voit pas l'historique de la conversation.

## Lien 2 : auto_memory
- **Nom** : auto_memory.py (Auto Memory, v1.0.0)
- **Type** : agent
- **Description** : Extension Open WebUI qui écoute les conversations et extrait automatiquement faits/préférences pour les stocker comme mémoires personnalisées.
- **Code** : trop long (1275 lignes)
- **Dépendances** : Open WebUI >= 0.5.0, endpoint OpenAI-compatible
- **Intégration** : Installation via le bouton GET sur l'extension dans Open WebUI. Configurer openai_api_url, model et api_key.
- **Risques** : Consommation tokens (4 messages par appel). Licence Source-Available (pas de redistribution sans consentement).

## Lien 3 : Smart Mind Map
- **Nom** : Smart Mind Map
- **Type** : function
- **Description** : Plugin d'action qui analyse intelligemment du texte long et génère des mind maps interactives via Markmap.js.
- **Code** : trop long (3028 lignes)
- **Dépendances** : markmap.js, d3.js (côté client)
- **Intégration** : Plugin d'action dans Open WebUI. Batch Install depuis Fu-Jie/openwebui-extensions.
- **Risques** : Texte >= 100 chars. Export PNG 1-2 Mo. Compatible v0.10.2+.

## Lien 4 : Smart Infographic
- **Nom** : Smart Infographic
- **Type** : function
- **Description** : Générateur d'infographies IA basé sur le moteur AntV Infographic. 70+ modèles, matching automatique d'icônes.
- **Code** : trop long (2453 lignes)
- **Dépendances** : Open WebUI >= 0.8.x, AntV Infographic, Iconify, unDraw
- **Intégration** : Plugin Open WebUI. Batch Install depuis Fu-Jie/openwebui-extensions.
- **Risques** : Code itératif, compatibilité OWUI 0.8.x/0.9.x fragile.

## Lien 5 : Export Gmail
- **Nom** : Export to GMAIL
- **Type** : agent
- **Description** : Action qui ouvre une fenêtre de composition Gmail pour le dernier message assistant.
- **Code** : trop long (1239 lignes)
- **Dépendances** : pydantic, Open WebUI
- **Intégration** : Action dans Open WebUI. Configurer les valves (accounts Gmail, use_llm_email_generation).
- **Risques** : N'envoie pas l'email, ouvre uniquement la composition. Dépend de popups navigateur.

## Lien 6 : Export PDF
- **Nom** : Export to PDF
- **Type** : tool
- **Description** : Transforme un message assistant en PDF avec texte sélectionnable, mises en page brandées, support Mermaid.
- **Code** : trop long
- **Dépendances** : Open WebUI, python
- **Intégration** : Extension Open WebUI. Volume monté ou backend.
- **Risques** : Template doit contenir {{ BODY_CONTENT }}. Placeholders personnalisés peuvent interrompre le flux.

## Lien 7 : Export DOCX
- **Nom** : Export Assistant Message to DOCX
- **Type** : action
- **Description** : Exporte un message d'assistant en fichier .docx via un template DOCX personnalisable.
- **Code** : trop long
- **Dépendances** : docxtpl, python-docx, markdown, requests, beautifulsoup4
- **Intégration** : Action dans Open WebUI. Template DOCX accessible publiquement.
- **Risques** : Placeholders en MAJUSECULES. Template URL publique obligatoire.

## Lien 8 : Export Excel
- **Nom** : Export to Excel
- **Type** : tool
- **Description** : Extrait les tableaux Markdown et les exporte en fichiers Excel formatés.
- **Code** : trop long (1552 lignes)
- **Dépendances** : pandas, xlsxwriter, fastapi, pydantic
- **Intégration** : Action dans Open WebUI. Dossier app/backend/data/plugins/actions/.
- **Risques** : Accès aux bases de données internes d'Open WebUI. Conflits de version avec Fu-Jie.

## Lien 9 : user_storage
- **Nom** : user_storage
- **Type** : tool
- **Description** : Stockage de fichiers persistant avec trois zones isolées et contrôle de version Git automatique. **Obsolète au profit de Fileshed.**
- **Code** : trop long
- **Dépendances** : Open WebUI 0.4.0+, git
- **Intégration** : Tool dans Open WebUI. Function Calling natif obligatoire.
- **Risques** : Marké obsolète. 140+ commandes shell (whitelist). Beta.

## Lien 10 : visuals_tookkit_v4
- **Nom** : N/A
- **Type** : N/A
- **Description** : Échec de récupération (web_fetch non trouvé dans l'agent subagent).
- **Code** : N/A
- **Dépendances** : N/A
- **Intégration** : N/A
- **Risques** : À refaire avec un autre agent.

## Bug image/fichier
Le sous-agent ne renvoie que du texte (JSON {note, result}). Aucun mécanisme d'attache automatique.
**Correctif** :
1. Ajouter au SYSTEM_PROMPT du sous-agent : « Toujours terminer par le chemin absolu de tout fichier généré. »
2. Ajouter au prompt système de l'agent principal : « Lorsqu'un sous-agent renvoie un fichier, appelle display_file avec le chemin fourni. »
3. Alternative : modifier le code du sous-agent pour qu'il appelle display_file en fin de tâche.
