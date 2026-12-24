#!/usr/bin/env python3
"""Calibration for `plugin/skills/flow-audit/references/audit-flow.py`.

Repo-only. Runs the shipped script as a subprocess -- never imports it, so nothing
writes a `__pycache__` into `references/`, which the copy-install path would ship.

Every case asserts a direction, because both halves matter equally:

    FIRES   -- an injected defect must be reported, at the stated severity
    SILENT  -- a real flow must produce nothing for that check

Usage: python3 tests/test-audit-flow.py     # 0 all pass, 1 a case regressed
"""
import shutil, copy, json, os, re, subprocess, sys, tempfile, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v13 import localization  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIT = os.path.join(ROOT, 'plugin', 'skills', 'flow-audit', 'references', 'audit-flow.py')
STORE = os.path.join(ROOT, 'plugin', 'skills', 'paywall-compliance', 'references',
                     'store-check.py')
FIX = os.path.join(ROOT, 'tests', 'fixtures')
FLOW = os.path.join(FIX, 'onboarding-multilocale.json')
CATALOG = os.path.join(ROOT, 'tests', 'catalog-fixture.json')

fails = []


def run(config, catalog=CATALOG, stores=None, custom=None, offers=None, fonts=None,
        countries=None, siblings=None, versions=None):
    """Return (rc, findings). `config` is a path or a dict; `offers` a dict of
    product id -> `product-offers list` rows."""
    with tempfile.TemporaryDirectory() as tmp:
        if isinstance(config, dict):
            path = os.path.join(tmp, 'c.json')
            json.dump(config, open(path, 'w'))
        else:
            path = config
        cmd = [sys.executable, AUDIT, path, '--json']
        if catalog:
            cmd += ['--catalog', catalog]
        if offers is not None:
            json.dump(offers, open(os.path.join(tmp, 'offers.json'), 'w'))
            cmd += ['--offers', os.path.join(tmp, 'offers.json')]
        if stores:
            cmd += ['--stores', stores]
        if custom is not None:
            cmd += ['--custom-actions', custom]
        if fonts is not None:
            json.dump(fonts, open(os.path.join(tmp, 'fonts.json'), 'w'))
            cmd += ['--fonts', os.path.join(tmp, 'fonts.json')]
        if countries is not None:
            json.dump(countries, open(os.path.join(tmp, 'countries.json'), 'w'))
            cmd += ['--countries', os.path.join(tmp, 'countries.json')]
        if siblings is not None:
            json.dump(siblings, open(os.path.join(tmp, 'siblings.json'), 'w'))
            cmd += ['--sibling-locales', os.path.join(tmp, 'siblings.json')]
        if versions is not None:
            json.dump(versions, open(os.path.join(tmp, 'versions.json'), 'w'))
            cmd += ['--versions', os.path.join(tmp, 'versions.json')]
        r = subprocess.run(cmd, capture_output=True, text=True)
    try:
        return r.returncode, json.loads(r.stdout)['findings']
    except Exception:
        # Surface the parse failure distinguishably: `None`, never a fabricated `[]`,
        # so a caller asserting `isinstance(findings, list)` can actually catch this.
        fails.append(f'unparseable output (rc={r.returncode}): {r.stdout[:200]} {r.stderr[:200]}')
        return r.returncode, None


def check(name, cond, detail=''):
    if cond:
        print(f'  ok    {name}')
    else:
        print(f'  FAIL  {name} {detail}')
        fails.append(name)


def of(findings, checkname):
    return [f for f in (findings or []) if f['check'] == checkname]


