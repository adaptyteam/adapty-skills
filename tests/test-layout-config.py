#!/usr/bin/env python3
"""Calibration for `references/layout-config.py`: one layout of a `flows draft get --json` read as one
flow config.

Repo-only. Runs the shipped script as a subprocess -- never imports it, so nothing writes a
`__pycache__` into `references/`.

Why this file exists. The render page and `flows config validate` take one config, and
`--device` only picks the frame: a preview of the Tablet layout that silently draws the default
layout's screens (a wrong pick, or the phone `_meta.screens` with the tablet screens) looks like a
finished tablet design. The draft read gives each shared key, `null` when unset, and leaves
`breakpoint` out of a layout's `config`; the config this script writes keeps neither the nulls nor
the builder's `breakpoints`. An envelope of `flows config get` holds the default layout only, so it
is refused, not drawn. `gates.sh` refuses a whole draft (its structural walk would call it a legacy
document), and a layout cut from a real config passes the structural step as that config does.

Usage: python3 tests/test-layout-config.py     # 0 all pass, 1 a case regressed
"""
import json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'layout-config.py')

PHONE = '11111111-1111-4111-8111-111111111111'
TABLET = '22222222-2222-4222-8222-222222222222'

# The shape of `flows draft get --json`: each shared key present, null when unset; the default layout first.
DRAFT = {
    'flow_version_id': '33333333-3333-4333-8333-333333333333', 'version': 4, 'state': 'draft',
    'updated_at': 1787210847609,
    'shared_config': {
        'locales': ['en'], 'defaultLocale': 'en', 'variables': [], 'theme': {'colors': []},
        'components': None, 'schemaVersion': '9', 'localization': None, 'previewValues': None,
        'breakpoints': [{'id': 'bp_tablet'}],
        '_meta': {'icons': [{'name': 'star'}], 'fonts': [{'family': 'Inter'}], 'screens': {'old': {}}},
    },
    'layouts': [
        {'flow_version_layout_id': PHONE, 'is_default': True, 'updated_at': 1787210847609,
         'breakpoint': {'name': 'Phone', 'platform': 'universal', 'device': 'phone', 'minWidth': None, 'size': None},
         'config': {'screens': [{'id': 'scr_a', 'kind': 'phone'}], '_meta': {'screens': {'scr_a': {'p': 1}}}}},
        {'flow_version_layout_id': TABLET, 'is_default': False, 'updated_at': 1787210847000,
         'breakpoint': {'name': 'Tablet', 'platform': 'universal', 'device': 'tablet', 'minWidth': None, 'size': None},
         'config': {'screens': [{'id': 'scr_a', 'kind': 'tablet'}], '_meta': {'screens': {'scr_a': {'t': 1}}}}},
    ],
    'remote_configs': [],
}

fails = []


def check(name, cond, msg=''):
    if cond:
        print(f'  ok    {name}')
    else:
        fails.append(f'{name}: {msg}')
        print(f'  FAIL  {name}')


