"""A check script kept outside the workspace stays reachable, read only, inside the jail."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tandem_mcp import sandbox


def test_outside_files_lists_only_existing_files_outside_root():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ws = tmp / 'ws'
        ws.mkdir()
        inner = ws / 'inner.sh'
        inner.write_text('true\n')
        outer = tmp / 'check.sh'
        outer.write_text('true\n')
        cmd = f'sh {outer} && sh {inner} && node --config={outer} /usr/bin/env {tmp / "missing.sh"}'
        assert sandbox.outside_files(cmd, ws) == [str(outer.resolve())]


def test_outside_check_script_runs_read_only_in_jail():
    if not sandbox.jail_available():
        print('skipped: bubblewrap not usable')
        return
    with tempfile.TemporaryDirectory(dir=Path.home()) as outer_dir, tempfile.TemporaryDirectory() as ws:
        script = Path(outer_dir) / 'check.sh'
        script.write_text('echo CHECK_OK\n')
        cmd = f'sh {script}'
        code, out = sandbox.run(cmd, ws, 30, jail=True, ro_files=sandbox.outside_files(cmd, ws))
        assert code == 0 and 'CHECK_OK' in out, (code, out)
        code, _ = sandbox.run(f'echo x > {script}', ws, 30, jail=True, ro_files=[str(script.resolve())])
        assert code != 0
        assert script.read_text() == 'echo CHECK_OK\n'


if __name__ == '__main__':
    test_outside_files_lists_only_existing_files_outside_root()
    test_outside_check_script_runs_read_only_in_jail()
    print('test_outside_check_files: 2 checks, 0 failures')
