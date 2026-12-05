# Retours d'expérience : faire une vidéo vite et sans la refaire

Erreurs réelles de deux productions HyperFrames 0.9.38, toutes payées en heures : un pitch de 85 s refait deux fois (v2 pour le son, v3 ralentie ×1,5 pour qu'on puisse lire) et un film portrait de 30 s qui a pris un après-midi. **Lis cette skill avant d'écrire le brief**, puis reviens à la section de l'étape en cours. Si une sortie de commande contredit ce texte, la sortie gagne.

## 0. Les règles qui évitent 80 % des reprises

1. **Le temps de lecture se décide au storyboard, pas après le rendu.** Un texte reste visible au moins **0,5 s + 0,3 s par mot** (plancher 0,4 s), une phrase clé au moins 2,5 s, la dernière ligne du film au moins 2 s et figée jusqu'à la fin. Un film où le texte porte le message (sans voix off) dure **environ 1,5 fois** ce qu'on prévoit spontanément : 85 s de pitch, c'était illisible ; 127 s, lisible. `verifier_storyboard` refuse une fenêtre trop courte.
2. **Une porte = une sortie sous les yeux.** Aucun « check ok », « rendu propre », « son bon » sans la sortie de la commande. `REVIEW.md` et le rapport s'écrivent **après** la porte, avec les chiffres réels.
3. **Deux échecs de suite sur la même vérification = changer de méthode.** On ne force jamais un outil qui ne répond pas.
4. **Le check est le juge, les yeux sont le jury.** `check --json` tranche le stacking et les timings ; `apercu_video` (avant rendu) et `voir_video` (après) tranchent la lisibilité. Rien d'autre.
5. **On ne rend qu'une fois.** L'aperçu remplace le rendu d'essai ; un rendu raté rejoue toute la QA.
6. **Le son se mesure deux fois** : la source avant le rendu, puis le MP4 final. Un chiffre (LUFS, dBTP) par affirmation.
7. **Relire, pas se souvenir.** Avant toute correction : `lire_fichier_video` du fichier. Un sous-run ou une session précédente a pu réécrire le disque.
8. **Un rapport de sous-run est une affirmation.** `fichiers_video`, `lire_fichier_video`, `verifier_composition_hyperframes` avant l'étape suivante.

## 1. Brief : trancher tout ce qui bloquera plus tard

Dans `BRIEF.md`, en plus du but, du public, de la plateforme, du format et de la durée :
- **L'appel à l'action et les coordonnées** (site, e-mail, lien). Sans eux, la scène finale n'a rien d'utilisable. S'ils manquent : un emplacement prévu (ex. `#s8-contact-slot`) et une ligne dans le rapport.
- **La durée réaliste pour la lecture** (règle 0.1) : annonce-la à l'utilisateur si elle dépasse sa demande, avant de produire.
- **Une liste blanche des chiffres** tirés de la source. Aucun autre chiffre à l'écran.
- **Les interdits de contenu** : marques tierces, noms techniques, prix, promesses fragiles (« aucune donnée ne sort jamais », « installé en 5 minutes », « 100 % », « illimité ») ; écrire « simplifie la conformité », jamais « garantit ».
- **Le premier frame** porte un titre lisible : c'est la vignette sur les réseaux (`first_frame_empty` sinon).

## 2. Storyboard : chronométrer la lecture

- Chaque plan : `duration`, et chaque texte dans `reads` avec sa fenêtre : `- reads: "Dix ans déjà" (0.3-1.8s); "toujours la même flamme" (1.8-3.6s)`. `verifier_storyboard` calcule le minimum par texte.
- **Une idée par écran.** Un titre et une légende qui se battent : déplace la légende.
- **Taille** : 40 px au moins pour le texte clé, 28 px absolu (2,6 % du petit côté).
- **Rien d'immobile plus de 2,5 s, mais le texte reste immobile tant qu'on le lit** : anime le décor, pas la phrase.
- Un compteur qui défile (0→9) est illisible par nature : écris « voulu » dans son segment et note le `line_unread` dans `REVIEW.md`.
- Gros storyboard (plus de 6 plans) : deux fichiers (`STORYBOARD-A.md`, `STORYBOARD-B.md`), sinon le sous-run cale.

## 3. Contrat de composition : à écrire AVANT de lancer les scènes

`COMPOSITION-CONTRACT.md`, transmis à chaque sous-run de scène. C'est le document qui a le plus servi.

- Une scène = `compositions/scene-N.html`, tout dans `<template>` : `<style>`, la racine `<div id="sceneN" data-composition-id="sceneN" data-width=… data-height=…>`, puis `<script>`.
- **Ids et classes préfixés `sN-`** (`s4-cat`, `.s4-card`) : uniques une fois les scènes assemblées.
- Temps local à la scène (0 = début de la scène). `gsap.timeline({ paused: true })` enregistrée dans `window.__timelines["sceneN"]`, en dernier.
- **Pile d'affichage (z-index explicite, c'est lui qui compte, pas `data-track-index`)** : fond `1`, voiles de lisibilité `2`, décor `3` à `6`, **textes `20`**, voile de sortie `50`. Tout grand décor (cœur, halo, glyphe plein cadre) est placé **hors** de la boîte de chaque texte : mieux vaut déplacer le décor que marquer `data-layout-allow-occlusion`.
- **GSAP** : `fromTo` partout ; **le premier `fromTo` d'un élément garde le rendu immédiat, tous les suivants (sortie, rebond) portent `immediateRender: false`** (cause n° 1 des `gsap_repeated_fromto_without_baseline`). Jamais `tl.set(el, {opacity: 0}, 0)` pour cacher au départ (`gsap_timeline_set_initial_hide`). Jamais de `display` / `visibility` / `autoAlpha` sur un `.clip` : anime un enfant.
- Interdits : `repeat: -1`, `Math.random` non semé, `Date`, timers, CDN, URL externe.
- Durée exacte de la timeline : `tl.set({}, {}, DUREE)`.
- Chaque scène peint son propre fond plein cadre (cuts francs). Sortie animée dans les 0,25 dernières secondes, fondus de texte terminés au moins 0,1 s avant la fin du clip.
- **Pas d'audio dans les scènes** : tout l'audio est dans `index.html`.
- **Rythme réglable en un chiffre** (leçon de la v3) :
  ```js
  const SPEED = 1; // 1/1.5 pour ralentir ×1,5
  const root = gsap.timeline({ paused: true });
  root.add(tl.paused(false).timeScale(SPEED), 0);
  window.__timelines["sceneN"] = root;
  ```
  Puis multiplier `data-start` / `data-duration` des hôtes dans `index.html`. Pour une vraie reprise de lisibilité, préfère allonger les **pauses de lecture** en gardant les mouvements à leur vitesse.
