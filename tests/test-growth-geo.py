"""growth-advisor's top-countries block, driven offline: `reads.py`'s `geo()` against fixture answers.

Country keys are ISO codes as charts give them; conversions are read per country with `--filter country=`
and `--filter store=` (App Store), by month. Trial → paid and the first renewal are graded from the months with
no unfinished rows only; the view rates from `data.value`. Grades come from `market-grid.csv` next to `reads.py`.
Numbers are made up.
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


def seg(code, title, value):
    return {'key': code, 'title': title, 'value': value, 'values': [{'x': '2026-10-01', 'value': value}]}


def total(rows):
    return [{'key': None, 'title': 'Total', 'is_total': True, 'value': sum(r['value'] for r in rows)}] + rows


REVENUE = total([seg('US', 'United States', 50000), seg('GB', 'United Kingdom', 9000), seg('DE', 'Germany', 7000),
                 seg('FR', 'France', 5000), seg('CA', 'Canada', 4000), seg('BR', 'Brazil', 900),
                 seg('JP', 'Japan', 800)])
INSTALLS = total([seg('US', 'United States', 40000), seg('BR', 'Brazil', 30000), seg('JP', 'Japan', 20000),
                  seg('GB', 'United Kingdom', 6000), seg('DE', 'Germany', 5000), seg('FR', 'France', 4000),
                  seg('CA', 'Canada', 3000)])
RATES = {('trial-paid', 'JP'): 1.0, ('trial-paid', 'US'): 90.0}
BASES = {}
POINTS = {}   # (conversion, country): monthly points in place of one finished month
MIX = [('Annual', 30), ('Weekly', 70)]
RENEW = [{'title': 'Weekly', 'value': 60.0, 'value_from': 200, 'value_to': 120,
          'values': [{'x': '2026-06-01', 'value': 60.0, 'value_to': 120, 'value_from': 200}]},
         {'title': 'Annual', 'value': 30.0, 'value_from': 10, 'value_to': 3,
          'values': [{'x': '2026-06-01', 'value': 30.0, 'value_to': 3, 'value_from': 10}]}]
RENEW_FROM = {}   # --date-from of a paid-2period read: its groups in place of RENEW
COUNTRY_VALUES = [('US', 'United States'), ('GB', 'United Kingdom'), ('DE', 'Germany'), ('FR', 'France'),
                  ('CA', 'Canada'), ('BR', 'Brazil'), ('JP', 'Japan')]


def p(x, value, to, frm, unf=None, fin=None):
    pt = {'x': x, 'value': value, 'value_to': to, 'value_from': frm}
    if unf is not None:
        pt['value_from_unfinished'] = unf
    if fin is not None:
        pt['value_to_finished'] = fin
    return pt


def run(stores=('app_store',), category='Productivity', f='2026-05-01', t='2026-10-31'):
    def fake(_adapty, args):
        if args[:3] == ['analytics', 'values', '--dimension'] and args[3] == 'country':
            return {'data': [{'value': 'v-' + c, 'label': t} for c, t in COUNTRY_VALUES]}, None
        if args[:3] == ['analytics', 'values', '--dimension'] and args[3] == 'store':
            labels = {'app_store': 'App Store', 'play_store': 'Google Play'}
            return {'data': [{'value': s, 'label': labels[s]} for s in stores]}, None
        if args[:2] == ['analytics', 'chart'] and 'subscriptions_new' in args:
            return {'data': {'segments': total([seg(k, k, v) for k, v in MIX])}}, None
        if args[:2] == ['analytics', 'conversion'] and 'paid-2period' in args:
            return {'data': {'segments': RENEW_FROM.get(args[args.index('--date-from') + 1], RENEW)}}, None
        if args[:2] == ['analytics', 'conversion']:
            conv = args[args.index('--conversion') + 1]
            flt = [args[i + 1] for i, x in enumerate(args) if x == '--filter']
            code = next(x.split('=', 1)[1] for x in flt if x.startswith('country='))
            if not code.startswith('v-'):
                return None, f'not a filter value: {code}'
            code = code[2:]
            rate = RATES.get((conv, code), 30.0 if conv == 'trial-paid' else 1.5)
            base = BASES.get((conv, code), 1000)
            pts = POINTS.get((conv, code)) or [p('2026-10-01', rate, rate * base / 100, base, 0)]
            return {'data': {'value': rate, 'value_from': base,
                             'segments': [{'key': None, 'title': 'Total', 'is_total': True, 'values': pts}]}}, None
        return None, f'unexpected call {args}'
    reads.run_read = fake
    reads._CALLS.clear()
    reads.FAILED.clear()
    a = argparse.Namespace(adapty='fake', app='app', to=None, category=category)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rows = reads.geo(a, REVENUE, INSTALLS, f, t)
    return rows, out.getvalue()


def test_top_countries():
    rows, _ = run()
    codes = [r['country'] for r in rows]
    check('top countries: top 5 by revenue plus low-rpi install countries', set(codes) == {'US', 'GB', 'DE', 'FR', 'CA', 'BR', 'JP'}, codes)
    low = {r['country'] for r in rows if r['low_rpi']}
    check('BR and JP flagged low revenue per install', low == {'BR', 'JP'}, low)


def test_grade():
    rows, _ = run()
    by = {r['country']: r for r in rows}
    check('JP trial-paid below the APAC p25 is weak', by['JP']['trial_paid_grade'] == 'weak', by['JP'])
    check('US trial-paid above the US p75 is strong', by['US']['trial_paid_grade'] == 'strong', by['US'])
    check('Canada has no region row: no grade', by['CA']['region'] is None and by['CA']['trial_paid_grade'] is None, by['CA'])


def test_category_fallback():
    row = reads.grid_row('trial-paid', 'Weekly', 'MEA', 'No Such Category')
    check('a category with no row falls back to All categories', row and row['category_used'] == 'All categories', row)


def test_google_play_only():
    rows, out = run(stores=('play_store',))
    check('Google Play only: no grades', all(r['trial_paid_grade'] is None and r['view_paid_grade'] is None for r in rows))
    check('Google Play only: says why', 'no median: Google Play' in out, out[:300])


def test_print():
    _, out = run()
    lines = [l for l in out.splitlines() if l.startswith('   ') and ' rpi ' in l]
    check('block heading', out.lstrip().startswith('## top countries:'), out[:120])
    check('one line per country', len(lines) == 7, len(lines))
    jp = next((l for l in lines if l.split()[0] == 'JP'), '')
    check('a line carries rpi, both rates, the grade and the language', all(x in jp for x in ('rpi', 'view-paid', 'trial-paid', 'weak', 'ja')), jp)
    check('revenue per install is never graded', not any('rpi weak' in l or 'rpi strong' in l for l in lines))


def test_small_base_not_graded():
    BASES[('trial-paid', 'JP')] = 5
    try:
        rows, _ = run()
    finally:
        BASES.clear()
    jp = next(r for r in rows if r['country'] == 'JP')
    check('a rate on under 20 trials is not graded', jp['trial_paid_grade'] is None, jp)


def test_zero_revenue_not_top():
    global REVENUE
    keep = REVENUE
    REVENUE = total([seg('US', 'United States', 900), seg('GE', 'Georgia', 0), seg('NO', 'Norway', 0)])
    try:
        rows, _ = run()
    finally:
        REVENUE = keep
    codes = {r['country'] for r in rows}
    check('a country with no revenue is not a revenue leader', 'NO' not in codes and 'GE' not in codes, codes)


def test_all_plans_row():
    rows, out = run()
    jp = next(r for r in rows if r['country'] == 'JP')
    check('rates across plans are graded against the All plans row', jp['plan_used'] == 'All plans', jp)
    check('the filter value comes from analytics values', not reads.FAILED, reads.FAILED)


def test_deeper_countries():
    rows, out = run()
    by = {r['country']: r for r in rows}
    check('view-trial is graded per country', by['US'].get('view_trial_grade') is not None, by['US'])
    check('plan mix per country', abs(by['US']['plan_mix'].get('Weekly', 0) - 0.7) < 1e-9, by['US'].get('plan_mix'))
    check('first renewal of the main plan, top 3 only',
          by['US'].get('first_renewal', {}).get('plan') == 'Weekly' and 'first_renewal' not in by['CA'],
          (by['US'].get('first_renewal'), by['CA'].get('first_renewal')))
    check('the second line carries the mix', 'Weekly 70%' in out, out[-900:])
    check('no per-country reach read', 'reach' not in out.split('## top countries')[1], out[-900:])


def months_left(pts, fixed):
    return [p(m, 40, 40, 100, 0, 40 if fixed else None) for m in ('2026-09-01', '2026-10-01')] + pts


# the fixed API's November is value_to_finished 1 of value_from 10 with 90 unfinished; the API before it gives
# value_to 5 of value_from 10 and no value_to_finished
TP_FIXED = months_left([p('2026-11-01', 10, 5, 10, 90, 1)], True)
TP_BEFORE = months_left([p('2026-11-01', 50, 5, 10, 90)], False)
MONTHLY = [('Monthly', 80), ('Annual', 20)]
ANNUAL = [('Annual', 80), ('Monthly', 20)]


def renew_group(title, fixed):
    """October has ended (30 of 60), November has not (50 unfinished, none ended)."""
    if fixed:
        return [{'title': title, 'value': 50, 'value_from': 60, 'value_to': 35, 'value_to_finished': 30,
                 'values': [p('2026-10-01', 50, 30, 60, 0, 30), p('2026-11-01', 0, 5, 0, 50, 0)]}]
    return [{'title': title, 'value': 58.3, 'value_from': 60, 'value_to': 35,
             'values': [p('2026-10-01', 50, 30, 60, 0), p('2026-11-01', 0, 5, 0, 50)]}]


ANNUAL_OLD = {'2024-12-01': [{'title': 'Annual', 'value': 40.0, 'value_from': 100, 'value_to': 40, 'value_to_finished': 40,
                              'values': [p('2025-01-01', 40, 20, 50, 0, 20), p('2025-06-01', 40, 20, 50, 0, 20)]}]}
UNFINISHED_ROWS = [
    # (id, trial-paid points, plan mix, recent renewal groups, older cohorts by --date-from, lines that must print)
    ('fixed api', TP_FIXED, MONTHLY, renew_group('Monthly', True), {},
     ['trial-paid 40.00% vs', 'first renewal of Monthly 50.00% 30/60, 2025-12..2026-11 finished periods']),
    ('api before', TP_BEFORE, MONTHLY, renew_group('Monthly', False), {},
     ['trial-paid 40.00% vs', 'first renewal of Monthly 50.00% 30/60, 2025-12..2026-11 finished periods']),
    ('annual main plan, older cohorts', TP_FIXED, ANNUAL, renew_group('Annual', True), ANNUAL_OLD,
     ['first renewal of Annual 40.00% 40/100, cohorts 2024-12..2025-11, all finished']),
]


def test_unfinished_months_not_graded():
    """external: the printed trial-paid grade and first renewal line come from the months with no unfinished rows,
    with the answer of the fixed API (value_to_finished of value_from) and of the API before it (no
    value_to_finished);
    an annual main plan's first renewal comes from the cohorts 13 to 24 months old, all finished."""
    global MIX, RENEW
    keep = MIX, RENEW, RATES.get(('trial-paid', 'US'))
    for rid, tp, mix, renew, older, want in UNFINISHED_ROWS:
        POINTS[('trial-paid', 'US')] = tp
        RATES[('trial-paid', 'US')] = 38.6   # data.value: 81 of 210 on the fixed API, not graded
        MIX, RENEW = mix, renew
        RENEW_FROM.update(older)
        try:
            rows, out = run(f='2026-06-01', t='2026-11-30')
        except Exception as e:
            check(rid, False, f'{type(e).__name__}: {e}')
            continue
        finally:
            POINTS.clear()
            RENEW_FROM.clear()
            MIX, RENEW, RATES[('trial-paid', 'US')] = keep
        lines = out.splitlines()
        i = next((j for j, x in enumerate(lines) if x.startswith('   US ')), None)
        block = '\n'.join(lines[i:i + 2]) if i is not None else ''
        missing = [w for w in want if w not in block]
        graded = 'trial-paid 40.00% vs' not in want or any(g in block.split('trial-paid', 1)[1].split('|')[0]
                                                          for g in ('weak', 'typical', 'strong'))
        check(f'graded from finished periods only, {rid}', not missing and graded, f'missing {missing}\n{block}')


for t in (test_unfinished_months_not_graded, test_deeper_countries, test_all_plans_row, test_small_base_not_graded, test_zero_revenue_not_top, test_top_countries, test_grade, test_category_fallback, test_google_play_only, test_print):
    try:
        t()
    except Exception as e:  # a missing function is a failure, not a crash of the whole file
        check(t.__name__, False, f'{type(e).__name__}: {e}')
print(f'\n{len(failures)} failure(s)')
sys.exit(1 if failures else 0)
