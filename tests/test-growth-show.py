"""growth-advisor's `reads.py` printers, driven offline: `show()` on conversion and chart answers, and the
name fallbacks. A rate above 100% is flagged in both shapes of answer and dates nothing; a period after the
window's end is never starred or read; a row with no name prints its id. A cell's counts give its rate: on the
fixed API `value_to_finished` of `value_from`, on the API before it `value_to` of `value_from` with a `^`; a period
with unfinished rows dates no fall. A paywall view rate up to 100.7% is valid. Ids and numbers are made up.
"""
import argparse
import contextlib
import importlib.util
import io
import pathlib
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


def shown(cmd, body, conv=True):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        reads.show('t', cmd, body, None, conv=conv)
    return out.getvalue()


CONV = 'analytics conversion --conversion view-paid --date-from 2025-01-01 --date-to 2025-06-30 --granularity month'
MONTHS = ['2025-01-01', '2025-02-01', '2025-03-01', '2025-04-01', '2025-05-01', '2025-06-01']


def pts(rates, months=MONTHS):
    return [{'x': m, 'value': r, 'value_to': 400, 'value_from': 1000} for m, r in zip(months, rates)]


# a: the whole-window answer, one value per group
text = shown(CONV, {'data': {'segments': [{'key': 'ios', 'title': 'App Store', 'value': 140.0},
                                          {'key': 'and', 'title': 'Google Play', 'value': 4.0}]}})
check('a whole-window rate above 100% is flagged', '! App Store' in text and 'Leave those rows out' in text, text)
check('a whole-window rate under 100% is not', '! Google Play' not in text, text)

# a: no onset on a total above 100%
total = {'key': 'total', 'is_total': True, 'values': pts([40, 41, 42, 130, 30, 30])}
text = shown(CONV, {'data': {'segments': [total]}})
check('a total above 100% is flagged', '! total' in text, text)
check('a total above 100% gets no onset', 'onset' not in text, text)
text = shown(CONV, {'data': {'segments': [dict(total, values=pts([40, 41, 42, 43, 30, 30]))]}})
check('a valid total still gets its onset', 'onset: peak 2025-04' in text, text)

# b: a partial bucket after the window's end
late = pts([40, 41, 42, 43, 44, 45, 99], MONTHS + ['2025-07-01'])
text = shown(CONV, {'data': {'segments': [dict(total, values=late)]}})
check('the window end is starred, not the partial month after it', '2025-06*' in text and '2025-07' not in text, text)
check('the partial month is never read', '99' not in text, text)
CHART = 'analytics chart --chart revenue --date-from 2025-01-01 --date-to 2025-06-30 --granularity month'
seg = {'key': 'x', 'title': 'App Store', 'values': [{'x': m, 'value': 10} for m in MONTHS] + [{'x': '2025-07-01', 'value': 0}]}
text = shown(CHART, {'data': {'segments': [seg]}}, conv=False)
check('a group live in the last full month counts as live', 'with a value in 2025-06: 1' in text, text)

# b: what show() returns has no partial month either, so the readers after it (moved, split_money) never
# compare the month still running with the last full one
CH = 'analytics chart --chart installs --date-from 2025-01-01 --date-to 2025-06-30 --granularity month'
tot = {'key': 'total', 'is_total': True, 'values': [{'x': m, 'value': 1000} for m in MONTHS] + [{'x': '2025-07-01', 'value': 200}]}
ch = {'key': 'ch', 'title': 'Organic', 'values': [{'x': m, 'value': 1000} for m in MONTHS] + [{'x': '2025-07-01', 'value': 200}]}
out = io.StringIO()
with contextlib.redirect_stdout(out):
    segs = reads.show('t', CH, {'data': {'segments': [tot, ch]}}, None)
    reads.moved(segs, 'channel')
