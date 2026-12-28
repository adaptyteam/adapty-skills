#!/usr/bin/env python3
"""Run health-check's reads: the recent days of an Adapty app against its own normal level.

    python3 <skill>/references/health.py --app <APP_ID> --adapty "$ADAPTY" [--to YYYY-MM-DD]

It reads the last 12 weeks by day and compares the recent days with the app's own normal level: the
last day against its usual range and its weekday, the last 7 days against the 3 weeks before, a 28-day
trend, each store (its last 7 days, and its last 4 weeks against the 8 before while the rest of the app
held), refund days, installs, the active subscriptions and billing issues. It prints the week and the 28 days as a table, then the
signals, the costliest first, or NONE.

Reads run side by side inside the CLI's limits: each analytics route takes 25 calls per 10 seconds per app,
so calls to one route start at least PACE apart, and a throttled call waits the time the server names and
runs again. Run one health.py at a time and nothing else against the app meanwhile: two at once share
the same limit and throttle each other.

A read that fails is listed at the end: say in the reply what could not be read. Every call is a read;
nothing here writes.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import json
import math
import os
import random
import shlex
import shutil
import subprocess
import sys
import threading
import time

FAILED = []

DATA = ('chart', 'conversion', 'funnel', 'retention', 'ltv', 'cohort')   # the rate-limited analytics routes
PACE = 0.5      # seconds between two starts on one limited route: each takes 25 calls per 10 seconds per app,
                # and a call reaches the server a variable moment after it starts
TRIES = 6       # a throttled call runs at most this many times, about half a minute of waiting in all
_LOCK = threading.Lock()
_NEXT = {}      # limited route -> the earliest moment its next call may start
_CALLS = {}     # (adapty, args) -> Future: a read asked for twice runs once
_POOLS = {None: cf.ThreadPoolExecutor(6)}   # one pool per limited route, so one route's queue never holds up another's


def route(args):
    """The rate-limited route a call goes to, or None: the analytics data commands and the flow, paywall, placement
    and A/B test metrics are limited per app; the other lists and gets are not."""
    if len(args) > 1 and args[0] == 'analytics' and args[1] in DATA:
        return args[1]
    if len(args) > 2 and args[0] in ('flows', 'paywalls', 'placements', 'ab-tests') and args[1] == 'metrics':
        return ' '.join(args[:3])
    return None


def slot(rt, after=0.0):
    """Wait for the route's next free start. `after` (a throttle's wait) also moves every later start back."""
    with _LOCK:
        now = time.monotonic()
        start = max(now + after, _NEXT.get(rt, 0.0))
        _NEXT[rt] = start + PACE
    time.sleep(max(0.0, start - now))


_ARGV = {}     # $ADAPTY string -> the argv every call starts with


def argv(adapty):
    """The words $ADAPTY stands for. An npx form (`npx --yes adapty@latest`) resolves once to the binary npx
    installed, so the reads side by side start that binary rather than npx each, which would race on npx's
    cache and pay its start-up on every call. A form that does not resolve stays as given."""
    if adapty in _ARGV:
        return _ARGV[adapty]
    words = [w.strip('"') for w in shlex.split(adapty, posix=os.name != 'nt')]  # posix=False keeps a Windows path's backslashes
    spec = next((w for w in words[1:] if not w.startswith('-')), None)
    npx = bool(words) and os.path.basename(words[0]) in ('npx', 'npx.cmd')
    if words:
        words[0] = shutil.which(words[0]) or words[0]  # Windows: `adapty` and `npx` are .cmd shims
    if npx and spec:
        try:
            p = subprocess.run([words[0], '--yes', '-p', spec, '-c', 'command -v adapty'], capture_output=True,
                               text=True, timeout=300)
            path = (p.stdout.strip().splitlines() or [''])[-1] if p.returncode == 0 else ''
            if path and os.path.isfile(path):
                words = [path]
        except (OSError, subprocess.TimeoutExpired):
            pass
    _ARGV[adapty] = words
    return words


def run_read(adapty, args):
    """Run one CLI read. A throttle (status 429, or 503) waits the server's `retry_after_seconds` or 1, 2, 4,
    8, 16 s, whichever is longer, and runs the call again, TRIES times at most. Returns (body, error)."""
    cmd = argv(adapty) + list(args) + ['--json']
    rt, wait = route(args), 0.0
    for attempt in range(1, TRIES + 1):
        if rt:
            slot(rt, wait)
        elif wait:
            time.sleep(wait)
        p = subprocess.run(cmd, capture_output=True, text=True)
        out, body = p.stdout, None
        if '{' in out:
            try:
                body = json.JSONDecoder().raw_decode(out[out.index('{'):])[0]
            except ValueError:
                body = None
        if p.returncode == 0 and isinstance(body, dict) and 'error' not in body:
            return body, None
        err = body.get('error') if isinstance(body, dict) else None
        err = err if isinstance(err, dict) else {}
        status = err.get('status') or err.get('status_code') or err.get('statusCode')
        if status in (429, 503) and attempt < TRIES:
            # the server's wait, growing on each throttle in a row, with jitter so waiting calls do not collide
            wait = max(float(err.get('retry_after_seconds') or 0), 2.0 ** (attempt - 1)) + random.uniform(0.2, 1.0)
            continue
        msg = err.get('message')
        if status == 429:
            msg = f'throttled {TRIES} times: {msg}'
        return None, msg or ((p.stderr.strip().splitlines() or ['exit %d' % p.returncode])[-1][:200])
    return None, 'throttled'



def call(adapty, args):
    """The read as a future, started once."""
    key, rt = (adapty,) + tuple(args), route(args)
    with _LOCK:
        f = _CALLS.get(key)
        if f is None:
            pool = _POOLS.get(rt) or _POOLS.setdefault(rt, cf.ThreadPoolExecutor(2))
            f = _CALLS[key] = pool.submit(run_read, adapty, list(args))
    return f


def cli(adapty, args):
    """One CLI read, waited for. Returns (body, error), with any period after `--date-to` dropped."""
    body, err = call(adapty, args).result()
    if '--date-to' in args[:-1]:
        clip(body, args[args.index('--date-to') + 1])
    return body, err


def clip(body, end):
    """Drop every dated period after `end` from each group: a period after the window's end is a partial
    bucket, and a reader that took the last period would grade the month still running as the last full one."""
    for s in segments(body):
        v = s.get('values')
        if v and all(len(label(p.get('x'))) == 10 and label(p.get('x'))[4] == '-' for p in v):
            s['values'] = [p for p in v if label(p.get('x')) <= end]


def prefetch(adapty, calls):
    """Start reads the code below reads in order, so they run side by side; cli() then waits for each."""
    for args in calls:
        call(adapty, args)


def has(adapty, words):
    """Whether this CLI has the command: its `--help` exits 0."""
    try:
        p = subprocess.run(argv(adapty) + list(words) + ['--help'], capture_output=True, text=True)
    except OSError:
        return False
    return p.returncode == 0


def has_analytics(adapty):
    """Whether this CLI has the analytics topic. An older install answers every read with "command not
    found", which would print as dozens of failed reads instead of one fix."""
    return has(adapty, ['analytics', 'catalog'])




