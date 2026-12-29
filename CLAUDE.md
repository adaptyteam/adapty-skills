# CLAUDE.md

Guidance for working in this repository. Keep it short: it loads into every session.

**This file holds standing rules only.** Evidence, test rounds, measurements and dated findings
go in the PR body, never here and never in a file. When a finding changes a rule, update that
rule's one line here and put the evidence in the PR. Read the PR that set a rule (`git log -S`)
before changing it.

## What this repo is

Portable, Claude-style skills for agentic CLIs (Claude Code, GitHub Copilot CLI, OpenAI Codex,
Gemini CLI), all shipped in one plugin, `adapty-skills`:

| Skill | Does |
|---|---|
| `ab-tests` | Runs the life of a regular paywall or flow A/B test through the CLI's `ab-tests` topic: plan, create, update, start, stop, replace, archive |
| `adapty-attribution` | Answers campaign-performance questions from Adapty Attribution through the CLI's read-only `attribution` topic |
| `adapty-docs` | Routes any Adapty question to the right docs index and page; the fallback every other skill uses for a URL |
| `adapty-mail` | Operates Adapty Mail through its MCP server: connects it, launches email flows, reads results |
| `adapty-integration` | Integrates the Adapty SDK into a mobile app end to end, including migrations from other purchase systems |
| `ads-manager` | Operates Apple Search Ads through `adapty asa` |
| `audiences` | Creates or reuses segments and adds them as placement audiences |
| `flow-audit` | Read-only: is this Flow Builder flow ready for production |
| `flow-generator` | Reads, transforms, builds and writes Flow Builder configs; attaches a published flow to a placement |
| `growth-advisor` | Reads the app's subscription numbers through the read-only `analytics` topic and its prices through `product-prices`, and returns hypotheses to A/B test |
| `health-check` | How the last days went against the app's own normal level, also as a check that runs on a schedule |
| `intent-index` | Gives each Intent Index segment its own prices: a copy of the flow or paywall the user picks per segment, with copied products, live on its audience or A/B tested first |
| `migrate-placements` | Moves an app from paywall placements to flow placements, by creating new ones; deletes an old one only when the user explicitly asks |
| `onboarding-teardown` | Growth hypotheses for an onboarding sequence; touches nothing |
| `paywall-compliance` | Read-only: would the App Store or Google Play reject this paywall or onboarding, or a regulator object, from a flow, screenshots or the app's code; `flow-audit` runs its checker |
| `paywall-teardown` | Conversion hypotheses for a paywall screen; touches nothing |
| `purchase-testing` | The first sandbox purchase and every failed one |
| `refund-saver` | Runs Refund Saver through the CLI's `refund-saver` topic or its MCP tools: store readiness, the switch, store and per-user preferences, consent policy, troubleshooting |
| `retention-messaging` | Runs Apple Retention Messaging through the CLI's `retention-messaging` topic or its MCP tools: setup status, URL and performance test, messages, their status and numbers, audiences and A/B tests of an audience |
| `store-connection` | Connects an app to the App Store and Google Play through the CLI's `stores` topic only: status, keys by file path, notification URL and topic, key check, test notification |
| `virtual-currencies` | Runs virtual currencies through the CLI's `virtual-currencies` topic or its MCP tools: currencies, product mappings, the coin ledger, a user's balances and a manual correction of one user's balance |

Three distribution channels: the Claude Code plugin (marketplace `.claude-plugin/marketplace.json`,
plugin in `plugin/` with `.claude-plugin/plugin.json` and `.codex-plugin/plugin.json`), the
skills.sh CLI, and a plain copy of one `plugin/skills/<name>/` directory. So **every skill
directory is self-contained and assumes no particular CLI**: never link a sibling skill by
relative path (name it in backticks), and never reach into another skill's files at runtime.

- **One plugin for all skills.** A new skill needs no manifest edit. Splitting into separate
  marketplace entries was rejected; don't reopen it without a new reason.
- **Never create anything at `adaptyteam/adapty-sdk-integration-skill`**: it kills GitHub's
  redirect from the old repo name. `raw.githubusercontent.com` does not follow renames.
- **No telemetry.** The only outbound data besides the CLI's and the MCP server's own calls is
  the docs `?ref=skill-<token>` marker and the `adapty feedback` note. Don't add a call home
  without a privacy policy, an `adapty.io` host and a README disclosure in the same change.

