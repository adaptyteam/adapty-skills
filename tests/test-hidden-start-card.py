"""verify-config.py's hidden starting card check, both directions.

Repo-only. Runs the shipped script as a subprocess on a real export whose paywall has a two-card
product group and a purchase button. A product group starts on its default card whatever its
visibility, so a condition that can hide that card -- on the card or on a stack around it -- must
fire while a purchase button for the group stays outside it. The layout the warning asks for, the
group and its button inside one conditional block, must stay silent, and so must a condition on a
card that is not the starting one.
"""
import copy, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')
fails = []
MSG = 'which a visibility condition can hide'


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


BASE = json.load(open(os.path.join(ROOT, 'tests', 'fixtures', 'onboarding-multilocale.json')))
BASE = BASE.get('config', BASE)
WHEN_IN = {'type': 'conditional', 'condition': {'type': '&&', 'predicates': [
    {'type': '!=', 'left': {'type': 'var', 'variableId': 'system.region'},
     'right': {'type': 'const', 'value': 'IN'}}]}}


def paywall(c):
    for s in c['screens']:
        for g in s.get('selectableGroups') or []:
            if g.get('type') == 'product':
                return s, g['id']
    raise RuntimeError('no product group in the fixture')


def parents(s):
    out, stack = {}, [s['elements']['hierarchy']]
    while stack:
        n = stack.pop()
        for ch in n.get('children') or []:
            out[ch['id']] = n
            stack.append(ch)
    return out


def cards(s, gid):
    m = s['elements']['map']
    start = next(k for k, e in m.items() if e['props'].get('groupId') == gid and e['props'].get('default'))
    other = next(k for k, e in m.items() if e['props'].get('groupId') == gid and k != start)
    buyer = next(k for k, e in m.items() if 'purchase' in json.dumps(e.get('interactions') or []))
    return start, other, buyer


check('SILENT: the export as it is', MSG not in run(BASE))

doc = copy.deepcopy(BASE); s, gid = paywall(doc); start, other, buyer = cards(s, gid)
s['elements']['map'][start]['props']['visibility'] = WHEN_IN
out = run(doc)
check('FIRES: a region condition on the default card', MSG in out, out[:400])
check('NAMES the starting card', start in out.split(MSG)[0][-200:], out[:400])

doc = copy.deepcopy(BASE); s, gid = paywall(doc); start, other, buyer = cards(s, gid)
holder = parents(s)[start]['id']
s['elements']['map'][holder]['props']['visibility'] = WHEN_IN
out = run(doc)
check('FIRES: the condition on the stack around the cards, the button outside it', MSG in out, out[:400])

doc = copy.deepcopy(BASE); s, gid = paywall(doc); start, other, buyer = cards(s, gid)
s['elements']['map'][other]['props']['visibility'] = WHEN_IN
check('SILENT: a condition on a card that is not the starting one', MSG not in run(doc))

# The asked-for layout: the cards and the purchase button inside one conditional block.
doc = copy.deepcopy(BASE); s, gid = paywall(doc); start, other, buyer = cards(s, gid)
up = parents(s)
root = s['elements']['hierarchy']


def top(eid):
    while up[eid] is not root:
        eid = up[eid]['id']
    return eid


tops = [top(start), top(buyer)]
assert tops[0] != tops[1], 'the fixture holds the cards and the button in one top-level block'
wrap = {'type': 'stack', 'props': {
    'width': {'type': 'fill'}, 'height': {'type': 'hug'}, 'position': {'type': 'relative'},
    'layout': {'direction': 'vertical', 'alignH': 'start', 'alignV': 'start',
               'distribution': {'type': 'gap', 'gap': 0}}, 'visibility': WHEN_IN}}
s['elements']['map']['el_wrapT'] = wrap
kids = root['children']
first = min(i for i, n in enumerate(kids) if n['id'] in tops)
moved = [n for n in kids if n['id'] in tops]
root['children'] = [n for n in kids if n['id'] not in tops]
root['children'].insert(first, {'id': 'el_wrapT', 'children': moved})
check('SILENT: the group and its purchase button inside one conditional block', MSG not in run(doc))

print()
if fails:
    print(f'{len(fails)} FAILED')
    sys.exit(1)
print('all checks passed')
