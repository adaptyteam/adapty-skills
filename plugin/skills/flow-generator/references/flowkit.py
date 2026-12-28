"""flowkit — the mechanical half of authoring an Adapty flow config.

Scope is deliberately narrow. This owns the parts that are *error-prone but not creative*:

  * the `hierarchy` / `map` split — every node declared twice, in two structures that must
    agree exactly; an id in one and not the other is a broken config. `flatten()` makes that
    unrepresentable, and it is the reason this module exists. No JSON skeleton can help here.
  * the envelope, stamped at the `schemaVersion` whose shapes it emits — see `SCHEMA_VERSION`.
  * the localization catalog. Every helper here returns the INLINE authoring form
    (`{"_localizable": true, "values": {...}}`), which is easy to build and to read; `config()`
    moves every such value into `localization.content` and leaves a `{"_lid": ...}` ref in its
    place, through `localization.catalog()`, a port of the builder's own migration 013. A
    fragment you graft into a FETCHED config is still inline: run `localization.py catalog` over
    the document before you validate or write it, and `catalog_data()` when it adds a custom
    element's Data. Build such a fragment after
    `ids_after(fetched)`, so its element ids miss the live ones.
  * one canonical rich-text builder, with the span kinds named instead of guessed.

Not in scope: anything with a design opinion. Element shapes, card recipes, spacing — those are
`patterns.md`, and they are judgement, not shape. This module will happily build an ugly screen.

Trust order is unchanged: the live `validate` outranks a schema check, which outranks this file.
Run `tests/test-flowkit.py` after touching it.

    import flowkit as fk

    body = fk.stack([
        fk.text(fk.rich("Save "), preset="h1", color_id="ink"),
        fk.text(fk.rich("from ", fk.Var("<uuid>.prod_price")), preset="body", color_id="muted"),
    ], gap=8, padding=fk.pad(16, 16, 16, 16))

    cfg = fk.config(
        screens=[fk.screen("scr_main", [body], caption="Main", fill_=fk.fill("bg"), padding=fk.pad(0, 0, 0, 120))],
        colors=[("bg", "Background", "#FFFFFF", "#101014"),
                ("ink", "Ink", "#111114", "#F5F5F7")],
        typography=[("h1", "H1", 28, "bold"), ("body", "Body", 16, "regular")],
    )
"""
import copy
import json
import hashlib
import os
import re
import sys
import uuid

# `icons` sits beside this file and owns the one thing an author cannot invent: the Phosphor
# bundle's markup. It is imported at module scope, because `icon()` must be unable to emit a name
# the renderer resolves to nothing. The path fallback is for the ordinary
# case of importing flowkit from somewhere else — a directory-copy install has no package to
# import through, and `sys.path` is only touched when the plain import has already failed.
#
# Bytecode writing is suppressed across the import and then restored: a skill directory installs
# by plain COPY, so a `__pycache__` written into `references/` here would ship inside the next
# install — the defect `skill-validator` flagged once already. `.gitignore` hides it from git,
# which is exactly why it has to be prevented rather than noticed.
_bytecode = sys.dont_write_bytecode
sys.dont_write_bytecode = True
try:
    try:
        import icons
    except ImportError:  # pragma: no cover - importing flowkit from another directory
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import icons
    import sdk_version
    import localization
    import formulas
    import device_locale
    import wheel_range
    import preview_values
    import custom_element_rows
    from custom_element_identity import CUSTOM_TYPE, rendered_custom_element_pairs
finally:
    sys.dont_write_bytecode = _bytecode

#: The version whose shapes this module emits, which is the builder's own latest: array fills
#: (010), structured product refs (011), the screen product registry (012), the localization
#: catalog (013) and required unique screen names (014). The number declares which migrations a document has already been through, so
#: it may only be raised in step with what the module actually writes -- stamping a version
#: whose shapes are absent makes the builder SKIP the migration that would have produced them.
#: `config()` builds the v12 shapes and the 014 names itself (`screen(caption=)`) and gets 013
#: from `localization.catalog()`.
SCHEMA_VERSION = localization.SCHEMA_VERSION

# --- ids ---------------------------------------------------------------------------------

class Ids:
    """Sequential element ids. One instance per document, so ids are stable across a rebuild.

    `start` is the number the next id counts up from, and `taken` is a set of ids never to
    return; `ids_after()` sets both from a fetched config.
    """

    def __init__(self, prefix='el', *, start=0, taken=()):
        self.prefix, self.n, self.taken = prefix, start, set(taken)

    def __call__(self, kind='S'):
        while True:
            self.n += 1
            out = f'{self.prefix}_{self.n:03d}{kind}'
            if out not in self.taken:
                return out


_ids = Ids()


def _config_element_ids(cfg):
    """Every element id a config already holds: screen maps and hierarchies, and components."""
    out = set()

    def hier(node):
        if isinstance(node, dict):
            if isinstance(node.get('id'), str):
                out.add(node['id'])
            for kid in node.get('children') or []:
                hier(kid)

    for s in cfg.get('screens') or []:
        els = (s or {}).get('elements') or {}
        out.update(k for k in (els.get('map') or {}) if isinstance(k, str))
        hier(els.get('hierarchy'))
    for c in (cfg.get('components') or {}).values():
        out.update(k for k in ((c or {}).get('map') or {}) if isinstance(k, str))
        hier((c or {}).get('hierarchy'))
    out.discard('root')
    return out


def ids_after(config, *, prefix='el'):
    """Make every id minted from here on miss every element id in `config`.

        fetched = json.load(open('flow.backup.json'))
        fk.ids_after(fetched)          # once, before building anything
        scr = fk.screen('scr_offer', [...], caption='Offer')

    Call it when the screens you build go INTO a config you fetched -- one screen regenerated
    and patched in, or a new screen added. Ids count from 1 per run, so without this the
    patched screen reuses ids the live screens already carry: the generated script is one per
    flow, so a reused id collides there, and `verify-config.py` refuses the document.

    `config` is the fetched document (the bare config or the `flows config get` envelope) or a
    path to it. The counter starts past the highest `<prefix>_<number>` id in it and skips any
    id it holds anyway; every helper here mints through it. Returns the installed `Ids`.
    """
    if isinstance(config, (str, os.PathLike)):
        with open(config, encoding='utf-8') as fh:
            config = json.load(fh)
    if not isinstance(config, dict):
        raise TypeError(f'ids_after() takes a fetched config (a dict or a path to one), not '
                        f'{type(config).__name__}')
    if 'screens' not in config and isinstance(config.get('config'), dict):
        config = config['config']
    if not isinstance(config.get('screens'), list):
        raise ValueError('ids_after() was given a document with no `screens` list -- pass the '
                         'config you fetched, or the `flows config get` envelope around it')
    taken = _config_element_ids(config)
    number = re.compile(re.escape(prefix) + r'_(\d+)[A-Za-z]?\Z')
    start = max((int(m.group(1)) for m in map(number.match, taken) if m), default=0)
    global _ids
    _ids = Ids(prefix, start=start, taken=taken)
    return _ids

# An id that reaches the generated runtime script as an identifier: group ids, input
# customIds, custom variable ids. Same pattern as `verify-config.py`'s `_ID_RE`.
_IDENT = re.compile(r'[A-Za-z0-9_]+')

# `language[-Script][-REGION]` as the transformer accepts it: any casing, `-` or `_`. It writes
# every code out in one casing (`pt-br` ships as `pt-BR`), so casing is not checked here. Same
# pattern as `verify-config.py`'s `LOCALE_CODE`.
LOCALE_CODE = re.compile(r'(?i)[a-z]{2,4}(?:[-_][a-z]{4})?(?:[-_](?:[a-z]{2,3}|[0-9]{3}))?\Z')


def eid(kind='S'):
    """Mint an id from the module-level counter. Use your own `Ids()` for several documents;
    `ids_after(fetched)` when what you build goes into a fetched config."""
    return _ids(kind)


# --- primitives --------------------------------------------------------------------------

def color(color_id):
    """A reference to a theme colour by id.

    Takes the id string only. A dict passed here (a fill layer, a hex colour, a theme entry)
    would be wrapped as `colorId` and emit a colour that draws nothing, so it raises.
    """
    if not isinstance(color_id, str) or not color_id.strip():
        raise TypeError(f'color() takes a theme colour id string, got {color_id!r}. For a literal '
                        f'colour use hex_color(); a fill layer belongs only in `fill`.')
    return {'type': 'color-style', 'colorId': color_id}


# A THEME colour must be exactly `#RRGGBB`; the transform service enforces it.
# In `theme.colors[].light/dark`, a 3-digit (`#fff`), 8-digit (`#RRGGBBAA`),
# 7-digit, unprefixed (`FFFFFF`) or EMPTY hex is refused — and refused with the
# location-free `Generated JSON failed schema validation`, which names no field, and
# `config preview` (which draws light mode only) cannot see it. The published schema's hex
# pattern `^(?:#[0-9A-Fa-f]{6})?$` catches all of these but the EMPTY string. The cheapest
# possible defect to introduce and one of the most expensive to diagnose.
#
# The service's constraint is POSITION-SCOPED and this is not a detail: in an ELEMENT
# position (`props.fill.color`, `props.color`) the same service accepts a 3-digit hex, an
# 8-digit one and an empty string — real exports carry 8 eight-digit and 16 empty values
# there and validate clean. So this raises for theme colours only; a blanket rule would
# reject documents the builder itself produces. Write `#RRGGBB` everywhere regardless: the
# schema's pattern covers element colours too.
THEME_HEX = re.compile(r'#[0-9A-Fa-f]{6}\Z')


def check_theme_hex(value, where):
    if not (isinstance(value, str) and THEME_HEX.match(value)):
        raise ValueError(
            f'{where}: theme colour {value!r} must be exactly #RRGGBB (6 hex digits). The '
            f'transform service refuses anything else here — including #RGB, #RRGGBBAA and an '
            f'empty string — with the location-free "Generated JSON failed schema validation", '
            f'which names no field. Element colours are laxer; theme colours are not.')
    return value


def hex_color(hexval, opacity=None):
    """A literal colour. `opacity` is a 0-100 PERCENTAGE, not a fraction (trap 11)."""
    out = {'type': 'hex', 'hex': hexval}
    if opacity is not None:
        out['opacity'] = opacity
    return out


def fill(color_id=None, *, hexval=None, opacity=None, layers=None):
    """A fill. v10 spells this as an ARRAY of layers, drawn bottom to top.

    One layer is `fill('card')` or `fill(hexval=...)`; a stack is the layer helpers concatenated,
    or `layers=`: `image_fill(url, preview=p) + fill(hexval='#000000', opacity=40)` is a photo
    under a scrim. When the stack must change between light and dark, put it in a theme colour
    (`config(colors=...)`) and fill with `fill(color_id)`.
    """
    if layers is not None:
        return list(layers)
    if opacity is not None and hexval is None:
        raise TypeError('fill(opacity=...) applies to hexval; a theme colour carries its own')
    c = color(color_id) if color_id is not None else hex_color(hexval, opacity)
    return [{'type': 'color', 'color': c}]


FILL_LAYER_TYPES = ('color', 'gradient', 'image', 'video')


def _check_fill(value, where):
    """A `fill` is a LIST of layers, each `{type: color|gradient|image|video, ...}` -- what
    `fill()`, `gradient()` and `image_fill()` return. A colour id string, a bare `color()` ref or
    a single layer dict is the wrong shape and the schema check refuses it, so it raises here."""
    if value is None:
        return None
    ok = (isinstance(value, list) and value
          and all(isinstance(l, dict) and l.get('type') in FILL_LAYER_TYPES for l in value))
    if not ok:
        hint = (f'fill({value!r})' if isinstance(value, str) else
                'fill(color_id), fill(hexval=...), gradient(...) or image_fill(...)')
        raise TypeError(f'{where}(fill_={value!r}) is not a fill. A fill is a list of layers; '
                        f'pass {hint}.')
    return value


def gradient(angle, *stops, theme=None):
    """`gradient(180, ('#E1D6EB', 0), ('#EDE9F0', 1))`, or with a per-stop alpha as a third
    item: `gradient(180, ('#0E9F6E', 0, 100), ('#0E9F6E', 1, 22))`. 180 runs position 0 at the
    top to 1 at the bottom, 0 the reverse, 90 left to right. Any other angle tilts with the box's
    proportions on the phones, not as in CSS (flow-schema.md, "A fill is a layer stack").

    A stop may be a theme colour instead of a hex, `(color('brand'), 0)`: the gradient then
    follows light and dark mode. Only a colour that is one solid colour in each appearance works
    there; any other is dropped from the gradient. Pass the config's `theme` to have that checked.
    A style carries its own alpha, so a style stop takes no third item.

    A fade whose last stop IS the page colour makes the element's tail invisible, so it renders
    shorter than it is — see trap 12. Stop one step short of the background, or better, fade
    ONE hex toward transparency with the opacity form: that survives a change of background,
    where a hardcoded near-background stop silently stops matching.
    """
    out = []
    for stop in stops:
        h, p, *alpha = stop
        if isinstance(h, dict) and h.get('type') == 'color-style':
            if alpha:
                raise ValueError(f'gradient stop {stop!r}: a theme colour carries its own alpha; '
                                 f'drop the third item or use a hex stop')
            if theme is not None:
                entry = next((c for c in theme.get('colors') or []
                              if c.get('id') == h.get('colorId')), None)
                if entry is None or theme_color_hexes(entry) is None:
                    raise ValueError(
                        f'gradient stop {h.get("colorId")!r} is '
                        + ('not a theme colour' if entry is None else
                           'a theme colour that is not one solid colour in each appearance')
                        + ': the stop is dropped from the gradient. Use a one-colour style or a '
                          'hex; for a gradient that changes shape in dark mode, make the whole '
                          'gradient a layered theme colour (trap 26)')
            out.append({'color': h, 'position': p})
            continue
        out.append({'color': hex_color(h, alpha[0] if alpha else None), 'position': p})
    return [{'type': 'gradient', 'angle': angle, 'stops': out}]


def text_gradient(angle, *stops, theme=None):
    """A `text` colour that is a linear gradient, masked by the glyphs:
    `text(rich('Go Premium'), preset='h1', gradient=text_gradient(90, ('#FF5F6D', 0), ('#FFC371', 1)))`.

    Stops and `angle` as in `gradient()`, and a stop may be a one-colour theme colour. It spans
    the element's whole box, so a short title takes `width='hug'` to show every stop. The stops
    are drawn opaque, so a stop takes no alpha. A `text` element only, and the whole element:
    an accent word in a gradient is its own `text`. An SDK older than 4.4 draws the first stop
    as a solid colour: at 3:1 contrast or more with what it sits on, tell the user in one line
    that apps on an older SDK show the text in it; below 3:1, add the `sdk.version` pair.
    """
    if isinstance(angle, bool) or not isinstance(angle, (int, float)):
        raise TypeError(f'text_gradient(angle={angle!r}): the angle is a number of degrees, as in '
                        f'gradient()')
    for stop in stops:
        if not isinstance(stop, (tuple, list)) or len(stop) < 2:
            raise TypeError(f'text_gradient stop {stop!r}: a stop is a (colour, position) pair, '
                            f'e.g. ("#FF5F6D", 0)')
        if len(stop) > 2:
            raise ValueError(f'text_gradient stop {stop!r}: a text gradient is drawn opaque, so a '
                             f'stop takes no alpha. To fade the whole text, set the element\'s '
                             f'opacity')
    if len(stops) < 2:
        raise ValueError('text_gradient() needs at least two stops; one colour is color_id= on '
                         'the text')
    return gradient(angle, *stops, theme=theme)[0]


def border(paint, width=1):
    """A `border`: `border('line')` is a theme colour, `border(gradient(90, ('#FF5F6D', 0),
    ('#FFC371', 1)), 2)` a linear gradient round the element, corner radius included. For a
    selected look: `on_selected(card, border=border(gradient(...), 2), ...)`. `stack()`, the
    inputs, `number_picker()` and `video()` take the same `border=` value with `border_width=`.

    A border gradient is linear, as in a fill: `angle` and stops work the same, a stop may be a
    one-solid-colour theme colour, and a stop's alpha IS drawn (unlike a text gradient). It is one
    paint, so an input takes it too.
    """
    return {'color': _border_paint(paint, 'border()'), 'width': _border_width(width, 'border()')}


def _border_of(paint, width, where):
    """`border=` and `border_width=` of an element helper, as a `border` value. A whole border
    (`border()`'s dict) is refused here: the width goes in `border_width=`."""
    if isinstance(paint, dict) and 'width' in paint:
        raise TypeError(f'{where}(border=...) takes the colour (a theme colour id or a '
                        f'gradient()), not a whole border; the width goes in border_width=')
    return {'color': _border_paint(paint, f'{where}(border=...)'),
            'width': _border_width(width, f'{where}(border_width=...)')}


def _border_width(width, where):
    if isinstance(width, bool) or not isinstance(width, (int, float)) or width < 0:
        raise TypeError(f'{where}: the border width {width!r} is a number of points')
    return width


def _border_paint(paint, where):
    """A border's `color`: a theme colour id, a `hex_color()` / `color()` value, or a linear
    gradient from `gradient()` (its one-layer list or the layer itself)."""
    if isinstance(paint, str):
        if paint.startswith('#'):
            raise TypeError(f'{where}: {paint!r} is a hex, not a theme colour id; pass '
                            f'hex_color({paint!r})')
        return color(paint)
    if isinstance(paint, dict) and paint.get('type') in ('hex', 'color-style'):
        return paint
    if isinstance(paint, list) and len(paint) == 1:
        paint = paint[0]
    if not (isinstance(paint, dict) and paint.get('type') == 'gradient'):
        raise TypeError(f'{where}: {paint!r} is not a border colour. Pass a THEME COLOUR ID like '
                        f"'line', hex_color('#RRGGBB'), or gradient(angle, (hex, position), ...) "
                        f'for a gradient border')
    angle, stops = paint.get('angle'), paint.get('stops')
    if isinstance(angle, bool) or not isinstance(angle, (int, float)):
        raise TypeError(f'{where}: the gradient angle {angle!r} is not a number of degrees')
    if not isinstance(stops, list) or len(stops) < 2:
        raise ValueError(f'{where}: a border gradient needs at least two stops; one colour is a '
                         f'theme colour id')
    return paint


def _text_paint(value, where):
    """A text gradient from `text_gradient()`, or from `gradient()`'s one-layer list."""
    if isinstance(value, list) and len(value) == 1:
        value = value[0]
    if not (isinstance(value, dict) and value.get('type') == 'gradient'
            and isinstance(value.get('stops'), list) and value['stops']):
        raise TypeError(f'{where}: {value!r} is not a text gradient; pass text_gradient(angle, '
                        f'(hex, position), ...)')
    for st in value['stops']:
        col = st.get('color') if isinstance(st, dict) else None
        hexval = col.get('hex') if isinstance(col, dict) else None
        if isinstance(col, dict) and col.get('type') == 'hex' and (
                col.get('opacity', 100) != 100
                or (isinstance(hexval, str) and len(hexval.lstrip('#')) == 8
                    and hexval.lstrip('#')[6:].upper() != 'FF')):
            raise ValueError(f'{where}: stop {st!r} has an alpha, and a text gradient is drawn '
                             f'opaque. Drop it; to fade the whole text, set the element\'s opacity')
    return value


def pad(top, left, right, bottom):
    return {'top': top, 'left': left, 'right': right, 'bottom': bottom}


def radius(value=None, *, tl=0, tr=0, bl=0, br=0):
    if value is not None:
        return {'tl': value, 'tr': value, 'bl': value, 'br': value}
    return {'tl': tl, 'tr': tr, 'bl': bl, 'br': br}


SPREAD_MODES = ('space-between', 'space-around', 'space-evenly')
ALIGNS = ('start', 'center', 'end')


def layout(direction='vertical', gap=0, align_h='start', align_v='start',
           distribution=None):
    """`distribution` is FOUR modes, not one.

    Default is the `gap` form. Pass `distribution='space-between'` (or
    `space-around` / `space-evenly`) to let the container spread its children over
    the free space instead — which is how a footer reaches the bottom of a screen
    without docking or padding arithmetic.

    A spread mode needs free space to distribute. A vertical scrollable screen has it: on a
    device its content is at least the viewport tall, so a root spread works with
    `scrollable: True` and still scrolls when the content is taller than the phone. An inner
    stack needs a fill or fixed height for its spread to do anything.

    A spread leaves the surplus as empty space at its seam. On a screen with a hero, give the
    surplus to the hero instead: `screen()` explains.
    """
    for name, value in (('align_h', align_h), ('align_v', align_v)):
        if value not in ALIGNS:
            raise ValueError(f'{name} must be one of {ALIGNS}, not {value!r}: the transform '
                             'service ignores any other value')
    if distribution is not None and distribution not in SPREAD_MODES:
        raise ValueError(
            f'distribution must be one of {SPREAD_MODES} or None for the gap form, '
            f'not {distribution!r}')
    dist = {'type': distribution} if distribution else {'gap': gap, 'type': 'gap'}
    return {'alignH': align_h, 'alignV': align_v, 'direction': direction,
            'distribution': dist}


SIZE_KINDS = ('fill', 'hug', 'fixed', 'auto')


def size(kind='fill', value=None):
    """`fill`, `hug`, `fixed` with a value, or `auto`.

    `fill` height collapses inside a hug-height parent (trap 13) — inside a hug row, a stretch
    has to be an explicit number, or the element has to leave the flow: see `absolute()`.

    `auto` is the stretch-between-anchors height, and it is meaningless without them. `stack()`
    enforces the pairing in both directions.
    """
    if kind not in SIZE_KINDS:
        raise ValueError(f'size kind must be one of {SIZE_KINDS}, not {kind!r}')
    return {'type': 'fixed', 'value': value} if kind == 'fixed' else {'type': kind}


def relative(z=None, *, bleed=False):
    """An in-flow element. It takes no `zIndex`: on a `relative` element the render ignores it, and
    an `absolute` sibling paints over it wherever either is listed (flow-schema.md trap 9).

    `bleed=True` sets `ignoreSafeArea`: the screen's first in-flow element then runs to the top
    edge, under the status bar, while the screen keeps `safeArea: true` for everything else.
    It works on that element only; `screen()` refuses it anywhere else."""
    if z is not None:
        raise ValueError('relative() takes no z: a zIndex on a relative element does nothing, and '
                         'an absolute sibling still paints over it. To draw over an absolute '
                         'overlay, put this element inside the overlay, or make the overlay a fill '
                         'layer of the container; a corner control goes absolute() after it')
    return {'type': 'relative', 'ignoreSafeArea': True} if bleed else {'type': 'relative'}


def absolute(*, top=None, left=None, right=None, bottom=None, z=None):
    """An element pulled out of flow, offset against its PARENT (`fixed` pins to the screen).

    Supply an offset for whichever axis the parent does not settle, or the element falls back
    into flow order and lands wherever the flow carries it (trap 9).

    Give it **both** `top` and `bottom` — with `height='auto'` — and it stretches between the
    anchors instead, following its parent's height however the content grows. A negative
    `bottom` overshoots past the parent's edge, which is how a timeline rail reaches into the
    next row. All three parts are load-bearing: drop `bottom` and the element collapses to
    nothing; swap `auto` for `fill` and it stops 2px short.

    The horizontal pair works the same way: `left` AND `right` stretch it between them with
    `width='auto'`, which the element helpers default to for such a position. A `fill` width or
    a `fixed_w` is refused: either keeps its own width from `left`, and can draw past the right edge.

    It paints over every `relative` sibling, wherever either is listed. To sit behind its
    `absolute` siblings, list it FIRST among them and leave `z` unset: later absolute siblings
    paint over earlier ones. Text that must sit on it goes inside it; a corner control goes
    absolute too, listed after (flow-schema.md trap 9). A negative `z` also works, but only until an ancestor has a fill — then
    the element draws behind that fill and disappears.
    """
    p = {'type': 'absolute'}
    for k, v in (('top', top), ('left', left), ('right', right), ('bottom', bottom),
                 ('zIndex', z)):
        if v is not None:
            p[k] = v
    return p


def docked(*, bottom, left=None, right=None, top=None, z=None):
    """A `fixed` element, pinned to the screen rather than the flow.

    Each docked item must be its OWN fixed element with its own action — a fixed container
    holding relative children swallows the taps. And never set both `left` and `right` on one
    of a side-by-side pair, or it stretches full width and they overlap (patterns.md). With both
    set, the element's width is `auto` (see `absolute()`).
    """
    p = {'type': 'fixed', 'bottom': bottom}
    for k, v in (('left', left), ('right', right), ('top', top), ('zIndex', z)):
        if v is not None:
            p[k] = v
    return p


def hidden():
    """Hiding COLLAPSES the space, gap included, rather than reserving it (trap 14). If two state-varying
    siblings must stay the same size, wrap this in a fixed-height parent."""
    return {'type': 'hidden'}


def visible():
    return {'type': 'visible'}


# --- conditions --------------------------------------------------------------------------
# A condition is a JSON expression tree, and the transform service validates it with ONE
# walker (`findInvalidExpressionPath`) shared by `props.visibility.condition` and
# `states[].condition` — which is why the two codes it raises, `invalid_visibility_condition`
# and `invalid_state_condition`, are one construct here. Together they are among the
# transformer's most common refusals, and they come from hand-written trees: a missing helper
# is a missing capability, and the hand-written version is what the service rejects.

# Every expression `type` the transform service's condition walker knows. The published schema
# checks only that a condition is an expression object of a type it knows; this list is what the
# condition walker itself takes.
EXPR_TYPES = ('const', 'switch', '&&', '||', '==', '!=', 'has', 'notHas', 'empty',
              'notEmpty', 'in', 'notIn', '>', '<', 'size', 'var', 'assign', 'concat',
              'productRef', 'elementState')

# ...and the one member the condition walker has NO case for, so it falls through to
# `default: return `${path}.type`` and the flow is refused. `assign` is
# genuinely legal inside a `setVariable` payload — it is illegal only as a CONDITION, which
# is why this set is applied here and never to expressions generally. The schema check refuses it
# too; `config preview` does not object. 0 of 7 tracked fixtures
# use it anywhere.
COND_ILLEGAL_TYPES = ('assign',)

_BINARY = ('==', '!=', '>', '<', 'has', 'notHas', 'in', 'notIn')
_UNARY = ('empty', 'notEmpty', 'size')


def _as_expr(v, what):
    """Bare Python values become `const` nodes; a dict must already be a valid expression.

    Auto-wrapping is deliberate: `eq(ref('plan'), 'gold')` is the natural way to write it, and
    the un-wrapped string is exactly what the walker rejects (`isExpression` wants an object
    with a string `type`). Wrapping here makes that mistake unrepresentable rather than
    merely detectable.
    """
    if isinstance(v, dict):
        _check_expr(v, what)
        return v
    if isinstance(v, (list, tuple)):
        raise TypeError(f'{what}: a list is not an expression — use lit([...]) if you mean a '
                        f'constant list, or in_(...) if you mean membership')
    return lit(v)


def _check_expr(e, what='condition'):
    """Raise unless `e` is a tree the transform service's walker accepts.

    A faithful port of `findInvalidExpressionPath`, including the three places where an
    ABSENT collection is legal (`&&`/`||` predicates, `concat` operands, `switch` cases) —
    inventing a stricter rule here would refuse documents the service accepts.
    """
    bad = _bad_expr_path(e, what)
    if bad and bad.endswith(_EMPTY_SIDE):
        raise ValueError(
            f'{bad[:-len(_EMPTY_SIDE)]} is empty. The service accepts an empty side (it is the '
            f"builder's unfinished condition) but compares it as nothing, so the condition never "
            f'depends on the user. Pass a value: lit(...) or ref(...).')
    if bad:
        raise ValueError(
            f'invalid condition expression at {bad} — the transform service refuses this with '
            f'invalid_visibility_condition / invalid_state_condition (a hard 422). Legal types '
            f'are {", ".join(t for t in EXPR_TYPES if t not in COND_ILLEGAL_TYPES)}; build the '
            f'tree with ref/lit/eq/neq/all_/any_/not_empty rather than by hand.')


_EMPTY_SIDE = ' (empty)'


_MISSING = object()


def _bad_side(v, path):
    """An operand slot: `null` is legal to the service, and refused here as an empty side. A
    missing key is refused by the service itself."""
    if v is _MISSING:
        return path
    return f'{path}{_EMPTY_SIDE}' if v is None else _bad_expr_path(v, path)


def _bad_expr_path(v, path):
    """Return the path of the first invalid node, or None. Port of the service's own walker."""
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
        eid = v.get('elementId')
        return None if isinstance(eid, str) and eid else f'{path}.elementId'
    if t == 'productRef':
        # Normally this module writes these itself, after a condition has been validated --
        # see `_apply_product_refs`. The case is here for a hand-built one, and it is
        # deliberately shallow: `verify-config.py` owns the full target check and runs on the
        # finished document, which is where a malformed target has to be caught anyway.
        target = v.get('target')
        return None if isinstance(target, dict) and target.get('kind') in (
            'product', 'selected') else f'{path}.target'
    if sdk_version.is_comparison(v):
        return None
    if t in _BINARY:
        return (_bad_side(v.get('left', _MISSING), f'{path}.left')
                or _bad_side(v.get('right', _MISSING), f'{path}.right'))
    if t in _UNARY:
        return _bad_side(v.get('left', _MISSING), f'{path}.left')
    if t in ('&&', '||'):
        if 'predicates' not in v:
            return None
        ps = v['predicates']
        if not isinstance(ps, list):
            return f'{path}.predicates'
        for i, p in enumerate(ps):
            r = _bad_expr_path(p, f'{path}.predicates[{i}]')
            if r:
                return r
        return None
    if t == 'concat':
        if 'operands' not in v:
            return None
        ops = v['operands']
        if not isinstance(ops, list):
            return f'{path}.operands'
        for i, o in enumerate(ops):
            r = _bad_expr_path(o, f'{path}.operands[{i}]')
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
            r = (_bad_expr_path(c[0], f'{path}.cases[{i}][0]')
                 or _bad_expr_path(c[1], f'{path}.cases[{i}][1]'))
            if r:
                return r
        if 'default' in v:
            return _bad_expr_path(v['default'], f'{path}.default')
        return None
    return f'{path}.type'


def ref(variable_id):
    """A variable operand: `{"type": "var", "variableId": …}`.

    Deliberately NOT named `var`, because `Var` is the rich-text span and the two are
    different nodes — this module already carries one scar from helpers whose names agreed
    and whose meanings did not.

    The id is the same vocabulary the rest of the document uses: `<inputCustomId>.value`,
    `<groupId>.selectedOptionId`, `<groupId>.selectedProduct`, a `variables[]` id. The publish
    refuses an id naming nothing (`unknown_variable_ref`), so `config()` resolves every condition
    variable against the document it is building.
    """
    if not (isinstance(variable_id, str) and variable_id):
        raise ValueError(f'ref() needs a non-empty variable id, got {variable_id!r}')
    return {'type': 'var', 'variableId': variable_id}


# System variables: read-only device context a condition reads by a reserved `var` id. The
# transform service compiles `system.platform` to the SDK's own platform value (iOS and Android
# SDK 4.0.0+), so the app passes nothing and nothing in the document produces it. Conditions only:
# not text, not a `setVariable` target, and only the listed values.
SYSTEM_VARIABLES = {'system.platform': ('ios', 'android')}


def _sdk_version_threshold(version, name):
    if not sdk_version.is_threshold(version):
        raise ValueError(f'{name}() takes a version string "major.minor" or "major.minor.patch" '
                         f'in digits, such as "4.4" or "4.4.1"; got {version!r}')
    return lit(version)


def sdk_version_at_least(version):
    """`sdk.version >= version`: the installed Adapty SDK is this version or newer (a wrapper SDK
    reports its native one). An SDK that reports no version counts as older than every version,
    so this is false there. Only in a condition: visibility, a state, a conditional text case,
    a conditional action case."""
    return {'type': '>=', 'left': ref(sdk_version.VARIABLE_ID),
            'right': _sdk_version_threshold(version, 'sdk_version_at_least')}


def sdk_version_below(version):
    """`sdk.version < version`: the installed Adapty SDK is older than this version, or reports
    none. The complement of `sdk_version_at_least(version)`."""
    return {'type': '<', 'left': ref(sdk_version.VARIABLE_ID),
            'right': _sdk_version_threshold(version, 'sdk_version_below')}


def platform_is(platform):
    """`system.platform == platform` — true on that platform only. Huawei devices report
    `'android'`. For "everywhere but", use `neq(ref('system.platform'), lit(...))`."""
    if platform not in SYSTEM_VARIABLES['system.platform']:
        raise ValueError(f'platform_is() takes one of {SYSTEM_VARIABLES["system.platform"]}, '
                         f'got {platform!r}: the SDK reports no other value')
    return eq(ref('system.platform'), lit(platform))


def _locale_is(vid, codes, negate, name):
    if isinstance(codes, str):
        why = device_locale.value_issue(vid, codes)
        if why:
            raise ValueError(f'{name}(): {vid} {why}')
        return (neq if negate else eq)(ref(vid), lit(codes))
    if not isinstance(codes, (list, tuple)) or not codes:
        raise ValueError(f'{name}() takes one code or a non-empty list of codes, got {codes!r}')
    for c in codes:
        why = device_locale.value_issue(vid, c)
        if why:
            raise ValueError(f'{name}(): {vid} {why}')
    return {'type': 'notIn' if negate else 'in', 'left': ref(vid), 'right': lit(list(codes))}


def region_is(codes, *, negate=False):
    """The device region is `codes` (one code: `==`) or one of them (a list: `in`);
    `negate=True` gives `!=` / `notIn`. A device with no region matches only the negated form:
    `region_is(['US', 'LR', 'MM'])` shows miles, `region_is([...], negate=True)` kilometres."""
    return _locale_is('system.region', codes, negate, 'region_is')


def language_is(codes, *, negate=False):
    """The device language (its primary code: `es-MX` is `es`) is `codes` or one of them;
    `negate=True` gives `!=` / `notIn`. A device with no language matches only the negated form."""
    return _locale_is('system.language', codes, negate, 'language_is')


def set_preview_values(doc, values):
    """Set what the Flow Builder canvas and `flows config preview` show for device-only values,
    on the user's word: `{"<productUUID>.prod_price": "$9.99", "name.value": "Anna", ...}`
    (keys: flow-schema.md, Preview values). Merges into `previewValues`; `None` removes a key.
    Raises on a map no device can show: two payment modes on one product, a product with only
    some of the three flags, a non-scalar value, or the device region, language or platform."""
    target = doc['config'] if isinstance(doc.get('config'), dict) else doc
    merged = dict(target.get('previewValues') or {})
    for key, value in values.items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = value
    problems = preview_values.issues(merged, all_flags=True)
    if problems:
        raise ValueError('set_preview_values(): ' + '; '.join(problems))
    if merged:
        target['previewValues'] = merged
    else:
        target.pop('previewValues', None)
    return doc


def lit(value):
    """A constant operand: `{"type": "const", "value": …}`."""
    return {'type': 'const', 'value': value}


def eq(left, right, *, loose=None):
    node = {'type': '==', 'left': _as_expr(left, 'eq() left'),
            'right': _as_expr(right, 'eq() right')}
    if loose is not None:
        node['loose'] = loose
    return node


def neq(left, right):
    return {'type': '!=', 'left': _as_expr(left, 'neq() left'),
            'right': _as_expr(right, 'neq() right')}


def gt(left, right):
    return {'type': '>', 'left': _as_expr(left, 'gt() left'),
            'right': _as_expr(right, 'gt() right')}


def lt(left, right):
    return {'type': '<', 'left': _as_expr(left, 'lt() left'),
            'right': _as_expr(right, 'lt() right')}


def has(left, right):
    return {'type': 'has', 'left': _as_expr(left, 'has() left'),
            'right': _as_expr(right, 'has() right')}


def has_not(left, right):
    return {'type': 'notHas', 'left': _as_expr(left, 'has_not() left'),
            'right': _as_expr(right, 'has_not() right')}


def in_(left, right):
    return {'type': 'in', 'left': _as_expr(left, 'in_() left'),
            'right': _as_expr(right, 'in_() right')}


def not_in(left, right):
    return {'type': 'notIn', 'left': _as_expr(left, 'not_in() left'),
            'right': _as_expr(right, 'not_in() right')}


def empty(left):
    return {'type': 'empty', 'left': _as_expr(left, 'empty() operand')}


def not_empty(left):
    """The predicate a real export uses to gate a Continue button on a filled input:
    `not_empty(ref('email.value'))`."""
    return {'type': 'notEmpty', 'left': _as_expr(left, 'not_empty() operand')}


def size_of(left):
    """Named `size_of` because `size()` is the sizing helper — different construct entirely."""
    return {'type': 'size', 'left': _as_expr(left, 'size_of() operand')}


