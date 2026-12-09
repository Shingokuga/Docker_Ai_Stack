# Exemple de référence — code/scene8.html

> signature : raccord point vers onde, particules, phrase finale, bouton
> Projet : pitch Consulting-ai (HyperFrames 0.9.38, 1920×1080, 30 fps). **Reprends les techniques, jamais les dessins ni les textes.**

```html
<!-- EXEMPLE Consulting-ai, scene8 (signature) : raccord point vers onde, particules, phrase finale, bouton. Timeline écrite au rythme v2 puis ralentie x1,5 par la timeline parente `slow`. Reprendre le mécanisme, pas le dessin. -->
<template>
  <style>
    #scene8 { position: absolute; inset: 0; overflow: hidden; font-family: Inter, system-ui, sans-serif; color: #F8FAFC; background: #0B1020; }
    #scene8 * { box-sizing: border-box; }
    #scene8 .s8-bg { position: absolute; inset: 0; background: linear-gradient(160deg, #0B1020 0%, #121A33 100%); }
    #scene8 .s8-halo { position: absolute; border-radius: 50%; }
    #scene8 #s8-halo1 { left: -300px; top: -250px; width: 1200px; height: 1200px; background: radial-gradient(circle, rgba(99,102,241,.42) 0%, rgba(99,102,241,0) 65%); }
    #scene8 #s8-halo2 { left: 1000px; top: 380px; width: 1200px; height: 1200px; background: radial-gradient(circle, rgba(34,211,238,.28) 0%, rgba(34,211,238,0) 65%); }
    #scene8 #s8-halo3 { left: 560px; top: 140px; width: 800px; height: 800px; background: radial-gradient(circle, rgba(236,72,153,.22) 0%, rgba(236,72,153,0) 65%); opacity: 0; }
    #scene8 #s8-dots { position: absolute; left: 0; top: 0; width: 1920px; height: 1160px; background-image: radial-gradient(rgba(248,250,252,.13) 1.6px, transparent 1.8px); background-size: 48px 48px; }

    #scene8 #s8-dot { position: absolute; left: 950px; top: 530px; width: 20px; height: 20px; border-radius: 50%; background: #fff; box-shadow: 0 0 30px 8px rgba(255,255,255,.8); }
    #scene8 #s8-wave { position: absolute; left: 920px; top: 500px; width: 80px; height: 80px; border-radius: 50%; border: 5px solid rgba(255,255,255,.9); box-shadow: 0 0 40px rgba(129,140,248,.8), inset 0 0 40px rgba(129,140,248,.5); opacity: 0; }
    #scene8 #s8-parts { position: absolute; inset: 0; }
    #scene8 .s8-p { position: absolute; left: 950px; top: 530px; width: 10px; height: 10px; border-radius: 50%; opacity: 0; }

    #scene8 #s8-scene-art { position: absolute; left: 560px; top: 560px; width: 800px; height: 460px; opacity: 0; }
    #scene8 #s8-scene-art svg { width: 800px; height: 460px; overflow: visible; }
    #scene8 #s8-sglow { position: absolute; left: 1040px; top: 560px; width: 260px; height: 260px; border-radius: 50%; background: radial-gradient(circle, rgba(16,185,129,.55) 0%, rgba(16,185,129,0) 65%); opacity: 0; }

    #scene8 .s8-phrase { position: absolute; left: 0; width: 1920px; text-align: center; font-weight: 800; letter-spacing: -0.035em; line-height: 1.1; white-space: nowrap; }
    #scene8 #s8-p1 { top: 440px; font-size: 150px; }
    #scene8 #s8-p2 { top: 520px; font-size: 150px; }
    #scene8 .s8-w { display: inline-block; opacity: 0; }
    #scene8 #s8-w-ia { text-shadow: 0 0 60px rgba(99,102,241,.9); }
    #scene8 #s8-p2 .s8-w { background: linear-gradient(90deg, #22D3EE, #6366F1); -webkit-background-clip: text; background-clip: text; color: transparent; padding: 0 .06em; }

    #scene8 #s8-logo { position: absolute; left: 0; top: 400px; width: 1920px; text-align: center; opacity: 0; }
    #scene8 #s8-wm { font-size: 120px; font-weight: 800; letter-spacing: -0.04em; line-height: 1.1; white-space: nowrap; position: relative; display: inline-block; }
    #scene8 .s8-l { display: inline-block; opacity: 0; }
    #scene8 .s8-l.ai { background: linear-gradient(90deg, #22D3EE, #6366F1); -webkit-background-clip: text; background-clip: text; color: transparent; }
    #scene8 #s8-hy { color: #6366F1; text-shadow: 0 0 0 rgba(99,102,241,0); }
    #scene8 #s8-sweep { position: absolute; left: -40px; top: 0; width: 120px; height: 100%; background: linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,.55), rgba(255,255,255,0)); transform: skewX(-18deg); opacity: 0; mix-blend-mode: overlay; }
    #scene8 #s8-by { font-size: 44px; font-weight: 600; letter-spacing: .08em; color: #F59E0B; opacity: 0; margin-top: 4px; }
    #scene8 #s8-by i { display: inline-block; width: 14px; height: 14px; border-radius: 50%; background: #F59E0B; box-shadow: 0 0 18px #F59E0B; margin-right: 18px; vertical-align: middle; position: relative; top: -4px; }

    #scene8 #s8-btnwrap { position: absolute; left: 580px; top: 640px; width: 760px; height: 110px; opacity: 0; }
    #scene8 #s8-btn { position: absolute; inset: 0; border-radius: 55px; background: linear-gradient(90deg, #6366F1 0%, #EC4899 100%); box-shadow: 0 20px 60px rgba(99,102,241,.5), 0 0 0 2px rgba(255,255,255,.18) inset; overflow: hidden; display: flex; align-items: center; justify-content: center; font-size: 46px; font-weight: 800; letter-spacing: -0.01em; color: #fff; white-space: nowrap; }
    #scene8 #s8-btn-shine { position: absolute; left: -200px; top: -20px; width: 140px; height: 150px; background: linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,.6), rgba(255,255,255,0)); transform: skewX(-20deg); opacity: 0; }
    #scene8 #s8-btn-glow { position: absolute; left: 540px; top: 590px; width: 840px; height: 210px; border-radius: 105px; background: radial-gradient(ellipse, rgba(236,72,153,.5) 0%, rgba(236,72,153,0) 70%); opacity: 0; }
    #scene8 #s8-contact-slot { position: absolute; left: 410px; top: 800px; width: 1100px; height: 64px; visibility: hidden; opacity: 0; }
  </style>
  <div id="scene8" data-composition-id="scene8" data-width="1920" data-height="1080">
    <div class="s8-bg"></div>
    <div id="s8-halo1" class="s8-halo"></div>
    <div id="s8-halo2" class="s8-halo"></div>
    <div id="s8-halo3" class="s8-halo"></div>
    <div id="s8-dots"></div>
    <div id="s8-sglow"></div>
    <div id="s8-scene-art">
      <svg viewBox="0 0 800 460" fill="none" stroke="#818CF8" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
        <path id="s8-art-desk" pathLength="1" d="M20 360 H520 M60 360 V440 M480 360 V440 M20 360 V345 H520 V360" />
        <path id="s8-art-mon" pathLength="1" d="M110 345 V250 H300 V345 M205 250 V225 H175 M150 345 H260" />
        <path id="s8-art-srv" pathLength="1" d="M560 440 V210 H740 V440 Z M560 275 H740 M560 340 H740 M560 405 H740" />
        <circle id="s8-art-led" cx="710" cy="242" r="9" fill="#2A3566" stroke="none" />
        <circle id="s8-art-led2" cx="710" cy="307" r="9" fill="#2A3566" stroke="none" />
      </svg>
    </div>
    <div id="s8-parts"></div>
    <div id="s8-p1" class="s8-phrase"><span id="s8-w-votre" class="s8-w">Votre</span> <span id="s8-w-ia" class="s8-w">IA.</span></div>
    <div id="s8-p2" class="s8-phrase"><span id="s8-w-chez" class="s8-w">Chez vous.</span></div>
    <div id="s8-logo">
      <div id="s8-wm"><span class="s8-l">C</span><span class="s8-l">o</span><span class="s8-l">n</span><span class="s8-l">s</span><span class="s8-l">u</span><span class="s8-l">l</span><span class="s8-l">t</span><span class="s8-l">i</span><span class="s8-l">n</span><span class="s8-l">g</span><span id="s8-hy" class="s8-l">-</span><span class="s8-l ai">a</span><span class="s8-l ai">i</span><div id="s8-sweep"></div></div>
      <div id="s8-by"><i></i>par KM Consult</div>
    </div>
    <div id="s8-btn-glow"></div>
    <div id="s8-btnwrap"><div id="s8-btn">Demandez une démonstration<div id="s8-btn-shine"></div></div></div>
    <div id="s8-contact-slot"></div>
    <div id="s8-wave"></div>
    <div id="s8-dot"></div>
  </div>
  <script>
    const tl = gsap.timeline({ paused: true });
    const COLS = ["#22D3EE", "#EC4899", "#22D3EE", "#6366F1"];
    const NP = 24;
    const parts = document.getElementById("s8-parts");
    for (let i = 0; i < NP; i++) {
      const d = document.createElement("i");
      d.className = "s8-p";
      d.id = "s8-pt" + i;
      d.style.background = COLS[i % 4];
      d.style.boxShadow = "0 0 14px " + COLS[i % 4];
      parts.appendChild(d);
    }
    gsap.set("#s8-scene-art path", { strokeDasharray: 1, strokeDashoffset: 1 });

    // ---- transition_in : point blanc -> onde (0-0.4)
    tl.fromTo("#s8-dot", { scale: 1, opacity: 1 }, { scale: 0, opacity: 0, duration: 0.2, ease: "power2.in" }, 0.05);
    tl.fromTo("#s8-wave", { scale: 0.2, opacity: 1 }, { scale: 30, opacity: 0, duration: 0.4, ease: "power2.out" }, 0);

    // ---- 8.1 (0-2) : particules qui convergent + "Votre IA."
    for (let i = 0; i < NP; i++) {
      const a = (i / NP) * Math.PI * 2, r = 620 + (i % 3) * 140;
      tl.fromTo("#s8-pt" + i, { x: Math.cos(a) * r, y: Math.sin(a) * r * 0.62, opacity: 0, scale: 1 },
        { x: 0, y: 0, opacity: 1, scale: 0.4, duration: 0.8, ease: "power3.in", immediateRender: false }, 0.05 + (i % 4) * 0.02);
      tl.to("#s8-pt" + i, { opacity: 0, duration: 0.15, ease: "none" }, 0.85 + (i % 4) * 0.02);
    }
    tl.fromTo("#s8-w-votre", { y: 60, opacity: 0 }, { y: 0, opacity: 1, duration: 0.6, ease: "expo.out" }, 0.0);
    tl.fromTo("#s8-w-ia", { scale: 3, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.55, ease: "back.out(1.6)" }, 0.5);
    tl.fromTo("#s8-halo3", { opacity: 0, scale: 0.7 }, { opacity: 1, scale: 1, duration: 0.8, ease: "power2.out" }, 0.5);
    tl.fromTo("#s8-p1", { scale: 1 }, { scale: 1.03, duration: 0.5, yoyo: true, repeat: 1, ease: "sine.inOut" }, 1.0);

    // ---- 8.2 (2-4) : "Chez vous." + bureau / serveur
    tl.to("#s8-p1", { y: -120, opacity: 0.5, duration: 0.55, ease: "expo.out" }, 2.0);
    tl.fromTo("#s8-w-chez", { y: 90, opacity: 0, scale: 0.9 }, { y: 0, opacity: 1, scale: 1, duration: 0.6, ease: "expo.out" }, 2.0);
    tl.fromTo("#s8-scene-art", { opacity: 0, y: 30 }, { opacity: 0.55, y: 0, duration: 0.5, ease: "power2.out" }, 2.0);
    tl.to("#s8-art-desk", { strokeDashoffset: 0, duration: 0.8, ease: "power2.inOut" }, 2.1);
    tl.to("#s8-art-mon", { strokeDashoffset: 0, duration: 0.8, ease: "power2.inOut" }, 2.3);
    tl.to("#s8-art-srv", { strokeDashoffset: 0, duration: 0.9, ease: "power2.inOut" }, 2.5);
    tl.fromTo("#s8-art-led", { fill: "#2A3566" }, { fill: "#10B981", duration: 0.15, ease: "none", immediateRender: false }, 3.2);
    tl.fromTo("#s8-art-led2", { fill: "#2A3566" }, { fill: "#10B981", duration: 0.15, ease: "none", immediateRender: false }, 3.3);
    tl.fromTo("#s8-sglow", { opacity: 0, scale: 0.6 }, { opacity: 1, scale: 1, duration: 0.5, ease: "power2.out" }, 3.2);

    // ---- 8.3 (4-6) : compression, logotype lettre à lettre
    tl.to("#s8-p1", { scale: 0.7, opacity: 0, duration: 0.3, ease: "power3.in" }, 3.95);
    tl.to("#s8-p2", { scale: 0.7, opacity: 0, duration: 0.3, ease: "power3.in" }, 3.95);
    tl.to("#s8-scene-art", { opacity: 0, duration: 0.3, ease: "power2.in" }, 3.95);
    tl.to("#s8-sglow", { opacity: 0, duration: 0.3, ease: "power2.in" }, 3.95);
    tl.set("#s8-logo", { opacity: 1 }, 4.0);
    tl.fromTo("#s8-wm .s8-l", { y: 50, scale: 0.5, opacity: 0 }, { y: 0, scale: 1, opacity: 1, duration: 0.45, ease: "back.out(2)", stagger: 0.03 }, 4.0);
    tl.fromTo("#s8-hy", { textShadow: "0 0 0 rgba(99,102,241,0)" }, { textShadow: "0 0 40px rgba(99,102,241,1)", duration: 0.3, ease: "power2.out", immediateRender: false }, 4.5);
    tl.fromTo("#s8-sweep", { x: 0, opacity: 0 }, { x: 800, opacity: 1, duration: 0.6, ease: "power2.inOut" }, 4.8);
    tl.to("#s8-sweep", { opacity: 0, duration: 0.15, ease: "none" }, 5.4);
    tl.fromTo("#s8-by", { y: 24, opacity: 0 }, { y: 0, opacity: 1, duration: 0.5, ease: "expo.out" }, 4.9);

    // ---- 8.4 (6-8) : logotype remonte, bouton, pulsation, reflet
    tl.to("#s8-logo", { y: -170, scale: 0.8, duration: 0.6, ease: "expo.inOut" }, 6.0);
    tl.fromTo("#s8-btnwrap", { y: 120, opacity: 0 }, { y: 0, opacity: 1, duration: 0.6, ease: "back.out(1.5)" }, 6.0);
    tl.fromTo("#s8-btn-glow", { opacity: 0 }, { opacity: 0.8, duration: 0.6, ease: "power2.out" }, 6.2);
    tl.fromTo("#s8-btnwrap", { scale: 1 }, { scale: 1.04, duration: 0.5, yoyo: true, repeat: 3, ease: "sine.inOut", immediateRender: false }, 6.7);
    tl.fromTo("#s8-btn-shine", { x: 0, opacity: 1 }, { x: 1100, opacity: 1, duration: 0.6, ease: "power2.inOut", immediateRender: false }, 7.2);

    // ---- 8.5 (8-10) : hold animé, plan final stable (pas de fondu)
    tl.fromTo("#s8-halo1", { scale: 1 }, { scale: 1.1, duration: 1.0, yoyo: true, repeat: 1, ease: "sine.inOut", immediateRender: false }, 8.0);
    tl.fromTo("#s8-halo2", { scale: 1 }, { scale: 1.1, duration: 1.0, yoyo: true, repeat: 1, ease: "sine.inOut", immediateRender: false }, 8.0);
    tl.fromTo("#s8-halo3", { scale: 1 }, { scale: 1.12, duration: 1.0, yoyo: true, repeat: 1, ease: "sine.inOut", immediateRender: false }, 8.0);
    tl.fromTo("#s8-btnwrap", { scale: 1 }, { scale: 1.03, duration: 0.65, yoyo: true, repeat: 1, ease: "sine.inOut", immediateRender: false }, 8.7);
    tl.fromTo("#s8-btn-shine", { x: 0, opacity: 1 }, { x: 1100, opacity: 1, duration: 0.6, ease: "power2.inOut", immediateRender: false }, 9.0);
    for (let i = 0; i < NP; i++) {
      const a = (i / NP) * Math.PI * 2 + 0.3, r = 380 + (i % 4) * 150;
      const x0 = Math.cos(a) * r * 1.3, y0 = Math.sin(a) * r * 0.62;
      tl.fromTo("#s8-pt" + i, { x: x0, y: y0, opacity: 0, scale: 0.5 },
        { x: x0 + (i % 2 ? 40 : -40), y: y0 - 70, opacity: 0.7, scale: 0.6, duration: 2.0, ease: "sine.inOut", immediateRender: false }, 6.0 + (i % 6) * 0.05);
      tl.to("#s8-pt" + i, { x: x0 + (i % 2 ? 70 : -70), y: y0 - 130, duration: 2.0, ease: "sine.inOut" }, 8.0 + (i % 6) * 0.05);
    }

    tl.set({}, {}, 10);
    const slow = gsap.timeline({ paused: true });
    slow.add(tl.paused(false).timeScale(1 / 1.5), 0);
    window.__timelines['scene8'] = slow;
  </script>
</template>

```
