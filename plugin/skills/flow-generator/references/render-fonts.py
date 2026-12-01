#!/usr/bin/env python3
"""A RENDER copy that draws the app's uploaded fonts before the first publish. Never a config to save.

The render page loads a custom face only from `_meta.fonts[].url`, and that copy is filled by
`flows publish` from the app's fonts. So before the first publish, a screen styled with a font
uploaded through `fonts upload` renders in a fallback serif. This fills the missing entries the way
the publish does, in a copy that only the render reads:

    render-fonts.py --missing <config.json>
        prints each family reference with no usable `_meta.fonts` entry, one per line; nothing = none

    render-fonts.py <config.json> <fonts.json> <out.json>
        <fonts.json> is the saved answer of `$ADAPTY fonts list --app <APP_ID> --json`.
        Writes <out.json>: the config with an entry for each missing family the app has, and every
        reference to such a family by name pointed at its id. Prints what it added, and each
        reference it could not match, to stderr. Exit 0 when it wrote the copy.

`shoot.sh` runs both when it is given APP=<app uuid>. **Never save the copy** (`flows config
update`): the saved config keeps `_meta.fonts` as the publish writes it, see flow-schema.md trap 8.

A config names a custom family under a key ending in `family` as `{"type": "user", "id": ...}`, the
id being the family id or, by name, the family whose name equals it trimmed and case-folded when
exactly one does. That matching, and the entry's shape, are the CLI publish's own (`flow-fonts.ts`).
"""
import json
import sys
import uuid


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def body(doc):
    """`flows config get` answers an envelope; a working file is the bare config. Both are read."""
    return doc['config'] if isinstance(doc, dict) and isinstance(doc.get('config'), dict) else doc


def references(cfg):
    """The custom family references of a config, first appearance first; `_meta` is a copy, not a use."""
    found = []

    def walk(value, key):
        if isinstance(value, list):
            for item in value:
                walk(item, key)
            return
        if not isinstance(value, dict):
            return
        if key.lower().endswith('family') and value.get('type') == 'user' and isinstance(value.get('id'), str):
            if value['id'] not in found:
                found.append(value['id'])
        for k, v in value.items():
            walk(v, k)

    walk({k: v for k, v in cfg.items() if k != '_meta'}, '')
    return found


def _has_url(entry):
    if isinstance(entry.get('url'), str) and entry['url']:
        return True
    return any(isinstance(f, dict) and isinstance(f.get('url'), str) and f['url'] for f in entry.get('faces') or [])


def _uuid_hex(text):
    try:
        return uuid.UUID(text.strip()).hex
    except (ValueError, AttributeError):
        return None


def _name_key(name):
    return name.strip().casefold()


def missing(cfg):
    """References the render page cannot draw: no `_meta.fonts` entry with that id and a file URL."""
    stored = {str(e.get('id')): e for e in ((cfg.get('_meta') or {}).get('fonts') or []) if isinstance(e, dict)}
    return [r for r in references(cfg) if not (r in stored and _has_url(stored[r]))]


def resolve(ref, families):
    """(family, problem): a UUID matches a family id by value; any other text, the one family with that name."""
    hx = _uuid_hex(ref)
    if hx is not None:
        fam = next((f for f in families if _uuid_hex(str(f.get('id'))) == hx), None)
        return fam, (None if fam else 'no font of this app has that id')
    named = [f for f in families if _name_key(str(f.get('name') or '')) == _name_key(ref)]
    if len(named) > 1:
        return None, f'{len(named)} fonts of this app have that name'
    return (named[0], None) if named else (None, 'no font of this app has that id or name')


def _compact(d):
    return {k: v for k, v in d.items() if v is not None}


def entry(fam):
    """The `_meta.fonts` entry the publish writes for a family: its URL is its default face's file."""
    faces = fam.get('faces') or []
    dflt = next((f for f in faces if f.get('id') == fam.get('default_face_id')), None) or {}
    url = dflt.get('file_url') or ''
    return _compact({
        'id': fam.get('id'), 'name': fam.get('name'), 'url': url,
        'iosName': dflt.get('font_alias_ios'), 'androidName': dflt.get('font_alias_android'),
        'faces': [_compact({'id': f.get('id'), 'url': f.get('file_url') or url,
                            'iosName': f.get('font_alias_ios'), 'androidName': f.get('font_alias_android'),
                            'weight': f.get('weight'), 'italic': f.get('italic'),
                            'isDefault': f.get('is_default')}) for f in faces],
    })


def _repoint(value, key, renames):
    if isinstance(value, list):
        for item in value:
            _repoint(item, key, renames)
    elif isinstance(value, dict):
        if key.lower().endswith('family') and value.get('type') == 'user' and value.get('id') in renames:
            value['id'] = renames[value['id']]
        for k, v in value.items():
            if k != '_meta':
                _repoint(v, k, renames)


def fill(doc, families):
    """(doc, added, unmatched): the render copy, the family names added, and (reference, why) pairs."""
    cfg = body(doc)
    meta = cfg.setdefault('_meta', {})
    fonts = [e for e in (meta.get('fonts') or []) if isinstance(e, dict)]
    added, unmatched, renames = [], [], {}
    for ref in missing(cfg):
        fam, why = resolve(ref, families)
        if fam is None:
            unmatched.append((ref, why))
            continue
        e = entry(fam)
        if not _has_url(e):
            unmatched.append((ref, 'the font has no uploaded file'))
            continue
        fonts = [x for x in fonts if str(x.get('id')) != str(e['id'])] + [e]
        if ref != e['id']:
            renames[ref] = e['id']
        added.append(e.get('name') or e['id'])
    meta['fonts'] = fonts
    if renames:
        _repoint(cfg, '', renames)
    return doc, added, unmatched


def main(argv):
    if len(argv) == 2 and argv[0] == '--missing':
        for ref in missing(body(load(argv[1]))):
            print(ref)
        return 0
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    doc = load(argv[0])
    listed = load(argv[1])
    families = listed.get('data') if isinstance(listed, dict) else listed
    if not isinstance(families, list):
        print('render-fonts: the fonts file is not the answer of `fonts list --json`', file=sys.stderr)
        return 2
    doc, added, unmatched = fill(doc, families)
    with open(argv[2], 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False)
    for name in added:
        print(f'render copy: draws the uploaded font {name} (never save this copy)', file=sys.stderr)
    for ref, why in unmatched:
        print(f'render copy: font {ref!r} still draws a fallback: {why}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
