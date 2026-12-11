// Declarative UI acceptance test for tandem:ui_test. Runs a JSON scenario against a page in headless Chromium.
// Usage: node _ui_test.mjs <wsDir> <chromePath> <specJson>
// Prints one JSON line: {status: passed|failed|not_evaluated, steps: [...], errors: [...]}
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawn } from 'node:child_process';

const MIME = {
  '.html': 'text/html; charset=utf-8', '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.svg': 'image/svg+xml', '.png': 'image/png',
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const HUNG_MSG = (s) => `page unresponsive: script blocked the main thread for ${s} s`;

// Chromium runs in its own process group so that a renderer stuck in a loop dies with it.
async function killChrome(chrome) {
  try { process.kill(-chrome.pid, 'SIGKILL'); } catch (_) { try { chrome.kill('SIGKILL'); } catch (_2) {} }
  if (chrome.exitCode === null && chrome.signalCode === null) {
    await new Promise((r) => { chrome.once('exit', r); setTimeout(r, 2000); });
  }
}

function serveDir(dir) {
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      let clean = (req.url || '/').split('?')[0].split('#')[0];
      try { clean = decodeURIComponent(clean); } catch (_) { clean = '\0'; }
      const rel = clean.replace(/^\/+/, '') || 'index.html';
      const root = path.resolve(dir);
      const full = path.resolve(root, rel);
      if (rel.includes('\0') || !(full === root || full.startsWith(root + path.sep)) || !fs.existsSync(full) || fs.statSync(full).isDirectory()) {
        res.writeHead(404); res.end(); return;
      }
      res.writeHead(200, { 'Content-Type': MIME[path.extname(full).toLowerCase()] || 'application/octet-stream' });
      fs.createReadStream(full).pipe(res);
    });
    srv.listen(0, '127.0.0.1', () => resolve(srv));
  });
}

// Key name to what a real keyboard reports: key, code, windowsVirtualKeyCode and the text a printable key types.
const NAMED_KEYS = {
  space: [' ', 'Space', 32, ' '], enter: ['Enter', 'Enter', 13, '\r'], return: ['Enter', 'Enter', 13, '\r'],
  escape: ['Escape', 'Escape', 27], esc: ['Escape', 'Escape', 27], tab: ['Tab', 'Tab', 9],
  backspace: ['Backspace', 'Backspace', 8], delete: ['Delete', 'Delete', 46],
  arrowleft: ['ArrowLeft', 'ArrowLeft', 37], arrowup: ['ArrowUp', 'ArrowUp', 38],
  arrowright: ['ArrowRight', 'ArrowRight', 39], arrowdown: ['ArrowDown', 'ArrowDown', 40],
  left: ['ArrowLeft', 'ArrowLeft', 37], up: ['ArrowUp', 'ArrowUp', 38], right: ['ArrowRight', 'ArrowRight', 39],
  down: ['ArrowDown', 'ArrowDown', 40], home: ['Home', 'Home', 36], end: ['End', 'End', 35],
  pageup: ['PageUp', 'PageUp', 33], pagedown: ['PageDown', 'PageDown', 34],
  shift: ['Shift', 'ShiftLeft', 16], control: ['Control', 'ControlLeft', 17], ctrl: ['Control', 'ControlLeft', 17],
  alt: ['Alt', 'AltLeft', 18],
};
const PUNCT = { ',': ['Comma', 188], '.': ['Period', 190], '/': ['Slash', 191], ';': ['Semicolon', 186], "'": ['Quote', 222],
  '-': ['Minus', 189], '=': ['Equal', 187], '[': ['BracketLeft', 219], ']': ['BracketRight', 221], '\\': ['Backslash', 220],
  '`': ['Backquote', 192] };
