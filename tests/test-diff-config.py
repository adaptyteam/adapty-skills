#!/usr/bin/env python3
"""Calibration for `plugin/skills/flow-generator/references/diff-config.py`.

Repo-only, like everything else under `tests/`. It runs the shipped script as a subprocess --
never imports it, so nothing writes a `__pycache__` into `references/`, which the copy-install
path would ship.

Two halves, and both matter equally. A diff that misses a removal loses a colleague's work; a
diff that reports a builder save as destruction gets ignored within a day, and then it loses a
colleague's work too. So every case below asserts a direction:

    FIRES   -- an injected loss must be reported, with the count the report should collapse to
    SILENT  -- a change that destroys nothing must produce nothing

Usage: python3 tests/test-diff-config.py      # 0 all pass, 1 a case regressed
"""
import copy, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIFF = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'diff-config.py')
CORPUS = os.path.join(ROOT, 'tests', 'fixtures')
SRC = os.path.join(CORPUS, 'onboarding-quiz-paywall.json')

fails = []


def run(a, b):
    """Return (rc, removed, changed, added) -- the collapsed item counts the report prints,
    not the raw fact counts, because the item counts are what a reader acts on."""
    with tempfile.TemporaryDirectory() as tmp:
        pa, pb = os.path.join(tmp, 'a.json'), os.path.join(tmp, 'b.json')
        for path, doc in ((pa, a), (pb, b)):
            if isinstance(doc, str):
                path_src = doc
                with open(path, 'w') as fh:
                    fh.write(open(path_src).read())
            else:
                json.dump(doc, open(path, 'w'))
        r = subprocess.run([sys.executable, DIFF, pa, pb], capture_output=True, text=True)
    line = [l for l in r.stdout.splitlines() if l.startswith('summary:')]
    if not line:
        return r.returncode, None, None, None
    nums = line[0].split('summary:')[1].split('(')[0]
    got = [int(x.strip().split()[0]) for x in nums.split(',')]
    return (r.returncode, *got)


def case(label, a, b, rc, removed, changed, added):
    got = run(a, b)
    want = (rc, removed, changed, added)
    ok = got == want
    print(f'{"pass" if ok else "FAIL"}  {label:52} {got}')
    if not ok:
        fails.append(f'{label}: wanted {want}, got {got}')


D = json.load(open(SRC))

# --- SILENT: nothing was destroyed, so nothing may be reported ---------------------------
for name in sorted(os.listdir(CORPUS)):
    if name.endswith('.json'):
        p = os.path.join(CORPUS, name)
        case(f'silent: {name} against itself', p, p, 0, 0, 0, 0)

b = copy.deepcopy(D); b['screens'] = b['screens'][::-1]
case('silent: screens reordered (identity is the id)', D, b, 0, 0, 0, 0)

b = copy.deepcopy(D); b['_meta']['icons'] = b['_meta']['icons'][::-1]
case('silent: _meta.icons re-sorted (a builder save)', D, b, 0, 0, 0, 0)

env = {'config': copy.deepcopy(D), 'remote_configs': [], 'status': 'draft',
       'updated_at': 1756000000}
case('silent: envelope against its own bare config', env, D, 0, 0, 0, 0)

# A screen's background image the builder stored as a catalog ref: the ref never changes, only
# its entry does, so the diff has to read the fill through the catalog like an element.
def with_fill_ref(cfg, values):
    c = copy.deepcopy(cfg)
    c['localization']['content']['lc_bg'] = {'kind': 'image', 'values': values}
    c['screens'][0]['props']['fill'][0]['image'] = {'_lid': 'lc_bg'}
    return c


IMG_A = {'id': '1', 'url': 'https://example.invalid/a.png'}
IMG_B = {'id': '2', 'url': 'https://example.invalid/b.png'}
fill_a = with_fill_ref(D, {'en': IMG_A})
case('silent: a screen fill ref against itself', fill_a, fill_a, 0, 0, 0, 0)
case('changed: the image behind a screen fill ref', fill_a,
     with_fill_ref(D, {'en': IMG_B}), 0, 0, 1, 0)
