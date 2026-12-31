# Adapty Autopilot — Readiness

Entry point for every autopilot request. Read-only: it ends with a classification and a handover,
never a write. Each write it names (a target, a campaign type, new campaigns) is handed over with
its own yes. The autopilot is in beta: say once that the user can try it, that both parts start in
Preview (dry run) for every app and the user switches each app to Live themselves, and promise no results.

Commands are written without `$ADAPTY`. Over MCP, `asa <topic> <command>` is the tool
`asa_<topic>_<command>` (`asa keyword-autopilot list` is `asa_keyword_autopilot_list`). Two have no
tool: `asa keywords duplicates` (compare against `asa_keywords_list` filtered by the app) and
`asa budget-autopilot fronts` (`asa_budget_autopilot_status` with `with_campaigns`). Commands and
flags: `references/asa-management.md`, `## Keyword autopilot` and `## Budget autopilot`.

Other autopilot references, opened only when the request reaches them:

- Enroll keywords, turn on the budget part, move either to Live → `references/autopilot-launch.md`.
- New campaigns by role → `references/autopilot-new-campaigns.md`.
- What the autopilot did → `references/autopilot-review.md`.
- Change or stop something already on autopilot → `references/autopilot-tuning.md`.

## Order of work

1. **Mode and company first.** `asa whoami` (access, Apple connection), `asa keyword-autopilot status`
   and `asa budget-autopilot status`: say in plain words whether each part is on, and Preview or
   Live per app: the mode is per app and a company can mix both, so read `apps` (`adam_id`, `mode`),
   not the company `dry_run` / `mode`, which read Live when any app is Live. An app reads `dry_run`
   while the part is off or `live_available` is false, whatever is stored. Currency: `asa orgs list`.
2. **Read rule automations before any enrollment** (`asa automations list`, then `get`): see
   `## Keyword checks: what you can verify`, item 7.
3. Classify (`## Classify`), then hand over.

## Apple Ads background

- **Hierarchy.** An organization holds campaigns; a campaign sets app, countries, placement, daily
  budget and bid strategy; it holds ad groups; an ad group holds keywords with their own max CPT bid
  (else the ad group default). The daily budget belongs to the campaign.
- **Placement.** Keywords exist only in Search results. A campaign not shown there has no keywords
  to manage.
- **Bid strategy.** Manage Bids: every keyword has its own bid, and the keyword part moves it.
  Maximize Conversions: Apple sets the bids, so the campaign is not managed, keywords or budget; it
  is a limit of the strategy, point to campaigns on Manage Bids.
- **Roles, one campaign each.**

| Role | Holds | Keyword bids moved | Budget moved |
|---|---|---|---|
| Brand | the app's own names, exact | yes | no: limited by demand |
| Generic | category and features, exact | yes | yes |
| Competitor | similar apps' names, exact | yes | yes |
| Discovery | finds new search terms | yes | no: a fixed research share |
| Custom | fits no role | yes | no, unless its type is changed |

- **Clean and mixed.** A clean campaign has one role, one country, exact keywords, Search Match off.
  Mixed: Search Match next to exact keywords, broad keywords in an exact campaign, different roles
  or several countries under one budget, a CPA cap. The autopilot decides on spend and paying users
  of a keyword or campaign, so a mixed campaign blends intents. Mixing is a warning, except where a
  backend check refuses.
- **Match types.** Exact shows the ad for the keyword itself; broad also for related searches; a new
  keyword defaults to broad. Search Match matches searches that are not keywords. Broad and Search
  Match belong in Discovery with a moderate bid.
- **Campaign type** (Brand, Generic, Competitor, Discovery, Custom, Max Conversions) is Adapty's own
  label, empty for most campaigns, never sent to Apple. Written with `asa campaigns update
  --campaign-type`, or `campaign_type` at creation. It is not `--ad-channel-type`.

## Required inputs

- The app, the campaigns or ad groups, the keywords by name from the user, and the country of each.
- The user's own target cost per paying user, in the account currency, if they have one.

With no target the check still runs and ends in `needs_user_input` until the user gives or confirms
one (`## Choosing the target`). Never set a target the user did not give or confirm.

## Where candidates come from

The keyword part manages bids of keywords that already exist in Apple Ads. It finds no terms and
adds none; an enrollment takes the id of an existing keyword. With no campaigns in the account,
`references/autopilot-new-campaigns.md` applies.

