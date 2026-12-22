#!/usr/bin/env python3
"""Calibration for a rich-text run's own size: `verify-config.py` and flowkit's `size=` helpers.

Repo-only. Runs the shipped checker as a subprocess, so nothing writes a `__pycache__` into
`references/`; flowkit is imported from a temporary copy for the same reason.

A `text`, `variable` or `token` run may carry `attrs.size`, a number above 0 (pt): the run draws
at that size instead of the element's `font.size`. The runs live in one locale's value of the
catalog, so a language can draw smaller than the others. Publishing refuses any other value.

    FIRES   -- a size of 0, a negative size, a string, a bool, null, on a text, variable and token
               run; a long translation drawn at the element's size or larger still warns, and
               the warning names the per-locale size as a fix
    SILENT  -- valid sizes on all three run kinds; a translation whose runs carry a size small
               enough to fit, under a preset and under a manual font size; every real export
    HELPER  -- Span(size=) and Var(size=) write attrs.size only when set; paragraphs() is the
               value rich() writes; run_size() sizes every run of a locale's value, a plain string
               too, removes the size with None and leaves its input alone; every helper raises on
               a size that is not a number above 0; run_size()'s output passes the checker

Usage: python3 tests/test-text-size.py    # 0 all pass, 1 a case regressed
"""
import copy, glob, importlib.util, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFS = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references')
VERIFY = os.path.join(REFS, 'verify-config.py')
CORPUS = os.path.join(ROOT, 'tests', 'fixtures')
BASE = os.path.join(CORPUS, 'onboarding-multilocale.json')   # its target text uses preset `mark`, 20 pt

BADSIZE = re.compile(r'rich-text run size is not a number above 0')
LONG = re.compile(r'longer than the default locale')

fails = []


def load(path):
    d = json.load(open(path, encoding='utf-8'))
    return d.get('config', d) if 'screens' not in d else d


def run(doc):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'c.json')
        json.dump(doc, open(path, 'w'))
        r = subprocess.run([sys.executable, VERIFY, path], capture_output=True, text=True)
    if 'Traceback' in r.stderr or 'CHECKER ERROR' in r.stdout:
        raise AssertionError(f'verify-config.py crashed:\n{r.stdout}\n{r.stderr}')
    return r.stdout, r.returncode


def lines(out, rx):
    return [ln.strip() for ln in out.splitlines() if rx.search(ln)]


def check(name, ok, detail=''):
    print(f'  {"ok  " if ok else "FAIL"}  {name}')
    if not ok:
        fails.append(f'{name}: {str(detail)[:400]}')


def target(cfg):
    """The first text whose catalog entry has a value in a second locale."""
    lz = cfg['localization']
    for s in cfg['screens']:
        for e in s['elements']['map'].values():
            ref = e.get('props', {}).get('content')
            if e['type'] == 'text' and isinstance(ref, dict) and '_lid' in ref:
                vals = lz['content'][ref['_lid']]['values']
                other = [l for l in vals if l != lz['defaultLocale']]
                if other:
                    return e['props'], vals, other[0], ref['_lid']
    raise SystemExit('no translated text in the base fixture')


def para(*nodes):
    return [{'type': 'paragraph', 'content': list(nodes)}]


ABSENT = object()


def txt(text, size=ABSENT):
    n = {'type': 'text', 'text': text, 'attrs': {'bold': False}}
    if size is not ABSENT:
        n['attrs']['size'] = size
    return n


def case(default, translation, **props):
    """The base fixture with its target text bounded by `props` and its two values replaced."""
    cfg = copy.deepcopy(load(BASE))
    p, vals, loc, lid = target(cfg)
    vals[cfg['localization']['defaultLocale']] = default
    vals[loc] = translation
    p.update(props)
    return cfg, lid, loc


def with_size(size, node='text'):
    """A translation whose one run of kind `node` carries `size`."""
    n = {'text': txt('Nimbus', size),
         'variable': {'type': 'variable', 'attrs': {'variableId': 'name.value', 'size': size}},
         'token': {'type': 'token', 'attrs': {'token': 'timer_minutes', 'size': size}}}[node]
    if node != 'text':
        return para(txt('Nimbus '), n)
    return para(n)


def fires(name, doc, rx, *fragments, code_expected=1):
    out, code = run(doc)
    hits = ' '.join(lines(out, rx))
    missing = [f for f in fragments if f not in hits]
    check(name, hits and not missing and code == code_expected,
          f'expected {rx.pattern!r} with {missing or fragments!r} at exit {code_expected}, '
          f'got exit {code}: {hits!r}')


def silent_on(name, doc, *rxs):
    out, _ = run(doc)
    hits = [h for rx in rxs for h in lines(out, rx)]
    check(name, not hits, f'expected none of {[r.pattern for r in rxs]}, got {hits!r}')


DEFAULT = para(txt('Annual plan'))           # 11 characters
LONGER = 'Jahresabonnement'                  # 16: over a fifth longer, 5 more

print('FIRES on a size publishing refuses:')
for bad, shown in ((0, '0'), (-3, '-3'), ('14', "'14'"), (True, 'True'), (None, 'None')):
    for kind in ('text', 'variable', 'token'):
        cfg, lid, loc = case(DEFAULT, with_size(bad, kind))
        fires(f'size {shown} on a {kind} run', cfg, BADSIZE,
              f'localization.content.{lid}.values.{loc}: {shown}')

