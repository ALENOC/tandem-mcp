// app.js - state, UI wiring, and the requestAnimationFrame render loop.
(function () {
  'use strict';

  var E = window.Engine3D;
  var S = window.Scene;

  var canvas = document.getElementById('c');
  var ctx = canvas.getContext('2d');

  var W = 0, H = 0, DPR = 1;

  function resize() {
    DPR = window.devicePixelRatio || 1;
    W = window.innerWidth;
    H = window.innerHeight;
    canvas.width = Math.round(W * DPR);
    canvas.height = Math.round(H * DPR);
    canvas.style.width = W + 'px';
    canvas.style.height = H + 'px';
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  }
  window.addEventListener('resize', resize);
  resize();

  // ---------- app state (constraint 29) ----------
  var app = {
    paused: false,
    orbit: true,
    speed: 1,
    time: 0,
    camAngle: 0.6,
    gridOffset: 0,
    polys: 0,
    stars: S.makeStars(180),
    particles: S.makeParticles(110)
  };
  window.app = app;

  // ---------- UI ----------
  var pauseBtn = document.getElementById('pause');
  var orbitBtn = document.getElementById('orbit');
  var resetBtn = document.getElementById('reset');
  var speedInput = document.getElementById('speed');
  var speedVal = document.getElementById('speedVal');
  var fpsEl = document.getElementById('fps');
  var polysEl = document.getElementById('polys');
  var partsEl = document.getElementById('parts');

  partsEl.textContent = 'PARTS: ' + app.particles.length;

  pauseBtn.addEventListener('click', function () {
    app.paused = !app.paused;
    pauseBtn.textContent = app.paused ? 'Play' : 'Pause';
  });

  orbitBtn.addEventListener('click', function () {
    app.orbit = !app.orbit;
    orbitBtn.textContent = app.orbit ? 'Orbit ON' : 'Orbit OFF';
  });

  resetBtn.addEventListener('click', function () {
    app.paused = false;
    app.orbit = true;
    app.speed = 1;
    speedInput.value = '1.0';
    speedVal.textContent = '1.0x';
    pauseBtn.textContent = 'Pause';
    orbitBtn.textContent = 'Orbit ON';
  });

  speedInput.addEventListener('input', function () {
    app.speed = parseFloat(speedInput.value);
    speedVal.textContent = app.speed.toFixed(1) + 'x';
  });

  // ---------- background (constraint 5): gradient built once, reused every frame ----------
  var bgGrad = null, bgW = 0, bgH = 0;
  function drawBackground() {
    if (!bgGrad || bgW !== W || bgH !== H) {
      bgGrad = ctx.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, Math.max(W, H) * 0.7);
      bgGrad.addColorStop(0, '#1a0b3a');
      bgGrad.addColorStop(1, '#03020a');
      bgW = W; bgH = H;
    }
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, W, H);
  }

  // ---------- render ----------
  var FOV = Math.PI / 3;
  var LIGHT = E.v3(0.5, 1, 0.6);
  var fpsSmooth = 60;

  function render() {
    drawBackground();
    S.drawStars(ctx, app.stars, app.time, W, H);

    // camera orbits the portal around the vertical axis (constraint 12)
    var R = 11, camH = 4.5;
    var eye = E.v3(
      Math.cos(app.camAngle) * R,
      camH,
      Math.sin(app.camAngle) * R
    );
    var cam = E.lookAt(eye, E.v3(0, 2.4, 0), E.v3(0, 1, 0));

    S.drawGrid(ctx, cam, app.gridOffset, W, H, FOV);

    var polys = S.buildPolys(app.time);
    E.sortBackToFront(polys, cam);
    var drawn = 0;
    for (var i = 0; i < polys.length; i++) {
      if (E.drawPoly(ctx, polys[i], cam, FOV, W, H, LIGHT)) drawn++;
    }
    app.polys = drawn;

    S.drawParticles(ctx, app.particles, cam, W, H, FOV);

    polysEl.textContent = 'POLYS: ' + app.polys;
    fpsEl.textContent = 'FPS: ' + Math.round(fpsSmooth);
  }

  // ---------- main loop (constraints 24, 25, 26, 30, 31) ----------
  var last = performance.now();

  function frame(now) {
    var dt = (now - last) / 1000;
    last = now;
    if (dt > 0.1) dt = 0.1;
    if (dt > 0) fpsSmooth = fpsSmooth * 0.9 + (1 / dt) * 0.1;

    if (!app.paused) {
      var sdt = dt * app.speed;
      app.time += sdt;
      if (app.orbit) {
        app.camAngle += sdt * 0.35;
        app.gridOffset += sdt * 1.2;
      }
      S.updateParticles(app.particles, sdt);
    }

    render(); // keeps rendering while paused so the canvas stays drawn
    requestAnimationFrame(frame);
  }

  requestAnimationFrame(frame);
})();