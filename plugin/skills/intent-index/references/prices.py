#!/usr/bin/env python3
"""Prices per Intent Index segment for the intent-index skill.

  prices.py plan --segments <segments/ or segments.json> --product <ID>:<period>=<prices.csv> [--product ...]
                [--intro <ID> ...] [--no-trials] --json
  prices.py file --plan <plan.json> --segment <SEGMENT_ID> --product <ID> --store app_store|play_store --out <file.csv>
  prices.py volume --new-subscriptions N
  prices.py bands --new-subscriptions N [--count N | --ranges 1-30,31-70,71-100]
  prices.py segments --segments <segments/ or segments.json> --new-subscriptions N
  prices.py retention --conversion <paid-2period.json> --region <region> [--category <category>] --start direct|'after trial'

`volume` says how to split a placement and how its A/B test ends. N is its new subscriptions in the last 30 days
(renewals are not purchases here). Buyers are not spread evenly over the scores: the top of the Intent Index holds most
of them (71-100: 63%, 76-100: 58%, 51-75: 22%, 1-30: 5%; `buyer_share`, the smaller of two apps' measured curves). A
test calls a 20% lead in revenue per viewer with 171 buyers per flow or paywall at an 80% chance (P2BB), 272 at 90%.
`test` is the test of the recommended split's thinnest raised segment: `chance` 90 when it gets there in 30 days (864
new subscriptions for two segments), else 80 in 30 days (543), else 80 in up to 60 days (272); below that a `small`
test: 80% or 60 days, and when nothing leads by then the segment keeps the new prices (`if_no_leader`). Every test runs
at least 14 days (`min_days`). `segments` is two (71-100 and 1-70) under 2,473 new subscriptions, three (76-100, 51-75,
1-50: High +30%, Medium-high +20%, the rest the original) from 2,473, when both raised segments reach a 90% call in a
month. Four and a Low segment (below the anchor) are never advised: a Low test needs about 20 times High's buyers.
Under 80 (`enough` false) not even a small test gets 50 buyers per arm in 60 days, and a split takes the user's
explicit yes after a warning.

`segments` checks the intent segments the app already has: each one's range, move and copy, highest first, with each
copied segment's `buyer_share` and `test`; the `problems` that keep them from being priced together (overlap, a range
outside 1-100), the `gaps` no segment covers, the `outside` users of a range who fail its segment's `conditions`
(filters on other fields), `slow`, the copied segments whose test does not get 50 buyers per arm in 60 days, and
`needs_choice`, true when the user must choose which to use: a problem, fewer than two, or more than four (then
`needs_explicit_yes` too); `needs_explicit_yes` is also true under 80 new subscriptions or with a `slow` segment.

`bands` gives the intent segments to create when the app has none: title, `filters` and description of each, highest
first, with the move, whether it gets a copy and, for a copy, its `buyer_share` and `test`; `--where
71-100=platform:IN:iOS` adds a condition to one band. The default is the split `volume` recommends; `--count 2` or `3`
gives those presets, `--count 4` the quarters (76-100, 51-75, 26-50, 1-25), another count splits 1-100 evenly, and
`--ranges 71-100,31-70,1-30` the split with a Low segment. `below_anchor` names the segments that get a cheaper way in
(only when the user asks for them), `slow` those whose test does not get 50 buyers per arm in 60 days.
`needs_explicit_yes` is true past four segments, with a `slow` segment, or under 80 new subscriptions (`too_few`).

segments.json: a JSON array of `segments get --json` answers (the list has no filters), or a folder
holding one answer per file. Segments without a
`intent_index` filter are left out. prices.csv: `product-prices list --csv` of a product the flow or paywall sells. period: the
product's period from `products get` (weekly, monthly, two_months, trimonthly, semiannual, annual, lifetime).

`plan` gives each segment above the anchor a raise (`lever` raise) on a copy of every product. A segment below it
gets a cheaper way in, the first that applies: a new weekly plan when the flow or paywall has none (`add_weekly`:
monthly / 3, else annual / 7, with a 3-day free trial; the other products stay as they are); else, per product
(`trial_or_cut`), a free trial on a subscription with no introductory offer (`trial`: 3 days on weekly, 7 on longer
plans, the price kept) and the price cut on one that has one. `--intro <ID>`: a product that already has an
introductory offer (a free trial or a paid one) in either store. Each product entry says its `change`, its `trial`
(none, keep, 3d, 7d) and whether it is copied (`copy`); the new weekly is `new-weekly`, with `new` true.
`new_trials` is true when the plan adds a free trial anywhere: the user decides whether trials suit the app.
`--no-trials` (their no): no new trial anywhere; each product that would get one is cut instead, and the new weekly
plan comes without one.

`retention` grades how well the app keeps subscribers: its annual plan's first renewal (`low` true when it is under
the market's) from an `analytics conversion --conversion paid-2period --group-by duration --json` answer over the
cohorts 13 to 24 months old, against `renewals.csv` (Adapty's State of In-App Subscriptions 2026, the same file as
growth-advisor's): the row of the category (`All categories` when the report has none), the region and the start.
Only finished cohorts count. `low` is null, with a `reason`, when there is no annual plan or fewer than 20 annual
subscriptions behind the rate. Low retention means no new trial: `plan --no-trials`.

`plan` exits 1 with `errors` when the ranges cannot be priced (overlap, outside 1-100, no intent segment); nothing
should be created then. `file` writes a file for `product-prices set --file` that carries every country of that
store: the new price where it moved, the current one elsewhere.
"""
import argparse
import csv
import json
import math
from pathlib import Path
import sys
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