def _load_audit_module():
    import importlib.util
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('audit_flow', AUDIT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


audit_mod = _load_audit_module()


def _load_store_module():
    import importlib.util
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('store_check', STORE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


store_mod = _load_store_module()


def load(path=FLOW):
    # The READ VIEW (refs inlined), which is what audit-flow.py itself reads -- so a suite can
    # mutate a value where it is used. resolve() of a view returns it unchanged.
    return localization.resolve(json.load(open(path)))


print('contract')
rc, findings = run(FLOW)
check('exit code is a legal value', rc in (0, 1), f'rc={rc}')
check('findings is a list', isinstance(findings, list))
check('every finding has the full key set',
      all(set(f) == {'severity', 'family', 'check', 'screen', 'element', 'message', 'fix'}
          for f in (findings or [])))
check('every severity is legal',
      all(f['severity'] in ('blocker', 'risk', 'question') for f in (findings or [])))
check('accepts an envelope as well as a bare config',
      run({'config': load(), 'status': 'draft', 'updated_at': 1})[0] in (0, 1))

print('\nparser')
# Finding 1: the positional config path must be found by INDEX, not by filtering argv
# for values equal to a flag's value -- a config path identical to the catalog path
# must not empty the positional list.
rc_eq, findings_eq = run(FLOW, catalog=FLOW)
check('a config path equal to the catalog path still parses (exit code)',
      rc_eq == rc, f'rc_eq={rc_eq} rc={rc}')
# The positional and --catalog are the SAME string here, but they are not the same
# semantic thing: --catalog FLOW loads the flow doc itself, which has no top-level
# `data` key, so main() unwraps it to an empty catalog `[]`. That legitimately changes
# the `products` family (every bound product now reports product-not-in-catalog
# against an empty catalog) without meaning the parser mis-resolved the positional --
# so compare everything else, and pin the products-family fallout separately.
# `billed-amount-not-shown` is ALSO catalog-dependent (an empty catalog means every
# bound product is missing from it, which both removes the `period` the risk form
# needs and puts the product in `check_price_prominence`'s `already_reported` set, so
# the check goes SILENT rather than firing either form -- see that function), so it
# gets the same carve-out as the products family.
check('a config path equal to the catalog path still parses (same non-products findings)',
      [f for f in (findings_eq or [])
       if f['family'] != 'products' and f['check'] != 'billed-amount-not-shown'] ==
      [f for f in (findings or [])
       if f['family'] != 'products' and f['check'] != 'billed-amount-not-shown'],
      'non-products findings differ when config path == catalog path')
_n_bound = sum(
    1 for s in load()['screens']
    for e in s['elements']['map'].values()
    if ((e.get('props') or {}).get('product') or {}).get('id'))
check('...and the reused path reads as an empty catalog, flagging every bound product',
      len(of(findings_eq, 'product-not-in-catalog')) == _n_bound, f'_n_bound={_n_bound}')

# Finding 2: a value-flag with nothing after it is a usage error (exit 2 on stderr),
# never a silently-ignored no-op.
r = subprocess.run([sys.executable, AUDIT, FLOW, '--catalog'], capture_output=True, text=True)
check('a trailing --catalog with no value is a usage error',
      r.returncode == 2, f'rc={r.returncode}')
check('a trailing --catalog with no value writes to stderr', bool(r.stderr.strip()))

r = subprocess.run([sys.executable, AUDIT, FLOW, '--stores'], capture_output=True, text=True)
check('a trailing --stores with no value is a usage error',
      r.returncode == 2, f'rc={r.returncode}')
check('a trailing --stores with no value writes to stderr', bool(r.stderr.strip()))

r = subprocess.run([sys.executable, AUDIT, FLOW, '--catalog', '--json'],
                    capture_output=True, text=True)
check('--catalog immediately followed by another flag is a usage error',
      r.returncode == 2, f'rc={r.returncode}')

print('\ntriggers')
rc, findings = run(FLOW)
dead = of(findings, 'dead-affordance')
check('dead affordance FIRES on the fixture (el_089T reads Restore/Terms/Privacy '
      'and has no interaction)', len(dead) == 1, f'got {len(dead)}')
check('dead affordance is a blocker',
      all(f['severity'] == 'blocker' for f in dead))
check('dead affordance names the element', dead and dead[0]['element'] is not None)

# SILENT: a plain caption that names no action must not be flagged
c = load()
for s in c['screens']:
    for eid, e in s['elements']['map'].items():
        if e.get('type') == 'text':
            e.setdefault('props', {})['content'] = {
                'values': {l: 'Welcome aboard' for l in ('en', 'sr', 'sr-Latn')}}
            break
    break
check('a non-action caption stays SILENT',
      len(of(run(c)[1], 'dead-affordance')) == len(dead))

# FIRES: an action wired to nothing
c = load()
first = c['screens'][0]['elements']['map']
tgt = next(iter(first))
first[tgt]['interactions'] = [{'id': 'int_x', 'trigger': 'tap',
                              'actions': [{'id': 'act_x', 'type': 'nothing'}]}]
check('a `nothing` action FIRES', len(of(run(c)[1], 'action-nothing')) == 1)
check('`nothing` is SILENT on the clean fixture', len(of(findings, 'action-nothing')) == 0)

# FIRES: an interaction with no actions
c = load()
first = c['screens'][0]['elements']['map']
first[tgt]['interactions'] = [{'id': 'int_y', 'trigger': 'tap', 'actions': []}]
check('an empty actions array FIRES', len(of(run(c)[1], 'interaction-no-actions')) == 1)
check('empty actions is SILENT on the clean fixture',
      len(of(findings, 'interaction-no-actions')) == 0)

# FIRES: openUrl with no url
c = load()
first = c['screens'][0]['elements']['map']
first[tgt]['interactions'] = [{'id': 'int_z', 'trigger': 'tap',
                               'actions': [{'id': 'act_z', 'type': 'openUrl',
                                            'payload': {'external': True}}]}]
check('openUrl with no url FIRES', len(of(run(c)[1], 'openurl-no-url')) == 1)

# The address is a catalog entry; the stored form holds a `{_lid}` ref. A ref is not an
# address -- only the default locale's value is.
_tabs = json.load(open(os.path.join(FIX, 'tabs-paywall.json')))
_f = run(_tabs)[1]
check('links stored as refs are SILENT on no-terms-link / no-privacy-link',
      not of(_f, 'no-terms-link') and not of(_f, 'no-privacy-link'),
      f'got {[x["check"] for x in _f or []]}')
_lid = next(a['payload']['url']['_lid']
            for e in _tabs['screens'][0]['elements']['map'].values()
            for it in e.get('interactions') or [] for a in it.get('actions') or []
            if a.get('type') == 'openUrl')
_tabs['localization']['content'][_lid]['values'] = {}
check('a link whose entry has no default-locale address FIRES openurl-no-url',
      len(of(run(_tabs)[1], 'openurl-no-url')) == 1)

print('\ntriggers: corpus calibration (ancestor walk + 1+-word threshold)')
# comparison-paywall.json: "Restore" / "Terms" / "Privacy" are each standalone one-word
# labels with no interaction on themselves OR on any ancestor -- and the whole flow has
# no `restorePurchases` action and no `openUrl` action at all. Genuinely dead, all three.
rc_cmp, findings_cmp = run(os.path.join(FIX, 'comparison-paywall.json'))
check('comparison-paywall.json FIRES exactly 3 dead-affordance '
      '(Restore, Terms, Privacy -- no restorePurchases/openUrl anywhere in the flow)',
      len(of(findings_cmp, 'dead-affordance')) == 3,
      f'got {len(of(findings_cmp, "dead-affordance"))}')
check('comparison-paywall.json\'s dead affordances are all blockers',
      all(f['severity'] == 'blocker' for f in of(findings_cmp, 'dead-affordance')))

# These real exports carry one-word affordance labels ("Skip", "Terms", "Restore",
# "Privacy") whose tap target lives on a wired ANCESTOR -- the ancestor walk must clear
# every one of them, on every trigger check.
for _name in ('onboarding-quiz-paywall.json', 'tabs-paywall.json', 'timeline-anchored.json'):
    _rc, _findings = run(os.path.join(FIX, _name))
    _trig = [f for f in (_findings or []) if f['family'] == 'triggers']
    check(f'{_name} is SILENT on every trigger check',
          len(_trig) == 0, f'got {[t["check"] for t in _trig]}')

print('\ntriggers: dead-affordance is a LABEL match, not a substring match (C2)')
# Four reproduced false-positive blockers: raw substring matching flagged ordinary
# marketing copy that merely CONTAINS an affordance word, on an unwired text
# element. All four must now be SILENT.
FALSE_POSITIVE_COPY = (
    'Restore your natural sleep rhythm in 7 days',
    'We take your privacy seriously and never sell your data',
    'The best value in terms of cost per session',
    'Skip the guesswork — we plan every workout for you',
)
for _copy in FALSE_POSITIVE_COPY:
    # A standalone single-element synthetic config, not the FLOW fixture -- the
    # fixture's own el_089T is a genuine, already-firing dead-affordance case, and
    # reusing it (with a `break` that may not even land on el_089T) risks the
    # assertion passing or failing for the wrong reason. This element carries no
    # interaction of its own and has no ancestor at all, so if `named` is
    # non-empty the check WOULD fire -- silence here can only mean the label match
    # itself declined the copy, isolating exactly what C2 changed.
    _cfg = {'screens': [{'id': 'scr_x', 'elements': {'map': {
        'el_copy': {'type': 'text',
                    'props': {'content': {'values': {'en': _copy}}}},
    }}}], 'locales': [], 'defaultLocale': 'en'}
    check(f'{_copy!r} stays SILENT (affordance word inside a sentence, not a label)',
          len(of(run(_cfg, catalog=None)[1], 'dead-affordance')) == 0,
          [f['message'] for f in of(run(_cfg, catalog=None)[1], 'dead-affordance')])

# Must still FIRE: a single element packing several affordances into one label row,
# separated by `·` -- el_089T in onboarding-multilocale.json reads exactly this way.
dead_row = of(run(FLOW)[1], 'dead-affordance')
check('el_089T ("Restore purchase · Terms · Privacy") still FIRES as one '
      'dead-affordance finding naming all three',
      len(dead_row) == 1
      and all(w in dead_row[0]['message'] for w in ('restore', 'terms', 'privacy')),
      dead_row)

# Must still FIRE: three SEPARATE sibling elements each carrying one bare affordance
# word -- comparison-paywall.json's Restore/Terms/Privacy, already covered by the
# corpus-calibration check above (3 dead-affordance findings); re-asserted here
# under the C2 heading so the label-matching fix is pinned against both shapes
# (one element, several labels) AND (several elements, one label each).
check('comparison-paywall.json\'s three separate one-word elements '
      '(Restore / Terms / Privacy) still FIRE 3 separate dead-affordance findings',
      len(of(findings_cmp, 'dead-affordance')) == 3, findings_cmp)

# Must still be SILENT: "Skip" on its own, wired to a parent -- for the ANCESTOR
# reason, not the label-matching reason. tabs-paywall.json carries this element and
# is already asserted SILENT on every trigger check above; re-confirm the label
# itself ("skip") is still recognised as an affordance word in isolation, so a truly
# UNWIRED bare "Skip" would still fire (proven directly, isolated from any fixture).
skip_only = {
    'screens': [{'id': 'scr_x', 'elements': {'map': {
        'el_skip': {'type': 'text', 'props': {'content': {'values': {'en': 'Skip'}}}},
    }}}],
    'locales': [], 'defaultLocale': 'en'}
check('a bare, UNWIRED "Skip" element still FIRES dead-affordance '
      '(label matching did not silence the one-word case)',
      len(of(run(skip_only)[1], 'dead-affordance')) == 1,
      run(skip_only)[1])

print('\ncompliance')
rc, findings = run(FLOW)
check('no-restore FIRES (the flow sells and has no restorePurchases action)',
      len(of(findings, 'no-restore')) == 1)
check('no-terms-link FIRES', len(of(findings, 'no-terms-link')) == 1)
check('no-privacy-link FIRES', len(of(findings, 'no-privacy-link')) == 1)
check('no-escape-from-paywall FIRES (scr_paywall has only a purchase action)',
      len(of(findings, 'no-escape-from-paywall')) == 1)
check('the paywall blockers make the run exit 1', rc == 1, f'rc={rc}')

# the escape finding must report the label as evidence, since 7 of 9 measured escapes
# are icon-only -- this flow's own closeFlow buttons carry no text, so the message
# must fall back to the "an icon with no text" phrase rather than go silent about it.
esc = of(findings, 'no-escape-from-paywall')
check('no-escape-from-paywall names a label or the icon-only phrase as evidence',
      bool(esc) and 'an icon with no text' in esc[0]['message'],
      esc[0]['message'] if esc else '<no finding>')

# SILENT: adding a restorePurchases action anywhere clears no-restore
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
eid = next(iter(pw['elements']['map']))
pw['elements']['map'][eid]['interactions'] = [
    {'id': 'int_r', 'trigger': 'tap',
     'actions': [{'id': 'act_r', 'type': 'restorePurchases'}]}]
check('no-restore goes SILENT once the action exists',
      len(of(run(c)[1], 'no-restore')) == 0)

# SILENT: an escape reachable by navigate from the paywall clears the blocker
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
eid = next(iter(pw['elements']['map']))
pw['elements']['map'][eid]['interactions'] = [
    {'id': 'int_c', 'trigger': 'tap',
     'actions': [{'id': 'act_c', 'type': 'closeFlow'}]}]
check('no-escape-from-paywall goes SILENT with a closeFlow on the screen',
      len(of(run(c)[1], 'no-escape-from-paywall')) == 0)

c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
eid = next(iter(pw['elements']['map']))
pw['elements']['map'][eid]['interactions'] = [
    {'id': 'int_n', 'trigger': 'tap',
     'actions': [{'id': 'act_n', 'type': 'navigate',
                  'payload': {'type': 'screen', 'screen': 'scr_welcome'}}]}]
check('no-escape-from-paywall goes SILENT when a navigate REACHES an escape',
      len(of(run(c)[1], 'no-escape-from-paywall')) == 0)

no_sell_with_escape = {
    'screens': [{'id': 'scr_only', 'elements': {'map': {
        'el_close': {
            'type': 'text', 'props': {'content': {'values': {'en': 'Close'}}},
            'interactions': [{'id': 'i_close', 'trigger': 'tap', 'actions': [
                {'id': 'a_close', 'type': 'closeFlow', 'payload': {}}]}]},
    }}}],
    'locales': [], 'defaultLocale': 'en'}
check('a flow with no selling screen AND a real escape reports no compliance '
      'findings at all -- no-restore/no-terms-link/no-privacy-link/'
      'no-escape-from-paywall are all scoped to selling screens, and '
      'no-escape-in-flow is silent because an escape exists',
      not any(x['family'] == 'compliance'
              for x in (run(no_sell_with_escape, catalog=None)[1] or [])))

# `no-escape-in-flow` is NOT gated behind selling: a non-paywall onboarding flow
# with no way off anywhere fires it too -- the early `if not selling: return out`
# used to defeat this entirely. A `screens: []`
# flow has no escape and no selling screen, so this is the narrowest repro.
no_sell_no_escape_findings = run(
    {'screens': [], 'locales': [], 'defaultLocale': 'en'})[1] or []
check('a flow with no selling screen and NO escape anywhere still FIRES '
      'no-escape-in-flow (this check applies to any flow, selling or not)',
      len(of(no_sell_no_escape_findings, 'no-escape-in-flow')) == 1,
      no_sell_no_escape_findings)
check('...and no OTHER compliance check fires alongside it (the rest stay scoped '
      'to selling screens, which this flow has none of)',
      [x['check'] for x in no_sell_no_escape_findings if x['family'] == 'compliance']
      == ['no-escape-in-flow'], no_sell_no_escape_findings)

# Both legal-link checks are a blocker on the base fixture, which has no openUrl
# action at all -- outcome 1 of the ruling: certain, because there cannot be a legal
# link without one.
check('no-terms-link is a blocker when there is no openUrl action anywhere',
      bool(of(findings, 'no-terms-link'))
      and of(findings, 'no-terms-link')[0]['severity'] == 'blocker')
check('no-privacy-link is a blocker when there is no openUrl action anywhere',
      bool(of(findings, 'no-privacy-link'))
      and of(findings, 'no-privacy-link')[0]['severity'] == 'blocker')

# The reviewer's counterexample: real, working openUrl actions to /terms and
# /privacy -- but the buttons are labeled "Legal". Detection must live on the url
# payload, never the label, or this is exactly the false blocker a reviewer caught:
# asserting no such link exists when one demonstrably does.
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
eids = list(pw['elements']['map'])
t_eid, p_eid = eids[0], eids[1]
for eid_, url_, act_id in ((t_eid, 'https://example.com/terms', 'act_lt'),
                           (p_eid, 'https://example.com/privacy', 'act_lp')):
    el = pw['elements']['map'][eid_]
    el.setdefault('props', {})['content'] = {
        'values': {l: 'Legal' for l in ('en', 'sr', 'sr-Latn')}}
    el['interactions'] = [
        {'id': f'int_{act_id}', 'trigger': 'tap',
         'actions': [{'id': act_id, 'type': 'openUrl', 'payload': {'url': url_}}]}]
legal_findings = run(c)[1]
check('a real openUrl to /terms labeled "Legal" clears no-terms-link',
      len(of(legal_findings, 'no-terms-link')) == 0)
check('a real openUrl to /privacy labeled "Legal" clears no-privacy-link',
      len(of(legal_findings, 'no-privacy-link')) == 0)

# An openUrl action exists but its url is opaque (no terms/privacy token at all) --
# outcome 3: a QUESTION, not a blocker, naming the url so the human can confirm it.
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
eid = next(iter(pw['elements']['map']))
pw['elements']['map'][eid]['interactions'] = [
    {'id': 'int_op', 'trigger': 'tap',
     'actions': [{'id': 'act_op', 'type': 'openUrl',
                  'payload': {'url': 'https://x.co/a1'}}]}]
opaque_findings = run(c)[1]
opaque_terms = of(opaque_findings, 'no-terms-link')
opaque_privacy = of(opaque_findings, 'no-privacy-link')
check('an opaque openUrl url with no matching token FIRES no-terms-link as a question '
      'naming the url',
      len(opaque_terms) == 1 and opaque_terms[0]['severity'] == 'question'
      and 'https://x.co/a1' in opaque_terms[0]['message'],
      opaque_terms[0]['message'] if opaque_terms else '<no finding>')
check('an opaque openUrl url with no matching token FIRES no-privacy-link as a '
      'question naming the url',
      len(opaque_privacy) == 1 and opaque_privacy[0]['severity'] == 'question'
      and 'https://x.co/a1' in opaque_privacy[0]['message'],
      opaque_privacy[0]['message'] if opaque_privacy else '<no finding>')

# Substring-containment trap: a vocabulary word matching INSIDE an unrelated word must
# not silence the check -- 'tos' inside 'photos'/'autos', 'legal' inside 'illegally'.
# Each of these three urls has no legal link at all, so both checks must still fire
# (as a question, since an openUrl action does exist -- just not a matching one).
for url_ in ('https://example.com/photos/hero.jpg',
             'https://example.com/autos/list',
             'https://example.com/illegally-obtained-content'):
    c = load()
    pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
    eid = next(iter(pw['elements']['map']))
    pw['elements']['map'][eid]['interactions'] = [
        {'id': 'int_collision', 'trigger': 'tap',
         'actions': [{'id': 'act_collision', 'type': 'openUrl',
                      'payload': {'url': url_}}]}]
    coll_findings = run(c)[1]
    check(f'{url_!r} does not falsely silence no-terms-link (substring trap)',
          len(of(coll_findings, 'no-terms-link')) == 1,
          f'got {of(coll_findings, "no-terms-link")}')
    check(f'{url_!r} does not falsely silence no-privacy-link (substring trap)',
          len(of(coll_findings, 'no-privacy-link')) == 1,
          f'got {of(coll_findings, "no-privacy-link")}')

# The tokenized positives must still clear the checks -- tokenizing must not itself
# become a false blocker.
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
eid = next(iter(pw['elements']['map']))
pw['elements']['map'][eid]['interactions'] = [
    {'id': 'int_tos', 'trigger': 'tap',
     'actions': [{'id': 'act_tos', 'type': 'openUrl',
                  'payload': {'url': 'https://example.com/tos'}}]}]
check('a real /tos url still clears no-terms-link after tokenizing',
      len(of(run(c)[1], 'no-terms-link')) == 0)

c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
eid = next(iter(pw['elements']['map']))
pw['elements']['map'][eid]['interactions'] = [
    {'id': 'int_tos2', 'trigger': 'tap',
     'actions': [{'id': 'act_tos2', 'type': 'openUrl',
                  'payload': {'url': 'https://example.com/terms-of-service'}}]}]
check('a real /terms-of-service url still clears no-terms-link after tokenizing',
      len(of(run(c)[1], 'no-terms-link')) == 0)

# The button that opens a url says what it is. A url whose path names neither link
# (`/tc`) clears the check when the button carrying it reads "Terms of Use"; a run-together
# `/privacypolicy` path clears the privacy check on its own. A label never makes a link
# absent (the "Legal" case above), and an unrelated label still leaves the question.
def _one_link(url_, label_):
    c = load()
    pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
    eid = next(iter(pw['elements']['map']))
    el = pw['elements']['map'][eid]
    el.setdefault('props', {})['content'] = {
        'values': {l: label_ for l in ('en', 'sr', 'sr-Latn')}}
    el['interactions'] = [
        {'id': 'int_lbl', 'trigger': 'tap',
         'actions': [{'id': 'act_lbl', 'type': 'openUrl', 'payload': {'url': url_}}]}]
    return run(c)[1]


_lf = _one_link('https://example.com/tc', 'Terms of Use')
check('a /tc url on a button reading "Terms of Use" clears no-terms-link',
      len(of(_lf, 'no-terms-link')) == 0, f'got {of(_lf, "no-terms-link")}')
_lf = _one_link('https://example.com/privacypolicy', 'Read more')
check('a run-together /privacypolicy url clears no-privacy-link',
      len(of(_lf, 'no-privacy-link')) == 0, f'got {of(_lf, "no-privacy-link")}')
check('...and, its only link being plainly the privacy page, makes no-terms-link a blocker',
      len(of(_lf, 'no-terms-link')) == 1
      and of(_lf, 'no-terms-link')[0]['severity'] == 'blocker')
_lf = _one_link('https://example.com/a1', 'Read more')
check('an unexplained link with an unrelated label leaves the terms question',
      len(of(_lf, 'no-terms-link')) == 1
      and of(_lf, 'no-terms-link')[0]['severity'] == 'question')
_lf = _one_link('https://x.co/a1', 'Privacy Policy')
check('an opaque url on a button reading "Privacy Policy" clears no-privacy-link',
      len(of(_lf, 'no-privacy-link')) == 0, f'got {of(_lf, "no-privacy-link")}')

print('\nproducts / catalog')

# catalog-not-fetched: no catalog was supplied at all, on a flow that binds products.
# The fix must not leak this script's own `--catalog` flag or the CLI command an
# agent would run to get one -- SKILL.md's rule that a client never sees a tool name.
no_cat = of(run(FLOW, catalog=None)[1], 'catalog-not-fetched')
check('catalog-not-fetched FIRES when no catalog is supplied to a product-binding flow',
      len(no_cat) == 1, no_cat)
check('catalog-not-fetched is a question, never a blocker',
      bool(no_cat) and no_cat[0]['severity'] == 'question')
check('...and its fix never names the --catalog flag or a CLI command',
      bool(no_cat) and '--catalog' not in no_cat[0]['fix']
      and 'adapty' not in no_cat[0]['fix'].lower(),
      no_cat[0]['fix'] if no_cat else '<no finding>')
check('catalog-not-fetched is SILENT when a catalog IS supplied',
      len(of(run(FLOW)[1], 'catalog-not-fetched')) == 0)
check('catalog-not-fetched is SILENT on a flow that binds nothing, even with no '
      'catalog supplied -- nothing about products needs verifying either way',
      len(of(run({'screens': [], 'locales': [], 'defaultLocale': 'en'},
                 catalog=None)[1], 'catalog-not-fetched')) == 0)

rc, findings = run(FLOW)
check('a bound product present in the catalog is SILENT',
      len(of(findings, 'product-not-in-catalog')) == 0)

# FIRES: rebind to a product id that is in no catalog
c = load()
for s in c['screens']:
    for eid, e in s['elements']['map'].items():
        if ((e.get('props') or {}).get('product') or {}).get('id'):
            e['props']['product']['id'] = 'ffffffff-0000-4000-8000-00000000ffff'
            break
_pnic = of(run(c)[1], 'product-not-in-catalog')
check('product-not-in-catalog FIRES', len(_pnic) == 1)
check('product-not-in-catalog is a blocker',
      bool(_pnic) and _pnic[0]['severity'] == 'blocker')

# store coverage is a QUESTION when stores are unknown, a BLOCKER when android is named
gaps_unknown = of(run(FLOW)[1], 'product-store-gap')
gaps_android = of(run(FLOW, stores='ios,android')[1], 'product-store-gap')
check('store gap is a question when the stores are unknown',
      gaps_unknown and all(f['severity'] == 'question' for f in gaps_unknown))
check('store gap becomes a blocker when android is declared',
      gaps_android and all(f['severity'] == 'blocker' for f in gaps_android))
check('store gap is SILENT when only ios is declared',
      len(of(run(FLOW, stores='ios')[1], 'product-store-gap')) == 0)

# base_plan_id null must be read only on a play_store entry
check('a null base_plan_id on an app_store entry stays SILENT',
      len(of(run(FLOW)[1], 'play-base-plan-missing')) == 0)


def _play_catalog(period):
    # every product bound by FLOW gets a play_store entry with no base plan, at `period`
    cat = json.load(open(CATALOG))
    for p in cat:
        p['period'] = period
        p['vendor_products']['play_store'] = {'id': 'x', 'product_id': 'com.example.p', 'base_plan_id': None}
    path = os.path.join(tempfile.mkdtemp(), 'cat.json')
    json.dump(cat, open(path, 'w'))
    return path


check('a subscription with a Play product and no base plan FIRES play-base-plan-missing',
      len(of(run(FLOW, catalog=_play_catalog('annual'))[1], 'play-base-plan-missing')) > 0)
check('a lifetime product with a Play product and no base plan stays SILENT (a one-time purchase)',
      len(of(run(FLOW, catalog=_play_catalog('lifetime'))[1], 'play-base-plan-missing')) == 0)

print('\nproducts / offers')

# A flow binds an offer by its Adapty `id` (`product-offers list`); `validate` passes a
# store code and another product's offer alike, so only this check finds them.
ANNUAL, MONTHLY = '6cdd73d5-bdb2-4b2e-c207-784fbcb2f408', 'fbc63856-bf3a-45d1-7bee-dd4bcb54b10a'
TRIAL = '0d7e4b19-8c2a-4e6f-a5b3-71c9d0e2f4a6'
OFFERS = {ANNUAL: [{'id': TRIAL, 'title': '7-day free trial', 'offer_type': 'promotional',
                    'store_offers': {'play_store': {'offer_id': 'free-trial-7d'}}}],
          MONTHLY: []}


def with_offer(pid, oid):
    """The fixture with every card bound to `pid` given offer `oid`."""
    c = load()
    for s in c['screens']:
        for e in s['elements']['map'].values():
            prod = (e.get('props') or {}).get('product') or {}
            if prod.get('id') == pid:
                prod['offerId'] = oid
    return c


check('offers: the fixture binds an annual card (the cases below rely on it)',
      any(((e.get('props') or {}).get('product') or {}).get('id') == ANNUAL
          for s in load()['screens'] for e in s['elements']['map'].values()))
_ok = run(with_offer(ANNUAL, TRIAL), offers=OFFERS)[1]
check('offer-not-on-product is SILENT on an offer of its own product',
      not of(_ok, 'offer-not-on-product') and not of(_ok, 'offers-not-fetched'), _ok)
_code = of(run(with_offer(ANNUAL, 'free-trial-7d'), offers=OFFERS)[1], 'offer-not-on-product')
check('offer-not-on-product FIRES on the store code, as a blocker naming the right offer',
      len(_code) == 1 and _code[0]['severity'] == 'blocker'
      and '7-day free trial' in _code[0]['fix'], _code)
check('...and its fix never names a flag or a CLI command',
      bool(_code) and '--offers' not in _code[0]['fix']
      and 'adapty' not in _code[0]['fix'].lower(), _code)
_other = of(run(with_offer(MONTHLY, TRIAL), offers=OFFERS)[1], 'offer-not-on-product')
check('offer-not-on-product FIRES on another product\'s offer, and says this one has none',
      len(_other) == 1 and 'no offers' in _other[0]['fix'], _other)
c = load()
for s in c['screens']:
    if any(((e.get('props') or {}).get('product') or {}).get('id') == ANNUAL
           for e in s['elements']['map'].values()):
        s['products'] = [{'id': ANNUAL}, {'id': ANNUAL, 'offerId': 'spring_ios'}]
_reg = of(run(c, offers=OFFERS)[1], 'offer-not-on-product')
check('offer-not-on-product FIRES on an offer named only in the screen registry',
      len(_reg) == 1, _reg)
_dup = with_offer(ANNUAL, 'free-trial-7d')
for s in _dup['screens']:
    for e in s['elements']['map'].values():
        prod = (e.get('props') or {}).get('product') or {}
        if prod.get('offerId'):
            s.setdefault('products', []).append(dict(prod))
_dup = of(run(_dup, offers=OFFERS)[1], 'offer-not-on-product')
check('offer-not-on-product dedups per (product, offer) across card and registry',
      len(_dup) == 1, _dup)
_unread = of(run(with_offer(ANNUAL, TRIAL))[1], 'offers-not-fetched')
check('offers-not-fetched is one question when an offer is bound and none were read',
      len(_unread) == 1 and _unread[0]['severity'] == 'question', _unread)
check('offers-not-fetched is SILENT on a flow that binds no offer',
      not of(run(FLOW)[1], 'offers-not-fetched'))
check('offers checks stay SILENT with no catalog (catalog-not-fetched covers it)',
      not [f for f in run(with_offer(ANNUAL, TRIAL), catalog=None)[1] or []
           if f['check'] in ('offer-not-on-product', 'offers-not-fetched')])
with tempfile.TemporaryDirectory() as _tmp:
    _p = os.path.join(_tmp, 'c.json')
    json.dump(with_offer(ANNUAL, TRIAL), open(_p, 'w'))
    _r = subprocess.run([sys.executable, AUDIT, _p, '--list-offer-products'],
                        capture_output=True, text=True)
check('--list-offer-products prints each product bound with an offer, once',
      _r.returncode == 0 and _r.stdout.split() == [ANNUAL], _r.stdout + _r.stderr)
_corpus = [os.path.join(FIX, f) for f in sorted(os.listdir(FIX)) if f.endswith('.json')]
check('offers checks are SILENT on every fixture (none binds an offer)',
      all(not [f for f in run(p)[1] or [] if f['check'] in
               ('offer-not-on-product', 'offers-not-fetched')] for p in _corpus))

print('\nproducts / catalog: dedup arity and site naming')

# The fixture binds two elements to two DIFFERENT real products (el_076S, el_084S).
# Rebind both to the SAME missing product id: this must yield exactly ONE
# product-not-in-catalog finding (not two), and its message must name both sites --
# a user fixing the deduped finding must not be left unaware a second element binds
# the same broken product.
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
bound_eids = [eid for eid, e in pw['elements']['map'].items()
              if ((e.get('props') or {}).get('product') or {}).get('id')]
check('fixture setup: exactly two elements bind a product', len(bound_eids) == 2,
      f'got {bound_eids}')
for eid in bound_eids:
    pw['elements']['map'][eid]['props']['product']['id'] = \
        'ffffffff-0000-4000-8000-00000000ffff'
dup_missing = of(run(c)[1], 'product-not-in-catalog')
check('the same missing product bound on two elements yields exactly ONE '
      'product-not-in-catalog finding', len(dup_missing) == 1,
      f'got {len(dup_missing)}')
# Both binding sites are on ONE screen, so the message names that screen once --
# a user looks in one place, and an element id would mean nothing to them.
check('...and its message names the screen both bindings are on, once',
      dup_missing and dup_missing[0]['message'].count('the "Paywall" screen') == 1
      and 'el_' not in dup_missing[0]['message'],
      dup_missing[0]['message'] if dup_missing else '<no finding>')

# Same shape for a check that was already deduping (product-store-gap) but was
# silently dropping every site after the first: bind BOTH elements to the same
# store-gap product (Pro Annual -- app_store only, no play_store entry in the
# fixture catalog) and confirm exactly one finding naming both sites.
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
annual_id = [p['id'] for p in json.load(open(CATALOG)) if p.get('title') == 'Pro Annual'][0]
for eid in bound_eids:
    pw['elements']['map'][eid]['props']['product']['id'] = annual_id
dup_gap = of(run(c)[1], 'product-store-gap')
check('the same store-gap product bound on two elements yields exactly ONE '
      'product-store-gap finding', len(dup_gap) == 1, f'got {len(dup_gap)}')
# Both binding sites are on ONE screen, so the message names that screen once --
# a user looks in one place, and an element id would mean nothing to them.
check('...and its message names the screen both bindings are on, once',
      dup_gap and dup_gap[0]['message'].count('the "Paywall" screen') == 1
      and 'el_' not in dup_gap[0]['message'],
      dup_gap[0]['message'] if dup_gap else '<no finding>')

print('\nproducts / catalog: const-purchase product binding (C1)')
# A `const` purchase action binds a product with no `product` element and no card
# copy. `bound_products` must see it: real fixture
# tabs-paywall.json binds three products this way, none of which exist in the
# catalog fixture -- previously this family was entirely blind to them.
rc_tabs, findings_tabs = run(os.path.join(FIX, 'tabs-paywall.json'))
CONST_IDS = ('64364f33-610c-4eb7-c19f-46b64b5dc59b',
             '134badab-bd2f-416c-0d7a-e04b4a1a029a',
             '097b40ac-92dd-41c3-403b-0923cb62c7d9')
missing = of(findings_tabs, 'product-not-in-catalog')
check('tabs-paywall.json FIRES product-not-in-catalog for each of its 3 '
      'const-purchase-bound products (one finding per product)',
      len(missing) == 3, f'got {len(missing)}: {missing}')
check('...and each finding names one of the const-bound product ids',
      all(any(pid in f['message'] for pid in CONST_IDS) for f in missing),
      missing)
check('tabs-paywall.json is NOT READY once its const-bound products are checked '
      'against the catalog (was READY, exit 0, before this fix)',
      rc_tabs == 1, f'rc={rc_tabs}')

# The report header's product count must include const-bound products too.
r_tabs_report = subprocess.run(
    [sys.executable, AUDIT, os.path.join(FIX, 'tabs-paywall.json'),
     '--catalog', CATALOG, '--report'], capture_output=True, text=True)
check('the report header counts const-bound products (3), not just element-bound '
      'ones (was omitted from the header before this fix)',
      '3 products' in r_tabs_report.stdout.splitlines()[1],
      r_tabs_report.stdout.splitlines()[:3])

# SILENT: a const-purchase binding to a product that DOES exist in the catalog, with
# a full store/access-level binding (Pro Monthly), must not fire any catalog check.
const_ok = {
    'screens': [{'id': 'scr_pay', 'elements': {'map': {
        'el_buy': {
            'type': 'text', 'props': {'content': {'values': {'en': 'Subscribe'}}},
            'interactions': [{'id': 'i_buy', 'trigger': 'tap', 'actions': [
                {'id': 'a_buy', 'type': 'purchase', 'payload': {'product': {
                    'type': 'const',
                    'value': {'id': 'fbc63856-bf3a-45d1-7bee-dd4bcb54b10a'}}}}]}]},
    }}}],
    'locales': [], 'defaultLocale': 'en'}
const_ok_findings = run(const_ok)[1] or []
check('a const-purchase binding to a real, fully-bound catalog product '
      '(Pro Monthly) stays SILENT across the whole products family',
      not any(f['family'] == 'products' for f in const_ok_findings),
      [f['check'] for f in const_ok_findings if f['family'] == 'products'])

# The dedup/site-naming discipline (already proven for the element shape above) must
# hold for the const shape too -- and the two shapes must be seen INDEPENDENTLY when
# they land on the very same element (one `product` prop, one `const` purchase
# action, two different product ids).
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
first_prod_eid = next(eid for eid, e in pw['elements']['map'].items()
                       if ((e.get('props') or {}).get('product') or {}).get('id'))
pw['elements']['map'][first_prod_eid].setdefault('interactions', []).append(
    {'id': 'int_const_extra', 'trigger': 'tap', 'actions': [
        {'id': 'act_const_extra', 'type': 'purchase', 'payload': {'product': {
            'type': 'const',
            'value': {'id': 'ffffffff-0000-4000-8000-00000000ffff'}}}}]})
mixed = of(run(c)[1], 'product-not-in-catalog')
check('an element binding one product via `props.product` (real, silent) and a '
      'DIFFERENT missing product via a `const` purchase action on the SAME element '
      'reports the const one (both shapes seen independently)',
      len(mixed) == 1
      and 'ffffffff-0000-4000-8000-00000000ffff' in mixed[0]['message']
      and mixed[0]['element'] == first_prod_eid,
      mixed)

# period-claim-mismatch and price-integrity stay ELEMENT-SCOPED on purpose -- a
# `const` purchase action has no card copy to read, so neither check may ever see
# this shape. A flow whose only binding is a const purchase, with copy nearby that
# would mismatch if this check were catalog-scoped like `product-not-in-catalog`,
# must stay silent on both.
const_period = {
    'screens': [{'id': 'scr_pay', 'elements': {'map': {
        'el_buy': {
            'type': 'text', 'props': {'content': {'values': {'en': 'Yearly Plan'}}},
            'interactions': [{'id': 'i_buy', 'trigger': 'tap', 'actions': [
                {'id': 'a_buy', 'type': 'purchase', 'payload': {'product': {
                    'type': 'const',
                    'value': {'id': 'fbc63856-bf3a-45d1-7bee-dd4bcb54b10a'}}}}]}]},
    }}}],
    'locales': [], 'defaultLocale': 'en'}
const_period_findings = run(const_period)[1]
check('period-claim-mismatch stays SILENT on a const-purchase binding even when '
      'nearby copy names a different period ("Yearly Plan" beside a const purchase '
      'of the monthly product) -- element-scoped, never sees this shape',
      len(of(const_period_findings, 'period-claim-mismatch')) == 0,
      const_period_findings)
check('hardcoded-price and foreign-price-variable are also SILENT on a '
      'const-purchase-only flow (no card copy to check)',
      len(of(const_period_findings, 'hardcoded-price')) == 0
      and len(of(const_period_findings, 'foreign-price-variable')) == 0,
      const_period_findings)

print('\nproducts / period claim')

# the vocabulary, tested directly through the four traps that broke the naive version
CASES = [
    ('Annual | $0 during trial — then $49.99 /year | 7 Days Trial', {'annual'},
     '7 Days Trial must not read as weekly'),
    ('Annual | Billed once a year | $4.16 /mo | $49.99 a year', {'annual', 'monthly'},
     '"once a year" must not read as lifetime'),
    ('Individual | 12 mo • $79.99 | $6.67 / MO', {'annual', 'monthly'},
     '"12 mo" must read as annual, not only monthly'),
    ('Monthly | Cancel any time', {'monthly'}, 'plain monthly'),
    ('Yearly | Best value — 12 months', {'annual'}, 'plain annual'),
    # Hyphenated multiplied units: `\s*` never matches a hyphen, so these all fell
    # through to the bare-unit rule below and read as monthly/weekly instead of
    # annual/quarterly. Real copy hyphenates routinely.
    ('12-month plan', {'annual'}, '"12-month" must read as annual, not monthly'),
    ('3-month plan', {'quarterly'}, '"3-month" must read as quarterly, not monthly'),
    ('12-mo plan', {'annual'}, '"12-mo" must read as annual, not monthly'),
    ('52-week plan', {'annual'}, '"52-week" must read as annual, not weekly'),
    ('12-months', {'annual'}, '"12-months" must resolve to annual, not vanish'),
    # Substring guards on the bare monthly/weekly rules -- adding the plural must not
    # reopen a false match inside an unrelated word.
    ('bimonthly', set(), '"bimonthly" must not resolve to monthly (substring trap)'),
    ('mobile', set(), '"mobile" must not resolve to monthly (substring trap)'),
    ('weekend', set(), '"weekend" must not resolve to weekly (substring trap)'),
    ('martyr', set(), '"martyr" must not resolve to annual via "yr" (substring trap)'),
    # Regression: the destructive consumption must still eat "12 months" whole via the
    # annual multiplied-unit rule, leaving no stray "months" for the bare rule to catch.
    ('12 months', {'annual'}, '"12 months" must resolve to annual only, no stray monthly'),
]
rc, findings = run(FLOW)
check('period-claim is SILENT on the fixture (both cards name the right period)',
      len(of(findings, 'period-claim-mismatch')) == 0)

# FIRES: rebind the annual card to the monthly product, leaving "Yearly" copy in place
c = load()
cat = json.load(open(CATALOG))
monthly = [p['id'] for p in cat if p.get('period') == 'monthly'][0]
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
for eid, e in pw['elements']['map'].items():
    if e.get('caption') == 'Plan Yearly':
        e['props']['product']['id'] = monthly
        break
mism = of(run(c)[1], 'period-claim-mismatch')
check('period-claim FIRES when a "Yearly" card is bound to a monthly product',
      len(mism) == 1, f'got {len(mism)}')
check('period-claim is a blocker', mism and mism[0]['severity'] == 'blocker')

# SILENT: a card naming BOTH periods is the equivalent-price pattern
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
for eid, e in pw['elements']['map'].items():
    if e.get('caption') == 'Plan Monthly':
        for cid, ce in pw['elements']['map'].items():
            if ce.get('type') == 'text':
                ce.setdefault('props', {})['content'] = {'values': {
                    l: '$4.16 /mo billed 12 mo' for l in ('en', 'sr', 'sr-Latn')}}
                break
        break
check('a card naming both periods stays SILENT (equivalent-price pattern)',
      len(of(run(c)[1], 'period-claim-mismatch')) == 0)

print('\nproducts / period claim: billing-context requirement (I3)')
# Local helpers duplicating `_find_hier_node`/`_descendants` (defined further down,
# in the price-integrity section) -- kept local rather than reordering the file, since
# this section runs first and this is a flat script, not a module of importable defs.
def _find_node_i3(node, target):
    if node.get('id') == target:
        return node
    for ch in (node.get('children') or []):
        got = _find_node_i3(ch, target)
        if got:
            return got
    return None


def _descendants_i3(node):
    ids = [node.get('id')]
    for ch in (node.get('children') or []):
        ids += _descendants_i3(ch)
    return [i for i in ids if i]


# Reproduced: rewriting el_076S (bound to Pro Annual) to "Pro | Weekly progress
# reports" read as a WEEKLY period claim purely because the benefit sentence
# contains the word "weekly" -- the card's real period is annual and its own text
# no longer names it at all. Must now be SILENT: no period word appears in a
# price/billing context.
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
annual_eid = next(eid for eid, e in pw['elements']['map'].items()
                   if e.get('caption') == 'Plan Yearly')
card_node = _find_node_i3(pw['elements']['hierarchy'], annual_eid)
check('fixture setup: found the annual card\'s hierarchy node', card_node is not None)
for _eid in _descendants_i3(card_node):
    _el = pw['elements']['map'].get(_eid, {})
    if _el.get('type') == 'text':
        _el.setdefault('props', {})['content'] = {
            'values': {l: 'Pro | Weekly progress reports'
                       for l in ('en', 'sr', 'sr-Latn')}}
        break
check('period-claim-mismatch stays SILENT when a card\'s copy is rewritten to '
      'benefit text that merely contains a period word ("Pro | Weekly progress '
      'reports" on the annual card) -- was a false BLOCKER before this fix',
      len(of(run(c)[1], 'period-claim-mismatch')) == 0,
      of(run(c)[1], 'period-claim-mismatch'))

# The three other reproduced false positives, tested directly against the vocabulary
# function (the same level CASES above already exercises).
FALSE_POSITIVE_PERIODS = (
    ('Cancel anytime, no monthly fees', set()),
    ('Save 50% a year', set()),
    ('Your monthly report', set()),
)
CASES += [(text, want, f'{text!r} must not read as a period claim (I3)')
          for text, want in FALSE_POSITIVE_PERIODS]

# A GENUINE mismatch must still fire after the context restriction -- rebind the
# real "Yearly | Best value — 12 months" card (bare "Yearly" label, no benefit
# sentence rewrite) to the monthly product. This is the same rebind as the existing
# period-claim test above; re-asserted here under the I3 heading to pin that the
# context requirement did not also silence the real defect.
c = load()
cat = json.load(open(CATALOG))
monthly = [p['id'] for p in cat if p.get('period') == 'monthly'][0]
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
for eid, e in pw['elements']['map'].items():
    if e.get('caption') == 'Plan Yearly':
        e['props']['product']['id'] = monthly
        break
genuine_mism = of(run(c)[1], 'period-claim-mismatch')
check('a genuine mismatch (bare "Yearly" label bound to the monthly product) still '
      'FIRES a blocker after the billing-context restriction',
      len(genuine_mism) == 1 and genuine_mism[0]['severity'] == 'blocker',
      genuine_mism)

print('\nproducts / price integrity')
rc, findings = run(FLOW)
check('foreign-price-variable is SILENT on the fixture (each card cites its own product)',
      len(of(findings, 'foreign-price-variable')) == 0)
check('hardcoded-price is SILENT on the fixture (both cards use price variables)',
      len(of(findings, 'hardcoded-price')) == 0)

# FIRES: rebind one card, leaving its price variable pointing at the old product
c = load()
cat = json.load(open(CATALOG))
other = [p['id'] for p in cat if p.get('period') == 'weekly'][0]
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
for eid, e in pw['elements']['map'].items():
    if e.get('caption') == 'Plan Monthly':
        e['props']['product']['id'] = other
        break
check('foreign-price-variable FIRES when a card cites another product\'s price',
      len(of(run(c)[1], 'foreign-price-variable')) == 1)

# Arity, not presence: a card citing a foreign price variable ALONGSIDE its own is the
# was/now comparison pattern (measured on a real shipped card: onboarding-quiz-
# paywall.json's el_8rfwhBiXQL sells its own product AND shows a struck-through rate
# from another plan) and must stay silent. Only a card with NO reference to its own
# product's price variable is the real defect.
MONTHLY_ID = 'fbc63856-bf3a-45d1-7bee-dd4bcb54b10a'
YEARLY_ID = '6cdd73d5-bdb2-4b2e-c207-784fbcb2f408'


def _find_price_text_eid(pw, product_id):
    for eid, e in pw['elements']['map'].items():
        if e.get('type') == 'text' and product_id in json.dumps(
                (e.get('props') or {}).get('content')):
            return eid
    return None


def _find_hier_node(node, target):
    """Find `target`'s node in a screen's `elements.hierarchy` tree, for tests that
    need to attach a new sibling element into a real card's subtree."""
    if node.get('id') == target:
        return node
    for ch in (node.get('children') or []):
        got = _find_hier_node(ch, target)
        if got:
            return got
    return None


c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
price_eid = _find_price_text_eid(pw, MONTHLY_ID)
check('fixture setup: found Plan Monthly\'s own price text element',
      price_eid is not None)
own_content = pw['elements']['map'][price_eid]['props']['content']
was_node = {'type': 'paragraph', 'content': [
    {'type': 'variable', 'attrs': {'variableId': f'{YEARLY_ID}.prod_price_per_month'}}]}
for loc, vals in list(own_content['values'].items()):
    own_content['values'][loc] = [was_node] + list(vals)
check('foreign-price-variable stays SILENT when the card ALSO cites its own '
      'product (was/now comparison pattern)',
      len(of(run(c)[1], 'foreign-price-variable')) == 0)

c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
price_eid = _find_price_text_eid(pw, MONTHLY_ID)
own_content = pw['elements']['map'][price_eid]['props']['content']
for loc in list(own_content['values']):
    own_content['values'][loc] = [{'type': 'paragraph', 'content': [
        {'type': 'variable',
         'attrs': {'variableId': f'{YEARLY_ID}.prod_price_per_month'}}]}]
foreign_only = of(run(c)[1], 'foreign-price-variable')
check('foreign-price-variable FIRES when the card cites ONLY a foreign price '
      'variable, none of its own', len(foreign_only) == 1, f'got {len(foreign_only)}')
check('foreign-price-variable (own reference removed) is a blocker',
      foreign_only and foreign_only[0]['severity'] == 'blocker')

print('\nproducts / price integrity: six-fixture foreign-price-variable calibration')
# `foreign-price-variable` must be SILENT on every tracked fixture -- including
# onboarding-quiz-paywall.json's el_8rfwhBiXQL, which was the measured false positive
# this fix was written to close. `hardcoded-price` and `period-claim-mismatch` are
# unaffected by this change and must remain silent on all six too.
for _name in ('comparison-paywall.json', 'onboarding-multilocale.json',
              'onboarding-quiz-paywall.json', 'tabs-paywall.json',
              'timeline-anchored.json', 'vpn-timer-draft.json'):
    _findings = run(os.path.join(FIX, _name))[1]
    for _chk in ('foreign-price-variable', 'hardcoded-price', 'period-claim-mismatch'):
        check(f'{_name} is SILENT on {_chk}', len(of(_findings, _chk)) == 0,
              f'got {len(of(_findings, _chk))}')

# FIRES: replace a price variable with a currency literal
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
for eid, e in pw['elements']['map'].items():
    cont = (e.get('props') or {}).get('content')
    if isinstance(cont, dict) and 'values' in cont:
        blob = json.dumps(cont['values'].get('en'))
        if 'variable' in blob:
            e['props']['content'] = {'values': {
                l: '$79.99 / year' for l in ('en', 'sr', 'sr-Latn')}}
            break
hard = of(run(c)[1], 'hardcoded-price')
check('hardcoded-price FIRES on a currency literal with no price variable', len(hard) >= 1)

# SILENT: a zero literal alongside a real variable is legitimate ("$0 during trial")
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
for eid, e in pw['elements']['map'].items():
    if e.get('type') == 'text':
        e.setdefault('props', {})['content'] = {'values': {
            l: '$0 during trial' for l in ('en', 'sr', 'sr-Latn')}}
        break
check('a $0 literal stays SILENT', len(of(run(c)[1], 'hardcoded-price')) == 0)

print('\nproducts / price integrity: hardcoded-price is ELEMENT-scoped, not card-scoped')
# JOB 1 fix: `check_price_integrity` used to compute one text blob for the whole card
# and suppress `hardcoded-price` if the CARD referenced any price variable anywhere.
# Measured false negative: keep the annual card's real price variable, add a sibling
# text element reading "was $99.99" -- 0 findings, fabricated price ships. The fix
# judges each literal against the ELEMENT that carries it.

# FIRES: annual card keeps its real price variable; a sibling element fabricates a
# "was $99.99" literal with no variable of its own.
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
annual_eid = next(eid for eid, e in pw['elements']['map'].items()
                   if e.get('caption') == 'Plan Yearly')
was_eid = 'el_wasFabricatedTest'
pw['elements']['map'][was_eid] = {
    'id': was_eid, 'type': 'text',
    'props': {'content': {'values': {
        l: 'was $99.99' for l in ('en', 'sr', 'sr-Latn')}}}}
card_node = _find_hier_node(pw['elements']['hierarchy'], annual_eid)
check('fixture setup: found the annual card\'s hierarchy node', card_node is not None)
card_node.setdefault('children', []).append({'id': was_eid, 'children': []})
sibling_hard = of(run(c)[1], 'hardcoded-price')
check('hardcoded-price FIRES on a sibling literal even though the card carries a '
      'real price variable elsewhere (element-scoped, not card-scoped)',
      len(sibling_hard) == 1, f'got {len(sibling_hard)}')
check('...anchored at the element that carries the literal, not the card element',
      bool(sibling_hard) and sibling_hard[0]['element'] == was_eid,
      sibling_hard[0]['element'] if sibling_hard else '<no finding>')
check('...and it is reported as a blocker',
      bool(sibling_hard) and sibling_hard[0]['severity'] == 'blocker')

# A reproduced false positive, not a hypothetical: a savings figure written beside
# (never inside) the price-variable element still trips `hardcoded-price`, because
# the guard is element-scoped, not card-scoped: "beside" is the case that FIRES,
# not the silent one. The message must not assert the literal IS the price -- "Save $20" is a
# savings figure, not a price -- so it is worded as a currency amount written into
# the copy, letting the reader judge, never "the price $20".
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
annual_eid = next(eid for eid, e in pw['elements']['map'].items()
                   if e.get('caption') == 'Plan Yearly')
save_eid = 'el_saveTwentyTest'
pw['elements']['map'][save_eid] = {
    'id': save_eid, 'type': 'text',
    'props': {'content': {'values': {
        l: 'Yearly | Save $20 vs monthly' for l in ('en', 'sr', 'sr-Latn')}}}}
card_node = _find_hier_node(pw['elements']['hierarchy'], annual_eid)
card_node.setdefault('children', []).append({'id': save_eid, 'children': []})
save_hard = of(run(c)[1], 'hardcoded-price')
check('hardcoded-price FIRES on a sibling savings figure ("Save $20 vs monthly") '
      'beside the card\'s real price variable -- a reproduced false positive, not '
      'silenced by the same-element guard',
      len(save_hard) == 1 and save_hard[0]['element'] == save_eid,
      save_hard)
check('...and its message never asserts the amount IS the price -- it says the '
      'amount is typed into the text, and lets the reader judge',
      bool(save_hard)
      and 'If it is a price' in save_hard[0]['message']
      and '$20' in save_hard[0]['message']
      and 'the price $20' not in save_hard[0]['message'],
      save_hard[0]['message'] if save_hard else '<no finding>')

# SILENT: same setup, but the sibling's only literal is the legitimate zero amount
# ("$0 during trial"), alongside the card's real price variable elsewhere.
c = load()
pw = [s for s in c['screens'] if s['id'] == 'scr_paywall'][0]
annual_eid = next(eid for eid, e in pw['elements']['map'].items()
                   if e.get('caption') == 'Plan Yearly')
zero_eid = 'el_zeroSiblingTest'
pw['elements']['map'][zero_eid] = {
    'id': zero_eid, 'type': 'text',
    'props': {'content': {'values': {
        l: '$0 during trial' for l in ('en', 'sr', 'sr-Latn')}}}}
card_node = _find_hier_node(pw['elements']['hierarchy'], annual_eid)
card_node.setdefault('children', []).append({'id': zero_eid, 'children': []})
check('a $0 sibling stays SILENT under element scoping, with a real price variable '
      'elsewhere in the same card',
      len(of(run(c)[1], 'hardcoded-price')) == 0)

# SILENT (brief regression): the untouched fixture, where both cards legitimately use
# price variables and carry no literal at all, must still report nothing.
check('hardcoded-price is still SILENT on the untouched fixture '
      '(both cards use price variables, no literals)',
      len(of(run(FLOW)[1], 'hardcoded-price')) == 0)

print('\nlocalization')
rc, findings = run(FLOW)
check('empty-translation is SILENT on the fixture', len(of(findings, 'empty-translation')) == 0)
unt = of(findings, 'untranslated')
# RULING (overrides the brief): the fixture's 2 untranslated values ("Nimbus",
# "Nimbus Plus") are identical in BOTH non-base locales (sr and sr-Latn), so a
# per-locale finding would emit 2 -- this repeats the coverage table instead of
# adding to it. `check_localization` emits exactly ONE grouped finding for the whole
# flow, carrying the per-locale counts and up to 4 examples in its message.
check('untranslated FIRES once, grouped, for the brand name', len(unt) == 1, f'got {len(unt)}')
check('untranslated is a risk, never a blocker', bool(unt) and unt[0]['severity'] == 'risk')
check('untranslated names its examples', bool(unt) and 'Nimbus' in unt[0]['message'])

# A language whose every text repeats the default language's is NOT translated, and its
# repeats are not brand names: the finding and the table note say the language is not
# translated, and the note never calls a value "the same in every language" when another
# language translates it.
def _copy_default(o, code):
    if isinstance(o, dict):
        v = o.get('values')
        if isinstance(v, dict) and 'en' in v and code in v:
            v[code] = copy.deepcopy(v['en'])
        for x in o.values():
            _copy_default(x, code)
    elif isinstance(o, list):
        for x in o:
            _copy_default(x, code)


_c = load()
_copy_default(_c, 'sr')
_unt = of(run(_c)[1], 'untranslated')
_names = audit_mod.locale_names(_c)
_sr, _srl = _names.get('sr', 'sr'), _names.get('sr-Latn', 'sr-Latn')
check('a language copied from the default is named as not translated',
      len(_unt) == 1 and f'{_sr} is not translated' in _unt[0]['message'],
      _unt[0]['message'] if _unt else '<no finding>')
check('...and the finding no longer calls the repeats brand names',
      bool(_unt) and 'brand' not in _unt[0]['message'])
with tempfile.TemporaryDirectory() as _tmp:
    _p = os.path.join(_tmp, 'c.json')
    json.dump(_c, open(_p, 'w'))
    _txt = subprocess.run([sys.executable, AUDIT, _p, '--report'],
                          capture_output=True, text=True).stdout
check('the language note names the untranslated language',
      bool(re.search(rf"\b{re.escape(_sr)} (is not|isn't) translated", _txt)), _txt[-600:])
check('the language note does not name the translated one',
      not re.search(rf"{re.escape(_srl)} (is not|isn't) translated", _txt))
# A word only some languages repeat may be that language's own word (Italian "Privacy"), so
# the note names those languages and leaves that open, never "translate it" outright.
_c = load()
_vals = next(v for v in audit_mod._localizable_values(_c, ['en', 'sr', 'sr-Latn'])
             if {'en', 'sr', 'sr-Latn'} <= set(v)
             and len(audit_mod.flat_text(v['en'], 'en')) > 3
             and audit_mod.flat_text(v['sr-Latn'], 'sr-Latn') != audit_mod.flat_text(v['en'], 'en'))
_word = audit_mod.flat_text(_vals['en'], 'en')
_vals['sr'] = copy.deepcopy(_vals['en'])
with tempfile.TemporaryDirectory() as _tmp:
    _p = os.path.join(_tmp, 'c.json')
    json.dump(_c, open(_p, 'w'))
    _txt = subprocess.run([sys.executable, AUDIT, _p, '--report'],
                          capture_output=True, text=True).stdout
_note = next((l for l in _txt.splitlines()
              if l.startswith('  ') and _word[:30] in l and 'same as' in l), '')
check('a word some languages repeat: the note names the language that repeats it',
      f'in {_sr}' in _note and _srl not in _note.split(':')[0], _note)
check('...and allows that the language uses the same word',
      'uses the same word' in _note and 'translate it unless it' not in _note, _note)

_rtxt = subprocess.run([sys.executable, AUDIT, FLOW, '--report'],
                       capture_output=True, text=True).stdout
check('the untouched fixture still reads its repeats as a brand name',
      'right for a brand or product name' in _rtxt
      and not re.search(r"(is not|isn't) translated", _rtxt))

# An EMPTIED translation -- a paragraph holding only an empty `text` node, which is what an
# emptied editor emits -- is the catalog's "missing": it falls back to the default locale's
# text, so the field is NOT blank there. It counts as missing and is never a blank-field
# blocker. A value that is not empty by that rule and still shows nothing (whitespace only)
# IS blank, and that is what empty-translation is for.
def _set_first_sr(o, value):
    if isinstance(o, dict):
        if 'values' in o and isinstance(o['values'], dict) and {'en', 'sr'} <= set(o['values']):
            o['values']['sr'] = value
            return True
        return any(_set_first_sr(v, value) for v in o.values())
    if isinstance(o, list):
        return any(_set_first_sr(v, value) for v in o)
    return False


def _para(text):
    return [{'type': 'paragraph', 'content': [{'type': 'text', 'text': text}]}]


c = load()
check('fixture setup: an emptied translation was actually injected',
      _set_first_sr(c, _para('')))
_before = audit_mod.locale_coverage(load())[0]['sr']['missing']
_after = audit_mod.locale_coverage(c)[0]['sr']['missing']
check('an emptied value counts as MISSING, because it falls back to the default locale',
      _after == _before + 1, f'{_before} -> {_after}')
check('...and is not reported as a blank field',
      len(of(run(c)[1], 'empty-translation')) == 0)

c = load()
check('fixture setup: a whitespace-only translation was actually injected',
      _set_first_sr(c, _para('   ')))
_empty_tr = of(run(c)[1], 'empty-translation')
check('empty-translation FIRES on a value that is present and shows nothing',
      len(_empty_tr) == 1,
      f'got {len(_empty_tr)}')
check('empty-translation is a blocker',
      bool(_empty_tr) and _empty_tr[0]['severity'] == 'blocker')

# A per-locale VIDEO value is `{previewUrl, videoUrl}`: a filled one shows its video, so it
# is never a blank field. A blank-looking address (whitespace only) still shows nothing.
def _video(url):
    return {'previewUrl': 'https://x/p.jpg', 'videoUrl': url}


def _set_first_pair(o, en, sr):
    if isinstance(o, dict):
        if 'values' in o and isinstance(o['values'], dict) and {'en', 'sr'} <= set(o['values']):
            o['values']['en'], o['values']['sr'] = en, sr
            return True
        return any(_set_first_pair(v, en, sr) for v in o.values())
    if isinstance(o, list):
        return any(_set_first_pair(v, en, sr) for v in o)
    return False


c = load()
check('fixture setup: a filled video value was actually injected',
      _set_first_pair(c, _video('https://x/v.mp4'), _video('https://x/v-sr.mp4')))
check('a filled video value is SILENT on empty-translation',
      len(of(run(c)[1], 'empty-translation')) == 0,
      f'got {len(of(run(c)[1], "empty-translation"))}')
c = load()
check('fixture setup: a whitespace video address was actually injected',
      _set_first_pair(c, _video('https://x/v.mp4'), _video('   ')))
check('a video value with a whitespace-only address still FIRES',
      len(of(run(c)[1], 'empty-translation')) == 1,
      f'got {len(of(run(c)[1], "empty-translation"))}')

# SILENT: a price element has no literal text by construction -- a variable-only
# field must never be reported as an empty translation.
check('a variable-only field is not reported empty',
      len(of(run(FLOW)[1], 'empty-translation')) == 0)

# SILENT: CONDITIONAL TEXT. A personalization payoff's copy is a `switch` nested inside
# the locale, not a block array, so a richtext-shaped reader sees nothing there. Measured
# firing a BLOCKER on three legitimate fields of a real onboarding flow before the fix --
# the third instance of this trap, after variable-only content and per-locale images.
def _switch_val(text):
    return {'_localizable': True, 'values': {'en': {
        'type': 'switch',
        'cases': [[{'type': '==', 'left': {'type': 'var',
                                           'variableId': 'goal.selectedOptionId'},
                    'right': {'type': 'const', 'value': 'a'}},
                   {'type': 'const', 'value': [{'type': 'paragraph', 'content': [
                       {'type': 'text', 'text': text, 'attrs': {}}]}]}]],
        'default': {'type': 'const', 'value': [{'type': 'paragraph', 'content': [
            {'type': 'text', 'text': text, 'attrs': {}}]}]}}}}


c = load(FLOW)
_target = None
for _s in c['screens']:
    for _e in _s['elements']['map'].values():
        if _e.get('type') == 'text' and isinstance(_e['props'].get('content'), dict):
            _target = _e
            break
    if _target:
        break
_target['props']['content'] = _switch_val('Your plan for falling asleep faster')
check('fixture setup: a conditional-text value was actually injected', _target is not None)
check('conditional text is SILENT on empty-translation',
      len(of(run(c)[1], 'empty-translation')) == 0,
      f'got {len(of(run(c)[1], "empty-translation"))}')

# FIRES: the branches are recursed rather than the type merely accepted, so a switch
# whose branches are all empty is still an empty translation.
c = load(FLOW)
_target2 = None
for _s in c['screens']:
    for _e in _s['elements']['map'].values():
        if _e.get('type') == 'text' and isinstance(_e['props'].get('content'), dict):
            _target2 = _e
            break
    if _target2:
        break
_target2['props']['content'] = _switch_val('')
check('an all-empty conditional-text switch still FIRES',
      len(of(run(c)[1], 'empty-translation')) == 1,
      f'got {len(of(run(c)[1], "empty-translation"))}')

# A field whose default-locale text has no letters (a lone price variable, "50%") falls
# back to that same text, so a locale without it is not missing a translation.
def _drop_first_sr(o, en_value):
    if isinstance(o, dict):
        if 'values' in o and isinstance(o['values'], dict) and {'en', 'sr'} <= set(o['values']):
            o['values']['en'] = en_value
            del o['values']['sr']
            return True
        return any(_drop_first_sr(v, en_value) for v in o.values())
    if isinstance(o, list):
        return any(_drop_first_sr(v, en_value) for v in o)
    return False


_base_cov = audit_mod.locale_coverage(load())[0]['sr']['missing']
c = load()
check('fixture setup: a letterless default with no sr value was injected',
      _drop_first_sr(c, _para('50%')))
check('a letterless field missing in a locale is NOT counted missing',
      audit_mod.locale_coverage(c)[0]['sr']['missing'] == _base_cov)
check('...and raises no missing-translation', not of(run(c)[1], 'missing-translation'))
c = load()
_drop_first_sr(c, [{'type': 'paragraph', 'content': [
    {'type': 'variable', 'attrs': {'id': 'product.price'}}]}])
check('a lone-variable field missing in a locale is NOT counted missing',
      audit_mod.locale_coverage(c)[0]['sr']['missing'] == _base_cov)
c = load()
_drop_first_sr(c, _para('Save 50%'))
check('a field with words missing in a locale still counts missing',
      audit_mod.locale_coverage(c)[0]['sr']['missing'] == _base_cov + 1)
check('...and still raises missing-translation', len(of(run(c)[1], 'missing-translation')) >= 1)

print('\nlocalization: delegation to verify-config.py (Step 5)')
# A MISSING locale key (one field, present in some locales and absent in this one) is
# already reported by verify-config.py, per field. `locale_coverage` may COUNT it for
# the table, but `check_localization` must NOT turn it into a finding of its own --
# that would duplicate verify-config.py's report.
VERIFY_CONFIG = os.path.join(ROOT, 'plugin', 'skills', 'flow-generator', 'references',
                             'verify-config.py')
# Dropped in the STORED document (a catalog entry loses its `sr`), since verify-config.py
# checks what is stored.
c = json.load(open(FLOW))
done = False
for _e in c['localization']['content'].values():
    if {'en', 'sr'} <= set(_e.get('values') or {}) and _e.get('kind') == 'rich-text':
        del _e['values']['sr']
        done = True
        break
check('fixture setup: a locale key was actually dropped', done)
with tempfile.TemporaryDirectory() as tmp:
    missing_key_path = os.path.join(tmp, 'missing-key.json')
    json.dump(c, open(missing_key_path, 'w'))
    verify_out = subprocess.run(
        [sys.executable, VERIFY_CONFIG, missing_key_path],
        capture_output=True, text=True)
check('verify-config.py reports the missing key itself',
      'untranslated' in (verify_out.stdout + verify_out.stderr),
      (verify_out.stdout + verify_out.stderr)[:300])
loc_findings = [f for f in (run(c)[1] or []) if f['family'] == 'localization']
check('audit-flow.py does not duplicate a missing-key finding of its own '
      '(no `missing`-based check present for a single dropped key)',
      not any(f['check'] in ('locale-entirely-empty',) for f in loc_findings)
      and len(of(loc_findings, 'empty-translation')) == 0,
      [f['check'] for f in loc_findings])

print('\nlocalization: six-fixture calibration')
# `empty-translation` must be SILENT on every real, single-locale fixture. Measured
# false positive before `_has_content` learned the image-value shape: a per-locale
# IMAGE value is a bare `{'id', 'url'}` object with no `type` discriminator at all, so
# the richtext-only walk (`node_kinds`/`flat_text`) saw nothing and called a real,
# filled image asset empty -- on onboarding-quiz-paywall.json and vpn-timer-draft.json.
for _name in ('comparison-paywall.json', 'onboarding-quiz-paywall.json',
              'tabs-paywall.json', 'timeline-anchored.json', 'vpn-timer-draft.json'):
    _findings = run(os.path.join(FIX, _name))[1]
    check(f'{_name} is SILENT on empty-translation',
          len(of(_findings, 'empty-translation')) == 0,
          f'got {len(of(_findings, "empty-translation"))}')
    check(f'{_name} is SILENT on locale-entirely-empty',
          len(of(_findings, 'locale-entirely-empty')) == 0,
          f'got {len(of(_findings, "locale-entirely-empty"))}')

print('\nperiod vocabulary (direct)')
VOCAB = os.path.join(ROOT, 'plugin', 'skills', 'flow-audit', 'references', 'audit-flow.py')
for text, want, why in CASES:
    got = subprocess.run(
        [sys.executable, '-c',
         'import importlib.util,sys,json;'
         f'spec=importlib.util.spec_from_file_location("a", {VOCAB!r});'
         'm=importlib.util.module_from_spec(spec);'
         'sys.dont_write_bytecode=True;spec.loader.exec_module(m);'
         f'print(json.dumps(sorted(m.period_terms({text!r}))))'],
        capture_output=True, text=True).stdout.strip()
    check(why, got == json.dumps(sorted(want)), f'{text!r} -> {got}, wanted {sorted(want)}')

print('\nplaceholders')
rc, findings = run(FLOW)
check('placeholder-copy is SILENT on the fixture', len(of(findings, 'placeholder-copy')) == 0)

for text in ('Lorem ipsum dolor sit amet', 'TODO write this', 'Your headline here'):
    c = load()
    for s in c['screens']:
        for eid, e in s['elements']['map'].items():
            if e.get('type') == 'text':
                e.setdefault('props', {})['content'] = {
                    'values': {l: text for l in ('en', 'sr', 'sr-Latn')}}
                break
        break
    check(f'placeholder-copy FIRES on {text!r}',
          len(of(run(c)[1], 'placeholder-copy')) == 1)

# SILENT: real copy that merely contains a placeholder-ish word
c = load()
for s in c['screens']:
    for eid, e in s['elements']['map'].items():
        if e.get('type') == 'text':
            e.setdefault('props', {})['content'] = {'values': {
                l: 'Sample a new workout every week' for l in ('en', 'sr', 'sr-Latn')}}
            break
    break
check('real copy containing "sample" stays SILENT',
      len(of(run(c)[1], 'placeholder-copy')) == 0)

print('\nvariables')
rc, findings = run(FLOW)
check('variable-no-consumer is SILENT on the fixture', len(of(findings, 'variable-no-consumer')) == 0)

# FIRES: a `setVariable` action whose target is never read anywhere else in the flow.
c = load()
s0 = c['screens'][0]
eid0 = next(iter(s0['elements']['map']))
s0['elements']['map'][eid0]['interactions'] = [
    {'id': 'int_test', 'trigger': 'tap', 'actions': [
        {'id': 'act_test', 'type': 'setVariable',
         'payload': {'id': 'test.orphan', 'value': {'type': 'const', 'value': 'x'}}}]}]
check('variable-no-consumer FIRES on an orphaned setVariable',
      len(of(run(c)[1], 'variable-no-consumer')) == 1)

# SILENT: the same producer, plus a real consumer (a `var` predicate) elsewhere in the
# same flow -- proves the check reads structurally rather than by a raw substring count,
# which is what the brief's first draft did and what made it too crude to calibrate.
c2 = load()
s0 = c2['screens'][0]
eid0 = next(iter(s0['elements']['map']))
s0['elements']['map'][eid0]['interactions'] = [
    {'id': 'int_test', 'trigger': 'tap', 'actions': [
        {'id': 'act_test', 'type': 'setVariable',
         'payload': {'id': 'test.orphan', 'value': {'type': 'const', 'value': 'x'}}},
        {'id': 'act_test2', 'type': 'conditional', 'payload': {
            'type': 'switch', 'cases': [[
                {'type': '&&', 'predicates': [
                    {'left': {'type': 'var', 'variableId': 'test.orphan'},
                     'type': '==', 'right': {'type': 'const', 'value': 'x'}}]},
                {'type': 'const', 'value': [{'id': '', 'type': 'nothing'}]}]],
            'default': {'type': 'const', 'value': [{'id': '', 'type': 'nothing'}]}}}]}]
check('variable-no-consumer stays SILENT when a predicate elsewhere reads the variable',
      len(of(run(c2)[1], 'variable-no-consumer')) == 0)

# The schema's payload is a LIST of `assign` expressions (`flowkit.set_variable` emits it);
# reading it as an object crashed the whole audit on published flows.
c3 = load()
s0 = c3['screens'][0]
eid0 = next(iter(s0['elements']['map']))
s0['elements']['map'][eid0]['interactions'] = [
    {'id': 'int_test', 'trigger': 'tap', 'actions': [
        {'id': 'act_test', 'type': 'setVariable', 'payload': [
            {'type': 'assign', 'left': {'type': 'var', 'variableId': 'test.orphan'},
             'right': {'type': 'const', 'value': 'x'}}]}]}]
rc3, f3 = run(c3)
check('a list-shaped setVariable payload does not crash the audit', rc3 in (0, 1), f'rc {rc3}')
check('variable-no-consumer FIRES on an orphaned list-shaped setVariable',
      len(of(f3 or [], 'variable-no-consumer')) == 1)

print('\nplaceholders + variables: six-fixture calibration')
# `onboarding-multilocale.json` (== FLOW) is covered by the "is SILENT on the fixture"
# checks above; this loop covers the other five real, shipped exports. A firing here is
# a false positive to fix, never a finding to report -- see the narrowing note on
# `check_variables` for why the `groupId`-as-producer idea from the brief's first draft
# was dropped rather than patched: `tabs-paywall.json`'s `tabs` group (3 members, a
# `tab-item` selection with no readable variable at all) and
# `onboarding-multilocale.json`'s own `notify` group (1 member, a plain toggle) both
# would have fired under every consumer-detection method tried, alongside real,
# genuinely-consumed groups (`products`/`plans`/`quiz`) that must not.
for _name in ('comparison-paywall.json', 'onboarding-quiz-paywall.json', 'tabs-paywall.json',
              'timeline-anchored.json', 'vpn-timer-draft.json'):
    _findings = run(os.path.join(FIX, _name))[1]
    check(f'{_name} is SILENT on placeholder-copy',
          len(of(_findings, 'placeholder-copy')) == 0,
          f'got {len(of(_findings, "placeholder-copy"))}')
    check(f'{_name} is SILENT on variable-no-consumer',
          len(of(_findings, 'variable-no-consumer')) == 0,
          f'got {len(of(_findings, "variable-no-consumer"))}')

print('\nreport')
r = subprocess.run([sys.executable, AUDIT, FLOW, '--catalog', CATALOG, '--report',
                    '--name', 'Nimbus onboarding', '--flow-id', 'abc', '--status',
                    'publication_failed'], capture_output=True, text=True)
txt = r.stdout
lines_ = txt.strip().splitlines()
verdict_line = lines_[0]
check('the verdict is the first line, in bold',
      verdict_line.startswith('**') and verdict_line.endswith('**'), verdict_line)
check('the verdict line says not ready and how many things to fix',
      verdict_line == '**Not ready to publish yet: 2 things to fix first.**',
      verdict_line)
check('the header names the flow and its status as the dashboard shows it',
      lines_[1].startswith('Nimbus onboarding · Failed · '), lines_[1])
check('a clickable flow url is printed, not a bare uuid',
      'https://app.adapty.io/flows/abc/builder' in txt)
check('while blockers remain, the check-it-yourself list is held back',
      '**Check these yourself' not in txt, txt[-600:])
check('there is no gate-status section',
      'verify-config' not in txt and 'GATES' not in txt and 'validate' not in txt)
check('the languages table is printed, with languages by name, not code',
      '**Languages**' in txt and 'Serbian (Latin)' in txt and 'sr-Latn' not in txt, txt)
check('report mode still exits 1 when blockers fired', r.returncode == 1)
check('the offer describes the outcome and asks, never names a skill',
      'I can fix' in txt and 'Want me to?' in txt and 'flow-generator' not in txt)
check('the verdict line is comfortably short', len(verdict_line) < 120, verdict_line)

# Every fixture's report opens with one of the three verdicts, names no element id,
# and never names another skill -- the reader knows screens by their builder names.
VERDICTS = re.compile(r'^\*\*(Not ready to publish yet: \d+ things? to fix first\.'
                      r'|Almost ready: \d+ things? I could not check\.'
                      r'|Ready to publish\.)\*\*$')
for _fname in sorted(os.listdir(FIX)):
    if not _fname.endswith('.json'):
        continue
    _r_all = subprocess.run([sys.executable, AUDIT, os.path.join(FIX, _fname),
                              '--catalog', CATALOG, '--report'],
                             capture_output=True, text=True)
    _first = _r_all.stdout.splitlines()[0] if _r_all.stdout else ''
    check(f'{_fname}: the report opens with one of the three verdicts',
          bool(VERDICTS.match(_first)), _first)
    check(f'{_fname}: no element id reaches the report',
          not re.search(r'\bel_\w+', _r_all.stdout), _r_all.stdout[:400])
    check(f'{_fname}: no skill name reaches the report',
          'flow-generator' not in _r_all.stdout and 'flow-audit' not in _r_all.stdout)

# Two SEPARATE merged findings (Terms and Privacy under different parents) stay two
# findings in the report and are counted as two things to fix.
two_legal_gaps = {
    'screens': [{'id': 'scr_pay', 'elements': {
        'map': {
            'el_buy': {
                'type': 'text', 'props': {'content': {'values': {'en': 'Continue'}}},
                'interactions': [{'id': 'i_buy', 'trigger': 'tap', 'actions': [
                    {'id': 'a_buy', 'type': 'purchase', 'payload': {}}]}]},
            'el_terms': {
                'type': 'text', 'props': {'content': {'values': {'en': 'Terms'}}}},
            'el_privacy': {
                'type': 'text', 'props': {'content': {'values': {'en': 'Privacy'}}}},
        },
        'hierarchy': {'id': 'el_root', 'children': [
            {'id': 'el_buy', 'children': []},
            {'id': 'el_group_a', 'children': [{'id': 'el_terms', 'children': []}]},
            {'id': 'el_group_b', 'children': [{'id': 'el_privacy', 'children': []}]},
        ]},
    }}],
    'locales': [], 'defaultLocale': 'en'}
with tempfile.TemporaryDirectory() as tmp:
    _tlg_path = os.path.join(tmp, 'two_legal_gaps.json')
    json.dump(two_legal_gaps, open(_tlg_path, 'w'))
    _rc_tlg, _findings_tlg = run(_tlg_path, catalog=None)
    _r_cmp = subprocess.run([sys.executable, AUDIT, _tlg_path, '--report'],
                            capture_output=True, text=True)
check('fixture setup: two dead-affordance findings (Terms, Privacy) under different '
      'parents, both merging with a legal-link check',
      len(of(_findings_tlg, 'dead-affordance')) == 2, _findings_tlg)
check('two separate merged legal-link findings print as two numbered findings',
      len(re.findall(r'^\d+\. "(Terms|Privacy)" looks like', _r_cmp.stdout, re.M)) == 2,
      _r_cmp.stdout)

# DEFECT 2 -- a dead row that already explains the missing restore/terms/privacy
# actions is one defect, not four: the renderer collapses them, so this fixture
# reports exactly 2 things to fix.
blocker_count = int(re.search(r'(\d+) things? to fix', verdict_line).group(1))
check('this fixture reports exactly 2 blockers after the dead-affordance collapse',
      blocker_count == 2, verdict_line)
_fix_section = txt.split('**Fix before publishing**', 1)[1].split('**', 1)[0]
check('the Fix before publishing section prints exactly 2 numbered findings',
      len(re.findall(r'^\d+\.', _fix_section, re.M)) == 2, _fix_section)

# The underlying checks stay independent: a flow missing a restore action but with NO
# dead-affordance row of its own must still report its OWN `no-restore` blocker --
# collapsing is a display-only merge, never a suppression.
no_dead_row = {
    'screens': [{'id': 'scr_pay', 'elements': {'map': {
        'el_buy': {
            'type': 'text', 'props': {'content': {'values': {'en': 'Continue'}}},
            'interactions': [{'id': 'i_buy', 'trigger': 'tap', 'actions': [
                {'id': 'a_buy', 'type': 'purchase', 'payload': {}}]}]},
        'el_terms': {
            'type': 'text', 'props': {'content': {'values': {'en': 'Terms'}}},
            'interactions': [{'id': 'i_terms', 'trigger': 'tap', 'actions': [
                {'id': 'a_terms', 'type': 'openUrl',
                 'payload': {'url': 'https://adapty.io/terms'}}]}]},
        'el_privacy': {
            'type': 'text', 'props': {'content': {'values': {'en': 'Privacy'}}},
            'interactions': [{'id': 'i_privacy', 'trigger': 'tap', 'actions': [
                {'id': 'a_privacy', 'type': 'openUrl',
                 'payload': {'url': 'https://adapty.io/privacy'}}]}]},
        'el_close': {
            'type': 'text', 'props': {'content': {'values': {'en': ''}}},
            'interactions': [{'id': 'i_close', 'trigger': 'tap', 'actions': [
                {'id': 'a_close', 'type': 'closeFlow', 'payload': {}}]}]},
    }}}],
    'locales': [], 'defaultLocale': 'en'}
with tempfile.TemporaryDirectory() as tmp:
    nd_path = os.path.join(tmp, 'no_dead_row.json')
    json.dump(no_dead_row, open(nd_path, 'w'))
    rc_nd, findings_nd = run(nd_path, catalog=None)
    rnd = subprocess.run([sys.executable, AUDIT, nd_path, '--report'],
                        capture_output=True, text=True)
check('no dead-affordance row fires on this config',
      len(of(findings_nd, 'dead-affordance')) == 0, findings_nd)
check('the missing restore action still fires its own blocker',
      len(of(findings_nd, 'no-restore')) == 1, findings_nd)
check('the report surfaces the un-merged restore blocker on its own',
      rnd.stdout.startswith('**Not ready to publish yet: 1 thing to fix first.**')
      and "1. There's no way to restore a purchase." in rnd.stdout, rnd.stdout[:300])

_audit_src = open(AUDIT).read()
_labels_block = _audit_src.split('CHECK_LABELS = {', 1)[1].split('\n}', 1)[0]
check("CHECK_LABELS carries a 'dead-affordance-merged' entry -- a defensive guard "
      'against a future unlabelled merge, not something reachable today',
      "'dead-affordance-merged':" in _labels_block)

print('\nDEFECT 1 -- sibling dead affordances collapse in the report')
# comparison-paywall.json: "Restore", "Terms" and "Privacy" are three SIBLING
# elements sharing one parent -- one thing a user recognises (a dead row), not
# three. `--json` keeps all three; only `--report` collapses them.
cmp_fixture = os.path.join(FIX, 'comparison-paywall.json')
rc_cmp2, findings_cmp2 = run(cmp_fixture)
check('comparison-paywall.json still raises 3 separate dead-affordance findings in '
      '--json (the collapse is report-only)',
      len(of(findings_cmp2, 'dead-affordance')) == 3,
      f'got {len(of(findings_cmp2, "dead-affordance"))}')

# The fixture's fonts carry real, malformed Android names, so the fonts family adds its
# own blocker; this case counts the collapse, so it reads a copy without fonts. The texts'
# references go too: a reference the copy lacks is a font-names-unchecked question.
def _without_fonts(c):
    c['_meta']['fonts'] = []

    def drop(o):
        if isinstance(o, dict):
            if isinstance(o.get('family'), dict):
                del o['family']
            for v in o.values():
                drop(v)
        elif isinstance(o, list):
            for v in o:
                drop(v)
    drop(c)
    return c


_cmp_nofonts = _without_fonts(json.load(open(cmp_fixture)))
with tempfile.TemporaryDirectory() as _tmp:
    _cmp_path = os.path.join(_tmp, 'c.json')
    json.dump(_cmp_nofonts, open(_cmp_path, 'w'))
    r_cmp2 = subprocess.run([sys.executable, AUDIT, _cmp_path, '--catalog', CATALOG,
                              '--report'], capture_output=True, text=True)
cmp_txt = r_cmp2.stdout
cmp_blocker_count = int(re.search(r'(\d+) things? to fix', cmp_txt.splitlines()[0]).group(1))
check('comparison-paywall.json reports exactly 2 blockers after the sibling '
      'dead-affordance collapse (1 merged dead row + 1 product-not-in-catalog, '
      'down from 4)', cmp_blocker_count == 2, cmp_txt.splitlines()[0])
check('comparison-paywall.json prints exactly 2 numbered findings',
      len(re.findall(r'^\d+\.', cmp_txt.split('**What happens next**')[0], re.M)) == 2,
      cmp_txt)
check('comparison-paywall.json prints exactly ONE merged row finding',
      len(re.findall(r'^\d+\. .* look like .*none has an On Tap action', cmp_txt, re.M)) == 1,
      cmp_txt)
cmp_finding1 = cmp_txt.split('\n1. ', 1)[1].split('\n2.', 1)[0]
check('the collapsed sibling finding names all three affordances by their own text',
      all(f'"{w}"' in cmp_finding1 for w in ('Restore', 'Terms', 'Privacy')),
      cmp_finding1)
check('...and tells the user what to give each one, in builder terms',
      '"Restore" a "Restore purchases" action' in cmp_finding1
      and '"Open URL"' in cmp_finding1, cmp_finding1)

print('\nDEFECT 2 -- the single-affordance fix line wording')
for _fname in sorted(os.listdir(FIX)):
    if not _fname.endswith('.json'):
        continue
    _r_fix = subprocess.run([sys.executable, AUDIT, os.path.join(FIX, _fname),
                              '--catalog', CATALOG, '--report'],
                             capture_output=True, text=True)
    check(f'{_fname}: no fix line reads "into one tappable element"',
          'into one tappable element' not in _r_fix.stdout, _r_fix.stdout)

one_word = {
    'screens': [{'id': 'scr_pay', 'elements': {'map': {
        'el_buy': {
            'type': 'text', 'props': {'content': {'values': {'en': 'Continue'}}},
            'interactions': [{'id': 'i_buy', 'trigger': 'tap', 'actions': [
                {'id': 'a_buy', 'type': 'purchase', 'payload': {}}]}]},
        'el_restore': {
            'type': 'text', 'props': {'content': {'values': {'en': 'Restore'}}}},
        'el_terms': {
            'type': 'text', 'props': {'content': {'values': {'en': 'Terms'}}},
            'interactions': [{'id': 'i_terms', 'trigger': 'tap', 'actions': [
                {'id': 'a_terms', 'type': 'openUrl',
                 'payload': {'url': 'https://example.com/terms'}}]}]},
        'el_privacy': {
            'type': 'text', 'props': {'content': {'values': {'en': 'Privacy'}}},
            'interactions': [{'id': 'i_privacy', 'trigger': 'tap', 'actions': [
                {'id': 'a_privacy', 'type': 'openUrl',
                 'payload': {'url': 'https://example.com/privacy'}}]}]},
    }}}],
    'locales': [], 'defaultLocale': 'en'}
with tempfile.TemporaryDirectory() as tmp:
    ow_path = os.path.join(tmp, 'one_word.json')
    json.dump(one_word, open(ow_path, 'w'))
    rc_ow, findings_ow = run(ow_path, catalog=None)
    row = subprocess.run([sys.executable, AUDIT, ow_path, '--report'],
                         capture_output=True, text=True)
check('fixture setup: exactly one dead-affordance finding (only "Restore" is dead; '
      'terms/privacy are wired)', len(of(findings_ow, 'dead-affordance')) == 1,
      findings_ow)
check('a single-affordance merge says what to give the element, not to "split" it',
      'Fix: Give it a "Restore purchases" action.' in row.stdout, row.stdout)
check('...and never the old "Split the row into one tappable element" wording',
      'into one tappable element' not in row.stdout, row.stdout)

print('\nsibling grouping is strict on (screen, parent) -- different parents never merge')
two_parents = {
    'screens': [{'id': 'scr_pay', 'elements': {
        'map': {
            'el_buy': {
                'type': 'text', 'props': {'content': {'values': {'en': 'Continue'}}},
                'interactions': [{'id': 'i_buy', 'trigger': 'tap', 'actions': [
                    {'id': 'a_buy', 'type': 'purchase', 'payload': {}}]}]},
            'el_restore': {
                'type': 'text', 'props': {'content': {'values': {'en': 'Restore'}}}},
            'el_terms': {
                'type': 'text', 'props': {'content': {'values': {'en': 'Terms'}}}},
        },
        'hierarchy': {'id': 'el_root', 'children': [
            {'id': 'el_buy', 'children': []},
            {'id': 'el_group_a', 'children': [{'id': 'el_restore', 'children': []}]},
            {'id': 'el_group_b', 'children': [{'id': 'el_terms', 'children': []}]},
        ]},
    }}],
    'locales': [], 'defaultLocale': 'en'}
with tempfile.TemporaryDirectory() as tmp:
    tp_path = os.path.join(tmp, 'two_parents.json')
    json.dump(two_parents, open(tp_path, 'w'))
    rc_tp, findings_tp = run(tp_path, catalog=None)
    r_tp = subprocess.run([sys.executable, AUDIT, tp_path, '--report'],
                          capture_output=True, text=True)
check('fixture setup: two dead-affordance findings under two different parents',
      len(of(findings_tp, 'dead-affordance')) == 2, findings_tp)
check('two dead affordances under DIFFERENT parents stay as two separate merged '
      'findings in the report (never collapsed together)',
      len(re.findall(r'^\d+\. "[^"]+" looks like', r_tp.stdout, re.M)) == 2,
      r_tp.stdout)

print('\ncontract: the collapse never widens the finding dict\'s key set')
check('comparison-paywall.json --json findings keep the exact 7-key contract',
      all(set(f) == {'severity', 'family', 'check', 'screen', 'element', 'message',
                      'fix'} for f in (findings_cmp2 or [])))

# flow-untitled reads the NAME, which is not in the config
r3 = subprocess.run([sys.executable, AUDIT, FLOW, '--json', '--name', 'Untitled'],
                    capture_output=True, text=True)
check('flow-untitled FIRES on a flow still called Untitled',
      len(of(json.loads(r3.stdout)['findings'], 'flow-untitled')) == 1)
r4 = subprocess.run([sys.executable, AUDIT, FLOW, '--json', '--name', 'Nimbus onboarding'],
                    capture_output=True, text=True)
check('flow-untitled is SILENT on a real name',
      len(of(json.loads(r4.stdout)['findings'], 'flow-untitled')) == 0)

r5 = subprocess.run([sys.executable, AUDIT, FLOW, '--json', '--status',
                    'publication_failed'], capture_output=True, text=True)
pf = of(json.loads(r5.stdout)['findings'], 'publication-failed')
check('publication-failed FIRES on --status publication_failed', len(pf) == 1, pf)
check('publication-failed is a question, never a blocker (no cause is knowable here)',
      bool(pf) and pf[0]['severity'] == 'question')
check('publication-failed does not invent a cause -- it names the status the '
      'dashboard shows and points at the Flow Builder, nothing more',
      bool(pf) and 'Failed' in pf[0]['message'] and 'will not guess' in pf[0]['message']
      and 'Flow Builder' in pf[0]['fix'])
for _status in ('draft', 'published', 'archived', None):
    _cmd = [sys.executable, AUDIT, FLOW, '--json']
    if _status:
        _cmd += ['--status', _status]
    _r = subprocess.run(_cmd, capture_output=True, text=True)
    check(f'publication-failed is SILENT when --status is {_status!r}',
          len(of(json.loads(_r.stdout)['findings'], 'publication-failed')) == 0)

with tempfile.TemporaryDirectory() as tmp:
    pf_path = os.path.join(tmp, 'pf_clean.json')
    json.dump({'screens': [], 'locales': [], 'defaultLocale': 'en'}, open(pf_path, 'w'))
    r_pf = subprocess.run([sys.executable, AUDIT, pf_path, '--report', '--status',
                           'publication_failed'], capture_output=True, text=True)
check('a flow with no other findings still reads "Almost ready" once its status is '
      'publication_failed, never "Ready to publish"',
      r_pf.stdout.startswith('**Almost ready') and 'Ready to publish' not in r_pf.stdout,
      r_pf.stdout)
check('the publication_failed run exits 0 -- no blocker fired, only a question',
      r_pf.returncode == 0)

# One non-selling screen with a real closeFlow action: a true negative control.
clean = {
    'screens': [{'id': 'scr_only', 'elements': {'map': {
        'el_close': {
            'type': 'text', 'props': {'content': {'values': {'en': 'Close'}}},
            'interactions': [{'id': 'i_close', 'trigger': 'tap', 'actions': [
                {'id': 'a_close', 'type': 'closeFlow', 'payload': {}}]}]},
    }}}],
    'locales': [], 'defaultLocale': 'en'}
with tempfile.TemporaryDirectory() as tmp:
    clean_path = os.path.join(tmp, 'clean.json')
    json.dump(clean, open(clean_path, 'w'))
    r2 = subprocess.run([sys.executable, AUDIT, clean_path, '--report'],
                        capture_output=True, text=True)
check('a flow with nothing wrong reads "Ready to publish"',
      r2.stdout.startswith('**Ready to publish.**'), r2.stdout[:200])
check('a clean run exits 0', r2.returncode == 0)
check('a clean run offers no fix -- nothing to fix', 'Want me to' not in r2.stdout)

# Zero blockers, open questions: a selling screen with restore and both legal links
# wired, but no closeFlow/navigateBack anywhere (so `no-escape-in-flow` is a
# QUESTION). The bare "Continue" CTA states no period, so the store-review
# `no-period-disclosed` fires too and is numbered after the question, in its own
# advisory section -- kept on purpose, it gives this fixture double duty.
questions_only = {
    'screens': [{'id': 'scr_a', 'elements': {'map': {
        'el_buy': {
            'type': 'text',
            'props': {'content': {'values': {'en': 'Continue'}}},
            'interactions': [{'id': 'i_buy', 'trigger': 'tap', 'actions': [
                {'id': 'a_buy', 'type': 'purchase', 'payload': {}}]}]},
        'el_restore': {
            'type': 'text',
            'props': {'content': {'values': {'en': 'Restore purchases'}}},
            'interactions': [{'id': 'i_restore', 'trigger': 'tap', 'actions': [
                {'id': 'a_restore', 'type': 'restorePurchases', 'payload': {}}]}]},
        'el_terms': {
            'type': 'text',
            'props': {'content': {'values': {'en': 'Terms'}}},
            'interactions': [{'id': 'i_terms', 'trigger': 'tap', 'actions': [
                {'id': 'a_terms', 'type': 'openUrl',
                 'payload': {'url': 'https://adapty.io/terms'}}]}]},
        'el_privacy': {
            'type': 'text',
            'props': {'content': {'values': {'en': 'Privacy'}}},
            'interactions': [{'id': 'i_privacy', 'trigger': 'tap', 'actions': [
                {'id': 'a_privacy', 'type': 'openUrl',
                 'payload': {'url': 'https://adapty.io/privacy'}}]}]},
    }}}],
    'locales': [], 'defaultLocale': 'en'}
with tempfile.TemporaryDirectory() as tmp:
    q_path = os.path.join(tmp, 'q.json')
    json.dump(questions_only, open(q_path, 'w'))
    rq = subprocess.run([sys.executable, AUDIT, q_path, '--report'],
                        capture_output=True, text=True)
check('a flow with only open questions reads "Almost ready: 1 thing I could not check"',
      rq.stdout.startswith('**Almost ready: 1 thing I could not check.**'),
      rq.stdout[:300])
check('a questions-only run still exits 0 -- no blocker fired', rq.returncode == 0)

single = {'screens': [], 'locales': [{'id': 'en', 'code': 'en'}], 'defaultLocale': 'en'}
with tempfile.TemporaryDirectory() as tmp:
    s_path = os.path.join(tmp, 's.json')
    json.dump(single, open(s_path, 'w'))
    rs = subprocess.run([sys.executable, AUDIT, s_path, '--report'],
                        capture_output=True, text=True)
check('a single-language flow has no languages table',
      '**Languages**' not in rs.stdout)
check('the header singularizes "1 language", never "1 languages"',
      '1 language' in rs.stdout and '1 languages' not in rs.stdout, rs.stdout[:200])
check('the header still pluralizes "0 screens" (count != 1)',
      '0 screens' in rs.stdout, rs.stdout[:200])

one_each = {
    'screens': [{'id': 'scr_only', 'elements': {'map': {
        'el_p': {'type': 'text', 'props': {
            'content': {'values': {'en': 'Plan'}},
            'product': {'id': 'fbc63856-bf3a-45d1-7bee-dd4bcb54b10a'}},
            'interactions': [{'id': 'i_p', 'trigger': 'tap', 'actions': [
                {'id': 'a_p', 'type': 'purchase', 'payload': {}}]}]},
    }}}],
    'locales': [], 'defaultLocale': 'en'}
with tempfile.TemporaryDirectory() as tmp:
    oe_path = os.path.join(tmp, 'one_each.json')
    json.dump(one_each, open(oe_path, 'w'))
    r_oe = subprocess.run([sys.executable, AUDIT, oe_path, '--report'],
                          capture_output=True, text=True)
check('the header prints "1 screen" and "1 product", singular',
      '1 screen ' in r_oe.stdout and '1 screens' not in r_oe.stdout
      and '1 product' in r_oe.stdout and '1 products' not in r_oe.stdout,
      r_oe.stdout[:200])

# A store gap the app ships on is a blocker the agent can fix once it has the ID: the
# offer asks for it, and the fix line offers the add before the dashboard.
r_ids = subprocess.run([sys.executable, AUDIT, FLOW, '--catalog', CATALOG, '--report',
                        '--stores', 'ios,android'], capture_output=True, text=True)
ids_next = r_ids.stdout.split('**What happens next**', 1)[1] if '**What happens next**' in r_ids.stdout else ''
check('a store-gap blocker is in the offer, which asks for the store product IDs',
      'For the products, send me the Google Play product IDs.' in ids_next, ids_next)
check('...and not in the dashboard line', 'yours to do in the Adapty dashboard' not in ids_next,
      ids_next)
check('...and its fix offers the add first, the dashboard second',
      'and I can add them to the products, or add them in the Adapty dashboard' in r_ids.stdout
      or 'and I can add it to the product, or add it in the Adapty dashboard' in r_ids.stdout,
      r_ids.stdout)

rboth = subprocess.run([sys.executable, AUDIT, FLOW, '--report', '--json'],
                       capture_output=True, text=True)
check('--report and --json together is a usage error',
      rboth.returncode == 2 and rboth.stdout == '')

print('\nwhat happens next')
# `txt` is the multilocale fixture's report, run with `--status publication_failed`:
# 1-2 blockers, 3 the untranslated-values risk, 4-5 questions (the Android store gap
# and the failed publish), 6 the store-review price-prominence hazard.
check('What happens next is present', '**What happens next**' in txt)
check('What happens next comes after the store-review section, as the last section',
      txt.index('**Store review') < txt.index('**What happens next**')
      and '**' not in txt.split('**What happens next**', 1)[1])
next_section = txt.split('**What happens next**', 1)[1].split('**Check these', 1)[0]
nums = sorted(int(m) for m in re.findall(r'^(\d+)\.', txt, re.M))
routed = {int(m) for m in re.findall(r'\b(\d+)\b', next_section)}
check('every numbered finding is routed in What happens next',
      nums == [1, 2, 3, 4, 5, 6] and set(nums) <= routed, f'nums={nums} routed={routed}')
check('the Android question comes first and points at finding 4',
      'Answer these first' in next_section
      and '- Do you ship on Android? If yes, finding 4 is a blocker.' in next_section
      and next_section.index('Answer these') < next_section.index('I can fix'))
check('the offer is the last thing in What happens next, as prose rather than a bullet',
      next_section.strip().splitlines()[-1].startswith('I can fix')
      and '- I can fix' not in next_section, next_section)
check('only the failed publish is the user\'s to fix in the dashboard',
      'Finding 5 is yours to do in the Adapty dashboard' in next_section, next_section)
check('the offer covers the flow edits, the store gap (a store ID an agent can add to the '
      'product) and the store-review fix, and asks for the legal page addresses',
      'I can fix findings 1, 2, 4 and 6 for you.' in next_section
      and 'Terms of Use and Privacy Policy pages' in next_section, next_section)
check('...and asks for no store ID while the store gap is only a question',
      'For the products' not in next_section, next_section)
check('the untranslated risk is optional', 'Finding 3 is optional.' in next_section)
check('...and because some findings are the user\'s, the offer names numbers, not "all"',
      'all of these' not in next_section, next_section)
check('the failed publish is not an Answer-group question (no answer changes the '
      'verdict)', 'finding 5 is a blocker' not in next_section and ', 5 ' not in
      next_section.split('I can fix')[0])
_f4 = txt.split('\n4. ', 1)[1].split('\n5. ', 1)[0]
check('a finding whose message already names its screen does not repeat it',
      _f4.count('"Paywall" screen') == 1, _f4)
check('finding 1 names the screen by its builder name',
      'On the "Paywall" screen.' in txt.split('\n2.', 1)[0], txt[:800])

check('a flow with nothing wrong has no What happens next section',
      '**What happens next**' not in r2.stdout)
check('...but still asks the user to check the placement',
      'https://app.adapty.io/placements' in r2.stdout)

rnd_next = rnd.stdout.split('**What happens next**', 1)[1] if '**What happens next**' in rnd.stdout else ''
check('a single flow-edit finding still gets a What happens next section', bool(rnd_next))
check('...offering to fix everything when every finding is one it can fix (the '
      'restore blocker plus the store-review hazard the bare CTA also trips)',
      'I can fix all of these.' in rnd_next, rnd_next)
check('...with no Answer block (nothing verdict-conditional fired)',
      'Answer these' not in rnd_next)
check('...with no optional line (nothing optional fired)', 'optional' not in rnd_next)
check('...and nothing left for the dashboard', 'yours to do' not in rnd_next)

rq_next = rq.stdout.split('**What happens next**', 1)[1] if '**What happens next**' in rq.stdout else ''
check('a questions-plus-store-review report still gets a What happens next section',
      bool(rq_next))
check('...with an Answer prompt about closing the flow',
      'Answer these first' in rq_next and 'close button' in rq_next, rq_next)
check('...naming finding 1 in the Answer block, and offering to fix all of them',
      'If not, finding 1 needs a close button' in rq_next
      and 'I can fix all of these.' in rq_next,
      rq_next)
check('...with no optional line', 'optional' not in rq_next)
check('...and the store-review section is present for finding 2',
      "**Store review (advisory, doesn't block publishing)**" in rq.stdout
      and '2. ' in rq.stdout.split('**Store review', 1)[1])

# Two products missing the same store ask ONE question, not two.
_two_gap_cat = json.load(open(CATALOG))
_two_gap_cat = _two_gap_cat.get('data', _two_gap_cat) if isinstance(_two_gap_cat, dict) else _two_gap_cat
with tempfile.TemporaryDirectory() as tmp:
    _cp = os.path.join(tmp, 'cat.json')
    json.dump([dict(p, vendor_products={'app_store': (p.get('vendor_products') or {}).get('app_store') or {'product_id': 'x'}})
               for p in _two_gap_cat], open(_cp, 'w'))
    _r_gap = subprocess.run([sys.executable, AUDIT, FLOW, '--catalog', _cp, '--report'],
                            capture_output=True, text=True).stdout
_gap_rows = re.findall(r'^(\d+)\. ("[^"]+" and "[^"]+") have no Google Play product ID', _r_gap, re.M)
check('two products missing a Google Play ID print as ONE finding naming both',
      len(_gap_rows) == 1 and _r_gap.count('have no Google Play product ID') == 1, _r_gap[:900])
check('...and the report asks "Do you ship on Android?" once, pointing at it',
      bool(_gap_rows) and _r_gap.count('Do you ship on Android?') == 1
      and f'If yes, finding {_gap_rows[0][0]} is a blocker' in _r_gap, _r_gap[-700:])
with tempfile.TemporaryDirectory() as tmp:
    _cp2 = os.path.join(tmp, 'cat.json')
    json.dump([dict(p, vendor_products={'app_store': (p.get('vendor_products') or {}).get('app_store') or {'product_id': 'x'}})
               for p in _two_gap_cat], open(_cp2, 'w'))
    _js_gap = json.loads(subprocess.run([sys.executable, AUDIT, FLOW, '--catalog', _cp2, '--json'],
                                        capture_output=True, text=True).stdout)['findings']
check('...while --json keeps one finding per product, with no report-only fields',
      len(of(_js_gap, 'product-store-gap')) >= 2
      and not any(k.startswith('_') for f in _js_gap for k in f), _js_gap)

# Four typed-in prices on one screen are one finding; one finding repeated on three
# screens is one row naming the screens.
_multi_price = {'screens': [{'id': 'scr_p', 'caption': 'Plans', 'elements': {'map': {
    'el_card': {'type': 'product', 'props': {'product': {'id': 'fbc63856-bf3a-45d1-7bee-dd4bcb54b10a'}},
                'interactions': [{'id': 'i', 'trigger': 'tap', 'actions': [
                    {'id': 'a', 'type': 'purchase', 'payload': {}}]}]},
    'el_a': {'type': 'text', 'props': {'content': {'values': {'en': '$9.99'}}}},
    'el_b': {'type': 'text', 'props': {'content': {'values': {'en': '$59.99'}}}}},
    'hierarchy': {'id': 'el_card', 'children': [{'id': 'el_a', 'children': []},
                                                {'id': 'el_b', 'children': []}]}}}],
    'locales': [], 'defaultLocale': 'en'}
with tempfile.TemporaryDirectory() as tmp:
    _mp = os.path.join(tmp, 'mp.json'); json.dump(_multi_price, open(_mp, 'w'))
    _f_mp = run(_mp)[1]
    _r_mp = subprocess.run([sys.executable, AUDIT, _mp, '--catalog', CATALOG, '--report'],
                           capture_output=True, text=True).stdout
check('fixture setup: two hardcoded-price findings in --json', len(of(_f_mp, 'hardcoded-price')) == 2,
      _f_mp)
check('...printed as one finding listing both amounts',
      _r_mp.count('typed into the text') == 1 and '2 amounts are typed into the text here: $9.99 and $59.99'
      in _r_mp, _r_mp)

# One finding, word for word, on two screens: one row naming both.
def _skip_screen(sid, cap):
    return {'id': sid, 'caption': cap, 'elements': {'map': {
        'el_skip': {'type': 'text', 'props': {'content': {'values': {'en': 'Skip'}}}},
        'el_close': {'type': 'icon', 'props': {}, 'interactions': [{'id': 'i', 'trigger': 'tap',
                     'actions': [{'id': 'a', 'type': 'closeFlow', 'payload': {}}]}]}}}}
with tempfile.TemporaryDirectory() as tmp:
    _sp = os.path.join(tmp, 's.json')
    json.dump({'screens': [_skip_screen('scr_1', 'Welcome'), _skip_screen('scr_2', 'Goal')],
               'locales': [], 'defaultLocale': 'en'}, open(_sp, 'w'))
    _f_sp = run(_sp, catalog=None)[1]
    _r_sp = subprocess.run([sys.executable, AUDIT, _sp, '--report'], capture_output=True,
                           text=True).stdout
check('fixture setup: the same dead "Skip" fires on both screens',
      len(of(_f_sp, 'dead-affordance')) == 2, _f_sp)
check('...and the report prints it once, naming both screens',
      _r_sp.count('looks tappable but does nothing') == 1
      and 'It\'s on the "Welcome" and "Goal" screens.' in _r_sp, _r_sp)

# "Terms of Service" is a Terms label, like "Terms of use".
with tempfile.TemporaryDirectory() as tmp:
    _tp = os.path.join(tmp, 't.json')
    json.dump({'screens': [_skip_screen('scr_1', 'Paywall')], 'locales': [], 'defaultLocale': 'en'},
              open(_tp, 'w'))
    _cfg = json.load(open(_tp))
    _cfg['screens'][0]['elements']['map']['el_skip']['props']['content']['values']['en'] = 'Terms of Service'
    json.dump(_cfg, open(_tp, 'w'))
    _f_tos = run(_tp, catalog=None)[1]
check('"Terms of Service" with no action is a dead Terms label',
      len(of(_f_tos, 'dead-affordance')) == 1, _f_tos)

# The placement fix depends on whether the flow is published yet.
def _np_fix(status):
    with tempfile.TemporaryDirectory() as tmp:
        pp = os.path.join(tmp, 'p.json'); json.dump([], open(pp, 'w'))
        js = json.loads(subprocess.run([sys.executable, AUDIT, FLOW, '--placements', pp,
                                        '--flow-id', 'abc', '--status', status, '--json'],
                                       capture_output=True, text=True).stdout)['findings']
    return (of(js, 'no-placement') or [{}])[0].get('fix', '')
check('a published flow with no placement is told to attach one now',
      _np_fix('published') == 'Attach it to a placement.', _np_fix('published'))
check('a draft is told to attach one once it is published',
      _np_fix('draft').startswith('Once it is published'), _np_fix('draft'))

# One finding the agent can fix: "I can fix it", never "all of these" for a single item.
_one = {'screens': [{'id': 's', 'caption': 'A', 'elements': {'map': {
    'e': {'type': 'text', 'props': {'content': {'values': {'en': 'Hi'}}}}}}}],
    'locales': [], 'defaultLocale': 'en'}
with tempfile.TemporaryDirectory() as tmp:
    _op = os.path.join(tmp, 'one.json'); json.dump(_one, open(_op, 'w'))
    _r_one = subprocess.run([sys.executable, AUDIT, _op, '--report'], capture_output=True,
                            text=True).stdout
check('a single fixable finding is offered as "I can fix it for you", not "all of these"',
      'I can fix it for you.' in _r_one and 'all of these' not in _r_one, _r_one)
# Contractions are for the report's own words, never for the user's copy: a quoted
# string reaches them exactly as they wrote it.
_quoted = {'screens': [{'id': 'scr_a', 'caption': 'A', 'elements': {'map': {
    'el_t': {'type': 'text', 'props': {'content': {'values': {'en': 'Lorem ipsum is not final'}}}},
    'el_c': {'type': 'text', 'props': {'content': {'values': {'en': 'Close'}}},
             'interactions': [{'id': 'i', 'trigger': 'tap', 'actions': [
                 {'id': 'a', 'type': 'closeFlow', 'payload': {}}]}]}}}}],
    'locales': [], 'defaultLocale': 'en'}
with tempfile.TemporaryDirectory() as tmp:
    _qp = os.path.join(tmp, 'q.json'); json.dump(_quoted, open(_qp, 'w'))
    _rq = subprocess.run([sys.executable, AUDIT, _qp, '--report'], capture_output=True,
                         text=True).stdout
check('contractions never touch the user\'s quoted copy',
      '"Lorem ipsum is not final"' in _rq and "isn't final" not in _rq, _rq)
check('...but do apply to the report\'s own words', "Ready to publish." in _rq
      or "couldn't" in _rq or "doesn't" in _rq or "isn't" in _rq, _rq)
# One-screen flows print no location line; multi-screen flows do (see finding 1 above).
check('a one-screen flow prints no "On the … screen" line',
      '   On the "' not in rnd.stdout, rnd.stdout)

# No "Open URL" anywhere: the Terms and Privacy blockers are one gap with one fix, so the
# report prints them as ONE finding and counts one thing to fix (the --json keeps both).
_no_links = {'screens': [{'id': 'scr_pay', 'elements': {'map': {
    'el_buy': {'type': 'text', 'props': {'content': {'values': {'en': 'Continue'}}},
               'interactions': [{'id': 'i_buy', 'trigger': 'tap', 'actions': [
                   {'id': 'a_buy', 'type': 'purchase', 'payload': {}}]}]},
    'el_restore': {'type': 'text', 'props': {'content': {'values': {'en': 'Restore purchases'}}},
                   'interactions': [{'id': 'i_r', 'trigger': 'tap', 'actions': [
                       {'id': 'a_r', 'type': 'restorePurchases', 'payload': {}}]}]},
    'el_close': {'type': 'icon', 'props': {},
                 'interactions': [{'id': 'i_c', 'trigger': 'tap', 'actions': [
                     {'id': 'a_c', 'type': 'closeFlow', 'payload': {}}]}]}}}}],
    'locales': [], 'defaultLocale': 'en'}
with tempfile.TemporaryDirectory() as tmp:
    _nlp = os.path.join(tmp, 'nl.json'); json.dump(_no_links, open(_nlp, 'w'))
    _rc_nl, _f_nl = run(_nlp, catalog=None)
    _r_nl = subprocess.run([sys.executable, AUDIT, _nlp, '--report'], capture_output=True,
                           text=True).stdout
check('fixture setup: both legal-link blockers fire in --json',
      len(of(_f_nl, 'no-terms-link')) == 1 and len(of(_f_nl, 'no-privacy-link')) == 1, _f_nl)
check('...and the report prints them as one finding, counted once',
      _r_nl.startswith('**Not ready to publish yet: 1 thing to fix first.**')
      and _r_nl.count('There are no links to your Terms of Use or Privacy Policy') == 1
      and 'There is no link to your' not in _r_nl and "There's no link to your" not in _r_nl,
      _r_nl)
check('...and the offer still asks for both page addresses',
      'Terms of Use and Privacy Policy pages' in _r_nl, _r_nl)

print('\nplacements')
_multi = json.load(open(FLOW))
def _placements_run(placements, flow_id='abc'):
    with tempfile.TemporaryDirectory() as tmp:
        pp = os.path.join(tmp, 'placements.json')
        json.dump(placements, open(pp, 'w'))
        cmd = [sys.executable, AUDIT, FLOW, '--catalog', CATALOG, '--placements', pp]
        if flow_id:
            cmd += ['--flow-id', flow_id]
        rep = subprocess.run(cmd + ['--report'], capture_output=True, text=True)
        js = subprocess.run(cmd + ['--json'], capture_output=True, text=True)
    return rep.stdout, json.loads(js.stdout)['findings']
_shown = [{'id': 'p-uuid-1', 'developer_id': 'onboarding', 'is_active': True,
           'audiences': [{'segment_ids': [], 'priority': 0, 'content_type': 'flow',
                          'flow_id': 'abc'}]},
          {'id': 'p-uuid-2', 'developer_id': 'main', 'is_active': True,
           'audiences': [{'content_type': 'paywall', 'paywall_id': 'pw'}]}]
_rep, _f = _placements_run(_shown)
check('a flow shown by an active placement says so in the header',
      'Your app fetches it through placement `onboarding`.' in _rep, _rep[:400])
check('...raises no placement finding', not of(_f, 'no-placement')
      and not of(_f, 'placement-inactive'))
check('...and does not ask the user to check the placement themselves',
      'https://app.adapty.io/placements and check' not in _rep)
_rep, _f = _placements_run({'data': [dict(_shown[0], is_active=False)]})
check('a placement that shows the flow but is off raises placement-inactive with a '
      'link to that placement', len(of(_f, 'placement-inactive')) == 1
      and 'https://app.adapty.io/placements/flows/p-uuid-1' in _rep, _rep)
_rep, _f = _placements_run([_shown[1]])
check('no placement showing the flow raises no-placement, a risk, not a blocker',
      len(of(_f, 'no-placement')) == 1 and of(_f, 'no-placement')[0]['severity'] == 'risk')
_np = re.search(r'^(\d+)\. No placement shows this flow', _rep, re.M)
check('...which the offer includes by its number',
      bool(_np) and re.search(rf'I can fix [^\n]*\b{_np.group(1)}\b', _rep) is not None,
      _rep)
_other = [dict(_shown[0], audiences=[{'content_type': 'flow', 'flow_id': 'other-flow'}])]
_rep, _f = _placements_run(_other)
check('a placement showing a DIFFERENT flow does not count as showing this one',
      len(of(_f, 'no-placement')) == 1 and 'fetches it through' not in _rep, _rep[:400])
_rep, _f = _placements_run(_shown, flow_id=None)
check('placements without --flow-id cannot be matched, so nothing is claimed either way',
      not of(_f, 'no-placement') and 'fetches it through' not in _rep, _rep[:300])
# A placement that runs an A/B test shows the test's variants.
def _ab_run(placements, tests, flow_id='abc'):
    with tempfile.TemporaryDirectory() as tmp:
        pp, tp = os.path.join(tmp, 'p.json'), os.path.join(tmp, 't.json')
        json.dump(placements, open(pp, 'w'))
        json.dump(tests, open(tp, 'w'))
        cmd = [sys.executable, AUDIT, FLOW, '--catalog', CATALOG, '--placements', pp,
               '--ab-tests', tp, '--flow-id', flow_id]
        rep = subprocess.run(cmd + ['--report'], capture_output=True, text=True)
        js = subprocess.run(cmd + ['--json'], capture_output=True, text=True)
    return rep.stdout, json.loads(js.stdout)['findings']
_tested = [{'id': 'p-uuid-3', 'developer_id': 'paywall', 'is_active': True,
            'audiences': [{'content_type': 'flow_ab_test', 'ab_test_id': 't-1',
                           'segment_ids': [], 'priority': 0},
                          {'content_type': 'flow', 'flow_id': 'other-flow'}]}]
_test = {'ab_test_id': 't-1', 'type': 'flow', 'state': 'live', 'title': 'T',
         'flows': [{'flow_id': 'other-flow', 'weight': 50}, {'flow_id': 'abc', 'weight': 50}],
         'paywalls': []}
_rep, _f = _ab_run(_tested, [_test])
check('a flow that is a variant of a test on a placement counts as shown',
      'Your app fetches it through placement `paywall`.' in _rep
      and not of(_f, 'no-placement') and not of(_f, 'placement-test-unread'), _rep[:400])
_rep, _f = _ab_run(_tested, [dict(_test, flows=[{'flow_id': 'other-flow', 'weight': 100}])])
check('a test without this flow among its variants does not count',
      len(of(_f, 'no-placement')) == 1 and not of(_f, 'placement-test-unread'))
# A test across placements names the placement that shows each flow.
_cross = {'ab_test_id': 't-1', 'type': 'flow', 'state': 'live', 'title': 'T', 'variants': [
    {'title': 'A', 'weight': 50, 'paywalls': [], 'flows': [{'placement_id': 'p-uuid-3', 'flow_id': 'other-flow'}]},
    {'title': 'B', 'weight': 50, 'paywalls': [], 'flows': [{'placement_id': 'p-uuid-3', 'flow_id': 'abc'}]}]}
_rep, _f = _ab_run(_tested, [_cross])
check('a flow that only a test across placements shows counts as shown',
      'Your app fetches it through placement `paywall`.' in _rep
      and not of(_f, 'no-placement') and not of(_f, 'placement-test-unread'), _rep[:400])
_rep, _f = _ab_run([dict(_tested[0], id='p-uuid-4')], [_cross])
check('...but not on a placement where the test shows other flows',
      len(of(_f, 'no-placement')) == 1 and not of(_f, 'placement-test-unread'), _rep[:400])
_rep, _f = _ab_run(_tested, [])
check('a test that was not read turns no-placement into placement-test-unread, a question',
      not of(_f, 'no-placement') and len(of(_f, 'placement-test-unread')) == 1
      and of(_f, 'placement-test-unread')[0]['severity'] == 'question'
      and 'https://app.adapty.io/placements/flows/p-uuid-3' in _rep, _rep)
_rep, _f = _ab_run([dict(_tested[0], is_active=False)], [])
check('...but not for a placement that is switched off', len(of(_f, 'no-placement')) == 1)
_rep, _f = _placements_run(_tested)
check('without --ab-tests a test entry is unread too',
      len(of(_f, 'placement-test-unread')) == 1 and not of(_f, 'no-placement'))
check('placement findings keep the exact 7-key contract',
      all(set(f) == {'severity', 'family', 'check', 'screen', 'element', 'message',
                      'fix'} for f in _placements_run([_shown[1]])[1]))

print('\ncustom-action answers')
CUSTOM = os.path.join(FIX, 'onboarding-custom-actions.json')
PRIMER = os.path.join(FIX, 'onboarding-permission-primer.json')


def _cli(*args):
    return subprocess.run([sys.executable, AUDIT, *args], capture_output=True, text=True)


_parse = getattr(audit_mod, 'parse_custom_actions', None)
check('parse_custom_actions trims spaces and skips empty items',
      _parse is not None and _parse(' a = permission, b=review ,')
      == {'a': 'permission', 'b': 'review'})
for _bad in ('a=maybe', 'a'):
    _r = _cli(os.path.join(FIX, 'tabs-paywall.json'), '--json', '--custom-actions', _bad)
    check(f'--custom-actions {_bad!r} is a usage error naming the item',
          _r.returncode == 2 and f'--custom-actions: "{_bad}"' in _r.stderr,
          (_r.returncode, _r.stderr[-200:]))
_plain = run(os.path.join(FIX, 'tabs-paywall.json'))
_extra = run(os.path.join(FIX, 'tabs-paywall.json'), custom='unknown_id=other')
check('an answered ID that is not in the flow changes nothing',
      _extra[0] == _plain[0] and _extra[1] == _plain[1])

print('\ncustom-action inventory')
QUIZ = os.path.join(FIX, 'onboarding-quiz-paywall.json')


def _custom(cid):
    return {'id': f'act_{cid}', 'type': 'custom', 'payload': {'id': cid}}


def _with_custom(sites, nested=None):
    """A quiz copy with a custom action prepended on each (screen caption, element id).
    `nested` puts one more inside the Quiz screen's conditional "rock" branch."""
    c = load(QUIZ)
    by_cap = {s['caption']: s for s in c['screens']}
    for cap, eid, cid in sites:
        e = by_cap[cap]['elements']['map'][eid]
        e['interactions'][0]['actions'].insert(0, _custom(cid))
    if nested:
        cond = by_cap['Quiz']['elements']['map']['el_TyXZ9eIxZo']['interactions'][0]['actions'][0]
        cond['payload']['cases'][0][1]['value'].insert(0, _custom(nested))
    return c


_one = _with_custom([('Welcome', 'el_XKEBYBDCuP', 'notif_prompt')])
_rc, _f = run(_one)
check('one unanswered custom action raises exactly one custom-action-unconfirmed question',
      [f['severity'] for f in of(_f, 'custom-action-unconfirmed')] == ['question'], _f)
_p = os.path.join(tempfile.gettempdir(), 'ca.json')
json.dump(_one, open(_p, 'w'))
_rep = _cli(_p, '--report', '--catalog', CATALOG).stdout
_answer_first = _rep.split('Answer these first', 1)[1].split('\n\n', 1)[0] if (
    'Answer these first' in _rep) else ''
check('...and the report asks it under "Answer these first"',
      'custom action' in _answer_first, _rep[-900:])

_many = _with_custom([('Welcome', 'el_XKEBYBDCuP', 'notif_prompt'),
                      ('Rock', 'el_P9W4raTmIO', 'notif_prompt')], nested='rate_app')
_f = run(_many)[1]
_sites = audit_mod.custom_sites(_many) if hasattr(audit_mod, 'custom_sites') else {}
check('the same ID on two screens plus one nested in a quiz branch is still ONE finding',
      len(of(_f, 'custom-action-unconfirmed')) == 1, _f)
check('...and the inventory has both IDs, the repeated one at both sites, the nested one too',
      set(_sites) == {'notif_prompt', 'rate_app'} and len(_sites.get('notif_prompt', [])) == 2,
      _sites)

_icon = _with_custom([('Paywall After', 'el_WaTCB9iWLJ', 'notif_prompt')])
_isites = audit_mod.custom_sites(_icon) if hasattr(audit_mod, 'custom_sites') else {}
check('an icon-only element carrying the action reads "an icon with no text"',
      [s[2] for s in _isites.get('notif_prompt', [])] == ['an icon with no text'], _isites)
_wsites = audit_mod.custom_sites(_one) if hasattr(audit_mod, 'custom_sites') else {}
check('a button\'s label is its descendants\' text in the default locale',
      bool(_wsites.get('notif_prompt')) and _wsites['notif_prompt'][0][2] not in
      ('', 'an icon with no text'), _wsites)

_f = run(_many, custom='notif_prompt=other,rate_app=review')[1]
check('every ID answered: no custom-action question or blocker',
      not [f for f in _f if f['check'].startswith('custom-action-')], _f)
_rc, _f = run(_many, custom='notif_prompt=none,rate_app=other')
check('an ID answered "none" is one custom-action-unhandled blocker',
      [f['severity'] for f in of(_f, 'custom-action-unhandled')] == ['blocker'] and _rc == 1,
      _f)
check('...and the answered IDs no longer raise the question',
      not of(_f, 'custom-action-unconfirmed'), _f)
_p = os.path.join(tempfile.gettempdir(), 'cn.json')
json.dump(_many, open(_p, 'w'))
_rep = _cli(_p, '--report', '--catalog', CATALOG, '--custom-actions',
            'notif_prompt=none,rate_app=other').stdout
check('...and the report routes it to the app\'s code',
      "yours to do in your app's code" in _rep, _rep[-700:])

_rep = _cli(PRIMER, '--report').stdout
check('the custom-action question is only asked, never offered as a fix I can make',
      'custom action' in _rep and 'I can fix' not in _rep, _rep[-700:])

for _name in sorted(os.listdir(FIX)):
    _f = run(os.path.join(FIX, _name))[1]
    _n = len(of(_f, 'custom-action-unconfirmed'))
    _want = 1 if _name in ('onboarding-custom-actions.json',
                           'onboarding-permission-primer.json') else 0
    check(f'{_name}: {_want} custom-action-unconfirmed, no unhandled blocker',
          _n == _want and not of(_f, 'custom-action-unhandled'), _f)

print('\ndead-end screens')


def _profile(actions):
    """The multilocale onboarding with both Profile buttons' actions replaced."""
    c = load(FLOW)
    prof = next(s for s in c['screens'] if s['id'] == 'scr_profile')
    for eid in ('el_022S', 'el_029S'):
        if actions is None:
            prof['elements']['map'][eid].pop('interactions', None)
        else:
            prof['elements']['map'][eid]['interactions'][0]['actions'] = copy.deepcopy(actions)
    return c


for _name in sorted(os.listdir(FIX)):
    check(f'{_name}: no dead-end-screen', not of(run(os.path.join(FIX, _name))[1],
                                                  'dead-end-screen'))
_f = run(_profile([{'id': 'act_b', 'type': 'navigateBack'}]))[1]
check('a screen whose only button goes Back is one dead-end-screen blocker on that screen',
      [(f['severity'], f['screen']) for f in of(_f, 'dead-end-screen')]
      == [('blocker', 'scr_profile')], of(_f, 'dead-end-screen'))
_f = run(_profile(None))[1]
check('a screen with no actions at all is a dead end too',
      [f['screen'] for f in of(_f, 'dead-end-screen')] == ['scr_profile'], _f)
_f = run(_profile([_custom('save_profile')]))[1]
check('a screen whose only button fires a custom action is NOT a dead end',
      not of(_f, 'dead-end-screen'), of(_f, 'dead-end-screen'))

_t = load(os.path.join(FIX, 'timeline-anchored.json'))
_second = copy.deepcopy(_t['screens'][0])
_second['id'], _second['caption'] = 'scr_second', 'Second'
_t['screens'].append(_second)
_first_map = _t['screens'][0]['elements']['map']
next(iter(_first_map.values()))['interactions'] = [
    {'id': 'int_n', 'trigger': 'tap',
     'actions': [{'id': 'act_n', 'type': 'navigate',
                  'payload': {'type': 'screen', 'screen': 'scr_second'}}]}]
_f = run(_t)[1]
check('a dead end in a flow with no way out anywhere is left to no-escape-in-flow',
      not of(_f, 'dead-end-screen') and of(_f, 'no-escape-in-flow'), _f)

_b = load(PRIMER)
_bn = next(s for s in _b['screens'] if s['id'] == 'scr_notifications')
_bn['elements']['map']['el_099S']['interactions'][0]['actions'] = [
    {'id': 'act_bk', 'type': 'navigateBack'}]
_f = run(_b)[1]
check('a dead end in a flow whose only escape is Back is not a blocker (nothing closes it)',
      not of(_f, 'dead-end-screen'), of(_f, 'dead-end-screen'))

_guess = {cid: store_mod.custom_kinds({'screens': [{'id': 's', 'elements': {
    'map': {'e': {'type': 'stack', 'interactions': [{'trigger': 'tap', 'actions': [
        {'type': 'custom', 'payload': {'id': cid}}]}]}}, 'hierarchy': {'id': 'root',
        'children': [{'id': 'e'}]}}}]})[cid][0] for cid in (
    'rate_us', 'rateApp', 'request_att', 'att_prompt', 'request_mic', 'request_notifications',
    'enablePush', 'request_location', 'sign_in_apple', 'createAccount', 'log_in',
    'start_tracking', 'habit_tracking_setup', 'select_location', 'upload_photo',
    'push_to_paywall', 'account_type', 'no_bank_account')}
check('the kind guess reads underscore and camelCase IDs',
      [_guess[c] for c in ('rate_us', 'rateApp', 'request_att', 'att_prompt', 'request_mic',
                           'request_notifications', 'enablePush', 'request_location',
                           'sign_in_apple', 'createAccount', 'log_in')]
      == ['review', 'review', 'tracking', 'tracking', 'permission', 'permission',
          'permission', 'permission', 'sign-in', 'sign-in', 'sign-in'], _guess)
check('...and does not guess from a word that only looks like one',
      all(_guess[c] == 'unknown' for c in ('start_tracking', 'habit_tracking_setup',
                                           'select_location', 'upload_photo',
                                           'push_to_paywall', 'account_type',
                                           'no_bank_account')), _guess)

_u = load(FLOW)
_orphan = copy.deepcopy(next(s for s in _u['screens'] if s['id'] == 'scr_profile'))
_orphan['id'], _orphan['caption'] = 'scr_orphan', 'Orphan'
for _e in _orphan['elements']['map'].values():
    _e.pop('interactions', None)
_u['screens'].append(_orphan)
check('an unreachable dead end is silent (unreachability is the structural checker\'s)',
      not of(run(_u)[1], 'dead-end-screen'))

_ends = audit_mod.end_screens(load(PRIMER)) if hasattr(audit_mod, 'end_screens') else None
check('end_screens lists the screens with nowhere further to go',
      _ends == ['scr_notifications'], _ends)
_rep = _cli(PRIMER, '--report', '--custom-actions',
            'add_pregnancy=other,set_move_goal_lightly=other,set_move_goal_moderately=other,'
            'set_move_goal_highly=other,request_notifications=permission').stdout
_mine = _rep.split('Check these yourself', 1)[1] if 'Check these yourself' in _rep else ''
check('"Check these yourself" names the screen where the flow ends',
      'it ends on' in _mine and '"Notifications"' in _mine, _rep[-800:])
_rep = _cli(os.path.join(FIX, 'reviews-carousel.json'), '--report').stdout
check('...and a one-screen flow gets no such line', 'it ends on' not in _rep)
print('\nfonts')
import http.server, struct, threading  # noqa: E402


def _font_bytes(postscript, variable=False, magic=b'OTTO'):
    """A minimal sfnt: a `name` table holding one Windows name ID 6, plus an `fvar`
    table when `variable`. Enough for the audit's reader; no renderer would load it."""
    raw = postscript.encode('utf-16-be')
    tables = {b'name': struct.pack('>HHH', 0, 1, 18) + struct.pack('>6H', 3, 1, 0x409, 6,
                                                                       len(raw), 0) + raw}
    if variable:
        tables[b'fvar'] = bytes(16)
    head = magic + struct.pack('>HHHH', len(tables), 0, 0, 0)
    off, recs, body = 12 + 16 * len(tables), b'', b''
    for tag, data in tables.items():
        recs += struct.pack('>4sIII', tag, 0, off + len(body), len(data))
        body += data + bytes(-len(data) % 4)
    return head + recs + body


_FONT_FILES = {
    '/inter-medium': _font_bytes('Inter-Medium'),
    '/inter-bold': _font_bytes('Inter-Bold', magic=b'\x00\x01\x00\x00'),
    '/variable': _font_bytes('Roboto-Regular', variable=True),
    '/not-a-font': b'\x89PNG\r\n\x1a\n' + bytes(32),
}


class _FontHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = _FONT_FILES.get(self.path)
        self.send_response(200 if body else 404)
        self.end_headers()
        self.wfile.write(body or b'')

    def log_message(self, *a):
        pass


_srv = http.server.HTTPServer(('127.0.0.1', 0), _FontHandler)
threading.Thread(target=_srv.serve_forever, daemon=True).start()
_BASE = f'http://127.0.0.1:{_srv.server_port}'


def _with_fonts(fonts):
    c = load(os.path.join(FIX, 'tabs-paywall.json'))
    c.setdefault('_meta', {})['fonts'] = fonts
    return c


def _font(fid, path, ios, android, faces=None):
    f = {'id': fid, 'name': fid, 'url': _BASE + path, 'iosName': ios, 'androidName': android}
    if faces is not None:
        f['faces'] = faces
    return f


FONT_CHECKS = ('android-font-name', 'ios-font-name', 'variable-font',
               'duplicate-ios-font-name', 'font-file-unread', 'font-names-unchecked')

# Real exports: every tracked fixture with fonts carries Android names Android cannot
# use ("Inter Medium", "Avenir-Heavy"), so android-font-name FIRES on both. Their urls are
# sanitized to example.invalid, so the file check degrades to one question.
for _name in ('comparison-paywall.json', 'vpn-timer-draft.json'):
    _rc, _f = run(os.path.join(FIX, _name))
    check(f'{_name}: android-font-name FIRES as one blocker on its real Android names',
          [f['severity'] for f in of(_f, 'android-font-name')] == ['blocker'])
    check(f'{_name}: an unreachable font url degrades to font-file-unread, a question',
          [f['severity'] for f in of(_f, 'font-file-unread')] == ['question']
          and not of(_f, 'ios-font-name') and _rc in (0, 1))
for _name in ('onboarding-multilocale.json', 'onboarding-quiz-paywall.json',
              'reviews-carousel.json', 'tabs-paywall.json', 'timeline-anchored.json'):
    _f = run(os.path.join(FIX, _name))[1]
    check(f'{_name} (no custom fonts) is SILENT on every font check',
          not [f for f in _f if f['check'] in FONT_CHECKS])

_good = _font('inter', '/inter-medium', 'Inter-Medium', 'inter_medium')
_f = run(_with_fonts([_good]))[1]
check('a face whose names match its file and the res/font rule is SILENT on every font '
      'check', not [f for f in _f if f['check'] in FONT_CHECKS], _f)

for _bad in ('Inter Medium', 'Inter-Medium', 'InterMedium', 'inter-medium', ''):
    _f = run(_with_fonts([dict(_good, androidName=_bad)]))[1]
    check(f'android-font-name FIRES on {_bad!r}', len(of(_f, 'android-font-name')) == 1)

_bad_android = _with_fonts([dict(_good, androidName='Inter Medium')])
check('android-font-name is SILENT when the app ships on iOS only',
      not of(run(_bad_android, stores='ios')[1], 'android-font-name'))
check('...and FIRES when Android is among the stores',
      len(of(run(_bad_android, stores='ios,android')[1], 'android-font-name')) == 1)

_f = run(_with_fonts([dict(_good, iosName='Inter Medium')]))[1]
check('ios-font-name FIRES when the iOS name differs from the file\'s PostScript name',
      [f['severity'] for f in of(_f, 'ios-font-name')] == ['blocker']
      and 'Inter-Medium' in of(_f, 'ios-font-name')[0]['message'], _f)
_f = run(_with_fonts([_font('inter', '/inter-bold', 'Inter-Bold', 'inter_bold')]))[1]
check('a TrueType file (0x00010000) is read as well as a CFF one (OTTO)',
      not [f for f in _f if f['check'] in FONT_CHECKS], _f)

_faces = [{'id': 'f1', 'url': _BASE + '/inter-medium', 'iosName': 'Inter-Medium',
           'androidName': 'inter_medium', 'weight': 500, 'italic': False, 'isDefault': True},
          {'id': 'f2', 'url': _BASE + '/inter-bold', 'iosName': 'Inter-Heavy',
           'androidName': 'Inter Bold', 'weight': 700, 'italic': False, 'isDefault': False}]
_f = run(_with_fonts([_font('inter', '/inter-medium', 'Inter-Medium', 'inter_medium',
                            faces=_faces)]))[1]
check('with faces[], each face is checked, not only the copied default',
      len(of(_f, 'android-font-name')) == 1 and len(of(_f, 'ios-font-name')) == 1
      and '700' in of(_f, 'ios-font-name')[0]['message'], _f)

_var = _font('roboto', '/variable', 'Roboto-Bold', 'roboto')
_f = run(_with_fonts([_var]))[1]
check('a variable file raises variable-font, a question',
      [f['severity'] for f in of(_f, 'variable-font')] == ['question'], _f)
check('...and a variable face named after another instance is NOT an ios-font-name '
      'blocker', not of(_f, 'ios-font-name'), _f)
_f = run(_with_fonts([dict(_var, iosName='roboto_bold')]))[1]
check('a variable face whose iOS name is Android-shaped and differs from the file FIRES '
      'ios-font-name', len(of(_f, 'ios-font-name')) == 1, _f)

_f = run(_with_fonts([_good, _font('inter2', '/inter-bold', 'Inter-Medium',
                                   'inter_bold')]))[1]
check('two font ids sharing one iOS name raise duplicate-ios-font-name, a risk',
      [f['severity'] for f in of(_f, 'duplicate-ios-font-name')] == ['risk'], _f)
_f = run(_with_fonts([_font('roboto', '/variable', 'Roboto-Regular', 'roboto', faces=[
    {'id': 'a', 'url': _BASE + '/variable', 'iosName': 'Roboto-Regular',
     'androidName': 'roboto'},
    {'id': 'b', 'url': _BASE + '/variable', 'iosName': 'Roboto-Regular',
     'androidName': 'roboto'}])]))[1]
check('...and faces of ONE font sharing a name are SILENT on it',
      not of(_f, 'duplicate-ios-font-name'), _f)

for _path, _why in (('/not-a-font', 'a file that is not a font'),
                    ('/missing', 'a 404')):
    _rc, _f = run(_with_fonts([_font('inter', _path, 'Inter-Medium', 'inter_medium')]))
    check(f'{_why} degrades to font-file-unread and the run still succeeds',
          len(of(_f, 'font-file-unread')) == 1 and not of(_f, 'ios-font-name')
          and _rc in (0, 1), _f)

# Publishing reads the app's own font settings; the audit reads the copy saved with the flow. A
# custom font a text names but the copy lacks (an agent- or API-written config) is unchecked.
_uncopied = load(os.path.join(FIX, 'vpn-timer-draft.json'))
_uncopied['_meta']['fonts'] = []
_f = run(_uncopied)[1]
check('fonts named by texts but missing from _meta.fonts raise ONE font-names-unchecked question',
      [f['severity'] for f in of(_f, 'font-names-unchecked')] == ['question'], _f)
_by_name = load(os.path.join(FIX, 'vpn-timer-draft.json'))
_names = {x['id']: x['name'] for x in _by_name['_meta']['fonts']}
_first = next(iter(_names))


def _rename(o):
    if isinstance(o, dict):
        if isinstance(o.get('family'), dict) and o['family'].get('id') == _first:
            o['family']['id'] = _names[_first]
        for v in o.values():
            _rename(v)
    elif isinstance(o, list):
        for v in o:
            _rename(v)


_rename(_by_name)
_f = run(_by_name)[1]
check('a font named by its family name instead of its id is unchecked too',
      len(of(_f, 'font-names-unchecked')) == 1, _f)
_f = run(_with_fonts([_good]))[1]
check('every font a text names is in _meta.fonts: font-names-unchecked is SILENT',
      not of(_f, 'font-names-unchecked'), _f)

# With --fonts (the `fonts list --json` answer) the checks read the app's own font record,
# which publishing reads, instead of the copy saved with the flow.
_vpn = load(os.path.join(FIX, 'vpn-timer-draft.json'))
_refs = sorted({x['id'] for x in _vpn['_meta']['fonts']})


for _i in range(len(_refs)):
    _FONT_FILES[f'/brand{_i}'] = _font_bytes(f'Brand{_i}-Medium')


def _listing(ios=None, android=None, names=None):
    return {'data': [{'id': fid, 'name': (names or {}).get(fid, f'Family {i}'),
                      'default_face_id': f'face-{i}',
                      'faces': [{'id': f'face-{i}', 'family_id': fid, 'weight': 500,
                                 'italic': False, 'file_url': _BASE + f'/brand{i}',
                                 'font_alias_ios': ios or f'Brand{i}-Medium',
                                 'font_alias_android': android or f'brand{i}_medium',
                                 'is_default': True, 'metadata_status': 'confirmed'}]}
                     for i, fid in enumerate(_refs)]}


_f = run(_vpn, fonts=_listing())[1]
check('--fonts: current names that match the file and the res/font rule are SILENT, though '
      'the copy in the flow carries bad Android names',
      not [f for f in _f if f['check'] in FONT_CHECKS], _f)
_f = run(_vpn, fonts=_listing(ios='Brand Medium', android='Brand Medium'))[1]
check('--fonts: bad current names FIRE android-font-name and ios-font-name',
      len(of(_f, 'android-font-name')) == 1 and len(of(_f, 'ios-font-name')) == 1, _f)
check('--fonts: no fix asks for a Builder save of the flow',
      not [f for f in _f if f['check'] in FONT_CHECKS and 'save this flow' in f['fix']], _f)
_f = run(_uncopied, fonts=_listing())[1]
check('--fonts: a font the copy lacks is checked against the app\'s fonts, not unchecked',
      not of(_f, 'font-names-unchecked') and not of(_f, 'android-font-name'), _f)
_named = _listing(names={_refs[0]: _names[_first]}) if _first == _refs[0] else _listing(
    names={_first: _names[_first]})
_f = run(_by_name, fonts=_named)[1]
check('--fonts: a font named by its family name (any case) resolves as publishing does',
      not of(_f, 'font-names-unchecked'), _f)
_f = run(_vpn, fonts={'data': []})[1]
check('--fonts: a font none of the app\'s fonts answers to is ONE font-names-unchecked '
      'question', [f['severity'] for f in of(_f, 'font-names-unchecked')] == ['question']
      and not of(_f, 'android-font-name'), _f)
_srv.shutdown()

print('\npurchase outcomes')
QUIZ = os.path.join(FIX, 'onboarding-quiz-paywall.json')
_BUY_SCREEN, _BUY_EL = 'scr_QXcVa3FZ', 'el_DnQrboHhqE'


def _thanks(actions, extra_screen=True):
    """The quiz paywall with its buy button's actions replaced, plus a Thanks screen that
    closes the flow."""
    c = load(QUIZ)
    pw = next(s for s in c['screens'] if s['id'] == _BUY_SCREEN)
    pw['elements']['map'][_BUY_EL]['interactions'][0]['actions'] = actions(
        copy.deepcopy(pw['elements']['map'][_BUY_EL]['interactions'][0]['actions'][0]))
    if extra_screen:
        close = next(s for s in c['screens'] if s['id'] == _BUY_SCREEN)
        t = copy.deepcopy(close)
        t['id'], t['caption'] = 'scr_thanks', 'Thanks'
        t['elements']['map'][_BUY_EL]['interactions'][0]['actions'] = [
            {'id': 'act_t', 'type': 'closeFlow'}]
        c['screens'].append(t)
    return c


_NAV = {'id': 'act_n', 'type': 'navigate', 'payload': {'type': 'screen', 'screen': 'scr_thanks'}}
OUTCOME_CHECKS = ('leaves-before-purchase-result', 'store-operation-in-outcome')
for _name in sorted(os.listdir(FIX)):
    _f = run(os.path.join(FIX, _name))[1]
    check(f'{_name}: no purchase-outcome finding', not [f for f in _f or []
                                                        if f['check'] in OUTCOME_CHECKS], _f)


def _routed(buy):
    buy['payload']['onResult'] = {'success': [copy.deepcopy(_NAV)], 'userCanceled': []}
    return [buy]


_cfg = _thanks(_routed)
_f = run(_cfg)[1]
check('a purchase routed through success is silent',
      not [f for f in _f if f['check'] in OUTCOME_CHECKS], _f)
check('...and the screen after it is no dead end and is reached',
      not of(_f, 'dead-end-screen'))
_f = run(_thanks(lambda b: [b, copy.deepcopy(_NAV)]))[1]
check('a navigate after the purchase is one leaves-before-purchase-result risk on that button',
      [(f['severity'], f['screen'], f['element']) for f in
       of(_f, 'leaves-before-purchase-result')] == [('risk', _BUY_SCREEN, _BUY_EL)], _f)
check('...naming where it goes', 'Thanks' in of(_f, 'leaves-before-purchase-result')[0]['message'])
_f = run(_thanks(lambda b: [b, {'id': 'c', 'type': 'closeFlow'}], extra_screen=False))[1]
check('a close after the purchase fires too', len(of(_f, 'leaves-before-purchase-result')) == 1)
_f = run(_thanks(lambda b: [copy.deepcopy(_NAV), b]))[1]
check('a navigate BEFORE the purchase is silent', not of(_f, 'leaves-before-purchase-result'))
_f = run(_thanks(lambda b: [{**b, 'payload': {**b['payload'], 'type': 'web'}},
                            copy.deepcopy(_NAV)]))[1]
check('a navigate after a WEB purchase is silent (the checkout leaves the app)',
      not of(_f, 'leaves-before-purchase-result'))
_web = _thanks(lambda b: [{**b, 'payload': {**b['payload'], 'type': 'web',
                                             'onResult': {'success': [_NAV]}}}])
check("a web purchase's outcomes do not count as a route",
      'scr_thanks' not in audit_mod.nav_graph(_web)[_BUY_SCREEN]
      and not audit_mod.purchase_routes(_web))
check('...while a native one does',
      'scr_thanks' in audit_mod.nav_graph(_thanks(_routed))[_BUY_SCREEN])


def _nested(buy):
    buy['payload']['onResult'] = {'success': [{'id': 'r', 'type': 'restorePurchases'}]}
    return [buy]


_f = run(_thanks(_nested))[1]
check('a restore started by a purchase result is store-operation-in-outcome',
      [f['severity'] for f in of(_f, 'store-operation-in-outcome')] == ['risk'], _f)
_rep = audit_mod.render([], _thanks(_routed))
check('report: a purchase leading on reminds the app to stay open, naming the screen',
      'keeps the flow open' in _rep and '"Thanks"' in _rep, _rep[-900:])
check('report: no such line on the fixture without outcomes',
      'keeps the flow open' not in audit_mod.render([], load(QUIZ)))

print('\nbranch-differs-by-locale')
# The builder's offer-dependent text: one switch on the selected product's offer flags, each
# branch its own catalog entry, so every locale has the same cases and its own text per case.


def _offer_pred(field):
    return {'type': '==', 'loose': False,
            'left': {'type': 'productRef', 'field': field,
                     'target': {'kind': 'selected', 'groupId': 'products'}},
            'right': {'type': 'const', 'value': True}}


def _offer_switch(trial, other):
    """`trial`/`other`: a branch value -- text, a node list, or None for no value."""
    def leaf(v):
        if v is None:
            return {'type': 'const', 'value': ''}
        return {'type': 'const', 'value': _para(v) if isinstance(v, str) else v}
    return {'type': 'switch', 'cases': [[_offer_pred('is_free_trial'), leaf(trial)]],
            'default': leaf(other)}


def _with_offer_text(per_locale, path=FLOW):
    """The fixture with its first text element's content replaced by an offer switch."""
    c = load(path)
    for _s in c['screens']:
        for _e in _s['elements']['map'].values():
            if _e.get('type') == 'text':
                _e['props']['content'] = {'_localizable': True, 'values': {
                    l: _offer_switch(*v) for l, v in per_locale.items()}}
                return c
    raise AssertionError('no text element in the fixture')


_bd = of(run(_with_offer_text({'en': ('Start Free Trial', 'Start Free Trial'),
                               'sr': ('Počni besplatnu probu', 'Nastavi'),
                               'sr-Latn': ('Počni besplatnu probu', 'Nastavi')}))[1],
         'branch-differs-by-locale')
check('FIRES: one language reads the same in every case, the others change',
      len(_bd) == 1, _bd)
check('it is a localization question',
      bool(_bd) and (_bd[0]['severity'], _bd[0]['family']) == ('question', 'localization'), _bd)
check('it names both sides and the texts',
      bool(_bd) and all(w in _bd[0]['message'] for w in
                        ('English', 'Serbian', 'Start Free Trial', 'Nastavi')), _bd)
check('it names the case in words, never the flag',
      bool(_bd) and 'free trial' in _bd[0]['message'] and 'is_free_trial' not in _bd[0]['message'],
      _bd)
check('it points at the element', bool(_bd) and _bd[0]['screen'] and _bd[0]['element'], _bd)

_bd = of(run(_with_offer_text({'en': ('Start Free Trial', 'Continue'),
                               'sr': ('Nastavi', 'Nastavi'),
                               'sr-Latn': ('Počni besplatnu probu', 'Nastavi')}))[1],
         'branch-differs-by-locale')
check('FIRES: the default language changes, one other does not',
      len(_bd) == 1 and 'Serbian' in _bd[0]['message']
      and 'Serbian (Latin)' not in _bd[0]['message'], _bd)

_bd = of(run(_with_offer_text({'en': ('Start Free Trial', 'Continue'),
                               'sr': ('Počni besplatnu probu', 'Nastavi'),
                               'sr-Latn': ('Počni besplatnu probu', 'Nastavi')}))[1],
         'branch-differs-by-locale')
check('SILENT: every language changes at the same point', not _bd, _bd)

_bd = of(run(_with_offer_text({'en': ('Start Free Trial', 'Continue'),
                               'sr': ('Počni besplatnu probu', None),
                               'sr-Latn': (None, None)}))[1],
         'branch-differs-by-locale')
check('SILENT: a case with no text of its own shows the default language, not a match',
      not _bd, _bd)

_price = lambda field: [{'type': 'paragraph', 'content': [
    {'type': 'text', 'text': 'Then '},
    {'type': 'variable', 'attrs': {'variableId': f'products.selectedProduct.{field}'}}]}]
_bd = of(run(_with_offer_text({'en': (_price('offer_price'), _price('prod_price')),
                               'sr': (_price('offer_price'), _price('prod_price')),
                               'sr-Latn': (_price('offer_price'), _price('prod_price'))}))[1],
         'branch-differs-by-locale')
check('SILENT: branches that differ only in a price read as different in every language',
      not _bd, _bd)

def _flag(field, value):
    return {'type': '==', 'loose': False,
            'left': {'type': 'var', 'variableId': f'products.selectedProduct.{field}'},
            'right': {'type': 'const', 'value': value}}


def _builder_switch(trial, none):
    """The builder's own shape, flags read as variables: trial, pay-as-you-go, pay-up-front,
    none of them, then the default."""
    t = lambda x: {'type': 'const', 'value': _para(x)}
    return {'type': 'switch', 'cases': [
        [_flag('is_free_trial', True), t(trial)],
        [_flag('is_pay_as_you_go', True), t(none)],
        [_flag('is_pay_up_front', True), t(none)],
        [{'type': '&&', 'predicates': [_flag(f, False) for f in
                                       ('is_free_trial', 'is_pay_as_you_go', 'is_pay_up_front')]},
         t(none)]], 'default': t(trial)}


c = load()
_el = next(e for s in c['screens'] for e in s['elements']['map'].values() if e.get('type') == 'text')
_el['props']['content'] = {'_localizable': True, 'values': {
    'en': _builder_switch('Continue', 'Continue'),
    'sr': _builder_switch('Probaj za 0 din', 'Nastavi')}}
_bd = of(run(c)[1], 'branch-differs-by-locale')
check('FIRES on the builder shape with the flags read as variables', len(_bd) == 1, _bd)
check('...and names its cases in words',
      bool(_bd) and all(w in _bd[0]['message'] for w in
                        ('with a free trial', 'with no offer', 'pay-as-you-go'))
      and 'condition' not in _bd[0]['message'], _bd)

_fx = sorted(f for f in os.listdir(FIX) if f.endswith('.json'))
_hits = {f: of(run(os.path.join(FIX, f))[1], 'branch-differs-by-locale') for f in _fx}
check('SILENT on every tracked fixture', not any(_hits.values()),
      {k: v for k, v in _hits.items() if v})

_bd_f = of(run(_with_offer_text({'en': ('Start Free Trial', 'Start Free Trial'),
                                 'sr': ('Počni besplatnu probu', 'Nastavi')}))[1],
           'branch-differs-by-locale')
_rep = audit_mod.render(_bd_f, load())
check('report: it is asked under "Answer these first"',
      'Answer these first' in _rep and 'which version is right' in _rep, _rep[-1200:])

print('\nmissing-top-country-language')
# `--countries` is the `analytics chart --chart revenue --group-by country` answer as the CLI
# prints it: `data.segments`, a total row plus one row per country code.


def _revenue(**by_country):
    segs = [{'key': None, 'title': 'Total', 'is_total': True,
             'value': sum(by_country.values())}]
    names = {'US': 'United States', 'DE': 'Germany', 'RS': 'Serbia', 'JP': 'Japan',
             'GB': 'United Kingdom', 'FR': 'France', 'IT': 'Italy', 'ES': 'Spain',
             'BR': 'Brazil', 'PT': 'Portugal', 'NO': 'Norway', 'CN': 'China', 'TW': 'Taiwan',
             'XK': 'Kosovo'}
    segs += [{'key': k, 'title': names[k], 'is_total': False, 'value': v}
             for k, v in by_country.items()]
    return {'data': {'value': sum(by_country.values()), 'segments': segs}}


def _with_locales(codes):
    c = load()
    c['locales'] = [{'id': x, 'code': x, 'name': x} for x in codes]
    return c


_tc = of(run(FLOW, countries=_revenue(US=500, DE=300, RS=200, JP=100))[1],
         'missing-top-country-language')
check('FIRES: a top country whose language the flow lacks', len(_tc) == 1, _tc)
check('it is a localization risk',
      bool(_tc) and (_tc[0]['severity'], _tc[0]['family']) == ('risk', 'localization'), _tc)
check('it names the countries, the languages and their share of revenue',
      bool(_tc) and all(w in _tc[0]['message'] for w in
                        ('Germany', 'German', 'Japan', 'Japanese', '27%', '9%')), _tc)
check('it says users there see the default language',
      bool(_tc) and 'English' in _tc[0]['message'], _tc)
check('a country whose language the flow has is not named (US, Serbia)',
      bool(_tc) and 'United States' not in _tc[0]['message']
      and 'Serbia' not in _tc[0]['message'], _tc)

check('SILENT: every top country speaks one of the flow\'s languages',
      not of(run(FLOW, countries=_revenue(US=500, GB=300, RS=200))[1],
             'missing-top-country-language'))
check('SILENT: no revenue at all',
      not of(run(FLOW, countries=_revenue())[1], 'missing-top-country-language'))
check('SILENT: no --countries',
      not of(run(FLOW)[1], 'missing-top-country-language'))
check('SILENT: an unreadable answer degrades, it never crashes',
      run(FLOW, countries={'error': 'forbidden'})[1] is not None
      and not of(run(FLOW, countries={'error': 'forbidden'})[1], 'missing-top-country-language'))

_tc = of(run(FLOW, countries=_revenue(US=900, DE=40, FR=30, JP=20, IT=10))[1],
         'missing-top-country-language')
check('a top-5 country under 5% of revenue is left out',
      len(_tc) == 0, _tc)

_tc = of(run(FLOW, countries=_revenue(US=100, DE=100, FR=100, JP=100, IT=100, ES=100))[1],
         'missing-top-country-language')
check('only the top 5 countries count',
      len(_tc) == 1 and sum(w in _tc[0]['message'] for w in
                            ('Germany', 'France', 'Japan', 'Italy', 'Spain')) == 4, _tc)

check('a region in the flow\'s code still matches: pt-BR covers Brazil and Portugal',
      not of(run(_with_locales(['en', 'pt-BR']), countries=_revenue(BR=100, PT=50))[1],
             'missing-top-country-language'))
check('...and `_` reads as `-`, any case: PT_br',
      not of(run(_with_locales(['en', 'PT_br']), countries=_revenue(BR=100))[1],
             'missing-top-country-language'))
check('Norwegian `no` covers Norway (`nb`)',
      not of(run(_with_locales(['en', 'no']), countries=_revenue(NO=100))[1],
             'missing-top-country-language'))
check('Traditional Chinese does not cover China',
      len(of(run(_with_locales(['en', 'zh-Hant']), countries=_revenue(CN=100))[1],
             'missing-top-country-language')) == 1)
check('zh-TW covers Taiwan',
      not of(run(_with_locales(['en', 'zh-TW']), countries=_revenue(TW=100))[1],
             'missing-top-country-language'))
check('a bare zh covers both China and Taiwan',
      not of(run(_with_locales(['en', 'zh']), countries=_revenue(CN=100, TW=100))[1],
             'missing-top-country-language'))
check('a country with no language in the table is skipped',
      not of(run(FLOW, countries=_revenue(US=100, XK=100))[1], 'missing-top-country-language'))

_f = run(FLOW, countries=_revenue(US=500, DE=300),
         siblings={'Main paywall': [{'code': 'de', 'name': 'German'},
                                    {'code': 'fr', 'name': 'French'}]})[1]
_sib = of(_f, 'missing-sibling-locale')
check('a language the top-country finding names is not repeated by the sibling one',
      len(_sib) == 1 and 'German' not in _sib[0]['message'] and 'French' in _sib[0]['message'],
      _sib)
_f = run(FLOW, countries=_revenue(US=500, DE=300),
         siblings={'Main paywall': [{'code': 'de', 'name': 'German'}]})[1]
check('...and a sibling finding left with nothing is dropped',
      not of(_f, 'missing-sibling-locale') and of(_f, 'missing-top-country-language'), _f)

print('\n--copy-table')
# The copy review reads every visible text side by side in each language. The table is what the
# agent reads instead of the JSON, so it carries the screen, each language's own text, the
# default's text where a language has none, and a switch's branches by case.


def _table(config):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'c.json')
        json.dump(config, open(path, 'w'))
        r = subprocess.run([sys.executable, AUDIT, path, '--copy-table'],
                           capture_output=True, text=True)
    return r.returncode, r.stdout


_c = load()
_rc, _t = _table(_c)
check('exit 0', _rc == 0, _rc)
check('it names every language by its builder name',
      all(n in _t for n in ('English', 'Serbian', 'Serbian (Latin)')), _t[:400])
check('it groups by screen caption', all(f'"{s.get("caption")}"' in _t
                                         for s in _c['screens'] if s.get('caption')), _t[:400])
_first_sr = next(v for v in audit_mod._localizable_values(_c, ['en', 'sr'])
                 if audit_mod.flat_text(v.get('sr'), 'sr')
                 and any(ch.isalpha() for ch in audit_mod.flat_text(v.get('en'), 'en')))
check('it prints a field\'s own text in each language',
      audit_mod.flat_text(_first_sr['en'], 'en') in _t
      and audit_mod.flat_text(_first_sr['sr'], 'sr') in _t, _first_sr)

_c = load()
check('fixture setup: a Serbian value dropped', _drop_first_sr(_c, _para('Only in English')))
check('a language with no text of its own is marked as showing the default',
      'shows English' in _table(_c)[1])

_rc, _t = _table(_with_offer_text({'en': ('Start Free Trial', 'Continue'),
                                   'sr': ('Počni besplatnu probu', 'Nastavi'),
                                   'sr-Latn': ('Počni besplatnu probu', 'Nastavi')}))
check('a switch prints each case by name, with every language under it',
      'with a free trial' in _t and 'in any other case' in _t
      and 'Počni besplatnu probu' in _t and 'Nastavi' in _t, _t[:600])

_c = load()
_c['screens'][0]['elements']['map'][next(iter(_c['screens'][0]['elements']['map']))] = {
    'type': 'text', 'props': {'content': {'_localizable': True, 'values': {
        'en': _para('50%'), 'sr': _para('50%')}}}}
check('a text with no letters is left out', '50%' not in _table(_c)[1])

_rc, _t = _table(load(QUIZ))
check('a one-language flow prints one line and no table',
      _rc == 0 and len(_t.strip().splitlines()) == 1, _t[:300])

# --- Adaptive layout and the app's SDK -------------------------------------------------
# No tracked fixture has an adaptive container, so the check must be silent on all of them and
# fire only on an injected `layout.adaptive`: by platform, by version tier (phone layout below
# the "turns" minimum, "may differ" below the "as designed" one) and by place (Android needs
# more in a fixed or absolute layer).
print('\nadaptive-needs-newer-sdk')
_AD = {'condition': [{'metric': 'available_width', 'min': 600}], 'direction': 'horizontal'}
_ADC = 'adaptive-needs-newer-sdk'


def _sdk_run(config, sdk=None, report=False, stores=None):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'c.json')
        json.dump(config, open(path, 'w'))
        cmd = [sys.executable, AUDIT, path, '--report' if report else '--json']
        cmd += ['--sdk', sdk] if sdk else []
        cmd += ['--stores', stores] if stores else []
        r = subprocess.run(cmd, capture_output=True, text=True)
    if report or r.returncode == 2:
        return r.returncode, r.stdout, r.stderr
    return r.returncode, json.loads(r.stdout)['findings'], r.stderr