def all_(*predicates):
    """`&&`. The real-export shape for "every field is filled"."""
    return {'type': '&&', 'predicates': [_as_expr(p, f'all_() predicate {i}')
                                         for i, p in enumerate(predicates)]}


def any_(*predicates):
    return {'type': '||', 'predicates': [_as_expr(p, f'any_() predicate {i}')
                                         for i, p in enumerate(predicates)]}


def when(condition):
    """Conditional visibility: show the element only while `condition` holds.

    The third form of `props.visibility`, alongside `visible()` and `hidden()` — and the one
    with a publish gate behind it. Hiding COLLAPSES the space rather than reserving it
    (trap 14), exactly as `hidden()` does.

    A single predicate is wrapped in an `&&` group, the shape the builder writes and edits.
    """
    _check_expr(condition, 'when() condition')
    return {'type': 'conditional', 'condition': _group(condition)}


def _group(condition):
    """The builder's own condition shape: a top-level `&&`/`||` group. A bare comparison is
    accepted by the service, but every condition in a real export is a group."""
    if condition.get('type') in ('&&', '||'):
        return condition
    return {'type': '&&', 'predicates': [condition]}


def _condition_var_ids(o, out):
    """Every `variableId` reachable inside a condition tree."""
    if isinstance(o, dict):
        if o.get('type') == 'var' and isinstance(o.get('variableId'), str):
            out.add(o['variableId'])
        for v in o.values():
            _condition_var_ids(v, out)
    elif isinstance(o, list):
        for v in o:
            _condition_var_ids(v, out)
    return out


# --- rich text ---------------------------------------------------------------------------
# Three build scripts once had three `runs()` helpers agreeing on the name and disagreeing on
# what a tuple meant: one read ('var', id) as a VARIABLE node, one read (text, colorId) as a
# coloured span, one crashed. Copying a call between them silently produced the wrong node and
# still published. So the span kinds are named types here, and a bare tuple is rejected.

class Var:
    """A variable span: renders the variable's value; the publish refuses an undeclared id.

    Takes a variable id, or the entry `app_value()` returned — so an app-set value is bound by the
    object you declared rather than by an id you retyped. `strikethrough=True` (or `bold`,
    `italic`, `underline`) marks the variable itself: `Var(vid, strikethrough=True)` is a struck
    price. A mark on the `Span` beside it does not reach the variable. `size` is the run's own
    font size in pt, as on `Span`.
    """

    __slots__ = ('variable_id', 'marks', 'size')

    def __init__(self, variable_id, *, bold=False, italic=False, underline=False,
                 strikethrough=False, size=None):
        self.size = _run_size_value(size, 'Var')
        if isinstance(variable_id, dict):
            variable_id = variable_id.get('id')
        if not (isinstance(variable_id, str) and variable_id):
            raise ValueError(f'Var() needs a variable id or an app_value() entry, got '
                             f'{variable_id!r}')
        self.variable_id = variable_id
        self.marks = {k: True for k, v in (('bold', bold), ('italic', italic),
                                           ('underline', underline),
                                           ('strikethrough', strikethrough)) if v}


def _run_size_value(size, who):
    """A run's own font size: None (the element's size) or a number above 0. Publishing refuses
    anything else on `attrs.size`."""
    if size is None:
        return None
    if isinstance(size, bool) or not isinstance(size, (int, float)) or not size > 0:
        raise ValueError(f'{who}(size={size!r}): a run\'s size is a font size in pt above 0, or '
                         'None for the element\'s own size; publishing refuses anything else.')
    return size


class Span:
    """A styled text span. `color` is a theme colour id; `size` is the run's own font size in pt
    (None: the element's `font.size`). The size lives in this locale's value only, so a
    translation can draw smaller than the default without touching the element."""

    __slots__ = ('text', 'bold', 'italic', 'underline', 'strikethrough', 'color', 'size')

    def __init__(self, text, *, bold=False, italic=False, underline=False,
                 strikethrough=False, color=None, size=None):
        self.text, self.bold, self.italic = text, bold, italic
        self.underline, self.strikethrough, self.color = underline, strikethrough, color
        self.size = _run_size_value(size, 'Span')


def _span(part):
    if isinstance(part, str):
        part = Span(part)
    if isinstance(part, Var):
        attrs = {'variableId': part.variable_id, **part.marks}
        if part.size is not None:
            attrs['size'] = part.size
        return {'type': 'variable', 'attrs': attrs}
    if isinstance(part, Span):
        attrs = {'bold': part.bold, 'italic': part.italic,
                 'underline': part.underline, 'strikethrough': part.strikethrough}
        if part.color is not None:
            attrs['color'] = color(part.color)
        if part.size is not None:
            attrs['size'] = part.size
        return {'text': part.text, 'type': 'text', 'attrs': attrs}
    raise TypeError(
        f'rich() takes str, Span or Var, not {type(part).__name__}. A bare tuple is rejected '
        'on purpose — say Span(text, color=...) or Var(id) so the span kind is explicit.')


def rich(*parts, locale='en'):
    """Localizable rich text: `rich("Save ", Span("40%", bold=True), " on ", Var(vid))`.

    Localizable props are keyed by locale ID and hold an array of blocks. This is the inline
    authoring form; `config()` moves it into the catalog. Note `_localizable` does NOT imply
    this shape everywhere — a placeholder takes a plain string (trap 1b).
    """
    return {'values': {locale: paragraphs(*parts)}, '_localizable': True}


def paragraphs(*parts):
    """One locale's rich-text value: the block list `rich()` puts under its locale. Use it to
    write a translation into a catalog entry or an inline value,
    `content[lid]['values']['de'] = paragraphs('Jährlich ', Span('-40 %', bold=True))`."""
    return [{'type': 'paragraph', 'content': [_span(p) for p in parts]}]


def run_size(value, size):
    """A copy of one locale's rich-text value with every text, variable and token run at `size`
    pt; `size=None` removes the runs' own size. A plain-string value becomes one paragraph.

    This is how one language draws smaller without touching the others: put the SAME size on
    every row of a list in that locale, so the rows stay alike where `autoShrink` would shrink
    only the long ones.
        vals = doc['localization']['content'][lid]['values']
        vals['de'] = run_size(vals['de'], 13)
    """
    size = _run_size_value(size, 'run_size')
    if isinstance(value, str):
        value = [{'type': 'paragraph', 'content': [{'type': 'text', 'text': value}]}]
    if not isinstance(value, list):
        raise TypeError(f'run_size() takes one locale\'s value (a list of blocks or a string), '
                        f'not {type(value).__name__}: pass values[<localeId>], not the entry.')
    out = copy.deepcopy(value)

    def walk(o):
        if isinstance(o, dict):
            if o.get('type') in ('text', 'variable', 'token') and (
                    'text' in o or isinstance(o.get('attrs'), dict)):
                attrs = o.setdefault('attrs', {})
                if size is None:
                    attrs.pop('size', None)
                    if not attrs:
                        del o['attrs']
                else:
                    attrs['size'] = size
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(out)
    return out


def localized(value, locale='en'):
    """A localizable prop whose value is a plain scalar rather than rich text (trap 1b)."""
    return {'values': {locale: value}, '_localizable': True}


def switch_rich(cases, default, *, locale='en'):
    """Conditional rich text: ONE element whose copy depends on what the user chose.

    This is the mechanism behind an onboarding's personalization payoff -- echoing the user's
    own answer back at them. Without it the only way to "personalize" is a stack of elements
    with `visibility` conditions, which duplicates the layout per branch and drifts.

    Authoring form: the `switch` nests INSIDE each locale. `config()` turns it into the stored
    form -- ONE switch on the property, each branch `{"type": "const", "value": {"_lid": ...}}`
    with its own catalog entry -- so **parity is per branch**: a field with a `ru` value can
    still be English in the branch the other choice shows.

        switch_rich([(eq(ref('goal.selectedOptionId'), 'sleep'),
                      ['Your plan for ', Span('falling asleep faster', bold=True)])],
                    default=['Your personalized plan'])

    `cases` is a sequence of `(condition, parts)`; `parts` is what `rich()` takes. The condition
    is checked against the transform service's own walker here, because a bad one is a hard 422
    (`invalid_conditional_text_predicate`), not a render defect.
    """
    def _blocks(parts, what):
        if isinstance(parts, (str, Span, Var)):
            parts = [parts]
        if isinstance(parts, dict):
            raise TypeError(
                f'{what}: pass the parts, not a built localizable — switch_rich() wraps them '
                'itself, so `rich(...)` here would nest a values map inside a switch branch.')
        return [{'type': 'paragraph', 'content': [_span(p) for p in parts]}]

    cases = list(cases)
    if not cases:
        raise ValueError(
            'switch_rich() with no cases renders the default and nothing else — use rich() '
            'if the copy does not depend on anything.')
    out = []
    for i, case in enumerate(cases):
        if not (isinstance(case, (list, tuple)) and len(case) == 2):
            raise TypeError(f'switch_rich() case {i} must be (condition, parts), got {case!r}')
        cond, parts = case
        _check_expr(cond, f'switch_rich() case {i} condition')
        out.append([cond, {'type': 'const', 'value': _blocks(parts, f'case {i} parts')}])
    return {'values': {locale: {
        'type': 'switch', 'cases': out,
        'default': {'type': 'const', 'value': _blocks(default, 'default parts')}}},
        '_localizable': True}


# --- values only the app knows (app-set variables) -------------------------------------------
#
# A value only the app knows is a `variables[]` entry whose `name` is the contract with the app's
# code -- case-sensitive, character for character -- and whose `value` is the Initial value every
# user sees until the app supplies one; the builder preview draws it too.
#
# It carries `appSet: true` (the builder's "Set by the app"), on a String, Number or Boolean. The
# app sends the value while the flow is open, with `set_variables` (SDK 4.4+), or as a start value
# when it opens the flow (SDK 4.8+, there from the first frame), and the flow treats it as any
# variable: text, visibility, conditions and Set Variable read it, and an On app value interaction
# (`on_app_value()`) runs when it arrives; a start value fires one only on the screen the flow
# opens on. An app-set String is also a custom tag in
# text: the SDK tag resolver can fill it by name on any SDK, and its answer comes first.
#
# `external: true` is the legacy field of a custom tag. A String that carries it is app-set too,
# exactly like `appSet: true`; keep it as read in a fetched config and never write it.

#: The marker of an app-set variable and the On app value trigger.
APP_SET_KEY = 'appSet'
APP_VALUE_TRIGGER = 'app-value'

#: Names the SDK resolves itself (product tags, element-scoped tags) plus the legacy builder's
#: labels for them. Compared case-insensitively; `TIMER_` is reserved as a prefix.
RESERVED_TAG_NAMES = frozenset({
    'TITLE', 'DESCRIPTION', 'PRICE', 'PRICE_AMOUNT', 'PRICE_AMOUNT_INTEGER',
    'PRICE_AMOUNT_FRACTION', 'CURRENCY_CODE', 'CURRENCY_SYMBOL', 'PRICE_PER_DAY',
    'PRICE_PER_WEEK', 'PRICE_PER_MONTH', 'PRICE_PER_YEAR', 'SUBSCRIPTION_PERIOD', 'OFFER_PRICE',
    'OFFER_PERIOD', 'OFFER_NUMBER_OF_PERIOD', 'OFFER_PRICE_PER_DAY', 'OFFER_PRICE_PER_WEEK',
    'OFFER_PRICE_PER_MONTH', 'OFFER_PRICE_PER_YEAR', 'PERCENT', 'TIMER', 'VALUE', 'PROD_TITLE',
    'PROD_PRICE', 'PROD_PRICE_PER_DAY', 'PROD_PRICE_PER_WEEK', 'PROD_PRICE_PER_MONTH',
    'PROD_PRICE_PER_YEAR', 'OFFER_BILLING_PERIOD', 'OFFER_FULL_DURATION',
})
RESERVED_TAG_PREFIX = 'TIMER_'
_TAG_NAME = re.compile(r'[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*')
_VARIABLE_NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_.]*')
_TAG_VALUE_TYPES = {'string': (str,)}
_APP_SET_VALUE_TYPES = {'string': (str,), 'number': (int, float), 'boolean': (bool,)}


def tag_name_issue(name):
    """Why `name` cannot be a custom tag — `'empty'`, `'invalid'`, `'reserved'` — or None."""
    if not name:
        return 'empty'
    if not (isinstance(name, str) and _TAG_NAME.fullmatch(name)):
        return 'invalid'
    upper = name.upper()
    if upper in RESERVED_TAG_NAMES or upper.startswith(RESERVED_TAG_PREFIX):
        return 'reserved'
    return None


def app_value(name, *, fallback, value_type='string', variable_id=None, description=None):
    """A value only the app knows: the user's name, a coin balance, a registration status.

        status = fk.app_value('registration_status', fallback='pending')
        fk.text(fk.rich('Status: ', fk.Var(status)))
        fk.config(screens=[...], variables=[status])

    It is app-set (`appSet: true`, never the legacy `external`): a String, Number or Boolean that
    the app can send while the flow is open or pass as a start value when it opens the flow
    (SDK 4.8+), which text, conditions, Set Variable and
    `on_app_value()` may read.

    `fallback` has no default on purpose: it is the Initial value, what every user sees until the
    app supplies the value, so in text it must read as finished copy inside the sentence around it
    ("Hi, there!" rather than "Hi, !"). Its type must match `value_type`.

    `name` is what the app's code passes, character for character. For a Number or Boolean it
    follows the Builder's variable name rule. A String is also a custom tag in text, so it
    follows the tag name rule and cannot use an SDK-reserved name such as `PRICE`.
    """
    if value_type not in _APP_SET_VALUE_TYPES:
        raise ValueError(f'app_value() value_type must be one of {sorted(_APP_SET_VALUE_TYPES)}, '
                         f'got {value_type!r}')
    if value_type == 'string':
        issue = tag_name_issue(name)
        if issue:
            raise ValueError(
                f'app_value() name {name!r} is {issue}: use letters, digits, `_`, `-` and dots '
                f'between parts, and not a name the SDK resolves itself '
                f'({", ".join(sorted(RESERVED_TAG_NAMES)[:4])}, ..., {RESERVED_TAG_PREFIX}*).')
    elif not (isinstance(name, str) and _VARIABLE_NAME.fullmatch(name) and not name.endswith('.')):
        raise ValueError(f'app_value() name {name!r} must start with a letter or underscore, '
                         f'use letters, digits, underscores or dots, and not end with a dot')
    ok = _APP_SET_VALUE_TYPES[value_type]
    if not isinstance(fallback, ok) or (value_type == 'number' and isinstance(fallback, bool)):
        raise TypeError(f'app_value() fallback {fallback!r} is not a {value_type}; it is shown '
                        f'in place of the app value, so it must be the same type')
    vid = variable_id or 'var_' + re.sub(r'[^A-Za-z0-9_]', '_', name)
    if not _IDENT.fullmatch(vid):
        raise ValueError(f'app_value() variable_id {vid!r} must be [A-Za-z0-9_] — it is emitted '
                         f'as an identifier in the generated script.')
    entry = {'id': vid, 'name': name, 'valueType': value_type, 'value': fallback,
             APP_SET_KEY: True}
    if description:
        entry['description'] = description
    return entry


def is_app_set(variable):
    """True for an app-set variable: a String, Number or Boolean with `appSet: true`, or a String
    with the legacy custom tag field `external: true`."""
    if not isinstance(variable, dict):
        return False
    if variable.get(APP_SET_KEY) is True:
        return variable.get('valueType') in _APP_SET_VALUE_TYPES
    return variable.get('external') is True and variable.get('valueType') == 'string'


def _holds_leaving_action(o):
    if isinstance(o, dict):
        return (o.get('type') in LEAVING_ACTIONS
                or any(_holds_leaving_action(v) for v in o.values()))
    if isinstance(o, list):
        return any(_holds_leaving_action(v) for v in o)
    return False


def _app_value_only_way_on(screen, components):
    """True when a screen's On app value routes lead on and nothing else on it does; elements of
    a reusable component its hierarchy uses count. Kept identical to verify-config.py's."""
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


def on_app_value(variable, *actions):
    """An On app value route: pass a list of them to `screen(..., on_app_value=[...])`.

        fk.on_app_value(status, fk.conditional_action([
            (fk.eq(fk.ref(status['id']), 'created'), [fk.navigate('scr_done')]),
            (fk.eq(fk.ref(status['id']), 'failed'), [fk.navigate('scr_error')])]))

    It runs each time the app sends `variable` while the screen shows, also with an equal value;
    branch on the value with a `conditional_action()`. The first matching route runs. A route
    with only conditional actions and no matching case or fallback lets later routes run.
    A value that arrives during a transition is checked once when the next screen shows. A Set
    Variable in the flow does not fire it. Screens only: the publish refuses a route in a reusable
    component. An SDK below 4.4 never sends, so enter the waiting screen from a
    `conditional_action()` with a `sdk_version_at_least('4.4')` case and a
    `sdk_version_below('4.4')` case that skips the path without claiming its result, never to a
    screen the answer leads to (flow-schema.md, trap 25).
    """
    vid = variable.get('id') if isinstance(variable, dict) else variable
    if not (isinstance(vid, str) and vid):
        raise ValueError(f'on_app_value() needs an app_value() entry or its id, got {variable!r}')
    if isinstance(variable, dict) and not is_app_set(variable):
        raise ValueError(f'on_app_value(): variable {variable.get("name")!r} is not app-set. '
                         f'Build it with app_value(); the publish refuses a route on any other '
                         f'variable')
    if not actions:
        raise ValueError('on_app_value() needs at least one action')
    route_actions = []
    for action in actions:
        if isinstance(action, dict) and action.get('type') == 'conditional':
            payload = action.get('payload')
            # The default branch emitted by conditional_action() must not make a route match.
            if isinstance(payload, dict) and payload.get('default') == lit([{'id': '', 'type': 'nothing'}]):
                action = {**action, 'payload': {k: v for k, v in payload.items() if k != 'default'}}
        route_actions.append(action)
    return {'trigger': APP_VALUE_TRIGGER, 'variableId': vid, 'actions': route_actions}


# The same whitespace as JavaScript String.trim() in the publish rule.
_JS_TRIM_WHITESPACE = ('\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005'
                       '\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff')


def argument_key_issue(key):
    """Why `key` cannot be a custom action argument key, or None. Keys are never trimmed."""
    if not isinstance(key, str):
        return 'not a string'
    if not key:
        return 'empty'
    if key != key.strip(_JS_TRIM_WHITESPACE):
        return 'padded with spaces'
    return None


def formula(name, expression, *, variable_id=None, date_format=None, description=None):
    """A value the flow calculates: a BMI, a total, a price per day, a date 7 days from now.

        h = fk.fx('height.value')                 # the answer of the input `height`, in metres
        bmi = fk.formula('bmi', f'round({fk.fx("weight.value")} / ({h} * {h}), 1)')
        fk.text(fk.rich('Your BMI: ', fk.Var(bmi)))
        fk.config(screens=[...], variables=[bmi])

    There is no power operator: square by multiplying. `expression` is the stored form: `{{<variable id>}}` for a variable (`fx()` writes it from
    the entry), `{{<input customId>.value}}` for an answer, `{{<group id>.selectedProduct.
    prod_price}}` (or `.offer_price`, `.prod_price_per_month` ...) for the selected plan's price,
    `{{<product id>.prod_price}}` (or a per-period field) for any catalog product's price:
    `config()` gives that product a Products row on each screen that reads the formula, as the
    Flow Builder does. Decimals take a dot. The
    result is a Number, or a Date when the top level is a date function (`today()`,
    `addDays()` ...); `date_format` is how a text shows that Date. `config()` checks the
    expression against the rest of the document, the way the publish does (flow-schema.md
    trap 27). There is no `value`: nothing can set a formula, Set Variable included.
    """
    if not (isinstance(name, str) and name):
        raise ValueError('formula() needs a name')
    if not (isinstance(expression, str) and expression.strip()):
        raise ValueError(f'formula() {name!r} needs an expression')
    vid = variable_id or 'var_' + re.sub(r'[^A-Za-z0-9_]', '_', name)
    if not _IDENT.fullmatch(vid):
        raise ValueError(f'formula() variable_id {vid!r} must be [A-Za-z0-9_] — it is emitted '
                         f'as an identifier in the generated script.')
    if date_format is not None and date_format not in formulas.DATE_FORMATS:
        raise ValueError(f'formula() date_format must be one of {formulas.DATE_FORMATS}, got '
                         f'{date_format!r}')
    entry = {'id': vid, 'name': name, 'valueType': 'formula', 'expression': expression}
    if date_format:
        entry['dateFormat'] = date_format
    if description:
        entry['description'] = description
    return entry


def number_variable(name, value=None, *, variable_id=None):
    """A flow-owned Number variable. With no `value` a formula reads it as 0."""
    if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
        raise TypeError(f'number_variable() {name!r} value must be a number, got {value!r}')
    vid = variable_id or 'var_' + re.sub(r'[^A-Za-z0-9_]', '_', name)
    entry = {'id': vid, 'name': name, 'valueType': 'number'}
    if value is not None:
        entry['value'] = value
    return entry


def date_variable(name, value=None, *, variable_id=None, date_format=None):
    """A flow-owned Date variable: a calendar day, `YYYY-MM-DD`, no time and no zone."""
    if value is not None and not (isinstance(value, str)
                                  and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value)):
        raise ValueError(f'date_variable() {name!r} value must be "YYYY-MM-DD", got {value!r}')
    if date_format is not None and date_format not in formulas.DATE_FORMATS:
        raise ValueError(f'date_variable() date_format must be one of {formulas.DATE_FORMATS}, '
                         f'got {date_format!r}')
    vid = variable_id or 'var_' + re.sub(r'[^A-Za-z0-9_]', '_', name)
    entry = {'id': vid, 'name': name, 'valueType': 'date'}
    if value is not None:
        entry['value'] = value
    if date_format:
        entry['dateFormat'] = date_format
    return entry


def fx(source):
    """A reference inside a formula: a variable entry or id becomes `{{<id>}}`; a path such as
    `"age.value"` or `"plans.selectedProduct.prod_price"` is wrapped as it is."""
    if isinstance(source, dict):
        source = source.get('id')
    if not (isinstance(source, str) and source):
        raise ValueError(f'fx() needs a variable entry, an id or a path, got {source!r}')
    return '{{' + source + '}}'


def _external_ids(variables):
    return {v['id']: v.get('name') for v in variables
            if isinstance(v, dict) and v.get('external') is True and v.get('id')}


# --- nodes -------------------------------------------------------------------------------

def _node(kind, props, *, children=None, caption=None, states=None,
          props_by_state=None, actions=None, node_id=None, **unknown):
    if 'interactions' in unknown:
        raise TypeError(f'{kind}(interactions=...) is not a parameter: pass the tap\'s actions as '
                        f'actions=[...], e.g. stack([...], actions=[purchase("plans")]). The '
                        f'helper writes the `interactions` block itself.')
    if unknown:
        raise TypeError(f'{kind}() got unexpected keyword argument(s) {sorted(unknown)}')
    node = {'id': node_id or eid('S' if kind == 'stack' else kind[:1].upper()),
            'type': kind, 'props': props, 'states': states or []}
    if caption:
        node['caption'] = caption
    if props_by_state:
        node['propsByState'] = props_by_state
    leaving = _leaves_before_result(actions or [])
    if leaving:
        raise ValueError(f'{kind}(actions=...): {leaving} follows a purchase, a restore or a '
                         f'permission request in the same list, so it runs on the tap, before '
                         f'the answer (navigation_before_store_result, traps 16 and 28). Pass '
                         f'it as an outcome instead: purchase("plans", '
                         f'on_success=navigate("scr_thanks")) or '
                         f'request_permission(on_response=navigate_next()).')
    if actions:
        node['interactions'] = [{'id': 'int' + node['id'][2:], 'trigger': 'tap',
                                 'actions': actions}]
    if children:                       # a leaf carries no `_children`, so it goes into a map as is
        node['_children'] = list(children)
    _check_stretched_margin(kind, props)
    return node


def _check_stretched_margin(kind, props):
    """A side margin on an element stretched between `left` and `right`. The width the anchors
    give it lands on the margin's own box, and iOS draws a margin outside that box, so a phone
    shifts the element sideways by the margin instead of narrowing it; the preview narrows it.
    The inset is the anchors' own."""
    pos, margin = props.get('position') or {}, props.get('margin')
    if not (pos.get('type') in ('absolute', 'fixed')
            and pos.get('left') is not None and pos.get('right') is not None):
        return
    sides = margin if isinstance(margin, dict) else {'left': margin, 'right': margin}
    if any(sides.get(k) for k in ('left', 'right')):
        left, right = (pos['left'] + (sides.get('left') or 0), pos['right'] + (sides.get('right') or 0))
        raise ValueError(
            f"{kind}(margin=...) on an element anchored left AND right: a phone shifts it sideways "
            f"by the margin instead of narrowing it, while the preview narrows it. Inset it with "
            f"the anchors and drop the side margin: left={left}, right={right}")


def _check_stretch(props):
    """`height: auto` and a top+bottom anchor pair are one construct, so neither half is
    representable alone. On a rendered timeline row, anchors without `auto` (a `fill` height)
    stop 2px short of the next chip, and `auto` without the `bottom` anchor collapses the rail
    to nothing and leaves 108px of white.
    """
    pos, h = props['position'], props['height']
    anchored = (pos.get('type') == 'absolute'
                and pos.get('top') is not None and pos.get('bottom') is not None)
    if anchored and h.get('type') != 'auto':
        raise ValueError(
            f"an absolute element anchored top AND bottom needs height='auto' to stretch "
            f"between them, not {h.get('type')!r} — a fill height stops 2px short")
    if h.get('type') == 'auto' and not anchored:
        raise ValueError(
            "height='auto' only means anything on an absolute element carrying BOTH a top and "
            "a bottom offset; on its own it collapses to nothing. Use absolute(top=…, bottom=…)")


def _width(width, fixed_w, position, default='fill'):
    """The width of an element that may be positioned: the horizontal half of `_check_stretch`.

    An `absolute` or `fixed` element carrying BOTH `left` and `right` is stretched between
    those anchors, and only `width: auto` lets the anchors decide. Rendered side by side: a
    `fill` element takes the parent's WHOLE width and is then shifted by `left`, so it draws
    past the parent's right edge by that offset, while `auto` sits exactly between the anchors
    -- and the builder's own docked CTAs carry `auto`. A `fixed_w` keeps its size from `left`
    and ignores `right`. So the width defaults to `auto` on such an element, and `fill` and
    `fixed_w` are refused. Elsewhere the default is the helper's own.
    """
    pos = position or {}
    anchored = (pos.get('type') in ('absolute', 'fixed')
                and pos.get('left') is not None and pos.get('right') is not None)
    if fixed_w is not None:
        if anchored:
            raise ValueError(
                "an absolute or fixed element anchored left AND right needs width='auto' to "
                "stretch between them, not fixed_w -- a fixed width keeps its size from `left` and "
                "the right anchor pins nothing, so a wide one draws past the right edge. Drop "
                "fixed_w, or keep it and drop `right`")
        return size('fixed', fixed_w)
    if width is None:
        width = 'auto' if anchored else default
    if anchored and width == 'fill':
        raise ValueError(
            "an absolute or fixed element anchored left AND right needs width='auto' to "
            "stretch between them, not 'fill' -- a fill width takes the parent's whole width, "
            "shifted by `left`, and draws past the right edge. Leave width unset (it defaults to "
            "auto here) or pass width='auto'")
    return size(width)


def _check_visibility(value, where):
    """`props.visibility` is one of the three shapes `hidden()`, `visible()` and `when()`
    build. A bare condition or a string is refused by the schema."""
    if value is None:
        return None
    if not (isinstance(value, dict) and value.get('type') in ('visible', 'hidden', 'conditional')):
        raise TypeError(f'{where}(visibility=...) takes hidden(), visible() or when(condition), '
                        f'not {value!r}. A condition goes inside when().')
    return value


#: The window width at which an adaptive container turns: the builder's breakpoint, which the
#: published schema's `$defs.LayoutAdaptive` description also names.
ADAPTIVE_WIDE_WIDTH = 600


def adaptive_rule(direction):
    """The `layout.adaptive` the builder's "Adaptive direction" checkbox writes on a stack whose
    `layout.direction` is `direction`: the other direction on a window `ADAPTIVE_WIDE_WIDTH` pt
    wide and up. Never a `max` bound (bounds are inclusive) and no `gap` (the turned stack keeps
    its own)."""
    if direction not in ('vertical', 'horizontal'):
        raise ValueError(f'an adaptive container turns a vertical or horizontal stack, not '
                         f'{direction!r}: a free container cannot turn')
    return {'condition': [{'metric': 'available_width', 'min': ADAPTIVE_WIDE_WIDTH}],
            'direction': 'horizontal' if direction == 'vertical' else 'vertical'}


def adaptive_issues(element_id, element):
    """Why this element's `layout.adaptive` does not turn the way it reads, as sentences.
    Shared by `stack()` and `config()`: `layout.adaptive` is read from the base props only (a
    state's copy is ignored on publish), on a vertical or horizontal stack with the gap
    distribution."""
    out = []
    for state, over in ((element.get('propsByState') or {}).items()):
        lay = (over or {}).get('layout') if isinstance(over, dict) else None
        if isinstance(lay, dict) and 'adaptive' in lay:
            out.append(f'{element_id}: `propsByState.{state}.layout` carries `adaptive`, which '
                       f'the publish ignores (adaptive_in_state_ignored): every state turns with '
                       f'the base rule. Drop it from the state')
    lay = (element.get('props') or {}).get('layout')
    ad = lay.get('adaptive') if isinstance(lay, dict) else None
    if ad is None:
        return out
    if lay.get('direction') not in ('vertical', 'horizontal'):
        out.append(f'{element_id}: `layout.adaptive` on a {lay.get("direction")!r} container; '
                   f'only a vertical or horizontal stack turns')
    elif not isinstance(ad, dict) or ad.get('direction') == lay.get('direction'):
        out.append(f'{element_id}: `layout.adaptive.direction` must be the other direction '
                   f'than `layout.direction` ({lay.get("direction")!r})')
    if (lay.get('distribution') or {}).get('type') != 'gap':
        out.append(f'{element_id}: `layout.adaptive` needs the gap distribution; the publish '
                   f'turns only a gap stack (unsupported_layout_setting), and the builder switches to it when the box is ticked; '
                   f'trap 29 gives the gap that keeps a fixed-size stack where it was')
    return out


def _uncapped_fill_width(node):
    w = ((node or {}).get('props') or {}).get('width') if isinstance(node, dict) else None
    return isinstance(w, dict) and w.get('type') == 'fill' and w.get('max') is None


def _capped_fill_width(node):
    w = ((node or {}).get('props') or {}).get('width') if isinstance(node, dict) else None
    return (isinstance(w, dict) and w.get('type') == 'fill'
            and isinstance(w.get('max'), (int, float)) and not isinstance(w.get('max'), bool))


def capped_width_issues(node_map, hierarchy, root_layout):
    """Why a capped column (`stack(max_w=)`, a `fill` width with a `max`) is not a centred column
    of that width on a wide screen, as sentences. Shared by `stack()` and `screen()`.

    The publish writes it as the size `{min: 0, max: N}`. iOS gives the box the width it is
    offered, up to N, whatever its children; Android sizes it to its content within that range,
    so it reaches N only through a child that fills the width. And the parent places it: only a
    parent with `alignH: center` puts it in the middle."""
    out = []

    def walk(node, parent_layout, parent_id):
        nid = node.get('id')
        el = node_map.get(nid) or {}
        if _capped_fill_width(el):
            cap = el['props']['width']['max']
            kids = [node_map.get(k.get('id')) for k in node.get('children') or []]
            box = isinstance((el.get('props') or {}).get('layout'), dict)
            if box and not any(_uncapped_fill_width(k) for k in kids):
                out.append(f'{nid}: a capped width (max {cap}) with no child that fills the width. '
                           f'Android sizes it to its content, so it reaches {cap} only through a '
                           f'fill-width child; iOS and the preview draw it {cap} wide anyway. Give '
                           f'one child width fill (a label: width fill, align center)')
            align = (parent_layout or {}).get('alignH', 'start')
            if align != 'center':
                where, fix = (('the screen', "screen(..., align_h='center')")
                              if parent_id == 'root' else
                              (parent_id, f"align_h='center' on {parent_id}"))
                out.append(f'{nid}: a capped width (max {cap}) inside {where}, whose alignH is '
                           f'{align!r}: on a screen wider than {cap} it sits at that side, not in '
                           f'the middle. Pass {fix}')
        lay = (el.get('props') or {}).get('layout')
        for k in node.get('children') or []:
            walk(k, lay if isinstance(lay, dict) else {}, nid)

    for k in hierarchy.get('children') or []:
        walk(k, root_layout or {}, 'root')
    return out


def stack(children=(), *, width=None, height='hug', fixed_w=None, fixed_h=None,
          direction='vertical', gap=0, align_h='start', align_v='start',
          distribution=None, fill_=None, padding=None, margin=None, corner=None,
          border=None, border_width=1, effects=None, position=None,
          visibility=None, adaptive=False, max_w=None, **kw):
    """A container. `width` defaults to `fill`, or to `auto` when `position` anchors it left and
    right (see `absolute()`).

    `max_w=N` caps the fill width at N: `width: {type: fill, max: N}`, a column that is the
    full width on a phone and N wide on a wider screen (patterns.md, "A readable column on a
    tablet"). It needs a child that fills the width, and its parent, or the screen, needs
    `align_h='center'`; `screen()` checks the parent.

    `adaptive=True` is the builder's "Adaptive direction": `direction` is the phone layout, and
    on a window 600 pt wide and up (an iPad, an opened foldable, a turned phone) the stack turns
    into the other direction (`adaptive_rule()`). Only on the block whose children should stand
    side by side on a wide window, with two or more children and the gap distribution. The SDK
    it needs is in the schema's `$defs.LayoutAdaptive` description."""
    if max_w is not None:
        if isinstance(max_w, bool) or not isinstance(max_w, (int, float)) or max_w <= 0:
            raise ValueError(f'stack(max_w={max_w!r}): the cap is a width in points, over 0')
        if fixed_w is not None or width not in (None, 'fill'):
            raise ValueError(f'stack(max_w={max_w}) caps a fill width; it takes no fixed_w and no '
                             f'width other than fill')
        if (position or {}).get('type') in ('absolute', 'fixed'):
            raise ValueError(f'stack(max_w={max_w}) on an absolute or fixed element: the cap is '
                             f'for an in-flow column its parent centres')
    props = {
        'width': ({'type': 'fill', 'max': max_w} if max_w is not None
                  else _width(width, fixed_w, position)),
        'height': size('fixed', fixed_h) if fixed_h is not None else size(height),
        'layout': layout(direction, gap, align_h, align_v, distribution),
        'position': position or relative(),
    }
    if adaptive:
        if len(children) < 2:
            raise ValueError(f'stack(adaptive=True) with {len(children)} child(ren): a container '
                             f'turns its children, so it needs two or more (the publish warns '
                             f'about one with fewer)')
        if distribution is not None:
            raise ValueError(f'stack(adaptive=True, distribution={distribution!r}): the publish '
                             f'turns only a gap stack (unsupported_layout_setting). Leave '
                             f'distribution unset and pass gap=; '
                             f'trap 29 gives the gap that keeps a fixed-size stack where it was')
        props['layout']['adaptive'] = adaptive_rule(direction)
    _check_stretch(props)
    if fill_ is not None:     props['fill'] = _check_fill(fill_, 'stack')
    if padding is not None:   props['padding'] = padding
    if margin is not None:    props['margin'] = margin
    if corner is not None:    props['borderRadius'] = corner
    # No `style`: v9/v10 exports carry `style: "solid"`, the v12 schema has no such key, and the
    # builder drops it on save — 85 of 85 borders in builder-saved v12 configs omit it.
    if border is not None:    props['border'] = _border_of(border, border_width, 'stack')
    if effects is not None:   props['effects'] = effects
    if visibility is not None: props['visibility'] = _check_visibility(visibility, 'stack')
    node = _node('stack', props, children=list(children), **kw)
    if max_w is not None:
        kids = [c for c in children if isinstance(c, dict)]
        issues = capped_width_issues(
            {node['id']: node, **{c.get('id'): c for c in kids}},
            {'children': [{'id': node['id'], 'children': [{'id': c.get('id')} for c in kids]}]},
            {'alignH': 'center'})
        if issues:
            raise ValueError(f'stack(max_w={max_w}): {issues[0]}')
    return node


