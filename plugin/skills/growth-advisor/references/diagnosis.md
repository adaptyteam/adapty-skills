# Diagnosis

The commands that answer each question, and how to read what they return. Every command here is
a read. Run them one at a time, and never while `reads.py` runs: each analytics command, and the
flow, paywall and placement metrics, allow 25 requests per 10 seconds per app (and 360 per minute across everyone
calling them), a data command is sent once and never retried, and over a limit it exits 4 with
`"code": "throttled"` and the wait as `retry_after_seconds` in the `--json` error. Wait that long
and run it once more, never in a loop. `reads.py` paces and retries its own calls.

## Before the first read

```bash
$ADAPTY apps list --page-size 100 --json
$ADAPTY analytics catalog --app <APP_ID> --json
$ADAPTY analytics values --app <APP_ID> --dimension duration --json
$ADAPTY analytics values --app <APP_ID> --dimension country --json
```

- `apps list` is paged: when `meta.pagination.pages` is above 1, read every page before saying
  an app is not in the account. Never run `apps get`: it prints the app's secret key.
- `analytics catalog` lists the six operations (`chart`, `conversion`, `funnel`, `retention`,
  `ltv`, `cohort`) with their options, every chart id and conversion id, and the groupings and
  filters each one accepts. Read it once per session. Take groupings and filter keys from it: they
  differ per chart and per operation (`installs` takes no purchase filters, for example).
- To narrow a read to one group, take the filter key from the catalog and the value from
  `analytics values --dimension <key>`, matched to the group by its title. A group's `key` is not
  a filter value; never pass it to `--filter`.
- Take filter values from `analytics values`; pass the `value`, not the `label`. A value is sent
  exactly as written, spaces included; an empty one (`--filter country=`) selects the "No Data"
  group. A product's value is `<store>:<store product id>` (`app_store:com.app.weekly`), never
  the Adapty product id from `products list`.
- To compare every product, store or country on one conversion, group instead of looping over
  filters: conversions take `--group-by store_product_id` (and the other groupings the catalog
  lists), so one call answers every group.
- If `analytics catalog` says the command does not exist, try `npx --yes adapty@beta analytics
  catalog --help` once. If that fails too, the user's CLI has no analytics yet: ask them for the
  numbers below from the dashboard's Analytics page, and say which ones you need.

Rules for reading any answer:

- Every data command answers in one shape: `data.value` is the number of the whole period,
  `data.segments` starts with the total, then one segment per group. Tell the total from a group
  by `is_total` alone: a group's `key` can be null too. A segment's own `value` is its number for
  the whole window, and its `values` list holds one `{"x", "value"}` per period (`x` is the period's
  start; a conversion adds `value_from`, `value_to` and `value_to_finished`, and a period also
  `value_from_unfinished`). Read every chart this way, `billing_issue` and `grace_period`
  included; there is no `points` field. A segment with a `value` and no `values` answers the
  window only: report that number, never "no data".
- `mrr`, `arr`, `subscriptions_active` and `trials_active` are levels: a period's value is the
  level on its last day, and `data.value` is the level on the window's last day. Never add their
  periods; compare the first period with the last.
- Money is gross unless you pass `--revenue-basis` (`meta.definitions.revenue_basis` says which).
- `null` means the value cannot be computed (an LTV period the cohort has not reached, a cohort
  that cannot be predicted). Never read it as zero, and never fill it in. `segments: []` means no
  data for that window, which is not the same as zeros.
- Dates are whole days in the app's time zone (`meta.query.timezone`). The last few days can
  still change as late store events arrive, so end the window a few days back.
- A segment's `key` is the raw value the backend gives for the group; `title` is what the
  dashboard shows. Use titles when you write to the user. The "No Data" group is a real group, and
  its key can be `null`, `""`, `"None"` or the zero UUID. Grouped by `flow_id`, "No Data" is the
  purchases made outside any flow (an old paywall); say that rather than leaving it unnamed. A
  funnel group's key is its title and can repeat: keep each group as its own row.
- Exit 2 is a bad flag (nothing was sent; the message names it), exit 3 is no token or no access
  to the app, exit 4 is a server refusal: an unknown chart, conversion, grouping or filter. On 4,
  re-read the catalog instead of guessing another name.
- `chart` and `conversion` take a compared period (`--compare-from`, `--compare-to`), answered in
  `data.compare`. The funnel, retention, LTV and cohort cannot compare; run them twice instead.
- For the funnel and retention, read a group's number from the grouped answer. The same query
  filtered to that group can give a different number (a `0` becomes `null`, a `no_offer` group
  loses its paid steps). Charts agree both ways.
- Two reads differ from the dashboard on purpose. The funnel applies a `cancellation_reason`
  filter, which the dashboard's funnel ignores, so with that filter its numbers will not match the
  dashboard. Retention groups by the backend's list of groupings, which is not the dashboard's, so
  take retention groupings from the catalog, never from the dashboard's menu. Say so when the
  user compares a number with what they see there.
- `mrr`, `arr`, active subscriptions and active trials match the dashboard's Charts page; its
  Overview page counts them another way, so its MRR and ARR can differ by about 0.5%. The
  Overview's recovered billing-issue and grace-period money can run a few percent higher over
  long ranges.

The conversion ids, as the dashboard titles them:

| Id | Pair |
|---|---|
| `install-trial`, `install-paid` | Install → Trial, Install → Paid |
| `view-trial`, `view-paid` | Paywall view → Trial, Paywall view → Paid |
| `trial-paid` | Trial → Paid |
| `paid-2period`, `2period-3period`, `3period-4period`, `4period-5period` | Each renewal step |
| `paid-6month`, `paid-1year`, `paid-2year` | Paid → still paying after 6, 12, 24 months |
| `billing-issue-paid`, `grace-period-paid` | Recovered after a billing issue or a grace period |

## The audit reads

For an audit, read the last six full months at `--granularity month`. Set `FROM` and `TO` once.
`reads.py audit` runs every read below and prints them; the commands are here for a read it does
not cover or a different filter.
Run every read below, 11 and 12 included: retention and LTV are what tell a plan that sells from a
plan that pays.

```bash
# 1. First payments vs renewals: Activation is first payments, Renewal 1, 2… the later ones
#    (renewal_status is auto-renew on or off, not new vs renewal)
$ADAPTY analytics chart --app <APP_ID> --chart revenue --date-from $FROM --date-to $TO --group-by period --json
# 2. Revenue by plan length
$ADAPTY analytics chart --app <APP_ID> --chart revenue --date-from $FROM --date-to $TO --group-by duration --json
# 3. Installs by country
$ADAPTY analytics chart --app <APP_ID> --chart installs --date-from $FROM --date-to $TO --group-by country --json
# 4. New paid subscriptions, split by the offer on the first payment (a trial that converts counts as No Offer)
$ADAPTY analytics chart --app <APP_ID> --chart subscriptions_new --date-from $FROM --date-to $TO --group-by offer_category --json
# 5. New trials
$ADAPTY analytics chart --app <APP_ID> --chart trials_new --date-from $FROM --date-to $TO --json
# 6. Endings, by reason, then the same per store when the app sells on both
$ADAPTY analytics chart --app <APP_ID> --chart subscriptions_expired --date-from $FROM --date-to $TO --group-by cancellation_reason --json
$ADAPTY analytics chart --app <APP_ID> --chart subscriptions_expired --date-from $FROM --date-to $TO --group-by cancellation_reason --filter store=<VALUE> --json
#    Money recovered after a billing issue or a grace period: the dollars behind billing-issue-paid and grace-period-paid
$ADAPTY analytics chart --app <APP_ID> --chart billing_issue_converted_revenue --date-from $FROM --date-to $TO --group-by store --json
$ADAPTY analytics chart --app <APP_ID> --chart grace_period_converted_revenue --date-from $FROM --date-to $TO --group-by store --json
# 7. Refunds, then by plan length
$ADAPTY analytics chart --app <APP_ID> --chart refund_money --date-from $FROM --date-to $TO --json
$ADAPTY analytics chart --app <APP_ID> --chart refund_money --date-from $FROM --date-to $TO --group-by duration --json
```

