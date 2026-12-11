---
name: ads-manager
description: Use when managing Apple Search Ads through the Adapty CLI — reading campaign, ad group, keyword or ad performance, changing bids or budgets, getting keyword recommendations for an app, adding or pausing keywords, launching or pausing a campaign, creating a whole campaign structure in bulk from JSON or an Apple Ads template, harvesting search terms, setting up rule-based ad automations, finding who changed a campaign, bid or keyword and when, or turning campaigns, ad groups or keywords into Adapty segments so users from one campaign see their own paywall or flow, or setting up, checking or tuning the Adapty Autopilot (putting keywords or campaigns on autopilot, an autopilot target, Preview or Live mode, what the autopilot decided), or the budget advisor (its budget recommendations — which campaigns to raise, cut or check — applying or dismissing one, its day 3 and day 7 results).
---

# Apple Search Ads through the Adapty CLI

Reads and `automations run --dry-run` cost nothing. Every other `asa` command reaches Apple
within seconds and spends real money, and nothing it creates can be deleted or undone — except
`asa segments` (workflow 13), the campaign type label and the autopilot writes, which stay in
Adapty until a part is Live (workflow 14).

Open the reference a workflow names before running its commands:

- `references/asa-management.md` — campaigns, ad groups, ads, keywords and keyword
  recommendations, negative keywords, product pages, creatives, segments, automations,
  change history.
- `references/asa-metrics.md` — `metrics`, `metrics overview`, `search-terms list`,
  `search-terms low-volume`, `competitors summary`.
- `references/autopilot-readiness.md` — the Adapty Autopilot: every autopilot request starts here
  (workflow 14); it links the launch, new-campaigns, review and tuning references.
- `references/budget-advisor.md` — the budget advisor: its recommendations, apply, dismiss and the
  day 3 and day 7 results (workflow 15).

## How you sound

Every line the user reads:

- **"I" for what you do, "you" for what they do.** Lead with the answer — the number, the change —
  and end on one next step. No opener, no recap of their request.
- **Bold at most one thing per paragraph.** Table rows need no bold.
- **Raw values only when the user will type them or see them elsewhere** — a campaign, ad group or
  keyword name as Apple Ads shows it, an amount in its currency, a command they run. Entity UUIDs
  only inside a command.
- **Before a change, name exactly what moves and what does not** — the entity, the old and new
  value — then ask once.
- **Full, clickable links.** A docs page is read as its `.md` URL; the user gets the same URL without `.md`. Reply in the user's language; names from Apple Ads stay as Apple Ads
  shows them.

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

**This skill prefers the CLI** when both are ready.

## The CLI

**Resolve `$ADAPTY` once, before your first `asa` call, and use it for every command you run.** A
global `adapty` is frequently old, and an older install answers with `unknown command` or an
unknown-flag error, which reads like the command does not exist rather than like a stale CLI.
Probe `$ADAPTY asa segments --help` before workflow 13.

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
`npx --yes adapty@latest` after the npx line, else to `adapty`.

**Install once; do not wrap every call in `npx`.** The wrapper costs ~1 s *per call* against 0.07 s
installed, and an optimization pass makes dozens of calls. Where the global prefix is not writable
the `npx` form still works, and there `--yes` is not optional: without it npx stops to ask
permission to install, and a headless run has nobody to answer.

**Writing a command out for the user? Expand it to a literal `adapty`.** Their shell has no
`$ADAPTY`. Same split as `--yes` below — what you run carries the variable, what they run carries
the command name.

**In `zsh`, the macOS default, a multi-word `$ADAPTY` is not split into words**, so the command
fails with `command not found: npx --yes adapty@latest`. Run `setopt shwordsplit` once in the same
shell, or write `npx --yes adapty@latest` out in full. That error is a shell problem, never evidence
that the CLI or the command is missing.

Declare an `asa` command unavailable only after `--help` says so — never from a version number you
read somewhere. `@latest` is the release this skill is written against, but a command can sit in a
beta and be absent from the release, so try `npx --yes adapty@beta asa <topic> --help` once before
calling the route unreleased.

## Account surface

- `$ADAPTY asa whoami` — company, how access was granted, Apple connection state, and the company's
  effective request budgets under `limits`. Run it first. `access_source: trial` works like a
  subscription until the trial ends; after that every data command answers `402`.
