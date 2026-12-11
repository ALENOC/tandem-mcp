// engine3d.js - hand-written software 3D renderer: vec/matrix math,
// perspective projection, painter's-algorithm depth sort, flat shading.
// No WebGL, no libraries. Drawn with Canvas 2D.
(function () {
  'use strict';

  var E = {};

  // ---------- vec3 math ----------
  E.v3 = function (x, y, z) { return { x: x, y: y, z: z }; };

  E.v3sub = function (a, b) { return { x: a.x - b.x, y: a.y - b.y, z: a.z - b.z }; };

  E.v3cross = function (a, b) {
    return {
      x: a.y * b.z - a.z * b.y,
      y: a.z * b.x - a.x * b.z,
      z: a.x * b.y - a.y * b.x
    };
  };

  E.v3dot = function (a, b) { return a.x * b.x + a.y * b.y + a.z * b.z; };

  E.v3len = function (a) { return Math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z); };

  E.v3norm = function (a) {
    var l = E.v3len(a);
    if (l < 1e-9) return { x: 0, y: 1, z: 0 };
    return { x: a.x / l, y: a.y / l, z: a.z / l };
  };

  // ---------- 4x4 matrix math (column-major, like WebGL layout) ----------
  E.mat4Identity = function () {
    return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  };

  E.mat4Mul = function (a, b) {
    var out = new Float32Array(16);
    for (var col = 0; col < 4; col++) {
      for (var row = 0; row < 4; row++) {
        var s = 0;
        for (var k = 0; k < 4; k++) {
          s += a[k * 4 + row] * b[col * 4 + k];
        }
        out[col * 4 + row] = s;
      }
    }
    return out;
  };

  E.mat4RotY = function (ang) {
    var c = Math.cos(ang), s = Math.sin(ang);
    return new Float32Array([c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]);
  };

  E.mat4RotX = function (ang) {
    var c = Math.cos(ang), s = Math.sin(ang);
    return new Float32Array([1, 0, 0, 0, 0, c, -s, 0, 0, s, c, 0, 0, 0, 0, 1]);
  };

  E.mat4RotZ = function (ang) {
    var c = Math.cos(ang), s = Math.sin(ang);
    return new Float32Array([c, -s, 0, 0, s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  };

  E.mat4Translate = function (x, y, z) {
    return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]);
  };

  E.mat4Scale = function (x, y, z) {
    return new Float32Array([x, 0, 0, 0, 0, y, 0, 0, 0, 0, z, 0, 0, 0, 0, 1]);
  };

  E.mat4Apply = function (m, v) {
    var x = v.x, y = v.y, z = v.z;
    return {
      x: m[0] * x + m[4] * y + m[8] * z + m[12],
      y: m[1] * x + m[5] * y + m[9] * z + m[13],
      z: m[2] * x + m[6] * y + m[10] * z + m[14]
    };
  };

  // ---------- perspective projection ----------
  // fov in radians, aspect = w/h, near/far clip distances.
  E.makePerspective = function (fovY, aspect, near, far) {
    var f = 1 / Math.tan(fovY / 2);
    var nf = 1 / (near - far);
    return new Float32Array([
      f / aspect, 0, 0, 0,
      0, f, 0, 0,
      0, 0, (far + near) * nf, -1,
      0, 0, 2 * far * near * nf, 0
    ]);
  };

  // Project a view-space point to screen pixels. Returns {x, y, depth, w}.
  // depth is the view-space distance from the camera (for painter sort).
  E.projectPoint = function (p, proj, w, h) {
    var cx = proj[0] * p.x;
    var cy = proj[5] * p.y;
    var cz = proj[10] * p.z + proj[14];
    var cw = -p.z; // w = -z_view
    if (cw < 1e-4) cw = 1e-4;
    var ndcX = cx / cw;
    var ndcY = cy / cw;
    return {
      x: (ndcX * 0.5 + 0.5) * w,
      y: (1 - (ndcY * 0.5 + 0.5)) * h,
      depth: -p.z,
      w: cw
    };
  };

  // ---------- camera view matrix ----------
  // Camera sits at (dist, height, 0) rotated by angle around the target,
  // looking at target. Returns the view matrix.
  E.lookAt = function (eye, target, up) {
    var f = E.v3norm(E.v3sub(target, eye));
    var s = E.v3norm(E.v3cross(f, up));
    var u = E.v3cross(s, f);
    return new Float32Array([
      s.x, u.x, -f.x, 0,
      s.y, u.y, -f.y, 0,
      s.z, u.z, -f.z, 0,
      -E.v3dot(s, eye), -E.v3dot(u, eye), E.v3dot(f, eye), 1
    ]);
  };

  // ---------- painter's algorithm depth sort ----------
  // Sorts a list of {depth, ...} items back-to-front (largest depth first).
  E.depthSortBackToFront = function (items) {
    items.sort(function (a, b) { return b.depth - a.depth; });
    return items;
  };

  // ---------- flat shading ----------
  // Given a face normal (world space) and a directional light, returns a
  // dark translucent glass fill color plus a neon edge color.
  E.flatShade = function (normal, lightDir, baseFill, neonColor) {
    var d = E.v3dot(normal, lightDir);
    if (d < 0) d = -d; // two-sided lighting
    var lit = 0.25 + 0.75 * d;
    var r = Math.round(baseFill[0] * lit);
    var g = Math.round(baseFill[1] * lit);
    var b = Math.round(baseFill[2] * lit);
    return {
      fill: 'rgba(' + r + ',' + g + ',' + b + ',0.85)',
      edge: neonColor,
      intensity: lit
    };
  };

  // ---------- polygon rasterization helpers (Canvas 2D) ----------
  // Draw a filled + stroked polygon from projected screen points.
  E.fillPoly = function (ctx, pts, fill, edge, edgeWidth) {
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (var i = 1; i < pts.length; i++) ctx.lineTo(pts[i].x, pts[i].y);
    ctx.closePath();
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (edge) {
      ctx.strokeStyle = edge;
      ctx.lineWidth = edgeWidth || 1;
      ctx.stroke();
    }
  };

  window.Engine3D = E;
})();