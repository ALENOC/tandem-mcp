// app.js - main loop, HUD wiring, and the single simulation clock (app.time).
(function () {
  "use strict";

  var E = window.Engine3D;
  var S = window.Scene;

  var canvas = document.getElementById("c");
  var ctx = canvas.getContext("2d");

  var INITIAL_TIME = 0;
  var INITIAL_CAM_ANGLE = 0.6;

  var app = {
    paused: false,
    orbit: true,
    speed: 1,
    time: INITIAL_TIME,
    camAngle: INITIAL_CAM_ANGLE,
    gridOffset: 0,
    ringAngle: 0,
    starCount: S.STAR_COUNT,
    particleCount: S.PARTICLE_COUNT,
    boxFaceCount: S.BOX_FACE_COUNT,
    crystalTriCount: S.CRYSTAL_TRI_COUNT
  };
  window.app = app;

  // ---------- canvas sizing (devicePixelRatio aware) ----------
  var W = 0, H = 0, DPR = 1;
  function resize() {
    DPR = window.devicePixelRatio || 1;
    W = window.innerWidth;
    H = window.innerHeight;
    canvas.width = Math.round(W * DPR);
    canvas.height = Math.round(H * DPR);
    canvas.style.width = "100vw";
    canvas.style.height = "100vh";
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  }
  window.addEventListener("resize", resize);
  resize();

  // ---------- HUD ----------
  var btnPause = document.getElementById("btnPause");
  var btnOrbit = document.getElementById("btnOrbit");
  var btnReset = document.getElementById("btnReset");
  var speedInput = document.getElementById("speed");
  var speedVal = document.getElementById("speedVal");
  var fpsEl = document.getElementById("fps");
  var polysEl = document.getElementById("polys");
  var partsEl = document.getElementById("parts");
  partsEl.textContent = String(app.particleCount);

  btnPause.addEventListener("click", function () {
    app.paused = !app.paused;
    btnPause.textContent = app.paused ? "Play" : "Pause";
  });

  btnOrbit.addEventListener("click", function () {
    app.orbit = !app.orbit;
    btnOrbit.textContent = app.orbit ? "Orbit ON" : "Orbit OFF";
  });

  btnReset.addEventListener("click", function () {
    app.paused = false;
    app.orbit = true;
    app.speed = 1;
    app.time = INITIAL_TIME;
    app.camAngle = INITIAL_CAM_ANGLE;
    app.gridOffset = 0;
    app.ringAngle = 0;
    speedInput.value = "1.0";
    speedVal.textContent = "1.0";
    btnPause.textContent = "Pause";
    btnOrbit.textContent = "Orbit ON";
  });

  speedInput.addEventListener("input", function () {
    app.speed = Number(speedInput.value);
    speedVal.textContent = String(app.speed);
  });

  // ---------- main loop ----------
  var lastTs = null;
  var fpsAccum = 0, fpsFrames = 0, fpsTimer = 0;

  function frame(ts) {
    if (lastTs === null) lastTs = ts;
    var dt = Math.min(0.1, (ts - lastTs) / 1000);
    lastTs = ts;

    // one simulation clock: advances only when not paused, scaled by speed
    if (!app.paused) {
      var sdt = dt * app.speed;
      app.time += sdt;
      app.ringAngle += sdt * 1.2;
      if (app.orbit) {
        app.camAngle += sdt * 0.25;
        app.gridOffset += sdt * 1.0;
      }
    }

    // camera orbits at fixed radius and slight elevation, looking at portal center
    var radius = 11;
    var eye = E.v3(
      Math.cos(app.camAngle) * radius,
      5.5,
      Math.sin(app.camAngle) * radius
    );
    var cam = E.makeCamera(eye, S.PORTAL_CENTER, 55);

    // draw
    S.drawBackground(ctx, W, H);
    S.drawStars(ctx, W, H, app.time);
    S.drawGrid(ctx, cam, W, H, app.gridOffset);

    var polys = S.boxPolys.concat(S.crystalPolys(app.time));
    var drawn = E.renderScene(ctx, cam, polys, W, H);

    S.drawPortal(ctx, cam, W, H, app.time, app.ringAngle);
    S.drawParticles(ctx, cam, W, H, app.time);

    // HUD stats
    fpsAccum += dt;
    fpsFrames++;
    fpsTimer += dt;
    if (fpsTimer >= 0.5) {
      fpsEl.textContent = String(Math.round(fpsFrames / fpsAccum));
      polysEl.textContent = String(drawn);
      fpsAccum = 0;
      fpsFrames = 0;
      fpsTimer = 0;
    }

    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();