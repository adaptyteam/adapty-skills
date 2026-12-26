#!/usr/bin/env python3
"""Weigh an Adapty flow config before it is saved or published: what a device downloads.

SCOPE: this SHIPS. Stdlib only. Run it on the exact bytes you are about to write.

    python3 references/weigh-config.py draft.json             # weigh; HEADs every asset URL
    python3 references/weigh-config.py --offline draft.json   # the config's own bytes only
    python3 references/weigh-config.py webp hero.png hero.webp [--max-width 1290] [--quality 82]
    python3 references/weigh-config.py swap draft.json <old-url> media/hero.json -o draft.json
    python3 references/weigh-config.py live versions.json     # after a publish: what users download

Two things decide how fast a flow loads on a phone:

- the FILES the config points at, which the weigh reports. Their size is read from the asset
  host's `Content-Length` (one HEAD request per distinct URL, nothing downloaded). A 6 MB PNG
  behind one image element costs the user more than the rest of the flow together. A video is an
  HLS playlist: its versions are read from it and each segment HEADed; the largest version is what
  a phone on a good connection downloads, the smallest what it falls back to on a slow one. A copy
  of the default's file in another locale is reported too when it adds weight: a video, or an
  image with another preview. Publishing drops an image copy with the same preview;
- the CONFIG the app downloads before the first screen shows. Only the server knows its size: it
  measures it at each publish and marks it heavy (`config_size.is_heavy`), which `live` reads. The
  file on disk is not what the app downloads, so the weigh does not guess.

The weigh prints the findings in plain words, ready to relay, and the fix for each. It also names
the weight of every video, heavy or not, for the reply that adds one; the exit code ignores it.
Exit 0 when nothing is over a threshold, 1 when there is something to tell the user, 2 when the
file could not be read.

`webp` converts one image to WebP and caps its width (1290 px is a full-width image on the
widest phone at 3x) without enlarging a smaller one. It uses Pillow when it is installed, else
`sharp` installed once into ~/.cache/adapty-flow-webp; it prints the size before and after. A GIF
is refused: an animated WebP uploads but plays one frame, so motion is a `video` element from an
mp4 or webm clip (`flows media upload-video`).

`swap` rebinds every place the config uses <old-url> (each locale, each fill) to the asset a
`flows media upload --json` call returned, with its id as a string and its preview, and writes
the result. Nothing is guessed: it refuses an upload file without an id and a url.

`live` reads the `flows versions list --json` answer (or the `flows_versions_list` tool's answer,
saved to a file) after a publish, and reads the server's mark on the live row, no threshold of its
own. Exit 1 and the size line to relay when the live version is heavy, 0 when it is light or not
measured, 2 when the file is unreadable. `flow-audit` calls `measure` for the same verdict.
"""
import json, os, re, shutil, subprocess, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

KB, MB = 1024, 1024 * 1024
# Thresholds, in one place. A file above these is worth a sentence to the user; none of them is
# a publish blocker, and the save goes ahead on the user's word either way.
IMAGE_HEAVY = 1 * MB        # one image file, heavy when it is more than this
VIDEO_HEAVY = 5 * MB        # one video file, heavy from this size on
MEDIA_HEAVY = 3 * MB        # every distinct file the flow shows, added up
SLOW_LINK = 1.5e6 / 8       # bytes per second on a slow mobile connection (1.5 Mbit/s)
MAX_WIDTH = 1290

MEDIA_KINDS = ('image', 'video')
MEDIA_PROPS = ('image', 'imageDark', 'video', 'videoDark')
URL_KEYS = ('url', 'videoUrl')


def size(n):
    return f'{n / MB:.1f} MB' if n >= MB else f'{round(n / KB)} KB'


def secs(n):
    s = n / SLOW_LINK
    return f'about {s:.0f} s' if s >= 1 else 'under a second'


def unwrap(d):
    if isinstance(d, dict) and 'screens' not in d and isinstance(d.get('config'), dict):
        return d['config']
    return d


