#!/usr/bin/env python3
"""Calibration for verify-config.py's warnings on a capped column: a `fill` width with a `max`.

Publishing writes `{type: fill, max: N}` as the size `{min: 0, max: N}`, read from the transformer's
source. iOS gives that box the width it is offered, up to N, whatever its children (device-checked
on an iPad and an iPhone). Android sizes it with `widthIn(0, N)`, which hugs the content inside the
range (read from the SDK source), so it reaches N only through a child whose width is a plain fill.
And only a parent with `alignH: center` puts the column in the middle of a wider screen.

    FIRES   -- a capped column whose children are all hug (the CTA, its label hug)
    FIRES   -- a capped column inside a start-aligned screen root, and a start-aligned stack
    SILENT  -- a capped column with a fill child in a centred parent; a plain fill; a fill with min
    SILENT  -- all real exports

Usage: python3 tests/test-capped-column.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')
FLOW = os.path.join(ROOT, 'tests', 'fixtures', 'onboarding-permission-primer.json')
CHILD, ALIGN = 'and no child whose width is fill', 'it sits at that side'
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
    return [l for l in r.stdout.splitlines() if CHILD in l or ALIGN in l]


def edit(fn):
    doc = copy.deepcopy(base)
    s = doc['screens'][0]
    fn(s, s['elements']['map'])
    return doc


CAP = {'type': 'fill', 'max': 560}
base = json.load(open(FLOW))
# scr_welcome: root alignH start; el_021S the content column (a fill text child); el_024S the
# footer (alignH center); el_023S its button, whose only child el_022T is a hug label.
check('fixture setup: the real export is silent', not hits(base))


def good(s, m):
    s['props']['layout']['alignH'] = 'center'
    m['el_021S']['props']['width'] = dict(CAP)


check('SILENT on a capped column with a fill child in a centred screen', not hits(edit(good)))

got = hits(edit(lambda s, m: m['el_021S']['props'].update(width=dict(CAP))))
check('FIRES on a capped column in a start-aligned screen, naming it and the screen',
      len(got) == 1 and 'el_021S' in got[0] and 'the screen' in got[0] and ALIGN in got[0], got)


def nested(s, m):
    good(s, m)
    m['el_021S']['props']['width'] = {'type': 'fill'}
    m['el_020S']['props']['width'] = dict(CAP)        # inside el_021S, alignH start


got = hits(edit(nested))
check('FIRES on a capped column inside a start-aligned stack, naming the parent',
      len(got) == 1 and 'el_020S' in got[0] and 'inside el_021S' in got[0], got)


def button(s, m):
    good(s, m)
    m['el_023S']['props']['width'] = dict(CAP)        # footer alignH center, label hug


got = hits(edit(button))
check('FIRES on a capped button whose only child is a hug label, naming the button',
      len(got) == 1 and 'el_023S' in got[0] and CHILD in got[0], got)


def button_fixed(s, m):
    button(s, m)
    m['el_022T']['props']['width'] = {'type': 'fill'}


check('SILENT once the label fills the button', not hits(edit(button_fixed)))


def capped_child(s, m):
    good(s, m)
    m['el_001T']['props']['width'] = dict(CAP)        # the column's one fill child, capped too
    for k in ('el_020S',):
        m[k]['props']['width'] = {'type': 'hug'}


got = hits(edit(capped_child))
check('a capped child does not count as the fill child',
      any('el_021S' in l and CHILD in l for l in got), got)

for name, size in (('a plain fill', {'type': 'fill'}),
                   ('a fill with a min only', {'type': 'fill', 'min': 80}),
                   ('a fixed width', {'type': 'fixed', 'value': 300})):
    doc = edit(lambda s, m, size=size: m['el_023S']['props'].update(width=size))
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
