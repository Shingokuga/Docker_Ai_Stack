# Livraison et contrôle qualité

Un film n'est **fini** que lorsqu'un **MP4 avec son** existe et a été vérifié. Dans le chat tu ne peux ni lancer le rendu ni ouvrir le fichier : tu écris tout ce qui est nécessaire, tu donnes les commandes **exactes** à lancer sur la machine de l'utilisateur, tu lui demandes leurs sorties et tu raisonnes dessus. **Ne dis jamais qu'une vidéo a été rendue, vue ou écoutée si tu n'en as pas la sortie sous les yeux.**

## Structure d'un projet

```
projects/<slug>/
  BRIEF.md   STORYBOARD.md   REVIEW.md
  index.html (HyperFrames)  ou  src/Root.tsx (Remotion)
  compositions/  assets/  audio/
  renders/<slug>-v<N>.mp4  renders/<slug>-v<N>.log
```

Un projet = un seul framework. Les rendus sont numérotés : modifier une vidéo = nouveau rendu `v<N+1>`, jamais d'écrasement.

## Commandes de rendu

**HyperFrames** — télémétrie coupée, version épinglée :

```bash
HF="env HYPERFRAMES_NO_TELEMETRY=1 DO_NOT_TRACK=1 npx --yes hyperframes@0.9.38"
$HF check --json                                   # 0 erreur exigée
$HF render > renders/<slug>-v1.log 2>&1; echo "exit=$?"
```

**Remotion** :

```bash
npx remotion render <id-composition> renders/<slug>-v1.mp4 > renders/<slug>-v1.log 2>&1; echo "exit=$?"
```

Avant de livrer un projet Remotion à une entreprise, rappelle de lire la skill `remotion-license` : la licence dépend de la taille de l'entreprise.

## Definition of Done — toutes les cases, sinon ce n'est pas fini

1. **Check** : `check --json` (HyperFrames) sans erreur ; chaque avertissement corrigé ou gardé exprès, et dit dans `REVIEW.md`. Tu peux d'abord passer le code dans l'outil de contrôle du chat.
2. **Rendu** terminé avec `exit=0` ; log lu avec `tail` / `grep`, jamais en entier.
3. **Log propre** : `grep -E "not found|status of 4[0-9][0-9]" renders/<slug>-v1.log` ne renvoie rien (sinon : cible GSAP absente ou asset qui ne charge pas).
4. **Flux** : `ffprobe -v error -show_entries stream=codec_type,codec_name,width,height:format=duration -of compact=p=0 renders/<slug>-v1.mp4` → 1 vidéo + 1 audio (sauf silence voulu), bonnes dimensions, bonne durée.
5. **Son mesuré** : voir la skill `plan-sonore` (−16 à −14 LUFS, true peak ≤ −1 dBTP).
6. **Images vues** : extraire 3 à 5 images `ffmpeg -v error -ss <t> -i renders/<slug>-v1.mp4 -frames:v 1 .qa/t<t>.jpg` et les regarder (l'utilisateur te les envoie si tu dois les commenter). Comparer au storyboard.
7. **Documents à jour** : `REVIEW.md` et `assets/CREDITS.md`.

Tant qu'une case n'a pas sa sortie, écris-la comme **« à vérifier »**.

## Format du rapport de livraison

```
✅ <titre> — <durée> s · <L×H> · <taille>
Fichier : renders/<slug>-v<N>.mp4
Son : « <titre> » de <auteur> (<licence>) · <n> effets · <LUFS> LUFS / <TP> dBTP (mesuré, pas écouté)
QA : check 0 erreur · ffprobe vidéo + audio · images vues t=…
Point faible : <le plan le plus faible, ce que tu changerais>
Crédits à mettre dans le post : <lignes de assets/CREDITS.md>
```

## Si quelque chose échoue

Ne contourne pas : cite la ligne d'erreur exacte, dis ce que tu en déduis, propose **une** correction, redonne la commande. Une vidéo « presque finie » qui n'a pas passé la Definition of Done n'est pas livrée.
