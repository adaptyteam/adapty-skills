#!/usr/bin/env python3
"""Calibration for the media fade: `verify-config.py` and `flowkit.media_fade()`.

Repo-only. Runs the shipped checker as a subprocess, so nothing writes a `__pycache__` into
`references/`; flowkit is imported from a temporary copy for the same reason.

An `image` or a `video` may carry `props.fade = {edge: top|bottom|left|right, length: 1..100}`:
the element turns transparent toward that edge (SDK 4.4+; an older SDK shows it whole).
Publishing skips a fade it cannot read, and a drop shadow on a faded element is not drawn
(`drop_shadow_under_fade`).

    FIRES   -- a fade with an unknown edge, a length outside 1..100 or not a number, an extra key,
               a fade that is not an object
    WARNS   -- a fade on an element that is not an image or a video; a fade in propsByState;
               an enabled drop shadow on a faded image
    SILENT  -- a valid fade on an image and on a video; a faded image whose drop shadow is
               disabled; every real export
    HELPER  -- image(fade=media_fade(...)) and video(fade=...) write the shape the checker
               accepts; media_fade() raises on a bad edge or length; image(fade=<dict>) raises on
               an extra key

Usage: python3 tests/test-media-fade.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, importlib.util, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFS = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
VERIFY = os.path.join(REFS, 'verify-config.py')
CORPUS = os.path.join(ROOT, 'tests', 'fixtures')
QUIZ = os.path.join(CORPUS, 'onboarding-quiz-paywall.json')

UNDRAWN = re.compile(r'media fade\(s\) are not drawn')
OFF = re.compile(r'only an image or a video takes `fade`')
SHADOW = re.compile(r'a faded element has no drop shadow')

IMAGE = 'el_uQQyRJFb9J'   # an image on the quiz's first screen
STACK = 'el_BmIBa16w7n'   # a card stack on the same screen
GOOD = {'edge': 'bottom', 'length': 40}
SHADOW_FX = {'type': 'drop-shadow', 'enabled': True, 'x': 0, 'y': 2, 'blur': 10, 'spread': 0,
             'color': {'type': 'hex', 'hex': '#101828', 'opacity': 6}}

fails = []


def load(path):
    d = json.load(open(path))
    return d.get('config', d) if 'screens' not in d else d


def element(d, eid):
    for s in d['screens']:
        if eid in s['elements']['map']:
            return s['elements']['map'][eid]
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


def with_props(eid, **props):
    d = copy.deepcopy(load(QUIZ))
    element(d, eid)['props'].update(props)
    return d


def as_video(fade):
    """The quiz image turned into an unset video: the shape flowkit.video() writes with no source."""
    d = copy.deepcopy(load(QUIZ))
    e = element(d, IMAGE)
    keep = {k: e['props'][k] for k in ('width', 'position', 'objectFit', 'borderRadius', 'margin')
            if k in e['props']}
    e['type'] = 'video'
    e['props'] = {**keep, 'height': {'type': 'fixed', 'value': 200}, 'loop': True, 'fade': fade}
    return d


def fires(name, doc, rx, *fragments, code_expected=1):
    out, code = run(doc)
    hits = ' '.join(lines(out, rx))
    missing = [f for f in fragments if f not in hits]
    check(name, hits and not missing and code == code_expected,
          f'expected {rx.pattern!r} with {missing or fragments!r} at exit {code_expected}, '
          f'got exit {code}: {hits!r}')


def silent_on(name, doc, *rxs):
    out, _ = run(doc)
    hits = [h for rx in rxs for h in lines(out, rx)]
    check(name, not hits, f'expected none of {[r.pattern for r in rxs]}, got {hits!r}')


print('FIRES on a fade publishing cannot draw:')
fires('an unknown edge', with_props(IMAGE, fade={'edge': 'diagonal', 'length': 40}), UNDRAWN,
      IMAGE, 'diagonal')
fires('a length of 0', with_props(IMAGE, fade={'edge': 'top', 'length': 0}), UNDRAWN, 'length 0')
fires('a length over 100', with_props(IMAGE, fade={'edge': 'top', 'length': 140}), UNDRAWN,
      'length 140')
fires('a length that is a string', with_props(IMAGE, fade={'edge': 'top', 'length': '40'}),
      UNDRAWN, 'length "40"')
fires('an extra key', with_props(IMAGE, fade={**GOOD, 'color': '#000'}), UNDRAWN, "['color']")
fires('a fade that is not an object', with_props(IMAGE, fade='bottom'), UNDRAWN, 'not an object')

print('WARNS where a fade is ignored or hides a shadow:')
fires('a fade on a stack', with_props(STACK, fade=GOOD), OFF, f'{STACK} (stack)', code_expected=0)
d = copy.deepcopy(load(QUIZ))
element(d, IMAGE)['propsByState'] = {'selected': {'fade': GOOD}}
fires('a fade in propsByState', d, OFF, 'propsByState.selected.fade', code_expected=0)
fires('a drop shadow on a faded image', with_props(IMAGE, fade=GOOD, effects=[SHADOW_FX]), SHADOW,
      IMAGE, code_expected=0)

print('SILENT on a fade that draws:')
silent_on('a valid fade on an image', with_props(IMAGE, fade=GOOD), UNDRAWN, OFF, SHADOW)
silent_on('a valid fade on a video', as_video({'edge': 'top', 'length': 100}), UNDRAWN, OFF, SHADOW)
silent_on('a disabled drop shadow on a faded image',
          with_props(IMAGE, fade=GOOD, effects=[{**SHADOW_FX, 'enabled': False}]), SHADOW)
for path in sorted(glob.glob(os.path.join(CORPUS, '*.json'))):
    if os.path.basename(path) == 'README.json':
        continue
    try:
        doc = load(path)
    except (ValueError, KeyError):
        continue
    if not isinstance(doc, dict) or 'screens' not in doc:
        continue
    silent_on(f'real export {os.path.basename(path)}', doc, UNDRAWN, OFF, SHADOW)

print('HELPER flowkit.media_fade():')
with tempfile.TemporaryDirectory() as tmp:
    for f in os.listdir(REFS):
        if f.endswith('.py'):
            shutil.copy(os.path.join(REFS, f), tmp)
    sys.path.insert(0, tmp)
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('flowkit', os.path.join(tmp, 'flowkit.py'))
    fk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fk)

    img = fk.image(fk.PLACEHOLDER, fade=fk.media_fade('left', 30))
    check('image(fade=...) writes {edge, length}', img['props'].get('fade') == {'edge': 'left', 'length': 30},
          repr(img['props'].get('fade')))
    vid = fk.video(fixed_h=200, fade=fk.media_fade('top', 100))
    check('video(fade=...) writes {edge, length}', vid['props'].get('fade') == {'edge': 'top', 'length': 100},
          repr(vid['props'].get('fade')))
    d = with_props(IMAGE, fade=img['props']['fade'])
    silent_on('the helper\'s fade passes the checker', d, UNDRAWN, OFF, SHADOW)

    def raises(name, fn, exc):
        try:
            fn()
        except exc:
            check(name, True)
        else:
            check(name, False, f'expected {exc.__name__}')
    raises('media_fade raises on an unknown edge', lambda: fk.media_fade('center', 40), ValueError)
    raises('media_fade raises on a length of 0', lambda: fk.media_fade('top', 0), ValueError)
    raises('media_fade raises on a length over 100', lambda: fk.media_fade('top', 101), ValueError)
    raises('media_fade raises on a bool length', lambda: fk.media_fade('top', True), ValueError)
    raises('image(fade=<dict with an extra key>) raises',
           lambda: fk.image(fk.PLACEHOLDER, fade={**GOOD, 'x': 1}), TypeError)

if fails:
    print(f'\n{len(fails)} FAILED:')
    for f in fails:
        print('  ' + f)
    sys.exit(1)
print('\nall pass')
