"""growth-advisor's past A/B tests, driven offline: `reads.py`'s `ab_tests()` against fixture answers.

The fixtures follow the shapes of real answers: `placements metrics get --based-on audience` keeps every
content an audience showed, each with its `started_at` and `stopped_at`, a test as an `ab_test` node with its
arms under it. A paywall node has a `paywall` object and its products under it (`product_id`, `product_set`);
a flow node has no flow id: it is `level: variation` with a `variation_id` and the flow's name as its `title`,
its numbers and `probability`, and the screens and products under it. `ab-tests metrics list` answers a row
per test with its arms under `items`. Ids and names are made up.
"""
import argparse
import contextlib
import datetime
import importlib.util
import io
import pathlib
import re
import sys

sys.dont_write_bytecode = True

ROOT = pathlib.Path(__file__).resolve().parent.parent
READS = ROOT / 'plugin' / 'skills' / 'growth-advisor' / 'references' / 'reads.py'
spec = importlib.util.spec_from_file_location('reads', READS)
reads = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reads)

failures = []


def check(label, ok, detail=''):
    print(f'{"ok  " if ok else "FAIL"}  {label}' + (f'  -- {detail}' if detail and not ok else ''))
    if not ok:
        failures.append(label)


APP = '00000000-0000-4000-8000-0000000000aa'
PID = '00000000-0000-4000-8000-0000000000b1'
AUD = '00000000-0000-4000-8000-0000000000c1'
A, B, C = ('00000000-0000-4000-8000-00000000000a', '00000000-0000-4000-8000-00000000000b',
           '00000000-0000-4000-8000-00000000000c')
NAMES = {A: 'Monthly first', B: 'Annual first', C: 'Seasonal', PID: 'onboarding'}
_DAY = datetime.date.today() - datetime.timedelta(days=40)
STOP = f'{_DAY}T10:00:00.500000Z'
START = f'{_DAY - datetime.timedelta(days=30)}T10:00:00.120000Z'
SHORT_STOP = f'{_DAY - datetime.timedelta(days=26)}T10:00:00.500000Z'
LATER = f'{_DAY + datetime.timedelta(days=20)}T00:00:00Z'
TID = '00000000-0000-4000-8000-0000000000d{}'


def test_row(i, kind='paywall', stop=STOP, title='Plan order'):
    return {'ab_test_id': TID.format(i), 'title': title, 'type': kind, 'state': 'completed',
            'placement': {'placement_id': PID, 'title': 'onboarding'}, 'segment_ids': [],
            'started_at': START, 'stopped_at': stop}


def variation(cid, standalone):
    """A flow node's `variation_id`: the arm's own inside a test (as `ab-tests get` gives it), another outside."""
    return ('00000000-0000-4000-8000-0000000fa%03x' if not standalone else '00000000-0000-4000-8000-0000000fb%03x') % int(cid[-2:], 16)


def content(cid, kind, started, stopped, prods=()):
    key = {'paywall': {'paywall_id': cid, 'title': NAMES[cid]}, 'title': NAMES[cid], 'content_type': 'paywall'} if kind == 'paywall' else \
        {'level': 'variation', 'variation_id': variation(cid, True), 'title': NAMES[cid]}
    return dict(key, state='inactive' if stopped else 'live', started_at=started, stopped_at=stopped,
                items=[{'product_id': p, 'title': p} for p in prods])


def arm_node(cid, kind, prods, p2bb=None, buys=None):
    n = content(cid, kind, None, None)
    n.pop('state'), n.pop('started_at'), n.pop('stopped_at')
    n['weight'] = 50
    if kind == 'flow':
        n['variation_id'] = variation(cid, False)
        n['items'] = [{'level': 'screen', 'items': [{'level': 'product', 'product_id': p, 'title': p} for p in prods]}]
        n.update(probability=p2bb, purchases=buys, views=(buys or 0) * 20, unique_profiles_views=(buys or 0) * 20)
    else:
        n['items'] = [{'product_id': p, 'title': p, 'product_set': p.lower()} for p in prods]
    return n


def tree(kind, tests, extra):
    """One audience: the contents in `extra`, then a node per test with its arms."""
    kids = list(extra)
    for t, arms in tests:
        kids.append({'title': t['title'], 'ab_test': {'ab_test_id': t['ab_test_id'], 'title': t['title']},
                     'level': 'ab_test', 'content_type': 'ab_test', 'state': t['state'],
                     'started_at': t['started_at'], 'stopped_at': t['stopped_at'], 'items': arms})
    return {'data': {'title': 'Total', 'items': [{'audience': {'audience_id': AUD, 'title': 'All Users'},
                                                  'title': 'All Users', 'items': kids}]}}


