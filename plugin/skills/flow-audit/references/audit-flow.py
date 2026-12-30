#!/usr/bin/env python3
"""Is this flow ready for production?

Structural half of the `flow-audit` skill. Takes a flow config and the app's product
catalog; returns findings. No CLI calls -- `SKILL.md` owns those, so this script stays
testable against fixtures. The one network read is the fonts family downloading each
custom font file the flow uses to read its PostScript name; when a download fails, that part
degrades to a question and the run goes on.

Severity is a verdict input, not a mood:
  blocker  -- the flow will not work for a real user, OR will show them something false
  risk     -- it works and is probably not what anyone intended
  question -- not decidable from the data available; state what you could not see

Every check here is calibrated in both directions against `tests/fixtures/`. See
`checks.md` before changing one -- most of these were wrong on first contact with real
data, and the traps are recorded there.

Usage:
  audit-flow.py <config.json> [--catalog <catalog.json>] [--stores ios,android]
                [--json | --report] [--name <name>] [--flow-id <id>] [--status <status>]
                [--placements <placements.json>] [--ab-tests <ab-tests.json>]
                [--custom-actions id=kind,...] [--answers-disclosed yes|no]
                [--offers <offers.json>]
                [--fonts <fonts.json>] [--countries <countries.json>]
                [--sdk ios=<version>,android=<version>] [--versions <versions.json>]
  audit-flow.py <config.json> --list-offer-products
  audit-flow.py <config.json> --copy-table
Exit: 0 no blockers, 1 at least one blocker, 2 usage or unreadable input.

`--json` prints the raw findings; `--report` prints the user-facing report (verdict,
findings by severity, languages, store review, what happens next, what to check
yourself) and the two are mutually exclusive. `--name`/`--flow-id`/`--status` come
from `flows list`, not the config, and feed `render()`'s header and the
`flow-untitled` check. `--placements` is a JSON array of `placements get` bodies; with
`--flow-id` it answers whether any placement shows this flow; `--ab-tests` is a JSON array
of `ab-tests get` and `cross-ab-tests get` bodies for the tests those placements run, whose variants count. `--offers` maps a product id
to its `product-offers list` rows; `--list-offer-products` prints the product ids bound with an
offer, one per line, which is the list Phase 3 reads offers for. `--fonts` is the answer of
`fonts list --json`: the fonts family then checks the app's current font names, which publishing
uses, instead of the copy saved with the flow. `--countries` is the `analytics chart --chart
revenue --group-by country` answer, for `missing-top-country-language`. `--copy-table` prints every
visible text side by side in each language, for the copy review the agent reads. `--sdk` is
the Adapty SDK version the app ships per platform, when the user has said it; it decides how
the app lays out the flow's adaptive containers and whether it draws the `SDK_FLOORS` kinds.
`--versions` is the `flows versions list --json`
answer: the size the server measured when the live version was published, for `heavy-download`;
an unreadable file, a draft and a `dirty` flow get a check-it-yourself line instead.
"""
import ast, json, os, re, struct, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

# The localization catalog reader, shipped beside this file (a byte-identical copy of
# flow-generator's, so a directory-copy install of this skill alone still has it). Every check
# below reads the resolved view it produces: a stored flow holds `{_lid}` refs, and a check
# that read those directly would see no text anywhere and report a clean flow.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_bytecode = sys.dont_write_bytecode
sys.dont_write_bytecode = True
try:
    import localization as _loc
finally:
    sys.dont_write_bytecode = _bytecode

SEVERITIES = ('blocker', 'risk', 'question')
FAMILIES = ('triggers', 'compliance', 'products', 'variables', 'localization',
            'placeholders', 'placement', 'navigation', 'fonts', 'layout', 'size')


def finding(severity, family, check, message, fix, screen=None, element=None):
    assert severity in SEVERITIES, severity
    assert family in FAMILIES, family
    return {'severity': severity, 'family': family, 'check': check, 'screen': screen,
            'element': element, 'message': message, 'fix': fix}


def screen_name(config, sid):
    """The name the Flow Builder shows for a screen (its `caption`), falling back to
    the id when a screen has none. Every location a user reads goes through this: a
    screen id like `scr_RvSel001` means nothing to them, while "Select plan" is what
    they see in the builder's screen list.
    """
    for s in (config or {}).get('screens') or []:
        if s.get('id') == sid:
            return s.get('caption') or sid
    return sid


def _tag(f, **report_only):
    """Attach report-only fields (underscore-prefixed) that `render()` needs to merge
    findings -- a product title, a store, an amount -- so it never has to parse them
    back out of the message. `--json` strips every underscore key, so the finding
    contract stays the seven keys it has always been."""
    f.update({f'_{k.lstrip("_")}': v for k, v in report_only.items()})
    return f


def load_config(path):
    """Accept either the `config get` envelope or a bare config, and return the READ VIEW:
    every catalog ref inlined, `locales`/`defaultLocale` copied to the top level."""
    doc = json.load(open(path, encoding='utf-8'))
    doc = doc['config'] if isinstance(doc, dict) and 'config' in doc else doc
    return _loc.resolve(doc) if isinstance(doc, dict) else doc


def elements(config):
    """Yield (screen, element_id, element) over every screen element."""
    for s in config.get('screens') or []:
        for eid, e in ((s.get('elements') or {}).get('map') or {}).items():
            yield s, eid, e


# An affordance the copy promises. Deliberately short and specific: the check is that
# copy NAMES an action while neither the element itself NOR ANY ANCESTOR (walked through
# the screen's `elements.hierarchy` tree) carries an interaction. The ancestor walk is
# load-bearing: `tabs-paywall.json`'s "Skip"/"Terms"/"Restore"/"Privacy" and this
# fixture's own "Skip" text are all standalone labels whose tap target lives on a parent
# `stack`, and the walk clears every one of them. `comparison-paywall.json`'s "Restore" /
# "Terms" / "Privacy" (el_CqN7LxyqK8 / el_WiqJNVPbb8 / el_zSZPjSyaqU) are genuinely dead --
# no ancestor is wired, and the whole flow contains no `restorePurchases` action and no
# `openUrl` action anywhere. `cancel anytime` was dropped from the vocabulary: in
# `timeline-anchored.json` it is reassurance copy ("Cancel anytime."), never an
# affordance a user taps, and it was the one true false positive under this vocabulary.
AFFORDANCE_WORDS = ('restore', 'terms', 'eula', 'privacy', 'skip',
                     'manage subscription', 'unsubscribe')

# An affordance is a LABEL, not a sentence -- word-boundary matching alone is not
# enough, since "in terms of cost per session" contains `terms` as a whole word.
# Four reproduced false-positive blockers under raw substring matching, all ordinary
# marketing copy that happens to contain an affordance word in passing: "Restore your
# natural sleep rhythm in 7 days", "We take your privacy seriously and never sell
# your data" (near-boilerplate on a paywall), "The best value in terms of cost per
# session", "Skip the guesswork — we plan every workout for you". The fix: split the
# element's text on the separators a real label ROW uses to pack several affordances
# into one element ("Restore purchase · Terms · Privacy" -- `el_089T` in
# `onboarding-multilocale.json`), then treat a segment as an affordance only when the
# ENTIRE segment (stripped of trailing punctuation) IS that affordance -- the bare
# word, or the word plus one of a small closed set of qualifiers that still read as a
# label ("Restore purchase", "Terms of use"). A segment carrying a sentence around
# the word is never a label, however it is punctuated. `comparison-paywall.json`'s
# "Restore" / "Terms" / "Privacy" (three separate elements, so each is trivially its
# own whole segment) and `el_089T`'s three-affordance row must both still fire.
AFFORDANCE_SEPARATORS = re.compile(r'\s*(?:·|\||•|/|\n)\s*|\s+and\s+', re.I)
AFFORDANCE_QUALIFIERS = ('purchase', 'purchases', 'policy', 'of use', 'of service',
                         '& conditions', 'and conditions')


def _affordance_labels(text):
    """The AFFORDANCE_WORDS this copy names AS A LABEL -- never as a word merely
    present inside a longer sentence. See the module comment above for why."""
    segs = {seg.strip().lower().strip('.,:;!?')
            for seg in AFFORDANCE_SEPARATORS.split(text or '')}
    segs.discard('')
    out = []
    for w in AFFORDANCE_WORDS:
        if w in segs or any(f'{w} {q}' in segs for q in AFFORDANCE_QUALIFIERS):
            out.append(w)
    return out


def flat_text(value, locale=None):
    """Flatten a localizable and/or rich-text value to its literal text.

    Returns '' for a value whose only content is a variable/token/image node -- a price
    element is exactly that shape, so callers must not read '' as "empty field".
    """
    if isinstance(value, dict) and 'values' in value:
        vals = value['values']
        value = vals.get(locale) if locale in (vals or {}) else next(iter((vals or {}).values()), None)
    out = []

    def walk(n):
        if isinstance(n, dict):
            if n.get('type') == 'text':
                out.append(n.get('text', ''))
            for x in (n.get('content') or []):
                walk(x)
        elif isinstance(n, list):
            for x in n:
                walk(x)
        elif isinstance(n, str):
            out.append(n)
    walk(value)
    return ' '.join(''.join(out).split())


def branch_text(value, locale=None):
    """`flat_text`, plus the text of every branch of a conditional-text `switch`.

    `flat_text` renders a switch as '' (see `_has_content`), so a price line written as
    "7 days free, then $4.99/week" inside a switch on the trial flag was invisible to the
    disclosure checks and `trial-terms-incomplete` fired on a screen that states its terms.
    Used by `check_disclosure` and `_is_neutral_field` only: the other text readers are
    calibrated against `flat_text` as it is. Branches are joined with ' | ', as elements are, so a term in one
    branch never runs into the next. Recursed the way `_has_content` recurses, so a switch
    nested in a branch is read too.
    """
    parts = [flat_text(value, locale)]
    v = value
    if isinstance(v, dict) and 'values' in v:
        vals = v['values'] or {}
        v = vals.get(locale) if locale in vals else next(iter(vals.values()), None)
    if isinstance(v, dict) and v.get('type') == 'switch':
        branches = [c[1] for c in (v.get('cases') or [])
                    if isinstance(c, (list, tuple)) and len(c) == 2]
        if 'default' in v:
            branches.append(v['default'])
        parts += [branch_text(b.get('value'), locale) for b in branches if isinstance(b, dict)]
    return ' | '.join(p for p in parts if p)


def node_kinds(value, locale=None):
    """The node `type`s present in a localizable/rich-text value."""
    if isinstance(value, dict) and 'values' in value:
        vals = value['values']
        value = vals.get(locale) if locale in (vals or {}) else next(iter((vals or {}).values()), None)
    kinds = []

    def walk(n):
        if isinstance(n, dict):
            if n.get('type'):
                kinds.append(n['type'])
            for x in (n.get('content') or []):
                walk(x)
        elif isinstance(n, list):
            for x in n:
                walk(x)
        elif isinstance(n, str):
            kinds.append('text')
    walk(value)
    return kinds


def default_locale(config):
    return config.get('defaultLocale') or next(
        (l.get('id') for l in (config.get('locales') or [])), None)


def locale_ids(config):
    """Declared locale ids -- what every `values` map is keyed by."""
    return [l.get('id') for l in (config.get('locales') or []) if l.get('id')]


def locale_names(config):
    """id -> the name the builder shows ("Serbian (Latin)"), never the id or code."""
    return {l.get('id'): l.get('name') or l.get('code') or l.get('id')
            for l in (config.get('locales') or []) if l.get('id')}


def actions_of(element):
    for i in (element.get('interactions') or []):
        for a in (i.get('actions') or []):
            yield i, a


def _parent_map(hierarchy):
    """child element id -> parent element id, from a screen's `elements.hierarchy` tree."""
    pm = {}

    def walk(node, parent):
        nid = node.get('id')
        if parent is not None and nid is not None:
            pm[nid] = parent
        for c in (node.get('children') or []):
            walk(c, nid)
    if hierarchy:
        walk(hierarchy, None)
    return pm


def _wired(eid, elements_map, parent_map):
    """True if this element or any ancestor (per `parent_map`) carries a real interaction."""
    seen = set()
    cur = eid
    while cur is not None and cur not in seen:
        seen.add(cur)
        e = elements_map.get(cur)
        if e and (e.get('interactions') or []):
            return True
        cur = parent_map.get(cur)
    return False


def check_triggers(config):
    out = []
    dl = default_locale(config)
    pm_cache = {}
    for s, eid, e in elements(config):
        m = (s.get('elements') or {}).get('map') or {}
        key = id(s)
        if key not in pm_cache:
            pm_cache[key] = _parent_map((s.get('elements') or {}).get('hierarchy'))
        pm = pm_cache[key]
        txt = flat_text((e.get('props') or {}).get('content'), dl)
        named = _affordance_labels(txt)
        if named and not _wired(eid, m, pm):
            out.append(finding(
                'blocker', 'triggers', 'dead-affordance',
                f'"{txt[:70]}" looks tappable but does nothing: it says '
                f'{_join_and(named)}, and neither it nor anything around it has an '
                f'On Tap action.',
                'Give it an On Tap action that does what the text says. If it names '
                'several things, make each one its own tappable element.',
                s['id'], eid))
        for i, a in actions_of(e):
            if a.get('type') == 'nothing':
                out.append(finding(
                    'risk', 'triggers', 'action-nothing',
                    'A tap here is set to "Do nothing", so it looks tappable and '
                    'nothing happens.',
                    'Give it a real action, or remove the On Tap interaction.',
                    s['id'], eid))
            url = (a.get('payload') or {}).get('url') if a.get('type') == 'openUrl' else None
            if a.get('type') == 'openUrl' and not (
                    url if isinstance(url, str) else flat_text(url, default_locale(config))):
                out.append(finding(
                    'blocker', 'triggers', 'openurl-no-url',
                    'An "Open URL" action has no web address, so the tap goes nowhere.',
                    'Enter the address, or remove the action.',
                    s['id'], eid))
        for i in (e.get('interactions') or []):
            if not (i.get('actions') or []):
                out.append(finding(
                    'risk', 'triggers', 'interaction-no-actions',
                    'This element has an On Tap interaction with no actions in it, so '
                    'the tap does nothing.',
                    'Add an action to it, or remove the interaction.', s['id'], eid))
    return out


def selling_screens(config):
    """A screen sells if it binds a product or carries a purchase action."""
    out = set()
    for s, eid, e in elements(config):
        if ((e.get('props') or {}).get('product') or {}).get('id'):
            out.add(s['id'])
        for _, a in actions_of(e):
            if a.get('type') == 'purchase':
                out.add(s['id'])
    return out


def _runs_in(node):
    """The values of `node` that can run. A web purchase's `onResult` never does: the
    checkout reports only whether it opened, so its outcomes are not compiled."""
    if node.get('type') == 'purchase' and (node.get('payload') or {}).get('type') == 'web':
        payload = {k: v for k, v in node['payload'].items() if k != 'onResult'}
        return [v for k, v in node.items() if k != 'payload'] + [payload]
    return list(node.values())


def _nav_targets(node, sid, order):
    """Every screen a navigate or navigateNext anywhere inside `node` can lead to,
    including inside a conditional's branches and a purchase's or restore's outcomes --
    each is still a way off the screen, and missing branches made the reachability walk
    blind to quiz routing."""
    out = []
    if isinstance(node, dict):
        if node.get('type') == 'navigate':
            tgt = (node.get('payload') or {}).get('screen')
            if tgt:
                out.append(tgt)
        elif node.get('type') == 'navigateNext':
            i = order.index(sid) if sid in order else -1
            if 0 <= i < len(order) - 1:
                out.append(order[i + 1])
        for v in _runs_in(node):
            out += _nav_targets(v, sid, order)
    elif isinstance(node, list):
        for v in node:
            out += _nav_targets(v, sid, order)
    return out


def nav_graph(config):
    """screen id -> screens reachable by one navigate/navigateNext edge, branches included."""
    order = [s['id'] for s in config.get('screens') or []]
    edges = {sid: set() for sid in order}
    for s, eid, e in elements(config):
        for _, a in actions_of(e):
            edges[s['id']].update(_nav_targets(a, s['id'], order))
    return edges


def _element_product_id(e):
    """The product id bound via a `product` ELEMENT's own props, or None.

    The one extraction site for this shape -- it used to be typed out identically in
    `bound_products`, `check_period_claim` and `check_price_integrity`, which is
    exactly the kind of duplication that lets a fix land in one place and miss the
    other two. This shape is the only one that gives a caller an element to attach a
    finding to AND card copy to read (via `card_text`/`_element_blobs`), which is
    why `check_period_claim` and `check_price_integrity` -- both of which need card
    copy -- stay scoped to it alone and never see the shape below.
    """
    return ((e.get('props') or {}).get('product') or {}).get('id')


def _const_purchase_product_id(action):
    """The product id bound by a `const` purchase ACTION's payload, or None.

    A `const` purchase action binds a product with no `product` element behind it and
    no card copy to read (verified against
    `verify-config.py`'s own `missing flowProductId` check, path `...purchase.product`).
    Only the catalog checks (`product-not-in-catalog` and friends) need to see this
    shape, since none of them read card copy -- see `bound_products`.
    """
    if action.get('type') != 'purchase':
        return None
    prod = (action.get('payload') or {}).get('product') or {}
    if prod.get('type') != 'const':
        return None
    return (prod.get('value') or {}).get('id')


def bound_products(config):
    """(screen id, element id, product id) for every product binding in the flow --
    a `product` element's own props, OR a `const` purchase action carried by an
    element's interactions. Catalog-only consumer: this is the shape the four
    catalog checks need (none of them read card copy). `check_period_claim` and
    `check_price_integrity` need card copy, which only the element shape has, so
    they call `_element_product_id` directly and never this function -- see its
    docstring for why that split is deliberate, not an oversight.

    Deduplicated per (screen, element, product): an element carrying both a
    `product` prop AND a `const` purchase action for the same id would otherwise
    report the same binding site twice.
    """
    out = []
    for s, eid, e in elements(config):
        seen_here = set()
        pid = _element_product_id(e)
        if pid:
            out.append((s['id'], eid, pid))
            seen_here.add(pid)
        for _, a in actions_of(e):
            cpid = _const_purchase_product_id(a)
            if cpid and cpid not in seen_here:
                out.append((s['id'], eid, cpid))
                seen_here.add(cpid)
    return out


def _format_sites(sites, config, cap=3):
    """Render binding sites by the screen names the builder shows: 'the "Plans"
    screen', 'the "Plans" and "Offer" screens', 'the "A", "B", "C" screens and 2 more'.

    One entry per SCREEN, not per element -- an element id means nothing to the
    person reading the report, and two cards on one screen are one place to look.
    Capped so a product bound across many screens still reads as one line, with the
    count after 'and' covering every screen that did not make the cut.
    """
    names = []
    for sid, _eid in sites:
        name = screen_name(config, sid)
        if name not in names:
            names.append(name)
    shown = [f'"{n}"' for n in names[:cap]]
    extra = len(names) - len(shown)
    if extra > 0:
        return f'the {", ".join(shown)} screens and {extra} more'
    return f'the {_join_and(shown)} screen' + ('s' if len(shown) > 1 else '')


SUB_PERIODS = {'weekly', 'monthly', 'two_months', 'trimonthly', 'semiannual', 'annual'}


def check_products_catalog(config, catalog, stores):
    """Cross-reference bound products against the live catalog.

    `stores` is the set of stores the app ships on, or None when unknown. Unknown is why
    a store gap is a question rather than a blocker -- the audit cannot see the app.

    `base_plan_id` is read ONLY off a `play_store` entry -- it is a Google Play concept
    and is null on essentially every `app_store` entry, so reading it unscoped fires on
    the whole catalog.

    All four checks below dedup PER PRODUCT, not per binding: the same product bound
    on two elements must produce one finding, not two, and that finding's message
    names every binding site (`_format_sites`) so fixing the deduped finding does not
    leave the user unaware that a second screen binds the same broken product. This
    used to be inconsistent -- `product-not-in-catalog` fired once per binding because
    its `continue` sat before the `seen` check, while the other three checks deduped
    but silently dropped every site after the first. Grouping by product id up front
    fixes both: dedup is now uniform, and no location is ever silently dropped.
    """
    out = []
    if catalog is None:
        if bound_products(config):
            out.append(finding(
                'question', 'products', 'catalog-not-fetched',
                'I could not read your product list, so I could not check the products '
                'this flow sells.',
                'Fetch the product list and run the audit again.'))
        return out
    by_id = {p['id']: p for p in catalog}
    by_pid = {}
    for sid, eid, pid in bound_products(config):
        by_pid.setdefault(pid, []).append((sid, eid))

    for pid, sites in by_pid.items():
        first_sid, first_eid = sites[0]
        # ' It is on the "Plans" screen.' -- or nothing on a one-screen flow, where
        # naming the screen tells the reader nothing.
        sites_str = ('' if len(config.get('screens') or []) <= 1
                     else f' It is on {_format_sites(sites, config)}.')
        prod = by_id.get(pid)
        if prod is None:
            out.append(finding(
                'blocker', 'products', 'product-not-in-catalog',
                f'This flow sells a product that does not exist in your app ({pid}), '
                f'so the purchase will fail.{sites_str}',
                'Choose one of your existing products for it, or create the product '
                'in the Adapty dashboard first.', first_sid, first_eid))
            continue
        title = prod.get('title') or pid
        vendors = prod.get('vendor_products') or {}
        if not prod.get('access_level_id'):
            out.append(finding(
                'blocker', 'products', 'product-no-access-level',
                f'"{title}" has no access level, so someone who buys it gets nothing '
                f'unlocked.{sites_str}',
                'In the Adapty dashboard, open the product and set its access level.',
                first_sid, first_eid))
        if not vendors:
            out.append(finding(
                'blocker', 'products', 'product-store-gap',
                f'"{title}" is not linked to the App Store or Google Play, so nobody '
                f'can buy it.{sites_str}',
                'In the Adapty dashboard, open the product and add its App Store '
                'and/or Google Play product ID.',
                first_sid, first_eid))
        else:
            missing = {'ios': 'app_store', 'android': 'play_store'}
            store_word = {'ios': ('App Store', 'iOS'), 'android': ('Google Play', 'Android')}
            for want, key in missing.items():
                store_name, platform = store_word[want]
                if key in vendors:
                    continue
                if stores is None:
                    out.append(_tag(finding(
                        'question', 'products', 'product-store-gap',
                        f'"{title}" has no {store_name} product ID, so it cannot be '
                        f'bought on {platform}.{sites_str}',
                        f'If you ship on {platform}, send me its {store_name} product ID '
                        f'and I can add it to the product, or add it in the Adapty '
                        f'dashboard.',
                        first_sid, first_eid), _title=title, _store=store_name,
                        _platform=platform, _sites=sites))
                elif want in stores:
                    out.append(_tag(finding(
                        'blocker', 'products', 'product-store-gap',
                        f'"{title}" has no {store_name} product ID, but your app ships '
                        f'on {platform}, so the purchase will fail there.'
                        f'{sites_str}',
                        f'Send me its {store_name} product ID and I can add it to the '
                        f'product, or add it in the Adapty dashboard.',
                        first_sid, first_eid), _title=title, _store=store_name,
                        _platform=platform, _sites=sites))
            play = vendors.get('play_store')
            # A one-time product (lifetime) has no base plan: the SDK sells a Play product
            # without one as a one-time purchase. Only a subscription period needs it.
            if play and not play.get('base_plan_id') and (prod.get('period') or 'monthly') in SUB_PERIODS:
                out.append(finding(
                    'blocker', 'products', 'play-base-plan-missing',
                    f'"{title}" has a Google Play product ID but no base plan ID. '
                    f'Google Play needs both to sell a subscription.'
                    f'{sites_str}',
                    'Send me the base plan ID from Play Console and I can add it to '
                    'the product, or add it in the Adapty dashboard.',
                    first_sid, first_eid))
    return out


