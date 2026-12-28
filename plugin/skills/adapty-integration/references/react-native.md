# React Native SDK Integration Reference

Platform: React Native · Language: TypeScript / JavaScript · Package manager: npm or yarn

## Prerequisites

- iOS 15.0+ (SDK v4 raises the minimum deployment target from 13.0)
- Android with Google Play Billing Library (Adapty ships v7.0.0 by default; compatible up to 8.x)
- `react-native-adapty` **v4**. The install below takes the latest release from npm, so there is no version to write and none to pin — do not substitute an older major. v4 is the floor because Stage 2 fetches with `getFlow`, and the flow APIs do not exist below it
- React Native **0.75+** (or Expo with Dev Client — Expo Go only supports mock mode). This is a hard floor, not a preference: below it the iOS install cannot resolve, and there is no 3.x path in this reference to fall back to. If the project is below 0.75, say so, name the React Native upgrade as the prerequisite, and record it in `ADAPTY_SETUP.md` rather than installing an older Adapty major
- Node.js with npm or yarn

---

## Build verification

After each stage that writes code, run a build to catch errors immediately rather than letting them pile up. Use these helpers — run them yourself via Bash, do not ask the user to build.

### Detect project type first

```bash
# Detect Expo vs bare React Native
ls package.json && node -e "const p=require('./package.json'); console.log(p.dependencies?.expo ? 'EXPO' : 'BARE_RN')"

# For bare RN: find the iOS workspace and Android gradle
find . -maxdepth 4 -name "*.xcworkspace" ! -path "*/Pods/*" ! -path "*/.build/*"
find . -maxdepth 3 -name "build.gradle" ! -path "*/node_modules/*" | head -5
```

### Run a build — bare React Native

```bash
# iOS (requires macOS + Xcode)
cd ios && pod install && cd ..
npx react-native build-ios --mode=Debug --simulator "iPhone 16" 2>&1 | grep -E "error:|warning:|BUILD SUCCEEDED|BUILD FAILED" | head -40

# Android (can run on macOS/Linux/Windows)
cd android && ./gradlew assembleDebug 2>&1 | grep -E "error:|warning:|BUILD SUCCESSFUL|BUILD FAILED" | tail -20
```

### Run a build — Expo

```bash
# iOS
npx expo run:ios 2>&1 | grep -E "error:|warning:|Build succeeded|Build failed|bundling complete" | head -40

# Android
npx expo run:android 2>&1 | grep -E "error:|warning:|BUILD SUCCESSFUL|BUILD FAILED" | tail -20
```

### Handle the output

**Build succeeded / BUILD SUCCESSFUL** → proceed to next stage.

**BUILD FAILED with errors:**
- Errors in files you wrote → fix them directly and rebuild
- `Unable to resolve module 'react-native-adapty'` → package not installed; run `npm install react-native-adapty` (or `yarn add react-native-adapty`), then `cd ios && pod install`
- iOS pod errors → run `cd ios && pod install --repo-update` and rebuild
- Android Kotlin/Gradle version error (RN < 0.73) → add `classpath "org.jetbrains.kotlin:kotlin-gradle-plugin:1.8.0"` to `/android/build.gradle` dependencies
- Manifest merger conflict (`fullBackupContent` or `dataExtractionRules`) → see the troubleshooting steps in the installation doc; for Expo, add `["react-native-adapty", { "replaceAndroidBackupConfig": true }]` to `app.json` plugins
- iOS minimum version error → update Podfile to `platform :ios, '15.0'` (bare RN) or use `expo-build-properties` to set `deploymentTarget: "15.0"` in `app.json` (Expo)
- Signing errors → not blocking for simulator/emulator builds; can ignore until device testing

Rebuild after each fix. Do not move to the next stage until the build is clean.

---

## Recommended architecture

Before writing any Adapty code, create these files. They establish patterns the rest of the integration builds on.

### constants.ts

Centralizes all Adapty config values. Update these immediately after Phase 3 output — never ship with placeholder strings.

```typescript
// src/constants.ts  (or wherever you keep app constants)
export const ADAPTY_PUBLIC_KEY = 'YOUR_PUBLIC_SDK_KEY'; // App settings → General → API keys → Public SDK Key
export const PLACEMENT_ID = 'YOUR_PLACEMENT_ID';         // Adapty Dashboard → Placements
export const ACCESS_LEVEL_ID = 'premium';                 // Default access level; change if you use custom ones
```

### UserManager.ts (skip if app has no authentication)

Lightweight AsyncStorage wrapper for the customer user ID. Pass this to `adapty.activate()` on launch so purchases are always attributed to the right profile.

```typescript
// src/UserManager.ts
import AsyncStorage from '@react-native-async-storage/async-storage';

const KEY = 'app.adapty.userId';

export const UserManager = {
  async getCurrentUserId(): Promise<string | null> {
    return AsyncStorage.getItem(KEY);
  },
  async login(userId: string): Promise<void> {
    await AsyncStorage.setItem(KEY, userId);
  },
  async logout(): Promise<void> {
    await AsyncStorage.removeItem(KEY);
  },
};
```