case('removed: a locale of a screen fill ref', with_fill_ref(D, {'en': IMG_A, 'fr': IMG_B}),
     fill_a, 1, 1, 0, 0)

# Key order INSIDE an object, which is a different mechanism from collection order above: this
# one is `canon`'s sorted keys, that one is identity-based addressing. Both need their own case,
# because breaking either leaves the other's case passing.
b = copy.deepcopy(D)
for s_ in b['screens']:
    for e in s_['elements']['map'].values():
        if isinstance(e.get('props'), dict):
            e['props'] = {k: e['props'][k] for k in reversed(list(e['props']))}
case('silent: key order permuted inside every props', D, b, 0, 0, 0, 0)

# The v9 -> v10 fill migration is deliberately NOT silent -- it changes a value's shape. Pinned
# so the number stays honest in merge.md: a block of props changes is the signature to recognise,
# not something the diff hides.
# The fixture is stored post-migration (array fills), so the pre-migration side is rebuilt by
# folding each one-layer array back into the object form v9 wrote.
a = copy.deepcopy(D)
rewritten = 0
def to_object(o):
    global rewritten
    if isinstance(o, dict):
        if isinstance(o.get('fill'), list) and len(o['fill']) == 1:
            o['fill'] = o['fill'][0]; rewritten += 1
        for v in o.values():
            to_object(v)
    elif isinstance(o, list):
        for v in o:
            to_object(v)
to_object(a['screens'])
assert rewritten == 29, f'fixture drifted: {rewritten} one-layer fills, expected 29'
case('reported: 29 fills object -> array (a builder save)', a, D, 0, 0, 27, 0)

# --- FIRES: a loss must be named, and collapsed to the thing a user recognises ------------
b = copy.deepcopy(D); b['screens'].pop(2)
case('fires: one screen deleted (collapses to 1 line)', D, b, 1, 1, 0, 0)

b = copy.deepcopy(D); b['_meta']['screens'] = {}
case('fires: _meta.screens emptied (script rebuild)', D, b, 1, 2, 0, 0)

b = copy.deepcopy(D)
m = b['screens'][0]['elements']['map']
for k in list(m)[:6]:
    del m[k]
case('fires: 6 elements deleted from one screen', D, b, 1, 6, 0, 0)

b = copy.deepcopy(D)
m = b['screens'][0]['elements']['map']
old = list(m)[3]
e = m.pop(old); e['id'] = old + '_x'; m[old + '_x'] = e
case('fires: element id renamed (1 removed + 1 added)', D, b, 1, 1, 0, 1)

# A locale drop, the loss with no visual tell at all: `config preview` renders one locale, so
# nothing in the render loop can see this one (preview.md). Synthesised, since every tracked
# fixture is single-locale.
two = copy.deepcopy(D)
two['localization']['locales'].append({'id': 'de', 'code': 'de', 'name': 'German'})
added = 0
def sprinkle(o):
    global added
    if isinstance(o, dict):
        v = o.get('values')
        if isinstance(v, dict) and 'en' in v and added < 40:
            v['de'] = v['en']; added += 1
        for x in o.values():
            sprinkle(x)
    elif isinstance(o, list):
        for x in o:
            sprinkle(x)
sprinkle(two['localization']['content'])
assert added == 40, f'fixture drifted: only {added} localizable fields found'
case('fires: the de locale dropped (locale + 40 fields)', two, D, 1, 41, 0, 0)

# --- The screen product registry (schemaVersion 12) --------------------------------------
# The tracked fixtures carry the registry migration 012 materialized (empty on this one), so a
# populated registry is synthesised here.
# All three directions matter: dropping it is the loss preserve-builder-state.py exists to stop,
# writing `[]` over an absent key is the trap that silently declares a screen product-free, and a
# reorder is the Android offer-price defect, which no other check in this repo can see.
REG = [{'id': 'prod_a', 'offerId': 'trial'}, {'id': 'prod_a'}, {'id': 'prod_b'}]