def bound_offers(config):
    """(screen id, element id or None, product id, offer id) for every offer a flow binds.

    An offer is bound wherever a product is: a `product` element's props, a `const`
    purchase, the screen's own registry (`screens[].products`), its `_meta.screens`
    declaration, and a structured product ref (`{"kind": "product", "id", "offerId"}`);
    a monthly-plan entry's `fallbackOfferId` is an offer too. The registry is what the
    builder's Products panel shows, so an offer named only there still blocks a publish.
    """
    out, seen = [], set()

    def add(sid, eid, pid, oid):
        if isinstance(pid, str) and pid and isinstance(oid, str) and oid \
                and (sid, eid, pid, oid) not in seen:
            seen.add((sid, eid, pid, oid))
            out.append((sid, eid, pid, oid))

    def refs(o, sid, eid):
        if isinstance(o, dict):
            if o.get('kind') == 'product':
                add(sid, eid, o.get('id'), o.get('offerId'))
            for v in o.values():
                refs(v, sid, eid)
        elif isinstance(o, list):
            for v in o:
                refs(v, sid, eid)

    for s, eid, e in elements(config):
        prod = (e.get('props') or {}).get('product') or {}
        add(s['id'], eid, prod.get('id'), prod.get('offerId'))
        for _, a in actions_of(e):
            if _const_purchase_product_id(a):
                value = ((a.get('payload') or {}).get('product') or {}).get('value') or {}
                add(s['id'], eid, value.get('id'), value.get('offerId'))
        refs(e, s['id'], eid)
    meta = (config.get('_meta') or {}).get('screens') or {}
    for s in config.get('screens') or []:
        for entry in (s.get('products') or []) + ((meta.get(s.get('id')) or {}).get('products') or []):
            add(s.get('id'), None, entry.get('id'), entry.get('offerId'))
            add(s.get('id'), None, entry.get('id'), entry.get('fallbackOfferId'))
    return out


def offer_products(config):
    """The product ids bound with an offer, in first-seen order: the products whose
    offers SKILL.md's Phase 3 reads with `product-offers list`."""
    return list(dict.fromkeys(pid for _, _, pid, _ in bound_offers(config)))


def check_offers(config, catalog, offers):
    """Every bound offer must be one of its product's offers in Adapty.

    `offers` maps a product id to that product's `product-offers list` rows. A flow binds
    an offer by the offer's Adapty `id`; the list also carries the store's own code under
    `store_offers.<store>.offer_id`, and `flows config validate` passes that code, an
    unknown offer id and another product's offer alike (measured, adapty 0.15.0), while the
    builder refuses the publish. A product missing from the catalog is left to
    `product-not-in-catalog`; a product whose offers were not read is one question.
    """
    out = []
    bound = bound_offers(config)
    if catalog is None or not bound:
        return out
    by_id = {p['id']: p for p in catalog}
    by_pair, unread = {}, {}
    for sid, eid, pid, oid in bound:
        if pid not in by_id:
            continue
        if offers is None or pid not in offers:
            unread.setdefault(pid, []).append((sid, eid))
            continue
        if oid not in {o.get('id') for o in offers[pid] or []}:
            by_pair.setdefault((pid, oid), []).append((sid, eid))
    for (pid, oid), sites in by_pair.items():
        title = by_id[pid].get('title') or pid
        sites_str = ('' if len(config.get('screens') or []) <= 1
                     else f' It is on {_format_sites(sites, config)}.')
        listed = [f'"{o.get("title") or o.get("id")}"' for o in offers[pid] or []]
        pick = (f'In the builder, pick one of its offers for that card instead: '
                f'{_join_and(listed)}.' if listed else
                f'"{title}" has no offers in Adapty. Add the offer to the product in the '
                f'Adapty dashboard first, or set the card to "No offer".')
        first_sid, first_eid = next(((s, e) for s, e in sites if e), sites[0])
        out.append(finding(
            'blocker', 'products', 'offer-not-on-product',
            f'This flow sells "{title}" with an offer that is not one of its offers in '
            f'Adapty ({oid}), so the flow cannot be published.{sites_str}',
            pick, first_sid, first_eid))
    if unread:
        titles = [f'"{by_id[p].get("title") or p}"' for p in unread]
        sid, eid = next(iter(unread.values()))[0]
        out.append(finding(
            'question', 'products', 'offers-not-fetched',
            f'I could not read the offers of {_join_and(titles)}, so I could not check '
            f'the offers this flow sells.',
            'Fetch each product\'s offers and run the audit again.', sid, eid))
    return out


# A trial duration is not a billing period: "7 Days Trial" read as weekly, which broke
# the naive version on a real flow. Stripped before any period matching.
TRIAL_RE = re.compile(r'\b\d+\s*(?:-|\s)?\s*(?:day|week|month)s?\s*(?:free\s*)?trial\b'
                      r'|\btrial\b', re.I)

# Ordered longest-unit-first. A multiplied unit ("12 mo") names the OUTER period and must
# be consumed before the bare unit ("mo") can claim it -- otherwise "12 mo • $79.99" on an
# annual product reads as monthly. `once` is deliberately absent: "Billed once a year"
# read as lifetime.
#
# `[\s-]*` between the digit and the unit, not `\s*` -- real copy hyphenates ("12-month
# plan", "3-month plan", "52-week plan") and a bare `\s*` never matches a hyphen, so
# every one of those fell through to the bare-unit rule below and read as monthly/
# weekly instead of annual/quarterly. The bare monthly/weekly rules also gained the
# plural (`months`, `weeks`) -- without it "12-months" matched no rule at all rather
# than falling through, because "month"/"mo"/"mos" all fail their own trailing `\b`
# against the extra trailing "s". The ordering and destructive consumption are
# unchanged: "12 months" is still eaten whole by the annual multiplied-unit rule
# before the bare monthly rule ever sees it, so it still resolves to {'annual'} alone.
# A day count names a period only right after a rate word ("per 7 days", "every 30 days",
# "/365 days"), and only for a store's own lengths. Bare, "7 days" is as often a trial or a
# guarantee ("7 days free"), so it stays out.
DAYS = r'(?:\b(?:per|every|each)\s+|/\s*)'
PERIOD_RULES = [
    ('weekly',    DAYS + r'7[\s-]*days?\b'),
    ('monthly',   DAYS + r'3[01][\s-]*days?\b'),
    ('annual',    DAYS + r'36[56][\s-]*days?\b'),
    ('annual',    r'\b(?:12[\s-]*(?:mo|mos|month|months)|52[\s-]*(?:wk|weeks?))\b'),
    ('quarterly', r'\b(?:3[\s-]*(?:mo|mos|month|months)|13[\s-]*(?:wk|weeks?))\b'),
    ('annual',    r'\b(?:year|yearly|annual|annually|yr)\b|/\s*(?:yr|year)'),
    ('quarterly', r'\b(?:quarter|quarterly)\b'),
    ('monthly',   r'\b(?:month|months|monthly|mo|mos)\b|/\s*(?:mo|month)'),
    ('weekly',    r'\b(?:week|weeks|weekly|wk)\b|/\s*(?:wk|week)'),
    ('lifetime',  r'\b(?:lifetime|one[ -]?time)\b'),
]


# A period word is a genuine billing CLAIM only in a price/billing context -- never
# merely present anywhere in the card's copy. Reproduced: rewriting a real annual
# card's text to "Pro | Weekly progress reports" read as a WEEKLY period claim purely
# because the benefit sentence contains the word "weekly"; `period_terms` also
# returned {monthly} for "Cancel anytime, no monthly fees" (near-boilerplate),
# {annual} for "Save 50% a year" (a savings claim, not a period), and {monthly} for
# "Your monthly report" (a feature, not a plan). The real corpus is terse ("Yearly",
# "Monthly", "12 mo • $79.99"), which is exactly why calibration never caught this --
# every real card's period word WAS the whole point of its segment, so "present
# anywhere" and "in billing context" happened to coincide.
#
# `card_text` joins a card's descendant text elements with " | ", so context is
# judged per SEGMENT, split on that same separator -- one product card's own price
# line must not lend a neighbouring benefit line's unrelated period word legitimacy
# just because `card_text` concatenated them into one blob. Within a segment, a
# period match counts as a claim when EITHER removing the matched text leaves
# nothing but whitespace/punctuation or a bare plan noun (`monthly` alone, or
# `12-month plan`'s trailing `plan` -- the segment names nothing else), OR the
# segment carries a currency amount (`MONEY_RE`), a `/` rate marker (already part of
# several `PERIOD_RULES` alternatives, e.g. `/mo`), or a billing verb (`billed`,
# `per`, `every`, `renews`). A price-VARIABLE's own text never reaches this
# function at all -- `card_text` calls `flat_text`, which renders a `variable` node
# as `''`, so an empty segment is dropped by `card_text` before the join; there is
# no literal "adjacent to a price variable" case left to detect here.
PLAN_LABEL_TRAILERS = {'plan'}
BILLING_VERB_RE = re.compile(r'\b(?:billed|per|every|renews?)\b', re.I)


def _billing_context(segment, start, end):
    """True if the period match `segment[start:end]` sits in a price/billing
    context, per the module comment above `period_terms`."""
    leftover = (segment[:start] + segment[end:]).strip(' \t-—|·/.,')
    if not leftover or leftover.lower() in PLAN_LABEL_TRAILERS:
        return True
    if MONEY_RE.search(segment) or '/' in segment:
        return True
    return bool(BILLING_VERB_RE.search(segment))


def period_terms(text):
    """The billing periods this copy claims, in a price/billing context (see the
    module comment above). Longest unit first, trials stripped, one card-text
    segment at a time."""
    found = set()
    for raw in (text or '').split(' | '):
        segment = TRIAL_RE.sub(' ', raw)
        rest = segment
        for name, rx in PERIOD_RULES:
            for m in list(re.finditer(rx, rest, re.I)):
                if _billing_context(segment, m.start(), m.end()):
                    found.add(name)
                rest = rest[:m.start()] + ' ' * (m.end() - m.start()) + rest[m.end():]
    return found


def _descendants(node):
    ids = [node.get('id')]
    for ch in (node.get('children') or []):
        ids += _descendants(ch)
    return [i for i in ids if i]


def _find_node(node, target):
    if node.get('id') == target:
        return node
    for ch in (node.get('children') or []):
        got = _find_node(ch, target)
        if got:
            return got
    return None


def card_text(config, screen, element_id, locale=None):
    """A product card's own text plus every descendant's, joined.

    A card's price and period live in sibling `text` elements linked through
    `hierarchy`, not nested inside the product element's props.
    """
    els = (screen.get('elements') or {})
    emap, hier = els.get('map') or {}, els.get('hierarchy') or {}
    node = _find_node(hier, element_id)
    ids = _descendants(node) if node else [element_id]
    parts = []
    for eid in ids:
        e = emap.get(eid) or {}
        if e.get('type') != 'text':
            continue
        got = flat_text((e.get('props') or {}).get('content'), locale)
        if got:
            parts.append(got)
    return ' | '.join(parts)


def check_period_claim(config, catalog):
    """A finding is a card naming EXACTLY ONE period term that disagrees.

    A card naming both (`$6.67/MO` beside `12 mo • $79.99`) is the legitimate
    equivalent-price pattern -- 4 of 8 real cards -- so presence is not the test, arity
    is.
    """
    out = []
    if not catalog:
        return out
    by_id = {p['id']: p for p in catalog}
    dl = default_locale(config)
    for s in config.get('screens') or []:
        for eid, e in ((s.get('elements') or {}).get('map') or {}).items():
            pid = _element_product_id(e)
            if not pid or pid not in by_id:
                continue
            actual = by_id[pid].get('period')
            if not actual:
                continue
            claimed = period_terms(card_text(config, s, eid, dl))
            if len(claimed) == 1 and actual not in claimed:
                said = next(iter(claimed))
                out.append(finding(
                    'blocker', 'products', 'period-claim-mismatch',
                    f'This card says {said}, but "{by_id[pid].get("title") or pid}" is '
                    f'set up as {actual}, so buyers see the wrong billing period.',
                    f'Choose the {said} product for this card, or change the text to '
                    f'say {actual}.',
                    s['id'], eid))
    return out


# symbol+digits, or digits+ISO code
MONEY_RE = re.compile(r'(?:[$€£¥₹₽]\s?\d[\d.,]*)'
                      r'|(?:\d[\d.,]*\s?(?:USD|EUR|GBP|RUB|INR)\b)')
VAR_RE = re.compile(r'\b([0-9a-fA-F-]{36})\.([A-Za-z_]+)\b')


def _element_blobs(config, screen, element_id, locale):
    """Per-descendant-element text blobs, variable ids rendered inline.

    Returns `[(eid, blob), ...]` for every descendant `text` element with non-empty
    content -- one entry PER ELEMENT, not one joined string for the whole card. This
    is what lets `hardcoded-price` judge a literal against the specific element that
    carries it (see the scoping comment on `check_price_integrity`).

    A price element's entire content is a single `variable` node -- `flat_text`
    returns '' for it by design, which is exactly why `card_text` cannot be reused
    here. This walk renders the variable's id inline instead of dropping it, which is
    also why the id itself must never be fed into `period_terms`: a variable id looks
    like `<uuid>.prod_price_per_month`, and the word `month` in it is not a period
    claim written by a human.
    """
    els = (screen.get('elements') or {})
    emap, hier = els.get('map') or {}, els.get('hierarchy') or {}
    node = _find_node(hier, element_id)
    ids = _descendants(node) if node else [element_id]
    out = []
    for eid in ids:
        e = emap.get(eid) or {}
        if e.get('type') != 'text':
            continue
        cont = (e.get('props') or {}).get('content')
        val = cont
        if isinstance(cont, dict) and 'values' in cont:
            vals = cont['values'] or {}
            val = vals.get(locale) if locale in vals else next(iter(vals.values()), None)
        parts = []

        def walk(n):
            if isinstance(n, dict):
                if n.get('type') == 'text':
                    parts.append(n.get('text', ''))
                elif n.get('type') == 'variable':
                    parts.append(' ' + str((n.get('attrs') or {}).get('variableId', '')) + ' ')
                for x in (n.get('content') or []):
                    walk(x)
            elif isinstance(n, list):
                for x in n:
                    walk(x)
            elif isinstance(n, str):
                parts.append(n)
        walk(val)
        joined = ' '.join(''.join(parts).split())
        if joined:
            out.append((eid, joined))
    return out


def _card_blob(config, screen, element_id, locale):
    """Whole-card text with variable ids rendered inline, so `foreign-price-variable`
    reads one string. `foreign-price-variable` is deliberately CARD-scoped -- see the
    scoping comment on `check_price_integrity` for why it must stay that way while
    `hardcoded-price` (using `_element_blobs` instead) is element-scoped.
    """
    return ' | '.join(b for _, b in _element_blobs(config, screen, element_id, locale))


def check_price_integrity(config, catalog):
    """Two defects, and they are scoped DIFFERENTLY on purpose -- do not "fix" that.

    `foreign-price-variable`: a card whose ONLY price variable(s) name a DIFFERENT
    product than the one it is bound to. This one stays CARD-scoped, because its
    question is arity over the whole card -- the same logic already established for
    `period-claim-mismatch`: does the card reference its OWN product's price
    variable ANYWHERE among its elements. A card referencing a foreign price variable
    ALONGSIDE its own is the was/now comparison pattern, not a defect: measured on a
    real shipped card that sells its own product and additionally shows a
    struck-through rate from another plan for comparison, purchase binding correct
    throughout. Flagging that trains a user to ignore this whole finding family. Only
    a card with NO reference to its own product's price variable is actually showing
    the wrong price -- that is the real defect this check exists to catch, and it
    stays a blocker.

    `hardcoded-price`: a plain currency literal with no price variable backing it.
    This one is ELEMENT-scoped: it judges each currency literal against the specific
    element that carries it, never against the whole card. A card-scoped test asks
    "does this card use variables at all" when the question that matters is "is THIS
    literal backed by a variable" -- measured false negative: keep a real card's
    price variable, add a sibling text element reading "was $99.99", and the
    card-scoped version reported 0 findings while the fabricated price shipped. A
    real price variable on one element must never license a fabricated literal on a
    sibling. A zero literal ("$0 during trial") is legitimate copy and is excluded --
    only a NON-ZERO literal counts, at either scope.
    """
    out = []
    by_id = {p['id']: p for p in (catalog or [])}
    dl = default_locale(config)
    for s in config.get('screens') or []:
        for eid, e in ((s.get('elements') or {}).get('map') or {}).items():
            pid = _element_product_id(e)
            if not pid:
                continue

            # foreign-price-variable: card-scoped, arity over the whole card's blob.
            blob = _card_blob(config, s, eid, dl)
            refs = {m.group(1) for m in VAR_RE.finditer(blob)}
            foreign = refs - {pid}
            if foreign and pid not in refs:
                names = ', '.join((by_id.get(f, {}).get('title') or f) for f in sorted(foreign))
                out.append(finding(
                    'blocker', 'products', 'foreign-price-variable',
                    f'This card sells "{by_id.get(pid, {}).get("title") or pid}" but '
                    f'shows the price of {names}, so buyers see the wrong price.',
                    'Change the price on this card to the price of the product it sells.',
                    s['id'], eid))

            # hardcoded-price: element-scoped -- judge each descendant text element
            # against ITS OWN blob, not the card's. Anchored at the element that
            # actually carries the literal, not at the card's own element id.
            for lit_eid, elblob in _element_blobs(config, s, eid, dl):
                elrefs = {m.group(1) for m in VAR_RE.finditer(elblob)}
                money = [m.group(0) for m in MONEY_RE.finditer(elblob)]
                nonzero = [m for m in money if re.sub(r'[^\d]', '', m).strip('0')]
                if nonzero and not elrefs:
                    out.append(_tag(finding(
                        'blocker', 'products', 'hardcoded-price',
                        f'{nonzero[0]} is typed into the text here. If it is a price, '
                        f'it will not show in the buyer\'s currency and will not '
                        f'change when you change the price in the store.',
                        'If it is a price, replace it with the product\'s price. If '
                        'it is a savings figure, check that it still holds when '
                        'prices change.',
                        s['id'], lit_eid), _amount=nonzero[0]))
    return out


# A localizable field carrying only a `variable`/`token`/`image` node has no literal
# text by construction -- a price element's whole content IS a `variable` node. A
# literal-text-only presence test reports every price on every paywall as empty, which
# is the exact bug that made an earlier version of `check_localization` miss its own
# injected defect. An empty `text` node is deliberately NOT in this list: a paragraph
# containing `{'type': 'text', 'text': ''}` carries no content at all and must still
# count as empty.
SUBSTANTIVE_NODES = ('variable', 'token', 'image')


def _localizable_values(config, locales):
    """The `values` maps that contribute to locale coverage."""
    found = []
    default_only = set()

    def walk(o):
        if isinstance(o, dict):
            if id(o) in default_only:
                return
            for _, _, field in _loc._custom_fixed_value_slots(o):
                if field.get('includeInLocalizations') is not True:
                    default_only.add(id(field['value']))
            vals = o.get('values')
            if isinstance(vals, dict) and set(vals) & set(locales):
                found.append(vals)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(config)
    return found


def _has_content(value, locale):
    """A value counts as present if it carries literal text OR a variable/token/image
    node. See `SUBSTANTIVE_NODES` above for why -- get this wrong and the check is
    worthless, because it either misses a truly empty translation or flags every price.

    A per-locale IMAGE ELEMENT value is a second trap of the exact same shape, and it
    was measured firing an `empty-translation` false positive on two real, working
    fixtures (`onboarding-quiz-paywall.json`, `vpn-timer-draft.json`) before this
    clause existed: the value there is a bare `{'id': ..., 'url': ...}` object with
    NO `type` discriminator at all (`verify-config.py`'s own image check reads the
    same shape), so `node_kinds`/`flat_text` -- which only understand richtext-shaped
    nodes (`type` + `content`) -- see nothing and call it empty. A truthy `url` is
    the signal; an unfilled slot is `{}` and stays correctly empty. A video value is
    `{'previewUrl': ..., 'videoUrl': ...}`, so a non-blank `videoUrl` is its signal.

    A CONDITIONAL-TEXT `switch` is the third trap of the same shape, and it was measured
    firing an `empty-translation` BLOCKER on three legitimate, service-approved fields in
    a real onboarding flow: the per-locale value there is not a block array
    at all but `{'type': 'switch', 'cases': [[cond, const], ...], 'default': const}`, so
    `flat_text`/`node_kinds` see nothing and call it empty. This is the copy a
    personalization payoff is made of -- the highest-value pattern `onboarding-teardown`
    recommends -- so the false positive landed a blocker on exactly the screen the sibling
    skill exists to produce. The branches are recursed rather than the type merely
    accepted, so an all-empty switch still counts as empty.

    KNOWN LIMITATION, deliberately not fixed here: `flat_text` still returns '' for a
    switch, so a conditional field is invisible to the `same`-as-base parity count and to
    every other check that reads visible text, except the two disclosure checks
    (`no-period-disclosed`, `trial-terms-incomplete`), which read `branch_text` after a
    false positive on trial terms written inside a switch. Widening `flat_text` itself
    reaches the price checks, which are calibrated against measured false positives, so
    each further reader needs its own calibration rather than a ride on this one.
    """
    if flat_text(value, locale):
        return True
    if any(k in SUBSTANTIVE_NODES for k in node_kinds(value, locale)):
        return True
    if isinstance(value, dict) and value.get('type') == 'switch':
        branches = [c[1] for c in (value.get('cases') or [])
                    if isinstance(c, (list, tuple)) and len(c) == 2]
        if 'default' in value:
            branches.append(value['default'])
        return any(_has_content(b.get('value'), locale)
                   for b in branches if isinstance(b, dict))
    return isinstance(value, dict) and any(
        isinstance(value.get(k), str) and value[k].strip() for k in ('url', 'videoUrl'))


def _is_media_field(vals, base):
    """True when this localizable holds an image or video: `{id, url, previewValue?}` or
    `{videoUrl, ...}`, read off the default locale's value (or any value, if it has none)."""
    v = vals.get(base) if base in vals else next(iter(vals.values()), None)
    return isinstance(v, dict) and any(
        isinstance(v.get(k), str) and v[k].strip() for k in ('url', 'videoUrl'))


# A bare link address: the whole default-locale value is one URL and nothing else.
BARE_URL_RE = re.compile(r'^(?:https?://|mailto:|tel:)\S+$', re.I)


def _link_values(config):
    """The `values` maps of every openUrl action's `url`, by identity. A link address is
    usually the same in every locale on purpose (one Terms page, one Privacy page), and a
    locale with no value of its own opens the default's, so it is never a missing translation.
    `verify-config.py` tells the builder never to copy the default into other locales to fill
    the gap, so counting it would make the two skills contradict each other."""
    found = set()

    def walk(o):
        if isinstance(o, dict):
            if o.get('type') == 'openUrl':
                url = (o.get('payload') or {}).get('url')
                if isinstance(url, dict) and isinstance(url.get('values'), dict):
                    found.add(id(url['values']))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(config)
    return found


def _is_link_field(vals, base, links):
    """True for an openUrl url (see `_link_values`), or for any localizable whose default
    value is a bare URL: either way the default is meant to serve every locale."""
    if id(vals) in links:
        return True
    text = flat_text(vals.get(base), base).strip() if base in vals else ''
    return bool(BARE_URL_RE.match(text))


def _is_empty_value(v):
    """The catalog's emptiness rule, for either value family: text or media."""
    if isinstance(v, dict) and v.get('type') != 'switch' and ('url' in v or 'videoUrl' in v):
        return _loc.is_empty('image' if 'url' in v else 'video', v)
    return _loc.is_empty('rich-text', v)


