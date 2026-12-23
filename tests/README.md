# tests/

Not a test suite for the skills — a fixture corpus for `flow-generator` plus the tools that
check it. The skills themselves are prose; testing those means running agents against them
(see `docs/superpowers/plans/` for that design, which is local-only).

## The corpus

`fixtures/` holds four sanitized flow configs plus two shape fixtures, all tracked. The raw exports
stay gitignored in `fixtures-raw/` because they carry real product UUIDs and real
`public-media.adapty.io` URLs.

**Every fixture is stored at `schemaVersion` 13, in the localization-catalog form** — converted by
the builder's own migration chain, so it is the document the builder stores. Suites that build a
synthetic document write it in the readable inline form and pass it through `v13.catalogued()`
before handing it to a shipped script; suites that mutate a fixture's text either edit its
`localization.content` entries or work on `localization.resolve()`'s read view, which is what the
checkers read. `localization-oracle/` holds one shared input document (`base-input.json`),
each case's locale fields, and the output the builder's TypeScript migrations 013 and 014 produced
for it; `test-localization.py` holds the Python port to them byte for byte. `screen-names-oracle/`
holds the input, output and warnings of the builder's migration 014 (screen names) for each case,
and the builder's verdict on single names (`name-problems.json`); `test-screen-names.py` holds the
three shipped `localization.py` copies to them. Each `screen-names-oracle/` file comes from the
builder's real code, not from the Python port: run the builder's `migrateFlowWithReport(input, 14)`
on the case's `input` and write its flow as `expected` and its warnings as `warnings`; for
`name-problems.json`, its `normalizeScreenName` and `getScreenNameProblem` on each `raw`. When the
builder's name rules change, make all files again that way. The oracle files are
stored minified, one document per line; pretty-print a copy with `jq .` to read one.


| Fixture | What it exercises |
| :--- | :--- |
| `onboarding-quiz-paywall.json` | 5 screens, branching, a component, cross-screen variables, 42 localizable fields |
| `comparison-paywall.json` | comparison table, custom typography preset, one product |
| `vpn-timer-draft.json` | countdown timer, four uploaded custom fonts, no products |
| `tabs-paywall.json` | the five-element tabs composite, three `const` product purchases — **confirmed to render** |
| `timeline-anchored.json` | the stretch-between-anchors form — `absolute` with `top`+`bottom`, `height: auto`, negative `zIndex` (draws here because no ancestor has a fill; the recipe now puts the rail first instead) — **confirmed to render**, and the calibration target for the two checks that guard it |
| `reviews-carousel.json` | the real `carousel` — three slides, adjacent-slide peek, indicator dots from `props.dots` — **confirmed to render**, and the fixture that exercises the fake-carousel check's exemption branch |

**`timeline-anchored.json` is a hybrid and is excluded from the census.** Its screen is a real
builder export (element ids and all), but the theme comes from `onboarding-quiz-paywall.json`, the
copy was replaced with English, and the `_meta.icons` SVG was hand-authored so it would draw. It
earns a place because it is the only tracked artifact carrying that position form — the four census
exports have none of it, and both `verify-config.py` warnings about it were calibrated against this
file and two deliberately broken copies of it. Do **not** fold it into the counted claims in
`flow-schema.md` ("234 of 246 positions are relative" and the rest): those are over the four
exports, and a hybrid would quietly move numbers the skill presents as measurements of real
builder output.

**`reviews-carousel.json` is hand-authored and is excluded from the census too.** It was written
with `flowkit.carousel()` rather than exported from the builder, so it is weaker evidence than
every other fixture here — tier 3 on the skill's own ordering (a rendering flow > a real export > a
minimized fixture). **If a real carousel export can be sanitized, it should replace this file.**
What it is good for in the meantime is narrow and real: it is the only tracked artifact containing
a `carousel` at all, so it is what proves the element's `props.dots` draws the indicator row
(confirmed in `config preview` — the dots are visible under the slides, and no dot `stack` exists
anywhere in the file), and it is the only fixture that reaches the `carousel` exemption inside
`verify-config.py`'s fake-carousel check. That branch was calibrated against it in both directions:
adding three dot-like sibling stacks to this screen stays **silent** (the real `carousel` exempts
it), and downgrading that one element's `type` to `stack` makes the same file **fire**. Its dot
colours are theme colour ids, not the real export's hardcoded white — white dots are invisible on a
light screen and the preview draws light mode only, which is how that was noticed.

