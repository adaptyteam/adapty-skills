# Budget advisor

The budget advisor judges the company's running campaigns once a day (09:20 UTC) and stores advice:
raise a daily budget (`add`), move part of a weak campaign's spend to a strong campaign of the same app
(`move`), check the keywords and bids of a weak campaign that has nowhere to move money (`check`), or
wait because a campaign is too young to judge (`early`). Nothing changes in Apple Ads until the user
applies an advice. It is in beta and switched on per company by the Adapty team.

Commands are written without `$ADAPTY`. Over MCP, `asa budget-advisor <command>` is the tool
`asa_budget_advisor_<command>` (`summary`, `list`, `get`, `journal`, `apply`, `dismiss`), `--refreshed-at` is
`refreshed_at`, `--resume` is `resume_action_id`, `--abandon` is `abandon_action_id` and `--idempotency-key` is
`idempotency_key`; take the other parameters from the tool's schema. The apply and dismiss tools have no preview:
a valid call writes at once (`### Over MCP`). While your list has no such tool, the step needs the CLI (`## CLI or
MCP` in `SKILL.md`). Exact flags: `asa budget-advisor <command> --help`.

## Which tool moves a budget

| The user wants | Use | Writes |
|---|---|---|
| Advice on which campaigns to raise, cut or check, and to decide each one | the budget advisor | only on `apply`, one advice at a time |
| Budgets moved every week without asking | the budget autopilot (workflow 14) | by itself, in Live |
| One budget set to an amount they name | `campaigns update <id> --daily-budget <n>` | at once |

- **A campaign with a live advice gets its budget through `apply`,** with `--daily-budget` for an amount of
  the user's own. A manual change makes the advice stale: its apply is refused and the advice closes as
  `budget_changed`.
- **After an apply that created rules, a manual budget change takes the campaign over:** the advisor
  switches its rules off (`human_takeover` in the journal). Say so before such a change.
- **The advisor does not apply over a campaign something else manages** (`managed_by` in `get`: the budget
  autopilot, a CPP A/B test, another automation or a budget rule). That intervention comes first, as its own
  yes (`references/autopilot-tuning.md`, `## Managed objects and ordinary commands`).

## Reading

1. `asa budget-advisor summary` — the latest daily screen: the period (30 full days ending yesterday,
   UTC), `state`, the expected revenue a month as a range (raises with their extra spend, moves, the spend of
   the campaigns to check), counts of live advice per app, and the client targets.
   - `state`: `ready` → go on. `no_recommendations` → nothing to do today, say so. `not_enough_data` or
     `no_adapty_revenue` → say why in plain words; the advisor needs Adapty revenue from the app's
     Apple Ads installs.
2. `asa budget-advisor list` — the live advice in the screen's order: add, move, check, early. Not
   paginated; it is the advisor's screen, not an account list, so it needs no scope filter. Narrow it only
   when the user asks: `--kind`, `--confidence` (raises only), `--status`, `--adam-id`, `--campaign-group`.
3. `asa budget-advisor get <recommendation-id>` — one advice with its reasons (`Why`), the campaign rows,
   `managed_by`, the last action, the day 3 and day 7 results, and, for live advice, the `apply` and `dismiss`
   commands built from this read.

Present each advice as the campaign as Apple Ads shows it, the budget now and after in the campaign's
currency, the expected revenue a month, the confidence of a raise and its reasons. Revenue figures are the
predicted 180-day revenue in USD; budgets are in the campaign's currency. Never convert between them.

- A raise offers `step_20` (+20%) and `step_40` (+40%) and recommends one.
- A move cuts the campaign that gives to 80% of its 7-day average daily spend and gives the freed spend to the
  receiver. A move between two currencies cannot be applied (`cross_currency`): the user changes both
  budgets in Apple Ads.
- `check` and `early` are advice only; there is nothing to apply.

Advice lives one day: the next daily run issues it again under the same ID while it holds, and expires it
when it does not. An advice not issued again for 48 hours cannot be applied. Decide on the day you read it.

## Apply

1. **Read `get` right before the card,** and take the version, the budgets and the unfinished apply from that
   read. Never build `--refreshed-at`, `--resume`, `refreshed_at` or `resume_action_id` yourself.
2. **Name the change and ask once:** each campaign as Apple Ads names it, its budget now and after (both
   campaigns of a move), the rule set with the rule that applies to this campaign (`## Rules`), and that
   nothing else changes.
3. **After the yes, write once,** the way below for the CLI or for MCP.
4. **Read the answer.** `applied` → done; say when the day 3 and day 7 results arrive. `partial` → a move whose
   donor changed and whose receiver did not (`refused`: unchanged) or may have (`unknown`: Apple's answer was
   lost). The apply is unfinished, nothing is reverted: show its state (`## Unfinished apply`) and ask before
   finishing it.

