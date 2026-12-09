# Exemple de référence — code/scene7.html

> confiance : mise à jour, échec, retour arrière ; sortie par contraction en un point
> Projet : pitch Consulting-ai (HyperFrames 0.9.38, 1920×1080, 30 fps). **Reprends les techniques, jamais les dessins ni les textes.**

```html
<!-- EXEMPLE Consulting-ai, scene7 (confiance) : mise à jour, échec, retour arrière ; sortie par contraction en un point. Timeline écrite au rythme v2 puis ralentie x1,5 par la timeline parente `slow`. Reprendre le mécanisme, pas le dessin. -->
<template>
  <style>
    #scene7 { position: absolute; inset: 0; overflow: hidden; font-family: Inter, system-ui, sans-serif; color: #F8FAFC; background: #0B1020; }
    #scene7 * { box-sizing: border-box; }
    #scene7 .s7-layer { position: absolute; inset: 0; }
    #scene7 #s7-bgwrap { position: absolute; inset: 0; }
    #scene7 .s7-bg { position: absolute; inset: 0; background: linear-gradient(160deg, #0B1020 0%, #121A33 100%); }
    #scene7 .s7-halo { position: absolute; border-radius: 50%; }
    #scene7 #s7-halo1 { left: -250px; top: 380px; width: 1200px; height: 1200px; background: radial-gradient(circle, rgba(16,185,129,.26) 0%, rgba(16,185,129,0) 65%); }
    #scene7 #s7-halo2 { left: 1000px; top: -320px; width: 1200px; height: 1200px; background: radial-gradient(circle, rgba(99,102,241,.32) 0%, rgba(99,102,241,0) 65%); }
    #scene7 #s7-dots { position: absolute; left: 0; top: 0; width: 1920px; height: 1160px; background-image: radial-gradient(rgba(248,250,252,.13) 1.6px, transparent 1.8px); background-size: 48px 48px; }
    #scene7 #s7-bgend { position: absolute; inset: 0; opacity: 0; background: linear-gradient(160deg, #0E5A47 0%, #2A2F8F 100%); }
    #scene7 #s7-all { position: absolute; inset: 0; transform-origin: 960px 540px; }

    #scene7 .s7-cap { position: absolute; left: 0; top: 120px; width: 1920px; text-align: center; font-size: 72px; font-weight: 800; letter-spacing: -0.02em; line-height: 1.1; opacity: 0; }
    #scene7 .s7-cap b { background: linear-gradient(90deg, #22D3EE, #10B981); -webkit-background-clip: text; background-clip: text; color: transparent; }
    #scene7 #s7-cap3 { font-size: 64px; }

    #scene7 #s7-one { position: absolute; left: 0; top: 230px; width: 1920px; text-align: center; font-size: 190px; font-weight: 900; line-height: 1; color: #22D3EE; text-shadow: 0 0 60px rgba(34,211,238,.55); opacity: 0; }
    #scene7 #s7-term { position: absolute; left: 480px; top: 470px; width: 960px; height: 130px; border-radius: 65px; background: #0F172A; border: 3px solid #22D3EE; box-shadow: 0 24px 70px rgba(0,0,0,.55), 0 0 50px rgba(34,211,238,.3); display: flex; align-items: center; padding-left: 56px; font-family: "JetBrains Mono", monospace; font-size: 52px; font-weight: 600; opacity: 0; }
    #scene7 #s7-term .s7-prompt { color: #22D3EE; margin-right: 22px; }
    #scene7 .s7-ch { display: none; color: #F8FAFC; white-space: pre; }
    #scene7 #s7-cursor { display: inline-block; width: 26px; height: 56px; margin-left: 6px; background: #22D3EE; border-radius: 3px; }
    #scene7 #s7-enter { position: absolute; right: 36px; top: 28px; width: 130px; height: 62px; border-radius: 16px; background: #1E293B; border: 2px solid rgba(34,211,238,.6); color: #22D3EE; font-size: 38px; display: flex; align-items: center; justify-content: center; opacity: .5; }

    #scene7 #s7-prog { position: absolute; inset: 0; opacity: 0; transform-origin: 960px 540px; }
    #scene7 #s7-bar { position: absolute; left: 410px; top: 506px; width: 1100px; height: 28px; border-radius: 14px; background: #1E293B; overflow: hidden; box-shadow: 0 0 40px rgba(16,185,129,.25); }
    #scene7 #s7-fill { position: absolute; left: 0; top: 0; width: 0; height: 28px; border-radius: 14px; background: #10B981; overflow: hidden; }
    #scene7 #s7-shine { position: absolute; left: 0; top: 0; width: 160px; height: 28px; background: linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,.65), rgba(255,255,255,0)); transform: translateX(-200px) skewX(-20deg); }
    #scene7 .s7-step { position: absolute; top: 590px; width: 340px; height: 84px; border-radius: 42px; background: rgba(15,23,42,.85); border: 2px solid rgba(248,250,252,.18); display: flex; align-items: center; padding-left: 20px; gap: 16px; font-size: 38px; font-weight: 700; }
    #scene7 #s7-st1 { left: 420px; } #scene7 #s7-st2 { left: 790px; } #scene7 #s7-st3 { left: 1160px; }
    #scene7 .s7-dot { width: 46px; height: 46px; border-radius: 50%; border: 3px solid rgba(248,250,252,.35); display: flex; align-items: center; justify-content: center; flex: none; }
    #scene7 .s7-dot svg { width: 28px; height: 28px; transform: scale(0); }
    #scene7 #s7-bang { position: absolute; left: 1193px; top: 380px; width: 84px; height: 84px; border-radius: 50%; background: #EF4444; color: #fff; font-size: 56px; font-weight: 900; display: flex; align-items: center; justify-content: center; box-shadow: 0 0 40px rgba(239,68,68,.6); opacity: 0; }
    #scene7 #s7-ring { position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; opacity: 0; }

    #scene7 #s7-shield { position: absolute; left: 790px; top: 120px; width: 340px; height: 400px; opacity: 0; }
    #scene7 .s7-fin { position: absolute; left: 0; width: 1920px; text-align: center; opacity: 0; }
    #scene7 #s7-fin1 { top: 590px; font-size: 84px; font-weight: 800; letter-spacing: -0.02em; }
    #scene7 #s7-fin2 { top: 700px; font-size: 56px; font-weight: 600; color: #F8FAFC; }
    #scene7 #s7-dotw { position: absolute; left: 940px; top: 520px; width: 40px; height: 40px; border-radius: 50%; background: #fff; opacity: 0; box-shadow: 0 0 40px rgba(255,255,255,.8); }
    #scene7 #s7-white { position: absolute; inset: 0; background: #F8FAFC; opacity: 1; }
  </style>
  <div id="scene7" data-composition-id="scene7" data-width="1920" data-height="1080">
    <div id="s7-bgwrap">
      <div class="s7-bg"></div>
      <div id="s7-halo1" class="s7-halo"></div>
      <div id="s7-halo2" class="s7-halo"></div>
      <div id="s7-dots"></div>
    </div>
    <div id="s7-bgend"></div>

    <div id="s7-all">
      <div id="s7-cap1" class="s7-cap">Mise à jour en <b>1</b> commande</div>
      <div id="s7-one">1</div>
      <div id="s7-term">
        <span class="s7-prompt">▸</span>
        <span class="s7-ch">m</span><span class="s7-ch">e</span><span class="s7-ch">t</span><span class="s7-ch">t</span><span class="s7-ch">r</span><span class="s7-ch">e</span><span class="s7-ch"> </span><span class="s7-ch">à</span><span class="s7-ch"> </span><span class="s7-ch">j</span><span class="s7-ch">o</span><span class="s7-ch">u</span><span class="s7-ch">r</span>
        <span id="s7-cursor"></span>
        <div id="s7-enter">↵</div>
      </div>

      <div id="s7-prog">
        <div id="s7-bar"><div id="s7-fill"><div id="s7-shine"></div></div></div>
        <div id="s7-st1" class="s7-step"><div class="s7-dot"><svg viewBox="0 0 24 24" fill="none" stroke="#10B981" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12.5l5 5L20 6.5"/></svg></div><span>Sauvegarde</span></div>
        <div id="s7-st2" class="s7-step"><div class="s7-dot"><svg viewBox="0 0 24 24" fill="none" stroke="#10B981" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12.5l5 5L20 6.5"/></svg></div><span>Nouvelle version</span></div>
        <div id="s7-st3" class="s7-step"><div class="s7-dot"><svg viewBox="0 0 24 24" fill="none" stroke="#10B981" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12.5l5 5L20 6.5"/></svg></div><span>Vérification</span></div>
        <div id="s7-bang">!</div>
      </div>

      <svg id="s7-ring" viewBox="0 0 1920 1080">
        <defs><linearGradient id="s7-rg" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#22D3EE"/><stop offset="1" stop-color="#10B981"/></linearGradient></defs>
        <path id="s7-ringp" pathLength="1" d="M1600 560 A640 215 0 1 0 320 560 A640 215 0 1 0 1600 560" fill="none" stroke="url(#s7-rg)" stroke-width="14" stroke-linecap="round" stroke-dasharray="1 1.2" stroke-dashoffset="1.1"/>
        <polygon id="s7-ringh" points="1600,520 1634,572 1566,572" fill="#10B981" opacity="0"/>
      </svg>

      <div id="s7-cap3" class="s7-cap">Et si ça se passe mal ?</div>
      <div id="s7-cap4" class="s7-cap">Retour arrière <b>automatique</b></div>

      <svg id="s7-shield" viewBox="0 0 340 400">
        <path id="s7-shp" pathLength="1" d="M170 14 L316 66 L316 190 C316 282 250 346 170 386 C90 346 24 282 24 190 L24 66 Z" fill="rgba(16,185,129,.18)" stroke="#10B981" stroke-width="12" stroke-linejoin="round" stroke-dasharray="1 1.2" stroke-dashoffset="1.1"/>
        <path id="s7-shc" pathLength="1" d="M102 200 L152 250 L246 138" fill="none" stroke="#F8FAFC" stroke-width="22" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="1 1.2" stroke-dashoffset="1.1"/>
      </svg>
      <div id="s7-fin1" class="s7-fin">Mis à jour sans risque.</div>
      <div id="s7-fin2" class="s7-fin">Votre IA reste prête.</div>
    </div>

    <div id="s7-dotw"></div>
    <div id="s7-white"></div>
  </div>
  <script>
    window.__timelines = window.__timelines || {};
    const tl = gsap.timeline({ paused: true });
    const F = (sel, a, b, at) => tl.fromTo(sel, a, Object.assign({ immediateRender: false }, b), at);

    // ambiance : halos qui dérivent (finis, linéaires)
    F("#s7-halo1", { x: 0, y: 0 }, { x: 160, y: -90, duration: 10, ease: "none" }, 0);
    F("#s7-halo2", { x: 0, y: 0 }, { x: -140, y: 100, duration: 10, ease: "none" }, 0);
    F("#s7-dots", { y: 0 }, { y: -48, duration: 10, ease: "none" }, 0);

    // entrée : fond revient #0B1020 en 0,2 s (pas de flash résiduel)
    F("#s7-white", { opacity: 1 }, { opacity: 0, duration: 0.2, ease: "power2.out" }, 0);

    // 7.1 (0,0 – 2,0) : une seule commande
    F("#s7-cap1", { y: 40, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: "expo.out" }, 0.05);
    F("#s7-one", { y: 60, scale: 0.4, opacity: 0 }, { y: 0, scale: 1, opacity: 1, duration: 0.5, ease: "back.out(1.8)" }, 0.1);
    F("#s7-one", { y: 0 }, { y: -16, duration: 0.7, yoyo: true, repeat: 1, ease: "sine.inOut" }, 0.6);
    F("#s7-term", { y: 50, scale: 0.9, opacity: 0 }, { y: 0, scale: 1, opacity: 1, duration: 0.4, ease: "back.out(1.6)" }, 0.1);
    F("#s7-cursor", { opacity: 1 }, { opacity: 0, duration: 0.12, yoyo: true, repeat: 9, ease: "steps(1)" }, 0.1);
    document.querySelectorAll("#s7-term .s7-ch").forEach((el, i) => {
      tl.set(el, { display: "inline" }, 0.3 + i / 14);
    });
    // Entrée à 1,2 : la pastille s'enfonce
    F("#s7-term", { scale: 1 }, { scale: 0.96, duration: 0.1, yoyo: true, repeat: 1, ease: "power2.out" }, 1.2);
    F("#s7-enter", { opacity: 0.5, backgroundColor: "#1E293B" }, { opacity: 1, backgroundColor: "#22D3EE", color: "#0B1020", duration: 0.1, ease: "none" }, 1.2);
    // sortie du plan 7.1
    F("#s7-cap1", { y: 0, opacity: 1 }, { y: -30, opacity: 0, duration: 0.25, ease: "power3.in" }, 1.7);
    F("#s7-one", { opacity: 1, scale: 1 }, { opacity: 0, scale: 0.6, y: -60, duration: 0.25, ease: "power3.in" }, 1.7);
    F("#s7-term", { y: 0, opacity: 1 }, { y: -70, opacity: 0, scale: 0.85, duration: 0.3, ease: "power3.in" }, 1.7);

    // 7.2 (2,0 – 4,0) : progression + 3 étapes
    F("#s7-prog", { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.35, ease: "expo.out" }, 1.95);
    F("#s7-fill", { width: 0 }, { width: 825, duration: 1.6, ease: "power1.inOut" }, 2.0);
    F("#s7-shine", { x: -200 }, { x: 900, duration: 1.6, ease: "power1.inOut" }, 2.0);
    [["#s7-st1", 2.3], ["#s7-st2", 2.9], ["#s7-st3", 3.5]].forEach(([s, t]) => {
      F(s + " .s7-dot", { backgroundColor: "rgba(16,185,129,0)", borderColor: "rgba(248,250,252,.35)" }, { backgroundColor: "rgba(16,185,129,.28)", borderColor: "#10B981", duration: 0.2, ease: "power2.out" }, t);
      F(s + " .s7-dot svg", { scale: 0 }, { scale: 1, duration: 0.35, ease: "back.out(2.2)" }, t);
      F(s, { scale: 1 }, { scale: 1.06, duration: 0.15, yoyo: true, repeat: 1, ease: "power2.out" }, t);
    });

    // 7.3 (4,0 – 5,5) : échec tendu
    F("#s7-fill", { backgroundColor: "#10B981" }, { backgroundColor: "#F59E0B", duration: 0.3, ease: "none" }, 3.7);
    F("#s7-fill", { backgroundColor: "#F59E0B" }, { backgroundColor: "#EF4444", duration: 0.3, ease: "none" }, 4.0);
    F("#s7-bar", { boxShadow: "0 0 40px rgba(16,185,129,.25)" }, { boxShadow: "0 0 60px rgba(239,68,68,.6)", duration: 0.3, ease: "none" }, 4.0);
    [8, -8, 8, -8, 0].forEach((x, i) => {
      F("#s7-prog", { x: [0, 8, -8, 8, -8][i] }, { x, duration: 0.05, ease: "none" }, 4.0 + i * 0.05);
    });
    F("#s7-bang", { scale: 2.4, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.2, ease: "power4.out" }, 4.0);
    F("#s7-bgwrap", { filter: "saturate(1)" }, { filter: "saturate(0.7)", duration: 0.3, ease: "none" }, 4.0);
    F("#s7-cap3", { y: 40, opacity: 0 }, { y: 0, opacity: 1, duration: 0.3, ease: "expo.out" }, 3.75);
    F("#s7-cap3", { opacity: 1 }, { opacity: 0, y: -20, duration: 0.1, ease: "power3.in" }, 5.45);

    // 7.4 (5,5 – 7,0) : retour arrière automatique
    F("#s7-cap4", { y: 40, opacity: 0 }, { y: 0, opacity: 1, duration: 0.4, ease: "expo.out" }, 5.5);
    F("#s7-bang", { opacity: 1, scale: 1 }, { opacity: 0, scale: 0.4, duration: 0.2, ease: "power2.in" }, 5.5);
    F("#s7-bgwrap", { filter: "saturate(0.7)" }, { filter: "saturate(1)", duration: 0.5, ease: "none" }, 5.5);
    F("#s7-ring", { opacity: 0 }, { opacity: 1, duration: 0.1, ease: "none" }, 5.5);
    F("#s7-ringp", { strokeDashoffset: 1.1 }, { strokeDashoffset: 0, duration: 0.6, ease: "power2.inOut" }, 5.5);
    F("#s7-ringh", { opacity: 0 }, { opacity: 1, duration: 0.1, ease: "none" }, 6.05);
    F("#s7-fill", { width: 825, backgroundColor: "#EF4444" }, { width: 0, backgroundColor: "#22D3EE", duration: 0.8, ease: "power2.inOut" }, 5.5);
    F("#s7-bar", { boxShadow: "0 0 60px rgba(239,68,68,.6)" }, { boxShadow: "0 0 40px rgba(34,211,238,.3)", duration: 0.4, ease: "none" }, 5.5);
    [["#s7-st3", 5.6], ["#s7-st2", 5.85], ["#s7-st1", 6.1]].forEach(([s, t]) => {
      F(s + " .s7-dot svg", { scale: 1 }, { scale: 0, duration: 0.2, ease: "power2.in" }, t);
      F(s + " .s7-dot", { backgroundColor: "rgba(16,185,129,.28)", borderColor: "#10B981" }, { backgroundColor: "rgba(16,185,129,0)", borderColor: "rgba(248,250,252,.35)", duration: 0.2, ease: "none" }, t);
    });
    F("#s7-ring", { opacity: 1 }, { opacity: 0, duration: 0.3, ease: "power2.in" }, 6.4);
    F("#s7-cap4", { y: 0, opacity: 1 }, { y: -30, opacity: 0, duration: 0.25, ease: "power3.in" }, 6.75);

    // 7.5 (7,0 – 10,0) : mis à jour sans risque
    F("#s7-fill", { width: 0, backgroundColor: "#22D3EE" }, { width: 1100, backgroundColor: "#10B981", duration: 0.4, ease: "power2.out" }, 6.7);
    F("#s7-shine", { x: -200 }, { x: 1300, duration: 0.5, ease: "power1.inOut" }, 6.7);
    [["#s7-st1", 6.8], ["#s7-st2", 6.9], ["#s7-st3", 7.0]].forEach(([s, t]) => {
      F(s + " .s7-dot", { backgroundColor: "rgba(16,185,129,0)", borderColor: "rgba(248,250,252,.35)" }, { backgroundColor: "rgba(16,185,129,.28)", borderColor: "#10B981", duration: 0.15, ease: "power2.out" }, t);
      F(s + " .s7-dot svg", { scale: 0 }, { scale: 1, duration: 0.3, ease: "back.out(2.2)" }, t);
    });
    F("#s7-prog", { y: 0, scale: 1 }, { y: 300, scale: 0.78, duration: 0.5, ease: "expo.inOut" }, 7.15);
    F("#s7-shield", { opacity: 0, scale: 0.85 }, { opacity: 1, scale: 1, duration: 0.5, ease: "back.out(2)" }, 7.0);
    F("#s7-shp", { strokeDashoffset: 1.1 }, { strokeDashoffset: 0, duration: 0.5, ease: "power2.out" }, 7.0);
    F("#s7-shc", { strokeDashoffset: 1.1 }, { strokeDashoffset: 0, duration: 0.35, ease: "power2.out" }, 7.45);
    F("#s7-shield", { y: 0 }, { y: -12, duration: 0.6, yoyo: true, repeat: 1, ease: "sine.inOut" }, 7.9);
    F("#s7-fin1", { y: 40, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: "expo.out" }, 7.2);
    // 8,6 : la 2e ligne arrive, le fond s'éclaircit vert → indigo
    F("#s7-fin1", { y: 0 }, { y: -30, duration: 0.4, ease: "power2.out" }, 8.6);
    F("#s7-fin2", { y: 40, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: "expo.out" }, 8.6);
    F("#s7-bgend", { opacity: 0 }, { opacity: 1, duration: 0.8, ease: "power1.inOut" }, 8.6);

    // sortie 9,7 – 10,0 : tout se contracte vers un point blanc central
    F("#s7-all", { scale: 1, opacity: 1 }, { scale: 0, opacity: 0, duration: 0.3, ease: "power3.in" }, 9.7);
    F("#s7-bgend", { opacity: 1 }, { opacity: 0, duration: 0.3, ease: "power3.in" }, 9.7);
    F("#s7-bgwrap", { opacity: 1 }, { opacity: 0, duration: 0.3, ease: "power3.in" }, 9.7);
    F("#s7-dotw", { opacity: 0, scale: 0.2 }, { opacity: 1, scale: 1, duration: 0.25, ease: "power3.in" }, 9.7);

    tl.set({}, {}, 10);
    const slow = gsap.timeline({ paused: true });
    slow.add(tl.paused(false).timeScale(1 / 1.5), 0);
    window.__timelines['scene7'] = slow;
  </script>
</template>

```
