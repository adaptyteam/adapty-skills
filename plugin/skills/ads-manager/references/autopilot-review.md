# Adapty Autopilot — Review

Read what the autopilot did, in its keyword part and its budget part, and report what needs the
user. Read-only: `references/autopilot-tuning.md` runs any intervention, a budget target change
included, after a separate yes. Finding nothing to act on is a valid result. Commands are written
without `$ADAPTY`; the MCP name is `asa_<topic>_<command>`; `fronts` is `asa_budget_autopilot_status`
with `with_campaigns`. Background (roles, bid strategy, Search Match):
`references/autopilot-readiness.md`, `## Apple Ads background`.

## Required inputs

- Scope (keyword part, budget part, or both; optionally one app or campaign) and window.
- The user's target cost per paying user, only for a verdict against it. The budget part may hold one
  (`client_target_cpp` in `candidates`). Without a target offer one as in
  `references/autopilot-readiness.md`, `## Choosing the target` (`candidates`, once). Until the user
  gives or confirms a target, call no keyword good, bad or profitable.

## Read plan

Cheapest first.

0. `asa keyword-autopilot status` once: `enabled`, `effective_enabled`, `apps` (`adam_id`, `mode`),
   `live_available`. A company can mix Live and Preview apps: read an app's mode from `apps`, not
   from the company `dry_run` / `mode`; `list` rows carry their app's `mode` too.
1. One `asa keyword-autopilot list` for the scope: `status`, `tier`, `paused_code`, `enabled`,
   `disabled_reason`, the cap, the currency, the Apple bid as last synced, `apple_status`. Filter by
   `status` or `paused_code`, do not page everything.
2. `asa keyword-autopilot get` for a keyword that needs a closer look.
   Read `economics_source` in `list` or `get`: `app_average` or `client` means the starting numbers
   are not the country's own and the stored cap does not correct itself; `null` means enrolled
   before the field existed. Say so next to such a keyword, and when `no_auction` or `no_volume`
   points at the cap, offer the user a cap of their own (`references/autopilot-tuning.md`, cap-only
   change); name no cap yourself.
3. `asa keyword-autopilot decisions` for what changed. Fix `--date-to` on the first call and reuse it
   for every page; the default end moves with every call.
4. `asa keyword-autopilot report` only for daily rows or outcome numbers: heavy, one in flight per
   company, refuses very large companies; never in a loop.
5. Budget part: `asa budget-autopilot status`, then `fronts`, then `decisions` for the window.
6. At most one `asa metrics` call, only to check a funnel claim over a matured window.

## Reading the keyword feed and Apple Ads state

- The feed holds only decisions that changed something or raised an alert. An empty feed is normal
  for a healthy or waiting keyword, and is also what a company with the part switched off or an ad
  group under a custom product page A/B test looks like; infer state from `list`, `get` and the
  report. A keyword stuck in `ramp` whose `last_tick_at` does not move: "nothing runs for this
  keyword", the user checks with Adapty.
- State the mode of each app in scope. In Preview nothing is sent to Apple Ads; decision text ends "(dry run: not sent to
  Apple)". Stage, `tier` and the test window still advance, so a long Preview uses test time without
  a bid placed. A pause decided in Preview is only logged: the keyword stays under review, not
  `paused`, and the same pause can repeat. In Live compare `apple_status` and the Apple bid with the
  decision, and say these two are a synced copy, not a live read.

## Keyword statuses

| `status` | Meaning | Reaction |
|---|---|---|
| `ramp` | Bid raised step by step toward the cap | Wait; at the cap with no impressions it becomes `dormant` |
| `learning` | Test window gathering taps, installs, trials, payments | Wait; report spend and funnel, no verdict |
| `dormant` | No auction at the cap, nothing to measure | Wait; a higher cap is the user's decision |
| `working` | Passed the test on confirmed payments | Nothing; the bid may legitimately exceed the cap |
| `provisional` | Early signals right, payments not confirmed | Nothing; regular raises are held back, thin traffic can still be raised toward the cap |
| `paused` | Paused in Apple Ads by the autopilot in Live, or by hand | Read `paused_code`; it never resumes by itself |
| `human_review` | Apple refused a change; frozen until a person acts | Tell the user; fix in `references/autopilot-tuning.md` |

