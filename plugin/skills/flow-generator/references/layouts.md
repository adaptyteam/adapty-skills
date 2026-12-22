# Layouts: Phone, Tablet, custom widths

A flow can hold several layouts of the same screens: Phone (the default), Tablet, a phone or tablet
of one platform or size, a custom minimum width. Read this file when `flows config get` shows a
`layouts_count` over 1, or when the user talks about an iPad, a tablet, a small or large phone, or
one platform looking different.

## What each layout holds

The draft is one shared part and one part for each layout. `flows draft get --json` shows both:
`shared_config` and `layouts[]`, each layout with its `breakpoint`, `is_default` and its own `config`.

| Shared by every layout (`shared_config`) | Its own in each layout (`layouts[].config`) |
| :--- | :--- |
| texts and their translations (`localization`; a text element points at them with `_lid`), locales | the screens: elements, their order, every element prop (fill, size, padding, visibility, font preset) |
| theme colours and fonts, variables, components, fonts and icons in `_meta` | screen props (padding, background, scroll), `_meta.screens` |

So a **text or translation edit** and a **theme colour** change reach every layout, and an edit to an
**element or a screen** reaches only the layout it was made in. A screen added, renamed or deleted
with `config update` is added, renamed or deleted in every layout; any other change to a screen or an
element that `config update` writes goes to the default layout only.

## An edit on a flow with more than one layout

1. Read the draft: `flows draft get <FLOW_ID> --app <APP_UUID> --json > flow.draft.json`, and keep
   a copy as `flow.draft.backup.json`.
2. Make the change in **each** layout's `config.screens`. A layout made with `layouts add` keeps the
   default layout's element IDs, so the same edit applies by ID; a layout built by hand may not, so
   find the element there by what it is (its text, its role), and say so if you cannot.
   A change that must look the same everywhere and touches only colours or texts can go to the shared
   part instead, unless the token is used by elements that must not change: then add a new theme colour
   and point the element at it in each layout.
3. Gate each layout you changed: cut it from both files with `layout-config.py` and run `gates.sh`
   on the cut, with the backup's cut as `BASELINE`.
