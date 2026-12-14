# App Store: keys, notification URL and the test

The App Store connection, step by step. The step numbers are the order: the status gives no
order, so take the first step that the status shows as not set. Give the user the console steps
of one step at a time, wait for the file or the ID, show the card, write, then read
`stores status` again. The key files
stay where the user saved them: ask for the path, or find the file by its name ("Key files" of
the skill), never ask for the content.

Only an **Admin or the Account Holder** of the Apple developer account can make the In-App
Purchase key and the App Store Connect API key (steps 3 and 7). A user with another role stops
there: they ask one of them to make the key and send the file. Each key file downloads only once:
the user keeps it safe.

## 1. The bundle ID

`stores status` shows it as the App Store `bundle_id`. Not set: the user copies the **Bundle ID** in App Store Connect → the app → **General → App Information**.
Write it with `apps update <app> --apple-bundle-id <id>` after its card.

## 2. The Apple App ID

The numeric **Apple ID** on the same App Information page. Write it with
`stores app-store set --apple-app-id <id>`. When the status
already has one, the card shows the old and the new value.

## 3. The In-App Purchase key

It lets Adapty validate purchases and read transactions.

1. App Store Connect → **Users and Access → Integrations → In-App Purchase**:
   https://appstoreconnect.apple.com/access/integrations/api/subs
2. **+** next to **Active**, any key name, **Generate**.
3. **Download In-App Purchase Key**: a `.p8` file, for example `SubscriptionKey_ABC123DEFG.p8`.
4. The **Key ID** is in the key's row; the **Issuer ID** is above the key list.

The user gives the path of the file, or you find it by its name; the key ID is in the file name,
`SubscriptionKey_<KEY_ID>.p8`, for the user to confirm on the card. The user gives the issuer ID.
Then:

```bash
$ADAPTY stores app-store set --app <APP_ID> --in-app-purchase-key-file <path> \
  --in-app-purchase-issuer-id <ISSUER_ID> --in-app-purchase-key-id <KEY_ID> --yes
```

Adapty checks the key with Apple before it saves it; `store_key_rejected` means Apple refused it,
and nothing is saved.

Adapty also saves this key as the promotional offers key (it signs promotional offers), with the
same key ID, in the same save, when the app has no promotional offers key or one that holds the
In-App Purchase key (the new one, or the stored one that this write replaces): one In-App
Purchase key file serves both places. Only a separate promotional offers key (another key ID)
stays, and only the In-App Purchase key is written. The answer of the write names each
place in `written`: the setting, `saved` or `kept`, its key ID, and, for a promotional offers
key that holds the In-App Purchase key, that it is the same key. The CLI prints these entries,
and its `--json` is the answer as Adapty gave it.

Tell the user that both were saved, or that the other promotional offers key (its key ID) was
kept.

## 4. The shared secret

It lets Adapty validate older App Store receipts. It is required: do not skip it, also when the
In-App Purchase key is set.

1. App Store Connect → the app → **General → App Information → App-Specific Shared Secret →
   Manage**.
2. **Generate**, or copy the one there. It is 32 hex characters (0-9, a-f).
3. The user saves it alone in a text file named `app-store-shared-secret.txt`, which the deny
   rule `Read(//**/app-store-shared-secret*)` covers, and gives the path, or you find the file by
   its name.

Then:

```bash
$ADAPTY stores app-store set --app <APP_ID> --shared-secret-file <path> --yes
```

## 5. The notification URL in App Store Connect

Apple sends renewals, refunds and cancellations only to the URL set in App Store Connect. The
step is done when Adapty sees a test notification (step 6).

1. Read the URL: `stores status`, the App Store `notifications.url`.
2. The user opens App Store Connect → the app → **General → App Information → App Store Server
   Notifications**, and sets the URL as both the **Production Server URL** and the **Sandbox
   Server URL**, with **Version 2** notifications, then saves.