A bid above the cap is not a finding by itself: it is not cut at enrollment. Later cuts follow the
autopilot's rules (a spend spike, a borderline test result, a worse cost per paying user); while a
keyword is tested a cut can also follow from taps costing more than the cap.

## Pause codes

| `paused_code` | What happened | Reaction |
|---|---|---|
| `no_download` | Taps, no installs | Tell the user |
| `spend_guard_no_trials` | Installs, no trials after enough spend | Check that Adapty events arrive (`asa metrics`) before judging the keyword |
| `trials_dont_convert` | Trials, no matured payments after enough spend | Funnel after the trial; the keyword is not the only suspect |
| `weak_proxies` | Expected cost per paying user stayed far above the target | Tell the user; judge on daily rows, not only the forecast |
| `no_volume` | Too little traffic to judge, or a `provisional` keyword with no confirmed payment in time | Tell the user; compare the Apple bid with the cap |
| `no_auction` | No auction at the cap | Tell the user; the cap is the limit |
| `degraded` | A working keyword got worse and a cut did not help | Tell the user |
| `funnel_tap_to_install`, `funnel_install_to_trial`, `funnel_trial_to_paid` | That funnel step is confirmed broken | Fix the step (product page, onboarding, paywall, trial offer) before any retest |

`no_auction` says something about the cap; `no_volume` does not by itself: compare the Apple bid with
the cap, and if the bid was well below it, the cap did not limit the keyword. For `no_auction`, and
`no_volume` when the bid sat at the cap, a higher cap is an option by the user's decision, never a
number from you; it restarts the test and runs only through `references/autopilot-tuning.md`.

## Rows that are not managed

- `enabled: false` with `unenrolled`: taken off by a person. `awaiting_activation`: not `ACTIVE` in
  an `ENABLED` campaign; the autopilot activates nothing, so ask the user to activate or take it off.
- `external_pause`: paused by hand in Apple Ads; `status` keeps its old value, so read `enabled`.
  Resuming does not bring it back.
- A `paused` row whose `apple_status` shows it running: someone resumed it in Apple Ads. Nobody
  watches its spend. Report it as a finding.

## Thin and immature data

- Judge on matured data: payments count after the typical delay from install to first payment, and
  spend decisions use data complete through yesterday.
- A forecast can rest on very few taps, installs and trials: say the sample is thin and what would
  settle it. A cut on a `provisional` keyword can sharply reduce traffic, so check delivery in the
  following days. Zero rows can be real zero traffic.
- A before and after count of a few payments, with no control group, cannot show the autopilot helps.

## Budget part

- `status`: `enrolled` (false means not connected; `references/autopilot-launch.md` connects it, in
  Preview), `enabled`, `apps` (`adam_id`, `mode`), `live_available`, the last weekly run, `next_run_at`,
  `next_guard_check_at`, spend guard alerts of the last 7 days. Report `enabled`, the mode of each
  app from `apps` and `live_available`; an app reads `dry_run` for a company that is off or while
  `live_available` is false. The company `dry_run` / `mode` read Live when any app is Live, so they
  hide a mixed company.
- In Preview, decisions are plans (`execution_status: dry_run`); a decision carries the mode it was
  made in, and a `fronts` row the mode of its app. In Live read `execution_status`: `applied`,
  `failed`, `retry_wait` and `planned` differ.
- Budget pairs only within one mode: Live apps with Live, Preview with Preview. A Live app with a
  single campaign gets no transfer, and a planned transfer whose app went to Preview before sending
  is not sent; do not read either as a fault. Campaigns of a Live app are locked, those of a Preview
  app are released.
