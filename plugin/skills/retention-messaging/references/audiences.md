# Audiences, Show to and A/B tests

Open this to read or change who sees which retention message, to create a promo or a realtime text
for some subscribers, or to work with an A/B test of an audience. The command table and the general
yes rules are in `SKILL.md`.

## The audience list

`audiences list --mode <m>` returns `data`: `enabled`, `version`, `audiences[]` top first
(`audience_id`, `title`, `segment_ids`, `paused`, `serves.message_id`, `warnings`, `ab_test`: the
Draft or Live test, or `null`), `messages[]` (`message_id`, `name`, `type`, `state`, `live`,
`products`) and `products[]` with `default_message_id`. The read changes nothing and needs no yes.

- **Tell it as an order, by name:** who, then the message, top first, then the default message of
  each product (the Fallback). `segment_ids` `[]` is Everyone; take segment names from
  `segments list --page-size 100`.
- **Say what does not answer:** a paused audience, and each warning. `never_reached`: Everyone
  audiences above take all its products. `partly_reached`: they take some. `skipped`: its message is
  not live. `last_known_fields`: a segment filters on a value Adapty knows only as last reported,
  such as the app version.
- **`version` `0` with no audiences and a live promo in `messages[]`:** two states read the same, and
  `messages get` does not tell them apart. **The list is not made yet:** each live promo answers
  everyone on its products, before the default, and the first write makes the list and gives each
  active promo an Everyone audience at the bottom. **Every promo was created with Show to `nobody`:**
  nobody sees one, and a write adds only what it names. Unless you know how the promos were created,
  tell the user both and ask which it is; a card for a write here says both too.
- **`enabled` `false`:** audiences are off for this app. Say so and write nothing here: audiences,
  Show to, realtime texts and tests are refused; default and promo messages work. `messages get` can
  still name an audience of a message: nothing uses it while audiences are off, so leave it out.

## Every audience write

1. Read the list right before the card and keep its `version`.
2. Show the card. **One card and one yes per write.**
3. On the yes, write with that version (`--list-version`; MCP `version`), never a newer one.
4. The answer is the whole new list with its new `version`: say what changed, and use that version
   for the next write.

**`audience_list_version_conflict` means that the list changed after your read and nothing was
saved.** Read it again, tell the user what changed, show a new card and wait for a new yes, also when
their change still fits.

| Write | The card says |
|---|---|
| `audiences create` | environment, title, who, message, and its place: **with segments it goes to the top, so these subscribers get it instead of what they see now;** for Everyone it goes to the bottom. It works at once when its message is live, or starts paused (`--paused`) |
| `audiences update` | the old and the new value; what is not named stays, its place too. `--segment` and `--template` replace the whole Who: pass every segment that stays, and use `--everyone` only when the user asks for everyone. A new message: a Draft test keeps the old message as its first variant. A pause: its subscribers go on to the next audience or the default message at once |
| `audiences order` | the current and the new order, by name, **every audience once, paused ones too;** subscribers of several audiences can get another message at once; name an audience that ends up below an Everyone audience with the same products, since nobody reaches it |
| `audiences delete` | **it cannot be undone;** its subscribers go on to the next audience or the default message at once; its Draft test is deleted too; its message stays. Offer the pause instead, in the same card |

**Who:** segments and templates mix, and a subscriber in any one of them matches. Templates:
`free_trial`, `paying`, `new_users:<days>` (1 to 365; MCP `templates: [{"template": "new_users", "days": 7}]`).
A template becomes a segment of the app: say so. Over MCP, Everyone is no `segment_ids` and no
`templates` on a create, and `segment_ids: []` on an update.

Example of the shape, not words to copy:

> Move "Trial users" to the top in production.
> - Now: 1. Paying users, 2. Trial users, 3. Everyone.
> - New: 1. Trial users, 2. Paying users, 3. Everyone.
> - **Subscribers in both groups get the Trial users message from now on.**
>
> Save this order?

## Show to: who sees a new message

`messages create` takes `--show-to` for a promo or a realtime text (MCP `show_to`, with the version
inside it):

| Show to | Who sees it |
|---|---|
| `everyone`, with the list version | everyone on its products whom no audience above catches: a new audience at the bottom |
| `some`, with `--segment` or `--template` and the list version | only these subscribers: a new audience at the top |
| `nobody` | nobody until an audience uses the message; no audience is made |

Left out, it is `everyone`. Read the list first and put who sees it into the create card. **When the
user names a group, never leave it out:** the message would go to everyone. A refused version creates
no message: read the list again, new card, new yes. An app with audiences off refuses `--show-to`.

A realtime text has the create file of a default message with `"type": "realtime"`: a title, a body,
products with no `association`, and an image and bullet points if the user wants them.

## A/B tests of an audience

A test splits the subscriptions of one audience between 2 to 4 variants: its own message first, then
other live promo messages or realtime texts, or "Without this audience" (`message_id` `null`): those
subscribers go on to the next audience or the default message. **These are not the tests of
`ab-tests`,** which are for paywalls and flows. `ab-tests list` gives `enabled`; `false`: tests are off
for this app, so say so and create none (a Live one can still be stopped).

