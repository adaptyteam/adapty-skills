---
name: store-connection
description: Use when a user wants to connect an Adapty app to the App Store or Google Play, or to check or fix that connection — the Apple App ID, the In-App Purchase key, the App Store Connect API key, the shared secret, the promotional offers key, the App Store server notification URL, the Google service account key, the Pub/Sub topic for Play Console's real-time developer notifications, and a test notification that proves Adapty gets the store's messages. Triggers on "connect my app to the App Store", "connect Google Play to Adapty", "upload my In-App Purchase key", "here is my .p8 file", "set up the service account key", "where do I get the issuer ID", "set up App Store server notifications", "what topic do I paste in Play Console", "send a test notification", "is my store connected", "Adapty gets no renewals", "replace my In-App Purchase key". Not for products in the stores (`adapty-integration`) or a sandbox purchase that fails (`purchase-testing`).
---

# Store connection: connect an app to the App Store and Google Play

Adapty validates purchases and learns about renewals, refunds and cancellations only when the
app is connected to each store it sells in: the store keys are in Adapty, and the store sends its
server notifications to Adapty. This skill walks the user through it in order, from the
connection status to a received test notification, through the CLI's `stores` topic only. The
user makes the keys in App Store Connect, Google Cloud and Play Console; you write them to Adapty
by file path, set what the CLI can set, and say exactly what the user sets in the store's
console. **A key goes to Adapty only as a file path: you never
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

## The CLI only

This skill reaches Adapty only through the Adapty CLI: it writes each key from its file path in
one command. **Use no Adapty MCP tool for any step here,** also when your client has them: the
Adapty MCP server takes no store key.

- **The CLI is ready** when `adapty auth whoami` shows an account. Install nothing for this check.
- **Not ready:** run the CLI resolution below, then `adapty auth login`, which opens the browser
  for the user's sign-in. The Claude app also needs Adapty's domains allowed first:
  https://adapty.io/docs/developer-cli-cowork

  **EU account:** first check that the CLI knows the region: `ADAPTY_REGION=xx $ADAPTY auth status`
  exits 2. On any other exit, set `ADAPTY="npx --yes adapty@latest"` and keep it for the login and
  every next call, also in a new shell, whatever the version block printed. Then log in with
  `$ADAPTY auth login --region eu` (or `ADAPTY_REGION=eu`); where this skill has the user log in,
  run no login yourself and tell them to run `adapty auth login --region eu`. The user opens the
  link in a browser signed in through https://app.adapty.io/eu-login. After a damaged login file,
  log in again with the same region; if you do not know it, ask the user.
- **No shell** (a chat with no code execution): give the dashboard steps of the store's
  reference, "Without the CLI". The user uploads each key file there; you never take its content.
- **A key file reaches you only as a chat attachment** (a chat whose code sandbox gets files only
  from the chat, such as claude.ai): never ask for a key file there, because an attachment goes
  through the chat. Give the user the `adapty stores` command to run in their own terminal, or the
  dashboard steps. Run the reads and the tests yourself.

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
and give the dashboard steps in the store's reference. **Each `stores`
command below has this fallback:** a command its `--help` does not list gets the same two tries,
then the dashboard step for that setting. A `stores` command that exits 4 with a 404 that has
no error code of its own means the Adapty server does not have it yet: nothing was read or
written; use the dashboard steps. Do not compare version numbers. `--yes` on `npx` is required:
without it `npx` waits for a confirmation nobody gives. In `zsh`, run `setopt shwordsplit` before
using a multi-word `$ADAPTY`. Write a literal `adapty` in a command you show the user.

Every `stores` command takes `--app <id>`, the Adapty app UUID from `$ADAPTY apps list`;
`apps update` takes that UUID as its first argument instead. Read with `--json`; take the other
flags from the command's `--help`.

