#!/usr/bin/env python3
"""Calibration for `weigh-config.py`, the load-time weigh run before a save or a publish.

Repo-only. Runs the shipped script as a subprocess. File sizes come from a local HTTP server
this suite starts, so nothing reaches the network.

    FIRES   -- an image file over the threshold, named by its screen, with the WebP fix
            -- an image stored one byte over 1 MiB; a video stored at 5 MiB
            -- an HLS video whose largest version is 5 MiB, weighed by its segments, naming
               both versions and timing the slow link by the smallest
            -- a copy of the default's file that is published again: a video, or an image with
               another preview
            -- a three-sentence summary: what is heavy, what it does, what I can do
    SAYS    -- when a copy has a different preview, removing it changes that preview
    CLIP    -- the weight of a light clip, and of an HLS clip by its largest version; not said
               twice when the clip is heavy; no number when it is unreachable
    SILENT  -- every real export, offline
            -- a config over 1 MB and an image with its own file in three locales: the config's
               own download is the server's to measure, read by `live` after a publish
            -- an image bound in the default locale only, a small file
            -- the default's image copied into another locale, with its preview or without one
            -- one locale with its own file in a light config
            -- an image stored at 700 KB, 900 KB or exactly 1 MiB; a video one byte under 5 MiB
            -- an HLS video whose largest version is one byte under 5 MiB (its playlist is tiny)
    SWAP    -- rebinds every place an old URL is used, id as a string, preview included
            -- refuses an upload result with no url
    WEBP    -- converts a PNG and does not enlarge it
            -- keeps an output over 2.5 MiB with exit 0 and no upload-cap message (save stubbed)

Usage: python3 tests/test-weigh-config.py    # 0 all pass, 1 a case regressed
"""
import base64, glob, http.server, json, os, subprocess, sys, tempfile, threading, zlib, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
from v13 import catalogued, localization  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEIGH = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'weigh-config.py')
FLOW = os.path.join(ROOT, 'tests', 'fixtures', 'onboarding-multilocale.json')
PREVIEW = 'UklGRhQJAABXRUJQVlA4IAgJAAAwSQCdASos' * 60

MIB = 1024 * 1024
SIZES = {'/big.png': 1536 * 1024, '/small.png': 20 * 1024, '/es.png': 20 * 1024,
         '/fr.png': 20 * 1024, '/de.png': 20 * 1024, '/700k.png': 700 * 1024,
         '/900k.png': 900 * 1024, '/edge.png': MIB, '/over.png': MIB + 1,
         '/light.mp4': 640 * 1024, '/under.mp4': 5 * MIB - 1, '/at.mp4': 5 * MIB,
         # HLS versions as the video host serves them: an init segment and media segments
         '/hls/v/1/init.mp4': 3000, '/hls/v/1/seg-1.m4s': 600 * 1024,
         '/hls/v/2/init.mp4': 3000, '/hls/v/2/seg-1.m4s': 2 * MIB - 3000,
         '/hls/v/3/init.mp4': 3000, '/hls/v/3/seg-1.m4s': 3 * MIB,
         '/hls/v/3/seg-2.m4s': 2 * MIB - 3000, '/hls/v/4/init.mp4': 3000,
         '/hls/v/4/seg-1.m4s': 5 * MIB - 3001}
MASTER = '#EXTM3U\n' + ''.join(
    f'#EXT-X-STREAM-INF:BANDWIDTH=1,RESOLUTION={w}x{h}\nv/{n}/media.m3u8\n'
    for n, w, h in ((1, 480, 854), (2, 720, 1280), (3, 1080, 1920)))
PLAYLISTS = {'/hls/master.m3u8': MASTER,
             '/light/master.m3u8': '#EXTM3U\n#EXT-X-STREAM-INF:RESOLUTION=480x854\n'
                                   '../hls/v/1/media.m3u8\n',
             '/under/master.m3u8': '#EXTM3U\n#EXT-X-STREAM-INF:RESOLUTION=480x854\n'
                                   '../hls/v/1/media.m3u8\n#EXT-X-STREAM-INF:RESOLUTION=720x1280'
                                   '\n../hls/v/4/media.m3u8\n'}
for n in (1, 2, 3, 4):
    segs = sorted(k.rsplit('/', 1)[1] for k in SIZES if k.startswith(f'/hls/v/{n}/seg'))
    PLAYLISTS[f'/hls/v/{n}/media.m3u8'] = ('#EXTM3U\n#EXT-X-MAP:URI="init.mp4"\n' + ''.join(
        f'#EXTINF:5.0,\n{x}\n' for x in segs) + '#EXT-X-ENDLIST\n')


