"""intent-index's `prices.py`, driven offline: moves, the anchor, the grid, the ladder, raises in every country, price files.

Segments are `segments get --json` answers over `intent_index`; prices are `product-prices list --csv` files. Numbers are made up.
"""
import csv
import importlib.util
import io
import json
import pathlib
import subprocess
import sys
import tempfile
from decimal import Decimal

sys.dont_write_bytecode = True

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / 'plugin' / 'skills' / 'intent-index' / 'references' / 'prices.py'
spec = importlib.util.spec_from_file_location('prices', SCRIPT)
prices = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prices)

failures = []


def check(label, ok, detail=''):
    print(f'{"ok  " if ok else "FAIL"}  {label}' + (f'  -- {detail}' if detail and not ok else ''))
    if not ok:
        failures.append(label)


HEADER = ['region_name', 'region_code', 'app_store_currency', 'app_store_requested_price', 'app_store_synced_price',
          'app_store_sync_status', 'play_store_currency', 'play_store_requested_price', 'play_store_synced_price',
          'play_store_sync_status']


def segment(sid, title, operator, values):
    return {'id': sid, 'title': title, 'filters': [
        {'field_name': 'intent_index', 'operator': operator, 'value_list': values, 'segment_filter_id': None}]}


PRESETS = [
    segment('ph', 'Intent: High', 'BETWEEN', [71, 100]),
    segment('pm', 'Intent: Medium', 'BETWEEN', [31, 70]),
    segment('pl', 'Intent: Low', 'BETWEEN', [1, 30]),
]

DEFAULT_FIVE = [
    segment('s5', 'Intent: Very high', 'BETWEEN', [81, 100]),
    segment('s4', 'Intent: High', 'BETWEEN', [61, 80]),
    segment('s3', 'Intent: Medium', 'BETWEEN', [41, 60]),
    segment('s2', 'Intent: Low', 'BETWEEN', [21, 40]),
    segment('s1', 'Intent: Very low', 'BETWEEN', [1, 20]),
    {'id': 'x', 'title': 'US installs', 'filters': [
        {'field_name': 'ip_country', 'operator': 'IN', 'value_list': ['US'], 'segment_filter_id': None}]},
]


def price_csv(rows, play=True):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(HEADER)
    for name, code, cur, price in rows:
        w.writerow([name, code, cur, price, price, 'synced', cur if play else '', price if play else '',
                    price if play else '', 'synced' if play else ''])
    return out.getvalue()


WEEKLY = [('United States', 'US', 'USD', '6.99'), ('Germany', 'DE', 'EUR', '6.99'),
          ('Brazil', 'BR', 'BRL', '29.90'), ('India', 'IN', 'INR', '299.00')]
ANNUAL = [('United States', 'US', 'USD', '39.99'), ('Germany', 'DE', 'EUR', '39.99'),
          ('Brazil', 'BR', 'BRL', '149.90'), ('India', 'IN', 'INR', '1999.00')]


def run(tmp, segments, products, extra=()):
    seg = tmp / 'segments.json'
    seg.write_text(json.dumps(segments))
    args = [sys.executable, '-I', str(SCRIPT), 'plan', '--segments', str(seg), '--json', *extra]
    for pid, period, text in products:
        f = tmp / f'{pid}.csv'
        f.write_text(text)
        args += ['--product', f'{pid}:{period}={f}']
    p = subprocess.run(args, capture_output=True, text=True)
    try:
        return p.returncode, json.loads(p.stdout)
    except json.JSONDecodeError:
        return p.returncode, {'_stderr': p.stderr, '_stdout': p.stdout}


# -- unit
check('move: the anchor keeps the price', prices.move_for_step(0) == 0)
check('move: next to the anchor is +-20', (prices.move_for_step(1), prices.move_for_step(-1)) == (20, -20))
check('move: further out is +-30', [prices.move_for_step(n) for n in (2, 3, -2, -4)] == [30, 30, -30, -30])
check('anchor holds 50', prices.pick_anchor([(1, 20), (21, 40), (41, 60), (61, 80), (81, 100)]) == 2)
check('anchor nearest 50 when none holds it', prices.pick_anchor([(1, 30), (70, 100)]) == 0)
check('weekly up to X.99', prices.snap(Decimal('22.49'), 'weekly', 'USD', 'app_store', up=True) == Decimal('22.99'))
check('annual under 50 up to step of 5', prices.snap(Decimal('41.20'), 'annual', 'USD', 'app_store', up=True) == Decimal('44.99'))
check('annual 50+ up to step of 5', prices.snap(Decimal('62.00'), 'annual', 'EUR', 'app_store', up=True) == Decimal('64.99'))
check('INR keeps its last digits', prices.snap(Decimal('261.75'), 'weekly', 'INR', 'app_store', up=False, like=Decimal('349.00')) == Decimal('259'))
check('INR thousands keep theirs', prices.snap(Decimal('1874.25'), 'annual', 'INR', 'app_store', up=False, like=Decimal('2499')) == Decimal('1799'))
check('Brazil keeps ,90 going down', prices.snap(Decimal('224.00'), 'annual', 'BRL', 'app_store', up=False) == Decimal('219.90'))
check('weekly down to X.99 below', prices.snap(Decimal('5.24'), 'weekly', 'USD', 'app_store', up=False) == Decimal('4.99'))
check('JPY on Play is a whole number', prices.snap(Decimal('1234'), 'weekly', 'JPY', 'play_store', up=True) % 1 == 0)
check('ladder holds', prices.keeps_ladder({'weekly': Decimal('9.99'), 'annual': Decimal('39.99')}) is True)
check('ladder broken', prices.keeps_ladder({'weekly': Decimal('12.99'), 'annual': Decimal('44.99')}) is False)

