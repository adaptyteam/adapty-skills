# Adapty Autopilot — Launch

Two parts, launched separately: the keyword part (`## Keyword autopilot launch`) and the budget part
(`## Budget autopilot launch`). Both hand real bids or budgets to the autopilot; nothing is undone
and a running enrollment operation cannot be cancelled. Run `references/autopilot-readiness.md`
first: no keyword that is `blocked` or `needs_user_input` is launched. Commands are written without
`$ADAPTY`; the MCP name is `asa_<topic>_<command>`. Each write has its own yes and a fresh
`--idempotency-key` (MCP: `idempotency_key`). A command the user runs themselves carries no `--yes`;
`--yes` is only on a command you run after the yes.

## Keyword autopilot launch

Enroll the cleared keywords, each with the user's own target: a whole ad group or campaign in one
call, a list of keywords in one call, or a single keyword.

### Required inputs

- The scope: the ad group or campaign UUID, or for single keywords and for a list each keyword's id
  from `asa keywords list` (the targeting keyword id, not an autopilot id), with text, campaign,
  country, current bid and status.
- The target cost per paying user for each keyword, in the account currency, named (`asa orgs list`):
  the user's own number, or the one offered by `asa budget-autopilot candidates` and confirmed
  (`references/autopilot-readiness.md`, `## Choosing the target`). Never a number of yours.
- A bid cap, the user's number, same currency: optional for a keyword on its own country data,
  required for one that does not (`### Bid and cap`). A single `enroll` and each keyword of a
  list take one; the ad group and campaign call always uses the computed one, as does a listed
  keyword without a cap that stands on its own country data. A listed keyword may also carry a
  target of its own; one without it takes the target of the call.
- The user's answer on who owns bids and statuses from now on, and on rule automations touching the
  same ad groups.
- For a keyword not active in an enabled campaign: the user's acceptance that it waits as
  `awaiting_activation`, or its activation first.

Never enroll without a target the user gave or confirmed. Never pass an `--aggressiveness`, a cap or
a conversion share the user did not give. Never enroll a keyword that a rule automation changes or
the user edits by hand until that is settled.

### The mode gate

Read `asa keyword-autopilot status` before the first enrollment: the mode of the keyword's app is in
`apps` (an app with no stored mode, or a new one, is Preview). Say it in plain words and get an
explicit yes. **Preview (`dry_run`) is the default; never switch to Live without the user's yes.**

- In Preview an enrollment changes nothing in Apple Ads: decisions are logged, marked "(dry run: not
  sent to Apple)". A pause decided there is not applied and can repeat. Stage, `tier` and the test
  window still advance, and the window counts from enrollment, so a long Preview uses test time
  without a bid placed.
- Enrolling does not change the bid on the spot; the autopilot counts from enrollment.

Moving to Live is per app and its own write: pick the app(s) with the user, then
`asa keyword-autopilot update --mode live --adam-id <id>` for each; `--all-apps` only when the user
asked for every app. Over MCP the update tool takes no app: one app goes Live only through the CLI or
the Adapty dashboard, and `mode` is sent there only when the user asked for every app. It has its own confirmation, only
after the user has read Preview decisions for that app's keywords. Read `apps` back: the app reads
`live`. State what Live
does: bids change from the next run (every keyword in `ramp` is raised step by step toward the cap,
also in a paused ad group), keywords can be paused, nothing is resumed, nothing decided in Preview
is replayed. The way back, `--mode dry_run` for the app, stops further writes and restores nothing. With
`live_available` false, Live cannot be chosen; do not retry.

### Company limit

50000 connected keywords by default, for the whole company (all apps and ad groups), raised on the
Adapty side only. Unenrolled keywords do not count, but enrolling one again takes a place.

- Before connecting, state the limit and the free places (the connected count from
  `asa keyword-autopilot list`).
- If everything fits, say so. If not, say before the yes: the keywords with the highest spend over
  28 days take the places (no spend data counts as zero) and the rest are skipped. Offer: connect
  what fits, a smaller scope, or free places first with `unenroll` (`references/autopilot-tuning.md`).
- There is no cancel; once called, the places are taken in that order.

### Bid and cap

- Read the cap first: `asa keyword-autopilot eligibility` with the target returns `default_cap` per
  keyword; show it. A different cap is only the user's number.
