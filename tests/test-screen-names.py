#!/usr/bin/env python3
"""Screen names (schemaVersion 14): the migration 014 port in localization.py and its gates.

Repo-only. Admission: external behavior. The app opens a flow on a screen by the screen's name
and reads the name of each shown screen, so the names a skill writes must be the names the Flow
Builder writes, and the publish refuses a missing, bad or repeated name in a version 14 flow.

  1. `catalog()` gives a version 13 flow the names the builder's migration 014 gives it, BYTE FOR
     BYTE (document, key order and warnings), in each shipped copy, on every case in
     `tests/screen-names-oracle/`. A case file holds the input document and the output and
     warnings of the real TypeScript migration. `name-problems.json` holds, for each raw name,
     the builder's normalized name and the rule it breaks.
  2. A version 14 flow is catalogued, not refused; a version 15 flow is still refused.
  3. The `catalog` command does not count a renamed screen as a dropped value.
  4. A copy of a screen gets the next free number ('Plans' gives 'Plans 2'), never 'copy'.
  5. `verify-config.py` refuses a bad or repeated name and the reserved action id in a version 14
     flow, and only warns below 14, where the builder renames on load. A caption that is not a
     string is no name. It refuses a `screenShownAction` that is not a boolean ("Send screen
     shown events"; `flows config validate` refuses it).
"""
import copy, glob, importlib.util, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ORACLE = os.path.join(HERE, 'screen-names-oracle')
SKILLS = os.path.join(ROOT, 'plugin', 'skills')
COPIES = {name: os.path.join(SKILLS, name, 'references', 'localization.py')
          for name in ('flow-generator', 'flow-audit', 'paywall-compliance')}
VERIFY = os.path.join(SKILLS, 'flow-generator', 'references', 'verify-config.py')

fails = []


def check(name, cond, detail=''):
    print(f'  {"ok   " if cond else "FAIL "} {name}')
    if not cond:
        fails.append(f'{name} {detail}'.strip())


def load(name, path):
    spec = importlib.util.spec_from_file_location(f'localization_{name.replace("-", "_")}', path)
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    return mod


CASES = sorted(p for p in glob.glob(os.path.join(ORACLE, '*.json'))
               if os.path.basename(p) != 'name-problems.json')
PROBLEMS = json.load(open(os.path.join(ORACLE, 'name-problems.json')))

for skill, path in COPIES.items():
    L = load(skill, path)
    print(f'{skill}: catalog() against the builder migration 014 ({len(CASES)} cases)')
    for case_path in CASES:
        case = json.load(open(case_path))
        name = os.path.basename(case_path)[:-5]
        out, warnings = L.catalog(copy.deepcopy(case['input']))
        check(f'{name}: document identical, key order included',
              json.dumps(out) == json.dumps(case['expected']))
        check(f'{name}: warnings identical ({len(case["warnings"])})',
              json.dumps(warnings) == json.dumps(case['warnings']))
        again, w2 = L.catalog(out)
        check(f'{name}: idempotent', json.dumps(again) == json.dumps(out) and not w2)
    for row in PROBLEMS:
        normalized = L.normalize_screen_name(row['raw'])
        check(f'{row["raw"]!r}: normalized and judged as the builder does ({row["problem"]})',
              normalized == row['name'] and L.screen_name_problem(normalized) == row['problem'])
    for version, accepted in ((14, True), (15, False)):
        doc = {'schemaVersion': version, 'screens': [{'id': 's1', 'caption': 'Intro'}]}
        try:
            out, _ = L.catalog(doc)
            got = out['schemaVersion'] == 14
        except L.MigrationError as exc:
            got = False if accepted else 'newer than 14' in str(exc)
        check(f'a version {version} flow is {"catalogued" if accepted else "refused as newer"}',
              got)
    # A copy of a screen gets the next free number, as the builder gives it; no 'copy'.
    for name, taken, want in (('Plans', ['Plans'], 'Plans 2'),
                              ('Plans', ['Plans', 'Plans 2'], 'Plans 3'),
                              ('Plans 2', ['Plans', 'Plans 2'], 'Plans 3'),
                              ('Plans', ['Plans', 'Plans 3'], 'Plans 2'),
                              (' Plans ', ['Plans'], 'Plans 2')):
        got = L.next_free_screen_name(name, taken)
        check(f'a copy of {name!r} with {taken} taken is {want!r}',
              got == want and 'copy' not in got.lower(), got)
    print()

print('localization.py catalog: a renamed screen is not a dropped value')
with tempfile.TemporaryDirectory() as tmp:
    for label, screens, code, needle in (
            ('two unnamed screens', [{'id': 'a'}, {'id': 'b'}], 0, 'RENAMED [screen-name-repaired]'),
            ('valid names', [{'id': 'a', 'caption': 'Intro'}], 0, '')):
        src = os.path.join(tmp, 'flow.json')
        with open(src, 'w') as f:
            json.dump({'schemaVersion': 13, 'screens': screens}, f)
        r = subprocess.run([sys.executable, '-B', COPIES['flow-generator'], 'catalog', src],
                           capture_output=True, text=True)
        check(f'{label}: exit {code}{", " + needle if needle else ""}',
              r.returncode == code and needle in r.stderr and 'DROPPED' not in r.stderr,
              r.stdout + r.stderr)

