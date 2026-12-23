#!/usr/bin/env python3
"""`native-check.sh` against a stand-in CLI: it orders at most once and says what each refusal means.

Repo-only. Runs the shipped script with a stand-in `adapty` (ADAPTY=) and a stand-in `shoot.sh`
(SHOOT=), so nothing reaches an account and no browser starts. Every case counts the `create`
calls, because each order uses a slot of the account's native render quota.

    NOCLI     -- a CLI without `flows renders` (and no beta that has it) skips, exit 3
    NOFLOW    -- no APP=/FLOW= (a file-only task) skips, exit 3, and orders nothing
    OFF       -- a 403 flow_native_screenshots_disabled or a 404 skips, exit 3, before any preview
    VIEWER    -- a 403 edit_rights_required on create skips, exit 3
    BUSY      -- a closed queue waits, exit 5, and orders nothing
    LIMIT     -- a 429 on create waits, exit 5
    NOPREVIEW -- a web preview that does not draw orders nothing, exit 2
    LOST      -- a lost create answer is never repeated, exit 6
    RUNNING   -- a render still running after the wait prints the RESUME line, exit 5
    DONE      -- both platforms captured: one side-by-side image, the placeholder line, exit 0
    NOBUILD   -- a platform that does not build names the place, keeps the other image, exit 4
    RESUME    -- RESUME= reads the same render and orders nothing
    LONGID    -- a render ID of 223 characters, with LOCALE= and with RESUME=, still saves its images
    WEBP      -- WebP images are redrawn as PNG and joined; with nothing to redraw them, every image is a LOOK AT

Usage: python3 tests/test-native-check.py     # 0 all pass, 1 a case regressed
"""
import json, os, struct, subprocess, sys, tempfile, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'native-check.sh')
FIXTURE = os.path.join(ROOT, 'tests', 'fixtures', 'reviews-carousel.json')
APP, FLOW = '00000000-0000-4000-8000-000000000000', '11111111-1111-4111-8111-111111111111'
fails = []


def png(path, rgb=(200, 30, 30), w=4, h=6):
    raw = b''.join(b'\x00' + bytes(rgb) * w for _ in range(h))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


# The stand-in CLI. It logs each call; FAKE_* bodies decide the answers. `get --output-dir` writes
# one image per platform whose status is captured, the way the real command saves them: PNG, or a
# WebP with FAKE_MEDIA=webp, and a write_failed refusal for a folder name past 255 characters.
FAKE = r'''#!/bin/bash
S="$FAKE_STATE"; echo "$*" >> "$S/calls"
case "$*" in
  "flows renders --help") [ -n "${FAKE_NO_RENDERS:-}" ] || echo "  flows renders create  Queue one native"; exit 0 ;;
  "flows renders capacity"*)
    if [ -n "${FAKE_CAPACITY:-}" ]; then printf '%s\n' "$FAKE_CAPACITY"
    else echo '{"queue":{"blocked":false},"estimate":{"total_seconds":20},"platforms":{"ios":{"available":true},"android":{"available":true}}}'; fi
    exit 0 ;;
  "flows renders create"*)
    if [ -n "${FAKE_CREATE:-}" ]; then printf '%s\n' "$FAKE_CREATE"; else echo '{"id":"r1","status":"queued","position":0}'; fi
    exit 0 ;;
  "flows renders get"*)
    dir=""; prev=""; for a in "$@"; do [ "$prev" = --output-dir ] && dir="$a"; prev="$a"; done
    python3 - "$dir" <<'PY'
import json, os, sys, shutil
body = json.loads(os.environ.get("FAKE_GET") or '{"id":"r1","status":"completed","platforms":{"ios":{"status":"captured","image_url":"x","sdk_version":"4.6.1","error":null,"warnings":[]},"android":{"status":"captured","image_url":"x","sdk_version":"4.6.0","error":null,"warnings":[]}}}')
d = sys.argv[1]
if any(len(part) > 255 for part in d.split("/")):
    print(json.dumps({"error": {"status": None, "code": "write_failed", "message": "Could not create " + d + " (ENAMETOOLONG)."}}))
    sys.exit(1)
if d and body.get("status") not in ("queued", "running"):
    os.makedirs(d, exist_ok=True)
    files = []
    for p, item in body["platforms"].items():
        if item.get("image_url"):
            ext = os.environ.get("FAKE_MEDIA") or "png"
            path = os.path.join(d, p + "." + ext)
            if ext == "png": shutil.copy(os.environ["FAKE_PNG"], path)
            else: open(path, "wb").write(b"RIFF\x00\x00\x00\x00WEBPVP8 ")
            files.append({"platform": p, "path": path, "bytes": 1, "media_type": "image/" + ext})
    body.update(files=files, missing=[])
print(json.dumps(body))
PY
    exit $? ;;
esac
echo "unexpected: $*" >&2; exit 9
'''

