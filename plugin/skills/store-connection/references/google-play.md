# Google Play: the service account key, the topic and the test

The Google Play connection, step by step. The step numbers are the order: the status gives no
order, so take the first step that the status shows as not set. Give the user the console steps
of one step at a time, wait for the file or the value, show the card, write, then read
`stores status` again. The key
file stays where the user saved it: ask for the path, or find the file by its name ("Key files"
of the skill), never ask for the content.

## 1. The package name

`stores status` shows it as the Google Play `bundle_id`. Not set: the app's package name (`applicationId` in the app's Gradle file, or the
name under the app in Play Console). Write it with `apps update <app> --google-bundle-id <id>`
after its card.

## 2. The service account and its key

Adapty reads purchases and subscriptions with a Google Cloud service account.

1. Google Cloud console (https://console.cloud.google.com) → the project of the app, or a new one.
2. **APIs & Services → Library**: turn on the **Google Play Android Developer API**, the **Google
   Play Developer Reporting API** and the **Cloud Pub/Sub API**
   (https://adapty.io/docs/enabling-of-devepoler-api). With the Cloud Pub/Sub API off, the key
   is saved but Adapty cannot make the topic, as with no role (step 4).
3. **IAM & Admin → Service Accounts → Create service account**, any name.
4. **Roles:** give it **Pub/Sub Admin**. Adapty uses it to make the topic for Play Console and its
   push subscription in this project when the key is written; without it the key is saved, but
   the status shows the topic not created (step 4).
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
invite can work later. To skip the wait, the user edits and saves the description of any
subscription product in Play Console:
https://adapty.io/docs/create-service-account-key-file#activate-the-account-immediately

## 4. The key write

```bash
$ADAPTY stores play-store set --app <APP_ID> --service-account-key-file <path> --yes
```

The write needs the package name (step 1). Adapty checks the key with Google and saves it, then
makes a topic and its push subscription in the key's project, as the dashboard does. The status
then shows the key's ID (`service_account_key.key_id`, the `private_key_id` of the file), the topic and whether it is created
(`notifications.topic_created`).

**The topic is not created** (`topic_created` false): the key stays saved, but Adapty could not
make the topic: the service account has no Pub/Sub Admin role, or the Cloud Pub/Sub API is off
(step 2). After the user fixes that, ask Adapty to create the topic again, after its card:

```bash
$ADAPTY stores play-store create-topic --app <APP_ID> --yes
```

A create that fails again answers 400 with the reason, and changes no key.

## 5. The topic in Play Console

Google sends renewals, refunds and cancellations through real-time developer notifications. The
step is done when Adapty sees a Play notification (step 6).

1. Read the topic: `stores status`, Google Play `notifications.topic` (the human view prints it as
   "Topic for Play Console"). Give it to the user only when `notifications.topic_created` is
   true; when it is false, fix the rights and run `create-topic` first (step 4).
2. The user opens Play Console → the app → **Monetize with Play → Monetization setup**, pastes the
   topic into **Real-time developer notifications → Topic name**, turns the notifications on, and
   saves.

Only the user can set this: no command writes to Play Console. Adapty does not subscribe to a
topic that the user made: when Play Console already has another topic (another system reads it),
say that the Adapty topic replaces it there, and wait for the user's choice.

## 6. The test notification and its result

```bash
$ADAPTY stores play-store test-notification --app <APP_ID> --json
```

The answer is `pending` with `requested_at`. After a minute:

```bash
$ADAPTY stores play-store test-result --app <APP_ID> --requested-at <REQUESTED_AT> --json
```

- `received`: the test message went from the topic to Adapty. The Play Console setting is still
  unproved, whatever the status shows (below).
- `pending`: read again in a minute; it stays pending for up to 5 minutes.
- `not_received`: the message did not reach Adapty from the topic in 5 minutes: check that
  `stores status` shows the topic created (`notifications.topic_created`; else `create-topic`,
  step 4), then test again.

A request that fails gives no result: it is an error of the request, and nothing was sent. 400
`google_publish_forbidden` (the service account may not publish to the topic),
`google_push_subscription_not_set` (the Adapty topic or push subscription is missing: run
`create-topic`, step 4) or `store_key_not_set` name what to fix; 503 `store_unavailable` means
Google did not answer: send the test again later.

**This test proves the delivery from the topic to Adapty, not the Play Console setting**: Adapty
sends the message, not Google Play. Say that each time, then ask the user to press **Send test
notification** under Real-time developer notifications in Play Console: that proves the topic in
Play Console. Play Console shows whether the send worked; a newer **Last notification** in
`stores status` shows that it reached Adapty.

## Without the CLI

In the dashboard, App settings → Android SDK: https://app.adapty.io/settings/android-sdk. The
package name, the service account key file, and the **Google Cloud Pub/Sub topic** to paste into
Play Console. The full steps:
https://adapty.io/docs/google-play-store-connection-configuration and
https://adapty.io/docs/enable-real-time-developer-notifications-rtdn