function keyParams(name, codeOverride) {
  const raw = String(name);
  let key, code, vk, text = '';
  const named = raw === ' ' ? NAMED_KEYS.space : (raw.length > 1 ? NAMED_KEYS[raw.toLowerCase()] : null);
  const letter = /^(?:Key)?([A-Za-z])$/.exec(raw);
  const digit = /^(?:Digit)?([0-9])$/.exec(raw);
  if (named) {
    [key, code, vk, text = ''] = named;
  } else if (letter) {
    key = raw.length === 1 ? raw : letter[1].toLowerCase();
    code = `Key${letter[1].toUpperCase()}`; vk = letter[1].toUpperCase().charCodeAt(0); text = key;
  } else if (digit) {
    key = digit[1]; code = `Digit${digit[1]}`; vk = 48 + Number(digit[1]); text = key;
  } else if (raw.length === 1) {
    key = raw; text = raw; [code = '', vk = raw.toUpperCase().charCodeAt(0)] = PUNCT[raw] || [];
  } else {
    key = raw; code = raw; vk = 0;
  }
  return { key, code: codeOverride || code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk, text };
}

function hexToRgb(hex) {
  const h = String(hex).replace('#', '');
  const full = h.length === 3 ? h.split('').map((c) => c + c).join('') : h;
  const n = parseInt(full, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

async function run(wsDir, chromePath, spec) {
  const entry = String(spec.entry || 'index.html').replace(/^\/+/, '');
  if (!fs.existsSync(path.join(wsDir, entry))) {
    return { status: 'failed', steps: [], errors: [`missing entry point ${entry}`] };
  }
  if (!chromePath || !fs.existsSync(chromePath)) {
    return { status: 'not_evaluated', reason: `Chromium binary not found (${chromePath || 'unset'})` };
  }
  const [W, H] = Array.isArray(spec.viewport) ? spec.viewport : [1280, 800];
  const srv = await serveDir(wsDir);
  const baseUrl = `http://127.0.0.1:${srv.address().port}/`;
  const userDir = fs.mkdtempSync(path.join(os.tmpdir(), 'tandem-ui-'));
  const chrome = spawn(chromePath, [
    '--headless=new', '--no-sandbox', '--disable-gpu', `--window-size=${W},${H}`,
    '--remote-debugging-port=0', `--user-data-dir=${userDir}`, 'about:blank',
  ], { stdio: ['ignore', 'ignore', 'pipe'], detached: true });
  const errors = [];
  const steps = [];
  try {
    const wsUrl = await new Promise((resolve, reject) => {
      const t = setTimeout(() => reject(new Error('DevTools startup timeout')), 30000);
      let b = '';
      chrome.stderr.on('data', (c) => {
        b += c;
        const m = b.match(/DevTools listening on (ws:\/\/\S+)/);
        if (m) { clearTimeout(t); resolve(m[1]); }
      });
      chrome.on('exit', (code) => { clearTimeout(t); reject(new Error(`Chromium exited (${code})`)); });
    });
    const targets = await (await fetch(`http://127.0.0.1:${new URL(wsUrl).port}/json`)).json();
    const ws = new WebSocket(targets.find((t) => t.type === 'page').webSocketDebuggerUrl);
    await new Promise((r, rej) => { ws.onopen = r; ws.onerror = rej; });
    // Every CDP call is bounded: a page stuck in a loop never answers, and that is a result, not a missing check.
    const CALL_MS = 10000;
    let hung = 0;
    let seq = 1;
    const raw = (method, params, ms) => new Promise((res, rej) => {
      const id = seq++;
      const h = (ev) => {
        const d = JSON.parse(ev.data);
        if (d.id === id) {
          clearTimeout(timer);
          ws.removeEventListener('message', h);
          if (d.error) rej(new Error(d.error.message));
          else res(d.result);
        }
      };
      const timer = setTimeout(() => {
        ws.removeEventListener('message', h);
        rej(Object.assign(new Error(`${method} timed out after ${ms / 1000} s`), { timeout: true }));
      }, ms);
      ws.addEventListener('message', h);
      ws.send(JSON.stringify({ id, method, params }));
    });
    const hungError = () => Object.assign(new Error(HUNG_MSG(hung)), { hung: true });
    const call = async (method, params = {}, ms = CALL_MS) => {
      if (hung) throw hungError();
      let watch;
      try {
        if (ms <= CALL_MS) return await raw(method, params, ms);
        // A long call (a js step awaiting a promise): ping while it runs, so a busy loop is still flagged within seconds.
        const dead = new Promise((_, rej) => {
          watch = setInterval(async () => {
            try {
              await raw('Runtime.evaluate', { expression: '1' }, 3000);
            } catch (e) {
              if (e.timeout) { hung = Math.round(CALL_MS / 1000) + 3; rej(hungError()); }
            }
          }, 5000);
        });
        return await Promise.race([raw(method, params, ms), dead]);
      } catch (err) {
        if (err.hung) throw err;
        if (err.timeout) {
          try {
            await raw('Runtime.evaluate', { expression: '1' }, 3000);
          } catch (err2) {
            if (err2.timeout) { hung = Math.round(ms / 1000) + 3; throw hungError(); }
          }
        }
        throw err;
      } finally {
        if (watch) clearInterval(watch);
      }
    };
    // Failed loads of the page's own files: a missing script or stylesheet is as broken as a thrown error.
    const reqUrls = new Map();
    const ownPath = (u) => (typeof u === 'string' && u.startsWith(baseUrl) ? u.slice(baseUrl.length - 1) : '');
    const reqTypes = new Map();
    const COUNTED = new Set(['Document', 'Script', 'Stylesheet', 'Image', 'Font', 'Media']);
    const addResourceError = (p, why) => {
      if (!p || /^\/favicon\.ico(?:[?#]|$)/.test(p)) return;
      const msg = `${p.slice(0, 120)} ${why}`;
      if (!errors.includes(msg)) errors.push(msg);
    };

    ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.method === 'Runtime.exceptionThrown') {
        const d = msg.params?.exceptionDetails;
        errors.push(String(d?.exception?.description || d?.text || 'exception').split('\n')[0].slice(0, 200));
      } else if (msg.method === 'Runtime.consoleAPICalled' && msg.params?.type === 'error') {
        errors.push('console.error: ' + (msg.params.args || []).map((a) => a.value ?? a.description ?? '').join(' ').slice(0, 200));
      } else if (msg.method === 'Network.requestWillBeSent') {
        reqUrls.set(msg.params.requestId, msg.params.request?.url || '');
        reqTypes.set(msg.params.requestId, msg.params.type);
      } else if (msg.method === 'Network.loadingFailed') {
        if (!msg.params.canceled && COUNTED.has(msg.params.type || reqTypes.get(msg.params.requestId))) addResourceError(ownPath(reqUrls.get(msg.params.requestId)), `failed to load: ${msg.params.errorText || 'error'}`);
      } else if (msg.method === 'Network.responseReceived') {
        const st = msg.params.response?.status;
        if (st >= 400 && COUNTED.has(msg.params.type)) addResourceError(ownPath(msg.params.response.url), `returned HTTP ${st}`);
      }
    });
    const JS_STEP_MS = 60000;
    const evaluate = async (expression, ms = CALL_MS) => {
      const r = await call('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }, ms);
      if (r.exceptionDetails) throw new Error(String(r.exceptionDetails.exception?.description || r.exceptionDetails.text).split('\n')[0]);
      return r.result?.value;
    };
    await call('Page.enable');
    await call('Runtime.enable');
    await call('Network.enable');
    await call('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: 1, mobile: false });
    await call('Page.navigate', { url: baseUrl + entry });
    await sleep(Number(spec.wait_ms ?? 1000));

    // Element lookup: CSS selector, or "text:<regex>" for a visible control by its label.
    const findExpr = (target) => `(() => {
      const t = ${JSON.stringify(String(target))};
      if (t.startsWith('text:')) {
        const re = new RegExp(t.slice(5), 'i');
        const all = Array.from(document.querySelectorAll('button, [role="button"], input, a, label, select'));
        return all.find((el) => {
          const r = el.getBoundingClientRect();
          const txt = (el.innerText || el.textContent || el.value || el.getAttribute('aria-label') || '').trim();
          return r.width > 0 && r.height > 0 && re.test(txt);
        }) || null;
      }
      return document.querySelector(t);
    })()`;
    const frameHash = async () => evaluate(`(() => {
      const c = document.querySelector('canvas');
      if (!c || !c.width || !c.height) return null;
      const tmp = document.createElement('canvas'); tmp.width = 160; tmp.height = 100;
      const ctx = tmp.getContext('2d'); ctx.drawImage(c, 0, 0, 160, 100);
      const d = ctx.getImageData(0, 0, 160, 100).data; let h = 0;
      for (let i = 0; i < d.length; i += 4) h = (h * 33 + d[i] + d[i + 1] * 3 + d[i + 2] * 7) >>> 0;
      return h;
    })()`);
    const screenshotHash = async () => {
      const shot = await call('Page.captureScreenshot', { format: 'png' });
      let h = 0;
      for (let i = 0; i < shot.data.length; i += 7) h = (h * 33 + shot.data.charCodeAt(i)) >>> 0;
      return h;
    };
    // Region as [x0,y0,x1,y1]: fractions 0-1, or pixels of the emulated W x H view. Returns fractions or null (no region).
    const normRegion = (region) => {
      if (region === undefined || region === null) return null;
      const bad = () => new Error(`region must be [x0,y0,x1,y1] as fractions 0-1 or pixels of the ${W}x${H} view`);
      if (!Array.isArray(region) || region.length !== 4) throw bad();
      if (!region.every((v) => (typeof v === 'number' || (typeof v === 'string' && v.trim() !== '')) && Number.isFinite(Number(v)))) throw bad();
      let [x0, y0, x1, y1] = region.map(Number);
      if (![x0, y0, x1, y1].every((v) => v >= 0 && v <= 1)) { x0 /= W; x1 /= W; y0 /= H; y1 /= H; }
      const cl = (v) => Math.min(1, Math.max(0, v));
      [x0, y0, x1, y1] = [cl(x0), cl(y0), cl(x1), cl(y1)];
      if (x0 > x1) [x0, x1] = [x1, x0];
      if (y0 > y1) [y0, y1] = [y1, y0];
      if (!(x1 > x0) || !(y1 > y0)) throw bad();
      return [x0, y0, x1, y1];
    };
    // A click point [x, y]: fractions 0-1 or pixels of the view, kept inside it.
    const clickPoint = (point) => {
      const bad = () => new Error(`click point must be [x, y] as fractions 0-1 or pixels of the ${W}x${H} view`);
      if (!Array.isArray(point) || point.length !== 2 || !point.every((v) => typeof v === 'number' && Number.isFinite(v) && v >= 0)) throw bad();
      let [x, y] = point;
      if (x <= 1 && y <= 1) { x *= W; y *= H; }
      return [Math.round(Math.min(W - 1, x)), Math.round(Math.min(H - 1, y))];
    };
    // What the user sees, downsampled to 160 px wide RGB, optionally cut to a region.
    const grab = async (rawRegion) => {
      const region = normRegion(rawRegion);
      const shot = await call('Page.captureScreenshot', { format: 'png' });
      const [x0, y0, x1, y1] = region || [0, 0, 1, 1];
      return evaluate(`new Promise((resolve) => {
        const img = new Image();
        img.onload = () => {
          const w = 160, h = Math.max(1, Math.round(160 * img.height / img.width));
          const c = document.createElement('canvas'); c.width = w; c.height = h;
          const ctx = c.getContext('2d'); ctx.drawImage(img, 0, 0, w, h);
          const sx = Math.min(w - 1, Math.floor(${x0} * w)), sy = Math.min(h - 1, Math.floor(${y0} * h));
          const sw = Math.min(w - sx, Math.max(1, Math.floor((${x1} - ${x0}) * w))), sh = Math.min(h - sy, Math.max(1, Math.floor((${y1} - ${y0}) * h)));
          const d = ctx.getImageData(sx, sy, sw, sh).data; const out = [];
          for (let i = 0; i < d.length; i += 4) out.push(d[i], d[i + 1], d[i + 2]);
          resolve(out);
        };
        img.src = 'data:image/png;base64,${shot.data}';
      })`);
    };
    const diffShare = (a, b, tol) => {
      if (!a || !b || a.length !== b.length) return 1;
      let diff = 0;
      for (let i = 0; i < a.length; i += 3) {
        if (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > tol) diff++;
      }
      return diff / (a.length / 3);
    };
    const motion = async (rawRegion) => {
      const region = normRegion(rawRegion);
      if (region) {
        const a = await grab(region); await sleep(400);
        const b = await grab(region); await sleep(400);
        const c = await grab(region);
        return diffShare(a, b, 12) > 0.002 || diffShare(b, c, 12) > 0.002;
      }
      const useCanvas = (await frameHash()) !== null;
      const sample = useCanvas ? frameHash : screenshotHash;
      const a = await sample(); await sleep(400);
      const b = await sample(); await sleep(400);
      const c = await sample();
      return a !== b || b !== c;
    };
    const snapshots = {};
    // Fraction of pixels close to a color, measured on what the user sees (a screenshot).
    const colorFraction = async (hex, tol, rawRegion) => {
      const region = normRegion(rawRegion);
      const shot = await call('Page.captureScreenshot', { format: 'png' });
      const [r0, g0, b0] = hexToRgb(hex);
      const [x0, y0, x1, y1] = region || [0, 0, 1, 1];
      return evaluate(`new Promise((resolve) => {
        const img = new Image();
        img.onload = () => {
          const w = 200, h = Math.max(1, Math.round(200 * img.height / img.width));
          const c = document.createElement('canvas'); c.width = w; c.height = h;
          const ctx = c.getContext('2d'); ctx.drawImage(img, 0, 0, w, h);
          const sx = Math.min(w - 1, Math.floor(${x0} * w)), sy = Math.min(h - 1, Math.floor(${y0} * h));
          const sw = Math.min(w - sx, Math.max(1, Math.floor((${x1} - ${x0}) * w))), sh = Math.min(h - sy, Math.max(1, Math.floor((${y1} - ${y0}) * h)));
          const d = ctx.getImageData(sx, sy, sw, sh).data; let hit = 0, n = 0;
          for (let i = 0; i < d.length; i += 4) {
            n++;
            const dr = d[i] - ${r0}, dg = d[i + 1] - ${g0}, db = d[i + 2] - ${b0};
            if (Math.sqrt(dr * dr + dg * dg + db * db) <= ${Number(tol)}) hit++;
          }
          resolve(n ? hit / n : 0);
        };
        img.src = 'data:image/png;base64,${shot.data}';
      })`);
    };

    for (const [i, step] of (spec.steps || []).entries()) {
      const rec = { i: i + 1, step, ok: false, detail: '' };
      try {
        if ('wait' in step) {
          await sleep(Number(step.wait)); rec.ok = true;
        } else if ('click' in step && Array.isArray(step.click)) {
          // a point of the view, e.g. on a canvas: real mouse events, so pointer and mouse listeners fire
          const [x, y] = clickPoint(step.click);
          await call('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
          await call('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1 });
          await call('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1 });
          const hit = await evaluate(`(() => { const el = document.elementFromPoint(${x}, ${y});
            return el ? el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') : 'nothing'; })()`);
          rec.ok = true; rec.detail = `clicked at ${x},${y} on ${hit}`;
          await sleep(Number(step.after_ms ?? 50));
        } else if ('click' in step) {
          const found = await evaluate(`(() => { const el = ${findExpr(step.click)}; if (!el) return false; el.click(); return true; })()`);
          rec.ok = found === true; rec.detail = rec.ok ? 'clicked' : `no element for ${step.click}`;
          await sleep(Number(step.after_ms ?? 50));
        } else if ('input' in step) {
          const found = await evaluate(`(() => { const el = ${findExpr(step.input)}; if (!el) return false;
            el.value = ${JSON.stringify(String(step.value))};
            el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true }));
            return true; })()`);
          rec.ok = found === true; rec.detail = rec.ok ? `set ${step.value}` : `no element for ${step.input}`;
          await sleep(Number(step.after_ms ?? 50));
        } else if ('key' in step) {
          const { text, ...kp } = keyParams(step.key, step.code);
          await call('Input.dispatchKeyEvent', text ? { type: 'keyDown', ...kp, text, unmodifiedText: text } : { type: 'rawKeyDown', ...kp });
          await call('Input.dispatchKeyEvent', { type: 'keyUp', ...kp });
          rec.ok = true; await sleep(Number(step.after_ms ?? 50));
        } else if ('snapshot' in step) {
          snapshots[String(step.snapshot)] = await grab(step.region); rec.ok = true; rec.detail = `saved ${step.snapshot}`;
        } else if ('differs' in step) {
          const base = snapshots[String(step.differs)];
          if (!base) {
            rec.detail = `no snapshot named ${step.differs}`;
          } else {
            const share = diffShare(base, await grab(step.region), Number(step.tol ?? 30));
            const min = Number(step.min ?? 0.01);
            const max = step.max === undefined ? 1 : Number(step.max);
            rec.ok = share >= min && share <= max;
            rec.detail = `${(share * 100).toFixed(1)}% of pixels differ from ${step.differs}` +
              ` (min ${(min * 100).toFixed(1)}%${step.max === undefined ? '' : `, max ${(max * 100).toFixed(1)}%`})`;
          }
        } else if ('expect' in step) {
          const moving = await motion(step.region);
          const want = step.expect === 'moving';
          rec.ok = moving === want; rec.detail = `view is ${moving ? 'moving' : 'static'}, expected ${step.expect}`;
        } else if ('exists' in step) {
          rec.ok = await evaluate(`(() => !!(${findExpr(step.exists)}))()`); rec.detail = rec.ok ? 'found' : `no element for ${step.exists}`;
        } else if ('text' in step) {
          const txt = await evaluate(`(() => { const el = ${findExpr(step.text)}; return el ? (el.innerText || el.textContent || el.value || '').trim() : null; })()`);
          rec.ok = txt !== null && new RegExp(step.match ?? '.', 'i').test(txt);
          rec.detail = txt === null ? `no element for ${step.text}` : `text ${JSON.stringify(txt.slice(0, 80))} vs /${step.match}/`;
        } else if ('js' in step) {
          const v = await evaluate(String(step.js), JS_STEP_MS);
          rec.ok = Boolean(v); rec.detail = `${step.label || step.js} -> ${JSON.stringify(v)}`.slice(0, 200);
        } else if ('color' in step) {
          const frac = await colorFraction(step.color, step.tol ?? 48, step.region);
          const okMin = step.min === undefined || frac >= Number(step.min);
          const okMax = step.max === undefined || frac <= Number(step.max);
          rec.ok = okMin && okMax;
          rec.detail = `${(frac * 100).toFixed(1)}% of pixels near ${step.color}` +
            (step.min !== undefined ? ` (min ${step.min * 100}%)` : '') + (step.max !== undefined ? ` (max ${step.max * 100}%)` : '');
        } else {
          rec.detail = `unknown step ${JSON.stringify(step)}`;
        }
      } catch (err) {
        rec.detail = `error: ${String(err?.message || err).slice(0, 200)}`;
        if (err?.hung) { errors.push(err.message); steps.push(rec); break; }
      }
      steps.push(rec);
    }
    ws.close();
    const allowErrors = spec.allow_errors === true;
    const passed = steps.every((s) => s.ok) && (allowErrors || errors.length === 0);
    return { status: passed ? 'passed' : 'failed', steps, errors };
  } catch (err) {
    if (err?.hung) return { status: 'failed', steps, errors: [...errors, err.message] };
    return { status: 'not_evaluated', reason: String(err?.message || err) };
  } finally {
    await killChrome(chrome);
    srv.close();
    fs.rmSync(userDir, { recursive: true, force: true, maxRetries: 3, retryDelay: 100 });
  }
}

const [, , wsDir, chromePath, specJson] = process.argv;
let spec;
try {
  spec = JSON.parse(specJson || '');
} catch (err) {
  console.log(JSON.stringify({ status: 'failed', steps: [], errors: [`invalid ui_test JSON: ${err.message}`] }));
  process.exit(1);
}
const out = await run(path.resolve(wsDir), chromePath || '', spec);
console.log(JSON.stringify(out));
process.exit(out.status === 'passed' ? 0 : out.status === 'not_evaluated' ? 2 : 1);
