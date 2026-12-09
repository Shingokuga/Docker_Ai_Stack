> **Exemple de contrat de composition**, à rédiger avant de lancer les agents de scène. Adapter scènes, durées et chemins.

# Contrat de composition — Consulting-ai pitch (8 scènes)

Film : 1920×1080, 30 fps, 85 s. Une scène = un fichier `compositions/sceneN.html` (sous-composition HyperFrames).

| Scène | Fichier | Début global | Durée | Source |
|---|---|---|---|---|
| 1 | compositions/scene1.html | 0 | 6 | STORYBOARD-A |
| 2 | compositions/scene2.html | 6 | 9 | STORYBOARD-A |
| 3 | compositions/scene3.html | 15 | 7 | STORYBOARD-A |
| 4 | compositions/scene4.html | 22 | 18 | STORYBOARD-A |
| 5 | compositions/scene5.html | 40 | 15 | STORYBOARD-B |
| 6 | compositions/scene6.html | 55 | 10 | STORYBOARD-B |
| 7 | compositions/scene7.html | 65 | 10 | STORYBOARD-B |
| 8 | compositions/scene8.html | 75 | 10 | STORYBOARD-B |

## Format du fichier (voir skills/hyperframes/references/format.md)
- Tout dans `<template>…</template>` : `<style>`, un root `<div id="sceneN" data-composition-id="sceneN" data-width="1920" data-height="1080">`, puis `<script>`.
- Id du root = `data-composition-id` = clé `window.__timelines["sceneN"]`. Root dimensionné par CSS `position:absolute; inset:0` (jamais de pixels en dur pour le root).
- **Tous les autres ids sont préfixés `sN-`** (ex. `s4-cat`), uniques sur la page assemblée. Classes préfixées aussi (`.s4-card`).
- Temps LOCAL à la scène (0 = début de la scène). Le temps du storyboard (global) moins le début de la scène = temps local. La timeline `tl` est `gsap.timeline({paused:true})`, durée totale = durée de la scène (ajoute un `tl.set({}, {}, DUREE)` si besoin pour fixer la longueur).
- Utilise `tl.fromTo` (jamais `.from`), pas de `repeat:-1`, pas de Math.random, pas de Date, pas de tween sur le volume. Éléments animés avec `class="clip"` + `data-start`/`data-duration` si la skill l'exige pour la visibilité ; sinon animation par opacité.
- GSAP est chargé par index.html (`assets/vendor/gsap.min.js`) : ne le recharge pas. Aucun CDN, aucune URL externe, aucune image distante : tout en HTML/CSS/SVG inline.
- Chaque scène peint son propre fond plein cadre (dégradé #0B1020 → #121A33, halos, grille de points) pour que les cuts soient francs ; le fond ne doit pas dépendre d'une autre scène.
- Typo : `font-family: Inter, system-ui, sans-serif` (Inter est livrée avec HyperFrames).
- **Pas d'audio dans les scènes** (musique et SFX sont ajoutés plus tard dans index.html). Ignore les lignes « SFX » du storyboard, mais cale les visuels exactement sur leurs instants.
- Règles de contenu : BRIEF.md (zéro nom technique, zéro marque tierce, pas de prix en €, uniquement les chiffres autorisés, aucune image IA). Tous les textes à l'écran sont ceux du storyboard.
- Transition de sortie : le storyboard donne le « whip »/cut final ; anime la sortie dans les dernières 0,25 s de la scène (le cut dur entre scènes est assuré par les hôtes, sans fondu).
- Qualité : mouvement riche, couleurs de la palette, jamais statique > 2,5 s. Texte lisible (≥ 40 px pour le texte clé), contraste suffisant, rien hors cadre sauf entrées/sorties voulues.

## Vérification (par scène)
`W=<workspace>/tools/hfc.sh; S=consulting-ai-pitch-demo`
- `$W $S hf lint --json` : lis uniquement les findings concernant TON fichier ; corrige les erreurs.
- Contrôle visuel : crée TEMPORAIREMENT `.preview-sceneN.html` (copie de index.html où tu montes uniquement ta scène à data-start="0" avec sa durée, root `data-composition-id="preview"`), puis `$W $S hf snapshot --help` pour la syntaxe et snapshot 3 à 4 instants clés ; lis les PNG avec `read` ; supprime ce fichier temporaire à la fin (`trash`). Ne modifie ni index.html ni les autres scènes.

## Méthode d'écriture (impératif — des runs ont calé sur de gros écrits)
1. Lis le contrat, BRIEF.md et UNIQUEMENT ta section du storyboard (`grep -n "## Scène" STORYBOARD-*.md` puis `sed -n a,bp`). Ne lis pas SKILL.md en entier : seulement `references/format.md` (déjà résumé ici).
2. Écris le fichier en 2 à 4 passes, jamais un seul `write` de plus de ~8 Ko : (a) `write` du squelette `<template>` + `<style>` + markup ; (b) `edit` pour insérer le `<script>` GSAP, beat par beat (un `edit` par groupe de beats). Après chaque passe le fichier doit rester du HTML valide.
3. Écris d'abord une version simple mais complète (tous les beats, animations basiques), vérifie, puis enrichis si le temps le permet. Un fichier valide et incomplet vaut mieux que rien.
4. Le contrôle visuel est facultatif si `hfc.sh` est lent : priorité 1 = fichier écrit + lint ; priorité 2 = 2 snapshots.
