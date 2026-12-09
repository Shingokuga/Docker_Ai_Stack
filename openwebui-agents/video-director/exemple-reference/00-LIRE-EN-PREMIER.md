# Exemple de référence HyperFrames — à lire en premier

Cette base contient **un vrai projet réussi** : le pitch motion design « Consulting-ai » (HyperFrames 0.9.38, 1920×1080, 30 fps, sans voix off, tout dessiné en CSS/SVG, 8 scènes, 127,5 s). C'est la référence de qualité attendue pour toute vidéo HyperFrames.

## La consigne

**Reprends les mécanismes et la méthode, jamais les dessins, les textes, la marque ni l'ordre des scènes.** Une vidéo qui remplace seulement le logo est un échec. Pour un nouveau sujet, trouve SES images, SES objets et SES transformations.

## Ordre de lecture, étape par étape

| Étape | Documents | Ce que tu y prends |
|---|---|---|
| Brief | `01-INSPIRATION`, `02-GUIDE-PRODUCTION-VIDEO`, `03-BRIEF` | Les 6 mécanismes de mise en scène, les 12 règles, les défauts à ne pas reproduire, un brief complet (liste blanche des chiffres, interdits) |
| Storyboard | `04-STORYBOARD-A`, `05-STORYBOARD-B` | Le niveau de détail attendu : chaque beat chronométré, texte, mouvement, son |
| Composition | `06-COMPOSITION-CONTRACT`, puis le code de la scène la plus proche de ton besoin | Contrat commun aux scènes, technique GSAP réelle |
| Son | `13-code-cues-json`, `12-code-index-html`, `02-GUIDE` §7 | Repères son en images, balises audio, cibles LUFS |
| Contrôle | `02-GUIDE` §8 | La séquence de QA qui ne rate rien |

## Quel code lire pour quel effet

| Effet voulu | Fichier |
|---|---|
| Une image qui porte le message (objets qui partent puis se rangent) | `07-code-scene1-html` |
| Accumulation, compteur, aspiration en un point puis en ligne (bascule) | `08-code-scene2-html` (défaut connu : la phrase finale chevauche les icônes, vide le plateau AVANT d'écrire) |
| Un chiffre devenu objet (28 briques qui fusionnent en un cube) | `09-code-scene3-html` |
| Panne, échec, retour arrière ; sortie par contraction en un point | `10-code-scene7-html` |
| Raccord invisible point → onde, particules, phrase finale, bouton | `11-code-scene8-html` |
| Assemblage des scènes, balises audio, timeline parente | `12-code-index-html` |

## Correspondance des outils (le projet a été fait dans un autre environnement)

Les documents citent des commandes de l'environnement d'origine. **Ici, elles n'existent pas** : utilise tes fonctions.

| Dans les documents | Chez toi |
|---|---|
| `tools/hfc.sh <slug> hf <commande>` | `executer_video(projet, "hyperframes", "<commande>")` |
| `tools/hfc.sh <slug> es <commande>` | `executer_video(projet, "earshot", "<commande>")` |
| `ffprobe …`, `ffmpeg …` | `executer_video(projet, "ffprobe" ou "ffmpeg", "…")`, ou `controler_video` / `voir_video` |
| `hf render` | `rendre_video(projet)` |
| snapshot / `.preview-sceneN.html` | `apercu_video(projet, "1,6.5,12")` (pas de fichier temporaire dans le projet) |
| `write` / `edit` / `read` / `grep` | `ecrire_fichier_video` (fichier complet) / `lire_fichier_video` |
| `sessions_spawn` (un agent par scène) | `run_sub_agent` / `run_parallel_sub_agents` (vagues de 2 à 4) |
| `tools/slow.py`, `tools/loop_music.py`, `trash`, `timeout` | n'existent pas ici : applique le principe à la main |
| `assets/vendor/gsap.min.js` | GSAP local du projet, **jamais de CDN** |

## Ce qu'il faut retenir si tu ne lis qu'une chose

1. **Lisibilité** : 0,5 s + 0,3 s par mot pour chaque texte, ≥ 2,5 s pour une phrase clé ; texte immobile pendant sa lecture. Sans voix off, prévois ~1,5 × la durée spontanée.
2. **Transformer, pas enchaîner des diapos** : un objet se transforme en un autre ; un objet « personnage » revient d'une scène à l'autre ; les chiffres deviennent des objets.
3. **La couleur a un sens fixe** (problème, sécurité, produit, à remarquer) sur un fond constant.
4. **Montrer au lieu d'affirmer** : une démo suit un seul fil, du début à la fin.
5. **Chaque action visible a son son**, les gros cuts tombent sur la mesure.
6. **Premier frame lisible** (vignette), **appel à l'action** avec coordonnées demandées dès le brief.
7. **QA mesurée avant livraison** : check à 0 erreur, aperçu regardé, loudness entre -16 et -14 LUFS.
