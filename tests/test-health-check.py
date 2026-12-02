"""health-check's `health.py`, driven offline: the 28-day store check (STORE DOWN 28 DAYS).

A store that falls alone for a month while the app's total holds is caught neither by the weekly store check
(the shift is already inside its 3-week base) nor by the 28-day totals. The check compares the store's last 4
weekly sums with its 8 weeks before, against the store's own week-to-week spread, and fires only when the rest
of the app did not fall with it. Chart answers follow `analytics chart --json`: `data.segments[]`, the total
marked `is_total`, its days under `values`. Numbers are made up.
"""
import argparse
import contextlib
import datetime as dt
import importlib.util
import io
import pathlib
import random
import sys

sys.dont_write_bytecode = True

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent)
HEALTH = ROOT / 'plugin' / 'skills' / 'health-check' / 'references' / 'health.py'
spec = importlib.util.spec_from_file_location('health', HEALTH)
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)

failures = []
TO = '2026-12-02'          # the days read end on 2026-12-01
DAYS = 84


def check(label, ok, detail=''):
    print(f'{"ok  " if ok else "FAIL"}  {label}' + (f'  -- {detail}' if detail and not ok else ''))
    if not ok:
        failures.append(label)


def series(level, shift=1.0, from_day=56, noise=0.04, seed=1, then=1.0, then_day=DAYS):
    """Daily values: `level` a day with a weekday pattern and noise, times `shift` from day `from_day` on, and
    times `then` again from `then_day` on."""
    rnd = random.Random(seed)
    week = (1.05, 0.98, 0.97, 0.96, 1.0, 1.02, 1.02)
    return [level * week[i % 7] * (shift if i >= from_day else 1.0) * (then if i >= then_day else 1.0)
            * (1 + rnd.uniform(-noise, noise)) for i in range(DAYS)]


def run(stores, installs=2000.0):
    """Run health() on per-store daily revenue {store: [values]}; returns the printed report."""
    end = dt.date.fromisoformat(TO) - dt.timedelta(days=1)
    dates = [(end - dt.timedelta(days=DAYS - 1 - i)).isoformat() for i in range(DAYS)]
    total = [sum(v[i] for v in stores.values()) for i in range(DAYS)]

    def fake_cli(adapty, args):
        chart = args[args.index('--chart') + 1]
        flat = {'installs': installs, 'subscriptions_new': 40.0, 'trials_new': 120.0, 'refund_money': 20.0}
        if chart == 'revenue':
            segs = [{'is_total': True, 'values': [{'x': d, 'value': v} for d, v in zip(dates, total)]}]
            segs += [{'key': k, 'values': [{'x': d, 'value': v} for d, v in zip(dates, vs)]} for k, vs in stores.items()]
        else:
            segs = [{'is_total': True, 'values': [{'x': d, 'value': flat[chart]} for d in dates]}]
        return {'data': {'segments': segs}}, None

    health.cli, health.prefetch = fake_cli, lambda *a, **k: None
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        health.health(argparse.Namespace(app='app', adapty='adapty', to=TO))
    return out.getvalue()


def fires(report, store=None):
    lines = [l for l in report.splitlines() if 'STORE DOWN 28 DAYS' in l]
    return bool(lines) if store is None else any(f': {store} ' in l for l in lines)


# fires: Google Play falls 18% from four weeks ago while the App Store makes up for it
r = run({'app_store': series(1000, 1.08), 'play_store': series(480, 0.82)})
check('a store that falls alone for 4 weeks while the total holds fires', fires(r, 'play_store'), r[-600:])
check('its line carries the weekly numbers to date it', 'weekly revenue, oldest first' in r)
check('the store that grew does not fire', not fires(r, 'app_store'))

# silent: both stores fall together (the app fell; the app-wide checks own that)
r = run({'app_store': series(1000, 0.82), 'play_store': series(480, 0.82)})
check('silent when every store falls together', not fires(r))

# silent: one store only (a slow slide of the whole app, under the app's threshold)
r = run({'app_store': series(1500, 0.93)})
check('silent for an app with one store', not fires(r))

# silent: a store moving less than 10% (large enough in dollars, steady, falling alone)
r = run({'app_store': series(1000, 1.12), 'play_store': series(2000, 0.93)})
check('silent when the store falls under 10%', not fires(r))

# silent: an 11% fall inside a store whose weeks swing far more than that
r = run({'app_store': series(800, 1.06), 'play_store': series(2000, 0.89, noise=0.6, seed=4)})
check('silent when the fall is inside the store\'s own weekly swings', not fires(r))

# silent: a store whose loss is small money for an app this size
r = run({'app_store': series(5000, 1.01), 'play_store': series(60, 0.7)})
check('silent when the store earns too little to matter', not fires(r))

# no double line: a store down for 4 weeks and again in the last one fires the weekly check only
r = run({'app_store': series(1000, 1.1, then=1.15, then_day=77), 'play_store': series(480, 0.75, then=0.66, then_day=77)})
check('a drop in the last week fires the weekly store check', 'STORE DOWN: play_store' in r, r[-600:])
check('... and not the 28-day one as well', not fires(r, 'play_store'))

print()
print(f'{len(failures)} failure(s)' if failures else 'all passed')
sys.exit(1 if failures else 0)
