// engine3d.js - tiny software 3D renderer on Canvas 2D.
// vec3/mat4 helpers, perspective projection, lookAt camera,
// back-face + near-plane culling, painter's-algorithm flat shading.
(function () {
  'use strict';

  // ---------- vec3 helpers ----------
  function v3(x, y, z) { return { x: x, y: y, z: z }; }
  function v3sub(a, b) { return v3(a.x - b.x, a.y - b.y, a.z - b.z); }
  function v3add(a, b) { return v3(a.x + b.x, a.y + b.y, a.z + b.z); }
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

  // ---------- mat4 helpers (column-major, like WebGL) ----------
  function m4ident() {
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  }
  function m4mul(a, b) {
    var out = new Array(16);
    for (var c = 0; c < 4; c++) {
      for (var r = 0; r < 4; r++) {
        var s = 0;
        for (var k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k];
        out[c * 4 + r] = s;
      }
    }
    return out;
  }
  function m4transformPoint(m, p) {
    var x = p.x, y = p.y, z = p.z;
    return v3(
      m[0] * x + m[4] * y + m[8] * z + m[12],
      m[1] * x + m[5] * y + m[9] * z + m[13],
      m[2] * x + m[6] * y + m[10] * z + m[14]
    );
  }
  function m4transformDir(m, p) {
    var x = p.x, y = p.y, z = p.z;
    return v3(
      m[0] * x + m[4] * y + m[8] * z,
      m[1] * x + m[5] * y + m[9] * z,
      m[2] * x + m[6] * y + m[10] * z
    );
  }
  // rotation around Y
  function m4rotY(a) {
    var c = Math.cos(a), s = Math.sin(a);
    return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1];
  }
  // rotation around X
  function m4rotX(a) {
    var c = Math.cos(a), s = Math.sin(a);
    return [1, 0, 0, 0, 0, c, -s, 0, 0, s, c, 0, 0, 0, 0, 1];
  }
  // rotation around Z
  function m4rotZ(a) {
    var c = Math.cos(a), s = Math.sin(a);
    return [c, -s, 0, 0, s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  }
  function m4translate(x, y, z) {
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1];
  }

  // ---------- camera lookAt (view matrix) ----------
  function lookAt(eye, target, up) {
    var f = v3norm(v3sub(target, eye));
    var s = v3norm(v3cross(f, up));
    var u = v3cross(s, f);
    return [
      s.x, s.y, s.z, 0,
      u.x, u.y, u.z, 0,
      -f.x, -f.y, -f.z, 0,
      -v3dot(s, eye), -v3dot(u, eye), v3dot(f, eye), 1
    ];
  }

  // ---------- perspective projection ----------
  function perspective(fovY, aspect, near, far) {
    var f = 1 / Math.tan(fovY / 2);
    var nf = 1 / (near - far);
    return [
      f / aspect, 0, 0, 0,
      0, f, 0, 0,
      0, 0, (far + near) * nf, -1,
      0, 0, 2 * far * near * nf, 0
    ];
  }

  // ---------- renderer ----------
  function Renderer(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.width = 1;
    this.height = 1;
    this.dpr = 1;
    this.polyCount = 0;
    this.resize();
  }

  Renderer.prototype.resize = function () {
    this.dpr = window.devicePixelRatio || 1;
    this.width = window.innerWidth;
    this.height = window.innerHeight;
    this.canvas.width = Math.round(this.width * this.dpr);
    this.canvas.height = Math.round(this.height * this.dpr);
    this.canvas.style.width = this.width + 'px';
    this.canvas.style.height = this.height + 'px';
    this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
  };

  // Build view-projection matrix.
  Renderer.prototype.setCamera = function (eye, target, up, fovY) {
    var view = lookAt(eye, target, up || v3(0, 1, 0));
    var proj = perspective(fovY, this.width / this.height, 0.1, 200);
    this.vp = m4mul(proj, view);
    this.eye = eye;
  };

  // Project a world point to screen space. Returns {x, y, depth} or null if behind near plane.
  Renderer.prototype.project = function (p) {
    var m = this.vp;
    var x = p.x, y = p.y, z = p.z;
    var cx = m[0] * x + m[4] * y + m[8] * z + m[12];
    var cy = m[1] * x + m[5] * y + m[9] * z + m[13];
    var cz = m[2] * x + m[6] * y + m[10] * z + m[14];
    var cw = m[3] * x + m[7] * y + m[11] * z + m[15];
    if (cw <= 0.05) return null; // near-plane cull
    return {
      x: (cx / cw * 0.5 + 0.5) * this.width,
      y: (0.5 - cy / cw * 0.5) * this.height,
      depth: cz / cw
    };
  };

  // Draw one polygon: verts = array of world points, color = {r,g,b} base,
  // normal = world-space face normal (used for back-face cull + shading).
  // opts: { alpha, glow, stroke }
  Renderer.prototype.drawPoly = function (verts, color, normal, opts) {
    opts = opts || {};
    var alpha = opts.alpha === undefined ? 1 : opts.alpha;
    var glow = opts.glow || 0;
    var stroke = opts.stroke || null;

    // back-face culling: skip faces pointing away from the camera
    if (normal) {
      var center = v3(0, 0, 0);
      for (var i = 0; i < verts.length; i++) center = v3add(center, verts[i]);
      center = v3scale(center, 1 / verts.length);
      var toCam = v3sub(this.eye, center);
      if (v3dot(normal, toCam) <= 0) return false;
    }

    var pts = [];
    var depth = 0;
    for (var j = 0; j < verts.length; j++) {
      var pr = this.project(verts[j]);
      if (!pr) return false; // near-plane cull
      pts.push(pr);
      depth += pr.depth;
    }
    depth /= pts.length;

    // flat shading: lambert against a fixed light direction
    var shade = 1;
    if (normal) {
      var light = v3norm(v3(0.4, 0.8, 0.5));
      var d = Math.abs(v3dot(normal, light));
      shade = 0.45 + 0.55 * d;
    }

    var ctx = this.ctx;
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (var k = 1; k < pts.length; k++) ctx.lineTo(pts[k].x, pts[k].y);
    ctx.closePath();

    if (glow > 0) {
      ctx.shadowBlur = Math.min(glow, 14);
      ctx.shadowColor = 'rgba(' + color.r + ',' + color.g + ',' + color.b + ',0.8)';
    } else {
      ctx.shadowBlur = 0;
    }

    ctx.fillStyle = 'rgba(' +
      Math.round(color.r * shade) + ',' +
      Math.round(color.g * shade) + ',' +
      Math.round(color.b * shade) + ',' + alpha + ')';
    ctx.fill();
    if (stroke) {
      ctx.strokeStyle = stroke;
      ctx.lineWidth = 1;
      ctx.stroke();
    }
    ctx.shadowBlur = 0;
    this.polyCount++;
    return { depth: depth, pts: pts };
  };

  // Painter's algorithm: collect {depth, draw} items, sort far-to-near, draw.
  Renderer.prototype.renderSorted = function (items) {
    items.sort(function (a, b) { return b.depth - a.depth; });
    for (var i = 0; i < items.length; i++) items[i].draw();
  };

  // Draw a glowing point sprite (small radial gradient + bright core).
  Renderer.prototype.drawGlowPoint = function (p, color, radius, coreAlpha) {
    if (!p) return;
    var ctx = this.ctx;
    var r = Math.max(radius, 1);
    var g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, r);
    g.addColorStop(0, 'rgba(' + color.r + ',' + color.g + ',' + color.b + ',' + (coreAlpha || 0.9) + ')');
    g.addColorStop(0.35, 'rgba(' + color.r + ',' + color.g + ',' + color.b + ',0.35)');
    g.addColorStop(1, 'rgba(' + color.r + ',' + color.g + ',' + color.b + ',0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
    ctx.fill();
  };

  window.Engine3D = {
    v3: v3, v3sub: v3sub, v3add: v3add, v3scale: v3scale,
    v3dot: v3dot, v3cross: v3cross, v3len: v3len, v3norm: v3norm,
    m4ident: m4ident, m4mul: m4mul, m4rotX: m4rotX, m4rotY: m4rotY, m4rotZ: m4rotZ,
    m4translate: m4translate, m4transformPoint: m4transformPoint, m4transformDir: m4transformDir,
    lookAt: lookAt, perspective: perspective,
    Renderer: Renderer
  };
})();