SHOOT = r'''#!/bin/bash
echo "$*" >> "$FAKE_STATE/shoots"
[ -n "${FAKE_NO_PREVIEW:-}" ] && { echo "shoot: nothing rendered" >&2; exit 1; }
cp "$FAKE_PNG" "$OUT/shot-x-$2.png"; echo; echo "LOOK AT: $OUT/shot-x-$2.png"
'''

# The stand-in sips: writes the PNG it is asked for, or fails with FAKE_NO_SIPS, as on Linux.
SIPS = r'''#!/bin/bash
[ -n "${FAKE_NO_SIPS:-}" ] && exit 1
echo "$*" >> "$FAKE_STATE/sips-calls"
out=""; prev=""; for a in "$@"; do [ "$prev" = --out ] && out="$a"; prev="$a"; done
cp "$FAKE_PNG" "$out"
'''


def run(case, *, app=True, screen='scr_a', **fake):
    tmp = tempfile.mkdtemp(prefix=f'native-{case}-')
    for name, body in (('adapty', FAKE), ('shoot', SHOOT), ('sips', SIPS), ('npx', '#!/bin/bash\nexit 1\n')):
        p = os.path.join(tmp, name)
        open(p, 'w').write(body); os.chmod(p, 0o755)
    png(os.path.join(tmp, 'img.png'))
    env = {'PATH': f'{tmp}:{os.path.dirname(sys.executable)}:/usr/bin:/bin', 'HOME': tmp, 'TMPDIR': tmp, 'FAKE_STATE': tmp,
           'FAKE_PNG': os.path.join(tmp, 'img.png'), 'ADAPTY': os.path.join(tmp, 'adapty'),
           'SHOOT': os.path.join(tmp, 'shoot'), 'TIMEOUT': '5'}
    if app:
        env.update(APP=APP, FLOW=FLOW)
    env.update({k: v for k, v in fake.items()})
    r = subprocess.run(['bash', SCRIPT, FIXTURE, screen], env=env, capture_output=True, text=True, timeout=60)
    run.sips = os.path.exists(os.path.join(tmp, "sips-calls"))
    calls = open(os.path.join(tmp, 'calls')).read().splitlines() if os.path.exists(os.path.join(tmp, 'calls')) else []
    shoots = os.path.exists(os.path.join(tmp, 'shoots'))
    return r, sum(c.startswith('flows renders create') for c in calls), shoots, r.stdout + r.stderr


def check(name, ok, detail=''):
    print(f'  {"ok  " if ok else "FAIL"}  {name}')
    if not ok:
        fails.append(f'{name}: {detail[:900]}')


r, creates, shot, out = run('nocli', FAKE_NO_RENDERS='1')
check('NOCLI: no flows renders skips with exit 3 and orders nothing',
      r.returncode == 3 and creates == 0 and 'SKIPPED' in out, out)

r, creates, shot, out = run('noflow', app=False)
check('NOFLOW: no APP/FLOW skips with exit 3', r.returncode == 3 and creates == 0 and 'file-only' in out, out)

for code, status in (('flow_native_screenshots_disabled', 403), ('http_404', 404)):
    body = json.dumps({'error': {'status': status, 'code': code, 'error_code': code, 'message': 'x'}})
    r, creates, shot, out = run('off', FAKE_CAPACITY=body)
    check(f'OFF: {code} skips with exit 3 before any preview',
          r.returncode == 3 and creates == 0 and not shot and 'refused the render' in out
          and 'could not compare it with a real device render' in out, out)

body = json.dumps({'error': {'status': 403, 'code': 'edit_rights_required', 'message': 'viewer'}})
r, creates, shot, out = run('viewer', FAKE_CREATE=body)
check('VIEWER: edit_rights_required skips with exit 3', r.returncode == 3 and 'edit rights' in out and 'your sign-in can only view this app' in out, out)

body = json.dumps({'queue': {'blocked': True}, 'estimate': {'total_seconds': 90}, 'platforms': {}})
r, creates, shot, out = run('busy', FAKE_CAPACITY=body)
check('BUSY: a closed queue waits with exit 5 and orders nothing',
      r.returncode == 5 and creates == 0 and 'never edit the config' in out, out)

