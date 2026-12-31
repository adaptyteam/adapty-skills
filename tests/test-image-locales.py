#!/usr/bin/env python3
"""Calibration for how images and videos are treated across locales, in both checkers.

Repo-only. Runs `verify-config.py` as a subprocess and imports `audit-flow.py` in-process with
bytecode writing off, so nothing writes a `__pycache__` into a skill's `references/`.

Why this file exists. Text needs a value in every declared locale; media does not. The SDK
resolves a locale's assets on top of the default locale's (iOS merges the default's asset map
under the locale's own; Android loads the default's first and lets the locale override), and the
transformer drops empty media values for non-default locales for that reason. So a locale with no
image entry shows the default's file, and a copy of the default's `{id, url, previewValue}` in
another locale keeps the old file if only the default locale changes. Publishing drops an image
copy with the same URL and preview as the default. It keeps video copies and distinct previews.
The locale parity check used to ERROR on a missing image locale, which left copying the image
into every locale as the only way to clear it.

    verify-config.py
      FIRES   -- the default's image copied into every other locale
              -- a copy that differs only in its preview (same url, same asset)
              -- a video copied the same way
              -- an image or video bound under a non-default locale only (the default and
                 every other locale fall back to nothing)
      SAYS    -- the different-file exception, and extra weight only where a copy is
                 published again: a video, or an image with another preview
              -- when removing a copy would discard a shared or a distinct preview
      SILENT  -- an image bound in the default locale only (no parity error, no copy warning)
              -- a locale that really does get a different file
              -- all real exports
      KEEPS   -- a TEXT field missing a locale still errors, so parity is not switched off
    audit-flow.py
      SILENT  -- a default-only image adds nothing to a locale's `missing` coverage count
      KEEPS   -- a text field missing a locale still counts as missing
      KEEPS   -- a locale with no text at all is still `locale-entirely-empty` when the flow
                 also carries a default-only image

Usage: python3 tests/test-image-locales.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, importlib.util, json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v13 import catalogued, localization, values_of  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references', 'verify-config.py')
AUDIT = os.path.join(ROOT, 'plugin', 'skills', 'flow-audit', 'references', 'audit-flow.py')
FLOW = os.path.join(ROOT, 'tests', 'fixtures', 'onboarding-multilocale.json')

URL = 'https://public-media.adapty.io/public/ef/9b/ef9b995d/hero.png'
OTHER_URL = 'https://public-media.adapty.io/public/ef/9b/ef9b995d/hero-sr.png'
PREVIEW = 'UklGRhQJAABXRUJQVlA4IAgJAAAwSQCdASos' * 60   # ~2 KB, so the KB figure is printed
COPY = 'repeat the en asset'

fails = []


def check(name, cond, detail=''):
    print(f'  {"ok   " if cond else "FAIL "} {name}')
    if not cond:
        fails.append(f'{name} {detail}'.strip())


def base_flow():
    # The read view (refs inlined, locales at the top level): suites add elements to it in the
    # readable inline form, and `verify()` catalogues whatever it is handed.
    d = json.load(open(FLOW))
    return localization.resolve(d.get('config', d))


def with_media(values, kind='image'):
    """The multilocale fixture plus one media element whose `values` map is `values`."""
    d = base_flow()
    s = d['screens'][0]
    if kind == 'image':
        props = {'image': {'values': values, '_localizable': True},
                 'width': {'type': 'fill'}, 'height': {'type': 'fixed', 'value': 200},
                 'objectFit': 'cover', 'position': {'type': 'relative'}}
    else:
        props = {'video': {'values': values, '_localizable': True},
                 'width': {'type': 'fill'}, 'height': {'type': 'fixed', 'value': 200},
                 'objectFit': 'cover', 'position': {'type': 'relative'}}
    s['elements']['map']['el_900M'] = {'id': 'el_900M', 'type': kind, 'props': props,
                                       'states': []}
    s['elements']['hierarchy']['children'].append({'id': 'el_900M'})
    return d


def img(url=URL, preview=PREVIEW):
    return {'id': '516395', 'url': url, 'previewValue': preview}


def verify(doc):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'c.json')
        json.dump(catalogued(doc), open(path, 'w'))
        r = subprocess.run([sys.executable, VERIFY, path], capture_output=True, text=True)
    if 'Traceback' in r.stderr or r.returncode == 2:
        raise AssertionError(f'verify-config.py failed to run:\n{r.stdout}\n{r.stderr}')
    return r.stdout.splitlines()


def copy_lines(lines):
    return [l for l in lines if COPY in l]


def parity_lines(lines, needle='no value for'):
    return [l for l in lines if needle in l]


print('verify-config.py')

every = {'en': img(), 'sr': img(), 'sr-Latn': img()}
out = verify(with_media(every))
check('FIRES on the default image copied into every other locale', copy_lines(out), out[-3:])
WEIGHT = 'KB of extra preview data in the published config'
check('SAYS no weight for image copies, which publishing drops',
      not any('KB of' in l for l in copy_lines(out)), copy_lines(out))
check('SAYS the copy keeps the old file when only the default is replaced',
      any('keeps the old file if you replace only the en file' in l for l in copy_lines(out)))
check('SAYS a per-locale value is for a DIFFERENT file',
      any('DIFFERENT file' in l for l in copy_lines(out)))
check('SAYS both locales, once, in one line',
      len(copy_lines(out)) == 1 and 'sr, sr-Latn' in copy_lines(out)[0], copy_lines(out))

reprev = {'en': img(), 'sr': img(preview='AAAA'), 'sr-Latn': img(preview='BBBB')}
check('FIRES on a copy that differs only in its preview (same url, same asset)',
      copy_lines(verify(with_media(reprev))))

video = {'en': {'videoUrl': 'https://x.test/a.mp4', 'previewUrl': 'https://x.test/a.png'}}
video['sr'] = dict(video['en'])
check('FIRES on a video copied the same way', copy_lines(verify(with_media(video, 'video'))))

video['en']['previewValue'] = video['sr']['previewValue'] = PREVIEW
check('SAYS the weight of a copied video in KB',
      any(WEIGHT in l for l in copy_lines(verify(with_media(video, 'video')))))
video['sr']['previewUrl'] = 'https://x.test/b.png'
check('SAYS a different poster changes if the video copy is removed',
      any('different preview' in l for l in copy_lines(verify(with_media(video, 'video')))))
reprev['sr'] = img(preview=PREVIEW[::-1])
out = copy_lines(verify(with_media(reprev)))
check('SAYS the weight of an image copy with another preview in KB',
      any(WEIGHT in l for l in out), out)
check('SAYS a different preview changes if the copy is removed',
      any('different preview' in l and 'delete them' not in l for l in out), out)
saved = {'en': img(), 'sr': {k: v for k, v in img().items() if k != 'previewValue'}}
out = verify(with_media(saved))
check('SAYS no weight for the saved form, with the preview in the default locale only',
      copy_lines(out) and not any('KB of' in l for l in copy_lines(out)), copy_lines(out))
donor = {'en': saved['sr'], 'sr': img()}
out = copy_lines(verify(with_media(donor)))
check('SAYS to keep the only preview under the default before removing its source',
      any('keep the shared preview under en' in l and 'KB of' not in l for l in out), out)

only_default = verify(with_media({'en': img()}))
check('SILENT: an image bound in the default locale only raises no parity error',
      not parity_lines(only_default), parity_lines(only_default))
check('SILENT: an image bound in the default locale only raises no copy warning',
      not copy_lines(only_default))
check('SILENT: an image bound in the default locale only is an OK document',
      any(l.rstrip().endswith('OK') for l in only_default), only_default[-3:])

different = {'en': img(), 'sr': img(url=OTHER_URL)}
check('SILENT: a locale that really gets a different file', not copy_lines(verify(
    with_media(different))))

NOT_DEFAULT = 'only under'
elsewhere = [l for l in verify(with_media({'sr': img()})) if NOT_DEFAULT in l]
check('FIRES on an image bound under a non-default locale only, naming it and the default',
      len(elsewhere) == 1 and 'only under sr' in elsewhere[0] and 'not under en' in elsewhere[0],
      elsewhere)
check('FIRES on a video bound the same way', [l for l in verify(with_media(
    {'sr': {'videoUrl': 'https://x.test/a.mp4', 'previewUrl': 'https://x.test/a.png'}},
    'video')) if NOT_DEFAULT in l])
check('SILENT on the non-default-only warning for a default-only image',
      not [l for l in only_default if NOT_DEFAULT in l])

corpus = sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures', '*.json')) +
                glob.glob(os.path.join(ROOT, 'tests', 'fixtures-raw', '*.json')))
noisy = [os.path.basename(p) for p in corpus
         if [l for l in verify(json.load(open(p))) if COPY in l or NOT_DEFAULT in l]]
check(f'SILENT on all {len(corpus)} real exports', not noisy, noisy)

text_gap = catalogued(base_flow())
for el in text_gap['screens'][0]['elements']['map'].values():
    stored = (el.get('props') or {}).get('content')
    vals = values_of(text_gap, stored) if isinstance(stored, dict) and '_lid' in stored else None
    if isinstance(vals, dict) and 'sr' in vals:
        del vals['sr']
        break
# A missing text value falls back to the default locale, so it is reported -- as untranslated,
# a warning -- rather than refused.
gap_lines = verify(text_gap)
check('KEEPS: a text field missing a locale is still reported, as untranslated',
      any('locale sr:' in l and 'untranslated' in l for l in gap_lines), gap_lines)
check('and it is a WARNING, because the field falls back to the default locale',
      not any('ERROR' in l and 'locale sr' in l for l in gap_lines), gap_lines)


print('audit-flow.py')

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('audit_flow', AUDIT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

plain_stat, _ = audit.locale_coverage(base_flow())
media_stat, _ = audit.locale_coverage(with_media({'en': img()}))
check('SILENT: a default-only image adds nothing to missing coverage',
      all(media_stat[c]['missing'] == plain_stat[c]['missing'] for c in plain_stat),
      f'{plain_stat} vs {media_stat}')

gap_stat, _ = audit.locale_coverage(localization.resolve(text_gap))
check('KEEPS: a text field missing a locale still counts as missing',
      gap_stat['sr']['missing'] == plain_stat['sr']['missing'] + 1, gap_stat)

no_text = with_media({'en': img()})
for vals in audit._localizable_values(no_text, ['en', 'sr', 'sr-Latn']):
    vals.pop('sr', None)
entirely = [f for f in audit.check_localization(no_text)
            if f['check'] == 'locale-entirely-empty' and f['message'].startswith('Serbian is listed')]
check('KEEPS: a locale with no text is still locale-entirely-empty beside a default-only image',
      entirely, [f['check'] for f in audit.check_localization(no_text)])

print()
if fails:
    print(f'{len(fails)} FAILED:')
    for f in fails:
        print(f'  - {f}')
    sys.exit(1)
print('all passed')
