#!/usr/bin/env python3
"""`gates.sh` on a bare PATH and under parallel runs: the digest, the validate lock, the 502 retry.

Repo-only. Runs the shipped script as a subprocess with a stand-in `adapty` (ADAPTY=) that answers
from a state directory, so nothing reaches an account. PATH is `/usr/bin:/bin`: no `md5` (it lives
in /sbin on a Mac), no `md5sum`, no `node`, so the advisory schema step skips itself.

Why. Three field reports in one week: the digest printed "command not found" and came out empty
on a Mac; gates over several flows at once made `flows config validate` answer http_502 for most
of them; and a single 502 read as a failed gate. The script now hashes through Python, serialises
its `validate` call across every gates.sh run on the machine, and retries a gateway error once.

    DIGEST  -- a 12-character md5 with no md5/md5sum on PATH
    LOCK    -- three parallel runs never overlap inside `validate`, and the waiters say so
    STALE   -- a lock left by a dead process is taken over at once
    RETRY   -- a 502 then a verdict reads as the verdict
    STDERR  -- a warning the CLI prints on stderr (a non-default API URL) leaves the verdict intact
    IDS     -- a product the app lacks, or an offer not of its product, stops the gate
    BEFORE-WRITE -- `--before-write`, the check the write step chains `config update` behind
    SCHEMA  -- a schema warning of validate on a value the draft changed stops the write (exit 1);
               one the fetched config also gets (matched by screen id, not index) is listed and
               does not, and neither does one whose path SCHEMA_KEEP names

Usage: python3 tests/test-gates.py     # 0 all pass, 1 a case regressed
"""
import json, os, re, shutil, stat, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GATES = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'gates.sh')
FIXTURE = os.path.join(ROOT, 'tests', 'fixtures', 'reviews-carousel.json')
APP, FLOW = '00000000-0000-4000-8000-000000000000', '11111111-1111-4111-8111-111111111111'
fails = []

# The stand-in CLI. Each call marks itself ACTIVE for a second; a second call arriving while one
# is active records an overlap. `FAKE_502=n` answers the first n calls with the CLI's own JSON for
# a 502 (`code: http_502`), then a verdict.
FAKE = r'''#!/bin/bash
S="$FAKE_STATE"
n=$(( $(cat "$S/calls" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$S/calls"
mkdir "$S/active" 2>/dev/null || echo overlap >> "$S/overlaps"
[ -n "${FAKE_WARN:-}" ] && echo "Warning: Using non-default API URL: https://example.test/api" >&2
sleep 1
rmdir "$S/active"
if [ "$n" -le "${FAKE_502:-0}" ]; then
  printf '{"error": {"code": "http_502", "message": "Bad Gateway", "status": 502}}\n'
  exit 4
fi
printf '{"valid": true, "issues": []}\n'
'''


def check(name, ok, detail=''):
    print(f'  {"ok  " if ok else "FAIL"}  {name}')
    if not ok:
        fails.append(f'{name}: {detail[:900]}')


def env_for(tmp, **extra):
    fake = os.path.join(tmp, 'adapty')
    if not os.path.exists(fake):
        open(fake, 'w').write(FAKE)
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        os.makedirs(os.path.join(tmp, 'state'), exist_ok=True)
    e = {'PATH': '/usr/bin:/bin', 'HOME': tmp, 'TMPDIR': tmp + '/',
         'PYTHON': sys.executable, 'PYTHONDONTWRITEBYTECODE': '1',
         'ADAPTY': fake, 'FAKE_STATE': os.path.join(tmp, 'state'),
         'AJV_DIR': os.path.join(tmp, 'ajv')}
    e.update(extra)
    return e


def gates(env, *args):
    return subprocess.Popen(['/bin/bash', GATES, FIXTURE, *args], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


if shutil.which('md5', path='/usr/bin:/bin') or shutil.which('md5sum', path='/usr/bin:/bin'):
    print('  note  md5 or md5sum is on /usr/bin:/bin here; the DIGEST case proves less')

with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp)).communicate(timeout=120)[0]
    m = re.search(r'\(md5 ([0-9a-f]*)\)', out)
    check('DIGEST: 12 hex characters with no md5 or md5sum on PATH',
          bool(m) and len(m.group(1)) == 12 and 'command not found' not in out, out)

