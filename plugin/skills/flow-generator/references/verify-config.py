#!/usr/bin/env python3
"""Verify the referential invariants of an Adapty flow config.

SCOPE: this SHIPS. It sits in `references/`, so it is
available to a runtime agent on any machine, not just inside the skills repo. Run it on the
config you are about to write, on a config you fetched, and on a fixture after re-sanitising
it. Every check is local and read-only: it opens one or more JSON files and prints findings.

    python3 references/verify-config.py draft.json          # from the skill directory
    python3 skills/flow-generator/references/verify-config.py tests/fixtures/*.json

It answers a third question the other two gates do not. `flows config validate` answers *is
this publishable* and skips most prop shapes; its schema check answers *are these props
well-formed*; this answers *do the document's internal
references agree* — and it owns outright the rows neither of the others looks at, notably
anything to do with an image and a top-level `status`/`id`.

It ships with the skill, never under `tests/`: the rules escalated from prose to a mechanical
check here are only real on an install that carries this file.

Checks, in order: map keys match element ids; hierarchy references resolve;
navigate targets resolve; product elements AND `const` purchase targets are
declared in _meta.screens;
price variables name a field in the closed product set and reference declared
products, across all three families (prod_/offer_/is_); selectableGroups and groupId agree
both ways; font.preset and colorId resolve in the file's own theme;
font.family not in _meta.fonts (a warning: publishing resolves it against the app's own
fonts, which only `flows config validate` sees); every icon used appears in _meta.icons;
image elements carry a bound asset with a string id, since neither publish-time
gate looks at an image at all; no id is declared twice in any id-keyed
collection, and theme colour and typography ids do not collide; element types the transform
service has no mapper for; a "$X.XX" template placeholder left in visible copy; and text that
cannot be told apart from its own background, in BOTH appearance variants.
Unreferenced components are reported as warnings, because real exports have them.

Severity rule: an ERROR is a publish blocker or a corrupt document; a WARNING is something
that publishes cleanly and renders wrong. A `const` matching no selection is the latter -- and
it is present in a real raw export, so it is not a defect this repo introduced by sanitizing.
One warning breaks the rule: a `.value` variable with no producer. The publish refuses it
(`unknown_variable_ref`), and its message says so.

Usage: verify-config.py [--baseline <config.json>] <config.json> [more.json ...]

`--baseline` additionally reports prices, discounts and durations written as literal text that
the baseline does not contain. It is off by default because real exports legitimately carry
hand-typed ones -- only a literal a document ADDS is evidence of a fabricated claim. Pass the
config you fetched (phase 2's backup) when checking a draft you are about to write. It also lists
every finding the baseline already had under ALREADY IN, apart from this edit's own, and those do
not count toward the exit code.

Exit 0 if every file is clean (warnings allowed), 1 if any invariant is violated.
"""
import json, re, sys, os
from collections import Counter

# `icons.py` (the Phosphor bundle) sits beside this file. It is OPTIONAL on purpose: this
# script is also run by `flow-audit` as a sibling-skill path, and a directory-copy install of
# that skill alone has no `flow-generator/references/` to find. A missing pack silences the one
# check that needs it rather than failing the run — the same degrade-do-not-crash rule the
# baseline and catalog paths already follow. Bytecode writing is off across the import: a skill
# directory installs by plain copy, so a `__pycache__` written here would ship inside the next
# install.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_bytecode = sys.dont_write_bytecode
sys.dont_write_bytecode = True
try:
    import icons as _icons
except Exception:                                        # noqa: BLE001 - any import failure degrades
    _icons = None
try:
    # Formula and Date variables. Optional for the same reason as `icons`: a copy of
    # `flow-audit` alone runs without it, and loses only the formula checks.
    import formulas as _formulas
except Exception:                                        # noqa: BLE001 - any import failure degrades
    _formulas = None
try:
    # The `sdk.version` rule, shared with flowkit. Optional like `formulas`.
    import sdk_version as _sdk_version
except Exception:                                        # noqa: BLE001 - any import failure degrades
    _sdk_version = None
try:
    # The Number Picker's range rule, shared with flowkit. Optional like `formulas`.
    import wheel_range as _wheel_range
except Exception:                                        # noqa: BLE001 - any import failure degrades
    _wheel_range = None
try:
    # The saved `previewValues` rules, shared with flowkit. Optional like `formulas`.
    import preview_values as _preview_values
except Exception:                                        # noqa: BLE001 - any import failure degrades
    _preview_values = None
try:
    # The catalog reader. Not optional like `icons`: without it every localizable value is an
    # opaque `{_lid}` and half the checks below would pass by seeing nothing.
    import localization as _loc
    import device_locale
    import custom_element_rows
    from custom_element_identity import CUSTOM_TYPE, rendered_custom_element_pairs
finally:
    sys.dont_write_bytecode = _bytecode

# The only selectable-group types observed in real exports. A tab group is declared
# `single_choice`; there is no `tabs` group type. See flow-schema.md, Vocabulary.
GROUP_TYPES = {'single_choice', 'multi_choice', 'product', 'toggle'}

# The eight element types the transform service reports through `flow_user_input`, taken from
# its own input-type map (read from the transformer's source).
# `password-input` is deliberately NOT here: the transformer omits it and the docs say a
# password field sends no event.
REPORTING_INPUT_TYPES = {'text-input', 'email-input', 'number-input', 'phone-input',
                         'date-picker', 'time-picker', 'date-time-picker', 'wheel-range-picker'}

# Element types the transform service has no mapper for AND that no real export uses. The SDK
# payload never carries them even though the schema, `flows config validate` and `config
# preview` all accept them — the observed `old-price` behaviour: it draws a struck price in the
# CLI preview and is simply absent on a device. Only types where the corpus and a device check
# agree belong here; the progress-bar family is real builder output and does not. See
# flow-schema.md, "Being in the schema is not reaching a device".
UNMAPPED_ELEMENT_TYPES = {
    'old-price': 'draws in `flows config preview` and NOT on a device',
}

# The closed set of product-variable fields, from the public docs page the skill already links
# (adapty.io/docs/onboarding-variables.md). A field outside it is refused by the transform
# service as `unknown_product_field` -- which the service treats as the author's own typo, i.e.
# fixable, unlike the product-registry codes beside it. Verified closed against the corpus: the
# 15 distinct variableIds there use only `prod_price`, `prod_price_per_month` and
# `prod_price_per_year`, and nothing product-shaped that this set lacks.
PRODUCT_FIELDS = {
    'prod_title', 'prod_price',
    'prod_price_per_day', 'prod_price_per_week', 'prod_price_per_month', 'prod_price_per_year',
    'prod_billing_price', 'prod_billing_period',
    'offer_price', 'offer_billing_period', 'offer_full_duration',
    'offer_price_per_day', 'offer_price_per_week', 'offer_price_per_month', 'offer_price_per_year',
    'is_free_trial', 'is_pay_up_front', 'is_pay_as_you_go', 'is_monthly_plan',
    'intro_price', 'intro_billing_period', 'intro_full_duration', 'has_intro_price',
}
# The product fields no SDK resolves natively: a text that shows one is bound to the flow script.
SCRIPT_PRODUCT_FIELDS = {'intro_price', 'intro_billing_period', 'intro_full_duration'}

# ---- prices, discounts and durations written as literal text -----------------------------
# The failure this exists for is the one this repo already shipped: `patterns.md` carried a
# retired rule telling agents to write prices as plain text, and an agent following it produced
# a paywall that rendered perfectly and showed a FABRICATED price. Nothing objects — the
# document is well formed, `validate` is happy, and the render looks finished.
#
# Two regexes below are corrected against the versions they were adapted from, both found by
# running them over the corpus:
#   * the percent pattern needs `.`/`,` in its lookbehind, or "fees of 1.99%" matches as "99%"
#     (a real string in `tabs-paywall.json`, and a pure false positive);
#   * the currency pattern must NOT require a non-alphanumeric before the symbol, or every
#     prefixed currency is missed — "S$1.49" (also in `tabs-paywall.json`), "US$50", "A$12.00".
# The `[Xx]+` branch is the template stub — "$X.XX" — which is never a real price.
PLACEHOLDER_PRICE = re.compile(r'[$€£¥]\s?[Xx]+(?:[.,][Xx]{1,2})?(?![A-Za-z0-9])')
CURRENCY_LITERAL = re.compile(
    r'(?:[$€£¥]\s?(?:\d+(?:[.,]\d{1,2})?|[Xx]+(?:[.,][Xx]{1,2})?)'
    r'|(?<![A-Za-z0-9])\d+(?:[.,]\d{1,2})?\s?(?:USD|EUR|GBP|JPY))(?![A-Za-z0-9])')
PERCENT_LITERAL = re.compile(r'(?<![A-Za-z0-9.,])(?:%\s?\d{1,3}|\d{1,3}\s?%)(?![A-Za-z0-9])')
DURATION_LITERAL = re.compile(
    r'(?<![A-Za-z0-9])\d+\s?(?:days?|weeks?|months?|years?)(?![A-Za-z0-9])', re.IGNORECASE)
# Absolute checking is NOT viable for the last three and the corpus is why: real exports carry
# `$59.99 / year`, `Save 75%` and `Best value — 12 months`, all typed by a human who knew the
# offer. Only a NEW literal — one the baseline did not have — is evidence of fabrication, so
# they are reported only under `--baseline`. The placeholder form needs no baseline: 0 of the
# 12 real configs contain one, and nobody intends to ship "$X.XX".
BASELINE_ONLY_LITERALS = (('price', CURRENCY_LITERAL),
                          ('discount', PERCENT_LITERAL),
                          ('duration', DURATION_LITERAL))

# ---- is this text effectively invisible against its own background? ----------------------
# NOT an accessibility check, and calling it one would overclaim: WCAG AA wants 4.5 (3.0 for
# large text) and 13% of the text in real builder exports is already below 4.5 — auditing a
# designer's palette is not this tool's job. This catches the *construction* defect: a fill
# recoloured (or a screen repainted dark) with the text colour left behind, so the text lands
# on a background it cannot be told apart from. Over the corpus, the gap between the
# two is wide and empty: real accent-on-card text bottoms out at 1.89 (amber stars on a light
# card, a deliberate rating visual) and the next value down is 1.08 (near-white on white).
# The font keys a resolved typography preset overrides on an element (flow-schema.md, trap 3).
MANUAL_FONT_KEYS = ('family', 'size', 'weight', 'lineHeight', 'letterSpacing')
MIN_LEGIBLE_CONTRAST = 1.5
# Below this a fill does not establish a background at all — what shows through is whatever is
# behind it, which may be an image or a gradient we cannot resolve. Unresolvable means SKIP,
# never report: the flow's own designer chose that scrim, and a whole-document checker that
# guessed would be noise. (An edit-time guard can afford to reject instead; this is not one.)
MIN_OPAQUE_ALPHA = 0.8


# ---- the transform service's own condition walker, ported --------------------------------
# `flows config validate` lists a stage's problems only once every earlier stage passes, so a
# condition defect can wait behind an element defect for a second round trip; this names them
# all in one local pass. The service validates `props.visibility.condition` and `states[].condition` with a single
# function (`findInvalidExpressionPath`), which is why two codes share one walker here.
# Both are frequent transformer refusals.
EXPR_TYPES = {'const', 'switch', '&&', '||', '==', '!=', 'has', 'notHas', 'empty',
              'notEmpty', 'in', 'notIn', '>', '<', 'size', 'var', 'assign', 'concat',
              'productRef', 'elementState'}
# `assign` is in the schema's ExpressionType enum and has NO case in the condition walker, so
# it falls through to `default` and the flow is refused. Legal in a `setVariable` payload,
# illegal as a condition — hence scoped here and not to expressions generally.
COND_ILLEGAL_TYPES = {'assign'}
# System variables: read-only device context a condition reads by a reserved `var` id, with no
# app code. The transform service compiles `system.platform` to the SDK's own platform value
# (iOS and Android SDK 4.0.0+), so nothing produces it in the document. It is a condition operand
# only: compared with a value outside its list it is `invalid_system_variable_value`, in text
# `unsupported_system_variable_use`, as a `setVariable` target `invalid_action_payload`. A
# `variables[]` entry with the same id shadows it and is an ordinary custom variable.
SYSTEM_VARIABLES = {'system.platform': ('ios', 'android')}

# The permission kinds a `requestPermission` action takes (the Adapty SDK's); publish refuses
# another with `invalid_action_payload`.
PERMISSION_KINDS = ('push', 'camera', 'microphone', 'location_when_use', 'location_always',
                    'location_full_accuracy', 'photos', 'contacts', 'tracking', 'calendar',
                    'bluetooth', 'motion', 'reminders', 'speech', 'media_library', 'local_network',
                    'focus_status', 'homekit', 'health', 'siri', 'music')
# A colour hex the schema allows: `#RRGGBB`. The transform service also reads `#RGB`,
# `#RRGGBBAA` and an unprefixed hex, in a theme colour as in an element; a theme colour whose hex
# it cannot read at all (empty, 7 digits) is refused or its solid dropped, depending on the
# service build. Real exports carry looser forms in element positions (8 eight-digit and 16 empty
# values in `props.fill.color` / `props.color`), so only theme colours are checked here.
THEME_HEX = re.compile(r'#[0-9A-Fa-f]{6}\Z')

# An id that reaches the generated runtime script as an identifier. Element ids, group ids,
# input `customId`s and custom variable ids all do; SCREEN ids do not get this treatment here,
# because 4 of 36 screen ids in the corpus are bare UUIDs on published flows (see the check).
_ID_RE = re.compile(r'[A-Za-z0-9_]+')

# `language[-Script][-REGION]` as the transformer accepts it: any casing, `-` or `_`; it writes
# every code out in one casing at publish (`pt-br` ships as `pt-BR`). A script subtag is four
# letters, which is why a naive `^[a-z]{2}(-[A-Z]{2})?$` is wrong: `sr-Latn` is a real code.
LOCALE_CODE = re.compile(r'(?i)[a-z]{2,4}(?:[-_][a-z]{4})?(?:[-_](?:[a-z]{2,3}|[0-9]{3}))?\Z')
_BINARY = {'==', '!=', '>', '<', 'has', 'notHas', 'in', 'notIn'}
_UNARY = {'empty', 'notEmpty', 'size'}


def _strip_monthly(segment):
    """A product segment without its `@monthly` plan suffix (str.removesuffix needs Python 3.9)."""
    return segment[:-len('@monthly')] if segment.endswith('@monthly') else segment


def bad_expr_path(v, path):
    """Path of the first node the service rejects, or None. Faithful port, including the
    three collections whose ABSENCE is legal — a stricter rule would fire on valid documents."""
    if not (isinstance(v, dict) and isinstance(v.get('type'), str)):
        return path
    t = v['type']
    if t in COND_ILLEGAL_TYPES:
        return f'{path}.type ({t!r} has no case in the condition walker)'
    if t == 'const':
        return None
    if t == 'var':
        vid = v.get('variableId')
        return None if isinstance(vid, str) and vid else f'{path}.variableId'
    if t == 'elementState':
        # Another element's current state, compared with `==`/`!=` against a `const` state id
        # (`'default'` is its Default state). The service checks only the id's shape here.
        eid = v.get('elementId')
        return None if isinstance(eid, str) and eid else f'{path}.elementId'
    if t == 'productRef':
        # The structured form of a product reference. The service validates the target itself
        # and its messages name the part, so mirror its two shapes exactly rather than waving
        # the node through: `{kind: 'product', id, offerId?}` or `{kind: 'selected', groupId}`,
        # with no extra keys and no empty strings. An empty `offerId` is called out separately
        # because omitting the key is the base binding and `''` is a different, rejected thing.
        target = v.get('target')
        if not isinstance(target, dict):
            return f'{path}.target'
        if target.get('kind') == 'product':
            if not (isinstance(target.get('id'), str) and target['id']):
                return f'{path}.target.id'
            if 'offerId' in target and not (isinstance(target['offerId'], str)
                                            and target['offerId']):
                return f'{path}.target.offerId (omit the key for a base binding, never "")'
            if 'billingPlanId' in target and target['billingPlanId'] != 'monthly':
                return f'{path}.target.billingPlanId (only "monthly"; omit the key for upfront)'
            extra = set(target) - {'kind', 'id', 'offerId', 'billingPlanId'}
        elif target.get('kind') == 'selected':
            if not (isinstance(target.get('groupId'), str) and target['groupId']):
                return f'{path}.target.groupId'
            extra = set(target) - {'kind', 'groupId'}
        else:
            return f'{path}.target.kind'
        if extra:
            return f'{path}.target ({", ".join(sorted(extra))} not allowed on this target)'
        field = v.get('field')
        if field is not None and field not in PRODUCT_FIELDS:
            return f'{path}.field ({field!r} is not a product variable)'
        return None
    if _sdk_version is not None and _sdk_version.is_comparison(v):
        return None
    if t in _BINARY:
        return (_bad_operand(v.get('left', _MISSING), f'{path}.left')
                or _bad_operand(v.get('right', _MISSING), f'{path}.right'))
    if t in _UNARY:
        return _bad_operand(v.get('left', _MISSING), f'{path}.left')
    for key, kind in (('predicates', ('&&', '||')), ('operands', ('concat',))):
        if t in kind:
            if key not in v:
                return None
            seq = v[key]
            if not isinstance(seq, list):
                return f'{path}.{key}'
            for i, p in enumerate(seq):
                r = bad_expr_path(p, f'{path}.{key}[{i}]')
                if r:
                    return r
            return None
    if t == 'switch':
        if 'cases' not in v:
            return None
        cs = v['cases']
        if not isinstance(cs, list):
            return f'{path}.cases'
        for i, c in enumerate(cs):
            if not (isinstance(c, list) and len(c) == 2):
                return f'{path}.cases[{i}]'
            r = (bad_expr_path(c[0], f'{path}.cases[{i}][0]')
                 or bad_expr_path(c[1], f'{path}.cases[{i}][1]'))
            if r:
                return r
        if 'default' in v:
            return bad_expr_path(v['default'], f'{path}.default')
        return None
    return f'{path}.type'


_MISSING = object()


def _bad_operand(v, path):
    """An operand slot (binary `left`/`right`, unary `left`) also takes `null`: the builder stores
    an unset operand that way and the service accepts it. Collections never take `null`."""
    return None if v is None else bad_expr_path(v, path)


# The unary types whose `null` operand the service's `findBlankOperandPath` sees as blank.
_BLANK_UNARY_SERVICE = ('empty', 'notEmpty')
# A rule of a conditional background is a draft, and skipped, when a side of one of these is unset.
_UNARY_FILL_RULE = ('empty', 'notEmpty')


def blank_operand_path(v, path, unary=_UNARY, *, locale_ids=frozenset()):
    """Path of the first `null` operand, walking `&&`/`||` groups, or None. Port of the service's
    `findBlankOperandPath`: the builder's unfinished condition (`== null null`). A visibility
    condition or a text case with one compiles as is, so `==` between two empties is always true
    and the condition never depends on the user; a state condition with one is dropped whole.
    `unary` names the unary types checked. Pass the reserved `locale_ids` when looking for a
    legacy warning because the strict locale check owns those rows."""
    if not (isinstance(v, dict) and isinstance(v.get('type'), str)):
        return None
    t = v['type']
    if t in ('&&', '||'):
        for i, p in enumerate(v.get('predicates') or []):
            r = blank_operand_path(p, f'{path}.predicates[{i}]', unary, locale_ids=locale_ids)
            if r:
                return r
        return None
    if (device_locale.operand_id(v.get('left'), locale_ids)
            or device_locale.operand_id(v.get('right'), locale_ids)):
        return None
    if t in _BINARY:
        if v.get('left', 0) is None:
            return f'{path}.left'
        if v.get('right', 0) is None:
            return f'{path}.right'
        return None
    if t in unary and v.get('left', 0) is None:
        return f'{path}.left'
    return None


def usable_fill_rules(screen):
    """(index, rule) for each rule of a conditional screen background that the service compiles:
    a condition with no unset side and a fill with a layer. Any other rule is skipped whole."""
    rules = (screen.get('props') or {}).get('fillRules') if isinstance(screen, dict) else None
    out = []
    for i, r in enumerate(rules if isinstance(rules, list) else []):
        when = r.get('when') if isinstance(r, dict) else None
        if (isinstance(when, dict) and isinstance(when.get('type'), str)
                and not blank_operand_path(when, '', _UNARY_FILL_RULE)
                and isinstance(r.get('fill'), list) and r['fill']):
            out.append((i, r))
    return out


def iter_conditions(d):
    """(screen_id, element_id, where, tree) for every condition the service compiles.

    The three it actually validates: conditional visibility, a state condition it reads (a
    `disabled` system state, or any custom state), and the condition of a usable rule of a
    conditional screen background (its element id is `props`). A `selected`/`focused`
    condition is overwritten by the service before use, so flagging one would be a false
    positive.
    """
    for s in d.get('screens', []):
        for i, r in usable_fill_rules(s):
            yield s.get('id'), 'props', f'fillRules[{i}].when', r['when']
        for eid, e in s.get('elements', {}).get('map', {}).items():
            vis = (e.get('props') or {}).get('visibility')
            if isinstance(vis, dict) and vis.get('type') == 'conditional' and vis.get('condition'):
                yield s.get('id'), eid, 'props.visibility.condition', vis['condition']
            for i, st in enumerate(e.get('states') or []):
                if not isinstance(st, dict) or st.get('condition') is None:
                    continue
                reads = (st.get('type') == 'custom'
                         or (st.get('id') == 'disabled' and st.get('type') == 'system'))
                if reads:
                    yield s.get('id'), eid, f'states[{i}].condition', st['condition']


def all_var_ids(o, out=None):
    """Every `variableId` anywhere in a subtree — a rich-text variable node and an expression
    `var` node both carry one, and a product anchor can come from either."""
    out = set() if out is None else out
    if isinstance(o, dict):
        if isinstance(o.get('variableId'), str):
            out.add(o['variableId'])
        for v in o.values():
            all_var_ids(v, out)
    elif isinstance(o, list):
        for v in o:
            all_var_ids(v, out)
    return out


def _product_refs(o, out=None):
    """Every expression `productRef` operand in a subtree. A rich-text variable's
    `attrs.productRef` is not one: it rides beside a `variableId` that already says the same."""
    out = [] if out is None else out
    if isinstance(o, dict):
        if o.get('type') == 'productRef':
            out.append(o)
        for k, v in o.items():
            if k != 'attrs':
                _product_refs(v, out)
    elif isinstance(o, list):
        for v in o:
            _product_refs(v, out)
    return out


def expr_var_ids(o, out):
    if isinstance(o, dict):
        if o.get('type') == 'var' and isinstance(o.get('variableId'), str):
            out.add(o['variableId'])
        for v in o.values():
            expr_var_ids(v, out)
    elif isinstance(o, list):
        for v in o:
            expr_var_ids(v, out)
    return out


# Custom tag names. Kept identical to `flowkit.RESERVED_TAG_NAMES` -- a test ties the two.
RESERVED_TAG_NAMES = frozenset({
    'TITLE', 'DESCRIPTION', 'PRICE', 'PRICE_AMOUNT', 'PRICE_AMOUNT_INTEGER',
    'PRICE_AMOUNT_FRACTION', 'CURRENCY_CODE', 'CURRENCY_SYMBOL', 'PRICE_PER_DAY',
    'PRICE_PER_WEEK', 'PRICE_PER_MONTH', 'PRICE_PER_YEAR', 'SUBSCRIPTION_PERIOD', 'OFFER_PRICE',
    'OFFER_PERIOD', 'OFFER_NUMBER_OF_PERIOD', 'OFFER_PRICE_PER_DAY', 'OFFER_PRICE_PER_WEEK',
    'OFFER_PRICE_PER_MONTH', 'OFFER_PRICE_PER_YEAR', 'PERCENT', 'TIMER', 'VALUE', 'PROD_TITLE',
    'PROD_PRICE', 'PROD_PRICE_PER_DAY', 'PROD_PRICE_PER_WEEK', 'PROD_PRICE_PER_MONTH',
    'PROD_PRICE_PER_YEAR', 'OFFER_BILLING_PERIOD', 'OFFER_FULL_DURATION',
})
TAG_NAME_RE = re.compile(r'[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*')
TAG_VALUE_TYPES = ('string',)
# App-set variables ("Set by the app"): the marker, the types it takes and the On app value
# trigger. Kept identical to flowkit's.
APP_SET_KEY = 'appSet'
APP_SET_VALUE_TYPES = ('string', 'number', 'boolean')
APP_VALUE_TRIGGER = 'app-value'


# The same whitespace as JavaScript String.trim() in the publish rule.
_JS_TRIM_WHITESPACE = ('\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005'
                       '\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff')


def is_app_set(v):
    """`appSet: true` on a string, number or boolean, or a string with the legacy custom tag
    field `external: true`: both are app-set."""
    if not isinstance(v, dict):
        return False
    if v.get(APP_SET_KEY) is True:
        return v.get('valueType') in APP_SET_VALUE_TYPES
    return v.get('external') is True and v.get('valueType') == 'string'


def is_text_tag(v):
    """An app-set string: a custom tag in text, which the SDK tag resolver can fill by name."""
    return is_app_set(v) and v.get('valueType') == 'string'


LEAVING_ACTIONS = ('navigate', 'navigateNext', 'navigateBack', 'closeFlow')


def _holds_leaving_action(o):
    """True when an action list or interaction holds a leaving action at any depth."""
    if isinstance(o, dict):
        return (o.get('type') in LEAVING_ACTIONS
                or any(_holds_leaving_action(v) for v in o.values()))
    if isinstance(o, list):
        return any(_holds_leaving_action(v) for v in o)
    return False


def app_value_only_way_on(screen, components):
    """True when a screen's On app value routes lead on and nothing else on it does.

    Elements of a reusable component the screen's hierarchy uses count as the screen's own.
    Kept identical to flowkit's."""
    maps = [((screen.get('elements') or {}).get('map') or {})]
    stack = [(screen.get('elements') or {}).get('hierarchy') or {}]
    while stack:
        node = stack.pop()
        if not isinstance(node, dict):
            continue
        if node.get('id') in components:
            maps.append(((components[node['id']] or {}).get('map') or {}))
        stack.extend(node.get('children') or [])
    routes, others = [], []
    for m in maps:
        for e in m.values():
            for it in (e.get('interactions') or []) if isinstance(e, dict) else []:
                if isinstance(it, dict):
                    (routes if it.get('trigger') == APP_VALUE_TRIGGER else others).append(it)
    return _holds_leaving_action(routes) and not _holds_leaving_action(others)


def tag_name_issue(name):
    if not name:
        return 'empty'
    if not (isinstance(name, str) and TAG_NAME_RE.fullmatch(name)):
        return 'invalid'
    upper = name.upper()
    if upper in RESERVED_TAG_NAMES or upper.startswith('TIMER_'):
        return 'reserved'
    return None


# Required payload fields per action type, read off the transform service's own error
# messages in the transformer's source rather than from the schema, which is looser than the
# service on every row. `invalid_action_payload` is one code covering all of them.
#   (action type) -> (dotted required field, human description)
ACTION_REQUIRED = {
    'navigate': ('screen', 'a target screen id'),
    'openUrl': ('url', 'a URL value'),
    'selectProduct': ('element', 'a target element id'),
    'custom': ('id', 'a payload.id value'),
}

# `navigate.payload.transition`, from the published schema's `$defs/ScreenTransition`.
TRANSITION_KEYS = {
    'none': {'type'},
    'push': {'type', 'direction', 'easing', 'duration', 'delay'},
    'slideIn': {'type', 'direction', 'easing', 'duration', 'delay'},
    'slideOut': {'type', 'direction', 'easing', 'duration', 'delay'},
    'fadeThrough': {'type', 'easing', 'duration', 'delay'},
}
TRANSITION_DIRECTIONS = {'left', 'right', 'up', 'down'}
TRANSITION_EASINGS = {'linear', 'ease-in', 'ease-out', 'ease-in-out', 'ease-out-bounce'}


def transition_problem(t):
    """What is wrong with a `transition` value, or None. `validate` passes all of these."""
    if not isinstance(t, dict) or t.get('type') not in TRANSITION_KEYS:
        return f'type must be one of {sorted(TRANSITION_KEYS)}'
    want = TRANSITION_KEYS[t['type']]
    if set(t) != want:
        return f'{t["type"]} takes exactly {sorted(want)}'
    if 'direction' in want and t['direction'] not in TRANSITION_DIRECTIONS:
        return f'direction must be one of {sorted(TRANSITION_DIRECTIONS)}'
    if 'easing' in want and t['easing'] not in TRANSITION_EASINGS:
        return f'easing must be one of {sorted(TRANSITION_EASINGS)}'
    for key in ('duration', 'delay'):
        if key in want and (type(t[key]) is not int or not 0 <= t[key] <= 5000):
            return f'{key} must be whole ms, 0-5000'
    return None


# A Show / Hide `payload.animation`, read the way the transformer reads it.
ELEMENT_ANIMATION_TYPES = {'none', 'fade', 'rise', 'pop'}
ELEMENT_EASINGS = {'linear', 'ease-in', 'ease-out', 'ease-in-out'}


def element_animation_problem(a):
    """What is wrong with a Show / Hide `animation` value, or None."""
    def ms(v):
        return type(v) is int and 0 <= v <= 60000
    if not isinstance(a, dict) or a.get('type') not in ELEMENT_ANIMATION_TYPES:
        return f'type must be one of {sorted(ELEMENT_ANIMATION_TYPES)}'
    if not ms(a.get('delay', 0)):
        return 'delay must be whole ms, 0-60000'
    # The published schema requires `duration` and `easing` on every type, `none` included;
    # `flows config validate` refuses one without them.
    if not ms(a.get('duration')):
        return 'duration must be whole ms, 0-60000 (`none` needs one too)'
    if a.get('easing') not in ELEMENT_EASINGS:
        return f'easing must be one of {sorted(ELEMENT_EASINGS)} (`none` needs one too)'
    dist = a.get('distance', 32)
    if isinstance(dist, bool) or not isinstance(dist, (int, float)) or not 1 <= dist <= 200:
        return 'distance must be a number of pt, 1-200'
    sc = a.get('scale', 0.8)
    if isinstance(sc, bool) or not isinstance(sc, (int, float)) or not 0.1 <= sc <= 0.99:
        return 'scale must be a number from 0.1 to 0.99'
    return None



# An element's own looping `props.animation`, by type: the keys each one takes besides `type`
# and the four timing keys. Read the way the transformer reads it: an unknown type or a
# malformed one publishes and plays nothing.
LOOP_TIMING_KEYS = {'duration', 'delayBetweenLoops', 'showAfterDelay', 'easing'}
LOOP_ANIMATION_KEYS = {
    'pulse': {'scaleAmount'},
    'wave-fill': {'scaleAmount', 'waveSize', 'waveColor'},
    'wave-outline': {'scaleAmount', 'waveSize', 'waveColor'},
    'glow': {'glowColor', 'glowSize'},
    'shake': {'distance'},
    'wiggle': {'angle'},
    'bounce': {'distance'},
    'breathe': {'fadeAmount'},
    'color-shift': {'shiftColor'},
    'border-flash': {'flashColor', 'flashWidth'},
    'shimmer': {'shimmerColor', 'shimmerSize', 'shimmerAngle'},
}
LOOP_OPTIONAL_KEYS = {'pulse': {'shadowColor', 'shadowSize'},
                      'wave-fill': {'pulseScaleAmount'}, 'wave-outline': {'pulseScaleAmount'}}
LOOP_EASINGS = ELEMENT_EASINGS | {'ease-out-elastic', 'ease-out-bounce'}
_LOOP_CUBIC = re.compile(r'^cubic-bezier\(-?(?:\d+\.?\d*|\.\d+)(?:, -?(?:\d+\.?\d*|\.\d+)){3}\)$')


def loop_animation_problem(a):
    """What is wrong with an element's own `animation` value, or None."""
    if not isinstance(a, dict) or a.get('type') not in LOOP_ANIMATION_KEYS:
        return f'type must be one of {sorted(LOOP_ANIMATION_KEYS)}'
    kind = a['type']
    need = LOOP_ANIMATION_KEYS[kind] | LOOP_TIMING_KEYS
    have = set(a) - {'type'}
    if need - have:
        return f'{kind} is missing {sorted(need - have)}'
    if have - need - LOOP_OPTIONAL_KEYS.get(kind, set()):
        return f'{kind} takes no {sorted(have - need - LOOP_OPTIONAL_KEYS.get(kind, set()))}'
    e = a['easing']
    if e not in LOOP_EASINGS and not (isinstance(e, str) and _LOOP_CUBIC.match(e)):
        return f'easing must be one of {sorted(LOOP_EASINGS)} or a cubic-bezier(...)'
    for k, v in a.items():
        if k in ('type', 'easing') or k.endswith('Color'):
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return f'{k} must be a number'
        if k != 'shimmerAngle' and v < 0 and kind != 'pulse':
            return f'{k} must not be below 0'
        if k in ('fadeAmount', 'shimmerSize') and v > 100:
            return f'{k} is a 0-100 percentage'
    return None


def solid_fill_color(fill):
    """The one colour of a fill made of exactly one colour layer, else None."""
    layers = fill if isinstance(fill, list) else [fill] if isinstance(fill, dict) else []
    if len(layers) != 1 or not isinstance(layers[0], dict):
        return None
    if 'hex' in layers[0]:
        return layers[0]
    return layers[0].get('color') if layers[0].get('type') == 'color' else None

def _iter_dicts(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _iter_dicts(v)
    elif isinstance(o, list):
        for v in o:
            yield from _iter_dicts(v)


# The builder's default text styles: a flow with no `theme.typography` key has them, and the
# publish adds the ones it links.
BUILDER_DEFAULT_TEXT_STYLES = frozenset(
    {'h1', 'h2', 'h3', 'button-label', 'body', 'caption', 'small-label'})


def walk(o, fn):
    if isinstance(o, dict):
        fn(o)
        for v in o.values():
            walk(v, fn)
    elif isinstance(o, list):
        for v in o:
            walk(v, fn)


def _first_in_layer_order(screen, ids):
    """The id among `ids` that comes first in a depth-first walk of the screen's hierarchy; an
    id the hierarchy does not hold comes after every one it does, in the given order. Publishing
    orders a product group's cards this way to pick the one that starts selected."""
    order, stack = {}, list(reversed(((screen.get('elements') or {}).get('hierarchy') or {})
                                     .get('children') or []))
    while stack:
        node = stack.pop()
        if not isinstance(node, dict):
            continue
        order.setdefault(node.get('id'), len(order))
        stack.extend(reversed(node.get('children') or []))
    return min(ids, key=lambda i: (order.get(i, len(order)), ids.index(i)))

# ---- colour shape. Every property the schema types as `Color`, by name. ------------------
# Read off the published schema's `$ref: Color` sites: text/icon/loader/old-price `color`,
# `border.color`, a fill layer's and a gradient stop's `color`, rich-text `attrs.color`,
# shadow/animation colours, dots, the sheet overlay, the input buttons and the stepper's
# buttons and signs. A key-name walk
# over an element reaches `propsByState` and rich-text spans too, which a props-path walk
# would miss.
ICOLOR_KEYS = frozenset({'color', 'activeColor', 'shadowColor', 'overlayColor',
                         'clearButtonColor', 'passwordIconColor', 'waveColor', 'glowColor',
                         'shiftColor', 'flashColor', 'shimmerColor', 'buttonColor', 'iconColor'})


def iter_elements(d):
    """(where, element id, element) for every element on every screen and in every component."""
    for s in d.get('screens') or []:
        for k, e in ((s.get('elements') or {}).get('map') or {}).items():
            yield s.get('id'), k, e
    for cid, c in (d.get('components') or {}).items():
        for k, e in ((c or {}).get('map') or {}).items():
            yield f'component {cid}', k, e


def iter_color_values(o, path=''):
    """(dotted key path, value) for every value held under an `Color` key, at any depth."""
    if isinstance(o, dict):
        for k, v in o.items():
            p = f'{path}.{k}' if path else k
            if k in ICOLOR_KEYS:
                yield p, v
            yield from iter_color_values(v, p)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from iter_color_values(v, f'{path}[{i}]')


def icolor_problem(v):
    """None when `v` is a valid `Color`, else what is wrong with it, in words an author can act on."""
    if isinstance(v, dict):
        t = v.get('type')
        if t == 'hex' and isinstance(v.get('hex'), str):
            return None
        if t == 'color-style' and isinstance(v.get('colorId'), str) and v['colorId'].strip():
            return None
        if t is None and 'id' in v:
            return (f'{json.dumps(v)} is a theme colour entry, not a reference to one — write '
                    f'{{"type": "color-style", "colorId": {json.dumps(v["id"])}}}')
        if t == 'color' and isinstance(v.get('color'), dict):
            return (f'{json.dumps(v)} is a fill layer, which belongs only inside `fill` — use '
                    f'the colour inside it, {json.dumps(v["color"])}')
        if t == 'hex':
            return f'{json.dumps(v)} has no string `hex`'
        if t == 'color-style':
            return f'{json.dumps(v)} has no `colorId`'
        if t == 'gradient':
            return ('a gradient, which only a `text` element\'s own `color` and a `border`\'s '
                    '`color` take; this position takes one colour (a rich-text span, an old price, '
                    'a number wheel and a loader too). For an accent word in a gradient, make it '
                    'its own `text`')
    return f'{json.dumps(v)} is not a colour object'


def gradient_paint_kind(etype, key):
    """The two places a gradient is a colour, in an element's props or a state override: a `text`
    element's own `color` ('text'), and any element's `border.color` ('border'). None elsewhere."""
    if etype == 'text' and re.fullmatch(r'props\.color|propsByState\.[^.]+\.color', key):
        return 'text'
    if re.fullmatch(r'props\.border\.color|propsByState\.[^.]+\.border\.color', key):
        return 'border'
    return None


# The hex forms publishing reads: 3, 4, 6 or 8 digits, the `#` optional.
SDK_HEX = re.compile(r'#?(?:[0-9A-Fa-f]{3,4}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})')
PAINT_GRADIENT_KEYS, PAINT_STOP_KEYS = {'type', 'stops', 'angle'}, {'color', 'position'}


def paint_gradient_problem(v, styles=None):
    """None when a text's or a border's gradient colour is drawn, else why not. Publishing draws
    it only when `angle` is a number and every stop has a numeric `position` and a colour of the
    right shape, and then only the stops whose colour it can read: a hex, or a theme colour
    (`styles`: id -> theme entry) that is one solid colour in each appearance. Otherwise it warns
    text_gradient_not_drawn (the text has no colour of its own) or border_gradient_not_drawn (the
    element has no border). A malformed colour inside a stop is reported by the colour-shape
    check as well."""
    stops = v.get('stops')
    if not isinstance(stops, list) or not stops:
        return 'has no stops'
    if not isinstance(v.get('angle'), (int, float)) or isinstance(v.get('angle'), bool):
        return f'needs a numeric `angle`, not {json.dumps(v.get("angle"))}'
    for i, st in enumerate(stops):
        if not isinstance(st, dict) or not isinstance(st.get('color'), dict):
            return f'stop {i} has no `color`'
        pos = st.get('position')
        if not isinstance(pos, (int, float)) or isinstance(pos, bool):
            return f'stop {i} needs a numeric `position`, not {json.dumps(pos)}'
        problem = stop_color_shape_problem(st['color'])
        if problem:
            return f'stop {i} {problem}'
    if styles is None:
        return None

    def readable(c):
        if c.get('type') == 'hex':
            return isinstance(c.get('hex'), str) and SDK_HEX.fullmatch(c['hex']) is not None
        if c.get('type') == 'color-style':
            return c.get('colorId') in styles and solid_style_hexes(styles[c['colorId']]) is not None
        return False
    if not any(readable(st['color']) for st in stops):
        return ('has no stop colour publishing can read: a stop takes a #RRGGBB hex or a theme '
                'colour that is one solid colour in each appearance')
    return None


def stop_color_shape_problem(c):
    """Why publishing refuses a gradient stop's colour as a shape, which drops the whole gradient,
    else None: a hex needs a string `hex` and a numeric `opacity` or none; a theme colour a string
    `colorId`; nothing else is a stop colour."""
    t = c.get('type')
    if t == 'hex':
        if not isinstance(c.get('hex'), str):
            return 'has a hex colour with no string `hex`'
        op = c.get('opacity', 0)
        if not isinstance(op, (int, float)) or isinstance(op, bool):
            return f'has an `opacity` that is not a number: {json.dumps(c.get("opacity"))}'
        return None
    if t == 'color-style':
        return None if isinstance(c.get('colorId'), str) else 'has a theme colour with no `colorId`'
    return f'has a colour that is not a hex or a theme colour: {json.dumps(c)}'


def paint_gradient_extras(v):
    """Keys the schema refuses on a text or border gradient or its stops (all closed objects)."""
    out = sorted(set(v) - PAINT_GRADIENT_KEYS)
    for i, st in enumerate(v.get('stops') if isinstance(v.get('stops'), list) else []):
        if isinstance(st, dict):
            out += [f'stops[{i}].{k}' for k in sorted(set(st) - PAINT_STOP_KEYS)]
    return out


def text_stop_alpha(c):
    """True when a stop colour asks for transparency, which a text gradient does not draw: an
    `opacity` under 100 (publishing reads it as a 0-100 percentage) or an 8-digit hex's alpha."""
    if not isinstance(c, dict) or c.get('type') != 'hex':
        return False
    op = c.get('opacity')
    if isinstance(op, (int, float)) and not isinstance(op, bool) and op < 100:
        return True
    h = c.get('hex')
    return isinstance(h, str) and len(h.lstrip('#')) == 8 and h.lstrip('#')[6:].upper() != 'FF'


MEDIA_FADE_EDGES = ('top', 'bottom', 'left', 'right')


def media_fade_problem(v):
    """None when an image's or a video's `fade` is one the schema accepts, else why not."""
    if not isinstance(v, dict):
        return f'is {json.dumps(v)}, not an object'
    extra = sorted(set(v) - {'edge', 'length'})
    if extra:
        return f'has keys the schema refuses: {extra}'
    if v.get('edge') not in MEDIA_FADE_EDGES:
        return f'has edge {json.dumps(v.get("edge"))}, not one of {list(MEDIA_FADE_EDGES)}'
    n = v.get('length')
    if isinstance(n, bool) or not isinstance(n, (int, float)) or not 1 <= n <= 100:
        return f'has length {json.dumps(n)}, not a percent from 1 to 100'
    return None


# ---- colour resolution, for the legibility check. See MIN_LEGIBLE_CONTRAST above. --------

def as_alpha(op):
    """An `opacity` field to 0..1. Real exports write BOTH scales — `{"opacity": 20}` meaning
    20% and `{"opacity": 1}` meaning fully opaque — which is why this cannot just divide."""
    if not isinstance(op, (int, float)) or isinstance(op, bool):
        return 1.0
    return max(0.0, min(1.0, op / 100.0 if op > 1 else float(op)))

def style_side(t, variant):
    """The value a theme colour shows in one appearance. A missing side falls back to the other
    one, in both directions — that is the runtime's behaviour, and it is the mechanism behind a
    half-finished dark palette rendering light text on a light background."""
    other = 'dark' if variant == 'light' else 'light'
    v = t.get(variant)
    return v if v is not None else t.get(other)


def style_layers(v):
    """A theme colour's value as fill layers: the `{hex, opacity}` object form is one solid
    layer, the array form is a layer stack (solid, gradient, image, video). None if neither."""
    if isinstance(v, dict) and isinstance(v.get('hex'), str):
        return [{'type': 'color', 'color': {'type': 'hex', **v}}]
    if isinstance(v, list):
        return v
    return None


def is_single_solid(t):
    """True when both appearances of a theme colour are one solid layer — the only kind of style
    that behaves as a plain colour in every position."""
    for variant in ('light', 'dark'):
        layers = style_layers(style_side(t, variant))
        if not (layers and len(layers) == 1 and isinstance(layers[0], dict)
                and layers[0].get('type') == 'color'
                and isinstance(layers[0].get('color'), dict)
                and layers[0]['color'].get('type') == 'hex'):
            return False
    return True


def _solid_value(v):
    """One appearance's single colour as the service's `#RRGGBBAA`: None when the value is absent
    or its hex does not parse, False when it is not one colour (several layers, a gradient,
    media). A `{hex, opacity}` value and a one-layer solid stack both count."""
    if v is None:
        return None
    if isinstance(v, list):
        if not (len(v) == 1 and isinstance(v[0], dict) and v[0].get('type') == 'color'
                and isinstance(v[0].get('color'), dict) and v[0]['color'].get('type') == 'hex'):
            return False
        v = v[0]['color']
    if not (isinstance(v, dict) and isinstance(v.get('hex'), str)):
        return False
    got = parse_hex(v['hex'])
    if got is None:
        return None
    op = v.get('opacity')
    op = 100 if not isinstance(op, (int, float)) or isinstance(op, bool) else min(max(op, 0), 100)
    alpha = round(round(got[1] * 255) * op / 100)
    return '#%02X%02X%02X%02X' % (*got[0], alpha)


def solid_style_hexes(t):
    """(light, dark) `#RRGGBBAA` of a theme colour that is one solid colour in both appearances,
    else None. The transform service's rule for a colour in a gradient stop or a shimmer: a side
    that is absent or unreadable takes the other side's colour; a side that is not one colour
    makes the style unusable there."""
    out = []
    for variant, other in (('light', 'dark'), ('dark', 'light')):
        own = _solid_value(t.get(variant))
        hexval = _solid_value(t.get(other)) if own is None else own
        if not hexval:
            return None
        out.append(hexval)
    return tuple(out)


def blend_solids(layers):
    """Source-over composite of a stack's SOLID layers, bottom to top -> ((r, g, b), alpha).

    This is what text and an input's text get from a layered style: gradient, image and video
    layers contribute no paint at all. A stack with no solid layer blends to alpha 0 —
    transparent text, which the service accepts without a word.
    """
    r = g = b = a = 0.0
    for layer in layers or []:
        if not (isinstance(layer, dict) and layer.get('type') == 'color'
                and isinstance(layer.get('color'), dict) and layer['color'].get('type') == 'hex'):
            continue
        got = parse_hex(layer['color'].get('hex'))
        if got is None:
            continue
        rgb, hex_a = got
        op = hex_a * as_alpha(layer['color'].get('opacity'))
        r, g, b = (c * op + prev * (1 - op) for c, prev in zip(rgb, (r, g, b)))
        a = op + a * (1 - op)
    if a == 0:
        return (0, 0, 0), 0.0
    return tuple(round(c / a) for c in (r, g, b)), a


def palette(d, variant, role='text'):
    """theme colour id -> (hex, alpha) for one appearance variant.

    The alpha is the TOKEN's: `vpn-timer-draft`'s `clr_2MZWrBUc` is `#FFFFFF` at opacity 20, a
    scrim, and reading only the hex turns it into an opaque white card.

    A layered style resolves differently by ROLE, because the service resolves it differently.
    As a text colour it is the blend of its solid layers (`blend_solids`). As a background it
    resolves only when every layer is a solid; a gradient, image or video in the stack makes it
    unresolvable, and unresolvable means skip (see MIN_OPAQUE_ALPHA).
    """
    out = {}
    for t in (d.get('theme') or {}).get('colors') or []:
        if not isinstance(t, dict) or not isinstance(t.get('id'), str):
            continue
        v = style_side(t, variant)
        if isinstance(v, dict) and isinstance(v.get('hex'), str):
            out[t['id']] = (v['hex'], as_alpha(v.get('opacity')))
        elif isinstance(v, list):
            if role == 'bg' and not all(isinstance(x, dict) and x.get('type') == 'color'
                                        for x in v):
                continue
            rgb, a = blend_solids(v)
            out[t['id']] = ('#%02X%02X%02X' % rgb, a)
    return out

def parse_hex(v):
    """`#rgb`, `#rrggbb` or `#rrggbbaa` -> ((r, g, b), alpha). None if it is not one of those."""
    if not isinstance(v, str):
        return None
    s = v.strip().lstrip('#')
    if len(s) == 3:
        s = ''.join(c * 2 for c in s)
    if len(s) not in (6, 8):
        return None
    try:
        rgb = (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        a = int(s[6:8], 16) / 255 if len(s) == 8 else 1.0
    except ValueError:
        return None
    return rgb, a

def resolve_color(c, pal):
    """An `Color` -> ((r, g, b), alpha), or None when it is not a resolvable solid colour.

    Alpha multiplies three independent sources — an 8-digit hex's own alpha, the referencing
    colour's `opacity`, and (for a token) the token's `opacity`. All three occur in the corpus.
    """
    if not isinstance(c, dict):
        return None
    ref_a = as_alpha(c.get('opacity'))
    if c.get('type') == 'hex':
        got, tok_a = parse_hex(c.get('hex')), 1.0
    elif c.get('type') == 'color-style':
        entry = pal.get(c.get('colorId'))
        if entry is None:
            return None
        got, tok_a = parse_hex(entry[0]), entry[1]
    else:
        return None
    if got is None:
        return None
    rgb, hex_a = got
    return rgb, max(0.0, min(1.0, ref_a * hex_a * tok_a))

def solid_fill(fill):
    """The `Color` inside a solid fill, taking the v9 object and the v10 one-layer array alike.

    A multi-layer array is deliberately unresolvable: what it composites to over an image or a
    gradient is not one colour, so the legibility check skips it rather than guess.
    """
    if isinstance(fill, list):
        if len(fill) != 1:
            return None
        fill = fill[0]
    if isinstance(fill, dict) and fill.get('type') == 'color' and isinstance(fill.get('color'), dict):
        return fill['color']
    return None

def gradient_stops(fill):
    """Every `Color` in a gradient fill, taking the v9 object and the v10 one-layer array alike.

    Same one-layer rule as `solid_fill`, and for the same reason.
    """
    if isinstance(fill, list):
        if len(fill) != 1:
            return None
        fill = fill[0]
    if not (isinstance(fill, dict) and fill.get('type') == 'gradient'):
        return None
    stops = fill.get('stops')
    if not (isinstance(stops, list) and stops):
        return None
    out = [st.get('color') for st in stops if isinstance(st, dict) and isinstance(st.get('color'), dict)]
    return out or None

def rule_fill_translucent(fill, pal):
    """True when every layer of a fill is a colour or gradient that resolves and none of them is
    fully opaque. An image, a video or a colour that does not resolve counts as opaque: unknown
    means skip, never report."""
    if not (isinstance(fill, list) and fill):
        return False
    for layer in fill:
        if not isinstance(layer, dict):
            return False
        if layer.get('type') == 'color':
            got = resolve_color(layer.get('color'), pal)
            if not got or got[1] >= 0.999:
                return False
        elif layer.get('type') == 'gradient':
            stops = [st.get('color') for st in layer.get('stops') or [] if isinstance(st, dict)]
            got = [resolve_color(c, pal) for c in stops]
            if not got or any(g is None for g in got) or all(g[1] >= 0.999 for g in got):
                return False
        else:
            return False
    return True


def fill_backgrounds(fill, pal):
    """The opaque background colour(s) a fill establishes -> tuple of rgb, or None for none.

    A solid gives one. A GRADIENT gives one per stop and the caller takes the worst contrast
    across them, because text that vanishes over one end of a gradient is text that vanishes.
    Resolving a gradient at all is what this function exists for: without it the walk falls
    through to the screen fill and calls black text on a bright foil button near-black-on-black,
    a false positive that pushes authors to change a correct design to route around it.

    A translucent component makes the whole fill unresolvable, the same rule solids follow: what
    shows through is the designer's scrim, not something this can compute. That applies per stop,
    and it is not hypothetical -- a real export gradient runs one stop at opacity 100 and the
    next at 26.
    """
    solid = solid_fill(fill)
    if solid is not None:
        got = resolve_color(solid, pal)
        return (got[0],) if got and got[1] >= MIN_OPAQUE_ALPHA else None
    stops = gradient_stops(fill)
    if not stops:
        return None
    out = []
    for c in stops:
        got = resolve_color(c, pal)
        if not got or got[1] < MIN_OPAQUE_ALPHA:
            return None
        out.append(got[0])
    return tuple(out)

def fill_below(fill, pal, under):
    """What an element's fill leaves under its children, given what is under the element.

    `under` and the result are a tuple of rgb (as `fill_backgrounds` returns) or None for UNKNOWN.
    No fill, or one that paints nothing, keeps `under`. An opaque solid or gradient replaces it. A
    translucent SOLID is flattened onto `under` when that is known. Anything else -- an image or a
    video layer, several layers, a translucent gradient (a fade), a theme style holding a gradient,
    a colour that does not resolve -- paints something this cannot compute, so the result is
    UNKNOWN and every text below it is skipped. Falling through to the background further up is
    the wrong answer: it calls white text over a gradient footer, a fade or a photo white on the
    white page.
    """
    layers = fill if isinstance(fill, list) else [fill] if isinstance(fill, dict) and fill else []
    if not layers or all(isinstance(l, dict) and l.get('type') == 'gradient' and not l.get('stops')
                         for l in layers):
        return under
    own = fill_backgrounds(fill, pal)
    if own:
        return own
    solid = solid_fill(fill)
    got = resolve_color(solid, pal) if solid is not None else None
    if got and under:
        return tuple(composite(got[0], got[1], b) for b in under)
    return None

def _digits_only(content):
    """True when every locale of a text is `timer_*` tokens and separators only -- a timer's own
    digits, with no word in them."""
    tokens, words = [], []

    def grab(o):
        if isinstance(o, dict):
            if o.get('type') == 'token':
                tokens.append(str((o.get('attrs') or {}).get('token', '')))
            elif o.get('type') == 'variable':
                words.append('x')
            elif isinstance(o.get('text'), str):
                words.append(o['text'])
            for k, v in o.items():
                if k not in ('attrs', 'text', 'type') and not k.startswith('_'):
                    grab(v)
        elif isinstance(o, list):
            for v in o:
                grab(v)
    if isinstance(content, str):                  # a catalog template's bare string
        words.append(content)
    grab(content)
    return (bool(tokens) and all(t.startswith('timer_') for t in tokens)
            and not any(ch.isalnum() for w in words for ch in w))

def luminance(rgb):
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b

def contrast(a, b):
    """WCAG 2.x contrast ratio between two opaque colours (>= 1.0)."""
    hi, lo = luminance(a), luminance(b)
    if lo > hi:
        hi, lo = lo, hi
    return (hi + 0.05) / (lo + 0.05)

def composite(rgb, alpha, bg):
    """A translucent foreground flattened onto an opaque background."""
    return tuple(round(f * alpha + b * (1 - alpha)) for f, b in zip(rgb, bg))

def iter_visible_text(d):
    """Yield (screen_id, element_id, locale, text) for every visible string in the config.

    Only the `text` key of a rich-text span is collected, never every string in the subtree: a
    rich-text node carries 'paragraph' and 'text' as TYPE names, and grabbing those turns every
    node into prose. A `variable` node contributes nothing, which is the point — copy that binds
    its price has no literal to find.
    """
    for s in d.get('screens', []):
        for eid, e in s.get('elements', {}).get('map', {}).items():
            content = (e.get('props') or {}).get('content')
            if isinstance(content, str):          # catalog templates use a bare string
                yield s.get('id'), eid, None, content
                continue
            if not isinstance(content, dict):
                continue
            values = content.get('values') if content.get('_localizable') else {None: content}
            for locale, value in (values or {}).items():
                if isinstance(value, str):        # a plain value, stored as the entry's string
                    if value.strip():
                        yield s.get('id'), eid, locale, value.strip()
                    continue
                chars = []

                def grab(o):
                    if isinstance(o, dict):
                        if isinstance(o.get('text'), str):
                            chars.append(o['text'])
                        for v in o.values():
                            grab(v)
                    elif isinstance(o, list):
                        for v in o:
                            grab(v)

                grab(value)
                joined = ' '.join(chars).strip()
                if joined:
                    yield s.get('id'), eid, locale, joined

def iter_bound_images(d):
    """Every `Image` in the document that is actually bound to an asset, both shapes.

    An asset binds two different ways and a check that knows only one sees half the document:
    an `image` ELEMENT wraps its value in a per-locale `values` map, while a background FILL
    carries the same `Image` flat inside a `{type: "image", image: {...}}` layer. The fill walk
    is recursive on purpose -- a fill sits on a screen, on any stack, and inside `propsByState`.

    Keyed on the fill layer's own `type`, never on the presence of a `url`. That predicate is
    what lets the walk cover the WHOLE document rather than `screens` alone -- which it has to,
    because an element inside `components` carries fills like any other -- without reporting
    `_meta.fonts[].url`, which is a url and is not an image.

    Publishing fills a missing preview from the same URL in the same image entry. A distinct
    preview stays. Only the checker's view gets the shared preview, never the draft.
    """
    declared = [l.get('id') for l in _loc.locales(d) if isinstance(l, dict)]
    default = _loc.default_locale(d)
    order = [default] + [code for code in declared if code != default]
    for s in d.get('screens', []):
        for el in (s.get('elements', {}).get('map', {}) or {}).values():
            if el.get('type') != 'image':
                continue
            content = (el.get('props') or {}).get('image')
            if not isinstance(content, dict):
                continue
            vals = content.get('values') if content.get('_localizable') else {None: content}
            bound = {code: entry for code, entry in (vals or {}).items()
                     if isinstance(entry, dict) and isinstance(entry.get('url'), str)}
            previews = {}
            for code in order:
                if not isinstance(code, str):
                    continue
                entry = bound.get(code, {})
                preview = entry.get('previewValue')
                if isinstance(preview, str) and preview.strip():
                    previews.setdefault(entry['url'], preview)
            for code, entry in bound.items():
                if entry['url'] in previews and not entry.get('previewValue'):
                    entry = {**entry, 'previewValue': previews[entry['url']]}
                yield (f"{el.get('id')}[{code}]" if code else str(el.get('id'))), entry

    def fills(node, where):
        if isinstance(node, dict):
            if node.get('type') == 'image' and isinstance(node.get('image'), dict):
                img = node['image']
                if isinstance(img.get('url'), str):
                    yield f'{where} fill', img
            for k, v in node.items():
                yield from fills(v, node.get('id') or where)
        elif isinstance(node, list):
            for v in node:
                yield from fills(v, where)
    yield from fills(d, 'screen')

def unwrap(d):
    """`config get`/`config update` return an ENVELOPE ({config, remote_configs, status,
    updated_at}) and every check reads a bare config. Matches `diff-config.py`, which already
    takes either form; without it an envelope died on `KeyError: 'theme'` — a traceback that
    reads like a corrupt document rather than like the wrong argument."""
    if isinstance(d, dict) and 'screens' not in d and isinstance(d.get('config'), dict):
        return d['config']
    return d

def _plain(v):
    """Visible characters of a text value, for labels."""
    if isinstance(v, str):
        return v
    out = []

    def grab(o):
        if isinstance(o, dict):
            if isinstance(o.get('text'), str):
                out.append(o['text'])
            for x in o.values():
                grab(x)
        elif isinstance(o, list):
            for x in o:
                grab(x)
    grab(v)
    return ''.join(out)


def catalog_findings(raw):
    """The localization catalog's own invariants, read off the STORED document.

    Every localizable value lives in `localization.content` and each field holds a `{_lid}`
    ref, so the failures are new ones: a ref that names no entry, an entry of the wrong kind,
    an inline value left behind by a graft, a value keyed by a locale nobody declared. None of
    them is visible in a render, and `validate` names only the first error of the stage that failed.
    """
    bad, warn = [], []
    lz = raw.get('localization')
    if not isinstance(lz, dict):
        where = 'top-level `locales`/`defaultLocale`' if ('locales' in raw or 'defaultLocale'
                                                         in raw) else 'no `localization`'
        v = raw.get('schemaVersion')
        route = ('run `localization.py catalog` over it'
                 if isinstance(v, int) and not isinstance(v, bool) and v >= _loc.MIN_SOURCE_VERSION else
                 f'it is schemaVersion {v!r}, so have the user open the flow in the Flow Builder '
                 f'and save it, then fetch it again')
        # Keyed on the version. A document whose number predates the catalog (013) is in the
        # format its version declares: the builder migrates it on load, `flows config validate`
        # returns valid and it publishes -- the stored `onboarding-custom-actions.json` (v10) is
        # one. Only its EDITING needs the conversion first. A document that claims 13, or no
        # number, and still carries inline values is the defect.
        if isinstance(v, int) and not isinstance(v, bool) and v < _loc.CATALOG_VERSION:
            warn.append(f'pre-catalog document (schemaVersion {v}, {where}, inline localizable '
                        f'values): valid as it is, but convert it before you edit it — {route}')
            return bad, warn
        bad.append(f'pre-catalog document ({where}, inline localizable values) stamped '
                   f'schemaVersion {v!r}: the catalog that version declares is missing, so the '
                   f'transform service reads it only as a legacy document (a '
                   f'`legacy_localization_format` warning). Convert it before you edit or save '
                   f'it: {route}')
        return bad, warn

    # 13 is a stored flow that the builder has not saved with the screen name rules yet: it
    # repairs the names on load, as `localization.py catalog` does.
    # Above 14 is a builder newer than this skill: the transform service answers it valid, with
    # `schema_not_checked` at `/schemaVersion`, and keeps the number.
    v = raw.get('schemaVersion')
    if isinstance(v, int) and not isinstance(v, bool) and v > _loc.SCHEMA_VERSION:
        warn.append(f'schemaVersion {v} is newer than {_loc.SCHEMA_VERSION}, the version this skill '
                    f'knows: keep the number as you read it. `flows config validate` answers '
                    f'`schema_not_checked` for it and does not check the schema, so check what you '
                    f'changed in a render')
    elif v not in (_loc.CATALOG_VERSION, _loc.SCHEMA_VERSION):
        bad.append(f'schemaVersion is {v!r} on a catalogued document — '
                   f'it must be the number {_loc.SCHEMA_VERSION}. A lower number makes the builder '
                   f're-run migrations over shapes it has already produced')
    # The top-level `locales`/`defaultLocale` are legacy fields the transform service does not read
    # on a catalogued document. `config update` echoes them back itself as `locales: []` and the
    # catalog's default, so that shape is every saved document, not a defect. A top-level copy
    # that says something the catalog does not is one: a locale written there is read by nothing.
    lz_ = raw.get('localization') if isinstance(raw.get('localization'), dict) else {}
    if raw.get('locales') not in (None, []):
        bad.append('top-level `locales` beside `localization` carries entries, and nothing reads '
                   'it — locales live under `localization.locales` only. Move any locale you '
                   'meant to add there and empty the top-level copy')
    if 'defaultLocale' in raw and raw['defaultLocale'] != lz_.get('defaultLocale'):
        bad.append(f'top-level `defaultLocale` is {raw["defaultLocale"]!r} but '
                   f'`localization.defaultLocale` is {lz_.get("defaultLocale")!r} — only the '
                   f'latter is read. Set the default there')

    locs = [l for l in (lz.get('locales') or []) if isinstance(l, dict)]
    ids = [l.get('id') for l in locs if isinstance(l.get('id'), str)]
    id_by_code = {l.get('code'): l.get('id') for l in locs}
    dflt = lz.get('defaultLocale')
    content = lz.get('content') if isinstance(lz.get('content'), dict) else {}
    if not isinstance(lz.get('content'), dict):
        bad.append('`localization.content` is missing or not an object')
    if not isinstance(dflt, str) or (ids and dflt not in ids):
        hint = (f" — {dflt!r} is the CODE of locale {id_by_code[dflt]!r}; defaultLocale takes "
                f"the id" if dflt in id_by_code and id_by_code[dflt] != dflt else '')
        bad.append(f'localization.defaultLocale is {dflt!r}, which is not one of the declared '
                   f'locale ids ({", ".join(ids) or "none"}){hint} — the flow will not publish, '
                   f'and every translation is compared against a locale that does not exist')

    inline, dangling, wrong_kind, used = [], [], [], {}
    custom_text = set()
    for where, kind, holder, key in _loc.iter_fields(raw):
        v = holder[key]
        # Only the custom element's Payload fields use the key 'value' here.
        is_fixed_value = key == 'value'
        if _loc.is_inline(v):
            if not is_fixed_value:  # Custom Data checks give the correct catalog_data() command.
                inline.append(f'{where}.{key}')
            continue
        if isinstance(v, dict) and v.get('type') == 'switch' and kind != 'rich-text':
            bad.append(f'{where}.{key}: a conditional switch on a {kind} field — only text '
                       f'content can be conditional')
        for lid in _loc.refs_in(v):
            e = content.get(lid)
            if not isinstance(e, dict):
                dangling.append(f'{where}.{key} -> {lid}')
                continue
            if not is_fixed_value or holder.get('includeInLocalizations') is True:
                used.setdefault(lid, []).append(f'{where}.{key}')
                if is_fixed_value and kind == 'rich-string' and e.get('kind') == kind:
                    custom_text.add(lid)
            if e.get('kind') != kind:
                wrong_kind.append(f'{lid} is {e.get("kind")!r}, used as {kind} at {where}.{key}')
            elif key == 'url':
                # An Open URL address: a string, or text / variable / token nodes. Paragraphs are
                # legal in other rich-string entries and refused here (invalid_localization_entry).
                for loc, val in (e.get('values') or {}).items():
                    if not _is_url_value(val):
                        bad.append(f'catalog entry {lid}[{loc}] ({where}.{key}) is not an '
                                   f'address: a url is a string or a list of text, variable and '
                                   f'token nodes, never paragraphs')
    if inline:
        bad.append(f'{len(inline)} localizable value(s) still inline in a catalogued document '
                   f'({", ".join(inline[:4])}{", …" if len(inline) > 4 else ""}) — a fragment '
                   f'was grafted without cataloguing it. Run `localization.py catalog` over the '
                   f'document; it moves them and leaves every existing ref alone')
    if dangling:
        bad.append(f'{len(dangling)} ref(s) naming no catalog entry '
                   f'({", ".join(dangling[:4])}{", …" if len(dangling) > 4 else ""}) — the field '
                   f'renders nothing. An entry was dropped, or a ref was copied from another flow '
                   f'without its entry')
    if wrong_kind:
        bad.append('catalog entry kind does not match the field: ' + '; '.join(wrong_kind[:4]))

    stray, code_keyed = {}, {}
    for lid, e in content.items():
        if not isinstance(e, dict):
            bad.append(f'catalog entry {lid} is not an object')
            continue
        kind, vals = e.get('kind'), e.get('values')
        if kind not in _loc.KINDS:
            bad.append(f'catalog entry {lid} has kind {kind!r}; the kinds are '
                       f'{", ".join(_loc.KINDS)}')
            continue
        if not isinstance(vals, dict):
            bad.append(f'catalog entry {lid} has no `values` object')
            continue
        for loc, val in vals.items():
            if isinstance(val, dict) and val.get('type') == 'switch':
                bad.append(f'catalog entry {lid}[{loc}] holds a whole switch — the switch stays '
                           f'on the property and each branch gets its own entry')
            elif not _loc.is_value_of_kind(kind, val):
                bad.append(f'catalog entry {lid}[{loc}] is a {type(val).__name__}, not a '
                           f'{kind} value')
            if ids and loc not in ids:
                if loc in id_by_code:
                    code_keyed.setdefault(loc, []).append(lid)
                else:
                    stray.setdefault(loc, []).append(lid)
    for code, lids in code_keyed.items():
        bad.append(f'{len(lids)} catalog value(s) keyed by the locale CODE {code!r}; `values` '
                   f'is keyed by the locale ID {id_by_code[code]!r}, so nothing renders them. '
                   f'Re-key them')
    if stray:
        warn.append(f"catalog value(s) for {', '.join(sorted(stray))} on "
                    f"{sum(len(v) for v in stray.values())} entr(ies), but "
                    f"{'none of them is' if len(stray) > 1 else 'it is not'} a declared locale "
                    f"id — nothing renders them. If this run wrote them, declare the locale and "
                    f"translate what adding it implies; if they were already in the fetched "
                    f"config, they are usually half a locale someone started, so do not fix them: "
                    f"name both exits (finish the locale or delete the values) and ask")

    # Translation parity, per ENTRY. A missing value is not a defect in this format: it falls
    # back to the default locale, which is also why nobody may copy the default into other
    # locales to fill the gap. So an untranslated field is a WARNING (it shows default-language
    # text), and the errors are the shapes that break: a translation whose variable nodes differ
    # from the default loses its price. Every branch of a conditional text is its own entry, so
    # parity is per branch without any extra machinery.
    others = [i for i in ids if i != dflt]
    untranslated = {}
    tag_ids = {v['id'] for v in raw.get('variables') or []
               if is_text_tag(v) and v.get('id')}
    per_locale_tags = set()
    copies, copied_bytes = {}, 0
    shared_preview = different_preview = False
    for lid in used:
        e = content.get(lid) or {}
        vals, kind = e.get('values') or {}, e.get('kind')
        src = vals.get(dflt)
        if kind in ('image', 'video'):
            key = 'url' if kind == 'image' else 'videoUrl'
            asset = src.get(key) if isinstance(src, dict) else None
            if not asset and any(isinstance(vals.get(l), dict) and vals[l].get(key)
                                 for l in others):
                warn.append(f'catalog entry {lid} ({used[lid][0]}) has its {kind} only under '
                            f'{", ".join(l for l in others if isinstance(vals.get(l), dict) and vals[l].get(key))}'
                            f', not under {dflt} — every locale without its own value falls back '
                            f'to {dflt}, so those locales show an empty {kind}. Bind the asset '
                            f'under {dflt} (flowkit.image(..., locale=<default locale>))')
            if not asset:
                continue
            same = {l: vals[l] for l in others
                    if isinstance(vals.get(l), dict) and vals[l].get(key) == asset}
            # An image borrows the first preview for its URL, default first, then declared order.
            preview = src.get('previewValue') or ''
            if kind == 'image' and not preview:
                preview = next((v['previewValue'] for v in same.values() if v.get('previewValue')), '')
                shared_preview |= bool(preview)
            for loc, v in same.items():
                copies[loc] = copies.get(loc, 0) + 1
                inline = v.get('previewValue') or ''
                if kind == 'image' and inline in ('', preview):
                    continue  # publishing omits this copy
                if isinstance(inline, str):
                    copied_bytes += len(inline)
                different_preview |= inline != preview or v.get('previewUrl') != src.get('previewUrl')
            continue
        if _loc.is_empty(kind, src):
            if any(not _loc.is_empty(kind, vals.get(l)) for l in others):
                warn.append(f'catalog entry {lid} ({used[lid][0]}) has no {dflt} value but has '
                            f'translations — the default locale is the fallback for every '
                            f'other one, so a missing default leaves those locales nothing to '
                            f'fall back to')
            continue
        label = _plain(src)[:40]
        src_vars = _var_ids(src)
        for loc in others:
            v = vals.get(loc)
            if lid in custom_text:
                if not _loc.has_custom_element_value(kind, v, translation=True):
                    untranslated.setdefault(loc, []).append(label)
                elif Counter(_var_ids(v)) != Counter(src_vars):
                    bad.append(f'{used[lid][0]}: custom element Text in locale {loc}: variable nodes '
                               f'differ from {dflt} — keep the same variable tokens when translating')
            elif _loc.is_empty(kind, v):
                untranslated.setdefault(loc, []).append(label)
            elif Counter(_var_ids(v)) != Counter(src_vars):
                # Order is free: each variable node resolves from its own id, so a translation
                # may put the price and the period in its own word order. A custom tag may
                # differ per locale, or be left out of one: each string's fallback comes from
                # its own tag, and publishing checks no variable parity across locales. A price
                # or any other variable may not be missing or added.
                shape = lambda ids: Counter(i for i in ids if i not in tag_ids)
                if shape(_var_ids(v)) == shape(src_vars):
                    per_locale_tags.update(i for i in _var_ids(v) + src_vars if i in tag_ids)
                    continue
                bad.append(f'locale {loc}: variable nodes differ from {dflt} on {label!r} '
                           f'({lid}) — a translated block must be a structural copy, or the '
                           f'locale loses its price')
    if per_locale_tags:
        names = sorted((v.get('name') or v['id']) for v in raw.get('variables') or []
                       if isinstance(v, dict) and v.get('id') in per_locale_tags)
        warn.append(f'custom tags differ between locales ({", ".join(names)}): this publishes, and '
                    f'each locale shows only the tags in its own text, each with its own fallback; '
                    f'if a translation lost a tag, put it back. The app must pass the value '
                    f'under every one of these names, or those locales show the fallback')
    for loc, labels in untranslated.items():
        warn.append(f'locale {loc}: {len(labels)} field(s) untranslated, so they show the {dflt} '
                    f'text ({", ".join(repr(x) for x in labels[:3])}{", …" if len(labels) > 3 else ""}). '
                    f'If this run is adding {loc}, translate them; never copy the {dflt} value in '
                    f'to fill the gap')
    if copies:
        n = sum(copies.values())
        weight = (f', about {copied_bytes // 1024} KB of extra preview data in the published config'
                  if copied_bytes >= 1024 else '')
        advice = (f'Some copies have a different preview. Removing them switches those locales '
                  f'to the {dflt} preview. Report them and ask first.' if different_preview else
                  'Keep a per-locale media value only where that locale gets a DIFFERENT file. '
                  'If this run wrote the copies, delete them. If they came with the fetched '
                  'config, report them and ask.')
        if shared_preview:
            advice = f'Before removing copies, keep the shared preview under {dflt}. ' + advice
        warn.append(
            f'{n} image/video value(s) in {len(copies)} non-default locale(s) '
            f'({", ".join(sorted(copies))}) repeat the {dflt} asset{weight} — a locale with no '
            f'media value already shows the {dflt} file. Each copy keeps the old file if you '
            f'replace only the {dflt} file. {advice}')
    return bad, warn


DATA_VALUE_TYPES = ('text', 'number', 'boolean', 'image')
DATA_DIRECTIONS = ('toView', 'toVariable', 'both')
DATA_ENTRY_KINDS = {'text': 'rich-string', 'image': 'image'}
_DATA_FIELD_KEYS = {'id', 'name', 'valueType', 'value', 'includeInLocalizations'}
_DATA_ROW_KEYS = {'id', 'fieldName', 'variableId', 'direction'}


def _data_name_issue(name):
    if not isinstance(name, str):
        return 'not a string'
    if not name:
        return 'empty'
    if name != name.strip(_JS_TRIM_WHITESPACE):
        return 'padded with spaces'
    return None


def _is_data_text(v):
    """A Text field value: plain text, or text and variable nodes — never paragraphs or marks."""
    def node(n):
        if not isinstance(n, dict):
            return False
        if n.get('type') == 'text':
            return isinstance(n.get('text'), str)
        if n.get('type') == 'variable':
            attrs = n.get('attrs')
            return isinstance(attrs, dict) and isinstance(attrs.get('variableId'), str)
        return False
    return isinstance(v, str) or (isinstance(v, list) and all(node(n) for n in v))


def reads_of(raw):
    """The Element, Product and System variables a `toView` row of `raw` can bind, with the
    value type the view reads."""
    return custom_element_rows.bindable_reads(raw, sorted(PRODUCT_FIELDS))


def custom_element_data_findings(raw, where, eid, props, in_component, bad, screens=(),
                                 warn=None):
    """The publish rules of one custom element's Data (`fixedValues`, `variableRows`); see
    custom-elements.md. `screens` are the screens the element shows on. Returns True when the
    element has a row its message writes."""
    warn = [] if warn is None else warn
    content = ((raw.get('localization') or {}).get('content')) or {}
    dflt = (raw.get('localization') or {}).get('defaultLocale')
    variables = {v.get('id'): v for v in raw.get('variables') or [] if isinstance(v, dict)}
    fields, rows = props.get('fixedValues'), props.get('variableRows')
    here = f'{where}: custom element {eid}'
    for key, val in (('fixedValues', fields), ('variableRows', rows)):
        if key in props and not isinstance(val, list):
            bad.append(f'{here}: {key} is a list, not {type(val).__name__}')
    names = set()
    for i, f in enumerate(fields if isinstance(fields, list) else []):
        at = f'{here} fixedValues[{i}]'
        if not (isinstance(f, dict) and {'id', 'name', 'valueType', 'value'} <= set(f)
                and set(f) <= _DATA_FIELD_KEYS and isinstance(f.get('id'), str)):
            bad.append(f'{at} is not {{id, name, valueType, value[, includeInLocalizations]}} '
                       f'— the publish stops at the row')
            continue
        name, vt, val = f['name'], f['valueType'], f['value']
        issue = _data_name_issue(name)
        if issue:
            bad.append(f'{at}: field name {name!r} is {issue} — the publish stops')
            continue
        if name in names:
            bad.append(f'{at}: two fields are named {name!r} — a name is one key for the view '
                       f'across all value types, and the publish stops')
        names.add(name)
        if vt not in DATA_VALUE_TYPES:
            bad.append(f'{at}: valueType {vt!r} is not one of {", ".join(DATA_VALUE_TYPES)}')
            continue
        if 'includeInLocalizations' in f and (not isinstance(f['includeInLocalizations'], bool)
                                              or vt not in DATA_ENTRY_KINDS):
            bad.append(f'{at}: includeInLocalizations is a true or false on a Text or Image '
                       f'field only')
        if vt == 'number':
            if (isinstance(val, bool) or not isinstance(val, (int, float))
                    or val != val or val in (float('inf'), float('-inf'))):
                bad.append(f'{at}: a Number field holds a finite number, not {val!r}')
            continue
        if vt == 'boolean':
            if not isinstance(val, bool):
                bad.append(f'{at}: a Boolean field holds true or false, not {val!r}')
            continue
        kind = DATA_ENTRY_KINDS[vt]
        if not (isinstance(val, dict) and set(val) == {'_lid'} and isinstance(val['_lid'], str)):
            bad.append(f'{at}: a {vt} field value is a {{"_lid"}} ref to a {kind} catalog entry, '
                       f'not {json.dumps(val)[:60]} — build it with flowkit.data_field() and run '
                       f'flowkit.catalog_data() over the document')
            continue
        e = content.get(val['_lid'])
        if not isinstance(e, dict):
            bad.append(f'{at}: ref {val["_lid"]} names no catalog entry')
            continue
        if e.get('kind') != kind:
            bad.append(f'{at}: entry {val["_lid"]} is {e.get("kind")!r}; a {vt} field needs a '
                       f'{kind} entry')
            continue
        vals = e.get('values') if isinstance(e.get('values'), dict) else {}
        if not _loc.has_custom_element_value(kind, vals.get(dflt)):
            bad.append(f'{at}: field {name!r} has no {dflt!r} value — the default language is '
                       f'what every other language falls back to, and the publish stops')
        if vt == 'text' and not all(_is_data_text(v) for v in vals.values()):
            bad.append(f'{at}: entry {val["_lid"]} is not plain text with variable tokens — a '
                       f'Text field has no paragraphs, colour, font or link')
    reads, writes, sends = set(), set(), False
    for i, r in enumerate(rows if isinstance(rows, list) else []):
        at = f'{here} variableRows[{i}]'
        if not (isinstance(r, dict) and set(r) == _DATA_ROW_KEYS
                and isinstance(r.get('id'), str)):
            bad.append(f'{at} is not {{id, fieldName, variableId, direction}} — the publish '
                       f'stops at the row')
            continue
        fname, vid, way = r['fieldName'], r['variableId'], r['direction']
        if way not in DATA_DIRECTIONS:
            bad.append(f'{at}: direction {way!r} is not one of {", ".join(DATA_DIRECTIONS)}')
            continue
        issue = _data_name_issue(fname)
        if issue:
            bad.append(f'{at}: field name {fname!r} is {issue} — the publish stops')
            continue
        for seen, sides, what in ((reads, ('toView', 'both'), 'read'),
                                  (writes, ('toVariable', 'both'), 'written')):
            if way in sides:
                if fname in seen:
                    bad.append(f'{at}: field {fname!r} is {what} by two rows of the element — '
                               f'the publish stops')
                seen.add(fname)
        if way != 'toView':
            sends = True
            if in_component:
                bad.append(f'{at}: a row the view\'s message writes sits in a reusable component '
                           f'— the publish stops. Put the element on the screen')
        v = variables.get(vid) if isinstance(vid, str) else None
        if v is None:
            issue = (custom_element_rows.row_issue(vid, way, reads_of(raw), screens)
                     if isinstance(vid, str) else f'{vid!r} is no variable id')
            if issue:
                bad.append(f'{at}: {issue}. It is not declared in `variables`, and the publish '
                           f'stops')
            elif way == 'toView':
                untitled = custom_element_rows.untitled_options(raw, vid, screens)
                if untitled:
                    group = vid.rpartition('.selectedOptionTitle')[0]
                    warn.append(f'{at}: `{vid}` sends the selected option\'s Title, but option(s) '
                                f'{", ".join(map(repr, untitled))} of single choice group '
                                f'{group!r} have no Title (customTitle), so the view gets empty '
                                f'text when one is selected. It publishes. Set each option\'s '
                                f'Title: flowkit `selectable(..., custom_title=...)`')
        elif v.get('valueType') not in ('string', 'number', 'boolean'):
            bad.append(f'{at}: variable {v.get("name")!r} is a {v.get("valueType")}; a row takes '
                       f'a String, Number or Boolean')
        elif way != 'toView' and not is_app_set(v):
            bad.append(f'{at}: the view\'s message writes variable {v.get("name")!r}, which is '
                       f'not app-set — mark it "Set by the app" (appSet: true)')
    return sends


#: direction -> the builder's equation in its Variables section (the receiver on the left), and
#: the same row in words for the developer.
DATA_EQUATIONS = {
    'toView': ('`{f}` = `{v}`', 'your view reads `{f}`, which holds the flow\'s `{v}`'),
    'toVariable': ('`{v}` = `{f}`', 'your view sends `{f}`, and the flow keeps it in `{v}`'),
    'both': ('`{f}` <-> `{v}`', 'your view reads and sends `{f}`, which is the flow\'s `{v}`'),
}


def data_equations(raw):
    """One line per Variables row of every Type/ID box in `raw`, as the builder shows the row.
    The field and the variable are the two names the developer's code and the builder share, so
    the save reply prints these lines (SKILL.md, the save callout)."""
    names = {v.get('id'): v.get('name') or v.get('id')
             for v in raw.get('variables') or [] if isinstance(v, dict)}
    reads = reads_of(raw)
    holders = [(s.get('caption') or s.get('id'), s.get('elements') or {})
               for s in raw.get('screens') or [] if isinstance(s, dict)]
    holders += [(f'component {cid}', c or {}) for cid, c in (raw.get('components') or {}).items()
                if isinstance(c, dict)]
    out = []
    for where, content in holders:
        for e in (content.get('map') or {}).values():
            if not (isinstance(e, dict) and e.get('type') == 'custom-element'):
                continue
            pr = e.get('props') or {}
            rows = pr.get('variableRows')
            for r in rows if isinstance(rows, list) else []:
                if not (isinstance(r, dict) and r.get('direction') in DATA_EQUATIONS):
                    continue
                eq, words = DATA_EQUATIONS[r['direction']]
                f, v = r.get('fieldName'), names.get(r.get('variableId'), r.get('variableId'))
                kind = None if r.get('variableId') in names else reads.get(r.get('variableId'))
                if kind and r['direction'] == 'toView':
                    words = f'your view reads `{{f}}` as {kind}, which holds the flow\'s `{{v}}`'
                out.append(f'{where}, `{pr.get("customType")}`/`{pr.get("customElementId")}`: '
                           f'{eq.format(f=f, v=v)} ({words.format(f=f, v=v)})')
    return out


def _is_url_value(v):
    def node(n):
        if not isinstance(n, dict):
            return False
        t, attrs = n.get('type'), n.get('attrs')
        if t == 'text':
            return isinstance(n.get('text'), str)
        if t == 'variable':
            return isinstance(attrs, dict) and isinstance(attrs.get('variableId'), str)
        if t == 'token':
            return isinstance(attrs, dict) and isinstance(attrs.get('token'), str)
        return False
    return isinstance(v, str) or (isinstance(v, list) and all(node(n) for n in v))


def _var_ids(v):
    out = []

    def grab(o):
        if isinstance(o, dict):
            if o.get('type') == 'variable':
                attrs = o.get('attrs')
                var_id = attrs.get('variableId') if isinstance(attrs, dict) else None
                out.append(var_id if isinstance(var_id, str) else None)
            for x in o.values():
                grab(x)
        elif isinstance(o, list):
            for x in o:
                grab(x)
    grab(v)
    return out


def screen_ids(path):
    """The real screen ids of a document, or none if it cannot be read (its check reports that)."""
    try:
        doc = unwrap(json.load(open(path, encoding='utf-8')))
        return {s['id'] for s in doc.get('screens') or [] if isinstance(s, dict)
                and isinstance(s.get('id'), str)}
    except Exception:                             # noqa: BLE001 - the check itself reports it
        return set()


def unnamed_labels(screens, reserved=frozenset()):
    """Position -> message label of each screen with no `id`: `with no id (position N)`, with `*`
    added until it equals no real id of these screens and none in `reserved`."""
    screens = screens if isinstance(screens, list) else []
    real = {s['id'] for s in screens if isinstance(s, dict) and 'id' in s}
    out = {}
    for i, s in enumerate(screens):
        if isinstance(s, dict) and 'id' not in s:
            label = f'with no id (position {i + 1})'
            while label in real or label in reserved or label in out.values():
                label += '*'
            out[i] = label
    return out


def screen_name_findings(raw, bad, warn):
    """The screen name rules of schemaVersion 14 and later: the app opens a flow on a screen by its name, and
    a flow with `screenShownAction: true` sends the custom action `adapty_screen_shown` on each
    screen show. In a version 14 document a refused name or that id is an error, because the
    publish refuses it in any flow; below 14 the builder renames the screen on load and the publish
    keeps the author's action, so a warning. A `screenShownAction` that is not a boolean is an
    error: `flows config validate` refuses it."""
    if 'screenShownAction' in raw and not isinstance(raw['screenShownAction'], bool):
        bad.append(f'screenShownAction is {raw["screenShownAction"]!r}: it is true or false '
                   f'("Send screen shown events"), or left out; `flows config validate` refuses '
                   f'another value')
    screens = raw.get('screens') if isinstance(raw.get('screens'), list) else []
    _v = raw.get('schemaVersion')
    v14 = isinstance(_v, int) and not isinstance(_v, bool) and _v >= _loc.SCHEMA_VERSION
    why = {'empty': 'it has no name', 'too_long': f'it is longer than '
           f'{_loc.SCREEN_NAME_MAX_LENGTH} characters', 'emoji': 'it has an emoji',
           'invisible': 'it has an invisible, control or line-break character'}
    names, _ = _loc.repair_screen_names([s for s in screens if isinstance(s, dict)])
    for issue in _loc.screen_name_issues([s for s in screens if isinstance(s, dict)]):
        what = (f'the name {issue["name"]!r} is also screen {issue["duplicateOf"] + 1}\'s'
                if issue['problem'] == 'duplicate' else why[issue['problem']])
        if v14:
            bad.append(f'screen {issue["index"] + 1} ({issue["screenId"]}): {what}. Each screen '
                       f'needs a unique name of 1 to {_loc.SCREEN_NAME_MAX_LENGTH} characters with '
                       f'no emoji or invisible character; the publish refuses it '
                       f'({"duplicate" if issue["problem"] == "duplicate" else "invalid"}'
                       f'_screen_name)')
        else:
            warn.append(f'screen {issue["index"] + 1} ({issue["screenId"]}): {what}. The Flow '
                        f'Builder renames it to {names[issue["index"]]!r} when it opens the flow; '
                        f'name it yourself, because an app opens a flow on a screen by its name')
    reserved = []

    def take(o):
        if (o.get('type') == 'custom' and isinstance(o.get('payload'), dict)
                and o['payload'].get('id') == _loc.RESERVED_CUSTOM_ACTION_ID):
            reserved.append(o)
    walk([raw.get('screens'), raw.get('components')], take)
    for a in reserved:
        msg = (f'custom action {a.get("id")!r} uses the id {_loc.RESERVED_CUSTOM_ACTION_ID!r}: '
               f'the flow sends that id on each screen show when "Send screen shown events" is '
               f'on, so the app cannot tell a tap from a screen show. Give the action another id')
        (bad if v14 else warn).append(msg + (' (reserved_custom_action_id)' if v14 else ''))


def check(path, baseline_text=None, baseline_images=None, reserved=frozenset(), baseline_spans=None):
    raw = unwrap(json.load(open(path, encoding='utf-8')))
    bad, warn = catalog_findings(raw)
    # Every check below reads THIS: the same document with each `{_lid}` ref inlined, so a check
    # written against a localizable value sees its per-locale values. Read-only by construction.
    d = _loc.resolve(raw)
    els = lambda: ((s, e) for s in d.get('screens', [])
                   for e in s.get('elements', {}).get('map', {}).values())

    # Screen well-formedness. The screen is `{id, props, caption, elements: {map, hierarchy},
    # selectableGroups, products}` and the Flow Builder's screen schema requires `id`, `props` and
    # `elements` (`"props": {}` is valid). A fetched flow can arrive with a screen that has only
    # `id` and `elements`. Report each missing key here, then give the read view an empty
    # stand-in, so every check below reads the screen instead of crashing on it. A screen with no
    # `id` keeps its position (screens[0] is the entry, `navigateNext` goes to the next one) and
    # gets its message label as its id, made unlike every real id so that its findings never print
    # as another screen's. A navigate target resolves only to a real id: one that equals a label
    # stays dangling. `--baseline` lists a fetched flow's own as ALREADY IN, as for the element
    # keys below; for that, `reserved` holds the real ids of the baseline and of every document
    # checked against it, so each run gives a screen the same label and no label equals a real id
    # of another run. Position is no identity across two documents, so the main part never lists a
    # finding in an unnamed screen as ALREADY IN, apart from the screen's own missing-key error.
    real_sids = {s['id'] for s in d.get('screens') or [] if isinstance(s, dict) and 'id' in s}
    labels = unnamed_labels(d.get('screens'), reserved)
    unnamed = set(labels.values())
    for i, s in enumerate(d.get('screens') or []):
        if not isinstance(s, dict):
            continue
        miss = [k for k in ('id', 'props', 'elements') if k not in s]
        if isinstance(s.get('elements'), dict):
            miss += [f'elements.{k}' for k in ('map', 'hierarchy') if k not in s['elements']]
        if 'id' not in s:
            s['id'] = labels[i]
        if miss:
            bad.append(f'screen {s["id"]} missing required key(s) {miss} — the Flow Builder\'s '
                       f'screen schema requires each; `"props": {{}}` is valid')
        s.setdefault('props', {})
        if isinstance(s.setdefault('elements', {}), dict):
            s['elements'].setdefault('map', {})
            s['elements'].setdefault('hierarchy', {'id': 'root', 'children': []})

    screen_name_findings(raw, bad, warn)

    for s in d.get('screens', []):
        for k, e in s['elements']['map'].items():
            if k != e.get('id'):
                bad.append(f'map key {k} != element id {e.get("id")} — the Flow Builder and the '
                           f'publish rename one to the other, and the checks below resolve '
                           f'targets by key. Make them one: keep the id that actions and '
                           f'conditions name')
        ids, refs = set(s['elements']['map']), []
        def h(n):
            if n.get('id') != 'root' and n.get('type') != 'global':
                refs.append(n['id'])
            for c in n.get('children') or []:
                h(c)
        h(s['elements']['hierarchy'])
        miss = [r for r in refs if r not in ids]
        if miss:
            bad.append(f'screen {s["id"]}: hierarchy refs not in map: {miss}')

    # Components: hierarchy refs must resolve into the component's own map, but the
    # reverse does NOT hold — vpn-timer-draft's pb_GgGITFkb keeps a progress-bar-loader
    # in `map` that no hierarchy node references. Unreferenced entries are legal and must
    # never be pruned, so they are a warning, not an error.
    for cid, c in (d.get('components') or {}).items():
        crefs = []
        def ch(n):
            if n.get('id') != 'root':
                crefs.append(n['id'])
            for x in n.get('children') or []:
                ch(x)
        ch(c.get('hierarchy', {}))
        cmap = set(c.get('map', {}))
        unresolved = [r for r in crefs if r not in cmap]
        if unresolved:
            bad.append(f'component {cid}: hierarchy refs not in its map: {unresolved}')
        orphans = sorted(cmap - set(crefs))
        if orphans:
            warn.append(f'component {cid}: in map but not in hierarchy (legal — do not prune): {orphans}')

    # Element well-formedness, not just referential integrity. `states` may be absent: the
    # builder opens a screen element without it.
    for s in d.get('screens', []):
        for eid, e in s['elements']['map'].items():
            if 'id' not in e or 'type' not in e or 'props' not in e:
                miss = [k for k in ('id', 'type', 'props') if k not in e]
                bad.append(f'screen element {eid} missing required key(s) {miss}')

    sids = real_sids
    tg = []
    walk(d, lambda o: tg.append(o['screen'])
         if o.get('type') == 'screen' and isinstance(o.get('screen'), str) else None)
    dang = sorted({t for t in tg if t not in sids})
    if dang:
        bad.append(f'dangling navigate targets: {dang}')

    # A malformed transition passes `validate` and plays the default push on a device; on
    # `navigateBack` and `navigateNext` the key means nothing, so the wish is lost the same way.
    def check_transition(o):
        p = o.get('payload')
        if not isinstance(p, dict) or 'transition' not in p:
            return
        if o.get('type') == 'navigate':
            why = transition_problem(p['transition'])
            if why:
                bad.append(f'navigate to {p.get("screen")}: bad transition ({why}); '
                           f'the device would play the default push, and from On Appear it '
                           f'would move on at once instead of waiting')
        elif o.get('type') in ('navigateBack', 'navigateNext'):
            bad.append(f'{o["type"]} carries a transition, which only `navigate` reads: back '
                       f'reverses the arrival, and next needs an explicit `navigate`')
    walk(d, check_transition)

    # What runs after a purchase, a restore or a permission request lives in `payload.onResult`,
    # one action list per result (traps 16 and 28). The ways it goes wrong mirror the
    # transformer's own issues; only a malformed `onResult` or permission fails publish, the rest
    # compile and do the wrong thing.
    results_of = {'purchase': ('success', 'fail', 'userCanceled', 'pending'),
                  'restorePurchases': ('success', 'fail'),
                  'requestPermission': ('granted', 'denied', 'response')}
    leaving = ('navigate', 'navigateNext', 'navigateBack', 'closeFlow')

    def branches(a):
        p = a.get('payload') if isinstance(a.get('payload'), dict) else {}
        bodies = [c[1] for c in p.get('cases') or [] if isinstance(c, list) and len(c) == 2]
        bodies.append(p.get('default'))
        for b in bodies:
            b = b.get('value') if isinstance(b, dict) and b.get('type') == 'const' else b
            b = [b] if isinstance(b, dict) else b
            if isinstance(b, list):
                yield [x for x in b if isinstance(x, dict)]

    def is_web(a):
        return a.get('type') == 'purchase' and (a.get('payload') or {}).get('type') == 'web'

    def starts_store(a):
        if a.get('type') in results_of:
            return not is_web(a)
        return a.get('type') == 'conditional' and any(
            starts_store(x) for b in branches(a) for x in b)

    def leaves(a):
        if a.get('type') in leaving:
            return True
        return a.get('type') == 'conditional' and any(leaves(x) for b in branches(a) for x in b)

    def check_actions(actions, where, in_outcome):
        started = None
        for a in (x for x in actions if isinstance(x, dict)):
            t, p = a.get('type'), a.get('payload')
            name = f'{t} {a.get("id")!r}'
            if started and leaves(a):
                warn.append(f'{where}: {name} follows {started} in the same list, so it runs on '
                            f'the tap, before the answer (navigation_before_store_result). '
                            + ('Move it into `response` (trap 28)'
                               if started.startswith('requestPermission') else
                               'Move it into the outcome it belongs to, usually `success` '
                               '(trap 16)'))
            if in_outcome and t in results_of and starts_store(a):
                warn.append(f'{where}: {name} sits inside an outcome and chains a second system '
                            f'sheet onto the first answer (nested_store_operation); the '
                            f'builder does not allow it. Navigate to a screen with its own button')
            if t == 'requestPermission':
                perm = p.get('permission') if isinstance(p, dict) else None
                if perm not in PERMISSION_KINDS:
                    bad.append(f'{where}: {name} asks for {perm!r}; publish refuses a kind '
                               f'outside {", ".join(PERMISSION_KINDS)} '
                               f'(invalid_action_payload, trap 28)')
                    continue
                o = p.get('onResult') if isinstance(p.get('onResult'), dict) else {}
                if not o.get('response'):
                    if o.get('granted') or o.get('denied'):
                        warn.append(f'{where}: {name} has no `response` actions, so an answer '
                                    f'with no status (or a missing list) leaves the user on the '
                                    f'screen. Add `response`, usually navigateNext (trap 28)')
                    else:
                        warn.append(f'{where}: {name} has no actions after the response, so '
                                    f'the user stays on the screen after answering and the flow '
                                    f'asks again on every tap and every appearance. Add one, '
                                    f'usually navigateNext (trap 28)')
            if starts_store(a) and not started:
                started = name
            if t in results_of and isinstance(p, dict) and 'onResult' in p:
                o = p['onResult']
                if not isinstance(o, dict):
                    bad.append(f'{where}: {name} has an `onResult` that is not an object; publish '
                               f'refuses it')
                    continue
                if is_web(a):
                    if any(o.values()):
                        warn.append(f'{where}: {name} is a web purchase, whose outcomes never run '
                                    f'(ignored_web_purchase_outcomes) and which Flow Builder drops '
                                    f'on load. The checkout reports only whether it opened')
                    continue
                for key, lst in o.items():
                    if key not in results_of[t]:
                        warn.append(f'{where}: {name} has an outcome {key!r} it never reports '
                                    f'(ignored_unknown_outcome); Flow Builder drops it on load. '
                                    f'The results are {", ".join(results_of[t])}')
                    elif not isinstance(lst, list):
                        bad.append(f'{where}: {name} outcome {key!r} is not a list of actions; '
                                   f'publish refuses it')
                    else:
                        check_actions(lst, f'{where} → {key}', True)
            elif t == 'conditional':
                for b in branches(a):
                    check_actions(b, where, in_outcome)

    for s in d.get('screens', []):
        def find_interactions(o, eid=None, _s=s):
            if isinstance(o, dict):
                for it in o.get('interactions') or []:
                    if isinstance(it, dict) and isinstance(it.get('actions'), list):
                        check_actions(it['actions'], f'screen {_s.get("id")}: {eid or "screen"}',
                                      False)
                for k, v in o.items():
                    if k != 'interactions':
                        find_interactions(v, eid)
            elif isinstance(o, list):
                for v in o:
                    find_interactions(v, eid)
        for eid, e in ((s.get('elements') or {}).get('map') or {}).items():
            find_interactions(e, eid)
        find_interactions({k: v for k, v in s.items() if k != 'elements'})

    # A Show / Hide `payload.animation` the transformer cannot read is refused with
    # `invalid_action_payload`; one on an element it cannot animate plays at once, silently.
    def check_element_animation(o):
        p = o.get('payload')
        if not isinstance(p, dict) or 'animation' not in p:
            return
        if o.get('type') in ('showElement', 'hideElement'):
            why = element_animation_problem(p['animation'])
            if why:
                bad.append(f'{o["type"]} of {p.get("elements")}: bad animation ({why}); the '
                           f'transformer refuses it (invalid_action_payload)')
    walk(d, check_element_animation)

    # An element's own looping `animation` publishes whatever it holds (`flows config validate`
    # passes an unknown type), and the transformer skips what it cannot play, so each of these
    # is a warning: it publishes and nothing moves.
    theme_colors = {c.get('id'): c for c in ((d.get('theme') or {}).get('colors') or [])
                    if isinstance(c, dict)}
    for where, eid, e in iter_elements(d):
        props = e.get('props') or {}
        variants = [('', props)] + [(f' ({st})', v) for st, v in
                                    (e.get('propsByState') or {}).items() if isinstance(v, dict)]
        for state, pv in variants:
            a = pv.get('animation')
            if a is None:
                continue
            at = f'{where}/{eid}{state}'
            why = loop_animation_problem(a)
            if why:
                warn.append(f'{at}: its animation does not play ({why}); build it with '
                            f'flowkit.loop_animation()')
                continue
            kind = a['type']
            look = {**props, **pv}
            if kind == 'pulse' and ('shadowColor' in a or 'shadowSize' in a):
                warn.append(f'{at}: the pulse carries shadowColor/shadowSize, a halo only the '
                            f'builder canvas draws; the device scales the element alone. Drop '
                            f'them, or use glow or a wave for a halo')
            if kind.startswith('wave'):
                sizes = [(look.get(k) or {}).get('type') for k in ('width', 'height')]
                margin = look.get('margin') or {}
                if sizes != ['fixed', 'fixed'] or any(
                        v for v in margin.values() if isinstance(v, (int, float))):
                    warn.append(f'{at}: a {kind} plays only around a fixed width and height with '
                                f'no margin (this one is {sizes[0]} x {sizes[1]}); it publishes '
                                f'and never shows')
            if kind in ('color-shift', 'shimmer'):
                fill = look.get('fill')
                solid = solid_fill_color(fill)
                if solid is None and (kind == 'shimmer' or fill not in (None, [])):
                    warn.append(f'{at}: a {kind} needs one solid colour fill'
                                + (' or none' if kind == 'color-shift' else '')
                                + '; on this fill it publishes and never plays')
                elif kind == 'shimmer':
                    for what, col in (('fill', solid), ('shimmerColor', a.get('shimmerColor'))):
                        if not (isinstance(col, dict) and col.get('type') == 'color-style'):
                            continue
                        c = theme_colors.get(col.get('colorId'))
                        hexes = solid_style_hexes(c) if c else None
                        if c and (hexes is None or hexes[0] != hexes[1]):
                            warn.append(f'{at}: the shimmer\'s {what} is the theme colour '
                                        f'{col.get("colorId")!r}, which is not one solid colour '
                                        f'that is the same in light and dark mode, so the shimmer '
                                        f'is skipped; use a hex colour')
                            break

    def _moving(anim):
        return isinstance(anim, dict) and (anim.get('delay') or 0) + (
            0 if anim.get('type') == 'none' else anim.get('duration') or 0) > 0

    for s in d.get('screens', []):
        smap = s.get('elements', {}).get('map') or {}
        def _animated(o, out):
            if isinstance(o, dict):
                if o.get('type') in ('showElement', 'hideElement') and \
                        _moving((o.get('payload') or {}).get('animation')):
                    out += [t for t in (o['payload'].get('elements') or []) if isinstance(t, str)]
                for v in o.values():
                    _animated(v, out)
            elif isinstance(o, list):
                for v in o:
                    _animated(v, out)
            return out
        for t in sorted(set(_animated([e.get('interactions') for e in smap.values()], []))):
            if t not in smap:
                warn.append(f'screen {s["id"]}: an animated Show / Hide targets {t}, which is not '
                            f'on this screen, so it shows or hides at once with no animation')
            elif ((smap[t].get('props') or {}).get('visibility') or {}).get('type') == 'conditional':
                warn.append(f'screen {s["id"]}: {t} has a conditional visibility, so an animated '
                            f'Show / Hide on it plays at once with no animation')
        # An entrance starts hidden, and the builder canvas never plays On Appear: content that
        # enters this way leaves the editor showing an empty screen.
        entering = sorted({t for e in smap.values() for it in e.get('interactions') or []
                           if isinstance(it, dict) and it.get('trigger') == 'screen-appear'
                           for t in _animated(it.get('actions'), [])
                           if t in smap and ((smap[t].get('props') or {}).get('visibility')
                                             or {}).get('type') == 'hidden'})
        sub = {}
        def _ids(n, inside):
            if isinstance(n, dict):
                here = inside | ({n.get('id')} & set(entering))
                for x in here:
                    sub.setdefault(x, []).append(n.get('id'))
                for c in n.get('children') or []:
                    _ids(c, here)
        _ids(s.get('elements', {}).get('hierarchy') or {}, set())
        sells = [t for t in entering if any(
            (smap.get(i) or {}).get('type') == 'product'
            or any(isinstance(o, dict) and o.get('type') == 'purchase'
                   for o in _iter_dicts((smap.get(i) or {}).get('interactions') or []))
            for i in sub.get(t, [t]))]
        if len(entering) >= 3 or sells:
            warn.append(f'screen {s["id"]}: hidden until On Appear shows them: '
                        f'{", ".join(entering)}. The builder canvas and the preview never play '
                        f'On Appear and draw the screen without them'
                        f'{" (with no plan or buy button)" if sells else ""}, an empty '
                        f'skeleton the user takes for a broken screen. Keep the content visible '
                        f'and animate one or two accents, unless the user said yes to that cost')
    for cid, comp in (d.get('components') or {}).items():
        if any(isinstance(o, dict) and o.get('type') in ('showElement', 'hideElement')
               and _moving((o.get('payload') or {}).get('animation'))
               for o in _iter_dicts(comp)):
            warn.append(f'component {cid}: an animated Show / Hide inside a component plays at '
                        f'once with no animation; put the action on the screen')

    # An undeclared-but-bound product is a WARNING, not an error: the Flow Builder
    # mints the `flowProductId` and writes the declaration the first time someone opens the
    # flow, keeping the binding as written. An agent cannot author it (the id is a UUIDv5 over
    # an input the config does not contain), so a config an agent produced is EXPECTED to look
    # like this and calling it an error just teaches you to ignore findings.

    # Locale ids and codes. `values` everywhere are keyed by ID; the SDK matches on the CODE.
    declared = [l.get('id') for l in d.get('locales', []) if isinstance(l, dict) and l.get('id')]
    codes = [l.get('code') for l in d.get('locales', []) if isinstance(l, dict) and l.get('code')]

    # Answer collection reads on only from exactly {"collectAnswers": true}; the transform service
    # reads any other shape as off without a word, so a near miss collects nothing.
    an = d.get('analytics')
    if 'analytics' in d and not (isinstance(an, dict) and set(an) <= {'collectAnswers'}
                                 and isinstance(an.get('collectAnswers', False), bool)):
        warn.append(f'root analytics {json.dumps(an)} is read as OFF: answer collection takes '
                    f'exactly {{"collectAnswers": true}} (a boolean, no other key)')
    for where, owner in ([(f'screen {s.get("id")} group {g.get("id")}', g)
                          for s in d.get('screens') or [] if isinstance(s, dict)
                          for g in s.get('selectableGroups') or [] if isinstance(g, dict)]
                         + [(f'{w}/{k}', e.get('props') or {}) for w, k, e in iter_elements(d)
                            if e.get('type') == 'wheel-range-picker']):
        qa = owner.get('analytics')
        if qa is None:
            continue
        title = qa.get('title') if isinstance(qa, dict) else None
        if (not isinstance(qa, dict) or set(qa) - {'track', 'title'}
                or not isinstance(qa.get('track', True), bool)
                or (title is not None and not isinstance(title, str))):
            warn.append(f'{where}: analytics {json.dumps(qa)} is read as the defaults (collected, '
                        f'no title): it takes {{"track": <boolean>, "title": "<text>"}}')
        elif title is not None and (not title.strip() or title != title.strip()):
            warn.append(f'{where}: analytics title {json.dumps(title)} is empty or has a leading '
                        f'or trailing space: the schema check flags it and the answers report '
                        f'shows it trimmed (an empty one as the question id)')

    # A browser export carries top-level `status` and `id`; a stored fixture keeping them is
    # fine, but a FILE DELIVERABLE that ships status:"published" imports as live-looking content.
    # Prose alone does not stop it; agents run THIS check and quote its output faithfully, so the
    # warning is the mechanical slot the prose cannot be.
    if d.get('status') == 'published':
        warn.append("top-level status is 'published' — fine for a stored export; NEVER ship it in "
                    "a file deliverable, where it imports as live-looking content. Drop status/id "
                    "or set draft, say which you chose, and say the import must be pointed at the "
                    "flow the user means: the id names the flow the export came FROM")
    elif 'status' in d or 'id' in d:
        warn.append(f"top-level {'status' if 'status' in d else ''}"
                    f"{'+' if 'status' in d and 'id' in d else ''}{'id' if 'id' in d else ''} "
                    f"present — for a file deliverable, say whether you kept or dropped them, and "
                    f"that the import must be pointed at the flow the user means: the id names "
                    f"the flow the export came FROM")

    # `theme.colors` and `theme.typography` share ONE id namespace on the device. A collision
    # decodes as Swift `DecodingError.dataCorrupted ... "Duplicate Key"` and the flow fails to
    # open — while `validate`, the schema check and the render all pass it. Real exports
    # (sanitized and raw) have zero overlap, so a collision is an authoring mistake, typically a
    # `footer` colour plus a `footer` preset.
    theme = d.get('theme') or {}

    def _dups(seq):
        seq = [x for x in seq if x is not None]
        return sorted({x for x in seq if seq.count(x) > 1}, key=str)

    cids = [x.get('id') for x in (theme.get('colors') or []) if isinstance(x, dict)]
    tids = [x.get('id') for x in (theme.get('typography') or []) if isinstance(x, dict)]
    clash = sorted(set(cids) & set(tids))
    if clash:
        bad.append(f"theme id used by BOTH a colour and a typography preset: "
                   f"{', '.join(clash)} — the device decoder builds one keyed container from "
                   f"`theme` and throws DecodingError \"Duplicate Key\", so the flow will not "
                   f"open. No other gate catches this; rename one side")

    # A repeated id inside any id-keyed collection makes one entry unreachable however the
    # consumer decodes it, and where the consumer builds a dictionary it is the "Duplicate Key"
    # decode failure that took a flow down. Errors, because no real export contains one.
    meta = d.get('_meta') or {}
    icons = [i for i in (meta.get('icons') or []) if isinstance(i, dict)]
    for label, seq in (
            ('theme.colors id', cids),
            ('theme.typography id', tids),
            ('locales[].code', [l.get('code') for l in d.get('locales') or []]),
            ('locales[].id', [l.get('id') for l in d.get('locales') or []]),
            ('screens[].id', [x.get('id') for x in d.get('screens') or []]),
            ('variables[].id', [x.get('id') for x in d.get('variables') or []]),
            ('_meta.fonts[].id', [x.get('id') for x in (meta.get('fonts') or [])
                                  if isinstance(x, dict)]),
            ('_meta.icons name+weight', [(i.get('name'), i.get('weight')) for i in icons]),
    ):
        dupes = _dups(seq)
        if dupes:
            bad.append(f"{label} declared more than once: "
                       f"{', '.join(str(x) for x in dupes)}")

    # --- id hygiene ----------------------------------------------------------------------
    #
    # The transformer writes an element id into the generated runtime script with every
    # character outside `[A-Za-z0-9_$]` turned into `_`, so `el-hero` is fine on its own. Two
    # DIFFERENT ids that come out the same (`el-hero` and `el_hero`, on one screen or two) are
    # not: the publish refuses the flow with a script syntax error that names neither element.
    named = {}
    for s_ in d.get('screens') or []:
        for eid in (s_.get('elements') or {}).get('map', {}):
            named.setdefault(re.sub(r'[^A-Za-z0-9_$]', '_', str(eid)), set()).add(str(eid))
    clash = [sorted(v) for v in named.values() if len(v) > 1]
    if clash:
        bad.append("element ids that differ only in a character outside [A-Za-z0-9_$]: "
                   + '; '.join(' and '.join(c) for c in clash[:4])
                   + (', …' if len(clash) > 4 else '')
                   + " — the generated script writes both with `_` in that place, and the "
                     "publish refuses the flow with a script syntax error. Rename one of each")

    # One script per flow, so an id reused on a second screen collides in it — and it is the
    # same argument as every other duplicate above: a repeated id makes one entry unreachable
    # however the consumer decodes it. It also breaks this skill's own rewriters, which address
    # an element by id and nothing else. 0 of 12 real configs contain one.
    xs = {}
    for s_ in d.get('screens') or []:
        for eid in (s_.get('elements') or {}).get('map', {}):
            xs.setdefault(eid, []).append(s_['id'])
    shared = {k: v for k, v in xs.items() if len(v) > 1}
    if shared:
        bad.append("element id(s) used on more than one screen: "
                   + '; '.join(f'{k} on {", ".join(v)}' for k, v in sorted(shared.items())[:4])
                   + (', …' if len(shared) > 4 else '')
                   + " — one generated script per flow, so the second declaration collides "
                     "with the first. Give each element of the screen you added or rebuilt an id "
                     "the flow does not use yet, and move every reference to it (hierarchy, "
                     "show/hide actions) to the new id: a build script that numbers ids from 1 on "
                     "each run repeats ids the fetched flow already has — build it after "
                     "`flowkit.ids_after(<fetched config>)`, which makes every minted id miss "
                     "the live ones")

    # Inside ONE screen a map is keyed by id, so a second element with an id the screen already
    # holds does not sit beside the first — merging it into `map` replaces it, and the screen's
    # hierarchy is left pointing at that id twice. That is how adding an element with a minted id
    # silently rewrites an element someone else put there (an earlier run's additions use the
    # same default sequence), and nothing else notices: the overwritten element is still a valid
    # element, `diff-config.py` reports it as a change rather than a removal, and validate passes.
    # The repeated hierarchy reference is the trace it leaves. 0 of 12 real configs contain one.
    twice = []
    def _hier_ids(n, out):
        for c in n.get('children') or []:
            if isinstance(c, dict):
                out.append(c.get('id'))
                _hier_ids(c, out)
        return out
    containers = [(s_['id'], s_.get('elements') or {}) for s_ in d.get('screens') or []]
    containers += [(f'component {cid}', c or {}) for cid, c in (d.get('components') or {}).items()]
    for where, c in containers:
        ids = _hier_ids(c.get('hierarchy') or {}, [])
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup:
            twice.append(f"{where}: {', '.join(dup[:4])}{', …' if len(dup) > 4 else ''}")
    if twice:
        bad.append("element id(s) placed twice in one screen's hierarchy: " + '; '.join(twice[:4])
                   + " — the map holds ONE element per id, so a second element added with an id "
                     "the screen already had replaced the first. Restore it from the fetched "
                     "config and give the new element an id the flow does not use")

    # The same script surface, one tier weaker: these are the heads of `<customId>.value`,
    # `<groupId>.selectedOptionId` and custom variables, so a malformed one lands in the
    # generated script too. Corpus-clean (0 off-charset across group ids, customIds and
    # variable ids in all 12 configs) but with no reproduced failure behind it, so it warns.
    soft = []
    for s_ in d.get('screens') or []:
        for g in s_.get('selectableGroups') or []:
            if g.get('id') and not _ID_RE.fullmatch(str(g['id'])):
                soft.append(f"groupId {g['id']}")
        for eid, e in ((s_.get('elements') or {}).get('map') or {}).items():
            cid = (e.get('props') or {}).get('customId')
            if cid and not _ID_RE.fullmatch(str(cid)):
                soft.append(f"customId {cid} on {eid}")
    for v in d.get('variables') or []:
        vid = v.get('id')
        if vid and str(vid) not in device_locale.CODES and not _ID_RE.fullmatch(str(vid)):
            soft.append(f'variables[].id {vid}')
    if soft:
        warn.append(f"identifier(s) outside [A-Za-z0-9_]: {', '.join(soft[:4])}"
                    f"{', …' if len(soft) > 4 else ''} — these are the heads of "
                    f"`<customId>.value` / `<groupId>.selectedOptionId`, which the code "
                    f"generator emits into the runtime script. Rename before a condition or a "
                    f"price variable reads one")

    # Same NAME at two weights is legal as far as anything here can prove -- but no real export
    # does it (0 of 8), and if the consumer keys icons by name alone it is the theme bug again.
    name_dupes = _dups([i.get('name') for i in icons])
    if name_dupes and not _dups([(i.get('name'), i.get('weight')) for i in icons]):
        warn.append(f"_meta.icons repeats the name(s) {', '.join(name_dupes)} at different "
                    f"weights — legal-looking, but no real export does it and it collides if "
                    f"icons are keyed by name")

    for s_ in d.get('screens') or []:
        gd = _dups([g.get('id') for g in s_.get('selectableGroups') or []])
        if gd:
            bad.append(f"screen {s_['id']}: selectableGroups declares {', '.join(gd)} twice")
        for eid, e in (s_.get('elements') or {}).get('map', {}).items():
            sd = _dups([x.get('id') for x in e.get('states') or []])
            if sd:
                bad.append(f"{eid}: states declares {', '.join(sd)} twice")
            idd = _dups([x.get('id') for x in e.get('interactions') or []])
            if idd:
                bad.append(f"{eid}: interactions declares {', '.join(idd)} twice")
            aid = [a.get('id') for i in e.get('interactions') or []
                   for a in i.get('actions') or [] if a.get('id')]
            ad = _dups(aid)
            if ad:
                bad.append(f"{eid}: action id {', '.join(ad)} used twice")

    # A declaration is keyed on the whole binding, (id, offerId, billingPlanId), and separately on
    # flowProductId, as the transform service keys it (`duplicate_flow_product_meta`): the same
    # product with two offers, or with and without one, is two entries, not a duplicate.
    for sid, dec in (meta.get('screens') or {}).items():
        entries = (dec or {}).get('products') or []
        pd = _dups([(x.get('id'), x.get('offerId') or None, x.get('billingPlanId') or None)
                    for x in entries])
        if pd:
            bad.append(f"_meta.screens.{sid}.products declares "
                       + ', '.join('/'.join(str(p) for p in k if p) for k in pd) + " twice")
        fd = _dups([x.get('flowProductId') for x in entries if x.get('flowProductId')])
        if fd:
            bad.append(f"_meta.screens.{sid}.products declares flowProductId "
                       f"{', '.join(fd)} twice")
    # And once in the whole flow: the SDK keys a flow's products by flowProductId, so the same id
    # on two screens is refused at publish (`duplicate_flow_product_id`), the same product included.
    fp_screens = {}
    for sid, dec in (meta.get('screens') or {}).items():
        for fp in {x.get('flowProductId') for x in (dec or {}).get('products') or []
                   if isinstance(x, dict) and x.get('flowProductId')}:
            fp_screens.setdefault(fp, []).append(sid)
    for fp, sids in fp_screens.items():
        if len(sids) > 1:
            bad.append(f"flowProductId {fp} is declared on more than one screen "
                       f"({', '.join(sids)}) — publishing refuses it (duplicate_flow_product_id). "
                       f"Give each screen's entry its own id: flowkit.flow_product_id(screen_id, "
                       f"product_id)")

    # Images are invisible to the publish gate: `flows config validate` returns valid:true on an
    # empty values map, a numeric id and a missing id alike. The schema step catches the id
    # shapes but not an empty values map, which is a legal shape. So an empty hero publishes an
    # "Upload Image" checkerboard to real users, and this warning is the only mechanical slot
    # that sees it.
    empty_imgs, unstrung = [], []
    for _s, el in els():
        if el.get('type') != 'image':
            continue
        content = (el.get('props') or {}).get('image')
        if not isinstance(content, dict):
            continue
        vals = content.get('values') if content.get('_localizable') else {'_': content}
        if isinstance(vals, dict) and not vals:
            empty_imgs.append(el.get('id'))
        for code, entry in (vals or {}).items():
            if isinstance(entry, dict) and not isinstance(entry.get('id'), str):
                unstrung.append(f"{el.get('id')}[{code}]")
    if empty_imgs:
        warn.append(f"{len(empty_imgs)} image element(s) with an EMPTY values map "
                    f"({', '.join(str(i) for i in empty_imgs[:4])}"
                    f"{', …' if len(empty_imgs) > 4 else ''}) — they publish as an 'Upload Image' "
                    f"placeholder and no gate objects. Expected when no file exists: name each "
                    f"one in the handoff. If you WERE given the file, `flows media upload` it")
    if unstrung:
        warn.append(f"image asset id is missing or not a string on "
                    f"{', '.join(unstrung[:4])}{', …' if len(unstrung) > 4 else ''} — "
                    f"`flows media upload` prints a number, the schema wants a string")

    # `previewValue` is the base64 thumbnail the renderer paints WHILE the full asset downloads.
    # With the key absent the renderer has nothing to paint and substitutes a transparent 1x1, so
    # the screen shows a hole until the image arrives — seconds, on a slow connection. Every gate
    # is blind: `validate` returns valid:true either way, the schema declares the field optional,
    # and `config preview` renders a local file where there is no download to wait for.
    #
    # Reported only against a --baseline, and the reason is ownership rather than repairability.
    # An image this draft ADDED is one the agent bound: the value was in its hands a command ago,
    # or is a `flows config get` away in whatever flow already carries the asset. An image that
    # arrived WITH the config was bound by someone else, and adding a preview there means editing
    # their work -- a change to report and offer, not one to make on the way past. Repairable it
    # often is: because a config stores the whole Image, an asset bound anywhere carries its
    # preview there. What nothing recovers is a preview no binding ever had, since `preview_base64`
    # comes back from the upload alone and re-uploading mints a second asset rather than the value.
    #
    # KNOWN LIMITATION: with no --baseline this says nothing, and an authored flow has no baseline
    # to pass (`config get` 404s on a flow that was just created). Un-gating is not the fix: real
    # exports predate the field, and `flow-audit` runs this checker bare on fetched flows, so it
    # would blocker builder output. The authoring path is covered upstream instead -- `flowkit`'s
    # `image()`/`image_fill()` require `preview=`, so forgetting it is unrepresentable there.
    if baseline_images is not None:
        no_preview = []
        for label, entry in iter_bound_images(d):
            if isinstance(entry.get('previewValue'), str) and entry['previewValue'].strip():
                continue
            prior = baseline_images.get(entry['url'])
            if prior is False:          # inherited, and already missing its preview
                continue
            no_preview.append(label)
        if no_preview:
            warn.append(f"{len(no_preview)} image(s) bound with NO previewValue "
                        f"({', '.join(no_preview[:4])}{', …' if len(no_preview) > 4 else ''}) — "
                        f"they draw as a transparent 1x1 until the full asset downloads, and no "
                        f"gate sees it. Take it from the `flows media upload --json` that gave "
                        f"you the URL, or lift it out of a config that already binds the same "
                        f"asset (`flows config get`, then jq the previewValue beside that url); "
                        f"re-upload the file only if neither has it, and say so, because that "
                        f"mints a second asset. An empty lookup means whoever bound it dropped "
                        f"the field — not that the field is optional")

    # A `video` is the empty-image story one element type over: a clip file is uploaded with
    # `flows media upload-video` and bound, and with no file -- or a CLI with no such command --
    # the element stays unset and the upload is the user's, in the builder. Both publish-time
    # gates are blind here exactly as they are for images -- the real transform service
    # returns, for an unset `video`, `valid: true, issues: []` in the styled, the
    # empty-`values`-map and the bare forms alike -- so this warning is the only mechanical slot
    # that puts the upload in the handover. The transform service maps `video`, so unlike
    # `old-price` it does reach a device; the checkerboard is what real users would see.
    unset_vids, hug_vids = [], []
    for _s, el in els():
        if el.get('type') != 'video':
            continue
        pr = el.get('props') or {}
        src = pr.get('video')
        bound = bool(isinstance(pr.get('customMediaID'), str) and pr['customMediaID'].strip())
        if isinstance(src, dict):
            if src.get('_localizable'):
                bound = bound or bool(src.get('values'))
            else:
                bound = bound or bool(src.get('videoUrl'))
        if not bound:
            unset_vids.append(el.get('id'))
        if (pr.get('height') or {}).get('type') == 'hug':
            hug_vids.append(el.get('id'))
    if unset_vids:
        warn.append(f"{len(unset_vids)} video element(s) with NO source "
                    f"({', '.join(str(i) for i in unset_vids[:4])}"
                    f"{', …' if len(unset_vids) > 4 else ''}) — they publish as an 'Upload Video' "
                    f"placeholder and no gate objects. Given a clip file, upload it with "
                    f"`flows media upload-video` and bind it (media.md, Uploading a video). With "
                    f"no file, or a CLI with no such command, this is the expected shape, not a "
                    f"defect: tell the user to open the flow in the builder and upload each clip "
                    f"there, and name every one of these elements when you do")
    if hug_vids:
        hug_unset = [i for i in hug_vids if i in unset_vids]
        if hug_unset:
            warn.append(f"video element(s) with height: hug AND no source "
                        f"({', '.join(str(i) for i in hug_unset[:4])}"
                        f"{', …' if len(hug_unset) > 4 else ''}) — the placeholder draws "
                        f"an arbitrary 256pt, the renderer's default and no function of the clip "
                        f"nobody has uploaded yet, so the layout you previewed is not the one "
                        f"that ships and everything below it moves when the file lands. If you "
                        f"authored this element, give it a fixed height from the design")
        hug_bound = [i for i in hug_vids if i not in unset_vids]
        if hug_bound:
            warn.append(f"video element(s) with height: hug and a bound clip "
                        f"({', '.join(str(i) for i in hug_bound[:4])}"
                        f"{', …' if len(hug_bound) > 4 else ''}) — the drawn height then comes "
                        f"from the FILE rather than from the design, so replacing the clip with "
                        f"one of a different aspect silently re-flows this screen. (What a bound "
                        f"clip draws at hug was not measured, so this is the sizing model, not a "
                        f"render measurement.) Give it a fixed height from the design; if you "
                        f"FETCHED this config, report it rather than rewriting someone else's "
                        f"height silently")

    # Locale code SHAPE, separate from whether the code is declared. Casing is not checked: the
    # transformer writes every code out in one casing. A code outside the pattern it refuses.
    misshapen = [c for c in codes if not LOCALE_CODE.fullmatch(str(c))]
    if misshapen:
        bad.append(f"locale code(s) {', '.join(misshapen)} are not `language[-Script][-REGION]` "
                   f"(`en`, `pt-BR`, `zh-Hans`, `es-419`): the publish refuses them "
                   f"(`invalid_locale_code`)")

    # Stale sizing values persist through the editor and the transformer BELIEVES them:
    # hug carrying value -> min:<value> on device (team-diagnosed; content vanished at
    # 8008). Real exports carry small ones routinely (16 in one rendering fixture), so warning,
    # not error. fixed:0 kills the element on device.
    for s, e in els():
        for dim in ('width', 'height'):
            v = (e.get('props') or {}).get(dim)
            if isinstance(v, dict):
                if v.get('type') in ('hug', 'fill') and 'value' in v:
                    lvl = bad if v['value'] > 1000 else warn
                    lvl.append(f"{s['id']}/{e['id']}: {dim} is {v['type']} but carries a stale "
                               f"value {v['value']} — the transformer turns it into "
                               f"min:{v['value']} on device"
                               + (' (bigger than any screen: content will vanish)'
                                  if v['value'] > 1000 else ''))
                if v.get('type') == 'fixed' and not v.get('value'):
                    bad.append(f"{s['id']}/{e['id']}: {dim} fixed at {v.get('value')!r} — "
                               f"saves fine, kills the element on device")

    # The stretch-between-anchors pair: an absolute element anchored top AND bottom stretches to
    # its parent, and ONLY with height `auto`. Both halves are render failures on a timeline
    # rail and both read as "the line is too short", which is why they are mechanical: `fill`
    # with the anchors stops 2px before the next chip, and `auto` with no bottom anchor
    # collapses the rail and leaves 108px of white. Nothing else sees either one — the schema types
    # both heights as legal and `validate` has no opinion on layout. A `fixed` element anchored top
    # and bottom is the other way round: the transformer stretches only its wrapper and gives the
    # element no height for `auto`, so the element hugs its content.
    for s, e in els():
        p = (e.get('props') or {})
        pos, h = p.get('position'), p.get('height')
        if not isinstance(pos, dict) or not isinstance(h, dict):
            continue
        pinned = pos.get('top') is not None and pos.get('bottom') is not None
        anchored = pos.get('type') == 'absolute' and pinned
        if pos.get('type') == 'fixed' and pinned and h.get('type') == 'auto':
            warn.append(f"{s['id']}/{e['id']}: fixed and anchored top+bottom with height `auto` — "
                        f"a fixed element stretches only the box around it between the anchors, "
                        f"so `auto` keeps the element at its content's height at the top; "
                        f"a `fill` height fills that box, a shape no export shows yet, so check "
                        f"it on a device")
            continue
        if anchored and h.get('type') != 'auto':
            warn.append(f"{s['id']}/{e['id']}: absolute and anchored top+bottom, but height is "
                        f"{h.get('type')!r} — only `auto` stretches between the anchors; a fill "
                        f"height stops 2px short of where it should end")
        if h.get('type') == 'auto' and not anchored:
            warn.append(f"{s['id']}/{e['id']}: height `auto` without an absolute top+bottom "
                        f"anchor pair collapses to nothing — give it both offsets, or use a "
                        f"real height")

    # The horizontal pair: anchored left AND right, the transformer sets the width from the anchors
    # only for `auto`. An element that already has a width keeps it and starts at `left`, so the
    # right anchor pins nothing and a wide button draws past the right edge. Every real export's
    # docked button is `auto`.
    for s, e in els():
        p = (e.get('props') or {})
        pos, w = p.get('position'), p.get('width')
        if not (isinstance(pos, dict) and isinstance(w, dict)
                and pos.get('type') in ('absolute', 'fixed')
                and pos.get('left') is not None and pos.get('right') is not None):
            continue
        if w.get('type') in ('fixed', 'fill'):
            warn.append(f"{s['id']}/{e['id']}: {pos.get('type')} and anchored left+right, but width is "
                        f"{w.get('type')!r} — only `auto` stretches between the anchors; this width "
                        f"starts at `left`, ignores `right` and can run past the right edge")

    # A right-to-left language mirrors the flow, but a text aligned `left` stays on the left in it.
    # A text with no `align`, on the element and on its preset, starts where the language starts.
    RTL = {'ar', 'arz', 'he', 'iw', 'fa', 'ur', 'ps', 'yi', 'ji', 'sd', 'ku', 'prs', 'dv', 'ckb', 'ug'}
    _locs = ((d.get('localization') or {}).get('locales') or d.get('locales') or [])
    _codes = [(l.get('code') if isinstance(l, dict) else l) for l in _locs]
    rtl = sorted({c for c in _codes if isinstance(c, str)
                  and c.replace('_', '-').split('-')[0].lower() in RTL})
    if rtl:
        lefts = [f"{s['id']}/{e['id']}" for s, e in els()
                 if e.get('type') == 'text' and (e.get('props') or {}).get('align') == 'left']
        lefts += [f"preset {t.get('id')}" for t in ((d.get('theme') or {}).get('typography') or [])
                  if isinstance(t, dict) and (t.get('settings') or {}).get('align') == 'left']
        if lefts:
            warn.append(f"{len(lefts)} text(s) or preset(s) aligned 'left' in a flow with "
                        f"{', '.join(rtl)}: they stay on the left in that language. Remove `align` to "
                        f"start where the language starts: {', '.join(lefts[:6])}"
                        + (' …' if len(lefts) > 6 else ''))

    # A side margin on an element stretched between left and right: the anchors' width lands on
    # the margin's box, and iOS draws the margin outside it, so a phone shifts the element
    # sideways instead of narrowing it, while the preview narrows it.
    for s, e in els():
        p = (e.get('props') or {})
        pos, mg = p.get('position'), p.get('margin')
        if not (isinstance(pos, dict) and pos.get('type') in ('absolute', 'fixed')
                and pos.get('left') is not None and pos.get('right') is not None):
            continue
        sides = mg if isinstance(mg, dict) else {'left': mg, 'right': mg}
        if any(isinstance(sides.get(k), (int, float)) and sides.get(k) for k in ('left', 'right')):
            warn.append(f"{s['id']}/{e['id']}: {pos.get('type')}, anchored left+right, with a side "
                        f"margin — a phone shifts it sideways by the margin instead of narrowing it, "
                        f"while the preview narrows it. Add the margin to `left` and `right` and drop it")

    # A screen with a footer keeps its content at the top: `center` or `end` pins the content
    # against an estimated footer height, so a taller real footer covers it on a device.
    for s in d.get('screens', []):
        lay = (s.get('props') or {}).get('layout')
        if not (isinstance(lay, dict) and lay.get('alignV') in ('center', 'end')):
            continue
        if any(e.get('type') == 'footer' for e in s['elements']['map'].values()):
            warn.append(f"screen {s['id']}: has a footer and layout.alignV {lay.get('alignV')!r} — on "
                        f"a device a taller footer covers the content (the preview does not show it). "
                        f"Set alignV to 'start'")

    # A negative zIndex sends an element behind the fill of every ancestor that has one, so a
    # timeline rail at `zIndex: -10` inside a filled card draws nothing at all. The fix is paint
    # order: declare the element before the sibling it must sit under and drop the zIndex. On a
    # page with no filled ancestor the same rail draws, which is why the defect hides until the
    # rail meets a card.
    def _abs_media(e):
        pos = (e.get('props') or {}).get('position')
        return e.get('type') in ('image', 'video') and isinstance(pos, dict) and pos.get('type') == 'absolute'

    def _neg_z_under_fill(m, node, filled):
        for ch in node.get('children') or []:
            e = m.get(ch.get('id'))
            if not isinstance(e, dict):
                continue
            p = e.get('props') or {}
            z = (p.get('position') or {}).get('zIndex') if isinstance(p.get('position'), dict) else None
            if isinstance(z, (int, float)) and z < 0 and filled and not _abs_media(e):
                yield e, filled[-1]
            yield from _neg_z_under_fill(m, ch, filled + ([e['id']] if p.get('fill') else []))
    for s in d.get('screens', []):
        els_ = s.get('elements') or {}
        if not isinstance(els_, dict):
            continue
        for e, anc in _neg_z_under_fill(els_.get('map') or {}, els_.get('hierarchy') or {}, []):
            warn.append(f"{s['id']}/{e['id']}: negative zIndex inside {anc}, which has a fill — "
                        f"the element draws behind that fill and disappears. Drop the zIndex and "
                        f"declare it before the sibling it should sit under")

    # An absolute image or video below the screen root is an overlay on a device: it draws over the
    # in-flow content of its parent whatever its zIndex, which only orders absolute siblings among
    # themselves. A negative zIndex does not put a photo under the text beside it. The parent's
    # image fill does. A root-level layer is left to the screen-sized check below.
    def _neg_z_media(m, node, depth):
        for ch in node.get('children') or []:
            e = m.get(ch.get('id'))
            if not isinstance(e, dict):
                continue
            z = ((e.get('props') or {}).get('position') or {}).get('zIndex') if _abs_media(e) else None
            if depth and isinstance(z, (int, float)) and z < 0:
                yield e, node.get('id')
            yield from _neg_z_media(m, ch, depth + 1)
    for s in d.get('screens', []):
        els_ = s.get('elements') or {}
        if not isinstance(els_, dict):
            continue
        for e, parent in _neg_z_media(els_.get('map') or {}, els_.get('hierarchy') or {}, 0):
            warn.append(f"{s['id']}/{e['id']}: absolute {e['type']} with a negative zIndex inside "
                        f"{parent} — on a device it draws over {parent}'s other content, not under "
                        f"it; zIndex only orders absolute siblings. For a photo behind content, put "
                        f"it in {parent}'s image fill and drop this element")

    # A zIndex on a relative element does nothing: in the preview render an absolute sibling paints
    # over it at zIndex 10 or 1000, listed before or after. Two field reports raised a headline and
    # a close button that way and both stayed under an absolute overlay. The fix is to make the
    # element absolute and list it after the overlay. No real export carries a relative zIndex.
    def _rel_z(m, node):
        ch = [m.get(c.get('id')) for c in node.get('children') or []]
        ch = [e for e in ch if isinstance(e, dict)]
        pos = lambda e: (e.get('props') or {}).get('position')
        # An absolute sibling at a negative zIndex is not named: one at zIndex 0 already drew
        # under a relative sibling in the render, so a negative one is not claimed to cover it.
        abs_ = [e['id'] for e in ch if isinstance(pos(e), dict) and pos(e).get('type') == 'absolute'
                and not (isinstance(pos(e).get('zIndex'), (int, float)) and pos(e)['zIndex'] < 0)]
        for e in ch:
            p = pos(e)
            if isinstance(p, dict) and p.get('type') == 'relative' and 'zIndex' in p:
                yield e, abs_
        for c in node.get('children') or []:
            yield from _rel_z(m, c)
    for s in d.get('screens', []):
        els_ = s.get('elements') or {}
        if not isinstance(els_, dict):
            continue
        for e, abs_ in _rel_z(els_.get('map') or {}, els_.get('hierarchy') or {}):
            over = f"; its absolute sibling {abs_[0]} paints over it" if abs_ else ""
            warn.append(f"{s['id']}/{e['id']}: zIndex on a relative element does nothing{over}. "
                        f"To draw it over an absolute overlay, put it inside the overlay or make "
                        f"the overlay a fill layer of the container (a corner control goes "
                        f"absolute, listed after it); otherwise drop the zIndex")

    # A negative margin pulls neighbours together in the render (CSS), but publishing keeps only part
    # of it: a negative bottom margin is dropped, and a negative top margin becomes an offset that also
    # shortens the element's box only when its parent is a column and its height is fixed. Everywhere
    # else a phone moves just the element and keeps its full height in the layout, while the render
    # can also pull up what follows or shorten a container that hugs, centres or end-aligns its
    # content, or a row the element is the tallest in. Whether that shows depends on the rest of the
    # screen, so both warn on the mechanism, not on a guess about what follows. A fill height in a
    # column takes the space that is left on both, and an absolute element or a footer is out of the
    # flow. The trailing side is left alone: builder-made carousel page shells carry a negative right
    # margin. No real export carries either shape.
    def _flow(e):
        props = e.get('props')
        pos = props.get('position') if isinstance(props, dict) else None
        return e.get('type') != 'footer' and (not isinstance(pos, dict)
                                              or pos.get('type', 'relative') == 'relative')

    def _height(e):
        props = e.get('props')
        h = props.get('height') if isinstance(props, dict) else None
        return h.get('type') if isinstance(h, dict) else None

    def _neg(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and v < 0

    def _row(e):
        props = e.get('props') if isinstance(e, dict) else None
        lay = props.get('layout') if isinstance(props, dict) else None
        return isinstance(lay, dict) and lay.get('direction') == 'horizontal'

    def _margin_pulls(m, node, parent):
        for c in node.get('children') or []:
            e = m.get(c.get('id')) if isinstance(c, dict) else None
            if not isinstance(e, dict):
                continue
            eid = e.get('id') or c.get('id') or '?'
            if _flow(e):
                props = e.get('props')
                states = e.get('propsByState')
                margins = [props.get('margin') if isinstance(props, dict) else None]
                margins += [st.get('margin') for st in (states.values() if isinstance(states, dict) else [])
                            if isinstance(st, dict)]
                in_column = not _row(parent)
                for mg in margins:
                    if not isinstance(mg, dict):
                        continue
                    if _neg(mg.get('bottom')):
                        yield 'bottom', eid, mg['bottom']
                    if _neg(mg.get('top')) and not (in_column and _height(e) in ('fixed', 'fill')):
                        yield 'top', eid, mg['top']
            yield from _margin_pulls(m, c, e)

    holders = [(s.get('id'), s.get('elements') or {}) for s in d.get('screens', [])]
    holders += [(cid, c) for cid, c in (d.get('components') or {}).items() if isinstance(c, dict)]
    seen = set()
    for where, els_ in holders:
        if not isinstance(els_, dict):
            continue
        for side, eid, v in _margin_pulls(els_.get('map') or {}, els_.get('hierarchy') or {}, None):
            if (where, eid, side) in seen:
                continue
            seen.add((where, eid, side))
            if side == 'bottom':
                warn.append(f"{where}/{eid}: margin.bottom {v} — publishing drops a negative bottom "
                            f"margin, so on a phone the element keeps its full space below it, while "
                            f"the render pulls up what follows or shrinks its container by it")
            else:
                warn.append(f"{where}/{eid}: margin.top {v} — on a phone this only moves the element "
                            f"up and it keeps its full height in the layout, while the render can "
                            f"also pull up what follows or shorten its container. In a column, a "
                            f"fixed height makes a phone shorten it too")

    # A screen-sized image or video taken out of flow (absolute or fixed) is a background made the
    # wrong way. On a device, even listed first on its screen, it sits over its siblings and
    # takes the taps of every option. Preview and validate were clean. A box only wider than the
    # screen is clipped at the screen's edge and leaves the layout as it is: no finding. The screen `fill` is the background slot, so nothing to tap sits
    # under it. A hero-sized absolute image (242pt wide in a real export) stays silent.
    def _big(sz, floor):
        sz = sz if isinstance(sz, dict) else {}
        v = sz.get('value')
        return sz.get('type') == 'fill' or (sz.get('type') == 'fixed'
                                            and isinstance(v, (int, float)) and v >= floor)
    for where, k, e in iter_elements(d):
        if e.get('type') not in ('image', 'video'):
            continue
        p = e.get('props') or {}
        pos = p.get('position') if isinstance(p.get('position'), dict) else {}
        if pos.get('type') not in ('absolute', 'fixed'):
            continue
        if _big(p.get('width'), 320) and _big(p.get('height'), 400):
            warn.append(f"{where}/{k}: a screen-sized {e['type']} positioned {pos['type']} — on a "
                        f"device it sits over the elements beside it and takes their taps, "
                        f"whatever its order"
                        + (". For a background, put the image in the screen's `fill` instead "
                           "(an opaque image: transparent areas have shown black on a device)"
                           if e['type'] == 'image' else
                           ". Keep the video in flow (`relative`) and lay the screen out around it"))

    # groupId naming rule, team-stated from a publish failure: a groupId reused on another
    # screen broke selection rendering. A digit-led id (`1a`) used to generate invalid
    # JavaScript; the service now rewrites it into a valid script name and the publish
    # accepts it, so it is not checked here.
    seen_groups = {}
    for s in d.get('screens', []):
        for g in s.get('selectableGroups') or []:
            gid = g.get('id', '')
            if gid in seen_groups and seen_groups[gid] != s['id']:
                warn.append(f"groupId {gid!r} is used on both {seen_groups[gid]} and {s['id']} — "
                            f"a shared id across screens broke selection rendering; rename to "
                            f"unique")
            seen_groups.setdefault(gid, s['id'])

    ms = d.get('_meta', {}).get('screens', {})

    # `_meta.screens` is keyed BY SCREEN ID, so a key naming no declared screen means the two
    # halves have come apart -- almost always a screen renamed without moving its key, and
    # occasionally a screen deleted without clearing it. Renaming a paywall screen and leaving
    # the key behind makes the flow UNPUBLISHABLE -- `flows config validate` refuses it with
    # `_meta.screens["<new-id>"].products is missing flowProductId for product "<uuid>"` -- while
    # the products otherwise read here as merely bound-but-undeclared,
    # which is the ordinary and legitimate state of a freshly authored flow. Two very different
    # situations wearing one warning, so the orphaned key gets named directly.
    if isinstance(ms, dict):
        known = {s_.get('id') for s_ in d.get('screens') or []}
        for sid in sorted(k for k in ms if k not in known):
            bad.append(f"_meta.screens has a key {sid!r} that names no screen in this config — "
                       f"screens are {', '.join(sorted(str(x) for x in known))}. If you renamed "
                       f"a screen, the key must move with it (use rename-screens.py, which "
                       f"rewrites all three sites); if you deleted one, drop the key. Left as "
                       f"is, any product declared under it is lost and the flow will not "
                       f"publish")

    for s, e in els():
        if e['type'] == 'product':
            pid = (e.get('props') or {}).get('product', {}).get('id')
            decl = {p['id'] for p in ms.get(s['id'], {}).get('products', [])}
            # An EMPTY id is a card with no product chosen — a different situation from a
            # chosen product nobody declared, and predeclare(), the advice below, does not apply
            # to it. Under one message the empty case reads as a bookkeeping slip rather than
            # the unfinished card it is, which is why the two are split.
            if not pid:
                warn.append(f'the product card {e["id"]} on screen {s["id"]} has no product '
                            f'chosen (`props.product.id` is empty), so the flow will not '
                            f'publish: "Product element requires a selected product". Pick one '
                            f'from `adapty products list`, or leave it and say in your report '
                            f'that the user must choose it in the builder first')
            elif pid not in decl:
                warn.append(f'product {pid} bound on screen {s["id"]} but not yet declared in '
                            f'_meta.screens, so device preview returns HTTP 422 '
                            f'missing_flow_product_id until the builder saves. For an authored '
                            f'flow, declare it yourself: flowkit.predeclare()')
            else:
                # The offer is part of the binding's identity, so a card given an offer whose
                # declaration still names the bare product is bound to a pair nobody declared.
                # A hand patch that sets `offerId` on the card alone produces exactly this.
                oid = (e.get('props') or {}).get('product', {}).get('offerId') or None
                pairs = {(p.get('id'), p.get('offerId') or None)
                         for p in ms.get(s['id'], {}).get('products', [])}
                if (pid, oid) not in pairs:
                    warn.append(f'the product card {e["id"]} on screen {s["id"]} binds product '
                                f'{pid} with offer {oid or "(none)"}, but _meta.screens declares '
                                f'that product only with '
                                f'{sorted(str(o or "(no offer)") for p_, o in pairs if p_ == pid)}. '
                                f'Declare the exact pair: flowkit.predeclare(screen_id, '
                                f'[(product_id, offer_id)]), or carry the screen registry')

    # An `offerId` is the Adapty offer id, the `id` that `product-offers list` returns, which is
    # a UUID. The same list carries the store's own code under `store_offers.<store>.offer_id`, a
    # field named like flowkit.product()'s parameter, and `flows config validate` answers
    # `valid: true` for that code and for an unknown offer id alike.
    # The builder then refuses the publish with "This offer no longer exists".
    uuid_re = re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-'
                         r'[0-9a-fA-F]{12}\Z')
    store_codes = set()

    def offer_shape(o):
        for k in ('offerId', 'fallbackOfferId'):
            v = o.get(k)
            if isinstance(v, str) and v and not uuid_re.match(v):
                store_codes.add((k, v))

    walk(d, offer_shape)
    for k, v in sorted(store_codes):
        bad.append(f'{k} {v!r} is not an Adapty offer id. Bind the offer\'s `id` from '
                   f'`adapty product-offers list --product <product_id>`, never '
                   f'`store_offers.<store>.offer_id`, which is the store\'s code: validate passes '
                   f'it and the builder refuses the publish ("This offer no longer exists")')

    # A `const` purchase action names a product with no element behind it, so the
    # declaration harvester — which walks `product` elements only — never sees it.
    # `flows config validate` refuses such a config with the same `missing flowProductId` error, path ending
    # `.purchase.product`. The render says nothing, because the preview page does not
    # run the transform service. Warning, not error, for the same reason as above: an
    # agent-authored config is expected to look this way until predeclare() runs.
    for s in d.get('screens', []):
        decl = {p['id'] for p in ms.get(s['id'], {}).get('products', [])}
        const_purchased = set()

        def collect(o, _s=s, _acc=const_purchased):
            if o.get('type') != 'purchase':
                return
            prod = (o.get('payload') or {}).get('product') or {}
            if prod.get('type') == 'const':
                pid = (prod.get('value') or {}).get('id')
                if pid:
                    _acc.add(pid)

        walk(s, collect)
        for pid in sorted(const_purchased - decl):
            warn.append(f'product {pid} is bought by a `const` purchase on screen {s["id"]} '
                        f'but not declared in _meta.screens, so the flow is not publishable '
                        f'("missing flowProductId", path ...purchase.product). Rendering is '
                        f'unaffected, which is why this is invisible in a preview. For an '
                        f'authored flow, declare it yourself: flowkit.predeclare()')

    # A price variable comes in TWO forms, and only one is product-relative:
    #   <productUUID>.prod_price_per_year      — bound to one specific product
    #   <groupId>.selectedProduct.prod_price   — bound to whatever the group has selected
    # The second resolves against a product-type selectableGroup, not against a
    # product id, so validating its first segment as a UUID is a false positive.
    # Only the first form appears in this corpus; the second was observed in a real
    # Flow Builder screen and is accepted here so a valid file is not rejected.
    allprod = {p['id'] for v in ms.values() for p in v.get('products', [])}
    bound_products = {(e.get('props') or {}).get('product', {}).get('id')
                      for _, e in els() if e['type'] == 'product'}
    product_groups = {g['id'] for s in d.get('screens', [])
                      for g in (s.get('selectableGroups') or [])
                      if g.get('type') == 'product'}
    vids = []
    walk(d, lambda o: vids.append(o['variableId'])
         if isinstance(o.get('variableId'), str) else None)
    for v in sorted(set(vids)):
        field = v.rsplit('.', 1)[-1]
        # Keyed on the field families, not a `.prod_` substring, which would skip every
        # `offer_*` and `is_*` variable entirely -- head included -- and let
        # `<bogus-uuid>.offer_price` pass silently. The field families are the discriminator, and they do not collide with the
        # other variable shapes in the corpus (`email.value`, `plans.selectedProduct`,
        # `quiz.selectedOptionId`). The intro fields are matched by name, not by family, so a
        # custom variable that happens to start with `intro_` or `has_` is left alone.
        if not (field.startswith(('prod_', 'offer_', 'is_')) or field in PRODUCT_FIELDS):
            continue
        if field not in PRODUCT_FIELDS:
            bad.append(f'{v}: {field!r} is not a product variable field — the transform service '
                       f'refuses it (`unknown_product_field`). The set is closed: '
                       f'{", ".join(sorted(PRODUCT_FIELDS))}')
            continue
        # A monthly binding's product segment is `<id>@monthly`; the declaration names the id.
        head = _strip_monthly(v.split('.')[0])
        if '.selectedProduct.' in v:
            if head not in product_groups:
                bad.append(f'group-relative price variable on unknown product group: {v}')
        elif head not in allprod:
            # Same split as above: if the product is bound to an element on some screen, the
            # declaration is pending rather than missing, and the builder supplies it on open.
            if head in bound_products:
                warn.append(f'price variable {v} awaits the declaration the builder writes on '
                            f'save; until then it renders as its literal token and device '
                            f'preview returns 422 unknown_product_id')
            else:
                bad.append(f'price variable references a product bound nowhere: {v}')

    # ---- a `const` compared against a selection must match something that exists.
    # transforms.md: a const matching nothing is NOT a publish blocker -- it silently sends
    # every user down the `default` branch, so routing changes with nothing failing. Renaming
    # a selectable option changes its `customId` and orphans every predicate keyed to it.
    # Predicate shape, from a real export:
    #   {"left": {"type":"var","variableId":"<gid>.selectedOptionId"},
    #    "type":"==", "right":{"type":"const","value":"<customId>"}}
    custom_by_group = {}
    for _s, _e in els():
        pr = _e.get('props') or {}
        if pr.get('groupId') and pr.get('customId') is not None:
            custom_by_group.setdefault(pr['groupId'], set()).add(pr['customId'])
    preds = []
    walk(d, lambda o: preds.append(o) if (
        o.get('type') == '==' and isinstance(o.get('left'), dict)
        and isinstance(o.get('right'), dict)) else None)
    for pd_ in preds:
        left, right = pd_['left'], pd_['right']
        if left.get('type') != 'var' or right.get('type') != 'const':
            continue
        vid, val = left.get('variableId'), right.get('value')
        if not isinstance(vid, str) or not isinstance(val, str):
            continue
        head = vid.split('.')[0]
        if vid.endswith('.selectedOptionId'):
            known = custom_by_group.get(head, set())
            if known and val not in known:
                warn.append(f'condition compares {vid} == {val!r}, but group {head!r} has no '
                            f'member with that customId (has: {sorted(known)}) — a dead route: '
                            f'this case never matches and every user takes `default`. Yours to '
                            f'fix if you wrote it this run; if it came with the config, report '
                            f'it and let the user decide')
        elif vid.endswith('.selectedProduct'):
            if val not in bound_products and val not in allprod:
                warn.append(f'condition compares {vid} == {val!r}, but no product with that id '
                            f'is bound on any screen — a dead route that never matches. Present '
                            f'in a real builder export, so expect it in fetched configs')

    # ---- every `<inputCustomId>.value` consumer still has its producing input element.
    # flow-schema.md invariant 12, and the failure is remote: delete the screen holding the
    # input and the consumers survive on screens you never opened, and the publish refuses
    # every one of them with `unknown_variable_ref`.
    INPUT_TYPES = {'text-input', 'email-input', 'password-input', 'number-input',
                   'phone-input', 'date-picker', 'time-picker', 'date-time-picker',
                   'wheel-range-picker'}
    produced = {(e.get('props') or {}).get('customId')
                for _, _, e in iter_elements(d) if e['type'] in INPUT_TYPES}
    group_ids = {g['id'] for s_ in d.get('screens', [])
                 for g in (s_.get('selectableGroups') or [])}
    def missing_input_id(variable_id):
        parts = variable_id.split('.')
        if len(parts) != 2 or parts[1] != 'value':
            return None
        head = parts[0]
        if head in group_ids or head in allprod or head in bound_products or head in produced:
            return None
        return head

    for v in sorted(set(vids)):
        missing = missing_input_id(v)
        if missing is not None:
            warn.append(f'variable {v} has no producer: no input element carries '
                        f'customId {missing!r} (invariant 12 — the publish refuses it as '
                        f'unknown_variable_ref, and the consumers are often on screens you '
                        f'never opened)')

    for s in d.get('screens', []):
        gids = {(e.get('props') or {}).get('groupId')
                for e in s['elements']['map'].values() if (e.get('props') or {}).get('groupId')}
        decl = {g['id'] for g in s.get('selectableGroups') or []}
        if gids - decl:
            bad.append(f'screen {s["id"]}: groupId with no group: {sorted(gids - decl)}')
        if decl - gids:
            bad.append(f'screen {s["id"]}: group with no members: {sorted(decl - gids)}')
        # `opacity` on a colour is a 0-100 percentage (flow-schema.md trap 11). A value in
        # (0, 1] is legal but is almost always a 0-1 fraction written by mistake, which paints
        # at ~1% and reads as "the fill vanished". Warning, not an error: 1% is valid.
        def thin_opacity(obj, where):
            if isinstance(obj, dict):
                op = obj.get('opacity')
                if obj.get('type') == 'hex' and isinstance(op, (int, float)) and 0 < op <= 1:
                    warn.append(f'{where}: colour opacity is {op} on a 0-100 scale (~{op}% '
                                f'opaque) — did you mean {int(op * 100)}?')
                for v in obj.values():
                    thin_opacity(v, where)
            elif isinstance(obj, list):
                for v in obj:
                    thin_opacity(v, where)
        for eid, e in s['elements']['map'].items():
            thin_opacity(e.get('props'), eid)
            # An element's own `opacity` is on the same 0-100 scale. The device reads a value
            # below 1 as a fraction, but 1 is 1%, and the builder reads every value as a percentage.
            op = (e.get('props') or {}).get('opacity')
            if isinstance(op, (int, float)) and not isinstance(op, bool) and 0 < op <= 1:
                warn.append(f'{eid}: element opacity is {op} on a 0-100 scale; the builder shows '
                            f'it ~{op}% opaque — did you mean {int(op * 100)}?')
            thin_opacity(e.get('propsByState'), f'{eid}.propsByState')
        thin_opacity(s['props'], f'screen {s["id"]}')

        # A price variable resolves against the screen's DECLARED products, the entries of
        # `_meta.screens[<id>].products`. A `product` element is what the builder declares
        # from when it saves; a declaration written into `_meta` serves as well. A screen with
        # price variables and neither has nothing to resolve them against ("Unknown Product
        # Id"). A `const` purchase payload buys a product but declares nothing.
        has_price_var = 'prod_price' in json.dumps(s)
        has_product_el = any(e['type'] == 'product' for e in s['elements']['map'].values())
        declared_here = bool((ms.get(s['id']) or {}).get('products'))
        if has_price_var and not has_product_el and not declared_here:
            bad.append(f'screen {s["id"]}: uses price variables but has no `product` element '
                       f'and declares no product in `_meta.screens["{s["id"]}"].products`, so '
                       f'the variables cannot resolve (builder reports "Unknown Product Id"). '
                       f'Wrap the price block in a `product` element, even if the design has '
                       f'no visible plan card.')

        # A group member's ELEMENT TYPE is load-bearing. StackProps has no groupId
        # and no default, so a stack carrying them is not a member: the props are ignored, it
        # never gets the `selected` state, and tapping it does nothing. Real exports use
        # `product` for product groups, `selectable` for single/multi/toggle, `tab-item` in tabs.
        legal_members = {'product', 'selectable', 'tab-item'}
        for eid, e in s['elements']['map'].items():
            if (e.get('props') or {}).get('groupId') and e['type'] not in legal_members:
                bad.append(f'{eid}: type `{e["type"]}` carries groupId '
                           f'`{e["props"]["groupId"]}` but only {sorted(legal_members)} can be '
                           f'group members — a stack with groupId is inert and will not respond '
                           f'to taps')

        # Group `type` against the four legal values. This is here because an invalid
        # type is one of the two defects that broke the Flow Builder in this project's
        # history (flow-schema.md trap 10) and it is invisible to every referential
        # check: `tabs` was taken from a source-level constant in the builder
        # transformer, wired up consistently, and agreed with everything around it.
        # The render is no help either — a config with a bogus group type still draws,
        # it just silently loses the selected state.
        for g in s.get('selectableGroups') or []:
            if g.get('type') not in GROUP_TYPES:
                bad.append(f'screen {s["id"]}: group {g.get("id")!r} has type '
                           f'{g.get("type")!r}, not one of {sorted(GROUP_TYPES)} '
                           f'(a tab group is `single_choice`)')

    # Reachability, which is NOT the same property as "every navigate target resolves".
    # A flow whose targets all resolve can still loop forever or strand a screen: two screens
    # that navigate back to the branch that sent them leave the paywall unreachable while
    # every referential check passes.
    sids = [s['id'] for s in d.get('screens', [])]
    if sids:
        edges = {}
        for s in d['screens']:
            outs = []
            def collect(o):
                if isinstance(o, dict):
                    if o.get('type') == 'navigate':
                        t = (o.get('payload') or {}).get('screen')
                        if t and t not in unnamed: outs.append(t)
                    for v in o.values(): collect(v)
                elif isinstance(o, list):
                    for v in o: collect(v)
            collect(s)
            # navigateNext has no target of its own: it goes to the next screen in order.
            # Without this edge, a flow that advances with "Navigate Next" read as a chain
            # of unreachable screens.
            if '"navigateNext"' in json.dumps(s):
                i = sids.index(s['id'])
                if i + 1 < len(sids):
                    outs.append(sids[i + 1])
            edges[s['id']] = outs
        seen, stack = set(), [sids[0]]
        while stack:
            cur = stack.pop()
            if cur in seen: continue
            seen.add(cur)
            stack.extend(t for t in edges.get(cur, []) if t in edges)
        unreachable = [x for x in sids if x not in seen]
        if unreachable:
            warn.append(f'screens unreachable from screens[0]: {unreachable}')
        # a screen with outbound edges that only ever lead back into already-seen screens,
        # and from which no terminal screen is reachable, is a trap
        terminals = [x for x in sids if not edges.get(x)]
        if terminals:
            can_end = set(terminals)
            changed = True
            while changed:
                changed = False
                for x in sids:
                    if x not in can_end and any(t in can_end for t in edges.get(x, [])):
                        can_end.add(x); changed = True
            trapped = [x for x in sids if x in seen and x not in can_end]
            if trapped:
                bad.append(f'no path from these screens to any end of the flow '
                           f'(navigation loop): {trapped}')

    # A stub draft can carry no theme, and a published flow a theme with no typography.
    theme = d.get('theme') if isinstance(d.get('theme'), dict) else {}
    presets = {t['id'] for t in theme.get('typography') or [] if isinstance(t, dict) and 'id' in t}
    colors = {c['id'] for c in theme.get('colors') or [] if isinstance(c, dict) and 'id' in c}
    up, uc = set(), set()
    def themerefs(o):
        if isinstance(o.get('preset'), str):
            up.add(o['preset'])
        if isinstance(o.get('colorId'), str):
            uc.add(o['colorId'])
    walk(d, themerefs)
    missing = up - presets
    if missing and presets:
        bad.append(f'font.preset not in theme.typography: {sorted(missing)}')
    elif missing:
        # No text styles of its own: the publish resolves a link to a builder default style when
        # the `typography` key is absent, and drops any other link with a warning.
        if not isinstance(theme.get('typography'), list):
            missing -= BUILDER_DEFAULT_TEXT_STYLES
        if missing:
            warn.append(f'font.preset {sorted(missing)} names a text style this flow does not have; '
                        f'the flow has no text styles of its own, so the publish drops the link and '
                        f'the text draws with its own font keys. Remove the link and set the size '
                        f'and weight on the text itself. A theme.typography list would replace the '
                        f'built-in styles, so it must then hold every style the flow links')

    # `lineHeight` is POINTS (the real export pairs size 30 with 34), so a CSS-style multiplier
    # like 1.15 is a 1.15pt line box and every line of the text draws on top of the last.
    collapsed = []
    def leading(o):
        lh, sz = o.get('lineHeight'), o.get('size')
        if (isinstance(lh, (int, float)) and isinstance(sz, (int, float))
                and not isinstance(lh, bool) and lh < sz * 0.75):
            collapsed.append(f'{lh} on size {sz}')
    walk(d, leading)
    if collapsed:
        bad.append(f'lineHeight is in points, not a multiplier of size — these collapse every line '
                   f'onto the one above it: {sorted(set(collapsed))}. Multiply the ratio by size '
                   f'(1.2 on size 16 → 19)')
    # An unresolved colorId draws nothing, so the screen the user sees today has no paint there.
    # Repointing it at a real colour makes that fill appear: footers went opaque over their text.
    if uc - colors:
        bad.append(f'colorId not in theme.colors: {sorted(uc - colors)}. Tell the user, whether or '
                   f'not you touch it: today these draw as transparent, so picking a colour for one '
                   f'CHANGES how the screen looks (a fill appears where there was none). Ask which '
                   f'they want: bind it to a theme colour, or remove the fill to keep the current look')

    # Every colour an element carries is an `Color`: `{type: hex, hex}` or
    # `{type: color-style, colorId}`, nothing else. Publishing drops any other shape, so the device
    # and the Flow Builder draw nothing there, and the author's colour silently disappears. Every
    # other gate passes it: `config update` stores it and `flows config validate` returns
    # `valid: true`. Only validate's schema check sees it, as a warning. The two shapes an author
    # actually writes are named, because each is a different mix-up: a theme colour ENTRY (`{id}`)
    # where a reference belongs, and a fill LAYER (`{type: color, color}`) where a plain colour
    # belongs.
    # The two exceptions are a `text` element's own `color` and any element's `border.color`,
    # which may also be a linear gradient (`paint_gradient_problem`). A border draws its stops'
    # alpha; a text draws them opaque.
    bad_colors, undrawn, undrawn_border, faded, extra, bad_border = [], [], [], [], [], []
    styles = {c['id']: c for c in theme.get('colors') or [] if isinstance(c, dict) and 'id' in c}
    for where, eid_, e in iter_elements(d):
        for key, v in iter_color_values(e):
            kind = gradient_paint_kind(e.get('type'), key)
            if isinstance(v, dict) and v.get('type') == 'gradient' and kind:
                problem = paint_gradient_problem(v, styles)
                if problem:
                    (undrawn if kind == 'text' else undrawn_border).append(
                        f'{where}/{eid_} {key} {problem}')
                stops = v.get('stops') if isinstance(v.get('stops'), list) else []
                if kind == 'text' and any(isinstance(st, dict) and text_stop_alpha(st.get('color'))
                                          for st in stops):
                    faded.append(f'{where}/{eid_} {key}')
                extra += [f'{where}/{eid_} {key}.{k}' for k in paint_gradient_extras(v)]
                continue
            problem = icolor_problem(v)
            if problem and '.stops[' in key and isinstance(v, dict) and v.get('type') == 'gradient':
                problem = 'a gradient inside a gradient stop; a stop takes one colour'
            if problem:
                bad_colors.append(f'{where}/{eid_} {key}: {problem}')
        # A `border` is an object `{color, width}`. A gradient, a layer list or a colour id written
        # as the whole border is a shape the schema refuses, and nothing above sees it.
        places = [('props', e.get('props'))] + [(f'propsByState.{st}', p) for st, p in
                                                (e.get('propsByState') or {}).items()]
        for place, p in places:
            b = p.get('border') if isinstance(p, dict) else None
            if b is not None and not (isinstance(b, dict) and 'type' not in b):
                bad_border.append(f'{where}/{eid_} {place}.border')
    if bad_border:
        bad.append(f'{len(bad_border)} border(s) are not a border: a `border` is '
                   f'{{"color": <colour or gradient>, "width": <pt>}}, and the schema refuses '
                   f'anything else: ' + ', '.join(bad_border[:6])
                   + (f'; and {len(bad_border) - 6} more' if len(bad_border) > 6 else ''))
    if undrawn:
        bad.append(f'{len(undrawn)} gradient text colour(s) are not drawn: publishing warns '
                   f'text_gradient_not_drawn and the text has no colour of its own. A text '
                   f'gradient is {{"type": "gradient", "angle": <number>, "stops": [{{"color": '
                   f'<colour>, "position": <0..1>}}, ...]}}: ' + '; '.join(undrawn[:6])
                   + (f'; and {len(undrawn) - 6} more' if len(undrawn) > 6 else ''))
    if undrawn_border:
        bad.append(f'{len(undrawn_border)} gradient border colour(s) are not drawn: publishing '
                   f'warns border_gradient_not_drawn and the element has no border at all. A '
                   f'border gradient is {{"type": "gradient", "angle": <number>, "stops": '
                   f'[{{"color": <colour>, "position": <0..1>}}, ...]}}: '
                   + '; '.join(undrawn_border[:6])
                   + (f'; and {len(undrawn_border) - 6} more' if len(undrawn_border) > 6 else ''))
    if faded:
        warn.append(f'a text gradient is drawn opaque, so the alpha of its stops is ignored (the '
                    f'Flow Builder offers none either): {", ".join(faded[:6])}. To fade the '
                    f'whole text, set the element\'s opacity')
    if extra:
        warn.append(f'a text or border gradient holds only `type`, `angle` and `stops`, and a '
                    f'stop only `color` and `position`; the schema refuses anything else: '
                    f'{", ".join(extra[:6])}. Remove it')
    if bad_colors:
        bad.append(f'{len(bad_colors)} colour value(s) are not a valid colour — publishing drops '
                   f'it, so the device and the Flow Builder draw nothing there, while validate '
                   f'passes it. A colour is '
                   f'{{"type": "hex", "hex": "#RRGGBB"}} or {{"type": "color-style", "colorId": '
                   f'"<theme colour id>"}}: ' + '; '.join(bad_colors[:6])
                   + (f'; and {len(bad_colors) - 6} more' if len(bad_colors) > 6 else ''))

    # A media fade: an `image` or a `video` turns transparent toward one edge (`props.fade`,
    # SDK 4.4+). Publishing skips a fade it cannot read and the element shows whole, so a
    # malformed one is an error. It is not stateful, and a drop shadow under it is not drawn.
    fade_bad, fade_off, fade_shadow = [], [], []
    for where, eid_, e in iter_elements(d):
        props = e.get('props') if isinstance(e.get('props'), dict) else {}
        for st, sp in (e.get('propsByState') or {}).items() if isinstance(e.get('propsByState'), dict) else []:
            if isinstance(sp, dict) and 'fade' in sp:
                fade_off.append(f'{where}/{eid_} propsByState.{st}.fade (a fade has no states)')
        if 'fade' not in props:
            continue
        if e.get('type') not in ('image', 'video'):
            fade_off.append(f'{where}/{eid_} ({e.get("type")})')
            continue
        problem = media_fade_problem(props['fade'])
        if problem:
            fade_bad.append(f'{where}/{eid_} props.fade {problem}')
            continue
        effects = props.get('effects') if isinstance(props.get('effects'), list) else []
        if any(isinstance(x, dict) and x.get('type') == 'drop-shadow' and x.get('enabled') is not False
               for x in effects):
            fade_shadow.append(f'{where}/{eid_}')
    if fade_bad:
        bad.append(f'{len(fade_bad)} media fade(s) are not drawn: publishing skips them and the '
                   f'element shows whole. A fade is {{"edge": "top"|"bottom"|"left"|"right", '
                   f'"length": <1..100>}}: ' + '; '.join(fade_bad[:6])
                   + (f'; and {len(fade_bad) - 6} more' if len(fade_bad) > 6 else ''))
    if fade_off:
        warn.append(f'only an image or a video takes `fade`, in its `props`: '
                    f'{", ".join(fade_off[:6])}. Remove it; for a container, a gradient fill layer '
                    f'draws the fade')
    if fade_shadow:
        warn.append(f'a faded element has no drop shadow on any SDK (publishing warns '
                    f'drop_shadow_under_fade): {", ".join(fade_shadow[:6])}. Remove the shadow, or '
                    f'the fade if the shadow matters more')

    fonts = {x['id'] for x in d.get('_meta', {}).get('fonts', [])}
    uf = set()
    walk(d, lambda o: uf.add(o['family']['id'])
         if isinstance(o.get('family'), dict) and o['family'].get('id') else None)
    # Publishing replaces `_meta.fonts` with the app's own fonts and resolves each reference
    # there, by id or by a family name one font has (trimmed, any case). So a reference the copy
    # lacks may publish, and one it holds may not (a font from another app); only
    # `flows config validate` sees the app's fonts. A warning, then, never an error.
    if uf - fonts:
        warn.append(f'font.family.id not in _meta.fonts: {sorted(uf - fonts)}. Publishing looks '
                    f'each one up in the app\'s own fonts, by id or by family name, so run '
                    f'`flows config validate`: a font the app lacks fails with '
                    f'missing_flow_font_meta')

    # Both halves read `name`+`weight` off dicts an author wrote, so both must survive one being
    # absent. A direct subscript on a `_meta.icons` entry with no `weight` kills the script with
    # a bare `KeyError: 'weight'` — which reads as "your config is corrupt" rather than "one icon
    # entry is missing a field", the same misdiagnosis an envelope `KeyError: 'theme'` causes. Calibrated before choosing the severity: 0 of 21 `_meta.icons`
    # entries, 0 of 60 icon elements and 0 of 76 catalog templates omit either field, so an
    # absent one is malformed authored input and worth reporting rather than defaulting away.
    # A `custom` icon is the exception: the schema gives it no `weight` at all (it refuses the
    # key), and the builder's own export writes none -- the spinner in
    # `onboarding-custom-actions.json`. With no weight its declaration is matched by name alone.
    # With one, the server matches name AND weight like a phosphor icon: `flows config validate`
    # returns valid for `weight: "regular"` over a `regular` entry and refuses `weight: "bold"`
    # over the same entry ("Icon … with weight "bold" is missing from flow._meta.icons").
    used, used_custom, used_custom_w = set(), set(), set()
    for sid_e, e in els():
        if e['type'] != 'icon':
            continue
        ic = ((e.get('props') or {}).get('icon') or {})
        if isinstance(ic, dict) and ic.get('type') == 'custom' and ic.get('name'):
            if ic.get('weight') is None:
                used_custom.add(ic['name'])
            else:
                used_custom_w.add((ic['name'], ic['weight']))
            continue
        if not isinstance(ic, dict) or not ic.get('name') or ic.get('weight') is None:
            miss = 'name' if not (isinstance(ic, dict) and ic.get('name')) else 'weight'
            bad.append(f'{sid_e.get("id")}/{e.get("id")}: icon element has no icon.{miss} — '
                       f'the renderer resolves a phosphor glyph by name AND weight, so it '
                       f'cannot resolve this one'
                       + (' (a `custom` icon needs no weight; set icon.type to "custom" if '
                          'this one draws its own markup)' if miss == 'weight' else ''))
            continue
        used.add((ic['name'], ic['weight']))
    meta = set()
    for n, i in enumerate(d.get('_meta', {}).get('icons') or []):
        if not isinstance(i, dict) or not i.get('name') or i.get('weight') is None:
            miss = 'name' if not (isinstance(i, dict) and i.get('name')) else 'weight'
            bad.append(f'_meta.icons[{n}] has no {miss!r} — every icon declaration needs both '
                       f'name and weight; 0 of the 21 in real exports omit either')
            continue
        meta.add((i['name'], i['weight']))
    if used - meta:
        bad.append(f'icons used but absent from _meta.icons: {sorted(used - meta)}')
    undeclared = sorted(used_custom - {n for n, _ in meta})
    if undeclared:
        bad.append(f'custom icon(s) {undeclared} have no _meta.icons entry, so there is no markup '
                   f'to draw — declare each as {{"name", "weight": "regular", "raw": "<svg…>"}}')
    if used_custom_w - meta:
        bad.append(f'custom icon(s) carrying a weight have no _meta.icons entry with that name AND '
                   f'weight: {sorted(used_custom_w - meta)} — the server looks a weighted custom '
                   f'icon up by both and refuses the flow. Drop icon.weight from the element (a '
                   f'custom icon\'s schema has no weight, and without one the name alone '
                   f'matches), or declare that weight in _meta.icons')

    # A `phosphor` icon resolves from the renderer's OWN bundle by name, so a name the bundle
    # lacks draws NOTHING — and an authored `raw` does not rescue it: correct hand-authored
    # two-stroke markup under `name: "CloseX"`, correctly declared, renders as empty space with
    # `stroke="currentColor"` and with filled paths alike, so it is the name and not the markup;
    # `name: "X"` draws. Every other gate is blind —
    # `validate` returns valid:true, the schema types the name as a bare string, and a blank
    # reads as a spacing bug in a screenshot — which is why this is an ERROR rather than a
    # warning: it is a hard render failure that only a device or a careful eye can otherwise
    # catch. Scoped to `type: "phosphor"`: a `custom` icon renders from its own declared `raw`,
    # so any name is legal there (the catalog's `spinner1` is one).
    # Calibrated: all 12 distinct icons across the tracked and raw corpus resolve, as do all
    # those in `component-catalog.json` — so it is silent on real builder output and on the
    # templates the skill tells an agent to fill first.
    if _icons is not None:
        unknown = set()

        def _phosphor(o):
            for key in ('icon', 'leadingIcon'):
                ic = o.get(key)
                if not isinstance(ic, dict) or ic.get('type') != 'phosphor':
                    continue
                name, weight = ic.get('name'), ic.get('weight')
                if not isinstance(name, str) or not name or weight is None:
                    continue            # a half-written entry is not this check's to report
                if not _icons.has_phosphor(name, weight):
                    unknown.add((name, weight))

        walk(d, _phosphor)
        for name, weight in sorted(unknown):
            others = [w for w in _icons.WEIGHTS if _icons.has_phosphor(name, w)]
            if others:
                bad.append(f'icon {name!r} has no {weight!r} weight in '
                           f'{_icons.pack_version()} — it ships as {", ".join(others)}, and a '
                           f'weight the bundle lacks resolves to nothing')
            else:
                hint = ', '.join(_icons.suggest(name)) or 'nothing close'
                bad.append(f'icon {name!r} is not in {_icons.pack_version()}, so the renderer '
                           f'resolves nothing and it draws BLANK — an authored `raw` does not '
                           f'override the bundle. Did you mean: {hint}?')

    # An `icon` element with a phosphor loader glyph (`Spinner`, `SpinnerGap`, `SpinnerBall`)
    # is a still picture of a loader. It draws in every preview and does not
    # rotate on a device; the loader is the `spinner` element with a custom spinner glyph.
    # Calibrated: none of these names appears in the tracked or raw corpus or in the catalog.
    # `CircleNotch` is not flagged: five agent-built welcome screens use it as decoration.
    if _icons is not None:
        fakes = set()

        def _static_loader(o):
            ic = (o.get('props') or {}).get('icon') if o.get('type') == 'icon' else None
            if isinstance(ic, dict) and ic.get('type') == 'phosphor' \
                    and ic.get('name') in _icons.STATIC_LOADERS:
                fakes.add((o.get('id', '?'), ic['name']))

        walk(d, _static_loader)
        for eid, name in sorted(fakes):
            warn.append(f'icon element {eid} uses {name!r}, a static picture of a loader: it does '
                        f'not rotate on a device. For a loading indicator use the spinner element '
                        f'(flowkit.spinner(\'spinner1\'), or the loader-spinner-label template).')

    refs = set()
    walk(d, lambda o: refs.add(o['id']) if o.get('type') == 'global' else None)
    unref = sorted(set(d.get('components', {})) - refs)
    if unref:
        warn.append(f'components defined but never referenced as global: {unref}')

    # A countdown's digits are rich-text `token` nodes, and the builder only resolves the
    # timer_-prefixed ids. The bare names save and `validate` clean, but the Flow Builder paints
    # them red "Unknown" and the device/preview renders the literal "%hours%". Builder- and
    # device-confirmed: the prefixed ids render live `23:59:59`. A timer lifted from an older
    # template is the usual source of this. Render-wrong-but-publishes, so a warning by the
    # severity rule — but it is the author's to fix if this run wrote it.
    valid_timer_tokens = {'timer_days', 'timer_hours', 'timer_total_hours', 'timer_minutes',
                          'timer_seconds'}
    bad_tokens = []
    def _timer_tokens(o):
        if isinstance(o, dict):
            if o.get('type') == 'token':
                t = (o.get('attrs') or {}).get('token')
                if isinstance(t, str) and t not in valid_timer_tokens:
                    bad_tokens.append(t)
            for v in o.values():
                _timer_tokens(v)
        elif isinstance(o, list):
            for v in o:
                _timer_tokens(v)
    _timer_tokens(d)
    if bad_tokens:
        warn.append(f"timer token(s) {sorted(set(bad_tokens))} are not resolved by the Flow "
                    f"Builder (it shows red 'Unknown', and the device/preview renders the literal "
                    f"'%name%'). Timer tokens carry a timer_ prefix — one of "
                    f"{sorted(valid_timer_tokens)}. If you lifted a timer from "
                    f"component-catalog.json, add the prefix; flowkit.timer_digits() emits it")
    # A `timer` carrying a `timer-end` action and NO children DOES NOT FIRE on a device.
    # Device-confirmed: the childless form leaves an onboarding stuck on its loading screen; the
    # same timer with one child text advances; an isolating probe whose two exits lead to
    # different destinations always takes the manual route, never the timer's. An element with
    # nothing to lay out is one the renderer skips, timer included.
    #
    # Severity is an ERROR, and every other gate is blind: `flows config validate` returns
    # `valid: true` for both forms, the schema check passes both, and `config preview` NEVER
    # NAVIGATES for any reason -- so a working timer and a dead one produce the identical local
    # observation. The failure is silent, terminal (the flow has no other way off that screen
    # unless the author happened to add one) and only visible on hardware.
    #
    # A childless timer is not a device-verified shape: a device check run with diagnostic
    # digits added verifies the instrumented shape, not the one without them.
    for s in d.get('screens') or []:
        for eid_, e in (s.get('elements', {}).get('map') or {}).items():
            if e.get('type') != 'timer':
                continue
            fires = any(i.get('trigger') == 'timer-end' and (i.get('actions') or [])
                        for i in (e.get('interactions') or []))
            if not fires:
                continue
            def _children_of(nid, root=s.get('elements', {}).get('hierarchy') or {}):
                found = []
                def w(n):
                    if n.get('id') == nid:
                        found.extend(n.get('children') or [])
                        return True
                    return any(w(c) for c in (n.get('children') or []))
                w(root)
                return found
            # A child is not enough: on a device, a timer whose only child is a logo or a
            # plain sentence does not fire either. It fires once a text inside it carries its
            # own digits (a `timer_*` token), and those digits may be coloured like the
            # background, which keeps the delay invisible and still fires.
            m_ = s.get('elements', {}).get('map') or {}
            def _has_digits(nodes):
                for n in nodes:
                    el = m_.get(n.get('id')) or {}
                    if el.get('type') == 'text' and '"timer_' in json.dumps(el.get('props', {}).get('content')):
                        return True
                    if _has_digits(n.get('children') or []):
                        return True
                return False
            kids_ = _children_of(eid_)
            if not _has_digits(kids_):
                bad.append(
                    f'screen {s["id"]}: timer {eid_} has a timer-end action but no text inside it '
                    f'showing its digits, so it does not fire on a device and the flow stops on '
                    f'this screen ({"no children at all" if not kids_ else "a logo or plain text is not enough"}). '
                    f'Put a timer_digits() text inside it; to keep the delay invisible, colour the '
                    f'digits like the background. Neither validate nor preview can see this')

    # An `until_date` timer counts down to `endDate` ({date, time, timeZone}). The schema keeps
    # `date` optional so a builder draft can save without one, but publish refuses the flow when
    # the date is missing, or the date, time or zone is not valid -- so the agent's own config
    # must carry a full end. A past date is valid (the timer shows zero). The zone is an IANA name,
    # `UTC`, or `local` (each device's own clock).
    def _end_date_problem(end):
        import datetime
        if not isinstance(end, dict) or not end.get('date'):
            return 'has no end date (endDate.date)'
        date_, time_, zone_ = end.get('date'), end.get('time'), end.get('timeZone')
        try:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(date_)):
                raise ValueError
            datetime.date.fromisoformat(date_)
        except ValueError:
            return f'has an end date {date_!r} that is not a real YYYY-MM-DD date'
        if not isinstance(time_, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', time_):
            return f'has an end time {time_!r} that is not HH:mm (00:00-23:59)'
        if not zone_:
            return 'has no time zone (endDate.timeZone)'
        if zone_ not in ('local', 'UTC'):
            try:
                import zoneinfo
                zoneinfo.ZoneInfo(zone_)
            except ImportError:
                pass
            except Exception:
                return f"has a time zone {zone_!r} that is not an IANA zone name, 'UTC' or 'local'"
        return None
    _containers = [(f'screen {s.get("id")}', s.get('elements', {}).get('map') or {})
                   for s in d.get('screens') or []]
    _containers += [(f'component {cid}', (c or {}).get('map') or {})
                    for cid, c in (d.get('components') or {}).items() if isinstance(c, dict)]
    for where, m_ in _containers:
        for eid_, e in m_.items():
            if e.get('type') != 'timer' or (e.get('props') or {}).get('behavior') != 'until_date':
                continue
            problem = _end_date_problem((e.get('props') or {}).get('endDate'))
            if problem:
                bad.append(f'{where}: timer {eid_} counts down to a date (until_date) but '
                           f'{problem}, so publish refuses the flow. Set it with '
                           f'flowkit.timer_end_date(date, time, time_zone=...)')

    # `footer` is the pinned bottom bar, and all three of these come from rendering one screen
    # eight ways. The element is lifted out of the flow and pinned to the
    # viewport bottom; the same props under `type: "stack"` land below the fold.
    for s in d.get('screens', []):
        m = s['elements']['map']
        feet = [k for k, e in m.items() if e.get('type') == 'footer']
        # A SECOND footer drew zero pixels — not misplaced, absent. Certainly broken, so an error.
        if len(feet) > 1:
            bad.append(f'screen {s["id"]}: {len(feet)} footer elements ({sorted(feet)}) — a '
                       f'second footer draws NOTHING. Put the CTA and the legal row inside one '
                       f'footer as children.')
        # A footer overlays the scrolling content, so with no fill the content passes visibly
        # behind the CTA. Legal (and fine on a short screen over a matching background), hence a
        # warning — but on a scrollable screen it is the defect that gets misread as a docking bug.
        for k in feet:
            if not (m[k].get('props') or {}).get('fill'):
                warn.append(f'screen {s["id"]}: footer {k} has no fill, and a footer overlays the '
                            f'scrolling content — the content will show through the bar')
            # DEVICE-CONFIRMED: beside a footer, a fill-height root child is sized as if the
            # footer were not there, so the footer covers the content under it until the user
            # scrolls. The preview reserves the footer and draws it correctly, so no render shows
            # it before a publish: an error, as `flowkit.screen()` refuses the same pair. A flow
            # that already had it is listed under ALREADY IN against its `--baseline`.
            fills = [c['id'] for c in s['elements']['hierarchy'].get('children') or []
                     if ((m.get(c['id'], {}).get('props') or {}).get('height') or {}).get('type') == 'fill']
            if fills:
                bad.append(f'screen {s["id"]}: footer {k} beside the fill-height root child '
                           f'{fills[0]} — on a device the fill child ignores the footer, so the '
                           f'footer covers the content under it until the user scrolls (the '
                           f'preview cannot show this). Keep the fill and put the bar in flow as '
                           f'the last root child, or keep the footer and drop the fill')
            pos = ((m[k].get('props') or {}).get('position') or {}).get('type')
            if pos and pos != 'relative':
                warn.append(f'screen {s["id"]}: footer {k} is positioned {pos!r} — a footer is '
                            f'already pinned, and positioning one is the fake-footer shape')
        # The FAKE FOOTER: an empty `fixed` stack carrying a fill, parked behind separately
        # docked elements to fake an opaque bar. It reproduces the fill and the position and none
        # of the pinning, and every other gate here passes it. Warning, because an empty fixed
        # filled stack is legal (a divider, a scrim) — but on a screen with no footer and other
        # docked siblings it is almost always this.
        kids = set()
        def _kids(n, _k=kids):
            for c in n.get('children') or []:
                _k.add(c['id'])
                _kids(c)
        _kids(s['elements']['hierarchy'])
        for k, e in m.items():
            props = e.get('props') or {}
            if (e.get('type') == 'stack' and not feet
                    and (props.get('position') or {}).get('type') == 'fixed'
                    and props.get('fill') and not e.get('interactions')):
                # childless in the hierarchy = a backing plate rather than a real container
                def _has_children(nid, node=s['elements']['hierarchy']):
                    found = []
                    def w(n):
                        if n.get('id') == nid:
                            found.append(bool(n.get('children')))
                        for c in n.get('children') or []:
                            w(c)
                    w(node)
                    return any(found)
                if not _has_children(k):
                    warn.append(
                        f'screen {s["id"]}: {k} is an empty `fixed` stack with a fill and no '
                        f'interaction, and this screen has no footer — that is the "fake footer" '
                        f'shape (a backing plate behind docked elements). The pinned opaque bar '
                        f'is a `footer` element; see patterns.md')
                else:
                    # The commoner fake footer, and the one authors produce unprompted: not an
                    # empty plate but a full-bleed `fixed` container with a fill
                    # and no action of its own, holding the legal links. Keyed on full-bleed
                    # (left+right+bottom all 0) so a real docked CTA at {left:24,right:24,bottom:N}
                    # -- the shape three real exports carry -- does not trip it.
                    pos = props.get('position') or {}
                    if all(pos.get(x) == 0 for x in ('left', 'right', 'bottom')):
                        warn.append(
                            f'screen {s["id"]}: {k} is a full-bleed `fixed` bar with a fill and no '
                            f'action of its own, on a screen with no footer — that is a hand-built '
                            f'footer. A `footer` element pins itself, needs no offsets, and needs '
                            f'no `padding.bottom` reservation (authoring one adds dead space at '
                            f'full scroll); see patterns.md')

    # A TALL PHONE'S EXTRA HEIGHT needs one place to go. A vertical scrollable screen's content is
    # at least the viewport tall on a device (the transformer's min-screen mode), so on a tall
    # phone a top-aligned `gap` root with the bar as its last child leaves the surplus as a dead
    # band UNDER the bar — device-confirmed, and the layout users report as "does not adapt to
    # screen sizes". Any one of a footer, a root spread, a fill-height root child or a
    # centre/end alignment gives the surplus a place. Warning: a screen taller than every phone
    # never has a surplus. The config bounds the height from below -- fixed heights, one line per
    # text, padding and gaps, children of a vertical stack stacked -- and a bound past the tallest
    # phone skips the screen; it fired on a long scrollable screen. Short of that bound only a
    # render on a tall frame can tell, so the message says how.
    TALLEST_PHONE = 956            # a Pro Max, the tallest frame patterns.md plans for
    typo = {t.get('id'): t.get('settings') or {}
            for t in (d.get('theme') or {}).get('typography') or [] if isinstance(t, dict)}

    def _pt(v):
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0

    def _obj(v):
        return v if isinstance(v, dict) else {}

    def _min_h(n, m):
        """A lower bound on an in-flow node's height, from what the config fixes. Every prop is
        read through `_obj`: real exports carry `visibility: "hidden"`, a bare-number `padding`
        and a list one."""
        e = _obj(m.get(n.get('id')))
        pr = _obj(e.get('props'))
        vis = pr.get('visibility')
        vis = vis.get('type', 'visible') if isinstance(vis, dict) else vis or 'visible'
        if (n.get('type') == 'global' or vis != 'visible'
                or _obj(pr.get('position')).get('type', 'relative') != 'relative'):
            return 0
        mg = _obj(pr.get('margin'))
        pad = _obj(pr.get('padding'))
        own = _pt(mg.get('top')) + _pt(mg.get('bottom'))
        h = _obj(pr.get('height'))
        if h.get('type') == 'fixed':
            return _pt(h.get('value')) + own
        if e.get('type') == 'text':
            f = _obj(pr.get('font'))
            st = _obj(typo.get(f.get('preset')) if isinstance(f.get('preset'), str) else None)
            line = [x for x in (f.get('size') or st.get('size'), f.get('lineHeight') or st.get('lineHeight'))
                    if _pt(x) > 4]     # a lineHeight of 1.2 is a multiplier, not points
            return (min(line) if line else 0) + own
        kids = [_min_h(c, m) for c in n.get('children') or [] if isinstance(c, dict)]
        lay = _obj(pr.get('layout'))
        # Tab panes and carousel slides show one at a time, whatever direction the wrapper says.
        if lay.get('direction') == 'vertical' and e.get('type') not in ('tab-content-wrapper',
                                                                         'carousel'):
            inner = sum(kids) + _pt(_obj(lay.get('distribution')).get('gap')) * max(0, len(kids) - 1)
        else:
            inner = max(kids, default=0)
        return inner + _pt(pad.get('top')) + _pt(pad.get('bottom')) + own

    for s in d.get('screens', []):
        props = s.get('props') or {}
        lay = props.get('layout') if isinstance(props.get('layout'), dict) else {}
        if props.get('scrollable') is not True or lay.get('direction', 'vertical') != 'vertical':
            continue
        m = s['elements']['map']
        roots = [c for c in s['elements']['hierarchy'].get('children') or []
                 if ((m.get(c['id'], {}).get('props') or {}).get('position') or {}).get('type',
                                                                                 'relative') == 'relative']
        # One relative root child is the whole screen, not content-plus-bar; a docked (`fixed`)
        # bar is already pinned to the bottom, which is how three real exports place their CTAs.
        if len(roots) < 2 or any(
                m.get(c['id'], {}).get('type') in ('footer', 'sliding-sheet')
                or ((m.get(c['id'], {}).get('props') or {}).get('position') or {}).get('type') == 'fixed'
                for c in s['elements']['hierarchy'].get('children') or []):
            continue
        if ((lay.get('distribution') or {}).get('type', 'gap') != 'gap'
                or lay.get('alignV') in ('center', 'end')
                or any(((m.get(c['id'], {}).get('props') or {}).get('height') or {}).get('type') == 'fill'
                       for c in roots)):
            continue
        def _tappable(n):
            if m.get(n['id'], {}).get('interactions'):
                return True
            return any(_tappable(c) for c in n.get('children') or [])
        pad = _obj(props.get('padding'))
        least = (sum(_min_h(c, m) for c in roots)
                 + _pt(_obj(lay.get('distribution')).get('gap')) * (len(roots) - 1)
                 + _pt(pad.get('top')) + _pt(pad.get('bottom')))
        if least > TALLEST_PHONE:
            continue                 # it scrolls on every phone, so there is no surplus
        if _tappable(roots[-1]):
            warn.append(
                f'screen {s["id"]}: nothing takes a tall phone\'s extra height, so it lands as a '
                f'dead band under {roots[-1]["id"]}. Give it one place: a fill height on the hero '
                f'(a direct child of the root), or with no hero to the headline block at fill height. Then '
                f'render it with DEVICE=google-pixel-9 and DEVICE=iphone-se-3; see patterns.md. '
                f'Exception: content taller than a phone scrolls and leaves no surplus (the config '
                f'fixes at least {round(least)}pt here; a Pro Max is {TALLEST_PHONE}pt). If '
                f'{roots[-1]["id"]} is cut off at the bottom of the 924pt google-pixel-9 render, '
                f'this is that screen: leave its layout as it is')

    # A SPREAD ACROSS A LIST: space-* on a fill-height stack spreads every row apart on a tall
    # phone — the second shape users report. A fixed-height card spreading its own title and
    # price is deliberate and stays silent.
    for s in d.get('screens', []):
        m = s['elements']['map']
        def _spread(n):
            for c in n.get('children') or []:
                p = m.get(c['id'], {}).get('props') or {}
                lay = p.get('layout') if isinstance(p.get('layout'), dict) else {}
                if ((lay.get('distribution') or {}).get('type', 'gap') != 'gap'
                        and (p.get('height') or {}).get('type') == 'fill'
                        and len(c.get('children') or []) >= 3):
                    warn.append(
                        f'screen {s["id"]}: {c["id"]} spreads its {len(c["children"])} children '
                        f'with {lay["distribution"]["type"]} at fill height, so on a tall phone '
                        f'the gaps between them grow. Give the extra height one seam instead; see '
                        f'patterns.md')
                _spread(c)
        _spread(s['elements']['hierarchy'])

    # A FAKE CAROUSEL or FAKE PROGRESS BAR: a slider or a step indicator faked as a static card
    # plus a hand-built indicator row. The real `carousel` is swipeable and renders its OWN dots
    # (props.dots: {size, color, activeColor}); the real `progress-bar` is a `components` entry
    # wired per screen via props.progressBar -- both advance, hand-built dots do not (one
    # slide/step ever shows and the dots are inert). Same class as the fake footer and the fake
    # spinner, and no other gate sees it.
    #
    # WIDE ON PURPOSE. Keyed on ONE shape -- >=3 leaf `stack`s, both axes fixed and EQUAL, <=12,
    # rounded -- the check catches 1 of 7 fakes rebuilt from
    # `tests/fixtures/reviews-carousel.json`. The six misses are all natural authoring choices,
    # not exotic ones: an active dot drawn as a wider PILL (the commonest indicator design), dots drawn
    # as small phosphor `Circle` ICONS (natural in a catalog carrying 61 phosphor icons), dots as
    # one TEXT node of bullet glyphs, dots one size over the <=12 cap, a two-slide carousel, and
    # -- with no dots at all to key on -- a horizontal row of fixed-width cards wider than the
    # screen, which is the "swipeable cards" ask faked as a static row.
    #
    # Severity is an ERROR for the indicator-row families: neither the SKILL.md rule nor a
    # warning stops this trap, which is this repo's own trigger for escalating a rule to a
    # mechanical guard. The message names the two legal
    # alternatives, so it is actionable rather than merely disapproving. The overflow-row family
    # stays a WARNING -- it is the one family whose fix may legitimately be a layout change
    # rather than a carousel.
    DOT_GLYPHS = set('•‣●○▪▫⚫⚪·∙‧・')
    DOT_ICONS = {'circle', 'dot', 'dotoutline'}
    VIEWPORT_PT = 430          # the widest common device; a row past this overflows everywhere

    def _sz(pr, axis):
        v = (pr.get(axis) or {})
        return v.get('value') if v.get('type') == 'fixed' else None

    def _dot_stack(e):
        """A leaf stack small and round enough to be an indicator dot.

        Height is the anchor and width is allowed to run to 3x it, because the ACTIVE dot is
        very often drawn as a pill. Requiring width == height would let that shape through:
        with one pill among three dots only two equal dots remain, and a `>= 3` count never
        fires.
        """
        if e.get('type') != 'stack' or e.get('children'):
            return False
        pr = e.get('props') or {}
        w, h = _sz(pr, 'width'), _sz(pr, 'height')
        if not isinstance(w, (int, float)) or not isinstance(h, (int, float)):
            return False
        return (h <= 14 and w <= max(3 * h, 12) and bool(pr.get('borderRadius')))

    def _dot_icon(e):
        if e.get('type') != 'icon' or e.get('children'):
            return False
        ic = (e.get('props') or {}).get('icon') or {}
        return (str(ic.get('name', '')).lower() in DOT_ICONS
                and (ic.get('size') or 0) <= 16)

    def _dot_text(e):
        """A whole text node whose visible characters are only bullet glyphs -- `● ○ ○`.

        One locale at a time: joined across locales, a single `·` separator in a three-language
        flow counted as three bullets and fired as a whole indicator row.
        """
        if e.get('type') != 'text':
            return False

        def _grab(o, chars):
            # ONLY the `text` key of a span, never every string in the subtree: a rich-text
            # node carries 'paragraph' and 'text' as TYPE names, and collecting those made
            # every dot row look like ordinary prose.
            if isinstance(o, dict):
                if isinstance(o.get('text'), str):
                    chars.append(o['text'])
                for v in o.values():
                    _grab(v, chars)
            elif isinstance(o, list):
                for v in o:
                    _grab(v, chars)
            return chars

        content = (e.get('props') or {}).get('content')
        if isinstance(content, dict) and isinstance(content.get('values'), dict):
            values = list(content['values'].values())
        else:
            values = [content]
        for v in values:
            s = v if isinstance(v, str) else ''.join(_grab(v, []))   # a catalog template's bare string
            visible = [c for c in s if not c.isspace()]
            if len(visible) >= 3 and all(c in DOT_GLYPHS for c in visible):
                return True
        return False

    def _dotlike(e):
        return _dot_stack(e) or _dot_icon(e) or _dot_text(e)

    # STEP INDICATOR GUARD. A fake slider is one frozen screen; a step indicator is the
    # same row on several screens with the active marker somewhere else on each ("step 1
    # of 3", "step 2 of 3"). Both signals required, so a fake slider copied unchanged
    # onto two screens still fires. Without it, a real onboarding whose three "Progress
    # dots" pills (the wide one moving 1 -> 2 -> 3 over three screens) errors three
    # times here -- and flow-audit reports a failing ERROR as a blocker.
    def _row_marker(n, m):
        kids = [c['id'] for c in n.get('children') or []]
        sig = [(json.dumps(((m.get(k) or {}).get('props') or {}).get('width'), sort_keys=True),
                json.dumps(((m.get(k) or {}).get('props') or {}).get('fill'), sort_keys=True))
               for k in kids]
        odd = [i for i, x in enumerate(sig) if sig.count(x) == 1]
        if len(odd) == 2 and len(kids) == 2:
            # Two markers that differ are both unique: take the one with the smaller
            # signature, the same marker on every screen, so its index moves with the step.
            odd = [sig.index(min(sig))]
        # The row's look (its kinds of marker) joins the key: rows that only share a length,
        # say two unrelated three-child stacks, are not the same row on two screens.
        return (len(kids), tuple(sorted(set(sig)))), (odd[0] if len(odd) == 1 else None)

    _rows = {}
    for _s in d.get('screens', []):
        _m = _s['elements']['map']

        def _collect(n):
            kids = n.get('children') or []
            # A marker may hold children (a chip with the step number): only the row's
            # dot leaves must be leaves, so the guard sees the whole row either way.
            if len(kids) >= 2 and any(not c.get('children') for c in kids):
                ln, odd = _row_marker(n, _m)
                if odd is not None:
                    _rows.setdefault(ln, []).append((_s['id'], n.get('id'), odd))
            for c in kids:
                _collect(c)
        _collect(_s['elements'].get('hierarchy') or {})
    step_rows = set()
    for _found in _rows.values():
        if (len({sid for sid, _, _ in _found}) >= 2
                and len({odd for _, _, odd in _found}) >= 2):
            step_rows.update(nid for _, nid, _ in _found)

    for s in d.get('screens', []):
        m = s['elements']['map']
        if any(e.get('type') == 'carousel' for e in m.values()):
            continue
        # Walk the hierarchy; at every node look at its DIRECT children. Screen-wide counting
        # trips on list bullet dots (one dot per list row, each in its own parent), a real
        # false positive on a live flow; requiring one shared parent drops those
        # and still catches the indicator row, whose dots are always siblings.
        def _walk(n):
            kids = n.get('children') or []
            leaves = [(c['id'], m.get(c['id'], {})) for c in kids if not c.get('children')]
            dots = sorted(i for i, e in leaves if _dotlike(e))
            # One text node of bullet glyphs IS the whole indicator row, so it counts alone.
            solo_text = any(_dot_text(e) for _, e in leaves)

            # ARTWORK GUARD. An indicator row encodes POSITION with interchangeable markers, so
            # its dots come in at most two heights (active and inactive). A row of small bars in
            # many heights encodes MAGNITUDE -- an audio waveform, an equalizer, a sparkline --
            # and no `carousel` could replace it: there is no slide to page through.
            #
            # The separation is total: every stack-based fake in tests/test-fake-carousel.py
            # has exactly ONE distinct height, the wider-pill case included (its WIDTH differs,
            # its height does not), while a waveform read off a real reference has NINE. Without
            # this guard a waveform is a false positive at ERROR severity, and authors damage
            # real artwork to quiet it. A guard calibrated against a single remembered shape
            # tests the memory, not the trap.
            _dot_h = {_sz((m.get(i) or {}).get('props') or {}, 'height') for i in dots}
            _dot_h = {h for h in _dot_h if isinstance(h, (int, float))}
            if len(_dot_h) > 2 and not solo_text:
                dots = []
            # COLUMN GUARD. An indicator row runs across the screen, as a carousel pages. Equal
            # small blocks stacked in a vertical column are one bar of an equalizer or a level
            # meter, artwork with no slide to page through.
            _lay = ((m.get(n.get('id')) or {}).get('props') or {}).get('layout')
            if isinstance(_lay, dict) and _lay.get('direction') == 'vertical':
                dots = []
            # SEPARATOR GUARD. `Restore · Terms · Privacy` puts one dot in each GAP between items
            # that carry text, and patterns.md names that link row as legitimate; a small rounded
            # stack or a phosphor `Dot` is the natural way to draw its separators. An indicator
            # row's dots sit side by side, so a row where every dot has a text-bearing item on
            # both sides is a separated list, not a pager.
            _at = {c['id']: i for i, c in enumerate(kids)}

            def _texty(c):
                ce = m.get(c.get('id')) or {}
                if ce.get('type') == 'text' and not _dot_text(ce):
                    return True
                return any(_texty(g) for g in c.get('children') or [])
            if dots and all(0 < _at[i] < len(kids) - 1
                            and kids[_at[i] - 1]['id'] not in dots and _texty(kids[_at[i] - 1])
                            and kids[_at[i] + 1]['id'] not in dots and _texty(kids[_at[i] + 1])
                            for i in dots):
                dots = []
            # TWO is the floor, not three: a two-slide carousel gets two dots, and `>= 3` would
            # let that through. Silent at this threshold on all 12 real configs
            # (7 tracked fixtures + 5 raw exports), so the looser count costs no false positive.
            if n.get('id') in step_rows:
                dots, solo_text = [], False
            if len(dots) >= 2 or solo_text:
                bad.append(
                    f'screen {s["id"]}: {len(dots)} hand-built indicator dot(s) ({dots}) under '
                    f'one parent and no `carousel` element — a FAKE CAROUSEL or fake progress '
                    f'indicator (a static card/row with decorative dots). It shows ONE frozen '
                    f'slide, does not swipe, and the dots never move. Use the real `carousel` '
                    f'(swipeable, and it draws its own dots from props.dots — delete these) or '
                    f'the `progress-bar` component. `component-catalog.json` has a filled '
                    f'`reviews-carousel` template and `flowkit.carousel()` builds one. See '
                    f'patterns.md')
            # No dots to key on: a horizontal row of equal fixed-width cards WIDER than the
            # screen is the peek layout of a carousel, hand-built. There is no horizontal
            # scroll container in this format, so an overflowing fixed row is clipped content
            # whichever way you read it.
            pn = m.get(n.get('id'), {})
            # `props.layout` is NOT always an object: on a `text` element it is the bare string
            # 'auto-height'. Assuming a dict here crashed the whole checker on every real config.
            lay = (pn.get('props') or {}).get('layout')
            lay = lay if isinstance(lay, dict) else {}
            if lay.get('direction') == 'horizontal':
                cards = [(c['id'], m.get(c['id'], {})) for c in kids]
                widths = [_sz((e.get('props') or {}), 'width') for _, e in cards
                          if e.get('type') == 'stack']
                widths = [w for w in widths if isinstance(w, (int, float))]
                dist = lay.get('distribution')
                gap = (dist.get('gap') if isinstance(dist, dict) else lay.get('gap')) or 0
                if (len(widths) >= 2 and len(set(widths)) == 1
                        and sum(widths) + gap * (len(widths) - 1) > VIEWPORT_PT):
                    warn.append(
                        f'screen {s["id"]}: {n.get("id")} is a horizontal row of {len(widths)} '
                        f'equal fixed-width cards ({widths[0]}pt each) totalling more than the '
                        f'{VIEWPORT_PT}pt viewport, on a screen with no `carousel` — that is a '
                        f'swipeable row hand-built as a static one, and the overflow is simply '
                        f'clipped (there is no horizontal scroll container). Use the real '
                        f'`carousel`; see patterns.md')
            for c in kids:
                _walk(c)
        _walk(s['elements']['hierarchy'])

    # A SELECTION THAT CANNOT BE SEEN. A `product` / `selectable` / `tab-item` group changes
    # which member is selected on tap, but the LOOK only follows if something in the member's
    # subtree carries `propsByState.selected`. Style the members differently in their BASE props
    # instead -- the violet card violet, the muted card muted -- and the selected member is
    # whichever one you drew that way, forever: tapping flips the internal selection and nothing
    # on screen moves. The user-visible symptom is "the card just blinks and nothing changes".
    #
    # `patterns.md` states the rule in words -- "Put the selected LOOK in `propsByState`, never
    # on whichever card starts selected" -- and it is read past anyway, because a reference
    # screenshot shows one card highlighted and copying a static image literally bakes in the
    # one frame it can show. A prose rule that is documented AND still defeated is this repo's
    # trigger for a mechanical guard.
    #
    # NOTHING else sees it: `flows config validate` returns valid (the document is well formed),
    # the schema check passes (both shapes are legal), and `config preview` draws a single frame
    # in which the baked-in look and the state-driven look are pixel-identical.
    for s in d.get('screens', []):
        m = s['elements']['map']
        for g in (s.get('selectableGroups') or []):
            gid = g.get('id')
            members = [(k, e) for k, e in m.items()
                       if (e.get('props') or {}).get('groupId') == gid]
            if len(members) < 2:
                continue

            def _subtree(root_id):
                """Every element id under `root_id`, itself included."""
                out, node = [], None

                def find(n):
                    nonlocal node
                    if n.get('id') == root_id:
                        node = n
                    for c in n.get('children') or []:
                        find(c)
                find(s['elements']['hierarchy'])

                def collect(n):
                    out.append(n['id'])
                    for c in n.get('children') or []:
                        collect(c)
                if node:
                    collect(node)
                return out

            def _looks(eid):
                """The base props a reader would call 'the styling' of this member."""
                pr = m.get(eid, {}).get('props') or {}
                return json.dumps({k: pr.get(k) for k in ('fill', 'border', 'color')},
                                  sort_keys=True)

            has_state = False
            for k, _ in members:
                for eid in _subtree(k):
                    if ((m.get(eid, {}).get('propsByState') or {}).get('selected')) is not None:
                        has_state = True
                        break
                if has_state:
                    break
            if has_state:
                continue

            distinct = {_looks(k) for k, _ in members}
            names = sorted(k for k, _ in members)
            if len(distinct) > 1:
                bad.append(
                    f'screen {s["id"]}: group {gid!r} styles its members differently in their '
                    f'BASE props ({len(members)} members, {len(distinct)} distinct looks) and '
                    f'nothing in them carries `propsByState.selected` — the selected look is '
                    f'baked into one member, so tapping changes the selection and NOTHING on '
                    f'screen changes. Give every member the same base look and put the selected '
                    f'one in `propsByState.selected`; `default: true` picks which starts '
                    f'selected, not how it looks. Members: {names}. See patterns.md')
            else:
                warn.append(
                    f'screen {s["id"]}: group {gid!r} has {len(members)} members that look '
                    f'identical and nothing carries `propsByState.selected`, so a user cannot '
                    f'tell which one is selected. If the design marks selection some other way '
                    f'(a radio dot with its own state) this is fine. Members: {names}')
    # A STATE OVERRIDE THAT DROPS A SUB-FIELD. A prop in `propsByState.<state>` replaces the base
    # prop whole, on device and in the preview alike: a key it leaves out falls back to its
    # default, it is not inherited (flow-schema.md, trap 17). A delta override (`font: {weight}`
    # over `font: {preset}`) therefore loses the preset. Every state override in every real
    # export and catalog template repeats each key of the base prop it replaces (407 of 407),
    # so this never fires on builder output. A colour switched to another variant (`type`
    # differs) is a new value, not a partial one. Two left-out keys draw the same and are not
    # reported, because flagging them is a false positive: `font.preset` when the override sets
    # its own `size` (a manual font in place of the preset), and `border.style`
    # (only `none` changes the drawing). `layout.adaptive` is read from the base props only, and
    # the builder never writes it into a state, so a state's layout without it drops nothing.
    for where, k, e in iter_elements(d):
        base = e.get('props') or {}
        for state, over in ((e.get('propsByState') or {}).items()):
            dropped = []
            for name, v in (over or {}).items():
                b = base.get(name)
                if not (isinstance(b, dict) and isinstance(v, dict)):
                    continue
                if 'type' in b and 'type' in v and b['type'] != v['type']:
                    continue
                dropped += [f'{name}.{x}' for x in b if x not in v
                            and not (name == 'font' and x == 'preset' and 'size' in v)
                            and not (name == 'border' and x == 'style')
                            and not (name == 'layout' and x == 'adaptive')]
            if dropped:
                warn.append(
                    f'{where}: {k} `propsByState.{state}` leaves out {", ".join(dropped)} — a '
                    f'state replaces each prop whole, so the left-out key falls back to its '
                    f'default in that state instead of keeping the base value. Repeat it in the '
                    f'override. See flow-schema.md, trap 17')
    inline_color_findings(d, bad, warn, baseline_spans)
    # A `product` ELEMENT WITH NOTHING IN IT. The single-plan shape where the plan's name and price
    # are loose text beside an empty (often hidden) `product` "attach point". The builder draws the
    # empty element as a 1x1 box the user has to find and delete by hand, while `config preview`
    # collapses it. On a device it has no size (the transformer emits an empty box sized 0 on
    # every hug axis) but it still takes its stack gap, so in a stack with a gap the content
    # around it sits one gap further apart. It can be deliberate: a product element is what
    # declares a product on the screen, so an empty one may exist only so another element's
    # price can name that product.
    # Zero real exports and zero catalog templates contain one, so it is never builder output.
    for s in d.get('screens', []):
        m = s['elements']['map']

        def _empty_products(n):
            if (m.get(n.get('id'), {}).get('type') == 'product'
                    and not n.get('children')):
                warn.append(
                    f'screen {s["id"]}: {n["id"]} is a `product` element with no children. On a '
                    f'device it has no size but still takes its stack gap, so the content around '
                    f'it sits one gap further apart; the builder shows it as a 1x1 box and the '
                    f'preview hides it. If you are building the screen, move the text that names and '
                    f'prices the plan INSIDE this element and delete the empty one — on a '
                    f'single-plan screen that text block is the product. If it came with the '
                    f'flow, it may be there only so another price can name this product: ask '
                    f'before changing it. See patterns.md, "A single-plan screen"')
            for c in n.get('children') or []:
                _empty_products(c)
        _empty_products(s['elements']['hierarchy'])

    # A FILL WITH A MIN AND NO MAX. The publish writes a plain fill as `fill_max` and this one as
    # `{min: N}`, which both SDKs size to the content, never under N: it takes none of the free
    # space. `max` beside the `min` keeps it flexible on iOS, so only the min-only form is named.
    for s in d.get('screens', []):
        for eid, el in s['elements']['map'].items():
            pr = _obj(_obj(el).get('props'))
            for axis in ('width', 'height'):
                sz = _obj(pr.get(axis))
                lo = sz.get('min')
                if (sz.get('type') == 'fill' and isinstance(lo, (int, float))
                        and not isinstance(lo, bool) and sz.get('max') is None):
                    warn.append(
                        f'screen {s["id"]}: {eid} has a fill {axis} with min {lo}, which publishes '
                        f'as a minimum {axis}: on the device it is its content\'s {axis}, at least '
                        f'{lo}, and takes none of the free space. For an element that takes the '
                        f'space, drop the min; for one that never goes under {lo}, use hug with '
                        f'that min')

    # A CAPPED COLUMN THAT IS NOT A CENTRED COLUMN OF ITS CAP. A fill width with a `max` publishes
    # as `{min: 0, max: N}`. iOS gives the box the offered width up to N whatever its children
    # (device-checked); Android (`widthIn(0, N)`, read from source) sizes it to its content in that
    # range, so it reaches N only through a child whose width is an uncapped fill. And only a
    # parent with `alignH: center` puts it in the middle of a wider screen.
    def _num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    for s in d.get('screens', []):
        m = s['elements']['map']

        def _w(nid):
            return _obj(_obj(_obj(m.get(nid)).get('props')).get('width'))

        def _capped(n, parent_layout, parent_id):
            w = _w(n.get('id'))
            if w.get('type') == 'fill' and _num(w.get('max')):
                cap, kids = w['max'], n.get('children') or []
                box = isinstance(_obj(_obj(m.get(n.get('id'))).get('props')).get('layout'), dict)
                if box and not any(_w(k.get('id')).get('type') == 'fill'
                                   and _w(k.get('id')).get('max') is None for k in kids):
                    warn.append(
                        f'screen {s["id"]}: {n["id"]} has a fill width with max {cap} and no child '
                        f'whose width is fill: on Android it is its content\'s width, up to {cap}; '
                        f'iOS and the preview draw it {cap} wide. Give one child width fill (a '
                        f'label: width fill and align center)')
                align = _obj(parent_layout).get('alignH', 'start')
                if align != 'center':
                    where = 'the screen' if parent_id == 'root' else parent_id
                    warn.append(
                        f'screen {s["id"]}: {n["id"]} has a fill width with max {cap} inside '
                        f'{where}, whose layout.alignH is {align!r}: on a screen wider than {cap} '
                        f'it sits at that side, not in the middle. Set {where}\'s layout.alignH to center')
            lay = _obj(_obj(m.get(n.get('id'))).get('props')).get('layout')
            for k in n.get('children') or []:
                _capped(k, lay, n.get('id'))

        for k in s['elements']['hierarchy'].get('children') or []:
            _capped(k, _obj(s.get('props')).get('layout'), 'root')

    # A SPREAD STACK WHOSE ONLY FILL CHILDREN ARE CAPPED OR CONDITIONAL. The transformer drops the
    # spacers of a space-between/-around/-evenly stack when at least one child is a plain fill on
    # the main axis (no `min`/`max`, not under a conditional visibility): that child takes all the
    # free space, as on the builder canvas. A capped fill or a conditionally visible one keeps the
    # spacers, and on iOS such a fill child is then exactly as flexible as each spacer, so it gets
    # only an equal share of the free space and its text truncates. `gap` gives it the rest.
    # space-between puts spacers only BETWEEN in-flow children, so a lone one has none.
    for s in d.get('screens', []):
        m = s['elements']['map']

        def _spread_fill(n):
            lay = (m.get(n.get('id'), {}).get('props') or {}).get('layout')
            dist = lay.get('distribution') if isinstance(lay, dict) else None
            kind = dist.get('type') if isinstance(dist, dict) else None
            axis = {'horizontal': 'width', 'vertical': 'height'}.get(
                lay.get('direction') if isinstance(lay, dict) else None)
            kids = n.get('children') or []
            if kind in ('space-between', 'space-around', 'space-evenly') and axis and kids:
                def _fill(c):
                    pr = _obj(_obj(m.get(c.get('id'))).get('props'))
                    sz = _obj(pr.get(axis))
                    if sz.get('type') != 'fill':
                        return None
                    capped = any(isinstance(sz.get(k), (int, float)) and not isinstance(sz.get(k), bool)
                                 for k in ('min', 'max'))
                    cond = _obj(pr.get('visibility')).get('type') == 'conditional'
                    return 'kept' if capped or cond else 'plain'
                fills = [_fill(c) for c in kids]
                in_flow = [c for c in kids if _obj(_obj(_obj(m.get(c.get('id'))).get('props'))
                                                   .get('position')).get('type')
                           not in ('absolute', 'fixed')]
                lone = kind == 'space-between' and len(in_flow) == 1
                if 'kept' in fills and 'plain' not in fills and not lone:
                    warn.append(
                        f'screen {s["id"]}: {n["id"]} is a {kind} stack whose fill-{axis} '
                        f'child is capped (min/max) or conditionally visible, so the spacers '
                        f'stay. On iOS that child gets only an equal share of the free space '
                        f'with the gaps, so its text truncates; the builder gives it the rest. '
                        f'Use a `gap` distribution, or an uncapped, always-visible fill')
            for c in kids:
                _spread_fill(c)
        _spread_fill(s['elements']['hierarchy'])

    # A `const` PURCHASE OF A PRODUCT A `product` ELEMENT ON THE SAME SCREEN ALREADY BINDS. The
    # product is then named twice: swap it on the card in the builder and the button keeps buying
    # the old one, with nothing on screen to show it. A screen with a `product` element buys
    # `<group>.selectedProduct` -- the one real single-card export does, even with one card -- and
    # `const` is for a screen with no `product` element. Zero real exports mix the two.
    for s in d.get('screens', []):
        m = s['elements']['map']
        bound = {}
        for k, e in m.items():
            if e.get('type') == 'product':
                pid = ((e.get('props') or {}).get('product') or {}).get('id')
                if pid:
                    bound[pid] = (e.get('props') or {}).get('groupId')

        def _const_buys(o, eid=None):
            if isinstance(o, dict):
                if o.get('type') == 'purchase':
                    p = (o.get('payload') or {}).get('product') or {}
                    pid = (p.get('value') or {}).get('id') if p.get('type') == 'const' else None
                    if pid in bound:
                        warn.append(
                            f'screen {s["id"]}: {eid} buys product {pid} by `const` while a '
                            f'`product` element on this screen binds the same product. Buy '
                            f'`{bound[pid]}.selectedProduct` instead — named twice, swapping the '
                            f'product on the card in the builder leaves this button buying the '
                            f'old one. See patterns.md, "A single-plan screen"')
                for v in o.values():
                    _const_buys(v, eid)
            elif isinstance(o, list):
                for v in o:
                    _const_buys(v, eid)
        for k, e in m.items():
            _const_buys(e.get('interactions'), k)
    # ---- conditions the transform service compiles: shape, then variable resolution.
    # Both are hard 422s and neither is visible to any other gate — the schema types a
    # condition loosely and `config preview` renders the element in whichever state it draws.
    custom_vars = {v['id'] for v in (d.get('variables') or [])
                   if isinstance(v, dict) and isinstance(v.get('id'), str)}
    locale_ids = device_locale.CODES.keys() - custom_vars
    cond_var_ids = set()
    for sid, eid, where, tree in iter_conditions(d):
        if where.startswith('states['):
            # A state condition with an empty side in any row is dropped whole before the
            # compile, under `&&` and `||` alike, so no row is refused for its shape. Its
            # variables are still resolved first: an undeclared one is `unknown_variable_ref`.
            # The empty id of an untouched row is not a variable and is not resolved.
            cond_var_ids |= {v for v in expr_var_ids(tree, set()) if v}
            blank = blank_operand_path(tree, f'{eid}.{where}', _BLANK_UNARY_SERVICE)
            if blank:
                legacy_blank = blank_operand_path(tree, f'{eid}.{where}', _BLANK_UNARY_SERVICE,
                                                 locale_ids=locale_ids)
                if legacy_blank:
                    warn.append(f'screen {sid}: {legacy_blank} is empty — an unfinished state '
                                f'condition. The service drops the whole condition, so this state never '
                                f'becomes active. Finish it or delete it; if it came with the flow, '
                                f'ask the user which they meant')
                continue
        expr_var_ids(tree, cond_var_ids)
        offending = bad_expr_path(tree, f'{eid}.{where}')
        if offending:
            bad.append(f'screen {sid}: invalid condition expression at {offending} — refused as '
                       f'invalid_visibility_condition / invalid_state_condition. Legal types are '
                       f'{sorted(EXPR_TYPES - COND_ILLEGAL_TYPES)}')
        blank = None if offending else blank_operand_path(tree, f'{eid}.{where}',
                                                         locale_ids=locale_ids)
        if blank:
            warn.append(f'screen {sid}: {blank} is empty — an unfinished condition. It passes '
                        f'`validate` and ships as is: an empty side compares as nothing, so the '
                        f'condition never depends on the user. Finish it or delete it; if it '
                        f'came with the flow, ask the user which they meant')

    # ---- conditional TEXT: a `switch` in an element's props. Each case predicate is checked by
    # the same walker (a bad one is refused as invalid_conditional_text_predicate), and a case
    # with an empty side is compiled as is: `==` between two empties is true, so that case always
    # shows and every case after it and the default never do. Nothing else reports it.
    for s in d.get('screens', []):
        for eid, e in (s.get('elements', {}).get('map') or {}).items():
            seen = set()

            def _switches(o, path):
                if isinstance(o, dict):
                    if o.get('type') == 'switch' and isinstance(o.get('cases'), list):
                        for i, c in enumerate(o['cases']):
                            if not (isinstance(c, list) and len(c) == 2) or i in seen:
                                continue
                            where = f'{eid}.{path}.cases[{i}][0]'
                            off = bad_expr_path(c[0], where)
                            if off:
                                seen.add(i)
                                bad.append(f'screen {s["id"]}: invalid conditional text predicate '
                                           f'at {off} — refused as '
                                           f'invalid_conditional_text_predicate')
                                continue
                            blank = blank_operand_path(c[0], where, locale_ids=locale_ids)
                            if blank:
                                seen.add(i)
                                warn.append(
                                    f'screen {s["id"]}: {eid} conditional text case {i + 1} has an '
                                    f'empty side ({blank}) — an unfinished condition. It ships '
                                    f'as is and an empty side compares as nothing, so with `==` '
                                    f'this case always shows and no case after it, nor the '
                                    f'default, ever does. Finish it or delete it; if it came '
                                    f'with the flow, ask the user which they meant')
                    for k, v in o.items():
                        _switches(v, f'{path}.{k}')
                elif isinstance(o, list):
                    for i, v in enumerate(o):
                        _switches(v, f'{path}[{i}]')
            _switches(e.get('props'), 'props')

    # ---- a conditional screen background (`props.fillRules`, flow-schema.md trap 30). A rule with
    # an unset side or no layers is skipped whole on the device and in the builder. A rule fill
    # with no opaque layer does NOT show the Otherwise behind it: the screen shows black there.
    for s in d.get('screens', []):
        sp = s.get('props') or {}
        rules = sp.get('fillRules')
        if not isinstance(rules, list):
            continue
        usable = {i for i, _ in usable_fill_rules(s)}
        for i, r in enumerate(rules):
            if i not in usable:
                warn.append(f'screen {s.get("id")}: props.fillRules[{i}] is skipped — its '
                            f'condition has an unset side or its fill has no layer. Finish it or '
                            f'delete it; if it came with the flow, ask the user which they meant')
                continue
            for variant in ('light', 'dark'):
                if rule_fill_translucent(r['fill'], palette(d, variant, role='bg')):
                    warn.append(f'screen {s.get("id")}: props.fillRules[{i}].fill has no opaque '
                                f'layer ({variant}) — behind a rule fill the screen shows black, '
                                f'not the Otherwise fill. Put an opaque layer under it in the '
                                f'same rule (trap 30)')
                    break

    # The publish refuses an unresolved id (`unknown_variable_ref`, with the path of the node).
    # The same id in rich text is refused too; the rich-text case stays the warning above.
    all_custom_ids = {(e.get('props') or {}).get('customId')
                      for _, _, e in iter_elements(d) if (e.get('props') or {}).get('customId')}
    system_ids = set(SYSTEM_VARIABLES) - custom_vars
    def variable_resolves(variable_id):
        head = variable_id.split('.')[0]
        product_id = _strip_monthly(head)
        return (variable_id in system_ids or variable_id in locale_ids or variable_id in custom_vars
                or variable_id == 'sdk.version' or head in all_custom_ids or head in group_ids
                or product_id in allprod or product_id in bound_products or head in product_groups)

    for v in sorted(cond_var_ids):
        if variable_resolves(v):
            continue
        bad.append(f'condition variable {v!r} resolves to nothing: no input customId, '
                   f'selectableGroup, bound product or variables[] entry produces it. The '
                   f'publish refuses it (unknown_variable_ref, "Variable ... is not declared in '
                   f'the flow")')

    # System variables: a comparison the SDK can never satisfy, a use in text, a write. The
    # walk covers conditional actions too, which `iter_conditions` does not reach.
    def _system_uses(o):
        t = o.get('type')
        if t in ('==', '!=', 'in', 'notIn'):
            pairs = [(o.get('left'), o.get('right'))]
            if t in ('==', '!='):
                pairs.append((o.get('right'), o.get('left')))
            for var, other in pairs:
                if not isinstance(var, dict) or var.get('type') != 'var':
                    continue
                vid = var.get('variableId')
                if not isinstance(vid, str) or vid not in system_ids:
                    continue
                if not (isinstance(other, dict) and other.get('type') == 'const'):
                    continue
                vals = other.get('value') if t in ('in', 'notIn') else [other.get('value')]
                for val in vals if isinstance(vals, list) else []:
                    if val is not None and val not in SYSTEM_VARIABLES[vid]:
                        bad.append(f'{vid} is compared with {val!r}, which the SDK never reports '
                                   f'(invalid_system_variable_value); use one of '
                                   f'{list(SYSTEM_VARIABLES[vid])}')
        attrs = o.get('attrs')
        vid = attrs.get('variableId') if isinstance(attrs, dict) else None
        if t == 'variable' and isinstance(vid, str) and vid in system_ids:
            bad.append(f'{vid} is in text (unsupported_system_variable_use): '
                       f'a system variable works only in conditions and in a custom '
                       f'element\'s toView row')
        if t == 'setVariable' and isinstance(o.get('payload'), list):
            for asg in o['payload']:
                left = asg.get('left') if isinstance(asg, dict) else None
                vid = left.get('variableId') if isinstance(left, dict) else None
                if isinstance(vid, str) and vid in system_ids:
                    bad.append(f'setVariable action {o.get("id")!r} writes '
                               f'{vid}, which is read-only '
                               f'(invalid_action_payload)')
    walk(d.get('screens') or [], _system_uses)
    walk(d.get('components') or {}, _system_uses)
    if _sdk_version is not None:
        for code, where, message in _sdk_version.issues(d.get('screens'), d.get('components'),
                                                        custom_vars):
            bad.append(f'{where}: {message} ({code})')
    locale_findings = device_locale.issues(d.get('screens') or [], d.get('components'), locale_ids)
    bad.extend(f'{path}: {message} ({code})' for code, path, message in locale_findings)

    # ---- Formula and Date variables (flow-schema.md trap 27). Every finding is a publish
    # refusal, under the service's own code, so each is an ERROR.
    if _formulas is not None:
        for code, where, message in _formulas.issues(d):
            bad.append(f'{message} ({code} at {where})')

    # ---- values the app supplies: `variables[]` entries with `appSet: true` (app-set: the app
    # sends it while the flow is open, and logic reads it) or, on a string, the legacy custom tag
    # field `external: true`, which counts as app-set too. An app-set string is a custom tag in
    # text. The two errors mirror the transform service's own for `external` names
    # (`custom_tag_invalid_name`, `custom_tag_duplicate_name`).
    ext_vars = [v for v in (d.get('variables') or [])
                if isinstance(v, dict) and v.get('external') is True]
    tag_vars = [v for v in (d.get('variables') or []) if is_text_tag(v)]
    tag_name = {v.get('id'): v.get('name') for v in ext_vars
                if v.get('valueType') in TAG_VALUE_TYPES}
    text_tag_name = {v.get('id'): v.get('name') for v in tag_vars}
    for v in (d.get('variables') or []):
        if isinstance(v, dict) and v.get(APP_SET_KEY) is True and not is_app_set(v):
            warn.append(f'variable {v.get("name")!r} carries {APP_SET_KEY}: true but is a '
                        f'{v.get("valueType")!r}; the app sets only a string, a number or a '
                        f'boolean, so the marker is ignored')
    for v in ext_vars:
        if v.get('id') not in tag_name:
            warn.append(f'variable {v.get("name")!r} carries external: true but is a '
                        f'{v.get("valueType")!r}; only a string is a custom tag, so the flag is '
                        f'ignored (custom_tag_non_string). A number or a boolean the app sets '
                        f'carries {APP_SET_KEY}: true and no external')
            continue
        issue = tag_name_issue(v.get('name'))
        if issue:
            bad.append(f'custom tag name {v.get("name")!r} is {issue} (custom_tag_invalid_name): '
                       f'letters, digits, `_`, `-` and dots between parts, and not a tag the SDK '
                       f'resolves itself (PRICE, TITLE, PERCENT, VALUE, TIMER_*, ...)')
    all_names = [v.get('name') for v in (d.get('variables') or []) if isinstance(v, dict)]
    for n in sorted({n for n in tag_name.values() if all_names.count(n) > 1}):
        bad.append(f'custom tag name {n!r} is also used by another variable '
                   f'(custom_tag_duplicate_name): both publish as the same SDK tag, so the app '
                   f'value overrides the other one wherever it is used')
    # The same two rules on an `appSet` string with no `external`. The builder refuses both; the
    # publish takes them without a word, and the text loses its tag and fallback, or the first
    # variable with the name gets every value the app sends.
    for v in tag_vars:
        if v.get('external') is True:
            continue
        issue = tag_name_issue(v.get('name'))
        if issue:
            bad.append(f'app-set string {v.get("name")!r} is {issue} as a custom tag: the builder '
                       f'refuses it, and the publish drops its tag and fallback from the text. '
                       f'Use letters, digits, `_`, `-` and dots between parts, and not a tag the '
                       f'SDK resolves itself (PRICE, TITLE, PERCENT, VALUE, TIMER_*, ...)')
    for n in sorted({v.get('name') for v in (d.get('variables') or []) if is_app_set(v)
                     and v.get('name') not in tag_name.values() and all_names.count(v.get('name')) > 1}):
        bad.append(f'app-set variable name {n!r} (appSet) is also used by another variable: the builder '
                   f'refuses it, and on a device only the first variable with the name gets the '
                   f'value the app sends')
    # A text variable that is not app-set and has no Initial value or assignment: it publishes
    # as a script variable and is blank for every user. Almost always a value the app should
    # supply, missing `appSet: true`; the service publishes it without a word.
    text_var_ids, assigned = set(), set()

    def _walk_vars(o):
        if isinstance(o, dict):
            if o.get('type') == 'variable' and isinstance(o.get('attrs'), dict):
                text_var_ids.add(o['attrs'].get('variableId'))
            if o.get('type') == 'setVariable':
                assigned.update(all_var_ids(o.get('payload')))
            for x in o.values():
                _walk_vars(x)
        elif isinstance(o, list):
            for x in o:
                _walk_vars(x)
    _walk_vars(d)
    for v in d.get('variables') or []:
        if (isinstance(v, dict) and not is_app_set(v)
                and v.get('valueType') != 'formula'      # calculated: it never has a value
                and v.get('value') in ('', None) and v.get('id') in text_var_ids
                and v.get('id') not in assigned):
            warn.append(f'variable {v.get("name") or v.get("id")!r} is shown in text, has no value and '
                        f'nothing sets it, so it is blank on a device. If the app supplies it, make '
                        f'it app-set ({APP_SET_KEY}: true)')
    locs = [l.get('code') if isinstance(l, dict) else l for l in (d.get('locales') or [])]
    if len(locs) > 1:
        # A tag shown in one locale only (a tag per locale) may hold words in that locale. A locale
        # with no value of its own shows the default's, so it shows the default's tags too.
        tag_locales = {}
        loc_ids = [l.get('id') if isinstance(l, dict) else l for l in (d.get('locales') or [])]
        dflt_id = d.get('defaultLocale') or (loc_ids[0] if loc_ids else None)

        def _tag_locales(o):
            if isinstance(o, dict):
                if o.get('_localizable') is True and isinstance(o.get('values'), dict):
                    for loc in loc_ids:
                        val = o['values'].get(loc) or o['values'].get(dflt_id)
                        for i in _var_ids(val):
                            tag_locales.setdefault(i, set()).add(loc)
                for x in o.values():
                    _tag_locales(x)
            elif isinstance(o, list):
                for x in o:
                    _tag_locales(x)
        _tag_locales(d)
        for v in tag_vars:
            # Shown in one locale only (a tag per locale), or in no text at all (logic only).
            if len(tag_locales.get(v.get('id'), ())) <= 1:
                continue
            if (v.get('valueType') == 'string' and isinstance(v.get('value'), str)
                    and re.search(r'[^\W\d_]', v['value'])):
                warn.append(f'custom tag {v.get("name")!r} has the fallback {v["value"]!r} on a flow '
                            f'with {len(locs)} locales. The fallback is one per variable, so every '
                            f'locale shows these words untranslated — use an empty string or a number '
                            f'and build the sentence to read without it')
    empty_tags = {v.get('id') for v in tag_vars if v.get('value') in ('', None)}
    gapped = set()

    def _gap(content, eid, where):
        for i, node in enumerate(content or []):
            if not (isinstance(node, dict) and node.get('type') == 'variable'
                    and (node.get('attrs') or {}).get('variableId') in empty_tags):
                continue
            prev = content[i - 1] if i else None
            nxt = content[i + 1] if i + 1 < len(content) else None
            if ((where, eid) not in gapped and isinstance(prev, dict)
                    and str(prev.get('text', '')).endswith(' ')
                    and isinstance(nxt, dict) and str(nxt.get('text', '')).startswith(' ')):
                gapped.add((where, eid))
                warn.append(f'{where}: {eid} puts custom tag '
                            f'{text_tag_name.get(node["attrs"]["variableId"])!r}, whose fallback is empty, '
                            f'between two spaces — without the app value the line shows a double '
                            f'space. Move the tag to the start of the line or after a colon')
                return

    def _paragraphs(o):
        if isinstance(o, dict):
            if o.get('type') == 'paragraph' and isinstance(o.get('content'), list):
                yield o['content']
            for x in o.values():
                yield from _paragraphs(x)
        elif isinstance(o, list):
            for x in o:
                yield from _paragraphs(x)
    if empty_tags:
        for where, eid, e in iter_elements(d):
            for para in _paragraphs(e.get('props') or {}):
                _gap(para, eid, where)
    # A text whose only variables are native product fields and app-set strings publishes as a
    # product string, which binds no tag: the tag resolver alone fills the tag, and a value the
    # app sends does not show. Another variable, or an intro field, binds the tags to the script.
    declared = {v.get('id') for v in (d.get('variables') or []) if isinstance(v, dict)}

    def _product_field(i):
        return (isinstance(i, str) and i not in declared
                and i.rsplit('.', 1)[-1] in PRODUCT_FIELDS)

    def _text_values(o):
        if isinstance(o, dict):
            if o.get('_localizable') is True and isinstance(o.get('values'), dict):
                yield from o['values'].values()
                return
            for x in o.values():
                yield from _text_values(x)
        elif isinstance(o, list):
            for x in o:
                yield from _text_values(x)
    if text_tag_name:
        for where, eid, e in iter_elements(d):
            if e.get('type') != 'text':
                continue
            for val in _text_values(e.get('props') or {}):
                ids = [i for i in _var_ids(val) if i is not None]
                tags = sorted({text_tag_name[i] for i in ids if i in text_tag_name})
                fields = [i for i in ids if _product_field(i)]
                if (tags and fields
                        and all(i in text_tag_name or _product_field(i) for i in ids)
                        and not any(f.rsplit('.', 1)[-1] in SCRIPT_PRODUCT_FIELDS for f in fields)):
                    warn.append(f'{where}: {eid} shows the app-set string(s) '
                                f'{", ".join(map(repr, tags))} next to a product field, so the '
                                f'text publishes as a product string: there only the tag resolver '
                                f'fills a custom tag, and a value the app sends does not show '
                                f'(the Initial value does). Put the app-set string in a text of its '
                                f'own, or answer it from the app\'s tag resolver')
                    break
    # ---- On app value routes and custom action arguments. Each is a publish refusal.
    var_by_id = {v.get('id'): v for v in (d.get('variables') or []) if isinstance(v, dict)}
    for where, eid, e in iter_elements(d):
        for i, it in enumerate(e.get('interactions') or []):
            if not (isinstance(it, dict) and it.get('trigger') == APP_VALUE_TRIGGER):
                continue
            at = f'{where}: {eid} interactions[{i}] (On app value)'
            target = it.get('variableId')
            if where.startswith('component '):
                bad.append(f'{at} is inside a reusable component. The publish refuses an On app '
                           f'value route there: put it on an element of a screen')
            elif not (isinstance(target, str) and target):
                bad.append(f'{at} names no variable at .variableId. The publish refuses it')
            elif target not in var_by_id:
                bad.append(f'{at} names {target!r}, which is no variables[] entry. The publish '
                           f'refuses it')
            elif not is_app_set(var_by_id[target]):
                bad.append(f'{at} names {var_by_id[target].get("name")!r}, which is not app-set '
                           f'({APP_SET_KEY}: true on a string, number or boolean). The publish '
                           f'refuses it, and the app could never fire it')

    for s in d.get('screens') or []:
        stuck = app_value_only_way_on(s, d.get('components') or {})
        if stuck:
            warn.append(f'screen {s.get("id")}: it moves on only when the app answers (On app '
                        f'value). With an SDK that has no app messages, or an app that never '
                        f'sends, the user stays on it. Give it a way on that does not wait for '
                        f'the app: a button, a timer or an On Appear delay')

    def _custom_actions(o):
        if isinstance(o, dict):
            if (o.get('type') == 'custom' and isinstance(o.get('payload'), dict)
                    and 'arguments' in o['payload']):
                yield o
            for x in o.values():
                yield from _custom_actions(x)
        elif isinstance(o, list):
            for x in o:
                yield from _custom_actions(x)
    for where, eid, e in iter_elements(d):
        for a in _custom_actions(e.get('interactions') or []):
            at = f'{where}: {eid} custom action {a.get("id")!r}'
            rows = a['payload']['arguments']
            if not isinstance(rows, list):
                bad.append(f'{at}: .payload.arguments must be a list of {{key, value}} rows '
                           f'(invalid_action_payload)')
                continue
            seen = set()
            for j, row in enumerate(rows):
                key = row.get('key') if isinstance(row, dict) else None
                val = row.get('value') if isinstance(row, dict) else None
                if not isinstance(key, str):
                    issue = 'not a string'
                elif not key:
                    issue = 'empty'
                elif key != key.strip(_JS_TRIM_WHITESPACE):
                    issue = 'padded with spaces'
                elif key in seen:
                    issue = 'repeated'
                else:
                    issue = None
                    seen.add(key)
                if issue:
                    bad.append(f'{at}: argument key {key!r} is {issue} (invalid_action_payload at '
                               f'.payload.arguments[{j}].key). The app reads the key exactly as '
                               f'written, so it would miss the one it expects')
                constant = val.get('value') if isinstance(val, dict) else None
                scalar = isinstance(constant, (str, bool)) or (
                    isinstance(constant, (int, float)) and abs(constant) <= sys.float_info.max
                )
                ok_val = isinstance(val, dict) and (
                    (val.get('type') == 'var' and isinstance(val.get('variableId'), str)
                     and val['variableId'])
                    or (val.get('type') == 'const' and scalar))
                if not ok_val:
                    bad.append(f'{at}: argument {key!r} has the value {val!r}; it must be '
                               f'{{"type": "var", "variableId": ...}} or {{"type": "const", '
                               f'"value": <string, finite number or boolean>}} '
                               f'(invalid_action_payload at .payload.arguments[{j}].value)')
                elif val['type'] == 'var':
                    ref = val['variableId']
                    missing_input = ref not in custom_vars and missing_input_id(ref) is not None
                    if missing_input or not variable_resolves(ref):
                        bad.append(f'{at}: argument {key!r} reads variable {ref!r}, which has no '
                                   f'producer (unknown_variable_ref at '
                                   f'.payload.arguments[{j}].value.variableId)')

    # ---- action payloads. One code, sixteen required-field checks in the service; these are
    # the ones a config can be read for. The schema is looser than the service on every row.
    dflt_locale = d.get('defaultLocale')
    for s in d.get('screens', []):
        for eid, e in s['elements']['map'].items():
            for it in (e.get('interactions') or []):
                for a in (it.get('actions') or []):
                    t, pl = a.get('type'), a.get('payload')
                    if t == 'openUrl' and isinstance(pl, dict) and isinstance(pl.get('url'), dict):
                        # A catalogued url, read here per locale. The default locale's value is
                        # the one every other locale falls back to, so it has to hold an address.
                        vals = pl['url'].get('values') or {}
                        if _loc.is_empty('rich-string', vals.get(dflt_locale)):
                            other = sorted(l for l, v in vals.items()
                                           if not _loc.is_empty('rich-string', v))
                            bad.append(f'{eid}: openUrl action {a.get("id")!r} has no '
                                       f'{dflt_locale} address'
                                       + (f' (only {", ".join(other)})' if other else '')
                                       + ' — the default locale is the fallback for every other '
                                       'one (missing_default_locale_content / '
                                       'invalid_action_payload)')
                    elif t in ACTION_REQUIRED:
                        field, human = ACTION_REQUIRED[t]
                        if not isinstance(pl, dict):
                            bad.append(f'{eid}: {t} action {a.get("id")!r} has no object '
                                       f'payload (invalid_action_payload)')
                        elif not (isinstance(pl.get(field), str) and pl[field]):
                            bad.append(f'{eid}: {t} action {a.get("id")!r} needs {human} at '
                                       f'.payload.{field} (invalid_action_payload)')
                    elif t == 'purchase':
                        prod = pl.get('product') if isinstance(pl, dict) else None
                        if not isinstance(pl, dict):
                            bad.append(f'{eid}: purchase action {a.get("id")!r} has no object '
                                       f'payload (invalid_action_payload)')
                        elif not (isinstance(prod, dict)
                                  and (isinstance(prod.get('type'), str)
                                       or (isinstance(prod.get('id'), str) and prod['id']))):
                            bad.append(f'{eid}: purchase action {a.get("id")!r} needs a product '
                                       f'id at .payload.product.id, or an expression '
                                       f'(invalid_action_payload)')
                    elif t == 'setVariable':
                        if not isinstance(pl, list):
                            bad.append(f'{eid}: setVariable action {a.get("id")!r} needs an '
                                       f'ARRAY payload (invalid_action_payload)')
                        else:
                            for i, asg in enumerate(pl):
                                left = asg.get('left') if isinstance(asg, dict) else None
                                if not (isinstance(left, dict)
                                        and isinstance(left.get('variableId'), str)
                                        and left['variableId']):
                                    bad.append(f'{eid}: setVariable action {a.get("id")!r} '
                                               f'assignment {i} has no target variable id '
                                               f'(invalid_action_payload at '
                                               f'.payload[{i}].left.variableId)')
                    elif t == 'alert':
                        if not isinstance(pl, dict):
                            bad.append(f'{eid}: alert action {a.get("id")!r} has no object '
                                       f'payload (invalid_action_payload)')
                        elif not (pl.get('title') or pl.get('message')):
                            bad.append(f'{eid}: alert action {a.get("id")!r} needs a title or a '
                                       f'message (invalid_action_payload)')
                    elif t == 'conditional':
                        cs = pl.get('cases') if isinstance(pl, dict) else None
                        if not isinstance(pl, dict) or 'cases' not in pl:
                            bad.append(f'{eid}: conditional action {a.get("id")!r} needs a '
                                       f'payload object with cases (invalid_action_payload)')
                        elif not isinstance(cs, list):
                            bad.append(f'{eid}: conditional action {a.get("id")!r} needs an '
                                       f'ARRAY of cases (invalid_action_payload)')
                        else:
                            for i, c in enumerate(cs):
                                if not (isinstance(c, list) and len(c) == 2):
                                    bad.append(f'{eid}: conditional action {a.get("id")!r} case '
                                               f'{i} is not a [predicate, value] tuple '
                                               f'(invalid_action_payload)')

    # ---- a real `carousel` with no slides. The fake-carousel warning above catches the
    # opposite shape (dots and no carousel); this catches the element with nothing to swipe,
    # which the service refuses outright ("Carousel element requires at least one child slide").
    for s in d.get('screens', []):
        m = s['elements']['map']
        nodes = {}

        def _idx(n):
            nodes[n.get('id')] = n
            for c in n.get('children') or []:
                _idx(c)

        _idx(s['elements']['hierarchy'])
        for eid, e in m.items():
            if e.get('type') != 'carousel':
                continue
            node = nodes.get(eid)
            if node is not None and not (node.get('children') or []):
                bad.append(f'screen {s["id"]}: carousel {eid} has no slides — refused as '
                           f'empty_carousel. The slides are its hierarchy children, one per '
                           f'slide; the dots are its own (props.dots), never children')

    # ---- a tab bar's members must agree on ONE group, and that group must be single_choice.
    # `missing_tab_selectable_group` is already covered by the groupId check above; these are
    # the two the service raises that nothing else here sees.
    for s in d.get('screens', []):
        m = s['elements']['map']
        decl = {g['id']: g.get('type') for g in (s.get('selectableGroups') or [])}
        kids_of = {}

        def _pairs(n):
            for c in n.get('children') or []:
                kids_of.setdefault(n.get('id'), []).append(c.get('id'))
                _pairs(c)

        _pairs(s['elements']['hierarchy'])
        # The group comes from the TAB BAR's children, not the `tabs` element's -- a real
        # export nests `tabs` -> [`tab-bar`, `tab-content-wrapper`], and the service reads
        # `tabBarChildren`. Keying this on `tabs` found no tab-items at all and the check
        # silently passed its own injected defect.
        for eid, e in m.items():
            if e.get('type') != 'tab-bar':
                continue
            items = [k for k in kids_of.get(eid, []) if m.get(k, {}).get('type') == 'tab-item']
            if not items:
                continue
            gids = {(m[k].get('props') or {}).get('groupId') or '' for k in items}
            if len(gids) > 1 or '' in gids:
                bad.append(f'screen {s["id"]}: tab bar {eid} has tab-items with '
                           f'{"an empty" if "" in gids else "disagreeing"} groupId '
                           f'({sorted(gids)}) — refused as mixed_tab_group_ids; every tab-item '
                           f'under one bar must carry the SAME non-empty groupId')
            for gid in gids - {''}:
                if gid in decl and decl[gid] != 'single_choice':
                    bad.append(f'screen {s["id"]}: tab bar {eid} uses group {gid!r}, declared '
                               f'{decl[gid]!r} — the service requires single_choice and refuses '
                               f'anything else with wrong_tab_selectable_group_type')

    # ---- a localizable value the rich-text mapper cannot read. It accepts a STRING or an
    # ARRAY of paragraphs (`isRichTextValue`), plus a `switch` for conditional copy. Anything
    # else is refused as invalid_localized_rich_text.
    #
    # Scoped to the TEXT-bearing slots by key. A localizable is not always rich text: across
    # the corpus `content` holds it (172 values, all arrays) while `image` holds an
    # `{id, url}` object (11) and `placeholder` a bare string (5). Checking every localizable
    # flagged all 11 image values on two real exports — the first draft of this check did
    # exactly that.
    RICH_TEXT_KEYS = ('content', 'placeholder')
    rich_vals = []

    def _rich(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if (k in RICH_TEXT_KEYS and isinstance(v, dict) and v.get('_localizable')
                        and isinstance(v.get('values'), dict)):
                    rich_vals.append((k, v['values']))
                _rich(v)
        elif isinstance(o, list):
            for v in o:
                _rich(v)

    _rich(d)
    for key, vals in rich_vals:
        for code, v in vals.items():
            if isinstance(v, (str, list)):
                continue
            if isinstance(v, dict) and v.get('type') == 'switch':
                continue
            bad.append(f'localizable {key} for {code!r} is {type(v).__name__}, not a string, a '
                       f'block array or a switch — refused as invalid_localized_rich_text')

    # ---- one printed string may reference ONE product. Two distinct anchors printed together give
    # the mapper nothing to resolve `%price%` against and it refuses the flow. The unit is ONE
    # BRANCH, and only what it prints: a switch's predicates are not text, and each branch is its
    # own string. Counting the whole text fired on 74 texts of published flows, each transformed
    # without error: a switch on `<group>.selectedProduct == <id>` whose branches print
    # `<id>.prod_price`, a branch on the selected plan's trial printing a fixed price, two
    # products named only in predicates. The message names the exact variable to print instead,
    # because "use the group variable" alone sent a run back to the docs to rebuild a name the
    # checker already knew.
    def _printed_branches(v, out=None):
        """Each branch of a localized value that prints, on its own; never a switch predicate."""
        out = [] if out is None else out
        if isinstance(v, dict) and v.get('type') == 'switch':
            for case in v.get('cases') or []:
                if isinstance(case, list) and len(case) == 2:
                    _printed_branches(case[1], out)
            _printed_branches(v.get('default'), out)
        elif isinstance(v, dict) and v.get('type') == 'const' and 'value' in v:
            _printed_branches(v['value'], out)
        elif v is not None:
            out.append(v)
        return out

    group_of = {}
    for _, pe in els():
        if pe.get('type') == 'product':
            ppr = pe.get('props') or {}
            if ((ppr.get('product') or {}).get('id')) and ppr.get('groupId'):
                group_of.setdefault(ppr['product']['id'], ppr['groupId'])

    def _anchors(branch):
        """(distinct product anchors, fixed `<id>.<field>` reads) one printed branch names."""
        found, fixed = set(), []
        for vid in sorted(all_var_ids(branch)):
            if '.selectedProduct.' in vid or vid.endswith('.selectedProduct'):
                head = vid.split('.')[0]
                if head in product_groups:
                    found.add(f'G:{head}')
            elif '.prod_' in vid:
                head = vid.split('.')[0]
                if head in allprod or head in bound_products:
                    found.add(f'S:{head}')
                    fixed.append(vid)
        # A STRUCTURED operand carries no `variableId`. Mapped onto the dotted forms it replaces:
        # a `selected` target is the group variable; a `product` target with a `field` is
        # `<id>.<field>`; one without a field is an identity comparison's other side, which was a
        # `const` and never an anchor.
        for ref in _product_refs(branch):
            tg = ref.get('target') or {}
            if tg.get('kind') == 'selected' and tg.get('groupId') in product_groups:
                found.add(f'G:{tg["groupId"]}')
            elif tg.get('kind') == 'product' and ref.get('field') and (
                    tg.get('id') in allprod or tg.get('id') in bound_products):
                found.add(f'S:{tg["id"]}')
                fixed.append(f'{tg["id"]}.{ref["field"]}')
        return found, sorted(set(fixed))

    for s, e in els():
        if e.get('type') != 'text':
            continue
        for vals in [o['values'] for o in [e.get('props', {}).get('content')]
                     if isinstance(o, dict) and isinstance(o.get('values'), dict)]:
            for code, v in vals.items():
                for found, fixed in map(_anchors, _printed_branches(v)):
                    if len(found) < 2:
                        continue
                    groups = sorted(f[2:] for f in found if f.startswith('G:'))
                    swaps = []
                    for vid in fixed:
                        pid = _strip_monthly(vid.split('.')[0])
                        grp = (groups[0] if len(groups) == 1
                               else group_of.get(pid) or '<groupId>')
                        swaps.append(f'`{vid}` with `{grp}.selectedProduct.{vid.rsplit(".", 1)[-1]}`')
                    bad.append(f'{e["id"]}: text content for {code!r} prints {len(found)} '
                               f'distinct product anchors in one string ({sorted(found)}) — '
                               f'refused as mixed_product_targets_in_text. If it means the price '
                               f'of whichever plan is selected, '
                               + ('replace ' + '; '.join(swaps) if swaps else
                                  'read one group: one `<groupId>.selectedProduct.<field>` '
                                  'variable')
                               + ' (products.md); otherwise split it into one text per product. '
                               'A switch branch printing one fixed price is fine, also under a '
                               'condition on the selected plan')
                    break


    # ---- `<groupId>.selectedOptionId` on a MULTI_CHOICE group. In the transform service the
    # same condition validates on a `single_choice` group and is refused
    # on `multi_choice` with `unknown_variable_ref` -- a multi-select exposes no
    # single selected option for the generated code to read. It matters because
    # `component-catalog.json`'s `quiz-rating` template declares its group `multi_choice`, is
    # `agent_allowed`, and `patterns.md` tells an agent to prefer filling a template over
    # assembling a skeleton -- so the recommended path leads straight into the refusal.
    grp_types = {g['id']: g.get('type')
                 for s in d.get('screens', [])
                 for g in (s.get('selectableGroups') or [])}
    cond_reads = set()
    for _sid, _eid, _where, _tree in iter_conditions(d):
        expr_var_ids(_tree, cond_reads)
    walk(d, lambda o: cond_reads.add(o['variableId'])
         if isinstance(o.get('variableId'), str) else None)
    for v in sorted(cond_reads):
        if not v.endswith('.selectedOptionId'):
            continue
        head = v.split('.')[0]
        if grp_types.get(head) == 'multi_choice':
            bad.append(f'{v} reads a group declared multi_choice — the transform service '
                       f'refuses this (unknown_variable_ref); a multi-select '
                       f'has no single selected option. Declare the group single_choice')

    # ---- the id a `flow_user_input` event carries is `props.customId`, NEVER the element's
    # `el_XXXX` map key, and it is OPTIONAL in the schema. Read from the transformer's source:
    # an input's event carries `elementId: <customId>`, and an option's carries
    # `analyticsId: <optionCustomId>`. When it is missing the transformer declines to
    # track, silently -- and for a selectable group the gate is GROUP-WIDE, so one blank or
    # one duplicate takes every answer in the group with it (the check trims before testing,
    # so whitespace counts as blank; toggles are exempt).
    #
    # Nothing else sees it: `flows config validate` returns valid, the schema marks the field
    # optional on all eleven input and selectable props types, and the preview draws a working
    # quiz. The customer finds out when no answers arrive.
    #
    # SCOPE is calibrated, not mirrored from the transformer. Only groups that actually report
    # user input are checked -- `single_choice`/`multi_choice` whose members are `selectable`.
    # `product` groups (6 real corpus instances, 0 carrying a customId) and `tab-item` groups
    # (2, same) are excluded because product selections and tab switches raise no event at all,
    # so a check that mirrored the transformer would fire on every real paywall in the corpus.
    # `toggle` the transformer exempts by name: it reports a boolean and has no option ids.
    for s in d.get('screens', []):
        emap = (s.get('elements') or {}).get('map', {})
        for g in s.get('selectableGroups') or []:
            if g.get('type') not in ('single_choice', 'multi_choice'):
                continue
            members = [(eid, e) for eid, e in emap.items()
                       if (e.get('props') or {}).get('groupId') == g.get('id')]
            if not members or any(e.get('type') != 'selectable' for _eid, e in members):
                continue  # a tab bar or a product picker, neither of which reports
            cids = [str((e.get('props') or {}).get('customId') or '').strip()
                    for _eid, e in members]
            blank = [eid for (eid, _e), c in zip(members, cids) if not c]
            filled = [c for c in cids if c]
            dupes = sorted({c for c in filled if filled.count(c) > 1})
            # SEVERITY. Only a duplicate is an error. Two options claiming one id cannot be a
            # half-finished edit -- it is wrong in every state the author could have meant --
            # and no real export contains one. A BLANK is reported just as loudly but stays a
            # warning, for two reasons: it is indistinguishable from an unfinished edit, and a
            # genuine export in this repo's own corpus has exactly that shape
            # (`onboarding-quiz-paywall.json`, `rock` and `hiphop` set, third option blank),
            # so erroring would make the checker fire on real published builder output --
            # which this repo treats as disqualifying. Every other ERROR here means the flow
            # does not work or does not publish; this one means it publishes and loses data.
            if dupes:
                bad.append(
                    f"screen {s['id']}: selectable group {g['id']} ({g['type']}) has options "
                    f"sharing the customId {', '.join(dupes)} — the whole group then reports "
                    f"nothing to your app, not just those options, because the transform "
                    f"service requires every option's customId to be non-empty AND unique "
                    f"before it enables analytics for the group. Nothing else catches this: "
                    f"validate passes it, the schema makes customId optional, and the preview "
                    f"draws a working quiz")
            elif blank and len(blank) != len(cids):
                warn.append(
                    f"screen {s['id']}: selectable group {g['id']} ({g['type']}) — "
                    f"{', '.join(sorted(blank))} has no customId while its siblings do, so the "
                    f"WHOLE group reports nothing to your app, not just that option. The "
                    f"transform service needs every option's customId non-empty and unique "
                    f"before it enables analytics for the group. Nothing else catches this: "
                    f"validate passes it, the schema makes customId optional, and the preview "
                    f"draws a working quiz")
            elif blank:
                warn.append(
                    f"screen {s['id']}: selectable group {g['id']} ({g['type']}) has "
                    f"{len(blank)} option(s) and no option carries a customId, so it reports "
                    f"nothing to your app. Fine if the group only drives branching — "
                    f"`<groupId>.selectedOptionId` keys on the option id, not the customId — "
                    f"but if anyone expects these answers in analytics, set one per option")

    # A group with no member marked `default`. Every product group (5 of 5) and every tab group
    # (2 of 2) in the corpus marks one, so there it fires as is. A tab bar then shows no tab. A
    # product group starts on its first card in layer order (a depth-first walk of the screen's
    # hierarchy, hidden cards included), as publishing writes it, so the warning names that card
    # and its product for the user to confirm; only a first card with no product starts empty.
    # A quiz group (`single_choice` of selectables, 7 of 7 with no default) legitimately starts
    # empty, so there it fires only when a text reads the selection: the usual way in is deleting
    # the option that was the default, and the text bound to it then draws empty until a tap.
    text_reads = set()
    walk(d, lambda o: text_reads.add(o['attrs']['variableId'])
         if o.get('type') == 'variable' and isinstance(o.get('attrs'), dict)
         and isinstance(o['attrs'].get('variableId'), str) else None)
    for s in d.get('screens', []):
        emap = (s.get('elements') or {}).get('map', {})
        for g in s.get('selectableGroups') or []:
            gid = g.get('id')
            member_ids = [k for k, e in emap.items()
                          if (e.get('props') or {}).get('groupId') == gid]
            members = [emap[k] for k in member_ids]
            if not members or g.get('type') == 'toggle':
                continue
            if any((e.get('props') or {}).get('default') is True for e in members):
                continue
            tabs = all(e.get('type') == 'tab-item' for e in members)
            read = sorted(v for v in text_reads if isinstance(gid, str) and v.startswith(f'{gid}.'))
            if g.get('type') == 'product' and not tabs:
                first = _first_in_layer_order(s, member_ids)
                props = emap[first].get('props') or {}
                pid = (props.get('product') or {}).get('id')
                if pid:
                    hidden = (props.get('visibility') or {}).get('type') == 'hidden'
                    warn.append(
                        f"screen {s['id']}: product group {gid} has no card with `default: true`, "
                        f"so the screen opens with its first card in layer order selected: {first}, "
                        f"product {pid}" + (', a hidden card' if hidden else '') + ". Ask the user "
                        f"whether that plan should start selected, naming it as the card reads on "
                        f"screen (its title or price, not these ids); if another should, set "
                        f"`default: true` on that card")
                else:
                    warn.append(
                        f"screen {s['id']}: product group {gid} has no card with `default: true`, "
                        f"and its first card in layer order ({first}) has no product, so nothing "
                        f"starts selected — a purchase of `{gid}.selectedProduct` has no product "
                        f"and a price bound to the selection draws empty until the user taps a "
                        f"card. Set `default: true` on the card that should start selected")
            elif tabs:
                warn.append(
                    f"screen {s['id']}: tab group {gid} has no member with `default: true`, so "
                    f"nothing starts selected — no tab shows until the user taps one. Every real "
                    f"export's tab group marks one; set `default: true` on the member that should "
                    f"start selected (if you removed the default option, on another)")
            elif read:
                warn.append(
                    f"screen {s['id']}: selectable group {gid} ({g.get('type')}) has no member "
                    f"with `default: true`, and text reads its selection ({', '.join(read)}), so "
                    f"that text draws empty until the user picks an option. If you removed the "
                    f"option that was the default, mark another one `default: true`")

    # A product group starts on its `default` card (the first in layer order when several are
    # marked), else on its first card, as publishing writes it: visibility plays no part. So a
    # starting card that a condition can hide -- on itself or on a stack around it -- is still the
    # selection on a phone that does not show it, and the purchase button buys a plan the user
    # never saw. The usual way in is a plan that differs by region, language or platform.
    for s in d.get('screens', []):
        emap = (s.get('elements') or {}).get('map', {})
        parent, stack = {}, [((s.get('elements') or {}).get('hierarchy') or {})]
        while stack:
            node = stack.pop()
            for c in (node.get('children') or []) if isinstance(node, dict) else []:
                if isinstance(c, dict):
                    parent[c.get('id')] = node.get('id')
                    stack.append(c)
        for g in s.get('selectableGroups') or []:
            gid = g.get('id')
            member_ids = [k for k, e in emap.items()
                          if (e.get('props') or {}).get('groupId') == gid]
            if g.get('type') != 'product' or len(member_ids) < 2 \
                    or any(emap[k].get('type') == 'tab-item' for k in member_ids):
                continue
            defaults = [k for k in member_ids if (emap[k].get('props') or {}).get('default') is True]
            start = _first_in_layer_order(s, defaults or member_ids)
            hider, node = None, start
            while node in emap and hider is None:
                if ((emap[node].get('props') or {}).get('visibility') or {}).get('type') == 'conditional':
                    hider = node
                node = parent.get(node)
            def inside(eid, top):
                while eid is not None and eid != top:
                    eid = parent.get(eid)
                return eid == top
            buyers = []
            for k, e in emap.items():
                acts = []
                walk(e.get('interactions') or [], lambda o: acts.append(o)
                     if o.get('type') == 'purchase' else None)
                if any(((a.get('payload') or {}).get('product') or {}).get('variableId')
                       == f'{gid}.selectedProduct' for a in acts):
                    buyers.append(k)
            if hider and any(not inside(b, hider) for b in buyers):
                warn.append(
                    f"screen {s['id']}: product group {gid} starts on {start}, which a visibility "
                    f"condition can hide (on {hider}); the group starts there all the same, so "
                    f"where it is hidden the purchase button buys a plan the user does not see. "
                    f"Give each variant its own product group and purchase button, with the "
                    f"condition on the block that holds them")

    # An input reports under its own customId, so without one it is untracked; the same string
    # is the producer for `<customId>.value`, so no condition can read it either. Scoped to the
    # eight types the transformer's input-type map actually reports: `password-input` is
    # deliberately absent there ("Password fields send no event"), so it is excluded here too
    # rather than warned about on a claim that would be false.
    for s in d.get('screens', []):
        for eid, e in (s.get('elements') or {}).get('map', {}).items():
            if e.get('type') not in REPORTING_INPUT_TYPES:
                continue
            if not str((e.get('props') or {}).get('customId') or '').strip():
                warn.append(
                    f"{s['id']}/{eid} is a `{e['type']}` and the input has no customId — the "
                    f"transform service does not track it, so what the user types never "
                    f"reaches your app, and no condition can read `<customId>.value` for it")

    # The Number Picker's range: the transform service shows the range the Flow Builder's rule
    # gives (`wheel_range.explain`) and warns `wheel_range_adjusted` for each written number it
    # moved. The Flow Builder stores only such ranges, so a moved number is ours: write the shown one.
    if _wheel_range is not None:
        for where, eid, e in iter_elements(d):
            if e.get('type') != 'wheel-range-picker':
                continue
            shown, moved = _wheel_range.explain(e.get('props'))
            if moved:
                warn.append(f"{where}/{eid}: the Number Picker shows a range other than the one "
                            f"written (wheel_range_adjusted): "
                            f"{'; '.join(_wheel_range.describe(c) for c in moved)}. Write "
                            f"min {shown['min']}, max {shown['max']}, step {shown['step']}, "
                            f"defaultValue {shown['defaultValue']}")

    # A saved `previewValues` shows on the Flow Builder canvas with nothing to mark it; the builder
    # keeps one payment mode per product, so a map that breaks that came from a hand edit.
    if _preview_values is not None and 'previewValues' in d:
        warn.extend(f'{p} (the Flow Builder canvas shows it as written)'
                    for p in _preview_values.issues(d['previewValues']))

    # ---- sliding sheet: the "Overlay" hero. The transform service looks for one among the root
    # children ONLY and turns the rest of the root into the cover band above it, so placement is
    # the element's meaning: a nested sheet is drawn as a plain box and the hero never happens.
    # A footer may sit at the root or directly inside the sheet (it is lifted to the screen's
    # pinned bar either way), nowhere else.
    for s in d.get('screens', []):
        m = s['elements']['map']
        root = s['elements']['hierarchy'].get('children') or []
        root_ids = [c['id'] for c in root]
        sheets = [k for k, e in m.items() if e.get('type') == 'sliding-sheet']
        for k in sheets:
            if k not in root_ids:
                bad.append(f'screen {s["id"]}: sliding sheet {k} is not a direct child of the '
                           f'screen root — a nested sheet is drawn as an ordinary box and the '
                           f'hero never happens. Move it to the root')
            sp = (m[k].get('props') or {}).get('startPosition')
            if sp is not None and (isinstance(sp, bool) or not isinstance(sp, (int, float))
                                   or not 0 <= sp <= 100):
                bad.append(f'screen {s["id"]}: sliding sheet {k} has startPosition {sp!r} — it '
                           f'is a percentage 0-100, the share of the screen the sheet covers at '
                           f'rest, measured from the bottom')
            if not (m[k].get('props') or {}).get('fill'):
                warn.append(f'screen {s["id"]}: sliding sheet {k} has no fill — it rides up over '
                            f'the cover, so the hero will show straight through the content')
        if len(sheets) > 1:
            bad.append(f'screen {s["id"]}: {len(sheets)} sliding sheets ({sorted(sheets)}) — a '
                       f'screen takes at most one. Put all the content inside one sheet')
        root_sheets = [c for c in root if c['id'] in sheets]
        sheet_kids = {kid['id'] for c in root_sheets for kid in c.get('children') or []}
        for k, e in m.items():
            if e.get('type') == 'footer' and k not in root_ids and k not in sheet_kids:
                bad.append(f'screen {s["id"]}: footer {k} is nested inside another element — a '
                           f'footer sits at the screen root, or directly inside the sliding sheet')
        # Taps in the cover band do not register on Android, while the same element works on iOS
        # and works inside the sheet on both. A close button there is unreachable for Android
        # users. A statically hidden sheet produces no cover, so it is skipped.
        live = [c for c in root_sheets
                if ((m[c['id']].get('props') or {}).get('visibility') or {}).get('type') != 'hidden']
        if live:
            def _tappable(node, out):
                e = m.get(node['id']) or {}
                if e.get('type') == 'footer':
                    return
                if any(i.get('actions') for i in e.get('interactions') or []):
                    out.append(node['id'])
                for c in node.get('children') or []:
                    _tappable(c, out)
            cover_taps = []
            for c in root:
                if c['id'] not in sheets:
                    _tappable(c, cover_taps)
            for k in cover_taps:
                warn.append(f'screen {s["id"]}: {k} is tappable and sits in the cover band above '
                            f'the sliding sheet — on Android a tap there does not register. Move '
                            f'it inside the sheet (a close button included)')

    # ---- element types the transform service has no mapper handler for. Every other gate
    # passes these: the schema declares them, `validate` accepts them, and the preview page
    # reads the config directly so it DRAWS them. The device does not, because the SDK gets
    # the transformer's output. See UNMAPPED_ELEMENT_TYPES for why the list is this short.
    for s in d.get('screens', []):
        for eid, e in s['elements']['map'].items():
            why = UNMAPPED_ELEMENT_TYPES.get(e.get('type'))
            if why:
                warn.append(f'{s["id"]}/{eid} is a `{e["type"]}` element, which the transform '
                            f'service does not map and no real export uses — '
                            f'{why}. Do not lay out around it without a device check')

    # ---- custom elements: a box the app fills with its own view, its children the fallback.
    # The rules come from the builder's publish check and the transformer's refusals; see
    # custom-elements.md. Screens and components alike, since a component can carry one.
    raw_components = raw.get('components') or {}
    ce_holders = [(s['id'], s['elements'], original.get('elements') or {}, False)
                  for s, original in zip(d.get('screens', []), raw.get('screens', []))]
    ce_holders += [(cid, c, raw_components[cid], True)
                   for cid, c in (d.get('components') or {}).items()]
    for hid, content, original, in_component in ce_holders:
        where = f'{"component" if in_component else "screen"} {hid}'
        shown_on = custom_element_rows.holder_screens(raw, hid, in_component)
        m, hroot = content.get('map', {}), content.get('hierarchy', {})
        original_map = original.get('map') or {}
        nodes, parent, senders = {}, {}, set()

        def _ce_idx(n):
            nodes[n.get('id')] = n
            for c in n.get('children') or []:
                parent[c.get('id')] = n.get('id')
                _ce_idx(c)

        _ce_idx(hroot)
        for eid, e in m.items():
            if e.get('type') != 'custom-element':
                continue
            pr = e.get('props') or {}
            ctype = pr.get('customType')
            if not (isinstance(ctype, str) and CUSTOM_TYPE.match(ctype)):
                bad.append(f'{where}: custom element {eid} has Type {ctype!r} — lowercase letters, '
                           f'digits and underscores only, never empty, or the flow does not publish')
            stored_props = (original_map.get(eid) or {}).get('props') or {}
            if custom_element_data_findings(raw, where, eid, stored_props, in_component, bad,
                                            shown_on, warn):
                senders.add(eid)
            for st, sp in (e.get('propsByState') or {}).items():
                if isinstance(sp, dict) and {'customType', 'customElementId'} & set(sp):
                    bad.append(f'{where}: custom element {eid} sets its Type or ID in state {st!r} '
                               f'— they live in base props only')
            if e.get('interactions'):
                bad.append(f'{where}: custom element {eid} carries interactions — the element has '
                           f'none, and the transformer deletes them, so the tap never runs. Put '
                           f'the button outside the box')
            if (pr.get('height') or {}).get('type') != 'fixed':
                warn.append(f'{where}: custom element {eid} has a {(pr.get("height") or {}).get("type")!r} '
                            f'height — a native view without a height of its own (a map, a chart, a '
                            f'camera) collapses to almost nothing; give the box a fixed height, '
                            f'unless the app\'s view sets its own height')
            kids = (nodes.get(eid) or {}).get('children') or []
            if not kids:
                warn.append(f'{where}: custom element {eid} has no fallback children — users the '
                            f'app does not serve (an older app version, a cross-platform SDK, a '
                            f'missing file) see an empty box of its size')
            stack_ = list(kids)
            while stack_:
                k = stack_.pop()
                ke = m.get(k.get('id')) or {}
                kt, kp = ke.get('type'), (ke.get('props') or {}).get('position') or {}
                if kt in ('bottom-sheet', 'sliding-sheet', 'footer') or kp.get('type') == 'fixed':
                    bad.append(f'{where}: custom element {eid} holds '
                               f'{"a " + kt if kt in ("bottom-sheet", "sliding-sheet", "footer") else "a fixed-position element"} '
                               f'({k.get("id")}) — the transformer refuses it '
                               f'(unsupported_fixed_descendant_in_custom_element) and drops the box')
                if kt == 'product' or ke.get('interactions'):
                    warn.append(f'{where}: custom element {eid} has {k.get("id")} ({kt}) in its '
                                f'fallback — users whose app draws the view never see the fallback, '
                                f'so a button or a plan inside it disappears for them. Keep it '
                                f'outside the box')
                stack_.extend(k.get('children') or [])
            up, seen_kinds = parent.get(eid), set()
            while up:
                ut = (m.get(up) or {}).get('type')
                if ut == 'carousel' and ut not in seen_kinds:
                    warn.append(f'{where}: custom element {eid} sits inside carousel {up} — a drag '
                                f'in a map, a chart or a Rive view also swipes the carousel')
                if ut in ('product', 'selectable') and not seen_kinds & {'product', 'selectable'}:
                    warn.append(f'{where}: custom element {eid} sits inside {ut} {up} — when the '
                                f'selection changes, the native view can lose its state; keep '
                                f'the box outside selectable elements')
                seen_kinds.add(ut)
                up = parent.get(up)
        if in_component:
            continue
        for (ctype, cid_), boxes in rendered_custom_element_pairs(
                content, d.get('components') or {}).items():
            if len(boxes) < 2:
                continue
            eids = [eid for eid, _ in boxes]
            message_senders = [eid for eid, mounted in boxes if not mounted and eid in senders]
            if message_senders:
                bad.append(f'{where}: custom elements {eids} share Type {ctype!r} and ID '
                           f'{cid_!r}, and {message_senders} has a row its message writes — the '
                           f'flow cannot tell which box sent it, so the publish stops. Give each '
                           f'its own ID')
            else:
                warn.append(f'{where}: custom elements {eids} share Type {ctype!r} and ID '
                            f'{cid_!r} — the app cannot tell them apart; give each its own ID')

    # ---- money, discounts and durations written as literal text. See PLACEHOLDER_PRICE.
    # The placeholder form is always reported: no real config contains one and nobody means to
    # ship it. The other three are reported only against a --baseline, because real exports
    # legitimately carry hand-typed prices and plan labels; what is evidence of fabrication is
    # a literal THIS document introduced. Set difference over visible strings, so an unchanged
    # line that merely moved between elements is not a finding.
    for sid, eid, locale, text in iter_visible_text(d):
        where = f'{sid}/{eid}' + (f' [{locale}]' if locale else '')
        for m in set(PLACEHOLDER_PRICE.findall(text)):
            warn.append(f'{where}: {m!r} is a template placeholder, not a price — bind the '
                        f'product price variable instead. It renders exactly like this to a '
                        f'paying user, and no publish gate objects')
        if baseline_text is None:
            continue
        for label, rx in BASELINE_ONLY_LITERALS:
            for m in set(rx.findall(text)):
                if any(m in old for old in baseline_text):
                    continue
                warn.append(f'{where}: {m!r} is a new hardcoded {label} this document adds — '
                            f'the baseline has no such text. If it is not derived from a real '
                            f'product, it is a claim nobody can check; bind a variable or drop '
                            f'the number')

    # ---- text that cannot be told apart from its own background. See MIN_LEGIBLE_CONTRAST.
    # Both appearance variants, because `config preview` draws LIGHT ONLY — a dark palette that
    # was never finished is invisible to every other check this repo has. The corpus says why
    # that matters for authored work specifically: all 11 genuine exports bind the screen fill
    # to a theme token or an image, so their background and text move together, while an
    # authored screen that hardcodes `fill: #FFFFFF` under a dark-capable theme does not.
    #
    # It judges only what it can compute: a solid or a gradient it can see under the text. An
    # unresolvable fill on the way down makes the background UNKNOWN (see `fill_below`), and so
    # does an OVERLAY -- something positioned out of flow that may sit under or over the text.
    # Judged against the page instead, white type over a gradient footer, a fade, a photo or an
    # image hero reads as "white on white". Two overlay shapes: the text's own
    # branch is `absolute`/`fixed` and a sibling paints (a headline floated over a hero image), or
    # an `absolute` sibling paints and is more than a dot, a rail or a hairline (a fade beside the
    # headline). The size exemption keeps the timeline's 8pt rail and 32pt icon chip, which sit
    # BESIDE their text, from silencing the text next to them. An absolute sibling that paints only
    # opaque solids (a CTA bar pinned to the bottom, a badge, a panel of buttons) is an overlay only
    # when it is drawn BEHIND the branch (earlier, or a lower zIndex): drawn in front it covers
    # where it sits and tints nothing, and counting it silenced dark-mode text at the top of
    # screens whose only absolute element was the bottom CTA. An image, a video, or a fill this
    # cannot compute (a fade, a scrim) is an overlay in either order.
    layered_ids = {c.get('id') for c in (d.get('theme') or {}).get('colors') or []
                   if isinstance(c, dict) and not is_single_solid(c)}

    def _place(e):
        return _obj(_obj(e.get('props')).get('position')).get('type', 'relative')

    def _span(emap, n, axis):
        """An element's size on one axis in pt when the config fixes it, else None."""
        e = _obj(emap.get(n.get('id')))
        pr = _obj(e.get('props'))
        sz = _obj(pr.get(axis))
        if sz.get('type') == 'fixed' and isinstance(sz.get('value'), (int, float)):
            return sz['value']
        if e.get('type') == 'icon':
            v = _obj(pr.get('icon')).get('size')
            return v if isinstance(v, (int, float)) else None
        if e.get('type') == 'stack' and sz.get('type', 'hug') == 'hug' and n.get('children'):
            got = [_span(emap, c, axis) for c in n['children']]
            if any(g is None for g in got):
                return None
            lay = _obj(pr.get('layout'))
            along = (lay.get('direction', 'vertical') == 'horizontal') == (axis == 'width')
            gap = _pt(_obj(lay.get('distribution')).get('gap')) if along else 0
            pad = _obj(pr.get('padding'))
            ends = ('left', 'right') if axis == 'width' else ('top', 'bottom')
            return ((sum(got) + gap * (len(got) - 1)) if along else max(got)) + sum(
                v for v in (pad.get(k) for k in ends) if isinstance(v, (int, float)))
        return None

    for variant in ('light', 'dark'):
        pal = palette(d, variant)
        pal_bg = palette(d, variant, role='bg')
        for s in d.get('screens', []):
            emap = s['elements']['map']
            root_bg = fill_backgrounds((s.get('props') or {}).get('fill'), pal_bg)
            paints = {}

            def _paints(n):
                """Something in this subtree draws pixels: a fill, an image, a video."""
                k = n.get('id')
                if k not in paints:
                    e = emap.get(k) or {}
                    paints[k] = bool(e.get('type') in ('image', 'video')
                                     or (e.get('props') or {}).get('fill')
                                     or any(_paints(c) for c in n.get('children') or []))
                return paints[k]

            media = {}

            def _media(n):
                """Something in this subtree draws a picture: an image or video element or layer."""
                k = n.get('id')
                if k not in media:
                    e = emap.get(k) or {}
                    fill = (e.get('props') or {}).get('fill')
                    layers = fill if isinstance(fill, list) else [fill]
                    media[k] = bool(e.get('type') in ('image', 'video')
                                    or any(isinstance(l, dict) and l.get('type') in ('image', 'video')
                                           for l in layers)
                                    or any(_media(c) for c in n.get('children') or []))
                return media[k]

            def _z(n):
                z = _obj((emap.get(n.get('id')) or {}).get('props')).get('zIndex')
                return z if isinstance(z, (int, float)) and not isinstance(z, bool) else 0

            def _overlay(n, c, kids):
                """`n`, a sibling of the branch `c`, may be what is under (or tints) `c`."""
                if _place(emap.get(n.get('id')) or {}) != 'absolute' or not _paints(n):
                    return False
                w, h = _span(emap, n, 'width'), _span(emap, n, 'height')
                if (w is not None and w <= 48) or (h is not None and h <= 4):
                    return False
                fill = _obj(_obj(emap.get(n.get('id'))).get('props')).get('fill')
                if _media(n) or (fill and not fill_backgrounds(fill, pal_bg)):
                    return True
                behind = (_z(n) < _z(c) if _z(n) != _z(c)
                          else next(i for i, k in enumerate(kids) if k is n)
                          < next(i for i, k in enumerate(kids) if k is c))
                return behind

            def legible(node, bg, src, delay=False, sel=False, moved=False):
                # `sel`: the selected look, where each element's `propsByState.selected` fill and
                # text colour replace its own. Reported only where one of them differs on the way
                # down (`moved`), so the unselected look is never reported twice.
                e = emap.get(node.get('id'))
                if e:
                    pr = e.get('props') or {}
                    over = _obj(_obj(e.get('propsByState')).get('selected')) if sel else {}
                    fill = over['fill'] if 'fill' in over else pr.get('fill')
                    moved = moved or ('fill' in over and over['fill'] != pr.get('fill'))
                    below = fill_below(fill, pal_bg, bg)
                    if below is not bg:
                        bg, src = below, node['id']   # this element sets what is under its children
                    # An auto-advance DELAY: a `timer` with a `timer-end` action fires only with
                    # its digits inside it, and patterns.md colours those digits like the
                    # background on purpose so the wait stays invisible. Digits there are hidden
                    # by design, not lost; a visible countdown (no `timer-end`) is still checked.
                    if e.get('type') == 'timer' and any(
                            i.get('trigger') == 'timer-end' and i.get('actions')
                            for i in e.get('interactions') or []):
                        delay = True
                    if (delay and e.get('type') == 'text'
                            and _digits_only((e.get('props') or {}).get('content'))):
                        bg = None
                    if e.get('type') == 'text' and bg is not None:
                        fc = over['color'] if 'color' in over else pr.get('color')
                        shown = moved or ('color' in over and over['color'] != pr.get('color'))
                        # A text gradient is drawn opaque, so each stop is one opaque ink.
                        if (isinstance(fc, dict) and fc.get('type') == 'gradient'
                                and not paint_gradient_problem(fc)):
                            inks = [(g[0], 1.0) for g in (resolve_color(st.get('color'), pal)
                                                          for st in fc['stops']) if g]
                        else:
                            inks = [resolve_color(fc, pal)]
                        fg = inks[0] if inks else None
                        # A layered style that resolves to alpha 0 is reported as an error by
                        # theme_style_findings, so it is not reported a second time here.
                        if fg and not (fg[1] == 0 and isinstance(fc, dict)
                                       and fc.get('colorId') in layered_ids):
                            # Worst stop wins: over a gradient the text has to survive every
                            # part of it, and the one it disappears over is the finding. The
                            # same holds for a gradient in the text itself.
                            ratio, bg_at, ink = min(
                                ((contrast(composite(f[0], f[1], b) if f[1] < 1.0 else f[0], b),
                                  b, composite(f[0], f[1], b) if f[1] < 1.0 else f[0])
                                 for f in inks if f for b in bg), key=lambda t: t[0])
                            if ratio < MIN_LEGIBLE_CONTRAST and (shown or not sel):
                                say(
                                    f'{s["id"]}/{node["id"]}: text is {ratio:.2f}:1 against '
                                    + (f'the fill of {src}' if src else 'the screen fill')
                                    + f' in {variant} mode'
                                    + (', in its selected look' if sel else '')
                                    + f' (#{"%02X%02X%02X" % ink} on '
                                    f'#{"%02X%02X%02X" % bg_at}'
                                    + (f', the worst of {len(bg)} gradient stops' if len(bg) > 1 else '')
                                    + (', the worst stop of the text\'s own gradient'
                                       if len(inks) > 1 else '')
                                    + ') — effectively invisible. '
                                    + ('`config preview` draws light only, so nothing else here '
                                       'can see this' if variant == 'dark' else
                                       'Recolour the text, not just the fill'))
                kids = node.get('children') or []
                for c in kids:
                    cbg = bg
                    others = [o for o in kids if o is not c]
                    if cbg is not None and others and (
                            any(_overlay(o, c, kids) for o in others)
                            or (_place(emap.get(c.get('id')) or {}) in ('absolute', 'fixed')
                                and any(_paints(o) for o in others))):
                        cbg = None           # an overlay: what is under this branch is unknown
                    legible(c, cbg, src, delay, sel, moved)

            def say(msg):
                if msg not in warn:   # a text in its own card fails the same way on every branch
                    warn.append(msg)

            legible(s['elements']['hierarchy'], root_bg, None)
            if any(_obj(_obj(e).get('propsByState')).get('selected') for e in emap.values()):
                legible(s['elements']['hierarchy'], root_bg, None, sel=True)
            # A conditional background (trap 30): what sits on the screen's own fill sits on each
            # usable rule fill too, so the text has to read over every one of them.
            for i, r in usable_fill_rules(s):
                rule_bg = fill_backgrounds(r['fill'], pal_bg)
                if rule_bg is not None:
                    legible(s['elements']['hierarchy'], rule_bg, f'props.fillRules[{i}]')

    # ---- theme colour hexes. See THEME_HEX above for why this is theme-scoped.
    for c in (d.get('theme') or {}).get('colors') or []:
        for variant in ('light', 'dark'):
            v = c.get(variant)
            if not isinstance(v, dict) or 'hex' not in v:
                continue
            h = v['hex']
            if isinstance(h, str) and THEME_HEX.match(h):
                continue
            if parse_hex(h):
                warn.append(f'theme colour {c.get("id")!r} {variant} hex is {h!r}: the service '
                            f'reads it, but the schema allows only #RRGGBB — write that, with '
                            f'alpha in `opacity`')
            else:
                bad.append(f'theme colour {c.get("id")!r} {variant} hex is {h!r}, not #RRGGBB — '
                           f'the transform service cannot read it, so it refuses the flow or '
                           f'drops the colour, and the render (light mode only) cannot show it')

    theme_style_findings(d, bad, warn)

    # ---- progress bar. A flow has ONE bar, and its loader's `fill` is the empty track while its
    # `color` is the progress. Both shapes below were built, passed every other gate, and drew a
    # bar that never moved on a device: the probe with several bars, and loaders whose track and
    # progress were the same colour, which look full on every screen.
    bars = [(cid, e) for cid, comp in (d.get('components') or {}).items()
            for e in ((comp or {}).get('map') or {}).values() if e.get('type') == 'progress-bar']
    if len(bars) > 1:
        warn.append(f'{len(bars)} progress bars in components ({", ".join(c for c, _ in bars)}) — a '
                    f'flow has one progress bar, shared by every screen that shows it. Keep one, '
                    f'point every screen that shows it at its segment (props.progressBar), and '
                    f'set {{"enabled": false}} where it should not show. A second bar, such as '
                    f'another style for a later section, has never been seen working on a device')

    def _col(c):
        if isinstance(c, list):
            c = next((l.get('color') for l in c if isinstance(l, dict) and l.get('type') == 'color'), None)
        if isinstance(c, dict):
            return c.get('colorId') or (c.get('hex') or '').upper() or None
        return None
    for cid, comp in (d.get('components') or {}).items():
        for e in ((comp or {}).get('map') or {}).values():
            if e.get('type') != 'progress-bar-loader':
                continue
            p_ = e.get('props') or {}
            track, prog = _col(p_.get('fill')), _col(p_.get('color'))
            if track and prog and track == prog:
                warn.append(f'progress bar {cid}: the loader\'s track (`fill`) and progress (`color`) '
                            f'are both {track}, so the bar looks full on every screen. `fill` is '
                            f'the empty track, `color` is the progress')

    # A bar with `oneSegmentPerScreen` has one segment per screen that shows it, so fewer
    # segments than screens leaves the later screens with no segment of their own. The corpus's
    # one such bar has no segments and no screen showing it, which this stays silent on.
    def _globals(n, out):
        if n.get('type') == 'global':
            out.add(n.get('id'))
        for c in n.get('children') or []:
            _globals(c, out)
        return out
    for cid, comp in (d.get('components') or {}).items():
        cmap = (comp or {}).get('map') or {}
        pbar = next((e for e in cmap.values() if e.get('type') == 'progress-bar'), None)
        if not pbar or (pbar.get('props') or {}).get('oneSegmentPerScreen') is not True:
            continue
        segs = sum(1 for e in cmap.values() if e.get('type') == 'progress-bar-segment')
        showing = [s['id'] for s in d.get('screens', [])
                   if ((s.get('props') or {}).get('progressBar') or {}).get('enabled') is True
                   and cid in _globals((s.get('elements') or {}).get('hierarchy') or {}, set())]
        if segs < len(showing):
            warn.append(f'progress bar {cid}: one segment per screen, but {segs} segment(s) for '
                        f'{len(showing)} screens that show it, so the screens past segment {segs} '
                        f'have none of their own. The device-verified bar is one `single-segment` '
                        f'bar with oneSegmentPerScreen false (patterns.md, progress bar)')

    # The device draws the bar above the screen's content, at full width, wherever the screen's
    # reference to it sits; only the preview draws it in place, inside a row or a card.
    pb_ids = {cid for cid, comp in (d.get('components') or {}).items()
              if any(e.get('type') == 'progress-bar' for e in ((comp or {}).get('map') or {}).values())}
    for s in d.get('screens', []):
        h = (s.get('elements') or {}).get('hierarchy') or {}
        nested = set()
        for c in h.get('children') or []:
            for g in c.get('children') or []:
                _globals(g, nested)
        for cid in sorted(nested & pb_ids):
            warn.append(f'screen {s.get("id")}: the progress bar {cid} sits inside another element. '
                        f'A device draws it above the screen\'s content at full width wherever its '
                        f'reference is, so the preview misleads; keep the reference at the top of '
                        f'the screen, as `screen(..., progress_bar=...)` puts it')

    # A rich-text variable node keeps `variableId` INSIDE `attrs`:
    # {"type": "variable", "attrs": {"variableId": ...}}. Beside `attrs` the schema refuses the
    # node, and validate says only that the shape is invalid, without naming why.
    flat = set()
    walk(d, lambda o: flat.add(str(o['variableId']))
         if o.get('type') == 'variable' and 'variableId' in o
         and not (isinstance(o.get('attrs'), dict) and 'variableId' in o['attrs']) else None)
    if flat:
        bad.append(f'rich-text variable node(s) with `variableId` beside `attrs` instead of inside '
                   f'it ({", ".join(sorted(flat))}) — the schema refuses the node and validate '
                   f'reports only an invalid shape. Write {{"type": "variable", "attrs": '
                   f'{{"variableId": "..."}}}}')

    # An element font is a preset reference OR a manual font with no `preset` key
    # (flow-schema.md, trap 3). The schema takes both at once; a preset that resolves then draws
    # whole and the keys beside it are ignored. No export in the corpus mixes them.
    mixed = []
    def _font(o):
        for where in [o.get('props')] + list((o.get('propsByState') or {}).values()):
            f = where.get('font') if isinstance(where, dict) else None
            own = [k for k in MANUAL_FONT_KEYS if isinstance(f, dict) and k in f]
            if isinstance(f, dict) and 'preset' in f and own:
                mixed.append(f'{o.get("id")} ({f["preset"]!r} + {", ".join(own)})')
    for s in d.get('screens', []):
        for e in ((s.get('elements') or {}).get('map') or {}).values():
            _font(e)
    for comp in (d.get('components') or {}).values():
        for e in ((comp or {}).get('map') or {}).values():
            _font(e)
    if mixed:
        warn.append(f'font sets a preset AND its own font keys on {", ".join(mixed)} — a font is a '
                    f'preset reference or a manual font (family, size, weight) with no `preset` key. '
                    f'With both, the preset draws whole and the own keys are ignored on the device '
                    f'and in the builder. Keep one: drop the own keys and use or add a preset in '
                    f'`theme.typography` with that size or weight, or drop the preset and write the '
                    f'full manual font')

    bad_fit, warn_fit = text_fit_findings(raw)
    bad += bad_fit
    warn += warn_fit
    return bad, warn


# A text's box is bounded by a positive `maxLines` or a positive fixed height that the
# `auto-height` layout does not override -- the rule the transformer maps to `on_overflow: scale`
# and the builder uses to enable the switch. Outside a bounded box `autoShrink` does nothing.
# Translation length is compared in visible characters against the default locale: a bounded
# text cuts a longer string off with an ellipsis, in a locale nobody rendered.
FIT_RATIO = 1.2
FIT_MIN_EXTRA = 5


def _bounded_text(p):
    h = p.get('height') if isinstance(p.get('height'), dict) else {}
    ml, hv = p.get('maxLines'), h.get('value')
    lines = isinstance(ml, (int, float)) and not isinstance(ml, bool) and ml > 0
    fixed = (p.get('layout') != 'auto-height' and h.get('type') == 'fixed'
             and isinstance(hv, (int, float)) and not isinstance(hv, bool) and hv > 0)
    return lines or fixed


def _run_size_ok(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0


def _fit_length(v, el_size):
    """Visible characters of a text value at the element's size: a run with its own `attrs.size`
    counts size/el_size per character, so a translation drawn smaller is not called long."""
    chars = []

    def grab(o):
        if isinstance(o, dict):
            if o.get('type') == 'text' and isinstance(o.get('text'), str):
                sz = (o.get('attrs') or {}).get('size') if isinstance(o.get('attrs'), dict) else None
                f = sz / el_size if el_size and _run_size_ok(sz) else 1
                chars.extend((c, f) for c in o['text'])
                return
            for x in o.values():
                grab(x)
        elif isinstance(o, list):
            for x in o:
                grab(x)
    if isinstance(v, str):
        chars = [(c, 1) for c in v]
    else:
        grab(v)
    while chars and chars[0][0].isspace():
        chars.pop(0)
    while chars and chars[-1][0].isspace():
        chars.pop()
    return sum(f for _, f in chars)


def _run_size_findings(raw):
    """`attrs.size` on a text, variable or token run is a number above 0 (`RichTextAttributes`);
    publishing refuses anything else."""
    bad = []

    def walk(o, where):
        if isinstance(o, dict):
            attrs = o.get('attrs')
            if (o.get('type') in ('text', 'variable', 'token') and isinstance(attrs, dict)
                    and 'size' in attrs and not _run_size_ok(attrs['size'])):
                bad.append(f'{where}: {attrs["size"]!r}')
            for k, x in o.items():
                walk(x, where)
        elif isinstance(o, list):
            for x in o:
                walk(x, where)
    lz = raw.get('localization') if isinstance(raw.get('localization'), dict) else {}
    for lid, entry in (lz.get('content') or {}).items() if isinstance(lz.get('content'), dict) else ():
        for loc, v in ((entry or {}).get('values') or {}).items() if isinstance(entry, dict) else ():
            walk(v, f'localization.content.{lid}.values.{loc}')
    for s in raw.get('screens') or []:
        if isinstance(s, dict):
            walk(s.get('elements'), f'screen {s.get("id")}')
    for cid, c in (raw.get('components') or {}).items() if isinstance(raw.get('components'), dict) else ():
        walk(c, f'component {cid}')
    if bad:
        return [f'rich-text run size is not a number above 0 at {"; ".join(bad)}. `attrs.size` is '
                f'the run\'s font size in pt, and publishing refuses any other value. Write a '
                f'positive number, or drop `size` so the run takes the element\'s font size']
    return []


def text_fit_findings(raw):
    bad, warn = _run_size_findings(raw), []
    lz = raw.get('localization') if isinstance(raw.get('localization'), dict) else {}
    content = lz.get('content') if isinstance(lz.get('content'), dict) else {}
    default = lz.get('defaultLocale')
    names = {l.get('id'): l.get('code') or l.get('id')
             for l in lz.get('locales') or [] if isinstance(l, dict)}
    maps = [(s.get('id'), (s.get('elements') or {}).get('map') or {})
            for s in raw.get('screens') or []]
    maps += [(cid, (c or {}).get('map') or {}) for cid, c in (raw.get('components') or {}).items()]
    typo = {t.get('id'): t.get('settings') or {}
            for t in (raw.get('theme') or {}).get('typography') or [] if isinstance(t, dict)}
    idle, long_ = [], []
    for where, m in maps:
        for eid, e in m.items():
            if not isinstance(e, dict) or e.get('type') != 'text':
                continue
            p = e.get('props') if isinstance(e.get('props'), dict) else {}
            bounded, shrink = _bounded_text(p), p.get('autoShrink') is True
            if 'autoShrink' in p and not isinstance(p['autoShrink'], bool):
                bad.append(f'text {eid} on {where}: autoShrink is {p["autoShrink"]!r}; it is '
                           f'true, false or absent')
            if shrink and not bounded:
                idle.append(f'{eid} on {where}')
            if not bounded or shrink or default is None:
                continue
            f = p.get('font') if isinstance(p.get('font'), dict) else {}
            el_size = f.get('size') if 'preset' not in f else None
            if not _run_size_ok(el_size):
                preset = typo.get(f.get('preset')) if isinstance(f.get('preset'), str) else None
                el_size = (preset or {}).get('size')
            el_size = el_size if _run_size_ok(el_size) else None
            for lid in _loc.refs_in(p.get('content')):
                vals = (content.get(lid) or {}).get('values') or {}
                base = _fit_length(vals.get(default), el_size)
                for loc, v in vals.items():
                    n = _fit_length(v, el_size)
                    if loc != default and base and n > base * FIT_RATIO and n - base >= FIT_MIN_EXTRA:
                        long_.append(f'{eid} on {where} in {names.get(loc, loc)} '
                                     f'({round(n)} characters against {round(base)})')
    if idle:
        warn.append(f'autoShrink does nothing on {", ".join(idle)}: text shrinks only inside a '
                    f'line limit (maxLines above 0) or a fixed height, and layout "auto-height" '
                    f'overrides a fixed height. Set the line limit, or drop autoShrink')
    if long_:
        warn.append(f'translation longer than the default locale in a text with a line limit or a '
                    f'fixed height, so it may be cut off with "…": {"; ".join(long_)}. Shorten it '
                    f'to about the default\'s length; when no shorter wording keeps the meaning, '
                    f'set autoShrink on that text, or, where rows must stay alike (a list, plan '
                    f'cards), give every run of those rows one smaller `attrs.size` in that locale '
                    f'only; then render that locale')
    return bad, warn


# ---- layered theme styles ------------------------------------------------------------------
# A theme colour's `light`/`dark` is either the `{hex, opacity}` object or an ARRAY of fill
# layers — solid, gradient, image, video — so one style can be a gradient in light mode and a
# photo under a scrim in dark, and every fill that references it follows the appearance. The
# transform service refuses a malformed stack with a 422 whose path names the style; the checks
# below mirror each refusal so a document is named in one local pass. Video layers are only the
# user's to add (an uploaded clip goes into a `video` element), so they are checked for the two
# topology rules and otherwise carried through.
STYLE_LAYER_TYPES = {'color', 'gradient', 'image', 'video'}
# The schema's image fill layer is `additionalProperties: false` over exactly these.
IMAGE_LAYER_KEYS = {'type', 'image', 'customMediaID'}
INPUT_ELEMENT_TYPES = {'text-input', 'email-input', 'password-input', 'number-input',
                       'phone-input', 'date-picker', 'time-picker', 'date-time-picker'}
TEXT_COLOR_TYPES = {'text', 'timer', 'old-price', 'wheel-range-picker'} | INPUT_ELEMENT_TYPES


def _hex_warnings(layer):
    """Hexes the service reads but the schema does not allow (#RGB, #RRGGBBAA, no `#`)."""
    if not isinstance(layer, dict):
        return []
    cols = []
    if layer.get('type') == 'color':
        cols.append(('solid', layer.get('color')))
    elif layer.get('type') == 'gradient':
        cols += [('gradient stop', st.get('color')) for st in layer.get('stops') or []
                 if isinstance(st, dict)]
    out = []
    for what, col in cols:
        h = col.get('hex') if isinstance(col, dict) and col.get('type') == 'hex' else None
        if isinstance(h, str) and h and not THEME_HEX.match(h):
            if parse_hex(h):
                out.append(f'{what} hex {h!r} is read, but the schema allows only #RRGGBB — '
                           f'write that, with alpha in `opacity`')
            elif what == 'gradient stop':
                out.append(f'gradient stop hex {h!r} cannot be read, so the stop is dropped from '
                           f'the gradient — write #RRGGBB')
    return out


def _image_layer_extra(layer):
    """Keys on an image fill layer the schema does not allow, or None.

    A warning, not an error: two real exports carry `color` (and a gradient's `angle`/`stops`)
    on a screen's image layer, left over from switching the fill type in the builder, and
    publish. Screen and element fills are therefore left to the schema check, which reports them
    as drift; a theme style is the layer stack an author writes by hand, so it is checked here.
    """
    extra = sorted(set(layer) - IMAGE_LAYER_KEYS)
    if not extra:
        return None
    return (f'an image layer takes only {sorted(IMAGE_LAYER_KEYS)}, not {extra}, so the '
            f'schema check reports it. A colour over or under the image is its own '
            f'{{"type": "color"}} layer in the same array')


def _style_layer_problem(layer):
    """None for a layer the service maps, else what is wrong with it."""
    if not isinstance(layer, dict):
        return f'{json.dumps(layer)} is not a fill layer object'
    t = layer.get('type')
    if t not in STYLE_LAYER_TYPES:
        return f'layer type {t!r} is not one of {sorted(STYLE_LAYER_TYPES)}'
    if t == 'color':
        col = layer.get('color')
        if isinstance(col, dict) and col.get('type') == 'color-style':
            return ('a style cannot reference another style — write the colour itself, '
                    '{"type": "hex", "hex": "#RRGGBB"}')
        if not (isinstance(col, dict) and col.get('type') == 'hex'):
            return f'a solid layer needs {{"type": "hex", "hex": "#RRGGBB"}}, not {json.dumps(col)}'
        h = col.get('hex')
        if not (isinstance(h, str) and parse_hex(h)):
            return (f'solid hex {h!r} cannot be read — depending on the service build it is '
                    f'refused or the layer is silently dropped. Write #RRGGBB, alpha in `opacity`')
    if t == 'gradient':
        stops = layer.get('stops')
        if not (isinstance(stops, list) and stops):
            return 'a gradient layer needs at least one stop'
        if not isinstance(layer.get('angle'), (int, float)) or isinstance(layer.get('angle'), bool):
            return f'a gradient layer needs a numeric `angle`, not {json.dumps(layer.get("angle"))}'
        for st in stops:
            col = st.get('color') if isinstance(st, dict) else None
            if not (isinstance(col, dict) and col.get('type') == 'hex'):
                return (f'gradient stop colour {json.dumps(col)} must be a literal '
                        f'{{"type": "hex", "hex": "#RRGGBB"}} — a style reference is refused here')
            if not (isinstance(col.get('hex'), str) and col['hex']):
                return 'a gradient stop has an empty hex, which is refused — write #RRGGBB'
            pos = st.get('position')
            if not isinstance(pos, (int, float)) or isinstance(pos, bool):
                return f'a gradient stop needs a numeric `position`, not {json.dumps(pos)}'
        if not any(parse_hex(st['color']['hex']) for st in stops):
            return 'no gradient stop hex can be read, so the gradient is refused — write #RRGGBB'
    if t == 'image':
        img = layer.get('image')
        ok = isinstance(img, dict) and (
            (isinstance(img.get('url'), str) and img['url'].strip())
            or img.get('_localizable') is True or isinstance(img.get('_lid'), str))
        if not ok:
            return ('an image layer needs `image.url` or a catalog ref — an empty image row is '
                    'refused in a style')
    if t == 'video':
        vid = layer.get('video')
        flat = isinstance(vid, dict) and not (vid.get('_localizable') is True
                                              or isinstance(vid.get('_lid'), str))
        if flat and not (vid.get('videoUrl') and vid.get('previewUrl')):
            return 'a video layer needs `video.videoUrl` and `video.previewUrl`, or a catalog ref'
    return None


def _video_topology_problem(c):
    """The two video rules of one style: equal video counts on both sides, one shared `loop`."""
    def videos(variant):
        return [x for x in style_layers(c.get(variant)) or []
                if isinstance(x, dict) and x.get('type') == 'video']
    lt, dk = videos('light'), videos('dark')
    if c.get('light') is not None and c.get('dark') is not None and len(lt) != len(dk):
        return (f'light has {len(lt)} video layer(s) and dark has {len(dk)} — a video on one '
                f'side needs one on the other')
    loops = {x.get('loop', True) is not False for x in lt + dk}
    if len(loops) > 1:
        return 'its video layers disagree on `loop` — every video in a style shares one value'
    return None


def _paint_count(layers):
    return sum(1 for x in layers or [] if isinstance(x, dict) and x.get('type') in ('color', 'gradient'))


# ---- inline colours per state (flow-schema.md, trap 31) ---------------------------------------
# A text has one rich-text content for all its states, so a span's own colour (`attrs.color`) is
# drawn in every state, and a state's `color` reaches only the spans without one. A state
# recolours them with `propsByState.<state>.inlineColors: [{from, to}]`, matched by colour: the
# same hex (any case, #RGB = #RRGGBB) and opacity (100 when left out), or the same theme colour
# id. Read from the builder's schema and canvas and the transformer's source. Publishing folds a
# hex's own alpha digits into the colour before it compares, the builder does not; an 8-digit
# span hex is rare enough that this checker matches as the builder does.
# A state that swaps the text between dark and light (one colour reads on white, the other on
# black, and they are at least this far apart, in either appearance) has swapped what is under the
# text too, so a span left in its old colour is the likely defect. A muted grey turning near-black
# is not a swap: the card under it did not change, and its accent words read as before.
STATE_TEXT_FLIP_CONTRAST = 3.0
# A text with no `color` of its own draws dark; this is what it is compared as.
DEFAULT_TEXT_RGB = (0, 0, 0)


def inline_color_key(c):
    """What publishing and the builder match an inline colour on, or None for anything that is not
    one readable colour (publishing drops such an entry)."""
    if not isinstance(c, dict):
        return None
    if c.get('type') == 'color-style':
        cid = c.get('colorId')
        return f'style:{cid}' if isinstance(cid, str) and cid.strip() else None
    if (c.get('type') == 'hex' and isinstance(c.get('hex'), str)
            and SDK_HEX.fullmatch(c['hex'].strip())):
        h = c['hex'].strip().lstrip('#').upper()
        if len(h) in (3, 4):
            h = ''.join(x * 2 for x in h)
        op = c.get('opacity')
        return f'hex:#{h}:{100 if op is None else op}'
    return None


def _inline_color_label(key):
    kind, _, rest = key.partition(':')
    if kind == 'style':
        return f'theme colour {rest!r}'
    h, _, op = rest.rpartition(':')
    return h if op in ('100', '100.0') else f'{h} at opacity {op}'


def span_color_keys(content):
    """({key: colour} of the inline colours of a text, every locale and every branch, whether the
    content is conditional). Conditional content keeps its shared colours on the phone."""
    values = content.get('values') if isinstance(content, dict) else None
    out, conditional = {}, False

    def take(blocks):
        for p in blocks if isinstance(blocks, list) else []:
            for n in (p.get('content') if isinstance(p, dict) else None) or []:
                c = (n.get('attrs') or {}).get('color') if isinstance(n, dict) else None
                k = inline_color_key(c)
                if k and k not in out:
                    out[k] = c

    def branches(sw):
        for case in sw.get('cases') or []:
            if isinstance(case, list) and len(case) == 2 and isinstance(case[1], dict):
                yield case[1].get('value')
        if isinstance(sw.get('default'), dict):
            yield sw['default'].get('value')

    for v in (values.values() if isinstance(values, dict) else [content]):
        if isinstance(v, dict) and v.get('type') == 'switch':
            conditional = True
            for b in branches(v):
                take(b)
        else:
            take(v)
    return out, conditional


def _has_token(content):
    found = []

    def walk(o):
        if isinstance(o, dict):
            if o.get('type') == 'token':
                found.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(content)
    return bool(found)


def _texts_in_timers(d):
    """Ids of the elements inside a `timer`, per screen or component label."""
    out = {}

    def walk(m, n, inside, acc):
        if not isinstance(n, dict):
            return
        e = m.get(n.get('id')) or {}
        if inside:
            acc.add(n.get('id'))
        for c in n.get('children') or []:
            walk(m, c, inside or e.get('type') == 'timer', acc)

    for s in d.get('screens') or []:
        el = s.get('elements') or {}
        walk(el.get('map') or {}, el.get('hierarchy') or {}, False, out.setdefault(s.get('id'), set()))
    for cid, c in (d.get('components') or {}).items():
        c = c or {}
        walk(c.get('map') or {}, c.get('hierarchy') or {}, False,
             out.setdefault(f'component {cid}', set()))
    return out


def coloured_spans(d):
    """{(element id, locale, span text): colour key} for the coloured spans of every text: the
    baseline side of the "a word lost its colour" check."""
    out = {}
    for _where, k, e in iter_elements(d):
        if not isinstance(e, dict) or e.get('type') != 'text':
            continue
        values = ((e.get('props') or {}).get('content') or {})
        values = values.get('values') if isinstance(values, dict) else None
        for loc, blocks in (values.items() if isinstance(values, dict) else []):
            for p in blocks if isinstance(blocks, list) else []:
                for n in (p.get('content') if isinstance(p, dict) else None) or []:
                    if not isinstance(n, dict) or not str(n.get('text') or '').strip():
                        continue
                    key = inline_color_key((n.get('attrs') or {}).get('color'))
                    if key:
                        out[(k, loc, n['text'].strip())] = key
    return out


def inline_color_findings(d, bad, warn, baseline_spans=None):
    """`inlineColors` that publishing ignores or that empties a text, a state that swaps a text
    between dark and light while its coloured spans keep their colour, and (against a baseline)
    a word whose own colour was removed in a text a state recolours."""
    pals = [(palette(d, 'light'), 'light'), (palette(d, 'dark'), 'dark')]

    def rgb(c, pal):
        if c is None:
            return DEFAULT_TEXT_RGB
        got = resolve_color(c, pal)
        return got[0] if got else None

    def swap_in(a, b):
        """The appearances in which `a` and `b` sit on opposite sides (one reads on white, the
        other on black) at STATE_TEXT_FLIP_CONTRAST or more."""
        out = []
        for pal, name in pals:
            ra, rb = rgb(a, pal), rgb(b, pal)
            if not (ra and rb) or contrast(ra, rb) < STATE_TEXT_FLIP_CONTRAST:
                continue
            dark = [contrast(x, (255, 255, 255)) >= contrast(x, (0, 0, 0)) for x in (ra, rb)]
            if dark[0] != dark[1]:
                out.append(name)
        return out

    def reads_as(a, b):
        """The span already looks like the state's text colour, so it follows in effect."""
        got = [(rgb(a, pal), rgb(b, pal)) for pal, _ in pals]
        got = [contrast(x, y) for x, y in got if x and y]
        return bool(got) and all(r < MIN_LEGIBLE_CONTRAST for r in got)

    in_timer = _texts_in_timers(d)
    for where, k, e in iter_elements(d):
        if not isinstance(e, dict):
            continue
        props = e.get('props') if isinstance(e.get('props'), dict) else {}
        states = e.get('propsByState') if isinstance(e.get('propsByState'), dict) else {}
        if e.get('type') != 'text':
            for state, over in [(None, props)] + list(states.items()):
                if isinstance(over, dict) and 'inlineColors' in over:
                    warn.append(f'{where}: {k} is a `{e.get("type")}` with `inlineColors`, which only a '
                                f'`text` has; publishing ignores it here. See flow-schema.md, trap 31')
                    break
            continue
        if 'inlineColors' in props:
            warn.append(f'{where}: {k} has `inlineColors` in its base props, where publishing and the '
                        f'Flow Builder ignore it: it is read only from a state, '
                        f'`propsByState.<state>.inlineColors`. Move it to the state whose look it '
                        f'belongs to. See flow-schema.md, trap 31')
        content = props.get('content')
        spans, conditional = span_color_keys(content)
        timer = k in in_timer.get(where, ())
        # A WORD THAT LOST ITS OWN COLOUR. Removing a span's colour so that a state's text colour
        # reaches it also recolours it in every other state (the unselected card), which is the
        # usual way an edit "fixes" an accent that a selected look made unreadable.
        recolouring = [st for st, ov in states.items() if isinstance(ov, dict)
                       and inline_color_key(ov.get('color'))
                       and inline_color_key(ov.get('color')) != inline_color_key(props.get('color'))]
        if baseline_spans and recolouring:
            now = coloured_spans({'screens': [{'id': where, 'elements': {'map': {k: e}}}]})
            values = content.get('values') if isinstance(content, dict) else None
            lost = {}
            for loc, blocks in (values.items() if isinstance(values, dict) else []):
                for p in blocks if isinstance(blocks, list) else []:
                    for n in (p.get('content') if isinstance(p, dict) else None) or []:
                        t = str(n.get('text') or '').strip() if isinstance(n, dict) else ''
                        was = baseline_spans.get((k, loc, t))
                        if t and was and (k, loc, t) not in now:
                            lost.setdefault(t, was)
            if lost:
                words = ', '.join(f'"{t}" ({_inline_color_label(c)})' for t, c in lost.items())
                warn.append(
                    f'{where}: {k}: {words} had its own colour in the baseline and has none now, so '
                    f'it takes the text colour in every state, also where '
                    f'`{"`, `".join(recolouring)}` is not active (an unselected card). To change it '
                    f'only in a state, keep its colour and add `inlineColors` to that state; if the '
                    f'change everywhere is what was asked, leave it. See flow-schema.md, trap 31')
        for state, over in states.items():
            if not isinstance(over, dict):
                continue
            ic = over.get('inlineColors')
            at = f'{where}: {k} `propsByState.{state}.inlineColors`'
            if ic is not None:
                if not isinstance(ic, list):
                    warn.append(f'{at} is not a list of {{"from", "to"}} colours, so publishing '
                                f'ignores it. See flow-schema.md, trap 31')
                    continue
                valid = [x for x in ic if isinstance(x, dict) and inline_color_key(x.get('from'))
                         and inline_color_key(x.get('to'))
                         and inline_color_key(x['from']) != inline_color_key(x['to'])]
                if timer and valid and not conditional and not _has_token(content):
                    bad.append(f'{at}: this text is inside a `timer` and has no countdown digits, so '
                               f'publishing points its `{state}` look at strings it never writes, and '
                               f'the phone shows the text empty in that state, while the Flow Builder '
                               f'draws it recoloured. Remove `inlineColors`; to colour a word there per '
                               f'state, give it its own `text` and set that element\'s `color` in the '
                               f'state. See flow-schema.md, trap 31')
                    continue
                if timer and valid:
                    warn.append(f'{at}: publishing does not recolour a text inside a `timer`; the '
                                f'phone keeps its span colours while the Flow Builder draws them '
                                f'recoloured. Remove it; to colour a word there per state, give it its '
                                f'own `text`. See flow-schema.md, trap 31')
                    continue
                if conditional and valid:
                    warn.append(f'{at}: the text is conditional, and the phone keeps a conditional '
                                f'text\'s span colours in every state; the Flow Builder offers no '
                                f'per-state colours for it either. To colour a word per state, give '
                                f'it its own `text`. See flow-schema.md, trap 31')
                    continue
                froms = {}
                for i, entry in enumerate(ic):
                    if not (isinstance(entry, dict) and 'from' in entry and 'to' in entry):
                        warn.append(f'{at}[{i}] needs both `from` and `to`; publishing ignores it')
                        continue
                    extra = sorted(set(entry) - {'from', 'to'})
                    if extra:
                        warn.append(f'{at}[{i}] carries {", ".join(map(repr, extra))}, which the '
                                    f'schema refuses: an entry is only `from` and `to`')
                    fk, tk = inline_color_key(entry['from']), inline_color_key(entry['to'])
                    if fk is not None:
                        froms.setdefault(fk, []).append(i)
                    if fk is None or tk is None:
                        side = 'from' if fk is None else 'to'
                        warn.append(f'{at}[{i}].{side} is not one readable colour (a `color-style`, '
                                    f'or a `hex` of 3, 4, 6 or 8 digits), so publishing ignores this '
                                    f'entry')
                        continue
                    if fk == tk:
                        warn.append(f'{at}[{i}] maps {_inline_color_label(fk)} to itself, which '
                                    f'publishing ignores')
                    elif fk not in spans:
                        have = ', '.join(_inline_color_label(x) for x in spans) or 'none'
                        warn.append(f'{at}[{i}]: no span of this text has '
                                    f'{_inline_color_label(fk)} in any language, so this entry '
                                    f'recolours nothing. A `from` must match a span\'s own colour '
                                    f'exactly: a hex is not the theme colour with that hex. The '
                                    f'span colours here: {have}. See flow-schema.md, trap 31')
                for fk, idx in froms.items():
                    if len(idx) > 1:
                        warn.append(f'{at}: entries {", ".join(map(str, idx))} all recolour '
                                    f'{_inline_color_label(fk)}. Keep one entry per colour: the '
                                    f'Flow Builder draws the first one, publishing the first one that '
                                    f'is a valid change, so the canvas and the phone can differ')
                continue
            if not spans:
                continue
            sc, bc = over.get('color'), props.get('color')
            sk = inline_color_key(sc)
            if sk is None or sk == inline_color_key(bc):
                continue
            flipped = swap_in(bc, sc)
            if not flipped:
                continue
            kept = [x for x, c in spans.items() if x != sk and not reads_as(c, sc)]
            if not kept:
                continue
            words = ', '.join(_inline_color_label(x) for x in kept)
            head = (f'{where}: {k} `propsByState.{state}` swaps the text between dark and light '
                    f'({_inline_color_label(inline_color_key(bc)) if bc else "no colour of its own"} '
                    f'to {_inline_color_label(sk)}, in {" and ".join(flipped)} mode), but its coloured '
                    f'span(s) keep {words} in that state: a span with its own colour does not follow '
                    f'the text colour')
            if timer or conditional:
                warn.append(head + f'. This text is {"inside a `timer`" if timer else "conditional"}, '
                            f'where `inlineColors` does not reach the phone: if those words should '
                            f'change with the state, give them their own `text` and set its `color` '
                            f'in the state; if they keep their colour on purpose, leave it. See '
                            f'flow-schema.md, trap 31')
            else:
                warn.append(head + f', and this state has no `inlineColors`. If those words should '
                            f'change with the state, add `inlineColors` to it ([{{"from": <the span '
                            f'colour>, "to": <its colour in that state>}}]; '
                            f'`flowkit.on_selected(..., inline_colors={{...}})`); if they keep their '
                            f'colour on purpose, `"inlineColors": []` in the state says so and changes '
                            f'nothing. See flow-schema.md, trap 31')


def theme_style_findings(d, bad, warn):
    theme = d.get('theme') or {}
    colors = [c for c in theme.get('colors') or [] if isinstance(c, dict)]
    layered = {}
    for i, c in enumerate(colors):
        cid = c.get('id')
        where = f'theme colour {cid!r}'
        if c.get('light') is None and c.get('dark') is None:
            bad.append(f'{where} has neither `light` nor `dark` — the service refuses a style with '
                       f'no value (invalid_appearance_fill_layer at theme.colors[{i}])')
            continue
        for variant in ('light', 'dark'):
            v = c.get(variant)
            if v is None or (isinstance(v, dict) and 'hex' in v):
                continue
            if not isinstance(v, list):
                bad.append(f'{where} {variant} is {json.dumps(v)} — a style value is '
                           f'{{"hex": "#RRGGBB"}} or an array of fill layers')
                continue
            if not v:
                bad.append(f'{where} {variant} is an empty layer stack — the service refuses it '
                           f'(invalid_appearance_fill_layer at theme.colors[{i}].{variant})')
                continue
            for j, layer in enumerate(v):
                problem = _style_layer_problem(layer)
                if problem:
                    bad.append(f'{where} {variant}[{j}] (theme.colors[{i}].{variant}[{j}]): '
                               f'{problem}. The transform service refuses the flow')
                else:
                    for w in _hex_warnings(layer):
                        warn.append(f'{where} {variant}[{j}]: {w}')
                    if layer.get('type') == 'image' and _image_layer_extra(layer):
                        warn.append(f'{where} {variant}[{j}]: {_image_layer_extra(layer)}')
        topo = _video_topology_problem(c)
        if topo:
            bad.append(f'{where} (theme.colors[{i}]): {topo}. The transform service refuses the '
                       f'flow (unsupported_appearance_fill_topology)')
        if isinstance(cid, str) and not is_single_solid(c):
            layered[cid] = c

    # A gradient stop outside the theme may name a colour style: the service writes the style's
    # light colour into the gradient and a dark twin when it differs. A stop whose style is not
    # one solid colour is dropped (unresolved_gradient_stop_color); a missing id is reported
    # above as `colorId not in theme.colors`.
    by_id = {c.get('id'): c for c in colors}
    content = {k: v for k, v in d.items() if k != 'theme'}
    unresolved = {}
    for path, v in iter_color_values(content):
        if '.stops[' in path and isinstance(v, dict) and v.get('type') == 'color-style':
            sid = v.get('colorId')
            if sid in by_id and solid_style_hexes(by_id[sid]) is None:
                unresolved.setdefault(sid, []).append(path)
    for sid, paths in unresolved.items():
        warn.append(f'gradient stop(s) coloured by the theme colour {sid!r} are dropped from the '
                    f'gradient (unresolved_gradient_stop_color): a stop takes only a style that is '
                    f'one solid colour in each appearance. At {paths[0]}'
                    + (f' and {len(paths) - 1} more' if len(paths) > 1 else '')
                    + '. Use a hex stop or a one-colour style; for a gradient that changes shape '
                      'in dark mode, make the whole gradient a layered theme colour (trap 26)')

    if not layered:
        return

    # The service mints asset ids from a layered style's id: `<id>_fill_<n>` for the layers
    # above the first, `<id>_border_<n>` and `<id>_text_color` when a border or text uses it.
    # A theme colour or typography preset already named that way collides, and the flow is
    # refused with duplicate_appearance_asset_id.
    taken = {c.get('id') for c in colors} | {t.get('id') for t in theme.get('typography') or []
                                             if isinstance(t, dict)}
    for cid, c in layered.items():
        count = max(len(style_layers(style_side(c, v)) or []) for v in ('light', 'dark'))
        minted = ({f'{cid}_fill_{n}' for n in range(1, count)} | {f'{cid}_text_color'}
                  | {f'{cid}_border_{n}' for n in range(count)})
        minted |= {f'{m}@dark' for m in minted}
        clash = sorted(x for x in minted & taken if isinstance(x, str))
        if clash:
            bad.append(f'theme id(s) {clash} collide with the ids the service derives from the '
                       f'layered style {cid!r} (duplicate_appearance_asset_id) — rename them')

    # Where a layered style may be used. A fill is what it exists for. A border takes its solid
    # and gradient layers only. Text — and an input's text — gets the BLEND of its solid layers,
    # so a style with no solid layer draws text at alpha 0. Any other colour position (an icon, a shadow, carousel dots, a spinner) must
    # be one solid layer per appearance in the Flow Builder; the service uses the first layer.
    for where, eid_, e in iter_elements(d):
        etype = e.get('type')
        for path, v in iter_color_values(e):
            if not (isinstance(v, dict) and v.get('type') == 'color-style'
                    and v.get('colorId') in layered):
                continue
            sid = v['colorId']
            c = layered[sid]
            segs = {seg.split('[')[0] for seg in path.split('.')}
            if 'fill' in segs or 'stops' in segs:   # a gradient stop: the warning above
                continue
            if 'border' in segs:
                for variant in ('light', 'dark'):
                    n = _paint_count(style_layers(style_side(c, variant)))
                    if etype in INPUT_ELEMENT_TYPES and n > 1:
                        bad.append(f'{where}/{eid_} {path}: an input border bound to {sid!r}, '
                                   f'which has {n} solid/gradient layers in {variant} — an input '
                                   f'border takes at most one (unsupported_input_border_layers)')
                        break
                    if n == 0:
                        warn.append(f'{where}/{eid_} {path}: border bound to {sid!r}, which has no '
                                    f'solid or gradient layer in {variant} — a border draws only '
                                    f'those, so this one is invisible there')
                        break
                continue
            if etype in TEXT_COLOR_TYPES:
                for variant in ('light', 'dark'):
                    _, a = blend_solids(style_layers(style_side(c, variant)))
                    if a == 0:
                        bad.append(f'{where}/{eid_} {path}: text bound to {sid!r}, which has no '
                                   f'solid layer in {variant} — text takes only a style\'s solid '
                                   f'layers, so it draws fully TRANSPARENT there, and the service '
                                   f'accepts it. Bind the text to a single-colour style')
                        break
                continue
            warn.append(f'{where}/{eid_} {path}: {etype} colour bound to the layered style {sid!r} '
                        f'— outside a fill, border or text the Flow Builder requires a style with '
                        f'exactly one solid layer per appearance; bind this to a single-colour '
                        f'style')

args = sys.argv[1:]
# --baseline <config> turns on the price/discount/duration comparison: literals already in the
# baseline are the flow's own copy, only NEW ones are reported. Pass the config you fetched
# (phase 2's backup) when checking a draft you are about to write.
#
# It also runs every check over the baseline and sets apart each finding the fetched flow already
# had, word for word: those are not this edit's, so they are listed under ALREADY IN and do not
# fail the run. Without this, a run editing a fetched flow reads that flow's own defects as
# its own. A finding whose words changed (a count grew, an id moved) counts as new.
baseline_text = baseline_images = base_found = baseline_spans = None
reserved = frozenset()
base_name = ''
if '--baseline' in args:
    i = args.index('--baseline')
    if i + 1 >= len(args):
        sys.exit('verify-config.py: --baseline needs a config path')
    base_name = os.path.basename(args[i + 1])
    reserved = frozenset().union(*(screen_ids(a) for a in args if a != '--baseline'))
    try:
        _b_bad, _b_warn = check(args[i + 1], reserved=reserved)
        base_found = set(_b_bad), set(_b_warn)
    except Exception:                             # noqa: BLE001 - a broken baseline only loses the split
        base_found = None
    base = _loc.resolve(unwrap(json.load(open(args[i + 1], encoding='utf-8'))))
    baseline_text = {t for _, _, _, t in iter_visible_text(base)}
    # url -> did the baseline already carry a preview for it. False means the flow arrived
    # without one, which is not this draft's doing and cannot be repaired from the CLI.
    baseline_images = {}
    for _label, entry in iter_bound_images(base):
        has = isinstance(entry.get('previewValue'), str) and bool(entry['previewValue'].strip())
        baseline_images[entry['url']] = baseline_images.get(entry['url'], False) or has
    baseline_spans = coloured_spans(base)
    del args[i:i + 2]
if not args:
    sys.exit('usage: verify-config.py [--baseline <config.json>] <config.json> [more.json ...]')

rc = 0
for path in args:
    # A checker must never answer a document with a traceback. Every direct subscript below the
    # surface is a latent version of the `KeyError: 'weight'` above, and a stack trace reads as
    # "your config is corrupt" when it means "this checker hit a shape it did not expect".
    # Exit 2 keeps that distinct from exit 1 (the document has findings), matching the exit-code
    # convention the rest of this repo's scripts use.
    # An unreadable input is the caller's to fix, not a checker bug — say which, plainly.
    try:
        json.load(open(path, encoding='utf-8'))
    except OSError as exc:
        print(f'{os.path.basename(path):34} UNREADABLE')
        print(f'   {exc.strerror}: {path}')
        sys.exit(2)
    except ValueError as exc:
        print(f'{os.path.basename(path):34} NOT JSON')
        print(f'   {exc}')
        sys.exit(2)
    try:
        bad, warn = check(path, baseline_text, baseline_images, reserved, baseline_spans)
    except Exception as exc:                                  # noqa: BLE001 - the point is breadth
        import traceback
        print(f'{os.path.basename(path):34} CHECKER ERROR')
        print(f'   internal: {type(exc).__name__}: {exc}')
        print(f'   This is a bug in verify-config.py, not necessarily a problem with your '
              f'config. The document may still be fine. Traceback:')
        for ln in traceback.format_exc().rstrip().splitlines()[-4:]:
            print(f'   | {ln}')
        sys.exit(2)
    old = []
    if base_found is not None:
        # A finding in a screen with no id is always this edit's: a position names no screen across
        # two documents. Only that screen's own missing-key error can be ALREADY IN.
        _labels = unnamed_labels(unwrap(json.load(open(path, encoding='utf-8'))).get('screens'),
                                 reserved).values()
        def known(msg, found):
            if msg not in found:
                return False
            if any(msg.startswith(f'screen {lb} missing required key(s)') for lb in _labels):
                return True
            return not any(lb in msg for lb in _labels)
        old = ([('error', b) for b in bad if known(b, base_found[0])]
               + [('warning', w) for w in warn if known(w, base_found[1])])
        bad = [b for b in bad if not known(b, base_found[0])]
        warn = [w for w in warn if not known(w, base_found[1])]
    print(f'{os.path.basename(path):34} {"OK" if not bad else "VIOLATIONS"}')
    for b in bad:
        print(f'   ERROR:   {b}')
        rc = 1
    for w in warn:
        print(f'   warning: {w}')
    if old:
        print(f'   ALREADY IN {base_name}: {len(old)} finding(s) the fetched flow had before this '
              f'edit. They are not yours and do not block this edit: tell the user about them, and '
              f'fix one only after they say yes.')
        for sev, msg in old:
            print(f'   already ({sev}): {msg}')
    equations = data_equations(unwrap(json.load(open(path, encoding='utf-8'))))
    if equations:
        print('   Variables rows, as the builder shows them; the save reply gives each line as it is:')
        for line in equations:
            print(f'     {line}')
sys.exit(rc)
