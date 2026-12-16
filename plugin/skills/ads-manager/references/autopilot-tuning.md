# Adapty Autopilot — Tuning

One deliberate change to how the autopilot treats a keyword or a campaign, a new budget target, or a
stop. None can be undone: there is no delete and no undo, and the way back restores less than the
user may expect. Commands are written without `$ADAPTY`; the MCP name is `asa_<topic>_<command>`.
First enrollment or first turn-on is `references/autopilot-launch.md`; finding what to change is
`references/autopilot-review.md`; spend that must stop now is workflow 6 in `SKILL.md`, then come
back; a one-off bid change on a keyword that is not enrolled is workflow 5.

## Required inputs

- The exact keyword or campaign and what should be different.
- For a new target: the user's own number for the app and country (it drives keywords and budgets). For a cap or a target of one keyword only: the user's own numbers and their currency (the account currency; nothing
  converted). The budget target follows the options of `references/autopilot-readiness.md`,
  `## Choosing the target` (`candidates`, once); the user's own number is always accepted; a named
  ROAS is converted and warned about as there. A keyword cap is only the user's number. Propose no
  margin, bid or budget.
- The user's explicit decision for any intervention that restarts the test.

## Decision table

Read the current state first (`keyword-autopilot list` or `get`, `budget-autopilot status` or
`fronts`). One row is one intervention; every write in it has its own yes.

| Situation | Smallest correct intervention | Side effects | Way back |
|---|---|---|---|
| Wrong target for the keywords or budgets of an app and country | `set-target` with the user's number and `--currency` as `candidates` shows: one target for both parts. Needs the budget part connected (`enrolled` in `budget-autopilot status`; else 404) | Keywords: from their next check, at most 15 % per check, the cap scales with it, no test restart, works in Preview. Budgets: from the next weekly review; moves no budget itself. 15 % or more makes that pair skip one review | `set-target` again, or `reset-target` |
| Different target for one keyword only, or a cap-only change | Unenroll, then enroll again with the user's numbers | Restarts the test: evidence and counters reset; a keyword that had proved itself loses that. The bid stays. Counts only when the app and country has no client target | Enroll again; restarts again |
| Return to the estimated target | `reset-target` | Keywords walk back to the target each was enrolled with, from their next check; budgets go to the estimate at the next weekly review (the same 15 % rule if the two are that far apart) | `set-target` again |
| Keyword the autopilot paused, user wants it back | Three steps, each its own yes, in order: unenroll; resume in Apple Ads (`keywords update --status ACTIVE`); enroll again | Restarts the test; spend runs again from the Apple bid. Resuming while enrolled leaves it paused in the autopilot and unmanaged; enrolling while still paused in Apple leaves it waiting, unmanaged, until the keyword is on | Pause by hand; unenroll if enrolled |
| Keyword the user paused by hand in Apple Ads | None if it should stay stopped. To manage it again: the same three steps | Resuming alone changes nothing in the autopilot | As above |
| Keyword frozen for review (`human_review`) | Check in Apple Ads that it exists, is active, has a valid bid; then unenroll, enroll | Restarts the test | Unenroll |
| Keyword should leave the autopilot | Unenroll | No Apple call: bid and status stay; a paused keyword stays paused; history stays, and the row stays, switched off; repeating is harmless | Enroll again; restarts the test |
| Campaign should leave the budget autopilot | Exclude it | Budget stays; applied changes not reverted; open unsent changes cancelled; the spend guard skips it | Include it; the next weekly run decides |
| Campaign excluded after an outside change | Leave it excluded, or include it | Nothing was reverted. Including does not manage it at once | Exclude again |
| Budget autopilot should stop writing for one app, or for all | `update --mode dry_run` with `--adam-id`, or `--all-apps` only if the user asked for all | Stops further writes for those apps and releases their campaign locks; restores nothing. Other apps keep their mode | The Live gate in `references/autopilot-launch.md` |
| Budget autopilot should leave one app alone, its campaigns neither giving nor receiving budget | `update --mode off` with `--adam-id` (`--all-apps` only if the user asked for all) | Stops further writes for that app and leaves its campaigns out of the weekly run; restores nothing; its targets and settings stay. Other apps keep their mode | `update --mode dry_run` for the app, or Live through the gate in `references/autopilot-launch.md` |
| Budget autopilot should be off | Disable it; if any app was Live and should not return to Live, first set those apps to `dry_run` | Same; restores nothing. Disabling keeps every app's mode: a later enable puts the apps stored as Live back to Live | Turn-on in `references/autopilot-launch.md` |