- `$ADAPTY asa connect [--no-wait]` — prints the Apple authorization link and waits; `--no-wait`
  returns immediately.
- `$ADAPTY asa orgs list` — ASA organizations. Each row carries two identifiers, not
  interchangeable: `internal_id`, the UUID `--org` takes on `campaigns create` and
  `--campaign-group` takes on the lists that accept scope filters, and `org_id`, Apple's numeric id,
  which both reject. `--org` itself exists only on `campaigns create`; no list accepts it. Each row's
  `payment_model` (`LOC`/`PAYG`) decides whether campaigns in that organization need Invoicing Options.
- `$ADAPTY asa apps list` — apps promoted in Apple Search Ads. Each row carries two identifiers,
  not interchangeable: Apple's numeric adam-id (`--adam-id`) and the ASA app UUID (`--app`).
- Those two and `automations list` take pagination only — no scope filters exist.
- Scope is the token's company. No `asa` command takes `--app` to select scope — `--app` is a
  list filter only. **`asa segments` is the exception**: there `--app` is the Adapty app the
  segment is written to, from `$ADAPTY apps list` — never the UUID `asa apps list` prints.
- `402 ads_manager_subscription_required` — no Ads Manager subscription. `404` — not theirs, or
  does not exist.
- `--json` for machine-readable output on reads; a write under `--json` refuses and exits `2`.
  `--page` (default `1`), `--page-size` (default `100`, max `1000`) on every list — prefer one big
  page to a pagination loop.
- `ADAPTY_ASA_API_URL` overrides the ASA base URL, independently of `ADAPTY_API_URL`.

## The two templates

Fill every slot. A slot you cannot fill from a read is one you ask about, not one you drop.

```
$ADAPTY asa <topic> list --<filter-from-that-list-s-matrix-row> <id-from-a-previous-list> [--status <enum>]
$ADAPTY asa <topic> <create|update|add> [<id>] <field flags> --idempotency-key <key>
```

**The scope filter is a required slot, and the matrix is the only place it comes from** — read that
list's own row in `references/asa-management.md`, `## Scope filters`, and fill the slot from it. A
flag you saw on a create command, or on a different list, is not a filter for this one: `--org`
belongs to `campaigns create`, and the equivalent on the lists that take scope filters at all is
`--campaign-group`. Required on a
session's first list as much as its fifth — a filter changes the query the server ranks, while page
size only changes how much of the wrong answer you see.

**Two entities the user named separately are two lookups.** "The best-performing campaign" and "the
brand ad group" are not parent and child unless the user said so. Resolve each by its own name
(`ad-groups list --search <name>`), and never scope one lookup with an id produced by resolving the
other — that filter asserts a relationship the user did not state, and the write that follows lands
somewhere plausible and wrong without erroring. More than one match is where you ask, not pick.

**`--idempotency-key` is a required slot**, distinct per write in a chain and per batch within a
write. The CLI's auto key covers a network retry inside one invocation, not the person who
re-runs your create step after an ambiguous result — new invocation, fresh key, second campaign.
That, plus `422 cli_idempotency_key_reuse` and `409 cli_idempotency_in_progress`:
`references/asa-management.md`, `## Writes and idempotency`. `asa segments create|update` take no
key at all — there the slot is filled by a read: `asa segments list --campaign|--ad-group <id>`
right before the create, every time.

**`--yes` is not in the template, because whether it belongs depends on who runs the command.**

- **The user runs it** — you are writing commands out for them. Omit `--yes`. At their terminal the
  CLI prints the exact request body and waits; that prompt is their confirmation, and `--yes` is the
  one flag that deletes it. Nothing in your surrounding text puts it back, so no warning, STOP
  block, or stated assumption substitutes for leaving the flag off.
- **You run it** — in this session. Ask, get an explicit yes, then append `--yes` to the command you
  run.

`metrics`, `metrics overview`, both `search-terms` commands and `competitors summary` share one concurrency
pool per company (`limits.metrics_inflight_limit` in `whoami`): `429 cli_analytics_busy` is a full
pool, `429 cli_rate_limit_exceeded` a full window, and `429 cli_cooldown_active` the escalating
**5m → 30m → 3h** lockout. `503 cli_upstream_unavailable` means an Adapty service is down, not that
the command is wrong. See `references/asa-metrics.md`, `## The analytics pool`.

