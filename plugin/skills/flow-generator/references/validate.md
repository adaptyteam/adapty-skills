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
them in one answer; add a `navigate` to a screen that is gone and it does not appear until those
are fixed, because actions are checked in a later stage.

Two consequences, and both are easy to get wrong:

- **A clean list after a fix is not a clean config.** Fixing one stage can surface the next.
- **The only clean result is `valid: true`.** Loop: fix, re-run on the bytes you will actually
  write, repeat until `valid: true`.

Walk the [Verify](../SKILL.md#verify) list yourself *before* the first run: it is local, and it
names the defects of the later stages too, which `validate` holds back until the earlier ones
pass.

The advisory schema check can still say “unknown property” for a Custom element's
`fixedValues` or `variableRows` when its public schema is older than the service you are
validating against. If the local verifier and `flows config validate` pass, keep the fields.
Use `validate-with-schema.mjs --refresh` to refresh its public schema cache or
`--schema <path>` to check against the schema that matches your service.

## An earlier stage hides the products

Product declarations are checked after the element structure, so a broken structure hides them:
on a paywall whose three products are undeclared, `validate` lists all three; add a hierarchy id
missing from the map and a tab with a different `groupId`, and it lists those two and no product.
The reverse holds for actions: a `navigate` to a screen that is gone waits behind an unsettled
product. Three product shapes are ordinary states of a flow being authored rather than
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
| `fill: "banana"` and most malformed props | the schema check (`validate-with-schema.mjs`) |
| `schemaVersion: 999` | the schema check |
| A top-level `status` / `id` on a file deliverable | `references/verify-config.py` |
| An element with no `states` key — a config the builder cannot open | `references/verify-config.py` |
| A ref naming no catalog entry, or an entry of the wrong `kind` | `references/verify-config.py` — the field renders nothing, and the refusal, if any, names the catalog path rather than the element |
| An untranslated field | nothing, by design — it falls back to the default locale; `references/verify-config.py` warns per locale |
| A colour that is not `{type: hex, hex}` or `{type: color-style, colorId}` — a theme entry `{id}` where a reference belongs, or a fill layer `{type: color, color}` in `border.color` or `props.color` (a `text`'s own `color` may also be a gradient). The Flow Builder crashes on open and the flow cannot be edited from the dashboard; the device renders it | `references/verify-config.py` (an error); the schema check too, but that one is advisory |
| A `text` whose gradient `color` has no stops, no numeric `angle`, a stop with no `position` or no stop colour it can read: publishing only warns `text_gradient_not_drawn`, and the text draws with no colour of its own ([Gradient text](flow-schema.md#gradient-text-a-texts-color-can-be-a-linear-gradient)) | `references/verify-config.py` (an error) |
| Text bound to a layered theme colour with no solid layer — it draws fully transparent ([flow-schema.md](flow-schema.md), trap 26) | `references/verify-config.py` (an error) |
| A locale code outside `language[-Script][-REGION]` (casing does not matter): the publish refuses it | `references/verify-config.py` (an error) |
| A malformed `transition` on a `navigate` (a wrong type, a missing `delay`, 5001 ms): the device plays the default push | `references/verify-config.py` (an error) and the schema check |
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