- **Existing keywords:** the choice is the user's. Show evidence on a metric and window they agreed
  to: net ROAS by keyword (`references/asa-metrics.md`, `## Cohort windows`) or observed cost per
  paying user. Never rank by a score of your own. If they do not know which, offer them as one
  checked group (`## When the user does not know which keywords`).
- **New terms:** `asa keywords recommend` (pools per app, built from US data; see
  `## When the country is not the US`), terms competitors appear on (`asa competitors summary`),
  real search terms the account matched (`references/asa-metrics.md`, `asa search-terms list`; workflow 4).
  Read each pool's `status` first; a cold `brand` or `generic` call can take tens of seconds.
  `score`, `popularity` and `median_organic_rank` come from third-party organic data, can be empty,
  and are hints, not a ranking. `relevance_tier` exists only on generic rows (`top_organic`: median
  organic rank 10 or better). No field says a term will bring paying users. The competitor pool
  holds brand terms of competitors the user selected in the Adapty dashboard, empty until they
  select some; say these are competitors' brand names before proposing any. Terms carry no bid and
  no match type.
- **A term is not a candidate until it is a keyword.** The user picks terms; adding them is a write
  with its own yes (ad group, match type, bid): `asa keywords add`, 15 per call. Enroll by the id in
  `asa keywords list`; a keyword created in Apple Ads appears there only after it syncs (an unsynced
  id answers 404).
- Enrollment reads neither match type nor past results, and the test counts from enrollment. A
  `BROAD` keyword is ramped toward the cap like an `EXACT` one and matches wider traffic: show the
  match type beside each candidate.

## When the user does not know which keywords

Offer the existing active keywords, checked, as one group. Add no new keywords.

1. Take the active keywords of the campaigns the user names, or of the app and country of the chosen
   row in `## Choosing the target` (`asa keywords list`, scoped).
2. Get the target first, then `asa keyword-autopilot eligibility` with it: up to 200 keywords of at
   most 5 apps per call, one `--targeting-keyword` per keyword. Reads only.
3. Propose the eligible ones as one group: the count, then each keyword with match type,
   `default_cap`, `economics_source` and `suggested_start_bid` (55 % of the cap, a hint: enrolling
   writes no bid). Keywords on `app_average` are listed apart: their cap is the user's decision
   (`references/autopilot-launch.md`, `### Bid and cap`).
4. List the not-eligible ones, each with its `reason` in the words of `## Campaign checks`.
5. **Name the company limit before the user confirms:** 50000 connected keywords by default, which
   Adapty can raise. `company_limit_reached` carries `company_limit` and `company_connected`: say how
   many places are free. When not everything fits, the places go to the keywords with the highest
   spend over 28 days; say so and offer a smaller group.
6. The user confirms or edits the group. With many keywords, give the count and let them choose all
   or a part; name no batch size of your own.

`eligible: true` is not a guarantee: enrollment also checks write access. Never add keywords the
user did not choose.

## Campaign checks

Check the campaign of every keyword and campaign before anything is connected, without waiting for
a refusal. `eligibility` and `candidates` return the reasons; `asa campaigns get` shows the
campaign. Give each refusal as the reason, what the user can do, and what fits instead.

| Reason | Shows in | Tell the user | Fits instead |
|---|---|---|---|
| `maximize_conversions` | keyword `eligibility`; budget `skipped_unsupported_setup` | Apple sets the bids here, so there is no bid to manage | Keywords of campaigns on Manage Bids; name them |
| `not_search_results` | same | Not shown in Search results, so no keywords | Campaigns shown in Search results |
| `multi_country` | keyword `eligibility` (naming a country does not help); budget `skipped_multi_country` | A keyword has one bid for all countries; the target is per country | Split countries into campaigns, or a one-country campaign |
| no type | budget `skipped_unsupported_type`, empty `campaign_type` | The budget part does not know this campaign's role and leaves its budget alone | Set the type (`## Campaign type`) |
| Brand, Discovery, Custom | budget `skipped_unsupported_type` | Their budgets follow other rules | Their keywords can still be managed |
| fewer than two eligible campaigns in the app and country | `eligible_campaign_count` in `candidates` | Budget moves between campaigns; one has nowhere to give or take | Keywords now; budgets when a second campaign fits |

Never say a campaign "will be accepted"; say what you checked. The budget part needs at least two
eligible campaigns per app and country (`eligible_campaign_count`); with fewer, do not offer it and
say why. Connecting it connects the whole company: name the campaigns that will be managed and the
skipped ones, each with its reason, before the user decides.

