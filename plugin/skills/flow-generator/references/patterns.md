# Reusing patterns

Where to get a working shape from, what is safe to lift, and the minimal skeletons for the
composites you cannot guess.

Read this when a request names something the input flow does not already contain. If the input
already has one, copy that instead — it is better than anything here.

## Where to source a pattern, in order

1. **The input flow itself.** Always first. Its ids, theme, fonts and products are already
   consistent, so a shape lifted from one of its screens needs no repair. Copy the block,
   change the copy and the ids, keep everything else. A screen that renders today is the
   strongest evidence available about the format.
2. **Another of the user's own flows in the same app.** `adapty flows list --app <APP_UUID>`,
   then `flows config get` the one that has the shape you need — no need to ask for an export.
   Same app means products and custom fonts still resolve; see the break list below for what
   does not.
3. **`component-catalog.json`, which ships in this directory.** The builder's own premade set,
   70 templates with named slots, covering every family the Flow Builder's element menu offers:

   | family | ids |
   | :--- | :--- |
   | products | `prod-vertical-list`, `prod-horizontal-list`, `prod-carousel`, `prod-feature-carousel`, `prod-feature-cards`, `prod-banner-list` |
   | buttons | `btn-base`, `btn-secondary`, `btn-sub`, `btn-trial`, `btn-pulse`, `btn-next`, `btn-back`, `btn-close`, `btn-links` |
   | inputs | `inp-text`/`-email`/`-password`/`-number`/`-phone`, `pick-date`/`-time`/`-date-time` |
   | selectables | `trial-toggle`, `checkbox-with-text`, `toggle-with-text`, `tabs-*`, `quiz-*`, `chk-*` |
   | lists | `list-icons`, `list-images`, `list-icon-cards`, `list-image-cards`, `list-comparison`, `list-timeline` |
   | social proof | `ue-review`, `ue-review-carousel`, `ue-rating`, `ue-app-rating`, `ue-social-proof` |
   | the rest | `footer`, `sliding-sheet`, `carousel`, `bottom-sheet`, `badge`, `loader-spinner`, `loader-loader`, four timers, `video-hero`/`video-card` |

   **Query it, never read it whole.** The file is ~790KB (~198k tokens) and every template in
   it is a full element tree. Two commands are all you need, and both are cheap:

   ```bash
   # the whole inventory — id, caption, keywords, fillable slots — ~1.1k tokens for all 70
   jq -r '.components[] | "\(.id)\t\(.caption)\t[\(.keywords|join(" "))]\t\(if .slots|length>0 then (.slots|keys|join(",")) else "-" end)"' \
     references/component-catalog.json

   # then ONE entry, once you know which — median ~590 tokens, worst ~4.3k
   jq '.components[]|select(.id=="footer")' references/component-catalog.json
   ```

   Read the inventory first. An id alone does not say what a component is — `btn-trial` is the
   button *with a subtitle*, not a trial offer — so guessing from ids is what sends you into the
   templates, which is the one thing that costs real context.

   Each entry carries `slots`, `keywords` and an **`agent_allowed`** flag. Respect it. Filling a
   template's slots beats assembling a skeleton below, because the template's internal wiring is
   already correct — and because its geometry is the builder's own. Measured: given no template,
   three independent agents each built a back control at **40x40**, under both the 44pt iOS and
   48dp Android minimum tap target; the premade is 48x48. Nothing in this skill states a minimum,
   so a hand-built control is only as good as the number the agent picked.

   **A template is in the EXPORT shape — `children`, no ids — so it cannot go into `screen()` as
   it stands.** `flowkit.from_catalog()` converts one: it mints every id, fills the `""`
   placeholder ids on interactions and actions, and renames the template's own group so two
   templates on one screen do not share it.

   ```python
   entry = next(c for c in catalog['components'] if c['id'] == 'prod-vertical-list')
   nodes = fk.from_catalog(entry, group_id='plans', items=[
       {'title': 'Annual',  'details': 'Billed yearly',  'product_id': '<uuid>'},
       {'title': 'Monthly', 'details': 'Billed monthly', 'product_id': '<uuid>'}])
   cta = fk.from_catalog(entry_for('btn-sub'), fills={'label': 'Start now'})
   ```

   Pass the **whole entry** — `fills=` writes a top-level slot, `items=` writes one dict per
   repeat and truncates the template to that many, and both run before the conversion because a
   slot path addresses `children` while the authoring shape uses `_children`. `items=` also makes
   exactly one repeat the default: every repeat is a copy of a unit that starts selected, so
   without that rule a three-card group has three defaults and the selection never moves.

   **What the templates deliberately do NOT carry.** Product cards ship **unbound** (`product.id`
   is `""`) with no price, discount or trial copy — bind real products from `adapty products
   list`, or leave them and say in your report that the user must choose them in the builder
   before the flow can publish. Inputs and selectables ship an **empty `customId`**, which
   silently untracks them; each has a `custom_id` slot, so fill it.

4. **The skeletons in this file.** Last resort. They are minimal and carry no theme, so every
   `colorId`, `font.preset` and id in them has to be replaced with the input's own before use.

A radio, a toggle, a checkbox and a segmented tab bar all exist as catalog components. Hand-building
one ships a radio whose dot is filled at rest, so it looks selected on every
card. Check the catalog first.

Never source a shape from memory of some other flow. The vocabulary is per file: `theme` ids,
`selectableGroups` ids and `customId`s are all local, and a remembered id is a dangling
reference that passes a shape check and renders nothing.

## What is safe to lift, and what breaks

