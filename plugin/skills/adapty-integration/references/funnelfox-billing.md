# FunnelFox Billing products

FunnelFox Billing sells the app's products on the web. Its store product is a pair: a feature
(the store product ID, `product_id`) and one of its price points (`price_id`). An Adapty product
carries at most one pair, beside its App Store and Google Play IDs. Over MCP, `stores catalog` is
the tool `store_catalog_list` and `products push` is `product_push`; the others follow the usual
names.

## The connection first

Read `$ADAPTY stores status --app <APP_ID> --json`, its `funnelfox_billing` block:

- **`connected` false:** no command connects it, so never try. The user connects it in the Adapty
  Dashboard, **App settings → FunnelFox Billing**, which confirms with a code sent to their email.
  Read the status again once they say it is done. Until then a pair the user gives is linked
  unchecked: say that a wrong ID is not caught.
- **`connected` true:** pick a price point from the list ("Linking a price point that exists").
  `can_create_products` says whether one can be created from here ("Creating one").
- **No such block:** go to the list; it answers `funnelfox_billing_not_connected` when the app is
  not connected.

## Linking a price point that exists

```bash
$ADAPTY stores catalog --app <APP_ID> --store funnelfox-billing --period <PERIOD> --json
```

It lists the price points of the app's FunnelFox Billing organization that renew by the
product's period (`lifetime`: paid once), one item per feature and price point: `store_product_id`
(the feature), `price_id`, `product_title`, `price` and `intro` (a free or paid trial), the last
three possibly null. Offer the items as choices with their title, price and trial, and take the
picked item's IDs as listed.

- **Never offer an item with `linked_in_other_app` true:** another app of the same organization
  links it, and the link is refused.
- An item whose `vendor_product_id` is not null is linked in this app already: reuse that product.
- `in_sandbox` false: linking it copies it into the sandbox organization, so that test purchases
  can buy it. With `can_create_products` false that copy is refused too: the user adds the price
  point to the sandbox organization in FunnelFox Billing first.

The pair goes into the product's `products create` as `--funnelfox-billing-product-id
<store_product_id> --funnelfox-billing-price-id <price_id>`, or onto a product that exists as the
`products store-products upsert` body
`{"store": "funnelfox-billing", "product_id": "<store_product_id>", "price_id": "<price_id>"}`,
with the yes SKILL.md asks before every upsert (Step 4, "Store products of an existing product").
A FunnelFox Billing item of `store-products list` with a null `price_id` is refused as an upsert
body: give it the price point picked here.

No item fits, or the command is missing (`$ADAPTY stores catalog --help` and one
`npx --yes adapty@beta stores catalog --help` do not describe it, or it exits 4 with a 404 that
has no error code of its own): ask the user for the pair, or create one.

## Creating one

Only when `can_create_products` is true; when it is false, the user creates the price point in
FunnelFox Billing and you pick it from the list. This is path C for FunnelFox Billing: a product
made only for it is created with `--price-usd` and no store ID, and the push follows right away.

The push creates a price point at the product's USD price, renewed by its period (`weekly` to
`annual`) or paid once (`lifetime`), in the production organization and then in the sandbox one;
a feature the organization lacks is created, described by the product's title. Then it links the
product to it, in place of the product's FunnelFox Billing pair. The user approves the feature ID
(one from `$ADAPTY product-groups list --app <APP_ID> --store funnelfox-billing`, or a new one) and
a new price ID, each at most 256 letters, digits, `-` and `_`. On that yes:

```bash
$ADAPTY products push <PRODUCT_ID> --app <APP_ID> --store funnelfox-billing --store-product-id <FEATURE_ID> --price-id <PRICE_ID> --yes
```

Over MCP: `product_push` with `store` `funnelfox-billing`, `store_product_id` and `price_id`, after
the same yes. If `$ADAPTY products push --help` does not take `funnelfox-billing`, try one
`npx --yes adapty@beta products push --help`; with neither, the user creates the price point in
FunnelFox Billing and you link it.

## Checkout settings

Two settings of the app's web checkout, set together, connected or not: the template (the
layout: `express`, the default, `wallet-first`, `tiles` or `classic`, which keeps its own colors;
only a checkout on Primer shows it, Stripe and Adyen look the same whatever it is) and the "Back
to the app" link, a URL scheme (`myapp://checkout`) or universal link of the app; none removes the
button. Read the current ones first, `funnelfox_billing.checkout_settings` in `stores status`,
because the write sends both: the one the user does not change goes back as read. On the user's
yes to the card (both values, before and after):

```bash
$ADAPTY stores funnelfox-billing checkout-settings set --app <APP_ID> --template <TEMPLATE> --app-return-url "<URL>" --yes   # --no-app-return-url removes the button
```

Over MCP: `stores_funnelfox_billing_checkout_settings_set` with both values (`app_return_url`
null removes the button). A link with no `<scheme>://`, an `http`, `ws` or `file` scheme or an
empty one is refused on `app_return_url`. The checkout shows the change up to a minute later.
A CLI whose `--help` and one `npx --yes adapty@beta` try lack the command cannot set them yet: say
so.

## Refusals

Linking a pair (a create, an upsert or a push) checks it in the production organization and
copies it into the sandbox organization when it is not there, so it can be refused. A refusal
links nothing, and a refused create creates no product either; the code comes in the answer
(`--json` on the CLI):

- `funnelfox_billing_catalog_product_not_found`: the organization has no such pair: pick one from
  the list.
- `funnelfox_billing_price_linked_in_other_app`: another app of the organization links it: pick
  another, or create one.
- `funnelfox_billing_price_id_taken` (push): that price ID exists: the user picks another.
- `duplicate_vendor_product_store` (push): a product of this app links that pair already: read
  `products get` instead of pushing again.
- `funnelfox_billing_sandbox_price_conflict`: the sandbox organization has that price ID for
  another feature: the user fixes it in FunnelFox Billing, or picks another price point.
- `funnelfox_billing_key_missing`: Adapty cannot write to FunnelFox Billing for this app: as for
  `can_create_products` false above.
- `missing_product_price`: set the USD price once with `products update <PRODUCT_ID> --price-usd`.
- `funnelfox_billing_period_not_supported`: the push takes only the periods above: the user
  creates the price point in FunnelFox Billing, and you pick it from the list.
- `funnelfox_billing_not_connected`: back to "The connection first".
- `funnelfox_billing_refused`: say its reason as given.
- `funnelfox_billing_busy`, `funnelfox_billing_unavailable`, `funnelfox_billing_access_denied`:
  FunnelFox Billing is over its limit, did not answer, or refused Adapty: try again later.

**After a push fails with any other code than `funnelfox_billing_price_id_taken`, list the price
points again before anything else:** the new price ID listed with the pushed feature means
production has it and the sandbox step failed, so link that pair with the upsert, on a new yes
(after the user fixes the cause), and never push it again.
