#!/usr/bin/env python3
"""localization.py: the catalog port, its read view, and the checks built on them.

Repo-only. Four things are pinned here, and each is a way the port could be wrong quietly:

  1. `catalog()` matches the builder's own migrations 013 and 014 BYTE FOR BYTE, key order and
     warnings included, on every case in `tests/localization-oracle/`. Every case runs on one document,
     `base-input.json`; a case file holds only its locale fields (`locales`, `defaultLocale`,
     `localization`), the output the real TypeScript step produced, and its warnings. They cover conditional text with a
     matching and a mismatched locale, orphan locales, alerts nested in a conditional action,
     components, an existing catalog beside inline values, no declared locales, `locales` that
     is not an array, and a `defaultLocale` that is a locale CODE. A port that is merely
     plausible would drift from the builder on exactly these.
  2. It is idempotent: the tracked corpus (every fixture is stored v13) comes back unchanged
     apart from the version, because every stored screen name is already valid and unique.
  3. `resolve()` is a read view that cannot be mistaken for stored data: no `_lid` anywhere in
     it, no catalog left in it, and resolving it again changes nothing.
  4. The shipped copies (flow-generator, flow-audit, paywall-compliance) are byte-identical, so a
     directory-copy install of either skill reads the catalog the same way.
"""
import copy, glob, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from v13 import localization as L  # noqa: E402

GEN = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'localization.py')
AUD = os.path.join(ROOT, 'plugin', 'skills', 'flow-audit', 'references', 'localization.py')
SC = os.path.join(ROOT, 'plugin', 'skills', 'paywall-compliance', 'references', 'localization.py')
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')

fails = []


def check(name, cond, detail=''):
    print(f'  {"ok   " if cond else "FAIL "} {name}')
    if not cond:
        fails.append(f'{name} {detail}'.strip())


ORACLE = os.path.join(HERE, 'localization-oracle')
BASE_INPUT = json.load(open(os.path.join(ORACLE, 'base-input.json')))


def oracle_input(locale_fields):
    """The case's input as the TypeScript step saw it, key order included: the shared
    document with `locales`/`defaultLocale` after `theme` and `localization` last."""
    doc = {}
    for key, value in copy.deepcopy(BASE_INPUT).items():
        doc[key] = value
        if key == 'theme':
            doc.update({k: locale_fields[k] for k in ('locales', 'defaultLocale')
                        if k in locale_fields})
    if 'localization' in locale_fields:
        doc['localization'] = locale_fields['localization']
    return doc


print('catalog() against the builder migration (tests/localization-oracle)')
for path in sorted(glob.glob(os.path.join(ORACLE, '*.json'))):
    if os.path.basename(path) == 'base-input.json':
        continue
    case = json.load(open(path))
    out, warnings = L.catalog(oracle_input(case['input']))
    name = os.path.basename(path)[:-5]
    check(f'{name}: document identical, key order included',
          json.dumps(out) == json.dumps(case['expected']))
    check(f'{name}: warnings identical ({len(case["warnings"])})',
          json.dumps(warnings) == json.dumps(case['warnings']))
    again, w2 = L.catalog(out)
    check(f'{name}: idempotent', json.dumps(again) == json.dumps(out) and not w2)

print('\ncatalog() on the stored corpus')
corpus = sorted(glob.glob(os.path.join(HERE, 'fixtures', '*.json')))
for path in corpus:
    doc = json.load(open(path))
    if L._version(doc) < L.MIN_SOURCE_VERSION:
        # A pre-v12 export (the custom-actions one is v10) is refused by design; that refusal
        # is pinned in the next section, so it is not an idempotence case.
        continue
    out, w = L.catalog(doc)
    # Every stored screen already has a valid unique name, so migration 014 changes only the
    # version number.
    check(f'{os.path.basename(path)} comes back unchanged apart from schemaVersion 14',
          out == dict(doc, schemaVersion=L.SCHEMA_VERSION) and not w)

