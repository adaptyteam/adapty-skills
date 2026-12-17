# `flow-audit` check reference

Per-check evidence for `audit-flow.py`: what it looks at, its severity and why, its
calibration result, and the false-positive (or false-negative) trap that would have
shipped if the check had not been run against real data first. **Read this before
changing a check** — every rule below was wrong on first contact with real data, and
the traps recorded here are exactly the mistakes that first contact caught.

Calibration corpus: six tracked flow fixtures under `tests/fixtures/` (five from
`flow-generator`'s corpus plus one added for this skill, `onboarding-multilocale.json`)
plus `tests/catalog-fixture.json` (a product catalog, not a flow config, so it lives
outside `fixtures/`) plus five real flows measured while this
skill was written. `vpn-timer-draft.json` is this skill's **negative control** — it
produces **zero** findings across every family except Fonts, where its real, malformed
font names fire correctly (see Fonts below). `timeline-anchored.json` is
**not** a full negative control: it carries **zero actions anywhere** — no purchase,
no `closeFlow`/`navigateBack`, nothing tappable at all — so `no-escape-in-flow` fires
on it, correctly, as a `question` (a store check, see Store rules below). It stays a
negative control for every other family. `tabs-paywall.json` is the store control (see
`paywall-compliance`'s `mechanisms.md`). It is **not** a negative control for the
products family: it binds three products through `const` purchase actions, none of
which exist in the catalog fixture, and the products family correctly fires
`product-not-in-catalog` × 3 on it. Treat that firing as correct — do not read it as a
fixture the products family should be silent on.

Every table below states **status** as either a real fixture it is silent on, or a real
fixture/live flow it fires on, or both — a check with only one half proven is marked
**untested in the other direction** and is not a closed claim.

## Triggers

| Check | Severity | Why | Calibration |
| :--- | :--- | :--- | :--- |
| `dead-affordance` — copy names an action (`restore`, `terms`, `eula`, `privacy`, `skip`, `manage subscription`, `unsubscribe`) on an element where **neither the element nor any ancestor** carries an interaction | blocker | the row renders exactly like a working control and does nothing | **fires**: `comparison-paywall.json` (3× — Restore/Terms/Privacy, genuinely dead, no `restorePurchases`/`openUrl` anywhere in the flow) and a live flow (`el_089T` reads "Restore purchase · Terms · Privacy" with no interaction at all). **silent**: `onboarding-quiz-paywall.json`, `tabs-paywall.json`, `timeline-anchored.json` — each carries a one-word label ("Skip"/"Terms"/"Restore"/"Privacy") whose tap target lives on a wired **ancestor**, cleared by the ancestor walk |
| `action-nothing` — an action explicitly typed `nothing` | risk | a forgotten stub the schema allows (`ActionNothing`) | absent from the whole corpus and the five live flows — **untested in both directions** until injected |
| `openurl-no-url` — an `openUrl` action with no address in the default locale (the url is a catalog entry, read through the catalog; every other locale falls back to the default's value) | blocker | the button does nothing when tapped | 0 occurrences in the corpus — **untested in both directions** until injected |
| `interaction-no-actions` — an interaction with an empty `actions` array | risk | wired but does nothing | 0 occurrences across 5 flows, so no false positives measured; not proven to fire on real data (fires on injection in `test-audit-flow.py`) |
| `custom-action-unconfirmed` — one finding per flow listing every custom action ID not yet answered through `--custom-actions`, each with its screen and button text (an icon-only button reads "an icon with no text"); IDs inside conditional branches included, a repeated ID listed once | question | Adapty's actions doc: "A custom action does nothing on its own" — the app must handle each ID, and only the user knows whether it does and what it does. It routes to **Answer these first** only, never to "I can fix", because nothing can be fixed before the answer | fires exactly once on every one of the 38 flows with custom actions (2 tracked, 36 local); silent on the 7 tracked fixtures without one and once every ID is answered |
| `custom-action-unhandled` — an ID the user answered `none` | blocker | the button does nothing when tapped | fires on an injected `none` answer; routes to **yours to do in your app's code** |

### False-positive traps — Triggers

| Trap | What would have shipped |
| :--- | :--- |
| Reading `groupId` off the element root | `groupId` lives at `element['props']['groupId']`, not the element root. A first probe read the root and wrongly reported three real grouped elements as ungrouped. |
| Treating a one-word label as proof of nothing | Detection must walk to the wired **ancestor**, not just the element itself — `onboarding-quiz-paywall.json`, `tabs-paywall.json` and `timeline-anchored.json` all carry standalone labels whose tap target is a parent `stack`. Skipping the ancestor walk would flag every one of them as dead. |
| `cancel anytime` in the affordance vocabulary | It was tried and dropped. In `timeline-anchored.json` it is reassurance copy ("Cancel anytime.") — never a tappable affordance — and it was the one true false positive this vocabulary produced. |
| Assuming a tappable-looking element with no interaction is always wrong | Selection needs **no** interaction of its own: a `product`/`selectable` element inside a declared `selectableGroups` group is selected via the group. A blanket "no interaction = dead" check would false-positive across the whole corpus. |

## Store rules

Every store check — Restore, the Terms and Privacy links, a way out of a paywall, and
the advisory store-review shapes — belongs to the `paywall-compliance` skill. `audit-flow.py`
runs its `store-check.py` from the sibling skill directory and merges the findings into
this report: the required mechanisms count against the verdict, the advisory ones print
in their own section. Their evidence and calibration live in that skill's
`references/mechanisms.md` and `references/store-review.md`. A copy of this skill without
it reports `store-check-missing`, a question that keeps the verdict from a bare
"Ready to publish".

## Answer collection

| Check | Severity | Why | Calibration |
| :--- | :--- | :--- | :--- |
| `answer-collection-disclosure` — the config root is exactly `analytics: {collectAnswers: true}` and the user has not answered `--answers-disclosed`; names each collected question (choice and toggle groups and Number Pickers on screens without `analytics.track: false`, a `title` over the id) | question | Adapty then stores each answer with the user's profile (the Flow Builder's schema: turning it on means updating the App Store privacy details and Google Play data safety form). Only the user knows what their disclosures say. Routes to **Answer these first** | silent on all 9 tracked fixtures (none collects) and on a malformed `analytics` (`"true"` as a string), which the device reads as off; fires once on the quiz fixture with collection on |
| `answer-collection-undisclosed` — collection on and the user answered `no` | risk | answers are collected that the app's disclosures do not cover | fires on `--answers-disclosed no`; silent on `yes`; routes to the flow edit (turn collection off) with the disclosure update as the user's alternative |

## Products

Online-only family — every check here needs the live catalog (`products list`), because
it is comparing the config against the dashboard, not against itself.

| Check | Severity | Why | Calibration |
| :--- | :--- | :--- | :--- |
| `product-not-in-catalog` — a bound product id does not exist in `products list` | blocker | the purchase cannot complete | not yet proven to fire on a real flow; fires on injection (rebind to a nonexistent id) — dedups per product id, message names every binding site |
| `offer-not-on-product` — a bound `offerId` (card, `const` purchase, screen registry, `_meta` declaration, product ref, or a monthly entry's `fallbackOfferId`) is not the `id` of one of that product's offers in `product-offers list` | blocker | the builder refuses the publish, and `flows config validate` passes it (a store code, an unknown offer id and another product's offer, measured on adapty 0.15.0) | **silent** on 15 live flows of a real app (5 bind offers) and on every fixture (none binds one); **fires** on a store code, an unknown offer UUID and another product's offer, each injected into a live flow. Dedups per (product, offer); a product missing from the catalog is left to `product-not-in-catalog`, a product whose offers were not read is one `offers-not-fetched` question |
| `product-no-access-level` — a catalog product has no `access_level_id` | blocker | a purchase would grant nothing | silent on the real catalog (11 of 11 sandbox products have one, 4 of 4 in `catalog-fixture.json`); not yet proven to fire |
| `product-store-gap` — a bound product has no `vendor_products` entry for a store the app ships on | blocker (store named) / question (store unknown) | the purchase cannot complete on that store | **fires as blocker**: 8 of 11 sandbox catalog products are `app_store`-only, so any of them would fail an Android build. Question form is silent when only the known store is checked (`--stores ios` clears an `app_store`-only product) |
| `play-base-plan-missing` — a `play_store` vendor entry has no `base_plan_id` on a subscription period (a `lifetime` product sells as a one-time purchase and has none) | blocker | Google needs product id + base plan id to complete a purchase | **silent** on the real catalog: all **3** live `play_store` products carry a real base plan (`monthly`, `monthly-base`), and all 3 in `catalog-fixture.json` too. Read **only** off the `play_store` entry — see the trap below |
| `period-claim-mismatch` — a card's copy names exactly one billing period and it disagrees with the bound product's catalog `period` | blocker | the user is shown a period the product does not have | **calibrated both ways**: silent on 8/8 real cards, fires on injected rebinds |
| `foreign-price-variable` — a card's *only* price-variable reference names a different product than the one it is bound to | blocker | the card displays the wrong price | **calibrated both ways**: silent on 8/8 real cards (6 reference their own product, 2 reference none), including the fixture that was the measured false positive (`onboarding-quiz-paywall.json`'s `el_8rfwhBiXQL`); fires on the injected rebind |
| `hardcoded-price` — a non-zero currency literal on an element with no price variable of its own | blocker | it will not localise currency and will not follow a store price change | **fires on 2 of 8 real cards** — `$79.99`/`$119.99` written as plain text in a **published** flow |

### False-positive / false-negative traps — Products

| Trap | What would have shipped |
| :--- | :--- |
| `base_plan_id` read off the element root, or off any store | `base_plan_id` is a Google Play concept. It is `null` on essentially every `app_store` entry — measured null on **11 of 11** products in the real live catalog. An unscoped check would fire on the whole catalog. Read it only off a `play_store` entry. |
| The naive period vocabulary, run on real copy | Flagged **3 of 4** real selling flows, every one a false positive: `7 Days Trial` read as weekly (a **trial length**, not a billing period); `Billed once a year` read as lifetime (the word `once` is not a lifetime signal); `12 mo • $79.99` read as monthly because bare `mo` matched before the multiplied unit `12 mo` could claim it; `$0 during trial` read as a hardcoded price (a zero literal is not a price claim). Fixed by stripping trial durations first, ordering the vocabulary longest-unit-first so a multiplied unit is consumed before the bare unit, dropping `once` from the lifetime vocabulary, and excluding zero-value currency literals. |
| `\s*` between a digit and a unit | Real copy hyphenates: `12-month plan` fell through to the bare monthly rule and read as monthly instead of annual; `3-month plan` read as monthly instead of quarterly-missed; `12-months` matched no rule at all (the extra trailing `s` broke `month`/`mo`/`mos`'s own `\b`) rather than falling through to anything. Fixed with `[\s-]*` between digit and unit, plus explicit plural forms on the bare rules. |
| A card naming **both** periods treated as a mismatch | The decisive rule is **arity, not presence**: a card naming exactly one period term that disagrees is a finding; a card naming both (`$6.67/MO` next to `12 mo • $79.99`) is the legitimate equivalent-price pattern — 4 of 8 real cards are this shape. Treating presence as the signal would make the report worthless. |
| A literal-text presence test on a price element | A price element's whole content is legitimately a single `variable` node with **no literal text at all** — a blank-text check flags every price on every paywall. The variable's own id (`prod_price_per_month`) also contains the word `month`, so a literal-text reader that includes variable ids leaks it into the period vocabulary; the period check reads only rendered text, never a variable id. |
| `hardcoded-price` scoped to the whole card | A card-scoped test asks "does this card use variables at all" rather than "is *this* literal backed by a variable". Measured false negative: keep a real card's price variable, add a sibling text element reading "was $99.99" — the card-scoped version reported 0 findings and the fabricated price would ship. Fixed by scoping element-by-element: each literal is judged against the specific element that carries it. |
| `foreign-price-variable` scoped per-element instead of per-card | The inverse mistake: a card showing a struck-through **foreign** price beside its own is the legitimate was/now comparison, verified on a real shipped card that sells its own product and additionally shows a rate from another plan, purchase binding correct throughout. Flagging that trains a user to ignore the whole finding family. This check stays card-scoped on purpose — the test is arity over the whole card (does it reference its own product's price variable **anywhere**), not presence of any one element. |
| Treating a `groupId` as a decidable variable-consumer relationship for products | Not this check's family, but the same root cause recorded under Variables below — see there. |

## Variables

| Check | Severity | Why | Calibration |
| :--- | :--- | :--- | :--- |
| `variable-no-consumer` — an explicit `setVariable` producer whose target is never read anywhere else in the flow | risk | probably dead state | **calibrated both ways** by injection: silent on all six tracked fixtures (no real flow in the corpus contains a `setVariable` action at all), fires on an injected orphaned `setVariable`, stays silent when a real consumer (a `var` predicate) reads it elsewhere |

`verify-config.py` already owns the reverse direction (a consumer with no producer);
this check is deliberately the other half, not a restatement.

### False-positive trap — Variables

| Trap | What would have shipped |
| :--- | :--- |
| Treating any element's `groupId` as a producer of `<groupId>.selectedOptionId` | Not decidable from the config alone. A product group's implied variable is `<groupId>.selectedProduct`, not `.selectedOptionId` (`onboarding-quiz-paywall.json`'s `products` group, `comparison-paywall.json`'s); a `tab-item` group's `<groupId>.selectedOptionId` is the selected tab's element ID, read only where a condition names it (`flow-generator`'s trap 30), and `tabs-paywall.json`'s three-member `tabs` group switches visible content natively with no reader; and a single `selectable` sharing a `groupId` with no other member is a plain toggle, not a choice with a reader to find (`onboarding-multilocale.json`'s one-member `notify` group). All three real shapes are fine, and no rule short of a fixture-specific exception separated them — so the check stays scoped to the one producer kind the config states unambiguously: an explicit `setVariable` action. |

## Localization

The flow is read through its localization catalog, so every value is checked where it is used.
A missing value and an **empty** one (`""`, `[]`, a paragraph holding only empty text) mean the
same thing in this format: the field falls back to the default locale's text. Both count as
**missing**, never as blank — `verify-config.py` warns on them per locale, and this family turns
the count into `missing-translation`.

A **link address** is left out of that count and its total, and out of `untranslated`: an
openUrl action's `url`, and any field whose default-locale value is a bare URL. A Terms or
Privacy link is the same in every locale on purpose, a locale without its own value opens the
default's, and `verify-config.py` forbids copying the default into the other locales. A blank
link value still counts as `empty-translation`. A field whose default-locale text has no
letters in any branch (a lone price variable, "50%") is left out the same way: the fallback
shows the same text.

| Check | Severity | Why | Calibration |
| :--- | :--- | :--- | :--- |
| `empty-translation` — a value is present and not empty by the catalog's rule, yet shows nothing (whitespace only, or no literal text, no `variable`/`token`/`image` node and no image or video address, and no non-empty branch if the value is a conditional-text `switch`) | blocker | a real user in that locale sees a blank field — nothing falls back, because the value is not empty | **calibrated both ways**: fires on an injected whitespace-only value, an all-empty `switch` and a whitespace video address, silent on a filled video value, counts an emptied value as missing instead, silent on all 43 real fields in `onboarding-multilocale.json`, on every other tracked fixture, and on conditional text |
| `locale-entirely-empty` — a declared locale has no values anywhere in the flow | blocker | a whole language was declared and never filled | derived from the coverage table; not present in the corpus, not yet proven to fire on real data |
| `missing-sibling-locale` — a language that at least one of the app's OTHER published flows offers is not among this flow's locales, codes compared ignoring case and reading `_` as `-` (`pt-BR` = `pt-br` = `pt_BR`) | risk | the audit cannot know the app's markets, but it can see that the rest of the app already speaks a language this flow does not | needs `--sibling-locales` (phase 3 fetches the other published flows); in the sandbox 10 of 11 flows are English-only and one is English plus Russian, so it fires only on a real gap. Tested both ways in `tests/test-navigation.py`. A language `missing-top-country-language` already names is left out, and a finding left with none is dropped |
| `missing-top-country-language` — one of the app's five top countries by revenue over the last three full months (each with at least 5% of it) speaks a language that none of this flow's locales serve. A country maps to one language (the table `growth-advisor` uses, plus Serbia); a country not in it is skipped. Locales match by main language, any case, `_` read as `-` (`pt-BR` serves Portugal), Norwegian `no`/`nn`/`nb` as one; Chinese by script (`zh-Hant`/`TW`/`HK`/`MO` against `zh-Hans`/`CN`/`SG`, a bare `zh` serves both). One finding, countries grouped by language with their revenue share | risk | the country is the app's money, and users there whose phone is set to that language see the default one; the audit cannot see device languages, so it says the country | needs `--countries` (the `analytics chart` revenue-by-country read in phase 3). Tested both ways in `tests/test-audit-flow.py` (top-5 cut, 5% floor, region and script matching, alias, unknown country, no revenue, an unreadable answer, the sibling dedup). The test accounts hold one app with revenue from more than one country and it has no flows, so calibration paired its real 18-month spread (US 46%, GB 6%, NL, UA, IT under 5%) with the 307 real flows' locales: silent on 256, fires once, on a French and Arabic flow with no English, correctly |
| `branch-differs-by-locale` — a conditional-text `switch` whose branches print the same text in one locale and different text in another (each locale's branches compared by which ones match, a branch with no text of its own read as the default locale's, variables part of the text); the builder's offer cases named in words, any other case by its number | question, answer only | users in one language see what users in another do not: "Start Free Trial" for everyone in one language, "Continue" without a trial in the others. Only the user knows which version is meant, so nothing is fixed before the answer | **fires** on 2 of 34 switch texts across 51 live multi-language flows: a non-trial paywall whose button reads "Continue" in every English case but promises "$0.00" for a trial in three other languages, and a plan title one language words two ways. **Silent** on the other 32 and on every tracked fixture. Tested both ways in `tests/test-audit-flow.py`. Not covered: two elements shown by opposite visibility conditions, and a switch nested inside a branch |
| `untranslated` — a value is identical to the base locale's text elsewhere in the flow | risk, grouped once per flow | may be a missed translation, may be a proper noun | **fires** twice on `onboarding-multilocale.json` (and twice on a live flow too) and **both hits are the brand name** (`Nimbus`/`Nimbus Plus` in the fixture, the app's own name and its paid tier in the live one) — correctly untranslated, so this can never be a blocker |

### False-positive traps — Localization

| Trap | What would have shipped |
| :--- | :--- |
| A literal-text-only presence test | Every price element's whole content is a single `variable` node with no literal text — a blank-text check flags every price on every paywall. A value counts as present if it carries text **or** a `variable`/`token`/`image` node. |
| Treating an empty `text` node as substantive | Counting a paragraph containing `{'type': 'text', 'text': ''}` as content makes the check miss its own injected empty-translation defect — a truly empty field slips through as "has a text node". |
| Reading a per-locale value as always richtext-shaped | **Three measured instances of one trap**, and the third is the worst: variable-only content (every price on every paywall reads as empty), a per-locale image object (`{id, url}`, no `type` — fired on two real fixtures), and a **conditional-text `switch`**, which is what a personalization payoff's copy is made of. That last one put a *blocker* on a real 6-screen onboarding, naming the three fields of its payoff — the read-only auditor blocking the exact screen `onboarding-teardown` exists to produce. The fix recurses the branches rather than accepting the type, so an all-empty switch still counts as empty. **Known limitation, labelled in the code:** `flat_text` still returns `''` for a switch, so conditional copy stays invisible to the `same`-as-base parity count and to every check that reads visible text except the two disclosure checks, which read `branch_text` (every branch) after `trial-terms-incomplete` fired on trial terms written inside a switch. Widening `flat_text` itself reaches the price checks, which are calibrated against measured false positives. |
| A per-locale **image** value read by the richtext-only walk | A per-locale image value is a bare `{id, url}` object with **no `type` key at all**, so a `type`-based substantive test sees nothing and calls a real, filled image asset empty. Measured on two real, working fixtures before the fix (`onboarding-quiz-paywall.json`, `vpn-timer-draft.json`). Fixed: a truthy `url` on the value also counts as present. |
| Treating any identical-to-base value as a defect | The only two untranslated values in the whole corpus are the brand name — correctly untranslated. `untranslated` is inherently judgmental, so it can never be a blocker and is never reported per-field: it is a count with up-to-4 examples, grouped once for the whole flow, and the human judges. |

## Navigation

What a quiz branch does with each answer. Branches are read off `conditional` actions whose
cases compare `<groupId>.selectedOptionId` with an answer's `customId`.

| Check | Severity | Why | Calibration |
| :--- | :--- | :--- | :--- |
| `dead-branch` — a branch names an answer ID that no answer in the question has | blocker | that branch can never fire: everyone takes the other path, silently | silent on all 23 real configs (tracked, raw and sandbox); fires when the quiz fixture's `rock` answer is renamed to `rock_music` |
| `branch-mismatch` — a branch leads to a screen NAMED after a different answer (Rock → "Rap") | risk | the likeliest reading is a swapped target | silent on all 23; fires when the quiz fixture's two targets are swapped |
| `fallthrough-to-answer-screen` — the "otherwise" path leads to a screen named after ONE answer while other answers also fall through to it | risk | those answers land on another answer's screen | silent on all 23; fires when a third answer is added to the quiz with no branch |
| `dead-end-screen` — a screen reachable from the first one with no navigate, Navigate Next (with a screen after it), Close Flow, purchase or custom action, branches and timer-end included; only when the flow has a Close Flow somewhere (a flow that never closes itself relies on the host app, `no-escape-in-flow`'s question) | blocker | Adapty's screen map says such a screen passes the publish check and strands users on a device | silent on every tracked fixture and all 36 local custom-action onboardings; fires on an injected Back-only screen and on a screen with no actions. silent in a flow with no Close Flow anywhere, including one whose only escape is Navigate Back, on a screen whose only button is a custom action, and on an unreachable screen (`verify-config.py` warns on those) |
| `leaves-before-purchase-result` — a Navigate, Navigate Next, Navigate Back or Close Flow (or a conditional with one in a branch) after a native purchase or a restore in the same action list, at any depth | risk | it runs on the tap, before the store answers, so people who cancel or whose payment fails move on too; what runs after the answer belongs in the action's results (`payload.onResult`). Flow Builder and publish warn the same way | silent on every tracked fixture and on a purchase routed through its success result; fires on an injected navigate or close after the quiz paywall's purchase. silent on a navigate before the purchase and after a web purchase, whose checkout leaves the app |
| `store-operation-in-outcome` — a purchase result or restore result that starts another purchase or restore | risk | Flow Builder does not allow it, so only a config written through the API carries it, and a second store sheet opens on its own | silent on every tracked fixture; fires on an injected restore inside a purchase's success result |

The results of a native purchase or a restore are ways off the screen like a conditional's
branches: `nav_graph` follows them, so a paywall whose success leads on is neither a dead end nor
an end screen, and the screen it leads to is reached. When one does lead on and nothing blocks,
**Check these yourself** names those screens and tells the user the app has to keep the flow
open when a purchase finishes; the config cannot show what the app's purchase handler does.

The end screens — reachable screens with nowhere further to go — are not a finding. Each one
reports itself to the app as the last screen, and a branching flow can have several, so once
nothing blocks, **Check these yourself** names them and tells the user to mark the onboarding
done on every one, or when the flow closes. A one-screen flow gets no such line.

### False-positive traps — Navigation

| Trap | What would have shipped |
| :--- | :--- |
| Counting the quiz's Next button as an answer | The builder makes the submit button a member of the answer group (caption "Button" in the quiz fixture, no `customId`). Counted as an answer, it "fell through" to the Hip hop screen and the correctly wired quiz reported a defect. The element that carries the branch on its own group is excluded. |
| Firing on every answer that has no branch of its own | Sending everyone past beginner to one "Accelerated path" screen is a design (the sandbox "Language onboarding" flow does exactly that). The two risk checks need a NAME signal — the target screen is named after a specific answer — or they stay silent. |
| Walking only top-level actions for reachability | A way off a screen reached through a conditional branch was invisible, so a paywall whose close button lived behind a branch read as a trap. `nav_graph` now follows branches. |
| Counting a web purchase's results as routes | A web purchase reports only whether the checkout opened, so its results are never compiled and Flow Builder drops them on load. Followed, they would make an unreachable screen look reached. `_runs_in` skips them in every walk. |
| Counting Navigate Back as a way forward | Back only returns to the screen that led here; Adapty's screen map counts a Back-only screen as a dead end. |
| Counting a custom action as a dead end | Adapty's own pattern for a step that depends on the app (signing in) ends the flow on a custom action and lets the app close it, and a purchase already counts although the flow does not close itself after one either. Calling it a dead end would also put a blocker on every advisory `signup-wall` screen. What the app does with the action is `custom-action-unconfirmed`'s question. |

## Placeholders

| Check | Severity | Why | Calibration |
| :--- | :--- | :--- | :--- |
| `placeholder-copy` — anchored match on `lorem ipsum`, `your … here`, a bare `text`/`title`/`subtitle`/`button`/`label`/`heading`/`placeholder`, `TODO`/`TBD`/`FIXME`, or `placeholder text` | risk | unfinished copy shipping to users | **0 false positives over 5 live flows / 169 localizable fields** and over all six tracked fixtures; fires on injection (`Lorem ipsum…`, `TODO write this`, `Your headline here`) — not yet proven to fire on a real flow |
| `flow-untitled` — the flow's dashboard name is `Untitled`/`Untitled flow`/`New flow`/blank | question | usually means the flow was never named | fires on one live flow; silent once the name is anything else |
| `publication-failed` — the flow's dashboard `--status` is `publication_failed` | question | the flow failed to publish and no local check here explains why; never invents a cause (the reason, when the API sends one, is `transform_error` in the `flows config get` envelope -- quote it, do not derive it) | fires on any `--status publication_failed` run (measured against a live flow in that status); silent on every other status |
| `fake-carousel` — a hand-built indicator row (dot `stack`s, a pill active dot, small `Circle`/`DotOutline` icons, or a text node of bullet glyphs) with no `carousel` on the screen; or, dotless, a horizontal row of equal fixed-width cards wider than 430pt | risk | a slider faked as a static card ships one frozen slide, does not swipe, and the dots never move — it publishes, renders and passes every other gate | silent on all 12 real configs (7 tracked + 5 raw) and on `reviews-carousel.json` itself; fires on all 7 fake shapes rebuilt from that fixture (`tests/test-fake-carousel.py`). **A step indicator is excluded**: the same row on two or more screens with the active marker in a different place on each is progress ("step 2 of 3"), not a frozen slide — a real onboarding's "Progress dots" fired three times before this. A fake copied unchanged onto two screens keeps its marker in one place and still fires |

### False-positive trap — Placeholders

| Trap | What would have shipped |
| :--- | :--- |
| A bare word match instead of an anchored one | "Sample a new workout every week" is legitimate copy — `sample` alone cannot be a signal. The vocabulary is anchored (`lorem ipsum` as a phrase, `your … here` as a phrase, whole-word `TODO`/`TBD`/`FIXME`, and a handful of bare structural nouns matched only as the **entire** stripped string) so a real sentence containing one of those words in passing never matches. |
| Keying a dot on `width == height` | The **active** dot is very often drawn as a wider pill. With one pill among three, only two equal dots remain — which is how the shape in the original bug report passed a check written against three identical dots. Height anchors the test instead, and width may run to 3× it. |
| Counting any small icon as a dot | `ue-review` ships a five-`Star` rating row, so a size-only test would fire on every review card in the corpus. The icon test is name-scoped to `Circle`/`Dot`/`DotOutline`. |

## Fonts

Adapty does not send custom fonts to the device: the app bundle carries every face, and the
flow finds each one by the names in the Builder's font settings. A name that does not match
draws SF Pro or Roboto **silently**, and every Builder preview still looks right, because the
preview draws the uploaded file. The naming rules are the "Add the font files to your app's
bundle" section of https://adapty.io/docs/using-custom-fonts-in-flow-builder.md. Each font is
read face by face (`faces[]`; an older `_meta.fonts` entry with no `faces` is its own face).
Each check is one finding listing every face it applies to, since the user fixes them all on
one settings screen.

**The names come from the app when `--fonts` is given.** `--fonts` is the `fonts list --json`
answer, the record publishing reads; the checks then cover every family the flow names (by id,
or by a name exactly one family has, trimmed and in any case, as publishing resolves it) or
copies into `_meta.fonts`. Without it (MCP only, or a CLI with no `fonts` topic) they read
`_meta.fonts`, a copy that the next Builder save or `flows publish` refreshes and that can be
older than the app's record; only then does each name finding add "save this flow in the
Builder and audit again".

**Every fix goes to the font (its settings, Edit custom font, or `adapty fonts faces update`),
never to a flow edit,** and never to a publish: a publish releases every pending draft edit
before the audit is answered. All six route to "yours to do in the Adapty dashboard".

| Check | Severity | Why | Calibration |
| :--- | :--- | :--- | :--- |
| `android-font-name` — a face's `androidName` fails `^[a-z0-9_]+$` (empty included); skipped when `--stores` is given without `android`, kept when the stores are unknown | blocker | Android finds the face by its `res/font/` file name, which allows only lowercase letters, numbers and underscores | **fires** on both tracked fixtures that carry fonts, as true positives: `comparison-paywall.json` (`Inter SemiBold`, `Inter Medium`, `Inter Regular`) and `vpn-timer-draft.json` (`AvenirNextCyr-Bold`, `ClashDisplay-Semibold`, `Avenir-Heavy`, `Avenir-Roman`); fires on injected `Inter-Medium`, `InterMedium`, `inter-medium`, empty. **silent** on `inter_medium` and on the five fixtures without fonts |
| `ios-font-name` — the face's `iosName` differs from the PostScript name (name ID 6) in the file at its `url`. For a variable file, only when the `iosName` is Android-shaped | blocker | iOS finds the face by the PostScript name stored in the file | **fires** on 4 of 7 real faces in `tests/fixtures-raw/` (the three Inter files say `Inter18pt-SemiBold`/`-Medium`/`-Regular`; one Avenir file says `AvenirLTStd-Roman`). **silent** on the other 3 (`AvenirNextCyr-Bold`, `ClashDisplay-Semibold`, `Avenir-Heavy` match their files) and on an injected matching face, both CFF (`OTTO`) and TrueType |
| `variable-font` — the file has an `fvar` table | question | Adapty makes one face per named style; a face's iOS name can legitimately be an instance's name, not the file's, so the file alone does not settle it | fires on an injected variable file; no real fixture has one |
| `duplicate-ios-font-name` — two different `_meta.fonts[].id`s share one `iosName` | risk | the iOS name must be unique across the app; one font draws in the other's typeface | fires on injection; silent when faces of **one** font share a name (one variable file's faces) and on every fixture |
| `font-file-unread` — a face's file cannot be downloaded, is not an sfnt/TTC file, or declares no PostScript name | question | the degrade path: the iOS name is unchecked, the run goes on | fires on both fixtures above (their urls are sanitized to `example.invalid`), on a 404 and on a non-font body; the run still exits 0/1, never 2 |
| `font-names-unchecked` — a text, span, state or preset names a custom font (by id or by family name) that `_meta.fonts` lacks; with `--fonts`, one that no family of the app answers to | question | without `--fonts`: publishing resolves it against the app's own fonts, but the flow carries no copy of its names to check, and a config written through the CLI or the API often carries none. With `--fonts`: publishing will not find it either and refuses the flow (`missing_flow_font_meta`) | fires on a fixture with `_meta.fonts` emptied and on a reference by family name; with `--fonts`, fires on an empty app font list and is silent when the copy lacks a font the app has or the reference is by family name; **silent** on every tracked fixture |

The `font_face_missing_ios_name` publish refusal (no `iosName` on a face a text draws with) is
not checked here: `flows config validate` reports it.

### Traps — Fonts

| Trap | What would have shipped |
| :--- | :--- |
| Comparing a variable face's iOS name with the file's PostScript name | Name ID 6 is the default instance's name; a Bold face of the same file is correctly named after its own instance, so the plain comparison would block every variable font but its default face. A variable face fires only when its iOS name is Android-shaped (the Android name copied across, which no PostScript name looks like); everything else is the `variable-font` question. |
| Treating a missing download as a clean font | A silent skip reads as "fonts checked". The unread faces become one question naming them, with the Font Book step. |
| Sending the fix to a flow edit | `_meta.fonts` is overwritten by the app's font record on the next Builder save or `flows publish`, so an edited name would revert. |

## Layout

An adaptive container (`props.layout.adaptive` on a stack) turns between a column and a row on a
wide window, and the app's Adapty SDK draws it. The published flow schema owns the SDK numbers,
in the description of `$defs.LayoutAdaptive`; `ADAPTIVE_AS_DESIGNED`, `ADAPTIVE_TURNS` and
`ADAPTIVE_ANDROID_LAYER` copy them, and `tests/test-audit-flow.py` compares the copy with the
published text. Below them publishing, `flows config validate` and the device all stay quiet.

| Check | Severity | Why | Calibration |
| :--- | :--- | :--- | :--- |
| `adaptive-needs-newer-sdk` — `--sdk` names a version below `ADAPTIVE_AS_DESIGNED` for a platform; below `ADAPTIVE_TURNS` (or, on Android, `ADAPTIVE_ANDROID_LAYER` for a block under a `fixed` or `absolute` position) the message says phone layout, between the two "may lay it out differently". One finding per platform; skipped for a platform `--stores` leaves out | risk | either way the screen works, only the wide layout is off until the app updates; never a blocker or a question, so it does not move the verdict | **silent** on every tracked fixture at SDK 1.0.0 (none has an adaptive container), at iOS 4.6.0 / Android 4.5.0 and above, and on an adaptive in a state override only (ignored on publish). **fires** on containers injected into `onboarding-permission-primer.json` (one in the content, one in the footer): phone layout for both at iOS 4.3.2 and Android 4.0.5; "may differ" for both at iOS 4.4.0 and 4.5.9 and at Android 4.2.1 and 4.4.9; at Android 4.2.1 phone layout for an `absolute` one or one under a `fixed` ancestor, "may differ" again at 4.3.0; iOS has no layer rule; on a container in a component a screen places, as on the screen (silent when no screen places it) |

Without `--sdk`, a flow with an adaptive container gets one check-it-yourself line with the
versions for each platform it ships on, from the same constants, and no finding.

Other kinds an older SDK draws differently are rows of `SDK_FLOORS`: what the kind is, its floor
per platform and what an older app shows. A builder feature an older SDK draws differently adds
its row there, with the floor flow-generator's reference gives it.

| Check | Severity | Why | Calibration |
| :--- | :--- | :--- | :--- |
| `drawn-by-newer-sdk` — `--sdk` names a version below the `SDK_FLOORS` floor of a kind the flow draws: an `image` or `video` with a `fade` publishing draws, a `text` whose own `color` is a gradient (not under an `sdk.version` visibility, its own or an ancestor's: the flow already gives an older SDK its copy), a `custom-element`. One finding per platform naming each kind by screen; skipped for a platform `--stores` leaves out. Without `--sdk`, one check-it-yourself line with the floors | risk | the screen works, only that part looks different until the app updates; never a blocker or a question, so it does not move the verdict | **silent** on every tracked fixture at SDK 1.0.0 (none has these kinds), at iOS 4.4.0 / Android 4.8.1, on a fade publishing skips (an unknown edge, length 0 or `true`, a bare string), and on gradient text under an `sdk.version` visibility. **fires** on each kind injected into `onboarding-permission-primer.json` alone and all four together at iOS 4.3.2 and Android 4.3.0 |

### Traps — Layout

| Trap | What would have shipped |
| :--- | :--- |
| A `question` when the version is unknown | Every adaptive flow would read "Almost ready" though nothing in it is wrong; the version is the app's business, so it is a reminder, not a pending item. |
| Firing only below the "turns" minimum | The builder tells the author which SDK lays the block out as designed; an app between the two minimums would pass the audit while laying the block out differently from the preview. |
| Guessing which footers the Android 4.3.0 rule hits | The schema names a hug footer of a flat or hero screen; the config does not say how the transform service lays out a screen. A footer block between `ADAPTIVE_TURNS` and `ADAPTIVE_AS_DESIGNED` on Android is reported as "may lay it out differently", which is true whether it keeps the phone layout or not; only `fixed` and `absolute` positions, which the config shows, are reported as the phone layout. |
| Asking for the "turns" minimum | The fix would leave the block laid out differently; it names the "as designed" version. |

## Download size

The app downloads the whole SDK config of a flow before its first screen shows. The server
measures that download at each publish and marks it heavy (`config_size.is_heavy`); the audit reads
the mark through `flow-generator`'s `weigh-config.py` (`measure`), the one owner of the size
sentence and its fix, and keeps no threshold of its own.

| Check | Severity | Why | Calibration |
| :--- | :--- | :--- | :--- |
| `heavy-download` — the `live` row's `config_size.is_heavy` is true. The message and fix are `measure`'s; on a `dirty` flow it adds that the unpublished changes are measured at their publish | risk | the flow works and opens late; a publish is never refused for it, so it is never a blocker or a question | **fires** on a heavy 5-language live row (SDK update first) and on `is_heavy` true at 100 KB. **silent** on `is_heavy` false at 1.2 MB, a heavy `previous` row, a draft, a `null` size, an empty history, and without `--versions`. A draft, a `dirty` flow, an unreadable history and a copy without `flow-generator` get a "Check these yourself" line instead, and the audit still runs |

### Traps — Download size

| Trap | What would have shipped |
| :--- | :--- |
| Weighing the builder config instead | The download repeats an image's preview for each element that shows it; a weigh of the file on disk would call it light while the app waits on hundreds of KB. |
| Reporting the draft or an older version | The draft has no size until it is published, and an older version reaches nobody; only the live row is what users download now. On a `dirty` flow the finding is about the published version, and the draft's own size is known at its publish. |
| A threshold in the script | The server and the Flow Builder would move one day and the audit would not; `is_heavy` is the only verdict. |

## Delegated, not reimplemented

These already live in `skills/flow-generator/references/verify-config.py`. `flow-audit`
**runs it and reports its output** — a second implementation of any of these inside
`audit-flow.py` is a defect in this skill, not a redundancy.

The transformer-refusal rows below are why phase 4 runs the local gates *before*
`flows config validate`: the service lists one stage's problems at a time, so a document with
defects in several stages costs a network round trip per stage, where `verify-config.py` names
them all in one local pass.

| Check | Owner |
| :--- | :--- |
| screens unreachable from `screens[0]` | `verify-config.py` (graph-based, strictly better than a naive "never an explicit `navigate` target" pass — `navigateNext` makes the graph implicit) |
| missing locale key (per field) | `verify-config.py` |
| empty image `values` map, non-string asset id | `verify-config.py` |
| bound-but-undeclared product, `const`-purchase declaration | `verify-config.py` |
| conditional-branch parity, variable-node parity, stray locale values | `verify-config.py` |
| unresolved/un-prefixed timer token name | `verify-config.py` (timer-token prefix check) — Variables' `variable-no-consumer` deliberately does not restate this |
| condition expression shape, incl. `assign`-as-a-condition | `verify-config.py` (a port of the transform service's own walker, shared by `invalid_visibility_condition` and `invalid_state_condition`) |
| condition variable resolving to no producer | `verify-config.py` (`unknown_variable_ref` — the publish refuses an undeclared id in a condition and in rich text alike) |
| action payload required fields | `verify-config.py` (`invalid_action_payload`, all eight action families) |
| carousel with no slides; tab-items disagreeing on a group; a tab group that is not `single_choice` | `verify-config.py` (`empty_carousel`, `mixed_tab_group_ids`, `wrong_tab_selectable_group_type`) |
| a localizable `content`/`placeholder` value that is not a string, block array or switch | `verify-config.py` (`invalid_localized_rich_text`) |
| one text referencing two distinct product anchors | `verify-config.py` (`mixed_product_targets_in_text`) |

## Known limitations

Stated plainly, with why each was not fixed:

- **A currency literal in the SAME element as a price variable is unreported.** The
  guard is narrower than it sounds: `hardcoded-price` judges each element against its
  own blob (see `check_price_integrity`'s scoping comment), so a literal only goes
  unreported when it shares an element with a variable node. A literal in a *sibling*
  element still fires — including a savings figure like "Save $20" written next to
  (not inside) the price variable's own element, a reproduced false positive: the
  message reads "$20 is written into the copy instead of coming from a price
  variable", which is misleading for copy that was never claiming to *be* the price.
  The message is worded to avoid asserting that (see the check's row below); the
  scoping gap itself is unfixed because the corpus has no real instance of the actual
  defect (a literal in the *same* element as its own variable) to calibrate a
  narrower rule against.
- **A literal split across two adjacent text elements is unreported.** Pre-existing regex
  boundary — `MONEY_RE` matches within one element's blob, not across sibling elements.
- **Currency coverage is `$ € £ ¥ ₹ ₽` plus `USD`/`EUR`/`GBP`/`RUB`/`INR`.** CHF, PLN, CZK,
  UAH, BRL, TRY, KRW and the Nordics are absent from `MONEY_RE`.
- **`variable-no-consumer` recognises only explicit `setVariable` producers**, so an unused
  `groupId`-based selector goes uncaught (see the Variables trap above for why that scope
  is deliberate, not an oversight). No `setVariable` action exists anywhere in the corpus,
  so this check is exercised only by injected cases, never by a real fixture.
- **`1yr` with no separator does not match the period vocabulary** — the digit-unit
  separator pattern (`[\s-]*`) still needs the unit spelled as a recognised token; a bare
  `yr` glued to a digit with nothing between falls through.
- **The renderer's dead-affordance merge recovers the affordance list by parsing
  `check_triggers`'s own message text** (`DEAD_AFFORDANCE_RE`), so it is coupled to that
  wording — changing the dead-affordance message without updating the regex degrades the
  merge to unmerged output rather than crashing, which is the safe failure direction but
  is worth knowing about before editing either string.
- **Unknown CLI flags are silently accepted as boolean** — `parse_args` treats any
  unrecognised `--foo` as `flags['--foo'] = True` rather than rejecting it, so a typo'd
  flag (`--catalgo`) is silently ignored rather than reported as a usage error.

## The rule

A check ships only when it is **silent on every fixture in the corpus and fires on an
injected instance of its own defect.** Being silent on real data proves nothing about
whether the check works at all; firing only on synthetic data proves nothing about
whether it will misfire on something real. Every check in this document earned its
place by clearing both.