Search Match and a CPA cap are warnings, not refusals; tell the user before connecting:

- Search Match sends part of the spend to search terms that are not keywords, so the numbers behind
  a keyword's bid are partial.
- A CPA cap cuts impressions whatever the bid, so a bid change may show no effect; advise taking it
  off. No money is lost to the cap (Apple charges per tap); traffic is, and the autopilot may read
  missing impressions as missing demand.

If the user keeps both, take the keywords and keep the warning in the output.

## Mixed roles

`candidates` marks such a campaign `mixed_roles`, with reasons `search_match` (an ad group with
Search Match on) and `broad_keywords` (active broad keywords). The mark changes no eligibility.

- At launch, name every marked campaign and its reasons; the user decides: keep it, or move the
  broad keywords and Search Match into a separate Discovery campaign.
- When the user wants broad keywords or Search Match in a campaign whose budget is on the autopilot,
  warn that it becomes mixed, propose a separate Discovery campaign, and add them only on the
  user's word.
- Check again at each review (`references/autopilot-review.md`).

## Campaign type

The budget part manages only Generic and Competitor. Do not skip empty types silently:

1. Name every campaign without a type, one by one, with the reason ("12 campaigns not taken: type
   not set" is the minimum, with their names).
2. Settle what can be settled exactly: Maximize Conversions by the bid strategy; Discovery when it
   has an ad group with Search Match and no keywords; Brand when the keywords match the app's own
   names.
3. For the rest, guess Generic or Competitor from the keywords (competitor names against feature
   and category words) and **ask**; outside the US do not guess from pools alone.
4. **Record it only after the user confirms:** `asa campaigns update <id> --campaign-type <type>`,
   handed over with its own yes. It is not sent to Apple and counts from the next Monday review.
5. A soft mismatch between your guess and the user's answer (Generic vs Competitor): warn once and
   accept their word.
6. Brand, Discovery and Custom get no budget moves; say why. If the campaign is really Generic or
   Competitor, the user changes the type; if they insist after the warning, change it and take the
   campaign.

## When no campaign fits

Nothing passes (all Maximize Conversions, several countries, no type the user will confirm) or the
account has no campaigns: new campaigns by role are a write with its own plan and yes →
`references/autopilot-new-campaigns.md`. Say first that budget decisions on new campaigns take
longer: a new campaign enters the budget calculation no earlier than the first Monday review 10 days
after it starts, and budget moves begin after it has 6 paying users.

## When the country is not the US

The generic and competitor pools are built per app from US data. Asked for another country they
answer with nothing, which is not a finding. Read the US rows (`asa keywords recommend`, country US)
once for the app; do not repeat per country.

Offer these terms like any suggestion and do not open with where they were collected; the user picks
what fits their market. The hint fields (`popularity`, `median_organic_rank`, `relevance_tier`,
`score`) are US values: do not quote them as values of this country, though they may order your own
shortlist. If asked where terms or numbers come from, say plainly they were collected for the US
storefront. Together with them: the user's own terms and competitor names, search terms of their
campaigns in this country, the app's own brand terms. Nothing is added before their yes. The
autopilot itself works in any country that passes the data thresholds.

## Keyword checks: what you can verify

Each answer goes into the classification with its evidence.

1. **Access:** `asa whoami`. Without Ads Manager access the other commands answer 402.
2. **Keyword state:** read the scoped keywords (the live-only filter keeps active keywords in an
   enabled ad group and campaign; read without it to classify an inactive one). A keyword not active
   in an enabled campaign is `needs_user_input`: the user activates it first, or accepts that it
   waits as `awaiting_activation`. The autopilot never activates anything.
3. **Ad group state:** enrollment does not check it. While a keyword in a paused ad group has no
   impressions, Live keeps raising its bid toward the cap. Read `asa ad-groups get` and
   `asa campaigns get`; a paused ad group is the user's decision first.
4. **Countries:** one country per campaign. A campaign without a country needs one named, and a
   named country is not checked against the campaign: verify it yourself.
5. **Bid and currency:** the bid is on the keyword row; the account currency is in `asa orgs list`.
   Target and cap are plain numbers in that currency; nothing is converted. A number in another
   currency: ask the user to restate it; never pick a rate.
6. **Already enrolled:** `asa keyword-autopilot list`. An enrolled keyword, even paused, cannot be
   enrolled again.
7. **Rule automations:** `asa automations list`, then `get`, for active rules whose scope covers the
   same ad groups or their parents and that change bids or statuses. Each is a conflict. **Name the
   rule and let the user choose: stop it, narrow it to other campaigns, or leave those keywords
   out; enroll nothing there until they pick.** Never say the autopilot protects keywords from
   rules.
8. **Recent manual changes:** `asa change-history list` for the organization shows who edits these
   bids (`modified_by` is an Apple user id). A bid changed by hand after enrolling is adopted at the
   next daily run with an alert, so the user should not edit enrolled bids.
9. **Custom product page A/B test on the ad group:** no direct read. The autopilot skips such an ad
   group silently, so a keyword that never moves may be frozen by it. Ask the user.
10. **Adapty events reach the app:** not readable. Non-zero `adapty_installs`, `trials_started` and
    `paid` in `asa metrics` hint that they do.

## Keyword checks: what only an enrollment reveals

Tell the user what each refusal will mean; do not guess them.

- 404: unknown, deleted, not theirs, or too new to have synced.
- 409: already enrolled.
- 422: country missing (a campaign without a country); app not linked to Adapty data (ask whether
  the app is connected in Adapty; nothing bypasses it); not enough funnel data (`## Data thresholds`);
  company limit reached; keyword part switched off (`asa keyword-autopilot status`; switching on is
  its own write).

## Data thresholds

Say them in these words, not as field names:

- Keywords and budgets: the app is linked to Adapty and the country has at least 50 installs of the
  app over the last 180 days, counted by Adapty from all sources, with a funnel that is not empty
  (installs, trials, payments). Fewer: the keyword is refused, and the budget of that country is not
  managed.
- Budgets only: at least 30 paying users in the country over the same 180 days.
- Budgets: the campaign has a daily budget and spend in one country over the last 28 days.
- A `candidates` row without an estimate says why in `target_cpp_reason` (`economics_unavailable`,
  `no_funnel`, `thin_cohort`, `c_revised`): put it in plain words and name the countries where data
  exists.

## Budget checks

1. `asa budget-autopilot status`: `enrolled: false` means the company is not connected. Connecting
   (`asa budget-autopilot enroll`) is a write handed to `references/autopilot-launch.md`: always dry
   run; say it connects the whole company.
2. Read `enabled`, `apps` and `live_available`; while the part is off or `live_available` is false
   every app reads `dry_run`, so conclude nothing about a stored Live from it. Live cannot be chosen
   while `live_available` is false.
3. `asa budget-autopilot fronts` and `decisions` say which campaigns are managed and which skipped.
   A `fronts` row with `status: null` carries `skipped_no_economics`, `skipped_c_revised` or
   `skipped_no_data`. These appear only as `decisions` entries, never a row state:
   `skipped_multi_country`, `skipped_locked`, `skipped_ab_test`, `skipped_data_stale`,
   `skipped_invalid_state`, `skipped_budget_changed`. The decision text gives the reason.
4. The target is the client's: `set-target` stores their own for one app and country,
   `reset-target` returns it to the estimate; keywords of that app and country move toward it from
   their next check, budgets from the next weekly review; neither write moves a budget by itself, take `--currency` as `candidates` shows it, and work without the budget part while the company has
   a keyword enrolled in the keyword autopilot (with neither, 404). They are writes of `references/autopilot-launch.md` and `references/autopilot-tuning.md`;
   here you only get the number agreed.

## Choosing the target

The target cost per paying user is in the account currency, as is every number below. Ask for the
user's own number first; it is always accepted.

With none, or if they want options, run `asa budget-autopilot candidates` **once** (up to 45 seconds,
own request budget; do not poll or repeat). Take the row of the app and country:

- current cost: `cpp`, what a paying user costs now, over the 28 mature days ending at
  `data_complete_through`;
- payback: `target_cpp`, what a paying user brings in over 180 days from the user's Adapty revenue
  data; the budget part uses it when the client set no target. `client_target_cpp` is the client's
  own, when set.

When `target_cpp` is `null`, give the reason from `target_cpp_reason` in plain words, show the
current cost as a reference, and ask for a number.

Offer options relative to the current cost, one line each with the number, what is behind it, what
the autopilot does at that level, and the 180-day ROAS (payback ÷ target):

- **as now:** the current cost. Recommend first.
- **cautious:** below the current cost, down to payback.
- **balanced:** between the two (geometric mean).
- **growth:** above the current cost, up to payback.

Show three options plus the client's own. A client who pays more than a paying user returns gets
cautious and balanced, not growth; one who pays less gets balanced and growth, not cautious. Say in
one sentence which is missing and why. An option above payback: mark that payback takes longer than
180 days.

For every option name its two thresholds, with numbers: **bids are cut when the current cost is above
1.15 times the target, and most keywords go to pause above 2 times.**

A ROAS the user names: target = payback ÷ ROAS (150 % is 1.5); name the result in the account
currency and ask for a yes. A ROAS below 100 % means a target above payback: say payback takes
longer than 180 days. Apple's target CPA is a cost per install, not per paying user; do not convert it.

Check any target the user names against the current cost, then warn, never refuse. Gap = current
cost ÷ target:

- up to 1.15: no remark;
- 1.15 to 2: warn that bids will be cut;
- above 2: warn that most keywords will go to pause and the budgets of the campaigns start to shrink.

If the user insists, take their number; the first decisions show in Preview before anything reaches
Apple Ads. When the gap is large, offer steps of at most 15 %, one step every two to four weeks; a
target change of 15 % or more makes that app and country skip one weekly review. An enrolled
keyword follows the client's target for its app and country while one is set, else the one given at
enrollment; changing either later is `references/autopilot-tuning.md`.

Never treat a target as set until the user gave or confirmed it. Show the current cost with its
dates and currency as an observed average, from a window that ended long enough ago for payments to
arrive (a young window overstates it).

**Bid cap.** `asa keyword-autopilot eligibility` with the target returns `default_cap` per keyword;
show it in the proposal. A different cap is the user's own number; for a keyword whose
`economics_source` is `app_average` it is the recommended cap, and the user's number is required
(`references/autopilot-launch.md`, `### Bid and cap`). The cap limits raises while a
keyword ramps and is tested; a keyword that proves itself may be bid above it. A bid above the cap:
enrolling changes nothing. The autopilot cuts only when the price actually paid per tap in the
current period is above the cap, and then sets 95 % of the cap (only if lower than the current bid).
Read `avg_cpt` from `asa metrics --entity keyword` over a window the user agreed to and say in
advance which case applies, with numbers: cost per tap above the cap, so the first move lowers the
bid to 95 % of the cap (offer a higher cap of their own, or leaving the first cut); or the bid is
above the cap but the cost per tap is not, so the bid stays until that changes. Promise nothing
about results.

## Classify

| Category | Meaning |
|---|---|
| `ready` | Every check you can run passed, the user gave or confirmed the target and supplied country and bid owner |
| `blocked` | A named reason stops it: already enrolled, conflicting automation, Maximize Conversions, outside Search results, several countries, no Adapty access |
| `needs_user_input` | A target, country, currency, campaign type, an answer on A/B tests or bid ownership, or a decision on an inactive keyword or paused ad group is missing |
| `unknown_until_enrollment` | The remaining gates (data link, funnel data, disabled engine, company limit) show only in the answer |

`ready` means nothing you can read stands in the way, never "will be accepted". Warnings (Search
Match, CPA cap, mixed roles) do not change the category; list them next to the line.

## Output

Four lists, one line per keyword or campaign with its reason, then the warnings, then the open
inputs, then one handover line naming the next reference. Currency next to every number. Terms that
are not keywords yet go in a separate list, each with how it is added; they get no category. Propose
no write without naming its yes.

Example of the shape, not words to copy:

```text
blocked: "photo editor": an active rule changes bids on the same ad group. Stop the rule, narrow it, or leave the keyword out.
blocked: "scan app": campaign on Maximize Conversions, so Apple sets the bids. Campaigns on Manage Bids fit instead: "<campaign A>", "<campaign B>".
needs_user_input: "pdf editor": ad group paused in Apple Ads; you decide first.
needs_user_input: campaign "Main" has no type. It looks like Generic (category words). Is that right?
needs_user_input: "scan pdf": no target yet. Current cost 17.80 EUR per paying user (28 mature days ending <date>); payback 21.40 EUR over 180 days. As now 17.80 EUR (ROAS 120 %), balanced 19.50 EUR, growth 21.40 EUR; cautious does not apply. Or give your own number.
warning: ad group "Broad" has Search Match on; campaign "Main" is marked mixed (search_match).
unknown_until_enrollment: "pdf scanner": app link and funnel data show only in the enrollment answer.
```

Do not: tell the user a keyword "will be accepted"; call a rule harmless; present a recommended term
as one that will pay back; set a type, target or structure without a yes; read an empty pool for a
non-US country as "no suggestions"; name a result of a target (it is a rule for decisions, not a
forecast).
