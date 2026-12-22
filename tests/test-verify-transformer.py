#!/usr/bin/env python3
"""Calibration for the transformer-refusal checks in `references/verify-config.py`.

Repo-only, like everything under `tests/`. It runs the shipped script as a subprocess --
never imports it, so nothing writes a `__pycache__` into `references/`, which the
copy-install path would ship.

These checks exist because `flows config validate` lists a stage's problems only once every
earlier stage passes: a condition defect can wait behind an element defect for a second round
trip, where this names all of them locally in one pass. Each case below is one code the transform service refuses with a hard
422, ranked from production logs over the 40 days to 2026-08-28.

Two halves, and both matter equally. A check that misses its defect buys nothing over the
round trip; a check that fires on a real export gets ignored within a day, and then it misses
its defect too. So every case asserts a direction:

    FIRES   -- an injected defect must be reported as an ERROR, matching a fragment
    SILENT  -- every real export, tracked and raw, must produce no error at all

Usage: python3 tests/test-verify-transformer.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v13 import values_of  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')
CORPUS = os.path.join(ROOT, 'tests', 'fixtures')
RAW = os.path.join(ROOT, 'tests', 'fixtures-raw')
SRC = os.path.join(CORPUS, 'onboarding-quiz-paywall.json')
TABS = os.path.join(CORPUS, 'tabs-paywall.json')
CAROUSEL = os.path.join(CORPUS, 'reviews-carousel.json')

fails = []


def errors(doc):
    """The ERROR lines the shipped script prints for `doc`."""
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, 'c.json')
        json.dump(doc, open(p, 'w'))
        r = subprocess.run([sys.executable, VERIFY, p], capture_output=True, text=True)
    return [l.split('ERROR:', 1)[1].strip() for l in r.stdout.splitlines() if 'ERROR:' in l]


def load(path=SRC):
    return json.load(open(path))


def first_element(d, pred):
    for s in d['screens']:
        for eid, e in s['elements']['map'].items():
            if pred(e):
                return s, eid, e
    raise AssertionError('no element matched')


def fires(name, doc, fragment):
    found = [e for e in errors(doc) if fragment in e]
    if not found:
        fails.append(f'{name}: expected an error containing {fragment!r}, got {errors(doc)!r}')
        print(f'  FAIL  {name}')
    else:
        print(f'  ok    {name}')


def silent(name, doc):
    errs = errors(doc)
    if errs:
        fails.append(f'{name}: expected no errors, got {errs!r}')
        print(f'  FAIL  {name}')
    else:
        print(f'  ok    {name}')


def no_error(name, doc, fragment):
    found = [e for e in errors(doc) if fragment in e]
    if found:
        fails.append(f'{name}: expected no error containing {fragment!r}, got {found!r}')
        print(f'  FAIL  {name}')
    else:
        print(f'  ok    {name}')


# ---------------------------------------------------------------- SILENT: the real corpus
print('SILENT on every real export (the false-positive half):')
# The one known true positive of the corpus, the same one test-timer-digits.py pins: the
# hand-built 3 s delay of onboarding-custom-actions.json has no digits child, so it does not fire
# on a device. That file must give exactly this error and no other.
KNOWN = {'onboarding-custom-actions.json': 'timer el_delay has a timer-end action but no text inside it'}
for path in sorted(glob.glob(os.path.join(CORPUS, '*.json'))):
    name = os.path.basename(path)
    if name not in KNOWN:
        silent(f'tracked {name}', load(path))
        continue
    errs = errors(load(path))
    if len(errs) == 1 and KNOWN[name] in errs[0]:
        print(f'  ok    tracked {name}: only its known delay-timer error')
    else:
        fails.append(f'tracked {name}: expected only {KNOWN[name]!r}, got {errs!r}')
        print(f'  FAIL  tracked {name}')
for path in sorted(glob.glob(os.path.join(RAW, '*.json'))):
    d = json.load(open(path))
    silent(f'raw {os.path.basename(path)}', d)

# ------------------------------------------------------- FIRES: one injected defect each
print('\nFIRES on an injected defect (the false-negative half):')

# --- invalid_visibility_condition / invalid_state_condition, one walker, several shapes.
def with_visibility(condition):
    d = load()
    s, eid, e = first_element(d, lambda e: e.get('type') == 'text')
    e.setdefault('props', {})['visibility'] = {'type': 'conditional', 'condition': condition}
    return d


fires('condition: unknown expression type',
      with_visibility({'type': 'bogus'}), 'invalid condition expression')
fires('condition: `assign`, schema-legal with no case in the walker',
      with_visibility({'type': 'assign', 'left': {'type': 'var', 'variableId': 'a'},
                       'right': {'type': 'const', 'value': 1}}),
      "'assign' has no case in the condition walker")
fires('condition: empty variableId',
      with_visibility({'type': 'var', 'variableId': ''}), '.variableId')
fires('condition: comparison missing its right operand',
      with_visibility({'type': '==', 'left': {'type': 'var', 'variableId': 'a.value'}}),
      '.right')
fires('condition: predicates present but not an array',
      with_visibility({'type': '&&', 'predicates': 'nope'}), '.predicates')
fires('condition: a switch case that is not a [predicate, value] pair',
      with_visibility({'type': 'switch', 'cases': [['only-one']]}), '.cases[0]')
fires('condition: a bare string where an expression belongs',
      with_visibility('email.value'), 'invalid condition expression')

# --- an EMPTY side (`null`) is the builder's unfinished condition. The service accepts it in an
# operand slot (`findInvalidOperandPath`) and compiles it as is, so it must not be an error; it is
# a warning, because the condition then never depends on the user. A MISSING side stays an error.
def warnings(doc):
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, 'c.json')
        json.dump(doc, open(p, 'w'))
        r = subprocess.run([sys.executable, VERIFY, p], capture_output=True, text=True)
    return [l.split('warning:', 1)[1].strip() for l in r.stdout.splitlines() if 'warning:' in l]


def warns(name, doc, fragment, expect=True):
    hit = any(fragment in w for w in warnings(doc))
    if hit is not expect:
        fails.append(f'{name}: expected warning {fragment!r} fired={expect}, got {hit}')
        print(f'  FAIL  {name}')
    else:
        print(f'  ok    {name}')


BLANK = {'type': '==', 'left': None, 'right': None}
no_error('condition: both sides empty is accepted, as the service does',
         with_visibility(BLANK), 'invalid condition expression')
warns('...and is reported as unfinished', with_visibility(BLANK), 'unfinished condition')
warns('...inside an && group too',
      with_visibility({'type': '&&', 'predicates': [
          {'type': 'notEmpty', 'left': {'type': 'var', 'variableId': 'a.value'}}, BLANK]}),
      'unfinished condition')
warns('a finished condition is not reported as unfinished',
      with_visibility({'type': '==', 'left': {'type': 'var', 'variableId': 'a.value'},
                       'right': {'type': 'const', 'value': 'x'}}),
      'unfinished condition', expect=False)


def with_conditional_text(predicate):
    d = load()
    s, eid, e = first_element(d, lambda e: e.get('type') == 'text')
    e['props']['content'] = {'_localizable': True, 'values': {'en': {
        'type': 'switch',
        'cases': [[predicate, {'type': 'const', 'value': [
            {'type': 'paragraph', 'content': [{'type': 'text', 'text': 'A'}]}]}]],
        'default': {'type': 'const', 'value': [
            {'type': 'paragraph', 'content': [{'type': 'text', 'text': 'B'}]}]}}}}
    return d


warns('conditional text: a case with both sides empty always shows',
      with_conditional_text(BLANK), 'this case always shows')
no_error('...and is not an error', with_conditional_text(BLANK),
         'invalid conditional text predicate')
fires('conditional text: a predicate the service cannot read is an error',
      with_conditional_text({'type': 'bogus'}), 'invalid_conditional_text_predicate')
warns('conditional text: a finished case is silent',
      with_conditional_text({'type': '==', 'left': {'type': 'var', 'variableId': 'a.value'},
                             'right': {'type': 'const', 'value': 'x'}}),
      'this case always shows', expect=False)

# --- productRef, the structured product reference. The service validates the target itself
# and names the part it rejected, so the port mirrors its two shapes rather than waving the
# node through. Both directions: a valid ref must NOT be reported (it is what flowkit now
# writes, so a false positive here reddens every authored flow).
silent('productRef: a product target with an offer',
       with_visibility({'type': 'productRef',
                        'target': {'kind': 'product', 'id': 'p',
                                   'offerId': '7d1a0e5c-1b2c-4d3e-8f40-0000000000aa'},
                        'field': 'offer_price'}))
silent('productRef: a base binding, offerId omitted',
       with_visibility({'type': 'productRef', 'target': {'kind': 'product', 'id': 'p'},
                        'field': 'is_free_trial'}))
# `is_free_trial` above rather than `prod_price` on purpose: the unattachable-screen check
# scans the screen's JSON for the substring, so it sees a structured ref as readily as a
# dotted one. That is the correct behaviour and is worth its own case rather than a footnote
# in someone's debugging session.
fires('productRef: a price ref still trips the unattachable-screen check',
      with_visibility({'type': 'productRef', 'target': {'kind': 'product', 'id': 'p'},
                       'field': 'prod_price'}),
      'no `product` element')
def price_var_on_screen(declare):
    """A price variable on a screen with no `product` element, its product declared on the
    paywall screen and, with `declare`, on this screen's own `_meta` entry too."""
    d = load()
    pay = next(s for s in d['screens']
               if any(e['type'] == 'product' for e in s['elements']['map'].values()))
    entry = d['_meta']['screens'][pay['id']]['products'][0]
    s = d['screens'][3]
    s, eid, e = first_element({'screens': [s]}, lambda e: e.get('type') == 'text')
    e.setdefault('props', {})['visibility'] = {'type': 'conditional', 'condition': {
        'type': '==', 'left': {'type': 'var', 'variableId': f"{entry['id']}.prod_price"},
        'right': {'type': 'const', 'value': 'x'}}}
    if declare:
        d['_meta']['screens'].setdefault(s['id'], {})['products'] = [
            dict(entry, flowProductId='0c8d6a52-4f5e-5b8a-9d1e-000000000001')]
    return d


