# `flows config validate` — what it is, what it catches, what it lets through

`flows config validate` is in stable `adapty`, and its endpoint is **live in production**.
Everything below holds against production on real flows.

Read this file when `validate` says no and you need to know what the message means, or when you are
about to claim something is publishable.

## Why it is worth a loop

What it is — the publish gate's own transform service, free, and needing no baseline (two v9
fixtures validate clean) — is [SKILL.md phase 3](../SKILL.md#3-check-the-shape-then-clear-the-publish-gate).
Not a local linter and not the JSON Schema: its refusals come back in the transform service's own
wording, and they are the refusals that would otherwise arrive as an HTTP 422 at publish time, or
as a 422 the first time someone opens the flow on a device.

## Stages: each lists all of its problems, and hides the ones after it

**`validate` lists every problem of the stage that fails, and none from the stages after it.**
The transform runs in stages, and a stage that finds errors stops the run there. A config with a
hierarchy id missing from the map, on two screens, and a `groupId` naming no group returns all of
them in one answer. Seven action problems come in the same answer as the element errors: a
`navigate` to a screen that is gone, an action type the transform does not know, a malformed screen
transition, a loader start with no target, an app value naming a variable the flow lacks or used
inside a component, and a scroll-to-bottom trigger it does not support. Every other action problem
(an undeclared variable, for one) waits until the element errors are fixed.

Two consequences, and both are easy to get wrong:

- **A clean list after a fix is not a clean config.** Fixing one stage can surface the next.
- **The only clean result is `valid: true`.** Loop: fix, re-run on the bytes you will actually
  write, repeat until `valid: true`.

Walk the [Verify](../SKILL.md#verify) list yourself *before* the first run: it is local, and it
names the defects of the later stages too, which `validate` holds back until the earlier ones
pass.

## An earlier stage hides the products

Product declarations are checked after the element structure, so a broken structure hides them:
on a paywall whose three products are undeclared, `validate` lists all three; add a hierarchy id
missing from the map and a tab with a different `groupId`, and it lists those two and no product.
A `navigate` to a screen that is gone comes in the same answer as the product errors. Three product shapes are ordinary states of a flow being authored rather than
mistakes — a card with no product chosen, a product bound but not yet in `_meta.screens`, and a
product bought by a `const` purchase — and `verify-config.py` names them and the later-stage
defects in one local pass.

## Reading the output

Always use `--json`. Three shapes come back:

```jsonc
{"valid": true,  "issues": [], "warnings": [{"severity": "warning", "code": "…",   // exit 0
                                             "path": "screens[…]…", "message": "…"}]}
{"valid": false, "issues": [{"severity": "error", "code": "…",                     // exit 1
                             "path": "screens[…]…", "message": "…"}], "warnings": []}
{"error": {"statusCode": 404, "message": "Flow does not exist."}}                  // exit 1 — no `valid` field
```

**A refusal's `issues` mix warnings in with the errors**, often dozens of
`… is not supported by the SDK transformer and will be ignored` ahead of the error that refused
the flow. Read the entries whose `severity` is `error` for why it is not publishable; the
warnings are properties the device will drop, and on `valid: true` they come in `warnings`.

**Exit 1 means "not publishable" *or* "the call failed", and only the JSON separates them.** A
missing or wrong flow id, an expired token and a genuinely broken config all exit 1. Gate on the
presence of `valid`, then on its value — an agent gating on the exit code alone reports a good
config as broken and a failed call as a defect.

**`http_502` is a failed call, never a verdict on the config.** Validating many flows in parallel
returns it for most of them. Validate one flow at a time, and on a 502 retry that one call once.
`gates.sh` enforces both: a second run waits for the first one's `validate` (it prints
`waiting:`), and it retries a gateway error once.

Each entry carries its `code` and `path`; the path names the element, as in
`screens["scr_x"].elements.map["el_y"].props.verticalAlign`.

## Schema findings

`validate` checks the config **as you send it** against the Builder's schema of its own
`schemaVersion`, and lists each mismatch in `warnings` (among `issues` on a refusal), code first:

| Code | `path` points at | The message names |
|---|---|---|
| `schema_missing_key` | the object that lacks the key | the key |
| `schema_unknown_key` | the object that holds the key | the key |
| `schema_value_not_allowed` | the value | the value and the allowed values |
| `schema_wrong_type` | the value | the expected and the written type |
| `schema_not_checked` | `/schemaVersion`, or `""` | why nothing was checked: a version newer than the server knows |

- **A finding never refuses the flow.** The flow saves and publishes with it. It says the value is
  outside the Builder's schema, not that the device ignores it: an Open URL `url` written as plain
  text still opens. So never tell the user a finding breaks the screen. What to do with one is
  [SKILL.md phase 3](../SKILL.md#3-check-the-shape-then-clear-the-publish-gate).
- **The path is a JSON Pointer into the config as sent**, a screen by its index
  (`/screens/0/elements/map/el_x/props/objectFit`). Below version 12 it points into the migrated
  copy the server checked. `gates.sh` matches screens by id when it compares with the baseline.
- **The keys the Builder, a migration or the backend write are not findings:** no `status`, the
  root `locales` and `defaultLocale`. Nor are the legacy values the Builder still reads: a `#RGB`
  colour, `theme.fonts` below version 12, `objectFit: "fill"`, `contentMode`.
- **At most 50 entries, errors first;** `total` (in the write's `validation`) is the count before
  the cut, and `schema_findings_not_listed` counts the findings with no place in the config you sent.
- **The write answers the same check** in its `validation` (`valid`, `issues`, `warnings`, `total`,
  `checked`); `checked: false` means the check did not run. `validate` has no such field: a server
  that does not check answers no schema findings, the same as a clean config.

## The three message families

| Message | What it means | How much it tells you |
|---|---|---|
| `<sentence>`, with its `code` and `path` (a publish error prints it as `Unsupported flow input: <sentence> (<path>)`) | A semantic check failed — a reference points at something that is not there | **Actionable.** The path names the exact element, e.g. `screens["scr_x"].elements.map["el_y"].props.groupId` |
| `Generated JSON failed schema validation` | The transform produced output the SDK schema rejects | **Location-free.** You get no field and no index; bisect against your backup |
| `Invalid flow input` | The request body did not parse as a flow at all | **You sent the wrong document** — see the envelope trap below |

## Three traps in the call itself

- **It never validates the stored config.** `--config` or `--config-file` is required —
  `Exactly one of the following must be provided` — and the flow id alone will not do it. So
  there is no way to ask whether what is *already saved* is publishable; you can only ask about a
  document you are holding. To check a live flow, `flows config get`, take `.config`, and pass
  that back in.
- **It takes the bare config, not the envelope**: `Invalid flow input` is the envelope sent by
  mistake ([SKILL.md → The CLI surface](../SKILL.md#the-cli-surface)). Pass `jq '.config'`.
- **The flow must already exist.** The flow id is an existence and ownership check only: any
  config validates against any flow in the app, and an id that does not resolve returns
  `Flow does not exist.` So a config authored for a brand-new flow can only be validated after
  `flows create`.

## What it catches

The messages below are as a publish error prints them; in `validate`'s answer the
`Unsupported flow input:` prefix and the path in brackets are its `path` field instead.

Each row is the defect injected into a real, otherwise-clean config.

| Defect | Message |
|---|---|
| A product used on a screen with no `_meta.screens[<sid>].products` entry | `… .products is missing flowProductId for product "<uuid>" (screens[…].elements.map[…].props.product)` |
| A `const` **purchase** action's product, undeclared | same message, path ending `.purchase.product` |
| `groupId` naming a group the screen does not declare | `Selectable element references unknown group "<gid>" (…props.groupId)` |
| A `navigate` action targeting a screen that is gone | `Navigate action targets unknown screen "<sid>" (…interactions[0].actions[0].payload.screen)` |
| Deleting a screen something still navigates to | same, reported at the surviving caller |
| An id in `hierarchy` with no `elements.map` entry | `Element "<id>" referenced in hierarchy but missing from element map (…)` |
| `localization.defaultLocale` naming no configured locale id | `Default locale "<id>" does not match a configured locale` — match on that prefix, not the path in brackets |
| A pre-catalog document: top-level `locales` / `defaultLocale`, inline localizable values | accepted with a `legacy_localization_format` warning, so `valid: true` does not mean it is converted. `references/verify-config.py` names it, with the way through |
| A font this app does not have, on a typography preset or a text, even when `_meta.fonts` lists it (code `missing_flow_font_meta`) | `Typography preset "<id>" references font id "<id>" missing from flow._meta.fonts`, or `Text element references font id …`. The fix: [invariant 9](flow-schema.md#invariants) |
| An input whose `font.preset` is not a `theme.typography` id | `Unsupported flow input: Input element references unknown typography preset "<preset>" (…props.font.preset)` |
| A malformed hex colour (e.g. `#FFf`) | `Generated JSON failed schema validation` |
| An `icon` used but not declared in `_meta.icons` — **including a `custom` icon whose name is a builtin**, and a `custom` icon carrying a `weight` (a key the schema refuses) that its entry lacks: `regular` passes, `bold` against a `regular` entry is refused | `Unsupported flow input: Icon "<name>" with weight "<w>" is missing from flow._meta.icons (screens[…].props.icon)` |
| A key or value outside the Builder's schema (`fill: "banana"`) | a `schema_*` warning with its path; `valid` stays `true` ([Schema findings](#schema-findings)) |
| `schemaVersion: 999` | `schema_not_checked` at `/schemaVersion` |

That last row surprised a real build and is worth stating on its own: a **`spinner`** whose
`props.icon` is `{"type": "custom", "name": "spinner1"}` — a name lifted straight out of
`component-catalog.json`, i.e. one the builder ships — is still refused until `_meta.icons`
carries an entry for it. On an otherwise-clean 343-element config it is the only issue, and
adding a `{"name": "spinner1", "weight": "regular", "raw": "<svg …>"}`
entry clears it. So the Verify rule "every icon used appears in `_meta.icons` with real `raw`
SVG" has no builtin exemption, and `type: "custom"` does not mean "the runtime already has it".
Note also what the render then does with it: `config preview` draws **its own** arc spinner rather
than the authored `raw` path — the same authored-versus-bundled ambiguity
[patterns.md](patterns.md) records for icon names, so the `raw` you ship is what the device gets
and the preview cannot confirm it.

**`Localized rich-text value has invalid shape` names the element and the locale, not the node.**
A hand-written `variable` node with `variableId` beside `attrs` instead of inside it gives
`Unsupported flow input: Localized rich-text value has invalid shape
(screens["<sid>"].elements.map["<eid>"].props.content.values["<locale>"])`, with or without an
`attrs` key. `verify-config.py` passes that node; the schema check names it as a
`schema_unknown_key` for `variableId` at `/localization/content/<lid>/values/<locale>/<block>/content/<n>`. The node shapes are in
[flow-schema.md](flow-schema.md#2-rich-text-is-two-levels-of-node-and-two-of-the-three-inline-types-carry-no-text).

The first four are the ones that matter most in practice, because they are the ones an ordinary
transform produces: removing a screen strands a `navigate`, moving an element strands a `groupId`,
and authoring a purchase strands a product declaration.

**The declaration is checked for presence and consistency, not for correctness.** A fabricated
`flowProductId` validates clean. What fails is a product with *no* entry. So do not
read a green `validate` as confirming the id: derive it with `flowkit.predeclare()`
([products.md](products.md)).

### A worked example

The sanitized `tests/fixtures/tabs-paywall.json` fails validate: its `const` purchase actions name
three products that no `_meta.screens` block declares, and the answer lists all three. Declaring
them, even with a made-up `flowProductId`, clears them — which is why a green `validate` does not
confirm the id.

This also corrects a narrower claim: a `const` purchase action does bind a product with no
`product` element on screen, but the flow is **not publishable** until that product is declared in
that screen's `_meta.screens[<sid>].products` too.

## What it lets through

A clean `validate` is a floor, not a proof. Every one of these passed with `valid: true`:

| Passes validate | Still caught by |
|---|---|
| A top-level `status` / `id` on a file deliverable | `references/verify-config.py` |
| A ref naming no catalog entry, or an entry of the wrong `kind` | `references/verify-config.py` — the field renders nothing, and the refusal, if any, names the catalog path rather than the element |
| An untranslated field | nothing, by design — it falls back to the default locale; `references/verify-config.py` warns per locale |
| A colour that is not `{type: hex, hex}` or `{type: color-style, colorId}` — a theme entry `{id}` where a reference belongs, or a fill layer `{type: color, color}` in `border.color` or `props.color` (a `text`'s own `color` and a `border.color` may also be a gradient). Publishing drops it, so the device and the Flow Builder draw nothing there, and nothing refuses it | `references/verify-config.py` (an error); `validate` names it too, as a schema finding |
| A `text` whose gradient `color` has no stops, no numeric `angle`, a stop with no `position` or no stop colour it can read: publishing only warns `text_gradient_not_drawn`, and the text draws with no colour of its own ([Gradient text](flow-schema.md#gradient-text-a-texts-color-can-be-a-linear-gradient)). The same gradient in a `border.color` warns `border_gradient_not_drawn`, and the element draws with no border ([Gradient border](flow-schema.md#gradient-border-a-borders-color-can-be-a-linear-gradient)) | `references/verify-config.py` (an error) |
| An `image` or `video` `fade` with an edge other than `top`, `bottom`, `left`, `right`, a `length` outside 1–100 or a key the schema refuses: publishing skips it and the element shows whole ([A media fade](flow-schema.md#a-media-fade-an-image-or-a-video-melts-into-what-is-behind-it)) | `references/verify-config.py` (an error) |
| A rich-text run whose `attrs.size` is not a number above 0 (`0`, negative, a string): publishing refuses it ([trap 2](flow-schema.md#2-rich-text-is-two-levels-of-node-and-two-of-the-three-inline-types-carry-no-text)) | `references/verify-config.py` (an error) and a schema finding from `validate` |
| Text bound to a layered theme colour with no solid layer — it draws fully transparent ([flow-schema.md](flow-schema.md), trap 26) | `references/verify-config.py` (an error) |
| A locale code outside `language[-Script][-REGION]` (casing does not matter): the publish refuses it | `references/verify-config.py` (an error) |
| A malformed `transition` on a `navigate` (a wrong type, a missing `delay`, 5001 ms): the device plays the default push | `references/verify-config.py` (an error) and a schema finding from `validate` |
| A `navigate` or `closeFlow` after a purchase or restore in the same list: the user leaves at the tap, paid or not ([trap 16](flow-schema.md#16-a-purchase-or-restore-leads-on-only-through-onresult--a-navigate-beside-it-leaves-at-the-tap)) | `references/verify-config.py` (a warning, as publish gives) |
| A purchase or restore inside an outcome, outcomes on a web purchase, a result the action never reports: compiled and never run | `references/verify-config.py` (warnings); an `onResult` that is not a map of lists is an error |
| A permission request with no outcome actions, or with `granted` or `denied` and no `response`: the user stays on the screen ([trap 28](flow-schema.md#28-a-permission-request-leads-on-through-onresult--and-only-the-app-can-answer-it)) | `references/verify-config.py` (a warning); a `permission` the action does not know is an error |
| A product id that does not exist in this app | nothing; no price on device and the purchase fails |
| A property the device drops (`verticalAlign` and friends) | `validate` itself, as a `warning` with its path: in `warnings`, or among `issues` on a refusal |

These are the reason the phase-5 device-preview callout stays load-bearing. In particular:

- **The warnings name what the device drops, not what it draws.** A property the transform
  ignores comes back as a `warning` with its path, and the flow still publishes green with that
  property absent on device. An empty list says nothing about what will actually draw: that is
  the preview and a device.
- **Nothing here resolves products against the app's catalog.** This follows from the trap
  already noted above — the flow id is an existence and ownership check only, so `validate`
  reasons about the document in front of it and never asks the account what exists. Against
  production, a paywall binding **three** product ids, every one of which returns
  `adapty_product_does_not_exist`, validates `valid: true, issues: []`. The document is
  perfectly self-consistent — `_meta.screens` declares all three with plausible
  `flowProductId`s — and every price is blank on device with the purchase
  failing. The same property is what lets you validate any config against any flow you own,
  so it is one property with two faces, not a bug. **`valid: true` says nothing about whether
  the products exist.** The authoring path is normally safe because products come from
  `products list`; the exposed path is a flow **grafted from another app**, where the UUIDs
  travel and the products do not (see [snippets.md](snippets.md)). Offers are the same, and
  `gates.sh` given the app id reads both against the app
  ([products.md → Where offer ids come from](products.md#where-offer-ids-come-from)).

- **Publishable is not the same as it published.** A flow sitting in `publication_failed`
  validated clean. Treat `valid: true` as "the transform service has no blocking objection to this
  document", never as "publishing will succeed" and never as "the screen is right".

- **A publish that never settles is not a document problem.** The flow's status moves through
  `publishing` and the transform through `transforming` on the way to `published`. One that stays
  there indefinitely is an infrastructure failure, not a config the user can edit their way out
  of — a very large accumulated config can hang the transform. So **do not start rewriting
  the flow**: say the status is stuck, that the document validated clean, and that this one is for
  Adapty support with the flow id. Rewriting a clean config to chase a stuck job destroys work and
  fixes nothing. A `publication_failed` status is the opposite case and *is* yours: it means the
  transform ran and objected.

- **Read the objection rather than re-deriving it**: the envelope's `transform_error`, as
  [publish.md → Running `flows publish`](publish.md#running-flows-publish) says. Reach for it
  first, because a `publication_failed` flow can validate **clean** (the bullet above) — so
  re-running `validate` on the same bytes is a proxy that can come back green on exactly
  the case you are diagnosing. When the fields are absent, fall back to `validate` and say that is
  what you did.

Say what you checked, in those terms. The gap between "publishable" and "renders correctly" is
[preview.md](preview.md), and neither closes it — only a device does.
