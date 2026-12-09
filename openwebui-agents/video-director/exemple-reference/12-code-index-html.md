# Exemple de référence — code/index.html

> Assemblage des 8 scènes et balises audio
> Projet : pitch Consulting-ai (HyperFrames 0.9.38, 1920×1080, 30 fps). **Reprends les techniques, jamais les dessins ni les textes.**

```html
<!doctype html>
<html lang="fr">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="assets/vendor/gsap.min.js"></script>
    <style>
      :root {
        --ground: #0b1020;
        --ink: #ffffff;
        --font-display: Inter, system-ui, sans-serif;
      }
      * {
        margin: 0;
        padding: 0;
        box-sizing: border-box;
      }
      html,
      body {
        margin: 0;
        width: 1920px;
        height: 1080px;
        overflow: hidden;
        background: var(--ground);
      }
      #root {
        position: relative;
        width: 100%;
        height: 100%;
        font-family: var(--font-display);
      }
      #bg {
        position: absolute;
        inset: 0;
        background: var(--ground);
      }
    </style>
  </head>
  <body>
    <div
      id="root"
      data-composition-id="main"
      data-start="0"
      data-duration="127.5"
      data-width="1920"
      data-height="1080"
    >
      <div id="bg"></div>
      <div id="scene1" data-composition-id="scene1" data-composition-src="compositions/scene1.html" data-start="0" data-duration="9" data-track-index="1" data-width="1920" data-height="1080"></div>
      <div id="scene2" data-composition-id="scene2" data-composition-src="compositions/scene2.html" data-start="9" data-duration="13.5" data-track-index="1" data-width="1920" data-height="1080"></div>
      <div id="scene3" data-composition-id="scene3" data-composition-src="compositions/scene3.html" data-start="22.5" data-duration="10.5" data-track-index="1" data-width="1920" data-height="1080"></div>
      <div id="scene4" data-composition-id="scene4" data-composition-src="compositions/scene4.html" data-start="33" data-duration="27" data-track-index="1" data-width="1920" data-height="1080"></div>
      <div id="scene5" data-composition-id="scene5" data-composition-src="compositions/scene5.html" data-start="60" data-duration="22.5" data-track-index="1" data-width="1920" data-height="1080"></div>
      <div id="scene6" data-composition-id="scene6" data-composition-src="compositions/scene6.html" data-start="82.5" data-duration="15" data-track-index="1" data-width="1920" data-height="1080"></div>
      <div id="scene7" data-composition-id="scene7" data-composition-src="compositions/scene7.html" data-start="97.5" data-duration="15" data-track-index="1" data-width="1920" data-height="1080"></div>
      <div id="scene8" data-composition-id="scene8" data-composition-src="compositions/scene8.html" data-start="112.5" data-duration="15" data-track-index="1" data-width="1920" data-height="1080"></div>
      <!-- AUDIO:BEGIN -->
      <audio id="bgm" src="assets/bgm/track-long.wav" data-start="0" data-duration="127.5" data-media-start="0.04" data-volume="0.55" data-fade-in="0.4" data-fade-out="3" data-audio-group="music"></audio>
      <audio id="sfx-s1-docs" src="audio/kit/tick_1.wav" data-start="0" data-duration="0.059" data-volume="1.0" data-audio-group="sfx"></audio>
      <audio id="sfx-s1-ia-oui" src="audio/kit/hit_1.wav" data-start="1.5" data-duration="0.302" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s1-cut-nuage" src="audio/kit/whoosh-short_1.wav" data-start="2.906" data-duration="1.076" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s1-non-tampon" src="audio/kit/land_1.wav" data-start="4.529" data-duration="0.192" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s1-whip-gauche" src="audio/kit/whoosh-short_2.wav" data-start="5.49" data-duration="1.051" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s1-verrou" src="audio/kit/click_1.wav" data-start="7.496" data-duration="0.152" data-volume="1.0" data-audio-group="sfx"></audio>
      <audio id="sfx-s2-carte1" src="audio/kit/land_2.wav" data-start="9.029" data-duration="0.192" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s2-cartes-pile" src="audio/kit/land_3.wav" data-start="10.529" data-duration="0.192" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s2-x-utilisateurs" src="audio/kit/hit_2.wav" data-start="12" data-duration="0.302" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s2-jauge-cut" src="audio/kit/whoosh-long_1.wav" data-start="14.866" data-duration="1.05" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s2-alerte" src="audio/kit/tock_1.wav" data-start="16.488" data-duration="0.174" data-volume="0.9" data-audio-group="sfx"></audio>
      <audio id="sfx-s2-glitch" src="audio/kit/snap_1.wav" data-start="18.008" data-duration="0.262" data-volume="0.7" data-audio-group="sfx"></audio>
      <audio id="sfx-s2-boom" src="audio/kit/drop_1.wav" data-start="21" data-duration="0.345" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s2-whip-bas" src="audio/kit/whoosh-short_3.wav" data-start="22.146" data-duration="0.976" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s3-serveur" src="audio/kit/land_4.wav" data-start="22.529" data-duration="0.192" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s3-cut-terminal" src="audio/kit/whoosh-short_1.wav" data-start="23.906" data-duration="1.076" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s3-key1" src="audio/kit/key_1.wav" data-start="24.297" data-duration="0.214" data-volume="1.0" data-audio-group="sfx"></audio>
      <audio id="sfx-s3-key2" src="audio/kit/key_2.wav" data-start="24.549" data-duration="0.207" data-volume="1.0" data-audio-group="sfx"></audio>
      <audio id="sfx-s3-entree" src="audio/kit/key-return_1.wav" data-start="25.499" data-duration="0.23" data-volume="1.0" data-audio-group="sfx"></audio>
      <audio id="sfx-s3-badge" src="audio/kit/pop_1.wav" data-start="25.702" data-duration="0.2" data-volume="0.5" data-audio-group="sfx"></audio>
      <audio id="sfx-s3-vague" src="audio/kit/bell_A5.wav" data-start="27.75" data-duration="0.463" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s3-cube" src="audio/kit/hit_3.wav" data-start="30.15" data-duration="0.302" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s3-whip-droite" src="audio/kit/whoosh-short_2.wav" data-start="32.49" data-duration="1.051" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s4-clic-image" src="audio/kit/click_2.wav" data-start="37.046" data-duration="0.152" data-volume="1.0" data-audio-group="sfx"></audio>
      <audio id="sfx-s4-saisie" src="audio/kit/key_3.wav" data-start="37.499" data-duration="0.239" data-volume="1.0" data-audio-group="sfx"></audio>
      <audio id="sfx-s4-envoi" src="audio/kit/whoosh-short_3.wav" data-start="38.895" data-duration="0.976" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s4-revelation" src="audio/kit/bell_E6.wav" data-start="42" data-duration="0.441" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s4-clic-modifier" src="audio/kit/click_1.wav" data-start="45.896" data-duration="0.152" data-volume="1.0" data-audio-group="sfx"></audio>
      <audio id="sfx-s4-balayage" src="audio/kit/whoosh-short_1.wav" data-start="48.356" data-duration="1.076" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s4-clic-document" src="audio/kit/click_2.wav" data-start="56.246" data-duration="0.152" data-volume="1.0" data-audio-group="sfx"></audio>
      <audio id="sfx-s4-telecharge" src="audio/kit/click-confirm_1.wav" data-start="58.196" data-duration="0.445" data-volume="0.5" data-audio-group="sfx"></audio>
      <audio id="sfx-s4-whip-gauche" src="audio/kit/whoosh-short_2.wav" data-start="59.49" data-duration="1.051" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s5-orchestrateur" src="audio/kit/hit_1.wav" data-start="60" data-duration="0.302" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s5-specialistes" src="audio/kit/whoosh-short_3.wav" data-start="62.895" data-duration="0.976" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s5-compteur" src="audio/kit/pop_2.wav" data-start="63.302" data-duration="0.192" data-volume="0.5" data-audio-group="sfx"></audio>
      <audio id="sfx-s5-onde" src="audio/kit/land_1.wav" data-start="70.079" data-duration="0.192" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s5-sept-agents" src="audio/kit/hit_2.wav" data-start="72" data-duration="0.302" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s5-59-methodes" src="audio/kit/land_2.wav" data-start="77.429" data-duration="0.192" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s5-bases" src="audio/kit/bell_G5.wav" data-start="80.1" data-duration="0.472" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s5-raccord" src="audio/kit/whoosh-short_1.wav" data-start="81.957" data-duration="1.076" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s6-cut-pdf" src="audio/kit/land_3.wav" data-start="85.178" data-duration="0.192" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s6-globe" src="audio/kit/whoosh-short_2.wav" data-start="88.389" data-duration="1.051" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s6-sources" src="audio/kit/pop_3.wav" data-start="91.502" data-duration="0.192" data-volume="0.5" data-audio-group="sfx"></audio>
      <audio id="sfx-s6-capture" src="audio/kit/snap_2.wav" data-start="94.959" data-duration="0.266" data-volume="0.7" data-audio-group="sfx"></audio>
      <audio id="sfx-s7-entree" src="audio/kit/key-return_2.wav" data-start="99.298" data-duration="0.247" data-volume="1.0" data-audio-group="sfx"></audio>
      <audio id="sfx-s7-echec" src="audio/kit/land_4.wav" data-start="103.979" data-duration="0.192" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s7-retour-arriere" src="audio/kit/whoosh-short_3.wav" data-start="105.646" data-duration="0.976" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s7-ok" src="audio/kit/bell_C6.wav" data-start="108.45" data-duration="0.44" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s8-onde" src="audio/kit/whoosh-long_2.wav" data-start="112.334" data-duration="1.075" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s8-ia" src="audio/kit/hit_3.wav" data-start="113.25" data-duration="0.302" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s8-payoff-riser" src="audio/kit/riser_1.wav" data-start="114.781" data-duration="0.971" data-volume="0.85" data-audio-group="sfx"></audio>
      <audio id="sfx-s8-payoff-hit" src="audio/kit/drop_2.wav" data-start="115.5" data-duration="0.34" data-volume="0.6" data-audio-group="sfx"></audio>
      <audio id="sfx-s8-logo" src="audio/kit/bell_E6.wav" data-start="119.7" data-duration="0.441" data-volume="0.55" data-audio-group="sfx"></audio>
      <audio id="sfx-s8-bouton" src="audio/kit/pop_4.wav" data-start="121.502" data-duration="0.2" data-volume="0.5" data-audio-group="sfx"></audio>
      <!-- AUDIO:END -->
    </div>
    <script>
      window.__timelines = window.__timelines || {};
      window.__timelines["main"] = gsap.timeline({ paused: true });
    </script>
  </body>
</html>

```