body = json.dumps({'error': {'status': 429, 'code': 'rate_limited', 'message': 'retry after 30s'}})
r, creates, shot, out = run('limit', FAKE_CREATE=body)
check('LIMIT: a 429 on create waits with exit 5', r.returncode == 5 and 'LIMIT' in out and creates == 1, out)

r, creates, shot, out = run('nopreview', FAKE_NO_PREVIEW='1')
check('NOPREVIEW: a preview that does not draw orders nothing (exit 2)', r.returncode == 2 and creates == 0, out)

body = json.dumps({'error': {'status': 502, 'code': 'http_502',
                             'message': 'The render may have been queued. Do not order it again automatically.'}})
r, creates, shot, out = run('lost', FAKE_CREATE=body)
check('LOST: a lost order is not repeated (exit 6, one create)',
      r.returncode == 6 and creates == 1 and 'Do not order scr_a again' in out, out)

r, creates, shot, out = run('running', FAKE_GET=json.dumps({'id': 'r1', 'status': 'running', 'platforms': {}}))
check('RUNNING: still running prints the RESUME line (exit 5, one create)',
      r.returncode == 5 and creates == 1 and 'RESUME=r1' in out, out)

r, creates, shot, out = run('done')
side = [l[len('LOOK AT: '):] for l in out.splitlines() if l.startswith('LOOK AT: ')]
check('DONE: one side-by-side image, the placeholder line, exit 0',
      r.returncode == 0 and creates == 1 and side and side[0].endswith('-side.png') and os.path.exists(side[0])
      and 'placeholders' in out and 'web preview, iOS, Android' in out
      and 'an earlier preview shot is no reference' in out, out)

get = {'id': 'r1', 'status': 'completed', 'platforms': {
    'ios': {'status': 'captured', 'image_url': 'x', 'sdk_version': '4.6.1', 'error': None, 'warnings': []},
    'android': {'status': 'missing', 'image_url': None, 'sdk_version': '4.6.0',
                'error': {'code': 'unsupported_element', 'message': 'screens[0].elements[3]: lottie'}, 'warnings': []}}}
r, creates, shot, out = run('nobuild', FAKE_GET=json.dumps(get))
check('NOBUILD: names the place, keeps the iOS image, exit 4',
      r.returncode == 4 and 'Does not build: unsupported_element: screens[0].elements[3]' in out
      and 'web preview, iOS.' in out, out)

r, creates, shot, out = run('resume', RESUME='r1')
check('RESUME: reads the same render and orders nothing', r.returncode == 0 and creates == 0, out)

long_id = '.' + 'eJx' + 'a1B2c3D4:' * 24 + 'z' * 3
assert len(long_id) == 223
for label, extra in (('LOCALE=en', {'LOCALE': 'en'}), ('RESUME', {'RESUME': long_id, 'LOCALE': 'en'})):
    r, creates, shot, out = run('longid', screen='scr_AbCd1234', FAKE_CREATE=json.dumps({'id': long_id, 'status': 'queued', 'position': 0}), **extra)
    side = [l[len('LOOK AT: '):] for l in out.splitlines() if l.startswith('LOOK AT: ')]
    check(f'LONGID: a 223-character render ID saves its images ({label})',
          r.returncode == 0 and 'write_failed' not in out and side and side[0].endswith('-side.png'), out)

r, creates, shot, out = run('webp', FAKE_MEDIA='webp')
side = [l[len('LOOK AT: '):] for l in out.splitlines() if l.startswith('LOOK AT: ')]
check('WEBP: WebP images are redrawn as PNG and joined into one image',
      r.returncode == 0 and run.sips and len(side) == 1 and side[0].endswith('-side.png') and os.path.exists(side[0])
      and 'web preview, iOS, Android' in out, out)

r, creates, shot, out = run('webp-raw', FAKE_MEDIA='webp', FAKE_NO_SIPS='1')
side = [l[len('LOOK AT: '):] for l in out.splitlines() if l.startswith('LOOK AT: ')]
check('WEBP: with nothing to redraw them, every image is its own LOOK AT',
      r.returncode == 0 and len(side) == 3 and side[1].endswith('ios.webp') and side[2].endswith('android.webp')
      and 'Open every LOOK AT below' in out, out)

print(f'\n{len(fails)} failed' if fails else '\nall passed')
for f in fails:
    print(' -', f)
sys.exit(1 if fails else 0)
