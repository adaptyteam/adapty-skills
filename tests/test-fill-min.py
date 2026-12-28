#!/usr/bin/env python3
"""Calibration for verify-config.py's warning on a `fill` size with a `min` and no `max`.

Publishing writes a plain `fill` as `fill_max` and a `fill` with only a `min` as `{min: N}`, read
from the transformer's source. Both SDKs size `{min: N}` to the content, never under N: iOS as a
frame with a minimum height only, Android as `heightIn(min)`, which it does not treat as flexible.
So the element takes none of the free space, which is what `fill` was written for.

    FIRES   -- a fill height with a min, a fill width with a min
    SILENT  -- a plain fill, a fill with min and max, a fill with max only, a hug with a min
    SILENT  -- all real exports

Usage: python3 tests/test-fill-min.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')
FLOW = os.path.join(ROOT, 'tests', 'fixtures', 'tabs-paywall.json')
NEEDLE = 'publishes as a minimum'
fails = []


def check(name, cond, detail=''):
    print(f'  {"ok   " if cond else "FAIL "} {name}')
    if not cond:
        fails.append(f'{name} {detail}'.strip())


def hits(doc):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'c.json')
        json.dump(doc, open(path, 'w'))
        r = subprocess.run([sys.executable, VERIFY, path], capture_output=True, text=True)
    if 'Traceback' in r.stderr:
        raise AssertionError(r.stderr)
    return [l for l in r.stdout.splitlines() if NEEDLE in l]


def with_size(axis, size):
    doc = copy.deepcopy(base)
    c = doc.get('config', doc)
    m = c['screens'][0]['elements']['map']
    el = next(k for k, v in m.items() if v.get('type') == 'stack')
    m[el]['props'][axis] = size
    return doc, el


base = json.load(open(FLOW))
check('fixture setup: the real export is silent', not hits(base))

doc, el = with_size('height', {'type': 'fill', 'min': 120})
got = hits(doc)
check('FIRES on a fill height with a min, naming the element', len(got) == 1 and el in got[0], got)

doc, el = with_size('width', {'type': 'fill', 'min': 80})
got = hits(doc)
check('FIRES on a fill width with a min, naming the axis', len(got) == 1 and 'width' in got[0], got)

for name, size in (('a plain fill', {'type': 'fill'}),
                   ('a fill with min and max', {'type': 'fill', 'min': 120, 'max': 300}),
                   ('a fill with max only', {'type': 'fill', 'max': 300}),
                   ('a hug with a min', {'type': 'hug', 'min': 120})):
    doc, _ = with_size('height', size)
    check(f'SILENT on {name}', not hits(doc))

print('SILENT on every real export:')
for path in sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures*', '**', '*.json'), recursive=True)):
    try:
        doc = json.load(open(path))
    except ValueError:
        continue
    c = doc.get('config', doc) if isinstance(doc, dict) else None
    if not (isinstance(c, dict) and isinstance(c.get('screens'), list)):
        continue
    check(os.path.relpath(path, ROOT), not hits(doc))

print()
if fails:
    print(f'{len(fails)} failure(s): ' + '; '.join(fails))
    sys.exit(1)
print('all checks passed')
