# Adapty Flow config — schema, invariants, traps

Everything here is a fact about the flow config JSON, verified against three real
`schemaVersion` 9 exports. Facts that hold in only some of them name which. Nothing here is
a procedure — the structure is visible in the file you are holding, so read it there.

Three exports are the corpus, referred to by short name throughout:

| Name | What it is |
| :--- | :--- |
| `quiz` | 5 screens — welcome → single-choice quiz → two genre branches → paywall. One reusable component, one declared custom variable, stock theme, two products. |
| `timer` | 3 screens, a countdown timer, four uploaded custom fonts, `status: "draft"`, no products. |
| `comparison` | 1 screen, comparison-table paywall, one custom typography preset, one product. |

`timer` and `comparison` carry the **same** `id` and differ in `status`. They are the draft
and the published version of one flow — see [Flow status](https://adapty.io/docs/builder-save-publish.md).
That is the evidence that `id` names the flow, not the document — which is also why the CLI
takes the flow id as an argument and not from the file. See
[Browser export versus CLI config](#browser-export-versus-cli-config) below.

All three carry exactly one locale (`en`). Like every flow, they keep their localizable values
in the localization catalog, [below](#localization-the-catalog).

## The envelope

Nine top-level keys. All nine are present in all three exports. Two more are optional and absent
from the three: `previewValues` ([Preview values](#preview-values-previewvalues), below) and
`screenShownAction` (its row in the table).

| Key | Shape | Notes |
| :--- | :--- | :--- |
| `id` | UUID | Identifies the **flow**, not the document. Two exports in the corpus share one. The CLI takes the flow id as a command argument, so this is not what routes a write. |
| `status` | `"draft"` \| `"dirty"` \| `"publication_failed"` \| `"published"` | **Present in a browser export, and not part of the CLI config document — see below.** Four values observed on the envelope: `draft`, `dirty` (a save over a flow that already has a published version — the draft has diverged from what users see), `publication_failed` (a publish attempt that the transform service rejected), and `published`. The dashboard shows six statuses (Draft, Dirty, Publishing, Failed, Published, Archived); a saved-but-unpublished edit over a live flow is the "Dirty" state, not a third JSON value. |
| `schemaVersion` | the number **14**, the builder's latest | **The number declares which migrations the document has already been through**, and the builder acts on that declaration alone: on load it applies every registered step whose version is greater than the flow's, then stamps its own latest. So the number is a claim about the shapes inside, not a label. Three consequences, and they are the whole rule. **Never raise it by hand**: a document stamped 13 has every step up to 13 skipped, so an inline value stamped 13 is never moved into the catalog: it still publishes, but the Flow Builder's languages view does not list it, so nobody can translate it there. The only ways a document reaches 14 are the builder saving it and `localization.py catalog`, which does the 013 and 014 conversions and stamps the number together. **Never stamp past 14** — a version ahead of the builder's latest throws `Downgrade is not supported` and the flow will not open. **A fetched flow below 14 is converted before anything else**: at 12 or 13, `localization.py catalog` over it; below 12, migrations 011 and 012 are the builder's alone, so the user opens the flow in the Flow Builder and saves it, and you fetch it again. `flowkit` emits array fills (010), structured product refs (011) and the screen registry (012) itself and gets 013 and 014 from `localization.catalog()`, so it stamps **14**. |
| `components` | `{}` or `{"pb_XXXXXXXX": {map, hierarchy}}` | Reusable blocks with the same `{map, hierarchy}` shape as a screen's `elements`. Referenced from a screen hierarchy as `{"id": "pb_XXXXXXXX", "type": "global"}` — a hierarchy node with no entry in that screen's `map`. Empty object in `comparison`. May be present and referenced by nobody. |
| `screens` | `[{id, props, caption, elements: {map, hierarchy}, selectableGroups, products}]` | Array order is flow order; `screens[0]` is the entry screen, unless the app opens the flow on a screen by its name. **`caption` is the screen name**, the name in the Screens panel. From `schemaVersion` 14 it is required and unique in the flow: 1 to 100 characters after a trim, stored in NFC, no emoji, invisible or control character, compared case-sensitively (`flowkit.screen(caption=)` and `verify-config.py` refuse a name that breaks these rules; `localization.py catalog` names the screens of an older flow as the Flow Builder does: a unique valid name stays; in another name a line break becomes a space, emoji and invisible characters go, and a long name is cut at the last word boundary at or before 100 characters; an empty name gets `Screen <position>` and a repeat the next free number, never a name another screen of the flow has). A copy of a screen gets the next free number, as the Flow Builder gives it: `Plans` gives `Plans 2`, or `Plans 3` when `Plans 2` is taken, never `Plans copy`; a new screen with no name from the user gets `Screen <max+1>`, max being the largest n of the names `Screen <n>` in the flow (`Screen 1` when there is none): a gap is never filled. The flow keeps no record of deleted names, so after the screen with the largest number is deleted, a new screen or a copy can get its name again: when the app opens the flow by a deleted name, give the new screen another name. The app reads it as `screen_name` of the custom action `adapty_screen_shown`, which the flow sends on each screen show when `screenShownAction` is `true`; no author action may use that id, in any flow. Renaming a screen of a published flow breaks an app that opens the flow by the old name: say so before you rename one. `selectableGroups` is `[]` on screens with no groups, never omitted. `hierarchy` is a single rooted node — see below. **`products` is the screen's Product + Offer registry, and it is what `_meta.screens[].products[]` is derived from** — [`products.md`](products.md) owns the rules, including the one that matters most here: absent and `[]` mean opposite things, so omit the key rather than emptying it. The three exports in this corpus are v9 and carry the other five keys only; a screen you did not export yourself has six. |
| `localization` | `{locales, defaultLocale, content}` | `locales`: `[{id, code, name}]`, e.g. `{"id": "en", "code": "en", "name": "English"}`. `defaultLocale`: a locale **id**, and it must name an entry in `locales`. `content`: the catalog, one entry per localizable value. There is no top-level `locales` or `defaultLocale` to write: `localization.py catalog` drops a legacy pair, and the server echoes it back on save, which the catalog outranks. [Localization: the catalog](#localization-the-catalog) owns the rules. |
| `variables` | `[{id, name, valueType}]` | **The variables the author created** — `{"id": "var_ddvg4jeg", "name": "app.permission.location.allowed", "valueType": "boolean"}`: flow-owned ones, values the app sets (trap 25), and calculated `formula` and `date` variables (trap 27). Built-ins are never declared here. `[]` in `timer` and `comparison`. |
| `theme` | `{typography: [{id, name, settings}], colors: [{id, name, light, dark?}]}` | Per-project design system. **Not a fixed vocabulary** — see [Shape traps](#shape-traps). `colors[].dark` is present only where dark mode was configured (`quiz` only). |
| `screenShownAction` | boolean, or absent | **Optional, off by default:** "Send screen shown events" in the Flow Builder's Flow settings, Events. Only `true` turns it on: then on each screen show, also after Back, the flow sends the custom action `adapty_screen_shown` with the argument `screen_name` (the screen's `caption`) to an app whose SDK reads custom action arguments. Absent or `false`: the flow sends none. The app opening the flow on a screen by its name works either way. Set it (`flowkit.config(screen_shown_action=True)`, or the key on the fetched config) only on the user's choice. When the user asks that the app learns which screen shows (for example to resume the flow later), offer both: the app's flow analytics callback saves `screen_name` from the last `flow_screen_showed`, with no flow change, or this setting. When it is set, put in the approval ask that once published, every released app version on Adapty SDK 4.4 or later gets `adapty_screen_shown` on every screen, so a handler that closes the flow, shows an alert or logs on any custom action does so on every screen: the released versions must ignore an action id they do not know (the `adapty-integration` skill writes the handler; [Send screen shown events](https://adapty.io/docs/flow-start-screen.md)). On an edit keep the value as read. `verify-config.py` refuses a value that is not a boolean, as `flows config validate` does. |
| `_meta` | `{icons, fonts, screens}` | `icons`: `[{name, weight, raw}]`, `raw` being literal SVG markup. `fonts`: `[{id, name, url, iosName, androidName, faces}]`, `[]` in `quiz`; `faces` is one entry per uploaded weight and style, `{id, url, iosName, androidName, weight, italic, isDefault}`, and the top-level `url`/`iosName`/`androidName` copy the default face. An older entry has no `faces` and is still accepted. **Carry `fonts` through untouched, `faces` included; never write an entry yourself** — [trap 8](#8-custom-fonts-do-not-ship-with-the-flow). `screens`: an object keyed by screen id, holding that screen's declared products — `{"<screen-id>": {"products": [{"id": "<product-uuid>", "flowProductId": "<flow-product-uuid>"}]}}`. An entry also carries `offerId` when the binding has one, between `id` and `flowProductId`. Screens with no products have no entry at all. **Rewriting a flow: carry `screens[].products[]` through untouched. Authoring one: derive it with `flowkit.predeclare()`.** [`products.md`](products.md) owns the rules and the reasoning. |

`elements.hierarchy` — and a component's `hierarchy` — is **one node, always
`{"id": "root", "children": [...]}`**, and `root` has no entry in `map`. True of 9 of 9
screens and 2 of 2 components. Nesting is arbitrarily deep, and a node takes one of **three**
key-sets across the corpus's 257 hierarchy nodes:

| Node | Count | Notes |
| :--- | :-- | :--- |
| `{"id": "el_…", "children": [...]}` | 126 | Includes all 11 `root` nodes. **7 of the 126 carry `children: []`** — an empty collection, not a missing key: 6 in `timer`'s screens and 1 in its component. |
| `{"id": "el_…"}` | 130 | Childless, `children` omitted entirely. |
| `{"id": "pb_…", "type": "global"}` | 1 | The component reference. Carries no `children` key. |

So childless is written both ways in real exports, and neither is canonical — see trap 6. A new
screen that omits the `root` wrapper, or that makes `hierarchy` an array of nodes, does not
render.

An element inside `elements.map` has at most seven keys: `id`, `type`, `props` always;
`states` on every screen element in all three exports and on no element inside `components`
(the builder also opens a screen element without it);
and `caption`, `interactions`, `propsByState` optionally. `props` content varies by `type`.

### Preview values: `previewValues`

An optional top-level map from a variable id to the value a preview shows for it, for the values
only a device has: a price, an offer, what the user types, the SDK version, a value the app sets.
It is saved with the draft, and the Flow Builder canvas and `flows config preview` draw it. The
phone preview (Test on Device) and the transform service never read it: a phone always shows the
store's price, the user's own text and the value the app sends, else the Initial value. A samples file for `shoot.sh` (`SAMPLES=`) takes the same keys and values and reaches only
the render.

```json
"previewValues": {
  "<productUUID>.prod_price": "$119.99",
  "<productUUID>.is_free_trial": true,
  "<productUUID>.is_pay_up_front": false,
  "<productUUID>.is_pay_as_you_go": false,
  "<productUUID>.offer_full_duration": "1 week",
  "<productUUID>@monthly.prod_billing_price": "$9.99",
  "name.value": "Alexandra",
  "sdk.version": "4.2",
  "var_user_goal": "can_we_talk"
}
```

| Key | Previews |
| :--- | :--- |
| `<productUUID>.<field>` | a field of a product the flow declares in `_meta.screens`, from the closed set in [trap 4](#4-built-in-variables-are-referenced-but-never-declared): a price, an offer value, an `is_*` flag. A group's `selectedProduct.<field>` reads it while that product is selected |
| `<productUUID>@monthly.<field>` | the same field of that product's [monthly plan](products.md#a-yearly-product-can-be-sold-under-its-monthly-plan) binding |
| `<customId>.value` | what the user types into the input with that `customId`, on any screen; on the render page the input itself still draws its placeholder |
| `<variable id>` of an app-set variable | the value the app would send ([trap 25](#25-a-value-only-the-app-knows-is-an-app-set-variable)); with no entry the preview uses the Initial value |
| `sdk.version` | the installed SDK version, `"major.minor"` or `"major.minor.patch"` |
| `<formula variable id>` | **a samples file only.** A formula that reads an answer, a product or an offer draws as its `{{name}}` token in a render, samples of what it reads included. A sample keyed by the formula's own id draws in its place: a number, or a string for exact digits or a date as the text shows it (`"$1.15"`, `"December 14"`) |
| `system.region`, `system.language` | **a samples file only.** The render always reads region `"US"` and language `"en"`, so a sample (`"DE"`, `"de"`, or `null` for a phone with none) replaces that operand in every condition of the rendered copy. The builder takes both from its Preview settings, never from this map; the platform follows `DEVICE=` |

- **A value is a string, a number or a boolean, of the variable's own type:** a price, a period, a
  title or a name is a string, an `is_*` flag a boolean, a number wheel's value a number. A value
  of another type, and a key no variable has (a product the flow does not declare, an input that
  is gone, a typo), is ignored without a word: the render keeps its own value or the token.
  The schema check in `flows config validate` names only a value that is none of the three.
- **Each field is its own key.** A sample `prod_price` leaves `prod_price_per_week` at what the
  preview works out, so give every field the screen shows its own sample.
- **One map for every language.** A saved value is not localized: it shows in each language the
  flow has. A samples file is per render, so a `LOCALE=` render can take that market's format.
- **One payment mode per product, at most.** `is_free_trial`, `is_pay_up_front` and
  `is_pay_as_you_go` are one choice on a device. `shoot.sh` refuses a samples file with two of
  them `true`; nothing checks a saved map, where every condition reads both as written. Write all three or none: one `true` and two
  `false`, or all three `false` for no offer. A flag does not change `offer_price` or the
  periods, so set those beside it.
- **It wins over what the preview works out,** in texts and in conditions alike, and on the Flow
  Builder canvas too: a sample price stands in for the price the builder takes from the app's
  products, with nothing to mark it as a sample. It goes away when someone empties its field in the
  builder's Variables panel, or when the key is deleted.
- **Selections have their own defaults.** Which plan, option or toggle starts picked is the
  group's `default`. An app-set override uses the existing variable's id and keeps its Initial
  value in `variables[]`.
- **The user's entries are theirs.** Carry the map through a rewrite as read. A sample only your
  own render needs goes to the render (`SAMPLES=`, `SKILL.md` phase 4), never into this map.
  Write the map only when the user asks what the builder preview should show, with
  `flowkit.set_preview_values(doc, {...})`: it merges, `None` removes a key, and it refuses what
  `verify-config.py` warns on. Say it shows on the canvas unmarked and never on a device. For an
  app-set value, also say that the phone preview shows its Initial value, so text and conditions
  with the preview value are tested on the canvas, and On app value routes only in the app.
  Renaming an input's `customId` leaves its value under the old id, unused: move the key with it.

## Localization: the catalog

Every localizable value lives in `localization.content`, and the field that shows it holds only
a reference:

```json
"content": {"_lid": "lc_0"}
```
```json
"localization": {
  "locales": [{"id": "en", "code": "en", "name": "English"},
              {"id": "fr", "code": "fr", "name": "French"}],
  "defaultLocale": "en",
  "content": {"lc_0": {"kind": "rich-text",
                       "values": {"en": [{"type": "paragraph", "content": [ … ]}],
                                  "fr": [{"type": "paragraph", "content": [ … ]}]}}}}
```

**Which fields are localizable, and nothing else.** A field is a ref if and only if it is one of
these, on a screen element or inside `components`:

| Field | Entry `kind` | A value holds |
| :--- | :--- | :--- |
| `text` `props.content` | `rich-text` | an array of paragraph blocks, or a plain string |
| `props.placeholder` on the eight inputs and pickers | `rich-string` | a plain string, or an inline-node array |
| `image` `props.image`, `props.imageDark` | `image` | the whole `{id, url, previewValue?}` object |
| `video` `props.video`, `props.videoDark` | `video` | the whole video object |
| an `image` or `video` layer in a `fill` or a theme colour | `image` / `video` | the same objects; the flat value is also accepted |
| `alert` action `payload.title` / `payload.message` | `rich-string` | a plain string |
| `openUrl` action `payload.url` | `rich-string` | a plain string, or text, variable and token nodes — never paragraphs |
| a `custom-element`'s `props.fixedValues[].value` of a `text` / `image` field | `rich-string` / `image` | a plain string or text and variable nodes / the `{id, url, previewValue?}` object; one entry per field. `localization.py catalog` does not move it: `flowkit.catalog_data()` does ([custom-elements.md](custom-elements.md#data-what-the-flow-passes-and-what-the-view-sends-back)) |

Actions count wherever they sit, including inside a `conditional` action. A per-locale URL is
how a flow sends each language to its own Terms or Privacy page; the default locale's value is
the one every other locale falls back to, so it must hold an address. Names, ids, fills,
geometry and a background image inside a `fill` are never catalogued.

**Six rules, and every edit has to keep all of them.**

1. **`values` is keyed by locale ID**, `localization.locales[].id`, not by language code. The two
   are often equal and nothing guarantees it; the device link and the SDK match on the code.
2. **An absent or empty value falls back to the default locale.** `""`, `[]`, a paragraph holding
   only empty text, and an empty media url all count as absent. So an untranslated field shows
   the default-language text, never a blank. **Never copy the default value into other locales
   to fill them**: that turns "not translated yet" into an explicit value nobody translated, and
   for media it puts the base64 preview into the published config once per locale.
3. **Edit a translation in place**: change `content[id].values[localeId]` and keep the id, the
   ref and every other locale. Do not delete and re-add an entry to change it.
4. **An entry is shared by every ref that names it.** Editing its values changes every field
   that shows it. When one use must change and the others must not, give that field its own entry
   (`localization.copy_entry()`) and point its ref at the copy.
5. **Conditional text keeps its `switch` on the property.** Each branch is
   `{"type": "const", "value": {"_lid": "…"}}` with an entry of its own, so the predicates exist
   once and are translated per branch. A whole switch is never an entry's value.
6. **An id names an entry of THIS flow.** Ids are opaque (`lc_N`), minted past every id the flow
   already uses. A ref copied from another flow names that flow's entry, or nothing (trap 24).

**Write inline, then catalogue.** Every `flowkit` helper, every template in
`component-catalog.json` and every saved snippet uses the inline authoring form,
`{"_localizable": true, "values": {"<localeId>": …}}` — easy to build, easy to read, and not
what is stored. `flowkit.config()` catalogues its own output. Anything you put into a **fetched**
config yourself stays inline until you run:

```bash
python3 references/localization.py catalog draft.json
```

It moves every inline value into the catalog under fresh ids, leaves every existing ref and
translation exactly as it was, gives the screens the names of migration 014, and stamps 14. It is a
port of the builder's own migrations 013 and 014, so the result is the document the builder would have stored. It prints `DROPPED` and exits 1
when a value could not be carried: one under a locale the flow does not declare, or a branch of
conditional text whose locale does not match the default locale's cases. Report each one.
`verify-config.py` refuses a catalogued document that still holds an inline value, so a
forgotten run is caught before the write. The transform service would publish it — it reads an
inline value the way it read flows before the catalog — but the Flow Builder's languages view
lists only catalogued text, so an inline field cannot be translated there.

**To read a document, read it through the catalog.** `localization.resolve()` returns a view
with every ref inlined where it is used; `verify-config.py`, `diff-config.py`, `snippet.py` and
`flow-audit`'s checker all read that. The view is for reading: it duplicates shared entries and
drops the catalog, so writing it back would split every shared entry.

**After a conversion, an Open URL link holds a value for the default locale only.** That is
correct: the other languages fall back to it, so do not copy it into them. **And the Flow Builder
saves only a changed flow:** a flow the user opens to have the builder migrate it needs one real
edit before the save, or nothing is written.

`flowProductId` is a UUIDv5 over `screenId:productId[:offerId]`, hashed with an empty namespace.
Derive it with `flowkit.flow_product_id()` ([products.md](products.md)). Never invent one, and
never lift one from another export — it is scoped to the screen it was derived for.

## Browser export versus CLI config

The corpus above is three **browser exports**. What `adapty flows config get` returns is an
envelope around the same document:

```json
{"config": { … the ten keys above … }, "remote_configs": …, "status": …, "updated_at": …}
```

Three differences, each visible on a live round trip:

- **`status` and `updated_at` belong to the envelope, and the API owns both.** `status` put
  inside `config` is **discarded** on save; `updated_at` is an epoch integer and doubles as the
  optimistic lock. So the two envelope keys a browser export shows top-level are not yours to
  write — `SKILL.md` owns what to do instead.
- **Unknown keys survive when nested and are dropped at the top level of `config`.** A key the
  API does not recognize anywhere inside `screens`, `props`, `theme` or `_meta` comes back
  byte-identical; the same key added beside `screens` does not come back at all. Preserve
  unrecognized nested keys as a rule, and never park scratch data at the top level.
- **A round trip is otherwise faithful.** 108 of 108 elements, `selectableGroups`, the `fill`
  array form, every element `id` and all six actions returned unchanged from a 108-element
  screen. Fidelity is not the risk; what the builder will *render* is (trap 10).

## Invariants

Twelve referential invariants, verified to hold in all three exports. Each is a place an edit
silently produces a file that parses cleanly and is wrong. One exception to "verified":
invariant 11 is **vacuously** true at one locale, since the corpus is single-locale — it is
the one invariant on this list that a real multi-locale export has never exercised.

| # | Invariant | Broken by | If violated |
| :-- | :--- | :--- | :--- |
| 1 | Every key in `elements.map` equals that element's own `id` | copying or duplicating an element | The Flow Builder on load and the publish make the two one: an `id` no other element holds stays, and the key and the hierarchy take it; a missing or repeated `id` becomes the key. So what the Builder saves and what publishes is not the file you wrote, and actions and conditions, which name an element by `id`, lose their target when its `id` gives way. Write them equal: `references/verify-config.py` resolves targets by key and refuses a mismatch. |
| 2 | On a **screen**, `hierarchy` references only ids present in `map`, and every id in `map` appears exactly once in `hierarchy` | adding or removing an element | A hierarchy id absent from `map` renders nothing. **Two hierarchy ids legitimately have no `map` entry, and both must be excluded before you check anything:** `root`, the mandatory wrapper node, on every screen and every component; and any `{"id": "pb_…", "type": "global"}` node, which points into `components` instead. Counting either as a violation reports false corruption — `root` on all 9 screens, `global` once in the corpus. The bijection itself holds for every screen but **not inside `components`**: `timer`'s component has a `progress-bar-loader` in its `map` that no hierarchy node references. A `map` entry the hierarchy never reaches is therefore not proof of corruption and is not yours to prune. |
| 3 | Every `navigate` action's `payload.screen` names an existing screen — **including targets nested inside a `conditional`'s `cases` and `default`**, which is where a dangling one hides, since the branch that reaches it may never be the one you looked at | **screen deletion** | **Publish blocker.** A Navigate action with a destination that no longer exists is an incomplete interaction, and [Common issues](https://adapty.io/docs/flow-common-issues.md) names it explicitly: it "also occurs when the destination screen is deleted after the action is set up." The flow will neither preview nor publish. |
| 4 | Every `product` element's `props.product.id` is declared in `_meta.screens.<thatScreenId>.products[]` | moving a product element to another screen | **Publish blocker** — a product element with no product attached. Declaration is per screen, so a moved element arrives **unattached on its new screen**, and no edit you can make to the JSON clears that. There is no re-keying fix: see [`transforms.md`](transforms.md#decisions-you-must-disclose) decision 2 for the exits, and [`products.md`](products.md) for why binding is not yours to write. |
| 5 | A price variable resolves by **one of two forms**, and which one decides what it must name. Product-relative — `<productUUID>.prod_price_per_*`, head is a product id declared in `_meta.screens` (in the corpus, always on the same screen that reads it). Group-relative — `<groupId>.selectedProduct.<field>`, head is a `product`-typed `selectableGroups` id, **not** a product id | copy rewrite, moving a screen or element | The price renders empty. Nothing fails loudly. **Validate the head against the form, or you generate a false positive:** checking the first segment of a group-relative variable against the product list rejects a valid file and invites an agent to "repair" correct work. Provenance, precisely: the product-relative form is the only one in the corpus. The **field names are documented** — [Element variables](https://adapty.io/docs/onboarding-variables.md) lists `prod_price` alongside `prod_price_per_{day,week,month,year}`. What is unverified is the group-relative **reference syntax** `<groupId>.selectedProduct.<field>`: it appears in no export and on no docs page, only in a live Flow Builder screen. **That syntax is now device-verified and safe to author:** on a real device a root-level line reading `<groupId>.selectedProduct.prod_price` resolved to a real price and **changed as each card was tapped**, so it tracks the live selection rather than resolving once. `prod_price_per_month` on an **annual** product likewise resolved to a real derived figure, so a per-month field does not require a monthly product. Preserve it verbatim where you find it, and authoring it is fine. [`products.md`](products.md) owns the handling rules. |
| 6 | Every `selectableGroups[].id` has at least one member element carrying that `groupId`, and every `groupId` in use has a declared group | branching edits | A group with no members and a member with no group are both broken selection state. Groups are per screen and typed (`single_choice`, `product`). One naming rule: a `groupId` should be **unique across the flow**, not merely its screen — two screens sharing `"products"` break selection rendering. A `groupId` that starts with a digit (`1a`) publishes: the service turns it into a valid script name. |
| 7 | Every `const` compared against `<groupId>.selectedOptionId` matches some member's `customId` | branching edits, renaming an option | The case never matches, so every user takes the `default` branch. Silent — the flow still routes somewhere. |
| 8 | Every `colorId` and every `font.preset` resolves in **that file's own** `theme` | pasting a screen from another flow | **A hard 422 when the flow has text styles of its own** (a non-empty `theme.typography`, as every builder-saved flow has). A screen pasted in from another flow kept `font.preset: "button-label"`, a preset the destination theme does not define; device preview returned `unknown_font_preset` as **severity `error`**, once per text element, blocking the whole flow. `config update` had saved it without complaint. So this is a publish blocker, not a cosmetic drift — and `references/verify-config.py` catches it, which is the check earning its place. Fix by repointing to a preset the destination theme has, not by adding the source's name to the theme. Never validate these against a remembered list of built-in names — see [Shape traps](#shape-traps). |
| 9 | Every `family.id` names a font **this app** has — its id, or its family name (trimmed, any case) when exactly one of the app's fonts has that name — via **all four** reference paths: an element's `props.font.family.id`, `theme.typography[].settings.family.id`, a state override's `propsByState.<state>.font.family.id`, and a rich-text span's `attrs.family.id` (a span's `family: null` clears the family and references nothing) | pasting a screen from another flow or another app, editing or deleting a typography preset | `missing_flow_font_meta` blocks publishing. Publishing looks every reference up in the app's own fonts and ignores the `_meta.fonts` the config carries, so a font copied from another app's flow fails even with its entry carried along. Only `flows config validate` sees the app's fonts; `verify-config.py` warns on a reference `_meta.fonts` lacks. **Check every path or you check nothing**: element-level refs number 7 in `timer` and 0 in both `quiz` and `comparison`, so in `comparison` all three declared fonts are reached only through theme presets, and in `timer` the element and preset paths together are what reach all four. A check that reads only element props would find `comparison`'s `_meta.fonts` entirely unreferenced and could license deleting them. Resolving here also does not mean the font ships — trap 8. **Two fixes, and the user picks, since both change something:** [trap 8](#8-custom-fonts-do-not-ship-with-the-flow)'s upload, then point the reference at that font by id or family name; or remove `family` from that preset or text (a span takes `family: null`), which publishes in the system font. A whole flow copied with `flows duplicate --to-app` gets its fonts added to the target app, or the system font and a checklist item ([history.md → Copy a flow to another app](history.md#copy-a-flow-to-another-app)). |
| 10 | Every `(name, weight)` icon pair used by an `icon` element appears in `_meta.icons` | adding an icon | `_meta.icons[].raw` carries the literal SVG markup the renderer draws, so an unlisted pair has nothing to draw. The markup is **no longer unobtainable**: [`icons.py`](icons.py) resolves any `phosphor` name+weight and the five Builder spinners, byte-identically to a real export — and `flowkit.config()` derives the whole list from the tree, which makes this invariant unrepresentable to violate from the module. A `custom` icon nobody has markup for is still yours to supply. Note the harder sibling: for a `phosphor` icon, being declared is not enough, because the renderer resolves the NAME from its own bundle — trap 23. |
| 11 | Every **text and placeholder** entry has a value for the default locale, and a translated value for each locale the flow is translated into. An **image or video** entry holds the default locale plus only the locales that get a different file | adding a locale | A missing text value falls back to the default locale's text, so the field shows in the wrong language; `verify-config.py` warns per locale. A missing default value leaves every locale with nothing to fall back to. A missing image value shows the default's file, which is what you want; a copy of it duplicates the preview once per locale. |
| 12 | Every variable **consumer** still has a **producer**, and *which* producer depends on the form: `<inputCustomId>.value` needs the `text-input` carrying that `customId`; `<groupId>.selectedOptionId` needs a group with that id; `<productUUID>.prod_*` needs that product declared; `<groupId>.selectedProduct.<field>` needs a `product`-typed **group** — resolve it against `selectableGroups`, never against the product list, or you repeat invariant 5's false positive | **screen deletion**, moving an element between screens | Breaks the **opposite way** from invariant 3: the reference survives and its producer dies, so nothing on the screen you edited looks wrong. In `quiz`, the `text-input` with `customId: "name"` lives on the Quiz screen while `name.value` is read on three *other* screens (both genre branches and the paywall) — deleting Quiz strands all three, and none of them is the screen that was touched. |
| 13 | Every localizable field holds a `{_lid}` ref (or a `switch` whose branches are refs), and every ref names an entry of the field's `kind` in `localization.content` | grafting a fragment without cataloguing it; copying a ref from another flow; deleting an entry | A ref naming no entry, or an entry of a kind the field cannot take, is refused at publish. An inline value publishes, but the Flow Builder's languages view does not list it, so it cannot be translated there. `verify-config.py` errors on both. See [Localization: the catalog](#localization-the-catalog). |

Invariants 3 and 4, and the ref half of 13, are the ones whose violation blocks publishing. The other publish
blockers in [Common issues](https://adapty.io/docs/flow-common-issues.md) are not
referential and so are not invariants: any incomplete interaction (a `purchase` with no
product, a `conditional` with no operator or value), a screen with no elements, and invalid
remote-config JSON — which blocks even saving the draft.

A `const` compared against `products.selectedProduct` is **not** covered by invariant 4 and
is not referentially checked. `quiz` carries one such predicate whose product UUID is
declared on no screen; its branches both resolve to `{"type": "nothing"}`, so it is inert.
Report it and move on. Repairing it changes routing that nothing asked you to change.

### Three warnings, not errors

All three appear in the real corpus. Do not "fix" any of them — report and move on.

- **A component defined in `components` and never referenced as `global`.** `timer` carries
  `pb_GgGITFkb`, referenced by no screen.
- **A declared-but-unreferenced entry in `variables[]`.** `quiz` declares
  `app.permission.location.allowed` and reads it nowhere.
- **A declared-but-unreferenced `theme` entry.** `timer` leaves 4 typography presets
  (`button-label`, `caption`, `h2`, `small-label`) and 8 colors unreferenced; `quiz` leaves 4
  colors unreferenced. A *custom* preset reaches the same state when an edit removes its last
  use — one live flow outside this corpus carries an unreferenced `typ_MgNum`. Invariant 8 runs
  one way only: every reference must resolve into the theme, never the reverse. A spare theme
  entry is not dead code you may prune.

## Shape traps

A shape trap is a place where an edit produces a file that parses, validates against the
invariants above, and is still wrong. This table is the index into them.

The numbers are this file's addressing scheme: other files, and two checker messages in
`verify-config.py` and `render-check.py`, cite them as **trap N**. They are therefore stable — a
trap is never renumbered, a new one takes the next free number (**32**), and a new trap with no
row here is unreachable, because the number is the only address anyone cites.

| trap | the thing that parses and is still wrong |
| :--- | :--- |
| 1 | A localizable field is a ref, and its entry's `kind` decides the value shape |
| 1b | `rich-text` and `rich-string` are different shapes — a placeholder takes a plain string |
| 2 | Rich text is two levels of node, and two of the three inline types carry no text |
| 3 | `theme` is per-file, and a `font` override may carry no preset at all |
| 4 | Built-in variables are referenced but never declared |
| 5 | An asset you have no file for is an entry with EMPTY `values`, never a made-up URL |
| 6 | Optional keys are inconsistently present and must not be normalized |
| 7 | Both screen id forms are legal |
| 7b | The id analytics sees is `customId`, and leaving it blank is silent |
| 8 | Custom fonts do not ship with the flow |
| 9 | Offsets must resolve against an axis something defines |
| 10 | A config the API accepts can still be one the builder cannot open |
| 10b | `layout.distribution` has four modes, and knowing only one deforms every screen |
| 11 | `opacity` on a colour is a 0-100 percentage, not a 0-1 fraction |
| 12 | A gradient that ends on the page colour shortens the element |
| 13 | `height: {type: "fill"}` collapses inside a hug-height parent |
| 14 | `visibility: hidden` collapses the space, it does not reserve it |
| 14b | A condition is an expression tree, and `assign` is the one type it may not use |
| 14c | Every action payload has a required field, and one code covers all of them |
| 15 | Stale and degenerate sizing values persist, and the transformer believes them |
| 16 | A purchase or restore leads on only through `onResult` — a `navigate` beside it leaves at the tap |
| 17 | A state override replaces each prop it names whole — nothing is inherited from the base |
| 17b | A custom state has a name, a condition, and a short list of element types that show it |
| 18 | `props.verticalAlign` on text works only in a fixed or fill height |
| 19 | A theme colour must be exactly `#RRGGBB` — and only a theme colour |
| 20 | A screen background is bound to a token in every real export — never a literal hex |
| 21 | `theme.colors` and `theme.typography` share ONE id namespace |
| 22 | Which group types a conditional can read — and the one action that does not work |
| 23 | A `phosphor` icon resolves from the renderer's own bundle, and `raw` does not override it |
| 24 | A `{_lid}` names an entry of THIS flow's catalog — never copy a ref between flows |
| 25 | A value only the app knows is an app-set variable |
| 26 | A theme colour can be a layer stack — and only a fill reads all of it |
| 27 | A value the flow works out is a `formula` — calculated, never set |
| 28 | A permission request leads on through `onResult` — and only the app can answer it |
| 29 | `layout.adaptive` turns a gap stack from its base props only, and as designed only on a new enough SDK |
| 30 | A background that changes with a condition is `fillRules` on the screen, and a tab compares its option ID, not its label |
| 31 | A state's text `color` does not reach a word with its own colour — the state's `inlineColors` does |

### 1. A localizable field is a ref, and its entry's `kind` decides the value shape

`text.props.content`, an input's `placeholder`, `image.props.image` and `imageDark`,
`video.props.video` and `videoDark`, and an
alert's `title` / `message` each hold a `{_lid}` ref, whatever they say. A label that reads
"Next" is stored like a translated paragraph:

```json
"content": {"_lid": "lc_4"}
```
```json
"lc_4": {"kind": "rich-text", "values": {"en": "Next"}}
```

The shape of a value is set by the entry's `kind`, not by the field:

| `kind` | Used by | `values.<localeId>` holds |
| :--- | :--- | :--- |
| `rich-text` | `text` `content`, and each branch of conditional text | an array of block nodes, or a plain string |
| `rich-string` | input and picker `placeholder`, alert `title` / `message`, Open URL `url` | a plain string, or an inline-node array (for a `url`: text, variable and token nodes only) |
| `image` | `image` `image` | `{"id": "…", "url": "<asset-url>", "previewValue"?: "…"}` |
| `video` | `video` `video` | the video object |

`image` also appears as a **non-localizable** key: a `fill` of `"type": "image"` carries a bare
`"image": {"id": …, "url": …}` inline, with no ref. Same key name, different position, different
shape.

**The image family is the exception to "every locale gets a value".** A locale with no value in
an image or video entry shows the **default locale's** file. So adding a locale adds **no** image
values. Write one only for a locale that gets a **different file**, such as a lockup with
translated words baked in. A copy of the default's `{id, url, previewValue}` changes nothing on
screen, and each copy puts the whole base64 preview into the published config again. With many
locales and several images that adds up to megabytes, and a large enough config times out at
publish. `verify-config.py` warns on every copy.

### 1b. `rich-text` and `rich-string` are different shapes — a placeholder takes a plain string

Two entries, two kinds, two value shapes:

```json
"lc_2": {"kind": "rich-text",   "values": {"en": [{"type": "paragraph", "content": [ … ]}]}}
"lc_3": {"kind": "rich-string", "values": {"en": "Age"}}
```

A `text` element's content holds **paragraph blocks**. An input's `placeholder` — `text-input`,
`number-input` and the rest of that family — holds a **bare string per locale**. The schema
says so — a placeholder takes a string or inline nodes, never paragraph blocks — and handing
paragraph blocks to a placeholder **kills the entire screen**, which renders as `Preview failed
to render.` and takes every other element on it down.

Measured by bisection, holding everything else constant:

| placeholder entry `values.en` | result |
| :--- | :--- |
| `[{"type":"paragraph", …}]` | **whole screen fails to render** |
| `"Age"` | renders |

`verify-config.py` passes it; the schema step catches it, at
`props/placeholder/values/<locale>`, and the render does — trap 10's lesson with a louder failure: **one wrong value shape on
one prop is a screen-level outage**, not a local defect. So a helper that builds rich text is the
wrong tool for a placeholder, and reusing one across both families breaks two
screens at once.

### 2. Rich text is two levels of node, and two of the three inline types carry no text

A `text` element's value is an array of **block** nodes. Only `paragraph` was
observed (38 in `quiz`, 18 in `timer`, 22 in `comparison`). Each block's `content` is an
array of **inline** nodes, of which exactly three types exist:

```json
{"type": "text",     "text": "…", "attrs": {"bold": false, "italic": false, "underline": false, "strikethrough": false}}
{"type": "variable", "attrs": {"variableId": "<productUUID>.prod_price_per_year"}}
{"type": "token",    "attrs": {"token": "timer_minutes"}}
```

**A `variable` node carries its own marks, beside `variableId`:** `"strikethrough": true` (or
`bold`, `italic`, `underline`) in its `attrs` strikes just the price. Publishing keeps the marks and
both SDKs draw them; a mark on the `text` node next to it does not reach the variable. The Flow
Builder has no control for this and no real export carries one, so check a struck price on a
device before shipping it. The route already verified on a device is a *separate* `text` element
holding the other product's price variable, with strikethrough and colour applied at the
**element** level — its known costs: the hidden donor product adds invisible scroll, and deleting
it takes the visible price down with it.

**A run can carry its own font size, per locale.** `"size": 14` in the `attrs` of a `text`,
`variable` or `token` node draws that run at 14 pt; absent, the run takes the element's
`font.size` (or its preset's). The nodes live in the locale's value in the catalog
(`localization.content[<id>].values[<localeId>]`), so the size is per language: `font.size` on
the element changes every locale, `attrs.size` on one locale's runs changes only that locale.
It is a number above 0; publishing refuses anything else, and `verify-config.py` names it.
Both SDKs draw it on every version that shows flows; no `sdk.version` condition is needed. `flowkit.Span(..., size=)` and
`Var(..., size=)` write it; `flowkit.run_size(value, pt)` puts one size on every run of a
locale's value you already have. Its use: [Text that must fit](#text-that-must-fit-autoshrink).

`variable` carries prices and user input; `token` carries countdown digits. Neither has a
`text` key. [Style variables](https://adapty.io/docs/onboarding-variables.md) describes the
builder's editor, which offers no formatting on a variable; a mark written in the config is kept.

A paragraph rebuilt from its rendered plain text still renders and still looks right in the
export — but a flattened `variable` node is a hardcoded price that has stopped tracking the
product, the locale, and the store's currency, and a flattened `token` is a frozen number
where a live countdown was.

### 3. `theme` is per-file, and `font` overrides may carry no preset at all

`theme.typography[].id` and `theme.colors[].id` are the only valid values for `font.preset`
and `colorId` in that file. Built-in names (`h1`, `h2`, `h3`, `button-label`, `body`,
`caption`, `small-label`; `white`, `gray-100`…`gray-900`, `accent`) coexist with custom ids
prefixed `typ_` and `clr_`, and **the built-ins can be deleted**: `comparison` has no `h3`
and adds `typ_RPXzQ8BE` in its place, and replaces every stock color with `clr_` ids plus
`accent`. Validate against the file. A hardcoded list of built-in names is already wrong for
one of the three exports in this corpus.

**Four** key-sets occur for a color, in the same positions:

```json
{"type": "color-style", "colorId": "gray-800"}
{"type": "color-style", "colorId": "white", "hex": "", "opacity": 100}
{"type": "hex", "hex": "#FFFFFF"}
{"type": "hex", "hex": "#FFFFFF", "opacity": 100}
```

The second is the trap: a `color-style` carrying an **empty** `hex` alongside its `colorId`.
It occurs 25 times in `quiz`, every one of them on a `text` element's `props.color`. `type`
is what selects which field is authoritative, so `"hex": ""` is not dead weight to tidy away
— deleting it, or filling it in from the resolved `colorId`, is the same class of unrequested
edit as trap 6. Leave all four shapes exactly as found.

And an element-level `font` is either a preset reference or a full override with **no
`preset` key**:

```json
"font": {"preset": "h1"}
"font": {"family": {"id": "<font-uuid>", "type": "user"}, "size": 32, "weight": "semibold"}
```

Do not add a `preset` to the second form to make it look like the first. A preset that resolves
draws whole: its `size`, `weight`, `family`, `lineHeight` and `letterSpacing` win, and the same
keys beside it are ignored, on the device and in the builder; only the element's own `align`
counts. `verify-config.py` warns on the mix. A different size or weight is a different preset,
or a manual font with no preset.

### 4. Built-in variables are referenced but never declared

`variables[]` holds only the variables the author created: flow-owned ones, and values the app
supplies (`appSet: true`, [trap 25](#25-a-value-only-the-app-knows-is-an-app-set-variable)).
These four families are used by `variableId` and appear in no declaration anywhere in the file:

| Reference | Produced by |
| :--- | :--- |
| `<groupId>.selectedOptionId` | a `selectableGroups` entry plus its member `customId`s |
| `<groupId>.selectedProduct` | the `product`-typed selectable group of that id |
| `<groupId>.selectedProduct.<field>` | the same group, extended by a product field — resolve the head against `selectableGroups`, **not** against the product list |
| `<productUUID>.<field>`, `<field>` from the product set below | a product declared in `_meta.screens` |
| `<inputCustomId>.value` | a `text-input`'s `customId` |

Adding any of them to `variables[]` is wrong.

**The product field set, from [Element variables](https://adapty.io/docs/onboarding-variables.md).**
Worth having in full, because it is the answer to "what do I bind instead of typing the number":

| field | is |
|---|---|
| `prod_title` | the localized product title |
| `prod_price` | the price for one billing period |
| `prod_price_per_{day,week,month,year}` | that price converted; empty for non-subscriptions |
| `prod_billing_price`, `prod_billing_period` | one payment's price and period; differ from `prod_price` and the subscription period only under the [monthly plan](products.md#a-yearly-product-can-be-sold-under-its-monthly-plan) |
| `offer_price` | the intro/promo offer price |
| `offer_billing_period` | the offer's billing period |
| `offer_full_duration` | the offer's full length — **this is the trial-length one** |
| `offer_price_per_{day,week,month,year}` | the offer price converted; a pay-up-front offer is spread over its full length, a free trial is zero |
| `is_free_trial`, `is_pay_up_front`, `is_pay_as_you_go` | booleans, for conditional visibility |
| `is_monthly_plan` | boolean: this user buys the binding under the monthly plan |
| `intro_price`, `intro_billing_period`, `intro_full_duration` | the offer's first **paid** phase, where `offer_*` reads its first phase: for a Google Play offer "7 days free, then $2.99/month for 3 months", `offer_price` is the trial and `intro_price` is $2.99. Empty when the offer has no paid phase |
| `has_intro_price` | boolean: the offer has a paid phase. False on Android SDKs older than 4.4.2, which send only the first phase: gate an intro-price line on it |

Three things to carry with them. **Every `offer_*` field is empty when the user is not eligible for
an offer**, so a line built around one silently loses its number for everyone else — gate it on
`is_free_trial` rather than assuming it renders: `fk.when(fk.eq(fk.ref('<groupId>.selectedProduct.is_free_trial'), fk.lit(True)))`, or `<productUUID>.is_free_trial` for one plan; it reads `false` until the device has the store's products. And `offer_billing_period` equals
`offer_full_duration` for trial and pay-upfront offers but *not* for pay-as-you-go (1 week versus
3 weeks in the docs' own example), so they are not interchangeable. And the period's words come
from the device, not the render: iOS prints whole weeks of days as weeks and 12 months as a year
(a 7-day trial reads "1 week"), while Android prints the period as Google Play stores it (P7D
reads "7 days"). The words are in the app's language, never the flow's: iOS uses only languages
the app itself is localized into, else English, and Android drops languages its build filters out.
Where that does not hold, write the length as translated copy in a switch on
`<groupId>.selectedProduct` ([Conditional text](#conditional-text-one-switch-on-the-property-one-catalog-entry-per-branch)).
Write copy that reads right with either, never a number beside the field.

A boolean is for visibility, never for text: the transform service refuses one inside rich text
(`boolean_product_var_in_text`).

**The set is closed.** A field outside those nineteen is refused as `unknown_product_field` — and the
service treats that as the author's own typo rather than a registry problem, so it is on you to get
right. `verify-config.py` errors on one, and on a bad product id in *any* of the three families
(`prod_*`, `offer_*`, `is_*`).

**No field is a savings percent.** Flow Builder has no discount variable yet, so a "Save 40%"
badge is static text per product, its number from the user: it is a pricing claim, and it does
not follow a price change.

The group id is not fixed at `products` — it is whatever that screen's `selectableGroups`
declares. The corpus uses `products`; a live builder screen used `products2`. Read it from the
file.

**A `variables[]` entry is referenced by its `id`, never its `name`** — in a rich-text
`variable` node (`attrs.variableId: "var_user_name"`) and in a condition operand
(`{"type": "var", "variableId": "var_is_vip"}`) alike. The `name` is what the builder shows and,
for an app-set variable, what the app's code passes; the document never points at it.

The JSON's names are not the dashboard's names. [Element
variables](https://adapty.io/docs/onboarding-variables.md) documents the UI as offering
`selected_id` and `selected_title`; the JSON writes `selectedOptionId`. Take the string from
the file, never from a docs table.

### 5. An asset you have no FILE for is an entry with EMPTY values, never a made-up URL

**If you were given a file, upload it** — `flows media upload` returns a live CDN URL to bind, and
the shapes it binds into (a catalog entry for an element, flat inside a `fill`), the
`id`-is-a-string rule and the third field to carry across, `previewValue`, all live in
[media.md](media.md); a clip goes up with `flows media upload-video`
([media.md → Uploading a video](media.md#uploading-a-video)). This trap governs what is left
after that: an image or a clip nobody has a file for, an SVG (upload returns `http_500`), or a
clip on a CLI with no `upload-video`.

You still cannot *create* media. An `image` whose asset does not exist keeps its ref, and its
entry holds **nothing**:

```json
"image": {"_lid": "lc_9"}
```
```json
"lc_9": {"kind": "image", "values": {}}
```

Not a placeholder URL, not `example.com`, not a plausible-looking
`public-media.adapty.io` path — and that last one matters more now that real uploads live on
exactly that host: a `public-media.adapty.io` URL is legitimate **only** if `flows media upload`
printed it in this session. Copying one from another flow, from a fixture, or from the shape of
one you saw is an invented URL wearing the right costume. An invented URL is worse than empty values three ways: it looks
resolved so nobody uploads anything, it silently fails at runtime rather than showing as
unset in the builder, and a fabricated `id` collides with the real asset namespace.

The same holds for the asset `id` — omit the whole entry rather than inventing a number.
Report every element whose entry has empty `values` in your handover, so the user knows
exactly what to upload.

**A video with no clip is the same story one element type over — a real `video` element with its
source unset, NEVER a stack that looks like one.** With no file, or no `upload-video` in the CLI
([media.md](media.md#uploading-a-video)), you cannot bind a source — but the element itself is
yours to place. A `video` with no `customMediaID`/`video` renders a styled **"Upload Video"** placeholder in the
builder and in `config preview`, and it **publishes clean** (`validate` →
`valid: true`) — exactly the empty-`image` case, one type over. Author it fully styled — `loop:
true`, `objectFit`, `borderRadius`, a fixed height — so the box the user drops a clip into is
already the right shape, and report it as an upload ask like any empty image. Reach for
[`flowkit.video()`](flowkit.py) or the catalog's `video-hero` / `video-card` rather than
assembling one: none takes a URL by hand, since a URL that no upload returned could only be
invented (`flowkit.video(source=...)` takes the upload's record).

Two things to hold on to ([media.md → The video placeholder](media.md#the-video-placeholder)).
The handoff of a placeholder has to be *spoken*: open the flow in the builder and upload the clip
there. And a **fixed height is required**,
because an unset clip at `height: hug` draws an arbitrary 256pt box (the renderer's default, no
function of the eventual file), so the previewed layout is not the shipped one and everything
below the video moves when the clip lands. Do **not** stand a
`stack` with a Play icon in for it: that is a lookalike of a *different element type* (the same
mistake as the [fake footer](patterns.md#a-bar-that-stays-at-the-bottom-use-footer) and the fake
spinner), it forces the user to delete-and-recreate instead of just binding a file, and no gate
flags it. The rule generalises past these two: **when you cannot fully provide an element — no
asset, no CLI path, or it is preview-blind — place the REAL element in its unset/placeholder state
and hand the gap to the user; never substitute an element type that merely looks right** (the
phase-4 rule in [preview.md](preview.md#never-fake-an-element-to-make-the-screenshot-look-complete)).

**A styled placeholder beats a lookalike substitute — never stand an emoji in for a designed
glyph.** When the reference uses icons you cannot author faithfully, the ladder is: take a
monochrome glyph from the bundle (`icons.py`), or author a `custom` one, which draws on a device
but not in the preview (trap 23); if the glyph is **multicolour or
gradient**, which `fill="currentColor"` cannot express, **draw it, rasterize it on a transparent
background and upload it** ([media.md → When a graphic cannot be an element](media.md)) — and say
you drew it; failing both, ship an **empty styled `image` element**; never an emoji or a text
glyph. Nothing with **text** in it, nothing **selectable**, and nothing that must follow the
**theme** may become a bitmap — those three are the exclusions media.md owns. The reason is what each one tells the
person who opens the flow: a placeholder is visibly unfinished and asks to be filled, while an
emoji looks finished and quietly ships a different design — and nothing downstream flags it,
because a substitute is structurally valid. Emoji carry a second cost too: they are the one defect
class with no preview-side tell at all (see [preview.md](preview.md)).

**Style the placeholder element completely, so the upload lands styled.** The empty entry
is only the *content* half; `ImageProps` carries the presentation — `borderRadius`,
`objectFit` (`"fit"` | `"cover"`), `_aspect`, `border`, fixed `width`/`height` — and those are
yours to author now, on the `image` element itself, not on a wrapper. A circular avatar is a
92×92 image with `borderRadius` 46 and `objectFit: "cover"`; leave those off and the user who
uploads the photo gets an unstyled square they have to fix by hand, which quietly hands your
layout work back to them. A parent stack's radius is not a
substitute — style the element the asset will actually fill.

### 6. Optional keys are inconsistently present and must not be normalized

Real exports disagree with each other on every one of these, so a "missing" key is not
missing:

| Key | Observed |
| :--- | :--- |
| `border.style` | present on all 24 `border` objects in `quiz`, absent from all 24 in `comparison` (`timer` has none) |
| `color.opacity` | inconsistent within a single file: in `quiz`, 44 colors carry neither `hex` nor `opacity`, 40 carry `hex` without `opacity`, 22 carry both, and 25 carry `colorId` + empty `hex` + `opacity` |
| `color.hex` on a `color-style` | present-but-empty 25 times in `quiz`, absent everywhere else — see trap 3 |
| `children` on a childless hierarchy node | present-but-empty (`children: []`) on 7 nodes — 6 in `timer`'s screens, 1 in its component — and omitted on the other 130. Stripping the empty array is the same edit as stripping an empty `padding: {}` |
| `interactions` | omitted on most elements, `[]` on many, populated on a few — all three states in every export |
| `padding` / `margin` | sometimes `{}`; `timer` has 2 empty `padding` and 3 empty `margin` |
| `statusBarTheme` vs `statusBar` | two distinct screen keys. `statusBarTheme` is `"system"` or `"light"` and is on every screen; `statusBar` is a boolean and appears on 1 screen of `timer` and 1 of `comparison`. Neither reaches a device: publish drops both, so the app styles the status bar |
| `progressBar` | screen prop, present on 1 of 5 screens in `quiz`, all 3 in `timer`, absent from `comparison` |
| `caption` | on every screen (required and unique from `schemaVersion` 14); on only some elements (22 of 120 in `quiz`) |
| `propsByState` | absent from `timer` entirely |
| `theme.colors[].dark` | only where dark mode was configured — `quiz` only |

Adding a key to make two elements match, or dropping an empty `{}` because it looks
redundant, is an unrequested edit to a document you will hand back to a human.

### 7. Both screen id forms are legal

A bare UUID and `scr_XXXXXXXX` both occur, sometimes in the same file: the first screen of
`quiz` is `a4895438-…` while its other four are `scr_…`; `comparison`'s single screen is a
bare UUID. Element ids are `el_`, components `pb_`, interactions `int_`, actions `act_`,
custom variables `var_`.

**Never rewrite an existing screen id.** `navigate` payloads point at them, and so does
`_meta.screens`. A new screen takes the `scr_` form.

### 7b. The id analytics sees is `customId`, and leaving it blank is silent

An `el_XXXX` map key never leaves the config. What the SDK delivers to the app in a
`flow_user_input` event is the **author-supplied** id, and the three sources disagree in a way
worth stating explicitly (read from the transformer's source, not inferred):

| Payload field | Comes from |
|---|---|
| `element_id`, an input | `props.customId` |
| `element_id`, a selectable group | `selectableGroups[].id` |
| `item_ids`, the chosen options | each option's `props.customId` |
| `instanceId` | the screen id (`flow_screen_showed` adds the screen's name as `screen_name`; this event does not) |

`customId` is **optional in the schema** — `required` is absent on all eleven input and
selectable props types — and the transformer's response to a missing one is to stop tracking
without saying so. For a group the gate is **group-wide, not per option**: unless the group is a toggle, it is
tracked only when every option has an id and all of them are unique, and the check trims
first, so `"  "` counts as blank.

So **one blank or one duplicate option id takes every answer in that group with it**, and no
gate reachable from here objects: `flows config validate` returns valid, the schema permits
it, and the preview draws a working quiz. It is real — `tests/fixtures/onboarding-quiz-paywall.json`
has `rock` and `hiphop` set and its third option blank, so that quiz reports nothing at all.

`verify-config.py` reports all three shapes and **errors on only one of them**, the duplicate:
two options claiming one id is wrong in every state the author could have meant. A blank stays
a warning — it is indistinguishable from a half-finished edit, and a genuine export has that
exact shape, so erroring would fire on real published builder output. A group where *no* option
sets one is the weakest case and warns most softly, because a branching-only group never needed
analytics: `<groupId>.selectedOptionId` keys on the option id, not the customId.

Product groups and tab bars are exempt — product selections and tab switches raise no event —
and so is `password-input`, which the transformer's input-type map omits by name.

**A tap that selects an option and also moves on records the answer first:** the selection is set
and the event sent before the navigate runs, so the next screen sees the answer. Auto-advance on a
quiz answer is safe.

### 8. Custom fonts do not ship with the flow

Per [Save & publish](https://adapty.io/docs/builder-save-publish.md), a custom font file must
be in the app bundle or users see the system fallback. `_meta.fonts[].url` records the
uploaded file; its presence in the export is not what makes the font available on device.

**A font is added through the `fonts` commands, never by writing `_meta.fonts`.** Hand-authoring
an entry fabricates an asset `id`/`url` pair, which is trap 5 with a typeface. Given the font
files, upload them ([media.md → Uploading a font](media.md#uploading-a-font)) and point
`theme.typography` presets or element `font.family` at the family id the upload returned; with no
file, the font is a named ask to the user.

Introducing a custom-font reference is therefore a **runtime** footgun, not a publish error:
the flow publishes, and the text renders in the wrong typeface on devices whose bundle lacks
the file. Report it; do not block on it.

**A family is a set of faces, and the device draws the nearest one.** Each uploaded weight and
style is a face in `_meta.fonts[].faces`, carrying the iOS and Android names the app bundle
registers it under. For a text's weight, the transformer picks the face with that exact weight and
style, else the nearest weight in the same style, else the nearest weight of any style (a tie goes
to the lighter face), and the device draws that face at its own weight. So a `semibold` preset
over a family with only Regular and Bold draws one of those two, never a faked semibold. When the
design needs a weight the family lacks, say which face will draw instead.

**A face a text draws with needs an iOS font name.** That face is the one the rule above picks
for each text, rich-text span, state override and typography preset, in every locale. Without a
name the transform service refuses the flow with `font_face_missing_ios_name`, and its message
names the font and the face; an unnamed face nothing draws with publishes.
`flows config validate` reports it; `verify-config.py` does not. Fix it on the face, then
validate again: `fonts faces update <FACE_ID> --ios-name` with the PostScript name the file
carries (on the user's yes when other flows use that family), or the user sets it in the builder's
font settings. Never type a name into `_meta.fonts` — it would not match their bundle.

**Publishing reads the app's fonts, not the copy in `_meta.fonts`.** The custom font lives once
per app. Each flow carries a snapshot of it, refreshed when someone saves that flow in the
builder and by `flows publish`, which saves the current fonts into the snapshot before it
publishes; a name corrected through `config update` changes nothing at publish. The fix goes to
the font: `fonts faces update`, or the font's settings in the builder
([Manage a custom font](https://adapty.io/docs/using-custom-fonts-in-flow-builder.md)).
`flows config validate` sees it at once, and a flow gets it at its next publish. A flow left as
it was keeps the names it was last published with: a font command that changes a family lists
those flows (`flows_to_publish`), so name them in the handoff. The names have one shape each
([Add the font files to your app's bundle](https://adapty.io/docs/using-custom-fonts-in-flow-builder.md)):

| Field | Must be |
|---|---|
| `iosName` | the PostScript name stored in the font file, unique across the app's custom fonts. A variable font file often declares none for an instance; iOS then registers it as `<the file's own PostScript name>_<the instance's style name, spaces as dashes>`, such as `RobotoFlex-Regular_Bold-Italic`, which the builder offers as a hint |
| `androidName` | the file name in `res/font/` without the extension: a lowercase letter first, then lowercase letters, digits and `_` only. Neither the builder nor the upload fills it in |

When a face a text draws with has no `androidName`, or a flow you touch carries a name of the
wrong shape, report it with that rule and the settings link above; once the user names the file
in their app, `fonts faces update <FACE_ID> --android-name` sets it. Neither `validate` nor
`verify-config.py` flags either; the flow publishes, and that device draws the system font instead.

A reference can enter by any of invariant 9's paths, and the preset is the quiet one:
an element's `props.font.family`, or a **typography preset** whose
`settings.family.id` points at an uploaded font. `quiz` declares no fonts at all
(`_meta.fonts: []`) and styles everything through presets that carry no `family`;
`comparison` reaches all three of its uploaded families *only* through presets. So changing
an element's `font.preset` can silently introduce a custom font, and a screen moved into
`quiz` loses its typeface by either path. See [Custom
fonts](https://adapty.io/docs/using-custom-fonts-in-flow-builder.md).

### 9. Offsets must resolve against an axis something defines — the parent for `absolute`, the screen for `fixed`

`position` is nearly always `{"type": "relative"}` — 234 of 246 elements. Every one of the
9 non-`relative` positions in the corpus is one of three patterns, and the pattern is what
carries the meaning:

| Pattern | Uses | Where |
| :--- | :-- | :--- |
| `absolute` with a **horizontal** offset only (`{right: 16}`) | 5 | Inside a **horizontal container whose vertical extent is already settled** — `alignV: "center"` in all 5, with `height: {"type": "fixed"}` in 4 (`quiz`) and `height: hug` plus symmetric vertical `padding` in 1 (`comparison`). Trailing icons and close controls in a sized bar. |
| `absolute` with a **vertical** offset only (`{top: 146}`) | 1 | A direct child of `root` (`timer`). Legal — `absolute` at `root` is not the problem. |
| `fixed` with `{left, right, bottom}` | 3 | Direct children of `root` (`timer`), each paired with `width: {"type": "auto"}`. The bottom-pinned CTA pattern. |

The generalization, for `absolute`: **supply an offset for the axis the parent does not
determine.** An
`absolute` element whose only offset is horizontal, in a parent that settles nothing
vertically, has no vertical anchor and falls back into flow order — it detaches from where you
meant to put it and lands wherever the flow carries it. That combination — horizontal offset
only, at `root`, no vertical offset — occurs nowhere in the corpus.

`absolute` and `fixed` are **not** interchangeable. `fixed` pins to the screen, and is what a
bottom-docked CTA uses; the three `fixed` uses all sit at `root` with all three of
`left`/`right`/`bottom`. Do not substitute one for the other to make an offset resolve.

**A fourth form exists, outside this corpus: both vertical offsets plus `height: {"type":
"auto"}`, which stretches the element between its anchors.** Provenance is one real builder export
(2 uses, both timeline rails) plus a render of it here, kept as `tests/fixtures/timeline-anchored.json`
— none of the four census exports carries the form, so it sits below the three patterns above but
above anything inferred. It is the only shape that follows a parent whose
height the *content* decides, and a **negative** `bottom` overshoots past the parent's edge, which
is how a rail reaches into the next row rather than stopping at its own.

All three parts are load-bearing, each isolated by removing it from one rendered row:

| Shape | Drawn |
| :--- | :--- |
| `{top: 10, bottom: -18}` + `height: auto`, declared before its siblings | stretches with the row, overshoots under the next element, sits behind the siblings |
| the same, minus `bottom` | **collapses to nothing** — 108px of white where the element was |
| the same, with `height: fill` | stretches but stops **2px short** of its anchor |
| the same, declared after its siblings | correct geometry, but paints **over** them instead of behind |
| after its siblings with `zIndex: -10`, inside an ancestor with a fill | paints behind that fill — **draws nothing** |

`height: auto` therefore means nothing on its own — it is half of a pair, and the other half is the
anchors. Among `absolute` siblings, paint order is the hierarchy order, so put the element first
rather than reaching for `zIndex`.

**The horizontal pair works the same way: `left` and `right` take `width: {"type": "auto"}`**,
the width the three `fixed` CTAs above carry. With `width: fill` the anchors are ignored — the
element takes its parent's full width starting at the `left` offset and runs past the right edge
(rendered, on a text and on a stack); a `fixed` width also starts at `left` and ignores `right`. `auto` keeps both insets, in the preview and on a device. `flowkit` defaults such an element
to `auto` and refuses `fill` and `fixed_w`; `verify-config.py` warns on either.

**An `absolute` element paints over every `relative` sibling, wherever either one is listed, and a
`zIndex` on a `relative` element does nothing**, on a device too: publishing puts every `absolute`
element in its parent's overlay layer, which both SDKs draw above the parent's in-flow content. So
never raise a `relative` element's `zIndex` to put text over a fade, a hero image or a scrim; `verify-config.py`
warns on one. Put the text inside the overlay (the fade as a container, content aligned to its
end), or make the fade a fill layer of the hero's container so there is no overlay element. A
small control pinned to a corner, such as a close X, is `absolute` and listed after the overlay.

Paint order orders the drawing, not the taps: on a device a screen-sized `absolute` image
listed first still took every option's taps, so a background goes in the screen's `fill`
([media.md](media.md#binding-the-url-two-different-shapes)), and `verify-config.py` warns. `zIndex` lives *inside* `position`, not at the top level of props, and a negative value
sends the element behind every ancestor that has a fill; `verify-config.py` warns on that. (An earlier note here said `zIndex` appeared in no real export; that export now exists.)
`flowkit.absolute()` emits the position object and raises on either broken pairing, and
`verify-config.py` warns on both, since neither the schema nor `validate` has any opinion on
layout and both misreadings render as "the line is too short".

Two further facts about the key itself: 4 `relative` positions in `timer` carry `left`/`top`
offsets, so an offset is not evidence of `absolute` (trap 6); and 3 elements — all inside
`components` — carry no `position` key at all, so its absence is not corruption either.

### 10. A config the API accepts can still be one the builder cannot open

The save endpoint validates the document, not the render. A config can pass
every invariant above, save cleanly, round-trip byte-intact — and leave the builder unable
to open the flow. The cause below is invisible to every referential check:

| Cause | Where it comes from | The rule |
| :--- | :--- | :--- |
| A tab group declared `{"type": "tabs"}` | `tabs` is a real string in the builder transformer's source — a *source-level* constant, not a group type | Group `type` is one of the four in the vocabulary table. A tab group is `single_choice`. |

Neither is caught by `flows config validate` — against production
that endpoint answers *publishable* for both. And neither is caught by `flows config preview`: injected
into a config known to render, both defects still render, losing only a selected-tab
highlight. **The two well-formedness rows in `SKILL.md`'s Verify list are what catch these**, and
`references/verify-config.py` in this repo checks both mechanically. Preview earns its place on the
class these two are not: layout and spacing defects that are structurally perfect.

Both mistakes come from trusting the wrong kind of evidence. Order sources by what they prove:
a **rendering flow** proves a shape works; a **real export** proves it is written that way; a
**minimized test fixture** proves only what that one test needed — stripping props down to match
one breaks the tabs render; and a **string constant in source** proves nothing
about the format at all. When two sources disagree, the one that rendered wins.

### 10b. `layout.distribution` has FOUR modes, and only knowing one of them deforms every screen

`Layout` is `{alignH, alignV, direction, distribution}`, all four **required**. The trap is not
the shape, it is the vocabulary:

| Key | Values |
| :--- | :--- |
| `distribution` | `{"type": "gap", "gap": N}` **or** `{"type": "space-between"}` / `"space-around"` / `"space-evenly"` — the spread forms carry **no** `gap` key |
| `alignH` / `alignV` | `start`, `center`, `end` |
| `direction` | `vertical`, `horizontal`, **`free`** |
| `clipContent` | boolean, optional. Unset, a device clips an element's in-flow content to the shape of its fill or border, while the preview draws what sticks out; `false` lets it draw outside. Its `absolute` children are not clipped unless it is `true`, which clips them in the preview too |
| `rtl` | ignored: the publish warns `unsupported_layout_setting` and drops it. Right-to-left is per language: the publish marks the `ar`, `arz`, `he`, `iw`, `fa`, `ur`, `ps`, `yi`, `ji`, `sd`, `ku`, `prs`, `dv`, `ckb` and `ug` locales right-to-left (`arz` is Egyptian Arabic, a language code of its own; `iw` and `ji` are the older codes of Hebrew and Yiddish), and the device mirrors the whole flow in that language. A text with no `align`, on the element and on its preset, starts where the language starts, wrapped lines included; `left` and `right` stay on that side in every language, so a text that should start with the language carries no `align` (`verify-config.py` warns on `left` in a flow with a right-to-left locale). The direction is set at publish: a published flow keeps it until it is published again |

**A spread distribution with a plain `fill` child** (no `min`/`max`, always visible) hands that
child all the free space, as the builder canvas does: publishing drops the spacers. A fill child
that is **capped or conditionally visible** keeps the spacers, and on iOS it then gets only an equal
share of the free space, so its text truncates; use `gap` there. `verify-config.py` warns. A flow
published before this change keeps the old spacers until it is published again.

**A `fill` with a `min` and no `max` does not fill on the device:** it publishes as a minimum
length, its content's size and never under `min`, the same as a `hug` with that `min`.
`verify-config.py` warns.

**`space-between` on a screen root spreads a SHORT screen's content away from its bottom bar** —
give the root two children and the free space lands between them. It does **not** pin anything: a
bar that has to stay at the bottom while content scrolls past it is the `footer` element, whose
pinning is its own behaviour (the same props as a `stack` land below the
fold — [patterns.md](patterns.md)). Knowing only the `gap` form is what makes an author reach for
the workarounds instead, and both have failure modes that ship: a **docked** (`fixed`)
bar needs the screen's `padding.bottom` to reserve its exact height, and getting that arithmetic
wrong puts a footnote underneath a CTA; leaving the bar **in flow** on a tall device leaves a dead
void below it, which is what a user sees as "the layout is broken everywhere". Replacing
dock-plus-padding with one `space-between` root removes both defects and deletes the padding
arithmetic entirely.

**A spread mode needs free space, and a vertical scrollable screen has it.** The transform service
gives such a screen's content a minimum height of one viewport on the device, so a root spread
works with `scrollable: true`, and the screen still scrolls when its content is taller than the
phone. Prefer that to `scrollable: false`, which **clips** taller content. With a `footer`, both
SDKs add a blank space as tall as the footer under that content, so on a phone the screen scrolls
by the footer's height even when everything fits, where the preview shows no scroll; that is how
the device works, not a defect in the config. An inner stack needs a `fill` or `fixed` height
before its own spread does anything.

**A spread leaves the surplus as empty space at its seam.** On a screen with a hero, give the
surplus to the hero instead: [patterns.md → A tall phone's extra height goes to the
hero](patterns.md#a-tall-phones-extra-height-goes-to-the-hero).

`flowkit.layout()`/`stack()`/`screen()` take `distribution='space-between'`: reach for the
spread modes there rather than defaulting to the `gap` form — the author reaches for what the
helper exposes.

### 11. `opacity` on a colour is a 0-100 percentage, not a 0-1 fraction

```json
"color": {"hex": "#E8553C", "type": "hex", "opacity": 20}   // a 20% tint
"color": {"hex": "#FFFFFFD9", "type": "hex"}                // omitted = fully opaque
```

Write `"opacity": 1` intending "fully opaque" and you get **1%** — a colour so faint it reads as
absent. Measured on an identical magenta fill: `opacity: 100` and an omitted key both paint 27,956
coloured pixels; `opacity: 1` paints **zero** at full strength and a barely-detectable 1% tint.

An element's own `props.opacity` is on the same scale: `85`, never `0.85`. The device passes a
value below 1 on as a fraction, but the builder and the preview read it as a percentage, and
`verify-config.py` warns on it.

Evidence for the scale, from real exports rather than inference: `opacity: 20` on a tinted card
background, and `opacity: 0` on a border that is deliberately invisible. Both only make sense on
0-100.

Two things make this expensive to diagnose:

- **Every check passes.** The value is a legal number, the colour resolves, `config update` saves it,
  and referential integrity is untouched. Only the render shows it.
- **It looks like a different bug.** An element whose fill silently vanished reads as "my edit did
  nothing" — or, in `propsByState.selected`, as "selection isn't working". Do not read it as *"a raw
  hex in a fill is silently ignored"*: that diagnosis comes from changing the colour form and the
  opacity together, and since `color-style` has no opacity field it sidesteps the problem rather
  than fixing it.

**Also note the two colour forms are not interchangeable in what they accept.** A `color-style`
reference (`{"type": "color-style", "colorId": "clr_X"}`) carries no `opacity`; if you need
translucency you need the `hex` form, and then the percentage applies. An element's `hex` can also
arrive as an 8-digit value (`#FFFFFFD9`) carrying its own alpha, seen in a real export with no
`opacity` key beside it. The service reads it but the published schema does not allow it, so write
`#RRGGBB` plus `opacity` yourself (trap 19).

**But the TOKEN it points at can be translucent, and that is where a resolver goes wrong.** The
reference carries no `opacity`; the token's *definition* does — `vpn-timer-draft`'s `clr_2MZWrBUc`
is `{"hex": "#FFFFFF", "opacity": 20}`, a 20% white scrim over a background image. So the effective
alpha of any colour is the product of **three independent sources**, and all three occur in the
corpus:

| source | example | where it lives |
|---|---|---|
| an 8-digit hex's own alpha | `#FFFFFFD9` | the colour value |
| the referencing colour's `opacity` | `{"type": "hex", "hex": "#E8553C", "opacity": 20}` | the reference (`hex` form only) |
| **the token's `opacity`** | `clr_2MZWrBUc` = `#FFFFFF` @ 20 | `theme.colors[].light` / `.dark` |

Read only the token's `hex` and a scrim becomes an opaque card, and a legibility check invents a
white-on-white finding on a real export until the token's own alpha is multiplied in.

### 12. A gradient that ends on the page colour shortens the element

A fade-out gradient whose last stop *is* the background makes the element's tail invisible, so it
renders shorter than it is. Timeline connectors specified at the correct length end
**14px short** of the next chip, once per row, when the gradient closes on the page's own
`#F1F1F4`. The config is right and every structural check passes; only the render disagrees, and
only under measurement — by eye it reads as "the connectors are too short", which sends you off
resizing an element that was never the wrong size.

Ending a fade one step short of the background (`#EDE9F0` against a `#F1F1F4` page) restores it.
When something must *connect* two elements, verify by walking the painted runs down that column and
asserting **zero gaps** — never by looking.

### 13. `height: {type: "fill"}` collapses inside a hug-height parent

`fill` resolves against a parent with a definite height. Give it a `hug` parent and it collapses to
roughly zero rather than expanding to the sibling content's height. Measured on the same timeline:
switching a connector from `fixed` to `fill` — to make it stretch to whatever the row needed —
shrank it from 62 to a ~16px stub and crushed the row spacing. Inside a hug-height row, a stretch
has to be an explicit number.

**The better exit is to leave the flow entirely.** An `absolute` child of that row, anchored `top`
**and** `bottom` with `height: {"type": "auto"}`, stretches to the row's own height without any
number at all — trap 9's fourth form. That is what a timeline rail should be; never size one by
arithmetic ([patterns.md](patterns.md)). `fill` is still wrong there: with both anchors present it
stretches but stops 2px short.

### 14. `visibility: hidden` collapses the space, it does not reserve it

`props.visibility` is an object, not a boolean, and it has a third form:

```json
"visibility": {"type": "hidden"}       // or "visible", or
"visibility": {"type": "conditional", "condition": { … }}
```

Hiding an element removes it from layout entirely rather than leaving a hole where it was, and
its stack gap goes with it. Measured: two plan cards identical but for a tick badge shown only on the selected one came out
**25pt different in height**, because the hidden card's badge contributed nothing. If two
state-varying siblings have to stay the same size, put the toggled element inside a wrapper with
a **fixed** height and hide the element rather than the wrapper.

It round-trips through `config update` unchanged, including inside `propsByState`.

### 23. A `phosphor` icon resolves from the renderer's own bundle, and `raw` does not override it

`props.icon.type` decides where the glyph comes from, and the two types behave in opposite ways.
A **`custom`** icon draws the `raw` markup in its `_meta.icons` entry, so any name works as long
as the entry exists — **and it draws on a device, but no local surface shows it.** `config
preview` draws a `custom` icon on an `icon` element as empty space (with `currentColor`
markup, a hard-coded fill, or markup without `width`/`height`, while a phosphor glyph beside it draws),
and on a `spinner` it draws its own arc ([validate.md](validate.md#what-it-catches)); the same
kind of custom icon drew beside its phosphor neighbour on a device. So the blank in a render is
the preview's, not your markup's: keep the custom icon, never rasterize it to fill the gap, and
name it in the device check list.
A **`phosphor`** icon is resolved **by name from the renderer's own bundle**
— and a name the bundle lacks draws **nothing at all**, with correct `raw` sitting right there in
`_meta.icons`. Measured: hand-authored two-stroke markup under `name: "CloseX"`, correctly
declared, rendered as empty space twice — once with `stroke="currentColor"`, once with filled
paths, so it is the name and not the markup — while `name: "X"`, `weight: regular` drew
immediately.

Every gate is blind. `flows config validate` returns `valid: true`, the schema types `name` as a
bare `string` with no enum, and in a screenshot a missing glyph
reads as a spacing bug. That combination — silent, total, and invisible to the loop — is why
[`verify-config.py`](verify-config.py) makes it an **error** rather than a warning.

**Resolve the name instead of remembering it.** [`icons.py`](icons.py) ships the bundle
(`@phosphor-icons/core` 2.1.1 — 1,512 names × `regular`/`bold`/`fill`, 4,536 variants) plus the
five custom spinners the Builder publishes:

```bash
python3 references/icons.py --search arrow    # names containing "arrow"
python3 references/icons.py ArrowRight        # the _meta.icons entry, ready to paste
```

The markup it returns is the builder's own: with the two serialization quirks applied
(`width="20" height="20"`, `<path/>` expanded), it is **byte-identical to the export's `raw` for
all 12 distinct icons in the tracked and raw corpus**. The baked `20` is inert — real exports
carry it beside elements whose `props.icon.size` is 12, 13, 15, 22, 24 and 30 — so it is
serialization, not a size. `flowkit.icon()` refuses an unknown name outright and `config()`
declares whatever the tree uses, which makes both this trap and invariant 10 unrepresentable
from the module.

Three weights ship, not Phosphor's six: `thin`, `light` and `duotone` exist upstream and resolve
to nothing here.

## The transform service is the authoritative validator

Publishing runs the config through a **transform service**, and that is the only checker in this
system whose verdict is binding. It answers with a request id, a single fatal `error`, and an
`issues` array:

```json
{"error": "Unsupported flow input: flow._meta.screens[\"scr_duoPay\"].products is missing
           flowProductId for product \"68c96b3c-…\" (screens[\"scr_duoPay\"].elements.map
           [\"el_Pay022S\"].props.product)",
 "issues": [{"severity": "warning",
             "code": "unsupported_text_typography_setting",
             "path": "screens[\"scr_duoWelcome\"].elements.map[\"el_Duo003T\"].props.verticalAlign",
             "message": "Text verticalAlign is not supported by the SDK transformer and will be ignored"}]}
```

Three things to take from that, all observed on a real 422:

- **It fails with HTTP 422 and names the exact element.** The `error` string carries both the
  `_meta` path that is incomplete *and* the `props.product` path that demanded it. When a publish
  is rejected, read the paths — they identify the element, not just the screen.
- **`severity` separates fatal from advisory.** A `warning` publishes fine. Only the top-level
  `error` blocks. Do not report warnings to the user as though they stopped anything.
- **This is a different and stricter gate than anything local.** `config update` saved this exact
  config happily; the transform service refused it. So "it saved" never means "it will publish",
  which is the same lesson trap 10 teaches about rendering, one layer further out.


### 24. A `{_lid}` names an entry of THIS flow's catalog — never copy a ref between flows

Content ids are minted per flow (`lc_0`, `lc_1`, …), so every flow has an `lc_0`. A ref copied
from another flow, from a fixture or from a template lands on whatever this flow keeps under that
id — a different string, or nothing — and every gate but one passes it: the document is
well-formed, and the render draws the wrong text as confidently as the right one.
`verify-config.py` catches only the dangling half.

Move content between flows as **values**, never as refs: resolve the source through the catalog
(`localization.resolve()`, or `snippet.py extract`, which saves the inline form), put the inline
value into the destination, and run `localization.py catalog` over it. That mints ids past the
destination's own. The same holds inside one flow when you duplicate an element: the copy shares
the original's entry until you give it one of its own (`localization.copy_entry()`), and editing
either then edits both.


### 25. A value only the app knows is an app-set variable

**Before reaching for one, check the flow does not already know the value.** A name the user typed
on an earlier screen is `<inputCustomId>.value`, an answer is `<groupId>.selectedOptionId` (trap 4)
— both readable on any later screen with no app code — and a number or date worked out from the
flow's own values is a `formula` (trap 27). An app-set variable is for what only the app has.

Users rarely say "app value". They say *greet them by name*, *show their coin balance*, *skip the
notifications screen if permission is already granted*, *move on when the account is created*,
*the plan they are on*, *the city we detected* — anything the **app** knows and the flow cannot
work out by itself. That is one construct: a `variables[]` entry with `appSet: true` (the
builder's "Set by the app"), a String, Number or Boolean. Text shows a String or Number through
an ordinary rich-text `variable` node, and a Boolean through conditional text, never as a node;
visibility, conditions, conditional text, `setVariable`, URL and alert text read it like any
variable; an On app value route runs when the app sends it.
`flowkit.app_value()` builds it.

```json
"variables": [
  {"id": "var_user_name", "name": "user_name", "valueType": "string",
   "value": "there", "appSet": true},
  {"id": "var_registration_status", "name": "registration_status", "valueType": "string",
   "value": "pending", "appSet": true}
]
```

```json
{"type": "paragraph", "content": [
  {"type": "text", "text": "Hi, ", "attrs": {}},
  {"type": "variable", "attrs": {"variableId": "var_user_name"}},
  {"type": "text", "text": "!", "attrs": {}}
]}
```

| Field | What it is |
| :--- | :--- |
| `name` | **The contract with the app's code.** Use the exact, case-sensitive name and keep it unique across **all** variables. A Number or Boolean follows the Builder variable rule: a letter or underscore first, then letters, digits, `_` and dots, not a dot at the end. A String is also a custom tag, so it follows the tag rule: letters, digits, `_`, `-` and dots between parts (`user.coins`), and no name the SDK resolves itself in any case — `PRICE`, `TITLE`, `PERCENT`, `VALUE`, `TIMER_*` and the rest of the product tags. The builder refuses such a name ("This name is reserved by the SDK"), and the publish refuses it on a legacy `external` String (`custom_tag_invalid_name`). On an `appSet` String the publish takes a bad or repeated name without a word: the text loses its tag and its fallback, and of two variables with one name the first gets the value. `verify-config.py` reports both |
| `valueType` | `string`, `number` or `boolean` |
| `value` | **The Initial value, and the fallback.** What every user sees and every condition reads until the app gives a value — an older SDK, a value not sent yet. In text, every string carrying an app-set String ships with a copy that has it replaced by this value. It is also what the builder preview draws, unless `previewValues` holds the variable's id |
| `appSet` | `true`. Write this, never `external` |
| `external` | **Legacy.** `true` on a String is a custom tag that an older builder saved, and it is app-set exactly like `appSet: true`. Keep it as read; the builder writes `appSet` in its place when the author saves the variable's form. Never on a Number or Boolean (`custom_tag_non_string`) |
| `description` | Optional, builder-only note for the author |

**An app-set String is also a custom tag in text.** On any SDK the app's tag resolver can fill it
by its name, and the resolver's answer comes first. With no answer the text shows the value the
app sent, else the Initial value — except in a text whose only other variables are product
fields (a price, a period): it publishes as a product string, where the value the app sent never
shows. Give the app-set String a text of its own beside the price (`verify-config.py` warns).
A Number or Boolean gets values from messages only: the app's, or a custom element's. So a value shown in text, a number too (a
balance, a streak), is a String the app formats, also when it changes on the open screen: an app
build on SDK 4.4+ sends each new value and returns no value for that tag from its resolver, and an
older build fills it from the resolver as the flow opens. A Number or Boolean is for a value logic
reads; on an older SDK it keeps its Initial value.

**How the app sends it.** One app message, `{"type": "set_variables", "values": {"<name>": <value>}}`,
through the flow view's [send-app-message call](custom-tags-code.md#writing-the-code-that-passes-an-app-value).
The flow writes each value whose name is an app-set variable and whose type matches; any other
name or type changes nothing. A message that arrives during a transition waits for the next
screen. A value a custom element's native view sends goes through its `variable = field` row
instead, with the same write and On app value
([custom-elements.md](custom-elements.md#data-what-the-flow-passes-and-what-the-view-sends-back)). **App messages and custom action arguments need SDK 4.4+.** On an older SDK a Number or
Boolean keeps its Initial value and a custom action reaches the app with its id only; a String
shows a value only in text, alerts and URLs, from the tag resolver, and logic reads its
Initial value. **So a path that waits for the app's answer gets an SDK branch whenever you build
one:** the action that enters it (a button with the custom action, then the navigate to the waiting
screen) goes in a conditional action under `sdk_version_at_least('4.4')`, with a
`sdk_version_below('4.4')` case that skips the path without claiming its result: never to a screen
the answer leads to, but to the screen after them, or a close so the app does that step itself
([Older and newer SDKs](#older-and-newer-sdks-sdkversion)). Without it, an older build waits,
reaches the error screen, and Retry loops back to it. Say in the reply what older builds see.

**At open, the app can pass start values (SDK 4.8+), so a value is there from the first frame.**
The app puts them in the start payload of its flow configuration call (`startPayload`), as
`{"variables": {"<name>": <value>}}`, beside `screen_name` when it opens the flow on a named screen.
The flow takes a start value as it takes an app message: only for a variable marked "Set by the
app", only of the variable's type (String, Number, Boolean; a Number finite). Any other name or
type is dropped with no error, and that variable keeps its Initial value. Text, conditions,
visibility, formulas and the screen the flow opens on read the start value from the first frame,
so the user never sees the fallback first. The name is the same contract as for an app message.
An SDK older than 4.8, on every platform, keeps the Initial values until an app message arrives.
**A flow that already existed reads start
values only after you publish a new version of it:** say so whenever the user's flow was published
before. A publish needs a change since the last one: the dashboard keeps Publish to Live disabled
until the flow is edited, and `flows publish` refuses with `Flow version is already published.` An
edit the request already makes is enough; with none, a `flows config update` of the fetched config,
unchanged, makes the new version, and the publish ask names that save. Values that change while the
flow is open still go by app message.

**On app value moves the flow when the value arrives.** An interaction `{"trigger": "app-value",
"variableId": "<app-set id>", "actions": [...]}` on an element of a **screen**
(`flowkit.on_app_value()`, passed to `screen(..., on_app_value=[...])`); it branches on the value
with a `conditional` action (`fk.conditional_action()`), one case per answer. For a route that
should match only its stated cases, omit the conditional default when writing JSON.
`flowkit.on_app_value()` omits the generated no-op default. The first matching route in screen
order runs for each send on the visible screen, including an equal value. A value sent during a
transition is checked once on the next screen. The start values are one such message: they fire
a route only on the screen the flow opens on, once after it appears, also a value equal to the
Initial value; never on a later screen, nor after Back to it. To react later, the app sends the
value by app message while that screen is open. A `setVariable` in the flow does not fire it. The publish
refuses a route with no variable, on a variable that is not app-set, and inside a reusable
component. The builder preview sends no app message: test the route in the app.

**The flow hands values to the app with a custom action:** `payload.arguments`, rows of
`{"key": "email", "value": {"type": "var", "variableId": "email.value"}}` or
`{"type": "const", "value": <string, number or boolean>}` (`fk.custom_action(id, arguments=...)`).
The app gets the key exactly as written and a variable with no value as null. An empty key, a key
with leading or trailing spaces and a repeated key are refused (`invalid_action_payload`).

**A fallback that does not read as copy ships as broken copy.** An empty fallback renders
"Hi, !" for everyone the app does not cover. Write the fallback inside the sentence around it
("Hi, there!", "You have your coins to spend" is wrong — "You have coins to spend" is right,
so restructure the sentence rather than force a noun in). Show the line with the fallback in
the preview, because that is exactly what those users will see.

**Every locale carries its own `variable` node.** Translating the sentence keeps the node; a
locale that dropped it shows no value at all there.

**On a flow with more than one locale, the fallback is shown in every one of them, so it holds no
words** — an empty string or a number, never "Traveler" or "travel credits", which reach a Serbian
user as English in the middle of a Serbian sentence. An empty fallback then needs a sentence built
for it: put the tag where nothing is left dangling — the start of a line that still reads without
it, or after a colon — because mid-sentence it leaves a double space ("You have  credits"). A
string tag that has to start a sentence ("Maria, better places…") gets its own text element, or
the punctuation moves into the value the app passes. `verify-config.py` warns on both: a word
fallback on a multi-locale flow, and an empty fallback between two spaces.

**An empty value does not remove its text.** Both SDKs draw a tag with no value as empty text, so
a `text` holding only the tag keeps its place and its line's height on a device. Keep the tag
inside a line that has words of its own. A visibility condition on the value reads the sent value
and never the resolver's, so on an app build older than SDK 4.4, which fills a String only from its
resolver, the line stays hidden: keep a String shown in text, a balance too, visible, with a
fallback that reads as copy until the value arrives.

**A fallback in each locale's own words takes a tag per locale:** `user_name_en` in the English
text with "there", `user_name_sr` in the Serbian text with its own word. Each string shows its own
tag's fallback, and it publishes; the app must then pass the value under every one of those names,
so ask the user whether it will before you build it. `verify-config.py` warns with the list.

**Keep the copy in the flow and pass only the bare value** — the city, the number — so the words
stay translatable in the builder. Have the app pass a whole phrase only when the language changes
the value's own form (a case ending on the city, a plural on the noun), and say so: that copy then
lives in the app's code, in every locale, and the builder can no longer edit it.

**The app has to pass the value, and nothing in the config makes it.** Until the app's code
gives each value by name, every user sees the fallback. The app sends values through the flow
view's send-app-message call, at any time while the flow is open (SDK 4.4+), and from SDK 4.8 as
start values when it opens the flow (above). For an app-set
String it can also answer the tag resolver below, on any SDK: strings by tag name, and null, not
an empty string, for a tag it does not know, so a sent value can show. So a run that adds an app
value ends by offering to write that code, and on a yes writes it
([custom-tags-code.md](custom-tags-code.md)). This table is where the tag resolver parameter comes
from — read the page, then edit the call site; never hand the user a link in place of the change.

| Platform | Where the values go | Docs | Source |
| :--- | :--- | :--- | :--- |
| iOS | `tagResolver` on the flow configuration call | https://adapty.io/docs/get-pb-paywalls.md | https://github.com/adaptyteam/AdaptySDK-iOS |
| Android | `tagResolver` on the flow view | https://adapty.io/docs/android-present-paywalls.md | https://github.com/adaptyteam/AdaptySDK-Android |
| Flutter | `customTags` on create flow view | https://adapty.io/docs/flutter-get-pb-paywalls.md | https://github.com/adaptyteam/AdaptySDK-Flutter |
| React Native | `customTags` in the create flow view params | https://adapty.io/docs/react-native-get-pb-paywalls.md | https://github.com/adaptyteam/AdaptySDK-React-Native |
| Unity | `CustomTags` on the create flow view parameters | https://adapty.io/docs/unity-get-pb-paywalls.md | https://github.com/adaptyteam/AdaptySDK-Unity |
| Kotlin Multiplatform | `customTags` on create flow view | https://adapty.io/docs/kmp-present-paywalls.md | https://github.com/adaptyteam/AdaptySDK-KMP |
| Capacitor | `customTags` in the create flow view params | https://adapty.io/docs/capacitor-get-pb-paywalls.md | https://github.com/adaptyteam/AdaptySDK-Capacitor |

Read the docs page first. When it does not show the parameter, read the SDK source at the release
tag the app depends on — search it for the parameter name — rather than guessing a signature.

Read the list off the config rather than from memory:

```bash
jq -r '.variables[]? | select(.appSet == true or (.external == true and .valueType == "string")) | "\(.name)\t\(.valueType)\tfallback: \(.value)"' flow.json
```

`flowkit.app_value()` builds the entry and refuses every shape above that it can see;
`config()` raises if an On app value route would be refused, or if a screen moves on only
when the app answers. `verify-config.py` reports the same on a fetched config (the last one
as a warning), and refuses a bad argument.


### 26. A theme colour can be a layer stack — and only a fill reads all of it

In the Flow Builder this is a **color style** (the **Styles** panel, **Colors** tab) with
**Light** and **Dark** versions, each holding one or more layers: **Solid color**, **Gradient**,
**Image**, **Video**. In the config, a `theme.colors[]` entry's `light` and `dark` each take one
of two forms: the `{hex, opacity}` object, or an **array of fill layers**, bottom to top —
`color`, `gradient`, `image`, `video`. Every fill that references the style with
`{"type": "color-style", "colorId": …}` then follows the appearance, so one style can be a
gradient in light mode and a photo under a scrim in dark (a gradient's `angle`:
[A fill is a layer stack](#a-fill-is-a-layer-stack-bottom-to-top)):

```json
{"id": "hero_bg", "name": "Hero background",
 "light": [{"type": "gradient", "angle": 180, "stops": [
             {"color": {"type": "hex", "hex": "#FFFFFF"}, "position": 0},
             {"color": {"type": "hex", "hex": "#EEF0FF"}, "position": 1}]}],
 "dark":  [{"type": "image", "image": {"id": "4211", "url": "https://…/hero-dark.png",
                                       "previewValue": "UklGR…"}},
           {"type": "color", "color": {"type": "hex", "hex": "#000000", "opacity": 40}}]}
```

The two sides need not match in length or kind; either may be omitted, and the missing one shows
the other. **The layers are literal.** The transform service refuses the flow when a stack is
empty, when a style has neither side, when a layer references another style (a `color-style`
inside a stack or a gradient stop), when a gradient has no numeric `angle` or a stop no numeric
`position`, and when an image layer has neither a `url` nor a `{_lid}` catalog ref. Write every
hex inside a stack, gradient stops included, as `#RRGGBB` with alpha in `opacity`: that is the
only form the schema allows, an empty or unreadable solid is refused or silently dropped
depending on the service build, and an unreadable stop vanishes from the gradient. An image
layer wants its `previewValue` exactly as an image fill does ([media.md](media.md)); the Flow
Builder rewrites it into a catalog ref when the flow is opened.

**Video layers in a style** are the user's to add in the Flow Builder: a clip this skill uploads
goes into a `video` element, or into a screen's or stack's own `fill` as its background
(`flowkit.video_fill()`), never into a style. On a fetched config, keep the ones it carries and their two rules:
if one side has a video the other must have the same number of videos, and every video in the
style shares one `loop`. Breaking either is refused (`unsupported_appearance_fill_topology`).

**Where you bind a layered style decides what draws:**

| position | what it gets |
| :--- | :--- |
| `fill` (screen, stack, card, input, picker) | the whole stack, per appearance — what the form is for |
| `border.color` | the solid and gradient layers only; an **input's** border takes at most one, and a second is refused (`unsupported_input_border_layers`) |
| text `color` — a `text`, its rich-text spans, a `timer`, an `old-price`, an input's text | the **blend of the solid layers only** — gradient, image and video layers contribute nothing |
| any other colour (icon, shadow, carousel dots, spinner) | the Flow Builder requires **exactly one solid layer per appearance**; the service uses the first layer as a plain colour |

The text row is the trap. **Text bound to a style with no solid layer — a gradient-only or
image-only one — draws fully transparent**, and the service accepts it without a word: the
document is valid, `flows config validate` passes it, and the render shows a missing heading,
which reads as a layout bug. So keep text, icons and dots on single-colour styles, and make a
layered style for the surfaces behind them. A `text` in a gradient takes the gradient as its own
`color` ([Gradient text](#gradient-text-a-texts-color-can-be-a-linear-gradient)), not a style.

**One id rule comes with it.** The service mints asset ids from a layered style's id —
`<id>_fill_1`, `<id>_fill_2`, … for the layers above the first, `<id>_border_<n>` and
`<id>_text_color` when a border or text uses it, each with an `@dark` twin — and a theme colour
or typography preset already named that way is refused (`duplicate_appearance_asset_id`). Do
not name a colour `surface_fill_1` beside a layered `surface`.

The render page draws the **light** version only, whatever the browser's colour scheme;
`APPEARANCE=dark references/shoot.sh draft.json <screen>` renders a copy with each colour's
`dark` in place of its `light`, and each `imageDark` and `videoDark` file in place of its light one.

`flowkit.config(colors=...)` takes a stack as `light`/`dark` — `gradient(...)`,
`image_fill(...)`, `fill(hexval=..., opacity=...)`, concatenated — and raises on every refusal
above and on text bound to a no-solid style. [`verify-config.py`](verify-config.py) reports the
same on a fetched config, and resolves a layered style the way the service does in its legibility
check: as text, the blend of the solids; as a background, only when every layer is a solid.

### 27. A value the flow works out is a `formula` — calculated, never set

Users say *show their BMI*, *the total of their answers*, *the price per day*, *a goal date
8 weeks from today*, *when the trial ends*, *only show this if they are under 18*. When every
input is already in the flow, that is a `formula` variable: Flow Builder's **Formula** type,
recalculated whenever a source changes. Use an app-set variable (trap 25) for a value the app alone
knows.

```json
"variables": [
  {"id": "var_bmi", "name": "bmi", "valueType": "formula",
   "expression": "round({{weight.value}} / ({{height.value}} * {{height.value}}), 1)"},
  {"id": "var_goal", "name": "goal_date", "valueType": "formula",
   "expression": "addWeeks(today(), 8)", "dateFormat": "month-day"}
]
```

It is shown like any variable, with a rich-text `{"type": "variable", "attrs": {"variableId":
"var_bmi"}}` node, and read in a condition as `{"type": "var", "variableId": "var_bmi"}`.

| Part | What it is |
| :--- | :--- |
| `expression` | The stored form. `{{<variable id>}}` for a `number`, `date` or `formula` variable: Flow Builder stores the **id**, so the formula survives a rename (a name resolves too, but write the id). `{{<input customId>.value}}` for an answer: a `text-input`, `number-input` or wheel range picker reads as a number, a `date-picker` or `date-time-picker` as a date; any other input is refused. `{{<group id>.selectedProduct.prod_price}}`, `.offer_price` or a per-period price for the selected plan; `{{<group id>.selectedProduct}}` only as the second argument of `addOfferDuration`. `{{<product id>.prod_price}}` or a per-period price for any product of the app catalog, with no offer and no plan: the flow reads it through a Products row of that product with no offer and no plan on any screen, and `flowkit.config()` adds that row to each screen that reads the formula. A per-period price (`prod_price_per_day`, `_week`, `_month`, `_year`) is a number: the price over the units in the subscription period (7 days in a week, 30 in a month, 365 in a year; 52 weeks and 12 months in a year), no value with no subscription period. A selection (`.selectedOptionId`) cannot be read |
| numbers | A dot for decimals, `1.5`: a comma separates only a function's arguments, and `1,5` is refused |
| operators | `+ - * /`, a leading minus, brackets; `*` and `/` before `+` and `-`. **No power operator:** square by multiplying |
| functions | `round(n)`, `round(n, digits)` with `digits` a whole number 0–6, half away from zero; `floor(n)`; `mod(a, b)`, the remainder with the sign of `b`; `today()`; `addDays`, `addWeeks`, `addMonths`, `addYears` `(date, n)`, a missing day of the target month moving to its last day; `addOfferDuration(date, {{<group>.selectedProduct}})`, the length of the selected plan's offer; `daysBetween`, `weeksBetween`, `monthsBetween`, `yearsBetween` `(start, end)`, the whole units from start to end as a Number, negative when end is earlier. Names are case-sensitive |
| result | A Number, or a Date when the top level is a date function. A Date takes `dateFormat`: `short`, `medium` (the default), `long`, `month-day` ("November 17") or `month-day-short` ("Nov 17"); a text node can set its own `attrs.dateFormat` |
| no value | A `number` variable with no `value` reads as 0. Any other empty source, a division by zero, or an offer the product does not have or this user is not eligible for (a sandbox account that has used the trial) gives **no value**: the text is empty, `is empty` is true, and every comparison is false. Gate a line built on `addOfferDuration` with `notEmpty` on the formula or with `is_free_trial` |
| `value`, `external` | Neither. Nothing writes a formula: **Set Variable on one is refused** |

A `date` variable is the stored half: `{"valueType": "date", "value": "2026-12-01"}`, a calendar
day with no time and no zone, which Set Variable can write as a `"YYYY-MM-DD"` constant.

**On a device.** A Number whose top level is `round(x, N)` shows N decimals with the device
language's separator; any other Number shows a dot. A Date shows in the device language.
`today()` is the day the flow opened and stays that day. A `number-input` that a formula reads
accepts only digits and one separator.

**Conditions compare a formula numerically.** `==`, `!=`, `<` and `>` with a formula or a date on
either side compare numbers, or calendar days for a date. That is the way past
[Conditions cannot compare numbers](#conditions-cannot-compare-numbers--enumerate-equality-instead):
wrap the answer in a formula (`{{age.value}}`) and compare the formula with `18`. Read from the
transformer's source and accepted by the publish (live validate: `valid`, no issues); no device
measurement yet. `empty` and `notEmpty` take a Date variable or a Date formula: true while it has
no value.

**What the publish refuses**, each with its own code:

| Code | When |
| :--- | :--- |
| `formula_syntax_error` | It does not parse: a decimal comma, an unknown or wrongly-cased function, `^`, an unclosed bracket |
| `formula_argument_count` | A function with the wrong number of arguments |
| `formula_operand_type` | A Date in arithmetic, a number where a date goes, a `string` or `boolean` variable, a field of the selected plan other than `prod_price`, `offer_price` and the per-period prices, an offer, a plan or a field other than `prod_price` and the per-period prices of a catalog product ("not supported yet"), `round` decimals that are not 0–6, a reference to a formula that has an error |
| `formula_unknown_reference` | A deleted or unknown variable, answer or product group |
| `formula_ambiguous_reference` | A custom variable named like an answer or a product field |
| `formula_cycle` | Formulas that read each other in a loop (each one in the loop is reported) |
| `formula_undeclared_product` | A formula that a text, a condition, an action or another formula reads names a catalog product that has no Products row with no offer and no plan on any screen. A formula nothing reads is not refused |
| `set_variable_formula_target` | A Set Variable action writes a formula |
| `date_or_formula_in_action_text` | A date or a formula in an alert title or message, an Open URL address, or a Set Variable text value: an action builds a plain string, so it would show a raw number or nothing. Show it in a text element instead |

`flowkit.formula()`, `number_variable()`, `date_variable()` and `fx()` build these, and
`flowkit.config()` raises on every refusal above. [`formulas.py`](formulas.py) is the same check,
and `verify-config.py` runs it on a fetched config. Flow Builder shows the formula with variable
names in place of ids; that is display only.

### 14b. A condition is an expression tree, and `assign` is the one type it may not use

The `conditional` form above carries a JSON expression, and the transform service validates it
with **one** walker (`findInvalidExpressionPath`) shared by `props.visibility.condition` and
`states[].condition` — which is why the two codes it raises, `invalid_visibility_condition` and
`invalid_state_condition`, are one construct rather than two. Between them they are the **3rd
most common transformer refusal in production**.

The published schema's `ExpressionType` enum has **eighteen** members:

```
const  var  ==  !=  >  <  has  notHas  in  notIn  empty  notEmpty  size  &&  ||  concat  switch  assign
```

**Seventeen of them have a case in the condition walker. `assign` does not**, so it falls
through to `default` and the flow is refused. It is genuinely legal
inside a `setVariable` payload — it is illegal only *as a condition*, and the schema check refuses
it there too; `config preview` does not object. 0 of 8 real exports use it anywhere.

Shape rules, all enforced by that walker:

| type | what must be there |
|---|---|
| `var` | a non-empty string `variableId` |
| `==` `!=` `>` `<` `has` `notHas` `in` `notIn` | **both** `left` and `right`, each an expression or `null` |
| `empty` `notEmpty` `size` | `left`, an expression or `null` |
| `&&` `\|\|` | `predicates` **an array** if present |
| `concat` | `operands` **an array** if present |
| `switch` | `cases` an array of `[predicate, value]` **pairs**; `default` recursed if the key is present |
| `const` | anything |

**`null` marks an unfinished condition in a draft** (`{"type": "==", "left": null, "right": null}`).
Supply a value for a [reserved device locale condition](#device-region-and-language-systemregion-systemlanguage)
before validation or publication. For an unfinished comparison that passes validation, an empty
side compares as nothing and the result is independent of the user. In conditional text that case
always shows and takes priority over later cases. A custom or `disabled` state that publishes with
an empty side in any row, including a default row with `"variableId": ""`, stays inactive.
`verify-config.py` warns on these rows. Finish or delete the row, and ask the user when it came
with the flow.

The three "if present" rows are load-bearing in the other direction: an **absent** `predicates`,
`operands` or `cases` is accepted, so a checker stricter than this refuses documents the service
takes. Measured against the real service on a live v10 flow — `assign`, an unknown type, a
comparison missing `right`, a non-array `predicates` and a non-pair case were each refused with
`Visibility condition must be a valid JSON expression` and the path of the offending node.

**A variable named in a condition must resolve to something the document produces.** The publish
refuses an id that resolves to nothing with `unknown_variable_ref`, at the path of the node's
`variableId`, with the message `Variable "email.value" is not declared in the flow`. A
`setVariable` target and a `variable` node in **rich text** are refused the same way (the rich-text
path ends in `.attrs.variableId`, the message starts `Text variable`). `verify-config.py` errors on
the condition case; on rich text it warns at most, and the publish still refuses it.

`flowkit` builds these with `ref`/`lit`/`eq`/`neq`/`all_`/`any_`/`not_empty`/`when`, raises on
every row above, and `config()` resolves each condition variable against the document, so the
whole family is unrepresentable rather than merely detectable. A bare Python value in a
comparison is auto-wrapped as a `const`, because the un-wrapped string is exactly what the
walker rejects.

### 14c. Every action payload has a required field, and one code covers all of them

`invalid_action_payload` is the **5th most common refusal** and a single code standing in for sixteen distinct required-field checks. The
payload *shapes* are tabulated in the request map below; these are the fields whose **absence**
is a hard 422, read off the service's own error strings rather than from the schema, which is
looser than the service on every row:

| action | required | service message |
|---|---|---|
| `navigate` | `.payload.screen` | Navigate action requires a target screen id |
| `openUrl` | `.payload.url` | Open URL action requires a URL value |
| `selectProduct` | `.payload.element` — an **element** id, not a product or group id | SelectProduct action requires a target element id |
| `custom` | `.payload.id` | Custom action requires a payload.id value |
| `alert` | a `title` **or** a `message` | Alert action requires a title or message value |
| `setVariable` | an **array** payload; each entry needs `left.variableId` | SetVariable action requires an array payload |
| `conditional` | an object payload with a `cases` **array** of `[predicate, value]` tuples | Conditional action requires an array of cases |
| `purchase` | `.payload.product` is either an **expression** or a record with a non-empty `.id` | Purchase action requires a product id |
| `requestPermission` | `.payload.permission`, one of the kinds in [trap 28](#28-a-permission-request-leads-on-through-onresult--and-only-the-app-can-answer-it) | Request permission action requires one of: push, camera, … |

The `purchase` row is the one worth reading twice: the service accepts *any* object carrying a
string `type` without looking further, which is why the `var` form every real export uses passes
untouched, and why a check that demands `.id` unconditionally is a false positive.

### 15. Stale and degenerate sizing values persist, and the transformer believes them

The editor does not clear a numeric size when its mode changes, so a fetched config can carry
`{"type": "hug", "value": 8008}` — and the transformer turns that into `min: 8008` on device,
producing an 8008pt-minimum screen with the content invisibly far down (the
recovery on an already-poisoned screen is *recreating* it, not re-saving). `width.fixed: 0`
also saves, and kills the element on device. Rules:

- **Authoring:** never emit a `value` under `hug`/`fill` (flowkit does not), never a fixed `0`.
- **Transforming:** real exports carry small stale values routinely — 16 of them in one tracked
  fixture that renders — so a stale value is a **warning, scaled by magnitude**: strip it from any
  element you are editing anyway, report the rest, and treat a large one (bigger than a screen)
  as the likely cause of a "content vanished on device" complaint.

`references/verify-config.py` warns on both forms.

**`min` and `max` on a `fill` height do not cap a fill:** the transformer turns that size into a
plain `{min, max}` size and it stops filling, so a gap built from them no longer takes the spare
height. The shape that works is a fixed-height block plus an empty `height: fill` spacer
([patterns.md → A tall phone's extra height goes to the hero](patterns.md#a-tall-phones-extra-height-goes-to-the-hero)).
A `max` on a `fill` **width** is the cap a tablet column needs, with a centring parent and a
fill-width child ([patterns.md → A readable column on a tablet](patterns.md#a-readable-column-on-a-tablet-a-capped-fill-width)).

### 16. A purchase or restore leads on only through `onResult` — a `navigate` beside it leaves at the tap

What runs once the store answers is `payload.onResult`: one action list per result. A `purchase`
reports `success`, `fail`, `userCanceled` and `pending`; a `restorePurchases` reports `success` and
`fail`, and takes a payload only to carry them. Build it with `fk.purchase('plans',
on_success=fk.navigate('scr_thanks'))` and `fk.restore(on_fail=…)`; what each result fits is in
[patterns.md](patterns.md#what-the-user-sees-after-they-buy).

```json
{"id": "act_buy", "type": "purchase", "payload": {
  "product": {"type": "var", "variableId": "plans.selectedProduct"},
  "onResult": {"success": [{"id": "act_buy_success", "type": "navigate",
                            "payload": {"type": "screen", "screen": "scr_thanks"}}],
               "userCanceled": []}}}
```

- **A result with no list, or an empty one, keeps the user on the screen,** and the button works
  again. That is the right default for `fail` and `userCanceled`.
- **A `navigate`, `navigateNext`, `navigateBack` or `closeFlow` after the purchase in the same list
  runs on the tap, before the store answers.** That was the only way to chain a paywall before
  outcomes, so older flows carry it: the user leaves whether they paid or not. Flow Builder and
  publish both warn (`navigation_before_store_result`); move it into `success`. A flow that never
  uses outcomes behaves as it always did.
- **An outcome cannot start a second purchase or restore,** at any depth (the builder disables
  it). An upsell after a purchase is a screen of its own with its own button, reached from
  `success`.
- **A web purchase (`payload.type: "web"`) runs no outcomes:** the checkout reports only whether
  it opened. Flow Builder drops them on load, and a result a type never reports (a restore's
  `userCanceled`) is dropped the same way.
- **A restore's `success` does not mean the user has access,** only that the restore ran without
  an error. Its screen has to read true for someone who had nothing to restore.
- **In observer mode the app buys, and the SDK reports `pending` on iOS and `success` on Android**
  whatever happened. Give both the same route there.
- **The app must leave the flow open when a purchase finishes.** An app that dismisses the flow in
  its purchase handler closes it before the next screen appears. That code is the app's, not the
  config's.
- **A paywall whose `success` leads on is no longer the flow's last screen** in analytics; the
  screen it leads to is.

`verify-config.py` warns on each of these and errors on an `onResult` that is not a map of lists.

### 28. A permission request leads on through `onResult` — and only the app can answer it

`requestPermission` asks the app to request a system permission. The SDK shows no dialog: the
app's code shows the system one and sends the answer back, and then the flow runs one list of
`payload.onResult`:

| list | runs when |
|---|---|
| `granted` | the user allowed |
| `denied` | the app answers "not allowed" with the status `denied`, `restricted` or `permanently_denied` |
| `response` | any other answer (no status, `unsupported`), and in place of a `granted` or `denied` list that is missing or empty |

Build it with `fk.request_permission()`, which asks for `push` and starts `response` with
`navigateNext` as Flow Builder does, or name the kind and the lists:
`fk.request_permission(permission='location_when_use', on_granted=fk.navigate('scr_map'),
on_response=fk.navigate_next())`.

```json
{"id": "act_permission", "type": "requestPermission", "payload": {
  "permission": "push",
  "onResult": {"response": [{"id": "act_permission_response", "type": "navigateNext"}]}}}
```

- **`permission` is one of** `push`, `camera`, `microphone`, `location_when_use`,
  `location_always`, `location_full_accuracy`, `photos`, `contacts`, `tracking`, `calendar`,
  `bluetooth`, `motion`, `reminders`, `speech`, `media_library`, `local_network`,
  `focus_status`, `homekit`, `health`, `siri`, `music`; publish refuses any other
  (`invalid_action_payload`). Android has no `tracking`, `music`, `reminders`, `homekit`,
  `focus_status`, `siri` or `health` prompt: an Android app answers them as unsupported, so
  `response` runs there.
- **Always give `response` actions.** It is the only list that runs on every answer; a flow with
  only `granted` and `denied` stays on the screen when the app sends no status. Use `granted` or
  `denied` only when the two answers lead to different screens.
- **`denied` runs only if the app sends a denial status.** An app that answers "not allowed"
  with no status runs `response`. When the flow has a `denied` list, tell the user the app must
  send the status.
- **Put it on a button's tap or in On Appear,** the two triggers the builder offers it on. On a
  screen that explains the permission, use the button, so people read the screen before the
  dialog covers it. One request per action list: a second one in the same list is skipped.
- **Without any outcome actions the user stays on the screen after answering,** and the flow asks
  again on every tap and every appearance, Back included.
- **A permission decided before is answered at once,** so its list runs right away and the
  screen flashes past.
- **The rules of trap 16 apply:** a `navigate` beside the request in the same list leaves at the
  tap (`navigation_before_store_result`), and no outcome list can hold a purchase, a restore or
  another request (`nested_store_operation`), nor can an outcome of a purchase hold the request.
- **The app must answer before the flow ships.** Without its code, iOS, Flutter, Unity and Kotlin
  Multiplatform apps keep the user on the screen, and Android, React Native and Capacitor apps run
  `response` at once without asking. On iOS a permission other than `push` also needs its
  purpose string in `Info.plist`, or the app crashes when it asks. A published flow also reaches
  app versions that cannot answer, so show it only to versions that can: an audience on the app
  version. Tell the user all of it, link
  [Request permission](https://adapty.io/docs/onboarding-actions#request-permission) and the
  platform's permission guide (for example
  [iOS](https://adapty.io/docs/ios-handle-permissions)), and offer the app code as for a custom
  action.

`verify-config.py` refuses another `permission` and warns on a request with no outcome actions,
on `granted` or `denied` without `response`, and on the trap 16 shapes.

### 17. A state override replaces each prop it names whole — nothing is inherited from the base

A prop in `propsByState.<state>` (`selected`, `focused`, `invalid`, any state) replaces the base
prop **whole**, one level deep: the state's `border` is the whole border, its `font` the whole
font. A sub-field the override leaves out is **not** taken from the base; it falls back to its
default. Read from the transformer's source and its golden output: a selected `font` of
`{"size": 16, "weight": "light"}` over a base `{"preset": "h1"}` draws in the system font, not
`h1`; a selected `padding: {}` drops the base padding to 0; a selected border colour with no
`opacity` is opaque. The builder preview and properties panel resolve states the same way, so
the preview shows what the device draws.

Rule: **every object you put in a state carries every sub-field that state needs** — `border` with
its `width` and `color`, `font` with its `preset` or the full manual set, `padding` with all four
sides. Copy the base prop and change what differs. Every real export does exactly this: each of
its state overrides repeats every key of the base prop it replaces. `flowkit.on_selected()`
refuses an override that drops a key of the base, and `verify-config.py` warns on one. Older notes and
flows may say a left-out sub-field is inherited from the base; it is not.

The same goes for `visibility`: an element hidden in its base and again in
`propsByState.selected` stays hidden in that state when you unhide only the base. To show it,
change both.

### 17b. A custom state has a name, a condition, and a short list of element types that show it

Besides the `system` states, an element can carry up to five states the author names:

```json
"states": [
  {"id": "st_k3v9q2mx", "type": "custom", "name": "Locked",
   "condition": {"type": "==", "left": {"type": "var", "variableId": "plan"},
                 "right": {"type": "const", "value": "free"}}}
],
"propsByState": {"st_k3v9q2mx": {"fill": {"type": "color",
                                   "color": {"type": "color-style", "colorId": "gray-800"}}}}
```

The `id` is `st_` and 8 characters, it never changes, and `propsByState` and an `elementState`
condition use the `id`, never the `name`. The state is active while its `condition` is true;
trap 17 holds for its overrides. Rules the builder keeps, so keep them too:

- **Where it shows on a device.** `stack`, `image`, `video`, `timer` and `carousel` only with a
  tap action (a button is a `stack` with a tap); a `selectable` with a tap action or in a selectable group; the text, email,
  password, number and phone inputs always. Never: a bottom sheet, a tab item or tab content,
  the date, time and date-time pickers, a progress-bar segment. On a type outside this list, or
  without the tap action it needs, the config is accepted and the publish goes on, but the device
  shows no variant: the builder marks the state "Not shown on the device".
- **At most 5** custom states on one element. The builder keeps more that came from JSON, but
  does not let the author add one more.
- **The name** is trimmed, 1 to 30 characters, and unique on the element without case. It is never
  `Default`, a system state name (`Selected`, `Active`, `Invalid`, `Disabled`, `Completed`,
  `Current`, `Upcoming`) or `focused`.
- **Priority.** When several states are true: custom, then `disabled`, `focused`, `invalid`,
  `selected`, Default. Between custom states, the one later in `states` wins.
- **Child styles reach the device.** A style set on a child (the text in a button) under the
  parent's custom state is drawn on the device, the same way as under `selected`.
- **An input changes only fill, border and corner radius** in a custom state. Other props in its
  `propsByState.<id>` (text colour, font) do not change on the device.
- **A video restarts and a carousel goes back to its first page** when the element switches into
  or out of a custom state, as for `selected` and `disabled`. Do not put a custom state on a video
  or a carousel that must keep playing or keep its page.
- **A state that publishes with an empty side in any condition row stays inactive.**
  A row with a value or `empty` but no variable stops publication.
  See [trap 14b](#14b-a-condition-is-an-expression-tree-and-assign-is-the-one-type-it-may-not-use).

### 31. A state's text `color` does not reach a word with its own colour — the state's `inlineColors` does

A span's own colour (`attrs.color`) is drawn in every state of its text. A state recolours it
with `inlineColors`, only in `propsByState.<state>` of a `text`: the Flow Builder's "Text colors
in <state name>" list in Typography.

```json
"propsByState": {"selected": {
  "color": {"type": "color-style", "colorId": "white"},
  "inlineColors": [{"from": {"type": "color-style", "colorId": "accent"},
                    "to": {"type": "color-style", "colorId": "white"}}]}}
```

- **Matched by colour, not by word or language.** Every span whose colour is `from` shows `to`
  while the state is active, in every locale: the same hex (any case, `#RGB` = `#RRGGBB`) and
  opacity (100 when left out), or the same theme colour id. A hex `from` does not match a span
  bound to the theme colour with that hex. Keep one entry per colour: the Flow Builder draws the
  first entry for a colour, publishing the first one that is a valid change. An entry that maps a
  colour to itself, or whose `from` or `to` is not one colour, is ignored.
- **Out of reach:** a conditional text (`switch` content) keeps its span colours in every state
  on the phone. Inside a `timer`, leave `inlineColors` off: a text there with countdown digits
  keeps its span colours, and one without them shows empty on the phone in that state. A word
  that must change there goes in its own `text`, coloured by that element's `color`, which a
  state does change. A text whose `color` is a gradient paints over its spans anyway.

`flowkit.on_selected(node, color=..., inline_colors={"accent": "white"})` writes it.
`verify-config.py` refuses it on a text without digits in a timer, and warns on the ignored shapes,
on a state that swaps a text between dark and light while its coloured words keep their colour, and
(with `--baseline`) on a word whose own colour was removed in a text a state recolours: that changes
it in every state.

### 29. `layout.adaptive` turns a gap stack from its base props only, and as designed only on a new enough SDK

`layout.adaptive` turns a vertical or horizontal stack into the other direction on a wide window
(an iPad, an opened foldable, a turned phone), and `layout.direction` stays the phone layout. It
is the builder's **Adaptive direction** checkbox on a Vertical or Horizontal Container, which
writes one shape; `flowkit.stack(..., adaptive=True)` emits the same:

```json
"layout": {"direction": "vertical", "alignH": "start", "alignV": "start",
           "distribution": {"type": "gap", "gap": 12},
           "adaptive": {"condition": [{"metric": "available_width", "min": 600}],
                        "direction": "horizontal"}}
```

Each of these parses and does not turn the way it reads:

- **In a state.** It is read from the base props only. A copy in `propsByState.<state>.layout`
  is ignored on publish, and every state turns with the base rule; `flows config validate` warns
  `adaptive_in_state_ignored` only when the copy differs from the base. A state that changes the
  gap leaves `adaptive` out of its `layout`; that is not a dropped key (trap 17), and
  `verify-config.py` does not report it.
- **On a spread distribution or a free container.** The publish turns only a gap stack: on any
  other it drops the rule, and `flows config validate` warns `unsupported_layout_setting`. The
  builder switches the distribution to gap when the box is ticked. A spread in a stack with a fixed size
  along its `direction` becomes a gap that keeps the phone layout exactly. Take `H` as that size
  minus the stack's padding on that axis, `S` as the children's sizes plus margins along it, and
  `n` as the number of children. Then `space-evenly` is gap `(H − S) / (n + 1)` with the children
  centred on that axis (`alignV: center` in a vertical stack), `space-around` is `(H − S) / n`,
  also centred, and `space-between` is `(H − S) / (n − 1)`. Read hug sizes off a render, never
  from line heights. Render with [`shoot.sh`](shoot.sh): it draws a local file with no sign-in,
  while `adapty flows config preview` needs one. Render the phone before and after and compare,
  then the edit with `DEVICE=ipad-air-11`: the user asked for a wide-screen change, so a phone
  that moves means the edit is not done yet.
- **A `max` bound for "narrow".** Bounds are inclusive; the base direction is the narrow layout.

`flowkit.stack()` and `flowkit.config()` refuse all three. Where it belongs, and which Adapty SDK
lays it out as designed, are in the schema's own description, which owns the version numbers:
read them there (`jq -r '.["$defs"].LayoutAdaptive.description' "$SCHEMA"`), never from
memory. An older SDK lays it out differently or keeps the phone layout, and validate, publish
and the device all stay quiet, so you are the only one who can say it:

- **When you add one, tell the user in one line** that wide screens get the layout as designed
  only in app builds with that SDK or newer. If they have said which SDK the app ships and it is
  older, say so; keep the adaptive unless they ask to drop it, since older builds still show a
  working layout.
- **Never ask for the SDK version just for this,** and never add a second layout for older SDKs
  under `sdk.version`: the base direction already is the fallback.

### 30. A background that changes with a condition is `fillRules` on the screen, and a tab compares its option ID, not its label

A screen background that follows the selected tab, plan, quiz answer, a variable or another
element's state is two optional screen props beside `fill`, the builder's **Fill → Conditional**:

```json
"props": {
  "fill": [{"type": "color", "color": {"type": "color-style", "colorId": "bg"}}],
  "fillRules": [
    {"when": {"type": "&&", "predicates": [
       {"type": "==", "left": {"type": "var", "variableId": "period.selectedOptionId"},
        "right": {"type": "const", "value": "<option ID of the Yearly tab>"}}]},
     "fill": [{"type": "image", "image": {"id": "…", "url": "https://…/yearly.webp",
                                          "previewValue": "…"}}]}],
  "fillTransition": {"type": "fade", "duration": 300, "easing": "ease-out"}
}
```

- **Rules are ordered; the first true one wins.** `fill` stays the **Otherwise** (the builder's
  *else*): the background while no rule is true. Keep it; switching back to Static is removing
  both new props and keeping `fill`.
- **`when` is a visibility condition** ([trap 14b](#14b-a-condition-is-an-expression-tree-and-assign-is-the-one-type-it-may-not-use)):
  the same operators, the same variables ([trap 22](#22-which-group-types-a-conditional-can-read--and-the-one-action-that-does-not-work)),
  the same refusals (`invalid_visibility_condition`, `unknown_variable_ref`, at
  `props.fillRules[<n>].when`). It reads an element's state too (`{"type": "elementState",
  "elementId": …}`, [Making a field mandatory](#making-a-field-mandatory-show-the-button-conditionally)),
  of an element on the same screen; another screen's element is `unknown_element_state_ref`. One
  condition serves every locale.
- **`fill` of a rule is a fill like the static one**: a layer list, bottom to top, with the same
  image and video forms ([media.md](media.md#binding-the-url-two-different-shapes)).
- **A rule whose condition has an unset side, or whose `fill` is `[]`, is skipped** as if absent;
  the builder writes such a rule when the author adds one. With no usable rule the screen is
  static.
- **`fillTransition`** is `none` or `fade`, `duration` a whole number of ms from 0 to 60000,
  `easing` one of `linear`, `ease-in`, `ease-out`, `ease-in-out`. A screen with rules and no
  transition fades for 300 ms with `ease-out`, the value the builder writes. It plays only when
  the branch changes on an open screen; a screen opens, and comes back, on its branch at once.
- **The value of `<group>.selectedOptionId` is the option ID, never the label:** the member's
  `optionId`, else its `customId`, else its element ID. Two members with the same `customId`
  each publish their element ID, and a member hidden by `visibility: hidden` publishes none. A
  `tab-item` carries neither key, so **a tab compares its element ID**. `flowkit.option_ids()`
  returns the values in member order, from a `tabs()` node or a screen.

Each of these parses and shows something other than it reads:

- **A rule fill with transparency does not show the Otherwise behind it.** The screen shows
  black there (with a slide-in or bounce screen transition, the first screen's bottom colour). A
  tint over a photo goes in the same rule as the photo. `verify-config.py` warns on a rule fill
  with no opaque layer.
- **There is no flow-wide rule.** Each screen carries its own `fillRules`; a second screen with
  the same background change repeats them.
- **On iOS SDK 4.0.0 up to 4.3.0** the Otherwise can show for one frame when a rule screen opens.

`flowkit.fill_rule(condition, fill_)`, `flowkit.fill_transition(kind, duration=, easing=)` and
`flowkit.screen(..., fill_=<Otherwise>, fill_rules=[...], fill_transition_=...)` build it and
refuse an unfinished rule, a rule with no layer, rules with no Otherwise and a transition the
schema refuses; `config()` resolves each rule variable. The full write is
[patterns.md](patterns.md#a-background-that-changes-with-the-selected-tab).

### 18. `props.verticalAlign` on text works only in a fixed or fill height

Real exports carry `"verticalAlign": "top"` on text elements. What it does depends on the text's
own `height`:

- **`hug`, which `flowkit.text()` builds:** inert. The box is as tall as its lines, so nothing
  moves; publish reports `unsupported_text_typography_setting … will be ignored`, and removing it
  from 93 hug texts gives a **byte-identical render**. Do not add it.
- **`fixed` or `fill`:** it places the lines inside the box — `top`, `middle` or `bottom` — in the
  Flow Builder canvas and on the device. With none on the text or its typography preset the lines
  sit at the **top**. A preset's `verticalAlign` wins over the text's own. The preview render
  ignores it and places the text by its parent's alignment, so a render cannot check it.

So a text that must sit centred in a box taller than its lines (an emoji or a glyph in a fixed
square, a label in a fixed-height chip) takes `"verticalAlign": "middle"`; without it the lines
sit at the top. Leave a value you found where it is: stripping a key you did not add is an
unrequested edit.

### 19. A theme colour must be exactly `#RRGGBB` — and only a theme colour

The published schema gives every colour `hex` the pattern `^(?:#[0-9A-Fa-f]{6})?$`, so the schema
check in `flows config validate` names the path of a `#fff`, `#FFFFFFD9`, `#FFFFFFF` or `FFFFFF`. The
transform service reads `#RGB`, `#RRGGBBAA` and an unprefixed hex in any position, a theme colour
included. What it cannot read, an empty or a 7-digit theme hex, it refuses or drops depending on
the service build — and the schema pattern allows the empty string, and `config preview` **draws
light mode only**, so a broken `dark` value renders perfectly.

Two rules follow. **Write `#RRGGBB` in every position you author**, with alpha in `opacity`. And
**carry an existing 3- or 8-digit element value through untouched**: real exports carry **8**
eight-digit and **16** empty values in element positions and validate clean, `gates.sh` lists the
flow's own under `ALREADY IN`, and rewriting one is an unrequested edit.

`flowkit.config()` raises on a theme hex that is not `#RRGGBB`, and leaves element colours alone;
`verify-config.py` errors on a theme hex the service cannot read and warns on one the schema does
not allow, calibrated silent on all 12 real configs.

A theme colour written as a **layer stack** (trap 26) carries hexes inside its layers, and the
rule follows them there: write `#RRGGBB` everywhere, with alpha in `opacity`. An empty or
unreadable solid is refused or silently dropped, and an unreadable gradient stop vanishes.

### 20. A screen background is bound to a token in every real export — never a literal hex

Measured across the corpus: of the 11 genuine exports, **every screen fill is either a theme
token or an image. Not one is a literal hex.** The single exception is
`tests/fixtures/timeline-anchored.json`, which this repo hand-assembled from a real screen and a
borrowed theme.

That is not a style preference, and the reason only shows up in the variant the render cannot
draw. A token has a `light` and an optional `dark`, and **a token with no `dark` falls back to its
`light`** — that is the runtime's behaviour, not a defect. So when the background is a token, the
background and the text move together between appearances. Hardcode the background instead, under
a theme whose text tokens *do* define `dark`, and dark appearance gives you near-white text on a
background that stayed white. Every gate is blind to it: the document is well-formed, `validate`
returns valid, and `config preview` **draws light mode only**.

This matters for *authored* work specifically. The builder does not produce the shape; `flowkit`
easily can, because writing `fill` with a hex is the obvious thing to do. `verify-config.py` warns
when text drops below 1.5:1 against its own background **in either variant**, which is what makes
the dark half checkable at all — with the scope limit below.

> Not an accessibility audit, and it must not be described as one. WCAG AA wants 4.5 (3.0 large),
> and **13% of the text in real builder exports is already below 4.5** — a designer's palette is
> not this tool's business. The check asks only whether text can be told apart from its background
> at all. The corpus separates the two questions cleanly: the lowest *deliberate* value is
> **1.89** (amber stars on a light card) and the next one down is **1.08** (near-white on white),
> so the threshold sits in an empty gap. Raising it to 3.0 fires on a real fixture.

**A transparent screen draws black; the app does not show through.** A screen `fill` at opacity 0
draws black on a device, as it does in the preview, and so does the transparent part of a fill's
image ([media.md](media.md#binding-the-url-two-different-shapes)). A panel meant to sit over the
app's own screen is built opaque, and the user is told the flow covers the whole screen.

### 21. `theme.colors` and `theme.typography` share ONE id namespace

Reuse an id across the two and the **device SDK fails to decode the flow at all**:
`DecodingError: dataCorrupted … Debug description: Duplicate Key`. The screen never opens — this
is not a cosmetic defect.

The transform service publishes both lists as one set of assets keyed by id, and refuses the
collision (`duplicate_appearance_asset_id`, at `theme.colors[<n>].id`). The schema check passes it,
and `config preview` renders the screen perfectly, because the preview renderer resolves the two
lookups separately.

Evidence that the namespace really is shared: **8 of 8 real exports** in the corpus (sanitized and
raw alike) have **zero** overlap between the two id sets, and the builder's own naming keeps them
apart — colours are `accent`, `gray-200`, `clr_RvBg`; presets are `body`, `caption`,
`button-label`. A collision comes from hand-authoring, not from the builder: a `footer` colour next to a
`footer` typography preset.

So **name presets and colours in separate spaces** (`legal` for the preset, `footer` for the
colour). `references/verify-config.py` tells you before the write, and it covers the
whole class rather than this one instance: it **errors** on a repeated id in any id-keyed
collection — `theme.colors`, `theme.typography`, `localization.locales[].code`/`.id`, `screens[].id`,
`variables[].id`, `_meta.fonts[].id`, `_meta.icons` by name+weight, a screen's
`selectableGroups`, an element's `states` and `interactions`, action ids within an element, and
`_meta.screens[].products` — plus the colour/preset cross-collision above. It **warns** where the
collision is plausible but unproven: the same icon *name* at two weights, which no real export
does (0 of 8) but which only collides if the consumer keys icons by name alone.

Calibrated both directions: silent on all 8 corpus files (sanitized and raw), and each check
fires on its own injected duplicate.

### 22. Which group types a conditional can read — and the one action that does not work

Each row is `flows config validate` on a real flow, one predicate per run. A
conditional whose predicate names a variable the group type does not expose fails the publish gate
with **`unknown_variable_ref`**, at the path of that predicate's `variableId`.

| group `type` | predicate variable | `validate` |
|---|---|---|
| `product` | `<groupId>.selectedProduct` | **valid** |
| `single_choice` | `<groupId>.selectedOptionId` | **valid** |
| `multi_choice` | `<groupId>.selectedOptionIds` (a list) | **valid** |
| `toggle` | `<groupId>.isActive` (a boolean) | **valid** |

A `single_choice` answer stays readable after its screen: a later screen's condition can branch
on `<groupId>.selectedOptionId` from an earlier one, as an input's `<customId>.value` can
([trap 25](#25-a-value-only-the-app-knows-is-an-app-set-variable)).

**`selectProduct`'s payload takes `{element: <element id>}`, not a product id.** A switch moves
a product group's selection with a conditional on `<groupId>.isActive` whose branches each run
`selectProduct`.

**Conditional rich text validates, and the `switch` sits on the property**, with each branch a
`const` holding a ref to that branch's own catalog entry:

```json
"content": {
  "type": "switch",
  "cases": [[ {"type": "&&", "predicates": [
                {"left": {"type": "var", "variableId": "plans.selectedProduct"},
                 "type": "==", "right": {"type": "const", "value": "<product-uuid>"}}]},
              {"type": "const", "value": {"_lid": "lc_11"}} ]],
  "default": {"type": "const", "value": {"_lid": "lc_12"}}}
```

The render draws **one branch of one locale with no tell in the PNG**, so read it, do not look at
it.

## Being in the schema is not reaching a device

The schema lists every element and action type the builder can save. It says nothing about which
ones the transform service maps for the SDK, so a type's presence there is no evidence that users
will see it. What is known, type by type, comes from real exports and device checks:

| literal | family | in the corpus | read |
|---|---|---|---|
| `selectProduct` | action | 0 | takes `{element}`, see the toggle table above; no export or device check shows it |
| `old-price` | element | 0 | **draws in preview and not on device** — see its own section |
| `header` | element | 0 | **refused at save**: `flows config validate` answers `unsupported_element_type` ("not supported yet"). Use a `stack` |
| `progress-bar`, `progress-bar-loader`, `progress-bar-segment` | element | 2 of 7 flows | real builder output; a flow-level component, not a per-screen element |

`verify-config.py` warns on `old-price`, the one type where the corpus and a device
agree. When you reach for a type no real export uses, treat the device check as load-bearing.

## The schema, the catalog, and the schema check

| File | What it is | How to use it |
| :--- | :--- | :--- |
| **the JSON Schema** — *not bundled* | draft-2020-12, generated by the Flow Builder from its own types, so it is the builder's current shape rather than a hand-maintained copy. The root is the flow object itself, with ~112 `$defs`. Describes the newest `schemaVersion` only. | `curl -sSfL -o "$SCHEMA" https://app.adapty.io/flow-schema/latest.json` once per session, then `grep -n '"purchase"' "$SCHEMA"` or `jq '.["$defs"].FillLayer' "$SCHEMA"`. A version-pinned copy lives beside it (`/flow-schema/v14.json`); `v13.json` is the format before required screen names, `v12.json` the pre-catalog format. **Never read it whole** — ~200KB. |
| `component-catalog.json` | 70 ready-made component templates with named slots | `jq -r '.components[].id' component-catalog.json`, then `jq '.components[]\|select(.id=="footer")'` |
| `preview-with-playwright.mjs` | screenshots through the render page's file input; `shoot.sh` runs it | `npm i --prefix ~/.cache/adapty-flow-playwright playwright-core` once (`shoot.sh` does it); drives the installed Chromium-based browser |

**Do not bundle a schema snapshot here.** It buys nothing over the published one and silently
goes stale.

### `flows config validate` runs the schema check

`validate` checks the config as you send it against the Builder's schema of its own
`schemaVersion`: 13 against the current schema, 12 against the published `v12.json`, an older flow
as a migrated copy, and a version above the newest gets one `schema_not_checked`. Its findings are
warnings with a JSON Pointer and never refuse the flow; the write itself answers the same check.
How to read them: [validate.md → Schema findings](validate.md#schema-findings). Read the published
file above while you author (which keys, which values); take the verdict from `validate`.

### Trust order: the live validator, then the config you fetched, then the schema

The schema is a **static snapshot and it is not the authority.** Three ways it misleads, all
documented by its own publishers:

- **It describes the builder's newest version only.** Check `config.schemaVersion` first. A
  `config update` never migrates a flow, so a flow stays at its own version across any number of
  CLI writes, so the published file can describe a shape the flow is not at; `validate` checks
  each flow against its own version. On a flow at the file's own version it is exact: it models
  structured product refs, the `screens[].products` registry and every screen key, and a screen
  carrying a key it does not know is a finding.

  **But the Flow Builder does migrate, on save.** Measured: a flow written at `schemaVersion 9` came
  back as **10** after the user opened it in the builder and saved, with all of its fills rewritten
  from objects to arrays. So the version you fetched is only good until someone touches the editor —
  which has a sharp consequence for any local build you are holding: **re-`get` before every write,
  and apply your change to the config you just fetched.** Pushing a v9 file you generated earlier
  over a flow the builder has since migrated silently downgrades it and converts every fill back.
  This is the concrete reason the workflow re-fetches on a 409 instead of retrying the same body.

  **Authoring a config from nothing is the one case with no form to preserve — stamp the version
  whose shapes you emit.** "Keep the input's shape" has no input to point at, so the number is
  yours to choose, and the choice is decided by the document rather than by what looks current:
  `flowkit` writes array fills, structured product refs and a screen registry, which is **12**.
  Stamp a version whose shapes are absent and the steps that would have produced them are skipped,
  because the document claims to have been through them. So the two move together — when this
  number rises, it is because the emitter changed, never the other way round. This is *not* licence to convert
  an existing flow — a flow you fetched stays at its own version.
- **Its `required` lists describe the builder's in-memory flow, not what the CLI writes.** It marks
  `status` required, and `config get` returns status in the envelope instead — which is why the
  script drops that one. **Never add a field just because the schema calls it required** — match
  the config you fetched. (Omitting `status` and `id` from a config is safe on real
  writes, not merely inferred from `required`.)
### Typography metrics: `lineHeight` and `letterSpacing` exist

`Font` carries **`lineHeight`** and **`letterSpacing`** alongside `family`, `preset`, `size` and
`weight`. One real export sets them on most of its presets; no catalog template does.

**`lineHeight` is in points, the height of one line — never a CSS-style multiplier.** The export
pairs `size: 30` with `lineHeight: 34` and `size: 14` with `lineHeight: 20`. A multiplier such as
`1.15` is read as 1.15 pt and **collapses every line of that preset onto the one above it**. To
convert a ratio, multiply it by `size` and round: `16 × 1.25 → 20`. `flowkit.config` and
`verify-config.py` refuse a number below three quarters of its `size`. `letterSpacing` is in
points too (`-1` on a 30 pt headline).

The schema also takes `{"type": "percent", "value": 110}`, but publish sends a `letterSpacing`
object's number as points (110 pt), so write `letterSpacing` as a plain number and keep whatever
form a fetched flow already has.

Worth stating because believing `lineHeight` does not exist **leaves a reachable fidelity gap** —
52 pt headline leading shipped against a reference's 41 pt and filed as unreachable. Line spacing is one of
the few reference properties that is otherwise genuinely out of reach, so getting this wrong turns
a fixable gap into an ask.

**A gradient follows the appearance only through theme colours.** A hex stop stays the same in
dark mode while everything around it flips. Two ways to make it switch:

- **The colours change, the gradient does not:** colour each stop with a theme colour,
  `{"color": {"type": "color-style", "colorId": "brand"}, "position": 0}`
  (`flowkit.gradient(180, (color('brand'), 0), …, theme=…)`). The style must be one solid colour
  in each appearance; a stop on any other style is dropped from the gradient
  (`unresolved_gradient_stop_color`, which `verify-config.py` warns on). The Flow Builder's
  gradient editor shows such a stop in its style's colour for the previewed appearance and keeps
  it a theme colour; only a stop whose colour is changed there becomes a hex.
- **The gradient itself changes** (other stops or angle, or an image in dark mode): put the
  gradient in a theme colour as a layer stack and fill with a reference to that colour —
  trap 26. Stops inside a style are always hex.

### Text that must fit: `autoShrink`

`props.autoShrink: true` on a `text` is the builder's **Auto shrink** switch: the whole text
shrinks evenly until it fits its box, in every locale, down to 10% of its size; text that still
does not fit ends in "…". Omitted or `false`, a text past its box is cut off with "…" at full size.
`font.size` and the box stay as written. A render does not show the device size: iOS shrinks to
the height it is offered and Android never grows back a size it once shrank to, so check a
shrinking text on a device. A render also shrinks a text that fits when its preset's `lineHeight`
is under about 1.16× its `size` (at 1× a 50pt line draws near 10pt), while a phone draws it at
full size. Keep the preset as designed and judge that text's size on a device. On iOS a shrinking
text can also draw smaller than a box it fits at full size, because a row shares its width out
evenly: for a short text that fits as written, such as a price, `maxLines: 1` without
`autoShrink` is the safer choice.

**It works only inside a bounded box:** `maxLines` above 0, or a fixed `height` with a value
above 0 that `layout: "auto-height"` does not override. `flowkit.text()` writes `auto-height`, so
there it needs `max_lines`; elsewhere `autoShrink` does nothing, and `verify-config.py` warns.
A `hug` text with `maxLines: 1` inside a fixed-size plan card is the case it exists for.

**Shorten the translation first; shrinking is the safety net.** A string twice the source's
length draws at about half the size, and nothing warns about small type. The minimum is not
settable.

**Rows that must look alike in one language: the runs' own `size`.** `autoShrink`
shrinks each text by its own overflow, so in a list only the long rows shrink and the rows stop
matching. When a translation runs long in rows that should look alike (plan cards, a feature
list), put one `attrs.size` on every run of every row in that locale (`flowkit.run_size()`,
[trap 2](#2-rich-text-is-two-levels-of-node-and-two-of-the-three-inline-types-carry-no-text)):
the other locales keep `font.size`. The builder canvas still shrinks such a run under Auto
shrink; `verify-config.py` counts a run's own size when it compares a translation's length.

### Lettering wider than the screen

A word wider than its text box does not draw on one line on a device: it breaks between letters,
or is cut with "…" under a line limit, and `autoShrink` makes it smaller instead. Build lettering
that should run past both screen edges as an absolute `text` anchored left and right past the
screen edges (the same negative `left` and `right`, `width: auto`) with its own `align: center`,
inside a block with a fixed height for the lines. A box wider than the word costs nothing; one
narrower than the word breaks it. Each line is its own text: for lines closer than the font draws
them, put line N at `top` = N × the distance between the lines. Never squeeze a line into a
fixed-height frame shorter than the font's line on a device (about 1.5 × `size` for some display
faces): Android draws it from the frame's top, lower than the render shows. `verify-config.py`
warns on the negative margins a phone does not follow.

### Before authoring a shape you have not seen produced: grep for it

**The schema tells you what is permitted; a real export tells you what is produced; only the
second predicts the device.** Defects ship from that gap — an id reused across the two
`theme` lists — while the disproof is already on disk and costs
seconds to find.

So when you are about to author a construct you have not seen in a real document, **count it
first** in the two sources a run always has:

```bash
# 1. the config you fetched — the most authoritative thing you hold
jq '[.. | objects | select(has("fill")) | .fill | select(type=="array") | length] | group_by(.) |
    map({layers: .[0], n: length})' flow.working.json

# 2. component-catalog.json — 70 builder-authored templates, and it SHIPS with this skill
jq '[.. | objects | select(has("fill")) | .fill | select(type=="array") | length] | unique' \
   references/component-catalog.json      # the layer counts the builder's templates use
```

**A count of zero is a finding, not an absence.** Nothing produced the shape, so nothing
downstream is obliged to understand it — say so out loud and treat the device check as
load-bearing rather than ceremonial.

Know what each source cannot answer. The catalog carries elements and fills but **no `theme`
block at all**, so it can settle "does the builder emit this fill shape" and not "may a colour
and a preset share an id" — that one is `verify-config.py`'s job. And `tests/fixtures/` is
repo-only: it does not exist on an installed skill, so never write a check that depends on it.

- **Where the schema and `validate` disagree, `validate` wins** — in both directions. And a clean
  `validate` is still not proof: it passes plenty of malformed props without complaint.

### The `fill` shapes are a version difference, with a live exception

v9 spells a fill as a single object; v10 as an **array** of layers (next section).
Measured across four real exports plus one hand-built config:

| Config | `schemaVersion` | fill form |
| :--- | :-- | :--- |
| `onboarding-quiz-paywall` / `comparison-paywall` / `vpn-timer-draft` | 9 | object (31 / 4 / 9) |
| `tabs-paywall` — a real builder export that renders | 9 | **array (15)** |

So the version rule is the explanation, not a law: a v9 flow carrying array fills exists and works.
Which is why the operating rule is unchanged and is the safe one either way — **read the form the
input uses and keep it.** Author the array form only in a config that already uses it.

#### A fill is a layer stack, bottom to top

A v10 fill array is drawn bottom to top, so a tint over a photo is two layers:
`[{"type": "image", …}, {"type": "color", "color": {"type": "hex", "hex": "#000000", "opacity": 40}}]`.
The layer `type`s are the ones a color style holds (trap 26) — `color` (a solid; there is no
`solid`), `gradient`, `image`, `video` — and a
fill may also hold a single `color-style` reference to a layered style, which is the form to use
when the stack must change between light and dark. A gradient layer is linear, set by its
`angle`: Flow Builder cannot draw a radial gradient yet, so a glow is a linear gradient or an image
([media.md](media.md)). `180` runs stop position 0 at the top to 1 at the bottom, `0` the reverse,
`90` left to right, `270` right to left; these four draw as in CSS on every box. **Any other angle
tilts with the box's proportions on the phones, unlike CSS:** they take the two points the angle
meets on a square and stretch them over the element, so on a box that is not square the colour
bands turn toward the long side (30 on a 6:1 bar draws at about 74°, 135 on a 343 × 56 button at
about 99°), and the corners past the line's ends take the first and last colours as solid bands.
`flows config preview` draws it the same way, so the render shows the slant the phones will.
When a user asks for a diagonal on a wide button or bar, say the slant comes out steeper, and offer
`90` or `180`, a near-square box, or an image ([media.md](media.md)) for an exact diagonal. An image layer on a stack can draw blank in the preview and still draw on a
device ([preview.md](preview.md#what-a-render-cannot-show-you)).

### `effects` renders — a drop shadow is available

`props.effects` is an **array** of effect objects, valid on stacks, products, text and most other
elements. A drop shadow requires every one of `type`, `enabled`, `x`, `y`, `blur`, `spread`,
`color`:

```json
"effects": [{"type": "drop-shadow", "enabled": true, "x": 0, "y": 2,
             "blur": 10, "spread": 0,
             "color": {"type": "hex", "hex": "#101828", "opacity": 6}}]
```

`opacity` here is the 0-100 percentage of trap 11, not a fraction — `6` is a 6% shadow.
`inner-shadow` is the other shadow `type`. `layer-blur` (only `blur` and `enabled`, one per element) blurs the element itself; `background-blur` publishes but devices drop it (`unsupported_effect_type`), so a frosted panel is a semi-transparent fill.

Worth stating because the evidence order says otherwise at first glance: `effects` appears in the
schema but in **no** real export and **no** catalog template, which normally means treat it as
unproven. A control render confirms it instead — a card's painted edge is **7px**
with the shadow and **2px** with it stripped, everything else identical. It also round-trips
through `config update` unchanged. **And it draws on a real device — confirmed in the Adapty app**
on a drop-shadow of `y: 6, blur: 18, #000000 at 8% opacity`, so this one is not a CLI-preview
artifact the way `old-price` is. So it is usable; it just has no precedent to copy
from, which means keeping a border underneath it is still the conservative choice.

### Gradient text: a `text`'s `color` can be a linear gradient

A `text` element's own `color`, in `props` and in a state's override, takes a gradient layer's
shape instead of a colour, and the glyphs mask it. `flowkit.text(..., gradient=text_gradient(90,
('#FF5F6D', 0), ('#FFC371', 1)))` writes it, and `on_selected(node, color=text_gradient(...))`
gives a selected look one:

```json
"color": {"type": "gradient", "angle": 90, "stops": [
  {"color": {"type": "hex", "hex": "#FF5F6D"}, "position": 0},
  {"color": {"type": "hex", "hex": "#FFC371"}, "position": 1}]}
```

- **Linear, across the element's box.** `angle` works as in a fill. The gradient spans the box,
  not the line of text: a `fill`-width title with a short line shows only part of it, so a
  short title takes `width: hug`. Inline colours inside the text are painted over.
- **The whole element, nothing smaller and nothing else.** A rich-text span, an `old-price`, a
  number wheel and a loader take one colour; a countdown's digits are a `text` and take a
  gradient. An accent word or line in a gradient inside solid copy is its own `text`, on its own
  line or beside the rest in a hug row.
- **Stops are drawn opaque.** A stop's alpha is ignored, and the Flow Builder offers none; fade
  the whole text with the element's `opacity`. A stop may be a theme colour that is one solid
  colour in each appearance, as in a fill gradient.
- **An SDK older than 4.4 draws the first stop** (the lowest `position`) as a solid colour.
  When that colour alone has at least 3:1 contrast with the background, it is the fallback:
  tell the user in one line that apps on an SDK older than 4.4 show the text in it. Below 3:1,
  branch on [`sdk.version`](#older-and-newer-sdks-sdkversion): the gradient `text` under
  `when(sdk_version_at_least('4.4'))` and a copy in one solid colour that reads under
  `when(sdk_version_below('4.4'))`.
- **Out of reach:** letters filled with a texture or an image, an outline round the letters, a
  radial gradient. Those stay an asset ([fidelity.md](fidelity.md#where-each-kind-of-graphic-goes)).

`verify-config.py` refuses a text gradient that publishing would not draw (publishing warns
`text_gradient_not_drawn` and the text loses its colour) and a gradient in any colour position
but a text's own and a border's, warns on a stop's alpha and on keys the schema refuses, and
judges legibility by the worst stop.

### Gradient border: a `border`'s `color` can be a linear gradient

Any element's `border.color`, in `props` and in a state, takes a fill gradient layer's shape, a
stop's alpha included: `flowkit.border(gradient(...), <width>)`, or `border=gradient(...)` on an
element helper. `verify-config.py` refuses one that publishing would not draw (publishing warns
`border_gradient_not_drawn` and the element loses its border).

### A media fade: an image or a video melts into what is behind it

An `image` or a `video` takes `props.fade`, and the element turns transparent toward one edge.
`flowkit.image(..., fade=flowkit.media_fade('bottom', 40))` writes it (`video()` takes the same):

```json
"fade": {"edge": "bottom", "length": 40}
```

- **`edge`** is the side that becomes transparent: `top`, `bottom`, `left` or `right`.
  **`length`** is how far the fade reaches from that edge, in percent of the element's size
  across it, 1 to 100: `40` keeps the first 60% opaque, `100` fades from the opposite edge.
- **The whole element fades**: its media, border and corners, over whatever is behind it — the
  screen's fill, a card, another image. It is not a colour, so no colour has to match the page.
- **A drop shadow on a faded element is not drawn** on any SDK (publishing warns
  `drop_shadow_under_fade`), and the Flow Builder disables Drop shadow while Fade is on.
- **SDK 4.4+ draws it.** An older SDK shows the element whole, so tell the user in one line that
  apps on an SDK older than 4.4 show it without the fade.
- **A fill image does not take it.** An image in a screen's or a stack's `fill` fades with a
  gradient layer above it in the same `fill` ([media.md](media.md)).

`verify-config.py` refuses a fade publishing would not draw and warns on one outside an image's or
a video's `props` and on a drop shadow under one.

### Conditional text: one `switch` on the property, one catalog entry per branch

From a real builder export. A `content` value is normally a single ref. It may instead be a
**`switch` expression** whose every branch is a ref of its own:

```json
"content": {"type": "switch",
            "cases": [[{"type": "&&", "predicates": [
                         {"type": "==",
                          "left":  {"type": "var",   "variableId": "plans.selectedProduct"},
                          "right": {"type": "const", "value": "<product-uuid>"}}]},
                       {"type": "const", "value": {"_lid": "lc_20"}}]],
            "default": {"type": "const", "value": {"_lid": "lc_21"}}}
```
```json
"lc_20": {"kind": "rich-text", "values": {"en": [ …blocks… ], "ru": [ …blocks… ]}},
"lc_21": {"kind": "rich-text", "values": {"en": [ …blocks… ], "ru": [ …blocks… ]}}
```

**Emit it with [`flowkit.switch_rich()`](flowkit.py)**, which builds the inline authoring form
and checks each predicate against the service's own walker; `config()` catalogues it into this
shape. An unresolved variable in a predicate here is refused with `unknown_variable_ref` at the
path of the predicate (`….cases[0][0].left.variableId`), and a `variable` **span** in a text
value is refused the same way. `flowkit.config()` refuses the predicate case locally.

Consequences:

- **The predicates exist once.** Adding a locale to conditional text means adding a value to
  each branch's entry; the switch itself does not change. Editing a predicate is one edit.
- **Locale parity is per branch, not per field.** Each branch is its own entry, so a field can be
  translated in one branch and not the other: the case in Russian, the default showing the
  English text. Whoever sees it is the user who picked the *other* plan. `verify-config.py`
  checks every entry, so it names the untranslated branch.
- **A whole switch is never an entry's value.** The switch belongs on the property;
  `verify-config.py` errors on an entry holding one.
- **`<groupId>.selectedProduct` compares against a product UUID**, the product-group analogue of
  `<groupId>.selectedOptionId == "<customId>"`. Invariant 5's rule applies from the other
  direction: check the `const` against the form of the head. A product id here must be one **bound
  on that screen**, or the case never fires and the default quietly wins.
- **Inside a branch on `<groupId>.selectedProduct`, a fixed `<productUUID>.prod_*` naming that
  branch's product is fine**: it prints the plan the case already picked, and published flows carry
  the shape. What `verify-config.py` refuses is one printed branch naming two products — the
  selection and a fixed one, or two fixed ones. When the branches differ only in the price, drop the
  switch: one line with `<groupId>.selectedProduct.<field>` follows the selection
  ([products.md](products.md#verified-on-device-a-second-price-variable-form-that-tracks-the-selection)).
- **The schema accepts it and the render draws it.** Measured: a baselined schema check reports no
  new problems, and `config preview` draws one branch of one locale with no way to tell which from
  the PNG. A conditional localized string sits at the intersection of two blindnesses, which makes
  it the least verifiable thing in the format — read it, do not look at it.

### `old-price`: a real element that does not draw on device

A dedicated element type for a struck-through original price. Built and rendered:

```json
{"id": "el_…", "type": "old-price", "states": [],
 "props": {"font": {"preset": "h3"}, "color": {"type": "color-style", "colorId": "clr_Muted"},
           "width": {"type": "hug"}, "height": {"type": "hug"}, "layout": "auto-height",
           "multiplier": 2, "position": {"type": "relative"}}}
```

- **The strikethrough is inherent.** There is no `decoration` prop on it at all — striking through
  is the element's whole job, not a style you set. Confirmed in a render.
- **No `content`, no product reference.** It takes its value from the product context it sits in,
  so place it inside the `product` element whose price it discounts. The schema lists it under
  `Element`, so it is not *structurally* confined there — but nothing else would give it a price.
- **Unattached, it renders the literal words "Old price"**, struck through. That is a far kinder
  placeholder than a `text` element holding a price variable, which renders its whole 45-character
  variableId and detonates the layout.
- **The schema accepts it**, which says nothing about whether it reaches a device — see below.
- **Still unconfirmed:** what `multiplier` actually multiplies, and whether it reads the enclosing
  product or the selected one. Preview has no store prices, so this needs a real attached product.

**`multiplier` is a pricing claim, not a layout value.** At `2` the screen asserts a 50% discount.
Nothing in the config derives or checks it, so a number pulled from nowhere is a fabricated
discount shown to real users — treat choosing it as the product owner's decision and say so, the
same way [products.md](products.md) treats a card whose product has another period than its label.

**It renders in `flows config preview` and NOT in the Adapty app.** On a real device, a card
carrying this element shows only the current price; the strikethrough is simply absent. The same config in the CLI preview draws it (a struck `$0.00`
before the live `$0.00`). Everything structural above still holds — the element exists, the
strikethrough is inherent, it takes no content — but **`multiplier` alone does not put a "was" price
on screen where users are.**

Do not author `old-price` expecting a visible strikethrough, and never lay out a price row around
one you have only seen in the CLI preview.

**The reason is on the device side.** The transform service maps the element, inside a `product`
only, to a struck-through text bound to an old-price value, but no released SDK reads that binding,
while the CLI preview reads the config directly and draws it. Two further signals agree — **0 of the 12 real exports contain an `old-price`**, and no
component-catalog template uses one. `verify-config.py` warns when a config carries one.

It is not settled whether `multiplier` would do anything if the element did reach the SDK —
unattached, it renders the literal words "Old price" in the preview. Do not spend a device round
trip to find out whether to *use* the element. Do not use it.

**A CLI render proves an element draws in the CLI renderer and nothing more.** `flows config
preview` is the *weakest* of the four preview surfaces; for anything about whether users see an
element, it does not qualify as evidence — a device does.

### What the schema settles

- **34 element types**, not the handful these exports use: `bottom-sheet`, `carousel`,
  `date-picker`, `date-time-picker`, `divider`, `email-input`, `footer` (**pinned** — see
  [patterns.md](patterns.md); its props are the plain container set, so the schema cannot tell you
  it behaves differently from a `stack`), `header` (refused, see below), `icon`, `image`,
  `loader`, `number-input`, `old-price` ⚠, `password-input`, `phone-input`, `product`, `progress-bar`,
  `progress-bar-loader`, `progress-bar-segment`, `selectable`, `sliding-sheet` (a screen-root
  panel that rides up over a fixed hero — see [patterns.md](patterns.md)), `spinner`, `stack`, `tab-bar`,
  `tab-content`, `tab-content-wrapper`, `tab-item`, `tabs`, `text`, `text-input`, `time-picker`,
  `timer`, `video`, `wheel-range-picker`.
  **⚠ = in the schema, never seen on a device** — read
  [Being in the schema is not reaching a device](#being-in-the-schema-is-not-reaching-a-device)
  before authoring one. Being listed here means the builder can save it, never that users see it.
- **16 action types**, adding `selectProduct` and `requestPermission` to the list below.
- **Group types are a closed enum**: `product`, `single_choice`, `multi_choice`, `toggle` — so trap
  10's rule is confirmed, not inferred.
- `_meta.screens[].products[]` requires `flowProductId`, matching the publish 422 from the other
  side. `webPaywallURL` also lives there.
- **Two element ids must not differ only in a character outside `[A-Za-z0-9_$]`, and variable
  ids stay letters, digits and underscore:** see [Element and screen ids become identifiers](#element-and-screen-ids-become-identifiers).

### Element and screen ids become identifiers

The transformer writes an element id into the **generated runtime script** with every character
outside `[A-Za-z0-9_$]` turned into `_`, so `el-hero` works. Two **different** ids that come out the
same (`el-hero` and `el_hero`, on one screen or on two) collide there, and the publish refuses the
flow with `script_build_violation` and a syntax error that names neither element. An id reused on a
second screen collides in the same script too, because there is one script per flow.
`verify-config.py` errors on both shapes, and `flowkit` cannot build either.

Screen ids are not script names: across the 7 tracked and 5 raw fixtures, **4 of 36 screen ids are
bare UUIDs**, hyphens included, each the entry screen of a published flow.

The softer family is the script surface one tier down: a `groupId`, an input `customId` and a
custom variable id are the heads of `<groupId>.selectedOptionId` and `<customId>.value`. All are
corpus-clean, with no failure reproduced behind them, so they warn rather than error — and a
new screen still takes the `scr_` form and a new element an `el_`-prefixed one.

### `verticalAlign`, precisely

Schema-legal on text props (`enum: ["top","middle","bottom"]`) and emitted by the builder — so
the schema cannot tell you when it works. **[Trap 18](#18-propsverticalalign-on-text-works-only-in-a-fixed-or-fill-height)
owns the rule**; the short version: on a `fixed` or `fill` height text it places the lines
(default `top`), on a `hug` text it is inert and warns. This section exists because the *schema*
is what sends you here.

## Making a field mandatory: show the button conditionally

No input has a `required` prop or an error-message prop. Two mechanisms gate a button: a
`condition` on its `disabled` system state (`{"id": "disabled", "type": "system", "condition":
…}`, greyed with `propsByState.disabled`; the button takes no taps while it holds), and
**conditional visibility on the button** — show it once the field has content. A condition may
also read another element's state: `{"type": "elementState", "elementId": "<id>"}` compared with
`==`/`!=` to a `const` state id (`"default"` is its Default state). The publish refuses, with the
error `unknown_element_state_ref`, a reference to an element that is not on that screen or in its
components, to a state the element does not declare, or with no comparison to a state id.
If a `disabled` condition publishes with an empty side in any row, the button stays tappable.
See [trap 14b](#14b-a-condition-is-an-expression-tree-and-assign-is-the-one-type-it-may-not-use).

Conditional visibility, verified from a Flow Builder export of a working screen:

```json
"props": {
  "visibility": {
    "type": "conditional",
    "condition": {
      "type": "&&",
      "predicates": [
        {"type": "notEmpty", "left": {"type": "var", "variableId": "email_input.value"}}
      ]
    }
  }
}
```

The other builder-supported route is an **action**: keep the button hidden and attach a show-button
action to the input's `change` or `submit` interaction. Prefer conditional visibility — it is
declarative, needs no interaction wiring, and re-hides itself if the field is cleared.

**Mind the layout consequence.** A hidden element contributes nothing to layout rather than leaving
a gap (trap 14 above), so a conditionally-shown Continue button makes everything below it jump the
moment the field is filled. If the screen has anything under the button — a legal line, a "Skip"
link — put the button in a wrapper with a **fixed** height and condition the *button*, not the
wrapper.

### Small device facts, each one sentence

- **Font sizes below 14 render at 14 on device** (preview shows the smaller size); do not design
  a caption that depends on 11pt.
- **A `mailto:` `openUrl` crashes iOS unless "open in external browser" is set** — set the flag
  on every SDK version; it is the safe pattern.
- **Dark theme works only through colour styles that define dark values and through dark files** —
  a direct hex is one colour in both themes. A background that changes per theme (a different
  colour, gradient, image or video) is a layered colour style, trap 26; an `image` or `video`
  element takes `imageDark`/`videoDark`, `references/media.md`.
- **Screen ids are analytics keys**: the dashboard's per-screen paywall rows key on `screen_id`,
  every republish mints a new row, and a rename only affects future versions — so mint stable
  screen ids and set meaningful `caption`s, because both outlive the publish; the `caption` is
  the readable label, sent to the app as `screen_name` on `flow_screen_showed`.
- **`type: number` inputs are coerced to text and numeric comparison operators do not exist** —
  which is why the "compare against strings" rule below holds.

### The expression facts, and how each was established

| Fact | Evidence |
|---|---|
| A unary predicate uses **`left`**, exactly like a binary one — there is no `value` or `operand` form | builder export; plus four `left`-shaped conditions passing shape validation into codegen |
| An input's value is **`<customId>.value`** | builder export (`email_input.value`, where `email_input` is the input's `customId`), then **confirmed on device across three input types** — `email-input`, `password-input` and `text-input` all gated their button correctly from `<customId>.value`. So the form is not specific to one input type, and nothing needs declaring in `config.variables` for an input to be in scope |
| The **`&&` wrapper around a single predicate is optional** | render: an unwrapped `empty` behaved identically to the wrapped control, and a garbage operator in the same slot failed closed, so the unwrapped form really was evaluated |
| `ExpressionType` is a closed set: `const`, `var`, `switch`, `&&`, `||`, `==`, `!=`, `has`, `notHas`, **`empty`**, **`notEmpty`**, `in`, `notIn`, `>`, `<`, `>=` (only with [`sdk.version`](#older-and-newer-sdks-sdkversion)), `size`, `assign`, `concat` | schema |

**Emit the `&&` wrapper anyway.** It is optional but it is what the builder writes, and matching the
builder keeps a round trip clean.

**Multiple predicates work, and that is how you gate on a whole form.** Confirmed on device: a
Continue button with two predicates — `email.value` and `password.value`, both `notEmpty` — appeared
only once both fields had content. So one `&&` with one predicate per required field is the pattern
for a multi-field form; there is no need for nesting.

Structural shapes, from a rendering export:

```json
{"type": "var",    "variableId": "quiz.selectedOptionId"}
{"type": "const",  "value": "rock"}
{"type": "==",     "left": {…}, "right": {…}}
{"type": "&&",     "predicates": [{…}, {…}]}
{"type": "switch", "cases": [[<predicate>, <result>]], "default": <result>}
```

### Two failure modes, and they point opposite ways

Measured with deliberate controls in one render:

- **An unknown operator fails closed.** `{"type": "bogusop", …}` hid the element. So a typo in an
  operator name costs you the element, silently — no error, just an absence.
- **An unresolvable variable is silently treated as empty.** A condition over
  `no_such_input.value` — an id present nowhere in the config — rendered as though the value were
  an empty string: `empty` was *true*, `notEmpty` false. Nothing warns.

That second one has a sharp consequence for verification. **`empty` over a name that does not
resolve is indistinguishable from `empty` over a real, empty field**, so a screenshot of an
empty-state screen cannot confirm that your variable reference is correct. It is also why a bare
`customId` with no `.value` must not be used: it renders exactly like the working form while the
field is empty, and there is no evidence it ever resolves. Use `<customId>.value`, the form
the builder emits.

The way to actually confirm a reference resolves is to observe the **flip** — the element appearing
or disappearing as the field is filled. `flows config preview` renders one static state, so fill
the field there with a sample ([Preview values](#preview-values-previewvalues), `SAMPLES=`) and
render again:
the value counts only for an input that exists, so the element flips only when the condition reads
a real field.

### What `flows config preview` can and cannot check here

**A `visibility` condition *is* evaluated by the preview renderer** — this is the one kind of
condition it honours, and the empty-field state of a conditional button is genuinely checkable
locally. A `states[].condition` is **not** evaluated; see
[SKILL.md phase 4](../SKILL.md).

The filled state, and with it whether a variable reference resolves, is checked locally only
through a sample value ([Preview values](#preview-values-previewvalues)), per the failure modes above.

**The schema checks only a condition's shape.** A condition that is not an expression object (a
string such as `"flag == true"`), an expression `type` it does not know, or `assign` used as a
condition fails it. Every shape the transform service accepts passes, so a well-formed expression
that means the wrong thing passes too. Never reshape a valid condition to satisfy the schema.

`flows config validate` reaches the transform service and does check the
*references* inside a condition — a `const` compared against an undeclared product, a `groupId`
naming no group, or a variable the flow does not declare comes back as an `Unsupported flow input`
error ([validate.md](validate.md)). It
still says nothing about whether the condition expresses what you meant. So the gates on a
condition's *logic* are: the preview render (visibility only; the filled state only through a
sample), device preview, and a human.

### The transform service compiles conditions to TypeScript

Worth knowing because it shapes the error you get. Before it compiles, the service checks every
variable reference, so an undeclared one comes back with its own code and its place:

```
{"severity": "error", "code": "unknown_variable_ref",
 "path": "screens[\"scr_a\"].elements.map[\"hint\"].props.visibility.condition.left.variableId",
 "message": "Variable \"email.value\" is not declared in the flow"}
```

The 422 message starts with `Unsupported flow input`. Each place is its own issue, and its path
names the screen, the element and the node, so fix the id at that path. A broken `elementState`
reference comes back the same way, as `unknown_element_state_ref`.

A compile error that no check before it catches still comes back as `script_type_violation`, with
`path: "scripts"` and a `TS<code>: … (line N, col M)` message into a generated file you cannot see.
Read the identifier out of the message and search the whole config for it; do not try to map the
line number.

**The service checks the whole flow, not the screen you are previewing.** Previewing
`?screen=scr_probe` fails on a reference that exists only on a *different, unlinked* screen in the
same flow. A single broken screen anywhere blocks preview and publish for every screen.

**The builder's duplicate-screen action copies a broken condition faithfully** — a duplicated
screen carries a broken condition into a flow whose
visible screens are all correct, and deleting the copy fixes the flow. When a 422
names an identifier you thought you had removed, look for a duplicate screen before you doubt the
error, and do **not** write it off as a stale cache: nothing here is cached, and the diagnostic is
accurate about a screen that really is still in the config.


## Older and newer SDKs: `sdk.version`

A condition can read the installed Adapty SDK version, so an element or a screen that needs a
newer SDK has a fallback on app versions that ship an older one:

```json
{"type": ">=", "left": {"type": "var", "variableId": "sdk.version"},
 "right": {"type": "const", "value": "4.4"}}
```

- **Nothing produces it.** The SDK reports its native version, also inside React Native,
  Flutter, Unity, Kotlin Multiplatform and Capacitor, so it needs no `variables[]` entry and no
  app code. In the builder it is **SDK version** in the **System** tab of the condition picker.
- **Only `>=` ("This version and above") and `<` ("Below this version"),** with the id on the
  left and a string `"major.minor"` or `"major.minor.patch"` on the right (`"4.4"` is 4.4.0).
  `>=` exists only for this id. A version the SDK cannot report counts as older than every
  threshold: `<` is true, `>=` is false.
- **Only in four places:** a visibility condition, a custom or Disabled state, a conditional
  text case, a conditional action case. Anything else (text, a `setVariable`, `==`) is refused
  as `invalid_sdk_version_condition`, and no flag lets it publish. Build it with
  `flowkit.sdk_version_at_least('4.4')` and `flowkit.sdk_version_below('4.4')`.
- **Pair the two:** the new element under `sdk_version_at_least`, its fallback under
  `sdk_version_below` with the same threshold, so every app version shows exactly one. A screen
  is gated like a platform-only screen below: a conditional action on the button before it.
- **The builder preview counts as the newest SDK,** unless it gets an `sdk.version` sample
  ([Preview values](#preview-values-previewvalues)): `"4.2"` draws the fallback. Still check the
  fallback on a device with an older app build.
- A `variables[]` entry with the id `sdk.version` is an ordinary custom variable — never
  declare one.

## One flow for iOS and Android: `system.platform`

A condition can read the device platform through a reserved variable, so one flow serves both
platforms instead of one flow each:

```json
{"type": "==", "left": {"type": "var", "variableId": "system.platform"},
 "right": {"type": "const", "value": "ios"}}
```

- **Nothing produces it.** The SDK supplies the value on every version that renders flows (iOS
  and Android SDK 4.0.0+), so it needs no `variables[]` entry and no app code. Huawei devices
  report `"android"`. In the builder it is the **System** tab of the condition picker.
- **Values and operators:** `"ios"` or `"android"`, with `==` / `!=`. Any other value is refused
  as `invalid_system_variable_value`.
- **Conditions, and a custom element's `toView` row** ([custom-elements.md](custom-elements.md#data-what-the-flow-passes-and-what-the-view-sends-back)).
  In text it is `unsupported_system_variable_use`; as a `setVariable` target,
  `invalid_action_payload`. A `variables[]` entry with the same id shadows it and is an ordinary
  custom variable — never declare one.
- **An element** on one platform: conditional visibility, `flowkit.when(flowkit.platform_is('ios'))`.
- **A screen** on one platform: a screen has no condition of its own. Branch on the screen
  before it, with a conditional action on its forward button:
  `conditional_action([(platform_is('ios'), [navigate('scr_att')])], default=[navigate('scr_next')])`.
  The other platform never visits the screen, so **Navigate back** skips it too. The entry
  screen cannot be skipped this way: never put a platform-only screen first.
- **Screen size and device model are not readable** in a condition. Design one layout that fits
  the smallest device.

## Device region and language: `system.region`, `system.language`

Two more reserved ids read the device locale, so one flow can change content or route by the
user's region or language. In the builder, **Device region** and **Device language** appear next
to **Platform** in the **System** tab of every condition editor that offers **Platform**. This
includes element visibility, **Conditional Action**, conditional text, and element state
conditions for **Disabled** and custom states.

- **Source.** Flows use only the first locale reported by the iOS or Android SDK (4.0.0+).
  On iOS, this is the first preferred-language tag. For example, with Region set to Georgia,
  the first tag can be `ru-GE` for Russian (region `GE`) or `en-US` for English (US) (region
  `US`). On Android, an app-specific language setting can affect the first locale. The IP
  country, store country, and flow localization have no effect on these values. Use the
  reserved ids directly in conditions.
- **Values.** The region is the two-letter subtag in the tag's region position, in upper case
  (`"US"`, `"DE"`). The language is the two- or three-letter primary subtag in lower case
  (`"en"`, `"fil"`). For example, `es-MX` gives `"es"`. The runtime maps `iw` to `he`, `in`
  to `id`, and `ji` to `yi`. Use the canonical language codes in conditions.
- **Operators.** Put the id on the left. Use a single string constant with `==` or `!=`, and
  a non-empty list of string constants with `in` or `notIn`. Supply a value before validation
  or publication.
- **Missing values.** An absent or malformed first entry leaves both values unset. The Flow
  ignores later entries. Tags such as `en` and `es-419` supply only a language. For each
  missing operand, `==` and `in` are false and `!=` and `notIn` are true. Put the fallback
  on the negated or default branch.
- **Conditions, and a custom element's `toView` row.** The verifier rejects a reserved id in a rich-text variable insert
  as `unsupported_system_variable_use`, a write as `write_to_reserved_locale`, and a bad
  comparison as `invalid_locale_condition`. No flag suppresses locale errors. An existing
  `variables[]` declaration with the same id takes precedence and uses custom-variable rules.
- **Preview.** A render reads region `"US"` and language `"en"`. Render another branch with a
  sample: `SAMPLES=de.json shoot.sh draft.json <screen>` with `{"system.region": "DE"}`, or
  `null` for a phone with no region ([Preview values](#preview-values-previewvalues)).

Units by region, as conditional visibility on two texts (`flowkit.region_is`):

```json
{"type": "in", "left": {"type": "var", "variableId": "system.region"},
 "right": {"type": "const", "value": ["US", "LR", "MM"]}}
```

`when(region_is(['US', 'LR', 'MM']))` on the miles text and
`when(region_is(['US', 'LR', 'MM'], negate=True))` on the kilometres text: a device with no
region sees kilometres.

Language routing, as a conditional action on a forward button (`flowkit.language_is`):

```json
{"type": "==", "left": {"type": "var", "variableId": "system.language"},
 "right": {"type": "const", "value": "de"}}
```

`conditional_action([(language_is('de'), [navigate('scr_de_offer')])],
default=[navigate('scr_offer')])`. `verify-config.py` refuses each shape above that the publish
refuses, and names the current code for a legacy one.

## Conditions cannot compare numbers — enumerate equality instead

**First, the way around it: compare a formula.** `<` and `>` with a `formula` or `date` variable
on one side compare numbers (trap 27). Declare `{"valueType": "formula", "expression":
"{{age.value}}"}` and compare that variable with `18`: one condition, any age, and an empty or
non-numeric field compares false. The publish accepts it; it has not yet been seen on a device, so
say so when you use it. Everything below is about comparing an answer **directly**.

**`ExpressionType` lists `<` and `>`. On a typed answer itself they do not work,** because a
`text-input` or `number-input` answer is text: an empty string until the user types, digits as
characters after. A gate written as

```json
{"left": {"type":"var","variableId":"age.value"}, "type": "<", "right": {"type":"const","value":18}}
```

passes the official schema and saves, and `flows config validate` refuses it as a comparison of a
string with a number (`script_type_violation`). With the threshold as a string (`"18"`) it
publishes and compares as text, so `"5" < "18"` is false and a user aged 5 goes the adult way.
There is no numeric comparison of a typed answer available to a condition, so with no formula any
threshold has to be spelled out as equality cases:

```json
"cases": [
  [{"type":"&&","predicates":[{"left":{"type":"var","variableId":"age.value"},
                               "type":"==","right":{"type":"const","value":"0"}}]},
   {"type":"const","value":[{"id":"","type":"navigate",
                             "payload":{"type":"screen","screen":"scr_blocked"}}]}],
  … one case per value: "1", "2", … "17" …
],
"default": {"type":"const","value":[{"id":"","type":"navigate",
                                     "payload":{"type":"screen","screen":"scr_ok"}}]}
```

Three things that follow:

- **Compare against strings.** `"17"`, not `17` — matching the one verified conditional, which
  compares `quiz.selectedOptionId == "rock"`.
- **Decide which way the gate fails, and say so.** Enumerating the *blocked* values means anything
  unenumerated — `"07"`, `" 17"`, an empty field, letters — lands in `default` and is **let
  through**. For an age gate that is failing *open*. Enumerating the *allowed* values and defaulting
  to blocked fails closed, at the cost of one case per permitted value. Neither is wrong; picking
  silently is.
- **A picker is one condition instead of many, but it is not automatically better.** A
  `single_choice` group turns the whole problem into a single `selectedOptionId` comparison — the
  shape conditions actually support — and removes every free-text edge case, because there is no way
  to type `" 17"` into a choice. The cost is precision and feel: bands are the wrong control when the
  exact value matters to the product (an age shown on a dating profile, a headcount, a budget), and
  a five-option list where a keypad belongs reads as clunky. Offer the trade rather than assuming
  the cheaper condition wins — a real user rejected bands for exactly this reason.

When a condition routes users to the wrong branch, suspect a text comparison before the wiring.

## A number wheel: `wheel-range-picker`

The Flow Builder's **Number Picker**: a wheel of rows `min`, `min + step`, … `max`, for weight,
height or age. iOS draws its system wheel, Android five 40 pt rows (SDK 4.0.0+). Build it with
`flowkit.number_picker()`.

- **Props.** `customId` (the publish refuses a wheel without one: `missing_input_custom_id`),
  `min`, `max`, `step`, `defaultValue`, `unit`, `font`, `color`, `display`, and the box props
  `width` (default `fill`), `height` (default `hug`), `padding`, `fill`, `border`, `borderRadius`.
  `unit` is a localizable plain string, stored like a placeholder: "70 kg" gets a space,
  "45%" and "20°C" sit flush. `font` and `color` style every row: there is no selected-row style.
- **Stepper.** `display: "stepper"` (`number_picker(display='stepper')`) shows the same picker
  as the number between a − and a + button: a tap moves it by `step`, and the button at `min` or
  `max` fades and does nothing. Range, answer and analytics are the wheel's; every 5.0 SDK draws
  it. `buttonSize` (diameter, default 48), `buttonColor` (default `#F6F6F6`) and `iconColor`
  (the signs, default `#070707`) are stepper only. It has no 200 pt wheel: with `fill` or a fixed
  width the buttons sit at the edges and the number between them, with `hug` they sit 12 pt
  from the number. The number takes the flow language's thousands separator; the user cannot
  type it, and holding a button does not repeat. Absent `display` is the wheel.
- **Size.** The wheel itself (not a stepper) is always 200 pt, five rows. `height` sizes the box around it: `hug`
  fits it, a taller box centres it, and a fixed height under 200 or a `fill` cuts the outer rows
  evenly, with the selected row kept in the middle. A `fill` wheel in a parent shorter than 200
  keeps 200 on iOS and shrinks on Android.
- **Range.** The device shows the Flow Builder's range (quarter steps, at most 1000 rows);
  `number_picker()` raises and `verify-config.py` warns (`wheel_range_adjusted`) on any other,
  naming the numbers it shows.
- **The answer** is `<customId>.value`, a number that starts at `defaultValue`; there is no
  `.isValid`. Show it with a rich-text `variable` node. Compare it through a formula
  (`{{weight.value}}`): [conditions cannot compare numbers](#conditions-cannot-compare-numbers--enumerate-equality-instead).
  Its Change trigger does not run yet (`deferred_input_interaction_trigger`), so turning it does
  nothing by itself.
- **Analytics.** `flow_user_input` with `element_type: wheel_range_picker` and the current number
  (the default, or one a Set variable action or the app wrote), once per value: when the screen
  is left, or before a Close, purchase or custom action on its screen. A wheel hidden at that moment, by its own or a parent's `visibility`, sends nothing.

## Quiz answers in Adapty analytics: `analytics.collectAnswers`

The app always receives the answers (`flow_user_input`, [7b](#7b-the-id-analytics-sees-is-customid-and-leaving-it-blank-is-silent)).
Collecting them is a separate, flow-wide switch: Adapty then stores each answer with the user's
profile and shows it in Adapty analytics. The Flow Builder calls it **Collect answers for
analytics** (Flow settings › Analytics, and the publish dialog).

- **Off unless the config root has `"analytics": {"collectAnswers": true}`.** Absent, `false` or
  any other shape (a string `"true"`, a non-object) is off. **Never turn it on unless the user
  asks for it in this conversation**, and never carry it into a new flow from a template or
  another flow: collecting answers is personal data the app's privacy disclosures must cover.
  `flowkit.config(collect_answers=True)` writes it for a new flow; in a fetched config set the
  root key and leave the rest as read. Turning it off is removing the key or `false`.
- **Collection starts with the next published version**, so a config update alone collects
  nothing until the flow is published.
- **Questions** are single choice, multi choice and toggle groups and Number Pickers that
  `flow_user_input` reports (7b's customId rules decide). Text, email, phone, password and number
  fields, date and time pickers, product groups, tab bars and anything inside a global component
  are never collected. A question id is the group id or the picker's `customId`; one used on two
  screens, or a picker `customId` equal to a group id, is collected on neither.
- **Per question:** `"analytics": {"track": false}` on the `selectableGroups[]` entry or in the
  Number Picker's props leaves that question out (absent means collected).
  `"analytics": {"title": "…"}` names it in the answers report: 1–120 characters, no leading or
  trailing space; absent, the report shows its id. `flowkit.question_analytics(track=, title=)`
  builds the object and guards the title.
- **When you turn it on, the reply says so and hands the disclosure check to the user**, in one
  line after what changed (its shape, not words to copy: *"Answers to <questions> now go to Adapty
  analytics from the next published version. **Check that your privacy policy and your App Store
  privacy details and Google Play data safety form cover these answers before you publish.**"*).
  When the user asks to collect answers and it is already on, say so and give the same line.

## Vocabulary

The union observed across the three exports, with provenance so a later reader can tell an
observed value from an assumed one.

**This list is a floor, not a closed set.** It is what three flows happened to use, and the
Flow Builder ships more elements than these — see
[Elements](https://adapty.io/docs/builder-elements.md). An unrecognized `type` is
**preserved verbatim**: never reject it, never normalize it to something on this list, and
never treat its absence here as evidence the file is invalid.

| Field | Values | Provenance |
| :--- | :--- | :--- |
| element `type` (on screens) | `stack`, `text`, `icon`, `image`, `product`, `selectable`, `text-input`, `timer` | `stack`, `text`, `icon` in all three; `image` in `quiz` + `timer`; `product` in `quiz` + `comparison`; `selectable` and `text-input` in `quiz` only; `timer` in `timer` only |
| element `type` (in `components`) | `progress-bar`, `progress-bar-segment`, `progress-bar-loader` | `progress-bar` and `progress-bar-loader` in `quiz` + `timer`; `progress-bar-segment` in `quiz` only. All three observed *only* inside `components`, never directly on a screen |
| element `type` (**not in these exports**, present in the transformer's front-format fixtures) | `divider`; the tabs family `tabs`, `tab-bar`, `tab-item`, `tab-content-wrapper`, `tab-content`; the input family `email-input`, `password-input`, `number-input`, `phone-input`, `date-picker`, `time-picker`, `date-time-picker` | Absence from the three exports is absence of coverage, not evidence a type is invalid. These are real front-format inputs. `tabs` is a **composite**, not one element — see the request map below |
| action `type` | **17 types.** In these exports: `navigate`, `conditional`, `purchase`, `closeFlow`, `nothing`. Also valid, and none of them appear here: `navigateBack`, `navigateNext`, `restorePurchases`, `setVariable`, `openUrl`, `alert`, `custom`, `showElement`, `hideElement`, `selectProduct`, `requestPermission`, `startLoader` | `closeFlow` in all three; `navigate` in `quiz` + `timer`; `purchase` in `quiz` + `comparison`; `conditional` and `nothing` in `quiz` only. `nothing` appears only as a `conditional` case value, never as a top-level action. The other nine come from the builder transformer's front-format fixtures, and `selectProduct`, `requestPermission` and `startLoader` from the schema — and `navigateBack`/`navigateNext` are the **two most common actions there**, more common than `navigate` itself, so a Next button does not need a named destination. Payload shapes below |
| action payloads | `navigate` → `{screen, transition?}` ([how the screen arrives](patterns.md#a-screen-transition)) · `restorePurchases` → no payload, or `{onResult}` ([trap 16](#16-a-purchase-or-restore-leads-on-only-through-onresult--a-navigate-beside-it-leaves-at-the-tap)) · `navigateBack` / `navigateNext` / `closeFlow` / `nothing` → **no payload** · `openUrl` → `{url, external?}` · `alert` → `{title, message}` · `custom` → `{id, arguments?}` (the "Action ID" whose absence is a publish blocker; `arguments`: [trap 25](#25-a-value-only-the-app-knows-is-an-app-set-variable)) · `showElement` / `hideElement` → `{elements: ["<element id>", …]}`, a **list** even for one element (`fk.show_elements()` / `fk.hide_elements()`) · `setVariable` → an array of `{type: "assign", left, right}` · `purchase` → `{product, type?, onResult?}`, see below and trap 16 · `requestPermission` → `{permission, onResult?: {granted?, denied?, response?}}` ([trap 28](#28-a-permission-request-leads-on-through-onresult--and-only-the-app-can-answer-it)) · `startLoader` → `{elements: [loaderId]}`, loaders on the same screen with `autostart: false` | Observed in the transformer's front fixtures. `purchase` is the one with two product forms — see the next row. The `elements` list is the schema's shape and the builder template's (`component-catalog.json`); `validate` also passes a singular `{element}`, and some builder-saved configs carry it — keep it in a config you read, never author it |
| `purchase` `payload.product` | `{"type": "var", "variableId": "<groupId>.selectedProduct"}` when the screen has a product group, **or** `{"type": "const", "value": {"id": "<productUUID>", "offerId"?}}` when it does not | The `const` form is what a paywall with a single implied plan uses — one CTA, no product cards; its product still needs a `_meta.screens` entry ([products.md](products.md#a-purchase-can-bind-a-product-with-no-product-element)). Do not add an empty product group to satisfy the `var` form. A `payload.type` of `"native"` also appears alongside `product`; it is optional in practice |
| interaction `trigger` | `tap` | the only trigger in all three. The schema also has `screen-appear` (On Appear: [patterns.md](patterns.md#on-appear-a-screen-that-moves-on-by-itself-an-element-that-appears-later)), `change`, `scroll-bottom`, `playback-finished` (a `video` element only, run at the end of each pass: `video(on_finished=...)`; a video fill has no trigger), `submit`, `timer-end`, `progress-finished` (a `loader` only, the builder's On Load Complete: [patterns.md](patterns.md#a-progress-bar-that-moves-the-flow-on-counts-up-or-plays-in-turn)) and `app-value` (On app value, with `variableId`: [trap 25](#25-a-value-only-the-app-knows-is-an-app-set-variable)) |
| `conditional` `payload.type` | `switch` | `quiz` only. `cases` is an array of `[predicate, {type: "const", value: [actions]}]` pairs, plus a `default` in the same value shape. Actions nested inside a case carry `"id": ""`, not an `act_` id — including the `navigate` that a screen deletion has to repair, which is why a dangling target can sit two levels down inside a `default` branch |
| predicate operators | `&&` (grouping), `==` (comparison) | `quiz` only. These are the two this corpus happens to use, **not** the vocabulary — there are 18 expression types and one of them (`assign`) is refused as a condition. See trap 14b |
| `width` / `height` `type` | `fill`, `hug`, `fixed`, `auto` | first three in all; `auto` in `timer` only |
| `position.type` | `relative`, `absolute`, `fixed` | first two in all; `fixed` in `timer` only; `relative` on 234 of 246 elements. `type` is the only guaranteed key — offset keys (`top`, `right`, `bottom`, `left`) are added as needed, and **which** offsets a non-`relative` element needs is a constraint, not a style choice: see trap 9 |
| `fill` container | **object OR array.** The three exports carry `fill: {…}`; a current working config carries `fill: [{…}]` — an array of fill layers — on both screen `props.fill` and element `props.fill`. Read which form the input uses and keep it; do not convert between them |
| `fill.type` | `color`, `gradient`, `image` | `color` in all; `image` in `quiz` + `timer`; `gradient` in `quiz` only |
| block node `type` | `paragraph` | the only block type the transformer reads: a new line is a new paragraph |
| inline node `type` | `text`, `variable`, `token` | the only three a paragraph may hold: any other node (a hard line break too) is refused. `text` in all; `variable` in `quiz`; `token` in `timer` |
| `token` names | `timer_days`, `timer_hours`, `timer_total_hours`, `timer_minutes`, `timer_seconds` | `timer` only; `timer_hours` wraps at 24, `timer_total_hours` does not (`72` for 3 days). See [Countdown timer](https://adapty.io/docs/flow-timer.md) |
| `selectableGroups[].type` | `single_choice`, `multi_choice`, `product`, `toggle` | `product` in `quiz` + `comparison`, `single_choice` in `quiz`; `multi_choice` and `toggle` from the transformer's front fixtures. **A tab group is declared `single_choice`, not `tabs`** — verified against a working tabs paywall, which pairs `{"id":"tabs","type":"single_choice"}` with a separate `{"id":"products","type":"product"}` on the same screen. `tabs` appears as a string constant in the transformer source but is **not** what a working config uses; emitting it produced a config the API accepted and the builder could not open. The group type, not the element type, is what makes a control a toggle or a multi-select: `toggle-selection` is a bare `stack` in a `{"type":"toggle"}` group. See [Selectable elements and groups](https://adapty.io/docs/flow-selectable-elements.md) |
| element `states[].id` | `selected`, `focused`, `invalid`, `disabled`, all with `"type": "system"` | 10 state entries in the corpus. `selected` on all 6 selectable-group members — `quiz`'s 3 `selectable`s and **all 3** `product` elements (2 in `quiz`, 1 in `comparison`); `disabled` twice, on `quiz`'s `text-input` **and** on one of its `selectable`s; `focused` and `invalid` on the `text-input` only. `states` is not per-`type` — two elements of the same type carry different sets. No `custom` state is in the corpus, but the builder makes them: `{"id": "st_<8 chars>", "type": "custom", "name", "condition"}`, styled under `propsByState.<id>` — see [trap 17b](#17b-a-custom-state-has-a-name-a-condition-and-a-short-list-of-element-types-that-show-it) |
| `icon.type` | `phosphor` | all three, with `viewBox="0 0 256 256"` in `_meta.icons[].raw`. [Common issues](https://adapty.io/docs/flow-common-issues.md) calls the library Tabler Icons; the exports say otherwise and the exports are ground truth here |
| `icon.weight` | `regular`, `fill` | `regular` in all; `fill` in `quiz` + `comparison` |
| typography `weight` | `regular`, `medium`, `semibold`, `bold` | `medium` in `comparison` only |
| `text.props.layout` | `auto-height` | the only value observed |
| `text.props.color` | a colour, or a linear gradient `{type: "gradient", angle, stops}` | the gradient is not in the tracked exports: the published schema's `TextProps.color`, the Flow Builder's text Color picker. `flowkit.text_gradient()`; [Gradient text](#gradient-text-a-texts-color-can-be-a-linear-gradient) |
| `image.props.fade`, `video.props.fade` | `{edge: "top"\|"bottom"\|"left"\|"right", length: 1..100}` | not in the tracked exports: the published schema's `fade` and the Flow Builder's Fade group. `flowkit.media_fade()`; [A media fade](#a-media-fade-an-image-or-a-video-melts-into-what-is-behind-it) |
| `props.rotation` (any element) | degrees; positive turns clockwise | `flowkit.rotate(node, degrees)` |
| inline node `attrs.size` (`text`, `variable`, `token`) | a number above 0, pt; absent = the element's size | not in the tracked exports: the published schema's `RichTextAttributes.size` and the Font size field of the Flow Builder's text formatting menu (empty = the element's size). `Span(size=)`, `Var(size=)`, `flowkit.run_size()`; [trap 2](#2-rich-text-is-two-levels-of-node-and-two-of-the-three-inline-types-carry-no-text) |
| `border.color` | a colour, or a linear gradient `{type: "gradient", angle, stops}` | the gradient is not in the tracked exports: the published schema's `Border.color`, the Flow Builder's Border color picker. `flowkit.border()`; [Gradient border](#gradient-border-a-borders-color-can-be-a-linear-gradient) |
| `text.propsByState.<state>.inlineColors` | `[{from, to}]`, two colours each | not in the tracked exports: the Flow Builder's "Text colors in <state name>" list, read from its source, the transformer's source and the published schema. `flowkit.on_selected(..., inline_colors={...})`; [trap 31](#31-a-states-text-color-does-not-reach-a-word-with-its-own-colour--the-states-inlinecolors-does) |
| `width.max` on a `fill` width (a `stack`) | `{type: "fill", max: N}` | not in the tracked exports: the published schema's `Size` takes `min`/`max`; the transformer writes it as `{min: 0, max: N}`; iOS gives the box the offered width up to N (device-checked), Android hugs its content in that range (SDK source), so it needs a fill-width child. `flowkit.stack(..., max_w=N)`; [patterns.md → A readable column on a tablet](patterns.md#a-readable-column-on-a-tablet-a-capped-fill-width) |
| `layout.adaptive` (a `stack`) | `{condition: [{metric: "available_width", min: 600}], direction}`, `direction` the other one than `layout.direction` | not in the tracked exports: the shape the builder's Adaptive direction checkbox writes, read from the builder's source and the published schema's `$defs.LayoutAdaptive`. `flowkit.stack(..., adaptive=True)`; [trap 29](#29-layoutadaptive-turns-a-gap-stack-from-its-base-props-only-and-as-designed-only-on-a-new-enough-sdk) |
| screen `props.fillRules`, `props.fillTransition` | `[{when, fill}]`; `{type: none\|fade, duration, easing}` | not in the tracked exports: the published schema and the builder's Fill → Conditional. [Trap 30](#30-a-background-that-changes-with-a-condition-is-fillrules-on-the-screen-and-a-tab-compares-its-option-id-not-its-label) |
| `timer.props.behavior` | `start_at_every_appear` | `timer` only. The schema also has `start_at_first_appear`, `start_at_first_appear_persisted`, `until_date` (counts down to `props.endDate` `{date, time, timeZone}` and ignores `duration`: [patterns.md](patterns.md#a-countdown)) and `developer_defined` (Flow Builder's "Developer defined": the app sets the end date through the SDK, keyed by the Timer ID, which is the timer's `customId`; `duration` is ignored. The publish refuses it with an empty Timer ID, `missing_timer_id`, or one with a line break, an internal timer prefix or another timer's element id, `invalid_timer_id`) |
| `custom-element.props.fixedValues` | a list of `{id, name, valueType, value, includeInLocalizations?}`; `valueType` `text`, `number`, `boolean` or `image`; `value` a finite number, a boolean, or for `text` and `image` a `{"_lid"}` ref to a `rich-string` or `image` entry of its own; `includeInLocalizations` (off when absent) on `text` and `image` only | not in the tracked exports: the builder's published schema. `flowkit.data_field()` and `custom_element(fixed_values=...)`; [custom-elements.md](custom-elements.md#data-what-the-flow-passes-and-what-the-view-sends-back) |
| `custom-element.props.variableRows` | a list of `{id, fieldName, variableId, direction}`; `direction` `toView` (field = variable), `toVariable` (variable = field) or `both` (field <-> variable); the variable a String, Number or Boolean, app-set for `toVariable` and `both`; a `toView` row can also name an Element, Product or System variable by its dotted id, each with the type the view reads | not in the tracked exports: the builder's published schema. `flowkit.data_row()` and `custom_element(variable_rows=...)`; [custom-elements.md](custom-elements.md#data-what-the-flow-passes-and-what-the-view-sends-back) |
| locale `id` | `en` | the only locale in all three; `localization.locales[].id`, and the key of every catalog `values` map. For how locales are added in the builder, see [Add locale](https://adapty.io/docs/add-paywall-locale-in-adapty-paywall-builder.md) |

### From what the user asks for to what the JSON calls it

The table above answers "what is this key". This one answers the question a transform
actually starts from — **the user named a thing; what do I build?** The two vocabularies do
not match, and four of these have no element of their own at all. Getting this wrong is not a
style error: you will search for an element type that does not exist, or invent one.

| The user says | What it is in the JSON |
| :--- | :--- |
| a button | **No `button` element exists.** A `stack` (or `selectable`/`product`) carrying `interactions: [{trigger: "tap", actions: [...]}]`. Every button in every export is this. |
| a toggle, a switch | **No `toggle` element exists.** Any element with a `groupId` whose `selectableGroups` entry is `{"type": "toggle"}`, styled via `propsByState.selected`. |
| pick one / pick several | The same shape with group `type` `single_choice` or `multi_choice`. The element type does not change; the group type does. |
| an option's Title (the text of `<groupId>.selectedOptionTitle`) | `selectable` `props.customTitle`, plain text in every language: `selectable(..., custom_title='Rock')`. An option with none gives an empty title. |
| chips, tags, a wrapping row of options | Several horizontal `stack` rows, split by hand: **a stack cannot wrap** yet — [patterns.md](patterns.md#layout-discipline-the-support-channel-keeps-re-learning). |
| a giant word cut by the screen edges, a poster headline wider than the phone | An absolute `text` anchored past both screen edges with `align: center`, one per line, in a fixed-height block: [Lettering wider than the screen](#lettering-wider-than-the-screen). |
| a plan picker, plan cards | `product` elements sharing a `groupId` whose group is `{"type": "product"}`, one with `default: true`. Prices come from variables — see [`products.md`](products.md). **Cards the user taps — not a segment bar.** A row of segments where one is highlighted is tabs, even when the segments are plans (next row). |
| one plan shown as plain copy — a name, a price, a period, a trial line, no card | **Still a product.** One `product` element wrapping that text block, `default: true`, in a one-member `product` group, with no `propsByState.selected`. Never an empty or hidden `product` beside loose copy: the builder draws it as a 1x1 box that breaks the layout. See [`patterns.md`](patterns.md), "A single-plan screen". |
| radio buttons, a selected state | Not an element. `states: [{"id": "selected", "type": "system"}]` plus a `propsByState.selected` block. Style the same element twice; do not add a second one to hide. |
| tabs, a segmented control, a segment bar of plans or periods (`Monthly \| Yearly`) | **Always this composite, even when every segment is a plan** — never `product` elements styled as segments, which works on a device and so is never flagged. Each plan goes inside its own panel: [`patterns.md`](patterns.md), "Tabs that switch plans". A **five-element composite**: `tabs` → `tab-bar` → `tab-item`(s), and `tabs` → `tab-content-wrapper` → `tab-content`(s). Each `tab-item` carries `groupId` + `default`, and the group is `type` **`single_choice`** — there is no `tabs` group type, and authoring one yields a config the builder cannot open (trap 10). |
| content that should not stretch across an iPad or a tablet, a readable column in the middle, the phone as it is | `flowkit.stack(..., max_w=N)`: `width: {type: "fill", max: N}` on the column, a centring parent, a fill-width child: [patterns.md → A readable column on a tablet](patterns.md#a-readable-column-on-a-tablet-a-capped-fill-width). One layout. |
| cards or columns side by side on an iPad or a tablet, a different layout on a wide screen or a turned phone | `flowkit.stack(..., adaptive=True)` on the one stack whose children should stand side by side, with `direction` as the phone layout: [trap 29](#29-layoutadaptive-turns-a-gap-stack-from-its-base-props-only-and-as-designed-only-on-a-new-enough-sdk). It lays out as designed only on a new enough SDK, which the trap says how to find. |
| a countdown | A `timer` element with `duration`/`behavior`, plus rich-text `token` nodes (`timer_minutes`, `timer_seconds`) in a child `text`. A countdown of a day or more as `72:00:00`: `timer_total_hours` in place of `timer_days` + `timer_hours`. |
| a countdown to a date — a sale that ends on a set day, "ends Sunday at midnight" | The same `timer` with `behavior: "until_date"` and `endDate: {date: "YYYY-MM-DD", time: "HH:mm", timeZone}`; `timeZone` is an IANA name, `UTC`, or `"local"` for each device's own clock. Build it with `flowkit.timer(end_date=flowkit.timer_end_date(...))`: [patterns.md](patterns.md#a-countdown). |
| a loading screen, a spinner | Fill the **`loader-spinner-label` catalog component** — it is the canonical source and its wiring is already correct. The primitives are `spinner` (a rotating icon; `props.icon.type` must be `"custom"`, or the publish gate 422s), `loader` (fills to 100%: the next row), and the screen's On Appear `navigate` with a transition `delay` that moves the flow on ([patterns.md](patterns.md#on-appear-a-screen-that-moves-on-by-itself-an-element-that-appears-later)). The `spinner` is **preview-blind in some layouts** — never hand-roll it from a static `icon` to satisfy a screenshot; keep the real element and verify on device ([`patterns.md`](patterns.md)). |
| a progress indicator that fills, a ring, a bar, a percentage that counts up, an "analyzing your answers" or "building your plan" screen | A `loader`, built with `flowkit.loader(variant)`: **`'radial'` for a ring or anything round, `'linear'` for a bar.** Neither is the default: a loader without `variant` and the catalog's `loader-loader` template are both a bar, so when the words name no shape, pick the one the screen's design calls for, and the reply names it and offers the other (its shape, not words to copy: *"You didn't name a shape, so I used a <ring or bar>; <the other> is a one-line switch."*). `show_percentage=True` writes the percentage inside it; `on_finished=[navigate(...)]` moves the flow on when it is full; `start_loader()` makes several fill in turn: [patterns.md](patterns.md#a-progress-bar-that-moves-the-flow-on-counts-up-or-plays-in-turn). A spinner turns forever and shows no percentage: the row above. |
| a timeline, a trial timeline, a list of steps | The catalog's `list-timeline` template (`flowkit.from_catalog()`): one icon + title + description row per step, all in flow. Connect the steps with a 2pt absolute line between icons, never a wide track — see [patterns.md](patterns.md#a-connected-timeline-where-a-rail-must-reach-the-next-chip). |
| a progress bar, step dots | A `components` entry (`progress-bar` → `progress-bar-segment` → `progress-bar-loader`), built with `config(components=flowkit.progress_bar(track_color_id=…, color_id=…))` and switched on per screen with `screen(..., progress_bar='pb_progress')`, which writes `props.progressBar: {enabled, segment}` and the `{"id": "pb_…", "type": "global"}` reference: [patterns.md](patterns.md#a-progress-bar). **Never** fake it with a static `stack` bar or a row of decorative step/segment `stack`s — a lookalike neither advances nor tracks the flow (trap 5), the same mistake as the fake carousel/footer. |
| a divider, a rule | A `divider` element exists. Both real exports instead use a `stack` with `height: {type: "fixed", value: 1}` and a `fill` — either is valid; prefer whichever the input already uses. |
| a calculated number or date — a BMI, a score, a price per day, "8 weeks from today", the trial's end, an age threshold | A `formula` variable shown through a rich-text `variable` node, and compared in conditions with `<` / `>`: trap 27. `flowkit.formula()` |
| a weight, height or age question, a number wheel, "pick a number" | A `wheel-range-picker` (`flowkit.number_picker()`): [A number wheel](#a-number-wheel-wheel-range-picker). |
| collect the quiz answers, see the answers in Adapty analytics or in the answers report, stop collecting one question | The flow root's `analytics.collectAnswers` and a question's `analytics.track` / `title`, only on the user's own ask: [Quiz answers in Adapty analytics](#quiz-answers-in-adapty-analytics-analyticscollectanswers). The answers reaching the app is a different thing that needs no switch: [7b](#7b-the-id-analytics-sees-is-customid-and-leaving-it-blank-is-silent). |
| a stepper, a counter, − and + buttons around a number | The same `wheel-range-picker` with `display: "stepper"` (`flowkit.number_picker(display='stepper')`): [A number wheel](#a-number-wheel-wheel-range-picker), "Stepper". Never two buttons with Set variable actions: a number variable sends no answer to the app. |
| a text field, email, phone, a date picker | `text-input`, or one of `email-input`, `password-input`, `number-input`, `phone-input`, `date-picker`, `time-picker`, `date-time-picker`. Its `customId` becomes the variable `<customId>.value`. A date or time picker has no default: the wheel opens on today (within its min and max), but the answer stays empty and nothing is reported until the user moves it, so a formula or condition on it needs the empty case. **An input has no text colour**: no such prop on any input, on `font` or on a `theme.typography` entry, and none in any export (only `clearButtonColor` and `passwordIconColor` exist). The renderer picks it: the preview draws the placeholder in a fixed 38% black whatever the fill, and on a device typed text on a dark fill could not be seen in light mode, in dark mode, or with the screen's `statusBarTheme` set to dark: it is drawn dark whatever you set. So a dark field is never readable; keep the field's fill light and carry a dark design in the screen and the border. `font` is optional (the builder's own input templates carry none); a `font.preset` must be a `theme.typography` id of this file, or `validate` refuses it (trap 3). |
| a price | Never literal text. A rich-text `variable` node — see invariant 5 for the two forms. |
| a headline, a word or a price in a gradient, gradient text, letters filled with a gradient | The `text`'s own `color` as a linear gradient, `flowkit.text(..., gradient=flowkit.text_gradient(...))`, never an image of the words. It paints the whole element, so an accent word is its own `text`: [Gradient text](#gradient-text-a-texts-color-can-be-a-linear-gradient). |
| a photo or a video that fades into the background, a hero that melts into the page, a soft edge on an image | The element's own `fade`: `flowkit.image(..., fade=flowkit.media_fade('bottom', 40))`, or `video(..., fade=...)`, never a gradient baked into the file or an overlay stack: [A media fade](#a-media-fade-an-image-or-a-video-melts-into-what-is-behind-it). SDK 4.4+; an image in a `fill` fades with a gradient layer instead. |
| a coloured word that changes with the selection — "Save 50%" turns white on the selected card, the accent word follows the selected look | The text's state carries `inlineColors` beside its `color`: `flowkit.on_selected(text_node, color=..., inline_colors={"<span colour>": "<colour while selected>"})`. A state's `color` alone leaves a word with its own colour as it was: [trap 31](#31-a-states-text-color-does-not-reach-a-word-with-its-own-colour--the-states-inlinecolors-does). |
| text that fits its box, a smaller font for a long translation, "it's cut off in German", a smaller size in one language only, list rows uneven after a translation | After shortening the string: `props.autoShrink: true` on that `text`, inside a line limit or a fixed height, or, for rows that must stay alike (a list, plan cards), one `attrs.size` on every run of those rows in that locale only (`flowkit.run_size()`): [Text that must fit](#text-that-must-fit-autoshrink). Never a smaller `font.size`, which shrinks every locale. |
| the user's name, their coin balance, streak, level, days left, current plan, "something the app knows" | An **app-set variable**: a `variables[]` entry with `appSet: true` whose `name` the app's code sends (`flowkit.app_value()`), shown by a rich-text `variable` node and read by logic like any variable. It needs app code — [trap 25](#25-a-value-only-the-app-knows-is-an-app-set-variable). |
| show something only where the app's Adapty SDK supports it, a fallback for older app versions | A condition on `sdk.version`: the element under `flowkit.sdk_version_at_least('4.4')`, the fallback under `sdk_version_below('4.4')`: [Older and newer SDKs](#older-and-newer-sdks-sdkversion). |
| set what the Flow Builder preview shows ("show $9.99 in the builder", "preview the yearly plan with its trial", "preview as Anna", "preview an older SDK") | `previewValues`, only on the user's word: `flowkit.set_preview_values(doc, {...})`, keys from [Preview values](#preview-values-previewvalues), all three payment flags for a product. Say it shows on the builder canvas unmarked and never on a device, the phone preview included (an app-set value shows its Initial value there). Region, language and platform follow the builder's Preview settings. |
| show, hide or route by the phone's region or language ("miles in the US", "German speakers see the German offer") | A condition on `system.region` or `system.language`: `flowkit.when(flowkit.region_is([...]))` or `language_is(...)`, the fallback on the negated or default branch: [Device region and language](#device-region-and-language-systemregion-systemlanguage). It reads the phone's settings, not the store country or where the user is; for those, the row below. |
| show, hide or skip something based on what the app knows (VIP status, a permission already granted, the store or IP country) | A condition on an **app-set variable** (trap 25). It reads the value the app sends (SDK 4.4+); an older SDK uses the Initial value. On SDK 4.8+ a start value is there from the first frame, so a condition on the screen the flow opens on reads it too. The screen a flow opens on always shows: on it, use an On app value route, not an On Appear condition. To skip the screens a user has already seen, the app opens the flow on a later screen by its name (the next row). |
| open the flow on a later screen, resume an onboarding, know which screen the user reached | The screen name (`caption`, `flowkit.screen(..., caption='Plans')`): the app passes it to open the flow on that screen. For the app to learn which screen shows, offer both: its flow analytics callback saves `screen_name` from the last `flow_screen_showed`, with no flow change (the `adapty-integration` skill writes it), or `screenShownAction: true` on the flow root (`flowkit.config(screen_shown_action=True)`), only on the user's choice: the flow then sends the custom action `adapty_screen_shown` with the name on each screen show, and the app must handle it. Give each screen a short name for what it does and keep it after the publish ([The envelope](#the-envelope), the `screens` row). |
| move on when the app answers: the account is created, the sign-in failed, the server replied | An **On app value** route on the waiting screen: `flowkit.on_app_value(var, conditional_action([...]))` in `screen(..., on_app_value=[...])`, one case per answer (trap 25). `config()` refuses a screen that moves on only this way: give it a button or a timer too, for an app that never answers, and enter it under the SDK 4.4 branch of trap 25. |
| send what the user typed or chose to the app (register with an email, save a goal) | A `custom` action with `arguments`: `fk.custom_action('register', arguments={'email': fk.ref('email.value')})` (trap 25). |
| ask for a permission: push notifications, location, camera, tracking (a screen with an "Enable" or "Continue" button) | A `requestPermission` action on the button (`fk.request_permission(permission=...)`), and the app answers it: [trap 28](#28-a-permission-request-leads-on-through-onresult--and-only-the-app-can-answer-it). A screen per answer goes in `granted` and `denied`, with `response` as the way on for every other answer. |
| a thank-you or welcome screen once they subscribe, more onboarding after the paywall, an upsell after a purchase, "my paywall has to be the last screen" | `onResult.success` on the `purchase`: [patterns.md](patterns.md#what-the-user-sees-after-they-buy). Never a `navigate` beside the purchase (trap 16). |
| a different screen when they cancel the payment, it fails or it waits for approval; a screen after a restore | `onResult.userCanceled`, `fail` or `pending` on the `purchase`, `success` or `fail` on the `restorePurchases`: [patterns.md](patterns.md#what-the-user-sees-after-they-buy). |
| how a screen arrives — slides up, fades in, no animation | `payload.transition` on the `navigate`: [patterns.md](patterns.md#a-screen-transition). Not a `bottom-sheet` or a `sliding-sheet`, which are parts of one screen. |
| a screen that moves on by itself after a few seconds — a splash, a "building your plan" screen | An On Appear (`trigger: "screen-appear"`) `navigate` whose transition `delay` is the wait, up to 5000 ms: [patterns.md](patterns.md#on-appear-a-screen-that-moves-on-by-itself-an-element-that-appears-later). Over 5 s, a `timer` with its digits inside it. When the screen has a `loader` (a bar or a ring), `flowkit.loader(..., on_finished=[navigate(...)])` instead: it waits for the loader, with no 5 s cap. |
| an element that fades, rises or pops in — by itself, or on a tap | A `showElement` (or `hideElement`) with `payload.animation`: `fade`, `rise` or `pop`, with `duration`, `delay` and `easing`. By itself means On Appear, the element starting `visibility: hidden`, so the editor draws the screen without it: an accent, never the screen's content ([patterns.md](patterns.md#on-appear-a-screen-that-moves-on-by-itself-an-element-that-appears-later)). An element's own `animation` prop is a loop, not an entrance (next row). A motion none of these makes is a `video` element (a GIF does not upload, and an animated WebP plays one frame). |
| a gradient border or outline round a card, a plan or a button | The element's own `border.color` as a linear gradient, `flowkit.border(flowkit.gradient(...), <width>)` or `border=flowkit.gradient(...)` on a stack, never an image frame: [Gradient border](#gradient-border-a-borders-color-can-be-a-linear-gradient). |
| a button that pulses, ripples, glows, shakes, bounces, flashes or shimmers to draw the eye | The element's own `props.animation`, one per element, looping from the screen's appearance: `pulse`, `wave-fill`, `wave-outline`, `glow`, `shake`, `wiggle`, `bounce`, `breathe`, `color-shift`, `border-flash`, `shimmer`. `fk.animate(node, fk.loop_animation(kind))`; waves need a fixed width and height: [patterns.md](patterns.md#an-element-that-keeps-moving-pulse-waves-and-effects). |
| a Lottie or Rive animation that follows the user, a map, a chart of the user's data, a camera preview, "a view from my app" | A **`custom-element`**: a fixed-height box with `customType` and `customElementId` that the app fills with its own native view; its hierarchy children are the fallback. No interactions. [custom-elements.md](custom-elements.md) and its templates. An animation that plays the same for everyone is an `image` or a `video` instead |
| pass a text, a number, an image or a flow variable to the app's view; a native picker or slider whose value the flow uses | The `custom-element`'s Data: `fixedValues` for values set in the flow, and one `variableRows` row per field-to-variable link. Use `toView` to pass a variable (also an input's value, a choice, a toggle, a field of the selected product or the platform, region or language), `toVariable` to receive a value into an app-set variable, or `both`. Two message keys can write one variable. [custom-elements.md](custom-elements.md#data-what-the-flow-passes-and-what-the-view-sends-back) |
| a close button, "dismiss" | A tappable `stack` whose action is `{"type": "closeFlow"}` (no payload). |
| something that appears after a few seconds — a close button, a skip link | The element starts `visibility: hidden`, and On Appear shows it with `payload.animation` carrying the `delay` (a `fade`; `none` with a delay fails the publish check): [patterns.md](patterns.md#on-appear-a-screen-that-moves-on-by-itself-an-element-that-appears-later). **Not** the `animation` field's `showAfterDelay`: that delays the element's own loop, and the element shows at once. |
| a hero image the content slides up over, an overlay hero, a panel over a background | A **`sliding-sheet`** at the screen root holding the content, with the hero as the screen `fill` or as a root sibling of the sheet (the cover band). **Not a `bottom-sheet`**: that one is a hidden modal an action opens. See [`patterns.md`](patterns.md). |
| a photo or hero that runs to the top edge, behind the clock; a full-bleed top image | The screen keeps `safeArea: true`, and the hero, as the screen's first in-flow element, takes `position: {"type": "relative", "ignoreSafeArea": true}` (`flowkit.relative(bleed=True)`). **Never turn the screen's `safeArea` off for it**: see [patterns.md](patterns.md#a-hero-that-runs-to-the-top-edge-ignoresafearea-on-the-first-element). |
| an image, a background | An `image` element for content; `props.fill` with `{"type": "image"}` for a screen or element background. **Different shapes** — see trap 1. |
| a video background, a clip playing behind the whole screen | A `video` layer in the screen's `props.fill`: `flowkit.video_fill(<record>)` from `flows media upload-video --json` ([`media.md`](media.md#uploading-a-video)). Not a `video` element positioned `absolute` or `fixed`, which takes the taps (trap 9), nor an in-flow one, which scrolls with the content. |
| a background that changes with the selected tab, plan, quiz answer or a variable, "a different photo when Yearly is selected", with a fade | Screen `props.fillRules` (ordered `{when, fill}`, first true wins) and `props.fillTransition`, with `fill` kept as the Otherwise: [trap 30](#30-a-background-that-changes-with-a-condition-is-fillrules-on-the-screen-and-a-tab-compares-its-option-id-not-its-label). A tab compares its option ID (`flowkit.option_ids()`), never its label. Not a stack of full-screen images under conditional visibility. |
| a background or card that changes with dark mode — a gradient in one, an image or a scrimmed photo in the other | A **layered color style** (trap 26): the layers go in `theme.colors[].light` / `.dark`, and the fill holds one `color-style` reference to it. `flowkit.config(colors=...)` takes the stack. Keep the text on it bound to a single-colour style — text on a style with no solid layer draws transparent. |
| an image or a video that changes with dark mode — a logo, an illustration, a hero | The element's own dark file: `imageDark` beside `image`, `videoDark` beside `video`, both catalog refs keyed by locale. `flowkit.image(url, dark=...)` emits it; upload both files. See [`media.md`](media.md). |
| a video, a looping banner | A `video` element (`loop`, `objectFit`). Given a clip file, upload it with `flows media upload-video` and bind it: `flowkit.video(fixed_h=…, source=<record>)` ([`media.md`](media.md#uploading-a-video)). With no file, or a CLI with no `upload-video`, leave `customMediaID`/`video` unset: it renders a styled **"Upload Video"** placeholder and publishes clean; tell the user in words to upload it in the builder. Either way give it a **fixed** height (a `hug` one draws an arbitrary 256pt unset) plus the radius and margins of the design around it. `flowkit.video()`, or the catalog's `video-hero` / `video-card`. **Never** fake it with a `stack` + Play icon — trap 5. |
| a carousel, reviews/testimonials, a slider, swipeable cards, cards with dots | A `carousel` element, one child `stack` per slide. It is swipeable and **renders its own indicator dots** from `props.dots` (`{size, color, activeColor, gap}`) — you never build the dots by hand; `fk.carousel(..., dots=False)` leaves them out, and an active dot wider than the rest (a pill) is not available yet. Fixed geometry only (`slideWidth`/`slideHeight`/`height`; `hug` is dropped on device). Optional `startSlide` (string: the id of one direct child) opens the carousel on that slide. No action pages a carousel yet: a "Next" button cannot move it, only a swipe or autoplay does, so pages that each need their own button are separate screens joined by `navigate`. With a start slide configured, returning to the screen in the same flow session keeps the last slide seen. Supported from iOS SDK 4.2.0, and Android, Flutter, React Native and Capacitor SDK 4.3.0; set it with `flowkit.carousel(..., start_slide=N)`, where N is the 1-based "Slide N". Autoplay is `scrollAnimation`: `flowkit.carousel(..., autoplay=3000)`. **Never** fake it with a static card plus decorative dot `stack`s — that ships one frozen slide and dots that do nothing, the same lookalike mistake as the fake footer/spinner/video (trap 5). If the seed flow has one, copy it; otherwise take `component-catalog.json`'s filled **`reviews-carousel`** template, never the single-card `ue-review` — [`patterns.md`](patterns.md). |

Two rules that follow from the whole table: **the user's noun is rarely the element `type`**,
so resolve the request through this map before searching the file — and when a request maps to
something absent from the input, say so rather than substituting the nearest type you can see.

Full flow-docs index, for any page not linked above:
`https://adapty.io/docs/flows-llms.txt`. Do not assemble a docs URL from a topic name — open
only URLs written here or listed in that index.
