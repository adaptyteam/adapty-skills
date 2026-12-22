#!/usr/bin/env python3
"""Calibrate the Number Picker (`wheel-range-picker`): wheel_range.py, flowkit.number_picker,
the verifier and the localization catalog.

    wheel_range  -- the cases of the Flow Builder's own range-rule tests
    flowkit      -- emits a valid wheel, raises on a range the device would move
    verifier     -- warns `wheel_range_adjusted` on an injected off-grid range, names a wheel
                    without customId, accepts `<customId>.value` from a wheel; silent on every
                    real export in tests/fixtures*
    localization -- the wheel's `unit` is catalogued and resolved like a placeholder

Usage: python3 tests/test-wheel-picker.py    # 0 all pass, 1 a case regressed
"""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
REFS = ROOT / 'plugin' / 'skills' / 'flow-generator' / 'references'
VERIFY = REFS / 'verify-config.py'
FIXTURES = sorted(ROOT.glob('tests/fixtures*/*.json'))
sys.dont_write_bytecode = True
sys.path.insert(0, str(REFS))
import flowkit as fk
import localization
import wheel_range

COLORS = [('bg', 'Background', '#FFFFFF', '#101014'), ('ink', 'Ink', '#111114', '#F5F5F7')]
TYPO = [('body', 'Body', 16, 'regular')]
FAILS = []


def check(name, passed, detail=''):
    print(f'{"ok  " if passed else "FAIL"}  {name}' + (f': {detail}' if not passed else ''))
    if not passed:
        FAILS.append(name)


def verify(cfg):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'config.json'
        path.write_text(json.dumps(cfg), encoding='utf-8')
        return subprocess.run([sys.executable, '-B', str(VERIFY), str(path)],
                              capture_output=True, text=True, timeout=60)


def raises(name, fn, needle, exc=ValueError):
    try:
        fn()
    except exc as e:
        check(name, needle in str(e), f'expected {needle!r}; got {e}')
    else:
        check(name, False, f'expected {needle!r}; nothing was raised')


def wheel(**kw):
    args = dict(min=30, max=200, step=1, default=70, unit='kg', color_id='ink')
    args.update(kw)
    return fk.number_picker('weight', **args)


def config(*nodes):
    gate = fk.text(fk.rich('Heavy'), color_id='ink',
                   visibility=fk.when(fk.eq(fk.ref('weight.value'), fk.lit(100))))
    screen = fk.screen('scr_weight', [*nodes, gate], caption='scr_weight', fill_=fk.fill('bg'))
    return fk.config(screens=[screen], colors=COLORS, typography=TYPO)


def wheels(cfg):
    return [e for s in cfg['screens'] for e in s['elements']['map'].values()
            if e['type'] == 'wheel-range-picker']


# ---- wheel_range: the Flow Builder's own range-rule cases
CASES = [
    ({'min': 30, 'max': 200, 'step': 1, 'defaultValue': 70}, None, []),
    ({'min': 35.5, 'max': 48.5, 'step': 1, 'defaultValue': 40.5},
     {'min': 36, 'max': 48, 'step': 1, 'defaultValue': 41},
     [('min', 35.5, 36, 'whole-step'), ('max', 48.5, 48, 'last-row'),
      ('defaultValue', 40.5, 41, 'nearest-row')]),
    ({'min': 0, 'max': 2.1, 'step': 0.1, 'defaultValue': 0.3}, None,
     [('step', 0.1, 0.25, 'grid'), ('max', 2.1, 2, 'grid'), ('defaultValue', 0.3, 0.25, 'nearest-row')]),
    ({'min': 10, 'max': 5, 'step': 1, 'defaultValue': 10}, None, [('max', 5, 11, 'two-rows')]),
    ({'min': 1000, 'max': 5000, 'step': 1, 'defaultValue': 1000}, None,
     [('max', 5000, 1999, 'max-rows')]),
    ({'min': 0, 'max': 10, 'step': 3, 'defaultValue': 0}, None, [('max', 10, 9, 'last-row')]),
    ({'min': 0, 'max': 10, 'step': -1, 'defaultValue': 0}, None, [('step', -1, 1, 'step-not-positive')]),
    ({'min': 1000, 'max': 1200, 'step': 1}, {'min': 1000, 'max': 1200, 'step': 1, 'defaultValue': 1000}, []),
    ({'min': -2.5, 'max': 2.5, 'step': 1, 'defaultValue': 0}, {'min': -2, 'max': 2, 'step': 1, 'defaultValue': 0}, None),
    ({'min': 35.5, 'max': 48.5, 'step': 0.5, 'defaultValue': 40.5}, None, []),
    ({'min': 0, 'max': 100, 'step': 5, 'defaultValue': 73}, {'min': 0, 'max': 100, 'step': 5, 'defaultValue': 75}, None),
    ({'min': float('nan'), 'max': '5', 'step': 0, 'defaultValue': None},
     {'min': 0, 'max': 100, 'step': 1, 'defaultValue': 50}, None),
]
for props, want_range, want_changes in CASES:
    shown, moved = wheel_range.explain(props)
    check(f'explain {props}', (want_range is None or shown == want_range)
          and (want_changes is None or moved == want_changes), f'{shown} {moved}')
check('explain caps the rows', wheel_range.explain(
    {'min': 0, 'max': 100000, 'step': 1, 'defaultValue': 50000})[0]['max'] == 999)
