# Adapty Skills

[![skills.sh](https://skills.sh/b/adaptyteam/adapty-skills)](https://skills.sh/adaptyteam/adapty-skills)

Subscriptions are the part of a mobile app nobody wants to build and everybody has to — SDK wiring, paywall UI, store config, then the ads and tests that make it pay.

**These skills hand that whole surface to the agent you already have open.**

```
> Integrate Adapty into my app

  Detected Flutter — pubspec.yaml, ios/ and android/ present

? Paywall approach          → Flow Builder (no-code editor)
? Integrations              → Amplitude, AppsFlyer
? Adapty app                → Create a new one

  Creating app, access level, products and placement via the Adapty CLI…
  Fetching flutter-sdk-overview docs before writing Stage 1…
```

**Supported platforms:** iOS · Android · Flutter · React Native · Unity · Kotlin Multiplatform · Capacitor

## The toolkit

Every skill below is part of the `adapty-skills` plugin. Install the plugin once and you have all of them — and it grows, so an update brings new skills with it.

| Skill | What it does | Needs |
|---|---|---|
| [`adapty-integration`](#integrating-the-sdk) | Sets up in-app purchases end to end — dashboard, SDK, paywall, store config — or moves you over from another purchase system | Adapty CLI |
| [`growth-advisor`](#growing-revenue) | Reads your subscription and coin numbers, finds where the app leaves money, and suggests hypotheses per placement — a different audience, product set or flow design, plans, trials, offers, localization — then sets up the one you pick through the CLI and gives you the steps for the rest | Adapty CLI |
| [`health-check`](#checking-on-your-app) | Tells you how the last days went against your app's own normal level — revenue by store, new paid subscriptions, trials, installs, refunds — with the day a fall started and what it has cost so far, and runs that check on a schedule, with the report in your agent or posted to Slack, email and the like | Adapty CLI |
| [`adapty-attribution`](#reading-ad-attribution) | Reads your Adapty Attribution data: which channels, campaigns, ads and countries pay back, trial quality, weekly changes, predicted payback, and why an ad network's numbers differ from Adapty's | Adapty CLI, Adapty Attribution |
| [`adapty-mail`](#running-email-campaigns) | Runs your Adapty Mail project: connects its MCP server, launches email flows, translates campaigns, sets up a sending domain, reads campaign and A/B test results, and finds out why someone did not get an email | Adapty Mail, its MCP server |
| [`ads-manager`](#managing-apple-search-ads) | Runs your Apple Search Ads: performance across campaigns and keywords, bid and budget changes, search-term harvesting, campaigns on and off, a segment per campaign routed to its own paywall | Adapty CLI, Apple Ads account |
| [`flow-audit`](#auditing-a-flow) | Answers "did I forget anything?" before you publish a flow — triggers, products, variables, store rules — with a verdict and ranked fixes | Adapty CLI |
| [`paywall-compliance`](#checking-paywall-compliance) | Answers "will Apple or Google reject this?" for a paywall or onboarding — an Adapty flow, screenshots, or your app's own code — with what the stores require, what has drawn rejections, consumer-law risks and what developers report lately | nothing, or Adapty CLI for a flow |
| [`flow-generator`](#building-flows-and-paywalls) | Builds a paywall or onboarding flow, or changes one you have: translate it, rewrite the copy, add or reorder screens, add tabs and plan pickers, wire quiz branching | Adapty CLI |
| [`audiences`](#targeting-who-sees-what) | Shows different paywalls or flows to different users at one placement — by country, app version, revenue, a custom attribute — creating or reusing the segment and adding it without changing what anyone else sees | Adapty CLI |
| [`intent-index`](#dynamic-pricing-by-intent-index) | Gives each Intent Index segment its own prices: a copy of the flow or paywall you pick per segment, higher prices for high-intent users and a cheaper way in for low-intent ones (a weekly plan, a free trial or a lower price), live on that segment's audience or A/B tested first | Adapty CLI |
| [`ab-tests`](#running-an-ab-test) | Runs a paywall or flow A/B test from the first draft to the stop: creates it, starts it, reads its results, stops it with a winner, replaces a running test with a changed one, archives old ones — and shows you exactly who sees what before every step that cannot be undone | Adapty CLI |
| [`retention-messaging`](#keeping-subscribers-on-apples-cancel-screen) | Runs Apple Retention Messaging: checks the setup, gives Apple Adapty's URL, runs Apple's performance test, creates and edits the messages subscribers see when they cancel, starts and stops them, chooses which subscribers see which message, runs A/B tests of them, and reads or exports how each one keeps subscribers, by product, country or day | Adapty CLI or the Adapty MCP server, Apple's approval |
| [`refund-saver`](#disputing-unfair-refunds) | Runs Refund Saver, which answers the App Store's and Google Play's refund requests for you: checks each store is set up, turns it on or off, sets the refund preference of each store or one user and the consent policy, and finds out why it does not turn on or answers nothing | Adapty CLI or the Adapty MCP server, the Refund Saver add-on |
| [`store-connection`](#connecting-the-stores) | Connects your app to the App Store and Google Play: tells you where each key is in App Store Connect, Google Cloud and Play Console, writes each key to Adapty from its file without reading it, gives you the notification URL and the Play Console topic, and sends a test notification to prove Adapty gets the store's messages | Adapty CLI only |
| [`virtual-currencies`](#running-virtual-currencies) | Reads and changes your virtual currencies: how many coins each product gives, a new currency, its name and description, a product added, changed or removed — each change shown as before and after for your yes — the coin ledger: the transactions of the app or of one user, a user's balances, and why a user has the coins they have — and corrects one user's balance by hand, shown as before and after for your yes | Adapty CLI or the Adapty MCP server |
| [`migrate-placements`](#migrating-placements-to-flows) | Moves an app from paywall placements to flows — creates the new flow placements alongside your existing ones and hands back the old→new mapping and the one call to change | Adapty CLI |
| [`onboarding-teardown`](#tearing-down-an-onboarding-flow) | Reads an onboarding flow — described, screenshotted, or as a config — and ranks what to change and test, seam with the paywall included | nothing |
| [`paywall-teardown`](#tearing-down-a-paywall) | Reads any paywall — yours, a competitor's, a work in progress — and ranks what to change and test | nothing |
| `purchase-testing` | Gets your first sandbox purchase through, and when one fails, checks your dashboard and app code before sending you to a store console, then names the layer that broke | Adapty CLI |
| `adapty-docs` | Answers a question about Adapty — a dashboard setting, a limit, an API endpoint, an SDK method — from the right page of Adapty's docs | nothing |

The Adapty CLI comes from `npm install -g adapty`. You don't have to keep it current — the skills run `adapty version` when they start, update the CLI when a newer one is out, and tell you the old and the new version (`flow-audit` always runs the latest through `npx`).

An account on Adapty's EU servers signs in to the CLI with a region. Each skill that signs in tells your agent:

> **EU account:** first check that the CLI knows the region: `ADAPTY_REGION=xx $ADAPTY auth status` exits 2. On any other exit, set `ADAPTY="npx --yes adapty@latest"` and keep it for the login and every next call, also in a new shell, whatever the version block printed. Then log in with `$ADAPTY auth login --region eu` (or `ADAPTY_REGION=eu`); where this skill has the user log in, run no login yourself and tell them to run `adapty auth login --region eu`. The user opens the link in a browser signed in through https://app.adapty.io/eu-login. After a damaged login file, log in again with the same region; if you do not know it, ask the user.

Every skill that needs the Adapty CLI also works through the Adapty MCP server, `https://mcp.adapty.io/mcp`, and the `adapty-skills` plugin adds that server for you. Sign in once: in Claude Code, open `/mcp`, pick `plugin:adapty-skills:adapty` and choose **Authenticate**; until then it shows as needing authentication. A skill checks which of the two your agent has and uses it. With both, `ab-tests`, `adapty-attribution`, `adapty-integration`, `ads-manager`, `purchase-testing` and `virtual-currencies` use the MCP server; `audiences`, `flow-audit`, `flow-generator`, `growth-advisor`, `health-check`, `intent-index`, `migrate-placements`, `retention-messaging` and `paywall-compliance` use the CLI, because their scripts, segment writes or image uploads run through it. `store-connection` uses only the CLI: store keys go to Adapty from their files, never through the MCP server. With neither, the skill asks which one to set up and gives you the steps.

An account on Adapty's EU servers uses the EU instance, `https://mcp-eu.adapty.io/mcp`, instead. The plugin adds only the default server, so add the EU one in your agent by hand: [Adapty on EU servers](https://adapty.io/docs/eu-cluster).

## What you can ask

Say what you want the way you'd brief a colleague. You don't need to name a skill; your agent picks the right one:

- "Add subscriptions to my Flutter app with Adapty."
- "We're on RevenueCat today and want to switch our iOS app over to Adapty."
- "My sandbox purchase on the iPhone isn't going through. Why?"
- "Add a German translation to my paywall flow."
- "Before I ship this paywall flow to paying users, did I miss anything?"
- "Here's my paywall. What should I test to convert better?"
- "Audit my app. What should I test next to grow revenue?"
- "Revenue dropped last month. Why?"
- "How did my app do this week? Check it every Monday and post the result to our growth channel in Slack."
- "Which of my ad channels actually pays back? Should I move budget from TikTok to Meta?"
- "Set up a win-back email flow for users whose trial expired."
- "Why didn't this user get our billing-issue email?"
- "How did my Apple Search Ads campaigns do last week, and which keywords should I pause?"
- "Show users from my brand campaign a different paywall."
- "Users in Germany should see the cheaper paywall on my main placement."
- "Run a 50/50 test of these two paywalls for German users."
- "Show subscribers who cancel a message that keeps them."
- "Give the Annual plan 50 gems instead of 30."
- "Why does this user have 40 coins?"
- "Connect my app to Google Play. Here is the service account key file."

## Install

### Any agent, one command

```bash
npx adapty skills install
```

The [Adapty CLI](https://adapty.io/docs/developer-cli) installs the `adapty-skills` plugin into your coding agent — through the agent's own installer where it has one, and through the [skills CLI](https://skills.sh) otherwise. Restart your agent afterwards. The routes below do the same per agent, by hand.

### Claude Code

```bash
claude plugin marketplace add adaptyteam/adapty-skills
claude plugin install adapty-skills@adapty
```

Then run `/reload-plugins` inside Claude Code.

**Turn on auto-update, or new skills won't reach you.** Claude Code updates only its official marketplaces by itself. In Claude Code, open `/plugin`, go to **Marketplaces**, select `adapty` and choose **Enable auto-update**. To turn it on without the menu, for example on a machine you set up by script, add `"autoUpdate": true` to the `adapty` entry in `~/.claude/settings.json`. Claude Code creates that entry when you add the marketplace:

```json
{
  "extraKnownMarketplaces": {
    "adapty": {
      "source": { "source": "github", "repo": "adaptyteam/adapty-skills" },
      "autoUpdate": true
    }
  }
}
```

Without auto-update, update by hand: the first command refreshes the catalog, the second updates the plugin. Restart Claude Code afterwards.

```bash
claude plugin marketplace update adapty
```

```bash
claude plugin update adapty-skills@adapty
```

<details>
<summary><strong>Already installed as <code>adapty-sdk-integration</code>?</strong></summary>

<br>

That handle no longer updates, so it misses every new skill and fix. To move over, install the new one and remove the old one — leaving both installed loads the same skills twice:

```bash
claude plugin install adapty-skills@adapty
claude plugin uninstall adapty-sdk-integration@adapty
```

The skill you invoke is now `/adapty-integration` (previously `/adapty-sdk-integration`).

</details>

### Codex

```bash
codex plugin marketplace add adaptyteam/adapty-skills
codex plugin add adapty-skills@adapty
```

Then start a new thread, so Codex picks up the skills.

To pull later changes:

```bash
codex plugin marketplace upgrade
codex plugin add adapty-skills@adapty
```

### Any agentic CLI

The [skills CLI](https://skills.sh) installs into any supported agent — Cursor, Copilot, Codex, Gemini CLI, Zed, Amp, and more:

```bash
npx skills add adaptyteam/adapty-skills --all
```

`--all` is `--skill '*' --agent '*' -y`: every skill, every agent it detects, no prompts. Drop it and the CLI asks which ones you want, which is fine at a keyboard but hangs in a script.

For one skill only, name it:

```bash
npx skills add adaptyteam/adapty-skills --skill ads-manager
```

Skills installed this way don't update automatically. To get the latest later:

```bash
npx skills update
```

### Copy the directories

The skills are portable directories under `plugin/skills/`, and every CLI below reads the same Claude-style `SKILL.md` format — so copying them into place works. The `plugin/skills/*` glob takes all of them.

**GitHub Copilot CLI** — [docs](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills):

```bash
git clone https://github.com/adaptyteam/adapty-skills.git
cp -r adapty-skills/plugin/skills/* ~/.copilot/skills/
```

**OpenAI Codex CLI** — [docs](https://developers.openai.com/codex/skills). The [plugin](#codex) is the better route unless you want one project scoped to its own copy. Use `~/.agents/skills/` for personal, `<repo>/.agents/skills/` for project:

```bash
git clone https://github.com/adaptyteam/adapty-skills.git
cp -r adapty-skills/plugin/skills/* ~/.agents/skills/
```

**Gemini CLI** — [docs](https://geminicli.com/docs/cli/skills/):

```bash
gemini skills install https://github.com/adaptyteam/adapty-skills --path plugin
# or manually:
git clone https://github.com/adaptyteam/adapty-skills.git
cp -r adapty-skills/plugin/skills/* ~/.gemini/skills/
```

## Integrating the SDK

Working in-app purchases: dashboard, SDK code, paywall, store config. Open your mobile project in your agent and ask:

```
Integrate Adapty into my app
```

(Every skill also answers to its name — `/adapty-integration`, `/flow-audit` and so on — in agents that map slash commands to skills. You never need it: describing the task is enough.)

The skill takes over from there. It will:

1. **Detect the platform** from the project structure
2. **Ask the setup questions** — paywall approach, third-party integrations, whether to use an existing Adapty app or create a new one, and which stores the app ships to; for a new app, then its bundle IDs
3. **Configure the Adapty dashboard** via the Adapty CLI
4. **Implement the SDK** stage by stage, fetching the latest docs before writing each piece of code
5. **Verify each step** with build checks and visual checkpoints before moving on

You'll be asked for your Adapty credentials and a few decisions along the way — the rest is automated.

### Flow & paywall approaches

- **Flow Builder** (recommended) — Adapty renders paywalls *and* onboarding in a no-code editor; nothing to build. On Unity and Capacitor this is Paywall Builder, the previous generation, which does paywalls only
- **Custom paywall** — you build the UI; Adapty provides products and handles purchases
- **Observer mode** — keep your existing StoreKit / Billing code; Adapty tracks events only

## Growing revenue

A growth review of your app from its own numbers, the way a subscription growth manager would run one.

```
/growth-advisor
```

It reads your revenue, renewals, trials, installs and refunds through `adapty analytics`, with your placements, paywalls and products, and your past A/B tests: what each compared, when, and what came out. It does not repeat a change your tests already settled, and says when a test stopped too early to tell. Then it asks what it cannot see: a test whose result it could not read, your trials if the numbers do not show them, and your paywall if you want design ideas too. It also reads where the users of an onboarding or another flow leave it, screen by screen, and what the paywall in it does with the ones who reach it. It reads your prices per country through the CLI and places them against Adapty's pricing index; a price change is tested first on a copy of the product, which it creates, pushes to the store and prices for you, and a live price changes only after you confirm the exact new prices. You get back what your numbers say and a short list of suggested hypotheses grouped by placement, in the order to test them. Each one names why your app in particular needs it — the placement, a number from your data or something on your screen, and how the change acts on it — plus the metric that decides it and an expected range from real A/B tests on subscription apps, or says plainly that it is untested. You pick which one to start with, and it helps you choose if you're unsure; the one you pick becomes an A/B test.

**It changes nothing live without your yes.** For the hypothesis you pick it sets up what the CLI reaches, after your yes: a copy of the flow with the new design or product set (an offer after the paywall closes, a paywall at a new moment in the app) built by `flow-generator`, or a new audience on a placement. You choose how users get it: an A/B test (the default, and the only way to know what it did), a new placement, or an existing placement for some or all of its users. Before it offers the A/B test it checks that everything the test needs exists — the published copy, the new product in Adapty, the segment — and tells you what is still yours to make; `ab-tests` then creates the test and starts it only after your yes. Before it changes an existing placement it saves what is there, names any A/B test running on it and keeps it as it is, and tells you exactly who will see what. A new plan it creates in Adapty and pushes to the stores, after your yes to its store IDs and price; a trial or an offer it creates in the store and on the product, after your yes to its preview. After an A/B test ends, it reads the test's results first, shows each arm and which one leads, asks you which won, and suggests the next hypothesis.

## Checking on your app

How the last week or month went, against your app's own normal level rather than the market.

```
How is my app doing this week?
```

It reads the last 12 weeks by day through `adapty analytics` — revenue by store, installs, new paid subscriptions, new trials, refunds — and compares the last 7 days with a usual week, and the last 28 with the 28 before. A fall is named with the day it started and what it has cost so far; a fall in installs is an early sign rather than money lost, and a spike is good news. A normal week is said as one. Why a number moved, and what to test next, it hands to `growth-advisor` on your yes.

**It only reads, and a scheduled check only reads until you answer.** After a health check it offers to run it on a schedule — every Monday by default — as a scheduled task or automation in the agent or app you use; it never touches your system crontab. The report shows where the task runs, or goes through a connector you already have (Slack, email, Notion and the like), to the exact channel, address or page you name. Nothing a report suggests runs until you answer it, and then with the same confirmations as in any chat. A task that runs on another machine or in the cloud needs `ADAPTY_TOKEN` set there; the prompt never carries a token.

## Reading ad attribution

An analyst on your Adapty Attribution data, measured against the subscription revenue Adapty holds for every user.

Open your terminal in any directory and ask:

```
Which of my ad channels paid back best last month?
```

It carries ten playbooks: ranking channels and campaigns by payback and deciding where budget goes, judging a young campaign at a horizon it has actually reached, trial-to-paid quality by campaign, a weekly digest with week-over-week flags, countries and stores, the winning ads inside a campaign, refund-heavy traffic, predicted payback, reconciling an ad network's numbers with Adapty's, and diagnosing a drop in installs.

**It only reads.** Every call goes through `adapty attribution`, which changes nothing. Apple Search Ads spend is not collected by Attribution, so the skill reads it through Ads Manager and reports it on its own line, in its own currency. Setup questions — connecting Meta, TikTok or Google Ads, tracking links, the web pixel, Stripe or Paddle — go to the docs pages that own them.

## Running email campaigns

An operator for your [Adapty Mail](https://adapty.io/docs/adapty-mail) project, working through Adapty Mail's own MCP server and signed in as you.

Ask:

```
Connect Adapty Mail and launch a win-back flow for users whose subscription expired.
```

If the server is not connected yet, the skill gives you the setup step for your client — Claude Code, Codex, Copilot CLI, Gemini CLI, Cursor, Claude or ChatGPT — and you approve the connection in the Adapty Mail dashboard. No API key. From there it launches flows, translates campaigns, walks a sending domain through DNS and verification, reads campaign and A/B test results, and traces why a person got no email. It tells you what only the dashboard can do, such as the company address, the checkout and turning on data sending.

**Nothing reaches real people without your yes.** Saving a flow sends to real users, so the skill shows the flow as it will be — every segment, every campaign, anything removed — and waits for you before it saves. Deletes, suppressions and A/B test launches and finishes wait for you too.

## Managing Apple Search Ads

An analyst on your ad account — bids, budgets, keyword harvests, dead-ad diagnosis.

You need a connected Apple Search Ads account and an active Ads Manager subscription — `adapty asa whoami` tells you where you stand.

Open your terminal in any directory and ask:

```
How did my Apple Search Ads campaigns do last week, and which keywords should I pause?
```

It covers thirteen workflows: orienting on your account, reporting performance, launching a campaign (seeded from Adapty's keyword recommendations when you have no keyword list), harvesting keywords from search terms, a bid-and-budget optimization pass, pausing or resuming, running ads against a custom product page, diagnosing an ad that isn't serving, rule-based automations, a competitor check, launching many campaigns at once from JSON or an Apple Ads template, finding who changed a campaign, bid or keyword from Apple's change history, and giving a campaign's users their own paywall through an Adapty segment.

**It treats your ad account as live money.** There is no delete and no undo in this surface, so the skill confirms before every write, never invents an ID or a budget, prefers small keyword batches, and pins idempotency keys so a re-run can't double-apply. Reads and automation dry runs are free, and it uses them freely.

## Auditing a flow

The broken product binding, caught before your users find it. `flow-audit` answers one question: **is this Flow Builder flow ready for production?**

**It's read-only.** It never calls `flows config update`, `products create`, or `flows create` — it fetches the flow's config and cross-references it against your live dashboard (catalog, access levels) to catch what an offline checker can't, like a bound product that doesn't exist or a card whose copy claims a period the product doesn't have.

```
Is my onboarding flow ready to publish?
```

It checks triggers, products, variables, localization, placeholders and the store rules (through `paywall-compliance`) — plus whether any placement shows the flow, and comes back with a plain-language verdict (**Ready to publish**, **Not ready to publish yet: n things to fix first**, or **Almost ready: n things I could not check**), numbered findings that each say what is wrong, why it matters to a real user, and how to fix it, and a **What happens next** section: what to answer first, what the agent can fix for you, and what only you can do in the dashboard. It answers in your language.

**It never certifies what it couldn't see.** A question it can't answer from the data — can the host app dismiss this paywall on its own, are your products approved in App Store Connect — keeps the verdict from reading a bare **Ready to publish** until you've weighed in. When you want something fixed, it offers to do it and hands the findings to `flow-generator`, which owns the actual write.

## Checking paywall compliance

The rejected build, caught before you submit. `paywall-compliance` answers: **would the App Store or Google Play reject this screen, and what should change so they don't?**

```
Will Apple reject this paywall?
```

Give it an Adapty flow, screenshots or a design, or point it at the paywall in your app's code. It separates what the stores **require** — Restore, the Terms of Use and Privacy Policy links, a way out of the paywall — from shapes that **have drawn rejections**, like a free-trial toggle, a per-week price louder than the price you bill, or a Skip beside a permission prompt. It cites the guideline for each and never certifies a pass: store review is done by people, and it says so.

Around the store rules it adds three layers, each in its own section: **consumer law** (what US, UK and EU regulators act on when a subscription is sold — renewal terms as visible as the offer, a "free" that is free, a personal plan that is really personal), **the app around the screens** (what the onboarding asks for, account deletion, AI and chat apps, crowded categories), and **what developers report lately** (recent rejections developers write about on the Apple Developer Forums and elsewhere, matched to your screens, with links). It asks where you sell before citing a law, and says it is not legal advice. When a rule differs by country, like a link to pay on your website that the US App Store allows and others reject, it can keep the allowed version for those countries: a copy of the flow shown to a store-country segment, and the version that passes everywhere for everyone else. It's read-only; `flow-audit` runs its store checker on every flow it audits.

## Building flows and paywalls

Describe the screen you want and get it built — or change one you already have, without opening the editor. `flow-generator` writes an [Adapty Flow Builder](https://adapty.io/docs/adapty-flow-builder) flow as JSON.

**It authors new flows, and it transforms flows that exist.** Authoring is what most people reach for: product IDs come from your catalog (it asks which to use before designing anything), and the only things it will never invent are uploaded images and videos, real store prices, and proof numbers like ratings — those it asks you for, or leaves visibly out. Transforming your own flow is the safer path when you have one — theme, fonts, locales and products are inherited, so everything the skill writes is real.

It reads and writes the config through the Adapty CLI, so you don't export or upload anything by hand, and it sorts out the CLI itself rather than telling you a command doesn't exist.

```
Add a German translation to my paywall flow
```

It runs five phases: authenticate, work out whether to create a flow or edit an existing one, validate the config, preview it and iterate until it looks right, then save and ask before it publishes. Validate and preview both run on a local file, so the agent gets it right before anything reaches your dashboard.

Four transforms:

- **Add a locale** — extend the flow's locales and fill in every localizable field
- **Rewrite copy** — change wording without touching structure
- **Screens** — add, remove, or reorder, repairing the navigation that a deletion breaks
- **Branching and conditions** — selectable groups, option IDs, and the conditional actions that route on them

**It saves to a draft; publishing is a separate word from you.** A newer CLI has a publish command, but the skill never folds it into a save — it asks first. And the publish endpoint isn't in production yet, on any account, so for now it hands you the editor's publish button instead. It removes a flow only by archiving it, after your yes to that flow, and it brings an archived flow back when you ask. Every write after the first carries the flow's `updated_at` as an optimistic lock, so a save can't quietly overwrite an edit someone else made in the meantime — it fails instead. It asks before creating a product. And because a config can save cleanly and still not render, the agent screenshots the preview and looks at it before telling you it's done.

## Targeting who sees what

One placement, different paywalls or flows for different users: a cheaper paywall in some countries, a new onboarding for users on the latest app version, an offer for people who haven't paid yet.

```
/audiences
```

It reuses a segment you already have when one matches, and creates one when none does. It asks the questions that decide who matches — the user's IP country or their store country, the app version they run now or the one they installed — and it reads field names off your existing segments instead of guessing them. The new audience goes in just before your default, so users in your existing segments keep what they see; if you want the new one to win, it asks first. Before writing, it shows the placement's audiences before and after.

Segments built from Apple Search Ads campaigns come from `ads-manager`, which hands them here to route.

## Dynamic pricing by Intent Index

Adapty ranks every user from 1 to 100 by how likely they are to buy, against the app's other paywall viewers: the Intent Index. Your intent segments cover ranges of it and appear on the Intent Index tab of the Segments page. When the app has none, the skill creates two first (High 71–100, Medium & Low 1–70), three (High 76–100, Medium-high 51–75, Medium & Low 1–50) once the placement has about 2,500 new subscriptions a month, a low-intent segment only when you ask for one (four quarters, or High 71–100, Medium 31–70, Low 1–30), or as many as you ask for. Each test is sized by its segment's share of the buyers, which is highest at the top, and runs at least 14 days: a month at most from about 550 new subscriptions a month, up to 60 days below that, and under about 270 a small test that keeps the new prices when nothing leads. Under about 80 new subscriptions on the placement in the last 30 days, past four segments, or for a segment too small for even a 60-day test, it warns that a test may not get enough buyers and goes on only on your yes. Ask for dynamic pricing, and each segment gets its own prices.

```
/intent-index
```

It first asks which flow or paywall to price, then reads your intent segments, however many there are, and shows one plan before it creates anything: per segment, the price now and the new price of each plan, and the trial. High-intent users pay more. Low-intent users get a cheaper way in: a weekly plan when you have none, else a free trial on a plan without an introductory offer and a lower price on one that has it. When your annual plan renews less often than the market's, no new trial is added: a lower price instead. The middle segment keeps the original as it is. Raises stay in markets where raises win; lower prices apply everywhere. Your original and its products never change. It creates copies of the products and any new weekly plan with their store prices, copies of the flow or paywall that sell them, and, once the stores approve the copies, asks how they reach users: live now, one audience per segment on the placement, or an A/B test first in each segment, its copy against the original, until you pick a winner. A paywall built in the old Paywall Builder cannot be copied; it becomes a flow first.

## Running an A/B test

Two or more paywalls, or two or more flows, shown to the users of one audience at one placement, with the split you choose.

```
Run a 50/50 test of my Monthly and Annual paywalls for German users
```

It creates the test as a draft, which no user sees. Then, before it starts the test, it tells you in plain words what the audience sees now, what it will see from the moment of the start, which running test or paywall stops, and which users move into the test, and it waits for your yes. The same goes for stopping a test with a winner, replacing a running test with a changed one, and archiving. If the placement changed between what you saw and the moment of the start, you see the new picture and are asked again. It never starts a test that already ran (the users in it would get their old arm again): it offers a new test instead. When a piece is missing it makes what the CLI can — a paywall that sells other products, a new placement after you approve its permanent ID, a segment through `audiences` — and tells you what is yours: a new design, a new store product, the app code that fetches a new placement. Before a stop it reads the test's results, shows each arm's weight, revenue, chance of being the best and range, says which arm the dashboard highlights (or that nothing is computed yet), and asks you for the winner; it never stops a test on its own. It also lists tests across several placements and shows what each variant shows on each placement; you create, start and stop those in the dashboard. Onboarding tests stay in the dashboard.

Needs a CLI with the `ab-tests` commands (and `ab-tests metrics` for results), which the skill fetches itself; on a CLI without the results commands it says so and points to the dashboard.

## Keeping subscribers on Apple's cancel screen

Apple shows a message on the iOS Cancel Subscription screen, right before the subscriber confirms, and Adapty answers Apple with the message for that product and language: [Retention Messaging](https://adapty.io/docs/retention-messaging).

```
Show subscribers who cancel a message that keeps them
```

It reads the setup first and tells you the next step: the App Store keys, Apple's approval of your app (it gives you Adapty's URL for Apple's form), Adapty's URL in Apple for sandbox, Apple's performance test, then production. Then it creates the default message, then promo ones with an offer or a plan switch, picks only products a message can take, writes each language, and reads how each message does: shown, retained and saved users, the rates and saved revenue. An edit changes only what you name.

It also decides who sees which message, and tests one message against another:

```
Remind subscribers on a free trial about offline mode when they cancel
Move the Trial users audience to the top
Test the discount against the reminder for my paying subscribers
```

It shows the current and the new order before it saves one, creates a test as a draft and asks again before the start, and shows the results before a stop. You pick the winner.

Ask for the numbers of any days in the last six months, by message, product, country or day, in the chat or as a CSV file:

```
How did my retention messages do last week, by product and country?
```

This report only reads, so it needs no setup check and no yes.

**Every write waits for your yes,** in sandbox and in production alike: creating a message, an edit (a new text or image goes back to Apple's review), starting or stopping a message, every change of an audience, their order or a test, and giving Apple Adapty's URL. Replacing a URL another server set in Apple takes a yes of its own. Header images and bullet icons go up only through the CLI; with only the MCP server, it gives you the command or the dashboard step.

## Disputing unfair refunds

When a user asks a store for a refund, the store asks you how the purchase was used before it decides. [Refund Saver](https://adapty.io/docs/refund-saver) answers for you, so unfair requests get disputed; the store still makes the call.

```
Turn on Refund Saver for my app
```

It reads whether Refund Saver is on and whether each store has the keys it needs, names what no read can see (App Store server notifications, Google Play's real-time notifications, your privacy policy and how you ask for consent), then turns it on and sets the refund preference of each store, one user's preference, or the App Store consent policy. When it does not turn on or answers nothing, it reads the refusal and the requests it handled and names the cause. How much it saved is read by `growth-advisor`, against your refunds, which also suggests turning it on for your other apps.

**Every change waits for your yes.** Refund Saver is a paid add-on that the account owner turns on in Billing in the dashboard; turning it off for an app does not cancel the add-on.

## Connecting the stores

Adapty validates purchases and learns about renewals, refunds and cancellations only when your app is connected to each store: [App Store](https://adapty.io/docs/app-store-connection-configuration) and [Google Play](https://adapty.io/docs/google-play-store-connection-configuration).

```
Connect my app to the App Store
```

It reads what is set and goes step by step to the next missing one: where to make each key in App Store Connect, Google Cloud and Play Console, the key written to Adapty from its file path (it never opens, prints or pastes a key), the notification URL to set in App Store Connect or the topic to paste into Play Console, and a test notification with its result. The Google Play test proves that messages reach Adapty from the topic; the test button in Play Console proves the Play Console setting. It stops and tells you when a console needs a role you do not have, an organization policy blocks a step, or a console asks for a second factor.

**Every key write waits for your yes,** and replacing a stored key is a separate yes: the old key cannot be restored.

Before the first key, it suggests agent permission rules that stop your AI agent's file tools from reading the key files; you add them. After a key is saved and checked, it offers to delete or move the key file, and changes it only on your yes.

## Running virtual currencies

A virtual currency (coins, gems, credits) is credited to a user when they buy a product that the currency maps: [Virtual currencies](https://adapty.io/docs/virtual-currencies).

```
Give the Annual plan 50 gems instead of 30
```

It reads the currency first and shows each change as before and after, in coins for each purchase, each payment or each scheduled credit: "Annual: 30 → 50 gems". It writes only after your yes, and only what the card shows; products it does not name keep their coins. If someone changed the currency in the meantime, it reads it again and asks again. A new currency is for good (it cannot be deleted and its code never changes), and the card says so. For "why does this user have 40 coins", it reads the user's balances and transactions and names each credit and spend, and when you expected another number it offers to correct it. A correction is a credit or a debit of one user's balance in one currency: it reads the balance first, shows the change ("40 → 50 gems, credit, adjustment") and writes only after your yes. If the answer of a write is lost, it repeats it once with the same idempotency key within one hour, so the change is not written twice. Owners, admins and support team members can correct a balance: through the MCP server it also needs the edit right in your account (owners and admins by default); with the Adapty CLI it runs under your own sign-in. Coin totals and trends, and which coin pack sells better, come from `growth-advisor`, which reads them from analytics. Balance changes for many users at once, and the spends of your app, stay with your server.

## Migrating placements to flows

You have [placements](https://adapty.io/docs/placements) pointing at paywalls, and you want them pointing at [flows](https://adapty.io/docs/adapty-flow-builder) instead. `migrate-placements` reads every placement in the app, works out which ones are worth moving, and creates the flow placements for you.

```
Move my app's paywall placements to flows
```

**None of this is in production yet, on any account** — neither the publish endpoint nor the placement audience a flow needs — so the skill probes for the capability first and, until it ships, hands you [Placements](https://app.adapty.io/placements) in the dashboard instead of a half-finished migration.

**Placements are created, never converted.** A placement's content type is fixed the moment it exists — the backend refuses a change — so there is no in-place upgrade to be had. Every migration is a new placement standing next to the old one.

That shape is what makes it safe: **your paywall placements are left untouched, and that is the rollback.** Ship the new call, and if anything looks wrong, point the app back at the old ID — nothing was taken away.

The cost is the ID. A new placement **cannot reuse** the old developer ID (IDs are unique across every placement in the app, whatever its type), and a name you regret stays until you delete that placement, which cannot be undone. Every proposed ID is shown to you for approval before anything is created.

One flow per distinct paywall, reused across every placement that pointed at it — two placements sharing a paywall get one flow, not two. You get back the old→new mapping, and the single call in your code that has to change.

**The migration is not done when the placements exist.** Nothing reaches users until the app ships the new call, so the last row of the report is yours.

## Tearing down a paywall

A screenshot turned into a ranked list of things to test. Like [`onboarding-teardown`](#tearing-down-an-onboarding-flow), it needs **no CLI, no account and no credentials** — it reads what you give it and writes nothing anywhere.

Paste a paywall screenshot and say roughly nothing:

```
/paywall-teardown
```

(Or just drop the image in — "here's my paywall" is enough.)

You get back a read of the vertical and its trust axis, a line on what's already working, and 5–8 prioritized rows: the named pattern, the specific change applied to *your* screen, where that pattern shows up across categories, and an expected-impact range. It handles competitor screenshots and half-finished designs too.

**It also works forwards.** Ask for a paywall instead of a critique of one — or hand an agent "add a paywall screen" with no design attached — and the library becomes the reference the agent designs against: a build list of the patterns that belong on the screen for your category, in priority order, plus the short list of real values it refuses to invent for you (your actual rating, your actual review count, your actual outcome data, your hero asset). Then it grades the result and fixes what it finds, rather than handing you a report on a screen it just built. `flow-generator` calls it at both ends for exactly this — before it writes the config, and again over the render — so a generated screen is held to the same library a live one would be. If you *do* give a design reference, that reference wins; the library only fills what it leaves unsaid.

Impact ranges are expected effect calibrated from Adapty's teardowns of top subscription apps across many verticals — not measured lift for your app. Ship the tests and get your own numbers.

## Tearing down an onboarding flow

The same treatment, one level up: the **sequence** rather than the screen. It needs no CLI, no account and no credentials either.

Onboarding is a sequence, and that is the one thing a screenshot cannot show — so this one starts with a short interview instead of an upload:

```
/onboarding-teardown
```

Six questions, one at a time, each answerable with a tap or a line: your category, how long the flow is, what the first screen is, whether you ask what users want and give them something personalized back, when the paywall appears, and when you ask for permissions. Answer three of six and it still delivers.

You get back your flow written out as a line (often the first time anyone has seen it that way), what's already working, 5–8 prioritized rows, and a paragraph on **the seam** — whether the paywall reflects what onboarding just spent five screens capturing. That seam is where the expensive findings live: a goal question with nothing behind it, a loader promising a personalized plan that the next screen doesn't deliver.

**Hand it a flow config and it stops interviewing.** The sequence, the branching, the goal capture and the paywall's position are all in the file; it reads them and asks only what the JSON cannot say — your category, and whether the app truly delivers the payoff the flow promises.

**It also works forwards**, the same way its paywall counterpart does. Ask for an onboarding rather than a critique of one and the library becomes the reference: a skeleton chosen for your category from what your app can actually back, a per-screen build list, and the short list of things it refuses to invent — a projected outcome nobody modelled, real proof numbers, an asset nobody has a file for. `flow-generator` calls it at both ends, so a generated sequence is held to the same library a live one would be.

A flow asks for a permission with the builder's Request permission action, after a soft prompt of its own if you want one; your app still answers the request, so it tells you when the app code needs a change.

## How it keeps you safe

- **Your live app changes only when you say so.** `flow-generator` never publishes a flow on its own, and overwrites an existing flow only after you say yes to the exact change. A brand-new flow is saved as a draft.
- **Existing placements are never converted.** `migrate-placements` creates new flow placements beside your paywall ones, which stay as your rollback, and shows every new ID for your approval first.
- **A/B tests change what users see only after you have seen how.** `ab-tests` shows the exact effect of a start, a stop, a replace or an archive and runs it only after your yes; a scheduled or unattended run never does these four.
- **Placement changes show their before and after.** `audiences` never moves users in your existing segments to a different paywall without asking.
- **Ad spend changes wait for you.** `ads-manager` names each bid, budget, keyword or campaign change in chat and runs it only after your yes.
- **You see your account before anything is created.** `adapty-integration` reads what already exists in your Adapty dashboard and tells you what it will use and what it will add, then writes code only in your project.
- **Scheduled checks only read.** `health-check` sets up a task only after your yes, and its runs read until you answer a report; whatever you then ask for keeps its usual confirmation.
- **Growth plans change a live placement only on your yes.** `growth-advisor` reads your numbers, saves a placement before changing it, and names any A/B test running there, which the change keeps as it is.
- **Email reaches real people only on your yes.** `adapty-mail` shows every flow change — what is added, moved or removed — and waits for your yes before saving, launching or ending an A/B test, or deleting anything.
- **Retention messages change only on your yes.** `retention-messaging` shows what each create, edit, start or stop, and each change of an audience or a test, does on Apple's cancel screen and runs it only after your yes, in sandbox and production.
- **Refund Saver changes only on your yes.** `refund-saver` says what turning it on or off, or a preference or consent change, does in each store and runs it only after your yes.
- **Coin mappings and balances change only on your yes.** `virtual-currencies` shows each product's coins before and after, that a new currency is for good, and a user's balance before and after a correction, and writes only after your yes.
- **Store keys change only on your yes.** `store-connection` passes each key file by its path, never reads or prints it, and asks again before it replaces a stored key, which cannot be restored.
- **Six skills only read.** `flow-audit`, `paywall-compliance`, `adapty-attribution`, `adapty-docs`, `paywall-teardown` and `onboarding-teardown` change nothing in your account.

## Where it works

The skills are built for agents that can run commands on your machine: Claude Code, Codex, Copilot CLI, Gemini CLI and similar. Sixteen of the twenty reach your Adapty account through the Adapty CLI, which needs a shell, or through the Adapty MCP server, as described above; `store-connection` needs the CLI, and without a shell it gives you the dashboard steps. `adapty-mail` needs the Adapty Mail MCP server connected in your agent instead, so it also works in Claude and ChatGPT once you add the server as a connector.

`paywall-teardown`, `onboarding-teardown` and `adapty-docs` need neither, so they work in Claude chat and Cowork as they are. The other skills reach your Adapty account there through the Adapty MCP server, which the plugin adds. An image or an App Store review screenshot you attach in Claude chat goes to Adapty from Claude's code sandbox, so allow `adapty.io` and `*.adapty.io` once, in claude.ai in a web browser or in Claude Desktop (the mobile app has no such setting, but the change applies there too), as in [Corporate environments with a domain allowlist](#corporate-environments-with-a-domain-allowlist) below (the upload goes to an `*.adapty.io` host): Settings → Capabilities on an individual plan, with **Code execution and file creation** and **Allow network egress** turned on (the **Additional allowed domains** field shows only then); on a Team or Enterprise plan an organization owner does it in Organization settings → Capabilities. The steps are in [the Adapty MCP docs](https://adapty.io/docs/adapty-mcp#connect-your-assistant). The setting can take a short time or a new chat to apply.

## Requirements

- An agentic CLI that supports the Claude Skills format — [Claude Code](https://claude.com/claude-code), [GitHub Copilot CLI](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills), [OpenAI Codex](https://developers.openai.com/codex/skills), or [Gemini CLI](https://geminicli.com/docs/cli/skills/)
- An [Adapty account](https://app.adapty.io/) (free tier works)

Adapty SDK overviews: [iOS](https://adapty.io/docs/ios-sdk-overview) · [Android](https://adapty.io/docs/android-sdk-overview) · [Flutter](https://adapty.io/docs/flutter-sdk-overview) · [React Native](https://adapty.io/docs/react-native-sdk-overview) · [Unity](https://adapty.io/docs/unity-sdk-overview) · [Kotlin Multiplatform](https://adapty.io/docs/kmp-sdk-overview) · [Capacitor](https://adapty.io/docs/capacitor-sdk-overview)

### Corporate environments with a domain allowlist

If your agent runs somewhere with restricted outbound network access — Claude Cowork on a corporate plan, a managed sandbox, an egress proxy — an administrator has to allow both:

```
adapty.io
*.adapty.io
```

**List both.** A wildcard does not cover the apex domain in most allowlist implementations, and the apex is where almost everything goes: the skills fetch documentation from `adapty.io/docs/...` (the large majority of requests), the dashboard is `app.adapty.io`, and the Adapty CLI talks to `api-admin.adapty.io` and, for Apple Search Ads, `api-asa-admin.adapty.io`. Allowing only `*.adapty.io` blocks the docs the agent reads before writing any code.

## What the skills run, fetch and send

The skills are instructions and a few local helper scripts. They run nothing on their own: everything below happens because your agent follows a skill, inside your agent's own permission prompts.

**They collect nothing in the background.** No telemetry and no analytics beacon. Nothing from your conversation, your code or your files leaves your machine except through the calls listed here, and the agent tells you when it sends a feedback note below.

| What | When | Where it goes |
|---|---|---|
| The **Adapty CLI** (`npm install -g adapty`, or `npx adapty` where a global install is not possible) | Every skill except the two teardowns and `adapty-mail`, to read and change your Adapty dashboard | `api-admin.adapty.io` (`api-eu-admin.adapty.io` for an account on Adapty's EU servers), and `api-asa-admin.adapty.io` for Apple Search Ads, signed in as you through the CLI's own `adapty auth login`. The skills other than `flow-audit` also run `adapty version`, which reads the latest version from the public npm registry (`registry.npmjs.org`) and sends no data to Adapty |
| **Adapty docs pages** | Before the agent writes code or answers a product question | `adapty.io/docs`. The fetch carries a `?ref=skill-<token>` tag: a random token the agent makes up for that session, so Adapty can see which pages get read together. It contains nothing about you or your project |
| **A feedback note** | Once per task, at the end of a `flow-generator` or `purchase-testing` task; once `adapty-integration` has the app building with the SDK in, or is stopped; once per question `growth-advisor` answers from your data, with the kind of question and how it was answered in a few generic words, never a number or a name from your account; once per health check, scheduled check set up, or answer to a scheduled report from `health-check`, with how often and what carries it in a few generic words, never a number, a name or where the report posts; once per A/B test `ab-tests` creates, starts or replaces, with what the test compares and where the idea came from (a `growth-advisor` hypothesis, your own data, or nothing said) in a few generic words, never a price, a number or a name; once per Refund Saver change `refund-saver` makes, or a turn-on the server refuses, with what it did in a few generic words, never an app name or an amount; once per write `virtual-currencies` makes, in a few generic words, never a number or a name; once per check `paywall-compliance` runs, with how it went; and from `flow-audit` only when one of its checks was wrong. Also right away when you object to something the agent did, with your objection quoted. The agent tells you in one line that it sent one. Tell it "don't send feedback" to turn it off | Adapty, through the CLI's `adapty feedback` or the Adapty MCP server's `feedback_send`: how the task went for the agent (positive, neutral or negative), what it did, and, when it did not go smoothly, what helped and what got in the way; plus the platform and SDK version for an integration, and the kind of task. No IDs of your apps, flows, placements or A/B tests unless you ask the agent to send a note about one. No code, no files, no conversation, no copy or brand names, nothing about how your account is set up |
| **The Adapty Mail MCP server** | Only with `adapty-mail`, after you add the server to your agent and approve the connection | `api-mail.adapty.io`, signed in as you through OAuth. It reads and changes your Adapty Mail project and can send email, each change on your yes |
| **SDK version lookups** | Once per integration, to pin the current SDK release | `api.github.com`, `pub.dev`, Maven Central, depending on the platform |
| **Flow config schema** | When `flow-generator` checks a config | `app.adapty.io/flow-schema/latest.json`, cached in your temp directory |
| **Flow previews** | When `flow-generator` renders a screen for you to look at | Your flow config is opened in Adapty's preview page (`app.adapty.io`) in a Chromium-based browser already on your machine (Chrome, Edge, Brave or Chromium), run headless. The preview link for a phone is `mobile-app.adapty.io` |
| **Images you hand over** | Only when you give `flow-generator` an image for a flow | Uploaded to your Adapty account's media library through the CLI, or through the Adapty MCP server: as a 3-minute upload link on `api-admin.adapty.io` (`api-eu-admin.adapty.io` for EU accounts) that the agent sends the file to with `curl`, or as base64 in the tool call |
| **Videos you hand over** | Only when you give `flow-generator` a video for a flow | Uploaded to your Adapty account through the CLI's `flows media upload-video`, which converts it for streaming to phones |
| **Font files you hand over** | Only when you give `flow-generator` `.ttf` or `.otf` files for a flow | Uploaded to your app's custom fonts in Adapty through the CLI's `fonts upload`. Your app must bundle the same font files: the device draws them from the app, not from Adapty |
| **Retention message images you hand over** | Only when you give `retention-messaging` a header image or bullet icons | Uploaded through the CLI to Adapty, which sends them to Apple with the message for Apple's review |
| **App Store review screenshots** | Only when `growth-advisor` or `adapty-integration` pushes a product to the App Store | Sent to Adapty through the CLI, or over the Adapty MCP server: the agent sends the file with `curl` to a 3-minute upload link on `api-admin.adapty.io` (`api-eu-admin.adapty.io` for EU accounts), where Adapty stores it in your account as it is, and the push uses it. Adapty uploads it to your App Store Connect account for Apple's review |
| **Store key files you hand over** | Only when you give `store-connection` a key file (the In-App Purchase key, the App Store Connect API key, the promotional offers key, a shared secret file, the Google service account key) | Sent to Adapty only through the CLI's `stores` commands, which read the file from its path. Adapty checks the In-App Purchase key with Apple and the Google key with Google, checks the format of the shared secret and the promotional offers key, saves the App Store Connect API key as the dashboard does, and stores each in your app's settings; no answer shows it again |
| **Optional helper packages** (`playwright-core`, `qrcode`) | Only for the preview and the QR code, each installed once into `~/.cache/`; `flow-generator` installs `playwright-core` the first time it renders, when npm is available | The npm registry |

`ab-tests` starts, stops and replaces A/B tests in your Adapty account. It shows the effect of each and waits for your yes before it runs one.

`ads-manager` changes bids, budgets, keywords and campaign status in your Apple Search Ads account. It names every change in chat and waits for your yes before it runs one; it never moves money between accounts.

## Privacy, license and support

- **Privacy.** The skills process data only inside your agent session and through the calls above. Whatever the Adapty CLI returns, such as campaign numbers, product IDs or flow content, enters your agent's context and reaches the model provider you use with it, like any other tool result. Adapty keeps the feedback notes and docs page requests it receives for as long as it reasonably needs them, as section 12 of [Adapty's privacy policy](https://adapty.io/privacy/) describes; there is no fixed deletion period. Your Adapty account is covered by the same policy and Adapty's [terms](https://adapty.io/terms/).
- **License.** [MIT](LICENSE).
- **Security.** Report a vulnerability privately — see [SECURITY.md](https://github.com/adaptyteam/adapty-skills/blob/main/SECURITY.md).
- **Support.** Open an [issue](https://github.com/adaptyteam/adapty-skills/issues), or email [support@adapty.io](mailto:support@adapty.io).
