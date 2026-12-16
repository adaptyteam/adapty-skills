#!/usr/bin/env python3
"""Prices per Intent Index segment for the dynamic-pricing skill.

  prices.py plan --segments <segments/ or segments.json> --product <ID>:<period>=<prices.csv> [--product ...] --json
  prices.py file --plan <plan.json> --segment <SEGMENT_ID> --product <ID> --store app_store|play_store --out <file.csv>
  prices.py volume --new-subscriptions N
  prices.py bands --new-subscriptions N [--count N | --ranges 1-30,31-70,71-100]
  prices.py segments --segments <segments/ or segments.json> --new-subscriptions N

`volume` says whether the placement's purchases are enough to split it: N is its new subscriptions in the last 30
days (renewals are not purchases here). The default is three segments. Under 3,000 (`enough` false) a split takes the
user's explicit yes after a warning. More than three are not advised and take the explicit yes too: about 10,000 for
five. An A/B test needs about 470 buyers per flow or paywall in each segment to show a 20% change, and the lowest
segment buys least, so it falls short first.

`segments` checks the intent segments the app already has: each one's range, move and copy, highest first, the
`problems` that keep them from being priced together (overlap, another filter, a range outside 1-100), the `gaps` no
segment covers, and `needs_choice`, true when the user must choose which to use: a problem, fewer than two, or more
than three (then `needs_explicit_yes` too); `needs_explicit_yes` is also true under 3,000 new subscriptions.

`bands` gives the intent segments to create when the app has none: title, `--filter` and description of each, highest
first, with the move and whether it gets a copy. The default is Adapty's three (71-100, 31-70, 1-30); another count
splits 1-100 evenly. `needs_explicit_yes` is true past three segments or under 3,000 new subscriptions (`too_few`).

segments.json: a JSON array of `segments get --json` answers (the list has no filters), or a folder
holding one answer per file. Segments without a
`intent_index` filter are left out. prices.csv: `product-prices list --csv` of a product the flow or paywall sells. period: the
product's period from `products get` (weekly, monthly, two_months, trimonthly, semiannual, annual, lifetime).

`plan` exits 1 with `errors` when the ranges cannot be priced (overlap, outside 1-100, no intent segment); nothing
should be created then. `file` writes a file for `product-prices set --file` that carries every country of that
store: the new price where it moved, the current one elsewhere.
"""
import argparse
import csv
import json
from pathlib import Path
import sys
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

SCORE_MIN, SCORE_MAX = 1, 100
SLOPE = Decimal('0.6')
MAX_MOVE = 30
MIN_MOVE = 5

TIER1 = frozenset({'US', 'CA', 'GB', 'IE', 'AU', 'NZ', 'DE', 'FR', 'IT', 'ES', 'PT', 'NL', 'BE', 'LU', 'AT', 'CH',
                   'DK', 'SE', 'NO', 'FI', 'IS', 'JP', 'KR'})
ZERO_DECIMAL_PLAY = frozenset({'BIF', 'CLP', 'DJF', 'GNF', 'JPY', 'KMF', 'KRW', 'PYG', 'RWF', 'UGX', 'VND', 'VUV',
                               'XAF', 'XOF', 'XPF'})
ENDING_90 = frozenset({'BRL'})
PERIOD_ORDER = ['weekly', 'monthly', 'two_months', 'trimonthly', 'semiannual', 'annual']
STORES = ('app_store', 'play_store')
HEADER = ['region_name', 'region_code', 'app_store_currency', 'app_store_requested_price', 'app_store_synced_price',
          'app_store_sync_status', 'play_store_currency', 'play_store_requested_price', 'play_store_synced_price',
          'play_store_sync_status']


# -- the rules

def move_for_range(lo: int, hi: int) -> int:
    """0.6 x (midpoint - 50) percent, to the nearest 5, within +-30."""
    raw = SLOPE * (Decimal(lo + hi) / 2 - 50)
    move = int((raw / 5).quantize(Decimal(1), rounding='ROUND_HALF_UP')) * 5
    return max(-MAX_MOVE, min(MAX_MOVE, move))


def pick_anchor(ranges: list[tuple[int, int]]) -> int:
    """The range that holds 50, else the one whose midpoint is nearest 50."""
    for i, (lo, hi) in enumerate(ranges):
        if lo <= 50 <= hi:
            return i
    return min(range(len(ranges)), key=lambda i: abs((ranges[i][0] + ranges[i][1]) / 2 - 50))


