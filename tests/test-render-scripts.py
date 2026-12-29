#!/usr/bin/env python3
"""Offline checks for the render scripts: `shoot.sh`, `preview-with-playwright.mjs`, `montage.py`.

Repo-only. Runs the shipped scripts as subprocesses and never touches the network: `shoot.sh` gets
a stand-in browser, a stand-in `adapty` and a local HTTP server for its host probe; the
Playwright helpers run on a page built with `setContent`, and only when Playwright and a
Chromium-based browser are installed (skipped otherwise).

    montage     -o/--out anywhere and --gutter=N work; a bad flag prints the argument order
    locale      --locale makes that language the default and only one; a value it lacks falls
                back to the old default's (the empty-image report); unknown code and a
                non-catalog config fail with exit 2 and say why; --no-previews strips them;
                --save-config keeps the input's shape (envelope or bare); --preview-values lays
                samples over the config's own map in the copy only, takes the config's own wrapper,
                and refuses a non-scalar sample or two payment modes on one product
    SAMPLES     shoot.sh passes them to both routes, signs the outputs with them, leaves no copy
                holding them beside the outputs, and refuses a path that is not a file
    shoot.sh    an output folder whose path has spaces still gets its strip
    shoot.sh    a browser that exits without a file is reported with what it said, at once and
                without the 60 s retry; every screen prints progress; TIME_LIMIT stops the run and
                names what was not rendered; a stopped run keeps and names what it finished;
                a render script that dies without a word is named with its exit code
    in-page     overlays beside the screen are hidden and named, the screen's own docked layer is
                not; the scroller is found only when it is at least half the screen

Usage: python3 tests/test-render-scripts.py      # 0 all pass, 1 a case regressed
"""
import copy, glob, http.server, json, os, shutil, signal, struct, subprocess, sys, tempfile, threading, time, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# RENDER_REF points the suite at a mutated copy of references/, to confirm each check can fail.
REF = os.environ.get('RENDER_REF') or os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
SHOOT = os.path.join(REF, 'shoot.sh')
PW = os.path.join(REF, 'preview-with-playwright.mjs')
MONTAGE = os.path.join(REF, 'montage.py')
FIX = os.path.join(ROOT, 'tests', 'fixtures')

fails = []


def check(name, ok, detail=''):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if not ok:
        fails.append(f'{name}: {detail}'.strip())


def png(path, w=120, h=200, ink=lambda x, y: 10 <= x < 110 and 20 <= y < 180):
    """A small RGB PNG; the default draws one large block, which passes `--sanity`."""
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw += bytes((20, 20, 20) if ink(x, y) else (250, 250, 250))

    def chunk(t, b):
        return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
    with open(path, 'wb') as fh:
        fh.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                 + chunk(b'IDAT', zlib.compress(bytes(raw))) + chunk(b'IEND', b''))


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def load(name):
    with open(os.path.join(FIX, name), encoding='utf-8') as fh:
        return json.load(fh)


def flow_of(doc):
    return doc['config'] if isinstance(doc.get('config'), dict) else doc.get('flow', doc)