print('\ncatalog() refuses what it cannot convert')
for label, doc in (('schemaVersion 10', {'schemaVersion': 10, 'screens': []}),
                   ('no schemaVersion', {'screens': []}),
                   ('an envelope', {'config': {'screens': []}})):
    try:
        L.catalog(doc)
        check(f'refuses {label}', False, 'no error')
    except L.MigrationError as exc:
        check(f'refuses {label}', True)
        if label == 'schemaVersion 10':
            check('...and names the Flow Builder as the way through', 'Flow Builder' in str(exc))
src = {'schemaVersion': 12, 'screens': []}
L.catalog(src)
check('never mutates its input', src == {'schemaVersion': 12, 'screens': []})

print('\nresolve(): a read view, never stored data')
multi = json.load(open(os.path.join(HERE, 'fixtures', 'onboarding-multilocale.json')))
multi = multi.get('config', multi)
view = L.resolve(multi)
blob = json.dumps(view)
check('no `_lid` survives in the view', '"_lid"' not in blob)
check('the stored catalog is not in the view', 'localization' not in view)
check('locales and defaultLocale are at the top level',
      view.get('locales') == multi['localization']['locales']
      and view.get('defaultLocale') == multi['localization']['defaultLocale'])
check('resolving a view returns it unchanged', L.resolve(view) == view)
n_fields = sum(1 for _ in L.iter_fields(multi))
n_inline = sum(1 for _w, _k, h, k in L.iter_fields(view) if L.is_inline(h[k]))
check(f'every stored field ({n_fields}) is inline in the view', n_inline == n_fields)
check('the stored document is untouched', 'localization' in multi)

print('\nis_empty(): the fallback rule')
P = lambda t: [{'type': 'paragraph', 'content': [{'type': 'text', 'text': t}]}]
for kind, value, want in (('rich-text', '', True), ('rich-text', [], True),
                          ('rich-text', P(''), True), ('rich-text', P(' '), False),
                          ('rich-text', [{'type': 'paragraph'}], True),
                          ('rich-text', [{'type': 'paragraph', 'content': [
                              {'type': 'variable', 'attrs': {'variableId': 'x'}}]}], False),
                          ('rich-string', [], True), ('rich-string', 'a', False),
                          ('image', {'id': '1', 'url': ''}, True),
                          ('image', {'id': '1', 'url': 'https://x'}, False),
                          ('image', 'https://x', True),
                          ('video', {'videoUrl': ''}, True), (None, None, True)):
    check(f'is_empty({kind}, {json.dumps(value)[:40]}) is {want}',
          L.is_empty(kind, value) is want)

print('\nediting primitives')
doc = copy.deepcopy(multi)
before = set(doc['localization']['content'])
ref = L.new_entry(doc, 'rich-text', {'en': P('Hi'), 'sr': P('')})
check('new_entry mints an id no ref or entry already uses', ref['_lid'] not in before)
check('...and keeps only non-empty values',
      doc['localization']['content'][ref['_lid']]['values'] == {'en': P('Hi')})
twin = L.copy_entry(doc, ref)
check('copy_entry is an independent entry',
      twin['_lid'] != ref['_lid']
      and L.entry_for(doc, twin)['values'] is not L.entry_for(doc, ref)['values'])

print('\nverify-config.py: the catalog invariants')


def verify(d):
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, 'c.json')
        json.dump(d, open(p, 'w'))
        r = subprocess.run([sys.executable, VERIFY, p], capture_output=True, text=True)
    if r.returncode == 2:
        raise AssertionError(r.stdout + r.stderr)
    return r.stdout


def first_text(d):
    for s in d['screens']:
        for e in s['elements']['map'].values():
            if e['type'] == 'text' and L.is_ref(e['props'].get('content')):
                return e
    raise AssertionError('no text element')


def fires(name, d, fragment, level='ERROR'):
    out = verify(d)
    check(name, any(fragment in l and level in l for l in out.splitlines()), out[-400:])