Example of the card's shape, not words to copy:

> I'll raise **Generic US** from 100.00 to 120.00 USD a day (+20%, the recommended step), with no rules.
> Expected: about $300 more revenue a month ($200–$400). Nothing else changes. Apply it?

### With the CLI

The card is the server's preview, not your arithmetic:

1. Run the `apply` command `get` printed, with the step or own amount and the rule flag the user chose, and
   without `--yes`. It sends nothing: it prints the server's preview (each budget now and after, and the rules)
   and exits 2 with the exact command that confirms this change.
2. Show that preview as the card and get the yes.
3. Run the command the preview printed, unchanged. It carries `--refreshed-at`, so a card that changed since is
   refused, not applied.

### Over MCP

`asa_budget_advisor_apply` has no preview: every valid call writes to Apple Ads at once. Never call it to see
what a step or an amount would do; "show me what happens with another amount" is answered from `get`, with no
write call.

1. Work the card out from `asa_budget_advisor_get`: `recommendation.daily_budget` (and
   `receiver_daily_budget` for a move) are the budgets now; an offered variant's `daily_budget` (and
   `receiver_daily_budget`) are the budgets after; an own amount gives the receiver what `## Own amount` says.
   When the card has an unfinished apply, its budgets are the ones in `## Unfinished apply`, not a variant's.
2. Show the card and get the yes to that exact change.
3. Choose a new `idempotency_key` (a UUID) for each call you make after a yes. Reuse it only to repeat that same
   call after a lost answer or a 409 `cli_idempotency_in_progress` (`## Refusals and lost answers`); the same
   key with another body is refused (422 `cli_idempotency_key_reuse`).
4. Call `asa_budget_advisor_apply` once: `recommendation_id`, `refreshed_at` from that `get`, `variant_id` or
   `daily_budget`, `insurance` or `season_return` if chosen, and your `idempotency_key`. Finishing an unfinished
   apply sends `resume_action_id` (= `last_action.action_id`) and no `idempotency_key`.
5. A refusal sends nothing and names the current values: read `get` again, make a new card, ask again.

## Own amount

`--daily-budget <amount>` (`daily_budget`) is the new budget of the advice's campaign; for a move, the donor's.
A raise stays above the current budget and at most doubles it; a donor stays below its budget and keeps at
least half. A raise above +40% is applied without the ladder.

For a move the server gives the receiver the spend the donor frees, not the whole cut. The CLI's preview shows
the receiver's budget; over MCP work it out:

```
S              = the move variant's daily_budget / 0.8   (the donor's 7-day average daily spend)
receiver after = receiver now + max(min(S, donor now) - own amount, 0), rounded to the cent (half to even)
```

Donor 80.00 with a `move` variant of 64.00 gives S = 80.00; an own amount of 72.00 frees 8.00, so a receiver at
50.00 goes to 58.00 (the offered variant: 64.00 and 66.00). Show both budgets this way. When the card has no
`move` variant to read S from, offer the offered variant instead of a guess.

## Rules

Rules go only with a raise, at most one set per apply. Name the one that applies to this campaign:

- **Insurance, campaign judged by a client CPA target** (`get` says "judged by a cost-per-install target";
  in JSON `recommendation.card.campaigns[0].yardstick.metric` is `cpa`, and `yardstick.value` is the target in
  USD): on day 7 the budget goes back when, over the last 7 days, the cost per install is above target / 0.6, or
  there was no install, with at least $100 spent (both in the campaign's currency at the day's rate).
- **Insurance, any other campaign:** on day 7 the budget goes back when the campaign's 7-day ROAS is below 0.6
  of the 7-day net ROAS of the company, read at the apply (of the advice's app when
  `card.campaigns[0].benchmark_source` is `app`), with at least $100 spent. The apply is refused when that ROAS
  is not positive.
- Both insurance kinds add a daily ladder that raises the budget 20% while it spends 90% of it three days
  running, up to 1.4 times the budget before the apply (no ladder after a raise of +40% or more).
- **Season return** (`--season-return`): the budget goes back on the last day of the season window; only for
  advice issued inside one.

## Unfinished apply

When the last apply is unfinished (`partial` or `applying`), the next apply finishes it at its own budgets and
with its own rule set; it never takes another amount. Show its state from `last_action.legs` of `get`, per
campaign: `daily_budget_before` → `daily_budget_after` and `outcome` — `applied` (done), `refused` or `not_sent`
(unchanged), `unknown` or empty (not known, it may have changed: the server reads that budget at Apple when it
finishes). Say what changed already,
what is left, and when and via what it started. The CLI command carries `--resume <action_id>` and no
`--idempotency-key`; over MCP pass `resume_action_id` and no `idempotency_key`.