tmp = tempfile.mkdtemp(prefix='render-scripts-')
try:
    # ---------------------------------------------------------------- montage
    print('montage.py')
    a, b = os.path.join(tmp, 'a.png'), os.path.join(tmp, 'b.png')
    png(a); png(b)
    m = lambda k: os.path.join(tmp, f'm{k}.png')
    for k, (label, argv) in enumerate([('-o first', ['-o', m(1), a, b]), ('--out last', [a, b, '--out', m(2)]),
                                       ('--out=', ['--out=' + m(3), a, b]),
                                       ('--gutter=0 positional', ['--gutter=0', m(4), a, b]),
                                       ('--gutter 0 after the inputs', [m(5), a, b, '--gutter', '0'])], 1):
        r = run([sys.executable, MONTAGE, *argv])
        check(f'montage accepts {label}', r.returncode == 0 and os.path.getsize(m(k)) > 0, r.stderr)
    r = run([sys.executable, MONTAGE, '--output-file', 'x.png', a])
    check('montage: a bad flag prints the argument order',
          r.returncode == 2 and 'usage:' in r.stderr and 'the first path is the output' in r.stderr, r.stderr)
    r = run([sys.executable, MONTAGE, '--help'])
    check('montage --help exits 0 with the usage', r.returncode == 0 and '-o/--out' in r.stdout, r.stdout[:200])
    r = run([sys.executable, MONTAGE, a, b])
    check('montage still refuses to overwrite an input', r.returncode == 2 and 'not a strip' in r.stderr, r.stderr)

    # ---------------------------------------------------------------- the config copies (no browser)
    print('preview-with-playwright.mjs, config copies')
    node = shutil.which('node')
    if not node:
        print('  skip  node is not installed')
    else:
        def save(src_doc, *opts, name='in.json'):
            src = os.path.join(tmp, name)
            with open(src, 'w', encoding='utf-8') as fh:
                json.dump(src_doc, fh)
            dst = os.path.join(tmp, 'out-' + name)
            r = run([node, PW, '--config', src, *opts, '--save-config', dst])
            got = json.load(open(dst, encoding='utf-8')) if r.returncode == 0 else None
            return r, got

        multi = load('onboarding-multilocale.json')
        r, got = save(multi, '--locale', 'sr')
        lz = flow_of(got)['localization'] if got else {}
        src_lz = flow_of(multi)['localization']
        only_sr = all(set(v['values']) <= {'sr'} for v in lz.get('content', {}).values())
        same = all(lz['content'][k]['values'].get('sr') == v['values'].get('sr')
                   for k, v in src_lz['content'].items()) if got else False
        check('--locale sr: sr is the default and only locale',
              r.returncode == 0 and lz.get('defaultLocale') == 'sr' and [l['code'] for l in lz['locales']] == ['sr'],
              r.stderr)
        check('--locale sr: every value is the sr value, nothing else kept', only_sr and same)

        # The report: a copy with another default drew images stored only under the first language
        # as empty. Two locales, de with texts only.
        vpn = load('vpn-timer-draft.json')
        two = copy.deepcopy(vpn)
        tl = flow_of(two)['localization']
        tl['locales'].append({'id': 'de', 'code': 'de', 'name': 'German'})
        for item in tl['content'].values():
            if item['kind'] != 'image' and 'en' in item['values']:
                item['values']['de'] = item['values']['en']
        n_images = sum(1 for v in tl['content'].values() if v['kind'] == 'image')
        r, got = save(two, '--locale', 'de', name='two.json')
        gl = flow_of(got)['localization'] if got else {}
        filled = all(gl['content'][k]['values'].get('de') == v['values'].get('en')
                     for k, v in tl['content'].items() if v['kind'] == 'image') if got else False
        check('--locale de: an image only in en shows the en image', r.returncode == 0 and n_images > 0 and filled, r.stderr)
        check('--locale de: says how many values fell back', f'{n_images} images' in r.stderr and 'en value' in r.stderr, r.stderr)

        r, _ = save(multi, '--locale', 'xx', name='bad.json')
        check('--locale unknown: exit 2 and lists the codes', r.returncode == 2 and 'sr-Latn' in r.stderr, r.stderr)
        r, _ = save(load('onboarding-custom-actions.json'), '--locale', 'en', name='old.json')
        check('--locale on a config too old to convert (v10): exit 2, names the device preview',
              r.returncode == 2 and 'schemaVersion 10' in r.stderr
              and 'mobile-preview.mjs' in r.stderr, r.stderr)
        v12 = copy.deepcopy(load('onboarding-custom-actions.json'))
        flow_of(v12)['schemaVersion'] = 12
        r, _ = save(v12, '--locale', 'en', name='v12.json')
        check('--locale on a v12 config with no catalog: exit 2, names localization.py catalog',
              r.returncode == 2 and 'schemaVersion below 13' in r.stderr
              and 'localization.py catalog' in r.stderr, r.stderr)

        quiz = load('onboarding-custom-actions.json')
        assert 'previewValue' in json.dumps(quiz), 'fixture lost its previews; pick another'
        r, got = save(quiz, '--no-previews', name='quiz.json')
        check('--no-previews strips every previewValue, keeps a bare config bare',
              r.returncode == 0 and 'previewValue' not in json.dumps(got) and 'screens' in got, r.stderr)
        # --appearance dark: the page draws `light` only, so the copy puts each `dark` in its place.
        themed = copy.deepcopy(flow_of(load('onboarding-quiz-paywall.json')))
        cols = themed['theme']['colors']
        cols.append({'id': 'only_light', 'name': 'only light', 'light': {'hex': '#123456'}})
        n_dark = sum(1 for c in cols if c.get('dark') is not None)
        r, got = save(themed, '--appearance', 'dark', name='dark.json')
        gc = {c['id']: c for c in (got or {}).get('theme', {}).get('colors', [])}
        check('--appearance dark: every colour with a dark version shows it as light',
              r.returncode == 0 and n_dark > 0
              and all(gc[c['id']]['light'] == c['dark'] for c in cols if c.get('dark') is not None)
              and f'{n_dark} theme colours' in r.stderr, r.stderr)
        check('--appearance dark: a colour with no dark version keeps its light one',
              gc.get('only_light', {}).get('light') == {'hex': '#123456'})
        check('--appearance dark: the config file is unchanged',
              json.load(open(os.path.join(tmp, 'dark.json'), encoding='utf-8')) == themed)
        # An image or video with a dark file shows that file in the dark copy; one without keeps its own.
        media = copy.deepcopy(themed)
        mp = media['screens'][0]['elements']['map']
        mp['img_dark'] = {'id': 'img_dark', 'type': 'image',
                          'props': {'image': {'_lid': 'lc_light'}, 'imageDark': {'_lid': 'lc_dark'}}}
        mp['vid_dark'] = {'id': 'vid_dark', 'type': 'video',
                          'props': {'video': {'_lid': 'lc_v'}, 'videoDark': {'_lid': 'lc_v_dark'}}}
        mp['img_light'] = {'id': 'img_light', 'type': 'image', 'props': {'image': {'_lid': 'lc_only'}}}
        r, got = save(media, '--appearance', 'dark', name='dark-media.json')
        gm = ((got or {}).get('screens') or [{}])[0].get('elements', {}).get('map', {})
        check('--appearance dark: an image and a video with a dark file show it',
              r.returncode == 0 and gm.get('img_dark', {}).get('props', {}).get('image') == {'_lid': 'lc_dark'}
              and gm.get('vid_dark', {}).get('props', {}).get('video') == {'_lid': 'lc_v_dark'}
              and '2 image or video files for dark mode' in r.stderr, r.stderr)
        check('--appearance dark: an image with no dark file keeps its own',
              gm.get('img_light', {}).get('props', {}).get('image') == {'_lid': 'lc_only'})
        r, _ = save(themed, '--appearance', 'dim', name='dim.json')
        check('--appearance takes light or dark only: exit 2', r.returncode == 2 and 'light or dark' in r.stderr,
              r.stderr)
        # --settled: the page draws the first frame, so an On Appear reveal's target renders hidden.
        appear = copy.deepcopy(flow_of(load('onboarding-quiz-paywall.json')))
        scr = appear['screens'][0]
        ids = [i for i, e in scr['elements']['map'].items() if e.get('type') == 'text'][:3]
        assert len(ids) == 3, 'fixture has fewer than three texts on its first screen; pick another'
        m = scr['elements']['map']
        m[ids[0]].setdefault('props', {})['visibility'] = {'type': 'hidden'}
        m[ids[2]].setdefault('props', {})['visibility'] = {'type': 'conditional', 'condition': {'op': 'x'}}
        host = m[ids[1]]
        host.setdefault('interactions', []).append({'id': 'int_appear_t', 'trigger': 'screen-appear', 'actions': [
            {'id': 'act_show_t', 'type': 'showElement', 'payload': {'elements': [ids[0], ids[2]]}},
            {'id': 'act_hide_t', 'type': 'hideElement', 'payload': {'elements': [ids[1]]}}]})
        r, got = save(appear, '--settled', name='settled.json')
        gm = got['screens'][0]['elements']['map'] if got else {}
        check('--settled: an element On Appear shows draws shown',
              r.returncode == 0 and gm.get(ids[0], {}).get('props', {}).get('visibility') == {'type': 'visible'}, r.stderr)
        check('--settled: an element On Appear hides draws hidden',
              gm.get(ids[1], {}).get('props', {}).get('visibility') == {'type': 'hidden'})
        check('--settled: a conditional visibility is left to its condition',
              gm.get(ids[2], {}).get('props', {}).get('visibility', {}).get('type') == 'conditional')
        check('--settled: says how many it changed', '2 elements' in r.stderr, r.stderr)
        check('--settled: the config file is unchanged',
              json.load(open(os.path.join(tmp, 'settled.json'), encoding='utf-8')) == appear)
        env = {'config': flow_of(multi), 'remote_configs': [], 'id': 'x'}
        r, got = save(env, '--locale', 'en', name='env.json')
        check('--save-config keeps an envelope an envelope',
              r.returncode == 0 and isinstance(got.get('config'), dict) and got.get('id') == 'x', r.stderr)
        # --preview-values: samples laid over the config's own map, in the copy only.
        own = dict(flow_of(multi), previewValues={'name.value': 'Ann', 'sdk.version': '4.2'})
        samples_path = os.path.join(tmp, 'samples.json')
        with open(samples_path, 'w', encoding='utf-8') as fh:
            json.dump({'sdk.version': '4.5', 'p1.prod_price': '$59.99', 'p1.is_free_trial': True}, fh)
        r, got = save(own, '--preview-values', samples_path, name='own.json')
        pv = (got or {}).get('previewValues') or {}
        check('--preview-values lays samples over the own map: a sample wins, other own keys stay',
              r.returncode == 0 and pv == {'name.value': 'Ann', 'sdk.version': '4.5', 'p1.prod_price': '$59.99',
                                           'p1.is_free_trial': True} and 'sample value' in r.stderr, r.stderr)
        check('--preview-values leaves the config file as it was',
              json.load(open(os.path.join(tmp, 'own.json'), encoding='utf-8')).get('previewValues')
              == {'name.value': 'Ann', 'sdk.version': '4.2'})
        with open(samples_path, 'w', encoding='utf-8') as fh:
            json.dump({'p1.prod_price': {'amount': 59.99}}, fh)
        r, _ = save(own, '--preview-values', samples_path, name='own2.json')
        check('--preview-values refuses a sample that is not a string, number or boolean: exit 2, names it',
              r.returncode == 2 and 'p1.prod_price' in r.stderr, r.stderr)
        with open(samples_path, 'w', encoding='utf-8') as fh:
            json.dump(['$59.99'], fh)
        r, _ = save(own, '--preview-values', samples_path, name='own3.json')
        check('--preview-values refuses a file that is not one object: exit 2', r.returncode == 2, r.stderr)
        with open(samples_path, 'w', encoding='utf-8') as fh:
            json.dump({'p1.is_free_trial': True, 'p1.is_pay_up_front': True, 'p2.is_free_trial': True}, fh)
        r, _ = save(own, '--preview-values', samples_path, name='own4.json')
        check('--preview-values refuses two payment modes on one product: exit 2, names the product',
              r.returncode == 2 and 'p1 has is_free_trial and is_pay_up_front' in r.stderr and 'p2' not in r.stderr,
              r.stderr)
        with open(samples_path, 'w', encoding='utf-8') as fh:
            json.dump({'previewValues': {'p1.prod_price': '$9.99'}}, fh)
        r, got = save(own, '--preview-values', samples_path, name='own5.json')
        check('--preview-values takes the config\'s own wrapper {"previewValues": {...}} as the map',
              r.returncode == 0 and (got or {}).get('previewValues', {}).get('p1.prod_price') == '$9.99', r.stderr)
        # system.region / system.language: constants in place of the operand, never in the map.
        loc = dict(flow_of(multi), screens=[{'id': 's', 'cond': {'type': '==', 'left': {'type': 'var',
                   'variableId': 'system.region'}, 'right': {'type': 'const', 'value': 'US'}},
                   'lang': {'type': 'var', 'variableId': 'system.language'}}])
        with open(samples_path, 'w', encoding='utf-8') as fh:
            json.dump({'system.region': 'DE', 'system.language': None, 'p1.prod_price': '$9.99'}, fh)
        r, got = save(loc, '--preview-values', samples_path, name='loc.json')
        scr = ((got or {}).get('screens') or [{}])[0]
        check('--preview-values: a region sample replaces the operand, null previews a phone with none, '
              'neither enters previewValues',
              r.returncode == 0 and scr.get('cond', {}).get('left') == {'type': 'const', 'value': 'DE'}
              and scr.get('lang') == {'type': 'const', 'value': None}
              and 'system.region' not in (got.get('previewValues') or {})
              and got['previewValues'].get('p1.prod_price') == '$9.99', r.stderr)
        declared = dict(loc, variables=list(loc.get('variables') or []) + [{'id': 'system.region', 'type': 'string'}])
        r, got = save(declared, '--preview-values', samples_path, name='loc2.json')
        check('--preview-values: a declared variable with the region id keeps its operand',
              r.returncode == 0 and ((got or {}).get('screens') or [{}])[0].get('cond', {}).get('left', {}).get('type') == 'var',
              r.stderr)
        for bad, why in (('us', 'lower case'), ('USA', 'three letters')):
            with open(samples_path, 'w', encoding='utf-8') as fh:
                json.dump({'system.region': bad}, fh)
            r, _ = save(loc, '--preview-values', samples_path, name='loc3.json')
            check(f'--preview-values refuses a region sample in {why}: exit 2, names the shape',
                  r.returncode == 2 and 'two upper-case letters' in r.stderr, r.stderr)
        with open(samples_path, 'w', encoding='utf-8') as fh:
            json.dump({'system.language': 'iw'}, fh)
        r, _ = save(loc, '--preview-values', samples_path, name='loc4.json')
        check('--preview-values refuses a legacy language code and names the current one',
              r.returncode == 2 and '"he"' in r.stderr, r.stderr)
        # A sample keyed by a formula's id: the formula becomes a plain variable holding it, in the copy.
        fdoc = dict(flow_of(multi), variables=[
            {'id': 'var_w', 'name': 'per_week', 'valueType': 'formula', 'expression': 'round({{g.selectedProduct.prod_price}} / 52, 2)'},
            {'id': 'var_end', 'name': 'trial_end', 'valueType': 'formula', 'expression': 'addOfferDuration(today(), {{g.selectedProduct}})', 'dateFormat': 'month-day'},
            {'id': 'var_keep', 'name': 'keep', 'valueType': 'formula', 'expression': 'round(2, 0)'}])
        with open(samples_path, 'w', encoding='utf-8') as fh:
            json.dump({'var_w': 1.15, 'var_end': 'December 14', 'p1.prod_price': '$59.99'}, fh)
        r, got = save(fdoc, '--preview-values', samples_path, name='f.json')
        vs = {v['id']: v for v in (got or {}).get('variables') or []}
        check('--preview-values: a formula sample turns that formula into a plain variable, the rest stay',
              r.returncode == 0
              and vs.get('var_w') == {'id': 'var_w', 'name': 'per_week', 'valueType': 'number', 'value': 1.15}
              and vs.get('var_end') == {'id': 'var_end', 'name': 'trial_end', 'valueType': 'string', 'value': 'December 14'}
              and vs.get('var_keep', {}).get('valueType') == 'formula'
              and 'var_w' not in got.get('previewValues', {}) and got['previewValues'].get('p1.prod_price') == '$59.99'
              and json.load(open(os.path.join(tmp, 'f.json'), encoding='utf-8'))['variables'][0]['valueType'] == 'formula',
              r.stderr)
        with open(samples_path, 'w', encoding='utf-8') as fh:
            json.dump({'var_w': True}, fh)
        r, _ = save(fdoc, '--preview-values', samples_path, name='f2.json')
        check('--preview-values refuses a boolean sample for a formula: exit 2, names it',
              r.returncode == 2 and 'var_w' in r.stderr, r.stderr)
        r = run([node, PW, '--config', os.path.join(tmp, 'env.json'), '--screen', 'a', '--screen', 'b',
                 '--out', os.path.join(tmp, 'x.png')])
        check('several screens without {screen} in --out: exit 2 before any browser',
              r.returncode == 2 and '{screen}' in r.stderr, r.stderr)

    # ---------------------------------------------------------------- shoot.sh with a stand-in browser
    print('shoot.sh, offline')

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Quiet)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]

    bin_dir = os.path.join(tmp, 'bin')
    os.makedirs(bin_dir)
    adapty = os.path.join(bin_dir, 'adapty')
    with open(adapty, 'w') as fh:   # prints a short preview URL naming the screen
        fh.write('#!/bin/bash\nscreen=default\nwhile [ $# -gt 0 ]; do [ "$1" = --screen ] && screen=$2; shift; done\n'
                 f'echo "http://127.0.0.1:{port}/flow-preview?screen=$screen#config=x"\n')
    drawn = os.path.join(tmp, 'drawn.png')
    png(drawn, 430, 900, lambda x, y: 20 <= x < 410 and (100 <= y < 300 or 600 <= y < 860))

    def browser(name, body):
        path = os.path.join(bin_dir, name)
        with open(path, 'w') as fh:
            fh.write('#!/bin/bash\nshot=""; for a in "$@"; do case "$a" in --screenshot=*) shot="${a#--screenshot=}";; esac; done\n'
                     'url="${@: -1}"\n' + body)
        os.chmod(path, 0o755)
        return path
    os.chmod(adapty, 0o755)
    ok_browser = browser('ok-browser', f'sleep 0.3; cp "{drawn}" "$shot"\n')
    dead_browser = browser('dead-browser', 'echo "[0101/000000.000:FATAL:zygote_host_impl_linux.cc] Running as root without --no-sandbox is not supported." >&2\nexit 1\n')
    slow_b = browser('slow-on-b', f'case "$url" in *screen=scr_b*) sleep 60;; esac; cp "{drawn}" "$shot"\n')
    late_browser = browser('late-browser', f'sleep 3; cp "{drawn}" "$shot"\n')

    cfg = os.path.join(tmp, 'cfg.json')
    shutil.copy(os.path.join(FIX, 'reviews-carousel.json'), cfg)

    def shoot(browser_path, screens, extra=None, **kw):
        out = tempfile.mkdtemp(dir=tmp)
        env = {**os.environ, 'PLAYWRIGHT': '0', 'CHROME': browser_path, 'ADAPTY': adapty, 'OUT': out,
               **(extra or {})}
        return out, subprocess.Popen(['bash', SHOOT, cfg, *screens], stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, env=env, **kw)

    t0 = time.time()
    out, p = shoot(ok_browser, ['scr_a', 'scr_b', 'scr_c'])
    text = p.communicate(timeout=120)[0]
    check('three screens: progress for each, rendered, one strip',
          p.returncode == 0 and all(f'[{i}/3]' in text for i in (1, 2, 3)) and text.count('   rendered ') == 3
          and 'strip-' in text, text)
    look = [ln for ln in text.splitlines() if ln.startswith('LOOK AT: ')]
    check('the LOOK AT line holds the strip path and nothing after it',
          len(look) == 1 and look[0].endswith('.png')
          and os.path.isfile(look[0][len('LOOK AT: '):]), text)

    # A blocker answering for the host (a sandbox's or a proxy's 403): the probe stops the run
    # before the browser screenshots the blocker's page into a valid PNG.
    class Deny(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(403); self.send_header('Content-Length', '0'); self.end_headers()
        def log_message(self, *a): pass
    deny = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Deny)
    threading.Thread(target=deny.serve_forever, daemon=True).start()
    deny_adapty = os.path.join(bin_dir, 'adapty-denied')
    with open(deny_adapty, 'w') as fh:
        fh.write(f'#!/bin/bash\necho "http://127.0.0.1:{deny.server_address[1]}/flow-preview?screen=x#config=x"\n')
    os.chmod(deny_adapty, 0o755)
    out, p = shoot(ok_browser, ['scr_a'], {'ADAPTY': deny_adapty})
    text = p.communicate(timeout=60)[0]
    check('a 403 from a blocker: named as an unreachable host, nothing rendered',
          p.returncode == 1 and 'unreachable from here (HTTP 403)' in text
          and not glob.glob(os.path.join(out, '*.png')), text)
    deny.shutdown()

    spaced = os.path.join(tmp, 'My Flows', 'out dir')
    os.makedirs(spaced)
    _, p = shoot(ok_browser, ['scr_a', 'scr_b'], {'OUT': spaced})
    text = p.communicate(timeout=120)[0]
    strips = [f for f in os.listdir(spaced) if f.startswith('strip-')]
    check('a folder path with spaces: both renders listed whole, and the strip is made',
          p.returncode == 0 and len(strips) == 1 and 'No such file' not in text
          and text.count(f'-> {spaced}/shot-') == 2, text)

    t0 = time.time()
    out, p = shoot(dead_browser, ['scr_a', 'scr_b'])
    text = p.communicate(timeout=120)[0]
    took = time.time() - t0
    check('a browser that exits without a file: says what it said, no 60 s retry, stops the batch',
          p.returncode == 1 and 'exited without a screenshot' in text and 'no-sandbox' in text
          and 'retrying' not in text and '[2/2]' not in text and took < 20, f'{took:.0f}s\n{text}')

    # No browser that can run here: the links the CLI gives, one a screen, for the user to open.
    out, p = shoot(os.path.join(bin_dir, 'no-such-browser'), ['scr_a', 'scr_b'])
    text = p.communicate(timeout=60)[0]
    check('no browser: prints a preview link for every screen to hand to the user, renders nothing',
          p.returncode == 2 and 'screen=scr_a' in text and 'screen=scr_b' in text
          and not glob.glob(os.path.join(out, '*.png')), text)

    # The file-input route, killed with nothing written and nothing said (a crash or an OOM kill):
    # shoot.sh must say it failed and with which code, never exit 1 in silence.
    fake_pw = os.path.join(tmp, 'fake-pw')
    os.makedirs(os.path.join(fake_pw, 'node_modules', 'playwright-core'))
    node_dir = os.path.join(tmp, 'killed-node')
    os.makedirs(node_dir)
    def silent_node(code):
        with open(os.path.join(node_dir, 'node'), 'w') as fh:
            fh.write(f'#!/bin/bash\nexit {code}\n')
        os.chmod(os.path.join(node_dir, 'node'), 0o755)
        out, p = shoot(ok_browser, ['scr_a'], {'PLAYWRIGHT': '1', 'PW_DIR': fake_pw,
                                               'PATH': node_dir + os.pathsep + os.environ['PATH']})
        return p, p.communicate(timeout=120)[0]
    p, text = silent_node(137)
    check('a render script killed without a word: named, and the URL route renders the screen',
          p.returncode == 0 and 'killed (exit 137)' in text and '   rendered ' in text, text)
    p, text = silent_node(1)
    check('a render script failing without a word: shoot.sh names the exit code and the other route',
          p.returncode == 1 and 'failed (exit 1)' in text and 'PLAYWRIGHT=0' in text, text)

    out, p = shoot(late_browser, ['scr_a', 'scr_b', 'scr_c'], {'TIME_LIMIT': '1'})
    text = p.communicate(timeout=120)[0]
    check('TIME_LIMIT stops the run and names the screens not rendered',
          p.returncode == 1 and 'TIME_LIMIT of 1s reached' in text and 'scr_b scr_c' in text, text)

    out, p = shoot(slow_b, ['scr_a', 'scr_b', 'scr_c'], start_new_session=True)
    seen, deadline = '', time.time() + 60
    while 'rendered scr_a' not in seen and time.time() < deadline:
        line = p.stdout.readline()
        if not line:
            break
        seen += line
    while '[2/3]' not in seen and time.time() < deadline:
        seen += p.stdout.readline()
    time.sleep(1)
    p.send_signal(signal.SIGTERM)
    text = seen + p.communicate(timeout=30)[0]
    kept = [f for f in os.listdir(out) if f.startswith('shot-') and f.endswith('-scr_a.png')]
    check('a stopped run keeps and names what it finished, and what it did not',
          p.returncode == 143 and 'Not rendered: scr_b scr_c' in text and 'LOOK AT:' in text and kept, text)

    # SAMPLES: the URL route hands the CLI a copy with the samples laid over, from a temporary
    # folder; no copy holding samples is left beside the outputs, and the samples sign the outputs.
    seen_cfg = os.path.join(tmp, 'seen-config.json')
    keeper = os.path.join(bin_dir, 'adapty-keep')
    with open(keeper, 'w') as fh:
        fh.write('#!/bin/bash\nscreen=default\nfor a in "$@"; do case "$a" in *.json) cp "$a" '
                 f'"{seen_cfg}";; esac; done\n'
                 'while [ $# -gt 0 ]; do [ "$1" = --screen ] && screen=$2; shift; done\n'
                 f'echo "http://127.0.0.1:{port}/flow-preview?screen=$screen#config=x"\n')
    os.chmod(keeper, 0o755)
    samples_file = os.path.join(tmp, 'shoot-samples.json')
    with open(samples_file, 'w', encoding='utf-8') as fh:
        json.dump({'name.value': 'Ann'}, fh)
    out_plain, p = shoot(ok_browser, ['scr_a'], {'ADAPTY': keeper})
    p.communicate(timeout=120)
    out_s, p = shoot(ok_browser, ['scr_a'], {'ADAPTY': keeper, 'SAMPLES': samples_file})
    text = p.communicate(timeout=120)[0]
    seen = json.load(open(seen_cfg, encoding='utf-8')) if os.path.exists(seen_cfg) else {}
    left = [f for f in os.listdir(out_s) if f.endswith('.json')]
    sig = lambda d: {f.split('-')[1] for f in os.listdir(d) if f.startswith('shot-')}
    check('SAMPLES: the URL route renders a copy with the samples, the config file keeps none',
          p.returncode == 0 and flow_of(seen).get('previewValues') == {'name.value': 'Ann'}
          and 'previewValues' not in json.load(open(cfg, encoding='utf-8')), text)
    check('SAMPLES: no copy holding samples is left beside the outputs', left == [], left)
    check('SAMPLES: the samples are part of the output signature', sig(out_s) and sig(out_s) != sig(out_plain),
          f'{sig(out_s)} vs {sig(out_plain)}')
    _, p = shoot(ok_browser, ['scr_a'], {'SAMPLES': os.path.join(tmp, 'no-such-samples.json')})
    text = p.communicate(timeout=60)[0]
    check('SAMPLES that is not a file: exit 2 and says so', p.returncode == 2 and 'is not a file' in text, text)
    # The file-input route gets the samples too: a stand-in node records its arguments, then says
    # there is no browser, so the run goes on to the URL route.
    args_log = os.path.join(tmp, 'pw-args.txt')
    rec_dir = os.path.join(tmp, 'recording-node')
    os.makedirs(rec_dir)
    with open(os.path.join(rec_dir, 'node'), 'w') as fh:
        fh.write(f'#!/bin/bash\ncase " $* " in *" --save-config "*) exec {shutil.which("node") or "node"} "$@";; esac\n'
                 f'echo "$@" >> "{args_log}"; exit 3\n')
    os.chmod(os.path.join(rec_dir, 'node'), 0o755)
    _, p = shoot(ok_browser, ['scr_a'], {'PLAYWRIGHT': '1', 'PW_DIR': fake_pw, 'SAMPLES': samples_file,
                                         'PATH': rec_dir + os.pathsep + os.environ['PATH']})
    text = p.communicate(timeout=120)[0]
    logged = open(args_log).read() if os.path.exists(args_log) else ''
    check('SAMPLES: the file-input route gets --preview-values with the samples path',
          f'--preview-values {samples_file}' in logged, logged + text)
    server.shutdown()

    # ---------------------------------------------------------------- in-page helpers
    print('preview-with-playwright.mjs, in-page helpers')
    pw_dir = os.path.expanduser('~/.cache/adapty-flow-playwright')
    have_pw = any(os.path.isdir(os.path.join(pw_dir, 'node_modules', n)) for n in ('playwright', 'playwright-core'))
    if not (node and have_pw):
        print('  skip  Playwright is not installed in ~/.cache/adapty-flow-playwright')
    else:
        probe = os.path.join(tmp, 'probe.mjs')
        with open(probe, 'w') as fh:
            fh.write(f'''
import {{createRequire}} from 'node:module'
const mod = await import({json.dumps('file://' + PW)})
let chromium
for (const n of ['playwright', 'playwright-core']) {{ try {{ chromium = createRequire(process.cwd() + '/x.js')(n).chromium; break }} catch {{}} }}
let browser
for (const p of mod.browserCandidates()) {{ try {{ browser = await chromium.launch({{executablePath: p}}); break }} catch {{}} }}
if (!browser) {{ try {{ browser = await chromium.launch() }} catch {{ console.log('NO-BROWSER'); process.exit(0) }} }}
const page = await browser.newPage({{viewport: {{width: 1000, height: 1200}}}})
await page.setContent(`<div id=page><div id=stage style="width:390px;height:844px;position:relative;margin:100px">
  <div id=plane style="position:absolute;inset:0;background:#2a4a8a"></div>
  <div id=banner style="position:absolute;top:300px;left:0;width:390px;height:40px;z-index:5">Cookie notice</div>
  <div data-screen-content style="position:relative;width:390px;height:844px">
    <div id=scroll style="overflow-y:auto;height:844px"><div style="height:900px">tall content</div>
      <div style="overflow-y:auto;height:100px"><div style="height:500px">a card with its own scroll</div></div></div>
    <div id=dock style="position:absolute;bottom:0;left:0;right:0;height:60px">Continue</div>
  </div></div></div>
  <div id=toast style="position:fixed;top:120px;left:120px;width:200px;height:40px">Scheduled maintenance</div>
  <div id=far style="position:fixed;top:0;left:700px;width:200px;height:40px">elsewhere</div>`)
const hidden = await page.evaluate(mod.pageHideOverlays, '[data-screen-content]')
const dockShown = await page.evaluate(() => {{
  let o = 1
  for (let el = document.getElementById('dock'); el; el = el.parentElement) o *= Number(getComputedStyle(el).opacity)
  return String(o)
}})
const planeShown = await page.evaluate(() => getComputedStyle(document.getElementById('plane')).opacity)
const scroller = await page.evaluate(mod.pageScroller, '[data-screen-content]')
const blank = await page.evaluate(mod.pageIsBlank, '[data-screen-content]')
await page.setContent('<div data-screen-content style="width:390px;height:844px;background:#123"></div>')
const blank2 = await page.evaluate(mod.pageIsBlank, '[data-screen-content]')
console.log(JSON.stringify({{hidden, dockShown, planeShown, scroller, blank, blank2}}))
await browser.close()
''')
        r = run([node, probe], cwd=pw_dir, timeout=120)
        if 'NO-BROWSER' in r.stdout:
            print('  skip  no Chromium-based browser could be launched')
        else:
            try:
                res = json.loads(r.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                res = {}
            check('overlays above the screen hidden and named (a later one, an earlier one with a '
                  'z-index); one elsewhere left alone',
                  sorted(res.get('hidden') or []) == ['Cookie notice', 'Scheduled maintenance'],
                  r.stdout + r.stderr)
            check('a layer beside the screen and under it (a conditional background) is not hidden',
                  res.get('planeShown') == '1', r.stdout)
            check("the screen's own docked layer is never hidden", res.get('dockShown') == '1', r.stdout)
            check('the screen scroller is found, a card with its own scroll is not',
                  res.get('scroller') == {'client': 844, 'scroll': 1000}, r.stdout)
            check('blank: text means drawn, a plain block means blank',
                  res.get('blank') is False and res.get('blank2') is True, r.stdout)

        # A background image is waited on like an <img>; one still loading when the wait runs out
        # is counted, so the script can say the shot may draw it missing.
        class Slow(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                time.sleep(float(self.path.strip('/').split('.')[0]) / 1000)
                body = open(os.path.join(tmp, 'bg.png'), 'rb').read()
                self.send_response(200); self.send_header('Content-Type', 'image/png')
                self.send_header('Content-Length', str(len(body))); self.end_headers()
                self.wfile.write(body)
            def log_message(self, *a): pass
        png(os.path.join(tmp, 'bg.png'))
        slow = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Slow)
        threading.Thread(target=slow.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{slow.server_address[1]}'
        probe2 = os.path.join(tmp, 'probe-assets.mjs')
        with open(probe2, 'w') as fh:
            fh.write(f'''
import {{createRequire}} from 'node:module'
const mod = await import({json.dumps('file://' + PW)})
let chromium
for (const n of ['playwright', 'playwright-core']) {{ try {{ chromium = createRequire(process.cwd() + '/x.js')(n).chromium; break }} catch {{}} }}
let browser
for (const p of mod.browserCandidates()) {{ try {{ browser = await chromium.launch({{executablePath: p}}); break }} catch {{}} }}
if (!browser) {{ try {{ browser = await chromium.launch() }} catch {{ console.log('NO-BROWSER'); process.exit(0) }} }}
const page = await browser.newPage()
const shape = (ms) => `<div data-screen-content style="width:390px;height:844px;background-image:linear-gradient(#000,#fff),url({base}/${{ms}}.png)"></div>`
await page.setContent(shape(600), {{waitUntil: 'commit'}})
const t0 = Date.now()
const waited = await page.evaluate(mod.pageWaitForAssets, ['[data-screen-content]', 5000])
const took = Date.now() - t0
await page.setContent(shape(4000), {{waitUntil: 'commit'}})
const late = await page.evaluate(mod.pageWaitForAssets, ['[data-screen-content]', 300])
console.log(JSON.stringify({{waited, took, late}}))
await browser.close()
''')
        r = run([node, probe2], cwd=pw_dir, timeout=120)
        slow.shutdown()
        if 'NO-BROWSER' not in r.stdout:
            try:
                res = json.loads(r.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                res = {}
            check('a CSS background image is waited for, not only <img>',
                  res.get('waited') == 0 and res.get('took', 0) >= 400, r.stdout + r.stderr)
            check('a background image still loading when the wait runs out is counted',
                  res.get('late') == 1, r.stdout + r.stderr)

        # A host this session cannot reach: a blocker's error page (an HTTP error) and a refused
        # connection are both final, say the host is blocked, and never wait for the retry.
        class Blocker(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = b'<html><body>Forbidden by the proxy</body></html>'
                self.send_response(403); self.send_header('Content-Type', 'text/html')
                self.send_header('Content-Length', str(len(body))); self.end_headers()
                self.wfile.write(body)
            def log_message(self, *a): pass
        blocker = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Blocker)
        threading.Thread(target=blocker.serve_forever, daemon=True).start()
        closed = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Blocker)
        closed_port = closed.server_address[1]
        closed.server_close()
        for name, url in (('an HTTP 403 from a blocker', f'http://127.0.0.1:{blocker.server_address[1]}'),
                          ('a refused connection', f'http://127.0.0.1:{closed_port}')):
            t0 = time.time()
            r = run([node, PW, '--config', os.path.join(FIX, 'tabs-paywall.json'),
                     '--out', os.path.join(tmp, 'blocked.png'), '--app-url', url], timeout=120)
            text = r.stdout + r.stderr
            if 'Could not start a browser' in text:
                print('  skip  no Chromium-based browser could be launched')
                break
            check(f'{name}: not rendered, named as a blocked host, no retry',
                  r.returncode != 0 and 'cannot reach 127.0.0.1' in text and 'retrying' not in text
                  and time.time() - t0 < 30, text[-600:])
        blocker.shutdown()
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print()
if fails:
    print(f'{len(fails)} FAILED')
    for f in fails:
        print('  -', f.splitlines()[0][:300])
    sys.exit(1)
print('all checks passed')
