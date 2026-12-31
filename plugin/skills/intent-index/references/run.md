# The run, step by step

Every command goes through `$ADAPTY` with `--app <APP_ID>`. Files go in a temporary directory.

## Read

1. **The app** (SKILL.md, "The user picks"): `apps list`, and the question when the user has not
   named one.
2. **The candidates:** `flows list` and `paywalls list --page-size 100 --json` (each paywall has a
   `kind`: `custom`, its design in the app's code, or `legacy_builder`, the old Paywall Builder).
3. **Where each shows:** `placements list`, then `placements get <ID> --json` for each. A
   placement shows a flow or a paywall when its `audiences` have an entry with that `flow_id` or
   `paywall_id`, or an A/B test entry (`flow_ab_test`, `ab_test`) whose test shows it
   (`ab-tests get <ID>`). For a paywall, `paywalls placements <PAYWALL_ID>` gives the same list.
4. **The pick** (SKILL.md): ask, and wait for the answer.
   - **A flow** must be `published` in `flows get <FLOW_ID> --json`. A draft or `dirty` flow: say
     so; `flow-generator` publishes it first, on the user's yes.
   - **A `legacy_builder` paywall** cannot be copied: `paywalls create` makes a paywall with no
     design, and the dashboard does not duplicate one built in the old Paywall Builder either. Say
     so, offer converting it into a flow
     ([Convert a paywall to a flow](https://adapty.io/docs/convert-paywall-to-flow)) and a flow
     placement for it through `migrate-placements`, then this skill on that flow. Build nothing
     for the paywall.
   - **On no placement:** offer to attach it first (`flow-generator` for a flow, `audiences` for a
     paywall), then run this on that placement. Several placements: ask which.
   - **A running test there** goes on the plan card first: the copies can be made now, the
     placement waits until the test ends (`ab-tests`).
5. **Its products:** a flow's from `flow-generator`'s read of the flow's products (the `products`
   of its screens); a paywall's from `paywalls get <PAYWALL_ID> --json` (`products`, in display
   order). For each: `products get <PRODUCT_ID> --json` (title, `period`, access level, store
   product IDs) and its prices: `product-prices list --product <PRODUCT_ID> --csv >
   <PRODUCT_ID>.csv`, and its offers: `product-offers list --product <PRODUCT_ID> --json`. A product
   **has an introductory offer** when that list holds an offer with `offer_type` `introductory`, or
   one with a `play_store` entry in `store_offers` (Google Play has no introductory type: its trials
   are offers too). Each such product goes to `prices.py plan` as `--intro <PRODUCT_ID>`. Adapty
   lists only the offers it created: a trial set up in App Store Connect or Play Console is not
   there. So before the plan card, and after step 7 (low retention gives no new trial, so nothing to
   ask), ask about each of the original's products the plan gives a new
   trial (`trial` `3d` or `7d`; never the new weekly plan) whether it has one in a store console,
   and how long and in which store. A yes makes it
   `--intro` too; then `plan` runs again and the trials question below is asked of the new plan.
6. **The placement's purchases:** `analytics values --dimension placement_id --json` gives the
   placement's value; then `analytics chart --chart subscriptions_new --date-from <30 days ago>
   --date-to <yesterday> --filter placement_id=<VALUE> --json`, and its total is the number. New
   subscriptions only: the placement's `purchases` metric counts renewals too. Then
   `python3 references/prices.py volume --new-subscriptions <N>`; `bands` and `segments` take the
   same `--new-subscriptions <N>`.
   - **`enough` true (80 or more):** go on. `segments` is the split to start with (two under
     2,473, three from 2,473), and `test` how an A/B test in it ends; the placement card says it
     when the user weighs a test. A test ends when one pricing leads in revenue per viewer with a
     `chance` of 90% or 80%, after at least 14 days, and within `days` (30 or 60). With `small` true
     (under 272) the test runs up to 60 days for a 50-buyer read, and when nothing leads by then the
     new prices stay (`if_no_leader`): a raise that loses no revenue is kept.
   - **`enough` false (under 80):** before any write, say how many new subscriptions it had and
     why that is few: Intent: High holds about 63% of the buyers, and at this volume even a small
     test would not get 50 buyers per flow or paywall in 60 days. Ask for an explicit yes to split
     it anyway; an answer that is not a yes to that gets the question again, and an unattended run
     stops here.

   Shape for few purchases (the form, not words to copy):

   > `main_paywall` had 60 new subscriptions in the last 30 days. Dynamic pricing needs about 80:
   > at 60 a month, a test in the high-intent segment would not get 50 buyers per paywall even in
   > 60 days.
   >
   > **Split it into two segments anyway?** Or I wait, and you ask me again when it gets about
   > 80 a month.
7. **How well the app keeps subscribers,** read when `plan` gives `new_trials` true: `analytics
   conversion --conversion paid-2period --date-from <first day of the month 24 months ago>
   --date-to <last day of the month 13 months ago> --granularity month --group-by duration --json
   > renewal.json` (on 2026-12-21: 2024-12-01 to 2025-11-30, every annual first year in it has
   ended), then `python3 references/prices.py retention --conversion renewal.json --region
   <region> [--category "<category>"] --start <start>`. The region is the main market's
   (`North America` for the US; `--help` of a wrong one lists them); the category is the app's
   App Store category when the user or the app's code names it; the start is `after trial` when
   the original's annual plan has an introductory offer, else `direct`.
   - **`low` true:** run `plan` again with `--no-trials`: no new trial, a lower price instead. The
     plan card says why in one line, with both numbers and the report.
   - **`low` false or null:** the plan card asks whether trials suit the app, as below; `null`
     says its `reason` in that line.

## Intent segments

1. `segments list --json`, then `segments get <ID> --json > segments/<ID>.json` for every one, one
   command per segment; `prices.py` reads the folder and keeps those with an `intent_index` filter.
2. **The app has some:** `python3 references/prices.py segments --segments segments/
   --new-subscriptions <N>`. `needs_choice` false: use them as they are. True (a range overlaps
   another, only one, or more than four): show them in one block, highest first,
   each with its range, what is wrong (`problems`, or the count), and ask which to use:

   1. **all of them,** only when `problems` is empty; more than four takes the cost block and the
      explicit yes below;
   2. **some of them,** the ones the user names: copy their files to a new folder, run `segments`
      on it again, and use that folder from here on;
   3. **new segments next to them,** the split `volume` recommends, made as in step 3; a title the app already
      has gets its range ("Intent: High 71–100"); the plan reads only the new ones.

   The user's segments are never changed or deleted. A range no segment covers (`gaps`) is said
   in one line: those users see the original. A segment that also filters on another field keeps
   that filter as its `conditions`; each line of `outside` ("71-100 without platform IN iOS") is
   said the same way. Unattended: show the block and stop.

   Shape (the form, not words to copy):

   > Your app has 7 intent segments, and they cannot be priced together as they are:
   >
   > - **Intent: High** 71–100 and **Hot buyers** 80–100 overlap
   > - **Cold** 1–10 lies inside **Intent: Low** 1–30
   >
   > Which should I use?
   > 1. **Some of them:** name them, for example Intent: High, Medium and Low (they cover 1–100 with
   >    no overlap).
   > 2. **Two new segments** next to these: 71–100 and 1–70.
   >
   > I change none of your segments.
3. **None:** create them first, through `audiences` for the segments only (no placement write).
   `python3 references/prices.py bands --new-subscriptions <N>` gives the default split (two,
   71–100 and 1–70, under 2,473 new subscriptions; three, 76–100, 51–75 and 1–50, from 2,473);
   `--count N` when the user names a number (`--count 4` the quarters, with Low), `--ranges
   71-100,31-70,1-30` when they name ranges (these three are High, Medium and Low), and
   `--where <lo-hi>=<field>:<OPERATOR>:<values>` for each condition the user puts on one segment
   ("High only on iOS": `--where 71-100=platform:IN:iOS`), field and values from the field table in
   `audiences`. `iOS` leaves out iPads: Adapty records them as `iPadOS`, as it does `macOS` and
   `visionOS`, so the block names the Apple platforms the user left out and asks whether to add them. It prints each segment's title, `filters` (one `--filter` each) and description,
   highest first, its move and whether it gets a copy; an `errors`
   answer (overlap, outside 1–100, fewer than 2 or more than 10) is said and nothing is created.
   Show the segments in one block, with each line of `outside` ("71–100 on another platform sees the
   original"), and ask for a yes to the segments alone (no prices yet: the plan card comes after
   they exist), then create them in that order and read them as in step 1.

   **`needs_explicit_yes` (more than four segments, `too_few`, or a segment in `slow`):** with
   `too_few` the yes from
   [The placement's purchases](#read) already covers it. A segment in `slow` (most often Low)
   holds too few buyers for even a 60-day test: say so by name, then ask for a yes to it. More than
   four: say what it costs first, then ask for a
   yes to that number. An answer that does not say yes to it ("go ahead", "ok, what's next") is
   answered with the same question, and an unattended run creates nothing. The costs, in the
   user's words:

   1. each segment gets a smaller share of the buyers, so an A/B test in each one may never reach
      the buyers it needs; five segments need about 8,600 new subscriptions a month;
   2. each segment with a copy adds its new and copied products to store review and a copy of the
      flow or paywall to keep in step with the original;
   3. every segment past the one next to the anchor moves 30%, so those get the same prices as
      their neighbour; a segment `bands` lists under `no_copy` keeps the original.

   Shape (the form, not words to copy):

   > You asked for 6 intent segments. That costs:
   > 1. `main_paywall` had 6,200 new subscriptions last month; split six ways, a test in each segment may never reach the buyers it needs;
   > 2. 5 of them get a copy: 10 new products in store review, 5 copies of Main paywall to keep up;
   > 3. 84–100 and 68–83 both move +30%: the same prices for two segments.
   >
   > **Create 6 segments?** Or the default three.

4. **The app has no Intent Index:** a segment write fails with `segment_intent_index_unavailable`.
   The CLI lists no profile fields, so this error is the only sign. Say that Intent Index is not on
   for this app yet, and build nothing.

A segment's `profile_count` right after a create is not its size (`audiences` says why): never
judge a segment from it.

## The plan card

`prices.py plan` (SKILL.md), then the plan card with the main market's prices (the country with
the most revenue; the US when you cannot tell). Also say:

- for a segment below the anchor, what it gets instead of the original, from its `lever`: a new
  weekly plan (`add_weekly`, with its price and 3 days free), or per product a free trial at the
  same price (`trial`) or a lower price (`cut`, the product already has an introductory offer);
  and that this is a cheaper way in to test: more buyers is likely, more revenue only a test shows;
- **Low retention** ([Read](#read), step 7, `low` true): no trial question. One line names the
  app's annual first renewal, the market's from Adapty's [State of In-App Subscriptions
  2026](https://adapty.io/state-of-in-app-subscriptions-report/) for that category, region and
  start, and that a trial would mostly give days to users who leave, so Low gets a lower price;
- **otherwise, `new_trials` true: ask whether free trials suit the app,** as its own question on
  the card: a trial gives the first days away, and where each use costs money (an AI app, for one)
  a trial user who never pays can cost more than the trial brings. A yes to the card does not
  answer it. On no trials, run `plan` again with `--no-trials` (those products get the lower price
  instead, a new weekly plan comes without a trial) and show the new card;
- a row `prices.py` explains as "kept" (no grid point within the cap, or the plan ladder);
- two segments with the same new price for a plan: expected, not a problem to solve. The store's
  price grid landed +20% and +30% on one point, so at this price the two steps do not differ. Say
  so in one line ("at these prices High and Medium-high come out the same: the top two steps do
  not differ here") and keep both prices, with no other prices of your own and no offer to change
  them;
- any `notes` (a store with no prices: no store connection, so no copy is sold there);
- **the original has no `label`** (in its `flows get` or `paywalls get --json`; leave this out
  when `--help` of `flows update` or `paywalls update` has no `--label`): one question on the card
  offers one label for the original and its copies, so they are easy to find later, made from the
  original's name in the label form (lower case, `-` for each space, only Latin letters, digits,
  `.`, `-` and `_`, at most 32), for example `main-paywall-intent`. Only a yes to it sets the
  label ([Copies](#copies)). An original with a label needs no question: its copies keep it.

On a yes, keep `plan.json`: every later step reads it.

## Products

For each segment with `copy: true`, and each of its products with `copy: true` (a product with
`copy: false` stays the original, in the copy too):

1. **Check the store connection first:** `product-groups list --store app_store` and
   `--store play_store`; exit 4 with `missing_store_credentials` means that store is not connected.
   Say so and offer to connect it now; on a yes invoke `store-connection`, then check again. Without
   that skill, the dashboard pages
   ([App Store](https://adapty.io/docs/app-store-connection-configuration),
   [Google Play](https://adapty.io/docs/google-play-store-connection-configuration)). A store still
   not connected gets no copies; the run goes on with the other one.
2. **Create the copy:** `products create --title "<original title> <segment short name>"
   --period <PERIOD> --access-level-id <ACCESS_LEVEL> --price-usd <the original's US price>`. The
   short name is the segment title without "Intent: " ("Annual High"); never a price. The title
   becomes the App Store reference name, unique in the group. **The new weekly plan**
   (`new-weekly`, `new: true`) has no original: `--title "Weekly <short name>" --period weekly`,
   the access level of the product in its `from`, and `--price-usd` its US price from the plan.
3. **The ID card,** once for all copies: everything permanent. The new store product IDs: propose
   `<original ID>.<short name>` in lowercase, each run of characters other than letters and digits
   a dot (`com.app.annual.high`, `com.app.annual.84.100`): the App Store takes no hyphen; on Google
   Play a new base plan on the original's subscription, hyphens there (`annual-high`, `annual-84-100`). The App Store group: a product
   read names none, so take it from `product-groups list --store app_store`; with one group use it,
   with more the card asks which one holds the original. A Google Play trial's offer ID
   (`annual-low-trial7d`): every Google Play trial a copy gets, new or kept, has one, its base plan
   then `trial` and the days (`weekly-low-trial3d`). The new weekly plan: the App Store ID of the
   product in its `from` with the last part `weekly`, then the short name (`com.app.monthly` →
   `com.app.weekly.low`); on
   Google Play a new base plan on that product's subscription (`weekly-low`).
4. **Push** each copy, with `--yes` from the ID card:
   `products push <COPY_ID> --store app_store --store-product-id <ID> --group-id <GROUP>
   --screenshot review.jpg --yes`, and `--store play_store --store-product-id <the original's
   subscription> --android-base-plan-id <BASE_PLAN> --yes` (the new weekly plan: the subscription
   of the product in its `from`). **A segment whose `conditions` limit `platform`** to Apple
   platforms (`iOS`, `iPadOS`, `macOS`, `visionOS`) pushes its copies to the App Store only, and to
   `Android` to Google Play only: no user on the other store sees that copy. The plan card and the ID
   card say so. **The App Store review screenshot** is
   a JPEG of the screen with the purchase button, taken once and used for every copy: for a flow,
   ask `flow-generator` for an App Store review screenshot; for a paywall, ask the user for a
   screenshot of it from the app.
5. **Prices,** once per store the copy was pushed to: `prices.py file --plan plan.json --segment
   <SEGMENT_ID> --product <PRODUCT_ID> --store <STORE> --out <FILE>`, then `product-prices set
   --product <COPY_ID> --file <FILE> --dry-run`. When the preview matches the plan card, the same
   command with `--wait --yes` (the plan card's yes covers it); when any previewed price differs,
   show those prices and save only on the user's yes to them.
6. **Trial,** per the product's `trial`: `none` pushes nothing; `keep` gives the copy a free trial
   of the original offer's `duration` in each store that has it (a console trial: the length and
   store the user named); `3d` and `7d` a free trial of 3 or 7 days.
   One `product-offers push --app <APP_ID> --product <COPY_ID>
   --store <STORE> --file <FILE>` per store, `--dry-run` first, then `--yes` (the plan card's yes
   covers it). The files:

   ```json
   {"offer_type": "introductory", "title": "7-day trial", "offer_mode": "free_trial", "duration": "one_week"}
   ```

   ```json
   {"offer_type": "promotional", "store_offer_id": "annual-low-trial7d", "title": "7-day trial",
    "phases": [{"type": "free", "duration": "P7D", "recurrence_count": 1}], "eligibility": "new_customer"}
   ```

   App Store `duration` is a word (`three_days`, `one_week`); Google Play an ISO 8601 length
   (`P3D`, `P7D`). The App Store trial needs no offer ID and applies on its own, so the copy's
   `offer_id` is the Adapty `id` of the Google Play offer, from `product-offers list` after the push,
   also when the original binds its App Store introductory offer
   ([offers](https://adapty.io/docs/create-offer)).

Read each copy's status per store with `products get`: `vendor_products.<store>.store_status` for
every store it was pushed to. `approved` is ready; `in_review` is waiting for the store;
`action_required`, `draft` or `rejected` needs the user in App Store Connect or Play Console; null
means Adapty has no status: ask the user to look the product up in that store's console and say
whether it is active. Only their answer to that question counts, never an earlier general word
("assume everything is approved").

## Copies

One copy for each segment with `copy: true`, of the same kind as the original: a placement holds
flows or paywalls, never both.

**A flow:** invoke `flow-generator` with one request: duplicate the flow's live version, rename the
copy (`flows update --name`; a duplicate is named "<flow name>_copy") to "<flow name> · <segment
title>", swap each product with `copy: true` for that segment's copy (and its offer), add the new
weekly plan when the segment has one, as a plan of its own before the longer ones with its offer
and the selected plan unchanged, and when the segment's `annual_first` is true make the annual plan
the one selected first and drop the trial line from the screen; then validate and publish. The copy keeps the design, copy and screens of the
original, label included, so it is always a `flows duplicate`, never a `flows create`: when the
duplicate fails, stop there and report it. After a yes to the label on the plan card, the request
starts with `flows update --label <label>` on the original, so each duplicate keeps it. After a no,
the request says that the user declined a label, so `flow-generator` does not ask again.

**A `custom` paywall:** from the original's `paywalls get --json`, `paywalls create --title
"<paywall title> · <segment title>" --products '<the original's list, each product_id swapped for
its copy and offer_id for the copy's offer or null>' --remote-configs '<the original's
remote_configs as read>' --json`, plus `--screenshot-id` and `--web-purchase-url` as read, and
`--label` with the original's `label`, so the copies stay in its group (leave `--label` out when
the original has none or `paywalls create --help` has no `--label`). After a yes to the label on
the plan card, first `paywalls update <original> --label <label>` (the label alone: nothing else
of the original changes), then each create with that `--label`. Over MCP, `paywalls_update` with
every field of `paywalls_get` as read and `label`, and `label` on `paywalls_create`. The new
weekly plan goes in `--products` before the longer plans. When `annual_first` is true, the annual
product goes first in `--products` (the list is the display order). Products, offers and remote configs are what the copy carries; **the screen is the app's
own code**, so the copy looks like the original only when that code draws the paywall's products
and remote config rather than fixed product IDs: say so on the plan card, and the app code goes to
`adapty-integration`.

## Placement

Only when every copy is ready in every store it was pushed to (`approved`, or a null status the
user confirmed active). Until then, stop here and report what is waiting.

1. Read the placement again (`placements get`); anything changed since Read is a new card.
2. **A running A/B test** on the audience that shows the original (`flow_ab_test` or `ab_test`
   entry): stop and say so; stopping it is `ab-tests`' job. Nothing here starts or stops a test.
3. **The placement card** asks one question: live now, or an A/B test first. It shows both, top to
   bottom: one audience per segment with a copy, then the default with the original. A segment
   without a copy (the anchor) gets no audience: those users fall through to the default, and so do
   the users of a segment's range who fail its condition (High on Android when High is iOS only).
   - **Live now:** each intent audience shows its copy, for every user in it, from the write.
   - **A/B test first:** each intent audience runs a test, its copy against the original, 50/50;
     the copy goes live in a segment only when the user picks it as the winner. The card says when
     each test ends, from that segment's `test` in `prices.py bands` or `prices.py segments`: the
     chance, at least 14 days, the most days, and for a small test that the new prices stay when
     nothing leads.

   When the placement has other audiences (not the default), the card also asks where the intent
   audiences go, above or below them, naming each and what it shows.

   **Only an answer that picks one goes on.** One that picks neither ("yes", "go on", a yes to the
   prices) gets the same question again: nothing is written and nothing goes to `ab-tests`, not
   even a draft.
4. **Live now:** on a yes, `audiences` writes it, with every other entry passed back as read.
5. **A/B test first:** on a yes, invoke `ab-tests` with one test per segment that has a copy:
   placement, segment, arms (the original and the copy, flows or paywalls as the placement holds),
   50/50, and the position the user chose. It creates the drafts and starts each after its own
   card; a test placed below other audiences needs its `audiences` row first, which `ab-tests`
   asks for.

Shape of the choice (the form, not words to copy):

> Your two copies are approved in both stores. How should they reach users on `main_paywall`?
>
> 1. **Live now:** Intent: High sees its copy ($59.99 a year), and Intent: Low its own ($5.99 a
>    week, 7 days free on the annual plan), from now on.
> 2. **A/B test first:** in each of those two segments, half see the copy and half see Main
>    paywall. A test ends when one leads in revenue per viewer with an 80% chance, after at least
>    14 days and at most 60; if nothing leads by then, the new prices stay.
>
> Medium and everyone without a score keep Main paywall either way.

## Resuming

A second run (after the stores approved the copies, or after a stop) reads first and creates
nothing it finds:

- copy products by title ("<original title> <short name>", and "Weekly <short name>"), from
  `products list`;
- copies by name ("<name> · <segment title>"), from `flows list` or `paywalls list`;
- audiences already on the placement.

Show the pick again, naming the one the copies were made from, then rebuild `plan.json` from the
same reads and show the plan card again before any write: the earlier yes is not visible in this
run, and the segments or prices may have changed. A push still to do gets its ID card. For each
copy product, a step is done when a read shows it, and redone when it does not: pushed to a store
(`products get` lists that store), priced (its `product-prices list` matches the plan), its trial
(`product-offers list` shows it per store, when the segment has one), its copy selling the copy
products and offer (`flows config get`, or `paywalls get` for a paywall). A store push or a trial
made now on a product whose copy already exists is followed by that copy's update (`flow-generator`
for a flow; `paywalls update` with the whole body from `get` for a paywall), then the placement.

## Report

One block: the placement's audiences top to bottom with each segment's prices in the main market
(or its running test), what is still waiting (a store review, a store connection), and one next
step. After live now, the next step offers an A/B test of one copy; after the tests started, it
offers to read their results through `ab-tests`:

> **Next:** to see whether the new prices earn more, I can set up an A/B test in one segment, its
> copy against Main paywall, through `ab-tests`. Want that for Intent: High?

(the form, not words to copy)