**Why these are tracked and not gitignored.** The shipped skill never reads them at runtime — its
references cite them only as provenance for a claim, never as a file to open or a script to run —
so they are not skill content and a runtime agent never depends on one being there.
They are tracked for two reasons that outlive any single session:

1. **They are the regression corpus for the tooling.** Every check in `verify-config.py` was added
   after a real defect and then run against all four to confirm it does not false-positive. That
   caught a wrong rule once already: a hex-fill check, added in the belief that a raw hex in a `fill`
   is ignored, **fired on two of these fixtures** — which is how the real cause (opacity is a 0-100
   percentage) was found instead of shipping a rule that contradicts real builder output.
2. **They are the evidence for the skill's counted claims.** `flow-schema.md` asserts things like
   "257 hierarchy nodes, 126 carrying children", "37 localizable `content` fields, 42 in total" and
   "234 of 246 positions are relative". Those are only falsifiable while the corpus is present, and
   the skill's entire voice depends on being measured rather than assumed.

`tabs-paywall.json` is the one with unusual standing: it is the artifact that resolved the tabs
crash, so it is evidence rather than just coverage. Sanitizing it does **not** change its render
(verified), because remapped product UUIDs only reach purchase payloads, not layout.

## The tools

```bash
python3 tests/sanitize-fixture.py fixtures-raw/x.json fixtures/x.json   # regenerate a fixture
python3 plugin/skills/flow-generator/references/verify-config.py tests/fixtures/*.json                   # structural checks
python3 plugin/skills/flow-generator/references/diff-config.py old.json new.json                           # what the newer one destroys
python3 tests/render-check.py                                           # does it draw?
python3 tests/render-check.py --baseline                                # record references
python3 tests/render-check.py --keep                                    # keep PNGs to look at
python3 plugin/skills/flow-generator/references/render-measure.py shot.png --column 23:68                 # is a column continuous?
python3 plugin/skills/flow-generator/references/render-measure.py shot.png --row 343                       # how wide is it, really?
python3 plugin/skills/flow-generator/references/crop.py ref.png out.png --box 872,543,918,579 --key       # cut a graphic out of a reference
python3 tests/test-localization.py                                       # the catalog port vs the builder migration, the read view, the catalog checks
python3 tests/test-screen-names.py                                       # screen names: the migration 014 port vs the builder, version 14, verify-config's refusals
python3 tests/test-flowkit.py                                            # the authoring helpers
python3 tests/test-diff-config.py                                        # the diff's two directions
python3 tests/test-snippet.py                                            # extract/plan/graft
python3 tests/test-canvas.py                                             # the screen map: every arrow, badge and flag
python3 tests/test-audit-flow.py                                         # the audit's checks, both directions
python3 tests/test-store-review.py                                       # the advisory store-review checks, through the audit
python3 tests/test-store-check.py                                        # paywall-compliance alone, and the seam flow-audit calls it through
python3 tests/test-unmapped-elements.py                                  # old-price: the guarded set vs the corpus
python3 tests/test-schema-baseline.py                                    # schema --baseline matches by screen id, not position
python3 tests/test-fill-rules.py                                        # conditional screen background: flowkit helpers, option IDs, verify-config
python3 tests/test-legibility.py                                         # text-vs-background, both appearance variants
python3 tests/test-text-fit.py                                           # autoShrink outside a bounded box, a long translation in one
python3 tests/test-price-literals.py                                     # placeholder + baseline-relative price literals
python3 tests/test-product-fields.py                                     # the closed product-variable field set
python3 tests/test-crop.py                                               # cutting a graphic out of a reference
python3 tests/test-icon-declarations.py                                  # icon name+weight, and the no-traceback guarantee
python3 tests/test-icon-assets.py                                        # the vendored phosphor bundle
python3 tests/test-id-hygiene.py                                         # id charset, cross-screen dupes, locale codes
python3 tests/test-color-shape.py                                        # every IColor is hex or color-style
python3 tests/test-text-gradient.py                                      # text gradient: verify-config refuses undrawn ones and gradients elsewhere, warns on stop alpha and legibility; text_gradient() guards
python3 tests/test-media-fade.py                                         # image/video fade: verify-config refuses undrawn ones, warns off media, in states and over a drop shadow; media_fade() guards
python3 tests/test-border-gradient.py                                    # border gradient: verify-config refuses undrawn ones on any element and state, a stop alpha passes; border() and border= guards
python3 tests/test-text-size.py                                          # a run's own size: verify-config refuses one that is not above 0 and counts it in a translation's length; Span/Var(size=) and run_size() guard
python3 tests/test-inline-colors.py                                      # per-state span colours: verify-config warns on a dark/light swap that leaves coloured words and on ignored inlineColors; on_selected(inline_colors=) guards
python3 tests/test-theme-styles.py                                       # layered theme colours: refusals, transparent text, flowkit stacks
python3 tests/test-customid-analytics.py                                 # the customId an input/option reports under
python3 tests/test-video-element.py                                      # the unset video + its fixed height, and the catalog contract
python3 tests/test-custom-tags.py                                        # custom tags and app-set values: names, duplicates, logic, On app value routes, action arguments
python3 tests/test-custom-element-data.py                                # a custom element's Data: flowkit's fields and rows, catalog_data, the graft, verify-config's refusals, silent on real exports
python3 tests/test-system-variables.py                                   # system.platform: values, text and setVariable use
python3 tests/test-device-locale.py                                      # system.region / system.language: shape, operators, legacy codes, writes, custom shadowing
python3 tests/test-preview-values.py                                     # saved previewValues: set_preview_values merges and refuses, verify-config warns, silent on real exports
python3 tests/test-wheel-picker.py                                       # Number Picker: the Builder's range rule, flowkit.number_picker, wheel_range_adjusted, the unit's catalog entry
python3 tests/test-formulas.py                                           # formula and date variables: formulas.py, verify-config, flowkit
python3 tests/test-sliding-sheet.py                                      # the sheet's root/singleton placement, startPosition, footer placement, taps in the cover band
python3 tests/test-image-preview.py                                      # previewValue on an image this draft added, both binding shapes
python3 tests/test-product-template.py                                   # the plan-card catalog entry, and from_catalog
python3 tests/test-catalog-premades.py                                   # the whole catalog's contract, and the four deviations from builder source
python3 tests/test-rename-screens.py                                     # screen rename: three sites, refusals, the oracle
python3 tests/test-layout-config.py                                      # one layout of a draft read as one config: the pick, the shared part, refusals; gates.sh on a layout
python3 tests/test-native-check.py                                       # native-check.sh on a stand-in CLI: one order at most, each refusal's exit code and line
python3 tests/mobile-preview-check.py                                    # the device-preview link, over the corpus
python3 tests/test-audiences.py                                          # audience normalization, both directions
python3 tests/test-migrate-cli.py                                        # migrate.py's CLI, driven offline
python3 tests/test-existing-flows.py                                     # flows the account already has, and the name match
python3 tests/test-stub-flow.py                                          # the shipped stub's publishable floor
python3 tests/test-negative-zindex.py                                    # a negative zIndex under a filled ancestor draws nothing
python3 tests/test-relative-zindex.py                                    # a zIndex on a relative element does nothing
```