check('the stored corpus has no catalog finding (pre-v12 exports are refused by design)',
      not any('catalog' in verify(json.load(open(p))) and 'ERROR' in verify(json.load(open(p)))
              for p in corpus
              if L._version(json.load(open(p))) >= L.MIN_SOURCE_VERSION))

d = copy.deepcopy(multi)
d['locales'] = d['localization'].pop('locales')
d['defaultLocale'] = d['localization'].pop('defaultLocale')
del d['localization']
fires('a pre-catalog document stamped 13 is an error, with the way through', d, 'pre-catalog document')
check('...which names the legacy warning, never a refusal',
      'legacy_localization_format' in verify(d) and 'refuses' not in verify(d))
d13 = copy.deepcopy(d)
d13['schemaVersion'] = L.SCHEMA_VERSION
check('...and routes a 13-stamped document to localization.py catalog, not the builder',
      any('pre-catalog' in l and 'localization.py catalog' in l for l in verify(d13).splitlines()),
      verify(d13)[-400:])
# The same inline shape under a version that predates the catalog is the format that version
# declares: validate passes it and it publishes. A warning to convert before editing, no error.
d_old = copy.deepcopy(d)
d_old['schemaVersion'] = 10
fires('an older-version inline document is a warning, not an error', d_old,
      'pre-catalog document', level='warning')
check('an older-version inline document raises no catalog error',
      not any('pre-catalog' in l and 'ERROR' in l for l in verify(d_old).splitlines()),
      verify(d_old)[-400:])
d_none = copy.deepcopy(d)
d_none.pop('schemaVersion', None)
fires('an inline document with no schemaVersion is still an error', d_none, 'pre-catalog document')

# `config update` echoes the legacy top-level fields back on every saved document: an empty
# `locales` and the catalog's own default. The transform service ignores both, so that shape is
# every fetched config and must not fail the gate; a top-level copy that says more is a defect.
d = copy.deepcopy(multi)
d['locales'] = []
d['defaultLocale'] = d['localization']['defaultLocale']
check('the server echo of the legacy locale fields is silent',
      'top-level' not in verify(d), verify(d)[-400:])

d = copy.deepcopy(multi)
d['locales'] = [{'id': 'de', 'code': 'de', 'name': 'German'}]
fires('a locale written to the top-level copy, where nothing reads it', d, 'top-level `locales`')

d = copy.deepcopy(multi)
d['defaultLocale'] = 'zz'
fires('a top-level defaultLocale disagreeing with the catalog', d, 'top-level `defaultLocale`')

d = copy.deepcopy(multi)
first_text(d)['props']['content'] = {'_localizable': True, 'values': {'en': P('graft')}}
fires('an inline value left in a catalogued document', d, 'still inline')

d = copy.deepcopy(multi)
first_text(d)['props']['content'] = {'_lid': 'lc_does_not_exist'}
fires('a ref naming no entry', d, 'naming no catalog entry')

d = copy.deepcopy(multi)
d['localization']['content'][first_text(d)['props']['content']['_lid']]['kind'] = 'image'
fires('an entry whose kind does not match its field', d, 'kind does not match')

d = copy.deepcopy(multi)
lid = first_text(d)['props']['content']['_lid']
d['localization']['content'][lid]['values']['en'] = {
    'type': 'switch', 'cases': [], 'default': {'type': 'const', 'value': P('x')}}
fires('a whole switch stored as an entry value', d, 'holds a whole switch')

d = copy.deepcopy(multi)
d['schemaVersion'] = 12
fires('a catalogued document stamped below 13', d, 'schemaVersion is 12')

# Above the version this skill knows, the transform service answers valid with
# `schema_not_checked`: the newer number is the builder's, kept as read.
d = copy.deepcopy(multi)
d['schemaVersion'] = L.SCHEMA_VERSION + 1
fires('a catalogued document of a newer version is a warning', d, 'is newer than', level='warning')
check('...and no error about its number', not any(
    'schemaVersion' in l and 'ERROR' in l for l in verify(d).splitlines()), verify(d)[-400:])