## Layout

- **Only `plugin/` ships** (manifests, `.mcp.json` with the Adapty MCP server, `skills/`, `assets/`,
  the user-facing `README.md`, `LICENSE`). It cannot be renamed without a new directory submission.
- Everything else is maintainer-only: `CLAUDE.md`, `scripts/` (lints and allowlists), `tests/`
  (the `flow-generator` fixture corpus and repo-only test scripts), `docs/`
  (`green-round-gate.md`), `.github/`.
- **A script a skill tells the agent to run lives under `plugin/skills/<name>/references/`**,
  never under `tests/` or the repo root. A shipped file may not instruct running anything in
  `tests/`.

## Lints

The lints are the verification gate; there is no test suite for the skills. Run all four after
any edit to a SKILL.md or a reference:

```bash
node scripts/lint-frontmatter.mjs              # strict YAML, Agent Skills spec
node scripts/lint-symbols.mjs [platform ...]   # SDK symbols exist in the docs
node scripts/lint-links.mjs                    # every https URL works as an agent fetches it
node scripts/lint-anonymity.mjs                # nothing points into Adapty's internal systems
```

Exit `0` clean, `1` findings, `2` environment problem (fix the environment, not the skill). CI runs
all four on PRs, on pushes to `main` and daily; a scheduled failure files one `skill-drift` issue.

- **A new skill goes into `OTHER_SKILLS` in `scripts/lint-symbols.mjs`** in the same change, then
  inject an `Adapty.getPaywall()` to confirm the lint turns red. Until then it has no symbol
  coverage and the lint stays green.
- **Skills other than `adapty-integration` name no SDK symbols**; the scope guard turns the lint
  red if one does.
- **New app-side wrapper names** a reference tells the user to create go in
  `scripts/app-side-allowlist.txt`; real SDK symbols missing from the docs go in
  `scripts/undocumented-sdk-symbols.txt` with a source URL.
- **If a description ever needs a YAML map,** extend the frontmatter lint; never loosen it.

### This repo is public: keep it anonymous

Everything is public on GitHub and `plugin/` ships to every user. Never write:

- task-tracker keys or links (Jira keys, Atlassian URLs, also in branch names);
- support tickets, chat links or internal channel names;
- merge-request numbers from internal repos;
- customer cases: a customer's or app's name, an ID from a customer's account, one customer's story
  (aggregates are fine);
- people's names or personal accounts (write the role);
- closed-source code from Adapty's private repos: repo names, paths, function names, excerpts (say
  "read from the transformer's source");
- internal hosts, log index names, the internal sandbox app's name or ID ("the sandbox app").

Public repos (`adaptyteam/AdaptySDK-*`, `adapty-cli`, this repo, `apple-ads-cli`, the docs) may be
cited. The anonymity lint cannot catch names or a retold customer case: check those yourself. A
new fixture keeps real visible copy, so replace product and brand names in it.

## Output voice

Every user-facing skill carries its own compact copy of these rules as `## How you sound`, because
a single copied skill cannot read this file. Change a rule here first, then in every copy.
`adapty-docs` prints nothing of its own and has no copy.

1. **Offer the outcome, invoke the skill on a yes.** Name a skill only when the user must act on
   it themselves.
2. **"I" for what the agent does, "you" for what the user does.**
3. **A patient, friendly, realistic colleague.** Lead with the answer, number steps, end on one
   next step; no opener, recap or "hope this helps".
4. **Bold marks the one thing not to miss,** at most once per block.
5. **Raw values only when the user will type or see them elsewhere.** No element ids, internal
   status codes, tool or variable names.
6. **Links are full, clickable, and point at the exact page.** Agents read a docs page as its `.md` URL; the user gets the same URL without `.md`.
7. **Honest about scope, then close the gap:** say what was not checked and how the user can check it.
8. **Fixed blocks where a decision is made, one line otherwise, each thing said once.** Each fixed
   block carries a short example of its shape, marked as not words to copy.
9. **Reply in the user's language.** UI labels stay as the other tool shows them.

Where a script prints the user-facing text, fix the script's wording first: agents relay it
nearly verbatim. A skill's own templates and examples are what leak into replies, so fix the
template, not the rule.

## Editing skills

