"""verify-config.py's progress-bar checks, both directions.

Repo-only. Runs the shipped script as a subprocess. The SILENT shape is the device-verified one: a
single-segment bar whose loader `fill` is the track and `color` is the progress, which advanced on
a real device across the screens that switch it on. A `oneSegmentPerScreen` bar with fewer
segments than the screens that show it FIRES.
"""
import copy, glob, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')
fails = []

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

col = lambda c: [{'type': 'color', 'color': {'type': 'color-style', 'colorId': c}}]
def bar(cid, track='gray-200', prog='accent'):
    b, s, l = f'el_{cid}B', f'el_{cid}S', f'el_{cid}L'
    size = {'width': {'type': 'fill'}, 'height': {'type': 'hug'}}
    return {'map': {
        b: {'id': b, 'type': 'progress-bar', 'props': {'type': 'single-segment', 'template': 'linear',
            'oneSegmentPerScreen': False, 'width': {'type': 'fill'}, 'height': {'type': 'fixed', 'value': 20}}},
        s: {'id': s, 'type': 'progress-bar-segment', 'props': dict(size, customId='progress'),
            'propsByState': {k: dict(size) for k in ('completed', 'current', 'upcoming')}},
        l: {'id': l, 'type': 'progress-bar-loader', 'props': {'fill': col(track),
            'color': {'type': 'color-style', 'colorId': prog}, 'width': {'type': 'fill'},
            'height': {'type': 'fixed', 'value': 8}, 'duration': 300, 'easing': 'ease-in-out',
            'position': {'type': 'relative'}}}},
        'hierarchy': {'id': 'root', 'children': [{'id': b, 'children': [{'id': s, 'children': [{'id': l}]}]}]}}

def doc(components):
    scr = {'id': 'scr_a', 'elements': {'map': {}, 'hierarchy': {'id': 'root', 'children':
           [{'id': k, 'type': 'global'} for k in components]}},
           'props': {'progressBar': {'enabled': True, 'segment': 'progress'}}}
    return {'schemaVersion': 13, 'screens': [scr], 'components': components, 'variables': [],
            'theme': {'colors': [{'id': c, 'name': c, 'light': {'hex': '#E0E0E0'}, 'dark': {'hex': '#E0E0E0'}}
                                 for c in ('gray-200', 'accent')], 'typography': []},
            'localization': {'locales': [{'id': 'en', 'code': 'en', 'name': 'English'}],
                             'defaultLocale': 'en', 'content': {}},
            '_meta': {'icons': [], 'fonts': [], 'screens': {}}}

PB = 'progress bar'
check('SILENT: the device-verified shape', PB not in run(doc({'pb_a': bar('a')})))
check('FIRES: track and progress the same colour',
      'looks full on every screen' in run(doc({'pb_a': bar('a', track='accent')})))
_two = run(doc({'pb_a': bar('a'), 'pb_b': bar('b')}))
check('FIRES: two bars in one flow, and the message names the fix',
      '2 progress bars' in _two and 'Keep one' in _two, _two[:400])

# One segment per screen: a segment for each screen that shows the bar, or the later ones have
# none. SILENT with a segment per screen, FIRES with one segment for three screens.
def per_screen(segments, screens):
    c = bar('a')
    b, s0 = 'el_aB', 'el_aS'
    c['map'][b]['props'].update(type='multiple-segments', template='segmented', oneSegmentPerScreen=True)
    seg, kids = c['map'].pop(s0), []
    for i in range(segments):
        sid = f'el_aS{i}'
        c['map'][sid] = dict(copy.deepcopy(seg), id=sid)
        c['map'][sid]['props']['customId'] = f'progress{i}'
        kids.append({'id': sid, 'children': [{'id': 'el_aL'}] if i == 0 else []})
    c['hierarchy']['children'][0]['children'] = kids
    d = doc({'pb_a': c})
    first = d['screens'][0]
    d['screens'] = []
    for i in range(screens):
        scr = copy.deepcopy(first)
        scr['id'] = f'scr_{i}'
        scr['props']['progressBar'] = {'enabled': True, 'segment': f'progress{min(i, segments - 1)}'}
        d['screens'].append(scr)
    return d
