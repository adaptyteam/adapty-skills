#!/usr/bin/env python3
"""A gradient stop coloured by a theme colour: `verify-config.py` and `flowkit.gradient()`.

Repo-only. The transform service writes a style stop's light colour into the gradient and a
`@dark` twin when the style differs in dark mode, but only for a style that is one solid colour
in each appearance (a `{hex}` value or a one-layer solid stack, an absent side taking the
other's); any other style's stops are dropped with `unresolved_gradient_stop_color`.

    WARNS   -- a stop on a gradient style, an image style, a two-layer style, a style solid in
               light but a gradient in dark; once per style, inside a state and a component too
    SILENT  -- every tracked export; a stop on a {hex} style, on a one-layer solid stack, on a
               dark-only style, on a style whose dark differs (that one switches)
    FLOWKIT -- gradient() takes color() stops and checks them against `theme`; raises on a
               non-solid or unknown style and on an alpha beside a style

Usage: python3 tests/test-gradient-style-stops.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFS = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
VERIFY = os.environ.get('VERIFY_CONFIG') or os.path.join(REFS, 'verify-config.py')
CORPUS = os.path.join(ROOT, 'tests', 'fixtures')
FIXTURE = os.path.join(CORPUS, 'comparison-paywall.json')
CTA = 'el_F0vCURJIk3'
CODE = 'unresolved_gradient_stop_color'

sys.dont_write_bytecode = True
sys.path.insert(0, REFS)
import flowkit as fk  # noqa: E402

fails = []


def check(name, ok, detail=''):
    print(('  ok    ' if ok else '  FAIL  ') + name)
    if not ok:
        fails.append(f'{name}: {str(detail)[:600]}')


def base():
    d = json.load(open(FIXTURE))
    return d.get('config', d)


def element(d, eid):
    for s in d['screens']:
        if eid in s['elements']['map']:
            return s['elements']['map'][eid]
    raise KeyError(eid)


def stop_warnings(d):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(d, f)
    try:
        out = subprocess.run([sys.executable, VERIFY, f.name], capture_output=True, text=True)
    finally:
        os.unlink(f.name)
    return [line for line in (out.stdout + out.stderr).splitlines() if CODE in line]


SOLID = {'hex': '#3355FF'}
LAYER = [{'type': 'color', 'color': {'type': 'hex', 'hex': '#3355FF'}}]
GRAD = fk.gradient(90, ('#000000', 0), ('#FFFFFF', 1))
IMAGE = [{'type': 'image', 'image': {'url': 'https://public-media.adapty.io/x.png'}}]
TWO = LAYER + [{'type': 'color', 'color': {'type': 'hex', 'hex': '#000000', 'opacity': 40}}]


def with_style(light, dark=None, where='props', count=1):
    d = base()
    entry = {'id': 'stp', 'name': 'Stop'}
    if light is not None:
        entry['light'] = light
    if dark is not None:
        entry['dark'] = dark
    d['theme']['colors'].append(entry)
    fill = fk.gradient(180, *[(fk.color('stp'), i / max(count, 1)) for i in range(count)],
                       ('#FFFFFF', 1))
    e = element(d, CTA)
    if where == 'state':
        e.setdefault('propsByState', {})['selected'] = {'fill': fill}
    else:
        e['props']['fill'] = fill
    return d


def main():
    for path in sorted(glob.glob(os.path.join(CORPUS, '*.json'))):
        d = json.load(open(path))
        check(f'silent: {os.path.basename(path)}', stop_warnings(d.get('config', d)) == [])

    for why, d in {
        'a stop on a {hex} style': with_style(SOLID),
        'a stop on a one-layer solid stack': with_style(LAYER, LAYER),
        'a stop on a dark-only style': with_style(None, SOLID),
        'a stop on a style whose dark differs': with_style(SOLID, {'hex': '#112233'}),
    }.items():
        check(f'silent: {why}', stop_warnings(d) == [], stop_warnings(d))

    for why, d in {
        'a stop on a gradient style': with_style(GRAD),
        'a stop on an image style': with_style(IMAGE),
        'a stop on a two-layer style': with_style(TWO),
        'a stop on a style solid in light, a gradient in dark': with_style(SOLID, GRAD),
        'two stops on one gradient style, reported once': with_style(GRAD, count=2),
        'a stop in a state': with_style(GRAD, where='state'),
    }.items():
        got = stop_warnings(d)
        check(f'fires: {why}', len(got) == 1, got)

    # FLOWKIT
    theme = {'colors': [{'id': 'brand', 'light': SOLID, 'dark': {'hex': '#112233'}},
                        {'id': 'hero', 'light': GRAD}]}
    built = fk.gradient(180, (fk.color('brand'), 0), ('#FFFFFF', 1, 0), theme=theme)
    check('flowkit: a style stop is written as the reference',
          built[0]['stops'][0]['color'] == {'type': 'color-style', 'colorId': 'brand'}, built)
    check('flowkit: a hex stop beside it keeps its alpha',
          built[0]['stops'][1]['color'] == {'type': 'hex', 'hex': '#FFFFFF', 'opacity': 0}, built)
    for why, call in (
            ('a stop on a gradient style', lambda: fk.gradient(
                180, (fk.color('hero'), 0), theme=theme)),
            ('a stop on an unknown style', lambda: fk.gradient(
                180, (fk.color('nope'), 0), theme=theme)),
            ('an alpha beside a style', lambda: fk.gradient(180, (fk.color('brand'), 0, 50)))):
        try:
            call()
            check(f'flowkit refuses: {why}', False)
        except ValueError:
            check(f'flowkit refuses: {why}', True)

    if fails:
        print('\n'.join(['', 'FAILED:'] + fails))
        sys.exit(1)
    print('\nall passed')


if __name__ == '__main__':
    main()
