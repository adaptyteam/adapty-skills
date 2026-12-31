# Apple Search Ads — Managing Campaigns

Everything under `adapty asa` is scoped to the company behind the token, not to one app.
No command in this file takes `--app` to select scope — `--app` is a list filter, covered in
[Scope filters](#scope-filters), with one exception: on `asa segments`, `--app` is the **Adapty**
app the segment is written to. See [Segments](#segments). Ids are the UUIDs printed by the
matching list command; never invent one.

All `list` commands paginate: `--page` (default `1`), `--page-size` (default `100`, max
`1000`) — prefer one big page over a pagination loop. Counting entities costs nothing
extra: every list response carries `meta.pagination.count`, so `--page-size 1` answers
"how many X do I have" without walking pages.

Every `list` and `get` command in this file returns metadata only, no metrics. Every number
— spend, ROAS, or anything else — comes from `asa metrics`.

## Account and discovery

| Command | Notes |
|---|---|
| `asa whoami` | Company, how access was granted (`access_source`), Apple connection state, and the company's effective request budgets (`limits`). Run this first. Ads Manager access comes from the trial (`access_source: trial`) or a subscription (`payg`, `legacy`); `none` means every other `asa` command answers `402 ads_manager_subscription_required`. A `trial` works like a subscription until the trial ends — then the same commands start answering `402`, which is an access change, not a broken command. |
| `asa connect [--no-wait]` | Prints the Apple authorization link and waits for the link to be completed; `--no-wait` returns immediately instead of waiting. |
| `asa apps list` | Apps promoted in Apple Search Ads; pagination only. Its rows supply `--adam-id` for `campaigns create`. |
| `asa orgs list` | Apple Search Ads organizations; pagination only. Each row carries two identifiers, not interchangeable: `internal_id` (a UUID) and `org_id` (Apple's numeric id). `--org` on `campaigns create` takes `internal_id` — passing the numeric `org_id` fails with "Invalid org ID format." Each row also carries `payment_model` (`LOC`/`PAYG`), which tells you whether campaigns in that organization need Invoicing Options — see [Line of credit](#line-of-credit-organizations). |

## Campaigns

| Command | Flags | Notes |
|---|---|---|
| `asa campaigns list` | scope filters only | Metadata only. Rows carry `campaign_type` (`null` when not set). |
| `asa campaigns get <id>` | positional UUID | Metadata only; carries `campaign_type`. |
| `asa campaigns create` | `--org`, `--name`, `--adam-id`, `--country` (repeatable), `--daily-budget`; optional `--status` (`ENABLED`/`PAUSED`, no default), `--budget` (lifetime), `--target-cpa`, `--bidding-strategy`, `--supply-source` (repeatable, default `APPSTORE_SEARCH_RESULTS`), `--billing-event` (`IMPRESSIONS`/`TAPS`, default `TAPS`), `--ad-channel-type` (`DISPLAY`/`SEARCH`, default `SEARCH`), and the five `--invoice-*` flags together (`--invoice-advertiser`, `--invoice-order-number`, `--invoice-contact-name`, `--invoice-contact-email`, `--invoice-billing-email`) | `--org` takes the UUID (`internal_id`) from `asa orgs list`, not that row's numeric `org_id`; `--adam-id` comes from `asa apps list`. `--status` has no default — pass `--status PAUSED` to launch without spending until you enable it. `--target-cpa` must be lower than `--daily-budget`. The response carries `serving_status` and `serving_state_reasons`; on `NOT_RUNNING` the command prints the reason and the command that fixes it — see [Max Conversions](#max-conversions-campaigns) and [Line of credit](#line-of-credit-organizations). |
| `asa campaigns update <id>` | at least one of `--name`, `--status`, `--country`, `--daily-budget`, `--budget`, `--target-cpa`, `--bidding-strategy`, `--campaign-type` (alone is a valid change), or the five `--invoice-*` flags together | `--campaign-type` is Adapty's own label (Brand, Generic, Competitor, Discovery, Custom, Max Conversions), never sent to Apple. The `--invoice-*` flags replace the stored Invoicing Options as a whole — pass all five, since a partial set exits `2` before anything reaches Apple. |
| `asa campaigns bulk-create` | exactly one of `--file` (JSON structure, `-` for stdin) or `--from-file` (Apple Ads template); `--org-id` required with `--from-file`; optional `--preview`, `--no-wait`, `--poll-interval` (default `5`), `--timeout` (default `900`), `--origin keyword_suggester` | Creates a whole structure as one queued operation — see [Bulk operations](#bulk-operations). `--origin keyword_suggester` marks every keyword in the structure as a Keyword Suggester term: pass it only if each one is used as `keywords recommend` returned it, otherwise omit it. A structure that sets a different `origin` exits 2. |
| `asa campaigns bulk-status <operation-id>` | positional UUID, printed by `bulk-create`; pagination flags page the per-object log | One operation's counts and the per-object log, each failure with its reason. |
| `asa campaigns bulk-list` | optional `--status` (`pending`/`running`/`success`/`partial`/`failed`, repeatable), `--app` (UUID), `--created-from`/`--created-to` (`YYYY-MM-DD`); pagination | This company's bulk operations, newest first, one row per operation with its verdict — no per-object detail. Use it to recover an `operation_id` you lost, then read it with `bulk-status`. A cheap catalog read. |

### Bulk operations

`bulk-create` replaces a loop over `campaigns create` + `ad-groups create` + `keywords add`. The
structure nests: `campaigns[]`, each with `negative_keywords[]` and `ad_groups[]`, and each ad group
with `keywords[]`, `negative_keywords[]` and `ads[]`. The command counts those nodes and shows the
counts in its confirmation prompt, so read that line before answering.

Two inputs, and they take different org identifiers. `--file` is the JSON structure — the request body
itself — and `--file -` reads it from stdin. `--from-file` takes a native Apple Ads template
(`Campaign_And_Adgroup_Template.xlsx` or a keywords `.csv`), converts it server-side first, and needs
`--org-id`: **the numeric `org_id`, not the `internal_id` UUID that `campaigns create --org` takes.**
That is the one place in this file where a command wants Apple's number. Conversion problems print with
their sheet, row and column; an error there exits `2` and creates nothing.

`--preview` prints the converted structure and stops without creating anything. Preview every template
before submitting it: a bulk operation has no undo, and there is no delete in the `asa` topic, so a
structure that is half wrong leaves objects you cannot remove. The printed preview is also the fastest
way to get a starting JSON file — save it, edit it, submit it with `--file`.

By default the command polls until the operation reaches `success`, `partial`, or `failed`, printing
progress as the counts change. `partial` lists every object that was not created with Apple's reason,
and the objects that did succeed stay. `--no-wait` prints the `operation_id` and returns, for a
structure too large to sit through. `--timeout` (default `900` s) only ends the *polling* — the
operation keeps running on the server, and the command tells you to read it later with `bulk-status`.
A timeout is therefore not a failure and not a reason to resubmit.

The 15-item practice for `keywords add` does not govern a bulk structure, which is one operation with
per-object failure reporting rather than an all-or-nothing batch. What replaces it is the preview.

### Max Conversions campaigns

A campaign created with `--bidding-strategy MAX_CONVERSIONS` succeeds and then sits at
`serving_status: NOT_RUNNING`, `serving_state_reasons: ["AUTOMATED_KEYWORDS_REQUIRED_AD_GROUP_MISSING"]`,
until it owns an **automated ad group**. The two writes are one unit — never create the campaign alone:

```sh
adapty asa campaigns create --org <org-uuid> --name <name> --adam-id <adam-id> --country <code> --daily-budget <amount> --bidding-strategy MAX_CONVERSIONS --idempotency-key <run>-camp
adapty asa ad-groups create --campaign <campaign-uuid> --name <name> --automated --idempotency-key <run>-ag
```

`--automated` sends `automated_keywords_required: true` and `automated_keywords_opt_in: true`, so it
cannot be combined with `--automated-keywords`. Apple schedules and runs that ad group itself: it sends
no `start_time` (`--start-time` alongside it exits `2`), it must stay `ENABLED` (`--status PAUSED` exits
`2` — pause the campaign instead), and `--default-bid` becomes optional. A plain ad group does not
satisfy the requirement, not even with `--automated-keywords`.

### Line of credit organizations

When an organization's `payment_model` is `LOC` it bills by line of credit, and Apple requires
Invoicing Options on every campaign in it. Without them the campaign is created and sits at
`serving_status: NOT_RUNNING`, `serving_state_reasons: ["MISSING_BO_OR_INVOICING_FIELDS"]`. Pass all
five flags in one call — a partial set exits `2` before anything reaches Apple:

```sh
adapty asa campaigns create --org <org-uuid> --name <name> --adam-id <adam-id> --country <code> --daily-budget <amount> --invoice-advertiser <advertiser> --invoice-order-number <number> --invoice-contact-name <name> --invoice-contact-email <email> --invoice-billing-email <email> --idempotency-key <run>-camp
```

The same five flags on `campaigns update <id>` set the Invoicing Options on a campaign that already
exists. They map to `loc_invoice_details`: advertiser → `client_name`, order number → `order_number`,
contact name → `buyer_name`, contact email → `buyer_email`, billing email → `billing_contact_email`.
Read `payment_model` from `orgs list` before a launch; do not assume `PAYG`.

## Ad groups

| Command | Flags | Notes |
|---|---|---|
| `asa ad-groups list` | scope filters only | Metadata only. |
| `asa ad-groups get <id>` | positional UUID | Metadata only. |
| `asa ad-groups create` | `--campaign`, `--name`, `--default-bid` (optional with `--automated`); optional `--automated` | Apple also requires a pricing model and a start time; the CLI defaults `--pricing-model` to `CPC` (the only other option is `CPM`) and `--start-time` to today if you don't pass them. `--automated` creates the automated ad group a Max Conversions campaign needs — see [Max Conversions](#max-conversions-campaigns). |
| `asa ad-groups update <id>` | at least one field | The campaign is resolved server-side and is never passed on update. |

## Ads

| Command | Flags | Notes |
|---|---|---|
| `asa ads list` | scope filters only, **no `--app`** | Ads hang off ad groups, not apps directly — filter by `--ad-group` or `--campaign` instead. Metadata only. |
| `asa ads get <id>` | positional UUID | `serving_state_reasons` in the response explains a non-running ad. |
| `asa ads create` | `--ad-group`, `--creative-id`, `--name` | The creative id comes from `asa creatives list`. |
| `asa ads update <id>` | `--name` and/or `--status` | The creative and the parent ad group are fixed at creation and cannot be changed. |

## Keywords

| Command | Flags | Notes |
|---|---|---|
| `asa keywords list` | scope filters only | Metadata only. Filter by `--ad-group` — unfiltered, this is the widest read in the surface. |
| `asa keywords recommend` | `--adam-id` (Apple App Store ID from `asa apps list`) and `--country` (one two-letter ISO code per call) required; optional `--type` (`brand` / `generic` / `competitor`), `--page`, `--page-size` | A read: keyword suggestions for one of your apps in one country — the rows the dashboard's Keyword Suggester shows, one per term, sorted by `relevance` (0–100; `null` until scored, those rows last). `category` is `my_brand`, `competitor_brand`, `other_brand` or `generic`. Without `--type` every row comes back; `brand` keeps `my_brand`, `generic` keeps `generic`; `competitor` reads the brand terms of the app's competitors (selected in the dashboard, or picked automatically) and also lists those competitors with their build state. Terms the account's campaigns already target in that country are hidden (`summary.hidden_existing` counts them). Read `preparation.status` before the list: the call starts the app's preparation itself; `in_progress` or `not_started` means the rows are incomplete, so read again in 30–60 seconds; `failed` is retried by a later call, not sooner than 15 minutes. `summary` and the page footer cover every row, not only the page, and `summary` ignores `--type`. Terms carry `relevance`, `popularity`, `organic_rank` and `existing_status`, but no bid and no match type: those are the user's decision, then `asa keywords add` loads the chosen terms at 15 per call. |
| `asa keywords add` | `--ad-group` plus `--text` (repeatable) and/or `--from-file`; optional `--bid`, `--match-type` (`BROAD`/`EXACT`, default `BROAD`), `--status` (`ACTIVE`/`PAUSED`, default `ACTIVE`), `--origin keyword_suggester` | Batch call, capped at 100 keywords per call — the skill's own practice caps a single call lower, at 15 (see `SKILL.md`'s `## Never`). `--from-file` reads one keyword per line, trims each line, drops blank lines, and combines the result with any `--text` values. Default match type is `BROAD`, which widens spend beyond exact matches; pass `--match-type EXACT` to narrow it. `--origin keyword_suggester` marks the keywords as Keyword Suggester terms: pass it only if every keyword in the call is used as `keywords recommend` returned it, otherwise omit it. |
| `asa keywords duplicates` | `--app` (required); optional `--country` (repeatable ISO code), `--ignore-match-type` | The same keyword text, country and match level repeated across ad groups or campaigns of one app, each group listing where it sits. No MCP tool: compare against `asa_keywords_list` filtered by the app. |
| `asa keywords update <id> [<id>...]` | one or more positional ids | The same change (e.g. `--bid`, `--status`) is applied to every id in the list. `--text` is only valid when a single id is given — you cannot bulk-rename keyword text. |

## Negative keywords

| Command | Flags | Notes |
|---|---|---|
| `asa negative-keywords list` | scope filters only | Metadata only. `ad_group_id` is empty (`null`) on campaign-level rows; `--campaign-level-only` keeps only those rows. |
| `asa negative-keywords add` | exactly one of `--ad-group` / `--campaign`, plus `--text` (repeatable); optional `--match-type` (`BROAD`/`EXACT`, default `EXACT`), `--status` (`ACTIVE`/`PAUSED`, default `ACTIVE`) | `--all-ad-groups` applies the negative keyword to every ad group in the campaign and requires `--campaign`. Same 100-item batch cap as `keywords add`, and the same 15-per-call practice (see `SKILL.md`'s `## Never`). Default match type here is `EXACT` — the opposite of `keywords add`'s `BROAD` default. |

## Product pages

| Command | Flags | Notes |
|---|---|---|
| `asa product-pages list` | see Scope filters | Read-only, metadata only. |
| `asa product-pages sync [--adam-id]` | `--adam-id` optional | Queued rather than awaited; the response's `replayed` field is what tells the two outcomes apart. `replayed: false` means this call just queued a sync (the CLI prints "Sync queued."). `replayed: true` means one was already running and this call queued nothing new (the CLI prints "Already running; nothing new was queued."). The response also carries `state`, `sync_id`, and `accepted_at`. |

## Creatives

| Command | Flags | Notes |
|---|---|---|
| `asa creatives list` | see Scope filters | Yields the Apple `creative_id` that `ads create` needs. |

## Segments

`asa segments` turns campaigns, ad groups or keywords into an Adapty segment — an audience a
placement or an A/B test can route to its own paywall or flow. It is the Ads Manager
**Actions > Create segment from…** button as commands: one attribution filter over the Apple ids
of the chosen entities, named the way the dashboard names it. Unlike the rest of this file, these
commands write to **Adapty**, through the Developer API, not to Apple: nothing here spends money,
but nothing here is protected by an idempotency key either.

| Command | Flags | Notes |
|---|---|---|
| `asa segments list` | `--app` (Adapty app UUID); optional `--campaign` **or** `--ad-group` (one UUID) | The app's segments whose title starts with `[ASA]`. With `--campaign`/`--ad-group`, only those whose filter carries that entity's Apple id — **this is the duplicate check**, run it before every create. Reads the first 100 segments of the app only, so on an app with more, an empty answer is not proof; say so rather than creating blind. |
| `asa segments create` | `--app`; exactly one entity type: `--campaign` (repeatable) / `--ad-group` (repeatable) / `--keyword` (repeatable, with **exactly one** `--ad-group` as the lookup scope); optional `--title`, `--description`, `--yes` | Several ids of one type make **one** segment matching any of them, not one per id. Mixing types exits `2` before any request. Default title is the dashboard's: `[ASA] Campaign: <name>`, `[ASA] Ad group: <name>`, `[ASA] Keyword: <text>`, `[ASA] <N> campaigns: <three names> +<rest>...`. Keep it: the dashboard and `asa segments list` find these segments by the `[ASA]` prefix. Returns the full segment; `profile_count` starts at `0`. |
| `asa segments update <id>` | `--app`, the same entity flags; optional `--title`, `--description`, `--yes` | Replaces the filter with the entities passed. Title and description are read back and kept unless overridden. |

A keyword is stored as the attribution field `creative` — the portal's name for it — next to
`campaign` and `ad_group`. That matters only when you read a segment back with
`adapty segments get --app <app> <id> --json`.

### Which `--app`

`asa apps list` and `adapty apps list` both print an "app UUID", and they are **different ids**:
the first is the app as Apple Search Ads promotes it, the second is the Adapty app your SDK talks
to. `asa segments --app` takes the **Adapty** one. Never carry the UUID from `asa apps list` into
it, and when the company has more than one Adapty app, ask which one — the segment belongs to one
app and its placements.

### Segments outside the `[ASA]` shape

Country, app version, install date, custom attributes, or an ASA filter combined with anything
else: the general `adapty segments create|update`, which the `audiences` skill owns — field names,
filter syntax, and routing any segment into a placement.

### When the command is refused

- `unknown command` / no `segments` under `asa --help` — the installed CLI predates the topic.
  Re-resolve `$ADAPTY` per the skill's CLI section; if `@latest` lacks it too, it is unreleased.
- `405` on create or update — the CLI is new enough but the server has not opened segment writes
  on the Developer API yet. That is not a flag problem; do not retry with variations. Point the
  user at the dashboard route, https://adapty.io/docs/ads-manager-create-segments.

## Change history

Who changed what in the account, and when — read live from the Apple Ads API, so it also shows
changes made in Apple Ads itself, by Apple Support, or by another API tool. Nothing is stored on
Adapty's side, and Apple keeps 6 months. Probe `$ADAPTY asa change-history --help` first; when it
reports no such topic, try `npx --yes adapty@beta asa change-history --help` once.

| Command | Flags | Notes |
|---|---|---|
| `asa change-history list` | required `--campaign-group` (UUID from `asa orgs list`); optional `--date-from` / `--date-to` (`YYYY-MM-DD`, default the last 7 days, at most 14 days per call), `--entity-type` / `--event-type` / `--user-type` (repeatable enums), `--campaign` / `--ad-group` / `--entity-id` / `--user` / `--txn` (repeatable Apple ids), `--fields`; pagination | One organization per call — loop over `asa orgs list` for several. Newest first; each row is one transaction (`event_time`, `event_type`, `user_type`, `modified_by`) with the entities it touched, each carrying a `detail_id`. Default entity types are the campaign domain (`Campaign`, `AdGroup`, `Keyword`, `NegativeKeyword`, `Ad`, `Creative`, `LocationGroup`); `Org` and `AdAccount` can't be mixed with them. `--event-type` is `CREATE`/`UPDATE`/`DELETE`; `--user-type` is `CUSTOMER` (Apple Ads UI), `CUSTOMER_API` or `APPLE_SUPPORT`. `--fields` expands the page into flat rows (`field`, `old_values`, `new_values`); its page size is 10, a larger `--page-size` is refused, and a page that needs more than 20 lookups fails — narrow the filters or drop `--fields`. `page × page-size` must stay within 1000. |
| `asa change-history get <detail-id>` | positional `detail_id` from the list (`EntityType.entityId.txnId`); required `--campaign-group` | Field-level before/after of one entity in one transaction (`changes[]`: `field`, `old_values`, `new_values`) plus `entity_metadata`. Pass the list row's `campaign_group_id`. A `detail_id` Apple has no record of is a `404`. |

**This is the one surface that takes Apple's ids, not UUIDs.** `--campaign`, `--ad-group`,
`--entity-id` and `--user` take the numeric Apple ids printed in the change-history rows — the UUIDs
every other list prints match nothing here. `modified_by` is an Apple user id, never an email, so
don't present it as a person's name.

## Automations

| Command | Flags | Notes |
|---|---|---|
| `asa automations list` | pagination only, no scope filters | `status` in the response is `1` for active, `0` for stopped. |
| `asa automations get <id>` | positional UUID | Same `status` convention as `list`. |
| `asa automations create` | `--file rule.json` (or `--file -` for stdin); for an `add-as-keyword-to` rule also the action flags below | `--run-now` queues the rule's first run immediately after creation. The CLI checks that the file carries exactly one `actions` entry and exits `2` otherwise, on every create — the API stores one action and one condition per rule, and the one-condition half is enforced server-side, not here. |
| `asa automations update <id>` | one or more of `--stop`, `--start`, `--name`, `--file`, or an action flag | If you pass `--file`, that file must not carry `internal_id` — the CLI treats a JSON body with `internal_id` in it as an error, since that field is server-assigned. An action flag makes this a read-modify-write; see below. |
| `asa automations run <id>` | `--dry-run` optional | Queued; the command prints a run id. `--dry-run` evaluates the rule and logs what it would do without touching Apple. |
| `asa automations runs <id>` | positional UUID | Past runs for this automation, dry runs included. |

### The add-as-keyword action flags

**Never hand-write an `add-as-keyword-to` action's `params`, and never copy one from another
rule.** `params` is a union the API resolves by *shape*, with no discriminator: a key
belonging to a different action makes it pick that action's variant, silently drop the rest,
and still answer `200`. The classic result is a rule that reads "Add as keyword to 0 ad
groups" — the ad group is right there in the JSON, under the wrong key, and the rule does
nothing every time it runs. On this action the ad groups live in `targets.internal_ids`,
never in `ids`.

Pass these flags instead and let the CLI build the block. They fill in or override
`actions[0].params`, and they exit `2` on the mistakes the API would have accepted: an
action that is not `add-as-keyword-to`, a flag that does not belong to the rule's
`operate_with`, and a params block left incomplete — no target ad groups, no match type, no
bid source, or `set_to` with no bid. The error names the missing flag and why it is needed.

| Flag | Lands in | Values |
|---|---|---|
| `--target-ad-group` | `targets.internal_ids` | repeatable UUID; **required** — a rule with none does nothing |
| `--match-type` | `match_type` | `BROAD`, `EXACT`; **required**, the API has no default |
| `--cpt-bid-type` | `cpt_bid.type` | `ad_group_default_bid`, `set_to`, `search_term_current_cpt`, `keyword_current_bid`; **required**, the API has no default |
| `--cpt-bid` | `cpt_bid.value` | the bid itself with `set_to` (required there); a **percent markup** on the entity's own bid with `search_term_current_cpt` / `keyword_current_bid`; rejected outright with `ad_group_default_bid` |
| `--negate` / `--no-negate` | `negate` | `--negate ad-group` or `--negate campaign` adds the term as a negative at that level; `--no-negate` leaves none. Mutually exclusive, `search-term` rules only |
| `--skip-enable-duplicates` | `skip_enable_duplicate_keywords` | boolean, default off — `search-term` rules only; off means an existing keyword in the target ad group gets *enabled* |
| `--pause-original` | `pause_in_original_ad_group` | boolean, default off — `targeting-keyword` rules only |

Which flags apply is decided by the rule's own `operate_with`, and the wrong half is
refused rather than ignored:

| `operate_with` | Applicable |
|---|---|
| `search-term` | `--target-ad-group`, `--match-type`, `--cpt-bid-type`, `--cpt-bid`, `--negate`/`--no-negate`, `--skip-enable-duplicates` |
| `targeting-keyword` | `--target-ad-group`, `--match-type`, `--cpt-bid-type`, `--cpt-bid`, `--pause-original` |

Any other `operate_with` — `campaign`, `ad-group` — has no `add-as-keyword-to` action, so
these flags exit `2` there too.

**On `update`, an action flag turns the call into a read-modify-write.** The CLI fetches the
rule, rebuilds `actions[0].params` from the flags and writes the whole `actions` list back,
because the API replaces `actions` wholesale. Two things follow: an edit someone made in the
dashboard between the read and the write is overwritten, so say so before running it; and
this is also the way to *repair* a rule whose stored `params` carry the wrong shape, since
the rebuild keeps only what fits and takes the rest from the flags.

```sh
$ADAPTY asa automations create --file rule.json \
  --target-ad-group <ad-group-uuid> --match-type EXACT \
  --cpt-bid-type search_term_current_cpt --negate ad-group \
  --idempotency-key <key>
```

## Keyword autopilot

Beta. Both autopilots start in Preview (`dry_run`) for every app and the user switches each app to Live, one app or all at once; the CLI prints a
short beta notice on stderr once a day after an ordinary `asa` command (`ADAPTY_NO_AUTOPILOT_NOTICE=1`
silences it). The flow around these commands starts at `references/autopilot-readiness.md`. MCP tools:
`asa_keyword_autopilot_<command>`.

Adapty's keyword autopilot manages the bid of the keywords you enroll and can pause them.

| Command | Flags | Notes |
|---|---|---|
| `asa keyword-autopilot list` | optional `--status` (repeatable), `--paused-code` (repeatable), `--enabled` / `--no-enabled`, `--page`, `--page-size` (default `50`, max `200`) | Enrolled keywords, most recently updated first: `status`, `tier`, `paused_code`, the Apple bid as last synced, the last decision. `target_cpp` and `cap` are the ones in effect at the last check; `final_target_cpp` is the target it moves toward, by at most 15 % per check, and `target_source` is `client` (the client's own target for the app and country) or `enrollment`; `economics_source` is where the starting numbers came from (`country`, `app_average`, `client`, or `null` for a keyword enrolled before the field existed; see **Economics source** below). Each row's `internal_id` is the **autopilot keyword id**. `--enabled` keeps the keywords it manages, `--no-enabled` the ones it does not (unenrolled, awaiting activation, paused by you in Apple Ads). |
| `asa keyword-autopilot get <keyword-id>` | positional autopilot keyword id | One keyword's card: enrollment (with `economics_source`), current epoch (since the last bid change, with spend and funnel counts), recent decisions. |
| `asa keyword-autopilot enroll` | `--targeting-keyword`, `--target-cpp`; optional `--cap`, `--cr2-prior` and `--cr3-country` (both or neither), `--country`, `--aggressiveness` | Enrolls one keyword. `--targeting-keyword` is the **targeting keyword id** (`internal_id`) from `asa keywords list`, not an autopilot id. |
| `asa keyword-autopilot eligibility` | `--targeting-keyword` (repeatable, 1 to 200, at most 5 apps); optional `--target-cpp`, `--country`, applied to every keyword | Reads only, enrolls nothing. One line per keyword: `eligible` with its `economics_source` (`country` or `app_average`), or `not eligible` with a `reason`, and `default_cap`. |
| `asa keyword-autopilot bulk-enroll` | exactly one of `--ad-group` / `--campaign` (UUID) and `--keywords-file` (a JSON list, `-` reads stdin), `--target-cpp`; optional `--cr2-prior` and `--cr3-country` (both or neither, with `--keywords-file` only), `--country`, `--aggressiveness`, `--no-wait`, `--poll-interval` (default `5`), `--timeout` (default `900`) | Connects every eligible keyword of the ad group or campaign, or the keywords of the list, as one background operation. No `--cap` flag: the cap is computed for a keyword on its own country data, unless a keyword of the list carries its own. MCP: `ad_group_id`, `campaign_id` or `keywords`, `cr2_prior`, `cr3_country`, `wait_seconds`. |
| `asa keyword-autopilot bulk-status <operation-id>` | positional operation id | One operation: status, `considered`, `enrolled`, `ranked_without_spend`, `company_limit`, `connected_total` and a line per skip reason. |
| `asa keyword-autopilot unenroll <keyword-id>` | positional autopilot keyword id | Takes the keyword off the autopilot. |
| `asa keyword-autopilot status` | none | `enabled`, `apps` (`adam_id`, `mode` `dry_run` / `live` / `off` as in effect, `updated_at`, `updated_by`), company `dry_run` and `mode` (`live` when any app is Live), `effective_enabled`, `live_available`. Read an app's mode from `apps`, not from the company fields. |
| `asa keyword-autopilot update` | `--enable` or `--disable`; or `--mode` (`dry_run` / `live` / `off`) with `--adam-id` (one app) or `--all-apps` | Turns the part on or off, or sets the mode of one app or of every app. MCP: `enabled`; `mode` (`dry_run` / `live`) with `adam_id` for one app, without it every app; off is `app_enabled: false` with the `mode` the app gets back, and `app_enabled: true` with a `mode` brings it back. |
| `asa keyword-autopilot decisions` | optional `--date-from`, `--date-to`, `--keyword`, `--severity` (`action` / `alert`, repeatable), `--limit` (default `100`, max `500`), `--offset` (max `10000`) | Bid changes, pauses and alerts, newest first, each with `text.title`, `text.saw`, `text.why`, `text.decision` and `bid_from`/`bid_to` or `status_from`/`status_to`. `--keyword` takes an autopilot keyword id. |
| `asa keyword-autopilot report` | optional `--date-from`, `--date-to` (`YYYY-MM-DD`) | Per keyword for a window: status, tier, outcome numbers; `--json` has the daily rows. Heavy: at most 60 days; refused (422) for a company over its keyword limit or with more than 50000 journal entries in the window (the entry limit does not grow with the keyword limit: a large company asks one day at a time, and a much larger one is refused even for one day); daily rows end at the last complete day. |

**Two ids.** `keyword-autopilot list` prints the autopilot keyword id; `get`, `unenroll` and
`decisions --keyword` take it. `asa keywords list` prints the targeting keyword id; only `enroll
--targeting-keyword` and `eligibility` take it. Never pass one where the other is expected.

**Eligibility.** `default_cap` comes back only with a target and for an eligible keyword; for a
keyword on `app_average` it is the recommended cap, not a stored one; `suggested_start_bid` is
`default_cap` times the start bid ratio (default `0.55`), a hint only. Both are in the account
currency. Reasons: `not_found`, `autopilot_disabled`, `country_required`, `app_not_linked`,
`economics_unavailable` (neither the country nor the app's all-country average has enough data),
`already_enrolled`, `maximize_conversions`, `not_search_results`, `multi_country` (passing
`--country` does not help), `company_limit_reached` (the line also prints `company_limit` and
`company_connected`). The launch table is `references/autopilot-launch.md`.

**Economics source.** The starting conversions of a keyword come from the first source that has them,
and the source is stored on the keyword as `economics_source`:

| `economics_source` | The numbers | The cap |
|---|---|---|
| `country` | The country's own Adapty data | Computed when no cap is sent |
| `app_average` | The app's average over all countries, reduced by a safety factor; used when the country has too little data and the app has enough | The caller must send `--cap` |
| `client` | The pair the caller states: `--cr2-prior` (share of installs that start a trial) and `--cr3-country` (share of trials that become paid), decimals above 0 and up to 1 | The caller must send `--cap` |

Eligibility reports `country` or `app_average` (it takes no pair, so never `client`) and `null` for a
refused keyword. The pair is both or neither; it applies even where the country has its own data, and
then the Adapty numbers are not read. The cap of `app_average` and `client` is the caller's because the
automatic cap is fixed at enrollment and does not correct itself later.

**Company limit.** 50000 connected keywords by default, raised per company on the Adapty side; no
command raises it. Unenrolled keywords do not count, but enrolling one again takes a place.

**Enrolling.** `--target-cpp` is the target cost per paying user in the account currency (nothing is
converted). `--cap` is the bid cap in the same currency, used instead of the computed one; it limits
raises only while the keyword ramps and is tested, and a bid already above it at enrollment is not
cut. `--aggressiveness` (positive, default `1.0`) multiplies the computed cap and has no effect with
`--cap`. While the client has a target for the app and country, the enrollment target there is not used (`set-target` below). `--country` (two letters) is required when the campaign targets several. A keyword not
`ACTIVE` in an `ENABLED` campaign is still enrolled and waits (`enabled: false`,
`disabled_reason: awaiting_activation`). Enrolling makes no Apple call and sets no bid; the autopilot
acts at its next run (four a day plus one daily run) and counts from enrollment. Refusals: 404
unknown keyword; 409 already enrolled; 422 missing country, app without Adapty data, a country
without enough funnel data in the country and in the app, Maximize Conversions, not Search results,
several countries, company at its limit; 422 `enrollment_cap_required_error` when no `--cap` is sent
and the keyword stands on `app_average` or `client`.

**Bulk enroll.** Asks first, saying the places go to the keywords with the highest 28-day spend and
that there is no cancel; under `--json` or a pipe it needs `--yes`. The server answers 202 `queued`;
the CLI polls every `--poll-interval` seconds to `succeeded` or `failed`. `--no-wait` prints the
operation id and stops; after `--timeout` the command prints the id and exits 0 while the operation
keeps running. The same `--idempotency-key` and body replays the first answer; another key starts
another operation. A `failed` operation exits 1; one unfinished 90 minutes after creation reads as
`failed`, so read it again. Unknown scope: 404 `enrollment_scope_not_found_error`; no write access: 403.
`bulk-status` skip reasons: `paused_in_apple`, `already_enrolled`, `company_limit_reached`,
`maximize_conversions`, `not_search_results`, `multi_country`, `country_required`, `app_not_linked`,
`economics_unavailable`, `autopilot_disabled`, `cap_required`, `not_found`.

**A list of keywords.** `--keywords-file FILE` (`-` reads stdin) replaces `--ad-group` and `--campaign`:
a JSON array of 1 to 200 items `{"targeting_keyword_internal_id": UUID, "cap": amount, "target_cpp":
amount}`, no keyword twice; `cap` (at least 0.01) and `target_cpp` are optional per keyword. The id is the
targeting keyword id of `asa keywords list`, not an autopilot id. `--target-cpp` stays required and is the
target of every keyword without its own; `--country` and `--aggressiveness` apply to the whole list. A
`cap` is used as given (rounded to cents); a keyword without one gets the computed cap only when it
stands on its own country data, otherwise it is skipped as `cap_required`. `--cr2-prior` and
`--cr3-country` apply once to the whole list: every keyword then stands on `client`, and one without
a `cap` is skipped as `cap_required`. An ad group or campaign target carries no caps, so its keywords
in countries without own data are always skipped as `cap_required`. Everything else
is as for an ad group: one operation, the same skip reasons, the company limit, no cancel. An unknown,
deleted or foreign id is not refused: it is counted as `not_found`. `bulk-status` prints `Scope: keywords`
(`scope_id` is `null`). MCP: `keywords`, a list of `targeting_keyword_internal_id`, `cap`, `target_cpp`.

**What the autopilot writes to Apple Ads.** Only the keyword bid and the keyword status, and the status
only as `PAUSED`. It never resumes a keyword, adds or removes keywords, or changes match types,
negative keywords, budgets or ad group bids. A bid or pause done by hand is noticed at the next daily
run: a new bid is adopted; a keyword you paused leaves the autopilot (`disabled_reason:
external_pause`) and stays out after you resume it. It skips ad groups under a custom product page
A/B test.

**Preview and Live.** The mode is per app, separately for the keyword and the budget autopilot; a new app,
also one set up later, starts in Preview. An app runs Live only when Live is open globally, the company's part
is on and that app is Live. In Preview nothing reaches Apple Ads; a pause is only logged and can repeat;
stage, tier and the test window still advance. After switching an app to Live the next runs send its
decisions, and nothing from Preview is replayed. Switching an app back to Preview restores nothing.
A `list` row carries its app's `mode`.

**`update`.** No flag exits 2. `--enable` / `--disable` turn the company part on or off and keep every app's
mode. `--mode` needs `--adam-id` (one app) or `--all-apps` (every app the autopilot drives plus apps that
already have a mode); without one, or together with `--enable` / `--disable`, exit 2. An app of another
company: 404. Same state as now: "Nothing to change" (exit 0), nothing sent. `--mode dry_run` is always sent:
while the part is off every app reads `dry_run` in `status`, also one with Live stored. Live while
`live_available` is false: error, exit 1, nothing sent. Live: a stderr warning that Live changes keyword
bids and can pause keywords and never resumes one; then the usual confirmation. There is no "not connected"
state for keywords.

**Unenroll** makes no Apple call: bid and status stay (a paused keyword stays paused), history stays,
the row stays with `enabled: false`; repeating is harmless. Enrolling again starts the test over
(`ramp`, counters reset, the target in effect set to the new enrollment target). Enrolling a still-enrolled keyword, even `paused` or `human_review`, answers
409: unenroll first.

**Statuses and pause codes** (`status`, `paused_code`) and what to do about each:
`references/autopilot-review.md`, `## Keyword statuses` and `## Pause codes`. `tier` is the evidence
level since enrollment: `t0` nothing yet, `t1` taps, `t2` installs, `t3` confirmed payments.
`disabled_reason` is `unenrolled`, `awaiting_activation` or `external_pause`.

**Decisions window.** `--date-from` / `--date-to` take `YYYY-MM-DD` or an ISO 8601 datetime with `Z`
or an offset; a date as `--date-from` is the start of that UTC day, as `--date-to` covers the whole
day. Default `--date-to` is now and `--date-from` 7 days before it. An empty or reversed window
exits 2. The feed shows only `action` and `alert` decisions. Feeds are newest first and the default end
moves with every call, so page with a fixed `--date-to` (the hint prints it); past `--offset` 10000,
narrow the window.

## Budget autopilot

Beta, see above. MCP tools: `asa_budget_autopilot_<command>`. Adapty's budget autopilot moves daily
budget between a company's campaigns toward the ones that bring paying users cheaply, and its spend
guard pauses campaigns that spend without trials or payments.

| Command | Flags | Notes |
|---|---|---|
| `asa budget-autopilot status` | none | `enrolled`, `enabled`, `apps` (`adam_id`, `mode` `dry_run` / `live` / `off` as in effect, `updated_at`, `updated_by`; read an app's mode here), company `dry_run` and `mode` (`live` when any app is Live), `live_available`, last weekly run, `next_run_at`, `next_guard_check_at`, open decisions and spend guard alerts of the last 7 days. MCP: `with_campaigns` adds what `fronts` prints. |
| `asa budget-autopilot enroll` | none | Connects the whole company: on, in Preview. Already connected: says so and sends nothing, whatever its state. |
| `asa budget-autopilot update` | `--enable` or `--disable`; or `--mode` (`dry_run` / `live` / `off`) with `--adam-id` (one app) or `--all-apps` | Turns it on or off, or sets the mode of one app or of every app. MCP: `enabled`; `mode` (`dry_run` / `live`) with `adam_id` for one app, without it every app; off is `app_enabled: false` with the `mode` the app gets back, and `app_enabled: true` with a `mode` brings it back. |
| `asa budget-autopilot fronts` | optional `--campaign-group`, `--adam-id` | Campaigns managed or excluded, each with its app's `mode`, with budgets, pending changes, exclusions. Not paginated; largest monthly budget first. No MCP tool: `asa_budget_autopilot_status` with `with_campaigns`. |
| `asa budget-autopilot candidates` | optional `--adam-id`, `--country` (two letters), `--no-campaigns` (rows only; the campaign list of a large company runs past 100 KB) | Per app and country: `target_cpp` (estimate, or `null` with `target_cpp_reason`), `client_target_cpp`, observed `cpp`, `spend`, `payers`, eligible campaign and keyword counts, all in the row's `currency` (`null` is USD); then the campaigns with `currency`, `skip_kind` and a mixed roles hint. Slow, up to 45 s; works before connecting; writes nothing. MCP: `adam_id`, `country_or_region`, `include_campaigns`. |
| `asa budget-autopilot decisions` | optional `--date-from`, `--date-to`, `--campaign`, `--campaign-group`, `--adam-id`, `--severity`, `--decision-kind`, `--execution-status` (last three repeatable), `--limit` (default `20`, max `200`), `--offset` (max `10000`) | Budget transfers, skips and spend guard pauses, newest first. |
| `asa budget-autopilot exclude <campaign-id>` | campaign UUID from `asa campaigns list` | Stops the autopilot managing it. |
| `asa budget-autopilot include <campaign-id>` | campaign UUID | Lifts the exclusion. |
| `asa budget-autopilot set-target` | `--adam-id`, `--country`, `--target-cpp`, `--currency` | The client's own target for one app and country, in the account currency. Keyword bids move toward it from each keyword's next check, budgets from the next weekly review. |
| `asa budget-autopilot reset-target` | `--adam-id`, `--country` | Drops the client's target: keyword bids go back to each keyword's enrolled target from its next check, budgets to the estimated target from the next weekly review. |

**Not connected.** `enrolled: false` comes with `enabled: false`, `mode: dry_run`,
`live_available: false`. `update` then stops with an error (exit 1, nothing sent): run `enroll`
first. `set-target` and `reset-target` work without it while the company has a keyword enrolled in
the keyword autopilot, and do not connect the budget part; with neither they answer 404
`budget_autopilot_not_enrolled_error`. `enroll` always connects in Preview and asks for
confirmation; campaigns are picked at the next weekly run.

**Targets.** `target_cpp` is Adapty's estimate: what a paying user brings in over 180 days, used when
the client set none. `client_target_cpp` is the client's own; `null` when none, or when it was set in
another currency than the row's. `cpp` is the observed cost per paying user over the 28 mature days
ending at `data_complete_through`. `candidates` is slow: call it once; a 409 (too many campaigns), a
503 (the economics source did not answer in time) and a 429 show the server's message. Never convert
amounts between currencies. `set-target` sends the currency with the amount: pass `--currency` as
`candidates` shows it; any other is refused. Both writes ask for confirmation. Keyword targets in effect move toward the change by at most 15 % per check (a reset sends them back to each keyword's enrolled target); budgets take it from the next weekly review and are not moved by the write itself. A target moving 15 % or more from the stored one makes the campaigns of that app and
country skip one review.

**Campaigns in `candidates`.** `skip_kind` says why a campaign is not eligible.
`skipped_unsupported_setup` means Maximize Conversions or ads outside Search results: its budget is
left alone and it cannot be excluded by hand. `mixed_roles` (reasons `search_match`,
`broad_keywords`) is a hint and changes no eligibility.

**Preview and Live.** The mode is per app. Preview plans the weekly run and records decisions
(`execution_status: dry_run`, text ending "(dry run: not sent to Apple)"; a decision carries the mode it
was made in); it writes nothing to Apple Ads and locks no campaign. Budget moves only between campaigns of
apps in the same mode (Live with Live, Preview with Preview): a Live app with one campaign gets no
transfer, and a planned transfer whose app went to Preview before sending is not sent. Campaigns of a Live
app are locked (automation rules do not act on them), those of a Preview app are released. Live writes: the weekly run (Monday morning, UTC) changes campaign daily budgets, and the spend guard
(every 6 hours) can pause a campaign that spends without any trial or payment. It never resumes a
campaign it paused, never changes bids or keywords, never creates campaigns. Switching to Live
changes no budget at once. Turning it off or an app back to Preview stops further writes and restores
nothing. A managed campaign whose daily budget or status you change in Apple Ads while Live is
excluded (`excluded.reason: external_change`); budget amounts are in the campaign's own currency.

**`update`.** No flag exits 2. `--enable` / `--disable` turn the company part on or off and keep every
app's mode. `--mode` needs `--adam-id` (one app) or `--all-apps` (every app the autopilot drives plus apps
that already have a mode; an app set up later starts in Preview); without one, or together with `--enable` /
`--disable`, exit 2. An app of another company, or a company not connected: 404. Before `--enable` read
`apps`: any app in Live goes Live again, so set `--mode dry_run` first unless Live is what the user wants.
Same state: "Nothing to change" (exit 0). `--mode dry_run` is always sent. Live while `live_available` is
false: the CLI refuses (the API answers 409). Live: first lists on stderr the campaigns that go live (of that
app or of all, up to 20, then "and N more") with a warning, then the confirmation. On a company that is off,
`--mode live` only stores the app's mode (no campaign list); `status` still reads `dry_run` for every app
until the part is on.

**Exclude and include.** `exclude`: the budget stays, applied changes are not reverted, open unsent
changes are cancelled, the spend guard skips it; a campaign neither managed nor excluded answers 404.
`include` lifts the exclusion whatever its reason and answers success even when nothing was excluded;
the next weekly run decides, from the campaign's current budget.

**Feed filters.** Window rules as the keyword feed; default limit `20`. `--severity`: `routine`,
`notable`, `critical` (a spend guard trigger). `--execution-status`: `planned`, `sending`,
`retry_wait`, `applied`, `failed`, `dry_run`, `observation`. `--decision-kind`: `transfer`,
`transfer_blocked`, `test_batch`, `test_giveback`, `shrink_step`, `shrink_exit`, `shrink_dialog`,
`spend_guard_triggered`, `excluded_external_change`, `campaign_excluded`, `campaign_included` and the
`skipped_*` kinds (`skipped_no_economics`, `skipped_locked`, `skipped_ab_test`, `skipped_data_stale`,
`skipped_invalid_state`, `skipped_c_revised`, `skipped_budget_changed`, `skipped_metadata_stale`,
`skipped_no_data`, `skipped_unsupported_type`, `skipped_multi_country`). `--campaign` takes a
campaign `internal_id`, `--campaign-group` an organization `internal_id`, `--adam-id` an App Store ID.

**Fronts.** Each row: `front_type`, `status` (`active`, `closed_no_demand`, `building`, `shrinking`;
`null` when skipped), daily and monthly budget with `currency`, `pending_change`, `excluded`. `cpp`,
`payers`, `spend` and `target_cpp` are as of the last weekly run, not live.

**Request budgets.** Autopilot reads (`keyword-autopilot list` / `get` / `decisions` / `status` /
`eligibility` / `bulk-status`, `budget-autopilot status` / `fronts` / `decisions`): 120/min, shared
with catalog reads. `budget-autopilot candidates`: 6/min, one in flight per company (`429
cli_analytics_busy`, `Retry-After: 5`), cut at 50 s (`504 cli_read_timeout`). `keyword-autopilot
report`: 6/min, one in flight, cancelled after 50 s. The ten autopilot writes count in the 20/min
write budget (`## Request budgets`).

## Scope filters

Filters narrow the query itself, not the printed page: an unfiltered `asa keywords list`
pages through the whole account, while one ad group's list is a handful of rows. Always
scope a read.

| Filter | Lists that accept it |
|---|---|
| `--campaign-group` | campaigns, ad groups, ads, keywords, negative keywords, search terms, product pages, creatives — not `apps list`, `orgs list`, or `automations list` |
| `--app` | campaigns, ad groups, keywords, negative keywords, search terms, product pages, creatives |
| `--campaign` | ad groups, keywords, negative keywords, search terms, ads |
| `--ad-group` | keywords, negative keywords, search terms, ads |
| `--status` | campaigns, ad groups, ads (`ENABLED`/`PAUSED`), keywords (`ACTIVE`/`PAUSED`) |
| `--search` | campaigns, ad groups, keywords, negative keywords, search terms, ads — not product pages, creatives, `apps list`, `orgs list`, or `automations list` |
| `--campaign-level-only` | negative keywords only |

Id filters (`--campaign-group`, `--app`, `--campaign`, `--ad-group`) are repeatable and take
UUIDs. `--app`, `--campaign`, and `--ad-group` take the UUIDs printed by the matching list
command (`apps list`, `campaigns list`, `ad-groups list`). There is no `campaign-groups
list` — organizations and campaign groups are the same thing here, so `--campaign-group`
takes the `internal_id` UUIDs printed by `asa orgs list`. An id owned by another company
matches nothing — the page comes back empty rather than erroring, so an empty result is
not proof the entity doesn't exist anywhere, only that it isn't yours.

`asa ads list` has no `--app` filter, because ads hang off ad groups, not apps — use
`--ad-group` or `--campaign` to scope it instead.

## Status

```
Campaigns, ad groups, ads:  --status ENABLED | PAUSED
Keywords:                   --status ACTIVE  | PAUSED
```

The keyword enum is different from every other entity's — `ACTIVE`/`PAUSED`, not
`ENABLED`/`PAUSED`. There is no `DISABLED` value anywhere in the `asa` surface, on any
entity.

## Request budgets

Every `asa` command is rate limited per company, not per token. The table is the platform
default; budgets are raised per company, and `asa whoami` reports the effective ones under
`limits` (`read_limit_per_minute`, `keywords_read_limit_per_minute`, `keywords_read_burst_limit`
per 10 seconds, and the metrics fields described in the metrics reference). Plan against `limits` when it is present.

| Commands | Default budget |
|---|---|
| catalog lists and gets, automation reads | 120/min |
| `keywords list` | 30/min, burst 5 per 10s, its own 2-concurrent pool, 60s server timeout |
| `keywords recommend` | 10/min; the background preparation it starts runs at most once per 15 min per app |
| `change-history list` / `get` | 30/min, burst 5 per 10s, one request in flight per company (`Retry-After: 5` on `cli_analytics_busy`), 50s server timeout (`504 cli_read_timeout`) |
| all writes | 20/min |
| template conversion (`bulk-create --from-file`) | 10/min, one conversion at a time |
| `whoami` | 60/min |

`keywords list` is the heaviest metadata read in the surface — its own budget is on top of
the account-size reason to filter it in Scope filters. `metrics`, `metrics overview`,
both `search-terms` commands, and `competitors summary` share a separate analytics pool with its own
budget and its own `429 cli_analytics_busy`; that pool and its numbers live in the metrics
reference, not here. `change-history` reads Apple live, so it
adds Apple's own failures: `429 cli_upstream_rate_limited` carries Apple's `Retry-After`, and
`403 cli_ad_account_unreadable` means the organization can't be read at all — a revoked Apple token, an
organization no longer linked, or Apple refusing access — so retrying won't help; check `asa whoami`.

A budget running out answers `429 cli_rate_limit_exceeded` with the wait in `Retry-After` —
a different code from `cli_analytics_busy` (that other pool's concurrency cap) and from
`cli_cooldown_active` (the token-wide escalation described next). The CLI already waits
out and retries the first 429 of any command on its own — the exact `Retry-After`, up to
60 seconds, cool-downs excluded — so a 429 that reaches you means the retry also failed and
the budget is genuinely exhausted; don't loop, wait for the window to reset or reduce the
call. A rejection counts as a strike only when the same command is refused again before its
previous `Retry-After` has run out; twenty strikes within 5 minutes escalate into
`429 cli_cooldown_active`, a cool-down scoped to the token (5m → 30m → 3h) that stops every
`asa` command from that token, not just the one that tripped it.

Two transport failures depend on the HTTP method, not on whether the command changes anything.
A `GET` that fails on the network — every `list` and `get`, `whoami`, both `search-terms` commands —
is retried once by the CLI, and so is `keywords recommend`, a read sent as `POST`. Everything else sent as a `POST` or
`PUT` is not: every write, and also `metrics`, `metrics overview` and `competitors summary`,
which are reads sent as `POST`. A `NetworkError` on one of those three changed nothing, so run it
again. A `NetworkError` on a write means the outcome is unknown — read the entity back, and resend
only with the same `--idempotency-key` (see [Writes and idempotency](#writes-and-idempotency)).
A `2xx` whose body is not JSON fails as `malformed_response`: the response was cut short and
nothing was read. Retry a read; read a write's target back before you resend it.

## Writes and idempotency

- Every mutating command prints the exact request body it will send and waits for
  confirmation. `--yes` skips the prompt. Under `--json` or in a pipe, the command refuses
  rather than hanging.
- Every write sends an `Idempotency-Key`. It is auto-generated per invocation; one network
  error is retried automatically with the same key, so a request that died on the wire is
  never applied twice.
  **Except `asa segments create|update`**, which write to Adapty, not Apple, and take no
  `--idempotency-key`: the duplicate guard there is `asa segments list --campaign|--ad-group`
  before the create. See [Segments](#segments).
- `--idempotency-key <key>` pins the key yourself. A repeat with the same key and body
  within 24 hours replays the stored result and prints "Already applied earlier — showing
  the stored result." instead of creating a second entity.
- Same key, different body: `422 cli_idempotency_key_reuse`. Concurrent duplicate:
  `409 cli_idempotency_in_progress`.
- Keyword and negative-keyword calls are batches: one bad id fails the whole batch before
  Apple is called; Apple may still reject individual items within an otherwise valid batch,
  each with its own reason.
- Money flags take a bare amount (`--daily-budget 50`). Pass `--currency` with the campaign
  group's currency from `asa orgs list`: some CLI releases default it to `USD`, others look the
  group's currency up, and the server rejects an amount in any other currency.
- There is no delete command in the `asa` topic.
