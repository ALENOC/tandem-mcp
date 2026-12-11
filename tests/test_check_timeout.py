"""Slow checks fail fast: check_seconds sets the limit of each verify command, a check that times out before the
work refuses the contract, run() refuses a verify command that would only time out, and an allow_run pattern
holding && or ; (which never matches) is refused at delegate."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ['TANDEM_HOME'] = tempfile.mkdtemp()
os.environ['TANDEM_STRICT'] = '0'
os.environ['TANDEM_WEB_CHECK'] = '0'
from tandem_mcp import agent, sandbox, store  # noqa: E402


def mk(verify, check_seconds=0, max_seconds=0, allow_run=None):
    root = Path(tempfile.mkdtemp())
    ws = sandbox.Workspace(root, ['out.txt'], allow_run or ['^sleep '])
    job, folder = store.new_job('delegate')
    task = agent.Task(job, folder, 'write out.txt', ws, verify, 10, 2, '', '', True, max_seconds,
                      unjailed_checks=True, check_seconds=check_seconds)
    task._save('running', '', [])
    return task


def test_check_seconds_default_and_cap():
    assert mk(['true']).check_seconds == agent.check_timeout_default() == 900
    assert mk(['true'], check_seconds=1200).check_seconds == 1200
    assert mk(['true'], check_seconds=5000, max_seconds=3600).check_seconds == 3600


def test_baseline_timeout_refuses_contract():
    task = mk(['sleep 5'], check_seconds=1)
    try:
        task.opening()
    except sandbox.SandboxError as exc:
        msg = str(exc)
        assert 'contract refused before any work' in msg and '`sleep 5`' in msg and 'check_seconds' in msg, msg
    else:
        raise AssertionError('a check that times out before the work must refuse the contract')
    assert task.before[0]['timed_out'] == 1.0


def test_failing_check_within_limit_is_not_refused():
    task = mk(['false'], check_seconds=5)
    task.opening()
    assert task.before[0]['exit'] == 1 and 'timed_out' not in task.before[0]


def test_run_refuses_verify_command_slower_than_run_limit():
    task = mk(['sleep 5'])
    task.before = [{'command': 'sleep 5', 'exit': 1, 'seconds': 1000.0}]
    msg = task._check_too_slow_to_run('sleep  5')
    assert msg.startswith('not run:') and 'call finish' in msg, msg
    task.before = [{'command': 'sleep 5', 'exit': 1, 'seconds': 2.0}]
    assert task._check_too_slow_to_run('sleep 5') == ''
    assert task._check_too_slow_to_run('sleep 1') == ''


def test_chained_allow_run_patterns_refused():
    assert sandbox.chained_patterns(['^cd x/scripts && ', '^python3 -c ', '[^;]+', r'a\;b', '^grep ']) == \
        ['^cd x/scripts && ']
    try:
        sandbox.check_allow_run(['^grep ', '^cd x; '])
    except sandbox.SandboxError as exc:
        assert "'^cd x; '" in str(exc)
    else:
        raise AssertionError('a pattern with ; must be refused')
    sandbox.check_allow_run(['^grep ', '^python3\\b'])


if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
    print(f'test_check_timeout: {len(tests)} checks, 0 failures')
