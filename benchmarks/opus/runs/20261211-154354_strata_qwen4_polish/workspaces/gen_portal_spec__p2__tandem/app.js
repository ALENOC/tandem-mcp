/* app.js - state, clock, controls, render loop. All motion derives from scaled dt. */
(function () {
  'use strict';

  var E = window.Engine3D;
  var S = window.Scene;

  var canvas = document.getElementById('c');
  var ctx = canvas.getContext('2d');

  var app = {
    paused: false,
    orbit: true,
    speed: 1,
    time: 0,
    gridOffset: 0,
    camAngle: 0,
    ringAngle1: 0,
    ringAngle2: 0,
    boxFaces: S.boxFaces,
    crystalTris: S.crystalTris,
    crystals: S.build().crystals,
    stars: S.build().stars,
    particles: S.build().particles
  };

  // build scene geometry once (crystals/stars/particles above are rebuilt below)
  var scene = S.build();
  app.crystals = scene.crystals;
  app.stars = scene.stars;
  app.particles = scene.particles;
  var boxFaces = scene.boxFaces;

  window.app = app;

  // ---------- DOM refs ----------
  var fpsEl = document.getElementById('fps');
  var polysEl = document.getElementById('polys');
  var partsEl = document.getElementById('parts');
  var pauseBtn = document.getElementById('pauseBtn');
  var orbitBtn = document.getElementById('orbitBtn');
  var resetBtn = document.getElementById('resetBtn');
  var speedInput = document.getElementById('speed');
  var speedVal = document.getElementById('speedVal');

  partsEl.textContent = 'PARTS: ' + app.particles.length;

  function syncLabels() {
    pauseBtn.textContent = app.paused ? 'Play' : 'Pause';
    orbitBtn.textContent = app.orbit ? 'Orbit ON' : 'Orbit OFF';
    speedVal.textContent = app.speed.toFixed(1);
  }

  pauseBtn.addEventListener('click', function () {
    app.paused = !app.paused;
    syncLabels();
  });

  orbitBtn.addEventListener('click', function () {
    app.orbit = !app.orbit;
    syncLabels();
  });

  speedInput.addEventListener('input', function () {
    app.speed = parseFloat(speedInput.value);
    syncLabels();
  });

  resetBtn.addEventListener('click', function () {
    app.paused = false;
    app.orbit = true;
    app.speed = 1;
    speedInput.value = '1.0';
    app.time = 0;
    app.gridOffset = 0;
    app.camAngle = 0;
    app.ringAngle1 = 0;
    app.ringAngle2 = 0;
    S.resetParticles(app.particles);
    S.updateCrystals(app.crystals, app.time);
    syncLabels();
  });

  syncLabels();

  // ---------- resize ----------
  function resize() {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
  }
  window.addEventListener('resize', resize);
  resize();

  // ---------- background: dark radial-gradient space ----------
  function drawBackground(w, h) {
    var g = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h) * 0.75);
    g.addColorStop(0, '#120a2a');
    g.addColorStop(1, '#02010a');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
  }

  // ---------- render ----------
  var CAM_DIST = 15;
  var CAM_HEIGHT = 5.5;
  var TARGET = { x: 0, y: 2.6, z: 0 };

  function render() {
    var w = canvas.width, h = canvas.height;
    drawBackground(w, h);

    var eye = {
      x: Math.sin(app.camAngle) * CAM_DIST,
      y: CAM_HEIGHT,
      z: Math.cos(app.camAngle) * CAM_DIST
    };
    var cam = E.makeCamera(eye, TARGET, 60, w / h, 0.1, 200);
    var vp = E.viewProj(cam);

    S.drawStars(ctx, app.stars, cam, vp, w, h, app.time);
    S.drawGrid(ctx, app.gridOffset, cam, vp, w, h);

    var polys = 0;
    polys += E.drawPolys(ctx, boxFaces, cam, vp, w, h);
    polys += E.drawPolys(ctx, S.crystalFaces(app.crystals), cam, vp, w, h);

    S.drawPortal(ctx, cam, vp, w, h, app.ringAngle1, app.ringAngle2);
    S.drawParticles(ctx, app.particles, cam, vp, w, h);

    polysEl.textContent = 'POLYS: ' + polys;
  }

  // ---------- main loop ----------
  var last = performance.now();
  var fpsAccum = 0;
  var fpsCount = 0;
  var fpsTimer = 0;

  function frame(now) {
    var rawDt = (now - last) / 1000;
    last = now;
    var dt = Math.min(rawDt, 0.05); // clamp dt to 0.05s

    if (!app.paused) {
      var sdt = dt * app.speed; // scaled dt drives every motion
      app.time += sdt;
      app.ringAngle1 += 1.1 * sdt;
      app.ringAngle2 -= 0.8 * sdt;
      if (app.orbit) {
        app.camAngle += 0.22 * sdt;
        app.gridOffset += 1.6 * sdt;
      }
      S.updateCrystals(app.crystals, app.time);
      S.updateParticles(app.particles, sdt);
    }

    render();

    // fps readout
    fpsAccum += rawDt;
    fpsCount++;
    fpsTimer += rawDt;
    if (fpsTimer >= 0.5) {
      fpsEl.textContent = 'FPS: ' + Math.round(fpsCount / fpsAccum);
      fpsAccum = 0;
      fpsCount = 0;
      fpsTimer = 0;
    }

    requestAnimationFrame(frame);
  }

  S.updateCrystals(app.crystals, app.time);
  requestAnimationFrame(frame);
})();