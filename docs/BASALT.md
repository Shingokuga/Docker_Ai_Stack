# Basalt (moteur principal du modèle `chat` sur les cartes Blackwell, SGLang en repli) — essai du 11-12/12/2026

**À l'installation** : sur une carte Blackwell (capacité de calcul ≥ 12.0 : RTX PRO 6000, RTX 50xx), `scripts/download-vllm-model.py` choisit Basalt pour Qwen4 : il télécharge le pack `Qwen4-35B-A3B-NVFP4.basalt` (34,4 Go, SHA-256 vérifié), écrit `data/basalt/basalt_config.json` (copie de `config/basalt/qwen4.json`, jamais écrasée ensuite) et met le profil `basalt` dans `COMPOSE_PROFILES` à la place de `sglang`. Sur les autres cartes (Hopper, Ada, Ampere, B200) c'est SGLang. `MOTEUR_CHAT=basalt|sglang` dans `.env` force le choix (absent = auto).


Moteur MIT d'inférence locale pour GPU Blackwell, version **0.7.3**, pack `Qwen4-35B-A3B-NVFP4.basalt` (34,4 Go, sha256 `09bc931b…07c0` vérifié). Service `basalt` du `docker-compose.yml` (profil `basalt`, même alias réseau `vllm` et même port 8000 que SGLang : LiteLLM n'a rien à changer).

## Choisir le modèle servi par Basalt : `./stack basalt`

```bash
./stack basalt status   # modèle chargé (pack) et état
./stack basalt flash    # Qwen3.8-Flash-Next (NVFP4-DQ6_K) : ~50 s, le chat est coupé pendant le rechargement
./stack basalt qwen4    # Qwen4-35B-A3B (production) : ~40 s
```
Les deux configs sont versionnées dans `config/basalt/` (`qwen4.json`, `flash-next.json`). Le script copie la config choisie
dans `data/basalt/basalt_config.json` puis redémarre le conteneur `basalt` et attend qu'il soit chargé. Si la config active
est déjà identique, il répond « deja sur … » sans rien redémarrer. Même alias `chat` : LiteLLM et Open WebUI n'ont rien à changer.

| | Qwen4 (production) | Flash-Next (nuit) |
|---|---|---|
| Requêtes simultanées | 10 | 5 |
| VRAM | ~22 Go au repos, pic 34 Go | sans plafond : ~78 Go (ComfyUI doit être au repos) |
| RAM du conteneur | ~25 Go | ~43 Go |

