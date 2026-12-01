"""growth-advisor's audit and the month still running, driven offline: `reads.py`'s `month_in_progress()`.

Every audit read ends with the last full month. An app or a placement that went live this month shows
nothing there, so the audit says so first, and ends with the main reads over this month so far
(`this_month()`), one column that is never starred as the last full month. Chart answers follow the shape of
`analytics chart --json`: `data.segments[]`, the total group marked `is_total`, its months under `values`.
Numbers are made up.
"""
import argparse
import contextlib
import importlib.util
import io
import pathlib
import sys

sys.dont_write_bytecode = True

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent)
READS = ROOT / 'plugin' / 'skills' / 'growth-advisor' / 'references' / 'reads.py'
spec = importlib.util.spec_from_file_location('reads', READS)
reads = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reads)

failures = []


def check(label, ok, detail=''):
    print(f'{"ok  " if ok else "FAIL"}  {label}' + (f'  -- {detail}' if detail and not ok else ''))
    if not ok:
        failures.append(label)


def answer(months):
    return {'data': {'segments': [{'title': 'Total', 'is_total': True,
                                   'values': [{'x': m, 'value': v} for m, v in months]}]}}


def run(window, now, to='2026-11-26'):
    """`window` and `now` map a chart id to its answer's months over the window and over this month."""
    def fake(_adapty, args):
        cid = args[args.index('--chart') + 1]
        frm = args[args.index('--date-from') + 1]
        return answer((now if frm.endswith('-11-01') else window).get(cid, [])), None
    reads._CALLS.clear()
    reads.run_read = fake
    a = argparse.Namespace(adapty='adapty', app='app', to=to, months=6)
    f, t = reads.window(a.months, a.to)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = reads.month_in_progress(a, f, t)
    return r, buf.getvalue()


def test_new_app_says_so():
    r, out = run({'installs': [('2026-10-01', 12)], 'revenue': [('2026-10-01', 0)]},
                 {'installs': [('2026-11-01', 900)], 'revenue': [('2026-11-01', 450.0)]})
    check('more installs this month than the window: a NOTE', 'NOTE' in out and 'installs (900)' in out, out)
    check('the NOTE names revenue too', 'revenue (450)' in out, out)
    check('the NOTE points at the section that reads it', 'this month so far" at the end reads 2026-11-01 .. 2026-11-26' in out, out)
    check('the NOTE asks for no reads by hand', 'run it again' not in out, out)
    check('the section runs when the month leads', reads.running_month_leads(r) is True, r)


def test_settled_app_quiet():
    r, out = run({'installs': [('2026-0%d-01' % m, 1000) for m in range(5, 10)] + [('2026-10-01', 1000)],
                  'revenue': [('2026-10-01', 5000.0)]},
                 {'installs': [('2026-11-01', 800)], 'revenue': [('2026-11-01', 4000.0)]})
    check('a month in progress smaller than the window: quiet', 'NOTE' not in out, out)
    check('it compared both', r == {'installs': (6000, 800), 'revenue': (5000.0, 4000.0)}, r)
    check('no section for a settled app', reads.running_month_leads(r) is False, r)
    check('no section when nothing was compared', reads.running_month_leads(None) is False)


def test_first_of_month():
    r, out = run({}, {'installs': [('2026-11-01', 5)]}, to='2026-11-01')
    check('on the first of a month nothing is read', r is None and out == '', (r, out))


PLACEMENT = '6a0f3e21-9b4c-4d7e-8f12-3c5b7a9d1e04'


def test_this_month_section():
    calls = []

    def fake(_adapty, args):
        calls.append(args)
        if args[1] == 'conversion':
            return {'data': {'segments': [{'title': 'Total', 'is_total': True, 'values': [
                {'x': '2026-11-01', 'value': 4.0, 'value_to': 8, 'value_from': 200}]}]}}, None
        segs = [{'title': 'Total', 'is_total': True, 'values': [{'x': '2026-11-01', 'value': 40}]}]
        if 'placement_id' in args:
            segs.append({'key': PLACEMENT, 'title': PLACEMENT, 'values': [{'x': '2026-11-01', 'value': 40}]})
        return {'data': {'segments': segs}}, None
    reads._CALLS.clear()
    reads.run_read = fake
    a = argparse.Namespace(adapty='adapty', app='app', to='2026-11-26', months=6)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        reads.this_month(a, {PLACEMENT: 'Onboarding paywall'})
    out = buf.getvalue()
    check('the section has its own header', '# this month so far, 2026-11-01 .. 2026-11-26: not over' in out, out[:300])
    check('every read covers the month so far', calls and all(
        c[c.index('--date-from') + 1] == '2026-11-01' and c[c.index('--date-to') + 1] == '2026-11-26' for c in calls),
        [c for c in calls if c[c.index('--date-from') + 1] != '2026-11-01'][:2])
    check('no column is starred as a full month', '2026-11*' not in out, out)
    check('revenue, installs, subscriptions and conversions are read',
          all(w in out for w in ('revenue by payment', 'installs by country', 'new subscriptions by placement',
                                 'conversion view-paid')), out)
    check('view-paid is read on each placement that sold, by name', 'view-paid on Onboarding paywall, this month so far'
          in out and any(f'placement_id={PLACEMENT}' in ' '.join(c) for c in calls), out)


def test_audit_calls_it_only_when_the_month_leads():
    import inspect
    src = inspect.getsource(reads.audit)
    check('audit keeps what month_in_progress compared', 'running = month_in_progress(a, f, t)' in src)
    check('audit runs the section only when the month leads',
          'if running_month_leads(running):\n        this_month(a, names)' in src, src[-600:])


for t in (test_new_app_says_so, test_settled_app_quiet, test_first_of_month, test_this_month_section,
          test_audit_calls_it_only_when_the_month_leads):
    try:
        t()
    except Exception as e:
        check(t.__name__, False, f'{type(e).__name__}: {e}')
print(f'\n{len(failures)} failure(s)')
sys.exit(1 if failures else 0)
