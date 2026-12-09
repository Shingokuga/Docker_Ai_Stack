# Exemple de référence — code/scene2.html

> probleme-bascule : accumulation, compteur, aspiration en un point puis en ligne ; DEFAUT : la phrase finale chevauche les icônes
> Projet : pitch Consulting-ai (HyperFrames 0.9.38, 1920×1080, 30 fps). **Reprends les techniques, jamais les dessins ni les textes.**

```html
<!-- EXEMPLE Consulting-ai, scene2 (probleme-bascule) : accumulation, compteur, aspiration en un point puis en ligne ; DEFAUT : la phrase finale chevauche les icônes. Timeline écrite au rythme v2 puis ralentie x1,5 par la timeline parente `slow`. Reprendre le mécanisme, pas le dessin. -->
<template>
  <style>
    #scene2 { position: absolute; inset: 0; overflow: hidden; font-family: Inter, system-ui, sans-serif; color: #F8FAFC; background: #0B1020; }
    #scene2 * { box-sizing: border-box; }
    #scene2 #s2-wrap { position: absolute; inset: 0; }
    #scene2 .s2-bg { position: absolute; inset: 0; background: linear-gradient(160deg, #0B1020 0%, #121A33 100%); }
    #scene2 .s2-halo { position: absolute; border-radius: 50%; }
    #scene2 #s2-halo1 { left: -350px; top: -300px; width: 1300px; height: 1300px; background: radial-gradient(circle, rgba(236,72,153,.30) 0%, rgba(236,72,153,0) 65%); }
    #scene2 #s2-halo2 { left: 1000px; top: 350px; width: 1300px; height: 1300px; background: radial-gradient(circle, rgba(99,102,241,.38) 0%, rgba(99,102,241,0) 65%); }
    #scene2 #s2-redwash { position: absolute; inset: 0; background: radial-gradient(circle at 50% 55%, rgba(236,72,153,.38) 0%, rgba(236,72,153,0) 70%); opacity: 0; }
    #scene2 #s2-dots { position: absolute; left: 0; top: 0; width: 1920px; height: 1160px; background-image: radial-gradient(rgba(248,250,252,.12) 1.6px, transparent 1.8px); background-size: 48px 48px; }

    #scene2 .s2-title { position: absolute; left: 100px; top: 70px; white-space: nowrap; font-weight: 800; letter-spacing: -0.03em; line-height: 1.15; opacity: 0; }
    #scene2 #s2-t1 { font-size: 80px; opacity: 1; }
    #scene2 #s2-t1 span { display: inline-block; margin-right: .26em; opacity: 0; }
    #scene2 #s2-t2a, #scene2 #s2-t2b { font-size: 70px; }
    #scene2 #s2-t2b { top: 160px; }
    #scene2 .s2-amber { color: #F59E0B; } #scene2 .s2-mag { color: #EC4899; }

    #scene2 #s2-counter { position: absolute; left: 1500px; top: 50px; width: 360px; height: 200px; border-radius: 28px; background: rgba(255,255,255,.07); border: 2px solid rgba(255,255,255,.16); text-align: center; opacity: 0; }
    #scene2 #s2-cnt-label { position: absolute; left: 0; top: 18px; width: 100%; font-size: 36px; font-weight: 600; color: #CBD5E1; }
    #scene2 #s2-cnt-win { position: absolute; left: 0; top: 66px; width: 100%; height: 120px; overflow: hidden; }
    #scene2 #s2-cnt-col { position: absolute; left: 0; top: 0; width: 100%; color: #F8FAFC; }
    #scene2 #s2-cnt-col div { height: 120px; line-height: 120px; font-size: 118px; font-weight: 800; }

    #scene2 #s2-stage { position: absolute; inset: 0; transform-origin: 960px 540px; }
    #scene2 .s2-pile { position: absolute; width: 220px; height: 220px; opacity: 0; }
    #scene2 .s2-lay { position: absolute; left: 0; top: 0; width: 220px; height: 220px; border-radius: 28px; background: #101733; border: 3px solid var(--c); opacity: 0; }
    #scene2 .s2-card { position: absolute; left: 0; top: 0; width: 220px; height: 220px; border-radius: 28px; background: linear-gradient(160deg, #1D2750, #141B38); border: 3px solid var(--c); box-shadow: 0 24px 50px rgba(0,0,0,.55), 0 0 44px rgba(0,0,0,0); }
    #scene2 .s2-card svg { position: absolute; left: 55px; top: 22px; width: 110px; height: 110px; }
    #scene2 .s2-card b { position: absolute; left: 0; bottom: 20px; width: 100%; text-align: center; font-size: 38px; font-weight: 700; letter-spacing: -0.01em; }
    #scene2 .s2-av { position: absolute; top: -26px; width: 48px; height: 48px; opacity: 0; }
    #scene2 .s2-ghost { position: absolute; left: 0; top: 510px; width: 1920px; height: 220px; opacity: 0; }
    #scene2 .s2-ghost i { position: absolute; top: 0; width: 220px; height: 220px; border-radius: 28px; border: 3px solid var(--c); background: rgba(255,255,255,.05); }

    #scene2 .s2-pillrow { position: absolute; left: 0; top: 285px; width: 1920px; height: 110px; display: flex; justify-content: center; }
    #scene2 .s2-pill { position: absolute; top: 0; height: 110px; padding: 0 46px; border-radius: 60px; display: flex; align-items: center; gap: 20px; font-size: 64px; font-weight: 800; white-space: nowrap; opacity: 0; box-shadow: 0 16px 40px rgba(0,0,0,.45); }
    #scene2 #s2-pill-u { left: 640px; background: #22D3EE; color: #0B1020; }
    #scene2 #s2-pill-m { left: 1090px; background: #F59E0B; color: #0B1020; }
    #scene2 #s2-cal { position: relative; width: 84px; height: 84px; }
    #scene2 .s2-page { position: absolute; inset: 0; border-radius: 12px; background: #F8FAFC; overflow: hidden; opacity: 0; }
    #scene2 .s2-page u { position: absolute; left: 0; top: 0; width: 100%; height: 26px; }
    #scene2 .s2-page s { position: absolute; left: 14px; width: 56px; height: 8px; border-radius: 4px; background: #CBD5E1; text-decoration: none; }

    #scene2 #s2-gauge { position: absolute; left: 70px; top: 250px; width: 64px; height: 660px; border-radius: 32px; background: rgba(255,255,255,.08); border: 2px solid rgba(255,255,255,.2); overflow: hidden; opacity: 0; }
    #scene2 #s2-gfill { position: absolute; left: 0; bottom: 0; width: 100%; height: 100%; background: #10B981; transform-origin: 50% 100%; }

    #scene2 #s2-scatter { position: absolute; inset: 0; transform-origin: 960px 540px; }
    #scene2 #s2-lines { position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; }
    #scene2 .s2-cloud { position: absolute; width: 200px; height: 120px; opacity: 0; }
    #scene2 .s2-alert { position: absolute; width: 70px; height: 70px; opacity: 0; }
    #scene2 #s2-scat-txt { position: absolute; left: 0; top: 880px; width: 1920px; height: 110px; text-align: center; font-size: 84px; font-weight: 800; letter-spacing: -0.03em; opacity: 0; }
    #scene2 #s2-scat-txt div { position: absolute; left: 0; top: 0; width: 1920px; }
    #scene2 #s2-gl1 { color: #22D3EE; } #scene2 #s2-gl2 { color: #F59E0B; } #scene2 #s2-gl0 { color: #EC4899; }

    #scene2 #s2-dot { position: absolute; left: 949px; top: 529px; width: 22px; height: 22px; border-radius: 50%; background: #F8FAFC; box-shadow: 0 0 30px #F8FAFC; opacity: 0; }
    #scene2 #s2-hline { position: absolute; left: 0; top: 537px; width: 1920px; height: 6px; background: #22D3EE; box-shadow: 0 0 36px #22D3EE; opacity: 0; transform-origin: 50% 50%; }
    #scene2 #s2-end { position: absolute; left: 0; top: 590px; width: 1920px; text-align: center; font-size: 64px; font-weight: 700; letter-spacing: -0.01em; white-space: nowrap; }
    #scene2 #s2-end span { display: inline-block; opacity: 0; }
  </style>

  <div id="scene2" data-composition-id="scene2" data-width="1920" data-height="1080">
    <div id="s2-wrap">
      <div class="s2-bg"></div>
      <div id="s2-halo1" class="s2-halo"></div>
      <div id="s2-halo2" class="s2-halo"></div>
      <div id="s2-redwash"></div>
      <div id="s2-dots"></div>

      <div id="s2-scatter">
        <svg id="s2-lines" viewBox="0 0 1920 1080"></svg>
        <div id="s2-clouds"></div>
        <div id="s2-scat-txt"><div id="s2-gl1" data-layout-allow-overlap>Vos données dispersées</div><div id="s2-gl2" data-layout-allow-overlap>Vos données dispersées</div><div id="s2-gl0" class="s2-mag" data-layout-allow-overlap>Vos données dispersées</div></div>
      </div>

      <div id="s2-stage">
        <div id="s2-ghosts"></div>
        <div id="s2-piles">
          <div id="s2-p0" class="s2-pile" style="--c:#6366F1">
            <div class="s2-lay l2"></div><div class="s2-lay l1"></div>
            <div class="s2-card"><svg viewBox="0 0 110 110"><path d="M12 16h86a8 8 0 0 1 8 8v46a8 8 0 0 1-8 8H50L28 98V78H12a8 8 0 0 1-8-8V24a8 8 0 0 1 8-8z" fill="#6366F1"/><circle cx="34" cy="47" r="6" fill="#F8FAFC"/><circle cx="55" cy="47" r="6" fill="#F8FAFC"/><circle cx="76" cy="47" r="6" fill="#F8FAFC"/></svg><b>Discuter</b></div>
          </div>
          <div id="s2-p1" class="s2-pile" style="--c:#22D3EE">
            <div class="s2-lay l2"></div><div class="s2-lay l1"></div>
            <div class="s2-card"><svg viewBox="0 0 110 110"><rect x="6" y="14" width="98" height="80" rx="10" fill="none" stroke="#22D3EE" stroke-width="7"/><circle cx="34" cy="40" r="9" fill="#22D3EE"/><path d="M12 86l28-28 18 18 16-14 26 24z" fill="#22D3EE"/></svg><b>Images</b></div>
          </div>
          <div id="s2-p2" class="s2-pile" style="--c:#F59E0B">
            <div class="s2-lay l2"></div><div class="s2-lay l1"></div>
            <div class="s2-card"><svg viewBox="0 0 110 110"><rect x="38" y="6" width="34" height="58" rx="17" fill="#F59E0B"/><path d="M24 50a31 31 0 0 0 62 0" fill="none" stroke="#F59E0B" stroke-width="7" stroke-linecap="round"/><path d="M55 82v18M38 102h34" stroke="#F59E0B" stroke-width="7" stroke-linecap="round"/></svg><b>Voix</b></div>
          </div>
          <div id="s2-p3" class="s2-pile" style="--c:#10B981">
            <div class="s2-lay l2"></div><div class="s2-lay l1"></div>
            <div class="s2-card"><svg viewBox="0 0 110 110"><path d="M20 6h46l24 24v70a6 6 0 0 1-6 6H20a6 6 0 0 1-6-6V12a6 6 0 0 1 6-6z" fill="#10B981"/><path d="M66 6v24h24z" fill="#0B1020" opacity=".35"/><path d="M30 52h50M30 68h50M30 84h32" stroke="#F8FAFC" stroke-width="7" stroke-linecap="round"/></svg><b>Documents</b></div>
          </div>
          <div id="s2-p4" class="s2-pile" style="--c:#EC4899">
            <div class="s2-lay l2"></div><div class="s2-lay l1"></div>
            <div class="s2-card"><svg viewBox="0 0 110 110"><circle cx="55" cy="55" r="46" fill="none" stroke="#EC4899" stroke-width="7"/><ellipse cx="55" cy="55" rx="20" ry="46" fill="none" stroke="#EC4899" stroke-width="6"/><path d="M9 55h92M16 31h78M16 79h78" stroke="#EC4899" stroke-width="6"/></svg><b>Recherche</b></div>
          </div>
        </div>
      </div>

      <div id="s2-gauge"><div id="s2-gfill"></div></div>

      <div class="s2-pillrow">
        <div id="s2-pill-u" class="s2-pill">× utilisateurs</div>
        <div id="s2-pill-m" class="s2-pill"><div id="s2-cal"></div>× mois</div>
      </div>

      <div id="s2-t1" class="s2-title"><span>Un</span><span>outil</span><span>pour</span><span>chaque</span><span>besoin</span></div>
      <div id="s2-t2a" class="s2-title">Chaque outil. <span class="s2-amber">Chaque abonnement.</span></div>
      <div id="s2-t2b" class="s2-title s2-mag">Chaque utilisateur.</div>

      <div id="s2-counter">
        <div id="s2-cnt-label">Abonnements</div>
        <div id="s2-cnt-win"><div id="s2-cnt-col"><div>1</div><div>2</div><div>3</div><div>4</div><div>5</div></div></div>
      </div>

      <div id="s2-dot"></div>
      <div id="s2-hline"></div>
      <div id="s2-end">Et si tout tenait au même endroit ?</div>
    </div>
  </div>

  <script>
    const IR = { immediateRender: false };
    const tl = gsap.timeline({ paused: true });
    const CX = [360, 660, 960, 1260, 1560], ROT = [-4, 3, -2, 5, -6];
    const COL = ["#6366F1", "#22D3EE", "#F59E0B", "#10B981", "#EC4899"];

    // ---- construction DOM (deterministe)
    CX.forEach((cx, i) => {
      const p = document.getElementById("s2-p" + i);
      p.style.left = (cx - 110) + "px"; p.style.top = "510px";
      for (let j = 0; j < 3; j++) {
        const a = document.createElement("div"); a.className = "s2-av"; a.id = "s2-av" + i + "-" + j;
        a.style.left = (6 + j * 30) + "px";
        a.innerHTML = '<svg viewBox="0 0 40 40"><circle cx="20" cy="20" r="20" fill="' + COL[(i + j + 1) % 5] + '"/><circle cx="20" cy="15" r="7" fill="#F8FAFC"/><path d="M7 36c2-9 9-11 13-11s11 2 13 11z" fill="#F8FAFC"/></svg>';
        p.appendChild(a);
      }
    });
    const gh = document.getElementById("s2-ghosts");
    for (let g = 0; g < 3; g++) {
      const d = document.createElement("div"); d.className = "s2-ghost"; d.id = "s2-g" + g;
      d.innerHTML = CX.map((cx, i) => '<i style="left:' + (cx - 110) + 'px;--c:' + COL[i] + '"></i>').join("");
      gh.appendChild(d);
    }
    const cal = document.getElementById("s2-cal");
    ["#6366F1", "#22D3EE", "#EC4899", "#10B981", "#F59E0B", "#6366F1"].forEach((c, i) => {
      const pg = document.createElement("div"); pg.className = "s2-page"; pg.id = "s2-pg" + i;
      pg.innerHTML = '<u style="background:' + c + '"></u><s style="top:' + (38 + (i % 2) * 4) + 'px"></s><s style="top:' + (54 + (i % 3) * 3) + 'px;width:' + (30 + i * 6) + 'px"></s>';
      cal.appendChild(pg);
    });
    // scene dispersee : positions des cartes + iles-nuages (hors cadre partiel)
    const BX = [960, 1493, 1286, 634, 427], BY = [250, 423, 702, 702, 423];
    const NX = [560, 1830, 1720, 200, 110], NY = [110, 420, 800, 800, 330];
    const lines = document.getElementById("s2-lines"), clouds = document.getElementById("s2-clouds");
    BX.forEach((bx, i) => {
      lines.insertAdjacentHTML("beforeend", '<line id="s2-ln' + i + '" x1="' + bx + '" y1="' + BY[i] + '" x2="' + bx + '" y2="' + BY[i] + '" stroke="#EC4899" stroke-width="5" stroke-dasharray="16 12" stroke-linecap="round"/>');
      clouds.insertAdjacentHTML("beforeend", '<svg id="s2-cl' + i + '" class="s2-cloud" style="left:' + (NX[i] - 100) + 'px;top:' + (NY[i] - 60) + 'px" viewBox="0 0 200 120"><path d="M50 104C18 104 8 72 35 62 30 30 72 20 87 42 98 14 142 16 150 46 184 42 198 84 166 104Z" fill="#1E293B" stroke="#22D3EE" stroke-width="4" stroke-opacity=".7"/></svg>');
      clouds.insertAdjacentHTML("beforeend", '<svg id="s2-al' + i + '" class="s2-alert" style="left:' + (NX[i] + 20) + 'px;top:' + (NY[i] - 90) + 'px" viewBox="0 0 70 70"><path d="M35 6L66 60H4Z" fill="#EC4899" stroke="#F8FAFC" stroke-width="4" stroke-linejoin="round"/><path d="M35 24v18" stroke="#F8FAFC" stroke-width="6" stroke-linecap="round"/><circle cx="35" cy="52" r="3.5" fill="#F8FAFC"/></svg>');
    });
    // lettres de la phrase finale
    const endEl = document.getElementById("s2-end"), endTxt = endEl.textContent;
    endEl.innerHTML = endTxt.split("").map((ch, i) => '<span class="s2-ch">' + (ch === " " ? "&nbsp;" : ch) + '</span>').join("");

    // ---- 0-1 : titre mot par mot, cartes 1 et 2, compteur
    const DROP = [0, 0.32, 0.82, 1.15, 1.48], IMP = [0.18, 0.5, 1.0, 1.33, 1.66];
    tl.fromTo("#s2-t1 span", { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.35, ease: "expo.out", stagger: 0.12 }, 0);
    tl.fromTo("#s2-counter", { opacity: 0, x: 60 }, { opacity: 1, x: 0, duration: 0.3, ease: "back.out(1.7)" }, 0.05);
    CX.forEach((cx, i) => {
      const s = "#s2-p" + i;
      tl.fromTo(s, { opacity: 0 }, { opacity: 1, duration: 0.04 }, DROP[i]);
      tl.fromTo(s, { y: -300, rotation: ROT[i] * 3 }, { y: 0, rotation: ROT[i], duration: 0.5, ease: "bounce.out", immediateRender: false }, DROP[i]);
      tl.fromTo(s + " .s2-card", { boxShadow: "0 24px 50px rgba(0,0,0,.55), 0 0 0px rgba(255,255,255,0)" }, { boxShadow: "0 24px 50px rgba(0,0,0,.55), 0 0 60px " + COL[i], duration: 0.25, yoyo: true, repeat: 1, ease: "power2.out", immediateRender: false }, IMP[i]);
      if (i > 0) tl.fromTo("#s2-cnt-col", { y: -120 * (i - 1) }, { y: -120 * i, duration: 0.22, ease: "power2.out", immediateRender: false }, IMP[i]);
      tl.fromTo("#s2-cnt-win", { scale: 1.2 }, { scale: 1, duration: 0.22, ease: "back.out(2)", immediateRender: false }, IMP[i]);
    });

    // ---- 2-3 : cut, dezoom, 3 utilisateurs par outil, pastille x utilisateurs
    tl.fromTo("#s2-stage", { scale: 1 }, { scale: 0.8, duration: 0.25, ease: "power3.out", immediateRender: false }, 2.0);
    tl.fromTo("#s2-pill-u", { opacity: 0, scale: 2.4, y: -30 }, { opacity: 1, scale: 1, y: 0, duration: 0.3, ease: "back.out(1.7)" }, 2.0);
    CX.forEach((cx, i) => {
      const T = 2.05 + i * 0.08, s = "#s2-p" + i;
      tl.fromTo(s + " .l1", { opacity: 0, x: 0, y: 0, scale: 0.7 }, { opacity: 1, x: 26, y: -22, scale: 1, duration: 0.3, ease: "back.out(1.7)" }, T);
      tl.fromTo(s + " .l2", { opacity: 0, x: 0, y: 0, scale: 0.7 }, { opacity: 1, x: 52, y: -44, scale: 1, duration: 0.3, ease: "back.out(1.7)" }, T + 0.05);
      for (let j = 0; j < 3; j++) tl.fromTo("#s2-av" + i + "-" + j, { opacity: 0, scale: 0 }, { opacity: 1, scale: 1, duration: 0.25, ease: "back.out(2.5)" }, T + 0.12 + j * 0.05);
    });

    // ---- 3-4 : x mois, calendrier, piles fantomes vers la droite
    tl.fromTo("#s2-pill-u", { x: 0 }, { x: -380, duration: 0.3, ease: "power3.inOut", immediateRender: false }, 3.0);
    tl.fromTo("#s2-pill-m", { opacity: 0, scale: 0.3, x: 80 }, { opacity: 1, scale: 1, x: 0, duration: 0.3, ease: "back.out(1.7)" }, 3.0);
    for (let k = 0; k < 6; k++) {
      const T = 3.0 + k * 0.13;
      tl.set("#s2-pg" + k, { opacity: 1 }, T);
      if (k > 0) tl.set("#s2-pg" + (k - 1), { opacity: 0 }, T);
      tl.fromTo("#s2-pg" + k, { scaleY: 0.15 }, { scaleY: 1, duration: 0.12, ease: "power2.out", immediateRender: false }, T);
    }
    [3.2, 3.45, 3.7].forEach((T, g) => {
      const s = "#s2-g" + g;
      tl.fromTo(s, { opacity: 0 }, { opacity: 0.55, duration: 0.05 }, T);
      tl.fromTo(s, { x: 0 }, { x: 560, duration: 0.6, ease: "power1.in", immediateRender: false }, T);
      tl.fromTo(s, { opacity: 0.55 }, { opacity: 0, duration: 0.3, ease: "power1.in", immediateRender: false }, T + 0.3);
    });
    // ---- 4-6 : cut, jauge qui monte, piles qui tremblent, textes
    ["#s2-pill-u", "#s2-pill-m", "#s2-t1"].forEach((s) => tl.set(s, { opacity: 0 }, 4.0));
    tl.fromTo("#s2-stage", { scale: 0.86 }, { scale: 0.93, duration: 2.0, ease: "none", immediateRender: false }, 4.0);
    tl.fromTo("#s2-t2a", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.3, ease: "expo.out" }, 4.0);
    tl.set("#s2-t2a", { opacity: 0 }, 6.0);
    tl.fromTo("#s2-t2b", { opacity: 0, y: 30, scale: 1.15 }, { opacity: 1, y: 0, scale: 1, duration: 0.3, ease: "expo.out" }, 5.0);
    tl.fromTo("#s2-redwash", { opacity: 0 }, { opacity: 1, duration: 1.8, ease: "power2.in" }, 4.0);
    tl.fromTo("#s2-gauge", { opacity: 0, x: -80 }, { opacity: 1, x: 0, duration: 0.3, ease: "back.out(1.7)" }, 4.0);
    tl.fromTo("#s2-gfill", { scaleY: 0.04 }, { scaleY: 1, duration: 1.5, ease: "power2.in", immediateRender: false }, 4.0);
    tl.fromTo("#s2-gfill", { backgroundColor: "#10B981" }, { backgroundColor: "#F59E0B", duration: 0.75, ease: "none", immediateRender: false }, 4.0);
    tl.fromTo("#s2-gfill", { backgroundColor: "#F59E0B" }, { backgroundColor: "#EC4899", duration: 0.75, ease: "none", immediateRender: false }, 4.75);
    tl.fromTo("#s2-gauge", { scale: 1 }, { scale: 1.12, duration: 0.1, yoyo: true, repeat: 5, ease: "none", immediateRender: false }, 5.4);
    CX.forEach((cx, i) => {
      tl.fromTo("#s2-p" + i, { x: -4 }, { x: 4, duration: 0.05, repeat: 39, yoyo: true, ease: "none", immediateRender: false }, 4.0 + i * 0.013);
      tl.set("#s2-p" + i, { x: 0 }, 6.0);
    });
    for (let k = 0; k < 8; k++) {
      const hot = k % 2 === 0;
      tl.set("#s2-cnt-col", { color: hot ? "#EC4899" : "#F8FAFC" }, 4.0 + k * 0.25);
      tl.set("#s2-counter", { borderColor: hot ? "#EC4899" : "rgba(255,255,255,.16)" }, 4.0 + k * 0.25);
    }
    tl.set("#s2-cnt-col", { color: "#EC4899" }, 6.0);
    tl.set("#s2-counter", { borderColor: "#EC4899" }, 6.0);

    // ---- 6-7.5 : cut, donnees dispersees
    tl.set("#s2-t2b", { opacity: 0 }, 6.0);
    tl.set("#s2-gauge", { opacity: 0 }, 6.0);
    tl.set("#s2-redwash", { opacity: 0.45 }, 6.0);
    tl.set("#s2-stage", { scale: 1 }, 6.0);
    CX.forEach((cx, i) => {
      const s = "#s2-p" + i;
      tl.set(s + " .s2-lay", { opacity: 0 }, 6.0);
      tl.set(s + " .s2-av", { opacity: 0 }, 6.0);
      tl.fromTo(s, { x: 0, y: 0, scale: 1, rotation: ROT[i] }, { x: BX[i] - CX[i], y: BY[i] - 620, scale: 0.75, rotation: 0, duration: 0.45, ease: "back.out(1.4)", immediateRender: false }, 6.0 + i * 0.03);
      tl.fromTo("#s2-ln" + i, { attr: { x2: BX[i], y2: BY[i] } }, { attr: { x2: NX[i], y2: NY[i] }, duration: 0.4, ease: "power2.out", immediateRender: false }, 6.15 + i * 0.05);
      tl.fromTo("#s2-cl" + i, { opacity: 0, scale: 0.5 }, { opacity: 1, scale: 1, duration: 0.3, ease: "back.out(1.7)" }, 6.15 + i * 0.05);
      tl.fromTo("#s2-al" + i, { opacity: 0, scale: 0 }, { opacity: 1, scale: 1, duration: 0.25, ease: "back.out(3)" }, 6.3 + i * 0.1);
      tl.fromTo("#s2-al" + i, { y: 0 }, { y: -8, duration: 0.3, yoyo: true, repeat: 3, ease: "sine.inOut", immediateRender: false }, 6.6 + i * 0.1);
    });
    tl.fromTo("#s2-scat-txt", { opacity: 0 }, { opacity: 1, duration: 0.05 }, 6.0);
    tl.fromTo("#s2-scat-txt", { y: 40, scale: 1.12 }, { y: 0, scale: 1, duration: 0.3, ease: "expo.out", immediateRender: false }, 6.0);
    [["#s2-gl1", [-10, 8, -6, 4, -4]], ["#s2-gl2", [10, -8, 6, -4, 4]]].forEach(([g, xs]) => {
      xs.forEach((x, k) => tl.set(g, { x: x, opacity: k === 4 ? 0.5 : 1 }, 6.0 + k * 0.05));
    });
    // vibration continue de la scene (jamais statique)
    tl.fromTo("#s2-halo1", { x: 0, y: 0 }, { x: 160, y: 90, duration: 3, ease: "sine.inOut", immediateRender: false }, 6.0);
    // ---- 7.5-9 : tout est aspire, point -> ligne cyan, phrase finale, whip vers le bas
    tl.fromTo("#s2-stage", { scale: 1, rotation: 0 }, { scale: 0, rotation: 60, duration: 0.5, ease: "power4.in", immediateRender: false }, 7.5);
    tl.fromTo("#s2-scatter", { scale: 1, rotation: 0 }, { scale: 0, rotation: -60, duration: 0.5, ease: "power4.in", immediateRender: false }, 7.5);
    tl.fromTo("#s2-counter", { scale: 1 }, { scale: 0, x: -540, y: 440, duration: 0.5, ease: "power4.in", immediateRender: false }, 7.5);
    tl.fromTo("#s2-redwash", { opacity: 0.45 }, { opacity: 0, duration: 0.5, ease: "power2.in", immediateRender: false }, 7.5);
    tl.fromTo("#s2-dot", { opacity: 0, scale: 0.2 }, { opacity: 1, scale: 1, duration: 0.15, ease: "back.out(2)" }, 7.85);
    tl.fromTo("#s2-dot", { opacity: 1 }, { opacity: 0, duration: 0.1, ease: "none", immediateRender: false }, 8.0);
    tl.fromTo("#s2-hline", { opacity: 0, scaleX: 0.01 }, { opacity: 1, scaleX: 1, duration: 0.4, ease: "power3.out" }, 8.0);
    tl.fromTo("#s2-halo2", { x: 0, y: 0 }, { x: -260, y: -200, duration: 1, ease: "sine.inOut", immediateRender: false }, 8.0);
    tl.fromTo("#s2-end .s2-ch", { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.1, ease: "power2.out", stagger: 0.012 }, 6.95);
    tl.fromTo("#s2-hline", { scaleY: 1 }, { scaleY: 2.2, duration: 0.2, yoyo: true, repeat: 1, ease: "sine.inOut", immediateRender: false }, 8.4);
    // sortie whip-down (dernieres 0,25 s)
    tl.fromTo("#s2-wrap", { yPercent: 0, filter: "blur(0px)" }, { yPercent: 100, filter: "blur(8px)", duration: 0.25, ease: "power4.in", immediateRender: false }, 8.75);

    tl.set({}, {}, 9);
    const slow = gsap.timeline({ paused: true });
    slow.add(tl.paused(false).timeScale(1 / 1.5), 0);
    window.__timelines['scene2'] = slow;
  </script>
</template>

```