with tempfile.TemporaryDirectory() as tmp:
    env = env_for(tmp)
    t0 = time.time()
    runs = [gates(env, APP, FLOW) for _ in range(3)]
    outs = [p.communicate(timeout=180)[0] for p in runs]
    took = time.time() - t0
    overlaps = os.path.exists(os.path.join(tmp, 'state', 'overlaps'))
    check('LOCK: three parallel runs never validate at the same moment',
          not overlaps and all('valid: true' in o for o in outs), '\n---\n'.join(outs))
    check('LOCK: a run that waits says why',
          any('waiting: another gates.sh run is validating' in o for o in outs),
          '\n---\n'.join(outs))
    check('LOCK: released on exit, nothing left behind',
          not os.path.exists(os.path.join(tmp, 'adapty-gates-validate.lock')), os.listdir(tmp))

with tempfile.TemporaryDirectory() as tmp:
    env = env_for(tmp)
    lock = os.path.join(tmp, 'adapty-gates-validate.lock')
    os.mkdir(lock)
    dead = subprocess.Popen(['/bin/sleep', '0']); dead.wait()
    open(os.path.join(lock, 'pid'), 'w').write(str(dead.pid))
    t0 = time.time()
    out = gates(env, APP, FLOW).communicate(timeout=120)[0]
    check('STALE: a lock whose holder is gone is taken over at once',
          'valid: true' in out and time.time() - t0 < 30, out)

with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_502='1'), APP, FLOW).communicate(timeout=120)[0]
    check('RETRY: one 502, then the verdict',
          'retrying once' in out and 'valid: true' in out and 'ALL GATES PASS' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_502='2'), APP, FLOW).communicate(timeout=120)[0]
    check('RETRY: two 502s are a failed call, not a verdict, and say to run alone',
          'API ERROR (not a verdict' in out and 'NOT CLEAR' in out, out)

# The CLI writes its non-default API URL warning to stderr, ahead of the JSON on stdout. Merged
# into the parsed stream it turned every verdict into UNPARSEABLE.
with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_WARN='1'), APP, FLOW).communicate(timeout=120)[0]
    check('STDERR: a warning on stderr leaves the verdict readable',
          'valid: true' in out and 'UNPARSEABLE' not in out and 'ALL GATES PASS' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_WARN='1', FAKE_502='1'), APP, FLOW).communicate(timeout=120)[0]
    check('STDERR: with a warning on stderr, a 502 is still retried',
          'retrying once' in out and 'ALL GATES PASS' in out, out)

# The ids step. `validate` passes an unknown product, a store code as offerId and an offer of
# another product, so the script reads them: one `products list`, one `product-offers list` per
# product bound with an offer. This fake answers those two from fixed data, validate as valid.
YEARLY, MONTHLY = '8fb58c50-7c05-42f9-a8e3-8d0fde19505a', '7658234e-f95b-474e-bf5c-4b9ae634029e'
TRIAL = '0d7e4b19-8c2a-4e6f-a5b3-71c9d0e2f4a6'
FAKE_IDS = r'''#!/bin/bash
case "$1 $2" in
  "products list") printf '{"data": [{"id": "%s", "title": "Pro Yearly"}, {"id": "%s", "title": "Pro Monthly"}], "meta": {"pagination": {"page": 1, "pages": 1}}}\n' "$Y" "$M" ;;
  "product-offers list") printf '{"data": [{"id": "%s", "title": "7-day free trial", "store_offers": {"play_store": {"offer_id": "free-trial-7d"}}}]}\n' "$T" ;;
  *) printf '{"valid": true, "issues": []}\n' ;;
esac
'''
SEED = os.path.join(ROOT, 'tests', 'fixtures', 'onboarding-quiz-paywall.json')