Exit codes match the repo's lint convention: `0` clean, `1` findings, `2` infrastructure
problem (CLI or Chrome missing — fix the tooling, not the fixture). `diff-config.py` is the one
whose `1` is not a finding about the document: it means *this write removes something*, which may
be exactly what was asked for. Its calibration table lives in
[merge.md](../plugin/skills/flow-generator/references/merge.md).

`render-check.py` needs `adapty@beta` (for `flows config preview`, which is local-only and needs
no auth) and Chrome or Chromium.

### Which tool catches what

Measured 2026-08-20 by injecting the two defects from `flow-schema.md` trap 10 into
`tabs-paywall.json`, the config confirmed to render:

| Defect | `verify-config` | `render-check` blank test | `render-check` baseline diff |
| :--- | :--- | :--- | :--- |
| group typed `tabs` not `single_choice` | **caught** | passed | caught — 1.2% |
| every screen emptied | caught | **caught** | — |

Two things follow, and both are easy to get backwards:

**The structural checks are the trap-10 defense, not the render.** The broken config draws
pixels; it just loses a selected-tab highlight. "Did anything render" is blind to that.

**The baseline diff works but is not portable.** The control — an unmodified config against its
own baseline — is 0.00%, so there is no false-positive floor to tune around, which is what makes
1.2% a signal. But font rasterization differs across machines, so a macOS baseline will not match
one taken in Linux CI. `render-baseline/` is gitignored deliberately: it is a local gate for
"I changed a skeleton, did the render move?", and calling it a CI gate would be false.