def run(case, tests, arms_by_test, plc_tree, metrics=None, now=None):
    """`ab_tests()` with fixture answers; returns its printout. `metrics` None: the CLI has no `ab-tests metrics`."""
    adapty = f'fake-{case}'

    def fake(_adapty, args):
        if args[:2] == ['ab-tests', 'list']:
            ty = args[args.index('--type') + 1]
            return {'data': [t for t in tests if t['type'] == ty], 'meta': {'pagination': {'pages': 1}}}, None
        if args[:2] == ['ab-tests', 'get']:
            t = next(t for t in tests if t['ab_test_id'] == args[2])
            key = 'paywalls' if t['type'] == 'paywall' else 'flows'
            idk = 'paywall_id' if key == 'paywalls' else 'flow_id'
            named = 'paywall_title' if key == 'paywalls' else 'flow_name'
            return dict(t, **{key: [{idk: c, named: NAMES[c], 'weight': 50, 'variation_id': variation(c, False)}
                                    for c in arms_by_test[t['ab_test_id']]]}), None
        if args[:3] == ['placements', 'metrics', 'get']:
            return plc_tree, None
        if args[:3] == ['ab-tests', 'metrics', 'list']:
            ids = args[args.index('--ids') + 1].split(',')
            return {'data': [r for r in metrics if r['ab_test_id'] in ids]}, None
        return None, f'unexpected call {args}'
    reads.run_read = fake
    reads.has = lambda _a, words: metrics is not None if words[:2] == ['ab-tests', 'metrics'] else True
    reads.FAILED.clear()
    auds = {PID: [{'segment_ids': [], 'content_type': 'paywall', 'paywall_id': now}]} if now else {PID: []}
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        reads.ab_tests(argparse.Namespace(adapty=adapty, app=APP), dict(NAMES), auds)
    return out.getvalue()


def outcome(text, title):
    """The OUTCOME line of the test whose list line names `title`."""
    block = text.split(f"{title!r} on")[1] if f"{title!r} on" in text else ''
    m = re.search(r'OUTCOME (\w+(?: \w+)?):', block)
    return m.group(1) if m else None


def metrics_row(i, p2bb, buys, ids=(A, B)):
    return {'ab_test_id': TID.format(i), 'items': [{'paywall_id': c, 'probability': p, 'purchases': n, 'views': n * 20}
                                                   for c, p, n in zip(ids, p2bb, buys)]}


PRODS = ('Monthly', 'Annual')


def paywall_case(case, p2bb, buys, before=A, after=B, stop=STOP, metrics=True, prods=(PRODS, PRODS), start=START):
    t = dict(test_row(1, stop=stop), started_at=start)
    extra = []
    if before:
        extra.append(content(before, 'paywall', '2026-01-01T00:00:00Z', start.replace('.120000', '.121000'), PRODS))
    if after:
        extra.append(content(after, 'paywall', stop.replace('.500000', '.499000'), None, PRODS))
    arms = [arm_node(A, 'paywall', prods[0]), arm_node(B, 'paywall', prods[1])]
    text = run(case, [t], {t['ab_test_id']: [A, B]}, tree('paywall', [(t, arms)], extra),
               [metrics_row(1, p2bb, buys)] if metrics else None, now=after)
    return text, outcome(text, t['title'])


# 1. the new arm beat the one the audience had before, and they kept it
text, word = paywall_case('worked', (3.0, 97.0), (240, 260))
check('kept the new arm, which came out ahead: WORKED', word == 'WORKED', text)
check('names what the audience showed before, as an arm', "before the test that audience showed 'Monthly first' (an arm)" in text, text)
check('names what came right after the stop as the arm they kept', "right after it stopped: 'Annual first' (an arm), the one they kept" in text, text)
check('same products in both arms: a design or copy change', 'products: the same in every arm (Annual, Monthly)' in text, text)
check('the summary counts it under its kind', 'same products: 1 test: 1 WORKED' in text, text)

# 2. the old version came out ahead and stayed
text, word = paywall_case('held', (97.0, 3.0), (240, 260), after=A)
check('kept the old arm, which came out ahead: HELD', word == 'HELD', text)

