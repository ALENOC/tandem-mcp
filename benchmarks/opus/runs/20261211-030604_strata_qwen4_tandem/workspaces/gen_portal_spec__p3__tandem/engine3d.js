// engine3d.js - hand-written software 3D renderer on Canvas 2D (no WebGL, no libs)
(function () {
  'use strict';

  // ---------- vec3 math ----------
  function v3(x, y, z) { return { x: x, y: y, z: z }; }
  function v3add(a, b) { return v3(a.x + b.x, a.y + b.y, a.z + b.z); }
  function v3sub(a, b) { return v3(a.x - b.x, a.y - b.y, a.z - b.z); }
  function v3scale(a, s) { return v3(a.x * s, a.y * s, a.z * s); }
  function v3dot(a, b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
  function v3cross(a, b) {
    return v3(
      a.y * b.z - a.z * b.y,
      a.z * b.x - a.x * b.z,
      a.x * b.y - a.y * b.x
    );
  }
  function v3len(a) { return Math.sqrt(v3dot(a, a)); }
  function v3norm(a) {
    var l = v3len(a);
    if (l < 1e-9) return v3(0, 0, 0);
    return v3(a.x / l, a.y / l, a.z / l);
  }

  // ---------- camera lookAt ----------
  // Returns a camera object with eye position and a view transform.
  function makeCamera(eye, target, up) {
    var f = v3norm(v3sub(target, eye));       // forward
    var r = v3norm(v3cross(f, up));           // right
    var u = v3cross(r, f);                    // true up
    return { eye: eye, target: target, f: f, r: r, u: u };
  }

  // Transform a world point into camera space (x right, y up, z forward).
  function toView(cam, p) {
    var d = v3sub(p, cam.eye);
    return v3(v3dot(d, cam.r), v3dot(d, cam.u), v3dot(d, cam.f));
  }

  // ---------- perspective projection ----------
  // Camera space z is forward distance. Returns screen coords + depth.
  function project(cam, view, fovScale, w, h) {
    if (view.z <= 0.05) return null; // behind or too close to camera
    var k = fovScale / view.z;
    return {
      x: w * 0.5 + view.x * k,
      y: h * 0.5 - view.y * k,
      z: view.z
    };
  }

  // ---------- polygon pipeline ----------
  // A polygon: { pts: [v3...], fill: cssColor, edge: cssColor|null, glow: cssColor|null }
  // Renderer collects polygons, sorts by depth (painter's algorithm), draws them.

  function createRenderer(ctx) {
    var polys = [];

    function clear() { polys.length = 0; }

    function addPoly(ptsWorld, fill, edge, glow) {
      polys.push({ pts: ptsWorld, fill: fill, edge: edge, glow: glow });
    }

    // Draw everything: project, depth sort (far first), flat shade, neon edges.
    function render(cam, fovScale, w, h, lightDir) {
      var items = [];
      for (var i = 0; i < polys.length; i++) {
        var p = polys[i];
        var views = [];
        var scr = [];
        var ok = true;
        var depth = 0;
        for (var j = 0; j < p.pts.length; j++) {
          var vw = toView(cam, p.pts[j]);
          var sp = project(cam, vw, fovScale, w, h);
          if (!sp) { ok = false; break; }
          views.push(vw);
          scr.push(sp);
          depth += vw.z;
        }
        if (!ok) continue;
        depth /= p.pts.length;
        items.push({ poly: p, scr: scr, depth: depth, views: views });
      }

      // Painter's algorithm: sort far to near.
      items.sort(function (a, b) { return b.depth - a.depth; });

      var count = 0;
      for (var k = 0; k < items.length; k++) {
        var it = items[k];
        var poly = it.poly;

        // Flat shading: face normal from first three world points.
        var shade = 1.0;
        if (poly.pts.length >= 3) {
          var n = v3norm(v3cross(v3sub(poly.pts[1], poly.pts[0]), v3sub(poly.pts[2], poly.pts[0])));
          var lam = Math.abs(v3dot(n, lightDir));
          shade = 0.45 + 0.55 * lam;
        }

        ctx.beginPath();
        ctx.moveTo(it.scr[0].x, it.scr[0].y);
        for (var m = 1; m < it.scr.length; m++) ctx.lineTo(it.scr[m].x, it.scr[m].y);
        ctx.closePath();

        if (poly.fill) {
          ctx.fillStyle = shadeColor(poly.fill, shade);
          ctx.fill();
        }
        if (poly.edge) {
          ctx.strokeStyle = poly.edge;
          ctx.lineWidth = 1.2;
          ctx.stroke();
        }
        count++;
      }

      // Additive neon glow pass: redraw edges with 'lighter' compositing.
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      for (var g = 0; g < items.length; g++) {
        var it2 = items[g];
        var poly2 = it2.poly;
        if (!poly2.glow) continue;
        ctx.beginPath();
        ctx.moveTo(it2.scr[0].x, it2.scr[0].y);
        for (var m2 = 1; m2 < it2.scr.length; m2++) ctx.lineTo(it2.scr[m2].x, it2.scr[m2].y);
        ctx.closePath();
        ctx.strokeStyle = poly2.glow;
        ctx.lineWidth = 5;
        ctx.globalAlpha = 0.10; // soft outer glow, low alpha
        ctx.stroke();
        ctx.lineWidth = 1.5;
        ctx.globalAlpha = 0.35; // low glow alpha
        ctx.stroke();
      }
      ctx.restore();

      return count;
    }

    return { clear: clear, addPoly: addPoly, render: render };
  }

  // Multiply an rgb() or #rrggbb color's brightness by factor.
  function shadeColor(color, factor) {
    if (color.charAt(0) === '#') {
      var hex = color.slice(1);
      if (hex.length === 3) {
        hex = hex[0] + hex[0] + hex[1] + hex[1] + hex[2] + hex[2];
      }
      var r = parseInt(hex.slice(0, 2), 16);
      var g = parseInt(hex.slice(2, 4), 16);
      var b = parseInt(hex.slice(4, 6), 16);
      r = Math.min(255, Math.round(r * factor));
      g = Math.min(255, Math.round(g * factor));
      b = Math.min(255, Math.round(b * factor));
      return 'rgb(' + r + ',' + g + ',' + b + ')';
    }
    return color;
  }

  window.Engine3D = {
    v3: v3,
    v3add: v3add,
    v3sub: v3sub,
    v3scale: v3scale,
    v3dot: v3dot,
    v3cross: v3cross,
    v3len: v3len,
    v3norm: v3norm,
    makeCamera: makeCamera,
    toView: toView,
    project: project,
    createRenderer: createRenderer
  };
})();