for _name in sorted(os.listdir(FIX)):
    if _name.endswith('.json'):
        _cfg = load(os.path.join(FIX, _name))
        _f = _sdk_run(_cfg, 'ios=1.0.0,android=1.0.0')[1]
        check(f'{_name}: no adaptive container, so even SDK 1.0.0 is SILENT',
              not of(_f, _ADC), of(_f, _ADC))
        _out = _sdk_run(_cfg, report=True)[1]
        check(f'{_name}: no adaptive container, no SDK reminder', 'Adapty SDK lays out' not in _out)


def _ad_flow(*ids, layer=None):
    """The permission primer with `layout.adaptive` on `ids` (el_020S in the content, el_023S
    in the footer); `layer` = (element id, position type)."""
    c = load(os.path.join(FIX, 'onboarding-permission-primer.json'))
    m = c['screens'][0]['elements']['map']
    for i in ids:
        m[i]['props']['layout']['adaptive'] = copy.deepcopy(_AD)
    if layer:
        m[layer[0]]['props']['position'] = {'type': layer[1]}
    return c


def _tiers(config, sdk, stores=None):
    """{platform: (phone, differ, need)} from the check itself (its report-only tags)."""
    return {f['_platform']: (f['_phone'], f['_differ'], f['_need'])
            for f in audit_mod.check_adaptive_sdk(config, audit_mod.parse_sdk(sdk), stores)}