def _is_neutral_field(vals, base):
    """True when the default locale's text, every branch included, has no letters: a lone
    price variable, "50%", "4.9". A locale without it falls back to that same text, so it
    is neither missing nor untranslated."""
    return base in vals and not any(ch.isalpha() for ch in branch_text(vals[base], base))


def locale_coverage(config):
    """Per-locale coverage stats and examples, over every localizable value in the flow.

    `stat[code]` is `{'missing', 'empty', 'same'}` int counts, keyed by locale ID:
    `missing` is the field has no value for this locale, or an empty one -- both fall back
    to the default locale's text; `empty` is a value that is NOT empty by the catalog's rule
    and still shows nothing (whitespace only), so the field is blank there; `same`
    is the value is identical to the base locale's text (a proper noun, or a missed
    translation -- `check_localization` cannot tell which, so it is a risk, not a
    blocker). `examples[code]` holds up to 4 sample base-locale strings behind a
    `same` hit, for the report to show.
    """
    locales = locale_ids(config)
    base = default_locale(config)
    stat = {l: {'missing': 0, 'empty': 0, 'same': 0} for l in locales}
    examples = {l: [] for l in locales}
    links = _link_values(config)
    for vals in _localizable_values(config, locales):
        base_text = flat_text(vals.get(base), base) if base in vals else ''
        media = _is_media_field(vals, base)
        # A link address, or text with no letters, falls back to the default's on purpose:
        # neither missing nor untranslated. A blank one still shows nothing, so `empty` still
        # counts.
        link = _is_link_field(vals, base, links) or _is_neutral_field(vals, base)
        for code in locales:
            # An EMPTY value ('' , [], an emptied paragraph) is the same as no value: both
            # fall back to the default locale's text. So both count as missing, never as a
            # blank field.
            if code not in vals or _is_empty_value(vals[code]):
                # A locale with no media entry shows the default locale's file (the SDK
                # resolves a locale's assets on top of the default's), so it is not missing --
                # and counting it would push a copy of the default's image, preview and all,
                # into every locale.
                if not media and not link:
                    stat[code]['missing'] += 1
                continue
            if not _has_content(vals[code], code):
                stat[code]['empty'] += 1
                continue
            if code != base and not link and base_text \
                    and flat_text(vals[code], code) == base_text and len(base_text) > 3:
                stat[code]['same'] += 1
                if len(examples[code]) < 4:
                    examples[code].append(base_text[:40])
    return stat, examples


def _text_field_total(config, locales):
    """The text fields a language is expected to translate: no media, no link address, no
    letterless text (see `locale_coverage`)."""
    base = default_locale(config)
    links = _link_values(config)
    return sum(1 for vals in _localizable_values(config, locales)
               if not _is_media_field(vals, base) and not _is_link_field(vals, base, links)
               and not _is_neutral_field(vals, base))


def untranslated_locales(config, locales, stat):
    """Languages with no translated text at all: every text field either repeats the
    default language's text or has none. A user there sees the default language, so the
    repeats are not names, and no note may call them that."""
    base = default_locale(config)
    total = _text_field_total(config, locales)
    return [c for c in locales if c != base and total and stat[c]['same']
            and stat[c]['same'] + stat[c]['missing'] >= total]


def check_localization(config):
    """`empty-translation` and `locale-entirely-empty` are blockers -- a user in that
    locale sees a blank field, or a whole language that was declared and never filled.
    `untranslated` is different in kind, not just severity: matching the base locale is
    not itself wrong (a brand name is SUPPOSED to be identical everywhere), so it can
    only ever be a risk, and it is reported ONCE for the whole flow rather than once
    per locale.

    That last point is a deliberate departure from the plan this check was written
    from: appending one `untranslated` finding per locale double-counts a value that
    is identical across every non-base locale (this fixture's two brand-name hits are
    identical in BOTH `sr` and `sr-Latn`), and the coverage table already carries the
    per-locale breakdown -- a second, per-locale finding would just restate it.
    """
    out = []
    locales = locale_ids(config)
    if not locales:
        return out
    base = default_locale(config)
    # The builder shows a language by its name ("Serbian (Latin)"), not its code.
    name = locale_names(config)
    nm = lambda c: name.get(c) or c
    stat, examples = locale_coverage(config)
    total = _text_field_total(config, locales)

    for code in locales:
        s = stat[code]
        if s['empty']:
            out.append(finding(
                'blocker', 'localization', 'empty-translation',
                f'{s["empty"]} text field(s) are empty in {nm(code)}, so those parts of '
                f'the screen show nothing in {nm(code)}.',
                f'Fill in the {nm(code)} text, or remove {nm(code)} from the flow\'s '
                f'languages.'))
        if total and 0 < s['missing'] < total and code != base:
            # Missing, not empty: the language has no key at all for these fields. One
            # translated field used to be enough to keep a nearly untranslated language
            # out of the report -- measured on a real flow listing Russian with 80 of
            # its 81 text fields missing, which printed only a table row.
            out.append(finding(
                'blocker', 'localization', 'missing-translation',
                f'{nm(code)} is listed as a language, but {s["missing"]} of {total} text '
                f'fields have no {nm(code)} text yet.',
                f'Translate the remaining text into {nm(code)}, or remove {nm(code)} from '
                f'the flow\'s languages.'))
        if total and s['missing'] == total and code != base:
            out.append(finding(
                'blocker', 'localization', 'locale-entirely-empty',
                f'{nm(code)} is listed as a language but has no text anywhere in the flow.',
                f'Translate the flow into {nm(code)}, or remove it from the languages.'))

    # Grouped, once for the whole flow -- see the docstring above for why.
    hit_locales = [code for code in locales if code != base and stat[code]['same']]
    if hit_locales:
        whole = untranslated_locales(config, locales, stat)
        seen = []
        for code in hit_locales:
            for ex in examples[code]:
                if ex not in seen:
                    seen.append(ex)
        counts = ', '.join(f'{nm(code)}: {stat[code]["same"]}' for code in hit_locales)
        shown = ', '.join(f'"{x}"' for x in seen[:4])
        if whole:
            names = _join_and(nm(c) for c in whole)
            message = (f'{names} {"is" if len(whole) == 1 else "are"} not translated: every '
                       f'text is the same as in {nm(base)} ({counts}), for example {shown}.')
            fix = (f'Translate the flow into {names}, or remove '
                   f'{"it" if len(whole) == 1 else "them"} from the languages.')
        else:
            message = (f'Some text is the same as in {nm(base)} ({counts}), for example '
                       f'{shown}. That is expected for brand and product names; the rest '
                       f'may be a missed translation.')
            fix = 'Translate anything in that list that is not a name.'
        out.append(finding('risk', 'localization', 'untranslated', message, fix))
    return out


def copy_table(config):
    """`--copy-table`: every visible text side by side in each language, screen by screen in
    reading order, for the copy review the agent does. A language with no text of its own is
    marked as showing the default's; a text with no letters (a lone price, "50%") is left out;
    a switch prints each case by name with every language under it."""
    locales = locale_ids(config)
    if len(locales) < 2:
        return 'This flow has one language, so there is nothing to compare.'
    base = default_locale(config)
    name = locale_names(config)
    nm = lambda c: name.get(c) or c

    def rows(vals, pick):
        out = []
        for code in [base] + [c for c in locales if c != base]:
            own = pick(vals.get(code)) if code in vals else ''
            out.append(f'    {nm(code)}: ' + (own or f'(shows {nm(base)})'))
        return out

    lines = [f'Copy in every language. {nm(base)} is the default: a language with no text of '
             f'its own shows {nm(base)} there.']
    for s in config.get('screens') or []:
        emap = (s.get('elements') or {}).get('map') or {}
        order = []

        def walk(node):
            if node.get('id') in emap and node['id'] not in order:
                order.append(node['id'])
            for c in node.get('children') or []:
                walk(c)
        if (s.get('elements') or {}).get('hierarchy'):
            walk(s['elements']['hierarchy'])
        order += [eid for eid in emap if eid not in order]
        block = []
        for eid in order:
            e = emap[eid]
            props = e.get('props') or {}
            for prop in ('content', 'placeholder'):
                v = props.get(prop)
                vals = v.get('values') if isinstance(v, dict) else None
                if not isinstance(vals, dict) or base not in vals:
                    continue
                bv = vals[base]
                if isinstance(bv, dict) and bv.get('type') == 'switch':
                    texts = _switch_leaves(bv)
                    if None in texts or not any(ch.isalpha() for t in texts for ch in t):
                        continue
                    block.append('  A text that changes with a condition:')
                    for i, label in enumerate(_case_labels(bv)):
                        block.append(f'   {label}:')

                        def leaf(sw, i=i):
                            if not (isinstance(sw, dict) and sw.get('type') == 'switch'):
                                return ''
                            ls = _switch_leaves(sw)
                            return ls[i] if i < len(ls) and ls[i] else ''
                        block += rows(vals, leaf)
                    continue
                if not any(ch.isalpha() for ch in _printed(bv)):
                    continue
                block.append('  A text' if prop == 'content' else '  A field\'s placeholder')
                block += rows(vals, lambda x: '' if _loc.is_empty('rich-text', x) else _printed(x))
        if block:
            lines += ['', f'Screen "{s.get("caption") or s.get("id")}"'] + block
    return '\n'.join(lines)


# The builder's offer-dependent text is a switch on the selected product's offer flags. A case
# on one of these reads as words in the report; any other case is numbered.
OFFER_CASES = {'is_free_trial': 'with a free trial',
               'is_pay_as_you_go': 'with a pay-as-you-go offer',
               'is_pay_up_front': 'with a pay-up-front offer'}


def _printed(value):
    """What a branch prints, variables included: two branches that differ only in which
    price they show are different, and `flat_text` would read them as the same."""
    out = []

    def walk(n):
        if isinstance(n, dict):
            if n.get('type') == 'text':
                out.append(n.get('text', ''))
            elif n.get('type') in ('variable', 'token'):
                a = n.get('attrs') or {}
                ref = a.get('variableId') or a.get('id') or a.get('name') or ''
                out.append('{' + str(ref).rsplit('.', 1)[-1] + '}')
            for x in (n.get('content') or []):
                walk(x)
        elif isinstance(n, list):
            for x in n:
                walk(x)
        elif isinstance(n, str):
            out.append(n)
    walk(value)
    return ' '.join(''.join(out).split())


def _switch_leaves(sw):
    """Each branch's printed text, cases then default; None for a branch that is not a
    constant text (a nested switch), which this check leaves alone."""
    leaves = [c[1] for c in (sw.get('cases') or []) if isinstance(c, list) and len(c) == 2]
    if sw.get('default') is not None:
        leaves.append(sw['default'])
    return [_printed(x.get('value')) if isinstance(x, dict) and x.get('type') == 'const'
            and not (isinstance(x.get('value'), dict) and x['value'].get('type') == 'switch')
            else None for x in leaves]


def _offer_flag(p):
    """(flag, value) for `<offer flag> == true/false`, the flag read through a product ref
    or as a `<group>.selectedProduct.<flag>` variable; None for any other condition."""
    left, right = (p or {}).get('left') or {}, (p or {}).get('right') or {}
    if (p or {}).get('type') != '==' or right.get('type') != 'const' \
            or not isinstance(right.get('value'), bool):
        return None
    field = left.get('field') if left.get('type') == 'productRef' else \
        str(left.get('variableId') or '').rsplit('.', 1)[-1] if left.get('type') == 'var' else None
    return (field, right['value']) if field in OFFER_CASES else None


def _case_label(p, i):
    """The case in words: the builder's offer cases by name, any other by its number."""
    flag = _offer_flag(p)
    if flag and flag[1]:
        return OFFER_CASES[flag[0]]
    parts = [_offer_flag(x) for x in ((p or {}).get('predicates') or [])] \
        if (p or {}).get('type') == '&&' else []
    if parts and all(x and not x[1] for x in parts):
        return 'with no offer'
    return f'under condition {i + 1}'


def _case_labels(sw):
    labels = [_case_label(c[0] if isinstance(c, list) and c else None, i)
              for i, c in enumerate(sw.get('cases') or [])]
    if sw.get('default') is not None:
        labels.append('in any other case')
    return labels


def _equal_pattern(texts):
    """Which branches print the same text: the shape the languages must agree on."""
    return tuple(tuple(j for j, t in enumerate(texts) if t == texts[i])
                 for i in range(len(texts)))


def _join_or(items):
    items = list(items)
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ' or ' + items[-1]


def check_branch_locales(config):
    """`branch-differs-by-locale`: a text that changes with a condition changes at
    different points in different languages, so users in one language see something users
    in another do not -- "Start Free Trial" for everyone in English, "Continue" without a
    trial in the others. A case with no text of its own in a language shows the default
    language's text there, and is compared as that. A question: only the user knows which
    language says what they meant."""
    out = []
    locales = locale_ids(config)
    if len(locales) < 2:
        return out
    base = default_locale(config)
    name = locale_names(config)
    nm = lambda c: name.get(c) or c

    def describe(texts, labels):
        groups = []
        for i, t in enumerate(texts):
            g = next((g for g in groups if g[0] == t), None)
            if g:
                g[1].append(labels[i])
            else:
                groups.append((t, [labels[i]]))
        if len(groups) == 1:
            return f'"{groups[0][0]}" in every case'
        return ', '.join(f'"{t}" {_join_or(ls)}' for t, ls in groups)

    for s, eid, e in elements(config):
        v = (e.get('props') or {}).get('content')
        vals = v.get('values') if isinstance(v, dict) else None
        bsw = (vals or {}).get(base)
        if not (isinstance(bsw, dict) and bsw.get('type') == 'switch'):
            continue
        bt = _switch_leaves(bsw)
        if len(bt) < 2 or None in bt:
            continue
        labels = _case_labels(bsw)
        groups = {}
        for code in locales:
            if code == base:
                continue
            sw = vals.get(code)
            lt = _switch_leaves(sw) if isinstance(sw, dict) and sw.get('type') == 'switch' else bt
            if len(lt) != len(bt) or None in lt:
                continue
            lt = [t or bt[i] for i, t in enumerate(lt)]
            if _equal_pattern(lt) != _equal_pattern(bt):
                groups.setdefault(_equal_pattern(lt), []).append((code, lt))
        if not groups:
            continue
        parts = [f'{nm(base)}: {describe(bt, labels)}.']
        for members in groups.values():
            first, texts = members[0]
            names = [nm(c) for c, _ in members]
            shown = _join_and(names[:3] + ([f'{len(names) - 3} more'] if len(names) > 3 else []))
            head = shown if len(members) == 1 else f'{shown}, for example {nm(first)}'
            parts.append(f'{head}: {describe(texts, labels)}.')
        out.append(finding(
            'question', 'localization', 'branch-differs-by-locale',
            'This text changes at different points in different languages, so some users see '
            'something others do not. ' + ' '.join(parts),
            'Make every language change at the same point, or tell me which version is right '
            'and I can make the others match it.', s['id'], eid))
    return out


# Anchored or multi-word on purpose. A bare word list flags real copy: "Sample a new
# workout every week" is a legitimate headline, so `sample` alone cannot be a signal.
PLACEHOLDER_RE = re.compile(
    r'lorem ipsum'
    r'|\byour (?:text|headline|title|copy|value) here\b'
    r'|^(?:text|title|subtitle|button|label|heading|placeholder)$'
    r'|\bTODO\b|\bTBD\b|\bFIXME\b'
    r'|\bplaceholder text\b', re.I)


def check_placeholders(config):
    out = []
    dl = default_locale(config)
    for s, eid, e in elements(config):
        txt = flat_text((e.get('props') or {}).get('content'), dl)
        if txt and PLACEHOLDER_RE.search(txt.strip()):
            out.append(finding(
                'risk', 'placeholders', 'placeholder-copy',
                f'This looks like unfinished text: "{txt[:60]}"',
                'Replace it with the real text.', s['id'], eid))
    return out


def _variable_refs(config):
    """Every `variableId` value referenced anywhere in the config as a real
    consumption site -- a `var` predicate operand (`{'type': 'var', 'variableId':
    ...}`), a `purchase` action's dynamic product, or a rich-text `variable` node's
    `attrs`. Walked structurally over the parsed document rather than over a
    serialized blob: a substring scan also matches a vid that happens to be a
    substring of an unrelated string, and undercounts nothing here since every
    consumption site puts the id under a `variableId` key.

    Skips a `setVariable` action node entirely (not just its `payload`), so the
    assignment that PRODUCES a variable is never mistaken for a site that READS one
    -- whether that action names its own target under `payload.id` or
    `payload.variableId`.
    """
    refs = set()

    def walk(n):
        if isinstance(n, dict):
            if n.get('type') == 'setVariable':
                return
            vid = n.get('variableId')
            if isinstance(vid, str):
                refs.add(vid)
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)
    walk(config)
    return refs


def check_variables(config):
    """A producer nobody consumes. `verify-config.py` already owns the reverse (a
    consumer with no producer), so only this direction is checked here.

    Scoped to explicit `setVariable` actions only -- deliberately narrower than an
    earlier draft, which also treated any element's `groupId` as a producer of
    `<groupId>.selectedOptionId`. That fired on every real, shipped fixture that
    has a group, and the reason is that the variable a group implies is not
    decidable from the config alone: a product group's is
    `<groupId>.selectedProduct` (`onboarding-quiz-paywall.json`'s `products` group,
    `comparison-paywall.json`'s), a `tab-item` group's `.selectedOptionId` is the
    selected tab's element ID, read only where a condition names it
    (`tabs-paywall.json`'s three-member `tabs` group switches visible content
    natively with no reader), and a single `selectable` sharing a `groupId` with no other
    member is a plain toggle, not a choice with a reader to find
    (`onboarding-multilocale.json`'s one-member `notify` group). Three different
    real shapes, all of them fine, and no rule short of a fixture-specific
    exception separated them -- so this check stays on the one producer kind the
    config states unambiguously.
    """
    out = []
    produced = {}
    for s, eid, e in elements(config):
        for _, a in actions_of(e):
            if a.get('type') == 'setVariable':
                # The schema's payload is a LIST of `assign` expressions, each naming its
                # variable in `left`; a bare object is the older shape.
                payload = a.get('payload') or []
                assigns = payload if isinstance(payload, list) else [payload]
                for p in assigns:
                    if not isinstance(p, dict):
                        continue
                    left = p.get('left') if isinstance(p.get('left'), dict) else {}
                    vid = left.get('variableId') or p.get('id') or p.get('variableId')
                    if vid:
                        produced.setdefault(vid, (s['id'], eid))
    if not produced:
        return out
    refs = _variable_refs(config)
    for vid, (sid, eid) in produced.items():
        if vid not in refs:
            out.append(finding(
                'risk', 'variables', 'variable-no-consumer',
                f'The variable "{vid}" is set but never used anywhere in the flow.',
                'Use it in a condition or a text field, or remove the "Set Variable" '
                'action that sets it.', sid, eid))
    return out


# --- the FAKE CAROUSEL. A swipeable row of cards with indicator dots is the `carousel`
# element, which is swipeable and draws its OWN dots from `props.dots`. Hand-built as a
# static card plus a row of decorative dot `stack`s it screenshots identically and is
# inert on the device: one frozen slide, no swipe, dots that never move. Nothing else in
# this audit sees it -- it publishes, it renders, and every other gate passes it.
#
# Ported from `flow-generator`'s `verify-config.py` after a user reported the fake
# shipping despite the guidance, and calibrated the same way: the seven fake shapes
# rebuilt from a real carousel export must all be caught, and all 12 real configs in the
# corpus must stay clean. Severity is `risk`, not `blocker` -- the flow sells and
# publishes fine, so this is a quality defect shown to paying users rather than a reason
# to hold the release.
DOT_GLYPHS = set('•‣●○▪▫⚫⚪·∙‧・')
DOT_ICON_NAMES = {'circle', 'dot', 'dotoutline'}
VIEWPORT_PT = 430          # the widest common device; a fixed row past this overflows everywhere


def _fixed(props, axis):
    v = (props.get(axis) or {})
    return v.get('value') if v.get('type') == 'fixed' else None


def _dot_stack(e):
    """A leaf stack small and round enough to be an indicator dot.

    Height anchors the test and width may run to 3x it, because the ACTIVE dot is very
    often a pill. Requiring width == height is what let the reported shape through.
    """
    if e.get('type') != 'stack':
        return False
    pr = e.get('props') or {}
    w, h = _fixed(pr, 'width'), _fixed(pr, 'height')
    if not isinstance(w, (int, float)) or not isinstance(h, (int, float)):
        return False
    return h <= 14 and w <= max(3 * h, 12) and bool(pr.get('borderRadius'))


def _dot_icon(e):
    if e.get('type') != 'icon':
        return False
    ic = (e.get('props') or {}).get('icon') or {}
    return str(ic.get('name', '')).lower() in DOT_ICON_NAMES and (ic.get('size') or 0) <= 16


def _dot_text(e, locale=None):
    """A text node whose visible characters are only bullet glyphs -- `● ○ ○`."""
    if e.get('type') != 'text':
        return False
    txt = flat_text((e.get('props') or {}).get('content'), locale) or ''
    visible = [c for c in txt if not c.isspace()]
    return len(visible) >= 3 and all(c in DOT_GLYPHS for c in visible)


def _row_marker(node, m):
    """(length, index) for an indicator row: how many markers it has and which one is the
    odd one out -- the ACTIVE marker, drawn wider or in another colour. None when no
    single marker stands out."""
    kids = [c.get('id') for c in node.get('children') or []]
    sig = [(json.dumps(((m.get(k) or {}).get('props') or {}).get('width'), sort_keys=True),
            json.dumps(((m.get(k) or {}).get('props') or {}).get('fill'), sort_keys=True))
           for k in kids]
    odd = [i for i, x in enumerate(sig) if sig.count(x) == 1]
    if len(odd) == 2 and len(kids) == 2:
        # Two markers that differ are both unique: take the one with the smaller signature,
        # the same marker on every screen, so its index moves when the active dot moves.
        odd = [sig.index(min(sig))]
    # The row's look (its kinds of marker) joins the key: rows that only share a length are
    # not the same row on two screens.
    return ((len(kids), tuple(sorted(set(sig)))), odd[0] if len(odd) == 1 else None)


def _step_indicator_rows(config):
    """Node ids of dot rows that are a STEP INDICATOR, not a fake slider.

    A fake slider is one frozen screen. A step indicator is the same row repeated on
    several screens with the active marker in a different place on each -- "step 1 of
    3", "step 2 of 3". Both signals are required: a fake slider copied unchanged onto
    two screens keeps its active marker in one place and still fires. Measured on
    Lingua Pro, whose "Progress dots" (three pills, the wide one moving 1 -> 2 -> 3
    across Welcome, Goal and Pace) fired three times as a fake carousel.
    """
    rows = {}
    for s in config.get('screens') or []:
        m = (s.get('elements') or {}).get('map') or {}

        def walk(node):
            kids = node.get('children') or []
            # A marker may hold children (a chip with the step number).
            if len(kids) >= 2 and any(not c.get('children') for c in kids):
                length, odd = _row_marker(node, m)
                if odd is not None:
                    rows.setdefault(length, []).append((s.get('id'), node.get('id'), odd))
            for c in kids:
                walk(c)
        walk((s.get('elements') or {}).get('hierarchy') or {})
    step = set()
    for length, found in rows.items():
        screens = {sid for sid, _, _ in found}
        if len(screens) >= 2 and len({odd for _, _, odd in found}) >= 2:
            step.update(nid for _, nid, _ in found)
    return step


