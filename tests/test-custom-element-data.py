#!/usr/bin/env python3
"""Calibration for the Data of a custom element — `flowkit.data_field()`, `data_row()`,
`custom_element(fixed_values=, variable_rows=)`, `catalog_data()` and their checks in
`references/verify-config.py`.

Repo-only. Runs the shipped checker as a subprocess, so nothing writes a `__pycache__` into
`references/`; imports flowkit with bytecode writing off, as `test-flowkit.py` does.

`props.fixedValues` is the list of fields the native view reads, `{id, name, valueType, value
[, includeInLocalizations]}`: a Number or Boolean holds its value, a Text or Image holds a `{_lid}`
ref to a `rich-string` or `image` entry of its own. `props.variableRows` ties a field to a flow
variable, `{id, fieldName, variableId, direction}` with `toView`, `toVariable` or `both`.

    ERROR   -- a field or row that is not the strict shape; an unknown value type or direction; a
               Number that is not finite; a Boolean that is not true or false; a Text or Image
               value that is not a ref, names no entry or an entry of another kind, or has no
               default-language value; a Text entry with paragraphs; a field name that is empty,
               padded or repeated; a row field name read or written by two rows; a row with no
               declared variable, a variable that is not a String, Number or Boolean, or a
               message row on a variable that is not app-set; a message row in a reusable
               component; one Type and ID twice on a screen when one box has a message row; a
               toView row on a value the flow does not have or a row cannot send (sdk.version,
               loader progress, a multi choice list, a fixed product); a row the message writes
               on an Element, Product or System variable; a selected-product row whose
               product group is not on its screen, or (in a component) on one screen that
               places it
    WARNING -- a toView row on `<group>.selectedOptionTitle` when an option of that single choice
               group has no Title (`customTitle`): the view gets empty text; it publishes
    SILENT  -- every real export; valid Data of every value type and direction; a toView row on
               each bindable Element, Product and System variable; a switch-off
               Text that keeps a second language in the catalog; one Type and ID twice with no
               message row (the old warning stays)

flowkit raises on every ERROR shape it can be asked to build.

Usage: python3 tests/test-custom-element-data.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFS = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
VERIFY = os.path.join(REFS, 'verify-config.py')
sys.dont_write_bytecode = True
sys.path.insert(0, REFS)
import flowkit as fk

fails = []


def check(name, cond, detail=''):
    if cond:
        print(f'ok    {name}')
    else:
        fails.append(name)
        print(f'FAIL  {name} {detail}')


def report(cfg):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(cfg, f)
    try:
        r = subprocess.run([sys.executable, '-B', VERIFY, f.name], capture_output=True, text=True)
    finally:
        os.unlink(f.name)
    if r.returncode == 2:
        return r.returncode, (r.stdout + r.stderr).splitlines()
    return r.returncode, [l.strip() for l in r.stdout.splitlines() if 'custom element' in l]


def fires(name, cfg, needle):
    code, lines = report(cfg)
    check(name, code == 1 and any(l.startswith('ERROR:') and needle in l for l in lines),
          f'expected ERROR {needle!r}, got exit {code} and {lines}')


def silent(name, cfg):
    code, lines = report(cfg)
    check(name, code == 0 and not [l for l in lines if l.startswith('ERROR:')],
          f'expected no error, got exit {code} and {lines}')


def raises(name, fn, needle):
    try:
        fn()
    except (ValueError, TypeError) as e:
        check(name, needle in str(e), f'raised without {needle!r}: {e}')
        return
    check(name, False, 'did not raise')


UPLOAD = {'id': 516395, 'url': 'https://media.example.com/avatar.png', 'name': 'avatar.png',
          'preview_base64': 'UklGRhQJAABXRUJQVlA4'}
LOCALES = (('en', 'English'), ('de', 'German'))


def variables():
    return {'name': fk.app_value('user_name', fallback='there'),
            'age': fk.app_value('user_age', value_type='number', fallback=0),
            'zoom': fk.number_variable('map_zoom', 5),
            'level': fk.app_value('app_level', value_type='number', fallback=1)}


def element(v, *, fixed=None, rows=None, type_='map', id_='gyms'):
    if fixed is None:
        fixed = [fk.data_field('title', 'text', {'en': ['Hi, ', fk.Var(v['name'])],
                                                 'de': ['Hallo, ', fk.Var(v['name'])]},
                               include_in_localizations=True),
                 fk.data_field('avatar', 'image', UPLOAD),
                 fk.data_field('radius_km', 'number', 2.5),
                 fk.data_field('dark', 'boolean', False)]
    if rows is None:
        rows = [fk.data_row('zoom', v['zoom'], 'toView'),
                fk.data_row('age', v['age'], 'toVariable'),
                fk.data_row('level', v['level'], 'both')]
    return fk.custom_element(type_, id_, fixed_h=240, fallback=[fk.text('Map')],
                             fixed_values=fixed, variable_rows=rows)


def build(nodes, v, components=None, *, locales=LOCALES, default_locale='en'):
    return fk.config(screens=[fk.screen('scr_main', nodes, caption='scr_main')], locales=locales,
                     default_locale=default_locale,
                     variables=list(v.values()), components=components,
                     colors=[('ink', 'Ink', '#111114', '#F5F5F7')],
                     typography=[('body', 'Body', 16, 'regular')])


def the_element(cfg):
    return next(e for e in cfg['screens'][0]['elements']['map'].values()
                if e['type'] == 'custom-element')


# ---- what flowkit emits ------------------------------------------------------------------

v = variables()
good = build([element(v)], v)
props = the_element(good)['props']
content = good['localization']['content']
by_name = {f['name']: f for f in props['fixedValues']}
check('fixedValues keep the authored order with the strict keys',
      [f['name'] for f in props['fixedValues']] == ['title', 'avatar', 'radius_km', 'dark']
      and all(set(f) <= {'id', 'name', 'valueType', 'value', 'includeInLocalizations'}
              for f in props['fixedValues']))
check('a Number and a Boolean hold their value',
      by_name['radius_km']['value'] == 2.5 and by_name['dark']['value'] is False)
check('a Text is a ref to its own rich-string entry with every language and its token',
      content[by_name['title']['value']['_lid']] == {
          'kind': 'rich-string',
          'values': {'en': [{'type': 'text', 'text': 'Hi, '},
                            {'type': 'variable', 'attrs': {'variableId': 'var_user_name'}}],
                     'de': [{'type': 'text', 'text': 'Hallo, '},
                            {'type': 'variable', 'attrs': {'variableId': 'var_user_name'}}]}})
check('an Image is a ref to its own image entry from the upload record, switch off by omission',
      content[by_name['avatar']['value']['_lid']] == {
          'kind': 'image', 'values': {'en': {'url': UPLOAD['url'], 'id': '516395',
                                             'previewValue': UPLOAD['preview_base64']}}}
      and 'includeInLocalizations' not in by_name['avatar']
      and by_name['title']['includeInLocalizations'] is True)
check('variableRows keep the order and name the variable by id',
      [(r['fieldName'], r['variableId'], r['direction']) for r in props['variableRows']] == [
          ('zoom', 'var_map_zoom', 'toView'), ('age', 'var_user_age', 'toVariable'),
          ('level', 'var_app_level', 'both')])
# external: reusing authoring input gives each element an independent stored value.
shared = fk.data_field('title', 'text', ['Map'])
reused = build([element(v, fixed=[shared], rows=[], id_=name)
                for name in ('first', 'second')], v)
reused_refs = [e['props']['fixedValues'][0]['value']['_lid']
               for e in reused['screens'][0]['elements']['map'].values()
               if e['type'] == 'custom-element']
first, second = (reused['localization']['content'][ref] for ref in reused_refs)
first['values']['en'][0]['text'] = 'Changed'
check('reusing a field object mints two independent catalog entries',
      len(set(reused_refs)) == 2 and second['values']['en'][0]['text'] == 'Map',
      repr(reused_refs))

check('an element with no Data carries neither prop',
      not {'fixedValues', 'variableRows'} & set(fk.custom_element(
          'map', 'x', fixed_h=200, fallback=[fk.text('Map')])['props']))
silent('valid Data of every value type and direction', good)


def equations(cfg):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(cfg, f)
    try:
        out = subprocess.run([sys.executable, '-B', VERIFY, f.name], capture_output=True,
                             text=True).stdout.splitlines()
    finally:
        os.unlink(f.name)
    at = next((i for i, l in enumerate(out) if 'Variables rows, as the builder shows them' in l),
              None)
    return None if at is None else [l.strip() for l in out[at + 1:] if l.startswith('     ')]


check('verify-config prints each row as the builder\'s equation, by variable name, with words',
      equations(good) == [
          'scr_main, `map`/`gyms`: `zoom` = `map_zoom` '
          '(your view reads `zoom`, which holds the flow\'s `map_zoom`)',
          'scr_main, `map`/`gyms`: `user_age` = `age` '
          '(your view sends `age`, and the flow keeps it in `user_age`)',
          'scr_main, `map`/`gyms`: `level` <-> `app_level` '
          '(your view reads and sends `level`, which is the flow\'s `app_level`)'],
      repr(equations(good)))
check('verify-config prints no Variables rows block for a box without rows',
      equations(build([element(v, rows=[])], v)) is None)
token_only = build([element(v, fixed=[fk.data_field('title', 'text', [fk.Var(v['name'])])])], v)
silent('a Default Text can consist of a variable token', token_only)

# ---- flowkit refuses what the publish stops ------------------------------------------------

for name, fn, needle in [
    ('a value type outside the four', lambda: fk.data_field('x', 'video', 1), 'value_type'),
    ('an empty field name', lambda: fk.data_field('', 'number', 1), 'empty'),
    ('a padded field name', lambda: fk.data_field(' zoom', 'number', 1), 'padded'),
    ('a Number that is not finite', lambda: fk.data_field('x', 'number', float('inf')), 'finite'),
    ('a Boolean that is a number', lambda: fk.data_field('x', 'boolean', 1), 'True or False'),
    ('a Number that is a Boolean', lambda: fk.data_field('x', 'number', True), 'finite'),
    ('a Text with a formatted span',
     lambda: fk.data_field('x', 'text', [fk.Span('Hi', bold=True)]), 'plain text'),
    ('a Text with a product price token',
     lambda: fk.data_field('x', 'text', [fk.Var('p1.prod_price')]), 'product variable'),
    ('an Image from a bare URL', lambda: fk.data_field('x', 'image', UPLOAD['url']), 'record'),
    ('the switch on a Number',
     lambda: fk.data_field('x', 'number', 1, include_in_localizations=True), 'Text and Image'),
    ('a direction outside the three', lambda: fk.data_row('x', v['age'], 'in'), 'direction'),
    ('a message row on a variable that is not app-set',
     lambda: fk.data_row('zoom', v['zoom'], 'toVariable'), 'app-set'),
    ('a row on a Date variable',
     lambda: fk.data_row('d', fk.date_variable('d', '2026-01-01'), 'toView'), 'String, Number'),
    ('two fields with one name across value types',
     lambda: element(v, fixed=[fk.data_field('a', 'number', 1),
                               fk.data_field('a', 'boolean', True)]), 'two fields'),
    ('one field name read by two rows',
     lambda: element(v, rows=[fk.data_row('a', v['zoom'], 'toView'),
                              fk.data_row('a', v['age'], 'both')]), 'read by two rows'),
    ('a Text with no default-language value',
     lambda: build([element(v, fixed=[fk.data_field('t', 'text', {'de': 'Hallo'},
                                                    include_in_localizations=True)])], v),
     "no 'en' value"),
    ('an empty Default Text part',
     lambda: build([element(v, fixed=[fk.data_field('t', 'text', [''])])], v),
     "no 'en' value"),
    ('a switch-off Text with a second language',
     lambda: fk.data_field('t', 'text', {'en': 'Hi', 'de': 'Hallo'}), 'off'),
    ('a row whose variable the flow does not declare',
     lambda: build([element(v, rows=[fk.data_row('a', 'var_nope', 'toView')])], v),
     'does not declare'),
    ('one Type and ID twice on a screen when one has a message row',
     lambda: build([element(v), element(v, fixed=[], rows=[])], v), 'share Type'),
    ('a message row in a reusable component',
     lambda: fk.config(screens=[fk.screen('scr_main', [fk.text('x')], caption='scr_main')], variables=list(v.values()),
                       components={'cmp_map': {'map': {'ce': {
                           'id': 'ce', 'type': 'custom-element', 'props': {
                               'customType': 'map', 'customElementId': 'gyms',
                               'variableRows': [fk.data_row('age', v['age'], 'toVariable')]}}},
                           'hierarchy': {'id': 'root', 'children': [{'id': 'ce'}]}}},
                       colors=[('ink', 'Ink', '#111114', '#F5F5F7')],
                       typography=[('body', 'Body', 16, 'regular')]), 'reusable component'),
]:
    raises(f'flowkit refuses {name}', fn, needle)

# ---- the checker: one injected defect per row ----------------------------------------------


def mutated(fn):
    cfg = copy.deepcopy(good)
    fn(cfg, the_element(cfg)['props'], cfg['localization']['content'])
    return cfg


def _field(p, name):
    return next(f for f in p['fixedValues'] if f['name'] == name)


def _row(p, name):
    return next(r for r in p['variableRows'] if r['fieldName'] == name)


for name, fn, needle in [
    ('an unknown key on a field', lambda c, p, k: _field(p, 'dark').update(extra=1),
     'is not {id, name'),
    ('a field with no id', lambda c, p, k: _field(p, 'dark').pop('id'), 'is not {id, name'),
    ('an unknown value type', lambda c, p, k: _field(p, 'dark').update(valueType='style'),
     'valueType'),
    ('a Number held as a string', lambda c, p, k: _field(p, 'radius_km').update(value='2'),
     'finite number'),
    ('a Boolean held as 0', lambda c, p, k: _field(p, 'dark').update(value=0), 'true or false'),
    ('a Text written inline', lambda c, p, k: _field(p, 'title').update(value='Hi'),
     'ref to a rich-string'),
    ('a Text ref that names no entry', lambda c, p, k: _field(p, 'title').update(
        value={'_lid': 'lc_999'}), 'names no catalog entry'),
    ('an Image ref to a rich-string entry', lambda c, p, k: _field(p, 'avatar').update(
        value=_field(p, 'title')['value']), 'needs a image entry'),
    ('an Image with no default-language file',
     lambda c, p, k: k[_field(p, 'avatar')['value']['_lid']].update(values={}), "no 'en' value"),
    ('a Default Image with metadata and no URL',
     lambda c, p, k: k[_field(p, 'avatar')['value']['_lid']]['values'].update(en={'id': '123'}),
     "no 'en' value"),
    ('an empty Default Text node',
     lambda c, p, k: k[_field(p, 'title')['value']['_lid']]['values'].update(
         en=[{'type': 'text', 'text': ''}]), "no 'en' value"),
    ('a Text entry with paragraphs',
     lambda c, p, k: k[_field(p, 'title')['value']['_lid']]['values'].update(
         de=[{'type': 'paragraph', 'content': []}]), 'not plain text'),
    ('the switch on a Boolean', lambda c, p, k: _field(p, 'dark').update(
        includeInLocalizations=True), 'Text or Image field only'),
    ('a padded field name', lambda c, p, k: _field(p, 'dark').update(name='dark '), 'padded'),
    ('two fields with one name', lambda c, p, k: _field(p, 'dark').update(name='title'),
     'two fields are named'),
    ('a field name written as an array', lambda c, p, k: _field(p, 'dark').update(name=[]),
     'not a string'),
    ('a row name written as an object', lambda c, p, k: _row(p, 'zoom').update(fieldName={}),
     'not a string'),
    ('a translated title that loses the live variable',
     lambda c, p, k: k[_field(p, 'title')['value']['_lid']]['values'].update(de='Hallo'),
     'variable nodes differ'),
    ('an unknown direction', lambda c, p, k: _row(p, 'zoom').update(direction='in'),
     'direction'),
    ('a row with no variable id', lambda c, p, k: _row(p, 'zoom').pop('variableId'),
     'is not {id, fieldName'),
    ('a row on an undeclared variable', lambda c, p, k: _row(p, 'zoom').update(
        variableId='var_gone'), 'not declared'),
    ('a message row on a variable that is not app-set',
     lambda c, p, k: _row(p, 'zoom').update(direction='toVariable'), 'not app-set'),
    ('a row on an array variable', lambda c, p, k: c['variables'].append(
        {'id': 'var_list', 'name': 'list', 'valueType': 'string-array', 'value': []})
     or _row(p, 'zoom').update(variableId='var_list'), 'String, Number or Boolean'),
    ('one field name written by two rows', lambda c, p, k: _row(p, 'level').update(
        fieldName='age'), 'written by two rows'),
    ('fixedValues that is not a list', lambda c, p, k: p.update(fixedValues={}), 'is a list'),
]:
    fires(f'checker refuses {name}', mutated(fn), needle)


twin = build([element(v, rows=[fk.data_row('zoom', v['zoom'], 'toView')]),
              element(v, fixed=[], rows=[])], v)
silent('one Type and ID twice with no message row stays a warning', twin)
twin_sends = copy.deepcopy(twin)
next(e for e in twin_sends['screens'][0]['elements']['map'].values()
     if e['type'] == 'custom-element' and e['props'].get('variableRows'))['props'][
    'variableRows'].append(fk.data_row('age', v['age'], 'toVariable'))
fires('checker refuses one Type and ID twice when one box has a message row', twin_sends,
      'share Type')

# external: both public entry points use custom_element_identity.py
# to count the mounted component on the screen.
mounted = copy.deepcopy(twin_sends)
screen_content = mounted['screens'][0]['elements']
component_node = screen_content['hierarchy']['children'].pop()
component_ids = [component_node['id']] + [child['id'] for child in component_node['children']]
mounted['components'] = {'pb_map': {
    'map': {eid: screen_content['map'].pop(eid) for eid in component_ids},
    'hierarchy': {'id': 'root', 'children': [component_node]},
}}
silent('a component that is not mounted does not collide with a screen sender', mounted)
screen_content['hierarchy']['children'].append({'type': 'global', 'id': 'pb_map'})
fires('checker refuses a screen sender that collides with a mounted component', mounted,
      'share Type')
raises('flowkit refuses a screen sender that collides with a mounted component',
       lambda: fk.catalog_data(mounted), 'share Type')


def _in_component(cfg):
    scr = cfg['screens'][0]
    eid = next(k for k, e in scr['elements']['map'].items() if e['type'] == 'custom-element')
    cfg['components'] = {'cmp_map': {'map': {eid: scr['elements']['map'].pop(eid)},
                                     'hierarchy': {'id': 'root', 'children': [{'id': eid}]}}}
    scr['elements']['hierarchy']['children'] = [
        {'id': 'cmp_map'} if c['id'] == eid else c
        for c in scr['elements']['hierarchy']['children']]
    return cfg


fires('checker refuses a message row in a reusable component',
      _in_component(copy.deepcopy(good)), 'reusable component')

# A blank translation falls back to the Default with its live variable intact.
missing_translation = build([element(v, fixed=[
    fk.data_field('title', 'text', {'en': ['Hi, ', fk.Var(v['name'])], 'de': ['']},
                  include_in_localizations=True),
], rows=[])], v)
silent('a blank translation of a tokenized title falls back to Default', missing_translation)

kept = mutated(lambda c, p, k: _field(p, 'title').pop('includeInLocalizations'))
silent('a switch-off Text keeps its second language in the catalog', kept)
hidden = copy.deepcopy(kept)
hidden_ref = _field(the_element(hidden)['props'], 'title')['value']['_lid']
hidden['localization']['content'][hidden_ref]['values']['de'] = 'Earlier translation'
silent('a saved switch-off translation can differ from its current Default', hidden)

# external: dropping a hidden translation must appear in the write approval diff.
with tempfile.TemporaryDirectory() as tmp:
    before, after = (os.path.join(tmp, name) for name in ('before.json', 'after.json'))
    with open(before, 'w') as fh:
        json.dump(kept, fh)
    del hidden['localization']['content'][hidden_ref]['values']['de']
    with open(after, 'w') as fh:
        json.dump(hidden, fh)
    diff = subprocess.run([sys.executable, '-B', os.path.join(REFS, 'diff-config.py'),
                           before, after], capture_output=True, text=True)
    check('the approval diff reports removal of a switch-off translation',
          diff.returncode == 1 and 'fixedValues[0].value.values:de' in diff.stdout,
          diff.stdout + diff.stderr)

for path in sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures*', '*.json'))):
    with open(path) as fh:
        code, lines = report(json.load(fh))
    check(f'silent on {os.path.relpath(path, ROOT)}', not lines, f'{lines}')

# ---- a row on an Element, Product or System variable ----------------------------------------
# external: the publish lets a `field = variable` row send a value the flow already has into the
# view, typed as the view reads it, and stops a row the view's message writes on one of them.

PLAN = '11111111-2222-3333-4444-555555555555'


def label(words):
    return fk.text(fk.rich(words), preset='body', color_id='ink')


def reads_flow(rows, *, in_component=False):
    nodes = [fk.text_input('name'), fk.date_picker('born'),
             fk.number_picker('age', min=1, max=99, step=1, default=30, color_id='ink'),
             fk.selectable([label('Rock')], group_id='quiz', custom_id='rock', default=True),
             fk.selectable([label('Jazz')], group_id='quiz', custom_id='jazz'),
             fk.selectable([label('Remind me')], group_id='reminders'),
             fk.selectable([label('News')], group_id='topics', custom_id='news'),
             fk.loader('linear', custom_id='load'),
             fk.product([label('Plan')], product_id=PLAN, group_id='plans', default=True),
             element(v, fixed=[], rows=rows)]
    cfg = fk.config(screens=[fk.screen('scr_main', nodes, selectable_groups=[
        {'id': 'quiz', 'type': 'single_choice'}, {'id': 'reminders', 'type': 'toggle'},
        {'id': 'topics', 'type': 'multi_choice'}, {'id': 'plans', 'type': 'product'}], caption='scr_main')],
        locales=LOCALES, default_locale='en', variables=list(v.values()),
        colors=[('ink', 'Ink', '#111114', '#F5F5F7')],
        typography=[('body', 'Body', 16, 'regular')])
    if in_component:
        content = cfg['screens'][0]['elements']
        kids = content['hierarchy']['children']
        at = next(i for i, c in enumerate(kids)
                  if content['map'][c['id']]['type'] == 'custom-element')
        ids = [kids[at]['id']] + [child['id'] for child in kids[at].get('children') or []]
        cfg['components'] = {'pb_map': {
            'map': {i: content['map'].pop(i) for i in ids},
            'hierarchy': {'id': 'root', 'children': [kids[at]]}}}
        kids[at] = {'type': 'global', 'id': 'pb_map'}
    return cfg


for vid, kind in [
    ('name.value', 'text'), ('name.isValid', 'true or false'), ('age.value', 'a number'),
    ('born.value', 'a number'), ('born.isValid', 'true or false'),
    ('quiz.selectedOptionId', 'text'), ('quiz.selectedOptionTitle', 'text'),
    ('reminders.isActive', 'true or false'), ('load.isFinished', 'true or false'),
    ('plans.selectedProduct.prod_price', 'text'),
    ('plans.selectedProduct.offer_price', 'text'),
    ('plans.selectedProduct.intro_price', 'text'),
    ('plans.selectedProduct.is_free_trial', 'true or false'),
    ('plans.selectedProduct.has_intro_price', 'true or false'),
    ('system.platform', 'text'), ('system.region', 'text'), ('system.language', 'text'),
]:
    row = fk.data_row('shown', vid, 'toView')
    check(f'flowkit.data_row makes a toView row on {vid} by its dotted id',
          (row['variableId'], row['direction']) == (vid, 'toView'))
    cfg = reads_flow([row])
    silent(f'a toView row on {vid}', cfg)
    check(f'verify-config names the type the view reads for {vid} ({kind})',
          equations(cfg) == [f'scr_main, `map`/`gyms`: `shown` = `{vid}` (your view reads '
                             f'`shown` as {kind}, which holds the flow\'s `{vid}`)'],
          repr(equations(cfg)))

# external: custom_element_rows.py is the one list both entry points read.
import custom_element_rows
listed = custom_element_rows.bindable_reads(reads_flow([]), fk.PRODUCT_VAR_NAMES)
check('custom_element_rows lists no value a row cannot send',
      not {'sdk.version', 'load.progress', 'topics.selectedOptionIds', 'age.isValid',
           'plans.selectedProduct', f'{PLAN}.prod_price'} & set(listed), repr(sorted(listed)))
check('custom_element_rows lists each product field of the selected product once',
      sum(k.startswith('plans.selectedProduct.') for k in listed) == len(fk.PRODUCT_VAR_NAMES))

silent('a toView row on the selected product in a reusable component',
       reads_flow([fk.data_row('price', 'plans.selectedProduct.prod_price', 'toView')],
                  in_component=True))

# external: a selected-product row reads the product group of its own screen, as a condition or a
# text does. The publish stops it when the group is only on another screen, and in a reusable
# component when one screen that places the component has no such group.


def placed_twice():
    """The element in component `pb_map`, placed on scr_main (group `plans`) and scr_other (no
    group)."""
    cfg = reads_flow([], in_component=True)
    other = fk.config(screens=[fk.screen('scr_other', [label('Other')], caption='scr_other')], locales=LOCALES,
                      default_locale='en', colors=[('ink', 'Ink', '#111114', '#F5F5F7')],
                      typography=[('body', 'Body', 16, 'regular')])['screens'][0]
    other['elements']['hierarchy']['children'].append({'type': 'global', 'id': 'pb_map'})
    cfg['screens'].append(other)
    return cfg


def group_elsewhere():
    """The group `plans` on scr_main, the element on scr_other."""
    return fk.config(
        screens=[fk.screen('scr_main', [fk.product([label('Plan')], product_id=PLAN,
                                                   group_id='plans', default=True)],
                           selectable_groups=[{'id': 'plans', 'type': 'product'}], caption='scr_main'),
                 fk.screen('scr_other', [element(v, fixed=[], rows=[])], caption='scr_other')],
        locales=LOCALES, default_locale='en', variables=list(v.values()),
        colors=[('ink', 'Ink', '#111114', '#F5F5F7')],
        typography=[('body', 'Body', 16, 'regular')])


def with_row(cfg, vid):
    for holder in ([s['elements'] for s in cfg['screens']]
                   + list((cfg.get('components') or {}).values())):
        for e in holder['map'].values():
            if e['type'] == 'custom-element':
                e['props']['variableRows'] = [fk.data_row('price', vid, 'toView')]
    return cfg


for name, make, vid, refused in [
    ('the group on the same screen', lambda: reads_flow([]),
     'plans.selectedProduct.prod_price', False),
    ('the group only on another screen', group_elsewhere,
     'plans.selectedProduct.prod_price', True),
    ('a component on a screen with the group and a screen without it', placed_twice,
     'plans.selectedProduct.is_free_trial', True),
    ('a component on the screen with the group only', lambda: reads_flow([], in_component=True),
     'plans.selectedProduct.prod_price', False),
    ('a component with a system read on two screens', placed_twice, 'system.platform', False),
]:
    cfg = with_row(make(), vid)
    if refused:
        fires(f'checker refuses a {vid} row: {name}', cfg, 'not on screen scr_other')
        raises(f'flowkit refuses a {vid} row: {name}',
               lambda cfg=cfg: fk.catalog_data(copy.deepcopy(cfg)), 'not on screen scr_other')
    else:
        silent(f'a {vid} row: {name}', cfg)
        try:
            fk.catalog_data(copy.deepcopy(cfg))
            check(f'flowkit takes a {vid} row: {name}', True)
        except ValueError as exc:
            check(f'flowkit takes a {vid} row: {name}', False, str(exc))

for vid in ('sdk.version', 'load.progress', 'topics.selectedOptionIds', 'age.isValid',
            'plans.selectedProduct', f'{PLAN}.prod_price', 'plans.selectedProduct.price',
            'gone.value', 'system.timezone'):
    cfg = reads_flow([])
    the_element(cfg)['props']['variableRows'] = [fk.data_row('shown', vid, 'toView')]
    fires(f'checker refuses a toView row on {vid}', cfg, 'a row can send into the view')
    raises(f'flowkit refuses a toView row on {vid}',
           lambda vid=vid: reads_flow([fk.data_row('shown', vid, 'toView')]),
           'a row can send into the view')

for vid, way in [('plans.selectedProduct.prod_price', 'toVariable'),
                 ('system.platform', 'both'), ('name.value', 'both'),
                 ('reminders.isActive', 'toVariable')]:
    cfg = reads_flow([])
    the_element(cfg)['props']['variableRows'] = [
        {'id': 'R_w', 'fieldName': 'shown', 'variableId': vid, 'direction': way}]
    fires(f'checker refuses a {way} row on {vid}', cfg, 'only sends a value into the view')
    raises(f'flowkit.data_row refuses a {way} row on {vid}',
           lambda vid=vid, way=way: fk.data_row('shown', vid, way), 'only sends a value')

# external: a row on `<group>.selectedOptionTitle` sends the Title (`customTitle`) of the selected
# option; an option with no Title sends empty text. flowkit sets the Title and refuses an empty one.
for name, kw, title in [('a Title', {'custom_title': 'Rock'}, 'Rock'),
                        ('a Title and an ID', {'custom_id': 'rock', 'custom_title': 'Rock music'},
                         'Rock music'),
                        ('no Title', {}, None),
                        ('an empty Title', {'custom_title': ''}, ValueError),
                        ('a blank Title', {'custom_title': '  '}, ValueError),
                        ('a Title that is not text', {'custom_title': 5}, ValueError)]:
    make = lambda kw=kw: fk.selectable([label('Rock')], group_id='quiz', **kw)
    if title is ValueError:
        raises(f'flowkit.selectable refuses {name}', make, 'custom_title')
    else:
        got = make()['props'].get('customTitle')
        check(f'flowkit.selectable sets the option Title: {name}', got == title, repr(got))

titled = fk.config(screens=[fk.screen('scr_main', [
    fk.selectable([label('Rock')], group_id='quiz', custom_id='rock', custom_title='Rock',
                  default=True),
    fk.selectable([label('Jazz')], group_id='quiz', custom_id='jazz', custom_title='Jazz'),
    element(v, fixed=[], rows=[fk.data_row('genre', 'quiz.selectedOptionTitle', 'toView')])],
    selectable_groups=[{'id': 'quiz', 'type': 'single_choice'}], caption='scr_main')],
    locales=LOCALES, default_locale='en', variables=list(v.values()),
    colors=[('ink', 'Ink', '#111114', '#F5F5F7')], typography=[('body', 'Body', 16, 'regular')])
silent('a toView row on quiz.selectedOptionTitle with a Title on each option', titled)
check('each option of the built flow carries the Title the row sends',
      sorted(e['props'].get('customTitle') for e in titled['screens'][0]['elements']['map'].values()
             if e['type'] == 'selectable') == ['Jazz', 'Rock'])

# external: an option with no Title sends empty text into the view on a selectedOptionTitle row.
# It publishes, so the checker warns: it names the group, the option and the fix.


def title_rows(vid, jazz_title):
    """Group `quiz`: Rock with a Title; Jazz with `jazz_title` (None: no customTitle at all)."""
    cfg = copy.deepcopy(titled)
    for e in cfg['screens'][0]['elements']['map'].values():
        if e['type'] == 'selectable' and e['props'].get('customId') == 'jazz':
            e['props'].pop('customTitle', None)
            if jazz_title is not None:
                e['props']['customTitle'] = jazz_title
        if e['type'] == 'custom-element':
            e['props']['variableRows'] = [fk.data_row('genre', vid, 'toView')]
    return cfg


def title_warnings(cfg):
    code, lines = report(cfg)
    return code, [l for l in lines if l.startswith('warning:') and 'Title' in l]


for name, vid, jazz_title, warned in [
    ('an option with no Title', 'quiz.selectedOptionTitle', None, True),
    ('an option with an empty Title', 'quiz.selectedOptionTitle', '', True),
    ('an option with a blank Title', 'quiz.selectedOptionTitle', '  ', True),
    ('every option with a Title', 'quiz.selectedOptionTitle', 'Jazz', False),
    ('selectedOptionId and an option with no Title', 'quiz.selectedOptionId', None, False),
]:
    code, got = title_warnings(title_rows(vid, jazz_title))
    if warned:
        check(f'checker warns on a {vid} row: {name}',
              code == 0 and len(got) == 1 and all(w in got[0] for w in (
                  "group 'quiz'", "'jazz'", 'no Title', 'empty text', 'custom_title'))
              and "'rock'" not in got[0], f'exit {code}, {got}')
    else:
        check(f'checker is silent on a {vid} row: {name}', code == 0 and not got,
              f'exit {code}, {got}')

# ---- a fetched config: catalog_data() moves Data the localization catalog leaves inline ---

fetched = build([element(v, fixed=[], rows=[])], v)
target = the_element(fetched)
target['props']['fixedValues'] = [fk.data_field('note', 'text', 'Near you')]
before = len(fetched['localization']['content'])
fk.catalog_data(fetched)
check('catalog_data() gives a Text added to a fetched config its own entry',
      fk.localization.is_ref(target['props']['fixedValues'][0]['value'])
      and len(fetched['localization']['content']) == before + 1)
silent('a fetched config with Data added through catalog_data()', fetched)

# ---- a graft: a saved custom element lands with an entry of its own for each Text and Image ---

SNIPPET = os.path.join(REFS, 'snippet.py')
AUDIT = os.path.join(ROOT, 'plugin', 'skills', 'flow-audit', 'references', 'audit-flow.py')
with tempfile.TemporaryDirectory() as tmp:
    src, snip, dest, out = (os.path.join(tmp, n) for n in ('src.json', 's.json', 'dest.json',
                                                         'out.json'))
    with open(src, 'w') as fh:
        json.dump(kept, fh)
    destination = build([fk.text('Hello')], v)
    with open(dest, 'w') as fh:
        json.dump(destination, fh)
    eid = next(k for k, e in kept['screens'][0]['elements']['map'].items()
               if e['type'] == 'custom-element')
    run = lambda *a: subprocess.run([sys.executable, '-B', SNIPPET, *a], capture_output=True,
                                    text=True)
    run('extract', '--config', src, '--element', f'{eid}@scr_main', '--name', 'Map',
        '--out', snip)
    r = run('graft', '--config', dest, '--snippet', snip, '--screen', 'scr_main', '--out', out)
    grafted = json.load(open(out)) if os.path.exists(out) else {}
    fields = ((the_element(grafted)['props'] if grafted else {}).get('fixedValues') or [])
    localized = {f['name']: f['value'] for f in fields if f['valueType'] in ('text', 'image')}
    refs = {ref['_lid'] for ref in localized.values() if fk.localization.is_ref(ref)}
    check('a graft gives each Text and Image its own new catalog entry with all languages',
          r.returncode == 0 and set(localized) == {'title', 'avatar'} and len(refs) == 2
          and refs.isdisjoint(destination['localization']['content'])
          and all(fk.localization.entry_for(grafted, ref) == fk.localization.entry_for(
              kept, _field(the_element(kept)['props'], name)['value'])
                  for name, ref in localized.items()), r.stdout + r.stderr)
    if grafted:
        check('the graft preserves the switch-off state of the title',
              not _field(the_element(grafted)['props'], 'title').get('includeInLocalizations'))
        silent('the grafted config, a switch-off Text keeping its second language', grafted)

    def plan_and_graft(destination):
        with open(dest, 'w') as fh:
            json.dump(destination, fh)
        if os.path.exists(out):
            os.unlink(out)
        args = ('--config', dest, '--snippet', snip, '--screen', 'scr_main')
        return run('plan', *args), run('graft', *args, '--out', out)

    plan, graft = plan_and_graft(build([element(v, fixed=[], rows=[])], v))
    check('plan and graft disclose duplicate sender identity while graft still writes',
          plan.returncode == graft.returncode == 1
          and all('NEEDS YOU' in r.stdout and 'share Type' in r.stdout for r in (plan, graft))
          and os.path.exists(out), plan.stdout + plan.stderr + graft.stdout + graft.stderr)
    if os.path.exists(out):
        with open(out) as fh:
            fires('a graft with a disclosed duplicate remains a publish error', json.load(fh),
                  'share Type')

    french = build([fk.text('Bonjour')], v, locales=(('fr', 'French'),), default_locale='fr')
    plan, graft = plan_and_graft(french)
    check('plan and graft report filling the Default when the locale sets are disjoint',
          plan.returncode == graft.returncode == 0
          and all('WILL FILL     locales fr' in r.stdout for r in (plan, graft))
          and os.path.exists(out), plan.stdout + plan.stderr + graft.stdout + graft.stderr)
    if os.path.exists(out):
        with open(out) as fh:
            landed = json.load(fh)
        landed_title = _field(the_element(landed)['props'], 'title')
        source_title = _field(the_element(kept)['props'], 'title')
        expected = fk.localization.entry_for(kept, source_title['value'])['values']['en']
        check('graft retains the source Default in the destination catalog',
              fk.localization.entry_for(landed, landed_title['value'])['values'] == {'fr': expected})
        silent('the grafted config with a filled Default', landed)

    # A field with the switch off keeps its Default without asking for a translation.
    source = copy.deepcopy(kept)
    field = _field(the_element(source)['props'], 'title')
    entries = source['localization']['content']
    del entries[field['value']['_lid']]['values']['de']
    for entry in entries.values():
        if entry['kind'] == 'rich-text':
            entry['values']['de'] = entry['values']['en']
    for switch in (None, False, True):
        if switch is not None:
            field['includeInLocalizations'] = switch
        with open(src, 'w') as fh:
            json.dump(source, fh)
        run('extract', '--config', src, '--element', f'{eid}@scr_main', '--name', 'Map',
            '--out', snip)
        plan, graft = plan_and_graft(destination)
        check(f'plan and graft report the missing German Fixed Text only with switch on ({switch})',
              all(r.returncode == 0 and ('UNTRANSLATED  locales de' in r.stdout) is (switch is True)
                  for r in (plan, graft)), plan.stdout + plan.stderr + graft.stdout + graft.stderr)
        audit = subprocess.run([sys.executable, '-B', AUDIT, src, '--json'],
                               capture_output=True, text=True)
        missing = any(f['check'] == 'missing-translation'
                      for f in json.loads(audit.stdout)['findings'])
        check(f'flow audit counts the missing German Fixed Text only with switch on ({switch})',
              audit.returncode in (0, 1) and missing is (switch is True), audit.stdout)

    # A screen snippet carries its mounted components, including their localized Data.
    # An empty text node can survive in the catalog and needs the same fill as a missing value.
    german = build([fk.text('Hallo')], v, locales=(('de', 'German'),), default_locale='de')
    for target, german_text in ((french, 'Karte'), (german, ['']), (german, ['  ']),
                                (german, 'Karte')):
        target_locale = target['localization']['defaultLocale']
        fixed = [fk.data_field('title', 'text', {'en': 'Map', 'de': german_text},
                               include_in_localizations=True),
                 fk.data_field('avatar', 'image', UPLOAD)]
        source = build([element(v, fixed=fixed, rows=[]), fk.text('Welcome')], v)
        screen_content = source['screens'][0]['elements']
        node = screen_content['hierarchy']['children'].pop(0)
        ids = [node['id']] + [child['id'] for child in node['children']]
        source['components']['pb_map'] = {
            'map': {eid: screen_content['map'].pop(eid) for eid in ids},
            'hierarchy': {'id': 'root', 'children': [node]},
        }
        screen_content['hierarchy']['children'].insert(0, {'type': 'global', 'id': 'pb_map'})
        case = f'{target_locale}, German Text {german_text!r}'
        silent(f'the source config with a carried component ({case})', source)
        with open(src, 'w') as fh:
            json.dump(source, fh)
        extract = run('extract', '--config', src, '--screen', 'scr_main',
                      '--name', 'Map', '--out', snip)
        plan, graft = plan_and_graft(target)
        check(f'plan and graft fill the destination Default of a carried component ({case})',
              extract.returncode == plan.returncode == graft.returncode == 0
              and all(f'WILL FILL     locales {target_locale}' in r.stdout for r in (plan, graft))
              and os.path.exists(out), extract.stdout + extract.stderr + plan.stdout + plan.stderr
              + graft.stdout + graft.stderr)
        if os.path.exists(out):
            with open(out) as fh:
                landed = json.load(fh)
            landed_props = landed['components']['pb_map']['map'][node['id']]['props']
            source_props = source['components']['pb_map']['map'][node['id']]['props']
            title_locale = 'de' if target_locale == 'de' and german_text == 'Karte' else 'en'
            for name, origin in (('title', title_locale), ('avatar', 'en')):
                actual = fk.localization.entry_for(landed, _field(landed_props, name)['value'])
                original = fk.localization.entry_for(source, _field(source_props, name)['value'])
                check(f'graft uses the expected {name} Default in the component ({case})',
                      actual['values'] == {target_locale: original['values'][origin]})
            silent(f'the grafted config with Data inside a carried component ({case})', landed)

print()
if fails:
    print(f'{len(fails)} failed')
    sys.exit(1)
print('all passed')