class Sized(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.send_response(200 if self.path in SIZES else 404)
        if self.path in SIZES:
            self.send_header('Content-Type', 'video/mp4' if self.path.endswith('.mp4')
                             else 'image/png')
            self.send_header('Content-Length', str(SIZES[self.path]))
        self.end_headers()

    def do_GET(self):
        body = PLAYLISTS.get(self.path, '').encode()
        self.send_response(200 if body else 404)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Sized)
threading.Thread(target=server.serve_forever, daemon=True).start()
HOST = f'http://127.0.0.1:{server.server_address[1]}'

fails = []


def check(name, cond, detail=''):
    print(f'  {"ok   " if cond else "FAIL "} {name}')
    if not cond:
        fails.append(f'{name} {detail}'.strip())


def flow(values, locales=('en',), kind='image'):
    d = json.load(open(FLOW))
    d = localization.resolve(d.get('config', d))   # the read view, so locales can be set inline
    d['locales'] = [{'id': l, 'code': l, 'name': l.upper()} for l in locales]
    d['defaultLocale'] = locales[0]
    s = d['screens'][0]
    s['caption'] = 'Welcome'
    s['elements']['map']['el_900M'] = {
        'id': 'el_900M', 'type': kind, 'states': [],
        'props': {kind: {'_localizable': True, 'values': values},
                  'width': {'type': 'fill'}, 'height': {'type': 'fixed', 'value': 200},
                  'objectFit': 'cover', 'position': {'type': 'relative'}}}
    s['elements']['hierarchy']['children'].append({'id': 'el_900M'})
    return catalogued(d, allow_drops=True)


def img(path, preview=PREVIEW):
    return {'id': '516395', 'url': HOST + path, 'previewValue': preview}


def weigh(doc, *flags):
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, 'c.json')
        json.dump(doc, open(p, 'w'))
        r = subprocess.run([sys.executable, WEIGH, *flags, p], capture_output=True, text=True)
    if r.returncode == 2 or 'Traceback' in r.stderr:
        raise AssertionError(f'weigh-config.py failed to run:\n{r.stdout}\n{r.stderr}')
    return r.returncode, r.stdout


print('weigh-config.py')

for f in sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures*', '*.json'))):
    code, out = weigh(json.load(open(f)), '--offline')
    check(f'SILENT offline on {os.path.relpath(f, ROOT)}', code == 0, out)

code, out = weigh(flow({'en': img('/small.png')}))
check('SILENT on a small default-only image', code == 0, out)

for path in ('/700k.png', '/900k.png', '/edge.png'):
    code, out = weigh(flow({'en': img(path)}))
    check(f'SILENT on an image stored at {SIZES[path]} bytes', code == 0, out)
code, out = weigh(flow({'en': img('/over.png')}))
check('FIRES on an image stored at 1 048 577 bytes', code == 1 and '1.0 MB PNG' in out, out)

video = lambda path: flow({'en': {'videoUrl': HOST + path}}, kind='video')
# both clips are over the 3 MB a user downloads in all, so only the file's own line tells
code, out = weigh(video('/under.mp4'))
check('SILENT on a video one byte under 5 MiB', 'The video on Welcome is a' not in out, out)
code, out = weigh(video('/at.mp4'))
check('FIRES on a video stored at 5 MiB', code == 1 and 'The video on Welcome is a 5.0 MB' in out,
      out)
code, out = weigh(video('/under/master.m3u8'))
check('SILENT on an HLS video whose largest version is one byte under 5 MiB',
      'The video on Welcome is a' not in out, out)
code, out = weigh(video('/hls/master.m3u8'))
check('FIRES on an HLS video whose largest version is 5 MiB, weighed by its segments',
      code == 1 and 'The video on Welcome is a 5.0 MB download at its 1080 px version' in out, out)
check('NAMES the version a slow connection gets', 'its 480 px version, 603 KB' in out, out)
check('TIMES the slow link by the smallest version', 'for about 3 s' in out and 'about 3 s on a slow' in out, out)
check('ASKS for a smaller upload, not a codec', 'about 720 px' in out and 'H.264' not in out, out)

