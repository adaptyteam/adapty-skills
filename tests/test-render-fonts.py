#!/usr/bin/env python3
"""Calibration for `references/render-fonts.py` and the font branch of `references/shoot.sh`.

Repo-only. Runs the shipped scripts as subprocesses -- never imports them, so nothing writes a
`__pycache__` into `references/`.

The render page draws a custom face only from `_meta.fonts[].url`, which `flows publish` fills from
the app's fonts (the CLI's `refreshFlowFonts`). Before the first publish an uploaded font renders in
a fallback, so shoot.sh, given APP=, renders from a copy with the entries the publish would write.

    SILENT  -- `--missing` on every tracked export (their fonts are filled as exported)
    ROUND TRIP -- a fixture's entries rebuilt as the app's `fonts list` answer come back the same
    FIRES   -- an emptied `_meta.fonts`; a reference by name is pointed at the family id; a name two
               families share and an unknown id stay unmatched; filled entries are kept
    SHOOT   -- with APP= it reads `fonts list` once and previews the render copy, never the source;
               without APP= it says so and previews the source

Usage: python3 tests/test-render-fonts.py     # 0 all pass, 1 a case regressed
"""
import copy, glob, json, os, stat, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
RF = os.path.join(REF, 'render-fonts.py')
SHOOT = os.path.join(REF, 'shoot.sh')
CORPUS = os.path.join(ROOT, 'tests', 'fixtures')
fails = []


def case(name, got, want):
    if got == want:
        print(f'  ok    {name}')
    else:
        fails.append(name)
        print(f'  FAIL  {name}\n        got  {got!r}\n        want {want!r}')


def body(doc):
    return doc['config'] if isinstance(doc.get('config'), dict) else doc


def run(*args):
    return subprocess.run([sys.executable, RF, *args], capture_output=True, text=True)


def missing(doc):
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, 'c.json')
        json.dump(doc, open(p, 'w'))
        r = run('--missing', p)
    assert 'Traceback' not in r.stderr, r.stderr
    return [l for l in r.stdout.splitlines() if l]


def fill(doc, families):
    with tempfile.TemporaryDirectory() as tmp:
        p, f, o = (os.path.join(tmp, n) for n in ('c.json', 'f.json', 'o.json'))
        json.dump(doc, open(p, 'w'))
        json.dump({'data': families}, open(f, 'w'))
        r = run(p, f, o)
        assert r.returncode == 0 and 'Traceback' not in r.stderr, r.stderr
        return json.load(open(o)), r.stderr


def families_from(entries):
    """The `fonts list` answer an app with these stored entries gives: one face per family."""
    return [{'id': e['id'], 'name': e['name'], 'default_face_id': e['id'] + '-f',
             'faces': [{'id': e['id'] + '-f', 'family_id': e['id'], 'file_url': e['url'],
                        'font_alias_ios': e.get('iosName'), 'font_alias_android': e.get('androidName'),
                        'is_default': True, 'italic': False, 'weight': 400}]} for e in entries]


TOP = ('id', 'name', 'url', 'iosName', 'androidName')
exports = []
for path in sorted(glob.glob(os.path.join(CORPUS, '*.json'))):
    try:
        doc = json.load(open(path))
    except Exception:
        continue
    if isinstance(doc, dict) and isinstance(body(doc), dict) and 'screens' in body(doc):
        exports.append((os.path.basename(path), doc))

print('silent on every tracked export')
for name, doc in exports:
    case(f'--missing {name}', missing(doc), [])

with_fonts = [(n, d) for n, d in exports if (body(d).get('_meta') or {}).get('fonts')]
case('the corpus holds exports with custom fonts', len(with_fonts) >= 2, True)

