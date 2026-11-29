# Plan sonore d'une vidéo

Règles de la maison pour la musique, les effets (SFX) et la voix d'une vidéo programmatique. Tu ne peux rien écouter ni mixer depuis le chat : tu **conçois le plan sonore**, tu écris les balises audio, et tu donnes à l'utilisateur les commandes de mesure à lancer.

## Quand y a-t-il du son ?

- Film de plus de ~15 s qui raconte quelque chose : **musique + effets sur les actions visibles**.
- Film court, simple titre ou boucle : silence ou nappe discrète, au choix du brief.
- **Voix off seulement si elle est demandée.** Sous-titres seulement si demandés ou imposés par la source.
- Un silence voulu s'écrit dans le storyboard (`sound: silence`), il ne se déduit pas.

## Interdits

- **Aucun son généré en code** : ni NumPy, ni oscillateurs, ni WebAudio. Un fichier audio existe ou il n'y a pas de son.
- **Aucune voix de synthèse dans le cloud** (ElevenLabs, OpenAI, Gemini, HeyGen, Lyria…). La voix off passe par l'outil de synthèse vocale **local** de la stack (Kokoro). S'il est absent, dis-le : pas de repli cloud.
- Pas de musique « trouvée » sans licence connue.

## Musique

1. Le **fichier fourni par l'utilisateur** d'abord.
2. Sinon une banque libre (Openverse, licences **CC0 ou CC BY** par défaut). Cherche **2 à 4 mots sur la sensation et le tempo**, pas sur le sujet (« calm piano pulse », pas le nom du produit). Une requête de 6 mots donne zéro résultat.
3. Durée du morceau ≥ durée du film. Garde **un seul** morceau.
4. **Crédit écrit** dans `assets/CREDITS.md` (titre, auteur, licence, lien) et rappelé à l'utilisateur pour la légende du post.

## Effets (SFX)

- **Peu et exacts**, calés sur ce qu'on voit : un clic sur le clic, un whoosh sur la coupe. Pas de tapis d'effets.
- Écris-les dans `audio/cues.json` : `[{ "t": 2.4, "action": "clic sur Exporter", "type": "click" }]`, `t` en secondes depuis le début du film. Le même fichier sert ensuite à vérifier que chaque effet tombe au bon moment.
- Une ambiance par film (calme, nette, minimale, lancement) : choisis-la dans le brief et garde-la sur tous les effets.

## Voix off

- Texte court, une idée par ligne, prononçable à voix haute. Une ligne = un fichier `assets/voice/l01.wav`, `l02.wav`…
- Génère-les avec l'outil de synthèse vocale de la stack, puis place chaque fichier sur le plan qu'il accompagne (`data-start` du plan + marge).

## Balises audio

**HyperFrames** (chaque `<audio>` a un `id`, sinon il est ignoré du mixage) :

```html
<audio id="bgm" src="assets/bgm/morceau.mp3" data-start="0" data-duration="30"
       data-volume="0.14" data-fade-in="1" data-fade-out="2"></audio>
<audio id="voix-1" src="assets/voice/l01.wav" data-start="1.2" data-duration="3.4" data-volume="1"></audio>
```

- `data-volume` : 1 = 0 dB. `data-fade-in` / `data-fade-out` en secondes. `data-media-start` : secondes sautées au début du fichier.
- Jamais de `crossorigin`, jamais de lecture, pause ou déplacement du média par script.

**Remotion** : composants `<Audio>` / `<Video>` avec `staticFile()` (voir la skill `remotion-markup`, fichier `audio.md`).

## Niveaux cibles

- **−16 à −14 LUFS** intégrés, **true peak ≤ −1 dBTP**.
- Musique ≈ **0,14** sous la voix (`data-volume` de la musique à 0,14 quand une voix parle).
- Les « hits » d'effets dépassent le lit sonore de **3 à 6 dB**.

## Mesurer (à lancer par l'utilisateur, sur le MP4 final)

```bash
ffmpeg -hide_banner -i renders/video-v1.mp4 -af loudnorm=I=-14:TP=-1:LRA=11:print_format=json -f null - 2>&1 | tail -n 14
```

Lis `input_i` (LUFS) et `input_tp` (true peak). **Dis toujours « mesuré, pas écouté »** : tu donnes des chiffres, tu n'as rien entendu.