def footer(children=(), *, fill_=None, padding=None, gap=16, direction='vertical',
           align_h='center', align_v='end', height='hug', **kw):
    """The screen's pinned bottom bar. NOT a stack you position yourself.

    A `footer` is lifted out of the layout flow and pinned to the bottom of the viewport while
    the content scrolls past it. On a screen that does not scroll it is pinned the same way, and
    the content keeps its height free. Varying one thing at a time: the same props under
    `type: "stack"` put the bar below the fold; the pinned band is identical whether the screen is
    `scrollable` or not, and whether the footer is declared first or last.

    Three constraints are enforced here rather than left to the caller, because each one breaks
    the render:

    * `fill_` is REQUIRED. The footer overlays the scrolling content, so without an opaque fill
      the content passes visibly behind the CTA — which is the symptom that gets misread as
      "docking is broken" and answered with an invented backing plate.
    * a `position` cannot be passed. Docking a footer is the fake-footer shape; the pinning is
      the element's own behaviour.
    * one per screen. A second `footer` drew ZERO pixels, so `screen()` refuses two.

    Take the geometry from the builder's own template rather than inventing it:
    `jq '.components[]|select(.id=="footer")|.template' component-catalog.json`.
    """
    if fill_ is None:
        raise ValueError(
            'footer(fill_=...) is required: a footer overlays the scrolling content, so without '
            'an opaque fill the content shows through the bar. Pass fill_=fill("surface") (or a '
            'hex). If you genuinely want content visible behind it, say so and use a stack.')
    if 'position' in kw:
        raise ValueError(
            'a footer is already pinned — do not give it a position. An empty fixed stack with a '
            'fill behind separately docked elements is the FAKE FOOTER this helper exists to '
            'replace; use footer(children=[...]) and put the CTA inside it.')
    node = stack(children, height=height, fill_=fill_, padding=padding, gap=gap,
                 direction=direction, align_h=align_h, align_v=align_v, **kw)
    node['type'] = 'footer'
    return node


def sliding_sheet(children=(), *, fill_=None, start=55, padding=None, gap=16,
                  direction='vertical', align_h='center', align_v='start', corner=None, **kw):
    """The panel of an "Overlay" hero: it starts `start`% up from the bottom of the screen and
    rides up over the fixed hero as the screen scrolls. Pass the screen's content as `children`;
    a `footer()` may be its last child.

    Placement is the element's meaning, so `screen()` enforces it: a DIRECT child of the screen
    root, at most one per screen. Every other root element becomes the cover band above it.

    * `start` is the sheet's share of the screen at rest, measured from the BOTTOM: 55 means the
      sheet covers the bottom 55% and the cover band is the top 45%. Not "how much background
      shows", which is the inverse layout.
    * `fill_` is REQUIRED: the sheet rides over the cover, so a missing fill shows the hero
      straight through the content.
    * a `position` cannot be passed: the sheet is placed by `start`, not by offsets.
    """
    if fill_ is None:
        raise ValueError(
            'sliding_sheet(fill_=...) is required: the sheet rides up over the cover, so without '
            'an opaque fill the hero shows through the content. Pass fill_=fill("surface").')
    if isinstance(start, bool) or not isinstance(start, (int, float)) or not 0 <= start <= 100:
        raise ValueError(
            f'sliding_sheet(start={start!r}): startPosition is a percentage from 0 to 100 -- the '
            f'share of the screen the sheet covers at rest, measured from the bottom.')
    if 'position' in kw:
        raise ValueError(
            'a sliding sheet is placed by start=, not by a position. Put it at the screen root '
            'and set start= to the share of the screen it covers at rest.')
    node = stack(children, height='hug', fill_=fill_,
                 padding=padding if padding is not None else pad(24, 16, 16, 16), gap=gap,
                 direction=direction, align_h=align_h, align_v=align_v,
                 corner=corner if corner is not None else radius(tl=20, tr=20), **kw)
    node['type'] = 'sliding-sheet'
    node['props']['startPosition'] = start
    node['props'].pop('position', None)
    return node


def _is_dotlike(node):
    """The hand-built indicator dot: a tiny childless square `stack` with a corner radius.

    Deliberately the same predicate `verify-config.py` warns on, so the helper refuses at author
    time what the checker would flag afterwards.
    """
    if node.get('type') != 'stack' or node.get('_children'):
        return False
    pr = node.get('props') or {}
    w, h = pr.get('width') or {}, pr.get('height') or {}
    wv, hv = w.get('value'), h.get('value')
    return (w.get('type') == 'fixed' and h.get('type') == 'fixed'
            and wv == hv and isinstance(wv, (int, float)) and wv <= 12
            and bool(pr.get('borderRadius')))


def _dot_color(value, default):
    """A dot colour: a theme colour id, a literal '#hex', or an already-built colour dict.

    `Dots.color`/`activeColor` are `Color`, which accepts a `color-style` reference — so the
    dots CAN follow the theme, and usually should. Hardcoded white dots, as real exports carry
    them, are invisible on a light screen, and the preview draws light mode only, so a hex dot
    that looks fine in the export is a dot nobody sees. Pass a theme colour id.
    """
    if value is None:
        return default
    if isinstance(value, dict):
        return value
    return hex_color(value) if value.startswith('#') else color(value)


def carousel(slides=(), *, slide_w, slide_h, height=None, gap=12, width=None,
             dots=True, dot_size=6, dot_gap=6, dot_color=None, dot_active_color=None,
             fill_=None, padding=None, margin=None, corner=None, position=None,
             visibility=None, start_slide=None, autoplay=None, autoplay_duration=300,
             autoplay_easing='ease-in-out', node_id=None, **kw):
    """A swipeable `carousel`. Reviews, testimonials, sliders, swipeable cards, cards with dots.

    Reach for this whenever the design shows more than one card the user is meant to move
    between. The lookalike -- one static card plus a row of decorative dot `stack`s -- screenshots
    identically and ships **one frozen slide with dead dots**, the same class of defect as the
    fake footer and the fake spinner, and `config preview` cannot tell you apart because the
    preview never swipes. Before this helper existed there was nothing here to reach for, which is
    the mechanical reason the fake got built: an author reaches for what the helper exposes.

    **The dots are the element's own.** `props.dots` is schema-confirmed (`Dots`) and renders the
    indicator row for you -- never add dot children. All four of `color`, `activeColor`, `size`
    and `gap` are REQUIRED by `Dots`, so they are always emitted together; pass `dots=False` for
    the one-full-slide layout that shows none. `dot_color`/`dot_active_color` take a THEME COLOUR
    ID (preferred -- the dots then follow light/dark), a literal `'#hex'`, or a built colour; they
    default to the real export's white, which is invisible on a light screen.

    **Fixed geometry or nothing.** `slide_w`/`slide_h` are required numbers because a `hug` slide
    is dropped on device (support-channel, device-verified -- see `patterns.md`). `height`
    defaults to the slide height. The SDK supports exactly two layouts: adjacent-slide peek, or
    one full slide with neighbours invisible.

    Note there is no `layout` prop on a carousel (schema-confirmed: `CarouselProps` has
    none) -- `gap` is the whole spacing story, and the slides are its `children`, one per slide.

    **`start_slide` is the slide the carousel opens on,** a 1-based number: the builder's own
    "Slide N". It is written as `props.startSlide`, the id of that slide. Omit it to open on the
    first slide. With a start slide configured, returning to the screen in the same flow
    session keeps the last slide the user saw.

    **`autoplay` turns the slides by themselves:** the ms each slide stays, written as
    `props.scrollAnimation: {delay, duration, easing}` with all three keys, which the schema
    requires. The carousel waits `autoplay` ms, slides over `autoplay_duration` ms, goes from the
    last slide back to the first, and starts again `autoplay` ms after the user swipes. Omit it
    for a carousel that moves only on a swipe. The preview does not play it; a device does.
    """
    slides = list(slides)
    if len(slides) < 2:
        raise ValueError(
            f'carousel() needs at least 2 slides, got {len(slides)}. A single slide is the FROZEN '
            'SLIDE this helper exists to replace — it renders in the preview and never moves. If '
            'you genuinely want one static card, use stack() and do not draw dots under it.')
    dotty = sorted(s['id'] for s in slides if _is_dotlike(s))
    if dotty:
        raise ValueError(
            f'carousel() was passed {len(dotty)} dot-like stack(s) as slides ({", ".join(dotty)}). '
            'The indicator dots are the element\'s own — they come from props.dots. Pass one '
            'stack per SLIDE (the card itself) and let the carousel draw the dots.')
    props = {
        'gap': gap,
        'width': _width(width, None, position),
        'height': size('fixed', slide_h if height is None else height),
        'slideWidth': size('fixed', slide_w),
        'slideHeight': size('fixed', slide_h),
    }
    if dots:
        props['dots'] = {
            'gap': dot_gap, 'size': dot_size,
            'color': _dot_color(dot_color, hex_color('#FFFFFF', 30)),
            'activeColor': _dot_color(dot_active_color, hex_color('#FFFFFF', 95))}
    if fill_ is not None:      props['fill'] = _check_fill(fill_, 'carousel')
    if padding is not None:    props['padding'] = padding
    # The dot band is the last few px of the carousel's OWN box and the next element begins
    # immediately after it, so clearance from what follows is a margin -- there is nowhere else
    # to put it. Without this parameter it had to be assigned onto the node by hand.
    if margin is not None:     props['margin'] = margin
    if corner is not None:     props['borderRadius'] = corner
    if position is not None:   props['position'] = position
    if visibility is not None: props['visibility'] = _check_visibility(visibility, 'carousel')
    if start_slide is not None:
        if (isinstance(start_slide, bool) or not isinstance(start_slide, int)
                or not 1 <= start_slide <= len(slides)):
            raise ValueError(
                f'carousel(start_slide={start_slide!r}) is out of range: it is a slide number '
                f'from 1 to {len(slides)} (1..{len(slides)}), the same "Slide N" as the builder. '
                'Omit it to open on the first slide.')
        props['startSlide'] = slides[start_slide - 1]['id']
    if autoplay is not None:
        for name, ms in (('autoplay', autoplay), ('autoplay_duration', autoplay_duration)):
            if type(ms) is not int or not 0 < ms <= ELEMENT_ANIMATION_MAX_MS:
                raise ValueError(f'carousel({name}={ms!r}): whole ms, 1-{ELEMENT_ANIMATION_MAX_MS}. '
                                 'Omit autoplay for a carousel that moves only on a swipe.')
        if autoplay_easing not in ELEMENT_EASINGS:
            raise ValueError(f'carousel(autoplay_easing={autoplay_easing!r}): use one of '
                             f'{ELEMENT_EASINGS}')
        props['scrollAnimation'] = {'delay': autoplay, 'duration': autoplay_duration,
                                    'easing': autoplay_easing}
    return _node('carousel', props, children=slides, node_id=node_id, **kw)

def text(content, *, preset='body', color_id=None, gradient=None, align=None, width=None,
         margin=None, position=None, visibility=None, max_lines=None, auto_shrink=False, **kw):
    """A text element. `preset` names a `typography` entry the document must declare.

    `gradient=text_gradient(...)` paints the glyphs with a linear gradient instead of
    `color_id`; see `text_gradient()` for what it can and cannot do.

    `visibility` is the same argument `stack()` takes: `hidden()`, `visible()` or
    `when(condition)`, and hiding collapses the space (trap 14). `width` defaults to `fill`, or
    to `auto` when `position` anchors the text left and right (see `absolute()`).

    `align` left out starts the text where the language starts: on the left, and on the right in
    a right-to-left language. `'left'` and `'right'` stay on that side in every language; `'center'`
    centres it.

    `max_lines` caps the lines; longer text ends in "…". `auto_shrink=True` instead shrinks the
    whole text to fit those lines, down to 10% of its size, in every locale. It needs
    `max_lines`: this text's height is hug, and shrinking works only inside a line limit or a
    fixed height.
    """
    if max_lines is not None and (isinstance(max_lines, bool) or not isinstance(max_lines, int)
                                  or max_lines < 1):
        raise ValueError(f'text(max_lines={max_lines!r}): a line limit is a whole number of 1 or more')
    if auto_shrink and max_lines is None:
        raise ValueError('text(auto_shrink=True) needs max_lines: text shrinks only inside a line '
                         'limit or a fixed height, and without one autoShrink does nothing')
    if isinstance(content, dict) and not ({'_localizable', 'values', '_lid'} & content.keys()):
        raise ValueError(
            f'text(): content {sorted(content)!r} is a bare map, which publish refuses as '
            'invalid_localized_rich_text. Pass rich(...) or a string, and give a translation as '
            "content[id].values[<localeId>] once localization.py catalog has run. A string that is "
            'the same in every language is written once: a locale with no value falls back to the '
            'default one.')
    if align not in (None, 'left', 'center', 'right'):
        raise ValueError(f"text(align={align!r}): use 'center', 'left' or 'right', or leave it out "
                         "to start where the language starts")
    props = {'font': {'preset': preset},
             'width': _width(width, None, position), 'height': size('hug'),
             'layout': 'auto-height',
             'content': content, 'position': position or relative(), 'decoration': 'none'}
    if align is not None:
        props['align'] = align
    if max_lines is not None:
        props['maxLines'] = max_lines
    if auto_shrink:
        props['autoShrink'] = True
    if color_id is not None and gradient is not None:
        raise TypeError('text(): pass color_id or gradient, not both')
    if color_id is not None:
        props['color'] = color(color_id)
    if gradient is not None:
        props['color'] = _text_paint(gradient, 'text(gradient=...)')
    if margin is not None:
        props['margin'] = margin
    if visibility is not None:
        props['visibility'] = _check_visibility(visibility, 'text')
    return _node('text', props, **kw)


def icon(name, *, size_pt=22, color_id=None, weight='regular', position=None,
         static_loader=False, visibility=None, **kw):
    """A `phosphor` glyph. The name is resolved against the renderer's OWN bundle here, and an
    unknown one raises with suggestions.

    That guard is the whole point. A phosphor icon resolves by name from the bundle, so an
    invented name draws NOTHING: correct hand-authored markup under `name: "CloseX"` renders as
    empty space, while `name: "X"` draws. `validate` returns `valid:true`,
    the schema types the name as a bare string, and a blank in a screenshot looks like a spacing
    bug. `config()` then declares whatever you used in `_meta.icons`, so the used-but-undeclared
    error is unreachable from here too.

    `icons.py` is the search surface: `python3 icons.py --search arrow`.

    A loader glyph (`Spinner`, `SpinnerGap`, `SpinnerBall`) is refused: as an
    `icon` it is a still picture that does not rotate on a device. Use `spinner('spinner1')`.
    Pass `static_loader=True` only when the design really shows a still glyph.
    """
    if name in icons.STATIC_LOADERS and not static_loader:
        raise ValueError(f'icon({name!r}) is a still picture of a loader and does not rotate on a '
                         f"device. For a loading indicator use spinner('spinner1') (spinner1 to "
                         f'spinner5). Pass static_loader=True only for a deliberately still glyph.')
    icons.icon_meta(name, weight)          # raises on a name or weight the bundle lacks
    props = {'icon': {'name': name, 'size': size_pt, 'type': 'phosphor', 'weight': weight},
             'position': position or relative()}
    if color_id is not None:
        props['icon']['color'] = color(color_id)
    if visibility is not None:
        props['visibility'] = _check_visibility(visibility, 'icon')
    return _node('icon', props, **kw)


def spinner(icon_name, *, size_pt=32, color_id=None, hexval=None, duration_ms=1000,
            position=None, visibility=None, **kw):
    """A rotating loading indicator. `icon_name` must name a `_meta.icons` entry you declared.

    Two things this exists to stop, both from `patterns.md`. **The icon type must be `custom`**:
    the publish gate refuses a phosphor spinner with a 422 (`Spinner element only supports custom
    icons`), so the type is not a parameter here. And **a static `icon` is not a substitute** —
    a ring glyph renders in `flows config preview` and reads as a spinner in a screenshot, but it
    does not animate on a device; that is the fake-footer mistake wearing a loader.

    `duration_ms` is the ROTATION PERIOD, not a delay. A spinner has no completion trigger and
    fires nothing — the screen's `on_appear(auto_advance(...))` is what moves the flow on. Say which is
    which in the handoff, because the field reads exactly like a delay.

    The spinner draws blank in `config preview`; that is a render blindness, not a broken
    element. Verify it on a device.
    """
    if not (isinstance(icon_name, str) and icon_name):
        raise ValueError('spinner() needs the name of a _meta.icons entry')
    # Deliberately NOT restricted to the five spinners the Builder publishes. A `custom` icon
    # renders from the `raw` in `_meta.icons`, so any name works as long as that entry exists —
    # unlike a `phosphor` name, which the renderer resolves from its own bundle and where an
    # authored `raw` is ignored. `config()` declares the five for you and raises on a name it
    # cannot resolve that you did not pass in `icons=`.
    ic = {'name': icon_name, 'size': size_pt, 'type': 'custom'}
    if color_id is not None and hexval is not None:
        raise TypeError('spinner(): pass color_id or hexval, not both')
    if color_id is not None:
        ic['color'] = color(color_id)
    elif hexval is not None:
        ic['color'] = hex_color(hexval)
    props = {'icon': ic, 'duration': duration_ms, 'position': position or relative()}
    if visibility is not None:
        props['visibility'] = _check_visibility(visibility, 'spinner')
    return _node('spinner', props, **kw)


LOADER_VARIANTS = ('linear', 'radial')
LOADER_EASINGS = ('linear', 'ease-in', 'ease-out', 'ease-in-out')


def loader(variant, *, duration_ms=3000, easing='ease-in-out', color_id=None, hexval=None,
           track_color_id=None, track_hexval=None, size_pt=96, thickness=8, height_pt=8,
           show_percentage=False, percentage_preset=None, percentage_color_id=None,
           custom_id=None, autostart=True, on_finished=None, show_after_delay_ms=None,
           position=None, visibility=None, **kw):
    """A `loader`: fills from 0 to 100% over `duration_ms` each time its screen appears.

    `variant` has no default ON PURPOSE: `'radial'` is a ring (`size_pt` square, `thickness` its
    stroke), `'linear'` a full-width bar (`height_pt` tall, rounded ends). Pick the one the
    request names: a ring, a circle, a round progress or a percentage in a circle is `'radial'`.

    `color_id`/`hexval` is the arc or the filled part; `track_*` is the empty track (the first
    `fill` layer). `show_percentage=True` writes the live percentage inside it, in
    `percentage_preset` and `percentage_color_id`. For the percentage in a separate `text`, give
    `custom_id` and put a `Var('<custom_id>.progress')` in that text, followed by a literal `%`.

    `on_finished` is a list of actions run once at 100% (the builder's On Load Complete): a
    `navigate()` that moves the flow on when it is full, with no 5 s cap, or `start_loader()` for
    the next of several loaders that fill in turn (those take `autostart=False`).
    `show_after_delay_ms` keeps it invisible that long, and it starts filling then.

    The preview draws it full and still; the fill, the count and `on_finished` are a device check.
    """
    if variant not in LOADER_VARIANTS:
        raise ValueError(f'loader(variant={variant!r}): one of {LOADER_VARIANTS}. A ring, a circle '
                         f'or a round progress is radial; a bar is linear.')
    if easing not in LOADER_EASINGS:
        raise ValueError(f'loader(easing={easing!r}): one of {LOADER_EASINGS}')
    if not (isinstance(duration_ms, (int, float)) and duration_ms > 0):
        raise ValueError(f'loader(duration_ms={duration_ms!r}): a positive number of ms')
    if color_id is not None and hexval is not None:
        raise TypeError('loader(): pass color_id or hexval, not both')
    if track_color_id is not None and track_hexval is not None:
        raise TypeError('loader(): pass track_color_id or track_hexval, not both')
    if (percentage_preset is not None or percentage_color_id is not None) and not show_percentage:
        raise ValueError('loader(): percentage_preset and percentage_color_id style the '
                         'percentage that show_percentage=True draws; pass that too')
    props = {'position': position or relative(), 'variant': variant,
             'duration': duration_ms, 'easing': easing,
             'progress': {'type': 'const', 'value': 100}}
    if variant == 'radial':
        props['width'] = size('fixed', size_pt)
        props['height'] = size('fixed', size_pt)
        props['thickness'] = thickness
    else:
        props['width'] = size('fill')
        props['height'] = size('fixed', height_pt)
        props['borderRadius'] = radius(tl=9999, tr=9999, bl=9999, br=9999)
    if color_id is not None:
        props['color'] = color(color_id)
    elif hexval is not None:
        props['color'] = hex_color(hexval)
    if track_color_id is not None:
        props['fill'] = fill(track_color_id)
    elif track_hexval is not None:
        props['fill'] = fill(hexval=track_hexval)
    if show_percentage:
        props['showPercentage'] = True
        if percentage_preset is not None:
            props['percentageFont'] = {'preset': percentage_preset}
        if percentage_color_id is not None:
            props['percentageColor'] = color(percentage_color_id)
    if custom_id is not None:
        props['customId'] = custom_id
    if not autostart:
        props['autostart'] = False
    if show_after_delay_ms is not None:
        props['showAfterDelay'] = show_after_delay_ms
    if visibility is not None:
        props['visibility'] = _check_visibility(visibility, 'loader')
    node = _node('loader', props, **kw)
    if on_finished:
        node.setdefault('interactions', []).append(
            {'id': 'inf' + node['id'][2:], 'trigger': 'progress-finished',
             'actions': list(on_finished)})
    return node


PROGRESS_SEGMENT = 'progress'


def progress_bar(*, track_color_id=None, track_hexval=None, color_id=None, hexval=None,
                 height_pt=8, bar_height_pt=20, padding_top=0, padding_h=12, duration_ms=300,
                 easing='ease-in-out', comp_id='pb_progress'):
    """The flow's one progress bar, as a `components` entry: `config(components=progress_bar(...))`.

    It emits patterns.md's linear shape: a `progress-bar`, its one `progress-bar-segment`
    (`customId` 'progress') and a `progress-bar-loader`. `track_*` is the empty track (the
    loader's `fill`), `color_id`/`hexval` the progress; the two must differ, or the bar looks
    full on every screen. Only the loader takes a `position`: the bar and the segment refuse one.

    Switch it on per screen with `screen(..., progress_bar=<comp_id>)`, which sets
    `props.progressBar` and puts the `global` reference first in the screen. It fills by the
    screen's place among the screens that show it; the preview draws that fill too.
    """
    if color_id is not None and hexval is not None:
        raise TypeError('progress_bar(): pass color_id or hexval, not both')
    if track_color_id is not None and track_hexval is not None:
        raise TypeError('progress_bar(): pass track_color_id or track_hexval, not both')
    progress = color_id if color_id is not None else hexval
    track = track_color_id if track_color_id is not None else track_hexval
    if progress is None or track is None:
        raise ValueError('progress_bar(): give both the progress colour (color_id or hexval) '
                         'and the empty track (track_color_id or track_hexval)')
    if str(progress).lower() == str(track).lower():
        raise ValueError(f'progress_bar(): the track and the progress are both {progress!r}, '
                         'so the bar looks full on every screen. Give the track its own colour.')
    if easing not in LOADER_EASINGS:
        raise ValueError(f'progress_bar(easing={easing!r}): one of {LOADER_EASINGS}')
    if not str(comp_id).startswith('pb_'):
        raise ValueError(f'progress_bar(comp_id={comp_id!r}): start it with pb_')
    load = {'fill': fill(track_color_id) if track_color_id is not None
            else fill(hexval=track_hexval),
            'color': color(color_id) if color_id is not None else hex_color(hexval),
            'width': size('fill'), 'height': size('fixed', height_pt),
            'borderRadius': radius(tl=9999, tr=9999, bl=9999, br=9999),
            'duration': duration_ms, 'easing': easing, 'position': {'type': 'relative'}}
    hug = {'width': size('fill'), 'height': size('hug')}
    bar_id, seg_id, load_id = 'el' + comp_id[2:], 'el' + comp_id[2:] + '_seg', \
        'el' + comp_id[2:] + '_load'
    node_map = {
        bar_id: {'id': bar_id, 'type': 'progress-bar',
                 'props': {'type': 'single-segment', 'template': 'linear',
                           'oneSegmentPerScreen': False,
                           'width': size('fill'),
                           'height': size('fixed', max(bar_height_pt, height_pt)),
                           'padding': pad(padding_top, padding_h, padding_h, 0),
                           'layout': layout('horizontal', 8, 'start', 'center')}},
        seg_id: {'id': seg_id, 'type': 'progress-bar-segment',
                 'props': {'customId': PROGRESS_SEGMENT, **hug,
                           'layout': layout('horizontal', 0, 'start', 'center')},
                 'propsByState': {k: dict(hug) for k in ('completed', 'current', 'upcoming')}},
        load_id: {'id': load_id, 'type': 'progress-bar-loader', 'props': load},
    }
    return {comp_id: {'map': node_map, 'hierarchy': {'id': 'root', 'children': [
        {'id': bar_id, 'children': [{'id': seg_id, 'children': [{'id': load_id}]}]}]}}}


def start_loader(loader_ids, action_id='act_start_loader'):
    """`startLoader`: start loaders that wait at 0 (`loader(..., autostart=False)`).

    Put it in the previous loader's `on_finished` to make loaders fill in turn. It reaches
    loaders on the same screen only, and `config()` refuses any other target.
    """
    return {'id': action_id, 'type': 'startLoader',
            'payload': {'elements': _element_targets(loader_ids, 'start_loader')}}


#: The deliberate "no asset exists" content for `image()`. Spelled as a constant so an empty
#: values map is something you *asked* for and a reader can grep, never something you forgot.
PLACEHOLDER = object()

#: `preview=` has no default ON PURPOSE. `previewValue` is the base64 thumbnail the renderer
#: paints while the asset downloads, and without it the screen ships with a hole in it -- a defect
#: no gate sees, because the document is well formed either way. A default would collapse the two
#: situations that produce the same JSON: the upload returned no preview, and the author never
#: captured one. Only the first is finished work, so it is the one with a name.
NO_PREVIEW = object()

#: Distinct from NO_PREVIEW: the caller passed nothing at all. Keeping the two apart is the whole
#: mechanism -- a default of None would let a forgotten preview and a genuinely absent one write
#: the same document.
_PREVIEW_UNSET = object()

OBJECT_FIT = ('cover', 'fit')


def _image_value(url, media_id, preview):
    """One `Image`: `{id, url, previewValue?}`, the shape the builder's own upload writes.

    `previewValue` is the base64 thumbnail the renderer paints while the full asset downloads.
    Without it the renderer has nothing to paint, so it substitutes a transparent 1x1 and the
    screen shows a HOLE until the image arrives — on a slow connection, for seconds. Nothing
    catches this: `flows config validate` returns valid:true either way, the schema declares
    `previewValue` optional, and `config preview` renders off a local file where there is no
    download to wait for.

    The value is bare base64 with NO `data:` prefix, exactly as `flows media upload --json`
    returns it in `preview_base64` (a half-size WEBP; the renderer's own fallback is a bare
    base64 PNG). The key is OMITTED when the upload generated no preview, matching the builder,
    rather than written as null or an empty string — and that case is spelled
    `flowkit.NO_PREVIEW`, so a document missing the field says which situation produced it.
    """
    entry = {'url': url}
    if media_id is not None:
        entry['id'] = str(media_id)
    if preview is _PREVIEW_UNSET:
        raise TypeError(
            'image(preview=...) / image_fill(preview=...) is required: pass the '
            '`preview_base64` string from the `flows media upload --json` that gave you this '
            'URL, the value lifted out of a config that already binds this asset, or '
            'flowkit.NO_PREVIEW when that upload returned none. Without it the renderer paints '
            'a transparent 1x1 and the screen ships with a hole in it, and no gate sees it — so '
            'this is not a field to leave to a default. If you no longer have the value, go and '
            'find it: media.md, "When you have a URL and no preview"')
    if preview is not NO_PREVIEW and preview is not None:
        if not isinstance(preview, str) or not preview.strip():
            raise TypeError(
                'preview= wants the `preview_base64` string from `flows media upload --json`, '
                'the value lifted out of a config that already binds this asset, or '
                f'flowkit.NO_PREVIEW when that upload returned none — never {preview!r}. A '
                'preview you no longer have is one to go and find, not one to drop: see '
                'media.md, "When you have a URL and no preview"')
        if preview.startswith('data:'):
            raise ValueError(
                'preview= wants BARE base64, not a data URI: pass `preview_base64` through '
                'unchanged, exactly as the upload returned it')
        entry['previewValue'] = preview
    return entry


def image_fill(url, *, preview=_PREVIEW_UNSET, media_id=None):
    """A background image fill — `props.fill` on a screen or a stack.

    The SAME asset binds two different ways and this is the other one: an `image` element wraps
    its value in a per-locale `values` map, while a fill takes the `Image` FLAT. A background
    that must change per language is simplest as an element (media.md).

    Inside a theme colour's layer stack this is the image layer: `config(colors=...)` takes
    `image_fill(dark_url, preview=p) + fill(hexval='#000000', opacity=40)` as one appearance.

    `preview` matters here for the same reason it does on an element, and more visibly: a
    background is usually the largest asset on the screen, so it is the one whose absence reads
    as a broken screen rather than a missing picture.

    An image layer carries no colour: the schema allows only `type`, `image` and
    `customMediaID`. A tint or a colour behind the photo is its own `fill()` layer in the stack.
    """
    return [{'type': 'image', 'image': _image_value(url, media_id, preview)}]


def video_fill(source, *, loop=True):
    """A background video: the `video` layer of a screen's or a stack's `props.fill`, the clip
    playing behind everything in that box. `source` is the record of one
    `flows media upload-video --json` call (its path or its dict), as for `video()`.

    The slot is the same as `image_fill()`'s, and so is the reason: a screen-sized `video`
    element positioned `absolute` or `fixed` takes the taps of everything beside it (trap 9), and
    an in-flow one scrolls with the content instead of staying behind it.

    A fill has no end event: a screen that moves on when its clip ends plays it in
    `video(on_finished=...)` instead.

    `loop` defaults to true, which is also what an omitted `loop` means on the device. A fill has
    no empty form, so there is no placeholder: with no record, keep the current fill and tell the
    user to upload the clip in the builder.
    """
    if not isinstance(loop, bool):
        raise TypeError(f'video_fill(loop=...) wants True or False, not {loop!r}')
    if source is None:
        raise TypeError('video_fill(source=None): a fill has no placeholder. With no '
                        '`flows media upload-video --json` record, keep the current fill and tell '
                        'the user to upload the clip in the builder')
    return [{'type': 'video', 'loop': loop,
             'video': _video_value(source, fn='video_fill',
                                   none_hint='keep the current fill and tell the user to upload '
                                             'the clip in the builder')}]


#: The edges a media fade runs toward (`media_fade()`).
FADE_EDGES = ('top', 'bottom', 'left', 'right')


def media_fade(edge, length):
    """An `image` or `video` element's `fade`: the element turns transparent toward `edge`, so it
    melts into whatever is behind it. `length` is how far the fade reaches from that edge, in
    percent of the element's size across it (1-100; 100 starts at the opposite edge). The whole
    element fades, its media, border and corners; a drop shadow on it is not drawn. SDK 4.4+ draws
    it, an older SDK shows the element whole. Pass it as `image(..., fade=media_fade('bottom', 40))`.
    """
    if edge not in FADE_EDGES:
        raise ValueError(f'media_fade(edge=...) is one of {FADE_EDGES}, not {edge!r}')
    if isinstance(length, bool) or not isinstance(length, (int, float)) or not 1 <= length <= 100:
        raise ValueError(f'media_fade(length=...) is a percent of the element from 1 to 100, '
                         f'not {length!r}')
    return {'edge': edge, 'length': length}


def rotate(node, degrees):
    """Tilt any element, a `text` or a `stack` with its children included, by `degrees` around its
    centre: `props.rotation`, positive turns it clockwise. Its place in the layout stays where it
    was, so a tilted wide block may reach over its neighbours; give it room. `0` removes the tilt.
    Every SDK 4.0+ draws it, and the preview does too. Returns the same node:
    `rotate(text('NEW', preset='badge'), -8)`.
    """
    if isinstance(degrees, bool) or not isinstance(degrees, (int, float)) or degrees != degrees \
            or degrees in (float('inf'), float('-inf')):
        raise ValueError(f'rotate(degrees=...) is a number of degrees, not {degrees!r}')
    if not (isinstance(node, dict) and isinstance(node.get('props'), dict)):
        raise TypeError(f'rotate() takes an element made by a flowkit helper, not {node!r}')
    if degrees == 0:
        node['props'].pop('rotation', None)
    else:
        node['props']['rotation'] = degrees
    return node


def _check_fade(fade, fn):
    if not (isinstance(fade, dict) and set(fade) == {'edge', 'length'}):
        raise TypeError(f'{fn}(fade=...) wants media_fade(edge, length), not {fade!r}')
    return media_fade(fade['edge'], fade['length'])


def image(url, *, preview=_PREVIEW_UNSET, media_id=None, fit='cover', width=None, height='hug',
          fixed_w=None, fixed_h=None, corner=None, margin=None, position=None,
          locale='en', dark=None, dark_preview=_PREVIEW_UNSET, dark_media_id=None,
          visibility=None, fade=None, **kw):
    """An `image` element bound to an uploaded asset.

    `url` is the CDN URL that `flows media upload` printed, `media_id` the id it printed
    alongside — passed through `str()`, because the command prints a number while the schema
    declares `Image.id` as a string — and `preview` the `preview_base64` string that only
    `--json` returns. Take all three off the ONE invocation and keep its JSON: nothing else
    returns the preview, and re-uploading the file mints a second asset with a different URL
    rather than handing the value back. If you are rebinding an asset whose preview you no longer
    have, lift it out of a config that already binds it (media.md) rather than dropping the
    field. Pass `flowkit.PLACEHOLDER` as the url for the no-asset case; anything else falsy is an
    error rather than a silent empty map.

    Geometry (media.md): with `height='hug'` the drawn height comes from the ASSET's
    aspect ratio, so the screen re-flows if the file is swapped and `fit` has no visible effect.
    With a fixed height the box wins and the asset absorbs the mismatch — `cover` crops it,
    `fit` letterboxes it and leaves a dead band.

    `dark` is a second uploaded file the device shows in dark mode (`props.imageDark`), with its
    own `dark_preview` and `dark_media_id` from ITS upload. Without it the one file shows in both.

    `fade` is `media_fade(edge, length)`: the image melts into what is behind it toward one edge.
    """
    if fit not in OBJECT_FIT:
        raise ValueError(f'objectFit must be one of {OBJECT_FIT}, not {fit!r}')
    if url is PLACEHOLDER:
        if preview is not _PREVIEW_UNSET and preview is not NO_PREVIEW:
            raise TypeError(
                'image(flowkit.PLACEHOLDER, preview=...) is a contradiction: a placeholder binds '
                'no asset, so there is nothing for a preview to be a preview OF. Drop the '
                'preview, or pass the URL the upload printed')
        content = {'values': {}, '_localizable': True}
    elif isinstance(url, str) and url.strip():
        content = {'values': {locale: _image_value(url, media_id, preview)},
                   '_localizable': True}
    else:
        raise TypeError(
            'image(url=...) wants the URL that `flows media upload` printed, or '
            'flowkit.PLACEHOLDER for an image no file exists for — never an invented URL, and '
            f'never {url!r}')
    props = {
        'image': content,
        'width': _width(width, fixed_w, position),
        'height': size('fixed', fixed_h) if fixed_h is not None else size(height),
        'objectFit': fit,
        'position': position or relative(),
    }
    if visibility is not None:
        props['visibility'] = _check_visibility(visibility, 'image')
    if dark is not None:
        if not (isinstance(dark, str) and dark.strip()):
            raise TypeError(f'image(dark=...) wants the URL the dark file\'s upload printed, '
                            f'not {dark!r}')
        props['imageDark'] = {'values': {locale: _image_value(dark, dark_media_id, dark_preview)},
                              '_localizable': True}
    if corner is not None:  props['borderRadius'] = corner
    if margin is not None:  props['margin'] = margin
    if fade is not None:    props['fade'] = _check_fade(fade, 'image')
    return _node('image', props, **kw)


#: `video` takes its clip ONLY through `source=` -- the record `flows media upload-video --json`
#: wrote -- so these names raise instead of being accepted. A bare URL argument is the shape of
#: an invented source, which is worse than an empty box three ways (flow-schema.md trap 5): it
#: looks resolved so nobody uploads anything, it fails at runtime instead of showing as unset in
#: the builder, and it collides with the real asset namespace.
_VIDEO_SOURCE_ARGS = ('url', 'video', 'src', 'media_id', 'customMediaID',
                      'custom_media_id', 'video_url', 'videoUrl', 'preview_url', 'previewUrl')