### AdaptyService.ts (React Context or Zustand store)

Central service that:
- Holds the current profile as reactive state
- Listens for real-time subscription updates via `onLatestProfileLoad` event (no polling needed)
- Exposes a clean `isPremiumUser` computed value for gating content

**React Context approach:**

```typescript
// src/AdaptyService.ts
import { adapty, AdaptyProfile } from 'react-native-adapty';
import { ACCESS_LEVEL_ID } from './constants';

class AdaptyService {
  private static _instance: AdaptyService;
  private _profile: AdaptyProfile | null = null;
  private _listeners: Array<(profile: AdaptyProfile | null) => void> = [];

  static get shared(): AdaptyService {
    if (!AdaptyService._instance) {
      AdaptyService._instance = new AdaptyService();
    }
    return AdaptyService._instance;
  }

  init() {
    adapty.addEventListener('onLatestProfileLoad', (profile) => {
      this._profile = profile;
      this._listeners.forEach((l) => l(profile));
    });
  }

  get isPremiumUser(): boolean {
    return this._profile?.accessLevels?.[ACCESS_LEVEL_ID]?.isActive ?? false;
  }

  async reloadProfile(): Promise<AdaptyProfile | null> {
    try {
      this._profile = await adapty.getProfile();
      this._listeners.forEach((l) => l(this._profile));
      return this._profile;
    } catch {
      return null;
    }
  }

  subscribe(listener: (profile: AdaptyProfile | null) => void): () => void {
    this._listeners.push(listener);
    return () => {
      this._listeners = this._listeners.filter((l) => l !== listener);
    };
  }
}

export default AdaptyService;
```

**Zustand approach (if the project already uses Zustand):**

```typescript
// src/store/adaptyStore.ts
import { create } from 'zustand';
import { adapty, AdaptyProfile } from 'react-native-adapty';
import { ACCESS_LEVEL_ID } from '../constants';

interface AdaptyState {
  profile: AdaptyProfile | null;
  isPremiumUser: boolean;
  setProfile: (profile: AdaptyProfile | null) => void;
  reloadProfile: () => Promise<void>;
}

export const useAdaptyStore = create<AdaptyState>((set) => ({
  profile: null,
  isPremiumUser: false,
  setProfile: (profile) =>
    set({
      profile,
      isPremiumUser: profile?.accessLevels?.[ACCESS_LEVEL_ID]?.isActive ?? false,
    }),
  reloadProfile: async () => {
    try {
      const profile = await adapty.getProfile();
      set({
        profile,
        isPremiumUser: profile?.accessLevels?.[ACCESS_LEVEL_ID]?.isActive ?? false,
      });
    } catch {
      // keep stale data
    }
  },
}));
```

---

## Stage 1: Install and configure the SDK

First fetch the full installation docs for reference:

```bash
# Fetch both — you'll need both for Expo vs bare RN detection
curl -s "https://adapty.io/docs/sdk-installation-react-native-pure.md?ref=skill-<sessionToken>"
curl -s https://adapty.io/docs/sdk-installation-react-native-expo.md
```

Then guide the user through each step based on their project type.

### Step 1: Detect project type

Ask the user (or check `package.json`):
- Does `package.json` list `expo` as a dependency? → **Expo project**
- No `expo` dependency? → **Bare React Native**

### Step 2: Install the package

**Bare React Native:**
```bash
# npm
npm install react-native-adapty

# or yarn
yarn add react-native-adapty

# iOS: install native pods
cd ios && pod install && cd ..
```

**Expo:**
```bash
npx expo install react-native-adapty
npx expo prebuild
```

**Confirm what actually resolved before writing any Stage 2 code** — a bare `npm install` takes the latest release, but `expo install` may hold a package back to suit the Expo SDK, and an existing `package.json` range can resolve below v4:

```bash
npm ls react-native-adapty
```

It must report `4.` or higher. If it reports a 3.x, install the latest explicitly with `npm install react-native-adapty@latest` — Stage 2's `getFlow` does not exist on 3.x. If it reports a `5.` or higher, stop: Stage 2 below is written against v4, so say so and ask whether to take the newest v4 or to proceed and adapt.

