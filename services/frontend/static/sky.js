// Shared night-sky scene: drifting clouds, twinkling stars, snowfall, optional flying Santa.
// Used by the dev landing hero and the login page. Runs only where the scene markup exists.
(() => {
  const $ = id => document.getElementById(id);
  if (!$("snow-canvas")) return;
  // ---- living sky (Christmas theme): drifting clouds, twinkling stars, snowfall, optional flying Santa ----
  {
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const hero = document.querySelector(".sky-host");
    const setup = (id) => {
      const cv = $(id); if (!cv) return null;
      const ctx = cv.getContext("2d");
      const o = { cv, ctx, W: 0, H: 0 };
      o.fit = () => { const dpr = Math.min(devicePixelRatio || 1, 2); o.W = cv.clientWidth; o.H = cv.clientHeight;
        cv.width = o.W * dpr; cv.height = o.H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); };
      o.fit(); return o;
    };
    const rand = (lo, hi) => lo + Math.random() * (hi - lo);

    // clouds: tileable fractal noise textures, scrolled slowly in two layers
    const makeCloudTile = (seed, w, h) => {
      let sd = seed;
      const rnd = () => { sd = (sd * 1664525 + 1013904223) >>> 0; return sd / 4294967296; };
      const octaves = [[8, 3, 1], [16, 6, .5], [32, 12, .25], [64, 24, .125]].map(([gx, gy, amp]) => ({
        gx, gy, amp, g: Array.from({ length: gx * (gy + 1) }, rnd) }));
      const tile = document.createElement("canvas"); tile.width = w; tile.height = h;
      const tctx = tile.getContext("2d"), img = tctx.createImageData(w, h);
      const sm = t => t * t * (3 - 2 * t);
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        let n = 0;
        for (const o of octaves) {
          const fx = x / w * o.gx, fy = y / h * o.gy, x0 = Math.floor(fx), y0 = Math.floor(fy);
          const x1 = (x0 + 1) % o.gx, tx = sm(fx - x0), ty = sm(fy - y0);
          const v = (xi, yi) => o.g[yi * o.gx + (xi % o.gx)];
          const a = v(x0, y0) + (v(x1, y0) - v(x0, y0)) * tx, b = v(x0, y0 + 1) + (v(x1, y0 + 1) - v(x0, y0 + 1)) * tx;
          n += (a + (b - a) * ty) * o.amp;
        }
        n /= 1.875;
        const fade = Math.pow(1 - y / h, 0.8) * Math.min(1, y / (h * 0.12));
        const alpha = Math.pow(Math.max(0, (n - 0.38) * 2.7), 1.25) * fade;
        const i = (y * w + x) * 4, lit = 205 + n * 45;
        img.data[i] = lit * 0.93; img.data[i + 1] = lit * 0.96; img.data[i + 2] = Math.min(255, lit * 1.04); img.data[i + 3] = Math.min(255, alpha * 255);
      }
      tctx.putImageData(img, 0, 0); return tile;
    };
    const clouds = setup("cloud-canvas");
    // over a real photo the mist stays light so it never veils the picture's detail
    const cloudStrength = document.querySelector(".photo-media") ? 0.3 : 1;
    const cloudLayers = [
      { tile: makeCloudTile(11, 512, 170), speed: 0.12, alpha: 0.85, top: 0.02, height: 0.55, x: 0 },
      { tile: makeCloudTile(29, 512, 150), speed: 0.26, alpha: 0.6, top: 0.14, height: 0.45, x: 200 },
    ];
    const drawClouds = () => {
      const { ctx, W, H } = clouds; ctx.clearRect(0, 0, W, H);
      for (const L of cloudLayers) {
        const tw = Math.max(W * 1.4, 900), th = H * L.height, y = H * L.top;
        L.x = (L.x + L.speed) % tw;
        ctx.globalAlpha = L.alpha * cloudStrength;
        ctx.drawImage(L.tile, -L.x, y, tw, th); ctx.drawImage(L.tile, tw - L.x, y, tw, th);
      }
      ctx.globalAlpha = 1;
    };

    // stars (only when there is no photo): twinkling points
    const starsFx = setup("star-canvas");
    let stars = [];
    const seedStars = () => { if (!starsFx) return; stars = Array.from({ length: Math.round(starsFx.W * starsFx.H / 5200) }, () => ({
      x: Math.random() * starsFx.W, y: Math.random() * starsFx.H * 0.7, r: Math.random() < 0.9 ? rand(0.4, 1.1) : rand(1.2, 1.8),
      a: rand(0.3, 0.9), sp: rand(0.6, 2.2), ph: Math.random() * 6.28 })); };
    const drawStars = (t) => { if (!starsFx) return; const { ctx, W, H } = starsFx; ctx.clearRect(0, 0, W, H);
      for (const st of stars) { ctx.globalAlpha = st.a * (0.55 + 0.45 * Math.sin(t * st.sp + st.ph)); ctx.fillStyle = "#fff";
        ctx.beginPath(); ctx.arc(st.x, st.y, st.r, 0, 6.28); ctx.fill(); }
      ctx.globalAlpha = 1; };

    // snowfall: three depth layers, big soft flakes up close, gusting wind
    const snow = setup("snow-canvas");
    const layers = [
      { n: 260, r: [0.6, 1.5], v: [0.3, 0.7],  a: [0.4, 0.7],  soft: 0 },
      { n: 130, r: [1.6, 2.8], v: [0.8, 1.4],  a: [0.65, 0.95], soft: 0 },
      { n: 26,  r: [5, 9],     v: [1.6, 2.6],  a: [0.3, 0.5],  soft: 1 },
    ];
    let flakes = [];
    const seedSnow = () => { const k = Math.max(0.45, snow.W / 1400);
      flakes = layers.flatMap(L => Array.from({ length: Math.round(L.n * k) }, () => ({
        x: Math.random() * snow.W, y: Math.random() * snow.H, r: rand(...L.r), v: rand(...L.v), a: rand(...L.a),
        sway: rand(0.4, 1.3), ph: Math.random() * 6.28, soft: L.soft }))); };

    // sparkle trail behind the optional flying Santa cut-out
    const santa = $("santa-fly"); const sparks = [];
    const emitSparks = () => {
      if (!santa) return;
      const h = hero.getBoundingClientRect(), r = santa.getBoundingClientRect();
      if (r.right < h.left || r.left > h.right) return;
      for (let i = 0; i < 4; i++) sparks.push({ x: r.left - h.left + r.width * rand(0.02, 0.16), y: r.top - h.top + r.height * rand(0.6, 0.85),
        vx: rand(-1.6, -0.4), vy: rand(-0.2, 0.7), life: 1, r: rand(0.6, 2.2), gold: Math.random() < 0.65 });
    };

    const resize = () => { [clouds, starsFx, snow].forEach(o => o && o.fit()); seedStars(); seedSnow(); };
    resize(); addEventListener("resize", resize);

    let t = 0;
    let rafId = null;
    const frame = () => {
      t += 0.016;
      drawClouds(); drawStars(t);
      const { ctx, W, H } = snow; ctx.clearRect(0, 0, W, H);
      emitSparks();
      // Reverse iteration so splice() inside the loop does not skip elements.
      for (let i = sparks.length - 1; i >= 0; i--) { const p = sparks[i]; p.x += p.vx; p.y += p.vy; p.life -= 0.012;
        if (p.life <= 0) { sparks.splice(i, 1); continue; }
        ctx.globalAlpha = p.life * (0.6 + 0.4 * Math.sin(t * 20 + i)); ctx.fillStyle = p.gold ? "#FFE08A" : "#A9D8FF";
        ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 6.28); ctx.fill(); }
      ctx.globalAlpha = 1;
      const wind = Math.sin(t * 0.35) * 0.5 + Math.sin(t * 1.3) * 0.15 + 0.3;
      for (const f of flakes) {
        f.y += f.v; f.x += wind * f.v * 0.7 + Math.sin(t * 1.6 + f.ph) * f.sway * 0.3;
        if (f.y > H + 12) { f.y = -12; f.x = Math.random() * W; }
        if (f.x > W + 12) f.x = -12; else if (f.x < -12) f.x = W + 12;
        if (f.soft) { const g = ctx.createRadialGradient(f.x, f.y, 0, f.x, f.y, f.r);
          g.addColorStop(0, `rgba(255,255,255,${f.a})`); g.addColorStop(1, "rgba(255,255,255,0)"); ctx.fillStyle = g; }
        else ctx.fillStyle = `rgba(255,255,255,${f.a})`;
        ctx.beginPath(); ctx.arc(f.x, f.y, f.r, 0, 6.28); ctx.fill();
      }
      if (!still) rafId = requestAnimationFrame(frame);
    };
    // Pause animation when the tab is hidden to save CPU / battery on mobile.
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) {
        if (rafId !== null) { cancelAnimationFrame(rafId); rafId = null; }
      } else if (!still && rafId === null) {
        rafId = requestAnimationFrame(frame);
      }
    });
    frame();
  }
})();