def _video_value(source, what='source', fn='video',
                 none_hint='emit the element with no source and tell the user to upload the '
                           'clip in the builder'):
    """`{videoUrl, previewUrl, previewValue?, width?, height?}` -- the flow config video value --
    from the record of one `flows media upload-video --json` call: its path, its parsed dict
    (snake case), or a video value read out of a config (camel case).

    `previewValue` is the poster image's inline preview: the base64 thumbnail the device paints
    while `previewUrl` downloads, exactly as an image's `previewValue`. The builder stores its
    upload's base64 preview there; from an upload record it is `preview_base64`. A value without
    one still publishes, and the poster then waits behind a generic placeholder.

    The camel-case form is there to pass back a value read from a fetched config, unchanged.
    Nothing here can tell it from a hand-written one, so never type a `{videoUrl, previewUrl}`
    yourself: a URL no upload returned is an invented one."""
    rec = source
    if isinstance(source, str):
        try:
            with open(source) as fh:
                rec = json.load(fh)
        except (OSError, ValueError) as e:
            raise TypeError(f'{fn}({what}={source!r}) wants the file that '
                            f'`flows media upload-video --json` wrote; it does not read: {e}')
    if not isinstance(rec, dict):
        raise TypeError(f'{fn}({what}=...) wants the record of a `flows media upload-video '
                        f'--json` call (its path or its dict), not {rec!r}')
    url = rec.get('videoUrl', rec.get('video_url'))
    prev = rec.get('previewUrl', rec.get('preview_url'))
    for name, val in (('video_url', url), ('preview_url', prev)):
        if not (isinstance(val, str) and val.startswith('https://')):
            raise TypeError(
                f'{fn}({what}=...) has no {name}: pass the record that '
                '`flows media upload-video --json` wrote, unchanged. Both URLs are required: a '
                f'video value with no preview is refused by the builder. With no record, {none_hint}')
    out = {'videoUrl': url, 'previewUrl': prev}
    inline = rec.get('previewValue', rec.get('preview_base64'))
    if isinstance(inline, str) and inline.strip():
        out['previewValue'] = inline
    w, h = rec.get('width'), rec.get('height')
    if (w is None) != (h is None):
        raise ValueError(f'{fn}({what}=...) has only one of width and height: they give the '
                         'aspect ratio and come together, so pass both or neither')
    if w is not None:
        for name, val in (('width', w), ('height', h)):
            if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
                raise TypeError(f'{fn}({what}=...) {name} wants pixels as a positive int, '
                                f'not {val!r}')
        out['width'], out['height'] = w, h
    return out


def video(*, fixed_h, source=None, dark_source=None, locale='en', width=None, fit='cover',
          loop=None, corner=None, border=None, border_width=1, margin=None, opacity=None,
          position=None, visibility=None, fade=None, on_finished=None, **kw):
    """A `video` element, styled to the box the clip plays in.

    `source` is the clip: the record that `flows media upload-video --json` wrote -- its path
    or its parsed dict -- and `dark_source` the dark file's record (`props.videoDark`). The
    element then carries `{videoUrl, previewUrl, previewValue, width, height}` for `locale`, the
    default locale, as an inline localizable (run `localization.py catalog` over the document).
    `previewValue` is the upload's `preview_base64`, the poster image's inline preview.

    With no `source` the element has NO clip: a styled "Upload Video" placeholder for a clip
    nobody has a file for, or a CLI with no `upload-video`. Say to the user in words that they
    upload it in the builder -- the element alone is not the handoff.

    NEVER stand a `stack` with a Play icon in for this. That is a lookalike of a different
    element type (the same mistake as the fake footer and the fake spinner), it forces the user
    to delete-and-recreate instead of just binding a file, and no gate flags it.

    What the transform service and the render do with it:

    * an unset `video` is PUBLISHABLE -- `valid: true, issues: []`, in the styled, the empty
      `values`-map and the bare forms alike -- and the transform service maps `video`, so
      unlike `old-price` it does reach a device.
    * `fixed_h` is REQUIRED, and that is the one constraint worth enforcing. With `height: hug`
      the placeholder draws an arbitrary **256pt** (the renderer's default, the same box an empty
      `image` draws) with no relationship to the clip, so the layout you approve is not the
      layout that ships -- everything below the video moves when the file lands. A fixed height
      holds the box and the clip absorbs the mismatch, `cover` cropping it and `fit` leaving
      bands: `fixed_h=200` draws exactly 200pt.
    * the checkerboard IGNORES `borderRadius` in `config preview` -- its corners draw square --
      and so does an empty `image`'s, byte for byte, so this is the placeholder drawing
      unclipped rather than anything video-specific. Author the radius anyway: it is what the
      clip lands into, and do not "fix" the square corners you see in the preview.

    `fade` is `media_fade(edge, length)`: the clip melts into what is behind it toward one edge.

    `on_finished` is a list of actions (`navigate(...)`, `show_elements(...)`, ...) run when the
    clip reaches its end: the `playback-finished` interaction. Both SDKs run them at the end of
    every pass, so with `on_finished` the clip plays once unless `loop=True` is passed. Only a
    `video` element has this trigger: a `video_fill()` background has none, so a screen that
    moves on when its clip ends plays it in a `video` element.

    The props here are the element's whole design surface. `VideoProps` has no `fill`,
    no `align` and no `layout` -- to place it, position the PARENT stack.

    NOT observed in any real export: 0 `video` elements across the 12-config corpus, so this
    shape is authored from the schema plus the render behaviour above, not read off builder output.
    """
    hit = [k for k in kw if k in _VIDEO_SOURCE_ARGS]
    if hit:
        raise TypeError(
            f'video() takes no source by URL ({", ".join(hit)}): pass source= the record that '
            '`flows media upload-video --json` wrote, so every URL comes from the upload. A '
            'URL passed by hand could be invented — and an invented URL looks resolved, so '
            'nobody ever uploads the real one. With no file, emit the element empty, style it '
            'to the box you want, and tell the user to upload the clip in the builder.')
    if fit not in OBJECT_FIT:
        raise ValueError(f'objectFit must be one of {OBJECT_FIT}, not {fit!r}')
    if fixed_h is None or fixed_h is True or not isinstance(fixed_h, (int, float)):
        raise TypeError(
            f'video(fixed_h=...) wants a height in points, not {fixed_h!r}. A hug-height '
            'video draws a box that is no function of the design (an unset one an arbitrary '
            '256pt), so the layout you preview and approve is not the one that ships.')
    if loop is None:
        loop = not on_finished
    if dark_source is not None and source is None:
        raise TypeError('video(dark_source=...) without source=: the light file is the one '
                        'every appearance falls back to, so upload and pass it first')
    props = {
        'width': _width(width, None, position),
        'height': size('fixed', fixed_h),
        'objectFit': fit,
        'loop': loop,
        'position': position or relative(),
    }
    if source is not None:
        props['video'] = {'values': {locale: _video_value(source)}, '_localizable': True}
    if dark_source is not None:
        props['videoDark'] = {'values': {locale: _video_value(dark_source, 'dark_source')},
                              '_localizable': True}
    if visibility is not None: props['visibility'] = _check_visibility(visibility, 'video')
    if corner is not None:   props['borderRadius'] = corner
    if border is not None:   props['border'] = _border_of(border, border_width, 'video')
    if margin is not None:   props['margin'] = margin
    if opacity is not None:  props['opacity'] = opacity
    if fade is not None:     props['fade'] = _check_fade(fade, 'video')
    node = _node('video', props, **kw)
    if on_finished:
        # a video's own interaction fires on `playback-finished`, not `tap`
        node['interactions'] = [{'id': 'int' + node['id'][2:], 'trigger': 'playback-finished',
                                 'actions': list(on_finished)}]
    return node


#: Containers the transformer refuses inside a custom element: the whole box is dropped.
_CE_FORBIDDEN_KINDS = ('bottom-sheet', 'sliding-sheet', 'footer')


def _check_fallback(nodes, where):
    for n in nodes:
        if not isinstance(n, dict) or 'type' not in n:
            raise TypeError(f'{where}: fallback takes elements built by this module, not {n!r}')
        if n['type'] in _CE_FORBIDDEN_KINDS:
            raise ValueError(f'{where}: a {n["type"]} cannot sit inside a custom element — the '
                             f'transformer refuses it and drops the whole box')
        if (n['props'].get('position') or {}).get('type') == 'fixed':
            raise ValueError(f'{where}: a fallback child is relative or absolute, never fixed — '
                             f'the transformer refuses a fixed descendant and drops the box')
        _check_fallback(n.get('_children') or [], where)


# --- the Data of a custom element: Payload fields and Variables rows -------------------------
#
# `props.fixedValues` is the list of fields the native view reads from the published flow, each
# `{id, name, valueType, value[, includeInLocalizations]}`: a Number or Boolean `value` is the
# value itself, a Text or Image `value` is a `{_lid}` ref to a catalog entry of its own
# (`rich-string` or `image`) that no other field shares. `props.variableRows` ties a field name to a
# flow variable, `{id, fieldName, variableId, direction}`: `toView` (field = variable, the view
# reads the live value), `toVariable` (variable = field, the view's message writes the variable)
# or `both`. Both lists keep the authored order. `catalog_data()` moves the inline Text and Image
# values `data_field()` writes into the catalog; `config()` calls it.

DATA_VALUE_TYPES = ('text', 'number', 'boolean', 'image')
#: direction -> how the builder shows the row, the receiver on the left.
DATA_DIRECTIONS = {'toView': 'field = variable', 'toVariable': 'variable = field',
                   'both': 'field <-> variable'}
#: The entry kind of a Text and an Image field.
DATA_ENTRY_KINDS = {'text': 'rich-string', 'image': 'image'}
_DATA_VARIABLE_TYPES = ('string', 'number', 'boolean')
_DATA_FIELD_KEYS = {'id', 'name', 'valueType', 'value', 'includeInLocalizations'}
_DATA_ROW_KEYS = {'id', 'fieldName', 'variableId', 'direction'}


def _data_name_issue(name):
    """Why `name` cannot be a field name, or None. Names are never trimmed and compare exactly."""
    if not isinstance(name, str):
        return 'not a string'
    if not name:
        return 'empty'
    if name != name.strip(_JS_TRIM_WHITESPACE):
        return 'padded with spaces'
    return None


def _data_text(value, where):
    """One language of a Text field: plain text, or text with flow variable tokens."""
    if isinstance(value, str):
        return value
    parts = value if isinstance(value, (list, tuple)) else [value]
    out = []
    for p in parts:
        if isinstance(p, str):
            out.append({'type': 'text', 'text': p})
        elif isinstance(p, Var):
            if _split_product_var(p.variable_id) or _SELECTED_PRODUCT in p.variable_id.split('.'):
                raise ValueError(f'{where}: {p.variable_id!r} is a product variable — a Text field '
                                 f'has no product, so it takes flow variables only')
            out.append({'type': 'variable', 'attrs': {'variableId': p.variable_id}})
        else:
            raise TypeError(f'{where}: a Text field is plain text with flow variable tokens — '
                            f'pass str and Var parts, not {type(p).__name__}: no colour, font, '
                            f'link or inline image')
    return out


def _data_image(value, where):
    """One language of an Image field, from the record of one `flows media upload --json`."""
    rec = value
    if isinstance(value, str):
        if value.startswith(('http://', 'https://')):
            raise TypeError(f'{where}: pass the record `flows media upload --json` wrote (its '
                            f'path or its dict), not a bare URL — the record carries the preview')
        try:
            with open(value) as fh:
                rec = json.load(fh)
        except (OSError, ValueError) as e:
            raise TypeError(f'{where}: wants the file `flows media upload --json` wrote; it does '
                            f'not read: {e}')
    if not (isinstance(rec, dict) and isinstance(rec.get('url'), str) and rec['url'].strip()):
        raise TypeError(f'{where}: wants the record of one `flows media upload --json` call '
                        f'(url, id, preview_base64), or an image value read from a config, '
                        f'not {value!r}')
    preview = rec.get('previewValue', rec.get('preview_base64'))
    return _image_value(rec['url'], rec.get('id'),
                        preview if isinstance(preview, str) and preview.strip() else NO_PREVIEW)


def data_field(name, value_type, value, *, include_in_localizations=False, locale='en',
               field_id=None):
    """One Payload field of a custom element: what the native view reads from the flow.

        fk.data_field('zoom', 'number', 5)
        fk.data_field('dark_map', 'boolean', False)
        fk.data_field('title', 'text', {'en': ['Hi, ', fk.Var(name)], 'de': ['Hallo, ', fk.Var(name)]},
                      include_in_localizations=True)
        fk.data_field('avatar', 'image', 'media/avatar.json')   # the upload's --json record

    `name` is the key the app's view reads, typed exactly as the developer gave it: never empty,
    no space at either end, unique in the element across all value types. A Number is a finite
    number, a Boolean is True or False. A Text is plain text with flow variable tokens (str and
    `Var` parts); an Image is a still image from `flows media upload --json`. A Text or Image value
    is one language (`locale`) or a `{localeId: value}` map; the default language must have it,
    or the publish stops. `include_in_localizations=True` puts a Text or Image into the
    Localizations panel and ships every language; off, the view gets the default language only,
    so a second language needs the switch on.
    """
    if value_type not in DATA_VALUE_TYPES:
        raise ValueError(f'data_field() value_type is one of {DATA_VALUE_TYPES}, not '
                         f'{value_type!r}; a style, a video or an animation file is not a field')
    issue = _data_name_issue(name)
    if issue:
        raise ValueError(f'data_field() name {name!r} is {issue}: it is the key the app\'s view '
                         f'reads, typed exactly as the developer gave it')
    where = f'data_field({name!r})'
    field = {'id': field_id or eid('F'), 'name': name, 'valueType': value_type}
    if value_type == 'number':
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or value != value or value in (float('inf'), float('-inf'))):
            raise TypeError(f'{where}: a Number field holds a finite number, not {value!r}')
        field['value'] = value
    elif value_type == 'boolean':
        if not isinstance(value, bool):
            raise TypeError(f'{where}: a Boolean field holds True or False, not {value!r}')
        field['value'] = value
    else:
        per_locale = (value if isinstance(value, dict) and 'url' not in value
                      and 'previewValue' not in value else {locale: value})
        if not per_locale:
            raise ValueError(f'{where}: a {value_type.capitalize()} field needs a value in the '
                             f'default language, or the publish stops')
        if len(per_locale) > 1 and not include_in_localizations:
            raise ValueError(f'{where} has {len(per_locale)} languages with "Include in '
                             f'Localizations" off — the view gets the default language only. '
                             f'Pass include_in_localizations=True, or one language')
        read = _data_text if value_type == 'text' else _data_image
        field['value'] = {'values': {loc: read(v, f'{where}[{loc}]')
                                     for loc, v in per_locale.items()},
                          '_localizable': True}
        if include_in_localizations:
            field['includeInLocalizations'] = True
    if include_in_localizations and value_type not in DATA_ENTRY_KINDS:
        raise ValueError(f'{where}: "Include in Localizations" is on Text and Image fields only')
    return field


def data_row(field_name, variable, direction, *, row_id=None):
    """One Variables row of a custom element: a field name tied to a flow variable.

        fk.data_row('zoom', zoom_var, 'toView')        # zoom = map_zoom: the view reads it live
        fk.data_row('age', age, 'toVariable')          # user_age = age: the view's message writes it
        fk.data_row('level', level, 'both')            # level <-> app_level
        fk.data_row('price', 'plans.selectedProduct.prod_price', 'toView')  # the selected plan's price

    `variable` is the `variables[]` entry (or its id) of a String, Number or Boolean flow variable;
    the row never creates one. `toVariable` and `both` make `field_name` a key of the element's
    message, so their variable must be app-set (`app_value()`): the message writes it under its
    name. A `toView` row reads any String, Number or Boolean variable, or by its dotted id an
    Element, Product or System variable (custom-elements.md, "Data"); `config()` checks
    that the flow has it. `field_name` is typed exactly as the developer gave it, never empty and
    with no space at either end.
    """
    if direction not in DATA_DIRECTIONS:
        raise ValueError(f'data_row() direction is one of {sorted(DATA_DIRECTIONS)} '
                         f'({", ".join(f"{k}: {v}" for k, v in DATA_DIRECTIONS.items())}), '
                         f'not {direction!r}')
    issue = _data_name_issue(field_name)
    if issue:
        raise ValueError(f'data_row() field name {field_name!r} is {issue}: it is the key the '
                         f'app\'s view reads or sends, typed exactly as the developer gave it')
    vid = variable.get('id') if isinstance(variable, dict) else variable
    if not (isinstance(vid, str) and vid):
        raise ValueError(f'data_row() needs a variables[] entry or its id, not {variable!r}')
    if isinstance(variable, dict):
        _check_data_variable(variable, direction, f'data_row({field_name!r})')
    elif '.' in vid and direction != 'toView':
        # flowkit's own variable ids are identifiers, so a dotted id names a flow value.
        raise ValueError(f'data_row({field_name!r}): {vid!r} is an Element, Product or System '
                         f'variable, which only sends a value into the view (toView). The '
                         f'{DATA_DIRECTIONS[direction]} row writes, so it takes a variables[] '
                         f'entry built with app_value()')
    return {'id': row_id or eid('R'), 'fieldName': field_name, 'variableId': vid,
            'direction': direction}


def _check_data_variable(variable, direction, where):
    if variable.get('valueType') not in _DATA_VARIABLE_TYPES:
        raise ValueError(f'{where}: variable {variable.get("name")!r} is a '
                         f'{variable.get("valueType")}; a row takes a String, Number or Boolean')
    if direction != 'toView' and not is_app_set(variable):
        raise ValueError(f'{where}: the {DATA_DIRECTIONS[direction]} row writes variable '
                         f'{variable.get("name")!r}, so it must be app-set: build it with '
                         f'app_value(). A toView row reads any variable')


def _check_data_lists(fields, rows, where):
    """The list rules the builder and the transformer both check, for one element."""
    names, ids = set(), set()
    for f in fields:
        if not (isinstance(f, dict) and {'id', 'name', 'valueType', 'value'} <= set(f)
                and set(f) <= _DATA_FIELD_KEYS):
            raise TypeError(f'{where}: fixed_values takes data_field() results, not {f!r}')
        if f['name'] in names:
            raise ValueError(f'{where}: two fields are named {f["name"]!r}; a name is one key '
                             f'for the view across all value types')
        names.add(f['name'])
        if f['id'] in ids:
            raise ValueError(f'{where}: field id {f["id"]!r} repeats')
        ids.add(f['id'])
    reads, writes, ids = set(), set(), set()
    for r in rows:
        if not (isinstance(r, dict) and set(r) == _DATA_ROW_KEYS):
            raise TypeError(f'{where}: variable_rows takes data_row() results, not {r!r}')
        for seen, sides, what in ((reads, ('toView', 'both'), 'read'),
                                  (writes, ('toVariable', 'both'), 'written')):
            if r['direction'] in sides:
                if r['fieldName'] in seen:
                    raise ValueError(f'{where}: field {r["fieldName"]!r} is {what} by two rows; '
                                     f'a name is read by one row and written by one row')
                seen.add(r['fieldName'])
        if r['id'] in ids:
            raise ValueError(f'{where}: row id {r["id"]!r} repeats')
        ids.add(r['id'])


def _data_holders(doc):
    """`(where, content, is_component, screens it shows on)` for every screen and component of
    `doc`."""
    for s in doc.get('screens') or []:
        yield f'screen {s.get("id")}', s.get('elements') or {}, False, [s]
    for cid, c in (doc.get('components') or {}).items():
        yield (f'component {cid}', c or {}, True,
               custom_element_rows.holder_screens(doc, cid, True))


def catalog_data(doc, *, issues=None):
    """Check the Data of every custom element in `doc` and move each inline Text and Image value
    into a catalog entry of its own. In place; returns `doc` (a config or the `flows config get`
    envelope). `config()` runs it. Run it yourself after you add Data to a FETCHED config:
    `localization.py catalog` does not move these values.

    It refuses what the publish stops: a row whose variable is missing, is not a String, Number or
    Boolean, or (for a row the message writes) is not app-set; a row on an Element, Product or
    System variable that the flow does not have, or that the message writes; a message row in a
    reusable component; two boxes with one Type and ID on a screen when one of them has a message row; a
    new Text or Image with no default-language value; a language the flow does not declare. A
    switch-off field keeps the other languages it carries (a grafted copy), unshipped.
    Graft passes an issues list to disclose publish errors in its plan and still save the draft.
    """
    def report(message):
        if issues is None:
            raise ValueError(message)
        issues.append(message)

    cfg = doc['config'] if 'screens' not in doc and isinstance(doc.get('config'), dict) else doc
    variables = {v.get('id'): v for v in cfg.get('variables') or [] if isinstance(v, dict)}
    reads = None
    lz = cfg.get('localization') or {}
    default = lz.get('defaultLocale')
    declared = {l.get('id') for l in lz.get('locales') or [] if isinstance(l, dict)}
    components = cfg.get('components') or {}
    for holder, content, in_component, shown_on in _data_holders(cfg):
        senders = set()
        for eid_, e in (content.get('map') or {}).items():
            if not (isinstance(e, dict) and e.get('type') == 'custom-element'):
                continue
            pr = e.get('props') or {}
            where = f'{holder}: custom element {eid_}'
            fields, rows = pr.get('fixedValues') or [], pr.get('variableRows') or []
            _check_data_lists(fields, rows, where)
            sends = [r for r in rows if r['direction'] != 'toView']
            if sends:
                senders.add(eid_)
                if in_component:
                    report(f'{where}: a row the view\'s message writes '
                           f'({sends[0]["fieldName"]!r}) cannot sit in a reusable component '
                           f'— the publish stops. Put the element on the screen')
            for r in rows:
                v = variables.get(r['variableId'])
                if v is None:
                    if reads is None:
                        reads = custom_element_rows.bindable_reads(cfg, PRODUCT_VAR_NAMES)
                    issue = custom_element_rows.row_issue(r['variableId'], r['direction'], reads,
                                                          shown_on)
                    if issue:
                        report(f'{where}: row {r["fieldName"]!r}: {issue}; the flow does not '
                               f'declare it as a variable')
                    continue
                try:
                    _check_data_variable(v, r['direction'], f'{where}: row {r["fieldName"]!r}')
                except ValueError as exc:
                    report(str(exc))
            for index, f in enumerate(fields):
                kind = DATA_ENTRY_KINDS.get(f['valueType'])
                val = f.get('value')
                if not (kind and isinstance(val, dict) and val.get('_localizable')):
                    continue
                values = val.get('values') or {}
                fw = f'{where}: field {f["name"]!r}'
                if not localization.has_custom_element_value(kind, values.get(default)):
                    report(f'{fw} has no {default!r} value — the default language is '
                           f'what every other language falls back to, and the publish '
                           f'stops without it')
                stray = sorted(set(values) - declared)
                if stray:
                    report(f'{fw} has values for {stray}, which the flow does not '
                           f'declare as languages')
                # Each element owns this field's ref and values, including nested text and image data.
                fields[index] = {**f, 'value': localization.new_entry(cfg, kind, copy.deepcopy(values))}
        if in_component or not senders:
            continue
        for (ctype, cid_), boxes in rendered_custom_element_pairs(content, components).items():
            if len(boxes) > 1 and any(eid in senders for eid, mounted in boxes if not mounted):
                report(f'{holder}: custom elements {[b for b, _ in boxes]} share Type '
                       f'{ctype!r} and ID {cid_!r}, and one has a row the view\'s message writes '
                       f'— the flow cannot tell which box sent it, so the publish stops. '
                       f'Give each its own ID')
    return doc


def custom_element(custom_type, element_id, *, fallback, fixed_h=None, hug=False, width=None,
                   align_h='center',
                   align_v='center', gap=0, corner=None, clip=False, padding=None, fill_=None,
                   margin=None, position=None, visibility=None, fixed_values=(),
                   variable_rows=(), **kw):
    """A box the app fills with its own native view: Lottie, Rive, a map, a chart, a camera.

    The flow sends the app `custom_type` and `element_id`; the app's code matches the pair and
    draws. Where it does not (an app version or a platform without the view, an older SDK, a
    missing file, a denied permission), the box shows `fallback`, its hierarchy children. The
    builder canvas draws only the fallback; no render draws the view.

    `fixed_values` (`data_field()` results) are the fields the view reads from the published
    flow; `variable_rows` (`data_row()` results) tie a field to a flow variable, read live by the
    view, written by the view's message, or both. Names are unique in the element; a field name
    is read by one row and written by one row.

    Enforced, each one from the builder's publish rules or the transformer's refusals
    (custom-elements.md):

    * `custom_type` is `[a-z0-9_]+`; any other spelling is refused at publish.
    * a height is required: `fixed_h` in points, or `hug=True` only for a view that sets its own
      height (a Lottie or Rive animation at a set size). A map, a chart or a camera in a `hug`
      box collapses to almost nothing, because the native view has no height of its own.
    * `fallback` is required and non-empty: without it the users the app does not serve see an
      empty area the size of the box. No `fixed` child, no bottom sheet, sliding sheet or footer
      at any depth: the transformer refuses them and drops the box.
    * no `actions`: the element has no interactions, and the transformer deletes any it finds.
      A button with a flow action goes outside the box.

    `clip=True` clips the native view to `corner`; set both for a map or a camera in a card.
    """
    if 'actions' in kw:
        raise TypeError('custom_element() takes no actions: the element has no interactions and '
                        'the transformer deletes any it finds. Put the button outside the box')
    if not (isinstance(custom_type, str) and CUSTOM_TYPE.match(custom_type)):
        raise ValueError(f'custom_type is lowercase letters, digits and underscores, such as '
                         f'"lottie_animation", not {custom_type!r} — publish refuses any other')
    if not (isinstance(element_id, str) and element_id.strip()):
        raise ValueError(f'element_id names this box for the app, such as "streak_ring", '
                         f'not {element_id!r}')
    if hug and fixed_h is not None:
        raise ValueError('custom_element() takes one of fixed_h and hug=True, not both')
    if not hug and (fixed_h is None or fixed_h is True or not isinstance(fixed_h, (int, float))):
        raise TypeError(f'custom_element(fixed_h=...) wants a height in points, not {fixed_h!r}: '
                        f'a map, a chart or a camera has no height of its own and collapses in a '
                        f'hug box. Pass hug=True only when the app\'s view sets its own height')
    fallback = list(fallback or [])
    if not fallback:
        raise ValueError('custom_element() needs a fallback: the users the app does not serve '
                         'see it, and without one they see an empty box. A still image of the '
                         'native view, styled to the box, is the usual one')
    _check_fallback(fallback, f'custom_element({custom_type!r}, {element_id!r})')
    lay = layout('vertical', gap, align_h, align_v)
    lay['clipContent'] = bool(clip)
    props = {
        'customType': custom_type,
        'customElementId': element_id,
        'width': _width(width, None, position),
        'height': size('hug') if hug else size('fixed', fixed_h),
        'layout': lay,
        'position': position or relative(),
    }
    if corner is not None:     props['borderRadius'] = corner
    if padding is not None:    props['padding'] = padding
    if fill_ is not None:      props['fill'] = _check_fill(fill_, 'custom_element')
    if margin is not None:     props['margin'] = margin
    if visibility is not None: props['visibility'] = _check_visibility(visibility, 'custom_element')
    fixed_values, variable_rows = list(fixed_values or []), list(variable_rows or [])
    _check_data_lists(fixed_values, variable_rows, f'custom_element({custom_type!r}, '
                                                   f'{element_id!r})')
    if fixed_values:  props['fixedValues'] = fixed_values
    if variable_rows: props['variableRows'] = variable_rows
    return _node('custom-element', props, children=fallback, **kw)


# --- the input family ---------------------------------------------------------------------
# Eight element types. Without a helper an author hand-assembles each input from an export, and
# a hand-assembled input is where the defects below come from.
#
# The stakes are not cosmetic. An input's `customId` is the PRODUCER for `<customId>.value`,
# which is what every conditional-visibility gate reads. Get it wrong or leave it out and the
# flow is refused (`unknown_variable_ref`) — so `custom_id` is positional and required here,
# and `config()` resolves every condition variable against the inputs this module emits.

INPUT_TYPES = ('text-input', 'email-input', 'password-input', 'number-input', 'phone-input',
               'date-picker', 'time-picker', 'date-time-picker')
DATE_FORMATS = ('dd-mm-yyyy', 'mm-dd-yyyy', 'yyyy-mm-dd')
TIME_FORMATS = ('12h', '24h')
NUMBER_FORMATS = ('integer', 'decimal-point', 'decimal-comma')
PASSWORD_RULES = ('lowercase', 'uppercase', 'number', 'specialChar', 'minLength', 'maxLength')


def _input(kind, custom_id, *, placeholder=None, locale='en', width=None, height_pt=56,
           preset='body', fill_=None, border=None, border_width=1, corner=None, padding=None,
           margin=None, position=None, visibility=None, node_id=None, extra=None, **kw):
    """Shared shape for all eight. Every default below is the real export's own value.

    `preset` sets the typed text's font and defaults to `body`, so declare a `body` preset in
    `config(typography=...)` or pass one you did declare: `flows config validate` refuses an
    input whose preset the theme lacks, and `config()` refuses it first.

    **Nothing sets the typed text's colour.** The input props have no `color`, `Font` has none,
    and a typography preset carries size, weight, family, alignment and spacing only; no real
    export colours it either. The renderer draws it dark: on a dark fill it could not be seen on a
    device in light mode, in dark mode, or with the screen's `statusBarTheme` set to dark. So
    give the field a light `fill_` and carry a dark look in the screen and the border instead.
    """
    if kind not in INPUT_TYPES:
        raise ValueError(f'input kind must be one of {INPUT_TYPES}, not {kind!r}')
    if not (isinstance(custom_id, str) and custom_id):
        raise ValueError(
            f'{kind} needs a non-empty custom_id, got {custom_id!r}. It is the producer for '
            f'"{custom_id}.value" — the handle a conditional-visibility gate reads. Without it '
            f'the flow is refused with unknown_variable_ref for any condition naming this '
            f'field.')
    if not (isinstance(preset, str) and preset):
        raise ValueError(f'{kind} needs a typography preset id, got {preset!r} -- it sets the '
                         f'typed text\'s font, and the id must be declared in typography=(...)')
    props = {
        'width': _width(width, None, position),
        'height': size('fixed', height_pt),
        'font': {'preset': preset},
        'customId': custom_id,
        'position': position if position is not None else relative(),
        'padding': padding if padding is not None else pad(0, 16, 16, 0),
    }
    if placeholder is not None:
        # A placeholder is a localizable BARE STRING, not rich text: that is what all four
        # input elements in the real multi-locale export carry. `localized()` wraps a plain
        # value; `rich()` would put paragraph blocks in here, which is a different shape.
        if isinstance(placeholder, (list, dict)):
            raise TypeError(
                f'{kind} placeholder must be a plain string, got {type(placeholder).__name__}. '
                f'It is a bare localizable string in every real export — not rich text, so do '
                f'not pass rich(...) or a block list.')
        props['placeholder'] = localized(placeholder, locale=locale)
    if fill_ is not None:      props['fill'] = _check_fill(fill_, kind)
    if border is not None:
        # `border` is a colour id or a gradient, wrapped here exactly as `stack()` does it. Passed
        # through verbatim, `border='line'` would emit the bare string `"border": "line"` while
        # the same call on a stack produces a full Border -- two helpers, one parameter name, two
        # meanings. That is the drift this module exists to prevent (see the rich-text note above).
        props['border'] = _border_of(border, border_width, kind)
    if corner is not None:     props['borderRadius'] = corner
    if margin is not None:     props['margin'] = margin
    if visibility is not None: props['visibility'] = _check_visibility(visibility, kind)
    props.update(extra or {})
    return _node(kind, props, node_id=node_id, **kw)


def text_input(custom_id, **kw):
    """A free-text field. Exposes `<custom_id>.value`.

    Every input takes the same arguments. The font is the `preset` you declared (`body` by
    default), and the typed text's colour cannot be set at all -- keep `fill_` light. Both are
    explained on `_input`.
    """
    return _input('text-input', custom_id, **kw)


def email_input(custom_id, *, validate_format=True, **kw):
    """An email field. `validate_format` drives the field's own `invalid` styling.

    It does NOT gate anything: there is no validity predicate, so a Continue button can only be
    conditioned on `not_empty(ref('<custom_id>.value'))`, never on the address being well-formed.
    """
    return _input('email-input', custom_id,
                  extra={'validateEmailFormat': bool(validate_format)}, **kw)


def password_input(custom_id, *, requirements=None, show_toggle=None, **kw):
    """A password field. `requirements` is a dict over
    lowercase / uppercase / number / specialChar / minLength / maxLength."""
    extra = {}
    if requirements is not None:
        bad = sorted(set(requirements) - set(PASSWORD_RULES))
        if bad:
            raise ValueError(f'unknown password requirement(s) {bad}; '
                             f'the schema allows {list(PASSWORD_RULES)}')
        extra['passwordRequirements'] = dict(requirements)
    if show_toggle is not None:
        extra['showPasswordToggle'] = bool(show_toggle)
    return _input('password-input', custom_id, extra=extra, **kw)


def number_input(custom_id, *, number_format='integer', **kw):
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f'number_format must be one of {NUMBER_FORMATS}, not {number_format!r}')
    return _input('number-input', custom_id, extra={'numberFormat': number_format}, **kw)


def phone_input(custom_id, **kw):
    return _input('phone-input', custom_id, **kw)


def _dates(date_format, min_date, max_date):
    if date_format is not None and date_format not in DATE_FORMATS:
        raise ValueError(f'date_format must be one of {DATE_FORMATS}, not {date_format!r}')
    out = {}
    if date_format is not None: out['dateFormat'] = date_format
    if min_date is not None:    out['minDate'] = min_date
    if max_date is not None:    out['maxDate'] = max_date
    return out


def date_picker(custom_id, *, date_format='yyyy-mm-dd', min_date=None, max_date=None, **kw):
    """A date field. `min_date`/`max_date` are `YYYY-MM-DD` strings — the export bounds a
    birthday picker that way rather than validating age after the fact."""
    return _input('date-picker', custom_id,
                  extra=_dates(date_format, min_date, max_date), **kw)


def time_picker(custom_id, *, time_format='24h', **kw):
    if time_format not in TIME_FORMATS:
        raise ValueError(f'time_format must be one of {TIME_FORMATS}, not {time_format!r}')
    return _input('time-picker', custom_id, extra={'timeFormat': time_format}, **kw)


def date_time_picker(custom_id, *, date_format='yyyy-mm-dd', time_format='24h',
                     min_date=None, max_date=None, **kw):
    if time_format not in TIME_FORMATS:
        raise ValueError(f'time_format must be one of {TIME_FORMATS}, not {time_format!r}')
    extra = _dates(date_format, min_date, max_date)
    extra['timeFormat'] = time_format
    return _input('date-time-picker', custom_id, extra=extra, **kw)


QUESTION_TITLE_MAX = 120


def question_analytics(*, track=True, title=None):
    """A question's answer-collection settings, for a `selectableGroups[]` entry's `analytics` or
    `number_picker(analytics=...)`. They matter only while the flow collects answers
    (`config(collect_answers=True)`). `track=False` leaves the question out; `title` names it in
    the answers report (1-120 characters, no leading or trailing space). Defaults give `{}`,
    which the callers leave unwritten, as the Flow Builder stores an untouched question."""
    if not isinstance(track, bool):
        raise TypeError(f'question_analytics track is True or False, got {track!r}')
    out = {} if track else {'track': False}
    if title is not None:
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f'question_analytics title is a non-empty string, got {title!r}')
        if title != title.strip():
            raise ValueError(f'question_analytics title has a leading or trailing space: '
                             f'{title!r}; the schema check flags it')
        if len(title.encode('utf-16-le')) // 2 > QUESTION_TITLE_MAX:
            raise ValueError(f'question_analytics title is over {QUESTION_TITLE_MAX} characters '
                             '(an emoji counts as 2); the Flow Builder cuts it')
        out['title'] = title
    return out