with tempfile.TemporaryDirectory() as d:
    tmp = pathlib.Path(d)

    # -- the dashboard's three presets
    code, plan = run(tmp, PRESETS, [('w', 'weekly', price_csv(WEEKLY)), ('a', 'annual', price_csv(ANNUAL))])
    check('presets: exit 0', code == 0, plan)
    by = {s['id']: s for s in plan.get('segments', [])}
    check('presets: anchor is Medium', plan.get('anchor') == 'pm', plan.get('anchor'))
    check('presets: Medium makes no copy', by.get('pm', {}).get('copy') is False)
    check('presets: High +20, no trial, annual first',
          by.get('ph', {}).get('move') == 20 and by['ph'].get('lever') == 'raise' and by['ph'].get('annual_first') is True
          and all(p['trial'] == 'none' for p in by['ph']['products']), by.get('ph'))
    low = {p['product_id']: p for p in by.get('pl', {}).get('products', [])}
    check('presets: Low has a weekly plan, so trial or cut', by.get('pl', {}).get('lever') == 'trial_or_cut', by.get('pl'))
    check('presets: Low, no intro offers: a free trial on each, prices kept',
          low.get('w', {}).get('trial') == '3d' and low.get('a', {}).get('trial') == '7d'
          and all(p['change'] == 'trial' and all(r['new'] == r['now'] for r in p['rows']) for p in low.values()), low)
    code, plan = run(tmp, PRESETS, [('w', 'weekly', price_csv(WEEKLY)), ('a', 'annual', price_csv(ANNUAL))],
                     ('--intro', 'w'))
    low = {p['product_id']: p for s in plan.get('segments', []) if s['id'] == 'pl' for p in s['products']}
    us = {pid: next(r for r in p['rows'] if r['country'] == 'US' and r['store'] == 'app_store') for pid, p in low.items()}
    check('presets: Low weekly with an intro offer is cut, keeps its offer',
          low.get('w', {}).get('change') == 'cut' and low['w']['trial'] == 'keep' and us['w']['new'] == '4.99', us)
    check('presets: Low annual without one gets 7 days, same price',
          low.get('a', {}).get('change') == 'trial' and low['a']['trial'] == '7d' and us['a']['new'] == '39.99', us)
    check('presets: a new trial is flagged for the user', plan.get('new_trials') is True, plan.get('new_trials'))
    code, plan = run(tmp, PRESETS, [('w', 'weekly', price_csv(WEEKLY)), ('a', 'annual', price_csv(ANNUAL))],
                     ('--no-trials',))
    low = {p['product_id']: p for s in plan.get('segments', []) if s['id'] == 'pl' for p in s['products']}
    check('no trials: every Low product is cut instead, nothing flagged',
          {p['change'] for p in low.values()} == {'cut'} and plan.get('new_trials') is False, low)
    code, plan = run(tmp, PRESETS, [('a', 'annual', price_csv(ANNUAL))], ('--no-trials',))
    nw = next((s['products'][0] for s in plan.get('segments', []) if s['id'] == 'pl'), {})
    check('no trials: the new weekly plan has none', nw.get('new') is True and nw.get('trial') == 'none', nw)
    code, plan = run(tmp, PRESETS, [('w', 'weekly', price_csv(WEEKLY)), ('a', 'annual', price_csv(ANNUAL))],
                     ('--intro', 'w', '--intro', 'a'))
    low = {p['product_id']: p for s in plan.get('segments', []) if s['id'] == 'pl' for p in s['products']}
    check('presets: Low, both with intro offers: both cut',
          {p['change'] for p in low.values()} == {'cut'}, low)

    # -- no weekly plan: Low gets a new one
    MONTHLY = [('United States', 'US', 'USD', '9.99'), ('India', 'IN', 'INR', '299')]
    code, plan = run(tmp, PRESETS, [('m', 'monthly', price_csv(MONTHLY)), ('a', 'annual', price_csv(ANNUAL))])
    low = next((s for s in plan.get('segments', []) if s['id'] == 'pl'), {})
    nw = (low.get('products') or [{}])[0]
    nus = {(r['store'], r['country']): r['new'] for r in nw.get('rows', [])}
    check('no weekly: Low adds a weekly plan and only that',
          low.get('lever') == 'add_weekly' and len(low['products']) == 1 and nw.get('new') is True
          and nw.get('product_id') == 'new-weekly' and nw.get('trial') == '3d', low)
    check('no weekly: priced from monthly / 3', nus.get(('app_store', 'US')) == '2.99' and nus.get(('play_store', 'US')) == '2.99', nus)
    check('no weekly: a whole-number currency stays whole', nus.get(('app_store', 'IN')) == '99', nus)
    code, plan = run(tmp, PRESETS, [('a', 'annual', price_csv(ANNUAL))])
    nw = next((s['products'][0] for s in plan.get('segments', []) if s['id'] == 'pl'), {})
    nus = {(r['store'], r['country']): r['new'] for r in nw.get('rows', [])}
    check('no weekly, no monthly: from annual / 7', nus.get(('app_store', 'US')) == '4.99' and nus.get(('app_store', 'IN')) == '279.00', nus)
    check('no weekly: the new weekly keeps the ladder', all(Decimal(v) * 4 <= Decimal('39.99') for (st, c), v in nus.items() if c == 'US'))
    code, plan = run(tmp, PRESETS, [('l', 'lifetime', price_csv([('United States', 'US', 'USD', '99.99')]))])
    low = next((s for s in plan.get('segments', []) if s['id'] == 'pl'), {})
    check('lifetime only: no weekly, the price is cut', low.get('lever') == 'trial_or_cut'
          and low['products'][0]['change'] == 'cut', low)

    # -- five segments: any number of ranges works
    code, plan = run(tmp, DEFAULT_FIVE, [('w', 'weekly', price_csv(WEEKLY)), ('a', 'annual', price_csv(ANNUAL))],
                     ('--intro', 'w', '--intro', 'a'))
    check('default five: exit 0', code == 0, plan)
    by = {s['id']: s for s in plan.get('segments', [])}
    check('default five: only intent segments kept', set(by) == {'s1', 's2', 's3', 's4', 's5'}, set(by))
    check('default five: anchor is Medium', plan.get('anchor') == 's3')
    check('Medium makes no copy', by.get('s3', {}).get('copy') is False and not by.get('s3', {}).get('products'))
    check('Very high: no trial, annual first', by.get('s5', {}).get('annual_first') is True
          and all(p['trial'] == 'none' for p in by['s5']['products']))
    check('High: +20, so no trial either', by.get('s4', {}).get('move') == 20
          and all(p['trial'] == 'none' for p in by.get('s4', {}).get('products', [])))

    def rows(sid, pid, store='app_store'):
        for p in by[sid]['products']:
            if p['product_id'] == pid:
                return {r['country']: r for r in p['rows'] if r['store'] == store}
        return {}

    vh = rows('s5', 'a')
    check('Very high raises US annual', Decimal(vh['US']['new']) > Decimal(vh['US']['now']), vh.get('US'))
    check('Very high raises DE annual', Decimal(vh['DE']['new']) > Decimal(vh['DE']['now']))
    check('Very high raises BR annual', Decimal(vh['BR']['new']) > Decimal(vh['BR']['now']), vh.get('BR'))
    check('Very high BR keeps ,90', vh['BR']['new'].endswith('.90'), vh.get('BR'))
    check('Very high raises IN annual', Decimal(vh['IN']['new']) > Decimal(vh['IN']['now']), vh.get('IN'))
    check('Very high stays within +30% everywhere',
          all(Decimal(r['new']) <= Decimal(r['now']) * Decimal('1.3') for r in vh.values()), vh)
    vl = rows('s1', 'a')
    check('Very low cuts every country', all(Decimal(r['new']) < Decimal(r['now']) for r in vl.values()), vl)
    check('Very low US annual 39.99 → 29.99', vl['US']['new'] == '29.99', vl['US'])
    check('Very low BR keeps ,90', vl['BR']['new'].endswith('.90'), vl['BR'])
    check('Very low IN keeps 99 ending', vl['IN']['new'] == '1499.00', vl['IN'])
    hi = rows('s4', 'a')
    check('High annual not above Very high annual', Decimal(hi['US']['new']) <= Decimal(vh['US']['new']), (hi['US'], vh['US']))
    check('Play rows present', bool(rows('s1', 'a', 'play_store')))

    # -- overlap
    code, plan = run(tmp, [segment('a1', 'Hot', 'BETWEEN', [61, 80]), segment('a2', 'Hotter', 'BETWEEN', [75, 100])],
                     [('a', 'annual', price_csv(ANNUAL))])
    check('overlap: exit 1', code == 1)
    check('overlap: names both', any('Hot' in e and 'Hotter' in e for e in plan.get('errors', [])), plan)
    check('overlap: no segments', not plan.get('segments'))

    # -- out of range
    code, plan = run(tmp, [segment('o', 'Odd', 'BETWEEN', [50, 120])], [('a', 'annual', price_csv(ANNUAL))])
    check('out of range: exit 1', code == 1 and plan.get('errors'), plan)

    # -- no intent segments
    code, plan = run(tmp, [DEFAULT_FIVE[-1]], [('a', 'annual', price_csv(ANNUAL))])
    check('no intent segments: exit 1', code == 1 and plan.get('errors'), plan)

    # -- open-ended operators
    code, plan = run(tmp, [segment('g', 'Top', '>=', [70]), segment('l', 'Bottom', '<', [30])],
                     [('a', 'annual', price_csv(ANNUAL))])
    rng = {s['id']: s['range'] for s in plan.get('segments', [])}
    check('>= 70 is 70-100, < 30 is 1-29', rng == {'g': [70, 100], 'l': [1, 29]}, rng)

    # -- single segment covering everything
    code, plan = run(tmp, [segment('all', 'Everyone', 'BETWEEN', [1, 100])], [('a', 'annual', price_csv(ANNUAL))])
    check('single 1-100: anchor, no copy, exit 0',
          code == 0 and plan.get('anchor') == 'all' and plan['segments'][0]['copy'] is False, plan)

    # -- no Play prices
    code, plan = run(tmp, DEFAULT_FIVE, [('a', 'annual', price_csv(ANNUAL, play=False))], ('--intro', 'a'))
    by = {s['id']: s for s in plan.get('segments', [])}
    check('no Play: exit 0 with a note', code == 0 and any('Google Play' in n for n in plan.get('notes', [])), plan)
    check('no Play: no Play rows', all(r['store'] == 'app_store' for p in by['s1']['products'] for r in p['rows']))

    # -- ladder: weekly raised so far that annual < 4x weekly
    code, plan = run(tmp, [segment('t', 'Top', 'BETWEEN', [81, 100]), segment('m', 'Mid', 'BETWEEN', [41, 60])],
                     [('w', 'weekly', price_csv([('United States', 'US', 'USD', '14.49')])),
                      ('a', 'annual', price_csv([('United States', 'US', 'USD', '57.99')]))])
    by = {s['id']: s for s in plan.get('segments', [])}
    new = {p['product_id']: Decimal(p['rows'][0]['new']) for p in by['t']['products']}
    check('ladder kept after the move', new['a'] >= 4 * new['w'], new)
    check('ladder: weekly gave back, still raised', Decimal('14.49') < new['w'] < Decimal('17.99'), new)
    check('ladder: reason says so', any('ladder' in r['reason'] for p in by['t']['products'] for r in p['rows']))

    # -- ladder per pair: two weekly plans, two annual ones and a cheap offer's annual plan, as one flow sells them
    us = lambda price: price_csv([('United States', 'US', 'USD', price)], play=False)
    code, plan = run(tmp, [segment('t', 'Top', 'BETWEEN', [71, 100]), segment('r', 'Rest', 'BETWEEN', [1, 70])],
                     [('dw', 'weekly', us('9.99')), ('fw', 'weekly', us('13.99')), ('dy', 'annual', us('69.99')),
                      ('fy', 'annual', us('99.99')), ('oy', 'annual', us('49.99'))])
    by = {s['id']: s for s in plan.get('segments', [])}
    new = {p['product_id']: p['rows'][0]['new'] for p in by['t']['products']}
    check('ladder per pair: each plan gets its raise', new == {'dw': '11.99', 'fw': '16.99', 'dy': '84.99', 'fy': '119.99',
                                                               'oy': '59.99'}, new)
    code, plan = run(tmp, [segment('t', 'Top', 'BETWEEN', [71, 100]), segment('r', 'Rest', 'BETWEEN', [1, 70])],
                     [('dw', 'weekly', us('9.99')), ('fw', 'weekly', us('14.99')), ('fy', 'annual', us('59.99'))])
    by = {s['id']: s for s in plan.get('segments', [])}
    new = {p['product_id']: Decimal(p['rows'][0]['new']) for p in by['t']['products']}
    check('ladder per pair: the weekly plan that breaks it gives back, the other keeps its raise',
          new['dw'] == Decimal('11.99') and Decimal('14.99') < new['fw'] <= new['fy'] / 4, new)

    # -- file
    code, plan = run(tmp, DEFAULT_FIVE, [('w', 'weekly', price_csv(WEEKLY)), ('a', 'annual', price_csv(ANNUAL))])
    pf = tmp / 'plan.json'
    pf.write_text(json.dumps(plan))
    out = tmp / 'copy.csv'
    p = subprocess.run([sys.executable, '-I', str(SCRIPT), 'file', '--plan', str(pf), '--segment', 's5', '--product', 'a',
                        '--store', 'app_store', '--out', str(out)], capture_output=True, text=True)
    check('file: exit 0', p.returncode == 0, p.stderr)
    got = list(csv.DictReader(out.open())) if out.exists() else []
    check('file: same header', out.exists() and out.read_text().splitlines()[0].split(',') == HEADER)
    row = {r['region_code']: r for r in got}
    check('file: US requested is the new price', row.get('US', {}).get('app_store_requested_price') == vh['US']['new'])
    check('file: BR requested is the new price', row.get('BR', {}).get('app_store_requested_price') == vh['BR']['new'])
    check('file: Play cells empty', all(not r['play_store_currency'] and not r['play_store_requested_price'] for r in got))

    # -- review fixes: unknown operators, extra filters, copies with no new price
    code, plan = run(tmp, [segment('e', 'Exact', 'IN', [50])], [('a', 'annual', price_csv(ANNUAL))])
    check('unknown operator: exit 1', code == 1, str(plan)[:200])
    check('unknown operator: named', any('IN' in e for e in plan.get('errors', [])), str(plan.get('errors')))
    mixed = segment('m', 'Very high US', 'BETWEEN', [81, 100])
    mixed['filters'].append({'field_name': 'ip_country', 'operator': 'IN', 'value_list': ['US'], 'segment_filter_id': None})
    code, plan = run(tmp, [mixed, segment('md', 'Medium', 'BETWEEN', [41, 60])], [('a', 'annual', price_csv(ANNUAL))])
    vh = next((x for x in plan.get('segments', []) if x['id'] == 'm'), {})
    check('extra filter: priced by its range, the condition carried', code == 0 and vh.get('copy') is True
          and vh.get('conditions') == ['ip_country:IN:US'] and vh.get('move', 0) > 0, str(plan)[:300])
    cheap = [('United States', 'US', 'USD', '2.99')]
    code, plan = run(tmp, [segment('hi', 'High', 'BETWEEN', [61, 80]), segment('md', 'Medium', 'BETWEEN', [41, 60])],
                     [('w', 'weekly', price_csv(cheap))])
    hi = next((s for s in plan.get('segments', []) if s['id'] == 'hi'), {})
    check('no new price: no copy', code == 0 and hi.get('copy') is False, str(hi)[:200])
    check('no new price: noted', any('High' in n for n in plan.get('notes', [])), str(plan.get('notes')))

    # -- a folder of single `segments get` answers, one file each (DEFAULT_FIVE holds one without the score)
    sd = tmp / 'segs'
    sd.mkdir()
    for s in DEFAULT_FIVE:
        (sd / f"{s['id']}.json").write_text(json.dumps(s))
    (sd / 'notes.txt').write_text('not json')
    p = subprocess.run([sys.executable, '-I', str(SCRIPT), 'plan', '--segments', str(sd), '--json',
                        '--product', f'a:annual={tmp / "a.csv"}'], capture_output=True, text=True)
    try:
        dplan = json.loads(p.stdout)
    except json.JSONDecodeError:
        dplan = {}
    check('folder: exit 0', p.returncode == 0, p.stderr)
    check('folder: five intent segments', len(dplan.get('segments', [])) == 5, str(dplan)[:200])

