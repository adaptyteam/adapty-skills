#!/usr/bin/env python3
"""localization — the flow's localization catalog: write it, read through it, edit it.

A flow keeps every localizable value in ONE place, `localization.content`, and each localizable
field stores only a reference to it:

    "content": {"_lid": "lc_0"}                      <- text.props.content
    "localization": {
      "locales": [{"id": "en", "code": "en", "name": "English"}, ...],
      "defaultLocale": "en",
      "content": {"lc_0": {"kind": "rich-text", "values": {"en": [...], "fr": [...]}}}
    }

The localizable fields, and nothing else (names, ids, fills and geometry are never catalogued,
though the builder may store a fill's image or video as a ref, which `resolve()` reads):
text `content`, every input and picker `placeholder`, the Number Picker's `unit`, image `image`,
video `video`, alert `title` / `message`, and the Open URL action's `url` (a `rich-string` entry,
so each locale can open its own page) -- including actions nested in conditional actions, and
elements inside `components`. `LOCALIZABLE` and `LOCALIZABLE_ACTION_FIELDS` below are that list,
read off the schema.

Four jobs:

  catalog(flow)   Move every inline localizable value into the catalog and stamp schemaVersion
                  14. A port of the builder's own migrations 013 and 014, so a document it
                  produces is the document the builder would have produced. Below version 14 it
                  also gives each screen a valid unique name (`repair_screen_names`), the screen
                  name rules of version 14. It leaves existing refs alone, so it
                  is safe -- and REQUIRED -- after any edit that wrote an inline value into a
                  catalogued flow: grafting a flowkit fragment, lifting a catalog template, or a
                  hand-written `{"_localizable": true, "values": ...}`. It refuses a document
                  below version 12; those need the Flow Builder's full migration chain first.

  resolve(flow)   A READ-ONLY view for checkers: every ref replaced by the inline form
                  `{"_localizable": true, "values": ..., "_ref": id}` and `locales` /
                  `defaultLocale` moved to the top level, `localization` removed. The marker
                  is `_ref`, never `_lid`,
                  so a view can never pass for stored refs, and resolving a view returns it
                  unchanged. Never write it back: it duplicates shared entries, and
                  `verify-config.py` refuses its inline values.

  new_entry / copy_entry / entry_for
                  The editing primitives. An entry is SHARED by every ref that names it, so
                  editing its `values` changes all of them; an independent copy needs its own
                  entry, which `copy_entry` mints.

  rename_locale(doc, old, new)
                  Rename a locale everywhere the document keys by it: the `locales` entry (its
                  `id`, and its `code` when that is the same string), `defaultLocale`, every
                  catalog and inline `values` map, and, in a `flows config get` envelope, each
                  `remote_configs` entry. For a code the user wants changed (`pt` to `pt-BR`),
                  never for casing alone: the publish writes every code in one casing. It refuses
                  a target already in the document and one that is not `language[-Script][-REGION]`.

Two semantics every edit has to keep:
  * `values` is keyed by locale ID (`localization.locales[].id`), not by language code. They are
    often equal and nothing guarantees it.
  * An absent or empty value means "fall back to the default locale". Never copy the default
    value into other locales to "fill" them -- that turns a missing translation into an explicit
    one nobody translated. `is_empty` is the emptiness test; `None`/falsy is not.

CLI:
    python3 localization.py catalog IN.json [--out OUT.json]    # default: rewrite IN in place
    python3 localization.py resolve IN.json                     # print the read view
    python3 localization.py rename IN.json OLD NEW [--out OUT.json]   # e.g. pt pt-BR

`rename` exits 2 and writes nothing when it refuses. When it renamed `remote_configs`, send them
back with the config: `flows config update` takes them as `--remote-configs`.

`catalog` prints each migration warning to stderr and exits 1 when there were any: a warning means
a value was DROPPED (a locale nobody declared, a conditional branch whose shape does not match the
default locale's), and a dropped value is something to report, not to wave through. A RENAMED line
(`screen-name-repaired`) is no loss and does not change the exit code: tell the user the new
screen name, because an app that opens the flow on a screen uses that name.
Exit 2: unreadable input, or a document below version 12.
"""
import copy
import json
import re
import sys
import unicodedata

SCHEMA_VERSION = 14
#: The version that introduced the catalog (migration 013).
CATALOG_VERSION = 13
#: The lowest version this module migrates from. Below it, migrations 011 (structured product
#: refs) and 012 (the screen product registry) have not run, and they are not ported here.
MIN_SOURCE_VERSION = 12

KINDS = ('rich-text', 'rich-string', 'image', 'video')

_PLACEHOLDER_TYPES = ('text-input', 'email-input', 'password-input', 'number-input',
                      'phone-input', 'date-picker', 'time-picker', 'date-time-picker')

#: element type -> {property: kind}. Every schema property with `localizable: true`.
LOCALIZABLE = {
    'text': {'content': 'rich-text'},
    'image': {'image': 'image', 'imageDark': 'image'},
    'video': {'video': 'video', 'videoDark': 'video'},
    **{t: {'placeholder': 'rich-string'} for t in _PLACEHOLDER_TYPES},
    'wheel-range-picker': {'unit': 'rich-string'},
}

#: action type -> {payload field: kind}. A `url` is stored as a `rich-string`: its value is a
#: string or a list of text, variable and token nodes, never paragraphs.
LOCALIZABLE_ACTION_FIELDS = {
    'alert': {'title': 'rich-string', 'message': 'rich-string'},
    'openUrl': {'url': 'rich-string'},
}

_CONTENT_ID = re.compile(r'^lc_(\d+)$')
#: `language[-Script][-REGION]` as the transformer accepts it: any casing, `-` or `_`.
#: Same pattern as `flowkit.LOCALE_CODE` and `verify-config.py`'s.
LOCALE_CODE = re.compile(r'(?i)[a-z]{2,4}(?:[-_][a-z]{4})?(?:[-_](?:[a-z]{2,3}|[0-9]{3}))?\Z')
_NO_LOCALE_FALLBACK = 'en'
_SAFE_INT = 2 ** 53 - 1
_ABSENT = object()


class MigrationError(ValueError):
    """The document cannot be catalogued here (below version 12)."""


# --- small predicates, matching the schema package's --------------------------------------

def _rec(v):
    return isinstance(v, dict)


def is_ref(v):
    return isinstance(v, dict) and isinstance(v.get('_lid'), str)


def _is_switch(v):
    return _rec(v) and v.get('type') == 'switch'


def _is_const(v):
    return _rec(v) and v.get('type') == 'const'