no_error('price variable: a screen that declares its product in `_meta` needs no `product` element',
         price_var_on_screen(True), 'no `product` element')
fires('price variable: a screen that neither has a `product` element nor declares one',
      price_var_on_screen(False), 'no `product` element')
silent('productRef: a selected target, fieldless (identity)',
       with_visibility({'type': 'productRef', 'target': {'kind': 'selected', 'groupId': 'g'}}))
fires('productRef: no target',
      with_visibility({'type': 'productRef', 'field': 'prod_price'}), '.target')
fires('productRef: unknown target kind',
      with_visibility({'type': 'productRef', 'target': {'kind': 'group', 'id': 'p'}}),
      '.target.kind')
fires('productRef: empty offerId, which is not the base binding',
      with_visibility({'type': 'productRef',
                       'target': {'kind': 'product', 'id': 'p', 'offerId': ''}}),
      'omit the key for a base binding')
fires('productRef: a groupId on a product target',
      with_visibility({'type': 'productRef',
                       'target': {'kind': 'product', 'id': 'p', 'groupId': 'g'}}),
      'not allowed on this target')
silent('productRef: a monthly binding of the 12-month commitment plan',
       with_visibility({'type': 'productRef',
                        'target': {'kind': 'product', 'id': 'p', 'billingPlanId': 'monthly'},
                        'field': 'is_monthly_plan'}))