# the clip's own weight, for the reply that adds it: never an exit code, never said twice
CLIP = 'Clip weight, to say in the reply that adds the clip:\n'
code, out = weigh(video('/light.mp4'))
check('CLIP: a light clip is named with its weight, exit 0, no time',
      code == 0 and CLIP + 'The video on Welcome weighs 640 KB on a phone.\n' in out
      and 'slow' not in out, out)
code, out = weigh(video('/light/master.m3u8'))
check('CLIP: an HLS clip weighs its largest version, init segment included',
      code == 0 and 'weighs 603 KB on a phone.' in out, out)
code, out = weigh(video('/at.mp4'))
check('CLIP: a heavy clip the Load time line names is not said twice',
      code == 1 and 'is a 5.0 MB' in out and 'Clip weight' not in out, out)
code, out = weigh(video('/gone/master.m3u8'))
check('CLIP: an unreachable clip gets no number, exit 0',
      code == 0 and 'could not be measured: give the size of the file' in out
      and 'weighs' not in out and 'Not measured' in out, out)
code, out = weigh(flow({'en': img('/small.png')}))
check('CLIP: silent without a clip', 'Clip weight' not in out, out)
code, out = weigh(video('/light.mp4'), '--offline')
check('CLIP: silent offline', code == 0 and 'Clip weight' not in out, out)

code, out = weigh(flow({'en': img('/big.png')}))
check('FIRES on a 1.5 MB image', code == 1 and '1.5 MB PNG' in out, out)
check('NAMES the screen that shows it', 'on Welcome' in out, out)
check('OFFERS the WebP conversion', 'WebP' in out, out)
say = out.split('Say this, as the Load time line:\n')[-1].split('\n')[0]
check('SAYS three sentences: what, what it does, what I can do',
      say.count('. ') + say.endswith('.') == 3 and 'placeholder' in say and 'I can' in say, say)

code, out = weigh(flow({'en': img('/small.png'), 'es': img('/small.png')}, ('en', 'es')))
check('SILENT on the default image copied into another locale', code == 0, out)
bare = {k: v for k, v in img('/small.png').items() if k != 'previewValue'}
code, out = weigh(flow({'en': img('/small.png'), 'es': bare}, ('en', 'es')))
check('SILENT on the saved form, one preview per file', code == 0, out)
code, out = weigh(flow({'en': bare, 'es': img('/small.png')}, ('en', 'es')))
check('SILENT when another locale holds the preview for both', code == 0, out)
code, out = weigh(flow({'en': img('/small.png'), 'es': img('/small.png', PREVIEW[::-1])}, ('en', 'es')))
check('FIRES on an image copy with another preview',
      code == 1 and '1 image' in out and 'in ES' in out, out)
check('SAYS removing the copy changes the preview in the user-facing summary',
      'use the EN preview' in out.split('Details,')[0] and 'nothing on screen' not in out, out)
unordered = {'en': bare, 'es': img('/small.png', PREVIEW[::-1]), 'fr': img('/small.png')}
code, out = weigh(flow(unordered, ('en', 'fr', 'es')))
check('FIRES only on ES: FR supplies the shared preview in declared order, not JSON key order',
      code == 1 and 'in ES' in out and 'in FR' not in out, out)
undeclared = flow(unordered, ('en', 'fr', 'es'))
undeclared['localization']['locales'].pop()
code, out = weigh(undeclared)
check('SILENT on a different preview under an undeclared locale', code == 0, out)
clip = {'videoUrl': HOST + '/light.mp4', 'previewUrl': HOST + '/small.png', 'previewValue': PREVIEW}
code, out = weigh(flow({'en': clip, 'es': dict(clip)}, ('en', 'es'), kind='video'))
check('FIRES on a copied video, and calls it a video',
      code == 1 and '1 video' in out and 'in ES' in out and 'remove the repeated' in out, out)
other_poster = dict(clip, previewUrl=HOST + '/es.png')
code, out = weigh(flow({'en': clip, 'es': other_poster}, ('en', 'es'), kind='video'))
check('SAYS removing a video copy replaces its different poster',
      code == 1 and 'use the EN preview' in out.split('Details,')[0], out)

code, out = weigh(flow({'en': img('/small.png'), 'es': img('/es.png')}, ('en', 'es')))
check('SILENT on one locale with its own file in a light config', code == 0, out)

# The config's own download is the server's to measure (`live`): the weigh never estimates it.
locs = ('en', 'es', 'fr', 'de')
code, out = weigh(flow({l: img('/small.png' if l == 'en' else f'/{l}.png') for l in locs}, locs))
check('SILENT on an image with its own small file in three locales', code == 0, out)

