// app.js - main loop, HUD wiring, window.app state.
// Renders the neon portal scene with the hand-written software renderer.
(function () {
  'use strict';

  var E = window.Engine3D;
  var S = window.Scene;

  var canvas = document.getElementById('c');
  var ctx = canvas.getContext('2d');

  var W = 0, H = 0, DPR = 1;

  function resize() {
    DPR = window.devicePixelRatio || 1;
    W = window.innerWidth;
    H = window.innerHeight;
    canvas.width = Math.round(W * DPR);
    canvas.height = Math.round(H * DPR);
    canvas.style.width = W + 'px';
    canvas.style.height = H + 'px';
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  }
  window.addEventListener('resize', resize);
  resize();

  // ---------- scene state ----------
  var structure = S.buildPortalStructure();      // 6 boxes -> 36 faces
  var crystals = S.buildCrystals(6);             // 6 * 8 = 48 triangles
  var ringA = S.buildRing(1.25, 24, 0.16);        // inner ring
  var ringB = S.buildRing(1.55, 28, 0.12);        // outer ring (fits inside pillar opening)
  var stars = S.buildStars(180, 1337);
  var particles = S.buildParticles(110, 4242);

  var LIGHT = E.v3norm(E.v3(0.5, 0.8, 0.35));
  var BASE_FILL = [20, 10, 50]; // dark violet glass

  var app = {
    paused: false,
    orbit: true,
    speed: 1.0,
    t: 0,
    camAngle: 0,
    gridOffset: 0,
    counts: {
      boxFaces: 36,
      crystalTris: 48,
      rings: 2,
      stars: 180,
      particles: 110
    }
  };
  window.app = app;

  // ---------- HUD ----------
  var pauseBtn = document.getElementById('pause');
  var orbitBtn = document.getElementById('orbit');
  var resetBtn = document.getElementById('reset');
  var speedInput = document.getElementById('speed');
  var speedVal = document.getElementById('speedval');
  var fpsEl = document.getElementById('fps');
  var polysEl = document.getElementById('polys');
  var partsEl = document.getElementById('parts');

  pauseBtn.addEventListener('click', function () {
    app.paused = !app.paused;
    pauseBtn.textContent = app.paused ? 'Play' : 'Pause';
  });

  orbitBtn.addEventListener('click', function () {
    app.orbit = !app.orbit;
    orbitBtn.textContent = app.orbit ? 'Orbit ON' : 'Orbit OFF';
  });

  speedInput.addEventListener('input', function () {
    app.speed = parseFloat(speedInput.value);
    speedVal.textContent = app.speed.toFixed(1) + 'x';
  });

  resetBtn.addEventListener('click', function () {
    app.paused = false;
    app.orbit = true;
    app.speed = 1.0;
    app.t = 0;
    app.camAngle = 0;
    app.gridOffset = 0;
    pauseBtn.textContent = 'Pause';
    orbitBtn.textContent = 'Orbit ON';
    speedInput.value = '1.0';
    speedVal.textContent = '1.0x';
    particles = S.buildParticles(110, 4242);
  });

  // ---------- background ----------
  function drawBackground() {
    var g = ctx.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, Math.max(W, H) * 0.75);
    g.addColorStop(0, '#1a0f3a');
    g.addColorStop(1, '#05030f');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
  }

  // ---------- stars ----------
  function drawStars(view, proj) {
    for (var i = 0; i < stars.length; i++) {
      var st = stars[i];
      var vp = E.mat4Apply(view, st);
      if (vp.z > -0.5) continue; // behind camera
      var p = E.projectPoint(vp, proj, W, H);
      if (p.x < -10 || p.x > W + 10 || p.y < -10 || p.y > H + 10) continue;
      var tw = 0.5 + 0.5 * Math.sin(app.t * st.speed + st.phase);
      var alpha = 0.15 + 0.55 * tw;
      var r = Math.min(st.size * (1 + tw * 0.5), 3);
      ctx.beginPath();
      ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(190,230,255,' + alpha.toFixed(3) + ')';
      ctx.fill();
    }
  }

  // ---------- grid floor ----------
  function drawGrid(view, proj) {
    var extent = 24;
    var step = 2;
    var off = app.gridOffset % step;
    ctx.lineWidth = 1;
    for (var i = -extent; i <= extent; i += step) {
      var li = i / step; // alternating index so cyan/magenta lines alternate
      // lines parallel to x axis (varying z)
      drawGridLine(view, proj, E.v3(-extent, 0, i + off), E.v3(extent, 0, i + off), li);
      // lines parallel to z axis (varying x)
      drawGridLine(view, proj, E.v3(i, 0, -extent), E.v3(i, 0, extent), li);
    }
  }

  function drawGridLine(view, proj, a, b, idx) {
    var va = E.mat4Apply(view, a);
    var vb = E.mat4Apply(view, b);
    if (va.z > -0.2 && vb.z > -0.2) return;
    if (va.z > -0.2) { a = clipToNear(view, a, b); va = E.mat4Apply(view, a); }
    if (vb.z > -0.2) { b = clipToNear(view, b, a); vb = E.mat4Apply(view, b); }
    var pa = E.projectPoint(va, proj, W, H);
    var pb = E.projectPoint(vb, proj, W, H);
    var dist = Math.max(1, (va.z + vb.z) / 2);
    var fade = Math.max(0, 1 - dist / 40);
    if (fade <= 0.02) return;
    var cyan = idx % 2 === 0;
    var r = cyan ? 0 : 255;
    var g = cyan ? 240 : 43;
    var bl = cyan ? 255 : 214;
    ctx.strokeStyle = 'rgba(' + r + ',' + g + ',' + bl + ',' + (0.35 * fade).toFixed(3) + ')';
    ctx.beginPath();
    ctx.moveTo(pa.x, pa.y);
    ctx.lineTo(pb.x, pb.y);
    ctx.stroke();
  }

  function clipToNear(view, p, toward) {
    // march from p toward 'toward' until z_view = -0.2
    var vp = E.mat4Apply(view, p);
    var vt = E.mat4Apply(view, toward);
    var f = (vp.z + 0.2) / (vp.z - vt.z);
    if (f < 0 || f > 1) return p;
    return E.v3(p.x + (toward.x - p.x) * f, p.y + (toward.y - p.y) * f, p.z + (toward.z - p.z) * f);
  }

  // ---------- portal structure (boxes) ----------
  function collectStructure(view, proj, out) {
    var polys = [];
    for (var b = 0; b < structure.length; b++) {
      var item = structure[b];
      var box = item.box;
      var m = E.mat4Translate(item.pos.x, item.pos.y, item.pos.z);
      // transform verts to view space
      var vv = [];
      for (var i = 0; i < box.verts.length; i++) {
        var world = E.mat4Apply(m, box.verts[i]);
        vv.push(E.mat4Apply(view, world));
      }
      for (var f = 0; f < box.faces.length; f++) {
        var face = box.faces[f];
        var pts = [];
        var depth = 0;
        var ok = true;
        for (var k = 0; k < face.verts.length; k++) {
          var vp = vv[face.verts[k]];
          if (vp.z > -0.2) { ok = false; break; }
          var p = E.projectPoint(vp, proj, W, H);
          pts.push(p);
          depth += p.depth;
        }
        if (!ok) continue;
        depth /= face.verts.length;
        var worldN = face.normal; // boxes are not rotated
        out.push({ kind: 'face', depth: depth, pts: pts, normal: worldN, neon: item.neon });
      }
    }
    return polys.length;
  }

  // ---------- crystals ----------
  function collectCrystals(view, proj, out) {
    var polys = [];
    for (var c = 0; c < crystals.length; c++) {
      var cr = crystals[c];
      var ang = cr.orbitPhase + app.t * cr.orbitSpeed;
      var cx = Math.cos(ang) * cr.orbitRadius;
      var cz = Math.sin(ang) * cr.orbitRadius;
      var cy = cr.height + Math.sin(app.t * 0.8 + cr.orbitPhase) * 0.3;
      var spin = app.t * cr.spinSpeed;
      var m = E.mat4Mul(
        E.mat4Translate(cx, cy, cz),
        E.mat4Mul(E.mat4RotY(spin), E.mat4RotX(spin * 0.7))
      );
      var mesh = cr.mesh;
      var vv = [];
      for (var i = 0; i < mesh.verts.length; i++) {
        var world = E.mat4Apply(m, mesh.verts[i]);
        vv.push(E.mat4Apply(view, world));
      }
      for (var t = 0; t < mesh.tris.length; t++) {
        var tri = mesh.tris[t];
        var va = vv[tri.a], vb = vv[tri.b], vc = vv[tri.c];
        if (va.z > -0.2 || vb.z > -0.2 || vc.z > -0.2) continue;
        // back-face cull: stored normals are inward-facing, so a visible
        // face has dot(normal, viewPos) > 0; cull the rest
        var nv = E.v3cross(E.v3sub(vb, va), E.v3sub(vc, va));
        if (E.v3dot(nv, va) < 0) continue;
        var pa = E.projectPoint(va, proj, W, H);
        var pb = E.projectPoint(vb, proj, W, H);
        var pc = E.projectPoint(vc, proj, W, H);
        // skip degenerate (edge-on) triangles
        var area = (pb.x - pa.x) * (pc.y - pa.y) - (pc.x - pa.x) * (pb.y - pa.y);
        if (Math.abs(area) < 1) continue;
        var depth = (pa.depth + pb.depth + pc.depth) / 3;
        // world normal: rotate local normal by spin (approx via matrix)
        var wn = E.v3norm(E.mat4Apply(m, E.v3(tri.normal.x, tri.normal.y, tri.normal.z)));
        out.push({ kind: 'tri', depth: depth, pts: [pa, pb, pc], normal: wn, neon: cr.neon });
      }
    }
    return polys.length;
  }

  // ---------- portal core + rings ----------
  function collectPortalCore(view, proj, out) {
    var center = E.v3(0, 3.1, 0);
    var vc = E.mat4Apply(view, center);
    if (vc.z > -0.2) return 0;
    var pc = E.projectPoint(vc, proj, W, H);
    var scale = 260 / Math.max(1, -vc.z); // world-to-pixel scale approx
    var coreR = Math.min(2.2 * scale, 55);

    // core disc participates in the shared painter's-algorithm sort
    out.push({ kind: 'core', depth: -vc.z, x: pc.x, y: pc.y, coreR: coreR });

    // two concentric rings, counter-rotating
    var polys = [];
    drawRing(ringA, view, proj, app.t * 0.9, '#00f0ff', polys);
    drawRing(ringB, view, proj, -app.t * 0.6, '#ff2bd6', polys);
    for (var i = 0; i < polys.length; i++) {
      polys[i].kind = 'ring';
      out.push(polys[i]);
    }
    return polys.length;
  }

  // ---------- unified draw pass (all items already depth-sorted) ----------
  function drawItems(items) {
    var polys = 0;
    for (var i = 0; i < items.length; i++) {
      var it = items[i];
      if (it.kind === 'core') {
        // soft halo: additive radial gradient, low alpha
        var haloR = it.coreR * 2.2;
        var g = ctx.createRadialGradient(it.x, it.y, 0, it.x, it.y, haloR);
        g.addColorStop(0, 'rgba(191,248,255,0.35)');
        g.addColorStop(0.35, 'rgba(0,240,255,0.22)');
        g.addColorStop(0.7, 'rgba(138,92,255,0.10)');
        g.addColorStop(1, 'rgba(138,92,255,0)');
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(it.x, it.y, haloR, 0, Math.PI * 2);
        ctx.fill();

        // tinted pale core, small (bright area stays under 60px radius)
        var cg = ctx.createRadialGradient(it.x, it.y, it.coreR * 0.5, it.x, it.y, it.coreR);
        cg.addColorStop(0, 'rgba(191,248,255,0.35)');
        cg.addColorStop(1, 'rgba(0,240,255,0)');
        ctx.fillStyle = cg;
        ctx.beginPath();
        ctx.arc(it.x, it.y, it.coreR, 0, Math.PI * 2);
        ctx.fill();
      } else if (it.kind === 'ring') {
        ctx.strokeStyle = it.neon;
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.moveTo(it.pts[0].x, it.pts[0].y);
        for (var k = 1; k < it.pts.length; k++) ctx.lineTo(it.pts[k].x, it.pts[k].y);
        ctx.closePath();
        ctx.stroke();
      } else {
        var shade = E.flatShade(it.normal, LIGHT, BASE_FILL, it.neon);
        E.fillPoly(ctx, it.pts, shade.fill, it.neon, it.kind === 'face' ? 1.2 : 1);
      }
      polys++;
    }
    return polys;
  }

  function drawRing(segs, view, proj, rot, neon, out) {
    var m = E.mat4Mul(E.mat4Translate(0, 3.1, 0), E.mat4RotZ(rot));
    for (var i = 0; i < segs.length; i++) {
      var seg = segs[i];
      var pts = [];
      var depth = 0;
      var ok = true;
      for (var k = 0; k < seg.verts.length; k++) {
        var world = E.mat4Apply(m, seg.verts[k]);
        var vp = E.mat4Apply(view, world);
        if (vp.z > -0.2) { ok = false; break; }
        var p = E.projectPoint(vp, proj, W, H);
        pts.push(p);
        depth += p.depth;
      }
      if (!ok) continue;
      out.push({ depth: depth / 4, pts: pts, neon: neon });
    }
  }

  // ---------- particles ----------
  function updateParticles(dt) {
    for (var i = 0; i < particles.length; i++) {
      var p = particles[i];
      p.y += p.vy * dt;
      p.x += Math.sin(app.t * 1.3 + p.phase) * p.drift * dt;
      if (p.y > 8.5) {
        var np = S.spawnParticle(S.mulberry32((i * 7919 + 13) | 0), false);
        particles[i] = np;
      }
    }
  }

  function drawParticles(view, proj) {
    var count = 0;
    for (var i = 0; i < particles.length; i++) {
      var p = particles[i];
      var vp = E.mat4Apply(view, E.v3(p.x, p.y, p.z));
      if (vp.z > -0.2) continue;
      var pr = E.projectPoint(vp, proj, W, H);
      if (pr.x < -8 || pr.x > W + 8 || pr.y < -8 || pr.y > H + 8) continue;
      var tw = 0.6 + 0.4 * Math.sin(app.t * 2 + p.phase);
      var r = Math.min(p.size * tw, 3); // small bright cores (<= 6 px)
      var cyan = p.hue === 'cyan';
      var cr = cyan ? 0 : 255, cg = cyan ? 240 : 43, cb = cyan ? 255 : 214;
      // soft halo
      var halo = ctx.createRadialGradient(pr.x, pr.y, 0, pr.x, pr.y, r * 3);
      halo.addColorStop(0, 'rgba(' + cr + ',' + cg + ',' + cb + ',0.30)');
      halo.addColorStop(1, 'rgba(' + cr + ',' + cg + ',' + cb + ',0)');
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(pr.x, pr.y, r * 3, 0, Math.PI * 2);
      ctx.fill();
      // bright core
      ctx.beginPath();
      ctx.arc(pr.x, pr.y, r, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(' + cr + ',' + cg + ',' + cb + ',' + (0.5 + 0.3 * tw).toFixed(3) + ')';
      ctx.fill();
      count++;
    }
    return count;
  }

  // ---------- main loop ----------
  var lastTime = performance.now();
  var fpsAccum = 0, fpsCount = 0, fpsTimer = 0;

  function frame(now) {
    var realDelta = (now - lastTime) / 1000;
    lastTime = now;
    var dt = Math.min(realDelta, 0.05);

    if (!app.paused) {
      var sdt = dt * app.speed;
      app.t += sdt;
      if (app.orbit) {
        app.camAngle += sdt * 0.25;
        app.gridOffset += sdt * 1.2;
      }
      updateParticles(sdt);
    }

    render();

    // FPS display (may update even while paused)
    fpsAccum += realDelta;
    fpsCount++;
    fpsTimer += realDelta;
    if (fpsTimer >= 0.5) {
      var fps = fpsCount / fpsAccum;
      fpsEl.textContent = String(Math.round(fps));
      fpsAccum = 0;
      fpsCount = 0;
      fpsTimer = 0;
    }

    requestAnimationFrame(frame);
  }

  function render() {
    drawBackground();

    var aspect = W / Math.max(1, H);
    var proj = E.makePerspective(Math.PI / 3, aspect, 0.1, 200);

    // camera orbits on a circle around the portal
    var dist = 11;
    var camH = 4.5;
    var eye = E.v3(
      Math.cos(app.camAngle) * dist,
      camH,
      Math.sin(app.camAngle) * dist
    );
    var target = E.v3(0, 2.8, 0);
    var view = E.lookAt(eye, target, E.v3(0, 1, 0));

    var polys = 0;
    var items = [];
    drawStars(view, proj);
    drawGrid(view, proj);
    collectStructure(view, proj, items);
    collectPortalCore(view, proj, items);
    collectCrystals(view, proj, items);
    // one shared painter's-algorithm sort for structure, core, rings and crystals
    E.depthSortBackToFront(items);
    polys = drawItems(items);
    var drawn = drawParticles(view, proj);

    polysEl.textContent = String(polys);
    partsEl.textContent = String(particles.length);
  }

  requestAnimationFrame(frame);
})();