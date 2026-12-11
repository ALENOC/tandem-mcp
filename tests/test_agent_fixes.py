"""Fixes of the review of agent.py and host_runner.py, one check each:
journal of a file a command changed first, write_file content types and surrogates, a thinking model that
answers nothing, compacted dotfiles, rg with a newline pattern, the room kept for the tool schemas, stale
acceptance and stop flag on job_continue, attach_and_wait of a missing job, targeted repair timeouts, and
checks after the deadline."""
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ['TANDEM_HOME'] = tempfile.mkdtemp()
os.environ['TANDEM_STRICT'] = '0'
os.environ['TANDEM_WEB_CHECK'] = '0'
os.environ['TANDEM_CONTEXT'] = '65536'
os.environ['TANDEM_WAIT_SECONDS'] = '0'
for name in ('TANDEM_BASE_URL', 'LM_STUDIO_BASE_URL', 'TANDEM_MODEL', 'TANDEM_REPLY_TOKENS'):
    os.environ.pop(name, None)
from fake_server import Fake  # noqa: E402
from tandem_mcp import agent, engine, host_runner, sandbox, store  # noqa: E402

PY = os.path.normpath(sys.executable)
checks = 0


def ok(cond, what):
    global checks
    assert cond, what
    checks += 1


def mk(root, allow_run=None, write_globs=None, verify=None, max_seconds=0):
    ws = sandbox.Workspace(root, write_globs, allow_run)
    job, folder = store.new_job('delegate')
    task = agent.Task(job, folder, 'goal', ws, verify or [], 10, 2, '', '', False, max_seconds)
    task._save('running', '', [])
    task.take_snapshot()
    return task


def tmp():
    return Path(tempfile.mkdtemp())


def t1_journal_after_command():
    root = tmp()
    (root / 'f.txt').write_text('orig\n')
    task = mk(root, allow_run=['.*'])
    task.call('run', {'command': f'{PY} -c "open(\'f.txt\',\'w\').write(\'by command\')"'})
    ok('f.txt' in task.touched, 'the command touched f.txt')
    task.call('write_file', {'path': 'f.txt', 'content': 'by executor\n'})
    task._save('verified', '', [])
    agent.rollback(task.job)
    ok((root / 'f.txt').read_text() == 'orig\n', f'rollback restores the pre-task bytes, got {(root / "f.txt").read_text()!r}')


def t2_write_types():
    root = tmp()
    task = mk(root)
    task.call('write_file', {'path': 'a.json', 'content': {'k': [1, 2]}})
    ok(json.loads((root / 'a.json').read_text()) == {'k': [1, 2]}, 'dict content is written as JSON')
    ok((root / 'a.json').read_text().endswith('\n'), 'newline at the end')
    task.call('write_file', {'path': 'b.json', 'content': [1, 2]})
    ok(json.loads((root / 'b.json').read_text()) == [1, 2], 'list content is written as JSON')
    (root / 'c.txt').write_text('keep')
    for bad in (None, 5):
        res = task.call('write_file', {'path': 'c.txt', 'content': bad})
        ok(res.startswith('ERROR'), f'content {bad!r} is refused: {res}')
        ok((root / 'c.txt').read_text() == 'keep', 'file untouched')


def t3_surrogate():
    root = tmp()
    (root / 'd.txt').write_text('keep')
    task = mk(root)
    try:
        task.call('write_file', {'path': 'd.txt', 'content': 'abc\ud83d'})
    except Exception:
        pass
    ok((root / 'd.txt').read_bytes() != b'', 'a lone surrogate never leaves an empty file')
    ok((root / 'd.txt').read_bytes().startswith(b'abc'), 'the text is written')


def t4_no_answer():
    fake = Fake(tools=True, schema=True)
    engine.connect(url=fake.url)
    root = tmp()
    (root / 'a.txt').write_text('x')
    empty = {'content': '', 'finish': 'stop'}
    ws = sandbox.Workspace(root, None, None)
    fake.script = [empty, empty, ('finish', {'summary': 'done'})]
    job = agent.start('Do nothing.', ws, [], 10, 1, '', '')
    agent.RUNNING[job][0].join(60)
    ok(store.read_job(job)['state'] != 'error', f'no answer does not end the job in error: {store.read_job(job)["state"]}')
    fake.script = [empty] * 8
    ws = sandbox.Workspace(root, None, None)
    job = agent.start('Do nothing.', ws, [], 10, 1, '', '')
    agent.RUNNING[job][0].join(60)
    data = store.read_job(job)
    ok(data['state'] == 'stuck', f'endless silence ends stuck, not error: {data["state"]}')
    fake.close()


def t5_dotfile_compaction():
    body = 'x' * 500
    msgs = [{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'task'},
            {'role': 'assistant', 'content': '', 'tool_calls': [
                {'id': 'c1', 'type': 'function', 'function': {'name': 'write_file',
                                                              'arguments': json.dumps({'path': '.gitignore', 'content': body})}}]},
            {'role': 'tool', 'tool_call_id': 'c1', 'content': 'written, 1 lines'},
            {'role': 'user', 'content': 'a'}, {'role': 'user', 'content': 'b'}]
    _, paths = agent._compact_messages_view(msgs)
    ok('.gitignore' in paths, f'dotfile keeps its dot: {paths}')


def t6_rg_newline():
    root = tmp()
    (root / 'a.txt').write_text('one\ntwo\n')
    old = os.environ.get('TANDEM_USE_RG')
    os.environ['TANDEM_USE_RG'] = '1'
    try:
        res = agent._search_workspace(root, 'one\ntwo')
        ok(isinstance(res, str), f'a newline pattern gives text, not {type(res).__name__}')
    finally:
        if old is None:
            os.environ.pop('TANDEM_USE_RG', None)
        else:
            os.environ['TANDEM_USE_RG'] = old


