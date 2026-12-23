"""verify-config.py's checks on negative margins a phone does not follow, both directions.

Repo-only. Runs the shipped script as a subprocess. The render pulls neighbours together by any
negative margin; publishing drops a negative margin.bottom, and turns a negative margin.top into an
offset that shortens the element's box only in a column and only for a fixed height. The checks warn
on that mechanism wherever it applies, not on a guess about what follows. Every tracked export must
stay silent; each shape below must fire or stay silent as named (the shapes a device comparison
measured: a centred or end-aligned fixed parent, a filled card that hugs, a row).
"""
import copy, glob, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(VERIFY))
import flowkit as fk  # noqa: E402

fails = []
BOTTOM, TOP = 'margin.bottom', 'margin.top'


def run(doc):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(doc, f)
    r = subprocess.run([sys.executable, VERIFY, f.name], capture_output=True, text=True)
    os.unlink(f.name)
    if r.returncode == 2:
        raise RuntimeError(r.stdout + r.stderr)
    return r.stdout


def check(name, ok, detail=''):
    print(('  ok    ' if ok else '  FAIL  ') + name + ('' if ok else f'  {detail}'))
    if not ok:
        fails.append(name)


def doc(*nodes, components=None):
    d = fk.config(screens=[fk.screen('scr_m', list(nodes), caption='Margins')],
                  colors=[('ink', 'Ink', '#111111', '#EEEEEE')],
                  typography=[('body', 'Body', 17, 'regular')])
    if components:
        d['components'] = components
    return d


def text(s, **kw):
    return fk.text(s, color_id='ink', **kw)


def has(out, words, eid=None):
    return any(words in l and (eid is None or f'/{eid}:' in l) for l in out.splitlines())


print('tracked exports:')
for path in sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures*', '**', '*.json'), recursive=True)):
    d = json.load(open(path))
    d = d.get('config', d) if isinstance(d, dict) else d
    if not isinstance(d, dict) or 'screens' not in d:
        continue
    out = run(d)
    check(f'{os.path.basename(path)} stays silent', not has(out, BOTTOM) and not has(out, TOP))

print('\nnegative margin.bottom (publishing always drops it):')
t = text('Title', margin={'bottom': -24}, node_id='el_title')
out = run(doc(t, text('Subtitle')))
check('fires on a text', has(out, BOTTOM, 'el_title'), out)
t = text('Title', node_id='el_title')
t['propsByState'] = {'selected': {'margin': {'bottom': -8}}}
check('fires in a state override', has(run(doc(t, text('Next'))), BOTTOM, 'el_title'))
check('silent on a positive bottom', not has(run(doc(text('A', margin={'bottom': 8}), text('B'))), BOTTOM))
comp = {'cmp_a': {'map': {'el_c1': {'id': 'el_c1', 'type': 'text', 'props': {
    'content': 'x', 'margin': {'bottom': -5}}, 'states': []}}, 'hierarchy': {'id': 'root', 'children': [{'id': 'el_c1'}]}}}
check('fires in a global component', has(run(doc(text('A'), components=comp)), BOTTOM, 'el_c1'))
last = text('Last', margin={'bottom': -40}, node_id='el_last')
centred = fk.stack([text('First'), last], fixed_h=200, align_v='center')
check('fires on the last child of a centred fixed-height block', has(run(doc(centred)), BOTTOM, 'el_last'))
ab = fk.stack([text('Badge')], fixed_w=40, fixed_h=20, position=fk.absolute(top=0, left=0),
              margin={'bottom': -4}, node_id='el_badge')
check('silent on an absolute element', not has(run(doc(text('Head'), ab, text('After'))), BOTTOM))

print('\nnegative margin.top:')
pull = text('Pulled', margin={'top': -18}, node_id='el_pull')
check('fires on a hug text in a column', has(run(doc(text('Head'), pull, fk.stack([text('Go')], fixed_h=56))), TOP, 'el_pull'))
last = text('Last', margin={'top': -24}, node_id='el_last')
ended = fk.stack([text('First'), last], fixed_h=200, align_v='end')
check('fires on the last child of an end-aligned fixed-height block', has(run(doc(ended)), TOP, 'el_last'))
inner = text('Inner', margin={'top': -18}, node_id='el_inner')
card = fk.stack([text('Line'), inner], fill_=fk.fill('ink'), padding=fk.pad(8, 8, 8, 8))
check('fires on the last child of a filled card that hugs', has(run(doc(card)), TOP, 'el_inner'))
box = fk.stack([text('Tall')], fixed_w=60, fixed_h=60, margin={'top': -20}, node_id='el_box')
row = fk.stack([box, text('Label')], direction='horizontal')
check('fires on a fixed-height box in a row (no shrink across a row)', has(run(doc(row, text('After'))), TOP, 'el_box'))
fixed = fk.stack([text('Line')], fixed_h=80, margin={'top': -30}, node_id='el_fixed')
check('silent on a fixed height in a column', not has(run(doc(text('Head'), fixed, text('After'))), TOP))
fill = fk.stack([text('Fill')], height='fill', margin={'top': -20}, node_id='el_fill')
col = fk.stack([text('Head'), fill], fixed_h=300)
check('silent on a fill height in a column', not has(run(doc(col, text('After'))), TOP))
ab = fk.stack([text('Badge')], fixed_w=40, fixed_h=20, position=fk.absolute(top=0, left=0), margin={'top': -6})
check('silent on an absolute element', not has(run(doc(text('Head'), ab, text('After'))), TOP))
foot = fk.footer([fk.stack([text('Go')], fixed_h=56)], fill_=fk.fill('ink'))
foot['props']['margin'] = {'top': -10}
check('silent on a footer', not has(run(doc(text('Head'), foot)), TOP))

print('\nan element without an id:')
d = doc(text('Pulled', margin={'top': -18}, node_id='el_p'), text('After'))
for scr in d['screens']:
    scr['elements']['map'].get('el_p', {}).pop('id', None)
try:
    run(d)
    check('the checker does not crash', True)
except RuntimeError as err:
    check('the checker does not crash', False, str(err)[-300:])

print()
print(f'{len(fails)} failure(s): ' + ', '.join(fails) if fails else 'all checks passed')
sys.exit(1 if fails else 0)