**Create.** Read each message the user names (`messages get`) before the card. Start needs every one
`live`, with the same languages, each approved by Apple, and every count in its `pending_changes` at
0 (a live message can still have an edit waiting for Apple). Name what is not ready now; a translation, retry, resubmit or discard is a write of its own with its card. Then
`ab-tests create --mode <m> --audience <id> --variants '<json>'`, with the audience's current message
first: `[{"message_id":"<a>","weight":50},{"message_id":"<b>","weight":50}]`. Whole percents that sum
to 100, or no `weight` at all for an even split. An audience has one Draft or Live test at a time.

| Write | The card says |
|---|---|
| `ab-tests create`, `update` | audience, each variant by message name with its weight; it is a Draft, so subscribers see no change. `--variants` replaces all of them |
| `ab-tests delete` | the Draft is gone for good; audience and messages stay |
| `ab-tests start` | **the subscribers are split at once by these weights; until the stop, the weights, the messages of the test, and the audience's Who and message are locked; it cannot go back to a Draft.** A paused audience answers nobody: offer to resume it |
| `ab-tests stop` | the winner and what the audience shows from then on (below); **it cannot be undone or restarted** |

**A yes to the Draft is not a yes to the start.** Create the Draft, then show the start card.
**A test has no version to catch a change by someone else:** build each card from `ab-tests get`, read
it again right before the write, and when it changed show a new card and wait for a new yes.

**Results.** `ab-tests results <id>` (`--store-product-id` for one product) gives a row for each
variant: `subscriptions`, the fields of `references/messages.md`, "The numbers", and `p2bb`, the
probability in percent that its save rate is the highest. Name variants by message, never by id. The
leader is `leader_variant_id`; `null` is a tie. Below 95% say that the test has not settled it yet.
P2BB ignores revenue: with a discount in the test, show the saved revenue too. In sandbox only
`subscriptions` and `shown` mean anything: name no leader there.

**Stop.** Read the results, show them and **ask which variant wins; never choose it for the user,**
also when one leads clearly. Already named by the user: show the results in the card. The outcome:

- A message wins: it becomes the audience's only message at once, with no Apple review.
- "Without this audience" wins: the audience is paused.
- No winner (`--no-winner`; MCP leaves `winner_variant_id` out): the first variant stays.
- A paused audience stays paused.

`--winner` takes the `variant_id` of `ab-tests get`, not the message id. A stop changes the audience
list: read it again before the next audience write.

**A locked message or audience** (`retention_ab_test_locked`): nothing changed. Name the test and
offer to stop it as above, then offer the write again with its card. A title, a pause, a resume and
the order stay open while a test is Live. A message in more than one Live test (`ab_tests` in
`messages get`) stays locked until each one stops.

## Refusals

| `error_code` | It means | You do |
|---|---|---|
| `audience_list_version_conflict` | the list changed after your read; nothing was saved | "Every audience write" above |
| `retention_audiences_disabled`, `retention_ab_tests_disabled` | the feature is off for this app | say so; no other way in |
| `audience_message_invalid` | a default message, or one of another app or environment | pick a promo or a realtime text of this environment |
| `audience_segment_field_blocked` | a segment filters on the subscription product, its expiration date, the paid access level or a virtual currency balance | another segment, or offer a new one without the filter |
| `audience_segment_invalid`, `audience_not_found`, `retention_ab_test_not_found` | no such id here; a deleted audience takes its Draft test with it | read the list again |
| `audience_list_limit_reached` | 30 audiences made by users | the user picks one to delete |
| `audience_order_invalid` | an audience is missing, doubled or unknown | send each audience of a fresh list once |
| `retention_realtime_association_invalid` | an offer on a realtime text | drop the `association`, or make it a promo |
| `retention_ab_test_exists` | the audience has a Draft or Live test | show it: change the Draft, or stop the Live one |
| `retention_ab_test_variants_invalid`, `retention_ab_test_weights_invalid` | not 2 to 4 variants, a message twice, two without a message; or weights not summing to 100 | fix the variants, new card |
| `retention_ab_test_baseline_immutable` | the first variant is not the audience's message; on an update, not the first variant of the Draft | put that message first. The audience got a new message after the Draft: delete the Draft and create it again, a card each |
| `retention_ab_test_variant_unavailable` | a message is not live, or it is a default one | name it; another message |
| `retention_ab_test_languages_not_ready`, `retention_ab_test_variant_pending_edit` | a language missing or not approved; an edit waiting for Apple | name it; offer the translation or the discard, or wait |
| `retention_ab_test_not_draft`, `retention_ab_test_not_live` | the test is in another state | read it (`ab-tests get`) and say its state |
| `retention_ab_test_winner_invalid` | not a variant of this test | take `variant_id` from `ab-tests get` |
