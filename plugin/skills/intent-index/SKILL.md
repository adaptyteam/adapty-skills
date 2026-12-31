---
name: intent-index
description: Use when a user wants different prices for different users by the Intent Index in Adapty — set up dynamic pricing for a flow or a paywall, price by intent, charge high-intent users more and give low-intent users a cheaper plan or a trial, personalized pricing by segment, or redo the prices after the intent segments changed. Triggers on "set up dynamic pricing", "dynamic pricing for this flow", "dynamic pricing for my paywall", "price by Intent Index", "different prices per intent segment", "personalized pricing", "prices for high-intent users", "update dynamic pricing".
---

# Dynamic pricing: one copy per intent segment

Adapty gives a user an **Intent Index** from 1 to 100: their percentile among the app's paywall
viewers by how likely they are to buy within 14 days, from the purchase rate of the user's store
country and store, with a lift for the device model; Adapty updates the rates every Monday, and
attribution is not part of it. A user with no score is in no intent segment, and an app with too few
paywall views and purchases has no scores at all. Segments read it through the field `intent_index`
(`intent_index:BETWEEN:71,100`).

**The placement's purchases are read before any split:** its new subscriptions in the last 30 days
(not its `purchases`, which count renewals), through `prices.py volume`, which also says how many
segments to start with and how a test in them runs. Buyers are not spread evenly over the score:
Intent: High 71–100 holds about 63% of them, 1–30 about 5%, and `volume` sizes every test by the
segment's own share. Under 80, even a small test may not get 50 buyers per flow or paywall in 60
days: say so and split only on an explicit yes. More than four segments are not advised (about 8,600
for five) and take the cost block and an explicit yes.

The intent segments are the app's own, listed on the Intent Index tab of the dashboard's Segments
page. **When the app has none, this skill creates them first:** two by default (**Intent: High**
71–100, **Intent: Medium & Low** 1–70), and three (**Intent: High** 76–100, **Intent: Medium-high**
51–75, **Intent: Medium & Low** 1–50) once the placement has 2,473 new subscriptions in 30 days,
enough for a test in Medium-high to finish in a month. A low-intent segment holds so few buyers that
its test rarely finishes, so it is made only when the user asks: four (**Intent: High** 76–100,
**Intent: Medium-high** 51–75, **Intent: Medium-low** 26–50, **Intent: Low** 1–25) on `--count 4`,
or **Intent: High** 71–100, **Intent: Medium** 31–70, **Intent: Low** 1–30 on those ranges; or the
count or ranges the user names. It
uses the ones the app already has; when they cannot be priced as they are (overlapping, only one,
or more than four), the user chooses which to use or to make new ones. **A segment can also ask
something besides its score** when the user says so ("High only on iOS"), or when the app's segment
already does: it keeps its range and prices, and the users of its range who fail that condition see
the original.

This skill turns one flow or paywall, **the one the user picks,** into a price ladder: **for each
intent segment, a copy with that segment's prices and plans, shown to that segment's audience on
the placement.** A segment above the anchor pays more; one below it gets a cheaper way in: a weekly
plan, a free trial, or a lower price. The original and its products never change. The segment
whose range holds 50 is the anchor and keeps the original, and so does everyone outside the intent
segments.