def _outcome_lists(action):
    """`(result, actions)` for each list in a purchase, restore or permission request's
    `payload.onResult`: the actions that run on that answer, an alert among them. The builder's
    catalog reads them as it reads a conditional action's results."""
    p = action.get('payload') if _rec(action) else None
    o = p.get('onResult') if _rec(p) else None
    for result, actions in (o.items() if _rec(o) else ()):
        if isinstance(actions, list):
            yield result, actions


def _empty_text_node(n):
    return _rec(n) and n.get('type') == 'text' and n.get('text') == ''


def _empty_paragraph(n):
    if not (_rec(n) and n.get('type') == 'paragraph'):
        return False
    if 'content' not in n or n['content'] is None:
        return True
    return isinstance(n['content'], list) and all(_empty_text_node(c) for c in n['content'])


def is_empty(kind, value):
    """True when `value` means "missing" for `kind`: '', [], None, an emptied rich-text
    document, or a media object whose url is ''. No trim -- whitespace is content."""
    if value is None:
        return True
    if kind == 'rich-text':
        if isinstance(value, str):
            return value == ''
        return isinstance(value, list) and all(_empty_paragraph(p) for p in value)
    if kind == 'rich-string':
        if isinstance(value, str):
            return value == ''
        return isinstance(value, list) and len(value) == 0
    if kind == 'image':
        return not _rec(value) or ('url' in value and value['url'] == '')
    if kind == 'video':
        return not _rec(value) or ('videoUrl' in value and value['videoUrl'] == '')
    return False


def _custom_fixed_value_slots(element):
    if element.get('type') != 'custom-element':
        return
    props = element.get('props')
    fields = props.get('fixedValues') if _rec(props) else None
    if not isinstance(fields, list):
        return
    for index, field in enumerate(fields):
        if not _rec(field) or 'value' not in field:
            continue
        if field.get('valueType') == 'text':
            yield index, 'rich-string', field
        elif field.get('valueType') == 'image':
            yield index, 'image', field


def has_custom_element_value(kind, value, *, translation=False):
    """Whether a Payload field has publishable content. Blank translations fall back."""
    def has_nonblank_text(text):
        return isinstance(text, str) and bool(re.search(r'[^\s\ufeff]', text))

    def has_text(text):
        return has_nonblank_text(text) if translation else isinstance(text, str) and bool(text)

    if kind == 'image':
        return has_nonblank_text(value.get('url') if _rec(value) else value)
    if isinstance(value, str):
        return has_text(value)
    return isinstance(value, list) and any(
        _rec(node) and (node.get('type') in ('variable', 'token') or
                        (node.get('type') == 'text' and has_text(node.get('text'))))
        for node in value)


def is_catalog(flow):
    """The document keeps its locales under `localization`."""
    return _rec(flow) and _rec(flow.get('localization'))


def locales(flow):
    """Declared locales, wherever this document keeps them."""
    src = flow.get('localization') if is_catalog(flow) else flow
    v = (src or {}).get('locales')
    return v if isinstance(v, list) else []


def default_locale(flow):
    src = flow.get('localization') if is_catalog(flow) else flow
    return (src or {}).get('defaultLocale')


def _canonical(v):
    return json.dumps(v, sort_keys=True, separators=(',', ':'))


# --- screen names: the migration 014 port ---------------------------------------------------
#
# From version 14 the screen name (`caption`) identifies a screen: the app opens a flow on a
# screen by its name, and a flow with `screenShownAction: true` sends the custom action
# `adapty_screen_shown` with the name of each screen it shows. A name is compared after
# `normalize_screen_name` (NFC, then a trim of white space of every Unicode kind; case-sensitive,
# inner spaces kept), is required, has at most 100 code points, has no invisible, control or emoji
# character, and is unique in the flow. These functions are a port of the builder's own name rules
# and give the same names byte for byte (`tests/screen-names-oracle/`).

#: The longest screen name, in code points after `normalize_screen_name`.
SCREEN_NAME_MAX_LENGTH = 100
#: The custom action id a flow with `screenShownAction: true` sends on each screen show; an author
#: may not use it in any flow.
RESERVED_CUSTOM_ACTION_ID = 'adapty_screen_shown'

# Code point ranges, generated from the Unicode properties the builder matches (Node, Unicode
# 17): control and format characters, line and paragraph separators and variation selectors;
# then pictographs (also the copyright, registered and trade mark signs), emoji presentation,
# skin tone modifiers and flag letters. Python's `re` has no `\p{...}`.
_INVISIBLE_RANGES = (
    '0000-001F 007F-009F 00AD 0600-0605 061C 06DD 070F 0890-0891 08E2 180B-180F 200B-200F '
    '2028-202E 2060-2064 2066-206F FE00-FE0F FEFF FFF9-FFFB 110BD 110CD 13430-1343F 1BCA0-1BCA3 '
    '1D173-1D17A E0001 E0020-E007F E0100-E01EF '
)
_EMOJI_RANGES = (
    '00A9 00AE 203C 2049 2122 2139 2194-2199 21A9-21AA 231A-231B 2328 23CF 23E9-23F3 23F8-23FA '
    '24C2 25AA-25AB 25B6 25C0 25FB-25FE 2600-2604 260E 2611 2614-2615 2618 261D 2620 2622-2623 '
    '2626 262A 262E-262F 2638-263A 2640 2642 2648-2653 265F-2660 2663 2665-2666 2668 267B '
    '267E-267F 2692-2697 2699 269B-269C 26A0-26A1 26A7 26AA-26AB 26B0-26B1 26BD-26BE 26C4-26C5 '
    '26C8 26CE-26CF 26D1 26D3-26D4 26E9-26EA 26F0-26F5 26F7-26FA 26FD 2702 2705 2708-270D 270F '
    '2712 2714 2716 271D 2721 2728 2733-2734 2744 2747 274C 274E 2753-2755 2757 2763-2764 '
    '2795-2797 27A1 27B0 27BF 2934-2935 2B05-2B07 2B1B-2B1C 2B50 2B55 3030 303D 3297 3299 1F004 '
    '1F02C-1F02F 1F094-1F09F 1F0AF-1F0B0 1F0C0 1F0CF-1F0D0 1F0F6-1F0FF 1F170-1F171 1F17E-1F17F '
    '1F18E 1F191-1F19A 1F1AE-1F1FF 1F201-1F20F 1F21A 1F22F 1F232-1F23A 1F23C-1F23F 1F249-1F25F '
    '1F266-1F321 1F324-1F393 1F396-1F397 1F399-1F39B 1F39E-1F3F0 1F3F3-1F3F5 1F3F7-1F4FD '
    '1F4FF-1F53D 1F549-1F54E 1F550-1F567 1F56F-1F570 1F573-1F57A 1F587 1F58A-1F58D 1F590 '
    '1F595-1F596 1F5A4-1F5A5 1F5A8 1F5B1-1F5B2 1F5BC 1F5C2-1F5C4 1F5D1-1F5D3 1F5DC-1F5DE 1F5E1 '
    '1F5E3 1F5E8 1F5EF 1F5F3 1F5FA-1F64F 1F680-1F6C5 1F6CB-1F6D2 1F6D5-1F6E5 1F6E9 1F6EB-1F6F0 '
    '1F6F3-1F6FF 1F7DA-1F7FF 1F80C-1F80F 1F848-1F84F 1F85A-1F85F 1F888-1F88F 1F8AE-1F8AF '
    '1F8BC-1F8BF 1F8C2-1F8CF 1F8D9-1F8FF 1F90C-1F93A 1F93C-1F945 1F947-1F9FF 1FA58-1FA5F '
    '1FA6E-1FAFF 1FC00-1FFFD '
)

