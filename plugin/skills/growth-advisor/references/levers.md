# Levers and hypotheses

How to turn what the numbers say into hypotheses: the order you look in, the rules for each
lever, the known hypothesis types, how to write the reasoning, and what a finished test rules out.
Impact ranges are never stated here. Take every range from `evidence.md`, or label the
hypothesis untested.

## The shape every hypothesis has

A hypothesis is complete only when it fills all of these. A known type (table below) fills most
of them for you; a hypothesis outside the table fills them itself.

| Field | What goes in it |
|---|---|
| Title | Four slots: [verb] [what, by its name in their data] [from → to] on [placement][, for whom]. SKILL.md, "What a hypothesis needs". Use the type's template when it has one. |
| Target | What it changes: a product, a plan length, a country, a paywall or a placement. |
| Why | One sentence about this app only: where, what you saw, how the change acts on it. See "Writing the why". |
| Pattern | 1-2 sentences on the market pattern or user behaviour behind it. Said when the user picks the hypothesis or asks why, not in the audit. |
| Rests on | The numbers it depends on, and where each came from: the CLI or the user. |
| Judged on | The one metric that decides the winner. |
| Rules out | What a win and what a loss take off the table (see "After a test"). |
| Expected | A range from `evidence.md`, or "untested". |
| How to run it | "I can build it" (a flow, A/B tested or shown on a placement; a new plan length, created and pushed to the stores, `pricing.md`, "Adding a plan length"; a trial or an offer, pushed to the store, "Pushing an offer to the store"), "I can set it up" (a segment, new or existing, and its audience on a placement, through `audiences`; the A/B test, through `ab-tests`, once `SKILL.md`, "From hypothesis to A/B test" finds everything it needs), or "you do it in the store or the dashboard", with the steps, only for what the CLI does not reach (ending an App Store introductory offer, a grace period). |

## Known hypothesis types

| Type | Title template | Judged on | After a win, rule out | After a loss, rule out | Saved as |
|---|---|---|---|---|---|
| Add a plan length | Add a [weekly/monthly/annual] plan next to [products] on [placement] | Purchase conversion and revenue per user | Removing that length | Adding that length | `adapty:new_duration`, paywall screen |
| Remove a plan length | Remove [product] from [paywall] on [placement] | Revenue per user | Adding that length back | Removing that length | `adapty:remove_duration`, paywall screen |
| Swap a plan length | Replace [product] with a [length] plan on [placement] | Purchase conversion and revenue per user | The reverse swap | This swap | `adapty:duration_swap`, paywall screen |
| Add a trial | Add a [N]-day trial to [product] on [placement] | Trial conversion and trial-to-paid together | Adding it again | Adding it on that product | `adapty:trial`, paywall screen |
| Move a trial | Move the [N]-day trial from [product] to [product] on [placement] | Trial conversion and trial-to-paid together | Every trial test on that paywall | This move | `adapty:trial_restructure`, paywall screen |
| Change trial length | Change the trial on [product] from [N] to [M] days on [placement] | Trial conversion and trial-to-paid together | This change | This change | `adapty:trial_length_change`, paywall screen |
| Follow-up offer | Show [offer] at [later moment], on its own placement, to users who closed [paywall] without buying | Revenue per user across the placement | This offer on that placement | This offer on that placement | `growth_advisor:follow_up_offer`, flow |
| Audience split | Show [paywall or change] instead of [current] on [placement], for [segment] | The change's own metric, in that segment | That change for that segment | That change for that segment | `adapty:audience_split`, audience |
| Win-back offer | Replace [current paywall] with a [offer] paywall on [placement], for [former subscribers / lapsed trials] | Revenue per user in that segment | This offer for that segment | This offer for that segment | `adapty:audience_split`, audience |
| Seasonal paywall | Show a [event] paywall instead of [current] on [placement] from [date] to [date] | Revenue in the window | — (re-run next season) | That design for that event | `growth_advisor:seasonal`, flow |
| New placement | Show [paywall] at [moment], on a new placement | Purchases from that placement, and total revenue | — | That moment | `growth_advisor:new_placement`, flow |
| Localization | Translate [paywall] into [language] on [placement], for [countries] | Revenue per user in that language's countries | That language on that paywall | That language on that paywall | `adapty:flow_design`, flow |
| Paywall design | [Verb] [element] on [paywall] from [now] to [new], on [placement]; the change from `paywall-teardown` | Purchase conversion; on a flow paywall, two rates that are never added: purchases per user who reached it, and trials per user who reached it | That change on that paywall | That change on that paywall | `adapty:flow_design`, paywall screen |
| Onboarding change | [Verb] [screen or step] in [flow] from [now] to [new]; the change from `onboarding-teardown` | Purchases (or trials) per user who entered the flow | That change on that flow | That change on that flow | `adapty:flow_design`, flow or its screen |
| Core price | Raise/Lower [plan] in [country] from [price] to [price] | Revenue per user | Moving it back | This move in this country | `adapty:price_change`, paywall screen |
| Country or tier price | Price [plan] in [countries] at [price] | Revenue per user in those countries | Moving it back there | This move there | `adapty:price_change`, paywall screen |
| Plan ladder | Move [plan] from [price] to [price] so annual is [N]× [plan] | Revenue per user | The reverse | This ladder | `adapty:price_change`, paywall screen |
| Commitment plan | Add a 12-month commitment option to [annual product] on [placement], for App Store users outside the US | Revenue per user | Removing it | Adding it there | `growth_advisor:commitment`, flow |

**Saved as** is the type and subject a hypothesis is saved with in the backlog ("The backlog" in SKILL.md). A
change to a legacy or custom paywall is not saved: Adapty keeps paywall hypotheses read only, so it stays in
the reply.
Judged on is saved as the expected metric: revenue per user `arpu`, purchase conversion `cr_to_purchase`, trial
conversion and trial-to-paid `cr_to_trial` with `cr_to_paid` in `metrics_impact`; a metric with no match goes
in the rationale.

When each price type applies, and how it is tested on a copy: `pricing.md`. Before an Add a trial
row, the first-use gate in "Trials" below.

A rule-out is keyed to its target. Adding a trial to annual and losing rules out a trial on
annual; it says nothing about a trial on monthly. A ruled-out idea is not deleted: say
it was tried recently, and it can come back after about a year or when the app's situation
changes.

## Where to look first

