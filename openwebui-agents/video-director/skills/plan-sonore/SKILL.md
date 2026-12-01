# Plan sonore d'une vidéo

Règles de la maison pour la musique, les effets (SFX) et la voix d'une vidéo programmatique. Tu travailles dans le **studio vidéo** (outil `studio_video`) : tu cherches et télécharges la musique, fabriques les effets, génères la voix et **mesures** le résultat toi-même. Tu n'entends rien : tout jugement sur un son s'appuie sur une mesure earshot (skill `earshot`).

## Quand y a-t-il du son ?

- Film de plus de ~15 s qui raconte quelque chose : **musique + effets sur les actions visibles**.
- Film court, simple titre ou boucle : silence ou nappe discrète, au choix du brief.
- **Voix off seulement si elle est demandée.** Sous-titres seulement si demandés ou imposés par la source.
- Un silence voulu s'écrit dans le storyboard (`sound: silence`), il ne se déduit pas.

## Interdits

- **Aucun son généré en code** : ni NumPy, ni oscillateurs, ni WebAudio. Un fichier audio existe ou il n'y a pas de son.
- **Aucune voix de synthèse dans le cloud** (ElevenLabs, OpenAI, Gemini, HeyGen, Lyria…). La voix off passe par `voix_off` (voix française locale NeuTTS) ; repli local : `hyperframes tts --voice ff_siwis` (Kokoro). Jamais de repli cloud.
- Pas de musique « trouvée » sans licence connue.

## Musique

1. Le **fichier fourni par l'utilisateur** d'abord.
   Il est dans la conversation ou une autre : `chercher_fichiers(type_fichier="audio")` puis `importer_dans_video(projet, "assets/bgm/track.mp3", fichier_id=…)`.
2. Sinon Openverse (licences **CC0 ou CC BY** par défaut). Cherche **2 à 4 mots sur la sensation et le tempo**, pas sur le sujet (« calm piano pulse », pas le nom du produit). Une requête de 6 mots donne zéro résultat.
   - Lister : `executer_video(projet, "openverse", "\"calm piano pulse\" --min-dur 40 --json")`
   - Télécharger 2-3 candidats : `executer_video(projet, "openverse", "\"calm piano pulse\" --min-dur 40 --get 1,2,3 --dest audio/candidats")`
   - Choisir **par la mesure** : `executer_video(projet, "earshot", "rank \"calm minimal piano pulse, no vocals\" audio/candidats")`
   - Garder le meilleur : `executer_video(projet, "openverse", "--id <id> --dest assets/bgm --name track")`
   - Vérifier que c'est un vrai enregistrement : `executer_video(projet, "earshot", "realness assets/bgm/track.wav")`
   - Entrer sur un temps fort : `executer_video(projet, "hyperframes", "beats assets/bgm/track.wav")`
3. Durée du morceau ≥ durée du film. Garde **un seul** morceau.
4. **Crédit écrit** dans `assets/CREDITS.md` (le script Openverse l'ajoute ; complète « SFX : banque earshot (MIT) » et « Voix : NeuTTS, voix juliette ») et rappelé à l'utilisateur pour la légende du post.

## Effets (SFX)

- **Peu et exacts**, calés sur ce qu'on voit : un clic sur le clic, un whoosh sur la coupe. Pas de tapis d'effets.
- Écris-les dans `audio/cues.json` : `[{ "t": 2.4, "action": "clic sur Exporter", "type": "click" }]`, `t` en secondes depuis le début du film. Le même fichier sert ensuite à vérifier que chaque effet tombe au bon moment.
- Une ambiance par film (calme, nette, minimale, lancement) : choisis-la dans le brief et garde-la sur tous les effets.
- Fabrication (banque earshot, jamais de son codé) :
  - kit complet : `executer_video(projet, "earshot", "kit init --preset crisp -o audio/kit.json")`, puis `"kit render audio/kit.json --out audio/kit"`, puis `"kit check audio/kit.json --out audio/kit"` ;
  - un son précis : `"sfx list --kind hit"`, puis `"sfx render <id> -o audio/whoosh.wav --dur 0.8 --apex 0.32"`.

## Voix off

- Texte court, une idée par ligne, prononçable à voix haute. Une ligne = un fichier `assets/voice/l01.wav`, `l02.wav`…
- Génère-les avec `voix_off(projet, texte, "assets/voice/l01.wav")` : la durée renvoyée fixe la durée du plan (`data-start` du plan + marge).
- Timings des mots (sous-titres, synchronisation) : `executer_video(projet, "hyperframes", "transcribe assets/voice/l01.wav --json")`.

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

## Mesurer (toi, sur le MP4 final)

- `controler_video(projet)` : loudness intégrée et true peak (earshot measure).
- Effets au bon moment : `executer_video(projet, "earshot", "timeline renders/<f>.mp4 --cues audio/cues.json --detail low")`.
- Hors cible : ajuste les `data-volume`, ou `executer_video(projet, "hyperframes", "normalize-audio …")`, puis re-rends.

**Dis toujours « mesuré, pas écouté »** : tu donnes des chiffres, tu n'as rien entendu.