def _char_class(ranges):
    parts = []
    for item in ''.join(ranges).split():
        lo, _, hi = item.partition('-')
        parts.append(re.escape(chr(int(lo, 16))) + ('-' + re.escape(chr(int(hi, 16))) if hi else ''))
    return '[' + ''.join(parts) + ']'


_INVISIBLE = re.compile(_char_class(_INVISIBLE_RANGES))
_EMOJI = re.compile(_char_class(_EMOJI_RANGES))
#: The white space JavaScript's `trim()` removes, which is not Python's `strip()` set.
_JS_SPACE = ('\t\n\x0b\x0c\r \xa0          '
             '      　﻿')
#: A trailing counter: a space and a decimal number with no leading zero, at most 15 digits.
_COUNTER = re.compile(r'(.*) ([1-9][0-9]{0,14})\Z', re.S)


def normalize_screen_name(raw):
    """The form of a name that is stored and compared: NFC, then a trim of every white space."""
    return unicodedata.normalize('NFC', raw).strip(_JS_SPACE)


def screen_name_problem(name):
    """Why a normalized name is refused on its own -- 'empty', 'too_long', 'emoji' or
    'invisible' -- or None. A repeat of another screen's name needs `screen_name_issues`."""
    if name == '':
        return 'empty'
    if len(name) > SCREEN_NAME_MAX_LENGTH:
        return 'too_long'
    if _EMOJI.search(name):
        return 'emoji'
    if _INVISIBLE.search(name):
        return 'invisible'
    return None


def _caption_of(scr):
    return scr.get('caption') if _rec(scr) and isinstance(scr.get('caption'), str) else None


def screen_name_issues(screens):
    """Each refused name in list order, as `{screenId, index, name, problem}`: a problem of its
    own, else 'duplicate' of an earlier screen's name (with `duplicateOf`, its index)."""
    issues, first = [], {}
    for index, scr in enumerate(screens):
        sid = scr.get('id') if _rec(scr) and isinstance(scr.get('id'), str) else ''
        name = normalize_screen_name(_caption_of(scr) or '')
        problem = screen_name_problem(name)
        if problem:
            issues.append({'screenId': sid, 'index': index, 'name': name, 'problem': problem})
        elif name in first:
            issues.append({'screenId': sid, 'index': index, 'name': name,
                           'problem': 'duplicate', 'duplicateOf': first[name]})
        else:
            first[name] = index
    return issues


def _with_counter(base, counter):
    suffix = f' {counter}'
    cut = base[:SCREEN_NAME_MAX_LENGTH - len(suffix)].rstrip(_JS_SPACE)
    return normalize_screen_name(cut + suffix)


def next_free_screen_name(name, taken):
    """A free name for a copy of `name`: always '<base> <k>', never `name` and never the bare
    base. A trailing ' <n>' is a counter, so k starts at n + 1 ('Plans 2' gives 'Plans 3');
    else at 2 ('Plans' gives 'Plans 2'). The lowest free k wins; the result has at most 100
    code points."""
    used = {normalize_screen_name(t) for t in taken}
    normalized = normalize_screen_name(name)
    m = _COUNTER.match(normalized)
    base, k = (m.group(1), int(m.group(2)) + 1) if m else (normalized, 2)
    while _with_counter(base, k) in used:
        k += 1
    return _with_counter(base, k)


#: A line break of any kind: a repair turns it into a space, so the words on both sides stay apart.
_LINE_BREAK = re.compile('[\n\x0b\x0c\r\x85\u2028\u2029]')
#: The Unicode White_Space characters (the builder's `\p{White_Space}`): not Python's `isspace()`
#: set and not `_JS_SPACE` (U+0085 is White_Space; U+FEFF is not).
_WHITE_SPACE = '\t\n\x0b\x0c\r \x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000'
_WHITE_SPACE_RUN = re.compile(f'[{_WHITE_SPACE}]+')
_WHITE_SPACE_ONE = re.compile(f'[{_WHITE_SPACE}]')


def _word_boundary(char):
    """Where a long name may be cut: before white space or a punctuation character."""
    return bool(_WHITE_SPACE_ONE.match(char)) or unicodedata.category(char).startswith('P')


def _cut_screen_name(name):
    """A name of at most 100 code points: a longer name is cut at its last word boundary at or
    before 100 code points (before white space or punctuation) and trimmed at the end. Only a
    name with no boundary there is cut at 100."""
    if len(name) <= SCREEN_NAME_MAX_LENGTH:
        return name
    for end in range(SCREEN_NAME_MAX_LENGTH, 0, -1):
        cut = name[:end].rstrip(_JS_SPACE) if _word_boundary(name[end]) else ''
        if cut:
            return cut
    return name[:SCREEN_NAME_MAX_LENGTH].rstrip(_JS_SPACE)


def _clean_screen_name(raw):
    """The repaired form of one stored name, '' when nothing is left. A name that the rules
    accept stays as it is (after `normalize_screen_name`). A name with an emoji or an invisible
    character: a line break becomes a space, the emoji and the invisible characters are removed,
    and each run of white space becomes one space. A name over 100 code points is cut at a word
    boundary (`_cut_screen_name`). The clean comes before the cut, so a long name with a bad
    character never keeps it."""
    normalized = normalize_screen_name(raw)
    if not _EMOJI.search(normalized) and not _INVISIBLE.search(normalized):
        return _cut_screen_name(normalized)
    stripped = _LINE_BREAK.sub(' ', normalized)
    stripped = _INVISIBLE.sub('', _EMOJI.sub('', stripped))
    stripped = _WHITE_SPACE_RUN.sub(' ', stripped)
    return _cut_screen_name(normalize_screen_name(stripped))


