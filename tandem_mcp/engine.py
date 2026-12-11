"""Client of the local model: any OpenAI compatible server, found by itself, with a probe of
what each model can do and accounting of every call.

Local models differ in three ways that matter here: whether they call tools natively, whether
the server can force a JSON schema on the output, and whether they print their reasoning. The
probe measures the three once per model and the rest of the server adapts, so the same tools
work with a large tool calling model and with a small one that only writes text."""
import concurrent.futures
import json
import os
import random
import re
import threading
import time
import urllib.error
import urllib.request

from openai import APIConnectionError, APITimeoutError, OpenAI

from . import store

KNOWN = [('LM Studio', 'http://127.0.0.1:1234/v1'), ('Ollama', 'http://127.0.0.1:11434/v1'),
         ('llama.cpp', 'http://127.0.0.1:8080/v1'), ('vLLM', 'http://127.0.0.1:8000/v1'),
         ('Jan', 'http://127.0.0.1:1337/v1'), ('KoboldCpp', 'http://127.0.0.1:5001/v1'),
         ('text-generation-webui', 'http://127.0.0.1:5000/v1'), ('LocalAI', 'http://127.0.0.1:8081/v1')]
DEFAULT_CONTEXT = {'ollama': 4096}
THINK = re.compile(r'<(think|thinking|reasoning|thought)>.*?</\1>', re.S | re.I)
THINK_END = re.compile(r'</(think|thinking|reasoning|thought)>', re.I)
THINK_OPEN = re.compile(r'\s*<(think|thinking|reasoning|thought)>', re.I)
_state = {'url': None, 'kind': None, 'name': None, 'client': None, 'models': None, 'models_at': 0.0, 'pinned': ''}
_connect_lock = threading.Lock()
_servers_lock = threading.Lock()
_servers_cache = {'at': 0.0, 'rows': []}


class ExecutorError(RuntimeError):
    pass


class Reply:
    """What one completion gave: the text without the reasoning, and the tool calls."""

    def __init__(self, content, calls, finish, thought):
        self.content, self.calls, self.finish, self.thought = content, calls, finish, thought


# where the model is ----------------------------------------------------------------------------
def _trusted(url):
    """True for the server in use or the one named by the configuration: only that one gets the API key."""
    bases = [_state['url'], _state['pinned'], os.environ.get('TANDEM_BASE_URL'), os.environ.get('LM_STUDIO_BASE_URL')]
    return any(b and (url == _root(b) or url.startswith(_root(b) + '/')) for b in bases)


def _get(url, timeout=4.0, body=None):
    headers = {'Content-Type': 'application/json'}
    if _trusted(url):                                    # never to the other ports tried during discovery
        headers['Authorization'] = 'Bearer ' + _key()
    request = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as r:
        return json.load(r)


def _key():
    return os.environ.get('TANDEM_API_KEY') or os.environ.get('LM_STUDIO_API_KEY') or 'local'


def _root(url):
    return re.sub(r'/v1/?$', '', url.rstrip('/'))


def _answers(url):
    try:
        return isinstance(_get(url.rstrip('/') + '/models', 1.5).get('data'), list)
    except Exception:
        return False


def _kind(url):
    root = _root(url)
    try:
        if _get(root + '/health', 1.5).get('service') == 'strata':     # before /props: it answers that like llama.cpp
            return 'strata'
    except Exception:
        pass
    probes = (('lmstudio', '/api/v0/models', 'data'), ('ollama', '/api/tags', 'models'),
              ('llamacpp', '/props', 'default_generation_settings'))

    def _check(item):
        kind, path, key = item
        try:
            return kind, key in _get(root + path, 1.5)
        except Exception:
            return kind, False

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(probes)) as pool:
        hits = dict(pool.map(_check, probes))
    for kind, _, _ in probes:
        if hits.get(kind):
            return kind
    return 'openai'


LABELS = {'lmstudio': 'LM Studio', 'ollama': 'Ollama', 'llamacpp': 'llama.cpp', 'strata': 'Strata'}