1. **Split revenue before reading it.** For any question about a drop or a trend, split revenue
   into new users and renewals first. New-user revenue down points to traffic, the funnel or the
   paywall. Renewal revenue down points to an older change hurting renewals, such as a cohort that
   stopped renewing after a plan or offer change. Never diagnose from total revenue alone.
2. **Read the steps** (next section) before you rank anything.
3. **Conversion against revenue per user.** Use install → paid and revenue per install (see
   `diagnosis.md`). Compare the app against its own past, and against `market.md` only where the
   measure is the same (paywall view → paid, trial → paid, plan mix; never install → paid against
   a paywall conversion):
   - conversion fine, revenue per user low → plan structure: push buyers toward the leading length;
     and the price, placed against the market (`pricing.md`)
   - conversion low, revenue per user low → plan structure and the paywall itself
   - both fine → localization, plan mix and placements
4. **Context that changes the answer.**
   - How many products the paywall sells. One and two-or-more call for different first moves.
   - What was tested before and what came out: read it (`diagnosis.md`, "Past tests"), and ask
     only about what it leaves open. A recent loss is off the table.
   - App size. Under about 200 purchases in two weeks, a test takes weeks to settle: recommend
     fewer, bolder changes, and say a small tweak will not reach a clear result.
5. **Priority.** The offer before the look: localization, trials and plan structure win more
   often than visual changes (`market.md`, Testing). Then the paywall design, then small tweaks.
   One test per audience at a time, 2-4 weeks each.
6. **Main market.** If one market holds 50% or more of revenue, or 40% or more and five times the
   next country's, treat it as the main market for the whole audit.

## The step that loses users

Read the conversions step by step (`diagnosis.md`, reads 9 and 10) before you rank anything. Two
weak steps are not paywall tests:

| Weakest step | What to propose |
|---|---|
| Paid → 2nd period and later | Plan structure: push buyers toward the longer plan |
| Billing issue → paid | No test: grace period and billing retry in the dashboard, as dashboard steps |

**Split before you blame a step.** A weak step in one store, country or channel is that segment's
problem. Run the step by `store` and `attribution_channel` first; a channel that converts far worse
is traffic for its own part, which `adapty-attribution` owns. Before calling the rest traffic too,
check the step inside traffic that held (`diagnosis.md`, "It's the traffic").

**In an onboarding flow,** the step that loses users is read from the flow's funnel
(`diagnosis.md`, "Reading a flow"), not from the purchases per screen. It fills the Onboarding
change hypothesis:

- **Why:** the screen by its title, the users it loses and its share of the users who entered,
  from the period named, and how the change acts on that.
- **Dollars,** when the lever has no range: the users lost at the step in a month times the
  first-purchase revenue per user who reached the paywall (the paywall step's `revenue` over its
  `reached`; the funnel's revenue has no renewals). Say it is the first-purchase money the step
  puts at stake, not lifetime value and not a forecast. A flow with no paywall has no such
  revenue: say the dollars are unknown. Never size it from a completion rate.
- **Design:** the funnel names the screen; what to change on it comes from `onboarding-teardown`
  on the render of that screen (`diagnosis.md`, "Reading a flow").
- **Expected:** `onboarding-evidence.md` for an onboarding or flow lever, `evidence.md` for the
  rest; a lever in neither is untested. The levers this skill names (the paywall earlier or later
  in the flow, sign-up later, a permission prompt after the value screens) are in the untested
  table of `onboarding-evidence.md`.
- **Judged on** purchases (or trials) per user who entered the flow. Reach of the next screen or
  finishing the flow is never the main metric, only a guardrail with trial-to-paid, refunds and
  D30 retention; a win in trial starts alone is not a win. A flow with no paywall of its own: the
  purchases per entered user at the app's later paywall or placement, when they can be counted
  for those users; when none can, say the test cannot be judged yet.

## Which placement to test first

A placement runs one A/B test per audience at a time. Two tests on one placement run side by side
only on different audiences; an audience added above a running test's audience takes those users
out of it mid-test, and a crossplacement test cannot start while those placements run regular
tests. So for the users one test reaches, the order of placements is the order of tests. For each
active placement with about 200 purchases in two weeks or more (smaller ones cannot settle a test;
say so), read its view → paid and its views (`diagnosis.md`, read 13):

1. **Set a target.** The paywall view → paid median for the app's main region in `market.md`, for
   an onboarding placement. A later placement converts about a quarter as well as onboarding in
   the report (0.23% against 0.85% per view), so its target is a quarter of that median. Use the
   placement's own rate over the same months a year earlier instead when it was higher.
2. **Count what the gap costs.** Missed purchases = views × (target − rate). A placement at or
   above its target costs nothing; leave it for later.
3. **Test the placement that misses the most purchases first.** Say the ranking in one line: "The onboarding paywall misses about 400 purchases
   a month against the market; the settings paywall about 30."

The targets are rough: the report covers the App Store only and counts purchases within 30 days of
a view. Filter the reads to `store=app_store` and to the median's region (a US median against the
app's US numbers) when you compare, and call the target "the market median", never the user's goal.

## Plan structure

- The core lengths are weekly, monthly and annual. Weekly plus annual is the most common pair.
- **One product on the paywall:** add a second length first; nothing can be optimised without a
  comparison. Then a trial if the category uses one.
- **Before anything that moves buyers toward annual** (adding it, preselecting it, an annual
  follow-up offer, a commitment plan): set what annual buyers actually pay in their first year
  (first-payment revenue, `renewal_period=1`, ÷ new subscriptions for the annual product, offers
  included) against the leading short
  plan's LTV at day 365 (read 12; at the furthest day both reached when it has not, and say so).
  When the short plan earns as much or more, suggest no annual push and say why in one sentence.
  When it cannot be computed, the Why names that risk.
- **Two or more products:** find the leading length (by LTV from `analytics ltv`, otherwise by
  revenue share) and push purchases toward it: the trial on it, preselected, a badge. It is
  often weekly, not annual; the evidence library leans annual-first, so check the app's own
  numbers before carrying a library win over.
- **Four or more products:** simplify to three before anything else.
- **Removing a length** is a candidate only when it earns under 30% of the paywall's revenue,
  and is judged on revenue per user: cutting plans has lost on revenue in `evidence.md`.
- "Remove X and add Y" is one swap test, not two.
- Never propose a 2-, 3- or 6-month plan; nothing here can justify one.
- **A lifetime option next to annual** is a candidate only on a sign that buyers resist renewing:
  the user asks for it; annual's first renewal is graded weak against its row in `market.md`,
  Renewals; or reviews or the user ask for a one-time purchase or complain about paying on a
  subscription. Name that sign in the Why. Never
  for an app that pays to serve each user for as long as they use it (live market data, AI
  generation, cloud storage, licensed content): a lifetime buyer keeps costing money. Without a
  sign it is not suggested, not even as a growth bet.

## Trials

- End state: at most one product carries a trial.
- **When the paid value arrives whole on first use** (a one-shot result such as a report or a
  generated pack, an instant unlock), a trial lets people take it and cancel: adding a trial is
  not ranked first; a paid intro offer or the direct purchase is.
- The trial goes on the leading length. With no clear leader, it goes on the length whose row in
  `market.md`, Trial or direct, is highest; with no row, on the longest.
- **The Why of a trial hypothesis names that length's row** (`market.md`, Trial or direct), in its
  words. A row under 1 on the length the trial goes on is the risk, said in the Why: there, direct
  buyers were worth more after a year.
- A trial that exists is changed (its length) or moved (to another length): a push only adds an
  offer, so the change is a new product or, on Google Play, a new offer ID. Removing a trial
  outright is a test only where trial-to-paid is very low; see `evidence.md`.
- **Before suggesting a trial's removal, list what on the screen is about the trial,** from the
  render or screenshot: a timeline of the trial days, "how your free trial works", a reminder
  promise, a "Start free trial" button, trial wording in the title. Any one of them means the
  screen is built around the trial, and without it the screen says things that are no longer
  true: the change is not one change, so it is not suggested on that paywall, whatever the
  trial-to-paid. With none of them, the Why names that the screen does not depend on the trial.
  With no render or screenshot, ask for one first.
- Testing a trial on two different lengths is two tests run one after the other.

## Placements and flows

These are the hypotheses this skill can build: a flow, put in front of users by an A/B test (`SKILL.md`, "From hypothesis to A/B test"), a new placement, or a change to an existing one (`SKILL.md`, "Changing a live placement").

- **A healthy set is about two placements:** the onboarding paywall (push the leading length) and an
  in-app paywall at a value moment (a limit hit, a locked feature, settings).
- **Only one placement** is itself an opportunity. A large share of revenue outside onboarding
  (chart 8 in `diagnosis.md`) calls for a dedicated paywall at that moment.
- **Follow-up offer:** a discount for users who closed the onboarding paywall without buying, on
  its own placement the app shows at a later moment (the next app open, a limit hit). It is a
  growth bet only ("When nothing stands out"), never a weak part: its absence is not a finding, and
  it is sized on the onboarding placement's first payments, never on the users who closed it. **The close
  button always closes:** Apple rejects a close that opens another offer, a second screen or a
  sheet (App Store 5.6), so never propose that shape, and an offer live in it is a fix to move,
  not a hypothesis to drop. `evidence.md` measured the offer right after the close, so the later
  one's Expected is untested; after the main in-app paywall it loses (`evidence.md`, across the
  flow).
