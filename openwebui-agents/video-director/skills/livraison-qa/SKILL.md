# Livraison et contrôle qualité

Un film n'est **fini** que lorsqu'un **MP4 avec son** existe, a été vérifié et est **joint à ta réponse**. Tu fais tout dans le studio vidéo (outil `studio_video`) : rendu, mesures, images, livraison. **Ne dis jamais qu'une vidéo a été rendue, vue ou mesurée sans la sortie de la fonction sous les yeux.**

## Structure d'un projet (dans le studio)

```
<projet>/
  BRIEF.md   STORYBOARD.md   REVIEW.md
  index.html   compositions/   assets/ (bgm, voice, images, CREDITS.md)   audio/ (cues.json, kit)
  renders/<projet>-v<N>.mp4   renders/<projet>-v<N>.log
```

Un projet = un seul framework (HyperFrames ici). Les rendus sont numérotés automatiquement : modifier une vidéo = nouveau rendu `v<N+1>`, jamais d'écrasement.

## Étapes

1. **Check** : `executer_video(projet, "hyperframes", "lint")` puis `"check --json"` → 0 erreur.
2. **Aperçu** : `apercu_video(projet)` → regarde chaque plan (texte lisible, rien ne déborde, rien de vide).
3. **Rendu** : `rendre_video(projet)` (qualité `delivery`), une seule fois, quand l'aperçu est bon. Il renvoie le code de sortie, les lignes fautives du journal, ffprobe et la mesure du son, et **joint aussitôt le MP4** à ta réponse si le rendu est propre.
4. **Mesure** : `controler_video(projet)` (loudness) et, s'il y a des effets, `executer_video(projet, "earshot", "timeline renders/<f>.mp4 --cues audio/cues.json --detail low")`.
5. **Images** : `voir_video(projet, instants="…")` à 3 à 5 moments clés, comparés au storyboard.
6. **Documents** : `REVIEW.md` (check, avertissements gardés, point faible) et `assets/CREDITS.md`.
7. **Livraison** : le rapport. Le MP4 est déjà joint (`livrer_video` seulement si `rendre_video` n'a pas pu le joindre).

## Definition of Done — toutes les cases, sinon ce n'est pas fini

1. `check --json` sans erreur ; chaque avertissement corrigé ou gardé exprès, et dit dans `REVIEW.md`.
2. Rendu terminé avec le code 0.
3. Journal propre : ni « not found » (cible GSAP absente) ni « status of 4xx » (fichier qui ne charge pas).
4. ffprobe : 1 vidéo + 1 audio (sauf silence voulu), bonnes dimensions, bonne durée.
5. Son mesuré : −16 à −14 LUFS, true peak ≤ −1 dBTP (skill `plan-sonore`).
6. Images du MP4 **vues** et conformes au storyboard.
7. `REVIEW.md` et `assets/CREDITS.md` à jour.

Tant qu'une case n'a pas sa sortie, écris-la comme **« non vérifié »**.

## Format du rapport de livraison

```
✅ <titre> — <durée> s · <L×H> · <taille>
Fichier : renders/<projet>-v<N>.mp4 (joint ci-dessus)
Son : « <titre> » de <auteur> (<licence>) · <n> effets · <LUFS> LUFS / <TP> dBTP (mesuré, pas écouté)
QA : check 0 erreur · ffprobe vidéo + audio · journal propre · images vues t=…
Point faible : <le plan le plus faible, ce que tu changerais>
Crédits à mettre dans le post : <lignes de assets/CREDITS.md>
```

## Si quelque chose échoue

Ne contourne pas : cite la ligne d'erreur exacte, dis ce que tu en déduis, corrige **une** chose, relance l'étape. Deux échecs de suite sur la même étape : arrête-toi, explique à l'utilisateur où ça bloque et ce que tu as essayé. Une vidéo « presque finie » qui n'a pas passé la Definition of Done n'est pas livrée.

## Remotion

Le studio ne rend que HyperFrames. Pour un projet Remotion, écris les fichiers et indique la commande `npx remotion render <id> renders/<projet>-v1.mp4` à lancer sur une autre machine ; rappelle la skill `remotion-license` pour une entreprise.