**And a preview is not the builder.** The preview page and the Flow Builder's editor are
different renderers. A config that broke the builder renders fine here, so a clean render
means "this looked right at this size", never "the flow opens".


## `render-measure.py` — measure a render instead of eyeballing it

*(Lives in `plugin/skills/flow-generator/references/` so it ships with the skill; the skill instructs agents to run it.)*

`render-check.py` answers *did it draw*. This answers *where and how big*, which is the question
you actually have when matching a screenshot.

It earns its place from a concrete failure: a timeline connector "looked too narrow", and several
rounds of edits went at its width. Measured, the width was already correct — 38 against a 46 chip,
matching the reference to the pixel — and the real defect was a **14px break** before the next chip,
caused by a gradient fading out onto the page colour. `--column` reports that as a gap; the eye
reported it as "too narrow" and sent the work in the wrong direction.

- `--column X0:X1` — painted vertical runs down a strip, **and the gaps between them**. Zero gaps
  is what "connected" means. Gaps ≤ 2px are called out as probable antialiasing.
- `--row Y` — painted horizontal runs on one scanline, i.e. widths.
- `--scale IMGW:PTS` — also print device points. A reference screenshot is almost never at 1×:
  divide by (image width ÷ device points), e.g. `--scale 602:390` for a 602px-wide shot of a 390pt
  phone. This is how a reference's pixel sizes become numbers you can put in a config.
- `--bg X,Y` — where to sample the background (default: top-centre). Sample the *page*, not a card.
- `--threshold N` — channel-sum distance from the background that counts as painted (default 10).
  Raise it when a fill is nearly background-coloured; lower it to catch a faint fade.

One thing to expect: it decides "painted" by distance from the background, so **content the same
colour as the background reads as a gap**. White label text on a blue button splits that button
into several runs; take the extent (first start to last end) rather than the longest run. The same
property is what makes it useful — it is how a connector fading out onto the page colour was caught.

Stdlib only, 8-bit non-interlaced PNG — what headless Chrome writes. It reads any PNG, so point it
at the user's reference screenshot as readily as at your own render, and compare the two.


## `test-audit-flow.py` — the calibration suite for `flow-audit`

Runs `plugin/skills/flow-audit/references/audit-flow.py` as a **subprocess**, never as an import, so
nothing writes a `__pycache__` into `references/` — the copy-install path would ship it.

Every case asserts a direction, because a check that only ever stays quiet is not a check:

    FIRES   — an injected defect must be reported, at the stated severity
    SILENT  — a real shipped export must produce nothing for that check

