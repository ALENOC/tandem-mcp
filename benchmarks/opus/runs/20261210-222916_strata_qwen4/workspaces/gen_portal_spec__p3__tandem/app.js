// app.js - main loop, simulation clock, camera orbit, HUD wiring.
(function () {
  'use strict';
  var E = window.Engine3D;
  var v3 = E.v3;

  var canvas = document.getElementById('c');
  var renderer = new E.Renderer(canvas);
  var scene = window.Scene.create();

  // ---------- live state exposed on window.app ----------
  var app = {
    paused: false,
    orbit: true,
    speed: 1.0,
    simTime: 0,
    camAngle: 0,
    gridOffset: 0,
    ring1Angle: 0,
    ring2Angle: 0,
    starCount: scene.starCount,        // 180
    particleCount: scene.particleCount, // 110
    boxFaceCount: scene.boxFaceCount,   // 36
    crystalTriCount: scene.crystalTriCount, // 48
    fps: 0,
    polys: 0
  };
  window.app = app;

  // ---------- HUD elements ----------
  var pauseBtn = document.getElementById('pauseBtn');
  var orbitBtn = document.getElementById('orbitBtn');
  var resetBtn = document.getElementById('resetBtn');
  var speedSlider = document.getElementById('speed');
  var speedVal = document.getElementById('speedVal');
  var fpsEl = document.getElementById('fps');
  var polysEl = document.getElementById('polys');
  var partsEl = document.getElementById('parts');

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
    app.speed = 1.0;
    app.camAngle = 0;
    app.gridOffset = 0;
    app.simTime = 0;
    app.ring1Angle = 0;
    app.ring2Angle = 0;
    speedSlider.value = '1.0';
    speedVal.textContent = '1.0x';
    pauseBtn.textContent = 'Pause';
    orbitBtn.textContent = 'Orbit ON';
    scene.initParticles();
  });
  speedSlider.addEventListener('input', function () {
    app.speed = parseFloat(speedSlider.value);
    speedVal.textContent = app.speed.toFixed(1) + 'x';
  });

  window.addEventListener('resize', function () {
    renderer.resize();
  });

  // ---------- background: dark radial gradient ----------
  function drawBackground() {
    var ctx = renderer.ctx;
    var w = renderer.width, h = renderer.height;
    var g = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h) * 0.75);
    g.addColorStop(0, '#1a0b2e');
    g.addColorStop(1, '#05030a');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
  }

  // ---------- camera ----------
  var CAM_RADIUS = 9.5;
  var CAM_ELEVATION = 0.32; // slight elevation above the portal center
  function updateCamera() {
    var target = scene.portalCenter;
    var eye = v3(
      target.x + Math.cos(app.camAngle) * CAM_RADIUS,
      target.y + CAM_RADIUS * Math.sin(CAM_ELEVATION),
      target.z + Math.sin(app.camAngle) * CAM_RADIUS
    );
    renderer.setCamera(eye, target, v3(0, 1, 0), 0.9);
  }

  // ---------- HUD stats, updated about twice a second ----------
  var statTimer = 0;
  function updateStats(dt) {
    statTimer += dt;
    if (statTimer >= 0.5) {
      statTimer = 0;
      fpsEl.textContent = String(Math.round(app.fps));
      polysEl.textContent = String(app.polys);
      partsEl.textContent = String(app.particleCount);
    }
  }

  // ---------- main loop ----------
  var lastTime = performance.now();
  function frame(now) {
    var dt = (now - lastTime) / 1000;
    lastTime = now;
    if (dt > 0.1) dt = 0.1;
    if (dt > 0) {
      var inst = 1 / dt;
      app.fps = app.fps === 0 ? inst : app.fps * 0.9 + inst * 0.1;
    }

    // single simulation clock: advance only when not paused
    if (!app.paused) {
      var d = dt * app.speed;
      app.simTime += d;
      if (app.orbit) {
        app.camAngle += d * 0.25;
        app.gridOffset += d * 1.2;
      }
      app.ring1Angle += d * 0.9;   // ring1 increases
      app.ring2Angle -= d * 0.7;   // ring2 decreases
      scene.updateParticles(d);
    }

    // rendering continues every frame, even when paused
    renderer.polyCount = 0;
    drawBackground();
    updateCamera();
    scene.render(renderer, app);
    app.polys = renderer.polyCount;
    updateStats(dt);

    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();