def urls_in(value):
    if isinstance(value, dict):
        return [value[k] for k in URL_KEYS if isinstance(value.get(k), str)
                and value[k].startswith('http')]
    return []


def where_used(d):
    """{lid or id(inline value map): screen name} for every media prop on a screen element."""
    out = {}
    for s in d.get('screens') or []:
        name = s.get('caption') or s.get('name') or s.get('id') or 'a screen'
        for el in ((s.get('elements') or {}).get('map') or {}).values():
            for prop in MEDIA_PROPS:
                v = (el.get('props') or {}).get(prop)
                if isinstance(v, dict) and v.get('_lid'):
                    out.setdefault(v['_lid'], name)
                elif isinstance(v, dict) and v.get('_localizable'):
                    out.setdefault(id(v), name)
    return out


def media_entries(d):
    """Yield (key, kind, {locale: value}) for every localizable media value, both forms: the
    stored catalog (`localization.content`) and the inline `_localizable` map older documents
    carry."""
    for lid, e in ((d.get('localization') or {}).get('content') or {}).items():
        if isinstance(e, dict) and e.get('kind') in MEDIA_KINDS:
            yield lid, e['kind'], e.get('values') or {}
    for s in d.get('screens') or []:
        for el in ((s.get('elements') or {}).get('map') or {}).values():
            for prop in MEDIA_PROPS:
                v = (el.get('props') or {}).get(prop)
                if isinstance(v, dict) and v.get('_localizable'):
                    yield id(v), ('video' if prop.startswith('video') else 'image'), \
                        v.get('values') or {}


def fills(node):
    """Every flat `{type: image|video, image|video: {...}}` layer under a node: screen and stack
    fills, `propsByState`, `components`, theme colour styles. Keyed on the layer's own `type`,
    so a font's `url` is never read as an asset."""
    if isinstance(node, dict):
        t = node.get('type')
        if t in MEDIA_KINDS and isinstance(node.get(t), dict):
            yield t, node[t]
        for v in node.values():
            yield from fills(v)
    elif isinstance(node, list):
        for v in node:
            yield from fills(v)


def placed_fills(d):
    """(kind, value, where) for every fill, named by the screen that holds it."""
    for s in d.get('screens') or []:
        name = s.get('caption') or s.get('name') or s.get('id') or 'a screen'
        for kind, v in fills(s):
            yield kind, v, f'the background of {name}'
    for key, where in (('components', 'a shared component'), ('theme', 'a colour style')):
        for kind, v in fills(d.get(key)):
            yield kind, v, where


def head(url):
    try:
        req = urllib.request.Request(url, method='HEAD')
        with urllib.request.urlopen(req, timeout=10) as r:
            n = r.headers.get('Content-Length')
            return (int(n) if n and n.isdigit() else None), (r.headers.get('Content-Type') or '')
    except Exception:
        return None, ''


