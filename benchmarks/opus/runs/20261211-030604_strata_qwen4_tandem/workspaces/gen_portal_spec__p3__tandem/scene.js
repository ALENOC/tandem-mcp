// scene.js - neon portal scene: geometry, crystals, stars, particles, grid, portal core
(function () {
  'use strict';

  var E = window.Engine3D;
  var v3 = E.v3;
  var v3scale = E.v3scale;

  var CYAN = '#00e5ff';
  var MAGENTA = '#ff2bd6';
  var VIOLET = '#8a5cff';
  var DARK_FILL = '#0b0f24';

  // ---------- box geometry ----------
  // Returns the 6 faces (quads) of an axis-aligned box centered at (cx,cy,cz)
  // with half-extents (hx,hy,hz). Each face: array of 4 world points.
  function boxFaces(cx, cy, cz, hx, hy, hz) {
    var x0 = cx - hx, x1 = cx + hx;
    var y0 = cy - hy, y1 = cy + hy;
    var z0 = cz - hz, z1 = cz + hz;
    return [
      [v3(x0, y0, z0), v3(x1, y0, z0), v3(x1, y1, z0), v3(x0, y1, z0)], // back
      [v3(x0, y0, z1), v3(x1, y0, z1), v3(x1, y1, z1), v3(x0, y1, z1)], // front
      [v3(x0, y0, z0), v3(x0, y0, z1), v3(x0, y1, z1), v3(x0, y1, z0)], // left
      [v3(x1, y0, z0), v3(x1, y0, z1), v3(x1, y1, z1), v3(x1, y1, z0)], // right
      [v3(x0, y1, z0), v3(x1, y1, z0), v3(x1, y1, z1), v3(x0, y1, z1)], // top
      [v3(x0, y0, z0), v3(x1, y0, z0), v3(x1, y0, z1), v3(x0, y0, z1)]  // bottom
    ];
  }

  // Portal structure: two-tier platform (2 boxes), twin pillars (2 boxes),
  // lintel (1 box), crown cap (1 box) = 6 boxes = 36 faces.
  function buildStructure() {
    var boxes = [
      // lower platform tier
      { c: v3(0, 0.25, 0), h: v3(4.5, 0.25, 2.2) },
      // upper platform tier
      { c: v3(0, 0.75, 0), h: v3(3.4, 0.25, 1.6) },
      // left pillar
      { c: v3(-2.4, 3.0, 0), h: v3(0.45, 2.0, 0.45) },
      // right pillar
      { c: v3(2.4, 3.0, 0), h: v3(0.45, 2.0, 0.45) },
      // lintel across the pillars
      { c: v3(0, 5.25, 0), h: v3(3.0, 0.35, 0.55) },
      // crown cap on top of the lintel
      { c: v3(0, 5.95, 0), h: v3(1.2, 0.35, 0.8) }
    ];
    var faces = [];
    for (var i = 0; i < boxes.length; i++) {
      var b = boxes[i];
      var fs = boxFaces(b.c.x, b.c.y, b.c.z, b.h.x, b.h.y, b.h.z);
      for (var j = 0; j < fs.length; j++) {
        var edge = (i % 2 === 0) ? CYAN : MAGENTA;
        faces.push({ pts: fs[j], fill: DARK_FILL, edge: edge, glow: edge });
      }
    }
    return faces; // exactly 36 faces
  }

  // ---------- octahedral crystals ----------
  // 6 crystals, 8 triangles each = 48 triangles. Each orbits the portal and spins.
  function makeCrystals() {
    var colors = [CYAN, MAGENTA, VIOLET, CYAN, MAGENTA, VIOLET];
    var crystals = [];
    for (var i = 0; i < 6; i++) {
      crystals.push({
        angle: (i / 6) * Math.PI * 2,
        spin: i * 0.7,
        orbitR: 5.2 + (i % 3) * 0.9,
        height: 2.2 + (i % 2) * 1.6,
        size: 0.55,
        color: colors[i],
        orbitSpeed: 0.35 + (i % 3) * 0.12,
        spinSpeed: 1.4 + (i % 2) * 0.6
      });
    }
    return crystals;
  }

  // Octahedron local vertices (unit size), scaled and rotated by spin.
  var OCTA = [
    v3(0, 1, 0), v3(0, -1, 0),
    v3(1, 0, 0), v3(-1, 0, 0),
    v3(0, 0, 1), v3(0, 0, -1)
  ];
  var OCTA_TRIS = [
    [0, 2, 4], [0, 4, 3], [0, 3, 5], [0, 5, 2],
    [1, 4, 2], [1, 3, 4], [1, 5, 3], [1, 2, 5]
  ];

  function rotateY(p, a) {
    var c = Math.cos(a), s = Math.sin(a);
    return v3(p.x * c + p.z * s, p.y, -p.x * s + p.z * c);
  }
  function rotateX(p, a) {
    var c = Math.cos(a), s = Math.sin(a);
    return v3(p.x, p.y * c - p.z * s, p.y * s + p.z * c);
  }

  // Push the 8 triangle faces of a crystal into the renderer.
  function addCrystalFaces(renderer, cr, time) {
    var cx = Math.cos(cr.angle) * cr.orbitR;
    var cz = Math.sin(cr.angle) * cr.orbitR;
    var cy = cr.height + Math.sin(time * 1.3 + cr.angle) * 0.35;
    var verts = [];
    for (var i = 0; i < OCTA.length; i++) {
      var p = v3scale(OCTA[i], cr.size);
      p = rotateY(p, cr.spin);
      p = rotateX(p, cr.spin * 0.6);
      verts.push(v3(p.x + cx, p.y + cy, p.z + cz));
    }
    for (var t = 0; t < OCTA_TRIS.length; t++) {
      var tri = OCTA_TRIS[t];
      renderer.addPoly(
        [verts[tri[0]], verts[tri[1]], verts[tri[2]]],
        cr.color, cr.color, cr.color
      );
    }
  }

  // ---------- stars ----------
  function makeStars(count) {
    var stars = [];
    for (var i = 0; i < count; i++) {
      stars.push({
        x: Math.random(),
        y: Math.random(),
        r: 0.6 + Math.random() * 1.4,
        phase: Math.random() * Math.PI * 2,
        twinkle: 0.8 + Math.random() * 2.2,
        hue: Math.random() < 0.7 ? '#cfe8ff' : (Math.random() < 0.5 ? CYAN : MAGENTA)
      });
    }
    return stars;
  }

  // ---------- particles ----------
  function makeParticles(count) {
    var parts = [];
    for (var i = 0; i < count; i++) {
      parts.push(spawnParticle(true));
    }
    return parts;
  }

  function spawnParticle(randomY) {
    var a = Math.random() * Math.PI * 2;
    var r = Math.random() * 3.2;
    return {
      x: Math.cos(a) * r,
      z: Math.sin(a) * r * 0.6,
      y: randomY ? Math.random() * 7.0 : 0.2,
      vy: 0.6 + Math.random() * 1.2,
      size: 1.0 + Math.random() * 2.0,
      color: Math.random() < 0.5 ? CYAN : (Math.random() < 0.5 ? MAGENTA : VIOLET)
    };
  }

  window.Scene = {
    CYAN: CYAN,
    MAGENTA: MAGENTA,
    VIOLET: VIOLET,
    buildStructure: buildStructure,
    makeCrystals: makeCrystals,
    addCrystalFaces: addCrystalFaces,
    makeStars: makeStars,
    makeParticles: makeParticles,
    spawnParticle: spawnParticle
  };
})();