- Débordements : fond zoomé ou recadré → `data-layout-allow-overflow` sur **le conteneur dans la scène** (pas sur la racine, où il ne s'applique pas) ; décor qui entre par le bord → `data-layout-allow-overflow` sur le clip, plus `data-layout-ignore` sur les glyphes purement décoratifs.
- Chemins `assets/…` sans `/` initial, y compris dans les sous-compositions ; polices locales par `@font-face` vers `assets/fonts/`.

## 4. Sous-runs : éviter qu'ils calent ou rendent un trou

Sur le pitch : le sous-run du storyboard a calé, 7 sous-runs de scène sur 8 ont calé, un a rendu un fichier avec `/*SCRIPT*/` à la place de l'animation.

- **Une scène par sous-run, lancées par vagues de 2 à 4**, pas toutes d'un coup.
- **Écriture en petites passes** : styles, puis markup, puis le script en 2 ou 3 morceaux (`ecrire_fichier_video` du fichier complet à chaque passe). Pas 400 lignes d'un jet. Une scène dense (démo) peut avoir un sous-run rien que pour son script.
- **Lecture minimale** : le contrat, le brief résumé, **sa** section du storyboard (copiée dans le prompt), une seule skill. Les sous-runs n'ont pas l'historique : palette, typos et durées sont dans le prompt.
- **Rapport de 15 lignes max**, avec les sorties brutes.
- **Contrôle sur disque après chaque vague** : `lire_fichier_video` puis `verifier_composition_hyperframes` sur chaque scène (placeholders, timeline enregistrée, cibles GSAP, baselines), puis `lint`.
- Correction de quelques lignes : toi-même, pas de sous-run.

## 5. Check : lire le rapport, pas le code de sortie

- `executer_video(projet, "hyperframes", "lint")` après chaque changement de structure ; `"check --json"` est le juge complet.
- `check` sort en **code 1 tant qu'il reste un seul avertissement** : lis le JSON, pas le code. Le rapport complet est dans `.hyperframes/artifacts/checks/<id>.json` (`lire_fichier_video`) ; l'option `--out` n'existe pas.
- **`line_unread` : avant de réécrire un timing, lis le tableau `measured` du rapport** (opacité par pas de 0,125 s), calcule la fenêtre réelle où l'opacité dépasse le seuil, et corrige une fois. Le check mesure l'opacité réelle, pas `data-duration`. Chaque itération coûte un `check --json --no-cache` complet.
- Erreurs : toutes corrigées. Avertissements : corrigés, ou gardés exprès avec la raison dans `REVIEW.md` (`first_frame_empty` sur un fondu d'ouverture voulu, `line_unread` sur un compteur, `text_below_floor` sur du texte décoratif, `composition_file_too_large`).
- Fichiers temporaires (`.preview-*.html`, candidats, WAV intermédiaires) : hors du projet ou supprimés **avant** `check`, sinon ils le polluent.

| Code d'erreur | Correction |
|---|---|
| `gsap_repeated_fromto_without_baseline` | `immediateRender: false` sur tous les `fromTo` d'un élément sauf le premier |
| `gsap_timeline_set_initial_hide` | retirer `tl.set(…, 0)` ; fromTo d'entrée ou opacité de départ en CSS |
| `text_occluded` | z-index : textes 20, décor dessous, fond 1 ; déplacer le décor |
| `container_overflow` / `canvas_overflow` | `data-layout-allow-overflow` sur le conteneur **dans** la scène |
| `line_unread` | lire `measured`, fenêtre = opacité au-dessus du seuil, pas `data-duration` |
| `first_frame_empty` | un titre visible dès le frame 0, ou l'assumer dans `REVIEW.md` |
| commande earshot refusée | seules `measure`, `beats`, `compare`, `describe`, `doctor`, `kit`, `rank`, `realness`, `sfx`, `timeline` |

## 6. Son : la recette qui tombe juste du premier coup

Cible : **−16 à −14 LUFS intégrés, true peak ≤ −1 dBTP**, mesurés sur le MP4 final.

1. **Musique** : générée (`generer_musique`, durée = film + 2 s, 2 ou 3 graines) ou Openverse, requête de 2 à 4 mots sur la **sensation** (« calm piano pulse »), pas sur le sujet ; `--min-dur` ≥ durée du film ; 2 ou 3 candidats → `earshot rank` → le meilleur → crédit dans `assets/CREDITS.md`.
2. **Normaliser la source avant le rendu** (un morceau libre est souvent à −25 / −20 LUFS) :
   - `executer_video(projet, "earshot", "measure assets/bgm/track.wav")` → LUFS réels.
   - Gain X = −13,5 − (LUFS mesurés). Cible source **≈ −13,5 LUFS** : l'encodeur AAC du rendu mange 1 à 2 LU.
   - `executer_video(projet, "ffmpeg", "-y -i assets/bgm/track.wav -af volume=<X>dB,alimiter=limit=0.708:level=false assets/bgm/track-loud.wav")` — **`level=false` est indispensable**, sinon le limiteur recompense et rien ne change.
   - Re-mesurer `track-loud.wav`, puis le mettre à la place de `track.wav` (ou pointer la balise `<audio>` dessus).
3. Après le rendu : `controler_video` (ou `earshot measure` sur le MP4). Hors cible : ±1 à 1,5 dB et re-rendre, **2 itérations au plus** ; au-delà, le morceau est trop dynamique : prends un autre candidat.
4. Repère : sans voix off, `data-volume="0.55"` a donné −15,1 LUFS, `0.35` donnait −18,6 (trop bas). Pas de tween de volume dans les scènes : `data-fade-in` / `data-fade-out` sur la balise.
5. **Morceau trop court** : ne pas l'étirer (il se désaccorde) ; répéter un passage avec un raccord et un fondu de 0,25 s, et le noter dans les crédits (CC BY l'exige).
6. **Bruitages** : peu et exacts, listés dans `audio/cues.json` (ids `sN:nom`, balise `sfx-sN-nom`) ; le `data-start` d'un bruitage = instant visuel + son attaque mesurée. Contrôle : `earshot timeline renders/<f>.mp4 --cues audio/cues.json --detail low` → 100 % à moins de 100 ms ; un cut sans accent signalé appelle un whoosh ou un hit.
7. Voix off : `voix_off`, une ligne = un fichier, la durée renvoyée fixe la durée du plan. Jamais de son généré en code.

## 7. Vérification visuelle : une passe, pas une boucle

- **Interdit** : extraire des images avec ffmpeg puis les ouvrir une à une avec `voir_image` (sur le film de 30 s : 80 appels, une image restée en cache, zéro résultat).
- Avant rendu : `apercu_video(projet)` ou `apercu_video(projet, instants="…")` (un instant par plan). Après rendu : `voir_video(projet, instants="…")`, 5 à 7 instants qui couvrent chaque plan, comparés au storyboard. Cherche : textes qui se chevauchent ou sont coupés, décor sur un texte, cadre vide.
- Deux passes qui ne montrent pas ce que tu cherches : change d'instants ou de méthode, ne répète pas.

## 8. Definition of Done et livraison

1. `check --json` : 0 erreur, avertissements gardés expliqués dans `REVIEW.md`.
2. Rendu en code 0 ; journal sans « not found » ni « status of 4xx ».
3. ffprobe : 1 piste vidéo + 1 piste audio, bonnes dimensions, bonne durée.
4. Loudness et true peak dans la cible, mesurés sur le MP4 ; cues à moins de 100 ms.
5. Images du MP4 vues à 5 à 7 instants.
6. `REVIEW.md` et `assets/CREDITS.md` à jour avec la version réellement rendue ; fichiers temporaires purgés ou listés.
7. Rapport court : durée, LUFS / TP, point faible, crédits pour le post. Une case sans sortie = « non vérifié », jamais « devrait être bon ».

Versionne (`-v1`, `-v2`…), ne supprime jamais une version livrée. Si la durée change, mets à jour les textes de publication (durée annoncée ; chapitres YouTube : premier à 0:00, au moins 3, chacun ≥ 10 s).

## 9. Ce qui fait gagner le plus de temps

| Gain | Action |
|---|---|
| ⏱️⏱️⏱️ | Temps de lecture dans le storyboard (évite la version « ralentie ») |
| ⏱️⏱️⏱️ | Contrat de composition avant les scènes, scènes en petites passes, contrôle sur disque après chaque vague |
| ⏱️⏱️ | Source musicale normalisée et mesurée avant le premier rendu (évite la version « son ») |
| ⏱️⏱️ | `measured` lu avant de toucher un timing ; `immediateRender: false` et z-index posés dès l'écriture |
| ⏱️⏱️ | Timeline parente `SPEED` dans chaque scène |
| ⏱️ | Appel à l'action et contact dans le brief |
| ⏱️ | Une passe `apercu_video` / `voir_video` au lieu d'images ouvertes une par une |

*Une prochaine vidéo contredit une règle ? Mets la règle à jour dans le dépôt (openwebui-agents/video-director/skills/retex-video), avec la preuve.*