def get_text(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.read(256 * KB).decode('utf-8', 'replace')


def hls(url):
    """An HLS master playlist: [(shorter side px, bytes)] for each version, smallest first, each
    the sum of its init segment and media segments; None when it cannot be read."""
    try:
        rows, out = get_text(url).splitlines(), []
        for i, row in enumerate(rows[:-1]):
            if not row.startswith('#EXT-X-STREAM-INF'):
                continue
            wh = re.search(r'RESOLUTION=(\d+)x(\d+)', row)
            media = urllib.parse.urljoin(url, rows[i + 1].strip())
            parts = []
            for line in get_text(media).splitlines():
                m = re.search(r'#EXT-X-MAP:.*URI="([^"]+)"', line)
                if m or (line.strip() and not line.startswith('#')):
                    parts.append(urllib.parse.urljoin(media, m.group(1) if m else line.strip()))
            sizes = [head(p)[0] for p in parts]
            if not parts or None in sizes:
                return None
            out.append((min(map(int, wh.groups())) if wh else None, sum(sizes)))
        return sorted(out, key=lambda t: t[1]) or None
    except Exception:
        return None


def measure_file(url):
    """(bytes, content type, versions): bytes of the largest version for an HLS playlist."""
    if urllib.parse.urlparse(url).path.endswith('.m3u8'):
        tiers = hls(url)
        return (tiers[-1][1], 'hls', tiers) if tiers else (None, 'hls', None)
    return head(url) + (None,)


def pixels(url):
    """(width, height) of an image from its first 64 KB, read with a Range request, or None.
    PNG, GIF and WebP carry their size in the header; a JPEG in its first SOF marker."""
    try:
        req = urllib.request.Request(url, headers={'Range': 'bytes=0-65535'})
        with urllib.request.urlopen(req, timeout=10) as r:
            b = r.read(65536)
    except Exception:
        return None
    be = lambda i, n: int.from_bytes(b[i:i + n], 'big')
    le = lambda i, n: int.from_bytes(b[i:i + n], 'little')
    if b[:8] == b'\x89PNG\r\n\x1a\n' and len(b) >= 24:
        return be(16, 4), be(20, 4)
    if b[:6] in (b'GIF87a', b'GIF89a'):
        return le(6, 2), le(8, 2)
    if b[:4] == b'RIFF' and b[8:12] == b'WEBP' and len(b) >= 30:
        if b[12:16] == b'VP8 ':
            return le(26, 2) & 0x3fff, le(28, 2) & 0x3fff
        if b[12:16] == b'VP8L':
            v = le(21, 4)
            return (v & 0x3fff) + 1, ((v >> 14) & 0x3fff) + 1
        if b[12:16] == b'VP8X':
            return le(24, 3) + 1, le(27, 3) + 1
    if b[:2] == b'\xff\xd8':
        i = 2
        while i + 9 < len(b):
            if b[i] != 0xFF:
                i += 1
                continue
            m = b[i + 1]
            if m in (0xC0, 0xC1, 0xC2):
                return be(i + 7, 2), be(i + 5, 2)
            if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
                i += 2
                continue
            i += 2 + be(i + 2, 2)
    return None


def weigh(path, offline):
    raw = json.load(open(path))
    d = unwrap(raw)
    lz = d.get('localization') or {}
    dflt = lz.get('defaultLocale') or d.get('defaultLocale')
    locales = lz.get('locales') if lz else d.get('locales')
    names = {l.get('id'): l.get('name') or l.get('code') or l.get('id')
             for l in (locales or []) if isinstance(l, dict)}
    used = where_used(d)

    files = {}            # url -> {kind, screens, locales}
    copies = []           # (kind, locale) holding the default's own file, published again
    different_preview = False
    for key, kind, vals in media_entries(d):
        screen = used.get(key, 'a shared component')
        default = vals.get(dflt)
        base = urls_in(default)
        preview = (default.get('previewValue') or '') if base else ''
        if kind == 'image' and base and not preview:
            # Publishing fills a missing preview in declared locale order, not JSON key order.
            preview = next((vals[l]['previewValue'] for l in names
                            if urls_in(vals.get(l)) == base and vals[l].get('previewValue')), '')
        for loc, v in vals.items():
            for u in urls_in(v):
                f = files.setdefault(u, {'kind': kind, 'screens': set(), 'locales': set()})
                f['screens'].add(screen)
                f['locales'].add(loc)
                f['preview'] = f.get('preview') or bool(v.get('previewValue'))
            if loc == dflt or (names and loc not in names) or not base or urls_in(v) != base:
                continue
            inline = v.get('previewValue') or ''
            if kind == 'image' and inline in ('', preview):
                continue  # publishing omits this copy
            copies.append((kind, loc))
            different_preview |= inline != preview or v.get('previewUrl') != default.get('previewUrl')
    for kind, v, where in placed_fills(d):
        for u in urls_in(v):
            f = files.setdefault(u, {'kind': kind, 'screens': set(), 'locales': set()})
            f['screens'].add(where)
            f['preview'] = f.get('preview') or bool(v.get('previewValue'))

    if not offline and files:
        with ThreadPoolExecutor(8) as pool:
            for u, (n, ctype, tiers) in zip(files, pool.map(measure_file, files)):
                files[u]['bytes'], files[u]['type'], files[u]['tiers'] = n, ctype, tiers
                # on a slow connection the player plays the smallest version
                files[u]['slow'] = tiers[0][1] if tiers else n

    lines, fixes = [], []
    # the three sentences the user reads: what is heavy, what it does to them, what I can do
    what, effects, offers = [], [], []
    lang = lambda l: names.get(l, l)
    if copies:
        locs = sorted({lang(l) for _, l in copies})
        kinds = {k for k, _ in copies}
        noun = kinds.pop() if len(kinds) == 1 else 'file'
        repeated = f'{len(copies)} {noun}' + (' uses' if len(copies) == 1 else 's use')
        lines.append(f'{repeated} the {lang(dflt)} file again in {", ".join(locs)}.')
        what.append((4, f'{repeated} the {lang(dflt)} file again in other languages'))
        effects.append((1, 'The extra data makes the published flow larger.'))
        if different_preview:
            fixes.append(f'Some copies have a different preview. Removing them replaces it with '
                         f'the {lang(dflt)} preview.')
            offers.append(f'use the {lang(dflt)} preview instead and remove the repeated copies')
        else:
            fixes.append('The files and previews match. I can remove the repeated copies.')
            offers.append('remove the repeated copies')
    heavy = [(u, f) for u, f in files.items() if f.get('bytes') and (
        f['bytes'] >= VIDEO_HEAVY if f['kind'] == 'video' else f['bytes'] > IMAGE_HEAVY)]
    heavy_top = max((f for _, f in heavy), key=lambda f: f['bytes'], default=None)
    rest = [f for _, f in heavy if f is not heavy_top]
    if len(rest) == 1:
        what.append((2, f'the {rest[0]["kind"]} on {", ".join(sorted(rest[0]["screens"]))} adds '
                        f'another {size(rest[0]["bytes"])}'))
    elif rest:
        what.append((2, f'{len(rest)} more files add {size(sum(f["bytes"] for f in rest))}'))
    for u, f in sorted(heavy, key=lambda x: -x[1]['bytes']):
        fmt = ('download' if f.get('tiers') else
               (f.get('type') or '').split('/')[-1].upper() or os.path.splitext(u)[1][1:].upper())
        where = ', '.join(sorted(f['screens']))
        on = 'in' if where.startswith(('the background', 'a ')) else 'on'
        why = ''
        wh = pixels(u) if f['kind'] == 'image' else None
        if wh and wh[0] > MAX_WIDTH:
            why = (f', {wh[0]}×{wh[1]} px: {wh[0] / MAX_WIDTH:.0f}× wider than the widest phone '
                   f'screen ({MAX_WIDTH} px), so most of its weight is pixels nobody sees')
        elif wh:
            why = f', {wh[0]}×{wh[1]} px'
        tiers = f.get('tiers')
        if tiers and len(tiers) > 1 and tiers[-1][0] and tiers[0][0]:
            why = (f' at its {tiers[-1][0]} px version, the one a phone plays on a good '
                   f'connection; on a slow one the player switches to its {tiers[0][0]} px '
                   f'version, {size(tiers[0][1])}')
        if f['kind'] == 'video':
            seen = 'the video sits still until enough of it has downloaded'
        elif f.get('preview'):
            seen = 'people see a blurred placeholder in its place'
        else:
            seen = 'that space is empty'
        if f is heavy_top:
            wider = (f', {wh[0] / MAX_WIDTH:.0f}× wider than any phone screen shows'
                     if wh and wh[0] > MAX_WIDTH else '')
            what.append((1, f'the {f["kind"]} {on} {where} is a {size(f["bytes"])} {fmt}{wider}'))
            there = ('the video stands still' if f['kind'] == 'video' else
                     'people see a blurred placeholder there' if f.get('preview') else
                     'people see an empty space there')
            effects.append((2, f'On a slow mobile connection {there} for {secs(f["slow"])}, '
                               f'while they decide whether to go on.'))
        lines.append(f'The {f["kind"]} {on} {where} is a {size(f["bytes"])} {fmt}{why}. The '
                     f'screen opens without waiting for it, so on a slow mobile connection {seen} '
                     f'for {secs(f["slow"])}, and they read the screen and decide whether to go on '
                     f'before the picture arrives. File: {u}')
    if any(f['kind'] == 'image' and 'webp' not in (f.get('type') or '') for _, f in heavy):
        fixes.append('Convert the heavy images to WebP at the size they show: usually 70-90% '
                     'smaller with no visible difference. I can convert, upload and rebind them.')
        offers.insert(0, 'convert the heavy images to WebP (usually 70-90% smaller, they look '
                         'the same)')
    if any(f['kind'] == 'image' and 'webp' in (f.get('type') or '') for _, f in heavy):
        fixes.append('A WebP that is still heavy is larger than it shows: I can scale it down '
                     'to the width it fills.')
        offers.insert(0, 'scale the heavy WebP images down to the size they show')
    if any(f['kind'] == 'video' for _, f in heavy):
        fixes.append('Upload the video again, shorter or at about 720 px on its shorter side: the '
                     'largest version a phone gets is the size you upload, 720 px is plenty for a '
                     'phone, and the upload needs at least 640. Send me the new file and I can '
                     'upload it and rebind the element.')
        offers.append('tell you which clip to upload instead, then upload it')
    known = sum(f.get('bytes') or 0 for f in files.values())
    # what one user gets: the default language's files plus every fill, not each locale's variant
    mine_files = [f for f in files.values() if not f['locales'] or dflt in f['locales']]
    mine = sum(f.get('bytes') or 0 for f in mine_files)
    slow = sum(f.get('slow') or f.get('bytes') or 0 for f in mine_files)
    if mine >= MEDIA_HEAVY and not what:
        what.append((6, f'a user in {lang(dflt)} downloads {size(mine)} of images and video'))
        effects.append((1, 'On a slow mobile connection that is '
                           f'{secs(slow)}, out of their mobile data.'))
    if mine >= MEDIA_HEAVY:
        lines.append(f'A user in {lang(dflt)} downloads {size(mine)} of images and video to see '
                     f'every screen: {secs(slow)} on a slow mobile connection, and all of it '
                     f'comes out of their mobile data.')
    unknown = [u for u, f in files.items() if f.get('bytes') is None]

    print(f'{len(files)} distinct file(s)' + ('' if offline else
          f', {size(known)} measured, {len(unknown)} not measurable'))
    if lines:
        both = lambda xs: xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1]
        parts = [w for _, w in sorted(what)[:3]]
        if any(',' in w for w in parts) and len(parts) > 2:
            first = '; '.join(parts[:-1]) + '; and ' + parts[-1]
        elif len(parts) == 2 and ',' in parts[0]:
            first = parts[0] + ', and ' + parts[1]
        else:
            first = both(parts)
        say = [first[0].upper() + first[1:] + '.',
               max(effects, key=lambda e: e[0])[1]]
        if len(offers) == 1:
            say.append(f'I can {offers[0]} if you want.')
        elif offers:
            say.append(f'I can {", or ".join(offers)}: tell me which, or keep it as it is.')
        print('\nSay this, as the Load time line:')
        print(' '.join(say))
        print('\nDetails, only if the user asks:')
        for x in lines:
            print(f'- {x}')
        for x in dict.fromkeys(fixes):
            print(f'- Fix: {x}')
    # each clip's weight, for the reply that adds it; the Load time line already names its own
    named = [heavy_top] + (rest if len(rest) == 1 else [])
    clips = [] if offline else [f for f in files.values() if f['kind'] == 'video'
                                and not any(f is x for x in named)]
    if clips:
        print('\nClip weight, to say in the reply that adds the clip:')
    for f in clips:
        where = ', '.join(sorted(f['screens']))
        on = 'in' if where.startswith(('the background', 'a ')) else 'on'
        print(f'The video {on} {where} weighs {size(f["bytes"])} on a phone.' if f.get('bytes') else
              f'The video {on} {where} could not be measured: give the size of the file you uploaded.')
    if offline and files:
        print('\n(offline: file sizes not read; run without --offline to weigh the files)')
    elif unknown:
        print(f'\nNot measured (the host gave no size): {", ".join(unknown[:5])}')
    return 1 if lines else 0