| Command | Does | Yes |
|---|---|---|
| `stores status` | each store: bundle ID, the IDs of each key and whether it is set, the notification URL, the topic and whether it is created, the last notification; `notifications.url` of each store is the App Store notification URL and the Google push URL; `funnelfox_billing.connected`: whether FunnelFox Billing is connected, which only the dashboard does (App settings → FunnelFox Billing), and `checkout_settings`, its web checkout's template and "Back to the app" link (set by `adapty-integration`) | no |
| `apps update <app> --apple-bundle-id <id>` or `--google-bundle-id <id>` | the bundle ID (package name) of a store | yes card |
| `stores app-store set --apple-app-id <id>` | the Apple App ID | yes card |
| `stores app-store set --in-app-purchase-key-file <path> --in-app-purchase-issuer-id <id> --in-app-purchase-key-id <id>` | the In-App Purchase key; Adapty also fills the promotional offers key with it when the app has none or one that holds the old or the new In-App Purchase key | yes card |
| `stores app-store set --shared-secret-file <path>` | the shared secret | yes card |
| `stores app-store set --app-store-connect-key-file <path> --app-store-connect-issuer-id <id> --app-store-connect-key-id <id>` | the App Store Connect API key | yes card |
| `stores app-store set --promotional-offers-key-file <path> --promotional-offers-key-id <id>` | a separate promotional offers key, only when the user wants another key there | yes card |
| `stores play-store set --service-account-key-file <path>` | the Google service account key; Adapty also makes the topic | yes card |
| `stores play-store create-topic` | asks Adapty to create the topic and its push subscription again, as the dashboard does | yes card |
| `stores app-store check`, `stores play-store check` | checks each stored key that has a check: with Apple or Google for the In-App Purchase key and the Google key, the format for the shared secret and the promotional offers key (not the App Store Connect API key); writes nothing | no |
| `stores app-store test-notification`, `stores play-store test-notification` | sends a test notification | no |
| `stores app-store test-result --token <t> --requested-at <time>`, `stores play-store test-result --requested-at <time>` | the test's result | no |

**A key flag takes a file path, never a value.** The CLI refuses a key text in a flag, a value
flag such as `--shared-secret`, and a missing or empty file with exit 2, and prints neither the
value nor the path. The shared secret goes in a text file too: the user saves it there, as
`app-store-shared-secret.txt`, so that its deny rule ("Key files") matches it.

Exit codes: 0 done (also any check result or test status: read them); 2 bad input, nothing sent; 3
no sign-in, or `edit_rights_required`: a company owner or admin gives edit rights; 4 the server's
refusal, with its code; 5 network; 6 a confirmation is needed (below).

## The yes rules

Every write (each row with a yes card) runs only after the user's yes to its card. Only an
answer to the card counts. Reads, checks and test notifications need
no yes.

- **The card names** the store, the setting, the file's name (never its content), the key ID and
  issuer ID, and what it changes: "Adapty validates the app's App Store purchases with this key
  from now". A path or a key ID that you found by a file name ("Key files") is on the card as
  found, so the user confirms it with the yes.
- **Then run the `stores` write with `--yes`.** Without it, the CLI asks at a terminal and exits 6
  `confirm_required` elsewhere, with nothing sent. `apps update` has no `--yes` and asks nothing:
  after the yes, run it as the table shows.
- **A replacement is its own yes, and Adapty tells you when one is needed.** Run the write with
  `--yes`. When a key is set there already, Adapty refuses the write (409
  `store_key_already_set`; the CLI exits 6 `confirm_required`), changes nothing, and its error
  names each stored key with its ID (for the shared secret: that one is set). Show that on a
  replacement card, with **the stored key cannot be restored**: a wrong new key stops purchase
  validation for every user of the app. For an In-App Purchase key, the card also says that a
  promotional offers key with the old key ID gets the new key too and cannot be restored either.
  Only after a yes to that card, run the same write with
  `--replace --yes`. A `stores status` read before a write may give the card its text; it never
  decides `--replace`.
- **An unattended run never writes** (a scheduled run, a script, no user to answer): it reads,
  then stops and reports the card and the command for the user, written with a literal `adapty`.

Example of a card's shape, not words to copy:

