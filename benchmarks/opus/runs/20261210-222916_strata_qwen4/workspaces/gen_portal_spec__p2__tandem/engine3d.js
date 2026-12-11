// engine3d.js - tiny software 3D renderer on Canvas 2D. No GPU APIs, no libraries.
(function () {
  "use strict";

  // ---------- vec3 math ----------
  function v3(x, y, z) { return { x: x, y: y, z: z }; }
  function v3add(a, b) { return v3(a.x + b.x, a.y + b.y, a.z + b.z); }
  function v3sub(a, b) { return v3(a.x - b.x, a.y - b.y, a.z - b.z); }
  function v3scale(a, s) { return v3(a.x * s, a.y * s, a.z * s); }
  function v3dot(a, b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
  function v3cross(a, b) {
    return v3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x);
  }
  function v3len(a) { return Math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z); }
  function v3norm(a) {
    var l = v3len(a) || 1;
    return v3(a.x / l, a.y / l, a.z / l);
  }

  // ---------- rotation (rotate point around origin) ----------
  function rotX(p, a) {
    var c = Math.cos(a), s = Math.sin(a);
    return v3(p.x, p.y * c - p.z * s, p.y * s + p.z * c);
  }
  function rotY(p, a) {
    var c = Math.cos(a), s = Math.sin(a);
    return v3(p.x * c + p.z * s, p.y, -p.x * s + p.z * c);
  }
  function rotZ(p, a) {
    var c = Math.cos(a), s = Math.sin(a);
    return v3(p.x * c - p.y * s, p.x * s + p.y * c, p.z);
  }

  // ---------- camera ----------
  function makeCamera(eye, target, fovDeg) {
    var f = v3norm(v3sub(target, eye));
    var up = v3(0, 1, 0);
    var r = v3norm(v3cross(f, up));
    var u = v3cross(r, f);
    return { eye: eye, f: f, r: r, u: u, fov: fovDeg * Math.PI / 180 };
  }

  function toView(cam, p) {
    var d = v3sub(p, cam.eye);
    return v3(v3dot(d, cam.r), v3dot(d, cam.u), v3dot(d, cam.f));
  }

  // perspective projection: view space -> screen pixels
  function project(cam, vp, w, h) {
    if (vp.z <= 0.05) return null;
    var fpx = (h * 0.5) / Math.tan(cam.fov * 0.5);
    return {
      x: w * 0.5 + (vp.x / vp.z) * fpx,
      y: h * 0.5 - (vp.y / vp.z) * fpx,
      z: vp.z
    };
  }

  // ---------- polygon pipeline ----------
  // poly: { pts: [v3...], color: {r,g,b}, glow: colorString|null, alpha }
  // Returns sorted (back to front) list of drawable items.
  function renderScene(ctx, cam, polys, w, h) {
    var items = [];
    var lightDir = v3norm(v3(-0.4, 0.8, 0.5));
    for (var i = 0; i < polys.length; i++) {
      var poly = polys[i];
      var vpts = [];
      var spts = [];
      var zsum = 0;
      var ok = true;
      for (var j = 0; j < poly.pts.length; j++) {
        var vp = toView(cam, poly.pts[j]);
        var sp = project(cam, vp, w, h);
        if (!sp) { ok = false; break; }
        vpts.push(vp);
        spts.push(sp);
        zsum += vp.z;
      }
      if (!ok) continue;
      // face normal for flat shading
      var n = v3norm(v3cross(v3sub(vpts[1], vpts[0]), v3sub(vpts[2], vpts[0])));
      var shade = 0.35 + 0.65 * Math.max(0, v3dot(n, lightDir));
      items.push({
        spts: spts,
        depth: zsum / vpts.length,
        color: poly.color,
        shade: shade,
        glow: poly.glow || null,
        alpha: poly.alpha == null ? 1 : poly.alpha
      });
    }
    // painter's algorithm: far first, near last
    items.sort(function (a, b) { return b.depth - a.depth; });

    for (var k = 0; k < items.length; k++) {
      var it = items[k];
      ctx.globalAlpha = it.alpha;
      ctx.beginPath();
      ctx.moveTo(it.spts[0].x, it.spts[0].y);
      for (var m = 1; m < it.spts.length; m++) ctx.lineTo(it.spts[m].x, it.spts[m].y);
      ctx.closePath();
      var c = it.color;
      ctx.fillStyle = "rgb(" + Math.round(c.r * it.shade) + "," + Math.round(c.g * it.shade) + "," + Math.round(c.b * it.shade) + ")";
      if (it.glow) {
        ctx.shadowColor = it.glow;
        ctx.shadowBlur = 14;
      } else {
        ctx.shadowBlur = 0;
      }
      ctx.fill();
      if (it.glow) {
        ctx.shadowBlur = 0;
        ctx.strokeStyle = it.glow;
        ctx.lineWidth = 1.2;
        ctx.stroke();
      }
    }
    ctx.globalAlpha = 1;
    ctx.shadowBlur = 0;
    return items.length;
  }

  // ---------- helpers for scene ----------
  // axis-aligned box -> 6 quads (each 4 corners CCW from outside)
  function boxFaces(cx, cy, cz, sx, sy, sz, color, glow) {
    var x0 = cx - sx / 2, x1 = cx + sx / 2;
    var y0 = cy - sy / 2, y1 = cy + sy / 2;
    var z0 = cz - sz / 2, z1 = cz + sz / 2;
    var p = function (x, y, z) { return v3(x, y, z); };
    return [
      { pts: [p(x0, y0, z1), p(x1, y0, z1), p(x1, y1, z1), p(x0, y1, z1)], color: color, glow: glow }, // front
      { pts: [p(x1, y0, z0), p(x0, y0, z0), p(x0, y1, z0), p(x1, y1, z0)], color: color, glow: glow }, // back
      { pts: [p(x0, y0, z0), p(x0, y0, z1), p(x0, y1, z1), p(x0, y1, z0)], color: color, glow: glow }, // left
      { pts: [p(x1, y0, z1), p(x1, y0, z0), p(x1, y1, z0), p(x1, y1, z1)], color: color, glow: glow }, // right
      { pts: [p(x0, y1, z1), p(x1, y1, z1), p(x1, y1, z0), p(x0, y1, z0)], color: color, glow: glow }, // top
      { pts: [p(x0, y0, z0), p(x1, y0, z0), p(x1, y0, z1), p(x0, y0, z1)], color: color, glow: glow }  // bottom
    ];
  }

  // octahedron -> 8 triangles, rotated by (rx, ry, rz) around its center
  function octaTris(cx, cy, cz, r, rx, ry, rz, color, glow) {
    var top = v3(0, r, 0), bot = v3(0, -r, 0);
    var eq = [v3(r, 0, 0), v3(0, 0, r), v3(-r, 0, 0), v3(0, 0, -r)];
    var tris = [];
    function rot(p) {
      var q = rotX(p, rx);
      q = rotY(q, ry);
      q = rotZ(q, rz);
      return v3(cx + q.x, cy + q.y, cz + q.z);
    }
    var rt = rot(top), rb = rot(bot);
    var re = [];
    for (var i = 0; i < 4; i++) re.push(rot(eq[i]));
    for (var k = 0; k < 4; k++) {
      var a = re[k], b = re[(k + 1) % 4];
      tris.push({ pts: [rt, a, b], color: color, glow: glow });
      tris.push({ pts: [rb, b, a], color: color, glow: glow });
    }
    return tris;
  }

  window.Engine3D = {
    v3: v3, v3add: v3add, v3sub: v3sub, v3scale: v3scale,
    v3dot: v3dot, v3cross: v3cross, v3len: v3len, v3norm: v3norm,
    rotX: rotX, rotY: rotY, rotZ: rotZ,
    makeCamera: makeCamera, project: project, renderScene: renderScene,
    boxFaces: boxFaces, octaTris: octaTris
  };
})();