def repair_screen_names(screens):
    """Valid unique names for the screens of a flow saved before names were required, as the
    builder's migration 014 gives them. A unique valid name never changes: the first screen in
    list order with a valid name keeps it. Each other name is repaired on its own
    (`_clean_screen_name`) and, in list order, kept when no screen has it yet. Only an empty name
    and a repeat get a new name: 'Screen <n>' for an empty name (n = list position, 1-based),
    `next_free_screen_name` for a repeat. A new name never takes the name of another screen of
    the flow, also of a screen further down the list: the next free number is used then.
    Returns `(names, changes)`, a change being `{screenId, index, from, to}` (`from` None: no
    name)."""
    captions = [_caption_of(scr) for scr in screens]
    stored = [normalize_screen_name(c if c is not None else '') for c in captions]
    given, keeps = set(), []
    for name in stored:
        keep = screen_name_problem(name) is None and name not in given
        if keep:
            given.add(name)
        keeps.append(keep)
    repaired = [name if keep else _clean_screen_name(name) for name, keep in zip(stored, keeps)]
    # Each repaired name of the flow is taken from the start, so a new name never takes the
    # name of a later screen.
    taken = {name for name in repaired if name}
    names, changes = [], []
    for index, scr in enumerate(screens):
        name = repaired[index]
        if not keeps[index]:
            if name == '' or name in given:
                base = f'Screen {index + 1}' if name == '' else name
                name = base if name == '' and base not in taken else next_free_screen_name(
                    base, taken)
                taken.add(name)
            given.add(name)
        names.append(name)
        if name != captions[index]:
            sid = scr.get('id') if isinstance(scr.get('id'), str) else ''
            changes.append({'screenId': sid, 'index': index, 'from': captions[index],
                            'to': name})
    return names, changes


def _migrate_screen_names(flow, warnings):
    """Migration 014: give each screen a valid unique name, one lossless `screen-name-repaired`
    warning per changed name. `flow` is a fresh copy; returns the new one."""
    if not isinstance(flow.get('screens'), list):
        return flow
    records = [s for s in flow['screens'] if _rec(s)]
    names, changes = repair_screen_names(records)
    if not changes:
        return flow
    for c in changes:
        n = c['index'] + 1
        warnings.append({
            'step': 14, 'code': 'screen-name-repaired', 'path': f'screens[{c["index"]}].caption',
            'screenId': c['screenId'], 'locales': [],
            'message': (f'Screen {n} had no name; it is now "{c["to"]}".' if c['from'] is None
                        else f'Screen {n} name "{c["from"]}" is now "{c["to"]}".')})
    named = iter(names)
    flow['screens'] = [dict(s, caption=next(named)) if _rec(s) else s for s in flow['screens']]
    return flow


# --- catalog(): the migration 013 port ------------------------------------------------------

class _Catalog:
    def __init__(self, flow, content, locs, default, canonicalized, warnings):
        self.content = content
        self.canonicalized = canonicalized
        self.warnings = warnings
        self.ordered = ([l['id'] for l in locs if _rec(l) and isinstance(l.get('id'), str)]
                        if isinstance(locs, list) else None)
        self.default = default if isinstance(default, str) else None
        undeclared_default = (None if self.ordered else (self.default or _NO_LOCALE_FALLBACK))
        if self.ordered is not None:
            self.known = set(self.ordered)
            for loc in (self.default, undeclared_default):
                if loc is not None:
                    self.known.add(loc)
        else:
            self.known = None
        self.seed = (undeclared_default if undeclared_default is not None else
                     self.default if self.default is not None else
                     (self.ordered[0] if self.ordered else _NO_LOCALE_FALLBACK))
        self.taken = set(content)
        _collect_refs(flow, self.taken)
        self.next = 0
        for cid in self.taken:
            m = _CONTENT_ID.match(cid)
            if m and int(m.group(1)) <= _SAFE_INT:
                self.next = max(self.next, int(m.group(1)) + 1)

    def is_known(self, loc):
        return self.known is None or loc in self.known

    def mint(self):
        while True:
            cid = f'lc_{self.next}'
            self.next += 1
            if cid not in self.taken:
                self.taken.add(cid)
                return cid

    def warn(self, code, loc, locales_, message):
        w = {'step': CATALOG_VERSION, 'code': code, 'path': loc['path']}
        for k in ('screenId', 'componentId', 'elementId'):
            if loc.get(k) is not None:
                w[k] = loc[k]
        w['property'] = loc['property']
        if loc.get('actionId') is not None:
            w['actionId'] = loc['actionId']
        w['locales'] = locales_
        w['message'] = message
        self.warnings.append(w)


def _collect_refs(node, out):
    if isinstance(node, list):
        for x in node:
            _collect_refs(x, out)
    elif _rec(node):
        if is_ref(node):
            out.add(node['_lid'])
        for x in node.values():
            _collect_refs(x, out)


def _canonicalize_default(locs, default, path, warnings):
    if not isinstance(locs, list) or not isinstance(default, str):
        return default, None
    declared = [l for l in locs if _rec(l)]
    if any(l.get('id') == default for l in declared):
        return default, None
    match = next((l for l in declared if l.get('code') == default), None)
    lid = match.get('id') if match else None
    if not isinstance(lid, str):
        return default, None
    warnings.append({
        'step': CATALOG_VERSION, 'code': 'default-locale-code-canonicalized', 'path': path,
        'locales': [default, lid],
        'message': (f'defaultLocale "{default}" is the code of locale "{lid}": the default '
                    f'locale and the values keyed by "{default}" now use "{lid}".')})
    return lid, (default, lid)


def _rekey(entries, canon, kind):
    code, lid = canon
    taken = any(loc == lid and (kind is None or not is_empty(kind, v)) for loc, v in entries)
    if taken or not any(loc == code for loc, _ in entries):
        return entries
    return [(lid if loc == code else loc, v) for loc, v in entries if loc != lid]


