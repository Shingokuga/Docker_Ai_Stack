# 🎬 Guide de production vidéo motion design : leçons d'un vrai projet

> **Source :** le projet `projects/consulting-ai-pitch-demo`, un pitch commercial de Consulting-ai par KM Consult.
> **Versions :** v1 et v2 font 85 s. La v3 fait 127,5 s : c'est la v2 ralentie ×1,5 pour qu'on puisse lire les textes.
> **Pile :** HyperFrames 0.9.38 (HTML/CSS/GSAP), son via earshot et Openverse, tout en local.
> **Public :** un agent qui fabrique des vidéos programmatiques. Lis ce guide **avant** d'écrire le brief.

---

## 0. Les 12 règles à retenir

| # | Règle | Pourquoi |
|---|---|---|
| 1 | **Prévois le temps de lecture dès le storyboard** : environ 0,5 s plus 0,3 s par mot, et au moins 2,5 s pour une phrase clé. | Le client a trouvé la v2 trop rapide, et il a fallu une v3 ralentie ×1,5. |
| 2 | **Pour un pitch avec du texte, compte environ 1,5 s de film par seconde que tu aurais spontanément prévue.** | 85 s, c'était trop dense. 127 s, c'est lisible. |
| 3 | **Demande le contact (site, e-mail, lien) dès le brief.** | Sans lui, la scène finale n'a pas d'appel à l'action utilisable. |
| 4 | **Un sous-agent = une scène = des petites passes d'écriture.** | 7 agents de scène sur 8 ont calé sur des écritures trop longues. |
| 5 | **Vérifie chaque fichier sur disque** avec un `grep` sur les placeholders, les ids et `__timelines`. | Une scène est revenue avec `/*SCRIPT*/` à la place de son animation. |
| 6 | **Mets un `timeout` sur toute commande longue.** | Un calcul mal dimensionné a occupé 42 cœurs pendant plus de 20 min sans qu'on puisse l'arrêter. |
| 7 | **Teste l'outillage avant de promettre un délai** : `npx`, earshot, Chrome. | `npx hyperframes` bloquait sur l'hôte, d'où le contournement par conteneur. |
| 8 | **N'ajoute pas de fichiers temporaires dans le projet**, ou nettoie-les avant `check`. | Des `.preview-sceneN.html` ont pollué le check. |
| 9 | **Mesure le volume du mix (LUFS) dès le premier render.** | La v1 était à -18,6 LUFS, musique trop basse, d'où une v2 rien que pour ça. |
| 10 | **Le message passe par les fonctionnalités et les bénéfices**, jamais par les noms techniques ou les marques tierces. | C'est la consigne du client. Une seule fuite rend la vidéo inutilisable. |
| 11 | **Le premier frame doit être lisible**, avec un titre. | C'est la vignette sur les réseaux sociaux (warning `first_frame_empty`). |
| 12 | **Ne livre jamais sans QA mesurée** : check, grep 404, ffprobe, earshot, frames ouvertes. | Les défauts invisibles à l'œil ne se trouvent que par la mesure. |

---

## 1. Brief : tout trancher avant de produire

### À demander ou à fixer dans `BRIEF.md`
- [ ] But, public visé, plateforme (LinkedIn, Facebook, YouTube, Reels).
- [ ] **Durée cible**, en pensant au temps de lecture (voir §3).
- [ ] Format : 16:9 en 1920×1080, 9:16 en 1080×1920, ou carré.
- [ ] Voix off oui ou non. Sans voix off, **tout passe par le texte**, donc il faut encore plus de temps de lecture.
- [ ] **Appel à l'action et coordonnées.** S'il n'y en a pas, prévois un emplacement masqué (ici `#s8-contact-slot`) et signale-le dans le rapport.
- [ ] Ambiance, palette, logo ou wordmark.