print('\nverify-config.py: the screen name rules')


def screen(sid, caption=None, actions=()):
    s = {'id': sid, 'props': {}, 'elements': {
        'map': {f'{sid}_b': {'id': f'{sid}_b', 'type': 'stack', 'props': {},
                             'interactions': [{'trigger': 'tap', 'actions': list(actions)}]}},
        'hierarchy': {'id': 'root', 'children': [{'id': f'{sid}_b'}]}}, 'selectableGroups': []}
    if caption is not None:
        s['caption'] = caption
    return s


def doc(version, *screens):
    return {'schemaVersion': version, 'variables': [], 'components': {},
            'theme': {'colors': [], 'typography': []}, '_meta': {'icons': [], 'fonts': [],
                                                                  'screens': {}},
            'screens': list(screens), 'localization': {
                'locales': [{'id': 'en', 'code': 'en', 'name': 'English'}],
                'defaultLocale': 'en', 'content': {}}}


RESERVED = {'id': 'act_c', 'type': 'custom', 'payload': {'id': 'adapty_screen_shown'}}
ON = lambda cfg, value: dict(cfg, screenShownAction=value)
with tempfile.TemporaryDirectory() as tmp:
    for label, cfg, kind, needle in (
            ('v14 valid unique names', doc(14, screen('a', 'Intro'), screen('b', 'Plans')),
             None, ''),
            ('v14 names that differ only in case', doc(14, screen('a', 'Plans'),
                                                       screen('b', 'plans')), None, ''),
            ('v14 two screens named Intro', doc(14, screen('a', 'Intro'), screen('b', 'Intro ')),
             'ERROR', 'duplicate_screen_name'),
            ('v14 a screen with no name', doc(14, screen('a')), 'ERROR', 'invalid_screen_name'),
            ('v14 an emoji name', doc(14, screen('a', 'Hi \U0001F389')), 'ERROR', 'has an emoji'),
            ('v14 the reserved action id', doc(14, screen('a', 'Intro', [RESERVED])), 'ERROR',
             'reserved_custom_action_id'),
            ('v14 the reserved action id, screen shown events off', ON(doc(
                14, screen('a', 'Intro', [RESERVED])), False), 'ERROR', 'reserved_custom_action_id'),
            ('v14 the reserved action id names the setting', doc(
                14, screen('a', 'Intro', [RESERVED])), 'ERROR', 'when "Send screen shown events" is on'),
            ('v14 a caption that is a number', doc(14, screen('a', 5)), 'ERROR',
             'invalid_screen_name'),
            ('v14 a caption that is an object', doc(14, screen('a', {'en': 'Intro'})), 'ERROR',
             'invalid_screen_name'),
            ('v13 a caption that is a number', doc(13, screen('a', 5)), 'warning',
             "to 'Screen 1'"),
            ('v14 screenShownAction true', ON(doc(14, screen('a', 'Intro')), True), None, ''),
            ('v14 screenShownAction false', ON(doc(14, screen('a', 'Intro')), False), None, ''),
            ('v14 screenShownAction "true" (text)', ON(doc(14, screen('a', 'Intro')), 'true'),
             'ERROR', 'screenShownAction is'),
            ('v14 screenShownAction 1', ON(doc(14, screen('a', 'Intro')), 1), 'ERROR',
             'screenShownAction is'),
            ('v14 screenShownAction null', ON(doc(14, screen('a', 'Intro')), None), 'ERROR',
             'screenShownAction is'),
            ('v15 two screens named Intro: a newer version keeps the rules',
             doc(15, screen('a', 'Intro'), screen('b', 'Intro')), 'ERROR', 'duplicate_screen_name'),
            ('v15 valid unique names', doc(15, screen('a', 'Intro'), screen('b', 'Plans')),
             None, ''),
            ('v13 a screen with no name', doc(13, screen('a')), 'warning', "to 'Screen 1'"),
            ('v13 the reserved action id', doc(13, screen('a', 'Intro', [RESERVED])), 'warning',
             'adapty_screen_shown')):
        path = os.path.join(tmp, 'c.json')
        with open(path, 'w') as f:
            json.dump(cfg, f)
        r = subprocess.run([sys.executable, '-B', VERIFY, path], capture_output=True, text=True)
        lines = [l.strip() for l in r.stdout.splitlines()
                 if '_screen_name)' in l or 'renames it to' in l or 'adapty_screen_shown' in l
                 or 'screenShownAction' in l]
        if kind is None:
            check(f'{label}: no name finding', not lines, '\n'.join(lines))
        else:
            check(f'{label}: {kind} {needle}',
                  any(l.startswith(kind) and needle in l for l in lines)
                  and (kind == 'ERROR') == (r.returncode == 1), r.stdout)

print()
if fails:
    print(f'{len(fails)} FAILED')
    for f in fails:
        print('  -', f)
    sys.exit(1)
print('all passed')