# 3. a tie at the top is level; a lead under the bar is the ab-tests leader, said as not settled
text, word = paywall_case('even', (50.0, 50.0), (240, 260))
check('a tie at the top: EVEN', word == 'EVEN', text)
text, word = paywall_case('unsettled', (10.0, 90.0), (300, 300))
check(f'top P2BB 90, under {reads.CLEAR}: NOT SETTLED, the leader named, nothing ruled out',
      word == 'NOT SETTLED' and "not settled: 'Annual first' is ahead at P2BB 90%" in text and 'no clear difference' not in text, text)

# 4. one arm under about 200 purchases
text, word = paywall_case('few', (2.0, 98.0), (120, 260))
check('an arm under about 200 purchases: FEW, whatever the P2BB', word == 'FEW', text)

# 5. under a week
text, word = paywall_case('short', (2.0, 98.0), (240, 260), stop=SHORT_STOP)
check('ran under a week: SHORT, before any number', word == 'SHORT', text)

# 6. a CLI without `ab-tests metrics`
text, word = paywall_case('noread', (2.0, 98.0), (240, 260), metrics=False)
check('no ab-tests metrics on a paywall test: NOT READ', word == 'NOT READ', text)
check('says once that the CLI lacks the results commands', text.count('This CLI has no `ab-tests metrics`') == 1, text)

# 7. the audience kept the arm that did not come out ahead
text, word = paywall_case('unclear', (3.0, 97.0), (240, 260), after=A)
check('kept an arm the numbers do not back: UNCLEAR', word == 'UNCLEAR', text)

# 8. P2BB not computed: a read that succeeds gives null P2BB on every arm; a failed read leaves the arm unread
text, word = paywall_case('null', (None, None), (240, 260))
check('P2BB null on every arm of a read test: NOT COMPUTED, never NOT READ', word == 'NOT COMPUTED', text)
check('every arm has viewers and fewer purchases than viewers: the model, never "more payers than viewers"',
      'P2BB was not computed: the model gave no number' in text and 'more' not in text.split('OUTCOME')[1], text)
check('the arms still print their purchases, P2BB said as not computed',
      "'Annual first' purchases 260, P2BB not computed" in text and 'P2BB 0%' not in text, text)
text, word = paywall_case('zero', (0.0, 0.0), (240, 260))
check('P2BB 0 on every arm with purchases (an older API\'s not computed): NOT COMPUTED, never EVEN',
      word == 'NOT COMPUTED' and 'P2BB is 0 on every arm, so it was not computed' in text, text)
t = test_row(5)
row = metrics_row(5, (None, None), (240, 260))
row['items'][1]['views'] = 0
text = run('blind', [t], {t['ab_test_id']: [A, B]}, tree('paywall', [(t, [arm_node(A, 'paywall', PRODS), arm_node(B, 'paywall', PRODS)])], []),
           [row])
check('an arm with purchases and no viewers: only one arm had viewers, and that arm named',
      outcome(text, 'Plan order') == 'NOT COMPUTED' and "only 'Monthly first' had viewers, and P2BB needs two arms with viewers" in text
      and "'Annual first' has purchases and no viewers" in text, text)
t = test_row(7)
row = metrics_row(7, (None, None), (240, 0))
row['items'][1]['views'] = 0
text = run('lone', [t], {t['ab_test_id']: [A, B]}, tree('paywall', [(t, [arm_node(A, 'paywall', PRODS), arm_node(B, 'paywall', PRODS)])], []),
           [row])
check('an arm with no viewers and no purchases next to one with viewers: NOT COMPUTED, no claim of more payers',
      outcome(text, 'Plan order') == 'NOT COMPUTED' and "only 'Monthly first' had viewers" in text
      and 'more purchases' not in text and 'no view was logged' not in text, text)
t = test_row(8)
row = metrics_row(8, (None, None), (240, 260))
row['items'][1].update(views=5000, unique_profiles_views=200)
text = run('over', [t], {t['ab_test_id']: [A, B]}, tree('paywall', [(t, [arm_node(A, 'paywall', PRODS), arm_node(B, 'paywall', PRODS)])], []),
           [row])
check('purchases above unique viewers on an arm: named as a possible cause beside the model, counted by unique viewers',
      outcome(text, 'Plan order') == 'NOT COMPUTED'
      and "'Annual first' has more purchases than viewers (purchases came in where no view was logged), or the model gave no number" in text, text)
