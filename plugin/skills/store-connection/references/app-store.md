# App Store: keys, notification URL and the test

The App Store connection, step by step. Give the user the console steps of one step at a time,
wait for the file or the ID, show the card, write, then read `stores status` again. The key files
stay where the user saved them: ask for the path, never for the content.

Only an **Admin or the Account Holder** of the Apple developer account can make the In-App
Purchase key and the App Store Connect API key (steps 3 and 6). A user with another role stops
there: they ask one of them to make the key and send the file. Each key file downloads only once:
the user keeps it safe.

## 1. The bundle ID

`stores status` shows it as the App Store `bundle_id`. Not set (`next_step` `apple_bundle_id`):
the user copies the **Bundle ID** in App Store Connect → the app → **General → App Information**.
Write it with `apps update <app> --apple-bundle-id <id>` (MCP: `apps_update`) after its card.

## 2. The Apple App ID

The numeric **Apple ID** on the same App Information page. Write it with
`stores app-store set --apple-app-id <id>` (MCP: `stores_app_store_update`). When the status
already has one, the card shows the old and the new value.

## 3. The In-App Purchase key

It lets Adapty validate purchases and read transactions. `next_step` `in_app_purchase_key`.

1. App Store Connect → **Users and Access → Integrations → In-App Purchase**:
   https://appstoreconnect.apple.com/access/integrations/api/subs
2. **+** next to **Active**, any key name, **Generate**.
3. **Download In-App Purchase Key**: a `.p8` file, for example `SubscriptionKey_ABC123DEFG.p8`.
4. The **Key ID** is in the key's row; the **Issuer ID** is above the key list.

The user gives the path of the file, the key ID and the issuer ID. Then:

```bash
$ADAPTY stores app-store set --app <APP_ID> --in-app-purchase-key-file <path> \
  --in-app-purchase-issuer-id <ISSUER_ID> --in-app-purchase-key-id <KEY_ID> --yes
```

Over MCP: `uploads_create_store_key` with `setting` `in_app_purchase_key`, `issuer_id` and
`key_id`, then its `curl` command with the path. Adapty checks the key with Apple before it saves
it; `store_key_rejected` means Apple refused it.

## 4. The notification URL in App Store Connect

Apple sends renewals, refunds and cancellations only to the URL set in App Store Connect.
`next_step` `app_store_server_notification_url` until Adapty sees a test notification.

1. Read the URL: `stores notification-urls` (MCP: `stores_notification_urls`), the App Store
   `url`. It is the same as `notifications.url` in the status.
2. The user opens App Store Connect → the app → **General → App Information → App Store Server
   Notifications**, and sets the URL as both the **Production Server URL** and the **Sandbox
   Server URL**, with **Version 2** notifications, then saves.

Only the user can set this: no command writes to App Store Connect. A URL that is already there
points to another system: say that the change moves the notifications to Adapty.

## 5. The test notification and its result

```bash
$ADAPTY stores app-store test-notification --app <APP_ID> --json
```

The answer is `pending` with a `test_notification_token` and `requested_at`, or `not_received`
at once with its `cause` (no Production Server URL in App Store Connect: back to step 4, and set
the Adapty URL as both the Production and the Sandbox Server URL, Version 2). After a minute,
read the result with both values as the answer gave them:

```bash
$ADAPTY stores app-store test-result --app <APP_ID> --token <TOKEN> --requested-at <REQUESTED_AT> --json
```

Over MCP: `stores_test_notification` and then `stores_test_notification_result` with `store`
`app_store`, `requested_at` and `test_notification_token`.

- `received`: Apple's test reached Adapty: the notifications work. Go on with step 6, the last
  App Store step of `next_step`.
- `pending`: read the result again in a minute; it stays pending for up to 5 minutes.
- `not_received`: say the `cause` in plain words. A Production Server URL that is not the Adapty
  URL: back to step 4, both URLs. Apple could not send to the URL: show Apple's result and check
  the URL.

A request that fails gives no result: it is an error of the request. 400 `store_key_not_set` or
`store_bundle_id_missing` names what to write first; 503 `store_unavailable` means Apple did not
answer: send the test again later.

The test proves the **Production** Server URL. The Sandbox Server URL gets no test from here:
the user checks it in App Store Connect, or sees a sandbox purchase reach Adapty
(`purchase-testing`).

## 6. The App Store Connect API key

The last App Store step: `next_step` `app_store_connect_key`. It lets Adapty write products to
App Store Connect (a push from Adapty), read prices, and show the plans in Retention Messaging.
**It is a different key from the In-App Purchase key,** though both have a key ID and an issuer
ID. The steps: https://adapty.io/docs/app-store-connect-api-key

1. App Store Connect → **Users and Access → Integrations → App Store Connect API**, the **Team
   Keys** tab: a team key, as an individual key has no issuer ID. With no team API access yet,
   the Account Holder requests it there first, and Apple reviews the request.
2. **+** (or **Generate API Key**), any name, **Access: Admin**, **Generate**. **The access cannot
   change after the key is made:** a key with another access needs a new key.
3. **Download**: a `.p8` file, `AuthKey_<KEY_ID>.p8`. The issuer ID is above the list.

Write it with
`stores app-store connect-key --key-file <path> --issuer-id <ISSUER_ID> --key-id <KEY_ID> --yes`
(MCP: `setting` `app_store_connect_key`). Then `next_step` is null.

## 7. When the user needs them

- **The shared secret** lets Adapty validate older App Store receipts. App Store Connect → the
  app → **General → App Information → App-Specific Shared Secret → Manage**, **Generate** or copy
  the one there. The user saves it alone in a text file and gives the path:
  `stores app-store set --shared-secret-file <path> --yes` (MCP: `setting` `shared_secret`).
  It is 32 lowercase hex characters (0-9, a-f).
- **The promotional offers key** signs promotional offers. It is an In-App Purchase key too (step
  3): the same `.p8` file and key ID work. Write it with
  `stores app-store set --promotional-offers-key-file <path> --promotional-offers-key-id <KEY_ID> --yes`
  (MCP: `setting` `promotional_offers_key` with `key_id`).

## Without the CLI and MCP

In the dashboard, App settings → iOS SDK: https://app.adapty.io/settings/ios-sdk. The Bundle ID
and Apple app ID fields, the In-App Purchase key (Issuer ID, Key ID, the `.p8` file), and the
**URL for App Store server notification** to copy into App Store Connect. The full steps:
https://adapty.io/docs/app-store-connection-configuration and
https://adapty.io/docs/enable-app-store-server-notifications
