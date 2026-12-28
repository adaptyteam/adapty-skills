"""A screen with a footer keeps its content at the top: `layout.alignV` `center` or `end` pins the
content against an estimated footer height, so a taller real footer covers it on a device.

Repo-only. Runs the shipped `verify-config.py` as a subprocess over every real export (silent), and
over one with a footer and each alignment injected.
"""
import copy, glob, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')
MSG = 'has a footer and layout.alignV'
fails = []


def run(doc):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(doc, f)
    r = subprocess.run([sys.executable, VERIFY, f.name], capture_output=True, text=True)
    os.unlink(f.name)
    if r.returncode == 2:
        raise RuntimeError(r.stdout + r.stderr)
    return r.stdout


def check(name, ok, detail=''):
    print(('  ok    ' if ok else '  FAIL  ') + name + ('' if ok else f'  {detail}'))
    if not ok:
        fails.append(name)


for f in sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures*', '*.json'))):
    check(f'SILENT on real export {os.path.relpath(f, ROOT)}', MSG not in run(json.load(open(f))))

BASE = json.load(open(os.path.join(ROOT, 'tests', 'fixtures', 'comparison-paywall.json')))
BASE = BASE.get('config', BASE)


def with_footer(align):
    doc = copy.deepcopy(BASE)
    s = doc['screens'][0]
    s.setdefault('props', {}).setdefault('layout', {})['alignV'] = align
    s['elements']['map']['el_footer_test'] = {'id': 'el_footer_test', 'type': 'footer',
                                              'props': {}, 'states': []}
    return doc


for align in ('center', 'end'):
    out = run(with_footer(align))
    check(f'FIRES: a footer on a screen aligned {align}', out.count(MSG) == 1, out[:300])
check('SILENT: a footer on a screen aligned start', MSG not in run(with_footer('start')))
doc = copy.deepcopy(BASE)
doc['screens'][0].setdefault('props', {}).setdefault('layout', {})['alignV'] = 'end'
check('SILENT: a screen aligned end with no footer', MSG not in run(doc))

print(f'\n{len(fails)} failure(s)')
sys.exit(1 if fails else 0)