check('describe uses the Builder words',
      wheel_range.describe(('min', 35.5, 36, 'whole-step'))
      == 'Min 35.5 → 36 (with a whole Step every row is a whole number)')

# ---- flowkit
cfg = config(wheel())
(w,) = wheels(cfg)
p = w['props']
check('flowkit writes the range, customId and colour',
      (p['customId'], p['min'], p['max'], p['step'], p['defaultValue'], p['color'])
      == ('weight', 30, 200, 1, 70, fk.color('ink')), json.dumps(p))
check('flowkit catalogues the unit', localization.is_ref(p.get('unit')), json.dumps(p.get('unit')))
check('flowkit default font is the Builder one', p['font'] == {'size': 22, 'weight': 'semibold'})
check('flowkit hugs the 200 pt wheel by default', p['height'] == fk.size('hug'))
raises('flowkit refuses an off-grid step', lambda: wheel(step=0.1, min=0, max=2, default=0.3),
       'Step 0.1 → 0.25')
raises('flowkit refuses a decimal min under a whole step', lambda: wheel(min=35.5),
       'Min 35.5 → 36')
raises('flowkit refuses a default between rows', lambda: wheel(step=5, default=72),
       'Default 72 → 70')
raises('flowkit refuses a missing customId', lambda: fk.number_picker(
    '', min=0, max=10, step=1, default=5, color_id='ink'), 'missing_input_custom_id')
raises('flowkit refuses actions on a wheel', lambda: wheel(actions=[fk.navigate_next()]),
       'takes no actions', TypeError)
raises('flowkit refuses rich text as the unit', lambda: wheel(unit=fk.rich('kg')),
       'plain string', TypeError)
raises('flowkit refuses an undeclared preset', lambda: config(wheel(preset='display')),
       'display')

# ---- flowkit: the stepper display
check('flowkit writes no display for a wheel', 'display' not in p, json.dumps(p))
sp = wheel(display='stepper', min=0, max=14, default=3, unit=None,
           button_size=40, button_color_id='ink', icon_color_id='bg')['props']
check('flowkit writes the stepper props',
      (sp['display'], sp['buttonSize'], sp['buttonColor'], sp['iconColor'])
      == ('stepper', 40, fk.color('ink'), fk.color('bg')), json.dumps(sp))
bare = wheel(display='stepper')['props']
check('flowkit leaves the stepper defaults unwritten',
      not {'buttonSize', 'buttonColor', 'iconColor'} & set(bare), json.dumps(bare))
raises('flowkit refuses an unknown display', lambda: wheel(display='slider'), "'wheel' or 'stepper'")
raises('flowkit refuses stepper props on a wheel', lambda: wheel(button_color_id='ink'),
       "only display='stepper'")
raises('flowkit refuses a button size of 0', lambda: wheel(display='stepper', button_size=0),
       'above 0')
raises('flowkit refuses an off-grid stepper range', lambda: wheel(display='stepper', step=0.1,
       min=0, max=2, default=0.3), 'Step 0.1 → 0.25')

# ---- verifier
result = verify(cfg)
check('verifier is clean on a flowkit wheel',
      'wheel_range_adjusted' not in result.stdout and 'resolves to nothing' not in result.stdout
      and 'no producer' not in result.stdout,
      result.stdout + result.stderr)

bad = copy.deepcopy(cfg)
wheels(bad)[0]['props'].update({'min': 35.5, 'step': 1})
out = verify(bad).stdout
check('verifier warns wheel_range_adjusted with the numbers to write',
      'wheel_range_adjusted' in out and 'Min 35.5 → 36' in out and 'min 36' in out, out)

stepper_cfg = config(wheel(display='stepper', button_color_id='ink', icon_color_id='bg'))
result = verify(stepper_cfg)
check('verifier is clean on a flowkit stepper', result.returncode == 0
      and 'buttonColor' not in result.stdout and 'iconColor' not in result.stdout,
      result.stdout + result.stderr)
gradient_button = copy.deepcopy(stepper_cfg)
wheels(gradient_button)[0]['props']['buttonColor'] = {
    'type': 'gradient', 'angle': 0, 'stops': [{'color': fk.color('ink'), 'position': 0},
                                              {'color': fk.color('bg'), 'position': 1}]}
out = verify(gradient_button).stdout
check('verifier refuses a gradient stepper button', 'buttonColor' in out and 'gradient' in out, out)

nameless = copy.deepcopy(cfg)
wheels(nameless)[0]['props'].pop('customId')
out = verify(nameless).stdout
check('verifier names a wheel without customId', 'wheel-range-picker` and the input has no customId' in out, out)

# Silent on every real export: none carries a wheel today, so the new warning must not fire at all.
for f in FIXTURES:
    out = verify(json.loads(f.read_text())).stdout
    check(f'silent on {f.parent.name}/{f.name}', 'wheel_range_adjusted' not in out
          and 'wheel-range-picker' not in out, out[-400:])

# ---- localization: the unit resolves and is offered for translation
fields = [f for f in localization.iter_fields(cfg) if 'unit' in json.dumps(f, default=str)]
check('iter_fields lists the unit', bool(fields), str(list(localization.iter_fields(cfg))[:5]))
resolved = localization.resolve(cfg)
(rw,) = wheels(resolved)
check('resolve turns the unit back into its text', 'kg' in json.dumps(rw['props'].get('unit')),
      json.dumps(rw['props'].get('unit')))

print(f'\n{len(FAILS)} failed' if FAILS else '\nall passed')
sys.exit(1 if FAILS else 0)
