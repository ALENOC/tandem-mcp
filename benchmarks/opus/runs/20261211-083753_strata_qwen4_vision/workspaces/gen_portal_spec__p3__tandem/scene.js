'use strict';
/* Neon portal scene: platform, pillars, lintel, crown, crystals, portal core,
   rings, grid floor, stars and rising particles. */
var Scene = (function () {
  var STAR_COUNT = 180;
  var PARTICLE_COUNT = 110;
  var BOX_FACE_COUNT = 36;
  var CRYSTAL_TRIS = 48;

  var stars = [];
  var particles = [];
  var crystals = [];

  var CYAN = [0, 240, 255];
  var MAGENTA = [255, 61, 240];
  var VIOLET = [38, 22, 74];

  function rand(a, b) { return a + Math.random() * (b - a); }

  function initStars() {
    stars.length = 0;
    for (var i = 0; i < STAR_COUNT; i++) {
      stars.push({
        x: Math.random(),
        y: Math.random() * 0.85,
        r: rand(0.6, 1.8),
        phase: rand(0, Math.PI * 2),
        speed: rand(0.8, 2.6),
        hue: Math.random() < 0.75 ? '0,240,255' : '255,61,240'
      });
    }
  }

  function spawnParticle(p, initial) {
    p.x = rand(-1.6, 1.6);
    p.z = rand(-0.6, 0.6);
    p.y = initial ? rand(0.4, 4.6) : rand(0.3, 0.7);
    p.vy = rand(0.5, 1.4);
    p.size = rand(1.2, 2.6);
    p.hue = Math.random() < 0.5 ? '0,240,255' : '255,61,240';
    p.wob = rand(0, Math.PI * 2);
  }

  function initParticles() {
    particles.length = 0;
    for (var i = 0; i < PARTICLE_COUNT; i++) {
      var p = {};
      spawnParticle(p, true);
      particles.push(p);
    }
  }

  function initCrystals() {
    crystals.length = 0;
    for (var i = 0; i < 6; i++) {
      crystals.push({
        angle: (i / 6) * Math.PI * 2,
        radius: 3.1,
        height: 2.2 + (i % 2) * 0.9,
        spin: rand(0.6, 1.2) * (i % 2 === 0 ? 1 : -1),
        size: 0.34,
        color: i % 2 === 0 ? CYAN : MAGENTA
      });
    }
  }

  function reset() {
    initStars();
    initParticles();
    initCrystals();
  }

  /* ---- background ---- */
  function drawBackground(ctx, W, H) {
    var g = ctx.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, Math.max(W, H) * 0.75);
    g.addColorStop(0, '#0b0f2a');
    g.addColorStop(1, '#02030a');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
  }

  function drawStars(ctx, W, H, time) {
    for (var i = 0; i < stars.length; i++) {
      var s = stars[i];
      var tw = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(time * s.speed + s.phase));
      ctx.fillStyle = 'rgba(' + s.hue + ',' + (0.55 * tw).toFixed(3) + ')';
      ctx.beginPath();
      ctx.arc(s.x * W, s.y * H, s.r, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  /* ---- grid floor ---- */
  function drawGrid(ctx, gridOffset) {
    ctx.save();
    ctx.strokeStyle = 'rgba(122,60,255,0.35)';
    ctx.lineWidth = 1;
    var extent = 14, step = 1;
    var off = gridOffset % step;
    for (var i = -extent; i <= extent; i++) {
      var a = Engine3D.projectSeg([i - off, 0, -extent], [i - off, 0, extent]);
      if (a) { ctx.beginPath(); ctx.moveTo(a[0].x, a[0].y); ctx.lineTo(a[1].x, a[1].y); ctx.stroke(); }
      var b = Engine3D.projectSeg([-extent, 0, i + off], [extent, 0, i + off]);
      if (b) { ctx.beginPath(); ctx.moveTo(b[0].x, b[0].y); ctx.lineTo(b[1].x, b[1].y); ctx.stroke(); }
    }
    ctx.restore();
  }

  /* ---- boxes ---- */
  function addBox(cx, cy, cz, sx, sy, sz, face, edge) {
    var x0 = cx - sx / 2, x1 = cx + sx / 2;
    var y0 = cy - sy / 2, y1 = cy + sy / 2;
    var z0 = cz - sz / 2, z1 = cz + sz / 2;
    var v = [
      [x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
      [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]
    ];
    var faces = [
      [0, 1, 2, 3], [4, 5, 6, 7], [0, 1, 5, 4],
      [2, 3, 7, 6], [1, 2, 6, 5], [0, 3, 7, 4]
    ];
    for (var i = 0; i < 6; i++) {
      var f = faces[i];
      Engine3D.addPoly([v[f[0]], v[f[1]], v[f[2]], v[f[3]]], face, edge);
    }
  }

  function drawStructure() {
    var face = VIOLET;
    var edgeCyan = 'rgba(0,240,255,0.85)';
    var edgeMag = 'rgba(255,61,240,0.85)';
    /* two-tier platform */
    addBox(0, 0.15, 0, 6.4, 0.3, 3.4, face, edgeCyan);
    addBox(0, 0.45, 0, 5.2, 0.3, 2.6, face, edgeMag);
    /* twin pillars, clearly apart, standing on the upper platform tier */
    addBox(-1.6, 2.15, 0, 0.5, 3.2, 0.5, face, edgeCyan);
    addBox(1.6, 2.15, 0, 0.5, 3.2, 0.5, face, edgeMag);
    /* lintel, wide box resting exactly on top of both pillars */
    addBox(0, 3.95, 0, 3.7, 0.4, 0.6, face, edgeCyan);
    /* crown cap, smaller box centered on top of the lintel */
    addBox(0, 4.35, 0, 1.4, 0.4, 0.8, face, edgeMag);
  }

  /* ---- crystals ---- */
  function drawCrystals(time) {
    for (var i = 0; i < crystals.length; i++) {
      var c = crystals[i];
      var a = c.angle + time * 0.5;
      var cx = Math.cos(a) * c.radius;
      var cz = Math.sin(a) * c.radius;
      var cy = c.height + Math.sin(time * 1.3 + i) * 0.25;
      var spin = time * c.spin;
      var s = c.size;
      var top = [cx, cy + s, cz];
      var bot = [cx, cy - s, cz];
      var ring = [];
      for (var k = 0; k < 4; k++) {
        var ang = spin + k * Math.PI / 2;
        ring.push([cx + Math.cos(ang) * s, cy, cz + Math.sin(ang) * s]);
      }
      var rgb = c.color;
      for (var k2 = 0; k2 < 4; k2++) {
        var p1 = ring[k2], p2 = ring[(k2 + 1) % 4];
        Engine3D.addPoly([top, p1, p2], rgb, 'rgba(' + rgb.join(',') + ',0.9)');
        Engine3D.addPoly([bot, p2, p1], rgb, 'rgba(' + rgb.join(',') + ',0.9)');
      }
    }
  }

  /* ---- portal core + rings ---- */
  function drawPortalCore(ctx, time, W, H) {
    var center = [0, 2.15, 0];
    var p = Engine3D.project(center);
    if (!p) return;
    var scale = H / 800;
    var glowR = 130 * scale;
    var g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, glowR);
    g.addColorStop(0, 'rgba(120,245,255,0.35)');
    g.addColorStop(0.3, 'rgba(0,240,255,0.20)');
    g.addColorStop(0.65, 'rgba(255,61,240,0.10)');
    g.addColorStop(1, 'rgba(255,61,240,0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(p.x, p.y, glowR, 0, Math.PI * 2);
    ctx.fill();
    /* small bright core with soft radial falloff: white radius under 3% of canvas height */
    var coreR = Math.min(0.02 * H, 14 * scale);
    var cg = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, coreR * 2.2);
    cg.addColorStop(0, 'rgba(210,250,255,0.9)');
    cg.addColorStop(0.45, 'rgba(0,240,255,0.45)');
    cg.addColorStop(1, 'rgba(0,240,255,0)');
    ctx.fillStyle = cg;
    ctx.beginPath();
    ctx.arc(p.x, p.y, coreR * 2.2, 0, Math.PI * 2);
    ctx.fill();

    /* two concentric rings, counter-rotating, filling the pillar gap */
    drawRing(ctx, center, 1.3, time * 0.9, 'rgba(0,240,255,0.85)', 2.2);
    drawRing(ctx, center, 1.1, -time * 1.2, 'rgba(255,61,240,0.85)', 2.0);
  }

  function drawRing(ctx, center, radius, angle, color, width) {
    /* ring in the portal plane (x/y), tilted slightly for depth; rotation
       phase animates the dash pattern so the ring visibly spins */
    var N = 48;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    var started = false;
    for (var i = 0; i <= N; i++) {
      var a = (i / N) * Math.PI * 2;
      /* ring lies in the portal plane (x/y), facing the camera axis */
      var pt = [
        center[0] + Math.cos(a) * radius,
        center[1] + Math.sin(a) * radius,
        center[2]
      ];
      var pr = Engine3D.project(pt);
      if (!pr) { started = false; continue; }
      if (!started) { ctx.moveTo(pr.x, pr.y); started = true; }
      else ctx.lineTo(pr.x, pr.y);
    }
    ctx.stroke();
    /* rotating marker bead shows the spin direction */
    var ma = angle;
    var mpt = [
      center[0] + Math.cos(ma) * radius,
      center[1] + Math.sin(ma) * radius,
      center[2]
    ];
    var mp = Engine3D.project(mpt);
    if (mp) {
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(mp.x, mp.y, width + 1, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  /* ---- particles ---- */
  function updateParticles(dt) {
    for (var i = 0; i < particles.length; i++) {
      var p = particles[i];
      p.y += p.vy * dt;
      p.wob += dt * 2;
      if (p.y > 4.8) spawnParticle(p, false);
    }
  }

  function drawParticles(ctx) {
    ctx.save();
    for (var i = 0; i < particles.length; i++) {
      var p = particles[i];
      var x = p.x + Math.sin(p.wob) * 0.12;
      var pr = Engine3D.project([x, p.y, p.z]);
      if (!pr) continue;
      var fade = Math.max(0, 1 - Math.abs(p.y - 2.5) / 2.6);
      ctx.fillStyle = 'rgba(' + p.hue + ',' + (0.65 * fade).toFixed(3) + ')';
      ctx.beginPath();
      ctx.arc(pr.x, pr.y, p.size, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  return {
    STAR_COUNT: STAR_COUNT,
    PARTICLE_COUNT: PARTICLE_COUNT,
    BOX_FACE_COUNT: BOX_FACE_COUNT,
    CRYSTAL_TRIS: CRYSTAL_TRIS,
    reset: reset,
    drawBackground: drawBackground,
    drawStars: drawStars,
    drawGrid: drawGrid,
    drawStructure: drawStructure,
    drawCrystals: drawCrystals,
    drawPortalCore: drawPortalCore,
    updateParticles: updateParticles,
    drawParticles: drawParticles
  };
})();