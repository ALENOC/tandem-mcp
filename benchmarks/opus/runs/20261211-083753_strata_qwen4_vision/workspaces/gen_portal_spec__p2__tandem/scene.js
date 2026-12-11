// scene.js - geometry builders for the neon portal scene.
// Boxes (6 faces each), octahedral crystals (8 triangles each),
// ring segments, stars and particles.
(function () {
  'use strict';

  var E = window.Engine3D;
  var S = {};

  // ---------- box builder ----------
  // Returns { faces: [{ verts: [v0..v3], normal }], edges: [[a,b],...] }
  // in local space, centered at origin.
  S.buildBox = function (sx, sy, sz) {
    var hx = sx / 2, hy = sy / 2, hz = sz / 2;
    var v = [
      E.v3(-hx, -hy, -hz), E.v3(hx, -hy, -hz), E.v3(hx, hy, -hz), E.v3(-hx, hy, -hz),
      E.v3(-hx, -hy, hz), E.v3(hx, -hy, hz), E.v3(hx, hy, hz), E.v3(-hx, hy, hz)
    ];
    var faces = [
      { verts: [0, 1, 2, 3], normal: E.v3(0, 0, -1) }, // back
      { verts: [5, 4, 7, 6], normal: E.v3(0, 0, 1) },  // front
      { verts: [4, 0, 3, 7], normal: E.v3(-1, 0, 0) }, // left
      { verts: [1, 5, 6, 2], normal: E.v3(1, 0, 0) },  // right
      { verts: [3, 2, 6, 7], normal: E.v3(0, 1, 0) },  // top
      { verts: [4, 5, 1, 0], normal: E.v3(0, -1, 0) }  // bottom
    ];
    var edges = [
      [0, 1], [1, 2], [2, 3], [3, 0],
      [4, 5], [5, 6], [6, 7], [7, 4],
      [0, 4], [1, 5], [2, 6], [3, 7]
    ];
    return { verts: v, faces: faces, edges: edges };
  };

  // ---------- octahedron crystal builder ----------
  // 6 vertices, 8 triangles. Returns { verts, tris: [{a,b,c,normal}] }.
  S.buildOctahedron = function (r) {
    var verts = [
      E.v3(0, r, 0),   // top
      E.v3(0, -r, 0),  // bottom
      E.v3(r, 0, 0),   // +x
      E.v3(-r, 0, 0),  // -x
      E.v3(0, 0, r),   // +z
      E.v3(0, 0, -r)   // -z
    ];
    var tris = [];
    var top = 0, bot = 1;
    var ring = [2, 4, 3, 5]; // around y axis: +x, +z, -x, -z
    for (var i = 0; i < 4; i++) {
      var a = ring[i], b = ring[(i + 1) % 4];
      tris.push({ a: top, b: a, c: b });
      tris.push({ a: bot, b: b, c: a });
    }
    // face normals
    for (var t = 0; t < tris.length; t++) {
      var va = verts[tris[t].a], vb = verts[tris[t].b], vc = verts[tris[t].c];
      var n = E.v3cross(E.v3sub(vb, va), E.v3sub(vc, va));
      tris[t].normal = E.v3norm(n);
    }
    return { verts: verts, tris: tris };
  };

  // ---------- ring builder ----------
  // A ring of N segments in the XZ plane (portal plane is XY, so we build
  // in XY plane: points at angle theta -> (cos, sin, 0)).
  // Returns array of segment quads { verts: [4 pts], midDepthAngle }.
  S.buildRing = function (radius, segments, width) {
    var segs = [];
    for (var i = 0; i < segments; i++) {
      var a0 = (i / segments) * Math.PI * 2;
      var a1 = ((i + 1) / segments) * Math.PI * 2;
      var r0 = radius - width / 2, r1 = radius + width / 2;
      segs.push({
        verts: [
          E.v3(Math.cos(a0) * r0, Math.sin(a0) * r0, 0),
          E.v3(Math.cos(a1) * r0, Math.sin(a1) * r0, 0),
          E.v3(Math.cos(a1) * r1, Math.sin(a1) * r1, 0),
          E.v3(Math.cos(a0) * r1, Math.sin(a0) * r1, 0)
        ],
        angle: (a0 + a1) / 2
      });
    }
    return segs;
  };

  // ---------- star field ----------
  // 180 stars on a large sphere shell around the scene.
  S.buildStars = function (count, seed) {
    var stars = [];
    var rnd = mulberry32(seed);
    for (var i = 0; i < count; i++) {
      var theta = rnd() * Math.PI * 2;
      var phi = Math.acos(2 * rnd() - 1);
      var r = 60 + rnd() * 40;
      stars.push({
        x: r * Math.sin(phi) * Math.cos(theta),
        y: Math.abs(r * Math.cos(phi)) * 0.8 + 2, // keep most above horizon
        z: r * Math.sin(phi) * Math.sin(theta),
        phase: rnd() * Math.PI * 2,
        speed: 0.5 + rnd() * 2.0,
        size: 0.8 + rnd() * 1.6
      });
    }
    return stars;
  };

  // ---------- particles ----------
  // 110 rising particles around the portal/platform.
  S.buildParticles = function (count, seed) {
    var parts = [];
    var rnd = mulberry32(seed);
    for (var i = 0; i < count; i++) {
      parts.push(spawnParticle(rnd, true));
    }
    return parts;
  };

  function spawnParticle(rnd, initial) {
    var ang = rnd() * Math.PI * 2;
    var rad = 0.5 + rnd() * 4.5;
    return {
      x: Math.cos(ang) * rad,
      z: Math.sin(ang) * rad * 0.6,
      y: initial ? rnd() * 8 : -0.5 + rnd() * 0.5,
      vy: 0.6 + rnd() * 1.4,
      drift: (rnd() - 0.5) * 0.4,
      size: 1.2 + rnd() * 2.2,
      hue: rnd() < 0.5 ? 'cyan' : 'magenta',
      phase: rnd() * Math.PI * 2
    };
  }

  S.spawnParticle = spawnParticle;

  // ---------- portal structure ----------
  // Two-tier platform (lower wider), twin pillars, lintel, crown cap.
  // 6 boxes total -> 36 faces.
  S.buildPortalStructure = function () {
    var boxes = [];
    // lower platform (wider)
    boxes.push({ box: S.buildBox(7.0, 0.5, 4.0), pos: E.v3(0, 0.25, 0), neon: '#00f0ff' });
    // upper platform
    boxes.push({ box: S.buildBox(5.4, 0.5, 3.0), pos: E.v3(0, 0.75, 0), neon: '#8a5cff' });
    // twin pillars
    boxes.push({ box: S.buildBox(0.7, 4.2, 0.7), pos: E.v3(-2.0, 3.1, 0), neon: '#00f0ff' });
    boxes.push({ box: S.buildBox(0.7, 4.2, 0.7), pos: E.v3(2.0, 3.1, 0), neon: '#00f0ff' });
    // lintel across pillar tops
    boxes.push({ box: S.buildBox(5.0, 0.6, 0.8), pos: E.v3(0, 5.5, 0), neon: '#ff2bd6' });
    // crown cap on the lintel
    boxes.push({ box: S.buildBox(2.2, 0.5, 1.0), pos: E.v3(0, 6.05, 0), neon: '#ff2bd6' });
    return boxes;
  };

  // ---------- crystals ----------
  // Six octahedral crystals orbiting the portal at different heights.
  S.buildCrystals = function (count) {
    var crystals = [];
    for (var i = 0; i < count; i++) {
      crystals.push({
        mesh: S.buildOctahedron(0.45),
        orbitRadius: 3.4 + (i % 3) * 0.7,
        orbitSpeed: 0.35 + i * 0.08,
        orbitPhase: (i / count) * Math.PI * 2,
        height: 1.6 + (i % 4) * 1.15,
        spinSpeed: 0.9 + i * 0.15,
        neon: i % 2 === 0 ? '#00f0ff' : '#ff2bd6'
      });
    }
    return crystals;
  };

  // deterministic PRNG so reset reproduces the same scene
  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  S.mulberry32 = mulberry32;

  window.Scene = S;
})();