heavy = flow({'en': img('/small.png', PREVIEW * 600)})
code, out = weigh(heavy, '--offline')
check('SILENT on a config over 1 MB (the server measures it at the publish)', code == 0, out)

with tempfile.TemporaryDirectory() as tmp:
    doc = flow({'en': img('/big.png'), 'es': img('/big.png')}, ('en', 'es'))
    cfg, up, bad = (os.path.join(tmp, n) for n in ('c.json', 'up.json', 'bad.json'))
    json.dump({'config': doc}, open(cfg, 'w'))
    json.dump({'id': 777, 'url': 'https://public-media.adapty.io/x/big.webp',
               'preview_base64': 'UklGRnew'}, open(up, 'w'))
    json.dump({'id': 777}, open(bad, 'w'))
    r = subprocess.run([sys.executable, WEIGH, 'swap', cfg, HOST + '/big.png', up],
                       capture_output=True, text=True)
    swapped = json.load(open(cfg))['config']['localization']['content']
    vals = [v for e in swapped.values() if e.get('kind') == 'image' for v in e['values'].values()]
    check('SWAP rebinds both locales', r.returncode == 0 and 'rebound 2' in r.stdout, r.stdout)
    check('SWAP writes the id as a string with the preview',
          all(v == {'id': '777', 'url': 'https://public-media.adapty.io/x/big.webp',
                    'previewValue': 'UklGRnew'} for v in vals), vals)
    r = subprocess.run([sys.executable, WEIGH, 'swap', cfg, 'https://x/old.png', bad],
                       capture_output=True, text=True)
    check('SWAP refuses an upload result with no url', r.returncode != 0, r.stdout)

    # a 64x32 opaque PNG, written by hand so the suite needs no image library
    raw = b''.join(b'\x00' + bytes([200, 40, 90]) * 64 for _ in range(32))
    chunk = lambda t, d: (struct.pack('>I', len(d)) + t + d +
                          struct.pack('>I', zlib.crc32(t + d) & 0xffffffff))
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 64, 32, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))
    src, dst = os.path.join(tmp, 'a.png'), os.path.join(tmp, 'a.webp')
    open(src, 'wb').write(png)
    r = subprocess.run([sys.executable, WEIGH, 'webp', src, dst], capture_output=True, text=True)
    head = open(dst, 'rb').read(30) if os.path.exists(dst) else b''
    check('WEBP writes a WebP file', r.returncode == 0 and head[8:12] == b'WEBP', r.stdout + r.stderr)
    width = struct.unpack('<H', head[26:28])[0] & 0x3fff if head[12:16] == b'VP8 ' else None
    check('WEBP does not enlarge a small image', width in (None, 64), width)

    # the image save stubbed (a stand-in Pillow) to write 2 700 000 bytes, over 2.5 MiB
    stub = '''
import runpy, sys, types
class Im:
    width, height = 4000, 3000
    def resize(self, wh):
        self.width, self.height = wh
        return self
    def save(self, dst, *a, **k):
        open(dst, 'wb').write(b'RIFF' + bytes(2700000 - 4))
pil, image, ops = (types.ModuleType(n) for n in ('PIL', 'PIL.Image', 'PIL.ImageOps'))
image.open = lambda p: Im()
ops.exif_transpose = lambda im: im
pil.Image, pil.ImageOps = image, ops
sys.modules.update({'PIL': pil, 'PIL.Image': image, 'PIL.ImageOps': ops})
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name='__main__')
'''
    big = os.path.join(tmp, 'big.webp')
    r = subprocess.run([sys.executable, '-c', stub, WEIGH, 'webp', src, big],
                       capture_output=True, text=True)
    kept = os.path.getsize(big) if os.path.exists(big) else None
    check('WEBP keeps an output over 2.5 MiB, exit 0, no upload-cap message',
          r.returncode == 0 and kept == 2700000 and '2.5 MB' not in r.stdout + r.stderr,
          (r.returncode, kept, r.stdout + r.stderr))