row = metrics_row(6, (3.0, 97.0), (240, 260))
row['items'].pop()
t = test_row(6)
text = run('onearm', [t], {t['ab_test_id']: [A, B]}, tree('paywall', [(t, [arm_node(A, 'paywall', PRODS), arm_node(B, 'paywall', PRODS)])], []),
           [row])
check('an arm missing from the read: NOT READ, the read arm still printed',
      outcome(text, 'Plan order') == 'NOT READ' and "'Annual first' not read" in text and 'did not return every arm' in text and "'Monthly first' purchases 240, P2BB 3%" in text, text)

# 8b. `probability_reason`: P2BB null on some arms leaves them out of the comparison; on every arm the code names the
# cause, over the counts; a missing field (an older API) keeps the guess from the counts (the cases above)
def reason_case(case, i, p2bb, buys, why, ids=(A, B), views=None):
    t = test_row(i)
    row = metrics_row(i, p2bb, buys, ids)
    for item, w, v in zip(row['items'], why, views or [None] * len(ids)):
        if w is not ...:
            item['probability_reason'] = w
        if v is not None:
            item.update(views=v, unique_profiles_views=v)
    return run(case, [t], {t['ab_test_id']: list(ids)},
               tree('paywall', [(t, [arm_node(c, 'paywall', PRODS) for c in ids])], []), [row])


text = reason_case('partly', 20, (98.0, 2.0, None), (300, 250, 0), (None, None, 'arm_without_views'), ids=(A, B, C), views=(6000, 6000, 0))
check('98 / 2 / null, the third arm without views: FEW naming that arm, never NOT COMPUTED or NOT READ',
      outcome(text, 'Plan order') == 'FEW' and "'Seasonal' had no viewers and 0 purchases" in text
      and 'P2BB compares only the other arms' in text and 'the model gave no number' not in text, text)
text = reason_case('partlyold', 21, (98.0, 2.0, None), (300, 250, 0), (..., ..., ...), ids=(A, B, C), views=(6000, 6000, 0))
check('98 / 2 / null with no reason field: the arm without viewers is left out the same way',
      outcome(text, 'Plan order') == 'FEW' and "'Seasonal' had no viewers and 0 purchases" in text, text)
text = reason_case('beforechange', 22, (98.0, 2.0, 0.0), (300, 250, 0), (..., ..., ...), ids=(A, B, C), views=(6000, 6000, 0))
check('98 / 2 / 0 (the API before the change): FEW on the arm with 0 purchases, as before',
      outcome(text, 'Plan order') == 'FEW' and "'Seasonal' had 0 purchases" in text, text)
text = reason_case('partlyfailed', 23, (98.0, 2.0, None), (300, 250, 400), (None, None, 'calculation_failed'), ids=(A, B, C), views=(6000, 6000, 6000))
check('P2BB failed on one arm with viewers beside compared arms: NOT SETTLED, the leader of the compared arms named',
      outcome(text, 'Plan order') == 'NOT SETTLED' and "'Monthly first' is ahead at P2BB 98%" in text
      and "'Seasonal' has no P2BB (the model gave no number for it)" in text, text)
for code, why, views, said in (
        ('no_views', ('no_views', 'no_views'), (5000, 5200), 'P2BB was not computed: no arm had viewers'),
        ('one_viewed_arm', ('one_viewed_arm', 'one_viewed_arm'), (5000, 5200),
         'P2BB was not computed: only one arm had viewers, and P2BB needs two arms with viewers'),
        ('payers_exceed_viewers', ('other_arm_payers_exceed_viewers', 'payers_exceed_viewers'), (5000, 5200),
         "P2BB was not computed: 'Annual first' has more payers than viewers"),
        ('calculation_failed', ('calculation_failed', 'calculation_failed'), (5000, 0),
         'P2BB was not computed: the model gave no number'),
        ('an unknown code', ('a_new_reason', 'a_new_reason'), (5000, 5200),
         'P2BB was not computed: the API gave a reason this read does not know')):
    text = reason_case(code, 30, (None, None), (240, 260), why, views=views)
    check(f'P2BB null on every arm with {code}: NOT COMPUTED, the cause from the code, not the counts',
          outcome(text, 'Plan order') == 'NOT COMPUTED' and said in text
          and ('the model' not in text.split('OUTCOME')[1] or code == 'calculation_failed'), text)