def _migrate_field(value, kind, loc, cat):
    if is_ref(value):
        return value
    if kind == 'rich-text' and _is_switch(value) and _fully_referenced(value):
        return value
    if _rec(value) and value.get('_localizable') is True:
        entries = list(value['values'].items()) if _rec(value.get('values')) else []
        if cat.canonicalized:
            entries = _rekey(entries, cat.canonicalized, kind)
    else:
        entries = [(cat.seed, value)]
    kept = [(l, v) for l, v in entries if cat.is_known(l)]
    orphans = [l for l, v in entries if not cat.is_known(l) and not is_empty(kind, v)]
    if orphans:
        cat.warn('orphan-locale-values-dropped', loc, orphans,
                 'Dropped values for locales not declared in localization.locales: '
                 + ', '.join(orphans) + '.')
    if kind == 'rich-text' and any(_is_switch(v) for _, v in kept):
        return _conditional_text(kept, loc, cat)
    return _promote(kind, kept, cat)


def _promote(kind, entries, cat):
    values = {l: v for l, v in entries if not is_empty(kind, v)}
    cid = cat.mint()
    cat.content[cid] = {'kind': kind, 'values': values}
    return {'_lid': cid}


def _read_switch(v):
    cases = v.get('cases') if isinstance(v.get('cases'), list) else []
    has_default = v.get('default') is not None
    leaves = [c[1] if isinstance(c, list) and len(c) > 1 else None for c in cases]
    if has_default:
        leaves = leaves + [v['default']]
    return {'cases': cases,
            'predicates': [c[0] if isinstance(c, list) and c else None for c in cases],
            'has_default': has_default, 'leaves': leaves,
            'const_leaves': [_is_const(x) for x in leaves]}


def _shape_key(s):
    return _canonical({'predicates': s['predicates'], 'hasDefault': s['has_default'],
                       'constLeaves': s['const_leaves']})


def _fully_referenced(v):
    return all(_is_const(x) and is_ref(x.get('value')) for x in _read_switch(v)['leaves'])


def _conditional_text(entries, loc, cat):
    present = [(l, v) for l, v in entries if not is_empty('rich-text', v)]
    by = {l: (l, v) for l, v in reversed(present)}
    structure = (by.get(cat.default) or
                 next((by[l] for l in (cat.ordered or []) if l in by), None) or
                 (present[0] if present else ('', None)))
    s_locale, s_value = structure
    if not _is_switch(s_value):
        switched = [l for l, v in present if _is_switch(v)]
        cat.warn('conditional-locale-shape-mismatch', loc, switched,
                 f'Conditional text for {", ".join(switched)} was dropped: '
                 f'{s_locale} holds plain text.')
        return _promote('rich-text', [(l, v) for l, v in present if not _is_switch(v)], cat)

    shape = _read_switch(s_value)
    key = _shape_key(shape)
    contributors, mismatched = [], []
    for l, v in present:
        ls = _read_switch(v) if _is_switch(v) else None
        if ls and _shape_key(ls) == key:
            contributors.append((l, ls))
        else:
            mismatched.append(l)
    if mismatched:
        lst = ', '.join(mismatched)
        cat.warn('conditional-locale-shape-mismatch', loc, mismatched,
                 f'Text for {lst} does not match the conditional structure of {s_locale} and '
                 f'was not carried over.')

    changed = False
    leaves = []
    for i, leaf in enumerate(shape['leaves']):
        if not _is_const(leaf) or is_ref(leaf.get('value')):
            leaves.append(leaf)
            continue
        values = {}
        for l, ls in contributors:
            ll = ls['leaves'][i]
            text = ll.get('value') if _is_const(ll) else None
            if not is_ref(text) and not is_empty('rich-text', text):
                values[l] = text
        cid = cat.mint()
        cat.content[cid] = {'kind': 'rich-text', 'values': values}
        changed = True
        leaves.append({'type': 'const', 'value': {'_lid': cid}})
    if not changed:
        return s_value
    out = dict(s_value)
    out['cases'] = [[c[0], leaves[i]] if isinstance(c, list) and leaves[i] is not c[1] else c
                    for i, c in enumerate(shape['cases'])]
    if shape['has_default']:
        out['default'] = leaves[len(shape['cases'])]
    return out


def _migrate_fields(record, table, owner, path, cat):
    for prop, value in list(record.items()):
        kind = table.get(prop)
        if kind:
            loc = dict(owner, property=prop, path=f'{path}.{prop}')
            record[prop] = _migrate_field(value, kind, loc, cat)


def _migrate_action(action, owner, path, cat):
    if not _rec(action) or not isinstance(action.get('type'), str):
        return
    if action['type'] == 'conditional':
        p = action.get('payload')
        if not _is_switch(p):
            return
        if isinstance(p.get('cases'), list):
            for i, c in enumerate(p['cases']):
                if isinstance(c, list) and len(c) >= 2:
                    _migrate_result(c[1], owner, f'{path}.payload.cases[{i}][1]', cat)
        _migrate_result(p.get('default'), owner, f'{path}.payload.default', cat)
        return
    for result, actions in _outcome_lists(action):
        for i, a in enumerate(actions):
            _migrate_action(a, owner, f'{path}.payload.onResult.{result}[{i}]', cat)
    table = LOCALIZABLE_ACTION_FIELDS.get(action['type'])
    if table and _rec(action.get('payload')):
        own = dict(owner, actionId=action['id']) if isinstance(action.get('id'), str) else owner
        _migrate_fields(action['payload'], table, own, f'{path}.payload', cat)


def _migrate_result(result, owner, path, cat):
    if not _is_const(result):
        return
    v = result.get('value')
    if isinstance(v, list):
        for i, a in enumerate(v):
            _migrate_action(a, owner, f'{path}.value[{i}]', cat)
    else:
        _migrate_action(v, owner, f'{path}.value', cat)


def _migrate_map(node_map, owner, path, cat):
    if not _rec(node_map):
        return
    for eid, el in node_map.items():
        if not _rec(el):
            continue
        own = dict(owner, elementId=eid)
        epath = f'{path}.{eid}'
        table = LOCALIZABLE.get(el.get('type')) if isinstance(el.get('type'), str) else None
        # Unknown element types keep their props verbatim; `propsByState` is never walked --
        # no localizable property is stateful.
        if table is not None and _rec(el.get('props')):
            _migrate_fields(el['props'], table, own, f'{epath}.props', cat)
        if isinstance(el.get('interactions'), list):
            for i, it in enumerate(el['interactions']):
                if _rec(it) and isinstance(it.get('actions'), list):
                    for j, a in enumerate(it['actions']):
                        _migrate_action(a, own, f'{epath}.interactions[{i}].actions[{j}]', cat)


