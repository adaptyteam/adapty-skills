#!/usr/bin/env python3
"""Calibration for the gradient text colour: `verify-config.py` and `flowkit.text_gradient()`.

Repo-only. Runs the shipped checker as a subprocess, so nothing writes a `__pycache__` into
`references/`; flowkit is imported from a temporary copy for the same reason.

A `text` element's own `color` (props and a state override) may be a linear gradient,
`{type: gradient, angle, stops: [{color, position}]}`, which the glyphs mask. Publishing draws it
only when `angle` is a number and every stop has a numeric `position` and a colour; otherwise it
warns `text_gradient_not_drawn` and the text has no colour of its own. Every other colour
position (a span, a timer, an icon) still takes one colour.

    FIRES   -- a gradient in an icon colour and in a rich-text span; a text gradient with no
               stops, no numeric angle, or a stop with no numeric position; a theme colour
               entry inside a text gradient's stop
    WARNS   -- a text gradient stop with an alpha; a gradient text whose worst stop vanishes
               against the screen
    SILENT  -- a valid text gradient in props.color and in propsByState.selected.color of a
               real export (colour-shape, undrawn and alpha findings all absent); a gradient
               text whose stops all read against the screen; every real export
    HELPER  -- text(gradient=text_gradient(...)) writes the shape the checker accepts; it raises
               on a stop alpha, one stop, both color_id and gradient; on_selected(color=...)
               takes a text gradient on a text and raises on another element

Usage: python3 tests/test-text-gradient.py    # 0 all pass, 1 a case regressed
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
UNDRAWN = re.compile(r'gradient text colour\(s\) are not drawn')
ALPHA = re.compile(r'a text gradient is drawn opaque')
LEGIBLE = re.compile(r"the worst stop of the text's own gradient")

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
THEME_ENTRY = {'id': 'gray-800'}
TEXT = 'el_0TmKwWPBxP'           # a text on the quiz's first screen
ICON = 'el_3YpqPH3dze'           # an icon in the quiz
SELECTED_TEXT = 'el_3eNsJZL6zo'  # a text with propsByState.selected.color in the comparison


def with_text_color(path, eid, value, where='props'):
    d = copy.deepcopy(load(path))
    e, _ = element(d, eid)
    if where == 'props':
        e['props']['color'] = value
    else:
        e['propsByState']['selected']['color'] = value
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


print('FIRES where a gradient is not a colour, or a text gradient is not drawn:')
d = copy.deepcopy(load(QUIZ))
element(d, ICON)[0]['props']['icon']['color'] = GOOD
fires('a gradient in an icon colour', d, SHAPE, f'{ICON} props.icon.color', 'only a `text` element')


def span_gradient():
    d = copy.deepcopy(load(QUIZ))
    ref = element(d, TEXT)[0]['props']['content']
    entry = d['localization']['content'][ref['_lid']]

    def walk(o):
        if isinstance(o, dict):
            if o.get('type') == 'text' and 'text' in o:
                o.setdefault('attrs', {})['color'] = GOOD
                return True
            return any(walk(v) for v in o.values())
        if isinstance(o, list):
            return any(walk(v) for v in o)
        return False
    assert walk(entry['values']), 'fixture text has no text node'
    return d


fires('a gradient in a rich-text span colour', span_gradient(), SHAPE,
      f'{TEXT} props.content', 'its own `text`')
fires('a text gradient with no stops', with_text_color(QUIZ, TEXT, {**GOOD, 'stops': []}),
      UNDRAWN, f'{TEXT} props.color has no stops')
no_angle = copy.deepcopy(GOOD)
del no_angle['angle']
fires('a text gradient with no angle', with_text_color(QUIZ, TEXT, no_angle), UNDRAWN,
      'needs a numeric `angle`')
no_pos = copy.deepcopy(GOOD)
del no_pos['stops'][1]['position']
fires('a text gradient stop with no position', with_text_color(QUIZ, TEXT, no_pos), UNDRAWN,
      'stop 1 needs a numeric `position`')
fires('the same in a selected state', with_text_color(COMPARISON, SELECTED_TEXT,
                                                       {**GOOD, 'stops': []}, 'state'),
      UNDRAWN, f'{SELECTED_TEXT} propsByState.selected.color has no stops')
bad_stop = copy.deepcopy(GOOD)
bad_stop['stops'][0]['color'] = THEME_ENTRY
fires('a theme colour entry in a text gradient stop', with_text_color(QUIZ, TEXT, bad_stop),
      SHAPE, f'{TEXT} props.color.stops[0].color', 'is a theme colour entry')

print()
print('WARNS:')
out, _ = run(with_text_color(QUIZ, TEXT, grad(('#7F00FF', 0, None), ('#E100FF', 1, 40))))
check('a stop with an alpha', bool(lines(out, ALPHA)) and f'{TEXT} props.color' in out,
      out[-600:])
# A stop on a layered style is dropped from the gradient, as in a fill gradient: the
# unresolved-stop warning, not the "text bound to a style with no solid layer" error, which is
# about a text's own colour.
d = with_text_color(QUIZ, TEXT, {**GOOD, 'stops': [
    {'color': {'type': 'color-style', 'colorId': 'fb_layered'}, 'position': 0},
    GOOD['stops'][1]]})
d['theme']['colors'].append({'id': 'fb_layered', 'name': 'Layered', 'light': [GOOD], 'dark': [GOOD]})
out, code = run(d)
check('a stop on a layered style warns that it is dropped, and is no transparent-text error',
      'unresolved_gradient_stop_color' in out and 'draws fully TRANSPARENT' not in out, out[-900:])


def on_white(value):
    """The quiz's first text on a screen whose fill is forced to plain white."""
    d = copy.deepcopy(load(QUIZ))
    e, s = element(d, TEXT)
    e['props']['color'] = value
    s['props']['fill'] = [{'type': 'color', 'color': {'type': 'hex', 'hex': '#FFFFFF'}}]
    return d