# 9. the test was the first thing the audience showed: neither arm is the old version
text, word = paywall_case('first', (3.0, 97.0), (240, 260), before=None)
check('no version before the test: AHEAD, never WORKED', word == 'AHEAD', text)
check('says the test was the first thing the audience showed', 'nothing: the test was the first thing it showed' in text, text)

# 10. arms that sell different products
text, word = paywall_case('plans', (3.0, 97.0), (240, 260), prods=(('Monthly',), ('Monthly', 'Annual')))
check('different products: names what each arm sells', "products differ: 'Monthly first' sells Monthly; 'Annual first' sells Annual, Monthly" in text, text)
check('the summary counts it as a change of products', 'other products: 1 test: 1 WORKED' in text, text)
check('the arm ahead sells the longer plan: PLAN LENGTHS DIFFER, with the date its buyers renew',
      "PLAN LENGTHS DIFFER: 'Annual first' sells an annual plan" in text and f'by {_DAY + datetime.timedelta(days=365)}' in text, text)
check('the note stays out of a test whose arms sell the same plans', 'PLAN LENGTHS DIFFER' not in paywall_case(
    'sameplans', (3.0, 97.0), (240, 260))[0])
text, word = paywall_case('shorter', (97.0, 3.0), (240, 260), after=A, prods=(('Monthly',), ('Monthly', 'Annual')))
check('the shorter plan ahead against the up-front bias: HELD, no note', word == 'HELD' and 'PLAN LENGTHS DIFFER' not in text, text)
text, word = paywall_case('evenplans', (50.0, 50.0), (240, 260), prods=(('Monthly',), ('Monthly', 'Annual')))
check('no arm ahead: no note', word == 'EVEN' and 'PLAN LENGTHS DIFFER' not in text, text)
text, word = paywall_case('oldplans', (3.0, 97.0), (240, 260), prods=(('Monthly',), ('Monthly', 'Annual')),
                          start='2024-03-02T10:00:00.120000Z', stop='2024-04-01T10:00:00.500000Z')
check('the date its buyers renew has passed: no note', word == 'WORKED' and 'PLAN LENGTHS DIFFER' not in text, text)
text, word = paywall_case('lifetime', (3.0, 97.0), (240, 260), prods=(('Monthly',), ('Lifetime',)))
check('a lifetime plan never renews: no note', 'PLAN LENGTHS DIFFER' not in text, text)
text, word = paywall_case('semi', (3.0, 97.0), (240, 260), prods=(('Monthly',), ('Semiannual',)))
check('a plan is named in plain words, not the raw product set', 'sells a six-month plan' in text and 'semiannual' not in text, text)

# 11. a flow test, numbers and P2BB from the placement's lifetime tree, on a CLI without `ab-tests metrics`
NAMES.update({A: 'Quiz short', B: 'Quiz long'})
t = test_row(2, kind='flow', title='Quiz length')
arms = [arm_node(A, 'flow', PRODS, 1.5, 300), arm_node(B, 'flow', PRODS, 98.5, 310)]
extra = [content(A, 'flow', '2026-01-01T00:00:00Z', START), content(B, 'flow', STOP, None)]
text = run('flow', [t], {t['ab_test_id']: [A, B]}, tree('flow', [(t, arms)], extra), None, now=None)
check('flow test read from its placement: WORKED', outcome(text, 'Quiz length') == 'WORKED', text)
check('flow arms print their purchases and P2BB', "'Quiz long' purchases 310, P2BB 98%" in text, text)
check('no CLI note for a flow-only history', 'This CLI has no' not in text, text)
check('a flow node is matched by its variation id and its name: the audience before is an arm',
      "before the test that audience showed 'Quiz short' (an arm)" in text and "right after it stopped: 'Quiz long' (an arm), the one they kept" in text, text)
arms = [arm_node(A, 'flow', PRODS, None, 300), arm_node(B, 'flow', PRODS, None, 310)]
text = run('flownull', [t], {t['ab_test_id']: [A, B]}, tree('flow', [(t, arms)], extra), None, now=None)
check('flow arms with probability null in the tree: NOT COMPUTED', outcome(text, 'Quiz length') == 'NOT COMPUTED', text)
for n in arms:
    n.pop('probability')
text = run('flownokey', [t], {t['ab_test_id']: [A, B]}, tree('flow', [(t, arms)], extra), None, now=None)
check('flow arms with no probability key in the tree: NOT READ, never NOT COMPUTED',
      outcome(text, 'Quiz length') == 'NOT READ' and "the placement's metrics did not carry them" in text
      and 'arms over the test' not in text, text)