def num(v):
    if v is None:
        return '-'
    a = abs(v)
    if a >= 1e6:
        return f'{v / 1e6:.2f}M'
    if a >= 1e4:
        return f'{v / 1e3:.1f}k'
    if a >= 100:
        return f'{v:.0f}'
    return f'{v:.2f}' if isinstance(v, float) else str(v)


def label(x):
    return x[:10] if isinstance(x, str) and len(x) >= 10 and x[4] == '-' else str(x)


def segments(body):
    return ((body or {}).get('data') or {}).get('segments') or []



def chart(chart_id, f, t, gb=None, gran='month', filters=()):
    a = ['analytics', 'chart', '--chart', chart_id, '--date-from', f, '--date-to', t, '--granularity', gran]
    a += ['--group-by', gb] if gb else []
    for flt in filters:
        a += ['--filter', flt]
    return a



# --- health: the recent days against the app's own normal level -------------------------------------------
# Size by the last 28 days' revenue: (floor, name, week-drop threshold, level window in days,
# smallest dollar gap worth a line, smallest daily installs a collapse check runs on, refund floor in USD).
SIZES = ((1e6, 'very large', .08, 56, 20000, 4000, 3000), (3e5, 'large', .10, 56, 5000, 1000, 1000),
         (1e5, 'upper mid', .15, 28, 2000, 400, 500), (3e4, 'mid', .20, 28, 500, 100, 200),
         (1e4, 'small', .30, 28, 150, 30, 100), (3e3, 'very small', .40, 14, 50, 10, 50),
         (0, 'tiny', .50, 14, 10, 2, 25))