check('moved() never reads the partial month after the window', '2025-07' not in out.getvalue() and 'moved in' not in out.getvalue(), out.getvalue())
body = {'data': {'segments': [{'key': 'a', 'values': [{'x': m, 'value': 1} for m in MONTHS + ['2025-07-01']]}]}}
reads.call = lambda _ad, _args: type('F', (), {'result': lambda self: (body, None)})()
b, _ = reads.cli('adapty', ['analytics', 'chart', '--date-from', '2025-01-01', '--date-to', '2025-06-30', '--app', 'x'])
check('cli() drops the period after --date-to', [p['x'] for p in reads.segments(b)[0]['values']][-1] == '2025-06-01', b)

# d: the agent reads the cells, the onset and the ! mark (external: output lines the skill acts on). Each row has a
# fake answer of the fixed API (`value` is `value_to_finished` of `value_from`) and of the API before it (no
# `value_to_finished`, `value` is `value_to` of `value_from`): both must give counts that make the rate and the same
# onset.
def conv_cmd(conv_id, f, t):
    return f'analytics conversion --conversion {conv_id} --date-from {f} --date-to {t} --granularity month'


def point(x, value, to, frm, unf=None, fin=None):
    p = {'x': x, 'value': value, 'value_to': to, 'value_from': frm}
    if unf is not None:
        p['value_from_unfinished'] = unf
    if fin is not None:
        p['value_to_finished'] = fin
    return p


def tot(values):
    return {'data': {'segments': [{'key': 'total', 'is_total': True, 'values': values}]}}


TP_MONTHS = ['2026-05-01', '2026-06-01', '2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01']
TRIAL_PAID = conv_cmd('trial-paid', '2026-05-01', '2026-11-27')
RN_MONTHS = ['2026-03-01', '2026-04-01', '2026-05-01', '2026-06-01', '2026-07-01']
RENEWAL = conv_cmd('paid-2period', '2026-03-01', '2026-11-27')


def renewal(fixed):
    """2026-08 to 2026-10 have unfinished rows (with `has_unfinished` false on the backend)."""
    def pt(x, value, to, frm, unf, fin, old_value):
        return point(x, value, to, frm, unf, fin) if fixed else point(x, old_value, to, frm, unf)
    return tot([pt(m, 50, 50, 100, 0, 50, 50) for m in RN_MONTHS]
               + [pt(m, 25, 20, 40, 60, 10, 50) for m in ('2026-08-01', '2026-09-01', '2026-10-01')]
               + [pt('2026-11-01', 0, 1, 0, 50, 0, 0)])


