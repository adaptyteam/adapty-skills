#!/usr/bin/env python3
"""Calibration for the script-name, cross-screen-duplicate and locale-code checks in
`references/verify-config.py`.

Repo-only. Runs the shipped script as a subprocess -- never imports it, so nothing writes a
`__pycache__` into `references/`.

The transformer writes an element id into the generated runtime script with every character
outside `[A-Za-z0-9_$]` turned into `_`, so a hyphenated id on its own is fine. Two different ids
that come out the same name (`el-hero` and `el_hero`, on one screen or two) are refused at
publish with a script syntax error, so that pair is what fires.

Group ids, input `customId`s and custom variable ids are the heads of `<customId>.value` and
`<groupId>.selectedOptionId`: corpus-clean (0 off-charset in all 12) with no reproduced failure
behind them, so they warn.

The locale-code check uses the transformer's own pattern: any casing, `-` or `_`, because the
publish writes every code out in one casing (`pt-br` ships as `pt-BR`). The obvious
`^[a-z]{2}(-[A-Z]{2})?$` is WRONG, because a script subtag is four letters and `sr-Latn` is a real
code in a real export (`onboarding-multilocale`). The pinned SILENT cases stop both regressions.

    FIRES   -- two element ids that come out as the same script name; an id reused on two
               screens; an off-charset groupId, customId or variable id (warning); `english`,
               `pt--br`, `en us`, `12`
    SILENT  -- all 12 real exports; a hyphenated, dotted, spaced or colon element id; a UUID
               SCREEN id; `en`, `sr-Latn`, `pt-BR`, `zh-Hans`, `zh-Hant-HK`, `fil`, and other
               casings: `pt-br`, `PT-BR`, `sr-latn`, `pt_BR`

Usage: python3 tests/test-id-hygiene.py    # 0 all pass, 1 a case regressed
"""
import glob, json, os, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v13 import catalogued, values_of  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')
CORPUS = os.path.join(ROOT, 'tests', 'fixtures')
RAW = os.path.join(ROOT, 'tests', 'fixtures-raw')

# Every line this suite owns, and nothing else -- the fixtures legitimately produce other
# findings (`timeline-anchored.json` fires legibility, for one) and matching loosely would
# turn those into failures of this file.
MINE = re.compile(r'element id\(s\)|element ids that differ|more than one screen|identifier\(s\) outside|locale code'
                  r'|placed twice'
                  r'|defaultLocale is')

fails = []


def run(doc):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'c.json')
        json.dump(catalogued(doc), open(path, 'w'))
        result = subprocess.run([sys.executable, VERIFY, path], capture_output=True, text=True)
    if 'Traceback' in result.stderr or 'CHECKER ERROR' in result.stdout:
        raise AssertionError(f'verify-config.py crashed on this document:\n{result.stdout}\n'
                             f'{result.stderr}')
    return [ln.strip() for ln in result.stdout.splitlines() if MINE.search(ln)]


def fires(name, doc, fragment):
    hits = run(doc)
    if not any(fragment in ln for ln in hits):
        fails.append(f'{name}: expected a finding containing {fragment!r}, got {hits!r}')
        print(f'  FAIL  {name}')
    else:
        print(f'  ok    {name}')


def silent(name, doc):
    hits = run(doc)
    if hits:
        fails.append(f'{name}: expected no id/locale finding, got {hits!r}')
        print(f'  FAIL  {name}')
    else:
        print(f'  ok    {name}')


def text_el(eid, custom_id=None, group_id=None):
    props = {'width': {'type': 'fill'}, 'height': {'type': 'hug'}, 'align': 'left',
             'layout': 'auto-height', 'decoration': 'none',
             'position': {'type': 'relative'}, 'font': {'preset': 'body'},
             'color': {'type': 'hex', 'hex': '#111111'},
             'content': {'_localizable': True, 'values': {'en': [
                 {'type': 'paragraph', 'content': [{'type': 'text', 'text': 'Plan'}]}]}}}
    if custom_id:
        props['customId'] = custom_id
    if group_id:
        props['groupId'] = group_id
    return {'id': eid, 'type': 'text', 'states': [], 'props': props}