- **Before any win-back plan, say who leaves, with numbers** (the "Winning back users who left"
  reads in `diagnosis.md`): how many endings are users cancelling and how many are billing
  issues, and how many trials end without paying. Billing issues come back through grace period
  and payment retries, with no discount: name that share first. When two reads disagree on billing
  issues (endings by reason against the billing-issue chart), give both numbers and say they
  disagree; do not pick one. Then aim the offer at the group worth the most. Reading it is not
  enough: the first fact after the bold answer is that split, with counts ("of 11,500
  subscriptions that ended since April, 84% were switched off by the user and 13% failed to
  pay", the shape, not the numbers), and each group the plan names carries its size.
- **Win-back offer:** former subscribers (paid before, no active subscription now), or users whose
  trial ended without paying (subscription state "trial cancelled"), get their own
  audience on an in-app placement with a discounted paywall; everyone else keeps the current one.
  When the user did not ask for win-back, it is a candidate only when the scorecard grades renewals
  weak, or renewals carry a fall in revenue, and no placement has an audience for former
  subscribers. Most endings being users switching off renewal is the norm, not a signal (read 6 in
  `diagnosis.md`). Until a segment for former subscribers exists it cannot be sized: it comes after
  every sized hypothesis, as one Next step (create the segment, then size it), never a hypothesis
  block. When renewals are not weak, it gets one line at most. Offers keep far more revenue on returning
  subscribers than on new users (`market.md`, Discounts), which is why the offer must not reach
  new users. It needs a segment, created through `audiences`: subscription state "subscription
  cancelled" is the direct signal, and total revenue above 0 keeps out anyone who never paid. It
  also needs the discount in the store, which you push there ("Pushing an offer to the store").
  `evidence.md` has no win-back test: Expected is untested. The size of the discount and the
  discounted price are the user's: never name one, not even as an example ("annual for $29.99",
  "40% off"); ask. An existing product counts as a win-back product only when it has no trial and
  its name says it is the discounted one, or when `product-offers list` shows it a `win_back` offer. Its Time comes from how many of the target group
  come back a month at today's rate, never from a count of shows.
- **Escalating discounts** over days after a close are a growth-team estimate with no A/B
  evidence here: label them untested.
- **A separate in-app paywall:** simpler than the onboarding one, fewer plans, shown at value
  moments.
- **Seasonal paywall:** a real event with a real deadline. A countdown is fine here because the
  deadline is real; on a standing paywall it is fake urgency and raises refunds.
- **Paywall after a short goal quiz,** and **a free taste of the product before the paywall**
  (for games and creative tools): onboarding changes, routed to `onboarding-teardown`.

## Already tried, already live, or standard

Before ranking, drop any hypothesis that:

- matches what is live now (a trial already on that plan, a follow-up offer already on its own placement, a
  placement that already exists). A default plan counts as live when any paywall that sold on
  that placement in the last full month has it: check every paywall's name and plans, not the
  top ones. When some paywalls have it and others not, say "N of your paywalls there already
  preselect X" and drop the hypothesis, or turn it into comparing those paywalls' numbers. An
  audience counts as live when the placement already has a segment for that group with its own
  paywall or flow (former subscribers on a discount paywall, a country on its own screen), and a
  change a selling paywall's name names (a badge, an offer, a default) counts as live: read both
  in `reads.py placement` before suggesting it;