def check_fake_carousel(config):
    out = []
    dl = default_locale(config)
    step_rows = _step_indicator_rows(config)
    for s in config.get('screens') or []:
        m = ((s.get('elements') or {}).get('map') or {})
        if any(e.get('type') == 'carousel' for e in m.values()):
            continue
        hierarchy = (s.get('elements') or {}).get('hierarchy') or {}

        def walk(node):
            kids = node.get('children') or []
            leaves = [(c.get('id'), m.get(c.get('id'), {}))
                      for c in kids if not c.get('children')]
            dots = sorted(i for i, e in leaves if _dot_stack(e) or _dot_icon(e)
                          or _dot_text(e, dl))
            # A dot in each GAP between text-bearing items is a separated list (Restore · Terms ·
            # Privacy), not a pager; an indicator row's dots sit side by side.
            at = {c.get('id'): i for i, c in enumerate(kids)}

            def texty(c):
                ce = m.get(c.get('id')) or {}
                if ce.get('type') == 'text' and not _dot_text(ce, dl):
                    return True
                return any(texty(g) for g in c.get('children') or [])
            if dots and all(0 < at[i] < len(kids) - 1
                            and kids[at[i] - 1].get('id') not in dots and texty(kids[at[i] - 1])
                            and kids[at[i] + 1].get('id') not in dots and texty(kids[at[i] + 1])
                            for i in dots):
                dots = []
            # An indicator's dots come in at most two colours (active and inactive); a row of
            # colour swatches, a palette or a theme picker, shows a different one in each.
            colours = {json.dumps((m.get(i, {}).get('props') or {}).get('fill'), sort_keys=True)
                       for i in dots if m.get(i, {}).get('type') == 'stack'}
            if len(colours) > 2:
                dots = []
            # A single text node of bullet glyphs IS the whole indicator row, so it
            # counts alone; two is the floor otherwise, because a two-slide carousel
            # gets exactly two dots.
            if node.get('id') in step_rows:
                pass
            elif len(dots) >= 2 or any(_dot_text(e, dl) for _, e in leaves):
                out.append(finding(
                    'risk', 'placeholders', 'fake-carousel',
                    f'This looks like a slider but is not one: {len(dots)} dots drawn by '
                    f'hand under a single card. Users see one slide that does not swipe, '
                    f'and the dots never move.',
                    'Replace it with a Carousel element and delete the dots: a Carousel '
                    'swipes and draws its own dots.',
                    s.get('id'), dots[0] if dots else None))
            parent = m.get(node.get('id'), {})
            # `props.layout` is a bare STRING ('auto-height') on a text element, so it
            # cannot be assumed to be an object.
            lay = (parent.get('props') or {}).get('layout')
            lay = lay if isinstance(lay, dict) else {}
            if lay.get('direction') == 'horizontal':
                widths = [_fixed(m.get(c.get('id'), {}).get('props') or {}, 'width')
                          for c in kids
                          if m.get(c.get('id'), {}).get('type') == 'stack']
                widths = [w for w in widths if isinstance(w, (int, float))]
                dist = lay.get('distribution')
                gap = (dist.get('gap') if isinstance(dist, dict) else lay.get('gap')) or 0
                if (len(widths) >= 2 and len(set(widths)) == 1
                        and sum(widths) + gap * (len(widths) - 1) > VIEWPORT_PT):
                    out.append(finding(
                        'risk', 'placeholders', 'fake-carousel',
                        f'{len(widths)} cards in a row ({widths[0]} pt each) are wider than '
                        f'the screen, and there is no Carousel, so the cards past the edge are '
                        f'cut off instead of scrolling.',
                        'Put the cards in a Carousel element so they scroll.',
                        s.get('id'), node.get('id')))
            for c in kids:
                walk(c)

        walk(hierarchy)
    return out


def _norm(text):
    return re.sub(r'[^a-z0-9]', '', (text or '').lower())


def _branches(config):
    """Every conditional that routes on a single-choice answer: yields
    (screen, group id, [(answer ids, target screen ids)], default target screen ids)."""
    order = [s['id'] for s in config.get('screens') or []]
    for s, eid, e in elements(config):
        stack = [a for _, a in actions_of(e)]
        while stack:
            a = stack.pop()
            if not isinstance(a, dict):
                continue
            if a.get('type') != 'conditional':
                continue
            pl = a.get('payload') or {}
            cases, group = [], None
            for case in pl.get('cases') or []:
                if not (isinstance(case, list) and len(case) == 2):
                    continue
                cond, then = case
                preds = (cond.get('predicates') if isinstance(cond, dict)
                         and cond.get('type') in ('&&', '||') else [cond])
                vals = []
                for pd in preds or []:
                    left = (pd or {}).get('left') or {}
                    right = (pd or {}).get('right') or {}
                    vid = left.get('variableId') or ''
                    if (pd.get('type') == '==' and vid.endswith('.selectedOptionId')
                            and right.get('type') == 'const'
                            and isinstance(right.get('value'), str)):
                        group = vid.split('.')[0]
                        vals.append(right['value'])
                if vals:
                    cases.append((vals, _nav_targets(then, s['id'], order)))
            if group and cases:
                yield (s, group, cases,
                       _nav_targets(pl.get('default'), s['id'], order))


def _answers(config, group):
    """customId -> the answer's visible text, for one selectable group."""
    dl = default_locale(config)
    out = {}
    for s in config.get('screens') or []:
        m = (s.get('elements') or {}).get('map') or {}
        pm_children = {}

        def index(n):
            pm_children[n.get('id')] = [c.get('id') for c in n.get('children') or []]
            for c in n.get('children') or []:
                index(c)
        index((s.get('elements') or {}).get('hierarchy') or {})

        def text_of(eid):
            t = flat_text(((m.get(eid) or {}).get('props') or {}).get('content'), dl)
            return ' '.join(x for x in [t] + [text_of(c) for c in pm_children.get(eid, [])]
                            if x).strip()
        n = 0
        for eid, e in m.items():
            pr = e.get('props') or {}
            if pr.get('groupId') == group and e.get('type') == 'selectable':
                # The element that CARRIES the branch on this group is its submit
                # button, not an answer -- the builder makes the quiz's Next button a
                # group member (caption "Button" in the quiz fixture). Counting it as an
                # answer invented a "Next" answer that falls through to a named screen.
                if f'{group}.selectedOptionId' in json.dumps(e.get('interactions') or []):
                    continue
                n += 1
                cid = pr.get('customId')
                if isinstance(cid, str) and cid.strip():
                    out[cid] = text_of(eid) or cid
                else:
                    # An answer with no ID can never be named in a branch, so it always
                    # takes the "otherwise" path -- exactly the answer this check must
                    # see. Keyed so it can never collide with a real ID.
                    ordinal = {1: '1st', 2: '2nd', 3: '3rd'}.get(n, f'{n}th')
                    out[f'\0{n}'] = text_of(eid) or f'the {ordinal} answer'
    return out


def check_navigation(config):
    """Does each quiz branch go where its answer says it should?

    Three checks, each keyed to something observable rather than to intent:
    - a branch naming an answer ID the question does not have can never fire (blocker);
    - a branch that leads to a screen NAMED after a different answer is probably wired
      to the wrong screen (risk);
    - an "otherwise" path that leads to a screen named after ONE answer, while other
      answers also fall through to it, sends those answers to that one answer's screen
      (risk).
    The last two need the name signal on purpose: sending "some" and "talk" to an
    "Accelerated path" screen is a design, not a bug, and must stay silent -- it does
    on the real "Language onboarding" flow this was calibrated against.
    """
    out = []
    cap = {s['id']: s.get('caption') or s['id'] for s in config.get('screens') or []}
    for s, group, cases, default in _branches(config):
        answers = _answers(config, group)
        if not answers:
            continue
        def label(cid):
            text = answers.get(cid) or cid
            if cid.startswith('\0'):
                return text if text.startswith('the ') else f'"{text}"'
            return f'"{text}"' 
        by_name = {}
        for cid, text in answers.items():
            if cid.startswith('\0'):
                continue
            for key in {_norm(cid), _norm(text)} - {''}:
                by_name[key] = cid
        covered = set()
        for vals, targets in cases:
            for v in vals:
                covered.add(v)
                tnames = _join_and(f'"{cap.get(t, t)}"' for t in dict.fromkeys(targets))
                if v not in answers:
                    known = _join_and(f'{label(c)} (ID "{c}")' for c in answers
                                      if not c.startswith('\0'))
                    out.append(finding(
                        'blocker', 'navigation', 'dead-branch',
                        f'The "{cap[s["id"]]}" screen sends people who pick "{v}" '
                        f'{"to " + tnames if tnames else "somewhere"}, but no answer to this '
                        f'question has that ID, so nobody ever goes there: everyone takes '
                        f'the other path.',
                        f'Point this branch at one of the answers the question has: {known}.',
                        s['id']))
                    continue
                for t in targets:
                    owner = by_name.get(_norm(cap.get(t)))
                    if owner and owner != v:
                        out.append(finding(
                            'risk', 'navigation', 'branch-mismatch',
                            f'People who pick {label(v)} on the "{cap[s["id"]]}" screen go to '
                            f'the "{cap.get(t, t)}" screen, which is named after a different '
                            f'answer, {label(owner)}.',
                            f'Check this branch in the builder and point it at the screen '
                            f'meant for {label(v)}.', s['id']))
        rest = [c for c in answers if c not in covered]
        # A dead branch already explains why its answer falls through; saying it again as
        # a fall-through repeats one problem as two.
        if any(v not in answers for vals, _ in cases for v in vals):
            continue
        for t in dict.fromkeys(default):
            owner = by_name.get(_norm(cap.get(t)))
            others = [c for c in rest if c != owner]
            if owner and others:
                out.append(finding(
                    'risk', 'navigation', 'fallthrough-to-answer-screen',
                    f'On the "{cap[s["id"]]}" screen only '
                    f'{_join_and(label(c) for c in covered if c in answers)} '
                    f'{"has" if len(covered) == 1 else "have"} a branch of '
                    f'{"its" if len(covered) == 1 else "their"} own. '
                    f'{_join_and(label(c) for c in others)} also '
                    f'go{"es" if len(others) == 1 else ""} to the "{cap.get(t, t)}" screen, '
                    f'which is named after {label(owner)}.',
                    f'Give {_join_and(label(c) for c in others)} '
                    f'{"its" if len(others) == 1 else "their"} own branch, or point the '
                    f'"otherwise" path at a screen that fits every remaining answer.',
                    s['id']))
    return out


def _custom_ids(node):
    """Every custom action ID inside `node`, conditional branches included -- a quiz
    answer can fire one, and missing it would leave that button out of the question."""
    out = []
    if isinstance(node, dict):
        if node.get('type') == 'custom' and isinstance(node.get('payload'), dict):
            cid = node['payload'].get('id')
            if isinstance(cid, str) and cid:
                out.append(cid)
        for v in node.values():
            out += _custom_ids(v)
    elif isinstance(node, list):
        for v in node:
            out += _custom_ids(v)
    return out


def custom_sites(config):
    """custom action ID -> [(screen id, element id, label)], one entry per element.

    A button is a `stack` whose words live in descendant `text` elements, so the label
    is `card_text`'s descendant walk in the default locale; an icon-only button gets
    the same wording `escape_labels` uses."""
    dl = default_locale(config)
    screens = {s['id']: s for s in config.get('screens') or []}
    out = {}
    for s, eid, e in elements(config):
        for _, a in actions_of(e):
            for cid in _custom_ids(a):
                sites = out.setdefault(cid, [])
                if any(x[:2] == (s['id'], eid) for x in sites):
                    continue
                label = (card_text(config, screens[s['id']], eid, dl)
                         or flat_text((e.get('props') or {}).get('content'), dl)
                         or 'an icon with no text')
                sites.append((s['id'], eid, label))
    return out


def _site_phrase(config, cid, sites):
    where = _join_and(dict.fromkeys(f'"{screen_name(config, sid)}"' for sid, _, _ in sites))
    labels = [lbl for _, _, lbl in sites if lbl != 'an icon with no text']
    on = f' ("{labels[0][:40]}")' if labels else ''
    return f'"{cid}" on {where}{on}'


# --- ANSWER COLLECTION. A flow whose root says `analytics: {collectAnswers: true}` sends its
# quiz answers to Adapty, which stores them with each user's profile: personal data the app's
# privacy policy and its App Store and Google Play privacy forms must cover. Only the user knows
# whether they do, so it is a question until answered with `--answers-disclosed`. Any other shape
# of `analytics` is off on the device, so it asks nothing.
QUESTION_GROUP_TYPES = ('single_choice', 'multi_choice', 'toggle')


def collects_answers(config):
    an = config.get('analytics')
    return isinstance(an, dict) and an.get('collectAnswers') is True


def collected_questions(config):
    """How the user knows each question a collecting flow sends: choice and toggle groups and
    Number Pickers on screens, minus those with `analytics.track: false`. Its analytics title
    when it has one, else the screen it is on; never a group or element id."""
    def tracked(qa):
        return not (isinstance(qa, dict) and qa.get('track') is False)

    def label(qa, sid, count):
        title = qa.get('title') if isinstance(qa, dict) else None
        if isinstance(title, str) and title.strip():
            return '"' + title.strip() + '"'
        where = '"' + screen_name(config, sid) + '"'
        return (f'the questions on the {where} screen' if count > 1
                else f'the question on the {where} screen')

    out = []
    for s in config.get('screens') or []:
        if not isinstance(s, dict):
            continue
        qs = [g.get('analytics') for g in s.get('selectableGroups') or []
              if isinstance(g, dict) and g.get('type') in QUESTION_GROUP_TYPES
              and tracked(g.get('analytics'))]
        qs += [(e.get('props') or {}).get('analytics')
               for e in ((s.get('elements') or {}).get('map') or {}).values()
               if isinstance(e, dict) and e.get('type') == 'wheel-range-picker'
               and tracked((e.get('props') or {}).get('analytics'))]
        untitled = sum(1 for qa in qs if label(qa, s.get('id'), 1).startswith('the '))
        out += [label(qa, s.get('id'), untitled) for qa in qs]
    return list(dict.fromkeys(out))


def check_answer_collection(config, disclosed=None):
    if not collects_answers(config):
        return []
    questions = collected_questions(config)
    which = (f'the answers to {_join_and(questions)}' if questions
             else 'the answers to its questions')
    if disclosed == 'yes':
        return []
    if disclosed == 'no':
        return [finding(
            'risk', 'compliance', 'answer-collection-undisclosed',
            f'This flow sends {which} to Adapty, which keeps them with each user\'s profile, '
            f'and you said your privacy policy and store privacy forms do not cover them yet.',
            'Update your privacy policy, your App Store privacy details and your Google Play '
            'data safety form before you publish, or I can turn answer collection off.')]
    return [finding(
        'question', 'compliance', 'answer-collection-disclosure',
        f'This flow collects quiz answers: it sends {which} to Adapty, which keeps them with '
        f'each user\'s profile. Your privacy policy, your App Store privacy details and your '
        f'Google Play data safety form should say you collect them.',
        'Tell me whether they already cover these answers.')]


def check_custom_actions(config, answers=None):
    answers = answers or {}
    sites = custom_sites(config)
    out = []
    open_ids = [cid for cid in sites if cid not in answers]
    if open_ids:
        listed = '; '.join(_site_phrase(config, cid, sites[cid]) for cid in open_ids)
        out.append(finding(
            'question', 'triggers', 'custom-action-unconfirmed',
            f'These buttons fire custom actions that only your app\'s code can carry out: '
            f'{listed}. If your app does not handle one, its button does nothing when '
            f'tapped. I cannot see your app\'s code, so I do not know what each one does.',
            'Tell me what each one does: asks for a permission, shows the tracking prompt, '
            'shows the rating sheet, signs people in, something else, or nothing yet.'))
    for cid, kind in answers.items():
        if kind == 'none' and cid in sites:
            sid, eid, _ = sites[cid][0]
            out.append(finding(
                'blocker', 'triggers', 'custom-action-unhandled',
                f'{_site_phrase(config, cid, sites[cid])} does nothing: your app does not '
                f'handle this custom action, so tapping it does nothing.',
                'Handle this action ID in your app\'s code, or give the button a '
                'different action in the Flow Builder.', sid, eid))
    return out


# --- DEAD ENDS. Adapty's screen map flags "a screen with no way forward" and says it
# passes the publish check yet strands users on a device. A way forward is anything
# that leaves the screen or hands control to the app: a navigate, a Navigate Next with a
# screen after it, Close Flow, a purchase, or a custom action. Navigate Back alone is not
# one -- it only returns to the screen that led here. A custom action counts because
# Adapty's own pattern for a step that depends on the app ends the flow on one and lets
# the app close it, and what the app does with it is the custom-action question's job.
FORWARD_ACTIONS = ('navigate', 'closeFlow', 'purchase', 'custom')


def _action_types(node):
    out = []
    if isinstance(node, dict):
        if isinstance(node.get('type'), str):
            out.append(node['type'])
        for v in _runs_in(node):
            out += _action_types(v)
    elif isinstance(node, list):
        for v in node:
            out += _action_types(v)
    return out


def forward_screens(config):
    """Screens with at least one way forward, conditional branches included."""
    order = [s['id'] for s in config.get('screens') or []]
    out = set()
    for s, eid, e in elements(config):
        for _, a in actions_of(e):
            types = _action_types(a)
            if any(t in FORWARD_ACTIONS for t in types) or (
                    'navigateNext' in types and order.index(s['id']) < len(order) - 1):
                out.add(s['id'])
    return out


def _reachable(config):
    order = [s['id'] for s in config.get('screens') or []]
    if not order:
        return []
    edges, seen, queue = nav_graph(config), [order[0]], [order[0]]
    while queue:
        for nxt in sorted(edges.get(queue.pop(0), ())):
            if nxt in edges and nxt not in seen:
                seen.append(nxt)
                queue.append(nxt)
    return seen


def end_screens(config):
    """Reachable screens with nowhere further to go -- each one reports itself to the app
    as the last screen, and a branching flow can have several."""
    edges = nav_graph(config)
    return [sid for sid in _reachable(config) if not edges.get(sid)]


def check_dead_ends(config):
    # A flow that never closes itself relies on the host app to dismiss it -- the reason
    # `no-escape-in-flow` is a question -- so a dead end there is not a certain strand.
    # The gate is Close Flow, not `escape_screens()`: that also counts Navigate Back, and a
    # Back-only flow then got a blocker where a flow with no actions got a question.
    # Unreachable screens are left to `verify-config.py`, which already warns on them.
    if not any(a.get('type') == 'closeFlow' or 'closeFlow' in _action_types(a)
               for _, _, e in elements(config) for _, a in actions_of(e)):
        return []
    forward = forward_screens(config)
    return [finding(
        'blocker', 'navigation', 'dead-end-screen',
        f'Someone who reaches the "{screen_name(config, sid)}" screen cannot leave it: '
        f'nothing on it moves on, closes the flow or buys, and going back only returns to '
        f'the screen before. The builder publishes this anyway.',
        'Give one button on this screen a way forward: "Navigate" to the next screen, or '
        '"Close Flow" if this is where the flow ends.', sid)
        for sid in _reachable(config) if sid not in forward]


# --- PURCHASE OUTCOMES. What runs once the store answers a purchase or restore is
# `payload.onResult`, one action list per result. A Navigate or Close Flow in the same
# list as the purchase runs on the tap instead, before the store answers -- the way a
# paywall was chained before outcomes existed -- so people who cancel or whose payment
# fails move on too. Flow Builder shows the same warning under the actions.
STORE_OPERATIONS = ('purchase', 'restorePurchases')
LEAVING_ACTIONS = ('navigate', 'navigateNext', 'navigateBack', 'closeFlow')


def _branch_lists(action):
    payload = action.get('payload') if isinstance(action.get('payload'), dict) else {}
    bodies = [c[1] for c in payload.get('cases') or [] if isinstance(c, list) and len(c) == 2]
    bodies.append(payload.get('default'))
    for b in bodies:
        b = b.get('value') if isinstance(b, dict) and b.get('type') == 'const' else b
        b = [b] if isinstance(b, dict) else b
        if isinstance(b, list):
            yield [x for x in b if isinstance(x, dict)]


def _outcome_lists(action):
    """(result, actions) for each outcome of a native purchase or a restore."""
    payload = action.get('payload') if isinstance(action.get('payload'), dict) else {}
    on_result = payload.get('onResult')
    if (action.get('type') not in STORE_OPERATIONS or payload.get('type') == 'web'
            or not isinstance(on_result, dict)):
        return []
    return [(k, [x for x in v if isinstance(x, dict)]) for k, v in on_result.items()
            if isinstance(v, list)]


def _is_store_operation(action):
    if action.get('type') in STORE_OPERATIONS:
        return (action.get('payload') or {}).get('type') != 'web'
    return action.get('type') == 'conditional' and any(
        _is_store_operation(x) for b in _branch_lists(action) for x in b)


def _leaving(action):
    """The leaving action itself, or the first one inside a conditional's branches."""
    if action.get('type') in LEAVING_ACTIONS:
        return action
    if action.get('type') == 'conditional':
        for b in _branch_lists(action):
            for x in b:
                hit = _leaving(x)
                if hit:
                    return hit
    return None


def check_purchase_outcomes(config):
    out, seen = [], set()

    def scan(actions, s, eid, in_outcome):
        started = None
        for a in actions:
            leaving = _leaving(a) if started else None
            if leaving and (s['id'], eid, 'leave') not in seen:
                seen.add((s['id'], eid, 'leave'))
                text = (card_text(config, s, eid, default_locale(config))
                        or _element_text(config, s['id'], eid))
                button = f'"{text[:40]}"' if text else 'The button'
                what = ('restore' if started.get('type') == 'restorePurchases'
                        else 'purchase')
                if leaving.get('type') == 'closeFlow':
                    goes = 'closes the flow'
                elif leaving.get('type') == 'navigate':
                    tgt = (leaving.get('payload') or {}).get('screen')
                    goes = f'moves on to the "{screen_name(config, tgt)}" screen'
                else:
                    goes = 'moves on'
                out.append(finding(
                    'risk', 'navigation', 'leaves-before-purchase-result',
                    f'{button} on the "{screen_name(config, s["id"])}" screen {goes} as soon '
                    f'as it is tapped, before the store answers the {what}, so people who '
                    f'cancel or whose payment fails go there too.',
                    f'In the builder, open the {what} action on this button and move the '
                    f'step after it into "When '
                    f'{"restore completed" if what == "restore" else "succeeded"}". Leave '
                    f'the other results empty to keep people on this screen.',
                    s['id'], eid))
            if in_outcome and a.get('type') in STORE_OPERATIONS and _is_store_operation(a) \
                    and (s['id'], eid, 'nested') not in seen:
                seen.add((s['id'], eid, 'nested'))
                out.append(finding(
                    'risk', 'navigation', 'store-operation-in-outcome',
                    f'A purchase result on the "{screen_name(config, s["id"])}" screen starts '
                    f'another purchase or restore straight away. Flow Builder does not allow '
                    f'this, and a second store sheet opening on its own reads as a mistake.',
                    'Send that result to a screen with its own button for the second offer.',
                    s['id'], eid))
            if not started and _is_store_operation(a):
                started = a
            for _, lst in _outcome_lists(a):
                scan(lst, s, eid, True)
            if a.get('type') == 'conditional':
                for b in _branch_lists(a):
                    scan(b, s, eid, in_outcome)

    for s, eid, e in elements(config):
        for i in (e.get('interactions') or []):
            scan([a for a in (i.get('actions') or []) if isinstance(a, dict)], s, eid, False)
    return out


def purchase_routes(config):
    """Screens a native purchase's `success` leads to -- what the app must stay open for."""
    order = [s['id'] for s in config.get('screens') or []]
    out = []
    for s, eid, e in elements(config):
        for _, a in actions_of(e):
            stack = [a]
            while stack:
                x = stack.pop()
                if x.get('type') == 'conditional':
                    stack += [y for b in _branch_lists(x) for y in b]
                if x.get('type') == 'purchase':
                    for result, lst in _outcome_lists(x):
                        if result == 'success':
                            out += [t for t in _nav_targets(lst, s['id'], order)
                                    if t not in out]
    return out