**When the copies are ready, the placement card asks how they reach users:** live now, each
segment's audience showing its copy, or an A/B test first in each segment, its copy against the
original. The user picks; neither is the default, and an answer that picks neither ("yes", "go
on") gets the question again.

It does not own:

- **A flow copy** → `flow-generator` duplicates the flow, swaps the products, sets the trial and
  publishes; this skill tells it what to change. A paywall copy is made here (`paywalls create`).
- **The intent segments and the placement write** → `audiences`, which creates a missing segment
  (segment only) and keeps every A/B test entry as read.
- **The A/B tests of the copies** → `ab-tests`, which creates and starts them with its own card.
- **Store connections** → `store-connection`; **app code** → `adapty-integration`.
- **Why a number moved, or a price for one country** → `growth-advisor`.

## How you sound

- **"I" for what you do, "you" for what they do.** Lead with the answer, end on one next step; no
  opener, no recap. Name a skill only when the user must act on it themselves.
- **Say what a price does, not how it was computed:** "$49.99 → $59.99", never the formula, a
  segment id or a script field.
- **A fixed block where a decision is made (the pick, the plan card, the ID card, the placement
  card), one line otherwise.** Say each thing once.
- **Bold the one thing not to miss,** at most once per block.
- **Be honest about scope:** the Intent Index ranks how likely a user is to buy, not what they
  would pay; nothing measures whether the new prices earn more until an A/B test does.
- Full, clickable links. A docs page is read as its `.md` URL; the user gets the same URL without
  `.md`. Reply in the user's language; the dashboard's own words stay ("Intent: High").

## CLI or MCP

This skill reaches Adapty through the Adapty CLI or the Adapty MCP server. Its commands are written
for the CLI, and over MCP each one is a tool call. Before the first call, check both, pick one way,
and keep it for the run:

- **The CLI is ready** when `adapty auth whoami` shows an account. Install nothing for this check.
- **MCP is ready** when you hold Adapty's tools (names ending in `apps_list` and `auth_whoami`,
  after any prefix your client adds) and `auth_whoami` shows an account.