def number_picker(custom_id, *, min, max, step, default, color_id, unit=None, locale='en',
                  display='wheel', button_size=None, button_color_id=None, icon_color_id=None,
                  analytics=None, preset=None, width=None, height=None, padding=None, fill_=None, border=None,
                  border_width=1, corner=None, margin=None, position=None, visibility=None,
                  node_id=None, **kw):
    """The Number Picker (`wheel-range-picker`): a wheel of rows `min`, `min + step`, … `max`,
    for weight, height or age. Exposes `<custom_id>.value`, a number that starts at `default`.

    `display='stepper'` shows the same picker as the number between a − and a + button that move
    it by `step` and stop at `min` and `max`: same range, answer and `flow_user_input`.
    `button_size` (diameter, default 48), `button_color_id` and `icon_color_id` (theme colour ids
    for the buttons and their signs; default light grey and near-black) are stepper only.

    `unit` is a plain string shown after every row ("kg"; "%" and "°" sit flush). `color_id` is
    the rows' text colour, required: the wheel has no selected-row style, so it is the only one.
    Without `preset` the rows use the Flow Builder's 22 pt semibold. `height` is the box around
    the 200 pt wheel: `None` hugs it, a fixed height under 200 cuts the outer rows; a stepper has
    no 200 pt wheel and hugs its buttons.

    Raises on a range the device would show differently (the rule behind
    `wheel_range_adjusted`), naming the numbers to write instead.
    """
    if display not in ('wheel', 'stepper'):
        raise ValueError(f"number_picker display is 'wheel' or 'stepper', not {display!r}")
    stepper_args = {'button_size': button_size, 'button_color_id': button_color_id,
                    'icon_color_id': icon_color_id}
    if display == 'wheel' and any(v is not None for v in stepper_args.values()):
        raise ValueError(
            f'number_picker {", ".join(k for k, v in stepper_args.items() if v is not None)} '
            f"draw(s) the − and + buttons, which only display='stepper' has; the wheel ignores it.")
    if button_size is not None and (isinstance(button_size, bool)
                                    or not isinstance(button_size, (int, float))
                                    or button_size <= 0):
        raise ValueError(f'number_picker button_size is a diameter in pt above 0, got '
                         f'{button_size!r}')
    if not (isinstance(custom_id, str) and _IDENT.fullmatch(custom_id)):
        raise ValueError(
            f'number_picker needs a custom_id of letters, digits and underscores, got '
            f'{custom_id!r}. It names "{custom_id}.value", and the publish refuses a wheel '
            f'without one (missing_input_custom_id).')
    written = {'min': min, 'max': max, 'step': step, 'defaultValue': default}
    for key, value in written.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f'number_picker {key} must be a number, got {value!r}')
    shown, moved = wheel_range.explain(written)
    if moved:
        raise ValueError(
            'number_picker: the device would show another range: '
            + '; '.join(wheel_range.describe(c) for c in moved)
            + f'. Write min={shown["min"]}, max={shown["max"]}, step={shown["step"]}, '
              f'default={shown["defaultValue"]}.')
    if 'actions' in kw:
        raise TypeError('number_picker takes no actions: the − and + buttons of a stepper only '
                        'move the number, the wheel has no tap, and the Change trigger does not '
                        'run yet (deferred_input_interaction_trigger). Read '
                        f'"{custom_id}.value" in a condition or formula instead.')
    props = {
        'customId': custom_id,
        'min': shown['min'], 'max': shown['max'], 'step': shown['step'],
        'defaultValue': shown['defaultValue'],
        'font': {'preset': preset} if preset else {'size': 22, 'weight': 'semibold'},
        'color': color(color_id),
        'width': _width(width, None, position),
        'height': height if height is not None else size('hug'),
        'position': position if position is not None else relative(),
    }
    if unit is not None:
        if not isinstance(unit, str):
            raise TypeError(f'number_picker unit must be a plain string like "kg", got '
                            f'{type(unit).__name__}: it is a localizable string, not rich text.')
        props['unit'] = localized(unit, locale=locale)
    if display == 'stepper':
        props['display'] = 'stepper'
        if button_size is not None:     props['buttonSize'] = button_size
        if button_color_id is not None: props['buttonColor'] = color(button_color_id)
        if icon_color_id is not None:   props['iconColor'] = color(icon_color_id)
    if padding is not None:    props['padding'] = padding
    if fill_ is not None:      props['fill'] = _check_fill(fill_, 'wheel-range-picker')
    if border is not None:
        props['border'] = _border_of(border, border_width, 'number_picker')
    if corner is not None:     props['borderRadius'] = corner
    if margin is not None:     props['margin'] = margin
    if visibility is not None:
        props['visibility'] = _check_visibility(visibility, 'wheel-range-picker')
    if analytics:
        if not (isinstance(analytics, dict) and set(analytics) <= {'track', 'title'}):
            raise ValueError(f'number_picker analytics takes question_analytics(...), got '
                             f'{analytics!r}')
        props['analytics'] = question_analytics(**analytics)
    return _node('wheel-range-picker', props, node_id=node_id, **kw)


#: The one system state a group member receives on tap. Declared on the MEMBER; the visual
#: overrides may sit on the member, on any descendant, or both -- real exports do all three.
SELECTED_STATE = [{'id': 'selected', 'type': 'system'}]


def state_override_drops(base, override):
    """`prop.key` for every key of a base prop object that a state override of it leaves out.

    A colour switched to another variant (`type` differs, e.g. a token for a hex) is a new value,
    not a partial one, so its keys are not compared. Two left-out keys draw the same as the base
    and are not reported: `font.preset` when the override sets its own `size` (a manual font in
    place of the preset), and `border.style` (only `none` changes the drawing). `layout.adaptive`
    is read from the base only, so a state never repeats it.
    """
    out = []
    for name, v in override.items():
        b = base.get(name)
        if not (isinstance(b, dict) and isinstance(v, dict)):
            continue
        if 'type' in b and 'type' in v and b['type'] != v['type']:
            continue
        out += [f'{name}.{k}' for k in b if k not in v
                and not (name == 'font' and k == 'preset' and 'size' in v)
                and not (name == 'border' and k == 'style')
                and not (name == 'layout' and k == 'adaptive')]
    return out


def _icolor_key(c):
    """What publishing matches an inline colour on: the hex (any case, #RGB = #RRGGBB, #RGBA =
    #RRGGBBAA) and its opacity (100 when left out), or the theme colour id. None for anything
    else. The same key as verify-config.py's inline_color_key."""
    if not isinstance(c, dict):
        return None
    if c.get('type') == 'color-style' and isinstance(c.get('colorId'), str) and c['colorId']:
        return f'style:{c["colorId"]}'
    if c.get('type') == 'hex' and isinstance(c.get('hex'), str):
        h = c['hex'].strip().lstrip('#').upper()
        if len(h) in (3, 4):
            h = ''.join(x * 2 for x in h)
        return f'hex:#{h}:{100 if c.get("opacity") is None else c["opacity"]}'
    return None


def _icolor_label(c):
    return repr(c['colorId']) if c.get('type') == 'color-style' else repr(c.get('hex'))


def _span_colors(content):
    """{key: colour} of the spans of a text's content that carry their own colour, every locale.
    None for a conditional text (the phone keeps its shared colours) or a catalogued `{_lid}`
    (nothing to read here)."""
    if not isinstance(content, dict) or '_lid' in content:
        return None
    values = content.get('values')
    if not isinstance(values, dict):
        return {}
    out = {}
    for blocks in values.values():
        if isinstance(blocks, dict) and blocks.get('type') == 'switch':
            return None
        for p in blocks if isinstance(blocks, list) else []:
            for n in (p.get('content') or []) if isinstance(p, dict) else []:
                c = (n.get('attrs') or {}).get('color') if isinstance(n, dict) else None
                k = _icolor_key(c)
                if k and k not in out:
                    out[k] = c
    return out


def _inline_colors(node, mapping):
    """`{span colour: colour in the state}` -> the state props that recolour those spans."""
    if node.get('type') != 'text':
        raise ValueError(f'inline_colors on a {node.get("type")!r}: only a `text` has coloured '
                         f'spans to recolour; give this element its own colour in the state')
    if not isinstance(mapping, dict):
        raise TypeError('inline_colors takes a dict {<span colour>: <colour in the state>}, '
                        'each a theme colour id or hex_color(...)')
    content = (node.get('props') or {}).get('content')
    spans = _span_colors(content)
    if spans is None and not (isinstance(content, dict) and '_lid' in content):
        if mapping:
            raise ValueError('inline_colors on a conditional text (switch_rich): the phone keeps '
                             'its span colours in every state. Make the coloured words their own '
                             'text, and set that text\'s colour in the state')
        return {}

    def col(v, side):
        c = (hex_color(v) if v.startswith('#') else color(v)) if isinstance(v, str) else v
        if _icolor_key(c) is None or (c.get('type') == 'hex' and not THEME_HEX.match(c['hex'])):
            raise ValueError(f'inline_colors {side} {v!r} is not one colour: pass a theme colour '
                             f'id, a "#RRGGBB" hex or hex_color("#RRGGBB"); a span takes no '
                             f'gradient')
        return c

    out = []
    for frm, to in mapping.items():
        f, t = col(frm, 'key'), col(to, 'value')
        if _icolor_key(f) == _icolor_key(t):
            raise ValueError(f'inline_colors maps {frm!r} to itself, which publishing ignores')
        if spans is not None and _icolor_key(f) not in spans:
            raise ValueError(
                f'inline_colors key {frm!r}: no span of this text has that colour, so it would '
                f'recolour nothing. Its span colours: '
                + (', '.join(_icolor_label(c) for c in spans.values()) or 'none')
                + '. The key must be the span\'s own colour: a hex does not match the theme '
                'colour with that hex.')
        out.append({'from': f, 'to': t})
    # An empty list is the decision to keep them: publishing changes nothing for it, and
    # verify-config.py reads it as made.
    return {'inlineColors': out}


def on_selected(node, **props):
    """Give `node` a different look while its group member is selected.

    THE reason this exists: without it there is no way to express "selected" from this module,
    so an author styles the card that starts selected differently in its BASE props -- and that
    look is then stuck on that card forever. Tapping flips the internal selection and nothing on
    screen moves, which reads to a user as "it blinks and nothing changes". `patterns.md`'s rule
    alone does not prevent it; a helper does.

    Use it on the member AND on every descendant whose colour or font should follow:

        card = on_selected(product([...], product_id=P, group_id='plans', default=True),
                           fill=fill('planOn'), padding=pad(16, 16, 16, 16),
                           borderRadius=radius(16))
        name = on_selected(text(rich('Annual'), preset='plan', color_id='inkMuted'),
                           color=color('ink'), font={'preset': 'plan'})

    Give every member the SAME base look; `default=True` picks which one starts selected, never
    how it looks. A real export repeats the props it touches (fill, padding, borderRadius)
    rather than sending a delta, so pass the full set you want applied in that state.

    Each prop replaces the base prop whole, so this refuses one that leaves out a base key
    (flow-schema.md, trap 17).

    A word with its own colour (`Span(..., color=...)`) keeps it in every state: `color=` here
    does not reach it. `inline_colors={'accent': 'white'}` recolours every span of that colour
    while selected (keys: the span's theme colour id or "#RRGGBB"; values: the same, or
    `hex_color()`). On a text with coloured spans a new solid `color=` needs `inline_colors=`,
    and `inline_colors={}` keeps them as they are, written as an empty list (flow-schema.md,
    trap 31).
    """
    inline = props.pop('inline_colors', None)
    if inline is not None:
        props.update(_inline_colors(node, inline))
        if props in ({}, {'inlineColors': []}):
            raise ValueError('on_selected(inline_colors={}) with nothing else changes nothing; '
                             'pass it beside the colour it goes with, e.g. color=color("white")')
    elif (node.get('type') == 'text' and isinstance(props.get('color'), dict)
          and props['color'].get('type') != 'gradient'):
        spans = _span_colors((node.get('props') or {}).get('content'))
        if spans and _icolor_key(props['color']) != _icolor_key(
                (node.get('props') or {}).get('color')):
            raise ValueError(
                'on_selected(color=...) on a text with coloured words (' + ', '.join(
                    _icolor_label(c) for c in spans.values()) + '): a span with its own colour '
                'keeps it in every state, so they stay as they are while the rest changes. Pass '
                "inline_colors={<span colour>: <colour while selected>} to recolour them, or "
                'inline_colors={} to keep them (flow-schema.md, trap 31).')
    if not props:
        raise ValueError('on_selected() with no props does nothing — pass the overrides that '
                         'should apply while selected, e.g. fill=fill("planOn").')
    # A resolved preset draws whole, so its own font keys beside it are ignored
    # (flow-schema.md, trap 3).
    font = props.get('font')
    own = [k for k in ('family', 'size', 'weight', 'lineHeight', 'letterSpacing')
           if isinstance(font, dict) and k in font]
    if isinstance(font, dict) and 'preset' in font and own:
        raise ValueError(
            f'on_selected(font={font!r}) sets a preset AND {", ".join(own)} — the preset draws '
            f'whole and those keys are ignored. Use another preset (font={{"preset": "<id>"}}) or '
            f'a manual font (family, size, weight) with no preset.')
    col = props.get('color')
    if isinstance(col, list) or (isinstance(col, dict) and col.get('type') == 'gradient'):
        if node.get('type') != 'text':
            raise ValueError(f'on_selected(color=<gradient>) on a {node.get("type")!r}: only a '
                             f'`text` takes a gradient colour; this element takes one colour')
        props['color'] = _text_paint(col, 'on_selected(color=...)')
    bd = props.get('border')
    if bd is not None:
        if not (isinstance(bd, dict) and 'color' in bd):
            raise TypeError(f'on_selected(border={bd!r}) is not a whole border; pass '
                            f'border(<theme colour id or gradient(...)>, <width>)')
        props['border'] = {**bd, 'color': _border_paint(bd['color'], 'on_selected(border=...)')}
    lay = props.get('layout')
    if isinstance(lay, dict) and 'adaptive' in lay:
        raise ValueError('on_selected(layout=...) carries `adaptive`: it is read from the base '
                         'props only, and the publish ignores it in a state. Set it on the base '
                         '(stack(..., adaptive=True)); every state turns with it.')
    dropped = state_override_drops(node.get('props') or {}, props)
    if dropped:
        raise ValueError(
            'on_selected() override leaves out ' + ', '.join(dropped) + ' — a state replaces '
            'each prop whole, so a left-out key falls back to its default instead of the base '
            'value. Repeat it in the override (copy the base prop and change what differs).')
    if node.get('type') in ('product', 'selectable', 'tab-item'):
        node['states'] = list(SELECTED_STATE)
    node.setdefault('propsByState', {})['selected'] = props
    return node


#: The only billing plan a binding names; upfront is the default and is never written down.
BILLING_PLAN_MONTHLY = 'monthly'
# Where `product()` parks a fallback offer until `screen()` moves it into the registry.
_FALLBACK_KEY = '_flowkitFallbackOfferId'


def product(children=(), *, product_id, group_id, default=False, offer_id=None,
            billing_plan=None, fallback_offer_id=None, **kw):
    """A selectable plan card — the member type for a `product` group. For any other group
    type (`single_choice`, `multi_choice`, `toggle`) use `selectable()` instead.

    The `selectableGroups` entry on the screen must use `group_id`.

    A price variable resolves only against a screen's DECLARED products, and the declaration is
    built from the bindings on the screen — so bind the product here and put the price in the
    copy.

    `offer_id` names an offer on this binding: the offer's `id` from `product-offers list`, a
    UUID, never the store code in its `store_offers`. It is part of the product's identity everywhere:
    the same product with and without an offer is two bindings, two registry entries and two
    `flowProductId`s. Binding an offer is also the reason the structured product ref exists —
    a dotted `<productId>.offer_price` cannot say which offer it means.

    `billing_plan='monthly'` sells a yearly App Store product under its 12-month commitment
    plan. The plan is identity too: upfront and monthly of one product are two bindings, so a
    screen offering both binds the product twice. `offer_id` must then be an offer OF THAT PLAN.
    `fallback_offer_id` is the upfront offer sold where the plan does not apply (older iOS or
    SDK, a country without the plan); it is not identity, so it lives only in the screen's
    registry -- `screen()` moves it there and it never reaches the element's props.
    """
    if billing_plan not in (None, BILLING_PLAN_MONTHLY):
        raise ValueError(
            f'product(): billing_plan={billing_plan!r}. The only plan is {BILLING_PLAN_MONTHLY!r}; '
            'upfront is the default and is never written down, so omit the argument for it.')
    if fallback_offer_id and billing_plan != BILLING_PLAN_MONTHLY:
        raise ValueError(
            'product(): a fallback offer belongs to a monthly binding only -- it is the upfront '
            "offer sold where the monthly plan does not apply. Pass billing_plan='monthly', or "
            'use offer_id for an upfront binding.')
    value = _product_value(product_id, offer_id, billing_plan)
    node = stack(children, **kw)
    node['type'] = 'product'
    node['props'].update({'groupId': group_id, 'default': default, 'product': value})
    if not node['states']:
        node['states'] = [{'id': 'selected', 'type': 'system'}]
    if fallback_offer_id:
        node[_FALLBACK_KEY] = _check_offer_id(fallback_offer_id, 'fallback_offer_id')
    return node


def single_plan(children, *, product_id, group_id, offer_id=None, billing_plan=None,
                fallback_offer_id=None, **kw):
    """A single-plan screen's product: the block of text that names and prices the plan.

    On a screen that sells one plan, the copy describing it -- name, price, period, trial line --
    IS the product. Wrap it in the `product` element so the price variables resolve against a
    product the element itself declares. Never put an empty or hidden `product` beside that copy:
    the builder draws a childless one as a 1x1 box that breaks the layout, and `config preview`
    collapses it, so the screen looks right until the user opens it in the builder.

    The element starts selected (`default: True`) and carries no `propsByState.selected`, so it
    looks exactly like the plain stack it replaces: there is nothing to pick, so it must not look
    pickable. Style it in its base props, as the reference shows it.

    The CTA buys `purchase(group_id)` -- the selection, which this element is by default -- never
    a `const` id. A `const` names the product a second time, so swapping it on the card in the
    builder leaves the button buying the old one. See patterns.md, "A single-plan screen".
    """
    if not children:
        raise ValueError(
            'single_plan() needs the text that describes the plan as its children -- the name, '
            'the price, the period. An empty `product` element is a 1x1 box in the builder that '
            'breaks the layout around it.')
    if kw.get('visibility') is not None:
        raise ValueError(
            'single_plan() is the visible plan block, so it takes no `visibility`. Hiding it hides '
            'the plan copy with it.')
    return product(children, product_id=product_id, group_id=group_id, default=True,
                   offer_id=offer_id, billing_plan=billing_plan,
                   fallback_offer_id=fallback_offer_id, **kw)


def attach_point(**_):
    """Removed: an empty hidden `product` element breaks the builder layout. Use `single_plan()`."""
    raise ValueError(
        'attach_point() is gone. A childless `product` element is a 1x1 box in the builder that '
        'breaks the layout around it. Wrap the plan text instead: '
        'single_plan([name, price, ...], product_id=..., group_id=...).')


# The only group types real exports declare. A tab group is `single_choice`; there is no
# `tabs` group type, and the service refuses one that is not single_choice under a tab bar
# with `wrong_tab_selectable_group_type`.
GROUP_TYPES = ('single_choice', 'multi_choice', 'product', 'toggle')

GROUP_MEMBER_TYPES = ('product', 'selectable', 'tab-item')


def selectable(children=(), *, group_id, default=False, custom_id=None, custom_title=None,
               **kw):
    """A member of a NON-product selectable group: `single_choice`, `multi_choice`, `toggle`.

    The element type matters and a stack will not do. `StackProps` has no `groupId` and
    no `default`, so a stack carrying them is not a group member -- the props are ignored, it
    never receives the `selected` state, and **tapping it does nothing**. Verified against real
    exports: members are `product` for a product group, `selectable` for single/multi/toggle,
    `tab-item` inside tabs. Nothing else.

    `custom_id` is the handle the choice is reported under (a real quiz uses "rock", "hiphop").
    `custom_title` is the option's Title (`customTitle`), one text for every language: the value
    of `<group_id>.selectedOptionTitle`, which is empty for an option with no Title.
    """
    if custom_title is not None and not (isinstance(custom_title, str) and custom_title.strip()):
        raise ValueError(f'selectable() custom_title is the option Title that '
                         f'<group>.selectedOptionTitle reads: non-empty text, not '
                         f'{custom_title!r}. Leave it out for an option with no Title')
    node = stack(children, **kw)
    node['type'] = 'selectable'
    node['props'].update({'groupId': group_id, 'default': default})
    if custom_id is not None:
        node['props']['customId'] = custom_id
    if custom_title is not None:
        node['props']['customTitle'] = custom_title
    if not node['states']:
        node['states'] = [{'id': 'selected', 'type': 'system'}]
    return node


def tab(label, content, *, default=False, custom_id=None):
    """One tab: the `label` shown in the bar, and the `content` panel shown below it.

    To recolour the label when its tab is selected, wrap the text in `on_selected()`:
    `tab([on_selected(text(rich('Yearly'), color_id='ink'), color=color('onAccent'))], …)`.
    The override on a descendant of the tab-item follows the tab's selected state.

    There is no `customId` on a tab: the schema has none for a tab-item, and switching tabs
    raises no analytics event, so a tab switch is not something an app can read.

    Both halves are given together because the builder links them by ORDINAL POSITION — a
    `tab-content` carries no groupId and no back-reference, so the Nth panel belongs to the
    Nth tab and nothing in the document says so. Pairing them here is the only way that
    ordering cannot drift.
    """
    if custom_id is not None:
        raise TypeError('tab() takes no custom_id: a tab-item has no customId in the schema and a '
                        'tab switch raises no event. Read the selection some other way, e.g. a '
                        'per-panel button with its own action.')
    return {'_tab': True, 'label': list(label), 'content': list(content),
            'default': default, 'custom_id': None}


def tabs(tabs_, *, group_id, item_selected, width='fill', height='hug', gap=16,
         bar_fill=None, bar_gap=0, bar_padding=None, bar_corner=None, item_height=44,
         item_corner=None, content_height='hug', node_id=None, **kw):
    """A tab bar and its panels, built as the FIVE element types a real export uses.

    The tree the builder emits, and the only one the SDK renders:

        tabs
        ├── tab-bar             -- the strip
        │   └── tab-item × N    -- each carrying the shared groupId and its label
        └── tab-content-wrapper
            └── tab-content × N -- one panel per tab, matched BY POSITION

    `tab-item`s hung straight off `tabs`, skipping the other three types, pass every gate —
    and it is a shape the builder never emits, which is this repo's most expensive recurring
    class. The schema check catches it only because the schema happens to disagree with
    `tabs` for unrelated reasons.

    The screen must declare `group_id` as **`single_choice`**; the service refuses any other
    type with `wrong_tab_selectable_group_type`, and there is no `tabs` group type however
    much the name suggests one. `screen()` checks that for you.

    **`item_selected` is required.** `states: [selected]` on each `tab-item` with **no
    `propsByState`** means the state exists, the tap moves the selection, and nothing on screen
    changes. A pill that never moves. Both sources of truth carry the override: the real export
    `tests/fixtures/tabs-paywall.json` puts `fill` + `borderRadius` in
    `propsByState.selected`, and the catalog's `tabs-segmented` puts `fill` there. Pass
    the props the selected pill should carry:

        tabs([...], group_id='sections', item_selected={'fill': fill('pillOn'),
                                                        'borderRadius': radius(12)})

    Which look is design and belongs to you; that there IS one is mechanics and belongs here.

    **A segment bar whose segments are plans is still this element** -- `Monthly | Yearly`,
    `Plus | Premium`. Never product elements styled as segments: it works on a device, so nothing
    flags it, and the builder then shows the user a product list where they drew tabs. Put each
    plan in its own panel -- a `single_plan()` in its own one-member `product` group, plus a CTA
    buying that group's `selectedProduct` -- because one group shared across panels does not
    follow the tab. A rounded segmented-control track is `bar_corner` (with `bar_fill` and
    `bar_padding`). See patterns.md, "Tabs that switch plans".

    **Heights default to `hug`, and the two sources disagree, so read this before changing it.**
    The real export uses `fill` on `tabs`, the wrapper and every panel — correct there, because
    it sits on a non-scrollable screen whose chain is `fill` the whole way down. The builder's
    own insertable `tabs-segmented` template uses `hug`, which is what survives being dropped
    into an arbitrary screen: **`fill` inside a hug-height parent collapses to nothing**
    (trap 13), which is the case an authored screen usually is. `hug` works in both directions,
    so it is the default; pass `height='fill'` and `content_height='fill'` when the whole chain
    above is `fill` and you want the panel to take the remaining space.

    `layout.clipContent` is set on the `tabs` element because both sources set it — without it
    a panel's content draws outside the switcher's box.
    """
    entries = [t for t in tabs_]
    if len(entries) < 2:
        raise ValueError(f'tabs() needs at least 2 tab()s, got {len(entries)}')
    if not (isinstance(group_id, str) and group_id):
        raise ValueError(f'tabs() needs a non-empty group_id, got {group_id!r} — the service '
                         f'refuses an empty one with mixed_tab_group_ids')
    bad = [t for t in entries if not (isinstance(t, dict) and t.get('_tab'))]
    if bad:
        raise ValueError(
            f'tabs() takes tab(label, content) entries, got {len(bad)} other value(s). A stack '
            f'carrying a groupId is NOT a group member — it never receives the selected state '
            f'and tapping it does nothing.')
    if sum(1 for t in entries if t['default']) > 1:
        raise ValueError('tabs() got more than one default tab')
    if not (isinstance(item_selected, dict) and item_selected):
        raise ValueError(
            'tabs() needs item_selected — the props the pill carries while its tab is selected. '
            'Without it the tab-item declares the state and overrides nothing, so tapping moves '
            'the selection and NOTHING ON SCREEN CHANGES. Both the real export and the catalog '
            "template put a fill there, e.g. item_selected={'fill': fill('pillOn')}.")

    items, panels = [], []
    for t in entries:
        it = stack(t['label'], width='fill', height='fixed', fixed_h=item_height,
                   direction='horizontal', align_h='center', align_v='center',
                   corner=item_corner)
        it['type'] = 'tab-item'
        it['props'].update({'groupId': group_id, 'default': t['default']})
        if t['custom_id'] is not None:
            it['props']['customId'] = t['custom_id']
        on_selected(it, **item_selected)      # declares states AND the override, together
        items.append(it)
        panel = stack(t['content'], width='fill', height=content_height, gap=gap)
        panel['type'] = 'tab-content'
        panels.append(panel)

    bar = stack(items, width='fill', height='hug', direction='horizontal', gap=bar_gap,
                align_h='center', align_v='center', fill_=bar_fill, padding=bar_padding,
                corner=bar_corner)
    bar['type'] = 'tab-bar'
    wrapper = stack(panels, width='fill', height=content_height)
    wrapper['type'] = 'tab-content-wrapper'
    # The real export's wrapper carries {width, height, position} and no `layout`; the schema
    # refuses one there, so an agent building from this helper had to strip it by hand.
    wrapper['props'].pop('layout', None)

    lay = layout('vertical', gap, 'start', 'start')
    lay['clipContent'] = True                # both sources set it; without it panels bleed out
    props = {'width': size(width), 'height': size(height),
             'layout': lay, 'position': relative()}
    return _node('tabs', props, children=[bar, wrapper], node_id=node_id, **kw)


PURCHASE_RESULTS = ('success', 'fail', 'userCanceled', 'pending')
RESTORE_RESULTS = ('success', 'fail')
PERMISSION_RESULTS = ('granted', 'denied', 'response')
# The Adapty SDK permission kinds the action takes; publish refuses another.
PERMISSION_KINDS = ('push', 'camera', 'microphone', 'location_when_use', 'location_always',
                    'location_full_accuracy', 'photos', 'contacts', 'tracking', 'calendar',
                    'bluetooth', 'motion', 'reminders', 'speech', 'media_library', 'local_network',
                    'focus_status', 'homekit', 'health', 'siri', 'music')
# Each opens a system sheet and runs its `onResult` on the answer; publish treats the three alike.
STORE_ACTIONS = ('purchase', 'restorePurchases', 'requestPermission')


def _store_actions_in(obj):
    """Every purchase, restore or permission request inside `obj`, a conditional's branches
    included."""
    if isinstance(obj, dict):
        if obj.get('type') in STORE_ACTIONS:
            yield obj
        for v in obj.values():
            yield from _store_actions_in(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _store_actions_in(v)


LEAVING_ACTIONS = ('navigate', 'navigateNext', 'navigateBack', 'closeFlow')


def _branches(action):
    """A conditional's branch action lists."""
    payload = action.get('payload') or {}
    bodies = [c[1] for c in payload.get('cases') or [] if isinstance(c, list) and len(c) == 2]
    bodies.append(payload.get('default'))
    for body in bodies:
        body = body.get('value') if isinstance(body, dict) and body.get('type') == 'const' else body
        if isinstance(body, dict):
            body = [body]
        if isinstance(body, list):
            yield body


def _starts_store_operation(action):
    if action.get('type') == 'purchase':
        return (action.get('payload') or {}).get('type') != 'web'
    if action.get('type') in ('restorePurchases', 'requestPermission'):
        return True
    return action.get('type') == 'conditional' and any(
        _starts_store_operation(a) for body in _branches(action) for a in body
        if isinstance(a, dict))


def _leaves(action):
    if action.get('type') in LEAVING_ACTIONS:
        return True
    return action.get('type') == 'conditional' and any(
        _leaves(a) for body in _branches(action) for a in body if isinstance(a, dict))


def _leaves_before_result(actions):
    """The first action that leaves the screen after a store operation or a permission request
    in the same list."""
    started = False
    for a in actions:
        if not isinstance(a, dict):
            continue
        if started and _leaves(a):
            return f'{a.get("type")} {a.get("id")!r}'
        started = started or _starts_store_operation(a)
    return None


def _outcomes(action_id, results, lists, what):
    """`payload.onResult`: one action list per result, run once the store or the app answers.

    A result left out, or given an empty list, runs nothing: the user stays on the screen and can
    tap again. Each nested action gets its own id, `<action_id>_<result>` (with `_<n>` from the
    second on), because the builder pairs a nested action's texts by id within its list.
    """
    out = {}
    for result, actions in lists.items():
        if actions is None:
            continue
        if result not in results:
            raise ValueError(f'{what}: {result!r} is not a result it reports; '
                             f'the results are {results}')
        acts = [actions] if isinstance(actions, dict) else list(actions)
        for a in acts:
            if not (isinstance(a, dict) and isinstance(a.get('type'), str)):
                raise TypeError(f'{what} {result} must contain actions, got {a!r}')
        if any(True for _ in _store_actions_in(acts)):
            raise ValueError(f'{what} {result}: an outcome cannot start a purchase, a restore or '
                             f'a permission request (the builder disables it, publish warns '
                             f'nested_store_operation). Put the second one on its own screen '
                             f'with its own button, and navigate there.')
        out[result] = [dict(a, id=f'{action_id}_{result}' + (f'_{i + 1}' if i else ''))
                       for i, a in enumerate(acts)]
    return out


def purchase(group_id, action_id='act_buy', *, on_success=None, on_fail=None, on_cancel=None,
             on_pending=None):
    """Buy the group's selection, never a hardcoded product.

    `on_success`, `on_fail`, `on_cancel` and `on_pending` are what runs once the store answers: an
    action or a list of actions, typically `navigate('scr_thanks')`. Left out, that result keeps the
    user on the paywall. Never put a `navigate` next to the purchase in the same list instead: it
    fires on the tap, before the store answers (trap 16).
    """
    payload = {'product': {'type': 'var', 'variableId': f'{group_id}.selectedProduct'}}
    on_result = _outcomes(action_id, PURCHASE_RESULTS,
                          {'success': on_success, 'fail': on_fail, 'userCanceled': on_cancel,
                           'pending': on_pending}, 'purchase()')
    if on_result:
        payload['onResult'] = on_result
    return {'id': action_id, 'type': 'purchase', 'payload': payload}


# Each transition as Flow Builder starts it when an author picks it.
SCREEN_TRANSITIONS = {
    'none': {'type': 'none'},
    'push': {'type': 'push', 'direction': 'left', 'easing': 'ease-out',
             'duration': 350, 'delay': 0},
    'slideIn': {'type': 'slideIn', 'direction': 'up', 'easing': 'ease-out',
                'duration': 350, 'delay': 0},
    'slideOut': {'type': 'slideOut', 'direction': 'down', 'easing': 'ease-out',
                 'duration': 400, 'delay': 0},
    'fadeThrough': {'type': 'fadeThrough', 'easing': 'ease-in-out',
                    'duration': 300, 'delay': 0},
}
TRANSITION_DIRECTIONS = ('left', 'right', 'up', 'down')
TRANSITION_EASINGS = ('linear', 'ease-in', 'ease-out', 'ease-in-out', 'ease-out-bounce')
TRANSITION_MAX_MS = 5000


def screen_transition(kind, *, direction=None, easing=None, duration=None, delay=None):
    """`payload.transition` of a `navigate`: `kind` at its builder defaults, plus any overrides.

    Guarded here because `flows config validate` passes a malformed transition and the device
    then plays the default push, so a wrong value is silent everywhere but this helper and
    `verify-config.py`. `direction` is the way the moving screen travels: `left` moves it from
    the right edge to the left. `duration` and `delay` are whole ms, 0-5000.
    """
    if kind not in SCREEN_TRANSITIONS:
        raise ValueError(f'screen_transition({kind!r}): the kinds are '
                         f'{sorted(SCREEN_TRANSITIONS)}')
    out = dict(SCREEN_TRANSITIONS[kind])
    given = {'direction': direction, 'easing': easing, 'duration': duration, 'delay': delay}
    for key, value in given.items():
        if value is None:
            continue
        if key not in out:
            raise ValueError(f'screen_transition({kind!r}) takes no {key}')
        out[key] = value
    if 'direction' in out and out['direction'] not in TRANSITION_DIRECTIONS:
        raise ValueError(f'direction {out["direction"]!r}: use one of {TRANSITION_DIRECTIONS}')
    if 'easing' in out and out['easing'] not in TRANSITION_EASINGS:
        raise ValueError(f'easing {out["easing"]!r}: use one of {TRANSITION_EASINGS}')
    for key in ('duration', 'delay'):
        if key in out and (type(out[key]) is not int
                           or not 0 <= out[key] <= TRANSITION_MAX_MS):
            raise ValueError(f'{key} {out[key]!r}: whole ms, 0-{TRANSITION_MAX_MS}')
    return out


def navigate(screen_id, action_id='act_nav', transition=None):
    """Payload shape verified against two real exports: `{"type": "screen", "screen": "<id>"}`.

    NOT `{"screenId": …}`, which is the obvious guess and what this helper shipped with for one
    commit. The config API accepts either without complaint, so the wrong one is silent.

    `transition` is a kind (`'slideIn'`) or a `screen_transition()` result. Left out, the screen
    arrives with the default push: from the right, ease-in-out, 300 ms.
    """
    payload = {'type': 'screen', 'screen': screen_id}
    if transition is not None:
        if isinstance(transition, dict):
            kind = transition.get('type')
            transition = screen_transition(
                kind, **{k: v for k, v in transition.items() if k != 'type'})
        else:
            transition = screen_transition(transition)
        payload['transition'] = transition
    return {'id': action_id, 'type': 'navigate', 'payload': payload}


def close(action_id='act_close'):
    return {'id': action_id, 'type': 'closeFlow'}


def _element_targets(element_ids, what):
    """The `elements` list of a show/hide payload: element ids, or nodes built here."""
    if isinstance(element_ids, (str, dict)):
        raise TypeError(
            f'{what}() takes a LIST of element ids, got {element_ids!r}. The payload is '
            f'`{{"elements": [...]}}` even for one element -- a single `element` id passes '
            f'`flows config validate` and is refused by the schema. Write '
            f"{what}(['el_sheet']).")
    out = []
    for i, target in enumerate(element_ids):
        if isinstance(target, dict):
            target = target.get('id')
        if not (isinstance(target, str) and target):
            raise ValueError(f'{what}() target {i} is not an element id or a node built here: '
                             f'{target!r}')
        out.append(target)
    if not out:
        raise ValueError(f'{what}() needs at least one element id; an empty list does nothing')
    return out


# How an element appears or leaves on a Show / Hide, as Flow Builder starts each one.
ELEMENT_ANIMATIONS = {
    'none': {'type': 'none', 'duration': 300, 'delay': 0, 'easing': 'ease-out'},
    'fade': {'type': 'fade', 'duration': 300, 'delay': 0, 'easing': 'ease-out'},
    'rise': {'type': 'rise', 'duration': 300, 'delay': 0, 'easing': 'ease-out', 'distance': 32},
    'pop': {'type': 'pop', 'duration': 300, 'delay': 0, 'easing': 'ease-out', 'scale': 0.8},
}
ELEMENT_EASINGS = ('linear', 'ease-in', 'ease-out', 'ease-in-out')
ELEMENT_ANIMATION_MAX_MS = 60000


def element_animation(kind, *, duration=None, delay=None, easing=None, distance=None, scale=None):
    """`payload.animation` of a Show / Hide: `kind` at its builder defaults, plus any overrides.

    `fade` changes opacity, `rise` also moves the element up from `distance` pt below its
    place (down on a hide), `pop` also scales it from `scale` (0.1 to 0.99). `none` shows or
    hides at once; it still carries `duration` and `easing`, which the schema requires on every
    kind and the device ignores on `none`. `duration` and `delay` are whole ms, 0-60000; a
    `duration` of 0 is no motion; `distance` is 1-200 pt. Guarded here because `flows config
    validate` refuses a malformed one, and the transformer with `invalid_action_payload`.

    A `delay` needs motion: `none`, or a `duration` of 0, with a delay compiles to an element
    with an empty `event_handlers` list, which the publish check refuses as
    `output_schema_violation`. An element that appears after a wait is
    `element_animation('fade', delay=...)`.
    """
    if kind not in ELEMENT_ANIMATIONS:
        raise ValueError(f'element_animation({kind!r}): the kinds are {sorted(ELEMENT_ANIMATIONS)}')
    out = dict(ELEMENT_ANIMATIONS[kind])
    given = {'duration': duration, 'delay': delay, 'easing': easing, 'distance': distance,
             'scale': scale}
    for key, value in given.items():
        if value is None:
            continue
        if key not in out:
            raise ValueError(f'element_animation({kind!r}) takes no {key}')
        out[key] = value
    for key in ('duration', 'delay'):
        if key in out and (type(out[key]) is not int
                           or not 0 <= out[key] <= ELEMENT_ANIMATION_MAX_MS):
            raise ValueError(f'{key} {out[key]!r}: whole ms, 0-{ELEMENT_ANIMATION_MAX_MS}')
    if out['delay'] and (kind == 'none' or out['duration'] == 0):
        raise ValueError(
            f'element_animation({kind!r}, delay={out["delay"]}) with no motion fails the publish '
            f'check (output_schema_violation: event_handlers must not have fewer than 1 items). '
            f"For an element that appears after a wait, use "
            f"element_animation('fade', delay={out['delay']})")
    if 'easing' in out and out['easing'] not in ELEMENT_EASINGS:
        raise ValueError(f'easing {out["easing"]!r}: use one of {ELEMENT_EASINGS}')
    if 'distance' in out and (isinstance(out['distance'], bool)
                              or not isinstance(out['distance'], (int, float))
                              or not 1 <= out['distance'] <= 200):
        raise ValueError(f'distance {out["distance"]!r}: a number of pt, 1-200')
    if 'scale' in out and (isinstance(out['scale'], bool)
                           or not isinstance(out['scale'], (int, float))
                           or not 0.1 <= out['scale'] <= 0.99):
        raise ValueError(f'scale {out["scale"]!r}: from 0.1 to 0.99')
    return out


def _with_animation(payload, animation):
    if animation is not None:
        if isinstance(animation, dict):
            animation = element_animation(
                animation.get('type'), **{k: v for k, v in animation.items() if k != 'type'})
        else:
            animation = element_animation(animation)
        payload['animation'] = animation
    return payload


def show_elements(element_ids, action_id='act_show', animation=None):
    """`showElement`: make hidden elements of this screen visible -- a bottom sheet, a hint.

    `element_ids` is a list of element ids, or of the nodes themselves, and the target starts
    with `visibility=hidden()`. The payload is `{"elements": [...]}`, a LIST even for one
    element: the schema requires that shape, and `flows config validate` also accepts a single
    `element` id, so the wrong one passes the check you would run. A bare string is refused.

    `animation` is a kind (`'fade'`) or an `element_animation()` result; left out, the element
    appears at once. It plays only on a target on this same screen, outside a component, and
    without a conditional visibility: anywhere else the element appears at once.

    `config()` refuses a target the document does not contain. The render never runs the tap,
    so whether it fires is a device check (patterns.md, the bottom sheet).
    """
    return {'id': action_id, 'type': 'showElement',
            'payload': _with_animation(
                {'elements': _element_targets(element_ids, 'show_elements')}, animation)}


def hide_elements(element_ids, action_id='act_hide', animation=None):
    """`hideElement`, the inverse of `show_elements()`: same list payload, same refusals, same
    `animation`. Hiding collapses the space the element took (trap 14); with an `animation` it
    collapses only when the motion ends, on iOS up to a second late, so the content below jumps."""
    return {'id': action_id, 'type': 'hideElement',
            'payload': _with_animation(
                {'elements': _element_targets(element_ids, 'hide_elements')}, animation)}


# --- an element's own looping animation (`props.animation`) --------------------------------
# What Flow Builder's Animation panel starts each type with. Every type also takes the four
# timing keys: `duration` (one burst, ms), `delayBetweenLoops` (rest after it, ms),
# `showAfterDelay` (wait before the first, ms) and `easing`. It starts when the screen appears
# and loops for as long as it is on screen.
LOOP_ANIMATIONS = {
    'pulse': {'scaleAmount': 2, 'duration': 1500, 'delayBetweenLoops': 300,
              'easing': 'cubic-bezier(.75, 0, 0, 1)'},
    'wave-fill': {'scaleAmount': 20, 'waveSize': 8, 'waveColor': '#9751F2', 'duration': 1000,
                  'delayBetweenLoops': 1000, 'easing': 'ease-in'},
    'wave-outline': {'scaleAmount': 20, 'waveSize': 8, 'waveColor': '#9751F2', 'duration': 1000,
                     'delayBetweenLoops': 1000, 'easing': 'ease-in'},
    'glow': {'glowColor': '#9751F2', 'glowSize': 16, 'duration': 1500, 'delayBetweenLoops': 500,
             'easing': 'ease-in-out'},
    'shake': {'distance': 6, 'duration': 500, 'delayBetweenLoops': 2500, 'easing': 'ease-in-out'},
    'wiggle': {'angle': 4, 'duration': 500, 'delayBetweenLoops': 2500, 'easing': 'ease-in-out'},
    'bounce': {'distance': 8, 'duration': 600, 'delayBetweenLoops': 1400, 'easing': 'ease-out'},
    'breathe': {'fadeAmount': 30, 'duration': 2000, 'delayBetweenLoops': 0,
                'easing': 'ease-in-out'},
    'color-shift': {'shiftColor': '#9751F2', 'duration': 2000, 'delayBetweenLoops': 0,
                    'easing': 'ease-in-out'},
    'border-flash': {'flashColor': '#9751F2', 'flashWidth': 3, 'duration': 1000,
                     'delayBetweenLoops': 1000, 'easing': 'ease-in-out'},
    'shimmer': {'shimmerColor': '#FFFFFF', 'shimmerSize': 30, 'shimmerAngle': 135,
                'duration': 1200, 'delayBetweenLoops': 1800, 'easing': 'ease-in-out'},
}
LOOP_EASINGS = ('linear', 'ease-in', 'ease-out', 'ease-in-out', 'ease-out-elastic',
                'ease-out-bounce')
_LOOP_COLORS = ('waveColor', 'glowColor', 'shiftColor', 'flashColor', 'shimmerColor')
_LOOP_PERCENTS = ('fadeAmount', 'shimmerSize')
_CUBIC_BEZIER = re.compile(r'^cubic-bezier\(-?(?:\d+\.?\d*|\.\d+)(?:, -?(?:\d+\.?\d*|\.\d+)){3}\)$')


def loop_animation(kind, **overrides):
    """An element's own `props.animation`: `kind` at Flow Builder's defaults, plus overrides.

    Set it with `animate(node, ...)`, which also refuses the layouts the device skips. Keys are
    the builder's own (`scaleAmount`, `waveColor`, `delayBetweenLoops`, ...); a colour is a
    `#RRGGBB` string, `hex_color(...)` or `color(theme_id)`. `pulseScaleAmount` on a wave also
    pulses the element by that %. Not the Show / Hide `payload.animation`: that is
    `element_animation()`, played once.
    """
    if kind not in LOOP_ANIMATIONS:
        raise ValueError(f'loop_animation({kind!r}): the kinds are {sorted(LOOP_ANIMATIONS)}')
    out = {'type': kind, **LOOP_ANIMATIONS[kind], 'showAfterDelay': 0}
    allowed = set(out) - {'type'} | ({'pulseScaleAmount'} if kind.startswith('wave') else set())
    for key, value in overrides.items():
        if key not in allowed:
            raise ValueError(f'loop_animation({kind!r}) takes no {key}; it takes {sorted(allowed)}')
        out[key] = value
    for key, value in out.items():
        if key == 'type':
            continue
        if key in _LOOP_COLORS:
            if isinstance(value, str):
                if not re.fullmatch(r'#[0-9A-Fa-f]{6}', value):
                    raise ValueError(f'{key} {value!r}: write #RRGGBB, or pass hex_color()/color()')
                out[key] = hex_color(value)
            elif not (isinstance(value, dict) and value.get('type') in ('hex', 'color-style')):
                raise TypeError(f'{key} wants #RRGGBB, hex_color() or color(), not {value!r}')
        elif key == 'easing':
            if value not in LOOP_EASINGS and not (isinstance(value, str)
                                                   and _CUBIC_BEZIER.match(value)):
                raise ValueError(f'easing {value!r}: one of {LOOP_EASINGS} or a cubic-bezier(...)')
        elif isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f'{key} wants a number, not {value!r}')
        elif key == 'shimmerAngle':
            continue
        elif value < 0 or (key in _LOOP_PERCENTS and value > 100):
            raise ValueError(f'{key} {value!r}: '
                             + ('0-100 %' if key in _LOOP_PERCENTS else 'not below 0'))
    return out


