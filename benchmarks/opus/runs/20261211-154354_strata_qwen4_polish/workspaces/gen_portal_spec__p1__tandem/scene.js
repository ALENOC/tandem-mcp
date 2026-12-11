/* scene.js - neon portal scene geometry and entity data.
 * Depends on Engine3D (loaded first). Exposes global: Scene
 */
(function (global) {
  'use strict';

  var E = global.Engine3D;

  var COLORS = {
    cyan: '#00f0ff',
    magenta: '#ff2bd6',
    violet: '#8a5cff'
  };

  var PORTAL_CENTER = { x: 0, y: 3, z: 0 };

  // ---------- box mesh (6 quad faces, centered at origin) ----------
  // opts.edge: optional edge stroke color override (e.g. cyan silhouette highlight)
  function makeBox(w, h, d, color, opts) {
    opts = opts || {};
    var x = w / 2, y = h / 2, z = d / 2;
    var verts = [
      E.v3(-x, -y, -z), E.v3(x, -y, -z), E.v3(x, y, -z), E.v3(-x, y, -z),
      E.v3(-x, -y, z), E.v3(x, -y, z), E.v3(x, y, z), E.v3(-x, y, z)
    ];
    var faces = [
      { idx: [0, 1, 2, 3], color: color }, // -z
      { idx: [4, 5, 6, 7], color: color }, // +z
      { idx: [0, 4, 7, 3], color: color }, // -x
      { idx: [1, 5, 6, 2], color: color }, // +x
      { idx: [3, 2, 6, 7], color: color }, // +y
      { idx: [0, 1, 5, 4], color: color }  // -y
    ];
    var c = E.v3(0, 0, 0);
    for (var i = 0; i < faces.length; i++) E.orientOutward(verts, faces[i].idx, c);
    if (opts.edge) {
      // cyan edge highlight on the top silhouette edges only
      faces[4].edge = opts.edge;
      faces[2].edge = opts.edge;
      faces[3].edge = opts.edge;
    }
    return { vertices: verts, faces: faces };
  }

  // ---------- octahedron mesh (8 triangle faces) ----------
  function makeOctahedron(s, color) {
    var verts = [
      E.v3(s, 0, 0), E.v3(-s, 0, 0),
      E.v3(0, s, 0), E.v3(0, -s, 0),
      E.v3(0, 0, s), E.v3(0, 0, -s)
    ];
    var faces = [
      { idx: [0, 2, 4], color: color },
      { idx: [2, 1, 4], color: color },
      { idx: [1, 3, 4], color: color },
      { idx: [3, 0, 4], color: color },
      { idx: [0, 5, 2], color: color },
      { idx: [2, 5, 1], color: color },
      { idx: [1, 5, 3], color: color },
      { idx: [3, 5, 0], color: color }
    ];
    var c = E.v3(0, 0, 0);
    for (var i = 0; i < faces.length; i++) E.orientOutward(verts, faces[i].idx, c);
    return { vertices: verts, faces: faces };
  }

  // ---------- portal structure: 6 boxes = 36 faces ----------
  // two-tier platform (2), twin pillars (2), lintel (1), crown cap (1)
  // platform tiers get a two-tone flat shade (lighter top, darker front)
  // plus a cyan edge stroke on the top silhouette edges
  var structure = [
    { mesh: makeBox(7, 0.5, 4, COLORS.violet, { edge: COLORS.cyan }), model: E.m4translate(0, 0.25, 0) },   // platform tier 1
    { mesh: makeBox(5, 0.5, 3, COLORS.violet, { edge: COLORS.cyan }), model: E.m4translate(0, 0.75, 0) },   // platform tier 2
    { mesh: makeBox(0.6, 4, 0.6, COLORS.cyan),   model: E.m4translate(-2.2, 3, 0) },   // pillar left
    { mesh: makeBox(0.6, 4, 0.6, COLORS.cyan),   model: E.m4translate(2.2, 3, 0) },    // pillar right
    { mesh: makeBox(5, 0.6, 0.6, COLORS.magenta), model: E.m4translate(0, 5.3, 0) },   // lintel
    { mesh: makeBox(2, 0.5, 0.8, COLORS.magenta), model: E.m4translate(0, 5.85, 0) }   // crown cap
  ];

  // two-tone platform shading: top face lighter violet, front face darker
  (function () {
    var tiers = [structure[0], structure[1]];
    for (var i = 0; i < tiers.length; i++) {
      var faces = tiers[i].mesh.faces;
      for (var f = 0; f < faces.length; f++) {
        var n = E.faceNormal(tiers[i].mesh.vertices, faces[f].idx);
        if (n.y > 0.5) faces[f].shade = 1.6;         // top: bright violet
        else if (n.z > 0.5) faces[f].shade = 0.7;    // front (+z): darker
      }
    }
  })();

  // ---------- orbiting crystals: 6 octahedra x 8 tris = 48 triangles ----------
  var crystalMesh = makeOctahedron(0.45, COLORS.cyan);
  var CRYSTAL_COUNT = 6;
  // orbit radius keeps the crystals outside the pillar bounding boxes
  // (pillars at x = +/-2.2, half-width 0.3, crystal half-extent ~0.45)
  var CRYSTAL_ORBIT_R = 4.2;

  // ---------- 180 twinkling stars on a far sphere shell ----------
  var stars = [];
  for (var i = 0; i < 180; i++) {
    var theta = Math.random() * Math.PI * 2;
    var phi = Math.acos(2 * Math.random() - 1);
    var r = 45 + Math.random() * 25;
    stars.push({
      x: r * Math.sin(phi) * Math.cos(theta),
      y: Math.abs(r * Math.cos(phi)) * 0.8 + 2,
      z: r * Math.sin(phi) * Math.sin(theta),
      phase: Math.random() * Math.PI * 2,
      tw: 1 + Math.random() * 2.5,
      radius: 1 + Math.random() * 1.4,
      color: (i % 3 === 0) ? COLORS.cyan : (i % 3 === 1) ? COLORS.magenta : COLORS.violet
    });
  }

  // ---------- 110 particles rising from the portal, respawn at the bottom ----------
  var particles = [];
  for (var j = 0; j < 110; j++) {
    particles.push({
      x: (Math.random() - 0.5) * 3,
      y: 1 + Math.random() * 5.5,
      z: (Math.random() - 0.5) * 1,
      vy: 0.6 + Math.random() * 1.1,
      radius: 1.4 + Math.random() * 1.4,
      color: (j % 3 === 0) ? COLORS.cyan : (j % 3 === 1) ? COLORS.magenta : COLORS.violet
    });
  }

  // ---------- cyber grid floor: world-space rows and columns ----------
  // rows at constant z (scroll toward the camera), columns at fixed x;
  // app.js projects each line through the perspective projection so rows
  // compress near the horizon and columns converge to the vanishing point
  var GRID_SPACING = 1.5;
  var GRID_HALF = 15;
  var GRID_LINES = 21; // -15..15 step 1.5
  var gridRows = [];
  var gridCols = [];
  for (var gi = 0; gi < GRID_LINES; gi++) {
    var g = -GRID_HALF + gi * GRID_SPACING;
    gridRows.push({ z: g, color: (gi % 2 === 0) ? COLORS.cyan : COLORS.magenta });
    gridCols.push({ x: g, color: (gi % 2 === 0) ? COLORS.magenta : COLORS.cyan });
  }

  global.Scene = {
    COLORS: COLORS,
    PORTAL_CENTER: PORTAL_CENTER,
    structure: structure,
    crystalMesh: crystalMesh,
    CRYSTAL_COUNT: CRYSTAL_COUNT,
    CRYSTAL_ORBIT_R: CRYSTAL_ORBIT_R,
    stars: stars,
    particles: particles,
    gridRows: gridRows,
    gridCols: gridCols,
    GRID_SPACING: GRID_SPACING,
    GRID_HALF: GRID_HALF
  };
})(window);