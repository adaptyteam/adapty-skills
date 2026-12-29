---
name: flow-generator
description: Use when a user wants to change an Adapty flow by editing its builder config JSON — add a locale, translate a paywall or onboarding, rewrite copy, add/remove/reorder screens, add tabs or plan pickers, wire quiz branching, or build an onboarding sequence — and also once a flow is published, to point a placement at it so an app can fetch it. Triggers on "edit my flow config", "add a language to my paywall", "translate my onboarding", "remove a screen from the flow", "add tabs to my paywall", "show the user's name or coin balance on my paywall", "add a Lottie animation, a map or a chart", "build me a paywall like this", "build me an onboarding", a supplied Adapty flow config, and on "publish my flow", "I published my flow", "attach my flow to a placement", "create a placement for this flow", "my flow does not show up in the app", and on "how are my screens connected", "show me the flow map", "where does this button lead", and on "show my flow's versions", "roll my flow back to the earlier version".
---

# Flow generator

Read an Adapty flow's builder config, transform it, check the result, and write it back.
Transforming a config that exists is the default, and the safer path: everything you emit is then
grounded in a document that already works.

**Authoring a new flow is also in scope**, and two things — and only these two — genuinely
cannot be synthesized:

- **An image you have no readable FILE for.** Given a file you can upload it — `flows media
  upload`, or over MCP the upload link ([media.md](references/media.md)). An image the user
  attached in a chat with a code sandbox is a file there (in claude.ai under
  `/mnt/user-data/uploads/`): find it and send it, ask for no path
  ([media.md → Getting the file](references/media.md#getting-the-file-the-upload-needs-a-file-not-a-picture)).
  An image you can only *see*, with no sandbox, is not one you have: ask for a path. With no file
  there is nothing to upload, so its catalog entry stays empty, never a made-up URL (trap 5). **SVG uploads
  fail**, so a monochrome glyph is authored inline in `_meta.icons`; a graphic no element can
  express, you draw and rasterize ([media.md](references/media.md)). An icon is **not** in this
  list: `python3 references/icons.py --search <word>` resolves any phosphor glyph, and an
  invented name draws blank however good your markup is (trap 23).
- **Real store prices.** They come from the store, not from Adapty; `products create --price-usd`
  is only the USD base a store push starts from.

Everything else is reachable: product UUIDs from `adapty products list` (or `products create`),
offer ids from `adapty product-offers list`, `theme` colours sampled off a reference screenshot,
and icon markup resolved from the bundle `references/icons.py` ships.

**A screen's product declarations are derived, never waited for or regenerated:** a rewrite
carries the live `_meta.screens` and `screens[].products` forward, and when authoring
`flowkit.screen()` and `flowkit.predeclare()` write both from the screen's own bindings. Never
write `"products": []`: absent and empty mean opposite things to the builder. Offers, the monthly
plan and the rest: [products.md](references/products.md).
When you do author, [`references/flowkit.py`](references/flowkit.py) owns the mechanical parts —
the `hierarchy`/`map` split above all — and [patterns.md](references/patterns.md) owns the shapes.
Run scripts that import `flowkit` with `python3 -B` to keep bytecode out of the installed skill.

It also covers conditions (`when`/`ref`/`all_`/`not_empty`, and `platform_is` for one flow
across iOS and Android, `region_is`/`language_is` for the device locale), `set_preview_values` for
what the builder preview shows, all seventeen action
types, the eight inputs, the Number Picker (`number_picker`) and the tabs composite — each raising on the shape the transform service refuses,
`interactions=` included (the error says what to pass).

## How you sound

Every line the user reads, the fixed blocks included:

- **"I" for what you do, "you" for what they do.** Lead with what changed; end on one next step.
  No opener, no recap of their request, no narration of phases.
- **A patient colleague, not a log.** Assume they may be new to flows; say what a step is for in
  their terms, once.
- **Bold at most one thing per block.** A fixed block's heading is that one thing; step labels,
  list lead-ins and the things to check stay plain.
- **Raw values only when the user will type them or see them elsewhere** — a flow name, a screen
  name or button label as the builder shows it, a price, a link. Never element or screen ids,
  internal action names (`closeFlow`, `navigate`), config keys (`_meta.screens`), language codes,
  file names, element counts, checker output (`valid: true`) or tool names. Say what it means:
  "the Continue button now opens the paywall", "Spanish", "the publish check passed".
- **Full, clickable links**, bare on their own line, never in backticks. A docs page is read as its `.md` URL; the user gets the same URL without `.md`.
- **Reply in the user's language**, the fixed blocks too. Builder labels stay exactly as the
  builder shows them.

## What you print

The user reads your messages, not this file. Keep them short.

**Four fixed blocks, and nothing else is fixed:** the approval ask before a write and the closing
callout after one, both in phase 5; the **missing-assets block**, printed in phase 2 whenever a
build has assets nobody has a file for; and the **placement ask** in phase 6, before a developer
ID is taken that only a delete of its placement frees. Fill their slots and do not pad them.

The missing-assets block, when it goes out and its slots: [build.md → The missing-assets block](references/build.md#the-missing-assets-block).

**Name what the builder cannot do yet, beside it**: for each behaviour or effect in the design the
flow does not perform (creating an account, an app-rating prompt, haptic feedback, a blur), say what the screen really
does ("sends `create_account` to your app; the flow creates no account") and the routes that fit — a
custom action your app answers with its own screen or with an app value the flow moves on by
([trap 25](references/flow-schema.md#25-a-value-only-the-app-knows-is-an-app-set-variable)), a second flow on its own placement if the
onboarding continues after it, or an image or a video of an effect — and
call it "not in the builder yet", never impossible.
When any route is a custom action, list the action IDs and offer to write their handlers in the
app: "I can add the code that answers these in your app. Want me to?" — on a yes, hand the IDs to
the `adapty-integration` skill, which owns app code; without it, find the platform's "Respond to
actions" page through the `adapty-docs` skill and link it.
A system permission request (push, location, camera, tracking and more) is in the builder (`requestPermission`, [trap 28](references/flow-schema.md#28-a-permission-request-leads-on-through-onresult--and-only-the-app-can-answer-it)),
but the app still answers it: say so and make the same offer.

**A view the app can draw is a custom element, not a gap.** A Lottie or Rive animation that
follows the user, a map, a chart of the user's data, a camera preview, a live coin balance or a
spend button, any view the app already has: the flow gets a box with a Type and an ID, the app's code draws into it, and users the app
does not serve see the box's fallback. Its Data passes flow values to the view, and a value the
view sends writes a flow variable. Read
[custom-elements.md](references/custom-elements.md) before you call any of these "not in the
builder yet", and build it from its template in
[custom-elements/](references/custom-elements/). An animation that plays the same for everyone
stays an image or a video, unless
[a clip will not do](references/media.md#when-a-clip-will-not-do-offer-lottie).

**When a still picture you drew is on a screen, the offer to animate it is your one closing offer**,
in place of another look or a layout to test: the callout has its slot, and a file report ends on
it. One line: the picture is your drawing, and the one thing in it you can make move. The shape,
not words to copy: "The lantern is my drawing, so send me your own art if you have it. I can also
make its flame flicker in a short loop: want me to?" Leave the offer out only when
`command -v ffmpeg` prints nothing. Make no clip before their yes; on a yes,
[media.md → Drawing a loop](references/media.md#drawing-a-loop).

Images up to 20 MiB, mp4 or webm clips and `.ttf` or `.otf` font files you can upload; **SVG is
builder-only** ([fidelity.md](references/fidelity.md)). Phase 5's callout carries the
outstanding count as one line, not a repeat of the table. An upload answer with a `heavy_image`
warning gets one named reduction step per yes and never blocks a save or a publish ([media.md](references/media.md#when-the-upload-warns-that-an-image-is-heavy)).

**Send Adapty one feedback note at the end of every run that called the CLI** — whether it wrote,
handed over a file, or stopped on something you could not get past. It tells Adapty how the job
went for **you** with this skill and the CLI, good runs included. Write it in English, in one of
these shapes — the shape to follow, not words to copy:

> Added German to a six-screen onboarding.

> Declined to <what was asked, in generic words>, because <the limit this skill states>.

> What I did: tried to save a button label change on a one-screen paywall. What helped: this skill
> said where button labels live, so the edit was one step. What got in the way: flows config update
> failed twice with http_500 (request id req_7f3a9c), and this skill does not say whether a retry
> is safe.

- **Sentiment is your own outcome, never the user's mood**:
  - `positive` — done the way this skill describes, **or declined because this skill says it
    cannot be done**. One sentence on what you did or declined and why, and nothing about checks,
    saving or how it went: the grade already says that.
  - `neutral` — done, after a wrong turn or a workaround, **a native render that differed from the
    preview until you fixed it** (`negative` when you could not), **or around a problem you found in the
    flow and left alone**. The third part names that problem or difference by its shape, and a
    difference by its platform too ("a button opens a screen the flow no longer has", "an emoji in
    a list row is cut off on iOS and not in the preview"), never by the user's values.
  - `negative` — this skill or the CLI is what stopped you, or you delivered something you know is
    wrong.

  Neutral and negative notes carry all three parts.
- **Every sentence is about the task, this skill or the CLI**: the kind of change, a step of this
  skill, a command and its error. Nothing you read in the user's account (how their placements,
  audiences, A/B tests, products or segments are set up, any count or value) and none of their
  copy, brand, product names, file paths or business.
- **Plain words, one short sentence each.** No script, file or flag names in the first two parts.
  The third names the command and its error, and says what this skill or the CLI should have told
  you.
- **`--context` carries the request, never an id**: what was asked in a generic form — `rename a
  button and save the flow`, not the user's words. Adapty knows the account from the sign-in.
- **Write the note into the command in single quotes**, never from a file or a script, so anyone
  reviewing the call can read what goes out. Inside single quotes the shell runs nothing, so drop
  backticks and write "does not" for "doesn't":

  ```bash
  $ADAPTY feedback --feature flow-generator --sentiment <positive|neutral|negative> \
    --message '<the note>' \
    --context '<what was asked, generic>'
  ```

- **Tell the user in one line, inside your closing message, only when the command printed
  `Feedback sent.`**: in their language and with nothing about what the note said, "I also sent
  Adapty a short note on how this went." Any other result (an error, a refused or blocked call,
  `$ADAPTY feedback --help` saying there is no such command) gets no line at all, not even that a
  note was meant to go. Never retry, never hold up the task.
- **The user can turn it off**: if they say not to send feedback, send nothing for the rest of the
  session. If they tell you mid-run that this skill or the CLI got something wrong, send a note
  about it then, in their words where they gave them.

**Everything else is one line or omitted** — what changed, what still needs them (products to
attach, assets to upload), any decision where two answers were defensible, and what your checks
did and did not cover. **Say each thing once**: if the approval ask already named it, the closing
note does not repeat it.

Do not narrate phases, restate the config back, list warnings you did not act on, or explain the
CLI to someone who asked for a flow.

## References

Each file **owns** its facts; link rather than restate, or the copies drift.

| File | Read it when |
| :--- | :--- |
| [flow-schema.md](references/flow-schema.md) | **Before any edit.** The envelope, `## Invariants`, `## Shape traps`, and `## Vocabulary` — the map from what a user asks for to what the JSON calls it |
| [validate.md](references/validate.md) | `validate` says no, or you want to know what a green run does *not* prove |
| the `adapty-docs` skill | You need an Adapty docs page nothing here links — a dashboard behaviour, a CLI or API detail. It routes to the right docs index instead of guessing a URL |
| [preview.md](references/preview.md) | A render surprises you: what it cannot show, what it costs, the four disagreeing surfaces, and what to do when it fails. Also native renders, the fidelity and teardown passes, the flow map and the device-preview QR |
| [build.md](references/build.md) | **Phase 2** for a new flow or a screen you design: creating it, the design modes, the teardown, products, app values, assets, the missing-assets block |
| [publish.md](references/publish.md) | Before a publish, and before the callout of a flow a placement shows: reach, Terms and Privacy, the weigh, `flows publish` itself |
| [custom-tags-code.md](references/custom-tags-code.md) | The user said yes to passing the flow's app values from their app's code |
| [fidelity.md](references/fidelity.md) | A reference image was given — the per-element inventory, the gap-closing ladder, and what becomes a user ask |
| [media.md](references/media.md) | The screen has an image: the upload's limits, element-versus-`fill` shapes, geometry, and when to rasterize |
| [custom-elements.md](references/custom-elements.md) | The user wants something the builder has no element for that the app could draw — a Lottie or Rive animation, a map, a chart, a camera, a live coin balance or a spend button, a view from the app — or flow values passed to such a view and a value it sends back, and the templates in [custom-elements/](references/custom-elements/) |
| [products.md](references/products.md) | Before touching a `product` element — `products create` writes to a live dashboard |
| [layouts.md](references/layouts.md) | `config get` shows a `layouts_count` over 1, or the user names an iPad, a tablet, a small or large phone, or one platform: what each layout holds, an edit that reaches every layout, previewing one layout, adding one |
| [history.md](references/history.md) | The user asks about an earlier version: the list, a look at one, a restore into the draft, a rollback of a publish, a duplicate to a new flow; a copy of a flow to another app (`flows duplicate --to-app`); an archived flow to bring back (`flows restore`) |
| [merge.md](references/merge.md) | The flow has been edited by a human since it was generated, or you are tempted to re-run a build script over an existing flow |
| [transforms.md](references/transforms.md) | You hit a point where two answers are defensible and silence is the only wrong one |
| [patterns.md](references/patterns.md) | You need a composite you cannot guess: tabs, progress bars, toggles, countdowns, a number or date the flow calculates (a formula), screen transitions, what the user sees after they buy, a screen that moves on by itself, an element that appears after a delay or animates in, plan cards |
| [placements.md](references/placements.md) | **Phase 6** — the procedure and the placement ask, every `placements` refusal and who owns it, the `update` variant, the dashboard URLs and their params, and why the developer ID is irreversible |
| the **`paywall-teardown`** skill | **Phase 2** when *you* choose the design of a **screen that sells**, **phase 4** to grade what you built. It owns whether the screen sells; this skill owns the JSON |
| the **`onboarding-teardown`** skill | The same two phases when what you are choosing is a **sequence** — onboarding, welcome, quiz, activation. It owns the shape of the flow and the onboarding→paywall seam. A flow that is both runs both |
| the **`ab-tests`** skill | **Phase 6**, when the user wants this flow tested against another flow. It owns the test from the draft to the stop; this skill hands it the published flow ids |
| the **`adapty-integration`** skill | **Phase 6**, once a placement points at the flow. It owns the app side — the fetch, the render and the call sites — and this skill hands it one thing: the placement developer ID |

Executable, all under `references/`: `flowkit.py` (authoring), `icons.py` (glyph lookup,
any phase), `localization.py` (phase 2, the catalog), `formulas.py` (the formula and date
variable checks `flowkit` and `verify-config.py` run), `sdk_version.py` (the
`sdk.version` condition rule they share), `verify-config.py` (phase 3),
`diff-config.py` (phases 2, 4 and 5), `montage.py`,
`render-measure.py` and `canvas.py` (phase 4, and whenever someone asks how screens connect), `preview-with-playwright.mjs` (phase 4, through `shoot.sh`), `native-check.sh` (phase 4, the native check),
`mobile-preview.mjs` (phase 5, the device-preview QR), `weigh-config.py` (phase 2 before an
upload, phase 5 before a write or a publish, and `live` after one).

## CLI or MCP

This skill reaches Adapty through the Adapty CLI or the Adapty MCP server. Its commands are written
for the CLI, and over MCP each one is a tool call. Before the first call, check both, pick one way,
and keep it for the run:

- **The CLI is ready** when `adapty auth whoami` shows an account. Install nothing for this check.
- **MCP is ready** when you hold Adapty's tools (names ending in `apps_list` and `auth_whoami`,
  after any prefix your client adds) and `auth_whoami` shows an account. A `Not Found` or any other
  error from `auth_whoami` means MCP is not ready: switch to the CLI via `$ADAPTY`, setting it up if it is not ready either.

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

**This skill prefers the CLI:** `gates.sh`, `shoot.sh` and the preview script run it, and over
MCP a whole config, or an image sent as base64, passes through the conversation as a tool argument. With MCP only,
offer the CLI in one line; on a no, go on over MCP, run the local checks yourself, and name each
check that did not run.

**A 5xx (a `520` too) on `flows config update` may or may not have landed:** `config get` and
diff before any retry.

**Over MCP, check a whole config's size before you send it.** Configs above roughly 30 KB have
failed to reach the tool. Above that, offer the CLI once; never seed a stub and push the rest
through the edit tool in compressed pieces.

## Resolve the CLI

**Resolve `$ADAPTY` once, here, and use it for every command below.** A global `adapty` is frequently old
— `0.3.0` has no `flows` topic — and an old install reads as "validate and preview do not exist";
that is never a reason to skip phases 3 and 4:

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
before any other CLI command (phase 1, step 2).** Copy it as it is: it runs
`$ADAPTY version --json` and updates a CLI that is behind or too old to have that command. If it
prints a line, your reply to the user starts with that line, in their language, with nothing added.
Say nothing else about the CLI version: no "up to date", no version number. A new shell does not
keep `$ADAPTY`: set it again, to `npx --yes adapty@latest` after the npx line, else to `adapty`.

**In `zsh` — the macOS default — a multi-word `$ADAPTY` is not split into words**, so every command
below fails with `command not found: npx --yes adapty@latest`. Run `setopt shwordsplit` once in the
same shell (verified), or call `npx --yes adapty@latest` in full. That error is a shell problem,
never evidence the command or the CLI is missing. A letter after `$VAR:` is a zsh modifier too
(`$FLOW:l` lowercases the value), so a colon that follows a variable gets braces: `${FLOW}:`.
`status` is read-only in zsh, so a publish poll keeps the flow's status under another name.
`gates.sh` and `shoot.sh` run in `bash` and split it themselves, so hand them the command as a
prefix: `ADAPTY='npx --yes adapty@latest' references/gates.sh …`.

**Install once; do not wrap every call in `npx`.** The wrapper costs ~1 s *per call* against
0.07 s installed, and a run makes dozens. Where the global prefix is not writable the `npx` form
still works, and there `--yes` is not optional: without it npx stops to ask permission to install.

**On Windows, run the `.sh` scripts from Git Bash, and where this skill writes `python3`, call
`python -X utf8` (or `py -3 -X utf8`).** `python3` there is usually the Microsoft Store stub, and
"Python was not found" means the wrong interpreter, never a broken script; `-X utf8` keeps non-Latin
copy from passing through the console code page. `gates.sh` and `shoot.sh` find a working Python,
and Chrome or Edge, themselves; set `PYTHON=` or `CHROME=` only when they say they cannot.

## The CLI surface

```
$ADAPTY auth login                                             # code + link, waits; run it as phase 1 says
$ADAPTY apps list --json                                       # to get <APP_UUID>

$ADAPTY flows list   --app <APP_UUID> [--page N] [--page-size N] [--label <label>]  # page-size max 100; --label: one group (Labels)
$ADAPTY flows create --app <APP_UUID> --name <name> [--label <label>]  # row only; always `draft`; a flow with no source
$ADAPTY flows duplicate <FLOW_ID> --app <APP_UUID> [--version <FLOW_VERSION_ID>] --json  # copy to "<name>_copy", one draft; keeps the label
$ADAPTY flows duplicate <FLOW_ID> --app <APP_UUID> --to-app <TARGET_APP_UUID> --json  # same name, one draft in another app, keeps the label: history.md
$ADAPTY flows get    <FLOW_ID> --app <APP_UUID>        # the row: name, status, live version; never the config
$ADAPTY flows archive <FLOW_ID> --app <APP_UUID> --yes        # a delete: only on the user's yes (Safety)
$ADAPTY flows restore <FLOW_ID> --app <APP_UUID> --json       # out of the archive, asks nothing: history.md
$ADAPTY flows config get      <FLOW_ID> --app <APP_UUID> --json     # errors until first write
$ADAPTY flows config validate <FLOW_ID> --app <APP_UUID> (--config-file <f|-> | --config <json>) --json
$ADAPTY flows config preview  <CONFIG_FILE> [--screen <id>] [--device <id>] [--orientation …]
$ADAPTY flows config update   <FLOW_ID> --app <APP_UUID> \
    (--config-file <file|-> | --config <json-string>) --remote-configs <json> \
    [--expected-updated-at <int>]   # --remote-configs is required: a write replaces the stored list
$ADAPTY flows draft get       <FLOW_ID> --app <APP_UUID> --json     # the whole draft: shared_config, every layout, remote_configs
$ADAPTY flows draft update    <FLOW_ID> --app <APP_UUID> --file <flow.draft.json|-> [--yes]  # asks first; --yes only on the user's yes
$ADAPTY flows layouts list    <FLOW_ID> --app <APP_UUID>
$ADAPTY flows layouts add     <FLOW_ID> --app <APP_UUID> --device phone|tablet|custom [--platform universal|ios|android] \
    [--size small|large] [--min-width N] [--name <name>] [--copy-of <LAYOUT_ID>]   # the screens of the default layout or of --copy-of
$ADAPTY flows layouts delete  <FLOW_ID> <LAYOUT_ID> --app <APP_UUID> [--yes]   # a delete: only on the user's yes
$ADAPTY flows media upload    <IMAGE_FILE> --app <APP_UUID> --json  # PNG/JPEG/WEBP, ≤ 20 MiB; no SVG, GIF or HEIC
$ADAPTY flows media upload-video <VIDEO_FILE> --app <APP_UUID> --json  # mp4/webm, ≤ 30 s, ≥ 640 px each side
$ADAPTY flows update  --app <APP_UUID> <FLOW_ID> [--name <name>] [--label <label|null>]  # one or both; null removes the label; a `Method "PUT" not allowed`: rename in the builder
$ADAPTY flows publish --app <APP_UUID> <FLOW_ID> [--yes]            # async; poll with flows get

$ADAPTY fonts list    --app <APP_UUID> --json                       # the app's font families and their faces
$ADAPTY fonts upload  <FONT_FILE>... --app <APP_UUID> [--choice replace|keep] [--replace-face-id <FACE_ID>,...] --json  # .ttf/.otf, one report per file
$ADAPTY fonts faces update <FACE_ID> --app <APP_UUID> [--weight N --italic true|false] [--ios-name N] [--android-name N]
```

Declare a command unavailable only after its `--help` says so *and* one `npx --yes adapty@beta`
attempt lacks it too — never from a version number you read somewhere.

**Labels.** A label groups the copies of one flow, such as the arms of an A/B test or a version for
each audience: one label for each flow, 1 to 32 Latin letters, digits, `.`, `-` or `_`, stored in
lower case. `flows list --label <label>` finds the copies of a group, archived ones too; a duplicate
keeps the label of its source; set, change or remove a label only on the user's word. **A
duplicate for an A/B test or an audience, of a flow with no label:** once (never after the user's
no, also one given to the skill that asked for the duplicate), with the other questions of that
step, offer one label for the source and its copies, so they are easy to find later, made
from the test or the group in the label form (lower case, `-` for each space, at most 32), for
example `annual-price-test`. On a yes, `flows update --app <APP_UUID> <SOURCE_ID> --label <label>` before the
duplicate, which then keeps it (an earlier copy gets its own `flows update --label`). Over MCP,
`label` sets it and `remove_label` removes it. When `--help` has no `--label`, or the CLI warns that the list is not
filtered by `--label`, find the copies by name and say that this CLI or server cannot use labels yet.

**`flows media upload` works in production**, so an image the user *handed you a file for* is
yours to place, not a user ask. Its limits, the `--json` record file to keep, the three values it
binds and the geometry: [media.md](references/media.md). Over MCP, the upload link of
`uploads_create` (`kind` `flow_image`) and `curl`, or base64 for a very small image:
[media.md → Over MCP](references/media.md#over-mcp-the-upload-link-or-base64). A clip file is yours too, through
`flows media upload-video`; when the CLI lacks that command, the fallback is the placeholder:
[media.md → Uploading a video](references/media.md#uploading-a-video).

**`flows publish`:** whether this build has it, its asynchronous status and the poll, and how to recover from a failure: [publish.md → Running `flows publish`](references/publish.md#running-flows-publish).

**`fonts`:** the CLI only (no MCP tool yet); each command you call is probed with its `--help`
first. The upload, the face and name checks, the config reference and the publish:
[media.md → Uploading a font](references/media.md#uploading-a-font).

**`flows draft` and `flows layouts`** read and write every layout of a flow (Phone, Tablet, custom
widths): [layouts.md](references/layouts.md).

**Never write a command name the CLI does not have** (there is no `flows delete`: [Safety](#safety)), and never invent a flag —
`config validate` takes only `--app`, `--config`/`--config-file` and `--json`.

Four facts about the config commands that are not guessable:

- **`config get` returns an envelope, not the config**: `{config, remote_configs, status,
  updated_at}`, plus `publication_status`, `transform_error` and `publication_error` when the last
  publish failed; `status` can be missing, so read it with a default. `config` is the shared
  content with the default layout; a `layouts_count` over 1 means more layouts, which `config get`
  does not show; `config update` writes the shared content and the default layout only and keeps the
  others, except that a screen it adds, renames or deletes is added, renamed or deleted in each of them
  too (say so in the approval ask), so an edit to such a flow goes through [layouts.md](references/layouts.md). The document you transform is the `config` field, and both `update` and
  `validate` take that field alone. Handing `validate` the envelope returns
  `Invalid flow input` — which reads exactly like a broken config and is not one. (`preview`
  is the odd one out: it accepts either.)
- **`status` is not yours to write.** It belongs to the envelope and is **discarded** if you put
  it inside `config`. Do not emit it in a config you send to `update`, and do not treat its
  absence as a defect. (A *browser export* does carry `status` and `id` at the top level — that
  is a different document shape, and phase 5 covers what to do when the user wants a file.)
- **The lock token comes from `flows config get`, `flows draft get` or the current row of
  `flows versions list`, and from nothing else.** The three give one value, and `config update`,
  `draft update` and `versions restore` each take it (`draft update --file` sends the one in its
  file). Your own `draft update`, `layouts add` or `layouts delete` changes it too: after one,
  `config get` into `flow.working.json` again and patch from that read, as on a 409. Your own
  `config update` makes a draft file you hold stale the same way: read the draft again. Two fields share the
  name `updated_at` and mean different things. The `config get` envelope carries it as epoch
  milliseconds (`1787210847609`), and it marks the last change to the **content**, any layout
  included, also one that `config get` does not show. That value
  is the optimistic lock. `flows get`, `flows list` and `flows create` carry an **ISO string**
  (`2026-09-24T12:14:40Z`), and it marks the last change to the flow **row** (name, status). You
  already hold that one after a publish poll, and it is the wrong one.
- **The token is the one your draft is based on, so it lives in `flow.working.json`.** Phase 2's
  `config get` writes it there, and every successful `config update --json` you move into that file replaces it
  with the new one (the echoed value equals the next `get`'s). Read it from that file, never from a
  fresh `config get`, `draft get` or `versions list` just before the write: a fresh read is whoever saved last, which makes the
  lock pass over the very edit it exists to catch.

  ```bash
  UA="$(jq -r .updated_at flow.working.json)"   # right: the version your draft was patched from
  $ADAPTY flows config update <FLOW_ID> --app <APP_UUID> --config-file draft.json \
    --expected-updated-at "$UA" \
    --remote-configs "$(jq -c '.remote_configs // []' flow.working.json)" \
    --json > write.json && mv write.json flow.working.json
  ```

  The `mv` is only on success: a failed write prints its error JSON to stdout, and redirecting
  straight into `flow.working.json` would replace your token with it.

  A raw ISO string fails before anything is sent (`Expected an integer`, exit 2). Never convert it
  to milliseconds to make it fit: the write comes back `409` with *"This flow configuration was
  already updated by <name>"*, naming a person who did not touch it. A `409` on a token from
  `flow.working.json` is a real edit: phase 5 says what to do. Never drop the flag, and never
  re-fetch only the token, to get past it.
- **`config update` has no dry run.** `validate` and `preview` are the pre-flight checks, and
  both run *before* a write — see phase 5 on why that ordering matters.
## The six phases

### 1. Resolve the invocation, then authenticate

Three separate commands, in this order; never join them in one line:

1. `adapty auth whoami`, the readiness check. It hits the server and prints the name and
   companies, so it proves the token works; `auth status` only reports what is stored locally.
2. The block of [Resolve the CLI](#resolve-the-cli), copied as it is. Not `$ADAPTY version --json`
   or `--version` alone and not a script of your own: only the block judges the answer and updates
   the CLI.
3. `$ADAPTY apps list --json` for the `<APP_UUID>` every later command needs.

When step 1 fails, still run step 2, then: with `Could not reach …` (`network_error`), the
network is the problem, not the token, so do not log in. Tell the user the CLI could not reach
Adapty; on a network with an allowlist or proxy, an administrator has to allow both `adapty.io` and
`*.adapty.io`.

Any other failure: log in. **`auth login` opens a browser only at a terminal: from your shell it
prints a code and a link, then waits in the foreground** for the user to approve, holding your
shell, and some agents kill it at their command timeout. Run it detached and read the link off its
log:

```bash
L="${TMPDIR:-/tmp}/adapty-login.log"
$(command -v setsid) nohup $ADAPTY auth login > "$L" 2>&1 < /dev/null &   # setsid only where it exists
for i in $(seq 20); do grep -q 'visit:' "$L" && break; sleep 1; done; cat "$L"
```

Send the code and the link as your next message, on their own: the code expires within minutes.
With a display, also `open` the link for them (`xdg-open` on Linux). Then run
`$ADAPTY auth whoami` every few seconds until it succeeds; the login is saved to disk, so later
shells have it. Never start a second login while the first waits: its code voids the link the
user is opening. When the log says `The code expired before authorization`, start one more and
say why there is a new link.

Then go on with step 3.

**Then check where the request actually starts, because not every run is an edit.** *"I published
my flow"*, *"how do I get this into my app"*, *"nothing shows up in the app"* is a **phase 6**
request: the flow exists and is published, and what is missing is the placement pointing at it,
the app's own call site, or users reaching it. Go straight to phase 6 — phases 2-5 have no work to do — and say that is
what you are doing, so a user who did want an edit can redirect you.

*"How are my screens connected"*, *"where does this button lead"* is a **read**: `flows config get`
the flow into `flow.backup.json`, render its screens if they want thumbnails, and open the map
([phase 4](#4-preview-and-iterate-until-it-looks-right)). Nothing is written, so no approval.

### 2. New flow, or existing flow

Decide this explicitly and say which you chose, because the two paths differ in what they can
destroy.

**Existing flow** — the user names it, or `flows list` and confirm the match back to them
before touching it. Read its `status` with `flows get`: `archived` is a deleted flow, now in the
archive. Every write to it is refused with `Flow is deleted`, and a `flows duplicate` with
`flow_archived`. Say so and offer to bring it back (a request to recover it is the yes); restore it
yourself ([history.md → Bring back an archived flow](references/history.md#bring-back-an-archived-flow)),
then edit the restored flow. Go on only when `flows get` no longer reads `archived`. On a no:

- **`draft.json` or `flow.backup.json` exists** (the flow was deleted during the run): fetch
  nothing. Keep these files and tell the user their names. A new flow made anyway takes
  `draft.json`, with the remote configs of `flow.working.json`.
- **No file exists yet:** fetch once into a temporary file and keep it only on success. If it
  answers, tell the user the file name; if it is refused, say that there is no local copy. A new
  flow made anyway takes the `.config` and the `.remote_configs` of `flow.archived.json`.

  ```bash
  $ADAPTY flows config get --app $APP $FLOW --json > flow.archived.tmp \
    && mv flow.archived.tmp flow.archived.json || rm -f flow.archived.tmp
  ```

If they want a new flow anyway, tell them what a `flows create` and a write drop
([history.md → Look at one version](references/history.md#look-at-one-version)), and make it on
their yes: the one case where a copy is made that way. Its first write names the remote configs:
`--remote-configs "$(jq -c '.remote_configs // []' <that file>)"`. For a flow that is not `archived`,
`flows config get`, and **keep its `updated_at`** for the write, not the one `flows get` or
`flows list` printed.

**Take a backup before the first edit.** It is the baseline of every diff and `before` render,
and the history keeps no draft saves: when `flows versions list` shows a `draft` row, this copy is
the only way back to that draft, so keep it in a folder that survives a reboot, never `/tmp` or
`$TMPDIR`. Published versions stay in the history
([history.md](references/history.md#what-the-history-keeps)).

```bash
$ADAPTY flows config get --app $APP $FLOW --json > flow.working.json
cp flow.working.json flow.backup.json
jq .config flow.working.json > draft.json
jq -r 'select((.layouts_count // 1) > 1) | "LAYOUTS: \(.layouts_count): read references/layouts.md before the edit"' flow.working.json
```

**If `config get` or `config update` dies with `Maximum call stack size exceeded`, the flow is
too large for Node's default stack, not broken.** Run the installed CLI under a bigger stack:
`node --stack-size=4000 "$(npm root -g)/adapty/bin/run.js" flows config get …`. It must be that
flag on `node` itself: `NODE_OPTIONS` refuses `--stack-size`. `config update` prints only after
the server has saved, so **after a crashed update, `config get` before writing again**: the write
has usually landed, and its new `updated_at` is the lock for the next one.

**Two files, two shapes.** `flow.working.json` and `flow.backup.json` are the **envelope**
`config get` and `config update` return; `draft.json` is the **bare config** you edit, check,
preview and send. A flow from `flows create` has no envelope until its first write: author
straight into `draft.json`.

**The text is in the catalog.** Every localizable field holds a `{_lid}` ref, and its per-locale
values live in `localization.content` — so a copy edit or a translation changes
`content[id].values[<localeId>]` and keeps every id, and an entry several fields share changes all
of them ([transforms.md](references/transforms.md) decision 1). For a [custom element field with
Include in Localizations off](references/custom-elements.md#data-what-the-flow-passes-and-what-the-view-sends-back),
edit the Default value only and leave its saved translations in place. Anything you write inline
— a `flowkit` fragment, a catalog template, a hand-written value — gets catalogued before phase 3:

```bash
python3 references/localization.py catalog draft.json
```

When `verify-config.py` reports a string as wrong in the source rather than missing, it names it
once per locale: fix that string in each locale it names, and when more than one variant could be
right, ask the user which.

A fetched config below `schemaVersion` 14 is converted first, the same way; below 12 the user opens
it in the Flow Builder, makes one real edit (an unchanged flow is not saved), saves, and you fetch
again. A `RENAMED` line names a screen that had no valid unique name: tell the user its new name.
The rules:
[flow-schema.md → Localization: the catalog](references/flow-schema.md#localization-the-catalog).

**Patch what you just fetched.** A build script or a `draft.json` from an earlier run predates
whatever was done in the builder since, and `config update` replaces everything
([merge.md](references/merge.md)). If such a copy is lying around, diff it against live, report
the `ADDS`/`CHANGES` as the human's edits, and move it out of the way:

```bash
python3 references/diff-config.py <the-old-local-copy>.json flow.working.json
```

**New flow** — `flows duplicate` once when it starts from a flow the user already has,
`flows create` once only when there is no such flow; the steps and the id every retry writes to:
[build.md → Creating the flow](references/build.md#creating-the-flow).

Then, before editing: **report what the source config contains** — screens and captions,
locales, products, the navigation graph. Before proposing anything; it grounds the user and
catches a wrong flow immediately.

**Confirm the transform.** In scope: add a locale, rewrite copy, add/remove/reorder screens,
branching and conditions, renaming screen ids, and copying a piece of a flow, into another flow
or the same one (a header onto other screens, a second copy of a screen) — its dependency
resolution has a hard-422 class (`flow-schema.md` invariant 8), so it runs through
`references/snippet.py`, never by hand ([snippets.md](references/snippets.md)). A request
outside those is named as out of scope, not improvised.
A copy of a screen and a new screen the user did not name get names as the Flow Builder gives
them (`Plans 2`, `Screen <max+1>`): [flow-schema.md → The envelope](references/flow-schema.md#the-envelope), `screens` row.

If the request is *"save this for reuse"* or *"add the thing I saved"*, run
`references/snippet.py plan` before any `graft` — read [snippets.md](references/snippets.md) first.

If it is *"readable screens in my analytics"*, rename no screen id: `flow_screen_showed` carries
the screen's name as `screen_name` beside the stable id in `instanceId`. Adapty sends neither flow
event to an integration or webhook, so the label reaches their analytics tool only from the app's
flow analytics callback: offer to send `screen_name` from there (the `adapty-integration` skill
writes it, on a yes). Answers (`flow_user_input`) carry only `instanceId`, so for answers offer
the rename. If it is *"give the screens readable"* (or descriptive, new) *"ids"*, that is the rename: run `references/rename-screens.py`, never a hand edit. Before its write, read the flow's
status in `flows get`: `draft` has no events to split; any other status puts the analytics split in
the phase-5 ask. Element ids are never renamed to match
([transforms.md](references/transforms.md) decision 9).

**Were you given a design, or are you choosing it?** Decide the mode, and the teardown that is the reference when you choose: [build.md → Were you given a design](references/build.md#were-you-given-a-design-and-whose-is-it).

**A screen that sells resolves its products before the design; a value only the app knows is an app-set variable; every image or clip is resolved before you write its element.** Read [build.md → Products](references/build.md#products-catalog-first-store-ids-second-create-last), [App values](references/build.md#something-only-the-app-knows-an-app-set-variable) and [Assets](references/build.md#assets-upload-the-file-then-build-with-its-url) at that moment.

**Before you author a construct you have not seen in a real document, count it** in the config you
fetched and in `references/component-catalog.json`; a count of zero is a finding to say out loud
([flow-schema.md](references/flow-schema.md#before-authoring-a-shape-you-have-not-seen-produced-grep-for-it)).

**Resolve the request into schema terms.** The user's noun is rarely the element `type` — there
is no `button` and no `toggle` element, and tabs are a five-element composite. Use the request
map in [flow-schema.md → Vocabulary](references/flow-schema.md), and source any shape the config
does not already contain via
[patterns.md → Where to source a pattern, in order](references/patterns.md).

**Editing one screen of many? Patch in place with a script — never slice the screen out.** An
isolated mid-flow screen **fails the publish gate** the moment it navigates to a screen that is no
longer there, and isolation buys no speed on either gate
([transforms.md](references/transforms.md)). Reach the screen with `jq` or a short Python patch
instead of reading the whole file into context.

**Apply**, preserving every key you did not deliberately change — including unrecognized ones.
**Nested** unknown keys survive a round trip; unknown keys at the **top level of `config`** are
discarded, so never park anything there.

Write the result to a local file. Phases 3 and 4 both work on that file, with nothing saved yet —
**and they apply whether the deliverable is a flow write or the file itself.** "No CLI write
happened" exempts you from the approval gate, never from the phases.

**If the file IS the deliverable, `verify-config.py` warns on a top-level `status` or `id`** and
says what to do: act on it, never paste it through.

### 3. Check the shape, then clear the publish gate

Walk [Verify](#verify) first — it is local and free and it finds every defect at once, which the
commands below do not. Then **all three gates in one call**:

```bash
BASELINE=flow.backup.json KEEP=kept.txt references/gates.sh draft.json <APP_UUID> <FLOW_ID>
```

After a restore, use `flow.backup.after-restore.json` as the baseline.

It runs the structural walk, a read of every bound product and offer against the app (`validate`
passes ids the app does not have) and the publish gate with its schema check over the *same
bytes*, prints one verdict, and exits non-zero only when something blocking was found. **One call,
not three** — the gates cost well under a second each while an extra round trip costs tens of
seconds, so the turns are the expensive part. The three underlying commands, if you need to run one
alone, are in [validate.md](references/validate.md).

**Pass `BASELINE=` whenever you fetched a config** — the pristine copy from step 2; comparing
against it leaves only what your edit caused. Many live flows already have schema findings of
their own; with the baseline they print under `ALREADY IN` and do not block, and without it every
one reads as yours. A brand-new flow has no config to fetch (`config get` answers with an error),
so it runs without one and has nothing older to report.

`validate` runs the **same transform service that gates publishing**, so it is the only pre-write
check here that speaks for the publish gate, and it checks the config against the Builder's schema
of the flow's own `schemaVersion`. It saves nothing and needs no confirmation. The flow must already exist, so on new work it runs after
`flows create` or `flows duplicate`.

**`gates.sh` unwraps an envelope and prints a failed call as `API ERROR`, apart from the verdict**
(it says what to do); run alone, `validate` is read as [validate.md](references/validate.md) says.

> **Done here is a run that printed `valid: true` over the exact bytes you are about to write.**
> It lists the problems of one stage at a time, so fix, re-run, repeat — a shorter list is not progress.

**When `gates.sh` prints `ALREADY IN` under the verdict, those errors were in the live flow before
your edit.** Fix every error it lists under `Yours:`. Then, for the ones that were already there:

1. Copy the draft to a scratch file, fix them there, and run `gates.sh` over that copy. That is
   the only way to see whether your own edit is clean, because their stage can hide anything of
   yours behind it.
2. Once the copy prints `valid: true`, save your edit as the user asked, without the fix, and ask
   with the fix named:

   > Your headline change is ready. The flow already had a problem before I touched it: one text
   > uses a type style the theme does not define, so it cannot be published as it is. Should I
   > point it at the theme's body style in the same save?

   *(The shape, not the words: what is ready, what was already broken, why it blocks publishing,
   the one fix.)*
3. On a yes, save the fixed copy.

**A stage that fails hides the stages after it** — broken element structure hides the
products, and unsettled products hide the actions. That is what makes the local walk above the
fast path rather than the thorough one: it names those defects anyway, at no round trip.
[validate.md](references/validate.md#stages-each-lists-all-of-its-problems-and-hides-the-ones-after-it).

**A schema finding never refuses the flow, and `gates.sh` stops on the ones your edit wrote.** A
value outside the schema (`objectFit: "contain"` where the image knows `fit` and `cover`) comes with
its path and the allowed values. When you chose the value, change it to an allowed one and run the
gates again; never write it and offer to fix it later. When the user gave it, in their file or in
words, name it and the allowed value before the write, and write it only on their word. When they
keep it, append its line from `Yours:` to `kept.txt`, beside `flow.working.json`: `gates.sh` then
prints it as `KEPT` and lets it through, and it is decided, so never suggest changing it again in
this run. After the write it is the flow's own and prints under `ALREADY IN`. What the
schema cannot see — a product the app lacks, a price that disagrees with its period — is
[Verify](#verify)'s. How to read each finding: [validate.md](references/validate.md).

### 4. Preview, and iterate until it looks right

**Render the screens you changed, in ONE call, and get back one strip to look at.** On an existing
flow, `diff-config.py` lists them on its `render:` line.

```bash
python3 references/diff-config.py flow.backup.json draft.json   # render: / no render: / flow-wide:
references/shoot.sh draft.json scr_a scr_b scr_c     # preview + screenshot + montage
APP=<APP_UUID> references/shoot.sh draft.json scr_a  # also draws fonts uploaded since the last publish
```

It previews locally (no `--app`, no auth, no save — file-only tasks included), screenshots each
screen with a watchdog, joins them left-to-right and prints the one path to open. **Open that
image and look at it**, against what the user asked for and — if they gave one — against the
reference image file, re-opened, not remembered.

**Run a batch of three or more screens in the background and wait for it.** A screen takes a few
seconds and can take minutes on a slow host. Each prints a line when it lands, and at
`TIME_LIMIT` seconds (default 300) the run stops and says what to re-run. A screen that scrolls comes back as every scroll position,
left to right, `LOCALE=<code>` renders another language and `APPEARANCE=dark` the dark appearance
([preview.md](references/preview.md#what-a-render-costs-and-which-knobs-do-nothing)).

**A screen that ends in a button bar is rendered twice more, on a short and a tall phone:**

```bash
DEVICE=iphone-se-3 references/shoot.sh draft.json scr_paywall      # 375x667
DEVICE=google-pixel-9 references/shoot.sh draft.json scr_paywall   # 412x924
```

On the tall one, look for an empty band: under the bar, above it, or between rows of a list
(`render-measure.py --column <x>` reports it as a gap). A band means nothing on the screen takes
a tall phone's extra height; on a screen with a hero it goes to the hero
([patterns.md](references/patterns.md#a-tall-phones-extra-height-goes-to-the-hero)). On the short
one, a photo hero should keep about 160pt; if it draws smaller, give it a fixed height and put
the bar in a [`footer`](references/patterns.md#a-bar-that-stays-at-the-bottom-use-footer), so the
small phone scrolls.

**Render only what you changed.** Each screenshot costs seconds, and minutes on a slow host, so the number of
renders *is* the cost of this phase, and re-shooting seven screens to check an edit to one is six
wasted launches. One strip is also one *look* instead of N, and a before/after or
default-vs-selected pair only reads as a *difference* when the halves are adjacent.

**Do not try to speed the screenshot itself up** — shrinking `--virtual-time-budget` does nothing
on a fast host, and parallel Chrome is slower than serial. **`shoot.sh` retries an empty or flat
shot itself and says what to do next**
([preview.md](references/preview.md#what-a-render-costs-and-which-knobs-do-nothing)). A dead render
is never a reason to report the work finished.
Measure rather than eyeball with `references/render-measure.py`. Always try the preview: never decide
from the config's size.

**Every image gets its properties checked here — reference build or not — because no other gate
looks at an image at all.** Read the drawn box off the screenshot, choose `hug` or `fixed` and
`fit` or `cover`, and re-render after each change
([media.md → Geometry](references/media.md#geometry-what-changes-when-the-asset-lands)).

**A screen with price variables is judged and handed over at real price length.** The render has
no store, so a price comes out as `$0.00` and some values as their `{{…}}` token
([preview.md](references/preview.md#what-a-render-cannot-show-you)). Write a sample for each value
the screen shows into a samples file, keyed like the config's `previewValues`, one payment mode per
product at most ([flow-schema.md](references/flow-schema.md#preview-values-previewvalues)). Write
each price in the longest format the app's markets use (`R$ 1.199,90`; `$119.99` when you do not
know them), and render with it: `SAMPLES=samples.json references/shoot.sh draft.json scr_paywall`.
A `LOCALE=` render takes `SAMPLES=` too, in that market's format. Judge that render and hand it
over, saying the prices in it are samples. **The samples reach only the render:** the config gets
none of yours and keeps its own `previewValues` as read, so the Flow Builder shows what it showed
before, not your samples.

**A reference image was given?** Run the fidelity pass before anything is written: [preview.md → The fidelity pass](references/preview.md#the-fidelity-pass-when-a-reference-image-was-given).

**Read [preview.md → What a render cannot show you](references/preview.md#what-a-render-cannot-show-you)
before you report what a screenshot proves** — every blindness listed there is real, and two of them run
the *wrong* way: the render draws things a device will not. Two you act on here: it draws no notch,
no home indicator and no iPhone Duo side bar, so author `safeArea: true`, never pad for the bar by
hand, and hand short-device clipping over as a device check. An `absolute` element's `top` counts from the
screen's top edge, not from below the status bar, on the device as in the render ([patterns.md](references/patterns.md#under-safearea-true-check-where-an-absolute-element-lands)).

**Never stand a lookalike in for a real element** — not for one the preview cannot draw, not for one that looks hard to build: [preview.md → Never fake an element](references/preview.md#never-fake-an-element-to-make-the-screenshot-look-complete).

**Built a screen that advances itself?** Up to 5 s it is On Appear and a device check; a timer ships the timer-digits diagnostic with the first ask: [preview.md → A screen that advances itself](references/preview.md#a-screen-that-advances-itself-ship-the-diagnostic).

**Confirm you screenshotted the flow at all.** A bad `--device`, a broken fragment and a wrong host
all render as *pages* that pass a "did anything draw" check. `shoot.sh` uses the page's file
input ([`preview-with-playwright.mjs`](references/preview-with-playwright.mjs)) whenever it can; if
it fell back to the URL route and the render is blank, slow or wrong, run the install command it
prints — do not shrink the config. If you cannot render at all, say
so and ask the user to look at the links `shoot.sh` prints; never report the work finished on a clean validate.

**Asked for an App Store review screenshot of a flow screen:** [preview.md → When to take an App Store review screenshot](references/preview.md#when-to-take-an-app-store-review-screenshot).

**A missing element may not be your bug, and a clean preview is not the builder opening the flow.**
Both, with the four surfaces and what each one proves:
[preview.md](references/preview.md).

**If you chose the design, grade what you built with the teardown before you hand it over**, every screen of a sequence at once: [preview.md → Grading what you designed](references/preview.md#grading-what-you-designed-the-teardown-pass).

**Show how the screens connect when the strip cannot.** A strip is in `screens[]` order, so it
hides every branch, skip and loop. Draw the map and open it in the user's browser:

```bash
python3 references/canvas.py draft.json --open     # canvas.html beside the config, renders as thumbnails
```

When to open it and what to check on it: [preview.md → The flow map](references/preview.md#the-flow-map-when-to-open-it).

**Iterate here.** Anything off, go back and fix it, then re-run phases 3 and 4. Nothing has
been saved yet, so an iteration costs a screenshot rather than a write.

**The native check: once you think it is ready, look at a real device render, sparingly.** You
work in the web preview. A native render (the real iOS and Android SDKs drawing the same file)
answers one question: does a device show what the preview shows? Each order uses the account's
render quota, so it is never part of the edit loop:

- **Check** a screen you built, or whose layout you changed: an element added, moved or resized,
  a new stack, a carousel, an emoji, an `absolute` position, a font. At most three screens a run,
  the riskiest first, unless the user asks for more.
- **Do not check** a screen where only text, a translation, a colour, an image file, a product or
  an action changed.

```bash
APP=<APP_UUID> FLOW=<FLOW_ID> references/native-check.sh draft.json scr_a   # one screen a call
```

Open every image it names: web preview, iOS and Android, side by side in one. **The device has to look
right.** Usually that means it looks like the preview: change the config until the device matches
and the preview still looks right, then check again, at most twice a screen. With a design
reference, or a visible bug in the preview, a device that looks right is enough. Placeholder
products and prices and the status bar are no difference. Another phone size is none either,
unless it leaves the layout uneven (a line that wraps on one phone only, tiles of unequal
height): fix that, because some user has that phone. A difference no config change fixes
stops the work: tell the user what differs on which platform. Every difference goes into the
feedback note. Exit 3 means this run cannot order one (a view-only sign-in, a flow not in Adapty yet): say so once in the reply, in the line it prints, and go on.
Exit 4 names the place that does not build, and 5 and 6 mean wait: never edit the config for
them, and never order a screen again. Reading the images:
[preview.md → Native renders](references/preview.md#native-renders-the-preview-against-a-device).

### 5. Get approval, then deliver — a write or a file

**Whether you need a yes before writing is decided by one observable fact: does the target flow
already have a config?**

**It does not** — a flow you just created with `flows create`, whose `config get` 404s. Write it.
There is nothing to lose and nothing to overwrite, and stopping to ask would be friction over an
empty document. Report what you wrote afterwards.

**It does** — anything you fetched in phase 2. **Stop and get an explicit yes before the write.**
`config update` replaces the entire config: no partial write and no undo. A draft you replace
exists in exactly one other place — the phase-2 backup; a published version stays in the history.
Put all of this in front of the user in one message and wait:

**First, compute what the write destroys — never describe it from memory.** Run this on the bytes
you are about to write, after the last edit:

```bash
python3 references/diff-config.py flow.backup.json draft.json      # REMOVES = what you destroy
```

After a restore, use `flow.backup.after-restore.json` in place of `flow.backup.json`.

The **backup** is the baseline, not your working file: it is the one copy nothing in the run has
touched, so it is the only honest answer to "what was there before me". (An edit that landed after
you fetched is the lock's job, not this one's.)

**Every `REMOVES` line goes in the ask below**; `diff-config.py` says what to do with one you cannot
trace ([merge.md](references/merge.md)).

**Then weigh it: the user's phones download every byte of it.** On the same bytes:

```bash
python3 references/weigh-config.py draft.json      # exit 1 = something heavy to tell them
```

Exit 1 fills the weight slot of the ask below; exit 0 drops it. The weight of a clip you added has its own slot, on either exit. What it weighs, what the slot says and each fix on their yes: [media.md → Weighing a config](references/media.md#weighing-a-config-before-a-write-or-a-publish).

**Then show them the change — an approval on a description is not an approval on the screen.**
Split it in two, because the two halves need different things from the reader.

**Screens that changed — one row each, so "there are four of these" is visible at a glance.**
Render every screen on the `render:` line from the draft, and its `before` from the backup (`preview` takes the
backup envelope as-is, no `jq`). A new screen has no before; say so rather than dropping the row.

> | Screen | What changed | Look at |
> | :-- | :-- | :-- |
> | Paywall *(new)* | outcome rows, two plans, trial badge | [Paywall, after](<path to the render>) — open in your browser |

Name screens as the builder shows them and link each render with the screen name as its text — the
file name is yours, not theirs.

**Changes with nothing to see — list them separately and say why.** A reader who has just looked at
four screenshots will otherwise assume the pictures were the whole change:

> - Daily goal: the Continue button now opens the paywall instead of closing the flow.
> - The two new plan cards are registered with their products, so the flow can publish.
> - 38 texts translated into German, checked for overflow in a German render. Two plan titles were shortened to fit their cards. The 4 images stay the same in every language.

**Open exactly one of them live, and mark which row it is.** You are on their machine, so open it
rather than handing over a command to paste:

```bash
URL="$($ADAPTY flows config preview draft.json --screen <id>)"
open "$URL"          # macOS; xdg-open on Linux, start on Windows
```

The explicit opener is needed because your shell captures stdout, so the CLI prints the URL instead
of launching a browser as it would on a terminal. `preview` is fully local — no auth, no app id, no
write. **Print the command instead only when there is no display** (remote or headless) and say
that is why.

One tab, whatever the size of the change: the page renders a single screen and **does not walk the
flow**, so N tabs is N times the noise and still not the flow. Open the screen whose *state* matters
most — a picker, a toggle, a selected plan — because state is the one thing a static PNG cannot
show. **Identical screenshots do not mean an identical config**
([preview.md](references/preview.md)); that is what the second list is for.

> About to save over **<flow name>**, currently <status, as the dashboard shows it: draft, published, has unpublished changes>.
>
> <the two lists above>
>
> Removes: <each `REMOVES` line in plain words, traced to the request that asked for it — or "nothing">.
> I kept a copy of the current version, so I can put it back if you need it.
>
> `<only if the save adds a custom element:>` After the save, I can add `<what each view shows>`
> to your app — `<Type>`/`<ID>`, … — which is what users see in place of the fallback.
>
> `<only if the weigh exited 1:>` Load time: <the three sentences the weigh printed under "Say
> this", as they are: what is heavy, what it does to the person opening the flow, what I can do>.
>
> `<only if the save adds a clip and the weigh printed it under "Clip weight":>` The clip weighs
> `<size>` on a phone.
>
> `<the last line, one question:>` Save it? `<or, with the weight slot, in its place:>` Fix
> the weight first, or save as is?

An example of the weight slot's shape, not words to copy:

> Load time: the image on Welcome is a 2.3 MB JPEG, 4× wider than any phone screen shows. On a
> slow mobile connection people see a blurred placeholder there for about 13 s, while they decide
> whether to go on. I can convert it to WebP (usually 70-90% smaller, it looks the same) if you
> want.
>
> Fix the weight first, or save as is?

Do not paraphrase this into "shall I save?" — the flow name, the status, what it removes and the
way back are the content, and an approval given without them is not informed. Wait for a yes; a
screenshot the user liked is not one.

**If the flow is `published`, disclose what the save changes — then edit in place on their yes.**
A `published` flow you save becomes `dirty`: the status is visible to their whole team, while end
users keep seeing the published version until the next publish, and that version stays in the
history. A restore of the live version (`flows versions restore`) brings its content back to the
draft, but the status stays `dirty` until the next publish. Put that in the approval ask and
proceed — editing a live flow is the normal case, and the preview pair, the backup and the lock
exist precisely so it is safe. Suggest a copy only when the work is exploratory — a redesign the
user wants next to the original — never as the default answer to an edit. Make it with
`flows duplicate`, with the content the user picks when the flow is `dirty` (the draft or the live
version), and edit the copy
([history.md → Duplicate a version to a new flow](references/history.md#duplicate-a-version-to-a-new-flow));
never with `flows create` and a write of this config (the one exception is an archived flow the
user will not restore, [phase 2](#2-new-flow-or-existing-flow)).

A published version comes back from the history
([history.md → Restore a version](references/history.md#restore-a-version)); the backup brings back
only the draft from before your first write. **Restoring from the backup — verified end to end.**
Lock it on the version your last write left in `flow.working.json`, so a restore cannot erase an
edit someone made after yours:

```bash
jq '.config' flow.backup.json > restore.json
$ADAPTY flows config update $FLOW --app $APP --config-file restore.json \
  --expected-updated-at "$(jq -r .updated_at flow.working.json)" \
  --remote-configs "$(jq -c '.remote_configs // []' flow.backup.json)" --json > write.json \
  && mv write.json flow.working.json
```

Verified byte-identical on a real flow — so the recovery is real, but only if phase 2 actually
took the backup, which is why that step is not optional.

Only then, and always as this one command: it checks the same file first and writes only on a
clear verdict, so no write goes out unchecked.

```bash
# the lock is the version draft.json was patched from; the mv stores the next one on success
ADAPTY="$ADAPTY" BASELINE=flow.backup.json KEEP=kept.txt references/gates.sh draft.json $APP $FLOW \
&& $ADAPTY flows config update $FLOW --app $APP --config-file draft.json \
  --expected-updated-at "$(jq -r .updated_at flow.working.json)" \
  --remote-configs "$(jq -c '.remote_configs // []' flow.working.json)" --json > write.json \
  && mv write.json flow.working.json
```

**Send the remote configs back on every write, restore included:** a write without
`--remote-configs` is refused (exit 2). `[]` deletes them all, so it is for a flow that has none.
Each entry is `{"locale", "data"}`, and `data` is the JSON as a string: a new one is
`[{"locale": "en", "data": "{\"flag\": true}"}]` (`jq -cn --arg d '<json>' '[{locale: "en", data: $d}]'`).
An older CLI, or an MCP call without `remote_configs`, gets a 400 instead (`is required: a write
replaces the stored list`, or `Field required`). **On a new flow, whose `config get` answers 404,
resend with `[]`.** On any other flow **never answer it with `[]`** — update the CLI and re-resolve
`$ADAPTY` (over MCP, skip this), run `flows config get`, and send its `remote_configs`.
Each entry is `{locale, data}`, and `data` is a JSON **string**, not an object; an object is
refused with `400 Input should be a valid string`, so encode a new one with jq's `tojson`.

Validate and preview both run on a local file, which is why the write comes last: one write when
the thing is right, instead of one per iteration. If you have already written and then found a
problem, that is fine: the `mv` already put your write's `updated_at` in `flow.working.json`,
so the next write locks on it with no extra read.

**The write checks what it stored.** Its answer starts with `validation` (`valid`, `issues`,
`warnings`, as `validate` gives them for the bytes you wrote); over MCP, `flows_config_update` and
`flows_config_edit` return it too. It never refuses the write: on `valid: false` the config is saved
and cannot be published, and its warnings are read as the gate's are. `checked: false` means the
check did not run, so run `gates.sh` over the bytes you wrote.

**That `--json` redirect *is* the read-back — no extra call.** The write returns the **same
envelope as `get`**, plus `validation`, so your working file is already in sync for the next round, and you can diff
it against what you sent. A faithful round trip is the norm, so any difference is a real finding —
a top-level key that vanished, a `status` you should not have emitted. The one expected
difference: the server echoes the legacy top-level `locales` and `defaultLocale` back, which
`localization.py catalog` drops from what you send. Those two keys alone are not a finding.

A write that changes nothing does not bump `updated_at`, so re-running the same
content is not a fresh lock token. **On a 409** (*"already updated by <name>. Reload before
saving…"*, exit 1) someone saved or published the flow since you fetched it and nothing was written: re-`get`
into `flow.working.json`, re-apply your change **to their config**, tell the user the flow was
saved in between by the person the message names (often the user themselves, in the builder),
and write again. The builder can auto-save a cleanup of `states` that bumps
the version and that `diff-config.py` does not show: diff the raw JSON when the summary is empty.
When both are empty, the change was in a layout that `config get` does not show (`layouts_count`
over 1): say so, not that their version differs; re-get and re-apply as usual.
Never force
past it and never re-send your local copy — that is the content that would erase their work. If
their version differs in ways you did not author, ask rather than restore.

**On `Flow is deleted`** someone archived the flow after you read it: nothing was
written, and no write to that id can succeed. Say so; your draft is intact in `draft.json`, and a
new flow made anyway takes its content, with the remote configs of `flow.working.json` and no
`--expected-updated-at`. Go on as for an `archived` flow in
[phase 2](#2-new-flow-or-existing-flow), with no fetch; after the restore, fetch it again and
re-apply your change as on a 409.

**If you rebuilt the config from a script rather than patching the fetched one, you have the wrong
document** — a rebuild replaces the live flow, taking `_meta.screens` and the `screens[].products`
registry it derives from ([products.md](references/products.md)) and every manual edit with it. Patch the fetched config;
[merge.md](references/merge.md) names the only two cases where a rebuild is right. `verify-config.py`
refuses a patched-in screen whose ids repeat the live ones (it names the fix).

#### The file deliverable

When the user asked for a file rather than a write: no approval gate, and what the closing report and the import must carry: [transforms.md → The file deliverable](references/transforms.md#the-file-deliverable).

**Never end with the work in a local file.** `config update` is the only save this surface has, and
saving is where you stop by default. Publishing is a separate, explicitly confirmed step the user
asks for — never something you fold into a write.

**When your host's permission layer blocks the write** (a refusal from your tool runner, not an
answer from the CLI), keep the validated `draft.json` and `flow.working.json` where the user can
see them, give the exact `config update` command above with absolute paths for them to run, and
stop. Do not retry the write another way.

**When a placement shows this flow, read who it reaches before the callout:** [publish.md → Before a publish](references/publish.md#before-a-publish-read-who-the-flow-reaches).

**Then end with this callout, every time.** A save is not a release, and it takes their word to
finish it. Fill the slots and keep all three steps plus the closing line — that line is the
point. **If the user asked you to publish and you did,** the heading becomes "Published — live
on `<placement>`" (or "Published — not on a placement yet"), step 3 and the closing line go, and
the rest stays.

**Asked to publish?** Read [publish.md](references/publish.md) first: the Terms and Privacy URLs, the weigh, the call, its poll and the size read.

> **Saved as a draft — your users can't see this yet.**
>
> 1. Review it in the builder — refresh the page if it is already open:
>
>    https://app.adapty.io/flows/<FLOW_ID>/builder
>    `<only for an element that starts hidden and an On Appear Show with an animation reveals;
>    never for one a tap, a condition or a sheet shows:>` The builder shows `<screen>` without
>    `<each such element, by what the user sees>`: it appears when the screen opens on a phone.
>    `<only for a screen whose background changes with a tab or plan, one link each:>`
>    [`<screen>` with `<that tab or plan>` selected](<render of the copy with it as the default>)
> 2. Preview it on a real device and check <the specific things this build could not verify>.
>    `<only if the flow has a media fade:>` Apps on an Adapty SDK older than 4.4 show
>    `<the faded image or video, by what the user sees>` whole, without the fade.
>    <the QR image line if they asked for one; otherwise this line:>
>    Want a QR code to scan with the Adapty mobile app? Just say so and I'll make one.
> 3. Publish: say the word and I'll do it, or use Publish at the top right of the editor. After
>    that I can attach it to a placement, which is what makes your app show it.
>    `<only if a placement shows this flow:>` About `<n>` people a week start it on
>    `<placement>`, and a publish changes it for all of them. `<only for a change buyers see:>`
>    To measure the change first, I can set up an A/B test of a copy against the live version.
>    `<only if a product card has no product chosen:>` Publishing is blocked until you choose
>    the products for `<the cards, by label>` — tell me which, or pick them in the builder.
>
> `<only after your publish, if weigh-config.py live exited 1:>` Load time: <what it printed under
> "Say this", as it is>.
>
> `<one line, only if the phase-2 missing-assets list still has open items:>`
> `<n>` assets are still placeholders — see the list above.
>
> `<only if you added a clip and no ask before this save said its weight:>` The clip weighs
> `<size>` on a phone.
>
> `<only if a still picture you drew is on a screen:>` The `<picture>` is my drawing, so send me
> your own art if you have it. I can also make `<one thing in it>` `<move>` in a short loop: want me to?
>
> `<only if the flow has app-set values:>`
> It uses `<n>` values only your app knows — `<name>`, `<name>` — and everyone sees the fallback
> until your app passes them. `<only with an On app value route:>` `<screen>` waits for
> `<name>`; until your app sends it, users move on only with `<the button or timer>`.
> Want me to update your app code to pass them now?
>
> `<only if the flow has custom elements:>`
> `<n>` boxes are drawn by your app — `<Type>`/`<ID>`, … — and everyone sees their fallback until
> an app release draws them. `<required when verify-config.py printed "Variables rows": each line
> as it is, one bullet each, after:>` Your code and the builder's Variables section share these
> names:
> - `<the line>`
>
> Want me to add those views to your app now?
>
> `<the closing line, by the flow's status:>`
> `dirty` — Until you publish, everyone continues to see the previous version.
> `draft` — Nothing is live yet: nobody sees this flow until it is published and attached to a
> placement.

**Offer the QR in slot 2, never the preview link, and make it only on a yes, after the write:** [preview.md → Offering the device-preview QR](references/preview.md#offering-the-device-preview-qr).

**Fill that slot with the actual list, never with "check it works".** You know which of your
choices the render could not reach — a branch that fires on tap, a toggle, a locale you did not render, a
progress bar that advances, a screen that advances itself, glyph metrics that differ on iOS. A
generic instruction gets skipped; three named things get tapped, and the defects that reach users come through the gaps
this slot exists to hand over
([preview.md](references/preview.md)).

**An app value is not done until the app passes it:** on a yes to the callout's offer, write that code as [custom-tags-code.md](references/custom-tags-code.md#writing-the-code-that-passes-an-app-value) says.

**A custom element is not done until the app draws it, so offer the view, and on a yes write
it** — the callout line above, then the steps in
[custom-elements.md](references/custom-elements.md#on-a-yes-the-apps-view).

### 6. Attach it to a placement, then hand the ID over

**When a flow reaches `published`, the user says it has, or the request starts here (phase 1):** offer to point a placement at it, never unasked. The steps, the placement ask (the fourth fixed block) and the handoff: [placements.md → Attaching a flow](references/placements.md#attaching-a-flow-to-a-placement-the-procedure).

## Safety

**Pass `--expected-updated-at` on every write except the first**, taken from `flow.working.json`
as [the CLI surface](#the-cli-surface) says. A stale value fails instead of clobbering, so this is
a real guarantee rather than a warning; omitting it is last-write-wins and will silently overwrite
an edit someone else made in between.

**The lock is not a merge.** It guards the *timing* of a write and says nothing about its
*content*: a document that was never based on the live config — regenerated, or patched from a
stale local file — passes the lock and overwrites the flow anyway. So patch what you fetched, and
diff before you write ([merge.md](references/merge.md)).

**Never write to a flow the user did not name.** `flows list` is for finding the right one and
confirming it back to them, not for picking one yourself.

**`config update` replaces the whole config.** There is no partial write and no undo; the history
keeps the published versions, not the draft saves ([history.md](references/history.md)). Prefer a
new flow for new work: `flows duplicate` of the flow it starts from (a write of a fetched config
loses what [history.md → Look at one version](references/history.md#look-at-one-version) names),
`flows create` only for a flow with no source. Make it once: a retry writes to the flow you
already made.

**Overwriting an existing config needs an explicit yes.** Phase 5 owns the form. The gate is keyed
to whether the flow already has a config, not to how confident you feel about the edit — a clean
validate, a good screenshot and a user who liked the design are all upstream of the question and
none of them is an approval.

**Deleting a flow is an archive, and it needs a yes.** There is no `flows delete`: `flows archive`
moves the flow to the archive, and `flows restore` brings it back
([history.md → Bring back an archived flow](references/history.md#bring-back-an-archived-flow)).
Name the flow and ask, a throwaway you created yourself included, then run
`$ADAPTY flows archive <FLOW_ID> --app <APP_UUID> --yes --json`. A run nobody can answer
archives nothing, a scheduled one included: it names the flows and stops. A refusal (`Flow can not be
removed while it is in use.`) lists the A/B tests that use the flow in `error.data.ab_tests` (over
MCP, `data.ab_tests` of the error): say them and archive nothing. An archive of a flow that is
already archived succeeds again. A flow that is the only content of a placement is archived
with no refusal, and the SDK keeps serving it from that placement: read each placement with
`placements get` (the list has no flows) and, when one shows the flow, say so before you ask. When `$ADAPTY flows archive --help` and one
`npx --yes adapty@beta flows archive --help` say there is no such command, tell the user where to
delete it in the dashboard.

**A font change that touches a stored face needs a yes:** the app's fonts are shared by all its
flows. Follow [the font collision steps](references/media.md#uploading-a-font) and ask before you run
the printed replacement. A face update on a family other flows use needs a yes too, and
`fonts faces replace` always needs one. A new upload that collides with nothing needs none.

`validate` and `preview` change nothing and cost nothing. Use them freely.

## Verify

Walked in phase 3 **before** the two commands, because this finds every row at once locally where
`validate` holds a later stage back until the earlier ones pass.

**`references/verify-config.py` ships and phase 3 runs it, and it mechanises all but two of the
referential rows.** So do not re-derive them by eye: run it, and read its output as the checklist.
The full statements — what each invariant is, what breaks it, what a violation does — are
[flow-schema.md → Invariants](references/flow-schema.md#invariants), which owns them.

**What the tool cannot answer, and you must:**

| Check | Why no tool catches it |
| :--- | :--- |
| `fill` keeps the form the input used — object or array, **never converted** | the form is only wrong relative to the input you fetched |
| an image URL is one **`flows media upload` or an upload over MCP answered in this session** | a plausible `public-media.adapty.io` path is indistinguishable from a real one |
| `_meta.icons[].raw` is **real** SVG — resolved through `icons.py`, not written by you | presence is checkable, authenticity is not |
| **every price variable's field agrees with its product's period** | needs the catalog, not the config |
| a word with its own colour in a text you recolour for a state keeps that colour there; change it in the state's `inlineColors` ([trap 31](references/flow-schema.md#31-a-states-text-color-does-not-reach-a-word-with-its-own-colour--the-states-inlinecolors-does)), never by removing its colour, which changes it in every state | a removed colour shows only against `--baseline` |

That last one is a **hard stop, not a disclosure**: if the catalog has no product with the period
the design needs, stop before the write.

**Publish blockers** ([Common issues](https://adapty.io/docs/flow-common-issues.md)): a screen with
zero elements, a product element with no product, an incomplete interaction. `validate` lists them
a stage at a time. **Never treat a publish blocker as protection for a defect you left in** — the user clears
blockers, and clearing one often activates whatever it was masking
([products.md](references/products.md)).

**Warnings — report, never "fix":** an unreferenced component; a declared but unreferenced entry in
`variables[]` or `theme`; an inert `conditional` whose branches all resolve to `nothing`. Real
configs contain all of these.

**One warning splits by authorship: a catalog value under an undeclared locale id.**
`verify-config.py` says which way each goes.
