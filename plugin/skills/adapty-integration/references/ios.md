# iOS SDK Integration Reference

Platform: iOS · Language: Swift · UI: SwiftUI or UIKit

## Prerequisites

- iOS 15.0+ (iOS 13+ for core module only, but StoreKit 2 and AdaptyUI require 15+). Flows need
  **iOS 16 from SDK 4.4**: read the app target's deployment target; at 15, wrap every flow call
  and view in `if #available(iOS 16, *)` and give iOS 15 users the app's own screen, or the build
  fails
- Xcode with Swift Package Manager

---

## Build verification

After each stage that writes code, run a build to catch errors immediately rather than letting them pile up. Use this helper — run it yourself via Bash, do not ask the user to build in Xcode.

### Discover project info

```bash
# Find the .xcodeproj or .xcworkspace and available schemes
find . -maxdepth 3 \( -name "*.xcworkspace" -o -name "*.xcodeproj" \) ! -path "*/Pods/*" ! -path "*/.build/*"
xcodebuild -list 2>&1 | head -30
```

Use the workspace if one exists (CocoaPods projects always have one). Otherwise use the `.xcodeproj`.

### Run a build

```bash
# Replace SCHEME and WORKSPACE_OR_PROJECT with discovered values
xcodebuild \
  -workspace "YourApp.xcworkspace" \   # or -project "YourApp.xcodeproj"
  -scheme "YourApp" \
  -destination "generic/platform=iOS Simulator" \
  -quiet \
  build 2>&1 | grep -E "error:|warning:|Build succeeded|BUILD FAILED" | head -40
```

### Handle the output

**Build succeeded** → proceed to next stage.

**BUILD FAILED with errors:**
- Errors in files you wrote → fix them directly and rebuild
- Errors in files you didn't write → explain the error to the user with a concrete fix
- "Missing package product" errors → the Adapty package wasn't added in Xcode yet; use `AskUserQuestion` to walk the user through adding it (Stage 1, Step 1)
- Signing errors → not blocking for simulator builds; can ignore until device testing
- Module not found (`import Adapty` fails) → package not resolved; ask user to do **File → Packages → Resolve Package Versions** in Xcode

Rebuild after each fix. Do not move to the next stage until the build is clean.

---

## Recommended architecture

Before writing any Adapty code, create these files. They establish patterns the rest of the integration builds on.

### AppConstants.swift

Centralizes all Adapty config values. The `#error` directive causes a compile error if someone ships with placeholder values — a safety net against accidental production builds with wrong keys.

```swift
enum AppConstants {
    // Replace these before building — #error will block compilation until you do
    #if DEBUG
    static let adaptyPublicKey = "YOUR_PUBLIC_SDK_KEY"  // from Adapty Dashboard → App settings → API keys
    static let placementId = "YOUR_PLACEMENT_ID"         // from Adapty Dashboard → Placements
    #else
    static let adaptyPublicKey = "YOUR_PUBLIC_SDK_KEY"
    static let placementId = "YOUR_PLACEMENT_ID"
    #endif
    static let accessLevelId = "premium"                  // default access level; change if you use custom ones
}
```

Replace the placeholder strings with real values from Phase 3 output immediately.

### UserManager.swift (skip if app has no authentication)

Lightweight UserDefaults wrapper for the customer user ID. Pass this to `Adapty.activate()` on launch so purchases are always attributed to the right profile.

```swift
enum UserManager {
    private static let key = "app.adapty.userId"

    static var currentUserId: String? {
        UserDefaults.standard.string(forKey: key)
    }
    static func login(userId: String) {
        UserDefaults.standard.set(userId, forKey: key)
    }
    static func logout() {
        UserDefaults.standard.removeObject(forKey: key)
    }
}
```

### AdaptyService.swift (or MainViewModel)

Central ViewModel that:
- Holds the current profile as `@Published` state
- Conforms to `AdaptyDelegate` for real-time subscription updates (no polling needed)
- Exposes a clean `isPremiumUser` computed property for gating content

```swift
@MainActor
final class AdaptyService: NSObject, ObservableObject, AdaptyDelegate {
    static let shared = AdaptyService()

    @Published var profile: AdaptyProfile?

    /// Set once at launch (Stage 1, Step 2). Every other Adapty call waits for it: a call that runs
    /// before activation finishes throws `notActivated` (2002).
    var activation: Task<Void, Error>?

    var isPremiumUser: Bool {
        profile?.accessLevels[AppConstants.accessLevelId]?.isActive ?? false
    }

    func reloadProfile() async {
        _ = try? await activation?.value
        profile = try? await Adapty.getProfile()
    }

    // Called automatically when Adapty detects a subscription change
    func didLoadLatestProfile(_ profile: AdaptyProfile) {
        self.profile = profile
    }
}
```