> Write the In-App Purchase key to Adapty for Atlas.
> - File: SubscriptionKey_ABC123DEFG.p8 (I pass the path; I do not open it)
> - Key ID ABC123DEFG, issuer ID 57246542-…
> - Two places in Adapty get this key: the In-App Purchase key, and the promotional offers key
>   (the same key, so Adapty can also sign promotional offers).
> - From now Adapty validates the app's App Store purchases with this key.
>
> Write it?

**One In-App Purchase key file serves both places, and Adapty fills both.** An In-App Purchase key
write with no promotional offers key also saves the same key and key ID as the promotional offers
key, in the same save, when the app has no promotional offers key or one that holds the In-App
Purchase key. This includes a replacement of the In-App Purchase key: a promotional offers key with
the key ID of the replaced key gets the new key too, and the answer names both as saved. Only a
separate promotional offers key (another key ID) stays, and only the In-App Purchase key is written.
**After the write, tell the user each place from `written` of the answer:** one entry for each
setting, `saved` or `kept`, with its key ID, and a mark when the promotional offers key is the
same key as the In-App Purchase key. Say, for example, "The In-App Purchase key and the
promotional offers key are both saved, with the same key ABC123DEFG", or that the In-App
Purchase key is saved and the other promotional offers key (its key ID) was kept. Write a
separate promotional offers key only when the user asks for another key there.

## Key files

**Before the first key step, show the user rules that stop an agent's file tools from reading
the key files,** also when the user said "yes to everything" up front: that yes is not an answer
to a card, and it skips neither the rules nor the cards. You suggest them; the user adds them, and you never change the agent's settings
yourself. In Claude Code they go in the `permissions.deny` list of `~/.claude/settings.json`
(every project; a project's `.claude/settings.json` is often committed, and the Google rule names a
key file). A Claude Code rule path such as `**/*.p8` matches only under the folder the agent runs in, and key files are often in
`~/Downloads`: so the Apple rules start with `//**/`, which matches each `.p8` file anywhere on
the computer, and the Google rule is the full path the user names for the service account key
(`~/...` or `//...`), or, before they have the file, a name pattern that starts with `//**/`.
The shared secret file is a key file too: ask the user to save it as
`app-store-shared-secret.txt`, and its rule is `Read(//**/app-store-shared-secret*)`.
With another agent, the user adds the same rules in that agent's own permission settings, if it
has them.

Example of the block's shape, not words to copy:

> Before you download the keys, you can stop the agent's file tools from reading them. Add to
> `permissions.deny` in `~/.claude/settings.json`:
> ```json
> "Read(//**/*.p8)", "Read(//**/AuthKey_*)", "Read(~/Downloads/my-project-1a2b3c4d5e6f.json)",
> "Read(//**/app-store-shared-secret*)"
> ```
> They cover the agent's file tools and shell commands that it recognizes, such as `cat`, not
> every program it can run. The `adapty` command still reads the file and sends it to Adapty.

