#!/usr/bin/env python3
"""Run growth-advisor's reads and print them as month tables.

    python3 <skill>/references/reads.py audit --app <APP_ID> --adapty "$ADAPTY" [--months 6]
    python3 <skill>/references/reads.py placement --app <APP_ID> --adapty "$ADAPTY" --placement <PLACEMENT_ID> [--placement <ID> ...] [--months 12]
    python3 <skill>/references/reads.py backlog --app <APP_ID> --adapty "$ADAPTY" --placement <PLACEMENT_ID> [--placement <ID> ...] [--drafts <drafts.json>]
    python3 <skill>/references/reads.py check-reply <<'DRAFT'   # the draft on stdin, or --file <DRAFT>

`check-reply` reads no data: it flags the sentences of a draft reply that claim "every" group, a cause
from timing, or less money without the first-payment / renewal split.

`backlog` lists the hypotheses saved on the placements given, then what is due on them (a result to ask for, a
test to read, a change put live without a test, a hypothesis whose flow is gone). With --drafts, a file of create
bodies, it first checks each draft against what the server accepts and gives it an id, then says what the backlog
already holds of each: new, tested, testing, in the backlog, live or dismissed.

`audit` runs "The audit reads" in diagnosis.md over the last full months, and lists the app's paywall
and flow A/B tests. When the month still running holds more installs or revenue than that whole window (a new
app), it ends with the main reads again over this month so far, unmarked, as counts. `placement` reads each placement given: its audiences by name, the A/B tests that
ran on it, every paywall or flow that sold on it, the weekly purchase count a Time line needs, and, when
one paywall replaced another, the before/after comparison.

Reads run side by side inside the CLI's limits: each analytics route takes 25 calls per 10 seconds per app,
so calls to one route start at least PACE apart, and a throttled call waits the time the server names and
runs again. Run one reads.py at a time and nothing else against the app meanwhile: two at once share
the same limit and throttle each other.

Every table prints every group, sorted by the last full month, and says how many groups had a
value in it. The last full month is marked with `*`. Conversions print the rate in percent and the
number at the first step. A read that fails is printed as FAILED and listed again at the end: say
in the reply what could not be read. Every call is a read; nothing here writes.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import json
import math
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time

FAILED = []
NOTED = []
NO_DATA = '00000000-0000-0000-0000-000000000000'
FEW = 20   # paid users behind a rate below which the rate is noise
VIEW_EDGE = 100.7   # paywall views are an estimate: a view rate can show up to this much and still be valid
VIEW_NOTE = f'   a paywall view rate up to {VIEW_EDGE}% is valid: paywall views are an estimate. Read it as 100%.'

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


# reads newer than analytics
LATER = (('ab-tests', 'list'), ('flows', 'metrics', 'list'), ('paywalls', 'metrics', 'list'),
         ('placements', 'metrics', 'get'))


def list_args(app, topic, page=1, extra=()):
    return [topic, 'list', '--app', app, '--page-size', '100', '--page', str(page)] + list(extra)


def every_page(adapty, app, topic, extra=()):
    """Every row of a list: page 1 says how many pages there are, and the rest are read side by side."""
    body, err = cli(adapty, list_args(app, topic, 1, extra))
    if err:
        FAILED.append(f'{topic} list: {err}')
        return []
    rows = body.get('data') or []
    pages = ((body.get('meta') or {}).get('pagination') or {}).get('pages') or 1
    prefetch(adapty, [list_args(app, topic, p, extra) for p in range(2, pages + 1)])
    for p in range(2, pages + 1):
        body, err = cli(adapty, list_args(app, topic, p, extra))
        if err:
            FAILED.append(f'{topic} list, page {p}: {err}')
            return rows
        rows += body.get('data') or []
    return rows


def window(months, to=None):
    today = dt.date.fromisoformat(to) if to else dt.date.today()
    last = today.replace(day=1) - dt.timedelta(days=1)          # end of the last full month
    first = last.replace(day=1)
    for _ in range(months - 1):
        first = (first - dt.timedelta(days=1)).replace(day=1)
    return first.isoformat(), last.isoformat()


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


def last_value(s):
    v = s.get('values') or []
    return (v[-1].get('value') or 0) if v else 0


def above_100(cmd, v):
    """A rate that is not a valid reading: above 100%, or for a paywall view rate above VIEW_EDGE."""
    return (v or 0) > (VIEW_EDGE if re.search(r'--conversion view-(trial|paid)\b', cmd or '') else 100)


def moves(cmd):
    """A trial → paid or renewal read: its periods move until their trials or periods have ended."""
    return bool(re.search(r'--conversion (trial-paid|paid-2period|\dperiod-\dperiod)\b', cmd or ''))


def unfinished(p):
    """The rows of a conversion point whose first step is not finished yet (trials or periods still running)."""
    return p.get('value_from_unfinished') or 0


def converted(p):
    """The paid count that a conversion's `value` is made of: `value_to_finished`, the first steps that have ended
    and converted. An older answer has no such field and its `value` is `value_to` of `value_from`."""
    fin = p.get('value_to_finished')
    return p.get('value_to') if fin is None else fin


def cell(p, older=False):
    """A conversion point as `rate% converted/from`, so the counts give the rate. `older`: a trial → paid or renewal
    read, whose point with no `value_to_finished` is an older answer: the cell ends in `^`."""
    mark = '^' if older and p.get('value_to_finished') is None else ''
    return f"{num(p.get('value'))}% {num(converted(p))}/{num(p.get('value_from'))}{mark}"


def finished_rate(pts):
    """(rate, paid, base) over the points with no unfinished rows: their rates no longer move, so only they are
    graded or compared. (None, 0, 0) when no point is finished."""
    done = [p for p in pts if p.get('value_from') and not unfinished(p)]
    base = sum(p['value_from'] for p in done)
    paid = sum(converted(p) or 0 for p in done)
    return (100 * paid / base if base else None), paid, base


def annual_cohorts(t):
    """The 12 monthly cohorts 13 to 24 months before the month after `t`: every annual first period in them has
    ended, so their first renewal no longer moves. In a newer cohort no annual first period has ended."""
    td = dt.date.fromisoformat(t)
    return window(12, (dt.date(td.year - 1, td.month, 28) + dt.timedelta(days=4)).isoformat())


def is_annual(plan):
    return str(plan or '').lower() == 'annual'


def window_rate(data):
    """finished_rate() of the total of a conversion answer read by period."""
    segs = (data or {}).get('segments') or []
    tot = next((s for s in segs if s.get('is_total')), segs[0] if len(segs) == 1 else None)
    return finished_rate((tot or {}).get('values') or [])


def show(title, cmd, body, err, names=None, conv=False, top=None, cols=None, star=True):
    """Print one read. Returns its segments (empty on failure).

    `top` prints the largest groups and sums the rest into one line, so a total over every group
    stays visible; `cols` keeps the first periods of a non-date axis (retention, LTV). `star=False` leaves
    the last period unmarked: a month still running is never the last full one."""
    print(f'\n## {title}\n   adapty {cmd}')
    if err:
        print(f'   FAILED: {err}')
        FAILED.append(f'{title}: {err}')
        return []
    segs = segments(body)
    whole = ((body or {}).get('data') or {}).get('value')
    if not segs:
        print(f'   no groups and no periods: {num(whole)} for the whole window' if whole else '   (no data)')
        return []
    if not any(s.get('values') for s in segs):
        # one number per group and no periods: the window's numbers, never "no data"
        over = []
        for s in segs:
            name = (names or {}).get(s.get('key')) or s.get('title') or s.get('key') or '?'
            if conv and above_100(cmd, s.get('value')):
                over.append(str(name))
                name = '! ' + str(name)
            print(f"   {str(name)[:37]:37} {num(s.get('value')):>9}  for the whole window")
        if conv and any(100 < (s.get('value') or 0) and not above_100(cmd, s.get('value')) for s in segs):
            print(VIEW_NOTE)
        if conv and moves(cmd):
            print('   these window rates take in periods not finished yet: never grade them; grade only the finished '
                  'periods of a read by month.')
        over_100(over)
        return segs
    if conv and 'view-paid' in cmd and not NOTED:
        NOTED.append(1)
        print('   view-paid: rate % paid/paywall views. Its paid users include renewals of people already subscribed and\n'
              '   one-time purchases, so they are not new buyers: count those with new subscriptions.')
    xs = [label(p.get('x')) for p in segs[0].get('values') or []]
    dated = bool(xs) and all(len(x) == 10 and x[4] == '-' for x in xs)
    end = re.search(r'--date-to (\d{4}-\d\d-\d\d)', cmd)
    if dated and end:
        clip(body, end.group(1))
        xs = [x for x in xs if x <= end.group(1)]
    if dated and all(x.endswith('-01') for x in xs):
        xs = [x[:7] for x in xs]
    n = len(xs) if dated or not cols else min(cols, len(xs))
    xs = xs[:n]
    w = 17 if conv else 9
    head = [f'{x:>{w}}' for x in xs]
    if dated and head and star:
        head[-1] = f'{xs[-1] + "*":>{w}}'
    print('   ' + ' ' * 38 + '  '.join(head))
    total = [s for s in segs if s.get('is_total')]
    def lv(s):
        return last_value({'values': (s.get('values') or [])[:n]})
    rest = sorted((s for s in segs if not s.get('is_total')), key=lambda s: (-lv(s), -(s.get('value') or 0)))
    shown = rest if not top or len(rest) <= top + 1 else rest[:top]
    few_rows, over, running, edge, done, older = 0, [], [], False, [], False
    for s in total + shown:
        name = (names or {}).get(s.get('key')) or s.get('title') or s.get('key') or '?'
        if conv:
            pts = (s.get('values') or [])[:n]
            late = [f'{x} ({num(unfinished(p))} still running)' for x, p in zip(xs, pts) if unfinished(p)]
            if late:
                running.append(f"{name} {', '.join(late)}")
            v, paid, base = finished_rate(pts)
            done.append(f'{name} {num(v)}% {num(paid)}/{num(base)}' if base else f'{name} none finished yet')
            edge = edge or any(100 < (p.get('value') or 0) and not above_100(cmd, p.get('value')) for p in pts)
            if any(above_100(cmd, p.get('value')) for p in pts):
                over.append(str(name))
                name = '! ' + str(name)
            elif pts and max((converted(p) or 0) for p in pts) < FEW:
                name, few_rows = '~ ' + str(name), few_rows + 1
            cells = [cell(p, moves(cmd)) for p in pts]
            older = older or any(c.endswith('^') for c in cells)
        else:
            cells = [num(p.get('value')) for p in (s.get('values') or [])[:n]]
        print(f'   {str(name)[:37]:37} ' + '  '.join(f'{c:>{w}}' for c in cells))
    if len(shown) < len(rest) and not conv:
        others = rest[len(shown):]
        sums = [sum((s.get('values') or [{}] * n)[i].get('value') or 0 for s in others) for i in range(n)]
        print(f'   {"+ " + str(len(others)) + " more groups, summed":38}' + '  '.join(f'{num(c):>{w}}' for c in sums))
    if rest:
        live = sum(1 for s in rest if lv(s))
        print(f'   groups: {len(rest)}, with a value in {xs[-1] if xs else "the last period"}: {live}')
    if conv:
        print('   cells: rate % paid/first step' + (' (trial → paid and renewals: of the first steps that have ended)'
                                                     if moves(cmd) else '') + '.'
              + (' ^ = an older answer with no value_to_finished: the cell is value_to/value_from.' if older else '')
              + (f' ~ = under {FEW} paid in every period: those rates are noise.'
                 ' Give the counts, and do not compare, rank, date or explain a change from them.' if few_rows else ''))
    if running:
        print(f"   not finished yet: {'; '.join(running)}. Those rates move until the rows finish: never grade them "
              'or date a fall from them.')
    if conv and moves(cmd) and done:
        print(f"   the window over the finished periods only, the rate to grade: {'; '.join(done)}")
    if edge:
        print(VIEW_NOTE)
    over_100(over)
    if conv and dated and total and not any(above_100(cmd, p.get('value')) for p in (total[0].get('values') or [])[:n]):
        onset(total[0], xs)   # a rate above 100% dates nothing
    return segs


def over_100(over):
    if over:
        print(f'   ! = a rate above 100%, or a paywall view rate above {VIEW_EDGE}% ({", ".join(over)}): a conversion counts the share of the first step that '
              'reached the second, so that is not a valid reading. Leave those rows out of every grade, say in the '
              'reply that the number could not be read, and put it in the feedback note as a likely Adapty bug.')


def onset(seg, xs):
    """Name the peak and the first period after it 15% or more below it, so a fall is dated from the data. Only
    periods with no unfinished rows count: a period still running is lower until its rows finish."""
    v = [(p.get('value') if p.get('value_from') and not unfinished(p) else None)
         for p in (seg.get('values') or [])][:len(xs)]
    idx = [i for i, x in enumerate(v) if x is not None and i > 0]   # the first period starts mid-history
    if len(idx) < 4:
        return
    paid = [(converted(p) or 0) for p in (seg.get('values') or [])][:len(xs)]
    if sorted(paid[i] for i in idx)[len(idx) // 2] < FEW:
        print(f'   onset: none to name: under {FEW} paid in most periods, so the rate moves by chance.')
        return
    peak = max(idx, key=lambda i: v[i])
    below = next((i for i in idx if i > peak and v[i] < 0.85 * v[peak]), None)
    if below is None:
        print(f'   onset: peak {xs[peak]} {num(v[peak])}%; nothing after it is 15% or more below it')
        return
    print(f'   onset: peak {xs[peak]} {num(v[peak])}%; 15% or more below it since {xs[below]} ({num(v[below])}%), '
          f'now {num(v[idx[-1]])}%.' + (' The peak is the start of this window: the fall may have begun earlier, '
          'read further back before dating it.' if peak == idx[0] else ''))


def signed(v):
    return ('+' if v >= 0 else '-') + num(abs(v))


def moved(segs, what):
    """Name every group that moved a tenth of the total in the last full month, and every one that started
    or stopped: a total that held can be one group replacing another."""
    total = next((s for s in segs if s.get('is_total')), None)
    tv = [p.get('value') or 0 for p in (total or {}).get('values') or []]
    if len(tv) < 2 or not tv[-2]:
        return
    xs = [label(p.get('x'))[:7] for p in total['values']]
    big = []
    for s in segs:
        v = [p.get('value') or 0 for p in s.get('values') or []]
        if s.get('is_total') or len(v) != len(tv) or abs(v[-1] - v[-2]) < 0.1 * tv[-2]:
            continue
        big.append((v[-1] - v[-2], s.get('title') or s.get('key'), v[-2], v[-1]))
    # only groups that were a twentieth of the total in some month: a tiny channel stopping is noise
    large = [s for s in segs if not s.get('is_total') and any(
        (p.get('value') or 0) >= 0.05 * t for p, t in zip(s.get('values') or [], tv) if t)]
    events = started_stopped(large, xs)
    if not big and not events:
        return
    if big:
        print(f'   moved in {xs[-1]} vs {xs[-2]}: total {signed(tv[-1] - tv[-2])} ({num(tv[-2])} -> {num(tv[-1])}); '
              + '; '.join(f'{n} {signed(d)} ({num(b)} -> {num(c)})' for d, n, b, c in sorted(big, key=lambda x: x[0])))
    if events:
        print('   started or stopped in the window: ' + '; '.join(f'{x} ({m})' for m, x in events))
    print(f'   Name every {what} above in the reply, with its month, before calling traffic flat or steady.')


def fell_and_stayed(v):
    """The first index from which every later value is under 75% of the median before it, or None.
    v[0] is skipped: a read starting mid-history inflates its first period. The window's first months must
    sit at that level too, so the end of a spike is not read as a break, and at least two months come after
    the fall, so one low month is not read as one that stayed down."""
    for k in range(3, len(v) - 1):
        before = sorted(x for x in v[1:k] if x is not None)
        after = [x for x in v[k:] if x is not None]
        if len(before) < 2 or not after:
            continue
        base = before[len(before) // 2]
        start = [x for x in v[1:3] if x is not None]
        if max(after) < 0.75 * base and start and min(start) >= 0.75 * base:
            return k, base
    return None


def split_money(segs):
    """First payments against renewals, month by month, and which side carries a change: the first fact of any
    answer about less money."""
    total = next((s for s in segs if s.get('is_total')), None)
    first = next((s for s in segs if (s.get('title') or '').lower() == 'activation'), None)
    if not total or not first:
        return
    xs = [label(p.get('x'))[:7] for p in total.get('values') or []]
    tv = [p.get('value') or 0 for p in total.get('values') or []]
    fv = [p.get('value') or 0 for p in first.get('values') or []]
    if len(tv) != len(fv) or len(tv) < 2:
        return
    rv = [x - y for x, y in zip(tv, fv)]
    print('   first payments vs renewals: ' + '  '.join(f'{m} {num(a)} / {num(b)}' for m, a, b in zip(xs, fv, rv)))

    def side(i0, i1, j0, j1, what):
        dt, df = sum(tv[j0:j1]) - sum(tv[i0:i1]), sum(fv[j0:j1]) - sum(fv[i0:i1])
        dr = dt - df
        if dt >= 0:
            print(f'   {what}: revenue did not fall ({signed(dt)})')
            return
        lead, part = ('first payments', df) if df < dr else ('renewals', dr)
        print(f'   {what}: revenue {signed(dt)}: first payments {signed(df)}, renewals {signed(dr)}; '
              f'{lead} carry {part / dt:.0%} of the fall')
    n = len(tv)
    side(n - 2, n - 1, n - 1, n, f'{xs[-1]} against {xs[-2]}')
    if n >= 4:
        side(n - 4, n - 2, n - 2, n, f'{xs[-2]}..{xs[-1]} against {xs[-4]}..{xs[-3]}')
    print('   An answer about less money opens with this split for the user\'s period: the bold answer names the '
          'side that carries most of the fall, and its first fact gives both numbers.')


def refund_share(refunds, revenue):
    """Refunds over revenue for the same months: the share market.md, Refunds grades."""
    tot = [sum(p.get('value') or 0 for p in s.get('values') or [])
           for segs in (refunds, revenue) for s in segs if s.get('is_total')]
    if len(tot) == 2 and tot[1]:
        print(f'   refunds are {tot[0] / tot[1]:.1%} of revenue over these months; '
              'grade the share by its row in market.md, Refunds')


def refund_by_length(refunds, revenue):
    """Refunds over revenue per plan length, for the same months: which length the refunds sit on."""
    def tot(segs):
        return {s.get('title'): sum(p.get('value') or 0 for p in s.get('values') or [])
                for s in segs if not s.get('is_total')}
    ref, rev = tot(refunds), tot(revenue)
    cells = [f'{k} {ref[k] / rev[k]:.1%} of its revenue' for k in sorted(ref, key=lambda k: -ref[k])
             if ref[k] and rev.get(k)]
    if cells:
        print('   refunds by plan length: ' + ', '.join(cells) + '; a length far above the rest is the part of '
              'the refund grade to name')


def funnel_reach(body):
    """Install → first paywall view per group of a funnel answer, {title: (saw a paywall, installs)}; groups with
    no install step (web stores) are left out. Step x -2 is the install, -1 the first paywall view."""
    out = {}
    for s in segments(body):
        st = {v.get('x'): v.get('value') or 0 for v in s.get('values') or []}
        if st.get(-2) and (s.get('is_total') or s.get('title') != 'No Data'):
            out['Total' if s.get('is_total') else s.get('title')] = (st.get(-1, 0), st[-2])
    return out


def pct(part, whole):
    return f'{part / whole:.0%} {part}/{whole}' if whole else '-'


def reach(a, f, t):
    """Paywall reach: the share of installs that saw a paywall, by store over the window, and the whole app's in
    the first half of the window against the second. No market median exists for it. Not per country: a country
    whose installs rarely see a paywall already shows as low revenue per install in the top-countries block."""
    mid = window(a.months // 2 or 1, a.to)[0]
    early_to = (dt.date.fromisoformat(mid) - dt.timedelta(days=1)).isoformat()
    funnel = lambda ff, tt, gb=None: ['analytics', 'funnel', '--date-from', ff, '--date-to', tt] + \
        (['--group-by', gb] if gb else []) + ['--app', a.app]
    calls = [funnel(f, t, 'store'), funnel(f, early_to), funnel(mid, t)]
    prefetch(a.adapty, calls)
    print('\n## 10. paywall reach: installs that saw a paywall at least once (no market median: grade it against '
          'the other store and the app\'s own earlier months)')
    print('   ' + argv_text(calls[0]))
    body, err = cli(a.adapty, calls[0])
    if err:
        FAILED.append(f'paywall reach by store: {err}')
        print(f'   failed: {err}')
        return
    rows = funnel_reach(body)
    if not rows.get('Total'):
        print('   (no data)')
        return
    print('   ' + ', '.join(f'{k} {pct(*v)}' for k, v in rows.items()))
    halves = []
    for (ff, tt), c in zip(((f, early_to), (mid, t)), calls[1:]):
        b, e = cli(a.adapty, c)
        r = funnel_reach(b).get('Total') if not e else None
        halves.append(f'{ff[:7]}..{tt[:7]} {pct(*r)}' if r else f'{ff[:7]}..{tt[:7]} -')
    print('   the whole app, earlier against later: ' + ' -> '.join(halves))
    return rows


def argv_text(args):
    return 'adapty ' + ' '.join(x for x in args if x not in ('--app',) and not re.fullmatch(r'[0-9a-f-]{36}', x))


def same_windows(segs):
    """Installs per store for the same two comparisons split_money prints, so traffic and money in one reply
    always compare the same months."""
    total = next((s for s in segs if s.get('is_total')), None)
    if not total:
        return
    xs = [label(p.get('x'))[:7] for p in total.get('values') or []]
    rows = [('total', total)] + [(s.get('title') or s.get('key'), s) for s in segs
                                  if not s.get('is_total') and sum(p.get('value') or 0 for p in s.get('values') or [])]
    n = len(xs)

    def line(i0, i1, j0, j1, what):
        parts = []
        tv = [p.get('value') or 0 for p in total.get('values') or []]
        for name, s in rows:
            v = [p.get('value') or 0 for p in s.get('values') or []]
            a, b = sum(v[i0:i1]), sum(v[j0:j1])
            if a and a >= 0.01 * sum(tv[i0:i1]):
                parts.append(f'{name} {num(a)} -> {num(b)} ({b / a - 1:+.0%})')
        print(f'   installs, {what}: ' + '; '.join(parts))
    if n >= 2:
        line(n - 2, n - 1, n - 1, n, f'{xs[-1]} against {xs[-2]}')
    if n >= 4:
        line(n - 4, n - 2, n - 2, n, f'{xs[-2]}..{xs[-1]} against {xs[-4]}..{xs[-3]}')
    print('   These are the same comparisons as the money split above. Say "traffic held" or "fell" only in the '
          'comparison the reply uses for money, and name the store that moved.')


def country_value(a, title):
    """The filter value `analytics values` lists for a country title, or None."""
    body, err = cli(a.adapty, ['analytics', 'values', '--dimension', 'country', '--app', a.app])
    rows = (body or {}).get('data') or []
    return next((r.get('value') for r in rows if r.get('label') == title), None) if not err else None


def store_value(a, key, title):
    """The `--filter store=` value of a store group, from `analytics values` by its title (a group's key is not
    a filter value), or None when the store is not listed there."""
    body, err = cli(a.adapty, ['analytics', 'values', '--dimension', 'store', '--app', a.app])
    rows = [r for r in (body or {}).get('data') or [] if r.get('value')] if not err else []
    return next((r['value'] for r in rows if r.get('label') == title),
                next((r['value'] for r in rows if r['value'] == key), None))


STORES = {'app_store': 'ios', 'app store': 'ios', 'play_store': 'android', 'play store': 'android',
          'google play': 'android'}
PLATFORM = {'ios': 'iOS', 'android': 'Android'}
NAMED = (('ios', re.compile(r'(?<![a-z])(ios|iphone|ipad|apple|app ?store)(?![a-z])')),
         ('android', re.compile(r'(?<![a-z])(android|google|google ?play|play ?store)(?![a-z])')))


def platform_named(text):
    """The one platform a name names in whole words ("ios", "iPhone", "Android", "Google Play"), or None when it
    names none or both. "Display" or "scenarios" name no platform."""
    found = {p for p, rx in NAMED if rx.search(str(text or '').lower())}
    return found.pop() if len(found) == 1 else None


def other_platform(name, store):
    """The platform a paywall, flow or arm name names when it sold in the other platform's store, else None.
    The store is the one the sales were read in (its key or title), never a guess from the name."""
    named, sold = platform_named(name), STORES.get(str(store or '').lower())
    return named if named and sold and named != sold else None


def rate(rev, views):
    return sum(rev) / sum(views) if sum(views) else None


def weakest(a, names, placements, top_country):
    """Rank weak points by first-payment revenue per paywall view, which a price change that paid off does not
    lower: each of the top placements per store, inside the country with the most revenue, against the other
    store there and against its own best three months. The gap times the views is the money at stake."""
    f, t = window(12, a.to)
    cv = country_value(a, top_country) if top_country else None
    scope = [f'country={cv}'] if cv else []
    where = top_country if cv else 'all countries'
    top = sorted((s for s in placements if not s.get('is_total') and s.get('key') not in (None, NO_DATA)),
                 key=lambda s: -last_value(s))[:3]
    print(f'\n## weakest points: first-payment revenue per paywall view, {where}, the last 3 full months')
    lines, titles = [], {}

    def reads(p):
        flt = [f"placement_id={p['key']}"] + scope
        return (chart('revenue', f, t, 'store', filters=flt + ['renewal_period=1']) + ['--app', a.app],
                conversion('view-paid', f, t, filters=flt) + ['--group-by', 'store', '--app', a.app])
    prefetch(a.adapty, [x for p in top for x in reads(p)])
    for p in top:
        rargs, vargs = reads(p)
        rb, re_ = cli(a.adapty, rargs)
        vb, ve = cli(a.adapty, vargs)
        if re_ or ve:
            FAILED.append(f"weakest points on {names.get(p['key'], p['key'])}: {re_ or ve}")
            continue
        rev = {s.get('key'): [x.get('value') or 0 for x in s.get('values') or []] for s in segments(rb) if not s.get('is_total')}
        stores = {}
        for s in segments(vb):
            pts = s.get('values') or []
            r = rev.get(s.get('key'))
            if s.get('is_total') or not r or len(r) != len(pts):
                continue
            views = [x.get('value_from') or 0 for x in pts]
            paid = [x.get('value_to') or 0 for x in pts]
            if sum(views[-3:]) < 9000 or sum(paid[-3:]) < 3 * FEW:
                continue
            xs = [label(x.get('x'))[:7] for x in pts]
            now = rate(r[-3:], views[-3:])
            # own best: any three months in a row after the first, ending before the last three
            best = max(((rate(r[i:i + 3], views[i:i + 3]) or 0, xs[i], xs[i + 2]) for i in range(1, len(pts) - 5)),
                       default=(0, None, None))
            stores[s.get('key')] = (s.get('title') or s.get('key'), now, sum(views[-3:]) / 3, best)
            titles[s.get('key')] = s.get('title')
        pname = names.get(p['key']) or p.get('title') or p['key']
        for key, (sname, now, vmonth, best) in stores.items():
            if now is None:
                continue
            if best[0] and now < 0.85 * best[0]:
                lines.append(((best[0] - now) * vmonth, pname, p['key'], key, sname,
                              f'${now:.3f} a view now against ${best[0]:.3f} in its own {best[1]}..{best[2]}', None))
            for okey, (oname, onow, _, _) in stores.items():
                if okey != key and onow and now < 0.85 * onow:
                    lines.append(((onow - now) * vmonth, pname, p['key'], key, sname,
                                  f'${now:.3f} a view against ${onow:.3f} on {oname}, same placement and country', okey))
    if not lines:
        print('   none: no top placement has a store well below its other store or its own best months')
        return
    lines.sort(key=lambda x: -x[0])
    for i, (gap, pname, _, _, sname, why, ref) in enumerate(lines[:3], 1):
        # the country goes in every line, so a reply that quotes the numbers carries it with them
        print(f'   WEAKEST {i}: {pname}, {sname}, {where}: {why}: about ${gap:,.0f} a month at stake'
              + (' at most: part of a gap between stores is who uses each store' if ref else ''))
    print(f'   These numbers are for {where} only: name {where} wherever the reply quotes them.')
    gap, pname, pkey, key, sname, why, ref = lines[0]
    form = ''
    if ref:
        ff, tt = window(1, a.to)

        def top_paywalls(store, title):
            sv = store_value(a, store, title)
            if sv is None:
                return []
            body, err = cli(a.adapty, chart('subscriptions_new', ff, tt, 'paywall_id',
                                            filters=[f'placement_id={pkey}', f'store={sv}'] + scope) + ['--app', a.app])
            sold = sorted((s for s in segments(body) if not s.get('is_total') and s.get('value')), key=lambda s: -s['value'])
            total = sum(s['value'] for s in sold)
            return [(s.get('key'), names.get(s.get('key')) or s.get('title'), s['value'] / total) for s in sold]
        theirs, ours = top_paywalls(ref, titles.get(ref)), top_paywalls(key, titles.get(key))
        if theirs:
            best_key, best_name, _ = theirs[0]
            here = next(((n, sh) for k, n, sh in ours if k == best_key), None)
            now = '; '.join(f'"{n}" {sh:.0%}' for _, n, sh in ours[:3])
            # a paywall that already sells on the weak side is not a new test: the gap is somewhere else
            if here and here[1] >= 0.2:
                form = (f' The other store\'s top paywall, "{best_name}", already brings {here[1]:.0%} of new '
                        f'subscriptions on {pname}, {sname}, {where}: the gap is not which paywall is shown, so do not '
                        f'suggest showing it there. Sold there last month: {now}.')
            else:
                form = (f' The no-screenshot form: on {pname}, {sname}, {where}, test "{best_name}", the paywall that sells '
                        f'most on the other store, against what sells there now ({now or "nothing read"}).')
    if form:
        print('  ' + form)


def breaks_read(a):
    t = dt.date.fromisoformat(a.to) if a.to else dt.date.today()
    end = t - dt.timedelta(days=t.weekday() + 1)              # the last Sunday: weeks run Monday to Sunday
    start = end - dt.timedelta(days=13 * 7 - 1)
    return start, end, conversion('view-trial', start.isoformat(), end.isoformat(), gran='week') + ['--group-by', 'store']


def short_breaks(a, names):
    """Per store, week by week over the last 13 full weeks: any week where paywall view -> trial fell under half
    the store's median. A break that short never shows at month grain, and it decides whether "the paywall is not
    broken" is true."""
    start, end, args = breaks_read(a)
    print(f'\n## one-week breaks, by store, weeks {start.isoformat()}..{end.isoformat()}')
    body, err = cli(a.adapty, args + ['--app', a.app])
    if err:
        print(f'   FAILED: adapty {" ".join(args)}: {err}')
        FAILED.append(f'view-trial by week and store: {err}')
        return
    found = []
    for s in segments(body):
        pts = [p for p in s.get('values') or [] if p.get('value_from')]
        if s.get('is_total') or len(pts) < 6 or sorted(p.get('value_to') or 0 for p in pts)[len(pts) // 2] < FEW:
            continue
        rates = sorted(p.get('value') or 0 for p in pts)
        med = rates[len(rates) // 2]
        name = names.get(s.get('key')) or s.get('title') or s.get('key')
        for p in pts:
            if (p.get('value') or 0) < 0.5 * med:
                found.append((store_value(a, s.get('key'), s.get('title')), label(p.get('x'))))
                print(f'   BREAKAGE {name}, week of {label(p.get("x"))}: paywall view -> trial (not install -> trial) '
                      f'{num(p.get("value"))}% on {num(p.get("value_from"))} views, against a {num(med)}% weekly median')
    if not found:
        print('   none: no store had a week under half its median')
        return
    # whether the money came back too: first payments per week in that store, same weeks
    def money(sv):
        return chart('revenue', start.isoformat(), end.isoformat(), gran='week',
                     filters=[f'store={sv}', 'renewal_period=1']) + ['--app', a.app]
    prefetch(a.adapty, [money(sv) for sv, _ in found if sv is not None])
    for sv, week in found:
        if sv is None:
            continue
        rb, re_ = cli(a.adapty, money(sv))
        segs = [s for s in segments(rb) if s.get('is_total')] if not re_ else []
        if segs:
            v = [(label(p.get('x')), p.get('value') or 0) for p in segs[0].get('values') or []]
            i = next((j for j, (x, _) in enumerate(v) if x == week), None)
            if i is not None and i >= 3:
                # every number with its own week, so a reply cannot quote one week's figure as another's
                print('   first payments in that store, by week: '
                      + '  '.join(f'{x} ${num(val)}' + (' (the break week)' if j == i else '')
                                  for j, (x, val) in enumerate(v[i - 3:i + 4], i - 3)))
    print('   A BREAKAGE week is something that stopped working, not the design. One the rate came back from is '
          'history: leave it out of the reply, unless the user asks about those weeks or the reply would say the '
          'paywall never broke; then one clause with its dates and store. One that has not come back is a Next step '
          'to fix, with its dates and store, asking what shipped that week.')


def still_down(a, names):
    """Per store, over 12 full months: every conversion that fell a quarter or more and never came back.
    A break that started before the window a user asks about is still live."""
    f, t = window(12, a.to)
    print(f'\n## rates still down, by store, {f[:7]}..{t[:7]}')
    scopes = [('', [])]
    onsets, downs = [], set()
    for suffix, flt in scopes:
        for c in ('install-trial', 'view-trial', 'view-paid'):
            args = conversion(c, f, t, filters=flt) + ['--group-by', 'store']
            body, err = cli(a.adapty, args + ['--app', a.app])
            if err:
                print(f'   FAILED: adapty {" ".join(args)}: {err}')
                FAILED.append(f'{c} by store over 12 months{suffix}: {err}')
                continue
            for s in segments(body):
                if s.get('is_total'):
                    continue
                pts = s.get('values') or []
                paid = sorted((p.get('value_to') or 0) for p in pts)
                if len(pts) < 6 or paid[len(paid) // 2] < FEW:
                    continue
                v = [p.get('value') if p.get('value_from') else None for p in pts]
                hit = fell_and_stayed(v)
                if not hit:
                    continue
                k, base = hit
                xs = [label(p.get('x'))[:7] for p in pts]
                name = (names.get(s.get('key')) or s.get('title') or s.get('key')) + suffix
                onsets.append(k)
                downs.add((suffix, name))
                print(f'   STILL DOWN {c} {name}: {num(base)}% before {xs[k]}, under {num(0.75 * base)}% '
                      f'every month since; {xs[k]} {num(v[k])}%, {xs[-1]} {num(v[-1])}%')
    if not onsets:
        print('   none: no store has a conversion that fell a quarter and stayed down')
        return
    # from the month before the earliest break: the months the breaks could have cost
    # split only where a line fell, in the same countries as that line: a combined row moves with the store mix
    split = {}
    for suffix, flt in scopes:
        if any(sc == suffix for sc, _ in downs):
            split.update(split_new(a, f, t, names, min(onsets) - 1, flt, suffix))
    main = [n for sc, n in sorted(downs) if n in split and split[n][1] <= 0.75 and split[n][0] > 0.5]
    print('   The bold answer still names the side of the new-vs-renewal split that carries most of the drop. '
          'After it, one paragraph names each STILL DOWN line with its store, month and size.')
    print('   ' + (f'Conversion carries the larger share of a fall of a quarter or more in: {", ".join(main)}. There '
                     'the STILL DOWN line is the main cause of fewer new subscriptions; say so with both shares.' if main
                     else 'Where a STILL DOWN line is, fewer installs carry most of the fall in new subscriptions, or '
                     'it fell less than a quarter: never call a STILL DOWN line the cause of the drop; give both shares.'))


def split_new(a, f, t, names, start=0, flt=(), suffix=''):
    """Split each store's fall in new subscriptions, month `start` to the last, into fewer installs and fewer
    subscriptions per install (shares of the log change). Returns {store + suffix: (conversion's share,
    last / first)}. The all-stores row is left out: it moves with the store mix."""
    xs = []

    def series(chart_id):
        args = chart(chart_id, f, t, 'store', filters=flt)
        body, err = cli(a.adapty, args + ['--app', a.app])
        if err:
            FAILED.append(f'{chart_id} by store over 12 months: {err}')
        segs = segments(body)
        if segs and not xs:
            xs.extend(label(p.get('x'))[:7] for p in segs[0].get('values') or [])
        return {(names.get(s.get('key')) or s.get('title') or s.get('key')) + suffix:
                [p.get('value') or 0 for p in s.get('values') or []] for s in segs if not s.get('is_total')}
    prefetch(a.adapty, [chart(c, f, t, 'store', filters=flt) + ['--app', a.app] for c in ('installs', 'subscriptions_new')])
    inst, subs = series('installs'), series('subscriptions_new')
    if len(xs) <= start + 1:
        return {}
    print(f'\n## why new subscriptions fell, by store{suffix}, {xs[start]} -> {xs[-1]}: fewer installs or fewer per install')
    out = {}
    for name, s in subs.items():
        i = inst.get(name)
        if not i or len(i) != len(s) or min(s[start], s[-1], i[start], i[-1]) <= 0:
            continue
        s0, i0 = s[start], i[start]
        li, ls = math.log(i[-1] / i0), math.log(s[-1] / s0)
        lc = ls - li
        if ls >= 0:
            print(f'   {name}: new subscriptions did not fall ({num(s0)} -> {num(s[-1])})')
            continue
        share = 1.0 if lc < 0 <= li else 0.0 if li < 0 <= lc else lc / ls
        out[name] = (share, s[-1] / s0)
        print(f'   {name}: new subscriptions {num(s0)} -> {num(s[-1])} ({s[-1] / s0 - 1:+.0%}); installs '
              f'{i[-1] / i0 - 1:+.0%}; per install {math.exp(lc) - 1:+.0%}: fewer installs carry {1 - share:.0%} '
              f'of the fall, conversion {share:.0%}')
    return out


def read(adapty, app, title, args, names=None, conv=False, top=None, cols=None, star=True):
    body, err = cli(adapty, args + ['--app', app])
    return show(title, ' '.join(args), body, err, names, conv, top, cols, star)


def chart(chart_id, f, t, gb=None, gran='month', filters=()):
    a = ['analytics', 'chart', '--chart', chart_id, '--date-from', f, '--date-to', t, '--granularity', gran]
    a += ['--group-by', gb] if gb else []
    for flt in filters:
        a += ['--filter', flt]
    return a


def conversion(conv_id, f, t, gran='month', filters=()):
    a = ['analytics', 'conversion', '--conversion', conv_id, '--date-from', f, '--date-to', t, '--granularity', gran]
    for flt in filters:
        a += ['--filter', flt]
    return a


def yoy_reads(a):
    f, t = window(15, a.to)
    return [('installs', chart('installs', f, t, 'store')),
            ('new subscriptions', chart('subscriptions_new', f, t, 'store')),
            ('first-payment revenue', chart('revenue', f, t, 'store', filters=['renewal_period=1']))]


def year_over_year(a):
    """The last three full months against the same three a year earlier, by store, and any store launch:
    a six-month window cannot show either."""
    f, t = window(15, a.to)
    reads = yoy_reads(a)
    rows, launches = {}, []
    for title, args in reads:
        body, err = cli(a.adapty, args + ['--app', a.app])
        if err:
            FAILED.append(f'year over year, {title}: {err}')
            continue
        for s in segments(body):
            if s.get('key') == NO_DATA or (not s.get('is_total') and s.get('title') == 'No Data'):
                continue
            v = [p.get('value') or 0 for p in s.get('values') or []]
            ms = [label(p.get('x'))[:7] for p in s.get('values') or []]
            if len(v) < 15:
                continue
            name = 'Total' if s.get('is_total') else (s.get('title') or s.get('key'))
            rows.setdefault(name, {})[title] = (sum(v[-3:]), sum(v[:3]))
            if title == 'installs' and not s.get('is_total'):
                for i in range(3, len(v)):
                    before = sum(v[i - 3:i]) / 3
                    if before < 10 and v[i] >= 100:
                        launches.append(f'{name} in {ms[i]} (installs {before:.0f}/month before, {num(v[i])} that month)')
                        break
    if not rows:
        return
    print(f'\n## the last 3 full months against the same 3 months a year earlier, by store ({window(3, a.to)[0][:7]}..{t[:7]} vs {f[:7]}..)')
    for name, d in rows.items():
        cells = []
        for title, _ in reads:
            if title in d:
                now, then = d[title]
                ch = f' {(now / then - 1):+.0%}' if then else ''
                cells.append(f'{title} {num(now)} vs {num(then)}{ch}')
        print(f'   {str(name)[:20]:20} ' + ' | '.join(cells))
    for x in launches:
        print(f'   NOTE: a store launched: {x}. Any before/after across that month mixes in the new store\'s users; '
              'name the launch next to it, and read each store against its own past.')


def main_market(segs):
    total = next((s.get('value') or 0 for s in segs if s.get('is_total')), 0)
    rows = sorted(((s.get('value') or 0, s.get('title')) for s in segs if not s.get('is_total')),
                  key=lambda r: -r[0])
    if not total or not rows:
        return
    shares = [(v / total, t) for v, t in rows]
    top, second = shares[0], (shares[1] if len(shares) > 1 else (0, None))
    is_main = top[0] >= 0.5 or (top[0] >= 0.4 and top[0] >= 5 * second[0])
    print('   shares of the window: ' + ', '.join(f'{t} {s:.0%}' for s, t in shares[:6]))
    print(f'   main market: {top[1]} ({top[0]:.0%})' if is_main else
          f'   main market: none ({top[1]} {top[0]:.0%}, next {second[1]} {second[0]:.0%})')


_EU = ('GB IE FR DE AT CH NL BE LU DK NO SE FI IS ES PT IT GR MT CY PL CZ SK HU RO BG HR SI RS BA ME MK AL '
       'EE LV LT UA BY MD RU TR GE AM AZ').split()
_LATAM = 'MX GT BZ HN SV NI CR PA CU DO HT JM PR TT BB BS CO VE EC PE BO PY UY AR CL BR GY SR'.split()
_MEA = ('AE SA QA KW BH OM YE IQ IR JO LB SY IL PS EG LY TN DZ MA SD NG GH KE ET TZ UG ZA ZW ZM AO MZ CM CI '
        'SN RW BW NA MU').split()
_APAC = ('JP KR CN HK TW MO SG MY TH VN PH ID IN PK BD LK NP MM KH LA MN KZ UZ AU NZ').split()
REGION = dict([('US', 'US')] + [(c, 'Europe') for c in _EU] + [(c, 'LATAM') for c in _LATAM]
              + [(c, 'MEA') for c in _MEA] + [(c, 'APAC') for c in _APAC])
LANGUAGE = {'US': 'en', 'GB': 'en', 'IE': 'en', 'CA': 'en', 'AU': 'en', 'NZ': 'en', 'IN': 'en', 'SG': 'en',
            'ZA': 'en', 'NG': 'en', 'KE': 'en', 'PH': 'en', 'DE': 'de', 'AT': 'de', 'CH': 'de', 'FR': 'fr',
            'BE': 'fr', 'LU': 'fr', 'NL': 'nl', 'ES': 'es', 'MX': 'es', 'AR': 'es', 'CO': 'es', 'CL': 'es',
            'PE': 'es', 'VE': 'es', 'EC': 'es', 'UY': 'es', 'PY': 'es', 'BO': 'es', 'GT': 'es', 'CR': 'es',
            'PA': 'es', 'DO': 'es', 'PT': 'pt', 'BR': 'pt', 'IT': 'it', 'PL': 'pl', 'CZ': 'cs', 'SK': 'sk',
            'HU': 'hu', 'RO': 'ro', 'BG': 'bg', 'GR': 'el', 'DK': 'da', 'NO': 'nb', 'SE': 'sv', 'FI': 'fi',
            'UA': 'uk', 'RU': 'ru', 'BY': 'ru', 'KZ': 'ru', 'TR': 'tr', 'IL': 'he', 'SA': 'ar', 'AE': 'ar',
            'EG': 'ar', 'QA': 'ar', 'KW': 'ar', 'JP': 'ja', 'KR': 'ko', 'CN': 'zh-Hans', 'TW': 'zh-Hant',
            'HK': 'zh-Hant', 'TH': 'th', 'VN': 'vi', 'ID': 'id', 'MY': 'ms'}
GRID = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'market-grid.csv')


def grid_row(measure, plan, region, category):
    """The market-grid row for one measure, plan, region and category: {median, p25, p75, category_used}, the
    category falling back to All categories, never another region. None when the region has no row."""
    rows = {}
    with open(GRID) as fh:
        for line in fh:
            c = line.rstrip('\n').split(',')
            if c[:3] == [measure, plan, region]:
                rows[c[3]] = c
    for cat in (category, 'All categories'):
        c = rows.get(cat)
        if c and c[5] and c[6]:
            return {'median': float(c[4]), 'p25': float(c[5]), 'p75': float(c[6]), 'category_used': cat}
    return None


def grade(v, row):
    if v is None or not row:
        return None
    return 'weak' if v < row['p25'] else 'strong' if v > row['p75'] else 'typical'


def channels(a, f, t):
    """Paid against organic trials, by `attribution_status` (No Data counts as neither): the paid share of new
    trials and each side's trial → paid. FEATURE GATE when paid brings 30%+ of trials and converts 5+ points
    below organic. None when either side has no trials, no finished month, or under 20 trials in its finished
    months."""
    body, err = cli(a.adapty, chart('trials_new', f, t, 'attribution_status') + ['--app', a.app])
    segs = segments(body) if not err else []
    tot = next((s.get('value') or 0 for s in segs if s.get('is_total')), 0)
    side = {'non organic': 'non_organic', 'organic': 'organic'}
    by = {}
    for s_ in segs:
        k = s_.get('key') if s_.get('key') in ('non_organic', 'organic') else side.get(str(s_.get('title') or '').lower())
        if k and not s_.get('is_total'):
            by[k] = s_.get('value') or 0
    if err or not tot or not by.get('non_organic') or not by.get('organic'):
        return None
    rate, base = {}, {}
    for st in ('non_organic', 'organic'):
        b, e = cli(a.adapty, conversion('trial-paid', f, t, filters=[f'attribution_status={st}']) + ['--app', a.app])
        d = ((b or {}).get('data') or {}) if not e else {}
        rate[st], _, base[st] = window_rate(d)
    if rate['non_organic'] is None or rate['organic'] is None or min(base.values()) < 20:
        return None
    r = {'paid_share': by['non_organic'] / tot, 'paid_trial_paid': rate['non_organic'],
         'organic_trial_paid': rate['organic']}
    r['fires'] = r['paid_share'] >= 0.3 and r['organic_trial_paid'] - r['paid_trial_paid'] >= 5
    print(f"\n## paid against organic trials (attribution status; No Data is neither)\n"
          f"   paid {r['paid_share']:.0%} of new trials; trial-paid paid {num(r['paid_trial_paid'])}% "
          f"vs organic {num(r['organic_trial_paid'])}%")
    if r['fires']:
        print('   FEATURE GATE: trial still active (levers.md, Adapty features)')
    return r


def geo(a, by_country, installs, f, t):
    """The top countries: the five with the most revenue, plus any of the five with the most installs whose
    revenue per install is under half the app's. Each with revenue per install (shown for sizing, never graded)
    and its App Store view → paid, view → trial and trial → paid (its periods with no unfinished rows), rates across
    plans, graded against its region's All plans row in market-grid.csv; then, across stores, its new subscriptions
    by plan length, and for the top three its main plan length's first renewal over 12 months (an annual plan's over
    the cohorts 13 to 24 months old, all finished)."""
    plan = 'All plans'
    rev = {s.get('key'): s.get('value') or 0 for s in by_country if not s.get('is_total') and s.get('key')}
    ins = {s.get('key'): s.get('value') or 0 for s in installs if not s.get('is_total') and s.get('key')}
    names = {s.get('key'): s.get('title') for s in list(by_country) + list(installs) if s.get('key')}
    app_rpi = sum(rev.values()) / sum(ins.values()) if sum(ins.values()) else None
    rpi = {c: (rev.get(c, 0) / ins[c]) if ins.get(c) else None for c in set(rev) | set(ins)}
    low = {c for c in rpi if app_rpi and rpi[c] is not None and rpi[c] < app_rpi / 2}
    top = sorted((c for c in rev if rev[c] > 0), key=lambda c: -rev[c])[:5]
    top += [c for c in sorted(ins, key=lambda c: -ins[c])[:5] if c in low and c not in top]
    ios = store_value(a, 'app_store', 'App Store')
    cbody, cerr = cli(a.adapty, ['analytics', 'values', '--dimension', 'country', '--app', a.app])
    labels = {r.get('label'): r.get('value') for r in (cbody or {}).get('data') or []} if not cerr else {}
    fval = {c: labels.get(names.get(c)) or c for c in set(rev) | set(ins)}
    category = getattr(a, 'category', None) or 'All categories'
    print(f'\n## top countries: the 5 with the most revenue, plus top-5 install countries under half the app\'s '
          f'revenue per install; App Store conversions against their region\'s market-grid row ({plan}, {category})')
    if not ios:
        print('   no median: Google Play only, and the market grid covers the App Store')
    measures = (('view-paid', 'view_paid'), ('view-trial', 'view_trial'), ('trial-paid', 'trial_paid'))
    reads = {(c, m): conversion(m, f, t, filters=[f'country={fval[c]}', f'store={ios}']) + ['--app', a.app]
             for c in top for m, _ in measures} if ios else {}
    td = dt.date.fromisoformat(t)
    rf = dt.date(td.year - (td.month < 12), td.month % 12 + 1, 1).isoformat()
    mix = {c: chart('subscriptions_new', f, t, 'duration', filters=[f'country={fval[c]}']) + ['--app', a.app]
           for c in top}
    renew = {c: conversion('paid-2period', rf, t, filters=[f'country={fval[c]}']) + ['--group-by', 'duration',
                                                                                     '--app', a.app]
             for c in top[:3]}
    prefetch(a.adapty, list(reads.values()) + list(mix.values()) + list(renew.values()))
    out = []
    for c in top:
        region = REGION.get(c)
        r = {'country': c, 'plan_used': plan, 'revenue': rev.get(c, 0), 'installs': ins.get(c, 0), 'rpi': rpi.get(c),
             'low_rpi': c in low, 'region': region, 'language': LANGUAGE.get(c, '?')}
        cells = []
        for m, k in measures:
            v, base, running = None, 0, False
            if ios:
                body, err = cli(a.adapty, reads[(c, m)])
                d = ((body or {}).get('data') or {}) if not err else {}
                v, base = window_rate(d)[::2] if m == 'trial-paid' else (d.get('value'), d.get('value_from') or 0)
                running = m == 'trial-paid' and v is None and any(s.get('values') for s in d.get('segments') or [])
                if err:
                    FAILED.append(f'{m} in {c}: {err}')
            row = grid_row(m, plan, region, category) if region and ios else None
            few = ios and v is not None and base < 20
            r[k], r[k + '_grade'] = v, (None if few else grade(v, row))
            if running:
                cells.append(f'{m}: no finished month yet, not graded')
                continue
            against = f' (on {base}: too few to grade)' if few else \
                f" vs {row['median']}% {region} median, {r[k + '_grade']}" if row else \
                ('' if not ios else ' (no regional median)')
            cells.append(f'{m} {num(v)}%{against}')
        out.append(r)
        flag = ' LOW' if c in low else ''
        print(f"   {c} {names.get(c) or ''}: revenue {num(r['revenue'])}, installs {num(r['installs'])}, "
              f"rpi {num(r['rpi'])}{flag} | " + ' | '.join(cells) + f" | language {r['language']}")
        more = []
        body, err = cli(a.adapty, mix[c])
        if err:
            FAILED.append(f'new subscriptions by plan length in {c}: {err}')
        lengths = {s.get('title'): s.get('value') or 0 for s in segments(body) if not s.get('is_total')}
        total = sum(lengths.values())
        main = max(lengths, key=lengths.get) if total else None
        r['plan_mix'] = {k: v / total for k, v in lengths.items()} if total else {}
        more.append('new subscriptions ' + (', '.join(f'{k} {v / total:.0%}' for k, v in
                                                      sorted(lengths.items(), key=lambda x: -x[1]) if v)
                                           + f' (of {total})' if total else 'none'))
        if c in renew and main:
            af, at = annual_cohorts(t)
            old = is_annual(main)
            body, err = cli(a.adapty, conversion('paid-2period', af, at, filters=[f'country={fval[c]}'])
                            + ['--group-by', 'duration', '--app', a.app] if old else renew[c])
            if err:
                FAILED.append(f'first renewal in {c}: {err}')
            s = next((s for s in segments(body) if s.get('title') == main), None)
            v, paid, base = finished_rate((s or {}).get('values') or [])
            if base:
                few = ' (too few to grade)' if base < 20 else ''
                span = f'cohorts {af[:7]}..{at[:7]}, all finished' if old else f'{rf[:7]}..{t[:7]} finished periods'
                more.append(f"first renewal of {main} {num(v)}% {num(paid)}/{num(base)}, {span}{few}")
                r['first_renewal'] = {'plan': main, 'rate': v, 'base': base}
            else:
                more.append(f'first renewal of {main}: none finished yet')
        print('      ' + ' | '.join(more))
    print('   the plan mix is across stores; the first renewal is for the country\'s main plan length, top 3 only. '
          'Grade a country\'s first renewal of an annual plan by market.md, Renewals (read over cohorts 13 to 24 months '
          'old: no newer annual first period has ended), of a shorter plan against the '
          'app\'s own rate for that length.')
    return out


def name_map(adapty, app, topics):
    names, lists = {}, {}
    prefetch(adapty, [list_args(app, n) for n in topics])
    for n in topics:
        lists[n] = every_page(adapty, app, n)
        for r in lists[n]:
            names[r.get('id')] = r.get('title') or r.get('name') or r.get('developer_id') or r.get('id')
    return names, lists


def audit_reads(a, f, t):
    """Every analytics read of the audit that waits on no other read, in the order the audit prints them."""
    f12, t12 = window(12, a.to)
    wf = (dt.date.fromisoformat(t) - dt.timedelta(days=27)).isoformat()
    td = dt.date.fromisoformat(t)
    rf = dt.date(td.year - (td.month < 12), td.month % 12 + 1, 1).isoformat()
    lf, lt = window(6, (td - dt.timedelta(days=364)).isoformat())
    reads = [chart('revenue', f, t, 'country'), chart('revenue', f, t, 'period'), chart('revenue', f, t, 'store')]
    reads += [args for _, args in yoy_reads(a)]
    reads += [chart('revenue', f, t, 'duration'), chart('installs', f, t, 'country'), chart('installs', f, t, 'store'),
              chart('installs', f, t, 'attribution_channel'), chart('subscriptions_new', f, t, 'offer_category'),
              chart('trials_new', f, t, 'attribution_status'), chart('refund_money', f, t, 'offer_category'),
              chart('subscriptions_new', f, t, 'duration'), chart('trials_new', f, t, 'store_product_id'),
              chart('subscriptions_expired', f, t, 'cancellation_reason'), chart('refund_money', f, t, 'country'),
              chart('subscriptions_new', f, t, 'placement_id'), chart('subscriptions_new', f, t, 'paywall_id'),
              chart('revenue', f, t, 'placement_id', filters=['renewal_period=1']),
              chart('subscriptions_new', wf, t, 'placement_id', 'week')]
    reads += [chart('refund_money', f, t, 'duration'), chart('mrr', f, t, 'store'),
              chart('subscriptions_active', f, t, 'duration'), chart('trials_active', f, t),
              chart('billing_issue_converted_revenue', f, t, 'store'), chart('grace_period_converted_revenue', f, t, 'store')]
    reads += [conversion(c, f, t) for c in ('install-trial', 'trial-paid', 'install-paid', 'view-trial', 'view-paid')]
    reads += [breaks_read(a)[2]]
    reads += [conversion(c, f12, t12) + ['--group-by', 'store'] for c in ('install-trial', 'view-trial', 'view-paid')]
    reads += [['analytics', 'values', '--dimension', 'country'], ['analytics', 'values', '--dimension', 'store'],
              ['analytics', 'retention', '--date-from', f, '--date-to', t, '--group-by', 'duration'],
              conversion('paid-2period', rf, t) + ['--group-by', 'duration'],
              conversion('paid-2period', *annual_cohorts(t)) + ['--group-by', 'duration'],
              ['analytics', 'ltv', '--date-from', lf, '--date-to', lt, '--group-by', 'duration',
               '--period-type', 'days', '--renewal-days', '30,90,180,365']]
    f13, t13 = window(13, a.to)
    reads += [chart('subscriptions_new', f13, t13, 'placement_id')]
    return [r + ['--app', a.app] for r in reads]


def chart_total(body):
    """A chart's number for its whole range: the total group's periods summed, or every group's when none is
    marked total."""
    segs = segments(body)
    tot = [s for s in segs if s.get('is_total')] or segs
    return sum((p.get('value') or 0) for s in tot for p in s.get('values') or []) + sum(
        (s.get('value') or 0) for s in tot if not s.get('values'))


def month_in_progress(a, f, t):
    """Every audit read ends with the last full month. When the month still running holds more installs or
    revenue than the whole window (a new app, a placement that went live this month), say so before any table
    reads as empty. Returns what it compared, or None on the first of a month."""
    today = dt.date.fromisoformat(a.to) if a.to else dt.date.today()
    start = today.replace(day=1)
    if today == start:
        return None
    m1, m2 = start.isoformat(), today.isoformat()
    reads = [(cid, chart(cid, f, t) + ['--app', a.app], chart(cid, m1, m2) + ['--app', a.app])
             for cid in ('installs', 'revenue')]
    prefetch(a.adapty, [r for _, w, n in reads for r in (w, n)])
    out = {}
    for cid, w, n in reads:
        (wb, werr), (nb, nerr) = cli(a.adapty, w), cli(a.adapty, n)
        if not (werr or nerr):
            out[cid] = (chart_total(wb), chart_total(nb))
    more = [c for c, (whole, now) in out.items() if now > whole]
    if more:
        print(f'   NOTE: this month so far ({m1} .. {m2}) has more '
              + ' and more '.join(f'{c} ({num(out[c][1])}) than the whole window ({num(out[c][0])})' for c in more)
              + f'. The app or its placements are new, and every read below ends {t}: the section "this month '
              f'so far" at the end reads {m1} .. {m2}. That month is not over: count it, and compare no rate from '
              'it with a full month\'s.')
    return out


def running_month_leads(out):
    """True when month_in_progress found the month still running ahead of the whole window."""
    return any(now > whole for whole, now in (out or {}).values())


def this_month(a, names):
    """The audit's main reads over the month still running, for an app whose window holds little: the
    same groups, one column, never marked as a full month. Counts only; a rate here is not a month's."""
    today = dt.date.fromisoformat(a.to) if a.to else dt.date.today()
    m1, m2 = today.replace(day=1).isoformat(), today.isoformat()
    reads = [('revenue by payment', chart('revenue', m1, m2, 'period'), {}),
             ('revenue by store', chart('revenue', m1, m2, 'store'), {}),
             ('revenue by plan length', chart('revenue', m1, m2, 'duration'), {}),
             ('revenue by country', chart('revenue', m1, m2, 'country'), {'top': 12}),
             ('installs by country', chart('installs', m1, m2, 'country'), {'top': 12}),
             ('installs by store', chart('installs', m1, m2, 'store'), {}),
             ('installs by channel', chart('installs', m1, m2, 'attribution_channel'), {'top': 12}),
             ('new paid subscriptions by first-payment offer', chart('subscriptions_new', m1, m2, 'offer_category'), {}),
             ('new paid subscriptions by plan length', chart('subscriptions_new', m1, m2, 'duration'), {}),
             ('new trials by product', chart('trials_new', m1, m2, 'store_product_id'), {}),
             ('new subscriptions by placement', chart('subscriptions_new', m1, m2, 'placement_id'), {}),
             ('new subscriptions by paywall', chart('subscriptions_new', m1, m2, 'paywall_id'), {})]
    reads += [(f'conversion {c}', conversion(c, m1, m2), {'conv': True})
              for c in ('install-trial', 'trial-paid', 'install-paid', 'view-trial', 'view-paid')]
    prefetch(a.adapty, [r + ['--app', a.app] for _, r, _ in reads])
    print(f'\n# this month so far, {m1} .. {m2}: not over. Count it; compare no rate from it with a full month\'s, '
          'and grade nothing in it against market.md')
    got = {}
    for title, args, kw in reads:
        got[title] = read(a.adapty, a.app, f'{title}, this month so far', args, names, star=False, **kw)
    sold = [s for s in got['new subscriptions by placement']
            if not s.get('is_total') and s.get('key') not in (None, NO_DATA) and last_value(s)]
    prefetch(a.adapty, [conversion('view-paid', m1, m2, filters=[f"placement_id={s['key']}"]) + ['--app', a.app]
                        for s in sold])
    for s in sold:
        read(a.adapty, a.app, f"view-paid on {names.get(s['key']) or s.get('title')}, this month so far",
             conversion('view-paid', m1, m2, filters=[f"placement_id={s['key']}"]), names, conv=True, star=False)


def audit(a):
    f, t = window(a.months, a.to)
    print(f'# audit {f} .. {t} (the last full month is marked *)')
    running = month_in_progress(a, f, t)
    prefetch(a.adapty, audit_reads(a, f, t))
    names, lists = name_map(a.adapty, a.app, ('placements', 'paywalls', 'flows', 'products', 'segments'))
    print('\n## lists, every page: ' + ', '.join(f'{n} {len(r)}' for n, r in lists.items()))

    def R(title, args, conv=False, top=None, cols=None):
        return read(a.adapty, a.app, title, args, names, conv, top, cols)
    # every placement's audiences, then every segment they name, read side by side before printing
    gets = [['placements', 'get', p.get('id'), '--app', a.app] for p in lists['placements']]
    prefetch(a.adapty, gets + metric_chunks(a, 'flows', lists['flows']) + metric_chunks(a, 'paywalls', lists['paywalls'])
             + [list_args(a.app, 'ab-tests', 1, ['--type', ty]) for ty in ('paywall', 'flow')])
    sids = {sid for g in gets for x in audiences(cli(a.adapty, g)[0]) for sid in x.get('segment_ids') or []}
    prefetch(a.adapty, [['segments', 'get', sid, '--app', a.app] for sid in sorted(sids)])
    # the top countries by revenue, so each audience can say which of them its segments cover
    first_countries = segments(cli(a.adapty, chart('revenue', f, t, 'country') + ['--app', a.app])[0])
    top_codes = [s.get('key') for s in sorted((s for s in first_countries if not s.get('is_total') and s.get('key')),
                                              key=lambda s: -(s.get('value') or 0))[:8]]
    print('\n## audiences of every placement, lowest priority first (every placement read)')
    print('   A/B tests: a running one shows below as "A/B test <title>"; name it. None below means none runs now. '
          'Past tests are in "A/B tests" below.')
    print('   Under each audience, its segments\' filters. Before a hypothesis says who sees a paywall, read it here: '
          'a country group sees a paywall only when its segment takes that country in.')
    seg_cache, auds = {}, {}
    for p in lists['placements']:
        print(f"   placement {p.get('title')!r} id {p.get('id')}"
              f"{'' if p.get('is_active', True) else ' (inactive)'}")
        auds[p.get('id')] = print_audiences(a.adapty, a.app, p.get('id'), names, top_codes, seg_cache)
    tests = (ab_tests(a, names, auds, cap=40) or []) + cross_ab_tests(a, names)
    flows_reach(a, names, lists['flows'], auds, tests)
    paywalls_reach(a, names, lists['paywalls'], auds, tests)
    split_money(R('1. revenue by payment: Activation is first payments, Renewal N the later ones',
                  chart('revenue', f, t, 'period')))
    R('revenue by store', chart('revenue', f, t, 'store'))
    year_over_year(a)
    R('14. MRR by store, gross: each cell is the MRR on the month\'s last day, so never add the months; the last '
      'cell is the app\'s MRR now', chart('mrr', f, t, 'store'))
    R('active subscriptions by plan length, trials not counted: each cell is the count on the month\'s last day',
      chart('subscriptions_active', f, t, 'duration'))
    R('active trials: each cell is the count on the month\'s last day', chart('trials_active', f, t))
    by_length = R('2. revenue by plan length', chart('revenue', f, t, 'duration'))
    by_country = R('revenue by country', chart('revenue', f, t, 'country'), top=12)
    main_market(by_country)
    top_country = max((s for s in by_country if not s.get('is_total')), key=lambda s: s.get('value') or 0,
                      default={}).get('title')
    installs_by_country = R('3. installs by country', chart('installs', f, t, 'country'), top=12)
    same_windows(R('installs by store', chart('installs', f, t, 'store')))
    moved(R('installs by channel', chart('installs', f, t, 'attribution_channel'), top=12), 'channel')
    channels(a, f, t)
    R('4. new paid subscriptions by first-payment offer (a converted trial counts as No Offer)',
      chart('subscriptions_new', f, t, 'offer_category'))
    R('new paid subscriptions by plan length', chart('subscriptions_new', f, t, 'duration'))
    geo(a, by_country, installs_by_country, f, t)
    R('5. new trials by product (whether a plan has a trial)', chart('trials_new', f, t, 'store_product_id'))
    R('6. endings by reason', chart('subscriptions_expired', f, t, 'cancellation_reason'))
    R('money recovered after a billing issue, by store',
      chart('billing_issue_converted_revenue', f, t, 'store'))
    R('money recovered after a grace period, by store', chart('grace_period_converted_revenue', f, t, 'store'))
    refund_share(R('7. refunds by country', chart('refund_money', f, t, 'country'), top=12), by_country)
    R('refunds by first-payment offer (whether refunds follow trials)', chart('refund_money', f, t, 'offer_category'))
    refund_by_length(R('refunds by plan length', chart('refund_money', f, t, 'duration')), by_length)
    placements = R('8. new subscriptions by placement', chart('subscriptions_new', f, t, 'placement_id'))
    R('new subscriptions by paywall', chart('subscriptions_new', f, t, 'paywall_id'))
    R('first-payment revenue by placement (the base for a hypothesis\'s dollars a month)',
      chart('revenue', f, t, 'placement_id', filters=['renewal_period=1']))
    wf = (dt.date.fromisoformat(t) - dt.timedelta(days=27)).isoformat()
    R('new subscriptions per week by placement, the last 4 weeks (the count a Time line uses)',
      chart('subscriptions_new', wf, t, 'placement_id', 'week'))
    for c in ('install-trial', 'trial-paid', 'install-paid', 'view-trial', 'view-paid'):
        R(f'9. conversion {c}', conversion(c, f, t), conv=True)
    reach(a, f, t)
    short_breaks(a, names)
    still_down(a, names)
    weakest(a, names, placements, top_country)
    R('11. retention by plan length', ['analytics', 'retention', '--date-from', f, '--date-to', t,
                                         '--group-by', 'duration'], cols=13)
    td = dt.date.fromisoformat(t)
    rf, rt = dt.date(td.year - (td.month < 12), td.month % 12 + 1, 1).isoformat(), t
    R(f'first renewal by plan length, {rf[:7]}..{rt[:7]}: no annual first period here has ended, so the annual row '
      'is graded only from the next read; never compare plan lengths',
      conversion('paid-2period', rf, rt) + ['--group-by', 'duration'], conv=True)
    af, at = annual_cohorts(t)
    R(f'first renewal by plan length, cohorts {af[:7]}..{at[:7]} (13 to 24 months old, every annual first period '
      'ended): grade the annual row by market.md, Renewals, never against weekly or monthly',
      conversion('paid-2period', af, at) + ['--group-by', 'duration'], conv=True)
    lf, lt = window(6, (dt.date.fromisoformat(t) - dt.timedelta(days=364)).isoformat())
    R(f'12. LTV by plan length, by day, cohorts {lf[:7]}..{lt[:7]}: every plan has reached day 365, so the plans compare',
      ['analytics', 'ltv', '--date-from', lf, '--date-to', lt, '--group-by', 'duration',
       '--period-type', 'days', '--renewal-days', '30,90,180,365'])
    sold = [s for s in placements if not s.get('is_total') and s.get('key') not in (None, NO_DATA) and last_value(s)]
    prefetch(a.adapty, [conversion('view-paid', f, t, filters=[f"placement_id={s['key']}"]) + ['--app', a.app]
                        for s in sold])
    for s in sold:
        R(f"13. view-paid on {names.get(s['key']) or s.get('title')}",
          conversion('view-paid', f, t, filters=[f"placement_id={s['key']}"]), conv=True)
    paywall_map(a, names, lists['placements'])
    if running_month_leads(running):
        this_month(a, names)
    print('\nNext, for the placements a hypothesis would run on, in one run: reads.py placement --placement <id> '
          '[--placement <id> ...]')


def paywall_map(a, names, placements):
    """Which paywalls sold on which placements, month by month, over 13 months: a promo, a test or an offer
    can run on a placement other than the one you looked at."""
    f, t = window(13, a.to)
    by_pw = {}
    print(f'\n## paywalls that sold, by placement, {f[:7]}..{t[:7]} (every placement with a sale read)')
    body, err = cli(a.adapty, chart('subscriptions_new', f, t, 'placement_id') + ['--app', a.app])
    sold = {s.get('key') for s in segments(body) if not s.get('is_total') and s.get('value')} if not err else None
    placements = [p for p in placements if sold is None or p.get('id') in sold]

    def per(p):
        return chart('subscriptions_new', f, t, 'paywall_id', filters=[f"placement_id={p.get('id')}"]) + ['--app', a.app]
    prefetch(a.adapty, [per(p) for p in placements])
    for p in placements:
        body, err = cli(a.adapty, per(p))
        if err:
            FAILED.append(f"paywalls on {p.get('title')}: {err}")
            continue
        segs = [s for s in segments(body) if not s.get('is_total') and s.get('value')]
        if not segs:
            continue
        print(f"   {p.get('title')}:")
        for s in sorted(segs, key=lambda s: -(s.get('value') or 0)):
            months = [label(x.get('x'))[:7] for x in s.get('values') or [] if x.get('value')]
            name = names.get(s.get('key')) or s.get('title') or s.get('key')
            span = months[0] if len(months) == 1 else f'{months[0]}..{months[-1]}'
            print(f"      {str(name)[:60]:60} {num(s.get('value')):>7}  {span}")
            if s.get('key') not in (None, NO_DATA):
                by_pw.setdefault(name, []).append(p.get('title'))
    shared = {k: v for k, v in by_pw.items() if len(v) > 1}
    for k, v in shared.items():
        print(f'   NOTE: "{k}" sold on {len(v)} placements: {", ".join(map(str, v))}. A promo or test on one of them '
              'may also run on the others.')


def series(segs, key=None):
    s = next((x for x in segs if (x.get('is_total') if key is None else x.get('key') == key)), None)
    return [(label(p.get('x'))[:7], p) for p in (s or {}).get('values') or []]


def started_stopped(segs, months):
    out = []
    for s in segs:
        if s.get('is_total'):
            continue
        v = [p.get('value') or 0 for p in s.get('values') or []]
        tot = sum(v)
        if not tot or len(v) != len(months):
            continue
        on = [i for i, x in enumerate(v) if x >= 0.05 * max(v)]
        if on and on[0] > 1:
            out.append((months[on[0]], f"{s.get('title')} started"))
        if on and on[-1] < len(v) - 1:
            out.append((months[on[-1] + 1], f"{s.get('title')} stopped"))
    return out


def switch_report(names, months, sh, conv, whole, old, new, products=(), store=None):
    o, n = sh[old], sh[new]
    print(f'\n## switch: {names.get(old, old)} -> {names.get(new, new)}, store {store or "all"}')
    print('   share of the placement\'s purchases, old/new: ' +
          '  '.join(f'{m} {o[i]:.0%}/{n[i]:.0%}' for i, m in enumerate(months)))
    ro = {m: p.get('value') for m, p in conv.get(old, []) if p.get('value_from')}
    rn = {m: p.get('value') for m, p in conv.get(new, []) if p.get('value_from')}
    # the window's first month is left out: a conversion read starting mid-history inflates it
    carried = [m for i, m in enumerate(months) if i and o[i] >= 0.3 and m in ro]
    if carried:
        print('   old view-paid while it carried the placement: ' + '  '.join(f'{m} {num(ro[m])}%' for m in carried))
        peak = max(range(1, len(months)), key=lambda i: o[i])
        fall = next((i for i in range(peak, len(months)) if o[i] < 0.8 * o[peak]), len(months))
        pre = [months[i] for i in range(max(1, fall - 3), fall) if months[i] in ro]
        if pre:
            lvl = sum(ro[m] for m in pre) / len(pre)
            low = min(carried, key=lambda m: ro[m])
            print(f'   old level before its share fell ({pre[0]}..{pre[-1]}): {num(lvl)}%; '
                  f'its lowest month while carrying: {num(ro[low])}% ({low})')
    for i, m in enumerate(months):
        if o[i] >= 0.05 and n[i] >= 0.05 and m in ro and m in rn and ro[m]:
            print(f'   both selling in {m}: old {num(ro[m])}%, new {num(rn[m])}%, new/old {rn[m] / ro[m]:.2f}')
    after = [m for m in months[-3:] if m in rn]
    if after:
        print('   new view-paid, the last 3 full months: ' + '  '.join(f'{m} {num(rn[m])}%' for m in after))
    w = [(m, p.get('value')) for m, p in whole if p.get('value_from')][1:]
    if w:
        print('   whole placement view-paid: ' + '  '.join(f'{m} {num(v)}%' for m, v in w))
        if w[0][1] and w[-1][1] < 0.85 * w[0][1]:
            print(f'   THE WHOLE PLACEMENT FELL, {w[0][0]} {num(w[0][1])}% -> {w[-1][0]} {num(w[-1][1])}%: '
                  'say so next to the before/after; a better new paywall does not mean the placement got better.')
    sw = next((i for i in range(len(months)) if n[i] >= 0.05), None)
    near = [(m, x) for m, x in started_stopped(products, months)
            if sw is not None and abs(months.index(m) - sw) <= 1]
    if near:
        print('   other changes on this placement in the same months: ' + '; '.join(f'{x} ({m})' for m, x in near))
    print('   Size the change against the old level before its fall and the month both sold, never the old\n'
          '   lowest month. Before/after is not an A/B test: name every other change in the same months.')


COUNTRY_FIELDS = ('ip_country', 'store_country', 'country')


def segment_filters(adapty, app, sid, cache, top):
    """One line per segment: its filters, and for a country filter which of the app's top revenue countries it
    takes in, so no hypothesis assumes a group sees a paywall its segment does not cover."""
    if sid in cache:
        return cache[sid]
    body, err = cli(adapty, ['segments', 'get', sid, '--app', app])
    parts = []
    for f in ((body or {}).get('data') or body or {}).get('filters') or [] if not err else []:
        field, op = f.get('field_name'), (f.get('operator') or '').upper()
        vals = f.get('value_list') if f.get('value_list') is not None else [f.get('value')]
        vals = [v for v in vals if v is not None]
        if field in COUNTRY_FIELDS and top:
            covered = [c for c in top if (c in vals) != op.startswith('NOT')]
            left = [c for c in top if c not in covered]
            parts.append(f'{field} {op} {len(vals)} countries; of your top countries by revenue, in: '
                         f'{", ".join(covered) or "none"}; not in: {", ".join(left) or "none"}')
        else:
            shown = ', '.join(map(str, vals[:6])) + (f' and {len(vals) - 6} more' if len(vals) > 6 else '')
            parts.append(f'{field} {op} {shown}')
    cache[sid] = '; '.join(parts) if parts else ('could not read' if err else 'no filters')
    return cache[sid]


def audiences(body):
    """A `placements get` answer's audiences, lowest priority first."""
    return sorted(((body or {}).get('data') or body or {}).get('audiences') or [], key=lambda x: x.get('priority', 0))


def print_audiences(adapty, app, pid, names, top=None, cache=None):
    cache = {} if cache is None else cache
    body, err = cli(adapty, ['placements', 'get', pid, '--app', app])
    if err:
        print(f'   FAILED: {err}')
        FAILED.append(f'placements get {names.get(pid, pid)}: {err}')
        return []
    aud = audiences(body)
    for x in aud:
        segs = [names.get(s, s) for s in x.get('segment_ids') or []] or ['All users']
        if x.get('content_type') == 'ab_test' or x.get('ab_test_id'):
            target = f"A/B test {x.get('ab_test_title') or x.get('ab_test_id')}"
        else:
            cid = x.get('paywall_id') or x.get('flow_id')
            target = names.get(cid, cid)
        print(f"   {x.get('priority'):>3}  {' + '.join(map(str, segs))[:64]:64} -> {target}")
        for sid in x.get('segment_ids') or []:
            print(f"        {names.get(sid, sid)}: {segment_filters(adapty, app, sid, cache, top)}")
    tests = sorted({x.get('ab_test_title') or x.get('ab_test_id') for x in aud
                    if x.get('content_type') == 'ab_test' or x.get('ab_test_id')})
    if tests:
        print(f"   NOTE: an A/B test runs on this placement now: {', '.join(map(str, tests))}. Name it, compare "
              'nothing on this placement as before/after across its start, and ask its result before suggesting '
              'another test on these audiences.')
    if aud and all(x.get('segment_ids') for x in aud):
        print('   no All users audience: users outside these segments see nothing here')
    return aud


# A finished test is a result only with about this many purchases in every arm (levers.md, "After a test"). The arm
# that leads is the `ab-tests` skill's leader; this skill's own bar, CLEAR, only decides whether a lead is settled
# enough to count for or against a kind of change: below it the lead is said as not settled and rules nothing out
ENOUGH = 200
CLEAR = 95
NEAR = 120     # seconds: what an audience showed before a test stops this close to the test's start, what came after starts this close to its stop
OUTCOMES = ('WORKED', 'HELD', 'AHEAD', 'EVEN', 'UNCLEAR', 'NOT SETTLED', 'FEW', 'NOT COMPUTED', 'SHORT', 'NOT READ')
# a plan's period in days, by the `product_set` a placement's metrics tree gives each product, and the words for it;
# a lifetime plan never renews, so it has none
PLAN_DAYS = {'weekly': 7, 'monthly': 30, 'two_months': 61, 'trimonthly': 91, 'semiannual': 182, 'annual': 365}
PLAN_WORD = {'weekly': 'weekly', 'monthly': 'monthly', 'two_months': 'two-month', 'trimonthly': 'three-month',
             'semiannual': 'six-month', 'annual': 'annual'}


def finished(x):
    return x.get('state') not in ('live', 'draft') and x.get('started_at') and x.get('stopped_at')


def nodes(n):
    """A metrics tree, node by node."""
    yield n
    for c in (n or {}).get('items') or []:
        yield from nodes(c)


def test_of(n):
    t = n.get('ab_test')
    return t.get('ab_test_id') if isinstance(t, dict) else None


def content_of(n, flows=None):
    """The paywall or flow a metrics node shows, or None (a test node shows its arms, not one content). A flow node
    of a placement tree (`level` variation) has no flow id: inside a test its `variation_id` is the arm's, outside
    one only its title is the flow's name, so `flows` maps both of a test's arms to their flow ids."""
    pid = (n.get('paywall') or {}).get('paywall_id') or n.get('paywall_id')
    if pid or n.get('level') != 'variation':
        return pid or n.get('flow_id')
    return (flows or {}).get(n.get('variation_id')) or (flows or {}).get(n.get('title'))


def moment(s):
    try:
        m = dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except ValueError:
        return None
    return m if m.tzinfo else m.replace(tzinfo=dt.timezone.utc)


def history_args(a, pid, kind, tests):
    """The read of one placement that holds what each audience showed and when, every test with its arms: a flow
    placement over its whole life, which also carries each arm's numbers and P2BB; a paywall placement over its
    tests' span (a paywall test's arm numbers there are empty, and its P2BB comes from `ab-tests metrics list`)."""
    args = ['placements', 'metrics', 'get', pid, '--app', a.app, '--type', kind, '--based-on', 'audience']
    if kind == 'flow':
        return args
    return args + ['--date-from', min(x['started_at'][:10] for x in tests),
                   '--date-to', max(x['stopped_at'][:10] for x in tests), '--date-type', 'purchase_date']


def arm_numbers(r):
    return {'purchases': r.get('purchases'), 'views': r.get('views'), 'p2bb': r.get('probability'),
            'viewers': r.get('unique_profiles_views', r.get('views')), 'why': r.get('probability_reason')}


def test_metrics(a, tests):
    """`ab-tests metrics list`: each finished test's arms over its whole life, P2BB included, by test id. None when
    this CLI has no such command (older than the ab-tests skill's results commands)."""
    if not tests or not has(a.adapty, ['ab-tests', 'metrics', 'list']):
        return None
    calls = []
    for ty in ('paywall', 'flow'):
        ids = [x['ab_test_id'] for x in tests if x.get('type') == ty]
        if ids:
            calls.append(['ab-tests', 'metrics', 'list', '--app', a.app, '--type', ty, '--ids', ','.join(ids)])
    prefetch(a.adapty, calls)
    out = {}
    for args in calls:
        body, err = cli(a.adapty, args)
        if err:
            FAILED.append(f'ab-tests metrics list --type {args[args.index("--type") + 1]}: {err}')
            continue
        for row in body.get('data') or []:
            out[row.get('ab_test_id')] = {content_of(r): arm_numbers(r) for r in row.get('items') or []}
    return out


def around(tree, x):
    """The test's audience in a tree split by audience, and what that audience showed right before the test started
    and right after it stopped (metrics nodes, or None), and whether the test was the first thing it showed."""
    start, stop = moment(x['started_at']), moment(x['stopped_at'])
    for aud in nodes((tree or {}).get('data') or {}):
        kids = (aud.get('items') or []) if 'audience' in aud else []
        if not start or not stop or not any(test_of(c) == x['ab_test_id'] for c in kids):
            continue
        others = [c for c in kids if test_of(c) != x['ab_test_id'] and moment(c.get('started_at'))]

        def nearest(key, when):
            gaps = [(abs((moment(c[key]) - when).total_seconds()), i) for i, c in enumerate(others)
                    if c.get(key) and moment(c[key])]
            gaps = [g for g in gaps if g[0] <= NEAR]
            return others[min(gaps)[1]] if gaps else None
        first = not any(moment(c['started_at']) < start for c in others)
        return aud, nearest('stopped_at', start), nearest('started_at', stop), first
    return None, None, None, False


# P2BB's `probability_reason` codes (null while P2BB is a number). Every arm null: the first that holds names the
# cause; an arm without views beside arms with a P2BB is left out of the comparison. An unknown code gets NO_REASON.
REASONS = ('no_views', 'payers_exceed_viewers', 'other_arm_payers_exceed_viewers', 'one_viewed_arm', 'calculation_failed')
NO_REASON = 'the API gave a reason this read does not know'


def not_computed(rows, label):
    """Why P2BB is empty on every arm: from `probability_reason` when the API sends it, else guessed from the counts
    (an older API): fewer than two arms with viewers, an arm with more payers than viewers, or no number from the
    model. Payers are never more than purchases, so the guess names the second only where purchases outnumber viewers."""
    codes = [r.get('why') for r in rows]
    viewers = [r.get('viewers') or 0 for r in rows]
    seen = [r for r, v in zip(rows, viewers) if v]
    one = (f"only {label(seen[0]['id'])} had viewers" if len(seen) == 1 else 'only one arm had viewers') + \
        ', and P2BB needs two arms with viewers'
    if any(codes):
        code = next((c for c in REASONS if c in codes), None)
        over = next((r for r in rows if r.get('why') == 'payers_exceed_viewers'), None)
        return {'no_views': 'no arm had viewers', 'one_viewed_arm': one, 'calculation_failed': 'the model gave no number',
                'payers_exceed_viewers': f"{label(over['id']) if over else 'an arm'} has more payers than viewers "
                                         '(purchases came in where no view was logged)'}.get(
            'payers_exceed_viewers' if code == 'other_arm_payers_exceed_viewers' else code, NO_REASON)
    buys = [r.get('purchases') or 0 for r in rows]
    over = next((r for r, b, v in zip(rows, buys, viewers) if b > v), None)
    if over:
        more = (f"{label(over['id'])} has {'purchases and no viewers' if not over.get('viewers') else 'more purchases than viewers'}"
                ' (purchases came in where no view was logged)')
    if len(seen) < 2:
        return ('no arm had viewers' if not seen else one) + (f'; {more}' if over else '')
    return f'{more}, or the model gave no number' if over else 'the model gave no number'


def left_out(r, label):
    """An arm with P2BB empty beside arms that have one: it is left out of the comparison, not a failed test."""
    if r.get('why') == 'arm_without_views' or (not r.get('why') and not r.get('viewers')):
        return f"{label(r['id'])} had no viewers, so P2BB compares only the other arms"
    cause = {'calculation_failed': ' (the model gave no number for it)'}.get(r.get('why'), '')
    return f"{label(r['id'])} has no P2BB{cause}, so P2BB compares only the other arms"


def outcome(days, rows, ids, kept, before, label, missing):
    """A finished test's OUTCOME word and its sentence. The first that holds: too short; an arm's numbers not read;
    P2BB not computed (the ab-tests skill's "Results and the leader", 1-4); an arm under ENOUGH purchases; a tie at
    the top; a leader under CLEAR (not settled); then the leader against what the audience showed before the test
    and what it kept. The leader is the arm with the highest P2BB above 0. A read arm with P2BB null is the API's
    "not computed", never a failed read: a read that failed leaves the arm without numbers. P2BB null on some arms
    only leaves them out of the comparison: the rest is decided on the arms that have one, and an arm left out with
    viewers (P2BB failed for it) makes any lead not settled."""
    if days < 7:
        return 'SHORT', f'not a result: it ran {days} days, under a week'
    if not rows or not all(r.get('read') for r in rows):
        return 'NOT READ', f'its arms\' numbers were not read: {missing}; the dashboard\'s test page has them'
    buys = [r.get('purchases') or 0 for r in rows]
    if all(r.get('p2bb') is None for r in rows):
        return 'NOT COMPUTED', f'not a result: P2BB was not computed: {not_computed(rows, label)}'
    out = [r for r in rows if r.get('p2bb') is None]
    rows = [r for r in rows if r.get('p2bb') is not None]
    p = [r['p2bb'] for r in rows]
    note = ''.join(f'; {left_out(r, label)}' for r in out)
    if not any(p):  # an older API's "not computed"; a computed P2BB adds up to 100 over the arms
        return 'NOT COMPUTED', 'not a result: P2BB is 0 on every arm, so it was not computed'
    if not any(buys) and len(set(p)) == 1:
        return 'NOT COMPUTED', 'not a result: no arm had a purchase'
    few = min(out + rows, key=lambda r: r.get('purchases') or 0)
    if (few.get('purchases') or 0) < ENOUGH:
        lone = few in out and not few.get('viewers')
        return 'FEW', (f"not a result: {label(few['id'])} had {'no viewers and ' if lone else ''}"
                       f"{num(few.get('purchases') or 0)} purchases, under about {ENOUGH} in each arm"
                       + ('; P2BB compares only the other arms' if lone else note))
    top = max(p)
    if any(r.get('viewers') for r in out):
        lead = f'the arms compared are level at P2BB {top:.0f}%' if p.count(top) > 1 else \
            f'{label(rows[p.index(top)]["id"])} is ahead at P2BB {top:.0f}%'
        return 'NOT SETTLED', f'not settled: {lead}{note}; it rules nothing out'
    if p.count(top) > 1:
        return 'EVEN', f'no clear difference: the arms are level at P2BB {top:.0f}%{note}; it counts as a loss for the change'
    ahead = rows[p.index(top)]['id']
    if top < CLEAR:
        return 'NOT SETTLED', f'not settled: {label(ahead)} is ahead at P2BB {top:.0f}%{note}; it rules nothing out'
    said = f'{label(ahead)} came out ahead (P2BB {top:.0f}%{note})'
    if kept is None:
        return 'AHEAD', f'{said}; which arm the audience kept is not in the data'
    if kept != ahead:
        return 'UNCLEAR', f'{said}, but the audience kept {label(kept)}'
    if before == ahead:
        return 'HELD', f'the old version held: {said}, it was what the audience saw before the test, and they kept it'
    if before in ids:
        return 'WORKED', f'{said} over {label(before)}, the version the audience saw before the test, and they kept it'
    return 'AHEAD', f'{said} and they kept it; neither arm is known as the version the audience saw before'


def what_changed(rows, label):
    """What the arms differ in, as far as their products show: the kind of change a conclusion groups by."""
    sets = [tuple(r['products']) for r in rows]
    if not rows or not all(sets):
        return 'products not read', 'products: not in the data; the arms\' names or screens say what changed'
    if len(set(sets)) == 1:
        return 'same products', f"products: the same in every arm ({', '.join(sets[0])}): the arms differ in design, copy or screens"
    return 'other products', 'products differ: ' + '; '.join(f"{label(r['id'])} sells {', '.join(r['products'])}" for r in rows)


def past_test(x, arms, days, kept_now, tree, metrics, label):
    """Print what a finished test says: what its audience showed before and right after, what the arms differ in,
    each arm's purchases and P2BB, and its OUTCOME. Returns (kind of change, outcome word)."""
    flow = x.get('type') == 'flow'
    ids = [r.get('paywall_id') or r.get('flow_id') for r in arms]
    fmap = {k: r['flow_id'] for r in arms if r.get('flow_id') for k in (r.get('variation_id'), r.get('flow_name')) if k}

    def of(n):
        return content_of(n, fmap)
    aud, before, after, first = around(tree, x)
    tnode = next((c for c in (aud or {}).get('items') or [] if test_of(c) == x['ab_test_id']), {})
    tarms = {of(r): r for r in tnode.get('items') or [] if of(r)}
    read = (metrics or {}).get(x['ab_test_id']) or {}
    rows = []
    for cid in ids:
        r = {'id': cid, 'products': sorted({p.get('title') for p in nodes(tarms.get(cid) or {})
                                            if 'product_id' in p and p.get('title')}),
             'plans': {p.get('product_set') for p in nodes(tarms.get(cid) or {})
                       if 'product_id' in p and p.get('product_set') in PLAN_DAYS}}
        # read: the arm's P2BB was read, a number or null; a tree node without `probability` carries none
        if cid in read:
            src, got = read[cid], True
        elif flow and cid in tarms:
            src, got = arm_numbers(tarms[cid]), 'probability' in tarms[cid]
        else:
            src, got = {}, False
        r.update({k: src.get(k) for k in ('purchases', 'views', 'viewers', 'p2bb', 'why')}, read=got)
        rows.append(r)

    def shown(n):
        if n is None:
            return None
        if test_of(n):
            return f"A/B test {n.get('title') or n['ab_test'].get('title')!r}"
        cid = of(n)
        return (label(cid) if cid else repr(n.get('title'))) + (' (an arm)' if cid in ids else ' (neither arm)')
    before_id = of(before) if before is not None and not test_of(before) else None
    kept = kept_now
    if aud is None:
        print('      what that audience showed before and after the test: not in the data')
    else:
        print('      before the test that audience showed ' + (
            shown(before) if before is not None else 'nothing: the test was the first thing it showed' if first
            else 'something that stopped earlier, not right at the start'))
        if after is not None:
            print(f'      right after it stopped: {shown(after)}' + (', the one they kept' if of(after) in ids else ''))
            kept = of(after) if of(after) in ids and not test_of(after) else None
    kind, products = what_changed(rows, label)
    print(f'      {products}')
    def arm_said(r):
        if not r['read']:
            return f"{label(r['id'])} not read"
        p2bb = 'P2BB not computed' if r.get('p2bb') is None else f"P2BB {r['p2bb']:.0f}%"
        return f"{label(r['id'])} purchases {num(r.get('purchases') or 0)}, {p2bb}"
    if any(r['read'] for r in rows):
        print('      arms over the test\'s life: ' + '; '.join(arm_said(r) for r in rows))
    missing = ('the placement\'s metrics did not carry them' if flow else 'a paywall test\'s need a CLI with '
               '`ab-tests metrics`' if metrics is None else '`ab-tests metrics list` did not return every arm' if read
               else '`ab-tests metrics list` did not return this test')
    word, sentence = outcome(days, rows, ids, kept, before_id, label, missing)
    print(f'      OUTCOME {word}: {sentence}')
    plan_length_note(x, rows, word, label)
    return kind, word


def plan_length_note(x, rows, word, label):
    """When the arm ahead sells a longer plan than every other arm and its buyers have not yet had to renew: its
    buyers paid their whole period up front, so the result is not settled until they renew (this skill's caution)."""
    if word not in ('WORKED', 'HELD', 'AHEAD', 'UNCLEAR'):
        return
    ahead = max(rows, key=lambda r: r.get('p2bb') or 0)
    longest = {r['id']: max((PLAN_DAYS[p] for p in r['plans']), default=0) for r in rows}
    others = [longest[r['id']] for r in rows if r['id'] != ahead['id']]
    if not longest[ahead['id']] or not others or longest[ahead['id']] <= max(others):
        return
    by = dt.date.fromisoformat(x['stopped_at'][:10]) + dt.timedelta(days=longest[ahead['id']])
    if by <= dt.date.today():
        return
    plan = PLAN_WORD[max(ahead['plans'], key=PLAN_DAYS.get)]
    print(f"      PLAN LENGTHS DIFFER: {label(ahead['id'])} sells {'an' if plan[0] in 'aeiou' else 'a'} {plan} plan the other arm "
          f"does not, and its buyers paid for the whole period up front. Say it came out ahead during the test; whether "
          f"it earns more per buyer shows by {by.isoformat()}, once those buyers have had to renew. Until then it rules "
          f"nothing out, a hypothesis built on it says it is not settled, and a \"You:\" Next step asks to come back then.")


def history_summary(seen):
    """What the finished tests say together, by the kind of change; the conclusions are the agent's, by its rules."""
    if not seen:
        return
    print('\n## what the finished tests say, by what their arms differ in')
    for kind in ('same products', 'other products', 'products not read'):
        words = [w for k, w in seen if k == kind]
        if words:
            print(f'   {kind}: {len(words)} test{"" if len(words) == 1 else "s"}: ' + ', '.join(f'{words.count(w)} {w}' for w in OUTCOMES if w in words))


def ab_tests(a, names, auds, pid=None, cap=None):
    """Every paywall and flow A/B test of the app, or of one placement, in every state: its audience, its dates,
    its arms, and what that audience shows now. A finished test also says what its audience showed before and
    right after it, what the arms differ in, each arm's purchases and P2BB, and its OUTCOME."""
    where = f' on {names.get(pid, pid)}' if pid else ''
    print(f'\n## A/B tests{where}, paywall and flow, every state (tests across placements are listed after '
          'these, onboarding tests nowhere)')
    print('   A finished test ends on an OUTCOME; diagnosis.md, "Past tests", says what each means for '
          'the reply. Never call an arm "won": only the user names a winner. A live test\'s result is read with '
          '`ab-tests metrics total` through the ab-tests skill.')
    tests, failed = [], len(FAILED)
    kinds = [['--type', ty] + (['--placement', pid] if pid else []) for ty in ('paywall', 'flow')]
    prefetch(a.adapty, [list_args(a.app, 'ab-tests', 1, k) for k in kinds])
    for k in kinds:
        tests += every_page(a.adapty, a.app, 'ab-tests', k)
    if len(FAILED) > failed:
        print('   FAILED: the test list could not be read; read past tests from the sales below, and never write '
              'that no test ran')
    elif not tests:
        print('   none listed')
    if not tests:
        return tests
    # live first, then the ones that ran, newest first, then drafts
    order = {'live': 0, 'draft': 2}
    tests.sort(key=lambda x: x.get('started_at') or '', reverse=True)
    tests.sort(key=lambda x: order.get(x.get('state'), 1))
    # what an audience shows now speaks for the last test that ran on it, never an earlier one
    latest = {}
    for x in tests:
        key = ((x.get('placement') or {}).get('placement_id'), tuple(sorted(x.get('segment_ids') or [])))
        if x.get('state') not in ('live', 'draft') and x.get('started_at') and key not in latest:
            latest[key] = x.get('ab_test_id')
    shown = tests[:cap] if cap else tests
    prefetch(a.adapty, [['ab-tests', 'get', x.get('ab_test_id'), '--app', a.app] for x in shown])
    done = [x for x in shown if finished(x)]
    by_plc = {}
    for x in done:
        by_plc.setdefault(((x.get('placement') or {}).get('placement_id'), x.get('type')), []).append(x)
    hist = {k: history_args(a, k[0], k[1], v) for k, v in by_plc.items() if k[0]}
    prefetch(a.adapty, list(hist.values()))
    metrics = test_metrics(a, done)
    trees, seen = {}, []
    for k, args in hist.items():
        body, err = cli(a.adapty, args)
        if err:
            FAILED.append(f'placements metrics get (past tests on {names.get(k[0], k[0])}): {err}')
        trees[k] = body
    if done and metrics is None and any(x.get('type') == 'paywall' for x in done):
        print('   This CLI has no `ab-tests metrics`: a past paywall test\'s P2BB is not read (NOT READ below); a '
              'flow test\'s comes from its placement.')
    for x in shown:
        plc = x.get('placement') or {}
        segs = x.get('segment_ids')
        aud = ' + '.join(str(names.get(s, s)) for s in segs) if segs else ('All users' if segs == [] else 'no audience')
        start, stop = (x.get('started_at') or '')[:10], (x.get('stopped_at') or '')[:10]
        if start:
            days = ((dt.date.fromisoformat(stop) if stop else dt.date.today()) - dt.date.fromisoformat(start)).days
            when = f"{start}..{stop or 'now'}, {days} days" + (' SHORT: under a week, not a result' if stop and days < 7 else '')
        else:
            when = 'never started'
        print(f"   {x.get('state', ''):9} {x.get('type', ''):7} {x.get('title')!r} on {plc.get('title')!r} / {aud}: {when}")
        body, err = cli(a.adapty, ['ab-tests', 'get', x.get('ab_test_id'), '--app', a.app])
        if err:
            FAILED.append(f"ab-tests get {x.get('title')}: {err}")
            continue
        arms = (body.get('paywalls') or []) + (body.get('flows') or [])
        x['_arms'] = arms
        ids = {r.get('paywall_id') or r.get('flow_id') for r in arms}
        def arm(r):
            cid = r.get('paywall_id') or r.get('flow_id')
            name = r.get('paywall_title') or r.get('flow_name') or names.get(cid, cid)
            return f'{name!r}' + (f" as {r.get('title')!r}" if r.get('title') and r.get('title') != name else '')
        print('      arms: ' + ', '.join(f"{arm(r)} {r.get('weight')}%" for r in arms))
        key = (plc.get('placement_id'), tuple(sorted(segs or [])))
        kept_now = None
        if x.get('state') not in ('live', 'draft') and start and key[0] in auds:
            later = latest.get(key) != x.get('ab_test_id')
            now = next((y for y in auds[key[0]] if sorted(y.get('segment_ids') or []) == list(key[1])), None)
            if now is None:
                print('      that audience is no longer on the placement')
            elif now.get('ab_test_id') == x.get('ab_test_id'):
                pass
            elif now.get('content_type') == 'ab_test' or now.get('ab_test_id'):
                print(f"      that audience runs A/B test {now.get('ab_test_title') or now.get('ab_test_id')!r} now")
            else:
                cid = now.get('paywall_id') or now.get('flow_id')
                print(f"      that audience shows {names.get(cid, cid)!r} now" + (
                    ' (neither arm)' if cid not in ids else
                    ' (an arm; a later test ran on this audience)' if later else ' (an arm: the one they kept)'))
                kept_now = cid if cid in ids and not later else None
        if finished(x):
            titles = {(r.get('paywall_id') or r.get('flow_id')): repr(r.get('paywall_title') or r.get('flow_name')
                                                                       or names.get(r.get('paywall_id') or r.get('flow_id')))
                      for r in arms}
            seen.append(past_test(x, arms, days, kept_now, trees.get((plc.get('placement_id'), x.get('type'))),
                                  metrics, lambda cid: titles.get(cid) or repr(names.get(cid, cid))))
    if len(shown) < len(tests):
        print(f'   {len(tests) - len(shown)} more not shown: the oldest, and drafts')
    history_summary(seen)
    return tests


def cross_ab_tests(a, names, pid=None, cap=40):
    """Every test across several placements, or those of one placement, in every state: what each variant shows on
    each placement. No result: the CLI has none for these tests. Its arms come back under `_arms`, as ab_tests() does."""
    print('\n## A/B tests across several placements, paywall and flow, every state')
    if not has(a.adapty, ['cross-ab-tests', 'list']):
        print('   NOT READ: this CLI cannot list them. Name a running one from the audiences above, and never write '
              'that no such test ran')
        return []
    print('   The CLI has no results for these tests, so a finished one is NOT READ; the dashboard has them')
    tests, failed = [], len(FAILED)
    for ty in ('paywall', 'flow'):
        tests += every_page(a.adapty, a.app, 'cross-ab-tests', ['--type', ty] + (['--placement', pid] if pid else []))
    if len(FAILED) > failed:
        print('   FAILED: the list could not be read; never write that no such test ran')
    elif not tests:
        print('   none listed')
    tests.sort(key=lambda x: x.get('started_at') or '', reverse=True)
    tests.sort(key=lambda x: {'live': 0, 'draft': 2}.get(x.get('state'), 1))
    shown = tests[:cap]
    prefetch(a.adapty, [['cross-ab-tests', 'get', x.get('ab_test_id'), '--app', a.app] for x in shown])
    for x in shown:
        segs = x.get('segment_ids')
        aud = ' + '.join(str(names.get(s, s)) for s in segs) if segs else ('All users' if segs == [] else 'no audience')
        start, stop = (x.get('started_at') or '')[:10], (x.get('stopped_at') or '')[:10]
        when = f"{start}..{stop or 'now'}" if start else 'never started'
        places = ', '.join(repr(p.get('title')) for p in x.get('placements') or [])
        print(f"   {x.get('state', ''):9} {x.get('type', ''):7} {x.get('title')!r} on {places} / {aud}: {when}")
        body, err = cli(a.adapty, ['cross-ab-tests', 'get', x.get('ab_test_id'), '--app', a.app])
        if err:
            FAILED.append(f"cross-ab-tests get {x.get('title')}: {err}")
            continue
        x['_arms'] = []
        for v in body.get('variants') or []:
            arms = (v.get('paywalls') or []) + (v.get('flows') or [])
            x['_arms'] += arms
            print(f"      {v.get('title')!r} {v.get('weight')}%: " + ', '.join(
                f"{r.get('placement_title')!r} shows {r.get('paywall_title') or r.get('flow_name')!r}" for r in arms))
        if start and x.get('state') != 'live':
            print("      OUTCOME NOT READ: no command reads its results; the dashboard's test page has them")
    if len(shown) < len(tests):
        print(f'   {len(tests) - len(shown)} more not shown: the oldest, and drafts')
    return tests


def metric_chunks(a, topic, rows):
    """`flows metrics list` and `paywalls metrics list` take 50 ids a call."""
    return [[topic, 'metrics', 'list', '--app', a.app, '--ids', ','.join(r.get('id') for r in rows[i:i + 50])]
            for i in range(0, len(rows), 50)]


def shown_on(key, names, auds, tests):
    """Where each flow or paywall shows now: the placements of its audiences and the running tests it is an arm of."""
    where = {}
    for pid, aud in auds.items():
        for x in aud or []:
            if x.get(key):
                where.setdefault(x[key], []).append(str(names.get(pid, pid)))
    for x in tests:
        if x.get('state') == 'live':
            for r in x.get('_arms') or []:
                if r.get(key):
                    where.setdefault(r[key], []).append(f"running test {x.get('title')!r}")
    return where


def lifetime(a, topic, rows, key):
    """The lifetime metrics row of each flow or paywall by id, or None when they could not be read."""
    out = {}
    chunks = metric_chunks(a, topic, rows)
    prefetch(a.adapty, chunks)
    for args in chunks:
        body, err = cli(a.adapty, args)
        if err:
            print(f'\n## {topic}: FAILED: {err}')
            FAILED.append(f'{topic} metrics list: {err}')
            return None
        out.update({r.get(key): r for r in body.get('data') or []})
    return out


def flows_reach(a, names, flows, auds, tests):
    """Every flow's lifetime viewers and purchases, and where it shows now: a flow on no placement that
    users started ran before; one nobody started never reached users, so it was not tried."""
    if not flows:
        return
    where = shown_on('flow_id', names, auds, tests)
    rows = lifetime(a, 'flows', flows, 'flow_id')
    if rows is None:
        return
    print('\n## flows: lifetime viewers and purchases, and where each shows now')
    for f in sorted(flows, key=lambda f: -((rows.get(f.get('id')) or {}).get('unique_profiles_views') or 0)):
        r = rows.get(f.get('id')) or {}
        v = r.get('unique_profiles_views') or 0
        fin = f"{100 * (r.get('total_uniq_completions') or 0) / v:.0f}%" if v else '-'
        print(f"   {str(f.get('name') or f.get('id'))[:44]:44} {str(f.get('status') or ''):10} viewers {num(v):>7}  finished "
              f"{fin:>4}  purchases {num(r.get('purchases') or 0):>6}  on {', '.join(where.get(f.get('id'), [])) or 'no placement'}")


def paywalls_reach(a, names, paywalls, auds, tests, cap=60):
    """Every paywall that users saw or a placement shows, with lifetime viewers and purchases: a paywall on no
    placement that users saw ran before; one nobody saw never reached users, so it was not tried. An app can hold
    hundreds, so the rest are counted."""
    if not paywalls:
        return
    where = shown_on('paywall_id', names, auds, tests)
    rows = lifetime(a, 'paywalls', paywalls, 'paywall_id')
    if rows is None:
        return

    def viewers(p):
        return (rows.get(p.get('id')) or {}).get('unique_profiles_views') or 0
    seen = sorted((p for p in paywalls if viewers(p) or p.get('id') in where), key=lambda p: -viewers(p))
    print('\n## paywalls: lifetime viewers and purchases, and where each shows now')
    for p in seen[:cap]:
        r = rows.get(p.get('id')) or {}
        print(f"   {str(p.get('title'))[:44]:44} viewers {num(viewers(p)):>7}  purchases {num(r.get('purchases') or 0):>6}"
              f"  on {', '.join(where.get(p.get('id'), [])) or 'no placement'}")
    if len(seen) > cap:
        print(f'   {len(seen) - cap} more with fewer viewers')
    if len(paywalls) > len(seen):
        print(f'   {len(paywalls) - len(seen)} more on no placement that no user ever saw: they never reached users')


def node_level(n):
    """What a node of a metrics tree is. A flow tree names it in `level`; no node of a paywall tree has one, so the
    node's keys say: a store or country row has only a title."""
    if n.get('level'):
        return n['level']
    if 'product_id' in n:
        return 'product'
    if 'audience' in n:
        return 'audience'
    if 'ab_test' in n:
        return 'test'
    if 'weight' in n:
        return 'arm'
    return 'paywall' if 'paywall' in n else 'segment'


def placement_metrics(a, pid, kind, f, t, test=None):
    """The dashboard's metrics of a flow or paywall placement in one call: each audience, A/B test arm and store,
    with viewers, on a flow the share who finish it, purchases, trials, revenue per viewer and purchases by product.
    Also flags an arm that sells in a store its name excludes. Returns None when it could not be read."""
    args = ['placements', 'metrics', 'get', pid, '--app', a.app, '--type', kind, '--based-on', 'audience',
            '--group-by', 'store', '--date-from', f, '--date-to', t, '--date-type', 'purchase_date']
    print(f"\n## arms of the running A/B test {test!r} since it started, {f} .. {t}" if test else
          f'\n## {kind} metrics of this placement by audience, A/B test arm and store, {f} .. {t}')
    print('   adapty ' + ' '.join(args))
    body, err = cli(a.adapty, args)
    if err:
        print(f'   FAILED: {err}')
        FAILED.append(f'placements metrics get: {err}')
        return None
    flow = kind == 'flow'
    print(('   viewers: unique users who started the flow, the count view -> paid starts from. finished: the share of '
           'them who reached its last screen.' if flow else
           '   viewers: unique users who saw the paywall. A paywall or test marked inactive, completed or archived ran '
           'on that audience earlier.')
          + ' Revenue here counts renewals too, so it is never a hypothesis\'s base: that is first-payment revenue. '
          'A running test\'s arms show how far each is from about 200 purchases, never which one wins.')
    print(f"   {'':56} {'viewers':>8} {'finished' if flow else '':>8} {'purchases':>9} {'trials':>7} {'rev/viewer':>10}")

    def walk(n, depth, path):
        lv = node_level(n) if depth else 'total'
        kids = n.get('items') or []

        def count(key):
            # a paywall test's arm row comes back empty here, so this view adds its store rows; someone on both stores
            # counts twice, and `paywall_test_arms` has the exact numbers. Never the product rows: they repeat the viewers
            return n.get(key) or (sum(c.get(key) or 0 for c in kids) if lv == 'arm' else 0)
        v = count('unique_profiles_views')
        if lv in ('screen', 'product', 'period') or (lv == 'segment' and not v and not n.get('purchases')):
            return
        fin = '' if not flow else f"{100 * (n.get('total_uniq_completions') or 0) / v:.0f}%" if v else '-'
        state = n.get('state') if n.get('state') != 'live' else None
        name = ('  ' * depth + ' '.join(str(x) for x in (lv, state, n.get('title')) if x))[:56]
        print(f"   {name:56} {num(v):>8} {fin:>8} {num(count('purchases')):>9} {num(count('trials')):>7} "
              f"{count('revenue') / v if v else 0:>10.2f}")
        prods = {}
        for p in [k for s in kids if node_level(s) == 'screen' for k in s.get('items') or []] + kids:
            if node_level(p) == 'product' and p.get('purchases'):
                prods[p.get('title')] = prods.get(p.get('title'), 0) + p['purchases']
        if prods:
            print('   ' + '  ' * (depth + 1) + 'purchases by product: '
                  + ', '.join(f'{k} {num(c)}' for k, c in sorted(prods.items(), key=lambda x: -x[1])))
        if lv == 'segment' and n.get('purchases'):
            arm = ' / '.join(path[1:])
            named = other_platform(arm, n.get('title'))
            if named:
                print(f'   NOTE: "{arm}" names {PLATFORM[named]} but sold {num(n["purchases"])} in {n.get("title")}. '
                      'Say so; it may be shown to users it was not meant for.')
        for c in kids:
            walk(c, depth + 1, path + [str(n.get('title') or '')])
    walk(body.get('data') or {}, 0, [])
    return body


def paywall_test_arms(a, pid, f, t, test):
    """Each arm of a running paywall test, since it started. Split by paywall, the test's row under a paywall holds
    that arm's own numbers; split by audience, the arm row comes back empty."""
    args = ['placements', 'metrics', 'get', pid, '--app', a.app, '--type', 'paywall', '--based-on', 'paywall',
            '--group-by', 'store', '--date-from', f, '--date-to', t, '--date-type', 'purchase_date']
    print(f'\n## arms of the running A/B test {test!r} since it started, {f} .. {t}')
    print('   adapty ' + ' '.join(args))
    body, err = cli(a.adapty, args)
    if err:
        print(f'   FAILED: {err}')
        FAILED.append(f'placements metrics get: {err}')
        return
    print('   viewers: unique users who saw that arm; someone who saw both counts in each, so the arms add up to more '
          'than the whole test: give the whole test\'s row as its total. Say how far each arm is from about 200 '
          'purchases, never which one wins.')
    print(f"   {'':56} {'viewers':>8} {'purchases':>9} {'trials':>7} {'rev/viewer':>10}")

    def rows(n):
        if n.get('state') == 'live' and n.get('title') == test and 'ab_test' in n:
            yield n
        for c in n.get('items') or []:
            yield from rows(c)
    def line(title, n):
        v = n.get('unique_profiles_views') or 0
        print(f"   {str(title)[:56]:56} {num(v):>8} {num(n.get('purchases') or 0):>9} "
              f"{num(n.get('trials') or 0):>7} {(n.get('revenue') or 0) / v if v else 0:>10.2f}")
    for pw in (body.get('data') or {}).get('items') or []:
        for n in rows(pw):
            line(pw.get('title'), n)
    # split by audience, the test's own row counts each user once
    i = args.index('--based-on') + 1
    whole, err = cli(a.adapty, args[:i] + ['audience'] + args[i + 1:])
    if err:
        print(f'   the whole test\'s total could not be read: {err}')
        return
    for n in rows((whole or {}).get('data') or {}):
        line('whole test', n)


def placement_reads(a, pid, f, t):
    """The analytics reads of one placement that wait on no other read, in the order they print."""
    flt = [f'placement_id={pid}']
    wf = (dt.date.fromisoformat(t) - dt.timedelta(days=27)).isoformat()
    reads = [chart('revenue', f, t, 'store', filters=flt), chart('subscriptions_new', wf, t, gran='week', filters=flt),
             chart('trials_new', wf, t, gran='week', filters=flt),
             chart('subscriptions_new', f, t, 'store_product_id', filters=flt)]
    reads += [chart('subscriptions_new', f, t, gb, filters=flt) for gb in ('paywall_id', 'flow_id')]
    return [r + ['--app', a.app] for r in reads + [['analytics', 'values', '--dimension', 'store']]]


def placement(a, pid, names):
    f, t = window(a.months, a.to)
    flt = [f'placement_id={pid}']
    print(f'# placement {names.get(pid, pid)} ({pid}), {f} .. {t} (the last full month is marked *)')
    print(f"\n## audiences of {names.get(pid, pid)}, lowest priority first")
    print('   A/B tests: a running one shows below as "A/B test <title>"; name it. None below means none runs now. '
          'Past tests are in "A/B tests" below.')
    aud = print_audiences(a.adapty, a.app, pid, names)
    tests = ab_tests(a, names, {pid: aud}, pid=pid) or []
    cross_ab_tests(a, names, pid=pid)
    kind = ('flow' if any(x.get('flow_id') or str(x.get('content_type') or '').startswith('flow') for x in aud) else
            'paywall' if any(x.get('paywall_id') or x.get('content_type') in ('paywall', 'ab_test', 'cross_ab_test')
                             for x in aud) else None)

    def R(title, args, conv=False):
        return read(a.adapty, a.app, title, args, names, conv)
    store_segs = R('revenue on this placement by store', chart('revenue', f, t, 'store', filters=flt))
    # a store's filter value comes from `analytics values`, never from the group's key
    sval = {s.get('key'): store_value(a, s.get('key'), s.get('title')) for s in store_segs if not s.get('is_total')}
    rev = sum(s.get('value') or 0 for s in store_segs if not s.get('is_total'))
    stores = [sval.get(s.get('key')) for s in sorted((s for s in store_segs if not s.get('is_total')), key=lambda s: -(s.get('value') or 0))
              if sval.get(s.get('key')) and rev and (s.get('value') or 0) >= 0.15 * rev] or [None]
    wf = (dt.date.fromisoformat(t) - dt.timedelta(days=27)).isoformat()
    R('new subscriptions per week on this placement, the last 4 weeks (the count a Time line uses)',
      chart('subscriptions_new', wf, t, gran='week', filters=flt))
    R('new trials per week on this placement, the last 4 weeks', chart('trials_new', wf, t, gran='week', filters=flt))
    products = R('new subscriptions on this placement by product', chart('subscriptions_new', f, t, 'store_product_id', filters=flt))
    contents = []
    for gb in ('paywall_id', 'flow_id'):
        segs = R(f'new subscriptions on this placement by {gb}, every one that sold', chart('subscriptions_new', f, t, gb, filters=flt))
        if any(not s.get('is_total') and s.get('key') not in (None, NO_DATA) and s.get('value') for s in segs):
            contents.append((gb, segs))
    tree = placement_metrics(a, pid, kind, f, t) if kind else None
    # over the window an arm holds what its audience sold before the test too, so arms are read from the start
    for x in tests if tree is not None else []:
        if x.get('state') == 'live' and x.get('type') == kind and x.get('started_at'):
            arms = placement_metrics if kind == 'flow' else lambda a, p, _, f, t, test: paywall_test_arms(a, p, f, t, test)
            arms(a, pid, kind, x['started_at'][:10], dt.date.today().isoformat(), test=x.get('title'))
    # the same per store: a paywall can sell in one store only, or sell in the other platform's store than the one
    # its name names; the store is the one these sales were read in
    every_store = [(sval[s.get('key')], s.get('title')) for s in store_segs
                   if not s.get('is_total') and sval.get(s.get('key'))][:3]
    by_store = [(gb, sv, title) for gb, _ in contents if not (gb == f'{kind}_id' and tree is not None)
                for sv, title in every_store]
    prefetch(a.adapty, [chart('subscriptions_new', f, t, gb, filters=flt + [f'store={sv}']) + ['--app', a.app]
                        for gb, sv, _ in by_store])
    for gb, sv, title in by_store:
        segs = R(f'new subscriptions on this placement by {gb}, store {title}',
                 chart('subscriptions_new', f, t, gb, filters=flt + [f'store={sv}']))
        for s in segs:
            name = str(names.get(s.get('key')) or s.get('title') or '')
            named = other_platform(name, sv)
            if s.get('is_total') or not s.get('value') or not named:
                continue
            months = [f"{label(p.get('x'))[:7]} {p.get('value')}" for p in s.get('values') or [] if p.get('value')]
            print(f'   NOTE: "{name}" names {PLATFORM[named]} but sold {num(s.get("value"))} in {title}: '
                  + ', '.join(months) + '. Say so; it may be shown to users it was not meant for.')

    def view_paid(filters):
        return conversion('view-paid', f, t, filters=filters) + ['--app', a.app]

    def conv_read(title, filters):
        b, e = cli(a.adapty, view_paid(filters))
        return series(show(title, ' '.join(conversion('view-paid', f, t, filters=filters)), b, e, names, True))
    for gb, segs in contents:
        total = next((s for s in segs if s.get('is_total')), None)
        tv = [p.get('value') or 0 for p in (total or {}).get('values') or []]
        months = [label(p.get('x'))[:7] for p in (total or {}).get('values') or []]
        sh = {s['key']: [(p.get('value') or 0) / y if y else 0 for p, y in zip(s.get('values') or [], tv)]
              for s in segs if not s.get('is_total') and s.get('key') not in (None, NO_DATA)}
        big = sorted((k for k, v in sh.items() if max(v or [0]) >= 0.05), key=lambda k: -max(sh[k]))[:8]
        pairs = [(o, n) for o in big if max(sh[o]) >= 0.3 and sh[o][-1] < 0.1
                 for n in big if n != o and sh[n][0] < 0.1 and sh[n][-1] >= 0.3]
        # every paywall that sold in the main store; in the other stores, only the ones in a switch
        for i, store in enumerate(stores):
            sflt = flt + ([f'store={store}'] if store else [])
            keys = big if i == 0 else sorted({k for pair in pairs for k in pair})
            if i and not keys:
                continue
            prefetch(a.adapty, [view_paid(sflt)] + [view_paid(sflt + [f'{gb}={k}']) for k in keys])
            whole = conv_read(f'view-paid on this placement, store {store or "all"}', sflt)
            conv = {k: conv_read(f'view-paid of {names.get(k, k)}, store {store or "all"}', sflt + [f'{gb}={k}'])
                    for k in keys}
            for old, new in pairs:
                switch_report(names, months, sh, conv, whole, old, new, products, store)


EVERY = re.compile(
    r'\b(every|all)\s+(\w+\s+)?(country|countries|store|stores|market|markets|channel|channels|placement|'
    r'placements|paywall|paywalls|platform|platforms|version|versions|segment|segments)\b|\beverywhere\b|'
    r'\bacross the board\b|\b(во всех|по всем|в каждой|в каждом|каждой|каждом|везде|повсюду|все страны|всех стран)\b',
    re.I)
TIMING = re.compile(
    r'\b(when|after|since|right after|the (week|day|month)|coincid\w*)\b.*\b(switch\w*|'
    r'launch\w*|went live|started(?! a trial| trials)|changed|moved|replaced|released|turned on|rolled out|stopped|disappeared|'
    r'went away|ended|turned off|dropped out)\b|'
    r'(когда|после того как|с тех пор как|совпал\w*|в ту (же )?неделю|в тот (же )?день|сразу после).*'
    r'(переключ|запуст|выш(ел|ла|ли)|выкат|смен|поменя|замен|включ|начал|стартова|перестал|пропал|исчез|'
    r'прекрати|закончи|отключ|убрал)',
    re.I)
DROP = re.compile(r'revenue (fell|dropped|declined|is falling)|less money|(выручк\w*|денег|деньги)[^.]{0,40}'
                  r'(упал|снизил|просел|стало меньше|пада|уход)', re.I)
# the split counts only with a dollar figure beside each side
MONEY = r'[-−+]?\$\s?\d[\d.,]*\s?[kKmM]?'
VERDICT = re.compile(r"nothing(?: in [^.]{0,40})? (?:is|'s) broken|\b(?:is|looks|stays) (?:healthy|steady|in good shape)\b|"
                     r'\bhealthy\b[^.]{0,20}\b(?:business|app)\b', re.I)
FIRST = re.compile(rf'(first[- ]payments?|перв\w* (платеж|оплат)\w*)[^.\n]{{0,60}}{MONEY}|{MONEY}[^.\n]{{0,60}}'
                   rf'(first[- ]payments?|перв\w* (платеж|оплат))', re.I)
RENEW = re.compile(rf'(renewals?|продлени\w*)[^.\n]{{0,60}}{MONEY}|{MONEY}[^.\n]{{0,60}}(renewals?|продлени)', re.I)


HYP = re.compile(r'^\*\*(?:Hypothesis|Гипотеза)\s*(\d+)', re.M | re.I)
STAKE = re.compile(r'(at stake|на кону|под угрозой|puts? [^.\n]{0,40}at stake)', re.I)
AMOUNT = re.compile(r'\$\s?([\d.,]+)\s?([kKmMкК]?)(?:\s?[–-]\s?\$?([\d.,]+)\s?([kKmMкК]?))?')


def dollars(num_s, unit):
    v = float(num_s.replace(',', '').replace(' ', '') or 0)
    return v * (1e3 if unit.lower() in ('k', 'к') else 1e6 if unit.lower() == 'm' else 1)


def stakes(text):
    """The money at stake each hypothesis names, in the order the reply gives them: the largest amount in the
    sentence that says "at stake" (the upper end of a range)."""
    marks = list(HYP.finditer(text))
    out = []
    for i, m in enumerate(marks):
        block = text[m.start():marks[i + 1].start() if i + 1 < len(marks) else len(text)]
        best = None
        # the Expected line carries the money in the skill's format; "at stake" sentences when there is none
        expected = [l for l in block.split('\n') if re.match(r'\s*-\s*\**\s*(Expected|Ожида)', l, re.I)]
        for sent in expected or re.split(r'(?<=[.!?])\s+|\n', block):
            if expected or STAKE.search(sent):
                for a in AMOUNT.finditer(sent):
                    hi = dollars(a.group(3), a.group(4) or a.group(2)) if a.group(3) else dollars(a.group(1), a.group(2))
                    best = max(best or 0, hi)
        out.append((m.group(1), best))
    return out


def check_reply(path):
    """Flag the sentences of a draft reply that make a claim the reads rarely back on their own."""
    text = open(path).read() if path else sys.stdin.read()
    # questions to the user claim nothing
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+|\n+', text) if s.strip() and not s.strip().endswith('?')]
    found = 0
    for s in sentences:
        if EVERY.search(s):
            found += 1
            print(f'CHECK every: "{s[:220]}"\n   Name the groups you read, each with its number. If you did not read '
                  'every group, say which ones you read instead of "every".')
        if TIMING.search(s):
            found += 1
            print(f'CHECK timing: "{s[:220]}"\n   A cause from timing needs both dates from reads at the same grain: '
                  'the week (or day) the change acted and the week the rate moved. If you have not read when the '
                  'change happened, say you cannot tell when it changed, or drop the link.')
    st = [(n, v) for n, v in stakes(text) if v]
    for (n0, v0), (n1, v1) in zip(st, st[1:]):
        if v1 > v0:
            found += 1
            print(f'CHECK order: hypothesis {n1} puts ${num(v1)} a month at stake, hypothesis {n0} only ${num(v0)}. '
                  'Order the hypotheses by money at stake, or say in the reply why the smaller one comes first '
                  '(a running test, a breakage to fix first).')
    # an audit (it carries hypotheses) opens with the costliest part: a rate or share against its yardstick and
    # the dollars a month, never a verdict on the whole app
    bold = re.search(r'\*\*(.+?)\*\*', text, re.S)
    if (bold and not re.match(r'(Hypothesis|Suggested|Next steps)', bold.group(1))
            and re.search(r'Hypothesis 1|Suggested hypotheses|^\|\s*Part\s*\|', text, re.M)):
        b = bold.group(1)
        missing = [w for w, ok in (('a dollar amount', re.search(MONEY, b)),
                                   ('a rate or share (a %)', re.search(r'\d%|\d+(\.\d+)?\s?x\b|\bper (100|1,?000)\b|'
                                                             r'\b(half|a (fifth|third|quarter)|twice|\d+ times)\b', b, re.I)),
                                   ('the yardstick it is set against (against, below, under, than, the median)',
                                    re.search(r'\b(against|below|above|under|over|than|median|market|compared|versus|vs|but only|while)\b|'
                                              r'\bit.s \d|\bas (often|much|many) as\b', b, re.I)
                                    or len(re.findall(r'\d%', b)) >= 2))
                   if not ok]
        sells = re.search(r'\b(A/B|tests?|testing|hypothes[ie]s)\b', b, re.I)
        if VERDICT.search(b) or missing or sells:
            found += 1
            print(f'CHECK opening: "{b[:220]}"\n   An audit\'s bold answer opens with the part that costs most: its '
                  'rate or share against its yardstick, and the dollars a month at stake'
                  + (f' (missing: {", ".join(missing)})' if missing else '')
                  + ('; "nothing is broken" or "healthy" goes in the sentence after it' if VERDICT.search(b) else '')
                  + ('; say what the numbers show about their money, and leave the test for Suggested hypotheses'
                     if sells else '')
                  + '. A setting the user chose (one language, one price) explains the number after it.')
    if DROP.search(text) and not (FIRST.search(text) and RENEW.search(text)):
        found += 1
        print('CHECK split: the reply says revenue fell but does not give both sides in dollars, first payments and '
              'renewals. Give the split '
              'from read 1 before any cause.')
    print(f'{found} line(s) to check' if found else 'no lines to check')


# The hypothesis backlog (`hypotheses list`). A row's `phase` is its state, except that an accepted row follows its A/B
# test (test_draft, testing, ended) or its live audience (applied). The server calls two rows the same change when
# placement, subject and type agree, and refuses a second one while the first is open (proposed or accepted); it never
# looks at the products, so two countries' price moves on one screen look like one change to it.
OPEN = ('proposed', 'accepted')
BUCKET = {'won': 'tested', 'lost': 'tested', 'inconclusive': 'tested', 'ended': 'tested', 'testing': 'testing',
          'proposed': 'backlog', 'accepted': 'backlog', 'test_draft': 'backlog', 'applied': 'live',
          'dismissed': 'dismissed'}
RANK = ('testing', 'backlog', 'live', 'tested', 'dismissed')   # the bucket said when one change has several rows
PRODUCT_TYPES = ('new_duration', 'remove_duration', 'duration_swap', 'trial', 'trial_length_change',
                 'trial_restructure', 'price_change')
STORE_PRODUCT_TYPES = ('trial', 'trial_length_change', 'trial_restructure', 'price_change')
FRESH = ('fresh', 'not_applicable', '', None)


def change_key(h):
    s = h.get('subject') or {}
    return (h.get('placement_id'), s.get('type'), s.get('flow_id'), s.get('flow_screen_id'), s.get('segment_id'),
            h.get('type'))


def products_key(h):
    return sorted(tuple('' if v is None else str(v) for v in (p.get('duration_type'), p.get('trial_duration'),
                                                               p.get('country')))
                  for p in h.get('products') or [])


def match(draft, rows):
    """What the backlog already holds of a draft: (bucket, row). A product change matches only a row with the same
    products; one that differs only in products while a row of that change is open needs `force` to be saved."""
    same = [r for r in rows if change_key(r) == change_key(draft)]
    if (draft.get('type') or '').split(':')[-1] in PRODUCT_TYPES:
        exact = [r for r in same if products_key(r) == products_key(draft)]
        if not exact:
            blocking = next((r for r in same if r.get('state') in OPEN), None)
            return ('force', blocking) if blocking else ('new', None)
        same = exact
    if not same:
        return 'new', None
    saved = [r for r in same if not r.get('_batch')]
    if not saved:
        return 'batch', same[0]
    return min(((BUCKET.get(r.get('phase') or r.get('state'), 'backlog'), r) for r in saved),
               key=lambda x: RANK.index(x[0]))


def match_all(drafts, rows):
    """`match` for each draft of one batch: the server saves a batch one item at a time, so each draft also meets
    the drafts before it, as open rows. A draft that meets only an earlier draft is `batch`, never `backlog`."""
    out, seen = [], list(rows)
    for d in drafts:
        out.append(match(d, seen))
        seen.append(dict(d, state='proposed', phase='proposed', _batch=True))
    return out


def due(rows, audiences_of):
    """The rows a returning session acts on, as (what, row): `ask-result` (a test stopped without one, or a result the
    server suggests), `read-test` (a test running), `live-check` (an accepted flow change put live without a test: a
    regular audience of its placement shows its variant flow, or an audience split accepted live), `stale` (a flow, version or placement it names is
    gone). `audiences_of` maps a placement id to its `placements get` audiences."""
    out = []
    for h in rows:
        phase = h.get('phase') or h.get('state')
        live = {x.get('flow_id') for x in audiences_of.get(h.get('placement_id')) or []
                if x.get('content_type') != 'ab_test' and not x.get('ab_test_id')}
        if h.get('suggested_result') or phase == 'ended':
            out.append(('ask-result', h))
        elif phase == 'testing':
            out.append(('read-test', h))
        elif phase == 'applied' or (phase == 'accepted' and not h.get('ab_test_id')
                                    and h.get('variant_flow_id') in live):
            out.append(('live-check', h))
        elif h.get('state') in OPEN and h.get('stale') not in FRESH:
            out.append(('stale', h))
    return out


# What the server takes in a create body: the `adapty` types and the subjects each takes,
# the metrics, and the text limits. Any other namespace is the app's own and only has to match the form.
SERVER_TYPES = {'adapty:flow_design': ('flow', 'flow_screen'), 'adapty:audience_split': ('audience',),
                **{f'adapty:{t}': ('flow_screen',) for t in PRODUCT_TYPES}}
METRICS = ('arpu', 'cr_to_purchase', 'ltv', 'cr_to_paid', 'cr_to_trial', 'refund_rate', 'day_1_retention')
LIMITS = (('title', 80), ('rationale', 1200), ('action', 700))
OWN_TYPES = ('growth_advisor:follow_up_offer', 'growth_advisor:seasonal', 'growth_advisor:new_placement',
             'growth_advisor:commitment')   # levers.md, "Saved as": the only types of our own
TYPE_FORM = re.compile(r'^[a-z][a-z0-9_]{0,31}:[a-z][a-z0-9_]{0,63}$')


def check_drafts(drafts):
    """What the server would refuse in each draft, as sentences to fix before `hypotheses create`."""
    out = []
    for i, d in enumerate(drafts, 1):
        name = f"draft {i} ({(d.get('title') or '')[:40]})"
        for field, most in LIMITS:
            if len(d.get(field) or '') > most:
                out.append(f'{name}: the {field} has {len(d[field])} characters, the server takes {most}; shorten it')
        kind, subj = d.get('type') or '', (d.get('subject') or {}).get('type')
        if subj == 'paywall':
            out.append(f'{name}: Adapty keeps paywall hypotheses read only, so a change to a legacy or custom paywall '
                       'is not saved; keep it in the reply')
            continue
        name_only = kind.split(':')[-1]
        if name_only in PRODUCT_TYPES and not d.get('products'):
            out.append(f'{name}: {kind} needs the full target product set of the screen: every product the screen '
                       'shows after the change')
        if any(p.get('store_product_id') for p in d.get('products') or []) and kind.startswith('adapty:') \
                and name_only not in STORE_PRODUCT_TYPES:
            out.append(f'{name}: store_product_id goes only on a price change or a trial; name the product by its '
                       'product_id')
        if not TYPE_FORM.match(kind):
            out.append(f'{name}: type "{kind}" is not namespace:name in lower case')
        elif not kind.startswith('adapty:') and kind not in OWN_TYPES \
                and f'adapty:{kind.split(":")[1]}' not in SERVER_TYPES:
            out.append(f'{name}: type {kind} is not in levers.md "Saved as"; use the type that column gives')
        elif kind.startswith('adapty:') and kind not in SERVER_TYPES:
            out.append(f'{name}: the server has no type {kind}; use growth_advisor:{kind.split(":")[1]}')
        elif kind in SERVER_TYPES and subj not in SERVER_TYPES[kind]:
            out.append(f'{name}: {kind} takes a {" or ".join(SERVER_TYPES[kind])} subject, not {subj}')
        elif (not kind.startswith('adapty:') and f'adapty:{kind.split(":")[1]}' in SERVER_TYPES
              and subj in SERVER_TYPES[f'adapty:{kind.split(":")[1]}']):
            out.append(f'{name}: use the server\'s own type adapty:{kind.split(":")[1]} instead of {kind}')
        exp = d.get('expected') or {}
        trio = [exp.get(k) for k in ('metric', 'low_pct', 'high_pct')]
        if any(v is None for v in trio) and any(v is not None for v in trio):
            out.append(f'{name}: expected metric, low_pct and high_pct go together or not at all')
        for m in [exp.get('metric')] + list(d.get('metrics_impact') or []):
            if m is not None and m not in METRICS:
                out.append(f'{name}: metric "{m}" is not one the server knows ({", ".join(METRICS)})')
    return out


def mint_ids(path):
    """Give each draft without one a `hypothesis_id` and write the file back: a create sent again with the same id
    and payload replays the stored row instead of saving a second one."""
    import uuid
    data = json.load(open(path))
    items = data.get('hypotheses', data) if isinstance(data, dict) else data
    for d in items if isinstance(items, list) else [items]:
        d.setdefault('hypothesis_id', str(uuid.uuid4()))
    with open(path, 'w') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return items if isinstance(items, list) else [items]


def backlog_rows(adapty, app, placements):
    return every_page(adapty, app, 'hypotheses', [w for p in placements for w in ('--placement', p)])


DUE_WORDS = {
    'ask-result': 'its A/B test stopped without a result: show what `ab-tests metrics` says, ask the user, then '
                  '`hypotheses resolve --result`',
    'read-test': 'its A/B test runs: read `ab-tests metrics` and offer the stop through `ab-tests` once the leader '
                 'rules settle',
    'live-check': 'put live without a test: compare before and after (reads.py placement), then resolve on the '
                  "user's word",
    'stale': 'what it names is gone or changed: tell the user and offer to dismiss it',
}
SAY = {
    'new': 'new: suggest it',
    'force': 'new, but an open hypothesis of the same change, saved or earlier in this file, differs only in '
             'products: save it with "force": true',
    'batch': 'new, but an earlier draft in this file is the same change to the server (same placement, subject and '
             'type), so the server refuses this one without force: the same idea twice, keep one; a different idea, '
             'save it with "force": true',
    'tested': 'tested: do not suggest it again; its next rung can take its place (levers.md, "Next rung")',
    'testing': 'its A/B test runs now: remind the user, do not suggest it',
    'backlog': 'in the backlog: remind the user only if its Why still holds in this month\'s numbers; otherwise offer '
               'to dismiss it',
    'live': 'already live: do not suggest it',
    'dismissed': 'dismissed: do not suggest it unless the numbers changed since',
}


def say(bucket, r):
    """What to do with a draft the backlog already holds; a dismissed one carries the user's reason."""
    text = SAY[bucket]
    if bucket == 'dismissed':
        reason = (r or {}).get('dismiss_reason')
        text += f'. Reason given: "{reason}"' if reason else '. No reason was given'
    return text


def backlog(a):
    rows = backlog_rows(a.adapty, a.app, a.placement)
    if FAILED:
        return
    own = [r for r in rows if not r.get('is_projected')]
    print(f'## backlog: {len(own)} hypotheses on {len(a.placement)} placement(s)')
    for r in own:
        test = f", test {r['ab_test_id']}" if r.get('ab_test_id') else ''
        print(f"   {r.get('phase') or r.get('state'):12} {r.get('type'):28} {r.get('title')}  "
              f"[{r.get('hypothesis_id')}{test}]")
    if not own:
        print('   empty: the reply explains what the backlog gives the user, once')
    auds = {}
    for pid in a.placement:
        body, err = cli(a.adapty, ['placements', 'get', pid, '--app', a.app])
        auds[pid] = audiences(body) if not err else []
    todo = due(own, auds)
    print('\n## due' + ('' if todo else ': nothing'))
    for what, r in todo:
        print(f"   {r.get('title')} [{r.get('hypothesis_id')}]: {DUE_WORDS[what]}")
    if a.drafts:
        drafts = mint_ids(a.drafts)
        for p in check_drafts(drafts):
            print('CHECK ' + p)
        print('\n## drafts against the backlog')
        for i, (d, (bucket, r)) in enumerate(zip(drafts, match_all(drafts, own)), 1):
            seen = f" (matches \"{r.get('title')}\" [{r.get('hypothesis_id')}])" if r else ''
            print(f"   {i}. {d.get('title')}: {say(bucket, r)}{seen}")


def run():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('command', choices=('audit', 'placement', 'check-reply', 'backlog'))
    ap.add_argument('--drafts', help='backlog: a JSON file of hypothesis create bodies to check and match')
    ap.add_argument('--app')
    ap.add_argument('--file', help='check-reply: the draft reply to check (default: stdin)')
    ap.add_argument('--adapty', default='adapty', help='the resolved $ADAPTY command string')
    ap.add_argument('--placement', action='append', help='placement: repeat it to read several in one run')
    ap.add_argument('--months', type=int)
    ap.add_argument('--category', help="audit: the app's App Store primary category, for the market-grid rows")
    ap.add_argument('--to', help='YYYY-MM-DD; the window ends with the last full month before it')
    a = ap.parse_args()
    if a.command == 'check-reply':
        check_reply(a.file)
        return 0
    if not a.app:
        ap.error(f'{a.command} needs --app <APP_ID>')
    if a.command in ('placement', 'backlog') and not a.placement:
        ap.error(f'{a.command} needs --placement <PLACEMENT_ID>')
    a.months = a.months or (6 if a.command == 'audit' else 12)
    if not a.adapty.strip():
        print('STOP: --adapty is empty, so no read was made: $ADAPTY was not set in the shell that ran this. '
              'Resolve $ADAPTY in the same command as this one, as "The CLI" says, or pass the command itself: '
              '--adapty "npx --yes adapty@latest".')
        return 2
    if a.command == 'backlog':
        if not has(a.adapty, ['hypotheses', 'list']):
            print(f'STOP: `{a.adapty}` has no hypotheses commands, so no read was made. Update the CLI: rerun with '
                  '--adapty "npx --yes adapty@latest"; only if that lacks them too, try `npx --yes adapty@beta '
                  'hypotheses list --help` once before telling the user the backlog cannot be read.')
            return 2
        backlog(a)
        for x in FAILED:
            print('FAILED: ' + x)
        return 1 if FAILED else 0
    if not has_analytics(a.adapty):
        print(f'STOP: `{a.adapty}` has no analytics commands, so no read was made. It is an adapty CLI older '
              'than the analytics topic, or not the one npm just updated (another install comes first on '
              'PATH). Resolve $ADAPTY again as "The CLI" says; if `adapty analytics catalog --help` still '
              'fails, use `npx --yes adapty@latest`. Then rerun this command with --adapty "$ADAPTY".')
        return 2
    late = [' '.join(c) for c in LATER if not has(a.adapty, c)]
    if late:
        print(f'CHECK: `{a.adapty}` has no {", ".join(late)}, so those reads fail below. That is an older CLI, '
              'not a missing command: rerun with --adapty "npx --yes adapty@latest"; only if that lacks one '
              'too, try `npx --yes adapty@beta <command> --help` once before telling the user it cannot be read.\n')
    if a.command == 'audit':
        audit(a)
    else:
        f, t = window(a.months, a.to)
        prefetch(a.adapty, [r for pid in a.placement for r in placement_reads(a, pid, f, t)]
                 + [['placements', 'get', pid, '--app', a.app] for pid in a.placement])
        names, _ = name_map(a.adapty, a.app, ('placements', 'paywalls', 'flows', 'segments'))
        for i, pid in enumerate(a.placement):
            print('\n' if i else '', end='')
            placement(a, pid, names)
    if FAILED:
        print('\n## could not read: say so in the reply, and what it leaves open')
        for x in FAILED:
            print('   ' + x)
    return 0


if __name__ == '__main__':
    sys.exit(run())