Flash-Next est ~1,5 à 1,7 fois plus lent par flux : à réserver à la nuit (audit nocturne). Sa config n'a plus de `vram-reserve-mib`
(c'était 36000 pour tenir sous 50 Go de VRAM, au prix de 57 Go de RAM). Remettre Qwen4 en journée.

## Audit nocturne : `./stack audit-nocturne`

Bascule sur Flash-Next, lance 9 agents en lecture seule (+ recherche web) qui auditent la stack, rédige un rapport publié dans
Open WebUI (dossier « Amélioration de la nuit »), puis **remet toujours Qwen4** (vérifié par un vrai appel LiteLLM).
Options : `--maintenant`, `--agents veille,outils`, `--sans-bascule`, `--sans-publication`, `--cron` / `--retirer-cron`
(tâche à `AUDIT_HEURE`, 01:00 par défaut), `--etat`. La surveillance reste muette pendant la bascule
(drapeau `data/audit-nocturne/en-cours`). Aucune tâche n'est installée tant qu'on ne lance pas `--cron`.

## Basculer entre SGLang et Basalt

```bash
# SGLang -> Basalt (démarre en ~25 s)
docker compose stop sglang && docker compose --profile basalt up -d basalt
# Basalt -> SGLang (prêt en ~25 min)
docker compose stop basalt && docker compose up -d sglang
```
Ne jamais avoir `sglang` ET `basalt` dans `COMPOSE_PROFILES` : les deux prennent l'alias `vllm` et se partagent la carte. Avec le profil `basalt` seul, `./stack up` et `./stack upgrade` ne relancent pas SGLang.

Config attendue dans `data/basalt/basalt_config.json` (data/ est ignoré par git) :
```json
{"version":2,
 "models":[{"model":"/models/basalt/Qwen4-35B-A3B-NVFP4.basalt","alias":"chat","gpu":"0",
   "max-context":272000,"max-running":10,"vision":"dynamic","fit-max-tokens":true,
   "kv":"int8","script-filter":"auto"}],
 "server":{"port":8000,"health-loading":"503",
   "allowed-host":["vllm","vllm:8000","basalt","basalt:8000"]}}
```
`allowed-host` est **obligatoire** : sans lui Basalt refuse les requêtes avec `Host: vllm:8000`.

## Ressources (carte RTX 6000D, 85 Go, 600 W)

| | SGLang | Basalt |
|---|---|---|
| Démarrage | ~25 min | ~25 s |
| VRAM | ~53 Go (55 Go total GPU) | ~22-23 Go |
| RAM conteneur | ~34 Go | 24,5 Go (34 Go avec `ple-io ram`, sans gain) |
| 1 flux, tok/s | 138-163 | 366-395 |
| 10 flux en parallèle (agrégé) | 482 | 921 (prose) ; 2347 (JSON) |

Basalt libère ~30 Go de VRAM : ComfyUI cohabite beaucoup plus à l'aise.

## Contexte et VRAM sous charge (config de production : max-context 272000)

Le pool de KV est élastique : il grandit avec les conversations, son plafond dépend de la VRAM libre et non de `max-running`. Au démarrage : poids 19,6 Go (19,1 en VRAM, 0,5 en RAM), plafond du pool **2 720 000 tokens** pour l'ensemble, contexte 272 000 par requête. Mesure : 10 conversations de 57 000 tokens (570 000 tokens en jeu) = **pic VRAM 34,2 Go**, pic RAM conteneur 25 Go, 0 vide/erreur.

## Qualité mesurée

- Fragments chinois collés aux mots français : SGLang 33 % des réponses par défaut (10/30), ~2-7 % avec T0,7/top_p0,8 ; **Basalt 0/60** (avec `script-filter auto`, qui pénalise les écritures étrangères selon le prompt), à T1,0 comme à T0,7.
- Messages vides : 0/40 calculs simples ; 10 requêtes de 56 705 tokens : 0 vide, 0 tronqué, 0 erreur (91 s).
- Non testé : agents réels (`test-conseil-conversations.py`, `eval-agents.py`), appels d'outils via Open WebUI, streaming, vision, ComfyUI en même temps.

## Réglages essayés (médianes tok/s : prose raisonnement / prose / JSON / code / 10 flux JSON)

| Variante | | | | | |
|---|---|---|---|---|---|
| A base (max-running 10) | 393 | 353 | 650 | 728 | 2347 |
| B + ple-io ram | 395 | 351 | 652 | 719 | 2540 |
| C B + max-running 5 | 387 | 362 | 633 | 694 | 1597 |
| D C + kv nvfp4 | 358 | 340 | 630 | 672 | 1608 |
| E C + suffix-draft 2 | 383 | 359 | 652 | 700 | 1748 |
| F C + suffix-draft 6 | 390 | 356 | 664 | 727 | 1684 |
| G C + drafter mtp | 394 | 349 | 754 | 648 | 1531 |
| H C + relaxed-drafting 0,5 | 395 | 359 | 668 | 727 | 1598 |

Aucun réglage ne change la vitesse de façon notable. `max-running 10` garde un meilleur débit agrégé que 5 (à 300+ tok/s par flux, 5 suffisent en pratique, mais 10 ne coûte rien en VRAM). `kv nvfp4` est plus lent : garder `int8`. `relaxed-drafting` change la sortie : à éviter.

## Banc officiel `basalt-bench --community` (preset communautaire, GPU libre)

Notre carte : total 496 tok/s (conv 213 / struct 774 / prose 246), prefill 16k 18 467 tok/s, 64k 22 325 tok/s. Taux d'acceptation du drafter identiques à ceux de la communauté (66/94,5/59 % contre 65/94/59 %) : le moteur se comporte pareil, le plafond vient de la carte. Les meilleurs résultats publics (RTX PRO 6000 Blackwell : 952 au total) utilisent exactement le preset standard `--max-context 66661 --kv int8`, sans réglage caché. Notre « RTX 6000D » est une variante au débit mémoire probablement inférieur (le décodage est limité par la bande passante) : on ne rattrapera pas ces chiffres par des réglages. Résultat non soumis au dépôt communautaire (envoi = action publique, à décider).

## Risques connus (issues Basalt ouvertes)

- #1648 : faux appels d'outils après de longues générations (~40 % rapporté) ; #1391 : appel d'outil écrit avant `</think>` perdu ; #1413 : premier mot manquant en contexte profond ; #2189 : écho d'une phrase de clôture avec un budget de réflexion serré. 440 issues ouvertes au total : moteur jeune. **Avant de basculer la production, rejouer les harnais d'agents** (appels d'outils surtout).
- Pas de correctif de poids tiers utilisé (risque supply-chain).
- Pilote ≥ R580 requis ; le nôtre (595.112.07) convient.

## Recommandation

Basalt est nettement meilleur sur : vitesse (×2,3-2,5 par flux), VRAM (÷2,4), démarrage (25 s contre 25 min) et fragments chinois (0 contre 2-33 %). Le risque est la fiabilité des appels d'outils, non mesurée ici. Plan : lancer les harnais agents sous Basalt ; si 2 passages consécutifs sont verts, passer en production.