live_reg = copy.deepcopy(D); live_reg['screens'][0]['products'] = copy.deepcopy(REG)

b = copy.deepcopy(live_reg); del b['screens'][0]['products']
case('fires: screens[].products dropped by a rebuild', live_reg, b, 1, 1, 0, 0)

b = copy.deepcopy(live_reg); b['screens'][0]['products'] = []
case('fires: screens[].products emptied over a live one', live_reg, b, 1, 1, 0, 0)

a = copy.deepcopy(D); a['screens'][0].pop('products', None)
b = copy.deepcopy(a); b['screens'][0]['products'] = []
case('reported: absent -> [] (opposite meanings)', a, b, 0, 0, 1, 0)

b = copy.deepcopy(live_reg); b['screens'][0]['products'] = [REG[1], REG[0], REG[2]]
case('reported: registry reordered (Android offer trap)', live_reg, b, 0, 0, 1, 0)

b = copy.deepcopy(live_reg); b['screens'][0]['products'] = copy.deepcopy(REG)
case('silent: same registry, rebuilt object by object', live_reg, b, 0, 0, 0, 0)

# --- CHANGES are not removals: a rewrite must not read as destruction --------------------
b = copy.deepcopy(D)
def first_string(o):
    if isinstance(o, dict):
        v = o.get('values')
        if isinstance(v, dict) and isinstance(v.get('en'), str):
            v['en'] = 'CHANGED'; return True
        return any(first_string(x) for x in o.values())
    if isinstance(o, list):
        return any(first_string(x) for x in o)
    return False
assert first_string(b['localization']['content']), 'fixture drifted: no plain localizable string found'
case('changes: one string rewritten (exit 0, no removal)', D, b, 0, 0, 1, 0)

# A text edit and a new locale on the SAME element. The added locale value used to mark the whole
# element as "moved", and every change under a moved container was dropped as rename noise -- so
# the edit to the existing text vanished from CHANGES (found by a GREEN-round agent: an English
# title rewritten while Spanish was added reported "0 changed").
b = copy.deepcopy(D)
b['localization']['locales'].append({'id': 'de', 'code': 'de', 'name': 'German'})
def edit_and_translate(o):
    if isinstance(o, dict):
        v = o.get('values')
        if isinstance(v, dict) and isinstance(v.get('en'), str):
            v['de'] = 'NEU'; v['en'] = 'CHANGED'; return True
        return any(edit_and_translate(x) for x in o.values())
    if isinstance(o, list):
        return any(edit_and_translate(x) for x in o)
    return False
assert edit_and_translate(b['localization']['content']), 'fixture drifted: no plain localizable string found'
case('changes: a text edited beside an added locale', D, b, 0, 0, 1, 2)

# The non-text half of the same trap: a translation added to an element must not hide a
# non-localizable prop changed beside it, so translations are kept out of the `props` fact.
b = copy.deepcopy(D)
b['localization']['locales'].append({'id': 'de', 'code': 'de', 'name': 'German'})
def recolour_and_translate(m, catalog):
    for e in m.values():
        ref = (e.get('props') or {}).get('content')
        entry = catalog.get(ref.get('_lid')) if isinstance(ref, dict) else None
        if entry and 'en' in (entry.get('values') or {}):
            entry['values']['de'] = 'NEU'; e['props']['opacity'] = 42; return True
    return False
assert any(recolour_and_translate(sc['elements']['map'], b['localization']['content'])
           for sc in b['screens']), 'fixture drifted'
case('changes: a prop edited beside an added locale', D, b, 0, 0, 1, 2)