_both = _ad_flow('el_020S', 'el_023S')
_f = _sdk_run(_both, 'ios=4.3.2,android=4.0.5')[1]
check('iOS 4.3.2 and Android 4.0.5: one risk per platform, never a blocker',
      sorted(f['severity'] for f in of(_f, _ADC)) == ['risk', 'risk'], of(_f, _ADC))
check('below the "turns" minimum both blocks keep the phone layout, fix asks for the '
      '"as designed" version',
      _tiers(_both, 'ios=4.3.2,android=4.0.5') == {'ios': (2, 0, (4, 6, 0)),
                                                   'android': (2, 0, (4, 5, 0))},
      _tiers(_both, 'ios=4.3.2,android=4.0.5'))
check('iOS 4.4.0 and 4.5.9 turn them but may lay them out differently',
      _tiers(_both, 'ios=4.4.0') == {'ios': (0, 2, (4, 6, 0))}
      and _tiers(_both, 'ios=4.5.9') == {'ios': (0, 2, (4, 6, 0))})
check('Android 4.1.0 to 4.4.x: a footer block is "may differ", not "phone layout"',
      _tiers(_both, 'android=4.2.1') == {'android': (0, 2, (4, 5, 0))}
      and _tiers(_both, 'android=4.4.9') == {'android': (0, 2, (4, 5, 0))})
