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
    ERRORS  -- a refusal whose issues open with warnings names its errors, and counts the warnings
    SCHEMA  -- this edit's schema findings stop the gate; the fetched flow's own do not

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
case "$*" in *adapty-baseline*) [ -n "${FAKE_BASE_BODY:-}" ] && { printf '%s\n' "$FAKE_BASE_BODY"; exit 0; } ;; esac
if [ -n "${FAKE_BODY:-}" ]; then printf '%s\n' "$FAKE_BODY"; exit 0; fi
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
         'ADAPTY': fake, 'FAKE_STATE': os.path.join(tmp, 'state')}
    e.update(extra)
    return e


def gates(env, *args, cfg=FIXTURE):
    return subprocess.Popen(['/bin/bash', GATES, cfg, *args], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


if shutil.which('md5', path='/usr/bin:/bin') or shutil.which('md5sum', path='/usr/bin:/bin'):
    print('  note  md5 or md5sum is on /usr/bin:/bin here; the DIGEST case proves less')

with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp)).communicate(timeout=120)[0]
    m = re.search(r'\(md5 ([0-9a-f]*)\)', out)
    check('DIGEST: 12 hex characters with no md5 or md5sum on PATH',
          bool(m) and len(m.group(1)) == 12 and 'command not found' not in out, out)

with tempfile.TemporaryDirectory() as tmp:
    p = gates(env_for(tmp), APP, FLOW[:8])
    out = p.communicate(timeout=60)[0]
    calls = os.path.join(tmp, 'state', 'calls')
    check('IDS: a short flow id stops before any check, naming where the full id comes from',
          p.returncode == 2 and 'not a whole UUID' in out and 'flows list' in out
          and not os.path.exists(calls), out)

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

# A refusal's `issues` can open with dozens of warnings ahead of the error that refused the flow.
# Reading the first three entries showed warnings only, and the error never reached the agent.
_W = {'severity': 'warning', 'code': 'unsupported_text_typography_setting',
      'path': 'screens["s"].elements.map["el_t"].props.verticalAlign',
      'message': 'Text verticalAlign is not supported by the SDK transformer and will be ignored'}
_E = {'severity': 'error', 'code': 'missing_flow_product_id', 'path': 'screens["s"].elements.map["el_c"]',
      'message': 'products is missing flowProductId for product "p1"'}
with tempfile.TemporaryDirectory() as tmp:
    body = json.dumps({'valid': False, 'issues': [_W, _W, _W, _W, _E], 'warnings': []})
    out = gates(env_for(tmp, FAKE_BODY=body), APP, FLOW).communicate(timeout=120)[0]
    verdict = next((l for l in out.splitlines() if 'valid: false' in l), '')
    check('ERRORS: the verdict names the error, not the warnings ahead of it',
          '1 error(s)' in verdict and 'missing flowProductId' in verdict
          and 'verticalAlign' not in verdict, out)
    check('ERRORS: the warnings are counted on their own line',
          '4 warning(s)' in out and 'NOT CLEAR' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    body = json.dumps({'valid': True, 'issues': [], 'warnings': [_W]})
    out = gates(env_for(tmp, FAKE_BODY=body), APP, FLOW).communicate(timeout=120)[0]
    check('ERRORS: a pass with a warning stays a pass and shows the warning',
          'valid: true' in out and '1 warning(s)' in out and 'ALL GATES PASS' in out, out)

# `validate` lists the schema findings (`schema_*`) as warnings. The ones this edit wrote stop the
# gate, so the agent fixes its own value before the write; the ones the fetched flow already had
# do not, and are listed apart.
_S = {'severity': 'warning', 'code': 'schema_value_not_allowed',
      'path': '/screens/0/elements/map/el_i/props/objectFit',
      'message': '"objectFit" is "contain"; the allowed values are "fit", "cover"'}
_S2 = dict(_S, path='/screens/0/elements/map/el_j/props/objectFit')
_NC = {'severity': 'warning', 'code': 'schema_not_checked', 'path': '', 'message': 'not checked'}
def _ok(*w): return json.dumps({'valid': True, 'issues': [], 'warnings': list(w)})
base = os.path.join(tempfile.gettempdir(), 'gates-baseline-envelope.json')
json.dump({'config': json.load(open(FIXTURE))}, open(base, 'w'))
with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_BODY=_ok(_S)), APP, FLOW).communicate(timeout=120)[0]
    check('SCHEMA: a finding with no baseline is this edit\'s and stops the gate',
          'schema: 1 finding(s)' in out and 'objectFit' in out and "this edit's" in out
          and 'NOT CLEAR' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_BODY=_ok(_S), BASELINE=base), APP, FLOW).communicate(timeout=120)[0]
    check('SCHEMA: a finding the fetched flow already had is ALREADY IN and does not stop the gate',
          'ALREADY IN' in out and 'schema findings' in out and 'ALL GATES PASS' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_BODY=_ok(_S, _S2), FAKE_BASE_BODY=_ok(_S), BASELINE=base),
                APP, FLOW).communicate(timeout=120)[0]
    check('SCHEMA: with one old and one new finding, the new one is listed as yours and stops the gate',
          '1 of these schema findings' in out and 'el_j' in out.split('Yours:')[-1]
          and 'NOT CLEAR' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_BODY=_ok(_NC)), APP, FLOW).communicate(timeout=120)[0]
    check('SCHEMA: a check the server did not run says so and does not stop the gate',
          'schema: NOT CHECKED' in out and 'ALL GATES PASS' in out, out)

