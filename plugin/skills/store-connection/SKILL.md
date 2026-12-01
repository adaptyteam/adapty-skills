---
name: store-connection
description: Use when a user wants to connect an Adapty app to the App Store or Google Play, or to check or fix that connection — the Apple App ID, the In-App Purchase key, the App Store Connect API key, the shared secret, the promotional offers key, the App Store server notification URL, the Google service account key, the Pub/Sub topic for Play Console's real-time developer notifications, and a test notification that proves Adapty gets the store's messages. Triggers on "connect my app to the App Store", "connect Google Play to Adapty", "upload my In-App Purchase key", "here is my .p8 file", "set up the service account key", "where do I get the issuer ID", "set up App Store server notifications", "what topic do I paste in Play Console", "send a test notification", "is my store connected", "Adapty gets no renewals", "replace my In-App Purchase key". Not for products in the stores (`adapty-integration`) or a sandbox purchase that fails (`purchase-testing`).
---

# Store connection: connect an app to the App Store and Google Play

Adapty validates purchases and learns about renewals, refunds and cancellations only when the
app is connected to each store it sells in: the store keys are in Adapty, and the store sends its
server notifications to Adapty. This skill walks the user through it in order, from the
connection status to a received test notification, through the CLI's `stores` topic or the
Adapty MCP tools `stores_*`. The user makes the keys in App Store Connect, Google Cloud and Play
Console; you write them to Adapty by file path, set what the CLI or MCP can set, and say exactly
what the user sets in the store's console. **A key goes to Adapty only as a file path: you never
open, print, paste or copy a key file's content, and never ask the user to paste a key into the
chat.** How it works in the dashboard: https://adapty.io/docs/app-store-connection-configuration
and https://adapty.io/docs/google-play-store-connection-configuration

It does not own:

- **Products in the stores** and the SDK code → `adapty-integration`.
- **The first sandbox purchase and a failed one** → `purchase-testing`.
- **Refund Saver and Retention Messaging,** which need this connection first → `refund-saver`,
  `retention-messaging`.
- **The store consoles themselves:** you never sign in to App Store Connect, Google Cloud or Play
  Console for the user, and never change a role, a permission or an organization policy there.

## How you sound

- **"I" for what you do, "you" for what they do.** Lead with the answer, number the console steps,
  end on one next step; no opener, no recap. Name a skill only when the user must act on it
  themselves.
- **Say what a setting does, not its field name:** "the key that lets Adapty validate purchases",
  never `in_app_purchase_key`, except inside a command.
- **A fixed block where a decision is made (the yes card), one line otherwise.** Say each thing
  once.
- **Bold the one thing not to miss,** at most once per block.
- **Be honest about scope:** say what no read can see (the Play Console setting, the Sandbox
  Server URL) and how the user can check it.
- Full, clickable links. A docs page is read as its `.md` URL; the user gets the same URL without
  `.md`. Reply in the user's language; the consoles' own words stay ("Users and Access").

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

