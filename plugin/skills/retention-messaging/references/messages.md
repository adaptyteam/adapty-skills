# Retention messages: bodies, limits, numbers, refusals

Open this when you write a message, edit one, read its numbers or meet a refusal. The commands and
the yes rules are in `SKILL.md`.

## A message

`messages get` returns `data`: `message_id`, `name`, `type` (`default`, `promo` or `realtime`), `state`
(`in_review`, `live`, `rejected`, `inactive`), `title`, `body`, `image` (`url`, `file_name`,
`alt_text`, or `null`), `header_position` (`above_body` or `above_image`), `products[]` (`id`,
`store_id`, `title`, `period`, `association`: `type` `promo_offer` or `plan_switch`, `id`,
`store_id`, `title`, and for a `promo_offer` the product that has the offer, `product_store_id` and
`product_title`; or `null`), `bullet_points[]` (`bullet_id`, `image`, `alt_text`, `text`),
`localizations[]` (`locale`, `title`, `body`, `status`, `bullet_points[]` with `text`), `audiences[]`
(`audience_id`, `title`: the ones that show it) and `ab_tests[]` (`ab_test_id`, `name`, `status`: its
Draft and Live tests). `pending_changes` counts the edits not live yet (`in_review`, `rejected`,
`send_failed`); a message with one can still be `live` and `ready`.

`title`, `body` and the bullet texts are the English (`en-US`) source; `localizations` never holds
`en-US`. A message has no environment field: `--mode` is asked only where the server needs it.

A message goes live only after Apple approves every language, English too; until then it stays
`in_review`, and a language Apple has not approved falls back to English. `rejected`: Apple
turned down at least one language or image; the choices are in `SKILL.md`, Workflow step 7.

## Limits

- `name`, `title`, `body` required. `title` up to 66 characters, `body` up to 144, `alt_text` up
  to 150, a bullet text 1–66 after trimming spaces. Every language has the same limits.
