#!/usr/bin/env python3
"""Calibration for the fake-carousel checks in `references/verify-config.py`.

Repo-only, like everything under `tests/`. It runs the shipped script as a subprocess --
never imports it, so nothing writes a `__pycache__` into `references/`, which the
copy-install path would ship.

Why this file exists. A first anti-fake guard shipped in 2026-08 and a user reported the
skill still faking the element. Rebuilding `tests/fixtures/reviews-carousel.json` as the
fakes an agent would plausibly write measured **1 of 7 caught**: the check keyed on one
shape only -- three or more leaf `stack`s, both axes fixed and EQUAL, at most 12pt, rounded.
Every miss below is an ordinary authoring choice, not an exotic one, which is the whole
lesson: a guard calibrated against a single remembered shape tests the memory, not the trap.

Both directions are asserted, and they matter equally. A check that misses its defect buys
nothing over shipping the fake; a check that fires on a real export gets ignored within a
day, and then it misses its defect too.

    FIRES   -- an injected fake must be reported, matching a fragment
    SILENT  -- every real export, tracked and raw, must stay clean

Usage: python3 tests/test-fake-carousel.py     # 0 all pass, 1 a case regressed
"""
import copy, glob, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')
AUDIT = os.path.join(ROOT, 'plugin', 'skills', 'flow-audit', 'references', 'audit-flow.py')
CORPUS = os.path.join(ROOT, 'tests', 'fixtures')
RAW = os.path.join(ROOT, 'tests', 'fixtures-raw')
CAROUSEL = os.path.join(CORPUS, 'reviews-carousel.json')

FAKE = 'FAKE CAROUSEL'
OVERFLOW = 'swipeable row hand-built as a static one'

fails = []


def run(doc):
    """(error lines, warning lines) the shipped script prints for `doc`."""
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, 'c.json')
        json.dump(doc, open(p, 'w'))
        r = subprocess.run([sys.executable, VERIFY, p], capture_output=True, text=True)
    if 'Traceback' in r.stderr:
        raise AssertionError(f'verify-config.py crashed:\n{r.stderr}')
    errs = [l.split('ERROR:', 1)[1].strip() for l in r.stdout.splitlines() if 'ERROR:' in l]
    warns = [l.split('warning:', 1)[1].strip() for l in r.stdout.splitlines() if 'warning:' in l]
    return errs, warns


def fires(name, doc, fragment, level='error'):
    errs, warns = run(doc)
    lines = errs if level == 'error' else warns
    if not any(fragment in l for l in lines):
        fails.append(f'{name}: expected a {level} containing {fragment!r}, '
                     f'got errors={errs!r} warnings={warns!r}')
        print(f'  FAIL  {name}')
    else:
        print(f'  ok    {name}')


def silent(name, doc):
    errs, warns = run(doc)
    hits = [l for l in errs + warns if FAKE in l or OVERFLOW in l]
    if hits:
        fails.append(f'{name}: expected no fake-carousel finding, got {hits!r}')
        print(f'  FAIL  {name}')
    else:
        print(f'  ok    {name}')


# ------------------------------------------------------------------ building the fakes
def dot(i, w=8, h=8, r=4):
    return {'id': f'el_dot{i}', 'type': 'stack', 'states': [], 'props': {
        'position': {'type': 'relative'},
        'width': {'type': 'fixed', 'value': w},
        'height': {'type': 'fixed', 'value': h},
        'borderRadius': {'tl': r, 'tr': r, 'bl': r, 'br': r},
        'fill': [{'type': 'color', 'color': {'type': 'color-style', 'colorId': 'muted'}}]}}


def icon_dot(i, name='Circle', size=8):
    return {'id': f'el_dot{i}', 'type': 'icon', 'states': [], 'props': {
        'position': {'type': 'relative'},
        'icon': {'type': 'phosphor', 'name': name, 'size': size, 'weight': 'fill',
                 'color': {'type': 'color-style', 'colorId': 'muted'}}}}