print('round trip: emptied fonts come back as the publish wrote them')
for name, doc in with_fonts:
    stored = body(doc)['_meta']['fonts']
    empty = copy.deepcopy(doc)
    body(empty)['_meta']['fonts'] = []
    case(f'{name}: every reference reported', sorted(missing(empty)), sorted(e['id'] for e in stored))
    out, err = fill(empty, families_from(stored))
    got = {e['id']: {k: e.get(k) for k in TOP} for e in body(out)['_meta']['fonts']}
    want = {e['id']: {k: e.get(k) for k in TOP} for e in stored}
    case(f'{name}: entries match the export', got, want)
    case(f'{name}: nothing left missing', missing(out), [])
    case(f'{name}: the stderr line says never save', 'never save this copy' in err, True)

print('the entry is the shape the publish writes (two faces, distinct names, a face without a file)')
FAM = {'id': '11111111-1111-4111-8111-111111111111', 'name': 'Brand Sans', 'default_face_id': 'f-reg',
       'faces': [{'id': 'f-reg', 'file_url': 'https://x.invalid/reg.ttf', 'font_alias_ios': 'BrandSans-Regular',
                  'font_alias_android': 'brand_sans_regular', 'is_default': True, 'italic': False, 'weight': 400},
                 {'id': 'f-bold', 'file_url': None, 'font_alias_ios': 'BrandSans-Bold',
                  'font_alias_android': None, 'is_default': False, 'italic': None, 'weight': 700}]}
WANT = {'id': FAM['id'], 'name': 'Brand Sans', 'url': 'https://x.invalid/reg.ttf',
        'iosName': 'BrandSans-Regular', 'androidName': 'brand_sans_regular',
        'faces': [{'id': 'f-reg', 'url': 'https://x.invalid/reg.ttf', 'iosName': 'BrandSans-Regular',
                   'androidName': 'brand_sans_regular', 'weight': 400, 'italic': False, 'isDefault': True},
                  {'id': 'f-bold', 'url': 'https://x.invalid/reg.ttf', 'iosName': 'BrandSans-Bold',
                   'weight': 700, 'isDefault': False}]}
one = {'screens': [{'id': 's', 'props': {'font': {'family': {'type': 'user', 'id': FAM['id']}}}}], '_meta': {'fonts': []}}
out, _ = fill(one, [FAM])
case('exact entry', out['_meta']['fonts'], [WANT])
span = {'screens': [{'id': 's', 'attrs': {'spanFamily': {'type': 'user', 'id': 'brand sans'}}}], '_meta': {'fonts': []}}
case('a key that ends in "family" is a reference too', missing(span), ['brand sans'])

print('fires on the injected cases')
name, doc = with_fonts[0]
stored = body(doc)['_meta']['fonts']
fams = families_from(stored)
first = stored[0]

by_name = copy.deepcopy(doc)
body(by_name)['_meta']['fonts'] = stored[1:]
raw = json.dumps(body(by_name)).replace(json.dumps(first['id']), json.dumps('  ' + first['name'].upper() + ' '))
body(by_name).clear(); body(by_name).update(json.loads(raw))
body(by_name)['_meta']['fonts'] = stored[1:]
case('a reference by name is reported', missing(by_name), ['  ' + first['name'].upper() + ' '])
out, _ = fill(by_name, fams)
case('a reference by name now points at the family id', missing(out), [])
case('... and no reference keeps the name',
     ('  ' + first['name'].upper() + ' ') in json.dumps({k: v for k, v in body(out).items() if k != '_meta'}), False)

twins = fams + [dict(fams[0], id='00000000-0000-4000-8000-000000000001')]
out, err = fill(by_name, twins)
case('a name two families share stays unmatched', len(missing(out)), 1)
case('... and says why', '2 fonts of this app have that name' in err, True)

unknown = copy.deepcopy(doc)
body(unknown)['_meta']['fonts'] = []
out, err = fill(unknown, [])
case('an id the app lacks stays unmatched', sorted(missing(out)), sorted(e['id'] for e in stored))
case('... and says why', 'no font of this app has that id' in err, True)

kept = copy.deepcopy(doc)
out, _ = fill(kept, [])
case('filled entries are kept as they are', body(out)['_meta']['fonts'], stored)

