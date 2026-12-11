'use strict';
/* Minimal software 3D renderer: perspective projection, painter's algorithm
   depth sort, flat shading, drawn onto a Canvas 2D context. */
var Engine3D = (function () {
  var ctx = null;
  var W = 0, H = 0;
  var cam = { eye: [0, 3.6, 9], target: [0, 2.2, 0], fov: 60 * Math.PI / 180 };
  var view = { right: [1, 0, 0], up: [0, 1, 0], fwd: [0, 0, 1] };
  var queue = [];
  var focal = 500;
  var NEAR = 0.1;
  var LIGHT = (function () {
    var l = [-0.45, 0.8, 0.5];
    var n = Math.hypot(l[0], l[1], l[2]);
    return [l[0] / n, l[1] / n, l[2] / n];
  })();

  function sub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function cross(a, b) {
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  }
  function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function norm(a) {
    var l = Math.hypot(a[0], a[1], a[2]) || 1;
    return [a[0] / l, a[1] / l, a[2] / l];
  }

  function setContext(c) { ctx = c; }
  function setSize(w, h) { W = w; H = h; }

  function updateCamera(eye, target) {
    cam.eye = eye;
    cam.target = target;
    var f = norm(sub(target, eye));
    var r = norm(cross(f, [0, 1, 0]));
    var u = cross(r, f);
    view.right = r;
    view.up = u;
    view.fwd = f;
  }

  function project(p) {
    var v = sub(p, cam.eye);
    var z = dot(v, view.fwd);
    if (z <= NEAR) return null;
    var s = focal / z;
    return { x: W / 2 + dot(v, view.right) * s, y: H / 2 - dot(v, view.up) * s, z: z };
  }

  /* Project a segment, clipping against the near plane. */
  function projectSeg(a, b) {
    var va = sub(a, cam.eye), vb = sub(b, cam.eye);
    var za = dot(va, view.fwd), zb = dot(vb, view.fwd);
    if (za < NEAR && zb < NEAR) return null;
    if (za < NEAR) {
      var t = (NEAR - za) / (zb - za);
      a = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
      za = NEAR;
    } else if (zb < NEAR) {
      var t2 = (NEAR - zb) / (za - zb);
      b = [b[0] + (a[0] - b[0]) * t2, b[1] + (a[1] - b[1]) * t2, b[2] + (a[2] - b[2]) * t2];
      zb = NEAR;
    }
    var pa = project(a), pb = project(b);
    if (!pa || !pb) return null;
    return [pa, pb];
  }

  function beginFrame() {
    focal = (H / 2) / Math.tan(cam.fov / 2);
    queue.length = 0;
  }

  function shade(rgb, n) {
    var d = dot(n, LIGHT);
    var i = 0.35 + 0.65 * Math.max(0, d);
    return 'rgb(' + Math.round(rgb[0] * i) + ',' + Math.round(rgb[1] * i) + ',' + Math.round(rgb[2] * i) + ')';
  }

  function addPoly(pts, rgb, edge) {
    var proj = [], depth = 0;
    for (var i = 0; i < pts.length; i++) {
      var p = project(pts[i]);
      if (!p) return;
      proj.push(p);
      depth += p.z;
    }
    var n = norm(cross(sub(pts[1], pts[0]), sub(pts[2], pts[0])));
    queue.push({ d: depth / pts.length, proj: proj, rgb: rgb, edge: edge || null, n: n });
  }

  /* Painter's algorithm: draw farthest first. Returns polygon count. */
  function flush() {
    queue.sort(function (a, b) { return b.d - a.d; });
    for (var i = 0; i < queue.length; i++) {
      var q = queue[i];
      ctx.beginPath();
      ctx.moveTo(q.proj[0].x, q.proj[0].y);
      for (var j = 1; j < q.proj.length; j++) ctx.lineTo(q.proj[j].x, q.proj[j].y);
      ctx.closePath();
      ctx.fillStyle = shade(q.rgb, q.n);
      ctx.fill();
      if (q.edge) {
        ctx.strokeStyle = q.edge;
        ctx.lineWidth = 1.2;
        ctx.stroke();
      }
    }
    var count = queue.length;
    queue.length = 0;
    return count;
  }

  return {
    setContext: setContext,
    setSize: setSize,
    updateCamera: updateCamera,
    beginFrame: beginFrame,
    addPoly: addPoly,
    flush: flush,
    project: project,
    projectSeg: projectSeg,
    cam: cam
  };
})();