If the project is already on a 3.x package, this is a v4 upgrade rather than a fresh install: read [Migrate to v4.0](https://adapty.io/docs/migration-to-react-native-sdk-v4.md) for the paywall-to-flow API rename, then [Migrate to v4.1](https://adapty.io/docs/migration-to-react-native-sdk-41.md) for the attribution changes below. Coming from 4.0.x, the v4.1 guide alone is enough.

**iOS native SDKs come through Swift Package Manager (v4+):** starting with v4, the native `Adapty`, `AdaptyUI`, and `AdaptyPlugin` SDKs are no longer pulled as CocoaPods sub-dependencies — the podspec pulls them through SPM. This requires **React Native 0.75 or later** and dynamic frameworks:

- **Bare React Native** — add dynamic frameworks to the `ios/Podfile` target, then reinstall pods. If the Podfile has explicit `pod 'Adapty'`, `pod 'AdaptyUI'`, or `pod 'AdaptyPlugin'` lines, remove them first.
  ```ruby
  # ios/Podfile
  use_frameworks! :linkage => :dynamic
  ```
  ```bash
  cd ios && pod install --repo-update
  ```
- **Expo** — add the [`expo-build-properties`](https://docs.expo.dev/versions/latest/sdk/build-properties/) plugin to `app.json` (or `app.config.js`) with `"ios": { "useFrameworks": "dynamic" }`, then:
  ```bash
  npx expo install expo-build-properties
  npx expo prebuild --clean
  ```

**Gotcha:** `pod install` fails with an `spm_dependency` error → React Native is older than 0.75. React Native has to be upgraded first; this is the prerequisite from the top of this file, and there is no older-Adapty workaround to offer.

**Gotcha:** Build errors after switching to dynamic frameworks → another library doesn't support modular headers, or the project uses Flipper (incompatible). In Expo, `pod install` failing with `useFrameworks: "dynamic"` on [precompiled Expo Modules](https://docs.expo.dev/guides/prebuilt-expo-modules.md) (on by default on iOS from Expo SDK 56) is the same case: go to the fallback below. See [Migrate Adapty React Native SDK to v4](https://adapty.io/docs/migration-to-react-native-sdk-v4.md). If the project cannot move off static linkage or Flipper, the SDK has an opt-in fallback that installs the native SDKs as CocoaPods pods from Adapty's own spec repo, with no dynamic frameworks. It exists only if `node_modules/react-native-adapty/ios/adapty_podfile.rb` does — probe for the file, not a version number. Offer it only after dynamic frameworks have failed: SPM stays the recommended path, so never set it up by default. Setup is `adapty_disable_spm!` before `use_native_modules!` in bare React Native, or `"iosDisableSPM": true` on the `react-native-adapty` config plugin in Expo — follow [Install the SDK in a pure React Native project](https://adapty.io/docs/sdk-installation-react-native-pure.md) or [the Expo guide](https://adapty.io/docs/sdk-installation-react-native-expo.md). Drop the `use_frameworks! :linkage => :dynamic` line or the `expo-build-properties` setting added above only when it was added for Adapty.

For Android with React Native < 0.73, also update `/android/build.gradle`:
```groovy
// /android/build.gradle
buildscript {
  dependencies {
    // Add or update this line:
    classpath "org.jetbrains.kotlin:kotlin-gradle-plugin:1.8.0"
  }
}
```

### Step 3: Add activation code

The activation belongs in the root component entry point (`App.tsx` / `App.js` / `index.js`) — the first thing that runs.

Ask if the app has an authentication system. Use the appropriate template:

**Without authentication:**

```typescript
// App.tsx
import { adapty } from 'react-native-adapty';
import { ADAPTY_PUBLIC_KEY } from './src/constants';
import AdaptyService from './src/AdaptyService';

// Initialize profile listener before rendering
AdaptyService.shared.init();

try {
  adapty.activate(ADAPTY_PUBLIC_KEY, {
    logLevel: 'verbose', // Use 'verbose' for dev; 'error' or 'warn' for production
    __ignoreActivationOnFastRefresh: __DEV__, // Prevents double-activation on Fast Refresh
  });
} catch (error) {
  console.error('Failed to activate Adapty SDK:', error);
}
```

**With authentication (customer user ID known at launch):**

```typescript
// App.tsx
import { adapty } from 'react-native-adapty';
import { ADAPTY_PUBLIC_KEY } from './src/constants';
import { UserManager } from './src/UserManager';
import AdaptyService from './src/AdaptyService';

async function initAdapty() {
  const userId = await UserManager.getCurrentUserId();
  AdaptyService.shared.init();

  try {
    adapty.activate(ADAPTY_PUBLIC_KEY, {
      customerUserId: userId ?? undefined, // pass undefined (not null) if not known yet
      logLevel: 'verbose',
      __ignoreActivationOnFastRefresh: __DEV__,
    });
  } catch (error) {
    console.error('Failed to activate Adapty SDK:', error);
  }
}

initAdapty();
```

**Adapty Attribution is opt-in, so it is off unless you turn it on.** If the user wants Adapty's own install attribution, add `adaptyAttributionEnabled: true` to the activate options above. Without it the SDK registers no installs, the `'onInstallationDetailsSuccess'` and `'onInstallationDetailsFail'` events never fire, and `getCurrentInstallationStatus` returns `not_available` — silently, with no build error either way. Ask rather than leaving the default, because both outcomes look identical from the code:

```typescript
adapty.activate(ADAPTY_PUBLIC_KEY, {
  adaptyAttributionEnabled: true, // only if the user uses Adapty Attribution
  logLevel: 'verbose',
  __ignoreActivationOnFastRefresh: __DEV__,
});
```

This is separate from the third-party attribution providers in Stage 3.5 — see [Adapty Attribution](https://adapty.io/docs/user-acquisition.md) for what it covers.

**iOS simulator gotcha** — add `__debugDeferActivation` to suppress excessive StoreKit prompts in the simulator:

```typescript
adapty.activate(ADAPTY_PUBLIC_KEY, {
  __ignoreActivationOnFastRefresh: __DEV__,
  __debugDeferActivation: isSimulator(), // use 'react-native-device-info' or similar
});
```

**Checkpoint:** App builds and runs on both iOS and Android (or at least the target platform). Metro bundler / console logs show an Adapty activation log line.

**Gotcha:** `Adapty can only be activated once` error in development → add `__ignoreActivationOnFastRefresh: __DEV__` to the activate options.

**Gotcha:** "Public API key is missing" or silent failure → the placeholder in `constants.ts` wasn't replaced with the real key from App settings → General → API keys.

---

## Stage 2: Show paywalls and handle purchases

Choose the section matching the user's paywall approach.

### Flow Builder

Read before writing code:
```bash
curl -s https://adapty.io/docs/react-native-quickstart-paywalls.md
curl -s https://adapty.io/docs/react-native-get-pb-paywalls.md
curl -s https://adapty.io/docs/react-native-present-paywalls.md
curl -s https://adapty.io/docs/react-native-handling-events-1.md
curl -s https://adapty.io/docs/react-native-handle-paywall-actions.md
```

**To open a flow on a named screen, or to learn which screen the user reached**, read `https://adapty.io/docs/flow-start-screen.md` first. The app learns the screen in two ways, so offer both and let the user pick: the flow analytics callback reads `screen_name` from each `flow_screen_showed`, with no flow change, or the custom action `adapty_screen_shown`, sent with no tap once "Send screen shown events" is on in the flow.

**To give the flow values from its first frame** (SDK 4.8+), put them under `variables` in the same `startPayload`, beside an optional `screen_name`. Each key is the exact name of a variable marked "Set by the app" in the flow, each value a string, number or Boolean of that variable's type: the flow drops any other key or type with no error, and that variable keeps its Initial value. A start value fires an On app value route only on the screen the flow opens on, once after it appears; a value that changes later goes by app message while the flow is open (`https://adapty.io/docs/flow-app-values.md`). Take the names from the flow, never invent one. Pass it in the view parameters: the `params` prop of `AdaptyFlowView`, or the second argument of `createFlowView`. `AdaptyFlowView` compares `params` by value: a changed value in the `params` of a mounted view recreates the view and starts the flow again. So take the `startPayload` values once, when the flow loads, and keep them the same after the flow mounts (never from React state that changes later); send later changes by app message. Leave it out rather than pass `null`, which fails with `encodingFailed`:

```typescript
const view = await createFlowView(flow, {
  // ...the params you already pass, such as preferredLocales
  startPayload: {
    variables: { user_name: user.firstName, is_premium: user.isPremium }, // your app's values, under the flow's names
    // screen_name: 'Plans', // to open on a named screen
  },
});
```

**v4 API names:** Flow Builder uses the new `getFlow` / `AdaptyFlow` / `createFlowView` / `AdaptyFlowView` / `FlowEventHandlers` family. The same APIs also render existing Paywall Builder paywalls — no dashboard changes are required for users migrating from Paywall Builder. `getFlow` takes no locale. From 4.6 the view params of `createFlowView` and `AdaptyFlowView` **require `preferredLocales`**: the user's languages in order of preference, or `[]` for the flow's default localization. The single `locale` of earlier 4.x releases is gone, and a hard-coded language ships that language to every user (`https://adapty.io/docs/react-native-localizations-and-locale-codes.md`). Also, `hasViewConfiguration` was removed from the model in 4.0 and **restored on `AdaptyFlow` in 4.1**, which is what a fresh install now resolves — so the check is available; drop it only on a project pinned to 4.0.x. It is an alternative to catching, not a replacement: `createFlowView` still throws an `AdaptyError` for a flow with no view configuration on both versions. The lifecycle handlers `onPaywallShown` / `onPaywallClosed` are now `onAppeared` / `onDisappeared`, and `onRenderingFailed` is now `onError`; the other event handlers keep their v3 names, and products are still `AdaptyPaywallProduct`.

**Fetch and display pattern:**

```typescript
import { adapty, createFlowView, AdaptyFlowView } from 'react-native-adapty';
import type { FlowEventHandlers } from 'react-native-adapty';
import { useCallback, useMemo } from 'react';
import { Linking } from 'react-native';
import { PLACEMENT_ID } from '../constants';

// 1. Fetch the flow
const flow = await adapty.getFlow(PLACEMENT_ID);

// 2a. Display as a React component (embed in your tree)
function MyFlowScreen({ flow }) {
  // Required: the user's languages, e.g. ['pt-BR', 'en'], or [] for the flow's default localization
  const params = useMemo(() => ({ preferredLocales: getDeviceLanguages() }), []); // your function
  const onCloseButtonPress = useCallback<FlowEventHandlers['onCloseButtonPress']>(() => {
    // navigate back
  }, []);
  const onUrlPress = useCallback<FlowEventHandlers['onUrlPress']>((url) => {
    Linking.openURL(url);
  }, []);

  return (
    <AdaptyFlowView
      flow={flow}
      params={params}
      style={{ flex: 1 }}
      onCloseButtonPress={onCloseButtonPress}
      onUrlPress={onUrlPress}
    />
  );
}

// 2b. Display modally (alternative)
const view = await createFlowView(flow, { preferredLocales: getDeviceLanguages() });
await view.present(); // Each view is single-use; call createFlowView again to re-show
```

**Checkpoint:** Flow appears on screen with configured products. Tapping a product triggers the sandbox purchase dialog (App Store sandbox on iOS, Google Play test on Android).

**Gotcha:** Blank flow or `getFlow` returns error → placement ID doesn't match the dashboard exactly (case-sensitive), or the placement has no audience assigned.

### Custom paywall (manual)

Read before writing code:
```bash
curl -s https://adapty.io/docs/react-native-quickstart-manual.md
curl -s https://adapty.io/docs/fetch-paywalls-and-products-react-native.md
curl -s https://adapty.io/docs/present-remote-config-paywalls-react-native.md
curl -s https://adapty.io/docs/react-native-making-purchases.md
curl -s https://adapty.io/docs/react-native-restore-purchase.md
```

**Fetch products, make purchase, restore pattern:**

```typescript
import { adapty } from 'react-native-adapty';
import { PLACEMENT_ID } from '../constants';

// Fetch the flow and its products
const flow = await adapty.getFlow(PLACEMENT_ID);
const products = await adapty.getPaywallProducts(flow);

// Make a purchase
try {
  const profile = await adapty.makePurchase(products[0]);
  // profile.accessLevels['premium']?.isActive === true if purchase succeeded
} catch (error) {
  // handle purchase error
}

// Restore purchases (required button per App Store guidelines)
try {
  const profile = await adapty.restorePurchases();
  // profile has updated access levels after restore
} catch (error) {
  // handle restore error
}
```

**v4 note:** Even for custom paywalls, the v4 SDK uses `getFlow` / `AdaptyFlow` for the fetch — but products are still `AdaptyPaywallProduct`, and `getPaywallProducts(flow)` is the right call to fetch them.

**Log each view of the paywall.** Adapty records every purchase on a custom paywall but cannot see
when your own screen appears, so the app reports it. Call `logShowFlow` once each time the paywall
screen is shown to the user, not when the data loads. Without it, the paywall's views stay at zero,
and its view → paid conversion and every A/B test result on it stay empty, with no error. Only for a
custom paywall: a Flow Builder flow logs its own views, and a second call counts each view twice.

```typescript
// Once, when the custom paywall screen appears
await adapty.logShowFlow(flow);
```

**Checkpoint:** Custom paywall UI shows products fetched from Adapty. Tapping a product triggers the sandbox purchase dialog. A restore button calls `restorePurchases()`. Opening the paywall calls `logShowFlow` once.

**Gotcha:** Empty products array → paywall in the dashboard has no products assigned, or placement has no audience.

### Observer mode *(not recommended)*

> **When to use:** Only if replacing the existing purchase infrastructure is not feasible (e.g., deeply embedded legacy code). Observer mode gives you analytics and integrations; flows, paywalls and A/B tests work only with extra app code. For new projects, use Flow Builder or Custom paywall instead.
>
> **Limitations:**
> - Flows, paywalls and A/B tests need extra setup: the app presents a flow with its own purchase handler and links each reported transaction to its flow or paywall
> - Transactions must be manually reported to Adapty after each purchase
> - Subscription events depend on App Store Server Notifications (iOS) and RTDN (Android) being configured

Read before writing code:
```bash
curl -s https://adapty.io/docs/observer-vs-full-mode.md
curl -s https://adapty.io/docs/implement-observer-mode-react-native.md
curl -s https://adapty.io/docs/report-transactions-observer-mode-react-native.md
curl -s https://adapty.io/docs/react-native-present-flows-in-observer-mode.md
```

**Checkpoint:** After a sandbox purchase through the existing purchase flow, the transaction appears in the Adapty dashboard **Event Feed**.

**Gotcha:** No events in the dashboard → transactions aren't being reported to Adapty, or server notifications aren't configured in App settings. `stores status` (CLI) shows what is set and when Adapty got the last store notification.

---

## Stage 3: Check subscription status

Read before writing code:
```bash
curl -s https://adapty.io/docs/react-native-check-subscription-status.md
curl -s https://adapty.io/docs/react-native-listen-subscription-changes.md
```

**What to do:** After a purchase, check `profile.accessLevels['premium']?.isActive` to grant or deny access to paid features. For real-time updates, listen for `onLatestProfileLoad` events instead of polling.

**One-time check (e.g. on app launch or entering premium section):**

```typescript
import { adapty } from 'react-native-adapty';
import { ACCESS_LEVEL_ID } from '../constants';

const profile = await adapty.getProfile();
const hasPremium = profile.accessLevels?.[ACCESS_LEVEL_ID]?.isActive ?? false;
```

**Continuous listener (recommended — put this in AdaptyService.init()):**

```typescript
adapty.addEventListener('onLatestProfileLoad', (profile) => {
  const hasPremium = profile.accessLevels?.[ACCESS_LEVEL_ID]?.isActive ?? false;
  // update your state / store
});
```

Note: `onLatestProfileLoad` also fires on app start with cached data, so it works offline.

**Checkpoint:** After a sandbox purchase, `profile.accessLevels['premium']?.isActive` returns `true`. Revoking the sandbox subscription returns `false` on the next check.

**Gotcha:** `accessLevels` is empty after purchase → product has no access level assigned in the dashboard (Products page → select product → access levels).

---

## Stage 3.5: Third-party integrations (skip if user said "none")

For each integration the user selected in Phase 2, fetch the doc and implement both the dashboard configuration and the SDK code. Do them one at a time — dashboard side first, then code.

### Analytics integrations

| Tool | Doc slug |
|---|---|
| Amplitude | `amplitude` |
| Firebase / Google Analytics | `firebase-and-google-analytics` |
| Mixpanel | `mixpanel` |
| AppMetrica | `appmetrica` |
| PostHog | `posthog` |

```bash
curl -s https://adapty.io/docs/<slug>.md
```

### Attribution integrations

| Tool | Doc slug |
|---|---|
| AppsFlyer | `appsflyer` |
| Adjust | `adjust` |
| Branch | `branch` |
| Apple Search Ads | `apple-search-ads` |
| Airbridge | `airbridge` |
| Singular | `singular` |

```bash
curl -s https://adapty.io/docs/<slug>.md
```

**On an upgrade run only:** 4.1 renamed the external-attribution APIs with no deprecated aliases, so a 4.0.x or 3.x call site stops type-checking — `adapty.updateAttribution(attribution, source)` → `adapty.updateExternalAttribution(attribution, provider)`, the `AttributionSource` type → `AdaptyExternalAttributionProvider` (an open union, with a new `'custom'` for providers Adapty does not integrate with directly), and `AdaptyProfile.appliedAttributionSources` → `AdaptyProfile.appliedExternalAttributionProviders`. Attribution was also automatic on 4.0 and below, so an upgrade that skips the Stage 1 opt-in silently loses install registration it used to have. Details in [Migrate to v4.1](https://adapty.io/docs/migration-to-react-native-sdk-41.md).

### Messaging / CRM integrations

| Tool | Doc slug |
|---|---|
| Braze | `braze` |
| OneSignal | `onesignal` |
| Pushwoosh | `pushwoosh` |

```bash
curl -s https://adapty.io/docs/<slug>.md
```

### Webhook / data export

```bash
curl -s https://adapty.io/docs/set-up-webhook-integration.md
curl -s https://adapty.io/docs/webhook-event-types-and-fields.md
```

---

## Stage 4: Identify users

Use `AskUserQuestion` before deciding to skip. When nobody can answer, take **No, skip** and say in the closing message that identification is still open:

> "This app has no login system, but you can still identify users with a stable ID tied to the device or installation. This gives each user a consistent Adapty profile across sessions, which helps with analytics accuracy, A/B test consistency, and avoiding duplicate profiles after reinstall. Do you have an ID you'd like to use, or would you like to discuss options?"
> - **Yes, I have an ID in mind** — tell me what it is and I'll implement identification
> - **Let's discuss** — I'll ask a few questions to help you decide
> - **No, skip** — anonymous profiles are fine for this app

If the user says no, skip the rest of this stage.

**When the app sells coins** (a product gives gems, credits or another virtual currency, or the code
or the user mentions one), add to the question that without identification a reinstall or a new
device starts the player at 0 coins, and word the skip option as **No, skip — players lose their
coins on a reinstall or a new device**. With nobody to answer, still skip, and say in the closing
message that coins are lost on a reinstall until identification is done. **Balances never merge
between profiles:** coins earned anonymously stay behind when the player logs in to an account that
already has a profile ([Balances, profiles, and devices](https://adapty.io/docs/virtual-currency-balance#balances-profiles-and-devices)).

Read before writing code:
```bash
curl -s https://adapty.io/docs/react-native-quickstart-identify.md
curl -s https://adapty.io/docs/react-native-identifying-users.md
```

**What to do:**
- Pass `customerUserId` to `adapty.activate()` at launch if you already have it stored — this is the most efficient path and avoids creating an anonymous profile first
- If the user ID isn't available at launch (e.g. user hasn't logged in yet), call `adapty.identify("your-user-id")` after login/signup
- For apps where users can purchase before logging in, call `identify()` at login — Adapty handles profile merging automatically, except coin balances, which stay on the profile that earned them
- Call `adapty.logout()` when users log out; also call `UserManager.logout()` to clear the stored ID

```typescript
// At login
import { adapty } from 'react-native-adapty';
import { UserManager } from './UserManager';

async function handleLogin(userId: string) {
  await UserManager.login(userId);
  try {
    await adapty.identify(userId);
    // Re-request paywalls after identify — the new profile may have different data
  } catch (error) {
    console.error('Failed to identify user:', error);
  }
}

// At logout
async function handleLogout() {
  try {
    await adapty.logout();
    await UserManager.logout();
  } catch (error) {
    console.error('Failed to logout:', error);
  }
}
```

**Checkpoint:** After calling `identify("your-user-id")`, the Adapty dashboard **Profiles** section shows the custom user ID on the profile.

**Gotcha:** Profile shows anonymous ID even after `identify()` → `identify()` was called after `getFlow()`, so the purchase was attributed to the anonymous profile. Correct order: `activate()` → `identify()` → `getFlow()`.

**Gotcha:** After `identify()`, always re-request paywalls and products — the identified profile may have different offerings, A/B test variants, or access levels than the anonymous profile had.

---

## Build verification

All code is written. **Run the build yourself now via Bash — do not tell the user to build. Do not say "try building and let me know". Execute the commands below and handle the output yourself.**

### Detect project type

```bash
node -e "const p=require('./package.json'); console.log(p.dependencies?.expo ? 'EXPO' : 'BARE_RN')"
```

### Build — bare React Native

```bash
# iOS
cd ios && pod install && cd .. && npx react-native build-ios --mode=Debug --simulator "iPhone 16" 2>&1 | grep -E "error:|warning:|BUILD SUCCEEDED|BUILD FAILED" | head -40

# Android
cd android && ./gradlew assembleDebug 2>&1 | grep -E "error:|warning:|BUILD SUCCESSFUL|BUILD FAILED" | tail -20
```

### Build — Expo

```bash
# iOS
npx expo run:ios 2>&1 | grep -E "error:|warning:|Build succeeded|Build failed|bundling complete" | head -40

# Android
npx expo run:android 2>&1 | grep -E "error:|warning:|BUILD SUCCESSFUL|BUILD FAILED" | tail -20
```

### Handle output

**Build succeeded / BUILD SUCCESSFUL** → proceed to the manual checklist below.

**BUILD FAILED:**
- Errors in files you wrote → fix them directly and rebuild — do not ask the user
- `Unable to resolve module 'react-native-adapty'` → run `npm install react-native-adapty && cd ios && pod install` and rebuild
- iOS pod errors → `cd ios && pod install --repo-update` and rebuild
- Minimum iOS version error (bare RN) → update `ios/Podfile`: change `platform :ios, ...` to `platform :ios, '15.0'`
- Minimum iOS version error (Expo) → add `expo-build-properties` and set `deploymentTarget: "15.0"` in `app.json`, then `npx expo prebuild --clean`
- Android Gradle/Kotlin error → check `android/build.gradle` for `kotlin-gradle-plugin:1.8.0` or newer
- Manifest merger conflict → follow the Android backup troubleshooting steps in the installation docs
- Signing errors → safe to ignore for simulator/emulator builds; not blocking

Do not proceed to the manual checklist until the build is clean. Do not hand off build errors to the user except for Xcode-only interactions (adding provisioning profiles, signing certificates).

---

## Before you can test: manual steps

Testing in-app purchases requires platform setup that cannot be done in code. Follow the appropriate guides:

**iOS testing:**
Read and follow the iOS sandbox testing setup. Required steps:
1. App Store Connect: create App ID and In-App Purchase products (use product IDs from Phase 3)
2. Connect App Store to Adapty: Bundle ID, In-App Purchase Key, App Store Server Notifications — through the CLI's `stores` commands (the `store-connection` skill when installed), with the dashboard as the fallback
3. Design the flow in Flow Builder (if using Flow Builder mode)
4. Create a sandbox test account in App Store Connect → Users and Access → Sandbox Testers
5. On device: Settings → App Store → Sandbox Account → sign in with test account
6. Make a test purchase, verify it appears in Adapty dashboard **Event Feed**

```bash
curl -s https://adapty.io/docs/test-purchases-in-sandbox.md
```

**Android testing:**
Read and follow `references/store-setup-android.md` (in this skill directory). It contains the store-side checklist — the three things that must be true before a purchase can work:
1. Creating products in Google Play Console
2. Connecting Google Play to Adapty (Service Account key, Package name) and enabling Real-Time Developer Notifications — through the CLI's `stores` commands (the `store-connection` skill when installed), with the dashboard as the fallback
3. Giving the flow a design — via the `flow-generator` skill, a template, Figma, from scratch, or converted from a legacy paywall *(Flow Builder only)*

Once those three hold, **the purchase itself belongs to the `purchase-testing` skill** — test accounts, device state, running it, confirming it reached Adapty, and diagnosing it when it does not. Invoke it rather than working through a store console here.

If you received this playbook on its own, without this skill's directory, that checklist file is not available to you — fetch https://adapty.io/docs/google-play-store-connection-configuration.md, https://adapty.io/docs/enable-real-time-developer-notifications-rtdn.md and https://adapty.io/docs/testing-on-android.md instead. They cover the connection, notification and sandbox-testing steps; designing the flow is https://adapty.io/docs/paywall-builder-templates.md. Creating the store products is console work with no docs substitute.

Present the checklist to the user with the actual product IDs from Phase 3 already filled in. Both platforms should be tested if the app targets both iOS and Android.

---

## Stage 5: Release checklist

Run through this before submitting to App Store or Google Play review.

Read before releasing:
```bash
curl -s https://adapty.io/docs/release-checklist.md
```

**Checkpoint:** All items confirmed:
- App Store and/or Google Play connected in App settings → General — or check `stores status` (CLI)
- App Store Server Notifications configured in App settings → iOS SDK (iOS) — `stores status` (CLI) gives the URL to set in App Store Connect; only a recent last notification there shows that App Store Connect sends to Adapty
- Real-time Developer Notifications (RTDN) configured in App settings → Android SDK (Android) — `stores status` (CLI) gives the topic to paste into Play Console; only a recent last notification there shows that Play Console sends to Adapty
- Sandbox purchase flow works end-to-end on both target platforms
- Premium content is gated on access level check
- Restore purchases button present (Apple requirement)
- `logLevel` changed from `'verbose'` to `'error'` or `'warn'` for production build
- Privacy policy URL set in App Store Connect and Google Play Console
- `__debugDeferActivation` and `__ignoreActivationOnFastRefresh` are gated on `__DEV__` (not set to `true` unconditionally)

**Gotcha:** Missing App Store Server Notifications → subscription events (renewal, cancellation, billing retry) won't appear in the Adapty dashboard or reach integrations.

**Gotcha:** Missing RTDN → same problem for Android — renewal and cancellation events won't fire.

---

## Want to go further?

After the basics are working, use `AskUserQuestion` to present this menu. Keep it casual — the user can pick one, several, or nothing.

> "Your integration is complete! Here are some things you might want to set up next. Which ones interest you? (or say 'done' to wrap up)"
>
> 1. **Custom user attributes** — tag users with properties (plan, country, cohort) to enable segmentation and A/B testing
> 2. **Promotional offers** — set up subscription discounts and win-back offers for lapsed subscribers
> 3. **Onboardings** — add interactive onboarding flows powered by Adapty's builder
> 4. **Kids mode** — COPPA-compliant mode that disables IDFA/GAID and ad data collection
> 5. **A/B testing** — test two paywalls or flows against each other, with no app update
> 6. **Custom access levels** — set up multiple subscription tiers (e.g. `basic` vs `pro`) if different products unlock different features
> 7. **App Tracking Transparency (ATT)** — handle the iOS ATT prompt correctly in relation to Adapty activation
> 8. **App Store promoted purchases** — take over completion of a purchase promoted on your App Store product page, e.g. to show a screen first

For each item the user picks, fetch the relevant doc and implement it:

| Feature | Doc slug(s) |
|---|---|
| App Store promoted purchases | `react-native-making-purchases` |
| Custom user attributes | `react-native-setting-user-attributes` |
| Promotional offers | `app-store-offers`, `create-offer` |
| Onboardings | `react-native-get-onboardings`, `react-native-present-onboardings`, `react-native-handling-onboarding-events` |
| Kids mode | `kids-mode-react-native` |
| A/B testing | None to implement: nothing changes in the app. Invoke the `ab-tests` skill, which creates the test and starts it on the user's yes |
| Custom access levels | `create-access-level`, `assigning-access-level-to-a-product` |
| ATT | `react-native-deal-with-att` |

**Kids mode:** in Expo, the [Kids Mode](https://adapty.io/docs/kids-mode-react-native.md) Podfile helper goes in through a local config plugin, since the `react-native-adapty` one has no Kids Mode option. On iOS the `KidsMode` trait compiles out IDFA, AdSupport and App Tracking Transparency only: the SDK still fetches the Apple Search Ads attribution token (AdServices) once per profile and sends it to Adapty, and no SDK setting turns that off. That is SDK behaviour the Kids Mode page does not state, so don't cite the page for it.

```bash
curl -s https://adapty.io/docs/<slug>.md
```

**If you set up fallback paywalls on an upgrade from 4.0.x, download the file again** with the new `--sdk-version` (`references/fallbacks.md`). The [fallback file](https://adapty.io/docs/fallback-flows.md) format changed in 4.1, and a file downloaded for 4.0 is rejected by `setFallback` — every placement silently loses its fallback. There is no build error, so this is only caught by testing offline.

**App Store promoted purchases are handled for you unless you ask to intercept them.** 4.1 adds the `'onPromotedPurchaseReceived'` event and `adapty.makePromotedPurchase`; register the listener only if the app needs to do something first, such as show a screen — while it is registered the SDK stops completing those purchases itself. Two limits worth stating before promising it: the hook is built on StoreKit 2 and needs **iOS 16.4+**, and the event never fires on Android.

---

## React Native index files

For broader context when more coverage is needed:
- React Native docs index: `https://adapty.io/docs/react-native-llms.txt`
- React Native full docs (large): `https://adapty.io/docs/react-native-llms-full.txt`
- All Adapty docs index: `https://adapty.io/docs/llms.txt`
- Sample app (SDK-team maintained, close to real usage — open it when a docs page doesn't show how the pieces fit together in a real app; take API usage from it, not the sample's app architecture): https://github.com/adaptyteam/AdaptySDK-React-Native/tree/master/examples