fires('productRef: a billing plan other than monthly',
      with_visibility({'type': 'productRef',
                       'target': {'kind': 'product', 'id': 'p', 'billingPlanId': 'upfront'}}),
      'billingPlanId')
fires('productRef: a field outside the product vocabulary',
      with_visibility({'type': 'productRef', 'target': {'kind': 'product', 'id': 'p'},
                       'field': 'prod_colour'}), 'is not a product variable')

# The three collections whose ABSENCE the service accepts -- a stricter port would fire here.
silent('condition: `&&` with predicates absent (service accepts)',
       with_visibility({'type': '&&'}))
silent('condition: `switch` with cases absent (service accepts)',
       with_visibility({'type': 'switch'}))
silent('condition: `concat` with operands absent (service accepts)',
       with_visibility({'type': 'concat'}))


def with_state_condition(condition):
    d = load()
    s, eid, e = first_element(d, lambda e: e.get('type') == 'text')
    e['states'] = [{'id': 'custom1', 'type': 'custom', 'condition': condition}]
    return d


fires('state condition: same walker, custom state',
      with_state_condition({'type': 'bogus'}), 'invalid condition expression')


# Admission: external -- the warning and error lines an agent reads and acts on.
# A state condition (custom, or the `disabled` system state) with an empty side in ANY row is
# dropped whole by the service before the compile: a warning that the state never becomes
# active, and no error, even for the builder's default row. A row with no variable and no empty
# side is still refused. Visibility keeps its order: the refusal first.
def with_disabled_condition(condition):
    d = load()
    s, eid, e = first_element(d, lambda e: e.get('type') == 'text')
    e['states'] = [{'id': 'disabled', 'type': 'system', 'condition': condition}]
    return d


