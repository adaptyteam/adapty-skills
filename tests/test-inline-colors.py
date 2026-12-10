#!/usr/bin/env python3
"""Calibration for per-state inline colours: `verify-config.py` and `flowkit.on_selected(inline_colors=)`.

Repo-only. Runs the shipped checker as a subprocess, so nothing writes a `__pycache__` into
`references/`; flowkit is imported from a temporary copy for the same reason.

A text has one rich-text content for all its states, so a span's own colour is drawn in every
state; a state recolours it with `propsByState.<state>.inlineColors: [{from, to}]`, matched by
colour (flow-schema.md, trap 31). The cases inject into a real export: a quiz answer's text in a
selectable, given a coloured span and a selected look.

    WARNS   -- a state that swaps the text between dark and light while a span keeps its colour
               and the state has no `inlineColors`; `inlineColors` in the base props, on a
               non-text, on a conditional text, on a text inside a timer; an entry whose `from`
               matches no span (also a hex against the theme colour with that hex), maps a colour
               to itself, repeats a `from`, is not a colour, misses `to`, carries an extra key;
               a list that is not a list
    SILENT  -- the same swap with `inlineColors` covering the span; a state that changes the text
               by a shade (no swap); a span that already reads as the state's colour; a text with
               no coloured span; a state with a gradient colour; `#fff` matching `#FFFFFF`; every
               real export
    HELPER  -- on_selected(inline_colors={...}) writes the shape the checker accepts; it raises on
               a new solid colour over coloured spans without inline_colors, on a key no span has,
               on a colour mapped to itself, on a non-text, on a conditional text; {} keeps them

Usage: python3 tests/test-inline-colors.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, importlib.util, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFS = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
VERIFY = os.path.join(REFS, 'verify-config.py')
CORPUS = os.path.join(ROOT, 'tests', 'fixtures')
QUIZ = os.path.join(CORPUS, 'onboarding-quiz-paywall.json')
SCREEN, CARD, TEXT = 'scr_oAPBHPa7', 'el_7xR3X1HUGD', 'el_mCkahCW1dF'

TRAP = re.compile(r'trap 31')
SWAP = re.compile(r'swaps the text between dark and light')
INLINE = re.compile(r'inlineColors')

fails = []


def load(path):
    d = json.load(open(path))
    return d.get('config', d) if 'screens' not in d else d


def run(doc):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'c.json')
        json.dump(doc, open(path, 'w'))
        r = subprocess.run([sys.executable, VERIFY, path], capture_output=True, text=True)
    if 'Traceback' in r.stderr or 'CHECKER ERROR' in r.stdout:
        raise AssertionError(f'verify-config.py crashed:\n{r.stdout}\n{r.stderr}')
    return r.stdout


def lines(out, rx):
    return [ln.strip() for ln in out.splitlines() if rx.search(ln)]


def check(name, ok, detail=''):
    print(f'  {"ok  " if ok else "FAIL"}  {name}')
    if not ok:
        fails.append(f'{name}: {detail}')


def style(cid):
    return {'type': 'color-style', 'colorId': cid}


def hexc(h, op=None):
    return {'type': 'hex', 'hex': h, **({'opacity': op} if op is not None else {})}


def doc(span=style('accent'), base=style('gray-800'), state=style('white'), inline=None,
        extra=None):
    """The quiz answer text, with a coloured span in its catalog entry and a selected look."""
    d = copy.deepcopy(load(QUIZ))
    s = next(x for x in d['screens'] if x['id'] == SCREEN)
    e = s['elements']['map'][TEXT]
    e['props']['color'] = base
    over = {} if state is None else {'color': state}
    if inline is not None:
        over['inlineColors'] = inline
    if extra:
        over.update(extra)
    e['propsByState'] = {'selected': over} if over else {}
    entry = d['localization']['content'][e['props']['content']['_lid']]
    if span is not None:
        for blocks in entry['values'].values():
            attrs = {'bold': True, 'italic': False, 'underline': False, 'strikethrough': False}
            if span != 'plain':                      # 'plain': the word is there, its colour gone
                attrs['color'] = span
            blocks[0]['content'].append({'type': 'text', 'text': ' -50%', 'attrs': attrs})
    return d


def text_of(d):
    s = next(x for x in d['screens'] if x['id'] == SCREEN)
    return s['elements']['map'][TEXT], s


def run_base(doc_, base):
    with tempfile.TemporaryDirectory() as tmp:
        p, b = os.path.join(tmp, 'c.json'), os.path.join(tmp, 'base.json')
        json.dump(doc_, open(p, 'w'))
        json.dump(base, open(b, 'w'))
        r = subprocess.run([sys.executable, VERIFY, '--baseline', b, p], capture_output=True, text=True)
    if 'Traceback' in r.stderr or 'CHECKER ERROR' in r.stdout:
        raise AssertionError(f'verify-config.py crashed:\n{r.stdout}\n{r.stderr}')
    return r.stdout


def warns(name, d, rx, *fragments):
    got = lines(run(d), rx)
    ok = bool(got) and all(any(f in g for g in got) for f in fragments)
    check(name, ok, got or 'no warning')


def silent(name, d, rx=TRAP):
    got = lines(run(d), rx)
    check(name, not got, got)


print('\nverify-config.py')
warns('a swap to white with an accent span and no inlineColors', doc(), SWAP,
      "keep theme colour 'accent'", 'el_mCkahCW1dF')
warns('a swap with a hex span', doc(span=hexc('#22AA55')), SWAP, '#22AA55')
silent('the swap with inlineColors covering the span',
       doc(inline=[{'from': style('accent'), 'to': style('white')}]))
silent('a state that changes the text by a shade (gray-800 to gray-900)', doc(state=style('gray-900')))
silent('a muted grey turning near-black is no swap (gray-500 to gray-900)',
       doc(base=style('gray-500'), state=style('gray-900')))
warns('a text with no colour of its own turning white', doc(base=None, state=style('white')), SWAP,
      'no colour of its own')
silent('a span that already reads as the state colour in both appearances', doc(span=style('gray-100')))
warns('a light hex span that reads as white only in light mode', doc(span=hexc('#FAFAFA')), SWAP, '#FAFAFA')
silent('a text with no coloured span', doc(span=None))
silent('a state with a gradient colour', doc(state={'type': 'gradient', 'angle': 90, 'stops': [
    {'color': hexc('#FF5F6D'), 'position': 0}, {'color': hexc('#FFC371'), 'position': 1}]}))
silent('#fff matches #FFFFFF', doc(span=hexc('#fff'), inline=[{'from': hexc('#FFFFFF'), 'to': style('accent')}]))
silent('an opacity left out matches 100', doc(span=hexc('#22AA55'),
                                               inline=[{'from': hexc('#22aa55', 100), 'to': style('white')}]))

d = doc()
text_of(d)[0]['props']['inlineColors'] = [{'from': style('accent'), 'to': style('white')}]
warns('inlineColors in the base props', d, TRAP, 'base props')
d = doc(state=None)
card = text_of(d)[1]['elements']['map'][CARD]
card['propsByState']['selected']['inlineColors'] = [{'from': style('accent'), 'to': style('white')}]
warns('inlineColors on a selectable', d, TRAP, 'only a `text` has')
warns('a from that no span has', doc(inline=[{'from': style('gray-500'), 'to': style('white')}]),
      TRAP, "theme colour 'gray-500' in any language", "theme colour 'accent'")
warns('a hex from against a span on the theme colour with that hex',
      doc(inline=[{'from': hexc('#007AFF'), 'to': style('white')}]), TRAP,
      'is not the theme colour with that hex')
warns('a colour mapped to itself', doc(inline=[{'from': style('accent'), 'to': style('accent')}]),
      INLINE, 'to itself')
warns('a repeated from', doc(inline=[{'from': style('accent'), 'to': style('white')},
                                    {'from': style('accent'), 'to': style('gray-100')}]),
      INLINE, 'Keep one entry per colour')
warns('a self-mapped entry before a real one: canvas and phone differ',
      doc(inline=[{'from': style('accent'), 'to': style('accent')},
                  {'from': style('accent'), 'to': style('white')}]), INLINE, 'can differ')
warns('a gradient to', doc(inline=[{'from': style('accent'), 'to': {'type': 'gradient'}}]), INLINE,
      '.to is not one readable colour')
warns('an empty hex to', doc(inline=[{'from': style('accent'), 'to': hexc('')}]), INLINE,
      '.to is not one readable colour')
warns('a hex that is no hex', doc(inline=[{'from': style('accent'), 'to': hexc('#GGGGGG')}]), INLINE,
      '.to is not one readable colour')
warns('an entry with no to', doc(inline=[{'from': style('accent')}]), INLINE, 'needs both')
warns('an extra key', doc(inline=[{'from': style('accent'), 'to': style('white'), 'id': 1}]),
      INLINE, "carries 'id'")
warns('not a list', doc(inline={'accent': 'white'}), TRAP, 'is not a list')

d = doc(inline=[{'from': style('accent'), 'to': style('white')}])
e, s = text_of(d)
ref = e['props']['content']['_lid']
d['localization']['content'][ref + '_b'] = copy.deepcopy(d['localization']['content'][ref])
e['props']['content'] = {'type': 'switch', 'cases': [[
    {'type': '==', 'left': {'type': 'const', 'value': 1}, 'right': {'type': 'const', 'value': 1}},
    {'type': 'const', 'value': {'_lid': ref}}]],
    'default': {'type': 'const', 'value': {'_lid': ref + '_b'}}}
warns('inlineColors on a conditional text', d, TRAP, 'conditional')
text_of(d)[0]['propsByState']['selected'].pop('inlineColors')
warns('a swap on a conditional text: own-text advice', d, SWAP, 'This text is conditional')

d = doc(inline=[{'from': style('accent'), 'to': style('white')}])
s = text_of(d)[1]
s['elements']['map']['el_TimerWrap1'] = {
    'id': 'el_TimerWrap1', 'type': 'timer', 'states': [], 'props': {
        'customId': 'offer', 'duration': {'days': 0, 'hours': 1, 'minutes': 0, 'seconds': 0},
        'behavior': 'start_at_every_appear', 'width': {'type': 'fill'}, 'height': {'type': 'hug'},
        'position': {'type': 'relative'},
        'layout': {'direction': 'vertical', 'alignH': 'start', 'alignV': 'start',
                   'distribution': {'type': 'gap', 'gap': 0}}}}


def wrap(n):
    for i, c in enumerate(n.get('children') or []):
        if c.get('id') == TEXT:
            n['children'][i] = {'id': 'el_TimerWrap1', 'children': [c]}
            return True
        if wrap(c):
            return True
    return False


wrap(s['elements']['hierarchy'])
out = run(d)
check('inlineColors on a text with no digits inside a timer is an error (it shows empty)',
      any(ln.strip().startswith('ERROR') and 'shows the text empty' in ln for ln in out.splitlines()),
      lines(out, TRAP))
tx = text_of(d)[0]
over = tx['propsByState']['selected']
over['inlineColors'] = []
silent('an empty list inside a timer', d)
over.pop('inlineColors')
warns('a swap inside a timer with no inlineColors: own-text advice', d, SWAP, 'their own `text`')
ref = tx['props']['content']['_lid']
d['localization']['content'][ref]['values']['en'][0]['content'].append(
    {'type': 'token', 'attrs': {'token': 'timer_seconds'}})
over['inlineColors'] = [{'from': style('accent'), 'to': style('white')}]
out = run(d)
check('inlineColors on a text with digits inside a timer is a warning',
      lines(out, re.compile('does not recolour a text inside a `timer`'))
      and not any(ln.strip().startswith('ERROR') and 'trap 31' in ln for ln in out.splitlines()),
      lines(out, TRAP))

LOST = re.compile(r'had its own colour in the baseline')
before = doc(state=None)
check('a word whose colour was removed while a state recolours the text (against the baseline)',
      bool(lines(run_base(doc(span='plain'), before), LOST)), 'no warning')
check('the same edit with the colour kept and inlineColors: silent',
      not lines(run_base(doc(inline=[{'from': style('accent'), 'to': style('white')}]), before), LOST),
      'warned')
check('a removed colour with no state recolouring the text: silent',
      not lines(run_base(doc(span='plain', state=None), before), LOST), 'warned')
check('the fetched flow against itself: silent', not lines(run_base(before, before), LOST), 'warned')
check('no baseline: silent', not lines(run(doc(span='plain')), LOST), 'warned')

for path in sorted(glob.glob(os.path.join(CORPUS, '*.json'))):
    silent(f'{os.path.basename(path)} (real export)', load(path))
    check(f'{os.path.basename(path)} against itself as baseline',
          not lines(run_base(load(path), load(path)), TRAP), 'warned')

print('\nflowkit')
with tempfile.TemporaryDirectory() as tmp:
    shutil.copy(os.path.join(REFS, 'flowkit.py'), tmp)
    for name in os.listdir(REFS):
        if name.endswith('.py') and name != 'flowkit.py':
            shutil.copy(os.path.join(REFS, name), tmp)
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('flowkit', os.path.join(tmp, 'flowkit.py'))
    fk = importlib.util.module_from_spec(spec)
    sys.path.insert(0, tmp)
    spec.loader.exec_module(fk)

    def card_text(**kw):
        return fk.text(fk.rich('Annual', fk.Span(' -50%', bold=True, color='accent')),
                       color_id='gray-800', **kw)

    def raises(name, fn, exc, fragment):
        try:
            fn()
        except exc as e:
            check(name, fragment in str(e), str(e))
            return
        check(name, False, 'did not raise')

    t = fk.on_selected(card_text(), color=fk.color('white'), inline_colors={'accent': 'white'})
    over = t['propsByState']['selected']
    check('inline_colors writes {from, to} theme colours',
          over.get('inlineColors') == [{'from': style('accent'), 'to': style('white')}], over)
    kept = fk.on_selected(card_text(), color=fk.color('white'), inline_colors={})
    check('inline_colors={} keeps the spans and writes an empty list',
          kept['propsByState']['selected'].get('inlineColors') == [], kept['propsByState'])
    silent('an empty list in a real export: the decision to keep them',
           doc(inline=kept['propsByState']['selected']['inlineColors']))
    hx = fk.on_selected(card_text(), inline_colors={'accent': '#FFFFFF'})
    check('a "#RRGGBB" value is a hex colour',
          hx['propsByState']['selected']['inlineColors'][0]['to'] == hexc('#FFFFFF'), hx['propsByState'])
    raises('a new colour over coloured spans needs inline_colors',
           lambda: fk.on_selected(card_text(), color=fk.color('white')), ValueError,
           'inline_colors={} to keep them')
    same = fk.on_selected(card_text(), color=fk.color('gray-800'))
    check('the base colour again needs no inline_colors', 'selected' in same['propsByState'], same)
    raises('a key no span has', lambda: fk.on_selected(card_text(), color=fk.color('white'),
                                                       inline_colors={'green': 'white'}),
           ValueError, "Its span colours: 'accent'")
    raises('a colour mapped to itself', lambda: fk.on_selected(card_text(), color=fk.color('white'),
                                                               inline_colors={'accent': 'accent'}),
           ValueError, 'to itself')
    raises('a non-text', lambda: fk.on_selected(fk.stack([]), inline_colors={'accent': 'white'}),
           ValueError, 'only a `text`')
    raises('a conditional text', lambda: fk.on_selected(
        fk.text(fk.switch_rich([(fk.eq(fk.lit(1), fk.lit(1)), [fk.Span('x', color='accent')])],
                               default=['y'])), inline_colors={'accent': 'white'}),
           ValueError, 'conditional')
    raises('a 3-digit hex key', lambda: fk.on_selected(card_text(), inline_colors={'#fff': 'white'}),
           ValueError, 'not one colour')
    raises('a hex that is no hex', lambda: fk.on_selected(card_text(), color=fk.color('white'),
                                                          inline_colors={'accent': '#GGGGGG'}),
           ValueError, 'not one colour')
    raises('inline_colors={} alone changes nothing', lambda: fk.on_selected(card_text(), inline_colors={}),
           ValueError, 'changes nothing')
    cond = fk.on_selected(fk.text(fk.switch_rich([(fk.eq(fk.lit(1), fk.lit(1)), [fk.Span('x', color='accent')])],
                                                 default=['y']), color_id='gray-800'),
                          color=fk.color('white'), inline_colors={})
    check('{} on a conditional text writes no list', 'inlineColors' not in cond['propsByState']['selected'],
          cond['propsByState'])
    raises('a timer refuses a child text that recolours its words',
           lambda: fk.timer([fk.on_selected(card_text(), color=fk.color('white'),
                                            inline_colors={'accent': 'white'}), fk.timer_digits()]),
           ValueError, 'inside a timer')
    raises('a gradient value', lambda: fk.on_selected(card_text(), inline_colors={
        'accent': {'type': 'gradient', 'angle': 90, 'stops': []}}), ValueError, 'not one colour')
    plain = fk.on_selected(fk.text(fk.rich('Annual'), color_id='gray-800'), color=fk.color('white'))
    check('a text with no coloured span takes color= alone',
          plain['propsByState']['selected'] == {'color': style('white')}, plain['propsByState'])

    keys = {h: fk._icolor_key(hexc(h)) for h in ('#fff', '#FFFFFF', '#fff8', '#FFFFFF88')}
    check('flowkit keys a short hex as its long form, with or without alpha, as the checker does',
          keys['#fff'] == keys['#FFFFFF'] and keys['#fff8'] == keys['#FFFFFF88']
          and keys['#fff'] != keys['#fff8'], keys)

    d = doc(inline=t['propsByState']['selected']['inlineColors'])
    silent('the helper\'s output in a real export', d)

print()
if fails:
    print(f'{len(fails)} case(s) regressed:')
    for f in fails:
        print('  -', f)
    sys.exit(1)
print('all cases pass')
