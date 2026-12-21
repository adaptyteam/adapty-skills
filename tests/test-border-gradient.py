#!/usr/bin/env python3
"""Calibration for the gradient border colour: `verify-config.py` and `flowkit.border()`.

Repo-only. Runs the shipped checker as a subprocess, so nothing writes a `__pycache__` into
`references/`; flowkit is imported from a temporary copy for the same reason.

Any element's `border.color` (props and a state override) may be a linear gradient,
`{type: gradient, angle, stops: [{color, position}]}`, drawn round the element with its stops'
alpha. Publishing draws it only when `angle` is a number and every stop has a numeric `position`
and a colour, and at least one stop colour can be read; otherwise it warns
`border_gradient_not_drawn` and the element has no border.

    FIRES   -- a border gradient with no stops, no numeric angle, a stop with no numeric position
               or no colour, no stop colour publishing can read; the same in a selected state and
               on an input; a gradient in a colour position next to the border (a shadow)
    WARNS   -- a key the schema refuses on the gradient
    SILENT  -- a valid border gradient on a plan card, in its selected state and on an input,
               with a stop alpha (drawn, so no warning) and a theme colour stop; every real export
    HELPER  -- border() and stack/_input/number_picker(border=gradient(...)) write the shape the
               checker accepts; they raise on one stop, a non-number angle, a hex dict and a whole
               border passed as border=; on_selected(border=...) takes a gradient border

Usage: python3 tests/test-border-gradient.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, importlib.util, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFS = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
VERIFY = os.path.join(REFS, 'verify-config.py')
CORPUS = os.path.join(ROOT, 'tests', 'fixtures')
RAW = os.path.join(ROOT, 'tests', 'fixtures-raw')
QUIZ = os.path.join(CORPUS, 'onboarding-quiz-paywall.json')
COMPARISON = os.path.join(CORPUS, 'comparison-paywall.json')

SHAPE = re.compile(r'colour value\(s\) are not a valid colour')
UNDRAWN = re.compile(r'gradient border colour\(s\) are not drawn')
TEXT_UNDRAWN = re.compile(r'gradient text colour\(s\) are not drawn')
ALPHA = re.compile(r'a text gradient is drawn opaque')
EXTRA = re.compile(r'holds only `type`')

CARD = 'el_DtR1jkQi8C'    # a plan card with a border and a selected border, in the comparison
INPUT = 'el_iQi8QWgbOM'   # a text input with a border, in the quiz

fails = []


def load(path):
    d = json.load(open(path))
    return d.get('config', d) if 'screens' not in d else d


def element(d, eid):
    for s in d['screens']:
        if eid in s['elements']['map']:
            return s['elements']['map'][eid], s
    raise KeyError(eid)


def run(doc):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'c.json')
        json.dump(doc, open(path, 'w'))
        r = subprocess.run([sys.executable, VERIFY, path], capture_output=True, text=True)
    if 'Traceback' in r.stderr or 'CHECKER ERROR' in r.stdout:
        raise AssertionError(f'verify-config.py crashed:\n{r.stdout}\n{r.stderr}')
    return r.stdout, r.returncode


def lines(out, rx):
    return [ln.strip() for ln in out.splitlines() if rx.search(ln)]


def check(name, ok, detail=''):
    print(f'  {"ok  " if ok else "FAIL"}  {name}')
    if not ok:
        fails.append(f'{name}: {detail}')


def grad(*stops, angle=90):
    return {'type': 'gradient', 'angle': angle,
            'stops': [{'color': {'type': 'hex', 'hex': h, **({'opacity': a} if a is not None else {})},
                       'position': p} for h, p, a in stops]}


GOOD = grad(('#7F00FF', 0, None), ('#E100FF', 1, None))


def with_border(path, eid, value, where='props'):
    d = copy.deepcopy(load(path))
    e, _ = element(d, eid)
    target = e['props'] if where == 'props' else e['propsByState']['selected']
    target['border'] = {**target['border'], 'color': value}
    return d


def fires(name, doc, rx, *fragments):
    out, code = run(doc)
    hits = ' '.join(lines(out, rx))
    missing = [f for f in fragments if f not in hits]
    check(name, hits and not missing and code == 1,
          f'expected {rx.pattern!r} with {missing or fragments!r} at exit 1, got exit {code}: {hits!r}')


def silent_on(name, doc, *rxs):
    out, _ = run(doc)
    hits = [h for rx in rxs for h in lines(out, rx)]
    check(name, not hits, f'expected none of {[r.pattern for r in rxs]}, got {hits!r}')


print('FIRES where a border gradient is not drawn, or a gradient is not a colour:')
fires('no stops', with_border(COMPARISON, CARD, {**GOOD, 'stops': []}), UNDRAWN,
      f'{CARD} props.border.color has no stops', 'border_gradient_not_drawn')
no_angle = copy.deepcopy(GOOD)
del no_angle['angle']
fires('no angle', with_border(COMPARISON, CARD, no_angle), UNDRAWN, 'needs a numeric `angle`')
no_pos = copy.deepcopy(GOOD)
del no_pos['stops'][1]['position']
fires('a stop with no position', with_border(COMPARISON, CARD, no_pos), UNDRAWN,
      'stop 1 needs a numeric `position`')
no_colour = copy.deepcopy(GOOD)
del no_colour['stops'][0]['color']
fires('a stop with no colour', with_border(COMPARISON, CARD, no_colour), UNDRAWN,
      'stop 0 has no `color`')
fires('every stop hex unreadable',
      with_border(COMPARISON, CARD, grad(('red', 0, None), ('blue', 1, None))), UNDRAWN,
      'no stop colour publishing can read')
fires('stops that are not a list, without a crash',
      with_border(COMPARISON, CARD, {**GOOD, 'stops': 5}), UNDRAWN, 'has no stops')
fires('the same in a selected state',
      with_border(COMPARISON, CARD, {**GOOD, 'stops': []}, 'state'), UNDRAWN,
      f'{CARD} propsByState.selected.border.color has no stops')
fires('the same on an input', with_border(QUIZ, INPUT, {**GOOD, 'stops': []}), UNDRAWN,
      f'{INPUT} props.border.color has no stops')
out, _ = run(with_border(COMPARISON, CARD, {**GOOD, 'stops': []}))
check('a border is not reported as a text', not lines(out, TEXT_UNDRAWN), out[-600:])

d = copy.deepcopy(load(COMPARISON))
e, _ = element(d, CARD)
e['props']['effects'] = [{'type': 'drop-shadow', 'enabled': True, 'x': 0, 'y': 2, 'blur': 10,
                          'spread': 0, 'color': GOOD}]
fires('a gradient in a shadow colour still refused', d, SHAPE, f'{CARD} props.effects[0].color',
      "a `border`'s `color`")

print()
print('WARNS:')
out, _ = run(with_border(COMPARISON, CARD, {**GOOD, 'opacity': 50}))
check('a key the schema refuses on the gradient', bool(lines(out, EXTRA))
      and f'{CARD} props.border.color.opacity' in out, out[-600:])

print()
print('SILENT on a valid border gradient, and on every real export:')
silent_on('a valid gradient on a plan card', with_border(COMPARISON, CARD, GOOD),
          SHAPE, UNDRAWN, ALPHA, EXTRA)
silent_on('a valid gradient in its selected state', with_border(COMPARISON, CARD, GOOD, 'state'),
          SHAPE, UNDRAWN, ALPHA, EXTRA)
silent_on('a valid gradient on an input', with_border(QUIZ, INPUT, GOOD), SHAPE, UNDRAWN)
silent_on('a stop alpha (drawn on a border, so no warning)',
          with_border(COMPARISON, CARD, grad(('#7F00FF', 0, 40), ('#E100FF80', 1, None))),
          SHAPE, UNDRAWN, ALPHA)
style_stop = copy.deepcopy(GOOD)
style_stop['stops'][0]['color'] = {'type': 'color-style',
                                   'colorId': load(COMPARISON)['theme']['colors'][0]['id']}
silent_on('a theme colour stop', with_border(COMPARISON, CARD, style_stop), SHAPE, UNDRAWN)
for path in sorted(glob.glob(os.path.join(CORPUS, '*.json')) + glob.glob(os.path.join(RAW, '*.json'))):
    doc = load(path)
    if isinstance(doc, dict) and 'screens' in doc:
        silent_on(os.path.basename(path), doc, UNDRAWN)
if not glob.glob(os.path.join(RAW, '*.json')):
    print('  (tests/fixtures-raw/ absent: the raw exports were not checked)')

print()
print('HELPER:')
tmp = tempfile.mkdtemp()
try:
    for name in os.listdir(REFS):
        if name.endswith('.py'):
            shutil.copy(os.path.join(REFS, name), tmp)
    sys.path.insert(0, tmp)
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('flowkit', os.path.join(tmp, 'flowkit.py'))
    fk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fk)

    g = fk.gradient(90, ('#FF5F6D', 0), ('#FFC371', 1, 60))
    want = g[0]
    check('border(gradient(...), 2) writes the whole border',
          fk.border(g, 2) == {'color': want, 'width': 2}, fk.border(g, 2))
    check('border(<theme colour id>) stays a colour reference',
          fk.border('line') == {'color': {'type': 'color-style', 'colorId': 'line'}, 'width': 1})
    s = fk.stack([], border=g, border_width=2)
    check('stack(border=gradient(...)) writes props.border', s['props']['border'] ==
          {'color': want, 'width': 2}, s['props'].get('border'))
    i = fk.text_input('email', border=want)
    check('an input takes the layer itself too', i['props']['border']['color'] == want)
    p = fk.number_picker('age', min=1, max=9, step=1, default=5, color_id='ink', border=g)
    check('number_picker(border=gradient(...))', p['props']['border']['color'] == want)
    sel = fk.on_selected(fk.stack([], border='line'), border=fk.border(g, 1))
    check('on_selected(border=border(gradient(...)))',
          sel['propsByState']['selected']['border'] == {'color': want, 'width': 1})

    def raises(name, fn, exc, fragment):
        try:
            fn()
        except exc as e:
            check(name, fragment in str(e), str(e))
            return
        check(name, False, 'did not raise')

    raises('one stop raises', lambda: fk.border(fk.gradient(90, ('#FF5F6D', 0))), ValueError,
           'two stops')
    raises('a string angle raises',
           lambda: fk.border({**want, 'angle': '90'}), TypeError, 'number of degrees')
    raises('a hex colour dict raises', lambda: fk.stack([], border={'type': 'hex', 'hex': '#000000'}),
           TypeError, 'not a border colour')
    raises('a whole border as border= raises', lambda: fk.stack([], border=fk.border(g)),
           TypeError, 'border_width=')
    raises('on_selected(border=<gradient>) without the width raises',
           lambda: fk.on_selected(fk.stack([]), border=g), TypeError, 'border(')

    # The helper's output passes the checker inside a real export.
    silent_on('the helper\'s output in a real export',
              with_border(COMPARISON, CARD, fk.border(g, 2)['color']), SHAPE, UNDRAWN, EXTRA)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print()
if fails:
    print(f'{len(fails)} case(s) FAILED:')
    for f in fails:
        print(f'  - {f}')
    sys.exit(1)
print('all cases pass')