**A command with no tool, and a script that runs `$ADAPTY`, need the CLI** (`segments create` has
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

**This skill prefers the CLI** when both are ready: it writes each key from its file path in one
command; over MCP each key needs an upload link and a `curl` command.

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

Then probe `$ADAPTY stores --help`. If it reports no such topic, try
`npx --yes adapty@latest stores --help` once, then `npx --yes adapty@beta stores --help` once
(use the first form that works). If all fail, say the CLI does not set the store connection yet
and offer MCP when it is ready, else the dashboard steps in the store's reference. **Each `stores`
command below has this fallback:** a command its `--help` does not list gets the same two tries,
then the dashboard step for that setting. A `stores` command that exits 4 with
`stores_not_supported` means the Adapty server does not have it yet: nothing was read or
written; use the dashboard steps. Do not compare version numbers. `--yes` on `npx` is required:
without it `npx` waits for a confirmation nobody gives. In `zsh`, run `setopt shwordsplit` before
using a multi-word `$ADAPTY`. Write a literal `adapty` in a command you show the user.

Every `stores` command takes `--app <id>`, the Adapty app UUID from `$ADAPTY apps list`;
`apps update` takes that UUID as its first argument instead. Read with `--json`; take the other
flags from the command's `--help`. Over MCP, use the tool of the MCP column below: it wins over
the name rule of "CLI or MCP".

| CLI | MCP | Does | Yes |
|---|---|---|---|
| `stores status` | `stores_status` | each store: bundle ID, the IDs of each key and whether it is set, the notification URL, the topic, the last notification, and `next_step` | no |
| `stores notification-urls` | `stores_notification_urls` | the App Store notification URL and the Google push URL | no |
| `apps update <app> --apple-bundle-id <id>` or `--google-bundle-id <id>` | `apps_update` | the bundle ID (package name) of a store | yes card |
| `stores app-store set --apple-app-id <id>` | `stores_app_store_update` | the Apple App ID | yes card |
| `stores app-store set --in-app-purchase-key-file <path> --in-app-purchase-issuer-id <id> --in-app-purchase-key-id <id>` | upload link, `setting` `in_app_purchase_key` | the In-App Purchase key | yes card |
| `stores app-store connect-key --key-file <path> --issuer-id <id> --key-id <id>` | upload link, `setting` `app_store_connect_key` | the App Store Connect API key | yes card |
| `stores app-store set --shared-secret-file <path>` | upload link, `setting` `shared_secret` | the shared secret | yes card |
| `stores app-store set --promotional-offers-key-file <path> --promotional-offers-key-id <id>` | upload link, `setting` `promotional_offers_key` | the promotional offers key | yes card |
| `stores play-store set --service-account-key-file <path>` | upload link, `setting` `google_service_account_key` | the Google service account key; Adapty also makes the topic | yes card |
| `stores play-store topic --topic projects/<p>/topics/<t>` | `stores_play_store_topic` | moves Adapty to the user's own topic | yes card |
| `stores app-store check`, `stores play-store check` | `stores_check` (`store`) | asks Apple or Google whether each stored key works; writes nothing | no |
| `stores app-store test-notification`, `stores play-store test-notification` | `stores_test_notification` (`store`) | sends a test notification | no |
| `stores app-store test-result --token <t> --requested-at <time>`, `stores play-store test-result --requested-at <time>` | `stores_test_notification_result` (`store`, `requested_at`, `test_notification_token` for the App Store only) | the test's result | no |

**A key flag takes a file path, never a value.** The CLI refuses a key text in a flag, a value
flag such as `--shared-secret`, and a missing or empty file with exit 2, and prints neither the
value nor the path. The shared secret goes in a text file too: the user saves it there.

**Over MCP a key goes through an upload link,** never as a tool argument:
`uploads_create_store_key` with `app_id`, `setting`, `issuer_id` and `key_id` where the setting
has them, and `replace` (false unless the user said yes to a replacement). Its answer's `command`
is `curl -T <file> "<upload_url>"`: run it with the path in place of `<file>`, and read the
answer: the connection status, or the refusal. The link works for 3 minutes and for one saved
key; a refused send leaves it usable until then, and a second send after a saved key answers
409 `upload_link_used`: make a new link. When your sandbox blocks the send, follow the answer's
`if_blocked`. With no shell to run `curl` (a chat with no code execution), the key goes through
the CLI on the user's computer, else the dashboard step of the store's reference.

Exit codes: 0 done (also any check result or test status: read them); 2 bad input, nothing sent; 3
no sign-in, or `edit_rights_required`: a company owner or admin gives edit rights; 4 the server's
refusal, with its code; 5 network; 6 a confirmation is needed (below).

## The yes rules

Every write (each row with a yes card) runs only after the user's yes to its card, over the CLI
and over MCP alike. Only an answer to the card counts. Reads, checks and test notifications need
no yes.

- **The card names** the store, the setting, the file's name (never its content), the key ID and
  issuer ID, and what it changes: "Adapty validates the app's App Store purchases with this key
  from now".
- **Then run the `stores` write with `--yes`.** Without it, the CLI asks at a terminal and exits 6
  `confirm_required` elsewhere, with nothing sent. `apps update` has no `--yes` and asks nothing:
  after the yes, run it as the table shows.
- **A replacement is its own yes.** Read `stores status` before each write. When the setting is
  already set, the card says so, with the stored key's ID (the shared secret has no ID: the card
  says that one is set), and that **the stored key cannot be
  restored**: a wrong new key stops purchase validation for every user of the app. Only after a
  yes to that, run `--replace --yes` (MCP: a new upload link with `replace` true). A write that
  exits 6 or answers 409 `store_key_already_set` names the stored key: show that, ask, and only
  then replace.
