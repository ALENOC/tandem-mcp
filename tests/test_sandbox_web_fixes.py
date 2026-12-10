"""Offline tests for the sandbox command checks, secret masking, and the web probe / ui_test robustness fixes."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

scratch = Path(tempfile.mkdtemp(prefix='tandem_swf_'))
os.environ['TMPDIR'] = str(scratch)
tempfile.tempdir = str(scratch)

from tandem_mcp import sandbox, ui_test, visual_review, web_check, engine, store  # noqa: E402
from tandem_mcp.sandbox import Workspace, SandboxError, denied, redact_secrets  # noqa: E402

os.environ['TANDEM_HOME'] = str(scratch / 'data')
checks = 0


def ok(cond, msg):
    global checks
    assert cond, msg
    checks += 1


def refused(fn):
    try:
        fn()
    except SandboxError:
        return True
    return False


# 4. command word behind operators, keywords, quotes and $IFS
for cmd in ['kill>/dev/null 1', '{ kill 1', 'then kill 1', 'ssh$IFS-V host', 'ssh${IFS}-V host', '! kill 1', 'do kill 1',
            'else pkill x', '(kill 1', 'time kill 1', 'FOO=1 kill 1', 'k""ill 1', "'ki'll 1", 'k\\ill 1', '/bin/kill 1',
            'if kill 1', 'FOO=1 then kill 1', 'env FOO=1 kill 1', 'kill</dev/null 1', '2>/dev/null kill 1']:
    ok(denied(cmd), f'denied: {cmd!r}')
for cmd in ['pytest -k kill', 'grep ssh file', 'echo kill', 'ls | grep ssh', 'python app.py > out.txt', 'cat docs/ssh.md',
            'python -c "print(1)"', "grep -E 'a|b' f", 'find . -name "*.py"', 'echo {a,b}', 'echo ${HOME}',
            'node --check app.js 2>&1', 'echo hi >out.txt', 'make test']:
    ok(not denied(cmd), f'allowed: {cmd!r}')

# 5. redirection target quoting
ws_root = scratch / 'ws'
(ws_root / 'src').mkdir(parents=True)
(ws_root / 'tests').mkdir()
ws = Workspace(ws_root, write_globs=['src/*'], allow_run=['.*'])
ws.protected.add('tests/test_x.py')
ok(refused(lambda: ws.check_command('echo hi > tests/test_x.py')), 'plain redirection to a test refused')
ok(refused(lambda: ws.check_command('echo hi > tests/"test_x.py"')), 'quoted redirection target refused')
ok(refused(lambda: ws.check_command("echo hi > tests/test_x.p''y")), 'empty-quote redirection target refused')
ok(refused(lambda: ws.check_command('echo hi > tests/test_x.p\\y')), 'backslash redirection target refused')
ok(refused(lambda: ws.check_command('echo hi > "tests/te"st_x.py')), 'split-quote redirection target refused')
ok(not refused(lambda: ws.check_command('echo hi > src/"a.txt"')), 'quoted target inside write_globs allowed')
ok(not refused(lambda: ws.check_command("echo hi > 'src/a b.txt' && echo ok")), 'quoted target with space allowed')
ok(not refused(lambda: ws.check_command('echo hi > src/a.txt 2>&1')), 'plain target allowed')

# 6. no leftover process group after a normal exit (no jail)
code, out = sandbox.run('sleep 47 & echo done', ws_root, jail=False, timeout=20)
time.sleep(0.3)
left = subprocess.run(['pgrep', '-f', 'sleep 47'], capture_output=True, text=True).stdout.split()
ok(code == 0 and 'done' in out, f'background command ran: {code} {out!r}')
ok(not left, f'background sleep was left running: {left}')
for pid in left:
    os.kill(int(pid), 9)

# 9. secret masking
for text, secret in [('export OPENAI_API_KEY=abcdef123', 'abcdef123'), ('FOO=1 DB_PASSWORD=zzz run', 'zzz'),
                     ('{"password": "hunter2"}', 'hunter2'), ("password: 'hunter2'", 'hunter2'),
                     ('  api_key: abc123xyz', 'abc123xyz'), ('DB_PASSWORD=zzz', 'zzz'),
                     ('{"api_key":"abc123","x":1}', 'abc123'), ('run --env X=1 AUTH_TOKEN=tok9 cmd', 'tok9')]:
    ok(secret not in redact_secrets(text), f'masked: {text!r} -> {redact_secrets(text)!r}')
for text in ['the key to success', 'tokens = 5', 'mykey=1', 'name=alice PATH=/usr/bin', '{"name": "bob", "count": 3}',
             'keyboard: qwerty', 'PORT=8080']:
    ok(redact_secrets(text) == text, f'not masked: {text!r} -> {redact_secrets(text)!r}')
for text in ['token_count = 5', '{"token_count": 5}', 'foo(token=value)', "password_field = form.get('x')",
             "  secret_key: str = 'x'", 'tokens = 5', 'mykey=1']:
    ok(redact_secrets(text) == text, f'code kept byte for byte: {text!r} -> {redact_secrets(text)!r}')
ok(redact_secrets('API_KEY=abc') == 'API_KEY=[REDACTED]', 'line-start API_KEY masked')
ok(redact_secrets('FOO=1 DB_PASSWORD=zzz run') == 'FOO=1 DB_PASSWORD=[REDACTED] run', 'inline value only replaced')
ok('sk-realvalue' not in redact_secrets('{"apiKey": "sk-realvalue"}'), 'camelCase quoted key masked')
ok(redact_secrets('{"password": "hunter2", "n": 1}').count('"n": 1') == 1, 'rest of the JSON kept')

# 7. visual review
os.environ['TANDEM_HOME'] = str(scratch / 'data')
store.init()
orig_models, orig_caps_key = engine.models, engine._caps_key
try:
    engine._caps_key = lambda m: f'test|{m}'
    engine.models = lambda refresh=False: [{'id': 'txt-model', 'loaded': True, 'type': 'llm', 'vision': False, 'context': 8192}]
    store.save_model_caps('test|stored-text', {'tools': True, 'schema': True, 'thinking': False, 'tps': None, 'vision': False})
    os.environ['TANDEM_VISUAL_REVIEW'] = 'on'
    os.environ['TANDEM_MODEL_VISION'] = 'stored-text'
    ok(visual_review.select_vision_model('x') is None, 'forced vision model known text-only (caps) is skipped')
    os.environ['TANDEM_MODEL_VISION'] = 'txt-model'
    ok(visual_review.select_vision_model('x') is None, 'forced vision model whose server row says no vision is skipped')
    os.environ.pop('TANDEM_MODEL_VISION')
    ok(visual_review.select_vision_model('stored-text') is None, 'on mode: executor known text-only (caps) is skipped')
    os.environ['TANDEM_VISUAL_REVIEW'] = 'auto'
    os.environ['TANDEM_MODEL_VISION'] = 'stored-text'
    ok(visual_review.select_vision_model('x') is None, 'auto mode: forced text-only model skipped')
finally:
    engine.models, engine._caps_key = orig_models, orig_caps_key
    os.environ.pop('TANDEM_MODEL_VISION', None)
    os.environ.pop('TANDEM_VISUAL_REVIEW', None)


def err_with_cause(msg, status=None):
    exc = engine.ExecutorError(msg)
    if status:
        cause = RuntimeError(msg)
        cause.status_code = status
        exc.__cause__ = cause
    return exc


ok(not visual_review._vision_rejected(err_with_cause('call to the local model failed (lmstudio, llama-3.2-11b-vision): timed out')),
   'a timeout naming a vision model is not a refusal')
ok(not visual_review._vision_rejected(err_with_cause('call to the local model failed (lmstudio, qwen2-vl-vision): Connection error.')),
   'a connection error naming a vision model is not a refusal')
ok(visual_review._vision_rejected(err_with_cause('call to the local model failed (lmstudio, m): model does not support image input', 400)),
   'a server refusal about image input is a refusal')
ok(visual_review._vision_rejected(err_with_cause('call to the local model failed (x, m): this model has no vision (mmproj missing)', 400)),
   'mmproj refusal')
ok(visual_review._vision_rejected(err_with_cause('call to the local model failed (x, m): model does not support vision / image_url', 400)),
   'existing test phrase still a refusal')

# web probe and ui_test -----------------------------------------------------------------------------
have_browser = bool(web_check.find_chromium()) and bool(__import__('shutil').which('node'))


def page_dir(name, files):
    d = scratch / name
    d.mkdir()
    for fname, body in files.items():
        (d / fname).write_text(body, encoding='utf-8')
    return d


def leftovers():
    procs = subprocess.run(['pgrep', '-f', str(scratch)], capture_output=True, text=True).stdout.split()
    procs = [p for p in procs if p != str(os.getpid())]
    dirs = [p.name for p in scratch.iterdir() if p.name.startswith('tandem-')]
    return procs, dirs


if have_browser:
    # 2. failed resource loads
    missing = page_dir('missing', {'index.html': '<!doctype html><body><script src="app.js"></script></body>'})
    rc, out = web_check.run(missing, {'preferred_entry': 'index.html'}, timeout_s=30)
    ok(rc == 1 and 'app.js' in out, f'web_check reports the missing script: {rc} {out}')
    rc, out = ui_test.run('tandem:ui_test {"steps":[{"js":"true"}]}', missing, timeout_s=30)
    ok(rc == 1 and 'app.js' in out, f'ui_test reports the missing script: {rc} {out}')
    good = page_dir('good', {'index.html': '<!doctype html><body><h1 id="t">hi</h1><script src="app.js"></script></body>',
                             'app.js': 'window.ok = 1;'})
    rc, out = web_check.run(good, {'preferred_entry': 'index.html'}, timeout_s=30)
    ok(rc == 0, f'a page with all resources passes: {rc} {out}')

    # handled 404 of a fetch is not a page failure; JS awaiting 15 s is not a hang
    opt = page_dir('opt', {'index.html': '<!doctype html><body><h1 id="t">hi</h1><script>'
                                         'fetch("data/optional.json").then(r => { window.st = r.status; }).catch(() => {});</script></body>'})
    rc, out = web_check.run(opt, {'preferred_entry': 'index.html'}, timeout_s=30)
    ok(rc == 0, f'web_check ignores a handled fetch 404: {rc} {out}')
    rc, out = ui_test.run('tandem:ui_test {"wait_ms":500,"steps":[{"js":"await new Promise(r => setTimeout(r, 1500)), window.st === 404"}]}'
                          .replace('await new Promise(r => setTimeout(r, 1500)), window.st === 404',
                                   '(async () => { await new Promise(r => setTimeout(r, 1500)); return window.st === 404; })()'), opt, timeout_s=40)
    ok(rc == 0, f'ui_test ignores a handled fetch 404: {rc} {out}')
    rc, out = ui_test.run('tandem:ui_test ' + json.dumps({'steps': [{'js': '(async () => { await new Promise(r => setTimeout(r, 15000)); return true; })()'}]}),
                          good, timeout_s=60)
    ok(rc == 0, f'a js step awaiting 15 s is not a hang: {rc} {out}')

    # 8. static server: encoded path
    img = page_dir('img', {'index.html': '<!doctype html><body><img id="i" src="my image.txt"><script>'
                                         'window.done = fetch("my%20image.txt").then(r => r.status);</script></body>',
                           'my image.txt': 'x'})
    rc, out = ui_test.run('tandem:ui_test {"steps":[{"js":"window.done.then(s => s === 200)"}]}', img, timeout_s=30)
    ok(rc == 0, f'encoded path served: {rc} {out}')
    rc, out = ui_test.run('tandem:ui_test {"allow_errors":true,"steps":[{"js":"fetch(\\"..%2f..%2fetc%2fpasswd\\").then(r => r.status === 404)"}]}',
                          img, timeout_s=30)
    ok(rc == 0, f'traversal not served: {rc} {out}')

    # 3. key events
    keys = page_dir('keys', {'index.html': '<!doctype html><body><script>window.log = [];'
                                           'addEventListener("keydown", e => log.push(["d", e.key, e.code, e.keyCode]));'
                                           'addEventListener("keypress", e => log.push(["p", e.key]));'
                                           'addEventListener("keyup", e => log.push(["u", e.key, e.keyCode]));</script></body>'})
    spec = {'steps': [{'key': 'ArrowLeft'}, {'key': 'Space'}, {'key': 'a'}, {'key': 'Enter'}, {'key': 'Escape'}, {'key': '7'},
                      {'js': 'log.some(e => e[0] === "d" && e[1] === "ArrowLeft" && e[3] === 37)', 'label': 'left'},
                      {'js': 'log.some(e => e[0] === "d" && e[1] === " " && e[2] === "Space" && e[3] === 32)', 'label': 'space'},
                      {'js': 'log.some(e => e[0] === "d" && e[1] === "a" && e[2] === "KeyA" && e[3] === 65)', 'label': 'a'},
                      {'js': 'log.some(e => e[0] === "p" && e[1] === "a")', 'label': 'keypress a'},
                      {'js': 'log.some(e => e[0] === "d" && e[1] === "Enter" && e[3] === 13)', 'label': 'enter'},
                      {'js': 'log.some(e => e[0] === "d" && e[1] === "Escape" && e[3] === 27)', 'label': 'esc'},
                      {'js': 'log.some(e => e[0] === "d" && e[1] === "7" && e[2] === "Digit7" && e[3] === 55)', 'label': 'digit'},
                      {'js': 'log.some(e => e[0] === "u" && e[1] === "ArrowLeft" && e[2] === 37)', 'label': 'keyup'}]}
    rc, out = ui_test.run('tandem:ui_test ' + json.dumps(spec), keys, timeout_s=40)
    ok(rc == 0, f'key events carry key, code and keyCode: {rc} {out}')

    # 1. hung page: a clear failure, nothing left behind
    hang = page_dir('hang', {'index.html': '<!doctype html><body><canvas id="c" width="200" height="100"></canvas>'
                                           '<script>setTimeout(()=>{while(true){}},1500)</script></body>'})
    t0 = time.time()
    rc, out = web_check.run(hang, {'preferred_entry': 'index.html'}, timeout_s=45)
    ok(rc == 1 and 'unresponsive' in out, f'hung page fails with a cause: {rc} {out}')
    ok(time.time() - t0 < 44, 'hung page does not use the whole timeout')
    hang2 = page_dir('hang2', {'index.html': '<!doctype html><body><div id="a">x</div></body>'})
    t0 = time.time()
    rc, out = ui_test.run('tandem:ui_test {"steps":[{"js":"(() => { while (1) {} })()"},{"exists":"#a"}]}', hang2, timeout_s=60)
    ok(rc == 1 and 'unresponsive' in out, f'hung ui_test step fails with a cause: {rc} {out}')
    time.sleep(1)
    procs, dirs = leftovers()
    ok(not procs and not dirs, f'nothing left behind: procs={procs} dirs={dirs}')

    # a hard timeout on the Python side kills the whole group and cleans the temp dir
    real_script = web_check._PROBE_SCRIPT
    sleeper = scratch / 'sleeper.mjs'
    sleeper.write_text('import fs from "node:fs"; import os from "node:os"; import path from "node:path";'
                       'fs.mkdtempSync(path.join(os.tmpdir(), "tandem-web-")); setInterval(() => {}, 1000);')
    web_check._PROBE_SCRIPT = sleeper
    try:
        rc, out = web_check.run(good, {'preferred_entry': 'index.html'}, timeout_s=1)
    finally:
        web_check._PROBE_SCRIPT = real_script
    ok(rc == 2 and 'timed out' in out, f'python timeout stays not_evaluated: {rc} {out}')
    time.sleep(0.5)
    procs, dirs = leftovers()
    ok(not procs and not dirs, f'timeout leaves nothing: procs={procs} dirs={dirs}')
else:
    print('SKIP browser checks: node or Chromium missing')

import shutil  # noqa: E402
shutil.rmtree(scratch, ignore_errors=True)
print(f'OK: {checks} checks')