def text_dots(s='● ○ ○'):
    return {'id': 'el_dottext', 'type': 'text', 'states': [], 'props': {
        'position': {'type': 'relative'},
        'width': {'type': 'hug'}, 'height': {'type': 'hug'},
        'layout': 'auto-height',
        'content': {'_localizable': True, 'values': {'en': [
            {'type': 'paragraph', 'content': [{'type': 'text', 'text': s}]}]}}}}


def fake(dots=(), *, keep_slides=1, card_w=None, gap=12):
    """`reviews-carousel.json` with the carousel replaced by a static row + hand-built dots."""
    d = json.load(open(CAROUSEL))
    d = d.get('config', d)
    s = d['screens'][0]
    m, h = s['elements']['map'], s['elements']['hierarchy']
    car = next(c for c in h['children'] if m.get(c['id'], {}).get('type') == 'carousel')
    slides = car['children'][:keep_slides]
    del m[car['id']]

    row = {'id': 'el_fakerow', 'type': 'stack', 'states': [], 'props': {
        'position': {'type': 'relative'},
        'width': {'type': 'fill'}, 'height': {'type': 'fixed', 'value': 150},
        'layout': {'direction': 'horizontal', 'distribution': {'type': 'gap', 'gap': gap}}}}
    m['el_fakerow'] = row
    if card_w is not None:                      # equal fixed-width cards, the peek shape
        for c in slides:
            m[c['id']]['props']['width'] = {'type': 'fixed', 'value': card_w}

    kids = [{'id': 'el_fakerow', 'children': slides}]
    if dots:
        strip = {'id': 'el_dotrow', 'type': 'stack', 'states': [], 'props': {
            'position': {'type': 'relative'},
            'width': {'type': 'hug'}, 'height': {'type': 'hug'},
            'layout': {'direction': 'horizontal', 'distribution': {'type': 'gap', 'gap': 6}}}}
        m['el_dotrow'] = strip
        for dd in dots:
            m[dd['id']] = dd
        kids.append({'id': 'el_dotrow', 'children': [{'id': dd['id']} for dd in dots]})
    h['children'] = [c for c in h['children'] if c['id'] != car['id']] + kids
    return d


# ---------------------------------------------------------------- SILENT: the real corpus
print('SILENT on every real export (the false-positive half):')
for path in sorted(glob.glob(os.path.join(CORPUS, '*.json'))):
    silent(f'tracked {os.path.basename(path)}', json.load(open(path)))
for path in sorted(glob.glob(os.path.join(RAW, '*.json'))):
    silent(f'raw {os.path.basename(path)}', json.load(open(path)))

# The element the whole check is about must not trip it. `reviews-carousel.json` is a REAL
# carousel drawing its own dots and containing no dot `stack` at all -- if this ever fires,
# the guard has started punishing the shape it exists to recommend.
silent('a real `carousel` (the recommended shape)', json.load(open(CAROUSEL)))

# ---------------------------------------------------- SILENT: the near misses that are legal
# Five `Star` icons in a row is a rating, not an indicator -- `ue-review` ships exactly this,
# so keying on small icons WITHOUT a name filter would fire on every review card in the corpus.
silent('a five-star rating row (small icons, not dot-shaped)',
       fake([icon_dot(i, name='Star', size=24) for i in range(5)]))
# A row of two ordinary cards that FITS the viewport is an ordinary layout.
silent('two 180pt cards side by side (fits the viewport)', fake(keep_slides=2, card_w=180))

# ------------------------------------------------------- FIRES: one injected fake each
print('\nFIRES on an injected fake (the false-negative half):')

fires('three identical 8x8 rounded dot stacks (the only shape the old check caught)',
      fake([dot(i) for i in range(3)]), FAKE)
fires('an ACTIVE dot drawn as a wider pill (20x8) beside two round ones',
      fake([dot(0, w=20, h=8), dot(1), dot(2)]), FAKE)
fires('dots drawn as small phosphor `Circle` icons',
      fake([icon_dot(i) for i in range(3)]), FAKE)
fires('dots drawn as one text node of bullet glyphs',
      fake([text_dots()]), FAKE)
fires('14pt dots, one size over the old <=12 cap',
      fake([dot(i, w=14, h=14, r=7) for i in range(3)]), FAKE)