kept = os.path.join(tempfile.gettempdir(), 'gates-kept.txt')
with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_BODY=_ok(_S, _S2), FAKE_BASE_BODY=_ok(), BASELINE=base),
                APP, FLOW).communicate(timeout=120)[0]
    yours = [l.strip() for l in out.split('Yours:')[-1].splitlines() if ' @ /screens[' in l]
    check('KEEP: each finding of this edit is printed as a line to copy into the KEEP file',
          len(yours) == 2 and 'NOT CLEAR' in out, out)
    open(kept, 'w').write(next(l for l in yours if 'el_i' in l) + '\n')
with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_BODY=_ok(_S, _S2), FAKE_BASE_BODY=_ok(), BASELINE=base, KEEP=kept),
                APP, FLOW).communicate(timeout=120)[0]
    check('KEEP: a kept value is listed as decided, and the one not kept still stops the gate',
          'KEPT on the user' in out and '1 schema finding' in out
          and 'el_j' in out.split('Yours:')[-1] and 'el_i' not in out.split('Yours:')[-1]
          and 'NOT CLEAR' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_BODY=_ok(_S), FAKE_BASE_BODY=_ok(), BASELINE=base, KEEP=kept),
                APP, FLOW).communicate(timeout=120)[0]
    check('KEEP: with every finding kept, the gate passes',
          'KEPT on the user' in out and 'ALL GATES PASS' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    _S3 = dict(_S, path='/screens/0/elements/map/el_k/props/objectFit')
    out = gates(env_for(tmp, FAKE_BODY=_ok(_S3, _S), FAKE_BASE_BODY=_ok(_S3), BASELINE=base, KEEP=kept),
                APP, FLOW).communicate(timeout=120)[0]
    check('KEEP: beside a finding the flow already had, a kept value is not listed as yours',
          'KEPT on the user' in out and 'Yours:' not in out and 'ALL GATES PASS' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    changed = dict(_S, message='"objectFit" is "stretch"; the allowed values are "fit", "cover"')
    out = gates(env_for(tmp, FAKE_BODY=_ok(changed), FAKE_BASE_BODY=_ok(), BASELINE=base, KEEP=kept),
                APP, FLOW).communicate(timeout=120)[0]
    check('KEEP: a different value on the kept property is new, and stops the gate',
          'KEPT on the user' not in out and 'NOT CLEAR' in out, out)

# A schema path names a screen by its index. A screen inserted ahead of an existing one moves that
# screen's old findings to a new index; matched by index they would read as this edit's.
_moved = json.load(open(FIXTURE))
_new_screen = json.loads(json.dumps(_moved['screens'][0]).replace('"el_', '"elN_'))
_new_screen['id'] = 'scr_inserted'
_moved['screens'].insert(0, _new_screen)
moved_cfg = os.path.join(tempfile.gettempdir(), 'gates-moved-screen.json')
json.dump(_moved, open(moved_cfg, 'w'))
_at = lambda n: dict(_S, path=f'/screens/{n}/elements/map/el_i/props/objectFit')
with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_BODY=_ok(_at(1)), FAKE_BASE_BODY=_ok(_at(0)), BASELINE=base),
                APP, FLOW, cfg=moved_cfg).communicate(timeout=120)[0]
    check('SCHEMA: an old finding on a screen moved from index 0 to 1 is still ALREADY IN',
          'ALREADY IN' in out and 'ALL GATES PASS' in out, out)
with tempfile.TemporaryDirectory() as tmp:
    out = gates(env_for(tmp, FAKE_BODY=_ok(_at(0), _at(1)), FAKE_BASE_BODY=_ok(_at(0)), BASELINE=base),
                APP, FLOW, cfg=moved_cfg).communicate(timeout=120)[0]
    check('SCHEMA: ...and a finding on the inserted screen is this edit\'s',
          'scr_inserted' in out.split('Yours:')[-1] and 'NOT CLEAR' in out, out)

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

print()
if fails:
    print(f'{len(fails)} FAILED')
    for f in fails:
        print('  -', f)
    sys.exit(1)
print('all checks passed')