MAD_K = 1.4826   # MAD to a standard deviation on normal data
LEVELS = ('active subscriptions',)              # a count on each day, never summed over days
UP_IS_BAD = ('refunds', 'billing issues')       # flagged when they rise, not when they fall
BASE_FLOOR = 100      # active subscriptions under which a few endings move the base
BILLING_FLOOR = 10    # billing issues a week more than usual before a rise counts


def _median(xs):
    s = sorted(xs)
    n = len(s)
    return 0.0 if not n else (s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2)


def _mad(xs):
    m = _median(xs)
    return _median([abs(x - m) for x in xs])


def level_band(prior, k=3.0):
    """The app's normal level for a day: median and a robust band over the prior days."""
    m = _median(prior)
    spread = max(MAD_K * _mad(prior), .02 * abs(m), 1.0)
    return m, max(m - k * spread, 0.0), m + k * spread


def weekday_band(vals, i, window, k=2.5):
    """What day i usually is for its weekday: the level times the median of the last 8 same-weekday ratios,
    each against the median of the `window` days before it. None when there are fewer than 2 such days."""
    ratios = []
    for j in range(i - 7, -1, -7):
        before = vals[max(0, j - window):j]
        if len(before) >= 4 and _median(before) > 0:
            ratios.append(vals[j] / _median(before))
        if len(ratios) == 8:
            break
    if len(ratios) < 2:
        return None
    level = _median(vals[max(0, i - window):i])
    f = _median(ratios)
    if not (1 / 3 <= f <= 3) or _mad(ratios) / f > .40:
        f = 1.0
    exp = level * f
    spread = max(level * MAD_K * _mad(ratios), .05 * abs(exp), 1.0)
    return exp, max(exp - k * spread, 0.0)


def trend(vals):
    """Theil-Sen slope as a share of the median per day, and the Mann-Kendall p-value."""
    n = len(vals)
    slopes = [(vals[j] - vals[i]) / (j - i) for i in range(n) for j in range(i + 1, n)]
    m = _median(vals)
    s = sum((vals[j] > vals[i]) - (vals[j] < vals[i]) for i in range(n) for j in range(i + 1, n))
    var = n * (n - 1) * (2 * n + 5) / 18
    z = 0.0 if s == 0 else (s - (1 if s > 0 else -1)) / math.sqrt(var)
    return (_median(slopes) / max(m, 1.0)), math.erfc(abs(z) / math.sqrt(2))


def day_series(body):
    """{group key or 'total': (dates, values)} from a daily chart."""
    out = {}
    for s in segments(body):
        pts = s.get('values') or []
        out['total' if s.get('is_total') else s.get('key')] = ([label(p.get('x')) for p in pts],
                                                                [float(p.get('value') or 0) for p in pts])
    return out


def drift_onset(vals, dates, thr):
    """The first day of the run of days, ending on the last, whose 7-day mean sits below the 21 days before it
    by the threshold; and the dollars below that earlier level since then."""
    start = None
    for i in range(len(vals) - 1, 27, -1):
        r7, p21 = sum(vals[i - 6:i + 1]) / 7, sum(vals[i - 27:i - 6]) / 21
        if p21 > 0 and r7 / p21 < 1 - thr:
            start = i
        else:
            break
    if start is None:
        return None, 0.0
    base = sum(vals[start - 27:start - 6]) / 21
    # the week that crossed the line began at start - 6, but the fall itself began at its first day that sits
    # below the line and stays below it on average: a sharp fall crosses in a day or two
    first = next((d for d in range(start - 6, len(vals))
                  if vals[d] < base * (1 - thr) and sum(vals[d:]) / len(vals[d:]) < base * (1 - thr)), start)
    return dates[first], sum(max(base - v, 0) for v in vals[first:])


def step_onset(vals, dates):
    """The day a lasting step began: the split into a before and an after that leaves the least spread."""
    def sse(xs):
        m = sum(xs) / len(xs)
        return sum((x - m) ** 2 for x in xs)
    return dates[min(range(14, len(vals) - 6), key=lambda d: sse(vals[:d]) + sse(vals[d:]))]


