// scene.js - builds the neon portal scene: boxes, crystals, portal disc/rings,
// cyber grid floor, stars and rising particles. All animation derives from app.time.
(function () {
  "use strict";

  var E = window.Engine3D;
  var v3 = E.v3;

  var STAR_COUNT = 180;
  var PARTICLE_COUNT = 110;
  var BOX_FACE_COUNT = 36;   // 6 boxes x 6 faces
  var CRYSTAL_TRI_COUNT = 48; // 6 octahedra x 8 triangles

  var NEON = [
    { r: 0, g: 240, b: 255 },   // cyan #00f0ff
    { r: 255, g: 43, b: 214 },  // magenta #ff2bd6
    { r: 138, g: 92, b: 255 }   // violet #8a5cff
  ];

  function hexToRgb(hex) {
    return {
      r: parseInt(hex.slice(1, 3), 16),
      g: parseInt(hex.slice(3, 5), 16),
      b: parseInt(hex.slice(5, 7), 16)
    };
  }
  var CYAN = hexToRgb("#00f0ff");
  var MAGENTA = hexToRgb("#ff2bd6");
  var VIOLET = hexToRgb("#8a5cff");

  // deterministic pseudo-random so reset is reproducible
  function rnd(seed) {
    var x = Math.sin(seed * 127.1 + 311.7) * 43758.5453;
    return x - Math.floor(x);
  }

  // ---------- stars ----------
  var stars = [];
  for (var i = 0; i < STAR_COUNT; i++) {
    stars.push({
      x: rnd(i * 3 + 1),          // 0..1 screen fraction
      y: rnd(i * 3 + 2),
      size: 0.6 + rnd(i * 3 + 3) * 1.6,
      phase: rnd(i * 7 + 4) * Math.PI * 2,
      speed: 0.8 + rnd(i * 5 + 5) * 2.2,
      hue: NEON[i % 3]
    });
  }

  // ---------- particles ----------
  var particles = [];
  for (var j = 0; j < PARTICLE_COUNT; j++) {
    particles.push({
      seed: j,
      angle: rnd(j * 11 + 1) * Math.PI * 2,
      radius: 0.4 + rnd(j * 11 + 2) * 2.2,
      speed: 0.6 + rnd(j * 11 + 3) * 1.4,
      offset: rnd(j * 11 + 4),
      hue: NEON[j % 3]
    });
  }

  // ---------- static box geometry (portal structure) ----------
  // 6 boxes: wide lower platform, smaller upper platform, twin pillars,
  // lintel across pillar tops, crown cap on the lintel.
  var boxPolys = [];
  var dark = { r: 26, g: 20, b: 58 };
  var mid = { r: 40, g: 28, b: 84 };
  boxPolys = boxPolys.concat(E.boxFaces(0, 0.35, 0, 7.0, 0.7, 4.5, dark, "rgba(0,240,255,0.35)"));
  boxPolys = boxPolys.concat(E.boxFaces(0, 1.05, 0, 5.0, 0.7, 3.2, mid, "rgba(138,92,255,0.35)"));
  boxPolys = boxPolys.concat(E.boxFaces(-2.0, 3.2, 0, 0.7, 3.6, 0.7, mid, "rgba(0,240,255,0.4)"));
  boxPolys = boxPolys.concat(E.boxFaces(2.0, 3.2, 0, 0.7, 3.6, 0.7, mid, "rgba(0,240,255,0.4)"));
  boxPolys = boxPolys.concat(E.boxFaces(0, 5.25, 0, 4.7, 0.6, 0.8, dark, "rgba(255,43,214,0.4)"));
  boxPolys = boxPolys.concat(E.boxFaces(0, 5.85, 0, 2.2, 0.6, 0.9, mid, "rgba(138,92,255,0.4)"));

  var PORTAL_CENTER = v3(0, 3.2, 0);

  // ---------- draw functions ----------

  function drawBackground(ctx, w, h) {
    var g = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h) * 0.75);
    g.addColorStop(0, "#120a2a");
    g.addColorStop(1, "#04020a");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
  }

  function drawStars(ctx, w, h, time) {
    for (var i = 0; i < stars.length; i++) {
      var s = stars[i];
      var tw = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(time * s.speed + s.phase));
      ctx.globalAlpha = tw * 0.8;
      ctx.fillStyle = "rgb(" + s.hue.r + "," + s.hue.g + "," + s.hue.b + ")";
      ctx.beginPath();
      ctx.arc(s.x * w, s.y * h, s.size, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  }

  function drawGrid(ctx, cam, w, h, gridOffset) {
    var y = -0.05; // just below the platform
    var extent = 14;
    var step = 1.4;
    ctx.lineWidth = 1;
    var off = gridOffset % step;
    for (var pass = 0; pass < 2; pass++) {
      var col = pass === 0 ? "rgba(0,240,255,0.28)" : "rgba(138,92,255,0.28)";
      ctx.strokeStyle = col;
      ctx.shadowColor = pass === 0 ? "rgba(0,240,255,0.5)" : "rgba(138,92,255,0.5)";
      ctx.shadowBlur = 6;
      ctx.beginPath();
      var k;
      for (k = -extent; k <= extent; k += step) {
        // lines parallel to X, scrolling along Z
        var z = k + off;
        var a = projectLine(ctx, cam, v3(-extent, y, z), v3(extent, y, z), w, h);
        // lines parallel to Z
        var x = k;
        projectLine(ctx, cam, v3(x, y, -extent), v3(x, y, extent), w, h);
      }
      ctx.stroke();
    }
    ctx.shadowBlur = 0;
  }

  function projectLine(ctx, cam, a, b, w, h) {
    var va = E.toView ? E.toView(cam, a) : null;
    // toView is not exported; do it inline via projection of both endpoints
    var pa = projectPoint(cam, a, w, h);
    var pb = projectPoint(cam, b, w, h);
    if (pa && pb) {
      ctx.moveTo(pa.x, pa.y);
      ctx.lineTo(pb.x, pb.y);
    }
  }

  function projectPoint(cam, p, w, h) {
    var d = E.v3sub(p, cam.eye);
    var vp = v3(E.v3dot(d, cam.r), E.v3dot(d, cam.u), E.v3dot(d, cam.f));
    return E.project(cam, vp, w, h);
  }

  function drawPortal(ctx, cam, w, h, time, ringAngle) {
    // soft glowing disc: radial gradient, saturated violet core (never white)
    var c = projectPoint(cam, PORTAL_CENTER, w, h);
    if (!c) return;
    var edge = projectPoint(cam, v3(1.6, PORTAL_CENTER.y, 0), w, h);
    var rad = edge ? Math.max(8, Math.abs(edge.x - c.x)) : 40;

    var g = ctx.createRadialGradient(c.x, c.y, 0, c.x, c.y, rad);
    g.addColorStop(0, "rgba(138,92,255,0.85)");
    g.addColorStop(0.45, "rgba(80,40,200,0.45)");
    g.addColorStop(1, "rgba(20,8,60,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(c.x, c.y, rad, 0, Math.PI * 2);
    ctx.fill();

    // small bright core, still saturated (cyan, not white)
    ctx.fillStyle = "rgba(0,240,255,0.9)";
    ctx.shadowColor = "rgba(0,240,255,0.8)";
    ctx.shadowBlur = 18;
    ctx.beginPath();
    ctx.arc(c.x, c.y, Math.max(2, rad * 0.08), 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;

    // two concentric rings rotating in opposite directions
    drawRing(ctx, cam, w, h, 1.7, ringAngle, "rgba(0,240,255,0.9)", "rgba(0,240,255,0.6)");
    drawRing(ctx, cam, w, h, 1.15, -ringAngle * 1.4, "rgba(255,43,214,0.9)", "rgba(255,43,214,0.6)");
  }

  function drawRing(ctx, cam, w, h, radius, angle, stroke, glow) {
    var segs = 40;
    ctx.strokeStyle = stroke;
    ctx.shadowColor = glow;
    ctx.shadowBlur = 12;
    ctx.lineWidth = 2;
    ctx.beginPath();
    var started = false;
    for (var i = 0; i <= segs; i++) {
      var a = angle + (i / segs) * Math.PI * 2;
      var p = v3(Math.cos(a) * radius, PORTAL_CENTER.y + Math.sin(a) * radius, 0);
      var sp = projectPoint(cam, p, w, h);
      if (!sp) { started = false; continue; }
      if (!started) { ctx.moveTo(sp.x, sp.y); started = true; }
      else ctx.lineTo(sp.x, sp.y);
    }
    ctx.stroke();
    ctx.shadowBlur = 0;
  }

  function drawParticles(ctx, cam, w, h, time) {
    for (var i = 0; i < particles.length; i++) {
      var p = particles[i];
      var life = (time * p.speed * 0.25 + p.offset) % 1; // 0..1 rising cycle
      var y = 1.2 + life * 5.5;
      var fade = life < 0.15 ? life / 0.15 : (1 - life);
      var x = Math.cos(p.angle + time * 0.3) * p.radius;
      var z = Math.sin(p.angle + time * 0.3) * p.radius;
      var sp = projectPoint(cam, v3(x, y, z), w, h);
      if (!sp) continue;
      ctx.globalAlpha = Math.max(0, fade) * 0.85;
      ctx.fillStyle = "rgb(" + p.hue.r + "," + p.hue.g + "," + p.hue.b + ")";
      ctx.shadowColor = "rgba(" + p.hue.r + "," + p.hue.g + "," + p.hue.b + ",0.7)";
      ctx.shadowBlur = 8;
      ctx.beginPath();
      ctx.arc(sp.x, sp.y, 1.6, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    ctx.shadowBlur = 0;
  }

  // crystals orbit the portal, each spinning; colors cycle cyan/magenta/violet
  function crystalPolys(time) {
    var polys = [];
    for (var i = 0; i < 6; i++) {
      var a = time * 0.5 + (i / 6) * Math.PI * 2;
      var cx = Math.cos(a) * 3.4;
      var cz = Math.sin(a) * 3.4;
      var cy = 3.2 + Math.sin(time * 1.2 + i) * 0.5;
      var col = NEON[i % 3];
      var glow = "rgba(" + col.r + "," + col.g + "," + col.b + ",0.6)";
      var tris = E.octaTris(cx, cy, cz, 0.42, time * 1.1 + i, time * 1.7 + i * 2, time * 0.9, col, glow);
      polys = polys.concat(tris);
    }
    return polys;
  }

  window.Scene = {
    STAR_COUNT: STAR_COUNT,
    PARTICLE_COUNT: PARTICLE_COUNT,
    BOX_FACE_COUNT: BOX_FACE_COUNT,
    CRYSTAL_TRI_COUNT: CRYSTAL_TRI_COUNT,
    PORTAL_CENTER: PORTAL_CENTER,
    boxPolys: boxPolys,
    drawBackground: drawBackground,
    drawStars: drawStars,
    drawGrid: drawGrid,
    drawPortal: drawPortal,
    drawParticles: drawParticles,
    crystalPolys: crystalPolys
  };
})();