fires('a TWO-slide carousel, so only two dots (the old check needed three)',
      fake([dot(i) for i in range(2)]), FAKE)
fires('no dots at all: three 300pt cards in a row wider than the screen',
      fake(keep_slides=3, card_w=300), OVERFLOW, level='warning')

# ---------------------------------------------------------------------- artwork, not indicators
# An indicator row encodes POSITION with interchangeable markers -- at most two heights, active
# and inactive. A row of small bars in many heights encodes MAGNITUDE, and no `carousel` could
# replace it. Measured: every stack-based fake above has exactly ONE distinct height (the wider
# pill differs in WIDTH only); a waveform read off a real reference has NINE.
#
# This is finding 19's own lesson applied to finding 19's own widened guard. 6 of 6 agents in the
# 2026-09-02 GREEN round hit it as a false positive at ERROR severity, and it changed real output
# in both arms -- one dropped its bars' corner radius purely to quiet the checker, another
# abandoned the waveform and shipped an image placeholder instead, calling it a real fidelity loss.
_WAVE = [6, 10, 16, 8, 20, 12, 26, 14, 22, 9, 28, 18, 24, 11, 19, 7, 15, 21, 13, 17, 6, 10, 8]
silent('a 23-bar audio waveform — many heights, so magnitude not position',
       fake([dot(i, w=3, h=h, r=2) for i, h in enumerate(_WAVE)]))
silent('an 8-bar equalizer — the same shape, fewer bars',
       fake([dot(i, w=4, h=h, r=2) for i, h in enumerate((4, 9, 13, 6, 11, 3, 8, 14))]))

# An equalizer drawn as columns of EQUAL blocks: each column is a vertical stack of identical
# rounded leaves, so the heights guard above never sees more than one height. An indicator row
# runs across; a column of blocks is a level, not a page.
def column(blocks):
    d = fake([dot(i, w=12, h=6, r=2) for i in range(blocks)])
    m = d['screens'][0]['elements']['map']
    m['el_dotrow']['props']['layout']['direction'] = 'vertical'
    return d
silent('an equalizer bar drawn as a column of five equal blocks', column(5))
silent('a column of two equal blocks', column(2))

# A palette or theme picker: small round swatches, each its own colour. An indicator row has
# two colours at most, active and inactive.
def swatches(colours):
    d = fake([dot(i, w=12, h=12, r=6) for i in range(len(colours))])
    for i, c in enumerate(colours):
        d['screens'][0]['elements']['map'][f'el_dot{i}']['props']['fill'] = [
            {'type': 'color', 'color': {'type': 'hex', 'value': c}}]
    return d
silent('five colour swatches in a palette row', swatches(['#E53935', '#FB8C00', '#FDD835',
                                                          '#43A047', '#1E88E5']))
fires('three dots in two colours, active and inactive, still fire',
      swatches(['#111111', '#CCCCCC', '#CCCCCC']), FAKE)

# The boundary is deliberately two, so an active dot MAY be a different height from the
# inactive ones without the row becoming artwork.
fires('an active dot taller than the others — two heights is still an indicator row',
      fake([dot(0, w=8, h=12, r=4), dot(1), dot(2)]), FAKE)

# `DotOutline` is the inactive dot in phosphor's own set, so the name filter must carry it.
fires('inactive dots drawn as `DotOutline` icons',
      fake([icon_dot(i, name='DotOutline') for i in range(3)]), FAKE)

# ------------------------------------------------------------ separators in a link row
# patterns.md names `Restore · Terms · Privacy` as a legitimate row, and a dot between two links
# is drawn the same ways an indicator dot is: a small rounded stack, a phosphor `Dot`, a `·` text.
# One dot per GAP between items that carry text is a separated list; an indicator row's dots sit
# side by side. A `·` text was also read across every locale at once, so one separator in a
# three-language flow counted as three bullets and fired alone.
def word(w, locales=('en',)):
    t = text_dots(w)
    t['props']['content']['values'] = {
        l: [{'type': 'paragraph', 'content': [{'type': 'text', 'text': w}]}] for l in locales}
    return t