d = copy.deepcopy(multi)
d['localization']['defaultLocale'] = 'xx'
fires('a defaultLocale naming no declared locale id', d, 'not one of the declared')

d = copy.deepcopy(multi)
loc = d['localization']['locales'][1]
loc['id'] = 'locale-' + loc['code']
fires('values keyed by a locale CODE whose id differs', d, 'keyed by the locale CODE')

d = copy.deepcopy(multi)
for e in d['localization']['content'].values():
    e['values'].pop('sr', None)
out = verify(d)
check('an untranslated locale is a WARNING (it falls back), never an ERROR',
      any('locale sr:' in l and 'untranslated' in l and 'warning' in l
          for l in out.splitlines())
      and not any('locale sr' in l and 'ERROR' in l for l in out.splitlines()), out[-400:])

print('\nthe Open URL address is a catalog entry')
tabs = json.load(open(os.path.join(HERE, 'fixtures', 'tabs-paywall.json')))
tabs = tabs.get('config', tabs)


def url_entries(d):
    out = []
    for s in d['screens']:
        for e in s['elements']['map'].values():
            for it in e.get('interactions') or []:
                for a in it.get('actions') or []:
                    if a.get('type') == 'openUrl':
                        out.append(a['payload']['url'])
    return out


check('the stored links are refs to rich-string entries',
      url_entries(tabs) and all(L.is_ref(u) and L.entry_for(tabs, u)['kind'] == 'rich-string'
                                for u in url_entries(tabs)))
check('resolve() inlines every link per locale',
      all(isinstance(u, dict) and u.get('_localizable') and isinstance(u['values'].get('en'), str)
          for u in url_entries(L.resolve(tabs))))
out = verify(tabs)
check('verify-config takes a link stored as a ref', 'openUrl' not in out, out[-400:])

d = copy.deepcopy(tabs)
d['localization']['content'][url_entries(d)[0]['_lid']]['values'] = {}
fires('a link with no default-locale address', d, 'has no en address')

d = copy.deepcopy(tabs)
d['localization']['content'][url_entries(d)[0]['_lid']]['values'] = {'en': P('https://x')}
fires('paragraphs where a link takes an address', d, 'is not an address')

d = copy.deepcopy(tabs)
d['localization']['content'][url_entries(d)[0]['_lid']]['values'] = {
    'en': [{'type': 'text', 'text': 'https://x/'}, {'type': 'text', 'text': 'terms'}]}
check('text nodes are an address', 'openUrl' not in verify(d) and 'address' not in verify(d))

print('\nan alert inside a purchase, restore or permission outcome is catalogued')
# The builder's catalog reader walks each `payload.onResult` list as it walks a conditional
# action's results, so an inline alert there is a value the catalog must take too.
def _alert(t):
    return {'id': 'al_' + t, 'type': 'alert',
            'payload': {'title': {'_localizable': True, 'values': {'en': t}},
                        'message': {'_localizable': True, 'values': {'en': t + ' body'}}}}


outcomes = {'schemaVersion': 12, 'locales': [{'id': 'en', 'code': 'en', 'name': 'English'}],
            'defaultLocale': 'en',
            'screens': [{'id': 's', 'elements': {'map': {'b': {'id': 'b', 'type': 'button',
                'interactions': [{'actions': [
                    {'id': 'p', 'type': 'purchase',
                     'payload': {'product': 'x', 'onResult': {'failed': [_alert('Failed')]}}},
                    {'id': 'r', 'type': 'restorePurchases',
                     'payload': {'onResult': {'restored': [_alert('Restored')]}}},
                    {'id': 'q', 'type': 'requestPermission',
                     'payload': {'permission': 'push',
                                 'onResult': {'denied': [_alert('Denied')]}}}]}]}},
                'hierarchy': {'id': 'root', 'children': [{'id': 'b'}]}}}]}