ROWS = [
    # (id, cmd, answer, lines that must be printed, lines that must not)
    ('cell counts finished rows, fixed api', conv_cmd('trial-paid', '2026-11-01', '2026-11-30'),
     tot([point('2026-11-01', 50, 3, 2, 1, 1)]), ['50% 1/2', 'the rate to grade: total none finished yet'],
     ['3/2', '^']),
    ('cell is value_to of value_from, api before', conv_cmd('trial-paid', '2026-11-01', '2026-11-30'),
     tot([point('2026-11-01', 66.67, 2, 3, 1)]), ['66.67% 2/3^', '^ = an older answer'], []),
    ('a rate above 100% of the api before is marked', conv_cmd('trial-paid', '2026-11-01', '2026-11-30'),
     tot([point('2026-11-01', 150, 3, 2, 1)]), ['150% 3/2^', '! total', 'likely Adapty bug'], []),
    ('unfinished last month is no fall, fixed api', TRIAL_PAID,
     tot([point(m, 40, 40, 100, 0, 40) for m in TP_MONTHS] + [point('2026-11-01', 10, 30, 10, 90, 1)]),
     ['10% 1/10', 'onset: peak', 'not finished yet: total 2026-11 (90 still running)',
      'the rate to grade: total 40.00% 240/600'],
     ['below it since', '^']),
    ('unfinished last month is no fall, api before', TRIAL_PAID,
     tot([point(m, 40, 40, 100) for m in TP_MONTHS] + [point('2026-11-01', 100, 10, 10, 90)]),
     ['100% 10/10^', 'onset: peak', 'the rate to grade: total 40.00% 240/600'], ['below it since']),
    ('old periods with unfinished rows are no fall, fixed api', RENEWAL, renewal(True),
     ['25% 10/40', 'onset: peak', 'not finished yet: total 2026-08 (60 still running), 2026-09 (60 still running), '
      '2026-10 (60 still running), 2026-11 (50 still running)',
      'the rate to grade: total 50.00% 250/500'], ['below it since', '^']),
    ('old periods with unfinished rows are no fall, api before', RENEWAL, renewal(False),
     ['50% 20/40^', 'onset: peak', 'the rate to grade: total 50.00% 250/500'], ['below it since']),
    ('a whole-window trial-paid rate is not graded', conv_cmd('trial-paid', '2026-05-01', '2026-11-27'),
     {'data': {'segments': [{'key': 'total', 'is_total': True, 'title': 'total', 'value': 30.0}]}},
     ['never grade them'], ['! total']),
    ('a view rate of 100.4% is valid', conv_cmd('view-trial', '2026-10-01', '2026-10-31'),
     tot([point('2026-10-01', 100.4, 502, 500)]), ['up to 100.7% is valid'], ['! total', 'likely Adapty bug', '^']),
    ('a view-paid rate of exactly 100.7% is valid', conv_cmd('view-paid', '2026-10-01', '2026-10-31'),
     tot([point('2026-10-01', 100.7, 1007, 1000)]), ['up to 100.7% is valid'], ['! total', 'likely Adapty bug']),
    ('a whole-window view-paid rate of 100.4% is valid', conv_cmd('view-paid', '2026-05-01', '2026-10-31'),
     {'data': {'segments': [{'key': 'total', 'is_total': True, 'title': 'total', 'value': 100.4}]}},
     ['up to 100.7% is valid'], ['! total', 'likely Adapty bug']),
    ('annual cohorts all finished give the rate to grade', conv_cmd('paid-2period', '2024-12-01', '2025-11-30'),
     tot([point(m, 40, 40, 100, 0, 40) for m in ('2025-01-01', '2025-02-01', '2025-03-01', '2025-04-01', '2025-05-01')]),
     ['the rate to grade: total 40.00% 200/500'], ['not finished yet:']),
    ('a view rate past 100.7% is marked', conv_cmd('view-trial', '2026-10-01', '2026-10-31'),
     tot([point('2026-10-01', 100.8, 504, 500)]), ['! total', 'likely Adapty bug'], []),
    ('an install rate of 300% is marked', conv_cmd('install-trial', '2026-10-01', '2026-10-31'),
     tot([point('2026-10-01', 300, 300, 100)]), ['! total', 'likely Adapty bug'], ['up to 100.7% is valid']),
]


def test_conversion_cells():
    for rid, cmd, body, want, never in ROWS:
        try:
            text = shown(cmd, body)
        except Exception as e:
            check(rid, False, f'{type(e).__name__}: {e}')
            continue
        missing = [w for w in want if w not in text]
        extra = [w for w in never if w in text]
        check(rid, not missing and not extra, f'missing {missing}, unexpected {extra}\n{text}')


test_conversion_cells()

# c: no name falls back to the id
ID = '00000000-0000-4000-8000-0000000000f1'
reads.prefetch = lambda *_a: None
reads.every_page = lambda _ad, _app, _n: [{'id': ID, 'title': '', 'name': None, 'developer_id': ''}]
names, _ = reads.name_map('adapty', 'app', ['flows'])
check('a row with no title, name or developer id is named by its id', names.get(ID) == ID, names)
reads.shown_on = lambda *_a: {}
reads.lifetime = lambda *_a: {}
out = io.StringIO()
with contextlib.redirect_stdout(out):
    reads.flows_reach(argparse.Namespace(), {}, [{'id': ID, 'name': None, 'status': 'published'}], [], [])
check('a flow with no name prints its id', ID in out.getvalue() and 'None' not in out.getvalue(), out.getvalue())

if failures:
    print(f'\n{len(failures)} failed')
    sys.exit(1)
print('\nall passed')
