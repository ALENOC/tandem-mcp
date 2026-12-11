/* app.js - neon portal demo: render loop, HUD wiring, simulation clock.
 * Depends on Engine3D and Scene (loaded first). Exposes window.app.
 */
(function (global) {
  'use strict';

  var E = global.Engine3D;
  var S = global.Scene;

  var canvas = document.getElementById('c');
  var ctx = canvas.getContext('2d');

  var hudFps = document.getElementById('fps');
  var hudPolys = document.getElementById('polys');
  var hudParts = document.getElementById('parts');
  var pauseBtn = document.getElementById('pauseBtn');
  var orbitBtn = document.getElementById('orbitBtn');
  var resetBtn = document.getElementById('resetBtn');
  var speedInput = document.getElementById('speed');
  var speedLabel = document.getElementById('speedLabel');

  // ---------- initial state ----------
  var INIT_CAM_ANGLE = 0.6;
  var INIT_GRID_OFFSET = 0;

  var paused = false;
  var orbit = true;
  var speed = 1;
  var time = 0;          // simulation clock (seconds), advances only when not paused
  var camAngle = INIT_CAM_ANGLE;
  var gridOffset = INIT_GRID_OFFSET;

  var CAM_RADIUS = 11;
  var CAM_HEIGHT = 5.5;
  var CAM_SPEED = 0.25;      // radians per sim second
  var GRID_SPEED = 1.6;      // grid units per sim second
  var RING_A_SPEED = 0.9;    // ring A rotation (rad/s)
  var RING_B_SPEED = -0.7;   // ring B rotates the opposite way

  var stars = S.stars;
  var particles = S.particles;

  // ---------- resize ----------
  var bgGrad = null;
  function resize() {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
    // build the background gradient once per resize, not per frame
    bgGrad = ctx.createRadialGradient(
      canvas.width / 2, canvas.height / 2, 0,
      canvas.width / 2, canvas.height / 2, Math.max(canvas.width, canvas.height) * 0.75);
    bgGrad.addColorStop(0, '#1a0b3a');
    bgGrad.addColorStop(1, '#05020f');
  }
  window.addEventListener('resize', resize);
  resize();

  // ---------- HUD ----------
  function syncHud() {
    pauseBtn.textContent = paused ? 'Play' : 'Pause';
    orbitBtn.textContent = orbit ? 'Orbit ON' : 'Orbit OFF';
    speedInput.value = String(speed);
    speedLabel.textContent = speed.toFixed(1) + 'x';
  }

  pauseBtn.addEventListener('click', function () {
    paused = !paused;
    syncHud();
  });
  orbitBtn.addEventListener('click', function () {
    orbit = !orbit;
    syncHud();
  });
  resetBtn.addEventListener('click', function () {
    paused = false;
    orbit = true;
    speed = 1;
    camAngle = INIT_CAM_ANGLE;
    gridOffset = INIT_GRID_OFFSET;
    syncHud();
  });
  speedInput.addEventListener('input', function () {
    speed = Number(speedInput.value);
    speedLabel.textContent = speed.toFixed(1) + 'x';
  });
  syncHud();

  // ---------- background: dark radial-gradient space (cached gradient) ----------
  function drawBackground(w, h) {
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, w, h);
  }

  // ---------- cyber grid floor (magenta/cyan, scrolls toward camera) ----------
  // world-space rows/columns from scene.js, projected through the perspective
  // projection with near-plane clipping so rows compress near the horizon
  // and columns converge to the vanishing point
  function drawGridLine(viewProj, w, h, a, b, color, alpha) {
    var NEAR = 0.1;
    var ca = E.m4xform(viewProj, a);
    var cb = E.m4xform(viewProj, b);
    if (ca.w < NEAR && cb.w < NEAR) return;
    if (ca.w < NEAR) {
      var t = (NEAR - ca.w) / (cb.w - ca.w);
      ca = { x: ca.x + (cb.x - ca.x) * t, y: ca.y + (cb.y - ca.y) * t, z: ca.z + (cb.z - ca.z) * t, w: NEAR };
    } else if (cb.w < NEAR) {
      var t2 = (NEAR - cb.w) / (ca.w - cb.w);
      cb = { x: cb.x + (ca.x - cb.x) * t2, y: cb.y + (ca.y - cb.y) * t2, z: cb.z + (ca.z - cb.z) * t2, w: NEAR };
    }
    var pa = E.project(ca, w, h);
    var pb = E.project(cb, w, h);
    if (!pa || !pb) return;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pa.x, pa.y);
    ctx.lineTo(pb.x, pb.y);
    ctx.stroke();
    ctx.restore();
  }

  function drawGrid(viewProj, w, h) {
    var off = gridOffset % S.GRID_SPACING;
    var half = S.GRID_HALF;
    var i;
    // columns at fixed x (converge to the vanishing point)
    for (i = 0; i < S.gridCols.length; i++) {
      var col = S.gridCols[i];
      drawGridLine(viewProj, w, h,
        E.v3(col.x, 0, -half), E.v3(col.x, 0, half), col.color, 0.35);
    }
    // rows at constant z, scrolling toward the camera
    for (i = 0; i < S.gridRows.length; i++) {
      var row = S.gridRows[i];
      var z = row.z + off;
      drawGridLine(viewProj, w, h,
        E.v3(-half, 0, z), E.v3(half, 0, z), row.color, 0.35);
    }
  }

  // ---------- portal core: glowing disc + two counter-rotating rings ----------
  function drawPortal(viewProj, w, h) {
    var c = S.PORTAL_CENTER;
    var cc = E.m4xform(viewProj, c);
    if (cc.w > 1e-4) {
      var s = E.project(cc, w, h);
      if (s) {
        var scale = 900 / cc.w; // world-to-screen scale approximation
        var discR = 1.7 * scale;
        // soft halo from a cached gradient sprite (low alpha, no per-frame blur)
        E.drawGlow(ctx, S.COLORS.violet, discR, s.x, s.y, 0.5);
        // glowing disc: filled radial gradient, cyan center fading to transparent
        var dg = ctx.createRadialGradient(s.x, s.y, 0, s.x, s.y, discR);
        dg.addColorStop(0, 'rgba(0, 240, 255, 0.85)');
        dg.addColorStop(0.45, 'rgba(0, 240, 255, 0.35)');
        dg.addColorStop(1, 'rgba(0, 240, 255, 0)');
        ctx.save();
        ctx.fillStyle = dg;
        ctx.beginPath();
        ctx.arc(s.x, s.y, discR, 0, Math.PI * 2);
        ctx.fill();
        // small bright core
        ctx.globalAlpha = 0.9;
        ctx.fillStyle = S.COLORS.cyan;
        ctx.beginPath();
        ctx.arc(s.x, s.y, Math.max(2, discR * 0.12), 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();

        // two concentric rings rotating in opposite directions
        drawRing(s.x, s.y, discR * 0.85, time * RING_A_SPEED, S.COLORS.cyan, 0.8);
        drawRing(s.x, s.y, discR * 1.05, time * RING_B_SPEED, S.COLORS.magenta, 0.8);
        // count the disc and the two rings as polygons drawn this frame
        E.countPoly(3);
      }
    }
  }

  function drawRing(cx, cy, r, angle, color, alpha) {
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.beginPath();
    // full stroked circle plus a bright marker dot at the rotation angle,
    // so the opposite rotation directions are visible without per-frame blur
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(cx + Math.cos(angle) * r, cy + Math.sin(angle) * r, 2.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  // ---------- crystals: orbit, spin, bob ----------
  function drawCrystals(viewProj, camPos, w, h) {
    var c = S.PORTAL_CENTER;
    for (var i = 0; i < S.CRYSTAL_COUNT; i++) {
      var a = time * 0.5 + (i / S.CRYSTAL_COUNT) * Math.PI * 2;
      var pos = E.v3(
        c.x + Math.cos(a) * S.CRYSTAL_ORBIT_R,
        c.y + Math.sin(time * 1.3 + i) * 0.5,
        c.z + Math.sin(a) * S.CRYSTAL_ORBIT_R
      );
      var model = E.m4mul(
        E.m4translate(pos.x, pos.y, pos.z),
        E.m4mul(E.m4rotY(time * 1.7 + i), E.m4rotX(time * 1.1 + i * 0.7))
      );
      E.drawMesh(ctx, S.crystalMesh, model, viewProj, camPos, w, h, { glow: 10 });
    }
  }

  // ---------- stars: twinkling (bright core + cached halo sprite) ----------
  function drawStars(viewProj, w, h) {
    for (var i = 0; i < stars.length; i++) {
      var st = stars[i];
      var tw = 0.5 + 0.5 * Math.sin(time * st.tw + st.phase);
      var a = 0.25 + 0.65 * tw;
      var c = E.m4xform(viewProj, st);
      if (c.w > 1e-4) {
        var s = E.project(c, w, h);
        if (s && s.x > -20 && s.y > -20 && s.x < w + 20 && s.y < h + 20) {
          E.drawGlow(ctx, st.color, st.radius * 3, s.x, s.y, a * 0.5);
          ctx.save();
          ctx.globalAlpha = a;
          ctx.fillStyle = st.color;
          ctx.beginPath();
          ctx.arc(s.x, s.y, st.radius, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }
      }
    }
  }

  // ---------- particles: rise upward, respawn at the bottom ----------
  function drawParticles(viewProj, w, h) {
    for (var i = 0; i < particles.length; i++) {
      var p = particles[i];
      var c = E.m4xform(viewProj, p);
      if (c.w > 1e-4) {
        var s = E.project(c, w, h);
        if (s && s.x > -20 && s.y > -20 && s.x < w + 20 && s.y < h + 20) {
          E.drawGlow(ctx, p.color, p.radius * 3, s.x, s.y, 0.3);
          ctx.save();
          ctx.globalAlpha = 0.55;
          ctx.fillStyle = p.color;
          ctx.beginPath();
          ctx.arc(s.x, s.y, p.radius, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }
      }
    }
  }

  // ---------- simulation step (only advances when not paused) ----------
  function step(dt) {
    time += dt * speed;
    if (orbit) {
      camAngle += CAM_SPEED * dt * speed;
      gridOffset += GRID_SPEED * dt * speed;
    }
    for (var i = 0; i < particles.length; i++) {
      var p = particles[i];
      p.y += p.vy * dt * speed;
      if (p.y > 7) {
        p.y = 1;
        p.x = (Math.random() - 0.5) * 3;
        p.z = (Math.random() - 0.5) * 1;
      }
    }
  }

  // ---------- render ----------
  function render() {
    var w = canvas.width, h = canvas.height;
    E.resetPolyCount();
    drawBackground(w, h);

    var c = S.PORTAL_CENTER;
    var camPos = E.v3(
      c.x + Math.cos(camAngle) * CAM_RADIUS,
      CAM_HEIGHT,
      c.z + Math.sin(camAngle) * CAM_RADIUS
    );
    var view = E.m4lookAt(camPos, c, E.v3(0, 1, 0));
    var proj = E.m4perspective(Math.PI / 3, w / h, 0.1, 200);
    var viewProj = E.m4mul(proj, view);

    drawStars(viewProj, w, h);
    drawGrid(viewProj, w, h);

    for (var i = 0; i < S.structure.length; i++) {
      var b = S.structure[i];
      E.drawMesh(ctx, b.mesh, b.model, viewProj, camPos, w, h, { glow: 12 });
    }
    drawPortal(viewProj, w, h);
    drawCrystals(viewProj, camPos, w, h);
    drawParticles(viewProj, w, h);

    // every filled primitive drawn this frame (box faces + crystal triangles)
    return E.lastPolyCount;
  }

  // ---------- main loop ----------
  var last = performance.now();
  var fpsAccum = 0, fpsFrames = 0, fps = 0;

  function frame(now) {
    var dt = (now - last) / 1000;
    last = now;
    if (dt > 0.1) dt = 0.1;

    if (!paused) step(dt);
    var polys = render();

    fpsAccum += dt; fpsFrames++;
    if (fpsAccum >= 0.5) {
      fps = Math.round(fpsFrames / fpsAccum);
      fpsAccum = 0; fpsFrames = 0;
    }
    hudFps.textContent = 'FPS: ' + fps;
    hudPolys.textContent = 'POLYS: ' + polys;
    hudParts.textContent = 'PARTS: ' + particles.length;

    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  // ---------- public state ----------
  global.app = {
    get paused() { return paused; },
    get orbit() { return orbit; },
    get speed() { return speed; },
    get time() { return time; },
    get camAngle() { return camAngle; },
    get gridOffset() { return gridOffset; },
    counts: { boxFaces: 36, crystalTris: 48, stars: 180, particles: 110 },
    stars: stars,
    particles: particles
  };
})(window);