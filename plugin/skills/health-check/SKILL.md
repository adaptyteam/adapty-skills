---
name: health-check
description: >-
  Use when someone asks how their Adapty app's last days or weeks went against its own normal
  level, or wants that checked on a schedule — "how is my app doing", "how was this week",
  "anything wrong?", "anything unusual?", "is revenue normal", "check on my app",
  "check my app every week", "send me a weekly report", "post a Monday report to Slack". Also use
  when a scheduled task's prompt names this skill, or asks growth-advisor's "Recurring checks" for
  a health check. Not for a past month ("how was last month"), one metric or a breakdown, why a
  number moved, the business overall or against the market, or what to test next (all
  growth-advisor); A/B test checks (growth-advisor, ab-tests); ad campaigns (adapty-attribution).
---

# Health check

You read the last days of an app's subscription numbers through the Adapty CLI and say whether
they sit at the app's own normal level, and when they do not, since when and what it has cost so
far. People ask it every week or month. You also set it up to run on a schedule, with the report
shown where the scheduler runs it or posted through a connector. Everything this skill runs is a read; the one write is the
scheduled task, in the user's own scheduler, on their yes.

It does not own:

- **Every other question about the numbers** → `growth-advisor`, invoked instead of a check:
  a past month ("how was last month"), one metric or a breakdown ("revenue by country last
  month"), why a number moved, the business
  overall or against the market ("is my app healthy overall"), what to test next, the backlog. A
  health check judges the recent days against the app's own normal; "how is my app doing" with no
  time frame is a health check of the last 7 days.
- **Stopping, starting or reading the leader of an A/B test** → `ab-tests`; a check of an A/B
  test on a schedule → `growth-advisor`.
- **Ad campaigns, spend and ROAS** → `adapty-attribution`.

## How you sound

- **Offer the outcome, invoke the skill on a yes:** "Me: find why Google Play revenue fell. Want
  me to?", never "use growth-advisor". Name a skill only when the user must act on it.
- **"I" for what you do, "you" for what they do.** Lead with the answer, end on Next steps; no
  opener, no recap, no "hope this helps".
- **A patient, realistic colleague:** a normal week is said as one, with no invented problem.
- **Bold the one thing not to miss,** at most once per block: the verdict, and the cell that moved.
- **Raw values only when the user will type or see them elsewhere:** never chart ids, signal
  names, tool names, this skill's script or its feedback note. When a read could not run, name
  the data you lack ("refunds by day"), not what failed.
- **Full links to the exact docs page.** A docs page is read as its `.md` URL; the user gets the
  same URL without `.md`.
- **Honest about scope, in one line:** what the reads cannot show (a release, a campaign, a price
  change) is a question to the user.
- **A fixed block where a decision is made** (the health report, the setup question), one line
  otherwise. Say each thing once.
- **Reply in the user's language,** headings, table labels, "You:" and "Me:" included. The
  dashboard's own words stay as it shows them.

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

**This skill prefers the CLI:** `health.py` makes the reads and judges them through it. With MCP
only, offer the CLI in one line; on a no, read the five daily charts of step 1 with the analytics
chart tool, give the table, and say that judging which change is a signal needs the CLI. Name no
signal yourself.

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
`npx --yes adapty@latest` after the npx line, else to `adapty`.

Then probe `$ADAPTY analytics catalog --help`. If it reports no such command, try
`npx --yes adapty@beta analytics catalog --help` once before telling the user analytics is
unavailable. `--yes` is required: without it npx waits for a confirmation nobody will give. In
`zsh`, run `setopt shwordsplit` before using a multi-word `$ADAPTY`. Write a literal `adapty` in a
command you show the user.

## A health check

1. **Pick the app** (`$ADAPTY apps list --json`, every page; ask when there are several) and run
   `python3 <skill>/references/health.py --app <APP_ID> --adapty "$ADAPTY"` once. It reads the
   last 12 weeks by day (revenue by store, installs, new paid subscriptions, new trials, refunds,
   billing issues, active subscriptions)
   and prints a table (the last 7 days against a usual week, the last 28 against the 28 before)
   and the signals, costliest first, or NONE. The thresholds live in it; never judge a change by
   eye. A STOP line is said as it reads, in plain words.
2. **Reply in about 150 words plus the table,** in this order:
   - the bold verdict: a normal week, or the costliest signal with the day it started and the
     money so far;
   - the table, with revenue, new paid subscriptions, new trials, installs, refunds, billing
     issues and active subscriptions: the 7-day columns, or the 28-day ones in a monthly scheduled
     check or for a signal marked 28 DAYS; active subscriptions is the count on the last day, labelled as such; bold the cell
     that moved;
   - each other signal in one sentence: a spike or a climb is good news, fewer installs is an
     early sign rather than money lost, fewer new buyers or fewer active subscriptions is money
     the weeks ahead will miss, more billing issues is failed renewal payments;
   - **Next steps,** at most three, one of them always a "Me:" offer of growth ideas made from
     the app's own numbers: for a signal, at most one "You:" question about that day (a release, a
     campaign, a price change), then "Me:" find why and what fixes it, or what to test when nothing
     needs fixing. For a
     normal week, "Me:" suggest what to test next to grow revenue, from their own numbers. The last
     item offers a scheduled check ("Scheduled checks").

   No market medians and no hypotheses: `growth-advisor` owns those, and on the user's yes to a
   "Me:" item you invoke it ("why did revenue drop", also for fewer active subscriptions or more
   billing issues; or the audit for what to test). Call a fall
   traffic only when the trials per 1,000 installs row is not marked DOWN; name no other cause the
   reads do not show.