```bash
# 8. Where purchases happen: by placement, then by paywall or flow
$ADAPTY analytics chart --app <APP_ID> --chart subscriptions_new --date-from $FROM --date-to $TO --group-by placement_id --json
$ADAPTY analytics chart --app <APP_ID> --chart revenue --date-from $FROM --date-to $TO --group-by paywall_id --json   # or flow_id
```

The segment `key` is the placement's, paywall's or flow's id; match it to the names from
`placements list`, `paywalls list` and `flows list`. This shows which placement and which screen
earn the money, and how much starts outside onboarding. A flow also breaks down by
`flow_screen_id`, which shows the screen a purchase came from. On its own it is a share of
purchases, not a conversion rate: see 9 for the rate. Where users leave a flow is not in it: that
is the flow's funnel ("Reading a flow").

```bash
# 9. Conversion rates: one call per pair (install-trial, trial-paid, install-paid, view-trial, view-paid)
$ADAPTY analytics conversion --app <APP_ID> --conversion <CONVERSION_ID> --date-from $FROM --date-to $TO --granularity month --json
# 10. The funnel from install on, by store: its "Paywall displayed" step over installs is paywall reach
$ADAPTY analytics funnel --app <APP_ID> --date-from $FROM --date-to $TO --group-by store --json
# 11. Retention of subscribers by plan length (add --use-trial to count from the trial)
$ADAPTY analytics retention --app <APP_ID> --date-from $FROM --date-to $TO --group-by duration --json
# 12. LTV by plan length
$ADAPTY analytics ltv --app <APP_ID> --date-from $FROM --date-to $TO --group-by duration --json
# 13. Conversion per placement: one call per active placement, the value from `analytics values --dimension placement_id`
$ADAPTY analytics conversion --app <APP_ID> --conversion view-paid --date-from $FROM --date-to $TO --filter placement_id=<VALUE> --json
# 14. The subscriber base: MRR by store, active subscriptions by plan length, active trials (levels, never added)
$ADAPTY analytics chart --app <APP_ID> --chart mrr --date-from $FROM --date-to $TO --group-by store --json
$ADAPTY analytics chart --app <APP_ID> --chart subscriptions_active --date-from $FROM --date-to $TO --group-by duration --json
$ADAPTY analytics chart --app <APP_ID> --chart trials_active --date-from $FROM --date-to $TO --json
```

A conversion answer's `data.value` is the rate in percent, `value_to` of `value_from` (for
`view-paid`, `value_to` is not new buyers: "Before you state a conclusion"). For `trial-paid`
and the renewal steps it is `value_to_finished` of `value_from`: `value_from` counts the trials
or periods that have ended, `value_to_finished` those of them that converted, and `value_to`
also counts the conversions of the `value_from_unfinished` ones, not ended yet. Only a period
carries `value_from_unfinished`: for a group or the whole window, the unfinished count is the sum
over its periods. Each period, group and the whole window has its own `value_to_finished`, and a
`reads.py` cell shows `value_to_finished/value_from`. An older answer has no `value_to_finished`: its `value` is
`value_to` of `value_from`, and the cell ends in `^`. A period with unfinished rows still moves,
so grade a rate and date a fall only from periods whose `value_from_unfinished` is 0, as
`reads.py` does. A paywall view rate up to 100.7% is valid: paywall views are an estimate. If the
window has none, `meta.recommended_period` can name one that has. `view-paid` and `view-trial`
are the conversion rate of a paywall: filter them by `paywall_id` (or `placement_id`, `flow_id`)
with a value from `analytics values`, one call per paywall, or group them by it when the catalog lists that
grouping for conversions. Compare paywalls only inside one placement: a paywall shown at
onboarding and one shown on a feature limit see different users. An LTV
point the cohort has not reached is `null`: compare lengths only at a point every one of them
reached. `analytics cohort` gives revenue per install cohort with a prediction; read it when the
question is whether a recent month's users are worth less.

The subscription path per plan is one grouped call per step, never a loop of filters:

```bash
# Each renewal step by product: run it for paid-2period, then 2period-3period, 3period-4period, 4period-5period
$ADAPTY analytics conversion --app <APP_ID> --conversion paid-2period --date-from $FROM --date-to $TO --granularity month --group-by store_product_id --json
```

Each group is one product; `trial-paid` grouped the same way gives the step before. **An annual
plan's renewals are in the data even when the data starts less than a year ago:** a renewal in
the window belongs to someone who bought the year before. Run the step for the annual product over
the last 12 months before saying its renewals are not in yet; only an empty answer says so. Leave out a
product whose step has under about 20 subscriptions behind it. An empty answer can mean the
window's subscribers have not reached that step yet: widen `FROM`, or take
`meta.recommended_period`.

Then the main market and the top countries:

```bash
$ADAPTY analytics chart --app <APP_ID> --chart revenue --date-from $FROM --date-to $TO --group-by country --json
```

The main market is a country with 50% or more of revenue, or with 40% or more and at least five
times the revenue of the next country. Compute every country's share of the total; when none
qualifies, the app has no main market: say so, and work from the spread. The
top countries are the three to five that hold most of it. Installs by country (read 3) do not
make a main market: a country can bring a quarter of the installs and almost none of the money.
`reads.py audit` prints the top-countries block: the top five by revenue plus any top-five install
country under half the app's revenue per install, each with its App Store view → paid, view → trial
and trial → paid graded against its region's row in `market-grid.csv`, and its language; under it,
across stores, the country's new subscriptions by plan length, and for the top three its main plan
length's first renewal. Read chart 2, chart 4
and read 9 filtered to a top country (`--filter country=<value>`) for which plans sell there and
how its conversion moved ("Before you state a conclusion"). The main market decides which country's stakes come first and
which region's median applies (`market.md` has US, Europe, MEA and LATAM rows where the report
gives them; say when it has none). Name the main market in the reply when it is not the US. Add
`--filter store=<value>` to any of these when the app sells on both stores and the question is
about one of them.

What to compute from them, and how much to trust each:

| Number | From | Caveat to state |
|---|---|---|
| Install → paid, trial uptake, trial → paid | read 9 | The dashboard's own rate; name the pair |
| Conversion per paywall | read 9 with `view-paid`, filtered per paywall | Compare inside one placement only |
| Conversion and views per placement | read 13: `value` and `value_from` | Ranks placements (`levers.md`) |
| Where users drop | read 10, the step with the largest fall | |
| Paywall reach | read 10: installs that saw a paywall ÷ installs, by store, and the window's first half against its second | No market median: grade it against the other store and the app's own earlier months |
| Revenue per install | revenue ÷ installs, per country | Revenue includes renewals from older users |
| Share by plan length | each length's revenue ÷ total; same for new subscriptions | |
| Leading length | read 12 at a period every length reached; read 11 for why | |
| Renewal share | renewal revenue ÷ total | |
| Country share | a country's revenue ÷ total | |
| Purchases in two weeks | new subscriptions ÷ 2 per month | Decides test size (`levers.md`) |
| Share by placement | a placement's new subscriptions ÷ total | Purchases, not a rate: the rate is the row above |