check('iOS 4.6.0 and Android 4.5.0 lay it out as designed: SILENT',
      not of(_sdk_run(_both, 'ios=4.6.0,android=4.5.0')[1], _ADC))
check('a newer SDK than the minimum is SILENT too',
      not of(_sdk_run(_both, 'ios=5.0,android=4.10.1')[1], _ADC))
_f = _sdk_run(_both, 'ios=4.3.2,android=4.2.1', stores='ios')[1]
check('--stores ios drops the Android finding', [f['message'].count('iOS app')
                                                for f in of(_f, _ADC)] == [1], of(_f, _ADC))

_abs = _ad_flow('el_020S', 'el_023S', layer=('el_020S', 'absolute'))
check('Android 4.2.1: an absolute block keeps the phone layout, the footer one may differ',
      _tiers(_abs, 'android=4.2.1') == {'android': (1, 1, (4, 5, 0))},
      _tiers(_abs, 'android=4.2.1'))
check('Android 4.3.0: the absolute block turns, both may differ',
      _tiers(_abs, 'android=4.3.0') == {'android': (0, 2, (4, 5, 0))})
check('iOS has no layer rule: an absolute block at 4.4.0 may differ, not phone',
      _tiers(_abs, 'ios=4.4.0') == {'ios': (0, 2, (4, 6, 0))})