4. Preview each layout on its devices ([Previewing one layout](#previewing-one-layout)).
5. The approval ask names the layouts that change, and any layout left as it was and why.
6. Write with `flows draft update <FLOW_ID> --app <APP_UUID> --file flow.draft.json --yes` after the user's
   yes. It writes the draft whole: each stored layout stays in `layouts` or goes into
   `deleted_layout_ids` (in neither: refused with `flow_draft_layouts_missing`), and its
   `remote_configs` replace the stored list. The file's `updated_at` is the lock: a `409`
   `flow_config_conflict` (exit 4) wrote nothing (the draft changed after the read, a layout deleted
   since included), so read the draft again and redo the edit on it. A `400`
   `flow_draft_layout_unknown` (exit 4) wrote nothing either: a layout ID the draft does not have;
   read the draft again and redo the edit on that read, not only its IDs (after your own first write
   to a published flow, the new IDs are in `layout_id_map`).
   Never use `config update` here: it would write the default layout only.

Over MCP, steps 1 and 6 are `flows_draft_query` and `flows_draft_edit`, which take a short Python
program (their descriptions give its variables); call `flows_draft_edit` only after the same yes as
`draft update` and `layouts delete`. On a `flow_config_conflict` it writes nothing and does not run
the program again: it answers `written: false` with the reason and the advice to follow before the
next call. When the fresh read changes what that next call deletes or replaces (a layout, a remote
config), ask the user again before it.

## Previewing one layout

The render page draws one config, and `--device` only picks the frame: `flows config preview
--device ipad-pro-13` on a `config get` config shows the **default** layout in an iPad frame, not the
Tablet layout. To see a layout, make its config first:

```bash
python3 references/layout-config.py flow.draft.json --list        # the layouts and their IDs
python3 references/layout-config.py flow.draft.json Tablet        # prints the config file it wrote
DEVICE=ipad-pro-13 bash references/shoot.sh <that file> <screen ids>
```

The file is the config the server publishes for that layout, so `flows config validate` takes it too.
It is for preview and validate only: never send it to `flows config update`, which would write it
over the default layout and add or delete screens in the other layouts. To change a layout, use
[An edit on a flow with more than one layout](#an-edit-on-a-flow-with-more-than-one-layout).
Render each layout at the edges of the devices it serves:

| Layout | Devices |
| :--- | :--- |
| Phone | `iphone-se-3` and `iphone-18-pro-max` |
| Phone small or large | the same edge of that size only |
| Tablet | `ipad-mini-8-3` and `ipad-pro-13`, also `ORIENTATION=landscape` |
| Custom, min width N | the first device wider than N and the widest one |
| The default layout | also every device no other layout covers: a flow with no Tablet layout is drawn on an iPad from the default layout |

## "It looks wrong on an iPad" (or a small phone, or Android)

1. Show it first: render the layout that device gets. With no Tablet layout, that is the default layout
   on `ipad-mini-8-3` and `ipad-pro-13`.
2. Pick the cheapest fix that does the job, by what has to differ on the wide screen:

   | What has to differ | Fix | What it costs |
   | :--- | :--- | :--- |
   | only that the content does not stretch across the wide screen: a readable column in the middle | **A capped column**: `width: {type: "fill", max: N}`, `flowkit.stack(..., max_w=N)`, [patterns.md → A readable column on a tablet](patterns.md#a-readable-column-on-a-tablet-a-capped-fill-width) | nothing later: still one layout, and a phone narrower than N keeps its full width. Sizes stay the phone's |
   | only that some blocks stand side by side (cards in a row, a card beside its list), on a screen whose content already fills the iPad's height at a size that reads well there | **Adaptive direction** on the stack that holds them: `layout.adaptive`, `flowkit.stack(..., adaptive=True)`, [flow-schema.md → trap 29](flow-schema.md#29-layoutadaptive-turns-a-gap-stack-from-its-base-props-only-and-as-designed-only-on-a-new-enough-sdk) | nothing later: still one layout, every later edit is made once. Sizes stay the phone's and the screen stays as wide as the device; it also turns on a turned phone or an opened foldable (from 600 pt), and on an older SDK the stack keeps the phone direction (trap 29 says which, and the one line to tell the user) |
   | the iPad render shows phone-sized text with a large empty band, or the margins, sizes, what is shown or its order must differ | a **layout of its own**, adapted as in [A tablet layout](#a-tablet-layout) | every later edit to an element or a screen is made in each layout ([An edit on a flow with more than one layout](#an-edit-on-a-flow-with-more-than-one-layout)): say so in the ask |
   | both | a layout of its own; the adaptive stack goes inside it | the same |

   The user's words choose when they name the thing: "a layout for the tablet" or "an iPad version"
   is a layout; "put the cards in a row on the iPad" is adaptive direction; "it should not stretch,
   keep a column in the middle" is a capped column. When only the looks were
   named ("looks weird on the iPad"), choose by the render: adaptive direction alone keeps the phone's
   sizes, so a phone screen drawn on an iPad with half of it empty needs the layout. When you offer
   adaptive direction, say in one line what it leaves as it was (sizes, full width), so the user can
   ask for the layout. On a flow that already has several layouts, an adaptive stack goes into each
   layout it should apply to.
3. Render the new or changed layout on its devices and the phone layout on `iphone-17`, and show both
   in the approval ask.

### A tablet layout

`flows layouts add <FLOW_ID> --app <APP_UUID> --device tablet` (or `--device phone --size small`, `--device tablet --platform android`)
copies the default layout's screens. A copy, or a copy with only wider margins, is still a phone
screen in the middle of an iPad. In the new layout's screens, change all four:

1. **Content width:** the screen's top-level blocks get a capped width of 600–720 and the screen
   `layout.alignH` `center` ([patterns.md → A readable column on a tablet](patterns.md#a-readable-column-on-a-tablet-a-capped-fill-width)).
2. **Vertical placement:** the screen `layout.alignV` `center`, and a block that is `fill` in height
   on the phone (tabs, tab contents) becomes `hug`, so the content sits as one group in the middle.
   A screen that scrolls on the phone may keep scrolling; then make it fill the height instead.
3. **Sizes, about 1.3×:** add a tablet copy of each text style the screen uses to `theme.typography`
   (the theme is shared, the copy is unused by the phone), and point this layout's texts at the copies;
   scale icon sizes, fixed button and tab heights, card padding and gaps by the same factor.
4. **Arrangement**, only where it helps: an adaptive stack, or a card beside its list.

Then render it on `ipad-pro-13` and `ipad-mini-8-3`: **no empty band over a quarter of the screen's
height, and the text visibly larger than on the phone render.** Fix and render again until both hold.

`layouts add` saves the draft at once, so say in the ask that it adds a layout, and run it after
the user's yes. `layouts delete` deletes a layout's screens: only on the user's yes to that layout by name.