SCORE_MIN, SCORE_MAX = 1, 100
NEAR_MOVE, FAR_MOVE = 20, 30   # next to the anchor, and every segment further out

ZERO_DECIMAL_PLAY = frozenset({'BIF', 'CLP', 'DJF', 'GNF', 'JPY', 'KMF', 'KRW', 'PYG', 'RWF', 'UGX', 'VND', 'VUV',
                               'XAF', 'XOF', 'XPF'})
ENDING_90 = frozenset({'BRL'})
PERIOD_ORDER = ['weekly', 'monthly', 'two_months', 'trimonthly', 'semiannual', 'annual']
STORES = ('app_store', 'play_store')
HEADER = ['region_name', 'region_code', 'app_store_currency', 'app_store_requested_price', 'app_store_synced_price',
          'app_store_sync_status', 'play_store_currency', 'play_store_requested_price', 'play_store_synced_price',
          'play_store_sync_status']


# -- the rules

def move_for_step(steps: int) -> int:
    """A segment's move by its steps from the anchor (above positive): +-20% next to it, +-30% further out, 0 for it."""
    if steps == 0:
        return 0
    return (NEAR_MOVE if abs(steps) == 1 else FAR_MOVE) * (1 if steps > 0 else -1)


def pick_anchor(ranges: list[tuple[int, int]]) -> int:
    """The range that holds 50, else the one whose midpoint is nearest 50."""
    for i, (lo, hi) in enumerate(ranges):
        if lo <= 50 <= hi:
            return i
    return min(range(len(ranges)), key=lambda i: abs((ranges[i][0] + ranges[i][1]) / 2 - 50))


def trial_for(move: int) -> tuple[str, bool]:
    """A raise's (trial, annual_first): none (no trial, annual selected first) from +20%; keep (as in the original)
    below that."""
    if move >= 20:
        return 'none', True
    return 'keep', False


NEW_WEEKLY = 'new-weekly'
WEEKLY_FROM = (('monthly', 3), ('annual', 7))


def weekly_source(products: list[tuple[str, str, list[dict]]]) -> tuple[str, int] | None:
    """(product, divisor) a new weekly plan is priced from; None when the plans already have a weekly one or
    have neither a monthly nor an annual one."""
    periods = {period: pid for pid, period, _ in reversed(products)}
    if 'weekly' in periods:
        return None
    for period, div in WEEKLY_FROM:
        if period in periods:
            return periods[period], div
    return None


def free_trial(period: str) -> str:
    return '3d' if period == 'weekly' else '7d'


def _step(price: Decimal, period: str) -> Decimal:
    if price >= 10000:
        return Decimal(1000)
    if price >= 1000:
        return Decimal(100)
    if price >= 100:
        return Decimal(10)
    if period == 'annual':
        return Decimal(5)
    return Decimal(1)


def _ending(currency: str, store: str) -> Decimal:
    """How far below a grid line a price sits: 0.01 for X.99, 0.10 for ,90, 1 for a whole-number currency."""
    if store == 'play_store' and currency in ZERO_DECIMAL_PLAY:
        return Decimal(1)
    if currency in ENDING_90:
        return Decimal('0.10')
    return Decimal('0.01')


def snap(price: Decimal, period: str, currency: str, store: str, up: bool, like: Decimal | None = None) -> Decimal:
    """The grid point at or above (up) / at or below (down) the price. `like`, the current price: a price in the
    hundreds or more keeps its last digits (349 -> 299, 2499 -> 1799)."""
    step = _step(price, period)
    ending = _ending(currency, store)
    if like is not None and price >= 100 and like >= 100:
        rest = like % step
        ending = step - rest if rest else Decimal(0)
    elif like is not None and like == like.to_integral_value() and step == 1:
        ending = Decimal(1)
    if ending >= step:
        ending = Decimal(0)
    n = ((price + ending) / step).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)
    point = n * step - ending
    if point <= 0:
        point = step - ending
    return point


def keeps_ladder(prices: dict[str, Decimal]) -> bool:
    """A shorter plan costs less than a longer one; annual is at least 4x weekly and 3x monthly."""
    ordered = [prices[p] for p in PERIOD_ORDER if p in prices]
    if any(a >= b for a, b in zip(ordered, ordered[1:])):
        return False
    annual = prices.get('annual')
    if annual is not None:
        if 'weekly' in prices and annual < 4 * prices['weekly']:
            return False
        if 'monthly' in prices and annual < 3 * prices['monthly']:
            return False
    return True


def _fmt(value: Decimal, like: str) -> str:
    places = len(like.split('.')[1]) if '.' in like else 0
    return f'{value:.{places}f}'


def new_price(now: Decimal, move: int, period: str, currency: str, store: str) -> Decimal:
    target = now * (1 + Decimal(move) / 100)
    first = snap(target, period, currency, store, up=move > 0, like=now)
    limit_hi, limit_lo = now * Decimal('1.3'), now * Decimal('0.7')
    if first > limit_hi or first < limit_lo:
        first = snap(target, period, currency, store, up=move < 0, like=now)
    if (move > 0 and first <= now) or (move < 0 and first >= now):
        return now
    return first


# -- reading

