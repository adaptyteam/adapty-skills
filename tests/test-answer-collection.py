#!/usr/bin/env python3
"""Calibrate answer collection (`analytics.collectAnswers` and a question's `analytics`):
flowkit, the verifier and the flow-audit question.

    flowkit   -- writes the root key only on collect_answers=True; question_analytics guards
                 track and title; number_picker carries it
    verifier  -- warns when a malformed `analytics` reads as off or as the defaults; silent on
                 the well-formed shapes and on every real export in tests/fixtures*
    audit     -- asks the disclosure question only while collection is on; `--answers-disclosed`
                 yes clears it, no turns it into a risk; silent on every fixture

Usage: python3 tests/test-answer-collection.py    # 0 all pass, 1 a case regressed
"""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
REFS = ROOT / 'plugin' / 'skills' / 'flow-generator' / 'references'
VERIFY = REFS / 'verify-config.py'
AUDIT = ROOT / 'plugin' / 'skills' / 'flow-audit' / 'references' / 'audit-flow.py'
FIXTURES = sorted(ROOT.glob('tests/fixtures*/*.json'))
QUIZ = ROOT / 'tests' / 'fixtures' / 'onboarding-quiz-paywall.json'
sys.dont_write_bytecode = True
sys.path.insert(0, str(REFS))
import flowkit as fk

COLORS = [('bg', 'Background', '#FFFFFF', '#101014'), ('ink', 'Ink', '#111114', '#F5F5F7')]
TYPO = [('body', 'Body', 16, 'regular')]
FAILS = []


def check(name, passed, detail=''):
    print(f'{"ok  " if passed else "FAIL"}  {name}' + (f': {detail}' if not passed else ''))
    if not passed:
        FAILS.append(name)


def raises(name, fn, needle, exc=ValueError):
    try:
        fn()
    except exc as e:
        check(name, needle in str(e), f'expected {needle!r}; got {e}')
    else:
        check(name, False, f'expected {needle!r}; nothing was raised')


def run(script, cfg, *args):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'config.json'
        path.write_text(json.dumps(cfg), encoding='utf-8')
        return subprocess.run([sys.executable, '-B', str(script), str(path), *args],
                              capture_output=True, text=True, timeout=120)


def audit_checks(cfg, *args):
    out = run(AUDIT, cfg, '--json', *args).stdout
    return [(f['severity'], f['check']) for f in json.loads(out)['findings']
            if f['check'].startswith('answer-collection')]


def build(collect=False, picker_analytics=None):
    picker = fk.number_picker('workouts', min=0, max=14, step=1, default=3, color_id='ink',
                              analytics=picker_analytics)
    screen = fk.screen('scr_q', [fk.text(fk.rich('How many?'), color_id='ink'), picker],
                       caption='Quiz', fill_=fk.fill('bg'))
    return fk.config(screens=[screen], colors=COLORS, typography=TYPO, collect_answers=collect)


# ---- flowkit
check('config writes no analytics by default', 'analytics' not in build())
check('config writes collectAnswers on request',
      build(collect=True).get('analytics') == {'collectAnswers': True})
raises('config refuses a non-boolean collect_answers', lambda: build(collect='yes'),
       'True or False', TypeError)
check('question_analytics defaults to nothing', fk.question_analytics() == {})
check('question_analytics writes track false and a title',
      fk.question_analytics(track=False, title='Workouts') == {'track': False, 'title': 'Workouts'})
raises('question_analytics refuses an edge space', lambda: fk.question_analytics(title=' x'),
       'leading or trailing space')
raises('question_analytics refuses an empty title', lambda: fk.question_analytics(title='  '),
       'non-empty')
raises('question_analytics refuses 121 characters', lambda: fk.question_analytics(title='a' * 121),
       'over 120')
check('question_analytics counts an emoji as 2',
      fk.question_analytics(title='a' * 118 + '😀') == {'title': 'a' * 118 + '😀'})
raises('question_analytics refuses 119 + an emoji',
       lambda: fk.question_analytics(title='a' * 119 + '😀'), 'over 120')
picker_cfg = build(picker_analytics=fk.question_analytics(title='Workouts a week'))
(picker,) = [e for e in picker_cfg['screens'][0]['elements']['map'].values()
             if e['type'] == 'wheel-range-picker']