[Copy flows & screens](https://adapty.io/docs/copy-flows.md) enumerates what breaks when a
screen crosses flows. Treat it as the authority — the same five categories break when you lift
a block by hand:

| Category | What happens |
| :--- | :--- |
| **Variables** | Text bindings, conditions and actions stop resolving. A `<customId>.value` or `<groupId>.selectedOptionId` means nothing in a flow with no such producer. |
| **Saved styles** | Elements lose their `colorId` / `font.preset` — those ids live in the destination's `theme`, which does not have them. |
| **Navigation actions** | `navigate` payloads lose their destination. A `scr_…` id from another flow is a dangling target and a publish blocker. |
| **Localizations** | Only locales both flows share keep their values. Everything else falls back to the destination's default locale. |
| **Products and custom fonts** | Same app keeps them; a different app breaks both. Product declarations are builder-owned regardless — see [`products.md`](products.md). A whole flow goes to another app with `flows duplicate --to-app`, which removes the products and adds the fonts ([history.md → Copy a flow to another app](history.md#copy-a-flow-to-another-app)). |

So, concretely:

**Safe to lift** — element `type` and nesting, `layout` / `padding` / `margin` / sizing shapes,
`propsByState` structure, rich-text node structure, `interactions` structure, and the composite
skeletons below.

**Never lift** — `_meta.screens[].products[]` entries and any `flowProductId`; asset `id`/`url`
pairs; `colorId` / `font.preset` / `font.family.id` values; `navigate` target ids; any
`variableId` whose producer you are not also bringing.

**Rewrite on arrival** — every element `id`, and every `groupId` / `customId` that has to be
unique on its screen.

## Skeletons

Provenance: distilled from the front-format fixtures of Adapty's own builder transformer,
except for the tabs skeleton, which comes from a flow that rendered. They are **minimal by
design** — no `theme`, no `_meta`, no envelope — so treat them as shape, not as content. Fill in
sizing, fills and typography from the input flow's own conventions.

A fixture is weaker evidence than it looks. It proves only what its own test needed, so a prop
absent from one is not a prop the builder tolerates — that inference breaks the tabs
render. Where a skeleton here disagrees with a flow you have seen render, the render wins.

## One caution about version skew

These shapes come from fixtures whose `schemaVersion` is absent, `2`, `6` or `8.0`, while a
current export carries `9`. The element and group vocabulary matches, which is why they are
here — but do not import a fixture's envelope, and do not change the input's `schemaVersion`
to match one. Carry the input's own value through untouched.

### A toggle

There is no `toggle` *element* — the group type is what makes it one — but the member is a
**`selectable`**, and that part is not optional.

```json
"selectableGroups": [{"id": "notifications", "type": "toggle"}]
```
```json
{"id": "el_…", "type": "selectable",
 "props": {"groupId": "notifications", "default": true, "customId": "trip_updates",
           "layout": {…}},
 "states": [{"id": "selected", "type": "system"}],
 "propsByState": {"selected": {"fill": {…}}}}
```

> **Never a `type: "stack"` member.** `StackProps`
> has no `groupId` and no `default`, so a stack carrying them is not a group member: the props are
> ignored, it never receives the `selected` state, and **tapping it does nothing**. The failure is
> silent — the config saves, passes a schema check, and renders, and the switch does not flip.
> `references/verify-config.py` fails on it.
>
> Verified against real exports, the member type is dictated by the group: `product` for a
> product group, `selectable` for `single_choice` / `multi_choice` / `toggle`, `tab-item` inside
> tabs. Nothing else is a member.

Swap `type` to `single_choice` for pick-one, `multi_choice` for pick-several. The element does
not change — only the group type and how many members carry `default`.

**Style both states, and remember you cannot check this in a preview.** An iOS-style switch needs
its track fill *and* its knob position to change, and `layout` is a prop like any other, so both go
in `propsByState`:

```json
"props":          {"layout": {"direction": "horizontal", "alignH": "start",  …}, "fill": [grey]},
"propsByState":   {"selected": {"layout": {"direction": "horizontal", "alignH": "end", …},
                                "fill": [accent]}}
```

Style only the track and you get a switch that never visibly flips. And `config preview` **ignores
toggle-group selection** — `default` true and false render byte-identical — so the
off state is all you will ever see there. Verify a toggle in the Adapty mobile app.

**A toggle cannot drive product selection by itself, and repeated toggling loses the selected
state.** The head-on binding cannot be done, and the standing
workaround is a **Conditional Action on the toggle's tap that re-asserts the selection** — if
toggle=true and selected=yearly → `Select product = yearly`, one case per plan. Wire it whenever a
toggle is supposed to switch plans, and note conditions of the form "if off → turn on" are
meaningless — just set the toggle on tap.

### Tabs

A five-element composite. Each `tab-item` is a group member.

**The group is `single_choice`, not `tabs`:**

```json
"selectableGroups": [{"id": "tabs", "type": "single_choice"}]
```

```
tabs                    props: {width, height, layout(+clipContent), position}
├── tab-bar             props: {fill, width, height, layout, padding, position, borderRadius}
│   ├── tab-item        props: {width, height, layout, default, groupId, padding,
│   │                           position, borderRadius}  + states + propsByState.selected
│   └── tab-item        same, default: false
└── tab-content-wrapper props: {width, height, position}
    ├── tab-content     props: {width, height, layout, position}
    └── tab-content     same
```

Every element carries `states` (`[]` is fine). The `tab-bar` children and the `tab-content`
children are positional: the *n*th item shows the *n*th content. Add or remove them in pairs, or
the mapping silently shifts.

**Verified by render**, not by diff: a three-tab paywall built from exactly these prop sets —
one product per tab — saves, round-trips 108 of 108 elements intact, and displays correctly
in the builder. Declaring the group `{"type": "tabs"}`, or stripping these props down to
`layout` alone, each produces a config the API accepts and the
builder cannot open. See [flow-schema.md trap 10](flow-schema.md) for why the two wrong
answers look well-sourced — and use `flows config preview` to check a skeleton you adapt from
here before you trust it.

### Tabs that switch plans

A segment bar in a reference — `Monthly | Yearly`, `Individual | Family`, `Plus | Premium` — is
the `tabs` composite **even when every segment is a plan**. Do not build it from `product`
elements styled as segments with one price line bound to `<group>.selectedProduct`. That shape
works on a device and renders identically, so nothing flags it — but it is not what the design
is, and the user opening the builder finds a product list where they drew tabs.

Put each plan inside its own panel:

```
tabs  (group "period", single_choice)
├── tab-bar → tab-item "Monthly" (default) · tab-item "Yearly"
└── tab-content-wrapper
    ├── tab-content: product (group "plan_monthly", default: true) ⟵ the plan's copy + price
    │                CTA → purchase "plan_monthly.selectedProduct"
    └── tab-content: product (group "plan_yearly",  default: true)
                     CTA → purchase "plan_yearly.selectedProduct"
```

```python
fk.tabs([fk.tab([label('Monthly')], [fk.single_plan(monthly_copy, product_id=MO, group_id='plan_monthly'),
                                     cta(fk.purchase('plan_monthly'))], default=True),
         fk.tab([label('Yearly')],  [fk.single_plan(yearly_copy, product_id=YR, group_id='plan_yearly'),
                                     cta(fk.purchase('plan_yearly'))])],
        group_id='period', item_selected={...}, bar_fill=..., bar_padding=..., bar_corner=...)
```

- **One `product` group per panel, each with one `default: true` member.** A single group
  shared across panels does not follow the tab: switching to *Yearly* leaves *Monthly*
  selected, and a CTA buying it buys the wrong plan.
- **The CTA lives inside each panel**, buying that panel's group — the real tabs export does
  exactly this, one buy button per panel. Only one panel shows, so it reads as one button.
- **If the design pins one shared CTA at the bottom, keep it there from inside the panels.** A
  `footer` sits at the screen root, outside the panels, so it cannot follow the tab. Instead make
  the screen `scrollable: false`, set `tabs`, the wrapper and every `tab-content` to `height:
  fill`, and give each panel `distribution: space-between` with the CTA as its last child — the
  panel then stretches to the bottom and its button lands where the design put it. This is the
  real tabs export's own height chain. It clips on a short phone, so name that as a device check.
  Only when the screen must scroll does the CTA move up under the price — say so in the report,
  and find that CTA in the render: on a screen that also has a pinned `footer`, it can land
  behind the footer or below the fold. Move the tab block up until the button shows above the
  footer.
- Declare every plan's product on the screen (`predeclare(screen_id, [MO, YR])`) and every
  group in `selectableGroups`: `period` as `single_choice`, each plan group as `product`.

Verified against the live transform service (`valid: true`) and by render. The catalog's
`tabs-segmented` is the bar to start from when the reference shows a rounded track.

**Two tab facts:** if **no `tab-item` carries `default: true`, no tab
renders at all** — always mark one. And a condition on the selected tab compares
`<group>.selectedOptionId` with the tab's **option ID**: a `tab-item` has no `optionId` or
`customId`, so it is the tab's element ID (`flowkit.option_ids(<tabs node>, <group>)`), never
its label ([trap 30](flow-schema.md#30-a-background-that-changes-with-a-condition-is-fillrules-on-the-screen-and-a-tab-compares-its-option-id-not-its-label)).

### A background that changes with the selected tab

The screen's own background, not a stack of full-screen images under conditional visibility:
screen `fillRules`, with `fill` as the Otherwise and a `fillTransition`
([trap 30](flow-schema.md#30-a-background-that-changes-with-a-condition-is-fillrules-on-the-screen-and-a-tab-compares-its-option-id-not-its-label)).
The Monthly tab is the default, so its image is the Otherwise; the Yearly tab gets a rule.

```python
bar = fk.tabs([fk.tab([label('Monthly')], monthly_panel, default=True),
               fk.tab([label('Yearly')], yearly_panel)],
              group_id='period', item_selected={...})
monthly_id, yearly_id = fk.option_ids(bar, 'period')
yearly_bg = fk.fill_rule(fk.eq(fk.ref('period.selectedOptionId'), yearly_id),
                         fk.image_fill(yearly_url, preview=yearly_preview, media_id=yearly_media_id))
fk.screen('scr_paywall', [bar, ...], caption='Paywall',
          fill_=fk.image_fill(monthly_url, preview=monthly_preview, media_id=monthly_media_id),
          fill_rules=[yearly_bg], fill_transition_=fk.fill_transition('fade', duration=300),
          selectable_groups=[{'id': 'period', 'type': 'single_choice'}, ...])
```

- **More branches are more rules, in order**; the first true one wins. Three tabs: the default
  tab's background is `fill_`, one rule for each other tab.
- **Each rule fill is opaque.** A scrim over a photo goes in the same rule, above the photo:
  `image_fill(...) + fill(hexval='#000000', opacity=40)`. A rule fill with transparency shows
  black behind it, not the Otherwise.
- **In an existing flow, read the option IDs from the fetched screen**:
  `fk.option_ids(<screen from flow.working.json>, '<group>')`, and keep the screen's `fill` as
  the Otherwise. A rule on a product group compares `<group>.selectedProduct`; on a quiz answer,
  `<group>.selectedOptionId` with the option's `customId`.
- **The render draws one branch:** the one of the preview selection. To see a rule's branch,
  render a throwaway copy with that tab or plan as the default, as for a toggle's on-state
  ([What a render cannot show you](preview.md#what-a-render-cannot-show-you)), and link that
  render in the closing callout's step 1. Only the switch and the fade are a device check.

### A progress bar

Lives in `components`, not on a screen, and is switched on per screen. **It is a real element,
not a drawing** — never fake it with a static filled `stack` (a partial bar) or a hand-built row of
step `stack`s. A lookalike renders in the preview but **does not advance** across screens and is not
wired to `props.progressBar`, so it silently ships a dead indicator — the same mistake as the
[fake carousel](#a-carousel--the-real-carousel-element-never-a-static-card-with-dots) and the fake
footer. If step dots are what the design shows, that is still this component, not a row of dot
stacks — but only the linear shape below has been verified on a device. `verify-config.py` warns on the dot-row shape.

**It sits above the screen.** A device draws the bar above the screen's content at full width,
wherever the screen's reference to it is; only the preview draws a reference nested in a row or a
card in place. Keep the reference where `screen(..., progress_bar=...)` puts it, at the top of the
screen; `verify-config.py` warns on a nested one.

**One bar per flow.** `components` holds a single progress bar, and every screen that shows it
points at the same segment. It advances on its own as the user moves through the screens that
have it switched on; nothing per screen says how far along they are. Build it with
`config(components=flowkit.progress_bar(track_color_id=…, color_id=…))` and switch it on per
screen with `screen(..., progress_bar='pb_progress')`. The device-verified shape it emits:

```json
"components": {"pb_…": {
  "map": {
    "el_bar":  {"id": "el_bar",  "type": "progress-bar",
                "props": {"type": "single-segment", "template": "linear",
                          "oneSegmentPerScreen": false,
                          "width": {"type": "fill"}, "height": {"type": "fixed", "value": 20},
                          "padding": {"left": 12, "right": 12, "top": 0, "bottom": 0}, "layout": {…}}},
    "el_seg":  {"id": "el_seg",  "type": "progress-bar-segment",
                "props": {"customId": "progress", "width": {"type": "fill"},
                          "height": {"type": "hug"}, "layout": {…}},
                "propsByState": {"completed": {"width": {"type": "fill"}, "height": {"type": "hug"}},
                                 "current":   {"width": {"type": "fill"}, "height": {"type": "hug"}},
                                 "upcoming":  {"width": {"type": "fill"}, "height": {"type": "hug"}}}},
    "el_load": {"id": "el_load", "type": "progress-bar-loader",
                "props": {"fill":  [{"type": "color", "color": {"type": "color-style", "colorId": "<TRACK>"}}],
                          "color": {"type": "color-style", "colorId": "<PROGRESS>"},
                          "width": {"type": "fill"}, "height": {"type": "fixed", "value": 8},
                          "borderRadius": {"tl": 9999, "tr": 9999, "bl": 9999, "br": 9999},
                          "duration": 300, "easing": "ease-in-out", "position": {"type": "relative"}}}},
  "hierarchy": {"id": "root", "children": [
    {"id": "el_bar", "children": [{"id": "el_seg", "children": [{"id": "el_load"}]}]}]}}}
```

Per screen, `screen(progress_bar=…)` puts `{"id": "pb_…", "type": "global"}` first in `hierarchy` and
sets `props.progressBar: {"enabled": true, "segment": "progress"}` — `segment` matches the segment's
`customId`. Screens that should not show it set `{"enabled": false}`. Only the loader takes a
`position`: the schema refuses one on the bar or the segment.

- **On the loader, `fill` is the empty track and `color` is the progress.** Set both to the same
  colour and the bar looks full on every screen. `verify-config.py` warns on that.
- **The segment carries no colour.** Its states hold sizes only; colouring the segment paints over
  the loader.
- **More segments do not make it advance.** One segment per screen, each screen pointing at its
  own, never moved on a device; nor did `multiple-segments` with `oneSegmentPerScreen`.
- **It counts the screen list, not the user's path.** A screen's fill is its place among all the
  screens with the bar on, in the flow's screen order, over their total; the preview draws that fill
  too. In a flow that branches, a user on a later branch starts part-way and the bar can end short
  of full. Keep the bar on the screens every user sees, switch it off on branch screens, and tell
  the user why before you build.

### On Appear: a screen that moves on by itself, an element that appears later

Both are actions of the screen's **On Appear**: an interaction with `trigger: "screen-appear"` on
any element of the screen. All of a screen's On Appear actions run each time it appears.
`fk.screen(..., on_appear=fk.on_appear(...))` puts the interaction on the first root element.

**A screen that moves on after a few seconds** (a splash, a "building your plan" screen) is a
`navigate` whose transition `delay` is the wait: `fk.auto_advance('scr_next', 3000)`.

```json
{"id": "int_appear", "trigger": "screen-appear", "actions": [
  {"id": "act_auto", "type": "navigate", "payload": {"type": "screen", "screen": "scr_next",
   "transition": {"type": "fadeThrough", "easing": "ease-in-out", "duration": 300, "delay": 3000}}}]}
```

- **The wait is 1 to 5000 ms.** Over 5000 the transition is unreadable and the screen moves on at
  once, and `none` carries no delay. A longer wait is a [timer](#a-timer-that-fires-an-action).
- **The screen stays live while it waits.** A button that navigates wins, Back cancels the wait,
  and so does anything that opens over the screen: a purchase, a restore, an alert, a link, a
  bottom sheet, a picker, Close. Closing it does not restart the wait, so the screen then stays
  until the user taps on; only coming back to the screen waits again.
- **It may end up to a second late,** so do not promise a wait to the split second.
- **Only `navigate` waits.** `navigateNext` from On Appear moves on at once. On a tap, the same
  `delay` holds the transition while taps do nothing, so keep it at 0 there.

**An element that appears after a wait or animates in by itself** (a close button after five
seconds, a headline that rises in) starts `visibility: hidden`, and On Appear shows it with
`payload.animation`: `fk.show_elements(['el_close'], animation=fk.element_animation('fade', delay=5000))`.

```json
{"id": "act_reveal", "type": "showElement", "payload": {"elements": ["el_close"],
 "animation": {"type": "fade", "duration": 300, "delay": 5000, "easing": "ease-out"}}}
```

| `type` | What the user sees | Extra key |
|---|---|---|
| `none` | The element appears at once. With a `delay` it fails the publish check (`output_schema_violation`), and so does a `duration` of 0: a wait is the `fade` above | |
| `fade` | It fades in | |
| `rise` | It fades in and moves up into place | `distance`, pt below its place, 1 to 200, 32 |
| `pop` | It fades in and grows into place | `scale` it starts from, 0.1 to 0.99, 0.8 |

- **Every type carries `duration`, `delay` and `easing`,** `none` too: `flows config validate`
  refuses one without them, and the device ignores them on `none`. `duration` and `delay` are
  whole ms, 0 to 60000; a `duration` of 0 is no motion. `easing` is `linear`, `ease-in`,
  `ease-out` or `ease-in-out`. The builder starts each at 300 ms, ease out.
- **The same `animation` works on `hideElement`,** and on a tap: a hint that fades out, a block
  that pops in when a plan is picked. A hide plays the motion backwards and keeps the element's
  space until it ends; then the content below jumps up, on iOS up to a second late. A show takes
  its space at once. So when hiding one block makes room for another, hide it with no `animation`.
- **A delayed reveal waits once per run of the flow, and may end up to a second late on iOS,**
  so steps less than a second apart can land together there. Back to the screen before the wait
  ends waits for the rest; after it, the element is there at once. While it animates in, it does not
  take taps.
- **It plays only on an element of the same screen,** outside a component and without a conditional
  visibility. Anywhere else the element shows at once, and `verify-config.py` warns. A bottom
  sheet keeps its own open and close.
- **A malformed `animation` is refused** (`invalid_action_payload`); `verify-config.py` errors on it.
- **Not the element's own `animation` prop,** which loops while the screen shows
  ([An element that keeps moving](#an-element-that-keeps-moving-pulse-waves-and-effects)): its
  `showAfterDelay` delays the loop, and the element itself shows at once.

**The preview never runs On Appear.** It draws the screen as it first appears: the element hidden,
the screen not moving on. To read what a reveal shows, render with `SETTLED=1 shoot.sh`: each
screen as it stands after its On Appear Show and Hide actions. The builder's canvas does not play
them either, so say the wait and the motion are checked on a device.

**An entrance is for an accent, never for the screen's content.** A hidden element is absent from
the builder's canvas and greyed in Layers, and nothing there plays On Appear; an animated Show on an
element that starts visible does nothing on a device. So a screen whose image, cards, rows or plans
start hidden opens in the editor as an empty skeleton the user takes for a broken screen. Animate in
one or two accents (a close button after a wait, a badge that pops) and keep the hero, the copy, the
plans and the button visible. Asked for a screen that assembles piece by piece, say that cost first
and build it only on a yes; `verify-config.py` warns on one.

### An element that keeps moving: pulse, waves and effects

**A button that draws the eye — it pulses, ripples, glows, shakes or shimmers — is the element's
own `props.animation`.** It starts when the screen appears and loops while the screen shows. Build
it with `fk.animate(node, fk.loop_animation(kind, ...))`: the helper starts each kind at Flow
Builder's defaults and refuses a layout the device would skip. Never a `video` or a stack lookalike
for one of these.

```json
"animation": {"type": "glow", "glowColor": {"type": "hex", "hex": "#9751F2"}, "glowSize": 16,
              "duration": 1500, "delayBetweenLoops": 500, "showAfterDelay": 0,
              "easing": "ease-in-out"}
```

| `type` | What the user sees | Own keys | Plays only on |
|---|---|---|---|
| `pulse` | The element grows by `scaleAmount` % and back | `scaleAmount` | any element |
| `wave-fill` / `wave-outline` | A filled / 2 pt outlined copy of its shape spreads out and fades | `scaleAmount` %, `waveSize` pt, `waveColor`, optional `pulseScaleAmount` | a **fixed width and height, no margin** |
| `glow` | A soft halo swells around its shape | `glowColor`, `glowSize` pt of blur | any element |
| `shake` / `wiggle` | It moves `distance` pt side to side / tilts `angle` degrees each way | `distance` / `angle` | any element |
| `bounce` | It hops `distance` pt up and lands | `distance` | any element |
| `breathe` | It fades by `fadeAmount` % and back | `fadeAmount` (0-100) | any element |
| `color-shift` | Its fill turns into `shiftColor` and back | `shiftColor` | one solid colour fill, or none |
| `border-flash` | A `flashWidth` pt border in `flashColor` lights up and fades | `flashColor`, `flashWidth` | any element |
| `shimmer` | A band of `shimmerColor` sweeps across at `shimmerAngle` (a gradient's angle) | `shimmerColor`, `shimmerSize` (0-100 %), `shimmerAngle` | one solid colour fill: a hex, or a theme colour that is one solid colour, the same in light and dark; the same for a theme-colour `shimmerColor` |

- **Every kind also takes `duration` (one burst), `delayBetweenLoops` and `showAfterDelay`, in ms,
  and `easing`:** `linear`, `ease-in`, `ease-out`, `ease-in-out`, `ease-out-elastic` (overshoots
  and settles), `ease-out-bounce`, or a `cubic-bezier(...)`.
- **One animation per element.** Asked for two effects on one element, put the one its layout
  plays on it and say which, or put the second on another element; never stack two elements to
  fake it.
- **A layout it cannot play on publishes clean and nothing moves.** `flows config validate` passes
  any `animation`, even an unknown type; `verify-config.py` warns on each skip. A wave on a Fill or
  Hug button: give it a fixed width and height, or pick `glow`.
- **A `pulse` only scales.** Its `shadowColor` / `shadowSize`, on older pulses and in some templates,
  draw a halo on the builder canvas alone; leave them out, and use `glow` or a wave for a halo.
- **On iOS a `shake` or `wiggle` is one jump that springs back,** not the canvas's four swings; below
  iOS 17 it jumps and glides back. Say so when the user asks for a shake.
- **The preview draws the element at rest,** and so does the builder canvas until its ▷ is on.
  Say the motion is checked on a device.

### A countdown

**A visible countdown is a `timer`** with its digits inside it: `fk.timer()` with
`fk.timer_digits()`, the token shape at the end of [A timer that fires an action](#a-timer-that-fires-an-action).
A `timer-end` action is needed only for a screen that moves on after **more than 5 s**; build it
as in [A timer that fires an action](#a-timer-that-fires-an-action). A Spinner has no completion
trigger, so it never moves the flow on; a `loader` bar has one ([below](#a-progress-bar-that-moves-the-flow-on-counts-up-or-plays-in-turn)). When a loader must be pinned, the `fixed` position goes on
a **container**, not on the Loader element itself.

**A countdown to a date is the same `timer` with `behavior: "until_date"`** — a sale that ends at
a set moment, "ends Sunday at midnight", Black Friday. Build it with
`fk.timer(children, end_date=fk.timer_end_date('2026-11-28', '23:59', time_zone='Europe/Berlin'))`
and no duration: the config carries `endDate: {"date": "2026-11-28", "time": "23:59", "timeZone":
"Europe/Berlin"}`. Every user sees the same time left whenever they open the screen, a reopen or an
app restart does not reset it, and after the end it shows zero and its `timer-end` actions run
once per screen open. `timeZone: "local"` ends at that clock time on each device instead, so users
in different zones reach zero at different moments. **Ask the user for the date with its year and
for the time zone** (or whether the end is each user's local time) when the request does not name
them: "Black Friday" or "in 3 days" is not a date the config can hold, and there is no default
zone. Publish refuses an `until_date` timer with no date, a date that is not on the calendar, a
time outside `00:00`–`23:59` or an unknown zone; `verify-config.py` errors on the same. A past
date is valid and shows zero. A date countdown usually runs for days, so its digits show
`timer_days` (or `timer_total_hours`). To remove the countdown or an offer badge after the end,
give the timer a `timer-end` action that hides them — the timer itself stays on screen.

**A `spinner`'s `duration` is its ROTATION PERIOD, not a completion time.** It loops forever and
fires nothing, on every surface. The field reads exactly like a delay — a user looking at
`duration: 1000` reasonably asked why the screen never advanced after a second — so when a
spinner and the screen's On Appear share a screen, say in the handoff which one moves the flow.

### A number or a date the flow works out: a formula

A BMI from two answers, a score, a price per day, "your goal by January 12": a `formula` variable,
shown through a `Var` in text and compared in a condition like any variable. What a formula may
read and what the publish refuses are in [flow-schema.md](flow-schema.md), trap 27.

```python
weight = fk.number_input('weight', number_format='decimal-point')
height = fk.number_input('height', number_format='decimal-point')   # in metres
h = fk.fx('height.value')
bmi = fk.formula('bmi', f'round({fk.fx("weight.value")} / ({h} * {h}), 1)')
goal = fk.formula('goal_date', 'addWeeks(today(), 8)', date_format='month-day')

result = fk.screen('scr_result', [
    weight, height,
    fk.text(fk.rich('Your BMI is ', fk.Var(bmi))),
    fk.text(fk.rich('Reach your goal by ', fk.Var(goal))),
    fk.text('Above the healthy range', visibility=fk.when(fk.gt(fk.ref(bmi['id']), 25))),
], caption='Result')
doc = fk.config(screens=[result], variables=[bmi, goal], typography=[...])
```

The publish accepts exactly this (live validate: `valid`, no issues). Three things to tell the
user when you build one:

- **Until every source has a value, the formula has none:** the text after "Your BMI is" stays
  empty and the condition is false. Put the result on a later screen than the inputs, or make the
  button need the inputs filled ([Making a field mandatory](flow-schema.md#making-a-field-mandatory-show-the-button-conditionally)).
  A weight, height or age asked on a Number Picker always has a value, its default until the
  user turns it: `fk.number_picker('weight', min=30, max=200, step=1, default=70, unit='kg',
  color_id='ink')` ([A number wheel](flow-schema.md#a-number-wheel-wheel-range-picker)).
- **Units are the user's to choose.** The flow does no conversion the formula does not spell out:
  a height in centimetres needs `/ 100` twice.
- **A threshold on a formula is one condition**, not the enumerated equality cases that a raw
  answer needs. It has not yet been seen on a device; say so in the handoff.

### Under `safeArea: true`, check where an absolute element lands

On the device and in the render alike, an absolute `top` is measured from the top of the full
screen rather than from below the status bar (only an absolute element that stretches to the full
height is inset), so a timer or close button at `top: 0` sits under the clock and can be untappable
on a phone. Look for it in the render and move the element down rather than trusting the
number.

**A `fixed` element is the opposite:** its `top` is measured from below the status bar, in the
builder and in the local render alike. So the same `top` lands lower on a `fixed` element than on
an `absolute` one; do not carry a number from one to the other.

**Sides are inset too.** On iPhone Duo, whose system bar sits on one side, a `left` or `right`
offset on either kind is measured from inside the bar (unless its `position` sets
`ignoreSafeArea: true`), so write the offset the design wants from the safe edge and never add the
bar's width ([preview.md](preview.md#what-a-render-cannot-show-you)).

### A hero that runs to the top edge: `ignoreSafeArea` on the first element

A photo or colour block that runs behind the clock keeps the screen's `safeArea: true` and takes
`position: {"type": "relative", "ignoreSafeArea": true}` itself (`fk.relative(bleed=True)`). It
reaches the top edge, and on iPhone Duo the side bar too, while everything else on the screen keeps
its insets: the close button stays clear of the Dynamic Island and the button stays above the home
indicator.

- **It works only on the screen's first in-flow element:** the first root child that is not
  `absolute` or `fixed`, a `footer` or a `sliding-sheet`. On any other `relative` element it does
  nothing, so move the hero there or put it in the screen `fill`. `flowkit.screen()` refuses it
  anywhere else.
- **Never turn the screen's `safeArea` off to get the hero to the top.** That takes the close
  button under the Dynamic Island and the button under the home indicator, and the render shows
  neither: an `absolute` close button draws in the same place either way.
- Keep text and faces out of the hero's top edge: the status bar draws over it, at a height
  that differs by device.

### A loading screen — fill the `loader-spinner-label` template; never fake the spinner

"A loading screen with a spinner and a label" has a **ready catalog component**,
`loader-spinner-label` (`agent_allowed`) — fill its slots rather than assembling one by hand; the
template's internal wiring is already correct. The primitives underneath it, and the two facts about
the spinner that are not guessable:

- **`spinner`** — a rotating icon. Its `props.icon.type` **must be `"custom"`**, not `"phosphor"`:
  the publish gate rejects a phosphor spinner with a 422 (`Spinner element only supports custom
  icons`). The five the Builder publishes ship with this skill —
  `python3 references/icons.py spinner1` — and `flowkit.spinner('spinner1')` declares the
  entry for you. Any other name is legal (a `custom` icon draws its own `raw`), but then the
  markup is yours to supply through `config(icons=[…])`.
- **`loader`** — fills to 100% (`duration`, `easing`), when the affordance is a ring or a bar
  rather than a spinner: `flowkit.loader('radial')` or `flowkit.loader('linear')`. It has a
  completion trigger:
  [below](#a-progress-bar-that-moves-the-flow-on-counts-up-or-plays-in-turn).
- the screen's [On Appear](#on-appear-a-screen-that-moves-on-by-itself-an-element-that-appears-later)
  `navigate` with a `delay`: that is what moves the flow on after a spinner; the spinner is
  decoration and has no completion trigger.

**A blank where the spinner should be is a preview blindness, not a broken element** — the same
class as a toggle's `selected` state; it lives with the rest
of the list in [preview.md → What a render cannot show you](preview.md#what-a-render-cannot-show-you).
Verify the spinner on a device, and never judge it by the screenshot.

**Never swap the spinner for a static `icon` to make the preview look complete.** A ring `icon`
renders in the preview and reads as a spinner in a screenshot, but it does **not animate** on device
and it is not the `spinner` element — you would ship a lookalike that no longer does the job. This is
the [fake-footer](#a-bar-that-stays-at-the-bottom-use-footer) mistake wearing a loader: a
preview-visible impostor standing in for a real element to satisfy a screenshot. Keep the
`spinner` / `loader-spinner-label`, disclose that the preview cannot show it, and hand the animation
to the device check. The bundle's `Spinner`, `SpinnerGap` and `SpinnerBall` are still
pictures of a loader, never the loader itself.

### A progress bar that moves the flow on, counts up, or plays in turn

A `loader` fills from 0 to 100% over `duration` each time its screen appears; `progress` is only
the builder's still position and the device ignores it. **Build it with `flowkit.loader(variant)`**,
which takes every option below (`show_percentage`, `custom_id`, `on_finished`, `autostart`,
`show_after_delay_ms`) and `start_loader()`; the catalog's `loader-loader` is the bar only. Five
optional props and one trigger cover the "analyzing your answers" screens:

- **`variant: "radial"`** draws a ring instead of a bar; `thickness` is its stroke width
  (default 8). `color` is the arc and the first `fill` colour layer is the track.
- **`showPercentage: true`** writes the live percentage inside the bar or the ring, styled by
  `percentageFont` and `percentageColor`.
- **A percentage in a separate `text`:** give the loader a `customId`, then put a rich-text
  `variable` node for `<customId>.progress` in the text, followed by a literal `%`. That text
  counts up with the bar, and it **cannot carry another variable or a product value**.
- **`progress-finished`** (the builder's On Load Complete) runs its actions once, at 100%. A
  `navigate` there moves the flow on when the bar is full, with no 5 s cap; a `setVariable` there
  plus a button `disabled` condition on that variable keeps Next unavailable until then.
- **Bars that fill in turn:** `autostart: false` on every bar after the first, so they wait at 0,
  and a `startLoader` with `payload.elements: [nextLoaderId]` under each bar's
  `progress-finished`. `startLoader` targets loaders on the same screen only.
- **`showAfterDelay`** (ms, also on a `spinner`) keeps the element invisible that long after it
  appears; a bar starts filling then.

On a device, Back to a full bar keeps it at 100% and does not run `progress-finished` again;
leaving before 100% stops the bar, and coming back fills it again from 0. A reusable component's
loader with `progress-finished` actions inside a bottom sheet that an action opens is refused at
publish.

**Check the published schema first.** These props, `progress-finished` and `startLoader` are new;
a schema that does not list them refuses the config. Then build the auto-advance the older way: the
On Appear `navigate` with a `delay`. The preview draws a bar full and still, so the fill, the count
and the completion are checked on a device.

### A timer that fires an action

A screen that moves on after **more than 5 s** is the one case that still needs a `timer-end`
action; up to 5 s it is [On Appear](#on-appear-a-screen-that-moves-on-by-itself-an-element-that-appears-later).
Translating the builder's recipe to JSON literally leaves three gaps that together produce a
screen that spins forever on a real device while `validate` returns `valid: true`. This is the
shape that **works on a real device**:

```json
{"id": "el_delay", "type": "timer", "states": [], "caption": "Delay",
 "props": {"customId": "build_delay", "behavior": "start_at_every_appear",
           "duration": {"days": 0, "hours": 0, "minutes": 0, "seconds": 10},
           "width": {"type": "hug"}, "height": {"type": "hug"},
           "padding": {"top": 12, "left": 16, "right": 16, "bottom": 12},
           "visibility": {"type": "visible"},
           "position": {"type": "absolute", "top": 0, "left": 0}},
 "interactions": [{"id": "int_delay", "trigger": "timer-end",
                   "actions": [{"id": "act_after_delay", "type": "navigate",
                                "payload": {"type": "screen", "screen": "scr_next"}}]}]}
```

> **The block above is incomplete without its child: `el_delay` MUST CONTAIN A TEXT SHOWING ITS
> DIGITS** (see the bullet on the child below — a logo or plain copy is not enough). A childless
> timer does **not** fire `timer-end` on a device: the flow reaches the screen and stops there for
> good. An element with nothing to lay out is one the renderer skips, and a timer is not exempt.
>
> **If you add instrumentation to make a remote failure observable, the shape you verified is the
> instrumented one** — strip it and re-verify, or document it as required. Countdown digits added
> to see why a timer is stuck *are* the fix, not noise.
>
> `flowkit.timer()` raises on the pair and `verify-config.py` errors on it, because no other
> gate can see it: `validate` returns `valid: true` for both forms and `config preview` never
> navigates for any reason, so the working and the dead timer produce the identical local
> observation.

Four things about it, and **which one is decisive is not isolated**, so treat the whole shape as
the unit that works:

- **It is a direct child of the screen `root`, not nested in a content stack.** `absolute`
  offsets resolve against the **parent** (trap 9), so nesting it made `top/left: 0` mean the
  stack, which is not what "Position Absolute, top/left 0" describes.
- **`hug` + `padding`, never a `fixed` 1×1 box.** A 1×1 timer is a degenerate size and trap 15
  is explicit that the transformer believes those. The one real export's timer is `hug` *with*
  padding, so it has a genuine box; copy that.
- **No `opacity: 0`.** The recipe's opacity exists to hide a countdown showing **digits**, and
  a zero-opacity element is one a renderer may legitimately skip. A timer with no child is no
  alternative — see above. Do not set `opacity: 0`, *and* put the timer's own digits inside it.
- **The child must be a text showing its digits, not just any child.** On a device a timer whose
  only child is a logo or a plain sentence never advances; it advances once a `timer_seconds`
  text is added, with the digits visible or coloured like the background. So an invisible delay is a timer holding
  `timer_digits(('seconds',), color_id='<background>')`, and the screen's own copy or graphic sits
  beside the digits, never instead of them. **Why, read from the transformer's source:** the
  builder's `timer` box becomes a plain container on the way to the SDK; the SDK's own timer is
  made from the text inside it that carries a `timer_*` token, and the `timer-end` action is
  wired onto that element (the first such text per timer). A logo or plain copy is converted to
  ordinary text or image, so nothing carries the action. The colour of the digits plays no part
  in that conversion, which is why background-coloured digits still fire.
- **An explicit `navigate`, not `navigateNext`.** The recipe says "Navigate Next" because that is
  the builder's dropdown; in JSON an implicit next-in-order target silently re-routes if anyone
  reorders the screens, and it also makes the graph invisible to the reachability check —
  `references/verify-config.py` reports screens unreachable once `navigateNext` goes in,
  which is the checker doing its job, not a false positive to suppress.

**Not agent-tested.** The facts above hold on a device; whether an agent handed "add a
10-second loading screen" produces this shape rather than the 1×1 nested (or childless) form is
untested, so build it from this section, not from memory.

```json
{"id": "el_…", "type": "timer",
 "props": {"customId": "offer", "behavior": "start_at_every_appear",
           "duration": {"days": 0, "hours": 0, "minutes": 15, "seconds": 0}, …}}
```

with a child `text` whose rich text carries `token` nodes:

```json
{"type": "paragraph", "content": [
  {"type": "token", "attrs": {"token": "timer_minutes"}},
  {"text": ":", "type": "text", "attrs": {"bold": false, "italic": false,
                                          "underline": false, "strikethrough": false}},
  {"type": "token", "attrs": {"token": "timer_seconds"}}]}
```

**The token id carries a `timer_` PREFIX — this is not optional.** The five ids are
`timer_days`, `timer_hours`, `timer_total_hours`,
`timer_minutes`, `timer_seconds`. `timer_hours` is the hour of the day (0–23) and wraps at 24;
`timer_total_hours` is every hour left, so a 72-hour sale shows `72:00:00` from
`timer_digits(('total_hours', 'minutes', 'seconds'))` with no days block. A countdown of a day or
more never shows `timer_hours` without `timer_days`: it would start at `00:00:00`. The bare names (`hours`, `minutes`, `seconds`) **do not
resolve**: `config validate` accepts them, but the Flow Builder paints them red `Unknown` and the
device/preview renders the literal `%hours%:%minutes%:%seconds%`. Confirmed by pushing
both forms to a real flow and reloading the builder — the prefixed ids render a live `23:59:59`
chip, the bare ones stay `Unknown`. **Check the prefix on any timer you lift from
`component-catalog.json`** — filling a template slot is how a broken timer gets authored.
`flowkit.timer()` + `flowkit.timer_digits()` emit the correct ids, and `verify-config.py` warns on
any un-prefixed `token`.

### A carousel — the real `carousel` element, never a static card with dots

A row of testimonials with a peek, or **any set of swipeable cards with indicator dots**, is the
`carousel` **element** — not a stack you dress up to look like one. This is the shape most often
faked, because a static card renders in the preview and a screenshot of it looks finished. It is
not: on the device it shows **one frozen slide**, it does not swipe, and the dots do nothing. That
is the [fake-footer](#a-bar-that-stays-at-the-bottom-use-footer) /
[fake-spinner](#a-loading-screen--fill-the-loader-spinner-label-template-never-fake-the-spinner)
mistake wearing a slider, and **no local gate but `verify-config.py` sees it** — it **errors** on
a hand-built indicator row with no `carousel` on the screen, and the row is recognised in every
form it has been seen in: round dot `stack`s, a wider *pill* for the active one, small phosphor
`Circle`/`DotOutline` icons, and a lone text node of bullet glyphs. With no dots at all to key on
it still warns on the other half of the fake — a horizontal row of equal fixed-width cards wider
than the viewport, which is the peek layout hand-built as a static row. The request map in
[flow-schema.md](flow-schema.md#from-what-the-user-asks-for-to-what-the-json-calls-it) routes the
request here for the same reason the video row exists.

**Start from the catalog: `reviews-carousel` is a filled template** — a real `carousel` with
`props.dots` already set and three review slides to overwrite. Its slots are
`review_N_{title,text,author}`. Reach for it before assembling anything, for the reason the
`loader-spinner-label` row gives: the template's internal wiring is already correct. Never answer
"add reviews" with `ue-review` — **one static card** — and dots added by hand: that is a single
frozen slide.

**And the seed flow usually already has one.** A `carousel`
lifts cleanly (element `type` + nesting are safe, [What is safe to lift](#what-is-safe-to-lift-and-what-breaks));
copy the element and its slide subtrees, swap the copy, keep the shape. A real reviews carousel from
one export, for reference:

```json
{"id": "el_…", "type": "carousel", "caption": "Reviews",
 "props": {"gap": 12, "width": {"type": "fill"},
           "height": {"type": "fixed", "value": 120},
           "slideWidth": {"type": "fixed", "value": 340},
           "slideHeight": {"type": "fixed", "value": 120},
           "dots": {"gap": 6, "size": 6,
                    "color":       {"type": "hex", "hex": "#FFFFFF", "opacity": 30},
                    "activeColor": {"type": "hex", "hex": "#FFFFFF", "opacity": 95}}}}
```

**`height` is the whole box, dots included, and the next element starts immediately after it**
— render one template at two heights and scan the column through
the dot row: at `height == slideHeight` the 6px dot band occupies y 324-329 with the following
element at y 330, and at `slideHeight + 30` it sits at 354-359 with the next element at 360. The
band is always the last few pixels of the box, so **the dots collide with whatever follows**
unless you leave room: at `height == slideHeight` the clearance to the next element is
**0px**, and against a CTA the dots merge into the button's top edge. Real exports and
`tests/fixtures/reviews-carousel.json` set the two equal — which is fine only because nothing
follows the carousel on those screens, so do not read them as the recipe. The working shape
is `height = slideHeight + ~28` for the dot band plus `margin.bottom` for clearance
(12px); `reviews-carousel` in the catalog ships exactly that. Note that `height` is the
one number a longer translation cannot fix, since slides have no auto-height.

**The dot band is always reserved below the slides, so dots cannot sit over the slide image.**
Not even at `height == slideHeight`: the slide gives up the band's height instead, and padding on
`dots` makes the band taller and the visible slide shorter again. Flow Builder cannot overlay the
dots on a slide yet: design for the dots under the photo, and budget `height` as slide plus band.

Its `hierarchy` children are **one node per slide** (each a `stack` holding the avatar, name, stars
and body). **The dots come from `props.dots` — do not add your own dot `stack`s**; that is exactly
the fake this section exists to stop.

**Authoring one: `flowkit.carousel(slides, slide_w=…, slide_h=…)`.** It emits exactly the shape
above and enforces the three things that turn a carousel back into the fake: fewer than two slides
raises (that *is* the frozen slide), a dot-like `stack` passed as a slide raises (the dots are the
element's own), and the slide geometry is a required number because a `hug` slide is dropped on
device. All four of `color`, `activeColor`, `size` and `gap` are **required** by the schema's
`Dots`, so the helper always writes them together — a partial `dots` object fails the schema
check. Prefer a **theme colour id** for the dots (`dot_color='muted'`): `Dots.color` is an
`Color`, so it accepts a `color-style`, and the hardcoded white above is invisible on a light
screen. `tests/fixtures/reviews-carousel.json` is a rendered example — the dots draw, and the file
contains no dot `stack` at all.

Now the SDK limitations, which shape the *geometry* of a real carousel — not whether to use one.
On a device the carousel supports exactly
**two layouts**: adjacent-slide peek (the standard Apple layout), or one full slide with neighbours
invisible. Anything else is an SDK limitation, not a config error, and a true infinite loop is
not available yet — the approximation is duplicating slides.

**`hug` does not survive the trip to the device here.** `Slide Width = Hug` is dropped by the
transformer (Android stretches the slide full-width, the peek disappears), and a hugged
footer under a carousel collapses to zero when Android measures a flat+scrollable layout. The
working recipe is all-fixed geometry — verified numbers for a centered 3-card
layout: card width **245**, carousel **402**, symmetric padding **66.5**, gap **12**, footer
heights fixed; the CTA may stay `Fill`. With a padding, each card is
`slideWidth − 2 × (padding + gap)` wide on both platforms, so the slide width there is 402, not
245. Swipe and autoplay survive. Two more: the slide's configured size and its hugged content are independent (a 200 slide over 148
content is a 52px gap you did not author), and slides have no auto-height — fix the carousel height
to the tallest slide or cut the copy.

**On an iPhone, three device behaviours the local preview does not show:**

- a `product` element inside a slide swallows the sideways swipe, so the carousel does not move;
- a drag that starts on the carousel never scrolls the page, so a carousel that fills the viewport
  traps the user;
- carousel `padding` and `gap` lay fixed-width slides out differently on the phone than in the
  preview.

So no slide holds a `product` (plan cards go below the carousel), some of the page outside the
carousel stays free to scroll by, and the slide spacing is checked on a device.

### A video — the real element, bound to the uploaded clip or left empty

Given a clip file, upload it with `flows media upload-video` and bind the record
([media.md → Uploading a video](media.md#uploading-a-video)). With no file, or a CLI with no
`upload-video`, the element stays empty and the upload is the user's, in the builder. Neither
case licenses a lookalike: a `stack` with a Play icon is the
[fake-footer](#a-bar-that-stays-at-the-bottom-use-footer) /
[fake-spinner](#a-loading-screen--fill-the-loader-spinner-label-template-never-fake-the-spinner)
mistake wearing a video, and it forces the user to delete and recreate instead of clicking the box
and picking a file.

**Start from the catalog: `video-hero` and `video-card` are filled templates**, both
`agent_allowed`, both carrying a `video` with no source. `video-card`'s slots are `title` and
`description`; an uploaded clip goes into the template's `video` prop as the value
`flowkit.video(source=...)` emits. Or emit one directly —
`flowkit.video(fixed_h=220, corner=fk.radius(16), source='media/intro.json')`, or without
`source` for the placeholder. No URL goes in by hand: one that no upload returned could only be
invented.

**`video-hero`'s 220pt is a STARTING POINT, not a safe default — and on a screen with a pinned
`footer` the number to check is the gap between the last in-flow content and the footer band.**
On the same composition shape (430×900, `scrollable: true`, hero → heading →
three feature rows → two plan cards → `footer`): on a **lean** screen (22 elements) the cards
clear the CTA by **214–304px** across hero heights 170/190/220/260, so 220 costs nothing there;
on a **heavier** one (44 elements — a subhead, a line of outcome copy under each row, badges, a
"cancel anytime" line) the plan cards fall **behind** the footer at 220 and a 170 hero
recovers them. Same template, opposite verdicts: **the fold tracks total
content height, so the hero's number can only be judged against the rest of the screen.** Render
it and measure that gap; do not carry 220 over from the template on the strength of it being the
template's value.

That check answers **first paint** only — content passing behind a pinned footer at full scroll
is what a `footer` does, by design (see the `footer` section). Render the small-device case too,
which is where a tall hero actually bites: `DEVICE=iphone-se-3 references/shoot.sh draft.json
<screen>`. A screen whose height should adapt is better built with a fill-height hero than with a
tuned number: [A tall phone's extra height goes to the
hero](#a-tall-phones-extra-height-goes-to-the-hero).

Three rules
([media.md → The video placeholder](media.md#the-video-placeholder)):

1. **A fixed height, never `hug`, bound or not.** An unset clip at `height: hug` draws an arbitrary **256pt** —
   the renderer's default, no function of the file nobody has uploaded — so the layout you
   previewed and got approved is not the one that ships, and everything below the video moves when
   the clip lands. `flowkit.video()` has no default for `fixed_h`, and `verify-config.py` warns.
2. **Style it to the screen it sits in.** The radius, the size and the margins come from the
   design around it, exactly as for an `image`. The user can restyle this element like any other
   media element, and should not have to: a placeholder that reads as a default grey block is a
   placeholder they have to fix twice. One wrinkle not to be misled by — the checkerboard
   itself draws **square** whatever radius you set (an empty `image` at the same radius draws
   identical, so it is the placeholder drawing unclipped, not the element). Author the radius
   anyway; it is what the clip lands into.
3. **Say the handoff out loud, for a placeholder.** The element on the screen is not the handoff.
   Name it in the missing-assets block and tell them to open the flow in the builder and upload
   the clip there — that sentence is the only part of this the user can act on.

It publishes clean and reaches a device: an unset `video` returns `valid: true, issues: []`, and
the transform service maps `video`, so it is not preview-only. Note the
evidence tier — **0 of the 12 real exports carry a `video`**, so this shape is authored from the
schema plus the render checks above rather than read off builder output.

### Layout discipline the support channel keeps re-learning

- **Mixed sizing modes across siblings is the root cause of "randomly exploding" screens** — the
  fix is "images to fixed, everything else to fill-hug", nothing more.
- **Containers only grow downward in relative layout.** For expanding content, pre-size the
  container for the expanded state and toggle `visibility` — "less pretty, but no jumping".
- **Fixed widths overflow the right edge on narrow iOS screens (≤375pt)** — any fixed
  number needs an SE / 13-mini sanity check, and `Fill` heights absorb 82 extra points on a
  440×956 Pro Max (render it on `iphone-18-pro-max`).
- **After restructuring a screen, hunt for orphaned fixed buttons**: two stacked CTAs render as
  one, and the SDK taps the topmost — a footer added late can leave an old Continue underneath it.
- **On Android a footer on a short scrollable screen sits flush to the physical bottom with the
  gap above it, as designed** — confirmed on a device, the standard a render does not meet. If a
  void below the footer ever appears (Android computing the footer's height separately), docking
  is the fallback. Never "prefer a pinned container over the native `footer`": that steer leads to
  [a fake footer](#a-bar-that-stays-at-the-bottom-use-footer) built out of `fixed` stacks.
- **A stack cannot wrap.** Flow Builder cannot flow a row onto a second line yet, so a set of
  chips or tags is several horizontal rows you split by hand, each narrow enough for a 375pt
  screen.
- **A `fill`-width row of `hug`-width text children with clipping on: the preview and the device
  disagree.** The local preview draws an overflowing strip clipped at the edge; on iOS every child
  is compressed and its text wraps letter by letter. Size the children instead: `fill` on each
  (equal shares) or fixed widths that add up to less than a 375pt screen minus padding, per the
  sizing bullets at the top of this list. Check the row on a device.
- **A column that runs the full height behind content-sized rows has no working shape yet** —
  for example a comparison table whose highlighted column is one fill spanning rows of different
  heights. Give every row a fixed height, and paint the column as one cell per row with the same
  `fill` and width, the first and last cells carrying the column's top and bottom corner radius.
- **Text grows with the phone's text size on Android, not on iOS.** Android scales every font
  size with the system setting; iOS and the preview draw the size the config gives. Neither SDK
  has a switch. Leave text boxes `hug` in height; a fixed-height box or a row of
  fixed buttons around text is a device check on Android at the largest text size.

### A tappable button

There is no `button` element — see the request map in
[`flow-schema.md`](flow-schema.md#vocabulary).

```json
{"id": "el_…", "type": "stack", "props": {…}, "caption": "Button",
 "interactions": [{"id": "int_…", "trigger": "tap",
                   "actions": [{"id": "act_…", "type": "navigate",
                                "payload": {"type": "screen", "screen": "scr_…"}}]}]}
```

Actions nested inside a `conditional` case carry `"id": ""` instead of an `act_…` id.

### A tall phone's extra height goes to the hero

A screen whose content fits on a phone has height left over on a taller one: the builder previews
874pt, an iPhone 15 is 852pt, a Pro Max 956pt. Decide where that surplus goes before you build the
screen, from what the screen holds:

| The screen holds | The surplus goes to | Build |
|---|---|---|
| a photo or colour-block hero | **the hero** | the hero at `height: fill`, a direct child of the root; the content; the bar **in flow** as the last root child. `scrollable: true`, **no footer** |
| a round or fixed-size illustration | **the band around it** | a root-level `stack` at `height: fill`, `alignH`/`alignV` `center`, carrying the hero's background; the illustration at its fixed size inside it. Then content and bar as above |
| no hero | **the headline block** | the headline and subtitle in a root-level `stack` at `height: fill`, `alignH`/`alignV` `center`; then the plans and the bar together below it. No spread: it opens a hole between the plans and the button |

```python
fk.screen('scr_paywall', [
    fk.image(url, media_id=mid, preview=pv, fit='cover', height='fill'),   # takes the surplus
    content,                                                               # hugs
    fk.stack([cta, legal_row], gap=12),                                    # the bar, in flow
], caption='Paywall', scrollable=True)
```

On a short phone it runs the other way: the fill-height block gives up height first, and the
content and bar keep theirs. A band with an illustration or a headline inside never shrinks
below what it holds; **a photo can shrink to a strip.** So render the screen with
`DEVICE=iphone-se-3`: if the photo draws under about 160pt there, the content is too tall for a
flexible hero. Give the photo a fixed height and put the bar in a `footer`; the small phone
then scrolls. The same goes for any screen whose content is taller than a phone (a long list, a
comparison table).

**Device-confirmed** (iPhone 15): a fill-height colour block, a fill-height photo and a fill band
around a round illustration each grew, and the bar sat on the bottom edge, with no empty band
anywhere. On a 924pt frame, a pinned `footer` or a spread on the same
fitting screen leaves a **120-220pt empty band**, between the plans and the button or under the
links. That band is what users call "doesn't adapt to big screens".

**A fill-height hero can go wrong on a device while the local preview draws it correctly:**
on a scrollable screen the device lets the hero take the whole viewport and pushes the content
below the fold. The confirmed case above is a screen whose content fits; build a fill-height hero
only on one that fits on the `iphone-se-3` render, and check it on a device. When the hero must
keep its own height, give it a fixed one and put the surplus in an **empty spacer**: a `stack`
at `height: fill` with nothing in it, between the top block and the body, so the purchase area
sits on the bottom edge of a tall phone with no `footer`.

**Never pair a fill-height root child with a `footer`.** On a device the fill child is sized as
if the footer were not there, so the footer covers the plans until the user scrolls. The preview
reserves the footer and draws it correctly, so no render can show you this. `flowkit.screen()`
refuses the pair and `verify-config.py` warns on it.

**Render both ends before you hand the screen over:** `DEVICE=google-pixel-9` (412×924) and
`DEVICE=iphone-se-3` (375×667) on `references/shoot.sh`. `verify-config.py` warns when nothing
on a screen takes the surplus, and when a spread is set across a list of rows.

### A readable column on a tablet: a capped fill width

Content that must not stretch across an iPad, while the phone stays as it is, needs no second
layout: give the column `width: {"type": "fill", "max": N}`, `flowkit.stack(..., max_w=N)`. On a
screen narrower than N the column is the full width, as before; on a wider one it is N wide. Pick
N over 440, the widest phone, so no phone changes: about 560 for text, up to 720 for cards. All
three parts are needed:

| Part | Without it |
| :--- | :--- |
| `max_w=N` on the stack that holds the content (and one on the bar's content, if the bar should not stretch either) | the content stretches |
| its parent centres it: `align_h='center'` on that stack, or `screen(..., align_h='center')` for a root child; a `footer` centres already | on a wide screen the column sits at the left |
| at least one child with a plain `fill` width (a text is `fill` unless told otherwise) | Android draws the column as wide as its content; iOS and the preview draw it N wide, so no render shows it |

```python
content = fk.stack([title, rows], gap=30, max_w=560, padding=fk.pad(84, 38, 38, 24))
bar = fk.footer([fk.stack([cta], max_w=560)], fill_=fk.fill('bg'))   # cta: a fill-width button
fk.screen('scr_welcome', [content, bar], align_h='center')
```

To cap a button itself rather than a stack around it, give its label `width: fill` with `align:
center`. In a fetched config, write the width by hand and set the parent's `layout.alignH` to
`center`; a `hug` or fixed-width sibling then moves to the middle too, so when it must stay where
it is, put the column in a centring stack of its own. `flowkit` refuses a missing part, and
`verify-config.py` warns on one.

The iOS behaviour is device-checked; the Android behaviour comes from the SDK's source, so tell the
user to look at the screen on an Android tablet. Render it with `DEVICE=ipad-pro-13` (also
`ORIENTATION=landscape`) and `DEVICE=iphone-17`. When the sizes or the order must differ on a
tablet as well, that is a layout of its own ([layouts.md](layouts.md#a-tablet-layout)).

### A bar that stays at the bottom: use `footer`

`footer` is a real element type, and it is the one thing on this page you do **not** build out of
`fixed` stacks. It is lifted out of the layout flow and pinned to the bottom of the viewport while
the content scrolls past it — which is exactly what a CTA bar, a legal row or a plan-picker dock
is for **on a screen whose content is taller than a phone**. On a screen that fits, a footer
leaves the tall phone's surplus as an empty band above the bar; there the surplus goes to the
hero instead ([the section above](#a-tall-phones-extra-height-goes-to-the-hero)).

Take the shape from the builder's own template rather than authoring it:

```bash
jq '.components[]|select(.id=="footer")|.template' references/component-catalog.json
```

It is the only component in that catalog carrying an `insertion_policy` (`screen_footer`), and its
props are the plain container set — `position: relative`, `width: fill`, `height: hug`, padding,
and **an opaque `fill`**. `flowkit.footer([...])` emits it.

**On a screen with a footer, keep the screen's `layout.alignV` at `start`** (`verify-config.py`
warns on `center` and `end`, which a taller real footer covers on a device).

**One screen rendered eight ways**, changing a single thing at a time
(content 14x80pt against a 900px viewport, so an in-flow bar sits below the fold):

| The bar | Where it draws |
|---|---|
| `type: "footer"`, `scrollable: true` | pinned at the viewport bottom, at its authored 88pt |
| identical props, `type: "stack"` | **nowhere** — below the fold |
| `type: "footer"`, `scrollable: false` | same pinned band |
| `footer` declared **first** in `hierarchy` | same pinned band — declaration order is irrelevant |
| a **second** `footer` on the screen | draws **nothing at all**, zero pixels |
| `footer` with **short** content above it | same pinned band, void *above* it |
| `stack` with short content above it | in flow directly under the content, void *below* it |
| `footer` with **no `fill`** | content visibly scrolls **through** it |

**Reserve nothing yourself: the scroll extent already accounts for the footer.** Scrolling the
live preview page to the end rather than screenshotting it (iPhone 14, viewport 844) shows it, and
it holds **on a device** — the last row clears the bar at full scroll with no authored
reservation. A scroll claim from the preview alone is a hypothesis until hardware agrees:
`scrollable` shows the two renderers can disagree.
With no authored `padding.bottom`: `scrollHeight` 1424 = 1300 of content **+ the footer's own 124**,
max scroll 580, and at full scroll the last row ends at 682 against a footer band of 721-844 — it
clears by 39px, so nothing is ever stranded behind the bar. Author `padding.bottom: 124` "to make
room" and every number moves by exactly that: `scrollHeight` 1548, max scroll 704, and the gap
above the bar grows from 39px to **163px of dead space**. The reservation is already made; yours is
added on top of it.

So the mechanism, which accounts for every row of the table above: **a footer contributes its
height at the END of the scroll extent — wherever in the hierarchy it is declared — and is painted
pinned to the viewport bottom.** The contributed height is why content clears at full scroll and
why the identical props on a `stack` fall below the fold; the pinned painting is why the fill has
to be opaque. A docked `fixed` bar contributes nothing, which is exactly why *that* pattern needs
`padding.bottom` to equal the bar's height, and why getting the arithmetic wrong put a footnote
under a CTA.

**Device-confirmed** (Adapty mobile app, Android): the footer pins to the bottom while
content scrolls **behind** it, the last row clears it at full scroll with no authored reservation,
and on a short screen it sits flush to the physical bottom. With `scrollable: false` the device
pins the same bar, and the content keeps the bar's height free; content taller than the screen
is cut off, as on any screen that does not scroll. A flow last published before 2026-11-27 has
no footer on such a screen until it is published again. A screen whose content fits on a phone
does not need a footer at all: see [A tall phone's extra height goes to the
hero](#a-tall-phones-extra-height-goes-to-the-hero).

Four rules follow:

1. **One `footer` per screen.** With two, neither becomes the screen's pinned footer on a device:
   the transform service keeps both as plain overlays and warns. So a CTA and a legal row go
   inside the *same* footer as children, never as two footers.
2. **Put it anywhere in the hierarchy** — last child is the readable choice, but position carries
   no meaning.
   **Set no `padding.bottom` to reserve it, and no offsets.** Both are docking habits; here they
   only add dead space.
3. **Give it an opaque `fill`.** The footer overlays scrolling content, so without a fill the
   content passes visibly behind the CTA. This is the defect that gets misread as "the docked
   pattern is broken", and it is a property of the footer, not a reason for a backing plate.
4. **Never build a lookalike.** An empty `fixed` stack with a `fill`, sitting behind separately
   docked elements, is a *fake footer*: it reproduces the fill and the position and none of the
   pinning, and every local gate passes it. `verify-config.py` warns on that shape.

**No gate but `verify-config.py` sees any of this.** `flows config
validate` returns `valid: true, issues: []` for the correct footer *and* for two footers, for the
fake footer, and for the unfilled footer whose content shows through — and the shipped schema check
passes them too, because `FooterProps` is the **same property set** as
`StackProps`. So the schema cannot tell you a footer behaves differently from a stack, and
the publish gate will not tell you that you should have used one. Read the catalog template and
look at the render.

### Putting a *short* screen's content and bar apart: the root's own distribution

Not for a paywall: there the surplus goes to the hero or the headline block ([A tall phone's
extra height goes to the hero](#a-tall-phones-extra-height-goes-to-the-hero)), because a spread
opens a hole between the plans and the button. For other short screens, a
`footer` pins the bar and leaves the void **above** it; when a short screen should instead spread
its content out to fill the height, that is the root's `distribution`. Give the screen root
exactly two children — a content stack and a bar stack — and set:

```json
"props": {"scrollable": true,
          "layout": {"direction": "vertical", "alignH": "center", "alignV": "start",
                     "distribution": {"type": "space-between"}}}
```

The free space lands between the two, with **no** `fixed` positioning, no `padding.bottom`
reservation, and no arithmetic to get wrong. This
removes both of the failure modes the `fixed` alternatives carry: a footnote that slides under a
docked CTA, and the dead void an in-flow bar leaves on a tall device.
`flowkit.screen(..., distribution='space-between')`.

**Keep `scrollable: true`.** On a device a vertical scrollable screen's content is at least one
viewport tall, so the spread has room on a tall phone, and the screen still scrolls on a short
one. `scrollable: false` clips content taller than the viewport. Spread across the two halves of
the screen, never across a list of rows: on a tall phone every gap in the list grows. See [flow-schema.md trap 10b](flow-schema.md)
for the vocabulary.

### A bottom-docked button

**Reach for this only once `footer` is ruled out.** Docking a bar is not the answer to "keep it
at the bottom while content scrolls": `footer` does that natively, opaquely, and with no
offsets to compute. What is left for `fixed` is a single overlay that is *not* a bar — a floating
close button, a corner badge — and the fallback if a device shows the `footer` void in
[Layout discipline](#layout-discipline-the-support-channel-keeps-re-learning).

`fixed` with `left`/`right`/`bottom` plus `width: auto` is the docked-CTA pattern (trap 9).
An element anchored left and right is inset by `left` and `right`, never by a side margin:
`flowkit` refuses one and `verify-config.py` warns on it.

```json
{"id": "el_…", "type": "stack", "caption": "Button",
 "props": {"position": {"left": 24, "type": "fixed", "right": 24, "bottom": 24},
           "width": {"type": "auto"}, "height": {"type": "fixed", "value": 56}, …},
 "interactions": [{"id": "int_…", "trigger": "tap", "actions": [ … ]}]}
```

**One device defect to know before blaming your config:** on a device the plain form renders
full-width, but if a `fixed` + `left`/`right` + `width: auto` CTA comes back collapsed to content
width on a device while the preview shows full width, this is what it is, and the fallback is a
sandwich — outer Stack `fixed`/`auto` with no states, inner CTA `relative`/`fill` carrying the
states and actions.

**The `fixed` element must be the button itself and carry the interaction.** Wrapping buttons in
a fixed *container* and putting the interactions on relative children leaves the pinned element
actionless — it still renders and still taps in preview, but in the builder's layer tree you select
the docked bar, see no action on it, and reasonably conclude the buttons have no navigation.

For two docked items, give each its own `fixed` element and stack the offsets bottom-up —
`bottom: 24` for the lowest, `bottom: 24 + height + gap` for the next. One fixture screen carries
two non-relative elements, so this has precedent; a fixed container does not.

The one honest exception is a row of several small links (Restore · Terms · Privacy): the row is a
fixed container because each link is separately tappable and carries its own action.

### A timeline — start from `list-timeline`

**A timeline, a trial timeline, a list of steps: fill the catalog's `list-timeline`** (up to six
rows, each `title` + `description` beside an icon) with `flowkit.from_catalog()`, and restyle the
icons and copy. Each row is an in-flow horizontal stack, so the copy sets the height and nothing
can break. **Connect the steps with a thin line, not a track:** in each row but the last, add a
2pt `stack` with `position: absolute`, `top` just below the icon, `bottom` just short of the next
icon (a negative value about half the list gap), `left` centred under the icon, `height: auto`,
filled with the done colour for completed steps and a muted one after. **Declare it first in the
row, before the icon, and give it no `zIndex`**, and keep its ends clear of the icons: an
`absolute` rail paints over the in-flow icon wherever it is listed
([flow-schema.md](flow-schema.md#9-offsets-must-resolve-against-an-axis-something-defines--the-parent-for-absolute-the-screen-for-fixed)). A rail as
wide as the icon reads as a row of pills; a hairline reads as one timeline. The anchoring rules
below still apply to it.

### A connected timeline, where a rail must reach the next chip

A row is `[rail, chip, text]` where **only the text is in flow**. The rail and the chip are
absolute overlays on the row, and the rail is anchored **top and bottom** so it stretches to
whatever the row turns out to be. That is the whole mechanism: the copy sets the row's height and
the rail follows it, so there is no number to compute and nothing for a rewrite or a longer locale
to break.

The skeleton is lifted from a real builder export, with the rail moved first in place of the
export's `zIndex: -10`, and **verified by render**, including under grown copy and inside a filled
card. The row, then its three children in this order — **rail first**:

```json
{ "id": "el_Row1", "type": "stack", "props": {
    "width": {"type": "fill"}, "height": {"type": "hug"},
    "layout": {"direction": "horizontal", "alignH": "start", "alignV": "start",
               "distribution": {"type": "gap", "gap": 16}},
    "position": {"type": "relative"} }, "states": [] }
```

```json
{ "id": "el_Rail1", "type": "stack", "caption": "Connector", "props": {
    "fill": [{"type": "gradient", "angle": 180, "stops": [
        {"position": 0, "color": {"type": "hex", "hex": "#E9910B", "opacity": 100}},
        {"position": 1, "color": {"type": "hex", "hex": "#E9910B", "opacity": 26}}]}],
    "width": {"type": "fixed", "value": 8}, "height": {"type": "auto"},
    "position": {"type": "absolute", "top": 10, "left": 12, "bottom": -18},
    "visibility": {"type": "visible"} }, "states": [] }
```

```json
{ "id": "el_Chip1", "type": "stack", "caption": "Chip", "props": {
    "fill": [{"type": "color", "color": {"type": "hex", "hex": "#E9910B", "opacity": 100}}],
    "width": {"type": "hug"}, "height": {"type": "hug"},
    "layout": {"direction": "horizontal", "alignH": "start", "alignV": "start",
               "distribution": {"type": "gap", "gap": 16}},
    "padding": {"top": 4, "left": 4, "right": 4, "bottom": 4},
    "borderRadius": {"tl": 100, "tr": 100, "bl": 100, "br": 100},
    "position": {"type": "absolute", "top": 0, "left": 0} }, "states": [] }
```

```json
{ "id": "el_Text1", "type": "stack", "props": {
    "width": {"type": "fill"}, "height": {"type": "hug"},
    "layout": {"direction": "vertical", "alignH": "start", "alignV": "start",
               "distribution": {"type": "gap", "gap": 8}},
    "padding": {"left": 40}, "position": {"type": "relative"} }, "states": [] }
```

The chip holds one 24pt `icon`; the text column holds a title and a description. **The last row
carries no rail.**

**Each part of the rail is load-bearing** — change one in a rendered row whose description has
grown from two lines to four:

| Change | Result |
| :--- | :--- |
| as above | rail runs continuously into the next chip and under it |
| drop `bottom` | rail collapses to nothing — **108px of white** below the chip |
| `height: fill` instead of `auto` | rail stretches but stops **2px short** — a hairline break |
| rail declared after the chip, no `zIndex` | rail paints **over** the chip, erasing the icon inside it |
| rail after the chip with `zIndex: -10`, inside a card with a fill | rail paints **behind the card** and disappears |

So: `bottom` is what gives the element height, `auto` is what makes the anchors authoritative, and
paint order is what keeps the rail behind the chips it runs under. The real export used
`zIndex: -10` instead, which in the render works only while no ancestor has a fill — there a
negative `zIndex` goes behind every filled ancestor, so the same rail inside a trial-timeline card
draws nothing.
`verify-config.py` warns on a negative `zIndex` under a filled ancestor. `flowkit.absolute()`
emits the position object and refuses the two broken pairings; `verify-config.py` warns on both if
you hand-write them.

Derive the offsets rather than copying the numbers, since they follow from the chip:

- **chip** = icon + 2 × padding (24 + 8 = **32** above).
- **rail `left`** = (chip − rail width) ÷ 2, to centre it under the chip — (32 − 8) ÷ 2 = 12.
- **text `padding-left`** = chip + clearance (32 + 8 = 40).
- **rail `top`** = any value smaller than the chip's height, so the rail's head starts behind the
  chip rather than below it.
- **rail `bottom`** = −(the list's row gap + a few px of overlap), so the tail passes *under* the
  next chip instead of stopping at its edge — −18 against a `gap: 12` list.

**When the rail is as wide as the chip — a track, not a hairline — round only its outer ends.**
Each row's rail is its own element, so rounding every corner draws a separate pill per row: the
tail of one cap and the head of the next show as a notch at every join, and the track reads as
broken. Give the first row's rail rounded top corners only, the middle rows' none, and the last
drawn rail rounded bottom corners only; where a row changes colour (done → upcoming), the join is
still square. A hairline rail is too thin for this to show.

**Fade the rail on alpha, not toward the page colour.** The gradient above runs one hex from
`opacity: 100` to `26`; a fade whose last stop *is* the background renders the tail invisible and
costs you 14px per row — trap 12 in `flow-schema.md`, and it reads as "the connectors are too
short" while the config is right.

Verify by measurement, never by eye: walk the painted runs down the rail column and assert **zero
gaps** (`references/render-measure.py --column`). A rail that stops one pixel short looks like a
design choice in a screenshot.

> **Never size a rail by arithmetic.** An in-flow rail tuned so `chip + rail` exceeds the tallest
> text sets the row pitch, and it holds only until the copy grows — a description going from two
> lines to four reopens a **49px** gap. Every fix is another guess at a number a translator can
> invalidate. The absolute form carries no such number.

### A selectable plan card

**Reach for `prod-vertical-list` first.** It is the catalog's own plan-card list — one shared
product group, `states` + `propsByState.selected` on every card, exactly one `default: true`, and
`product.id: ""` on each so nothing is bound until you or the user chooses. Fill `title`,
`details` and `product_id` per card and you have skipped every trap in this section:

```python
nodes = fk.from_catalog(entry, group_id='plans', items=[
    {'title': 'Annual', 'details': 'Billed yearly', 'product_id': '<uuid>'}, ...])
```

Read the rest of this section when the catalog shape does not fit — a comparison layout, a single
plan written as plain copy, cards that are not a vertical list. This is the commonest paywall shape there
is and the one most likely to be rebuilt from scratch, and rebuilding it is where the dead
selected state comes from. Radio and product-card shapes below are lifted from
`tests/fixtures/onboarding-quiz-paywall.json` (a real export); the assembly is **verified by
render**.

Three parts have to agree, and the group id is what ties them together:

```json
"selectableGroups": [{"id": "plans", "type": "product"}]
```

The card itself is a **`product` element**, not a stack — that is what makes it selectable and what
a product attaches to. Exactly one card in the group carries `"default": true`:

```json
{ "id": "el_Plan1", "type": "product", "caption": "Plan Individual",
  "props": {
    "width": {"type": "fill"}, "height": {"type": "hug"},
    "layout": {"direction": "horizontal", "alignH": "start", "alignV": "center",
               "distribution": {"type": "gap", "gap": 14}},
    "padding": {"top": 14, "left": 16, "right": 16, "bottom": 14},
    "borderRadius": {"tl": 16, "tr": 16, "bl": 16, "br": 16},
    "position": {"type": "relative"},
    "groupId": "plans", "default": true,
    "product": {"id": "<product-uuid from `adapty products list`>"} },
  "states": [{"id": "selected", "type": "system"}],
  "propsByState": {"selected": {"border": {"color": {"type": "color-style", "colorId": "ink"},
                                           "style": "solid", "width": 1}}} }
```

**Put the selected LOOK in `propsByState`, never on whichever card starts selected.** `default:
true` sets the initial *selection*, not the styling. Give every card the same neutral border and let
`propsByState.selected` recolour it — bake an accent border onto the default card instead and it
stays there forever while only the indicator moves, which reads as "selection is broken on every
other card" — even with the skeleton above in front of you.

**A text inside a card can carry its own `propsByState.selected` copy of its style** — `font`,
`color` — as builder-made cards do. Edit only its `props` and only the unselected cards change; the
selected card keeps the old look. Change a card's text style in both places, and keep every key
of the base in the state's copy (trap 17 in [flow-schema.md](flow-schema.md)).

**This is checked, not only stated**: `flowkit.on_selected()` emits the `states` + `propsByState.selected`
pair — on the member, on any descendant whose colour follows, or both — and `verify-config.py`
**errors** when a group's members differ in their base props with no `propsByState.selected`
anywhere in them. Why it needs a check: the failure mode is *copying a reference
screenshot*, which can only ever show one card selected, so a literal transcription bakes that
frame in. No other gate sees it — validate passes, the schema passes, and the render draws one
frame in which the baked look and the state-driven look are identical.

The radio indicator is **two nested stacks, and the inner one has no fill at all** until selected.
Getting this wrong is what makes every card look selected at once:

```json
{ "id": "el_Ring", "type": "stack", "caption": "Radiobutton",
  "props": {"width": {"type": "fixed", "value": 24}, "height": {"type": "fixed", "value": 24},
            "borderRadius": {"tl": 9999, "tr": 9999, "bl": 9999, "br": 9999},
            "fill": [{"type": "color", "color": {"type": "color-style", "colorId": "white"}}],
            "border": {"color": {"type": "color-style", "colorId": "gray-200"},
                       "style": "solid", "width": 1},
            "layout": {"direction": "horizontal", "alignH": "center", "alignV": "center",
                       "distribution": {"type": "gap", "gap": 0}},
            "position": {"type": "relative"}},
  "states": [],
  "propsByState": {"selected": {"border": {"color": {"type": "color-style", "colorId": "gray-800"},
                                           "style": "solid", "width": 1}}} }
```

with a dot inside it — note **no `fill` key in `props`**, only in `propsByState`:

```json
{ "id": "el_Dot", "type": "stack", "caption": "Dot",
  "props": {"width": {"type": "fixed", "value": 8}, "height": {"type": "fixed", "value": 8},
            "borderRadius": {"tl": 9999, "tr": 9999, "bl": 9999, "br": 9999},
            "position": {"type": "relative"}},
  "states": [],
  "propsByState": {"selected": {"fill": {"type": "color",
                                         "color": {"type": "color-style", "colorId": "gray-800"}}}} }
```

`states: []` on both is correct — the `selected` state is contributed by the enclosing `product`
element, and the indicator only supplies the styling for it.

The confirm button buys **the group's selection**, never a hardcoded product:

```json
"interactions": [{"id": "int_buy", "trigger": "tap", "actions": [
  {"id": "act_buy", "type": "purchase",
   "payload": {"product": {"type": "var", "variableId": "plans.selectedProduct"}}}]}]
```

**A price is a rich-text `variable` node in the copy — never literal text.** Literal text is a
number you made up or one that has gone stale; the variable resolves against the store. A
product-relative head must name a product declared in `_meta.screens[].products[]`, so on a card you
authored, **write that declaration yourself in the same update** —
[products.md → Declare the products yourself](products.md) owns the rules, including the one that
matters most: never do it when rewriting a flow, where the live declaration is carried forward.
Skip the declaration and the variable is what breaks: device preview returns 422, publish reports
*Unknown Product Id*.

**The preview has no store price** ([preview.md](preview.md#what-a-render-cannot-show-you)).
Judge the layout with sample prices passed to the render (`SKILL.md` phase 4), and never write a
sample price into the copy itself.

**Bind a price variable; never write the price as plain text for the user to swap later.** A
literal ships a fabricated price, which is worse than any layout defect because the user cannot see
that it is wrong. Same distinction as [`old-price`](flow-schema.md): check whether a claim is about
the *element* or about *what only the builder can write*.

**A `propsByState` entry may restyle an element; it must never resize one.** Colour, fill, opacity,
border *colour* are free. A **border `width`** that differs between base and `selected` changes the
card's outer size, and in a `width: fill` column every sibling re-measures with it — base `1` /
selected `2` makes the comparison table above the cards **grow on every tap** on a device, and
holding the width at `1` while changing only the colour fixes it (the same holds for the radio
rings). If a selected card needs more presence than a colour
gives it, change its `fill`, not its geometry. **No check catches this:** the
config validates, the structural checks pass, and two renders with different `default` cards are
byte-identical — a selected-state reflow needs a *tap*, which no check in this skill performs. Treat
any state that touches `border.width`, `width`, `height`, `padding` or `margin` as a defect on
sight, because you cannot see it.

**A tick badge is not a radio dot, and the difference bites.** The dot above works because when
unselected it has *nothing to draw* — no fill, no children. A tick badge has a **glyph child**, and
that glyph paints whether or not the badge is selected: styling only the circle via `propsByState`
leaves a ghost tick sitting on every unselected card. Hide the container instead, and give the row
holding it a fixed height so the cards do not change size:

```json
{ "id": "el_Tick", "type": "stack", "caption": "Tick",
  "props": {"width": {"type": "fixed", "value": 26}, "height": {"type": "fixed", "value": 26},
            "borderRadius": {"tl": 9999, "tr": 9999, "bl": 9999, "br": 9999},
            "visibility": {"type": "hidden"},
            "layout": {"direction": "horizontal", "alignH": "center", "alignV": "center",
                       "distribution": {"type": "gap", "gap": 0}},
            "position": {"type": "relative"}},
  "states": [],
  "propsByState": {"selected": {"visibility": {"type": "visible"},
                                "fill": [{"type": "color",
                                          "color": {"type": "color-style", "colorId": "accent"}}]}} }
```

The rule generalises: **`propsByState` restyles an element, it does not suppress what is inside
it.** Anything with children needs `visibility` — and hiding collapses the layout, so reserve the
space deliberately (trap 14 in [flow-schema.md](flow-schema.md)).

### A single-plan screen: the plan's text block is the product

A screen that sells one plan usually shows no card at all — just copy: the plan's name, the
price, the period, a trial line. **That text block is the product.** Recognize it as one even
when nothing about it looks like a card, and wrap it in the `product` element:

```json
{ "id": "el_plan", "type": "product", "caption": "Plan",
  "props": {"width": {"type": "fill"}, "height": {"type": "hug"},
            "groupId": "plans", "default": true,
            "product": {"id": "<product-uuid>"}, "layout": {…}, "position": {"type": "relative"}},
  "states": [{"id": "selected", "type": "system"}] }
```

Its children are the text elements the reference shows — `Premium`, `<uuid>.prod_price / year`,
and so on — laid out and styled exactly as the reference has them. `flowkit.single_plan(children,
product_id=…, group_id=…)` emits it and refuses an empty block.

The CTA buys the element's selection, exactly as on a multi-plan screen — `flowkit.purchase("plans")`:

```json
"interactions": [{"id": "int_buy", "trigger": "tap", "actions": [
  {"id": "act_buy", "type": "purchase",
   "payload": {"product": {"type": "var", "variableId": "plans.selectedProduct"}}}]}]
```

- **Never an empty or hidden `product` beside the copy.** The builder draws a childless `product`
  as a 1x1 box that breaks the layout around it and is hard to find and delete, while
  `config preview` collapses it — so the screen looks right until the user opens the builder.
  `verify-config.py` warns on one.
- **No `propsByState.selected`.** The element starts selected and there is nothing to pick, so
  it must not look pickable: style it in its base props and it draws exactly like the plain
  stack it replaces.
- The price variables sit **inside** the element's subtree, which is where every price variable
  sits in the real export that uses them ([products.md](products.md)).
- **The CTA buys `<group>.selectedProduct`, never a `const` id.** `default: true` makes the one
  card the selection, so the product is named in one place: swap it on the card in the builder
  and the button follows. A `const` names it twice, and the button keeps buying the old one. The
  one real single-card export does exactly this, and no real export pairs a `const` purchase with
  a `product` element on the same screen — `const` is for a screen with no `product` element at
  all ([products.md](products.md)). `verify-config.py` warns on the mix.
- Keep the `selectableGroups` entry and the element's `groupId` in agreement even though nothing
  reads the selection — the invariant is bidirectional and a stray `groupId` fails verify.

### Plans in a `bottom-sheet`

The sell lives on the screen, the picker lives in a sheet the CTA opens. Start from the catalog's
`bottom-sheet` entry through `flowkit.from_catalog()`: a header with a title and a close button
that already hides the sheet, then an empty `Content` stack for the plans and the sheet's own CTA.

The device presents it as a sheet over the screen only when all three hold. Otherwise the
transformer draws it inline over the page, open from the moment the screen appears, and
`flows config validate` warns `bottom_sheet_navigator_fallback`:

- it starts `visibility: hidden`, never `conditional` (the catalog entry starts hidden);
- an action opens it: a `showElement` whose payload is a **list of element ids**;
- no element inside it is `position: fixed`; the sheet's own position changes nothing.

```json
{"id": "act_open", "type": "showElement", "payload": {"elements": ["<sheet id>"]}}
```

`overlayColor` is the giveaway that this is a modal rather than a panel — it dims the page behind,
and it is a `bottom-sheet` prop that a `stack` does not have. Opacity is a **percentage** (trap 11).

**In the render, a docked element of the screen paints over the sheet:** the page's bottom-docked
CTA and legal row draw on top of a sheet made visible, burying its purchase button. On a device the
sheet is not part of the page: it opens as a screen of its own above it, so the one `showElement`
is the whole opening action.

Two more things:

- **The product group spans both.** The `product` elements live inside the sheet while
  `selectableGroups` is declared on the screen, and the sheet's CTA buys
  `<groupId>.selectedProduct` exactly as a flat paywall would. Nothing about the group is
  sheet-aware.
- **The render draws whatever `visibility` says and never runs the interaction.** So screenshot it
  twice — once as authored (sheet hidden) and once from a throwaway copy with the sheet visible and
  the page furniture hidden, which is what the opened sheet covers on a device. That verifies both layouts and
  proves nothing about the tap: whether `showElement` actually fires is an Adapty-app check.

### A hero with the content sliding over it: `sliding-sheet`

The "Overlay" hero: a picture fills the top of the screen and stays put, and a panel holding the
content starts partway down and rides up over the picture as the user scrolls. That is a
`sliding-sheet`, a real element. **It is not a `bottom-sheet`**: a bottom sheet is a hidden modal
that an action opens, with a scrim (`overlayColor`); a sliding sheet is always visible, nothing
opens it, and it has no scrim. Never fake it with a tall image followed by a card with rounded top
corners: that scrolls away with the content, which is exactly the difference the user asked for.

The shape: the sheet is a **direct child of the screen root**, at most one per screen. Everything
else at the root is the **cover**.

```json
"hierarchy": {"id": "root", "children": [
  {"id": "el_hero"},
  {"id": "el_sheet", "children": [{"id": "el_title"}, {"id": "el_plans"}, {"id": "el_footer"}]}
]}
```

```json
{ "id": "el_sheet", "type": "sliding-sheet", "caption": "Sliding sheet",
  "props": {"startPosition": 55,
            "width": {"type": "fill"}, "height": {"type": "hug"},
            "layout": {"direction": "vertical", "alignH": "center", "alignV": "start",
                       "distribution": {"type": "gap", "gap": 16}},
            "padding": {"top": 24, "right": 16, "bottom": 16, "left": 16},
            "borderRadius": {"tl": 20, "tr": 20, "bl": 0, "br": 0},
            "fill": [{"type": "color", "color": {"type": "color-style", "colorId": "white"}}]},
  "states": [] }
```

The catalog's `sliding-sheet` entry is the builder's own default: this shape holding one
placeholder text, exposed as its `content` slot. Replace that text with the screen's content;
do not ship it. `flowkit.sliding_sheet()` emits the same shape, and `screen()` refuses a sheet
that is not at the root, and refuses two.

- **`startPosition` is the sheet's share of the screen at rest, measured from the bottom.** `55`
  means the sheet covers the bottom 55% and the cover band is the top 45%. It is **not** "how much
  of the background shows" (that reading gives the inverse layout). Range 0–100, default 55.
- **The cover band is every root element except the sheet.** It is `(100 − startPosition)%` of the
  screen tall and pinned to the top. It drifts up more slowly than the content on scroll (parallax)
  while the sheet rides over it. **Screen `padding` and the top safe area apply to the cover, not to
  the sheet.** The sheet is full-bleed and carries its own `padding`. A root element positioned
  `absolute` or `fixed` belongs to the cover too, so the sheet scrolls over it.
- **The screen `fill` sits behind both** and does not move. It is the simplest route to a
  full-bleed hero, one that runs under the status bar with nothing to size: put the image in the
  screen's `fill` (the flat fill shape, trap 1) and leave the cover empty, or hold only a logo.
- **An image in the cover is sized by its own props.** This applies when it is the cover's only
  flow element and has `objectFit: cover`. With more than one element in the cover, the band lays
  them out like any stack, and overflow is clipped at the band's bottom edge.

  | the image's size | what the band draws |
  | :--- | :--- |
  | `width` fixed | inset by the screen padding and the top safe area like the rows below — **not** edge to edge, and not under the status bar. With `height` hug and an image that fits the band, it keeps that width from the leading padding and narrows where the band is narrower. Otherwise the width is ignored and the `width` fill row with the same height applies. For a hero that runs under the status bar, use the screen `fill` |
  | `width` fill, `height` fill | fills the band, inset by the screen padding and the top safe area. Drawn from its top edge: a taller image loses its bottom, not its top and bottom evenly (rendered, with and without a `previewValue`, and the same on a device), so keep the subject high in the file |
  | `width` fill, `height` fixed | exactly that height, top-aligned; the rest of the band shows the screen fill |
  | `width` fill, `height` hug | its natural height if that fits the band, cropped to the band if it is taller. The call is made from the image's **`previewValue`**; without one the image is treated as fitting, so a tall image letterboxes instead of cropping. Carry the preview ([`media.md`](media.md)) |

- **A fade over the hero: the image's own `fade`, a fill layer, or an overlay pinned to the band's
  bottom.** A hero `image` or `video` element fades into the screen fill with
  `fade=media_fade('bottom', <length>)` on SDK 4.4+, and shows whole on an older one
  ([flow-schema.md](flow-schema.md#a-media-fade-an-image-or-a-video-melts-into-what-is-behind-it)).
  The other three draw in the render: a gradient layer above the image in the screen `fill` (its stops span the
  whole screen, so the band shows only their top part); a cover `stack` at `height` fill whose
  `fill` is the image plus the gradient; and an `absolute` stack at `bottom: 0, left: 0, right: 0`,
  `width` auto, fixed height, listed before or after the image — that last one also drew on a
  device, with the sheet riding up over it on scroll. **Never anchor it `top` and
  `bottom` too**: that one stretched over the whole screen and painted over the sheet.
- **The footer goes inside the sheet, as its last child, or at the root.** Either way it is the
  screen's one pinned bar.
- **`scrollable` decides whether the sheet can grow.** With `true`, the sheet grows with its content
  and the screen scrolls. With `false`, the sheet is held at its start height and anything taller is
  cut off.
- **Give the sheet an opaque `fill`**, because it rides over the cover. Round the top corners only:
  the bottom edge sits at the screen edge, so bottom radii are never seen.
- **Put every tappable element inside the sheet, the close button included.** Not as an
  `absolute` element at the screen root: that one belongs to the cover band, and the preview does
  not draw it. On Android a tap on
  an element in the cover band does not register, while the same button works on iOS and works
  inside the sheet on both. `verify-config.py` warns on any interaction in the cover. A close
  button nobody can tap on Android is a store-review problem, not a cosmetic one. A video in a cover
  that also holds other elements can be letterboxed on a device, and there is no curved top edge,
  only corner radii.

**What the preview cannot show you.** A `flows config preview` screenshot is one frame at rest. It
cannot show the parallax, the sheet riding over the cover, or the Android tap problem. Put
*scroll the screen and watch the sheet ride over the hero, on iOS and on Android* into the device
check.

### A side-by-side pair of docked buttons

Two buttons on one row at the bottom, each with its own action. **If the row should stay put while
content scrolls, put both buttons inside one
[`footer`](#a-bar-that-stays-at-the-bottom-use-footer) as a horizontal stack and skip the
arithmetic below entirely.** What follows is for genuinely free-floating buttons.

The trap is treating them as one fixed container holding two relative children: the container
swallows the taps (same failure as [a bottom-docked button](#a-bottom-docked-button)). Each button
is **its own `fixed` element**, one anchored left and one right, and their widths have to add up:

```json
"props": {"position": {"type": "fixed", "left": 11, "bottom": 18},
          "width": {"type": "fixed", "value": 170}, "height": {"type": "fixed", "value": 50}}
```
```json
"props": {"position": {"type": "fixed", "right": 11, "bottom": 18},
          "width": {"type": "fixed", "value": 182}, "height": {"type": "fixed", "value": 50}}
```

Never set `left` **and** `right` on either one — that stretches it to full width and the two
overlap. Budget the row explicitly: `left + w1 + gap + w2 + right` should equal the device width
(here `11 + 170 + 17 + 182 + 11 = 391` on a 390pt phone). And leave the screen enough
`padding.bottom` to clear the whole bar, or the docked row lands on top of the last content —
measure it rather than assuming, with
[`render-measure.py`](render-measure.py).

### A screen transition

How a screen arrives is `payload.transition` on the `navigate` that opens it, so each route has its
own. Build it with `fk.navigate('scr_paywall', transition='slideIn')`, or pass
`fk.screen_transition('push', direction='up', duration=500)` to change a setting. Left out, the
screen arrives with the default push, so a user's request is the reason to set one.

| `type` | What the user sees | Fits | Starts as |
|---|---|---|---|
| `none` | The screen switches at once | a technical redirect after a condition | no other keys |
| `push` | Both screens move together | the next onboarding step | `left`, `ease-out`, 350 ms |
| `slideIn` | The new screen slides and fades in over the current one | a paywall, a modal | `up`, `ease-out`, 350 ms |
| `slideOut` | The current screen slides and fades away, showing the new one under it | closing a paywall | `down`, `ease-out`, 400 ms |
| `fadeThrough` | The new screen dissolves in; takes no `direction` | unrelated sections, tabs | `ease-in-out`, 300 ms |

```json
{"id": "act_…", "type": "navigate", "payload": {"type": "screen", "screen": "scr_paywall",
 "transition": {"type": "slideIn", "direction": "up", "easing": "ease-out", "duration": 350, "delay": 0}}}
```

- **Every key is required except on `none`.** `direction` is `left`, `right`, `up` or `down`, the way
  the moving screen travels: `left` moves it from the right edge to the left. `easing` is `linear`,
  `ease-in`, `ease-out`, `ease-in-out` or `ease-out-bounce`. `duration` and `delay` are whole ms,
  0–5000.
- **A malformed transition passes `flows config validate` and plays the default push.**
  `verify-config.py` is the check that stops it.
- **Only `navigate` takes a transition.** `navigateBack` plays the reverse of how the screen arrived,
  without the delay. `navigateNext` always plays the default push, so use `navigate` where the
  arrival matters. A `navigate` inside a `conditional` case or at a `timer`'s end takes one the same
  way.
- **Taps do nothing while a transition runs, and that includes its `delay`.** Keep `delay` at 0 unless
  the user asks for a pause. From On Appear the `delay` is different: the screen waits it while
  still live, then plays the transition ([On Appear](#on-appear-a-screen-that-moves-on-by-itself-an-element-that-appears-later)).
- **`slideIn` and `ease-out-bounce` can show what is behind the screens:** the first screen's bottom
  color or gradient. Choose another when the screens differ a lot in color.
- **The preview page never navigates, so a render cannot show a transition.** Say it is checked on a
  device, or in the looping preview in Flow Builder's Navigate to Screen action.

### What the user sees after they buy

A thank-you screen, the rest of an onboarding, an upsell, a screen for a cancelled payment: each is
a screen in the same flow, reached from the purchase's outcome. Pass each one to the helper, which
writes `payload.onResult` and refuses the two shapes that break it
([trap 16](flow-schema.md#16-a-purchase-or-restore-leads-on-only-through-onresult--a-navigate-beside-it-leaves-at-the-tap)):

```python
cta = fk.stack([fk.text('Continue')],
               actions=[fk.purchase('plans', on_success=fk.navigate('scr_thanks'))])
restore = fk.stack([fk.text('Restore')],
                   actions=[fk.restore(on_fail=fk.alert(title='Nothing to restore'))])
```

| Result | Flow Builder's label | When | The usual route |
|---|---|---|---|
| `success` | When succeeded | The store took the payment | The thank-you screen, the next onboarding step, or `closeFlow` |
| `fail` | When failed | The store refused it: a declined card, no network | Nothing, so they can tap again; or an `alert` saying what to try |
| `userCanceled` | When cancelled by user | They closed the store's sheet | Nothing; or a screen with a second offer |
| `pending` | When pending | Waiting for approval: Ask to Buy, a slow card | A screen saying access arrives once it is approved |
| restore `success` | When restore completed | The restore ran without an error, with access or without | A screen that reads true either way, or nothing |
| restore `fail` | When restore failed | The restore errored | An `alert`, or nothing |

- **Route only what the user asked for.** "Add a thank-you screen" is `on_success` alone; the
  other results keep the user on the paywall, as they do today.
- **A thank-you screen is a screen like any other:** it needs its own way out, a `closeFlow` or
  a `navigate`, or the user is stuck on it.
- **Say the app-side step in the reply.** The app must not close the flow when a purchase
  finishes, or the user never sees the next screen. In the app's purchase handler that means doing
  nothing and closing the flow on its close action: [Handle events](https://adapty.io/docs/ios-handling-events.md)
  for iOS, and the page of the same name for each other platform. If the user wants that code
  changed, offer to change it.
- **The preview page cannot buy, so a render shows each screen but never the route.**
  `python3 references/canvas.py draft.json --text` shows the arrows ("when bought"). Each result
  is checked by a sandbox purchase on a device; offer to walk them through one.

### A back button, and authoring an icon that does not exist yet

`navigateBack` needs no target — it pops the stack:

```json
{"id": "el_…", "type": "stack", "caption": "Back",
 "props": {"width": {"type":"fixed","value":40}, "height": {"type":"fixed","value":40}, …},
 "interactions": [{"id":"int_…","trigger":"tap","actions":[{"id":"act_…","type":"navigateBack"}]}]}
```

There is no `header` shortcut for this: the schema lists a `header`, but the server refuses it as
not supported yet. Build the bar as a `stack`. (`footer` has a stack's props too, but it is pinned
out of the flow; see [`footer`](#a-bar-that-stays-at-the-bottom-use-footer).)

**If the arrow glyph is not in `_meta.icons`, resolve it — do not author it.**

```bash
python3 references/icons.py --search arrow            # ArrowLeft, ArrowRight, ArrowCircleLeft, …
python3 references/icons.py ArrowLeft                 # the entry, ready to paste
```

The bundle ships with this skill, and `flowkit.icon()` refuses a name it does not contain while
`config()` declares whatever the tree uses, so both the wrong name and the missing declaration
are unrepresentable from the module. Copying an entry from another flow in the same account is
still safe — `_meta.icons` entries are inline SVG in the document, not uploaded assets, unlike
the `id`/`url` pairs in the do-not-lift list above. A text affordance ("Back", "Not now") remains
the right answer when no glyph fits.

> **Never author markup for a `phosphor` name — it is a non-answer, not a last resort.** A
> `phosphor` icon resolves from the renderer's own bundle and `raw` does not override it, so an
> invented lowercase name (`mf-lock`) draws **blank** whatever markup sits beside it
> (flow-schema.md trap 23). The bundle is the source. A `custom` icon is the opposite case and
> renders its own `raw`.