def _loaded(url, kind):
    """True if the server reports a loaded chat model, False if it reports none, None if it cannot tell."""
    root = _root(url)
    try:
        if kind == 'lmstudio':
            return any(m.get('state') == 'loaded' and m.get('type') not in ('embeddings', 'embedding')
                       for m in _get(root + '/api/v0/models')['data'])
        if kind == 'ollama':
            return bool(_get(root + '/api/ps').get('models'))
        if kind == 'llamacpp':
            return bool(_get(url.rstrip('/') + '/models')['data'])
        if kind == 'strata':
            return any((m.get('status') or {}).get('value', 'loaded') == 'loaded'
                       for m in _get(url.rstrip('/') + '/models')['data'])
    except Exception:
        pass
    return None


def _pick(answering):
    """Of the servers that answer (name, url, in KNOWN order): the first with a loaded model, else the
    first that cannot tell, else the first. Returns (name, url, kind)."""
    kinds = [(n, u, _kind(u)) for n, u in answering]
    if len(kinds) == 1:
        return kinds[0]
    loaded = [_loaded(u, k) for _, u, k in kinds]
    for want in (True, None):
        for row, state in zip(kinds, loaded):
            if state is want:
                return row
    return kinds[0]


def _probe_known():
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(KNOWN)) as pool:
        results = list(pool.map(lambda item: (item[1], _answers(item[1])), KNOWN))
    return dict(results)


def connect(refresh=False, url=''):
    """The server in use. With no address in the environment the usual local ports are tried."""
    if _state['url'] and not refresh and not url:
        return _state
    with _connect_lock:
        if _state['url'] and not refresh and not url:
            return _state
        if url:
            _state['pinned'] = url                           # an address given by the caller stays until another is given
        forced = _state['pinned'] or os.environ.get('TANDEM_BASE_URL') or os.environ.get('LM_STUDIO_BASE_URL')
        name = 'configured server'
        if forced:
            found = forced.rstrip('/')
        else:
            up = _probe_known()
            answering = [(n, u) for n, u in KNOWN if up.get(u)]
            found = None
            if answering:
                name, found, kind = _pick(answering)
            if not found:
                raise ExecutorError('no local model server answers (tried ' + ', '.join(n for n, _ in KNOWN) +
                                    '). Start one or set TANDEM_BASE_URL.')
        if forced:
            kind = _kind(found)
        label = LABELS.get(kind, name)
        _state.update(url=found, kind=kind, name=label, models=None, models_at=0.0,
                      client=OpenAI(base_url=found, api_key=_key(), timeout=float(os.environ.get('TANDEM_TIMEOUT', 900)), max_retries=0))
        return _state


def servers(ttl=10.0):
    """Every known local server that answers now, for the status report."""
    now = time.time()
    with _servers_lock:
        if _servers_cache['rows'] is not None and now - _servers_cache['at'] < ttl and _servers_cache['at'] > 0:
            return list(_servers_cache['rows'])
    up = _probe_known()
    rows = []
    for name, url in KNOWN:
        if up.get(url):
            rows.append((LABELS.get(_kind(url), name), url))
    with _servers_lock:
        _servers_cache['at'] = time.time()
        _servers_cache['rows'] = rows
    return list(rows)


