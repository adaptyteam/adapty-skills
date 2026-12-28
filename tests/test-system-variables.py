#!/usr/bin/env python3
"""Calibration for system variables — `flowkit.platform_is()` / `SYSTEM_VARIABLES` and the
system-variable checks in `references/verify-config.py`.

Repo-only. Runs the shipped checker as a subprocess and imports flowkit with bytecode writing
off, as `test-custom-tags.py` does.

`system.platform` is read-only device context: the transform service compiles it to the SDK's
own platform value, so nothing in the document produces it. The names in parentheses are the
service's issue codes:

    FIRES   -- a comparison with a value the SDK never reports (invalid_system_variable_value),
               in a visibility condition and in a conditional action; the id in text
               (unsupported_system_variable_use); a setVariable that writes it
               (invalid_action_payload)
    SILENT  -- `== 'ios'`, `!= 'android'`, with no `variables[]` entry

`sdk.version` (the installed SDK version) has its own rule, in `references/sdk_version.py`:

    FIRES   -- `==` on it, a threshold that is not `major.minor[.patch]`, the id in text, a
               setVariable value, `>=` on a variables[] entry named `sdk.version`
               (invalid_sdk_version_condition); `>=` on any other operand (refused as an
               invalid condition)
    SILENT  -- `>=` / `<` with a valid threshold in a visibility condition, a custom state, a
               conditional text case and a conditional action case, with no `variables[]` entry

Usage: python3 tests/test-system-variables.py    # 0 all pass, 1 a case regressed
"""
import copy, json, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFS = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
VERIFY = os.path.join(REFS, 'verify-config.py')
sys.dont_write_bytecode = True
sys.path.insert(0, REFS)
import flowkit as fk  # noqa: E402

MINE = re.compile(r'system\.platform|sdk\.version|sdk_version|invalid condition expression')
fails = []


def report(cfg):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(cfg, f)
    try:
        r = subprocess.run([sys.executable, VERIFY, f.name], capture_output=True, text=True)
    finally:
        os.unlink(f.name)
    if r.returncode == 2:
        raise RuntimeError(f'checker could not read the document:\n{r.stdout}{r.stderr}')
    return [l for l in (r.stdout + r.stderr).splitlines() if MINE.search(l)]


def fires(name, cfg, needle):
    lines = report(cfg)
    if any(needle in l for l in lines):
        print(f'ok    {name}')
    else:
        fails.append(name)
        print(f'FAIL  {name}: expected {needle!r}, got {lines}')


def silent(name, cfg):
    lines = report(cfg)
    if lines:
        fails.append(name)
        print(f'FAIL  {name}: expected silence, got {lines}')
    else:
        print(f'ok    {name}')


def raises(name, fn, needle):
    try:
        fn()
    except (ValueError, TypeError) as e:
        if needle in str(e):
            print(f'ok    {name}')
        else:
            fails.append(name)
            print(f'FAIL  {name}: raised without {needle!r}: {e}')
        return
    fails.append(name)
    print(f'FAIL  {name}: did not raise')


COLORS = [('bg', 'Background', '#FFFFFF', '#101014'), ('ink', 'Ink', '#111114', '#F5F5F7')]
TYPO = [('body', 'Body', 16, 'regular')]


def build(condition, variables=()):
    node = fk.text(fk.rich('Manage your subscription in App Store settings'), color_id='ink',
                   visibility=fk.when(condition))
    return fk.config(screens=[fk.screen('scr_main', [node], caption='scr_main', fill_=fk.fill('bg'))],
                     colors=COLORS, typography=TYPO, variables=list(variables))


def first_elem(cfg):
    return next(iter(cfg['screens'][0]['elements']['map'].values()))