The corpus is the six flow configs in `fixtures/`. `catalog-fixture.json` is the product
catalog the audit compares them against, and it lives **beside** this README rather than in
`fixtures/` on purpose: `fixtures/` is flow-configs only, and four separate consumers walk it
assuming that. Putting the catalog there broke three of them.

Calibration state per check — including which are proven to fire on real data and which are
only proven silent — lives in
[checks.md](../plugin/skills/flow-audit/references/checks.md), along with every false-positive trap
the checks were written against.

The store checks (Restore, the legal links, a way out, and the advisory store-review shapes)
run in `paywall-compliance`'s `store-check.py`; `audit-flow.py` runs it from the sibling skill
directory and merges its findings, so these suites still assert them through the audit's
report. `test-store-check.py` covers the checker alone and a `flow-audit` copied without it.
Their calibration lives in
[store-review.md](../plugin/skills/paywall-compliance/references/store-review.md).

## `test-id-hygiene.py` — script names, cross-screen ids and locale codes

Three checks: two element ids that come out as the same script name, the same element id on two
screens, and locale-code shape.

- **A character outside `[A-Za-z0-9_$]` in an element id is fine on its own.** The transformer
  writes it as `_` in the generated script, and a hyphenated id gives byte-identical output to
  its underscored twin. Two different ids that end up the same name (`el-hero` and `el_hero`,
  on one screen or two) are refused at publish with a script syntax error that names neither
  element, so that pair is what fires.
- **The locale pattern allows a script subtag.** The obvious `^[a-z]{2}(-[A-Z]{2})?$` would flag
  `sr-Latn`, a real code in `onboarding-multilocale.json`. Negative-tested — that regex reddens
  the fixture plus `zh-Hans`, `zh-Hant-HK`, `es-419` and `fil`.

Group ids, input `customId`s and custom variable ids warn when they leave `[A-Za-z0-9_]`.
`flowkit` refuses to build the colliding pair, the cross-screen reuse and the bad locale code,
with matching checks in `test-flowkit.py`.

## `test-flowkit.py` — the guardrail on the authoring helpers

`plugin/skills/flow-generator/references/flowkit.py` is shipped skill content: the mechanical half of
authoring a config. A shape helper that has drifted from the format is worse than no helper,
because it is confidently wrong at scale — so it does not ship without this.

164 checks, in four groups:

- **The invariant it exists for.** `hierarchy` and `map` hold the same id set, no id twice, no
  leftover `_children`, and `flatten` *raises* on a duplicate id rather than silently dropping an
  element.
- **The traps, as assertions.** Fills are arrays (v10), `_meta.screens` stays empty because it is
  builder-owned, a purchase buys `<group>.selectedProduct` rather than a const, a product carries
  the system `selected` state, and `opacity` is a percentage.
- **The capability gaps, as assertions.** Every helper added because its absence *was* the missing
  capability — an author reaches for what the module exposes. `switch_rich()` is the newest and the
  one with a service measurement behind it: it emits conditional text (the copy a personalization
  payoff is made of) in the export-verified shape, and `config()` refuses a predicate naming
  nothing, because that half is compiled and fatal while a `variable` span in the same prop merely
  renders its token. Also asserted: `spinner()` fixes `icon.type` to `custom` (a phosphor spinner
  is a 422), `footer()` refuses a `position`, `screen()` refuses two footers, and a theme hex outside `#RRGGBB` raises.
- **The bug it was built to kill.** Three build scripts once had three `runs()` helpers that agreed
  on the name and disagreed on what a tuple meant — one read `('var', id)` as a variable node, one
  read `(text, colorId)` as a coloured span, one crashed. Copying a call between them produced the
  wrong node type silently and still published. So the test asserts `Var` becomes a variable node,
  `Span` becomes a text node, and a **bare tuple raises**.

Then it puts the whole document through `flows config validate` and fails on any `schema_*`
finding. That needs `FLOWKIT_APP=<app uuid> FLOWKIT_FLOW=<an existing flow id>` and a signed-in CLI
(`ADAPTY` or `adapty` on PATH); without them it skips. A config with an unknown key goes first: if
the server finds nothing in it, it is not checking yet, and the step skips and says so. Beyond this test, flowkit's output has been rendered through
`flows config preview` and looked at — a schema pass is not proof that anything draws.