def models(refresh=False):
    """Models of the server: id, loaded or not, context length, kind (chat or embeddings)."""
    s = connect()
    if s['models'] is not None and not refresh and time.time() - s['models_at'] < 15:
        return s['models']
    root, rows = _root(s['url']), None
    try:
        if s['kind'] == 'lmstudio':
            rows = [{'id': m['id'], 'loaded': m.get('state') == 'loaded', 'type': m.get('type') or 'llm',
                     'vision': bool(m.get('type') == 'vlm' or m.get('vision') or 'vision' in (m.get('capabilities') or [])),
                     'context': m.get('loaded_context_length') or m.get('max_context_length')}
                    for m in _get(root + '/api/v0/models')['data']]
        elif s['kind'] == 'ollama':
            running = {m.get('name'): m.get('context_length') for m in _get(root + '/api/ps').get('models', [])}
            rows = [{'id': m['name'], 'loaded': m['name'] in running, 'type': 'llm',
                     'vision': bool(m.get('vision') or 'vision' in (m.get('capabilities') or [])),
                     'context': running.get(m['name'])}
                    for m in _get(root + '/api/tags').get('models', [])]
        elif s['kind'] == 'strata':
            rows = [{'id': m['id'], 'loaded': (m.get('status') or {}).get('value', 'loaded') == 'loaded', 'type': 'llm',
                     'vision': 'image' in ((m.get('architecture') or {}).get('input_modalities') or []),
                     'context': m.get('context_length') or m.get('max_model_len') or m.get('max_context_length')}
                    for m in _get(s['url'] + '/models')['data']]
        elif s['kind'] == 'llamacpp':
            ctx = (_get(root + '/props').get('default_generation_settings') or {}).get('n_ctx')
            rows = [{'id': m['id'], 'loaded': True, 'type': 'llm', 'vision': bool(m.get('vision')), 'context': ctx}
                    for m in _get(s['url'] + '/models')['data']]
    except Exception:
        rows = None
    if rows is None:
        try:
            rows = [{'id': m['id'], 'loaded': None, 'type': m.get('type') or 'llm',
                     'vision': bool(m.get('type') == 'vlm' or m.get('vision') or 'vision' in (m.get('capabilities') or [])),
                     'context': m.get('max_model_len') or m.get('context_length')}
                    for m in _get(s['url'] + '/models')['data']]
        except Exception as exc:
            raise ExecutorError(f'the model server at {s["url"]} does not answer: {exc}') from exc
    for m in rows:
        if 'embed' in m['id'].lower() or m['type'] in ('embeddings', 'embedding'):
            m['type'] = 'embeddings'
    s['models'], s['models_at'] = rows, time.time()
    return rows


def default_model(role=''):
    """Role-specific model (TANDEM_MODEL_DIGEST / TANDEM_MODEL_DELEGATE), else TANDEM_MODEL,
    else the loaded chat model (no load delay), else the first chat model."""
    if role == 'digest':
        role_m = os.environ.get('TANDEM_MODEL_DIGEST', '').strip()
        if role_m:
            return role_m
    elif role == 'delegate':
        role_m = os.environ.get('TANDEM_MODEL_DELEGATE', '').strip()
        if role_m:
            return role_m
    forced = os.environ.get('TANDEM_MODEL')
    if forced:
        return forced
    chat_models = [m for m in models() if m['type'] != 'embeddings']
    for m in chat_models:
        if m['loaded']:
            return m['id']
    if chat_models:
        return chat_models[0]['id']
    raise ExecutorError(f'no chat model on the server at {connect()["url"]}')


def context_tokens(model=''):
    """Context length of the model: TANDEM_CONTEXT, else what the server reports, else a safe guess."""
    forced = os.environ.get('TANDEM_CONTEXT')
    if forced and forced.isdigit():
        return int(forced)
    model = model or default_model()
    fallback = DEFAULT_CONTEXT.get(connect()['kind'], 8192)

    def row(refresh=False):
        return next((m for m in models(refresh) if m['id'] == model), None)

    found = row()
    if found and found['loaded'] is False:
        found = row(True)                                # it may have been loaded by the last call
    if not found or not found['context']:
        return fallback
    if found['loaded'] is False:
        # the server reports the most the model supports, not what it will be loaded with
        return min(int(found['context']), fallback)
    return int(found['context'])


# one completion --------------------------------------------------------------------------------
def strip_think(text):
    """The text without the reasoning blocks some models print before the answer."""
    text = THINK.sub('', text or '')
    end = None
    for end in THINK_END.finditer(text):                 # opening tag swallowed by the chat template
        pass
    if end:
        text = text[end.end():]
    if THINK_OPEN.match(text):                           # never closed: all of it is reasoning
        return ''
    return text.strip()


def _estimate(messages):
    chars = 0
    for m in messages:
        content = m.get('content')
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get('type') == 'image_url':
                    chars += 5600    # ~1,400 vision tokens per image, not raw base64 length
                elif isinstance(part, dict) and 'text' in part:
                    chars += len(str(part.get('text') or ''))
                else:
                    chars += len(str(part))
        else:
            chars += len(str(content or ''))
    return chars // 4