Then read the setup the numbers come from:

```bash
$ADAPTY placements list --app <APP_ID> --page-size 100 --json
$ADAPTY placements get <PLACEMENT_ID> --app <APP_ID> --json   # one per placement
$ADAPTY paywalls list --app <APP_ID> --json
$ADAPTY products list --app <APP_ID> --json
$ADAPTY product-offers list --app <APP_ID> --product <PRODUCT_ID> --json   # each product with offers_count above 0
$ADAPTY flows list --app <APP_ID> --json
```

```bash
$ADAPTY segments list --app <APP_ID> --json
```

Segments are the app's own user groups. Group by `segment_id`, or filter to one with a value
from `analytics values --dimension segment_id`, so an existing segment can split any number in
this file. A new segment is created through `audiences`, on the user's yes.

From these: which placements exist and are active, what each one shows (a paywall or a flow, per
audience), which products each paywall sells, and whether there is anything after the onboarding
paywall. Trials are set in the store, not in Adapty: read which products carry one from chart 4
by `store_product_id`, or ask the user. `product-offers list` shows the offers added to a product
in Adapty, by type (`promotional`, `win_back`, `introductory`) and store. A Google Play trial is
listed as `promotional` (or `introductory` when Adapty created it), so read the offer's store side
and title, not only its type. An offer there is available, not proof that anything shows it: a
flow shows it only where its config binds the offer's `id` as an `offerId` (see "Reading a flow"),
and the CLI shows no paywall's offers. An App Store trial applies without being added, so a
product with no `introductory` offer listed may still have one: chart 4 settles it.

## What the app already tried

Read this in every audit; the user will rarely tell you. Use 12 months, not six. `reads.py audit`
prints which paywalls sold on which placement over 13 months and notes a paywall that sold on
several: a promo, a seasonal offer or a test can run through a placement other than the one named
for it, so read that table before saying something did not run or was never tried. It also lists the
app's paywall and flow A/B tests (`reads.py placement`, the ones on that placement): each with its
placement, audience, dates and arms, and what that audience shows now. A finished test also gets
what its audience showed right before it and right after it, what its arms differ in, each arm's
purchases and P2BB, and an OUTCOME line ("Past tests" below).

```bash
# A/B tests in every state, one type per call: --type paywall, then --type flow (add --placement <ID> for one)
$ADAPTY ab-tests list --app <APP_ID> --type paywall --page-size 100 --json
# One test's arms and their weights
$ADAPTY ab-tests get <AB_TEST_ID> --app <APP_ID> --json
# Tests across several placements, one type per call; `get` shows what each variant shows on each placement
$ADAPTY cross-ab-tests list --app <APP_ID> --type paywall --page-size 100 --json
# Finished tests over their whole life, each arm with purchases and P2BB, one type per call
$ADAPTY ab-tests metrics list --app <APP_ID> --type paywall --ids <AB_TEST_ID>,<AB_TEST_ID> --json
# What each audience showed and when, every test among it: a flow placement over its whole life
# (its arms carry P2BB too); a paywall placement needs dates, and keeps every audience's content whatever they are
$ADAPTY placements metrics get <PLACEMENT_ID> --app <APP_ID> --type flow --based-on audience --json
# Paywalls and flows week by week, one call per active placement
$ADAPTY analytics chart --app <APP_ID> --chart subscriptions_new --date-from $FROM12 --date-to $TO --granularity week --group-by paywall_id --filter placement_id=<VALUE> --json
# (or --group-by flow_id for a flow placement)
# Offers over time
$ADAPTY analytics chart --app <APP_ID> --chart subscriptions_new --date-from $FROM12 --date-to $TO --granularity month --group-by offer_id --json
# Products over time
$ADAPTY analytics chart --app <APP_ID> --chart subscriptions_new --date-from $FROM12 --date-to $TO --granularity month --group-by store_product_id --json
```

| What you see | What it means |
|---|---|
| A test in the A/B test list | A test they ran, with its dates and arms. A finished one ends on an OUTCOME ("Past tests" below); "won" is the user's word only. |
| Two paywalls or flows selling on one placement in the same weeks, then one stops | The test the list shows there then: name it. With none listed there or among the tests across placements, a change of audiences: say what sold when, never that a test ran. The one still selling is the one they kept. |
| One paywall stops and another starts the same week | A change they made and kept. |
| A paywall or flow on no placement | The audit's paywalls and flows tables say whether users ever saw it. With viewers it ran and was dropped, and its name often says what it tried; with none it never reached users. |
| A placement, paywall, flow or product whose name names a change ("No Free Trial", "Exit Offer Test", "ex-Winback", "Weekly Trial And Yearly") | That change was tried, whatever its numbers. Say "it looks like you tested X; what came out?", never that it was never tried. |
| Two paywalls or flows both selling on one placement in the last full month | An A/B test or two audiences, if `placements get` shows one. A running test shows there as an audience of its own kind with its title: name it and never describe it in the past tense. With neither there, the two ran side by side earlier in the month: the test the list shows there then, or a change they made, and the one live now is the one they kept. |
| A product with purchases earlier and none lately | A plan or trial they dropped. |
| An offer with purchases in one stretch only | A past promo or intro offer, and when it ran. |
| Audiences and segments on placements now | Targeting they already do. |
| A placement with segment audiences and no All users audience | Either an A/B test the CLI did not return or users outside the segments see nothing there. The CLI cannot tell which: name it as a finding and ask them to check the placement's page. Never call it "probably an A/B test". |

Say it as facts with the dates. Say too that the data cannot show ideas they discussed but never
ran.

Then sort what you found by kind of change, from `paywalls list` (which products each paywall
sells: `products[].product_id`):

| Kind | How it shows |
|---|---|
| Visual or copy | Two paywalls that sell the same products |
| Plan set | Two paywalls that sell different products, or a product added or dropped |
| Trial or offer | A product with a trial added or dropped; an offer that ran |
| Localization | Not visible in the numbers; read the paywall or ask |
| Placement or audience | A placement or audience that appeared or went |

The data cannot show that a kind was never tried: a test can run outside Adapty or under a name
that says nothing. Read every name in `placements list`, `paywalls list`, `flows list` and
`products list`, every page, first. A kind with no sign anywhere is "no sign of it in your data",
never "you have never tried it", and the reply asks whether they did. Name those kinds with how
often each wins (`market.md`, Testing): an app that has only ever changed the look has its
likelier wins in kinds it has not touched.
Knowing what was tried is enough to sort the kinds; what came out decides only what is ruled out
and what the tests say together.

### Past tests

`reads.py` gives each finished test one OUTCOME, the first that holds: under a week (SHORT); an
arm's numbers not read (NOT READ); P2BB not computed, which the read gives as P2BB empty on every
arm (no views on any arm among its causes), 0 on every arm, or the same P2BB on every arm with no
purchase (NOT COMPUTED); an arm under about 200 purchases (FEW);
a tie at the top (EVEN); a leader under 95% P2BB (NOT SETTLED); then the leader, set against what
the audience saw before the test and what it showed right after. The leader is the arm that the
`ab-tests` skill names ("Results and the leader"); the 95% bar is this skill's own line for a lead
settled enough to rule something out. Say each in the user's words:

| OUTCOME | Say | It rules out |
|---|---|---|
| WORKED | "[Arm] came out ahead of [the version you had], and you kept it": it looks like it worked | The type's "After a win" column (`levers.md`, Known hypothesis types) |
| HELD | "[The version you had] stayed ahead of [the new arm]": the change did not beat it | The type's "After a loss" column |
| AHEAD | "[Arm] came out ahead of [the other arm]", "and you kept it" when the line says so | The type's "After a win" column, with the arm ahead as the change |
| EVEN | "No clear difference between [arms]": they are level | The type's "After a loss" column: no clear lift counts as a loss |
| NOT SETTLED | "[Arm] is ahead, but not settled", with the P2BB only when they ask | Nothing; running it again is allowed, said as a re-run |
| UNCLEAR | "[Arm] came out ahead, but you kept [the other]" | Nothing until the user says why |
| SHORT, FEW, NOT COMPUTED | "Too short to tell", "too few purchases to tell", "no result was computed" | Nothing; running it again is allowed, said as a re-run |
| NOT READ | "How it did is on the test's page in the dashboard", with what they kept when the list says | Nothing; a repeat waits for what the user says came out |

What the user says came out replaces the OUTCOME, and only the user's word is "won". Never give
the P2BB in the reply unless they ask. The type comes from what the arms differ in (`reads.py`
prints the products of each arm: "same products" is the Visual or copy kind above, "other
products" a Plan set or Trial kind) and from their names: a test is matched to its type in
`levers.md`, Known hypothesis types, before anything is ruled out.

**A plan-length result is not settled yet.** When `reads.py` prints PLAN LENGTHS DIFFER, the arm
ahead sells a longer plan, so its buyers paid their whole period up front. Say it came out ahead
during the test and the date by which those buyers have had to renew; until then it rules nothing
out, a hypothesis built on it says it is not settled, and a "You:" Next step names the date to come
back. The line is not printed once that date has passed, and a lifetime plan has no such date.

**In an audit reply,** the paragraph on what the app already tried becomes a list under the bold
label **What you already tested** (translated) when a finished test is listed: one line per
test, at most four, results first and the newest first, each with its placement, its dates, what
it compared and what came out; the rest in one line by count. Then at most two sentences on what
the tests say together:

- **A conclusion about a kind of change needs two or more results of that kind that agree.** One
  result is a fact about its own arms on its own placement, never about the kind.
- Two or more HELD or EVEN of one kind: further tests of that kind will likely return little.

Shape (the form, not words to copy):

> **What you already tested**
> - Plan order on Onboarding, Mar 2 – Apr 1: Annual first came out ahead of Monthly first, the
>   version you had, and you kept it.
> - Trial on Settings, May 10 – 14: too short to tell.
> - Three more ran under a week.
>
> Your one result is a plan change; a change of look has no sign in your data.

## Before you state a conclusion

Most wrong answers come from a true number compared with the wrong thing. Check each claim
against these before it goes in a reply:

- **One window and one baseline for the whole reply.** When the user names a period ("the last
  couple of months"), that is the window. "Held", "the same as before" and "fell" each compare the
  same two periods as every other number in the reply, at the same granularity. Never disprove
  the user's premise with a different period: if they say traffic held since summer, check
  summer, not January.
- **A break before the window that never recovered is still live.** `reads.py audit` reads each
  store's conversions over 12 months and prints a `STILL DOWN` line for every rate that fell a
  quarter and stayed down. The bold answer still comes from the user's window ("Why did revenue
  drop?", step 1); after it, one paragraph names each `STILL DOWN` line with its store, month and
  size. Under those lines it splits each store's fall in new subscriptions into fewer installs and
  lower conversion: a break is the main cause only in a store where conversion carries the larger
  share, and the reply gives both shares.
- **A conversion's size comes from month grain.** A conversion counts each user once per bucket,
  so the same months read by week and by month give different rates, and different drops. Find
  the week with week grain, then read the same months at `--granularity month` and give that
  drop. A fall measured from the best month also says where it stands against the months before
  it ("down from the July peak, still above January to May").
- **Older cohorts and recent ones are both read.** When you compare cohorts old enough to be
  complete (90-day revenue, LTV), read the same rate for the last three full months too. If the
  recent months tell a different story, the reply says so next to the conclusion.
- **Groups are compared month by month.** Before saying two channels, placements, plans or
  countries perform the same or differently, read the rate for each at `--granularity month`
  and line the months up. A gap that opened or closed inside the window is the finding: give the
  last three full months next to the window's figure, never the window's average alone.
- **"None", "only N", "you kept X" and "nothing after Y" are counts.** Before the reply says how
  many paywalls sell on a placement, that one stopped, that a placement or flow has no purchases
  or that nothing shows after a paywall, count every group in a read that covers that placement
  through the last full month and give the number, never "more than N", and read the whole answer, never through `head` or a cut-off
  print. An active placement with audiences is something, however few purchases it brings: say
  what it sells and ask where it is shown. When no read covers it, say "until <date> I see…" or
  ask.
- **What is live now comes from the last full month, never the window's average.** Which plans a
  paywall sells, which placement or paywall brings the purchases, what is running for former
  subscribers: read it month by month and state the last full month. A six-month share can
  describe a plan dropped in June or a placement that stopped getting traffic in September. When
  the picture changed inside the window, name the month, say the earlier numbers describe a setup
  that is gone, and never aim a hypothesis at a placement, paywall or plan with almost nothing in
  the last month.
- **Date a change from the data, not from your window.** When you find a break, read the series
  back to a stable stretch: 12 months at month grain, then week grain around each step. Never
  date a change from quarter grain: a September switch read by quarter looks like July. A drop
  often comes in steps; name every step with its date. The start of the window you happened to
  read is not when anything started. `reads.py` prints an `onset:` line under each conversion: the
  peak and the first month 15% or more below it. Date the fall from that line, and when it says the
  peak is the start of the window, read further back before naming a month.
- **A fall back to the level before a spike is the end of the spike.** When a store, channel or
  country ran far above its own usual level for a stretch and then came back to it, compare with
  the level before the spike, give the weeks it rose and fell, and ask what drove it (a campaign,
  a promo, a feature). Never call it something that broke or stopped.
- **Before and after inside one store.** Compare a placement or paywall with the one it replaced
  per store: when one store converts far lower, a combined rate moves with the store mix. Read
  the old one's own trend up to the switch too; if it was already falling, say how much of the
  gap came before the change. The size of the change is against the old one's level over the
  months before it started falling, not its lowest month. When both ran in the same month, compare
  them at `--granularity day` over the days both had full traffic; a month that holds one
  side's leftover traffic after the switch is not the comparison. `reads.py placement` prints
  these numbers for every switch it finds (the old level before its share fell, the month both
  sold, the whole placement's rate): the reply gives them, and says when the whole placement fell.
  `reads.py audit` prints the last three months against the same months a year earlier, per store,
  and a NOTE when a store launched: name a launch next to any before/after that crosses it, and
  read each store against its own past year before calling one of them steady.
- **Split by channel before you blame the product.** A rate that falls because a channel that
  converted well stopped sending traffic is a change of mix, not a broken paywall or release.
  Read the rate by `attribution_channel` and check whether it fell inside a channel whose traffic
  held. Say which part of the fall is mix and which part happened inside a channel.
- **A total that held can be one channel replacing another.** Before calling traffic flat,
  steady or "the same", read installs by `attribution_channel` month by month. `reads.py audit`
  prints a `moved in` line under that read (every channel that moved a tenth of the total in the
  last full month) and a `started or stopped` line: the reply names each channel on those lines
  with its month, next to the total.
- **A weak point is measured in money per view, not in a rate.** A rate that fell after a price
  rise is not weak when first-payment revenue per view held. `reads.py audit` ranks the top
  placements per store, inside the country with the most revenue, by first-payment revenue per
  paywall view against the other store and against their own best months, and prints the gaps as
  `WEAKEST` lines in dollars a month.
- **Dollars go only to a slice that was read.** "That's the $9k" or "this costs $X a month" needs a
  read of that slice's own revenue. Without one, give the slice's own numbers and say how much of
  the drop they leave unexplained.
- **A span quotes its lowest and highest month.** "Stable at 4.7–4.9%" is wrong when one month in
  that span read 4.2%: give the range over every month the sentence covers, or name the months.
- **Who sees a paywall comes from its audience.** `reads.py audit` prints each audience's segment
  filters, and for a country filter which of the app's top revenue countries it takes in. A
  hypothesis that changes a paywall for a group of users names a paywall that group's audience
  shows; when the audience points elsewhere, the hypothesis changes that paywall instead.
- **A placement is called a placement.** Names come from `placements list` and `paywalls list`;
  "the Settings placement", never "the Settings paywall" when Settings is a placement.
- **"It's the traffic" needs the rate inside traffic that held.** Before saying a fall is mix
  (a store, country or channel that converts worse grew), read the same rate over the same months
  inside one store and in its largest countries by revenue, the main market first, and in
  unattributed traffic. Pick those countries by size, never by whether they moved. If the rate
  fell there too, the reply says mix explains part and the rate also fell on steady traffic, with
  that slice's numbers, and never "the paywall is not broken" or "this is traffic, not the
  paywall".
- **A change is a cause only where it acted.** Before naming a change as the cause of a rise or
  fall (a new product, paywall, placement, price, release, offer or store launch), read the same
  rate over the same weeks for what the change did not touch: the old product, the other store,
  another placement or country. If that moved the same way, the change is not the cause: say so,
  with both numbers, and look for what the two share. This is the Cause check in "Follow the
  signal down".
- **"Everywhere" needs every group checked.** Before saying a fall is in all stores, countries or
  channels, read each large one; name the exceptions.
- **"All" sums every group.** A share for "all non-English countries" or "all of Android" adds up
  every group in the answer, not the top ones you read; if you summed the top seven, say "the top
  seven". A list of what sells now ("the three paywalls that sell") is every group with a sale in
  the last month, one sale included.
- **`subscriptions_new` includes subscriptions that started after a trial, and `offer_category`
  does not show them.** A trial that converts lands in No Offer, like a straight purchase; the
  categories mark only a discounted or promotional first payment. Whether a plan has a trial, and
  how many buyers came through one, comes from `trials_new` by `store_product_id` and trial → paid,
  never from No Offer.
- **`view-paid` counts any purchase after a view, not new buyers.** Its second number is everyone
  who saw a paywall that day and paid at any time after: renewals of people already subscribed and
  one-time purchases count too (install → paid counts the first subscription only). Never call it
  purchases or buyers. New buyers are `subscriptions_new` on the same placement and store: before
  saying a placement or paywall sells less or stopped selling, check that count fell too, and give
  it next to the rate.
- **Small numbers are noise.** A rate with fewer than about 20 purchases or trials behind it, per
  group or per month, cannot rank two groups, date a change or name its cause: give the counts
  ("4 of 644 installs, against 1 of 415"), say they are too few to tell, and never call a group
  one that "barely buys". `reads.py` marks such rows with `~`. Traffic that grew while purchases did
  not is evidence against "traffic is what limits you": say what the extra traffic did not change.
- **"Most" and "biggest" need the comparison.** "Most money is lost on renewals" compares what
  is lost at renewal with what is lost at the paywall, in the same window, and you compute both.
  A rate with nothing to compare it to (`market.md` has no renewal median) is stated as what it
  is, never as the biggest loss or as low. "One of the lowest" or "mostly Europe" ranks every
  group in the answer, not the ones you looked at; and "74% are weekly with a trial" counts every
  product of that kind, or names the one product it is.
- **A country's trend is read against its own past, its level against its region.** Prices and
  buying power differ by market, so a country is never ranked against the US or another country;
  its view → paid and trial → paid are graded against its region's median in `market-grid.csv`
  (the same measure), and its revenue per install is shown for sizing, never graded. A country with
  no region row has no grade: say so.
- **A premise about the market is checked, not adopted.** When the user says most users come
  from one country, compute each country's share of revenue and of installs. If no country has
  50% or more of either, the bold answer corrects it with the real split ("There is no single
  market: Brazil and Mexico bring a third of installs each, and revenue is spread over five
  countries", an example of the shape, not words to copy), and the rest of the reply is built on
  that split, never on the user's picture.
- **A country is not a language.** Analytics has no language split, so the numbers show where
  users are, never what language they speak. Say "users in Mexico", not "Spanish speakers";
  a claim about language needs the paywall's locales or the user's word. That includes ruling
  language out: "the market speaks English" is a language claim too.
- **A market median is compared on its own slice.** The State of Paywalls numbers are App Store
  only and per region: filter the app's read to `store=app_store` and to that region's countries
  before putting the two side by side.
- **What the CLI does not show is asked, not stated.** Which plan a paywall preselects or lists
  first, its prices and its trial copy are not in any read; a paywall's or product's name only
  hints at them. When to expect renewals comes from the data: read revenue by product and
  `renewal_status` before saying when a plan's renewals start.
- **A retention or LTV period is the plan's billing period** (point 6 of a weekly plan is six
  weeks), and a cohort younger than a plan's period cannot show its renewals.

## Follow the signal down

The audit reads find a symptom. Before you name a cause, split the biggest one until the split
stops changing the picture. `--group-by` takes one grouping that the catalog lists for that
chart or operation: usually `store`, `country`, `duration`, `store_product_id`, `placement_id`,
`paywall_id`, `flow_id`, `segment_id` and the attribution ones (`attribution_channel`,
`attribution_campaign` and the rest). `installs` has fewer; the catalog says which.

| Split | Command shape | What it tells you |
|---|---|---|
| Store | `--group-by store` | Whether it is one platform. Test results differ by platform more often than not. |
| Channel | `trials_new` and `subscriptions_new` by `attribution_channel`, then `installs --filter attribution_channel=<value>` | Whether one channel's traffic converts far worse. Then that channel's part of the fall is traffic: say so and offer `adapty-attribution` for its campaigns. Whether the rest is traffic too: "It's the traffic" in "Before you state a conclusion". The `No Data` channel is unattributed traffic, not organic. |
| Cause check | The same rate, the same weeks, for what the change did not touch: the old product or paywall, the other store, another placement or country | Required before a reply names a change as the cause. If the untouched group rose or fell the same way, the change is not the cause: give both numbers. |
| Mix check | The rate that fell, `--granularity month`, `--filter store=<the store with the most revenue>` and `--filter country=<value>`, one call per country for the three largest by revenue; then the same rate with `--filter attribution_channel=<the No Data value>` | Required before a reply calls the fall traffic or mix. If the rate fell in those countries too, it fell on steady traffic: say so, with the main market's numbers. |
| When | `--granularity week` over the eight weeks around a change | The week it started, to match against a release, a price change or a campaign. |
| Before and after | `chart` or `conversion` with `--compare-from`/`--compare-to` set to the same length before the change | How much moved, in one call. |
| Where in the funnel | `funnel` by the split that moved, against the total | Which step the split loses users at. |
| Who is leaving | `trials_renewal_cancelled` and `subscriptions_renewal_cancelled` by `duration`, `country` or `attribution_channel` | Who switched off renewal before revenue shows it. |
| Offers | `revenue` and `subscriptions_new` by `offer_id`, then the same filtered to that offer and grouped by `country` and `store` | Whether an intro or win-back offer pays for itself, and where: an offer that loses money overall can still pay in some countries. |
| Refunds | `refund_money` by `store_product_id` or `country`, against revenue for the same split | Purchases that come back. A win with heavy refunds is not a win. Read refunds both as a share of purchases and as a share of revenue; they can disagree. The data shows where refunds come from, never why: name no reason the reads do not show (a surprise charge after a trial, a missing translation), and build no hypothesis on one. |
| Screen | `subscriptions_new --group-by flow_screen_id` | Which screen of a flow the purchases come from. Where users leave it is `flows funnel get` ("Reading a flow"). |

Stop when a split shows one value carrying the effect, or when two splits in a row change
nothing. Name the split that explained it in the reply, and the one that did not if the user would
have guessed it.

### From a split to a segment

A group that carries the effect can become the target of a hypothesis (`levers.md`, Segments).
Some analytics splits have a segment field, so the group can be targeted as you read it:

| Analytics split | Segment field |
|---|---|
| `store` | `store` |
| `attribution_channel`, `_campaign`, `_adgroup`, `_adset`, `_creative`, `_source`, `_status` | `channel`, `campaign`, `ad_group`, `ad_set`, `creative`, `source`, `status` |
| `country` | `store_country` or `ip_country`. Analytics uses the store country where it is known and the IP country otherwise, so neither matches it exactly; `audiences` asks which one |
| `segment_id` | the segment itself |

Plan length, offer, renewal period and the placement, paywall and flow ids have no segment field:
they describe a purchase, not a user.

Many segment fields have no analytics split: subscription state, paid access level, total
revenue, app version (current or on install), language, platform, OS, device, age, gender, how
long ago the user installed, and custom attributes. To read numbers for such a group, the segment
has to exist:

1. **Look for it first** in `segments list`; `segments get` shows its filters.
2. **Otherwise offer to create it** through `audiences`, on the user's yes, and say why: "to see
   how former subscribers convert, I need a segment for them." A delete of the segment later
   also deletes every audience that uses it and cannot be undone: it is the user's call.
3. **Read it.** `segments get` returns `profile_count`. Filter any read with
   `--filter segment_id=<id>` (the value from `analytics values --dimension segment_id`). A new
   segment applies to past events within about a minute, so it splits the last six months at once.
   Charts can also group by `segment_id`; the funnel and conversions only filter, one call per
   segment.

How the past is judged differs by field. Paid access level, total revenue, the subscription's
product and its expiration date are today's values, applied to every past event: a user who paid
last week counts as a payer in January too. Country, app version, language, device, install date
and custom attributes are as they were at each event. Say so when it changes the reading.

## Reading a flow

```bash
$ADAPTY flows config get <FLOW_ID> --app <APP_ID> --json > flow.json
```

The config is the flow's screens, copy and products. Before any claim about a screen:

- **Render it** with `flow-generator`'s preview recipe (`flows config preview`, then a
  screenshot). A render shows what users see, which the JSON cannot. Check it against the
  numbers yourself: a label the data disproves, a plan the paywall hides, a price typed as text.
  The size of a config is never a reason to skip the render. `flows config preview` packs the whole
  config into the URL, so a large flow (hundreds of KB, many languages or images) can come back
  slow, blank or as an error page: then render it the way `flow-generator`'s recipe does when a
  render fails, through the render page's file input, not with a smaller copy of the config.
- **The design of a hypothesis comes from a teardown, never from your own reading.** Hand the
  render of the screen to `onboarding-teardown` (a screen before the paywall) or
  `paywall-teardown` (a paywall screen). Only when the render through the file input fails too,
  hand the screen's config and the funnel numbers instead, take the design from that teardown,
  and say in the reply that it came from the teardown on the config, not from a render.
- **Its offers are the `offerId`s on its product cards.** Each is the `id` of an offer in
  `product-offers list` for that card's product; name it by the offer's title. A card with no
  `offerId` still sells the App Store trial to eligible iPhone buyers, and no offer on Google Play.
- **Its languages are `localization.locales`.** The top-level `locales` can be empty on a newer
  flow. Count them per flow; the CLI does not show the languages of a paywall (only of a flow), so
  for a paywall say so and ask.

Read 8 by `flow_screen_id` shows which screen of the flow the purchases came from. Never write
to the flow from this skill; a change is a copy (`levers.md`, Paywall design).

### Where users leave it: the funnel

When the question is about an onboarding or a flow ("why don't users finish it", "which screen
loses them", "is the paywall the problem"), or a placement shows a flow, read its funnel: the
dashboard's Funnel tab, for one flow version.

```bash
$ADAPTY flows funnel values <FLOW_ID> --app <APP_ID>
$ADAPTY flows funnel get <FLOW_ID> --app <APP_ID> --date-from $FROM --date-to $TO --date-type purchase_date --json
```

Find the flags with `--help`. `--date-type` is required: `purchase_date` counts the sessions that
started in the period, `profile_install_date` the users who installed in it. Without
`--flow-version-id` it reads the published version. For another version, take its
`flow_version_id` from `$ADAPTY flows versions list <FLOW_ID> --app <APP_ID> --json` (newest first,
`state` `live`, `previous` or `draft`) and name it to the user by its `title`. `--filter
key=value` takes the keys and values that `flows funnel values` lists (platform, subscription
state, store, country, attribution). End the period on the last complete day: the last days of
a period that has not ended are not a result.

If `flows funnel` is missing after `--help`, try `npx --yes adapty@beta flows funnel --help` once.
If that fails too, the user's CLI does not read the funnel yet (CLI 0.19.0 is the first release that
does): say so and ask for a screenshot of the dashboard's Funnel tab for the flow.
If `flows versions` is missing after `--help`, try `npx --yes adapty@beta flows versions --help`
once (use that form for the list if it works); never decide it from a version number. If that
fails too, read the published version (leave `--flow-version-id` out) and say that only the
published version was read; for another version, ask for a screenshot of its Funnel tab.

The answer is `data`: `summary` (`entered`, `completed`, `dropped`, their rates, `revenue`);
`steps[]` by `step_order` (`reached`, `reached_rate`, `conversion_from_previous`, `completed`,
`drop_off`, `drop_off_rate`, `has_paywall`, `trials`, `purchases`, `revenue`, `screens[]`); each
screen (`title`, `screen_type` of `paywall` or `onboarding`, `reached`, `share_of_step`,
`completed`, `drop_off`, `drop_off_rate`, `trials`, `purchases`, `revenue`, `is_last_screen`);
and `version_screens[]`, every screen of the version in builder order. How it counts:

- **Unique users, not views.** `reached`, `completed` and `drop_off` count users: one path for
  each user; a screen counts once, at its first view; a step is a position in the path, so
  screens of different branches at the same position share a step. On Android, several
  presentations in one app session can merge into one path. `trials`, `purchases` and `revenue`
  are not users: they count transactions on the screen.
- **Completed** is a path that ends on a screen with a purchase or a trial start, or on a last
  screen that is not a paywall. Every other end is a drop-off on its step, **a closed paywall included**: a high
  drop-off on a paywall step is normal.
- **`null` is "does not apply", never 0.** Onboarding screens have null trials, purchases and
  revenue; a rate with no users behind it is null.
- **`purchases`, `trials` and `revenue` are first purchases only:** trial starts, first
  subscriptions, trial conversions and one-time purchases, net of refunds, with no renewals. Read
  them as the first-purchase money of the users in the funnel, never as lifetime value. A trial
  that converts is also a first purchase, so one user can be 1 trial and 1 purchase.
- Summary `revenue` can be above the sum of the steps: it also holds purchases of users who
  entered and bought off their counted path.

Run the platform read and the install-date read every time, also for a pure question about the
numbers, and before the answer; the purchase-date funnel alone is not a reading. Read it in this
order:

1. **Is the data valid?** One flow version. Is step 1 a paywall? Do screens of `version_screens`
   never appear in `steps`? Does one platform show a leak that another platform of the same flow
   does not (below)? That is a defect, not a hypothesis: render the screen (`flow-generator`'s
   preview) and report it. Run the platform read anyway (the cause check below): a flow with
   traffic from one platform only cannot be split; say so and go on.
2. **Who sees the flow?** The same funnel with `--date-type profile_install_date` against
   `purchase_date`: new users against all users. A different shape by subscription state
   (`--filter subscription_state=…`) is an audience hypothesis (`levers.md`, Segments).
3. **Reach, then buy.** On the paywall screen, `reached` as a share of `summary.entered` is the
   reach; the paywall's conversion is two rates, `trials` / `reached` and `purchases` / `reached`,
   never added (a trial that converts is in both). Never use the paywall's `completion_rate` for
   it: buyers go on to a later screen and complete there.
   Few reach it, or the flow has no paywall at all: look at the whole flow, `onboarding-teardown`.
   Many reach it and few buy: a hint at the paywall, `paywall-teardown`, never a verdict from one
   read ("One read cannot rate a paywall", below). Judge a flow by purchases (or trials) per user
   who entered, not by how many finish it (`levers.md`, "The step that loses users").
4. **The leaks before the paywall,** ranked by users lost (`drop_off`), one segment at a time.
   The step before the first paywall with the most users lost is the first suspect. Name the
   screen by its title, its users lost and its share of `entered`.
5. **Against the benchmarks,** only when a screen of `screen_type` `onboarding` comes before the
   first paywall step; a flow that opens on its paywall is a paywall, whatever it is called, and
   gets no onboarding benchmark. Set the flow beside `onboarding-grid.csv` for its category and
   main region (`onboarding-evidence.md`, "The onboarding benchmarks", owns which column matches
   which row): paywall reach, trials and purchases per entered user, and each step's
   `drop_off_rate` against `screen-drop` for its position. Give each as the number, the median and
   where it places. A step whose rate is above the p75 for its position is out of line even when
   it loses fewer users than another: say so beside the ranking from read 4. The category comes
   from the user or the app's code; without it, use the region row and say the answer shifts by
   category.

   | What the benchmarks show | The hypothesis |
   |---|---|
   | Screen 1 above its p75 | **Onboarding change** on the first screen: it repeats what the ad or the store page promised; with paid traffic, a first screen per campaign through `audiences` |
   | A later step above its p75 | **Onboarding change** on that screen, from `onboarding-teardown`: a question the flow uses later is reworded or moved; one it never uses goes |
   | Reach typical or better, purchases per entered user below the median | The flow delivers users; the paywall or the offer is the next suspect. Ask for the paywall's screenshot: its hypothesis comes from `paywall-teardown` once the screen is seen, never before. A weekly trial can be tested against a longer one without it |
   | A quiz whose answers no later screen or paywall uses | Save the answers as custom attributes and show a paywall per answer (`levers.md`, Segments); Expected from `evidence.md`, Onboarding |
   | A flow far shorter than its category's `screens` median, with no questions, in a category that sells a plan | A longer flow with a short quiz against the current one, judged on purchases per entered user; Expected untested |
   | Reach below the median, purchases per entered user at or above it | Typical for a market or category that finishes less and pays more: not a weak part; no hypothesis from it |

The six conclusions this supports, each in its existing hypothesis format (`levers.md`):

| Conclusion | Read | Hand to |
|---|---|---|
| The pre-paywall leak | Share of `entered` that reaches the first step with a paywall; the step before it with the most users lost | An **Onboarding change** hypothesis (`levers.md`): the funnel gives its Why and dollars; what to change on that screen comes from `onboarding-teardown` on the render of it |
| Reach or buy | The paywall screen's `reached` against its `trials`, `purchases` and `revenue` | Onboarding problem: `onboarding-teardown`; paywall problem: `paywall-teardown` |
| Branches | At the branching step, each screen's `share_of_step` and `drop_off`; then each branch end to end: the users who reach its last screen or paywall, branches mapped with `flows config get`, and its purchases per user who chose it | Give both readings, and never a winner |
| Paywall position, a follow-up paywall | The step of each paywall screen and its revenue; summary revenue above the sum of the steps means purchases off the counted path | Onboarding change, or Paywall design |
| New users against all users | Step 2 above | Audience hypothesis |
| A cause check | The same funnel with `--filter platform=…` (one call for each platform the app's installs show), `store` or another version, read against the unfiltered funnel | The step stays, or it was one platform |

**Never conclude** from a funnel:

- "Remove the screen with the biggest drop." A shorter onboarding lost conversion and ARPU in
  the evidence library (`evidence.md`, Onboarding); the screen may be doing work. Propose the
  change the teardown designs for that screen instead.
- Anything against a view-based rate or a market median (`market.md`): the funnel counts unique
  users, those count views. Its benchmarks are the per-user rows of `onboarding-grid.csv` (read 5).
- A weak flow from its completion alone: the categories and markets that finish least pay most.
- Anything about "all versions", a placement, a test arm or a compared period: the funnel is one
  flow version, with none of those.
- A `null` as 0.
- A drop-off after a purchase as a lost buyer.
- A branch winner. Users choose their branch, so the branches hold different people; two
  branches ending differently is not one beating the other.
- A later step's rate as better: it counts only the users who survived the earlier ones.
- "The onboarding paywall does not sell" when users bought later after closing it (read 8).
- A result from the last days of a period that is not complete.

**Sample.** The test-time rule stays: about 200 purchases per variant. A funnel read shows
counts, and says "cannot tell" when a difference between two screens or two branches is inside
its uncertainty, about ±2·√(p(1−p)/n): ±5.7 points at 20% and 200 users. Give the counts ("5 of
25 users"), not only the rate, and set no fixed cutoff.

**One read cannot rate a paywall.** No benchmark exists for the conversion of the users who
reached it (`market.md`'s view → paid counts views; `onboarding-grid.csv` rates the whole flow,
per entered user, not the paywall). Say what the question needs: the reach
(`reached` of `entered`) and the buy as two counts apart ("3 of 15 bought, 0 of 15 started a
trial"); that closing a paywall counts as a drop-off, so a high drop on that step is normal; that
one read cannot rate it, and with few purchases they are too few either way; and the next read:
the app's own earlier period, another flow version (`--flow-version-id`) or a later date. Then
the hypothesis: the **Paywall design** hypothesis, marked untested, with its design from
`paywall-teardown` on the render of the paywall screen (the funnel gives its Why and dollars).
A pure question about the numbers gets it as the one offer, as its next step; when the user asks
what to do, write it (`SKILL.md`, "Questions about the numbers").

## Placement metrics

`reads.py placement` also prints the dashboard's metrics in one call: each audience, A/B test arm
and store, with viewers, on a flow the share who finish it, purchases, trials, revenue per viewer,
and purchases by product. Flow and paywall placements have them; onboarding placements do not.
`--type` is the placement's type.

```bash
$ADAPTY placements metrics get <PLACEMENT_ID> --app <APP_ID> --type flow --based-on audience --group-by store --date-from $FROM --date-to $TO --date-type purchase_date --json
```

- **Viewers on a flow are unique users who started it,** the count view → paid starts from (read
  9). In an onboarding flow that is everyone who began onboarding, not only those who reached its
  paywall.
- **Viewers on a paywall are unique users who saw it** (`unique_profiles_views`; `views` counts
  every showing). A paywall placement's tree also keeps what an audience showed before: a paywall
  or test marked inactive, completed or archived ran there earlier.
- **A paywall test's arm numbers come from `--based-on paywall`:** the test's row under each paywall.
  Split by audience, the arm row is empty. `reads.py` prints them in the running test's section.
- **Revenue here counts renewals.** A hypothesis's base stays first-payment revenue, and the Time
  line stays the weekly purchase count, both from the analytics reads.
- **A running test's arms show progress, not a result.** Read them in the section that starts on
  the test's start date: over the whole window an arm also holds what its audience sold before
  the test. Say how far each arm is from about 200 purchases; never which one leads or wins.
- **Finished is the share of viewers who reach the flow's last screen.** Where the others leave is
  the flow's funnel (the dashboard's [Funnel tab](https://adapty.io/docs/flow-funnel.md)): read
  it with `flows funnel get` ("Reading a flow") when a low share would change a hypothesis. A
  screen row's views in this answer are not that funnel: they count only users who started the
  flow on that screen.
- **A flow's numbers need a publish.** Before you show a flow's metrics or revenue, read
  `$ADAPTY flows get <FLOW_ID> --app <APP_ID> --json`: `published_flow_version_id` null means the
  flow was never published, so say "No data: the flow was never published." in place of its
  numbers (`flows metrics get` adds `note: "never_published"` to its `--json` then). A flow object
  without the field says nothing either way. One flow's revenue is the revenue chart with
  `--filter flow_id=<FLOW_ID>`; for a published flow with no purchases its 0 for the period is a
  real 0.
- **A flow or paywall on several placements, or two compared:** `flows metrics list --ids
  <FLOW_ID>,…` or `paywalls metrics list --ids <PAYWALL_ID>,…` gives lifetime rows, and `flows
  metrics get <FLOW_ID>` or `paywalls metrics get <PAYWALL_ID>` with `--based-on placement
  --date-from … --date-to … --date-type purchase_date` splits one by placement (the dates are
  required). Compare placements inside it, never one placement's number with another's total.
- **A paywall placement's lifetime rows have no viewers.** `placements metrics list --type paywall`
  carries sales only; viewers need the `get` above, with its dates.

## "Why did revenue drop?"

1. Chart 1 (new vs renewal) over the period the user means and the months before it, at
   `month`, or `week` for a drop under two months. Compute how many dollars of the fall each side
   carries. The bold answer names the side that carries most of it, whatever the user suspected
   (the paywall, traffic), and the first fact after it is that split, with dollars: "of the $2.9k
   drop since May, $2.2k is renewals from long-time subscribers" (the shape, not the numbers).
   When it is renewals, say plainly that the paywall is not the main cause. Installs, countries
   and the paywall come after, and a side that is a small share of revenue (new purchases at 3%)
   cannot be the cause of a larger fall: say so in one sentence.
2. **Renewals fell:** chart 6 by reason. Cancelled by the user points to the cohort that came up
   for renewal (a past promo, a change to the plans, a weak acquisition month a year earlier for
   annual). Billing issues point to grace period and payment retries: `billing-issue-paid` and
   `grace-period-paid` say how many are recovered, and the recovered-money reads of read 6 how many
   dollars. Read the renewal-step conversions
   (`paid-2period` and on) by `duration`, or by product (the grouped call after read 13), read 11
   and `analytics cohort` to find the cohort that renews worse. Ask what changed then; the CLI shows no release
   history.
3. **New revenue fell:** chart 3 and chart 4, then the rate per install over the same weeks
   against the weeks before: trials per 1,000 installs when the app sells a trial, new
   subscriptions per 1,000 installs when it does not. That rate is a row of the reply's table.
   Trials are the first rate to move; a paid rate (view → paid, trial → paid, new subscriptions
   per install) lags by the trial's length, so inside that window it reads as held and clears
   nothing. The rate held: the fall is traffic (`adapty-attribution` owns campaigns). The rate
   fell, with installs down or not: the funnel or the paywall carries part of it; when installs
   fell too, the bold answer names both, and the reply gives each one's share of the fall. The
   reads cannot tell a release, the store page and the paywall apart, so the reply never says the
   paywall is not the cause, however evenly the rate fell or however long since a flow changed; it
   asks what changed that day. Then read 9 with a compared period and read 10 to find the step
   that fell.
4. Split the falling side by country and by store before naming a cause. A drop in one country
   is a different story from the same percentage everywhere.

## "Should I change X?" (one idea)

Answer in three parts: the verdict (test it / a fair bet / skip it / already a strong default),
why (the user's numbers, then what `evidence.md` says, with the split if results were mixed), and
the one trap to avoid. An idea about a plan (push annual, add monthly, drop weekly) names the
main product by revenue over the last 12 months, with its share, before the verdict: the user may
be asking about a plan that is not where their money is. Read only what the idea depends on
(numbers are the audit reads):

| Idea | Reads |
|---|---|
| A plan length | chart 2 and chart 4 per length, read 12 |
| A trial | charts 4 and 5, read 9 (trial pairs), read 11 with and without `--use-trial` |
| A country | charts 1 and 4 filtered to it, chart 3 |
| A price | the price CSV and the reads in `pricing.md`, "Reading the app's prices" |
| A new placement or offer | chart 8 by placement; the setup reads; ask where users hit limits in the app |
| Winning back users who left | chart 6 by reason, per store; `subscriptions_renewal_cancelled`; `trial-paid`; `billing-issue-paid` and `grace-period-paid`, with the money they recovered (read 6) |
| A paywall or flow's design | read 8 by paywall or flow, `view-paid` for that paywall, for a flow its funnel ("Reading a flow"), then the screen itself (`levers.md`, Paywall design) |

## "My test ended, what next?"

Find the test in the A/B test list first (`reads.py placement` on its placement): its name, arms,
audience and dates, so the user is not asked what you can read. Then read its results:
`ab-tests metrics total` (the type from `ab-tests get`), with the number meanings and the leader
line of the `ab-tests` skill: invoke `ab-tests` and read its "Results and the leader" section, not only its
number texts. Show each arm's weight, revenue, P2BB and interval, then say its first matching
leader line word for word, with the reason ("not computed: no purchase"), or the arm that leads. Then ask, in one message: which
variant won (or inconclusive), and which test it was only when the list leaves it unclear. The
leader is not the winner. Until the user names it,
never tell them to roll the winner out: the bold answer is conditional ("roll B out if each
variant had about 200 purchases; with fewer, it has not won yet"). Then apply `levers.md`, "After
a test", and propose the next test for that placement. The same questions come first when the
user says a test failed.