out, _ = run(on_white(grad(('#7F00FF', 0, None), ('#FFF6D5', 1, None))))
check('a gradient text whose last stop vanishes on white', bool(lines(out, LEGIBLE)), out[-800:])
silent_on('a gradient text whose stops all read on white',
          on_white(grad(('#7F00FF', 0, None), ('#C2185B', 1, None))), LEGIBLE)

print()
print('SILENT on a valid text gradient, and on every real export:')
silent_on('a valid gradient in props.color', with_text_color(QUIZ, TEXT, GOOD), SHAPE, UNDRAWN, ALPHA)
silent_on('a valid gradient in propsByState.selected.color',
          with_text_color(COMPARISON, SELECTED_TEXT, GOOD, 'state'), SHAPE, UNDRAWN, ALPHA)
style_stop = copy.deepcopy(GOOD)
style_stop['stops'][0]['color'] = {'type': 'color-style',
                                   'colorId': load(QUIZ)['theme']['colors'][0]['id']}
silent_on('a valid gradient with a theme colour stop', with_text_color(QUIZ, TEXT, style_stop),
          SHAPE, UNDRAWN)
for path in sorted(glob.glob(os.path.join(CORPUS, '*.json')) + glob.glob(os.path.join(RAW, '*.json'))):
    doc = load(path)
    if isinstance(doc, dict) and 'screens' in doc:
        silent_on(os.path.basename(path), doc, UNDRAWN, ALPHA, LEGIBLE)

print()
print('HELPER:')
tmp = tempfile.mkdtemp()
try:
    shutil.copy(os.path.join(REFS, 'flowkit.py'), tmp)
    for name in os.listdir(REFS):
        if name.endswith('.py') and name != 'flowkit.py':
            shutil.copy(os.path.join(REFS, name), tmp)
    sys.path.insert(0, tmp)
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('flowkit', os.path.join(tmp, 'flowkit.py'))
    fk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fk)

    g = fk.text_gradient(90, ('#FF5F6D', 0), ('#FFC371', 1))
    t = fk.text('Go Premium', preset='h1', gradient=g)
    check('text(gradient=...) writes the gradient as props.color',
          t['props']['color'] == {'type': 'gradient', 'angle': 90, 'stops': [
              {'color': {'type': 'hex', 'hex': '#FF5F6D'}, 'position': 0},
              {'color': {'type': 'hex', 'hex': '#FFC371'}, 'position': 1}]}, t['props'].get('color'))
    t2 = fk.text('Go Premium', gradient=fk.gradient(90, ('#FF5F6D', 0), ('#FFC371', 1)))
    check('text(gradient=gradient(...)) takes the fill helper too', t2['props']['color'] == g)

    def raises(name, fn, exc, fragment):
        try:
            fn()
        except exc as e:
            check(name, fragment in str(e), str(e))
            return
        check(name, False, 'did not raise')

    raises('a stop alpha raises', lambda: fk.text_gradient(90, ('#FF5F6D', 0, 40), ('#FFC371', 1)),
           ValueError, 'drawn opaque')
    raises('a gradient() stop alpha raises in text()',
           lambda: fk.text('x', gradient=fk.gradient(90, ('#FF5F6D', 0, 40), ('#FFC371', 1))),
           ValueError, 'drawn opaque')
    raises('one stop raises', lambda: fk.text_gradient(90, ('#FF5F6D', 0)), ValueError,
           'two stops')
    raises('color_id and gradient raise', lambda: fk.text('x', color_id='ink', gradient=g),
           TypeError, 'not both')
    sel = fk.on_selected(fk.text('Yearly', color_id='ink'), color=g)
    check('on_selected(color=text_gradient(...)) on a text', sel['propsByState']['selected']['color'] == g)
    raises('on_selected(color=gradient) on a stack raises',
           lambda: fk.on_selected(fk.stack([]), color=g), ValueError, 'only a `text`')

    # The helper's output passes the checker inside a real export.
    silent_on('the helper\'s output in a real export', with_text_color(QUIZ, TEXT, g),
              SHAPE, UNDRAWN, ALPHA)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print()
if fails:
    print(f'{len(fails)} case(s) FAILED:')
    for f in fails:
        print(f'  - {f}')
    sys.exit(1)
print('all cases pass')