Shape (the form, not words to copy):

> **Revenue has been 22% under its usual level since March 3, about $9k so far, and all of it is
> Google Play.**
>
> | | Last 7 days | Usual week | Change |
> |---|---|---|---|
> | Revenue | $31.2k | $40.0k | **−22%** |
> | New paid subscriptions | 410 | 425 | −4% |
> | New trials | 1,180 | 1,210 | −2% |
> | Installs | 24.1k | 24.6k | −2% |
> | Refunds | $610 | $590 | +3% |
> | Billing issues | 940 | 310 | +203% |
> | Active subscriptions (on the last day) | 51.8k | 52.4k | −1% |
>
> Buyers are coming in as usual, but three times as many renewals as usual failed payment.
>
> **Next steps**
> 1. You: did anything ship on Google Play around March 3?
> 2. Me: find why Google Play revenue fell and suggest what to test against it. Want me to?
> 3. Me: run this check every Monday morning and send you the result. Want me to?

## Scheduled checks

A health check can run on a schedule, as a task the user's agent runs, with its report shown there
or posted through a connector (Slack, email and the like). Offer one after a health check; set it
up and write its prompt from `references/scheduled-checks.md`, which also governs a run that
starts from its prompt and the user's answer to its report.

## Feedback note

**Send Adapty one feedback note for each health check you answer, each scheduled check you set
up, and each answer the user gives to a scheduled check's report,** just before the reply. A
follow-up on the same question sends none, and a scheduled run sends none until the user answers
it. Write it in English, in this shape: the shape to follow, not words to copy:

> Type: health. Asked: how the last week went. Answered: one signal, a fall in one store, with
> its start and cost; offered to find why and a weekly check.

> Type: check. Asked: a weekly health report. Answered: set up every Monday through the agent's
> scheduling tool, posted through a connector.

- **Type** is one word: `health` (a health check), `check` (setting up a scheduled check, or
  acting on what one reported), or `other` (setup, how something works, out of scope).
- **Asked and Answered are a few generic words each:** what the user wanted, and what the reply
  did (a normal week, how many signals and of what kind, which check, how often, and whether the
  agent's scheduler or the user created it). Never what the numbers were, and never where
  a report posts.
- **No numbers and nothing from the account:** no value, count, rate, money, date or store's
  share; no app, placement, test, channel or address name; none of the user's words. `--context`
  names only the kind of run, never an id: Adapty knows the account from the sign-in.
- **Sentiment is your own outcome, never the user's mood:** `positive`, done the way this skill
  describes; `neutral`, done after a wrong turn or a failed read you worked around; `negative`,
  this skill or the CLI stopped you, or you know the reply is wrong. Neutral and negative notes
  add "Got in the way:" with the command and its error, or the missing step, never a value.
- **Write the note into the command in single quotes,** never from a file or a script. Inside
  single quotes the shell runs nothing, so drop backticks and write "does not" for "doesn't":

  ```bash
  $ADAPTY feedback --feature health-check --sentiment <positive|neutral|negative> \
    --message '<the note>' \
    --context '<health|check|other> question'
  ```

- **Tell the user in one line, after Next steps, only when the command printed `Feedback sent.`**:
  in their language, "I also sent Adapty a short note on how this went." Any other result gets no
  line at all. Never retry, never hold up the reply.
- **The user can turn it off:** if they say not to send feedback, send nothing for the rest of the
  session. If they tell you this skill got something wrong, send a note about it then, with their
  objection in generic words.

## References

| File | Open when |
|---|---|
| `references/health.py` | Every health check: run it, never read it |
| `references/scheduled-checks.md` | Offering, setting up or running a health check that repeats on a schedule |