---

## Stage 1: Install and configure the SDK

First fetch the full installation doc for reference:
```bash
curl -s "https://adapty.io/docs/sdk-installation-ios.md?ref=skill-<sessionToken>"
```

Then guide the user through each step explicitly.

### Step 1: Add the Swift package

**Resolve the version — do not write one from memory, and do not reuse a number from this page.** Run this and use exactly what it prints; `releases/latest` is the newest *stable* release, so it skips betas on its own:
```bash
curl -s https://api.github.com/repos/adaptyteam/AdaptySDK-iOS/releases/latest | grep -o '"tag_name": *"[^"]*"' | cut -d'"' -f4
```

It must print `4.` or higher. If it prints nothing — no network, a proxy, no `curl`, or a GitHub rate limit — **stop and ask the user** for the current version from [the releases page](https://github.com/adaptyteam/AdaptySDK-iOS/releases) rather than guessing one. If it prints a `5.` or higher, stop: Stage 2 below is written against v4, so say so and ask whether to take the newest v4 or to proceed and adapt.

Tell the user to do this in Xcode — or, when nobody is at Xcode (an unattended run), do it yourself in `project.pbxproj` (see below the steps):

1. **File → Add Package Dependencies...**
2. Enter the repository URL:
   ```
   https://github.com/adaptyteam/AdaptySDK-iOS.git
   ```
3. Choose the version: keep the default **Up to Next Major Version** rule, starting from the version the command above printed. **The floor is not conditional on the paywall approach** — Stage 2 fetches with `getFlow` on every approach, and the flow APIs do not exist below v4, so a 3.x package produces code that does not compile.
4. Click **Add Package**
5. In the "Choose Package Products" dialog, select:
   - **Adapty** — always required
   - **AdaptyUI** — only if using Flow Builder
   - Do NOT select any other packages
6. Click **Add Package**
7. Verify: "Adapty" (and "AdaptyUI" if selected) should appear under **Package Dependencies** in the project navigator

**Nobody to click through Xcode:** copy `project.pbxproj` aside, then add the four entries Xcode would: an `XCRemoteSwiftPackageReference` for the repository URL with `kind = upToNextMajorVersion` and `minimumVersion` set to the printed version, listed in the project's `packageReferences`; an `XCSwiftPackageProductDependency` named `Adapty` pointing at it (and one named `AdaptyUI` on the Flow Builder path), listed in the app target's `packageProductDependencies`; and a `PBXBuildFile` for each product in that target's Frameworks build phase. Then run `xcodebuild -resolvePackageDependencies` and build. Say in `ADAPTY_SETUP.md` that you edited the project file by hand, so the user knows to look at it in Xcode.

**If the project uses a `Package.swift` manifest instead of the Xcode UI:** add `.package(url: "https://github.com/adaptyteam/AdaptySDK-iOS.git", from: "<version-printed-by-the-command-above>")` to the `dependencies` array. `from:` carries the same up-to-next-major semantics as the Xcode rule, so the resolved version goes in as the floor and SwiftPM keeps it current within the major.

If the project is already on a 3.x package, this is a v4 upgrade rather than a fresh install: read [Migrate to v4.0](https://adapty.io/docs/migration-to-ios-sdk-v4.md) for the paywall-to-flow API rename, then [Migrate to v4.1](https://adapty.io/docs/migration-to-ios-sdk-41.md) for the attribution changes below.

**A project already on 4.0–4.3 is an upgrade too:** the up-to-next-major rule moves it to the latest 4.x, and 4.3 and 4.4 break code that builds today. From 4.3, `localizedPrice` and `currencyCode` are never `nil` (an `if let` on them stops compiling) and a `switch` over every error code needs `billingPlanUnavailable` or a `default`. From 4.4, flows need iOS 16 (see Prerequisites), a custom action is `case let .custom(id, _)` (Stage 2), custom assets are `AdaptyUIAsset` with new color and font parameters, and **the fallback file must be downloaded again** with the new `--sdk-version` (`references/fallbacks.md`) — an old one fails silently, with no build error. Apply the [4.3.0](https://github.com/adaptyteam/AdaptySDK-iOS/releases/tag/4.3.0) and [4.4.0](https://github.com/adaptyteam/AdaptySDK-iOS/releases/tag/4.4.0) release notes, build, and download the fallback file again.

Use `AskUserQuestion` to confirm the package was added successfully before proceeding.

### Step 2: Add activation code

Ask the user whether they use SwiftUI or UIKit. Then write the activation code in the correct location with the actual SDK key from Phase 3:

**SwiftUI** — add to the `@main` App struct:
```swift
import Adapty
import AdaptyUI  // only if using Flow Builder

@main
struct YourApp: App {
    @StateObject private var adaptyService = AdaptyService.shared

    init() {
        let config = AdaptyConfiguration
            .builder(withAPIKey: AppConstants.adaptyPublicKey)
            .with(customerUserId: UserManager.currentUserId) // remove if no auth
            .with(logLevel: .info)
            .build()
        Adapty.delegate = AdaptyService.shared
        AdaptyService.shared.activation = Task {
            try await Adapty.activate(with: config)
            try await AdaptyUI.activate()  // only if using Flow Builder
        }
    }

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(adaptyService)
                .task { await adaptyService.reloadProfile() }
        }
    }
}
```

**UIKit** — add to `AppDelegate.application(_:didFinishLaunchingWithOptions:)`:
```swift
import Adapty
import AdaptyUI  // only if using Flow Builder

func application(_ application: UIApplication, didFinishLaunchingWithOptions ...) -> Bool {
    let config = AdaptyConfiguration
        .builder(withAPIKey: AppConstants.adaptyPublicKey)
        .with(customerUserId: UserManager.currentUserId) // remove if no auth
        .with(logLevel: .info)
        .build()
    Adapty.delegate = AdaptyService.shared
    AdaptyService.shared.activation = Task {
        try await Adapty.activate(with: config)
        try await AdaptyUI.activate()  // only if using Flow Builder
    }
    return true
}
```

The SDK key comes from `AppConstants` — already set in the recommended architecture step above.

**Checkpoint:** App builds and runs without errors. Xcode console shows an Adapty activation log line.

**Gotcha:** `enum case 'info' is not available due to missing import of defining module 'AdaptyLogger'` on the log-level line → the project enables the `MemberImportVisibility` upcoming Swift feature, and the log levels live in the separate `AdaptyLogger` module. Add `import AdaptyLogger` to the file that sets the log level.

**Gotcha:** "Public API key is missing" or silent failure → the placeholder wasn't replaced with the real key from App settings → General → API keys.

---

## Stage 2: Show paywalls and handle purchases

Choose the section matching the user's paywall approach.

### Flow Builder

Read before writing code:
```
https://adapty.io/docs/ios-quickstart-paywalls.md
https://adapty.io/docs/get-pb-paywalls.md
https://adapty.io/docs/ios-present-paywalls.md
https://adapty.io/docs/ios-handling-events.md
https://adapty.io/docs/handle-paywall-actions.md
```

**A custom action from 4.4 carries arguments:** match it as `case let .custom(id, _)` (or `.custom(id, arguments)`). A docs snippet written `case let .custom(id)` binds a tuple on 4.4, so comparing `id` to a string does not compile.

**To open a flow on a named screen, or to learn which screen the user reached**, read `https://adapty.io/docs/flow-start-screen.md` first. The app learns the screen in two ways, so offer both and let the user pick: the flow analytics callback reads `screen_name` from each `flow_screen_showed`, with no flow change, or the custom action `adapty_screen_shown`, sent with no tap once "Send screen shown events" is on in the flow.

**To give the flow values from its first frame** (SDK 4.8+), put them under `variables` in the same `startPayload`, beside an optional `screen_name`. Each key is the exact name of a variable marked "Set by the app" in the flow, each value a string, number or Boolean of that variable's type: the flow drops any other key or type with no error, and that variable keeps its Initial value. A start value fires an On app value route only on the screen the flow opens on, once after it appears; a value that changes later goes by app message while the flow is open (`https://adapty.io/docs/flow-app-values.md`). Take the names from the flow, never invent one. The flow reads `startPayload` when `getFlowConfiguration` creates the configuration, so create it right before you present the flow:

```swift
let variables: [String: any Sendable] = ["user_name": user.firstName, "is_premium": user.isPremium] // your app's values, under the flow's names
let flowConfiguration = try await AdaptyUI.getFlowConfiguration(
    forFlow: flow,
    preferredLocales: Locale.preferredLanguages,
    startPayload: ["variables": variables] // add "screen_name": "Plans" to open on a named screen
)
```

**v4 API names:** Flow Builder uses the new `getFlow` / `AdaptyFlow` / `AdaptyFlowController` / `.flow()` / `AdaptyFlowView` family. The same APIs also render existing Paywall Builder paywalls — no dashboard changes are required for users migrating from Paywall Builder.

**Required call signature** — always use the labeled parameter, and pass the user's languages to `getFlowConfiguration` as `preferredLocales` (not to `getFlow`). From 4.5 the older `locale:` form does not compile:
```swift
// Correct
try await AdaptyService.shared.activation?.value
let flow = try await Adapty.getFlow(placementId: AppConstants.placementId)
let flowConfiguration = try await AdaptyUI.getFlowConfiguration(forFlow: flow, preferredLocales: Locale.preferredLanguages)

// Wrong — Swift will not infer the label; this compiles but is incorrect usage
let flow = try await Adapty.getFlow(AppConstants.placementId)
```

**Renamed callback:** `didFailRendering` / `didFailRenderingWith` is now `didReceiveError`. The replacement fires for the same rendering errors plus new runtime errors from the flow script (JavaScript exceptions — `AdaptyUIError` code `4105` / `.jsException`). Existing handler bodies do not need code changes — just rename the parameter and protocol method.

**Removed APIs:** `Adapty.getPaywallProductsWithoutDeterminingOffer(paywall:)` and `AdaptyPaywallProductWithoutDeterminingOffer` are removed in v4. Any callback that previously received `AdaptyPaywallProductWithoutDeterminingOffer` (e.g. `didSelectProduct`) now receives `AdaptyPaywallProduct`.

**Checkpoint:** Flow appears on screen with configured products. Tapping a product triggers the sandbox purchase dialog.

**Gotcha:** Blank flow or `getFlow` returns error → placement ID doesn't match the dashboard exactly (case-sensitive), or the placement has no audience assigned.

**Gotcha:** `didFailLoadingProductsWith` with `noProductIDsFound` on a flow that sells nothing (an onboarding with no products) → expected: the SDK has no product to fetch. Return `false` (no retry); on a flow with products it is a real configuration error.

### Custom paywall (manual)

Read before writing code:
```
https://adapty.io/docs/ios-quickstart-manual.md
https://adapty.io/docs/fetch-paywalls-and-products.md
https://adapty.io/docs/present-remote-config-paywalls.md
https://adapty.io/docs/making-purchases.md
https://adapty.io/docs/restore-purchase.md
```

**Required call signature** — always use the labeled parameter:
```swift
try await AdaptyService.shared.activation?.value
let flow = try await Adapty.getFlow(placementId: AppConstants.placementId)
let products = try await Adapty.getPaywallProducts(flow: flow)
// NOT: Adapty.getFlow(AppConstants.placementId)
```

**v4 note:** Even for custom paywalls, the v4 SDK uses `getFlow` / `AdaptyFlow` for the fetch — but products are still `AdaptyPaywallProduct` and `getPaywallProducts(flow:)` is the right call to fetch them. `getPaywallProductsWithoutDeterminingOffer` is removed; all products now include offer information.

**Log each view of the paywall.** Adapty records every purchase on a custom paywall but cannot see
when your own screen appears, so the app reports it. Call `logShowFlow` once each time the paywall
screen is shown to the user, not when the data loads. Without it, the paywall's views stay at zero,
and its view → paid conversion and every A/B test result on it stay empty, with no error. Only for a
custom paywall: a Flow Builder flow logs its own views, and a second call counts each view twice.

```swift
// Once, when the custom paywall screen appears
try await Adapty.logShowFlow(flow)
```

**Checkpoint:** Custom paywall UI shows products fetched from Adapty. Tapping a product triggers the sandbox purchase dialog. A restore button calls `restorePurchases()`. Opening the paywall calls `logShowFlow` once.

**Gotcha:** Empty products array → paywall in the dashboard has no products assigned, or placement has no audience.

### Observer mode *(not recommended)*

> **When to use:** Only if replacing the existing StoreKit purchase infrastructure is not feasible (e.g., deeply embedded legacy code). Observer mode gives you analytics and integrations; flows, paywalls and A/B tests work only with extra app code. For new projects or projects where purchases aren't yet implemented, use Flow Builder or Custom paywall instead.
>
> **Limitations:**
> - Flows, paywalls and A/B tests need extra setup: the app presents a flow with its own purchase handler and links each reported transaction to its flow or paywall
> - Transactions must be manually reported to Adapty after each purchase
> - Subscription events depend on App Store Server Notifications being configured

Read before writing code:
```
https://adapty.io/docs/observer-vs-full-mode.md
https://adapty.io/docs/implement-observer-mode.md
https://adapty.io/docs/report-transactions-observer-mode.md
https://adapty.io/docs/ios-present-paywall-builder-paywalls-in-observer-mode.md
```

**Checkpoint:** After a sandbox purchase through the existing purchase flow, the transaction appears in the Adapty dashboard **Event Feed**.

**Gotcha:** No events in the dashboard → transactions aren't being reported to Adapty, or App Store Server Notifications aren't configured in App settings → iOS SDK. `stores status` (CLI) shows what is set and when Adapty got the last store notification.

## Stage 3: Check subscription status

Read before writing code:
```
https://adapty.io/docs/ios-check-subscription-status.md
```

**What to do:** After a purchase, check `profile.accessLevels["premium"]?.isActive` to grant or deny access to paid features. For real-time updates, listen for profile changes instead of polling.

**Checkpoint:** After a sandbox purchase, checking `profile.accessLevels["premium"]?.isActive` returns `true`. Revoking the sandbox purchase returns `false`.

**Gotcha:** `accessLevels` is empty after purchase → product has no access level assigned in the dashboard (Products page → select product → access levels).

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
```
https://adapty.io/docs/ios-quickstart-identify.md
```

**What to do:**
- Call `Adapty.identify("your-user-id")` after `activate()` and before `getFlow()`
- For apps where users can purchase before logging in, call `identify()` at login — Adapty handles profile merging automatically, except coin balances, which stay on the profile that earned them
- Call `Adapty.logout()` when users log out

**Checkpoint:** After calling `identify("your-user-id")`, the Adapty dashboard **Profiles** section shows the custom user ID on the profile.

**Gotcha:** Profile shows anonymous ID even after `identify()` → `identify()` was called after `getFlow()`, so the purchase was attributed to the anonymous profile. Order: `activate()` → `identify()` → `getFlow()`.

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

**Adapty Attribution is opt-in and the floor here is 4.1, so it is off unless you turn it on.** If the user wants Adapty's own install attribution, add `.with(adaptyAttributionEnabled: true)` to the configuration builder in Stage 1 — without it the SDK registers no installs and the installation-details delegate callbacks never fire, silently, with no compiler signal either way. Ask rather than leaving the default, because both outcomes look identical from the code.

**On an upgrade run only:** 4.1 renamed the external-attribution APIs with no deprecated aliases, so a 4.0.x or 3.x call site stops compiling — `Adapty.updateAttribution(_:source:)` → `Adapty.updateExternalAttribution(_:provider:)`, `AdaptyAttributionSource` → `AdaptyExternalAttributionProvider` (with a new `.custom`), and `AdaptyProfile.appliedAttributionSources` → `AdaptyProfile.appliedExternalAttributionProviders`. The JSON-string overload is gone too — deserialize and pass a dictionary. Attribution was also automatic on 4.0 and below, so an upgrade that skips the opt-in above silently loses install registration it used to have. Details in [Migrate to v4.1](https://adapty.io/docs/migration-to-ios-sdk-41.md).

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

## Build verification

All code is written. **Run the build yourself now via Bash — do not tell the user to build. Do not say "try building and let me know". Execute the xcodebuild commands below and handle the output yourself.**

### Discover project info

```bash
find . -maxdepth 3 \( -name "*.xcworkspace" -o -name "*.xcodeproj" \) \
  ! -path "*/Pods/*" ! -path "*/.build/*"
xcodebuild -list 2>&1 | head -30
```

Use `.xcworkspace` if one exists (CocoaPods projects always have one). Otherwise use `.xcodeproj`.

### Build

```bash
xcodebuild \
  -workspace "YourApp.xcworkspace" \
  -scheme "YourApp" \
  -destination "generic/platform=iOS Simulator" \
  -quiet \
  build 2>&1 | grep -E "error:|warning:|Build succeeded|BUILD FAILED" | head -40
```

### Handle output

**Build succeeded** → proceed to the manual checklist below.

**BUILD FAILED:**
- Errors in files you wrote → fix them directly and rebuild — do not ask the user
- `import Adapty` module not found → package not yet resolved; ask user to do **File → Packages → Resolve Package Versions** in Xcode, then rebuild
- "Missing package product" → package wasn't added in Xcode; walk user through Stage 1 Step 1 again
- Signing errors → safe to ignore for simulator builds; not blocking

Do not proceed to the manual checklist until the build is clean. Do not hand off build errors to the user except for the two cases above that require Xcode UI interaction.

---

## Before you can test: manual steps

Read and follow `references/store-setup-ios.md` (in this skill directory). It contains the store-side checklist — the three things that must be true before a purchase can work:
1. Creating products in App Store Connect
2. Connecting App Store to Adapty (Bundle ID, In-App Purchase Key, Server Notifications) — through the CLI's `stores` commands (the `store-connection` skill when installed), with the dashboard as the fallback
3. Giving the flow a design — via the `flow-generator` skill, a template, Figma, from scratch, or converted from a legacy paywall *(Flow Builder only)*

Once those three hold, **the purchase itself belongs to the `purchase-testing` skill** — test accounts, device state, running it, confirming it reached Adapty, and diagnosing it when it does not. Invoke it rather than working through a store console here.

If you received this playbook on its own, without this skill's directory, that checklist file is not available to you — fetch https://adapty.io/docs/app-store-connection-configuration.md, https://adapty.io/docs/enable-app-store-server-notifications.md and https://adapty.io/docs/app-store-test.md instead. They cover the connection, notification and sandbox-testing steps; designing the flow is https://adapty.io/docs/paywall-builder-templates.md. Creating the store products is console work with no docs substitute.

Present the checklist to the user with the exact product IDs from Phase 3 already filled in.

---

## Stage 5: Release checklist

Run through this before submitting to App Store review.

Read before releasing:
```
https://adapty.io/docs/release-checklist.md
```

**Checkpoint:** All items confirmed:
- Store connected in App settings — or check `stores status` (CLI)
- App Store Server Notifications configured in App settings → iOS SDK — `stores status` (CLI) gives the URL to set in App Store Connect; only a recent last notification there shows that App Store Connect sends to Adapty
- Sandbox purchase flow works end-to-end
- Premium content is gated on access level check
- Restore purchases button present (Apple requirement)
- Privacy policy URL set in App Store Connect

**Gotcha:** Missing App Store Server Notifications → subscription events (renewal, cancellation, billing retry) won't appear in the Adapty dashboard or reach integrations.

---

## Want to go further?

After the basics are working, use `AskUserQuestion` to present this menu. Keep it casual — the user can pick one, several, or nothing.

> "Your integration is complete! Here are some things you might want to set up next. Which ones interest you? (or say 'done' to wrap up)"
>
> 1. **Custom user attributes** — tag users with properties (plan, country, cohort) to enable segmentation and A/B testing
> 2. **Promotional offers** — set up subscription discounts and win-back offers for lapsed subscribers
> 3. **Onboardings** — add interactive onboarding flows powered by Adapty's builder
> 4. **Kids mode** — COPPA-compliant mode that disables IDFA and ad data collection
> 5. **A/B testing** — test two paywalls or flows against each other, with no app update
> 6. **Custom access levels** — set up multiple subscription tiers (e.g. `basic` vs `pro`) if different products unlock different features

For each item the user picks, fetch the relevant doc and implement it:

| Feature | Doc slug(s) |
|---|---|
| Custom user attributes | `setting-user-attributes` |
| Promotional offers | `app-store-offers`, `create-offer` |
| Onboardings | `get-onboardings`, `ios-present-onboardings`, `ios-handling-onboarding-events` |
| Kids mode | `kids-mode` |
| A/B testing | None to implement: nothing changes in the app. Invoke the `ab-tests` skill, which creates the test and starts it on the user's yes |
| Custom access levels | `create-access-level`, `assigning-access-level-to-a-product` |

**Kids mode does not stop Apple Search Ads attribution:** the `KidsMode` trait compiles out IDFA, AdSupport and App Tracking Transparency only; the SDK still fetches the AdServices attribution token once per profile and sends it to Adapty, and no SDK setting turns that off. That is SDK behaviour the Kids Mode page does not state, so don't cite the page for it.

```bash
curl -s https://adapty.io/docs/<slug>.md
```

---

## iOS-specific index files

For broader context when the LLM needs more coverage:
- iOS docs index: `https://adapty.io/docs/ios-llms.txt`
- iOS full docs (large): `https://adapty.io/docs/ios-llms-full.txt`
- All Adapty docs index: `https://adapty.io/docs/llms.txt`
- Sample app (SDK-team maintained, close to real usage — open it when a docs page doesn't show how the pieces fit together in a real app; take API usage from it, not the sample's app architecture): https://github.com/adaptyteam/AdaptySDK-iOS/tree/master/Examples