- **Invoke `superpowers:writing-skills` first.** It owns frontmatter, structure and the Iron Law.
- **Behaviour changes need test rounds, shown in the PR body:** what ran, how many runs, against
  what, and the two consecutive clean rounds; a PR whose rounds are pending stays a draft and is never
  marked ready or merged. A change
  a round could not justify is trimmed or reverted. Design a round against
  [`docs/green-round-gate.md`](docs/green-round-gate.md) before dispatching agents. Arms overlay
  only what ships: never put `CLAUDE.md` or `tests/` in one arm only.
- **Every branch starts on something the agent can observe:** a read, a command's output or the
  user's words. A case users rarely name (an EU account, the plan lengths of a test's arms) says
  how to find out; a condition the agent cannot observe is not followed.
- **A change that moves, collapses or merges skill text is tested old against new** on the same
  prompts, stand-in and model: tokens loaded, cost, time and quality, judged by `main`'s checker.
- **Every CLI call goes through `$ADAPTY`, resolved once per run:** `npm i -g adapty@latest`, with
  `npx --yes adapty@latest` as the fallback. Never a bare `adapty` or a per-call `npx` at a call
  site; the one bare call is the readiness check, `adapty auth whoami`, which installs nothing.
  `flow-audit` alone resolves straight to the npx form. Keep `--yes` and the `zsh`
  word-splitting note beside the block. A command is missing only after `--help` says so and one
  `npx --yes adapty@beta` attempt; never gate on a version number. A check that only updates the
  CLI and never blocks is allowed; a minimum version or a refusal by version number is not. Over
  MCP the command is the tool `<topic>_<command>`: `## CLI or MCP` is one text in every skill that
  calls Adapty (except `store-connection`, which is CLI only), so change every copy together and keep each skill's preference line after it.
- **Verify CLI facts against each command's own source** (`static flags`, description) in
  `adaptyteam/adapty-cli`, not prose, `--help` or flag-set composition; enumerate `dist/commands/`.
  Print `--version` with anything you test.
- **Verify builder and device facts against source:** the transformer on both `origin/develop`
  and `origin/main`, the SDKs at their latest release tags. A thread or a report covers one layer;
  combine the layers before concluding. A device or service measurement outranks a source reading
  until re-measured, unless the correction only makes agents more careful.
- **Docs URLs must literally exist.** Never assemble a slug; take URLs from the skill or a fetched
  `llms.txt` index.
- **When a fact or a capability is superseded, grep every skill's `SKILL.md` and references, and
  `component-catalog.json`, for the old rule in the same change;** a new capability also greps for
  the sentences that called it impossible (`no`, `cannot`, `not readable` near its key words). A
  workflow that does the job the old way changes too, or routes to the skill that now does it; so
  does each check in any skill that reads the key the new one overrides (`font.size` for a run's
  own `size`), and each skill whose description claims the user's words for the new thing ("stop
  the test" for a new kind of test).
- **Commit with explicit paths during test rounds,** never `git add -A`.
- **An agent's report is not an artifact:** score the files it wrote.

### Keeping skills short

- **`SKILL.md` holds what every run needs:** routing, the rules any request hits, the output
  shapes. A part only some requests reach lives in the reference opened at that moment, linked by
  exact heading.
- **A rule enforced in code is one line of prose** ("`verify-config.py` refuses X"); the why lives
  in the error message, which agents read only when it fires.
- **One owner per fact; link, never restate.** Across skills, grep before you add: a rule about a
  question another skill also answers (a test's leader, a price, a user's coins) agrees with it,
  and the per-skill rule names the owner.
- **A write procedure two skills both run lives in one skill; the other invokes it.**
- **A fix replaces a sentence before it adds one.**
- **Remove what loses its premise:** a rule the source disproves, a workaround for a bug fixed
  upstream, wording a null round showed inert. Remove its check and tests with it; never patch it
  with a compensating line.
- **Shipped files carry instructions, not history:** no "reported", "measured on" or retold
  incidents; evidence goes in the PR body.

## Per-skill rules

Standing rules only. The evidence for each is in the PR that set it.

### `ab-tests`

