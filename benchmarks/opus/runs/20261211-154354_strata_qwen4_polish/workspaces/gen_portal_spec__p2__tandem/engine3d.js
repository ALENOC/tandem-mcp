/* engine3d.js - tiny software 3D renderer on Canvas 2D. No WebGL, no libraries. */
(function () {
  'use strict';

  var E = {};

  // ---------- vec3 math ----------
  E.v3 = function (x, y, z) { return { x: x, y: y, z: z }; };

  E.sub = function (a, b) { return { x: a.x - b.x, y: a.y - b.y, z: a.z - b.z }; };

  E.cross = function (a, b) {
    return {
      x: a.y * b.z - a.z * b.y,
      y: a.z * b.x - a.x * b.z,
      z: a.x * b.y - a.y * b.x
    };
  };

  E.dot = function (a, b) { return a.x * b.x + a.y * b.y + a.z * b.z; };

  E.norm = function (a) {
    var l = Math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z) || 1;
    return { x: a.x / l, y: a.y / l, z: a.z / l };
  };

  // ---------- mat4 math (column-major, like WebGL) ----------
  E.mat4Identity = function () {
    return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  };

  E.mat4Mul = function (a, b) {
    var o = new Float32Array(16);
    for (var c = 0; c < 4; c++) {
      for (var r = 0; r < 4; r++) {
        var s = 0;
        for (var k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k];
        o[c * 4 + r] = s;
      }
    }
    return o;
  };

  E.mat4Translate = function (x, y, z) {
    var m = E.mat4Identity();
    m[12] = x; m[13] = y; m[14] = z;
    return m;
  };

  E.mat4Scale = function (x, y, z) {
    var m = E.mat4Identity();
    m[0] = x; m[5] = y; m[10] = z;
    return m;
  };

  E.mat4RotY = function (a) {
    var c = Math.cos(a), s = Math.sin(a);
    var m = E.mat4Identity();
    m[0] = c; m[2] = -s; m[8] = s; m[10] = c;
    return m;
  };

  E.mat4RotX = function (a) {
    var c = Math.cos(a), s = Math.sin(a);
    var m = E.mat4Identity();
    m[5] = c; m[6] = s; m[9] = -s; m[10] = c;
    return m;
  };

  E.mat4RotZ = function (a) {
    var c = Math.cos(a), s = Math.sin(a);
    var m = E.mat4Identity();
    m[0] = c; m[1] = s; m[4] = -s; m[5] = c;
    return m;
  };

  E.xformPoint = function (m, p) {
    return {
      x: m[0] * p.x + m[4] * p.y + m[8] * p.z + m[12],
      y: m[1] * p.x + m[5] * p.y + m[9] * p.z + m[13],
      z: m[2] * p.x + m[6] * p.y + m[10] * p.z + m[14]
    };
  };

  E.xformDir = function (m, d) {
    return {
      x: m[0] * d.x + m[4] * d.y + m[8] * d.z,
      y: m[1] * d.x + m[5] * d.y + m[9] * d.z,
      z: m[2] * d.x + m[6] * d.y + m[10] * d.z
    };
  };

  // ---------- camera + perspective projection ----------
  E.makeCamera = function (eye, target, fovDeg, aspect, near, far) {
    var f = E.norm(E.sub(target, eye));
    var up = { x: 0, y: 1, z: 0 };
    var s = E.norm(E.cross(f, up));
    var u = E.cross(s, f);
    var view = new Float32Array([
      s.x, u.x, -f.x, 0,
      s.y, u.y, -f.y, 0,
      s.z, u.z, -f.z, 0,
      -E.dot(s, eye), -E.dot(u, eye), E.dot(f, eye), 1
    ]);
    var fy = 1 / Math.tan((fovDeg * Math.PI / 180) / 2);
    var nf = 1 / (near - far);
    var proj = new Float32Array([
      fy / aspect, 0, 0, 0,
      0, fy, 0, 0,
      0, 0, (far + near) * nf, -1,
      0, 0, 2 * far * near * nf, 0
    ]);
    return { view: view, proj: proj, eye: eye, target: target };
  };

  E.viewProj = function (cam) { return E.mat4Mul(cam.proj, cam.view); };

  // Project a world point to screen space. Returns {x, y, depth, visible}.
  E.project = function (vp, p, w, h) {
    var cx = vp[0] * p.x + vp[4] * p.y + vp[8] * p.z + vp[12];
    var cy = vp[1] * p.x + vp[5] * p.y + vp[9] * p.z + vp[13];
    var cz = vp[2] * p.x + vp[6] * p.y + vp[10] * p.z + vp[14];
    var cw = vp[3] * p.x + vp[7] * p.y + vp[11] * p.z + vp[15];
    if (cw <= 0.1) return { x: 0, y: 0, depth: 0, visible: false };
    var ndcX = cx / cw, ndcY = cy / cw;
    return {
      x: (ndcX * 0.5 + 0.5) * w,
      y: (1 - (ndcY * 0.5 + 0.5)) * h,
      depth: cw,
      visible: true
    };
  };

  // ---------- polygon drawing ----------
  // Draws one convex polygon (3+ points) with flat shading, back-face culling
  // and painter's depth. items: array of {pts:[world pts], color:[r,g,b], ...}
  // Each item is culled/sorted/drawn here. Returns number of polys drawn.
  E.drawPolys = function (ctx, items, cam, vp, w, h) {
    var queue = [];
    for (var i = 0; i < items.length; i++) {
      var it = items[i];
      var pts = it.pts;
      var n = pts.length;
      if (n < 3) continue;

      // face normal from first three vertices
      var e1 = E.sub(pts[1], pts[0]);
      var e2 = E.sub(pts[2], pts[0]);
      var nrm = E.cross(e1, e2);
      var nl = Math.sqrt(nrm.x * nrm.x + nrm.y * nrm.y + nrm.z * nrm.z);
      if (nl < 1e-9) continue;
      nrm.x /= nl; nrm.y /= nl; nrm.z /= nl;

      // back-face culling: skip faces pointing away from the camera
      var toCam = E.sub(cam.eye, pts[0]);
      if (E.dot(nrm, toCam) <= 0) continue;

      // project all vertices
      var sp = [];
      var ok = true;
      var depth = 0;
      for (var j = 0; j < n; j++) {
        var pr = E.project(vp, pts[j], w, h);
        if (!pr.visible) { ok = false; break; }
        sp.push(pr);
        depth += pr.depth;
      }
      if (!ok) continue;
      depth /= n;

      // flat shading: lambert against a fixed light + ambient
      var light = E.norm({ x: 0.45, y: 0.85, z: 0.35 });
      var lam = Math.abs(E.dot(nrm, light));
      var shade = 0.35 + 0.65 * lam;
      var col = it.color;
      var r = Math.min(255, Math.round(col[0] * shade));
      var g = Math.min(255, Math.round(col[1] * shade));
      var b = Math.min(255, Math.round(col[2] * shade));

      queue.push({ sp: sp, depth: depth, fill: 'rgb(' + r + ',' + g + ',' + b + ')' });
    }

    // painter's algorithm: far first, near last
    queue.sort(function (a, b) { return b.depth - a.depth; });

    for (var k = 0; k < queue.length; k++) {
      var q = queue[k];
      ctx.beginPath();
      ctx.moveTo(q.sp[0].x, q.sp[0].y);
      for (var m = 1; m < q.sp.length; m++) ctx.lineTo(q.sp[m].x, q.sp[m].y);
      ctx.closePath();
      ctx.fillStyle = q.fill;
      ctx.fill();
    }
    return queue.length;
  };

  window.Engine3D = E;
})();