print('shoot.sh: the render copy, only with APP=')
FAKE = '''#!/bin/sh
echo "$*" >> "$CALLS"
case "$*" in
  "fonts list"*) cat "$FONTS_ANSWER" ;;
  "flows config preview"*) echo "error: stopped by the test" ;;
esac
'''
with tempfile.TemporaryDirectory() as tmp:
    fake = os.path.join(tmp, 'adapty')
    open(fake, 'w').write(FAKE)
    os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
    src = os.path.join(tmp, 'draft.json')
    empty = copy.deepcopy(doc)
    body(empty)['_meta']['fonts'] = []
    json.dump(empty, open(src, 'w'))
    answer = os.path.join(tmp, 'fonts.json')
    json.dump({'data': fams}, open(answer, 'w'))
    for label, app in (('with APP=', 'a3b1c2d4-0000-4000-8000-000000000000'), ('without APP=', None)):
        calls = os.path.join(tmp, f'calls-{bool(app)}')
        out_dir = os.path.join(tmp, f'out-{bool(app)}')
        env = dict(os.environ, ADAPTY=fake, CALLS=calls, FONTS_ANSWER=answer, OUT=out_dir,
                   PLAYWRIGHT='0', CHROME='/usr/bin/true', TIME_LIMIT='30')
        env.pop('APP', None)
        if app:
            env['APP'] = app
        r = subprocess.run(['bash', SHOOT, src], capture_output=True, text=True, env=env)
        log = open(calls).read().splitlines() if os.path.exists(calls) else []
        previews = [l for l in log if l.startswith('flows config preview')]
        if app:
            case(f'{label} reads fonts list once', [l for l in log if l.startswith('fonts list')],
                 [f'fonts list --app {app} --json'])
            case(f'{label} previews the render copy', bool(previews) and '.render.json' in previews[0], True)
            rc = glob.glob(os.path.join(out_dir, '*.render.json'))
            case(f'{label} the render copy has the entries', bool(rc) and missing(json.load(open(rc[0]))) == [], True)
            case(f'{label} the source is untouched', missing(json.load(open(src))) != [], True)
        else:
            case(f'{label} never reads fonts', [l for l in log if l.startswith('fonts')], [])
            case(f'{label} previews the source', bool(previews) and previews[0].split()[3] == src, True)
            case(f'{label} says how to draw them', 'Pass APP=<app uuid>' in r.stderr, True)

    # Route 1, the file input, is the default: it must get the render copy too, not the source.
    bindir = os.path.join(tmp, 'bin')
    os.makedirs(bindir)
    node = os.path.join(bindir, 'node')
    open(node, 'w').write('#!/bin/sh\necho "$*" >> "$NODE_CALLS"\nexit 3\n')
    os.chmod(node, os.stat(node).st_mode | stat.S_IEXEC)
    pw_dir = os.path.join(tmp, 'pw')
    os.makedirs(os.path.join(pw_dir, 'node_modules', 'playwright-core'))
    node_calls = os.path.join(tmp, 'node-calls')
    env = dict(os.environ, ADAPTY=fake, CALLS=os.path.join(tmp, 'calls-pw'), FONTS_ANSWER=answer,
               OUT=os.path.join(tmp, 'out-pw'), PW_DIR=pw_dir, NODE_CALLS=node_calls,
               PATH=bindir + os.pathsep + os.environ['PATH'], CHROME='/usr/bin/true', TIME_LIMIT='30',
               APP='a3b1c2d4-0000-4000-8000-000000000000')
    env.pop('PLAYWRIGHT', None)
    subprocess.run(['bash', SHOOT, src], capture_output=True, text=True, env=env)
    first = (open(node_calls).read().splitlines() or [''])[0] if os.path.exists(node_calls) else ''
    args = first.split()
    given = args[args.index('--config') + 1] if '--config' in args else ''
    case('with APP=, the file-input route renders the render copy', given.endswith('.render.json'), True)

print()
print(f'{len(fails)} FAILED' if fails else 'all passed')
sys.exit(1 if fails else 0)
