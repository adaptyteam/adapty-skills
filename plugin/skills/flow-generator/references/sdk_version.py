"""The `sdk.version` system variable: the installed native Adapty SDK version, which the wrapper
SDKs (React Native, Flutter, Unity, Kotlin Multiplatform, Capacitor) report as the native one.

Read-only device context, like `system.platform`: the transform service compiles it, and nothing
in the document produces it. Only a condition reads it, and only as the LEFT operand of `>=` or
`<` against a string threshold `major.minor[.patch]` (`"4.4"` means 4.4.0). An installed version
the SDK cannot report is below every threshold: `<` is true and `>=` false.

It may appear only in:
- a Conditional Action case predicate,
- a conditional visibility condition,
- a case predicate of a `text` element's conditional content (shared, or each locale of `values`),
- the condition of a custom state or the Disabled system state,
and inside their `&&` / `||` groups. Anything else (a text span, a rich string, a `setVariable`
target or value, `==` / `in`, another `switch`) is refused with `invalid_sdk_version_condition`,
which no flag lets publish. A `variables[]` entry with the id `sdk.version` is an ordinary custom
variable, and then `>=` on it is refused like `>=` on any other operand.

Imported by `flowkit.py` and `verify-config.py`, which keep one copy of the rule here.
"""
import re

VARIABLE_ID = 'sdk.version'
OPERATORS = ('>=', '<')
CODE = 'invalid_sdk_version_condition'
# ASCII digits only, as stored: `4.4`, `4.4.1`, leading zeroes allowed.
_THRESHOLD = re.compile(r'[0-9]+\.[0-9]+(?:\.[0-9]+)?\Z')


def is_threshold(value):
    return isinstance(value, str) and bool(_THRESHOLD.match(value))


def is_operand(node):
    """A `var` node reading `sdk.version` (the caller decides whether a custom variable shadows it)."""
    return (isinstance(node, dict) and node.get('type') == 'var'
            and node.get('variableId') == VARIABLE_ID)


def is_comparison(node):
    """A `>=` / `<` with `sdk.version` on the left: the condition walkers accept it as is and
    leave its threshold to `issues()`."""
    return (isinstance(node, dict) and node.get('type') in OPERATORS
            and is_operand(node.get('left')))


def _is_reference(node):
    return is_operand(node) or (
        isinstance(node, dict) and node.get('type') == 'variable'
        and isinstance(node.get('attrs'), dict)
        and node['attrs'].get('variableId') == VARIABLE_ID)