## `test-icon-assets.py` — the bundle against real builder output

Calibration for `references/icons.py` (the vendored Phosphor bundle) and the phosphor-name
check in `verify-config.py`.

**The decisive row is `pack markup matches the real export byte for byte`.** With the builder's
two serialization quirks applied — `width="20" height="20"` on the `<svg>` tag, and `<path/>`
expanded to `<path></path>` — the vendored pack equals the export's `raw` exactly for all 12
distinct icons across the tracked and raw fixtures. That is what makes the bundle a *source* of
`_meta.icons` entries rather than only a spellchecker: an emitted entry is indistinguishable from
a saved one, so `diff-config.py` reports nothing on a round trip. If the row ever fails, stop
emitting entries before checking anything else.

`timeline-anchored.json` is excluded from that row, for the reason it is excluded from every
census here: it is the corpus's one hybrid (real screen, borrowed theme, hand-authored icon
markup) and its `raw` carries `width="24"` where every genuine export carries 20 — so including
it would measure our own authoring rather than the builder's.

Two rows guard the recommended path rather than the check: every phosphor icon in
`component-catalog.json` resolves, and the only custom icon it names is one the Builder
publishes. `patterns.md` tells an agent to fill a catalog template first, so a template naming an
icon this check rejects would be the recommended-path-into-the-refusal class again.

Negative-tested per mechanism, each reddening only its own rows: neutering `has_phosphor`
reddens the 5 FIRES rows plus 2 resolver rows; dropping either normalization half reddens the
byte-identical row; narrowing the walk to `icon` and skipping `leadingIcon` reddens exactly that
one row.

## `test-snippet.py` — the guardrail on save/reuse

`plugin/skills/flow-generator/references/snippet.py` (`extract`/`plan`/`graft`) is shipped skill
content, same standing as `flowkit.py`. 187 cases, mostly run against the script as a
subprocess (a few object-identity properties are unobservable across a subprocess boundary and
are checked in-process instead, guarded the way `test-flowkit.py` guards its own import).