def doc(screens, locales=(('en', 'en', 'English'),), default='en'):
    return {
        'schemaVersion': 10, 'defaultLocale': default,
        'locales': [{'id': i, 'code': c, 'name': n} for i, c, n in locales],
        'theme': {'colors': [], 'typography': []},
        '_meta': {'screens': {}, 'icons': [], 'fonts': []},
        'screens': screens}


def screen(sid, elements, groups=()):
    return {'id': sid, 'caption': 'Screen', 'selectableGroups': list(groups),
            'props': {'safeArea': True, 'scrollable': False,
                      'padding': {'top': 8, 'left': 16, 'right': 16, 'bottom': 8},
                      'fill': {'type': 'color', 'color': {'type': 'hex', 'hex': '#FFFFFF'}},
                      'layout': {'alignH': 'start', 'alignV': 'start',
                                 'direction': 'vertical',
                                 'distribution': {'type': 'gap', 'gap': 8}}},
            'elements': {'map': {e['id']: e for e in elements},
                         'hierarchy': {'id': 'root', 'children': [
                             {'id': e['id'], 'children': []} for e in elements]}}}


# ------------------------------------------------------------------------- FIRES
print('SILENT on an element id the transformer rewrites into a script name:')
for label, eid in (('a hyphen', 'el-hero'), ('a dot', 'el.hero'), ('a space', 'el hero'),
                   ('a colon', 'el:hero')):
    silent(f'element id with {label} ({eid})', doc([screen('scr_1', [text_el(eid)])]))

print()
print('FIRES on two element ids that come out as the same script name:')
fires('el-hero and el_hero on one screen',
      doc([screen('scr_1', [text_el('el-hero'), text_el('el_hero')])]), 'el-hero and el_hero')
fires('el-hero and el.hero on two screens',
      doc([screen('scr_1', [text_el('el-hero')]), screen('scr_2', [text_el('el.hero')])]),
      'el-hero and el.hero')

def with_decl(d, decl):
    d['_meta']['screens'] = {sid: {'products': ps} for sid, ps in decl.items()}
    return d


print()
print('flowProductId names one product slot in the whole flow (duplicate_flow_product_id):')
_P = '7658234e-f95b-474e-bf5c-4b9ae634029e'
fires('the same flowProductId declared on two screens',
      with_decl(doc([screen('scr_1', [text_el('el_a')]), screen('scr_2', [text_el('el_b')])]),
                {'scr_1': [{'id': _P, 'flowProductId': 'fp_1'}],
                 'scr_2': [{'id': _P, 'flowProductId': 'fp_1'}]}),
      'flowProductId fp_1 is declared on more than one screen')
silent('the same product on two screens with its own flowProductId on each',
       with_decl(doc([screen('scr_1', [text_el('el_a')]), screen('scr_2', [text_el('el_b')])]),
                 {'scr_1': [{'id': _P, 'flowProductId': 'fp_1'}],
                  'scr_2': [{'id': _P, 'flowProductId': 'fp_2'}]}))

print()
print('FIRES on an element id reused across screens:')
fires('the same id on two screens',
      doc([screen('scr_1', [text_el('el_cta')]), screen('scr_2', [text_el('el_cta')])]),
      'more than one screen')
# A regenerated screen patched into a fetched config, its ids numbered from 1 by a build script,
# collides with the live ones; the message has to say what to do, not only what happened.
fires('...and the message says which ids to change',
      doc([screen('scr_1', [text_el('el_cta')]), screen('scr_2', [text_el('el_cta')])]),
      'an id the flow does not use yet')
fires('...and names the helper that prevents it',
      doc([screen('scr_1', [text_el('el_cta')]), screen('scr_2', [text_el('el_cta')])]),
      'flowkit.ids_after(<fetched config>)')

def nested(sid, parent, kids, extra_refs=()):
    """A screen whose hierarchy nests `kids` under `parent`, plus any extra root references."""
    sc = screen(sid, [parent] + kids)
    sc['elements']['hierarchy'] = {'id': 'root', 'children': [
        {'id': parent['id'], 'children': [{'id': k['id'], 'children': []} for k in kids]}]
        + [{'id': r, 'children': []} for r in extra_refs]}
    return sc