def health(a):
    end = (dt.date.fromisoformat(a.to) if a.to else dt.date.today()) - dt.timedelta(days=1)
    start = end - dt.timedelta(days=83)
    f, t = start.isoformat(), end.isoformat()
    reads = {'revenue': chart('revenue', f, t, 'store', 'day'), 'installs': chart('installs', f, t, None, 'day'),
             'new paid subscriptions': chart('subscriptions_new', f, t, None, 'day'),
             'new trials': chart('trials_new', f, t, None, 'day'), 'refunds': chart('refund_money', f, t, None, 'day'),
             'billing issues': chart('billing_issue', f, t, None, 'day'),
             'active subscriptions': chart('subscriptions_active', f, t, None, 'day')}
    prefetch(a.adapty, [r + ['--app', a.app] for r in reads.values()])
    data = {}
    for name, r in reads.items():
        body, err = cli(a.adapty, r + ['--app', a.app])
        if err:
            FAILED.append(f'{name} by day: {err}')
            continue
        data[name] = day_series(body)
    rev = (data.get('revenue') or {}).get('total')
    if not rev or len(rev[1]) < 28:
        print('STOP: fewer than 28 days of revenue, so there is no normal level to compare with. Say the app is too '
              'new for a health check and give what the days show.')
        return
    dates, vals = rev
    print(f'# health {dates[0]} .. {dates[-1]}, by day; {dates[-1]} is the last full day read (today is not over)')
    size = next(s for s in SIZES if sum(vals[-28:]) >= s[0])
    _, sname, thr, win, gap, inst_floor, ref_floor = size
    print(f'size: {sname} (${num(sum(vals[-28:]))} in the last 28 days): a week counts as down at {thr:.0%} below '
          f'the 3 weeks before it; a slide under ${gap / 4:,.0f} a day is noise for an app this size')

    print('\n## the last 7 days against the 3 weeks before them (a week), and the last 28 against the 28 before')
    print(f'   {"":24} {"last 7 d":>10} {"usual week":>11} {"change":>7} {"":5}  {"last 28 d":>10} '
          f'{"28 before":>10} {"change":>7}')
    ch = lambda x, y: f'{(x / y - 1):+.0%}' if y else '-'
    for name in reads:
        s = (data.get(name) or {}).get('total')
        if name in LEVELS or not s or len(s[1]) < 56:
            continue
        v = s[1]
        w, usual = sum(v[-7:]), sum(v[-28:-7]) / 3
        m, before = sum(v[-28:]), sum(v[-56:-28])
        flag = 'DOWN' if usual and w / usual < 1 - thr and name not in UP_IS_BAD else (
            'UP' if name in UP_IS_BAD and usual and w / usual > 1 + thr else '')
        print(f'   {name:24} {num(w):>10} {num(usual):>11} {ch(w, usual):>7} {flag:5}  {num(m):>10} '
              f'{num(before):>10} {ch(m, before):>7}')
    act = (data.get('active subscriptions') or {}).get('total')
    if act and len(act[1]) >= 57:
        v = act[1]
        flag = 'DOWN' if v[-29] >= BASE_FLOOR and v[-1] / v[-29] < 1 - thr / 2 else ''
        print(f'   {"active subscriptions":24} {num(v[-1]):>10} {num(v[-8]):>11} {ch(v[-1], v[-8]):>7} {"":5}  '
              f'{num(v[-1]):>10} {num(v[-29]):>10} {ch(v[-1], v[-29]):>7} {flag}')
        print('   (a level, not a sum: the count on the last day against 7 and 28 days before it; DOWN is judged '
              'over the 28 days)')
    ti, ii = (data.get('new trials') or {}).get('total'), (data.get('installs') or {}).get('total')
    if ti and ii and len(ti[1]) >= 56 and len(ii[1]) >= 56:
        tv, iv = ti[1], ii[1]
        r = lambda a, b: 1000 * sum(tv[a:b]) / max(sum(iv[a:b]), 1)
        w, usual, m, before = r(-7, None), r(-28, -7), r(-28, None), r(-56, -28)
        ch = lambda x, y: f'{(x / y - 1):+.0%}' if y else '-'
        flag = 'DOWN' if usual and w / usual < 1 - thr / 2 else ''   # a rate moves less than a count
        print(f'   {"trials per 1,000 installs":24} {w:>10.1f} {usual:>11.1f} {ch(w, usual):>7} {flag:5}  {m:>10.1f} '
              f'{before:>10.1f} {ch(m, before):>7}')
        print('   (the rate: unmarked, a fall in installs is traffic; DOWN, the people who came also start fewer trials, '
              'so it is not traffic alone)')
    for k, (_, sv) in sorted((data.get('revenue') or {}).items(), key=lambda kv: -sum(kv[1][1][-28:])):
        if k == 'total' or len(sv) < 56:
            continue
        w, usual = sum(sv[-7:]), sum(sv[-28:-7]) / 3
        m, before = sum(sv[-28:]), sum(sv[-56:-28])
        print(f'   revenue, {str(k):15} {num(w):>10} {num(usual):>11} {(w / usual - 1 if usual else 0):+7.0%} {"":5}  '
              f'{num(m):>10} {num(before):>10} {(m / before - 1 if before else 0):+7.0%}')

    found = []
    # 1. the last day against its normal level and its weekday
    m, lo, hi = level_band(vals[-1 - win:-1])
    wd = weekday_band(vals, len(vals) - 1, win)
    x = vals[-1]
    if x < lo and (wd is None or x < wd[1]):
        found.append((-3e9 + m - x, f'DAY DOWN: revenue on {dates[-1]} was ${num(x)}, under its usual ${num(lo)}-{num(hi)} '
                             f'({1 - x / m:.0%} below the ${num(m)} median)'))
    elif wd and x < wd[1] and (wd[0] - x) / wd[0] >= .25 and x >= lo:
        found.append((-3e9 + wd[0] - x, f'DAY DOWN: revenue on {dates[-1]} was ${num(x)}, {1 - x / wd[0]:.0%} under the '
                                 f'${num(wd[0])} this weekday usually brings'))
    if x > hi and m > 0 and (x - m) / m > .5:
        found.append((-4e9, f'SPIKE: revenue on {dates[-1]} was ${num(x)}, {x / m - 1:.0%} above its ${num(m)} median: '
                         'good news; ask what drove it before reading it as the new level'))
    # 2. the last week against the three before it, with when it started and what it has cost
    r7, p21 = sum(vals[-7:]) / 7, sum(vals[-28:-7]) / 21
    if p21 and r7 / p21 < 1 - thr:
        since, lost = drift_onset(vals, dates, thr)
        found.append(((p21 - r7) * 7, f'WEEK DOWN: revenue averaged ${num(r7)} a day over the last 7 days, against '
                                      f'${num(p21)} in the 3 weeks before ({1 - r7 / p21:.0%} below), down since '
                                      f'{since}, about ${num(lost)} under that level so far'))
    # 3. a slow slide (or climb) over 28 days
    slope, p = trend(vals[-28:])
    med28 = _median(vals[-28:])
    if p < .05 and abs(slope) > .007 and (slope > 0 or abs(slope) * med28 >= gap / 4):
        word = 'SLIDE' if slope < 0 else 'CLIMB'
        found.append((abs(slope) * med28 * 30 if slope < 0 else -4e9,
                      f'{word}: revenue moves {slope:+.1%} a day over 28 days (about ${num(abs(slope) * med28)} a day; '
                      f'{slope * 30:+.0%} over the next 30 days if it holds)'
                      + ('' if slope < 0 else ': good news, a growth trend')))
    # 4. one store down while the app as a whole holds
    for k, (_, sv) in (data.get('revenue') or {}).items():
        if k == 'total' or len(sv) < 28:
            continue
        s7, s21 = sum(sv[-7:]) / 7, sum(sv[-28:-7]) / 21
        if s21 >= 50 and s7 / s21 < 1 - thr and (not p21 or r7 / p21 >= 1 - .30):
            found.append(((s21 - s7) * 7, f'STORE DOWN: {k} revenue averaged ${num(s7)} a day over the last 7 days, '
                                          f'against ${num(s21)} before ({1 - s7 / s21:.0%} below), while the app as a '
                                          'whole held'))
    # 4b. one store down over the last 4 weeks against its own 8 weeks before, while the app as a whole held: a
    # shift older than a week is already inside check 4's 3-week base, and a store that falls alone can sit under
    # the app-wide threshold. Weekly sums cancel the weekday pattern; the store's own week-to-week spread is the noise.
    fired = {line.split(':')[1].split()[0] for _, line in found if line.startswith('STORE DOWN:')}
    t28, p28 = sum(vals[-28:]), sum(vals[-56:-28])
    for k, (sd, sv) in (data.get('revenue') or {}).items():
        if k == 'total' or str(k) in fired or len(sv) < 84:
            continue
        wk = lambda xs: [sum(xs[len(xs) - 7 * (i + 1):len(xs) - 7 * i]) for i in range(12)][::-1]
        weeks = wk(sv)
        rest = wk([t - x for t, x in zip(vals, sv)])   # the other stores: a store that falls alone, not with the app
        base, last = weeks[:8], weeks[8:]
        mb = _median(base)
        spread = max(MAD_K * _mad(base), .02 * mb)
        ml = sum(last) / 4
        drop, rb = 1 - ml / mb if mb else 0, _median(rest[:8])
        if (mb >= 350 and drop >= .10 and mb - ml >= 3 * spread / 2
                and sum(w < mb - spread for w in last) >= 3 and (mb - ml) / 7 >= gap / 8
                and rb > 0 and sum(rest[8:]) / 4 / rb >= 1 - drop / 2
                and (not p28 or t28 / p28 >= 1 - thr)):
            found.append(((mb - ml) * 4, f'STORE DOWN 28 DAYS: {k} revenue averaged ${num(ml / 7)} a day over the last 4 weeks, '
                                         f'against ${num(mb / 7)} in the 8 weeks before ({1 - ml / mb:.0%} below), about '
                                         f'${num((mb - ml) * 4)} in 28 days, while the app as a whole held; '
                                         f'its weekly revenue, oldest first: {", ".join(num(w) for w in weeks)}'))
    # 5. a refund day far above the usual, unless refunds only follow more purchases
    ref = (data.get('refunds') or {}).get('total')
    if ref:
        rv = ref[1]
        for i in range(len(rv) - 7, len(rv)):
            prior = rv[max(0, i - win):i]
            if len(prior) < 4:
                continue
            md = _median(prior)
            line = max(md + 3 * MAD_K * _mad(prior), 3 * md)
            if rv[i] >= line and rv[i] >= ref_floor:
                share = rv[i] / max(sum(vals[max(0, i - 6):i + 1]) / 7, 1)
                usual = _median([rv[j] / max(sum(vals[max(0, j - 6):j + 1]) / 7, 1) for j in range(max(7, i - 35), i - 7)] or [0])
                if usual and share / usual < 1.2:
                    continue
                found.append((rv[i] - md, f'REFUND DAY: ${num(rv[i])} refunded on {ref[0][i]}, against a usual '
                                          f'${num(md)} a day' + (f'; {share / usual:.1f}x the usual share of revenue'
                                                                 if usual else '')))
    # 6. fewer new buyers: first payments and trials, the money of the weeks to come
    for name in ('new paid subscriptions', 'new trials'):
        s = (data.get(name) or {}).get('total')
        if not s or len(s[1]) < 56:
            continue
        n7, n21 = sum(s[1][-7:]) / 7, sum(s[1][-28:-7]) / 21
        t28, p28 = sum(s[1][-28:]) / 28, sum(s[1][-56:-28]) / 28
        if n21 and n7 / n21 < 1 - thr:
            since, _ = drift_onset(s[1], s[0], thr)
            found.append((-1e9, f'{name.upper()} DOWN: '
                          f'{num(n7)} a day over the last 7 days against {num(n21)} before ({1 - n7 / n21:.0%} below), '
                          f'down since {since}. Revenue follows as these buyers would have paid'))
        # 6b. a step older than a week sits inside both of 6's windows: the last 28 days against the 28 before
        elif p28 and t28 / p28 < 1 - thr:
            found.append((-1e9, f'{name.upper()} DOWN 28 DAYS: {num(t28)} a day over the last 28 days against '
                                f'{num(p28)} in the 28 before ({1 - t28 / p28:.0%} below), a step down around '
                                f'{step_onset(s[1], s[0])} that has held since. Revenue follows as these buyers '
                                'would have paid and renewed'))
    # 7. installs: a leading sign, not money lost yet
    ins = (data.get('installs') or {}).get('total')
    if ins and len(ins[1]) >= 28:
        iv = ins[1]
        im, ilo, _ = level_band(iv[-1 - win:-1])
        same = [iv[j] for j in range(len(iv) - 8, -1, -7)][:4]
        ref_i = _median(same) if len(same) >= 3 and min(same) > 0 and max(same) / min(same) <= 3 else im
        i7, ip21 = sum(iv[-7:]) / 7, sum(iv[-28:-7]) / 21
        if ref_i >= inst_floor and (iv[-1] < ilo or (ref_i - iv[-1]) / ref_i >= .5) and (ref_i - iv[-1]) / ref_i >= .35:
            found.append((-2e9, f'INSTALLS DOWN: {num(iv[-1])} installs on {ins[0][-1]} against a usual {num(ref_i)} '
                             f'({1 - iv[-1] / ref_i:.0%} below). A leading sign: revenue follows later, or not at all '
                             'if it was a campaign or a feature ending'))
        elif ip21 and i7 / ip21 < 1 - max(thr, .35):
            since, _ = drift_onset(iv, ins[0], max(thr, .35))
            found.append((-2e9, f'INSTALLS DOWN: {num(i7)} a day over the last 7 days against {num(ip21)} before '
                             f'({1 - i7 / ip21:.0%} below), down since {since}. A leading sign, not money lost yet'))
    # 8. the subscriber base shrinking: more subscriptions ended than started over 28 days. A level moves less
    # than a week's count, so half the threshold; under BASE_FLOOR a few endings move it
    if act and len(act[1]) >= 29:
        now, then = act[1][-1], act[1][-29]
        if then >= BASE_FLOOR and now / then < 1 - thr / 2:
            found.append((-1e9, f'SUBSCRIBERS DOWN: {num(now)} active subscriptions on {act[0][-1]} against '
                                f'{num(then)} on {act[0][-29]} ({1 - now / then:.0%} fewer). More ended than started: '
                                'renewal revenue falls as the missing ones come due'))
    # 9. renewals failing payment: a store or payment problem, before it shows as lost revenue
    bi = (data.get('billing issues') or {}).get('total')
    if bi and len(bi[1]) >= 28:
        b7, b21 = sum(bi[1][-7:]), sum(bi[1][-28:-7]) / 3
        if b21 and b7 / b21 > 1 + thr and b7 - b21 >= BILLING_FLOOR:
            found.append((-1e9, f'BILLING ISSUES UP: {num(b7)} subscriptions hit a billing issue (a failed renewal payment) over the last 7 days against a '
                                f'usual {num(b21)} a week ({b7 / b21 - 1:.0%} more): a store outage or a payment '
                                'problem. A grace period and the store\'s payment retries win part of them back'))
    print('\n## signals, in this order: money lost over days (costliest first), fewer new buyers, '
          'fewer active subscriptions or more billing issues, fewer installs, '
          'a single day, good news')
    for _, line in sorted(found, key=lambda x: -x[0]):
        print('   ' + line)
    if not found:
        print('   NONE: revenue, refunds and installs sit in their usual range for this app. Say the week is normal, '
              'with the table above.')


def run():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--app', required=True)
    ap.add_argument('--adapty', default='adapty', help='the resolved $ADAPTY command string')
    ap.add_argument('--to', help='YYYY-MM-DD; the days read end the day before it (default: today)')
    a = ap.parse_args()
    if not a.adapty.strip():
        print('STOP: --adapty is empty, so no read was made: $ADAPTY was not set in the shell that ran this. '
              'Resolve $ADAPTY in the same command as this one, as "The CLI" says, or pass the command itself: '
              '--adapty "npx --yes adapty@latest".')
        return 2
    if not has_analytics(a.adapty):
        print(f'STOP: `{a.adapty}` has no analytics commands, so no read was made. It is an adapty CLI older '
              'than the analytics topic, or not the one npm just updated (another install comes first on '
              'PATH). Resolve $ADAPTY again as "The CLI" says; if `adapty analytics catalog --help` still '
              'fails, use `npx --yes adapty@latest`. Then rerun this command with --adapty "$ADAPTY".')
        return 2
    health(a)
    if FAILED:
        print('\n## could not read: say so in the reply, and what it leaves open')
        for x in FAILED:
            print('   ' + x)
    return 0


if __name__ == '__main__':
    sys.exit(run())
