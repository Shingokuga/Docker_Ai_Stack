# Rapport Open WebUI Plugins — Round 2 (2026-11-30)

## 1. Fileshed (remplace user_storage)
- **Nom** : Fileshed
- **Type** : tool
- **Description** : Outil Python pour Open WebUI qui donne à l'LLM un espace de travail persistant et sandboxé (fichiers, SQLite, archives, conversion media) survivant aux conversations. Expose 37 fonctions shed_* (shell, patch, git, SQLite, liens de téléchargement) permettant au LLM d'agir comme un utilisateur de terminal avec zones Uploads/Storage/Documents/Groups.
- **Code** : trop long
- **Dépendances** : python-std-lib-only (sqlite3, zipfile, subprocess, git via shell), git (binaire système pour la zone Documents), ffmpeg (optionnel, conversion media), pandoc (optionnel, LaTeX/PDF)
- **Intégration** : Copier Fileshed.py dans le répertoire des outils Open WebUI (ex: /app/backend/data/tools dans le conteneur, monté sur l'hôte), puis activer l'outil dans Admin Panel → Tools et activer le Function Calling 'Native' sur le modèle.
- **Risques** : Commandes shell whitelistées mais exécutées dans le conteneur : activer network_mode='all' ou 'safe' expose le LLM à du téléchargement arbitraire (curl) et à des fuites possibles — garder 'disabled' par défaut. Quotas par défaut généreux (1 Go/user, 300 Mo/fichier) : les abaisser en production pour éviter la saturation du disque ; les verrous de fichiers ont une expiration de 24 h.

## 2. Visuals Toolkit V4
- **Nom** : Visuals Toolkit V4
- **Type** : tool
- **Description** : Tool Open WebUI qui rend 18 types de visualisations interactives (tables, charts Plotly, heatmaps, timelines, flowcharts, trees, dashboards, KPI grids, gauges, Gantt, Sankey, radar, waterfall, funnels, candlesticks) avec un fallback ASCII/Markdown et un mode sombre natif.
- **Code** : trop long (2224 lignes)
- **Dépendances** : open-webui (>=0.4.0), pydantic, fastapi, https://cdn.plot.ly/plotly-2.27.0.min.js (CDN optionnel, fallback ASCII)
- **Intégration** : Importer le tool dans Workspace > Tools via le bouton 'Get tool' sur openwebui.com (ou en collant le code Python dans l'éditeur de tool de l'instance). L'activer par défaut sur le modèle cible via Workspace > Models, puis l'utiliser dans les conversations (le mode de tool calling par défaut est Native). Aucun container ou service Docker supplémentaire n'est requis.
- **Risques** : Les Workspace Tools Open WebUI exécutent du code Python arbitraire sur le serveur (accès complet) ; n'importer que des tools de confiance et restreindre la permission 'Workspace > Tools' aux admins. Si le CDN Plotly est bloqué (airgap/offline), les charts deviennent du ASCII uniquement (passer la valve allow_external_cdn à false pour forcer le fallback).

## 3. Bug image/fichier (comfyui_images.py)
- **Nom** : sub_agent + image/file bug
- **Type** : agent
- **Description** : Le sub_agent Open WebUI ne renvoie que du texte (JSON {note, result}) : aucune image générée ni aucun fichier créé n'est ramené automatiquement dans la conversation, le modèle principal doit savoir aller le chercher. Fileshed résout la moitié du problème : les 37 outils shed_ stockent, versionnent (Git), créent des liens de téléchargement et affichent les fichiers dans le chat, ce que l'agent manquant n'offrait pas.
- **Code** : trop long (fichier sub_agent.py introuvable, code local le plus proche : openwebui-tools/comfyui_images.py)
- **Dépendances** : open-webui >= 0.9.6 avec function calling NATIF activé, Fileshed.py (tool, dépôt github.com/Fade78/Fileshed), pip : httpx, pydantic, docker : comfyui:8188 (gen image), rustfs (S3)
- **Intégration** : Installer Fileshed comme outil Open WebUI : il donne à l'agent un workspace persistant par utilisateur (zones uploads/storage/documents/groups) et surtout shed_link_create qui retourne un lien de téléchargement cliquable affiché dans le chat — c'est le fix minimal du bug fichier. Côté agent principal, ajouter au prompt système une consigne d'orchestrateur.
- **Risques** : Le sub_agent ne voit pas l'historique de conversation (contexte isolé) : toute consigne d'orchestration doit être dans son SYSTEM_PROMPT, pas dans le chat ; attention aux hangs MCP sur Open WebUI 0.9.0-0.9.1 (corrigé 0.9.2) et à l'exigence stricte du function calling natif sans laquelle ni Fileshed ni les shed_* ne fonctionnent.

## 4. Orchestration prompt
- **Nom** : sub_agent + image/file bug
- **Type** : agent
- **Description** : Fileshed est un outil Open WebUI (pip + Docker) qui donne un workspace persistant chroot par zone (uploads/storage/documents/groups) avec shed_exec/shed_patch_text/shed_link_create. Le bug image/fichier vient du fait que l'agent OpenClaw génère une image ou un fichier mais ne la renvoie pas dans la conversation ni ne sait aller la récupérer : il faut soit ajouter shed_link_create dans le prompt system pour que l'agent sache créer un lien de téléchargement, soit passer par un sous-agent dédié à la livraison.
- **Code** : trop long
- **Dépendances** : pip: pydantic, docker: open-webui (port 8080), pip: open-webui (optional groups API)
- **Intégration** : Installer Fileshed comme tool Open WebUI. Fix du bug image : ajouter au prompt system l'instruction 'après générer une image/fichier, appeler shed_link_create(zone="storage", path="...") pour créer un lien de téléchargement et l'insérer dans la réponse'. Si l'agent principal n'y parvient pas, passer par un sous-agent 'file-delivery' dont le seul rôle est d'appeler shed_link_create et de retourner l'URL dans le message final.
- **Risques** : Fileshed fonctionne dans le contexte Open WebUI (ne s'applique pas directement à OpenClaw) ; le chroot par utilisateur et la whitelist de commandes sont indispensables sinon l'agent peut écrire n'importe où. Le mode network doit rester 'disabled' pour éviter l'exfiltration de données.
