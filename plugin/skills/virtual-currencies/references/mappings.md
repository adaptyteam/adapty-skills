# Currencies and mappings: shapes, the mapping file, refusals

Open this when you read a currency, build a card, or meet a refusal. The commands and the yes
rules are in `SKILL.md`.

## A currency

`list` returns `data[]` and `meta` (`pagination`, and `remaining_count`: how many more currencies
the app can create, out of 20). Each currency: `virtual_currency_id`, `code`, `name`,
`description` (or `null`), `created_at`, `updated_at` and `products_count` (deleted products
included).

`get` adds `mappings[]`, ordered by `product_id`. `updated_at` is an integer in milliseconds and
changes with any change of the currency or of one of its mappings: it is the token of the next
write.

- `code`: letters, digits and `_`, unique in the app, the letter case counts. The app, the Server
  API and the analytics filter know the currency by it. **It never changes after the create.**
- `name`: the display name. `description`: optional.

## A mapping

One product has at most one mapping in a currency. A mapping holds no product name: take the names
from `products list`.

A mapping item: `product_id`, `product_type` and `rules`, the list of its grant rules. `rules` is
the whole truth of the mapping: read it, write it.

`product_type` comes from the product's `period` in `products list`: `weekly`, `monthly`,
`two_months`, `trimonthly`, `semiannual` and `annual` are `subscription`, any other period
(`lifetime`) is `one-time`. It never changes in a mapping. A product with no mapping credits
nothing and writes no ledger row.

### A rule

Each rule has an `id` and a `trigger`. The server gives the `id`: a read shows it for every rule,
also on a mapping saved before rules existed (its ids stay the same from read to read). A read
shows all six keys of a rule (`id`, `trigger`, `amount`, `expires`, `credit_schedule`, `stopped`),
with `null` for the keys the rule does not use.

| `trigger` | Product | Gives | Keys |
|---|---|---|---|
| `purchase` | one-time | `amount` coins for each purchase | `amount`, `expires` |
| `purchase_or_renewal` | subscription | `amount` coins at each payment: the first one and each renewal | `amount`, `expires` |
| `free_period_start` | subscription | `amount` coins at the start of each free period (a trial, a free offer period) | `amount`, `expires` |
| `schedule` | subscription | a scheduled credit: `credit_schedule.amount` coins every `credit_schedule.interval`, while the subscription is paid | `credit_schedule`, `stopped` |

- `amount`: whole coins, above 0. A schedule rule has no top-level `amount`: its amount and expiry
  are in `credit_schedule: {"interval": "day" | "week" | "month", "amount": <coins>, "expires":
  <expiry or none>}`.
- `stopped` (schedule rules only): `true` stops the scheduled credits of that rule for every user
  at once; the coins already granted stay. `false` starts them again from the next slot; slots
  inside the stop are never granted.
- The keys `amount_overrides` (on a rule) and `ends` (in `credit_schedule`) are reserved: the
  server refuses them.
- **Rules of one trigger on one mapping have the same `expires`** (schedule rules are out of this
  rule). Their amounts add up into one credit: two `purchase_or_renewal` rules of 500 and 100 with
  the same `expires` give 600 at each payment. Two such rules with different `expires` are refused,
  as one credit holds one expiry for each currency. The way out: on a subscription, give the coins
  that expire otherwise as a schedule rule; on a one-time product, give them in another currency.

**`expires`:** no `expires` key or `null` means the coins never expire (a read shows `null`).
Otherwise one object, with the types each trigger allows (a read of `period_end` shows
`"value": null`):

| `expires` | Means | Allowed on |
|---|---|---|
| `{"type": "period_end"}` | the coins expire when the paid or free period ends: at the renewal, or when the subscription ends | `purchase_or_renewal`, `free_period_start` |
| `{"type": "duration", "value": "P30D"}` | an ISO 8601 duration (days, weeks, months or years, above 0), counted from the grant | `purchase` |
| `{"type": "intervals", "value": 2}` | N intervals of the schedule after the slot of the credit (1 or more), and at the end of the paid streak at the latest | `schedule` (in `credit_schedule`) |

### How a scheduled credit runs