- **Every command, flag and output field comes from `src/cli/commands/ab-tests/*` and `src/cli/commands/cross-ab-tests/*` in `adapty-cli`,** not from help text. Older CLI releases have no `ab-tests` or `cross-ab-tests` commands; the skill checks their `--help`, never a version number.
- **Start, stop, replace and archive run only after the user's yes to the exact effect:** who sees what from when, what stops, what cannot be undone; then `--yes`. The CLI asks only at a terminal and refuses with exit 6 elsewhere, so the skill's card is the confirmation. An unattended run never does these four.
- **Read the test and the placement before each of the four; read the placement again just before a start, stop or replace.** Changed since the user saw it: a new card, a new question.
- **Never start a test that is not a draft** (the server refuses it); offer a new test (`get`, then `create`), or `replace` for a live one.
- **Never update a placement.** Only `ab-tests` commands start, stop and replace tests; a placement write that carries a test entry belongs to `audiences`, which keeps entries as read. The one placement write is `placements create` for a placement that does not exist, after a yes to its permanent developer ID; say the app needs the fetch call (`adapty-integration`).
- **Make missing pieces, check the rest:** a flow arm needs `status` `published` in `flows get` (`draft` and `dirty` are published first); a paywall arm that differs only in products is `paywalls create` on a yes; a new design, a new store product and the app code are the user's. A segment comes from `audiences`, segment only. A start puts a segment without a row at the top; a lower position is an `audiences` row first, then the start on it.
- **`update` sends the whole test again:** a flag left out is cleared. On a started test it changes only title and goal, with the arms, placement and audience as read; a completed or archived test cannot change. `create` needs a placement of the test's kind; `replace` keeps the number of arms.
- **Results are read with `ab-tests metrics`, probed with `ab-tests metrics --help`** (the version step updates the CLI first, then one beta try; never a version). Before a stop the skill reads `metrics total`, shows each arm and asks for the winner. The leader comes only from the lifetime P2BB of `total` or `list`, in the order of the skill's "Results and the leader"; number texts live in `references/results.md`.
- **`list` shows flow tests unless `--type paywall` is given;** look at both types. `--placement` and `--segment` may repeat.

### `adapty-attribution`

- **Apple Search Ads spend is not in Attribution.** Keep the sentence the reply says; read spend through `asa`; a spend the user states becomes a threshold, never a ROAS.
- **Run every playbook command** against the real CLI's local validation after an edit (catalog metrics, `--granularity` needs `--group-by date`, window caps).
- **Route setup to `adapty-docs`;** don't teach it in the skill.

### `adapty-docs`

- **The routing table is the skill:** the root `llms.txt` never names the sub-indexes. Re-check that before calling the table redundant.
- **Full-text aggregates are grep targets, never fetched.** Keep the `# File:` recipe free of bare URL literals inside shell quoting (the link lint scrapes them).
- **Use `<platform>` in templated URLs** so the link lint skips them; route endpoint questions to `api-llms.txt`, not the spec-header pages.

### `adapty-integration`

- **Keep the session marker format** `?ref=skill-<sessionToken>`: never a literal example token; a migration source's prefix goes inside the token; runs from this repo use `skill-dev-`.
- **A new platform** needs `references/<platform>.md` and a published `<platform>-llms-full.txt`; **a new migration source** needs `references/migration-<source>.md` and a spine detection row.
- **Every "no Adapty equivalent" claim carries its own `llms.txt` grep** (or a page re-read for model limits) and says a hit means report the equivalent.
- **SDK timings and failure modes come from SDK source at a pinned release tag;** re-read it when touching them. Take RevenueCat URLs from its `llms.txt`.
- **The store product ID is a slot in the `products create` template:** a store-less product succeeds and only a `products push` or a `products store-products upsert` with real IDs completes it, so it is created on the push path alone, after the store connection check. Each `products store-products` upsert or delete runs only after the user's explicit yes to its effect in a later turn (a request that already names the exact ID is not the yes), and a link with the same IDs is never repeated: the upsert rewrites it and clears what the request leaves out.

### `adapty-mail`

- **The server's own instructions own the workflow;** the skill adds connection, routing, dashboard-only gaps, confirmation and post-launch work. Facts come from a live `tools/list` or the server's prompts, never from memory.
- **Every `container_save` goes through the confirmation block,** built from a fresh `container_list`: the list replaces the whole flow.
- **Link no MCP page or plugin repo until it is public;** the setup blocks live in `references/connect.md`.

### `ads-manager`

