# Exemple de référence — code/scene1.html

> accroche : documents vers un nuage puis rangés dans un serveur ; image qui porte le message
> Projet : pitch Consulting-ai (HyperFrames 0.9.38, 1920×1080, 30 fps). **Reprends les techniques, jamais les dessins ni les textes.**

```html
<!-- EXEMPLE Consulting-ai, scene1 (accroche) : documents vers un nuage puis rangés dans un serveur ; image qui porte le message. Timeline écrite au rythme v2 puis ralentie x1,5 par la timeline parente `slow`. Reprendre le mécanisme, pas le dessin. -->
<template>
  <style>
    #scene1 { position: absolute; inset: 0; overflow: hidden; font-family: Inter, system-ui, sans-serif; color: #F8FAFC; background: #0B1020; }
    #scene1 * { box-sizing: border-box; }
    #scene1 .s1-bg { position: absolute; inset: 0; background: linear-gradient(160deg, #0B1020 0%, #121A33 100%); }
    #scene1 .s1-halo { position: absolute; border-radius: 50%; }
    #scene1 #s1-halo1 { left: -300px; top: -300px; width: 1100px; height: 1100px; background: radial-gradient(circle, rgba(99,102,241,.30) 0%, rgba(99,102,241,0) 65%); }
    #scene1 #s1-halo2 { left: 1100px; top: 420px; width: 1100px; height: 1100px; background: radial-gradient(circle, rgba(34,211,238,.20) 0%, rgba(34,211,238,0) 65%); }
    #scene1 #s1-halo3 { left: 700px; top: -400px; width: 900px; height: 900px; background: radial-gradient(circle, rgba(236,72,153,.14) 0%, rgba(236,72,153,0) 65%); }
    #scene1 #s1-dots { position: absolute; left: 0; top: 0; width: 1920px; height: 1240px; background-image: radial-gradient(rgba(248,250,252,.13) 1.6px, transparent 1.8px); background-size: 48px 48px; }
    #scene1 .s1-phase { position: absolute; inset: 0; opacity: 0; visibility: hidden; }
    #scene1 #s1-pA { opacity: 1; visibility: visible; }
    #scene1 .s1-abs { position: absolute; left: 0; top: 0; }

    /* documents (centre ancre en 0,0) */
    #scene1 .s1-doc { position: absolute; left: -70px; top: -90px; width: 140px; height: 180px; border-radius: 14px; background: #F8FAFC; box-shadow: 0 14px 34px rgba(0,0,0,.45); overflow: hidden; }
    #scene1 .s1-dh { position: absolute; left: 0; top: 0; width: 100%; height: 36px; background: var(--c); }
    #scene1 .s1-dh::after { content: ""; position: absolute; right: 0; top: 0; width: 34px; height: 34px; background: linear-gradient(225deg, rgba(11,16,32,.55) 50%, rgba(255,255,255,.25) 50%); }
    #scene1 .s1-dl { position: absolute; left: 18px; width: 104px; height: 10px; border-radius: 5px; background: #CBD5E1; }
    #scene1 .s1-dl.l1 { top: 62px; } #scene1 .s1-dl.l2 { top: 92px; width: 84px; } #scene1 .s1-dl.l3 { top: 122px; width: 94px; }
    #scene1 .s1-dl.l4 { top: 152px; width: 56px; background: var(--c); opacity: .7; }

    /* phase A */
    #scene1 #s1-aText { position: absolute; left: 0; width: 1920px; top: 690px; text-align: center; font-size: 120px; font-weight: 800; letter-spacing: -0.03em; line-height: 1.1; }
    #scene1 #s1-aText em { font-style: normal; color: #22D3EE; }
    #scene1 #s1-aRing { position: absolute; left: 610px; top: 650px; width: 700px; height: 220px; border-radius: 50%; border: 4px solid #22D3EE; opacity: 0; }
    #scene1 .s1-cloud { position: absolute; left: -250px; top: -150px; width: 500px; height: 300px; overflow: visible; }
    #scene1 .s1-cloud path { stroke-width: 9; stroke-linejoin: round; }

    /* phase B */
    #scene1 #s1-bCam { position: absolute; inset: 0; transform-origin: 960px 540px; }
    #scene1 .s1-glow { position: absolute; left: 560px; top: -100px; width: 800px; height: 800px; border-radius: 50%; }
    #scene1 #s1-bGlowC { background: radial-gradient(circle, rgba(34,211,238,.38) 0%, rgba(34,211,238,0) 62%); }
    #scene1 #s1-bGlowM { background: radial-gradient(circle, rgba(236,72,153,.42) 0%, rgba(236,72,153,0) 62%); opacity: 0; }
    #scene1 #s1-bLine1 { position: absolute; left: 0; width: 1920px; top: 655px; height: 100px; display: flex; justify-content: center; gap: 22px; font-size: 76px; font-weight: 800; letter-spacing: -0.02em; line-height: 100px; }
    #scene1 #s1-bNon { position: absolute; left: 0; width: 1920px; top: 785px; text-align: center; font-size: 160px; font-weight: 900; line-height: 190px; color: #EC4899; letter-spacing: -0.03em; text-shadow: 0 0 40px rgba(236,72,153,.55); }
    #scene1 #s1-bLock { position: absolute; left: 900px; top: 495px; width: 120px; height: 140px; }
    #scene1 #s1-bCross { position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; fill: none; stroke: #F43F5E; stroke-width: 24px; stroke-linecap: round; filter: drop-shadow(0 0 18px rgba(244,63,94,.7)); }
    #scene1 .s1-shard { position: absolute; left: -9px; top: -9px; width: 18px; height: 18px; border-radius: 50%; opacity: 0; }

    /* phase D */
    #scene1 #s1-pD { overflow: hidden; }
    #scene1 .s1-wall { position: absolute; left: 0; top: 0; width: 1920px; height: 800px; background: linear-gradient(180deg, #172145 0%, #1B2650 100%); }
    #scene1 .s1-floor { position: absolute; left: 0; top: 800px; width: 1920px; height: 280px; background: linear-gradient(180deg, #5A3F12 0%, #2A1D08 100%); }
    #scene1 .s1-base { position: absolute; left: 0; top: 786px; width: 1920px; height: 18px; background: #2F3D6B; }
    #scene1 .s1-win { position: absolute; left: 1380px; top: 150px; width: 380px; height: 380px; border: 14px solid #2F3D6B; border-radius: 12px; background: linear-gradient(180deg, #22D3EE 0%, #6366F1 100%); overflow: hidden; }
    #scene1 .s1-winv { position: absolute; left: 50%; top: 0; width: 12px; height: 100%; margin-left: -6px; background: #2F3D6B; }
    #scene1 .s1-winh { position: absolute; left: 0; top: 50%; width: 100%; height: 12px; margin-top: -6px; background: #2F3D6B; }
    #scene1 .s1-winsun { position: absolute; left: 40px; top: 40px; width: 90px; height: 90px; border-radius: 50%; background: #FDE68A; box-shadow: 0 0 60px rgba(253,230,138,.8); }
    #scene1 .s1-deskt { position: absolute; left: 1250px; top: 700px; width: 600px; height: 24px; border-radius: 6px; background: #3A4A82; }
    #scene1 .s1-deskl { position: absolute; top: 724px; width: 22px; height: 80px; background: #2A3768; }
    #scene1 .s1-mon { position: absolute; left: 1450px; top: 570px; width: 190px; height: 120px; border: 8px solid #0F1630; border-radius: 10px; background: linear-gradient(135deg, #0E7490, #22D3EE); }
    #scene1 .s1-monst { position: absolute; left: 1530px; top: 690px; width: 30px; height: 12px; background: #0F1630; }
    #scene1 #s1-shadow { position: absolute; left: 790px; top: 790px; width: 340px; height: 40px; border-radius: 50%; background: rgba(0,0,0,.45); filter: blur(10px); }
    #scene1 #s1-srv { position: absolute; left: 830px; top: 380px; width: 260px; height: 420px; border-radius: 22px; border: 3px solid #3B4A85; background: linear-gradient(180deg, #232F5C 0%, #141C38 100%); box-shadow: 0 30px 60px rgba(0,0,0,.5); }
    #scene1 .s1-dr { position: absolute; left: 20px; width: 214px; height: 80px; border-radius: 12px; border: 2px solid #34437A; background: #0F1630; overflow: hidden; }
    #scene1 .s1-drg { position: absolute; inset: 0; background: rgba(16,185,129,.55); opacity: 0; }
    #scene1 .s1-led { position: absolute; left: 18px; top: 31px; width: 14px; height: 14px; border-radius: 50%; background: #10B981; box-shadow: 0 0 14px #10B981; }
    #scene1 .s1-vent { position: absolute; right: 22px; width: 70px; height: 6px; border-radius: 3px; background: #2A3768; }
    #scene1 #s1-halo-g { position: absolute; left: 740px; top: 335px; width: 440px; height: 440px; border-radius: 50%; background: radial-gradient(circle, rgba(16,185,129,.55) 0%, rgba(16,185,129,0) 66%); opacity: 0; }
    #scene1 #s1-shield { position: absolute; left: 850px; top: 440px; width: 220px; height: 250px; filter: drop-shadow(0 0 24px rgba(16,185,129,.7)); }
    #scene1 #s1-dText { position: absolute; left: 0; width: 1920px; top: 100px; text-align: center; font-size: 92px; font-weight: 800; letter-spacing: -0.02em; line-height: 110px; }
    #scene1 .s1-tw { position: relative; display: inline-block; }
    #scene1 .s1-ul { position: absolute; left: 0; bottom: -14px; width: 100%; height: 8px; border-radius: 4px; background: #22D3EE; box-shadow: 0 0 18px rgba(34,211,238,.7); transform-origin: 50% 50%; }
  </style>
  <div id="scene1" data-composition-id="scene1" data-width="1920" data-height="1080">
    <div class="s1-bg"></div>
    <div id="s1-halo1" class="s1-halo"></div>
    <div id="s1-halo2" class="s1-halo"></div>
    <div id="s1-halo3" class="s1-halo"></div>
    <div id="s1-dots"></div>

    <div id="s1-pA" class="s1-phase">
      <div id="s1-aRing"></div>
      <div id="s1-aDocs" class="s1-abs"></div>
      <div id="s1-aCloud" class="s1-abs">
        <div id="s1-aCloudB" class="s1-abs">
          <svg class="s1-cloud" viewBox="0 0 500 300"><path d="M130 250 C60 250 30 200 60 160 C60 110 110 80 150 100 C170 50 250 30 300 70 C330 40 400 60 410 110 C460 110 480 170 440 210 C430 240 400 250 380 250 Z" fill="rgba(34,211,238,.18)" stroke="#22D3EE"></path></svg>
        </div>
      </div>
      <div id="s1-aText">L'IA, oui.</div>
    </div>
    <div id="s1-pB" class="s1-phase">
      <div id="s1-bCam">
        <div id="s1-bGlowC" class="s1-glow"></div>
        <div id="s1-bGlowM" class="s1-glow"></div>
        <div id="s1-bCloud" class="s1-abs">
          <div id="s1-bCloudB" class="s1-abs">
            <svg class="s1-cloud" viewBox="0 0 500 300"><path id="s1-bCloudP" d="M130 250 C60 250 30 200 60 160 C60 110 110 80 150 100 C170 50 250 30 300 70 C330 40 400 60 410 110 C460 110 480 170 440 210 C430 240 400 250 380 250 Z" fill="rgba(34,211,238,.18)" stroke="#22D3EE"></path></svg>
          </div>
        </div>
        <div id="s1-bDocs" class="s1-abs"></div>
        <svg id="s1-bLock" viewBox="0 0 120 140"><path d="M38 62 V42 a22 22 0 0 1 44 0" fill="none" stroke="#F8FAFC" stroke-width="11" stroke-linecap="round"></path><rect x="20" y="62" width="80" height="66" rx="13" fill="#EC4899"></rect><circle cx="60" cy="90" r="8" fill="#0B1020"></circle><rect x="56" y="92" width="8" height="20" rx="3" fill="#0B1020"></rect></svg>
        <svg id="s1-bCross" viewBox="0 0 1920 1080"><path id="s1-bX1" d="M800 170 L1120 490" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"></path><path id="s1-bX2" d="M1120 170 L800 490" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"></path></svg>
        <div id="s1-bLine1"><span class="s1-bw">Vos</span><span class="s1-bw">données</span><span class="s1-bw">chez</span><span class="s1-bw">les</span><span class="s1-bw">autres,</span></div>
        <div id="s1-bNon">non.</div>
        <div id="s1-bShards" class="s1-abs"></div>
      </div>
      <div id="s1-cDocs" class="s1-abs"></div>
    </div>
    <div id="s1-pD" class="s1-phase">
      <div class="s1-wall"></div>
      <div class="s1-win"><div class="s1-winsun"></div><div class="s1-winv"></div><div class="s1-winh"></div></div>
      <div class="s1-floor"></div>
      <div class="s1-base"></div>
      <div class="s1-deskt"></div><div class="s1-deskl" style="left:1274px"></div><div class="s1-deskl" style="left:1804px"></div>
      <div class="s1-mon"></div><div class="s1-monst"></div>
      <div id="s1-shadow"></div>
      <div id="s1-halo-g"></div>
      <div id="s1-srv">
        <div class="s1-dr" style="top:24px"><div class="s1-drg"></div><div class="s1-led"></div><div class="s1-vent" style="top:26px"></div><div class="s1-vent" style="top:44px"></div></div>
        <div class="s1-dr" style="top:124px"><div class="s1-drg"></div><div class="s1-led"></div><div class="s1-vent" style="top:26px"></div><div class="s1-vent" style="top:44px"></div></div>
        <div class="s1-dr" style="top:224px"><div class="s1-drg"></div><div class="s1-led"></div><div class="s1-vent" style="top:26px"></div><div class="s1-vent" style="top:44px"></div></div>
        <div class="s1-dr" style="top:324px"><div class="s1-drg"></div><div class="s1-led"></div><div class="s1-vent" style="top:26px"></div><div class="s1-vent" style="top:44px"></div></div>
      </div>
      <div id="s1-dDocs" class="s1-abs"></div>
      <svg id="s1-shield" viewBox="0 0 220 250"><path d="M110 8 L204 42 V120 C204 180 160 222 110 242 C60 222 16 180 16 120 V42 Z" fill="#10B981" stroke="#F8FAFC" stroke-width="8" stroke-linejoin="round"></path><path d="M82 118 V96 a28 28 0 0 1 56 0 V118" fill="none" stroke="#F8FAFC" stroke-width="12" stroke-linecap="round"></path><rect x="66" y="114" width="88" height="70" rx="14" fill="#F8FAFC"></rect><circle cx="110" cy="142" r="9" fill="#0B7A57"></circle><rect x="105" y="145" width="10" height="22" rx="3" fill="#0B7A57"></rect></svg>
      <div id="s1-dText"><span class="s1-tw">Vos données restent chez vous<i class="s1-ul"></i></span></div>
    </div>
  </div>
  <script>
    const tl = gsap.timeline({ paused: true });
    const COL = ['#6366F1', '#22D3EE', '#F59E0B', '#10B981', '#EC4899'];
    function mk(parentId, pre) {
      const out = [];
      for (let i = 0; i < 5; i++) {
        const d = document.createElement('div');
        d.className = 's1-doc'; d.id = pre + i;
        d.style.setProperty('--c', COL[i]);
        d.innerHTML = '<b class="s1-dh"></b><i class="s1-dl l1"></i><i class="s1-dl l2"></i><i class="s1-dl l3"></i><i class="s1-dl l4"></i>';
        document.getElementById(parentId).appendChild(d);
        out.push('#' + d.id);
      }
      return out;
    }
    const dA = mk('s1-aDocs', 's1-a'), dB = mk('s1-bDocs', 's1-b'), dC = mk('s1-cDocs', 's1-c'), dD = mk('s1-dDocs', 's1-d');

    /* fond permanent */
    tl.fromTo('#s1-dots', { y: 0 }, { y: -40, duration: 6, ease: 'none' }, 0);
    tl.fromTo('#s1-halo1', { x: 0, y: 0 }, { x: 80, y: 50, duration: 6, ease: 'sine.inOut' }, 0);
    tl.fromTo('#s1-halo2', { x: 0, y: 0 }, { x: -90, y: -40, duration: 6, ease: 'sine.inOut' }, 0);
    tl.fromTo('#s1-halo3', { x: 0, y: 0 }, { x: 60, y: 60, duration: 6, ease: 'sine.inOut' }, 0);

    /* phases : cuts durs */
    tl.set('#s1-pA', { autoAlpha: 1 }, 0);
    tl.set('#s1-pB', { autoAlpha: 0 }, 0);
    tl.set('#s1-pD', { autoAlpha: 0 }, 0);
    tl.set('#s1-pA', { autoAlpha: 0 }, 2.0);
    tl.set('#s1-pB', { autoAlpha: 1 }, 2.0);
    tl.set('#s1-pB', { autoAlpha: 0 }, 4.0);
    tl.set('#s1-pD', { autoAlpha: 1 }, 4.0);

    /* ===== PHASE A (0-2 s) ===== */
    dA.forEach((s, i) => {
      const x0 = 960 + (i - 2) * 175, y0 = 440 + Math.abs(i - 2) * 24, r = (i - 2) * 4;
      const tx = 1560 + (i - 2) * 10, ty = 250 + (i - 2) * 8;
      tl.fromTo(s, { x: x0, y: y0 + 70, scale: 0, opacity: 0, rotation: r * 3 }, { y: y0, scale: 1, opacity: 1, rotation: r, duration: 0.4, ease: 'back.out(2)' }, i * 0.1);
      tl.to(s, { y: y0 - 16, scale: 1.06, duration: 0.2, ease: 'sine.out' }, 0.8);
      const t = 1.0 + i * 0.04;
      tl.to(s, { x: tx, duration: 0.78, ease: 'power3.in' }, t);
      tl.to(s, { y: ty, duration: 0.78, ease: 'power2.out' }, t);
      tl.to(s, { rotation: r + 360 + i * 50, scale: 0.35, duration: 0.78, ease: 'power1.in' }, t);
      tl.to(s, { opacity: 0, duration: 0.1, ease: 'none' }, t + 0.68);
    });
    tl.fromTo('#s1-aText', { y: 220, scale: 1.3, opacity: 0 }, { y: 0, scale: 1, opacity: 1, duration: 0.5, ease: 'expo.out' }, 0.8);
    tl.fromTo('#s1-aRing', { scale: 0.4, opacity: 0.9 }, { scale: 1.5, opacity: 0, duration: 0.5, ease: 'power3.out' }, 1.0);
    [0, 0.06, 0.12, 0.18].forEach((d, k) => tl.to('#s1-pA', { x: k % 2 ? 8 : -8, duration: 0.06, ease: 'none' }, 1.0 + d));
    tl.to('#s1-pA', { x: 0, duration: 0.06, ease: 'none' }, 1.24);
    tl.fromTo('#s1-aCloud', { x: 1560, y: 260, scale: 0 }, { x: 1560, y: 260, scale: 1, duration: 0.6, ease: 'back.out(1.7)' }, 1.0);
    [1.6, 1.76, 1.92].forEach(t => tl.fromTo('#s1-aCloudB', { scale: 1 }, { scale: 1.08, duration: 0.07, yoyo: true, repeat: 1, ease: 'sine.inOut', immediateRender: false }, t));
    /* ===== PHASE B (2-4 s) ===== */
    tl.fromTo('#s1-bCam', { scale: 1, x: 0 }, { scale: 1.04, duration: 1.5, ease: 'sine.inOut' }, 2.0);
    tl.fromTo('#s1-bCloud', { x: 960, y: 300, scale: 1.2 }, { x: 960, y: 300, scale: 1.4, duration: 0.45, ease: 'power3.out' }, 2.0);
    tl.fromTo('#s1-bCloudP', { stroke: '#22D3EE', fill: 'rgba(34,211,238,0.16)' }, { stroke: '#EC4899', fill: 'rgba(236,72,153,0.24)', duration: 0.6, ease: 'sine.inOut' }, 2.5);
    tl.fromTo('#s1-bGlowC', { opacity: 1 }, { opacity: 0, duration: 0.6, ease: 'sine.inOut' }, 2.5);
    tl.fromTo('#s1-bGlowM', { opacity: 0 }, { opacity: 1, duration: 0.6, ease: 'sine.inOut' }, 2.5);
    const sB = [[220, 330, -20], [400, 600, 14], [1560, 540, -12], [1700, 270, 18], [1330, 640, 8]];
    dB.forEach((s, i) => {
      const t = 2.05 + i * 0.15;
      tl.fromTo(s, { x: sB[i][0], y: sB[i][1], scale: 0.7, opacity: 1, rotation: sB[i][2] }, { x: 960, y: 300, scale: 0.1, rotation: sB[i][2] + 120, duration: 0.3, ease: 'power3.in' }, t);
      tl.to(s, { opacity: 0, duration: 0.05, ease: 'none' }, t + 0.25);
      tl.fromTo('#s1-bCloudB', { scale: 1 }, { scale: 1.07, duration: 0.07, yoyo: true, repeat: 1, ease: 'sine.inOut', immediateRender: false }, t + 0.25);
    });
    document.querySelectorAll('#s1-bLine1 .s1-bw').forEach((w, i) => {
      w.id = 's1-bw' + i;
      tl.fromTo('#s1-bw' + i, { y: 40, opacity: 0 }, { y: 0, opacity: 1, duration: 0.4, ease: 'expo.out' }, 2.2 + i * 0.12);
    });
    tl.fromTo('#s1-bLock', { scale: 0, opacity: 0, rotation: -18 }, { scale: 1, opacity: 1, rotation: 0, duration: 0.45, ease: 'back.out(2)' }, 2.6);
    tl.fromTo('#s1-bNon', { scale: 2, opacity: 0, rotation: -8 }, { scale: 1, opacity: 1, rotation: -3, duration: 0.3, ease: 'back.out(1.8)' }, 3.0);
    tl.fromTo('#s1-bX1', { strokeDashoffset: 1, opacity: 0 }, { strokeDashoffset: 0, opacity: 1, duration: 0.1, ease: 'none' }, 3.0);
    tl.fromTo('#s1-bX2', { strokeDashoffset: 1, opacity: 0 }, { strokeDashoffset: 0, opacity: 1, duration: 0.1, ease: 'none' }, 3.1);
    [0, 0.05, 0.1, 0.15].forEach((d, k) => tl.to('#s1-bCam', { x: k % 2 ? 10 : -10, duration: 0.05, ease: 'none' }, 3.1 + d));
    tl.to('#s1-bCam', { x: 0, duration: 0.05, ease: 'none' }, 3.3);

    /* C (3.5-4.0) : le nuage se brise, les documents ressortent et s'alignent à gauche */
    tl.to(['#s1-bLine1', '#s1-bNon'], { y: 40, opacity: 0, duration: 0.2, ease: 'power3.in' }, 3.5);
    tl.to(['#s1-bLock', '#s1-bCross', '#s1-bGlowM'], { opacity: 0, duration: 0.2, ease: 'power2.in' }, 3.5);
    tl.to('#s1-bCloudB', { scale: 0, rotation: 14, duration: 0.28, ease: 'power3.in' }, 3.5);
    const sh = document.getElementById('s1-bShards');
    for (let k = 0; k < 10; k++) {
      const e = document.createElement('div');
      e.className = 's1-shard'; e.id = 's1-sh' + k;
      e.style.background = k % 2 ? '#22D3EE' : '#EC4899';
      sh.appendChild(e);
      const a = k * 36 * Math.PI / 180;
      tl.fromTo('#s1-sh' + k, { x: 960, y: 300, scale: 1, opacity: 1 }, { x: 960 + Math.cos(a) * (300 + (k % 3) * 60), y: 300 + Math.sin(a) * (200 + (k % 3) * 40), scale: 0.3, opacity: 0, duration: 0.4, ease: 'power3.out' }, 3.5);
    }
    dC.forEach((s, i) => {
      tl.fromTo(s, { x: 960, y: 300, scale: 0, opacity: 0, rotation: -40 + i * 20 }, { x: 420, y: 300 + i * 115, scale: 0.55, opacity: 1, rotation: 0, duration: 0.3, ease: 'back.inOut(1.4)' }, 3.5 + i * 0.03);
    });
    tl.fromTo('#s1-pB', { xPercent: 0, filter: 'blur(0px)' }, { xPercent: -100, filter: 'blur(14px)', duration: 0.25, ease: 'power4.inOut' }, 3.75);
    /* ===== PHASE D (4-6 s) ===== */
    tl.fromTo('#s1-srv', { y: -700 }, { y: 0, duration: 0.5, ease: 'bounce.out' }, 4.0);
    tl.fromTo('#s1-shadow', { opacity: 0, scaleX: 0.4 }, { opacity: 1, scaleX: 1, duration: 0.4, ease: 'power2.out' }, 4.15);
    tl.fromTo('.s1-win', { y: -30, opacity: 0 }, { y: 0, opacity: 1, duration: 0.35, ease: 'power3.out' }, 4.0);
    tl.fromTo('.s1-mon', { opacity: 0.4 }, { opacity: 1, duration: 0.3, ease: 'sine.inOut' }, 4.0);
    document.querySelectorAll('#s1-srv .s1-led').forEach((l, i) => {
      l.id = 's1-led' + i;
      for (let k = 0; k < 8; k++) tl.set('#s1-led' + i, { opacity: ((k + i * 3) % 3 === 0) ? 0.25 : 1 }, 4.0 + k * 0.25);
    });
    document.querySelectorAll('#s1-srv .s1-drg').forEach((g, i) => { g.id = 's1-drg' + i; });
    dD.forEach((s, i) => {
      const y0 = 300 + i * 115, j = i % 4, t = 4.5 + i * 0.16;
      tl.fromTo(s, { x: 420, y: y0, scale: 0.55, opacity: 1, rotation: -5 }, { rotation: 5, duration: 0.25, yoyo: true, repeat: 1, ease: 'sine.inOut' }, 4.0 + i * 0.04);
      tl.to(s, { x: 960, y: 444 + j * 100, scale: 0.3, rotation: 0, duration: 0.27, ease: 'power3.in' }, t);
      tl.to(s, { opacity: 0, duration: 0.06, ease: 'none' }, t + 0.24);
      tl.fromTo('#s1-drg' + j, { opacity: 0 }, { opacity: 1, duration: 0.08, yoyo: true, repeat: 1, ease: 'none', immediateRender: false }, t + 0.22);
    });
    tl.fromTo('#s1-shield', { scale: 2, opacity: 0, rotation: -10 }, { scale: 1, opacity: 1, rotation: 0, duration: 0.25, ease: 'back.out(1.7)' }, 4.75);
    tl.fromTo('#s1-halo-g', { scale: 0.6, opacity: 0 }, { scale: 1.25, opacity: 1, duration: 0.4, ease: 'power2.out' }, 5.0);
    tl.to('#s1-halo-g', { scale: 1.05, opacity: 0.45, duration: 0.3, ease: 'sine.inOut' }, 5.4);
    tl.to('#s1-halo-g', { scale: 1.25, opacity: 0.9, duration: 0.25, ease: 'sine.inOut' }, 5.7);
    tl.fromTo('#s1-dText', { y: 50, opacity: 0 }, { y: 0, opacity: 1, duration: 0.5, ease: 'expo.out' }, 4.0);
    tl.fromTo('#s1-dText', { color: '#10B981' }, { color: '#F8FAFC', duration: 0.6, ease: 'power1.inOut' }, 4.0);
    tl.fromTo('.s1-ul', { scaleX: 0 }, { scaleX: 1, duration: 0.45, ease: 'power3.out' }, 4.5);
    tl.fromTo('#s1-pD', { yPercent: 0, filter: 'blur(0px)' }, { yPercent: -100, filter: 'blur(12px)', duration: 0.15, ease: 'power4.in' }, 5.85);
    tl.set({}, {}, 6);
    window.__timelines = window.__timelines || {};
    const slow = gsap.timeline({ paused: true });
    slow.add(tl.paused(false).timeScale(1 / 1.5), 0);
    window.__timelines['scene1'] = slow;
  </script>
</template>

```