def _sid(seg: dict) -> str | None:
    """`segments get` answers `id`."""
    return seg.get('id') or seg.get('segment_id')


def condition(f: dict) -> str:
    """A filter on another field, as the CLI writes it: `platform:IN:iOS`."""
    vals = ','.join(str(v) for v in f.get('value_list') or [])
    return f'{f.get("field_name")}:{str(f.get("operator", "")).upper()}' + (f':{vals}' if vals else '')


def conditions(seg: dict) -> list[str]:
    """What an intent segment asks besides its score: users in its range who fail one see another audience."""
    return [condition(f) for f in seg.get('filters') or [] if f.get('field_name') != 'intent_index']


def intent_range(seg: dict) -> tuple[int, int] | None:
    """The score range of an intent segment, None for another segment; ValueError when it cannot be priced.
    Filters on other fields (`conditions`) narrow who is in the segment, not its range."""
    filters = [f for f in seg.get('filters') or [] if f.get('field_name') == 'intent_index']
    if not filters:
        return None
    lo, hi, found = SCORE_MIN, SCORE_MAX, False
    for f in filters:
        found = True
        op = str(f.get('operator', '')).upper()
        vals = [int(Decimal(str(v))) for v in f.get('value_list') or []]
        if op == 'BETWEEN' and len(vals) == 2:
            lo, hi = max(lo, min(vals)), min(hi, max(vals))
            if min(vals) < SCORE_MIN or max(vals) > SCORE_MAX:
                return (min(vals), max(vals))
        elif op == '>=' and vals:
            lo = max(lo, vals[0])
        elif op == '>' and vals:
            lo = max(lo, vals[0] + 1)
        elif op == '<=' and vals:
            hi = min(hi, vals[0])
        elif op == '<' and vals:
            hi = min(hi, vals[0] - 1)
        else:
            raise ValueError(f'"{seg.get("title")}" uses intent_index {op} {vals}; an intent segment is a range: '
                             'BETWEEN, <, <=, > or >=.')
    return (lo, hi) if found else None