- **Verify against `src/commands/asa/<topic>/<command>.ts`, or the `src/cli/commands/asa/...` file it re-exports,** pin the commit, and detect drift by diffing flag sets and descriptions per command, not the file list.
- **A rationalization-table row needs a byte-exact quote from a real run.**
- **Keep the slots unguessable:** `--idempotency-key <key>` and `--<filter-from-that-list-s-matrix-row>` stay as they are.
- **`SKILL.md` links into `asa-management.md` and `asa-metrics.md` by exact heading;** don't rename those headings.

### `audiences`

- **Field names come from a real `segments get`,** never from memory.
- **Pass A/B test entries back as read.** Shared-test (`cross_*`) entries stay unchanged, and a test id goes only on the audience that already carries it. Starting, stopping or replacing a test is `ab-tests`, never a placement write here.
- **A placement write never stops, starts or moves a test:** every test entry goes back as read, and a request that would stop one (a write that replaces or moves a test's audience) is routed to `ab-tests stop`, and one that would start one to `ab-tests start`; then the write follows. Read the placement again before the write (changed: ask again; unattended: stop and report). The CLI has no such check. An unattended run may write when every test entry is unchanged.
- **Never delete an entry the CLI refuses** ("this CLI does not know this audience kind", or an older CLI's `content_type is required and must be "paywall" or "flow"`); tell the user to update the CLI, re-resolve `$ADAPTY`, then the dashboard. Match the strings, never a version number.
- **OR is two segments** (filters inside one are ANDed); equality is `IN` with one value; new audiences go before the default.

### `flow-audit`

- **Read-only; installs nothing.**
- **"Ready to publish" only with zero blockers and every open question put to the user.**
- **Store rules live in `paywall-compliance`;** `audit-flow.py` runs its `store-check.py` from the sibling
  directory and merges the findings, and a copy without it reports `store-check-missing`.
- **Nothing parses finding message text;** tests key on check names. Read `checks.md` before changing a check.

### `flow-generator`

- **Never renumber a trap** in `flow-schema.md`; a new one takes the next number after the router's last row, with its router row in the same change.
- **`SKILL.md` links into its references by exact heading;** grep the links before renaming one.
- **Don't split `flow-schema.md` or `patterns.md`** (tried and reverted). Keep `patterns.md`'s skeleton order, `footer` first.
- **When guidance prescribes a shape, make `flowkit.py` emit and guard it;** agents build what the helper exposes.
  A new builder element, variant or prop ships with its helper and its `## Vocabulary` row in the same change,
  and, when an older SDK draws it differently, its row in flow-audit's `SDK_FLOORS`; its round builds it
  from words alone, with no reference. Keep design opinions out of `flowkit.py`.
- **`component-catalog.json` templates carry no sample prices, trials, bound ids or baked selected looks;** keep `tests/test-catalog-premades.py` green.
- **Calibrate every checker change:** silent on every real export in `tests/fixtures*`, firing on injected defects, each mechanism negative-tested. Never edit a fixture to quiet a check.
- **Trust order: `flows config validate`, then a real export, then the schema.** A shape no export shows needs a device check.
- **A preview never retires a device report;** a claim about tapping, scrolling or navigation needs the driven page or a device. A shape verified with diagnostics in it is the instrumented shape.
- **The fetched config is the only write base,** never a build script or leftover file; `diff-config.py` removals go in the approval ask.
- **Don't rebuild what was ruled out:** the fake-video detector, a draft-validate copy tool, the Google Fonts catalog, a `CircleNotch` loader guard, an `x-supported` element ban beyond `old-price`. The reasons are in the PRs that removed them.

### `growth-advisor`

- **`references/evidence.md` came from the growth team's A/B test library and is edited here like any reference;** never quote the raw test library, which names customers.
- **One owner per number:** uplift ranges from `evidence.md`, market medians and win rates from `market.md`, onboarding and flow figures that `evidence.md` lacks from `references/onboarding-evidence.md` (each with its label and public link, linking to `market.md` for a number it owns). No Autopilot impact numbers.
- **Prices come from the price CSV and the vendored index, never from competitors;** a price is tested on a copy and goes live only through "Changing a live price". Don't restore the deleted competitor-price reads.
- **Two words for users: a hypothesis, and once picked, an A/B test.** The reply asks which to add to the backlog and which to skip, and why; a hypothesis is dismissed only on the user's word.
- **A live placement changes only through the confirmation block:** `update` replaces every audience, so a running A/B test entry not passed back as read stops that test.
- **A picked hypothesis becomes an A/B test through `ab-tests`, offered unasked, and only after a read shows each thing it needs exists** (published flow copy, product with store IDs, segment, placement with traffic). A missing one is a Next step with who makes it, never a placeholder arm; of the `ab-tests` commands this skill runs only the reads: `list` and `get` for the app's test history, `metrics` for a test's results (leader rules and number texts are the `ab-tests` skill's, invoked, not copied).
- **A finished test's OUTCOME comes from `reads.py`, never from the agent's reading:** the leader is the `ab-tests` skill's, from `ab-tests metrics list` (a flow placement's lifetime tree without it); the audience before and right after comes from the placement's audience tree, matched by test id and time. Only the user's word is "won"; a conclusion about a kind of change needs two agreeing results; a lead under 95% P2BB, a too-short or too-few test rules nothing out. The words for each OUTCOME live in `diagnosis.md`, "Past tests".
- **Filter values come from `analytics values`, never from a group's `key`;** read funnel and retention groups from the grouped answer. New segments go through `audiences`.
- **Retention Messaging is read before its step** (setup status and production list), then handed to `retention-messaging` on a yes; growth-advisor writes no message.

### `health-check`

- **The thresholds live in `references/health.py`;** why a number moved and what to test are `growth-advisor`'s, invoked on a yes.
- **A scheduled run reads only until the user answers** and sends no feedback note before then; old prompts naming growth-advisor's "Recurring checks" still run here.

### `migrate-placements`

- **Create, never convert:** the migration writes only `placements create`; the old placements stay as the rollback. `placements delete` is never offered or suggested; it runs only when the user explicitly asks to delete that placement, after a running regular A/B test is stopped through `ab-tests`.
- **The user approves every developer ID** before anything is created; IDs are permanent.
- **Build, publish, then place.** Route on `Cannot attach a draft flow` (the backend sentence is the legacy form).
- **An A/B test entry is skipped and named, never migrated:** a test on the default audience skips the whole placement; `to_flow_audience` and `build_create_command` raise on a test entry; the source placement never changes.
- **Keep the guards in `migrate.py`:** paginate through `fetch_list`, `content_type` on every audience, no mixed audiences, phase-7 argv only from `plan --flows`.
- **Look for converted flows first** (Reuse → Convert → Build → Stub); those reads degrade, never fail the run. Ledgers are `flows.json` and successes-only `placements.json`; the stub ships locally, never `flowkit`.

### `onboarding-teardown` and `paywall-teardown`

- **Their `references/patterns.md` files came from the growth team and are edited here like any reference.** Never name a company.
- **Onboarding owns the sequence and the seam; paywall owns the screen.** Don't duplicate rows.
- **No interview inside a build:** called from `flow-generator`, answer from the brief, config and catalog, and batch the rest.
- **Choose skeletons and archetypes by observable prerequisites,** disclose the choice, and never fake a missing prerequisite (an offer, an asset, a personalized result). A flow asks for a permission with the Request permission action; the app still answers it.
- **Design mode is entered only when no design reference was given;** a given reference outranks the library; findings on your own draft are fixed, not reported.
- **Looks follow `look.md`:** the app's design first; with a brand invent only the layout; with none, invent from a random starting point and roll by command. Never put a test fixture's own nouns in shipped examples.

### `paywall-compliance`

- **The store-review checks stay advisory** (`risk`/`question`, own section in `flow-audit`, fixed
  disclaimer) and never move a verdict; missing-mechanism checks stay blockers. Never re-add
  `subscription-under-7-days`. Read `mechanisms.md` or `store-review.md` before changing a check.
- **`screens-and-code.md` is the same rule set as `store-check.py`:** a rule changed in one changes in the other; a row the checker cannot judge says so.
- **A new check needs a slot in `audit-flow.py`'s run order** (`STORE_MECHANISMS`, `STORE_ONBOARDING`, or the paywall default).
- **Consumer law, app-level rules and developer reports are read by the agent** (`consumer-law.md`, `app-level.md`, `developer-reports.md`), never `store-check.py` findings. Consumer law and reports never make a blocker; report queries carry no app name, brand or copy.
- **Rows are written from the stores' guidelines and the laws' own text,** never copied from another skill; the skill cites no skill outside Adapty.

### `refund-saver`

- **Commands and flags come from `src/cli/commands/refund-saver/**` in `adapty-cli`, the refusal codes and readiness rule from the CLI's `docs/agent/refund-saver.md`;** the MCP parameter for `--needs-consent` is `refund_saver_needs_consent`.
- **`on`, `off`, `update` and `profile update` run only after the user's yes to the card;** the `on` card names the consent policy and the privacy-policy duty. An unattended run never writes.
- **The numbers belong to `growth-advisor`:** it reads `get`, `readiness` and `metrics`, and offers turning it on (this app or the account's other apps) as a Next step that invokes `refund-saver` on a yes.

### `retention-messaging`

- **Every write runs only after the user's yes to its card:** create and status change in both Apple environments, the edit card says that only a new text or image goes back to Apple's review and that an edit leaves an inactive message inactive, and replacing another URL in Apple is its own yes and `--replace-other-url`. Reads take no yes on either path: the CLI and MCP reads have the same side effects as opening the dashboard page.
- **An audience or test write has its own card, a Draft test too,** built from a read right before it. The list `version` of that read is the write's token: a version conflict is a new read, a new card and a new yes. A yes to a Draft never starts it.
- **The user picks the winner of a test;** the skill shows the results by variant and asks.
- **Only the CLI uploads images and adds bullet points;** with MCP only the skill names the CLI command or the dashboard and does not run it.
- **Never repeat a create whose answer was lost;** find the candidates by name and read each by id.
- **A question about numbers is `report` alone,** with no setup status, message list or yes before it; `messages list` gives only the 12-month totals. An empty rate is "not known yet", never 0%, and a stopped report never runs again unchanged.
- **Commands and flags come from `src/cli/commands/retention-messaging/**` in `adapty-cli`, the change-file keys from `src/sdk/adapty/retention-messaging/change.ts`, the MCP parameters from the `retention_messaging_*` tools (`message_type` for `--type`);** the skill names only the flags it needs and sends the rest to `--help`.
- **The server owns the list of retention message locale codes;** the skill gives the code shape and the refusal, never a copy of the list.

### `store-connection`

- **Store connection is CLI only:** the skill uses no Adapty MCP tool and has no `## CLI or MCP` section; a client with no shell gets the dashboard steps.
- **A key goes only by file path** (`--*-file`); the skill never opens, prints, pastes or summarizes a key file, and never puts a key in a flag or the chat.
- **Before the first key step the skill shows suggested agent deny rules for the key files** (`Read(//**/*.p8)`, the full Google key path, `Read(//**/app-store-shared-secret*)` for the shared secret file: a Claude Code path with no `//` or `~/` matches only under the working folder); the user adds them. **After a saved key whose check is `valid`, it offers to delete or move the file** (the shared secret file too) and changes it only on the user's yes.
- **Every write runs only after the user's yes to its card;** replacing a stored key is its own yes, shown with the stored key's ID, then `--replace --yes`. An unattended run never writes.
- **The Google Play test proves only the delivery from the topic to Adapty;** every result says so and sends the user to Play Console's own test button for the Play Console setting.
- **Commands and flags come from `src/cli/commands/stores/**` in `adapty-cli`;** each `stores` command keeps its fallback to the dashboard steps in the references.

### `virtual-currencies`

- **Every write runs only after the user's yes to its card,** built from a `get` right before it (a balance adjustment: from `profiles balances get`, with no token); the card lines live in `references/mappings.md` alone. The `updated_at` of that read is the write's token; a 409 is a new read, a new card and a new yes.
- **A mapping item is the whole mapping;** the upsert never removes one, a removal is `mappings delete`, one product each.
- **Coin analytics are `growth-advisor`'s:** totals, trends and how coin products sell come from its chart reads, never from a sum of ledger rows; this skill invokes it.
- **Commands and flags come from `src/cli/commands/virtual-currencies/**` in `adapty-cli`, the MCP parameters from the `virtual_currencies_*` tools;** the skill names only the flags it needs and sends the rest to `--help`.

### `purchase-testing`

- **Route, don't restate:** store-console procedures belong to the doc that maintains them. Preflight checks come from the CLI's typings, not prose.
