#!/usr/bin/env python3
"""One layout of a flow draft as one flow config, for `flows config preview`, `shoot.sh` and `config validate`.

    python3 layout-config.py DRAFT_JSON [LAYOUT] [-o OUT]
    python3 layout-config.py DRAFT_JSON --list

DRAFT_JSON is the output of `flows draft get --json`. LAYOUT is a layout ID or a layout name ("Tablet");
with none, the default layout. The config is the one the server publishes for that layout: the shared
content (locales, variables, theme, components, fonts, icons) with the layout's screens and screen meta.
`breakpoints` is left out: the server picks a layout for each device at publish time, and the render
page draws one config. Prints the path it wrote (default: next to DRAFT_JSON, `<draft>.<layout>.config.json`).
"""
import argparse
import json
import re
import sys
from pathlib import Path

SHARED_KEYS = ('locales', 'defaultLocale', 'variables', 'theme', 'components', 'schemaVersion',
               'localization', 'previewValues', 'screenShownAction')


def fail(message):
    print(f'layout-config: {message}', file=sys.stderr)
    sys.exit(1)


def pick(layouts, wanted):
    if wanted is None:
        found = [layout for layout in layouts if layout.get('is_default')]
    else:
        found = [layout for layout in layouts if layout.get('flow_version_layout_id') == wanted]
        if not found:
            found = [layout for layout in layouts
                     if ((layout.get('breakpoint') or {}).get('name') or '').casefold() == wanted.casefold()]
    if len(found) != 1:
        names = ', '.join(describe(layout) for layout in layouts)
        fail(f'{"no" if not found else "more than one"} layout matches {wanted or "the default"}; the layouts: {names}')
    return found[0]


def describe(layout):
    breakpoint = layout.get('breakpoint') or {}
    bits = [breakpoint.get('name') or '(no name)', breakpoint.get('platform'), breakpoint.get('device'),
            f'min width {breakpoint["minWidth"]}' if breakpoint.get('minWidth') else None,
            breakpoint.get('size'), 'default' if layout.get('is_default') else None]
    return f'{" · ".join(bit for bit in bits if bit)} ({layout.get("flow_version_layout_id")})'


def merge(shared, layout_config):
    config = {key: shared[key] for key in SHARED_KEYS if shared.get(key) is not None}
    config['screens'] = layout_config.get('screens', [])
    shared_meta, layout_meta = shared.get('_meta') or {}, layout_config.get('_meta') or {}
    if shared_meta or layout_meta:
        config['_meta'] = {'icons': shared_meta.get('icons', []), 'fonts': shared_meta.get('fonts', []),
                           'screens': layout_meta.get('screens') or shared_meta.get('screens') or {}}
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('draft')
    parser.add_argument('layout', nargs='?')
    parser.add_argument('-o', '--out')
    parser.add_argument('--list', action='store_true')
    args = parser.parse_args()

    try:
        draft = json.loads(Path(args.draft).read_text())
    except (OSError, ValueError) as error:
        fail(f'cannot read {args.draft}: {error}')
    if not isinstance(draft, dict) or 'shared_config' not in draft or 'layouts' not in draft:
        fail(f'{args.draft} is not `flows draft get --json` output (no shared_config and layouts); '
             'a `flows config get` envelope holds the default layout only')
    layouts = draft['layouts']
    if args.list:
        for layout in layouts:
            print(describe(layout))
        return
    layout = pick(layouts, args.layout)
    config = merge(draft['shared_config'], layout.get('config') or {})
    slug = re.sub(r'[^a-z0-9]+', '-', ((layout.get('breakpoint') or {}).get('name') or
                                        layout['flow_version_layout_id']).casefold()).strip('-')
    out = Path(args.out) if args.out else Path(args.draft).with_name(f'{Path(args.draft).stem}.{slug}.config.json')
    out.write_text(json.dumps(config, ensure_ascii=False, indent=2))
    print(out)


if __name__ == '__main__':
    main()