The budget target moves in steps of at most 15 %, because 15 % or more makes the pair skip one weekly
review. For a much larger move propose steps of at most 15 %, two to four weeks apart, and say why; if
the user insists on one big move, make it and say the pair skips one review. Warn about the gap to the
current cost as in `## Choosing the target`.

Keywords follow the same target, in steps of at most 15 % per check, so no manual stepping is needed.
Say plainly that `set-target` moves budgets at the next weekly review too: one target per app and
country for both parts. Without a client target a keyword keeps its enrollment target, and while one
exists the enrollment target there is not used. A different target for a single keyword, or a cap-only
change, still means unenroll and enroll again: it restarts the test and takes effect only when the
app and country has no client target.

## What each write does and when

- A keyword write acts on one keyword per call (`enroll`, `unenroll`), or on an ad group or campaign
  with `bulk-enroll` (read with `bulk-status`; no cancel). The keyword part acts at its next scheduled
  run (several times a day plus one daily run). Enrolling makes no Apple call and sets no starting
  bid; it continues from the Apple bid at that moment.
- Company limit: 50000 connected keywords by default. State the limit and free places before
  `bulk-enroll`: when not everything fits, the places go to the keywords with the highest 28-day
  spend, and a keyword taken off still takes a place when enrolled again. Raising the limit is done
  by Adapty per company; the user asks support for that and nothing else.
- `set-target` and `reset-target` are writes of one app and country each, for keywords and budgets;
  nothing is written to Apple Ads at once: keyword bids follow at each keyword's next check, budgets
  at the next weekly review.
- A bid above the cap is not cut at enrollment; it can be cut later while the keyword is tested, if
  taps cost more than the cap. A `working` or `provisional` keyword may be bid above the cap.
- Read the mode of the keyword's app first (`apps` in `asa keyword-autopilot status`). In Preview an
  enroll moves no real bid and a pause is only logged; in Live it can. The mode is per app and
  separate from the budget one: `update --mode dry_run|live|off` takes `--adam-id` (one app) or
  `--all-apps` (only when the user asked for all; over MCP the tool takes no app, so one app is the CLI or the dashboard).
  `--enable` / `--disable` turn the company part on or off, keep every app's mode and cannot be
  combined with `--mode`. One write, its own yes, read `apps` back. `--mode dry_run` stops further
  writes and restores nothing; Live follows the gate in `references/autopilot-launch.md`.
- `include` answers success even when nothing was excluded: read `fronts` first.
- Budget `update` sets two things, on or off (company) and the mode (per app). `--mode` alone keeps
  on or off, so on a company that is off it changes only the stored mode of the app. An app's `mode`
  in `apps` is the effective one and reads `dry_run` for any company that is off or while
  `live_available` is false: a stored Live is not visible then. Read `status` back after every
  `update` and check `enabled` and the `apps` you changed.
- Turning the budget autopilot off, or an app to Preview: its open changes not yet being sent are not
  sent. Switching an app to Preview restores nothing; bids and budgets the autopilot changed stay.
  Exclusions stay stored. Turning budgets off does not stop the keyword autopilot, nor the reverse.

## What is lost and never restored

- Test progress: enrolling again starts the test from the beginning; a keyword that had proved itself
  proves itself again, and its bid is not set to anything.
- Budgets the autopilot changed stay where they are, in every way back above.
- Campaigns or keywords the autopilot paused stay paused. It never resumes anything, and turning it
  off does not either; resuming is a separate manual action.
- Bids the autopilot changed stay after an unenroll.

## Managed objects and ordinary commands

Before any ordinary write on an enrolled keyword or a managed campaign, read `keyword-autopilot list`
or `budget-autopilot fronts`:

- A manual bid change is noticed at the next daily run and adopted as the starting point. For
  `working` and `provisional` keywords the autopilot then waits before moving the bid again; a keyword
  in `ramp` or `learning` keeps raising from the new bid, so a manual cut there can be undone. The old
  bid is not put back. Hand changes alternating with its cuts make either unreadable.
- A manual pause takes the keyword off the autopilot; resuming later does not put it back.
- A manual resume of a keyword the autopilot paused leaves it paused in the autopilot and unmanaged: nobody watches
  its spend.