### Règles de contenu d'un pitch commercial (ce projet)
- **Interdit à l'écran :** noms de modèles, d'outils ou de briques techniques, marques tierces, prix, montants en €.
- **Promesses interdites** (juridiquement ou factuellement fragiles) : « aucune donnée ne sort jamais », « installé en 5 minutes », « 100 % open source », « illimité ». Pour la conformité, écris « simplifie la conformité RGPD » et non « garantit ».
- **Seuls les chiffres vérifiés dans la source sont autorisés** (ici : 7 agents, 59 méthodes, 9 bases, 4 formats, 5 boutons, 1 commande, 28 services). Fais-en une liste blanche dans le brief et n'en invente aucun.
- **Pas d'image générée par IA** dans une démo d'IA privée : dessine en SVG (chat, chien, serveur…).
- **Pas de capture d'une interface tierce** : dessine une interface originale inspirée, pas copiée.
- Le client veut du **motion design qui raconte** (problème, solution, démo, preuves, appel à l'action), pas du texte sur un fond.

---

## 2. Structure narrative qui a marché (8 scènes)

| # | Rôle | Durée en v2 → v3 | Contenu |
|---|---|---|---|
| 1 | Accroche | 6 → 9 s | « L'IA, oui. Vos données chez les autres, non. » Données qui partent vers des nuages, tampon « NON », verrou. |
| 2 | Problème | 9 → 13,5 s | Abonnements empilés (compteur), données dispersées, alertes. |
| 3 | Solution | 7 → 10,5 s | Un serveur chez vous, une commande, « tout au même endroit ». |
| 4 | Démo | 18 → 27 s | Interface de chat illustrée : créer une image, la retoucher, produire un document. |
| 5 | Agents | 15 → 22,5 s | Orchestrateur et 7 agents métier, chiffres clés. |
| 6 | Capacités | 10 → 15 s | Voix, PDF, recherche web avec sources. |
| 7 | Confiance | 10 → 15 s | Mise à jour en une commande, retour arrière automatique. |
| 8 | Signature et appel à l'action | 10 → 15 s | « Votre IA. Chez vous. », wordmark, bouton « Demandez une démonstration ». |

**Conseil :** la scène de démo (4) est la plus longue et la plus dense. Donne-lui au moins 25 s si elle montre 3 actions.

---

## 3. Storyboard : chronométrer la lecture, pas seulement l'action

- Chaque beat a un **début et une durée en secondes**, et chaque texte un **temps d'affichage**.
- **Formule de lecture** (celle du check `craft` de HyperFrames) : `0,5 s + 0,3 s × nombre de mots`, plancher 0,4 s. Pour un message important, double-la.
- **Taille de texte :** 40 px au moins pour le texte clé. Plancher absolu 28 px (2,6 % du petit côté, ce qu'un téléphone peut lire).
- **Une idée par écran.** Si un titre et une légende se battent, déplace la légende : la légende `#s4-c4` chevauchait le titre et a dû être déplacée en bas.
- **Rien d'immobile plus de 2,5 s**, mais **un texte doit rester immobile tant qu'on le lit.** Anime le décor, pas la phrase.
- **Gros storyboard :** coupe-le en deux fichiers (`STORYBOARD-A.md` pour les scènes 1 à 4, `STORYBOARD-B.md` pour 5 à 8), sinon le sous-agent cale.
- **Les compteurs qui défilent (0→9)** déclenchent des warnings `line_unread`. C'est voulu : note-le dans `REVIEW.md`.

---

## 4. Architecture HyperFrames : le contrat de composition

Écris un `COMPOSITION-CONTRACT.md` **avant** de lancer les agents de scène. Ça a été le document le plus utile du projet.

### Règles du contrat
- Une scène = `compositions/sceneN.html`, tout dans `<template>` : `<style>`, puis la racine `<div id="sceneN" data-composition-id="sceneN" data-width="1920" data-height="1080">`, puis `<script>`.
- **Tous les ids et classes sont préfixés `sN-`** (`s4-cat`, `.s4-card`), pour rester uniques une fois les scènes assemblées.
- **Temps local** à la scène, 0 = début de la scène.
- `gsap.timeline({ paused: true })`, enregistrée sous `window.__timelines["sceneN"]`.
- **Uniquement `tl.fromTo`**, avec `immediateRender: false` sur les tweens secondaires d'un même élément.
- **Interdits :** `repeat: -1`, `Math.random`, `Date`, CDN, URL externe.
- Fixe la durée exacte de la timeline avec `tl.set({}, {}, DUREE)`.
- **Chaque scène peint son propre fond plein cadre**, pour que les cuts soient francs.
- **Pas d'audio dans les scènes** : tout l'audio est dans `index.html`, entre `<!-- AUDIO:BEGIN -->` et `<!-- AUDIO:END -->`.
- Sortie de scène animée dans les 0,25 dernières secondes. Le cut dur est assuré par les hôtes.
- GSAP est chargé une fois par `index.html` (`assets/vendor/gsap.min.js`), en local.

### Rendre le timing ajustable dès le départ (leçon de la v3)
Enregistre une **timeline parente** plutôt que `tl` directement. Changer le rythme ne demande alors qu'un chiffre :
```js
const SPEED = 1; // 1/1.5 pour ralentir ×1,5
const root = gsap.timeline({ paused: true });
root.add(tl.paused(false).timeScale(SPEED), 0);
window.__timelines["sceneN"] = root;
```
Ensuite, multiplie `data-start` et `data-duration` des hôtes dans `index.html`. Le script `tools/slow.py` fait tout ça automatiquement (voir §9).

---

## 5. Sous-agents : comment éviter qu'ils calent

**Ce qui s'est passé :** l'agent de storyboard a calé, puis 7 agents de scène sur 8 ont calé, et un agent a rendu un fichier avec un placeholder `/*SCRIPT*/`.

### Ce qui a fonctionné
1. **Une scène par sous-agent**, lancées **par vagues** (pas les 8 d'un coup).
2. **Écrire en petites passes** : styles, puis markup, puis script en 2 à 3 morceaux. Pas de fichier de 400 lignes d'un seul jet.
3. **Lecture minimale :** le contrat, le brief, et **uniquement sa section** du storyboard (`grep -n "## Scène"` puis `sed -n a,bp`). Pas de skill entière, seulement `references/format.md`.
4. **Une tâche exacte :** chemins d'entrée et de sortie, commande de vérification, rapport de 15 lignes maximum.
5. **Vérification sur disque après chaque run**, car un rapport d'agent n'est pas une preuve :
   ```bash
   grep -nE "/\*SCRIPT\*/|TODO|PLACEHOLDER" compositions/*.html
   grep -c "__timelines\[" compositions/*.html   # 1 par fichier
   grep -oE 'id="[^"]+"' compositions/sceneN.html | grep -v '"s[0-9]-\|"scene' # ids non préfixés
   ```
6. **Une scène complexe (la démo)** peut demander un agent dédié au script seul, qui travaille en 3 passes.

### Modèle
Le client avait imposé un modèle précis pour tous les agents de la pipeline. **Note-le dans le brief** et respecte-le dans chaque `sessions_spawn`.

---

## 6. Environnement et outils : les pièges rencontrés

| Problème | Symptôme | Solution |
|---|---|---|
| `npx hyperframes` bloque | Plus de 10 min sans résultat (réseau de l'hôte très lent, ~1 Ko/s) | Lancer HyperFrames dans le conteneur local `ustack-studio-video-1` via `tools/hfc.sh <slug> hf|es|sh …` |
| earshot absent de l'hôte | `command not found` | Même conteneur, mode `es`. Le Python d'earshot (avec numpy) est `/opt/venv/bin/python3` |
| Fichiers périmés dans le conteneur | Check pollué par d'anciens fichiers | `hfc.sh` vide la copie du conteneur avant chaque synchronisation (sauf `.hyperframes` et `renders`) |
| Fichiers de prévisualisation temporaires | `.preview-sceneN.html` comptés par `check` | Les mettre hors du projet ou les supprimer avant `check` |
| Téléchargement Openverse | Timeouts, fichiers de 0 octet | Petites requêtes, `curl` avec reprise (`-C -`) en boucle, puis vérifier taille et durée avec `ffprobe` |
| `check` est long | Plus de 600 étapes `craft` sur un film de 2 min, environ 5 à 10 min | `timeout 800` et sortie JSON dans un fichier |
| Calcul lourd sans garde-fou | Script de raccord musical en force brute : 15 min, 42 cœurs, encore actif après la livraison | **Toujours `timeout N`**, réduire la donnée d'abord (64 bandes au lieu de 1025 : résultat en 4 s), limiter les threads (`OMP_NUM_THREADS=1`) |
| `trash` absent de l'hôte | La règle impose `trash` | Déplacer dans un dossier `.trash-<projet>/` plutôt que `rm` |

**Durées observées :** render du film de 127,5 s en 3 min 12 s (capture logicielle sans GPU), soit environ 1,5 × la durée du film. Le check prend 5 à 10 min.

---

## 7. Son

### Musique
- Openverse, **requêtes de 2 à 4 mots** (« upbeat corporate », « motivational energetic »), licences `cc0,by`, `--min-dur` égal à la durée du film.
- Morceau retenu : « Path To Victory » d'UNIVERSFIELD, **CC BY 4.0, crédit obligatoire** dans `assets/CREDITS.md` et dans chaque post.
- **Pour allonger un morceau trop court**, ne l'étire pas (ça le désaccorde) : **répète un passage**, avec un raccord choisi par similarité spectrale et un fondu de 0,25 s (`tools/loop_music.py`). Note la modification dans les crédits, car la licence CC BY l'exige.
- Volume : `data-volume="0.55"` sur la musique sans voix off a donné -15,1 LUFS. À 0,35, on était à -18,6 LUFS, trop bas.

### Effets sonores (SFX)
- `earshot kit init --preset launch`, puis `kit render`, puis `kit check`. Il y a eu 72 prises, toutes propres, dont 54 ont été utilisées.
- **`audio/cues.json` en images (fps 30)** : chaque événement visuel a un id `sN:nom`, et l'id de la balise `<audio>` correspondante est `sfx-sN-nom`. Ce lien rend le recalage automatisable.
- Les sons ont un **décalage interne** (attaque) : le `data-start` d'un SFX vaut l'instant visuel plus un petit offset mesuré par `earshot timeline`.
- **Contrôle :** `earshot timeline <mp4> --cues audio/cues.json --detail low`. Vise 100 % à moins de 100 ms et une majorité à moins d'une image.
- **Cuts sans accent sonore :** l'outil les signale (ici 48,33 s et 63,83 s en v2). Ajoute un whoosh ou un hit.
- Ne fais pas de tween de volume dans les scènes. Utilise `data-fade-in` et `data-fade-out` sur la balise audio.

### Cibles
De -16 à -14 LUFS intégrés, et true peak ≤ -1 dBTP.

---

## 8. QA : la séquence qui ne rate rien

```bash
tools/hfc.sh <slug> hf check --json > .qa/check.json          # 0 erreur
tools/hfc.sh <slug> hf render --output renders/<slug>-vN.mp4 > renders/<slug>-vN.log 2>&1
grep -E "not found|status of 4[0-9][0-9]" renders/<slug>-vN.log # rien
ffprobe -v error -show_entries stream=codec_type,codec_name,width,height:format=duration,size -of compact=p=0 renders/<slug>-vN.mp4
tools/hfc.sh <slug> es measure renders/<slug>-vN.mp4
tools/hfc.sh <slug> es timeline renders/<slug>-vN.mp4 --cues audio/cues.json --detail low
```

**Planche contact** (une seule image à ouvrir au lieu de sept) :
```bash
for t in 7 20 48 73 94 108 124; do ffmpeg -v error -y -ss $t -i in.mp4 -frames:v 1 -vf scale=640:-1 .qa/t$t.jpg; done
ffmpeg -y -i .qa/t7.jpg -i .qa/t20.jpg … -filter_complex "xstack=inputs=7:layout=0_0|w0_0|0_h0|w0_h0|0_h0+h0|w0_h0+h0|0_h0+h0+h0:fill=black" .qa/planche.jpg
```
Ensuite, **ouvre-la vraiment** et cherche les chevauchements de texte, les textes coupés et les cadres vides. La planche v3 a révélé un titre qui passait sur des icônes en scène 2.

**Warnings acceptables s'ils sont documentés dans `REVIEW.md` :** `composition_file_too_large`, `line_unread` sur des compteurs défilants, `text_below_floor` sur du texte décoratif.

---

## 9. Modifier une vidéo existante sans tout refaire

### Ralentir ou accélérer (`tools/slow.py <projet> <K>`)
1. **Archive les sources d'abord** (`.archive/<slug>-vN-src/`).
2. Le script :
   - met chaque timeline de scène dans une timeline parente `timeScale(1/K)` ;
   - multiplie `data-start` et `data-duration` des hôtes de scène et de la racine ;
   - recale chaque SFX sur `instant visuel × K + offset d'origine`, pour que **les sons gardent leur vitesse** ;
   - multiplie les images de `cues.json`.
3. Allonge la musique (§7), relance check et render, puis la QA complète.

**Effets du ralentissement :** les mouvements vifs deviennent plus mous. Pour une vraie refonte de lisibilité, rallonge plutôt les **pauses de lecture** et garde les mouvements à leur vitesse. C'est plus de travail, mais le résultat est meilleur.

### Après tout changement de durée, mets à jour les textes de publication
- Durée annoncée (« démo en 85 secondes » devient « en 2 minutes »).
- **Chapitres YouTube** : premier à 0:00, au moins 3 chapitres, **chacun ≥ 10 s**, sinon YouTube ne les affiche pas.

---

## 10. Livraison et publication

- Livre **un MP4 avec son, avec son chemin absolu**. Une preview dans le Studio n'est pas une livraison.
- Versionne : `renders/<slug>-v1.mp4`, `-v2`, `-v3`. Ne supprime jamais une version livrée.
- Rapport : durée, dimensions, taille, LUFS et true peak (« mesuré, pas écouté »), frames vues, point faible, crédits.
- **Textes pour les réseaux** (demandés après coup, autant les préparer) :
  - Facebook : accroche, 4 à 5 bénéfices en puces, appel à l'action, hashtags.
  - YouTube : titre ≤ 70 caractères, description avec chapitres, crédit musical, 3 hashtags en fin de description (ils s'affichent au-dessus du titre), tags (500 caractères maximum), commentaire épinglé.
  - Reprends les mêmes interdits que dans la vidéo : pas de promesses fragiles, pas de prix, pas de marques.
- Vignette : prévois un frame fort (le titre de la scène 1 ou le payoff de la scène 8), ou une image 1280×720 dédiée.

---

## 11. Ce qui aurait fait gagner le plus de temps

| Gain | Action |
|---|---|
| ⏱️⏱️⏱️ | **Valider l'outillage (conteneur, earshot, réseau) avant tout**, avec un smoke test de 2 s en render. |
| ⏱️⏱️⏱️ | **Écrire le contrat de composition avant le storyboard** et lancer les scènes en petites passes dès la première vague. |
| ⏱️⏱️ | **Prévoir le temps de lecture dans le storyboard**, ce qui aurait évité la v3. |
| ⏱️⏱️ | **Fixer le volume de la musique par la mesure dès la v1**, ce qui aurait évité la v2. |
| ⏱️⏱️ | **Une timeline parente avec `SPEED`** dans chaque scène dès le départ, pour changer le rythme en une ligne. |
| ⏱️ | **Demander le contact et l'appel à l'action dès le brief.** |
| ⏱️ | **Mettre `timeout` et limiter les threads** sur tout script de calcul. |
| ⏱️ | **Une planche contact** plutôt que 7 images ouvertes une par une. |

---

## 12. Checklist finale avant de dire « fini »

- [ ] Brief : durée réaliste pour la lecture, appel à l'action et contact présents, liste blanche des chiffres.
- [ ] Storyboard : chaque texte chronométré selon la formule de lecture, au moins 40 px.
- [ ] Contrat de composition écrit, ids préfixés, timeline parente `SPEED`.
- [ ] Chaque scène vérifiée sur disque (aucun placeholder, une timeline enregistrée).
- [ ] `check --json` : 0 erreur, warnings justifiés dans `REVIEW.md`.
- [ ] Render exit 0, log sans 404 ni « not found ».
- [ ] ffprobe : une piste vidéo et une piste audio, bonnes dimensions, bonne durée.
- [ ] earshot : de -16 à -14 LUFS, ≤ -1 dBTP, cues à moins de 100 ms, aucun cut sans accent.
- [ ] Planche contact ouverte et regardée.
- [ ] `assets/CREDITS.md` à jour, modifications de la musique comprises.
- [ ] Textes de publication alignés sur la durée et les chapitres réels.
- [ ] Aucun processus de calcul laissé actif.
