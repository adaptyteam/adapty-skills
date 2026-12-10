# Android Store Setup: Before Your First Sandbox Purchase

All code is written and builds. Before you can test purchases, several external things must be configured. Work through them in order — each step depends on the previous one.

Present this entire checklist to the user with the **exact product IDs and placement IDs from Phase 3 already filled in**. The user follows the console steps; you write the store connection through the CLI, run the rest of the Adapty side through the CLI or MCP, and answer questions.

---

## Part 1: Create products in Google Play Console

Adapty products need matching products in Google Play Console before purchases work.

> **Prerequisite:** Google Play Console will not let you create in-app products or subscriptions until a signed AAB with the `com.android.vending.BILLING` permission has been uploaded to any track. If the **Subscriptions** and **In-app products** pages are empty or disabled, upload a signed AAB to a closed track first — `purchase-testing` walks through it in its Google Play reference — then come back here. This is a one-time gate — after the first upload you can create products normally.

1. Open [Google Play Console](https://play.google.com/console) → your app → **Monetize → Products**.

2. For **subscriptions**, go to **Subscriptions → Create subscription**:

   | What to enter | Value |
   |---|---|
   | Product ID | *(the exact `--android-product-id` used in Phase 3)* |
   | Name | Any name (e.g. "Monthly Premium") |
   | Description | Short description |

   After creating the subscription:
   - Add a **base plan** — the base plan ID must match the `--android-base-plan-id` used in Phase 3
   - Set a billing period matching the `--period` used in Phase 3
   - Set a price (any price works for testing)
   - Activate the base plan

3. For **one-time products (non-consumable)**, go to **In-app products → Create product**:

   | What to enter | Value |
   |---|---|
   | Product ID | *(the exact `--android-product-id` used in Phase 3)* |
   | Name | Any name |
   | Price | Any price |

   Activate the product after creation.

---

## Part 2: Connect Google Play to Adapty

This is required for Adapty to validate purchases and receive subscription events. Complete both sub-steps.

**When the `store-connection` skill is installed, invoke it for this part:** it reads the connection status, gives the user each Google Cloud and Play Console step, writes the key from its file path through the CLI's `stores` topic, and sends a test notification. Without it, run the steps below yourself. Start with `$ADAPTY stores status --app <APP_ID>`: it shows what is set and gives no order. The sub-steps below are the order: begin at the first one that the status shows as not set, and read the status again after each write. **A key goes to Adapty only as a file path: never open, print or paste the key file, and never ask the user to paste a key.** Each write runs after the user's yes to what it changes: a `stores` write with `--yes` (`apps update` takes the app ID as its argument, has no `--yes` and asks nothing); a write over a key that is already set is refused (409 `store_key_already_set`, CLI exit 6) with the stored key's ID, and is sent again with `--replace --yes` only after a separate yes to that key, because the stored key cannot be restored. If `$ADAPTY stores --help` reports no such topic, try `npx --yes adapty@latest stores --help` once, then `npx --yes adapty@beta stores --help` once (use the first form that works); if both fail, or a `stores` command exits 4 with a 404 that has no error code of its own, use the dashboard steps under each sub-step.

### Step 2a: Upload a Google Play Service Account key

Adapty uses a Service Account key to communicate with Google Play. The key write needs the package name: `$ADAPTY apps update <APP_ID> --google-bundle-id <PACKAGE_NAME>` if `stores status` shows none. If you don't have a key:

1. Open [Google Cloud Console](https://console.cloud.google.com) → select or create the project linked to your Google Play account.
2. In **APIs & Services → Library**, turn on the **Google Play Android Developer API**, the **Google Play Developer Reporting API** and the **Cloud Pub/Sub API** ([Enable Developer APIs](https://adapty.io/docs/enabling-of-devepoler-api.md)). Then go to **IAM & Admin → Service Accounts → Create Service Account**.
3. Give it a name (e.g. "Adapty"), click **Create and Continue**.
4. Give it the **Pub/Sub Admin** role → click **Done**. Adapty uses it to make the Pub/Sub topic for Step 2b and its push subscription in this project when the key is written; without it, or with the Cloud Pub/Sub API off, the key is saved but the topic is not created (`stores status` shows `notifications.topic_created` false): fix the role or the API, then run `$ADAPTY stores play-store create-topic --app <APP_ID> --yes` after the user's yes.
5. In the service account list, click the account you just created → **Keys → Add Key → Create new key → JSON → Create**.
6. The `.json` file downloads automatically. Save it — you'll write it to Adapty by its path.
7. In [Google Play Console → Setup → API access](https://play.google.com/console/developers/api-access):
   - Link to the Google Cloud project from step 1 (if not already linked)
   - Invite the service account under **Users and permissions** and grant all four permissions
     Adapty needs: **View app information and download bulk reports**, **View financial data,
     orders, and cancellation survey responses**, **Manage orders and subscriptions**, and
     **Manage store presence**
     ([Grant permissions to the service account](https://adapty.io/docs/grant-permissions-to-service-account.md))
8. Write the key by the file's path: `$ADAPTY stores play-store set --app <APP_ID> --service-account-key-file <PATH> --yes`.

Dashboard fallback: in [Adapty Dashboard → App settings → Android SDK](https://app.adapty.io/settings/android-sdk), upload the `.json` key file and click **Save**.

### Step 2b: Enable Real-Time Developer Notifications (RTDN)

RTDN is required for subscription events (renewals, cancellations, refunds) to reach Adapty.

1. Get the topic: `$ADAPTY stores status --app <APP_ID>`, the Google Play topic ("Topic for Play Console"; `notifications.topic` in `--json`), when the status shows it created (`notifications.topic_created`). Dashboard fallback: copy the **Google Cloud Pub/Sub topic** value in [App settings → Android SDK](https://app.adapty.io/settings/android-sdk).
2. In [Google Play Console → Monetize → Monetization setup](https://play.google.com/console/developers/app/monetize-setup):
   - Paste the topic into the **Real-time developer notifications** field
   - Click **Send test notification** to verify the connection → you should see a success message
   - Click **Save**
3. Prove the delivery to Adapty: `$ADAPTY stores play-store test-notification --app <APP_ID> --json`, then, after a minute, `$ADAPTY stores play-store test-result --app <APP_ID> --requested-at <REQUESTED_AT> --json` with the `requested_at` it answered. `received` means the message reached Adapty. **This test proves only that messages reach Adapty from the topic; the Play Console button in step 2 proves the Play Console setting.**

Adapty does not subscribe to a topic of the app's own: if Play Console already has another topic (another system reads it), tell the user that the Adapty topic replaces it there, and wait for the user's choice.

> If "Send test notification" returns an error, check that the topic in Play Console is exactly the one `stores status` gives, and that the status shows it created. Adapty's own topic already lets Google Play publish to it.

### Step 2c: What the push-to-stores path needs *(only if products are pushed from Adapty)*

Skip this unless the user chose to create products **in Google Play by a push from Adapty** (Step 4, path C). Linking products that already exist does not need it.

> **Unlike iOS, there is no second key.** Apple's push path needs an App Store Connect API key separate from its In-App Purchase key; Google Play's push works off the **same service account** from Step 2a. What enables it is one of the four permissions granted there: **Manage store presence** — that is the write grant. If only the read and order permissions were granted, reads and validation work while the push fails.

So there is nothing extra to configure here — just confirm Step 2a granted all four permissions, not a subset.

> **The AAB gate still applies.** Google Play blocks in-app product creation for an app until a signed AAB carrying `com.android.vending.BILLING` has been uploaded to a track. That restriction belongs to Play rather than to any one UI, so expect it to refuse `products push` as well — treat it as applying until you see otherwise. Upload the build first (Part 1's prerequisite note), then push.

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
