# iOS Store Setup: Before Your First Sandbox Purchase

All code is written and builds. Before you can test purchases, three external things must be configured. Work through them in order — each step depends on the previous one.

Present this entire checklist to the user with the **exact product IDs and placement IDs from Phase 3 already filled in**. The user follows the console steps; you write the store connection through the CLI, run the rest of the Adapty side through the CLI or MCP, and answer questions.

---

## Part 1: Create products in App Store Connect

Adapty products need matching products in App Store Connect before purchases work.

1. Open [App Store Connect](https://appstoreconnect.apple.com) → your app → **Monetization → Subscriptions**.

2. Create a subscription group if none exists (e.g. "Premium").

3. For **each product** created in Phase 3, add a subscription in the group:

   | What to enter | Value |
   |---|---|
   | Reference Name | Any name (e.g. "Monthly Premium") |
   | Product ID | *(the exact `--ios-product-id` used in Phase 3)* |
   | Duration | *(matching the `--period` used in Phase 3)* |

   After creating each subscription:
   - Set a price (any price works for sandbox)
   - Add at least one localization (display name + description)

4. Wait for status to show **Ready to Submit** (usually immediate). No App Review needed for sandbox testing.

---

## Part 2: Connect App Store to Adapty

This is required for Adapty to validate purchases and receive subscription events. Complete sub-steps 2a to 2d in this order; 2e is only for the push-to-stores path.

**When the `store-connection` skill is installed, invoke it for this part:** it reads the connection status, gives the user each App Store Connect step, writes each key from its file path through the CLI's `stores` topic, and sends a test notification. Without it, run the steps below yourself. Start with `$ADAPTY stores status --app <APP_ID>`: it shows what is set and gives no order. The sub-steps below are the order: begin at the first one that the status shows as not set, and read the status again after each write. The shared secret (2c) is required: do not skip it after the In-App Purchase key. **A key goes to Adapty only as a file path: never open, print or paste a key file, and never ask the user to paste a key.** Each write runs after the user's yes to what it changes: a `stores` write with `--yes` (`apps update` takes the app ID as its argument, has no `--yes` and asks nothing); a write over a key that is already set is refused (409 `store_key_already_set`, CLI exit 6) with the stored key's ID, and is sent again with `--replace --yes` only after a separate yes to that key, because the stored key cannot be restored. If `$ADAPTY stores --help` reports no such topic, try `npx --yes adapty@latest stores --help` once, then `npx --yes adapty@beta stores --help` once (use the first form that works); if both fail, or a `stores` command exits 4 with a 404 that has no error code of its own, use the dashboard steps under each sub-step.

### Step 2a: Provide Bundle ID and Apple app ID

1. In App Store Connect → your app → **General → App Information**.
2. Copy the **Bundle ID** from the General Information section, and the **Apple ID** (numeric, also on the App Information page).
3. Write them: `$ADAPTY apps update <APP_ID> --apple-bundle-id <BUNDLE_ID>`, then `$ADAPTY stores app-store set --app <APP_ID> --apple-app-id <APPLE_ID> --yes`.

Dashboard fallback: [Adapty Dashboard → App settings → iOS SDK](https://app.adapty.io/settings/ios-sdk), the **Bundle ID** and **Apple app ID** fields.

### Step 2b: Generate and upload In-App Purchase Key

1. In App Store Connect → [**Users and Access → Integrations → In-App Purchase**](https://appstoreconnect.apple.com/access/integrations/api/subs).
   *(Requires Admin or Account Holder role.)*
2. Click **+** next to **Active**.
3. Enter any key name → click **Generate**.
4. Click **Download In-App Purchase Key**. Save the `.p8` file — it can only be downloaded once.
5. Back in the same In-App Purchase list, note the **Key ID** for the key you just created.
6. Note the **Issuer ID** shown above the key list.
7. Write it by the file's path: `$ADAPTY stores app-store set --app <APP_ID> --in-app-purchase-key-file <PATH> --in-app-purchase-issuer-id <ISSUER_ID> --in-app-purchase-key-id <KEY_ID> --yes`. Adapty also saves the key as the promotional offers key in the same save when the app has none or one that holds the old or the new In-App Purchase key (only a separate promotional offers key, with another key ID, is kept); tell the user each place that `written` of the answer names as saved or kept.

Dashboard fallback: in [Adapty Dashboard → App settings → iOS SDK](https://app.adapty.io/settings/ios-sdk), paste the **Issuer ID** and the **Key ID**, upload the `.p8` file, and click **Save**.

### Step 2c: Provide the App-Specific Shared Secret

Adapty needs it to validate older App Store receipts.

1. In App Store Connect → your app → **General → App Information → App-Specific Shared Secret → Manage**.
2. Click **Generate**, or copy the secret shown there (32 hex characters).
3. Ask the user to save it alone in a text file named `app-store-shared-secret.txt` and give its path. Never ask the user to paste the secret in the chat.
4. Write it by the file's path: `$ADAPTY stores app-store set --app <APP_ID> --shared-secret-file <PATH> --yes`.

Dashboard fallback: in [Adapty Dashboard → App settings → iOS SDK](https://app.adapty.io/settings/ios-sdk), paste it in the **App Store Connect shared secret** field and click **Save**.

### Step 2d: Enable App Store Server Notifications

Server notifications are required for subscription events (renewals, cancellations, refunds) to reach Adapty.

1. Get the URL: `$ADAPTY stores status --app <APP_ID> --json`, the App Store `notifications.url` (dashboard fallback: copy the **URL for App Store server notification** in [App settings → iOS SDK](https://app.adapty.io/settings/ios-sdk)).
2. In App Store Connect → your app → **General → App Information → App Store Server Notifications**.
3. Paste the URL into both, with **Version 2** notifications:
   - **Production Server URL**
   - **Sandbox Server URL**
4. Save in App Store Connect.
5. Prove it: `$ADAPTY stores app-store test-notification --app <APP_ID> --json`, then, after a minute, `$ADAPTY stores app-store test-result --app <APP_ID> --token <TEST_NOTIFICATION_TOKEN> --requested-at <REQUESTED_AT> --json` with the two values it answered. `received` means Apple's test reached Adapty; `not_received` gives the cause.

### Step 2e: App Store Connect API key *(only for the push-to-stores path)*

Skip this unless the user chose to create products **in the store by a push from Adapty** (Step 4, path C). Linking products that already exist does not need it.

> **This is a different key pair from the In-App Purchase Key in Step 2b.** Both are generated in App Store Connect under Users and Access, and both label their fields **Issuer ID** and **Key ID**, so they are easy to confuse. The In-App Purchase key lets Adapty *validate* purchases; this one lets Adapty *write* products into App Store Connect. Having one does not give you the other.

1. In App Store Connect → **Users and Access → Integrations → App Store Connect API**, **Team Keys**, generate a key with **Access: Admin** (it cannot change later), and download its `.p8` file ([App Store Connect API key](https://adapty.io/docs/app-store-connect-api-key.md)).
2. Write it by the file's path: `$ADAPTY stores app-store set --app <APP_ID> --app-store-connect-key-file <PATH> --app-store-connect-issuer-id <ISSUER_ID> --app-store-connect-key-id <KEY_ID> --yes`. Adapty saves it with no check with Apple, as the dashboard does: check the key ID and the issuer ID on the card against the Team Keys tab. Dashboard fallback: [Adapty Dashboard → App settings → iOS SDK](https://app.adapty.io/settings/ios-sdk), **App Store Connect API key**.

Full steps: https://adapty.io/docs/app-store-connection-configuration.md

> **The first product you push must be submitted for review manually** in App Store Connect. It is a one-time gate per app — later products skip it — and the status updates in Adapty on its own once review finishes. Until then that product is not purchasable, so sandbox testing waits on it.

---

## Part 3: Give the flow a design *(Flow Builder only — skip for Custom paywall)*

A placement serves a flow, and the flow needs a design before anything renders on a
device. There are five ways to get one, and **the first is the one to offer here** —
you are already an agent in a terminal, which is exactly what it is for:

1. **With this toolchain.** Load the **`flow-generator`** skill, describe the flow in
   plain language, and it authors the config, writes it through the Adapty CLI, publishes
   it, and attaches a placement — so it hands back the developer ID this integration
   needs, already live. https://adapty.io/docs/flow-generator-skill.md
2. **From a template.** Dashboard → Template library → **Use as template** on a card.
   Each template is a complete multi-screen flow, editable element by element.
3. **From a Figma design.** Select frames in Figma and send them to Adapty.
4. **From scratch.** A single blank screen, built from the elements library.
5. **From a legacy paywall.** Recreate an old Paywall Builder paywall as a flow, keeping
   its layout, text and products — the right route when one already exists.

All five: https://adapty.io/docs/paywall-builder-templates.md

Whichever route is taken, **the flow must be published** before its placement serves it.
A flow with unpublished edits sits in `dirty` status and the placement keeps serving the
last published version — so the dashboard shows the new design while the device shows the
old one, with no error anywhere.

> Editing an existing screen in plain language is the **AI Editor**, a different tool from
> anything above: https://adapty.io/docs/flow-ai-editor

## Next: run the purchase

Store products exist, the store is connected to Adapty, and the flow has a design. Making
the purchase actually happen — test accounts, device state, running it, verifying it
reached Adapty, and diagnosing it when it does not — belongs to the `purchase-testing`
skill. Hand off there rather than walking the user through it here.