NO_VAR = {'type': 'var', 'variableId': ''}
FINISHED = {'type': '==', 'left': {'type': 'var', 'variableId': 'name.value'},
            'right': {'type': 'const', 'value': 'x'}}
S2 = {'type': '==', 'left': NO_VAR, 'right': None}
NEVER = 'this state never becomes active'
for _id, _doc, _error, _warn, *_also in (
        ('S1 both sides empty, custom', with_state_condition(BLANK), None, True),
        ('S2 the default row, custom', with_state_condition(S2), None, True),
        ('S2 the default row, disabled', with_disabled_condition(S2), None, True),
        ('S3 a variable with no value, disabled',
         with_disabled_condition({'type': '==', 'left': {'type': 'var', 'variableId': 'name.value'},
                                  'right': None}), None, True),
        ('all: one finished row and the default row',
         with_state_condition({'type': '&&', 'predicates': [FINISHED, S2]}), None, True),
        ('any: one finished row and both sides empty',
         with_disabled_condition({'type': '||', 'predicates': [FINISHED, BLANK]}), None, True),
        ('all: an undeclared variable and the default row, custom',
         with_state_condition({'type': '&&', 'predicates': [
             {'type': '==', 'left': {'type': 'var', 'variableId': 'nosuchinput.value'},
              'right': {'type': 'const', 'value': 'x'}}, S2]}),
         'unknown_variable_ref', True),
        ('S4 is empty with no variable, custom',
         with_state_condition({'type': 'empty', 'left': NO_VAR}), '.variableId', False),
        ('S5 a value with no variable, disabled',
         with_disabled_condition({'type': '==', 'left': NO_VAR,
                                  'right': {'type': 'const', 'value': 'x'}}),
         '.variableId', False),
        ('visibility: the default row is still refused', with_visibility(S2), '.variableId',
         False),
        ('size with an empty side is compiled, custom',
         with_state_condition({'type': 'size', 'left': None}), None, False, 'ships as is')):
    _errs, _warns = errors(_doc), warnings(_doc)
    _got_warn = any(NEVER in w for w in _warns)
    _problems = []
    if _error is None and _errs:
        _problems.append(f'expected no errors, got {_errs!r}')
    if _error is not None and not any(_error in e for e in _errs):
        _problems.append(f'expected an error containing {_error!r}, got {_errs!r}')
    if _got_warn is not _warn:
        _problems.append(f'expected the never-active warning fired={_warn}, got {_warns!r}')
    if _also and not any(_also[0] in w for w in _warns):
        _problems.append(f'expected a warning containing {_also[0]!r}, got {_warns!r}')
    if _problems:
        fails.append(f'state condition blank, {_id}: ' + '; '.join(_problems))
        print(f'  FAIL  state condition blank, {_id}')
    else:
        print(f'  ok    state condition blank, {_id}')

# `elementState` reads another element's state; the service compiles it (and a `disabled`
# state's condition, into the element's enabled binding), so neither is reported.
_es = {'type': '==', 'left': {'type': 'elementState', 'elementId': 'el_next'},
       'right': {'type': 'const', 'value': 'default'}}
d = load()
_s, _eid, _e = first_element(d, lambda e: e.get('type') == 'text')
_e['states'] = [{'id': 'disabled', 'type': 'system', 'condition': _es}]
silent('state condition: a disabled state reading another element\'s state', d)
fires('condition: an elementState with no elementId',
      with_visibility({'type': '==', 'left': {'type': 'elementState'},
                       'right': {'type': 'const', 'value': 'default'}}), '.elementId')

# A `selected` system state's condition is overwritten by the service before use, so a
# malformed one there must NOT be reported -- that would be a false positive.
d = load()
_s, _eid, _e = first_element(d, lambda e: e.get('type') == 'text')
_e['states'] = [{'id': 'selected', 'type': 'system', 'condition': {'type': 'bogus'}}]
silent('state condition: `selected` is overwritten by the service, so not checked', d)

