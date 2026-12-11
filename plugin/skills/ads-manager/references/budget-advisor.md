# Budget advisor

The budget advisor judges the company's running campaigns once a day (09:20 UTC) and stores advice:
raise a daily budget (`add`), move part of a weak campaign's spend to a strong campaign of the same app
(`move`), check the keywords and bids of a weak campaign that has nowhere to move money (`check`), or
wait because a campaign is too young to judge (`early`). Nothing changes in Apple Ads until the user
applies an advice. It is in beta and switched on per company by the Adapty team.

Commands are written without `$ADAPTY`. Over MCP, `asa budget-advisor <command>` is the tool
`asa_budget_advisor_<command>` (`summary`, `list`, `get`, `journal`, `apply`, `dismiss`), `--refreshed-at` is
`refreshed_at`, `--resume` is `resume_action_id` and `--abandon` is `abandon_action_id`; take the other
parameters from the tool's schema. While your list has no such tool, the step needs the CLI (`## CLI or MCP`
in `SKILL.md`). Exact flags: `asa budget-advisor <command> --help`.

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

1. **Read `get` right before the card,** and take the command from that read. Never build `--refreshed-at`
   or `--resume` yourself.
2. **Name the change and ask once:** each campaign, its budget now and after, and the rule set. The rule
   set is one of: none, `--insurance` (on day 7 the budget goes back when the 7-day ROAS is below 0.6 of the
   average it was judged against, with at least $100 spent; a daily ladder raises it 20% while it spends 90%
   of it three days running, up to 1.4 times the budget before), or `--season-return` (the budget goes back
   on the last day of the season window). Rules go only with a raise, at most one per apply.
3. **Run it after the yes:** the `apply` command `get` printed, with the rule flag the user chose and
   `--yes`. It carries `--refreshed-at`, so a card that changed since is refused, not applied. For another
   step or an own amount, run the command with that change and without `--yes`: outside a terminal the CLI
   prints the preview and exits 2 with the exact command that confirms it. Show that preview, ask again, then
   run that command.
4. **Read the answer.** `applied` → done; say when the day 3 and day 7 results arrive. `partial` → a move whose
   donor changed and whose receiver did not (`refused`: unchanged) or may have (`unknown`: Apple's answer was
   lost). The apply is unfinished, nothing is reverted; the answer prints the `--resume <action_id>` command
   that finishes it. Ask before running it.

Example of the card's shape, not words to copy:

> I'll raise **Generic US** from 100.00 to 120.00 USD a day (+20%, the recommended step), with no rules.
> Expected: about $300 more revenue a month ($200–$400). Nothing else changes. Apply it?

**Own amount.** `--daily-budget <amount>` is the new budget of the advice's campaign (for a move, the
donor). A raise stays above the current budget and at most doubles it; a donor keeps at least half. A raise
above +40% is applied without the ladder.

**Unfinished apply.** When the last apply is unfinished, the next apply finishes it at its budget and with
its rule set; the preview names it and the confirming command carries `--resume <action_id>`. Say which apply
it finishes and when it started.

## Dismiss

`asa budget-advisor dismiss <recommendation-id> --reason <disagree|no_budget|handled_elsewhere|other>
[--comment <text>]` changes no budget and hides the same advice for 14 days. Ask the reason in the user's
words and map it. Same flow as apply: card, yes, then the command the CLI prints (`--refreshed-at`, and
`--abandon <action_id>` when a move is half done).

**Dismissing a half-done move ends its unfinished apply for good:** the budgets it changed stay, nothing is
reverted, and it can no longer be finished. Put that in the card. While an apply is in flight or its answer
was lost (`applying`), dismiss is refused: wait and read `get` again.

## Results

For raises and moves closed as applied, dismissed or expired, the advisor writes what the campaigns did 3
and 7 days after the anchor day (the apply day, else the issue day), about two days after each window ends:
per campaign the budget before and after, and the 7 days before against the 3 or 7 days after (spend,
installs, paying users, revenue, days that spent 90% of the budget). Applied and not applied advice get the
same results, so they compare.

- `get <id>` shows one advice's results.
- `journal --followups [--date-from <YYYY-MM-DD>] [--date-to <YYYY-MM-DD>]` lists every apply and dismissal
  with them; without `--followups` the rows carry no results.

Report the change in spend and revenue per day after against before, and say that a 3-day window is early.

## Refusals and lost answers

Every refusal exits 4 and sends nothing unless it says otherwise. Say what happened in plain words.

| The CLI says | Meaning | Next |
|---|---|---|
| `budget_advisor_not_enabled_error` (404) | the company is not in the beta | say so; the Adapty team switches it on per company. Do not retry |
| `budget_advisor_screen_not_found_error` (404) | the advisor has not run for the company yet | try after the next daily run (09:20 UTC) |
| `budget_advisor_recommendation_not_open_error` | the advice was issued again, closed, or the unfinished apply changed | the message carries what an apply now would do and its command: a new card and a new yes |
| `budget_advisor_apply_unfinished_error` | an earlier apply is unfinished | the message carries the finish and its `--resume` command: a new card and a new yes |
| `unfinished_apply_unknown` | the card says an apply is unfinished but names none; nothing was sent | read `get` again in a minute; until it names the apply, neither apply nor dismiss it |
| `budget_advisor_campaign_managed_error` | something else manages the budget | `## Which tool moves a budget` |
| `budget_advisor_not_applicable_error`, `budget_advisor_variant_not_offered_error`, `budget_advisor_rules_not_allowed_error`, `budget_advisor_daily_budget_out_of_bounds_error` | advice only or cross-currency, a step it does not offer, rules it does not allow, an amount out of bounds | say which, offer what the advice allows |
| `malformed_response` | the answer could not be read; for apply and dismiss, whether it changed anything is unknown | read `get` before anything else |

**A lost answer (exit 5, a timeout) is not a no.** Before the request the CLI prints to stderr the command
that repeats this very request with its idempotency key. Within ten minutes run that command, never a new
apply: the server answers from the first call and writes nothing twice. After that, read `get` and the
journal first.