def sdk_cases(good):
    at_least = fk.sdk_version_at_least('4.4')
    if at_least != {'type': '>=', 'left': {'type': 'var', 'variableId': 'sdk.version'},
                    'right': {'type': 'const', 'value': '4.4'}}:
        fails.append('sdk_version_at_least shape')
        print(f'FAIL  sdk_version_at_least builds the builder\'s comparison: {at_least}')
    raises('sdk_version_at_least refuses "4"', lambda: fk.sdk_version_at_least('4'),
           'major.minor')
    raises('sdk_version_below refuses a number', lambda: fk.sdk_version_below(4.4), 'major.minor')

    vis = build(fk.sdk_version_at_least('4.4.1'))
    silent('sdk.version >= in a visibility condition', vis)
    silent('sdk.version < in a visibility condition', build(fk.sdk_version_below('4.4')))
    silent('sdk.version beside another predicate',
           build(fk.all_(fk.sdk_version_at_least('4.4'), fk.platform_is('ios'))))

    act = copy.deepcopy(good)
    first_elem(act).setdefault('interactions', []).append({'id': 'int_tap', 'trigger': 'tap',
        'actions': [fk.conditional_action([(fk.sdk_version_below('4.4'), [])])]})
    silent('sdk.version in a conditional action case', act)

    st = copy.deepcopy(good)
    first_elem(st)['states'] = [{'id': 'st_new', 'type': 'custom', 'name': 'New SDK',
                                 'condition': fk.sdk_version_at_least('4.4'), 'props': {}}]
    silent('sdk.version in a custom state', st)

    sw = copy.deepcopy(good)
    first_elem(sw)['props']['content'] = {'_localizable': True, 'values': {'en': {
        'type': 'switch', 'cases': [[fk.sdk_version_at_least('4.4'),
                                     {'type': 'const', 'value': 'new'}]],
        'default': {'type': 'const', 'value': 'old'}}}}
    silent('sdk.version in a conditional text case', sw)

    eq = copy.deepcopy(vis)
    for o in fk._walk_dicts(eq['screens']):
        if o.get('type') == '>=':
            o['type'] = '=='
    fires('verify-config: == on sdk.version', eq, 'invalid_sdk_version_condition')
    raises('config() refuses == on sdk.version',
           lambda: build(fk.eq(fk.ref('sdk.version'), fk.lit('4.4'))), 'invalid_sdk_version_condition')

    thr = copy.deepcopy(vis)
    for o in fk._walk_dicts(thr['screens']):
        if o.get('type') == 'const' and o.get('value') == '4.4.1':
            o['value'] = '4.x'
    fires('verify-config: a threshold that is not a version', thr, 'invalid_sdk_version_condition')

    txt = copy.deepcopy(good)
    first_elem(txt)['props']['content'] = {'_localizable': True, 'values': {'en': {
        'type': 'doc', 'content': [{'type': 'paragraph', 'content': [
            {'type': 'variable', 'attrs': {'variableId': 'sdk.version'}}]}]}}}
    fires('verify-config: sdk.version in text', txt, 'invalid_sdk_version_condition')

    setv = copy.deepcopy(good)
    first_elem(setv).setdefault('interactions', []).append({'id': 'int_tap', 'trigger': 'tap',
        'actions': [{'id': 'act_x', 'type': 'setVariable', 'payload': [
            {'type': 'assign', 'left': {'type': 'var', 'variableId': 'flag'},
             'right': {'type': 'var', 'variableId': 'sdk.version'}}]}]})
    setv['variables'] = [{'id': 'flag', 'name': 'flag', 'valueType': 'string', 'value': ''}]
    fires('verify-config: sdk.version as a setVariable value', setv,
          'invalid_sdk_version_condition')

    other = copy.deepcopy(good)
    other['variables'] = [{'id': 'score', 'name': 'score', 'valueType': 'number', 'value': 0}]
    first_elem(other)['props']['visibility'] = {'type': 'conditional', 'condition': {
        'type': '&&', 'predicates': [{'type': '>=', 'left': {'type': 'var', 'variableId': 'score'},
                                      'right': {'type': 'const', 'value': 3}}]}}
    fires('verify-config: >= on another operand', other, 'invalid condition expression')

    shadow = copy.deepcopy(vis)
    shadow['variables'] = [{'id': 'sdk.version', 'name': 'sdk.version', 'valueType': 'string',
                            'value': ''}]
    fires('verify-config: >= on a variables[] entry named sdk.version', shadow,
          'invalid_sdk_version_condition')


def main():
    ios = fk.platform_is('ios')
    if ios != {'type': '==', 'left': {'type': 'var', 'variableId': 'system.platform'},
               'right': {'type': 'const', 'value': 'ios'}}:
        fails.append('platform_is shape')
        print(f'FAIL  platform_is builds the builder\'s comparison: {ios}')
    raises('platform_is refuses a value the SDK never reports', lambda: fk.platform_is('huawei'),
           'reports no other value')

    good = build(ios)
    silent('a platform condition resolves without a variables[] entry', good)
    silent('!= android is legal', build(fk.neq(fk.ref('system.platform'), fk.lit('android'))))
    raises('config() refuses a comparison with huawei',
           lambda: build(fk.eq(fk.ref('system.platform'), fk.lit('huawei'))), 'never reports')

    bad = copy.deepcopy(good)
    for o in fk._walk_dicts(bad['screens']):
        if o.get('type') == 'const' and o.get('value') == 'ios':
            o['value'] = 'huawei'
    fires('verify-config: comparison with huawei', bad, 'invalid_system_variable_value')

    act = copy.deepcopy(good)
    elem = next(iter(act['screens'][0]['elements']['map'].values()))
    elem.setdefault('interactions', []).append({'id': 'int_tap', 'trigger': 'tap', 'actions': [
        fk.conditional_action([(fk.eq(fk.ref('system.platform'), fk.lit('web')), [])])]})
    fires('verify-config: comparison inside a conditional action', act,
          'invalid_system_variable_value')

    txt = copy.deepcopy(good)
    elem = next(iter(txt['screens'][0]['elements']['map'].values()))
    elem['props']['visibility'] = {'type': 'visible'}
    elem.setdefault('interactions', []).append({'id': 'int_tap', 'trigger': 'tap', 'actions': [
        {'id': 'act_x', 'type': 'setVariable', 'payload': [
            {'type': 'assign', 'left': {'type': 'var', 'variableId': 'system.platform'},
             'right': {'type': 'const', 'value': 'ios'}}]}]})
    elem['props']['content'] = {'_localizable': True, 'values': {'en': {'type': 'doc', 'content': [
        {'type': 'paragraph', 'content': [
            {'type': 'variable', 'attrs': {'variableId': 'system.platform'}}]}]}}}
    fires('verify-config: system variable in text', txt, 'unsupported_system_variable_use')
    fires('verify-config: setVariable writes it', txt, 'read-only')

    sdk_cases(good)

    print(f'\n{len(fails)} failed' if fails else '\nall passed')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