# A country's main language, for `missing-top-country-language`. The same table as
# `growth-advisor`'s `reads.py` (one rule for "a top country whose language the paywall does
# not have"), plus Serbia; a country it does not list is skipped, never guessed.
COUNTRY_LANGUAGE = {
    'US': 'en', 'GB': 'en', 'IE': 'en', 'CA': 'en', 'AU': 'en', 'NZ': 'en', 'IN': 'en',
    'SG': 'en', 'ZA': 'en', 'NG': 'en', 'KE': 'en', 'PH': 'en', 'DE': 'de', 'AT': 'de',
    'CH': 'de', 'FR': 'fr', 'BE': 'fr', 'LU': 'fr', 'NL': 'nl', 'ES': 'es', 'MX': 'es',
    'AR': 'es', 'CO': 'es', 'CL': 'es', 'PE': 'es', 'VE': 'es', 'EC': 'es', 'UY': 'es',
    'PY': 'es', 'BO': 'es', 'GT': 'es', 'CR': 'es', 'PA': 'es', 'DO': 'es', 'PT': 'pt',
    'BR': 'pt', 'IT': 'it', 'PL': 'pl', 'CZ': 'cs', 'SK': 'sk', 'HU': 'hu', 'RO': 'ro',
    'BG': 'bg', 'GR': 'el', 'DK': 'da', 'NO': 'nb', 'SE': 'sv', 'FI': 'fi', 'UA': 'uk',
    'RU': 'ru', 'BY': 'ru', 'KZ': 'ru', 'TR': 'tr', 'IL': 'he', 'SA': 'ar', 'AE': 'ar',
    'EG': 'ar', 'QA': 'ar', 'KW': 'ar', 'JP': 'ja', 'KR': 'ko', 'CN': 'zh-Hans',
    'TW': 'zh-Hant', 'HK': 'zh-Hant', 'TH': 'th', 'VN': 'vi', 'ID': 'id', 'MY': 'ms',
    'RS': 'sr'}
LANGUAGE_NAMES = {
    'en': 'English', 'de': 'German', 'fr': 'French', 'nl': 'Dutch', 'es': 'Spanish',
    'pt': 'Portuguese', 'it': 'Italian', 'pl': 'Polish', 'cs': 'Czech', 'sk': 'Slovak',
    'hu': 'Hungarian', 'ro': 'Romanian', 'bg': 'Bulgarian', 'el': 'Greek', 'da': 'Danish',
    'nb': 'Norwegian', 'sv': 'Swedish', 'fi': 'Finnish', 'uk': 'Ukrainian', 'ru': 'Russian',
    'tr': 'Turkish', 'he': 'Hebrew', 'ar': 'Arabic', 'ja': 'Japanese', 'ko': 'Korean',
    'zh-Hans': 'Simplified Chinese', 'zh-Hant': 'Traditional Chinese', 'th': 'Thai',
    'vi': 'Vietnamese', 'id': 'Indonesian', 'ms': 'Malay', 'sr': 'Serbian'}
# Old or sibling codes for one language: Norwegian `no`/`nn` read as `nb`, and the codes
# Java still reports for Hebrew and Indonesian.
_LANGUAGE_ALIASES = {'no': 'nb', 'nn': 'nb', 'iw': 'he', 'in': 'id'}
TOP_COUNTRIES, TOP_COUNTRY_MIN_SHARE = 5, 0.05


def _languages_of(code):
    """The COUNTRY_LANGUAGE values a flow locale code serves. By main language, any case,
    `_` read as `-`: `pt-BR` serves Portugal too. Chinese by script: `zh-Hant`, `zh-TW`,
    `zh-HK` and `zh-MO` are Traditional, `zh-Hans`, `zh-CN` and `zh-SG` Simplified, a bare
    `zh` both."""
    parts = code.strip().lower().replace('_', '-').split('-')
    lang = _LANGUAGE_ALIASES.get(parts[0], parts[0])
    if lang != 'zh':
        return {lang}
    rest = set(parts[1:])
    if rest & {'hant', 'tw', 'hk', 'mo'}:
        return {'zh-Hant'}
    if rest & {'hans', 'cn', 'sg'}:
        return {'zh-Hans'}
    return {'zh-Hans', 'zh-Hant'}


def check_top_countries(config, chart):
    """`missing-top-country-language`: a language spoken in one of the app's top countries by
    revenue is not among this flow's languages.

    `chart` is the `analytics chart --chart revenue --group-by country` answer, or None when it
    was not read. A top country is one of the five with the most revenue, with at least 5% of
    it. A country is not a device language, so the finding says users there whose phone is set
    to that language see the default one. A risk: the app may be English-only on purpose.
    Returns (findings, the missing language codes) so the sibling check does not repeat them.
    """
    segs = (((chart or {}).get('data') or {}).get('segments') or []) \
        if isinstance(chart, dict) else []
    rows = [s for s in segs if isinstance(s, dict) and not s.get('is_total')
            and isinstance(s.get('key'), str) and isinstance(s.get('value'), (int, float))
            and s['value'] > 0]
    total = sum(s['value'] for s in rows)
    if not total:
        return [], set()
    have = set()
    for l in config.get('locales') or []:
        if isinstance(l.get('code'), str) and l['code'].strip():
            have |= _languages_of(l['code'])
    missing = []
    for s in sorted(rows, key=lambda s: -s['value'])[:TOP_COUNTRIES]:
        lang = COUNTRY_LANGUAGE.get(s['key'].upper())
        if s['value'] / total >= TOP_COUNTRY_MIN_SHARE and lang and lang not in have:
            missing.append((s.get('title') or s['key'], lang, s['value'] / total))
    if not missing:
        return [], set()
    by_lang = {}
    for country, lang, share in missing:
        by_lang.setdefault(lang, []).append((country, share))
    names = [LANGUAGE_NAMES.get(l, l) for l in by_lang]
    parts = []
    for lang, rows in by_lang.items():
        pct = round(sum(sh for _, sh in rows) * 100)
        parts.append(f'{_join_and(c for c, _ in rows)} ({pct}% of revenue) '
                     f'{"speaks" if len(rows) == 1 else "speak"} {LANGUAGE_NAMES.get(lang, lang)}')
    base = locale_names(config).get(default_locale(config)) or 'the default language'
    return [finding(
        'risk', 'localization', 'missing-top-country-language',
        f'Among your top countries by revenue, {_join_and(parts)}, and this flow has no '
        f'{_join_or(names)}. People there whose phone is set to {_join_or(names)} see it in '
        f'{base}.',
        f'Add {_join_and(names)} to this flow.')], set(by_lang)


def check_sibling_locales(config, siblings, skip=()):
    """Languages the app's other published flows offer and this one does not.

    `siblings` is {flow name: [locale codes]} for the app's OTHER published flows, or
    None when they were not fetched. The audit cannot know which markets the app
    serves; what it can see is that the rest of the app already speaks a language this
    flow does not. A risk, never a blocker: an English-only flow is a legitimate choice.
    A language in `skip` was already named by `missing-top-country-language` and is not
    said twice.
    """
    if not siblings:
        return []
    skip = set(skip)
    # Sibling flows are compared by language CODE: ids are per-flow and need not agree. And
    # case-insensitively, with `_` read as `-`: pt-BR, pt-br and pt_BR are one language, so a
    # sibling flow that spells it another way is not a language this flow lacks.
    key = lambda c: c.strip().lower().replace('_', '-')
    names = {key(l['code']): l.get('name') or l['code']
             for l in config.get('locales') or []
             if isinstance(l.get('code'), str) and l['code'].strip()}
    mine = set(names)
    have = {}
    for flow, entries in siblings.items():
        for x in entries or []:
            code = x.get('code') if isinstance(x, dict) else x
            if not isinstance(code, str) or not code.strip() or key(code) in mine \
                    or _languages_of(code) & skip:
                continue
            names.setdefault(key(code), (x.get('name') if isinstance(x, dict) else None) or code)
            have.setdefault(key(code), []).append(flow)
    if not have:
        return []
    langs = _join_and(names[c] for c in sorted(have))
    ours = _join_and(names[c] for c in sorted(mine)) or 'one language'
    where = _join_and(f'"{n}"' for n in sorted({n for ns in have.values() for n in ns})[:3])
    return [finding(
        'risk', 'localization', 'missing-sibling-locale',
        f'Your other published flows ({where}) are also in {langs}; this one is only in '
        f'{ours}.',
        f'If people who use your app in {langs} see this flow, translate it too.')]


# --- FONTS. Adapty does not send custom fonts to the device: the app bundle carries every
# face, and the flow finds each one by the names set in the Builder's font settings. A name
# that does not match draws SF Pro (iOS) or Roboto (Android) silently, while every Builder
# preview still looks right, because the preview draws the uploaded file. The naming rules
# are the docs' "Add the font files to your app's bundle" section of
# using-custom-fonts-in-flow-builder: iOS finds a face by the PostScript name stored in the
# file (name ID 6), unique across the app; Android by the file name in `res/font/` without
# the extension, lowercase letters, numbers and underscores only.
#
# Every fix points at the font itself (the Builder's font settings or `adapty fonts faces
# update`), never at a flow edit: `_meta.fonts` is a copy of the app's font record, and the next
# Builder save (or a publish through the CLI) overwrites it. A fix never asks for a publish. With
# `--fonts` (the `fonts list` answer) the checks read the app's own record, which publishing
# reads; without it, the copy, which can be older. An empty iOS name is not checked here -- the
# transform service refuses it as `font_face_missing_ios_name` and `flows config validate`
# reports it.
ANDROID_FONT_NAME_RE = re.compile(r'^[a-z0-9_]+$')
FONT_TIMEOUT = 15
FONT_MAX_BYTES = 30 * 1024 * 1024
SFNT_VERSIONS = (b'\x00\x01\x00\x00', b'OTTO', b'true')


def _font_faces(config):
    """Yield (font, face) for every face in `_meta.fonts`. An older entry has no `faces`
    and is its own single face."""
    for font in (config.get('_meta') or {}).get('fonts') or []:
        if isinstance(font, dict):
            for face in font.get('faces') or [font]:
                if isinstance(face, dict):
                    yield font, face


def app_font_entries(listing):
    """The `fonts list --json` answer (`{data: [family]}`, or the bare list) in the shape of
    `_meta.fonts`: one entry per family, its faces carrying `url`, `iosName`, `androidName`,
    `weight` and `italic`."""
    families = listing.get('data') if isinstance(listing, dict) else listing
    out = []
    for fam in families or []:
        if not isinstance(fam, dict):
            continue
        out.append({'id': fam.get('id'), 'name': fam.get('name'), 'faces': [
            {'id': f.get('id'), 'url': f.get('file_url'), 'iosName': f.get('font_alias_ios'),
             'androidName': f.get('font_alias_android'), 'weight': f.get('weight'),
             'italic': f.get('italic')}
            for f in fam.get('faces') or [] if isinstance(f, dict)]})
    return out


def _resolve_family(ref, fonts):
    """The font a `family.id` names, as publishing resolves it: its id, else the one font whose
    name matches it trimmed and in any case. None when none or several match."""
    for font in fonts:
        if font.get('id') == ref:
            return font
    key = ref.strip().casefold()
    named = [f for f in fonts if isinstance(f.get('name'), str)
             and f['name'].strip().casefold() == key]
    return named[0] if len(named) == 1 else None


def _face_label(font, face):
    """How the Builder's font settings name this face: the family, plus the face's weight
    and style when the entry lists its faces."""
    label = f'"{font.get("name") or font.get("id") or "custom font"}"'
    if face is font:
        return label
    style = ' '.join(str(x) for x in (face.get('weight'), 'italic' if face.get('italic')
                                      else None) if x)
    return f'{label} ({style})' if style else label


def _sfnt_tables(data):
    """{tag: bytes} for the first font in an sfnt file or TrueType collection, or None
    when `data` is neither (WOFF, an image, an error page)."""
    off = 0
    if data[:4] == b'ttcf':
        if len(data) < 16:
            return None
        off = struct.unpack('>I', data[12:16])[0]
    if data[off:off + 4] not in SFNT_VERSIONS or len(data) < off + 12:
        return None
    tables = {}
    for i in range(struct.unpack('>H', data[off + 4:off + 6])[0]):
        rec = data[off + 12 + 16 * i:off + 28 + 16 * i]
        if len(rec) < 16:
            return None
        tag, _, start, length = struct.unpack('>4sIII', rec)
        tables[tag.decode('latin-1')] = data[start:start + length]
    return tables


def _postscript_name(table):
    """Name ID 6 from a `name` table: the Windows (UTF-16) record first, then Unicode,
    then Mac Roman. None when the file declares none."""
    if len(table) < 6:
        return None
    _, count, storage = struct.unpack('>HHH', table[:6])
    best = None
    for i in range(count):
        rec = table[6 + 12 * i:18 + 12 * i]
        if len(rec) < 12:
            break
        platform, _, _, name_id, length, start = struct.unpack('>6H', rec)
        if name_id != 6 or platform not in (0, 1, 3):
            continue
        raw = table[storage + start:storage + start + length]
        text = raw.decode('mac_roman' if platform == 1 else 'utf-16-be', 'replace').strip()
        rank = {3: 0, 0: 1, 1: 2}[platform]
        if text and (best is None or rank < best[0]):
            best = (rank, text)
    return best[1] if best else None


def read_font(url):
    """(PostScript name or None, is variable) for the font file at `url`, or None when it
    cannot be downloaded or is not a font file. Never raises: a font that cannot be read
    degrades to a question, it never stops the audit."""
    if not isinstance(url, str) or not url.startswith(('https://', 'http://')):
        return None
    try:
        with urllib.request.urlopen(url, timeout=FONT_TIMEOUT) as r:
            data = r.read(FONT_MAX_BYTES + 1)
    except Exception:
        return None
    tables = _sfnt_tables(data) if len(data) <= FONT_MAX_BYTES else None
    if tables is None:
        return None
    return _postscript_name(tables.get('name') or b''), 'fvar' in tables


def _font_list(items, cap=4, sep=None):
    """Distinct items, capped; joined with 'and', or with `sep` when an item carries its
    own commas."""
    items = list(dict.fromkeys(items))
    shown = items[:cap]
    if len(items) > cap:
        shown.append(f'{len(items) - cap} more')
    return sep.join(shown) if sep else _join_and(shown)


FONT_SETTINGS = ('In the Flow Builder, open the font settings (Edit custom font in any font '
                 'dropdown) and click the row of each face named above, or use '
                 'adapty fonts faces update with the face\'s id')
# Without `--fonts` the names come from the copy of the font settings saved with the flow;
# publishing reads the app's own settings, and a Builder save of the flow refreshes the copy.
# Never send the user to a publish to refresh it: a publish releases every pending draft edit
# before the audit is answered. With `--fonts` the names are the app's own, and no note follows.
FONT_COPY = (' If you already changed it, save this flow in the Flow Builder and run the audit '
             'again: I read the font names saved with the flow.')


def _font_references(config):
    """Every custom `family.id` the flow's texts, spans, states and presets name, in order."""
    refs = []

    def walk(o):
        if isinstance(o, dict):
            fam = o.get('family')
            if isinstance(fam, dict) and fam.get('type', 'user') == 'user' and \
                    isinstance(fam.get('id'), str) and fam['id']:
                refs.append(fam['id'])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(config)
    return list(dict.fromkeys(refs))


def check_fonts(config, fetch=read_font, stores=None, app_fonts=None):
    """Do the custom fonts' iOS and Android names match what the app bundle can carry?

    One finding per check, listing every face it applies to: the user fixes them on one
    settings screen, and a template with four fonts would otherwise print eight rows.
    `fetch` is `read_font`; each distinct url is downloaded once, in parallel. `stores` is
    the set from `--stores`, or None when unknown: an app that does not ship on Android
    gets no `android-font-name`; unknown stores keep it. `app_fonts` is the `fonts list`
    answer: the checks then read the app's own font record for every font the flow names or
    copies, as publishing does, and no fix asks for a Builder save.
    """
    out = []
    refs = _font_references(config)
    copy_note = FONT_COPY
    if app_fonts is None:
        declared = {font.get('id') for font, _ in _font_faces(config)}
        unresolved = [r for r in refs if r not in declared]
        unresolved_text = 'whose settings the flow does not carry'
        unresolved_fix = ('Open this flow in the Flow Builder and save it, which copies the '
                          'font settings into the flow, then run the audit again.')
    else:
        copy_note = ''
        live = app_font_entries(app_fonts)
        wanted, unresolved = {}, []
        for r in refs:
            font = _resolve_family(r, live)
            if font is None:
                unresolved.append(r)
            else:
                wanted[font.get('id')] = font
        for font, _ in _font_faces(config):
            match = next((f for f in live if f.get('id') == font.get('id')), None)
            if match is not None:
                wanted.setdefault(match.get('id'), match)
        config = {'_meta': {'fonts': list(wanted.values())}}
        unresolved_text = 'that is not among this app\'s fonts'
        unresolved_fix = ('Upload the font to this app, or switch that text to a font this '
                          'app has: the flow cannot be published while a text uses a font the '
                          'app lacks.')
    if unresolved:
        out.append(finding(
            'question', 'fonts', 'font-names-unchecked',
            f'Text in this flow uses '
            f'{"a custom font" if len(unresolved) == 1 else f"{len(unresolved)} custom fonts"} '
            f'{unresolved_text}, so I could not check '
            f'{"its" if len(unresolved) == 1 else "their"} iOS and Android font names.',
            unresolved_fix))
    faces = list(_font_faces(config))
    if not faces:
        return out
    urls = list(dict.fromkeys(face.get('url') for _, face in faces
                              if isinstance(face.get('url'), str)))
    with ThreadPoolExecutor(max_workers=8) as pool:
        files = dict(zip(urls, pool.map(fetch, urls)))

    bad_android, bad_ios, variable, unread, by_ios = [], [], [], [], {}
    for font, face in faces:
        label = _face_label(font, face)
        android = face.get('androidName') or ''
        if (stores is None or 'android' in stores) and not ANDROID_FONT_NAME_RE.match(android):
            bad_android.append(f'{label} has "{android}"' if android else
                               f'{label} has none')
        ios = face.get('iosName') or ''
        if ios:
            by_ios.setdefault(ios, {}).setdefault(font.get('id'), label)
        file = files.get(face.get('url'))
        if file is None or (file[0] is None and not file[1]):
            unread.append(f'"{font.get("name") or font.get("id")}"')
            continue
        postscript, is_variable = file
        if is_variable:
            variable.append(f'"{font.get("name") or font.get("id")}"')
        # A variable file's faces are named instances, and an instance's iOS name can
        # legitimately differ from the file's own PostScript name, so a variable face
        # fires only when its iOS name is Android-shaped -- the Android name copied
        # across, which no PostScript name looks like.
        if ios and postscript and ios != postscript and (
                not is_variable or ANDROID_FONT_NAME_RE.match(ios)):
            bad_ios.append(f'{label} has "{ios}", its file says "{postscript}"')

    if bad_android:
        out.append(finding(
            'blocker', 'fonts', 'android-font-name',
            f'On Android, text in these fonts will show in Roboto instead. Android finds a '
            f'font by its file name, and these Android font names cannot be one: '
            f'{_font_list(bad_android, sep="; ")}. The Builder preview still looks right '
            f'because it draws the uploaded file.',
            f'{FONT_SETTINGS}. Set its Android font name to the font file\'s name in your '
            f'app\'s res/font/ folder, without the extension, using only lowercase '
            f'letters, numbers and underscores (for example inter_medium), and name the '
            f'file in your app the same.' + copy_note))
    if bad_ios:
        out.append(finding(
            'blocker', 'fonts', 'ios-font-name',
            f'On iPhone, text in these fonts will show in SF Pro instead. iOS finds a font '
            f'by the PostScript name stored in its file, and these iOS font names do not '
            f'match it: {_font_list(bad_ios, sep="; ")}. The Builder preview still looks '
            f'right because it draws the uploaded file.',
            f'{FONT_SETTINGS}. Set its iOS font name to the name its file says.' + copy_note))
    dupes = [(ios, labels) for ios, labels in by_ios.items() if len(labels) > 1]
    for ios, labels in dupes:
        out.append(finding(
            'risk', 'fonts', 'duplicate-ios-font-name',
            f'{_join_and(sorted(labels.values()))} share the iOS font name "{ios}". iOS '
            f'keeps one font per name, so one of them will show in the other\'s typeface.',
            f'{FONT_SETTINGS}. Give each one the PostScript name stored in its own file.'
            + copy_note))
    if variable:
        out.append(finding(
            'question', 'fonts', 'variable-font',
            f'{_font_list(variable)} {"is a variable font" if len(set(variable)) == 1 else "are variable fonts"}. '
            f'Adapty makes one face per named style in the file, and the iOS font name of '
            f'each face has to match that style in your app, which the file alone does '
            f'not settle.',
            f'Open the font file in Font Book on a Mac and compare each style\'s '
            f'PostScript name with the iOS font name of its face. {FONT_SETTINGS} to '
            f'change one.'))
    if unread:
        out.append(finding(
            'question', 'fonts', 'font-file-unread',
            f'I could not read the font file of {_font_list(unread)}, so I could not check '
            f'{"its iOS font name" if len(set(unread)) == 1 else "their iOS font names"} '
            f'against the file.',
            f'Open each font file in Font Book on a Mac and compare its PostScript name with '
            f'the iOS font name in the Flow Builder font settings (Edit custom font in any '
            f'font dropdown).'))
    return out


# --- ADAPTIVE LAYOUT AND THE APP'S SDK. An adaptive container (`layout.adaptive`, a stack that
# turns between a column and a row on a wide window) is drawn by the app's Adapty SDK, and an
# older one draws it differently or keeps the phone layout: publishing, `flows config validate`
# and the device all stay quiet, which is why the audit says it. The published flow schema owns
# these numbers, in the description of `$defs.LayoutAdaptive`; change them there first.
# `tests/test-audit-flow.py` compares them with the published description.
# Lays out as designed from these versions on.
ADAPTIVE_AS_DESIGNED = {'ios': (4, 6, 0), 'android': (4, 5, 0)}
# Below these the container keeps the base direction, the phone layout.
ADAPTIVE_TURNS = {'ios': (4, 4, 0), 'android': (4, 1, 0)}
# Android below this also keeps the phone layout for a container in a screen `fixed` layer or
# an element `absolute` layer. (The schema names a hug footer of a flat or hero screen too; the
# config does not say which screens the transform service lays out flat or hero, so a footer
# block between 4.1.0 and 4.5.0 is reported as "may lay it out differently", which is true
# either way.)
ADAPTIVE_ANDROID_LAYER = (4, 3, 0)
PLATFORM_LABELS = {'ios': 'iOS', 'android': 'Android'}


def _version_text(v):
    return '.'.join(str(x) for x in v)


def parse_sdk(value):
    """`ios=4.3.2,android=4.2.1` -> {'ios': (4, 3, 2), ...}. A suffix such as `-beta.1` is
    dropped; a missing `=`, an unknown platform or a version with no number raises
    ValueError naming the item."""
    out = {}
    for item in value.split(','):
        if not item.strip():
            continue
        plat, sep, ver = item.partition('=')
        plat, ver = plat.strip().lower(), ver.strip()
        m = re.match(r'(\d+)(?:\.(\d+))?(?:\.(\d+))?', ver)
        if not sep or plat not in PLATFORM_LABELS or not m:
            raise ValueError(f'--sdk: "{item.strip()}" is not platform=version, where '
                             f'platform is ios or android (ios=4.6.0)')
        out[plat] = tuple(int(x or 0) for x in m.groups())
    return out