## One question, one call

The server aggregates and the server ranks. Decide the single call that answers the question before
running anything. The metrics budget is set per company — read `limits.metrics_limit_per_minute`
from `whoami`; the default is **15 calls per minute**, at most 5 per 10 seconds
(`references/asa-metrics.md`).

- Totals: one `metrics overview` call.
- Best or worst N: one `metrics --metric <m> --order-by <metric> --page-size N` call, `--order asc`
  for worst.
- Trend or period comparison: one call — a per-period series already contains both periods.
- Counting entities: no metrics call at all. Any list with `--page-size 1` returns
  `meta.pagination.count`.
- **`--metric` is required on `metrics`**, and every metric named is computed over the whole entity
  set. Name the columns you will read. (`metrics overview` still takes it optionally.)
- **Scope a `metrics` call** with `--app`, `--campaign` or `--ad-group` — repeatable UUIDs, and the
  one thing that makes a call cheap, since cost follows the entities aggregated and not the page
  size. `subscribers`, `paid_subscribers`, `arppu` and `arpas` are **refused** unless `--campaign` or
  `--ad-group` scopes the call. `metrics overview` takes no scope flag; there you narrow by entity
  level and window, then match rows against ids from a scoped list.
- A window too wide for its bucket is cured by coarsening, never by splitting — and the two commands
  differ at day grain. `metrics`: **28 days** grouped by day, **90** with no period grouping, **180**
  by week, **365** by month and coarser. `metrics overview`: **90** at day, then the same. A year of
  data is one call at `--group-by month` (or `--period-unit month`), not four 90-day calls.
- A `metrics` page is capped at `limits.max_breakdown_rows_per_page` breakdown rows (entities ×
  countries × periods; **5000** by default); over it the call fails `422 cli_response_too_large`.
  Coarsen, narrow, or scope — never loop smaller pages. At day grain the refusal names the
  `page[size]` that fits: use that number, don't compute one.
- **A `--by-days` window past `meta.max_valid_day` is not reached yet** and repeats the last real
  figure. Never report it as a plateau, and compare only at a window every row has reached.
- **Money is in the campaign group's currency, not USD** — read it from `orgs list` before stating
  or comparing an amount.

Never sum pages client-side, never call once per period, and never add a comparison the user did not
ask for — propose that in the answer instead.

## Never

- **Never settle a superlative yourself.** "Best-performing", "losing", "terrible ROAS" are
  business definitions, not query results. Name the metric and the window, get the user's yes on
  that definition, then write.
- **Never write without naming the change in chat first** — which campaign, which budget, how
  many keywords.
- **Never put more than 15 keywords in one `keywords add` or `negative-keywords add` call.** The
  cap is 100; the practice is 15.
- **Never loop on a `429`.** The CLI already waited the exact `Retry-After` and retried once, so a
  `429` that reaches you means the budget is genuinely gone. Cut the number of calls, or tell the
  user when to retry.
- **Never guess or probe a metric name.** The vocabulary is in `references/asa-metrics.md`. A wrong
  name fails listing every valid one, so a typo costs one call — spending a call to see what works
  is the failure. Cohort metrics rank by their expanded names: `--order-by gross_roas`, not
  `--order-by roas`.
- **Never invent an id, adam-id, budget or bid.** Read it from the matching list, or ask.
- **Never put `--yes` on a command the user will run.** It deletes the preview they would have read.
  `--yes` belongs only on a command you run yourself, after an explicit yes.
- **Never leave a Max Conversions campaign without its automated ad group**, and never launch into a
  `LOC` organization without the five `--invoice-*` flags. Both create cleanly and then never serve,
  so the failure looks like a working launch until someone reads `serving_status`.
- **Never submit a converted template without reading its `--preview` first**, and never resubmit a
  bulk operation because it timed out. `--timeout` ends the polling, not the operation; a resubmit
  creates the structure twice, and nothing in the `asa` topic can delete either copy.
- **Never write a teardown.** No delete exists in the `asa` topic and there is no undo;
  `--status PAUSED` is the only stop.
- **Never create a segment without listing first.** `asa segments create` has no idempotency key,
  so a re-run after an ambiguous result makes a second `[ASA] Campaign: <name>` that routes the
  same users — and placements then disagree about which one counts.
