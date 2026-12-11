// scene.js - neon portal scene: boxes, crystals, portal core, grid, stars, particles.
(function () {
  'use strict';

  var E = window.Engine3D;

  // ---------- palette (constraint 13) ----------
  var CYAN = [0, 240, 255];
  var MAGENTA = [255, 43, 214];
  var VIOLET = [138, 92, 255];
  var CYAN_CSS = '#00f0ff';
  var MAGENTA_CSS = '#ff2bd6';
  var VIOLET_CSS = '#8a5cff';

  // ---------- boxes (constraint 7: 6 boxes = 36 faces) ----------
  // Returns 6 quads for an axis-aligned box centered at (cx,cy,cz).
  function boxFaces(cx, cy, cz, sx, sy, sz, rgb, stroke, glow) {
    var x0 = cx - sx / 2, x1 = cx + sx / 2;
    var y0 = cy - sy / 2, y1 = cy + sy / 2;
    var z0 = cz - sz / 2, z1 = cz + sz / 2;
    function q(a, b, c, d) {
      return { pts: [a, b, c, d], fill: rgb, stroke: stroke, glow: 0, lw: 1.5 };
    }
    var P = E.v3;
    return [
      q(P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)), // front
      q(P(x1, y0, z0), P(x0, y0, z0), P(x0, y1, z0), P(x1, y1, z0)), // back
      q(P(x0, y1, z1), P(x1, y1, z1), P(x1, y1, z0), P(x0, y1, z0)), // top
      q(P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)), // bottom
      q(P(x0, y0, z0), P(x0, y0, z1), P(x0, y1, z1), P(x0, y1, z0)), // left
      q(P(x1, y0, z1), P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1))  // right
    ];
  }

  function portalBoxes() {
    var polys = [];
    // two-tier platform (2 boxes)
    polys = polys.concat(boxFaces(0, 0.15, 0, 7.0, 0.3, 5.0, VIOLET, VIOLET_CSS, 10));
    polys = polys.concat(boxFaces(0, 0.45, 0, 5.4, 0.3, 3.8, VIOLET, CYAN_CSS, 10));
    // twin pillars (2 boxes)
    polys = polys.concat(boxFaces(-2.2, 2.5, 0, 0.6, 3.8, 0.6, CYAN, CYAN_CSS, 14));
    polys = polys.concat(boxFaces(2.2, 2.5, 0, 0.6, 3.8, 0.6, CYAN, CYAN_CSS, 14));
    // lintel (1 box)
    polys = polys.concat(boxFaces(0, 4.6, 0, 5.2, 0.5, 0.7, MAGENTA, MAGENTA_CSS, 14));
    // crown cap (1 box)
    polys = polys.concat(boxFaces(0, 5.1, 0, 1.2, 0.5, 0.9, VIOLET, MAGENTA_CSS, 12));
    return polys;
  }

  // ---------- octahedral crystals (constraint 8: 6 crystals x 8 tris = 48) ----------
  function crystalTris(time, i) {
    var s = 0.55;
    var orbitA = time * 0.5 + i * (Math.PI * 2 / 6);
    var R = 3.5;
    var cx = Math.cos(orbitA) * R;
    var cz = Math.sin(orbitA) * R;
    var cy = 2.4 + Math.sin(time * 0.8 + i) * 0.5;
    var spin = time * 1.3 + i * 0.7; // own-axis spin
    var top = E.v3(0, s, 0), bot = E.v3(0, -s, 0);
    var eq = [];
    for (var k = 0; k < 4; k++) {
      var a = k * Math.PI / 2;
      var p = E.rotY(E.v3(Math.cos(a) * s * 0.7, 0, Math.sin(a) * s * 0.7), spin);
      p = E.rotX(p, spin * 0.6);
      eq.push(p);
    }
    function place(p) { return E.v3(p.x + cx, p.y + cy, p.z + cz); }
    var rgb = (i % 2 === 0) ? CYAN : MAGENTA;
    var stroke = (i % 2 === 0) ? CYAN_CSS : MAGENTA_CSS;
    var tris = [];
    for (var j = 0; j < 4; j++) {
      var a1 = eq[j], a2 = eq[(j + 1) % 4];
      tris.push({ pts: [place(top), place(a1), place(a2)], fill: rgb, stroke: stroke, glow: 0, lw: 1.2, alpha: 0.9 });
      tris.push({ pts: [place(bot), place(a2), place(a1)], fill: rgb, stroke: stroke, glow: 0, lw: 1.2, alpha: 0.9 });
    }
    return tris;
  }

  // ---------- portal core (constraint 9: glowing disc + 2 counter-rotating rings) ----------
  function portalCore(time) {
    var polys = [];
    var cx = 0, cy = 2.5, cz = 0;
    // glowing disc (24-gon in the portal plane, z = 0)
    var disc = [];
    var N = 24, r0 = 1.7;
    for (var i = 0; i < N; i++) {
      var a = i * Math.PI * 2 / N;
      disc.push(E.v3(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0, cz));
    }
    polys.push({ pts: disc, fill: 'rgba(138,92,255,0.30)', stroke: VIOLET_CSS, glow: 16, lw: 2 });
    // inner brighter core disc
    var inner = [];
    for (var j = 0; j < N; j++) {
      var b = j * Math.PI * 2 / N;
      inner.push(E.v3(cx + Math.cos(b) * r0 * 0.55, cy + Math.sin(b) * r0 * 0.55, cz));
    }
    polys.push({ pts: inner, fill: 'rgba(0,240,255,0.22)', stroke: CYAN_CSS, glow: 14, lw: 1.5 });
    // two concentric rings rotating in opposite directions (segmented annuli)
    var SEG = 16;
    function ring(radius, width, dir, rgb, stroke) {
      for (var k = 0; k < SEG; k++) {
        var a0 = dir * time + k * Math.PI * 2 / SEG;
        var a1 = dir * time + (k + 1) * Math.PI * 2 / SEG;
        var wob = 1 + 0.06 * Math.sin(a0 * 3);
        var r1 = radius * wob, r2 = (radius + width) * wob;
        polys.push({
          pts: [
            E.v3(cx + Math.cos(a0) * r1, cy + Math.sin(a0) * r1, cz),
            E.v3(cx + Math.cos(a1) * r1, cy + Math.sin(a1) * r1, cz),
            E.v3(cx + Math.cos(a1) * r2, cy + Math.sin(a1) * r2, cz),
            E.v3(cx + Math.cos(a0) * r2, cy + Math.sin(a0) * r2, cz)
          ],
          fill: rgb, stroke: stroke, glow: 0, lw: 1, alpha: 0.85
        });
      }
    }
    ring(2.0, 0.18, 1, CYAN, CYAN_CSS);
    ring(2.4, 0.18, -1, MAGENTA, MAGENTA_CSS);
    return polys;
  }

  // ---------- cyber grid floor (constraint 10) ----------
  function drawGrid(ctx, cam, gridOffset, w, h, fov) {
    var spacing = 1.5;
    var ext = 12;
    var off = gridOffset % spacing;
    ctx.save();
    ctx.lineWidth = 1;
    // lines of constant z (scroll toward camera with gridOffset)
    ctx.strokeStyle = 'rgba(0,240,255,0.45)';
    for (var k = -8; k <= 8; k++) {
      var z = k * spacing - off;
      var p1 = E.project(cam.toView(E.v3(-ext, 0, z)), fov, w, h);
      var p2 = E.project(cam.toView(E.v3(ext, 0, z)), fov, w, h);
      if (p1 && p2) {
        ctx.beginPath();
        ctx.moveTo(p1.sx, p1.sy);
        ctx.lineTo(p2.sx, p2.sy);
        ctx.stroke();
      }
    }
    // lines of constant x (magenta)
    ctx.strokeStyle = 'rgba(255,43,214,0.40)';
    for (var m = -8; m <= 8; m++) {
      var x = m * spacing;
      var q1 = E.project(cam.toView(E.v3(x, 0, -ext)), fov, w, h);
      var q2 = E.project(cam.toView(E.v3(x, 0, ext)), fov, w, h);
      if (q1 && q2) {
        ctx.beginPath();
        ctx.moveTo(q1.sx, q1.sy);
        ctx.lineTo(q2.sx, q2.sy);
        ctx.stroke();
      }
    }
    ctx.restore();
  }

  // ---------- glow sprites: rendered once offscreen, reused via drawImage ----------
  var spriteCache = {};
  function glowSprite(color) {
    var spr = spriteCache[color];
    if (spr) return spr;
    spr = document.createElement('canvas');
    spr.width = 64; spr.height = 64;
    var g = spr.getContext('2d');
    var grad = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    grad.addColorStop(0, color);
    grad.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = grad;
    g.fillRect(0, 0, 64, 64);
    spriteCache[color] = spr;
    return spr;
  }

  // ---------- stars (constraint 11: exactly 180, twinkle over animation time) ----------
  function makeStars(n) {
    var stars = [];
    for (var i = 0; i < n; i++) {
      stars.push({
        nx: Math.random(),
        ny: Math.random(),
        r: 0.6 + Math.random() * 1.9, // radius <= 3px (constraint 15)
        phase: Math.random() * Math.PI * 2,
        freq: 1.5 + Math.random() * 3,
        color: (i % 3 === 0) ? CYAN_CSS : (i % 3 === 1) ? MAGENTA_CSS : '#9fd8ff'
      });
    }
    return stars;
  }

  function drawStars(ctx, stars, time, w, h) {
    for (var i = 0; i < stars.length; i++) {
      var s = stars[i];
      var tw = 0.5 + 0.5 * Math.sin(time * s.freq + s.phase);
      var alpha = 0.25 + 0.55 * tw;
      var spr = glowSprite(s.color);
      var size = s.r * 5;
      ctx.globalAlpha = alpha * 0.6;
      ctx.drawImage(spr, s.nx * w - size / 2, s.ny * h - size / 2, size, size);
      ctx.globalAlpha = alpha;
      ctx.fillStyle = s.color;
      ctx.beginPath();
      ctx.arc(s.nx * w, s.ny * h, s.r, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // ---------- particles (constraint 11: exactly 110, rise from portal base, respawn) ----------
  function makeParticles(n) {
    var parts = [];
    for (var i = 0; i < n; i++) {
      parts.push(spawnParticle(true));
    }
    return parts;
  }

  function spawnParticle(anywhere) {
    return {
      x: (Math.random() - 0.5) * 3.6,
      z: (Math.random() - 0.5) * 0.8,
      y: anywhere ? 0.6 + Math.random() * 4.4 : 0.6,
      vy: 0.6 + Math.random() * 1.2,
      r: 1 + Math.random() * 2, // radius <= 3px (constraint 15)
      color: Math.random() < 0.5 ? CYAN_CSS : MAGENTA_CSS
    };
  }

  function updateParticles(parts, dt) {
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i];
      p.y += p.vy * dt;
      if (p.y > 5.2) {
        // respawn at the bottom
        p.y = 0.6;
        p.x = (Math.random() - 0.5) * 3.6;
        p.z = (Math.random() - 0.5) * 0.8;
        p.vy = 0.6 + Math.random() * 1.2;
      }
    }
  }

  function drawParticles(ctx, parts, cam, w, h, fov) {
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i];
      var pr = E.project(cam.toView(E.v3(p.x, p.y, p.z)), fov, w, h);
      if (!pr) continue;
      var rad = Math.min(3, p.r * Math.max(0.4, pr.scale / 60));
      // low alpha halo from cached sprite (constraint 14)
      var spr = glowSprite(p.color);
      var halo = rad * 2.2;
      ctx.globalAlpha = 0.18;
      ctx.drawImage(spr, pr.sx - halo, pr.sy - halo, halo * 2, halo * 2);
      // bright small core
      ctx.globalAlpha = 0.85;
      ctx.fillStyle = p.color;
      ctx.beginPath();
      ctx.arc(pr.sx, pr.sy, rad, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // ---------- build all 3D polygons for a frame ----------
  function buildPolys(time) {
    return portalBoxes()
      .concat(crystalTris(time, 0))
      .concat(crystalTris(time, 1))
      .concat(crystalTris(time, 2))
      .concat(crystalTris(time, 3))
      .concat(crystalTris(time, 4))
      .concat(crystalTris(time, 5))
      .concat(portalCore(time));
  }

  window.Scene = {
    buildPolys: buildPolys,
    drawGrid: drawGrid,
    makeStars: makeStars,
    drawStars: drawStars,
    makeParticles: makeParticles,
    updateParticles: updateParticles,
    drawParticles: drawParticles
  };
})();