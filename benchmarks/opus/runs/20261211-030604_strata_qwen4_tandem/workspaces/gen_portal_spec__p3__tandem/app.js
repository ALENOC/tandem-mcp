// app.js - main loop, simulation clock, HUD wiring, drawing
(function () {
  'use strict';

  var E = window.Engine3D;
  var S = window.Scene;
  var v3 = E.v3;

  var canvas = document.getElementById('c');
  var ctx = canvas.getContext('2d');
  var renderer = E.createRenderer(ctx);

  var W = 0, H = 0, DPR = 1;
  var bgGrad = null;

  function resize() {
    DPR = window.devicePixelRatio || 1;
    W = window.innerWidth;
    H = window.innerHeight;
    canvas.width = Math.round(W * DPR);
    canvas.height = Math.round(H * DPR);
    canvas.style.width = W + 'px';
    canvas.style.height = H + 'px';
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    bgGrad = null; // invalidate cached gradient on resize
  }
  window.addEventListener('resize', resize);
  resize();

  // ---------- simulation state (single clock) ----------
  var INIT = { time: 0, camAngle: 0, gridOffset: 0 };

  var app = {
    paused: false,
    orbit: true,
    speed: 1,
    time: INIT.time,
    camAngle: INIT.camAngle,
    gridOffset: INIT.gridOffset,
    polys: 0,
    particles: S.makeParticles(110),
    stars: S.makeStars(180),
    crystals: S.makeCrystals()
  };
  window.app = app; // exposed, mutated in place, never replaced

  var structure = S.buildStructure(); // 36 faces

  // ---------- HUD ----------
  var elFps = document.getElementById('fps');
  var elPolys = document.getElementById('polys');
  var elParts = document.getElementById('parts');
  var btnPause = document.getElementById('btnPause');
  var btnOrbit = document.getElementById('btnOrbit');
  var btnReset = document.getElementById('btnReset');
  var speedSlider = document.getElementById('speed');
  var speedVal = document.getElementById('speedVal');

  elParts.textContent = 'PARTS: ' + app.particles.length;

  btnPause.addEventListener('click', function () {
    app.paused = !app.paused;
    btnPause.textContent = app.paused ? 'Play' : 'Pause';
  });

  btnOrbit.addEventListener('click', function () {
    app.orbit = !app.orbit;
    btnOrbit.textContent = app.orbit ? 'Orbit ON' : 'Orbit OFF';
  });

  btnReset.addEventListener('click', function () {
    app.paused = false;
    app.orbit = true;
    app.speed = 1;
    app.time = INIT.time;
    app.camAngle = INIT.camAngle;
    app.gridOffset = INIT.gridOffset;
    speedSlider.value = '1';
    speedVal.textContent = '1.0x';
    btnPause.textContent = 'Pause';
    btnOrbit.textContent = 'Orbit ON';
  });

  speedSlider.addEventListener('input', function () {
    app.speed = parseFloat(speedSlider.value);
    speedVal.textContent = app.speed.toFixed(1) + 'x';
  });

  // ---------- drawing helpers ----------
  function drawBackground() {
    if (!bgGrad) {
      bgGrad = ctx.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, Math.max(W, H) * 0.75);
      bgGrad.addColorStop(0, '#120a2a');
      bgGrad.addColorStop(1, '#03020a');
    }
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, W, H);
  }

  function drawStars() {
    for (var i = 0; i < app.stars.length; i++) {
      var st = app.stars[i];
      var a = 0.25 + 0.55 * (0.5 + 0.5 * Math.sin(st.phase + app.time * st.twinkle));
      ctx.globalAlpha = a;
      ctx.fillStyle = st.hue;
      ctx.beginPath();
      ctx.arc(st.x * W, st.y * H, st.r, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  }

  function drawGrid(cam, fovScale) {
    var spacing = 1.5;
    var extent = 18;
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.strokeStyle = 'rgba(0,229,255,0.35)';
    ctx.lineWidth = 1;

    // Lines running along x, scrolling toward the viewer via gridOffset.
    var base = app.gridOffset % spacing;
    for (var zi = 0; zi <= Math.floor((2 * extent) / spacing); zi++) {
      var z = -extent + zi * spacing + base;
      var a = E.toView(cam, v3(-extent, 0, z));
      var b = E.toView(cam, v3(extent, 0, z));
      var pa = E.project(cam, a, fovScale, W, H);
      var pb = E.project(cam, b, fovScale, W, H);
      if (!pa || !pb) continue;
      ctx.beginPath();
      ctx.moveTo(pa.x, pa.y);
      ctx.lineTo(pb.x, pb.y);
      ctx.stroke();
    }
    // Static lines along z.
    for (var xi = -extent; xi <= extent; xi += spacing) {
      var c = E.toView(cam, v3(xi, 0, -extent));
      var d = E.toView(cam, v3(xi, 0, extent));
      var pc = E.project(cam, c, fovScale, W, H);
      var pd = E.project(cam, d, fovScale, W, H);
      if (!pc || !pd) continue;
      ctx.beginPath();
      ctx.moveTo(pc.x, pc.y);
      ctx.lineTo(pd.x, pd.y);
      ctx.stroke();
    }
    ctx.restore();
  }

  // Pre-rendered glow sprites (soft glow + small bright core) so we never
  // use shadowBlur on many shapes per frame.
  function hexToRgba(hex, a) {
    var h = hex.slice(1);
    var r = parseInt(h.slice(0, 2), 16);
    var g = parseInt(h.slice(2, 4), 16);
    var b = parseInt(h.slice(4, 6), 16);
    return 'rgba(' + r + ',' + g + ',' + b + ',' + a + ')';
  }

  function makeGlowSprite(hex, size) {
    var c = document.createElement('canvas');
    c.width = c.height = size;
    var g2 = c.getContext('2d');
    var grad = g2.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
    grad.addColorStop(0, hexToRgba(hex, 0.9));
    grad.addColorStop(0.25, hexToRgba(hex, 0.45));
    grad.addColorStop(1, hexToRgba(hex, 0));
    g2.fillStyle = grad;
    g2.fillRect(0, 0, size, size);
    return c;
  }

  var glowSprites = {};
  function glowSprite(hex) {
    if (!glowSprites[hex]) glowSprites[hex] = makeGlowSprite(hex, 64);
    return glowSprites[hex];
  }

  var portalSprite = null;
  var coreSprite = null;
  function getPortalSprite() {
    if (portalSprite) return portalSprite;
    var size = 256;
    var c = document.createElement('canvas');
    c.width = c.height = size;
    var g2 = c.getContext('2d');
    var grad = g2.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
    grad.addColorStop(0, 'rgba(138,92,255,0.30)');
    grad.addColorStop(0.45, 'rgba(0,229,255,0.22)');
    grad.addColorStop(0.8, 'rgba(255,43,214,0.14)');
    grad.addColorStop(1, 'rgba(255,43,214,0)');
    g2.fillStyle = grad;
    g2.fillRect(0, 0, size, size);
    portalSprite = c;
    return c;
  }

  function getCoreSprite() {
    if (coreSprite) return coreSprite;
    var size = 64;
    var c = document.createElement('canvas');
    c.width = c.height = size;
    var g2 = c.getContext('2d');
    var grad = g2.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
    grad.addColorStop(0, 'rgba(0,229,255,0.55)');
    grad.addColorStop(0.3, 'rgba(138,92,255,0.30)');
    grad.addColorStop(1, 'rgba(138,92,255,0)');
    g2.fillStyle = grad;
    g2.fillRect(0, 0, size, size);
    coreSprite = c;
    return c;
  }

  function drawPortalCore(cam, fovScale) {
    var center = v3(0, 3.0, 0);
    var cv = E.toView(cam, center);
    var cp = E.project(cam, cv, fovScale, W, H);
    if (!cp) return;
    var radius = 2.0 * fovScale / cv.z;

    // Soft translucent disc: cyan/magenta/violet gradient, never solid white.
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.drawImage(getPortalSprite(), cp.x - radius, cp.y - radius, radius * 2, radius * 2);

    // Small bright core (not white: violet-cyan tint).
    var coreR = radius * 0.35;
    ctx.globalAlpha = 0.8;
    ctx.shadowColor = '#8a5cff';
    ctx.shadowBlur = 18; // <= 18, single shape only
    ctx.drawImage(getCoreSprite(), cp.x - coreR, cp.y - coreR, coreR * 2, coreR * 2);
    ctx.shadowBlur = 0;
    ctx.restore();

    // Two counter-rotating rings in the portal plane (x-y plane at z=0).
    drawRing(cam, fovScale, center, 2.1, app.time * 0.9, S.CYAN);
    drawRing(cam, fovScale, center, 2.5, -app.time * 0.7, S.MAGENTA);
  }

  function drawRing(cam, fovScale, center, r, rot, color) {
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.globalAlpha = 0.6;
    ctx.beginPath();
    var started = false;
    var segs = 40;
    for (var i = 0; i <= segs; i++) {
      var a = rot + (i / segs) * Math.PI * 2;
      // Ring is a dashed arc set: skip a gap so rotation is visible.
      var gap = (i % 10) < 2;
      if (gap) { started = false; continue; }
      var p = v3(center.x + Math.cos(a) * r, center.y + Math.sin(a) * r, center.z);
      var pv = E.toView(cam, p);
      var pp = E.project(cam, pv, fovScale, W, H);
      if (!pp) { started = false; continue; }
      if (!started) { ctx.moveTo(pp.x, pp.y); started = true; }
      else ctx.lineTo(pp.x, pp.y);
    }
    ctx.stroke();
    ctx.restore();
  }

  function drawParticles(cam, fovScale) {
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = 0.55;
    for (var i = 0; i < app.particles.length; i++) {
      var p = app.particles[i];
      var pv = E.toView(cam, v3(p.x, p.y, p.z));
      var pp = E.project(cam, pv, fovScale, W, H);
      if (!pp) continue;
      var r = Math.max(2, p.size * fovScale / pv.z * 0.3);
      ctx.drawImage(glowSprite(p.color), pp.x - r, pp.y - r, r * 2, r * 2);
    }
    ctx.restore();
  }

  // ---------- main loop ----------
  var lastTs = 0;
  var fpsAccum = 0;
  var fpsCount = 0;
  var fpsShown = 0;

  function frame(ts) {
    var rawDt = lastTs ? (ts - lastTs) / 1000 : 0;
    lastTs = ts;
    var dt = Math.min(rawDt, 0.05); // clamp

    // FPS from real time.
    if (rawDt > 0) {
      fpsAccum += rawDt;
      fpsCount++;
      if (fpsAccum >= 0.5) {
        fpsShown = Math.round(fpsCount / fpsAccum);
        fpsAccum = 0;
        fpsCount = 0;
      }
    }

    // Single simulation clock: dt * speed, zero when paused.
    var simDt = app.paused ? 0 : dt * app.speed;
    app.time += simDt;

    // Camera angle and grid scroll advance only when not paused AND orbit ON.
    if (!app.paused && app.orbit) {
      app.camAngle += simDt * 0.25;
      app.gridOffset += simDt * 2.0;
    }

    // Crystals orbit and spin.
    for (var i = 0; i < app.crystals.length; i++) {
      var cr = app.crystals[i];
      cr.angle += simDt * cr.orbitSpeed;
      cr.spin += simDt * cr.spinSpeed;
    }

    // Particles rise, respawn at the bottom when they reach the top.
    for (var j = 0; j < app.particles.length; j++) {
      var p = app.particles[j];
      p.y += simDt * p.vy;
      if (p.y > 7.5) {
        var np = S.spawnParticle(false);
        p.x = np.x; p.z = np.z; p.y = np.y; p.vy = np.vy; p.size = np.size; p.color = np.color;
      }
    }

    // ---------- draw every frame, even when paused ----------
    drawBackground();
    drawStars();

    var camRadius = 14;
    var camHeight = 5.5;
    var eye = v3(
      Math.cos(app.camAngle) * camRadius,
      camHeight,
      Math.sin(app.camAngle) * camRadius
    );
    var cam = E.makeCamera(eye, v3(0, 3.0, 0), v3(0, 1, 0));
    var fovScale = H * 1.1;

    drawGrid(cam, fovScale);

    renderer.clear();
    for (var k = 0; k < structure.length; k++) {
      var f = structure[k];
      renderer.addPoly(f.pts, f.fill, f.edge, f.glow);
    }
    for (var c = 0; c < app.crystals.length; c++) {
      S.addCrystalFaces(renderer, app.crystals[c], app.time);
    }
    app.polys = renderer.render(cam, fovScale, W, H, E.v3norm(v3(0.4, 0.8, 0.5)));

    drawPortalCore(cam, fovScale);
    drawParticles(cam, fovScale);

    elFps.textContent = 'FPS: ' + fpsShown;
    elPolys.textContent = 'POLYS: ' + app.polys;

    requestAnimationFrame(frame);
  }

  requestAnimationFrame(frame);
})();