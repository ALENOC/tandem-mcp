"""Offline tests: the Strata backend, the choice among several local servers, and receipt/env fixes."""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
tmp = Path(tempfile.mkdtemp(prefix='tandem_strata_'))
os.environ['TANDEM_HOME'] = str(tmp)
for var in ('TANDEM_BASE_URL', 'LM_STUDIO_BASE_URL', 'TANDEM_MODEL', 'TANDEM_CONTEXT', 'TANDEM_API_KEY'):
    os.environ.pop(var, None)

from tandem_mcp import engine, server, store  # noqa: E402

MODEL = 'qwen4-35b-a3b-gsq-rco-iq3_xxs'
STRATA = {
    '/v1/models': {'object': 'list', 'data': [{'id': MODEL, 'object': 'model', 'owned_by': 'strata', 'status': {'value': 'loaded'},
                                               'max_model_len': 262144, 'context_length': 262144, 'max_context_length': 262144,
                                               'architecture': {'input_modalities': ['text'], 'output_modalities': ['text']}}]},
    '/health': {'status': 'ok', 'max_context': 262144, 'model': MODEL, 'family': 'qwen4', 'images': False,
                'api_key': False, 'loaded': True, 'service': 'strata'},
    '/props': {'default_generation_settings': {'n_ctx': 262144, 'params': {}}, 'total_slots': 1, 'model_alias': MODEL},
}
OLLAMA = {
    '/v1/models': {'object': 'list', 'data': [{'id': 'llama3', 'object': 'model'}]},
    '/api/tags': {'models': [{'name': 'llama3'}]},
    '/api/ps': {'models': []},
}
checks = 0


def ok(cond, msg):
    global checks
    assert cond, msg
    checks += 1


def fake(routes):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = routes.get(self.path)
            self.send_response(200 if body is not None else 404)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(body if body is not None else {}).encode())

        def log_message(self, *a):
            pass

    httpd = ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f'http://127.0.0.1:{httpd.server_port}/v1'


def reset():
    engine._state.update(url=None, kind=None, name=None, client=None, models=None, models_at=0.0, pinned='')
    engine._servers_cache.update(at=0.0, rows=[])
    os.environ.pop('TANDEM_BASE_URL', None)


s_httpd, s_url = fake(STRATA)
o_httpd, o_url = fake(OLLAMA)
engine.KNOWN = [('Ollama', o_url), ('llama.cpp', s_url)]

# forced address
reset()
os.environ['TANDEM_BASE_URL'] = s_url
st = engine.connect()
ok(st['kind'] == 'strata' and st['name'] == 'Strata', f'forced strata: {st["kind"]} {st["name"]}')
row = engine.models()[0]
ok(row['id'] == MODEL and row['loaded'] is True and row['vision'] is False and row['context'] == 262144, f'row {row}')
ok(row['type'] == 'llm', 'type llm')
ok(engine.context_tokens() == 262144, 'context 262144')
ok(engine.default_model() == MODEL, 'default model')

# vision and unloaded flags
STRATA['/v1/models']['data'][0].update(status={'value': 'unloaded'}, architecture={'input_modalities': ['text', 'image']})
reset()
os.environ['TANDEM_BASE_URL'] = s_url
row = engine.models()[0]
ok(row['loaded'] is False and row['vision'] is True, f'unloaded vision row {row}')
STRATA['/v1/models']['data'][0].pop('status')
reset()
os.environ['TANDEM_BASE_URL'] = s_url
ok(engine.models()[0]['loaded'] is True, 'missing status counts as loaded')
STRATA['/v1/models']['data'][0].update(status={'value': 'loaded'}, architecture={'input_modalities': ['text']})

# auto-detect: Ollama first in KNOWN but idle
reset()
st = engine.connect()
ok(st['kind'] == 'strata' and st['url'] == s_url and st['name'] == 'Strata', f'auto picks strata: {st["kind"]}')
rows = engine.servers()
ok(rows == [('Ollama', o_url), ('Strata', s_url)], f'servers labels: {rows}')

# Ollama with a running model wins by order
OLLAMA['/api/ps'] = {'models': [{'name': 'llama3'}]}
reset()
ok(engine.connect()['kind'] == 'ollama', 'loaded ollama first in order')
OLLAMA['/api/ps'] = {'models': []}