def read_prices(path: str) -> list[dict]:
    with open(path, newline='', encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def build_plan(segments: list[dict], products: list[tuple[str, str, list[dict]]],
               intro: frozenset = frozenset(), trials: bool = True) -> dict:
    errors, notes = [], []
    intent = []
    for seg in segments:
        try:
            rng = intent_range(seg)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if rng is not None:
            intent.append((seg, rng))
    if not intent and not errors:
        errors.append('The app has no segment with an intent_index filter.')
    for seg, (lo, hi) in intent:
        if lo > hi or lo < SCORE_MIN or hi > SCORE_MAX:
            errors.append(f'"{seg.get("title")}" covers {lo}-{hi}; an Intent Index range lies within 1-100.')
    intent.sort(key=lambda item: item[1])
    for (a, ra), (b, rb) in zip(intent, intent[1:]):
        if rb[0] <= ra[1]:
            errors.append(f'"{a.get("title")}" ({ra[0]}-{ra[1]}) and "{b.get("title")}" ({rb[0]}-{rb[1]}) overlap; '
                          'a user would match both.')
    if errors:
        return {'anchor': None, 'segments': [], 'new_trials': False, 'errors': errors, 'notes': notes}

    anchor = pick_anchor([rng for _, rng in intent])
    for store, name in (('app_store', 'App Store'), ('play_store', 'Google Play')):
        if not any(row.get(f'{store}_synced_price') for _, _, rows in products for row in rows):
            notes.append(f'No {name} prices: that store is not priced (usually no store connection).')

    out = []
    for i, (seg, (lo, hi)) in enumerate(intent):
        move = move_for_step(i - anchor)   # lowest first here, so a later segment is above the anchor
        copy = i != anchor
        entry = {'id': _sid(seg), 'title': seg.get('title'), 'range': [lo, hi], 'conditions': conditions(seg),
                 'move': move if copy else 0,
                 'lever': None, 'annual_first': False, 'copy': copy, 'products': []}
        if copy and move > 0:
            trial, entry['annual_first'] = trial_for(move)
            entry['lever'] = 'raise'
            entry['products'] = price_segment(move, products, {pid for pid, _, _ in products}, trial)
            if all(r['new'] == r['now'] for p in entry['products'] for r in p['rows']):
                entry.update(copy=False, move=0, lever=None, annual_first=False, products=[])
                notes.append(f'"{seg.get("title")}": no price moves on the store price grids within the cap; '
                             'it keeps the original flow.')
        elif copy:
            source = weekly_source(products)
            if source:
                entry['lever'] = 'add_weekly'
                entry['products'] = [new_weekly(products, *source, trial='3d' if trials else 'none')]
            else:
                entry['lever'] = 'trial_or_cut'
                cut = {pid for pid, period, _ in products if not trials or pid in intro or period not in PERIOD_ORDER}
                entry['products'] = price_segment(move, products, cut, 'keep')
                for p in entry['products']:
                    if p['change'] == 'cut' and all(r['new'] == r['now'] for r in p['rows']):
                        p.update(change='none', copy=False, trial='keep', rows=[])
                if not any(p['copy'] for p in entry['products']):
                    entry.update(copy=False, move=0, lever=None, products=[])
                    notes.append(f'"{seg.get("title")}": no price moves on the store price grids within the cap '
                                 'and every product has an introductory offer; it keeps the original flow.')
        out.append(entry)
    same = {}
    for e in out:
        if e['copy']:
            key = json.dumps([[p['product_id'], p['trial']] + [[r['country'], r['store'], r['new']] for r in p['rows']]
                              for p in e['products']])
            if key in same:
                notes.append(f'"{e["title"]}" gets the same prices as "{same[key]}": on the store price grids '
                             'the two steps land on one point, so at these prices they do not differ.')
            same.setdefault(key, e['title'])
    new_trials = any(p['trial'] in ('3d', '7d') for e in out for p in e['products'])
    return {'anchor': _sid(intent[anchor][0]), 'segments': out, 'new_trials': new_trials, 'errors': [], 'notes': notes}


def new_weekly(products: list[tuple[str, str, list[dict]]], source: str, div: int, trial: str = '3d') -> dict:
    """A weekly plan priced at the source plan / div, landed below on the grid, under every other plan's price."""
    periods = {pid: period for pid, period, _ in products}
    now_of: dict[tuple[str, str], dict[str, Decimal]] = {}
    for pid, period, rows in products:
        for row in rows:
            for store in STORES:
                v = (row.get(f'{store}_synced_price') or '').strip()
                if v and period in PERIOD_ORDER:
                    now_of.setdefault((store, row.get('region_code', '')), {})[period] = Decimal(v)
    rows_out = []
    for row in next(rows for pid, _, rows in products if pid == source):
        for store in STORES:
            base_s = (row.get(f'{store}_synced_price') or '').strip()
            if not base_s:
                continue
            code, currency, base = row.get('region_code', ''), row.get(f'{store}_currency', ''), Decimal(base_s)
            price = snap(base / div, 'weekly', currency, store, up=False, like=base)
            ladder = dict(now_of.get((store, code), {}))
            for _ in range(20):
                ladder['weekly'] = price
                if keeps_ladder(ladder):
                    break
                price = snap(price - Decimal('0.02'), 'weekly', currency, store, up=False, like=base)
            rows_out.append({'country': code, 'region_name': row.get('region_name', ''), 'store': store,
                             'currency': currency, 'now': '', 'new': _fmt(price, base_s),
                             'reason': f'new weekly plan: {periods[source]} / {div}'})
    return {'product_id': NEW_WEEKLY, 'new': True, 'from': source, 'period': 'weekly', 'change': 'new_weekly',
            'trial': trial, 'copy': True, 'rows': rows_out}


def price_segment(move: int, products: list[tuple[str, str, list[dict]]], moved: set, trial: str) -> list[dict]:
    """Every product copied; those in `moved` move by `move`, the others keep their price and get a free trial."""
    # (store, country) -> {product_id: row}
    result = {pid: [] for pid, _, _ in products}
    periods = {pid: period for pid, period, _ in products}
    cells: dict[tuple[str, str], dict[str, dict]] = {}
    for pid, period, rows in products:
        for row in rows:
            for store in STORES:
                now_s = (row.get(f'{store}_synced_price') or '').strip()
                if not now_s:
                    continue
                code = row.get('region_code', '')
                currency = row.get(f'{store}_currency', '')
                now = Decimal(now_s)
                if pid not in moved:
                    new, reason = now, 'kept: a free trial instead of a lower price'
                else:
                    new = new_price(now, move, period, currency, store)
                    reason = 'moved' if new != now else 'no grid point within the cap: kept'
                cells.setdefault((store, code), {})[pid] = {
                    'country': code, 'region_name': row.get('region_name', ''), 'store': store,
                    'currency': currency, 'now': now_s, 'new': new, 'reason': reason}

    for (store, _), by_pid in cells.items():
        _keep_ladder(by_pid, periods, move)
        for pid, cell in by_pid.items():
            cell['new'] = _fmt(cell['new'], cell['now'])
            result[pid].append(cell)
    out = []
    for pid, rows in result.items():
        if pid in moved:
            change, t = ('raise' if move > 0 else 'cut'), trial
        else:
            change, t = 'trial', free_trial(periods[pid])
        out.append({'product_id': pid, 'period': periods[pid], 'change': change, 'trial': t, 'copy': True,
                    'rows': rows})
    return out


def pair_ok(short: str, short_price: Decimal, long: str, long_price: Decimal) -> bool:
    """`keeps_ladder` for two plans of different periods, the shorter first."""
    return keeps_ladder({short: short_price, long: long_price})


def _broken_pairs(ladder: dict[str, dict], periods: dict[str, str]) -> list[tuple[str, str]]:
    """The (shorter, longer) product pairs whose ladder held at today's prices and breaks at the new ones. Products
    are compared two by two, not one price per period: a flow may sell two weekly plans (Duo, Family) and an offer's
    annual plan, and a pair that is already out of step today (a cheap offer next to a weekly plan) is left as it is."""
    order = sorted(ladder, key=lambda p: PERIOD_ORDER.index(periods[p]))
    out = []
    for i, a in enumerate(order):
        for b in order[i + 1:]:
            pa, pb = periods[a], periods[b]
            if pa == pb:
                continue
            ca, cb = ladder[a], ladder[b]
            if pair_ok(pa, Decimal(ca['now']), pb, Decimal(cb['now'])) and not pair_ok(pa, ca['new'], pb, cb['new']):
                out.append((a, b))
    return out


def _keep_ladder(by_pid: dict[str, dict], periods: dict[str, str], move: int) -> None:
    ladder = {pid: c for pid, c in by_pid.items() if periods[pid] in PERIOD_ORDER}
    if len({periods[p] for p in ladder}) < 2:
        return
    for _ in range(200):
        broken = _broken_pairs(ladder, periods)
        if not broken:
            return
        short, long = broken[0]
        # a raise gives back on the shorter plan of the pair first; a cut on the longer one first
        moved = False
        for pid in ((short, long) if move > 0 else (long, short)):
            c = ladder[pid]
            now = Decimal(c['now'])
            if c['new'] == now:
                continue
            nudged = snap(c['new'] - Decimal('0.02') if move > 0 else c['new'] + Decimal('0.02'),
                          periods[pid], c['currency'], c['store'], up=move < 0, like=now)
            if (move > 0 and nudged <= now) or (move < 0 and nudged >= now):
                nudged = now
            c['new'] = nudged
            c['reason'] = 'smaller to keep the plan ladder' if move > 0 else 'larger to keep the plan ladder'
            moved = True
            break
        if not moved:
            break
    if _broken_pairs(ladder, periods):
        for c in ladder.values():
            c['new'], c['reason'] = Decimal(c['now']), 'kept: the move breaks the plan ladder'


# -- segments to create

COUNT_MIN, COUNT_MAX = 2, 10
MAX_ADVISED = 4
# Buyers per flow or paywall for a test to call a 20% lead in revenue per viewer at that chance (P2BB), with 80% power.
BUYERS_FOR = {80: 171, 90: 272}
MIN_DAYS = 14          # a test runs at least two weeks, whatever the chance, so the weekly cycle is in it
MAX_DAYS = 60          # the longest test this skill plans
SMALL_BUYERS = 50      # buyers per flow or paywall a small test still needs in MAX_DAYS
# Conversion by viewer percentile in two apps' Intent Index tables (p10, p25, p50, p75, p90, p99): the shape of how
# buyers spread over the scores. A range's buyer share is the smaller of the two, so a plan errs towards a longer test.
REFERENCE_CURVES = (
    ((10, 0.24), (25, 0.53), (50, 1.22), (75, 2.90), (90, 5.77), (99, 9.16)),
    ((10, 0.46), (25, 0.88), (50, 1.53), (75, 2.75), (90, 5.14), (99, 10.06)),
)


def _curve_share(points: tuple, lo: int, hi: int) -> float:
    pts = ((0, points[0][1]), *points, (100, points[-1][1]))

    def rate(p: float) -> float:
        for (a, x), (b, y) in zip(pts, pts[1:]):
            if a <= p <= b:
                return math.exp(math.log(x) + (p - a) / (b - a) * (math.log(y) - math.log(x)))
        return pts[-1][1]

    cells = [rate((i + 0.5) / 10) for i in range(1000)]   # 0.1-point cells over 0-100
    return sum(cells[(lo - 1) * 10:hi * 10]) / sum(cells)


def buyer_share(lo: int, hi: int) -> float:
    """The share of the placement's buyers whose Intent Index is in lo-hi (rounded down to a percent)."""
    return math.floor(100 * min(_curve_share(c, lo, hi) for c in REFERENCE_CURVES)) / 100


def days_to(buyers: int, share: float, new_subscriptions: int) -> float:
    """Days for a segment holding `share` of the buyers to bring `buyers` to each of its two flows or paywalls."""
    if new_subscriptions <= 0 or share <= 0:
        return math.inf
    return 2 * buyers * 30 / (share * new_subscriptions)


def needed(days: int, share: float, buyers: int) -> int:
    """New subscriptions in 30 days for a segment holding `share` of the buyers to reach `buyers` per arm in `days`."""
    return math.ceil(2 * buyers * 30 / (share * days) - 1e-9)


def test_for(share: float, new_subscriptions: int) -> dict:
    """How an A/B test of one segment ends: the chance its leader needs (P2BB), the days it is planned for, and for a
    small test what stays when nothing leads by then. `small` false and `too_few` true when even a small test does
    not reach SMALL_BUYERS per arm in MAX_DAYS."""
    for chance in (90, 80):
        if days_to(BUYERS_FOR[chance], share, new_subscriptions) <= 30:
            return {'chance': chance, 'days': 30, 'small': False, 'if_no_leader': None, 'too_few': False}
    if days_to(BUYERS_FOR[80], share, new_subscriptions) <= MAX_DAYS:
        return {'chance': 80, 'days': MAX_DAYS, 'small': False, 'if_no_leader': None, 'too_few': False}
    few = days_to(SMALL_BUYERS, share, new_subscriptions) > MAX_DAYS
    return {'chance': 80, 'days': MAX_DAYS, 'small': True, 'if_no_leader': 'new prices', 'too_few': few}


TWO = [(71, 100), (1, 70)]
THREE = [(76, 100), (51, 75), (1, 50)]
WITH_LOW = [(71, 100), (31, 70), (1, 30)]
FOUR = [(76, 100), (51, 75), (26, 50), (1, 25)]
NAMES = {2: ['High', 'Medium & Low'], 3: ['High', 'Medium-high', 'Medium & Low'],
         4: ['High', 'Medium-high', 'Medium-low', 'Low'], 5: ['Very high', 'High', 'Medium', 'Low', 'Very low']}
LOW_NAMES = ['High', 'Medium', 'Low']   # WITH_LOW, only when the user asks for a Low segment

SPLIT_MIN = needed(MAX_DAYS, buyer_share(*TWO[0]), SMALL_BUYERS)
MONTH_80 = needed(30, buyer_share(*TWO[0]), BUYERS_FOR[80])
MONTH_90 = needed(30, buyer_share(*TWO[0]), BUYERS_FOR[90])
TWO_MONTHS_80 = needed(MAX_DAYS, buyer_share(*TWO[0]), BUYERS_FOR[80])
THREE_MIN = needed(30, min(buyer_share(*r) for r in THREE[:2]), BUYERS_FOR[90])


def enough(new_subscriptions: int) -> bool:
    """A placement with this many new subscriptions in 30 days can be split without a warning: even a small test of
    High reaches SMALL_BUYERS per arm in MAX_DAYS."""
    return new_subscriptions >= SPLIT_MIN


def recommended_count(new_subscriptions: int) -> int:
    """Three (High, Medium-high, Medium & Low) once both raised segments reach a 90% call in a month; two before that.
    Four and a Low segment are never advised: a Low test needs far more buyers than the app has."""
    return 3 if new_subscriptions >= THREE_MIN else 2


def preset(count: int) -> list[tuple[int, int]] | None:
    return {2: TWO, 3: THREE, 4: FOUR}.get(count)


def volume(new_subscriptions: int) -> dict:
    count = recommended_count(new_subscriptions)
    ranges = preset(count)
    tested = [r for i, r in enumerate(ranges) if i != pick_anchor(ranges)]
    share = min(buyer_share(*r) for r in tested)
    return {'new_subscriptions': new_subscriptions, 'enough': enough(new_subscriptions), 'segments': count,
            'test': test_for(share, new_subscriptions), 'min_days': MIN_DAYS,
            'buyer_share': {f'{lo}-{hi}': buyer_share(lo, hi) for lo, hi in ranges},
            'needed_to_split': SPLIT_MIN, 'needed_for_month_80': MONTH_80, 'needed_for_month_90': MONTH_90,
            'needed_for_three': THREE_MIN, 'buyers_per_arm': BUYERS_FOR}


def even_ranges(count: int) -> list[tuple[int, int]]:
    """1-100 in `count` bands, highest first."""
    edges = [round(SCORE_MAX * i / count) for i in range(count + 1)]
    return [(edges[i] + 1, edges[i + 1]) for i in range(count)][::-1]


def parse_ranges(text: str) -> list[tuple[int, int]]:
    out = []
    for part in text.split(','):
        lo, sep, hi = part.strip().partition('-')
        if not sep or not lo.strip().isdigit() or not hi.strip().isdigit():
            raise ValueError(f'--ranges takes lo-hi pairs such as 1-30,31-70,71-100, got "{part}"')
        out.append((int(lo), int(hi)))
    return sorted(out, reverse=True)


def parse_where(items: list[str]) -> dict[tuple[int, int], list[str]]:
    """`--where 71-100=platform:IN:iOS`: a filter on another field for the band with that range."""
    out: dict[tuple[int, int], list[str]] = {}
    for item in items:
        rng, sep, filt = item.partition('=')
        field = filt.split(':', 1)[0].strip()
        if not sep or ':' not in filt or not field:
            raise ValueError(f'--where takes lo-hi=field:OPERATOR:values such as 71-100=platform:IN:iOS, got "{item}"')
        if field == 'intent_index':
            raise ValueError(f'--where "{item}": the range already sets intent_index; use --ranges.')
        out.setdefault(parse_ranges(rng)[0], []).append(filt.strip())
    return out


def _words(filt: str) -> str:
    """`platform:IN:iOS` → `platform IN iOS`, for a description or a line to the user."""
    return ' '.join(part for part in filt.replace(',', ', ').split(':', 2) if part)


def _label(filt: str) -> str:
    """`platform:IN:iOS` → `iOS`; anything else as written, for a title."""
    field, _, rest = filt.partition(':')
    op, _, vals = rest.partition(':')
    return vals.replace(',', ', ') if op.upper() == 'IN' and vals else f'{field} {op} {vals}'.strip()


def _tested(lo: int, hi: int, new_subscriptions: int | None) -> dict:
    """A copied segment's buyer share and, with the placement's new subscriptions, how its test ends."""
    share = buyer_share(lo, hi)
    out = {'buyer_share': share}
    if new_subscriptions is not None:
        out['test'] = test_for(share, new_subscriptions)
    return out


def bands(ranges: list[tuple[int, int]], new_subscriptions: int | None = None, where: dict | None = None) -> dict:
    few = new_subscriptions is not None and not enough(new_subscriptions)
    where = where or {}
    errors = [f'--where {lo}-{hi}: no segment has that range.' for lo, hi in where if (lo, hi) not in ranges]
    if not COUNT_MIN <= len(ranges) <= COUNT_MAX:
        errors.append(f'{len(ranges)} segments: dynamic pricing takes {COUNT_MIN} to {COUNT_MAX}.')
    for lo, hi in ranges:
        if not SCORE_MIN <= lo <= hi <= SCORE_MAX:
            errors.append(f'{lo}-{hi} is not a range inside {SCORE_MIN}-{SCORE_MAX}.')
    asc = sorted(ranges)
    for (alo, ahi), (blo, bhi) in zip(asc, asc[1:]):
        if blo <= ahi:
            errors.append(f'{alo}-{ahi} and {blo}-{bhi} overlap.')
    if errors:
        return {'segments': [], 'errors': errors}
    names = LOW_NAMES if ranges == WITH_LOW else NAMES.get(len(ranges))
    anchor = pick_anchor(ranges)
    out = []
    for i, (lo, hi) in enumerate(ranges):
        move = move_for_step(anchor - i)   # highest first here
        title = f'Intent: {names[i]}' if names else f'Intent: {lo}-{hi}'
        extra = where.get((lo, hi), [])
        if extra:
            title += ' · ' + ' · '.join(_label(x) for x in extra)
        out.append({'title': title, 'filters': [f'intent_index:BETWEEN:{lo},{hi}', *extra],
                    'description': f'Intent Index from {lo} to {hi}' + ''.join(f', {_words(x)}' for x in extra),
                    'conditions': extra, 'move': move, 'copy': i != anchor,
                    **(_tested(lo, hi, new_subscriptions) if i != anchor else {})})
    outside = [f'{lo}-{hi} without {" and ".join(_words(c) for c in x)}' for (lo, hi), x in sorted(where.items(), reverse=True)]
    slow = [b['title'] for b in out if b.get('test', {}).get('too_few')]
    below = [b['title'] for i, b in enumerate(out) if i > anchor]
    return {'segments': out, 'errors': [], 'outside': outside, 'too_few': few, 'slow': slow, 'below_anchor': below,
            'needs_explicit_yes': few or bool(slow) or len(ranges) > MAX_ADVISED,
            'copies': sum(1 for b in out if b['copy']), 'no_copy': [b['title'] for b in out if not b['copy']]}


def review(segments: list[dict], new_subscriptions: int | None = None) -> dict:
    """The app's own intent segments: can they be priced as they are, or must the user choose?"""
    few = new_subscriptions is not None and not enough(new_subscriptions)
    problems, found = [], []
    for seg in segments:
        try:
            rng = intent_range(seg)
        except ValueError as exc:
            problems.append(str(exc))
            found.append({'id': _sid(seg), 'title': seg.get('title'), 'range': None, 'conditions': conditions(seg)})
            continue
        if rng is None:
            continue
        lo, hi = rng
        if lo > hi or lo < SCORE_MIN or hi > SCORE_MAX:
            problems.append(f'"{seg.get("title")}" covers {lo}-{hi}; an Intent Index range lies within 1-100.')
        found.append({'id': _sid(seg), 'title': seg.get('title'), 'range': [lo, hi], 'conditions': conditions(seg)})
    ranged = sorted((f for f in found if f['range']), key=lambda f: f['range'])
    for a, b in zip(ranged, ranged[1:]):
        if b['range'][0] <= a['range'][1]:
            problems.append(f'"{a["title"]}" ({a["range"][0]}-{a["range"][1]}) and "{b["title"]}" '
                            f'({b["range"][0]}-{b["range"][1]}) overlap; a user would match both.')
    gaps, nxt = [], SCORE_MIN
    for f in ranged:
        lo, hi = f['range']
        if lo > nxt:
            gaps.append(f'{nxt}-{lo - 1}')
        nxt = max(nxt, hi + 1)
    if ranged and nxt <= SCORE_MAX:
        gaps.append(f'{nxt}-{SCORE_MAX}')
    if not problems and ranged:
        anchor = pick_anchor([tuple(f['range']) for f in ranged])
        for i, f in enumerate(ranged):
            f['move'], f['copy'] = move_for_step(i - anchor), i != anchor   # lowest first here
            if f['copy']:
                f.update(_tested(*f['range'], new_subscriptions))
    count = len(found)
    outside = [f'{f["range"][0]}-{f["range"][1]} without {" and ".join(_words(c) for c in f["conditions"])}'
               for f in ranged if f['conditions']]
    return {'segments': sorted(found, key=lambda f: f['range'] or [0, 0], reverse=True), 'count': count,
            'problems': problems, 'gaps': gaps if ranged else [], 'outside': outside,
            'too_few': few, 'slow': [f['title'] for f in ranged if f.get('test', {}).get('too_few')],
            'needs_choice': bool(problems) or count < COUNT_MIN or count > MAX_ADVISED,
            'needs_explicit_yes': few or count > MAX_ADVISED
                                  or any(f.get('test', {}).get('too_few') for f in ranged)}


# -- commands

RENEWALS = Path(__file__).with_name('renewals.csv')
MIN_RENEWAL_BASE = 20   # annual subscriptions behind a first-renewal rate, below which the rate is noise
STARTS = ('direct', 'after trial')


def renewal_market() -> dict:
    with RENEWALS.open(encoding='utf-8') as fh:
        return {(r['category'], r['region'], r['start']): float(r['annual_first_renewal']) for r in csv.DictReader(fh)}


def regions() -> list[str]:
    return sorted({k[1] for k in renewal_market()})


def retention(body: dict, category: str, region: str, start: str) -> dict:
    """The app's annual first renewal over its finished cohorts against the market row; `low` None when unreadable."""
    market = renewal_market()
    if (category, region, start) not in market:
        category = 'All categories'
    row = [category, region, start]
    out = {'rate': None, 'paid': 0, 'base': 0, 'market': market.get(tuple(row)), 'row': row, 'low': None, 'reason': ''}
    segs = ((body or {}).get('data') or {}).get('segments') or []
    annual = next((s for s in segs if not s.get('is_total') and str(s.get('title', '')).lower() == 'annual'), None)
    if annual is None:
        out['reason'] = 'no annual plan in the answer: nothing to compare with the market'
        return out
    done = [p for p in annual.get('values') or [] if p.get('value_from') and not p.get('value_from_unfinished')]
    base = sum(p['value_from'] for p in done)
    fin = [p.get('value_to_finished') for p in done]
    paid = sum((f if f is not None else p.get('value_to')) or 0 for f, p in zip(fin, done))
    out.update(paid=paid, base=base)
    if base < MIN_RENEWAL_BASE:
        out['reason'] = f'{base} annual subscriptions in finished cohorts, under {MIN_RENEWAL_BASE}: too few to grade'
        return out
    out['rate'] = round(100 * paid / base, 1)
    out['low'] = out['rate'] < out['market']
    return out


def read_segments(path: str) -> list[dict]:
    """A JSON file (one `segments get` answer or an array of them), or a folder of such files."""
    p = Path(path)
    files = sorted(p.glob('*.json')) if p.is_dir() else [p]
    segments = []
    for f in files:
        data = json.loads(f.read_text(encoding='utf-8'))
        segments += data if isinstance(data, list) else [data]
    return segments


def cmd_plan(args) -> int:
    segments = read_segments(args.segments)
    products = []
    for spec in args.product:
        head, _, path = spec.partition('=')
        pid, _, period = head.partition(':')
        if not path or not period:
            print(f'--product takes <ID>:<period>=<prices.csv>, got {spec}', file=sys.stderr)
            return 2
        products.append((pid, period, read_prices(path)))
    plan = build_plan(segments, products, frozenset(args.intro), not args.no_trials)
    print(json.dumps(plan, ensure_ascii=False, indent=2 if not args.json else None))
    return 1 if plan['errors'] else 0


def cmd_file(args) -> int:
    with open(args.plan, encoding='utf-8') as fh:
        plan = json.load(fh)
    seg = next((s for s in plan.get('segments', []) if s.get('id') == args.segment), None)
    if seg is None or not seg.get('copy'):
        print(f'Segment {args.segment} has no copy in this plan.', file=sys.stderr)
        return 1
    product = next((p for p in seg['products'] if p['product_id'] == args.product), None)
    if product is None:
        print(f'Product {args.product} is not in segment {args.segment}.', file=sys.stderr)
        return 1
    if not product.get('copy'):
        print(f'Product {args.product} keeps the original in segment {args.segment}: no copy, no prices to set.',
              file=sys.stderr)
        return 1
    rows = [r for r in product['rows'] if r['store'] == args.store]
    with open(args.out, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh, lineterminator='\n')
        w.writerow(HEADER)
        for r in rows:
            cells = dict.fromkeys(HEADER, '')
            cells['region_name'], cells['region_code'] = r.get('region_name', ''), r['country']
            cells[f'{args.store}_currency'] = r['currency']
            cells[f'{args.store}_requested_price'] = r['new']
            w.writerow([cells[h] for h in HEADER])
    print(f'{len(rows)} rows written to {args.out}')
    return 0


def cmd_volume(args) -> int:
    print(json.dumps(volume(args.new_subscriptions), ensure_ascii=False, indent=2))
    return 0


def cmd_bands(args) -> int:
    count = args.count or recommended_count(args.new_subscriptions)
    try:
        ranges = parse_ranges(args.ranges) if args.ranges else preset(count) or even_ranges(count)
        where = parse_where(args.where)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    result = bands(ranges, args.new_subscriptions, where)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result['errors'] else 0


def cmd_segments(args) -> int:
    print(json.dumps(review(read_segments(args.segments), args.new_subscriptions), ensure_ascii=False, indent=2))
    return 0


def cmd_retention(args) -> int:
    if args.region not in regions():
        print(f'--region {args.region} is not in renewals.csv; one of: {", ".join(regions())}', file=sys.stderr)
        return 2
    with open(args.conversion, encoding='utf-8') as fh:
        body = json.load(fh)
    print(json.dumps(retention(body, args.category, args.region, args.start), ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('plan')
    p.add_argument('--segments', required=True)
    p.add_argument('--product', action='append', default=[])
    p.add_argument('--intro', action='append', default=[])
    p.add_argument('--no-trials', action='store_true')
    p.add_argument('--json', action='store_true')
    f = sub.add_parser('file')
    f.add_argument('--plan', required=True)
    f.add_argument('--segment', required=True)
    f.add_argument('--product', required=True)
    f.add_argument('--store', choices=STORES, required=True)
    f.add_argument('--out', required=True)
    v = sub.add_parser('volume')
    v.add_argument('--new-subscriptions', type=int, required=True)
    b = sub.add_parser('bands')
    b.add_argument('--new-subscriptions', type=int, required=True)
    b.add_argument('--count', type=int)
    b.add_argument('--ranges')
    b.add_argument('--where', action='append', default=[])
    r = sub.add_parser('segments')
    r.add_argument('--segments', required=True)
    r.add_argument('--new-subscriptions', type=int, required=True)
    t = sub.add_parser('retention')
    t.add_argument('--conversion', required=True)
    t.add_argument('--region', required=True)
    t.add_argument('--category', default='All categories')
    t.add_argument('--start', choices=STARTS, required=True)
    args = parser.parse_args()
    return {'plan': cmd_plan, 'file': cmd_file, 'volume': cmd_volume, 'bands': cmd_bands, 'segments': cmd_segments,
            'retention': cmd_retention}[args.cmd](args)


if __name__ == '__main__':
    sys.exit(main())