# A saved catalog document also carries the legacy top-level fields, echoed by the server as an
# empty `locales: []` beside `defaultLocale`. The catalog's own locales are authoritative; when
# the empty legacy list won, every declared locale read as removed on the round trip.
b = copy.deepcopy(D)
b['locales'] = []
b['defaultLocale'] = D['localization']['defaultLocale']
case('silent: server-echoed empty legacy locales after a save', D, b, 0, 0, 0, 0)

# --- What to render: the screens a change draws on, and the ones it does not --------------
# Phase 4 renders exactly the `render:` line, so a drawn change missing from it ships unseen and
# a tap-only screen listed in it costs a Chrome launch for a picture that cannot differ.
def render_lines(a, b):
    with tempfile.TemporaryDirectory() as tmp:
        pa, pb = os.path.join(tmp, 'a.json'), os.path.join(tmp, 'b.json')
        json.dump(a, open(pa, 'w')); json.dump(b, open(pb, 'w'))
        out = subprocess.run([sys.executable, DIFF, pa, pb], capture_output=True, text=True).stdout
    got = {}
    for l in out.splitlines():
        for key in ('render:', 'no render:', 'flow-wide:'):
            if l.strip().startswith(key):
                got[key] = l.strip()[len(key):].split('—')[0].split()
    return got


def render_case(label, b, want):
    got = render_lines(D, b)
    ok = got == want
    print(f'{"pass" if ok else "FAIL"}  {label:52} {got}')
    if not ok:
        fails.append(f'{label}: wanted {want}, got {got}')


def element(doc, sid, eid):
    return next(s_ for s_ in doc['screens'] if s_['id'] == sid)['elements']['map'][eid]


TAP_S, TAP_E = 'scr_03lOfpai', 'el_P9W4raTmIO'
PBS_S, PBS_E = 'scr_oAPBHPa7', 'el_0tS7XBBROs'

render_case('render: nothing changed, no render lines', copy.deepcopy(D), {})

b = copy.deepcopy(D)
element(b, TAP_S, TAP_E)['interactions'][0]['actions'] = []
render_case('render: a tap-only change draws nothing', b, {'no render:': [TAP_S]})

b = copy.deepcopy(D)
element(b, TAP_S, TAP_E)['props']['opacity'] = 0.5
render_case('render: a props change is drawn', b, {'render:': [TAP_S]})

b = copy.deepcopy(D)
element(b, TAP_S, TAP_E)['props']['opacity'] = 0.5
element(b, PBS_S, 'el_TyXZ9eIxZo')['interactions'] = []
render_case('render: drawn and tap-only screens split', b,
            {'render:': [TAP_S], 'no render:': [PBS_S]})

# `propsByState` sat outside every fact, so a selected-state restyle read as no change at all:
# a lost state override went unreported, and a render skip built on it would miss a real change.
b = copy.deepcopy(D)
st = element(b, PBS_S, PBS_E)['propsByState']
st[next(iter(st))]['__probe'] = 1
case('fires: a propsByState change', D, b, 0, 0, 1, 0)
render_case('render: a propsByState change is drawn', b, {'render:': [PBS_S]})

b = copy.deepcopy(D)
b['screens'] = [s_ for s_ in b['screens'] if s_['id'] != TAP_S]
render_case('render: a deleted screen has nothing to render', b, {})

b = copy.deepcopy(D)
b['theme']['colors'][0]['value'] = '#123456' if b['theme']['colors'][0].get('value') != '#123456' else '#654321'
render_case('render: a theme colour is flow-wide', b, {'flow-wide:': ['theme.colors']})

# --- The same path twice must be refused, never reported as clean ------------------------
r = subprocess.run([sys.executable, DIFF, SRC, SRC], capture_output=True, text=True)
ok = r.returncode == 2 and 'same file' in r.stdout
print(f'{"pass" if ok else "FAIL"}  {"refused: the same path as both arguments":52} '
      f'(rc={r.returncode})')
if not ok:
    fails.append('same path twice was not refused')

print()
if fails:
    print(f'{len(fails)} FAILED')
    for f in fails:
        print(f'  - {f}')
    sys.exit(1)
print('all checks passed')
