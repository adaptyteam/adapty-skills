# `flows config validate` — what it is, what it catches, what it lets through

`flows config validate` is in stable `adapty`, and its endpoint is **live in production**.
Everything below holds against production on real flows.

Read this file when `validate` says no and you need to know what the message means, or when you are
about to claim something is publishable.

## Why it is worth a loop

What it is — the publish gate's own transform service, free, and needing no baseline (two v9
fixtures validate clean) — is [SKILL.md phase 3](../SKILL.md#3-check-the-shape-then-clear-the-publish-gate).
Not a local linter: its refusals come back in the transform service's own wording, and they are
the refusals that would otherwise arrive as an HTTP 422 at publish time, or as a 422 the first time
someone opens the flow on a device. A service that checks the schema also lists each value outside
the JSON Schema of the flow's version as a warning ([Schema warnings](#schema-warnings)); they
never change `valid`.

## The one rule that changes how you use it

**`validate` reports one stage per run.** The transform service checks a config in ordered
stages and stops at the first stage that finds an error. `issues` lists every error of that
stage and, of the stages after it, at most some action problems (a navigation to a screen that
does not exist, an action type the SDK does not know); the top-level message names only the first
of them.

A config with three independent defects (an undeclared product, a dangling `groupId`,
and a default locale naming no configured locale) can return **one** issue: the earliest stage's.
Adding the third defect changes *which* one surfaces. Fixing it and re-running surfaces the next.

Two consequences, and both are easy to get wrong:

- **One issue in the output is not one defect in the config.** Never report "one problem, fixed".
- **The only clean result is `valid: true`.** An issue list that got shorter proves nothing. Loop:
  fix, re-run on the bytes you will actually write, repeat until `valid: true`.

Because each round trip only buys you one stage, walk the [Verify](../SKILL.md#verify) list
yourself *before* the first run rather than using `validate` as a discovery loop — the list is
cheap and local, and it finds the other four defects while `validate` is still telling you about
the first.

## Unsettled products hide everything else

The stages are ordered and binding comes early, so an unsatisfied product binding fails there and
the later stages are **never reached**. Measured: a config carrying both an unbound card and a
`navigate` to a screen that does not exist reports the product error *alone*. Three shapes sit
behind that mask, and all three are ordinary states of a flow being authored rather than
mistakes — a card with no product chosen, a product bound but not yet in `_meta.screens`, and a
product bought by a `const` purchase.

This is the sharpest reason to walk [Verify](../SKILL.md#verify) and run `verify-config.py`
first. Of six later-stage defects planted behind an unbound card, the local walk names five —
dangling navigate, unknown group, a hierarchy id with no map entry, a malformed theme hex, an
off-charset element id — for free and with better locations, while `validate` reports only the
product. So it is not that `validate` costs a round trip per defect here; while the products are
unsettled it costs a round trip for no defect but theirs.

## Reading the output

Always use `--json`. Three shapes come back:

```jsonc
{"valid": true,  "issues": [], "warnings": [ … ]}                  // exit 0; warnings may be absent
{"valid": false, "issues": [{"severity": "error", "message": "…",  // exit 1
                             "code": null, "path": null}]}
{"error": {"statusCode": 404, "message": "Flow does not exist."}}  // exit 1 — no `valid` field
```

**Exit 1 means "not publishable" *or* "the call failed", and only the JSON separates them.** A
missing or wrong flow id, an expired token and a genuinely broken config all exit 1. Gate on the
presence of `valid`, then on its value — an agent gating on the exit code alone reports a good
config as broken and a failed call as a defect.

**`http_502` is a failed call, never a verdict on the config.** Validating many flows in parallel
returns it for most of them. Validate one flow at a time, and on a 502 retry that one call once.
`gates.sh` enforces both: a second run waits for the first one's `validate` (it prints
`waiting:`), and it retries a gateway error once.

An `issues` entry can come back with `code` and `path` `null`; the location, when there is one,
is then inside the `message` string.

## Schema warnings

A service that checks the schema puts each value outside the JSON Schema of the flow's version in
`warnings`, the same entries the write's `validation` holds for the same config:

```jsonc
{"severity": "warning", "code": "schema_value_not_allowed",            // or schema_unknown_key,
 "path": "/screens/0/elements/map/<id>/props/objectFit",               // schema_missing_key,
 "message": "…names the allowed values or the expected shape…"}        // schema_wrong_type
```

`path` is a JSON pointer into the config you sent (`""` for its root). Two more codes carry no
finding of their own: `schema_findings_not_listed` counts findings it could not place in your
config, and `schema_not_checked` says the schema was not checked for this flow. A service that does
not check the schema sends no `schema_` entry at all, so an empty list proves nothing there; the
local schema step of `gates.sh` is the fallback.

`gates.sh` prints each schema warning with its path and message, and validates the `BASELINE`
config too when the draft gets one. A draft warning is `ALREADY IN` the fetched flow when the
fetched config gets a warning with the same code, the same message and the same path, read with
`/screens/<n>` as that screen's id (element paths already name the element by id), and for
`schema_value_not_allowed` and `schema_wrong_type` the same value at that path; then it does not
block. Without an answer for the fetched config, the same value at that screen-id path counts
instead; without `BASELINE`, every warning counts as the draft's. A path listed in
`SCHEMA_KEEP='<path> <path>'` (as the gate prints it, `(root)` for `""`) is a value the user chose
to keep, and does not block. Any other warning blocks the write: the last line says
`NOT READY TO WRITE` and the script exits 1. `gates.sh --before-write` runs only this check, and
the write step of SKILL.md chains `config update` behind it; it lets a fatal through. Who corrects
a warning, and when the user is asked first, is
[SKILL.md phase 3](../SKILL.md#3-check-the-shape-then-clear-the-publish-gate).

## The three message families

| Message | What it means | How much it tells you |
|---|---|---|
| `Unsupported flow input: <sentence> (<path>)` | A semantic check failed — a reference points at something that is not there | **Actionable.** The parenthesised path names the exact element, e.g. `screens["scr_x"].elements.map["el_y"].props.groupId` |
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
`attrs` key. `verify-config.py` passes that node; `validate-with-schema.mjs`
names it — `/localization/content/<lid>/values/<locale>/<block>/content/<n>`, `unknown property
"variableId"`. The node shapes are in
[flow-schema.md](flow-schema.md#2-rich-text-is-two-levels-of-node-and-two-of-the-three-inline-types-carry-no-text).

The first four are the ones that matter most in practice, because they are the ones an ordinary
transform produces: removing a screen strands a `navigate`, moving an element strands a `groupId`,
and authoring a purchase strands a product declaration.

**The declaration is checked for presence and consistency, not for correctness.** A fabricated
`flowProductId` validates clean. What fails is a product with *no* entry. So do not
read a green `validate` as confirming the id: derive it with `flowkit.predeclare()`
([products.md](products.md)).

### A worked example of both rules at once

The sanitized `tests/fixtures/tabs-paywall.json` fails validate: its `const` purchase actions name
products that no `_meta.screens` block declares. Adding a declaration for the first product —
with a made-up `flowProductId` — cleared that error and surfaced **the next undeclared product**,
on a different element. The fix is confirmed by the error moving on.

The local check beats the round trip here: `references/verify-config.py` names **all three**
undeclared products in one pass, where `validate` would have taken three calls to reach them. That
is the whole argument for walking [Verify](../SKILL.md#verify) first.

This also corrects a narrower claim: a `const` purchase action does bind a product with no
`product` element on screen, but the flow is **not publishable** until that product is declared in
that screen's `_meta.screens[<sid>].products` too.

## What it lets through

A clean `validate` is a floor, not a proof. Every one of these passed with `valid: true`:

| Passes validate | Still caught by |
|---|---|
| `fill: "banana"` and most malformed props | a `schema_` warning of `validate`, where the service checks the schema; else the local schema check (`validate-with-schema.mjs`) |
| `schemaVersion: 999` | the local schema check (`validate` warns only `schema_not_checked`) |
| A top-level `status` / `id` on a file deliverable | `references/verify-config.py` |
| An element with no `states` key — a config the builder cannot open | `references/verify-config.py` |
| A ref naming no catalog entry, or an entry of the wrong `kind` | `references/verify-config.py` — the field renders nothing, and the refusal, if any, names the catalog path rather than the element |
| An untranslated field | nothing, by design — it falls back to the default locale; `references/verify-config.py` warns per locale |
| A colour that is not `{type: hex, hex}` or `{type: color-style, colorId}` — a theme entry `{id}` where a reference belongs, or a fill layer `{type: color, color}` in `border.color` or `props.color` (a `text`'s own `color` may also be a gradient). The Flow Builder crashes on open and the flow cannot be edited from the dashboard; the device renders it | `references/verify-config.py` (an error); a `schema_` warning of `validate` too |
| A `text` whose gradient `color` has no stops, no numeric `angle`, a stop with no `position` or no stop colour it can read: publishing only warns `text_gradient_not_drawn`, and the text draws with no colour of its own ([Gradient text](flow-schema.md#gradient-text-a-texts-color-can-be-a-linear-gradient)) | `references/verify-config.py` (an error) |
| Text bound to a layered theme colour with no solid layer — it draws fully transparent ([flow-schema.md](flow-schema.md), trap 26) | `references/verify-config.py` (an error) |
| A hyphen in an element id, which breaks the generated runtime script | `references/verify-config.py` (added after this row; the render still cannot show it — see [flow-schema.md](flow-schema.md#element-and-screen-ids-become-identifiers)) |
| A locale code outside `language[-Script][-REGION]` (casing does not matter): the publish refuses it | `references/verify-config.py` (an error) |
| A malformed `transition` on a `navigate` (a wrong type, a missing `delay`, 5001 ms): the device plays the default push | `references/verify-config.py` (an error) and the schema check |
| A `navigate` or `closeFlow` after a purchase or restore in the same list: the user leaves at the tap, paid or not ([trap 16](flow-schema.md#16-a-purchase-or-restore-leads-on-only-through-onresult--a-navigate-beside-it-leaves-at-the-tap)) | `references/verify-config.py` (a warning, as publish gives) |
| A purchase or restore inside an outcome, outcomes on a web purchase, a result the action never reports: compiled and never run | `references/verify-config.py` (warnings); an `onResult` that is not a map of lists is an error |
| A permission request with no outcome actions, or with `granted` or `denied` and no `response`: the user stays on the screen ([trap 28](flow-schema.md#28-a-permission-request-leads-on-through-onresult--and-only-the-app-can-answer-it)) | `references/verify-config.py` (a warning); a `permission` the action does not know is an error |
| A product id that does not exist in this app | nothing; no price on device and the purchase fails |
| Advisory warnings about silently dropped props (`verticalAlign` and friends) | nothing that `gates.sh` shows |

These are the reason the phase-5 device-preview callout stays load-bearing. In particular:

- **Dropped-prop warnings are not a gate.** The transform service emits `severity: warning`
  issues for properties it drops silently — the flow publishes green and the property is simply
  absent on device. `gates.sh` shows only the `schema_` warnings of `validate`, so a clean gate
  says nothing about what will actually draw.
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
