/* scene.js - neon portal scene: boxes, crystals, stars, particles, grid, portal core + rings. */
(function () {
  'use strict';

  var E = window.Engine3D;
  var S = {};

  // palette: neon cyan, magenta, violet
  var CYAN = [0, 240, 255];
  var MAGENTA = [255, 43, 214];
  var VIOLET = [138, 92, 255];

  var PORTAL = { x: 0, y: 2.6, z: 0 };

  // ---------- boxes (two-tier platform, twin pillars, lintel, crown cap) ----------
  function boxFaces(cx, cy, cz, sx, sy, sz, color) {
    var x0 = cx - sx / 2, x1 = cx + sx / 2;
    var y0 = cy - sy / 2, y1 = cy + sy / 2;
    var z0 = cz - sz / 2, z1 = cz + sz / 2;
    function v(x, y, z) { return { x: x, y: y, z: z }; }
    return [
      { pts: [v(x0, y0, z1), v(x1, y0, z1), v(x1, y1, z1), v(x0, y1, z1)], color: color },
      { pts: [v(x1, y0, z0), v(x0, y0, z0), v(x0, y1, z0), v(x1, y1, z0)], color: color },
      { pts: [v(x1, y0, z1), v(x1, y0, z0), v(x1, y1, z0), v(x1, y1, z1)], color: color },
      { pts: [v(x0, y0, z0), v(x0, y0, z1), v(x0, y1, z1), v(x0, y1, z0)], color: color },
      { pts: [v(x0, y1, z1), v(x1, y1, z1), v(x1, y1, z0), v(x0, y1, z0)], color: color },
      { pts: [v(x0, y0, z0), v(x1, y0, z0), v(x1, y0, z1), v(x0, y0, z1)], color: color }
    ];
  }

  var boxDefs = [
    { c: [0, 0.3, 0], s: [7.5, 0.6, 5.5], col: [46, 26, 96] },   // lower platform tier
    { c: [0, 0.9, 0], s: [5.8, 0.6, 4.2], col: [58, 32, 120] },  // upper platform tier
    { c: [-2.1, 2.8, 0], s: [0.7, 3.2, 0.7], col: [70, 40, 140] }, // left pillar
    { c: [2.1, 2.8, 0], s: [0.7, 3.2, 0.7], col: [70, 40, 140] },  // right pillar
    { c: [0, 4.6, 0], s: [5.2, 0.6, 0.9], col: [90, 50, 170] },   // lintel
    { c: [0, 5.2, 0], s: [2.4, 0.6, 1.3], col: [120, 60, 200] }   // crown cap
  ];

  S.boxFaces = 0;
  for (var bi = 0; bi < boxDefs.length; bi++) {
    var d = boxDefs[bi];
    S.boxFaces += boxFaces(d.c[0], d.c[1], d.c[2], d.s[0], d.s[1], d.s[2], d.col).length;
  }

  function buildBoxFaces() {
    var faces = [];
    for (var i = 0; i < boxDefs.length; i++) {
      var d = boxDefs[i];
      faces = faces.concat(boxFaces(d.c[0], d.c[1], d.c[2], d.s[0], d.s[1], d.s[2], d.col));
    }
    return faces;
  }

  // ---------- octahedral crystals (6 x 8 triangles = 48) ----------
  var OCT_TOP = { x: 0, y: 1, z: 0 };
  var OCT_BOT = { x: 0, y: -1, z: 0 };
  var OCT_EQ = [
    { x: 1, y: 0, z: 0 },
    { x: 0, y: 0, z: 1 },
    { x: -1, y: 0, z: 0 },
    { x: 0, y: 0, z: -1 }
  ];

  function crystalTris(i) {
    var cols = [CYAN, MAGENTA, VIOLET];
    var tris = [];
    for (var k = 0; k < 4; k++) {
      var a = OCT_EQ[k], b = OCT_EQ[(k + 1) % 4];
      tris.push({ pts: [OCT_TOP, b, a], color: cols[i % 3] });   // upper, outward winding
      tris.push({ pts: [OCT_BOT, a, b], color: cols[i % 3] });   // lower, outward winding
    }
    return tris;
  }

  S.crystalTris = 0;
  for (var ci = 0; ci < 6; ci++) S.crystalTris += crystalTris(ci).length;

  function buildCrystals() {
    var crystals = [];
    for (var i = 0; i < 6; i++) {
      crystals.push({
        orbitR: 4.6 + (i % 3) * 0.9,
        orbitSpeed: 0.35 + 0.08 * (i % 3),
        phase: (i / 6) * Math.PI * 2,
        yBase: 2.2 + (i % 2) * 1.4,
        bobAmp: 0.35,
        bobSpeed: 0.9 + 0.2 * i,
        spinSpeed: 1.2 + 0.25 * i,
        size: 0.42 + 0.06 * (i % 3),
        tris: crystalTris(i),
        angle: 0,
        spin: 0,
        pos: { x: 0, y: 0, z: 0 }
      });
    }
    return crystals;
  }

  function updateCrystals(crystals, time) {
    for (var i = 0; i < crystals.length; i++) {
      var c = crystals[i];
      var a = c.phase + c.orbitSpeed * time;
      c.angle = a;
      c.spin = c.spinSpeed * time;
      c.pos.x = Math.cos(a) * c.orbitR;
      c.pos.z = Math.sin(a) * c.orbitR;
      c.pos.y = c.yBase + Math.sin(time * c.bobSpeed + c.phase) * c.bobAmp;
    }
  }

  function crystalFaces(crystals) {
    var faces = [];
    for (var i = 0; i < crystals.length; i++) {
      var c = crystals[i];
      var m = E.mat4Mul(E.mat4RotY(c.spin), E.mat4RotX(c.spin * 0.63));
      var scale = E.mat4Scale(c.size, c.size * 1.5, c.size);
      var xform = E.mat4Mul(E.mat4Translate(c.pos.x, c.pos.y, c.pos.z), E.mat4Mul(m, scale));
      for (var t = 0; t < c.tris.length; t++) {
        var tri = c.tris[t];
        faces.push({
          pts: [
            E.xformPoint(xform, tri.pts[0]),
            E.xformPoint(xform, tri.pts[1]),
            E.xformPoint(xform, tri.pts[2])
          ],
          color: tri.color
        });
      }
    }
    return faces;
  }

  // ---------- stars (180 twinkling) ----------
  function buildStars() {
    var stars = [];
    for (var i = 0; i < 180; i++) {
      var theta = Math.random() * Math.PI * 2;
      var phi = Math.acos(2 * Math.random() - 1);
      var r = 55 + Math.random() * 15;
      var palette = [CYAN, MAGENTA, VIOLET, [150, 190, 255]];
      var col = palette[i % palette.length];
      stars.push({
        x: r * Math.sin(phi) * Math.cos(theta),
        y: Math.abs(r * Math.cos(phi)) * 0.9 + 2,
        z: r * Math.sin(phi) * Math.sin(theta),
        tw: 1.5 + Math.random() * 3.5,
        phase: Math.random() * Math.PI * 2,
        size: 1 + Math.random() * 1.6,
        color: col
      });
    }
    return stars;
  }

  function drawStars(ctx, stars, cam, vp, w, h, time) {
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    for (var i = 0; i < stars.length; i++) {
      var s = stars[i];
      var pr = E.project(vp, s, w, h);
      if (!pr.visible) continue;
      var tw = 0.55 + 0.45 * Math.sin(time * s.tw + s.phase);
      var a = 0.25 + 0.55 * tw;
      ctx.fillStyle = 'rgba(' + s.color[0] + ',' + s.color[1] + ',' + s.color[2] + ',' + a.toFixed(3) + ')';
      ctx.beginPath();
      ctx.arc(pr.x, pr.y, s.size * (0.7 + 0.5 * tw), 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  // ---------- particles (110 rising near the portal) ----------
  function spawnParticle(p, initial) {
    var ang = Math.random() * Math.PI * 2;
    var rad = 0.6 + Math.random() * 2.4;
    p.x = PORTAL.x + Math.cos(ang) * rad;
    p.z = PORTAL.z + Math.sin(ang) * rad * 0.7;
    p.y = initial ? 0.4 + Math.random() * 5.2 : 0.35;
    p.vy = 0.5 + Math.random() * 1.1;
    p.size = 1.2 + Math.random() * 2.2;
    p.color = [CYAN, MAGENTA, VIOLET][Math.floor(Math.random() * 3)];
    return p;
  }

  function buildParticles() {
    var parts = [];
    for (var i = 0; i < 110; i++) parts.push(spawnParticle({}, true));
    return parts;
  }

  function resetParticles(parts) {
    for (var i = 0; i < parts.length; i++) spawnParticle(parts[i], true);
  }

  function updateParticles(parts, dt) {
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i];
      p.y += p.vy * dt;
      if (p.y > 5.8) spawnParticle(p, false);
    }
  }

  function drawParticles(ctx, parts, cam, vp, w, h) {
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i];
      var pr = E.project(vp, p, w, h);
      if (!pr.visible) continue;
      var scale = (h / 2) / pr.depth;
      var r = Math.max(1, p.size * scale * 0.03);
      var g = ctx.createRadialGradient(pr.x, pr.y, 0, pr.x, pr.y, r * 1.5);
      g.addColorStop(0, 'rgba(' + p.color[0] + ',' + p.color[1] + ',' + p.color[2] + ',0.15)');
      g.addColorStop(1, 'rgba(' + p.color[0] + ',' + p.color[1] + ',' + p.color[2] + ',0)');
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(pr.x, pr.y, r * 1.5, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  // ---------- cyber grid floor (scrolls toward the viewer) ----------
  var NEAR = 0.1;
  var GRID_EXT = 26;
  var GRID_STEP = 2;

  function clipSegment(cam, a, b) {
    var va = E.xformPoint(cam.view, a);
    var vb = E.xformPoint(cam.view, b);
    if (va.z > -NEAR && vb.z > -NEAR) return null;
    if (va.z <= -NEAR && vb.z <= -NEAR) return [a, b];
    var t = (-NEAR - va.z) / (vb.z - va.z);
    var mid = { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, z: a.z + (b.z - a.z) * t };
    return va.z > -NEAR ? [mid, b] : [a, mid];
  }

  function drawGrid(ctx, gridOffset, cam, vp, w, h) {
    var scroll = gridOffset % GRID_STEP;
    ctx.save();
    ctx.lineWidth = 1;

    // lines parallel to X, scrolling toward the viewer along Z.
    // The camera orbits the origin, so the grid is generated in camera space:
    // lines fill the whole foreground and scroll toward the viewer with gridOffset.
    ctx.strokeStyle = 'rgba(0,240,255,0.28)';
    ctx.beginPath();
    for (var zi = -GRID_EXT; zi <= GRID_EXT; zi += GRID_STEP) {
      var z = zi * GRID_STEP + scroll;
      var seg = clipSegment(cam, { x: -GRID_EXT, y: 0, z: z }, { x: GRID_EXT, y: 0, z: z });
      if (!seg) continue;
      var pa = E.project(vp, seg[0], w, h);
      var pb = E.project(vp, seg[1], w, h);
      if (!pa.visible || !pb.visible) continue;
      ctx.moveTo(pa.x, pa.y);
      ctx.lineTo(pb.x, pb.y);
    }
    ctx.stroke();

    // lines parallel to Z (static cross lines)
    ctx.strokeStyle = 'rgba(138,92,255,0.22)';
    ctx.beginPath();
    for (var xi = -GRID_EXT; xi <= GRID_EXT; xi += GRID_STEP) {
      var x = xi * GRID_STEP;
      var seg2 = clipSegment(cam, { x: x, y: 0, z: -GRID_EXT }, { x: x, y: 0, z: GRID_EXT });
      if (!seg2) continue;
      var qa = E.project(vp, seg2[0], w, h);
      var qb = E.project(vp, seg2[1], w, h);
      if (!qa.visible || !qb.visible) continue;
      ctx.moveTo(qa.x, qa.y);
      ctx.lineTo(qb.x, qb.y);
    }
    ctx.stroke();
    ctx.restore();
  }

  // ---------- portal core + two counter-rotating rings ----------
  function drawPortal(ctx, cam, vp, w, h, ringAngle1, ringAngle2) {
    var pr = E.project(vp, PORTAL, w, h);
    if (!pr.visible) return;
    var scale = (h / 2) / pr.depth; // pixels per world unit at portal depth

    ctx.save();
    ctx.globalCompositeOperation = 'lighter';

    // soft outer glow (violet), low alpha falloff
    var rOuter = 2.4 * scale;
    var g1 = ctx.createRadialGradient(pr.x, pr.y, 0, pr.x, pr.y, rOuter);
    g1.addColorStop(0, 'rgba(138,92,255,0.30)');
    g1.addColorStop(0.5, 'rgba(138,92,255,0.12)');
    g1.addColorStop(1, 'rgba(138,92,255,0)');
    ctx.fillStyle = g1;
    ctx.beginPath();
    ctx.arc(pr.x, pr.y, rOuter, 0, Math.PI * 2);
    ctx.fill();

    // mid glow (magenta)
    var rMid = 1.5 * scale;
    var g2 = ctx.createRadialGradient(pr.x, pr.y, 0, pr.x, pr.y, rMid);
    g2.addColorStop(0, 'rgba(255,43,214,0.32)');
    g2.addColorStop(0.55, 'rgba(255,43,214,0.10)');
    g2.addColorStop(1, 'rgba(255,43,214,0)');
    ctx.fillStyle = g2;
    ctx.beginPath();
    ctx.arc(pr.x, pr.y, rMid, 0, Math.PI * 2);
    ctx.fill();

    // inner core (cyan) with a small bright center
    var rCore = 0.85 * scale;
    var g3 = ctx.createRadialGradient(pr.x, pr.y, 0, pr.x, pr.y, rCore);
    g3.addColorStop(0, 'rgba(0,240,255,0.55)');
    g3.addColorStop(0.6, 'rgba(0,240,255,0.16)');
    g3.addColorStop(1, 'rgba(0,240,255,0)');
    ctx.fillStyle = g3;
    ctx.beginPath();
    ctx.arc(pr.x, pr.y, rCore, 0, Math.PI * 2);
    ctx.fill();

    // tiny white-hot center (only a few pixels)
    var rHot = Math.max(2, 0.1 * scale);
    var g4 = ctx.createRadialGradient(pr.x, pr.y, 0, pr.x, pr.y, rHot);
    g4.addColorStop(0, 'rgba(255,255,255,0.85)');
    g4.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g4;
    ctx.beginPath();
    ctx.arc(pr.x, pr.y, rHot, 0, Math.PI * 2);
    ctx.fill();

    // ring 1: cyan, tilted plane rotating with ringAngle1
    drawRing(ctx, cam, vp, w, h, 1.75, ringAngle1, CYAN);
    // ring 2: magenta, counter-rotating with ringAngle2, kept inside the pillar span
    drawRing(ctx, cam, vp, w, h, 1.0, ringAngle2, MAGENTA);

    ctx.restore();
  }

  function drawRing(ctx, cam, vp, w, h, radius, angle, color) {
    var ca = Math.cos(angle), sa = Math.sin(angle);
    var steps = 48;
    var pts = [];
    for (var i = 0; i <= steps; i++) {
      var t = (i / steps) * Math.PI * 2;
      var lx = radius * Math.cos(t);
      var ly = radius * Math.sin(t);
      // ring lies in the portal's facing plane (XY), spun around the Z axis
      // by the ring angle, so it always reads as an ellipse, never edge-on
      var wx = PORTAL.x + lx * ca - ly * sa;
      var wy = PORTAL.y + lx * sa + ly * ca;
      var wz = PORTAL.z;
      var pr = E.project(vp, { x: wx, y: wy, z: wz }, w, h);
      if (!pr.visible) { pts.push(null); continue; }
      pts.push(pr);
    }
    // soft halo pass then bright core pass
    for (var pass = 0; pass < 2; pass++) {
      ctx.beginPath();
      var started = false;
      for (var j = 0; j < pts.length; j++) {
        var p = pts[j];
        if (!p) { started = false; continue; }
        if (!started) { ctx.moveTo(p.x, p.y); started = true; }
        else ctx.lineTo(p.x, p.y);
      }
      if (pass === 0) {
        ctx.strokeStyle = 'rgba(' + color[0] + ',' + color[1] + ',' + color[2] + ',0.18)';
        ctx.lineWidth = 7;
      } else {
        ctx.strokeStyle = 'rgba(' + color[0] + ',' + color[1] + ',' + color[2] + ',0.85)';
        ctx.lineWidth = 2;
      }
      ctx.stroke();
    }
  }

  // ---------- exports ----------
  S.PORTAL = PORTAL;
  S.build = function () {
    return {
      boxFaces: buildBoxFaces(),
      crystals: buildCrystals(),
      stars: buildStars(),
      particles: buildParticles()
    };
  };
  S.updateCrystals = updateCrystals;
  S.crystalFaces = crystalFaces;
  S.updateParticles = updateParticles;
  S.resetParticles = resetParticles;
  S.drawStars = drawStars;
  S.drawParticles = drawParticles;
  S.drawGrid = drawGrid;
  S.drawPortal = drawPortal;

  window.Scene = S;
})();