def _version(flow):
    v = flow.get('schemaVersion')
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def catalog(flow):
    """Return `(new_flow, warnings)`. Never mutates `flow`. See the module docstring."""
    if not _rec(flow):
        raise MigrationError('not a flow config (expected a JSON object)')
    if _rec(flow.get('config')) and 'screens' not in flow:
        raise MigrationError('this is a `flows config get` envelope; pass its `config`')
    version = _version(flow)
    if version < MIN_SOURCE_VERSION:
        raise MigrationError(
            f'schemaVersion {version or "missing"} is below {MIN_SOURCE_VERSION}: migrations '
            f'011 and 012 have not run on it, and only the Flow Builder runs them. Ask the user '
            f'to open the flow in the Flow Builder and save it, then fetch it again.')
    if version > SCHEMA_VERSION:
        raise MigrationError(f'schemaVersion {version} is newer than {SCHEMA_VERSION}, the '
                             f'version this module writes; update the skill.')

    flow = copy.deepcopy(flow)
    warnings = []
    existing = flow.get('localization') if _rec(flow.get('localization')) else None
    src = existing if existing else flow
    locs = src.get('locales', _ABSENT)
    default, canon = _canonicalize_default(
        None if locs is _ABSENT else locs, src.get('defaultLocale', _ABSENT),
        'localization.defaultLocale' if existing else 'defaultLocale', warnings)
    content = dict(existing['content']) if existing and _rec(existing.get('content')) else {}
    if canon:
        for cid, e in list(content.items()):
            if _rec(e) and _rec(e.get('values')):
                kind = e.get('kind') if e.get('kind') in KINDS else None
                entries = list(e['values'].items())
                rekeyed = _rekey(entries, canon, kind)
                if rekeyed is not entries:
                    content[cid] = dict(e, values=dict(rekeyed))

    cat = _Catalog(flow, content, None if locs is _ABSENT else locs,
                   None if default is _ABSENT else default, canon, warnings)
    if isinstance(flow.get('screens'), list):
        for i, scr in enumerate(flow['screens']):
            if _rec(scr) and _rec(scr.get('elements')):
                owner = {'screenId': scr['id']} if isinstance(scr.get('id'), str) else {}
                _migrate_map(scr['elements'].get('map'), owner,
                             f'screens[{i}].elements.map', cat)
    if _rec(flow.get('components')):
        for cid, comp in flow['components'].items():
            if _rec(comp):
                _migrate_map(comp.get('map'), {'componentId': cid}, f'components.{cid}.map', cat)

    out = {k: v for k, v in flow.items() if k not in ('locales', 'defaultLocale', 'localization')}
    loc_out = dict(existing or {})
    # Same key order as the builder's object spread: an existing key keeps its position, a new
    # one is appended, and an absent value stays absent (JSON.stringify drops `undefined`).
    for k, v in (('locales', locs), ('defaultLocale', default), ('content', content)):
        if v is _ABSENT:
            loc_out.pop(k, None)
        else:
            loc_out[k] = v
    out['localization'] = loc_out
    if version < SCHEMA_VERSION:
        out = _migrate_screen_names(out, warnings)
    out['schemaVersion'] = SCHEMA_VERSION
    return out, warnings


# --- resolve(): the read view ---------------------------------------------------------------

def resolve(flow):
    """A deep copy with every ref inlined. Read it; never write it. A legacy document (no
    `localization`) comes back as a plain copy, so a checker can report its format itself."""
    view = copy.deepcopy(flow)
    if not is_catalog(view):
        return view
    # The stored catalog leaves the view: every value now sits where it is used, and a checker
    # that walks the whole document must not meet each one a second time in the catalog.
    lz = view.pop('localization')
    content = lz.get('content') if _rec(lz.get('content')) else {}
    # The catalog is authoritative. A saved document also carries the legacy top-level fields,
    # echoed by the server as `locales: []` and a bare `defaultLocale`; letting those win reads
    # every declared locale as gone. Fall back to them only where the catalog says nothing.
    if lz.get('locales') is not None:
        view['locales'] = lz.get('locales')
    if lz.get('defaultLocale') is not None:
        view['defaultLocale'] = lz.get('defaultLocale')

    def inline(ref):
        e = content.get(ref['_lid'])
        values = copy.deepcopy(e['values']) if _rec(e) and _rec(e.get('values')) else {}
        return {'_localizable': True, 'values': values, '_ref': ref['_lid']}

    def switch_view(sw):
        leaf_refs = [x['value']['_lid'] for x in _read_switch(sw)['leaves']
                     if _is_const(x) and is_ref(x.get('value'))]
        locs = []
        for lid in leaf_refs:
            for l in ((content.get(lid) or {}).get('values') or {}):
                if l not in locs:
                    locs.append(l)

        def at(l):
            s = copy.deepcopy(sw)

            def leaf(x):
                if _is_const(x) and is_ref(x.get('value')):
                    e = content.get(x['value']['_lid']) or {}
                    return {'type': 'const', 'value': copy.deepcopy(
                        (e.get('values') or {}).get(l, ''))}
                return x
            s['cases'] = [[c[0], leaf(c[1])] if isinstance(c, list) and len(c) > 1 else c
                          for c in (s.get('cases') or [])]
            if s.get('default') is not None:
                s['default'] = leaf(s['default'])
            return s
        return {'_localizable': True, 'values': {l: at(l) for l in locs}, '_refs': leaf_refs}

    def walk_fields(record, table):
        for prop in table:
            v = record.get(prop)
            if is_ref(v):
                record[prop] = inline(v)
            elif _is_switch(v):
                record[prop] = switch_view(v)

    def walk_action(a):
        if not _rec(a):
            return
        if a.get('type') == 'conditional' and _is_switch(a.get('payload')):
            p = a['payload']
            for c in p.get('cases') or []:
                if isinstance(c, list) and len(c) > 1:
                    walk_result(c[1])
            walk_result(p.get('default'))
            return
        for _, actions in _outcome_lists(a):
            for x in actions:
                walk_action(x)
        if a.get('type') in LOCALIZABLE_ACTION_FIELDS and _rec(a.get('payload')):
            walk_fields(a['payload'], LOCALIZABLE_ACTION_FIELDS[a['type']])

    def walk_result(r):
        if _is_const(r):
            v = r.get('value')
            for a in (v if isinstance(v, list) else [v]):
                walk_action(a)

    def walk_map(m):
        for el in (m or {}).values() if _rec(m) else ():
            if not _rec(el):
                continue
            table = LOCALIZABLE.get(el.get('type'))
            if table and _rec(el.get('props')):
                walk_fields(el['props'], table)
            for _, _, field in _custom_fixed_value_slots(el):
                ref = field['value']
                if is_ref(ref) and ref['_lid'] in content:
                    field['value'] = inline(ref)
            for it in el.get('interactions') or []:
                for a in (it.get('actions') or []) if _rec(it) else []:
                    walk_action(a)

    def walk_stray(node):
        # A media layer of a fill holds a ref too: a screen's background, an element's fill, a
        # theme colour. The transform service resolves those like any other; a ref naming no
        # entry stays as stored, for the checks that report it.
        if isinstance(node, dict):
            for k, v in node.items():
                if is_ref(v) and _rec((content.get(v['_lid']) or {}).get('values')):
                    node[k] = inline(v)
                else:
                    walk_stray(v)
        elif isinstance(node, list):
            for v in node:
                walk_stray(v)

    for scr in view.get('screens') or []:
        if _rec(scr) and _rec(scr.get('elements')):
            walk_map(scr['elements'].get('map'))
    for comp in (view.get('components') or {}).values() if _rec(view.get('components')) else ():
        if _rec(comp):
            walk_map(comp.get('map'))
    for key in ('screens', 'components', 'theme'):
        walk_stray(view.get(key))
    return view