# neither loaded: first that answers
STRATA['/v1/models']['data'][0]['status'] = {'value': 'unloaded'}
reset()
ok(engine.connect()['kind'] == 'ollama', 'none loaded: first answering')
STRATA['/v1/models']['data'][0]['status'] = {'value': 'loaded'}

# Strata down: Ollama
s_httpd.shutdown()
s_httpd.server_close()
reset()
ok(engine.connect()['kind'] == 'ollama', 'strata down picks ollama')
ok(engine.servers() == [('Ollama', o_url)], 'servers with strata down')

# executor_status does not list the active server as another one
s_httpd, s_url = fake(STRATA)
engine.KNOWN = [('Ollama', o_url), ('llama.cpp', s_url)]
reset()
os.environ['TANDEM_BASE_URL'] = s_url.replace('127.0.0.1', '127.0.0.1') + '/'
text = server.executor_status()
ok('Strata online at' in text, f'status names strata: {text[:80]}')
ok('other servers that answer' in text and text.count(s_url) == 1, f'active not repeated: {text}')
ok('Ollama (' + o_url in text, 'ollama listed as other')

# unknown job in the autonomous receipts
ok(server._auto_receipt('nope') == 'unknown job nope', 'unknown job receipt')
import anyio  # noqa: E402
ok(anyio.run(server.auto_job_status_tool, 'nope') == 'unknown job nope', 'unknown job status')

# a stale accepted=True does not print ACCEPTED after a failed round
store.init()
d = store.JOBS / 'stale'
d.mkdir(parents=True)
store.write_job('stale', {'id': 'stale', 'state': 'checks_failed', 'accepted': True, 'checks': [], 'changes': []})
out = server._lean_receipt('stale')
ok('ACCEPTED' not in out.replace('NOT ACCEPTED', ''), f'stale accepted: {out}')
(store.JOBS / 'good').mkdir()
store.write_job('good', {'id': 'good', 'state': 'verified', 'accepted': True, 'checks': [{'command': 'x', 'exit': 0}], 'changes': []})
ok(': ACCEPTED' in server._lean_receipt('good'), 'verified prints ACCEPTED')

# a bad env value does not crash the import
import subprocess  # noqa: E402
env = dict(os.environ, TANDEM_JOBS_KEEP='abc', TANDEM_CACHE_TTL_DAYS='x')
r = subprocess.run([sys.executable, '-c', 'from tandem_mcp import store; print(store.JOBS_KEEP, store.CACHE_TTL_DAYS)'],
                   cwd=ROOT, env=env, capture_output=True, text=True)
ok(r.returncode == 0 and r.stdout.split() == ['200', '14'], f'env fallback: {r.stdout} {r.stderr[-200:]}')

# Strata refuses a structured reply cut off by the budget with a 502: ask again with a larger budget,
# not again with the same one
from types import SimpleNamespace  # noqa: E402


class Refused(Exception):
    status_code = 502


seen = []


def cut_then_ok(model, messages, max_tokens, temperature, tools=None, schema=None, timeout=None):
    seen.append(max_tokens)
    if len(seen) == 1:
        raise Refused('Error code: 502 - structured output was incomplete (finish_reason=length); '
                      'increase the output budget')
    msg = SimpleNamespace(content='{"passed": true}', tool_calls=None, reasoning_content=None)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason='stop')],
                           usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, completion_tokens_details=None))


real_create = engine._create
engine._create = cut_then_ok
try:
    reply, used = engine.chat([{'role': 'user', 'content': 'x'}], tool='visual_review', model=MODEL, max_tokens=4096)
    ok(reply.content == '{"passed": true}' and seen == [4096, 12288],
       f'a 502 for a reply cut off by the budget is asked again once with a larger budget: {seen}')
    seen.clear()
    engine._create = lambda *a, **k: (seen.append(a[2]), (_ for _ in ()).throw(
        Refused('structured output was incomplete (finish_reason=length)')))[1]
    try:
        engine.chat([{'role': 'user', 'content': 'x'}], tool='visual_review', model=MODEL, max_tokens=4096)
        ok(False, 'a reply cut off twice raises')
    except engine.ExecutorError:
        ok(seen == [4096, 12288], f'a reply cut off twice stops after the larger budget, no blind retries: {seen}')
finally:
    engine._create = real_create
ok(engine._larger_budget(2048, 2048) == 6144 and engine._larger_budget(4096, 4096, budget_cap=5000) == 5000,
   'the larger budget grows threefold within the cap')

print(f'{checks} checks, 0 failures')
