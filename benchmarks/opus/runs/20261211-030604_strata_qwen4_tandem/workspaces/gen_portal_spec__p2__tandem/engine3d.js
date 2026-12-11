// engine3d.js - tiny software 3D renderer: vec3 math, rotations, perspective
// projection, camera lookAt, painter's-algorithm depth sort, flat shading.
(function () {
  'use strict';

  var E = {};

  // ---------- vec3 math ----------
  E.v3 = function (x, y, z) { return { x: x, y: y, z: z }; };
  E.v3add = function (a, b) { return { x: a.x + b.x, y: a.y + b.y, z: a.z + b.z }; };
  E.v3sub = function (a, b) { return { x: a.x - b.x, y: a.y - b.y, z: a.z - b.z }; };
  E.v3scale = function (a, s) { return { x: a.x * s, y: a.y * s, z: a.z * s }; };
  E.v3dot = function (a, b) { return a.x * b.x + a.y * b.y + a.z * b.z; };
  E.v3cross = function (a, b) {
    return {
      x: a.y * b.z - a.z * b.y,
      y: a.z * b.x - a.x * b.z,
      z: a.x * b.y - a.y * b.x
    };
  };
  E.v3len = function (a) { return Math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z); };
  E.v3norm = function (a) {
    var l = E.v3len(a) || 1;
    return { x: a.x / l, y: a.y / l, z: a.z / l };
  };

  // ---------- rotations ----------
  E.rotX = function (p, a) {
    var c = Math.cos(a), s = Math.sin(a);
    return { x: p.x, y: p.y * c - p.z * s, z: p.y * s + p.z * c };
  };
  E.rotY = function (p, a) {
    var c = Math.cos(a), s = Math.sin(a);
    return { x: p.x * c + p.z * s, y: p.y, z: -p.x * s + p.z * c };
  };
  E.rotZ = function (p, a) {
    var c = Math.cos(a), s = Math.sin(a);
    return { x: p.x * c - p.y * s, y: p.x * s + p.y * c, z: p.z };
  };

  // ---------- camera lookAt ----------
  // Returns a camera object with world->view transform baked in.
  E.lookAt = function (eye, target, up) {
    var f = E.v3norm(E.v3sub(target, eye));
    var r = E.v3norm(E.v3cross(f, up));
    var u = E.v3cross(r, f);
    return {
      eye: eye,
      fwd: f,
      right: r,
      up: u,
      toView: function (p) {
        var d = E.v3sub(p, eye);
        return {
          x: E.v3dot(d, r),
          y: E.v3dot(d, u),
          z: E.v3dot(d, f)
        };
      }
    };
  };

  // ---------- perspective projection ----------
  // fov in radians; returns {sx, sy, depth, scale} in CSS pixels.
  E.project = function (view, fov, w, h) {
    var f = (h * 0.5) / Math.tan(fov * 0.5);
    if (view.z <= 0.05) return null;
    var s = f / view.z;
    return {
      sx: w * 0.5 + view.x * s,
      sy: h * 0.5 - view.y * s,
      depth: view.z,
      scale: s
    };
  };

  // ---------- polygon list ----------
  // A polygon: { pts: [world vec3...], fill: css color, stroke: css color,
  //             alpha, glow, lw }
  // Sorted back-to-front by average camera-space depth (painter's algorithm).
  E.sortBackToFront = function (polys, cam) {
    for (var i = 0; i < polys.length; i++) {
      var sum = 0;
      for (var j = 0; j < polys[i].pts.length; j++) {
        sum += cam.toView(polys[i].pts[j]).z;
      }
      polys[i]._depth = sum / polys[i].pts.length;
    }
    polys.sort(function (a, b) { return b._depth - a._depth; });
    return polys;
  };

  // ---------- flat shading ----------
  // Lambert term against a light direction, mixed with an ambient floor.
  E.shade = function (baseColor, normal, lightDir, ambient) {
    var d = Math.max(0, E.v3dot(E.v3norm(normal), E.v3norm(lightDir)));
    var k = ambient + (1 - ambient) * d;
    return E.scaleColor(baseColor, k);
  };

  E.scaleColor = function (rgb, k) {
    var r = Math.max(0, Math.min(255, Math.round(rgb[0] * k)));
    var g = Math.max(0, Math.min(255, Math.round(rgb[1] * k)));
    var b = Math.max(0, Math.min(255, Math.round(rgb[2] * k)));
    return 'rgb(' + r + ',' + g + ',' + b + ')';
  };

  // ---------- draw ----------
  // Draws one polygon: flat-shaded fill + neon edge stroke with soft glow.
  E.drawPoly = function (ctx, poly, cam, fov, w, h, lightDir) {
    var proj = [];
    var depthSum = 0;
    for (var i = 0; i < poly.pts.length; i++) {
      var v = cam.toView(poly.pts[i]);
      var p = E.project(v, fov, w, h);
      if (!p) return false; // clipped: skip whole polygon
      proj.push(p);
      depthSum += p.depth;
    }
    var avgDepth = depthSum / proj.length;

    // flat shading: face normal from first three world points
    var n = E.v3norm(E.v3cross(
      E.v3sub(poly.pts[1], poly.pts[0]),
      E.v3sub(poly.pts[2], poly.pts[0])
    ));
    var fill = poly.fill;
    if (typeof fill === 'function') fill = fill(n);
    else if (Array.isArray(fill)) fill = E.shade(fill, n, lightDir, 0.35);

    ctx.save();
    ctx.globalAlpha = poly.alpha != null ? poly.alpha : 1;
    ctx.beginPath();
    ctx.moveTo(proj[0].sx, proj[0].sy);
    for (var j = 1; j < proj.length; j++) ctx.lineTo(proj[j].sx, proj[j].sy);
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
    if (poly.stroke) {
      ctx.strokeStyle = poly.stroke;
      ctx.lineWidth = poly.lw || 1.5;
      if (poly.glow) { ctx.shadowBlur = poly.glow; ctx.shadowColor = poly.stroke; }
      ctx.stroke();
    }
    ctx.restore();
    return { depth: avgDepth };
  };

  window.Engine3D = E;
})();