What it calibrates: the three-way dependency resolution (reuse / adopt / carry) for colours,
typography presets, fonts, icons and custom variables; the path-keyed-not-value-keyed rewrite
(`tabs-paywall.json`'s group named `tabs` next to an element *typed* `tabs`); id collision
re-minting; and all four snippet kinds. The last case in the suite is the graft's actual oracle:
it runs a real `graft` output through `plugin/skills/flow-generator/references/verify-config.py` as a
subprocess and asserts the result is verify-clean, or every remaining `ERROR` was already named
in the plan's `NEEDS YOU`. Red means either a resolution rule regressed, or a graft introduced
breakage `plan` did not predict.

```bash
python3 tests/test-snippet.py
```

## `test-render-scripts.py` — the render scripts, offline

```bash
python3 tests/test-render-scripts.py
```

Runs `shoot.sh`, `preview-with-playwright.mjs` and `montage.py` as subprocesses with no network:
`shoot.sh` gets a stand-in browser, a stand-in `adapty` and a local HTTP server; the in-page helpers
run on a `setContent` page, and only when Playwright and a Chromium-based browser are installed.
Four groups: `montage` (flags anywhere, the argument order on a bad flag), `locale` (the copy that
renders another language, and its fallback for values the language lacks), `shoot.sh` (a browser
that exits without a file, progress per screen, `TIME_LIMIT`, a stopped run keeping what it
finished) and `in-page` (overlays beside the screen hidden, the scroller found). Point
`RENDER_REF=<copy of references/>` at a mutated copy to confirm a check can fail.

## `mobile-preview-check.py` — the device-preview link

Runs [`mobile-preview.mjs`](../plugin/skills/flow-generator/references/mobile-preview.mjs) over every
fixture and asserts the URL the Adapty app receives. The link is pure string construction, so
unlike the rest of phase 5 it is completely checkable locally — no network, no auth, no device.

It runs without `--qr`, so `qrcode` is not required; the image path is exercised only when the
dependency happens to be installed at `~/.cache/adapty-flow-qr`.

It also guards the output shape. The markdown image path must be **relative** to `--md-base` — an
absolute one is what a client refuses to render — and **no path may print half-block characters**,
with `--terminal` staying rejected. A character-art QR was built twice and removed twice; the
findings that settled it are in
[preview.md](../plugin/skills/flow-generator/references/preview.md#why-there-is-no-terminal-qr-after-two-attempts-at-one).

Two regressions are the reason it exists, both invisible against real data:

- **A percent-encoded `locales` separator.** Rebuilding the query with `URLSearchParams` turns the
  comma into `%2C`, and the Adapty app is only known to accept the builder's literal comma.
- **`defaultLocale` passed through as `current_locale`.** It holds a locale *id*; the link carries
  a *code*. Every fixture in the corpus and every live flow checked has `id == code`, so the
  synthetic case in this file is the only coverage that distinction has.

Both were injected and confirmed to turn the check red before it was committed.

## `preserve-builder-state.py` — do not clobber the builder's own work

```bash
adapty flows config get --app $APP $FLOW --json > live.json
python3 tests/preserve-builder-state.py live.json regenerated.json
```

`config update` replaces the whole config. A script that rebuilds a config from source emits
`_meta.screens: {}`, which silently destroys product attachments made in the Flow Builder — and
`flowProductId` cannot be recomputed, so the next publish 422s and the user redoes the pass.

Run this between building and writing whenever the config was *regenerated* rather than *patched*.
It carries `_meta.screens` per surviving screen id (and uploaded `_meta.fonts` if the new config has
none), and reports what it carried, what was already authored, and what it dropped because the screen
no longer exists — the last one being legitimate but worth seeing.

It also carries **`screens[].products`**, the screen-owned Product + Offer registry that
`_meta.screens` is derived from. Same reason, one step earlier in the chain: a
registry entry can exist with no usage on the screen, so walking the elements does not rebuild it.
An empty `products` in the regenerated config is treated as absent and overwritten — to the builder
`[]` is an authoritative "this screen has no products", which is the louder version of the same
loss. `diff-config.py` reports all three directions (dropped, emptied, reordered).


## `test-existing-flows.py` — the flow the user already converted

Adapty's dashboard converts a Paywall Builder paywall into a flow in one click
(**Move to new builder**), leaving a **draft** flow that carries the real layout, copy and
products. So `migrate-placements` must assume some paywalls already have a flow, or it creates a
second, emptier one for them, which stays until someone archives it.

`inventory` reads `flows list` and `paywalls list` (the paywalls for their **titles**: an audience
carries `paywall_id` and no name), and `plan` proposes candidates per paywall.

**The match is on the name and nothing else, because nothing else exists** — no field on a flow
records the paywall it came from, in either direction. So it is a proposal the user confirms, and
the suite pins both failure directions: a coincidental match must be confirmable rather than
adopted, and an empty candidate list is **not** evidence that nothing was converted, because a
renamed flow matches nothing.

Negative-tested per mechanism, each reddening only its own cases: substring instead of token
matching (2), a `next_step` that ignores the flow's status (3), a single-page `flows list` (4), and
a non-degrading read (65, in `test-migrate-cli.py`).

**One of those mutations found a test that could not fail**, and it is the reusable part. The
substring case was written with a two-token title — `Main Paywall` against `Domain expert
onboarding` — and normalization has already put spaces between the words, so
`'main paywall' in 'domain expert onboarding'` is false as a substring too and the mutation passed
untouched. The hazard needs a **one-token** needle to bite: `'main' in 'domain expert'` is true.
Same class as the vacuous assertions recorded above — a case that tests the mechanism has to be
able to distinguish it from the thing it replaced.