_cat, _ = L.catalog(copy.deepcopy(outcomes))
_acts = _cat['screens'][0]['elements']['map']['b']['interactions'][0]['actions']
_nested = [a['payload']['onResult'][k][0]['payload'] for a, k in
           zip(_acts, ('failed', 'restored', 'denied'))]
check('catalog() turns every outcome alert title and message into a ref',
      all(L.is_ref(p['title']) and L.is_ref(p['message']) for p in _nested), _nested)
check('...each naming an entry that holds the text',
      [L.entry_for(_cat, p['title'])['kind'] for p in _nested] == ['rich-string'] * 3)
_view = L.resolve(_cat)
_vacts = _view['screens'][0]['elements']['map']['b']['interactions'][0]['actions']
check('resolve() inlines them again',
      _vacts[0]['payload']['onResult']['failed'][0]['payload']['title']['values']['en'] == 'Failed',
      _vacts[0])
_fields = [w for w, kind, h, k in L.iter_fields(_cat)]
check('iter_fields() names the action that owns each outcome',
      sum('on failed' in w or 'on restored' in w or 'on denied' in w for w in _fields) == 6,
      _fields)

print('\nrename_locale(): rename a locale everywhere it is keyed')
# A real multi-locale export with a lowercase-region locale added the way a dashboard language
# list has served it: declared, translated in a few entries, and the default of nothing.
pt = copy.deepcopy(multi)
pt['localization']['locales'].append({'id': 'pt-br', 'code': 'pt-br', 'name': 'Portuguese'})
_with_pt = [cid for cid, e in pt['localization']['content'].items()
            if 'sr' in e.get('values', {})][:5]
for cid in _with_pt:
    vals = pt['localization']['content'][cid]['values']
    pt['localization']['content'][cid]['values'] = dict(
        list(vals.items())[:1] + [('pt-br', copy.deepcopy(vals['sr']))] + list(vals.items())[1:])
env = {'config': pt, 'remote_configs': [{'locale': 'en', 'data': '{}'},
                                         {'locale': 'pt-br', 'data': '{"a": 1}'}],
       'status': 'draft', 'updated_at': 1}
_before = json.dumps(env)
out_env, counts = L.rename_locale(env, 'pt-br', 'pt-BR')
check('nothing named pt-br is left anywhere', '"pt-br"' not in json.dumps(out_env),
      json.dumps(out_env)[:200])
check('the input document is not mutated', json.dumps(env) == _before)
check('the locale entry carries the new id and code, name kept',
      {'id': 'pt-BR', 'code': 'pt-BR', 'name': 'Portuguese'}
      in out_env['config']['localization']['locales'])
check('every values map that had the locale is renamed, and counted',
      counts == {'locales': 1, 'defaultLocale': 0, 'values': len(_with_pt), 'remote_configs': 1},
      counts)
_vals = out_env['config']['localization']['content'][_with_pt[0]]['values']
check('a renamed key keeps its position in the map, so the diff is the rename alone',
      list(_vals)[1] == 'pt-BR', list(_vals))
check('the renamed value is the same value',
      _vals['pt-BR'] == env['config']['localization']['content'][_with_pt[0]]['values']['pt-br'])
check('remote_configs follow, the other entries untouched',
      out_env['remote_configs'] == [{'locale': 'en', 'data': '{}'},
                                    {'locale': 'pt-BR', 'data': '{"a": 1}'}])
check('the envelope keeps its other keys',
      out_env['status'] == 'draft' and out_env['updated_at'] == 1)
_warn = 'are not `language[-Script][-REGION]`'
check('verify-config is silent on pt-br: the publish writes one casing out', _warn not in verify(pt))
_after = verify(out_env['config'])
check('...and after the rename', _warn not in _after, _after[-300:])

_def = copy.deepcopy(pt)
_def['localization']['defaultLocale'] = 'pt-br'
_def['defaultLocale'] = 'pt-br'
_out, _c = L.rename_locale(_def, 'pt-br', 'pt-BR')
check('defaultLocale follows, in the catalog and in the legacy echo',
      _out['localization']['defaultLocale'] == 'pt-BR' and _out['defaultLocale'] == 'pt-BR'
      and _c['defaultLocale'] == 2, _c)

