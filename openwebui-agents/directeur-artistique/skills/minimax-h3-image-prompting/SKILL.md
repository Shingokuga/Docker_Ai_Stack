# Prompts pour MiniMax H3 Image (générateur d'images de la stack)

`generer_image` (et le bouton « Image » d'Open WebUI) passent par MiniMax H3 Image sur ComfyUI. Ces règles viennent des essais faits sur la machine (photos, scène de foule, infographie), pas d'une recommandation générique. La **modification** d'image (`modifier_image`) reste sur Qwen-Image-Edit : voir la skill `qwen-image-2-1-prompting`.

## Le modèle en bref

- Distillé : **6 étapes, CFG 1**. Il n'y a **pas de prompt négatif** (il est ignoré) : on décrit ce qu'on veut voir, jamais « sans X ». Ne pas toucher aux étapes.
- Texte du prompt compris par un modèle Qwen3-VL 32B : **anglais**, en prose. Pas de balises (`[]`, `|`), pas de liste à puces, pas de mots-clés séparés par des virgules.
- Pas de gonfleurs de qualité (« masterpiece », « 8K », « ultra detailed ») : ils n'apportent rien, décris plutôt la matière, la lumière et l'objectif.
- Rendu naturellement **photo** : lumière, grain et profondeur de champ sont déjà bons. Pour un autre style (illustration, flat, 3D), le nommer dès la première phrase.

## Structure d'un bon prompt (100 à 250 mots, un seul paragraphe)

1. **Phrase d'ouverture** : support, style, sujet, décor, palette. « A warm, realistic photograph of a small neighborhood bakery in the early morning. »
2. **Chaque sujet avec sa place dans le cadre** et ce qu'il fait *avec* les autres : « at the left », « behind the counter », « hands a paper bag to the girl ». Les relations (qui tient quoi, qui donne à qui) sont respectées sur les scènes simples ; une description vague les perd.
3. **Matières et couleurs précises** : « faded indigo quilted jacket », « beige knitted cardigan », pas « a jacket ».
4. **Un cadre de lumière** : source, direction, qualité (« soft sunlight from the window on the left, shallow depth of field »). Pour la photo, ajouter l'objectif ou la hauteur de prise de vue.
5. **Phrase de clôture** sur la palette et l'ambiance.

Les personnes se décrivent par ce qui se voit : âge (une décennie ou « elderly »), cheveux, vêtements, expression. Pas de marque ni d'artiste (« dans le style de… »).

## Texte dans l'image

- **Entre guillemets doubles, dans sa langue et tel quel** : `a chalkboard sign reading "FRESH BREAD"`. L'outil envoie le prompt en JSON, aucune précaution de guillemets à prendre (la règle des guillemets simples de Qwen ne vaut pas ici).
- **3 textes courts au maximum** (1 à 3 mots, de préférence en majuscules, à l'horizontale). Mesuré : titre, sous-titre, 6 libellés, bandeau et badge d'une infographie sortent exacts ; sur une scène de rue avec trois enseignes, une est parfaite, une à moitié lisible (néon vertical), une brouillée.
- Dire où il est, sa couleur, sa taille relative : « a large bold white headline across the top reads "…" ».
- Ce qui ne doit **pas** être lu (petites lignes, fond) se déclare : « one tiny line of grey text, too small to read », sinon le modèle invente des lettres.
- Éviter le texte long, vertical ou courbe. Pour une phrase entière, vérifier le résultat avec `voir_image`.

## Nombre d'éléments

- 1 à 4 personnages et une dizaine d'objets : fidèle. À 11 personnages et une vingtaine d'éléments, des éléments disparaissent (un chat et un violon absents d'un marché de nuit). Pour une scène très chargée : **simplifier**, ou faire plusieurs images (décor, puis gros plans).
- Les détails demandés par un nombre (« three lanterns ») sont à vérifier à l'image.

## Format et taille

- `format_image` : `16:9` (bannière, vidéo), `9:16` (portrait, story), `3:2` / `2:3` (photo), `1:1` (avatar, carré), `4:3`, `21:9`.
- L'outil génère à **2 mégapixels** environ (1448² en 1:1) : ~10 s. Le modèle est natif entre 4 et 16 Mpx : pour un texte fin ou un détail petit, monter la valve `MEGAPIXELS` de l'outil (4 Mpx ≈ 14 s). Au-delà, rien n'est gagné.
- Une image à la fois : la file de ComfyUI est séquentielle (~10 à 12 s par image si l'on en demande plusieurs).

## Itérer

- Une graine fixe (`graine`) reproduit une image ; changer la graine seule donne une autre composition du même prompt : en tirer 2 ou 3 et choisir est moins coûteux que réécrire.
- Pour corriger un détail, changer une phrase du prompt (pas tout) et garder la graine.
- Toujours regarder le résultat (`voir_image`) : le générateur ne suit pas le prompt à la lettre.

## Contenu refusé

La modération des demandes est active (fonction du chat) : pas de personne réelle identifiable, pas de contenu sexuel ou violent, pas de marque ou personnage protégé copié. Reformuler plutôt qu'insister.