def webp(src, dst, max_width, quality):
    if src.lower().endswith('.gif'):
        print(f'{src}: a GIF is not converted. An animated WebP uploads but plays one frame, so '
              f'motion is a `video` element from an mp4 or webm clip (media.md, Uploading a '
              f'video).', file=sys.stderr)
        return 2
    before = os.path.getsize(src)
    done = None
    try:
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(src))
        if im.width > max_width:
            im = im.resize((max_width, round(im.height * max_width / im.width)))
        im.save(dst, 'WEBP', quality=quality, method=6)
        done = 'Pillow'
    except ImportError:
        pass
    if not done:
        cache = os.path.expanduser('~/.cache/adapty-flow-webp')
        os.makedirs(cache, exist_ok=True)
        if not os.path.isdir(os.path.join(cache, 'node_modules', 'sharp')):
            subprocess.run([shutil.which('npm') or 'npm', 'i', '--silent', '--no-audit', '--no-fund', 'sharp@0.33.5'],
                           cwd=cache, check=True)
        js = ("const s=require('sharp');const [i,o,w,q]=process.argv.slice(1);"
              "s(i,{animated:true}).rotate().resize({width:+w,withoutEnlargement:true})"
              ".webp({quality:+q,effort:6}).toFile(o).catch(e=>{console.error(e.message);"
              "process.exit(1)})")
        subprocess.run([shutil.which('node') or 'node', '-e', js, os.path.abspath(src), os.path.abspath(dst),
                        str(max_width), str(quality)], cwd=cache, check=True)
        done = 'sharp'
    after = os.path.getsize(dst)
    print(f'{src}: {size(before)} -> {dst}: {size(after)} ({100 - after * 100 // before}% '
          f'smaller, {done})')
    return 0