def _create(model, messages, max_tokens, temperature, tools=None, schema=None, timeout=None):
    kwargs = {'model': model, 'messages': messages, 'temperature': temperature, 'max_tokens': max_tokens}
    if tools:
        kwargs['tools'] = tools
    if schema:
        kwargs['response_format'] = {'type': 'json_schema', 'json_schema': {'name': 'answer', 'schema': schema}}
    if timeout is not None:
        kwargs['timeout'] = max(0.5, float(timeout))
    return connect()['client'].chat.completions.create(**kwargs)


_TRANSIENT_CODES = {408, 409, 429, 500, 502, 503, 504}


def _transient(exc):
    if isinstance(exc, APITimeoutError):
        return False    # generation timeout: not a short outage, retrying multiplies a long hang
    if isinstance(exc, APIConnectionError):
        return True     # connection refused/reset/DNS: the canonical transient
    code = getattr(exc, 'status_code', None)
    if code is not None:
        return code in _TRANSIENT_CODES or code >= 500
    return isinstance(exc, (ConnectionError, TimeoutError, OSError))


def _budget_error(exc):
    """True when the server refused a reply because it ran out of the output budget."""
    text = str(exc).lower()
    return 'finish_reason=length' in text or 'increase the output budget' in text


def _larger_budget(budget, max_tokens, budget_cap=None):
    budget = min(budget * 3, max(16000, budget * 2))
    if budget_cap:
        budget = max(max_tokens, min(budget, int(budget_cap)))
    return budget


def transient_error(exc):
    """True when a wrapped ExecutorError was caused by a transient failure."""
    return _transient(exc.__cause__ or exc)


def _complete_calls(calls):
    """True when every tool call has arguments that parse as a JSON object."""
    for c in calls:
        try:
            if not isinstance(json.loads(c['arguments'] or '{}'), dict):
                return False
        except ValueError:
            return False
    return True