# -- bands: the segments to create when the app has none
seg_of = lambda d: [(b['title'], b['filters'][0], b['move'], b['copy']) for b in d['segments']]
d3 = prices.bands(prices.THREE)
check('bands three: High +30, Medium-high +20, Medium & Low the anchor',
      seg_of(d3) == [('Intent: High', 'intent_index:BETWEEN:76,100', 30, True),
                     ('Intent: Medium-high', 'intent_index:BETWEEN:51,75', 20, True),
                     ('Intent: Medium & Low', 'intent_index:BETWEEN:1,50', 0, False)]
      and d3['below_anchor'] == [] and d3['needs_explicit_yes'] is False, d3)
check('bands three: buyer shares of the raised segments',
      [b.get('buyer_share') for b in d3['segments']] == [0.58, 0.22, None], d3)
dl = prices.bands(prices.WITH_LOW)
check('bands with Low: High, Medium, Low, Low below the anchor',
      [b['title'] for b in dl['segments']] == ['Intent: High', 'Intent: Medium', 'Intent: Low']
      and dl['below_anchor'] == ['Intent: Low'] and dl['segments'][0]['description'] == 'Intent Index from 71 to 100')
dl = prices.bands(prices.WITH_LOW, 3000)
check('bands with Low at 3000: Low is slow, an explicit yes; High gets a 90% month',
      dl['slow'] == [] and dl['segments'][2]['test']['small'] and dl['segments'][0]['test']['chance'] == 90, dl)
