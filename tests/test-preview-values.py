#!/usr/bin/env python3
"""Calibrate preview_values.py through flowkit.set_preview_values and verify-config.py."""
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

FAILS = []
P = 'p1'
OK_MODES = {f'{P}.is_free_trial': True, f'{P}.is_pay_up_front': False, f'{P}.is_pay_as_you_go': False}


def check(name, passed, detail=''):
    print(f'{"ok  " if passed else "FAIL"}  {name}' + (f': {detail}' if not passed else ''))
    if not passed:
        FAILS.append(name)


def raises(name, fn, needle):
    try:
        fn()
    except ValueError as exc:
        check(name, needle in str(exc), f'expected {needle!r}; got {exc}')
    else:
        check(name, False, f'expected {needle!r}; accepted')


def verify(doc):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'config.json'
        path.write_text(json.dumps(doc), encoding='utf-8')
        r = subprocess.run([sys.executable, '-B', str(VERIFY), str(path)], capture_output=True, text=True,
                           timeout=60)
        return r.stdout + r.stderr


def pv_lines(out):
    return [line for line in out.splitlines() if 'previewValues' in line]


# --- flowkit.set_preview_values ------------------------------------------------------------
doc = {'screens': [], 'previewValues': {'name.value': 'Ann'}}
fk.set_preview_values(doc, {f'{P}.prod_price': '$9.99', **OK_MODES})
check('set_preview_values merges into the own map',
      doc['previewValues'] == {'name.value': 'Ann', f'{P}.prod_price': '$9.99', **OK_MODES})
fk.set_preview_values(doc, {'name.value': None})
check('set_preview_values: None removes a key', 'name.value' not in doc['previewValues'])
env = {'config': {'screens': []}, 'id': 'x'}
fk.set_preview_values(env, {'sdk.version': '4.2'})
check('set_preview_values writes inside an envelope', env['config'].get('previewValues') == {'sdk.version': '4.2'})
gone = {'screens': [], 'previewValues': {'sdk.version': '4.2'}}
fk.set_preview_values(gone, {'sdk.version': None})
check('set_preview_values drops an emptied map', 'previewValues' not in gone)
raises('set_preview_values refuses two payment modes',
       lambda: fk.set_preview_values({'screens': []}, {**OK_MODES, f'{P}.is_pay_up_front': True}),
       'is_free_trial and is_pay_up_front true')
raises('set_preview_values asks for all three flags',
       lambda: fk.set_preview_values({'screens': []}, {f'{P}.is_free_trial': True}), 'write all three')
raises('set_preview_values refuses a non-scalar value',
       lambda: fk.set_preview_values({'screens': []}, {f'{P}.prod_price': {'amount': 9.99}}), 'a string, a number')
raises('set_preview_values refuses the device region',
       lambda: fk.set_preview_values({'screens': []}, {'system.region': 'DE'}), 'Preview settings')
untouched = {'screens': [], 'previewValues': {'name.value': 'Ann'}}
try:
    fk.set_preview_values(untouched, {'system.language': 'de'})
except ValueError:
    pass
check('a refused write leaves the map as it was', untouched['previewValues'] == {'name.value': 'Ann'})

# --- verify-config.py -----------------------------------------------------------------------
silent = [f.name for f in FIXTURES if pv_lines(verify(json.loads(f.read_text(encoding='utf-8'))))]
check(f'verify-config.py is silent on previewValues in all {len(FIXTURES)} real exports', not silent, silent)
base = json.loads(FIXTURES[0].read_text(encoding='utf-8'))
target = base['config'] if isinstance(base.get('config'), dict) else base


def with_map(values):
    copy = json.loads(json.dumps(base))
    (copy['config'] if isinstance(copy.get('config'), dict) else copy)['previewValues'] = values
    return copy


check('a builder-shaped map (one flag, the others absent) is silent',
      not pv_lines(verify(with_map({f'{P}.is_free_trial': True, f'{P}.prod_price': '$9.99'}))))
lines = pv_lines(verify(with_map({**OK_MODES, f'{P}.is_pay_as_you_go': True})))
check('two payment modes warn, naming the canvas', any('is_free_trial and is_pay_as_you_go' in x
                                                      and 'canvas' in x for x in lines), lines)
lines = pv_lines(verify(with_map({'system.region': 'DE'})))
check('a saved device region warns', any('system.region' in x for x in lines), lines)
lines = pv_lines(verify(with_map({f'{P}.prod_price': ['$9.99']})))
check('a non-scalar saved value warns', any(f'{P}.prod_price' in x for x in lines), lines)

print(f'\n{len(FAILS)} failed' if FAILS else '\nall checks passed')
sys.exit(1 if FAILS else 0)
