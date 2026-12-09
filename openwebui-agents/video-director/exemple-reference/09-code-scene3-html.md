# Exemple de référence — code/scene3.html

> solution : serveur qui revient, commande tapée, 28 briques qui fusionnent en un cube
> Projet : pitch Consulting-ai (HyperFrames 0.9.38, 1920×1080, 30 fps). **Reprends les techniques, jamais les dessins ni les textes.**

```html
<!-- EXEMPLE Consulting-ai, scene3 (solution) : serveur qui revient, commande tapée, 28 briques qui fusionnent en un cube. Timeline écrite au rythme v2 puis ralentie x1,5 par la timeline parente `slow`. Reprendre le mécanisme, pas le dessin. -->
<template>
  <style>
    #scene3 { position: absolute; inset: 0; overflow: hidden; font-family: Inter, system-ui, sans-serif; color: #F8FAFC; background: #0B1020; }
    #scene3 * { box-sizing: border-box; }
    #scene3 .s3-slide { position: absolute; inset: 0; }
    #scene3 .s3-bg { position: absolute; inset: 0; background: linear-gradient(160deg, #0B1020 0%, #121A33 100%); }
    #scene3 .s3-halo { position: absolute; border-radius: 50%; }
    #scene3 #s3-halo1 { left: -300px; top: -250px; width: 1200px; height: 1200px; background: radial-gradient(circle, rgba(99,102,241,.42) 0%, rgba(99,102,241,0) 65%); }
    #scene3 #s3-halo2 { left: 1000px; top: 380px; width: 1200px; height: 1200px; background: radial-gradient(circle, rgba(34,211,238,.30) 0%, rgba(34,211,238,0) 65%); }
    #scene3 #s3-dots { position: absolute; left: 0; top: 0; width: 1920px; height: 1160px; background-image: radial-gradient(rgba(248,250,252,.13) 1.6px, transparent 1.8px); background-size: 48px 48px; }

    #scene3 #s3-title { position: absolute; left: 0; top: 70px; width: 1920px; text-align: center; font-size: 100px; font-weight: 800; letter-spacing: -0.03em; line-height: 1.1; opacity: 0; }
    #scene3 #s3-title span { background: linear-gradient(90deg, #22D3EE, #6366F1); -webkit-background-clip: text; background-clip: text; color: transparent; }

    #scene3 #s3-pulse { position: absolute; left: 660px; top: 240px; width: 600px; height: 600px; border-radius: 50%; background: radial-gradient(circle, rgba(34,211,238,.55) 0%, rgba(34,211,238,0) 65%); opacity: 0; }
    #scene3 #s3-ghalo { position: absolute; left: 610px; top: 190px; width: 700px; height: 700px; border-radius: 50%; background: radial-gradient(circle, rgba(16,185,129,.6) 0%, rgba(16,185,129,0) 65%); opacity: 0; }

    #scene3 #s3-server { position: absolute; left: 820px; top: 389px; width: 280px; height: 340px; transform-origin: 140px 170px; }
    #scene3 .s3-unit { position: absolute; left: 0; width: 280px; height: 100px; border-radius: 16px; background: linear-gradient(180deg, #232F5C 0%, #161F40 100%); border: 2px solid rgba(129,140,248,.55); box-shadow: 0 10px 30px rgba(0,0,0,.45), inset 0 2px 0 rgba(255,255,255,.12); }
    #scene3 #s3-u1 { top: 0; } #scene3 #s3-u2 { top: 112px; } #scene3 #s3-u3 { top: 224px; }
    #scene3 .s3-vent { position: absolute; left: 20px; top: 26px; width: 130px; height: 46px; border-radius: 8px; background: repeating-linear-gradient(90deg, #070A18 0 8px, #1C2650 8px 14px); }
    #scene3 .s3-led { position: absolute; top: 40px; width: 18px; height: 18px; border-radius: 50%; background: #2A3566; box-shadow: none; }
    #scene3 .s3-led.a { left: 176px; } #scene3 .s3-led.b { left: 204px; } #scene3 .s3-led.c { left: 232px; }
    #scene3 #s3-foot { position: absolute; left: 30px; top: 330px; width: 220px; height: 10px; border-radius: 5px; background: rgba(0,0,0,.5); filter: blur(4px); }

    #scene3 #s3-term { position: absolute; left: 510px; top: 600px; width: 900px; height: 330px; border-radius: 22px; background: #05070F; border: 2px solid rgba(99,102,241,.7); box-shadow: 0 30px 90px rgba(0,0,0,.65), 0 0 60px rgba(99,102,241,.35); transform-origin: 0 330px; opacity: 0; overflow: hidden; }
    #scene3 .s3-bar { position: absolute; left: 0; top: 0; width: 900px; height: 58px; background: #0D1226; border-bottom: 1px solid rgba(255,255,255,.08); }
    #scene3 .s3-dot { position: absolute; top: 20px; width: 18px; height: 18px; border-radius: 50%; }
    #scene3 .s3-term-body { position: absolute; left: 44px; top: 96px; width: 820px; font-family: "DejaVu Sans Mono", "Liberation Mono", Menlo, monospace; font-size: 46px; line-height: 1.5; white-space: nowrap; }
    #scene3 .s3-prompt { color: #22D3EE; margin-right: 22px; font-weight: 700; }
    #scene3 .s3-ch { display: none; }
    #scene3 #s3-cur { display: inline-block; width: 26px; height: 50px; margin-left: 2px; vertical-align: -8px; background: #F8FAFC; }
    #scene3 #s3-ok { color: #10B981; font-weight: 700; opacity: 0; }
    #scene3 #s3-badge { position: absolute; left: 1190px; top: 520px; padding: 12px 34px; border-radius: 40px; background: #F59E0B; color: #1A1204; font-size: 46px; font-weight: 800; letter-spacing: -0.01em; box-shadow: 0 10px 40px rgba(245,158,11,.5); opacity: 0; transform-origin: 50% 50%; }

    #scene3 #s3-count { position: absolute; left: 0; top: 70px; width: 1920px; text-align: center; font-size: 210px; font-weight: 800; line-height: 1; color: #22D3EE; letter-spacing: -0.04em; text-shadow: 0 0 60px rgba(34,211,238,.55); opacity: 0; }
    #scene3 #s3-label { position: absolute; left: 0; top: 790px; width: 1920px; height: 80px; overflow: hidden; text-align: center; font-size: 62px; font-weight: 700; letter-spacing: -0.01em; opacity: 0; }
    #scene3 .s3-lt { position: absolute; left: 0; top: 0; width: 1920px; line-height: 80px; }
    #scene3 #s3-lt2 { color: #22D3EE; }

    #scene3 #s3-gridwrap { position: absolute; left: 576px; top: 320px; width: 768px; height: 360px; }
    #scene3 #s3-grid { position: absolute; inset: 0; display: grid; grid-template-columns: repeat(7, 96px); grid-template-rows: repeat(4, 96px); gap: 16px; }
    #scene3 .s3-b { width: 96px; height: 96px; border-radius: 14px; opacity: 0; }
    #scene3 .s3-b:nth-child(6n+1) { background: linear-gradient(135deg, #818CF8, #6366F1); box-shadow: 0 0 22px rgba(99,102,241,.6); }
    #scene3 .s3-b:nth-child(6n+2) { background: linear-gradient(135deg, #67E8F9, #22D3EE); box-shadow: 0 0 22px rgba(34,211,238,.6); }
    #scene3 .s3-b:nth-child(6n+3) { background: linear-gradient(135deg, #F472B6, #EC4899); box-shadow: 0 0 22px rgba(236,72,153,.6); }
    #scene3 .s3-b:nth-child(6n+4) { background: linear-gradient(135deg, #FBBF24, #F59E0B); box-shadow: 0 0 22px rgba(245,158,11,.6); }
    #scene3 .s3-b:nth-child(6n+5) { background: linear-gradient(135deg, #34D399, #10B981); box-shadow: 0 0 22px rgba(16,185,129,.6); }
    #scene3 .s3-b:nth-child(6n+6) { background: linear-gradient(135deg, #F8FAFC, #CBD5E1); box-shadow: 0 0 22px rgba(248,250,252,.5); }
    #scene3 #s3-wave { position: absolute; left: 0; top: -40px; width: 120px; height: 440px; background: linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,.6), rgba(255,255,255,0)); transform: skewX(-20deg); opacity: 0; }
    #scene3 #s3-wavebox { position: absolute; left: 576px; top: 320px; width: 768px; height: 360px; overflow: hidden; pointer-events: none; }

    #scene3 #s3-cube { position: absolute; left: 875px; top: 415px; width: 170px; height: 170px; border-radius: 44px; background: linear-gradient(135deg, #6366F1 0%, #22D3EE 100%); box-shadow: 0 0 70px rgba(99,102,241,.75), 0 0 150px rgba(34,211,238,.4), inset 0 4px 0 rgba(255,255,255,.35); opacity: 0; }
    #scene3 #s3-cube i { position: absolute; left: 34px; top: 34px; width: 102px; height: 102px; border-radius: 28px; border: 5px solid rgba(255,255,255,.75); }
    #scene3 #s3-shock { position: absolute; left: 860px; top: 400px; width: 200px; height: 200px; border-radius: 50%; border: 8px solid #22D3EE; opacity: 0; }

    #scene3 #s3-logo { position: absolute; left: 0; top: 815px; width: 1920px; text-align: center; opacity: 0; }
    #scene3 #s3-wm { font-size: 112px; font-weight: 800; letter-spacing: -0.04em; line-height: 1.1; }
    #scene3 #s3-wm span { background: linear-gradient(90deg, #22D3EE, #6366F1); -webkit-background-clip: text; background-clip: text; color: transparent; }
    #scene3 #s3-by { font-size: 42px; font-weight: 600; letter-spacing: .08em; color: rgba(248,250,252,.78); }
    #scene3 #s3-flash { position: absolute; inset: 0; background: #fff; opacity: 0; }
  </style>
  <div id="scene3" data-composition-id="scene3" data-width="1920" data-height="1080">
    <div id="s3-slide" class="s3-slide">
      <div class="s3-bg"></div>
      <div id="s3-halo1" class="s3-halo"></div>
      <div id="s3-halo2" class="s3-halo"></div>
      <div id="s3-dots"></div>
      <div id="s3-title">Une IA complète.<br><span>Chez vous.</span></div>
      <div id="s3-pulse"></div>
      <div id="s3-ghalo"></div>
      <div id="s3-server"><div id="s3-foot"></div>
        <div id="s3-u1" class="s3-unit"><div class="s3-vent"></div><i id="s3-led1a" class="s3-led a"></i><i id="s3-led1b" class="s3-led b"></i><i id="s3-led1c" class="s3-led c"></i></div>
        <div id="s3-u2" class="s3-unit"><div class="s3-vent"></div><i id="s3-led2a" class="s3-led a"></i><i id="s3-led2b" class="s3-led b"></i><i id="s3-led2c" class="s3-led c"></i></div>
        <div id="s3-u3" class="s3-unit"><div class="s3-vent"></div><i id="s3-led3a" class="s3-led a"></i><i id="s3-led3b" class="s3-led b"></i><i id="s3-led3c" class="s3-led c"></i></div>
      </div>
      <div id="s3-term">
        <div class="s3-bar"><i class="s3-dot" style="left:24px;background:#EC4899"></i><i class="s3-dot" style="left:56px;background:#F59E0B"></i><i class="s3-dot" style="left:88px;background:#10B981"></i></div>
        <div class="s3-term-body">
          <div><span class="s3-prompt">›</span><span id="s3-ch1" class="s3-ch">i</span><span id="s3-ch2" class="s3-ch">n</span><span id="s3-ch3" class="s3-ch">s</span><span id="s3-ch4" class="s3-ch">t</span><span id="s3-ch5" class="s3-ch">a</span><span id="s3-ch6" class="s3-ch">l</span><span id="s3-ch7" class="s3-ch">l</span><span id="s3-ch8" class="s3-ch">e</span><span id="s3-ch9" class="s3-ch">r</span><span id="s3-ch10" class="s3-ch">-</span><span id="s3-ch11" class="s3-ch">m</span><span id="s3-ch12" class="s3-ch">o</span><span id="s3-ch13" class="s3-ch">n</span><span id="s3-ch14" class="s3-ch">-</span><span id="s3-ch15" class="s3-ch">i</span><span id="s3-ch16" class="s3-ch">a</span><i id="s3-cur"></i></div>
          <div id="s3-ok">✓ Prêt</div>
        </div>
      </div>
      <div id="s3-badge">1 commande</div>
      <div id="s3-count">0</div>
      <div id="s3-gridwrap">
        <div id="s3-grid">
          <i id="s3-b1" class="s3-b"></i>
          <i id="s3-b2" class="s3-b"></i>
          <i id="s3-b3" class="s3-b"></i>
          <i id="s3-b4" class="s3-b"></i>
          <i id="s3-b5" class="s3-b"></i>
          <i id="s3-b6" class="s3-b"></i>
          <i id="s3-b7" class="s3-b"></i>
          <i id="s3-b8" class="s3-b"></i>
          <i id="s3-b9" class="s3-b"></i>
          <i id="s3-b10" class="s3-b"></i>
          <i id="s3-b11" class="s3-b"></i>
          <i id="s3-b12" class="s3-b"></i>
          <i id="s3-b13" class="s3-b"></i>
          <i id="s3-b14" class="s3-b"></i>
          <i id="s3-b15" class="s3-b"></i>
          <i id="s3-b16" class="s3-b"></i>
          <i id="s3-b17" class="s3-b"></i>
          <i id="s3-b18" class="s3-b"></i>
          <i id="s3-b19" class="s3-b"></i>
          <i id="s3-b20" class="s3-b"></i>
          <i id="s3-b21" class="s3-b"></i>
          <i id="s3-b22" class="s3-b"></i>
          <i id="s3-b23" class="s3-b"></i>
          <i id="s3-b24" class="s3-b"></i>
          <i id="s3-b25" class="s3-b"></i>
          <i id="s3-b26" class="s3-b"></i>
          <i id="s3-b27" class="s3-b"></i>
          <i id="s3-b28" class="s3-b"></i>
        </div>
      </div>
      <div id="s3-wavebox"><div id="s3-wave"></div></div>
      <div id="s3-shock"></div>
      <div id="s3-cube"><i></i></div>
      <div id="s3-label"><div id="s3-lt1" class="s3-lt">services assemblés</div><div id="s3-lt2" class="s3-lt">seule IA</div></div>
      <div id="s3-logo"><div id="s3-wm">Consulting<span>-ai</span></div><div id="s3-by">par KM Consult</div></div>
      <div id="s3-flash"></div>
    </div>
  </div>
  <script>
    const tl = gsap.timeline({ paused: true });
    const IR = { immediateRender: false };

    // ---- fond vivant (toute la scène)
    tl.fromTo("#s3-dots", { y: 0 }, { y: -40, duration: 7, ease: "none" }, 0);
    tl.fromTo("#s3-halo1", { x: 0, y: 0 }, { x: 120, y: 70, duration: 7, ease: "sine.inOut" }, 0);
    tl.fromTo("#s3-halo2", { x: 0, y: 0 }, { x: -140, y: -80, duration: 7, ease: "sine.inOut" }, 0);

    // ---- 0-1 : le serveur tombe, LED en cascade, halo, titre
    tl.fromTo("#s3-server", { y: -900, scale: 1.3 }, { y: 0, scale: 1.3, duration: 0.9, ease: "bounce.out" }, 0);
    const leds = ["1a", "1b", "1c", "2a", "2b", "2c", "3a", "3b", "3c"];
    leds.forEach((k, i) => {
      tl.fromTo("#s3-led" + k, { backgroundColor: "#2A3566", boxShadow: "0 0 0 rgba(34,211,238,0)" }, { backgroundColor: i % 3 === 2 ? "#F59E0B" : "#22D3EE", boxShadow: i % 3 === 2 ? "0 0 18px #F59E0B" : "0 0 18px #22D3EE", duration: 0.12, ease: "power2.out" }, 0.45 + i * 0.08);
    });
    tl.fromTo("#s3-pulse", { opacity: 0, scale: 0.6 }, { opacity: 1, scale: 1.1, duration: 0.35, ease: "power2.out" }, 0.75);
    tl.fromTo("#s3-pulse", { opacity: 1 }, { opacity: 0.25, duration: 0.5, ease: "power2.in", immediateRender: false }, 1.1);
    tl.fromTo("#s3-title", { y: 70, opacity: 0 }, { y: 0, opacity: 1, duration: 0.5, ease: "expo.out" }, 0.1);
    tl.fromTo("#s3-title", { y: 0, opacity: 1 }, { y: -40, opacity: 0, duration: 0.15, ease: "power3.in", immediateRender: false }, 2.35);

    // ---- 1-2,5 : terminal, commande tapée, Entrée
    tl.fromTo("#s3-term", { y: 380, opacity: 0, scale: 1, x: 0 }, { y: 0, opacity: 1, duration: 0.3, ease: "power3.out" }, 1.0);
    for (let k = 0; k < 16; k++) tl.set("#s3-ch" + (k + 1), { display: "inline" }, 1.15 + k * 0.05);
    tl.set("#s3-cur", { opacity: 0 }, 1.1);
    tl.set("#s3-cur", { opacity: 1 }, 1.15);
    tl.set("#s3-cur", { opacity: 0 }, 2.0);
    tl.fromTo("#s3-flash", { opacity: 0 }, { opacity: 0.5, duration: 0.03, ease: "none" }, 2.0);
    tl.fromTo("#s3-flash", { opacity: 0.5 }, { opacity: 0, duration: 0.07, ease: "none", immediateRender: false }, 2.03);
    tl.fromTo("#s3-ok", { y: 34, opacity: 0 }, { y: 0, opacity: 1, duration: 0.2, ease: "power3.out" }, 2.0);
    tl.fromTo("#s3-badge", { scale: 0, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.35, ease: "back.out(1.7)" }, 2.1);
    tl.fromTo("#s3-term", { scale: 1, x: 0, y: 0 }, { scale: 0.62, x: -450, y: 80, duration: 0.4, ease: "power3.inOut", immediateRender: false }, 2.5);
    tl.fromTo("#s3-badge", { x: 0, y: 0, scale: 1 }, { x: -1100, y: 215, scale: 0.7, duration: 0.4, ease: "power3.inOut", immediateRender: false }, 2.5);
    tl.fromTo("#s3-server", { opacity: 1, scale: 1.3 }, { opacity: 0.15, scale: 1, duration: 0.3, ease: "power3.out", immediateRender: false }, 2.5);

    // ---- 2,5-4,5 : 28 briques arrivent des 4 bords, compteur 0 -> 28
    tl.fromTo("#s3-count", { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.25, ease: "expo.out" }, 2.5);
    tl.set("#s3-lt2", { y: 80 }, 0);
    tl.fromTo("#s3-label", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.4, ease: "expo.out" }, 3.2);
    for (let i = 0; i < 28; i++) {
      const r = Math.floor(i / 7), c = i % 7, e = i % 4;
      const ox = e === 0 ? -1400 : e === 1 ? 1400 : (c - 3) * 200;
      const oy = e === 2 ? -900 : e === 3 ? 900 : (r - 1.5) * 200;
      const rot = (i % 2 ? 1 : -1) * (60 + 15 * (i % 3));
      tl.fromTo("#s3-b" + (i + 1), { x: ox, y: oy, rotation: rot, scale: 0.6, opacity: 0 }, { x: 0, y: 0, rotation: 0, scale: 1, opacity: 1, duration: 0.5, ease: "back.out(1.4)" }, 2.5 + i * 0.05);
      // vague diagonale (3,5)
      tl.fromTo("#s3-b" + (i + 1), { filter: "brightness(1)" }, { filter: "brightness(2.2)", duration: 0.12, yoyo: true, repeat: 1, ease: "power1.inOut", immediateRender: false }, 3.5 + (r + c) * 0.04);
    }
    tl.fromTo("#s3-wave", { x: -200, opacity: 1 }, { x: 900, opacity: 1, duration: 0.5, ease: "power1.inOut" }, 3.5);
    tl.set("#s3-wave", { opacity: 0 }, 4.0);
    tl.fromTo("#s3-count", { scale: 1 }, { scale: 1.12, duration: 0.15, yoyo: true, repeat: 1, ease: "power2.out", immediateRender: false }, 3.95);

    // compteur déterministe : 0->28 (2,55-3,95), 28->1 (4,5-5,1)
    const cnt = { p: 0 };
    const cEl = document.querySelector("#s3-count");
    tl.fromTo(cnt, { p: 0 }, { p: 1, duration: 7, ease: "none", onUpdate: () => {
      const t = cnt.p * 7;
      let v = 0;
      if (t >= 5.1) v = 1;
      else if (t >= 4.5) { const u = (t - 4.5) / 0.6; v = 28 - 27 * (u * u * (3 - 2 * u)); }
      else if (t >= 3.95) v = 28;
      else if (t >= 2.55) v = 28 * (t - 2.55) / 1.4;
      cEl.textContent = String(Math.round(v));
    } }, 0);

    // ---- 4,5-6 : convergence, cube, onde de choc, "1 seule IA"
    for (let i = 0; i < 28; i++) {
      const r = Math.floor(i / 7), c = i % 7;
      tl.fromTo("#s3-b" + (i + 1), { x: 0, y: 0, scale: 1, rotation: 0 }, { x: (3 - c) * 112, y: (1.5 - r) * 112, scale: 0.35, rotation: (i % 2 ? 90 : -90), duration: 0.6, ease: "power3.inOut", immediateRender: false }, 4.5);
      tl.fromTo("#s3-b" + (i + 1), { opacity: 1 }, { opacity: 0, duration: 0.05, ease: "none", immediateRender: false }, 5.1);
    }
    tl.fromTo("#s3-lt1", { y: 0 }, { y: -80, duration: 0.3, ease: "power3.inOut", immediateRender: false }, 4.5);
    tl.fromTo("#s3-lt2", { y: 80 }, { y: 0, duration: 0.3, ease: "power3.inOut", immediateRender: false }, 4.5);
    tl.fromTo("#s3-cube", { opacity: 0, scale: 0.3, rotation: -45 }, { opacity: 1, scale: 1, rotation: 0, duration: 0.4, ease: "back.out(1.7)" }, 5.0);
    tl.fromTo("#s3-shock", { opacity: 0.9, scale: 0.5 }, { opacity: 0, scale: 8, duration: 0.7, ease: "power2.out" }, 5.1);
    tl.fromTo("#s3-count", { scale: 1 }, { scale: 1.15, duration: 0.12, yoyo: true, repeat: 1, ease: "power2.out", immediateRender: false }, 5.1);
    tl.fromTo("#s3-count", { opacity: 1 }, { opacity: 0, duration: 0.2, ease: "power2.in", immediateRender: false }, 5.45);
    tl.fromTo("#s3-label", { opacity: 1 }, { opacity: 0, duration: 0.2, ease: "power2.in", immediateRender: false }, 5.45);
    tl.fromTo("#s3-term", { opacity: 1 }, { opacity: 0.6, duration: 0.3, ease: "power2.out", immediateRender: false }, 5.3);
    tl.fromTo("#s3-badge", { opacity: 1 }, { opacity: 0.6, duration: 0.3, ease: "power2.out", immediateRender: false }, 5.3);

    // ---- 6-7 : le cube se pose, le serveur s'allume, logotype, whip
    tl.fromTo("#s3-server", { opacity: 0.15, scale: 1 }, { opacity: 1, scale: 1.3, duration: 0.35, ease: "power3.out", immediateRender: false }, 5.55);
    tl.fromTo("#s3-cube", { y: 0, scale: 1 }, { y: -223, scale: 0.8, duration: 0.35, ease: "power3.inOut", immediateRender: false }, 5.65);
    tl.fromTo("#s3-cube", { scaleY: 0.8 }, { scaleY: 0.68, duration: 0.08, yoyo: true, repeat: 1, ease: "power2.out", immediateRender: false }, 6.0);
    tl.fromTo("#s3-ghalo", { opacity: 0, scale: 0.7 }, { opacity: 1, scale: 1, duration: 0.35, ease: "power2.out" }, 6.0);
    leds.forEach((k, i) => {
      tl.fromTo("#s3-led" + k, { backgroundColor: i % 3 === 2 ? "#F59E0B" : "#22D3EE" }, { backgroundColor: "#10B981", boxShadow: "0 0 20px #10B981", duration: 0.1, ease: "none", immediateRender: false }, 6.0 + i * 0.02);
    });
    tl.fromTo("#s3-logo", { y: 24, scale: 0.9, opacity: 0 }, { y: 0, scale: 1, opacity: 1, duration: 0.4, ease: "expo.out" }, 5.7);
    tl.fromTo("#s3-slide", { x: 0, filter: "blur(0px)" }, { x: 1920, filter: "blur(8px)", duration: 0.25, ease: "power4.inOut" }, 6.75);

    tl.set({}, {}, 7);
    const slow = gsap.timeline({ paused: true });
    slow.add(tl.paused(false).timeScale(1 / 1.5), 0);
    window.__timelines['scene3'] = slow;
  </script>
</template>

```