check('SILENT: one segment per screen, as many segments as screens',
      'segment(s) for' not in run(per_screen(3, 3)))
_few = run(per_screen(1, 3))
check('FIRES: one segment per screen, 1 segment for 3 screens',
      '1 segment(s) for 3 screens' in _few, _few[:400])

# flowkit.progress_bar() and screen(progress_bar=...): the helper builds the shape above and the
# screen wires it (segment, and the global reference first in the screen).
sys.path.insert(0, os.path.dirname(VERIFY))
import flowkit as fk  # noqa: E402

_pb = fk.progress_bar(track_color_id='gray-200', color_id='accent')
_scrs = [fk.screen(f'scr_{i}', [fk.text('Hi', node_id=f'el_t{i}')], caption=f'scr_{i}', progress_bar='pb_progress',
                   on_appear=fk.on_appear(fk.navigate_next()) if i == 0 else None)
         for i in range(2)]
_scrs.append(fk.screen('scr_end', [fk.text('End', node_id='el_tend')], caption='scr_end'))
_d = fk.config(screens=_scrs, components=_pb,
               colors=[('gray-200', 'Track', '#E0E0E0', '#E0E0E0'),
                       ('accent', 'Accent', '#3355FF', '#3355FF')])
_out = run(_d)
check('flowkit.progress_bar: SILENT on the progress-bar checks', PB not in _out, _out[:400])
check('screen(progress_bar=id) points the screen at the segment',
      _scrs[0]['props']['progressBar'] == {'enabled': True, 'segment': 'progress'})
check('...puts the global reference first in the screen',
      _scrs[0]['elements']['hierarchy']['children'][0] == {'id': 'pb_progress', 'type': 'global'})
check('...and an On Appear still lands on the first real element',
      any(i.get('trigger') == 'screen-appear'
          for i in _scrs[0]['elements']['map']['el_t0'].get('interactions', [])))
check('a screen without it switches the bar off and has no reference',
      _scrs[2]['props']['progressBar'] == {'enabled': False}
      and all(n.get('type') != 'global' for n in _scrs[2]['elements']['hierarchy']['children']))
check('no position on the bar or the segment, only on the loader',
      [k for k, e in _pb['pb_progress']['map'].items() if 'position' in e['props']]
      == ['el_progress_load'])

def _raises(fn):
    try:
        fn()
    except (ValueError, TypeError):
        return True
    return False

check('progress_bar refuses the same colour for track and progress',
      _raises(lambda: fk.progress_bar(track_color_id='accent', color_id='accent')))
check('progress_bar refuses a missing track',
      _raises(lambda: fk.progress_bar(color_id='accent')))
check('screen(progress_bar=True) is refused: it would switch on a bar that draws nothing',
      _raises(lambda: fk.screen('scr_x', [fk.text('x', node_id='el_x')], caption='scr_x', progress_bar=True)))

_nested = doc({'pb_a': bar('a')})
_nested['screens'][0]['elements']['hierarchy']['children'] = [
    {'id': 'el_row', 'children': [{'id': 'pb_a', 'type': 'global'}]}]
_nested['screens'][0]['elements']['map'] = {'el_row': {'id': 'el_row', 'type': 'stack',
                                             'props': {'type': 'horizontal'}}}
_out = run(_nested)
check('FIRES: the bar nested in a row, which a device draws above the content anyway',
      'sits inside another element' in _out, _out[:400])
check('SILENT on nesting: the reference at the top of the screen',
      'sits inside another element' not in run(doc({'pb_a': bar('a')})))

for f in sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures*', '*.json'))):
    out = run(json.load(open(f)))
    check(f'SILENT on real export {os.path.relpath(f, ROOT)}', PB not in out, out[:200])

print()
if fails:
    print(f'{len(fails)} FAILED'); sys.exit(1)
print('all passed')