# --- live: the size the server measured at the publish (`flows versions list --json`) ---
# The shape of a published 5-language flow's answer: 905 221 bytes gzip, 377 655 in one language.
def _live(rows, raw=None):
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, 'versions.json')
        open(p, 'w').write(raw if raw is not None else json.dumps({'data': rows, 'meta': {}}))
        r = subprocess.run([sys.executable, WEIGH, 'live', p], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def _size(heavy=True, gzip=905_221, locales=5, one=377_655, one_heavy=False):
    return {'is_heavy': heavy, 'gzip_bytes': gzip, 'brotli_bytes': 461_372, 'raw_bytes': 1_196_369,
            'images': {'gzip_bytes': 902_835}, 'texts': {'gzip_bytes': 0},
            'heaviest_images': [{'asset_id': 'hero_image', 'bytes': 579_620, 'copies': 5}],
            'locales_count': locales, 'single_locale': None if one is None else {
                'locale': 'de', 'is_heavy': one_heavy, 'gzip_bytes': one, 'brotli_bytes': 1, 'raw_bytes': 1}}


code, out = _live([{'state': 'draft', 'config_size': None}, {'state': 'live', 'config_size': _size()}])
check('LIVE fires on a heavy live version with the line to relay', code == 1 and
      'People download 884 KB on Android before the first screen shows, so it opens late. '
      'On Adapty SDK 4.6 and later it loads 369 KB. Updating the SDK in your app fixes it' in out, out)
check('LIVE names what weighs most and the fix, under Details', 'Details, only if the user asks:' in out
      and '- What weighs most: images' in out, out)
code, out = _live([{'state': 'live', 'config_size': _size(one=528_384, one_heavy=True)}])
check('LIVE: heavy with one language too says "also heavy" and offers no SDK update',
      'loads 516 KB, also heavy.' in out and 'updating the SDK' not in out, out)
code, out = _live([{'state': 'live', 'config_size': _size(locales=1)}])
check('LIVE leaves the SDK 4.6+ download out for one language', code == 1 and 'SDK 4.6' not in out, out)
code, out = _live([{'state': 'live', 'config_size': _size(gzip=6_710_886, one=None)}])
check('LIVE writes MB as the Flow Builder does', '6.4 MB on Android' in out, out)
code, out = _live([{'state': 'live', 'config_size': _size(gzip=526_848, one=None)}])
check('LIVE rounds halves up, as the Flow Builder does (514.5 KB -> 515 KB)', '515 KB on Android' in out, out)
code, out = _live([{'state': 'live', 'config_size': dict(_size(one=None), images={'gzip_bytes': 50_000},
                                                         texts={'gzip_bytes': 800_000})}])
check('LIVE follows the heaviest part: texts', 'What weighs most: texts' in out
      and 'delete the languages you do not need' in out.lower(), out)
code, out = _live([{'state': 'live', 'config_size': dict(_size(one=None), heaviest_images=[{'copies': 1}])}])
check('LIVE: one copy of each image -> smaller or fewer images',
      'smaller images or fewer of them' in out, out)
code, out = _live([{'state': 'live', 'config_size': _size(heavy=False, gzip=1_200_000)}])
check('LIVE follows the server: light at 1.2 MB is silent (exit 0)', code == 0 and 'Say this' not in out, out)
code, out = _live([{'state': 'live', 'config_size': _size(gzip=100_000)}])
check('LIVE follows the server: heavy at 100 KB fires', code == 1 and '98 KB on Android' in out, out)
code, out = _live([{'state': 'live', 'config_size': _size(heavy=False)}, {'state': 'previous', 'config_size': _size()}])
check('LIVE reads only the live row, not a heavy older one', code == 0, out)
for rows in ([], [{'state': 'draft', 'config_size': None}], [{'state': 'live', 'config_size': None}]):
    code, out = _live(rows)
    check(f'LIVE says not measured, exit 0: {rows}', code == 0 and 'not measured' in out, out)
code, out = _live(None, raw=json.dumps([{'state': 'live', 'config_size': _size()}]))
check('LIVE reads a bare list of rows too', code == 1, out)
for raw in ('', 'not json', '5', json.dumps({'error': {'status_code': 403}})):
    code, out = _live(None, raw=raw)
    check(f'LIVE: a failed read ({raw[:10]!r}) is not measured, exit 0, no traceback',
          code == 0 and 'not measured' in out and 'Traceback' not in out, out)
r = subprocess.run([sys.executable, WEIGH, 'live', '/nonexistent/versions.json'], capture_output=True, text=True)
check('LIVE exits 2 on a missing file', r.returncode == 2, r.stdout + r.stderr)

server.shutdown()
print(f'\n{"FAILED: " + str(len(fails)) if fails else "all passed"}')
sys.exit(1 if fails else 0)