def run(doc, *args):
    """Run the tool on `doc`. Returns (exit code, written config or None, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'draft.json')
        json.dump(doc, open(src, 'w'))
        r = subprocess.run([sys.executable, '-I', TOOL, src, *args], capture_output=True, text=True)
        if 'Traceback' in r.stderr:
            raise AssertionError(f'layout-config.py crashed:\n{r.stderr}')
        written = r.stdout.strip()
        config = json.load(open(written)) if r.returncode == 0 and os.path.isfile(written) else None
    return r.returncode, config, r.stdout, r.stderr


print('layout-config.py')

code, cfg, _, err = run(DRAFT)
check('no LAYOUT: the default layout', code == 0 and cfg and cfg['screens'][0]['kind'] == 'phone', err)

for wanted in ('tablet', TABLET):
    code, cfg, _, err = run(DRAFT, wanted)
    check(f'{wanted!r}: the tablet screens with the tablet screen meta',
          code == 0 and cfg and cfg['screens'][0]['kind'] == 'tablet' and cfg['_meta']['screens'] == {'scr_a': {'t': 1}},
          err or json.dumps(cfg)[:300])

code, cfg, _, err = run(DRAFT, 'Tablet')
check('the shared content comes along: theme, locales, icons and fonts',
      cfg and cfg.get('theme') == {'colors': []} and cfg.get('locales') == ['en']
      and cfg['_meta']['icons'] == [{'name': 'star'}] and cfg['_meta']['fonts'] == [{'family': 'Inter'}],
      json.dumps(cfg)[:300])
check('no null shared key and no builder breakpoints in the config',
      cfg and not [k for k, v in cfg.items() if v is None] and 'breakpoints' not in cfg,
      json.dumps(cfg)[:300])

# "Send screen shown events" is a flow root key: a layout config without it previews and validates a
# flow that sends no adapty_screen_shown.
for flag in (True, False):
    draft = json.loads(json.dumps(DRAFT))
    draft['shared_config']['screenShownAction'] = flag
    code, cfg, _, err = run(draft, 'Tablet')
    check(f'screenShownAction {flag} comes along', cfg and cfg.get('screenShownAction') is flag,
          err or json.dumps(cfg)[:300])

envelope = {'config': {'screens': []}, 'remote_configs': [], 'updated_at': 1, 'layouts_count': 2}
code, cfg, _, err = run(envelope)
check('a config get envelope is refused with the reason', code == 1 and cfg is None and 'shared_config' in err, err)

code, cfg, _, err = run(DRAFT, 'iPad')
check('an unknown layout is refused and the layouts are named',
      code == 1 and cfg is None and PHONE in err and TABLET in err, err)

code, _, out, err = run(DRAFT, '--list')
check('--list names each layout and the default one', code == 0 and 'Tablet' in out and 'default' in out, out + err)

print('gates.sh on a layout')

GATES = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'gates.sh')
FIXTURE = os.path.join(ROOT, 'tests', 'fixtures', 'reviews-carousel.json')


def gate(path, baseline=None):
    env = {k: v for k, v in os.environ.items() if k not in ('ADAPTY', 'BASELINE', 'KEEP')}
    if baseline:
        env['BASELINE'] = baseline
    r = subprocess.run(['bash', GATES, path], capture_output=True, text=True, env=env)
    # The structural step's own lines, file name dropped: the local run skips the publish gate,
    # so the overall verdict is NOT CLEAR for any file and compares nothing.
    section = r.stdout.split('-- 1/3', 1)[-1].split('-- 2/3', 1)[0].splitlines()[1:]
    structure = [line.split(None, 1)[-1] if i == 0 else line for i, line in enumerate(section)]
    return r.returncode, r.stdout, r.stderr, structure


with tempfile.TemporaryDirectory() as tmp:
    # A real config split the way the draft read splits it: one shared part, two layouts with the
    # same screens. Each layout cut from it must pass the structural gate exactly as the config does.
    real = json.load(open(FIXTURE))
    shared = {k: v for k, v in real.items() if k != 'screens'}
    shared['_meta'] = {k: v for k, v in (real.get('_meta') or {}).items() if k != 'screens'}
    layout_meta = {'screens': (real.get('_meta') or {}).get('screens', {})}
    draft = {'updated_at': 1, 'shared_config': shared, 'remote_configs': [], 'layouts': [
        {'flow_version_layout_id': PHONE, 'is_default': True, 'breakpoint': {'name': 'Phone'},
         'config': {'screens': real['screens'], '_meta': layout_meta}},
        {'flow_version_layout_id': TABLET, 'is_default': False, 'breakpoint': {'name': 'Tablet'},
         'config': {'screens': real['screens'], '_meta': layout_meta}}]}
    src = os.path.join(tmp, 'flow.draft.json')
    json.dump(draft, open(src, 'w'))

    code, out, err, _ = gate(src)
    check('gates.sh refuses a whole flow draft and names layout-config.py',
          code == 2 and 'layout-config.py' in err and 'verify-config' not in out, out + err)

    code, out, err, _ = gate(FIXTURE, baseline=src)
    check('gates.sh refuses a whole flow draft as BASELINE too', code == 2 and 'layout-config.py' in err, out + err)

    r = subprocess.run([sys.executable, '-I', TOOL, src, 'Tablet'], capture_output=True, text=True)
    cut = r.stdout.strip()
    check('the cut is named after the draft and the layout',
          os.path.basename(cut) == 'flow.draft.tablet.config.json', cut + r.stderr)
    want = gate(FIXTURE)
    got = gate(cut)
    check('a cut layout passes the structural step as the config it came from does',
          want[3] == ['OK'] and got[3] == want[3], f'config: {want[3]}; cut: {got[3]}\n{got[1]}')

if fails:
    print(f'\n{len(fails)} failure(s):')
    for f in fails:
        print(f'  {f}')
    sys.exit(1)
print('\nall checks passed')