def trial_for(move: int, copy: bool) -> tuple[str, bool]:
    """(trial, annual_first). none: no trial; keep: as in the original; keep_or_3d / keep_or_7d: the original's
    trial, or a 3- / 7-day free trial when it has none."""
    if not copy:
        return 'keep', False
    if move >= 20:
        return 'none', True
    if move > 0:
        return 'keep', False
    if move > -20:
        return 'keep_or_3d', False
    return 'keep_or_7d', False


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


def intent_range(seg: dict) -> tuple[int, int] | None:
    """The score range of an intent segment, None for another segment; ValueError when it cannot be priced."""
    filters = seg.get('filters') or []
    if not any(f.get('field_name') == 'intent_index' for f in filters):
        return None
    others = sorted({str(f.get('field_name')) for f in filters if f.get('field_name') != 'intent_index'})
    if others:
        raise ValueError(f'"{seg.get("title")}" also filters on {", ".join(others)}; dynamic pricing prices a '
                         'segment that filters on intent_index only.')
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


def build_plan(segments: list[dict], products: list[tuple[str, str, list[dict]]]) -> dict:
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
        return {'anchor': None, 'segments': [], 'errors': errors, 'notes': notes}

    anchor = pick_anchor([rng for _, rng in intent])
    for store, name in (('app_store', 'App Store'), ('play_store', 'Google Play')):
        if not any(row.get(f'{store}_synced_price') for _, _, rows in products for row in rows):
            notes.append(f'No {name} prices: that store is not priced (usually no store connection).')

    out = []
    for i, (seg, (lo, hi)) in enumerate(intent):
        move = 0 if i == anchor else move_for_range(lo, hi)
        copy = i != anchor and abs(move) >= MIN_MOVE
        trial, annual_first = trial_for(move, copy)
        entry = {'id': _sid(seg), 'title': seg.get('title'), 'range': [lo, hi], 'move': move if copy else 0,
                 'trial': trial, 'annual_first': annual_first, 'copy': copy, 'products': []}
        if copy:
            entry['products'] = price_segment(move, products)
            if all(r['new'] == r['now'] for p in entry['products'] for r in p['rows']):
                entry.update(copy=False, move=0, products=[])
                entry['trial'], entry['annual_first'] = trial_for(0, False)
                notes.append(f'"{seg.get("title")}": no price moves on the store price grids within the cap; '
                             'it keeps the original flow.')
        out.append(entry)
    same = {}
    for e in out:
        if e['copy']:
            key = json.dumps([[r['country'], r['store'], r['new']] for p in e['products'] for r in p['rows']])
            if key in same:
                notes.append(f'"{e["title"]}" gets the same prices as "{same[key]}".')
            same.setdefault(key, e['title'])
    return {'anchor': _sid(intent[anchor][0]), 'segments': out, 'errors': [], 'notes': notes}


def price_segment(move: int, products: list[tuple[str, str, list[dict]]]) -> list[dict]:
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
                if move > 0 and code not in TIER1:
                    new, reason = now, 'raise outside Tier-1: kept'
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
    return [{'product_id': pid, 'rows': rows} for pid, rows in result.items()]


def _keep_ladder(by_pid: dict[str, dict], periods: dict[str, str], move: int) -> None:
    ladder = {pid: c for pid, c in by_pid.items() if periods[pid] in PERIOD_ORDER}
    if len({periods[p] for p in ladder}) < 2:
        return

    def prices():
        return {periods[p]: c['new'] for p, c in ladder.items()}

    order = sorted(ladder, key=lambda p: PERIOD_ORDER.index(periods[p]))
    for _ in range(50):
        if keeps_ladder(prices()):
            return
        moved = False
        # a raise gives back on the shorter plans first; a cut gives back on the longer plans first
        candidates = order if move > 0 else list(reversed(order))
        for pid in candidates:
            c = ladder[pid]
            now = Decimal(c['now'])
            if c['new'] == now:
                continue
            nudged = snap(c['new'] - Decimal('0.02') if move > 0 else c['new'] + Decimal('0.02'),
                          periods[pid], c['currency'], c['store'], up=move < 0, like=now)
            if (move > 0 and nudged <= now) or (move < 0 and nudged >= now):
                nudged = now
            c['new'], c['reason'] = nudged, 'smaller to keep the plan ladder'
            moved = True
            break
        if not moved:
            break
    if not keeps_ladder(prices()):
        for c in ladder.values():
            c['new'], c['reason'] = Decimal(c['now']), 'kept: the move breaks the plan ladder'


