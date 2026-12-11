/* engine3d.js - self-contained software 3D renderer (no external libs).
 * Provides: vector/matrix math, perspective projection, back-face culling,
 * painter's depth sort, flat shading with neon edge strokes.
 * Exposes global: Engine3D
 */
(function (global) {
  'use strict';

  // ---------- vector math ----------
  function v3(x, y, z) { return { x: x || 0, y: y || 0, z: z || 0 }; }
  function v3add(a, b) { return v3(a.x + b.x, a.y + b.y, a.z + b.z); }
  function v3sub(a, b) { return v3(a.x - b.x, a.y - b.y, a.z - b.z); }
  function v3scale(a, s) { return v3(a.x * s, a.y * s, a.z * s); }
  function v3dot(a, b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
  function v3cross(a, b) {
    return v3(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x);
  }
  function v3len(a) { return Math.sqrt(v3dot(a, a)); }
  function v3norm(a) {
    var l = v3len(a);
    if (l < 1e-9) return v3(0, 0, 0);
    return v3(a.x / l, a.y / l, a.z / l);
  }

  // ---------- mat4 (row-major, 16 numbers) ----------
  function m4identity() {
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  }
  function m4mul(a, b) {
    var o = new Array(16);
    for (var r = 0; r < 4; r++) {
      for (var c = 0; c < 4; c++) {
        var s = 0;
        for (var k = 0; k < 4; k++) s += a[r * 4 + k] * b[k * 4 + c];
        o[r * 4 + c] = s;
      }
    }
    return o;
  }
  // transform a point (returns x,y,z,w)
  function m4xform(m, p) {
    var x = p.x, y = p.y, z = p.z;
    return {
      x: m[0] * x + m[1] * y + m[2] * z + m[3],
      y: m[4] * x + m[5] * y + m[6] * z + m[7],
      z: m[8] * x + m[9] * y + m[10] * z + m[11],
      w: m[12] * x + m[13] * y + m[14] * z + m[15]
    };
  }
  // transform a direction (w = 0)
  function m4xdir(m, p) {
    var x = p.x, y = p.y, z = p.z;
    return v3(
      m[0] * x + m[1] * y + m[2] * z,
      m[4] * x + m[5] * y + m[6] * z,
      m[8] * x + m[9] * y + m[10] * z
    );
  }
  function m4translate(x, y, z) {
    var m = m4identity(); m[3] = x; m[7] = y; m[11] = z; return m;
  }
  function m4scale(x, y, z) {
    var m = m4identity(); m[0] = x; m[5] = y; m[10] = z; return m;
  }
  function m4rotX(a) {
    var c = Math.cos(a), s = Math.sin(a), m = m4identity();
    m[5] = c; m[6] = -s; m[9] = s; m[10] = c; return m;
  }
  function m4rotY(a) {
    var c = Math.cos(a), s = Math.sin(a), m = m4identity();
    m[0] = c; m[2] = s; m[8] = -s; m[10] = c; return m;
  }
  function m4rotZ(a) {
    var c = Math.cos(a), s = Math.sin(a), m = m4identity();
    m[0] = c; m[1] = -s; m[4] = s; m[5] = c; return m;
  }
  function m4perspective(fovY, aspect, near, far) {
    var f = 1 / Math.tan(fovY / 2);
    var m = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    m[0] = f / aspect;
    m[5] = f;
    m[10] = (far + near) / (near - far);
    m[11] = (2 * far * near) / (near - far);
    m[14] = -1;
    return m;
  }
  function m4lookAt(eye, target, up) {
    var z = v3norm(v3sub(eye, target));
    var x = v3norm(v3cross(up, z));
    var y = v3cross(z, x);
    return [
      x.x, x.y, x.z, -v3dot(x, eye),
      y.x, y.y, y.z, -v3dot(y, eye),
      z.x, z.y, z.z, -v3dot(z, eye),
      0, 0, 0, 1
    ];
  }

  // ---------- projection to screen ----------
  function project(clip, width, height) {
    if (clip.w <= 1e-4) return null; // behind / on the camera plane
    var ndcX = clip.x / clip.w;
    var ndcY = clip.y / clip.w;
    return {
      x: (ndcX * 0.5 + 0.5) * width,
      y: (1 - (ndcY * 0.5 + 0.5)) * height,
      depth: clip.w
    };
  }

  // ---------- geometry helpers ----------
  function faceNormal(verts, idx) {
    var a = verts[idx[0]], b = verts[idx[1]], c = verts[idx[2]];
    return v3norm(v3cross(v3sub(b, a), v3sub(c, a)));
  }
  function faceCentroid(verts, idx) {
    var sx = 0, sy = 0, sz = 0;
    for (var i = 0; i < idx.length; i++) {
      sx += verts[idx[i]].x; sy += verts[idx[i]].y; sz += verts[idx[i]].z;
    }
    var n = idx.length;
    return v3(sx / n, sy / n, sz / n);
  }
  // reverse winding so the face normal points away from `center`
  function orientOutward(verts, idx, center) {
    var n = faceNormal(verts, idx);
    var c = faceCentroid(verts, idx);
    if (v3dot(n, v3sub(c, center)) < 0) idx.reverse();
    return idx;
  }

  // ---------- color helpers ----------
  function hexToRgb(hex) {
    var h = hex.replace('#', '');
    return {
      r: parseInt(h.substring(0, 2), 16),
      g: parseInt(h.substring(2, 4), 16),
      b: parseInt(h.substring(4, 6), 16)
    };
  }
  function shade(hex, k) {
    var c = hexToRgb(hex);
    var r = Math.min(255, Math.round(c.r * k));
    var g = Math.min(255, Math.round(c.g * k));
    var b = Math.min(255, Math.round(c.b * k));
    return 'rgb(' + r + ',' + g + ',' + b + ')';
  }

  // light direction for flat shading (world space)
  var LIGHT = v3norm(v3(0.45, 0.85, 0.5));

  // shared counter: every filled primitive drawn this frame (box faces + triangles)
  var lastPolyCount = 0;

  // count additional polygons drawn outside drawMesh (portal disc, rings)
  function countPoly(n) { lastPolyCount += n; }

  // ---------- polygon drawing (flat shade + neon edge) ----------
  // no shadowBlur per face: the neon edge is drawn as a bright stroke only,
  // so a frame full of faces stays cheap (glows come from the few halo sprites)
  function drawFace(ctx, poly, opts) {
    var inten = v3dot(poly.n, LIGHT);
    if (inten < 0.3) inten = 0.3; // raised ambient so pillars stay readable
    if (inten > 1) inten = 1;
    var sp = poly.sp;
    ctx.beginPath();
    ctx.moveTo(sp[0].x, sp[0].y);
    for (var i = 1; i < sp.length; i++) ctx.lineTo(sp[i].x, sp[i].y);
    ctx.closePath();

    var k = inten * (poly.shade !== undefined ? poly.shade : 1);
    ctx.fillStyle = shade(poly.color, k);
    ctx.fill();
    ctx.lineWidth = opts.lineWidth || 1.4;
    ctx.strokeStyle = poly.edge || poly.color;
    ctx.globalAlpha = poly.edge ? 0.6 : 1;
    ctx.stroke();
    ctx.globalAlpha = 1;
  }

  // ---------- mesh renderer ----------
  // mesh = { vertices:[v3], faces:[{idx:[...], color, glow?}] }
  // returns number of polygons actually drawn this frame
  function drawMesh(ctx, mesh, model, viewProj, camPos, width, height, opts) {
    opts = opts || {};
    var baseCount = lastPolyCount;
    var verts = mesh.vertices;
    var n = verts.length;
    var world = new Array(n);
    var clip = new Array(n);
    var scr = new Array(n);
    for (var i = 0; i < n; i++) {
      world[i] = m4xform(model, verts[i]);
      clip[i] = m4xform(viewProj, world[i]);
      scr[i] = project(clip[i], width, height);
    }
    var polys = [];
    var faces = mesh.faces;
    for (var f = 0; f < faces.length; f++) {
      var face = faces[f];
      var idx = face.idx;
      var nrm = faceNormal(world, idx);
      var cen = faceCentroid(world, idx);
      // back-face culling: normal must face the camera
      if (v3dot(nrm, v3sub(camPos, cen)) <= 0) continue;
      var sp = [];
      var ok = true;
      var depth = 0;
      for (var k = 0; k < idx.length; k++) {
        var s = scr[idx[k]];
        if (!s) { ok = false; break; }
        sp.push(s);
        depth += clip[idx[k]].w;
      }
      if (!ok) continue;
      depth /= idx.length;
      polys.push({ sp: sp, n: nrm, color: face.color, glow: face.glow, shade: face.shade, edge: face.edge });
    }
    // painter's algorithm: farthest first
    polys.sort(function (a, b) { return b.depth - a.depth; });
    for (var p = 0; p < polys.length; p++) {
      drawFace(ctx, polys[p], opts);
      lastPolyCount++;
    }
    return lastPolyCount - baseCount;
  }

  // ---------- 3D line (for the grid floor) ----------
  // plain stroke, no shadowBlur: the grid is many lines per frame
  function drawLine3D(ctx, viewProj, width, height, a, b, color, alpha) {
    var ca = m4xform(viewProj, a);
    var cb = m4xform(viewProj, b);
    if (ca.w <= 1e-4 || cb.w <= 1e-4) return false;
    var pa = project(ca, width, height);
    var pb = project(cb, width, height);
    if (!pa || !pb) return false;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pa.x, pa.y);
    ctx.lineTo(pb.x, pb.y);
    ctx.stroke();
    ctx.restore();
    return true;
  }

  // ---------- glowing point (stars / particles) ----------
  // bright core drawn as a plain arc; the soft halo comes from a cached
  // radial-gradient sprite (makeGlowSprite) blitted with drawImage, so no
  // shadowBlur is paid per point
  function drawPoint3D(ctx, viewProj, width, height, p, color, radius, alpha) {
    var c = m4xform(viewProj, p);
    if (c.w <= 1e-4) return false;
    var s = project(c, width, height);
    if (!s) return false;
    if (s.x < -20 || s.y < -20 || s.x > width + 20 || s.y > height + 20) return false;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(s.x, s.y, radius, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
    return true;
  }

  // ---------- cached glow sprite (soft halo, low alpha, blur <= 18) ----------
  // built once per color on an offscreen canvas, then reused via drawImage
  var glowCache = {};
  function makeGlowSprite(color, radius) {
    // quantize the radius so the cache stays bounded even when the caller
    // passes a continuously changing size (e.g. the portal disc)
    radius = Math.max(4, Math.round(radius / 8) * 8);
    var key = color + '|' + radius;
    var spr = glowCache[key];
    if (spr) return spr;
    var pad = 20;
    var size = (radius + pad) * 2;
    var cv = document.createElement('canvas');
    cv.width = size;
    cv.height = size;
    var g2 = cv.getContext('2d');
    var grad = g2.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, radius + pad);
    var rgb = hexToRgb(color);
    grad.addColorStop(0, 'rgba(' + rgb.r + ',' + rgb.g + ',' + rgb.b + ',0.35)');
    grad.addColorStop(0.4, 'rgba(' + rgb.r + ',' + rgb.g + ',' + rgb.b + ',0.12)');
    grad.addColorStop(1, 'rgba(' + rgb.r + ',' + rgb.g + ',' + rgb.b + ',0)');
    g2.fillStyle = grad;
    g2.fillRect(0, 0, size, size);
    spr = { canvas: cv, half: size / 2 };
    glowCache[key] = spr;
    return spr;
  }

  // blit a cached halo sprite centered at (x, y)
  function drawGlow(ctx, color, radius, x, y, alpha) {
    var spr = makeGlowSprite(color, radius);
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.drawImage(spr.canvas, x - spr.half, y - spr.half);
    ctx.restore();
  }

  global.Engine3D = {
    get lastPolyCount() { return lastPolyCount; },
    resetPolyCount: function () { lastPolyCount = 0; },
    countPoly: countPoly,
    v3: v3, v3add: v3add, v3sub: v3sub, v3scale: v3scale,
    v3dot: v3dot, v3cross: v3cross, v3len: v3len, v3norm: v3norm,
    m4identity: m4identity, m4mul: m4mul, m4xform: m4xform, m4xdir: m4xdir,
    m4translate: m4translate, m4scale: m4scale,
    m4rotX: m4rotX, m4rotY: m4rotY, m4rotZ: m4rotZ,
    m4perspective: m4perspective, m4lookAt: m4lookAt,
    project: project,
    faceNormal: faceNormal, faceCentroid: faceCentroid, orientOutward: orientOutward,
    hexToRgb: hexToRgb, shade: shade,
    makeGlowSprite: makeGlowSprite, drawGlow: drawGlow,
    drawMesh: drawMesh, drawLine3D: drawLine3D, drawPoint3D: drawPoint3D
  };
})(window);