_fixed = _ad_flow('el_020S', layer=('el_021S', 'fixed'))
check('a block under a fixed ancestor counts as a layer on Android 4.2.1',
      _tiers(_fixed, 'android=4.2.1') == {'android': (1, 0, (4, 5, 0))})
_f = _sdk_run(_abs, 'android=4.2.1')[1]
check('the Android message names the 4.3.0 layer minimum',
      any('4.3.0' in f['message'] for f in of(_f, _ADC)), of(_f, _ADC))

_rc, _out, _ = _sdk_run(_both, report=True)
check('no --sdk: no finding, the report asks the user to check, with both platforms',
      'Adapty SDK lays out' in _out and 'iOS 4.6.0' in _out and 'Android 4.5.0' in _out
      and not of(_sdk_run(_both)[1], _ADC), _out[-900:])
_rc, _out, _ = _sdk_run(_both, 'ios=4.6.0', report=True)
check('--sdk ios only: the reminder names Android alone',
      'Android 4.5.0' in _out and 'iOS 4.6.0' not in _out, _out[-900:])
_rc, _out, _ = _sdk_run(_both, 'ios=4.6.0,android=4.5.0', report=True)
check('both versions stated and new enough: no reminder, no finding',
      'Adapty SDK lays out' not in _out and 'needs a newer SDK' not in _out, _out[-900:])
