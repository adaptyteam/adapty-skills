"""A bare `adapty` or `npx` in $ADAPTY resolves through PATH before it runs.

On Windows both are `.cmd` shims, and `subprocess.run(['adapty', ...])` does not
find a `.cmd` without the shell. `shutil.which` does. These tests stand in a
`which` that answers the shim path, the way Windows does, so they fail on any
OS when a script runs the bare word.
"""
import importlib.util
import os
import pathlib
import shutil
import subprocess
import sys
import types

sys.dont_write_bytecode = True

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = {
    'reads': ROOT / 'plugin' / 'skills' / 'growth-advisor' / 'references' / 'reads.py',
    'migrate': ROOT / 'plugin' / 'skills' / 'migrate-placements' / 'references' / 'migrate.py',
    'health': ROOT / 'plugin' / 'skills' / 'health-check' / 'references' / 'health.py',
}

failures = []


def check(label, ok, detail=''):
    print(f'{"ok  " if ok else "FAIL"}  {label}' + (f'  -- {detail}' if detail and not ok else ''))
    if not ok:
        failures.append(label)


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS[name])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SHIMS = {'adapty': r'C:\npm\adapty.cmd', 'npx': r'C:\node\npx.cmd'}
calls = []


def fake_run(cmd, *a, **k):
    calls.append(list(cmd))
    return types.SimpleNamespace(returncode=0, stdout='{"data": []}', stderr='')


real_which, real_run = shutil.which, subprocess.run
shutil.which = lambda w, *a, **k: SHIMS.get(w)
subprocess.run = fake_run
try:
    reads = load('reads')
    migrate = load('migrate')

    calls.clear()
    reads.run_read('adapty', ['apps', 'list'])
    check('reads.py: a bare `adapty` runs the shim that PATH resolves',
          calls and calls[-1][0] == SHIMS['adapty'], str(calls[-1:]))

    calls.clear()
    reads.argv('npx --yes adapty@latest')
    check('reads.py: the npx form starts the npx shim',
          calls and calls[0][0] == SHIMS['npx'], str(calls[:1]))

    calls.clear()
    reads.run_read('/opt/adapty/bin/adapty', ['apps', 'list'])
    check('reads.py: a word `which` does not know stays as given',
          calls and calls[-1][0] == '/opt/adapty/bin/adapty', str(calls[-1:]))

    calls.clear()
    migrate.cli_json('adapty', ['placements', 'list'])
    check('migrate.py: a bare `adapty` runs the shim that PATH resolves',
          calls and calls[-1][0] == SHIMS['adapty'], str(calls[-1:]))

    # A full Windows path in $ADAPTY keeps its backslashes: a POSIX split would start `C:npmadapty.cmd`.
    win = r'C:\Users\me\AppData\Roaming\npm\adapty.cmd'
    health = load('health')
    real_name = os.name
    os.name = 'nt'
    try:
        calls.clear()
        reads.run_read(win, ['apps', 'list'])
        check('reads.py: a Windows path in $ADAPTY keeps its backslashes',
              calls and calls[-1][0] == win, str(calls[-1:]))
        calls.clear()
        migrate.cli_json(f'"{win}"', ['placements', 'list'])
        check('migrate.py: a quoted Windows path in $ADAPTY runs as that path',
              calls and calls[-1][0] == win, str(calls[-1:]))
        check('health.py: a Windows path in $ADAPTY keeps its backslashes',
              health.argv(win)[:1] == [win], str(health.argv(win)))
    finally:
        os.name = real_name
finally:
    shutil.which, subprocess.run = real_which, real_run

print(f'{len(failures)} failure(s)' if failures else 'all checks passed')
sys.exit(1 if failures else 0)
