"""verify-config.py's check on a child wider than its fixed-width column, both directions.

Repo-only. Runs the shipped script as a subprocess. Such a child starts at the column's left edge
whatever `alignH` says, so a centred one needs a negative margin.left. Every tracked export must
stay silent; each shape below must fire or stay silent as named.
"""
import glob, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(VERIFY))
import flowkit as fk  # noqa: E402

fails = []
WIDE = 'wider than its column'


def run(doc):
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(doc, f)
    r = subprocess.run([sys.executable, VERIFY, f.name], capture_output=True, text=True)
    os.unlink(f.name)
    if r.returncode == 2 or 'Traceback' in r.stderr:
        raise RuntimeError(r.stdout + r.stderr)
    return r.stdout


def check(name, ok, detail=''):
    print(('  ok    ' if ok else '  FAIL  ') + name + ('' if ok else f'  {detail}'))
    if not ok:
        fails.append(name)


def doc(*nodes):
    return fk.config(screens=[fk.screen('scr_w', list(nodes))],
                     colors=[('ink', 'Ink', '#111111', '#EEEEEE')],
                     typography=[('body', 'Body', 17, 'regular')])


def word(width=1200, **kw):
    node = fk.text('WORD', color_id='ink', node_id='el_word', **kw)
    node['props']['width'] = {'type': 'fixed', 'value': width}
    return node


def frame(child, **kw):
    kw = {'fixed_w': 320, 'fixed_h': 280, 'align_h': 'center', **kw}
    return fk.stack([child], node_id='el_frame', **kw)


def line(out):
    return next((l for l in out.splitlines() if WIDE in l and '/el_word:' in l), '')


print('tracked exports:')
for path in sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures*', '**', '*.json'), recursive=True)):
    d = json.load(open(path))
    d = d.get('config', d) if isinstance(d, dict) else d
    if not isinstance(d, dict) or 'screens' not in d:
        continue
    check(f'{os.path.basename(path)} stays silent', WIDE not in run(d))

print('\nfires:')
out = run(doc(frame(word())))
check('a 1200 text centred in a 320 frame, naming -440', 'margin.left to -440 ' in line(out), out)
out = run(doc(frame(word(), align_h='end')))
check('end-aligned, naming the whole overflow', 'margin.left to -880 ' in line(out), out)
out = run(doc(frame(word(), padding={'left': 10, 'right': 10})))
check('the frame padding narrows the column', 'margin.left to -450 ' in line(out), out)
check('a positive left margin does not help', line(run(doc(frame(word(margin={'left': 8}))))))
check('a frame nested in a stack', line(run(doc(fk.stack([frame(word())])))))

print('\nsilent:')
for name, node in [
    ('with the margin', frame(word(margin={'left': -440}))),
    ('a text that fits', frame(word(300))),
    ('alignH start', frame(word(), align_h='start')),
    ('a horizontal frame', frame(word(), direction='horizontal')),
    ('a frame inside a row', fk.stack([frame(word())], direction='horizontal')),
    ('an absolute text', frame(word(position=fk.absolute(top=0, left=-440)))),
]:
    out = run(doc(node))
    check(name, not line(out), out)

print()
print(f'{len(fails)} failure(s): ' + ', '.join(fails) if fails else 'all checks passed')
sys.exit(1 if fails else 0)