- The first payment of the subscription starts a paid streak: its time is the anchor of the
  grid. The first credit comes at once, then one at each step of the grid: `day` at the time of
  day of the anchor, `week` every 7 days, `month` on the anchor day (the last day of a shorter
  month, then back to the anchor day).
- A renewal moves nothing: the grid stays on the anchor. A credit comes only for a slot that a
  payment covers: no credit in a free period, in a billing retry with no access or after the
  subscription ends. A gap in paid time ends the streak; the next payment starts a new one, with a
  credit at once.
- In the store's billing grace period no slot is granted and no coin of the streak expires; a
  payment in grace grants the missed slots.
- Sandbox subscriptions get a credit about every 5 minutes, whatever the interval.
- The interval cannot be longer than the product's billing period (a monthly schedule on a weekly
  plan is refused). One mapping holds at most one schedule rule that is not stopped for each
  interval.

### Rule changes and the old fields

- **A change of a rule reaches each user from their next payment;** until then they keep the old
  values. A new schedule rule starts for a paying user at their next payment, on the grid of their
  streak. A deleted rule (or mapping) gives the current paid period its slots and none after.
  Only `stopped` acts at once.
- A rule that the old fields cannot express (a schedule, an expiry after a duration, two rules of
  one trigger) works only when the feature is on for the app ("Refusals the server sends").
- **The old fields `credit_per_purchase`, `credit_per_cycle`, `expiring` and
  `credit_on_trial_start` are deprecated:** a read still has them, with a value only when one rule
  of their trigger gives it, else `null`: `credit_per_purchase` is the amount of the one
  `purchase` rule, whatever its expiry; `credit_per_cycle` and `expiring` need one
  `purchase_or_renewal` rule that expires never or at the period end.
  Never read the coins from them; read `rules`. A `null` old field on a mapping with rules is not an
  empty mapping.

Example of a subscription mapping, not values to copy:

```json
{"product_id": "<monthly plan uuid>", "product_type": "subscription", "rules": [
  {"id": "<rule id as read>", "trigger": "purchase_or_renewal", "amount": 500, "expires": {"type": "period_end"}},
  {"id": "<rule id as read>", "trigger": "schedule", "stopped": false,
   "credit_schedule": {"interval": "week", "amount": 20, "expires": {"type": "intervals", "value": 2}}}
]}
```

## The mapping file and the MCP list

`create` and `mappings upsert` take a list of whole mapping items: the CLI from a JSON file
(`--file`, a JSON array with at least one object), the MCP tool as a list parameter. Up to 200
items in one upsert, one item for each product.

```json
[
  {"product_id": "<annual product uuid>", "product_type": "subscription", "rules": [
    {"trigger": "purchase_or_renewal", "amount": 50, "expires": {"type": "period_end"}}]},
  {"product_id": "<coin pack uuid>", "product_type": "one-time", "rules": [
    {"trigger": "purchase", "amount": 10}]}
]
```

- **Each item is the whole mapping, and its `rules` the whole list of its rules:** a rule left out
  is deleted. To change one rule, send every other rule as the read shows it.
- **Send each rule you keep with its `id` as read;** a new rule goes without an `id`, and the
  server gives it one (read the currency again to see it). A stop or a change of a rule keeps its
  `id`. Never make up an `id`: the server saves an unknown one as a new rule with another `id`.
- Send `rules` and none of the old fields. When the MCP tool's schema has no `rules`, a rule write
  goes through the CLI or the dashboard: say so, and never squeeze a schedule or an expiry into
  `credit_per_cycle` or `expiring`.
- The upsert never removes a mapping: a product it does not name keeps its mapping as it is.
- The CLI checks the file before it reads or asks: not JSON, not a list or an empty list is exit
  2, and nothing is sent. It passes the items as written: the server checks the rules.
- The answer is the currency with all its mappings and `changes`: `created`, `updated` and
  `unchanged`, each a list of product ids. Name them as products when you read it back.

## Building the card

From the read just before the write. The card names currencies and products, never ids; only a
balance adjustment names the user by their ID and the currency by its code, as a user has no other
name.

**A mapping change:** one line for each rule that differs from the read. Say each rule as one
sentence, in the currency's coins:

| Rule | Sentence |
|---|---|
| `purchase` | `<coins> <currency> for each purchase` |
| `purchase_or_renewal` | `<coins> <currency> at each payment` (never "once") |
| `free_period_start` | `<coins> <currency> at each free period start` |
| `schedule` | `scheduled credit: <coins> <currency> every <interval>` |