**With the Claude Code sandbox on, these rules also stop a sandboxed `adapty` from reading the key
file:** the key write then fails on the file. Run that one write outside the sandbox (by the
user's permission mode, the client asks the user first, or refuses it), or give the user the
command for their terminal.

With no Google path yet, the Google rule is `Read(//**/*service-account*.json)`, and the user
saves the key under a name that matches it.

**You may find a key file by its name** when the user describes it ("the key in my Downloads"):
list names only (`ls`, `find <folder> -name '*.p8'`, or
`-name '*.json'` for the Google key), never a command that reads the content. An
Apple key's file name holds its key ID (`AuthKey_<KEY_ID>.p8`, `SubscriptionKey_<KEY_ID>.p8`):
you may suggest that key ID. With several matches, ask the user which file. The issuer ID is never
in a file name: it comes from the user or the console steps. The path and the key ID you found go
on the yes card for the user to confirm.

**After a key is saved and its check is `valid`, offer to delete or move the key file.** Ask
once for each file: delete it, move it to a place the user names, or keep it. Say before the
yes that Apple and Google let you download each `.p8` file and service account key file only
once: a deleted file cannot be downloaded again. The same offer covers the shared secret file
after the shared secret is saved (App Store Connect shows the secret again, and can make a new
one), and the App Store Connect API key file right after its save (Adapty does not check that
key). **Change the file only on the user's yes,** with `rm <path>` or
`mv <path> <new path>`, which do not read it; when a permission rule refuses the command, give
the user the command to run. No answer, a no or an unattended run: the file
stays as it is.

## Workflow

1. **Read `stores status`** and lead with what it means for each store the app sells in: what is
   set and what is not. The status gives no order: take the next step from the order below, the
   first one that the status shows as not set. Read `stores status` again after each write and go
   on to the next missing step. A status with each setting set never proves the Play Console
   setting (step 3). Before the first key step, show the deny rules of "Key files".
2. **App Store** — the console steps, where each key is and the test:
   [references/app-store.md](references/app-store.md). In order: the bundle ID, the Apple App
   ID, the In-App Purchase key, the shared secret, the notification URL in App Store Connect
   (Production and Sandbox, Version 2), the test notification and its result, then the App Store
   Connect API key, the last step. The shared secret is required: do not skip it. Do not call the
   App Store connected before the App Store Connect API key is set. The In-App Purchase key write
   fills the promotional offers key too: it is no separate step. Only when the user wants
   another key there: a separate promotional offers key write.
3. **Google Play** — the console steps and the test:
   [references/google-play.md](references/google-play.md). In order: the package name, the
   Google Cloud service account and its key, the Play Console permissions, the key write, the
   topic from the status pasted into Play Console (when the status shows the topic not created:
   `create-topic`), the test notification and its result, then the Play Console test button.
   Whatever the status shows after Adapty's own test message, only the Play Console test button
   proves the Play Console setting.
4. **Check the keys** with `check` when the user asks whether the connection works, or after a
   write: each key is `valid`, `not_valid`, `not_set` or `unavailable` (no answer from the store:
   retry later). After a key write whose check is `valid`, and right after the App Store Connect
   API key save, offer to delete or move its file ("Key files").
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
- **`app-store check` says the In-App Purchase key is `valid`, but `test-notification` answers
  `store_key_rejected`:** the app is most likely not live on the App Store yet. The check also
  accepts a key that only Apple's sandbox accepts; the test goes to Apple's production server,
  which refuses the key of an app that is not released. The key is fine: ask for no new key,
  replace no stored key, and change no Production Server URL. Tell the user the test works once
  the app is live, and mark the test notification step skipped, not failed: the rest is done.
- **`store_setting_format_invalid`, `store_setting_empty`, `store_key_parts_missing`:** the file or
  an ID has the wrong shape, is empty, or a part of the key is missing: the field names which.
- **`store_key_not_set`:** a test notification or `create-topic` needs a key that is not stored:
  write that key first.
- **The status shows the Google topic not created:** the key is saved, but Adapty could not make
  the topic in the key's project: the service account has no Pub/Sub Admin role, or the Cloud
  Pub/Sub API is off there. Give the service account the Pub/Sub rights
  ([references/google-play.md](references/google-play.md), "2. The service account and its
  key"), then run `create-topic`. A `create-topic` that fails answers 400
  `google_topic_create_failed` with Google's reason and changes no key.
- **`store_unavailable` (503):** Apple or Google did not answer; nothing was saved. Retry once
  later.
- **A write that timed out:** read `stores status` before anything else; never repeat a write the
  status shows as done.

## Never

- **Never open, print, paste, copy or summarize a key file,** also to check it; never put a key in
  a flag, the chat or a file you write.
- **Never delete, move or change a key file without the user's yes to that file.**
- **Never replace a stored key without its own yes,** and never ask for that yes before the user
  has seen the stored key's ID (for a shared secret: that one is set).
- **Never set a console setting for the user** or change a role, a permission or a policy.
- **Never guess an ID:** take each from the user, the console steps, a read, or a key file's name
  that the user confirms on the card (never the issuer ID).

## Anything not covered here

`$ADAPTY stores <command> --help` for the flags on the installed version; the `adapty-docs` skill
for any dashboard behaviour. Do not guess a flag, a value or a URL.