def row(items):
    """`fake()` (no carousel, no dots) plus one horizontal row of `items`, in order."""
    d = fake()
    s = d['screens'][0]
    m, h = s['elements']['map'], s['elements']['hierarchy']
    m['el_links'] = {'id': 'el_links', 'type': 'stack', 'states': [], 'props': {
        'position': {'type': 'relative'}, 'width': {'type': 'hug'}, 'height': {'type': 'hug'},
        'layout': {'direction': 'horizontal', 'distribution': {'type': 'gap', 'gap': 8}}}}
    for n, e in enumerate(items):
        e['id'] = f'el_item{n}'
        m[e['id']] = e
    h['children'].append({'id': 'el_links', 'children': [{'id': e['id']} for e in items]})
    return d


def links(sep, locales=('en',)):
    return row([word('Restore', locales), sep(), word('Terms', locales), sep(),
                word('Privacy', locales)])


tiny = lambda: dot(0, w=4, h=4, r=2)

print('\nSILENT on separators between links:')
silent('Restore · Terms · Privacy with 4pt rounded stack separators', links(tiny))
silent('the same row with phosphor `Dot` icon separators',
       links(lambda: icon_dot(0, name='Dot', size=12)))
silent('a `·` text separator in a three-language flow (one dot per locale, not three)',
       links(lambda: word('·', ('en', 'de', 'fr')), ('en', 'de', 'fr')))
fires('two dots side by side between two links are still an indicator row',
      row([word('Restore'), tiny(), tiny(), word('Terms')]), FAKE)
fires('dots after the last link, with nothing after them, still fire',
      row([word('Restore'), tiny(), word('Terms'), tiny(), tiny()]), FAKE)
fires('a three-bullet text still fires in a three-language flow',
      fake([word('● ○ ○', ('en', 'de', 'fr'))]), FAKE)

# ------------------------------------------------------------------ the crash this cost once
# `props.layout` is a bare STRING ('auto-height') on a text element. Assuming a dict crashed
# the checker on every real config -- and a crash reads as a broken document, not a broken
# check, so it is asserted here rather than left to the corpus pass.
_d = fake([dot(i) for i in range(3)])
_d['screens'][0]['elements']['map']['el_dottext'] = text_dots()
_d['screens'][0]['elements']['hierarchy']['children'].append({'id': 'el_dottext'})
fires('a text element (props.layout is a string) does not crash the walk', _d, FAKE)

# ------------------------------------------------- the same trap, through `flow-audit`
# `flow-audit` is a separate skill with its own copy of the rule (each skill directory has
# to be self-contained). It was blind to this entirely until 2026-08-28, so the read-only
# auditor certified fake sliders as production-ready. Asserted here rather than in
# `test-audit-flow.py` so one file owns the trap in both directions and both skills.
print('\nthe same fakes, through `flow-audit`:')


def audits(name, doc, expect=True):
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, 'c.json')
        json.dump(doc, open(p, 'w'))
        r = subprocess.run([sys.executable, AUDIT, p, '--json'], capture_output=True,
                           text=True)
    if 'Traceback' in r.stderr:
        fails.append(f'{name}: audit-flow.py crashed:\n{r.stderr}')
        print(f'  FAIL  {name}')
        return
    # Keyed on the CHECK NAME, never on the message wording: the wording is written
    # for the person reading the report and is free to change.
    hit = any(f['check'] == 'fake-carousel' for f in json.loads(r.stdout)['findings'])
    if hit is not expect:
        fails.append(f'{name}: expected fired={expect}, got {hit}')
        print(f'  FAIL  {name}')
    else:
        print(f'  ok    {name}')


audits('three round dot stacks', fake([dot(i) for i in range(3)]))
audits('an active pill beside two dots', fake([dot(0, w=20, h=8), dot(1), dot(2)]))
audits('phosphor `Circle` icon dots', fake([icon_dot(i) for i in range(3)]))
audits('a text node of bullet glyphs', fake([text_dots()]))
audits('three 300pt cards wider than the screen', fake(keep_slides=3, card_w=300))
audits('five colour swatches are NOT flagged',
       swatches(['#E53935', '#FB8C00', '#FDD835', '#43A047', '#1E88E5']), expect=False)
