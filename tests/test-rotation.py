#!/usr/bin/env python3
"""`flowkit.rotate()`: any element's `props.rotation`, in degrees.

Repo-only. flowkit is imported from a temporary copy, so nothing writes a `__pycache__` into
`references/`, and the shipped checker runs as a subprocess.

    HELPER  -- rotate() writes a number of degrees on a text and on a stack with children, and
               returns the same node; 0 removes it; a non-number, a bool, NaN or infinity raises;
               a non-element raises
    SILENT  -- verify-config.py says nothing new about a rotated text and a rotated stack

Usage: python3 tests/test-rotation.py    # 0 all pass, 1 a case regressed
"""
import importlib.util, json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFS = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
VERIFY = os.path.join(REFS, 'verify-config.py')
QUIZ = os.path.join(ROOT, 'tests', 'fixtures', 'onboarding-quiz-paywall.json')
STACK = 'el_BmIBa16w7n'   # a card stack on the quiz's first screen

fails = []


def check(name, ok, detail=''):
    print(f'{"ok  " if ok else "FAIL"}  {name}' + (f'  -- {detail}' if detail and not ok else ''))
    if not ok:
        fails.append(name)


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


def findings(doc):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'c.json')
        json.dump(doc, open(path, 'w'))
        out = subprocess.run([sys.executable, '-B', VERIFY, path], capture_output=True, text=True)
    return {l for l in (out.stdout + out.stderr).splitlines() if l.strip()}


tmp = tempfile.mkdtemp()
try:
    for f in os.listdir(REFS):
        if f.endswith('.py'):
            shutil.copy(os.path.join(REFS, f), tmp)
    for f in ('component-catalog.json',):
        if os.path.exists(os.path.join(REFS, f)):
            shutil.copy(os.path.join(REFS, f), tmp)
    sys.path.insert(0, tmp)
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('flowkit', os.path.join(tmp, 'flowkit.py'))
    fk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fk)

    t = fk.text('NEW')
    check('rotate() returns the same node', fk.rotate(t, -8) is t)
    check('rotate() writes props.rotation in degrees', t['props'].get('rotation') == -8)
    fk.rotate(t, 0)
    check('rotate(0) removes the rotation', 'rotation' not in t['props'])
    s = fk.stack([fk.text('a'), fk.text('b')])
    fk.rotate(s, 12.5)
    check('rotate() tilts a stack that holds children', s['props'].get('rotation') == 12.5)
    for bad in ('8', True, None, float('nan'), float('inf')):
        check(f'rotate(degrees={bad!r}) raises', raises(lambda: fk.rotate(fk.text('x'), bad), ValueError))
    check('rotate() on a non-element raises', raises(lambda: fk.rotate({'id': 'x'}, 5), TypeError))

    base = json.load(open(QUIZ))
    base = base.get('config', base) if 'screens' not in base else base
    before = findings(base)
    doc = json.loads(json.dumps(base))
    for scr in doc['screens']:
        m = scr['elements']['map']
        if STACK in m:
            m[STACK]['props']['rotation'] = 6
        for e in m.values():
            if e.get('type') == 'text':
                e['props']['rotation'] = -4
                break
    check('verify-config.py: a rotated text and stack add no finding',
          findings(doc) == before, str(findings(doc) - before))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f'\n{len(fails)} failure(s)' if fails else '\nall pass')
sys.exit(1 if fails else 0)