# --- every localizable field --------------------------------------------------------------

def iter_fields(flow):
    """Yield `(where, kind, holder, key)` for every localizable field in the document, where
    `holder[key]` is the stored value (a ref, a switch of refs, or -- before `catalog()` -- an
    inline value). `where` names the element or action, for messages. Walks screen and component
    element maps, custom Payload fields, interactions, conditional actions, and the `onResult`
    lists of a purchase, restore or permission request."""
    def fields(holder, table, where):
        for key, kind in table.items():
            if key in holder:
                yield where, kind, holder, key

    def action(a, where):
        if not _rec(a):
            return
        if a.get('type') == 'conditional' and _is_switch(a.get('payload')):
            p = a['payload']
            for c in p.get('cases') or []:
                if isinstance(c, list) and len(c) > 1:
                    yield from result(c[1], where)
            yield from result(p.get('default'), where)
            return
        for name, actions in _outcome_lists(a):
            for x in actions:
                yield from action(x, f'{where} {a["type"]} on {name}')
        if a.get('type') in LOCALIZABLE_ACTION_FIELDS and _rec(a.get('payload')):
            yield from fields(a['payload'], LOCALIZABLE_ACTION_FIELDS[a['type']],
                              f'{where} {a["type"]} {a.get("id") or ""}'.rstrip())

    def result(r, where):
        if _is_const(r):
            v = r.get('value')
            for a in (v if isinstance(v, list) else [v]):
                yield from action(a, where)

    def node_map(m, owner):
        for eid, el in (m.items() if _rec(m) else ()):
            if not _rec(el):
                continue
            where = f'{owner}/{eid}'
            table = LOCALIZABLE.get(el.get('type'))
            if table and _rec(el.get('props')):
                yield from fields(el['props'], table, where)
            for index, kind, field in _custom_fixed_value_slots(el):
                yield f'{where}.props.fixedValues[{index}]', kind, field, 'value'
            for it in el.get('interactions') or []:
                for a in (it.get('actions') or []) if _rec(it) else []:
                    yield from action(a, where)

    for scr in flow.get('screens') or []:
        if _rec(scr) and _rec(scr.get('elements')):
            yield from node_map(scr['elements'].get('map'), str(scr.get('id')))
    for cid, comp in (flow.get('components') or {}).items() if _rec(flow.get('components')) else ():
        if _rec(comp):
            yield from node_map(comp.get('map'), f'component {cid}')


def refs_in(value):
    """The content ids a stored field value names: one for a ref, one per branch for a switch."""
    if is_ref(value):
        return [value['_lid']]
    if _is_switch(value):
        return [x['value']['_lid'] for x in _read_switch(value)['leaves']
                if _is_const(x) and is_ref(x.get('value'))]
    return []


def is_inline(value):
    """A stored value that `catalog()` would still have to move: anything but a ref or a
    switch whose every const branch is a ref. `None` (field absent) is not inline."""
    if value is None or is_ref(value):
        return False
    if _is_switch(value):
        return not all(is_ref(x.get('value')) for x in _read_switch(value)['leaves']
                       if _is_const(x))
    return True


def is_value_of_kind(kind, value):
    """Text kinds hold a string or a segment array, media kinds an object."""
    if kind in ('rich-text', 'rich-string'):
        return isinstance(value, (str, list))
    return _rec(value)


# --- editing primitives ---------------------------------------------------------------------

def entry_for(flow, ref):
    """The catalog entry a `{_lid}` ref names, or None when it dangles."""
    if not is_ref(ref):
        raise TypeError(f'expected a {{"_lid": ...}} ref, got {ref!r}')
    return ((flow.get('localization') or {}).get('content') or {}).get(ref['_lid'])


def _minter(flow):
    lz = flow.setdefault('localization', {})
    content = lz.setdefault('content', {})
    return _Catalog(flow, content, lz.get('locales'), lz.get('defaultLocale'), None, [])


def new_entry(flow, kind, values):
    """Add an entry to `flow` (in place) and return its ref. `values` is keyed by locale id;
    pass only the locales you actually have text for."""
    if kind not in KINDS:
        raise ValueError(f'kind must be one of {KINDS}, not {kind!r}')
    cat = _minter(flow)
    cid = cat.mint()
    cat.content[cid] = {'kind': kind,
                        'values': {l: v for l, v in values.items() if not is_empty(kind, v)}}
    return {'_lid': cid}


def copy_entry(flow, ref):
    """An independent copy of the entry `ref` names, under a new id. Use it when ONE use of a
    shared entry must change and the others must not."""
    e = entry_for(flow, ref)
    if e is None:
        raise KeyError(f'dangling ref {ref["_lid"]!r}')
    return new_entry(flow, e['kind'], copy.deepcopy(e['values']))


# --- renaming a locale ------------------------------------------------------------------------

class RenameError(ValueError):
    """The locale cannot be renamed as asked; the message says why and nothing was changed."""


def _values_maps(cfg):
    """Every `values` map keyed by locale: catalog entries, and inline localizable values
    anywhere in the document (a fragment not yet catalogued, a pre-013 flow)."""
    out = []
    content = (cfg.get('localization') or {}).get('content') if is_catalog(cfg) else None
    for e in (content.values() if _rec(content) else ()):
        if _rec(e) and _rec(e.get('values')):
            out.append(e)

    def walk(o):
        if isinstance(o, list):
            for x in o:
                walk(x)
        elif _rec(o):
            if o.get('_localizable') is True and _rec(o.get('values')):
                out.append(o)
            for k, x in o.items():
                if k != 'localization':
                    walk(x)
    walk(cfg)
    return out