- A manual budget or status change of a managed campaign while Live excludes it
  (`excluded.reason: external_change`); nothing is reverted. In Preview changes are not tracked.
  Exception: resuming a campaign the spend guard paused does not exclude it, and the pause can return.

**If the user wants manual control of an enrolled keyword or a managed campaign, do the autopilot
intervention first (unenroll or exclude) as its own yes, then the manual change as a separate one. If
they want it to stay managed, make no manual change.**

## Proposal

One row per entity, one write per confirmation (a multi-step intervention is shown whole, each step
confirmed on its own):

- keyword text and id, or campaign name and id; the autopilot's `status`, `enabled`, `paused_code` or
  the front's state;
- current target, cap, Apple bid (as last synced) and `apple_status`, or current budget; each amount
  with its currency;
- the proposed state and the reason, with evidence from the review;
- the expected effect and risk, including what restarts or stops;
- the way back and what it does not restore.

Never combine an autopilot change with a manual bid or budget change in one confirmation.

## Execute and verify

1. An explicit yes for exactly this entity and change. `--yes` only on a command you run yourself.
2. A fresh idempotency key per distinct write, one write per confirmation. Re-enrolling is unenroll
   then enroll; bringing back a paused keyword is unenroll, resume, enroll: each step has its own yes
   (an OK to all of them up front counts for each) and key, and the next starts only after the previous read back. After the resume, read
   `apple_status` in `keyword-autopilot list` (a synced copy, it can lag) and enroll only when it shows
   the keyword active; otherwise the enrollment waits as `awaiting_activation` and can stay there.
3. Use the right id: `enroll` takes the targeting keyword id from `asa keywords list`; `get`,
   `unenroll` and the feeds take the autopilot keyword id from `keyword-autopilot list`; `exclude` and
   `include` take the campaign id from `asa campaigns list`.
4. Read back and compare. After `set-target` or `reset-target`: `client_target_cpp` in `candidates`
   (once), in the account currency, or `null` after a reset; the budget stays until the next weekly
   review. After `set-target` also read `final_target_cpp` and `target_source: client` in
   `keyword-autopilot list` (after a reset, `target_source: enrollment`); `target_cpp` and `cap` there
   reach it step by step. After `bulk-enroll`: counts and skip reasons of `bulk-status`. After unenroll:
   `enabled: false`, `disabled_reason: unenrolled`. After enroll: `ramp`, target and cap in the
   account currency, an unchanged Apple bid (or `awaiting_activation`). After exclude: the front's
   `excluded` field. After include only an acknowledgement; absence from `fronts` is expected until the
   next weekly run. After `update`: `enabled` and the `apps` modes in `status`.
5. Report partial or failed writes by entity. Never rerun an ambiguous write with a new key.

## Output

The proposal before the write; after it, the read-back per entity: what changed, what did not, and
when the budget runs next. No performance promises, and no field names or state codes: say what
each one means (the keyword is off the autopilot, it is on in Apple Ads, the test starts over).

Example of the shape, not words to copy:

```text
Keyword "scanner app": the autopilot paused it because no auction runs at its cap (bid 0.85 USD, cap 0.85 USD, as of the last sync). Step 1 of 3, take it off the autopilot: nothing changes in Apple Ads, the bid and the pause stay. Steps 2 and 3, each confirmed separately: turn it on in Apple Ads, then put it back on the autopilot with a cap of <your number> USD. Without step 2 it waits, unmanaged, until the keyword is on. Effect: the test starts over; the bid is not changed when it goes back on. Risk: spend can rise toward the new cap. Way back: take it off again; nothing brings the old test back.
```

Do not: unenroll and enroll repeatedly to "reset" a keyword; enroll a keyword that is still enrolled
(409; unenroll first); resume an autopilot-paused keyword and leave it unenrolled; include a campaign
without saying the next weekly run decides from its current budget; exclude to "undo" a budget change
(exclude restores nothing); use the wrong id type for `enroll` or `unenroll`; move a budget target by
15 % or more without saying the pair skips a review, or promise it will move budgets at once; promise
that keyword targets jump at once (they move at most 15 % per check); unenroll and enroll to change a
keyword target where the app and country has a client target (it would not be used); `bulk-enroll` without naming the company limit and free places.
