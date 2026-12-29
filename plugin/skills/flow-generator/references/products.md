# Products — ids, binding, and the CLI

A flow references products by UUID and the Flow Builder binds them. Where a correct id comes
from, what the builder rewrites when the user attaches products by hand, and how to create a
product when none suitable exists.

Structure and the referential invariants live in [`flow-schema.md`](flow-schema.md) —
invariant 4 (`product` element declared in `_meta.screens.<screenId>.products[]`), invariant 5
(price variables name a declared product), trap 4 (product variables are referenced, never
declared in `variables[]`). Not re-derived here.

## Where product ids come from

A flow's `props.product.id` is the same Adapty product UUID that `adapty products list`
returns — **the same namespace, verified**: a UUID taken out of a real flow export resolved
through `adapty products get`, returning that product's title, period and store bindings.

```
$ADAPTY auth status                             # local only, no network
$ADAPTY apps list --json
$ADAPTY products list --app <UUID> --json       # --page-size max 100, default 20
$ADAPTY products get <PRODUCT_UUID> --app <UUID> --json
```

`--app` is required on everything except `apps list`. Never invent a product UUID and never
carry one over from another user's export — read it from `products list`, or ask. **The product
and offer ids in a template, a reference flow or another app's export are placeholders:** replace
every one with this app's before a save or a file handed over: the publish refuses an id the app does not have. A `flows duplicate --to-app` copy has none: it removes them,
and you bind this app's products
([history.md → Copy a flow to another app](history.md#copy-a-flow-to-another-app)).

**Changing a bound product's id changes every place it appears:** the `<productUUID>.prod_price_*`
variable ids, `productRef` targets, the screen's `products` registry (whose `_meta` declaration
`flowkit.predeclare()` re-mints), and the `offerId`s, which belong to the old product (take the
new one's from `product-offers list`). One left on the old id fails the publish.

**The selection is a dialogue, not a lookup.** [build.md → Products](build.md#products-catalog-first-store-ids-second-create-last) owns the order — list, ask which,
ask for store ids only if none fit, create last — and this page owns how to present the choice:
one line per product with **title, period, and which stores it binds** (`products get` for the
detail), because period and bindings are what the user needs to recognise their own product, and
period is what the price variables will be checked against. If they name a product that is not in
the list, that is the store-ids conversation, not a guess. **A silent pick from the catalog is the
same defect as an invented UUID with better odds** — a "plausible" pick works only when the app
has one obvious set.

**Provenance — required reading before you trust a flag on this page.** The flags match
`--help` on `adapty/0.3.0` and **are unchanged on 0.6.0**. The `products create`
rules below — store bindings optional to the CLI, and `--android-base-plan-id` with
`--android-product-id` — come from the command's source in `adaptyteam/adapty-cli`
(`src/cli/commands/products/create.ts`). Note also that `--help` is not a reliable command inventory: it can omit
`flows config validate` and `flows config preview` entirely on a version where both exist.
So on any newer CLI, re-check against each command's own `static flags` declaration — in
`adaptyteam/adapty-cli`, or in the installed package's `dist/commands/`. Do not treat this page
as ground truth for a version you have not checked.

And check *which* CLI you are invoking: a command or flag documented here that is missing is
missing only as [SKILL.md → The CLI surface](../SKILL.md#the-cli-surface) defines it.

## Where offer ids come from

An `offerId` in a flow is the **Adapty offer id**: the `id` that `product-offers list` returns.
Never the store's code in `store_offers.<store>.offer_id`, though that field carries the name of
`flowkit.product()`'s parameter. Verified: every offer bound in a set of real flows was the `id` of
one of its product's offers.

```
$ADAPTY product-offers list --app <UUID> --product <PRODUCT_UUID> --json   # all offers, one page
```

Run it for each product on the screen whose `offers_count` in `products list` is above 0. Each
offer has `id`, `title`, `offer_type` and `store_offers`, keyed `app_store` and `play_store`. Show
the user one line per offer (title, type, stores) and bind the one they name; a title that matches
the ask ("7-day free trial") is the match.

**Which offers a screen binds.** One binding serves both stores, and the offer's store sides
decide what each store gets:

| The offer | On the card |
| :--- | :--- |
| An App Store free trial or intro price, set on the product in App Store Connect | **No offer.** The App Store applies it to eligible buyers by itself, and `offer_*` and `is_free_trial` read it on a base binding. Adapty does not list it unless it created it while pushing the product, and it is never linked in Adapty, so ask whether the product has one |
| An App Store promotional or win-back offer | Its `id` |
| Any Google Play offer, a free trial included | Its `id`. Without it Android buyers get the base plan with no offer. The list shows a Google Play trial as `promotional`, or as `introductory` when Adapty created it |

**An offer with no App Store side leaves iOS on the App Store's own trial.** Binding a Google Play
trial does not take a trial away from iPhone buyers: with no promotional or win-back offer to
apply, the iOS SDK applies the product's introductory offer to anyone eligible (iOS SDK 4.3.1,
`PaywallProduct+offers.swift`). So an iOS trial is never fixed by adding an App Store id to that
Adapty offer; it lives in App Store Connect, and whether the product has one is a question for the
user.

**No matching offer:** ask whether the store already has it. Not yet: offer to create it there
through `adapty-integration`, whose `product-offers push` makes the store offer and its Adapty
offer in one step, and bind it once `product-offers list` shows it. Already in the store: link it
on their yes, with the store offer id they give you, behind the same confirmation as
`products create`:

```
$ADAPTY product-offers create --app <UUID> --product <PRODUCT_UUID> --title "<title>" \
  --type promotional --android-offer-id "<STORE_OFFER_ID>"
```

`--type` is `promotional` for every Google Play offer, trials included; `win_back` is App Store
only and takes `--ios-offer-id`. Never `product-offers update`: it rewrites an offer a live
paywall or flow may already sell, and offers are deleted only in the dashboard.

**Nothing on the server checks these ids.** `flows config validate` answers `valid: true` for a
store code as `offerId`, for an offer id the product does not have, and for a product id the app
does not have. `verify-config.py` refuses an `offerId` that is not an Adapty offer
id, and `gates.sh`, given the app id, reads `products list` and `product-offers list` and stops on
a product or offer the app does not have.


## The builder owns product binding

A real round trip — the agent writes a flow, the user attaches products in the Flow
Builder, the flow is re-exported:

| Field | Written by the agent | Returned by the builder |
| :--- | :--- | :--- |
| `props.product.id` | the id the agent chose | **rewritten** to the attached product |
| price `variableId` | keyed to the agent's id | **rewritten** to match |
| `_meta.screens[].products[].flowProductId` | copied from another export | **regenerated** |
| element ids | the agent's own | **preserved byte-stable** |
| `screens[].products` | absent (the round-trip predates it) | **materialized** from the screen's usages — see [the screen registry](#the-screen-registry-owns-the-declaration) |

Consequences, and this file is the authority on all of them:

- **Never copy `_meta.screens[].products[]` from another flow or export.** On a flow you are
  rewriting, carry the live block through untouched: it can hold pairs your rewrite does not know
  about, component-owned bindings among them, and regenerating drops them. On a flow you authored,
  derive it with `flowkit.predeclare()` — *Declare the products yourself*, below.
- **Carry `screens[].products` forward on the same terms as `_meta.screens`**, for the same reason:
  it is builder-owned, it can hold pairs your source never mentions, and dropping it is silent.
- **`flowProductId` is screen-scoped.** Derive it per screen; the same product on two screens has
  two different ids, and an id is wrong the moment the screen id differs.
- **Price variables self-heal on attachment.** A wrong `product.id` is repaired by the human
  step rather than shipped as a broken paywall — the builder rewrites the id and every price
  `variableId` keyed to it. So worry less about id accuracy and more about the two failures the
  builder does *not* repair: a screen nobody attaches, and a period that disagrees with its
  price field (below).
- **A `product` element with no product attached is a documented publish blocker**:
  <https://adapty.io/docs/flow-common-issues.md>. Say in your report which screens need an
  attachment pass before the user tries to publish.
- **And until they are attached, `validate` holds back the actions**:
  [validate.md → An earlier stage hides the products](validate.md#an-earlier-stage-hides-the-products).
- **Builder-owned means do not OMIT it either, not just do not author it.** `config update`
  replaces the whole config, so a script that regenerates a config from source and emits
  `_meta.screens: {}` **destroys attachments the user made in the builder** — a live block can
  declare Product + Offer pairs your source never mentions, so the next publish fails with a 422
  and the user has to redo the pass. Rewriting from a source whose `_meta.screens` is empty
  clobbers any attachment made before the write. **On every regeneration,
  re-read the live config and carry `_meta.screens` forward** for every screen that still exists
  (`tests/preserve-builder-state.py` does this). A screen you deleted legitimately loses its
  declarations — say so rather than dropping them silently.
- **And it is enforced, not merely documented.** A config with two `product` elements and
  an empty `_meta.screens` **saves without complaint** and then fails the publish transform with
  **HTTP 422** — `flow._meta.screens["scr_duoPay"].products is missing flowProductId for product
  "68c96b3c-…"`, naming both the `_meta` path and the `props.product` path that required it. So the
  missing `flowProductId` is a hard stop at publish time, which is exactly why a declaration must
  be **derived** — `flowkit.predeclare()` — rather than invented or omitted.

### VERIFIED ON DEVICE: a second price-variable form that tracks the selection

A second form exists — `<groupId>.selectedProduct.<field>`, e.g.
`products.selectedProduct.prod_price` — resolving against a `product`-typed selectable group
rather than a specific product.

**Confirmed in the Adapty app:** a root-level line reading `plans.selectedProduct.prod_price`,
placed *outside* both product cards, resolved to a real price and **changed as each card was
tapped**. So it re-resolves on selection rather than binding once, which makes it the correct way
to write a "then $X — cancel anytime" line under a set of plan cards. Authoring it is fine.

Still true: never convert a `<productUUID>.prod_price_per_*` reference into it, or the reverse.
They answer different questions — one names a fixed product, the other follows the user.

### A price variable REQUIRES a `product` element on the screen — even with no plan card

Buying and declaring are different things, and only declaring makes variables resolve.

The chain, end to end:

1. A price variable `<productUUID>.prod_price` resolves against **that screen's declared
   products** — nothing else.
2. Declarations live in `_meta.screens[<screenId>].products[]`, each with a `flowProductId`.
3. The Flow Builder writes those, and it builds them from **the screen's `products` registry**,
   not from element props directly. Attaching a product to a `product` element is what puts the
   pair in the registry; the registry is what reaches `_meta`. A screen with no registry of its
   own has one materialized from its product usages, which lands in the same place — see
   [the screen registry](#the-screen-registry-owns-the-declaration).
4. So a screen with no `product` element and no declaration you wrote into its `_meta` entry
   yourself ([below](#declare-the-products-yourself-and-a-new-flow-previews-on-a-device-immediately)) has nothing to resolve the variable against.

The failure is explicit once you publish:

```
Unknown Product Id
Rich-text variable "<uuid>.prod_price" references unknown product or product group "<uuid>"
```

**A `const` purchase payload does not help.** It buys the product, but it needs a declaration of
its own ([below](#a-purchase-can-bind-a-product-with-no-product-element)) and gives the builder no
element to attach, so a screen whose CTA carries a `const` purchase still cannot resolve a price
variable.

**So: if a screen shows a price, give it a `product` element, whatever the design looks like.**
A single-plan paywall with no visible picker still wraps its price block in one — give it the
`groupId` of a `product`-typed group and `default: true`, and it renders exactly like the plain
stack it replaces while giving the builder something to attach. The price block goes *inside*
the element — never an empty `product` beside it, which the builder draws as a 1x1 box
([patterns.md](patterns.md), "A single-plan screen"). Evidence for the shape: in the one
verified export that uses price variables, **every** price-variable holder sits inside a `product`
element's subtree.

**Binding `product.id` on the element is enough — the builder declares it when it SAVES the
flow.** Not when it opens one. Measured across two flows: an edit in the builder (status → `dirty`)
declared the products, and so did publishing (status → `published`), each minting the
`flowProductId`s and leaving the bindings untouched with **nobody re-picking anything**. But merely
opening a flow and hitting *preview on device* saves nothing, so at that moment the declaration is
still absent and the preview fails.

So the division of labour is:

| | |
|---|---|
| An agent can | bind `product.id`, set `groupId`/`default`, wire `<group>.selectedProduct` |
| An agent can also | derive `_meta.screens[].products[]` and write it — `config update` does not synthesize the block, so send it yourself (below) |
| The builder does | declare the products on open, minting a `flowProductId` for each |
| The builder also does | materialize `screens[].products` on open — carry it forward, never author it from scratch |

`flowProductId` is a UUIDv5 over `screenId:productId` — or `screenId:productId:offerId` when the
binding carries an offer — hashed with an **empty namespace**. The builder mints it in a
code path it marks frozen:

```js
flowProductId: getUuid(`${screenId}:${offerId ? `${productId}:${offerId}` : productId}`)
```

Call `flowkit.flow_product_id(screen_id, product_id, offer_id=None)`. Do not substitute
`uuid.uuid5(uuid.UUID(int=0), name)`: Python prefixes sixteen zero bytes where the builder
prefixes nothing, so it returns a different id.

**Publishing never recomputes the id.** It needs each `flowProductId` non-empty
(`invalid_flow_product_meta`), once per screen (`duplicate_flow_product_meta`) and once in the
whole flow (`duplicate_flow_product_id`). So a fetched flow whose ids do not match the formula
publishes as it is: keep them. The formula is for the ids you write.

### The screen registry owns the declaration

> Read in the builder source, not yet
> confirmed against a live flow. The three exports this skill is pinned to are v9 and carry no
> registry, so nothing here contradicts what they show.

Every screen owns a Product + Offer registry, `products`, sitting beside `elements` and
`selectableGroups`:

```json
{"id": "scr_x", "products": [{"id": "<product-uuid>"},
                             {"id": "<product-uuid>", "offerId": "<offer-id>"}]}
```

It is **not** `_meta.screens[<id>].products[]`, and the two are worth keeping straight: the
registry holds bare pairs, `_meta` holds the minted `flowProductId`s, which publishing requires
unique.
The registry is where `_meta` comes from, read from the builder's source: `_meta` is built from
`screen.products` alone, and element props do not feed it (an element's
`props.product.id` is read only for a global component). So a `product` element whose id is
missing from the registry contributes nothing to `_meta`. The builder keeps the two in step whenever a human attaches a product, so that
mismatch is not a state the UI produces — it is one **you** produce, by writing a partial registry
over a flow whose elements say otherwise.

**An absent key is materialized from the screen's own product usages**, by
`normalizeScreenProducts` at read time and by migration 012 at load — which is the safety net
under a flow that predates the registry, not a licence to leave it out of one that claims to have
it. A document stamped `schemaVersion: 12` says it has been through migration 012, so the
migration does not run on it and the key is yours to write.

Three rules follow, and the last is the one that costs work:

- **Do not hand-write the registry; derive it from the screen.** `flowkit.screen()` emits it from
  the same walk the builder uses — `product` elements and `const` purchase payloads, in first-seen
  order — so the pairs come from the document rather than from what you remembered to declare.
  `flowkit.screen_products()` is that walk on its own, which is also how you feed
  `predeclare()` without listing the products twice:

  ```python
  scr = fk.screen('scr_x', nodes, caption='Plans',
                  selectable_groups=[{'id': 'plans', 'type': 'product'}])
  meta = fk.predeclare('scr_x', scr['products'])
  ```

  A registry assembled by hand from memory is how a binding goes missing, and nothing downstream
  reports it: the screen renders, and the product it forgot is simply not declared. A product the
  screen only reads (a crossed-out price of a second product) has no binding to walk: name it in
  `fk.screen(..., read_products=['<id>'])`, or its price draws as the raw token.
- **Never write `"products": []`.** An existing array is authoritative — *"Existing arrays are
  authoritative: sanitize invalid entries and deduplicate exact pairs, but never rebuild them from
  references"* — and migration 012 skips any screen that already has the key, *"including an
  explicit `[]`"*. An empty array is not a neutral default. It declares that the screen has no
  products and suppresses the materialization that would otherwise cover you. Absent and `[]` mean
  opposite things.
- **Carry the registry forward on a rewrite, per screen, exactly as you carry `_meta.screens`.**
  An entry can have no usage anywhere on the screen — the export prune keeps *"known catalog
  products … even with zero usages"* — so a product someone added through the Add-product dialog
  before wiring an element is real, declared, and invisible to any walk of the elements.
  `tests/preserve-builder-state.py` does both.

What the prune removes, for completeness: entries that are **both** unknown to the product catalog
**and** unreferenced on the screen — Figma-import and AI placeholder ids. Unknown-but-used entries
stay, deliberately, so publication still fails loudly rather than quietly dropping a binding.

### A product reference is structured, and an offer is part of it

A dotted variable id cannot say which offer it means. `<productUUID>.offer_price` names a product
and stops there, so a product bound with an offer and the same product bound without one are the
same string — and the offer-bound one fails to publish. The structured form carries the offer:

```json
{"type": "variable", "attrs": {"variableId": "<uuid>.prod_price",
                               "productRef": {"target": {"kind": "product", "id": "<uuid>",
                                                         "offerId": "<offer-id>"},
                                              "field": "prod_price"}}}
```

Two shapes, and the difference is not cosmetic. **Rich text dual-writes**: `attrs.productRef`
goes beside `attrs.variableId` and the string stays, because readers that resolve through the
string catalog still need it. **A DSL operand is replaced**, because an expression has one type —
a `{"type": "var"}` becomes `{"type": "productRef", "target": …, "field": …}`. The target is
either `{"kind": "product", "id", "offerId"?}` or `{"kind": "selected", "groupId"}`, exactly
those keys, no empty strings, and `offerId` **omitted** rather than empty for a base binding.

**You do not write these by hand.** Keep writing `fk.Var('<uuid>.prod_price')` and
`fk.ref('<group>.selectedProduct')`; `flowkit.screen()` resolves them against the screen's own
bindings once the screen is assembled, which is the only point where the offer is knowable. Bind
the offer where the product is bound:

```python
fk.product(card, product_id='<uuid>', group_id='plans', offer_id='<offer-id>', default=True)
```

**Where it cannot resolve, it leaves the dotted string alone** — deliberately, and in three
cases that are worth recognising because each is a real document rather than a bug:

| The screen | Why it stays legacy |
| :--- | :--- |
| binds one product twice, with different offers | The offer is unguessable — either could be meant |
| never binds the product the variable names | There is nothing to resolve against |
| names `selectedProduct` on a group that is not `product`-typed | The transform service refuses that target outright (`unknown_product_group`), so a ref here would turn a quiet legacy string into a hard failure |

A half-converted reference is worse than an unconverted one, and the builder resolves the rest the
first time someone opens the flow. The same rule governs an identity comparison — `selectedProduct
== <productUUID>` converts **both** operands or neither, since a structured side compared against a
raw string is always false.

Two contracts a `productRef` must never enter, both enforced in `flowkit` and both easy to break by
hand: a **purchase payload**, which keeps its own `dynamicProduct` var/const node, and
**`assign.left`**, which the service requires to be a `var`.

### A yearly product can be sold under its monthly plan

An annual App Store product can carry a 12-month commitment plan: the user pays monthly for a
year instead of the yearly price at once. A screen sells the product **upfront** (the default,
never written down) or under the **monthly** plan, and the plan is identity exactly like an offer:
upfront and monthly of one product are two bindings, two registry entries and two
`flowProductId`s. To offer both, bind the product twice.

```python
fk.product(upfront_card, product_id='<uuid>', group_id='plans', default=True)
fk.product(monthly_card, product_id='<uuid>', group_id='plans',
           billing_plan='monthly', fallback_offer_id='<upfront-offer-id>')
```

`flowkit` writes the rest. Registry and `_meta` entries carry `billingPlanId: "monthly"` after
`offerId`, plus `fallbackOfferId` on the monthly entry only, and the `flowProductId` hashes
`screenId:productId[:offerId]|bil:monthly`. A structured target gains the same `billingPlanId`. A
dotted variable names the monthly binding `<uuid>@monthly.<field>`. **A plain `<uuid>.<field>`
names only the upfront binding**, even on a screen that binds only the monthly one, so write the
`@monthly` form for every variable meant for the monthly plan.

Three rules the builder enforces at publish, so check them before you write:

- **The product must have the plan turned on in Adapty.** Nothing you can read from here proves it;
  ask the user. A monthly binding of a product without it blocks publishing.
- **`offer_id` must be an offer of the binding's own plan.** An introductory offer is never a
  monthly-plan offer.
- **`fallback_offer_id` is an upfront offer**, sold where the plan does not apply: Apple devices
  before iOS 26.4, countries without the plan, SDKs before 4.3. Without one, those users buy upfront
  with no offer. Android apps don't receive the monthly binding at all, so a flow that also runs on
  Android binds the upfront product too.

**Apple requires the screen to show the monthly payment and the yearly total before the purchase.**
Bind `<uuid>@monthly.prod_billing_price` and `<uuid>@monthly.prod_billing_period` for the payment,
and `<uuid>@monthly.prod_price` for the yearly total. Gate monthly-only copy on `is_monthly_plan`,
because users the plan does not apply to buy upfront. The billing fields need iOS SDK 4.3.1; an
older SDK shows `prod_price` and the subscription period in their place, the yearly total and
"1 year" for a monthly binding. That fallback is consistent but not the payment, so say so when you
hand the flow over.

### Declare the products yourself, and a new flow previews on a device immediately

**This is the route to prefer for a flow you authored.** Write the `_meta.screens` declaration in
the config you send:

```json
"_meta": {"screens": {"scr_x": {"products": [
  {"id": "<product-uuid>", "flowProductId": "<derived>"},
  {"id": "<product-uuid>", "offerId": "<offer-id>", "flowProductId": "<derived>"}]}}}
```

`flowkit.predeclare(screen_id, products)` generates it, as `{screen_id: {...}}`: merge that into
`_meta.screens`, never assign it as one screen's entry. Pass **exact bindings** — a bare product
id, a `(product_id, offer_id)` or `(product_id, offer_id, billing_plan)` tuple, or the screen's own
registry, `scr['products']`. The offer and the plan are part of the id, so a product bound with an
offer and the same product bound without one are two entries:

```python
fk.predeclare('scr_x', ['annual', ('annual', '<offer-id>')])
```

The ids match what the builder mints, so its next save rewrites them to the same values.
**`verify-config.py` warns on a binding the declaration leaves out**, and says the fix. On a
rewrite, carry the live blocks forward instead ([The builder owns product binding](#the-builder-owns-product-binding)).

### Device preview fails on a freshly authored flow, and publishing fixes it

Tell the user this **before** they try it, because the error is alarming and self-healing:

> Transform service returned HTTP 422 — `missing_flow_product_id` (once per bound product) and
> `unknown_product_id` (once per price variable)

Measured sequence on a flow written entirely through the CLI with `_meta.screens: {}`: *preview on
device* → 422 with those four errors; **publish** → the builder writes the declaration and the
preview works. Nothing was broken; the declaration simply did not exist yet. An edit in the builder
does the same thing (status → `dirty`), so a publish is not required — but neither is needed at all
if you declare the products yourself, as above.

> **`unknown_product_id` has a second cause, and that one does not self-heal.** Everything above
> is the benign case: the product exists and the declaration has not been written yet, so
> publishing or a builder edit fixes it. The same code also fires when the product id **does not
> exist in this app at all** — the usual route being a flow grafted from another app, where the
> UUIDs travel and the products do not (a `flows duplicate --to-app` copy removes them). No amount of
> publishing repairs that; the binding has to be changed. Tell the two apart before reassuring anyone, with one call per id:
>
> ```bash
> $ADAPTY products get <product-uuid> --app "$APP" --json
> # adapty_product_does_not_exist -> the binding is broken, publishing will not fix it
> ```
>
> `flows config validate` cannot tell you: it returns `valid: true` for a paywall whose every
> product is a ghost (see [validate.md](validate.md)). `gates.sh` with the app id
> names every such product in one run.

The reason is that **device preview is a stricter gate than `config update`.** The write endpoint
does not run the transform service, so a config with no declaration saves cleanly. Device preview
and publish both do run it, and it treats a missing `flowProductId` as an error rather than a
warning. Two consequences worth stating plainly:

- A clean `config update` says nothing about whether the flow will preview on a device.
- For a newly authored flow, the first successful device preview is *after* the first publish.

**Price variables authored before the declaration exists do resolve once it lands — verified.** The
round trip is exact: 51 of 51 element ids unchanged, and every price `variableId` preserved
verbatim, including `<productUUID>.prod_price`, `<productUUID>.prod_price_per_month` and the
group-relative `<groupId>.selectedProduct.prod_price`. So author price variables freely. The rule
that the builder rewrites price `variableId`s applies to *changing* a product on an element, not to
declaring one.

Reserve static price copy for the two cases that call for it: the flow must be publishable without
a first publish, or the price should not track the store. Otherwise bind the variable — a trial
paywall with a `const` purchase, no product element and two price variables is the shape the builder
rejects as unknown-product on publish.

### A purchase can bind a product with no `product` element

**Verified by render.** A three-tab paywall whose three CTAs each carried

```json
{"type": "purchase", "payload": {"product": {"type": "const", "value": {"id": "<product-uuid>"}}}}
```

rendered and worked with **no `product` element on the screen and no
`_meta.screens[].products[]` entry**. So the `const` form is self-sufficient *for binding*: the
action names the product directly, and no element has to stand behind it.

**But it is not self-sufficient for publishing.**
Measured against production: `flows config validate` refuses that
exact fixture with `flow._meta.screens["scr_RvSel001"].products is missing flowProductId for
product "<uuid>" (…elements.map[…].purchase.product)`. The transform service looks up every
product a screen names, a `const` purchase included, in `_meta.screens[<sid>].products[]` — and the
render says nothing, because the preview page does not run that service
([validate.md](validate.md)).

Three consequences, the third of which is a correction:

- **Do not manufacture a `product` element** to satisfy a purchase action. The `var` form
  (`{"type": "var", "variableId": "<groupId>.selectedProduct"}`) needs a `product`-typed
  selectable group behind it; the `const` form needs nothing. Choose by what the screen has:
  **a `product` element on the screen → `var`**, even when it is the only one (it is `default:
  true`, so it is the selection); **no `product` element → `const`**. Never `const` beside a
  `product` element bound to the same product — the product is then named twice, and swapping it
  on the card in the builder leaves the button buying the old one. No real export does it.
- **Prices are the reason to *attach* a product, not purchases.** A `prod_price_*` variable needs
  its product attached and resolvable; a `const` purchase does not.
- **Every product a screen names needs a `_meta.screens[<sid>].products[]` entry, however it is
  named** — element, `const` purchase, condition or price variable. On a flow you authored,
  `flowkit.predeclare()` writes it, minting the same `flowProductId` the builder would. A screen with
  hardcoded price copy and `const` purchases is complete for rendering and **still blocked for
  publishing** until those products are declared.

## The hidden-base-product pattern, and the Android ordering trap

The standing recipe for a fallback price (an offer the store may not return — eligibility, timing,
geography are the store's call and the config cannot force it) is a **duplicate of the product
without the offer, hidden on the screen**. It works, and it carries a trap:

**Android SDK 4.0.0 through 4.2.1 match a price variable to a product by `vendorProductId` +
`basePlanId` only — `offerId` is ignored** (SDK source, `FlowStateFactory.kt`; from 4.2.2 each
binding resolves by its own `flowProductId`, offer included). Two Product elements for the same
store product therefore both resolve to whichever comes **first in the config's product list**, and
if the base product is first, `offer_price` silently renders empty or undiscounted and
`is_free_trial` reads false. Ask for the app's Android SDK version before trusting an offer price
or condition. On every version, a user Google Play finds ineligible for the offer reads
`is_free_trial` false. Below 4.2.2, three facts follow:

- **The order is the `screens[].products` array's own**, and on a screen with no registry of its
  own it is the order the usage walk finds — effectively the creation order of the Product
  elements. Dragging elements in the Layers panel does not change either.
- **The offer-bearing pair must come first.** Read the registry and check that before anything
  else: it is the whole diagnosis, and it is one array. To repair an inverted order in the
  builder, leave the offer Product untouched, delete the hidden base, recreate it (duplicate the
  offer Product, set "No offer", hide it) so it lands last.
- **A republish can reorder the list** — including across a schemaVersion migration — which is why
  this defect flip-flops between "works" and "broken" with no edit anyone made. If offer prices
  appear and vanish across publishes, check the order first.

If the offer-bearing pair is already ahead of the bare one and prices are still wrong, the cause is
elsewhere and the delete-and-recreate dance will not help. Whether writing the registry directly is
a complete repair depends on Android-side matching that is not confirmed, so do it through
the builder where you can.

Two more product-element facts: **two visible cards bound to the same product
get the same `flowProductId` and selection breaks** — bind distinct products, one `default` — and a
product with **no store mapping for a platform renders no price at all** on that platform.
**A condition hides a card, not its selection:** for plans that differ by region, language or
platform, give each variant its own product group and purchase button, with the condition on the
block that holds them; `verify-config.py` warns on a starting card a condition can hide.

## Creating a product

Offer this only when no product in `products list` fits. Two commands:

```
$ADAPTY access-levels list --app <UUID> --json    # to get --access-level-id
$ADAPTY products create --app <UUID> --access-level-id <UUID> \
                       --period <value> --title <title> \
                       <the store bindings the user gave>
```

`--period` takes exactly one of: `weekly`, `monthly`, `two_months`, `trimonthly`, `semiannual`,
`annual`, `lifetime`, `consumable`.

**Store bindings are optional to the CLI and required here.** Without one the CLI creates a
product that exists in Adapty only: nothing can buy it until a `products push` creates it in App
Store Connect, Google Play or FunnelFox Billing, and that push (its USD price, review screenshot
and store connection) is `adapty-integration`'s path C. So a create from this skill always carries real
store IDs, picked by the user from the store's list:
`$ADAPTY stores catalog --app <UUID> --store <app_store|play_store|funnelfox-billing> --period <value> --json`
(over MCP the tool `store_catalog_list`) lists that store's products of the period, each with its
`store_product_id` and, where the store needs it, `base_plan_id` or `price_id`. Never offer a
FunnelFox Billing item with `linked_in_other_app` true: the link is refused. Ask for the IDs only
when the list cannot give them (`missing_store_credentials`, `app_store_connect_unauthorized`, the
product is not in it, the command is missing); `funnelfox_billing_not_connected` means the user connects it in the
dashboard, App settings → FunnelFox Billing. When the product is not in the stores yet, offer to
create it there through `adapty-integration`, and bind it once `products list` shows it.

The bindings: `--ios-product-id`, `--android-product-id`, `--android-base-plan-id`, and the
**paired** `--stripe-product-id`/`--stripe-price-id`, `--paddle-product-id`/`--paddle-price-id`
and `--funnelfox-billing-product-id`/`--funnelfox-billing-price-id`. Each of those three pairs
requires its partner — one half alone is not a binding.

**`--android-product-id` additionally requires `--android-base-plan-id` for subscriptions**,
which `--help` presents as optional; the CLI refuses the create without it. So a subscription
create here is `--period` + `--title` + `--access-level-id` + `--app` + **either**
`--ios-product-id` alone **or** `--android-product-id` together with `--android-base-plan-id`.

**Read a failed create's own error before you re-run it:** it names the flag that is missing or
wrong. `google_play_api_error` with a 403 means the Play service account has no access to this app
in Play Console (a store permission), not a bad product ID; a `null` `store_status` after the
create means the store connection or the store product is not there yet.

**You cannot invent a store product id.** It has to match a real entry in App Store Connect,
Play Console, Stripe, Paddle or FunnelFox Billing. A product bound to an id that exists in neither
place is created successfully and then carries no price, so `prod_price_*` renders empty and a
purchase cannot complete. So a `products create` is only ever offered with store ids the **user picked from
the store's list or supplied**, and if neither gives one, say the product cannot be created rather than
guessing from a naming convention.

### `products create` writes to a live dashboard — confirm first, in writing

Reads take **no** confirmation — run `apps list`, `access-levels list`, `products list`,
`products get` and `stores catalog` freely; they are how you fill the slots below.

`products create` is the one command here that changes the user's account. Before you run it,
the conversation must already contain, as a message you sent:

1. The full command with **every slot resolved to a literal value** — no `<UUID>`, no
   placeholder, no "the app id from above".
2. Each flag's meaning in one line: which app, which access level, which period, which store
   ids.

and after it, the user's explicit yes.

That check is textual, not a matter of intent. Scroll back: no message carrying the resolved
command, followed by a yes, means the gate has not been passed — whatever you planned to do.
Announcing that you will confirm and then running the command is exactly the failure this rule
catches. A slot you cannot fill from a read is one you ask about, not one you fill from memory.

If the user is going to run the command themselves, write it out with the resolved values and
stop. Their terminal is where it gets run.

### CHECKED: `--period` must agree with the price-variable field

A product created `--period monthly` and bound to `prod_price_per_year` renders **no price**
while every referential check passes. Neither validator catches it — `flow-schema.md`'s
invariants 4 and 5 and the publish blockers all check the product *reference*, never
period/field agreement.

This is not advice. Before you write a price variable, and again in the Verify step, check the
pair:

| Product `--period` | Price field | Renders? |
| :--- | :--- | :--- |
| `monthly` | `prod_price_per_month` | yes |
| `annual` | `prod_price_per_year` | yes |
| `annual` | `prod_price_per_month` | **yes** — a real derived figure, confirmed on device |
| `monthly` | `prod_price_per_year` | **no** — blank, and every referential check still passes |

**The rule is asymmetric, so "must agree" is too strong.** Measured in both directions: a field
*shorter* than the product's period is derived and renders (an annual product happily fills
`prod_price_per_month`, which is what "$X/month, billed annually" needs), while a field *longer*
than the period renders blank. Read that as: the runtime will divide a price down, never
extrapolate it up.

For any other period, read the field name out of the export you are transforming or out of
`products get` — do not extrapolate one from the period name.

A card labelled "Annual" that binds `prod_price_per_year` to a product whose period is
`monthly` looks right and validates, and its price is blank.

### A mismatch you cannot resolve is a STOP, not a disclosure

If the request needs a period the catalog does not have — a yearly card when `products list`
returns only `monthly` — you have no correct product to bind. **Do not write a placeholder
binding and disclose it.** Report what is missing, offer the `products create` command from
above, and stop before the write.

This is a hard stop rather than a judgement call, because the obvious reading is wrong. The
tempting move is to bind the yearly card to a monthly product, disclose the mismatch in detail, and
reason that the missing `_meta.screens` declaration is a publish blocker so the flow cannot
go live in that state. **That reasoning fails.** The blocker is cleared by attaching the product
the config names — which is precisely what a user does next, and which is the exact action that
turns the blank price into a live one at the wrong period. The gate that looks like protection is
removed by the obvious remedy.

Its own report named the outcome: *"if it went live as-is, tapping Yearly then Subscribe would
charge the monthly price."* Nothing downstream reliably prevents that, so the write is where it
has to stop.
