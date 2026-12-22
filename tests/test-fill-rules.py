#!/usr/bin/env python3
"""A conditional screen background: `props.fillRules` and `props.fillTransition`.

Repo-only. Imports `flowkit` and runs the shipped `verify-config.py` as a subprocess.

    flowkit
      BUILDS  -- tabs, option_ids(), fill_rule() and screen(fill_rules=...) give the builder shape:
                 the rule condition in an `&&` group, the rule fill a layer list, the Otherwise
                 kept in `fill`, the default transition Fade 300 ease-out
      VALUES  -- option_ids(): optionId, then customId, then the element id; duplicate
                 non-explicit ids publish the element id; a statically hidden member is left out
      RAISES  -- an unfinished rule, a rule with no fill, rules with no Otherwise, a transition
                 with no rules, a transition the schema refuses, an element state of another
                 screen, a rule variable that resolves to nothing
    verify-config.py
      SILENT  -- the flowkit config, and every real export in tests/fixtures*
      FIRES   -- text that is unreadable on a rule fill, though readable on the Otherwise: the
                 contrast warning names the rule
      FIRES   -- a rule fill with no opaque layer (shows black, not the Otherwise): a warning
      FIRES   -- a skipped rule (unset side, or no layer): a warning
      FIRES   -- a rule variable that resolves to nothing, and a rule condition that the service
                 refuses: errors

Usage: python3 tests/test-fill-rules.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFS = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
VERIFY = os.path.join(REFS, 'verify-config.py')
sys.dont_write_bytecode = True
sys.path.insert(0, REFS)

import flowkit as fk

fails = []


def check(name, ok, detail=''):
    print(f'  {"ok  " if ok else "FAIL"}  {name}')
    if not ok:
        fails.append(f'{name}: {str(detail)[:600]}')


def message(fn):
    try:
        fn()
    except (ValueError, TypeError) as caught:
        return str(caught)
    return ''


def verify(doc):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'c.json')
        json.dump(doc, open(path, 'w'))
        r = subprocess.run([sys.executable, '-B', VERIFY, path], capture_output=True, text=True,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        return r.returncode, r.stdout + r.stderr


COLORS = [('bg', 'Background', '#FFFFFF', '#101014'), ('card', 'Card', '#EEEEEE', '#222222'),
          ('ink', 'Ink', '#111114', '#F5F5F7')]


def label(t):
    return [fk.text(fk.rich(t), preset='body', color_id='ink')]


def tab_bar():
    return fk.tabs([fk.tab(label('Monthly'), label('Monthly plan'), default=True),
                    fk.tab(label('Yearly'), label('Yearly plan'))],
                   group_id='period', item_selected={'fill': fk.fill('card')})


def build(rules_for, **screen_kw):
    tb = tab_bar()
    ids = fk.option_ids(tb, 'period')
    scr = fk.screen('scr_main', [tb], caption='scr_main', fill_=fk.fill('bg'), fill_rules=rules_for(ids),
                    selectable_groups=[{'id': 'period', 'type': 'single_choice'}], **screen_kw)
    return ids, fk.config(screens=[scr], colors=COLORS, typography=[('body', 'Body', 16, 'regular')])


def yearly_card(ids):
    return [fk.fill_rule(fk.eq(fk.ref('period.selectedOptionId'), ids[1]), fk.fill('card'))]


print('flowkit')
ids, cfg = build(yearly_card)
props = cfg['screens'][0]['props']
tab_items = [e['id'] for e in cfg['screens'][0]['elements']['map'].values()
             if e['type'] == 'tab-item']
check('a tab publishes its element id', ids == tab_items, (ids, tab_items))
check('option_ids() reads a built screen the same way',
      fk.option_ids(cfg['screens'][0], 'period') == ids)
check('the Otherwise stays in fill', props['fill'] == fk.fill('bg'), props.get('fill'))
check('the rule is an && group comparing the option id',
      props['fillRules'] == [{'when': {'type': '&&', 'predicates': [
          {'type': '==', 'left': {'type': 'var', 'variableId': 'period.selectedOptionId'},
           'right': {'type': 'const', 'value': ids[1]}}]},
          'fill': fk.fill('card')}],
      props.get('fillRules'))
check('the default transition is Fade, 300 ms, ease-out',
      props['fillTransition'] == {'type': 'fade', 'duration': 300, 'easing': 'ease-out'},
      props.get('fillTransition'))
_, cfg_none = build(yearly_card, fill_transition_=fk.fill_transition('none', duration=0,
                                                                   easing='linear'))
check('a given transition is kept', cfg_none['screens'][0]['props']['fillTransition'] ==
      {'type': 'none', 'duration': 0, 'easing': 'linear'})

members = [{'id': 'el_a', 'props': {'groupId': 'g', 'optionId': 'gold'}},
           {'id': 'el_b', 'props': {'groupId': 'g', 'customId': 'silver'}},
           {'id': 'el_c', 'props': {'groupId': 'g'}},
           {'id': 'el_d', 'props': {'groupId': 'g', 'customId': 'dup'}},
           {'id': 'el_e', 'props': {'groupId': 'g', 'customId': 'dup'}},
           {'id': 'el_f', 'props': {'groupId': 'g', 'visibility': {'type': 'hidden'}}},
           {'id': 'el_x', 'props': {'groupId': 'other'}}]
check('option ids: optionId, customId, element id; duplicates and hidden members',
      fk.option_ids(members, 'g') == ['gold', 'silver', 'el_c', 'el_d', 'el_e'],
      fk.option_ids(members, 'g'))
check('two members with the same optionId keep it',
      fk.option_ids([{'id': 'el_a', 'props': {'groupId': 'g', 'optionId': 'x'}},
                     {'id': 'el_b', 'props': {'groupId': 'g', 'optionId': 'x'}}], 'g') == ['x', 'x'])

blank = {'type': '==', 'left': None, 'right': None}
check('an unfinished rule condition raises',
      'is empty' in message(lambda: fk.fill_rule(blank, fk.fill('bg'))))
check('a rule with no fill raises',
      'no layers' in message(lambda: fk.fill_rule(fk.eq(fk.ref('period.selectedOptionId'), 'a'),
                                                  None)))
check('an empty fill raises',
      'is not a fill' in message(lambda: fk.fill_rule(
          fk.eq(fk.ref('period.selectedOptionId'), 'a'), [])))
check('rules with no Otherwise raise', 'Otherwise' in message(lambda: fk.screen(
    's', label('x'), caption='s', fill_rules=yearly_card(['a', 'b']))))
check('a transition with no rules raises', 'only with fill_rules' in message(lambda: fk.screen(
    's', label('x'), caption='s', fill_=fk.fill('bg'), fill_transition_=fk.fill_transition())))
check('a rule that is not a fill_rule() result raises', 'not a fill_rule' in message(
    lambda: fk.screen('s', label('x'), caption='s', fill_=fk.fill('bg'), fill_rules=[{'fill': []}])))
for bad, words in (((), {'kind': 'slide'}), ((), {'duration': 300.5}),
                   ((), {'duration': 60001}), ((), {'easing': 'ease'})):
    kind = words.pop('kind', 'fade')
    check(f'fill_transition({kind!r}, {words}) raises',
          'fill_transition' in message(lambda: fk.fill_transition(kind, **words)))
other_state = fk.fill_rule(fk.eq({'type': 'elementState', 'elementId': 'el_elsewhere'},
                                 'selected'), fk.fill('card'))
check('an element state of another screen raises',
      'unknown_element_state_ref' in message(lambda: fk.screen(
          's', label('x'), caption='s', fill_=fk.fill('bg'), fill_rules=[other_state])))
check('a rule variable that resolves to nothing raises in config()',
      'resolve to nothing' in message(lambda: build(lambda ids: [fk.fill_rule(
          fk.eq(fk.ref('nope.selectedOptionId'), 'a'), fk.fill('card'))])))

print('verify-config.py')
code, out = verify(cfg)
check('the flowkit config passes with no fillRules line', code == 0 and 'fillRules' not in out,
      out)
silent = []
for path in sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures*', '*.json'))):
    _, out = verify(json.load(open(path)))
    if 'fillRules' in out:
        silent.append(os.path.basename(path))
check('silent on every real export', not silent, silent)


def variant(edit):
    doc = copy.deepcopy(cfg)
    edit(doc['screens'][0]['props'])
    return verify(doc)


code, out = variant(lambda p: p['fillRules'][0].update(
    fill=[{'type': 'color', 'color': {'type': 'hex', 'hex': '#1E1E1E'}}]))
check('dark text on a dark rule fill warns and names the rule',
      code == 0 and 'against the fill of props.fillRules[0] in light mode' in out, out)
check('the Otherwise is still checked on its own', 'the screen fill' not in out, out)
code, out = variant(lambda p: p['fillRules'][0].update(
    fill=[{'type': 'color', 'color': {'type': 'hex', 'hex': '#1E1E1E', 'opacity': 50}}]))
check('a translucent rule fill warns that the screen shows black',
      code == 0 and 'fillRules[0].fill has no opaque layer' in out, out)
code, out = variant(lambda p: p['fillRules'][0].update(
    fill=[{'type': 'color', 'color': {'type': 'hex', 'hex': '#1E1E1E'}},
          {'type': 'color', 'color': {'type': 'hex', 'hex': '#000000', 'opacity': 40}}]))
check('a tint over an opaque layer in the same rule does not warn', 'opaque layer' not in out, out)
code, out = variant(lambda p: p['fillRules'].append(
    {'when': {'type': '&&', 'predicates': [blank]}, 'fill': []}))
check('a skipped rule warns', code == 0 and 'fillRules[1] is skipped' in out, out)
code, out = variant(lambda p: p['fillRules'][0]['when']['predicates'][0]['left'].update(
    variableId='nope.selectedOptionId'))
check('a rule variable that resolves to nothing is an error',
      code == 1 and "'nope.selectedOptionId' resolves to nothing" in out, out)
code, out = variant(lambda p: p['fillRules'][0]['when']['predicates'][0].update(type='assign'))
check('a rule condition the service refuses is an error',
      code == 1 and 'props.fillRules[0].when' in out, out)

if fails:
    print('\n'.join(['', 'FAILED:'] + fails))
    sys.exit(1)
print('all cases pass')