def t7_room_tools():
    root = tmp()
    task = mk(root)
    task.ctx_tokens = 20000
    task.native = True
    room = task._room([])
    ok(room <= 20000 - 512 - len(json.dumps(agent.SPEC)) // 4, f'the room leaves space for the tool schemas: {room}')


def _finished_job(root, state='verified'):
    task = mk(root, verify=[f'{PY} -c "pass"'])
    task.messages_dummy = None
    store.write_json(task.folder / 'messages.json', [{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'u'}])
    data = store.read_job(task.job)
    data.update(state=state, accepted=True, auto_accepted=True)
    store.write_job(task.job, data)
    return task


def t8_t9_resume_clears():
    fake = Fake(tools=True, schema=True)
    engine.connect(url=fake.url)
    root = tmp()
    task = _finished_job(root, 'out_of_steps')
    (task.folder / 'stop.requested').write_text('host_timeout\n')
    fake.script = [('finish', {'summary': 'ok'})]
    agent.resume(task.job, 'go on')
    thread = agent.RUNNING[task.job][0]
    thread.join(60)
    data = store.read_job(task.job)
    ok('accepted' not in data and 'auto_accepted' not in data, f'stale acceptance dropped: {data.get("accepted")}')
    ok(not (task.folder / 'stop.requested').exists(), 'stop flag removed')
    ok(data['state'] != 'stopped', f'the resumed job is not stopped at once: {data["state"]}')
    fake.close()


def t8b_host_accepted():
    root = tmp()
    task = _finished_job(root, 'out_of_steps')
    res = host_runner.run_host_managed(attach_job_id=task.job, poll_interval_s=0.05, timeout_s=10)
    ok(res.state == 'out_of_steps' and res.accepted is False, f'accepted only when verified: {res.state} {res.accepted}')


def t10_attach_missing():
    t0 = time.monotonic()
    res = host_runner.attach_and_wait('no-such-job', poll_interval_s=0.05, timeout_s=30)
    ok(time.monotonic() - t0 < 5, 'a job that does not exist ends the wait at once')
    ok(res['state'] != 'running', res['state'])


def t11_targeted_timeout():
    fake = Fake(tools=True, schema=True)
    engine.connect(url=fake.url)
    fake.script = [('finish', {'summary': 'ok'})]
    root = tmp()
    host_runner._REGRESSION_TIMEOUT_S = 1
    t0 = time.monotonic()
    res = host_runner.run_targeted_repair(goal='nothing', workspace=root, write_globs=['*.txt'], repair_checks=[],
                                          repair_constraints=[], regression_checks=['sleep 20 & sleep 20', 'true'],
                                          poll_interval_s=0.05, timeout_s=30)
    ok(time.monotonic() - t0 < 15, 'a regression check that hangs is cut at its timeout')
    ok(res['regression_passed'] is False, 'the timed out check counts as failed')
    ok(len(res['regression_checks']) == 2 and 'timeout' in str(res['regression_checks'][0]).lower(), res['regression_checks'])
    ok(res['regression_checks'][1]['passed'] is True, 'later checks still run')
    ok(res['job_id'], 'the repair result is kept')
    fake.close()


def t12_deadline_checks():
    # finish arrives with no time left: failing work ends out_of_time without a repair round
    root = tmp()
    task = mk(root, verify=[f'{PY} -c "import time; time.sleep(2.5); raise SystemExit(1)"'], max_seconds=50)

    def turn(messages):
        task.t0 -= 100                       # the deadline passes while the executor answers
        return [(None, 'finish', {'summary': 'done'})]

    task._turn = turn
    t0 = time.monotonic()
    state = task.loop([{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'u'}])
    ok(state == 'out_of_time', state)
    ok(task.repairs == 0, 'no repair round after the late finish')
    ok(time.monotonic() - t0 >= 2.4, 'the checks ran with their normal timeout, not clamped to one second')
    ok('sleep' in str(store.read_job(task.job).get('summary')), store.read_job(task.job).get('summary'))
    # passing work that arrives late still verifies
    root = tmp()
    task = mk(root, verify=[f'{PY} -c "import time; time.sleep(1.5)"'], max_seconds=50)

    def turn2(messages):
        task.t0 -= 100
        return [(None, 'finish', {'summary': 'done'})]

    task._turn = turn2
    state = task.loop([{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'u'}])
    ok(state == 'verified', state)


def t13_honest_checks():
    # the executor is told not to fake a result for a check, and to report a check that honest code cannot pass
    ok('Never fake a result' in agent.SYSTEM and 'redefine' in agent.SYSTEM, 'executor rule against faked results')
    ok('cannot\n  pass with honest code' in agent.SYSTEM and 'blocked true and name it' in agent.SYSTEM,
       'executor reports an impossible check as blocked')
    from tandem_mcp import server
    ok('numbers compared as numbers' in server.AUTONOMOUS_GUIDE and len(server.AUTONOMOUS_GUIDE) < 1100,
       'orchestrator guide asks for numeric comparisons and stays short')


for fn in [v for k, v in sorted(globals().items()) if k.startswith('t') and k[1:2].isdigit() and callable(v)]:
    try:
        fn()
        print('ok  ', fn.__name__)
    except Exception:
        print('FAIL', fn.__name__)
        traceback.print_exc(limit=3)
        checks_failed = True
        globals()['failed'] = globals().get('failed', 0) + 1
print(f'{checks} checks, {globals().get("failed", 0)} failed')
sys.exit(1 if globals().get("failed", 0) else 0)
sys.exit(1 if globals().get('failed') else 0)