def download(n):
    """A download as the Flow Builder writes it: whole KB under 1 MB, else MB with one decimal and
    no `.0`; halves round up."""
    return f'{max(1, int(n / KB + 0.5))} KB' if n < MB else f'{int(n * 10 / MB + 0.5) / 10:g} MB'


def heaviest_part(size):
    """The part that weighs most in the Android download: images and texts are measured, the
    layout is what they leave. A size measured before the parts were: images, which weigh most in
    the flows on production."""
    parts = {k: (size.get(k) or {}).get('gzip_bytes') for k in ('images', 'texts')}
    if not all(isinstance(v, int) for v in parts.values()):
        return 'images', None
    parts['layout'] = max(0, size['gzip_bytes'] - parts['images'] - parts['texts'])
    kind = max(parts, key=parts.get)
    return kind, round(100 * parts[kind] / max(1, size['gzip_bytes']))


def measure(doc):
    """The server's verdict on the live version's download, from a `flows versions list` answer.
    None when there is no measured live row; else {heavy, say, fix, part}: `say` is what the user
    reads, `fix` the change on their yes, `part` what weighs most. `flow-audit` calls this too."""
    rows = doc.get('data') if isinstance(doc, dict) else doc
    rows = rows if isinstance(rows, list) else []
    row = next((r for r in rows if isinstance(r, dict) and r.get('state') == 'live'), None)
    size = (row or {}).get('config_size')
    if not isinstance(size, dict) or not isinstance(size.get('gzip_bytes'), int):
        return None
    android = download(size['gzip_bytes'])
    if size.get('is_heavy') is not True:
        return {'heavy': False, 'say': f'{android} on Android', 'fix': None, 'part': None}
    one = size.get('single_locale') if (size.get('locales_count') or 0) > 1 else None
    one = one if isinstance(one, dict) and isinstance(one.get('gzip_bytes'), int) else None
    sdk_fix = one is not None and one.get('is_heavy') is not True
    newer = '' if one is None else (
        f' On Adapty SDK 4.6 and later it loads {download(one["gzip_bytes"])}'
        + ('.' if sdk_fix else ', also heavy.'))
    copies = any(isinstance(i, dict) and (i.get('copies') or 1) > 1 for i in size.get('heaviest_images') or [])
    kind, share = heaviest_part(size)
    edit = {'images': ('use one image for every language instead of a copy per language' if copies
                       else 'use smaller images or fewer of them (every element that shows an image '
                            'carries its own copy of its preview)'),
            'texts': 'delete the languages you do not need',
            'layout': 'delete screens and elements you do not use'}[kind]
    fix = ('Update your app to Adapty SDK 4.6 or later; for the app versions people still run, '
           if sdk_fix else '') + edit
    return {'heavy': True,
            'say': f'People download {android} on Android before the first screen shows, so it '
                   f'opens late.{newer}',
            'fix': f'{fix[0].upper()}{fix[1:]}, then publish again.',
            'part': f'{kind}' + (f', {share}% of the Android download' if share is not None else ''),
            'sdk_fix': sdk_fix}