def _locale_lists(cfg):
    """The `locales` lists and the holders of `defaultLocale`: the catalog's and the legacy
    top-level echo a saved document also carries."""
    holders = [cfg]
    if is_catalog(cfg):
        holders.append(cfg['localization'])
    return holders


def rename_locale(doc, old, new):
    """Return `(new_doc, counts)` with locale `old` renamed to `new`. Never mutates `doc`.

    `doc` is a bare config or a `flows config get` envelope. `counts` says what changed:
    `locales`, `defaultLocale`, `values` and `remote_configs`. Raises `RenameError`, changing
    nothing, when `new` is not a code the publish accepts, when the document already has `new`
    anywhere (merging two locales is a decision, not a rename), or when it has no `old`.
    """
    if not (isinstance(old, str) and old and isinstance(new, str) and new):
        raise RenameError(f'rename needs two locale ids, got {old!r} and {new!r}')
    if old == new:
        raise RenameError(f'{old!r} is already the name')
    if not LOCALE_CODE.fullmatch(new):
        raise RenameError(
            f'{new!r} is not `language[-Script][-REGION]` (`en`, `pt-BR`, `zh-Hans`, `es-419`): '
            f'the publish refuses it.')
    if not _rec(doc):
        raise RenameError('not a flow config (expected a JSON object)')
    envelope = 'screens' not in doc and _rec(doc.get('config'))
    out = copy.deepcopy(doc)
    cfg = out['config'] if envelope else out
    remotes = out.get('remote_configs') if envelope else None
    remotes = [r for r in remotes if _rec(r)] if isinstance(remotes, list) else []

    holders = _locale_lists(cfg)
    maps = _values_maps(cfg)
    clash = []
    for h in holders:
        for l in h.get('locales') if isinstance(h.get('locales'), list) else ():
            if _rec(l) and new in (l.get('id'), l.get('code')):
                clash.append('a declared locale')
        if h.get('defaultLocale') == new:
            clash.append('defaultLocale')
    if any(new in m['values'] for m in maps):
        clash.append(f'{sum(1 for m in maps if new in m["values"])} values map(s)')
    if any(r.get('locale') == new for r in remotes):
        clash.append('remote_configs')
    if clash:
        raise RenameError(
            f'{new!r} is already in this document ({", ".join(sorted(set(clash)))}), so renaming '
            f'{old!r} onto it would merge two locales and overwrite one side\'s values. Decide '
            f'which values to keep with the user first.')

    counts = {'locales': 0, 'defaultLocale': 0, 'values': 0, 'remote_configs': 0}
    for h in holders:
        for l in h.get('locales') if isinstance(h.get('locales'), list) else ():
            if _rec(l) and old in (l.get('id'), l.get('code')):
                for k in ('id', 'code'):
                    if l.get(k) == old:
                        l[k] = new
                counts['locales'] += 1
        if h.get('defaultLocale') == old:
            h['defaultLocale'] = new
            counts['defaultLocale'] += 1
    for m in maps:
        if old in m['values']:
            # Same key order, so a diff of the document shows a rename and nothing else.
            m['values'] = {(new if k == old else k): v for k, v in m['values'].items()}
            counts['values'] += 1
    for r in remotes:
        if r.get('locale') == old:
            r['locale'] = new
            counts['remote_configs'] += 1
    if not any(counts.values()):
        declared = [l.get('id') for h in holders for l in (h.get('locales') or []) if _rec(l)]
        raise RenameError(f'no locale {old!r} in this document; it declares {declared}')
    return out, counts


# --- CLI ------------------------------------------------------------------------------------

def _rename_main(doc, src, out_path, old, new):
    try:
        out, counts = rename_locale(doc, old, new)
    except RenameError as exc:
        print(f'not renamed: {exc}', file=sys.stderr)
        return 2
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f'renamed {old} -> {new} in {out_path}: {counts["locales"]} locale entr'
          f'{"y" if counts["locales"] == 1 else "ies"}, {counts["values"]} values map(s)'
          + (', defaultLocale' if counts['defaultLocale'] else '')
          + (f', {counts["remote_configs"]} remote config(s)' if counts['remote_configs'] else ''))
    if counts['remote_configs']:
        print('send the renamed remote_configs back with the config: '
              '`flows config update --remote-configs`')
    return 0


def _main(argv):
    out_path = None
    if '--out' in argv:
        i = argv.index('--out')
        out_path = argv[i + 1] if i + 1 < len(argv) else ''
        argv = argv[:i] + argv[i + 2:]
    if (len(argv) < 2 or argv[0] not in ('catalog', 'resolve', 'rename') or out_path == ''
            or (argv[0] == 'rename' and len(argv) != 4)):
        print(__doc__.split('CLI:')[1].split('`catalog` prints')[0].strip(), file=sys.stderr)
        return 2
    cmd, src = argv[0], argv[1]
    out_path = out_path or src
    try:
        with open(src, encoding='utf-8') as f:
            doc = json.load(f)
    except (OSError, ValueError) as exc:
        print(f'cannot read {src}: {exc}', file=sys.stderr)
        return 2
    if cmd == 'rename':
        return _rename_main(doc, src, out_path, argv[2], argv[3])
    # A `flows config get` envelope is catalogued inside and written back as an envelope, so the
    # working file keeps the shape `config update` and `diff-config.py` expect.
    envelope = _rec(doc) and 'screens' not in doc and _rec(doc.get('config'))
    cfg = doc['config'] if envelope else doc
    if cmd == 'resolve':
        json.dump(resolve(cfg), sys.stdout, ensure_ascii=False, indent=2)
        return 0
    try:
        out, warnings = catalog(cfg)
    except MigrationError as exc:
        print(f'not catalogued: {exc}', file=sys.stderr)
        return 2
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(dict(doc, config=out) if envelope else out, f, ensure_ascii=False, indent=2)
    n = len(out['localization']['content'])
    print(f'catalogued -> {out_path} ({n} entries, schemaVersion {SCHEMA_VERSION})')
    dropped = [w for w in warnings if w['code'] != 'screen-name-repaired']
    for w in warnings:
        label = 'DROPPED' if w in dropped else 'RENAMED'
        print(f'{label} [{w["code"]}] {w["path"]}: {w["message"]}', file=sys.stderr)
    return 1 if dropped else 0


if __name__ == '__main__':
    sys.exit(_main(sys.argv[1:]))