inline = {'schemaVersion': 12, 'locales': [{'id': 'en', 'code': 'en', 'name': 'English'},
                                          {'id': 'pt-br', 'code': 'pt-br', 'name': 'Portuguese'}],
          'defaultLocale': 'en',
          'screens': [{'id': 's', 'elements': {'map': {'t': {'id': 't', 'type': 'text', 'props': {
              'content': {'_localizable': True, 'values': {'en': 'Hi', 'pt-br': 'Oi'}}}}},
              'hierarchy': {'id': 'root', 'children': [{'id': 't'}]}}}]}
_out, _c = L.rename_locale(inline, 'pt-br', 'pt-BR')
check('an inline (not yet catalogued) value is renamed too',
      _out['screens'][0]['elements']['map']['t']['props']['content']['values']
      == {'en': 'Hi', 'pt-BR': 'Oi'} and _c['values'] == 1, _c)


def _refusal(fn):
    try:
        fn()
    except L.RenameError as exc:
        return str(exc)
    return ''


check('a target the document already has is refused: renaming onto it merges two locales',
      'already' in _refusal(lambda: L.rename_locale(multi, 'sr', 'sr-Latn')))
_stray = copy.deepcopy(inline)
_stray['screens'][0]['elements']['map']['t']['props']['content']['values']['pt-BR'] = 'Olá'
check('a target only a values map carries (undeclared) is refused too',
      'values map' in _refusal(lambda: L.rename_locale(_stray, 'pt-br', 'pt-BR')))
check('a target the publish refuses is refused',
      'the publish refuses it' in _refusal(lambda: L.rename_locale(pt, 'sr', 'english')))
check('a locale the document does not have is refused, naming what it has',
      "'de'" in _refusal(lambda: L.rename_locale(multi, 'de', 'de-DE')))
check('renaming to the same name is refused', bool(_refusal(lambda: L.rename_locale(multi, 'en', 'en'))))

with tempfile.TemporaryDirectory() as tmp:
    src, dst = os.path.join(tmp, 'in.json'), os.path.join(tmp, 'out.json')
    json.dump(env, open(src, 'w'))
    r = subprocess.run([sys.executable, GEN, 'rename', src, 'pt-br', 'pt-BR', '--out', dst],
                       capture_output=True, text=True)
    check('the CLI renames into --out and exits 0', r.returncode == 0
          and json.load(open(dst)) == out_env, r.stdout + r.stderr)
    check('the CLI says remote configs must go back with the config',
          '--remote-configs' in r.stdout, r.stdout)
    os.unlink(dst)
    r = subprocess.run([sys.executable, GEN, 'rename', src, 'en', 'pt-br', '--out', dst],
                       capture_output=True, text=True)
    check('a refused rename exits 2 and writes nothing',
          r.returncode == 2 and not os.path.exists(dst), r.stdout + r.stderr)
    r = subprocess.run([sys.executable, GEN, 'rename', src, 'pt-br'], capture_output=True,
                       text=True)
    check('rename without a target prints usage and exits 2', r.returncode == 2, r.stderr)

print('\ncopies')
a, b = open(GEN, 'rb').read(), open(AUD, 'rb').read()
check('flow-generator and flow-audit ship byte-identical localization.py', a == b,
      'cp plugin/skills/flow-generator/references/localization.py plugin/skills/flow-audit/references/')
check('flow-generator and paywall-compliance ship byte-identical localization.py',
      a == open(SC, 'rb').read(),
      'cp plugin/skills/flow-generator/references/localization.py '
      'plugin/skills/paywall-compliance/references/')

print()
if fails:
    print(f'{len(fails)} FAILED')
    for f in fails:
        print(f'  - {f}')
    sys.exit(1)
print('all passed')