# --- unknown_variable_ref: a condition variable that nothing declares.
fires('condition variable resolving to nothing',
      with_visibility({'type': 'notEmpty',
                       'left': {'type': 'var', 'variableId': 'nosuchinput.value'}}),
      'resolves to nothing')
# external: the error names the code the publish returns for it, so an agent can match the two.
fires('condition variable resolving to nothing names unknown_variable_ref',
      with_visibility({'type': 'notEmpty',
                       'left': {'type': 'var', 'variableId': 'nosuchinput.value'}}),
      'unknown_variable_ref')

# --- invalid_action_payload, one code per required field.
def with_action(action):
    d = load()
    s, eid, e = first_element(d, lambda e: bool(e.get('interactions')))
    e['interactions'][0]['actions'] = [action]
    return d


fires('action: navigate with no screen',
      with_action({'id': 'a1', 'type': 'navigate', 'payload': {'type': 'screen'}}),
      '.payload.screen')
fires('action: navigate with no payload at all',
      with_action({'id': 'a1', 'type': 'navigate'}), 'no object payload')
fires('action: openUrl with no url',
      with_action({'id': 'a1', 'type': 'openUrl', 'payload': {}}), '.payload.url')
fires('action: selectProduct with no element id',
      with_action({'id': 'a1', 'type': 'selectProduct', 'payload': {}}), '.payload.element')
fires('action: custom with no payload id',
      with_action({'id': 'a1', 'type': 'custom', 'payload': {}}), '.payload.id')
fires('action: alert with neither title nor message',
      with_action({'id': 'a1', 'type': 'alert', 'payload': {}}), 'title or a message')
fires('action: setVariable with a non-array payload',
      with_action({'id': 'a1', 'type': 'setVariable', 'payload': {}}), 'ARRAY payload')
fires('action: setVariable assignment with no target',
      with_action({'id': 'a1', 'type': 'setVariable', 'payload': [{'left': {}}]}),
      'left.variableId')
fires('action: conditional with cases that are not tuples',
      with_action({'id': 'a1', 'type': 'conditional',
                   'payload': {'type': 'switch', 'cases': ['nope']}}),
      'not a [predicate, value] tuple')
fires('action: purchase with neither a product id nor an expression',
      with_action({'id': 'a1', 'type': 'purchase', 'payload': {'product': {}}}),
      '.payload.product.id')

# A purchase bound to an EXPRESSION is what every real export does -- must stay silent.
silent('action: purchase bound to a var expression (the real-export shape)',
       with_action({'id': 'a1', 'type': 'purchase',
                    'payload': {'product': {'type': 'var',
                                            'variableId': 'products.selectedProduct'}}}))

# --- empty_carousel
d = json.load(open(CAROUSEL))
for s in d['screens']:
    def strip(n):
        if s['elements']['map'].get(n.get('id'), {}).get('type') == 'carousel':
            n['children'] = []
        for c in n.get('children') or []:
            strip(c)
    strip(s['elements']['hierarchy'])
fires('carousel with no slides', d, 'empty_carousel')

# --- mixed_tab_group_ids / wrong_tab_selectable_group_type
def tabs_doc(mutate):
    d = json.load(open(TABS))
    mutate(d)
    return d


def _disagree(d):
    for s in d['screens']:
        items = [e for e in s['elements']['map'].values() if e.get('type') == 'tab-item']
        if len(items) > 1:
            items[0]['props']['groupId'] = 'other'
            s['selectableGroups'].append({'id': 'other', 'type': 'single_choice'})
            return


def _wrong_type(d):
    for s in d['screens']:
        for g in s.get('selectableGroups') or []:
            if g['id'] == 'tabs':
                g['type'] = 'multi_choice'


fires('tab-items disagreeing on groupId', tabs_doc(_disagree), 'mixed_tab_group_ids')
fires('tab group declared something other than single_choice',
      tabs_doc(_wrong_type), 'wrong_tab_selectable_group_type')

# --- invalid_localized_rich_text
d = load()
_s, _eid, _e = first_element(d, lambda e: isinstance((e.get('props') or {}).get('content'), dict))
_v = values_of(d, _e['props']['content'])
for k in list(_v):
    _v[k] = {'oops': True}