## Dismiss

`asa budget-advisor dismiss <recommendation-id> --reason <disagree|no_budget|handled_elsewhere|other>
[--comment <text>]` changes no budget and hides the same advice for 14 days. Ask the reason in the user's
words and map it. Same flow as apply: card, yes, then the command the CLI prints (`--refreshed-at`, and
`--abandon <action_id>` when a move is half done). Over MCP: the card from `get`, the yes, then one
`asa_budget_advisor_dismiss` call with `refreshed_at`, `reason`, a new `idempotency_key`, and
`abandon_action_id` (= `last_action.action_id`) when a move is half done.

**Dismissing a half-done move ends its unfinished apply for good:** the budgets it changed stay, nothing is
reverted, and it can no longer be finished. Put that in the card. While an apply is in flight or its answer
was lost (`applying`), dismiss is refused: wait and read `get` again.

## Results

For raises and moves closed as applied, dismissed or expired, the advisor writes what the campaigns did 3
and 7 days after the anchor day (the apply day, else the issue day), about two days after each window ends:
per campaign the budget before and after, and the 7 days before against the 3 or 7 days after (spend,
installs, paying users, revenue, days that spent 90% of the budget). Applied and not applied advice get the
same results, so they compare. A move between two currencies (`cross_currency`) gets none: never promise them
or wait for them.

- `get <id>` shows one advice's results.
- `journal --followups [--date-from <YYYY-MM-DD>] [--date-to <YYYY-MM-DD>]` lists every apply and dismissal
  with them; without `--followups` the rows carry no results.

Report the change in spend and revenue per day after against before, and say that a 3-day window is early.

## Refusals and lost answers

A refusal (a 4xx of the service, or one the CLI finds on the card) exits 4 and sends nothing. A server error
(5xx) also exits 4 but is not a refusal: a write may have landed (below). Nor is `cli_idempotency_in_progress`
(409): the first call with this key is still running and may change a budget; never send a new apply for it.
Wait a minute, then repeat the same request under the same key (the command the CLI printed; over MCP the same
parameters and `idempotency_key`), or read `get` and `journal`. Say what happened in plain words.

| The CLI says | Meaning | Next |
|---|---|---|
| `budget_advisor_not_enabled_error` (404) | the company is not in the beta | say so; the Adapty team switches it on per company. Do not retry |
| `budget_advisor_screen_not_found_error` (404) | the advisor has not run for the company yet | try after the next daily run (09:20 UTC) |
| `budget_advisor_recommendation_not_open_error` | the advice was issued again, closed, or the unfinished apply changed | the message carries what an apply now would do and its command: a new card and a new yes |
| `budget_advisor_apply_unfinished_error` | an earlier apply is unfinished | the message carries the finish and its `--resume` command: a new card and a new yes |
| `budget_advisor_unfinished_apply_changed_error` (409) | another operator or agent started or finished an apply on the card since your read; nothing reached Apple | read `get` again: a new card and a new yes |
| `unfinished_apply_unknown` | the card says an apply is unfinished but names none; nothing was sent | read `get` again in a minute; until it names the apply, neither apply nor dismiss it |
| `budget_advisor_campaign_managed_error` | something else manages the budget | `## Which tool moves a budget` |
| `budget_advisor_not_applicable_error`, `budget_advisor_variant_not_offered_error`, `budget_advisor_rules_not_allowed_error`, `budget_advisor_daily_budget_out_of_bounds_error` | advice only or cross-currency, a step it does not offer, rules it does not allow, an amount out of bounds | say which, offer what the advice allows |
| `malformed_response` | the answer could not be read; for apply and dismiss, whether it changed anything is unknown | read `get` before anything else |

**A lost answer is not a no, and it is not a server error.** Tell the two apart:

- **No answer at all** (CLI exit 5, the network dropped or the call timed out on your side). The server may
  have finished the call and stored its answer under the key. Before the request the CLI prints to stderr the
  command that repeats this very request with its idempotency key: within ten minutes run that command, never
  a new apply; the server answers from the first call ("Already applied earlier") or says it is still running.
  Over MCP, repeat the call with the same `idempotency_key` and the same parameters within ten minutes.
- **A server error** (500, 502, 503 or 504 to apply or dismiss). A write may have landed: the donor of a move
  may already have its new budget, even when the message says nothing changed. The server keeps no answer for a
  5xx and releases the key, so a repeat with it runs the apply again rather than replaying. Never repeat it. Read `get` and `journal` first. When `get`
  shows an unfinished apply, show its state (`## Unfinished apply`) and ask before finishing it; when it shows
  the advice `applied` or `dismissed`, report that; when nothing changed, the advice is still open: a new card
  and a new yes.

Ten minutes after a lost answer, or whenever unsure, read `get` and `journal` first.