# -- segments to create

COUNT_MIN, COUNT_MAX = 2, 10
DEFAULT_COUNT = 3
SPLIT_MIN, FIVE_MIN = 3000, 10000
BUYERS_PER_CELL = 470


def enough(new_subscriptions: int) -> bool:
    """A placement with this many new subscriptions in 30 days can be split without a warning."""
    return new_subscriptions >= SPLIT_MIN


def volume(new_subscriptions: int) -> dict:
    return {'new_subscriptions': new_subscriptions, 'enough': enough(new_subscriptions), 'segments': DEFAULT_COUNT,
            'needed_to_split': SPLIT_MIN, 'needed_for_five': FIVE_MIN,
            'buyers_per_paywall_per_segment': BUYERS_PER_CELL}
PRESETS = [(71, 100), (31, 70), (1, 30)]
NAMES = {2: ['High', 'Low'], 3: ['High', 'Medium', 'Low'], 4: ['High', 'Medium-high', 'Medium-low', 'Low'],
         5: ['Very high', 'High', 'Medium', 'Low', 'Very low']}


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


def bands(ranges: list[tuple[int, int]], few: bool = False) -> dict:
    errors = []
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
    names = NAMES.get(len(ranges))
    anchor = pick_anchor(ranges)
    out = []
    for i, (lo, hi) in enumerate(ranges):
        move = 0 if i == anchor else move_for_range(lo, hi)
        title = f'Intent: {names[i]}' if names else f'Intent: {lo}-{hi}'
        out.append({'title': title, 'filter': f'intent_index:BETWEEN:{lo},{hi}',
                    'description': f'Intent Index from {lo} to {hi}', 'move': move,
                    'copy': i != anchor and abs(move) >= MIN_MOVE})
    return {'segments': out, 'errors': [], 'too_few': few, 'needs_explicit_yes': few or len(ranges) > DEFAULT_COUNT,
            'copies': sum(1 for b in out if b['copy']), 'no_copy': [b['title'] for b in out if not b['copy']]}


def review(segments: list[dict], few: bool = False) -> dict:
    """The app's own intent segments: can they be priced as they are, or must the user choose?"""
    problems, found = [], []
    for seg in segments:
        try:
            rng = intent_range(seg)
        except ValueError as exc:
            problems.append(str(exc))
            found.append({'id': _sid(seg), 'title': seg.get('title'), 'range': None})
            continue
        if rng is None:
            continue
        lo, hi = rng
        if lo > hi or lo < SCORE_MIN or hi > SCORE_MAX:
            problems.append(f'"{seg.get("title")}" covers {lo}-{hi}; an Intent Index range lies within 1-100.')
        found.append({'id': _sid(seg), 'title': seg.get('title'), 'range': [lo, hi]})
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
            move = 0 if i == anchor else move_for_range(*f['range'])
            f['move'], f['copy'] = move, i != anchor and abs(move) >= MIN_MOVE
    count = len(found)
    return {'segments': sorted(found, key=lambda f: f['range'] or [0, 0], reverse=True), 'count': count,
            'problems': problems, 'gaps': gaps if ranged else [],
            'too_few': few,
            'needs_choice': bool(problems) or count < COUNT_MIN or count > DEFAULT_COUNT,
            'needs_explicit_yes': few or count > DEFAULT_COUNT}


# -- commands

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
    plan = build_plan(segments, products)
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
    count = args.count or DEFAULT_COUNT
    try:
        ranges = parse_ranges(args.ranges) if args.ranges else (PRESETS if count == 3 else even_ranges(count))
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    result = bands(ranges, not enough(args.new_subscriptions))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result['errors'] else 0


def cmd_segments(args) -> int:
    few = not enough(args.new_subscriptions)
    print(json.dumps(review(read_segments(args.segments), few), ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('plan')
    p.add_argument('--segments', required=True)
    p.add_argument('--product', action='append', default=[])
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
    r = sub.add_parser('segments')
    r.add_argument('--segments', required=True)
    r.add_argument('--new-subscriptions', type=int, required=True)
    args = parser.parse_args()
    return {'plan': cmd_plan, 'file': cmd_file, 'volume': cmd_volume, 'bands': cmd_bands, 'segments': cmd_segments}[args.cmd](args)


if __name__ == '__main__':
    sys.exit(main())
