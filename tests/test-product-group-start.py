#!/usr/bin/env python3
"""Calibration for a product group with no `default: true` card in `verify-config.py`.

Repo-only. Runs the shipped checker as a subprocess, so nothing writes a `__pycache__` into
`references/`.

Publishing starts such a group on its first card in layer order: a depth-first walk of the
screen's hierarchy, hidden cards included. Only a first card with no product leaves the
selection empty.

    NAMES   -- with the default removed, the first card in layer order and its product; after the
               hierarchy is reordered, the new first card; a hidden first card is called hidden
    EMPTY   -- a first card with no product: nothing starts selected, the purchase has no product
    SILENT  -- every real export (each marks a default); the old "nothing starts selected" wording
               never appears when the first card has a product
    TABS    -- a tab group with no default keeps its own warning

Usage: python3 tests/test-product-group-start.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, json, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')
CORPUS = sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures*', '*.json')))
PLANS3 = os.path.join(ROOT, 'tests', 'fixtures', 'onboarding-custom-actions.json')
TABS = os.path.join(ROOT, 'tests', 'fixtures', 'tabs-paywall.json')

START = re.compile(r'product group \S+ has no card with `default: true`')
OPENS = re.compile(r'opens with its first card in layer order selected')
EMPTY = re.compile(r'nothing starts selected')
TAB = re.compile(r'tab group \S+ has no member with `default: true`')

fails = []


def load(path):
    d = json.load(open(path))
    return d.get('config', d) if 'screens' not in d else d


def run(doc):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'c.json')
        json.dump(doc, open(path, 'w'))
        r = subprocess.run([sys.executable, VERIFY, path], capture_output=True, text=True)
    if 'Traceback' in r.stderr or 'CHECKER ERROR' in r.stdout:
        raise AssertionError(f'verify-config.py crashed:\n{r.stdout}\n{r.stderr}')
    return r.stdout


def lines(out, rx):
    return [ln.strip() for ln in out.splitlines() if rx.search(ln)]


def check(name, ok, detail=''):
    print(f'  {"ok  " if ok else "FAIL"}  {name}')
    if not ok:
        fails.append(f'{name}: {detail}')


def product_group(d):
    """The first screen with a product group, the group id and its card ids in map order."""
    for s in d['screens']:
        for g in s.get('selectableGroups') or []:
            if g.get('type') == 'product':
                ids = [k for k, e in s['elements']['map'].items()
                       if (e.get('props') or {}).get('groupId') == g['id']]
                if len(ids) > 1:
                    return s, g['id'], ids
    raise LookupError('no product group with two cards')


def layer_order(s):
    out = []

    def visit(n):
        out.append(n.get('id'))
        for c in n.get('children') or []:
            visit(c)
    for c in s['elements']['hierarchy'].get('children') or []:
        visit(c)
    return out


def parent_of(node, cid):
    for c in node.get('children') or []:
        if c.get('id') == cid:
            return node
        p = parent_of(c, cid)
        if p:
            return p
    return None


def no_default(path):
    d = copy.deepcopy(load(path))
    s, gid, ids = product_group(d)
    for k in ids:
        s['elements']['map'][k]['props']['default'] = False
    order = layer_order(s)
    ids.sort(key=lambda k: order.index(k) if k in order else len(order))
    return d, s, ids


def pid(s, k):
    return s['elements']['map'][k]['props']['product']['id']


print('product group without a default')

d, s, ids = no_default(PLANS3)
hits = ' '.join(lines(run(d), START))
check('names the first card in layer order and its product',
      OPENS.search(hits) and ids[0] in hits and pid(s, ids[0]) in hits and 'hidden' not in hits,
      hits)
check('the old empty wording is gone when the first card has a product', not EMPTY.search(hits), hits)

# Swap the first two cards in their parent: the other card now comes first.
d, s, ids = no_default(PLANS3)
par = parent_of(s['elements']['hierarchy'], ids[0])
kids = par['children']
i, j = [n['id'] for n in kids].index(ids[0]), [n['id'] for n in kids].index(ids[1])
kids[i], kids[j] = kids[j], kids[i]
hits = ' '.join(lines(run(d), START))
check('follows the hierarchy, not the map order', ids[1] in hits and pid(s, ids[1]) in hits, hits)

d, s, ids = no_default(PLANS3)
s['elements']['map'][ids[0]]['props']['visibility'] = {'type': 'hidden'}
hits = ' '.join(lines(run(d), START))
check('a hidden first card still starts selected and is called hidden',
      ids[0] in hits and 'a hidden card' in hits, hits)

d, s, ids = no_default(PLANS3)
s['elements']['map'][ids[0]]['props'].pop('product', None)
hits = ' '.join(lines(run(d), START))
check('a first card with no product starts empty', EMPTY.search(hits) and not OPENS.search(hits),
      hits)

print('tab group without a default')
d = copy.deepcopy(load(TABS))
for sc in d['screens']:
    for e in sc['elements']['map'].values():
        if e.get('type') == 'tab-item':
            e.setdefault('props', {})['default'] = False
check('keeps its own warning', lines(run(d), TAB) and not lines(run(d), START))

print('real exports')
for path in CORPUS:
    out = run(load(path))
    hits = lines(out, START) + lines(out, TAB)
    check(f'silent on {os.path.basename(path)}', not hits, hits)

if fails:
    print(f'\n{len(fails)} failed:')
    for f in fails:
        print('  ' + f)
    sys.exit(1)
print('\nall passed')