fires('a localizable content value that is neither string, array nor switch',
      d, 'invalid_localized_rich_text')

# --- mixed_product_targets_in_text
d = load()
prods = sorted({p['id'] for v in d.get('_meta', {}).get('screens', {}).values()
                for p in v.get('products', [])})
if len(prods) > 1:
    _s, _eid, _e = first_element(d, lambda e: isinstance((e.get('props') or {}).get('content'),
                                                         dict))
    node = {'type': 'paragraph', 'content': [
        {'type': 'variable', 'variableId': f'{prods[0]}.prod_price'},
        {'type': 'variable', 'variableId': f'{prods[1]}.prod_price'}]}
    _v = values_of(d, _e['props']['content'])
    for k in list(_v):
        _v[k] = [node]
    fires('one text referencing two distinct products', d,
          'mixed_product_targets_in_text')
    # One string printing the selected plan's price AND a fixed product's: the message names the
    # exact variable to print instead, read off the group the string already names.
    d = load()
    _s, _eid, _e = first_element(d, lambda e: isinstance((e.get('props') or {}).get('content'),
                                                         dict))
    _v = values_of(d, _e['props']['content'])
    for k in list(_v):
        _v[k] = [{'type': 'paragraph', 'content': [
            {'type': 'variable', 'variableId': 'products.selectedProduct.prod_price'},
            {'type': 'variable', 'variableId': f'{prods[0]}.prod_price'}]}]
    fires('one string printing the selected price and a fixed one names the variable to use', d,
          f'replace `{prods[0]}.prod_price` with `products.selectedProduct.prod_price`')
    # A switch branch is its own string and a predicate is not text. Published flows carry both
    # shapes and transformed without error: a switch on `<group>.selectedProduct == <id>` whose
    # branch prints `<id>.prod_price`, and branches printing different fixed products.
    d = load()
    _s, _eid, _e = first_element(d, lambda e: isinstance((e.get('props') or {}).get('content'),
                                                         dict) and e.get('type') == 'text')
    _v = values_of(d, _e['props']['content'])
    for k in list(_v):
        _v[k] = {'type': 'switch', 'cases': [[
            {'type': '==', 'left': {'type': 'var', 'variableId': 'products.selectedProduct'},
             'right': {'type': 'const', 'value': prods[0]}},
            {'type': 'const', 'value': [{'type': 'paragraph', 'content': [
                {'type': 'variable', 'variableId': f'{prods[0]}.prod_price'}]}]}]],
            'default': {'type': 'const', 'value': [{'type': 'paragraph', 'content': [
                {'type': 'variable', 'variableId': f'{prods[1]}.prod_price'}]}]}}
    no_error('a selected-plan switch whose branches each print one fixed price', d,
             'mixed_product_targets_in_text')
else:
    print('  skip  mixed_product_targets_in_text (fixture has <2 declared products)')