def chat(messages, tool='chat', model='', max_tokens=2048, temperature=0.1, tools=None, schema=None, timeout=None,
         retry_truncated=False, budget_cap=None):
    """One completion. Returns (Reply, usage). Reasoning is never returned as the answer: when
    it eats the whole budget the call is repeated once with a larger one. With retry_truncated, so is a
    reply cut off by the budget that holds no complete tool call (a half written call or the words
    before it): the server has the prompt cached, so the repeat costs the generation only. budget_cap bounds
    the larger budget of a repeat (what is left of the context after the prompt)."""
    model = model or default_model()
    budget = max_tokens
    total = {'prompt': 0, 'completion': 0}
    deadline = (time.time() + float(timeout)) if timeout is not None else None
    retries = max(0, int(os.environ.get('TANDEM_LLM_RETRIES', 3)))
    for attempt in range(2):
        start = time.time()
        delay = 1.0
        response = None
        for i in range(retries + 1):
            rem = (deadline - time.time()) if deadline is not None else None
            if rem is not None and rem <= 0:
                raise ExecutorError('time limit reached before calling the local model')
            try:
                response = _create(model, messages, budget, temperature, tools, schema, timeout=rem)
                break
            except Exception as exc:
                if _budget_error(exc):
                    # the server refused a reply cut off by the budget (Strata does so for structured output):
                    # the same budget would be cut again, so ask once more with a larger one
                    if attempt == 0:
                        response = None
                        break
                    raise ExecutorError(f'call to the local model failed ({connect()["name"]}, {model}): {exc}') from exc
                if not _transient(exc) or i == retries:
                    raise ExecutorError(f'call to the local model failed ({connect()["name"]}, {model}): {exc}') from exc
                wait = min(delay, 30.0) * (0.8 + 0.4 * random.random())
                if deadline is not None and time.time() + wait >= deadline:
                    raise ExecutorError(f'call to the local model failed ({connect()["name"]}, {model}): {exc}') from exc
                store.log(tool, kind='retry', model=model, attempt=i + 1, error=str(exc)[:160], wait=round(wait, 1))
                time.sleep(wait)
                delay *= 2
        if response is None:
            store.log(tool, kind='retry', model=model, attempt=1, error='reply cut off by the token budget',
                      wait=0, max_tokens=budget)
            budget = _larger_budget(budget, max_tokens, budget_cap)
            continue
        if not getattr(response, 'choices', None):
            raise ExecutorError('the model server returned no choice')
        choice = response.choices[0]
        usage = getattr(response, 'usage', None)
        message = choice.message
        raw = message.content or ''
        thought = bool(getattr(message, 'reasoning_content', None) or getattr(message, 'reasoning', None)
                       or THINK_END.search(raw) or THINK_OPEN.match(raw))
        used = {'prompt': getattr(usage, 'prompt_tokens', 0) or _estimate(messages),
                'completion': getattr(usage, 'completion_tokens', 0) or len(raw) // 4}
        total = {k: total[k] + used[k] for k in total}
        details = getattr(usage, 'completion_tokens_details', None)
        reasoning = getattr(details, 'reasoning_tokens', None) if details is not None else None
        store.log(tool, kind='llm', model=model, prompt_tokens=used['prompt'], completion_tokens=used['completion'],
                  seconds=round(time.time() - start, 2), finish=choice.finish_reason, max_tokens=budget,
                  **({'reasoning_tokens': reasoning} if isinstance(reasoning, int) else {}))
        calls = [{'id': c.id or f'call_{n}', 'name': c.function.name, 'arguments': c.function.arguments or '{}'}
                 for n, c in enumerate(message.tool_calls or []) if getattr(c, 'function', None)]
        content = strip_think(raw)
        cut = (retry_truncated and choice.finish_reason == 'length' and attempt == 0
               and not (calls and _complete_calls(calls)))
        if (content or calls) and not cut:
            return Reply(content, calls, choice.finish_reason, thought), total
        if choice.finish_reason == 'length' and attempt == 0:
            store.log(tool, kind='retry', model=model, attempt=1, error='reply cut off by the token budget',
                      wait=0, max_tokens=budget)
            budget = _larger_budget(budget, max_tokens, budget_cap)
            continue
        if content or calls:
            return Reply(content, calls, choice.finish_reason, thought), total
        raise ExecutorError('the executor returned no answer (finish reason: %s)' % choice.finish_reason)
    raise ExecutorError('the executor returned no answer')


# structured answers ----------------------------------------------------------------------------
def parse_json(text, want=(dict, list)):
    """The first JSON value in a text, whatever surrounds it (fences, tags, prose)."""
    text = strip_think(text or '')
    try:
        data = json.loads(text)
        if isinstance(data, want):
            return data
    except ValueError:
        pass
    decoder = json.JSONDecoder()
    for m in re.finditer(r'[{\[]', text):
        try:
            data, _ = decoder.raw_decode(text, m.start())
        except ValueError:
            continue
        if isinstance(data, want):
            return data
    return None


_JSON_KINDS = {'object': dict, 'array': list, 'string': str, 'boolean': bool, 'integer': int, 'number': (int, float), 'null': type(None)}


def _matches_kind(value, kind):
    if kind not in _JSON_KINDS:
        return True
    if kind in ('integer', 'number') and isinstance(value, bool):
        return False
    return isinstance(value, _JSON_KINDS[kind])


def problem(data, schema, path=''):
    """Why `data` does not follow `schema`, or ''."""
    if not isinstance(schema, dict):
        return ''
    prefix = f'{path}: ' if path else ''
    want = schema.get('type')
    if isinstance(want, str) and want in _JSON_KINDS and not _matches_kind(data, want):
        return f'{prefix}the top level must be of type {want}' if not path else f'"{path}" must be of type {want}'
    if isinstance(want, list) and not any(_matches_kind(data, k) for k in want if isinstance(k, str)):
        return f'{prefix}must be of type {" or ".join(str(k) for k in want)}'
    if 'const' in schema and data != schema['const']:
        return f'{prefix}must equal {schema["const"]!r}'
    if 'enum' in schema and data not in schema['enum']:
        return f'{prefix}must be one of {schema["enum"]!r}'
    for key in ('allOf',):
        if isinstance(schema.get(key), list):
            for sub in schema[key]:
                err = problem(data, sub, path)
                if err:
                    return err
    if isinstance(schema.get('anyOf'), list):
        if not any(not problem(data, sub, path) for sub in schema['anyOf']):
            return f'{prefix}does not match any allowed schema'
    if isinstance(schema.get('oneOf'), list):
        hits = sum(1 for sub in schema['oneOf'] if not problem(data, sub, path))
        if hits != 1:
            return f'{prefix}must match exactly one allowed schema'
    if isinstance(data, str):
        if 'minLength' in schema and len(data) < schema['minLength']:
            return f'{prefix}must be at least {schema["minLength"]} characters'
        if 'maxLength' in schema and len(data) > schema['maxLength']:
            return f'{prefix}must be at most {schema["maxLength"]} characters'
        if 'pattern' in schema and not re.search(schema['pattern'], data):
            return f'{prefix}does not match pattern {schema["pattern"]}'
    if isinstance(data, (int, float)) and not isinstance(data, bool):
        if 'minimum' in schema and data < schema['minimum']:
            return f'{prefix}must be >= {schema["minimum"]}'
        if 'maximum' in schema and data > schema['maximum']:
            return f'{prefix}must be <= {schema["maximum"]}'
        if 'exclusiveMinimum' in schema and data <= schema['exclusiveMinimum']:
            return f'{prefix}must be > {schema["exclusiveMinimum"]}'
        if 'exclusiveMaximum' in schema and data >= schema['exclusiveMaximum']:
            return f'{prefix}must be < {schema["exclusiveMaximum"]}'
    if isinstance(data, dict):
        missing = [k for k in schema.get('required', []) if k not in data]
        if missing:
            return f'{prefix}missing keys: ' + ', '.join(missing)
        props = schema.get('properties') or {}
        if schema.get('additionalProperties') is False:
            extra = [k for k in data if k not in props]
            if extra:
                return f'{prefix}unexpected keys: ' + ', '.join(extra)
        for key, sub in props.items():
            if key in data and isinstance(sub, dict):
                sub_path = f'{path}.{key}' if path else key
                err = problem(data[key], sub, sub_path)
                if err:
                    return err
    if isinstance(data, list):
        if 'minItems' in schema and len(data) < schema['minItems']:
            return f'{prefix}must have at least {schema["minItems"]} items'
        if 'maxItems' in schema and len(data) > schema['maxItems']:
            return f'{prefix}must have at most {schema["maxItems"]} items'
        items = schema.get('items')
        if isinstance(items, dict):
            for idx, item in enumerate(data):
                err = problem(item, items, f'{path}[{idx}]' if path else f'[{idx}]')
                if err:
                    return err
    return ''


def _schema_refused(exc):
    """True when the server answered that it cannot take the request, as opposed to not answering."""
    cause = exc.__cause__
    if getattr(cause, 'status_code', None) in (400, 404, 405, 415, 422, 501):
        return True
    return bool(re.search(r'response_format|json_schema|grammar', str(exc), re.I))


def chat_json(messages, schema, tool='chat', model='', **kwargs):
    """A completion that must be JSON in a schema. The server enforces the schema when it can;
    otherwise the schema goes into the prompt, and a wrong answer gets one repair turn."""
    model = model or default_model()
    native = caps(model)['schema']
    total = {'prompt': 0, 'completion': 0}
    want = (list,) if schema.get('type') == 'array' else (dict,)
    guide = ('\n\nReply with one JSON value only, no prose and no code fence. It must follow this JSON schema:\n'
             + json.dumps(schema, separators=(',', ':')))
    turns = list(messages)
    why = 'no answer'
    raw_timeout = kwargs.pop('timeout', None)
    deadline = (time.time() + float(raw_timeout)) if raw_timeout is not None else None
    for attempt in range(3):
        if deadline is not None:
            rem = deadline - time.time()
            if rem <= 0:
                raise ExecutorError('the executor timed out before completing JSON response')
            kwargs['timeout'] = max(0.5, rem)
        if native:
            sent = turns
        else:
            last = turns[-1]
            c = last.get('content')
            if isinstance(c, list):
                sent = turns[:-1] + [{**last, 'content': list(c) + [{'type': 'text', 'text': guide}]}]
            else:
                sent = turns[:-1] + [{**last, 'content': str(c or '') + guide}]
        try:
            reply, used = chat(sent, tool=tool, model=model, schema=schema if native else None, **kwargs)
        except ExecutorError as exc:
            if deadline is not None and time.time() >= deadline:
                raise
            if native and attempt == 0 and _schema_refused(exc):  # go on with the schema in the prompt
                native = False
                remember(model, schema=False)
                continue
            raise
        total = {k: total[k] + used[k] for k in total}
        data = parse_json(reply.content, want)
        why = 'it is not valid JSON' if data is None else problem(data, schema)
        if data is not None and not why:
            return data, total
        turns = list(messages) + [{'role': 'assistant', 'content': reply.content[:3000]},
                                  {'role': 'user', 'content': f'That answer cannot be used: {why}. Send the JSON again, complete and valid.'}]
    raise ExecutorError(f'the executor did not return valid JSON ({why})')


# what a model can do ---------------------------------------------------------------------------
PING = {'type': 'function', 'function': {'name': 'ping', 'description': 'Send a number.', 'parameters': {
    'type': 'object', 'properties': {'value': {'type': 'integer'}}, 'required': ['value']}}}
PROBE_SCHEMA = {'type': 'object', 'required': ['k7'], 'properties': {'k7': {'type': 'string', 'enum': ['a', 'b']}}}


def _caps_key(model):
    return f'{connect()["url"]}|{model}'


def remember(model, **changes):
    data = store.model_caps(_caps_key(model)) or {'tools': False, 'schema': False, 'thinking': False, 'tps': None}
    data.update(changes)
    store.save_model_caps(_caps_key(model), data)
    return data


# probe() must keep using chat(), never chat_json(): chat_json() calls caps() -> probe()
# and would deadlock on this non-reentrant lock.
_probe_lock = threading.Lock()


def probe(model='', force=False):
    """Measure once what the model can do on this server:
    tools    it answers a tool request with a native tool call
    schema   the server forces a JSON schema on the output (constrained decoding)
    thinking it prints reasoning before the answer
    tps      tokens per second of generation"""
    model = model or default_model()
    known = store.model_caps(_caps_key(model))
    if known and known.get('probed') and not force:
        return known
    with _probe_lock:
        known = store.model_caps(_caps_key(model))
        if known and known.get('probed') and not force:
            return known
        found = {'tools': False, 'schema': False, 'thinking': False, 'tps': None, 'probed': time.time(), 'notes': []}
        tokens = seconds = 0.0

        def one(label, messages, **more):
            nonlocal tokens, seconds
            start = time.time()
            try:
                reply, used = chat(messages, tool='probe', model=model, max_tokens=1200, temperature=0.0, **more)
            except ExecutorError as exc:
                found['notes'].append(f'{label}: {str(exc)[:160]}')
                return None
            tokens, seconds = used['completion'], time.time() - start     # the last call: the first may include the load
            found['thinking'] = found['thinking'] or reply.thought
            return reply

        # an unforced model answers "hello": only constrained decoding gives the odd key asked here
        reply = one('schema', [{'role': 'user', 'content': 'Say hello.'}], schema=PROBE_SCHEMA)
        data = parse_json(reply.content, (dict,)) if reply else None
        found['schema'] = bool(data) and data.get('k7') in ('a', 'b')
        reply = one('tools', [{'role': 'user', 'content': 'Call the tool ping with value 7.'}], tools=[PING])
        for call in (reply.calls if reply else []):
            try:
                found['tools'] = found['tools'] or (call['name'] == 'ping' and int(json.loads(call['arguments']).get('value')) == 7)
            except (ValueError, TypeError, AttributeError):
                pass
        if seconds > 0.5 and tokens:
            found['tps'] = round(tokens / seconds, 1)
        if not found['notes']:
            del found['notes']
        store.save_model_caps(_caps_key(model), found)
        return found


def caps(model=''):
    return probe(model)
