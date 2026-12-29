# FunnelFox Billing products

FunnelFox Billing sells the app's products on the web. Its store product is a pair: a feature
(`product_id`, the store product ID) and one of its price points (`price_id`). Over MCP,
`stores catalog` is the tool `store_catalog_list` and `products push` is `product_push`. A command
below that `--help` and one `npx --yes adapty@beta` try do not describe is not released yet: ask
the user for the pair instead, or say the setting cannot be changed from here yet.

## The connection first

Read `$ADAPTY stores status --app <APP_ID> --json`, its `funnelfox_billing` block. **`connected`
false: no tool connects it, so never try:** the user connects it in the Adapty Dashboard, App
settings → FunnelFox Billing (with a code sent to their email), and you read the status again.
Until then a pair the user gives is linked unchecked.

## Linking a price point that exists

```bash
$ADAPTY stores catalog --app <APP_ID> --store funnelfox-billing --period <PERIOD> --json
```

It lists the price points that renew by the product's period (`lifetime`: paid once), each with
`store_product_id`, `price_id`, `product_title`, `price` and `intro`. The user picks one:

- **Never offer an item with `linked_in_other_app` true:** the link is refused.
- `vendor_product_id` set: a product of this app links it already; reuse that product.
- `in_sandbox` false: the link copies it into the sandbox organization; nothing to do.

The pair goes into `products create` as `--funnelfox-billing-product-id <store_product_id>
--funnelfox-billing-price-id <price_id>`, or onto a product that exists as the
`products store-products upsert` body
`{"store": "funnelfox-billing", "product_id": "<store_product_id>", "price_id": "<price_id>"}`,
with the yes SKILL.md asks before every upsert.

## Creating one

Only when `can_create_products` is true; otherwise the user creates it in FunnelFox Billing and
you pick it from the list. The product needs its USD price and a period from `weekly` to `annual`
or `lifetime`; the user approves the feature ID (one from `product-groups list --store
funnelfox-billing`, or a new one) and a new price ID. On that yes:

```bash
$ADAPTY products push <PRODUCT_ID> --app <APP_ID> --store funnelfox-billing --store-product-id <FEATURE_ID> --price-id <PRICE_ID> --yes
```

**After a failed push, list the price points again before pushing again:** a price ID that is now
listed is linked with the upsert, never pushed a second time.

## Checkout settings

The template of the web checkout (`express`, the default, `wallet-first`, `tiles` or `classic`;
only a checkout on Primer shows it) and its "Back to the app" link (the app's URL scheme or
universal link). The write sends both, so read both first (`funnelfox_billing.checkout_settings`
in `stores status`) and pass back the one the user keeps. On the user's yes to the card:

```bash
$ADAPTY stores funnelfox-billing set --app <APP_ID> --template <TEMPLATE> --app-return-url "<URL>" --yes   # --no-app-return-url removes the button
```

Over MCP: `stores_funnelfox_billing_checkout_settings_set`, `app_return_url` null to remove the
button. The checkout shows the change up to a minute later.

## Refusals

- `funnelfox_billing_not_connected`: back to "The connection first".
- `funnelfox_billing_key_missing`: Adapty cannot write to FunnelFox Billing for this app: the user
  creates the price point there, in both organizations, and you link it.
- `funnelfox_billing_price_linked_in_other_app`: another app links it: pick another.
- `funnelfox_billing_catalog_product_not_found`: no such pair: pick one from the list.
- Any other code: tell the user the server's message.