- repeats a past test with a result (`diagnosis.md`, "Past tests"), whichever way it went, unless
  its loss failed the check in "After a test";
- repeats a past promo without a reason it would go differently this time. A discounted or
  promo product that sold on that placement in the window is a past promo: never write that no
  discount was tried there; read the placement's purchases by product before saying so.

A hypothesis that is sensible but standard (what most paywalls already do, `market.md`, How
paywalls look) stays only when the app does not do it yet, labelled as the standard move, and an
untried bet with a similar stake ranks above it. At a similar stake, a kind of change the data shows
no sign of also ranks above one more test of a kind it keeps running (`diagnosis.md`, What the
app already tried).

A discount or promo the app runs all the time (an onboarding offer, a win-back paywall, an
always-on LTO) is not a reason to suggest more of it. The bet is a holdout: part of the same users
kept from it, judged by revenue per user, with the dollars the discount gives up a month as the
stake. It questions money they already spend, which a dashboard never shows them.

## When nothing stands out

When no split shows one group carrying a gap and no step of the funnel is clearly weak, say so in
the sentence after the bold answer ("nothing is broken; these are bets"). Then suggest growth bets, still ranked by
purchases at stake: a lever the app has not touched (a placement at a value moment, a plan length it does not sell, a follow-up offer), a strong part copied to a group that lacks
it ("Build on what works"), something rare in the market with evidence
behind it (`market.md`, How paywalls look; `evidence.md`), a bet aimed at a segment, and at least
one bolder change sized to their traffic. Never fill the list with standard moves the app already
makes.

## Build on what works

A strong part of the scorecard (`SKILL.md`, step 4) is a source of hypotheses too: when the app
set something up differently where it is strong, the hypothesis copies that setup to a similar
group that does not have it yet. A part becomes a hypothesis only when all three hold:

1. **It beats its comparison on real volume:** the market median or the rest of the app, by a
   third or more, on at least about 20 purchases or trials (`diagnosis.md`, "Small numbers are
   noise").
2. **A read shows what the app does differently there:** its own paywall, flow or audience, a
   translated paywall, another plan or trial, a placement at another moment. When the strong group
   gets the same setup as everyone, its users are the reason, not the setup: say so in one line
   and suggest nothing.
3. **There is a group to copy it to** that lacks the setup and resembles the strong one: a country
   with the same language or a neighboring market, the other store, a similar moment in the app.

## Segments

A segment is not a lever of its own: any hypothesis above can be aimed at one group of users
instead of everyone at a placement. Each audience on a placement can then be A/B tested on its
own, through `ab-tests` once the segment exists ([A/B test on an audience](https://adapty.io/docs/add-audience-paywall-ab-test.md)).

**Look for a target on every hypothesis, unprompted.** A hypothesis is aimed at a segment when
all four hold:

1. **A split shows the group behaving differently** on the metric that judges the change
   (`diagnosis.md`, "Follow the signal down" and "From a split to a segment").
2. **A segment field can describe it** (the `audiences` field list). A group that only an
   onboarding answer describes cannot be targeted until the app saves that answer as a custom
   attribute; that is `adapty-integration`'s change, so say so instead of suggesting the segment.
3. **It is big enough to test:** about 200 purchases per variant inside the group, in under
   about three months.
4. **There is a reason the rest should not get it:** it would hurt them (a discount reaching new
   users), it cannot apply to them (a feature only in newer app versions), or only this group's
   numbers show the problem. Without such a reason, suggest the change for everyone.

**Rank it with everything else, by expected gain only.** For every hypothesis, targeted or not,
count what is at stake in purchases a month: for a placement, its missed purchases ("Which
placement to test first"); for a group, its volume × its gap to the rest ("1,260 trials a month
paying at 13% against 33%: about 250 purchases a month"). Order by that number. An evidence range
narrows how much of it a test is likely to win; an untested hypothesis is uncertain, not worth
zero, so it is not ranked below a well-tested one with a smaller stake. Being targeted earns no
place in the order either way. Say the numbers behind the order in one line.

**A targeted hypothesis does not replace the diagnosis.** When the group is a channel or a
campaign, the reply still says it is traffic and offers the campaign side (`adapty-attribution`);
the hypothesis is what the app can change for those users meanwhile. The Why line names the group and its
number; the Who line names the segment and its filters in words ("a segment: subscription state
is cancelled"), and that `audiences` creates it.

Shapes that come up (the field in brackets):

| Hypothesis | Aimed at |
|---|---|
| Win-back offer | Former subscribers (`subscription_state`, `total_revenue_usd`) |
| Add a plan length | A main market whose plan mix differs from the rest (`store_country`) |
| Add, move or drop a trial | A channel or campaign whose trial → paid is far lower (`channel`, `campaign`) |
| Paywall design | A channel whose ad promises something the paywall does not say (`campaign`, `creative`) |
| New placement or paywall | A feature that exists only from one app version on (`app_version`) |
| Localization | Usually no segment: a flow's locales already follow the device language |

A segment's evidence is the same entry in `evidence.md` as the change itself; the library has
almost no tests split by audience, so say when a range was measured on all users.

## By store

One placement serves both stores, and the stores set up trials and discounts differently. A
hypothesis says which store it is for and how it is built there, and gives steps only for the
stores the app sells on (revenue by `store`, or `products list`). Sources: [Offers in App
Store](https://adapty.io/docs/app-store-offers.md), [Offers in Google
Play](https://adapty.io/docs/google-play-offers.md), [Add offers to
Adapty](https://adapty.io/docs/create-offer.md).

| Change | App Store | Google Play |
|---|---|---|
| Add a plan length | A new subscription in the existing group, created and pushed from Adapty (`pricing.md`, "Adding a plan length"); a lifetime plan is a non-consumable in-app purchase | A new base plan on the existing subscription, pushed from Adapty; a lifetime plan is a one-time product |
| Add, change or remove a trial | An introductory offer on the product, pushed from Adapty (a push adds one, never changes or removes one). It reaches every eligible buyer of that product, so a test needs a second product with or without it | An offer on the product's base plan with a free phase (at least 3 days), pushed from Adapty; the test is a paywall that sells the product with the offer against one without |
| A discount for former subscribers | A win-back offer on the existing product, pushed from Adapty. Only churned users are eligible, and Apple also shows it to them outside the app, so the test's control arm gets it too; no new product | An offer on the base plan with `developer_determined` eligibility, pushed from Adapty, shown only to the win-back audience |
| A discount for new buyers (a follow-up offer) | An introductory offer (an intro price) on a second product, pushed from Adapty: it reaches every eligible new buyer of that product. A promotional offer reaches only current and former subscribers, never someone who has not subscribed | An offer on the base plan, pushed from Adapty |

- **An offer is yours to push** ("Pushing an offer to the store"), an App Store introductory offer
  too; that one applies on its own, with no paywall or flow picking it.
- **A paywall's products and offers lock** once it has sales or is over 30 days old: a test
  needs a copy of the paywall. A flow can change them at any time.
- **Billing failures differ by store.** When one store has a much larger share of billing-issue
  endings (read 6 in `diagnosis.md`), that is a fix in that store's settings, not a paywall test:
  a longer [grace period](https://adapty.io/docs/grace-period.md) (App Store 3, 16 or 28 days, 3
  or 6 for weekly plans; Google Play set per base plan), given as dashboard steps. Name the money each
  store already recovers after a billing issue or a grace period (read 6): the change adds to
  it, so never give that amount as its gain.

## Pushing an offer to the store

`product-offers push` creates an offer in the user's store account and adds it to the product in
Adapty, in one command: an App Store promotional or win-back offer, or a Google Play offer on the
product's base plan (a Google Play trial is one, with a free phase), or an App Store introductory
offer (`introductory`: a free trial or an intro price). One push is one store; a promotional
offer for both stores is two pushes, the second with the `offer_id` of the Adapty offer the first
wrote. A win-back offer takes no Google Play side, and an introductory one takes no `offer_id`.
A push needs the store connection, on the App Store the App Store Connect API key (`pricing.md`,
"Reading the app's prices"). A preview refused with `missing_store_credentials` or
`app_store_connect_unauthorized` means that connection is missing or its key is wrong: the user
sets it up ([App Store](https://adapty.io/docs/app-store-connection-configuration.md),
[Google Play](https://adapty.io/docs/google-play-store-connection-configuration.md)) and you
preview again, or the user creates the offer in the store and you add it as below.

When `$ADAPTY product-offers push --help` reports no such command, try
`npx --yes adapty@beta product-offers push --help` once, and use that form for the preview and the
push if it works. With neither, the user creates the offer in the store, and you add it on their
yes once they give its store offer ID:

```bash
$ADAPTY product-offers create --app <APP_ID> --product <PRODUCT_ID> --title "<OFFER_TITLE>" \
  --type <promotional|win_back> --ios-offer-id "<STORE_OFFER_ID>"
```

A Google Play offer is `promotional` with only `--android-offer-id`, and `win_back` takes only
`--ios-offer-id`. The same command adds an offer the user already made in the store. An App Store
introductory offer is never added: without the push the user makes it in App Store Connect, and it
applies on its own.

1. **Read first:** `$ADAPTY product-offers list --app <APP_ID> --product <PRODUCT_ID> --json`
   (an offer the product already has for this store is used, not made again; its `id` is the
   `offer_id` for the second store) and `$ADAPTY product-prices list --product <PRODUCT_ID> --app
   <APP_ID> --json` for the regions the product sells in, with each currency and price.
2. **Plan it with the user:** the store offer ID and, on the App Store, the reference name (you
   propose both; the user approves them: the store offer ID cannot change later; a Google Play
   one is lowercase letters, digits and hyphens; the reference name is one no other offer of the
   app has used, a deleted one included, because Apple keeps it reserved; an introductory offer
   has neither), the title in Adapty, the terms, the regions and the price in each. The discount
   is the user's: never name one. Nothing is converted or rounded: an App Store
   price must be one of Apple's price points in that region, and below the subscription price for
   the periods it pays for; a Google Play offer takes a share off the base plan price or a price
   in the base plan's currency of each region. When `product-prices list` has no price for a
   region, ask the user for that region's price or leave the region out.
   On the App Store, the discount or target price the user gave becomes price points in one read,
   which writes nothing:

   ```bash
   $ADAPTY product-offers price-points --app <APP_ID> --product <PRODUCT_ID> --relative-price 0.5 --json
   ```

   `--relative-price` is the share the offer costs (0.5 for half price, 0.7 for 30% off) and, with
   no `--region`, prices every region where the subscription has a price; `--region <CODE>`
   (repeated) keeps only the regions the user named; `--price <TARGET>` with `--region` is a
   target price in that region's App Store currency instead of a share; `--billing-plan monthly`
   takes the prices of the monthly plan. Over MCP it is `product_offers_price_points`. Each region
   gets the highest price point at or below its target (`price`) and the lowest one above it
   (`next_price`), and the answer's `rows` are request rows as they are: put them in the request.
   Run the read once, with its output saved to a file in the temporary directory, and take the
   rows, the prices and any exit code from that file, never from the same read run again. Only a
   424 `app_store_read_error` (Apple's read ran out of time and nothing was read) is run once more.
   A region error (`no_price_point_at_or_below`: the target is below the region's lowest price
   point) has no row, and the CLI then exits 4 after printing the whole answer; that region's
   `next_price` is its lowest price point: the user picks it, gives another price, or leaves the
   region out. The read is the price
   point search: never pick or round a price point yourself, never price a region with previews.
   If `$ADAPTY product-offers price-points --help` does not describe it, try one
   `npx --yes adapty@beta product-offers price-points --help` and use that form if it works; if it
   does not either, show each region's exact result instead, such as 4.995 for half of 9.99, and ask the user for the price there.
3. **Write the request** in the temporary directory: the file holds only the request body,
   `offer_type` in it; the app, the product and the store go only in the command's required
   `--app`, `--product` and `--store`, and there is no `--type`. A key the request does not take,
   at any depth, is a request validation error, in the file and in the MCP tool's parameters
   alike. Its shape (the form, not values to copy):

   ```json
   {"offer_type": "promotional", "store_offer_id": "<STORE_OFFER_ID>", "title": "<OFFER_TITLE>",
    "reference_name": "<APP_STORE_REFERENCE_NAME>",
    "app_store": {"offer_mode": "pay_as_you_go", "duration": "one_month", "number_of_periods": 3},
    "rows": [{"region_code": "US", "app_store_currency": "USD", "app_store_price": <PRICE>}]}
   ```

   `offer_mode` is `free_trial`, `pay_as_you_go` or `pay_up_front`; `duration` is one period
   (`three_days` to `one_year`), the whole offer for `pay_up_front`. A win-back offer adds
   `app_store.win_back` with `paid_subscription_duration_in_months`,
   `time_since_last_subscribed_in_months` (`minimum` and `maximum`: `minimum` below `maximum`,
   and `maximum` from 2 to 24, or Apple refuses the push), an optional
   `wait_between_offers_in_months`, `priority` (`high` or `normal`), `start_date` and an optional
   `end_date` (`YYYY-MM-DD`), the first day on which the offer is no longer available. A Google
   Play request is `offer_type` `promotional`, with no `reference_name` and no `app_store`; it has
   `play_store` with `phases` (each `type` `free`, `price` or `relative_discount`, an ISO
   `duration` such as `P1M`, and `recurrence_count`; a `relative_discount` phase also has
   `relative_discount`, 0.5 is 50% off), `eligibility` (`new_customer`, `upgrade` or
   `developer_determined`) and optional `tags` (a list of offer tags). A `price` phase takes the
   `play_store_currency` and `play_store_price` of each row. A free offer's rows carry no price;
   each row is a region the offer is in. A row holds only the price and currency of the pushed
   store, in the shape above (`product-prices list` rows have other keys and are not rows of the
   request): a row taken from the `data.rows` of a `product-prices set` preview drops the other
   store's price and currency first (one given as `null` counts as absent), or the preview
   refuses it with `terms_of_the_other_store`. An introductory request has only `offer_type` `introductory`, `title`, `app_store`
   (`offer_mode`, `duration`, `number_of_periods`, no `win_back`) and `rows`: no store offer ID,
   no reference name, no `offer_id`. A free trial with no `rows` goes to every territory where the
   subscription has a price on the offer's billing plan; a paid one needs a priced row for each
   region. It starts on the day of the push, with no end date.

   An App Store offer of any type is for one billing plan, fixed when the store creates it. With
   no `app_store.billing_plan_type` (or `null`, the default) it is for the plan paid up front;
   `"billing_plan_type": "monthly"` makes it an offer of the yearly subscription's monthly plan
   with a 12-month commitment. Any other value (such as `upfront` or `MONTHLY`) is a request
   validation error. The user sets the monthly plan up in App Store Connect first; the push does
   not. Apple never sells it in the United States or Singapore, and a row in a region where the
   monthly plan is not sold is `billing_plan_not_available`: leave that region out (with no
   region, the subscription has no monthly plan yet: the user sets it up first). An offer ID that
   Adapty already links under the other plan is `store_offer_linked_under_other_billing_plan`:
   plan a new store offer ID. With `offer_id`, `store_offer_billing_plan_in_use` means a paywall
   or flow sells that Adapty offer under the other plan (or, for a `monthly` push, holds it as a
   fallback offer): push without `offer_id`.
4. **Preview it:**

   ```bash
   $ADAPTY product-offers push --app <APP_ID> --product <PRODUCT_ID> --store <app_store|play_store> --file <FILE> --dry-run
   ```

   Run it once, with its output saved to a file, and read that file for the prices and errors you
   show; the same preview run again only to see its output is a second preview.
   Over MCP the preview is `product_offers_push` with `dry_run: true`, the request's keys and the
   app, product and store as parameters; the push in step 6 is the same call with `dry_run: false`,
   which previews again and stops on any error. Errors push nothing (the CLI exits 4; over MCP the
   answer is `pushed` false with `reason` `preview_errors`); each names its region and code,
   such as `price_is_not_a_price_point`: fix the rows with the user and preview again, never work
   around an error. On `price_is_not_a_price_point`, put that region's row of the price point read
   in the request, or ask the user for its price or leave the region out. Never search for a price
   point with repeated previews: each preview reads Apple's price points, and Apple then refuses
   requests (429). Never send the user to App Store Connect to read prices or to create the offer
   there instead. A store offer listed with `same_terms` yes is skipped by the push. On the
   App Store a territory keeps one introductory offer at a time for each billing plan (one of the
   other plan is no overlap): any other one of the same plan there that has not ended (only one with the same terms and no end date is equal, and skipped) is
   `introductory_offer_overlap`; the user ends it in App Store Connect or leaves that
   region out.
5. **Ask,** with the previewed prices (the shape, not words to copy):

   > I'll create the promotional offer **Spring** (`spring_promo`) on **Annual** in the App Store,
   > in 175 regions: <PRICE> a month for 3 months in the US, <PRICE> in Germany, … Each price is
   > Apple's highest price point at or below half price; any region can take the next one up
   > instead. Buyers can get it once a paywall or flow shows it. Shall I go ahead?

   Prices from the price point read are the user's to approve in this ask, as the sample says; the
   next one up is that region's `next_price`. A price the user changes goes into the request, and
   the request is previewed again before the push.

   A Google Play offer is active as soon as it is created, and an active one cannot be deleted,
   only deactivated: say so in the ask. An introductory offer reaches every eligible new buyer of
   the product's billing plan from that day (of the monthly plan only where a paywall or flow
   sells that plan), with no paywall or flow picking it: say so too. An App Store win-back offer
   also reaches every eligible former subscriber from its start date with no paywall or flow
   picking it (Apple shows it in Manage Subscriptions and, from iOS 18, in a sheet over the app),
   so a test's control arm gets it too: say so.
6. **On a yes:** the same command without `--dry-run` and with `--yes`. The user's yes is the
   confirmation: without `--yes` the CLI stops with exit 6 and pushes nothing. Never repeat a push
   whose answer was lost: read `product-offers list` and preview again first.
7. **Check the result:** `store_result` counts `created`, `skipped` and `failed` (App Store
   territories; a Google Play offer counts as one). `failed` above 0 exits 4 with each failure's
   region and code: report each. `offer` null means the store took nothing and Adapty has no
   offer, except after a `deadline_exceeded` or `store_timeout` row (an introductory territory, a
   Google Play activate, or a create that reached its timeout): the store may have the offer. The
   same two codes also come as a 424 refusal with nothing written (a read, or a write that cannot
   start). Both forms come from any push (introductory, promotional, win-back or Google Play) that
   ran out of time. In both cases run the same push again on the same yes, with the same store
   offer ID and reference name, never new ones: it skips an equal offer, activates a Google Play
   draft and creates only what is missing. After a failed Google Play push, preview again: an
   offer listed with `same_terms` yes and `state` `DRAFT` was created but not activated, and the
   same push on the same yes activates it. Repeat on no other failure. Then `product-offers list`
   shows the offer on the product.

A promotional or Google Play offer reaches buyers only once a paywall or flow picks it for that product (a win-back offer also without one, as step 5 says): a flow copy
through `flow-generator`, a paywall copy in the dashboard. An offer of the monthly plan applies only
where the paywall or flow puts it on the product's monthly plan row, never on the upfront one. An App Store trial is never picked:
with no promotional offer on the card, iPhone buyers get the product's introductory offer, and a
Google Play trial on the same card does not take it away.

## Adapty features

Some weak parts are moved by an Adapty feature, not an A/B test. A feature is named only when its
trigger holds in the reads; with no trigger it is not mentioned, not even as "also consider". For
the "Trial still active" event, the CLI cannot see whether it is on, so it is a "You:" Next step
that asks the user to check and names the number that fired it ("paid trials pay at 12% against
27% organic"). Retention Messaging and Refund Saver are read first (below). At most one per
reply, in the free Next step, after a breakage fix and before the one question (which then joins
the first item); when two fire, the higher row in the table below.

| Feature | Trigger | Not when | Link |
|---|---|---|---|
| The "Trial still active" event sent through the attribution integration (AppsFlyer, Adjust, Branch, Singular, Firebase), so ad networks optimise for users who keep the trial; with Meta or TikTok through Adapty Attribution, Qualified trial instead, never both for one network | `reads.py audit` prints `FEATURE GATE: trial still active` | the app has no attribution integration (the user says so) | [events](https://adapty.io/docs/events), [Qualified trial](https://adapty.io/docs/ua-facebook) |
| Retention Messaging: a message on Apple's cancel screen | the App Store is the store that earns, voluntary cancellation leads the endings (read 6), and the scorecard grades renewals weak | the money comes from Google Play | [Retention Messaging](https://adapty.io/docs/retention-messaging) |
| Refund Saver | the scorecard grades refunds weak (`market.md`, Refunds), a refund day stands far above the usual, or the user asks about refunds or Refund Saver; also when its read shows it on here with money saved and the account has other apps | the app sells only on the web | [Refund Saver](https://adapty.io/docs/refund-saver) |

**Retention Messaging is read before its step,** when its row wins the slot. Read the setup status
and the production messages with their numbers, and nothing else (no `realtime-url get`):

```bash
$ADAPTY retention-messaging setup-status --app <APP_ID> --json
$ADAPTY retention-messaging messages list --app <APP_ID> --mode production --json
```

- **With the CLI,** first probe both with `--help`; if either reports no such command after one
  `npx --yes adapty@beta … --help` try, write the "You:" step to check it in the dashboard, as for
  the trial event.
- **Over MCP** (`retention_messaging_setup_status`, `retention_messaging_messages_list`): a tool
  missing from your list, the "You:" step. Neither read needs a yes on either path.

The step names what the reads show and offers the next step as an outcome, then invokes
`retention-messaging` on the user's yes: not set up (no keys, no Apple approval, or production not pointing at Adapty: name
which; an environment with a `probe_error` is instead a key Apple rejects (`key_rejected`), no
Apple access (`no_access`), or a failed Apple check to read again later, named for that
environment), no message in production (`meta.exists` false), or the messages' numbers (the save rate and
saved revenue of the live ones, said the way the dashboard does). The item follows `SKILL.md`,
"How you write a reply". Example of the shape, not words to copy:

> Me: on your yes, I set up a message on Apple's cancel screen: voluntary cancellations lead your
> endings, and Apple does not send cancel-screen requests to Adapty yet in production.

**Refund Saver is read before its step,** when its row wins the slot: the switch, then, when it is
on, what it answered over the audit window (the dates of read 7, the refunds chart):

```bash
$ADAPTY refund-saver get --app <APP_ID> --json
$ADAPTY refund-saver readiness --app <APP_ID> --json
$ADAPTY refund-saver metrics --app <APP_ID> --date-from $FROM --date-to $TO --json
```

- **With the CLI,** probe `refund-saver get --help` first; no such command after one
  `npx --yes adapty@beta … --help` try: the "You:" step to check it in the dashboard.
- **Over MCP** (`refund_saver_get`, `refund_saver_readiness`, `refund_saver_metrics`): a tool
  missing from your list, the "You:" step. No read needs a yes on either path.
- **The numbers, in the dashboard's words:** saved (`saved_amount_usd`, `saved_count`: refunds the
  store declined), requested (`requested_amount_usd`, `requested_count`: every request it
  answered), win rate (`win_rate`: the declined share of the settled ones, already a percent).
  The share of the money asked back that it kept is saved over requested; the refunds of read 7
  for the same dates are what still came back, Refund Saver's requests among them.
  Google Play outcomes settle late, so a recent window understates them; say so. Fewer than about
  20 settled requests: give the counts, not a rate.
- **The setup is one sentence, in these words:** "Both stores have the keys Refund Saver needs"
  (or which store lacks them). That is all `readiness` shows; the reply says nothing else about
  the setup.
- **Other apps,** only when this app has it on and `saved_count` is above zero: read `apps list`
  (every page) and `refund-saver get` for each other app. Those with it off are the step's
  subject; none off, or no other app, and the step is this app's numbers.

The step names what the reads show and offers the next step as an outcome, then invokes
`refund-saver` on the user's yes: off (with the store that is not ready, if any), on with its
numbers against the refunds, or off in other apps of the account (name them, at most five, then
"and N more"). The step never promises a cut in refunds: the store decides. Examples of the shape,
not words to copy:

> Me: on your yes, I turn on Refund Saver: refunds take 9% of your revenue against about 5% for
> apps like yours, and Adapty answers none of the stores' refund requests now.

> Me: Refund Saver kept $1,240 of $3,900 asked back since August (win rate 41%). On your yes, I turn
> it on for Atlas and Bloom too, where it is off.

The 12-month commitment plan is a hypothesis, not a step: the Commitment plan row of the Known
types. It is a candidate when the App Store's main market is outside the US, a shorter plan leads
new subscriptions while annual sells, and annual brings more per buyer in a year than that plan's
LTV at day 365 (the annual check in "Plan structure"); buyers who want annual's price but not its
upfront payment get twelve monthly payments. Not when the US is the main market or there is no
annual product. `evidence.md` has no entry, so Expected is untested. Whether the app already sells one is a
question to the user ([12-month commitment](https://adapty.io/docs/app-store-12-month-commitment)).

## Localization

The kind of test that wins most often (`market.md`). A candidate when a top country in another
language (the top-countries block of `reads.py audit` prints each one's language) is missing from
the paywall's languages. A flow's languages are its `localization.locales`; a paywall's are not in
the CLI, so it takes a screenshot in that country's language. A flow paywall gets its locales from
`flow-generator`, which this skill can run.

## Paywall design

Design hypotheses come from the teardown skills, not from your own reading of the screen:
invoke `paywall-teardown` on a paywall (the render of it; `diagnosis.md`, "Reading a flow") and
`onboarding-teardown` on a multi-screen flow, in their audit direction. Take back at most one
design test, its pattern and its range, and rank it with the others. If neither skill is
installed, say design was not reviewed and suggest installing them.

- **Missing Restore, Terms or Privacy on a paywall is not a side topic.** Say it in one line and
  offer `flow-audit`, which checks a flow before it reaches paying users. Order of leverage: copy and imagery, then structure
(comparison table, badge, preselected plan), then button details. Discounts and timers only when
the offer is real.

- **Which flow:** the one that brings the most purchases first; a placement that brings almost
  none is a question about the moment it shows, not only about its screen.
- **A change to a live flow is a copy.** Offer: "I can build this as a copy of your flow and,
  once it is published, set up an A/B test of it against the current one." `flow-generator`
  copies the live version (`flows duplicate --version` with the `live` row of
  `flows versions list`, never the draft) and edits it. Never edit the live flow in place: every
  user gets the change, and nothing measures it.
- **A paywall from the old Paywall Builder** (`kind` `legacy_builder` in `paywalls list`; a row
  with no `kind` key: the user confirms it) cannot be copied this way. Offer the dashboard's
  **Move to new builder** first as a button to look for on the paywall's page, never as a step
  you do or one that surely exists: it shows only when a layout is saved, which `kind` does not say
  ([convert a paywall to a flow](https://adapty.io/docs/convert-paywall-to-flow.md)), then the copy.
- **Say what it rests on:** the teardown's reading of the screen and the evidence library, plus
  this paywall's view → paid rate and its purchases per screen (reads 8 and 9 in `diagnosis.md`).
  For a paywall in a flow, add what its funnel shows: the paywall screen's `reached`, `trials`,
  `purchases` and `revenue` (`diagnosis.md`, "Reading a flow"). The Why and the dollars come
  from there; what one read can say about a paywall is in `diagnosis.md`, "Reading a flow".
- **Two examples this skill names for a flow paywall:** an opt-in trial (a trial the user
  switches on) and a multi-page paywall: Expected is untested (`onboarding-evidence.md`).

## After a test

- **The user decides the winner.** Read the results with `ab-tests metrics total` first and show
  them (leader rules of the `ab-tests` skill); then ask which variant won. Inconclusive counts as a
  loss. When the test is still live, offer to stop it with that winner through `ab-tests`.
- **Check it was a test first.** Roughly 200 purchases per variant. Stopped after a few days or
  a few dozen purchases → inconclusive, not a loss; do not change the plan because of it.
- **A loss rules nothing out until you check the test ran as meant** (its audience, the store
  product live in its countries, the paywall in their language).
- **Judge by type** (table above). A plan test on conversion alone is the commonest misread.
  A conversion drop of around half is a loss even when revenue per user rose.
- **Rule out by target** (table above), then propose the next test on that placement.
- After adding a plan length, suggest checking in a couple of months that its buyers renew.
- When a lever stops producing lifts, say further tests on it will likely return little, and
  move to another lever. Never invent rounds to fill a plan.

## Next rung

A basic hypothesis has stronger versions. Move to the next rung when the test history shows the
rung below finished on that placement, or when the user turns a hypothesis down with a reason
("we tried it", "we do X instead"); a turn-down with no reason leaves the list. When the history
does not say what came out, the one question asks what ran and what won. A loss rules out its own
rung on its target, not the next one.

| Ladder | Rungs, in order |
|---|---|
| Annual | Annual as a second plan → a 12-month commitment plan, outside the US. Each rung passes the annual check in "Plan structure" first |
| Follow-up offer | A discount on the same plan → a different product (another length, a commitment plan), each on the follow-up placement |
| Trial | As "Trials" orders it: on the leading length, then its length, then which plan carries it |
| Localization | Translated copy → local prices in that country (`pricing.md`) |

## Ideas the user brings

When the user brings their own ideas, rank theirs by purchases at stake, as in "Segments", and
add at most one of your own, marked as yours.

## Writing the why

The why is what makes a hypothesis this app's and not a general tip. It is the hypothesis's
Why line, and it carries three parts, in one sentence:

1. **Where:** the placement by name, and the plan, country or screen when the change targets one.
2. **What you saw:** one of the user's numbers with its period ("71% of purchases since April",
   "about 24 purchases a month"), or one fact from the render ("nothing on the screen mentions
   the trial"). Name which it is when that is not obvious.
3. **How the change acts on it:** the link from that observation to the change, in plain words.

Check it before sending: swap in another app's name. If the sentence still holds, it has no
observation from this app in it, so find one or drop the hypothesis.

- Lead with the surprise: the contrast in their numbers a growth manager would not have spotted
  in the dashboard.
- Problem first, in their setup; then the reason it matters.
- Two numbers side by side, never "baseline": "Brazil converts at 0.4% against your 1.5%
  overall".
- A market median from `market.md` is named as one, never as their category unless it is that
  category's row.
- The action is already in the title: no "we recommend", no "therefore".
- Different countries or products get different text.
- The pattern sentence does not repeat the why.

Shape of a good why (an example of the form, not words to copy):

> On your onboarding paywall, weekly brings 4% of revenue from about 24 purchases a month, while
> it shares the 3-day trial with annual, so moving the trial to annual alone puts it where the
> money is.

Weak: "Annual plans earn more, so preselecting annual raises revenue." True of every app: no
placement, nothing you saw, no number of theirs.