def _solid_fill(fill):
    """The one colour of a fill made of exactly one colour layer, else None."""
    layers = fill if isinstance(fill, list) else [fill] if isinstance(fill, dict) else []
    if len(layers) != 1 or not isinstance(layers[0], dict):
        return None
    layer = layers[0]
    if 'hex' in layer:
        return layer
    return layer.get('color') if layer.get('type') == 'color' else None


def _solid_side(v):
    """One appearance's single colour as `#RRGGBBAA`: None when absent or unreadable, False when
    it is not one colour. A `{hex, opacity}` value and a one-layer solid stack both count."""
    if v is None:
        return None
    if isinstance(v, list):
        if not (len(v) == 1 and isinstance(v[0], dict) and v[0].get('type') == 'color'
                and isinstance(v[0].get('color'), dict) and v[0]['color'].get('type') == 'hex'):
            return False
        v = v[0]['color']
    if not (isinstance(v, dict) and isinstance(v.get('hex'), str)):
        return False
    s = v['hex'].strip().lstrip('#')
    if len(s) == 3:
        s = ''.join(c * 2 for c in s)
    if len(s) not in (6, 8) or not re.fullmatch(r'[0-9A-Fa-f]+', s):
        return None
    a = int(s[6:8], 16) if len(s) == 8 else 255
    op = v.get('opacity')
    op = 100 if not isinstance(op, (int, float)) or isinstance(op, bool) else min(max(op, 0), 100)
    return '#' + s[:6].upper() + '%02X' % round(a * op / 100)


def theme_color_hexes(entry):
    """(light, dark) `#RRGGBBAA` of a `theme.colors[]` entry that is one solid colour in both
    appearances, else None: the transform service's rule for a gradient stop or a shimmer. An
    absent or unreadable side takes the other side's colour."""
    out = []
    for own, other in (('light', 'dark'), ('dark', 'light')):
        got = _solid_side(entry.get(own))
        got = _solid_side(entry.get(other)) if got is None else got
        if not got:
            return None
        out.append(got)
    return tuple(out)


def theme_color_is_solid(entry):
    """True when a `theme.colors[]` entry is one solid colour, the same in light and dark mode
    once both are read as `#RRGGBBAA`. Only such a colour can start a shimmer."""
    hexes = theme_color_hexes(entry)
    return hexes is not None and hexes[0] == hexes[1]


def animate(node, animation, *, theme=None):
    """Put a `loop_animation()` (or a kind, at its defaults) on `node` as `props.animation`.

    Refuses what publishes but never plays on the device: a wave on an element without a fixed
    width AND height, or with a margin; a colour shift on a gradient, image or layered fill; a
    shimmer on anything but one solid colour, or (with `theme`, the config's `theme`) whose fill
    or `shimmerColor` is a theme colour that is not one solid colour, the same in light and dark.
    One element carries one animation.
    """
    if isinstance(animation, str):
        animation = loop_animation(animation)
    elif isinstance(animation, dict):
        animation = loop_animation(animation.get('type'),
                                   **{k: v for k, v in animation.items() if k != 'type'})
    props = node.setdefault('props', {})
    kind = animation['type']
    if kind.startswith('wave'):
        sizes = [(props.get(k) or {}).get('type') for k in ('width', 'height')]
        margin = props.get('margin') or {}
        if sizes != ['fixed', 'fixed'] or any(v for v in margin.values()
                                              if isinstance(v, (int, float))):
            raise ValueError(
                f'{kind} on {node.get("id")}: a wave plays only around a fixed width AND height '
                f'with no margin (this one is {sizes[0]} x {sizes[1]}). Elsewhere it publishes '
                f'and never shows. Give the element fixed sizes, or pick glow or pulse')
    if kind in ('color-shift', 'shimmer'):
        fill = props.get('fill')
        solid = _solid_fill(fill)
        if solid is None and (kind == 'shimmer' or fill not in (None, [])):
            raise ValueError(
                f'{kind} on {node.get("id")} needs one solid colour fill'
                + (' (or no fill)' if kind == 'color-shift' else '')
                + ': on a gradient, image or layered fill it publishes and never plays')
        for what, col in (('fill', solid), ('shimmerColor', animation.get('shimmerColor'))):
            if not (kind == 'shimmer' and theme is not None and isinstance(col, dict)
                    and col.get('type') == 'color-style'):
                continue
            entry = next((c for c in theme.get('colors') or []
                          if c.get('id') == col.get('colorId')), None)
            if entry and not theme_color_is_solid(entry):
                raise ValueError(
                    f'shimmer on {node.get("id")}: its {what} is the theme colour '
                    f'{col.get("colorId")!r}, which is not one solid colour that is the same '
                    f'in light and dark mode, so the shimmer is skipped. Use a hex colour, or '
                    f'pick another effect')
    props['animation'] = animation
    return node


# --- the rest of the action vocabulary ----------------------------------------------------
# `invalid_action_payload` is one of the transformer's most common refusals, and it is one code
# covering sixteen distinct required-field checks. This section exposes the rest of the action
# vocabulary, `openUrl` included, which store compliance requires on every paywall (terms and privacy):
# an author reaches for what the helper exposes, and what is not exposed gets hand-written
# into a 422.
#
# Every required field below is the transform service's own, read off its error messages in
# the transformer's source rather than inferred from the schema — the schema is looser than the
# service in each case.


def restore(action_id='act_restore', *, on_success=None, on_fail=None):
    """`restorePurchases`. A paywall without it is rejected by both stores, so this is a
    compliance element, not a nicety.

    With no outcomes it takes no payload. `on_success` runs when the restore finished without an
    error, which does not mean the user has access: route it to a screen that reads fine either
    way, or leave it out. `on_fail` runs when the restore failed.
    """
    on_result = _outcomes(action_id, RESTORE_RESULTS,
                          {'success': on_success, 'fail': on_fail}, 'restore()')
    if on_result:
        return {'id': action_id, 'type': 'restorePurchases', 'payload': {'onResult': on_result}}
    return {'id': action_id, 'type': 'restorePurchases'}


_RESPONSE_DEFAULT = object()


def request_permission(action_id='act_permission', *, on_response=_RESPONSE_DEFAULT,
                       on_granted=None, on_denied=None, permission='push'):
    """`requestPermission`: ask the app to request a system permission (trap 28).

    The SDK shows no dialog: the app's code does, and answers the flow. `on_granted` runs when
    the user allowed, `on_denied` when the app answers with a denial status, and `on_response`
    on any other answer and in place of a missing `on_granted` or `on_denied`; it defaults to
    `navigate_next()`, as a new action in Flow Builder does. `on_response=None` with no other
    list makes a bare request: the user stays on the screen after answering, and the flow asks
    again on every tap and every appearance. Use it on a button's tap (`actions=[...]`) or in
    `on_appear()`, the two triggers the builder offers it on.
    """
    if permission not in PERMISSION_KINDS:
        raise ValueError(f'request_permission(permission={permission!r}): the action asks for '
                         f'one of {PERMISSION_KINDS} (publish refuses another with '
                         f'invalid_action_payload)')
    if on_response is _RESPONSE_DEFAULT:
        on_response = navigate_next()
    if (on_granted is not None or on_denied is not None) and on_response is None:
        raise ValueError('request_permission(): give on_response too. It runs on every answer '
                         'that is not granted or a reported denial; without it the user stays '
                         'on the screen (trap 28)')
    payload = {'permission': permission}
    on_result = _outcomes(action_id, PERMISSION_RESULTS,
                          {'granted': on_granted, 'denied': on_denied, 'response': on_response},
                          'request_permission()')
    if on_result:
        payload['onResult'] = on_result
    return {'id': action_id, 'type': 'requestPermission', 'payload': payload}


def open_url(url, *, external=None, action_id='act_url'):
    """`openUrl`. The service requires a non-empty `payload.url`.

    A `mailto:` URL crashes iOS unless it opens in the external browser — pass
    `external=True` for one.
    """
    if not (isinstance(url, str) and url):
        raise ValueError(
            f'open_url() needs a non-empty url, got {url!r} — the transform service refuses an '
            f'empty one with invalid_action_payload at .payload.url')
    payload = {'url': url}
    if external is not None:
        payload['external'] = external
    return {'id': action_id, 'type': 'openUrl', 'payload': payload}


def select_product(element_id, action_id='act_select'):
    """`selectProduct`. The service requires `payload.element` — the id of the product
    element to select, NOT a product id and NOT a group id."""
    if not (isinstance(element_id, str) and element_id):
        raise ValueError(
            f'select_product() needs the target ELEMENT id, got {element_id!r} '
            f'(invalid_action_payload at .payload.element)')
    return {'id': action_id, 'type': 'selectProduct', 'payload': {'element': element_id}}


def set_variable(assignments, action_id='act_set'):
    """`setVariable`. The payload is an ARRAY of assignments, each `left` naming a variable.

    `assignments` is a sequence of `(variable_id, value)` pairs. This is the one place an
    `assign` expression is legal — it is refused inside a condition, where it has no case in
    the service's walker.
    """
    pairs = list(assignments)
    if not pairs:
        raise ValueError('set_variable() needs at least one (variable_id, value) pair — the '
                         'service refuses a non-array payload with invalid_action_payload')
    payload = []
    for i, pair in enumerate(pairs):
        if not (isinstance(pair, (tuple, list)) and len(pair) == 2):
            raise TypeError(f'set_variable() assignment {i} must be a (variable_id, value) '
                            f'pair, got {pair!r}')
        vid, value = pair
        if not (isinstance(vid, str) and vid):
            raise ValueError(f'set_variable() assignment {i} has no target variable id '
                             f'(invalid_action_payload at .payload[{i}].left.variableId)')
        payload.append({'type': 'assign', 'left': ref(vid), 'right': _as_expr(
            value, f'set_variable() assignment {i} value')})
    return {'id': action_id, 'type': 'setVariable', 'payload': payload}


def custom_action(custom_id, action_id='act_custom', *, arguments=None):
    """`custom`. The service requires `payload.id` — the handle your app code switches on.

    `arguments` are the values a supported SDK gives the app with the id. Older SDKs give the id
    only. Pass a dict or a list of `(key, value)` pairs. A value is a variable (an `app_value()`
    entry, a `ref()`, or `ref('<inputCustomId>.value')` for what the user typed) or a String,
    finite Number or Boolean constant. A variable with no value reaches the app as null. Keys
    are sent as written. Empty, padded and repeated keys are refused here and at publish
    (invalid_action_payload).
    """
    if not (isinstance(custom_id, str) and custom_id):
        raise ValueError(f'custom_action() needs a non-empty payload id, got {custom_id!r} '
                         f'(invalid_action_payload at .payload.id)')
    if custom_id == localization.RESERVED_CUSTOM_ACTION_ID:
        raise ValueError(f'custom_action() id {custom_id!r} is reserved: a flow with "Send screen '
                         f'shown events" on sends it on each screen show, with the screen name. '
                         f'Choose another id')
    payload = {'id': custom_id}
    if arguments is not None:
        pairs = list(arguments.items()) if isinstance(arguments, dict) else list(arguments)
        rows, seen = [], set()
        for i, pair in enumerate(pairs):
            if not (isinstance(pair, (tuple, list)) and len(pair) == 2):
                raise TypeError(f'custom_action() argument {i} must be a (key, value) pair, '
                                f'got {pair!r}')
            key, value = pair
            issue = argument_key_issue(key) or ('repeated' if key in seen else None)
            if issue:
                raise ValueError(f'custom_action() argument key {key!r} is {issue} '
                                 f'(invalid_action_payload at .payload.arguments[{i}].key): the '
                                 f'app reads the key exactly as written')
            seen.add(key)
            if isinstance(value, dict) and value.get('type') == 'var':
                val = {'type': 'var', 'variableId': value.get('variableId')}
            elif isinstance(value, dict) and isinstance(value.get('id'), str) and value.get('valueType'):
                val = {'type': 'var', 'variableId': value['id']}
            elif isinstance(value, (str, bool)) or (
                isinstance(value, (int, float)) and abs(value) <= sys.float_info.max
            ):
                val = {'type': 'const', 'value': value}
            else:
                raise TypeError(f'custom_action() argument {key!r}: the value is a variable '
                                f'(app_value() entry or ref()) or a String, finite Number or '
                                f'Boolean constant, got {value!r}')
            if val['type'] == 'var' and not (isinstance(val['variableId'], str) and val['variableId']):
                raise ValueError(f'custom_action() argument {key!r} names no variable')
            rows.append({'key': key, 'value': val})
        payload['arguments'] = rows
    return {'id': action_id, 'type': 'custom', 'payload': payload}


def alert(*, title=None, message=None, action_id='act_alert'):
    """`alert`. The service requires a title OR a message — an alert with neither is refused."""
    if not title and not message:
        raise ValueError('alert() needs a title or a message (invalid_action_payload: "Alert '
                         'action requires a title or message value")')
    payload = {}
    if title is not None:
        payload['title'] = title
    if message is not None:
        payload['message'] = message
    return {'id': action_id, 'type': 'alert', 'payload': payload}


def auto_advance(screen_id, after_ms, *, transition='push', action_id='act_auto'):
    """The `navigate` of a screen that moves on by itself: pass it to `on_appear()`.

    It is a `navigate` whose transition `delay` is the wait, run from the screen's On Appear.
    The screen stays live while it waits: a tap that navigates, Back, or anything that opens
    over the screen (a purchase, a restore, an alert, a link, a bottom sheet, a picker, close)
    cancels the wait. Closing what opened does not restart it; only coming back to the screen
    waits again. The wait may end up to a
    second late. On a tap the same `delay` only holds the transition while taps do nothing.

    `after_ms` is whole ms, 1-5000. Over 5000 the transition is unreadable and the screen moves
    on AT ONCE, and `none` carries no delay, so both raise here: a longer wait is a `timer()`
    with its digits inside it.
    """
    if type(after_ms) is not int or not 0 < after_ms <= TRANSITION_MAX_MS:
        raise ValueError(
            f'auto_advance({screen_id!r}, {after_ms!r}): whole ms, 1-{TRANSITION_MAX_MS}. Over '
            f'{TRANSITION_MAX_MS} the screen moves on at once; a longer wait is a timer() with '
            f'its digits inside it')
    if isinstance(transition, dict):
        kind = transition.get('type')
        rest = {k: v for k, v in transition.items() if k not in ('type', 'delay')}
    else:
        kind, rest = transition, {}
    if kind == 'none':
        raise ValueError(
            "auto_advance(transition='none'): `none` has no delay, so the screen moves on at "
            "once. Pick an animated kind: push, slideIn, slideOut or fadeThrough")
    return {'id': action_id, 'type': 'navigate',
            'payload': {'type': 'screen', 'screen': screen_id,
                        'transition': screen_transition(kind, delay=after_ms, **rest)}}


def on_appear(*actions):
    """The screen's On Appear: pass the result to `screen(..., on_appear=...)`.

    Each action runs every time the screen appears: `auto_advance()` to move on by itself,
    `show_elements(..., animation=...)` with a `delay` to reveal an element after a wait. A
    delayed reveal waits once per run of the flow: Back to the screen before the wait ends waits
    for the rest, and after it the element is already there, with no animation.
    """
    if not actions:
        raise ValueError('on_appear() needs at least one action')
    return {'trigger': 'screen-appear', 'actions': list(actions)}


def navigate_back(action_id='act_back'):
    return {'id': action_id, 'type': 'navigateBack'}


def navigate_next(action_id='act_next'):
    """`navigateNext` resolves against the flow's screen ORDER, so it is refused on a screen
    the order does not contain. It also makes the graph implicit and order-dependent: an
    explicit `navigate(screen_id)` is preferred wherever the target is known.
    """
    return {'id': action_id, 'type': 'navigateNext'}


def conditional_action(cases, *, default=(), action_id='act_cond'):
    """`conditional`. Branch between action lists on a predicate.

    `cases` is a sequence of `(predicate, [actions])`; `default` is the fallback action list.
    The service requires an object payload carrying a `cases` ARRAY whose entries are
    `[predicate, value]` tuples — the shape is easy to get subtly wrong by hand, and each way
    of getting it wrong is a separate `invalid_action_payload`.

    A branch that should do nothing is an empty list, which is emitted as the real export's
    own no-op (`{"type": "nothing"}`) rather than as an omitted branch.
    """
    def _branch(actions, what):
        acts = list(actions)
        for a in acts:
            if not (isinstance(a, dict) and isinstance(a.get('type'), str)):
                raise TypeError(f'conditional_action() {what} must contain actions, got {a!r}')
        return lit(acts or [{'id': '', 'type': 'nothing'}])

    entries = list(cases)
    if not entries:
        raise ValueError('conditional_action() needs at least one (predicate, actions) case — '
                         'the service refuses a payload with no cases array')
    payload_cases = []
    for i, case in enumerate(entries):
        if not (isinstance(case, (tuple, list)) and len(case) == 2):
            raise TypeError(f'conditional_action() case {i} must be a (predicate, actions) '
                            f'pair, got {case!r} — the service checks for [predicate, value] '
                            f'tuples by shape')
        predicate, actions = case
        _check_expr(predicate, f'conditional_action() case {i} predicate')
        payload_cases.append([_group(predicate), _branch(actions, f'case {i}')])
    return {'id': action_id, 'type': 'conditional',
            'payload': {'type': 'switch', 'cases': payload_cases,
                        'default': _branch(default, 'default')}}


# --- timer -------------------------------------------------------------------------------
# A countdown's digits are `token` nodes, and the token ids carry a `timer_` PREFIX:
# `timer_days`, `timer_hours`, `timer_total_hours`, `timer_minutes`, `timer_seconds`.
# `timer_hours` is the hour of the day (0-23); `timer_total_hours` is every hour left (`72` for a
# 3-day countdown), for a `72:00:00` format without days. Builder- and device-confirmed
# (the builder shows a recognised chip and renders live `23:59:59`). The bare names
# `days`/`hours`/`minutes`/`seconds` do NOT resolve: the Flow Builder paints them red `Unknown`
# and the device/preview renders the literal `%hours%`. `config validate` accepts either, so the
# wrong one is silent — which is exactly why this is a helper and not something you hand-author.
# If you lift a timer shape from anywhere, run it through here or fix the prefix by hand.

TIMER_UNITS = ('days', 'hours', 'total_hours', 'minutes', 'seconds')


def timer_digits(units=('hours', 'minutes', 'seconds'), *, sep=':', preset='h2',
                 color_id=None, align='center', width='hug', locale='en', node_id=None, **kw):
    """The digit `text` that goes INSIDE a `timer` element, as `HH:MM:SS`.

    `units` is any ordered subset of `TIMER_UNITS`; each becomes a `timer_<unit>` token, joined by
    `sep`. Never write the bare token name — see the note above. A countdown of a day or more
    shows `('days', 'hours', ...)` or `('total_hours', ...)`: `hours` alone wraps at 24.
    """
    bad = [u for u in units if u not in TIMER_UNITS]
    if bad:
        raise ValueError(f'timer units must be a subset of {TIMER_UNITS}, not {bad}')
    if 'total_hours' in units and ('days' in units or 'hours' in units):
        raise ValueError("'total_hours' already counts the days: pair it with 'minutes' and "
                         "'seconds', not with 'days' or 'hours'")
    content = []
    for i, u in enumerate(units):
        if i:
            content.append({'type': 'text', 'text': sep,
                            'attrs': {'bold': False, 'italic': False,
                                      'underline': False, 'strikethrough': False}})
        content.append({'type': 'token', 'attrs': {'token': f'timer_{u}'}})
    value = {'values': {locale: [{'type': 'paragraph', 'content': content}]},
             '_localizable': True}
    return text(value, preset=preset, color_id=color_id, align=align, width=width,
                node_id=node_id, **kw)


#: `endDate.timeZone` for "User's local time": each device ends at the set date and time on its
#: own clock. Any other value is an IANA zone name or `UTC`.
TIMER_LOCAL_TIME_ZONE = 'local'