- Up to 5 bullet points, not on a promo. Each language has a text for every bullet point.
- `locale` is an App Store Connect locale code, exact case. Most languages are the language code
  alone (`ru`, `ja`, `it`, `ko`, `pl`, `sv`); a region or a script is part of the code only when
  App Store Connect lists it (`de-DE`, `pt-BR`, `en-GB`, `zh-Hant`). The full list is Apple's
  [locale shortcode table](https://developer.apple.com/documentation/appstoreconnectapi/managing-metadata-in-your-app-by-using-locale-shortcodes).
  No repeat, never `en-US`. The server refuses any other code: "A refused locale" below.
- Header image (not on a promo): PNG, 3840 px wide, 160–2160 px tall, no transparency, up
  to 10 MB. Bullet icon: PNG, 1024 × 1024 px, no transparency, up to 10 MB. The CLI checks each
  file before it asks or sends anything; a bad file, damaged PNG data too, is exit 2 naming the file and the rule.
- A default message and a realtime text take no offer; a promo message links one offer or plan switch to each
  product and takes no image and no bullet points. `header_position` and `type` never change.
- A product is in at most one active default message; any number of promo messages and realtime
  texts can share it, and their audiences' order decides which one a subscriber sees. An app still on the old rules:
  `SKILL.md`.

## Create: the CLI file

`messages create --app <app> --mode <sandbox|production> --file <message.json> [--image <header.png>] --yes`,
and for a promo or a realtime text who sees it: `references/audiences.md`, "Show to".
The file is the message body; a bullet point names its icon with `image_path` (relative to the
file's folder), never `image_index`:

```json
{
  "name": "Annual: stay",
  "type": "default",
  "title": "Before you go",
  "body": "Keep your plan and your saved progress.",
  "alt_text": "A calendar with a year of progress",
  "header_position": "above_body",
  "products": [{"store_id": "com.example.annual"}],
  "bullet_points": [{"image_path": "icons/progress.png", "alt_text": "A chart", "text": "Your progress stays"}],
  "localizations": [{"locale": "de-DE", "title": "Bevor du gehst", "body": "Behalte deinen Plan und deinen Fortschritt.", "bullet_points": [{"text": "Dein Fortschritt bleibt"}]}]
}
```

A promo product carries its link: `{"store_id": "<product>", "association": {"type": "promo_offer", "store_id": "<offer>", "product_store_id": "<offer's product>"}}`
(or `plan_switch` with the other plan's store id and no `product_store_id`), from the suggest
commands. `<product>` is the plan the subscriber cancels; `<offer's product>` is that plan or another
one in its subscription group. Take both values of the offer from one row: two plans can have
offers with the same `store_id`.

Over MCP, `messages_create` takes the same fields as parameters (`message_type` for `type`), with
no image and no bullet points; add those afterwards with the CLI or the dashboard.

## Edit: changes only

Name only what changes. The CLI and the tool read the message, merge the change and write the
whole message; what is not named stays (every language, bullet point, icon, the image, the
products).

- Simple fields: `name`, `title`, `body`, `alt_text` (CLI also `--name`, `--title`, `--body`,
  `--alt-text`).
- `localizations[]` by `locale` (adds a new one or changes that one), with `bullet_texts` by
  `bullet_id`.
- `bullet_points[]` by `bullet_id` (`text`, `alt_text`); `products[]` by `store_id` (a new one is
  added; leave out `association` to keep it, `null` removes it; a `promo_offer` you write again keeps
  its `product_store_id` from `messages get`).
- Removes, only explicit: `remove_localizations`, `remove_bullet_points`, `remove_products`,
  `remove_image` (CLI also `--remove-image`). Removing a bullet point removes its text in every
  language.
- CLI only: a new header image (`--image <png>`), a new icon (`image_path` on a saved bullet
  point), and a new bullet point: no `bullet_id`, with `image_path`, `text` and `texts` holding its
  text for every language of the message.

A CLI change file (`--file`) that changes the German body and a bullet text, adds a bullet
point and removes French; the file also takes the simple fields and `remove_image`, and refuses a
key it does not know:

```json
{
  "localizations": [{"locale": "de-DE", "body": "Dein Plan und dein Fortschritt bleiben.", "bullet_texts": {"<bullet_id>": "Dein Fortschritt bleibt"}}],
  "bullet_points": [{"image_path": "icons/sync.png", "text": "Sync everywhere", "texts": {"de-DE": "Überall synchron"}}],
  "remove_localizations": ["fr-FR"]
}
```

Refused before anything is sent (exit 2): nothing to change, one object named twice or both
changed and removed, a new image with `--remove-image`, a text for a language or a bullet point the
same change removes, `texts` on a saved bullet point, a new bullet point without `image_path` or
`text`, a field given both as a flag and in the file. Refused after the read, before the write:
removing a language, bullet point or product the message does not have, a `bullet_id` it does not
have, a language missing a bullet point's text (the refusal names it), or a read that misses a
field of the full write, also a non-null association without `type` and `store_id` (CLI and
MCP); the CLI also refuses a field of the wrong type, such as an `image` that is not null or an
object. Over MCP, a new image or
a new bullet point is refused with the CLI command to name.

## The numbers

The fields below mean the same in `messages list` and in the report ("The report" below), which
gives them for the days you choose. `messages list` returns `data[]` with `message_id`, `name`,
`type`, `state`, `products_count`, `started_at`, and six numbers over the last 12 months, plus `meta.pagination` (`page`,
`pages`, `count`) and `meta.exists` (whether the environment has any message at all, filters
aside). Each row also has `audiences[]` and `ab_tests[]`, as in `messages get`. An Adapty
test message is never in the list.

| Field | Dashboard column | What it is |
|---|---|---|
| `shown` | Shown | cancel-screen views, one per subscription per UTC day: retained, churned and still pending |
| `retained` | Retained users | views followed by a payment for the next period (or the offered switch) before a cancel or expiry |
| `saved_users` | Saved users | views with no cancel within 24 hours |
| `retention_rate` | Retention rate | retained ÷ (retained + churned) × 100; pending views are left out |
| `save_rate` | Save rate | saved users ÷ views older than 24 hours × 100 |
| `saved_revenue` | Saved revenue | what retained subscribers paid after the view, USD, before Apple's commission |

In the list, rates have one decimal and are `0.0` when nothing is counted yet. Saved users above
retained is normal: a saved subscriber whose next payment has not come is not retained yet. A default message
often shows fewer views than an Everyone promo on the same product, because it is the Fallback; a promo with
few or no views can sit below an audience that answers first. The numbers of a message that is an A/B
test variant include its views in the test; the variants' comparison is `ab-tests results`. The
dashboard table counts the period selected above it (Last 30 days by default), so its numbers
can differ from the list's. More:
https://adapty.io/docs/retention-messaging-analytics

## The report

`report` gives the numbers of any days in the last six months, split the way the user asks. It asks
Apple nothing and changes nothing, so it runs with no setup status, no message list and no yes:

```bash
$ADAPTY retention-messaging report --app <app> --mode production \
  --date-from <YYYY-MM-DD> --date-to <YYYY-MM-DD> --group-by product --group-by country --json
```

- **Days are UTC and both count.** Take today from `date -u +%F`. A week is Monday to Sunday.
- **Split:** `--group-by` `message`, `product`, `country` or `date`, once each, in any mix; only
  the ones the user asked for. None gives one total row. `--message-id` keeps one message.
- **A file:** `--csv > <file>` instead of `--json` writes every row (CLI only). A scheduled job can
  run this command as it is: it asks nothing and takes no `--yes`.
- **Many rows** (a split by day and country can give thousands): write them to a file and add them
  up with a script, never by eye. Over MCP, add them up in an `analytics_execute` program that calls
  `retention_messaging_report`.
- **No such command after the beta try, and no such tool:** say so and offer the last 12 months in
  total from `messages list`, or the dashboard's Messages page for other days.

`data[]` holds the rows, `meta` the request and `calculated_at`. A row has the fields of its split
(`date`; `product_id`, `product_name`; `country`; `message_id`, `message_name`, `message_type`,
`message_status`, `message_started_at`, `promo_offer_id[]`, `plan_switch_product_id[]`) and the
fields of "The numbers", plus `churned`, `pending` and `matured` (views older than 24 hours).

- **An empty rate (`null`) means no outcome is known yet,** or no views at all: say that, never 0%.
  Rates are percents with two decimals.
- **A total over rows:** add the counts and the revenue, then compute the rate from the sums
  (`retained` ÷ (`retained` + `churned`), `saved_users` ÷ `matured`); never average rates. Round
  revenue only after adding.
- **Realtime texts count in every split** (`message_type` `realtime`). Split by message, every
  message of the environment is there: one with no views is a row of zeros with an empty product,
  country and day. An empty `data[]` means no views in these days.
- **`Unknown` is a view with no known country.** The country comes from the subscriber's purchases,
  so it can be wrong for someone who changed their store country.
- **`message_status` is the state Adapty last saved,** and `message_started_at` can be later than the
  first view.
- **Outcomes are as of `calculated_at`:** the same days read later can give other numbers.
- **In sandbox, outcomes can be missing:** Adapty imports only production purchases for analytics.

**Run one report at a time:** an app gets one running report and 5 requests in 10 seconds. The CLI
and the tool wait and try again by themselves when the service is busy. A report stopped as too
long or too large never runs again as it was, over the CLI or MCP: take fewer splits, or shorter
parts of the period one after another and add up their rows, and tell the user what you changed.

## Refusals the server sends

Refusals of an audience, Show to or a test: `references/audiences.md`, "Refusals".

| `error_code` | It means | You do |
|---|---|---|
| `app_store_credentials_missing` | no App Store keys | the App Store setup first (`SKILL.md`, step 1 of the Workflow) |
| `apple_rm_api_access_denied` | Apple has not approved the app | Apple's request form, with `realtime-url get` |
| `realtime_url_unavailable` | the app has no App Store notification setup | the dashboard's App Store setup |
| `performance_test_required` | production before a passed test | run the test first |
| `performance_test_already_running` | a test runs | wait, read the status again |
| `active_sandbox_transaction_missing` | no active sandbox subscription | the user buys the longest plan in sandbox, then start again |
| `performance_test_request_rejected` | Apple refused the test | a new sandbox purchase, then try again |
| `apple_retention_messaging_error` | Apple failed to answer | try a read again later; never repeat a write blindly |
| `retention_product_claimed` | another default message has the product; on an app still on the old rules, for a promo, another promo has it | pick another product, or deactivate the other |
| `retention_default_message_missing` | a promo on a product with no default; only on an app still on the old rules | create the default first |
| `retention_dependent_promo_messages` | the change would leave an active promo on a product with no default; only on an app still on the old rules | change or deactivate the promo first |
| `retention_message_invalid_status_transition` | activate a message that is not inactive, or deactivate one that is not live | read its state; say so |
| `retention_bullets_not_allowed`, `retention_image_not_allowed` | bullets or an image on a promo | drop them |
| `retention_default_association_invalid`, `retention_promo_association_invalid`, `retention_message_type_immutable` | the wrong link for the type | fix the links |
| `retention_promo_offer_invalid` | the named product does not have this offer, or is not in the subscription group of the canceled plan | `promo-offers suggest` for the canceled plan, then both values from one row |
| `retention_message_not_found` | no such message in this app; in a report, no such message in this environment | take the id from the list, or from a report by message |
| `retention_ab_test_locked` | a Live A/B test, named in the text, uses the message; an edit, a status change, a retry, a resubmit or a discard | name the test and offer to stop it: `references/audiences.md`, "A/B tests of an audience". A pause of its audience does not unlock it. After the stop, offer the write again with its card |
| `retention_report_busy`, `throttled` | other reports run, or too many requests | wait the seconds it names, then once more |
| `retention_report_timeout`, `retention_report_too_large` | the report was stopped; no data came | fewer splits or a shorter period; never the same report again |
| `permission_denied` | not the user's app, or a read-only MCP sign-in | another app, or sign in with write access |

### A refused locale

Apple takes only App Store Connect locale codes, so the server refuses any other `locale` on a
create or an edit, over the CLI (exit 4) and MCP alike, and stores nothing. The error is on
`localizations.<N>.locale`, in this shape, not words to copy:

> Unsupported Retention Messaging locale "ru-RU". Use "ru". Supported App Store Connect locale codes: ar-SA, bn-BD, ca, …

`Use` comes only when one code has that language (`nb` and `nb-NO` get `no`); the list is every
supported code, the same codes as Apple's locale shortcode table under "Limits".

- **The code is the language of the text.** Write again only with the code from `Use`, or with
  the code of that same language that the user picks from the list. Never put a text under the
  code of another language.
- **No code for the language** (no `Use`, and the list has none, for example Filipino): leave that
  translation out and tell the user that App Store Connect has no code for it.
- **Before an edit, read the message.** When it already has a translation under the new code, the
  write replaces that text: show the user the saved text and the new one, and write only after a
  yes to replace it.
- Write again only after the user's yes.