def issues(screens, components=None, custom_ids=()):
    """Yield `(code, path, message)` for each use the service refuses. Port of the service's walk:
    supported contexts check the comparison, every other read of the id is refused where it is."""
    if VARIABLE_ID in custom_ids:
        # A custom variable keeps its meaning, and `>=` exists only for the system one.
        def shadowed(o, path):
            if isinstance(o, dict):
                if o.get('type') == '>=' and is_operand(o.get('left')):
                    yield (CODE, f'{path}.type', f'"{VARIABLE_ID}" is a variables[] entry here, '
                           f'so it is not the SDK version, and ">=" works only on the SDK version')
                for k, v in o.items():
                    yield from shadowed(v, f'{path}.{k}')
            elif isinstance(o, list):
                for i, v in enumerate(o):
                    yield from shadowed(v, f'{path}[{i}]')
        for s in screens or []:
            yield from shadowed(s, f'screens[{s.get("id")!r}]' if isinstance(s, dict) else 'screens')
        yield from shadowed(components or {}, 'components')
        return

    out = []

    def comparison(node, path):
        if node.get('type') not in OPERATORS:
            out.append((CODE, f'{path}.type', f'"{VARIABLE_ID}" is compared with '
                        f'{node.get("type")!r}; only ">=" (this version and above) and "<" '
                        f'(below this version) work'))
            return
        right = node.get('right')
        if not (isinstance(right, dict) and right.get('type') == 'const'
                and is_threshold(right.get('value'))):
            out.append((CODE, f'{path}.right', f'"{VARIABLE_ID}" needs a threshold string '
                        f'"major.minor" or "major.minor.patch" in ASCII digits, as a const'))

    def predicate(node, path):
        if isinstance(node, dict) and node.get('type') in ('&&', '||') \
                and isinstance(node.get('predicates'), list):
            for k, v in node.items():
                if k == 'predicates':
                    for i, p in enumerate(v):
                        predicate(p, f'{path}.predicates[{i}]')
                else:
                    walk(v, f'{path}.{k}')
            return
        if not (isinstance(node, dict) and is_operand(node.get('left'))):
            walk(node, path)
            return
        comparison(node, path)
        for k, v in node.items():
            if k != 'left':
                walk(v, f'{path}.{k}')

    def cases(sw, path):
        for k, v in sw.items():
            if k != 'cases' or not isinstance(v, list):
                walk(v, f'{path}.{k}')
                continue
            for i, c in enumerate(v):
                if not isinstance(c, list):
                    walk(c, f'{path}.cases[{i}]')
                    continue
                for j, part in enumerate(c):
                    (predicate if j == 0 else walk)(part, f'{path}.cases[{i}][{j}]')

    def is_switch(o):
        return isinstance(o, dict) and o.get('type') == 'switch' and isinstance(o.get('cases'), list)

    def text_content(content, path):
        if is_switch(content):
            cases(content, path)
        elif (isinstance(content, dict) and content.get('_localizable') is True
              and isinstance(content.get('values'), dict)):
            for k, v in content.items():
                if k != 'values':
                    walk(v, f'{path}.{k}')
                    continue
                for loc, lv in v.items():
                    (cases if is_switch(lv) else walk)(lv, f'{path}.values.{loc}')
        else:
            walk(content, path)

    def visibility(vis, path):
        for k, v in vis.items():
            (predicate if k == 'condition' else walk)(v, f'{path}.{k}')

    def walk(o, path):
        if isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f'{path}[{i}]')
            return
        if not isinstance(o, dict):
            return
        if _is_reference(o):
            out.append((CODE, path, f'"{VARIABLE_ID}" works only as the left operand of ">=" '
                        f'or "<" in a condition: a Conditional Action case, a visibility '
                        f'condition, a conditional text case or a custom or Disabled state'))
            return
        if o.get('type') == 'conditional' and isinstance(o.get('payload'), dict) \
                and isinstance(o['payload'].get('cases'), list):
            for k, v in o.items():
                if k != 'payload':
                    walk(v, f'{path}.{k}')
                else:
                    cases(v, f'{path}.payload')
            return
        element = isinstance(o.get('type'), str)
        for k, v in o.items():
            at = f'{path}.{k}'
            if k == 'visibility' and isinstance(v, dict) and v.get('type') == 'conditional':
                visibility(v, at)
            elif element and k == 'states' and isinstance(v, list):
                for i, st in enumerate(v):
                    sp = f'{at}[{i}]'
                    if isinstance(st, dict) and (st.get('type') == 'custom' or (
                            st.get('type') == 'system' and st.get('id') == 'disabled')):
                        for sk, sv in st.items():
                            (predicate if sk == 'condition' else walk)(sv, f'{sp}.{sk}')
                    else:
                        walk(st, sp)
            elif element and k == 'props' and o.get('type') == 'text' and isinstance(v, dict):
                for pk, pv in v.items():
                    pat = f'{at}.{pk}'
                    if pk == 'content':
                        text_content(pv, pat)
                    elif pk == 'visibility' and isinstance(pv, dict) \
                            and pv.get('type') == 'conditional':
                        visibility(pv, pat)
                    else:
                        walk(pv, pat)
            else:
                walk(v, at)

    for s in screens or []:
        walk(s, f'screens[{s.get("id")!r}]' if isinstance(s, dict) else 'screens')
    for cid, content in (components or {}).items():
        walk(content, f'components[{cid!r}]')
    yield from out
