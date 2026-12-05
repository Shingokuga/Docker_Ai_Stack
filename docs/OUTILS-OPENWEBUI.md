# Outils Open WebUI — un outil par service

À la fin de `install.sh`, la stack crée automatiquement dans Open WebUI **un outil par service actif**. Le modèle
principal (« Mon agent principal ») peut alors interroger et piloter la stack depuis le chat.

## Les outils

| Outil | Service requis | Ce que le modèle peut faire |
|---|---|---|
| Supervision de la stack | open-webui | Vérifier l'état de tous les services actifs en un appel |
| Recherche web | searxng | Recherche web / actualités / images / science, moteurs disponibles |
| Passerelle LLM | litellm | Lister les modèles, santé, reranking, embeddings, consommation |
| Base vectorielle | qdrant, litellm | Lister/inspecter les collections du RAG, recherche sémantique |
| Suivi des appels IA | langfuse-web | Derniers appels, détail d'un appel, usage et coût par jour |
| Automatisations | n8n | Lister/activer des workflows, exécutions en échec, déclencher un webhook |
| Administration Docker | portainer | Lister les conteneurs, lire leurs journaux, espace disque, redémarrer |
| Stockage de fichiers | s3 | Buckets, lister/lire/écrire des fichiers texte |
| Modèles Ollama | ollama | Modèles installés/chargés, détails, téléchargement |
| Serveur LLM | llama-server | État du serveur, propriétés du modèle, slots, comptage de tokens |
| Lecture de documents | docling-serve | Convertir un PDF/Word/page web (par adresse) en Markdown |
| Génération d'images | comfyui | Générer une image (MiniMax H3 Image) et l'afficher dans le chat |
| Génération de sons | comfyui (+ `COMFYUI_AUDIO`) | Musique ou chanson (ACE-Step 1.5 XL Turbo) et effets, ambiances, nappes (Stable Audio 3), modérés, joints à la réponse ; le Video Director les importe dans son projet |
| Synthèse vocale | kokoro | Lire un texte à voix haute (lecteur audio intégré) |
| Transcription audio | whisper | Transcrire un fichier audio/vidéo accessible par adresse |
| Transcription + diarisation | whisper + diarization | Transcrire et distinguer les locuteurs (qui parle quand) ; token Hugging Face requis (pyannote) |

Un outil n'est créé que si **tous** ses services tournent. Après avoir activé un service (ex. ComfyUI),
relancer `./stack outils` crée l'outil manquant.

## Commandes

```bash
./stack outils            # (re)crée les outils des services actifs + leurs clés API ; idempotent
./stack outils n8n_automation   # un seul outil
./stack test-outils       # test de fumée : un appel réel par outil, depuis le conteneur Open WebUI
./stack test-outils --call qdrant_vectors lister_collections    # appeler n'importe quelle fonction
./stack cles-api          # (re)crée les clés API Portainer et n8n
```

## Comment ça marche

- Sources : `openwebui-tools/*.py` (un fichier par outil, format officiel : classe `Tools`, `Valves`, `UserValves`,
  tout en `async`, erreurs renvoyées en texte) et `openwebui-tools/manifest.json` (services requis, valves,
  appel de test).
- `scripts/create-webui-tools.py` crée ou met à jour chaque outil via l'API d'Open WebUI, **partage en lecture avec tous
  les utilisateurs** et les **active sur le modèle principal**.
- **Valves** : remplies depuis le `.env` (clés, mots de passe). Une valve déjà modifiée par l'administrateur n'est
  **jamais écrasée** (seules les valves vides sont remplies, plus `SERVICES` de l'outil de supervision, recalculé).
- **Clés API** : `scripts/init-api-keys.py` crée un jeton Portainer (et déclare son environnement Docker « local »)
  et une clé n8n, stockés dans `.env` (`PORTAINER_API_KEY`, `N8N_API_KEY`).

## Ajouter un outil

1. Écrire `openwebui-tools/mon_outil.py` en suivant un outil existant.
2. L'ajouter à `manifest.json` (`id`, `file`, `requires`, `valves`, `smoke`).
3. `./stack outils mon_outil` puis `./stack test-outils mon_outil`.

## Points d'attention

- **Langfuse 4.x** fonctionne en mode « events_only » : les routes `/api/public/traces`, `/metrics/daily` et
  `/scores` sont désactivées ; l'outil lit les routes `v2` (observations, métriques).
- **Actions sensibles** : le redémarrage d'un conteneur refuse les services critiques (postgres, portainer, caddy,
  open-webui) ; l'écriture S3 écrase un fichier existant ; le téléchargement de modèle Ollama est volumineux.
  Les docstrings demandent au modèle de n'agir que sur demande explicite.
- **Non testés en réel** (services GPU amd64 uniquement) : Ollama, llama.cpp, Docling, ComfyUI, Kokoro, Whisper.
- **Diarisation** : le service `diarization` (pyannote/speaker-diarization-3.1, CPU) et l'outil
  `whisper_diarization` : sans token, le service reste sain et la diarisation est désactivée ; la validation réelle avec token reste à faire.
  Les mesures antérieures (Nemotron) ne valent plus : ce modèle est retiré.
  Leur contrat d'API a été vérifié sur la documentation / le code amont ; `./stack test-outils` le confirme
  sur une machine équipée.
- Open WebUI limite les connexions (HTTP 429) : les scripts patientent et réessayent.