def adaptive_containers(config):
    """[(screen id, element id, in_layer)] for every element with `layout.adaptive` in its base
    props (a state's copy is ignored on publish), on a screen or in a component the screen
    places (a hierarchy node `{"id": <component id>, "type": "global"}`). `in_layer` is True when
    the element or an ancestor is positioned `fixed` or `absolute`: a screen fixed layer or an
    element absolute layer."""
    comps = config.get('components') or {}
    out = []

    def walk(sid, node, m, layered, path):
        if not isinstance(node, dict):
            return
        nid = node.get('id')
        if node.get('type') == 'global' and nid in comps and nid not in path:
            c = comps.get(nid) or {}
            for ch in ((c.get('hierarchy') or {}).get('children') or []):
                walk(sid, ch, c.get('map') or {}, layered, path | {nid})
            return
        props = (m.get(nid) or {}).get('props') or {}
        pos = props.get('position')
        layered = layered or (isinstance(pos, dict) and pos.get('type') in ('fixed', 'absolute'))
        lay = props.get('layout')   # a string on some element types
        if isinstance(lay, dict) and isinstance(lay.get('adaptive'), dict):
            out.append((sid, nid, layered))
        for ch in node.get('children') or []:
            walk(sid, ch, m, layered, path)

    for s in config.get('screens') or []:
        el = s.get('elements') or {}
        walk(s.get('id'), el.get('hierarchy') or {}, el.get('map') or {}, False, frozenset())
    return out


def _adaptive_where(config, sites):
    sids = list(dict.fromkeys(sid for sid, _, _ in sites))
    names = [f'"{screen_name(config, sid)}"' for sid in sids[:3]]
    more = len(sids) - len(names)
    where = _join_and(names + ([f'{more} more'] if more else []))
    return sids, f'on {"screen" if len(sids) == 1 else "screens"} {where}'


def check_adaptive_sdk(config, sdk=None, stores=None):
    """A `risk` per platform whose stated SDK (`--sdk`) lays the flow's adaptive containers out
    other than designed: below `ADAPTIVE_TURNS` (or `ADAPTIVE_ANDROID_LAYER` in a layer) it keeps
    the phone layout, below `ADAPTIVE_AS_DESIGNED` it may lay them out differently. Never a
    blocker: either way the screen works. With no version stated there is no finding;
    `render()` adds a check-it-yourself line instead."""
    sites = adaptive_containers(config)
    out = []
    for plat, have in sorted((sdk or {}).items()):
        if not sites or (stores is not None and plat not in stores):
            continue
        phone = [x for x in sites if have < ADAPTIVE_TURNS[plat]
                 or (plat == 'android' and x[2] and have < ADAPTIVE_ANDROID_LAYER)]
        differ = [x for x in sites if x not in phone and have < ADAPTIVE_AS_DESIGNED[plat]]
        if not phone and not differ:
            continue
        hit = phone + differ
        sids, where = _adaptive_where(config, hit)
        k = len(hit)
        blocks = f'{k} block{"s" if k != 1 else ""}'
        it = 'it' if k == 1 else 'them'
        if not differ:
            does = f'which shows {it} as on a phone'
        elif not phone:
            does = (f'which turns {it} but may lay {it} out differently from the Flow Builder '
                    f'preview')
        else:
            does = (f'which shows {len(phone)} of them as on a phone and may lay out the '
                    f'other{"s" if len(differ) != 1 else ""} differently from the Flow Builder '
                    f'preview')
        layer = (' On Android, a block in a pinned or attached layer needs '
                 f'{_version_text(ADAPTIVE_ANDROID_LAYER)} to turn at all.'
                 if plat == 'android' and any(x[2] for x in phone)
                 and have >= ADAPTIVE_TURNS[plat] else '')
        label = PLATFORM_LABELS[plat]
        need = ADAPTIVE_AS_DESIGNED[plat]
        out.append(_tag(finding(
            'risk', 'layout', 'adaptive-needs-newer-sdk',
            f'{blocks} {where} turn{"s" if k == 1 else ""} between a column and a row on wide '
            f'screens (an iPad, a tablet, a turned phone), but your {label} app uses Adapty SDK '
            f'{_version_text(have)}, {does}.{layer}',
            f'Update the Adapty SDK in your {label} app to {_version_text(need)} or later, then '
            f'check the wide layout on a tablet. Until people install that build, the screen '
            f'still works.',
            screen=sids[0] if len(sids) == 1 else None),
            platform=plat, need=need, phone=len(phone), differ=len(differ)))
    return out


def adaptive_sdk_reminder(config, sdk=None, stores=None):
    """The check-it-yourself line for adaptive containers on a platform whose SDK version
    was not stated, or None."""
    sites = adaptive_containers(config)
    plats = [p for p in ('ios', 'android')
             if p not in (sdk or {}) and (stores is None or p in stores)]
    if not sites or not plats:
        return None
    _, where = _adaptive_where(config, sites)
    designed = _join_and(f'{PLATFORM_LABELS[p]} {_version_text(ADAPTIVE_AS_DESIGNED[p])}'
                         for p in plats)
    older = _join_and(f'{PLATFORM_LABELS[p]} below {_version_text(ADAPTIVE_TURNS[p])}'
                      for p in plats)
    layer = (f' (Android below {_version_text(ADAPTIVE_ANDROID_LAYER)} for a block in a pinned '
             f'or attached layer)' if 'android' in plats and any(x[2] for x in sites) else '')
    return (f'Your app\'s Adapty SDK lays out the blocks {where} that turn between a column and '
            f'a row on wide screens: as designed from {designed} on. Older versions may lay '
            f'them out differently, and {older}{layer} show the phone layout, which still '
            f'works. The version is in your app\'s dependencies; on Flutter, React Native, '
            f'Unity and the other cross-platform SDKs it is the iOS and Android SDK that '
            f'release uses.')


# --- WHAT AN OLDER SDK DRAWS DIFFERENTLY. Besides adaptive containers (above), each kind below
# is drawn from one Adapty SDK version on, and an older app shows something else with nothing
# warning. A builder feature an older SDK draws differently adds its row here, with the floor
# flow-generator's reference gives it. Kind -> (what it is, floor per platform, what an older
# app shows).
SDK_FLOORS = {
    'image-fade': ('the faded image', {'ios': (4, 4, 0), 'android': (4, 4, 0)},
                   'shows it whole, without the fade'),
    'video-fade': ('the faded video', {'ios': (4, 4, 0), 'android': (4, 4, 0)},
                   'shows it whole, without the fade'),
    'gradient-text': ('the gradient text', {'ios': (4, 4, 0), 'android': (4, 4, 0)},
                      'shows it in its first colour only'),
    'custom-element': ('the view your app draws', {'ios': (4, 4, 0), 'android': (4, 4, 0)},
                       'shows its fallback instead'),
}
FADE_EDGES = ('top', 'bottom', 'left', 'right')


def _drawn_fade(props):
    """True for a `fade` publishing draws: an edge and a length from 1 to 100 (a malformed one
    is skipped on publish, and verify-config.py reports it)."""
    f = props.get('fade')
    n = f.get('length') if isinstance(f, dict) else None
    return (isinstance(f, dict) and f.get('edge') in FADE_EDGES and not isinstance(n, bool)
            and isinstance(n, (int, float)) and 1 <= n <= 100)


def sdk_floor_sites(config):
    """{kind: [screen id, ...]} for each `SDK_FLOORS` kind on a screen or in a component the
    screen places, from base props (a state's copy is ignored on publish). Gradient text under
    an `sdk.version` visibility (its own or an ancestor's) is left out: the flow already gives
    an older SDK its own copy."""
    comps = config.get('components') or {}
    out = {k: [] for k in SDK_FLOORS}

    def walk(sid, node, m, by_version, path):
        if not isinstance(node, dict):
            return
        nid = node.get('id')
        if node.get('type') == 'global' and nid in comps and nid not in path:
            c = comps.get(nid) or {}
            for ch in ((c.get('hierarchy') or {}).get('children') or []):
                walk(sid, ch, c.get('map') or {}, by_version, path | {nid})
            return
        el = m.get(nid) or {}
        props = el.get('props') or {}
        by_version = by_version or '"sdk.version"' in json.dumps(props.get('visibility'))
        kind = el.get('type')
        color = props.get('color')
        if kind in ('image', 'video') and _drawn_fade(props):
            out[f'{kind}-fade'].append(sid)
        elif (kind == 'text' and isinstance(color, dict) and color.get('type') == 'gradient'
              and not by_version):
            out['gradient-text'].append(sid)
        elif kind == 'custom-element':
            out['custom-element'].append(sid)
        for ch in node.get('children') or []:
            walk(sid, ch, m, by_version, path)

    for s in config.get('screens') or []:
        el = s.get('elements') or {}
        walk(s.get('id'), el.get('hierarchy') or {}, el.get('map') or {}, False, frozenset())
    return {k: list(dict.fromkeys(v)) for k, v in out.items() if v}


def _floor_parts(config, kinds):
    """'the faded image on screen "Paywall" shows it whole, without the fade' per kind."""
    parts = []
    for kind, sids in kinds:
        what, _, shows = SDK_FLOORS[kind]
        names = [f'"{screen_name(config, sid)}"' for sid in sids[:3]]
        more = len(sids) - len(names)
        where = _join_and(names + ([f'{more} more'] if more else []))
        parts.append(f'{what} on {"screen" if len(sids) == 1 else "screens"} {where} '
                     f'{shows}')
    return parts


def check_sdk_floors(config, sdk=None, stores=None):
    """A `risk` per platform whose stated SDK (`--sdk`) is below the floor of something the
    flow draws (`SDK_FLOORS`). Never a blocker: the screen works, only that part looks
    different until the app updates. With no version stated there is no finding;
    `sdk_floors_reminder()` adds a check-it-yourself line instead."""
    sites = sdk_floor_sites(config)
    out = []
    for plat, have in sorted((sdk or {}).items()):
        if not sites or (stores is not None and plat not in stores):
            continue
        below = [(k, v) for k, v in sites.items() if have < SDK_FLOORS[k][1][plat]]
        if not below:
            continue
        need = max(SDK_FLOORS[k][1][plat] for k, _ in below)
        label = PLATFORM_LABELS[plat]
        sids = list(dict.fromkeys(s for _, v in below for s in v))
        out.append(_tag(finding(
            'risk', 'layout', 'drawn-by-newer-sdk',
            f'Your {label} app uses Adapty SDK {_version_text(have)}, which draws part of this '
            f'flow differently: ' + '; '.join(_floor_parts(config, below)) + '.',
            f'Update the Adapty SDK in your {label} app to {_version_text(need)} or later. Until '
            f'people install that build, the screen still works.',
            screen=sids[0] if len(sids) == 1 else None),
            platform=plat, need=need, kinds=[k for k, _ in below]))
    return out


def sdk_floors_reminder(config, sdk=None, stores=None):
    """The check-it-yourself line for `SDK_FLOORS` kinds on a platform whose SDK version was
    not stated, or None."""
    sites = sdk_floor_sites(config)
    plats = [p for p in ('ios', 'android')
             if p not in (sdk or {}) and (stores is None or p in stores)]
    if not sites or not plats:
        return None
    need = _join_and(f'{PLATFORM_LABELS[p]} '
                     f'{_version_text(max(SDK_FLOORS[k][1][p] for k in sites))}' for p in plats)
    return (f'Your app\'s Adapty SDK draws part of this flow only from {need} on. On an older '
            f'version, ' + '; '.join(_floor_parts(config, sites.items())) + '. The version is '
            f'in your app\'s dependencies; on Flutter, React Native, Unity and the other '
            f'cross-platform SDKs it is the iOS and Android SDK that release uses.')


# --- STORE RULES. Every store check -- the mechanisms App Store 3.1.1 and 3.1.2 require and
# the advisory store-review shapes -- belongs to the `paywall-compliance` skill, whose
# `store-check.py` this script runs from the sibling skill directory. Both skills ship in one
# plugin; a copy of this skill alone gets a `store-check-missing` question instead, so the
# verdict never reads a clean "Ready to publish" without the store rules having run.
STORE_CHECK = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), 'paywall-compliance', 'references', 'store-check.py')
# Where each store finding sits in this report's run order, by check name: the required
# mechanisms after the triggers, the onboarding shapes after the purchase outcomes, and every
# other store check (the paywall shapes) after the price checks.
STORE_MECHANISMS = frozenset({'no-escape-in-flow', 'no-restore', 'no-terms-link',
                              'no-privacy-link', 'legal-link-placeholder-host',
                              'no-escape-from-paywall'})
STORE_ONBOARDING = frozenset({'primer-skip', 'primer-grant-wording', 'permission-incentive',
                              'att-fake-alert', 'rating-in-onboarding', 'signup-wall',
                              'exit-offer-on-dismiss', 'purchase-looks-like-continue'})


def run_store_check(config_path, catalog_path=None, stores=None, custom_actions=None):
    """The `paywall-compliance` findings for this flow, or one question saying why there are
    none. Same inputs as this script, so a re-run with `--stores` or `--custom-actions`
    re-runs the store rules with the answer too."""
    if not os.path.isfile(STORE_CHECK):
        return [finding(
            'question', 'compliance', 'store-check-missing',
            'I could not check the store rules (Restore, the Terms and Privacy links, a way '
            'out of the paywall, and what has drawn rejections): the paywall-compliance skill '
            'is not installed beside this one.',
            'Install the whole Adapty skills plugin, then run the audit again.')]
    argv = [sys.executable, STORE_CHECK, config_path, '--json']
    for flag, value in (('--catalog', catalog_path), ('--stores', stores),
                        ('--custom-actions', custom_actions)):
        if isinstance(value, str):
            argv += [flag, value]
    r = subprocess.run(argv, capture_output=True, text=True)
    try:
        if r.returncode not in (0, 1):
            raise ValueError(r.stderr.strip() or f'exit {r.returncode}')
        return json.loads(r.stdout)['findings']
    except (ValueError, KeyError, TypeError) as exc:
        return [finding(
            'question', 'compliance', 'store-check-missing',
            f'I could not check the store rules: the store check stopped with "{exc}".',
            'Run the audit again; if it stops the same way, check the store rules with the '
            'paywall-compliance skill on its own.')]


def audit(config, catalog=None, stores=None, answers=None, offers=None, store=None,
          app_fonts=None, disclosed=None):
    store = store or []
    mechanisms = [f for f in store if f['check'] in STORE_MECHANISMS]
    onboarding = [f for f in store if f['check'] in STORE_ONBOARDING]
    paywall = [f for f in store if f not in mechanisms and f not in onboarding]
    findings = []
    findings += check_triggers(config)
    findings += mechanisms
    findings += check_products_catalog(config, catalog, stores)
    findings += check_offers(config, catalog, offers)
    findings += check_period_claim(config, catalog)
    findings += check_price_integrity(config, catalog)
    findings += paywall
    findings += check_localization(config)
    findings += check_branch_locales(config)
    findings += check_placeholders(config)
    findings += check_fake_carousel(config)
    findings += check_variables(config)
    findings += check_navigation(config)
    findings += check_custom_actions(config, answers)
    findings += check_answer_collection(config, disclosed)
    findings += check_dead_ends(config)
    findings += check_purchase_outcomes(config)
    findings += onboarding
    findings += check_fonts(config, stores=stores, app_fonts=app_fonts)
    return findings


# The download size of the live version is the server's verdict, read by `flow-generator`'s
# `weigh-config.py` (`measure`), loaded from the sibling skill directory like `store-check.py`.
WEIGH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), 'flow-generator', 'references', 'weigh-config.py')


def check_download(versions, status=None):
    """Is the published flow heavy to download? `versions` is the `flows versions list`
    answer, or None when it was not read. Returns `(findings, note)`: `note` is a line for
    "Check these yourself" when the size users get is not known here."""
    panel = 'the Flow Builder\'s Issues panel says when the published flow is heavy to download.'
    rows = versions.get('data') if isinstance(versions, dict) else versions
    if not isinstance(rows, list):
        return [], f'Its download size: I could not read the version history; {panel}'
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location('weigh_config', WEIGH)
        mod = importlib.util.module_from_spec(spec)
        keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            spec.loader.exec_module(mod)
        finally:
            sys.dont_write_bytecode = keep
        m = mod.measure(versions)
    except (OSError, ImportError, AttributeError):
        return [], (f'Its download size: the flow-generator skill is not installed beside this '
                    f'one, so I could not read it; {panel}')
    if m is None:
        return [], ('Its download size: the server measures it when the flow is published; '
                    'after the publish, ' + panel)
    note = ('The download size of your unpublished changes: the server measures it when you '
            'publish them, and the Flow Builder\'s Issues panel then says if the flow is heavy.'
            if status == 'dirty' else None)
    if not m['heavy']:
        return [], note
    draft = ' Your unpublished changes are measured when you publish them.' if status == 'dirty' else ''
    return [finding('risk', 'size', 'heavy-download',
                    m['say'].replace('People download', 'The published version downloads', 1) + draft,
                    m['fix'])], None


def check_meta(meta):
    """Findings about the flow's dashboard metadata rather than its config -- the
    NAME and STATUS live in `flows list` output, not in the config, so neither can be
    reached from inside `audit()`. Wired into `main()` after `audit()` runs.
    """
    out = []
    name = (meta or {}).get('name') or ''
    if name.strip().lower() in ('untitled', 'untitled flow', 'new flow', ''):
        if name:
            out.append(finding(
                'question', 'placeholders', 'flow-untitled',
                f'The flow is still called "{name}".',
                'Give it a real name in the dashboard so your team can find it.'))
    status = (meta or {}).get('status') or ''
    if status == 'publication_failed':
        out.append(finding(
            'question', 'placeholders', 'publication-failed',
            'The last attempt to publish this flow failed (the dashboard shows it as '
            'Failed). Nothing in this audit explains why, so I will not guess.',
            'Open the flow in the Flow Builder: it shows why the publish failed.'))
    return out

# Store-review checks are partitioned out of the severity groups and printed under
# their own heading. They are advisory: they never count toward the verdict, never
# reach `VERDICT_CONDITIONAL`, and never route to GROUP_ANSWER (whose heading reads
# "they change the verdict" — by construction these do not).
STORE_REVIEW_CHECKS = frozenset({
    'trial-toggle', 'billed-amount-not-shown', 'derived-price-louder',
    'no-period-disclosed', 'trial-terms-incomplete', 'external-purchase-link',
    # The report-only merge of the two `check_disclosure` halves (see
    # `_merge_disclosure`). It must be listed here or `render()`'s partition would
    # route it into RISKS instead of the advisory section.
    'trial-terms-incomplete-merged',
    # Onboarding shapes; evidence in `store-review.md`, "Onboarding".
    'primer-skip', 'primer-grant-wording', 'permission-incentive', 'att-fake-alert',
    'rating-in-onboarding', 'signup-wall', 'exit-offer-on-dismiss',
    'purchase-looks-like-continue',
})

# Verbatim. Both directions are stated on purpose: a clean section is not a pass, and a
# finding is not a rejection. An earlier draft of this feature gave the verdict line a
# store dimension ("1 would fail App Store review"); that is exactly the certificate
# this section must not issue, and it was dropped.
STORE_REVIEW_HEADING = "Store review (advisory, doesn't block publishing)"

# A short, human label per check -- a few words, no colon-clauses -- for the verdict
# line ONLY. The full message stays in the finding row below it; the verdict line is
# the one thing a client is guaranteed to read, so it names the FAMILY of defect, not
# a slice of prose. Derived from the check name, never from the message text.
CHECK_LABELS = {
    'dead-affordance': 'dead affordance row',
    # `dead-affordance-merged` sets its own `_label` at creation time (from whichever
    # of `MERGE_ORDER`'s checks it absorbed), so `_verdict_labels`'s
    # `f.get('_label') or CHECK_LABELS.get(...)` fallback never reaches this entry
    # today -- it exists so a future change that ever constructs one WITHOUT `_label`
    # set still prints a real label instead of the raw check name.
    'dead-affordance-merged': 'dead affordance row',
    'action-nothing': 'unwired action',
    'openurl-no-url': 'broken link action',
    'interaction-no-actions': 'empty interaction',
    'no-restore': 'no restore action',
    'no-terms-link': 'no legal links',
    'no-privacy-link': 'no legal links',
    'legal-link-placeholder-host': 'placeholder legal links',
    'no-escape-in-flow': 'no way off the flow',
    'no-escape-from-paywall': 'no way off the paywall',
    'catalog-not-fetched': 'catalog not fetched',
    'product-not-in-catalog': 'product not in catalog',
    'offer-not-on-product': 'offer not on its product',
    'offers-not-fetched': 'offers not fetched',
    'product-no-access-level': 'product missing access level',
    'product-store-gap': 'missing store binding',
    'play-base-plan-missing': 'missing Play base plan',
    'period-claim-mismatch': 'wrong billing period',
    'foreign-price-variable': 'wrong price shown',
    'hardcoded-price': 'hardcoded price',
    'empty-translation': 'empty translation',
    'locale-entirely-empty': 'locale entirely empty',
    'untranslated': 'untranslated text',
    'placeholder-copy': 'placeholder copy',
    'variable-no-consumer': 'unused variable',
    'flow-untitled': 'flow untitled',
    'publication-failed': 'flow failed to publish',
    'custom-action-unhandled': "action your app doesn't handle",
    'answer-collection-undisclosed': 'answers collected but not disclosed',
    'dead-end-screen': 'screen with no way forward',
    'leaves-before-purchase-result': 'moves on before the purchase result',
    'store-operation-in-outcome': 'second purchase started by a result',
    'android-font-name': 'wrong Android font names',
    'ios-font-name': 'wrong iOS font names',
    'adaptive-needs-newer-sdk': 'layout that needs a newer SDK',
    'drawn-by-newer-sdk': 'drawn differently by an older SDK',
    'heavy-download': 'heavy to download',
}


# --- Report-only collapse of `dead-affordance` with the compliance blockers it
# already explains, AND of several SIBLING `dead-affordance` findings with each
# other. This lives entirely in the renderer -- `check_triggers` and
# `check_compliance` keep firing independently, which is what lets a flow that is
# missing a restore action but has NO dead-affordance row of its own still report its
# own separate `no-restore` blocker. Only `--report` output collapses; `--json` and
# `audit()` keep printing every finding the checks actually produced, which is what
# calibration (`tests/test-audit-flow.py`'s `of()` helper) reads.
AFFORDANCE_TO_CHECK = {'restore': 'no-restore', 'terms': 'no-terms-link',
                       'eula': 'no-terms-link', 'privacy': 'no-privacy-link'}
MERGE_ORDER = ('no-restore', 'no-terms-link', 'no-privacy-link')
# What the dead text looks like it is, and the rule that requires it -- one entry per
# compliance check a dead row can stand in for. Keyed the same as `LEGAL_NAME` and
# `ACTION_PHRASE`.
BULLET_INFO = {
    'no-restore': ('a Restore button', 'App Store 3.1.1'),
    'no-terms-link': ('a link to your Terms of Use', 'App Store 3.1.2'),
    'no-privacy-link': ('a link to your Privacy Policy', 'App Store 3.1.2'),
}
LEGAL_NAME = {'no-terms-link': 'Terms of Use', 'no-privacy-link': 'Privacy Policy'}
# What to give ONE element, in the builder's own action names.
WORD_NUM = {1: 'one', 2: 'two', 3: 'three'}
ACTION_PHRASE = {
    'no-restore': 'a "Restore purchases" action',
    'no-terms-link': 'an "Open URL" action that opens your Terms of Use page',
    'no-privacy-link': 'an "Open URL" action that opens your Privacy Policy page',
}

# The second report-only collapse: the two `check_disclosure` halves, when both fire
# on the SAME screen. Ordered absorber-last, mirroring `MERGE_ORDER`'s convention of
# naming the checks that get consumed; `_collapse_for_report` requires every name
# here to be present on one screen before it merges anything.
DISCLOSURE_MERGE = ('no-period-disclosed', 'trial-terms-incomplete')