def timer_end_date(date, time='23:59', *, time_zone):
    """The `endDate` of an `until_date` timer, checked the way publish checks it.

    `date` is `YYYY-MM-DD` and must exist on the calendar; `time` is `HH:mm` (seconds are always
    00); `time_zone` is an IANA name (`Europe/Berlin`), `UTC`, or `TIMER_LOCAL_TIME_ZONE`. There is
    no default zone: a named zone ends at one moment for every user, `local` at the set clock time
    on each device, and only the user knows which one the campaign means. A past date is valid:
    the timer shows zero from the start.
    """
    import datetime
    if not isinstance(date, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
        raise ValueError(f"timer end date is YYYY-MM-DD with a four-digit year, not {date!r}")
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        raise ValueError(f'timer end date {date!r} does not exist on the calendar; '
                         'publish refuses it') from None
    if not isinstance(time, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', time):
        raise ValueError(f"timer end time is HH:mm from 00:00 to 23:59, not {time!r}")
    if time_zone not in (TIMER_LOCAL_TIME_ZONE, 'UTC'):
        try:
            import zoneinfo
            zoneinfo.ZoneInfo(time_zone)
        except ImportError:
            pass  # Python < 3.9: publish still refuses an unknown zone
        except Exception:
            raise ValueError(
                f"timer time zone {time_zone!r} is not an IANA zone name; use one such as "
                f"'Europe/Berlin', 'UTC', or {TIMER_LOCAL_TIME_ZONE!r} for the user's local "
                'time') from None
    return {'date': date, 'time': time, 'timeZone': time_zone}


def timer(children=(), *, custom_id='offer', days=0, hours=0, minutes=0, seconds=0,
          behavior='start_at_every_appear', end_date=None, width=None, height='hug', fixed_w=None,
          fixed_h=None, fill_=None, padding=None, corner=None, align_h='center',
          align_v='center', visibility=None, position=None, actions=None, node_id=None,
          **kw):
    """A countdown `timer` element. Pass `timer_digits(...)` as one of its `children` to show the
    running digits.

    A screen that moves on after up to 5 s is `on_appear(auto_advance(...))`, and an element
    shown after a wait is `on_appear(show_elements(..., animation=...))`: neither is a timer. A
    `timer-end` action is for a visible countdown, or a screen that moves on after over 5 s.

    **A timer carrying a `timer-end` action must contain its own digits** — a `timer_digits()`
    text among its children, which may be coloured like the background to stay invisible. On a
    device, a timer whose child is a logo or a plain sentence does not fire either, and the same
    timers fire once digits are added, visible or background-coloured.

    The weaker rule — at least one child — rests on two device writes differing in nothing else:
    the childless form **does not advance**, the same timer with one child text **does**, and an
    isolating probe with two exits to different destinations confirms it. So a "purely invisible
    delay" does not fire at all — an element with nothing to lay out is one the renderer skips,
    timer included. `config preview` cannot see any of this: it never navigates for any
    reason, so both forms look identical locally and `validate` passes both.

    Raised rather than warned because the failure is silent, terminal and remote: the flow stops
    dead on that screen, and the only surface that can show it is a device.

    `duration` is `{days, hours, minutes, seconds}`; `hours` may exceed 23 (the builder accepts up
    to 999), and `hours=72` is the same countdown as `days=3`. `behavior='start_at_every_appear'`
    restarts the countdown each time the screen appears.

    **A countdown to a date** — a sale that ends at a set moment — passes
    `end_date=timer_end_date('2026-11-28', '23:59', time_zone='Europe/Berlin')` and no duration.
    That sets `behavior='until_date'`: the timer shows the time left until that moment, the same
    for every user whenever they open the screen, and zero after it. `duration` stays in the
    config and is ignored. A date countdown usually runs for days, so show `timer_days` (or
    `timer_total_hours`) in its digits.

    **A countdown of 24 hours or more shows `timer_days` or `timer_total_hours`.** `timer_hours`
    is the hour of the day, so `HH:MM:SS` built from it starts a 72-hour countdown at `00:00:00`.
    """
    if end_date is not None:
        if behavior not in ('start_at_every_appear', 'until_date'):
            raise ValueError(f"end_date makes the timer count down to a date (behavior "
                             f"'until_date'); it cannot be combined with behavior {behavior!r}")
        if days or hours or minutes or seconds:
            raise ValueError('a timer counts down either from a duration or to end_date, not '
                             'both: drop days/hours/minutes/seconds')
        behavior = 'until_date'
        end_date = timer_end_date(end_date.get('date'), end_date.get('time', '23:59'),
                                  time_zone=end_date.get('timeZone'))
    elif behavior == 'until_date':
        raise ValueError("behavior 'until_date' needs end_date=timer_end_date(...): publish "
                         'refuses an until_date timer with no end date')
    if hours > 999:
        raise ValueError(f'timer hours go up to 999 in the Flow Builder, not {hours}; '
                         'put the rest in days')
    shown = json.dumps(list(children))
    if (days * 24 + hours >= 24 and '"timer_hours"' in shown
            and '"timer_days"' not in shown and '"timer_total_hours"' not in shown):
        raise ValueError(
            'a countdown of 24 hours or more shows timer_hours without the days, so it reads as '
            'the hour of the day: a 72-hour countdown starts at 00:00:00. Use '
            "timer_digits(('total_hours', 'minutes', 'seconds')) for 72:00:00, or add 'days'.")
    def _recoloured(n):
        if not isinstance(n, dict):
            return []
        own = [n.get('id')] if n.get('type') == 'text' and any(
            isinstance(o, dict) and o.get('inlineColors')
            for o in (n.get('propsByState') or {}).values()) else []
        return own + [x for c in n.get('_children') or [] for x in _recoloured(c)]

    recoloured = [x for c in children for x in _recoloured(c)]
    if recoloured:
        raise ValueError(
            f'timer(): {", ".join(map(str, recoloured))} recolour their coloured words in a state '
            f'(inline_colors), which publishing does not do inside a timer: a text there with no '
            f'countdown digits shows empty in that state. Give a word that changes its own text() '
            f'and set its colour in the state (flow-schema.md, trap 31).')
    if actions and '"timer_' not in json.dumps(list(children)):
        raise ValueError(
            'a timer with a `timer-end` action fires on a device only when a text inside it '
            'shows its digits — a logo or plain copy as the child does not fire either, and '
            'neither `config preview` nor `flows config validate` can see it. Add '
            'timer_digits(...) to its children; to keep the delay invisible, give it the '
            "background's colour: timer_digits(('seconds',), color_id='<background>'). "
            'A screen that moves on after up to 5 s needs no timer: auto_advance(). '
            'See patterns.md -> A timer that fires an action.')
    props = {
        'customId': custom_id, 'behavior': behavior,
        'duration': {'days': days, 'hours': hours, 'minutes': minutes, 'seconds': seconds},
        **({'endDate': end_date} if end_date is not None else {}),
        'width': _width(width, fixed_w, position, default='hug'),
        'height': size('fixed', fixed_h) if fixed_h is not None else size(height),
        'layout': layout('horizontal', 0, align_h, align_v),
        'position': position or relative(),
    }
    if fill_ is not None:     props['fill'] = _check_fill(fill_, 'timer')
    if padding is not None:   props['padding'] = padding
    if corner is not None:    props['borderRadius'] = corner
    if visibility is not None: props['visibility'] = _check_visibility(visibility, 'timer')
    if actions and 'caption' not in kw:
        # The builder shows a timer with background-coloured digits as an empty frame; a
        # layer name says it is the screen's delay, not something left behind.
        kw['caption'] = 'Delay'
    node = _node('timer', props, children=list(children), node_id=node_id, **kw)
    if actions:
        # a timer's own interaction fires on `timer-end`, not `tap`
        node['interactions'] = [{'id': 'int' + node['id'][2:], 'trigger': 'timer-end',
                                 'actions': actions}]
    return node


def _slot_write(node, path, value):
    target = node
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = value


def _fill_slots(template, slots, fills, items):
    """Write through a catalog entry's declared slots, on the export-shaped template."""
    for name, value in fills.items():
        if name not in slots:
            raise KeyError(f'no slot {name!r} on this component -- it has '
                           f'{sorted(slots) or "none"}')
        slot = slots[name]
        if slot.get('kind') == 'items':
            raise TypeError(f'slot {name!r} repeats -- pass it as items=[{{...}}, ...]')
        _slot_write(template, slot['path'], value)
    if items is None:
        return template
    repeats = [s for s in slots.values() if s.get('kind') == 'items']
    if not repeats:
        raise TypeError('this component has no repeating slot, so items= means nothing')
    slot = repeats[0]
    container = template
    for step in slot['path']:
        container = container[step]
    unit_index = slot.get('item_index', 0)
    unit = container[unit_index]
    lo, hi = slot.get('min', 1), slot.get('max', len(items))
    if not lo <= len(items) <= hi:
        raise ValueError(f'this component takes {lo}-{hi} items, got {len(items)}')
    filled = []
    for values in items:
        one = copy.deepcopy(unit)
        for name, value in values.items():
            if name not in slot['item_slots']:
                raise KeyError(f'no item slot {name!r} -- it has '
                               f'{sorted(slot["item_slots"])}')
            _slot_write(one, slot['item_slots'][name]['path'], value)
        filled.append(one)
    # Every repeat is a copy of the unit, so a unit that starts selected would make EVERY card
    # the default one -- a group with three defaults, which is the dead-selected-state defect
    # arriving through the helper instead of through hand assembly.
    for position, one in enumerate(filled):
        def mark(node, first=position == 0):
            if isinstance((node.get('props') or {}).get('default'), bool):
                node['props']['default'] = first
            for child in node.get('children') or []:
                mark(child, first)
        mark(one)
    # The repeats are the TRAILING entries: anything before `item_index` is a header the
    # template keeps (a comparison table's column titles, for instance).
    container[unit_index:] = filled
    return template


# --- catalog templates -------------------------------------------------------------------

def _walk_dicts(o):
    """Every dict inside `o`, depth first."""
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk_dicts(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk_dicts(v)


def from_catalog(entry, *, group_id=None, fills=None, items=None, colors=None):
    """Turn a `component-catalog.json` entry into nodes this module can assemble.

    A catalog template is the builder's own output, so its internal wiring is already right --
    but it is written in the EXPORT shape (`children`, no ids) while everything here is written
    in the AUTHORING shape (`_children`, minted ids). So a template cannot be handed to
    `screen()` as it stands. Without this conversion a template gets retyped as a hand-built
    skeleton instead of lifted, which is where its correct wiring is lost on the way in.

        entry = json.load(open('component-catalog.json', encoding='utf-8'))['components']
        tpl   = next(c for c in entry if c['id'] == 'prod-vertical-list')['template']
        nodes = fk.from_catalog(tpl, group_id='plans')

    Mints an id for every element, and for every interaction and action the template carries --
    the shipped templates leave those `""`, which is the builder's placeholder rather than a
    value. `group_id` renames the template's own group so it matches the `selectableGroups`
    entry you declare on the screen: the catalog ships generic ids (`products`, `quiz`, `tabs`),
    so two templates of the same family on one screen would otherwise share one group and move
    together.

    Pass the whole ENTRY to fill its slots on the way through:

        fk.from_catalog(entry, fills={'label': 'Continue'})
        fk.from_catalog(entry, group_id='plans',
                        items=[{'title': 'Annual', 'product_id': uuid}, {...}])

    `fills` writes a top-level slot, `items` writes one dict per repeat of an `items` slot and
    truncates the template to that many. Both run BEFORE the conversion, which is the only point
    where they can: a slot path addresses the template's own `children`, and the authoring shape
    this returns uses `_children`. Passing a bare `template` still works, without slot filling.

    `colors` maps the template's theme colour ids to yours. Templates are written against the
    builder's starter theme (`white`, `gray-200`, `gray-700`, `accent`, ...), which your flow
    usually does not declare: `colors={'white': 'surface', 'gray-700': 'ink'}`. Every colour id
    the result still uses must exist in your theme, or the element draws with no colour.

    Deep-copies, so the catalog entry itself is never mutated.
    """
    template, slots = entry, {}
    if isinstance(entry, dict) and 'template' in entry:
        template, slots = entry['template'], entry.get('slots') or {}
    elif fills or items:
        raise TypeError(
            'from_catalog(fills=/items=) needs the whole catalog entry, not just its '
            "`template` -- the slot paths live on the entry.")
    if not isinstance(template, dict) or 'type' not in template:
        raise TypeError(
            "from_catalog() takes a catalog entry (or its `template`) -- got something with no "
            "`type`.")
    template = copy.deepcopy(template)
    if fills or items:
        template = _fill_slots(template, slots, fills or {}, items)
    if colors:
        for n in _walk_dicts(template):
            if n.get('type') == 'color-style' and n.get('colorId') in colors:
                n['colorId'] = colors[n['colorId']]

    def to_v12(props):
        # The catalog keeps two pre-v12 shapes this module would otherwise stamp v12: a border's
        # `style` (the v12 schema has none, and the builder drops it on save) and a `fill` as one
        # object rather than an array of layers.
        if not isinstance(props, dict):
            return
        if isinstance(props.get('border'), dict):
            props['border'].pop('style', None)
        if isinstance(props.get('fill'), dict):
            props['fill'] = [props['fill']]

    minted = {}

    def walk(node):
        out = {k: v for k, v in node.items() if k != 'children'}
        to_v12(out.get('props'))
        for state_props in (out.get('propsByState') or {}).values():
            to_v12(state_props)
        kind = out.get('type', 'stack')
        out['id'] = eid('S' if kind == 'stack' else kind[:1].upper())
        if node.get('id'):
            minted[node['id']] = out['id']
        out.setdefault('states', [])
        props = out.get('props')
        if group_id and isinstance(props, dict) and 'groupId' in props:
            props['groupId'] = group_id
        for i, inter in enumerate(out.get('interactions') or []):
            inter['id'] = 'int' + out['id'][2:] + ('' if i == 0 else f'_{i}')
            for j, act in enumerate(inter.get('actions') or []):
                act['id'] = f'act_{act.get("type", "x")}' + ('' if j == 0 else f'_{j}')
        out['_children'] = [walk(k) for k in node.get('children') or []]
        return out

    root = walk(template)
    # An action that names a template element (the bottom sheet's close hides the sheet) follows
    # that element to its new id, as the builder's own insert does.
    for n in _walk_dicts(root):
        for inter in n.get('interactions') or []:
            for act in _walk_dicts(inter.get('actions') or []):
                p = act.get('payload')
                for k, v in (p.items() if isinstance(p, dict) else ()):
                    if isinstance(v, str) and v in minted:
                        p[k] = minted[v]
                    elif isinstance(v, list):
                        p[k] = [minted.get(x, x) if isinstance(x, str) else x for x in v]
    return [root]


# --- assembly ----------------------------------------------------------------------------

def flatten(nodes):
    """Split a nested tree into the (`map`, `hierarchy`) pair the format requires.

    This is the whole point of the module. Every element is declared in `map` keyed by id and
    again in `hierarchy` as nesting; the two must agree exactly. Building both by hand is where
    a broken config comes from.
    """
    node_map, roots = {}, []

    def walk(node):
        kids = node.pop('_children', [])
        if node['id'] in node_map:
            raise ValueError(f'duplicate element id {node["id"]} — use one Ids() per document')
        node_map[node['id']] = node
        out = {'id': node['id']}
        children = [walk(k) for k in kids]
        if children:
            out['children'] = children
        return out

    for n in nodes:
        roots.append(walk(n))
    return node_map, {'id': 'root', 'children': roots}


# --- structured product refs, and the screen registry -------------------------------------
#
# Two shapes the builder's own migrations produce, emitted here at authoring time so the
# document matches the `SCHEMA_VERSION` it is stamped with. Both are derived from the screen
# being built -- never from what the caller remembered to declare -- which is the same source
# the builder walks, so the two agree.
#
# The rules below mirror `011-product-refs-structured` and `012-screen-products`. Where a ref
# cannot be resolved with certainty the legacy dotted string is LEFT ALONE, exactly as the
# migration leaves it: a half-converted ref is worse than an unconverted one, and the builder
# resolves the rest the first time a human opens the flow.

#: The product sub-variable vocabulary, addressed as `<productId>.<name>` or
#: `<groupId>.selectedProduct.<name>`. A dotted id whose tail is not in here is an ordinary
#: variable and is never touched.
PRODUCT_VAR_NAMES = (
    'prod_title', 'prod_price', 'prod_price_per_day', 'prod_price_per_week',
    'prod_price_per_month', 'prod_price_per_year', 'prod_billing_price', 'prod_billing_period',
    'is_free_trial', 'is_pay_up_front', 'is_pay_as_you_go', 'is_monthly_plan',
    'offer_price', 'offer_billing_period', 'offer_full_duration',
    'offer_price_per_day', 'offer_price_per_week', 'offer_price_per_month', 'offer_price_per_year',
    'intro_price', 'intro_billing_period', 'intro_full_duration', 'has_intro_price')

#: The timer parts a text can show by bare id (`timer.days` and the like are dotted).
TIMER_TEXT_VARS = ('timer_days', 'timer_hours', 'timer_total_hours', 'timer_minutes',
                   'timer_seconds')

_SELECTED_PRODUCT = 'selectedProduct'


def _binding(pid, offer_id, plan=None):
    """One `{kind: 'product'}` target. `offerId` and `billingPlanId` are OMITTED rather than
    null for a base, upfront binding -- the transformer rejects an empty string outright
    (`empty_offer_id`) and reads a missing key as the base."""
    return {'kind': 'product', **_product_value(pid, offer_id, plan)}


_OFFER_ID_RE = re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-'
                          r'[0-9a-fA-F]{12}\Z')


def _check_offer_id(offer_id, arg='offer_id'):
    """An offer is bound by its Adapty id, the `id` in `product-offers list` -- a UUID. The same
    list carries the store's code as `store_offers.<store>.offer_id`, and `validate` passes that
    code, so it is refused here, before it reaches a draft."""
    if offer_id and not (isinstance(offer_id, str) and _OFFER_ID_RE.match(offer_id)):
        raise ValueError(
            f'{arg}={offer_id!r} is not an Adapty offer id. Pass the offer\'s `id` from '
            f'`product-offers list --product <product_id>`, never `store_offers.<store>.offer_id`: '
            f'that is the store\'s code, and the builder refuses to publish it.')
    return offer_id


def _product_value(pid, offer_id, plan=None):
    """One binding value. Same omit-don't-null rule as `_binding`, and the same key order the
    builder writes: `id`, then `offerId`, then `billingPlanId`, each only when there is one."""
    value = {'id': pid}
    if offer_id:
        value['offerId'] = _check_offer_id(offer_id)
    if plan:
        value['billingPlanId'] = plan
    return value


def _split_product_segment(segment):
    """`(product_id, plan)` from a dotted id's product segment: the builder names a monthly
    binding `<id>@monthly`, so both prices of one product in one text stay distinct."""
    pid, sep, plan = segment.partition('@')
    return (pid, plan) if sep and plan == BILLING_PLAN_MONTHLY else (segment, None)


def screen_products(node_map):
    """Every Product + Offer + plan binding this screen binds, as registry entries, in
    first-seen order, deduplicated -- the first entry of a binding keeps its fallback offer.

    Two sources, because they are the two ways a screen names a product: a `product` element's
    `props.product`, and a `const` purchase payload -- which products.md documents as binding
    perfectly well with no element behind it, and which therefore still has to be declared.

    Pass a screen's `elements.map`. `screen()` calls this for you; it is public so an author
    can hand the same pairs to `predeclare()` instead of listing them twice:

        scr = fk.screen('scr_x', nodes, caption='Plans', selectable_groups=[...])
        meta = fk.predeclare('scr_x', scr['products'])
    """
    entries, seen = [], set()

    def add(value, fallback=None):
        if not isinstance(value, dict):
            return
        pid = value.get('id')
        if not isinstance(pid, str) or not pid:
            return
        key = (pid, value.get('offerId') or None, value.get('billingPlanId') or None)
        if key in seen:
            return
        seen.add(key)
        entry = _product_value(*key)
        if fallback and key[2]:
            entry['fallbackOfferId'] = fallback
        entries.append(entry)

    def purchases(obj):
        if isinstance(obj, list):
            for item in obj:
                purchases(item)
        elif isinstance(obj, dict):
            if obj.get('type') == 'purchase':
                payload = (obj.get('payload') or {}).get('product')
                if isinstance(payload, dict) and payload.get('type') == 'const':
                    add(payload.get('value'))
            for v in obj.values():
                purchases(v)

    for el in node_map.values():
        if el.get('type') == 'product':
            add((el.get('props') or {}).get('product'), el.get(_FALLBACK_KEY))
    for el in node_map.values():
        purchases(el.get('interactions'))
    return entries


def _binding_keys(entries):
    """`(product_id, offer_id, plan)` per registry entry, for reference resolution."""
    return [(e['id'], e.get('offerId'), e.get('billingPlanId')) for e in entries]


def _split_product_var(variable_id):
    """`(prefix, field)` when a dotted id ends in a product field name, else None."""
    if not isinstance(variable_id, str):
        return None
    prefix, _, field = variable_id.rpartition('.')
    return (prefix, field) if prefix and field in PRODUCT_VAR_NAMES else None


def _ref_target(prefix, pairs, product_groups):
    """The target a dotted prefix denotes, or None to leave the id legacy.

    None covers migration 011's whole leftovers taxonomy, and each case is a real document:
    a product id bound twice on one screen with different offers (the offer cannot be chosen
    for the author), one bound nowhere (nothing to resolve against), and a group id that is
    not a `product` selectable group of this screen (the transformer refuses that target with
    `unknown_product_group`, so emitting it would turn a silent legacy ref into a hard error).
    """
    group, sep, tail = prefix.rpartition('.')
    if sep and tail == _SELECTED_PRODUCT:
        return {'kind': 'selected', 'groupId': group} if group in product_groups else None
    # A plain id names only the upfront bindings and `<id>@monthly` only the monthly ones, as in
    # the builder: the plan never resolves implicitly, even when only one plan is bound.
    pid, plan = _split_product_segment(prefix)
    matches = [p for p in pairs if p[0] == pid and p[2] == plan]
    return _binding(*matches[0]) if len(matches) == 1 else None


def _identity_target(node, pairs, product_groups):
    """The FIELDLESS target of one operand of an identity comparison, or None.

    `var(<group>.selectedProduct) == const(<productId>)` is the shape, and it converts as a
    unit or not at all -- a pair with one structured side and one legacy side compares a ref
    against a raw string and is always false.
    """
    if not isinstance(node, dict):
        return None
    if node.get('type') == 'var':
        vid = node.get('variableId')
        if isinstance(vid, str):
            group, sep, tail = vid.rpartition('.')
            if sep and tail == _SELECTED_PRODUCT and group in product_groups:
                return {'kind': 'selected', 'groupId': group}
        return None
    if node.get('type') == 'const':
        value = node.get('value')
        matches = [p for p in pairs if p[0] == value] if isinstance(value, str) else []
        return _binding(*matches[0]) if len(matches) == 1 else None
    return None


def _apply_product_refs(obj, pairs, product_groups):
    """Rewrite one screen's product references in place.

    Rich-text spans are DUAL-written: `attrs.productRef` is added beside `attrs.variableId`
    and the string stays, because readers that resolve through the string catalog still need
    it. DSL nodes are REPLACED, because an expression has one type.
    """
    if isinstance(obj, list):
        for item in obj:
            _apply_product_refs(item, pairs, product_groups)
        return
    if not isinstance(obj, dict):
        return

    node_type = obj.get('type')

    # A purchase action keeps its own `dynamicProduct` contract: whatever its payload names,
    # the product slot stays a `var`/`const` node and a productRef must never flow into it.
    #
    # NOTHING CURRENTLY REACHES THIS, and it is kept anyway. The payload's var is the fieldless
    # `<group>.selectedProduct`, which the resolver below already declines, so removing this
    # branch reddens no test -- stated rather than left for someone to discover while trusting
    # a green suite. It stays because the exclusion is the transform service's own (A6), and
    # the day the resolver widens by one line this is what keeps a productRef out of a payload
    # that would refuse it.
    if node_type == 'purchase':
        for key, value in obj.items():
            if key != 'payload':
                _apply_product_refs(value, pairs, product_groups)
        for key, value in (obj.get('payload') or {}).items():
            if key != 'product':
                _apply_product_refs(value, pairs, product_groups)
        return

    # `assign.left` must stay a var node per the JSONAssign contract. `setVariable` entries are
    # recognised by the OWNING action rather than their own tag, and real converter output omits
    # `type: 'assign'` entirely, so key on the shape: a dict with `left` and `right` and no
    # operator type. Only the right side is a value slot.
    if 'left' in obj and 'right' in obj and node_type in (None, 'assign'):
        for key, value in obj.items():
            if key != 'left':
                _apply_product_refs(value, pairs, product_groups)
        return

    if node_type in ('==', '!='):
        left = _identity_target(obj.get('left'), pairs, product_groups)
        right = _identity_target(obj.get('right'), pairs, product_groups)
        if left is not None and right is not None:
            obj['left'] = {'type': 'productRef', 'target': left}
            obj['right'] = {'type': 'productRef', 'target': right}
            for key, value in obj.items():
                if key not in ('left', 'right'):
                    _apply_product_refs(value, pairs, product_groups)
            return

    if node_type == 'variable':
        attrs = obj.get('attrs')
        if isinstance(attrs, dict) and 'productRef' not in attrs:
            split = _split_product_var(attrs.get('variableId'))
            if split:
                target = _ref_target(split[0], pairs, product_groups)
                if target is not None:
                    attrs['productRef'] = {'target': target, 'field': split[1]}

    # Only the FIELD-BEARING form converts here. The fieldless `<group>.selectedProduct`
    # denotes product identity rather than a value, and it has exactly one safe destination:
    # the identity pair above, where the other operand fixes what it is being compared to.
    # Converting it anywhere else produced a mixed pair -- a ref against a raw string, always
    # false -- which is the shape migration 011 calls impossible in its output.
    if node_type == 'var':
        split = _split_product_var(obj.get('variableId'))
        if split:
            target = _ref_target(split[0], pairs, product_groups)
            if target is not None:
                obj.clear()
                obj.update({'type': 'productRef', 'target': target, 'field': split[1]})
                return

    for value in obj.values():
        _apply_product_refs(value, pairs, product_groups)


# A conditional screen background (`props.fillRules` + `props.fillTransition`, flow-schema.md
# trap 30). The transition row of the builder: None or Fade, a duration in whole ms and an easing.
FILL_TRANSITION_TYPES = ('none', 'fade')
FILL_TRANSITION_EASINGS = ('linear', 'ease-in', 'ease-out', 'ease-in-out')
FILL_TRANSITION_MAX_MS = 60000


def fill_rule(condition, fill_):
    """One rule of a conditional screen background: while `condition` is the first true rule of
    the screen, the screen shows `fill_` instead of its own `fill_` (the Otherwise).

    `condition` is the same tree as `when()` takes (a tab: `eq(ref('<group>.selectedOptionId'),
    <a value of option_ids()>)`), and `fill_` is the same layer list as a static fill. A rule
    with an unfinished comparison or no layers is skipped on the device, so both raise here.
    Pass the rules, in order, to `screen(fill_rules=[...])`."""
    _check_expr(condition, 'fill_rule() condition')
    if fill_ is None:
        raise ValueError('fill_rule() needs a fill: a rule with no layers is skipped on the device.')
    return {'when': _group(condition), 'fill': _check_fill(fill_, 'fill_rule')}


def fill_transition(kind='fade', *, duration=300, easing='ease-out'):
    """How a conditional background changes on an open screen: `'fade'` crossfades for `duration`
    ms with `easing`; `'none'` swaps at once. The defaults are the builder's: Fade, 300 ms,
    ease-out. A screen opens, and comes back, on its current branch with no transition."""
    if kind not in FILL_TRANSITION_TYPES:
        raise ValueError(f'fill_transition({kind!r}): the kind is one of {FILL_TRANSITION_TYPES}.')
    if easing not in FILL_TRANSITION_EASINGS:
        raise ValueError(f'fill_transition(easing={easing!r}): one of {FILL_TRANSITION_EASINGS}.')
    if (isinstance(duration, bool) or not isinstance(duration, int)
            or not 0 <= duration <= FILL_TRANSITION_MAX_MS):
        raise ValueError(f'fill_transition(duration={duration!r}): a whole number of ms from 0 '
                         f'to {FILL_TRANSITION_MAX_MS}; the schema refuses another.')
    return {'type': kind, 'duration': duration, 'easing': easing}


def option_ids(where, group_id):
    """The `<group_id>.selectedOptionId` value of each member of a `single_choice` group, in
    order: its `optionId`, else its `customId`, else its element id -- the value the transform
    service publishes. Two members with the same non-explicit id each publish their element id,
    and a statically hidden member publishes none. `where` is a `tabs()` node, a node list, a
    built `screen()` or a fetched screen. A tab-item has no `customId`, so a tab publishes its
    element id: compare with these values, never with the tab's label."""
    found, seen = [], set()

    def visit(o):
        if isinstance(o, dict):
            p = o.get('props')
            if (isinstance(p, dict) and p.get('groupId') == group_id
                    and isinstance(o.get('id'), str) and o['id'] not in seen):
                seen.add(o['id'])
                found.append(o)
            for v in o.values():
                visit(v)
        elif isinstance(o, list):
            for v in o:
                visit(v)
    visit(where)
    members = []
    for e in found:
        p = e['props']
        vis = p.get('visibility')
        if vis == 'hidden' or (isinstance(vis, dict) and vis.get('type') == 'hidden'):
            continue
        explicit = p['optionId'] if isinstance(p.get('optionId'), str) and p['optionId'] else None
        custom = p['customId'] if isinstance(p.get('customId'), str) and p['customId'] else None
        members.append((e['id'], explicit, explicit or custom or e['id']))
    if not members:
        raise ValueError(f'option_ids(): no member of group {group_id!r} found here.')
    counts = {}
    for _, explicit, oid in members:
        if not explicit:
            counts[oid] = counts.get(oid, 0) + 1
    return [elem if not explicit and counts[oid] > 1 else oid
            for elem, explicit, oid in members]


def screen(screen_id, nodes, *, caption, fill_=None, padding=None,
           direction='vertical', gap=0, align_h='start', align_v='start',
           distribution=None, scrollable=True, status_bar=False,
           status_bar_theme='light', safe_area=False, selectable_groups=(),
           progress_bar=False, on_appear=None, on_app_value=(), fill_rules=(),
           fill_transition_=None, read_products=()):
    """`caption` is the screen name, which the author sees in the Screens panel and the app uses
    to open the flow on this screen (and reads in `adapty_screen_shown`, when
    `config(screen_shown_action=True)`). It is required: 1 to 100
    characters after a trim, no emoji, no invisible or control character, and unique in the flow
    (case-sensitive; `config()` checks that). Name the screen for what it does ("Plans").

    `read_products` takes the ids of products this screen reads but no element binds -- a
    crossed-out price of a second product, a price in a caption -- and puts each in the screen's
    registry after the bound ones, so `<id>.prod_*` resolves there and `predeclare()` of
    `scr['products']` declares it. Without it that price draws as its raw token.

    `on_appear` takes an `on_appear()` result: its actions run when the screen appears, from
    an interaction on the screen's first root element. `on_app_value` takes a list of
    `on_app_value()` routes, kept in that order on the same element.

    `fill_rules` takes `fill_rule()` results in order and makes the background conditional: the
    first true rule gives the background, and `fill_` stays the Otherwise, so it is required.
    `fill_transition_` takes a `fill_transition()` result (Fade, 300 ms, ease-out when omitted).

    A tall phone's extra height needs ONE place to go, chosen per screen:

    - A screen with a hero image or block: give the hero `height='fill'` as a direct child of
      the root and put the bar in flow as the last root child, no footer. DEVICE-CONFIRMED: the
      hero grows on a tall phone and the bar sits on the bottom edge; on a short one the hero
      shrinks first.
    - A bar that must stay put while content taller than the phone scrolls past it is
      `footer()` -- the pinning is that element's own behaviour. Never pair it with a
      fill-height root child: on a device the hero is sized as if the footer were not there,
      and the footer covers the content under it. This function refuses that pair.
    - A screen with no hero: the headline block takes it, as a root-level `stack` at
      `height='fill'` centred both ways, with the plans and the bar together below it. A root
      spread opens a hole between the plans and the button instead.
    - A photo shrinks first on a short phone. If it draws under about 160pt on iphone-se-3, give
      it a fixed height and put the bar in a footer, so the small phone scrolls."""
    caption = screen_name(caption, screen_id)
    node_map, hierarchy = flatten(list(nodes))
    feet = [k for k, v in node_map.items() if v.get('type') == 'footer']
    # Where a sheet and a footer may sit. A sheet is a root singleton: the transform service reads
    # only the root for one, so a nested sheet is drawn as a plain box and the hero never happens.
    # A footer may sit at the root or directly inside the sheet, nowhere else.
    root_ids = [c['id'] for c in hierarchy['children']]
    sheets = [k for k, v in node_map.items() if v.get('type') == 'sliding-sheet']
    nested = [k for k in sheets if k not in root_ids]
    if nested:
        raise ValueError(
            f'screen {screen_id!r}: sliding sheet {nested[0]} is not a direct child of the screen '
            'root. A sheet nested anywhere else is drawn as an ordinary box and the hero never '
            'happens. Pass it in the screen\'s own node list.')
    if len(sheets) > 1:
        raise ValueError(
            f'screen {screen_id!r}: {len(sheets)} sliding sheets ({", ".join(sorted(sheets))}) -- '
            'a screen takes at most one. Put all the content inside one sheet.')
    sheet_kids = {kid['id'] for top in hierarchy['children'] if top['id'] in sheets
                  for kid in top.get('children', [])}
    for k in feet:
        if k not in root_ids and k not in sheet_kids:
            raise ValueError(
                f'screen {screen_id!r}: footer {k} is nested inside another element. A footer '
                'sits at the screen root, or directly inside the sliding sheet as its last child.')
    fill_kids = [c['id'] for c in hierarchy['children']
                 if (node_map[c['id']].get('props', {}).get('height') or {}).get('type') == 'fill']
    if feet and fill_kids:
        raise ValueError(
            f'screen {screen_id!r} pairs a footer ({feet[0]}) with a fill-height root child '
            f'({fill_kids[0]}). DEVICE-CONFIRMED: the fill child is sized as if the footer were '
            'not there, so the footer covers the content under it until the user scrolls. The '
            'preview draws it correctly, so no local check can see this. Keep the fill hero and '
            'put the bar in flow as the last root child, or keep the footer and drop the fill.')
    capped = capped_width_issues(node_map, hierarchy,
                                 layout(direction, gap, align_h, align_v, distribution))
    if capped:
        raise ValueError(f'screen {screen_id!r}: {capped[0]}')
    in_flow = [c['id'] for c in hierarchy['children']
               if (node_map[c['id']].get('props', {}).get('position') or {}).get('type', 'relative')
               == 'relative' and node_map[c['id']].get('type') not in ('footer', 'sliding-sheet')]
    for k, v in node_map.items():
        pos = v.get('props', {}).get('position') or {}
        if pos.get('ignoreSafeArea') and pos.get('type', 'relative') == 'relative' \
                and k != (in_flow[0] if in_flow else None):
            raise ValueError(
                f'screen {screen_id!r}: {k} sets ignoreSafeArea but is not the screen\'s first '
                'in-flow element, so it does nothing. Only that element runs under the status bar: '
                'make the hero the first root child, or put the image in the screen fill.')
    if len(feet) > 1:
        raise ValueError(
            f'{len(feet)} footer elements on screen {screen_id!r} ({", ".join(sorted(feet))}) — '
            'a second footer draws ZERO pixels. Put the CTA and the legal row inside '
            'ONE footer as children.')
    # Selectable groups, both directions. `verify-config.py` errors on each of these in a
    # finished document; raising here is the helper half — the screen that cannot be
    # built wrong beats the one whose defect is reported afterwards.
    for g in selectable_groups:
        if not isinstance(g, dict) or not isinstance(g.get('id'), str):
            raise TypeError(f'screen {screen_id!r}: selectable_groups takes dicts like '
                            f"{{'id': 'products', 'type': 'single_choice'}}, not {g!r}")
    groups = {g['id']: g for g in selectable_groups}
    for gid, g in groups.items():
        if g.get('type') not in GROUP_TYPES:
            raise ValueError(f'screen {screen_id!r}: group {gid!r} has type {g.get("type")!r}; '
                             f'the only types real exports use are {", ".join(GROUP_TYPES)}. '
                             f'A tab group is declared single_choice — there is no `tabs` type.')
    members = {}
    for k, v in node_map.items():
        gid = (v.get('props') or {}).get('groupId')
        if gid:
            members.setdefault(gid, []).append((k, v.get('type')))
    undeclared = sorted(set(members) - set(groups))
    if undeclared:
        raise ValueError(
            f'screen {screen_id!r}: element(s) carry groupId {undeclared} with no matching entry '
            f'in selectable_groups. An unresolved group means the members never receive the '
            f'selected state and tapping them does nothing; for a tab bar the service refuses '
            f'the flow outright (missing_tab_selectable_group).')
    empty_groups = sorted(set(groups) - set(members))
    if empty_groups:
        raise ValueError(f'screen {screen_id!r}: group(s) {empty_groups} declared with no member '
                         f'element carrying that groupId')
    for gid, mem in members.items():
        if any(t == 'tab-item' for _, t in mem) and groups[gid].get('type') != 'single_choice':
            raise ValueError(
                f'screen {screen_id!r}: group {gid!r} has tab-item members but is declared '
                f'{groups[gid].get("type")!r}. The service requires single_choice here and '
                f'refuses anything else with wrong_tab_selectable_group_type.')
    props = {
        'layout': layout(direction, gap, align_h, align_v, distribution),
        'safeArea': safe_area, 'statusBar': status_bar, 'scrollable': scrollable,
        'progressBar': {'enabled': False}, 'statusBarTheme': status_bar_theme,
    }
    if progress_bar is True:
        raise ValueError(f'screen {screen_id!r}: progress_bar takes the bar\'s component id from '
                         'progress_bar(...), not True: a bar switched on with no segment and no '
                         'global reference draws nothing.')
    if progress_bar:
        if not str(progress_bar).startswith('pb_'):
            raise ValueError(f'screen {screen_id!r}: progress_bar={progress_bar!r} is not a '
                             'progress_bar(...) component id (pb_...)')
        props['progressBar'] = {'enabled': True, 'segment': PROGRESS_SEGMENT}
    if fill_ is not None:
        props['fill'] = _check_fill(fill_, 'screen')
    if fill_transition_ is not None and not fill_rules:
        raise ValueError(f'screen {screen_id!r}: fill_transition_ applies only with fill_rules.')
    if fill_rules:
        if fill_ is None:
            raise ValueError(
                f'screen {screen_id!r}: fill_rules needs fill_ too -- it is the Otherwise, the '
                "background while no rule is true. Pass the screen's usual background.")
        rules = list(fill_rules)
        for n, r in enumerate(rules):
            if not (isinstance(r, dict) and set(r) == {'when', 'fill'}):
                raise ValueError(f'screen {screen_id!r}: fill_rules[{n}] is not a fill_rule() '
                                 'result.')
        missing = sorted({o['elementId'] for o in _walk_dicts(rules)
                          if o.get('type') == 'elementState' and o.get('elementId') not in node_map})
        if missing:
            raise ValueError(
                f'screen {screen_id!r}: a fill rule reads the state of {missing}, which is not on '
                'this screen. The publish refuses it (unknown_element_state_ref).')
        props['fillRules'] = copy.deepcopy(rules)
        props['fillTransition'] = dict(fill_transition_ or fill_transition())
    if padding is not None:
        props['padding'] = padding
    # Product refs and the registry, from the screen just built. Order matters only in that
    # both read the same bindings: the refs resolve against them and the registry IS them.
    entries = screen_products(node_map)
    if isinstance(read_products, str) or not all(
            isinstance(p, str) and p for p in read_products):
        raise TypeError(f'screen {screen_id!r}: read_products takes a list of product ids, '
                        f'not {read_products!r}')
    for pid in read_products:
        if not any(e['id'] == pid and not e.get('offerId') and not e.get('billingPlanId')
                   for e in entries):
            entries.append(_product_value(pid, None, None))
    for el in node_map.values():
        el.pop(_FALLBACK_KEY, None)
    pairs = _binding_keys(entries)
    product_groups = {gid for gid, g in groups.items() if g.get('type') == 'product'}
    _apply_product_refs(node_map, pairs, product_groups)
    if props.get('fillRules'):
        _apply_product_refs(props['fillRules'], pairs, product_groups)

    if on_appear is not None:
        if not (isinstance(on_appear, dict) and on_appear.get('trigger') == 'screen-appear'):
            raise ValueError(f'screen {screen_id!r}: on_appear takes an on_appear(...) result')
        if not hierarchy['children']:
            raise ValueError(f'screen {screen_id!r}: on_appear needs an element on the screen '
                             'to carry the interaction')
        host = node_map[hierarchy['children'][0]['id']]
        host.setdefault('interactions', []).append(
            {'id': 'int_appear' + host['id'][2:], **on_appear})
    for n, route in enumerate(on_app_value or ()):
        if not (isinstance(route, dict) and route.get('trigger') == APP_VALUE_TRIGGER):
            raise ValueError(f'screen {screen_id!r}: on_app_value takes on_app_value(...) results')
        if not hierarchy['children']:
            raise ValueError(f'screen {screen_id!r}: on_app_value needs an element on the screen '
                             'to carry the interaction')
        host = node_map[hierarchy['children'][0]['id']]
        host.setdefault('interactions', []).append(
            {'id': f'int_appval{n}' + host['id'][2:], **route})
    if progress_bar:
        # Last, so an On Appear host above is still the first real element.
        hierarchy['children'].insert(0, {'id': progress_bar, 'type': 'global'})
    out = {'id': screen_id, 'props': props,
           'elements': {'map': node_map, 'hierarchy': hierarchy},
           'selectableGroups': [dict(g) for g in selectable_groups]}
    # Absent, never empty, on a screen that binds no product: the builder reads `products: []`
    # as a registry it was told is empty, which is not the same claim as no registry.
    if entries:
        out['products'] = entries
    out['caption'] = caption
    return out


_NAME_PROBLEMS = {
    'empty': 'is empty',
    'too_long': f'is longer than {localization.SCREEN_NAME_MAX_LENGTH} characters',
    'emoji': 'has an emoji',
    'invisible': 'has an invisible, control or line-break character',
}


def screen_name(name, screen_id='?'):
    """The stored form of a screen name (NFC, trimmed), or ValueError naming the rule it
    breaks. The app opens a flow on a screen by this exact name, so a refused name is not
    repaired here: choose another one."""
    if not isinstance(name, str):
        raise ValueError(f'screen {screen_id!r}: caption= is the screen name and is required, '
                         f'got {name!r}')
    normalized = localization.normalize_screen_name(name)
    problem = localization.screen_name_problem(normalized)
    if problem:
        raise ValueError(f'screen {screen_id!r}: the name {name!r} {_NAME_PROBLEMS[problem]}. A '
                         f'screen name has 1 to {localization.SCREEN_NAME_MAX_LENGTH} characters '
                         f'and no emoji, invisible or control character')
    return normalized


# `FontWeight` in the published schema, all nine names.
# A CSS NUMBER is the natural thing to write and it is not a weight here: the publish gate takes
# `weight: 600` and returns `valid: true`, and the render page then throws
# `Invalid font weight value: 600` and draws "Preview failed to render" — a blank screen whose
# only explanation is in the browser console. The schema check names the enum, but it is the one
# gate that is advisory, so the value is refused here where it is written.
FONT_WEIGHTS = ('thin', 'extralight', 'light', 'regular', 'medium', 'semibold', 'bold',
                'extrabold', 'black')


def _typo(entry):
    """`(id, name, size, weight)`, optionally extended with `lineHeight`, `letterSpacing` and
    `family` (None skips a slot). `family` is a FontFamily object: `{"type": "user", "id": <the
    family id from `fonts upload`>}` for an uploaded font, `{"type": "system", "family": "georgia"}`
    for a system one ([media.md](media.md)).

    `weight` is a NAME from `FONT_WEIGHTS`, never a number.

    Both extras are plain numbers in POINTS inside `settings`, verified against a real export that
    carries them on 6 of its 7 presets. Leading is a design lever, not a nicety: at the default the
    renderer gives a 30pt heading noticeably loose line spacing, and there is nowhere else to
    set it — a `text` element cannot override what the preset does not carry.
    """
    i, n, s, w, *rest = entry
    if w not in FONT_WEIGHTS:
        raise ValueError(
            f'typography {i!r}: weight {w!r} is not a font weight here — use one of '
            f'{", ".join(FONT_WEIGHTS)}. A CSS number passes `flows config validate` and then '
            f'kills the render with "Invalid font weight value", which draws as a blank screen.')
    settings = {'size': s, 'weight': w}
    if len(rest) > 0 and rest[0] is not None:
        # POINTS, not a CSS multiplier: `lineHeight: 1.15` on a 16pt preset is a 1.15pt line box,
        # and every line of that text draws on top of the one before. The real export pairs
        # 30 with 34 and 14 with 20.
        if isinstance(rest[0], (int, float)) and rest[0] < s * 0.75:
            ratio = rest[0] if rest[0] <= 3 else 1.2
            raise ValueError(
                f'typography {i!r}: lineHeight {rest[0]!r} is in points, the height of one line, '
                f'not a multiplier of size {s} — it collapses every line of this text. '
                f'Write {round(s * ratio)} for {ratio}× leading.')
        settings['lineHeight'] = rest[0]
    if len(rest) > 1 and rest[1] is not None:
        settings['letterSpacing'] = rest[1]
    if len(rest) > 2 and rest[2] is not None:
        fam = rest[2]
        if not (isinstance(fam, dict) and (
                (fam.get('type') == 'user' and isinstance(fam.get('id'), str) and fam['id'])
                or (fam.get('type') == 'system' and isinstance(fam.get('family'), str)))):
            raise ValueError(
                f'typography {i!r}: family {fam!r} is not a font family here -- pass '
                '{"type": "user", "id": "<family id from fonts upload>"} or '
                '{"type": "system", "family": "<system font>"}.')
        settings['family'] = dict(fam)
    return {'id': i, 'name': n, 'settings': settings}


def flow_product_id(screen_id, product_id, offer_id=None, billing_plan=None):
    """The builder's `flowProductId` for one Product + optional Offer + optional plan binding on
    one screen.

    An RFC-4122 v5 UUID over the UTF-8 bytes of `screenId:productId[:offerId]`, with an EMPTY
    namespace -- a zero-LENGTH prefix, not sixteen zero bytes. So do not reach for

        uuid.uuid5(uuid.UUID(int=0), name)   # prefixes 16 zero bytes, returns a different id

    which is why this hashes by hand. Pass `offer_id` whenever the binding has one: it is part of
    the hash, so the same product with and without an offer are two different ids.

    Matches how the builder mints it (a code path the builder marks frozen):

        getUuid(`${screenId}:${offerId ? `${productId}:${offerId}` : productId}${billingPlanId ? `|bil:${billingPlanId}` : ''}`)

    The plan suffix is appended only for a monthly binding, so every plan-less id is unchanged.
    Nine vectors from real builder output are pinned in `tests/test-flowkit.py` -- run it if you
    touch this.
    """
    name = f'{screen_id}:{product_id}:{offer_id}' if offer_id else f'{screen_id}:{product_id}'
    if billing_plan:
        name += f'|bil:{billing_plan}'
    digest = bytearray(hashlib.sha1(name.encode('utf-8')).digest()[:16])
    digest[6] = (digest[6] & 0x0F) | 0x50   # version 5
    digest[8] = (digest[8] & 0x3F) | 0x80   # RFC-4122 variant
    return str(uuid.UUID(bytes=bytes(digest)))


def predeclare(screen_id, products):
    """The `_meta.screens` declaration for a NEW flow, so it previews on a device immediately
    instead of only after the builder has saved it.

    Why this exists: the transform service (which device preview and publish run, and
    `config update` does not) rejects a bound product with no declaration --
    `missing_flow_product_id` -- and every price variable pointing at it with
    `unknown_product_id`. Without a declaration the first successful device preview comes only
    after someone opens the flow in the builder and saves it. "Publish it to preview it" is not
    a workflow you can hand a user.

    Pass `products` as exact bindings: each item is a bare product id, a `(product_id, offer_id)`
    or `(product_id, offer_id, billing_plan)` tuple, or a registry entry -- so a screen built
    with `screen()` declares as `predeclare(scr['id'], scr['products'])`, fallback offers included.

        predeclare('scr_x', ['annual', ('annual', TRIAL_OFFER_ID), ('annual', None, 'monthly')])

    The emitted ids are the ones the builder mints, so a draft carrying them previews on a real
    device with no publish and no builder visit, and the builder's next save rewrites them to the
    same values. Entry key order matches the builder's: `id`, then `offerId`, `billingPlanId` and
    `fallbackOfferId` when there are some, then `flowProductId`.

    The result is `{screen_id: {...}}`, one screen per call. For a flow with several screens,
    hand `config()` the list -- it merges them, and refuses one screen declared two ways:

        config(screens=scrs, meta_screens=[predeclare(s['id'], s['products'])
                                           for s in scrs if s.get('products')])

    The results are dicts, so `+` does not combine them; `{**a, **b}` does, without the check.

    When REWRITING a flow, carry the live `_meta.screens` forward instead of calling this. A live
    declaration can hold pairs your rewrite does not know about -- component-owned bindings among
    them -- and regenerating drops them.
    """
    entries = []
    for item in products:
        fallback = None
        if isinstance(item, dict):
            pid, offer_id, plan = item['id'], item.get('offerId'), item.get('billingPlanId')
            fallback = item.get('fallbackOfferId')
        elif isinstance(item, (tuple, list)):
            pid, offer_id, plan = (tuple(item) + (None, None))[:3]
        else:
            pid, offer_id, plan = item, None, None
        entry = _product_value(pid, offer_id, plan)
        if fallback and plan:
            entry['fallbackOfferId'] = _check_offer_id(fallback, 'fallbackOfferId')
        entry['flowProductId'] = flow_product_id(screen_id, pid, offer_id, plan)
        entries.append(entry)
    return {screen_id: {'products': entries}}


_TEXT_COLOR_TYPES = {'text', 'timer', 'old-price', 'text-input', 'email-input', 'password-input',
                     'number-input', 'phone-input', 'date-picker', 'time-picker', 'date-time-picker',
                     'wheel-range-picker'}


def _style_value(value, where):
    """One appearance of a theme colour: a `#RRGGBB` string, or a LAYER STACK.

    A stack is a list of fill layers, bottom to top, built from the helpers that already emit
    them — `fill(hexval=...)`, `gradient(...)`, `image_fill(...)` — concatenated:
    `fill(hexval='#000000') + image_fill(url, preview=p)`. Every fill that references the style
    then follows the appearance. The layers must be LITERAL: a style cannot reference another
    style, and every colour inside one, gradient stops included, is `#RRGGBB` with alpha in
    `opacity` — the only form the schema allows.
    """
    if isinstance(value, str):
        return {'hex': check_theme_hex(value, where)}
    if not isinstance(value, list) or not value:
        raise TypeError(f'{where}: a theme colour is a "#RRGGBB" string or a non-empty list of '
                        f'fill layers (fill(hexval=...) + gradient(...) + image_fill(...)), '
                        f'not {value!r}')
    for j, layer in enumerate(value):
        w = f'{where}[{j}]'
        t = layer.get('type') if isinstance(layer, dict) else None
        if t == 'color':
            col = layer.get('color') or {}
            if col.get('type') != 'hex':
                raise ValueError(f'{w}: a style cannot reference another style — use '
                                 f'fill(hexval=...) inside a stack, not fill(color_id)')
            check_theme_hex(col.get('hex'), w)
        elif t == 'gradient':
            for st in layer.get('stops') or []:
                col = st.get('color') or {}
                if col.get('type') != 'hex':
                    raise ValueError(f'{w}: gradient stops in a style must be literal hex')
                check_theme_hex(col.get('hex'), f'{w} stop')
        elif t == 'image':
            if not (layer.get('image') or {}).get('url'):
                raise ValueError(f'{w}: an image layer needs a url')
        elif t == 'video':
            raise ValueError(f'{w}: flowkit does not author video layers in a style; a clip is '
                             f'a `video` element (video(source=...)), or the user adds the '
                             f'layer in the Flow Builder')
        else:
            raise TypeError(f'{w}: not a fill layer: {layer!r}')
    return list(value)


def _theme_color(entry):
    """`(id, name, light, dark)` -> a `theme.colors` entry. `light`/`dark` is a `#RRGGBB` string
    or a layer stack (see `_style_value`); `dark=None`, or a 3-tuple with no dark, omits the key,
    so dark mode shows light."""
    i, n, lt, *rest = entry
    if len(rest) > 1:
        raise ValueError(f'colors: {entry!r} is (id, name, light, dark) -- {len(entry)} values')
    dk = rest[0] if rest else None
    out = {'id': i, 'name': n, 'light': _style_value(lt, f'colors[{i!r}].light')}
    if dk is not None:
        out['dark'] = _style_value(dk, f'colors[{i!r}].dark')
    return out


def _is_single_solid(entry):
    for side in ('light', 'dark'):
        v = entry.get(side, entry.get('light'))
        if isinstance(v, list) and not (len(v) == 1 and v[0].get('type') == 'color'):
            return False
    return True


def _check_layered_styles(theme_colors, typography, screens, components):
    """Two failures of a layered style that the service accepts or reports badly.

    1. The service mints asset ids from a layered style's id (`<id>_fill_<n>`, `<id>_border_<n>`,
       `<id>_text_color`); a colour or preset already named that way is refused.
    2. Text takes only a style's SOLID layers, blended. A style with no solid layer in an
       appearance draws its text fully transparent there, and nothing refuses it.
    """
    layered = {c['id']: c for c in theme_colors if not _is_single_solid(c)}
    if not layered:
        return
    taken = {c['id'] for c in theme_colors} | {t[0] for t in typography}
    for sid, c in layered.items():
        count = max(len(v) if isinstance(v, list) else 1
                    for v in (c['light'], c.get('dark', c['light'])))
        minted = ({f'{sid}_fill_{n}' for n in range(1, count)} | {f'{sid}_text_color'}
                  | {f'{sid}_border_{n}' for n in range(count)})
        minted |= {f'{m}@dark' for m in minted}
        if minted & taken:
            raise ValueError(f'theme id(s) {sorted(minted & taken)} collide with the asset ids the '
                             f'transform service derives from the layered style {sid!r} — rename')

    def no_solid(c):
        for side in ('light', 'dark'):
            v = c.get(side, c['light'])
            if isinstance(v, list) and not any(x.get('type') == 'color' for x in v):
                return side
        return None

    def visit(e):
        if not isinstance(e, dict):
            return
        if e.get('type') in _TEXT_COLOR_TYPES:
            for props in [e.get('props') or {}] + list((e.get('propsByState') or {}).values()):
                col = props.get('color') if isinstance(props, dict) else None
                if isinstance(col, dict) and col.get('colorId') in layered:
                    side = no_solid(layered[col['colorId']])
                    if side:
                        raise ValueError(
                            f'element {e.get("id")!r}: text bound to {col["colorId"]!r}, which has '
                            f'no solid layer in {side} — text takes only a style\'s solid layers, '
                            f'so it would draw fully transparent. Bind text to a single-colour '
                            f'style; keep the layered one for fills')
        for v in e.values():
            if isinstance(v, (dict, list)):
                for x in (v if isinstance(v, list) else [v]):
                    visit(x)

    for s in list(screens) + list((components or {}).values()):
        visit(s)


def config(*, screens, colors=(), typography=(), icons=(), locales=(('en', 'English'),),
           default_locale='en', variables=(), components=None, meta_screens=None,
           screen_shown_action=False, collect_answers=False):
    """The document.

    `screen_shown_action=True` sets `screenShownAction: true` ("Send screen shown events"): the
    flow then sends the custom action `adapty_screen_shown` with the screen name on each screen
    show, and the app must handle it. Leave it off unless the user asks for it.

    `collect_answers=True` writes the root `analytics: {collectAnswers: true}`: Adapty stores the
    quiz answers with each profile. Pass it only when the user asked for it in this conversation,
    and tell them to check their privacy disclosures; the default writes no `analytics` key.

    `colors` is `(id, name, light, dark)` tuples; leave `dark` off to show light in dark mode.
    `light`/`dark` is a `#RRGGBB` string or a layer
    stack — `gradient(...)`, `image_fill(...)`, `fill(hexval=...)`, concatenated — so a fill bound
    to the style can be a gradient in light mode and a photo under a scrim in dark. Bind a layered
    style from fills and borders; text and other colour positions want a single-colour style.

    `_meta.icons` is DERIVED, not authored: every icon the tree uses is declared here from the
    trusted markup in `icons.py`. Used-here-declared-there is a two-place binding whose second
    place is invisible to every gate this skill can run, which is exactly what this module exists
    to make unrepresentable. Pass `icons=` only for an entry that cannot be derived — a custom
    icon of your own; an explicit entry wins over a derived one.

    `_meta.screens` defaults to EMPTY, which is correct when rewriting a flow -- it is
    builder-owned bookkeeping and you should merge the live value in rather than inventing one.
    For a NEW flow, pass `meta_screens=predeclare(screen_id, [product_ids])` so it previews on a
    device without being published first -- or a LIST of `predeclare()` results, one per screen
    that binds products, which is merged here.

    Every input's `font.preset` must be declared in `typography` -- inputs default to `body` --
    because `flows config validate` refuses an undeclared one, so this raises.
    """
    if not isinstance(screen_shown_action, bool):
        raise ValueError(f'screen_shown_action must be True or False, got '
                         f'{screen_shown_action!r}: the publish refuses a screenShownAction '
                         f'that is not a boolean')
    declared = [c for c, _ in locales]
    written = set()

    def _codes(o):
        if isinstance(o, dict):
            if o.get('_localizable') and isinstance(o.get('values'), dict):
                written.update(o['values'])
            for v in o.values():
                _codes(v)
        elif isinstance(o, list):
            for v in o:
                _codes(v)

    _codes(list(screens))
    _codes(components if components is not None else {})
    stray = sorted(written - set(declared))
    if stray:
        raise ValueError(
            f'locale value(s) written for {", ".join(stray)} but only {declared} declared. '
            'A value under an undeclared code renders nowhere. You wrote it, so declare it: '
            'pass locales=(("en", "English"), ("ru", "Russian"), …) — do not ship it as a '
            'warning for someone else to clear up.')

    # A code outside `language[-Script][-REGION]` is refused at publish (`invalid_locale_code`).
    # `verify-config.py` reports the same shape for codes in a config you fetched.
    for code in declared:
        if not LOCALE_CODE.fullmatch(str(code)):
            raise ValueError(
                f'locale code {code!r} is not `language[-Script][-REGION]` (`en`, `pt-BR`, '
                f'`zh-Hans`, `es-419`); the publish refuses it.')

    # The generated runtime script writes an element id with every character outside
    # [A-Za-z0-9_$] turned into `_`, so two different ids that come out the same collide there,
    # and the publish refuses the flow. One script per flow, so a reused id collides in it too.
    seen_ids = {}
    script_names = {}
    for s_ in screens:
        for eid in (s_.get('elements') or {}).get('map', {}):
            name = re.sub(r'[^A-Za-z0-9_$]', '_', str(eid))
            if script_names.setdefault(name, eid) != eid:
                raise ValueError(
                    f'element ids {script_names[name]!r} and {eid!r} are the same name in the '
                    f'generated runtime script, which writes each character outside '
                    f'[A-Za-z0-9_$] as `_`; the publish refuses the flow. Use `eid()` or an '
                    f'`Ids()` instance.')
            if eid in seen_ids:
                raise ValueError(
                    f'element id {eid!r} is used on both {seen_ids[eid]!r} and '
                    f'{s_.get("id")!r}. There is one generated script per flow, so the second '
                    f'declaration collides with the first — use ONE Ids() instance for the '
                    f'whole document.')
            seen_ids[eid] = s_.get('id')

    # Same script surface, one tier down: these are the heads of `<customId>.value` and
    # `<groupId>.selectedOptionId`, and they are the ids an author actually types.
    for s_ in screens:
        for g in s_.get('selectableGroups') or []:
            if g.get('id') and not _IDENT.fullmatch(str(g['id'])):
                raise ValueError(
                    f'groupId {g["id"]!r} has a character outside [A-Za-z0-9_]; it is the head '
                    f'of `{g["id"]}.selectedOptionId` in the generated script.')
        for eid, e in ((s_.get('elements') or {}).get('map') or {}).items():
            cid = (e.get('props') or {}).get('customId')
            if cid and not _IDENT.fullmatch(str(cid)):
                raise ValueError(
                    f'customId {cid!r} on {eid} has a character outside [A-Za-z0-9_]; it is the '
                    f'head of `{cid}.value` in the generated script.')
    for v in variables:
        vid = v.get('id') if isinstance(v, dict) else None
        if vid and str(vid) not in device_locale.CODES and not _IDENT.fullmatch(str(vid)):
            raise ValueError(f'variable id {vid!r} has a character outside [A-Za-z0-9_]; it is '
                             f'emitted as an identifier in the generated script.')

    # Every condition variable must resolve to something this document produces. The publish
    # refuses an id that resolves to nothing (`unknown_variable_ref`, with the path of the
    # node). It is checked here rather than in `when()` because only the whole document knows
    # what produces what.
    #
    # A `variable` span in RICH TEXT is refused the same way; the span check after this one
    # covers a span whose id has no dot.
    INPUT_TYPES = ('text-input', 'email-input', 'password-input', 'number-input',
                   'phone-input', 'date-picker', 'time-picker', 'date-time-picker',
                   'wheel-range-picker')
    produced, group_ids, product_ids = set(), set(), set()
    for s in screens:
        for e in s.get('elements', {}).get('map', {}).values():
            p = e.get('props') or {}
            if e.get('type') in INPUT_TYPES and p.get('customId'):
                produced.add(p['customId'])
            if p.get('customId'):
                produced.add(p['customId'])
            if isinstance(p.get('product'), dict) and p['product'].get('id'):
                product_ids.add(p['product']['id'])
        for g in s.get('selectableGroups') or []:
            group_ids.add(g['id'])
    custom_vars = {v['id'] for v in variables if isinstance(v, dict) and v.get('id')}

    # Screen names identify screens for the app, so a repeat (or a hand-built screen with no
    # name) is refused here, as the publish refuses it.
    for issue in localization.screen_name_issues(screens):
        if issue['problem'] == 'duplicate':
            raise ValueError(f'screen {issue["screenId"]!r}: the name {issue["name"]!r} is also '
                             f'the name of screen {issue["duplicateOf"] + 1}. Screen names are '
                             f'unique in a flow (case-sensitive): give it another name')
        screen_name(screens[issue['index']].get('caption'), issue['screenId'])

    # Two inputs answering to one customId make `<id>.value` ambiguous: the codegen emits one
    # variable name for both, so whichever is declared second silently wins and a gate reads a
    # field the user is not looking at. No gate downstream sees this -- the document is
    # perfectly well-formed.
    dupes, seen_cids = set(), set()
    for s in screens:
        for e in s.get('elements', {}).get('map', {}).values():
            cid = (e.get('props') or {}).get('customId')
            if cid and e.get('type') in INPUT_TYPES:
                if cid in seen_cids:
                    dupes.add(cid)
                seen_cids.add(cid)
    if dupes:
        raise ValueError(
            f'customId {sorted(dupes)} is on more than one input element. `<customId>.value` '
            f'is one variable, so the fields collide and a condition reads whichever the '
            f'generator emitted last — give each input its own id.')

    unresolved = set()
    for s in screens:
        # The rules of a conditional background compile like a visibility condition.
        rule_trees = [r['when'] for r in (s.get('props') or {}).get('fillRules') or []
                      if isinstance(r, dict) and r.get('when')]
        for e in ([{'props': {'visibility': {'type': 'conditional', 'condition': t}}}
                   for t in rule_trees] + list(s.get('elements', {}).get('map', {}).values())):
            trees = []
            vis = (e.get('props') or {}).get('visibility')
            if isinstance(vis, dict) and vis.get('type') == 'conditional' and vis.get('condition'):
                trees.append(vis['condition'])
            for st in e.get('states') or []:
                if isinstance(st, dict) and st.get('condition'):
                    trees.append(st['condition'])
            # A conditional-text `switch` (switch_rich) is COMPILED, not rendered, so an
            # unresolved id there is refused exactly like a visibility condition
            # (`unknown_variable_ref` at the path of the predicate). A `variable` SPAN in the
            # same `props.content` is refused too, but this check reads only the switch.
            for prop in (e.get('props') or {}).values():
                if not (isinstance(prop, dict) and prop.get('_localizable')):
                    continue
                for lv in (prop.get('values') or {}).values():
                    if isinstance(lv, dict) and lv.get('type') == 'switch':
                        trees.append(lv)
            for tree in trees:
                for vid in _condition_var_ids(tree, set()):
                    if vid == sdk_version.VARIABLE_ID and vid not in custom_vars:
                        continue
                    head = vid.split('.')[0]
                    if vid in SYSTEM_VARIABLES and vid not in custom_vars:
                        continue
                    if (vid in custom_vars or vid in device_locale.CODES or head in produced
                            or head in group_ids
                            or head in product_ids):
                        continue
                    unresolved.add(vid)
    # `sdk.version` works only as the left of `>=` / `<` with a threshold, in a condition.
    sdk_issue = next(sdk_version.issues(screens, components, custom_vars), None)
    if sdk_issue:
        code, path, message = sdk_issue
        raise ValueError(f'{path}: {message} ({code})')
    # A system variable compared with a value the SDK never reports fails the service's type
    # check (`invalid_system_variable_value`); one in text or written by `setVariable` is refused
    # too. Walk every screen, conditional actions included.
    for o in _walk_dicts(screens):
        t = o.get('type')
        if t in ('==', '!='):
            for var, other in ((o.get('left'), o.get('right')), (o.get('right'), o.get('left'))):
                vid = var.get('variableId') if isinstance(var, dict) else None
                if (vid in SYSTEM_VARIABLES and vid not in custom_vars
                        and isinstance(other, dict) and other.get('type') == 'const'
                        and other.get('value') not in SYSTEM_VARIABLES[vid]):
                    raise ValueError(f'{vid} is compared with {other.get("value")!r}, which the '
                                     f'SDK never reports; use one of {SYSTEM_VARIABLES[vid]}.')
        if (t == 'variable' and isinstance(o.get('attrs'), dict)
                and o['attrs'].get('variableId') in SYSTEM_VARIABLES):
            raise ValueError(f'{o["attrs"]["variableId"]} is in text; a system variable works '
                             f'only in conditions and in a custom element\'s toView row.')
        if t == 'setVariable' and isinstance(o.get('payload'), list):
            for asg in o['payload']:
                left = asg.get('left') if isinstance(asg, dict) else None
                if isinstance(left, dict) and left.get('variableId') in SYSTEM_VARIABLES:
                    raise ValueError(f'setVariable writes {left["variableId"]}, which is '
                                     f'read-only.')
    locale_issue = next(device_locale.issues(screens, components,
                                            device_locale.CODES.keys() - custom_vars), None)
    if locale_issue:
        code, path, message = locale_issue
        raise ValueError(f'{path}: {message} ({code})')
    if unresolved:
        raise ValueError(
            f'condition variable(s) {sorted(unresolved)} resolve to nothing in this document. '
            f'The publish refuses it (unknown_variable_ref, "Variable ... is not declared in '
            f'the flow"). Produce it — an input '
            f'element with that customId, a selectableGroup with that id, a bound product — or '
            f'declare it in variables=(...).')
    # A `variable` span whose id has no dot is a variable of `variables=(...)`, a bare product
    # field or a timer part. Any other one is refused at publish (unknown_variable_ref, "Text
    # variable ... is not declared in the flow"): a formula used in text and not declared.
    # A dotted id (`<customId>.value`, a product's field) is left to the publish.
    span_ok = custom_vars | set(PRODUCT_VAR_NAMES) | set(TIMER_TEXT_VARS)
    for o in _walk_dicts([screens, components or {}]):
        attrs = o.get('attrs') if o.get('type') == 'variable' else None
        vid = attrs.get('variableId') if isinstance(attrs, dict) else None
        if (isinstance(vid, str) and vid and '.' not in vid and 'productRef' not in attrs
                and vid not in span_ok):
            raise ValueError(
                f'text variable {vid!r} is not declared in variables=(...). The publish refuses '
                f'it (unknown_variable_ref, "Text variable ... is not declared in the flow"). '
                f'Pass the variable you built, a formula() result included, in variables=(...).')

    # Values only the app knows (`app_value()`). Each rule is one the transform service also
    # enforces or warns on; here they raise, because a document you are writing now has no excuse.
    seen_vids = set()
    for v in variables:
        vid = v.get('id') if isinstance(v, dict) else None
        if vid in seen_vids:
            raise ValueError(f'variable id {vid!r} is declared twice in variables=(...).')
        seen_vids.add(vid)
    external = _external_ids(variables)
    app_set = {v['id']: v.get('name') for v in variables if is_app_set(v) and v.get('id')}
    for v in variables:
        if not isinstance(v, dict):
            continue
        if v.get(APP_SET_KEY) is True and not is_app_set(v):
            raise ValueError(f'variable {v.get("name")!r} carries {APP_SET_KEY}: true but its '
                             f'valueType is {v.get("valueType")!r}; the app sets only a string, '
                             f'a number or a boolean. Build it with app_value().')
        if v.get('external') is not True:
            continue
        if v.get('valueType') not in _TAG_VALUE_TYPES:
            raise ValueError(f'variable {v.get("name")!r} is a {v.get("valueType")} with '
                             f'external: true, the legacy custom tag field, which only a string '
                             f'carries. A value the app sets carries {APP_SET_KEY}: true and no '
                             f'external. Build it with app_value().')
        issue = tag_name_issue(v.get('name'))
        if issue:
            raise ValueError(f'custom tag name {v.get("name")!r} is {issue} '
                             f'(custom_tag_invalid_name). Build it with app_value().')
    for v in variables:
        if is_app_set(v) and v.get('valueType') == 'string' and v.get('external') is not True:
            issue = tag_name_issue(v.get('name'))
            if issue:
                raise ValueError(f'app-set string {v.get("name")!r} is {issue} as a custom tag: '
                                 f'the builder refuses it, and the publish drops its tag and '
                                 f'fallback from the text. Build it with app_value().')
    if app_set:
        names = [v.get('name') for v in variables if isinstance(v, dict)]
        shared = sorted({n for n in external.values() if names.count(n) > 1})
        if shared:
            raise ValueError(
                f'custom tag name(s) {shared} are also used by another variable '
                f'(custom_tag_duplicate_name): both would publish as the same SDK tag, so the '
                f'app value would land in the other variable\'s text too.')
        shared = sorted({n for n in app_set.values() if names.count(n) > 1})
        if shared:
            raise ValueError(f'app-set variable name(s) {shared} are also used by another '
                             f'variable. Give each app-set variable a unique message name.')
    for where, m in ([(f'screen {s_.get("id")!r}', (s_.get('elements') or {}).get('map') or {})
                      for s_ in screens]
                     + [(f'component {cid!r}', (c or {}).get('map') or {})
                        for cid, c in (components or {}).items()]):
        for e in m.values():
            for it in e.get('interactions') or []:
                if not (isinstance(it, dict) and it.get('trigger') == APP_VALUE_TRIGGER):
                    continue
                if where.startswith('component'):
                    raise ValueError(
                        f'{where}: element {e.get("id")!r} has an On app value route. The '
                        f'publish refuses one in a reusable component; put it on a screen.')
                if it.get('variableId') not in app_set:
                    raise ValueError(
                        f'{where}: the On app value route of {e.get("id")!r} names '
                        f'{it.get("variableId")!r}, which is not an app-set variable of '
                        f'variables=(...). The publish refuses it; build the variable with '
                        f'app_value().')
    for s_ in screens:
        if _app_value_only_way_on(s_, components or {}):
            raise ValueError(
                f'screen {s_.get("id")!r} moves on only when the app answers (On app value). '
                f'With an SDK that has no app messages, or an app that never sends, the user '
                f'stays on it. Give it a way on that does not wait for the app: a button, a '
                f'timer or on_appear() with a delay.')

    color_ids = [c[0] for c in colors]
    typo_ids = [t[0] for t in typography]
    for label, ids in (('colour', color_ids), ('typography preset', typo_ids)):
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        if repeated:
            raise ValueError(f'{label} id(s) {repeated} declared twice; one entry is unreachable.')
    clash = sorted(set(color_ids) & set(typo_ids))
    if clash:
        raise ValueError(
            f'theme id(s) {clash} name both a colour and a typography preset. The device reads '
            f'`theme` as one keyed container and fails with "Duplicate Key", so the flow will not '
            f'open, and no other gate sees it. Rename one side (e.g. a colour `ctaFill` beside a '
            f'preset `ctaLabel`).')

    # An INPUT whose preset the theme does not declare: `flows config validate` refuses the
    # flow. An input carries `body` without being asked, so a theme whose presets all have
    # other names meets this without anyone having written the id. (`verify-config.py` errors
    # on any element's undeclared preset; inputs are the case raised here.)
    undeclared = [(e, t, p) for e, t, p in _presets_used(screens, components, INPUT_TYPES)
                  if p not in typo_ids]
    if undeclared:
        shown = ', '.join(f'{e} ({t}) uses {p!r}' for e, t, p in undeclared[:6])
        more = f' and {len(undeclared) - 6} more' if len(undeclared) > 6 else ''
        raise ValueError(
            f'input typography preset(s) {sorted({p for _, _, p in undeclared})} are not '
            f'declared: {shown}{more}. `flows config validate` refuses the flow. Declare each '
            f'in typography=(...), e.g. ("body", "Body", 16, "regular"), or pass the input a '
            f'preset= you declared; every input defaults to "body".')

    # Show/hide and select-product actions name ELEMENTS by id. One naming nothing is a tap
    # that does nothing, and no check sees it.
    every_id = set()
    for m in _element_maps(screens, components):
        every_id.update(m)
    dangling = sorted({(owner, t) for owner, t in _element_targets_used(screens, components)
                       if t not in every_id})
    if dangling:
        raise ValueError(
            'action target(s) name no element in this document: '
            + ', '.join(f'{t!r} (from {o})' for o, t in dangling)
            + '. Pass the node itself, show_elements([sheet]), or the id it was built with.')
    # A startLoader reaches loaders on its own screen only; any other target never starts.
    for m in _element_maps(screens, components):
        for owner, e in m.items():
            for a in _walk_dicts(e.get('interactions') or []):
                if a.get('type') != 'startLoader':
                    continue
                for t in (a.get('payload') or {}).get('elements') or []:
                    if (m.get(t) or {}).get('type') != 'loader':
                        raise ValueError(
                            f'start_loader({t!r}) from {owner}: the target must be a loader '
                            f'on the same screen; startLoader starts nothing else.')
    # An adaptive container that does not turn the way it reads: in a state, on a free or
    # spread container, or turning into its own direction. Validate is quiet on a state's copy.
    for m in _element_maps(screens, components):
        for owner, e in m.items():
            issues = adaptive_issues(owner, e)
            if issues:
                raise ValueError(f'{issues[0]}. Build it with stack(..., adaptive=True).')

    meta_icons = _resolve_icons(screens, components, icons)
    theme_colors = [_theme_color(c) for c in colors]
    _check_layered_styles(theme_colors, typography, screens, components)

    doc = {
        'schemaVersion': localization.MIN_SOURCE_VERSION,
        'locales': [{'id': c, 'code': c, 'name': n} for c, n in locales],
        'defaultLocale': default_locale,
        'variables': list(variables),
        'components': components if components is not None else {},
        'theme': {
            'colors': theme_colors,
            'typography': [_typo(t) for t in typography],
        },
        '_meta': {'icons': meta_icons, 'fonts': [],
                  'screens': _merge_meta_screens(meta_screens)},
        'screens': list(screens),
    }
    if screen_shown_action:
        doc['screenShownAction'] = True
    if collect_answers is not False:
        if collect_answers is not True:
            raise TypeError(f'config collect_answers is True or False, got {collect_answers!r}: '
                            'any other value reads as off on the device')
        doc['analytics'] = {'collectAnswers': True}
    _declare_formula_products(doc)
    found = formulas.issues(doc)
    if found:
        raise ValueError('the publish would refuse these formula or date variables: '
                         + '; '.join(f'{m} ({c} at {w})' for c, w, m in found))
    out, dropped = localization.catalog(doc)
    if dropped:
        raise ValueError(
            'the localization catalog would DROP values you wrote: '
            + '; '.join(f'{w["path"]}: {w["message"]}' for w in dropped)
            + ' Give every locale of a conditional text the same cases, in the same order.')
    return catalog_data(out)


def _declare_formula_products(doc):
    """As the Flow Builder does: each catalog product whose price a formula reads gets a row with
    no offer and no plan on every screen that reads the formula, in the registry and in
    `_meta.screens`. A screen that has such a row keeps it as it is."""
    reads = formulas.read_formulas(doc)
    meta = doc['_meta']['screens']
    for i, scr in enumerate(doc['screens']):
        sid = scr.get('id')
        pids = []
        for v in doc['variables']:
            if (isinstance(v, dict) and v.get('id') in reads.get(sid, ())
                    and isinstance(v.get('expression'), str)):
                pids += [p for p in formulas.catalog_products(v['expression'], doc)
                         if p not in pids]
        registry = list(scr.get('products') or [])
        rows = list((meta.get(sid) or {}).get('products') or [])
        for pid in pids:
            if {'id': pid} not in registry:
                registry.append({'id': pid})
            if not any(formulas.base_row_product(r) == pid for r in rows):
                rows.append({'id': pid, 'flowProductId': flow_product_id(sid, pid)})
        if pids:
            doc['screens'][i] = {**scr, 'products': registry}
            meta[sid] = {**(meta.get(sid) or {}), 'products': rows}


def _merge_meta_screens(meta_screens):
    """`_meta.screens` from one `predeclare()` result or a list of them."""
    if not meta_screens:
        return {}
    parts = [meta_screens] if isinstance(meta_screens, dict) else list(meta_screens)
    out = {}
    for i, part in enumerate(parts):
        if not isinstance(part, dict):
            raise TypeError(f'meta_screens item {i} is {type(part).__name__}; pass predeclare() '
                            f'results -- one dict, or a list of them')
        for sid, decl in part.items():
            if sid in out and out[sid] != decl:
                raise ValueError(
                    f'meta_screens declares screen {sid!r} twice, differently. Pass every '
                    f'product of a screen to ONE predeclare() call: predeclare(scr["id"], '
                    f'scr["products"]).')
            out[sid] = decl
    return out


def _element_maps(screens, components):
    maps = [((s or {}).get('elements') or {}).get('map') or {} for s in screens]
    maps += [((c or {}).get('map') or {}) for c in (components or {}).values()]
    return maps


def _presets_used(screens, components, types):
    """`(element id, type, preset)` for every `font.preset` on an element of `types`, state
    overrides included."""
    out = []
    for m in _element_maps(screens, components):
        for el_id, e in m.items():
            if e.get('type') not in types:
                continue
            for props in [e.get('props') or {}] + list((e.get('propsByState') or {}).values()):
                font = props.get('font') if isinstance(props, dict) else None
                if isinstance(font, dict) and isinstance(font.get('preset'), str):
                    out.append((el_id, e.get('type'), font['preset']))
    return out


def _element_targets_used(screens, components):
    """`(element id, target id)` for every element an action names, nested actions included."""
    out = []
    for m in _element_maps(screens, components):
        for el_id, e in m.items():
            for a in _walk_dicts(e.get('interactions') or []):
                payload = a.get('payload')
                if not isinstance(payload, dict):
                    continue
                if a.get('type') in ('showElement', 'hideElement'):
                    out += [(el_id, t) for t in payload.get('elements') or []
                            if isinstance(t, str)]
                elif a.get('type') == 'selectProduct' and isinstance(payload.get('element'), str):
                    out.append((el_id, payload['element']))
    return out


def _used_icons(screens, components):
    """Every `(name, weight, type)` the tree actually draws, in first-seen order.

    Walks whole documents rather than element props alone: an icon rides on a `text` element's
    `leadingIcon` and inside a `component` global just as legitimately as on an `icon` element,
    and a declaration that covers only the obvious site is the two-place binding failing quietly.
    """
    seen, out = set(), []

    def walk(node):
        if isinstance(node, dict):
            for key in ('icon', 'leadingIcon'):
                ic = node.get(key)
                if isinstance(ic, dict) and isinstance(ic.get('name'), str) and ic['name']:
                    key3 = (ic['name'], ic.get('weight', 'regular'), ic.get('type', 'phosphor'))
                    if key3 not in seen:
                        seen.add(key3)
                        out.append(key3)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(list(screens))
    walk(components if components is not None else {})
    return out


def _resolve_icons(screens, components, declared):
    """`_meta.icons` for what the tree uses, with the author's own entries taking precedence."""
    entries, by_key = [], {}
    for entry in declared:
        if isinstance(entry, str):
            entry = icons.icon_meta(entry)
        elif isinstance(entry, tuple):
            entry = icons.icon_meta(*entry)
        by_key[(entry['name'], entry.get('weight', 'regular'))] = entry
        entries.append(entry)
    for name, weight, kind in _used_icons(screens, components):
        if (name, weight) in by_key:
            continue
        if kind == 'custom':
            # Any name can be custom as long as an entry carries its markup; the five the
            # Builder publishes resolve here, and anything else is the author's to supply.
            try:
                entry = icons.custom_icon_meta(name)
            except ValueError as exc:
                raise ValueError(
                    f'custom icon {name!r} is used but has no markup to declare — {exc}. Pass '
                    f'the entry yourself: config(icons=[{{"name": {name!r}, "weight": '
                    f'"regular", "raw": "<svg…>"}}]).') from None
        else:
            entry = icons.icon_meta(name, weight)
        by_key[(name, weight)] = entry
        entries.append(entry)
    return entries