t = test_row(9, kind='flow', title='Quiz length')
arms = [arm_node(A, 'flow', PRODS, 1.5, 300), arm_node(B, 'flow', PRODS, 98.5, 310), arm_node(C, 'flow', PRODS, None, 0)]
arms[2]['probability_reason'] = 'arm_without_views'
text = run('flowpartly', [t], {t['ab_test_id']: [A, B, C]}, tree('flow', [(t, arms)], extra), None, now=None)
check('a flow arm without views in the tree beside compared arms: FEW naming it',
      outcome(text, 'Quiz length') == 'FEW' and "'Seasonal' had no viewers and 0 purchases" in text, text)
NAMES.update({A: 'Monthly first', B: 'Annual first'})

# 12. two tests with one title on one audience: each matched by its id, never by its title
t1, t2 = test_row(3, title='Plan order'), dict(test_row(4, title='Plan order'), started_at=STOP, stopped_at=LATER)
arms = [arm_node(A, 'paywall', PRODS), arm_node(B, 'paywall', PRODS)]
extra = [content(A, 'paywall', '2026-01-01T00:00:00Z', START)]
text = run('twins', [t1, t2], {t1['ab_test_id']: [A, B], t2['ab_test_id']: [A, B]},
           tree('paywall', [(t1, arms), (t2, arms)], extra),
           [metrics_row(3, (3.0, 97.0), (240, 260)), metrics_row(4, (97.0, 3.0), (240, 260))])
words = re.findall(r'OUTCOME (\w+(?: \w+)?):', text)
check('the first test is followed by the second on its audience', "right after it stopped: A/B test 'Plan order'" in text, text)
check('each twin gets its own numbers', "'Annual first' purchases 260, P2BB 97%" in text and "'Monthly first' purchases 240, P2BB 97%" in text, text)
check('a test followed by another test has no known kept arm', words.count('AHEAD') == 2, words)

# 13. tests across placements: what each variant shows on each placement, live ones count as showing it, a finished one is NOT READ
def cross_run(case, has_cross=True):
    rows = {'c-1': dict(ab_test_id='c-1', title='Order', type='paywall', state='live', segment_ids=[],
                        started_at=START, stopped_at=None, placements=[{'title': 'Home'}, {'title': 'Settings'}]),
            'c-2': dict(ab_test_id='c-2', title='Old order', type='paywall', state='completed', segment_ids=[],
                        started_at=START, stopped_at=STOP, placements=[{'title': 'Home'}])}
    shows = [{'title': v, 'weight': 50, 'flows': [], 'paywalls': [
        {'placement_title': 'Home', 'paywall_id': i, 'paywall_title': v},
        {'placement_title': 'Settings', 'paywall_id': 'p-plain', 'paywall_title': 'Plain'}]} for v, i in (('M', A), ('Y', B))]

    def fake(_adapty, args):
        if args[:2] == ['cross-ab-tests', 'list']:
            return {'data': list(rows.values()) if 'paywall' in args else [], 'meta': {}}, None
        if args[:2] == ['cross-ab-tests', 'get']:
            return dict(rows[args[2]], variants=shows), None
        return None, f'unexpected call {args}'
    reads.run_read, reads.has = fake, lambda _a, words: has_cross
    reads.FAILED.clear()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        tests = reads.cross_ab_tests(argparse.Namespace(adapty=f'fake-{case}', app=APP), {})
    return out.getvalue(), tests


text, tests = cross_run('cross')
check('a cross test names its placements and what each variant shows there',
      "'Order' on 'Home', 'Settings' / All users: 2" in text and "'Y' 50%: 'Home' shows 'Y', 'Settings' shows 'Plain'" in text, text)
check('only the finished cross test ends on an OUTCOME, and it is NOT READ',
      re.findall(r'OUTCOME [\w ]+', text) == ['OUTCOME NOT READ'], text)
check('a live cross test shows its content, a finished one does not',
      reads.shown_on('paywall_id', {}, {}, tests).get(B) == ["running test 'Order'"], tests)
text, tests = cross_run('cross-old', has_cross=False)
check('an old CLI: the cross tests are NOT READ, never none', 'NOT READ' in text and 'none listed' not in text and tests == [], text)

if failures:
    print(f'\n{len(failures)} failed')
    sys.exit(1)
print('\nall passed')