dl = prices.bands(prices.WITH_LOW, 200)
check('bands with Low at 200: Low cannot reach 50 buyers per arm, slow and an explicit yes',
      dl['slow'] == ['Intent: Low'] and dl['needs_explicit_yes'] is True, dl)
d4 = prices.bands(prices.FOUR)
check('bands four: quarters, highest first, moves 30/20/0/-20, Medium-low the anchor',
      seg_of(d4) == [('Intent: High', 'intent_index:BETWEEN:76,100', 30, True),
                     ('Intent: Medium-high', 'intent_index:BETWEEN:51,75', 20, True),
                     ('Intent: Medium-low', 'intent_index:BETWEEN:26,50', 0, False),
                     ('Intent: Low', 'intent_index:BETWEEN:1,25', -20, True)] and d4['needs_explicit_yes'] is False, d4)
check('bands 5: explicit yes past four', prices.bands(prices.even_ranges(5))['needs_explicit_yes'] is True)
check('bands two with too few purchases: explicit yes', prices.bands(prices.TWO, 50)['needs_explicit_yes'] is True)
check('buyer share: the top holds most buyers',
      [prices.buyer_share(*r) for r in [(71, 100), (76, 100), (51, 75), (1, 30), (1, 100)]]
      == [0.63, 0.58, 0.22, 0.05, 1.0])