- **An unattended run never writes** (a scheduled run, a script, no user to answer): it reads,
  then stops and reports the card and the command for the user, written with a literal `adapty`.

Example of a card's shape, not words to copy:

> Write the In-App Purchase key to Adapty for Atlas.
> - File: SubscriptionKey_ABC123DEFG.p8 (I pass the path; I do not open it)
> - Key ID ABC123DEFG, issuer ID 57246542-…
> - From now Adapty validates the app's App Store purchases with this key.
>
> Write it?

## Workflow

1. **Read `stores status`** and lead with what it means for each store the app sells in: what is
   set, and the next missing step (`next_step`). Then go step by step in this order, reading
   `stores status` again after each write. `next_step` null means every step that a read can see
   is done; it never proves the Play Console setting (step 3).
2. **App Store** — the console steps, where each key is and the test:
   [references/app-store.md](references/app-store.md). In order: the bundle ID, the Apple App
   ID, the In-App Purchase key, the notification URL in App Store Connect (Production and Sandbox,
   Version 2), the test notification and its result, then the App Store Connect API key, the last
   step of `next_step`. Do not call the App Store connected before that key is set. Only when the
   user needs them: the shared secret, the promotional offers key (never a `next_step`).
3. **Google Play** — the console steps and the test:
   [references/google-play.md](references/google-play.md). In order: the package name, the
   Google Cloud service account and its key, the Play Console permissions, the key write, the
   topic from the status pasted into Play Console (or the user's own topic with `topic`), the
   test notification and its result, then the Play Console test button. Whatever `next_step`
   shows after Adapty's own test message, only the Play Console test button proves the Play
   Console setting.
4. **Check the keys** with `check` when the user asks whether the connection works, or after a
   write: each key is `valid`, `not_valid`, `not_set` or `unavailable` (no answer from the store:
   retry later).
5. **End** with each store's state in one line and one next step: a purchase test →
   `purchase-testing`.

**Stop and tell the user, do not work around it,** when a console needs a role the user does not
have (Admin or Account Holder in App Store Connect; in Google Cloud a role that makes service
accounts and keys and grants roles, such as Owner; admin in Play Console), when an organization
policy blocks a step (for example a policy that blocks service account key creation), or when a
console asks for a second factor: say who can do that step, and wait.

## When it does not work

- **`store_bundle_id_missing`:** set the bundle ID of that store first (`apps update`), with its
  card.
- **`store_key_rejected`:** Apple or Google did not accept the key: a wrong key ID or issuer ID, a
  revoked key, or a key of another account. Ask the user to check the IDs against the console; a
  new key is a new file.
- **`store_setting_format_invalid`, `store_setting_empty`, `store_key_parts_missing`:** the file or
  an ID has the wrong shape, is empty, or a part of the key is missing: the field names which.
- **`store_key_not_set`:** a test notification or a topic write needs a key that is not stored:
  write that key first.
- **`google_pubsub_permission_denied`:** Adapty could not make the topic in the key's project:
  the service account has no Pub/Sub Admin role, or the Cloud Pub/Sub API is off there. The key
  was not saved: check both in [references/google-play.md](references/google-play.md), "2. The
  service account and its key", then write it again.
- **`store_unavailable` (503):** Apple or Google did not answer; nothing was saved. Retry once
  later.
- **A write that timed out:** read `stores status` before anything else; never repeat a write the
  status shows as done.

## Never

- **Never open, print, paste, copy or summarize a key file,** also to check it; never put a key in
  a flag, a tool argument, the chat or a file you write.
- **Never replace a stored key without its own yes,** and never ask for that yes before the user
  has seen the stored key's ID (for a shared secret: that one is set).
- **Never set a console setting for the user** or change a role, a permission or a policy.
- **Never guess an ID:** take each from the user, the console steps or a read.

## Anything not covered here

`$ADAPTY stores <command> --help` for the flags on the installed version; the `adapty-docs` skill
for any dashboard behaviour. Do not guess a flag, a value or a URL.