- `fronts`: a row per managed or excluded campaign; `cpp`, `payers`, `spend`, `target_cpp` are as of
  the last weekly run, not live; budgets come from the synced copy. Amounts are in the account
  currency (`currency` of the row, `null` is USD), targets included; name it next to every amount,
  never convert.
- Look for `excluded.reason: external_change` (changed in Apple Ads while Live; nothing reverted;
  resuming a campaign the spend guard paused does not exclude it, and the pause can come back) and a
  stuck `pending_change`.
- Skipped campaigns need both `fronts` and `decisions`; kinds in `references/autopilot-readiness.md`,
  `## Budget checks`. Name the kind; the decision text gives the reason.
- Missing exchange rate (`skipped_no_economics` with reason `no_exchange_rate`, or
  `target_cpp_reason: no_exchange_rate`): Adapty has no recent rate between dollars and the account
  currency, so it could not price the estimated target, and the budget is unchanged this week. Not a
  fault of the campaigns; the user does nothing; the next weekly run tries again.
- After a target change, `skipped_c_revised` for that app and country is expected (15 % or more
  skips one review). Say so before calling it a problem.
- Severity: `critical` is a spend guard trigger; `notable` an external-change exclusion, a reduction
  dialog or a change not sent. `needs_attention` goes to the user first.
- In Live the spend guard pauses and never resumes; do not suggest resuming before the cause is fixed.
- A budget change shows in weekly numbers only weeks later.
- The target belongs to the client. If they disagree with it: `set-target` sets their own,
  `reset-target` returns to the estimate; one target per app and country drives both the
  keywords there (from their next check) and the budgets (at the next weekly review; 15 % or more
  skips one). Compare it with `target_cpp`, `final_target_cpp` and `target_source` in `keyword-autopilot list`. Show `target_cpp` (estimated) and `client_target_cpp` (own) beside the observed `cpp`, then
  hand over to `references/autopilot-tuning.md`.

## Weekly re-check of the setup

Each weekly review of the budget part, call `candidates` once and compare with `fronts`:

- **Mixed roles:** a campaign under the autopilot with `mixed_roles` true (reasons `search_match`,
  `broad_keywords`) holds keywords of different roles under one budget. A warning, and it can appear
  after launch. Name the campaign and the reason; offer to keep it or move the other-role keywords
  into their own campaign, by the user's word.
- **Dropped out:** a campaign that was managed and now shows `skipped_unsupported_setup` runs on
  Maximize Conversions or outside Search results; it silently leaves management at the next weekly
  run. Name it with the reason. Its budget is left alone and it cannot be excluded by hand; what to do
  with the setup is the user's decision.
- An app and country that no longer has two eligible campaigns (`eligible_campaign_count`) cannot
  move budget: say so.

## Disagreeing with the autopilot

If a decision looks wrong, report the disagreement with evidence (decision, daily rows, funnel,
window, sample limits) and hand over to `references/autopilot-tuning.md`. Never answer it with a
silent manual bid, pause or budget change: the autopilot adopts, excludes or ignores the entity.

## Output

The answer, then a short "Needs you" list of items that need a user decision, each with entity,
observed state and what would be done. State the mode of each app, that `apple_status` and the Apple bid
are a synced copy, and the currency next to every amount. Propose no cap, bid or budget; a target
only as offered in `references/autopilot-readiness.md`, with the user's own number always accepted.

Example of the shape, not words to copy:

```text
Needs you: keyword "scanner app" is `paused`, `paused_code: no_auction`; Apple bid as last synced 0.85 USD, at the cap of 0.85 USD; `apple_status` shows it paused. This says something about the cap. Option, by your decision: a higher cap; that restarts the test. Confidence: medium; the Apple data is a synced copy.
```

Do not: read an empty feed as a problem or as health; read `status` as proof of Apple Ads; give a
verdict from a few taps, installs or trials or on immature payments; page a feed without a fixed
`--date-to`; repeat `report`; read `fronts` as live.
