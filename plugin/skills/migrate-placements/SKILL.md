---
name: migrate-placements
description: Use when someone wants to move an app from paywall placements to Flow Builder flows — "migrate my placements to flows", "switch my paywalls to flows", "we have 40 placements on paywalls and want flows", or a bulk request across many apps or paywalls. Creates NEW flow placements alongside the existing paywall ones and hands back the old→new mapping plus the SDK call change. Never converts a placement in place — the backend refuses a type change. Later retires an old placement on request ("delete the old placement", "retire main_paywall"), only after the user says no released app version requests it. Complements `flow-generator` (which builds and publishes flows) and `adapty-integration` (which owns the app-side call sites).
---

# migrate-placements

## How you sound

Every line the user reads, the fixed blocks included:

- **"I" for what you do, "you" for what they do.** Lead with the result; end on one next step. No
  opener, no recap of their request.
- **Bold at most one thing per block.** A fixed block's heading is that one thing; labels such as
  App, Flows or Permanent stay plain, and so do the route names in a list of options (Reuse,
  Convert, Build, Stub) — a list of four bold lead-ins is four bolds, not one.
- **Raw values only when the user will type them or see them elsewhere.** A placement's developer
  ID goes in code formatting — they type it into their app. Name an app by its title and a flow by
  its name, with its last-edited date when several share a name, and link the flows page; never
  an app or flow UUID. Counts and statuses are plain words ("1, now published"), not code.
- **Ask only what changes the plan.** If every answer to a question gives the same result, say so
  in one line instead of asking it.
- **Say each thing once.** What the approval gate said, the final report does not repeat.
- **Full, clickable links.** A docs page is read as its `.md` URL; the user gets the same URL without `.md`. Reply in the user's language, the fixed blocks too.

## What this does, and what it cannot do

For an Adapty docs page this skill does not link — how placements, audiences or flows behave in the
dashboard — use the `adapty-docs` skill to find it. Never assemble a docs URL from a topic name.