audits('a real carousel is NOT flagged', json.load(open(CAROUSEL)), expect=False)
audits('Restore · Terms · Privacy with stack separators is NOT flagged', links(tiny),
       expect=False)
audits('the same row with `Dot` icon separators is NOT flagged',
       links(lambda: icon_dot(0, name='Dot', size=12)), expect=False)
audits('two dots side by side between two links still fire',
       row([word('Restore'), tiny(), tiny(), word('Terms')]))
for _p in sorted(glob.glob(os.path.join(CORPUS, '*.json'))):
    audits(f'silent on {os.path.basename(_p)}', json.load(open(_p)), expect=False)

print('\na step indicator is not a fake slider:')
def colour_dot(i, active):
    """A round dot whose active state is its colour alone, not its width."""
    d = dot(i)
    d['props']['fill'][0]['color']['colorId'] = 'accent' if active else 'muted'
    return d


def stepper(positions, n=3, by_colour=False, chip=False):
    """One screen per entry in `positions`, each with the same `n`-marker row and the
    active marker at that index -- Lingua Pro's "Progress dots", screen by screen. The
    active marker is a wide pill, or with `by_colour` a dot in another colour, or with
    `chip` a wider chip holding the step number as a child text."""
    base = fake([dot(0), dot(1), dot(2)])
    screens = []
    for k, pos in enumerate(positions):
        row = ([colour_dot(i, i == pos) for i in range(n)] if by_colour else
               [dot(i, w=(40 if chip else 26) if i == pos else 8, h=(20 if chip else 4) if i == pos else 4, r=999)
                for i in range(n)])
        doc = fake(row)
        if chip:
            m = doc['screens'][0]['elements']['map']
            m['el_chiptext'] = {'id': 'el_chiptext', 'type': 'text', 'states': [], 'props': {
                'position': {'type': 'relative'}, 'width': {'type': 'hug'},
                'height': {'type': 'hug'}, 'layout': 'auto-height',
                'content': {'_localizable': True, 'values': {'en': [
                    {'type': 'paragraph', 'content': [{'type': 'text', 'text': str(pos + 1)}]}]}}}}
            strip = next(c for c in doc['screens'][0]['elements']['hierarchy']['children']
                         if c['id'] == 'el_dotrow')
            strip['children'][pos]['children'] = [{'id': 'el_chiptext'}]
        blob = json.dumps(doc['screens'][0]).replace('"el_', f'"el_s{k}')
        scr = json.loads(blob)
        scr['id'] = f'scr_step{k}'
        scr['caption'] = f'Step {k + 1}'
        screens.append(scr)
    base['screens'] = screens
    return base

silent('a row whose active marker moves across three screens (a step indicator)',
       stepper([0, 1, 2]))
audits('...and flow-audit agrees', stepper([0, 1, 2]), expect=False)
fires('the same row copied unchanged onto two screens still fires (a copied fake slider)',
      stepper([0, 0]), FAKE)
audits('...and flow-audit agrees', stepper([0, 0]))
fires('one screen with an active pill still fires (nothing to compare it with)',
      stepper([1]), FAKE)
# Two markers: each differs from the other, so neither is the odd one out by count.
silent('two dots whose active colour moves across two screens (a step indicator)',
       stepper([0, 1], n=2, by_colour=True))
audits('...and flow-audit agrees', stepper([0, 1], n=2, by_colour=True), expect=False)
fires('the same two dots copied unchanged onto two screens still fire',
      stepper([1, 1], n=2, by_colour=True), FAKE)
audits('...and flow-audit agrees', stepper([1, 1], n=2, by_colour=True))
# The active marker is a chip with the step number inside: it has children, so it is no leaf.
silent('a step row whose active marker is a chip with a child moves across three screens',
       stepper([0, 1, 2], chip=True))
audits('...and flow-audit agrees', stepper([0, 1, 2], chip=True), expect=False)
fires('the same chip row copied unchanged onto two screens still fires',
      stepper([1, 1], chip=True), FAKE)

print()
if fails:
    print(f'{len(fails)} FAILED')
    for f in fails:
        print('  -', f)
    sys.exit(1)
print('all checks passed')