# The same shapes as `flowkit.config()` stores them: a catalogued switch whose condition operands
# are STRUCTURED (`productRef`, no `variableId`).
sys.path.insert(0, os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references'))
sys.dont_write_bytecode = True
import flowkit as fk  # noqa: E402
_P1, _P2 = '11111111-1111-4111-8111-111111111111', '22222222-2222-4222-8222-222222222222'


def plan_screen(branch_parts):
    cards = [fk.product([fk.text(fk.rich('Plan'), color_id='ink')], product_id=p,
                        group_id='plans', default=(p == _P1)) for p in (_P1, _P2)]
    price = fk.text(fk.switch_rich([(fk.eq(fk.ref('plans.selectedProduct'), _P1), branch_parts)],
                                   default=['Pick a plan']), color_id='ink')
    scr = fk.screen('scr_pay', [fk.stack(cards, gap=8), price], caption='scr_pay', fill_=fk.fill(hexval='#FFFFFF'),
                    selectable_groups=[{'id': 'plans', 'type': 'product'}])
    return fk.config(screens=[scr], colors=[('ink', 'Ink', '#111111', '#111111')],
                     typography=[('body', 'Body', 16, 'regular')],
                     meta_screens=fk.predeclare('scr_pay', scr['products']))


silent('flowkit: a selected-plan switch printing a fixed price (structured predicate)',
       plan_screen(['Only ', fk.Var(f'{_P1}.prod_price')]))
silent('flowkit: the same switch printing the selected-plan price',
       plan_screen(['Only ', fk.Var('plans.selectedProduct.prod_price')]))
fires('flowkit: one branch printing the selected price and a fixed one',
      plan_screen([fk.Var('plans.selectedProduct.prod_price'), ', was ', fk.Var(f'{_P1}.prod_price')]),
      f'replace `{_P1}.prod_price` with `plans.selectedProduct.prod_price`')

# --- theme colour hexes, position-scoped (see THEME_HEX in verify-config.py).
for _tag, _hex in (('empty', ''), ('7-digit', '#FFFFFFF')):
    _d = load(os.path.join(CORPUS, 'comparison-paywall.json'))
    _d['theme']['colors'][0]['light']['hex'] = _hex
    fires(f'theme hex {_tag} ({_hex!r})', _d, 'not #RRGGBB')
# The transform service reads these, so they are not errors.
for _tag, _hex in (('3-digit', '#fff'), ('no-hash', 'FFFFFF'), ('8-digit', '#FFFFFFD9')):
    _d = load(os.path.join(CORPUS, 'comparison-paywall.json'))
    _d['theme']['colors'][0]['light']['hex'] = _hex
    no_error(f'theme hex {_tag} ({_hex!r}) is read by the service', _d, 'not #RRGGBB')

# An ELEMENT colour is a different rule: the service accepts a 3-digit hex, an 8-digit one and
# an empty string there, and real exports carry both -- so this must stay silent.
_d = load()
_s, _eid, _e = first_element(_d, lambda e: e.get('type') == 'text')
_e.setdefault('props', {})['color'] = {'type': 'hex', 'hex': '#fff', 'opacity': 100}
silent('an element colour with a 3-digit hex (real exports carry looser forms)', _d)

# --- `<groupId>.selectedOptionId` on a multi_choice group (round-2 bycatch, three agents).
_d = load(os.path.join(CORPUS, 'onboarding-quiz-paywall.json'))
for _s in _d['screens']:
    for _g in (_s.get('selectableGroups') or []):
        if f'{_g["id"]}.selectedOptionId' in json.dumps(_d):
            _g['type'] = 'multi_choice'
fires('selectedOptionId read from a multi_choice group', _d, 'multi_choice')

# single_choice is the form the service accepts -- the corpus already uses it, so this is the
# false-positive guard for the check above.
silent('the same read on a single_choice group (the corpus form)',
       load(os.path.join(CORPUS, 'onboarding-quiz-paywall.json')))

# A stub draft carries no theme, and a published flow can carry a theme with no typography;
# both used to crash the checker (exit 2, CHECKER ERROR) instead of being checked.
print('\nno crash on a missing theme or typography:')
for _what, _mutate in (('a theme with no typography', lambda t: t.pop('typography', None)),
                       ('no theme at all', None)):
    _d = load(os.path.join(CORPUS, 'onboarding-quiz-paywall.json'))
    if _mutate:
        _mutate(_d['theme'])
    else:
        _d.pop('theme', None)
    with tempfile.TemporaryDirectory() as _tmp:
        _p = os.path.join(_tmp, 'c.json')
        json.dump(_d, open(_p, 'w'))
        _r = subprocess.run([sys.executable, VERIFY, _p], capture_output=True, text=True)
    if _r.returncode == 2 or 'CHECKER ERROR' in _r.stdout or 'Traceback' in _r.stderr:
        fails.append(f'{_what}: the checker crashed: {(_r.stderr or _r.stdout)[-300:]}')
        print(f'  FAIL  {_what}')
    else:
        print(f'  ok    {_what}')

# A digit-led groupId publishes: the service rewrites it into a valid script name (checked
# against the live validate endpoint: `1quiz`, read in a condition, comes back valid with no
# issues). The checker refused it as a publish blocker before; it must stay silent now.
_d = json.loads(json.dumps(load()).replace('"quiz"', '"1quiz"').replace('"quiz.', '"1quiz.'))
assert any(g['id'] == '1quiz' for s in _d['screens'] for g in s.get('selectableGroups') or [])
silent('a digit-led groupId is not a publish blocker', _d)

print()
if fails:
    print(f'{len(fails)} FAILED')
    for f in fails:
        print('  -', f)
    sys.exit(1)
print('all checks passed')