_rc, _out, _ = _sdk_run(_both, 'ios=4.3.2', report=True)
check('a stated old SDK shows in the report as a risk the app fixes',
      'Adapty SDK 4.3.2' in _out and "yours to do in your app's code" in _out, _out[-1500:])
_rc, _out, _ = _sdk_run(_both, stores='android', report=True)
check('--stores android: the reminder names Android alone',
      'Android 4.5.0' in _out and 'iOS 4.6.0' not in _out, _out[-900:])
_rc, _out, _ = _sdk_run(_abs, stores='android', report=True)
check('a block in a layer: the reminder names the Android layer minimum',
      'Android below 4.3.0 for a block in a pinned or attached layer' in _out, _out[-900:])
_rc, _, _err = _sdk_run(_both, 'ios4')
check('a malformed --sdk is a usage error (exit 2)', _rc == 2 and '--sdk' in _err, _err)
_rc, _, _err = _sdk_run(_both, 'windows=1.0')
check('an unknown platform in --sdk is a usage error (exit 2)', _rc == 2, _err)
check('a version suffix is dropped, a short version is padded',
      audit_mod.parse_sdk('ios=4.6.0-beta.1,android=4.5') == {'ios': (4, 6, 0),
                                                               'android': (4, 5, 0)})

_state = load(os.path.join(FIX, 'onboarding-permission-primer.json'))
_m = _state['screens'][0]['elements']['map']
_m['el_020S']['propsByState'] = {'selected': {'layout': {**_m['el_020S']['props']['layout'],
                                                         'adaptive': _AD}}}