| CLI ready | MCP ready | Use |
|---|---|---|
| yes | no | the CLI |
| no | yes | MCP |
| yes | yes | the way this skill prefers (the line after this section's example) |
| no | no | ask which one to set up (below) |

**Over MCP, run each command as its tool.** `$ADAPTY <topic> <command>` is the tool whose name ends
in `<topic>_<command>`, dashes and spaces turned into underscores: `ab-tests list` is
`ab_tests_list`, `flows config get` is `flows_config_get`. The flags become the tool's parameters;
take their names and shapes from its schema (`--app` is `app_id`, a flag that may repeat is one
list). The tools return JSON, so drop `--json`. `--yes` has no parameter: the yes this skill asks the
user for still comes before the call. Skip the `$ADAPTY` resolution, `--help` probes, `auth login`
and `auth status`: a command exists when its tool is in your list, and the client signs in.

**`feedback` is the tool `feedback_send`,** with the same fields; its `{"status": "sent"}` answer
counts as `Feedback sent.`

**A command with no tool, and a script that runs `$ADAPTY`, need the CLI** (`flows config preview` has
no tool). Run that step with the CLI when it is ready. Otherwise say it needs the CLI and offer to
set it up.

**When a call fails one way,** a read may run once the other way if that way is ready. After a
write fails or times out, read the state again the way that wrote; never repeat the write the
other way.

**Neither ready:** ask which one to set up, the one this skill prefers first, then give only that
one's steps. Use your question tool if you have one; otherwise ask in one message with numbered
options.

- **The CLI:** run this skill's CLI resolution, then `adapty auth login`, which opens the browser for
  the user's sign-in. The Claude app also needs Adapty's domains allowed first:
  https://adapty.io/docs/developer-cli-cowork

  **EU account:** first check that the CLI knows the region: `ADAPTY_REGION=xx $ADAPTY auth status`
  exits 2. On any other exit, set `ADAPTY="npx --yes adapty@latest"` and keep it for the login and
  every next call, also in a new shell, whatever the version block printed. Then log in with
  `$ADAPTY auth login --region eu` (or `ADAPTY_REGION=eu`); where this skill has the user log in,
  run no login yourself and tell them to run `adapty auth login --region eu`. The user opens the
  link in a browser signed in through https://app.adapty.io/eu-login. After a damaged login file,
  log in again with the same region; if you do not know it, ask the user.
- **MCP:** the server is `https://mcp.adapty.io/mcp`, and the user signs in in the browser. The
  `adapty-skills` plugin adds it, so when your client says the server needs sign-in, only the
  sign-in is left.
  An account on Adapty's EU servers uses the EU instance, `https://mcp-eu.adapty.io/mcp`, instead.
  The plugin adds only the default server, so add the EU one in your agent by hand:
  [Adapty on EU servers](https://adapty.io/docs/eu-cluster).
  - Claude Code: `/mcp`, pick `plugin:adapty-skills:adapty`, **Authenticate**. Without the plugin,
    first `claude mcp add --transport http --scope user adapty https://mcp.adapty.io/mcp`.
  - Codex CLI: the plugin's connect prompt signs in. Without the plugin:
    `codex mcp add adapty --url https://mcp.adapty.io/mcp`, then `codex mcp login adapty`.
  - The Claude app: connect it on the plugin's **Connectors** tab. Without the plugin: Settings →
    Connectors → **Add custom connector**, with the URL above.
  - Any other client: its own way to add a remote MCP server that signs in with OAuth.

  If the tools do not appear in this session, the user starts a new one: say so and stop.

Example of the question's shape, not words to copy:

> I can reach your Adapty account in two ways. Which one should I set up?
> 1. The Adapty CLI: I install it, and you sign in once in the browser.
> 2. The Adapty MCP server: you add it to your AI tool and sign in; nothing to install.

**This skill prefers the CLI** when both are ready. Over MCP only, the price CSVs, the price files
and the review screenshot still need the CLI: say so and offer to set it up.

## The CLI

Resolve `$ADAPTY` once and use it for every call:

```bash
if [ "${ADAPTY-}" != "npx --yes adapty@latest" ]; then ADAPTY="adapty"; VMSG=$(
  _a() { if [ -n "${HTTPS_PROXY-}${https_proxy-}" ]; then NODE_USE_ENV_PROXY=1 $ADAPTY "$@"; else $ADAPTY "$@"; fi; }
  _v() { _a --version 2>/dev/null | sed -n 's|^adapty/\([^ ]*\).*|\1|p'; }
  command -v adapty >/dev/null 2>&1 || { npm i -g adapty@latest >/dev/null 2>&1 \
    && command -v adapty >/dev/null 2>&1; } || { echo npx; exit; }
  J=$(_a version --json 2>/dev/null) && printf '%s' "$J" | node -e 'let s = "";
    process.stdin.on("data", d => s += d).on("end", () => { try { const j = JSON.parse(s);
      if (j && typeof j.installed == "string" && (j.latest === null || typeof j.latest == "string")
        && typeof j.update_available == "boolean") process.exit(j.update_available ? 1 : 0);
    } catch (e) {} process.exit(1); });' && exit
  old=$(_v); npm i -g adapty@latest >/dev/null 2>&1 || { echo npx; exit; }
  new=$(_v); [ -n "$new" ] || { echo npx; exit; }
  [ "$new" != "$old" ] && echo "CLI updated from $old to $new." || echo "Could not update the CLI: still $new."
); [ "$VMSG" = npx ] && ADAPTY="npx --yes adapty@latest" \
  && VMSG="Could not install or update the CLI globally, so I run it through npx."
if [ -n "$VMSG" ]; then echo "$VMSG"; fi; fi
```

**Run this block as its own command, right after the readiness check `adapty auth whoami` and
before any other CLI command.** Copy it as it is: it runs `$ADAPTY version --json` and updates a
CLI that is behind or too old to have that command. If it prints a line, your reply to the user
starts with that line, in their language, with nothing added. Say nothing else about the CLI
version: no "up to date", no version number. A new shell does not keep `$ADAPTY`: set it again, to
`npx --yes adapty@latest` after the npx line, else to `adapty`. **Run it and the probe below also
when the user limits your reads or asks you to change nothing:** they read and update only the CLI
tool on this computer, never the user's Adapty data.


Then probe `$ADAPTY segments create --help`. Every command this skill runs is in the CLI
(`segments`, `placements`, `flows`, `paywalls`, `products`, `product-prices`, `product-offers`); if one reports
no such command, try `npx --yes adapty@beta <command> --help` once (use that form if it works), and
if that fails too, say so and stop. Do not compare version numbers. `--yes` on `npx` is required:
without it `npx` waits for a confirmation nobody gives. In `zsh`, run `setopt shwordsplit` before
using a multi-word `$ADAPTY`. Write a literal `adapty` in a command you show the user.

Every command takes `--app <id>`, the Adapty app UUID from `$ADAPTY apps list`. Read with `--json`.

## The user picks the flow or paywall

**First the app.** When the user has not named one, or the name matches more than one in
`apps list`, ask which, listing them by name; with one app, use it and name it in the pick.

Before any write, the user picks what to price. List the app's flows and paywalls with the
placements that show each ([Read](references/run.md#read)) and ask in this block. **Never pick one
yourself,** even when there is one candidate: then the block asks to confirm it. A request that
names one ("for my main paywall") is confirmed in the same block, by its name and placements. An
unattended run shows the list and stops.

Shape of the pick (the form, not words to copy):

> Which one in **<app name>** should I set up dynamic pricing for? I show you the intent segments
> and the prices before I create anything.
>
> 1. **Main paywall** (flow), on `main_paywall` and `onboarding_end`
> 2. **Settings upsell** (paywall, your app's own design), on `settings`
> 3. **Spring offer** (paywall, Paywall Builder), on `promo`
>
> A Paywall Builder paywall cannot be copied: it becomes a flow first, and I can show you how.

## The numbers come from `prices.py`

Every move, price, trial and anchor comes from [references/prices.py](references/prices.py), never
from your own arithmetic or judgement. It reads the intent segments and each product's price CSV:

```bash
python3 references/prices.py plan --segments segments/ \
  --product <PRODUCT_ID>:<PERIOD>=<PRODUCT_ID>.csv [--product ...] [--intro <PRODUCT_ID> ...] > plan.json
```

`segments/` holds the `segments get --json` answer of every segment, one file each (the list has no
filters), or only the ones the user chose in [Intent segments](references/run.md#intent-segments). `<PERIOD>` is the product's `period` from `products get`; `--intro` names each product that
already has an introductory offer ([Read](references/run.md#read), step 5). It keeps the segments
with an `intent_index` filter and gives each one:

- **the move,** by the segment's place from the anchor (the range holding 50): ±20% next to it,
  ±30% further out. The two default ones come out at High +20% and Medium & Low the anchor; the
  three at High +30%, Medium-high +20%, Medium & Low the anchor; the four at High +30%, Medium-high
  +20%, Medium-low the anchor, Low −20%; High, Medium and Low at High +20%, Medium the anchor, Low
  −20%;
- **each price,** in each country and store, from the price buyers pay now, landed on the store's
  price grid, with the plan ladder kept. **A move applies in every country,** from that country's
  own price: the Intent Index already counts the user's country, so a raising segment holds the
  users most likely to buy wherever they live;
- **above the anchor, a raise** (`lever` `raise`) on a copy of every product, with no trial and
  the annual plan selected first from +20%, the original's trial below that;
- **below the anchor, a cheaper way in,** the first that applies: **a new weekly plan** when the
  flow or paywall has none (`add_weekly`: the monthly price ÷ 3, else the annual ÷ 7, with 3 days
  free; the other plans stay the original's); else, per product (`trial_or_cut`), **a free trial
  at the same price** on a plan with no introductory offer (3 days weekly, 7 days longer) and **the
  price cut by the move** on one that already has an introductory offer. **No new trial when the
  app keeps subscribers worse than the market** (`prices.py retention`, `low` true: its annual
  plan's first renewal under the market's): `--no-trials` gives those products the lower price
  instead. Otherwise whether free trials suit the app is the user's call: when the plan adds one
  (`new_trials`), the plan card asks, and on a no `--no-trials` does the same;
- **`copy: false`** for the anchor: it keeps the original.

It exits 1 with `errors` when the ranges overlap, leave 1–100, or the app has no intent segment:
say the error to the user and create nothing. The user may change a row of the plan card; then
the move or trial they name replaces that row's, and a price they name is theirs.

## The yes rules

Every write here is live for real users or permanent in a store, so it runs only after the user's
yes to the block that names it:

1. **The pick** (above) chooses what to price; it writes nothing.
   **New intent segments** (when the app has none) get their own block and yes, which creates the
   segments only. The plan card comes after, from the segments as created: never in the same
   message.
2. **The plan card:** every segment, its range and any condition, the move, the price now → new in the main market
   for each plan, the trial; then the products, copies and audiences it means; and, when the plan
   adds a free trial, whether trials suit the app (or, on low retention, why it adds none); when the
   original has no label, whether to give it and its copies one. One yes covers the
   product creates, the price saves and the copies.
3. **The ID card:** what is permanent: the new store product IDs, the App Store group and each
   Google Play trial's offer ID. Its yes is the `--yes` of the push.
4. **The placement card:** the choice, live now or an A/B test first, and for each the audiences
   top to bottom and what each user sees. Live now: its yes is the write. A/B test: its yes hands
   the tests to `ab-tests`, whose own card starts them. When the placement already has audiences
   other than the default, the card also asks where the intent audiences go, above or below them,
   and names each one and what it shows.

An unattended run (a scheduled task, no user to answer) reads, shows the pick, and writes nothing.

Shape of the plan card (the form, not words to copy):

> I'll set up dynamic pricing for **Main paywall** on `main_paywall`, from your three intent
> segments. Prices in the US; other countries move by the same percent from their own price.
>
> | Segment | Intent Index | Weekly | Annual | Trial |
> |---|---|---|---|---|
> | Intent: High | 71–100 | $7.99 → $9.99 | $49.99 → $59.99 | none; annual selected first |
> | Intent: Medium | 31–70 | $7.99 | $49.99 | as now (the original) |
> | Intent: Low | 1–30 | $7.99 → $5.99 | $49.99 | Weekly's 3 days as now; 7 days free on Annual |
>
> Low is a cheaper way in to test: Weekly already has a trial, so its price goes down, and Annual
> gets a trial at the same price. More buyers is likely; whether it earns more, only a test shows.
>
> **Do free trials suit your app?** If each use costs you money, as in an AI app, a trial user who
> never pays can cost more than the trial brings; then Annual gets the lower price instead.
>
> That is 4 new products (copies of Weekly and Annual for High and Low), 2 copies of Main paywall,
> and 2 audiences on `main_paywall`; Medium and everyone without a score keep Main paywall. **The
> original and its products do not change, and current subscribers keep their price.** Shall I go
> ahead?

## Workflow

Each step is in [references/run.md](references/run.md) under the same heading.

1. **[Read](references/run.md#read):** the app's flows, paywalls, placements and segments; then
   the pick, and the placement's new subscriptions in the last 30 days.
2. **[Intent segments](references/run.md#intent-segments):** the ones the app has, or the user's
   choice when `prices.py segments` says they cannot be used as they are; when it has none, `prices.py bands` and a yes, then the segments through `audiences`; a stop when the app has no Intent Index.
3. **[The plan card](references/run.md#the-plan-card):** `prices.py`, then the card above.
4. **[Products](references/run.md#products):** for each segment that gets a copy, its copied
   products and any new weekly plan, pushed to the stores, with their prices and trials.
5. **[Copies](references/run.md#copies):** a flow copy through `flow-generator`, or a paywall copy
   with `paywalls create`, for each such segment.
6. **[Placement](references/run.md#placement):** once every copy product is `approved`, the
   placement card: live now through `audiences`, or an A/B test per segment through `ab-tests`.
7. **[Report](references/run.md#report):** where each segment goes now, and one next step.

A run that stops while the stores review the products picks up in a later run at
[Resuming](references/run.md#resuming): it finds what was made by name and creates nothing twice.

## Never

- Never pick the flow or paywall yourself; the user picks or confirms it.
- Never change the original flow or paywall, its products or their prices; only its label, on a yes to that question of the plan card.
- Never change, merge or delete the user's intent segments; when they do not fit, the user picks
  some of them or new ones are made next to them.
- Never split a placement with fewer than 80 new subscriptions in 30 days without the user's explicit yes (`prices.py volume`).
- Never build anything when the app has no Intent Index (`segment_intent_index_unavailable`).
- Never write the placement before every copy is `approved` in every store it was pushed to.
- Never create a product, a copy or a segment a second time: find it by name first.
- Never set a price `prices.py` did not give, unless the user named it.
- Never start, stop or change an A/B test here: the tests of the copies, and a running test on the
  placement, go to `ab-tests`.

## Anything not covered here

`$ADAPTY <command> --help` for the flags on the installed version; the `adapty-docs` skill for any
dashboard behaviour. Do not guess a flag, a value or a URL.