check('volume: enough from 80', [prices.enough(n) for n in (0, 79, 80, 20000)] == [False, False, True, True])
check('volume: two segments under 2473, three from it, never four',
      [prices.volume(n)['segments'] for n in (100, 2472, 2473, 50000)] == [2, 2, 3, 3])
t = lambda n: (prices.volume(n)['test']['chance'], prices.volume(n)['test']['days'], prices.volume(n)['test']['small'])
check('volume: 90% in a month from 864, 80% from 543, 60 days from 272, a small test below',
      [t(n) for n in (100, 271, 272, 542, 543, 863, 864)]
      == [(80, 60, True), (80, 60, True), (80, 60, False), (80, 60, False), (80, 30, False), (80, 30, False),
          (90, 30, False)], [t(n) for n in (100, 271, 272, 542, 543, 863, 864)])
check('volume: a small test keeps the new prices when nothing leads; at least 14 days',
      prices.volume(100)['test']['if_no_leader'] == 'new prices' and prices.volume(100)['min_days'] == 14)
check('volume: three segments are sized by Medium-high', prices.volume(2473)['test']['chance'] == 90)
d2 = prices.bands(prices.TWO)
check('bands two: High gets a copy, Medium & Low is the anchor',
      [(b['title'], b['filters'][0], b['copy']) for b in d2['segments']]
      == [('Intent: High', 'intent_index:BETWEEN:71,100', True), ('Intent: Medium & Low', 'intent_index:BETWEEN:1,70', False)]
      and d2['needs_explicit_yes'] is False)
