"""The Element, Product and System variables a Variables row of a custom element can bind.

A `toView` row (`field = variable`) can name, besides a flow variable, one of these values of the
flow. The view reads its live value at each redraw, with the type below. A `toVariable` or `both`
row writes into its variable, so it names a flow variable set by the app, never one of these.
"""

TEXT, NUMBER, FLAG = 'text', 'a number', 'true or false'

#: The inputs whose `customId` names `<customId>.value` (text) and `<customId>.isValid`.
INPUT_TYPES = ('text-input', 'email-input', 'password-input', 'number-input', 'phone-input')
#: As an input, but `<customId>.value` is a number: Unix milliseconds, no value until a pick.
PICKER_TYPES = ('date-picker', 'time-picker', 'date-time-picker')
#: A wheel always holds one of its numbers: `<customId>.value` only, a number.
WHEEL = 'wheel-range-picker'
SYSTEM_READS = ('system.platform', 'system.region', 'system.language')
PRODUCT_FLAGS = ('is_free_trial', 'is_pay_up_front', 'is_pay_as_you_go', 'is_monthly_plan',
                 'has_intro_price')


def _holders(doc):
    for s in doc.get('screens') or []:
        if isinstance(s, dict):
            yield (s.get('elements') or {}).get('map') or {}
    for c in (doc.get('components') or {}).values():
        if isinstance(c, dict):
            yield c.get('map') or {}


def bindable_reads(doc, product_fields):
    """`variableId -> value type` of each Element, Product and System variable that a `toView`
    row of `doc` (a config) can bind. A flow variable with the same id is not one of these: it
    keeps its own meaning, so look in `variables` first."""
    out = {}
    for s in doc.get('screens') or []:
        for g in (s.get('selectableGroups') or []) if isinstance(s, dict) else []:
            gid = g.get('id') if isinstance(g, dict) else None
            if not (isinstance(gid, str) and gid):
                continue
            if g.get('type') == 'single_choice':
                out.setdefault(f'{gid}.selectedOptionId', TEXT)
                out.setdefault(f'{gid}.selectedOptionTitle', TEXT)
            elif g.get('type') == 'toggle':
                out.setdefault(f'{gid}.isActive', FLAG)
            elif g.get('type') == 'product':
                for field in product_fields:
                    out.setdefault(f'{gid}.selectedProduct.{field}',
                                   FLAG if field in PRODUCT_FLAGS else TEXT)
    for element_map in _holders(doc):
        for e in element_map.values():
            if not isinstance(e, dict):
                continue
            cid = (e.get('props') or {}).get('customId')
            if not (isinstance(cid, str) and cid):
                continue
            if e.get('type') == WHEEL:
                out.setdefault(f'{cid}.value', NUMBER)
            elif e.get('type') in INPUT_TYPES + PICKER_TYPES:
                out.setdefault(f'{cid}.value', NUMBER if e['type'] in PICKER_TYPES else TEXT)
                out.setdefault(f'{cid}.isValid', FLAG)
            elif e.get('type') == 'loader':
                out.setdefault(f'{cid}.isFinished', FLAG)
    for sid in SYSTEM_READS:
        out.setdefault(sid, TEXT)
    return out


def holder_screens(doc, holder_id, in_component):
    """The screens a custom element of a screen or a reusable component shows on: the screen
    itself, or each screen whose hierarchy places the component, also through another one."""
    screens = [s for s in doc.get('screens') or [] if isinstance(s, dict)]
    if not in_component:
        return [s for s in screens if s.get('id') == holder_id]
    components = doc.get('components') or {}

    def places(node, seen):
        if not isinstance(node, dict):
            return False
        nid = node.get('id')
        if node.get('type') == 'global':
            if nid == holder_id:
                return True
            inner = components.get(nid) if nid not in seen else None
            if isinstance(inner, dict) and places(inner.get('hierarchy'), seen | {nid}):
                return True
        return any(places(c, seen) for c in node.get('children') or [])

    return [s for s in screens
            if places((s.get('elements') or {}).get('hierarchy'), frozenset())]


def _off_screen(variable_id, screens):
    head, sep, _ = variable_id.partition('.selectedProduct.')
    if not sep:
        return None
    missing = [s.get('id') for s in screens
               if not any(isinstance(g, dict) and g.get('id') == head
                          and g.get('type') == 'product'
                          for g in s.get('selectableGroups') or [])]
    if not missing:
        return None
    return (f'{variable_id!r} reads the product group {head!r}, which is not on screen '
            f'{", ".join(map(str, missing))} where the row shows. A row reads the product group '
            f'of its own screen, as a condition or a text does: put the group on that screen')


def untitled_options(doc, variable_id, screens):
    """The options with no Title (`customTitle`) of the single choice group that a row on
    `<group>.selectedOptionTitle` reads, on the `screens` where the row shows: each one's
    `customId`, or its element id. A selected option with no Title sends empty text."""
    head, sep, tail = variable_id.rpartition('.selectedOptionTitle')
    if not (sep and head and not tail):
        return []
    ids = {s.get('id') for s in screens
           if any(isinstance(g, dict) and g.get('id') == head and g.get('type') == 'single_choice'
                  for g in s.get('selectableGroups') or [])}
    maps = [(s.get('elements') or {}).get('map') or {} for s in screens if s.get('id') in ids]
    for cid, c in (doc.get('components') or {}).items():
        if isinstance(c, dict) and ids & {s.get('id') for s in holder_screens(doc, cid, True)}:
            maps.append(c.get('map') or {})
    out = []
    for element_map in maps:
        for eid, e in element_map.items():
            props = (e.get('props') or {}) if isinstance(e, dict) else {}
            if props.get('groupId') != head:
                continue
            title = props.get('customTitle')
            name = props.get('customId') or eid
            if not (isinstance(title, str) and title.strip()) and name not in out:
                out.append(name)
    return out


def row_issue(variable_id, direction, reads, screens=()):
    """Why a row that names no flow variable stops the publish, or None. `reads` is
    `bindable_reads()` of the config; `screens` is `holder_screens()` of the row's element."""
    if variable_id in reads:
        if direction == 'toView':
            return _off_screen(variable_id, screens)
        return (f'{variable_id!r} is an Element, Product or System variable: it only sends a '
                f'value into the view. A row the view\'s message writes takes a flow variable '
                f'set by the app')
    return (f'{variable_id!r} is not a flow variable, and not an Element, Product or System '
            f'variable a row can send into the view (an input value or validity, a single '
            f'choice option ID or title, a toggle, a loader\'s finished state, a field of '
            f'`<product group>.selectedProduct`, or system.platform, system.region or '
            f'system.language)')