def live(path):
    try:
        doc = json.load(open(path, encoding='utf-8'))
    except ValueError:
        doc = None
    m = measure(doc)
    if m is None:
        print('not measured: no live version in the answer, or one published before sizes were measured')
        return 0
    if not m['heavy']:
        print(f'light: {m["say"]}')
        return 0
    print('Say this, as the Load time line:')
    sdk = ' Updating the SDK in your app fixes it without a change to the flow.' if m['sdk_fix'] else ''
    print(f'{m["say"]}{sdk} I can {"also " if m["sdk_fix"] else ""}make the flow lighter'
          f'{" for app versions that do not update" if m["sdk_fix"] else ""}: tell me, or keep it as it is.')
    print()
    print('Details, only if the user asks:')
    print(f'- What weighs most: {m["part"]}.')
    print(f'- The fix on their yes: {m["fix"]}')
    return 1


def swap(path, old, upload, out):
    up = json.load(open(upload))
    if not up.get('id') or not up.get('url'):
        sys.exit(f'{upload}: no id/url in the upload result; nothing swapped')
    new = {'id': str(up['id']), 'url': up['url']}
    if up.get('preview_base64'):
        new['previewValue'] = up['preview_base64']
    raw = json.load(open(path))
    n = 0

    def walk(o):
        nonlocal n
        if isinstance(o, dict):
            if o.get('url') == old:
                o.clear()
                o.update(new)
                n += 1
                return
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(raw)
    if not n:
        sys.exit(f'{old} is not used in {path}; nothing swapped')
    json.dump(raw, open(out, 'w'), ensure_ascii=False, indent=2)
    print(f'rebound {n} place(s) from {old} to {new["url"]} -> {out}')
    return 0


def main(a):
    try:
        if a[:1] == ['webp'] and len(a) >= 3:
            w = int(a[a.index('--max-width') + 1]) if '--max-width' in a else MAX_WIDTH
            q = int(a[a.index('--quality') + 1]) if '--quality' in a else 82
            return webp(a[1], a[2], w, q)
        if a[:1] == ['live'] and len(a) == 2:
            return live(a[1])
        if a[:1] == ['swap'] and len(a) >= 4:
            out = a[a.index('-o') + 1] if '-o' in a else a[1]
            return swap(a[1], a[2], a[3], out)
        files = [x for x in a if not x.startswith('--')]
        if len(files) != 1:
            print(__doc__.split('\n\n')[1])
            return 2
        return weigh(files[0], '--offline' in a)
    except (OSError, ValueError, AttributeError, subprocess.CalledProcessError) as e:
        print(f'weigh-config: {e}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
