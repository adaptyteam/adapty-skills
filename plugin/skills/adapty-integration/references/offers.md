# Store offers on a product

An offer applies only once it is on the product in Adapty, and a missing one fails silently: the
buyer pays full price and nothing reports it. What goes on a product
([Add offers to Adapty](https://adapty.io/docs/create-offer.md)):

- App Store promotional and win-back offers.
- **Every Google Play offer on a base plan, free trials included:** on Google Play a trial is an
  offer, so an Android trial that is not on the product never applies.
- Never an App Store introductory offer (an iOS free trial or intro price) made in App Store
  Connect: it applies on its own. A new one you can push ("Pushing a new offer to the store").

## Adding an offer that is in the store

An offer the user already made in the store is added with `product-offers create`, on their yes,
once they give its store offer ID. Per offer, take the product, its store offer ID in each store,
and whether it is win-back. Like a store product ID, an offer ID comes from the user, the code or
config, never from a guess: `product-offers update` can correct an ID, but there is no
`product-offers delete`.

```bash
# --type: promotional, or win_back (App Store only: only --ios-offer-id).
# A Google Play offer (a trial or a discount) is promotional, with --android-offer-id.
# A promotional offer in both stores takes both IDs in one create.
# Every offer carries at least one real store offer ID; the CLI refuses one with none.
$ADAPTY product-offers create \
  --app <APP_ID> \
  --product <PRODUCT_UUID> \
  --title "<OFFER_TITLE>" \
  --type promotional \
  --android-offer-id "<STORE_OFFER_ID>"
```

An App Store introductory offer is never added: without the push the user makes it in App Store
Connect, and it applies on its own.

## Pushing a new offer to the store

`product-offers push` creates an offer in the user's store account and adds it to the product in
Adapty, in one command: an App Store introductory offer (`introductory`: a free trial or an intro
price), promotional or win-back offer, or a Google Play offer on the product's base plan (a Google
Play trial is one, with a free phase). One push is one store; a promotional offer for both stores
is two pushes, the second with the `id` of the Adapty offer the first wrote as `offer_id`. A
win-back offer takes no Google Play side, and an introductory one takes no `offer_id`.

A push needs the store connection, on the App Store the App Store Connect API key. A preview
refused with `missing_store_credentials` or `app_store_connect_unauthorized` means that connection
is missing or its key is wrong: the user sets it up
([App Store](https://adapty.io/docs/app-store-connection-configuration.md),
[Google Play](https://adapty.io/docs/google-play-store-connection-configuration.md); during an
integration, as on path C of Step 4) and you preview again, or the user creates the offer in the
store and you add it ("Adding an offer that is in the store").

If `$ADAPTY product-offers push --help` does not describe it, try one
`npx --yes adapty@beta product-offers push --help` and use that form for the preview and the push
if it works. With neither, the user creates the offer in the store and you add it ("Adding an
offer that is in the store").

1. **Read first:** `$ADAPTY product-offers list --app <APP_ID> --product <PRODUCT_UUID> --json`
   (an offer the product already has for this store is used, not made again; its `id` is the
   `offer_id` for the second store) and `$ADAPTY product-prices list --app <APP_ID> --product
   <PRODUCT_UUID> --json` for the regions the product sells in, with each currency and price.
2. **Plan it with the user:** the store offer ID and, on the App Store, the reference name (you
   propose both; the user approves them: the store offer ID cannot change later; a Google Play
   one is lowercase letters, digits and hyphens; the reference name is one no other offer of the
   app has used, a deleted one included, because Apple keeps it reserved; an introductory offer
   has neither), the title in Adapty, the terms, the regions and the price in each. The discount
   is the user's: never name one. Nothing is converted or rounded: an App Store price must be one
   of Apple's price points in that region, and below the subscription price for the periods it
   pays for; a Google Play offer takes a share off the base plan price or a price in the base
   plan's currency of each region. When `product-prices list` has no price for a region, ask the
   user for that region's price or leave the region out.
   On the App Store, the discount or target price the user gave becomes price points in one read,
   which writes nothing:

   ```bash
   $ADAPTY product-offers price-points --app <APP_ID> --product <PRODUCT_UUID> --relative-price 0.5 --json
   ```

   `--relative-price` is the share the offer costs (0.5 for half price, 0.7 for 30% off) and, with
   no `--region`, prices every region where the subscription has a price; `--region <CODE>`
   (repeated) keeps only the regions the user named; `--price <TARGET>` with `--region` is a
   target price in that region's App Store currency instead of a share; `--billing-plan monthly`
   takes the prices of the monthly plan. Over MCP it is `product_offers_price_points`. Each region
   gets the highest price point at or below its target (`price`) and the lowest one above it
   (`next_price`), and the answer's `rows` are request rows as they are: put them in the request.
   Run the read once, with its output saved to a file in the temporary directory, and take the
   rows, the prices and any exit code from that file, never from the same read run again. Only a
   424 `app_store_read_error` (Apple's read ran out of time and nothing was read) is run once more.
   A region error (`no_price_point_at_or_below`: the target is below the region's lowest price
   point) has no row, and the CLI then exits 4 after printing the whole answer: ask the user for
   that region's price or leave it out. The read is the price point search: never pick or round a
   price point yourself, never price a region with previews. If
   `$ADAPTY product-offers price-points --help` does not describe it, try one
   `npx --yes adapty@beta product-offers price-points --help` and use that form if it works; if it
   does not either, show each region's exact result instead, such as 4.995 for half of 9.99, and
   ask the user for the price there.
3. **Write the request** in the temporary directory, one row for each region the offer is in. The
   file holds only the request body, `offer_type` in it; the app, the product and the store go
   only in the command's required `--app`, `--product` and `--store`, and there is no `--type`. A
   key the request does not take, at any depth, is a request validation error, in the file and in
   the MCP tool's parameters alike. A row holds only the price and currency of the pushed store,
   in the shapes below (`product-prices list` rows have other keys and are not rows of the
   request); a row taken from the `data.rows` of a `product-prices set` preview drops the other
   store's price and currency first (one given as `null` counts as absent), or the preview
   refuses it with `terms_of_the_other_store`. The shapes, not values to copy:

   ```json
   {"offer_type": "promotional", "store_offer_id": "<STORE_OFFER_ID>", "title": "<OFFER_TITLE>",
    "reference_name": "<APP_STORE_REFERENCE_NAME>",
    "app_store": {"offer_mode": "pay_as_you_go", "duration": "one_month", "number_of_periods": 3},
    "rows": [{"region_code": "US", "app_store_currency": "USD", "app_store_price": <PRICE>}]}
   ```

   ```json
   {"offer_type": "promotional", "store_offer_id": "<STORE_OFFER_ID>", "title": "Free trial",
    "play_store": {"phases": [{"type": "free", "duration": "P1W", "recurrence_count": 1}], "eligibility": "new_customer"},
    "rows": [{"region_code": "US"}, {"region_code": "DE"}]}
   ```

   ```json
   {"offer_type": "introductory", "title": "Free trial", "app_store": {"offer_mode": "free_trial", "duration": "one_week", "number_of_periods": 1}}
   ```

   **App Store:** `offer_mode` is `free_trial`, `pay_as_you_go` or `pay_up_front`; `duration` is
   one period (`three_days` to `one_year`), the whole offer for `pay_up_front`. A win-back offer
   adds `app_store.win_back` with `paid_subscription_duration_in_months`,
   `time_since_last_subscribed_in_months` (`minimum` and `maximum`: `minimum` below `maximum`,
   and `maximum` from 2 to 24, or Apple refuses the push), an optional
   `wait_between_offers_in_months`, `priority` (`high` or `normal`), `start_date` and an optional
   `end_date` (`YYYY-MM-DD`), the first day on which the offer is no longer available.

   **Introductory:** the request has only `offer_type` `introductory`, `title`, `app_store`
   (`offer_mode`, `duration`, `number_of_periods`, no `win_back`) and `rows`: no store offer ID,
   no reference name, no `offer_id`. A free trial with no `rows` goes to every territory where the
   subscription has a price on the offer's billing plan; a paid one needs a priced row for each
   region. It starts on the day of the push, with no end date, and reaches every eligible new
   buyer of the product with no paywall or flow picking it.

   **Billing plan:** an App Store offer of any type is for one billing plan, fixed when the store
   creates it. With no `app_store.billing_plan_type` (or `null`, the default) it is for the plan
   paid up front; `"billing_plan_type": "monthly"` makes it an offer of the yearly subscription's
   monthly plan with a 12-month commitment. Any other value (such as `upfront` or `MONTHLY`) is a
   request validation error. The user sets the monthly plan up in App Store Connect first; the
   push does not. Apple never sells it in the United States or Singapore, and a row in a region
   where the monthly plan is not sold is `billing_plan_not_available`: leave that region out (with
   no region, the subscription has no monthly plan yet: the user sets it up first). An offer ID
   that Adapty already links under the other plan is
   `store_offer_linked_under_other_billing_plan`: plan a new store offer ID. With `offer_id`,
   `store_offer_billing_plan_in_use` means a paywall or flow sells that Adapty offer under the
   other plan (or, for a `monthly` push, holds it as a fallback offer): push without `offer_id`.

   **Google Play:** the request is `offer_type` `promotional`, with no `reference_name` and no
   `app_store`; it has `play_store` with `phases` (each `type` `free`, `price` or
   `relative_discount`, an ISO `duration` such as `P1M`, and `recurrence_count`; a
   `relative_discount` phase also has `relative_discount`, 0.5 is 50% off), `eligibility`
   (`new_customer`, `upgrade` or `developer_determined`) and optional `tags` (a list of offer
   tags). A `price` phase takes the `play_store_currency` and `play_store_price` of each row, in
   the base plan's currency. A free offer's rows carry no price.
4. **Preview it:**

   ```bash
   $ADAPTY product-offers push --app <APP_ID> --product <PRODUCT_UUID> --store <app_store|play_store> --file <FILE> --dry-run
   ```

   Run it once, with its output saved to a file, and read that file for the prices and errors you
   show; the same preview run again only to see its output is a second preview. Over MCP the
   preview is `product_offers_push` with `dry_run: true`, the request's keys and the app, product
   and store as parameters; the push in step 6 is the same call with `dry_run: false`, which
   previews again and stops on any error. Errors push nothing (the CLI exits 4; over MCP the
   answer is `pushed` false with `reason` `preview_errors`); each names its region and code, such
   as `price_is_not_a_price_point`: fix the rows with the user and preview again, never work
   around an error. On `price_is_not_a_price_point`, put that region's row of the price point read
   in the request, or ask the user for its price or leave the region out. Never search for a price
   point with repeated previews: each preview reads Apple's price points, and Apple then refuses
   requests (429). Never send the user to App Store Connect to read prices or to create the offer
   there instead. A store offer listed with `same_terms` yes is skipped by the push. On the App
   Store a territory keeps one introductory offer at a time for each billing plan (one of the
   other plan is no overlap): any other one of the same plan there that has not ended (only one
   with the same terms and no end date is equal, and skipped) is `introductory_offer_overlap`; the
   user ends it in App Store Connect or leaves that region out.
5. **Ask,** with the previewed regions and prices. For prices from the price point read, every ask
   for the push shows each region's next price up (its `next_price`) beside its price, with one
   sentence of this shape: "Each price is Apple's highest price point at or below half price; any
   region can take the next one up instead." Which of the two a region gets is the user's call,
   also when the next one up is a smaller discount than asked. A changed price goes into the
   request, which is previewed again before the push. The ask's shape, not words to copy:

   > I'll create the promotional offer **Spring** (`spring_promo`) on **Annual** in the App Store,
   > in 175 regions: <PRICE> a month for 3 months in the US (next one up <NEXT_PRICE>), <PRICE> in
   > Germany (<NEXT_PRICE>), … Each price is Apple's highest price point at or below half price;
   > any region can take the next one up instead. Buyers can get it once a paywall or flow shows
   > it. Shall I go ahead?

   Say too what the user cannot take back: a Google Play offer is active as soon as it is created,
   and an active one cannot be deleted, only deactivated; an introductory offer reaches every
   eligible new buyer of the product's billing plan from that day (of the monthly plan only where
   a paywall or flow sells that plan), with no paywall or flow picking it; an App Store win-back
   offer reaches every eligible former subscriber from its start date with no paywall or flow
   picking it (Apple shows it in Manage Subscriptions and, from iOS 18, in a sheet over the app).
6. **On a yes:** the same command without `--dry-run` and with `--yes`. The user's yes is the
   confirmation: without `--yes` the CLI stops with exit 6 and pushes nothing. Never repeat a push
   whose answer was lost: read `product-offers list` and preview again first.
7. **Check the result:** `store_result` counts `created`, `skipped` and `failed` (App Store
   territories; a Google Play offer counts as one). `failed` above 0 exits 4 with each failure's
   region and code: report each. `offer` null means the store took nothing and Adapty has no
   offer, except after a `deadline_exceeded` or `store_timeout` row (an introductory territory, a
   Google Play activate, or a create that reached its timeout): the store may have the offer. The
   same two codes also come as a 424 refusal with nothing written (a read, or a write that cannot
   start). Both forms come from any push (introductory, promotional, win-back or Google Play) that
   ran out of time. In both cases run the same push again on the same yes, with the same store
   offer ID and reference name, never new ones: it skips an equal offer, activates a Google Play
   draft and creates only what is missing. After a failed Google Play push, preview again: an
   offer listed with `same_terms` yes and `state` `DRAFT` was created but not activated, and the
   same push on the same yes activates it. Repeat on no other failure. Then confirm the offer on
   the product with `product-offers list`.

## Where an offer applies

A promotional or Google Play offer reaches buyers only where a paywall or flow picks it for that
product (a win-back offer also without one, as step 5 says), and an offer of the monthly plan only
where the paywall or flow puts it on the product's monthly plan row, never on the upfront one. A
flow picks it through `flow-generator`, which binds the offer's `id`. A paywall picks it in the
dashboard, because `paywalls create` takes products only.
