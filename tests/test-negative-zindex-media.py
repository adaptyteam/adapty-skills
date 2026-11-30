"""verify-config.py's check on an absolute image or video with a negative zIndex, both directions.

Repo-only. Runs the shipped script as a subprocess. Built on the real timeline export
(`timeline-anchored.json`), whose absolute rail STACKS carry `zIndex: -10`: those must stay silent.
An absolute photo pushed to a negative zIndex inside a row must fire, and must not also get the
filled-ancestor warning, whose "disappears" does not hold for an overlay on a device.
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

BASE = json.load(open(os.path.join(ROOT, 'tests', 'fixtures', 'timeline-anchored.json')))
BASE = BASE.get('config', BASE)
LIST = 'el_miDCuM5HE8'  # the stack holding the timeline rows
CARD = [{'type': 'color', 'color': {'type': 'hex', 'hex': '#EDE7FF', 'opacity': 100}}]
MSG = 'with a negative zIndex inside'
OLD = 'negative zIndex inside'  # the filled-ancestor warning's words
PHOTO = 'el_testPhoto01'

def screen(c):
    return c['screens'][0]['elements']

def with_photo(z, kind='image', where='row', pos='absolute'):
    c = copy.deepcopy(BASE)
    m, h = screen(c)['map'], screen(c)['hierarchy']
    position = {'type': pos, 'top': 0, 'left': 0}
    if z is not None:
        position['zIndex'] = z
    m[PHOTO] = {'id': PHOTO, 'type': kind,
                'props': {kind: {'_lid': 'lc_photo'}, 'width': {'type': 'fixed', 'value': 120},
                          'height': {'type': 'fixed', 'value': 80}, 'position': position},
                'states': [], 'interactions': []}
    parent = {'row': h['children'][0]['children'][0], 'list': h['children'][0], 'root': h}[where]
    parent.setdefault('children', []).insert(0, {'id': PHOTO})
    return c

out = run(with_photo(-1))
check('FIRES: absolute image at zIndex -1 inside a row', MSG in out and PHOTO in out, out[:300])
check('FIRES: names the parent and the image fill', 'image fill' in out, out[:300])
check('FIRES: absolute video too', MSG in run(with_photo(-5, kind='video')))
check('FIRES: one level up, inside the list stack', MSG in run(with_photo(-1, where='list')))

carded = with_photo(-1)
screen(carded)['map'][LIST]['props']['fill'] = CARD
out = run(carded)
lines = [l for l in out.splitlines() if PHOTO in l and 'zIndex' in l]
check('ONE warning for the photo under a filled card, not the "disappears" one too',
      len(lines) == 1 and MSG in lines[0] and 'disappears' not in lines[0], '\n'.join(lines))

check('SILENT: zIndex 0', MSG not in run(with_photo(0)))
check('SILENT: no zIndex', MSG not in run(with_photo(None)))
check('SILENT: a relative image', MSG not in run(with_photo(-1, pos='relative')))
check('SILENT: a root-level layer (the screen-sized check owns it)', MSG not in run(with_photo(-1, where='root')))

for f in sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures*', '*.json'))):
    out = run(json.load(open(f)))
    check(f'SILENT on real export {os.path.relpath(f, ROOT)}', MSG not in out, out[:200])

print(f'\n{len(fails)} failure(s)')
sys.exit(1 if fails else 0)