def json_swap(doc, old, new):
    return json.loads(json.dumps(doc).replace(old, new))


def ids_run(tmp, mutate):
    fake = os.path.join(tmp, 'adapty-ids')
    open(fake, 'w').write(FAKE_IDS)
    os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
    doc = json.load(open(SEED))
    mutate(doc)
    path = os.path.join(tmp, 'c.json')
    json.dump(doc, open(path, 'w'))
    env = env_for(tmp, ADAPTY=fake, Y=YEARLY, M=MONTHLY, T=TRIAL)
    return subprocess.run(['/bin/bash', GATES, path, APP, FLOW], env=env, capture_output=True,
                          text=True, timeout=120).stdout


def offer_on_card(oid):
    def mutate(doc):
        for s in doc['screens']:
            for e in s['elements']['map'].values():
                if e.get('type') == 'product' and e['props']['product']['id'] == YEARLY:
                    e['props']['product']['offerId'] = oid
    return mutate


with tempfile.TemporaryDirectory() as tmp:
    out = ids_run(tmp, lambda d: None)
    check('IDS: every bound product is in the app -> ok, and the gate passes',
          '2 product(s), 0 offer(s), all in this app' in out and 'ALL GATES PASS' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    out = ids_run(tmp, offer_on_card(TRIAL))
    check('IDS: an offer of its own product -> ok',
          '1 offer(s), all in this app' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    out = ids_run(tmp, offer_on_card('free-trial-7d'))
    check('IDS: the store code as offerId -> NOT AN OFFER, naming the right id, gate not clear',
          'NOT AN OFFER OF Pro Yearly: free-trial-7d' in out and TRIAL in out and 'NOT CLEAR' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    ghost = '22222222-3333-4444-8555-666666666666'
    out = ids_run(tmp, lambda d: d.update(json_swap(d, YEARLY, ghost)))
    check('IDS: a product the app does not have -> NOT IN THIS APP, gate not clear',
          f'NOT IN THIS APP: product {ghost}' in out and 'NOT CLEAR' in out, out)

# A product with no store id: advisory, named, and the gate still passes. A row that names one
# store id stays silent, and so does a row with no `vendor_products` at all (the cases above).
FAKE_STORE = FAKE_IDS.replace(
    '{"id": "%s", "title": "Pro Yearly"}',
    '{"id": "%s", "title": "Pro Yearly", "vendor_products": {"app_store": {"product_id": null}, "play_store": {"product_id": ""}}}'
).replace(
    '{"id": "%s", "title": "Pro Monthly"}',
    '{"id": "%s", "title": "Pro Monthly", "vendor_products": {"app_store": {"product_id": "pro.monthly"}}}')
assert FAKE_STORE != FAKE_IDS
_ids = FAKE_IDS
FAKE_IDS = FAKE_STORE
with tempfile.TemporaryDirectory() as tmp:
    out = ids_run(tmp, lambda d: None)
    check('IDS: a bound product with no store id -> NO STORE ID for it alone, gate still passes',
          'NO STORE ID (advisory): Pro Yearly' in out and 'Pro Monthly has no' not in out
          and 'ALL GATES PASS' in out, out)
FAKE_IDS = _ids

# The service's schema findings (`warnings` with a `schema_` code and a JSON pointer). Admission:
# external -- SKILL.md tells the agent to correct its value, or ask the user, on this exit code and
# line, before the write. The stand-in service computes its findings from the config it is sent, so
# the draft and the fetched config each get their own answer, with their own screen indexes.
SCHEMA_SEED = os.path.join(ROOT, 'tests', 'fixtures', 'onboarding-permission-primer.json')
FAKE_SERVICE = r'''
import json, os, sys
args = sys.argv[1:]
if args[:2] == ['products', 'list']:
    print(json.dumps({'data': [], 'meta': {'pagination': {'page': 1, 'pages': 1}}})); sys.exit(0)
cfg = json.load(open(args[args.index('--config-file') + 1]))
def w(code, path, message):
    return {'severity': 'warning', 'code': code, 'path': path, 'message': message}
ws = []
for i, s in enumerate(cfg.get('screens') or []):
    for eid, e in s['elements']['map'].items():
        props = e.get('props') or {}
        at = f'/screens/{i}/elements/map/{eid}/props'
        if 'objectFit' in props and props['objectFit'] not in ('fit', 'cover'):
            ws.append(w('schema_value_not_allowed', at + '/objectFit', 'objectFit must be one of: fit, cover'))
        if 'zz' in props:
            ws.append(w('schema_unknown_key', at, 'unknown key zz'))
if 'bogus' in cfg:
    ws.append(w('schema_unknown_key', '', 'unknown root key bogus'))
if not isinstance((cfg.get('a/b') or {}).get('x~y', 0), int):
    ws.append(w('schema_wrong_type', '/a~1b/x~0y', 'x~y must be a number'))
mode = os.environ.get('FAKE_MODE', '')
fetched = 'adapty-baseline' in args[args.index('--config-file') + 1]
if fetched:
    open(os.environ['FAKE_STATE'] + '/fetched-validated', 'a').write('1\n')
if mode == 'base-fails' and fetched:
    print(json.dumps({'error': {'code': 'http_500', 'message': 'Internal error'}})); sys.exit(4)
if mode == 'base-no-warnings' and fetched:
    print(json.dumps({'valid': True, 'issues': []})); sys.exit(0)
if mode == 'notes':
    ws += [w('schema_findings_not_listed', '', '3 findings are not listed'),
           w('schema_not_checked', '', 'The schema of this version was not checked.')]
if mode == 'api-error':
    print(json.dumps({'error': {'code': 'http_500', 'message': 'Internal error'}})); sys.exit(4)
answer = {'valid': mode != 'invalid', 'issues': [], 'warnings': None if mode == 'null' else ws}
if mode == 'old-service':
    del answer['warnings']
if mode == 'invalid':
    answer['issues'] = [{'severity': 'error', 'code': 'x', 'path': '/screens', 'message': 'a fatal'}]
print(json.dumps(answer))
sys.exit(1 if mode == 'invalid' else 0)
'''


def image_of(doc):
    for sid, s in enumerate(doc['screens']):
        for eid, e in s['elements']['map'].items():
            if 'objectFit' in (e.get('props') or {}):
                return sid, eid
    raise AssertionError('the seed has no image with objectFit')


def props(doc):
    sid, eid = image_of(doc)
    return doc['screens'][sid]['elements']['map'][eid]['props']


def pointer(doc):
    sid, eid = image_of(doc)
    return f'/screens/{sid}/elements/map/{eid}/props/objectFit'


def fit(value):
    return lambda d: props(d).update(objectFit=value)


def both(*fs):
    def run(d):
        for f in fs:
            f(d)
    return run


def drop_first_screen(d):   # an earlier screen goes: every later index shifts by one
    assert image_of(d)[0] > 0
    del d['screens'][0]


SEED_DOC = json.load(open(SCHEMA_SEED))
SEED_DOC = SEED_DOC.get('config', SEED_DOC)
PTR = pointer(SEED_DOC)
ROOT_KEY = lambda d: d.update(bogus=1)
TILDE = lambda d: d.update({'a/b': {'x~y': 'text'}})
ZZ = lambda d: props(d).update(zz=1)

# (id, fetched config, draft or None for no BASELINE ... , env, exit wanted (None: not judged),
#  lines wanted, lines not wanted). The draft mutation runs on a copy of the fetched config.
ROWS = [
    ('SCHEMA changed: a value this draft changed -> NOT READY TO WRITE, exit 1',
     fit('fit'), fit('contain'), {}, 1, ['NOT READY TO WRITE', 'objectFit must be one of'],
     ['ALREADY IN the fetched']),
    ('SCHEMA already: the fetched config gets the same finding -> listed, gate passes',
     fit('contain'), lambda d: None, {}, 0, ['ALREADY IN the fetched flow', 'ALL GATES PASS'],
     ['NOT READY TO WRITE']),
    ('SCHEMA no-baseline: every finding counts as the draft\'s',
     None, fit('contain'), {}, 1, ['no BASELINE', 'NOT READY TO WRITE'], []),
    ('SCHEMA shift: an earlier screen removed, the flow\'s own finding moves index -> still already in',
     fit('contain'), drop_first_screen, {}, None, ['ALREADY IN the fetched flow'],
     ['NOT READY TO WRITE']),
    ('SCHEMA no-answer: the fetched config gets no answer -> the same value at the same screen id',
     fit('contain'), drop_first_screen, {'FAKE_MODE': 'base-fails'}, None,
     ['ALREADY IN the fetched flow'], ['NOT READY TO WRITE']),
    ('SCHEMA swap: the flow\'s wrong value swapped for another wrong one -> the draft\'s, blocks',
     fit('contain'), fit('stretch'), {}, 1, ['NOT READY TO WRITE'], ['ALREADY IN the fetched']),
    ('SCHEMA base-no-warnings: the fetched config\'s answer has no warnings list -> value fallback',
     fit('contain'), lambda d: None, {'FAKE_MODE': 'base-no-warnings'}, 0,
     ['ALREADY IN the fetched flow', 'ALL GATES PASS'], ['NOT READY TO WRITE']),
    ('SCHEMA container: a finding on the props object, a sibling key edited -> already in',
     both(fit('fit'), ZZ), fit('cover'), {}, 0, ['ALREADY IN the fetched flow', 'unknown key zz'],
     ['NOT READY TO WRITE']),
    ('SCHEMA root: a finding at path "" the flow had, an unrelated edit -> already in',
     both(fit('fit'), ROOT_KEY), fit('cover'), {}, None, ['ALREADY IN the fetched flow',
     '(root): unknown root key bogus'], ['NOT READY TO WRITE']),
    ('SCHEMA root-new: a root key this draft adds -> blocks',
     fit('fit'), ROOT_KEY, {}, None, ['NOT READY TO WRITE', '(root): unknown root key bogus'], []),
    ('SCHEMA notes: schema_findings_not_listed and schema_not_checked print as notes, gate passes',
     fit('fit'), lambda d: None, {'FAKE_MODE': 'notes'}, 0,
     ['note — schema_findings_not_listed', 'note — schema_not_checked', 'ALL GATES PASS'],
     ['NOT READY TO WRITE'], lambda tmp: not os.path.exists(tmp + '/state/fetched-validated')),
    ('SCHEMA invalid: schema warnings beside valid: false -> both shown, exit 1',
     fit('fit'), fit('contain'), {'FAKE_MODE': 'invalid'}, 1,
     ['valid: false', 'objectFit must be one of', 'NOT READY TO WRITE'], []),
    ('SCHEMA tilde: a ~0 and ~1 path the flow had -> already in',
     both(fit('fit'), TILDE), fit('cover'), {}, 0, ['ALREADY IN the fetched flow', '/a~1b/x~0y'],
     ['NOT READY TO WRITE']),
    ('SCHEMA null: warnings null -> nothing printed, gate passes',
     fit('fit'), fit('contain'), {'FAKE_MODE': 'null'}, 0, ['ALL GATES PASS'],
     ['schema (service)']),
    ('SCHEMA keep: the user keeps their value, SCHEMA_KEEP names its path -> kept, gate passes',
     fit('fit'), fit('contain'), {'SCHEMA_KEEP': PTR}, 0,
     ["kept on the user's word", 'ALL GATES PASS'], ['NOT READY TO WRITE']),
    ('SCHEMA keep-tilde: SCHEMA_KEEP names an escaped path as the gate prints it -> kept',
     fit('fit'), TILDE, {'SCHEMA_KEEP': '/a~1b/x~0y'}, 0, ["kept on the user's word"],
     ['NOT READY TO WRITE']),
]

# The write step chains `config update` behind `gates.sh --before-write`: these rows are what lets
# a write go out. Admission: external -- the exit code decides whether SKILL.md's write runs.
BW = {'_args': ['--before-write']}
ROWS += [
    ('BEFORE-WRITE refuses: a schema warning on a value this draft changed -> exit 1',
     fit('fit'), fit('contain'), BW, 1, ['NOT READY TO WRITE'], ['WRITE MAY GO', '1/4 structure']),
    ('BEFORE-WRITE passes: the corrected draft -> exit 0',
     fit('contain'), fit('fit'), BW, 0, ['CHECKED, WRITE MAY GO'], ['NOT READY TO WRITE']),
    ('BEFORE-WRITE keep: the user kept their value, SCHEMA_KEEP names it -> exit 0',
     fit('fit'), fit('contain'), {**BW, 'SCHEMA_KEEP': PTR}, 0,
     ["kept on the user's word", 'CHECKED, WRITE MAY GO'], ['NOT READY TO WRITE']),
    ('BEFORE-WRITE older service: no warnings key at all -> exit 0',
     fit('fit'), fit('contain'), {**BW, 'FAKE_MODE': 'old-service'}, 0,
     ['CHECKED, WRITE MAY GO'], ['NOT READY TO WRITE']),
    ('BEFORE-WRITE fatal: valid false does not stop the write step (a fatal already in the flow)',
     fit('fit'), fit('cover'), {**BW, 'FAKE_MODE': 'invalid'}, 0,
     ['valid: false', 'CHECKED, WRITE MAY GO'], ['NOT READY TO WRITE']),
    ('BEFORE-WRITE no answer: a failed validate call -> exit 1, no write',
     fit('fit'), fit('cover'), {**BW, 'FAKE_MODE': 'api-error'}, 1,
     ['NO WRITE: validate gave no answer'], ['WRITE MAY GO']),
]

for row, mk_base, mk_draft, extra, want_exit, want, not_want, *state_ok in ROWS:
    extra = dict(extra)
    pre = extra.pop('_args', [])
    with tempfile.TemporaryDirectory() as tmp:
        svc = os.path.join(tmp, 'service.py')
        open(svc, 'w').write(FAKE_SERVICE)
        fake = os.path.join(tmp, 'adapty-schema')
        open(fake, 'w').write(f'#!/bin/bash\nexec "$PYTHON" {svc} "$@"\n')
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        doc = json.loads(json.dumps(SEED_DOC))
        env = env_for(tmp, ADAPTY=fake, **extra)
        if mk_base is not None:
            mk_base(doc)
            base = os.path.join(tmp, 'flow.backup.json')
            json.dump({'config': doc, 'updated_at': 1, 'remote_configs': []}, open(base, 'w'))
            env['BASELINE'] = base
            doc = json.loads(json.dumps(doc))
        mk_draft(doc)
        path = os.path.join(tmp, 'draft.json')
        json.dump(doc, open(path, 'w'))
        r = subprocess.run(['/bin/bash', GATES, *pre, path, APP, FLOW], env=env,
                           capture_output=True, text=True, timeout=120)
        check(row, (want_exit is None or r.returncode == want_exit)
              and all(w in r.stdout for w in want) and not any(w in r.stdout for w in not_want)
              and all(ok(tmp) for ok in state_ok),
              f'exit {r.returncode}, wanted {want_exit}\n{r.stdout}')

# An agent ran `sh gates.sh`; a POSIX sh has no `pipefail`, so the script starts again under bash.
with tempfile.TemporaryDirectory() as tmp:
    r = subprocess.run(['/bin/sh', GATES, FIXTURE], env=env_for(tmp), capture_output=True,
                       text=True, timeout=120)
    check('SH: run with sh, the gate still runs (no "Illegal option")',
          'Illegal option' not in r.stdout + r.stderr and '-- 1/4 structure' in r.stdout,
          r.stdout + r.stderr)

print()
if fails:
    print(f'{len(fails)} FAILED')
    for f in fails:
        print('  -', f)
    sys.exit(1)
print('all checks passed')