- **Never rename an `[ASA]` segment the user did not ask to rename.** The prefix is how the
  dashboard and `asa segments list` find it; a custom title drops it out of both.

## Rationalizations

| What the agent told itself | What is actually true |
|---|---|
| "40 keywords is under the CLI's 100-per-call batch limit, so this is one call, not a loop." | Under the cap is not the same as safe. Nine rejected rows inside a 40-item response is a repair job; inside a 15-item call it is a re-run. |
| "I'd use ROAS over a trailing window as the default definition of "best-performing," and ask the user to confirm/override it before step 5 — but here is the command that answers it." | Handing over the command does not obtain the sign-off you just said had to come first. If the definition needs confirming, stop at the definition. |

## Red Flags — STOP

- A `list` with no scope filter — including the first one, and the one you are "only glancing at"
  (`budget-advisor list` is the advisor's screen, not an account list, and needs none)
- A scope filter on `orgs list`, `apps list` or `automations list`
- A filter you did not read off that list's own row in the matrix — a create flag such as `--org`,
  or another list's filter, is not one
- `--yes` on a command you are handing to the user — it deletes the preview they were going to read
- A lookup scoped by an id that came from resolving a different entity the user named separately
- A create in a chain of dependent creates with no `--idempotency-key` pinned
- More than 15 keywords in one `keywords add` or `negative-keywords add` call — the cap does not
  govern a `bulk-create` structure, whose review is the preview instead
- A `bulk-create --from-file` submitted without reading the preview, or an `--org-id` filled with an
  `internal_id` UUID instead of the numeric `org_id`
- A write whose target you picked by your own definition of "best", "losing" or "terrible"
- `--order-by-day` with no matching `--by-days` window in the same call
- An `--app` on `asa segments` copied from `asa apps list` — that is the Apple-side app, not the
  Adapty one
- `asa segments create` with no `asa segments list` for the same entity just before it
- A placement `update` that adds a segment's audience without passing back every existing entry
- You stated a rule, and three commands later are making a silent exception to it

Observed in CLI-side sessions rather than in this skill's own baseline:

- Looping `--page 1..4` to build a total, instead of one `overview` call or one big page
- Spending a call to discover which metric names are valid
- Adding a period comparison the user did not ask for
- Retrying a `429` after a guessed `sleep` instead of the `Retry-After` value

**All of these mean: stop, read first, ask.**

## Workflows

**1. Orient.** `whoami` → `connect` if Apple is unlinked → `orgs list` → `apps list`.
Prerequisite for everything below. → `references/asa-management.md`,
`## Account and discovery`.

**2. Report performance.** Totals and any trend take the first shape; best or worst N takes the
second, with `--order asc` for worst. Dates are required on both, and `--metric` on `metrics` —
without them the command exits before it reaches Apple. Scope `metrics` with `--app`, `--campaign`
or `--ad-group` whenever you can name the ids; `subscribers`, `paid_subscribers`, `arppu` and
`arpas` are refused without `--campaign` or `--ad-group`. Counting needs no metrics call: any list
at `--page-size 1` carries `meta.pagination.count`. `--by-days` takes max **16 windows per call**, and `--order-by-day` may
only name one of those values. → `references/asa-metrics.md`, `## Cohort windows`.

```
$ADAPTY asa metrics overview --entity <level> --date-from <YYYY-MM-DD> --date-to <YYYY-MM-DD> [--period-unit <bucket>]
$ADAPTY asa metrics --entity <ad|ad-group|campaign|keyword> --date-from <YYYY-MM-DD> --date-to <YYYY-MM-DD> --metric <metric> [--campaign <uuid>] --order-by <metric> --page-size <n>
```

**3. Launch a campaign.** Read `orgs list` → `--org` and `apps list` → `--adam-id` first; then
each create consumes an id the previous printed. Neither the order nor any key is optional.
Mint `<run>` once per launch, so a second launch cannot collide. Create the campaign `PAUSED`,
verify the structure, then enable it with workflow 6 — nothing spends until you do. Set
`--match-type` yourself: it defaults to `BROAD`, which is the widest, most expensive targeting.
No keyword list from the user? Read suggestions first with
`keywords recommend --adam-id <adam-id> --country <country-code> [--type <brand|generic|competitor>]` — the same
`--adam-id` and the campaign's country — and show the user the terms you would add. Suggestions carry no bids and no match types, so both stay
the user's call. A `keywords add` call whose every term is used as `keywords recommend` returned it
gets `--origin keyword_suggester`; a call with any other term goes without it.
→ `references/asa-management.md`, `## Keywords` and `## Writes and idempotency`.

```
$ADAPTY asa campaigns create --org <id> --adam-id <adam-id> --name <name> --country <country-code> --daily-budget <amount> --status PAUSED --idempotency-key <run>-camp
$ADAPTY asa ad-groups create --campaign <id> --name <name> --default-bid <amount> --idempotency-key <run>-ag
$ADAPTY asa creatives list --app <app-uuid>   # → --creative-id; no creatives create exists
$ADAPTY asa ads create --ad-group <id> --creative-id <id> --name <name> --idempotency-key <run>-ad
$ADAPTY asa keywords add --ad-group <id> --text <keyword> --match-type <EXACT|BROAD> --idempotency-key <run>-kw-1   # ≤15 per call, fresh key per batch
```

Two things in `orgs list` change the campaign create before you run it. A `payment_model` of `LOC`
makes the five `--invoice-*` flags required — all five in the one call, or the campaign is created and
never serves. And `--bidding-strategy MAX_CONVERSIONS` turns the first two writes into one unit: that
campaign serves only once it owns an ad group created with `--automated`, which takes no
`--default-bid` and no `--start-time`. Ask the user for the invoicing values; never invent them. →
`references/asa-management.md`, `### Max Conversions campaigns` and `### Line of credit organizations`.

**4. Harvest keywords.** Read `search-terms list --ad-group <id> --date-from <YYYY-MM-DD>
--date-to <YYYY-MM-DD>` (dates default to today, so pass them), then
promote converting terms with `keywords add --ad-group <id>` and block wasteful ones with
`negative-keywords add --ad-group <id>` — 15 per call, own key per call. The terms Apple hides
from that report as low volume come from `search-terms low-volume --adam-id <adam-id>
--targeting-status new` (at most 28 days, last 28 by default); its rows belong to the app, not an
ad group, so ask which ad group gets each term before you add it. →
`references/asa-metrics.md`, `## The analytics pool`, and `references/asa-management.md`.

**5. Optimization pass.** Read `metrics --entity keyword --date-from <YYYY-MM-DD> --date-to
<YYYY-MM-DD> --metric roas --metric spend --ad-group <id> --by-days 7 --by-days 90 --order-by
gross_roas --order-by-day 90` — `--order asc` asks that same call for the losers instead of the
winners — and `keywords list --ad-group <id> --status ACTIVE` for ids. Get the user's cutoff before
any write. A keyword on the autopilot or a campaign it manages gets no manual bid, pause or budget,
even after the user's yes to that change, since the yes did not cover the autopilot: read `keyword-autopilot list`, and `budget-autopilot fronts` when `budget-autopilot status` shows
it connected, then follow `references/autopilot-tuning.md`, `## Managed objects and ordinary
commands`. When the user wants bids or budgets moved toward a cost per paying user and has no
autopilot yet, offer it once (workflow 14). Then `keywords update <ids> --bid <amount>` on winners,
`keywords update <ids> --status PAUSED` on losers, `campaigns update <id> --daily-budget <n>` to
shift spend — each with its own `--idempotency-key`. Confirm the budget separately from the
bids; separate decisions. Before a budget change read `budget-advisor list` once (over MCP only when
its tool is listed): a campaign with a live recommendation there changes through workflow 15, since a
manual change makes that recommendation stale. A `404` means the company has no advisor: go on. → `references/asa-metrics.md`, `## Cohort windows`, and
`references/asa-management.md`.

**6. Pause or resume.** Campaigns, ad groups, ads:
`update <id> --status ENABLED|PAUSED --idempotency-key <key>`. Keywords:
`update <id> [<id>…] --status ACTIVE|PAUSED --idempotency-key <key>`. The keyword enum differs
from every other entity's, and there is no `DISABLED` anywhere in the surface. Ids come from a
scoped list first; an enrolled keyword or a managed campaign goes through workflow 5's autopilot
check. → `references/asa-management.md`, `## Status`.

**7. Custom product page → ad.** `product-pages sync [--adam-id <adam-id>] --idempotency-key <key>`
— a write, queued rather than awaited. Then `product-pages list --app <app-uuid>` →
`creatives list --app <app-uuid>` →
`ads create --ad-group <id> --creative-id <id> --name <name> --idempotency-key <key>`. →
`references/asa-management.md`.

**8. Diagnose a dead ad or a campaign that never started.** `ads get <id>`, read
`serving_state_reasons`; if that does not explain it, walk up to `ad-groups get <id>` status, then
`campaigns get <id>` status and daily budget. A campaign carries `serving_status` and
`serving_state_reasons` too, and two reasons there have a known fix rather than a diagnosis:
`AUTOMATED_KEYWORDS_REQUIRED_AD_GROUP_MISSING` wants an `ad-groups create --automated`, and
`MISSING_BO_OR_INVOICING_FIELDS` wants the five `--invoice-*` flags on `campaigns update`. All reads.
→ `references/asa-management.md`.

**9. Rule automations.** `automations create --file rule.json --idempotency-key <key>` →
`automations run <id> --dry-run` → `automations runs <id>` to read what it would have done →
`automations update <id> --start`, only after the user has seen that outcome. Dry-run every rule
touching a bid or a budget. For an `add-as-keyword-to` rule, pass the action flags rather than
writing `actions[0].params` by hand — `--target-ad-group`, `--match-type` and `--cpt-bid-type` are
all required and the API has no defaults, and a hand-written block with one key out of place is
accepted with a `200` and then adds keywords to nothing. On `update`, an action flag re-reads the
rule and writes the whole action back, so it overwrites a dashboard edit made in between: say so
first. → `references/asa-management.md`, `### The add-as-keyword action flags`.

**10. Competitor check.** `competitors summary --app-ids <adam-id>,<adam-id>` — **1–5** Apple
App Store IDs. Last full month, every country; no period or country flags exist. Read-only, shares
the analytics pool, slow on a cold cache. → `references/asa-metrics.md`.

**11. Launch many campaigns at once.** One `bulk-create` instead of a loop over workflow 3, for a
whole structure — campaigns → ad groups → keywords/negative keywords/ads. From an Apple Ads template,
convert and read it first; the preview is the review, and there is no undo and no delete for what a
half-right structure creates. From JSON, `--file -` takes the structure on stdin.

```
$ADAPTY asa campaigns bulk-create --from-file <template.xlsx|keywords.csv> --org-id <numeric-org-id> --preview
$ADAPTY asa campaigns bulk-create --file <structure.json> --idempotency-key <run>-bulk
$ADAPTY asa campaigns bulk-status <operation-id>
```

`--org-id` is the numeric `org_id` from `orgs list`, not the `internal_id` UUID `campaigns create
--org` takes — the one command in the surface that wants Apple's number. The command polls to
`success`, `partial` or `failed`; a `partial` leaves the objects that succeeded in place and names the
rest with Apple's reason. `--timeout` ends the polling, never the operation, so read it with
`bulk-status` rather than resubmitting. → `references/asa-management.md`, `### Bulk operations`.

**12. Who changed it.** "Who paused this", "why did the bid move", "what changed last week" — read the
change history before guessing at automations or Apple. One organization and at most 14 days per call;
probe `$ADAPTY asa change-history --help` first, and when it reports no such topic, try
`npx --yes adapty@beta asa change-history --help` once. Its id filters take Apple's numeric ids from the rows, not UUIDs, and
`modified_by` is an Apple user id, not an email. All reads. → `references/asa-management.md`,
`## Change history`.

```
$ADAPTY asa change-history list --campaign-group <uuid> --date-from <YYYY-MM-DD> --date-to <YYYY-MM-DD> [--entity-type Campaign] [--event-type UPDATE] [--fields]
$ADAPTY asa change-history get <detail-id> --campaign-group <uuid>
```

**13. Give a campaign its own paywall.** Users from one campaign, ad group or keyword see a
different paywall or flow — the reason a segment gets made at all, so carry the request to the
placement rather than stopping at the segment. → `references/asa-management.md`, `## Segments`.

1. **Which entities.** Named by the user → resolve each by name (`campaigns list --search`). Picked
   by performance ("my best campaigns") → that is a superlative: name the metric and window, get the
   yes, then take the ids from one ranked `metrics` call (workflow 2). Keywords need their ad group:
   `--keyword` resolves only inside exactly one `--ad-group`.
2. **One segment or several.** Ask, because it decides what the placement can do: one segment per
   campaign lets each campaign get its own paywall; one segment over several campaigns
   (`--campaign a --campaign b`) gives them all the same one. Default to one per entity when the
   user says "each".
3. **Which Adapty app.** `$ADAPTY apps list` — the Adapty app, not `asa apps list`. More than one →
   ask.
4. **Check, then create**, per segment. An empty list is the go-ahead; a match is the segment to
   reuse — say so instead of creating a twin.

   ```
   $ADAPTY asa segments list --app <adapty-app-uuid> --campaign <campaign-uuid>
   $ADAPTY asa segments create --app <adapty-app-uuid> --campaign <campaign-uuid>
   ```

   Name in chat how many segments you will create and their titles, then ask once for the batch.
   Keep the default `[ASA] …` titles.
5. **Read the answer right.** `profile_count: 0` on a new segment is expected — Adapty counts the
   matching profiles afterwards. A count that stays at zero later most often means Adapty has no
   Apple Ads attribution for those users, not that the filter is wrong; send the user to
   https://adapty.io/docs/apple-search-ads rather than rebuilding the segment.
6. **Route it with the `audiences` skill.** It owns adding the segment to a placement: where the
   new audience goes relative to existing segments, the entry shape, and the before/after table
   the user confirms. Hand it the segment id and the placement. No paywall or flow for that
   audience yet? `flow-generator` builds it first.

A `405` on create means the server has not opened segment writes yet — hand the user
https://adapty.io/docs/ads-manager-create-segments (the same segment, from the dashboard), then
continue from step 6 with the id they get there.

**14. Adapty Autopilot.** Any request to set up, check, tune or read the autopilot, put keywords or
campaigns on it, set its target, switch Preview or Live, or explain what it decided: open
`references/autopilot-readiness.md` before any autopilot read or change, and follow its handover to
`references/autopilot-launch.md`, `references/autopilot-review.md` or `references/autopilot-tuning.md`.
Preview is the default and the mode is per app (keyword and budget separately); never switch an app to Live without the user's yes, and use all apps only when they asked. An OK the user gives up front
to named steps or to all of them ("go Live now", "do all three") is the yes for each: run them in
order, each with its own key and read-back, and say once which safeguard it skipped.

**15. Budget advisor.** "Which campaigns should get more budget", "what does the advisor
recommend", apply or dismiss a recommendation, how an applied one did: open
`references/budget-advisor.md` first. It advises once a day and changes nothing until the user
applies one recommendation; the budget autopilot (workflow 14) moves budgets by itself, so never
offer one as the other. Read `summary` → `list` → `get <id>`; apply or dismiss only after naming
each campaign's budget now and after and getting the yes, then run the command `get` printed, with
`--yes` (it pins `--refreshed-at`, and `--resume` or `--abandon` when an apply is unfinished). Over
MCP the apply and dismiss tools have no preview and write on any valid call: build the card from
`get`, and call the tool once, after the yes, with your own `idempotency_key`. A 5xx to a write is
not a no and not a refusal: read `get` and `journal` before anything else. A
`404` "Budget advisor is not enabled for this company" means the company is not in its beta: say
so and stop; never retry it or fall back to a manual budget change unasked.

```
$ADAPTY asa budget-advisor summary
$ADAPTY asa budget-advisor list [--kind <add|move|check|early>] [--confidence <high|medium|low>]
$ADAPTY asa budget-advisor get <recommendation-id>
$ADAPTY asa budget-advisor journal --followups [--date-from <YYYY-MM-DD>] [--date-to <YYYY-MM-DD>]
```

## Anything not covered here

1. This file and its two references are the source of truth for the `asa` surface.
2. `$ADAPTY asa <topic> <command> --help` — exact flag syntax for the installed version.
3. The CLI repo, https://github.com/adaptyteam/adapty-cli (default branch): `README.md`, then
   `skills/adapty-cli/references/cli-commands.md` — both can lag the installed CLI — then
   `src/commands/asa/**`, where a command's own `static flags` declaration outranks any table and
   settles a disagreement between prose and commands.

Do not guess a flag, a command, or a URL path. If none of the three confirms it, say so.

For an Adapty question that is not about the `asa` surface at all — Apple Ads concepts in the
dashboard, attribution, analytics, anything product-side — use the `adapty-docs` skill to find the
page rather than searching the web.