def _merge_disclosure(screen):
    """One row for a screen that discloses neither the billing period nor what
    happens after the trial. See `_collapse_for_report`'s second pass for why
    `trial-terms-incomplete` is the absorber.
    """
    return finding(
        'risk', 'compliance', 'trial-terms-incomplete-merged',
        'This screen offers a free trial but says neither how often it bills nor what '
        'happens when the trial ends.',
        'Say both next to the offer, in one line: "Free for 7 days, then $79.99/year". '
        '(App Store 3.1.2, Google Play)',
        screen)


def _element_text(config, sid, eid):
    """The literal text of one element, read from the CONFIG -- never parsed back out
    of a finding's message. The report used to recover it (and the affordance words)
    by regex over `check_triggers`' own wording, which made every rewording of that
    message a silent break in the merge; reading the element costs one lookup and
    frees the message to say whatever reads best.
    """
    for s in config.get('screens') or []:
        if s.get('id') != sid:
            continue
        e = ((s.get('elements') or {}).get('map') or {}).get(eid) or {}
        return flat_text((e.get('props') or {}).get('content'), default_locale(config))
    return ''


def _join_and(items):
    """'a' / 'a and b' / 'a, b and c' -- no Oxford comma, matching `render`'s own
    number joins."""
    items = list(items)
    if not items:
        return ''
    if len(items) == 1:
        return items[0]
    return ', '.join(items[:-1]) + f' and {items[-1]}'


def _merge_dead_affordance_group(screen, parent, parsed, matched, config):
    """One finding covering every `dead-affordance` finding in `parsed` -- a list of
    `(raw_finding, named_words)` pairs that all share one screen and one parent
    element (or, when `parent` is None, a single pair that has no parent at all) --
    plus the compliance blockers named in `matched` (a subsequence of `MERGE_ORDER`).

    `len(parsed) == 1` is one element whose OWN text names several things ("Restore
    purchase · Terms · Privacy"): the fix is to split it, or to wire it when it names
    only one. `len(parsed) > 1` is several SIBLING elements under one parent, each
    naming one thing (`comparison-paywall.json`'s Restore/Terms/Privacy row): the fix
    is to wire each of them. The two read and fix differently, so the branch is on
    `len(parsed)`, not on `len(matched)` alone.
    """
    legal = [c for c in matched if c in LEGAL_NAME]
    what = _join_and(BULLET_INFO[c][0] for c in matched)
    rules = list(dict.fromkeys(BULLET_INFO[c][1].split()[-1] for c in matched))
    cites = 'App Store ' + _join_and(rules)
    trailer = (' The flow has no "Open URL" action anywhere, so these links do not '
               'exist yet.' if legal else '')

    if len(parsed) == 1:
        dead, _named = parsed[0]
        raw_text = _element_text(config, dead['screen'], dead['element'])
        message = (f'"{raw_text}" looks like {what}, but nothing happens when it is '
                   f'tapped: it has no On Tap action. Apple requires '
                   f'{"these" if len(matched) > 1 else "it"} on a subscription '
                   f'screen ({cites}).{trailer}')
        if len(matched) == 1:
            fix = f'Give it {ACTION_PHRASE[matched[0]]}.'
        else:
            parts = []
            if 'no-restore' in matched:
                parts.append('one with a "Restore purchases" action')
            if legal:
                names = _join_and(LEGAL_NAME[c] for c in legal)
                if len(legal) == 1:
                    parts.append(f'one with an "Open URL" action that opens your '
                                 f'{names} page')
                else:
                    parts.append(f'{WORD_NUM.get(len(legal), len(legal))} with "Open '
                                 f'URL" actions that open your {names} pages')
            fix = (f'Split it into {WORD_NUM.get(len(matched), len(matched))} '
                   f'tappable elements: ' + _join_and(parts) + '.')
        element = dead['element']
    else:
        texts = {d['element']: _element_text(config, d['screen'], d['element'])
                 for d, _words in parsed}
        elem_list = _join_and(f'"{texts[d["element"]]}"' for d, _words in parsed)
        message = (f'{elem_list} look like {what}, but nothing happens when any of '
                   f'them is tapped: none has an On Tap action. Apple requires these on '
                   f'a subscription screen ({cites}).{trailer}')
        clauses, covered = [], set()
        for c in matched:
            owners = [d['element'] for d, words in parsed
                      if any(w in words for w, cc in AFFORDANCE_TO_CHECK.items()
                             if cc == c)]
            covered.update(owners)
            if owners:
                clauses.append(f'{_join_and(chr(34) + texts[o] + chr(34) for o in owners)} '
                               f'{ACTION_PHRASE[c]}')
        fix = ('Give ' + _join_and(clauses) + '.') if clauses else (
            'Give each of them a real action.')
        # A sibling whose word maps to no firing compliance check (a "Skip" label in
        # the same row) is still named, so nothing in the group is silently dropped.
        rest = [texts[d['element']] for d, _w in parsed if d['element'] not in covered]
        if rest:
            fix += (f' {_join_and(chr(34) + t + chr(34) for t in rest)} in the same '
                    f'row {"has" if len(rest) == 1 else "have"} no action either.')
        element = parent

    merged = finding('blocker', 'triggers', 'dead-affordance-merged', message, fix,
                      screen, element)
    merged['_label'] = CHECK_LABELS[next(c for c in MERGE_ORDER if c in matched)]
    # Report-only, like `_label`: which legal pages the fix needs an address for, so
    # the next-step offer can ask for them without parsing this finding's text.
    merged['_needs'] = [LEGAL_NAME[c] for c in legal]
    return merged


def _collapse_for_report(findings, config):
    """Merge each `dead-affordance` blocker with the flow-wide compliance blockers it
    names and that are already firing, AND merge several SIBLING `dead-affordance`
    findings that share a parent element with each other first (DEFECT 1). Returns
    a new list; never mutates `findings`, and never touches a compliance finding
    that no dead row actually overlaps with.

    Sibling grouping is STRUCTURAL, not text-parsed: it walks the same
    `elements.hierarchy` tree `check_triggers`' own ancestor check uses (via
    `_parent_map`, over `config` -- the one piece of context `findings` alone does
    not carry) and groups STRICTLY by `(screen, parent element)`. Two dead rows on
    the same screen under DIFFERENT parents never merge -- a user sees those as
    separate rows -- and a dead-affordance finding whose element has no parent at
    all (the screen's own root) groups alone, since it cannot share a parent with
    anything. The per-finding affordance words are recomputed from the element's own
    text in the config (`_element_text`), never parsed out of a message, so the
    wording of `check_triggers`' finding is free to change.
    """
    compliance_pos = {}
    for i, f in enumerate(findings):
        if (f['severity'] == 'blocker' and f['screen'] is None
                and f['check'] in BULLET_INFO and f['check'] not in compliance_pos):
            compliance_pos[f['check']] = i

    screens_by_id = {s['id']: s for s in config.get('screens') or []}
    parent_maps = {}

    def parent_of(sid, eid):
        if sid not in parent_maps:
            scr = screens_by_id.get(sid) or {}
            hier = (scr.get('elements') or {}).get('hierarchy')
            parent_maps[sid] = _parent_map(hier)
        return parent_maps[sid].get(eid)

    groups = {}
    order = []
    for i, f in enumerate(findings):
        if f['severity'] != 'blocker' or f['check'] != 'dead-affordance':
            continue
        named = set(_affordance_labels(_element_text(config, f['screen'], f['element'])))
        if not named:
            continue
        parent = parent_of(f['screen'], f['element'])
        key = ((f['screen'], parent) if parent is not None
               else (f['screen'], f['element'], '_solo'))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append((i, f, named))

    consumed = set()
    replacements = {}
    for key in order:
        members = groups[key]
        named_union = set().union(*(named for _, _, named in members))
        matched = [c for c in MERGE_ORDER
                   if c in compliance_pos
                   and any(w in named_union for w, cc in AFFORDANCE_TO_CHECK.items()
                           if cc == c)]
        if not matched:
            continue
        for c in matched:
            consumed.add(compliance_pos[c])
        screen = key[0]
        parent = key[1] if len(key) == 2 else None
        parsed = [(f, named) for _, f, named in members]
        replacements[members[0][0]] = _merge_dead_affordance_group(
            screen, parent, parsed, matched, config)
        for idx, _f, _named in members[1:]:
            consumed.add(idx)

    # --- Second collapse, same mechanism, different pair: the two `check_disclosure`
    # halves on ONE screen. `trial-terms-incomplete` absorbs `no-period-disclosed`,
    # never the reverse, because its claim is the superset -- its own message already
    # says "no price, NO BILLING PERIOD, nothing about renewal", and its fix ("Free
    # for 7 days, then $79.99/year") states the billing period the other finding asks
    # for. Two rows for one defect, anchored to the same screen, with the second
    # restating and satisfying the first, is a report arguing with itself.
    #
    # Report-only, exactly like the dead-affordance collapse above: both checks keep
    # firing independently, so `--json` and `audit()` still carry both (which is what
    # `tests/test-store-review.py` calibrates against, and what keeps a screen that
    # fires only ONE of them reporting its own row unchanged).
    by_screen = {}
    for i, f in enumerate(findings):
        if i in consumed or f['check'] not in DISCLOSURE_MERGE:
            continue
        by_screen.setdefault(f['screen'], {}).setdefault(f['check'], i)
    for sid, pos in by_screen.items():
        if len(pos) < len(DISCLOSURE_MERGE):
            continue
        first = min(pos.values())
        for i in pos.values():
            if i != first:
                consumed.add(i)
        replacements[first] = _merge_disclosure(sid)

    # --- Third collapse: `no-terms-link` and `no-privacy-link` as BLOCKERS (the flow
    # has no "Open URL" action at all) are one gap with one fix. Two rows that differ
    # by one noun make the user read the same finding twice. Report-only, like the
    # others; the question form (links exist, none looks right) stays separate,
    # because each of those names different urls.
    legal_pos = {f['check']: i for i, f in enumerate(findings)
                 if i not in consumed and f['severity'] == 'blocker'
                 and f['check'] in LEGAL_NAME and f['check'] not in
                 {findings[j]['check'] for j in consumed}}
    if len(legal_pos) == 2:
        first = min(legal_pos.values())
        consumed.update(i for i in legal_pos.values() if i != first)
        merged = finding(
            'blocker', 'compliance', 'no-legal-links-merged',
            'There are no links to your Terms of Use or Privacy Policy: the flow has no '
            '"Open URL" action at all.',
            'Add two links with "Open URL" actions that open those pages. '
            '(App Store 3.1.2)')
        merged['_needs'] = ['Terms of Use', 'Privacy Policy']
        replacements[first] = merged

    # --- Fourth collapse: the same gap for several products or amounts. A missing
    # Google Play ID on two products is one answer ("do you ship on Android?") and one
    # place to fix it; four typed-in prices on one screen are one habit. Grouped on the
    # report-only fields the checks attach (`_tag`), never on message text.
    groups = {}
    for i, f in enumerate(findings):
        if i in consumed or i in replacements:
            continue
        if f['check'] == 'product-store-gap' and f.get('_store'):
            groups.setdefault(('gap', f['severity'], f['_store']), []).append(i)
        elif f['check'] == 'hardcoded-price' and f.get('_amount'):
            groups.setdefault(('price', f['screen']), []).append(i)
    for key, idx in groups.items():
        if len(idx) < 2:
            continue
        fs = [findings[i] for i in idx]
        first = idx[0]
        consumed.update(idx[1:])
        if key[0] == 'gap':
            store, platform = fs[0]['_store'], fs[0]['_platform']
            titles = _join_and(f'"{f["_title"]}"' for f in fs)
            sites = [site for f in fs for site in f.get('_sites') or []]
            where = ('' if len(config.get('screens') or []) <= 1
                     else f' They are on {_format_sites(sites, config)}.')
            if key[1] == 'question':
                msg = (f'{titles} have no {store} product ID, so they cannot be bought on '
                       f'{platform}.{where}')
                fix = (f'If you ship on {platform}, send me their {store} product IDs and '
                       f'I can add them to the products, or add them in the Adapty '
                       f'dashboard.')
            else:
                msg = (f'{titles} have no {store} product ID, but your app ships on '
                       f'{platform}, so those purchases will fail there.{where}')
                fix = (f'Send me their {store} product IDs and I can add them to the '
                       f'products, or add them in the Adapty dashboard.')
            merged = finding(key[1], 'products', 'product-store-gap', msg, fix,
                             fs[0]['screen'], fs[0]['element'])
            merged.update(_store=store, _platform=platform)
        else:
            amounts = _join_and(f['_amount'] for f in fs)
            merged = finding(
                'blocker', 'products', 'hardcoded-price',
                f'{len(fs)} amounts are typed into the text here: {amounts}. If they are '
                f'prices, they will not show in the buyer\'s currency and will not change '
                f'when you change prices in the store.',
                'If they are prices, replace them with the product\'s price. If they are '
                'savings figures, check that they still hold when prices change.',
                fs[0]['screen'], fs[0]['element'])
        replacements[first] = merged

    # --- Fifth collapse: one finding repeated word for word on several screens (the
    # same fake slider on three quiz screens). One row naming every screen, instead of
    # three rows the reader has to compare to see they are the same.
    same = {}
    for i, f in enumerate(findings):
        if i in consumed or i in replacements or not f['screen']:
            continue
        same.setdefault((f['check'], f['severity'], f['message'], f['fix']), []).append(i)
    for key, idx in same.items():
        screens = list(dict.fromkeys(findings[i]['screen'] for i in idx))
        if len(screens) < 2:
            continue
        consumed.update(idx[1:])
        f0 = findings[idx[0]]
        names = _join_and(f'"{screen_name(config, sid)}"' for sid in screens)
        replacements[idx[0]] = finding(
            f0['severity'], f0['family'], f0['check'],
            f'{f0["message"]} It is on the {names} screens.', f0['fix'])

    return [replacements.get(i, f) for i, f in enumerate(findings) if i not in consumed]


# --- WHAT HAPPENS NEXT: route every (already-numbered) finding by WHO does the work,
# which is a different axis from severity -- severity says how bad it is, this says
# who has to act on it. Routed by CHECK NAME, never by parsing `message` text (that
# trap was closed once already, in the dead-affordance merge above; do not reopen
# it). An unmapped check name defaults to GROUP_FLOW rather than being dropped -- a
# finding missing from this section entirely is the one failure this must never
# have, and "assume I can fix it" is the least surprising wrong guess for a check
# nobody has taught this table about yet.
GROUP_ANSWER, GROUP_FLOW, GROUP_DASHBOARD, GROUP_OPTIONAL, GROUP_APP = 1, 2, 3, 4, 5
NEXT_STEP_ORDER = (GROUP_ANSWER, GROUP_FLOW, GROUP_DASHBOARD, GROUP_APP, GROUP_OPTIONAL)

# Default group per check name: where the FIX lives, regardless of this instance's
# severity. GROUP_FLOW means "the agent can do it" -- a flow edit, a placement, a store
# product ID on a product, or fetching what the audit was missing -- and GROUP_DASHBOARD
# means only the user can.
CHECK_TO_GROUP = {
    'dead-affordance': GROUP_FLOW,
    'dead-affordance-merged': GROUP_FLOW,
    'action-nothing': GROUP_FLOW,
    'openurl-no-url': GROUP_FLOW,
    'interaction-no-actions': GROUP_FLOW,
    'no-restore': GROUP_FLOW,
    'no-terms-link': GROUP_FLOW,
    'no-privacy-link': GROUP_FLOW,
    'no-legal-links-merged': GROUP_FLOW,
    'legal-link-placeholder-host': GROUP_FLOW,
    'no-escape-in-flow': GROUP_FLOW,
    'no-escape-from-paywall': GROUP_FLOW,
    'catalog-not-fetched': GROUP_FLOW,
    'product-not-in-catalog': GROUP_DASHBOARD,
    'offer-not-on-product': GROUP_FLOW,
    'offers-not-fetched': GROUP_FLOW,
    'product-no-access-level': GROUP_DASHBOARD,
    'product-store-gap': GROUP_FLOW,
    'play-base-plan-missing': GROUP_FLOW,
    'period-claim-mismatch': GROUP_FLOW,
    'foreign-price-variable': GROUP_FLOW,
    'hardcoded-price': GROUP_FLOW,
    'empty-translation': GROUP_FLOW,
    'locale-entirely-empty': GROUP_FLOW,
    'missing-translation': GROUP_FLOW,
    'untranslated': GROUP_OPTIONAL,
    'branch-differs-by-locale': GROUP_FLOW,
    'placeholder-copy': GROUP_FLOW,
    'fake-carousel': GROUP_FLOW,
    'variable-no-consumer': GROUP_FLOW,
    'flow-untitled': GROUP_DASHBOARD,
    'publication-failed': GROUP_DASHBOARD,
    'no-placement': GROUP_FLOW,
    'dead-branch': GROUP_FLOW,
    'branch-mismatch': GROUP_FLOW,
    'fallthrough-to-answer-screen': GROUP_FLOW,
    'missing-sibling-locale': GROUP_FLOW,
    'missing-top-country-language': GROUP_FLOW,
    'placement-inactive': GROUP_DASHBOARD,
    'placement-test-unread': GROUP_DASHBOARD,
    'trial-toggle': GROUP_FLOW,
    'billed-amount-not-shown': GROUP_FLOW,
    'derived-price-louder': GROUP_FLOW,
    'no-period-disclosed': GROUP_FLOW,
    'trial-terms-incomplete': GROUP_FLOW,
    'trial-terms-incomplete-merged': GROUP_FLOW,
    'external-purchase-link': GROUP_FLOW,
    'custom-action-unconfirmed': GROUP_FLOW,
    'dead-end-screen': GROUP_FLOW,
    'leaves-before-purchase-result': GROUP_FLOW,
    'store-operation-in-outcome': GROUP_FLOW,
    'primer-skip': GROUP_FLOW,
    'primer-grant-wording': GROUP_FLOW,
    'permission-incentive': GROUP_FLOW,
    'att-fake-alert': GROUP_FLOW,
    'rating-in-onboarding': GROUP_FLOW,
    'signup-wall': GROUP_FLOW,
    'exit-offer-on-dismiss': GROUP_FLOW,
    'purchase-looks-like-continue': GROUP_FLOW,
    # The app's code is the only place an unhandled custom action can be fixed short of
    # rewiring the button, and neither the flow nor the dashboard reaches it.
    'custom-action-unhandled': GROUP_APP,
    # Only the user knows what their privacy policy and store forms say.
    'answer-collection-disclosure': GROUP_ANSWER,
    # The disclosures are the user's; turning collection off is the flow edit offered.
    'answer-collection-undisclosed': GROUP_FLOW,
    # `_meta.fonts` is a copy of the app's font record that the next Builder save or
    # `flows publish` overwrites, so a flow edit cannot fix a font name: only the font can.
    'android-font-name': GROUP_DASHBOARD,
    'ios-font-name': GROUP_DASHBOARD,
    'variable-font': GROUP_DASHBOARD,
    'duplicate-ios-font-name': GROUP_DASHBOARD,
    'font-file-unread': GROUP_DASHBOARD,
    # Only a newer SDK in the app changes it; the flow is already right.
    'adaptive-needs-newer-sdk': GROUP_APP,
    'drawn-by-newer-sdk': GROUP_APP,
    # A flow edit (fewer copies of an image, fewer languages) and a publish.
    'heavy-download': GROUP_FLOW,
}

# Checks whose severity for THIS instance is a question that an answer could turn
# into a real blocker -- these get an EXTRA line in GROUP_ANSWER, on top of (never
# instead of) their normal `CHECK_TO_GROUP` line: "do you ship on Android" up top,
# the missing product ID still listed as the user's to add, because the fix is worth
# doing whether or not the answer turns out to matter. `flow-untitled`,
# `catalog-not-fetched` and `publication-failed` are deliberately excluded: none of
# them is a question whose ANSWER changes whether the finding is a problem.
VERDICT_CONDITIONAL = {'no-terms-link', 'no-privacy-link', 'legal-link-placeholder-host',
                        'no-escape-in-flow', 'product-store-gap', 'custom-action-unconfirmed',
                        'store-check-missing', 'branch-differs-by-locale'}

# The Flow Builder's own status labels, so the header says what the dashboard says.
# `dirty` reads as "Dirty" there, which means nothing to a newcomer, so it carries
# its meaning beside it.
STATUS_LABELS = {'draft': 'Draft', 'dirty': 'Dirty (unpublished changes)',
                 'publishing': 'Publishing', 'publication_failed': 'Failed',
                 'published': 'Published', 'archived': 'Archived'}


# Questions whose answer IS the whole next step: there is nothing to fix until the user
# has said what each thing does, so they get the GROUP_ANSWER line and nothing else --
# "I can fix it for you" under an unanswered question promises a fix nobody can name.
ANSWER_ONLY = {'custom-action-unconfirmed', 'store-check-missing', 'branch-differs-by-locale'}


def _next_step_groups(f):
    """Which next-step group(s) get this finding. Never zero."""
    groups = []
    if f['check'] in VERDICT_CONDITIONAL and f['severity'] == 'question':
        groups.append(GROUP_ANSWER)
        if f['check'] in ANSWER_ONLY:
            return groups
    groups.append(CHECK_TO_GROUP.get(f['check'], GROUP_FLOW))
    return groups


def _answer_prompt(f, n):
    """The yes/no question for GROUP_ANSWER. Reads `message` for the one word that
    decides the phrasing (which store) -- display detail, not a routing decision, so
    it does not reopen the message-parsing rule above.
    """
    check = f['check']
    if check == 'product-store-gap':
        platform = 'Android' if 'Google Play' in f['message'] else 'iOS'
        return f'Do you ship on {platform}? If yes, finding {n} is a blocker.'
    if check in ('no-terms-link', 'no-privacy-link'):
        doc = 'Terms of Use' if check == 'no-terms-link' else 'Privacy Policy'
        return (f'Is one of the links in finding {n} really your {doc}? If not, you '
                f'need to add one.')
    if check == 'no-escape-in-flow':
        return ('Does your app show this flow with its own close button or '
                f'swipe-to-dismiss? If not, finding {n} needs a close button.')
    if check == 'custom-action-unconfirmed':
        return (f'What does each custom action in finding {n} do in your app? One your '
                f'app does not handle is a button that does nothing.')
    if check == 'answer-collection-disclosure':
        return (f'Finding {n}: do your privacy policy and your App Store and Google Play '
                'privacy forms already say you collect these answers?')
    if check == 'branch-differs-by-locale':
        return (f'Finding {n}: which version is right? I can make the other languages '
                'match it.')
    if check == 'store-check-missing':
        return (f'Finding {n}: once the store rules have run, the verdict can change. '
                'Can you install the whole Adapty skills plugin?')
    return f'Look at finding {n}: your answer may change the verdict.'


def _nums(ns):
    """'finding 3' / 'findings 1, 2 and 6' -- a bare number reads as a count."""
    ns = list(ns)
    return ('finding ' if len(ns) == 1 else 'findings ') + _join_and(str(n) for n in ns)


def _id_need(f):
    """Which store ID an agent needs from the user before it can add it to a product
    for `f`. Only the blocker form: the question form waits on "do you ship there?"."""
    if f['severity'] != 'blocker':
        return None
    if f['check'] == 'product-store-gap':
        return f"{f.get('_store') or 'store'} product IDs"
    if f['check'] == 'play-base-plan-missing':
        return 'Google Play base plan IDs'
    return None


def _legal_needs(f):
    """Which legal pages an agent needs the ADDRESS of before it can fix `f` --
    the one input a flow edit here cannot invent. A link the flow already has (the
    question form of `no-terms-link`) needs nothing new."""
    if f['severity'] == 'blocker' and f['check'] in LEGAL_NAME:
        return [LEGAL_NAME[f['check']]]
    return list(f.get('_needs') or [])