- Read where each keyword's numbers come from: `economics_source` in the same answer. `country` is
  the country's own data and takes the computed cap. On `app_average` the country has too little
  data of its own: the numbers are the app's all-country average reduced by a safety factor, and
  the stored cap does not correct itself later, so the cap is the user's decision. Show the keyword
  and say why, show `default_cap` as the recommended cap, get the user's number, and enroll with it
  (`--cap`; in a list, the item's `cap`). Never choose it for them.
- The user's own conversions: when the user knows the install-to-trial and trial-to-paid shares for
  that country from another source, or `eligibility` answers `economics_unavailable`, the pair
  plus a cap enrolls the keyword: single `enroll` with `--cr2-prior`, `--cr3-country` and `--cap`
  (MCP `cr2_prior`, `cr3_country`, `cap`), or one list with the pair for every keyword of it and a
  cap per keyword. Ask for both shares (decimals above 0 up to 1) and the cap; never estimate them.
- A new keyword's `suggested_start_bid` is 55 % of `default_cap`: a hint; enrolling writes no bid.
  If the user wants it, it is a separate bid change with its own yes (`asa keywords update`).
- A bid above the cap: read `avg_cpt` (`asa metrics --entity keyword`) and say which case applies,
  with numbers, as in `references/autopilot-readiness.md`, `## Choosing the target` (**Bid cap**).
  Enrolling itself changes nothing. Offer: connect as is, raise the target or set a cap of their own
  (single `enroll`, or a list), or leave the keyword out.

### Proposal

For an ad group, campaign or list, one block: name (for a list, which keywords carry a cap or a
target of their own), country, how many keywords, the target and currency, the company limit with
free places, and which keywords will not fit. Then one row per keyword you can
name (all in a single-keyword launch, the ones with a bid above the cap in a large set):

- text and id, campaign, country; current bid and status, with currency;
- the target (own or confirmed) and the cap (the user's, else `default_cap`);
- what happens next: starts at `ramp`, no Apple call at enrollment, first decisions at a later run
  (logged only in Preview, sent to Apple Ads in Live); a keyword not active in an enabled campaign
  waits as `awaiting_activation`;
- the risk: in Live, raises toward the cap, higher spend, later cuts, a pause; in Preview none
  reaches Apple Ads, but test time is used;
- the way back: `unenroll` makes no Apple call; the bid and status stay where the autopilot left
  them, a keyword it paused stays paused, the original bid is not restored. Name the previous bid so
  the user can set it by hand. Enrolling again restarts the test.

State how many keywords the confirmation covers: for an ad group, campaign or list, the whole
scope. Name no batch size; start with one ad group, read the result, then take the next. Keywords
chosen from `eligibility`: give the count, let the user choose all or a part.

### Execute and verify

1. An explicit yes for exactly this scope, targets and caps.
2. **Prefer bulk enroll by ad group** (`asa keyword-autopilot bulk-enroll --ad-group <uuid>
   --target-cpp <n>`, or `--campaign`), never keyword by keyword; one keyword goes through
   `enroll`. MCP: `asa_keyword_autopilot_bulk_enroll` with `ad_group_id`, `campaign_id` or
   `keywords` (exactly one) and `wait_seconds`. When the user wants their own cap or target for
   particular keywords, use a list instead: `--keywords-file <file>` (`-` reads stdin) with
   `--target-cpp <n>`, a JSON array of 1 to 200 items `{"targeting_keyword_internal_id": "<uuid>",
   "cap": "<amount>", "target_cpp": "<amount>"}` (`cap` and `target_cpp` optional, no keyword twice);
   MCP `keywords` with the same fields. Take the cap and target of each item by the rules above and
   in `references/autopilot-readiness.md`, `## Choosing the target`. `country` and `aggressiveness`
   apply to the whole list. Keywords of countries without own data go only this way, with a cap
   each; an ad group or campaign skips them as `cap_required`. Without such a need the ad group
   stays the way. The writes share one request budget; if it runs out, wait, do not loop.
3. The call starts a background operation and normally waits. If it stops waiting the operation keeps
   running: read it with `asa keyword-autopilot bulk-status`. An operation unfinished 90 minutes after
   creation reads as `failed`, so read `failed` again before calling it a failure. The same key and
   body replays the first answer; a new key starts a second operation, so never retry with a new key
   before reading the first.
4. Read `bulk-status` and tell the user by reason: how many connected, how many skipped and why, the
   company limit and places now taken, how many were left out for the limit. Compare a few with the
   proposal through `asa keyword-autopilot get` and `list`: `status` is `ramp`, `target_cpp` and
   `currency` match, `cap` as expected, `enabled` true (or `awaiting_activation`), Apple bid
   unchanged. For a single `enroll`, read it back before the next.
5. A refusal is an answer; never work around it.

Reasons a keyword is refused or skipped (the strings of `eligibility` and of `bulk-status`; a single
`enroll` refuses with the same meaning; without a cap it answers 422
`enrollment_cap_required_error`). Give the reason, what the user can do, what fits instead:

| Reason | The user hears | They can |
|---|---|---|
| `maximize_conversions` | Apple sets the bids here | Use campaigns with manual keyword bids; name them |
| `not_search_results` | Not shown in Search results | Use campaigns shown there; name them |
| `multi_country` | One bid for all countries; the autopilot works per country; naming a country does not help | Split countries into campaigns, or take a one-country campaign |
| `company_limit_reached` | The places are full (printed limit and connected count) | Free places, or ask Adapty to raise the limit |
| `country_required` | The campaign has no country | Name it; it applies to every keyword of the call |
| `app_not_linked` | The app is not linked to Adapty data | Check the app is connected in Adapty |
| `economics_unavailable` | Neither the country (50 installs over 180 days, all sources, and a funnel with no empty step) nor the app's all-country average has enough data | Take countries where data exists, or enroll with the user's own pair of conversion shares and a cap (`### Bid and cap`) |
| `cap_required` (`bulk-enroll` only) | The keyword stands on the app's average or on the stated shares and has no cap of its own | A list with a cap per keyword, the user's numbers (`### Bid and cap`) |
| `autopilot_disabled` | The keyword part is off for the company | Switching on is its own write and yes |
| `already_enrolled` | Already connected | Nothing; changes go through `references/autopilot-tuning.md` |
| `paused_in_apple` (`bulk-enroll` only) | Paused in Apple Ads, left out | Activate it in Apple Ads, then connect |
| `not_found` | Unknown, deleted, not theirs, or too new to have synced; a wrong id in a list is counted here, not refused | Check the id; retry later with a fresh key |

Other answers: 409 already enrolled; 403 no write access to the organization; 429 request budget out
(wait for `Retry-After`, never loop). A different target or cap is not a retry: it goes through
`references/autopilot-tuning.md`.

### After the launch

- The decision feed shows only actions and alerts: a healthy keyword has an empty feed, as does a
  company with the part switched off or an ad group under a custom product page A/B test. Read
  `list` and `get`, not the feed alone. A keyword stuck in `ramp` whose `last_tick_at` does not move:
  the user checks with Adapty.
- `apple_bid` and `apple_status` are as last synced, not a live Apple read.
- `status` alone does not prove what happened in Apple Ads: in Preview stage and `tier` also move,
  while a pause is only logged. With `--json`, an `operation_id` on a decision means a change was sent
  to Apple; its absence, or a text ending "not sent to Apple", means it was not. A change Apple
  refused shows as an alert and the keyword goes to `human_review`.
- First day: `ramp`, `enabled: true`, no `paused_code`. First week: the first bid changes follow the
  first runs; no verdict comes in the first days and a keyword can be paused on thin data.
- Tell the user early: an alert that a change failed, a keyword in `human_review`, a first bid change
  that never shows as applied, a `paused` keyword in the first days, an unexpected `external_pause`.

### Output

The proposal (with limit and free places), the mode and the yes, the operation result by reason, one
line per single enrollment with its read-back, and the keywords not enrolled with the reason.
Currency next to every number.

Do not: enroll without a target or in an unstated currency; connect without stating limit and free
places; enroll an ad group keyword by keyword; retry a bulk call with a new key before reading the
first; report "done" without the result by reason; read an empty feed or `status` as proof of what
Apple Ads did; enroll a keyword a rule or a person also edits; unenroll and re-enroll in a loop to
"reset" a keyword; pass a targeting keyword id where an autopilot id is expected, or the reverse.

## Budget autopilot launch

Two stages, each its own write and yes: Preview first, Live only after the user has read what Preview
planned. Live moves real daily budgets and can pause real campaigns.

### Required inputs

- The company state from `asa budget-autopilot status`: `enrolled`, `enabled`, `apps` (`adam_id`,
  `mode`), `live_available`, the last weekly run, `next_run_at`, `next_guard_check_at`.
- The user's wish: Preview only, or Live as well, and for which apps. Live is never assumed; every
  app starts in Preview and the user switches each themselves.
- The campaigns with type and verdict from `asa budget-autopilot candidates`, read once (slow; works
  before the company is connected; no polling).
- The client's target for each app and country, in the account currency. Never a budget or target of
  your own in a write.

### Before connecting

Connecting connects the whole company, not chosen campaigns; say so first. Show per campaign its type,
verdict (`eligible`, `skip_kind`) and currency.

- **At least two eligible campaigns per app and country** (`eligible_campaign_count`). With fewer, do
  not connect; name what is missing and why. The keyword part can still run. With no suitable
  campaigns, creating them by role comes first (`references/autopilot-new-campaigns.md`); say that
  budget decisions on new campaigns take longer.
- Brand, Discovery and Custom get no budget moves; their keywords can still be managed. If the user
  asks for such a budget to be managed, say why not; if it is really Generic or Competitor, they
  change the type; if they insist after the warning, set the type and take the campaign.
- A campaign without a type: name it, propose the type and the reason, ask, record only after the
  yes (`asa campaigns update --campaign-type`). A soft mismatch is a warning; the user's word stands.
  One that clearly cannot be Generic or Competitor (Maximize Conversions, ads outside Search results)
  is refused whatever the answer.
- Maximize Conversions or outside Search results: `skipped_unsupported_setup`; its budget stays, and
  it cannot be excluded by hand. Name each and what to change in Apple Ads if they want it managed.
- `mixed_roles` is a warning: one target may not fit keywords of different roles. Say it at launch and
  check each weekly review; the fix is a separate Discovery campaign, offered, never forced.
- Other skips (`skip_kind`): no daily budget, several countries, no data. Report each with its reason.

### Set the client's target

The target is the cost the client accepts per paying user, per app and country. Without one the
budget part uses the estimate (`target_cpp`: what a paying user brings in over 180 days); offer it
only as an option, with `cpp` next to it.

1. Ask for the target and name the currency (the row's; `null` means USD).
2. Options, own number, ROAS conversion, the 1.15× and 2× gap warnings and steps of at most 15 %:
   exactly `references/autopilot-readiness.md`, `## Choosing the target`; do not restate them
   differently.
3. After a yes, `asa budget-autopilot set-target --adam-id <id> --country <cc> --target-cpp <n>
   --currency <as candidates shows>`; any other currency is refused. It also moves the target of every enrolled
   keyword of that app and country (at most 15 % per check, no restart, Preview too) and counts for
   budgets from the next weekly review. Way back: `reset-target`.

### Not connected

`enrolled: false`: `update` is refused. `set-target` and `reset-target` work without the budget part
while the company has a keyword enrolled in the keyword autopilot, and connect nothing; with neither
they answer 404. Connect with `asa budget-autopilot enroll` after the checks above and a yes: one
write, always Preview, on. Already connected: it changes
nothing and says so. Read `status` back; campaigns are picked at the next weekly run. Going Live
stays separate.

### Stage 1: Preview

1. Read `status`. Stage 1 is done when `enabled` is true and every app in `apps` reads `dry_run`; a
   company just connected is already there.
2. Read `enabled` and `apps`. Enabling keeps every app's mode, so an app stored as Live goes Live the
   moment the company is enabled, and a company that is off shows every app as `dry_run`, so a stored
   Live is invisible: set `update --mode dry_run --all-apps` while it is off (its own yes; it is always
   sent), read `status` back, and only then enable. Never one call for both. If `enabled` is true and
   an app reads `live`, it is already Live: tell the user and stop. If `enabled` is true and the apps
   read `dry_run` only because `live_available` is false, they will go Live when that becomes
   available: set `--mode dry_run` for them (its own yes).
3. Propose, enable after a yes, read `status` back.

Preview plans the weekly run and records decisions with `execution_status: dry_run`; it writes nothing
to Apple Ads and locks no campaign; the spend guard records and pauses nothing. The weekly run is
Monday (`next_run_at`); managed campaigns and decisions appear only after one, so right after
enabling `fronts` and `decisions` are empty, which is normal.

### Reading Preview

After a weekly run read `fronts` and `decisions` (fix the end of the window when paging).

- `fronts`: a row per managed or excluded campaign, with budgets and `currency`; `cpp`, `payers`,
  `spend`, `target_cpp` are as of the last weekly run. Name the currency next to every amount.
- Skipped campaigns need both `fronts` and `decisions`; kinds as in `references/autopilot-readiness.md`,
  `## Budget checks`. For `skipped_c_revised` and `skipped_invalid_state` the decision text gives the
  reason. Report each; do not work around a skip.
- Campaigns not managed (other type, no type, `skipped_unsupported_setup`, no daily budget) are absent
  from `fronts`; `candidates` shows each with `campaign_type` and `skip_kind`.
- Read `decisions` critically: transfers, reductions, reduction dialogs (`needs_attention`), would-be
  spend guard pauses. A decision you cannot explain is a finding for the user.

### Stage 2: the Live gate

Live is per app: pick the app(s) with the user and run `update --mode live --adam-id <id>` for each;
`--all-apps` (every app the autopilot drives; an app set up later starts in Preview anyway) only
when the user asked for all. Live only when all hold:

1. The user has seen at least one weekly run of Preview decisions and read them with you, or asks
   for Live without one after you said once that none was read.
2. `live_available` is true; if false, Live is refused with nothing sent; do not retry.
3. The user says yes to this change, after the proposal or up front in their own words.
4. Rule automations are settled: `asa automations list` for an active rule that changes budgets or
   statuses of a managed campaign, directly or through its app or organization. It is a conflict the
   user resolves (stop or rescope the rule) before Live; the autopilot does not protect against it.
5. The target is set (or the estimate chosen on purpose) and every amount names the currency.

Budget moves only between campaigns of apps in the same mode, so Live apps trade with each other and a
Live app with one campaign gets no transfer; its campaigns are locked against automation rules, those
of Preview apps are not. Read `apps` back after the write. The first Live run plans again and may differ; nothing planned in Preview is replayed. Ask the user to
add up the monthly budget of the campaigns Preview planned to reduce and to look at the ones flagged by
a spend guard trigger; do not estimate it for them.

What Live does: the weekly run changes campaign daily budgets; the spend guard, every 6 hours, can
pause a campaign that spends with no trials or no payments. It never resumes a campaign, never changes
bids, keywords or lifetime budgets, and creates no campaigns. Switching changes no budget at once: the
first budget change comes with the next weekly run; a spend guard pause can come within 6 hours.
The CLI prints, before its confirmation, up to 20 campaigns with monthly budgets: every campaign under
the autopilot that is not excluded, including ones the last run skipped. Show it, but do not call it
"campaigns whose budgets will change".

### Proposal

Each write (connect, target, type, Preview, Live) is shown alone and gets its own yes:

- the company, current `enabled` and the mode of each app in `apps`, the proposed state and which apps;
- connecting: it connects the whole company, the eligible campaigns with types, the ones not taken
  with reasons;
- a target: app, country, number, currency, current cost beside it, the gap warnings, that the keywords of that app and
  country move toward it from their next check and the budgets count it from the next weekly review;
- Live: the campaigns under the autopilot with budgets and currency, the planned reductions you read,
  the automations check, `live_available`;
- risk: stage 1 writes nothing to Apple Ads; Live changes budgets at the next weekly run and may pause
  a campaign within 6 hours;
- way back: Preview (per app) or off stops further writes and releases the locks; it restores no budget and does
  not resume a campaign the guard paused. A decision shows monthly amounts while Apple takes a daily
  budget; never convert one into the other. To restore by hand, read the campaign's change history
  (`asa change-history list`; the organization comes from the campaign row): use the previous daily
  budget if it shows one, else ask the user. Confirm the amount before any write.

### Execute and verify

1. One confirmation covers one write; enabling Preview and switching to Live are never one.
2. Read `status` back and compare `enabled` and `apps` with the proposal. "Nothing to change" means
   the state was already set; report it, do not repeat.
3. After Live give the dates to watch: `next_run_at`, `next_guard_check_at`.

First week of Live:

- After the first weekly run read `decisions` for `applied`, `failed`, `retry_wait`. A `failed` change
  has a `last_error_code` in the `--json` answer; report it as printed, do not interpret or retry by
  hand.
- A `critical` decision is a spend guard pause: tell the user which campaign and why. Do not resume it
  until the cause (keywords, product page, paywall, trial offer) is fixed.
- A budget or status change of a managed campaign made in Apple Ads, by anyone, excludes it
  (`excluded.reason: external_change`); nothing is reverted. Exception: resuming a campaign the spend
  guard paused does not exclude it, and the same pause can come back. `include` lifts an exclusion and
  the next weekly run decides (`references/autopilot-tuning.md`).
- Do not judge results from one run; numbers lag the changes by weeks. Budget autopilot decisions
  come later on new campaigns: 10 days to the first review, 6 paying users to the first move.

Do not: enable a company with an app stored as Live without the Live gate; use `--all-apps` without the user asking for all apps; change budgets or statuses of
managed campaigns with ordinary commands while Live (exclude first); set a target the user did not
confirm or in another currency than the row's; propose a budget of your own; connect with fewer than
two eligible campaigns per app and country, or present the connection as "these campaigns"; set a type
the user did not confirm.