Add the expiry when there is one: `, expire at the period end`, `, expire <duration> after the
purchase`, `, expire <N> intervals later`.

| The read has | The item | Card line |
|---|---|---|
| no mapping for the product | any | `<product>: new, <sentence of each rule>` |
| a rule | the same `id` with other values | `<product>: <old sentence> → <new sentence>` |
| no such rule | a rule with no `id` | `<product>: new rule, <sentence>` |
| a rule | no rule with its `id` | `<product>: <sentence> → none` |
| a schedule rule | the same rule, `stopped` changed | `<product>: <sentence>, stopped` (or `started again`) |
| every rule the same | the same | leave it out of the card: the server reports it as `unchanged` |

Then: **each user gets the new rules from their next payment;** past grants stay. For a stop:
**no scheduled credit of that rule from now on, for any user;** a start later does not give the
credits missed during the stop. For a one-time product: purchases from now on credit the new
numbers.

On an App Store product, a `duration` expiry makes it an expiring consumable, with Apple's own
terms; add one line that it needs Apple's approval and link
https://developer.apple.com/in-app-purchase/expiring-consumables/.

**A removal:** one product for each removal, as `<product>: <sentence of each rule> → none`, and
**its purchases stop giving coins, with no ledger row to show it;** an open schedule finishes the
current paid period.

**A create:** the code, the name and each mapped product with its coins; **a currency can never be
deleted and its code never changes;** the app then has one place fewer of its 20. Add one line: a balance belongs to one user profile, so an app whose players do not sign in
loses their coins on a reinstall or a new device; the app should identify users
(https://adapty.io/docs/virtual-currency-balance#balances-profiles-and-devices).

**A name or a description:** old → new of what changes; the rest stays.

**A balance adjustment:** from the balances read just before it (`profiles balances get`), one
line `<user>: <balance> → <balance after> <code>, <direction>, <operation>`, then the feature, and
the reference ID and the comment when you send them. The user is named as the user gave it (a
customer user ID or a profile ID). For a debit, add the `available` coins when they differ from
the balance. Then: **the balance changes at once;** an undo is a new adjustment the other way.

Example of the line's shape, not words to copy:

> user_123: 40 → 50 GEMS, credit, adjustment
> Feature: support_compensation. Comment: lost coins after a crash

## Refusals the server sends

Say the reason in plain words and ask; never retry with changed values to get a write through.

- **409 `virtual_currency_conflict`:** the currency changed after your read; nothing was written.
  Read again, new card, new yes.
- **400 on create:** the code is used in the app, or the app has 20 currencies. The CLI and the
  tools pass the server's text as it is.
- **400 on a mapping:** `errors` maps the path of the field (such as
  `upsert.0.subscription.rules.1.expires`, item and rule counted from 0) to the server's text, and
  `error_code` names the refusal (with several refused fields, the first one's; every field is
  listed): `mapping_requires_rules`, `trigger_not_allowed`, `duplicate_rule_id`,
  `duplicate_schedule_interval`, `rule_expires_conflict` (two rules of one trigger with different
  `expires`; the text names the way out, "A rule"), `invalid_mapping_shape`, `invalid_rule_shape`,
  `expires_type_not_allowed`, `invalid_expires_value`, `reserved_key` or
  `schedule_interval_longer_than_billing_period`. A wrong type, an unknown key or trigger, or a
  missing key is `base_error`: read the path and the text. Say the reason at the product and the
  rule it names.
- **409 `mapping_rules_not_expressible`:** a write in the old fields over a mapping whose rules
  those fields cannot express; nothing was written. Read the currency again and write `rules`.
- **400 `grant_rules_not_enabled`:** the feature is not on for the app, so the server refuses a
  rule that the old fields cannot express, and nothing was written. Say so and stop; the rules that the old fields can express,
  a stop and a removal still work.
- **404 on a removal:** the product has no mapping in the currency (already removed?). Read the
  currency again.
- **403:** the sign-in may read but not write, or the app belongs to another account.
- **429:** too many calls; the CLI waits and tries a read again by itself. Wait a few seconds
  before the next call.