d5 = prices.bands(prices.even_ranges(5))
check('bands 5: explicit yes, 4 copies', d5['needs_explicit_yes'] is True and d5['copies'] == 4)
r6 = prices.even_ranges(6)
check('bands 6: cover 1-100 with no gap', r6[-1][0] == 1 and r6[0][1] == 100 and all(a[0] == b[1] + 1 for a, b in zip(r6, r6[1:])))
check('bands 6: titles are ranges', prices.bands(r6)['segments'][0]['title'] == 'Intent: 84-100')
check('bands 11: refused', prices.bands(prices.even_ranges(11))['errors'] != [])
check('bands 1: refused', prices.bands([(1, 100)])['errors'] != [])
check('bands overlap: refused', prices.bands(prices.parse_ranges('1-40,30-100'))['errors'] != [])
check('bands outside 1-100: refused', prices.bands([(0, 50), (51, 100)])['errors'] != [])
cli = lambda *a: subprocess.run([sys.executable, str(SCRIPT), 'bands', *a], capture_output=True, text=True)
p = cli('--new-subscriptions', '50')
check('bands CLI under 80: two, too_few and an explicit yes',
      p.returncode == 0 and len(json.loads(p.stdout)['segments']) == 2 and json.loads(p.stdout)['too_few'] and json.loads(p.stdout)['needs_explicit_yes'], p.stdout)
p = cli('--new-subscriptions', '2000')
check('bands CLI 2000: two, 71-100 and 1-70, no explicit yes',
      p.returncode == 0 and [b['filters'][0] for b in json.loads(p.stdout)['segments']]
      == ['intent_index:BETWEEN:71,100', 'intent_index:BETWEEN:1,70'] and not json.loads(p.stdout)['needs_explicit_yes'], p.stdout)
p = cli('--new-subscriptions', '2000', '--count', '3')
check('bands CLI 2000 --count 3: the three presets, 51-75 in the middle',
      p.returncode == 0 and json.loads(p.stdout)['segments'][1]['filters'] == ['intent_index:BETWEEN:51,75'], p.stdout)