Only the user can set this: no command writes to App Store Connect. A URL that is already there
points to another system: say that the change moves the notifications to Adapty.

## 6. The test notification and its result

```bash
$ADAPTY stores app-store test-notification --app <APP_ID> --json
```

The answer is `pending` with a `test_notification_token` and `requested_at`, or `not_received`
at once with its `cause` (no Production Server URL in App Store Connect: back to step 5, and set
the Adapty URL as both the Production and the Sandbox Server URL, Version 2). After a minute,
read the result with both values as the answer gave them:

```bash
$ADAPTY stores app-store test-result --app <APP_ID> --token <TOKEN> --requested-at <REQUESTED_AT> --json
```

- `received`: Apple's test reached Adapty: the notifications work. Go on with step 7, the last
  App Store step.
- `pending`: read the result again in a minute; it stays pending for up to 5 minutes.
- `not_received`: say the `cause` in plain words. A Production Server URL that is not the Adapty
  URL: back to step 5, both URLs. Apple could not send to the URL: show Apple's result and check
  the URL.

A request that fails gives no result: it is an error of the request. 400 `store_key_not_set` or
`store_bundle_id_missing` names what to write first; 503 `store_unavailable` means Apple did not
answer: send the test again later. A `store_key_rejected` for a key whose check is `valid` most
likely means the app is not live on the App Store yet: the key is fine, and the test step is
skipped until the release, not failed.

The test proves the **Production** Server URL. The Sandbox Server URL gets no test from here:
the user checks it in App Store Connect, or sees a sandbox purchase reach Adapty
(`purchase-testing`).

## 7. The App Store Connect API key

The last App Store step. It lets Adapty write products to
App Store Connect (a push from Adapty), read prices, and show the plans in Retention Messaging.
**It is a different key from the In-App Purchase key,** though both have a key ID and an issuer
ID. The steps: https://adapty.io/docs/app-store-connect-api-key

1. App Store Connect → **Users and Access → Integrations → App Store Connect API**, the **Team
   Keys** tab: a team key, as an individual key has no issuer ID. With no team API access yet,
   the Account Holder requests it there first, and Apple reviews the request.
2. **+** (or **Generate API Key**), any name, **Access: Admin**, **Generate**. **The access cannot
   change after the key is made:** a key with another access needs a new key.
3. **Download**: a `.p8` file, `AuthKey_<KEY_ID>.p8`. The issuer ID is above the list.

Write it with the App Store write:

```bash
$ADAPTY stores app-store set --app <APP_ID> --app-store-connect-key-file <path> \
  --app-store-connect-issuer-id <ISSUER_ID> --app-store-connect-key-id <KEY_ID> --yes
```

Adapty saves it as the dashboard does, with no check with Apple, and `stores app-store check`
has no result for it: a wrong key shows only when Adapty uses it (a product push, a price read).
So check the key ID and the issuer ID on the card against the Team Keys tab before the write.

## 8. A separate promotional offers key, only when the user wants one

Adapty fills the promotional offers key with the same key at the In-App Purchase key write (step
3), when the app has none or one that holds the In-App Purchase key: no step of the order. Only when the user wants another key there (another In-App Purchase key file
of the same team), write it with
`stores app-store set --promotional-offers-key-file <path> --promotional-offers-key-id <KEY_ID> --yes`.
Over a stored promotional offers key, this is a replacement: its own yes, then `--replace`.

## Without the CLI

In the dashboard, App settings → iOS SDK: https://app.adapty.io/settings/ios-sdk. The Bundle ID
and Apple app ID fields, the In-App Purchase key (Issuer ID, Key ID, the `.p8` file), the
**App Store Connect shared secret**, and the
**URL for App Store server notification** to copy into App Store Connect. The full steps:
https://adapty.io/docs/app-store-connection-configuration and
https://adapty.io/docs/enable-app-store-server-notifications