check('number_picker carries the question settings',
      picker['props'].get('analytics') == {'title': 'Workouts a week'}, json.dumps(picker['props']))
check('number_picker writes nothing for default settings',
      'analytics' not in [e for e in build(picker_analytics={})['screens'][0]['elements']['map']
                          .values() if e['type'] == 'wheel-range-picker'][0]['props'])

# ---- verifier
clean = run(VERIFY, build(collect=True, picker_analytics=fk.question_analytics(track=False)))
check('verifier is silent on well-formed collection', 'analytics' not in clean.stdout,
      clean.stdout[-600:])
for bad_value in ({'collectAnswers': 'true'}, True, {'collectAnswers': True, 'extra': 1}):
    cfg = build()
    cfg['analytics'] = bad_value
    out = run(VERIFY, cfg).stdout
    check(f'verifier warns a malformed root analytics {json.dumps(bad_value)} reads as OFF',
          'read as OFF' in out, out[-400:])
cfg = build()
cfg['screens'][0]['elements']['map'][[k for k, e in cfg['screens'][0]['elements']['map'].items()
                                      if e['type'] == 'wheel-range-picker'][0]]['props'][
    'analytics'] = {'track': 'no'}
out = run(VERIFY, cfg).stdout
check('verifier warns a malformed question analytics reads as the defaults',
      'read as the defaults' in out, out[-400:])
cfg = build(picker_analytics={})
wheel_id = [k for k, e in cfg['screens'][0]['elements']['map'].items()
            if e['type'] == 'wheel-range-picker'][0]
cfg['screens'][0]['elements']['map'][wheel_id]['props']['analytics'] = {'title': 'Workouts '}
out = run(VERIFY, cfg).stdout
check('verifier warns an untrimmed title', 'leading or trailing space' in out, out[-400:])

for f in FIXTURES:
    out = run(VERIFY, json.loads(f.read_text())).stdout
    check(f'verifier silent on {f.parent.name}/{f.name}',
          'read as OFF' not in out and 'read as the defaults' not in out, out[-300:])

# ---- audit
quiz = json.loads(QUIZ.read_text())
check('audit silent while collection is off', audit_checks(quiz) == [])
on = copy.deepcopy(quiz)
on['analytics'] = {'collectAnswers': True}
check('audit asks once while collection is on',
      audit_checks(on) == [('question', 'answer-collection-disclosure')], str(audit_checks(on)))
check('audit names the collected question by its screen, never its id',
      'the question on the "Quiz" screen' in run(AUDIT, on, '--report').stdout
      and '"quiz"' not in run(AUDIT, on, '--report').stdout)
report = run(AUDIT, on, '--report').stdout
check('audit puts the question under Answer these first',
      'Answer these first' in report and 'privacy forms already say' in report, report[-800:])
check('audit clears on yes', audit_checks(on, '--answers-disclosed', 'yes') == [])
check('audit turns no into a risk',
      audit_checks(on, '--answers-disclosed', 'no') == [('risk', 'answer-collection-undisclosed')])
check('audit refuses another answer',
      run(AUDIT, on, '--json', '--answers-disclosed', 'maybe').returncode == 2)
untracked = copy.deepcopy(on)
untracked['screens'][1]['selectableGroups'][0]['analytics'] = {'track': False,
                                                               'title': 'Music taste'}
check('audit leaves out a question with track false',
      '"Quiz" screen' not in run(AUDIT, untracked, '--report').stdout)
titled = copy.deepcopy(on)
titled['screens'][1]['selectableGroups'][0]['analytics'] = {'title': 'Music taste'}
check('audit names a question by its title', '"Music taste"' in run(AUDIT, titled, '--report').stdout)
string_on = copy.deepcopy(quiz)
string_on['analytics'] = {'collectAnswers': 'true'}
check('audit silent on a malformed analytics (off on the device)', audit_checks(string_on) == [])
for f in FIXTURES:
    check(f'audit silent on {f.parent.name}/{f.name}', audit_checks(json.loads(f.read_text())) == [])

print(f'\n{len(FAILS)} failed' if FAILS else '\nall passed')
sys.exit(1 if FAILS else 0)