p = cli('--new-subscriptions', '4000')
check('bands CLI 4000: three by default', p.returncode == 0 and len(json.loads(p.stdout)['segments']) == 3, p.stdout)
p = cli('--new-subscriptions', '6000', '--count', '4')
check('bands CLI --count 4: the quarters', p.returncode == 0 and len(json.loads(p.stdout)['segments']) == 4, p.stdout)
p = cli('--new-subscriptions', '6000', '--count', '2')
check('bands CLI 6000 --count 2: the two presets', p.returncode == 0 and json.loads(p.stdout)['segments'][1]['filters'] == ['intent_index:BETWEEN:1,70'], p.stdout)
p = cli('--new-subscriptions', '6000', '--ranges', '71-100,31-70,1-30')
check('bands CLI --ranges with Low: Low below the anchor', p.returncode == 0 and json.loads(p.stdout)['below_anchor'] == ['Intent: Low'], p.stdout)
p = cli('--new-subscriptions', '6000', '--ranges', '1-40,30-100')
check('bands CLI overlap: exit 1', p.returncode == 1)
p = cli('--new-subscriptions', '6000', '--ranges', 'low,high')
check('bands CLI bad ranges: exit 2', p.returncode == 2)
d = prices.bands(prices.WITH_LOW, where=prices.parse_where(['71-100=platform:IN:iOS']))
check('bands --where: the condition on its band only, in the filters, title and description',
      d['segments'][0]['filters'] == ['intent_index:BETWEEN:71,100', 'platform:IN:iOS']
      and d['segments'][0]['title'] == 'Intent: High · iOS'
      and d['segments'][0]['description'] == 'Intent Index from 71 to 100, platform IN iOS'
      and d['segments'][1]['filters'] == ['intent_index:BETWEEN:31,70'] and d['segments'][1]['conditions'] == []
      and d['outside'] == ['71-100 without platform IN iOS'] and d['segments'][0]['move'] == 20, d)
check('bands --where on a range no band has: refused',
      prices.bands(prices.WITH_LOW, where=prices.parse_where(['70-100=platform:IN:iOS']))['errors'] != [])
for bad in ('platform:IN:iOS', '71-100=intent_index:>=:90', '71-100=platform'):
    try:
        prices.parse_where([bad])
        check(f'--where {bad}: refused', False)
    except ValueError:
        check(f'--where {bad}: refused', True)
p = subprocess.run([sys.executable, str(SCRIPT), 'bands', '--new-subscriptions', '2000', '--where', '71-100=platform:IN:iOS',
                    '--where', '71-100=store_country:IN:US'], capture_output=True, text=True)
check('bands CLI two --where on one band: both filters, exit 0',
      p.returncode == 0 and json.loads(p.stdout)['segments'][0]['filters'][1:] == ['platform:IN:iOS', 'store_country:IN:US'], p.stdout + p.stderr)
p = subprocess.run([sys.executable, str(SCRIPT), 'bands', '--new-subscriptions', '6000', '--where', 'iOS'], capture_output=True, text=True)
check('bands CLI bad --where: exit 2', p.returncode == 2)

# -- segments: the intent segments the app already has
r = prices.review(PRESETS)
check('segments presets with too few purchases: an explicit yes, no choice',
      not prices.review(PRESETS, 50)['needs_choice'] and prices.review(PRESETS, 50)['needs_explicit_yes'])
check('segments presets: no choice, Medium the anchor', r['needs_choice'] is False and r['gaps'] == []
      and [s['copy'] for s in r['segments']] == [True, False, True], r)
r = prices.review(DEFAULT_FIVE)
check('segments five: a choice and an explicit yes, the other segment left out',
      r['count'] == 5 and r['needs_choice'] and r['needs_explicit_yes'] and r['problems'] == [], r)
r = prices.review([segment('a', 'Hot', 'BETWEEN', [60, 100]), segment('b', 'Warm', 'BETWEEN', [40, 70])])
check('segments overlap: a problem, a choice', r['needs_choice'] and 'overlap' in r['problems'][0], r)
r = prices.review([segment('a', 'Top', '>=', [80]), segment('b', 'Bottom', '<=', [20])])
check('segments gap: 21-79 named, no choice for two clean ones', r['gaps'] == ['21-79'] and not r['needs_choice'], r)
mixed = segment('m', 'Intent US', 'BETWEEN', [71, 100])
mixed['filters'].append({'field_name': 'ip_country', 'operator': 'IN', 'value_list': ['US']})
r = prices.review([mixed, PRESETS[1], PRESETS[2]])
check('segments with another filter: priced, its condition kept, the rest of its range named',
      not r['needs_choice'] and r['problems'] == [] and r['segments'][0]['conditions'] == ['ip_country:IN:US']
      and r['outside'] == ['71-100 without ip_country IN US'] and r['segments'][0]['copy'] is True, r)