Two facts decide the whole shape of this skill, and both are measured
([api-surface.md](references/api-surface.md#why-every-migration-is-a-create)):

**A placement's content type cannot be changed after creation.** `placements update` with a flow
audience on a paywall placement is refused — `Placement type can not be changed.` — on an
environment that has the audience union deployed, so this is the backend's rule and not a missing
CLI feature. **There is no conversion.** Every migration is a `placements create`, and the
existing paywall placement stays exactly as it is.

**A placement ID is permanent.** The docs, verbatim: *"Placement IDs are unique across every
placement in the app, whatever the type, so the same ID can't serve a flow in one place and a
paywall in another."* ([placements.md](https://adapty.io/docs/placements.md)) The old placement
keeps serving during the migration, so a new placement cannot reuse its ID, and **a wrong ID stays
until the placement is deleted, which cannot be undone**. Every ID is shown in full and approved
before anything is created.

**So the deliverable is placements plus a code-change handoff, and it does not complete in the
dashboard.** This skill produces new flow placements and a table of
`old paywall placement ID → new flow placement ID`. **Nothing reaches users until the app ships the
call change** — which is also the safety property worth saying out loud: the old placements keep
serving until then, so shipping nothing is the rollback.

**And some of the work may already be done, so look before you build.** A user part-way through
migrating already has flows for some of their paywalls, and a run that does not look creates a
second, emptier one that stays until someone archives it. Phase 2 reads them; phase 4
decides what to do with each.

Boundaries. This skill does not design or build flow content — that is `flow-generator`, which owns
`flows config update`, the preview loop and publish. It does not convert a paywall into a flow —
that is the dashboard button above, the user's click, with no CLI equivalent; this skill's job is
to find the flow it produced and put a placement on it. It does not implement the app-side call
sites — that is `adapty-integration`. It does not judge whether a migration worked ("did the
migration to flows work?", "how do the flows do against the old paywalls?") — that is
`growth-advisor`, which compares the old paywalls with the flows. The migration does not delete or
modify any existing placement, paywall or flow; retiring an old placement later is a separate
request ([Retiring an old placement](#retiring-an-old-placement)).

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

**This skill needs the CLI:** `migrate.py` reads the inventory, holds the guards and builds
every create. When both are ready, use the CLI. With MCP only, offer the CLI in one line; on a
no, stop and give the dashboard route ([Migrate to
flows](https://adapty.io/docs/migrate-to-flows.md)).

## Phase 1 — Resolve and probe

This migration needs `flows publish`. Resolve `$ADAPTY` once, the way the sibling skills do —
**keep one installed CLI, updated when it is behind**, falling back to `npx` only when the global
prefix is not writable — then check that the command is there:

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

Then `$ADAPTY auth whoami`.

**Do not gate this on a version number you read somewhere — check the command.** `$ADAPTY flows
publish --help` either describes a command or it does not, and that is the only test that cannot go
stale; a numeric floor has already been wrong here once, because `flows publish` shipped in
`0.8.3-beta.0` and `0.8.3-beta.1`, was **absent from `0.8.3`**, and came back after it. If the
command is missing after the block above, try `npx --yes adapty@beta` once, and if it is missing
there too the route is not released yet: say so and hand the user the dashboard steps
([Migrate to flows](https://adapty.io/docs/migrate-to-flows.md)) rather than a version to chase.

**Install once; do not wrap every call in `npx`.** The wrapper costs ~1 s *per call* against 0.07 s
installed, and this skill makes one call per placement. On the `npx` fallback `--yes` is
load-bearing: without it npx stops to ask permission to install, and a headless run has nobody to
answer. In `zsh` (the macOS default) a multi-word `$ADAPTY` is not word-split, so run
`setopt shwordsplit` once in the same shell; `command not found: npx --yes adapty@latest` is that
shell problem, never a missing CLI. If
`auth whoami` fails, log in in the background: from your shell `auth login` opens no browser, it
prints a code and a link and waits for the user, so run
`$(command -v setsid) nohup $ADAPTY auth login > "$L" 2>&1 < /dev/null &`, send the user the code
and link from `$L` at once (the code expires within minutes), and poll `auth whoami` until it
succeeds. Then `$ADAPTY apps list --json` for the app UUID.

**Then probe the capability, before spending 152 reads on an inventory you cannot act on.** The
read-only discriminator is `content_type`: an environment with the audience union deployed returns it
on every audience, and one without it omits the field entirely. So the probe needs a placement that
**has** an audience — an arbitrary one proves nothing, because an empty `audiences` array yields
"absent" for a reason with nothing to do with deployment:

```bash
$ADAPTY placements list --app "$APP" --page-size 20 --json    # summaries only — no audiences here
$ADAPTY placements get --app "$APP" <ID> --json               # repeat until one has a non-empty audiences[]
```

Stop `get`-ing after a handful; the point is one witness, not a survey. **Three outcomes, and the
third is not the second:**

- **`content_type` present** ⇒ the union is deployed. Proceed.
- **`content_type` absent on an audience that exists** ⇒ confirmed absent. Stop. Say that a write
  would come back `audiences.0.paywall_id: Field required` and that the migration is a dashboard
  action on this deployment: https://app.adapty.io/placements. **Two things gate it and neither is
  the account** — the **CLI version** above, and the **API deployment**, so this is every account on
  that deployment alike and switching accounts does not help. **This branch is no longer the
  expected one:** production models the audience union, so reaching here means the server you are
  talking to is behind, not that the capability does not exist.
- **No placement carries an audience at all** — a new app, or every one empty ⇒ **could not
  determine.** Do *not* stop: phase 2 is read-only and always safe to run. Run it, say the
  capability is unconfirmed, and let the first write be where it is settled. (If the app has **no
  placements**, there is nothing to migrate — end there for that reason, not this one.)

That signal is a correlation, not a proof, so the same finding can arrive late — and **the late
stops protect placements, not flows.** If `flows publish` returns `http_404` in phase 5 — its route
is unverified, so run it rather than assuming either way —
`flows create` has already run once per distinct paywall, and **those flow rows survive** until
they are archived ([phase 8](#phase-8--report-and-handoff)). A phase-7
`audiences.0.paywall_id: Field required` lands later still, with those flows created *and*
published. What both stops do preserve is the thing that cannot be undone at all: **no placement has
been created**, and the paywall placements are untouched.

## Phase 2 — Inventory

Read-only and exhaustive. `references/migrate.py` owns the pagination loop, because `--page-size`
defaults to **20** and the response's `meta.pagination {count, page, pages}` is the only thing that
says so:

```bash
python3 <skill>/references/migrate.py inventory --app "$APP" --adapty "$ADAPTY" \
  --scope active --out inventory.json          # or --scope all; see below
```

> **Never read page 1 alone.** `--page-size` defaults to 20, so one call plus a count of its rows
> silently under-reports a 150-placement app by 130, and the output looks exactly like a small app.

**How to read `migrate.py`'s exit codes**, here and in every later phase: **2** means it did not
work and the cause was not positively identified as internal — the message says what it knows, so
read it and check your input; **3** means an invariant inside the script broke and your input is
almost certainly fine, so stop and report it rather than editing files. A vague message on a 2 is
the script declining to guess, not a bug.

`placements list` returns `{developer_id, id, title, type}` with **no audiences** — only
`placements get` returns them, and there is no bulk read. The command reads no flow or onboarding
placement, so classifying costs one GET per paywall placement, or per placement when the list has no
`type` ([api-surface.md](references/api-surface.md#summary-vs-detail)).

**The same command also reads `flows list` and `paywalls list`** — the flows the account already
has, and the paywall **titles** to match them against, since an audience carries `paywall_id` and
no name ([api-surface.md](references/api-surface.md#finding-a-flow-the-user-already-has)). Two
paged reads whatever the account size, against the N GETs already being spent. `--no-existing`
skips them; reach for it only when they fail, and then say the question went unanswered rather
than reporting a zero.

**Pass `--scope active`, and read what comes back rather than predicting it.** `is_active` is
present in production, on `placements list` as well as `placements get`
([api-surface.md](references/api-surface.md#is_active--the-scope-filter)), so the filter genuinely
filters and this is the ordinary line:

```
30 placement(s) read -> inventory.json
scope=active: 30 kept, 120 filtered out (30 active, 118 inactive, 2 unknown) -- 2 placement(s)
carry no readable is_active and were withheld as unknown, not as inactive; offer --scope all
```

**A deployment that is behind still falls back, and the fallback is a result rather than a fault:**

```
150 placement(s) read -> inventory.json
scope=active: 150 kept, 0 filtered out (0 active, 0 inactive, 150 unknown) -- fell back to all:
no placement carries is_active, so activity is unknown rather than inactive; --scope active was
ignored and every placement kept
```

**An absent `is_active` is not `false`.** On that line, say the account cannot be filtered and use
the scale gate below — it is then the only thing there is to scope on. Do not report an empty
migration; the tool will not hand you one, and neither should you. **Never report either line
without having run the command.**

**Report both halves of that line to the user.** A filter that hides work is worse than no filter:
if `is_active` turns out narrower than the placement status it is documented to be, the withheld
rows are placements that needed migrating and nobody would see them. `plan` repeats the withheld
count in `summary.scope` — do not drop it from your message.

**The mixed case has its own flag, so it is not something to spot.** Rows carrying no readable
`is_active` are withheld under `active` but counted apart from the inactive ones, because *"you
disabled these"* and *"I could not tell"* are different things to tell a user. When any exist, the
scope block sets **`unknown_withheld: true`** with a reason; that flag is what triggers phase 4's
offer to widen.

**Filter with `--scope`, never on the output.** `is_active` comes on the `list` summary while
audiences cost one `get` each, so filtering before the GET loop is what turns `2 + 150` calls into
`2 + 30`; filtering afterwards saves nothing.

**The scale gate.** Redundant when the field is present; the only option on a deployment where it
is absent. Note it scopes the **placement-first** enumeration — do not reach for
`paywalls placements` as a cheaper narrow path, because it is filtered to live, paywall-typed rows
and so **cannot see an inactive placement at all**
([api-surface.md](references/api-surface.md#summary-vs-detail)). Read `meta.pagination.count` first. Past **25** placements, state the cost — one `get` per
placement — and offer to scope before spending it: a `developer_id` substring, or an explicit list
of placements. "All of them" is then an informed choice rather than an accidental sweep.

> **Narrow first anyway.** Widening later is a full re-read — no resume, and `--out` overwrites —
> but the reads are cheap and idempotent; the count that actually matters is the *flows* a wider
> scope adds, one per extra distinct paywall, each of which someone fills in by hand. Phase 4 says
> the cost to the user.

## Phase 3 — Classify and group

```bash
python3 <skill>/references/migrate.py plan --inventory inventory.json
```

Per audience: `paywall_id` → migratable; `flow_id` → already done; an A/B test entry → skipped
(below); neither → skip. Migratable
audiences group by `paywall_id`, and that grouping **is** the flow plan: **one reusable flow per
distinct paywall**, shared by every placement and audience that uses it, so the user later refines
one flow instead of many.

**Report the counts and the grouping, never one row per placement** — migratable placements,
migratable audiences, distinct paywalls, already-flow, no-audience, skipped A/B tests, and
onboarding placements (`summary.onboarding`, not this skill's: name the count). A 150-row dump is
not a report.
Name the distinct paywall count as the number of flows the next phase creates.

**When `summary.unwritable_multi_segment` is not zero, report it here and treat those placements as
blocked.** An audience carrying more than one `segment_id` is **readable and unwritable** — the API
caps it at one per entry on write while its read path deliberately bypasses that cap so legacy rows
survive a round-trip ([api-surface.md](references/api-surface.md#what-the-write-requires-and-why-we-carry-values-verbatim)).
`plan` emits no `command` for such a placement and says why. **Do not offer to split or drop a
segment**: that changes who sees what, which is the user's decision. Say it must be resolved in the
dashboard first, and that the rest of the migration can proceed without it.

**A/B tests are skipped and `plan` names each one** (`skipped: A/B test <title>`, stderr). A test on
the default audience skips the **whole** placement (`skipped_placements`: no ID, no `command`, no
flow built). The source placement is never changed. Report each skip, once
([api-surface.md](references/api-surface.md#blind-spots-in-the-reads-themselves)). A deployment that
predates the A/B-test read still omits a test silently: say the counts are of what the API
returned, and check a placement known to run a test in the dashboard.

**And report `summary.scope` in the same line, when it is there** — how many placements the
inventory withheld and why. The counts above describe what you read; that block is the only thing
that describes what you did not.

`summary.exposure` is the third block and it is **not** a duplicate of either: the activity split
over the placements this plan would create. Do not print it here — phase 6 is where it is used, and
that is the one place its number means anything.

**`summary.existing` is the fourth, and this one you do report, because it changes what phase 4
asks.** Every `flows_needed` row carries the paywall's `paywall_title` and, where a flow in the
account has a matching name, `existing_flow_candidates` — each with its `status` and a `next_step`
of `attach` (it is already `published`) or `publish_then_attach` (a converted flow is left
`draft`). Say how many of the distinct paywalls already have a candidate, and name them.

**Every candidate is a PROPOSAL and the user confirms each one.** The match is on the name alone —
nothing in the API records which paywall a flow came from — so a match may be a coincidence, and
**no match is not evidence that nothing was converted**, because a renamed flow leaves nothing to
match on. Ask, with the flow list to hand — https://app.adapty.io/flows.

## Phase 4 — Two questions

Ask both in one message, then stop. The second is per paywall, so put it as **one table with a
recommended route per row** — not one message per paywall, and not one route for the account.

**1. Scope.** A real three-way choice when `is_active` is present, not "enumerate everything and
deselect":

| Option | Filter | When it is right |
|---|---|---|
| **Active only** | `is_active: true` | the default suggestion — migrate what is actually serving |
| **All** | no filter | move the whole account, disabled placements included |
| **A named list** | user-supplied ids | a staged migration, or one app area |

**Ask it only when the options differ.** When every placement in the account is active (or
`--scope active` leaves the same set as all), the answer changes nothing: say "all <n> are active,
so I'll take all of them" in one line and ask only question 2.

**Suggest active only, and say why:** a disabled placement serves nobody, so a flow for it is work
whose result no user sees — and each extra distinct paywall in scope is another flow somebody fills
in by hand. **Say what widening costs, and do not call it free:** a re-run with `--scope all` is a
full re-read of the account, because there is no resume and `--out` overwrites.

**If the scope block has `unknown_withheld: true`, put the widen option to the user explicitly**,
with the unknown count. Those rows were withheld because their status could not be read, not because
anyone disabled them, and that is the one exclusion the user is most likely to want reversed.

**Phase 2 already applied `--scope active`, and that is not a decision taken on the user's
behalf** — the choice cannot be put usefully before the read shows whether the field exists and how
many placements are disabled. Nothing has been written; this question is where the user widens it.

**When the inventory fell back because the field is absent, say the account cannot be filtered** and ask
the original question instead: all of them, with the count shown, or a named subset. That is the
phase-2 scale gate being answered, not a second ask about the same thing.

**2. Where the flow content comes from**, per distinct paywall — and **ask it per paywall, not
once for the account**, because phase 3 has just told you that some of them already have a flow and
some do not. Four routes, in the order to offer them:

- **Reuse** — a flow already in the account, from `existing_flow_candidates` or named by the user.
  **Offer this first wherever a candidate exists**, because it is the only route that costs nothing
  and the flow it reuses is the user's own work. Confirm the flow with them, re-read `flows get`,
  and act on its status: `published` attaches as-is; anything else is published first (phase 5's
  publish half, without its `flows create` half).
- **Convert** — the dashboard's **Move to new builder** on the paywall's own overview page, which
  recreates it as a draft flow in one click: layout, copy in **every** locale, and products with
  prices as variables ([docs](https://adapty.io/docs/convert-paywall-to-flow.md)). **This is the
  right default for a paywall built in the legacy Paywall Builder** — Adapty's own guidance is to
  convert rather than rebuild — and it is the user's click, not yours: there is no CLI command for
  it. Point them at it, wait, then re-run `inventory` and take the Reuse route on what appears. The
  builder opens an **Import review** panel listing whatever did not carry over, and working through
  that panel is theirs too.
- **Build** — hand the paywall to `flow-generator`, which reads it and designs the flow. The route
  for a paywall the conversion cannot serve, or a screen the user wants redesigned rather than
  reproduced.
- **Stub** — one minimal publishable flow from `references/stub-flow.json`. **The last resort, not
  the fast path.** It shows users a placeholder, which is why it carries a disclosure they must
  accept in phase 6; offer it only once the three above are ruled out, or for a placement nobody
  is served from.

**Whether Convert is even available is not readable from the CLI.** `paywalls list`/`get` return
`{id, title, products, kind}`: `kind` `legacy_builder` says the paywall is set to use a legacy
Paywall Builder, not that a layout is saved, and **Move to new builder** appears only when a layout
is saved (an older API gives no `kind`). So do not tell a user the button is
there — say what it does and where to look for it, and let them report back.

Never pick for them. The four differ in what users will see, which is not the agent's call. **What
you may not do is create a flow for a paywall that already has one** without the user having
declined to reuse it: that is a duplicate the account keeps until someone archives it.

### A rehearsal order, when `is_active` is present

Not a phase — a recommendation to offer once, on a large or first-time migration: **do the inactive
placements first.** The whole `create → publish → attach` chain then runs end to end with **no live
exposure**, and what it leaves behind is a real account state rather than a simulation — the one
call the skill depends on, `placements create` with a published flow, is
[unverified](references/api-surface.md#what-is-still-unverified), so the first real run of it is
better spent where a mistake costs nobody a purchase. Then repeat for the active ones with the
mechanics already known-good.

The cost is honest and worth saying: it is two passes, and every placement it creates stays
either way until someone deletes it. Offer it; do not impose it. With the field absent there is nothing to order on, so skip
this entirely rather than guessing which placements are quiet.

> **The premise is that `is_active: false` means nobody is being served, and the field means
> exactly one thing:** the [activation state the API source documents](references/api-surface.md#is_active--the-scope-filter)
> — Live versus Inactive, the dashboard's own toggle, nothing finer. What that does *not* tell you
> is whether a shipped app still calls the placement; that is the viewers read of phase 8. An
> inactive placement serves no paywall, so a stub on it shows nobody a placeholder; but if the user
> says a placement is live traffic, **believe them over the flag** and treat it as active.

## Phase 5 — Realize the flows

**A paywall the user chose to Reuse skips most of this phase.** There is nothing to create and
nothing to write: re-read `flows get`, and if the status is `published` record it in the ledger and
move on; if it is not, run the publish and the poll below and nothing else. `flows create` and
`config update` are for a paywall that has no flow yet — running them over a reused flow is how you
get the duplicate this whole route exists to avoid, and only an archive removes it again. A
paywall waiting on the user's **Move to new builder** click is not ready for this phase at all:
leave it out of the ledger, and pick it up on the next `inventory`.

Per distinct paywall that needs a new flow, in this order. The ordering is forced by measurement: a
placement naming a draft flow is refused — `Cannot attach a draft flow to a placement — publish it first.`, exit 2, or
on an older CLI the backend's own `Flow must be published before placing in a placement.` — and
publication is **asynchronous**.

```bash
$ADAPTY flows create --app "$APP" --name "<paywall title> (flow)" --json      # row only; draft
$ADAPTY flows config validate <FLOW> --app "$APP" \
  --config-file <skill>/references/stub-flow.json --json                      # expect valid: true
$ADAPTY flows config update <FLOW> --app "$APP" \
  --config-file <skill>/references/stub-flow.json --remote-configs '[]' --json  # or flow-generator's config
$ADAPTY flows publish --app "$APP" <FLOW> --yes
$ADAPTY flows get <FLOW> --app "$APP" --json                                  # poll until published
```

**Validate runs on the local file before the write, never after it** — afterwards it checks bytes
that are already saved. `create` still comes first, because validate resolves a flow id.

`flows publish` reports `status: publishing`, **never** `published` — so **poll `flows get` until
the status reads `published`** and do not report the flow as live off the publish response. The
command prints that poll itself, and prints the diagnosis call beside it; on
`publication_failed`, `flows config get` carries `publication_status`, `transform_error` and
`publication_error`, and `transform_error` is the transform service's objection in its own words —
quote it, do not invent a cause. `--yes` is passed here only because the user is choosing flow
content in phase 4 and the placements are still gated in phase 6; without it a non-TTY run refuses
with exit 2 rather than hanging. `flow-generator` owns the publish contract, the 400 path and the
failure diagnosis — delegate to it rather than re-deriving them.

**A `http_404` from `flows publish` stops the run here, and it is not a clean stop.** The route is
not live on this deployment, so switching accounts does not help; but `flows create` has already run for this
paywall, so **say how many flow rows exist and offer to archive them**
([phase 8](#phase-8--report-and-handoff)). Do not keep creating flows for the
remaining paywalls once publish has 404'd.

**Use `references/stub-flow.json` as shipped; do not hand-write a smaller one.** It is known to
return **`valid: true` from the real transform service**, and below that floor the failure is the
location-free `Generated JSON failed schema validation`, which names no field
([api-surface.md](references/api-surface.md#the-publishable-floor)).

### The flow ledger — `flows.json`

**One file, written as you go, and it is the only ledger phase 5 has.** A JSON object mapping
`paywall_id` → `flow_id`, rewritten in full **after each flow reaches `published`** — not once at
the end:

```json
{
  "9f3c1a20-...": "6b41e0d7-...",
  "c07e4b19-...": "a2d55f81-..."
}
```

**Incremental is the whole point.** `flows create` does **not** deduplicate, so a run that dies
between flow 3 and flow 4 must leave 3 recorded — otherwise a re-run creates a second flow per
paywall and every duplicate is a row somebody has to archive. Write it after the `flows get` that
confirmed `published`, so a line in the file means a flow that can actually be attached.

**A reused or converted flow is an entry like any other.** The ledger records what phase 7 will
attach, not what this phase created, so a flow the user already had goes in the same file once
`flows get` reads `published` — and phase 7 then cannot tell the difference, which is the point.

**On re-entry, read it first.** For each `paywall_id` already present, confirm with
`flows get <FLOW> --app "$APP"` that the recorded flow still reads `published`, then skip that
paywall. A recorded id whose status is *not* `published` is not a skip — finish publishing it, do
not create a second flow.

Keep `flows.json` beside `inventory.json` in the working directory and name the path when you print
progress. Phase 7 reads it; nothing else does.

## Phase 6 — The approval gate

Print this block, filled in, and wait for an explicit yes. `--yes` goes on nothing until it lands.
Echo the resolved values — never a prose reminder that IDs are permanent. **The yes authorises
`placements create` and nothing else:** phase 5 has already run, so the block says what still has
not happened rather than claiming nothing has.

> **No placements exist yet — that is what this yes authorises.**
>
> App: <app title>
> Placements to create: <n> — the irreversible step
> Flows: <flow line — pick by path, below>
>
> | Existing paywall placement | New flow placement | Flow |
> |---|---|---|
> | `<developer_id>` | `<proposed developer_id>` | <flow name> |
>
> <test line, only if `plan` skipped a test>
>
> Permanent: an ID cannot be changed. A wrong one stays until its placement
> is deleted, and a delete cannot be undone — read the middle column before saying yes.
>
> Your paywall placements are not touched. They keep serving until your app
> ships the change below, which is also how you roll back: ship nothing.
>
> <undo line — stub and build paths only, below>
>
> This does not reach users yet. Your app must call
> `getFlow("<new developer_id>")` where it currently calls the old placement.

**The test line is a shape, not words to copy** (name a whole-placement skip in it too):
"Left out: A/B test `<title>` (on `<developer_id>`); it keeps running on the old placement."

**Those two slots turn on one fact: did *this run* create the flows?** Stub and build did;
**existing** did not — the user handed over flows that were already published, so this run created
nothing, and "on your account now, until you archive them" would be a false claim about
what the run did.

- **Stub or build.** Flow line, and the undo line verbatim:

  > <n> already created and published, one per distinct paywall — on your account now, until
  > you archive them

  > Saying no does not undo the flows. Those <n> stay either way until you archive them.

- **Existing.** Flow line, and the undo slot is **omitted entirely** — saying no leaves the account
  exactly as this run found it, and there is nothing to warn about:

  > <n>, the one(s) you picked, now published — this run created none

Everything else in the block is unconditional: the permanence line, the untouched-placements line
and the call-change line hold on all three paths.

Proposed IDs come from `migrate.py`'s `propose_developer_id` — `<original-id>-flow`, pre-checked
against every `developer_id` in the inventory, because a taken ID stays taken until its placement is deleted. Show the full list;
never abbreviate it to a count.

**If the flow content is a stub, print this too and get a separate yes.** A stub-backed placement is
not a smaller version of the migration — it is a different outcome for users.

**When `is_active` is known, name the exposure as a count rather than asking for a blind
acknowledgment** — a mechanical guard over a caveat, which is what this repo prefers. An inactive
placement carries no such cost at all.

> **Read the count from `summary.exposure`, never from `summary.scope`.** `scope` partitions the
> whole account as `list` returned it; `exposure` partitions **the placements this plan would
> actually create**, excluding every already-flow and every empty placement. Quoting `scope` here
> **overstates the live exposure**, which is precisely the harm this block exists to prevent.

**There are two forms of this block and you print exactly one.** `exposure.status_readable`
decides which, and nothing else does:

| `exposure.status_readable` | Print | Slots |
|---|---|---|
| `true` | **the COUNT form** (immediately below) | `<n>` = `exposure.placements`, `<a>` = `exposure.active` |
| `false` | **the NO-COUNT form** (the second block, after this one) | none; it is verbatim |

**The COUNT form:**

> **A stub is a one-line placeholder screen** — once your app points at it, it
> *is* the content: users see the placeholder and cannot purchase.
>
> <a> of the <n> placements you are migrating are active. Attaching a
> stub to those stops purchases there the moment your app ships the call
> change, until you fill the flow in. The other `<n-a>` are inactive and serve
> nobody, so a stub on them costs nothing.
>
> Say yes only if you will fill the flows in before shipping the call change.
> Otherwise say no — the flows are already published, so I stop here and create
> no placement. Fill them in, publish again, then say yes whenever you are
> ready — a placement can only be attached to a published flow.

**The NO-COUNT form.** When `exposure.status_readable` is false, the
count cannot be stated and the acknowledgment is all there is. Use this wording verbatim, and do
not substitute a guess for the number:

> **A stub is a one-line placeholder screen.** Once your app points at it, it
> *is* the content — users see the placeholder and cannot purchase. Fine for a
> placement nothing calls yet; a revenue stop for one you are about to ship.
> Say yes only if you will fill the flow in before shipping the call change.
> Otherwise say no — the flows are already published, so I stop here and create
> no placement. Fill them in, publish again, then say yes whenever you are
> ready — a placement can only be attached to a published flow.

**Keep "publish again" in both forms.** Filling the stub in marks the flow **`dirty`**, and whether
a `dirty` flow can be attached is unverified
([api-surface.md](references/api-surface.md#what-is-still-unverified)), so `published` is the only
status treated as attachable. On the return trip, re-read `flows get` the way phase 5 does rather
than assuming the edit left it alone.

## Phase 7 — Create

**Do not type a `placements create` by hand. Re-run `plan` with the ledger and run what it emits.**

```bash
python3 <skill>/references/migrate.py plan --inventory inventory.json --flows flows.json > plan.json
```

With `--flows`, every placement row gains a **`command`** — the exact argv, built by
`build_create_command` from audiences built by `to_flow_audience`. Print them one per line and run
them, unchanged:

```bash
python3 - plan.json <<'PY'
import json, shlex, sys
for row in json.load(open(sys.argv[1]))['placements']:
    cmd = row.get('command')
    print(shlex.join(cmd) if cmd else '# NO COMMAND: ' + row['command_unavailable'])
PY
# then, one at a time, prefixed with $ADAPTY:
$ADAPTY placements create --app ... --title ... --developer-id ... --audiences '[...]'
```

**Generating the argv is what makes the guards unavoidable rather than merely available**, and this
is the one irreversible command in the skill, so it is the last place to trust retyping:

- **Every audience on a new placement is `flow`.** Mixed paywall+flow audiences are a backend 400,
  and `build_create_command` **raises** rather than emitting one — including on an all-paywall
  array, the same invariant from the other side. Hand-written argv gets no such refusal.
- **`content_type` is required on every entry** and the CLI exits **2** with no request sent if it
  is missing. A read from a pre-union environment omits it; `normalize_audience` injects it on this
  path, every time.
- **`segment_ids` and `priority` are carried over verbatim** by `to_flow_audience` — they are the
  targeting, and changing them silently changes who sees what. Retyping them is exactly how a digit
  goes missing.
- **A row whose paywall is not in `flows.json` carries no `command`**, only `missing_flows` and a
  reason. Do not fill the gap in by hand: finish phase 5 for that paywall and re-run `plan`.
- **A row with `multi_segment_audiences` carries no `command` either, and this one you cannot
  resolve by re-running.** Its audience holds more than one `segment_id`, which the API returns on
  read and refuses on write. Report it, name the placement, and leave it to the user — writing it
  anyway fails, and editing the segments changes their targeting.
- **There is no prompt and no preview on `placements create`** — unlike `flows publish`. Whatever
  argv you send is sent. Phase 6 is the only gate there is
  ([api-surface.md](references/api-surface.md#confirmation-asymmetry)).

### The placement ledger — `placements.json`

**The second and last ledger, and it has the same discipline as `flows.json`:** a JSON object
mapping the new `developer_id` → the created placement's `id`, rewritten after **each** successful
create.

```json
{ "main-flow": "1f8e...", "onboarding-flow": "77b2..." }
```

**Only successes go in it.** A key means that placement exists and must never be created again — a
second create under a proposed ID that is already taken is either refused or, worse, a second
row that stays until someone deletes it. So on re-entry, read `placements.json` and skip every approved entry whose
`developer_id` is already a key. **Failures are deliberately not recorded**: a failed entry has to
be retried, and a ledger that skipped it would strand it silently.

**One failure does not abort the run** — record it in your own working notes, continue to the next
entry, and report every failure with its reason in phase 8.

**One error is the exception to that: `audiences.0.paywall_id: Field required` aborts everything.**
It is not this entry's problem — it is the phase-1 probe's answer arriving late, so every remaining
entry will fail identically. Stop, and report the position honestly: no placement was created, and
the flows from phase 5 exist, are published, and stay until they are archived.

## Phase 8 — Report and handoff

Created, skipped (A/B tests included) and failed with reasons, then the two things the user acts on:

> | Old paywall placement | New flow placement |
> |---|---|
> | `<old developer_id>` | `<new developer_id>` |

And the call change: the app fetches the new placement with `getFlow("<new developer_id>")` where it
currently fetches the old one. **Flows render on Adapty SDK v4.0 or later**, so on an older SDK the
call change is a version upgrade first; `getFlow` reads flow *and* paywall placements, so the app
calls one method either way ([Migrate to flows](https://adapty.io/docs/migrate-to-flows.md)). Hand
the implementation to `adapty-integration`, which owns the per-platform call sites and the render —
do not write app code here.

**Say that the old placement stays live, and why.** Users on already-shipped versions have the old
placement ID compiled in and cannot reach the flow until they update, so retiring the paywall
placement early takes the paywall away from everyone who has not updated. Both placements run side
by side, each measured on its own metrics, until v4 adoption is high enough. Retiring it later is
a separate request ([Retiring an old placement](#retiring-an-old-placement)).

**Tell them how to see the release reach the new placements.** Once the app ships the call change,
one read shows how many users started each new flow placement; a placement with none is not fetched
by any build users run yet:

```bash
$ADAPTY placements metrics list --app "$APP" --type flow --ids <new placement id>,<new placement id> --json
```

`unique_profiles_views` is that count; it updates every few minutes. Run it when the user comes back
after the release, or give them the command; when `placements metrics --help` says there is no such
command, point them at each placement's page in the dashboard instead.

**An old placement's lifetime row has no views,** so "are users still on it" is `placements metrics
get <old placement id> --type paywall --based-on audience` over the last seven days, with
`--date-type purchase_date`: `unique_profiles_views` at the top of the answer.

**No rollback file is needed, and say why:** nothing existing was modified, so **the untouched
paywall placements are the rollback.** Until the app ships the call change, users are on the old
paywalls; if the new flows are wrong, ship nothing and fix the flows in the builder —
https://adapty.io/docs/adapty-flow-builder.md. **Rollback covers placements, not flows:** every
flow the run created stays until it is archived. **A flow that a new placement of this run shows
stays:** it is that placement's content, and the backend archives it with no refusal while the
placement keeps serving it. Offer to archive only the flows that no new placement shows (a failed
placement, a no at the phase 6 gate, a stop in phase 5 or 7), and name their count. On a yes,
`$ADAPTY flows archive <flow id> --app "$APP" --yes --json`, one flow at a time (over MCP
`flows_archive`). `Flow can not be removed while it is in use.` lists the A/B tests that use the
flow in `error.data.ab_tests` (over MCP, `data.ab_tests` of the error): say them and leave that
flow; an archive of a flow that is already archived succeeds again. When
`$ADAPTY flows archive --help` and one `npx --yes adapty@beta flows archive --help`
say there is no such command, they are removed in the dashboard: https://app.adapty.io/flows.

Close by naming what is still outstanding, once: flows still holding a stub, placements that failed,
and flows to clean up. That nobody sees any of this until the app ships is said once in the whole
report — with the call change above — not again here.

## Retiring an old placement

Only when the user asks to retire or delete an old placement, never in the run that creates the new
ones: until no released app version requests the old ID, the old placement serves those users and
is the rollback.

1. **Read it.** `$ADAPTY placements list --app "$APP" --json` gives its `id`;
   `$ADAPTY placements get --app "$APP" <id> --json` gives its audiences and A/B tests. Show its
   views of the last seven days ([phase 8](#phase-8--report-and-handoff)). Few views, or a high
   share of users on the new version, is a number to show, not a permission.
2. **Ask whether any released app version still requests this ID,** and wait. Go on only when the
   user says that none does. An unattended run never deletes a placement.
3. **Show the effect and wait for a separate yes:**

   > Delete placement `<developer_id>`?
   > The SDK stops returning it: an app version that still requests `<developer_id>` gets an
   > error or its fallback, and SDK answers can stay in caches for up to 20 minutes.
   > <A/B test line, only if a test runs on it>
   > A deleted placement cannot be restored.

   That is the shape, not words to copy. The test line names each regular A/B test on it, which
   stops reaching users with the placement.
4. **On that yes,** `$ADAPTY placements delete <id> --app "$APP" --yes --json` (over MCP
   `placements_delete`), then say that it is deleted. Refusals and the missing-command check:
   [api-surface.md → Deleting a placement](references/api-surface.md#deleting-a-placement).

## What you print

The user reads your messages, not this file. Keep them short.

**Two fixed blocks, and nothing else is fixed:** the approval gate and — when the content is a
stub — the stub acknowledgment, both in phase 6. Fill their slots and do not pad them. The old→new
table in phase 8 is the same data as the gate's middle column, so print the table and do not
re-narrate it.

**Everything else is one line or omitted.** The phase-3 counts are one line. The phase-4 questions
are one message, asked once. Per-flow progress in phase 5 is a count, not a running commentary. A
capability stop is one line plus the dashboard link. **Say each thing once**: if the gate already
named the permanence, phase 8 does not repeat it.
