#!/usr/bin/env python3
"""Tests for plugin/skills/flow-generator/references/flowkit.py.

A shape helper that has drifted from the format is worse than no helper, because it is
confidently wrong at scale. So this asserts the invariants flowkit exists to guarantee, and
then puts its output through `flows config validate`'s schema check, when a CLI and a flow are given.

    python3 tests/test-flowkit.py

Exit codes follow the repo convention: 0 clean, 1 failures, 2 infrastructure problem.
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# a skills dir installs by plain copy, so a __pycache__ under references/ would SHIP with it
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references'))

import flowkit as fk  # noqa: E402

FAILURES = []


def check(name, cond, detail=''):
    if cond:
        print(f'  ok    {name}')
    else:
        print(f'  FAIL  {name}' + (f'   {detail}' if detail else ''))
        FAILURES.append(name)


def raises(fn, exc=ValueError):
    try:
        fn()
        return False
    except exc:
        return True


def _message(fn, exc=ValueError):
    """The text of the refusal, for the rows where the DIAGNOSTIC is the thing being tested.

    A bare `raises(...)` on a helper that forwards `**kw` tests the downstream signature rather
    than the guard — the trap this suite has already been caught by — and for a guard whose
    whole value is telling an author WHY, the message is the behaviour.
    """
    try:
        fn()
    except exc as caught:
        return str(caught)
    return ''


def sample():
    """A document exercising the pieces most likely to drift."""
    ids = fk.Ids('el_T')
    fk._ids = ids
    tick = fk.stack([fk.icon('Check', size_pt=15, color_id='on')],
                    fixed_w=26, fixed_h=26, corner=fk.radius(9999),
                    direction='horizontal', align_h='center', align_v='center',
                    visibility=fk.hidden(), caption='Tick',
                    props_by_state={'selected': {'visibility': fk.visible(),
                                                 'fill': fk.fill('accent')}})
    card = fk.product(
        [fk.stack([tick], height='fixed', fixed_h=26, direction='horizontal',
                  align_h='end', caption='Tick row'),
         fk.text(fk.rich('Individual'), preset='h1', color_id='ink'),
         fk.text(fk.rich('12 mo, ', fk.Span('$79.99', bold=True), ' or ',
                         fk.Var('0000.prod_price')),
                 preset='body', color_id='muted')],
        product_id='11111111-2222-3333-4444-555555555555', group_id='plans', default=True,
        padding=fk.pad(14, 16, 16, 14), corner=fk.radius(16), fill_=fk.fill('card'),
        border='accent', border_width=3, caption='Plan')
    cta = fk.stack([fk.text(fk.rich('Continue'), preset='body', color_id='on', align='center')],
                   direction='horizontal', align_h='center', align_v='center',
                   fixed_h=46, corner=fk.radius(9999), fill_=fk.fill('accent'),
                   position=fk.docked(bottom=18, left=16, right=16), caption='CTA',
                   actions=[fk.purchase('plans')])
    rail = fk.stack([], fixed_w=38, fixed_h=78, corner=fk.radius(16),
                    fill_=fk.gradient(180, ('#E1D6EB', 0), ('#EDE9F0', 1)), caption='Rail')
    countdown = fk.timer([fk.timer_digits(units=('minutes', 'seconds'), preset='body',
                                          color_id='ink')],
                         custom_id='offer', minutes=15, padding=fk.pad(12, 16, 16, 12),
                         corner=fk.radius(20), fill_=fk.fill('card'),
                         visibility=fk.visible(), caption='Countdown')
    reviews = fk.carousel(
        [fk.stack([fk.text(fk.rich(f'"Review {i}"'), preset='body', color_id='ink')],
                  fixed_w=340, fixed_h=120, corner=fk.radius(16), fill_=fk.fill('card'),
                  padding=fk.pad(16, 16, 16, 16), caption=f'Slide {i}')
         for i in (1, 2, 3)],
        slide_w=340, slide_h=120, caption='Reviews')
    return fk.config(
        screens=[fk.screen('scr_main', [card, rail, cta, countdown, reviews], caption='Plans',
                           fill_=fk.fill('bg'), padding=fk.pad(0, 0, 0, 120),
                           selectable_groups=[{'id': 'plans', 'type': 'product'}])],
        colors=[('bg', 'Background', '#FFFFFF', '#101014'),
                ('card', 'Card', '#F3F6FB', '#1A1A20'),
                ('ink', 'Ink', '#111114', '#F5F5F7'),
                ('muted', 'Muted', '#5F6368', '#9AA0A8'),
                ('accent', 'Accent', '#4A6EBD', '#5C80CF'),
                ('on', 'On accent', '#FFFFFF', '#FFFFFF')],
        typography=[('h1', 'H1', 25, 'bold'), ('body', 'Body', 16, 'regular')],
        icons=[{'name': 'Check', 'weight': 'bold', 'raw': '<svg/>'}])


def main():
    cfg = sample()
    scr = cfg['screens'][0]
    node_map = scr['elements']['map']

    print('flowkit')
    # the invariant the module exists for: hierarchy and map must agree exactly
    seen = []

    def walk(node):
        if node['id'] != 'root':
            seen.append(node['id'])
        for kid in node.get('children', []):
            walk(kid)

    walk(scr['elements']['hierarchy'])
    check('hierarchy and map hold the same ids',
          sorted(seen) == sorted(node_map), f'{len(seen)} in tree vs {len(node_map)} in map')
    check('no id appears twice in the tree', len(seen) == len(set(seen)))
    check('no leftover _children in the map',
          not any('_children' in n for n in node_map.values()))
    leaf = fk.icon('Check', size_pt=15)
    check('a leaf element is map-ready: no _children key to strip before it goes into a map',
          '_children' not in leaf, sorted(leaf))

    # duplicate ids must raise, not silently drop an element
    try:
        dup = fk.stack([], node_id='el_dup')
        dup2 = fk.stack([], node_id='el_dup')
        fk.flatten([dup, dup2])
        check('flatten rejects a duplicate id', False, 'no error raised')
    except ValueError:
        check('flatten rejects a duplicate id', True)

    # The stamped version and the shapes that entitle the module to stamp it. These belong
    # together: the number is a claim about the document, so a test that pins it without
    # pinning the shapes would go green on a flow the builder then refuses to migrate.
    check('schemaVersion is 14', cfg['schemaVersion'] == 14)

    # Screen names (schemaVersion 14). Admission: external behavior -- the app opens a flow on a
    # screen by its name and the publish refuses a missing, bad or repeated name, so a config
    # flowkit builds must carry valid unique names, and the action id the flow sends itself on
    # each screen show must not be an author's.
    for label, caption, refusal, stored in (
            ('no caption', None, "argument: 'caption'", None),
            ('an empty name', '', 'is empty', None),
            ('a blank name', ' \u00a0\t', 'is empty', None),
            ('101 characters', 'N' * 101, 'longer than 100', None),
            ('an emoji', 'Plans \U0001F389', 'has an emoji', None),
            ('a zero-width space', 'Pla\u200bns', 'invisible', None),
            ('a line break', 'Two\nlines', 'invisible', None),
            ('100 characters', 'N' * 100, None, 'N' * 100),
            ('padding and a decomposed letter', ' Cafe\u0301 ', None, 'Caf\u00e9'),
            ('Cyrillic', '\u0422\u0430\u0440\u0438\u0444', None,
             '\u0422\u0430\u0440\u0438\u0444')):
        kw = {} if caption is None else {'caption': caption}
        if refusal:
            check(f'screen() refuses {label}',
                  refusal in _message(lambda: fk.screen('scr_n', [], **kw), (ValueError, TypeError)))
        else:
            check(f'screen() stores {label} as {stored!r}',
                  fk.screen('scr_n', [], **kw)['caption'] == stored)
    two = lambda a, b: fk.config(screens=[fk.screen('scr_a', [], caption=a),
                                          fk.screen('scr_b', [], caption=b)])
    for label, a, b, refused in (('two screens named Intro', 'Intro', 'Intro', True),
                                 ('the same name after a trim', 'Intro', ' Intro ', True),
                                 ('names that differ only in case', 'Plans', 'plans', False),
                                 ('Intro and Plans', 'Intro', 'Plans', False)):
        if refused:
            check(f'config() refuses {label}', 'unique in a flow' in _message(lambda: two(a, b)))
        else:
            check(f'config() accepts {label}', [x['caption'] for x in two(a, b)['screens']] == [a, b])
    # Admission: external behavior. "Send screen shown events" is off by default; only `true`
    # makes the flow send `adapty_screen_shown`, and the publish refuses a value that is not a
    # boolean.
    one = lambda **kw: fk.config(screens=[fk.screen('scr_a', [], caption='Intro')], **kw)
    for label, kw, want in (('no screen_shown_action', {}, None),
                            ('screen_shown_action=False', {'screen_shown_action': False}, None),
                            ('screen_shown_action=True', {'screen_shown_action': True}, True),
                            ("screen_shown_action='true'", {'screen_shown_action': 'true'}, 'refused'),
                            ('screen_shown_action=1', {'screen_shown_action': 1}, 'refused'),
                            ('screen_shown_action=None', {'screen_shown_action': None}, 'refused')):
        if want == 'refused':
            check(f'config() refuses {label}',
                  'screenShownAction' in _message(lambda: one(**kw)))
        elif want is None:
            check(f'config() with {label} leaves screenShownAction out',
                  'screenShownAction' not in one(**kw))
        else:
            check(f'config() with {label} writes screenShownAction: true',
                  one(**kw).get('screenShownAction') is True)
    check('custom_action() refuses the reserved id adapty_screen_shown',
          'reserved' in _message(lambda: fk.custom_action('adapty_screen_shown')))
    check('custom_action() takes a longer id that starts the same',
          fk.custom_action('adapty_screen_shown_2')['payload']['id'] == 'adapty_screen_shown_2')
    lz = cfg.get('localization') or {}
    check('locales and defaultLocale live under localization (013)',
          'locales' not in cfg and 'defaultLocale' not in cfg
          and isinstance(lz.get('locales'), list) and lz.get('defaultLocale') == 'en')
    inline = []

    def _inline(o):
        if isinstance(o, dict):
            if o.get('_localizable'):
                inline.append(o)
            for v in o.values():
                _inline(v)
        elif isinstance(o, list):
            for v in o:
                _inline(v)
    _inline(cfg['screens'])
    check('no inline localizable value survives config() (013)', not inline, f'{len(inline)} left')
    fills = [n['props']['fill'] for n in node_map.values() if 'fill' in n['props']]
    fills.append(scr['props']['fill'])
    check('every fill is an array (010)', all(isinstance(f, list) for f in fills),
          f'{sum(1 for f in fills if not isinstance(f, list))} non-array')
    check('every screen carries a products registry (012)',
          all(isinstance(s.get('products'), list) for s in cfg['screens']))

    # the divergence this module was built to kill
    spans = None
    catalog_content = lz.get('content') or {}
    for n in node_map.values():
        c = n['props'].get('content')
        entry = catalog_content.get(c['_lid']) if isinstance(c, dict) and '_lid' in c else None
        if entry and len(entry.get('values', {}).get('en', [])) == 1:
            content = entry['values']['en'][0]['content']
            if any(s.get('type') == 'variable' for s in content):
                spans = content
    check('rich() produced a span list containing a variable', spans is not None)
    if spans:
        kinds = [s['type'] for s in spans]
        check('Var -> variable node, Span -> text node',
              kinds == ['text', 'text', 'text', 'variable'], str(kinds))
        check('a Span carries its own colour only when asked',
              'color' not in spans[0]['attrs'])
        check('a bold Span sets bold', spans[1]['attrs']['bold'] is True)
    try:
        fk.rich('x', ('var', 'y'))
        check('rich() rejects an ambiguous bare tuple', False, 'tuple was accepted')
    except TypeError:
        check('rich() rejects an ambiguous bare tuple', True)

    # things the traps say must hold
    prod = [n for n in node_map.values() if n['type'] == 'product'][0]
    check('product carries groupId, default and product.id',
          prod['props']['groupId'] == 'plans' and prod['props']['default'] is True
          and 'id' in prod['props']['product'])
    check('product gets the system selected state',
          prod['states'] == [{'id': 'selected', 'type': 'system'}])
    cta = [n for n in node_map.values() if n.get('caption') == 'CTA'][0]
    check('purchase buys the group selection, not a const',
          cta['interactions'][0]['actions'][0]['payload']['product']['variableId']
          == 'plans.selectedProduct')
    check('a docked element sets left and right and bottom',
          set(cta['props']['position']) >= {'type', 'bottom', 'left', 'right'})
    rail = [n for n in node_map.values() if n.get('caption') == 'Rail'][0]
    check('a gradient does not end on a bare colour object',
          isinstance(rail['props']['fill'], list)
          and rail['props']['fill'][0]['type'] == 'gradient')
    # pinned against tests/fixtures/*.json, where two real exports use this exact shape
    check('navigate payload is {type: screen, screen: id}',
          fk.navigate('scr_x')['payload'] == {'type': 'screen', 'screen': 'scr_x'},
          json.dumps(fk.navigate('scr_x')['payload']))
    check('navigate(transition=kind) writes the builder defaults',
          fk.navigate('s', transition='slideIn')['payload']['transition']
          == {'type': 'slideIn', 'direction': 'up', 'easing': 'ease-out',
              'duration': 350, 'delay': 0})
    check('screen_transition overrides one setting',
          fk.screen_transition('push', direction='up')['direction'] == 'up')
    check('none carries only its type',
          fk.navigate('s', transition='none')['payload']['transition'] == {'type': 'none'})
    # On Appear: auto-advance is a navigate whose transition delay is the wait, a delayed
    # reveal a Show with an animation delay; both ride one screen-appear interaction.
    hint = fk.stack([fk.text('X', preset='h2')], visibility=fk.hidden(), actions=[fk.close()],
                    node_id='el_hint')
    appear_scr = fk.screen('scr_wait', [fk.text('Wait', preset='h2'), hint], caption='scr_wait',
                           on_appear=fk.on_appear(fk.auto_advance('scr_next', 3000),
                                                  fk.show_elements(['el_hint'], animation='fade')))
    first = appear_scr['elements']['map'][appear_scr['elements']['hierarchy']['children'][0]['id']]
    inter = (first.get('interactions') or [{}])[-1]
    check('on_appear goes on the first root element as a screen-appear interaction',
          inter.get('trigger') == 'screen-appear' and len(inter.get('actions', [])) == 2, str(inter))
    check('auto_advance waits in the transition delay',
          fk.auto_advance('s', 2500)['payload']['transition']
          == {'type': 'push', 'direction': 'left', 'easing': 'ease-out', 'duration': 350,
              'delay': 2500})
    check('show_elements(animation=kind) writes the builder defaults',
          fk.show_elements(['el_a'], animation='rise')['payload']['animation']
          == {'type': 'rise', 'duration': 300, 'delay': 0, 'easing': 'ease-out', 'distance': 32})
    check('the none kind carries the duration and easing the schema requires',
          fk.element_animation('none')
          == {'type': 'none', 'duration': 300, 'delay': 0, 'easing': 'ease-out'})
    check('a delayed reveal is a fade at the builder defaults',
          fk.element_animation('fade', delay=5000)
          == {'type': 'fade', 'duration': 300, 'delay': 5000, 'easing': 'ease-out'})
    fixed = {'id': 'b', 'props': {'width': {'type': 'fixed', 'value': 300},
                                  'height': {'type': 'fixed', 'value': 56}}}
    check('animate() puts a wave on a fixed element',
          fk.animate(fixed, 'wave-fill')['props']['animation']['waveColor']
          == {'type': 'hex', 'hex': '#9751F2'})
    check('loop_animation() takes a wave pulseScaleAmount',
          fk.loop_animation('wave-outline', pulseScaleAmount=3)['pulseScaleAmount'] == 3)
    for why, call in (
            ('auto_advance over 5000 ms moves on at once', lambda: fk.auto_advance('s', 5001)),
            ('auto_advance of 0 ms is no wait', lambda: fk.auto_advance('s', 0)),
            ('auto_advance with none has no delay',
             lambda: fk.auto_advance('s', 1000, transition='none')),
            ('an unknown element animation', lambda: fk.element_animation('slide')),
            ('a pop scale of 1', lambda: fk.element_animation('pop', scale=1)),
            ('an element delay over 60000 ms', lambda: fk.element_animation('fade', delay=60001)),
            ('a rise takes no scale', lambda: fk.element_animation('rise', scale=0.5)),
            ('none takes no distance', lambda: fk.element_animation('none', distance=10)),
            ('a delay with none fails the publish check',
             lambda: fk.element_animation('none', delay=5000)),
            ('a delay with a 0 ms duration fails the publish check',
             lambda: fk.element_animation('fade', duration=0, delay=5000)),
            ('a pop scale under 0.1', lambda: fk.element_animation('pop', scale=0.05)),
            ('a rise distance over 200', lambda: fk.element_animation('rise', distance=201)),
            ('a rise distance of 0', lambda: fk.element_animation('rise', distance=0)),
            ('an unknown loop animation', lambda: fk.loop_animation('sparkle')),
            ('a pulse takes no waveColor', lambda: fk.loop_animation('pulse', waveColor='#FFFFFF')),
            ('a breathe over 100 %', lambda: fk.loop_animation('breathe', fadeAmount=120)),
            ('a loop easing it lacks', lambda: fk.loop_animation('glow', easing='spring')),
            ('a 3-digit glow colour', lambda: fk.loop_animation('glow', glowColor='#FFF')),
            ('a wave on Fill x Hug', lambda: fk.animate(
                {'id': 'b', 'props': {'width': {'type': 'fill'}, 'height': {'type': 'hug'}}},
                'wave-fill')),
            ('a shimmer on no fill', lambda: fk.animate(
                {'id': 'b', 'props': {}}, 'shimmer')),
            ('a shimmer on a theme colour whose dark differs', lambda: fk.animate(
                {'id': 'b', 'props': {'fill': [{'type': 'color', 'color': fk.color('c')}]}},
                'shimmer', theme={'colors': [{'id': 'c', 'light': {'hex': '#adbfad'},
                                              'dark': {'hex': '#112233'}}]})),
            ('a gradient stop on a layered theme colour', lambda: fk.gradient(
                180, (fk.color('g'), 0), ('#FFFFFF', 1), theme={'colors': [
                    {'id': 'g', 'light': fk.gradient(90, ('#000000', 0), ('#FFFFFF', 1))}]})),
            ('a gradient stop on an unknown theme colour', lambda: fk.gradient(
                180, (fk.color('nope'), 0), theme={'colors': []})),
            ('a gradient stop on a theme colour with an alpha', lambda: fk.gradient(
                180, (fk.color('c'), 0, 50))),
            ('an empty on_appear', lambda: fk.on_appear())):
        try:
            call()
            check(f'refused: {why}', False)
        except (ValueError, TypeError):
            check(f'refused: {why}', True)
    for why, call in (
            ('unknown kind', lambda: fk.navigate('s', transition='slide')),
            ('fadeThrough has no direction',
             lambda: fk.screen_transition('fadeThrough', direction='up')),
            ('none has no timing', lambda: fk.screen_transition('none', duration=100)),
            ('over 5000 ms', lambda: fk.screen_transition('push', duration=5001)),
            ('fractional ms', lambda: fk.screen_transition('push', delay=12.5)),
            ('unknown easing', lambda: fk.screen_transition('push', easing='spring')),
            ('unknown direction', lambda: fk.screen_transition('push', direction='bottom')),
            ('a dict is checked too', lambda: fk.navigate('s', transition={'type': 'push',
                                                                          'speed': 'fast'}))):
        try:
            call()
            check(f'screen_transition refuses: {why}', False)
        except (ValueError, TypeError):
            check(f'screen_transition refuses: {why}', True)

    check('_meta.screens is left empty (builder-owned)', cfg['_meta']['screens'] == {})

    # flow_product_id(): the builder's own derivation, reproduced. These nine vectors are real
    # builder-minted values from three independent sources -- if any one of them breaks, the
    # derivation has drifted and every predeclared draft is minting ids the builder disagrees
    # with. Sources, in order: the builder's unit test `buildFlowMeta.test.ts` (both branches),
    # the demo flow `demo/src/data/calm.data.ts`, and the transformer fixture
    # `src/fixtures/v5/progress-bar-connectors/input.json`.
    for screen, product, offer, expected in [
        ('screen-1', 'annual', None, '2093eb92-15e4-50c4-b918-910385b6646d'),
        ('screen-1', 'annual', 'trial', '00b2d28e-21a5-5ccc-837b-ebb1c685793f'),
        ('screen-1', 'component', 'offer', '333d04d7-c788-53eb-a0b3-d240ef8764da'),
        ('scr_lsT14qTJ', 'b136422f-8153-402a-afbb-986929c68f6a', None,
         'e6633f38-f060-55c7-92fc-bf8a2ef76b61'),
        ('scr_lsT14qTJ', 'ac281b85-9294-4109-b9f1-4ab66b52d263', None,
         '8dfdde18-e09e-555d-a9d5-b55fd42eb068'),
        ('scr_lsT14qTJ', '4f930955-b0e4-47c3-8bb9-abd1bbdccabd', None,
         '085c69fb-f8da-5b9e-a503-f42ec7e0e5df'),
        ('ae4fbd22-7b44-4aea-aa24-a3d227c085fd', '73d6328a-7b76-46af-949b-d3d34c329e7c', None,
         '9974b07a-6b26-55a0-882d-58c821ce4e88'),
        ('ae4fbd22-7b44-4aea-aa24-a3d227c085fd', '33bc0f34-76c5-4598-9a85-3dd66bac9079', None,
         '6ce1b2c9-9059-57d1-8ee2-331ff6d20d33'),
        ('ae4fbd22-7b44-4aea-aa24-a3d227c085fd', '7ce976b7-ca13-42b8-a4a0-365d6ed4297b', None,
         '5f3456cc-f8fd-56a6-aadd-ea0ba7a63a34'),
    ]:
        got = fk.flow_product_id(screen, product, offer)
        pair = f'{screen}:{product}' + (f':{offer}' if offer else '')
        check(f'flow_product_id matches the builder for {pair}', got == expected, got)

    # the empty-namespace detail the earlier search missed: uuid5 over a ZERO namespace is a
    # different hash input (16 zero bytes vs no prefix), and would silently produce wrong ids
    check('flow_product_id is not uuid5 over a zero namespace',
          fk.flow_product_id('screen-1', 'annual')
          != str(uuid.uuid5(uuid.UUID(int=0), 'screen-1:annual')))

    # predeclare(): the declaration that lets a NEW draft preview on a device
    pids = ['db3cfae2-5266-4678-85b3-b2ea535301ce', 'a80615bd-86b5-4851-b895-a343fa7db228']
    dec = fk.predeclare('scr_pro', pids)
    entries = dec['scr_pro']['products']
    check('predeclare emits one entry per product', [e['id'] for e in entries] == pids)
    check('predeclare emits only id and flowProductId when there is no offer',
          all(set(e) == {'id', 'flowProductId'} for e in entries))
    check('predeclare is deterministic', fk.predeclare('scr_pro', pids) == dec)
    check('predeclare is screen-scoped',
          fk.predeclare('scr_other', pids)['scr_other']['products'][0]['flowProductId']
          != entries[0]['flowProductId'])
    check('predeclare agrees with flow_product_id',
          [e['flowProductId'] for e in entries]
          == [fk.flow_product_id('scr_pro', p) for p in pids])

    # exact pairs: a product bound WITH an offer is a different entry and a different id
    paired = fk.predeclare('scr_pro', [pids[0], (pids[0], '7d1a0e5c-1b2c-4d3e-8f40-000000000001')])['scr_pro']['products']
    check('predeclare accepts a (product, offer) pair', len(paired) == 2)
    check('predeclare carries offerId, in the builder key order',
          list(paired[1]) == ['id', 'offerId', 'flowProductId'], json.dumps(paired[1]))
    check('an offer-bound pair gets its own id',
          paired[0]['flowProductId'] != paired[1]['flowProductId'])
    check('the offer-bound id is the builder\'s',
          paired[1]['flowProductId'] == fk.flow_product_id('scr_pro', pids[0], '7d1a0e5c-1b2c-4d3e-8f40-000000000001'))
    check('a list is accepted where a tuple is',
          fk.predeclare('scr_pro', [[pids[0], '7d1a0e5c-1b2c-4d3e-8f40-000000000001']])['scr_pro']['products'] == [paired[1]])
    check('config(meta_screens=...) carries it through',
          fk.config(screens=[], meta_screens=dec)['_meta']['screens'] == dec)
    check('opacity, when given, is a percentage not a fraction',
          fk.hex_color('#101828', opacity=6)['opacity'] == 6)

    # color() takes an id string; anything else used to be wrapped as `colorId` and emit a
    # colour that draws nothing. The message is the guard's whole value.
    check('color() emits a color-style reference',
          fk.color('ink') == {'type': 'color-style', 'colorId': 'ink'})
    _layer = fk.fill('ink')[0]
    check('color() refuses a fill layer, and says where one belongs',
          'belongs only in `fill`' in _message(lambda: fk.color(_layer), TypeError))
    check('color() refuses a hex colour object, and names hex_color()',
          'hex_color()' in _message(lambda: fk.color(fk.hex_color('#101828')), TypeError))
    check('color() refuses an empty id', raises(lambda: fk.color(' '), TypeError))

    # A fill is a list of layers. A colour id string passed as `fill_` used to be written
    # through and was caught only by the schema check.
    check('screen() refuses a colour id as fill_, and names fill()',
          "fill('bg')" in _message(lambda: fk.screen('scr_f', [fk.text(fk.rich('a'))], caption='scr_f',
                                                     fill_='bg'), TypeError))
    check('screen() refuses a bare color() ref as fill_',
          'list of layers' in _message(lambda: fk.screen('scr_f', [], caption='scr_f', fill_=fk.color('bg')),
                                       TypeError))
    check('screen() refuses a single layer dict as fill_',
          'list of layers' in _message(lambda: fk.screen('scr_f', [], caption='scr_f', fill_=fk.fill('bg')[0]),
                                       TypeError))
    check('stack() refuses a colour id as fill_',
          'list of layers' in _message(lambda: fk.stack([], fill_='bg'), TypeError))
    check('screen() takes fill(), gradient() and image_fill() layers',
          fk.screen('scr_f', [], caption='scr_f', fill_=fk.fill('bg'))['props']['fill'] == fk.fill('bg')
          and fk.screen('scr_g', [], caption='scr_g', fill_=fk.gradient(180, ('#FFFFFF', 0), ('#EEEEEE', 1)))
          ['props']['fill'][0]['type'] == 'gradient')
    # Actions go in as `actions=`; `interactions=` is the JSON key, not the parameter.
    check('stack(interactions=...) is refused and names actions=',
          'actions=[...]' in _message(lambda: fk.stack([], interactions=[{'trigger': 'tap'}]),
                                      TypeError))
    _tap = fk.stack([], actions=[fk.purchase('plans')])
    check('stack(actions=...) writes the interactions block',
          _tap['interactions'][0]['trigger'] == 'tap'
          and _tap['interactions'][0]['actions'][0]['type'] == 'purchase')

    # distribution has four modes, and only the gap form used to be reachable
    check('default distribution is the gap form',
          fk.layout(gap=12)['distribution'] == {'gap': 12, 'type': 'gap'})
    check('a spread mode carries no gap key',
          fk.layout(distribution='space-between')['distribution']
          == {'type': 'space-between'})
    check('all three spread modes are accepted',
          all(fk.layout(distribution=m)['distribution']['type'] == m
              for m in fk.SPREAD_MODES))
    try:
        fk.layout(distribution='space-araound')
        check('an unknown distribution raises rather than emitting junk',
              False, 'typo was accepted')
    except ValueError:
        check('an unknown distribution raises rather than emitting junk', True)
    check('start, center and end are accepted on both axes',
          all(fk.layout(align_h=a, align_v=a)['alignV'] == a for a in fk.ALIGNS))
    check('an alignment the transform ignores raises',
          raises(lambda: fk.layout(align_v='top'))
          and raises(lambda: fk.stack([], align_h='left')))
    # image() — an uploaded asset was unreachable from this module before 0.8.0's media upload
    HERO = 'https://public-media.adapty.io/public/1e/5b/1e5bbbb4/hero.png'
    img = fk.image(HERO, media_id=516395, preview=fk.NO_PREVIEW, fixed_w=242,
                   corner=fk.radius(20))
    check('image binds the url inside the per-locale localizable map',
          img['props']['image'] == {'_localizable': True,
                                    'values': {'en': {'id': '516395', 'url': HERO}}},
          json.dumps(img['props']['image']))
    check('a numeric media id is written as a string',
          isinstance(img['props']['image']['values']['en']['id'], str))
    check('image defaults to a hug height, whose drawn size is the asset aspect',
          img['props']['height'] == {'type': 'hug'} and img['props']['objectFit'] == 'cover')
    ph = fk.image(fk.PLACEHOLDER, fixed_w=242, fixed_h=180)
    check('PLACEHOLDER emits an empty values map, wrapper intact',
          ph['props']['image'] == {'values': {}, '_localizable': True})
    check('a fixed image box is honoured over the hug default',
          ph['props']['height'] == {'type': 'fixed', 'value': 180})
    try:
        fk.image('')
        check('an image with no url raises rather than emitting an empty map', False,
              'empty url was accepted')
    except TypeError:
        check('an image with no url raises rather than emitting an empty map', True)
    try:
        fk.image(HERO, fit='contain')
        check('an objectFit outside the two-value enum raises', False, 'contain was accepted')
    except ValueError:
        check('an objectFit outside the two-value enum raises', True)

    # previewValue — the base64 thumbnail the renderer paints while the asset downloads. With
    # the key absent the renderer draws a transparent 1x1 and the screen has a hole until the
    # download finishes, and no gate sees it. Only the upload returns it, so `preview=` is
    # REQUIRED here: a default would let "the upload gave me none" and "I never captured one"
    # write the same document, and only the first is finished work.
    PREV = 'UklGRhQJAABXRUJQVlA4IAgJAAAwSQCdASos'
    withp = fk.image(HERO, media_id=516395, preview=PREV)
    check('preview binds as previewValue, bare, beside id and url',
          withp['props']['image']['values']['en'] ==
          {'url': HERO, 'id': '516395', 'previewValue': PREV},
          json.dumps(withp['props']['image']['values']['en']))
    check('no preview OMITS the key rather than writing null — what the builder does when the '
          'upload generated none',
          'previewValue' not in
          fk.image(HERO, media_id=1, preview=fk.NO_PREVIEW)['props']['image']['values']['en'])
    for bad, why in ((lambda: fk.image(HERO, preview='data:image/webp;base64,AAA'),
                      'a data URI is refused: the field wants bare base64'),
                     (lambda: fk.image(HERO, preview='   '),
                      'a blank preview is refused rather than written as an empty string')):
        try:
            bad()
            check(why, False, 'accepted')
        except (TypeError, ValueError) as exc:
            # Assert on the MESSAGE: the whole value of these guards is telling an author where
            # the string comes from, and a bare `raises` here would pass on any exception.
            check(why, 'preview_base64' in str(exc) or 'BARE base64' in str(exc), str(exc)[:60])

    for bad, why, want in (
            (lambda: fk.image(HERO, media_id=516395),
             'image() with no preview= at all raises rather than quietly omitting the field',
             'required'),
            (lambda: fk.image_fill(HERO, media_id=516395),
             'image_fill() with no preview= raises too — a background is the most visible hole',
             'required'),
            (lambda: fk.image(fk.PLACEHOLDER, preview=PREV),
             'a preview on a PLACEHOLDER raises: there is no asset for it to be a preview of',
             'contradiction')):
        try:
            bad()
            check(why, False, 'accepted')
        except TypeError as exc:
            # The message is the guard. `preview` is keyword-only, so a bare `raises` here would
            # also pass on Python's own missing-argument error, which teaches an author nothing.
            check(why, want in str(exc), str(exc)[:70])
    check('NO_PREVIEW is a distinct object, not a falsy value another argument could collide with',
          fk.NO_PREVIEW is not None and fk.NO_PREVIEW is not fk.PLACEHOLDER and
          bool(fk.NO_PREVIEW))

    # image_fill() — the SAME asset binds a second way, flat, with no locale map. There was no
    # helper for it, so a background image was hand-assembled and its preview was the easiest
    # thing to leave out.
    bg = fk.image_fill(HERO, media_id=516395, preview=PREV)
    check('image_fill emits one flat layer, preview included',
          bg == [{'type': 'image',
                  'image': {'url': HERO, 'id': '516395', 'previewValue': PREV}}], json.dumps(bg))
    check('image_fill wraps in a one-item array, like every other v10 fill',
          isinstance(bg, list) and len(bg) == 1)
    # The schema's image layer is additionalProperties: false over type/image/customMediaID, so
    # a colour on it is refused; a tint is a separate fill() layer.
    for kw in ({'hexval': '#0B0B10'}, {'color_id': 'bg'}):
        check(f'image_fill takes no colour ({next(iter(kw))}=)',
              raises(lambda: fk.image_fill(HERO, preview=fk.NO_PREVIEW, **kw), TypeError))

    # video() — a clip goes up with `flows media upload-video`, and its `--json` record is the
    # only way a source gets in (`source=`); with no record the artifact is a styled element
    # with NO source plus a spoken "open the builder and upload it". Before this helper a video
    # was hand-assembled or, worse, faked with a stack and a Play icon.
    vid = fk.video(fixed_h=220, corner=fk.radius(16), margin=fk.pad(0, 0, 0, 16))
    check('video emits the element type, not a stack lookalike', vid['type'] == 'video')
    check('video carries NO source key at all',
          not {'video', 'customMediaID'} & set(vid['props']))
    check('video keeps the fixed height it was given',
          vid['props']['height'] == {'type': 'fixed', 'value': 220})
    check('video loops and covers by default',
          vid['props']['loop'] is True and vid['props']['objectFit'] == 'cover')
    check('video carries the design props through',
          vid['props']['borderRadius'] == {'tl': 16, 'tr': 16, 'bl': 16, 'br': 16}
          and vid['props']['margin']['bottom'] == 16)
    check('video has no interaction without on_finished', 'interactions' not in vid)
    fin = fk.video(fixed_h=220, on_finished=[fk.navigate('scr_next')])
    check('video(on_finished=) writes one playback-finished interaction with the actions',
          [i['trigger'] for i in fin.get('interactions', [])] == ['playback-finished']
          and fin['interactions'][0]['actions'] == [fk.navigate('scr_next')])
    check('video(on_finished=) plays once unless loop is passed',
          fin['props']['loop'] is False
          and fk.video(fixed_h=220, loop=True, on_finished=[fk.navigate('x')])['props']['loop'] is True)
    # Measured: with height:hug an unset clip draws an arbitrary 256pt box (the renderer's
    # default, the same one an empty image draws), so the previewed layout is not the shipped
    # one. Unrepresentable beats detectable — `fixed_h` has no default.
    def no_height_says_why():
        try:
            fk.video()
            return False
        except TypeError as e:
            return 'fixed_h' in str(e)

    check('a video with no height raises rather than defaulting to hug', no_height_says_why())
    check('...and the raise names fixed_h, whichever guard catches it',
          no_height_says_why())
    check('fixed_h rejects a non-number', raises(lambda: fk.video(fixed_h='220'), TypeError))
    check('fixed_h rejects a bool, which is an int in Python',
          raises(lambda: fk.video(fixed_h=True), TypeError))
    # These assert on the MESSAGE, not merely that something raised. `**kw` reaches `_node`,
    # which rejects an unknown keyword on its own — so a bare `raises(...)` here passes with the
    # guard deleted, and pins _node's signature rather than this rule. The diagnostic IS the
    # deliverable: it has to tell an agent why no URL can exist and what to do instead.
    def refuses_source(arg):
        try:
            fk.video(fixed_h=200, **{arg: 'https://cdn/x.mp4'})
            return False
        except TypeError as e:
            return 'takes no source by URL' in str(e) and 'upload-video' in str(e)

    for arg in ('url', 'video', 'media_id', 'customMediaID', 'videoUrl', 'previewUrl'):
        check(f'video refuses a bare URL by name, and says why ({arg})',
              refuses_source(arg))

    # source= takes the record `flows media upload-video --json` wrote: its path, its dict
    # (snake case), or a video value read out of a config (camel case). It binds the flow
    # config value `{videoUrl, previewUrl, previewValue, width, height}` for the default locale
    # only; `previewValue` is the upload's `preview_base64`, as the builder's own upload stores it.
    REC = {'video_url': 'https://media.example/video/1/hls/master.m3u8',
           'preview_url': 'https://media.example/video/1/preview.jpg',
           'preview_base64': 'UklGRg==', 'width': 1080, 'height': 1920}
    WANT = {'videoUrl': REC['video_url'], 'previewUrl': REC['preview_url'],
            'previewValue': REC['preview_base64'], 'width': 1080, 'height': 1920}
    bound = fk.video(fixed_h=220, source=REC)
    check('video(source=record) binds the config value for the default locale',
          bound['props'].get('video') == {'values': {'en': WANT}, '_localizable': True},
          bound['props'].get('video'))
    check('video(source=...) binds preview_base64 as previewValue, not under its record name',
          'preview_base64' not in json.dumps(bound['props']['video']))
    check('video(source=...) binds no previewValue when the upload returned none',
          'previewValue' not in fk.video(fixed_h=220, source=dict(REC, preview_base64=None)
                                         )['props']['video']['values']['en'])
    check('video(source=...) keeps the fixed height', bound['props']['height']
          == {'type': 'fixed', 'value': 220})
    def names_upload_video(fn):
        try:
            fn()
            return False
        except TypeError as e:
            return 'upload-video' in str(e)

    with tempfile.TemporaryDirectory() as _tmp:
        _rec = os.path.join(_tmp, 'intro.json')
        with open(_rec, 'w') as _fh:
            json.dump(REC, _fh)
        from_file = fk.video(fixed_h=220, source=_rec, locale='de')
        check('video(source=<path>) reads the record file', from_file['props']['video']
              == {'values': {'de': WANT}, '_localizable': True})
        check('video(source=<unreadable path>) raises and names the command',
              names_upload_video(
                  lambda: fk.video(fixed_h=220, source=os.path.join(_tmp, 'nope.json'))))
    check('video(source=config value) takes the camel-case value as read, previewValue too',
          fk.video(fixed_h=220, source=dict(WANT))['props']['video']['values']['en'] == WANT)

    # video_fill() is the background slot: a flat `video` layer of a screen's `fill`, as a
    # background image is a flat `image` layer. It has no placeholder form.
    vf = fk.video_fill(REC)
    check('video_fill emits one flat video layer that loops', vf == [
        {'type': 'video', 'loop': True, 'video': WANT}], vf)
    check('video_fill(loop=False) plays once', fk.video_fill(REC, loop=False)[0]['loop'] is False)
    check('video_fill refuses a non-bool loop', raises(lambda: fk.video_fill(REC, loop='yes'),
                                                        TypeError))
    check('video_fill with no record raises and names the command',
          names_upload_video(lambda: fk.video_fill(None)))
    check('video_fill names itself in a bad record, and says to keep the current fill',
          'video_fill(source=' in _message(lambda: fk.video_fill({'video_url': REC['video_url']}),
                                            TypeError)
          and 'keep the current fill' in _message(
              lambda: fk.video_fill({'video_url': REC['video_url']}), TypeError))
    check('a screen takes video_fill as its fill',
          fk.screen('scr_v', [fk.text('Hi')], caption='Video', fill_=vf)['props']['fill'] == vf)
    check('video(source=...) without width and height binds the two URLs only',
          fk.video(fixed_h=220, source={'video_url': REC['video_url'],
                                        'preview_url': REC['preview_url']}
                   )['props']['video']['values']['en']
          == {'videoUrl': REC['video_url'], 'previewUrl': REC['preview_url']})
    dark = fk.video(fixed_h=220, source=REC, dark_source=dict(REC, video_url=REC['video_url']
                                                               .replace('/1/', '/2/')))
    check('video(dark_source=...) binds videoDark beside video',
          dark['props']['videoDark']['values']['en']['videoUrl'].endswith('/2/hls/master.m3u8'))
    check('video(dark_source=...) with no source raises',
          raises(lambda: fk.video(fixed_h=220, dark_source=REC), TypeError))
    for name, bad in (('no preview_url', {'video_url': REC['video_url']}),
                      ('no video_url', {'preview_url': REC['preview_url']}),
                      ('a non-https url', dict(REC, video_url='clip.mp4')),
                      ('not a dict', ['x'])):
        check(f'video(source=...) refuses a record with {name}, naming the command',
              names_upload_video(lambda bad=bad: fk.video(fixed_h=220, source=bad)))
    check('video(source=...) refuses width without height',
          raises(lambda: fk.video(fixed_h=220, source={k: v for k, v in REC.items()
                                                       if k != 'height'}), ValueError))
    check('video(source=...) refuses a non-int width',
          raises(lambda: fk.video(fixed_h=220, source=dict(REC, width='1080')), TypeError))
    check('video enforces the same two-value objectFit enum',
          raises(lambda: fk.video(fixed_h=200, fit='contain'), ValueError))
    # `IVideoElementProps` has no `fill`, no `align` and no `layout` — placement is the parent's
    # job — so a caller reaching for one should hit _node's own signature rather than have it
    # silently land in props.
    check('video takes no fill (the schema has none)',
          raises(lambda: fk.video(fixed_h=200, fill_=fk.fill('bg')), TypeError))

    # custom_element: a box the app fills; its children are the fallback. Messages are asserted
    # because `actions` would otherwise land in _node and pass silently.
    still = lambda: fk.image(fk.PLACEHOLDER, fixed_h=200, fit='fit')
    ce = fk.custom_element('lottie_animation', 'streak_ring', fixed_h=200, clip=True,
                           fallback=[still()])
    check('custom_element emits the builder type with Type and ID in base props',
          ce['type'] == 'custom-element' and ce['props']['customType'] == 'lottie_animation'
          and ce['props']['customElementId'] == 'streak_ring')
    check('custom_element holds a fixed height and clipContent in its layout',
          ce['props']['height'] == {'type': 'fixed', 'value': 200}
          and ce['props']['layout']['clipContent'] is True)
    check('custom_element carries its fallback as children and no interactions',
          len(ce['_children']) == 1 and 'interactions' not in ce)
    check('custom_element refuses a Type outside [a-z0-9_]',
          'lowercase' in _message(lambda: fk.custom_element('Lottie-Anim', 'x', fixed_h=200,
                                                            fallback=[still()])))
    check('custom_element refuses a box with no height',
          'collapses' in _message(lambda: fk.custom_element('map', 'x', fixed_h=None,
                                                            fallback=[still()]), TypeError))
    _ceh = fk.custom_element('lottie_animation', 'badge', hug=True,
                             fallback=[fk.image(fk.PLACEHOLDER, fixed_h=120, fit='fit')])
    check('custom_element(hug=True) gives a hug height, for a view that sets its own',
          _ceh['props']['height'] == fk.size('hug'))
    check('custom_element refuses a fixed height and hug together',
          'one of' in _message(lambda: fk.custom_element('map', 'x', fixed_h=200, hug=True,
                                                         fallback=[fk.text('x')])))
    check('custom_element refuses an empty fallback',
          'empty box' in _message(lambda: fk.custom_element('map', 'x', fixed_h=200,
                                                            fallback=[])))
    check('custom_element refuses actions, and says the button goes outside',
          'outside the box' in _message(lambda: fk.custom_element(
              'map', 'x', fixed_h=200, fallback=[still()], actions=[fk.close()]), TypeError))
    check('custom_element refuses a fixed fallback child at any depth',
          'never fixed' in _message(lambda: fk.custom_element('map', 'x', fixed_h=200, fallback=[
              fk.stack([fk.stack([], position={'type': 'fixed', 'top': 0})])])))

    spread_stack = fk.stack([], distribution='space-evenly')
    check('stack passes distribution through',
          spread_stack['props']['layout']['distribution']
          == {'type': 'space-evenly'})
    check('screen passes distribution through',
          fk.screen('scr_d', [], caption='scr_d', distribution='space-between',
                    scrollable=False)['props']['layout']['distribution']
          == {'type': 'space-between'})

    # The stretch-between-anchors pair. Both halves are measured render failures, so flowkit
    # refuses each half alone rather than emitting it and warning about it later.
    rail = fk.stack([], width='fixed', fixed_w=8, height='auto',
                    position=fk.absolute(top=10, left=12, bottom=-18, z=-10))
    check('absolute() keeps every offset it was given',
          rail['props']['position'] == {'type': 'absolute', 'top': 10, 'left': 12,
                                        'bottom': -18, 'zIndex': -10})
    check('a top+bottom anchored stack takes height auto',
          rail['props']['height'] == {'type': 'auto'})
    check('absolute() omits the offsets it was not given',
          fk.absolute(top=0, left=0) == {'type': 'absolute', 'top': 0, 'left': 0})
    check('anchored top+bottom with a fill height raises',
          raises(lambda: fk.stack([], height='fill',
                                  position=fk.absolute(top=10, bottom=-18))))
    check('height auto without a bottom anchor raises',
          raises(lambda: fk.stack([], height='auto', position=fk.absolute(top=10))))
    check('height auto on a relative element raises',
          raises(lambda: fk.stack([], height='auto')))
    check('size rejects a kind that is not a kind',
          raises(lambda: fk.size('atuo')))

    # A rail fades on ALPHA, so a stop needs an optional third item; without it the composition
    # in patterns.md was unreachable from this module.
    fade = fk.gradient(180, ('#0E9F6E', 0, 100), ('#0E9F6E', 1, 22))
    check('a gradient stop carries a per-stop opacity when given one',
          [s['color'].get('opacity') for s in fade[0]['stops']] == [100, 22])
    check('a two-item gradient stop still omits opacity entirely',
          'opacity' not in fk.gradient(180, ('#FFF', 0), ('#000', 1))[0]['stops'][0]['color'])

    # Typography leading, verified present on 6 of 7 presets in a real export.
    typo = fk.config(screens=[fk.screen('scr_t', [], caption='scr_t')],
                     typography=[('a', 'A', 30, 'bold', 34, -0.5),
                                 ('b', 'B', 15, 'regular', 21),
                                 ('c', 'C', 13, 'regular')])['theme']['typography']
    check('typography carries lineHeight and letterSpacing when given',
          typo[0]['settings'] == {'size': 30, 'weight': 'bold', 'lineHeight': 34,
                                  'letterSpacing': -0.5})
    check('lineHeight alone is allowed', typo[1]['settings'].get('lineHeight') == 21
          and 'letterSpacing' not in typo[1]['settings'])
    check('the plain four-item preset is unchanged',
          typo[2]['settings'] == {'size': 13, 'weight': 'regular'})

    # --- timer -------------------------------------------------------------------------
    # The bug this guards: a countdown's digit tokens carry a `timer_` PREFIX. The bare names
    # save and pass `flows config validate`, and the Flow Builder then paints them red
    # "Unknown" while the device/preview renders the literal "%minutes%".
    # `component-catalog.json` shipped the bare names until 2026-08-25, so the prefix is
    # exactly the kind of shape a helper has to own rather than leave to an author.
    digits = fk.timer_digits(units=('hours', 'minutes', 'seconds'))
    nodes = digits['props']['content']['values']['en'][0]['content']
    check('every timer digit token carries the timer_ prefix',
          [n['attrs']['token'] for n in nodes if n.get('type') == 'token']
          == ['timer_hours', 'timer_minutes', 'timer_seconds'], str(nodes))
    check('units are emitted in the order given, not in TIMER_UNITS order',
          [n['attrs']['token'] for n in
           fk.timer_digits(units=('seconds', 'minutes'))['props']['content']['values']['en'][0]
           ['content'] if n.get('type') == 'token'] == ['timer_seconds', 'timer_minutes'])
    check('the separator is a rich-text node, not a bare string',
          [n.get('text') for n in nodes if n.get('type') == 'text'] == [':', ':']
          and all('attrs' in n for n in nodes if n.get('type') == 'text'))
    check('an unknown timer unit raises rather than emitting a bare token',
          raises(lambda: fk.timer_digits(units=('hours', 'mins'))))

    # timer_total_hours is every hour left (72 for 3 days); timer_hours wraps at 24, so a
    # countdown of a day or more shown as hours of the day starts at 00:00:00.
    total = fk.timer_digits(units=('total_hours', 'minutes', 'seconds'))
    check('total_hours emits the timer_total_hours token',
          [n['attrs']['token'] for n in total['props']['content']['values']['en'][0]['content']
           if n.get('type') == 'token'] == ['timer_total_hours', 'timer_minutes', 'timer_seconds'])
    check('total_hours with days or hours raises: it already counts the days',
          raises(lambda: fk.timer_digits(units=('days', 'total_hours', 'minutes')))
          and raises(lambda: fk.timer_digits(units=('total_hours', 'hours'))))
    check('a 72-hour countdown with total_hours builds',
          fk.timer([total], hours=72)['props']['duration']['hours'] == 72)
    check('a countdown of a day or more showing hours without days raises',
          raises(lambda: fk.timer([digits], days=3))
          and raises(lambda: fk.timer([digits], hours=48)))
    check('the same countdown with days shown builds',
          fk.timer([fk.timer_digits(units=('days', 'hours', 'minutes'))], days=3)['type'] == 'timer')
    check('a countdown under a day showing hours builds',
          fk.timer([digits], hours=23, minutes=59)['type'] == 'timer')
    check('hours above 999 raise', raises(lambda: fk.timer([total], hours=1000)))

    # SUPERSEDED 2026-09-01: this block used to build the delay timer CHILDLESS and assert
    # that "a delay timer with no digit child draws nothing, which is the invisible-delay
    # shape". Device-measured over three trips, that shape does not fire at all — see the
    # guard below. The timer-end assertion survives; the
    # invisible-delay one was encoding the wrong claim and is replaced by its opposite.
    delay = fk.timer([fk.timer_digits(units=('seconds',))],
                     actions=[{'id': 'act_next', 'type': 'navigate',
                               'payload': {'type': 'screen', 'screen': 'scr_next'}}],
                     seconds=3)
    check("a timer's own interaction fires on timer-end, not tap",
          [i['trigger'] for i in delay.get('interactions', [])] == ['timer-end'], str(delay))
    check('a firing delay timer carries a child, because a childless one does not advance',
          len(delay.get('_children') or []) == 1)
    check('duration carries all four units',
          fk.timer(days=1, hours=2, minutes=3, seconds=4)['props']['duration']
          == {'days': 1, 'hours': 2, 'minutes': 3, 'seconds': 4})
    check('a timer carries states, like every other element', fk.timer()['states'] == [])

    # and finally: does the Builder's schema accept it? `flows config validate` checks a config
    # against the schema of its own version and lists each finding as a `schema_*` warning. It
    # needs a signed-in CLI and an existing flow as the target (it saves nothing):
    # FLOWKIT_APP=<app uuid> FLOWKIT_FLOW=<flow id>, and ADAPTY or `adapty` on PATH. Without them
    # the step is skipped. A server that does not check answers no findings, exactly as a clean
    # config does, so a canary goes first: a config with an unknown key must come back with
    # `schema_unknown_key`, or the step is skipped as not checked.
    def schema_findings(doc, canary=True):
        app, flow = os.environ.get('FLOWKIT_APP'), os.environ.get('FLOWKIT_FLOW')
        cli = shlex.split(os.environ.get('ADAPTY') or (shutil.which('adapty') or ''))
        if not (app and flow and cli):
            return 'no FLOWKIT_APP, FLOWKIT_FLOW or CLI', None
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as fh:
            json.dump(doc, fh)
            path = fh.name
        try:
            res = subprocess.run(cli + ['flows', 'config', 'validate', '--app', app, flow,
                                        '--config-file', path, '--json'],
                                 capture_output=True, text=True, timeout=180)
            answer = json.loads(res.stdout)
        except (subprocess.TimeoutExpired, OSError, ValueError) as exc:
            return f'validate could not run: {exc}', None
        finally:
            os.unlink(path)
        entries = (answer.get('issues') or []) + (answer.get('warnings') or [])
        codes = {str(e.get('code')) for e in entries}
        if 'schema_not_checked' in codes:
            return 'the server did not run the schema check', None
        if canary:
            bad = json.loads(json.dumps(doc))
            bad['screens'][0]['elements']['map'][next(iter(bad['screens'][0]['elements']['map']))]['props']['zzCanary'] = 1
            why, got = schema_findings(bad, canary=False)
            if why or not any(e.get('code') == 'schema_unknown_key' for e in got):
                return why or 'the server did not find an unknown key: it does not check yet', None
        return None, [e for e in entries if str(e.get('code') or '').startswith('schema_')
                      and e.get('code') != 'schema_findings_not_listed']

    skip, found = schema_findings(cfg)
    if skip:
        print(f'  SKIP  schema check ({skip})')
    else:
        check('flowkit output has no schema findings', not found, json.dumps(found)[:1500])

    # The timer token vocabulary is not in the published schema (a token node's `attrs.token` is
    # a bare string), so TIMER_UNITS and verify-config.py are the only check on it.

    # footer() — the pinned bottom bar. Before this existed, an author reaching for a bar that
    # stays put found only docked(), and the documented steer was AWAY from the native element;
    # the result was a "fake footer" (an empty fixed stack with a fill behind docked children)
    # that passed every local gate. Each guard below stands for one measured render.
    f = fk.footer([fk.text(fk.localized('CONTINUE'))], fill_=fk.fill('surface'))
    check('footer() emits type footer', f['type'] == 'footer', f['type'])
    check('footer() is relative, not positioned — the pinning is the element\'s own',
          f['props']['position']['type'] == 'relative', str(f['props']['position']))
    check('footer() carries the opaque fill it was given', 'fill' in f['props'])
    check('a footer with no fill raises (content would scroll through it)',
          raises(lambda: fk.footer([fk.text(fk.localized('X'))])))
    check('a positioned footer raises (that is the fake-footer shape)',
          raises(lambda: fk.footer([], fill_=fk.fill('surface'),
                                   position=fk.docked(bottom=24))))
    check('two footers on one screen raise (a second one draws zero pixels)',
          raises(lambda: fk.screen('scr_x', [fk.footer([], fill_=fk.fill('surface')),
                                             fk.footer([], fill_=fk.fill('surface'))], caption='scr_x')))
    check('one footer per screen is fine',
          fk.screen('scr_y', [fk.stack([]), fk.footer([], fill_=fk.fill('surface'))], caption='scr_y')
            is not None)

    # sliding_sheet() — the "Overlay" hero's panel. Placement is its meaning (the transform
    # service looks for it among the root children only), so screen() enforces it; the props
    # guards assert on the MESSAGE, because `**kw` reaches stack(), which validates too, and a
    # bare raises() would pass on a downstream error rather than on the rule.
    _surf = fk.fill('surface')
    sh = fk.sliding_sheet([fk.text(fk.localized('Plans'))], fill_=_surf)
    check('sliding_sheet() emits type sliding-sheet', sh['type'] == 'sliding-sheet', sh['type'])
    check('sliding_sheet() defaults startPosition to the builder\'s 55',
          sh['props'].get('startPosition') == 55, sh['props'].get('startPosition'))
    check('sliding_sheet() carries no position — it is placed by startPosition',
          'position' not in sh['props'], sh['props'].get('position'))
    check('sliding_sheet() rounds the top corners only by default',
          sh['props'].get('borderRadius') == {'tl': 20, 'tr': 20, 'bl': 0, 'br': 0},
          sh['props'].get('borderRadius'))
    check('a sheet with no fill is refused (the hero would show through the content)',
          'is required' in _message(lambda: fk.sliding_sheet([])))
    for _bad in (101, -1, '55', True):
        check(f'startPosition {_bad!r} is refused',
              'percentage from 0 to 100' in _message(
                  lambda: fk.sliding_sheet([], fill_=_surf, start=_bad)))
    check('a positioned sheet is refused',
          'placed by start=' in _message(
              lambda: fk.sliding_sheet([], fill_=_surf, position=fk.relative())))
    _hero = fk.stack([], fixed_h=200)
    # Guarded: a refusal here must fail THIS row, not end the run and hide every row after it.
    try:
        _ok = fk.screen('scr_sheet', [_hero, fk.sliding_sheet(
            [fk.stack([]), fk.footer([], fill_=_surf)], fill_=_surf)], caption='scr_sheet')
        _kinds = [_ok['elements']['map'][c['id']]['type']
                  for c in _ok['elements']['hierarchy']['children']]
    except ValueError as _exc:
        _kinds = f'screen() refused: {_exc}'
    check('a cover element beside a sheet with a footer inside it builds',
          _kinds == ['stack', 'sliding-sheet'], _kinds)
    check('a sheet nested in a stack is refused',
          'not a direct child of the screen' in _message(lambda: fk.screen(
              'scr_n', [fk.stack([fk.sliding_sheet([], fill_=_surf)])], caption='scr_n')))
    check('two sheets on one screen are refused',
          'at most one' in _message(lambda: fk.screen(
              'scr_2', [fk.sliding_sheet([], fill_=_surf), fk.sliding_sheet([], fill_=_surf)], caption='scr_2')))
    check('a footer nested in a stack inside the sheet is refused',
          'nested inside another element' in _message(lambda: fk.screen(
              'scr_f', [fk.sliding_sheet([fk.stack([fk.footer([], fill_=_surf)])],
                                         fill_=_surf)], caption='scr_f')))
    check('a footer nested in a stack on a plain screen is refused',
          'nested inside another element' in _message(lambda: fk.screen(
              'scr_g', [fk.stack([fk.footer([], fill_=_surf)])], caption='scr_g')))

    # carousel() — the swipeable element. Same story as footer(): the module exposed no way to
    # build one, so an author reaching for a reviews slider found only stack(), and the result
    # was a static card plus decorative dot stacks — one frozen slide, dead dots, and a
    # screenshot that looks finished. The preview never swipes, so no local render sees it.
    car = [n for n in node_map.values() if n['type'] == 'carousel'][0]
    check('carousel() emits type carousel', car['type'] == 'carousel')
    check('carousel props match the real-export key set (no layout prop exists on a carousel)',
          set(car['props']) == {'gap', 'width', 'height', 'slideWidth', 'slideHeight', 'dots'},
          str(sorted(car['props'])))
    check('slide geometry is fixed — a hug slide is dropped on device',
          car['props']['slideWidth']['type'] == 'fixed'
          and car['props']['slideHeight']['type'] == 'fixed')
    check('height defaults to the slide height',
          car['props']['height'] == car['props']['slideHeight'])
    check('the dots are the element\'s own, with all four keys IDots requires',
          set(car['props']['dots']) == {'color', 'activeColor', 'size', 'gap'},
          str(sorted(car['props']['dots'])))
    check('one node per slide, and no dot children among them',
          len([n for n in node_map.values() if str(n.get('caption', '')).startswith('Slide')]) == 3)
    check('a single-slide carousel raises (that is the frozen slide)',
          raises(lambda: fk.carousel([fk.stack([])], slide_w=340, slide_h=120)))
    check('dot-like stacks passed as slides raise (the dots come from props.dots)',
          raises(lambda: fk.carousel(
              [fk.stack([], fixed_w=6, fixed_h=6, corner=fk.radius(9999)) for _ in range(3)],
              slide_w=340, slide_h=120)))
    check('dots=False omits the key rather than emitting a partial IDots',
          'dots' not in fk.carousel([fk.stack([]), fk.stack([])], slide_w=340, slide_h=120,
                                    dots=False)['props'])
    check('a dot colour given as a theme id becomes a color-style, so the dots follow the theme',
          fk.carousel([fk.stack([]), fk.stack([])], slide_w=340, slide_h=120,
                      dot_color='muted')['props']['dots']['color']
          == {'type': 'color-style', 'colorId': 'muted'})
    check('a dot colour given as a hex stays a hex',
          fk.carousel([fk.stack([]), fk.stack([])], slide_w=340, slide_h=120,
                      dot_color='#101828')['props']['dots']['color']['type'] == 'hex')

    # --- conditions, actions and tabs: the three transformer refusals flowkit could not
    # express before 2026-08-28. Each raise below is a hard 422 made unrepresentable.
    check('when() builds the third visibility form, a single predicate in an && group '
          '(the shape every real export carries and the builder edits)',
          fk.when(fk.not_empty(fk.ref('email.value')))
          == {'type': 'conditional',
              'condition': {'type': '&&', 'predicates': [
                  {'type': 'notEmpty', 'left': {'type': 'var', 'variableId': 'email.value'}}]}})
    _any = fk.any_(fk.eq(fk.ref('a'), 1), fk.eq(fk.ref('b'), 2))
    check('when() keeps a group as it is', fk.when(_any)['condition'] == _any)
    _ca = fk.conditional_action([(fk.eq(fk.ref('a'), 1), [])])
    check('conditional_action() groups a bare case predicate',
          _ca['payload']['cases'][0][0]['type'] == '&&')
    _es = fk.eq({'type': 'elementState', 'elementId': 'el_next'}, 'st_locked')
    check('an elementState operand is accepted (the service compiles it)',
          fk.when(_es)['condition']['predicates'][0] == _es)
    check('an elementState with no elementId is refused',
          raises(lambda: fk.when(fk.eq({'type': 'elementState'}, 'default'))))
    check('a comparison auto-wraps a bare value as a const, which is what the walker wants',
          fk.eq(fk.ref('g.selectedOptionId'), 'gold')['right']
          == {'type': 'const', 'value': 'gold'})
    check('`assign` is refused as a condition (no case in the walker)',
          raises(lambda: fk.when({'type': 'assign', 'left': fk.ref('a'),
                                  'right': fk.lit(1)})))
    check('...but `assign` is exactly what set_variable emits, where it IS legal',
          fk.set_variable([('a', 1)])['payload'][0]['type'] == 'assign')
    check('an unknown expression type is refused',
          raises(lambda: fk.when({'type': 'bogus'})))
    check('an empty variableId is refused',
          raises(lambda: fk.when({'type': 'var', 'variableId': ''})))
    check('a comparison missing an operand is refused',
          raises(lambda: fk.when({'type': '==', 'left': fk.ref('a')})))
    check('a bare string where an expression belongs is refused',
          raises(lambda: fk.when('email.value'), (ValueError, TypeError)))
    check('predicates ABSENT is accepted, because the service accepts it',
          fk.when({'type': '&&'})['condition'] == {'type': '&&'})
    check('ref() refuses an empty id', raises(lambda: fk.ref('')))

    check('open_url refuses an empty url', raises(lambda: fk.open_url('')))
    check('open_url emits payload.url', fk.open_url('https://a.io/t')['payload']['url']
          == 'https://a.io/t')
    check('restore() is restorePurchases and takes no payload',
          fk.restore() == {'id': 'act_restore', 'type': 'restorePurchases'})
    buy = fk.purchase('plans', on_success=fk.navigate('scr_thanks'), on_cancel=[])
    check('purchase(on_success=) writes payload.onResult.success',
          buy['payload']['onResult']['success'][0]['payload']['screen'] == 'scr_thanks')
    check('on_cancel is the userCanceled list, kept empty as given',
          buy['payload']['onResult']['userCanceled'] == [])
    check('a result left out is not written', 'fail' not in buy['payload']['onResult'])
    check('purchase() with no outcomes has no onResult', 'onResult' not in
          fk.purchase('plans')['payload'])
    two = fk.restore(on_fail=[fk.alert(title='x'), fk.navigate('scr_help')])['payload']['onResult']
    check('nested actions get their own ids',
          [a['id'] for a in two['fail']] == ['act_restore_fail', 'act_restore_fail_2'])
    check('an outcome cannot start a second purchase',
          raises(lambda: fk.purchase('plans', on_success=fk.purchase('more'))))
    check('...not even inside a conditional', raises(lambda: fk.purchase('plans', on_fail=[
        fk.conditional_action([], default=[fk.restore()])])))
    check('a navigate after the purchase in one tap is refused',
          raises(lambda: fk.stack([], actions=[fk.purchase('plans'), fk.navigate('scr_x')])))
    check('a navigate before it is fine',
          bool(fk.stack([], actions=[fk.navigate('scr_x'), fk.purchase('plans')])))
    ask = fk.request_permission()
    check('request_permission() asks for push and goes on with Navigate Next, as the builder starts it',
          ask == {'id': 'act_permission', 'type': 'requestPermission', 'payload': {
              'permission': 'push', 'onResult': {'response': [
                  {'id': 'act_permission_response', 'type': 'navigateNext'}]}}})
    check('request_permission(on_response=None) is a bare request with no onResult',
          'onResult' not in fk.request_permission(on_response=None)['payload'])
    check('request_permission refuses a permission the action does not know',
          raises(lambda: fk.request_permission(permission='notifications')))
    loc = fk.request_permission(permission='location_when_use', on_granted=fk.navigate('scr_map'),
                                on_denied=fk.navigate('scr_why'))
    check('request_permission takes a kind and granted, denied and response lists',
          loc['payload']['permission'] == 'location_when_use'
          and list(loc['payload']['onResult']) == ['granted', 'denied', 'response']
          and loc['payload']['onResult']['granted'][0]['id'] == 'act_permission_granted')
    check('request_permission refuses granted or denied without response',
          raises(lambda: fk.request_permission(on_granted=fk.navigate('scr_x'), on_response=None)))
    check('a response cannot start a purchase',
          raises(lambda: fk.request_permission(on_response=fk.purchase('plans'))))
    check('a purchase outcome cannot hold a permission request',
          raises(lambda: fk.purchase('plans', on_success=fk.request_permission())))
    check('a navigate after the request in one tap is refused',
          raises(lambda: fk.stack([], actions=[fk.request_permission(), fk.navigate('scr_x')])))
    check('select_product refuses an empty element id',
          raises(lambda: fk.select_product('')))
    check('custom_action refuses an empty payload id', raises(lambda: fk.custom_action('')))
    check('alert with neither title nor message is refused', raises(lambda: fk.alert()))
    check('alert with only a message is fine', fk.alert(message='Hi')['payload'] == {'message': 'Hi'})
    check('set_variable refuses an empty assignment list', raises(lambda: fk.set_variable([])))
    check('set_variable refuses an assignment with no target',
          raises(lambda: fk.set_variable([('', 1)])))
    check('conditional_action refuses an empty case list',
          raises(lambda: fk.conditional_action([])))
    check('conditional_action refuses a case that is not a (predicate, actions) pair',
          raises(lambda: fk.conditional_action([(fk.ref('a'),)]), (ValueError, TypeError)))
    check('conditional_action emits [predicate, value] tuples',
          len(fk.conditional_action([(fk.eq(fk.ref('a'), 1), [fk.close()])])
              ['payload']['cases'][0]) == 2)
    check('an empty conditional branch becomes the real export\'s no-op, not an omission',
          fk.conditional_action([(fk.eq(fk.ref('a'), 1), [])])['payload']['default']['value']
          == [{'id': '', 'type': 'nothing'}])

    SEL = {'fill': fk.fill('pillOn')}

    def _tabs(**kw):
        kw.setdefault('item_selected', SEL)
        return fk.tabs([fk.tab([fk.text('M')], [fk.text('mp')]),
                        fk.tab([fk.text('A')], [fk.text('ap')])], **kw)

    check('tabs() stamps ONE group id on every tab-item, so they cannot disagree',
          {e['props']['groupId'] for e in fk.flatten([_tabs(group_id='g')])[0].values()
           if e.get('type') == 'tab-item'} == {'g'})
    check('tabs() emits the five element types a real export uses, not a flat bar',
          {e['type'] for e in fk.flatten([_tabs(group_id='g')])[0].values()}
          >= {'tabs', 'tab-bar', 'tab-item', 'tab-content-wrapper', 'tab-content'})
    check('tabs() pairs each label with its panel, so ordinal linkage cannot drift',
          len([e for e in fk.flatten([_tabs(group_id='g')])[0].values()
               if e.get('type') == 'tab-item'])
          == len([e for e in fk.flatten([_tabs(group_id='g')])[0].values()
                  if e.get('type') == 'tab-content']))
    check('tabs() refuses a single tab',
          raises(lambda: fk.tabs([fk.tab([], [])], group_id='g', item_selected=SEL)))
    check('tabs() refuses an empty group id', raises(lambda: _tabs(group_id='')))
    check('tabs() refuses a plain stack as a tab (a stack is never a group member)',
          raises(lambda: fk.tabs([fk.tab([], []), fk.stack([])], group_id='g', item_selected=SEL),
                 (ValueError, TypeError)))
    check('tabs() refuses two default tabs',
          raises(lambda: fk.tabs([fk.tab([], [], default=True),
                                  fk.tab([], [], default=True)],
                                 group_id='g', item_selected=SEL)))
    # A rounded segmented-control track. The real tabs export and the catalog's tabs-segmented
    # both put borderRadius on the tab-bar; without a parameter for it, a segment bar copied from
    # a reference could only be drawn rounded as a plain stack -- of product elements.
    _bars = lambda **kw: [e for e in fk.flatten([_tabs(group_id='g', **kw)])[0].values()
                          if e.get('type') == 'tab-bar']
    check('tabs(bar_corner=) rounds the tab-bar',
          _bars(bar_corner=fk.radius(16))[0]['props'].get('borderRadius') == fk.radius(16))
    check('...and without it the tab-bar carries no borderRadius',
          'borderRadius' not in _bars()[0]['props'])
    check('the tab-content-wrapper carries no layout, matching the real export',
          all('layout' not in e['props'] for e in fk.flatten([_tabs(group_id='g')])[0].values()
              if e.get('type') == 'tab-content-wrapper'))
    # --- the dead-pill defect: states declared, nothing overridden (finding 37) ---
    check('tabs() refuses a missing item_selected, naming the defect',
          raises(lambda: fk.tabs([fk.tab([], []), fk.tab([], [])], group_id='g'),
                 (ValueError, TypeError)))
    def _msg(fn):
        try: fn()
        except Exception as e: return str(e)
        return ''
    check('tabs() refuses an empty item_selected, and the message names the dead pill',
          'NOTHING ON SCREEN CHANGES' in _msg(lambda: _tabs(group_id='g', item_selected={})))
    check('every tab-item carries propsByState.selected — without it the pill never moves',
          all(e.get('propsByState', {}).get('selected')
              for e in fk.flatten([_tabs(group_id='g')])[0].values()
              if e.get('type') == 'tab-item'))
    check('the selected override is the props the caller passed, not a guess',
          all(e.get('propsByState', {}).get('selected') == SEL
              for e in fk.flatten([_tabs(group_id='g')])[0].values()
              if e.get('type') == 'tab-item'))
    check('every tab-item still declares the system selected state',
          all(e.get('states') == [{'id': 'selected', 'type': 'system'}]
              for e in fk.flatten([_tabs(group_id='g')])[0].values()
              if e.get('type') == 'tab-item'))
    check('tabs() sets layout.clipContent, which both sources set and panels need',
          all(e['props']['layout'].get('clipContent') is True
              for e in fk.flatten([_tabs(group_id='g')])[0].values()
              if e.get('type') == 'tabs'))
    check('heights default to hug — fill inside a hug parent collapses (trap 13)',
          all(e['props']['height'] == {'type': 'hug'}
              for e in fk.flatten([_tabs(group_id='g')])[0].values()
              if e.get('type') in ('tabs', 'tab-content-wrapper', 'tab-content')))
    check('content_height="fill" is still reachable for an all-fill chain',
          all(e['props']['height'] == {'type': 'fill'}
              for e in fk.flatten([_tabs(group_id='g', content_height='fill')])[0].values()
              if e.get('type') in ('tab-content-wrapper', 'tab-content')))
    check('a tab group declared other than single_choice is refused by screen()',
          raises(lambda: fk.screen('s1', [_tabs(group_id='g')], caption='s1',
                                   selectable_groups=[{'id': 'g', 'type': 'multi_choice'}])))
    check('a tab group declared single_choice is accepted',
          fk.screen('s1', [_tabs(group_id='g')], caption='s1',
                    selectable_groups=[{'id': 'g', 'type': 'single_choice'}])['id'] == 's1')
    check('a group passed as a bare string is refused with the dict shape it needs',
          raises(lambda: fk.screen('s1', [_tabs(group_id='g')], selectable_groups=['g'], caption='s1'), TypeError))
    check('a member whose group is not declared is refused',
          raises(lambda: fk.screen('s1', [fk.selectable([], group_id='nope')], caption='s1')))
    check('a group declared with no members is refused',
          raises(lambda: fk.screen('s1', [fk.text('hi')], caption='s1',
                                   selectable_groups=[{'id': 'g', 'type': 'toggle'}])))
    check('a group type outside the four real ones is refused',
          raises(lambda: fk.screen('s1', [fk.selectable([], group_id='g')], caption='s1',
                                   selectable_groups=[{'id': 'g', 'type': 'tabs'}])))

    def _cfg(vid, with_input=True):
        kids = []
        if with_input:
            inp = fk.stack([])
            inp['type'] = 'email-input'
            inp['props']['customId'] = 'email'
            kids.append(inp)
        kids.append(fk.stack([fk.text('Go')], visibility=fk.when(fk.not_empty(fk.ref(vid)))))
        return fk.config(screens=[fk.screen('scr_a', kids, caption='scr_a')])

    check('config() accepts a condition variable an input produces', _cfg('email.value')['screens'])
    check('config() refuses a condition variable nothing produces (the publish refuses it with unknown_variable_ref)',
          raises(lambda: _cfg('emial.value')))

    # --- the input family. `custom_id` is the producer for `<id>.value`, which is what every
    # conditional gate reads, so the failures here are the same 422 the condition helpers guard.
    check('email_input reproduces the real export prop set, key for key',
          set(fk.email_input('email', placeholder='Email', fill_=fk.fill('card'),
                             border='line',
                             corner=fk.radius(14), margin=fk.pad(22, 0, 0, 0))['props'])
          == {'border', 'borderRadius', 'customId', 'fill', 'font', 'height', 'margin',
              'padding', 'placeholder', 'position', 'validateEmailFormat', 'width'})
    check('every input type is emitted under its own element type',
          [fk.text_input('a')['type'], fk.email_input('b')['type'],
           fk.password_input('c')['type'], fk.number_input('d')['type'],
           fk.phone_input('e')['type'], fk.date_picker('f')['type'],
           fk.time_picker('g')['type'], fk.date_time_picker('h')['type']]
          == list(fk.INPUT_TYPES))
    check('an input refuses an empty custom_id (it is the producer for <id>.value)',
          raises(lambda: fk.text_input('')))
    check('a placeholder is a bare localizable string, not rich text',
          fk.text_input('a', placeholder='Name')['props']['placeholder']
          == {'values': {'en': 'Name'}, '_localizable': True})
    check('passing rich() as a placeholder is refused',
          raises(lambda: fk.text_input('a', placeholder=fk.rich('Name')),
                 (ValueError, TypeError)))
    check('date_picker refuses a format outside the schema enum',
          raises(lambda: fk.date_picker('d', date_format='dd/mm/yyyy')))
    check('date_picker accepts the three the schema allows',
          all(fk.date_picker('d', date_format=f)['props']['dateFormat'] == f
              for f in fk.DATE_FORMATS))
    check('time_picker refuses a format outside the enum',
          raises(lambda: fk.time_picker('t', time_format='24 hour')))
    check('number_input refuses a format outside the enum',
          raises(lambda: fk.number_input('n', number_format='float')))
    check('password_input refuses an unknown requirement key',
          raises(lambda: fk.password_input('p', requirements={'emoji': True})))
    check('password_input passes the schema-allowed requirement keys through',
          fk.password_input('p', requirements={'minLength': 8, 'number': True})
          ['props']['passwordRequirements'] == {'minLength': 8, 'number': True})
    # Same parameter name, same meaning, across helpers. An agent in the 2026-08-28 round hit
    # the version where it did NOT hold and had to repair a bare-string border by hand.
    check('an input border means what a stack border means (a theme colour id, wrapped)',
          fk.text_input('x', border='line')['props']['border']
          == fk.stack([], border='line')['props']['border'])
    check('an input border refuses a pre-built object, so the two cannot drift apart',
          raises(lambda: fk.text_input('x', border={'color': 1}), (ValueError, TypeError)))
    check('border_width carries through on an input as it does on a stack',
          fk.text_input('x', border='line', border_width=2)['props']['border']['width'] == 2)

    check('email_input validate_format defaults on and is a real boolean',
          fk.email_input('e')['props']['validateEmailFormat'] is True)

    def _two_inputs(id_a, id_b):
        return fk.config(screens=[fk.screen('s1', [fk.email_input(id_a), fk.text_input(id_b)], caption='s1')],
                         typography=[('body', 'Body', 16, 'regular')])

    check('config() refuses two inputs sharing one customId', raises(lambda: _two_inputs('x', 'x')))
    check('config() accepts distinct customIds', bool(_two_inputs('x', 'y')['screens']))

    def _gated(vid):
        return fk.config(screens=[fk.screen('s1', [
            fk.email_input('email'),
            fk.stack([fk.text('Go')], visibility=fk.when(fk.not_empty(fk.ref(vid))))], caption='s1')],
            typography=[('body', 'Body', 16, 'regular')])

    check('an input PRODUCES the variable a condition consumes', bool(_gated('email.value')))
    check('...and a typo in that variable is still caught', raises(lambda: _gated('emial.value')))

    # --- theme colour hexes. The accepted/refused split below was measured against the real
    # transform service on 2026-08-28, and it is POSITION-SCOPED: element colours accept all
    # of these, theme colours accept only #RRGGBB.
    def _theme(h):
        return fk.config(screens=[fk.screen('s1', [fk.text('hi')], caption='s1')],
                         colors=[('bg', 'Bg', h, '#000000')],
                         typography=[('body', 'Body', 16, 'regular')])

    for good in ('#FFFFFF', '#ffffff', '#00ff7f'):
        check(f'theme hex {good} is accepted (service: ACCEPTED)', bool(_theme(good)))
    for bad_hex in ('#fff', '', 'FFFFFF', '#FFFFFFD9', '#FFFFFFF', 'white'):
        check(f'theme hex {bad_hex!r} raises (service: REFUSED, and location-free)',
              raises(lambda h=bad_hex: _theme(h)))
    check('an ELEMENT colour stays lax — the service accepts a 3-digit hex there',
          fk.hex_color('#fff')['hex'] == '#fff')

    # --- on_selected(): the capability whose ABSENCE shipped a broken paywall (2026-08-28).
    # Without it there was no way to express "selected" from this module, so the look got baked
    # into whichever card started selected and tapping changed nothing on screen.
    _card = fk.on_selected(fk.product([], product_id='p1', group_id='plans', default=True),
                           fill=fk.fill('planOn'), padding=fk.pad(16, 16, 16, 16))
    check('on_selected declares the system selected state on a group member',
          _card['states'] == [{'id': 'selected', 'type': 'system'}])
    check('on_selected puts the overrides under propsByState.selected',
          sorted(_card['propsByState']['selected']) == ['fill', 'padding'])
    _txt = fk.on_selected(fk.text(fk.rich('Annual'), preset='plan'), color=fk.color('ink'))
    check('on_selected works on a descendant too — a text carries the override',
          _txt['propsByState']['selected']['color']['colorId'] == 'ink')
    check('...and does NOT declare states on a non-member element', _txt.get('states') == [])
    check('on_selected with no overrides raises (it would silently do nothing)',
          raises(lambda: fk.on_selected(fk.text(fk.rich('x')))))
    # A state replaces each prop whole (flow-schema.md, trap 17): a delta font over a preset
    # draws in the system font, so the helper refuses an override that drops a base key.
    check('on_selected refuses a font override that drops the base preset',
          'font.preset' in _message(lambda: fk.on_selected(
              fk.text(fk.rich('x'), preset='plan'), font={'weight': 'bold'})))
    # A resolved preset draws whole (flow-schema.md, trap 3): a weight beside it is ignored.
    check('on_selected refuses a preset with its own weight',
          'preset AND weight' in _message(lambda: fk.on_selected(
              fk.text(fk.rich('x'), preset='plan'), font={'preset': 'plan', 'weight': 'bold'})))
    check('on_selected accepts another preset in place of the base one',
          fk.on_selected(fk.text(fk.rich('x'), preset='plan'), font={'preset': 'planBold'})
          ['propsByState']['selected']['font'] == {'preset': 'planBold'})
    check('on_selected accepts a manual font with its own size in place of the preset',
          fk.on_selected(fk.text(fk.rich('x'), preset='plan'),
                         font={'size': 16, 'weight': 'bold'})
          ['propsByState']['selected']['font']['size'] == 16)
    check('on_selected accepts a colour switched to another variant (not a partial value)',
          fk.on_selected(fk.text(fk.rich('x'), color_id='ink'),
                         color=fk.hex_color('#FFFFFF'))['propsByState']['selected']['color']
          ['hex'] == '#FFFFFF')

    # --- carousel margin: the dot band is the last few px of the carousel's own box and the
    # next element starts immediately after, so clearance is a margin and nothing else.
    _c = fk.carousel([fk.stack([]), fk.stack([])], slide_w=300, slide_h=100,
                     margin={'bottom': 12})
    check('carousel() accepts a margin', _c['props']['margin'] == {'bottom': 12})
    check('carousel() without one writes no margin key',
          'margin' not in fk.carousel([fk.stack([]), fk.stack([])],
                                      slide_w=300, slide_h=100)['props'])

    # external: the generated flow refers to the selected slide, rejects an invalid slide
    # number and omits the setting when the caller leaves it unset.
    for why, arg, error_range in (
            ('start_slide=2 writes the id of the second slide', 2, None),
            ('start_slide=0 refuses and names the range 1..3', 0, '1..3'),
            ('start_slide above the slide count refuses and names the range 1..3', 4, '1..3'),
            ('no start_slide writes no startSlide key', None, None)):
        _slides = [fk.stack([]) for _ in range(3)]
        _make = lambda: fk.carousel(_slides, slide_w=300, slide_h=100,
                                    **({} if arg is None else {'start_slide': arg}))
        if error_range is not None:
            check(why, error_range in _message(_make))
        elif arg is None:
            check(why, 'startSlide' not in _make()['props'])
        else:
            check(why, _make()['props'].get('startSlide') == _slides[arg - 1]['id'])

    # autoplay: the builder's `scrollAnimation`, all three keys or the schema refuses it.
    _two = lambda **k: fk.carousel([fk.stack([]), fk.stack([])], slide_w=300, slide_h=100, **k)
    check('autoplay=3000 writes scrollAnimation with delay, duration and easing',
          _two(autoplay=3000)['props'].get('scrollAnimation')
          == {'delay': 3000, 'duration': 300, 'easing': 'ease-in-out'})
    check('no autoplay writes no scrollAnimation key', 'scrollAnimation' not in _two()['props'])
    check('autoplay=0 refuses', raises(lambda: _two(autoplay=0)))
    check('autoplay as seconds (2.5) refuses', raises(lambda: _two(autoplay=2.5)))
    check('an unknown autoplay_easing refuses',
          raises(lambda: _two(autoplay=3000, autoplay_easing='spring')))

    _COLORS_MIN = [('bg', 'Background', '#FFFFFF', '#101014'),
                   ('ink', 'Ink', '#111114', '#F5F5F7')]
    _TYPO_MIN = [('body', 'Body', 16, 'regular')]

    # --- switch_rich: conditional copy, the mechanism behind a personalization payoff.
    # Shape asserted against the real export tests/fixtures do not carry one of, so the
    # reference is bf5d731e ("Language onboarding — quizzes + branching") in the sandbox app:
    # the switch nests INSIDE the locale, cases are [cond, const] PAIRS, default is a const.
    _sw = fk.switch_rich(
        [(fk.eq(fk.ref('goal.selectedOptionId'), 'sleep'), ['Sleep plan'])],
        default=['Your plan'])
    _en = _sw['values']['en']
    check('switch_rich nests the switch inside the locale, not around it',
          _sw['_localizable'] is True and _en['type'] == 'switch')
    check('switch_rich emits [condition, const] case pairs',
          isinstance(_en['cases'][0], list) and len(_en['cases'][0]) == 2
          and _en['cases'][0][1]['type'] == 'const')
    check('switch_rich wraps each branch as paragraph blocks, like rich()',
          _en['default']['value'][0]['type'] == 'paragraph'
          and _en['default']['value'][0]['content'][0]['text'] == 'Your plan')
    check('switch_rich takes a bare string as one part',
          fk.switch_rich([(fk.eq(fk.ref('goal.selectedOptionId'), 'a'), 'X')],
                         default='Y')['values']['en']['cases'][0][1]['value'][0]
          ['content'][0]['text'] == 'X')
    check('switch_rich carries Span styling through a branch',
          _sw is not None and fk.switch_rich(
              [(fk.eq(fk.ref('goal.selectedOptionId'), 'a'), [fk.Span('b', bold=True)])],
              default='y')['values']['en']['cases'][0][1]['value'][0]['content'][0]
          ['attrs']['bold'] is True)
    check('switch_rich with no cases raises (it would render the default and nothing else)',
          raises(lambda: fk.switch_rich([], default='x')))
    check('switch_rich rejects a built localizable as parts (it would nest a values map)',
          raises(lambda: fk.switch_rich(
              [(fk.eq(fk.ref('g.selectedOptionId'), 'a'), fk.rich('x'))], default='y'),
              TypeError))
    check('switch_rich rejects a malformed case pair',
          raises(lambda: fk.switch_rich([(fk.eq(fk.ref('g.selectedOptionId'), 'a'),)],
                                        default='y'), TypeError))
    check('switch_rich checks the condition against the service walker',
          raises(lambda: fk.switch_rich([({'type': 'assign'}, 'x')], default='y')))

    # An unresolved variable in a conditional-text switch is refused by the publish
    # (unknown_variable_ref), so config() refuses it first. A `variable` SPAN in the same prop is
    # refused by the publish too, but config() does not check spans. Both directions, so the
    # check stays on the switch only.
    def _doc(content_prop):
        t = fk.text(fk.rich('x'), preset='body', color_id='ink')
        t['props']['content'] = content_prop
        member = fk.selectable([fk.text(fk.rich('A'), preset='body', color_id='ink')],
                               group_id='goal', custom_id='a', default=True)
        s = fk.screen('scr_a', [member, t], caption='scr_a', fill_=fk.fill('bg'),
                      selectable_groups=[{'id': 'goal', 'type': 'single_choice'}])
        return lambda: fk.config(screens=[s], colors=_COLORS_MIN, typography=_TYPO_MIN)

    check('config() accepts a conditional-text switch on a group that exists',
          _doc(fk.switch_rich([(fk.eq(fk.ref('goal.selectedOptionId'), 'a'), 'A')],
                              default='B'))() is not None)
    check('config() refuses a conditional-text switch naming nothing (hard 422 otherwise)',
          raises(_doc(fk.switch_rich(
              [(fk.eq(fk.ref('nosuch.selectedOptionId'), 'a'), 'A')], default='B'))))
    check('...and still leaves a dotted variable SPAN alone — the publish owns those',
          _doc(fk.rich('Hi ', fk.Var('nosuch.value')))() is not None)

    # A dotless span id is a declared variable, a bare product field or a timer part; any other
    # is refused at publish ("Text variable ... is not declared in the flow"). The common case is
    # a formula shown in text and left out of variables=(...).
    def _span_doc(var_id, variables=()):
        t = fk.text(fk.rich('Save ', fk.Var(var_id)), preset='body', color_id='ink')
        s = fk.screen('scr_a', [t], caption='scr_a', fill_=fk.fill('bg'))
        return lambda: fk.config(screens=[s], colors=_COLORS_MIN, typography=_TYPO_MIN,
                                 variables=variables)
    save = fk.formula('save_pct', '40')
    check('config() refuses a text span of a formula left out of variables=(...)',
          raises(_span_doc(save['id'])))
    check('...and accepts it once the formula is declared',
          _span_doc(save['id'], variables=[save])() is not None)
    check('...and accepts a bare product field and a timer part',
          _span_doc('prod_price')() is not None and _span_doc('timer_minutes')() is not None)

    # --- a timer that fires must have a child. Device-measured 2026-09-01 over three trips:
    # the childless form does NOT advance, and every other gate is blind (validate passes both,
    # preview never navigates at all). Raised rather than warned: the flow stops dead and only
    # hardware can show it. This CORRECTS the shape patterns.md published as device-verified.
    check('a timer with a timer-end action and no children raises',
          raises(lambda: fk.timer([], custom_id='d', seconds=3,
                                  actions=[fk.navigate('scr_next')])))
    check('...and the same timer WITH a child is fine',
          fk.timer([fk.timer_digits(units=('seconds',))], custom_id='d', seconds=3,
                   actions=[fk.navigate('scr_next')])['interactions'][0]['trigger']
          == 'timer-end')
    check('...while a childless timer with NO action stays legal (a decorative countdown)',
          fk.timer([], custom_id='d', seconds=3)['type'] == 'timer')

    # ---- single_plan(): on a one-plan screen the plan's text block IS the product element.
    # The old attach_point() emitted an empty hidden `product` beside loose price text; the
    # builder draws that as a 1x1 box that breaks the layout, and the preview collapses it.
    _name = fk.text(fk.rich('Premium'))
    _sp = fk.single_plan([_name], product_id='p-uuid', group_id='plans')
    check('single_plan is a product element',
          _sp['type'] == 'product')
    check('single_plan holds the plan text as its children',
          _sp['_children'] == [_name])
    check('single_plan binds the product and the group, and starts selected',
          _sp['props']['product'] == {'id': 'p-uuid'} and _sp['props']['groupId'] == 'plans'
          and _sp['props']['default'] is True)
    check('single_plan carries no selected look — there is nothing to pick',
          'propsByState' not in _sp)
    _e = None
    try:
        fk.single_plan([], product_id='p-uuid', group_id='plans')
    except ValueError as e:
        _e = str(e)
    check('single_plan refuses an empty block, naming the 1x1 box', _e and '1x1' in _e)
    _e = None
    try:
        fk.single_plan([_name], product_id='p-uuid', group_id='plans', visibility=fk.hidden())
    except ValueError as e:
        _e = str(e)
    check('single_plan refuses to be hidden', _e and 'visibility' in _e)
    _e = None
    try:
        fk.attach_point(product_id='p-uuid', group_id='plans')
    except ValueError as e:
        _e = str(e)
    check('attach_point raises and points at single_plan', _e and 'single_plan' in _e)

    # --- id hygiene: the ids that become identifiers in the generated script ---------------
    #
    # An element id outside [A-Za-z0-9_] breaks the generated runtime script and the flow draws
    # a BLACK SCREEN on device, while validate, the schema check and `config preview` all stay
    # green. Unrepresentable beats detectable, so config() raises. SCREEN ids are deliberately
    # NOT checked: 4 of 36 screen ids in the corpus are bare UUIDs on published flows.
    def _doc(screens, **kw):
        return fk.config(screens=screens,
                         colors=[('ink', 'Ink', '#111114', '#F5F5F7')],
                         typography=[('body', 'Body', 16, 'regular')], **kw)

    def _scr(sid, eid, **kw):
        return fk.screen(sid, [fk.text(fk.rich('Hi'), node_id=eid, preset='body',
                                       color_id='ink')], caption=sid, **kw)

    check('config() accepts an element id with a hyphen — the script writes it as `_`',
          _doc([_scr('scr_1', 'el-hero')]) is not None)
    check('config() raises on el-hero and el_hero — the same name in the generated script',
          raises(lambda: _doc([_scr('scr_1', 'el-hero'), _scr('scr_2', 'el_hero')])))
    check('config() accepts a UUID SCREEN id — real published exports use one',
          _doc([_scr('9fd7c4e1-2b3a-4c5d-8e6f-0a1b2c3d4e5f', 'el_ok')]) is not None)
    check('config() raises on the same element id across two screens',
          raises(lambda: _doc([_scr('scr_1', 'el_cta'), _scr('scr_2', 'el_cta')])))
    check('config() raises on an off-charset customId',
          raises(lambda: _doc([fk.screen('scr_1', [
              fk.text_input('user-name', node_id='el_in')], caption='scr_1')])))

    # The transformer's pattern: any casing, `-` or `_` (the publish writes one casing out);
    # `sr-Latn` is a real code in a real export, so the naive `^[a-z]{2}(-[A-Z]{2})?$` is wrong.
    check('config() raises on a code the publish refuses (english)',
          raises(lambda: _doc([_scr('scr_1', 'el_ok')],
                              locales=(('en', 'English'), ('english', 'English 2')))))
    check('config() accepts pt-BR, zh-Hans and sr-Latn',
          _doc([_scr('scr_1', 'el_ok')],
               locales=(('en', 'English'), ('pt-BR', 'Portuguese'),
                        ('zh-Hans', 'Chinese'), ('sr-Latn', 'Serbian'))) is not None)
    check('config() accepts other casings (pt-br, sr-latn)',
          _doc([_scr('scr_1', 'el_ok')],
               locales=(('en', 'English'), ('pt-br', 'Portuguese'),
                        ('sr-latn', 'Serbian'))) is not None)
    # --- icons resolve from the bundle, and _meta.icons is DERIVED ---------------------------
    # Used-here-declared-there is a two-place binding whose second place no gate can see, and the
    # name itself is a third: a phosphor name the renderer's bundle lacks draws blank with an
    # authored `raw` sitting right there.
    print('\nicons:')

    def _iconed(*nodes, **kw):
        return fk.config(screens=[fk.screen('scr_i', list(nodes), caption='scr_i')],
                         colors=[('ink', 'Ink', '#111114', '#F5F5F7')], **kw)

    check('icon() raises on a name the bundle does not carry',
          raises(lambda: fk.icon('CloseX')))
    check("icon()'s refusal says the element draws blank, not merely that the name is unknown",
          'BLANK' in _message(lambda: fk.icon('CloseX')))
    check('icon() raises on a weight the Builder does not publish',
          raises(lambda: fk.icon('Star', weight='thin')))
    check('icon() accepts a real name at a real weight',
          fk.icon('Star', weight='fill') is not None)

    _cfg = _iconed(fk.icon('ArrowRight'), fk.icon('Star', weight='fill'),
                   typography=[('body', 'Body', 16, 'regular')])
    _declared = {(i['name'], i['weight']) for i in _cfg['_meta']['icons']}
    check('config() declares every icon the tree uses',
          _declared == {('ArrowRight', 'regular'), ('Star', 'fill')}, sorted(_declared))
    check('a derived declaration carries the real markup',
          all(i['raw'].startswith('<svg') and '<path' in i['raw']
              for i in _cfg['_meta']['icons']))

    _spun = _iconed(fk.spinner('spinner1'), typography=[('body', 'Body', 16, 'regular')])
    check('config() declares a Builder custom icon used by spinner()',
          [(i['name'], i['weight']) for i in _spun['_meta']['icons']] == [('spinner1', 'regular')],
          _spun['_meta']['icons'])
    # spinner() deliberately does NOT restrict the name: a custom icon renders from its own
    # declared raw, so a house glyph is legal — but then the entry is the author's to supply,
    # and config() is where that becomes knowable.
    check('config() raises on a custom icon with no markup anywhere',
          raises(lambda: _iconed(fk.spinner('houseGlyph'),
                                 typography=[('body', 'Body', 16, 'regular')])))
    check('config() accepts that same custom icon when the author declares it',
          _iconed(fk.spinner('houseGlyph'), typography=[('body', 'Body', 16, 'regular')],
                  icons=[{'name': 'houseGlyph', 'weight': 'regular',
                          'raw': '<svg xmlns="http://www.w3.org/2000/svg"></svg>'}])
          is not None)

    _explicit = _iconed(fk.icon('ArrowRight'), typography=[('body', 'Body', 16, 'regular')],
                        icons=[{'name': 'ArrowRight', 'weight': 'regular', 'raw': '<svg/>'}])
    check("an author's own entry wins over the derived one",
          [i['raw'] for i in _explicit['_meta']['icons']] == ['<svg/>'],
          _explicit['_meta']['icons'])

    # --- structured product refs (011) and the screen registry (012) ---------------------
    # Both halves matter and they fail in opposite directions. An unconverted ref is a flow
    # that publishes without its offer; a ref converted on a guess is a flow the transformer
    # rejects outright (`unknown_product_group`, `malformed_target`). So every case below
    # asserts which way it went, and the negative cases outnumber the positive ones.
    def _refs(doc):
        found = []

        def walk(o):
            if isinstance(o, list):
                for x in o:
                    walk(x)
            elif isinstance(o, dict):
                if isinstance(o.get('attrs'), dict) and 'productRef' in o['attrs']:
                    found.append(o['attrs']['productRef'])
                if o.get('type') == 'productRef':
                    found.append({k: v for k, v in o.items() if k != 'type'})
                for x in o.values():
                    walk(x)
        walk(doc)
        return found

    _groups = [{'id': 'plans', 'type': 'product'}]
    _bound = fk.screen('scr_p', [
        fk.product([], product_id='p_year', group_id='plans', default=True, offer_id='7d1a0e5c-1b2c-4d3e-8f40-000000000007'),
        fk.product([], product_id='p_month', group_id='plans'),
        fk.text(fk.rich('then ', fk.Var('p_year.prod_price'))),
        fk.text(fk.rich('now ', fk.Var('plans.selectedProduct.prod_price'))),
        fk.text(fk.rich('mine ', fk.Var('my_custom.value'))),
    ], caption='scr_p', selectable_groups=_groups)
    _found = _refs(_bound)
    check('a bound product resolves, carrying its offer id',
          {'target': {'kind': 'product', 'id': 'p_year', 'offerId': '7d1a0e5c-1b2c-4d3e-8f40-000000000007'},
           'field': 'prod_price'} in _found, _found)
    check("a product group's selectedProduct resolves",
          {'target': {'kind': 'selected', 'groupId': 'plans'},
           'field': 'prod_price'} in _found, _found)
    check('the legacy variableId is kept beside the ref (dual write)',
          'p_year.prod_price' in json.dumps(_bound))
    check('an ordinary dotted variable is left alone',
          not any('my_custom' in json.dumps(r) for r in _found))
    check('a base binding omits offerId rather than nulling it',
          {'id': 'p_month'} in _bound['products'] and
          {'id': 'p_year', 'offerId': '7d1a0e5c-1b2c-4d3e-8f40-000000000007'} in _bound['products'], _bound['products'])

    # A DSL operand, which is REPLACED rather than dual-written: an expression has one type.
    # This is a separate branch from the rich-text spans above and needs its own case — a
    # field-value comparison migrates on its own, independently of the identity pair below.
    _dsl = fk.screen('scr_v', [
        fk.product([], product_id='p_a', group_id='plans', default=True, offer_id='7d1a0e5c-1b2c-4d3e-8f40-0000000000aa'),
        fk.stack([fk.text('Trial')],
                 visibility=fk.when(fk.eq(fk.ref('p_a.is_free_trial'), fk.lit(True)))),
    ], caption='scr_v', selectable_groups=_groups)
    check('a DSL var operand becomes a productRef node, offer and all',
          {'target': {'kind': 'product', 'id': 'p_a', 'offerId': '7d1a0e5c-1b2c-4d3e-8f40-0000000000aa'},
           'field': 'is_free_trial'} in _refs(_dsl), _refs(_dsl))
    check('its literal operand is untouched', '"value": true' in json.dumps(_dsl))

    # Migration 011's leftovers taxonomy, one case each. All three stay legacy.
    _ambiguous = fk.screen('scr_a', [
        fk.product([], product_id='p', group_id='plans', default=True, offer_id='7d1a0e5c-1b2c-4d3e-8f40-0000000000b1'),
        fk.product([], product_id='p', group_id='plans', offer_id='7d1a0e5c-1b2c-4d3e-8f40-0000000000b2'),
        fk.text(fk.rich(fk.Var('p.prod_price'))),
    ], caption='scr_a', selectable_groups=_groups)
    check('two offers of one product on a screen: no ref, the offer is unguessable',
          _refs(_ambiguous) == [], _refs(_ambiguous))

    _unbound = fk.screen('scr_u', [fk.text(fk.rich(fk.Var('ghost.prod_price')))], caption='scr_u')
    check('a product bound nowhere on the screen: no ref',
          _refs(_unbound) == [] and 'ghost.prod_price' in json.dumps(_unbound))

    # A product the screen reads but no element binds: a crossed-out price of a second product.
    _read = fk.screen('scr_r', [
        fk.product([fk.text(fk.rich(fk.Var('p_week.prod_price')))], product_id='p_week',
                   group_id='plans', default=True),
        fk.text(fk.rich('was ', fk.Var('p_old.prod_price'))),
    ], selectable_groups=_groups, read_products=['p_old'], caption='scr_r')
    check('read_products puts a read-only product in the registry, after the bound ones',
          _read.get('products') == [{'id': 'p_week'}, {'id': 'p_old'}], _read.get('products'))
    check('a price of a read-only product resolves to a ref',
          {'target': {'kind': 'product', 'id': 'p_old'}, 'field': 'prod_price'} in _refs(_read),
          _refs(_read))
    check('predeclare() of that registry declares the read-only product too',
          [r['id'] for r in fk.predeclare('scr_r', _read['products'])['scr_r']['products']]
          == ['p_week', 'p_old'])
    check('read_products takes product ids, not a bare string',
          'list of product ids' in _message(lambda: fk.screen('scr_r', [], read_products='p_old', caption='scr_r'),
                                            TypeError))

    _foreign = fk.screen('scr_f', [
        fk.selectable([fk.text('a')], group_id='quiz'),
        fk.text(fk.rich(fk.Var('quiz.selectedProduct.prod_price'))),
    ], caption='scr_f', selectable_groups=[{'id': 'quiz', 'type': 'single_choice'}])
    check('selectedProduct on a non-product group: no ref (transformer would refuse it)',
          _refs(_foreign) == [], _refs(_foreign))

    # The two contracts a productRef must never enter.
    _purchase = fk.screen('scr_b', [
        fk.product([], product_id='p_a', group_id='plans', default=True),
        fk.stack([fk.text('Buy')], actions=[fk.purchase('plans')]),
    ], caption='scr_b', selectable_groups=_groups)
    check('a purchase payload keeps its dynamicProduct var node',
          '"product": {"type": "var", "variableId": "plans.selectedProduct"}'
          in json.dumps(_purchase))

    _assign = fk.screen('scr_s', [
        fk.product([], product_id='p_a', group_id='plans', default=True),
        fk.stack([fk.text('go')],
                 actions=[fk.set_variable([('p_a.prod_price', fk.lit('x'))])]),
    ], caption='scr_s', selectable_groups=_groups)
    check('assign.left stays a var node per the JSONAssign contract',
          '"left": {"type": "var", "variableId": "p_a.prod_price"}' in json.dumps(_assign))

    # An identity comparison converts as a UNIT or not at all: one structured side and one
    # legacy side compares a ref against a raw string and is always false.
    _pair = fk.screen('scr_c', [
        fk.product([], product_id='p_year', group_id='plans', default=True),
        fk.product([], product_id='p_month', group_id='plans'),
        fk.stack([fk.text('Best value')],
                 visibility=fk.when(fk.eq(fk.ref('plans.selectedProduct'),
                                          fk.lit('p_year')))),
    ], caption='scr_c', selectable_groups=_groups)
    check('an identity pair converts both operands, fieldless',
          _refs(_pair) == [{'target': {'kind': 'selected', 'groupId': 'plans'}},
                           {'target': {'kind': 'product', 'id': 'p_year'}}], _refs(_pair))

    _half = fk.screen('scr_d', [
        fk.product([], product_id='p_year', group_id='plans', default=True),
        fk.stack([fk.text('x')],
                 visibility=fk.when(fk.eq(fk.ref('plans.selectedProduct'),
                                          fk.lit('never_bound')))),
    ], caption='scr_d', selectable_groups=_groups)
    check('an unresolvable operand leaves BOTH sides legacy, never a mixed pair',
          _refs(_half) == [] and 'never_bound' in json.dumps(_half), _refs(_half))

    # A `const` purchase binds with no element behind it, and still has to be declared.
    _const = fk.screen('scr_e', [
        fk.stack([fk.text('buy')], actions=[
            {'id': 'a1', 'type': 'purchase',
             'payload': {'product': {'type': 'const',
                                     'value': {'id': 'p_const', 'offerId': '7d1a0e5c-1b2c-4d3e-8f40-0000000000aa'}}}}]),
    ], caption='scr_e')
    check('a const purchase product reaches the registry with no product element',
          _const['products'] == [{'id': 'p_const', 'offerId': '7d1a0e5c-1b2c-4d3e-8f40-0000000000aa'}], _const['products'])


    # --- catalog templates -----------------------------------------------------------------
    # A catalog template is the builder's own output, in the EXPORT shape. Until from_catalog()
    # existed there was no way to feed one to screen(), so the templates the skill tells agents
    # to prefer were unreachable from the module that assembles the document.
    _cat = json.load(open(os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references',
                                       'component-catalog.json')))
    _by_id = {c['id']: c for c in _cat['components']}

    _tpl = json.loads(json.dumps(_by_id['prod-vertical-list']['template']))
    _nodes = fk.from_catalog(_tpl, group_id='plans')
    check('from_catalog returns a list of nodes', isinstance(_nodes, list) and len(_nodes) == 1)
    check('from_catalog does not mutate the template it was given',
          _tpl == _by_id['prod-vertical-list']['template'])
    check('from_catalog renames the group so two templates cannot share one',
          all(n['props']['groupId'] == 'plans' for n in _nodes[0]['_children']))

    check('a screen that binds no product carries no `products` key (never an empty list)',
          'products' not in fk.screen('scr_none', [fk.text('Hello')], caption='scr_none'),
          str(fk.screen('scr_none', [fk.text('Hello')], caption='scr_none').get('products')))

    # The catalog keeps pre-v12 shapes; flowkit stamps 12, so from_catalog() must not carry them.
    def _all(node):
        yield node
        for kid in node.get('_children', []):
            yield from _all(kid)
    def _props_sets(node):
        yield node.get('props') or {}
        yield from (node.get('propsByState') or {}).values()
    _converted = [n for c in _cat['components'] if c.get('agent_allowed')
                  for root in fk.from_catalog(c) for n in _all(root)]
    check('from_catalog drops the pre-v12 border `style` (the catalog carries it on 123 borders)',
          not any('style' in (p.get('border') or {}) for n in _converted for p in _props_sets(n)))
    check('from_catalog wraps a v9 object fill into a one-layer array',
          not any(isinstance(p.get('fill'), dict) for n in _converted for p in _props_sets(n)))
    check('the catalog still carries the old shapes, so the two rows above test the conversion',
          '"style": "solid"' in json.dumps(_cat) and any(
              isinstance((n.get('props') or {}).get('fill'), dict)
              for n in _all(json.loads(json.dumps(_by_id['timer-blocks']['template'])
                                       .replace('"children"', '"_children"')))))
    check('every text align in an agent-allowed template is one the schema allows',
          all((n.get('props') or {}).get('align', 'left') in ('left', 'center', 'right')
              for n in _converted if n.get('type') == 'text'))

    def _walk_nodes(node):
        yield node
        for kid in node.get('_children', []):
            yield from _walk_nodes(kid)

    _all = list(_walk_nodes(_nodes[0]))
    check('from_catalog mints an id for every node',
          all(n.get('id') for n in _all) and len({n['id'] for n in _all}) == len(_all))
    check('from_catalog moves children into the authoring key',
          all('children' not in n for n in _all))

    # The footer template ships `"id": ""` on its restore interaction — the builder's placeholder.
    _foot = fk.from_catalog(json.loads(json.dumps(_by_id['footer']['template'])))
    _inters = [i for n in _walk_nodes(_foot[0]) for i in n.get('interactions', [])]
    check('from_catalog fills the placeholder interaction and action ids',
          _inters and all(i['id'] and all(a['id'] for a in i['actions']) for i in _inters))
    # An ENTRY is now the preferred argument — it carries the slots that `fills=`/`items=` need.
    check('from_catalog accepts a whole entry and uses its template',
          fk.from_catalog(_by_id['footer'])[0]['type'] == 'footer')
    check('from_catalog refuses something that is neither an entry nor a template',
          raises(lambda: fk.from_catalog({'caption': 'nope'}), TypeError))
    check('fills= on a bare template is refused, because slots live on the entry',
          raises(lambda: fk.from_catalog(_by_id['footer']['template'], fills={'cta': 'x'}),
                 TypeError))
    check('fills= writes through a declared slot',
          fk.from_catalog(_by_id['footer'], fills={'cta': 'Start now'}
                          )[0]['_children'][0]['_children'][0]['props']['content'] == 'Start now')
    # The sliding-sheet entry: the builder's default sheet with its placeholder text as a slot.
    # It must land on a screen through screen()'s placement guards, beside a cover element.
    try:
        _sheet = fk.from_catalog(_by_id['sliding-sheet'], fills={'content': 'Choose a plan'})[0]
        _sscr = fk.screen('scr_cat_sheet', [fk.stack([], fixed_h=200), _sheet], caption='scr_cat_sheet')
        _sroot = [_sscr['elements']['map'][c['id']] for c in _sscr['elements']['hierarchy']['children']]
        _sres = ([e['type'] for e in _sroot], _sroot[1]['props'].get('startPosition'),
                 [_sscr['elements']['map'][c['id']]['props']['content']
                  for c in _sscr['elements']['hierarchy']['children'][1]['children']])
    except (ValueError, KeyError, StopIteration) as _exc:
        _sres = f'refused: {_exc!r}'
    check('the catalog sliding-sheet converts, fills its content slot and sits at the root',
          _sres == (['stack', 'sliding-sheet'], 55, ['Choose a plan']), _sres)

    # A screen assembled from the two templates is the commonest paywall there is, and it has to
    # come out of the module publishable rather than merely well-formed.
    _plans = fk.from_catalog(json.loads(json.dumps(_by_id['prod-vertical-list']['template'])),
                             group_id='plans')
    for _i, _card in enumerate(_plans[0]['_children']):
        _card['props']['product'] = {'id': f'prod-{_i}'}
    try:
        _scr = fk.screen('scr_pay', _plans + fk.from_catalog(
            json.loads(json.dumps(_by_id['footer']['template']))), caption='scr_pay', scrollable=True,
            selectable_groups=[{'id': 'plans', 'type': 'product'}])
    except Exception as _exc:                                   # noqa: BLE001
        _scr = {'products': [{'id': f'screen() refused: {_exc}'}]}
    check('a screen built from the product template declares every card in its registry',
          [p['id'] for p in _scr['products']] == ['prod-0', 'prod-1', 'prod-2'],
          _scr.get('products'))

    # --- font weights ----------------------------------------------------------------------
    # `weight: 600` passes the publish gate and then kills the render.
    check('a numeric font weight is refused',
          'not a font weight' in _message(
              lambda: fk.config(screens=[], colors=[], typography=[('b', 'B', 16, 600)])))
    check('every name in FONT_WEIGHTS is accepted',
          all(fk.config(screens=[], colors=[],
                        typography=[('b', 'B', 16, w)])['theme']['typography'][0]['settings']
              ['weight'] == w for w in fk.FONT_WEIGHTS))
    check("FONT_WEIGHTS is the published schema's FontWeight, extrabold and black included",
          fk.FONT_WEIGHTS == ('thin', 'extralight', 'light', 'regular', 'medium', 'semibold',
                              'bold', 'extrabold', 'black'), fk.FONT_WEIGHTS)
    _fam = {'type': 'user', 'id': 'fam-1'}
    check('a text style can name an uploaded font family',
          fk.config(screens=[], colors=[], typography=[('h', 'H', 30, 'bold', None, None, _fam)])
          ['theme']['typography'][0]['settings'] == {'size': 30, 'weight': 'bold', 'family': _fam})
    check('a family that is not a FontFamily object is refused',
          'family' in _message(lambda: fk.config(
              screens=[], colors=[], typography=[('h', 'H', 30, 'bold', None, None, 'Brand')])))
    check('a colour given with no dark value shows light in dark mode',
          fk.config(screens=[], colors=[('ink', 'Ink', '#111111')], typography=[])
          ['theme']['colors'][0] == {'id': 'ink', 'name': 'Ink', 'light': {'hex': '#111111'}})

    # --- line height -------------------------------------------------------------------------
    # Points, not a multiplier: `1.15` is a 1.15pt line box and collapses the text.
    check('a multiplier lineHeight is refused with the point value to write',
          'Write 18 for 1.15' in _message(
              lambda: fk.config(screens=[], colors=[], typography=[('b', 'B', 16, 'bold', 1.15)])))
    check('a lineHeight in points is kept',
          fk.config(screens=[], colors=[], typography=[('h', 'H', 30, 'bold', 34, -1)])
          ['theme']['typography'][0]['settings'] ==
          {'size': 30, 'weight': 'bold', 'lineHeight': 34, 'letterSpacing': -1})
    check('the schema\'s percent form passes through the guard untouched',
          fk.config(screens=[], colors=[],
                    typography=[('h', 'H', 32, 'bold', {'type': 'percent', 'value': 110})])
          ['theme']['typography'][0]['settings']['lineHeight'] == {'type': 'percent', 'value': 110})

    # --- theme ids ---------------------------------------------------------------------------
    # One id for a colour and a preset is the device's "Duplicate Key": the flow will not open.
    check('a colour and a preset sharing an id are refused',
          'Duplicate Key' in _message(lambda: fk.config(
              screens=[], colors=[('cta', 'CTA', '#1F4CEA', '#1F4CEA')],
              typography=[('cta', 'CTA', 18, 'semibold')])))
    check('a colour id declared twice is refused',
          'declared twice' in _message(lambda: fk.config(
              screens=[], colors=[('a', 'A', '#000000', '#000000'), ('a', 'A2', '#FFFFFF', '#FFFFFF')])))
    check('distinct colour and preset ids are accepted',
          len(fk.config(screens=[], colors=[('ctaFill', 'CTA', '#1F4CEA', '#1F4CEA')],
                        typography=[('ctaLabel', 'CTA', 18, 'semibold')])['theme']['colors']) == 1)

    # --- catalog colour remap, and no customId on a tab -------------------------------------
    import json as _json, os as _os
    _cat = _json.load(open(_os.path.join(_os.path.dirname(fk.__file__), 'component-catalog.json')))
    _entry = next(e for e in _cat['components'] if 'gray-700' in _json.dumps(e['template']))
    _ids = lambda nodes: {n.get('colorId') for n in fk._walk_dicts(nodes) if n.get('type') == 'color-style'}
    _out = fk.from_catalog(_entry, colors={'gray-700': 'ink'})
    check('from_catalog(colors=) renames a template colour id', 'ink' in _ids(_out) and 'gray-700' not in _ids(_out))
    check('from_catalog() without colors keeps the template ids', 'gray-700' in _ids(fk.from_catalog(_entry)))
    check('from_catalog(colors=) leaves the catalog entry untouched', 'gray-700' in _json.dumps(_entry['template']))
    check('tab(custom_id=) is refused, with the reason',
          'no customId' in _message(lambda: fk.tab([fk.text(fk.rich('A'))], [], custom_id='x'), TypeError))

    # --- a firing timer must contain its own digits (device-measured) ------------------------
    _nav = [fk.navigate('scr_next')]
    check('a timer whose only child is plain text and fires is refused',
          'shows its digits' in _message(lambda: fk.timer([fk.text(fk.rich('Loading'))], seconds=2, actions=_nav)))
    check('a timer with digits coloured like the background is accepted',
          fk.timer([fk.timer_digits(('seconds',), color_id='bg')], seconds=2, actions=_nav)['type'] == 'timer')
    check('a timer with visible digits beside other copy is accepted',
          fk.timer([fk.stack([fk.text(fk.rich('Loading')), fk.timer_digits(('seconds',))])], seconds=2, actions=_nav)['type'] == 'timer')

    # --- the 12-month commitment plan: a monthly binding is its own identity ---------------
    # Vectors from the builder's own schema tests: `|bil:monthly` is appended to the frozen
    # string, so every plan-less id stays byte-identical.
    check('flow_product_id appends the plan for a monthly binding',
          fk.flow_product_id('screen-1', 'annual', None, 'monthly') == '8df64459-897f-5c1b-840c-764c04fe5c1c')
    check('flow_product_id appends the plan after the offer',
          fk.flow_product_id('screen-1', 'annual', 'promo', 'monthly') == '6159a111-ba8a-59d8-b542-3d255d1d6234')
    check('product() writes billingPlanId after offerId, in the builder key order',
          list(fk.product([], product_id='p_year', group_id='plans', offer_id='7d1a0e5c-1b2c-4d3e-8f40-0000000000c0',
                          billing_plan='monthly')['props']['product']) == ['id', 'offerId', 'billingPlanId'])
    check('product() refuses a store offer code, naming where the offer id comes from',
          'product-offers list' in _message(lambda: fk.product([], product_id='p', group_id='plans',
                                                               offer_id='free-trial-7d')))
    check('predeclare() refuses a store offer code too',
          raises(lambda: fk.predeclare('scr_x', [('p', 'free-trial-7d')])))
    check('a fallback offer is held to the same rule',
          raises(lambda: fk.product([], product_id='p', group_id='plans', billing_plan='monthly',
                                    fallback_offer_id='spring_promo')))
    check('product() refuses a plan other than monthly, with the reason',
          'monthly' in _message(lambda: fk.product([], product_id='p', group_id='plans', billing_plan='upfront')))
    check('product() refuses a fallback offer without the monthly plan',
          'fallback' in _message(lambda: fk.product([], product_id='p', group_id='plans',
                                                    fallback_offer_id='7d1a0e5c-1b2c-4d3e-8f40-0000000000d0')))
    _plan = fk.screen('scr_m', [
        fk.product([fk.text(fk.rich(fk.Var('p_year.prod_price')))],
                   product_id='p_year', group_id='plans', default=True),
        fk.product([fk.text(fk.rich(fk.Var('p_year@monthly.prod_billing_price'), ' / ',
                                    fk.Var('p_year@monthly.prod_billing_period')))],
                   product_id='p_year', group_id='plans', billing_plan='monthly',
                   fallback_offer_id='7d1a0e5c-1b2c-4d3e-8f40-0000000000d0'),
    ], caption='scr_m', selectable_groups=_groups)
    check('upfront and monthly of one product are two registry entries, the fallback on the monthly one',
          _plan['products'] == [{'id': 'p_year'},
                                {'id': 'p_year', 'billingPlanId': 'monthly', 'fallbackOfferId': '7d1a0e5c-1b2c-4d3e-8f40-0000000000d0'}],
          _plan['products'])
    check('the fallback offer never reaches the element props',
          'fallbackOfferId' not in json.dumps([e['props'] for e in _plan['elements']['map'].values()]))
    _found = _refs(_plan)
    check('an @monthly variable resolves to the monthly binding',
          {'target': {'kind': 'product', 'id': 'p_year', 'billingPlanId': 'monthly'},
           'field': 'prod_billing_price'} in _found, _found)
    check('a plain variable resolves to the upfront binding beside a monthly one',
          {'target': {'kind': 'product', 'id': 'p_year'}, 'field': 'prod_price'} in _found, _found)
    _meta = fk.predeclare('scr_m', _plan['products'])['scr_m']['products']
    check('predeclare takes registry entries and carries plan and fallback',
          _meta[1] == {'id': 'p_year', 'billingPlanId': 'monthly', 'fallbackOfferId': '7d1a0e5c-1b2c-4d3e-8f40-0000000000d0',
                       'flowProductId': fk.flow_product_id('scr_m', 'p_year', None, 'monthly')}, _meta)
    check('predeclare keeps the plan-less entry byte-identical',
          _meta[0] == {'id': 'p_year', 'flowProductId': fk.flow_product_id('scr_m', 'p_year')}, _meta)
    check('the billing price, period and monthly-plan fields are product variables',
          {'prod_billing_price', 'prod_billing_period', 'is_monthly_plan'} <= set(fk.PRODUCT_VAR_NAMES))

    # --- show/hide: the payload is a LIST under `elements` (ActionShowElement/HideElement in
    # the published schema), and a single `element` id passes validate while the schema
    # refuses it, so the helper cannot emit the singular form at all.
    print('\nshow and hide:')
    _sheet = fk.stack([fk.text(fk.rich('Plans'))], visibility=fk.hidden(), node_id='el_sheet')
    check('show_elements emits the schema shape',
          fk.show_elements(['el_sheet']) == {'id': 'act_show', 'type': 'showElement',
                                             'payload': {'elements': ['el_sheet']}})
    check('hide_elements emits the schema shape, several targets in order',
          fk.hide_elements(['el_a', 'el_b'], action_id='act_x')
          == {'id': 'act_x', 'type': 'hideElement', 'payload': {'elements': ['el_a', 'el_b']}})
    check('a node built here is taken for its id', fk.show_elements([_sheet])['payload']
          == {'elements': ['el_sheet']})
    check('a bare string is refused, naming the list form',
          "show_elements(['el_sheet'])" in _message(lambda: fk.show_elements('el_sheet'),
                                                    TypeError))
    check('a bare node is refused too', raises(lambda: fk.hide_elements(_sheet), TypeError))
    check('an empty list is refused', raises(lambda: fk.show_elements([])))
    _cta = fk.stack([fk.text(fk.rich('Open'))], actions=[fk.show_elements([_sheet])])
    _sh_cfg = fk.config(screens=[fk.screen('scr_sh', [_cta, _sheet], caption='scr_sh')],
                        typography=[('body', 'Body', 16, 'regular')])
    _acts = [a for e in _sh_cfg['screens'][0]['elements']['map'].values()
             for i in e.get('interactions') or [] for a in i['actions']]
    check('the payload reaches the document as built', _acts and _acts[0]['payload']
          == {'elements': ['el_sheet']}, _acts)
    check('config() refuses a target the document does not contain, naming it',
          "'el_gone'" in _message(lambda: fk.config(screens=[fk.screen('scr_sh2', [
              fk.stack([], actions=[fk.hide_elements(['el_gone'])])], caption='scr_sh2')])))
    check('...and a dangling select_product target, nested in a conditional',
          "'el_none'" in _message(lambda: fk.config(screens=[fk.screen('scr_sh3', [
              fk.stack([], actions=[fk.conditional_action(
                  [(fk.eq(fk.lit(1), 1), [fk.select_product('el_none')])])])], caption='scr_sh3')])))

    # --- visibility: text takes the argument stack takes, same name, same three shapes
    print('\nvisibility:')
    for name, build in (('text', lambda v: fk.text(fk.rich('x'), visibility=v)),
                        ('stack', lambda v: fk.stack([], visibility=v)),
                        ('icon', lambda v: fk.icon('X', visibility=v)),
                        ('image', lambda v: fk.image(fk.PLACEHOLDER, fixed_h=10, visibility=v)),
                        ('video', lambda v: fk.video(fixed_h=10, visibility=v)),
                        ('spinner', lambda v: fk.spinner('spinner1', visibility=v)),
                        ('text_input', lambda v: fk.text_input('t', visibility=v))):
        check(f'{name}() takes visibility=hidden()',
              build(fk.hidden())['props']['visibility'] == {'type': 'hidden'})
        check(f'{name}() takes visibility=when(...)',
              build(fk.when(fk.not_empty(fk.ref('e.value'))))['props']['visibility']['type']
              == 'conditional')
        check(f'{name}() refuses a bare condition, naming when()',
              'when(' in _message(lambda: build(fk.not_empty(fk.ref('e.value'))), TypeError))
    check('text() omits visibility when not given (the builder default)',
          'visibility' not in fk.text(fk.rich('x'))['props'])
    check('a hidden text reaches config() and the schema shape',
          fk.config(screens=[fk.screen('scr_v', [fk.text(fk.rich('x'), visibility=fk.hidden())], caption='scr_v')],
                    typography=[('body', 'Body', 16, 'regular')])['screens'][0]['elements']
          ['map'] is not None)

    # --- left AND right: the width is auto, and fill is refused (the render drew a fill-width
    # anchored text past the right edge; auto fixed it, and the builder's docked CTAs carry it)
    print('\nhorizontal anchors:')
    _lr = fk.absolute(top=8, left=16, right=16)
    for name, build in (('stack', lambda **k: fk.stack([], **k)),
                        ('text', lambda **k: fk.text(fk.rich('x'), **k)),
                        ('image', lambda **k: fk.image(fk.PLACEHOLDER, fixed_h=10, **k)),
                        ('video', lambda **k: fk.video(fixed_h=10, **k)),
                        ('text_input', lambda **k: fk.text_input('t', **k)),
                        ('timer', lambda **k: fk.timer(**k))):
        check(f'{name}(): anchored left and right, the width defaults to auto',
              build(position=_lr)['props']['width'] == {'type': 'auto'})
        check(f"{name}(): width='fill' with both anchors is refused, naming width='auto'",
              "width='auto'" in _message(lambda: build(position=_lr, width='fill')))
    check('a docked CTA with left and right gets width auto',
          fk.stack([], position=fk.docked(bottom=18, left=16, right=16))['props']['width']
          == {'type': 'auto'})
    check('one anchor keeps the fill default',
          fk.text(fk.rich('x'), position=fk.absolute(top=0, left=16))['props']['width']
          == {'type': 'fill'})
    check('an in-flow element keeps the fill default',
          fk.stack([])['props']['width'] == {'type': 'fill'})
    check('a timer keeps its hug default in flow', fk.timer()['props']['width'] == {'type': 'hug'})
    check("a fixed width with both anchors is refused, naming width='auto' (the right anchor pins nothing)",
          "width='auto'" in _message(lambda: fk.stack([], fixed_w=120, position=_lr)))

    # --- inputs: the preset defaults to body, so config() refuses a theme that lacks it
    print('\ninput presets:')
    _in_scr = lambda: [fk.screen('scr_in', [fk.text_input('name', fill_=fk.fill('field'))], caption='scr_in')]
    _msg_in = _message(lambda: fk.config(screens=_in_scr(),
                                         colors=[('field', 'Field', '#FFFFFF', '#FFFFFF')],
                                         typography=[('h1', 'H1', 28, 'bold')]))
    check('an input whose default preset the theme lacks is refused, naming the input and body',
          "'body'" in _msg_in and 'text-input' in _msg_in and 'typography=' in _msg_in, _msg_in)
    check('declaring body clears it',
          bool(fk.config(screens=_in_scr(), colors=[('field', 'Field', '#FFFFFF', '#FFFFFF')],
                         typography=[('body', 'Body', 16, 'regular')])['screens']))
    check('an input given a declared preset passes',
          bool(fk.config(screens=[fk.screen('scr_in', [fk.text_input('name', preset='h1')], caption='scr_in')],
                         typography=[('h1', 'H1', 28, 'bold')])['screens']))
    check('an empty preset is refused at the helper', raises(lambda: fk.text_input('n', preset='')))

    # --- meta_screens: several predeclare() results, merged
    print('\npredeclare across screens:')
    _a, _b = fk.predeclare('scr_a', ['p1']), fk.predeclare('scr_b', ['p2', ('p2', '7d1a0e5c-1b2c-4d3e-8f40-000000000001')])
    check('config(meta_screens=[...]) merges one predeclare() per screen',
          fk.config(screens=[], meta_screens=[_a, _b])['_meta']['screens'] == {**_a, **_b})
    check('a single predeclare() still works', fk.config(screens=[], meta_screens=_a)
          ['_meta']['screens'] == _a)
    check('the same screen declared two ways is refused',
          'twice' in _message(lambda: fk.config(screens=[], meta_screens=[
              _a, fk.predeclare('scr_a', ['p9'])])))
    check('the same declaration twice is harmless',
          fk.config(screens=[], meta_screens=[_a, _a])['_meta']['screens'] == _a)
    check('a non-dict item is refused', raises(lambda: fk.config(screens=[],
                                                                  meta_screens=[_a, 'scr_b']),
                                                TypeError))

    # --- ids_after(): a screen built for a FETCHED config cannot reuse its ids
    print('\nids after a fetched config:')
    _live = json.load(open(os.path.join(HERE, 'fixtures', 'onboarding-quiz-paywall.json')))
    _live = _live.get('config', _live)
    _taken = set()
    for _s in _live['screens']:
        _taken |= set(_s['elements']['map'])
    _old_ids = fk._ids
    try:
        fk._ids = fk.Ids()
        _clash = fk.screen('scr_patch', [fk.stack([fk.text(fk.rich('x'))]) for _ in range(40)], caption='scr_patch')
        _flowkit_style = {'screens': [{'id': 's', 'elements': {'map': {
            k: {} for k in _clash['elements']['map']}, 'hierarchy': {'id': 'root'}}}]}
        installed = fk.ids_after(_flowkit_style)
        check('ids_after() installs the counter every helper mints through',
              installed is fk._ids)
        _fresh = fk.screen('scr_patch', [fk.stack([fk.text(fk.rich('x'))]) for _ in range(40)], caption='scr_patch')
        check('a rebuilt screen shares no id with the config it is patched into',
              not set(_fresh['elements']['map']) & set(_clash['elements']['map']))
        check('the counter starts past the highest number in the config',
              min(int(k[3:6]) for k in _fresh['elements']['map']) == 81,
              sorted(_fresh['elements']['map'])[:2])
        fk.ids_after(_live)
        _real = fk.screen('scr_patch', [fk.stack([]) for _ in range(5)], caption='scr_patch')
        check('a builder export (random ids) is avoided too',
              not set(_real['elements']['map']) & _taken)
        fk.ids_after({'config': _live, 'status': 'draft'})
        check('the envelope form is accepted', fk.eid().startswith('el_'))
        _path = os.path.join(tempfile.mkdtemp(), 'live.json')
        json.dump(_flowkit_style, open(_path, 'w'))
        fk.ids_after(_path)
        check('a path is accepted', fk.eid() not in _flowkit_style['screens'][0]['elements']['map'])
        _skip = fk.Ids(start=0, taken={'el_001S'})
        check('an id the config holds is skipped even below the start', _skip('S') == 'el_002S')
        check('a document with no screens is refused', raises(lambda: fk.ids_after({'a': 1})))
    finally:
        fk._ids = _old_ids

    # --- a hero that runs under the status bar: ignoreSafeArea on the first in-flow element ---
    check('relative(bleed=True) sets ignoreSafeArea',
          fk.relative(bleed=True) == {'type': 'relative', 'ignoreSafeArea': True})
    check('relative() leaves it out', 'ignoreSafeArea' not in fk.relative())
    _x = lambda: fk.stack([], position=fk.absolute(top=12, right=16))
    _hero = lambda: fk.stack([], height='fill', position=fk.relative(bleed=True))
    check('the first in-flow element may bleed, behind an absolute X listed first',
          not raises(lambda: fk.screen('scr_b', [_x(), _hero(), fk.stack([])], caption='scr_b', safe_area=True)))
    check('a later in-flow element may not',
          raises(lambda: fk.screen('scr_b', [fk.stack([]), _hero()], caption='scr_b', safe_area=True)))
    check('a nested element may not',
          raises(lambda: fk.screen('scr_b', [fk.stack([_hero()])], caption='scr_b', safe_area=True)))

    # --- text that fits its box: autoShrink inside a line limit ---
    _fit = fk.text('Plan', max_lines=1, auto_shrink=True)['props']
    check('text(max_lines=1, auto_shrink=True) writes both',
          _fit.get('maxLines') == 1 and _fit.get('autoShrink') is True, str(_fit))
    _plain_t = fk.text('Plan')['props']
    check('text() leaves both out', 'maxLines' not in _plain_t and 'autoShrink' not in _plain_t)
    check('auto_shrink without max_lines is refused, saying why',
          'needs max_lines' in _message(lambda: fk.text('Plan', auto_shrink=True)))
    check('max_lines=0 is refused', raises(lambda: fk.text('Plan', max_lines=0)))
    check('max_lines=True is refused', raises(lambda: fk.text('Plan', max_lines=True)))

    # --- text content: a bare {locale: text} map is not a localizable ---
    _bare = _message(lambda: fk.text({'en': 'OK', 'de': 'OK'}))
    check('text() refuses a bare per-locale map, naming rich() and the fallback',
          'rich(' in _bare and 'falls back' in _bare, _bare)
    check('text() takes rich(), localized(), a string and a catalog ref',
          not raises(lambda: fk.text(fk.rich('OK')))
          and not raises(lambda: fk.text(fk.localized('OK')))
          and not raises(lambda: fk.text('OK'))
          and not raises(lambda: fk.text({'_lid': 'lc_title'})))

    # --- loader: a ring or a bar, chosen on every call ---
    check('loader() needs a variant', raises(lambda: fk.loader(), TypeError))
    check('loader() refuses a variant the schema lacks',
          'radial' in _message(lambda: fk.loader('circle')))
    _ring = fk.loader('radial', show_percentage=True, percentage_preset='body',
                      on_finished=[fk.navigate('scr_b')])
    _rp = _ring['props']
    check('loader("radial") is a square ring with a thickness',
          _rp['variant'] == 'radial' and _rp['width'] == _rp['height']
          and _rp['width']['type'] == 'fixed' and 'thickness' in _rp, str(_rp))
    check('on_finished becomes a progress-finished interaction',
          [i['trigger'] for i in _ring['interactions']] == ['progress-finished'])
    _bar = fk.loader('linear')['props']
    check('loader("linear") is a full-width bar with no thickness',
          _bar['width'] == {'type': 'fill'} and 'thickness' not in _bar, str(_bar))
    check('a percentage style without show_percentage is refused',
          raises(lambda: fk.loader('radial', percentage_preset='body')))

    def _with_start(target):
        first = fk.loader('linear', on_finished=[fk.start_loader([target])])
        return fk.config(screens=[fk.screen('scr_a', [fk.stack([first, target])], caption='scr_a')],
                         typography=[('body', 'Body', 16, 'regular')])
    check('start_loader() on a waiting loader of the same screen builds',
          not raises(lambda: _with_start(fk.loader('linear', autostart=False))))
    check('start_loader() on something that is not a loader is refused',
          'same screen' in _message(lambda: _with_start(fk.text('Hi'))))

    # stack(adaptive=True) -- the builder's "Adaptive direction" checkbox. It writes one shape:
    # the other direction at available_width >= 600, no `max`, no `gap`, on a gap stack, and
    # never in a state (the publish ignores it there).
    def _two():
        return [fk.text(fk.rich('A')), fk.text(fk.rich('B'))]
    _ad = fk.stack(_two(), gap=12, adaptive=True)
    check('stack(adaptive=True) writes the builder rule: horizontal at available_width >= 600',
          _ad['props']['layout']['adaptive'] == {
              'condition': [{'metric': 'available_width', 'min': 600}],
              'direction': 'horizontal'}, _ad['props']['layout'])
    check('a horizontal adaptive stack turns vertical',
          fk.stack(_two(), direction='horizontal', adaptive=True)['props']['layout']['adaptive']
          ['direction'] == 'vertical')
    check('the adaptive stack keeps the gap form and its gap',
          _ad['props']['layout']['distribution'] == {'gap': 12, 'type': 'gap'})
    check('a plain stack carries no adaptive', 'adaptive' not in fk.stack(_two())['props']['layout'])
    check('adaptive with one child is refused',
          'two or more' in _message(lambda: fk.stack([fk.text(fk.rich('A'))], adaptive=True)))
    check('adaptive with a spread distribution is refused',
          'only a gap stack' in _message(lambda: fk.stack(_two(), distribution='space-between',
                                                          adaptive=True)))
    check('adaptive on a free container is refused',
          'free container' in _message(lambda: fk.stack(_two(), direction='free', adaptive=True)))
    _ad_sel = fk.stack(_two(), gap=12, adaptive=True)
    _ad_lay = {k: v for k, v in _ad_sel['props']['layout'].items() if k != 'adaptive'}
    _ad_lay['distribution'] = {'gap': 20, 'type': 'gap'}
    check('a state layout without adaptive is not a dropped key (read from the base only)',
          not raises(lambda: fk.on_selected(_ad_sel, layout=_ad_lay)))
    check('a state layout that drops another key is still refused (trap 17)',
          'layout.distribution' in _message(lambda: fk.on_selected(
              fk.stack(_two(), gap=12, adaptive=True),
              layout={'alignH': 'start', 'alignV': 'start', 'direction': 'vertical'})))
    check('adaptive in a state is refused',
          'base' in _message(lambda: fk.on_selected(
              fk.stack(_two(), gap=12, adaptive=True),
              layout={**_ad_lay, 'adaptive': fk.adaptive_rule('vertical')})))

    def _ad_cfg(node):
        return fk.config(screens=[fk.screen('scr_ad', [node], caption='scr_ad')],
                         typography=[('body', 'Body', 16, 'regular')])
    check('config() builds an adaptive stack', not raises(lambda: _ad_cfg(
        fk.stack(_two(), gap=12, adaptive=True))))
    _raw = fk.stack(_two(), gap=12, props_by_state={'selected': {'layout': {
        'alignH': 'start', 'alignV': 'start', 'direction': 'vertical',
        'distribution': {'gap': 12, 'type': 'gap'}, 'adaptive': fk.adaptive_rule('vertical')}}})
    check('config() refuses adaptive written into a state by hand',
          'adaptive_in_state_ignored' in _message(lambda: _ad_cfg(_raw)))
    _same = fk.stack(_two(), gap=12)
    _same['props']['layout']['adaptive'] = {
        'condition': [{'metric': 'available_width', 'min': 600}], 'direction': 'vertical'}
    check('config() refuses adaptive turning into its own direction',
          'other direction' in _message(lambda: _ad_cfg(_same)))
    _spread = fk.stack(_two(), distribution='space-between')
    _spread['props']['layout']['adaptive'] = fk.adaptive_rule('vertical')
    check('config() refuses adaptive on a spread stack',
          'gap distribution' in _message(lambda: _ad_cfg(_spread)))
    skip, found = schema_findings(_ad_cfg(fk.stack(_two(), gap=12, adaptive=True)))
    if skip:
        print(f'  SKIP  adaptive schema check ({skip})')
    else:
        check('an adaptive stack has no schema findings', not found, json.dumps(found)[:1500])

    # stack(max_w=N) -- a capped column: `width: {type: fill, max: N}`, the full width on a phone
    # and N on a wider screen. Android reaches N only through a fill-width child, and only a
    # centring parent puts it in the middle, so both are refused when missing.
    def _body():
        return [fk.text(fk.rich('Title'), preset='body'), fk.text(fk.rich('Body'), preset='body')]
    _col = fk.stack(_body(), gap=12, max_w=560)
    check('stack(max_w=) writes a fill width with that max',
          _col['props']['width'] == {'type': 'fill', 'max': 560})
    check('a plain stack keeps a plain fill width',
          fk.stack(_body())['props']['width'] == {'type': 'fill'})
    check('max_w with no fill-width child is refused, naming Android',
          'Android' in _message(lambda: fk.stack(
              [fk.text(fk.rich('Go'), width='hug')], max_w=560)))
    check('max_w whose only fill child is capped too is refused',
          'fills the width' in _message(lambda: fk.stack(
              [fk.stack([fk.text(fk.rich('x'))], max_w=400)], max_w=560)))
    check('max_w with a fixed_w is refused',
          'fixed_w' in _message(lambda: fk.stack(_body(), max_w=560, fixed_w=300)))
    check('max_w with a hug width is refused',
          raises(lambda: fk.stack(_body(), max_w=560, width='hug')))
    check('max_w of 0 or a bool is refused',
          raises(lambda: fk.stack(_body(), max_w=0)) and raises(lambda: fk.stack(_body(), max_w=True)))
    check('max_w on an absolute element is refused',
          raises(lambda: fk.stack(_body(), max_w=560, position=fk.absolute(top=0))))
    check('a capped column on a start-aligned screen is refused, naming the fix',
          "align_h='center'" in _message(lambda: fk.screen(
              'scr_a', [fk.stack(_body(), max_w=560)], caption='scr_a')))
    check('a capped column on a centred screen builds',
          not raises(lambda: fk.screen('scr_a', [fk.stack(_body(), max_w=560)], align_h='center', caption='scr_a')))
    check('a capped column inside a start-aligned stack is refused, naming that stack',
          'inside el_' in _message(lambda: fk.screen('scr_a', [
              fk.stack([fk.stack(_body(), max_w=560)])], align_h='center', caption='scr_a')))
    check('a capped column inside a centring stack builds',
          not raises(lambda: fk.screen('scr_a', [
              fk.stack([fk.stack(_body(), max_w=560)], align_h='center')], caption='scr_a')))
    check('a capped button whose label fills it builds in a footer',
          not raises(lambda: fk.screen('scr_a', [fk.footer(
              [fk.stack([fk.text(fk.rich('Go'), align='center')], fixed_h=52, max_w=560,
                        align_v='center')], fill_=fk.fill('bg'))], caption='scr_a')))
    _raw = fk.stack(_body())
    _raw['props']['width'] = {'type': 'fill', 'max': 560}
    _raw['_children'] = [fk.text(fk.rich('Go'), width='hug')]
    check('screen() refuses a capped column written by hand with no fill child',
          'Android' in _message(lambda: fk.screen('scr_a', [_raw], align_h='center', caption='scr_a')))
    _cap_cfg = fk.config(screens=[fk.screen('scr_a', [fk.stack(_body(), max_w=560)],
                                            align_h='center', caption='scr_a')],
                         colors=[('bg', 'Background', '#FFFFFF', '#000000')],
                         typography=[('body', 'Body', 16, 'regular')])
    skip, found = schema_findings(_cap_cfg)
    if skip:
        print(f'  SKIP  capped column schema check ({skip})')
    else:
        check('a capped column has no schema findings', not found, json.dumps(found)[:1500])

    print()
    if FAILURES:
        print(f'{len(FAILURES)} failure(s): ' + ', '.join(FAILURES))
        return 1
    print('all checks passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