check('segments without conditions: nothing outside', prices.review(PRESETS)['outside'] == [])
check('segments one: a choice', prices.review([PRESETS[0]])['needs_choice'] is True)
check('segments none: count 0, a choice', prices.review([DEFAULT_FIVE[-1]])['count'] == 0)
many = [segment(f's{i}', f'Intent {i}', 'BETWEEN', [i, i]) for i in range(1, 41)]
check('segments forty: a choice and an explicit yes', prices.review(many)['needs_explicit_yes'] is True)
with tempfile.TemporaryDirectory() as t:
    f = pathlib.Path(t) / 's.json'
    f.write_text(json.dumps(DEFAULT_FIVE))
    p = subprocess.run([sys.executable, '-I', str(SCRIPT), 'segments', '--segments', str(f), '--new-subscriptions', '50'], capture_output=True, text=True)
    check('segments CLI under 80: too_few', p.returncode == 0 and json.loads(p.stdout)['too_few'], p.stdout)
    p = subprocess.run([sys.executable, '-I', str(SCRIPT), 'segments', '--segments', str(f), '--new-subscriptions', '6000'], capture_output=True, text=True)
    check('segments CLI: exit 0, highest first', p.returncode == 0 and json.loads(p.stdout)['segments'][0]['range'] == [81, 100], p.stderr)

# retention: the app's annual first renewal against the market's, from a `paid-2period` answer grouped by duration
def renewal_answer(points, title='Annual'):
    vals = [{'x': f'2025-{m:02d}-01T00:00:00.000000+0000', 'value': 100 * to / fr if fr else 0, 'value_from': fr,
             'value_to': to, 'value_to_finished': to, 'value_from_unfinished': un, 'has_unfinished': bool(un)}
            for m, (fr, to, un) in enumerate(points, 1)]
    return {'data': {'segments': [{'title': 'Total', 'is_total': True, 'values': vals},
                                  {'title': title, 'is_total': False, 'values': vals}]}}


GA_RENEWALS = ROOT / 'plugin' / 'skills' / 'growth-advisor' / 'references' / 'renewals.csv'
check('renewals.csv is the same file as growth-advisor\'s',
      (SCRIPT.parent / 'renewals.csv').read_bytes() == GA_RENEWALS.read_bytes())
market = {(r['category'], r['region'], r['start']): float(r['annual_first_renewal'])
          for r in csv.DictReader(GA_RENEWALS.open(encoding='utf-8'))}
na = market[('Utilities', 'North America', 'direct')]
low = prices.retention(renewal_answer([(100, int(na * 0.5), 0)] * 3), 'Utilities', 'North America', 'direct')
check('retention under the market: low, the market row named',
      low['low'] is True and low['market'] == na and low['row'] == ['Utilities', 'North America', 'direct'], low)
high = prices.retention(renewal_answer([(100, int(na) + 5, 0)] * 3), 'Utilities', 'North America', 'direct')
check('retention at or above the market: not low', high['low'] is False, high)
mixed = prices.retention(renewal_answer([(100, 0, 0), (100, 0, 50), (100, 90, 0)]), 'Utilities', 'North America', 'direct')
check('retention counts finished cohorts only', mixed['base'] == 200 and mixed['paid'] == 90, mixed)
few = prices.retention(renewal_answer([(19, 0, 0)]), 'Utilities', 'North America', 'direct')
check('retention under 20 annual subscriptions: no verdict', few['low'] is None and few['reason'], few)
none = prices.retention(renewal_answer([(100, 10, 0)], title='Weekly'), 'Utilities', 'North America', 'direct')
check('retention with no annual plan: no verdict', none['low'] is None and none['reason'], none)
other = prices.retention(renewal_answer([(100, 1, 0)] * 2), 'Weather', 'North America', 'after trial')
check('retention, a category outside the report: All categories',
      other['row'] == ['All categories', 'North America', 'after trial'] and other['low'] is True, other)
with tempfile.TemporaryDirectory() as t:
    f = pathlib.Path(t) / 'renewal.json'
    f.write_text(json.dumps(renewal_answer([(100, 1, 0)] * 2)))
    p = subprocess.run([sys.executable, '-I', str(SCRIPT), 'retention', '--conversion', str(f), '--region', 'Europe',
                        '--start', 'direct'], capture_output=True, text=True)
    out = json.loads(p.stdout) if p.returncode == 0 else {}
    check('retention CLI: exit 0, All categories without --category', out.get('row') == ['All categories', 'Europe', 'direct'],
          p.stdout + p.stderr)
    p = subprocess.run([sys.executable, '-I', str(SCRIPT), 'retention', '--conversion', str(f), '--region', 'Mars',
                        '--start', 'direct'], capture_output=True, text=True)
    check('retention CLI: an unknown region is refused', p.returncode == 2 and 'Mars' in p.stderr, p.stderr)

if failures:
    print(f'\n{len(failures)} failed')
    sys.exit(1)
print('\nOK')
