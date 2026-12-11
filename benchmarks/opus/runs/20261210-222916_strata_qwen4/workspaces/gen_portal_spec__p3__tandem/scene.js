// scene.js - neon portal scene: geometry, stars, particles, crystals, portal, grid.
(function () {
  'use strict';
  var E = window.Engine3D;
  var v3 = E.v3, v3sub = E.v3sub, v3add = E.v3add, v3scale = E.v3scale;
  var v3dot = E.v3dot, v3cross = E.v3cross, v3norm = E.v3norm;
  var m4mul = E.m4mul, m4rotX = E.m4rotX, m4rotY = E.m4rotY, m4translate = E.m4translate;
  var m4transformPoint = E.m4transformPoint;

  var PALETTE = {
    cyan: { r: 0, g: 240, b: 255 },
    magenta: { r: 255, g: 43, b: 214 },
    violet: { r: 138, g: 92, b: 255 }
  };

  // ---------- box geometry: 6 faces (quads) with outward normals ----------
  function makeBox(cx, cy, cz, sx, sy, sz) {
    var hx = sx / 2, hy = sy / 2, hz = sz / 2;
    var c = [
      v3(cx - hx, cy - hy, cz - hz), // 0
      v3(cx + hx, cy - hy, cz - hz), // 1
      v3(cx + hx, cy + hy, cz - hz), // 2
      v3(cx - hx, cy + hy, cz - hz), // 3
      v3(cx - hx, cy - hy, cz + hz), // 4
      v3(cx + hx, cy - hy, cz + hz), // 5
      v3(cx + hx, cy + hy, cz + hz), // 6
      v3(cx - hx, cy + hy, cz + hz)  // 7
    ];
    var defs = [
      [[0, 1, 2, 3], v3(0, 0, -1)],
      [[4, 5, 6, 7], v3(0, 0, 1)],
      [[0, 3, 7, 4], v3(-1, 0, 0)],
      [[1, 2, 6, 5], v3(1, 0, 0)],
      [[3, 2, 6, 7], v3(0, 1, 0)],
      [[0, 1, 5, 4], v3(0, -1, 0)]
    ];
    var faces = [];
    for (var i = 0; i < defs.length; i++) {
      var idx = defs[i][0];
      faces.push({
        verts: [c[idx[0]], c[idx[1]], c[idx[2]], c[idx[3]]],
        normal: defs[i][1]
      });
    }
    return faces;
  }

  // ---------- octahedron: 8 triangles ----------
  function octaBaseVerts() {
    return [
      v3(0, 1, 0),   // top
      v3(0, -1, 0),  // bottom
      v3(1, 0, 0),   // e0
      v3(0, 0, 1),   // e1
      v3(-1, 0, 0),  // e2
      v3(0, 0, -1)   // e3
    ];
  }
  var OCTA_TRIS = [
    [0, 2, 3], [0, 3, 4], [0, 4, 5], [0, 5, 2],
    [1, 3, 2], [1, 4, 3], [1, 5, 4], [1, 2, 5]
  ];

  function faceNormal(a, b, c) {
    return v3norm(v3cross(v3sub(b, a), v3sub(c, a)));
  }

  // ---------- scene ----------
  function create() {
    var scene = {};

    // Static portal structure: 6 boxes = 36 faces.
    var boxes = [];
    // two-tier platform
    boxes.push({ faces: makeBox(0, 0.25, 0, 5.2, 0.5, 3.2), color: PALETTE.violet });
    boxes.push({ faces: makeBox(0, 0.75, 0, 4.2, 0.5, 2.6), color: PALETTE.violet });
    // twin pillars
    boxes.push({ faces: makeBox(-1.75, 2.5, 0, 0.5, 3.0, 0.5), color: PALETTE.cyan });
    boxes.push({ faces: makeBox(1.75, 2.5, 0, 0.5, 3.0, 0.5), color: PALETTE.cyan });
    // lintel
    boxes.push({ faces: makeBox(0, 4.1, 0, 4.0, 0.4, 0.5), color: PALETTE.magenta });
    // crown cap
    boxes.push({ faces: makeBox(0, 4.5, 0, 1.2, 0.4, 0.6), color: PALETTE.magenta });
    scene.boxFaceCount = 0;
    for (var b = 0; b < boxes.length; b++) scene.boxFaceCount += boxes[b].faces.length;
    scene.boxes = boxes;

    // Portal center between the pillars.
    scene.portalCenter = v3(0, 2.5, 0);
    scene.portalWidth = 3.0;

    // Six octahedral crystals orbiting the portal, each spinning on its own axis.
    var crystals = [];
    var baseOcta = octaBaseVerts();
    for (var i = 0; i < 6; i++) {
      crystals.push({
        orbitRadius: 3.4,
        orbitSpeed: 0.5 + (i % 3) * 0.12,
        orbitPhase: (i / 6) * Math.PI * 2,
        height: 2.5 + Math.sin(i * 1.7) * 0.6,
        spinSpeed: 1.2 + (i % 2) * 0.4,
        spinPhase: i * 0.9,
        scale: 0.35,
        color: (i % 2 === 0) ? PALETTE.cyan : PALETTE.magenta,
        baseVerts: baseOcta
      });
    }
    scene.crystals = crystals;
    scene.crystalTriCount = crystals.length * 8; // 48

    // 180 twinkling stars on a far sphere.
    var stars = [];
    for (var s = 0; s < 180; s++) {
      var theta = Math.random() * Math.PI * 2;
      var phi = Math.acos(2 * Math.random() - 1);
      var R = 60;
      stars.push({
        pos: v3(R * Math.sin(phi) * Math.cos(theta), R * Math.cos(phi) * 0.6 + 8, R * Math.sin(phi) * Math.sin(theta)),
        phase: Math.random() * Math.PI * 2,
        twinkleSpeed: 1.5 + Math.random() * 2.5,
        color: (s % 3 === 0) ? PALETTE.cyan : (s % 3 === 1) ? PALETTE.magenta : PALETTE.violet
      });
    }
    scene.stars = stars;
    scene.starCount = stars.length;

    // 110 rising particles.
    var particles = [];
    scene.particleCount = 110;
    scene.initParticles = function () {
      particles.length = 0;
      for (var p = 0; p < 110; p++) {
        particles.push(scene.spawnParticle(true));
      }
    };
    scene.spawnParticle = function (randomLife) {
      var ang = Math.random() * Math.PI * 2;
      var rad = Math.random() * 2.2;
      return {
        x: Math.cos(ang) * rad,
        z: Math.sin(ang) * rad * 0.6,
        y: 1.0 + (randomLife ? Math.random() * 4 : 0),
        vy: 0.6 + Math.random() * 0.9,
        life: randomLife ? Math.random() * 3 : 0,
        maxLife: 3 + Math.random() * 2,
        color: (Math.random() < 0.5) ? PALETTE.cyan : PALETTE.magenta
      };
    };
    scene.particles = particles;
    scene.initParticles();

    // Advance particles by d (= dt * speed).
    scene.updateParticles = function (d) {
      for (var p = 0; p < particles.length; p++) {
        var pt = particles[p];
        pt.y += pt.vy * d;
        pt.life += d;
        if (pt.life >= pt.maxLife || pt.y > 6.5) {
          particles[p] = scene.spawnParticle(false);
        }
      }
    };

    // ---------- rendering ----------
    scene.render = function (renderer, state) {
      var ctx = renderer.ctx;
      var items = [];

      // stars (twinkle from simTime)
      for (var s = 0; s < stars.length; s++) {
        var st = stars[s];
        var pr = renderer.project(st.pos);
        if (!pr) continue;
        var tw = 0.5 + 0.5 * Math.sin(state.simTime * st.twinkleSpeed + st.phase);
        var alpha = 0.15 + 0.75 * tw;
        ctx.globalAlpha = alpha;
        ctx.fillStyle = 'rgb(' + st.color.r + ',' + st.color.g + ',' + st.color.b + ')';
        ctx.beginPath();
        ctx.arc(pr.x, pr.y, 1.1 + tw * 0.8, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;

      // cyber grid floor (scrolls with gridOffset)
      drawGrid(renderer, state.gridOffset);

      // box faces + crystal triangles, painter-sorted
      for (var bi = 0; bi < boxes.length; bi++) {
        var box = boxes[bi];
        for (var fi = 0; fi < box.faces.length; fi++) {
          var f = box.faces[fi];
          pushFace(items, renderer, f.verts, box.color, f.normal, { glow: 8, stroke: 'rgba(0,0,0,0.35)' });
        }
      }
      for (var ci = 0; ci < crystals.length; ci++) {
        var cr = crystals[ci];
        var orbitA = state.simTime * cr.orbitSpeed + cr.orbitPhase;
        var cx = scene.portalCenter.x + Math.cos(orbitA) * cr.orbitRadius;
        var cz = scene.portalCenter.z + Math.sin(orbitA) * cr.orbitRadius;
        var cy = cr.height + Math.sin(state.simTime * 0.8 + cr.orbitPhase) * 0.3;
        var spin = m4mul(m4rotY(state.simTime * cr.spinSpeed + cr.spinPhase), m4rotX(state.simTime * cr.spinSpeed * 0.6));
        var worldVerts = [];
        for (var v = 0; v < cr.baseVerts.length; v++) {
          var sv = m4transformPoint(spin, v3scale(cr.baseVerts[v], cr.scale));
          worldVerts.push(v3add(sv, v3(cx, cy, cz)));
        }
        for (var t = 0; t < OCTA_TRIS.length; t++) {
          var tri = OCTA_TRIS[t];
          var a = worldVerts[tri[0]], bb = worldVerts[tri[1]], cc = worldVerts[tri[2]];
          var n = faceNormal(a, bb, cc);
          pushFace(items, renderer, [a, bb, cc], cr.color, n, { glow: 10, alpha: 0.95 });
        }
      }
      renderer.renderSorted(items);

      // portal rings (opposite directions) + glowing core
      drawRing(renderer, scene.portalCenter, 1.6, state.ring1Angle, PALETTE.cyan, 28);
      drawRing(renderer, scene.portalCenter, 1.15, state.ring2Angle, PALETTE.magenta, 22);
      drawCore(renderer, scene.portalCenter, state.simTime);

      // particles
      for (var pi = 0; pi < particles.length; pi++) {
        var pt = particles[pi];
        var pp = renderer.project(v3(pt.x, pt.y, pt.z));
        if (!pp) continue;
        var fade = 1 - pt.life / pt.maxLife;
        if (fade < 0) fade = 0;
        renderer.drawGlowPoint(pp, pt.color, 5, 0.7 * fade);
      }
    };

    function pushFace(items, renderer, verts, color, normal, opts) {
      // quick depth + near-plane check for sorting
      var depth = 0, cnt = 0;
      for (var i = 0; i < verts.length; i++) {
        var pr = renderer.project(verts[i]);
        if (!pr) return;
        depth += pr.depth; cnt++;
      }
      depth /= cnt;
      items.push({ depth: depth, draw: function () { renderer.drawPoly(verts, color, normal, opts); } });
    }

    function drawGrid(renderer, offset) {
      var ctx = renderer.ctx;
      var extent = 12, spacing = 1;
      var base = ((offset % spacing) + spacing) % spacing;
      ctx.lineWidth = 1;
      // lines running along X (varying z), cyan, scroll with offset
      for (var i = -extent; i <= extent; i++) {
        var z = i * spacing - base;
        var a = renderer.project(v3(-extent, 0, z));
        var b = renderer.project(v3(extent, 0, z));
        if (!a || !b) continue;
        ctx.strokeStyle = 'rgba(0,240,255,0.35)';
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      }
      // lines running along Z (varying x), magenta
      for (var j = -extent; j <= extent; j++) {
        var x = j * spacing;
        var c = renderer.project(v3(x, 0, -extent));
        var d = renderer.project(v3(x, 0, extent));
        if (!c || !d) continue;
        ctx.strokeStyle = 'rgba(255,43,214,0.30)';
        ctx.beginPath(); ctx.moveTo(c.x, c.y); ctx.lineTo(d.x, d.y); ctx.stroke();
      }
    }

    function drawRing(renderer, center, radius, angle, color, segments) {
      var ctx = renderer.ctx;
      ctx.lineWidth = 2;
      ctx.shadowBlur = 10;
      ctx.shadowColor = 'rgba(' + color.r + ',' + color.g + ',' + color.b + ',0.8)';
      for (var i = 0; i < segments; i++) {
        var a0 = (i / segments) * Math.PI * 2 + angle;
        var a1 = ((i + 1) / segments) * Math.PI * 2 + angle;
        var p0 = renderer.project(v3(center.x + Math.cos(a0) * radius, center.y + Math.sin(a0) * radius, center.z));
        var p1 = renderer.project(v3(center.x + Math.cos(a1) * radius, center.y + Math.sin(a1) * radius, center.z));
        if (!p0 || !p1) continue;
        // brightness varies around the ring so rotation is visible
        var bright = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(a0 * 3));
        ctx.strokeStyle = 'rgba(' + color.r + ',' + color.g + ',' + color.b + ',' + bright.toFixed(3) + ')';
        ctx.beginPath(); ctx.moveTo(p0.x, p0.y); ctx.lineTo(p1.x, p1.y); ctx.stroke();
      }
      ctx.shadowBlur = 0;
    }

    function drawCore(renderer, center, simTime) {
      var ctx = renderer.ctx;
      var p = renderer.project(center);
      if (!p) return;
      // screen radius from a world offset
      var edge = renderer.project(v3(center.x + 0.8, center.y, center.z));
      var R = edge ? Math.max(Math.hypot(edge.x - p.x, edge.y - p.y), 6) : 40;
      var pulse = 1 + 0.12 * Math.sin(simTime * 2.2);
      R *= pulse;
      var g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, R);
      // small bright center (under 12% of radius), translucent falloff
      g.addColorStop(0, 'rgba(180,250,255,0.85)');
      g.addColorStop(0.10, 'rgba(0,240,255,0.55)');
      g.addColorStop(0.45, 'rgba(138,92,255,0.22)');
      g.addColorStop(1, 'rgba(138,92,255,0)');
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(p.x, p.y, R, 0, Math.PI * 2);
      ctx.fill();
      // tiny bright core dot
      ctx.fillStyle = 'rgba(200,255,255,0.9)';
      ctx.beginPath();
      ctx.arc(p.x, p.y, Math.max(R * 0.06, 1.5), 0, Math.PI * 2);
      ctx.fill();
    }

    return scene;
  }

  window.Scene = { create: create, PALETTE: PALETTE };
})();