print('FIRES on a long translation the size does not make up for:')
cfg, *_ = case(DEFAULT, para(txt(LONGER)), maxLines=1)
fires('a long translation at the element size', cfg, LONG, 'attrs.size', 'in that locale',
      code_expected=0)
cfg, *_ = case(DEFAULT, para(txt(LONGER, 26)), maxLines=1)
fires('a long translation drawn larger than the element', cfg, LONG, code_expected=0)
cfg, *_ = case(DEFAULT, para(txt('Jahres', 14), txt('abonnement mit Rabatt')), maxLines=1)
fires('a long translation with only one run made smaller', cfg, LONG, code_expected=0)

print('SILENT where the size is valid or makes the translation fit:')
for kind in ('text', 'variable', 'token'):
    cfg, *_ = case(DEFAULT, with_size(14, kind))
    silent_on(f'size 14 on a {kind} run', cfg, BADSIZE)
cfg, *_ = case(DEFAULT, with_size(13.5))
silent_on('a fractional size', cfg, BADSIZE)
cfg, *_ = case(DEFAULT, para(txt(LONGER, 14)), maxLines=1)
silent_on('a long translation drawn at 14 under a 20 pt preset', cfg, LONG, BADSIZE)
cfg, *_ = case(DEFAULT, para(txt('Jahres', 14), txt('abonnement', 14)), maxLines=1)
silent_on('every run of the translation at 14', cfg, LONG)
cfg, *_ = case(DEFAULT, para(txt(LONGER, 14)), maxLines=1, font={'size': 20, 'weight': 'regular'})
silent_on('the same under a manual font size', cfg, LONG)
cfg, *_ = case(para(txt('Annual plan, billed yearly', 14)),
               para(txt('Jahresabonnement, jährlich abgerechnet', 14)), maxLines=1)
fires('both locales at 14: the lengths compare as written', cfg, LONG, code_expected=0)
for path in sorted(glob.glob(os.path.join(ROOT, 'tests', 'fixtures*', '*.json'))):
    try:
        doc = load(path)
    except (ValueError, KeyError):
        continue
    if not isinstance(doc, dict) or 'screens' not in doc:
        continue
    silent_on(f'real export {os.path.relpath(path, ROOT)}', doc, BADSIZE, LONG)

print('HELPER Span(size=), Var(size=), paragraphs(), run_size():')
with tempfile.TemporaryDirectory() as tmp:
    for f in os.listdir(REFS):
        if f.endswith('.py'):
            shutil.copy(os.path.join(REFS, f), tmp)
    sys.path.insert(0, tmp)
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('flowkit', os.path.join(tmp, 'flowkit.py'))
    fk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fk)

    v = fk.paragraphs(fk.Span('Jahres', size=14), 'abo', fk.Var('name.value', size=12))
    runs = v[0]['content']
    check('Span(size=14) writes attrs.size', runs[0]['attrs'].get('size') == 14, runs[0])
    check('a run without size writes no size', 'size' not in runs[1]['attrs'], runs[1])
    check('Var(size=12) writes attrs.size beside variableId',
          runs[2]['attrs'] == {'variableId': 'name.value', 'size': 12}, runs[2])
    check('rich() writes what paragraphs() returns',
          fk.rich('a', fk.Span('b', bold=True))['values']['en']
          == fk.paragraphs('a', fk.Span('b', bold=True)))

    src = para(txt('Monthly '), {'type': 'variable', 'attrs': {'variableId': 'name.value'}},
               {'type': 'token', 'attrs': {'token': 'timer_minutes'}})
    before = copy.deepcopy(src)
    out = fk.run_size(src, 13)
    sizes = [n['attrs'].get('size') for n in out[0]['content']]
    check('run_size() sizes every text, variable and token run', sizes == [13, 13, 13], sizes)
    check('run_size() leaves its input alone', src == before)
    check('run_size() keeps the other attrs', out[0]['content'][1]['attrs']['variableId'] == 'name.value')
    back = fk.run_size(out, None)
    check('run_size(None) removes the size', all('size' not in n.get('attrs', {})
                                                 for n in back[0]['content']), back)
    s = fk.run_size('Monatlich', 13)
    check('run_size() turns a plain string into one sized paragraph',
          s == [{'type': 'paragraph', 'content': [{'type': 'text', 'text': 'Monatlich',
                                                   'attrs': {'size': 13}}]}], s)

    cfg, lid, loc = case(DEFAULT, fk.run_size(para(txt(LONGER)), 14), maxLines=1)
    silent_on('run_size()\'s output passes the checker', cfg, BADSIZE, LONG)

    def raises(name, fn, exc):
        try:
            fn()
        except exc:
            check(name, True)
        else:
            check(name, False, f'expected {exc.__name__}')
    for bad in (0, -1, True, '14', float('nan')):
        raises(f'Span(size={bad!r}) raises', lambda b=bad: fk.Span('x', size=b), ValueError)
        raises(f'run_size(..., {bad!r}) raises', lambda b=bad: fk.run_size('x', b), ValueError)
    raises('Var(size=0) raises', lambda: fk.Var('name.value', size=0), ValueError)
    raises('run_size() on a whole entry raises', lambda: fk.run_size({'en': DEFAULT}, 14), TypeError)

if fails:
    print(f'\n{len(fails)} FAILED:')
    for f in fails:
        print('  ' + f)
    sys.exit(1)
print('\nall pass')