def check_placements(placements, flow_id, status=None, ab_tests=None):
    """Is any placement showing this flow, and is it switched on?

    `placements` is a list of `placements get` bodies (the list endpoint carries no
    audiences, so the caller fetches each one), or None when they were not fetched.
    A flow audience is `{"content_type": "flow", "flow_id": ...}`; an A/B test audience
    carries an `ab_test_id` and serves the test's arms. `ab_tests` is a list of
    `ab-tests get` bodies, whose `flows[].flow_id` are those arms, and of `cross-ab-tests
    get` bodies, whose `variants[].flows[]` name the placement that shows each flow. Returns
    `(findings, shown_by)`: `shown_by` is the developer IDs of the active placements
    that show this flow, for the report header.

    Neither finding blocks: a flow is attached AFTER it is published, so "no
    placement yet" is the normal state of a flow being checked before its first
    publish -- a next step, not a defect. A test entry whose test was not read could
    be showing the flow, so it turns `no-placement` into `placement-test-unread`.
    """
    if placements is None or not flow_id:
        return [], None
    arms = {}
    for t in ab_tests or []:
        t = t.get('data', t) if isinstance(t, dict) else None
        if isinstance(t, dict) and t.get('ab_test_id'):
            arms[t['ab_test_id']] = {(a.get('flow_id'), a.get('placement_id'))
                                     for v in [t, *(t.get('variants') or [])]
                                     for a in (v.get('flows') or [])}
    shown_by, out, unread = [], [], []
    for p in placements:
        auds = p.get('audiences') or []
        dev = p.get('developer_id') or p.get('id')
        hit = any(a.get('content_type') == 'flow' and a.get('flow_id') == flow_id
                  for a in auds)
        tests = [a.get('ab_test_id') for a in auds if a.get('ab_test_id')]
        hit = hit or any((flow_id, at) in arms.get(t, ()) for t in tests for at in (None, p.get('id')))
        if not hit:
            if any(t not in arms for t in tests) and p.get('is_active') is not False:
                unread.append((dev, p.get('id')))
            continue
        if p.get('is_active') is False:
            out.append(finding(
                'risk', 'placement', 'placement-inactive',
                f'Placement "{dev}" shows this flow but is switched off, so nobody '
                f'sees it yet.',
                'Turn the placement on in the Adapty dashboard when you are ready: '
                f'https://app.adapty.io/placements/flows/{p.get("id")}'))
        else:
            shown_by.append(dev)
    if not shown_by and not out and unread:
        out.append(finding(
            'question', 'placement', 'placement-test-unread',
            f'No placement shows this flow directly. Placement '
            f'{_join_and(chr(96) + d + chr(96) for d, _ in unread)} runs an A/B test I '
            f'could not read, so this flow may be one of its variants.',
            'Open the A/B test on that placement in the Adapty dashboard and check whether '
            'this flow is one of its variants: '
            + ', '.join(f'https://app.adapty.io/placements/flows/{i}' for _, i in unread)))
    elif not shown_by and not out:
        out.append(finding(
            'risk', 'placement', 'no-placement',
            'No placement shows this flow yet, so your app cannot fetch it and nobody '
            'will see it.',
            'Attach it to a placement.' if status in ('published', 'dirty')
            else 'Once it is published, attach it to a placement.'))
    return out, shown_by


def render(findings, config, meta=None, stores=None, answers=None):
    """The user-facing report, in the order a reader acts on it: the verdict as one
    bold line, the flow it is about, the numbered findings grouped by how much they
    matter, the languages table when there is more than one, the advisory
    store-review section, then WHAT HAPPENS NEXT (what the agent can do, what only
    the user can, what to answer first) and the checks nobody can make from here.

    Every numbered finding appears exactly once with its fix; the next-step section
    only points back at numbers, never restates a finding. The agent relays this
    in the user's language -- it is the content of the report, not its final
    wording -- so the numbering, the verdict and the grouping are the parts that
    must survive translation.

    Deliberately prints NO gate-status section: a passing `verify-config.py` or
    `flows config validate` run tells a client nothing, and a failing one is already
    reported as a blocker, in the user's own terms.

    `stores` is the same set `main()` builds from `--stores`, or None when unknown;
    it exists ONLY so the check-it-yourself list can drop a reminder that cannot
    apply. `meta['shown_by']` is None when placements were not fetched (the list
    then asks the user to check), or the developer IDs of the placements showing it.
    """
    meta = meta or {}
    findings = _collapse_for_report(findings, config)
    store = [f for f in findings if f['check'] in STORE_REVIEW_CHECKS]
    findings = [f for f in findings if f['check'] not in STORE_REVIEW_CHECKS]
    blockers = [f for f in findings if f['severity'] == 'blocker']
    questions = [f for f in findings if f['severity'] == 'question']

    lines = []
    if blockers:
        k = len(blockers)
        lines.append(f'**Not ready to publish yet: {k} thing{"s" if k != 1 else ""} '
                     f'to fix first.**')
    elif questions:
        k = len(questions)
        lines.append(f'**Almost ready: {k} thing{"s" if k != 1 else ""} I could not '
                     f'check.**')
    else:
        lines.append('**Ready to publish.**')

    locales = locale_ids(config)
    n_products = len({pid for _, _, pid in bound_products(config)})
    n_screens = len(config.get('screens') or [])
    bits = []
    if meta.get('name'):
        bits.append(meta['name'])
    if meta.get('status'):
        bits.append(STATUS_LABELS.get(meta['status'], meta['status']))
    bits.append(f'{n_screens} screen{"s" if n_screens != 1 else ""}')
    if locales:
        bits.append(f'{len(locales)} language{"s" if len(locales) != 1 else ""}')
    if n_products:
        bits.append(f'{n_products} product{"s" if n_products != 1 else ""}')
    lines.append(' · '.join(bits))
    if meta.get('flow_id'):
        lines.append(f'https://app.adapty.io/flows/{meta["flow_id"]}/builder')
    shown_by = meta.get('shown_by')
    if shown_by:
        lines.append(f'Your app fetches it through placement '
                     f'{_join_and(chr(96) + d + chr(96) for d in shown_by)}.')

    n = 0
    numbered = []

    def emit(f):
        nonlocal n
        n += 1
        numbered.append((n, f))
        lines.append(f'{n}. {f["message"]}')
        # Skip the location line when the message already names the screen (the
        # product checks list every screen a product is on).
        if (f['screen'] and n_screens > 1
                and f'"{screen_name(config, f["screen"])}"' not in f['message']):
            lines.append(f'   On the "{screen_name(config, f["screen"])}" screen.')
        lines.append(f'   Fix: {f["fix"]}')
        lines.append('')

    for sev, heading in (('blocker', 'Fix before publishing'),
                         ('risk', 'Worth fixing'),
                         ('question', 'I could not check these')):
        group = [f for f in findings if f['severity'] == sev]
        if not group:
            continue
        lines += ['', f'**{heading}**', '']
        for f in group:
            emit(f)

    if len(locales) > 1:
        lname = locale_names(config)
        stat, examples = locale_coverage(config)
        base = default_locale(config)
        total = len(_localizable_values(config, locales))
        lines += ['', f'**Languages** ({total} text fields)', '',
                  f'  {"language":20}{"missing":>9}{"empty":>8}{"same as " + lname.get(base, base):>20}']
        for code in locales:
            st = stat[code]
            same = '-' if code == base else str(st['same'])
            lines.append(f'  {lname.get(code, code):20}{st["missing"]:>9}{st["empty"]:>8}{same:>20}')
        lines.append('')
        # The sentence the table alone cannot carry: WHICH values repeat and whether
        # that is expected (a brand name), plus a plain yes/no on missing text.
        same_total = sum(st['same'] for st in stat.values())
        gap_total = sum(st['missing'] + st['empty'] for st in stat.values())
        if same_total or gap_total:
            parts = []
            whole = untranslated_locales(config, locales, stat)
            if whole:
                names = _join_and(lname.get(c, c) for c in whole)
                parts.append(f'{names} {"is" if len(whole) == 1 else "are"} not translated: '
                             f'every text is the same as in {lname.get(base, base)}.')
            rest = [c for c in locales if c != base and c not in whole]
            if same_total and rest:
                uniq = []
                for code in rest:
                    for ex in examples[code]:
                        if ex not in uniq:
                            uniq.append(ex)
                # A name is the same in EVERY other language; a value only some repeat
                # is more likely a missed translation, and is never called a name.
                everywhere = [x for x in uniq if all(x in examples[c] for c in rest)]
                partial = [x for x in uniq if x not in everywhere]
                if everywhere:
                    verb = 'is' if len(everywhere) == 1 else 'are'
                    parts.append(f'{_join_and(chr(34) + x + chr(34) for x in everywhere)} '
                                 f'{verb} the same in every language, which is right for a '
                                 f'brand or product name.')
                if partial:
                    # Only some languages repeat it: a missed translation, a name, or that
                    # language's own word ("Privacy" is Italian too). Say which languages,
                    # so the reader can judge; never "translate it" outright.
                    langs = {x: [lname.get(c, c) for c in rest if x in examples[c]]
                             for x in partial}
                    bl = lname.get(base, base)
                    if len(partial) == 1:
                        x, ls = partial[0], langs[partial[0]]
                        who = ls[0] if len(ls) == 1 else 'that language'
                        parts.append(f'"{x}" is the same as {bl} in {_join_and(ls)} only. '
                                     f'Translate it unless {who} uses the same word too, or '
                                     f'it is a name.')
                    else:
                        said = _join_and(f'"{x}" in {_join_and(langs[x])}' for x in partial)
                        parts.append(f'{said} are the same as {bl} there only. Translate '
                                     f'each unless that language uses the same word too, or '
                                     f'it is a name.')
            parts.append('Nothing is missing.' if not gap_total
                         else f'{gap_total} field(s) are missing or empty above.')
            lines.append('  ' + ' '.join(parts))
            lines.append('')

    if store:
        # The heading carries the disclaimer. Its other half -- "a clean section is
        # not a pass" -- has nothing to attach to, because a clean section is never
        # printed; what a reader needs next to a finding is that it is not a verdict.
        lines += ['', f'**{STORE_REVIEW_HEADING}**', '']
        for f in store:
            emit(f)

    if numbered:
        groups = {g: [] for g in NEXT_STEP_ORDER}
        for num, f in numbered:
            for g in _next_step_groups(f):
                groups[g].append((num, f))
        lines += ['', '**What happens next**', '']
        if groups[GROUP_ANSWER]:
            lines.append('Answer these first, they change the verdict:')
            # One question per store, not one per product: "Do you ship on Android?"
            # asked twice reads like a form, and one answer settles both findings.
            asked = {}
            for num, f in groups[GROUP_ANSWER]:
                if f['check'] == 'product-store-gap':
                    key = 'Android' if 'Google Play' in f['message'] else 'iOS'
                    asked.setdefault(key, []).append(num)
                else:
                    asked[(num,)] = [num, f]
            for key, val in asked.items():
                if isinstance(key, tuple):
                    lines.append(f'- {_answer_prompt(val[1], val[0])}')
                elif len(val) == 1:
                    lines.append(f'- Do you ship on {key}? If yes, finding {val[0]} is a '
                                 f'blocker.')
                else:
                    lines.append(f'- Do you ship on {key}? If yes, {_nums(val)} are '
                                 f'blockers.')
            lines.append('')
        if groups[GROUP_FLOW]:
            nums = [num for num, _ in groups[GROUP_FLOW]]
            needs = []
            for _num, f in groups[GROUP_FLOW]:
                for x in _legal_needs(f):
                    if x not in needs:
                        needs.append(x)
            ask = (f' For the links, send me the web addresses of your '
                   f'{_join_and(needs)} page{"s" if len(needs) != 1 else ""}.'
                   if needs else '')
            ids = []
            for _num, f in groups[GROUP_FLOW]:
                x = _id_need(f)
                if x and x not in ids:
                    ids.append(x)
            if ids:
                ask += f' For the products, send me the {_join_and(ids)}.'
            everything = len(nums) == len(numbered)
            what = (('it for you' if len(nums) == 1 else 'all of these') if everything
                    else f'{_nums(nums)} for you')
            flow_line = (f'I can fix {what}.{ask} I will show you the '
                         f'screen before and after, and change nothing until you say '
                         f'yes. Want me to?')
        # The questions are a list; everything after them is prose, one short
        # paragraph each, ending on the offer so the report's last line is the one
        # question the user has to answer.
        if groups[GROUP_DASHBOARD]:
            nums = [num for num, _ in groups[GROUP_DASHBOARD]]
            verb = 'is' if len(nums) == 1 else 'are'
            where = 'it' if len(nums) == 1 else 'each'
            lines += [f'{_nums(nums).capitalize()} {verb} yours to do in the Adapty '
                      f'dashboard; the steps are under {where}.', '']
        if groups[GROUP_APP]:
            nums = [num for num, _ in groups[GROUP_APP]]
            verb = 'is' if len(nums) == 1 else 'are'
            lines += [f'{_nums(nums).capitalize()} {verb} yours to do in your app\'s '
                      f'code.', '']
        if groups[GROUP_OPTIONAL]:
            nums = [num for num, _ in groups[GROUP_OPTIONAL]]
            verb = 'is' if len(nums) == 1 else 'are'
            lines += [f'{_nums(nums).capitalize()} {verb} optional.', '']
        if groups[GROUP_FLOW]:
            lines += [flow_line, '']

    # Every bullet here is something no config and no catalog can show, and each one
    # says where to look -- "confirm X" with no place to confirm it is not advice.
    # Gated so a flow that sells nothing is not told to get products approved
    # (measured on `tests/fixtures/vpn-timer-draft.json`, where the old ungated list
    # nearly doubled the report).
    # Only once nothing blocks: while there are blockers, these are advice for a later
    # moment that the reader has to scroll past now. The audit that comes back clean is
    # the one that shows them.
    checks = []
    if blockers:
        pass
    elif shown_by is None:
        target = f'"{meta["name"]}"' if meta.get('name') else 'this flow'
        checks.append(f'Your app can reach this flow: open '
                      f'https://app.adapty.io/placements and check that a placement '
                      f'shows {target}.')
    ios = stores is None or 'ios' in stores
    if not blockers and bound_products(config) and ios:
        checks.append('Your subscriptions are ready for review: in App Store Connect '
                      'each one should read "Ready to Submit", and when you submit the '
                      'app version, add them under "In-App Purchases and '
                      'Subscriptions". Otherwise the reviewer sees empty prices and '
                      'rejects the build.')
    if not blockers and ios and (bound_products(config) or selling_screens(config)):
        checks.append('Your Terms of Use and Privacy Policy are also in your App Store '
                      'listing, not only on the screen: in App Store Connect, put the '
                      'privacy policy URL in the Privacy Policy field, and Terms of Use '
                      'in the app description or the License Agreement field. Apple '
                      'checks both.')
    ends = end_screens(config) if len(config.get('screens') or []) > 1 else []
    if not blockers and ends:
        names = _join_and(f'"{screen_name(config, sid)}"' for sid in ends)
        checks.append(f'Your app knows when this flow is done: it ends on {names}, and '
                      f'each of those screens tells your app it is the last one. Mark the '
                      f'onboarding as done on every one of them, or when the flow closes, '
                      f'so it is not shown again.')
    after = purchase_routes(config)
    if not blockers and after:
        names = _join_and(f'"{screen_name(config, sid)}"' for sid in after)
        checks.append(f'Your app keeps the flow open when a purchase finishes. If it closes '
                      f'the flow then, nobody sees {names}. In your app\'s purchase handler, '
                      f'do nothing and close the flow on its close action instead.')
    adaptive = None if blockers else adaptive_sdk_reminder(config, meta.get('sdk'), stores)
    if adaptive:
        checks.append(adaptive)
    floors = None if blockers else sdk_floors_reminder(config, meta.get('sdk'), stores)
    if floors:
        checks.append(floors)
    if not blockers and meta.get('size_note'):
        checks.append(meta['size_note'])
    if checks:
        lines += ['', '**Check these yourself, I cannot see them from here**', '']
        lines += [f'- {c}' for c in checks]
        lines.append('')

    header, body = lines[:2], lines[2:]
    text = re.sub(r'\n{3,}', '\n\n', '\n'.join(header + [_voice(l) for l in body]))
    return text.strip('\n') + '\n'


# Contractions, applied at render time only: the report is read by a person, the
# `--json` findings by code and tests, so the finding text itself stays plain and
# only the rendered report reads the way a colleague talks. Never inside double
# quotes or backticks -- those hold the user's own copy, product titles and
# placement IDs, which must reach them exactly as they wrote them.
CONTRACTIONS = (
    ('There is', "There's"), ('there is', "there's"),
    ('cannot', "can't"), ('Cannot', "Can't"), ('does not', "doesn't"),
    ('do not', "don't"), ('Do not', "Don't"), ('is not', "isn't"), ('are not', "aren't"),
    ('will not', "won't"), ('could not', "couldn't"), ('has not', "hasn't"),
    ('I will', "I'll"), ('It is', "It's"), ('it is', "it's"), ('you are', "you're"),
    ('That is', "That's"), ('that is', "that's"), ('They are', "They're"),
    ('they are', "they're"),
)
_PROTECTED = re.compile(r'("[^"\n]*"|`[^`\n]*`|https?://\S+)')


def _voice(line):
    parts = _PROTECTED.split(line)
    for i in range(0, len(parts), 2):
        for a, b in CONTRACTIONS:
            parts[i] = re.sub(rf'\b{a}\b', b, parts[i])
    return ''.join(parts)


VALUE_FLAGS = ('--catalog', '--stores', '--name', '--flow-id', '--status',
               '--placements', '--ab-tests', '--sibling-locales', '--custom-actions',
               '--offers', '--fonts', '--countries', '--sdk', '--versions',
               '--answers-disclosed')

# What the user said each custom action ID does. A flow cannot show the rating sheet or
# sign anyone in, and older flows ask for a permission the same way: each is a `custom` action whose
# meaning only the app's code knows, so the store rules for those screens can only be
# applied once the user has named it.
CUSTOM_KINDS = ('permission', 'tracking', 'review', 'sign-in', 'other', 'none')


def parse_custom_actions(value):
    """`id=kind[,id=kind...]` -> {id: kind}. Spaces are trimmed and empty items skipped;
    a missing `=` or an unknown kind raises ValueError naming the item."""
    out = {}
    for item in value.split(','):
        if not item.strip():
            continue
        cid, sep, kind = item.partition('=')
        cid, kind = cid.strip(), kind.strip()
        if not sep or not cid or kind not in CUSTOM_KINDS:
            raise ValueError(f'--custom-actions: "{item.strip()}" is not id=kind, where '
                             f'kind is one of {", ".join(CUSTOM_KINDS)}')
        out[cid] = kind
    return out


def parse_args(argv):
    """Split argv into (positional, flags). Returns (None, None, error) on a usage error.

    The positional is collected by INDEX as the scan proceeds, never by filtering argv
    for values that "look like" a flag's argument -- a positional equal in VALUE to a
    flag's value (e.g. the same path passed as both the config and the catalog) must
    not be mistaken for that flag's argument, or vice versa. A value-flag (`--catalog`,
    `--stores`) that is the last token, or is immediately followed by another `--flag`,
    has no value to take: that is a usage error, not a silent no-op.
    """
    positional = []
    flags = {}
    i = 0
    n = len(argv)
    while i < n:
        a = argv[i]
        if a.startswith('--'):
            if '=' in a:
                key, val = a.split('=', 1)
                flags[key] = val
                i += 1
            elif a in VALUE_FLAGS:
                if i + 1 >= n or argv[i + 1].startswith('--'):
                    return None, None, f'{a} requires a value'
                flags[a] = argv[i + 1]
                i += 2
            else:
                flags[a] = True
                i += 1
        else:
            positional.append(a)
            i += 1
    return positional, flags, None


def main(argv):
    args, flags, err = parse_args(argv)
    if err:
        print(err, file=sys.stderr)
        return 2
    if len(args) != 1:
        print(__doc__.strip().split('Usage:')[1].strip(), file=sys.stderr)
        return 2
    if flags.get('--report') and flags.get('--json'):
        print('--report and --json are mutually exclusive -- pick one output format',
              file=sys.stderr)
        return 2
    try:
        config = load_config(args[0])
        catalog = json.load(open(flags['--catalog'], encoding='utf-8')) if isinstance(
            flags.get('--catalog'), str) else None
        placements = json.load(open(flags['--placements'], encoding='utf-8')) if isinstance(
            flags.get('--placements'), str) else None
        ab_tests = json.load(open(flags['--ab-tests'], encoding='utf-8')) if isinstance(
            flags.get('--ab-tests'), str) else None
        siblings = json.load(open(flags['--sibling-locales'], encoding='utf-8')) if isinstance(
            flags.get('--sibling-locales'), str) else None
        offers = json.load(open(flags['--offers'], encoding='utf-8')) if isinstance(
            flags.get('--offers'), str) else None
        app_fonts = json.load(open(flags['--fonts'], encoding='utf-8')) if isinstance(
            flags.get('--fonts'), str) else None
        countries = json.load(open(flags['--countries'], encoding='utf-8')) if isinstance(
            flags.get('--countries'), str) else None
    except (OSError, ValueError) as exc:
        print(f'cannot read input: {exc}', file=sys.stderr)
        return 2
    # The version history is optional: a failed read leaves an empty or broken file, and the
    # audit then says it could not see the download size instead of refusing to run.
    versions = None
    if isinstance(flags.get('--versions'), str):
        try:
            versions = json.load(open(flags['--versions'], encoding='utf-8'))
        except (OSError, ValueError):
            versions = None
    if flags.get('--list-offer-products'):
        print('\n'.join(offer_products(config)))
        return 0
    if flags.get('--copy-table'):
        print(copy_table(config))
        return 0
    if isinstance(catalog, dict):
        catalog = catalog.get('data') or []
    if isinstance(placements, dict):
        placements = placements.get('data') or []
    stores = (set(flags['--stores'].split(','))
              if isinstance(flags.get('--stores'), str) else None)
    try:
        answers = (parse_custom_actions(flags['--custom-actions'])
                   if isinstance(flags.get('--custom-actions'), str) else None)
        sdk = parse_sdk(flags['--sdk']) if isinstance(flags.get('--sdk'), str) else None
        disclosed = flags.get('--answers-disclosed')
        if disclosed is not None and disclosed not in ('yes', 'no'):
            raise ValueError(f'--answers-disclosed is yes or no, not {disclosed!r}')
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2

    store = run_store_check(args[0], flags.get('--catalog'), flags.get('--stores'),
                            flags.get('--custom-actions'))
    findings = audit(config, catalog, stores, answers, offers, store, app_fonts, disclosed)
    findings += check_adaptive_sdk(config, sdk, stores)
    findings += check_sdk_floors(config, sdk, stores)
    meta = {'sdk': sdk,
            'name': flags.get('--name') if isinstance(flags.get('--name'), str) else None,
            'flow_id': flags.get('--flow-id') if isinstance(flags.get('--flow-id'), str)
            else None,
            'status': flags.get('--status') if isinstance(flags.get('--status'), str)
            else None}
    findings += check_meta(meta)
    size_findings, meta['size_note'] = (check_download(versions, meta['status'])
                                        if isinstance(flags.get('--versions'), str) else ([], None))
    findings += size_findings
    placement_findings, meta['shown_by'] = check_placements(placements, meta['flow_id'],
                                                                meta['status'], ab_tests)
    findings += placement_findings
    top, top_langs = check_top_countries(config, countries)
    findings += top
    findings += check_sibling_locales(config, siblings, top_langs)
    if flags.get('--report'):
        print(render(findings, config, meta, stores, answers))
    elif flags.get('--json'):
        print(json.dumps({'findings': [{k: v for k, v in f.items() if not k.startswith('_')}
                                       for f in findings]}, indent=1))
    else:
        for f in findings:
            where = ' / '.join(x for x in (f['screen'], f['element']) if x)
            print(f'{f["severity"].upper():9} [{f["family"]}] {f["message"]}'
                  + (f'\n          {where}' if where else ''))
        if not findings:
            print('no findings')
    return 1 if any(f['severity'] == 'blocker' for f in findings) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
