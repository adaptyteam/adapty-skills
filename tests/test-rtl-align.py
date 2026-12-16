"""A text with no `align` starts where the language starts; `left` stays on the left in Arabic.

Repo-only. Runs the shipped `verify-config.py` as a subprocess over every real export (silent: none
has a right-to-left locale), and over one with an Arabic locale added; and `flowkit.text()` in
process, which leaves `align` out unless it is given.
"""
import copy, glob, importlib.util, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFS = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
VERIFY = os.path.join(REFS, 'verify-config.py')
sys.path.insert(0, REFS)
spec = importlib.util.spec_from_file_location('flowkit', os.path.join(REFS, 'flowkit.py'))
fk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fk)
MSG = "aligned 'left' in a flow with"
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

BASE = json.load(open(os.path.join(ROOT, 'tests', 'fixtures', 'timeline-anchored.json')))
BASE = BASE.get('config', BASE)


def with_locale(code, align=...):
    doc = copy.deepcopy(BASE)
    doc['localization']['locales'].append({'id': code, 'code': code, 'name': code})
    if align is not ...:
        for s in doc['screens']:
            for e in s['elements']['map'].values():
                if e.get('type') == 'text':
                    if align is None:
                        e['props'].pop('align', None)
                    else:
                        e['props']['align'] = align
    return doc


check('the base export aligns its texts left', any(
    e.get('type') == 'text' and e['props'].get('align') == 'left'
    for s in BASE['screens'] for e in s['elements']['map'].values()))
for code in ('ar', 'he', 'fa-IR'):
    out = run(with_locale(code))
    check(f'FIRES: texts aligned left in a flow with {code}', out.count(MSG) == 1, out[:300])
check('SILENT: the same texts with no align', MSG not in run(with_locale('ar', None)))
check('SILENT: the same texts centred', MSG not in run(with_locale('ar', 'center')))
check('SILENT: texts aligned left in a flow with a left-to-right locale',
      MSG not in run(with_locale('de')))
doc = with_locale('ar', None)
doc['theme']['typography'][0].setdefault('settings', {})['align'] = 'left'
out = run(doc)
check('FIRES: a preset aligned left in a flow with ar', out.count(MSG) == 1 and 'preset' in out, out[:300])

check('flowkit.text() leaves align out by default', 'align' not in fk.text('Hi')['props'])
check('flowkit.text() keeps a given align', fk.text('Hi', align='center')['props']['align'] == 'center')
try:
    fk.text('Hi', align='leading')
    check('flowkit.text() refuses an align the schema does not have', False, 'no error')
except ValueError as e:
    check('flowkit.text() refuses an align the schema does not have', 'leave it out' in str(e), str(e))

print(f'\n{len(fails)} failure(s)')
sys.exit(1 if fails else 0)
