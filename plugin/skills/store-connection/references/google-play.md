# Google Play: the service account key, the topic and the test

The Google Play connection, step by step. Give the user the console steps of one step at a time,
wait for the file or the value, show the card, write, then read `stores status` again. The key
file stays where the user saved it: ask for the path, never for the content.

## 1. The package name

`stores status` shows it as the Google Play `bundle_id`. Not set (`next_step`
`google_bundle_id`): the app's package name (`applicationId` in the app's Gradle file, or the
name under the app in Play Console). Write it with `apps update <app> --google-bundle-id <id>`
(MCP: `apps_update`) after its card.

## 2. The service account and its key

Adapty reads purchases and subscriptions with a Google Cloud service account.

1. Google Cloud console (https://console.cloud.google.com) → the project of the app, or a new one.
2. **APIs & Services → Library**: turn on the **Google Play Android Developer API**, the **Google
   Play Developer Reporting API** and the **Cloud Pub/Sub API**
   (https://adapty.io/docs/enabling-of-devepoler-api). With the Cloud Pub/Sub API off, the key
   write is refused with `google_pubsub_permission_denied`, as with no role.
3. **IAM & Admin → Service Accounts → Create service account**, any name.
4. **Roles:** give it **Pub/Sub Admin**. Adapty uses it to make the topic for Play Console and its
   push subscription in this project when the key is written; without it the write is refused
   with `google_pubsub_permission_denied` and the key is not saved.
5. The new account → **Keys → Add key → Create new key → JSON → Create**: a `.json` file downloads.

An organization policy can block key creation ("Service account key creation is disabled"): stop,
and say that an organization admin of Google Cloud must allow it for this project.

## 3. The permissions in Play Console

1. Play Console → **Users and permissions → Invite new users**, with the service account's email
   (the `…@….iam.gserviceaccount.com` address on its page in Google Cloud).
2. **Account permissions** (every app of the account; **App permissions** for chosen apps only):
   give the four permissions Adapty needs: **View app information and download bulk reports**,
   **View financial data, orders, and cancellation survey responses**, **Manage orders and
   subscriptions** and **Manage store presence**
   (https://adapty.io/docs/grant-permissions-to-service-account). **Invite user**, then **Send
   invite**.

Google can take up to a day to apply new permissions: a key that Google refuses right after the
invite can work later.

## 4. The key write

```bash
$ADAPTY stores play-store set --app <APP_ID> --service-account-key-file <path> --yes
```

Over MCP: `uploads_create_store_key` with `setting` `google_service_account_key`, then its `curl`
command with the path. The write needs the package name (step 1). Adapty checks the key with
Google, makes a topic and its push subscription in the key's project, and saves the key. The status then shows the key's `private_key_id` and the topic.

## 5. The topic in Play Console

Google sends renewals, refunds and cancellations through real-time developer notifications.
`next_step` `play_console_topic` until Adapty sees a Play notification.

1. Read the topic: `stores status`, Google Play `notifications.topic` (the human view prints it as
   "Topic for Play Console"). Give it to the user only when `topic_source` is
   `push_subscription`; with `adapty_created` Google could not be read and the topic can be out of
   date after a topic write: read the status again.
2. The user opens Play Console → the app → **Monetize with Play → Monetization setup**, pastes the
   topic into **Real-time developer notifications → Topic name**, turns the notifications on, and
   saves.

Only the user can set this: no command writes to Play Console.

**The user already has an own topic** in Play Console (another system reads it too): do not
replace it in Play Console. Subscribe Adapty to it instead, after its card:

```bash
$ADAPTY stores play-store topic --app <APP_ID> --topic projects/<project>/topics/<topic> --yes
```

(MCP: `stores_play_store_topic`.) The service account needs the right to subscribe to that topic:
`google_topic_not_found` and `google_topic_permission_denied` name what is missing.

## 6. The test notification and its result

```bash
$ADAPTY stores play-store test-notification --app <APP_ID> --json
```

The answer is `pending` with `requested_at`. After a minute:

```bash
$ADAPTY stores play-store test-result --app <APP_ID> --requested-at <REQUESTED_AT> --json
```

Over MCP: `stores_test_notification` and then `stores_test_notification_result` with `store`
`play_store` and `requested_at` (no token for Google Play).

- `received`: the test message went from the topic to Adapty. The Play Console setting is still
  unproved, whatever `next_step` shows (below).
- `pending`: read again in a minute; it stays pending for up to 5 minutes.
- `not_received`: the message did not reach Adapty from the topic in 5 minutes: check that the
  Adapty push subscription is on the topic (`stores status`), then test again.

A request that fails gives no result: it is an error of the request, and nothing was sent. 400
`google_publish_forbidden` (the service account may not publish to the topic),
`google_push_subscription_not_set` (no key or topic written yet) or `store_key_not_set` name what
to fix; 503 `store_unavailable` means Google did not answer: send the test again later.

**This test proves the delivery from the topic to Adapty, not the Play Console setting**: Adapty
sends the message, not Google Play. Say that each time, then ask the user to press **Send test
notification** under Real-time developer notifications in Play Console: that proves the topic in
Play Console. Play Console shows whether the send worked; a newer **Last notification** in
`stores status` shows that it reached Adapty.

## Without the CLI and MCP

In the dashboard, App settings → Android SDK: https://app.adapty.io/settings/android-sdk. The
package name, the service account key file, and the **Google Cloud Pub/Sub topic** to paste into
Play Console. The full steps:
https://adapty.io/docs/google-play-store-connection-configuration and
https://adapty.io/docs/enable-real-time-developer-notifications-rtdn