print()
print('FIRES on an id placed twice in one screen (a map entry overwritten):')
fires('a merge that reused an id the screen already held',
      doc([nested('scr_1', text_el('el_010S'), [text_el('el_002T')], extra_refs=['el_002T'])]),
      'placed twice')
_root_twice = screen('scr_1', [text_el('el_b')])
_root_twice['elements']['hierarchy']['children'].append({'id': 'el_b', 'children': []})
fires('the same id twice at the root of one screen', doc([_root_twice]), 'scr_1: el_b')

print()
print('FIRES (warning) on the softer identifier family:')
fires('an off-charset customId',
      doc([screen('scr_1', [text_el('el_t', custom_id='user-name')])]),
      'customId user-name')
fires('an off-charset groupId',
      doc([screen('scr_1', [text_el('el_t', group_id='plan-picker')],
                  groups=[{'id': 'plan-picker', 'type': 'single_choice'}])]),
      'groupId plan-picker')
_v = doc([screen('scr_1', [text_el('el_t')])])
_v['variables'] = [{'id': 'promo-code', 'type': 'string'}]
fires('an off-charset variables[].id', _v, 'variables[].id promo-code')

print()
print('FIRES on a locale code the transformer refuses:')
for bad in ('english', 'pt--br', 'en us', '12'):
    fires(f'locale code {bad!r}',
          doc([screen('scr_1', [text_el('el_t')])],
              locales=(('en', 'en', 'English'), (bad, bad, 'Other'))),
          'the publish refuses them')

print()
print('FIRES on a defaultLocale that names no declared locale:')
fires('defaultLocale outside the declared set',
      doc([screen('scr_1', [text_el('el_t')])], default='de'), 'defaultLocale is')
fires('and it fires with several locales declared, where it also corrupts the parity base',
      doc([screen('scr_1', [text_el('el_t')])],
          locales=(('en', 'en', 'English'), ('fr', 'fr', 'French')), default='de'),
      'defaultLocale is')

# ------------------------------------------------------------------------- SILENT
print()
print('SILENT on the real corpus:')
for path in sorted(glob.glob(os.path.join(CORPUS, '*.json'))
                   + glob.glob(os.path.join(RAW, '*.json'))):
    d = json.load(open(path))
    d = d.get('config', d) if 'screens' not in d else d
    if not isinstance(d, dict) or 'screens' not in d:
        continue
    silent(f'{os.path.basename(os.path.dirname(path))}/{os.path.basename(path)}', d)

print()
print('SILENT on the shapes the guard must not reach:')
silent('a UUID SCREEN id — 4 of 36 corpus screen ids look like this, on published flows',
       doc([screen('9fd7c4e1-2b3a-4c5d-8e6f-0a1b2c3d4e5f', [text_el('el_t')])]))
for good in ('en', 'fil', 'sr', 'sr-Latn', 'pt-BR', 'zh-Hans', 'zh-Hant-HK', 'es-419',
             'pt-br', 'PT-BR', 'sr-latn', 'sr-LATN', 'pt_BR', 'en-us'):
    silent(f'locale code {good!r}',
           doc([screen('scr_1', [text_el('el_t')])],
               locales=(('en', 'en', 'English'), (good, good, 'Other'))))
silent('an id that is all underscores and digits',
       doc([screen('scr_1', [text_el('_el_001A')])]))
silent('a defaultLocale that names a declared locale',
       doc([screen('scr_1', [text_el('el_t')])],
           locales=(('en', 'en', 'English'), ('fr', 'fr', 'French')), default='fr'))
silent('a nested hierarchy with every id once',
       doc([nested('scr_1', text_el('el_p1'), [text_el('el_k1'), text_el('el_k2')])]))
silent('the same id on ONE screen twice is unrepresentable in JSON — one element, no finding',
       doc([screen('scr_1', [text_el('el_t')])]))

print()
if fails:
    print(f'{len(fails)} FAILED')
    for f in fails:
        print('  -', f)
    sys.exit(1)
print('all checks passed')
