"""The Type and ID of custom elements as they appear on one rendered screen."""
import re

CUSTOM_TYPE = re.compile(r'^[a-z0-9_]+$')


def rendered_custom_element_pairs(content, components):
    """Custom element occurrences on one screen, grouped by (Type, ID).

    Expand each mounted reusable component once per occurrence. Its hierarchy has no further
    component mounts in the published screen.
    """
    pairs = {}

    def visit(holder, in_component):
        element_map = holder.get('map') or {}
        pending = list(reversed((holder.get('hierarchy') or {}).get('children') or []))
        while pending:
            node = pending.pop()
            eid = node.get('id')
            if node.get('type') == 'global':
                component = components.get(eid) if not in_component else None
                if component:
                    visit(component, True)
                continue
            e = element_map.get(eid) or {}
            if e.get('type') == 'custom-element':
                props = e.get('props') or {}
                ctype, cid = props.get('customType'), props.get('customElementId') or ''
                if isinstance(ctype, str) and CUSTOM_TYPE.match(ctype) and isinstance(cid, str):
                    pairs.setdefault((ctype, cid), []).append((eid, in_component))
            pending.extend(reversed(node.get('children') or []))

    visit(content, False)
    return pairs
