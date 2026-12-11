'use strict';
/* App: canvas setup, HUD wiring, animation loop, live state on window.app. */
(function () {
  var canvas = document.getElementById('c');
  var ctx = canvas.getContext('2d');
  Engine3D.setContext(ctx);
  var W = 0, H = 0, DPR = 1;

  var state = {
    paused: false,
    orbit: true,
    speed: 1,
    time: 0,
    camAngle: 0,
    gridOffset: 0,
    polyCount: 0
  };

  var app = {
    paused: false,
    orbit: true,
    speed: 1,
    time: 0,
    camAngle: 0,
    gridOffset: 0,
    boxFaces: Scene.BOX_FACE_COUNT,
    crystalTris: Scene.CRYSTAL_TRIS,
    starCount: Scene.STAR_COUNT,
    particleCount: Scene.PARTICLE_COUNT,
    polyCount: 0
  };
  window.app = app;

  var fpsEl = document.getElementById('fps');
  var polysEl = document.getElementById('polys');
  var partsEl = document.getElementById('parts');
  var btnPause = document.getElementById('btnPause');
  var btnOrbit = document.getElementById('btnOrbit');
  var btnReset = document.getElementById('btnReset');
  var speedEl = document.getElementById('speed');
  var speedLabel = document.getElementById('speedLabel');

  partsEl.textContent = 'PARTS: ' + Scene.PARTICLE_COUNT;

  function resize() {
    DPR = window.devicePixelRatio || 1;
    W = window.innerWidth;
    H = window.innerHeight;
    canvas.width = Math.round(W * DPR);
    canvas.height = Math.round(H * DPR);
    canvas.style.width = W + 'px';
    canvas.style.height = H + 'px';
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    Engine3D.setSize(W, H);
  }
  window.addEventListener('resize', resize);

  function syncLabels() {
    btnPause.textContent = state.paused ? 'Play' : 'Pause';
    btnOrbit.textContent = state.orbit ? 'Orbit ON' : 'Orbit OFF';
    speedLabel.textContent = state.speed.toFixed(1) + 'x';
  }

  btnPause.addEventListener('click', function () {
    state.paused = !state.paused;
    syncLabels();
  });

  btnOrbit.addEventListener('click', function () {
    state.orbit = !state.orbit;
    syncLabels();
  });

  btnReset.addEventListener('click', function () {
    state.paused = false;
    state.orbit = true;
    state.speed = 1;
    state.time = 0;
    state.camAngle = 0;
    state.gridOffset = 0;
    speedEl.value = '1.0';
    Scene.reset();
    syncLabels();
  });

  speedEl.addEventListener('input', function () {
    state.speed = Number(speedEl.value);
    app.speed = state.speed;
    syncLabels();
  });

  var last = performance.now();
  var fpsAccum = 0, fpsFrames = 0, fpsShown = 0;

  function frame(now) {
    var dt = (now - last) / 1000;
    last = now;
    if (dt > 0.05) dt = 0.05;

    if (!state.paused) {
      var sdt = dt * state.speed;
      state.time += sdt;
      if (state.orbit) {
        state.camAngle += sdt * 0.35;
        state.gridOffset += sdt * 0.8;
      }
      Scene.updateParticles(sdt);
    }

    /* camera orbits the portal center at constant radius */
    var radius = 9;
    var eye = [
      Math.sin(state.camAngle) * radius,
      3.6,
      Math.cos(state.camAngle) * radius
    ];
    Engine3D.updateCamera(eye, [0, 2.05, 0]);

    /* draw */
    Scene.drawBackground(ctx, W, H);
    Scene.drawStars(ctx, W, H, state.time);
    Scene.drawGrid(ctx, state.gridOffset);

    Engine3D.beginFrame();
    Scene.drawStructure();
    Scene.drawCrystals(state.time);
    var polys = Engine3D.flush();
    app.polyCount = polys;

    Scene.drawPortalCore(ctx, state.time, W, H);
    Scene.drawParticles(ctx);

    /* HUD */
    fpsAccum += dt;
    fpsFrames++;
    if (fpsAccum >= 0.5) {
      fpsShown = Math.round(fpsFrames / fpsAccum);
      fpsAccum = 0;
      fpsFrames = 0;
      fpsEl.textContent = 'FPS: ' + fpsShown;
    }
    polysEl.textContent = 'POLYS: ' + polys;

    /* keep window.app in sync */
    app.paused = state.paused;
    app.orbit = state.orbit;
    app.speed = state.speed;
    app.time = state.time;
    app.camAngle = state.camAngle;
    app.gridOffset = state.gridOffset;
    app.polyCount = polys;

    requestAnimationFrame(frame);
  }

  resize();
  Scene.reset();
  syncLabels();
  requestAnimationFrame(frame);
})();