check('an adaptive in a state only (ignored on publish): SILENT, and no reminder',
      not of(_sdk_run(_state, 'ios=4.0.0')[1], _ADC)
      and 'Adapty SDK lays out' not in _sdk_run(_state, report=True)[1])


def _comp_flow(place_under=None, layer=None):
    """The permission primer with a component `pb_cards` (an adaptive stack of two texts),
    placed as a `global` node under `place_under` (None: defined, never placed)."""
    c = load(os.path.join(FIX, 'onboarding-permission-primer.json'))
    text = {k: v for k, v in c['screens'][0]['elements']['map'].items()
            if v.get('type') == 'text'}
    tid, t = next(iter(text.items()))
    stack = {'id': 'el_cards', 'type': 'stack',
             'props': {'width': {'type': 'fill'}, 'height': {'type': 'hug'},
                       'position': {'type': 'relative'},
                       'layout': {'direction': 'vertical', 'alignH': 'start', 'alignV': 'start',
                                  'distribution': {'type': 'gap', 'gap': 8}, 'adaptive': _AD}}}
    c.setdefault('components', {})['pb_cards'] = {
        'map': {'el_cards': stack, 'el_ca': {**copy.deepcopy(t), 'id': 'el_ca'},
                'el_cb': {**copy.deepcopy(t), 'id': 'el_cb'}},
        'hierarchy': {'id': 'root', 'children': [
            {'id': 'el_cards', 'children': [{'id': 'el_ca'}, {'id': 'el_cb'}]}]}}
    if place_under:
        def add(n):
            if n.get('id') == place_under:
                n.setdefault('children', []).append({'id': 'pb_cards', 'type': 'global'})
                return True
            return any(add(ch) for ch in n.get('children') or [])
        add(c['screens'][0]['elements']['hierarchy'])
    if layer:
        c['screens'][0]['elements']['map'][layer[0]]['props']['position'] = {'type': layer[1]}
    return c


_comp = _comp_flow('el_021S')
check('an adaptive stack in a component a screen places is found like one on the screen',
      _tiers(_comp, 'ios=4.3.2,android=4.0.5') == {'ios': (1, 0, (4, 6, 0)),
                                                   'android': (1, 0, (4, 5, 0))},
      _tiers(_comp, 'ios=4.3.2,android=4.0.5'))
check('a component placed under a fixed ancestor counts as a layer on Android 4.2.1',
      _tiers(_comp_flow('el_021S', layer=('el_021S', 'fixed')), 'android=4.2.1')
      == {'android': (1, 0, (4, 5, 0))})
check('a component no screen places is SILENT, and no reminder',
      not of(_sdk_run(_comp_flow(), 'ios=4.0.0')[1], _ADC)
      and 'Adapty SDK lays out' not in _sdk_run(_comp_flow(), report=True)[1])

# --- What an older SDK draws differently (SDK_FLOORS) ----------------------------------
# No tracked fixture has a media fade, gradient text or a custom element, so the check must be
# silent on all of them, and fire per platform below 4.4.0 on each injected kind.
print('\ndrawn-by-newer-sdk')
_DRC = 'drawn-by-newer-sdk'
_GRAD = {'type': 'gradient', 'angle': 90,
         'stops': [{'color': {'type': 'hex', 'hex': '#B794F4'}, 'position': 0},
                   {'color': {'type': 'hex', 'hex': '#F687B3'}, 'position': 1}]}

for _name in sorted(os.listdir(FIX)):
    if _name.endswith('.json'):
        _cfg = load(os.path.join(FIX, _name))
        check(f'{_name}: nothing an older SDK draws differently, so even SDK 1.0.0 is SILENT',
              not of(_sdk_run(_cfg, 'ios=1.0.0,android=1.0.0')[1], _DRC))
        check(f'{_name}: no SDK-floor reminder',
              'draws part of this flow only from' not in _sdk_run(_cfg, report=True)[1])


def _floor_flow(*kinds, fade=None, version_gate=False):
    """The permission primer with each of `kinds` added to its one screen: 'image-fade',
    'video-fade', 'gradient-text' (on el_001T), 'custom-element'. `fade` overrides the fade
    value; `version_gate` puts an `sdk.version` visibility on the gradient text."""
    c = load(os.path.join(FIX, 'onboarding-permission-primer.json'))
    el = c['screens'][0]['elements']
    m, kids = el['map'], el['hierarchy']['children']
    for k in kinds:
        if k == 'gradient-text':
            m['el_001T']['props']['color'] = copy.deepcopy(_GRAD)
            if version_gate:
                m['el_001T']['props']['visibility'] = {'type': 'conditional', 'condition': {
                    'type': '>=', 'left': {'type': 'var', 'variableId': 'sdk.version'},
                    'right': {'type': 'string', 'value': '4.4.0'}}}
        else:
            eid, etype = {'image-fade': ('el_img', 'image'), 'video-fade': ('el_vid', 'video'),
                          'custom-element': ('el_ce', 'custom-element')}[k]
            props = {}
            if k.endswith('fade'):
                props['fade'] = fade if fade is not None else {'edge': 'bottom', 'length': 40}
            m[eid] = {'type': etype, 'props': props}
            kids.append({'id': eid})
    return c


def _floors(config, sdk, stores=None):
    """{platform: (kinds, need)} from the check itself (its report-only tags)."""
    return {f['_platform']: (sorted(f['_kinds']), f['_need'])
            for f in audit_mod.check_sdk_floors(config, audit_mod.parse_sdk(sdk), stores)}


_all = _floor_flow('image-fade', 'video-fade', 'gradient-text', 'custom-element')
_f = _sdk_run(_all, 'ios=4.3.2,android=4.3.0')[1]
check('iOS 4.3.2 and Android 4.3.0: one risk per platform, never a blocker',
      sorted(f['severity'] for f in of(_f, _DRC)) == ['risk', 'risk'], of(_f, _DRC))
check('each kind is named, and the fix asks for 4.4.0',
      _floors(_all, 'ios=4.3.2') == {'ios': (['custom-element', 'gradient-text', 'image-fade',
                                              'video-fade'], (4, 4, 0))},
      _floors(_all, 'ios=4.3.2'))
_msg = of(_f, _DRC)[0]['message']
check('the message says what an older app shows, by screen name and with no element id',
      'whole, without the fade' in _msg and 'first colour' in _msg and 'fallback' in _msg
      and '"Welcome"' in _msg and 'el_' not in _msg, _msg)
check('4.4.0 and newer draw it all: SILENT',
      not of(_sdk_run(_all, 'ios=4.4.0,android=4.8.1')[1], _DRC))
check('--stores ios leaves Android out',
      [f['_platform'] for f in audit_mod.check_sdk_floors(
          _all, audit_mod.parse_sdk('ios=4.3.2,android=4.3.0'), 'ios')] == ['ios'])
for _kind in ('image-fade', 'video-fade', 'gradient-text', 'custom-element'):
    check(f'{_kind} alone fires on iOS 4.3.2',
          _floors(_floor_flow(_kind), 'ios=4.3.2') == {'ios': ([_kind], (4, 4, 0))},
          _floors(_floor_flow(_kind), 'ios=4.3.2'))
for _bad in ({'edge': 'middle', 'length': 40}, {'edge': 'bottom', 'length': 0},
             {'edge': 'bottom', 'length': True}, 'bottom'):
    check(f'a fade publishing skips ({_bad!r}) is not drawn on any SDK: SILENT here',
          not _floors(_floor_flow('image-fade', fade=_bad), 'ios=4.3.2'))
check('gradient text under an sdk.version visibility already has its older-SDK copy: SILENT',
      not _floors(_floor_flow('gradient-text', version_gate=True), 'ios=4.3.2'))
_rc, _out, _ = _sdk_run(_all, report=True)
check('no --sdk: no finding, the report asks the user to check, with both platforms',
      'draws part of this flow only from iOS 4.4.0 and Android 4.4.0 on' in _out
      and not of(_sdk_run(_all)[1], _DRC), _out[-900:])
_rc, _out, _ = _sdk_run(_all, 'ios=4.6.0', report=True)
check('--sdk ios only: the reminder names Android alone',
      'only from Android 4.4.0 on' in _out, _out[-900:])
_rc, _out, _ = _sdk_run(_all, 'ios=4.6.0,android=4.5.0', report=True)
check('both platforms stated: no reminder', 'draws part of this flow only from' not in _out)

# The numbers are the published schema's: its `$defs.LayoutAdaptive` description owns them.
try:
    with urllib.request.urlopen('https://app.adapty.io/flow-schema/latest.json',
                                timeout=30) as _r:
        _desc = json.load(_r)['$defs']['LayoutAdaptive']['description']
except Exception as _exc:   # offline: say so, never a red row on a file this repo does not own
    print(f'  SKIP  LayoutAdaptive description unavailable: {_exc}')
else:
    def _v(t):
        return tuple(int(x) for x in (t + '.0.0').split('.')[:3])
    _m1 = re.search(r'as designed on iOS SDK ([\d.]+)\+ and Android SDK ([\d.]+)\+', _desc)
    _m2 = re.search(r'below iOS ([\d.]+) and Android ([\d.]+), or Android ([\d.]+) in a hug '
                    r'footer of a flat or hero screen, a screen fixed layer or an element '
                    r'absolute layer', _desc)
    check('the published description still states the SDK numbers in the shape read here',
          bool(_m1 and _m2), _desc[-600:])
    if _m1 and _m2:
        check('ADAPTIVE_AS_DESIGNED matches the published description',
              audit_mod.ADAPTIVE_AS_DESIGNED == {'ios': _v(_m1[1]), 'android': _v(_m1[2])},
              (_m1.groups(), audit_mod.ADAPTIVE_AS_DESIGNED))
        check('ADAPTIVE_TURNS and ADAPTIVE_ANDROID_LAYER match the published description',
              audit_mod.ADAPTIVE_TURNS == {'ios': _v(_m2[1]), 'android': _v(_m2[2])}
              and audit_mod.ADAPTIVE_ANDROID_LAYER == _v(_m2[3]),
              (_m2.groups(), audit_mod.ADAPTIVE_TURNS, audit_mod.ADAPTIVE_ANDROID_LAYER))


# --- The download size of the live version ----------------------------------------------
# The numbers production returned for a published 5-language flow (gzip 905 221, one language
# 377 655); the shape is the `flows versions list --json` answer. `is_heavy` is the only verdict.
print('\nheavy-download')
CLEAN = os.path.join(FIX, 'timeline-anchored.json')   # exits 0: no blocker of its own


def _size(heavy=True, gzip=905_221, locales=5, single=377_655, single_heavy=False,
          images=902_835, texts=0, copies=5):
    return {'raw_bytes': 1_196_369, 'is_heavy': heavy, 'brotli_bytes': 461_372, 'gzip_bytes': gzip,
            'embedded_image_bytes': 1_191_852,
            'images': None if images is None else {'raw_bytes': 1, 'brotli_bytes': 1, 'gzip_bytes': images},
            'texts': None if texts is None else {'raw_bytes': 1, 'brotli_bytes': 1, 'gzip_bytes': texts},
            'locales_count': locales, 'heaviest_images': [{'asset_id': 'hero_image', 'bytes': 579_620,
                                                           'copies': copies}],
            'heaviest_locales': [],
            'single_locale': None if single is None else {
                'locale': 'de', 'is_heavy': single_heavy, 'raw_bytes': 500_030,
                'brotli_bytes': 199_950, 'gzip_bytes': single}}


def _versions(*rows):
    return {'data': [dict({'flow_version_id': f'v{i}', 'version': i, 'title': f'Version {i + 1}',
                           'publication_status': 'published', 'config_size': None}, **r)
                     for i, r in enumerate(rows)],
            'meta': {'pagination': {'count': len(rows), 'page': 1, 'pages': 1}}}


def _heavy(versions, config=FLOW):
    _, fs = run(config, versions=versions)
    return [f for f in fs or [] if f['check'] == 'heavy-download']


def _report(versions_text, status='published', config=FLOW):
    with tempfile.TemporaryDirectory() as tmp:
        vp = os.path.join(tmp, 'versions.json')
        open(vp, 'w').write(versions_text)
        r = subprocess.run([sys.executable, AUDIT, config, '--catalog', CATALOG, '--versions', vp,
                            '--report', '--status', status], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


LIVE = lambda **kw: _versions({'state': 'live', 'config_size': _size(**kw)})   # noqa: E731

_hd = _heavy(_versions({'state': 'draft', 'publication_status': None},
                       {'state': 'live', 'config_size': _size()}))
check('a heavy live version is one risk in its own family',
      len(_hd) == 1 and _hd[0]['severity'] == 'risk' and _hd[0]['family'] == 'size', _hd)
check('it names the Android download and the SDK 4.6+ one, as the Flow Builder writes them',
      _hd and '884 KB on Android' in _hd[0]['message']
      and 'SDK 4.6 and later it loads 369 KB.' in _hd[0]['message'], _hd)
check('heavy only with every language: the fix starts with the SDK update, then the part that weighs most',
      _hd and _hd[0]['fix'].startswith('Update your app to Adapty SDK 4.6 or later')
      and 'one image for every language' in _hd[0]['fix'], _hd)
check('no URL in the script: the link is in SKILL.md, where the link lint reads it',
      _hd and 'http' not in _hd[0]['fix'] + _hd[0]['message'], _hd)
_both = _heavy(LIVE(single=528_384, single_heavy=True))
check('heavy with one language too: "also heavy", and no SDK update offered',
      _both and 'it loads 516 KB, also heavy.' in _both[0]['message'] and 'SDK 4.6' not in _both[0]['fix'], _both)
check('the fix follows the heaviest part: texts', 'delete the languages' in
      _heavy(LIVE(single=None, images=100_000, texts=700_000))[0]['fix'].lower())
check('the fix follows the heaviest part: the layout images and texts leave', 'delete screens and elements' in
      _heavy(LIVE(single=None, images=100_000, texts=50_000))[0]['fix'].lower())
check('one copy of each image: smaller or fewer images', 'smaller images or fewer' in
      _heavy(LIVE(single=None, copies=1))[0]['fix'])
check('a size measured before the parts were: images first', 'one image for every language' in
      _heavy(LIVE(single=None, images=None, texts=None))[0]['fix'])
check('a bare list of rows reads the same', len(_heavy(LIVE()['data'])) == 1)
check('megabytes with one decimal', 'downloads 6.4 MB' in _heavy(LIVE(gzip=6_710_886))[0]['message'])
check('halves round up, as the Flow Builder does (526 848 bytes = 514.5 KB -> 515 KB)',
      'downloads 515 KB' in _heavy(LIVE(gzip=526_848))[0]['message'])
check('one language: no SDK 4.6+ download (it is the same)',
      'SDK 4.6' not in _heavy(LIVE(locales=1))[0]['message'])
check('no single_locale (not measured, or no per-language configs): no SDK 4.6+ download',
      'SDK 4.6' not in _heavy(LIVE(single=None))[0]['message'])
check('the server verdict only: light at 1.2 MB is silent, heavy at 100 KB fires',
      _heavy(LIVE(heavy=False, gzip=1_200_000)) == [] and len(_heavy(LIVE(gzip=100_000))) == 1)
check('silent on a heavy previous version, a draft, a size not measured, and no history',
      _heavy(_versions({'state': 'live', 'config_size': _size(heavy=False)},
                       {'state': 'previous', 'config_size': _size()})) == []
      and _heavy(_versions({'state': 'draft', 'config_size': None})) == []
      and _heavy(_versions({'state': 'live', 'config_size': None})) == []
      and _heavy(_versions()) == [])
check('silent without --versions', not [f for f in run(FLOW)[1] or [] if f['check'] == 'heavy-download'])
check('a risk does not block: a flow with no blocker still exits 0',
      run(CLEAN, versions=LIVE())[0] == 0 and _heavy(LIVE(), config=CLEAN), run(CLEAN, versions=LIVE()))
_rc, _rep = _report(json.dumps(LIVE()), config=CLEAN)
check('the report lists it and routes it to what I can fix',
      '884 KB on Android' in _rep and re.search(r'I can fix (all of these|[^\n]*\b1\b)', _rep), _rep[-1500:])
_rc, _rep = _report(json.dumps(LIVE()), status='dirty', config=CLEAN)
check('on a dirty flow the finding is about the published version, the changes measured at their publish',
      'unpublished changes are measured when you publish them' in _rep, _rep[:600])
_rc, _rep = _report(json.dumps(LIVE(heavy=False)), status='dirty', config=CLEAN)
check('a dirty flow with a light live version: a check-it-yourself line for the unpublished changes',
      'download size of your unpublished changes' in _rep, _rep[-900:])
_rc, _rep = _report(json.dumps(_versions({'state': 'draft', 'config_size': None})), status='draft', config=CLEAN)
check('a draft: a check-it-yourself line, never a size of our own', 'Its download size: the server measures it' in _rep,
      _rep[-900:])
for _bad in ('', 'not json', '5', json.dumps({'error': {'status_code': 403}})):
    _rc, _rep = _report(_bad, config=CLEAN)
    check(f'an unreadable history ({_bad[:12]!r}) runs the audit and says the size was not checked',
          _rc == 0 and 'could not read the version history' in _rep.replace("couldn't", 'could not'), _rep[-600:])

# A copy of flow-audit alone: the size reading belongs to flow-generator's `weigh-config.py`.
with tempfile.TemporaryDirectory() as _tmp:
    _alone = os.path.join(_tmp, 'skills', 'flow-audit', 'references')
    shutil.copytree(os.path.dirname(AUDIT), _alone)
    _vp = os.path.join(_tmp, 'versions.json')
    json.dump(LIVE(), open(_vp, 'w'))
    _r = subprocess.run([sys.executable, os.path.join(_alone, 'audit-flow.py'), CLEAN, '--catalog',
                         CATALOG, '--versions', _vp, '--report'], capture_output=True, text=True)
check('flow-audit copied without flow-generator: the audit runs and says the size was not read',
      _r.returncode == 0 and 'flow-generator skill is not installed' in _r.stdout.replace("isn't", 'is not'), _r.stdout[-600:] + _r.stderr)

if fails:
    print(f'\n{len(fails)} FAILED')
    for f in fails:
        print('  -', f)
    sys.exit(1)
print('\nall passed')
