"""verify-config.py's checks on negative margins a phone does not follow, both directions.

Repo-only. Runs the shipped script as a subprocess. The render pulls neighbours together by any
negative margin; publishing drops a negative margin.bottom, and turns a negative margin.top into an
offset that shortens the element's wrapper only when its height is fixed. Every tracked export must
stay silent; each shape below must fire or stay silent as named.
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

print('\nnegative margin.bottom:')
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

print('\nnegative margin.top:')
pull = text('Pulled', margin={'top': -18}, node_id='el_pull')
btn = fk.stack([text('Go')], fixed_h=56, node_id='el_btn')
check('fires on a hug text with content after it', has(run(doc(text('Head'), pull, btn)), TOP, 'el_pull'))
last = text('Pulled', margin={'top': -18}, node_id='el_pull')
check('silent with nothing after it', not has(run(doc(text('Head'), last)), TOP))
fixed = fk.stack([text('Line')], fixed_h=80, margin={'top': -30}, node_id='el_fixed')
check('silent on a fixed-height element', not has(run(doc(text('Head'), fixed, text('After'))), TOP))
inner = text('Pulled', margin={'top': -18}, node_id='el_inner')
block = fk.stack([text('Line'), inner], fixed_h=120, node_id='el_block')
check('silent when a fixed-height parent ends the flow', not has(run(doc(block, text('After'))), TOP))
inner = text('Pulled', margin={'top': -18}, node_id='el_inner')
hug = fk.stack([text('Line'), inner], node_id='el_hug')
check('fires through a hug parent with content after it', has(run(doc(hug, text('After'))), TOP, 'el_inner'))
ab = fk.stack([text('Badge')], fixed_w=40, fixed_h=20, position=fk.absolute(top=0, left=0), node_id='el_abs')
check('silent when only an absolute sibling follows', not has(run(doc(text('Head'), text('Pulled', margin={'top': -18}), ab)), TOP))
foot = fk.footer([fk.stack([text('Go')], fixed_h=56)], fill_=fk.fill('ink'))
check('silent when only the footer follows', not has(run(doc(text('Head'), text('Pulled', margin={'top': -18}), foot)), TOP))
row = fk.stack([text('Label', margin={'top': -2}, node_id='el_lab'), text('Icon')], direction='horizontal')
check('silent when only a sibling in the same row follows', not has(run(doc(text('Head'), row)), TOP))
row = fk.stack([text('Label', margin={'top': -2}, node_id='el_lab'), text('Icon')], direction='horizontal')
btn = fk.stack([text('Go')], fixed_h=56)
check('fires through a row with content after the row', has(run(doc(text('Head'), row, btn)), TOP, 'el_lab'))
comp = {'cmp_t': {'map': {'el_ct': {'id': 'el_ct', 'type': 'text', 'props': {
    'content': 'x', 'margin': {'top': -6}}, 'states': []}}, 'hierarchy': {'id': 'root', 'children': [{'id': 'el_ct'}]}}}
check('fires at the end of a global component', has(run(doc(text('A'), components=comp)), TOP, 'el_ct'))

print('\nnegative margin.bottom, where nothing is pulled:')
ab = fk.stack([text('Badge')], fixed_w=40, fixed_h=20, position=fk.absolute(top=0, left=0),
              margin={'bottom': -4}, node_id='el_badge')
check('silent on an absolute badge', not has(run(doc(text('Head'), ab, text('After'))), BOTTOM))
block = fk.stack([text('Line'), text('Last', margin={'bottom': -8}, node_id='el_last')], fixed_h=120)
check('silent on the last child of a fixed-height block', not has(run(doc(block, text('After'))), BOTTOM))
row = fk.stack([text('Left', margin={'bottom': -8}, node_id='el_left'), text('Right')], direction='horizontal')
check('silent when only a sibling in the same row follows', not has(run(doc(text('Head'), row)), BOTTOM))
check('silent with nothing after it', not has(run(doc(text('Head'), text('End', margin={'bottom': -8}))), BOTTOM))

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
