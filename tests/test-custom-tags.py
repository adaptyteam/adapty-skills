#!/usr/bin/env python3
"""Calibration for app-set variables and custom tags — `flowkit.app_value()`,
`on_app_value()`, `custom_action(arguments=...)` and their checks in
`references/verify-config.py`.

Repo-only. Runs the shipped checker as a subprocess, so nothing writes a `__pycache__` into
`references/`; imports flowkit with bytecode writing off, as `test-flowkit.py` does.

An app-set variable is a `variables[]` entry with `appSet: true` (a string, number or boolean),
or a string with the legacy custom tag field `external: true`, which counts as app-set too. The
app sends its value by the variable's `name` while the flow is open; logic may read it, and an On
app value route (`trigger: app-value`, `variableId`) runs on it. An app-set string is also a
custom tag in text, and the variable's `value` is the fallback the SDK shows when the app gives
none. The names in parentheses are the transform service's issue codes:

    ERROR   -- an `external` name that is invalid, reserved (`PRICE`, `price`, `TIMER_x`) or empty
               (custom_tag_invalid_name); an `external` name shared with another variable
               (custom_tag_duplicate_name); the same invalid, reserved or shared name on an
               `appSet` string with no `external` (the service takes it silently); a route on a missing, undeclared or not app-set
               variable, a route inside a reusable component; a custom action argument key that
               is empty, has leading or trailing spaces or repeats; an argument value that is not
               a variable or a string, finite number or boolean constant, or refers to an
               undeclared variable
    WARNING -- `external` on a non-string and `appSet` on another type (ignored); a word
               fallback of a text tag on a multi-locale flow; an empty fallback between two
               spaces; a screen that moves on only through On app value routes (flowkit raises);
               a text whose only variables are product fields and app-set strings (the value
               the app sends does not show there)
    SILENT  -- all real exports; a tag in plain text; a dotted and a hyphenated name; two regular
               variables sharing a name (out of scope, as in the service); an app-set variable or
               a legacy custom tag in a condition, conditional text, Set Variable, an alert or an
               On app value route; custom action arguments of each value kind; a waiting screen
               with a button, a timer or a reusable component's button as its way on

flowkit raises on every ERROR shape it can be asked to build, and refuses a fallback whose type
does not match. The last block ties `RESERVED_TAG_NAMES` in the two files together.

Usage: python3 tests/test-custom-tags.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, json, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFS = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
VERIFY = os.path.join(REFS, 'verify-config.py')
sys.dont_write_bytecode = True
sys.path.insert(0, REFS)
import flowkit as fk  # noqa: E402

MINE = re.compile(r'custom tag|external: true|appSet|On app value|argument')
fails = []


def report(cfg):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        if isinstance(cfg, str):
            f.write(cfg)
        else:
            json.dump(cfg, f)
    try:
        r = subprocess.run([sys.executable, VERIFY, f.name], capture_output=True, text=True)
    finally:
        os.unlink(f.name)
    if r.returncode == 2:
        raise RuntimeError(f'checker could not read the document:\n{r.stdout}{r.stderr}')
    return r.returncode, [line for line in (r.stdout + r.stderr).splitlines() if MINE.search(line)]


def fires(name, cfg, needle, *, severity=None):
    exit_code, lines = report(cfg)
    matched = [line for line in lines if needle in line]
    if severity is not None:
        expected_exit = 1 if severity == 'ERROR' else 0
        matched = [line for line in matched if line.lstrip().startswith(f'{severity}:')]
        if exit_code != expected_exit:
            matched = []
    check(name, bool(matched), f'expected {severity or "diagnostic"} {needle!r}, '
                              f'got exit {exit_code} and {lines}')


def silent(name, cfg, *, expect_success=False):
    exit_code, lines = report(cfg)
    check(name, not lines and (not expect_success or exit_code == 0),
          f'expected silence, got exit {exit_code} and {lines}')


def raises(name, fn, needle, exc=(ValueError, TypeError)):
    try:
        fn()
    except exc as e:
        if needle in str(e):
            print(f'ok    {name}')
            return
        fails.append(name)
        print(f'FAIL  {name}: raised without {needle!r}: {e}')
        return
    fails.append(name)
    print(f'FAIL  {name}: did not raise')


def check(name, cond, detail=''):
    if cond:
        print(f'ok    {name}')
    else:
        fails.append(name)
        print(f'FAIL  {name} {detail}')


COLORS = [('bg', 'Background', '#FFFFFF', '#101014'), ('ink', 'Ink', '#111114', '#F5F5F7')]
TYPO = [('body', 'Body', 16, 'regular')]


def build(parts, variables, extra=()):
    nodes = [fk.text(fk.rich(*parts), color_id='ink')] + list(extra)
    return fk.config(screens=[fk.screen('scr_main', nodes, caption='scr_main', fill_=fk.fill('bg'))], colors=COLORS,
                     typography=TYPO, variables=variables)


def app_set_cases():
    status = fk.app_value('registration_status', fallback='pending')
    vip = fk.app_value('is_vip', value_type='boolean', fallback=False)
    tries = fk.app_value('PRICE', value_type='number', fallback=0)
    legacy = {'id': 'var_user_name', 'name': 'user_name', 'valueType': 'string',
              'value': 'there', 'external': True}
    ordinary = {'id': 'var_nick', 'name': 'nick', 'valueType': 'string', 'value': 'x'}

    # --- flowkit ------------------------------------------------------------------------------
    check('app_value writes appSet and never the legacy external field',
          status == {'id': 'var_registration_status', 'name': 'registration_status',
                     'valueType': 'string', 'value': 'pending', 'appSet': True})
    check('an app-set number can use an SDK tag name without becoming an external tag',
          vip == {'id': 'var_is_vip', 'name': 'is_vip', 'valueType': 'boolean', 'value': False,
                  'appSet': True}
          and tries == {'id': 'var_PRICE', 'name': 'PRICE', 'valueType': 'number',
                        'value': 0, 'appSet': True})
    raises('a boolean fallback for a number is refused',
           lambda: fk.app_value('n', value_type='number', fallback=True), 'not a number')
    raises('a route on an ordinary variable is refused',
           lambda: fk.on_app_value(ordinary, fk.navigate_next()), 'not app-set')
    check('a route on a legacy custom tag builds',
          fk.on_app_value(legacy, fk.navigate_next())['variableId'] == 'var_user_name')
    raises('a route needs an action', lambda: fk.on_app_value(status), 'at least one action')
    with_fallback = fk.conditional_action(
        [(fk.eq(fk.ref(status['id']), 'created'), [fk.navigate('scr_done')])],
        default=[fk.navigate('scr_error')])
    check('an explicit fallback stays on an On app value route',
          fk.on_app_value(status, with_fallback)['actions'] == [with_fallback])

    def screens(route_var=status, extra=(), nodes_extra=(), way_on=True):
        done = fk.screen('scr_done', [fk.text(fk.rich('Done'), color_id='ink')], caption='scr_done',
                         fill_=fk.fill('bg'))
        route = fk.on_app_value(route_var, fk.conditional_action(
            [(fk.eq(fk.ref(status['id']), 'created'), [fk.navigate('scr_done')])]))
        not_now = [fk.stack([], actions=[fk.close()])] if way_on else []
        wait = fk.screen('scr_wait', [fk.text(fk.rich('Status: ', fk.Var(status)),
                                              color_id='ink')] + list(nodes_extra) + not_now, caption='scr_wait',
                         fill_=fk.fill('bg'), on_app_value=[route, *extra])
        return [wait, done]

    gated = fk.text(fk.rich('VIP'), color_id='ink')
    gated['props']['visibility'] = fk.when(fk.eq(fk.ref(vip['id']), True))
    send = fk.stack([], actions=[fk.custom_action('register', arguments={
        'email': fk.ref('email.value'), 'status': status, 'tries': 3, 'vip': True,
        'source': 'onboarding'})])
    email = fk.email_input('email', placeholder='Email')
    good = fk.config(screens=screens(nodes_extra=[gated, email, send]), colors=COLORS,
                     typography=TYPO, variables=[status, vip, tries])
    host = good['screens'][0]['elements']['map'][
        good['screens'][0]['elements']['hierarchy']['children'][0]['id']]
    route = next(i for i in host['interactions'] if i['trigger'] == 'app-value')
    check('the route keeps its variable and actions',
          set(route) == {'id', 'trigger', 'variableId', 'actions'}
          and route['variableId'] == 'var_registration_status'
          and route['actions'][0]['type'] == 'conditional')
    check('a case-only route has no default to intercept a later matching route',
          'default' not in route['actions'][0]['payload'])
    act = send['interactions'][0]['actions'][0]
    check('custom_action writes the argument rows in order, each value kind',
          act['payload']['arguments'] == [
              {'key': 'email', 'value': {'type': 'var', 'variableId': 'email.value'}},
              {'key': 'status', 'value': {'type': 'var', 'variableId': 'var_registration_status'}},
              {'key': 'tries', 'value': {'type': 'const', 'value': 3}},
              {'key': 'vip', 'value': {'type': 'const', 'value': True}},
              {'key': 'source', 'value': {'type': 'const', 'value': 'onboarding'}}],
          act['payload'])
    check('custom_action with no arguments stays id-only',
          fk.custom_action('x')['payload'] == {'id': 'x'})
    for key, why in (('', 'empty'), (' email', 'spaces'), ('email ', 'spaces'),
                     ('\ufeffemail', 'spaces'), (3, 'string')):
        raises(f'argument key {key!r} is refused',
               lambda k=key: fk.custom_action('x', arguments=[(k, 'a')]), why)
    raises('a repeated argument key is refused',
           lambda: fk.custom_action('x', arguments=[('email', 'a'), ('email', 'b')]), 'repeated')
    for value in (None, float('inf')):
        raises(f'argument constant {value!r} is refused',
               lambda v=value: fk.custom_action('x', arguments={'a': v}),
               'constant', exc=TypeError)
    raises('a route on an undeclared variable is refused by config()',
           lambda: fk.config(screens=screens(route_var='var_gone'), colors=COLORS,
                             typography=TYPO, variables=[status]), 'not an app-set')
    comp_route = {'id': 'int_c', **fk.on_app_value(status, fk.navigate_next())}
    raises('a route in a reusable component is refused by config()',
           lambda: fk.config(screens=screens(), colors=COLORS, typography=TYPO,
                             variables=[status],
                             components={'cmp_x': {'map': {'el_c': {
                                 'id': 'el_c', 'type': 'stack', 'props': {},
                                 'interactions': [comp_route]}}}}),
           'reusable component')
    raises('a screen that moves on only when the app answers is refused by config()',
           lambda: fk.config(screens=screens(way_on=False), colors=COLORS, typography=TYPO,
                             variables=[status]), 'only when the app')
    tick = fk.timer([], seconds=30)
    tick['interactions'] = [{'id': 'int_tick', 'trigger': 'timer-end',
                             'actions': [fk.navigate('scr_done')]}]
    try:
        fk.config(screens=screens(way_on=False, nodes_extra=[tick]), colors=COLORS,
                  typography=TYPO, variables=[status])
        check('a timer is a way on for a waiting screen', True)
    except ValueError as exc:
        check('a timer is a way on for a waiting screen', False, str(exc))
    tag_gated = fk.text(fk.rich('Max'), color_id='ink')
    tag_gated['props']['visibility'] = fk.when(fk.eq(fk.ref(legacy['id']), 'Max'))
    raises('external on an app-set number is refused',
           lambda: fk.config(screens=screens(), colors=COLORS, typography=TYPO,
                             variables=[status, dict(tries, external=True)]), 'no external')
    raises('a reserved name on a hand-written app-set string is refused by config()',
           lambda: fk.config(screens=screens(), colors=COLORS, typography=TYPO,
                             variables=[status, {'id': 'var_p', 'name': 'PRICE',
                                                 'valueType': 'string', 'value': '',
                                                 'appSet': True}]), 'reserved')
    legacy_route = fk.on_app_value(legacy, fk.navigate('scr_done'))
    check('a legacy custom tag in a condition and as a route variable builds',
          bool(fk.config(screens=screens(extra=[legacy_route], nodes_extra=[tag_gated]),
                         colors=COLORS, typography=TYPO, variables=[status, legacy])))

    # --- verify-config ------------------------------------------------------------------------
    # external: assert the command exit and diagnostic severity an agent sees.
    silent('an app-set config: condition, route, arguments', good, expect_success=True)
    sv = copy.deepcopy(good)
    first = sv['screens'][0]['elements']['map'][
        sv['screens'][0]['elements']['hierarchy']['children'][0]['id']]
    first['interactions'].append({'id': 'int_set', 'trigger': 'tap', 'actions': [
        fk.set_variable([('var_registration_status', 'created')])]})
    silent('an app-set variable written by setVariable', sv, expect_success=True)

    def route_of(c):
        m = c['screens'][0]['elements']['map']
        h = c['screens'][0]['elements']['hierarchy']['children'][0]['id']
        return next(i for i in m[h]['interactions'] if i['trigger'] == 'app-value')

    def mutate(fn):
        c = copy.deepcopy(good)
        fn(c)
        return c

    def drop_way_on(c):
        m = c['screens'][0]['elements']['map']
        for e in m.values():
            e['interactions'] = [it for it in e.get('interactions') or []
                                 if it.get('trigger') == 'app-value'
                                 or 'closeFlow' not in json.dumps(it)]
        return c
    fires('a screen that moves on only when the app answers', mutate(drop_way_on),
          'only when the app', severity='warning')

    def rename_status(name):
        return lambda c: next(v for v in c['variables']
                              if v['id'] == 'var_registration_status').update(name=name)
    fires('a reserved name on an app-set string with no external', mutate(rename_status('PRICE')),
          'app-set string', severity='ERROR')
    fires('an invalid name on an app-set string with no external',
          mutate(rename_status('reg status')), 'app-set string', severity='ERROR')
    fires('an app-set name shared with another variable', mutate(lambda c: c['variables'].append(
              {'id': 'var_dup', 'name': 'registration_status', 'valueType': 'number',
               'value': 0})), 'app-set variable name', severity='ERROR')

    def way_on_in_component(c):
        drop_way_on(c)
        c.setdefault('components', {})['pb_close'] = {
            'map': {'el_x': {'id': 'el_x', 'type': 'stack', 'props': {}, 'interactions': [
                {'id': 'int_x', 'trigger': 'tap', 'actions': [fk.close()]}]}},
            'hierarchy': {'id': 'el_x', 'children': []}}
        c['screens'][0]['elements']['hierarchy']['children'].append(
            {'id': 'pb_close', 'type': 'global'})
    exit_code, lines = report(mutate(way_on_in_component))
    check('a way on inside a reusable component the screen uses counts',
          not [line for line in lines if 'only when the app' in line], lines)
    fires('a route with no variable', mutate(lambda c: route_of(c).pop('variableId')),
          'names no variable', severity='ERROR')
    fires('a route on an undeclared variable',
          mutate(lambda c: route_of(c).update(variableId='var_gone')),
          'no variables[] entry', severity='ERROR')
    fires('a route on a variable that is not app-set',
          mutate(lambda c: c['variables'][0].pop('appSet')), 'not app-set', severity='ERROR')

    def into_component(c):
        r = route_of(c)
        c.setdefault('components', {})['cmp_x'] = {'map': {'el_c': {
            'id': 'el_c', 'type': 'stack', 'props': {}, 'interactions': [copy.deepcopy(r)]}},
            'hierarchy': {'id': 'el_c', 'children': []}}
    fires('a route inside a reusable component', mutate(into_component),
          'reusable component', severity='ERROR')

    def args_of(c):
        for e in c['screens'][0]['elements']['map'].values():
            for it in e.get('interactions') or []:
                for a in it['actions']:
                    if a['type'] == 'custom':
                        return a['payload']['arguments']

    for key, why in (('', 'is empty'), (' email', 'spaces'), ('email ', 'spaces'),
                     ('\ufeffemail', 'spaces'), ('status', 'repeated')):
        fires(f'argument key {key!r}', mutate(lambda c, k=key: args_of(c).__setitem__(
            0, {'key': k, 'value': {'type': 'const', 'value': 'x'}})), why, severity='ERROR')
    unpadded_key = 'email\u0085'
    argument_row = {'key': unpadded_key, 'value': {'type': 'const', 'value': 'x'}}
    try:
        built_rows = fk.custom_action('x', arguments={unpadded_key: 'x'})['payload']['arguments']
    except ValueError as exc:
        check('the helper preserves an unpadded key', False, str(exc))
    else:
        check('the helper preserves an unpadded key', built_rows == [argument_row], built_rows)
    silent('the verifier accepts the preserved key',
           mutate(lambda c: args_of(c).__setitem__(0, argument_row)), expect_success=True)
    fires('an argument value that is no variable or constant',
          mutate(lambda c: args_of(c)[0].update(value={'type': 'const', 'value': None})),
          'has the value', severity='ERROR')
    overflow = mutate(lambda c: args_of(c)[0].update(
        value={'type': 'const', 'value': 'out-of-range-number'}))
    fires('an out-of-range JSON Number is refused',
          json.dumps(overflow).replace('"out-of-range-number"', '1e309'),
          'finite number', severity='ERROR')
    for ref in ('emial.value', 'var_deleted'):
        fires(f'an argument with no producer for {ref!r}',
              mutate(lambda c: args_of(c)[0]['value'].update(variableId=ref)),
              f'reads variable {ref!r}, which has no producer (unknown_variable_ref',
              severity='ERROR')
    silent('a message can set an app-set text variable with an empty Initial value',
           mutate(lambda c: c['variables'][0].update(value='')),
           expect_success=True)
    fires('a number marked external is ignored',
          mutate(lambda c: c['variables'][2].update(external=True)), 'no external', severity='warning')
    silent('a legacy custom tag in a route branch and as the route variable',
           mutate(lambda c: (c['variables'].append(copy.deepcopy(legacy)),
                             route_of(c)['actions'][0]['payload']['cases'][0][0].update(
                                 left={'type': 'var', 'variableId': legacy['id']}),
                             route_of(c).update(variableId=legacy['id']))),
           expect_success=True)
    both = mutate(lambda c: c['variables'][0].update(external=True))
    silent('a string with both appSet and external is one app-set value', both,
           expect_success=True)
    fires('appSet on a type the app cannot set is ignored',
          mutate(lambda c: c['variables'].append(
              {'id': 'var_f', 'name': 'f', 'valueType': 'formula', 'expression': '1',
               'appSet': True})),
          'marker is ignored', severity='warning')

    def input_in_component(c):
        scr = c['screens'][0]['elements']
        eid = next(k for k, e in scr['map'].items() if e['type'] == 'email-input')
        c.setdefault('components', {})['pb_form'] = {
            'map': {eid: scr['map'].pop(eid)}, 'hierarchy': {'id': eid, 'children': []}}
        kids = scr['hierarchy']['children']
        kids[:] = [{'id': 'pb_form', 'type': 'global'} if k['id'] == eid else k for k in kids]
    silent('an argument reads an input inside a reusable component the screen uses',
           mutate(input_in_component), expect_success=True)


def product_text_cases():
    """A text whose only variables are native product fields and app-set strings publishes as a
    product string: the tag resolver alone fills the tag there, and a value the app sends does not
    show. Another variable, or an intro field, binds the tags to the flow script, and the value
    shows."""
    name = fk.app_value('user_name', fallback='friend')
    legacy = {'id': 'var_nick', 'name': 'nick', 'valueType': 'string', 'value': 'pal',
              'external': True}
    price = fk.Var('plans.selectedProduct.prod_price')
    needle = 'tag resolver'

    def lines_of(parts, variables, extra=()):
        return [l for l in report(build(parts, variables, extra))[1] if needle in l]

    hit = lines_of([price, ' for ', fk.Var(name)], [name])
    check('an app-set string next to a price warns', len(hit) == 1
          and hit[0].lstrip().lower().startswith('warning:') and 'user_name' in hit[0], hit)
    hit = lines_of(['Hi ', fk.Var(legacy), ', ', price], [legacy])
    check('...also a legacy custom tag', len(hit) == 1 and 'nick' in hit[0], hit)
    bare = fk.Var('prod_price')
    check('...also a bare product field of a card',
          len(lines_of([bare, ' for ', fk.Var(name)], [name])) == 1)
    check('...one warning per text, with two app-set strings in it',
          len(lines_of([fk.Var(legacy), ' ', fk.Var(name), ' ', price], [name, legacy])) == 1)

    other = {'id': 'var_plan_word', 'name': 'plan_word', 'valueType': 'string', 'value': 'plan'}
    check('silent with another variable in the text: it binds the tags to the script',
          not lines_of([price, ' ', fk.Var(other), ' for ', fk.Var(name)], [name, other]))
    count = fk.app_value('coins', value_type='number', fallback=0)
    check('silent with an app-set number in the text: it is no custom tag, so it binds too',
          not lines_of([price, ' ', fk.Var(count), ' for ', fk.Var(name)], [name, count]))
    intro = fk.Var('plans.selectedProduct.intro_price')
    check('silent with an intro field in the text: no SDK resolves it natively',
          not lines_of([price, ' then ', intro, ' for ', fk.Var(name)], [name]))
    check('silent with the app-set string in a text of its own',
          not lines_of(['Hi ', fk.Var(name)], [name], [fk.text(fk.rich(price), color_id='ink')]))
    check('silent with a price and no app-set string', not lines_of([price, ' a year'], []))


def main():
    # Legacy custom tags (`external: true`), the shape a fetched flow carries: app-set, and the
    # service still checks their names.
    name = {'id': 'var_user_name', 'name': 'user_name', 'valueType': 'string', 'value': 'there',
            'external': True}
    coins = {'id': 'var_app_coins_balance', 'name': 'app.coins-balance', 'valueType': 'string',
             'value': '0', 'external': True}
    good = build(['Hi, ', fk.Var(name), '! You have ', fk.Var(coins), ' coins'], [name, coins])

    # --- flowkit ------------------------------------------------------------------------------
    check('app_value builds an app-set variable with the fallback as its value',
          fk.app_value('user_name', fallback='there') == {
              'id': 'var_user_name', 'name': 'user_name', 'valueType': 'string',
              'value': 'there', 'appSet': True})
    check('a dotted/hyphenated name gets an identifier-safe id',
          fk.app_value('app.coins-balance', fallback='0')['id'] == 'var_app_coins_balance')
    check('Var() takes the app_value entry itself',
          fk._span(fk.Var(name)) == {'type': 'variable', 'attrs': {'variableId': 'var_user_name'}})
    raises('a reserved name is refused', lambda: fk.app_value('PRICE', fallback=''), 'reserved')
    raises('a reserved name is refused case-insensitively',
           lambda: fk.app_value('price', fallback=''), 'reserved')
    raises('the TIMER_ prefix is reserved', lambda: fk.app_value('TIMER_hh', fallback=''),
           'reserved')
    raises('a space is refused', lambda: fk.app_value('user name', fallback=''), 'invalid')
    raises('a trailing dot is refused', lambda: fk.app_value('user.', fallback=''), 'invalid')
    raises('an array is refused', lambda: fk.app_value('x', value_type='array', fallback=[]),
           'value_type')
    raises('a number fallback for a string tag is refused',
           lambda: fk.app_value('x', fallback=3), 'not a string')
    raises('fallback is required', lambda: fk.app_value('x'), 'fallback', exc=TypeError)
    gated = fk.text(fk.rich('y'), color_id='ink')
    gated['props']['visibility'] = fk.when(fk.eq(fk.ref(name['id']), 'Max'))
    check('a legacy tag in a visibility condition builds', bool(build(['x'], [name], [gated])))
    check('a legacy tag in conditional text builds',
          bool(fk.config(screens=[fk.screen('scr_main', [fk.text(fk.switch_rich(
              [(fk.eq(fk.ref(name['id']), 'Max'), ['Hey Max'])], default=['Hi']),
              color_id='ink')], caption='scr_main', fill_=fk.fill('bg'))], colors=COLORS, typography=TYPO,
              variables=[name])))
    check('a legacy tag in an alert builds: the alert reads its current value',
          bool(build(['x'], [name], [fk.stack([], actions=[
              fk.alert(title=fk.rich('Hi ', fk.Var(name)))])])))
    raises('a legacy tag with a reserved name is refused',
           lambda: build(['x'], [dict(name, name='PRICE')]), 'custom_tag_invalid_name')
    other = {'id': 'var_other', 'name': 'user_name', 'valueType': 'string', 'value': ''}
    raises('a tag name shared with another variable is refused',
           lambda: build(['x'], [name, other]), 'duplicate')
    raises('a variable id declared twice is refused',
           lambda: build(['x'], [name, dict(name)]), 'declared twice')
    check('a tag in plain text builds', good['variables'][0]['external'] is True)

    # --- verify-config: SILENT ----------------------------------------------------------------
    silent('a tag in plain text', good, expect_success=True)
    # A variable shown in text, not external, with no value and nothing setting it, is blank
    # on a device: almost always a custom tag missing `external: true`.
    plain = {'id': 'var_nick', 'name': 'nick', 'valueType': 'string', 'value': ''}
    fires('a text variable with no value and no app marker warns',
          build(['Hi, ', fk.Var(plain)], [plain]), 'make it app-set')
    valued = dict(plain, value='friend')
    silent('a text variable with a value of its own', build(['Hi, ', fk.Var(valued)], [valued]))
    assigned = build(['Hi, ', fk.Var(plain)], [plain], [fk.stack([], actions=[
        {'id': 'act_set', 'type': 'setVariable', 'payload': [
            {'type': 'assign', 'left': {'type': 'var', 'variableId': 'var_nick'},
             'right': {'type': 'const', 'value': 'x'}}]}])])
    silent('a text variable an action sets', assigned)
    reg = copy.deepcopy(good)
    reg['variables'] += [{'id': 'var_a', 'name': 'dup', 'valueType': 'string', 'value': ''},
                         {'id': 'var_b', 'name': 'dup', 'valueType': 'string', 'value': ''}]
    silent('two regular variables sharing a name (out of scope)', reg)
    for path in sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures', '*.json'))
                       + glob.glob(os.path.join(ROOT, 'tests', 'fixtures-raw', '*.json'))):
        silent(f'real export {os.path.basename(path)}', json.load(open(path)))

    # --- verify-config: FIRES -----------------------------------------------------------------
    def with_vars(mutate):
        c = copy.deepcopy(good)
        mutate(c['variables'])
        return c

    for bad_name, why in (('PRICE', 'reserved'), ('price', 'reserved'), ('TIMER_mm', 'reserved'),
                          ('user name', 'invalid'), ('.x', 'invalid'), ('', 'empty')):
        fires(f'name {bad_name!r} is {why}',
              with_vars(lambda v, n=bad_name: v[0].update(name=n)), f'is {why}')
    fires('a tag name shared with another variable',
          with_vars(lambda v: v.append({'id': 'var_z', 'name': 'user_name',
                                        'valueType': 'string', 'value': ''})),
          'custom_tag_duplicate_name')
    fires('external on an array is ignored',
          with_vars(lambda v: v.append({'id': 'var_arr', 'name': 'arr', 'valueType': 'array',
                                        'itemType': 'string', 'value': [], 'external': True})),
          'flag is ignored')

    def first_text(c):
        m = c['screens'][0]['elements']['map']
        return next(e for e in m.values() if e['type'] == 'text')

    # Stored configs keep localizable values in the catalog: the element holds a `{_lid}` ref
    # and the per-locale values live in `localization.content[<lid>]['values']`.
    def text_values(c):
        return c['localization']['content'][first_text(c)['props']['content']['_lid']]['values']

    def add_entry(c, value):
        lid = f'lc_test_{len(c["localization"]["content"])}'
        c['localization']['content'][lid] = {'kind': 'rich-text', 'values': {'en': value}}
        return {'type': 'const', 'value': {'_lid': lid}}

    vis = copy.deepcopy(good)
    first_text(vis)['props']['visibility'] = {
        'type': 'conditional',
        'condition': {'type': '==', 'left': {'type': 'var', 'variableId': 'var_user_name'},
                      'right': {'type': 'const', 'value': 'Max'}}}
    silent('a legacy tag in a visibility condition', vis, expect_success=True)

    sw = copy.deepcopy(good)
    first_text(sw)['props']['content'] = {
        'type': 'switch',
        'cases': [[{'type': '>', 'left': {'type': 'var', 'variableId': 'var_app_coins_balance'},
                    'right': {'type': 'const', 'value': 100}},
                   add_entry(sw, [{'type': 'paragraph', 'content': [
                       {'type': 'text', 'text': 'Rich!', 'attrs': {}}]}])]],
        'default': add_entry(sw, [{'type': 'paragraph', 'content': [
            {'type': 'text', 'text': 'Hi', 'attrs': {}}]}])}
    silent('a legacy tag in conditional text', sw, expect_success=True)

    sv = copy.deepcopy(good)
    first_text(sv)['interactions'] = [{'id': 'i1', 'trigger': 'tap', 'actions': [
        fk.set_variable([('var_user_name', 'Max')])]}]
    silent('a legacy tag written by setVariable', sv, expect_success=True)

    al = copy.deepcopy(good)
    first_text(al)['interactions'] = [{'id': 'i1', 'trigger': 'tap', 'actions': [
        fk.alert(title=fk.rich('Hi ', fk.Var('var_user_name')))]}]
    silent('a legacy tag inside an alert', al)   # the inline alert title is another check's

    # --- fallbacks a multi-locale flow cannot show ---------------------------------------------
    multi = copy.deepcopy(good)
    multi['localization']['locales'].append({'id': 'sr', 'code': 'sr', 'name': 'Serbian'})
    fires('a word fallback on a multi-locale flow', multi, 'untranslated')
    app_text = copy.deepcopy(multi)
    app_text['variables'][0] = dict(app_text['variables'][0], appSet=True)
    del app_text['variables'][0]['external']
    fires('...also for an app-set string shown in text', app_text, 'untranslated')
    logic_only = copy.deepcopy(multi)
    logic_only['variables'].append(fk.app_value('registration_status', fallback='pending'))
    check('...and not for an app-set string that no text shows',
          not any('registration_status' in line for line in report(logic_only)[1]))
    neutral = copy.deepcopy(multi)
    neutral['variables'][0]['value'] = ''
    silent('an empty or numeric fallback on a multi-locale flow', neutral)
    gap = copy.deepcopy(neutral)
    para = text_values(gap)['en'][0]['content']
    para[0]['text'] = 'Hi '
    para.insert(2, {'type': 'text', 'text': ' there', 'attrs': {}})
    vals = text_values(gap)
    vals['sr'] = copy.deepcopy(vals['en'])     # two locales, one element: one warning, not two
    fires('an empty fallback between two spaces', gap, 'double space')
    check('the double-space warning is reported once per element',
          sum('double space' in line for line in report(gap)[1]) == 1)

    # --- a different tag per locale: a translated fallback ------------------------------------
    # The transformer builds each string's fallback from the tag in that string, and checks no
    # variable parity across locales, so a tag per locale publishes and each shows its own
    # fallback. The cost is that the app must pass every one of them.
    def all_lines(cfg):
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
            json.dump(cfg, f)
        try:
            r = subprocess.run([sys.executable, VERIFY, f.name], capture_output=True, text=True)
        finally:
            os.unlink(f.name)
        return (r.stdout + r.stderr).splitlines()

    en_tag = fk.app_value('user_name_en', fallback='there')
    sr_tag = fk.app_value('user_name_sr', fallback='prijatelju')
    per = build(['Hi, ', fk.Var(en_tag), '!'], [en_tag, sr_tag])
    per['localization']['locales'].append({'id': 'sr', 'code': 'sr', 'name': 'Serbian'})
    text_values(per)['sr'] = [{'type': 'paragraph', 'content': [
        {'type': 'text', 'text': 'Zdravo, ', 'attrs': {}},
        {'type': 'variable', 'attrs': {'variableId': sr_tag['id']}},
        {'type': 'text', 'text': '!', 'attrs': {}}]}]
    lines = all_lines(per)
    check('a different custom tag per locale is not an error',
          not any('variable nodes differ' in l for l in lines), lines)
    check('...it warns that the app must pass every tag',
          any('custom tag' in l and 'must pass' in l for l in lines), lines)
    check('...and a tag shown in one locale only may hold words in that locale',
          not any('untranslated' in l and 'custom tag' in l for l in lines), lines)
    dropped = copy.deepcopy(per)
    text_values(dropped)['sr'] = [{'type': 'paragraph', 'content': [
        {'type': 'text', 'text': 'Zdravo!', 'attrs': {}}]}]
    # Publishing checks no variable parity across locales, so a locale without the tag
    # publishes and shows its words alone: a warning that names the tag, not an error.
    dropped_lines = all_lines(dropped)
    check('a locale that leaves the tag out is not an error',
          not any('variable nodes differ' in l for l in dropped_lines), dropped_lines)
    check('...it warns and names the tag',
          any('custom tags differ' in l and 'user_name' in l for l in dropped_lines), dropped_lines)
    price = copy.deepcopy(per)
    text_values(price)['sr'][0]['content'][1]['attrs']['variableId'] = 'p1.prod_price'
    check('a locale whose price differs is still an error',
          any('variable nodes differ' in l for l in all_lines(price)))
    # Each variable node resolves from its own id, so a translation may order the price and the
    # period its own way; the same variables in another order are no error, a missing one is.
    def two_vars(order):
        node = lambda i: {'type': 'variable', 'attrs': {'variableId': i}}
        return [{'type': 'paragraph', 'content': [node(order[0]),
                 {'type': 'text', 'text': ' / ', 'attrs': {}}, node(order[1])]}]
    swapped = copy.deepcopy(per)
    text_values(swapped)['en'] = two_vars(['p1.prod_price', 'p1.prod_billing_period'])
    text_values(swapped)['sr'] = two_vars(['p1.prod_billing_period', 'p1.prod_price'])
    check('the same variables in another word order are not an error',
          not any('variable nodes differ' in l for l in all_lines(swapped)), all_lines(swapped))
    one = copy.deepcopy(swapped)
    text_values(one)['sr'][0]['content'] = text_values(one)['sr'][0]['content'][:1]
    check('...but a locale that drops one of them still is',
          any('variable nodes differ' in l for l in all_lines(one)))

    app_set_cases()
    product_text_cases()

    # --- the two reserved lists are one list ----------------------------------------------------
    src = open(VERIFY).read()
    block = re.search(r'RESERVED_TAG_NAMES = frozenset\(\{(.*?)\}\)', src, re.S).group(1)
    names = set(re.findall(r"'([A-Z_]+)'", block))
    check('verify-config and flowkit reserve the same names', names == fk.RESERVED_TAG_NAMES,
          f'diff: {names ^ fk.RESERVED_TAG_NAMES}')

    print()
    if fails:
        print(f'{len(fails)} failure(s): ' + ', '.join(fails))
        return 1
    print('all checks passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
