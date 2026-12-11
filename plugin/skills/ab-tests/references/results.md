# What the A/B test numbers mean

Read this when you show results (`ab-tests metrics`). The leader and its reason come from the
section "Results and the leader" of `SKILL.md`: read it too, and say its first matching line with
its reason. Say each point once, where the user needs it.
The examples show the shape, not words to copy.

- **P2BB** is the chance, in percent, that the arm is the best by revenue per viewer. The arms of
  a test add up to 100.
- **P2BB empty (`null`) on every arm** means it is not computed: fewer than two arms have viewers
  (none at all, a lone arm, as in a period or filter where only one arm has rows, or an arm with no
  viewers next to one with viewers), an arm has more payers than viewers (purchases came in where
  no view was logged, so an arm can have purchases and no views), or the model gave no number. The
  p-value is empty too; revenue per 1,000 viewers and its range stay. P2BB 0 on one arm beside an
  arm above 0 is a real value.
- **P2BB 0 on every arm** means it is not computed too: an older API sends that instead of empty. A
  computed P2BB adds up to 100 over the arms, so it is never 0 on all of them.
- **The same P2BB on every arm with no purchase on any arm** means it is not computed.
- **P2BB of a period** (`metrics get`): for a paywall test a running total from the start of the
  window, so it holds on a day with no views and never equals the arm's P2BB; for a flow test only
  the value of that period. A period can have P2BB empty on its own. Neither is a trend and neither
  names a leader.
- **Revenue per 1,000 viewers** (`average_per_1000`) is revenue net of refunds per 1,000 unique
  viewers, so it is negative where refunds outweigh purchases (a period with refunds of earlier
  purchases).
- **The interval** is its 99 percent range (`low_boundary`, `average_per_1000`, `upper_boundary`),
  always in that order and always holding the mean. The 50-payer rule is per arm (a payer: revenue
  net of refunds of at least 0.01 USD): with 50 payers or more it is the model's range, stretched
  to the mean when the mean falls outside it; with fewer, 0, the mean and two times the mean (for a
  negative mean: two times the mean, the mean and 0); with no payers, the lower of 0 and the mean,
  the mean and the higher of the two (refunds only, a mean of -20: -20, -20 and 0), so 0, 0 and 0
  only when the revenue is 0 or there are no viewers. Under 50 payers say it is not modelled, not
  that the arm earns nothing. Another arm of the same test can have a full range.
  A paywall test in `metrics list` carries only the mean: no low and no high.
- **The p-value** is a number only for a flow test with exactly two arms. It is empty for a
  paywall test, for a flow test with three or more arms, and when it is not computed.
- **The type:** the user or you give `--type` (`paywall` or `flow`); take it from `ab-tests get`.
  A wrong type is refused with the test's own type.
- **Date types** of `metrics get`: `purchase_date` or `profile_install_date` (the dashboard's
  "Filter metrics by install date"). Views are counted by the view date with either.
- **Live tests** change between two reads: P2BB, interval and p-value move. Say the numbers are as
  of now.

An arm row, as a shape:

> Annual paywall: weight 50, revenue 1,240.00, chance of being the best (P2BB) 93 %, 99 % range
> 410 to 560 per 1,000 viewers.
> Monthly paywall: weight 50, revenue 980.00, chance of being the best 7 %, range 330 to 470.
> The dashboard highlights the Annual paywall. That is not a verdict: which arm wins?
