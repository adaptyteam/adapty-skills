# Passing app values from the app's code

`SKILL.md` phase 5 offers this in the closing callout. Read it on the user's yes.

## Writing the code that passes an app value

**An app value is not done until the app passes it, so offer the code, and on a yes write it.**
The offer is the callout line above. List the values off the bytes you wrote, never from memory —
the `jq` list command of [trap 25](flow-schema.md#25-a-value-only-the-app-knows-is-an-app-set-variable) — with the custom action
IDs whose `arguments` the app reads. On a yes:

1. **Find the app's code.** Usually it is the workspace you are in; if no app project is
   reachable, ask for its path rather than guess one.
2. **Find the call site that creates the flow view.** Search for the flow-view creation call; if
   there are several, match the one that fetches this flow's placement, and ask when you cannot
   tell. None at all — or an SDK below 4.x, which has no flow API — means the app does not render
   flows yet: that is SDK integration, so offer `adapty-integration` instead of building it here.
3. **Find where the app already holds each value** — the user model, the wallet, the store. Ask
   when you cannot find one; never pass a sample value, a placeholder or the fallback itself.
4. **Use the call for the app's platform and SDK release.** Read
   [Change the content of an open flow from your app code](https://adapty.io/docs/flow-app-values.md)
   for the platform's minimum SDK version (4.4+), send example, custom action callback and
   platform limits: values that change together go in one message, and an asynchronous send
   finishes before the next one starts. Check the SDK source at the app's release tag when the
   page does not show the exact call. Send `{"type": "set_variables", "values": {...}}` after the Flow
   shows, using each variable's exact name and type. On Android, wait until the embedded view
   has been returned or until the app has presented the Flow. An earlier send can be dropped.
   Send later values while the Flow shows, for example when registration finishes. On an older
   SDK only a String reaches the flow, and only in text, alerts and URLs, through the tag resolver; there, or
   where the app already has a resolver, answer it from the
   [resolver table in trap 25](flow-schema.md#25-a-value-only-the-app-knows-is-an-app-set-variable):
   strings formatted for display under their exact names, and null for a tag the app does not
   know, so a sent value can show. A phrase the app passes needs a version in every locale the
   Flow ships. Where one is missing, let the Flow use its fallback.
5. **Build if the project lets you,** and show the diff in one line per file.

Keep the change to that call site and what it needs — a helper beside it, the strings it reads.
The app's models and every other screen are not this skill's to edit.
