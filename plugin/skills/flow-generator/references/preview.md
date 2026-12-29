# Rendering a config, and what a render cannot tell you

`SKILL.md` phase 4 owns the loop. This file owns the evidence: why each rule exists, what the
render is blind to, and what to do when it fails. Read it when a render surprises you.

## Why the URL is not for reading

**Fully local**: no `--app`, no flow id, no auth, no network, no save. The whole config rides in
the URL fragment, so this works on a file you have not written anywhere. It accepts either a
`config get` envelope or a bare config; `screens` must be an array.

**Never print or read the URL.** It is thousands of characters of gzipped base64 — 6,349 for a
56KB config, ~113K for a 668KB flow — and it carries zero information you can act on. On a TTY the
command opens a browser and prints nothing else. **Piped without `--json` it prints the bare URL**,
which is the form you want.

**Do not add `--json` here.** It prints `{"render_url": "…"}`, an object — not the URL. Captured
into `$URL` and handed to Chrome, it silently screenshots the browser's new-tab page, which passes
for the paywall at a glance. Use the bare form:

## What the screenshot is evidence of

**What this catches, precisely.** It catches the class no structural check can see: wrong
spacing, a magic-number indent, a detached element, a state that is silently wrong. It does
**not** subsume [Verify](../SKILL.md#verify) — the tab-group defect in trap 10, injected into a known-good
config, still renders. It loses a selected-tab highlight and nothing
else, which is visible to someone who knows what the screen should look like and invisible to
any "did anything draw" test. The structural rows catch them for free; keep walking them.

## Comparing against a reference image

**If the user gave you a reference image, compare against the image — not your memory of it.**
Save the attachment to a file the moment you receive it, and re-open it beside every render you
take. A description you wrote after one look is not the reference: building from one gets a rail's
*width* right to the pixel and its *continuity, colour order and last-row rail* wrong, none of
which is visible without the two images side by side. If the image
has already dropped out of context, it is recoverable — user attachments are stored base64 in the
session transcript (`~/.claude/projects/<project>/<session>.jsonl`, blocks with
`"type":"image"`) — so extract it rather than guessing again.

Comparing means *measuring*, not glancing. [`render-measure.py`](render-measure.py) does it for either image —
`--row Y` for widths, `--column X0:X1` for painted runs and the gaps between them, and
`--scale <image-width>:<device-points>` to convert a reference's pixels into the numbers you put in
a config.
It confirms a width the eye insists is too narrow, and finds the defect the eye misses — a 14px
break between connector and chip.

**A mockup that shows a device frame needs its screen bounds located before any of that**, and
fractional coordinates read off the picture are worthless until you have them. Find them from
**row means across the phone's width**, not from a single column: a column through the artwork
hits dark glyphs and dark pixels in a hero image, which truncates the run and yields a band that
is confidently wrong — it took three attempts on one mockup, each producing a different "screen
height", before the row-mean scan gave the real 393×875. With true bounds, sampling the palette
becomes exact: three independent samples of the same accent returned the identical hex.

## What a render costs, and which knobs do nothing

[`shoot.sh`](shoot.sh) takes the first of two routes that works and prints the browser it used:

| Route | A screen | What it handles |
|---|---|---|
| **The file input**: [`preview-with-playwright.mjs`](preview-with-playwright.mjs), one browser launch for the whole batch | **1-2 s** (over 41 real screens and a 533 KB config with 37 languages) | any config size or language count; hides what the page draws over the screen; shows a screen that scrolls; retries once |
| **The preview URL**: the browser's own `--screenshot` | **~18 s**, the browser's cold start | none of those |

The file input needs `playwright-core` (13 MB) in `~/.cache/adapty-flow-playwright`. `shoot.sh`
installs it once when npm is there; it drives the browser already installed and downloads none.
**A Chromium-based browser is what both routes need**: Chrome, Edge, Brave and Chromium are found at
their usual places (Vivaldi and Opera are tried last), and `CHROME=<path>` names any other. Only
with none of them does the file input ask for `npx playwright install chromium`. `PLAYWRIGHT=0`
forces the URL route.

**On Linux the URL route passes `--no-sandbox --disable-dev-shm-usage`**, the flags Playwright passes
by default: a container that runs as root, or gives `/dev/shm` 64 MB, is the usual reason a
browser writes no screenshot there (inferred, not reproduced in a container). When the browser
quits without a file,
`shoot.sh` prints the last lines it said and stops the batch; a longer wait cannot fix that.

**A slow host makes a screen take minutes on either route** (the page, not your config). So:

- **One call renders the screens you list, in one language and one appearance;** with no screen
  ids it renders the default screen only. Each call starts its own browser, so run the calls for
  another language, appearance or set of sample values one after another, not side by side.
- **Run a batch of three or more screens in the background and wait for it.** Each screen prints
  `[i/n] <screen>` as it starts and its path when it lands.
- **`TIME_LIMIT` (seconds, default 300) stops the run before a tool timeout does.** It names the
  screens it did not reach and keeps and joins every finished PNG, and so does a run that is
  stopped. Re-run only the screens it names, never the whole batch.
- **A retry is normal.** The page sometimes answers with an error page, a blank screen or reset
  connections, and the same screen renders on a second try. Both routes retry once by themselves
  and say so; only a second failure is worth reporting, and then suspect the network before the
  config.

Measured on the URL route, one config, same machine:

| | |
|---|---|
| One headless screenshot | **17-20 s** |
| `flows config preview` (the URL) | **0.08-0.11 s** — and a 187 KB config is no slower than a 57 KB one |
| `--virtual-time-budget` 5000 vs 9000 ms | **byte-identical output**, 20.2 s vs 17.1 s |
| `--virtual-time-budget` 1500 ms | **no file at all**, and the wait runs to your timeout |
| 3 Chrome instances at once | did **not** finish in 120 s, when one alone takes 18 s |

So *when the host is fast* the cost is Chrome's **cold start** — not the page, not the config size,
and not the budget.

**This matters more than the table:** when the render host
is *slow*, the budget is the only thing that decides whether you get a file at all. On a slow
host an 8 s budget produces nothing for a config that renders fine at other times,
Playwright times out at 30 s on `domcontentloaded`, and **a 60 s budget produces a correct
screenshot ~72 s later**, while the same page loads normally in a real (non-headless) browser. So **"no file" is far more often a slow host than a broken config**: escalate the
budget, then check the URL in a real browser, and only then suspect your work.
The URL route retries at 60 s automatically; the file input waits 30 s, then 60 s.

So render only what you changed and never tune the budget down or parallelise
([SKILL.md phase 4](../SKILL.md#4-preview-and-iterate-until-it-looks-right)). Two details it
leaves to this page: below a threshold a lowered budget yields no file at all and looks exactly
like a hung render, so raising it is the response to an empty shot; and `--user-data-dir`, the
obvious fix for contending instances, makes the launch fail outright.

**Join the screenshots into one strip before looking**, with
[`montage.py`](montage.py) — `montage.py strip.png a.png b.png c.png` (the output first, or
anywhere as `-o strip.png`). It is pure stdlib, so
there is nothing to install. That turns N inspections into one, and a before/after pair only reads
as a *difference* when the halves are adjacent; `--gutter 0` butts them together when you are
comparing pixel positions rather than eyeballing.

## Two things a render equates that the config does not

- **An identical screenshot is not an identical config.** Measured: deleting an entire
  `bottom-sheet` element gave a **byte-identical** render, because the sheet was hidden in the
  state that draws. So a before/after pair that looks the same is not evidence the change was
  cosmetic — it may be evidence the change is invisible *in this state*. Structural summaries are
  what cover the gap, which is why the phase-5 approval ask has a second list for changes with
  nothing to see.
- **The page renders one screen and does not walk the flow**, so a multi-screen change is N
  separate renders and N tabs buy noise rather than a walkthrough (navigation, under
  [What a render cannot show you](#what-a-render-cannot-show-you)).

## What a render cannot show you

What to know before a screenshot becomes an overclaim — mostly things it cannot show you, and
one it shows that is not there:

- **A stranded variable, until you give it a value.** The render prints an input's value as its
  literal token, so a screen reading `{{name.value}}` looks *pixel-identical* whether its producer
  still exists or was deleted three screens ago — the two renders have the same MD5. A sample for
  `name.value` (`SAMPLES=`,
  [SKILL.md phase 4](../SKILL.md#4-preview-and-iterate-until-it-looks-right)) tells them apart:
  it draws only while an input with that `customId` exists on some screen, and a stranded consumer
  keeps its token. That covers the screens you render; the whole flow is still invariant 12 in
  Verify.
- **A formula that reads an answer, a product or an offer.** It draws as its `{{name}}` token,
  whatever samples its sources get. Key a sample by the formula's own id (`SAMPLES=`,
  [flow-schema.md](flow-schema.md#preview-values-previewvalues)) to see the screen with a value.
- **A `states[].condition` — but *not* a `visibility` one.** The two behave oppositely and the
  difference is easy to get backwards. A **`visibility: {"type": "conditional", …}`** condition
  **is** evaluated: a conditionally-shown button correctly appears or hides in the render, which
  makes the empty-field state of a form gate genuinely checkable here. A **`states[].condition`**
  is **not**: every element draws in its base props, so buttons carrying `disabled`-state
  conditions all draw in their base fill. The condition is real on the device (a `disabled`
  state blocks taps, a custom state changes the style); the static preview draws base props
  only, so judge a state condition on a device preview — see
  [flow-schema.md](flow-schema.md#making-a-field-mandatory-show-the-button-conditionally).
  What the render still cannot tell you about a `visibility` condition: **an unresolvable variable
  is silently treated as empty**, so `empty` over a typo'd id renders exactly like `empty` over a
  real empty field. Only the *flip* — filling the field and watching the element appear — proves a
  reference resolves: fill it with a sample (`SAMPLES=`) and render again. A wrong *operator*
  name, by contrast, fails closed and the element just vanishes.
- **It can draw something the device will not — the blindnesses are not all one-directional.**
  `old-price` renders a struck-through price in this preview and renders **nothing** in the Adapty
  app (same config). Every other item in this list is preview showing you *less* than
  reality; this one shows you *more*, which is worse, because a layout built around a phantom
  element looks correct here and ships broken. Treat an element you have only ever seen in this
  renderer as unproven no matter how right it looks — see
  [flow-schema.md](flow-schema.md#old-price-a-real-element-that-does-not-draw-on-device).
  **The mechanism is knowable without a device**, which narrows this blindness usefully: this page
  renders the config, a device renders the *transformer's output*, so an element the transform
  service has no mapper for can only ever appear here. Check
  [Being in the schema is not reaching a device](flow-schema.md#being-in-the-schema-is-not-reaching-a-device)
  before you trust this renderer on an element type you have not shipped before.
- **Selection in a `toggle` or a `multi_choice` group — but `single_choice` and `product` DO
  draw.** The boundary is per group type, and it is narrower than "not a product group".
  A `product` group's `default` renders selected (the chosen plan card shows its selected
  styling), and so does a **`single_choice`** row — `propsByState.selected` fires, accent border
  and swapped tick included. A **`toggle`** is ignored entirely: flipping `default` between `true`
  and `false` on a toggle row produces byte-identical screenshots. A **`multi_choice`** is ignored
  too: a picker whose first row carries `default: true` draws every row unselected while a
  `single_choice` screen in the same config draws its default row selected.
  **You can borrow the renderer to see a toggle's on-state.** Since `single_choice` selection
  *does* draw, temporarily retype the group `"type": "toggle"` → `"single_choice"` in a throwaway
  copy, render that, look at the on-state, and revert. That shows a trial card's selected
  styling — its border, the swapped check indicator and a strip of copy that only exists when
  selected — none of which the toggle form will ever show you. Keep it in a
  separate file so the shipped config is never the retyped one.

  **So a `multi_choice` row drawing unselected is not a defect to chase** — confirm `default` in
  the config and move on; "fixing" a correct config here is the trap. A switch, a checkbox and a
  pre-ticked consent row always draw in their off state, and neither their `propsByState` nor
  their default can be checked visually. Send the user to the Adapty app for those.
- **A `spinner`, layout-dependently.** The same `spinner` element draws in an
  isolated probe and draws **nothing** inside a centred loading screen, while `validate` returns
  `valid: true`. Which layouts suppress it is
  **not isolated**, so a blank where a spinner should be is *unproven, not broken* — and the
  rotation is a device check either way, since a still PNG could not show it even if the glyph
  drew. What this blindness must never license is a repair: swapping the `spinner` for a static
  ring `icon` makes the screenshot look complete and ships something that does not animate
  ([patterns.md → a loading screen](patterns.md#a-loading-screen--fill-the-loader-spinner-label-template-never-fake-the-spinner)).
- **A `custom` icon on an `icon` element** draws as empty space here and draws on a device. Keep it,
  and name it in the device check
  ([flow-schema.md trap 23](flow-schema.md#23-a-phosphor-icon-resolves-from-the-renderers-own-bundle-and-raw-does-not-override-it)).
- **Any language but the default, unless you ask for one.** The page draws
  `localization.defaultLocale` and no other (flipping a config's default
  to `sr` draws the Serbian copy). `LOCALE=de shoot.sh draft.json scr_a` renders German from a copy
  where `de` is the default and only language (`--locale de` on
  [`preview-with-playwright.mjs`](preview-with-playwright.mjs)), and names the file `…-de.png`. A
  value `de` lacks shows the default language's value, as on a device
  ([transforms.md](transforms.md)), and the script says how many: usually images, stored once
  under the first language. **Do not flip `defaultLocale` by hand instead**:
  that copy draws such an image as an empty placeholder. Translated text is routinely
  longer than its source, so render the new language on the screens with the most text and look
  for overflow; the device still owns the glyph metrics (below).
- **Anything resolving at runtime.** Real prices, store currency, user input. The render has no
  store: a declared product's prices draw as `$0.00` and its `offer_*` fields as short examples
  (`$0.00`, `1 month`, `3 months`), and its payment mode is no offer, or pay as you go when the
  binding names an offer. A real price is as long or longer (`$119.99`, `R$ 1.199,90`), so a line
  that fits here can still wrap on a phone. Three things still print their raw `{{…}}` token,
  usually far longer than the value: a monthly-plan binding's prices
  (`<uuid>@monthly.prod_price`), a text input's value, and a price of a product no screen declares
  (that one is a defect: [products.md](products.md)). A token wraps and can push text under a
  docked CTA, so **never restyle a layout to fix crowding you only see around a token or a
  `$0.00`.** Render with sample values passed to `SAMPLES=`, in the payment mode you need to see,
  and judge that ([SKILL.md phase 4](../SKILL.md#4-preview-and-iterate-until-it-looks-right)); the
  config never holds a sample of yours. Broken asset URLs are usually the preview lacking data
  too. And when an element is missing rather than merely crowded, render the *source* config too
  and compare before blaming your own edit.

- **Navigation, so the flow cannot be walked.** The page renders the screen named by `--screen`
  and stops there: a button carrying a `navigate` action leaves the
  page unchanged on a real click and on a synthetic one. Every screen therefore needs its own
  render, and **branching cannot be checked here at all** — a `conditional` fires on a tap that
  never resolves. Route coverage is an Adapty-app check, or a reading of the config. A
  [screen transition](patterns.md#a-screen-transition) is invisible here for the same reason, and
  so is [where a purchase leads](patterns.md#what-the-user-sees-after-they-buy): nothing here buys.

  **A screen that advances itself is therefore unverifiable here:**
  [ship the diagnostic](#a-screen-that-advances-itself-ship-the-diagnostic).

- **Text metrics that are not the device's — and a colour emoji is where it shows.** An emoji in a
  **hug**-width text box renders correctly here and is **clipped on iOS**, with a clean preview. The glyph's ink is wider than the advance width the
  layout engine measures, and a hug box leaves no slack. Give an emoji a **fixed box** — a fixed
  `width` and `height`, with `align: center` for the horizontal and **`"verticalAlign":
  "middle"`** for the vertical — and the same rule applies to any glyph you are hugging tightly.
  Without it a device puts the glyph at the top of the box
  ([flow-schema.md](flow-schema.md#verticalalign-precisely)).
  The transformer measures a size-24 emoji as 17px, and a fixed width of 28 holds it. This is the one blindness on the
  list with **no** preview-side symptom at all, so it cannot be found by iterating here: it is
  found on a device, or by a user.

- **An element id reused on a second screen.** This page draws the *config*, so it draws
  correctly here while the generated script collides on device; `verify-config.py` errors on it
  ([flow-schema.md](flow-schema.md#element-and-screen-ids-become-identifiers)).

- **Which typeface the device will actually use.** The page loads the webfont from
  `_meta.fonts[].url`, so a custom face renders here from a URL alone. That copy is filled at
  publish, so before it a font uploaded with `fonts upload` draws as a fallback serif: `shoot.sh`
  says so, and with `APP=<app uuid>` renders from a copy holding the entries the publish would
  write (`render-fonts.py`), never the file you save. The device resolves it by
  **family name** out of the app bundle (`iosName` / `androidName`) and falls back to the system
  font, silently, when the file is not there — which is the normal state, since a font is not
  shipped by the flow ([flow-schema.md trap 8](flow-schema.md)). So a correct-looking heading in
  this render is not evidence about the face on a phone, and a font-carrying screen goes into the
  handoff as a named device check. The face a phone draws instead measures differently, too: a
  text that just fits on one line here can end in "…" on Android, which cuts every text at its
  line limit with an ellipsis.

- **Any device but the frames the page knows.** `--device` defaults to `iphone-14` (390×844).
  The ids the page knows:

  | Use it for | `--device` |
  |---|---|
  | a short phone | `iphone-se-3` (375×667) |
  | a tall phone | `google-pixel-9` (412×924) |
  | the tallest iPhone | `iphone-18-pro-max` (440×956) |
  | iPhone Duo, closed and open | `iphone-duo` (466×678), `iphone-duo-open` (669×951) |
  | the others | `iphone-18-pro`, `iphone-17-pro`, `iphone-17`, `iphone-16-pro`, `iphone-16`, `iphone-15-pro`, `iphone-15`, `iphone-14-pro`, `iphone-14`, `iphone-13-mini`, `google-pixel-8`, `samsung-s24`, `samsung-s23`, `ipad-mini-8-3`, `ipad-air-11`, `ipad-air-13`, `ipad-pro-11`, `ipad-pro-13` |

  `shoot.sh` takes one as `DEVICE=<id>`. Any layout whose look depends on viewport height (a
  fill-height hero, a spread, a fixed height, a tall content column) gets rendered at both ends
  of that table. An id the page does not know renders `Unknown device "iphone-se".` as a **page**, with
  exit 0, which passes any "did something draw" check; `shoot.sh`'s flat-render guard catches it.
  `--window-size` is **not** a substitute for a device: the page draws its own device frame, so
  a smaller window crops the screenshot rather than re-laying-out the screen (a
  375×667 window returns the same 390pt-wide screen with its right edge cut off, which reads
  exactly like an overflow bug that is not there).

- **The device's own chrome — a notch, a Dynamic Island, a home indicator — because the render
  draws none of it.** A screen authored with `safeArea: false` puts its back chevron and title into
  the island zone on a real phone while its preview is clean — the preview canvas starts at a bare
  top edge, so the collision has no preview-side tell. Author every screen with `safeArea: true`; a
  hero that runs under the status bar is that element's `ignoreSafeArea`
  ([patterns.md](patterns.md#a-hero-that-runs-to-the-top-edge-ignoresafearea-on-the-first-element)),
  never the screen's safe area off. The same missing viewport frame hides the bottom half of the problem: an
  in-flow CTA that ends mid-canvas reads fine in a PNG and as a half-empty screen on a device —
  when the reference pins its CTA to the bottom, that is a `fixed` dock
  ([patterns.md → a bottom-docked button](patterns.md)), not a flow item, and docked-over-scrolling
  content then needs a look at *both* ends: a docked footnote can collide with the last content
  row at one viewport height and clear it at another.

- **iPhone Duo's side system bar, as a bar.** iPhone Duo keeps a system bar on one side: on
  the right when closed (84pt, in both orientations), at the top when open and upright (82pt), on
  the right when open and turned. A turned Face ID iPhone has one on each side; an iPad has none.
  With `safeArea: true` the content, the `footer`'s content and every `fixed` and `absolute`
  element keep clear of it, while backgrounds, the footer's surface and a full-width `fixed` bar's
  fill still run edge to edge. An element whose `position` sets `ignoreSafeArea: true` reaches
  under the side bar as it reaches under the status bar: a `fixed` or `absolute` one, or the
  screen's first in-flow element (a full-bleed hero). With `safeArea: false` everything runs
  under it. Nothing in the config is new: the screen's `safeArea` drives it, on iOS only. The render applies those insets on `iphone-duo` and `iphone-duo-open` but draws
  no bar, so the bar shows as an empty strip. **Render every width-filling screen (a plan row, a
  full-width CTA) on `iphone-duo` in both orientations and on `iphone-duo-open`,** turning it with
  `ORIENTATION=landscape` on `shoot.sh` (portrait is the default), and check the
  strip is empty. **Never write side `padding` or a `left`/`right` offset sized to the bar**: the
  safe area already applies it, and a hand-written one doubles it. What the render still cannot
  show, so it goes on the device check: a full-width `fixed` bar's fill, which the render clips at
  the bar and the device paints under it; Android, where a device does not yet keep content clear
  of a side navigation bar in landscape; and a right-to-left flow in a left-to-right app, where
  iOS can put the inset on the mirrored side.

- **Images that have not arrived, or a fill that does not draw.** An image `fill` on a stack or a
  carousel slide can draw blank here while an `image` element in the same place draws:
  when the render must show the picture, use an element, or name the fill in the device check. The
  page waits about 10 s for images, so on a slow host a blank image is not yet a finding: render
  again before you judge it. An icon glyph can also draw blank on a first render; one re-render
  settles it.
- **Only the first slide of a carousel.** The page draws the carousel at rest, so a later slide is
  not checked here: say so, and leave it to the device check.
- **A carousel's `padding` and `gap`.** The page squeezes padded slides together, while a phone
  lays them out as [patterns.md](patterns.md#a-carousel--the-real-carousel-element-never-a-static-card-with-dots) says: check the slide spacing on a device.
- **What the safe area looks like.** Its margin draws as a plain band at the top or bottom of the
  screen, which can read as a border: it is not one, so do not style it away.
- **A `footer`'s overflow gradient or scroll shadow** is not sent to the device at all: the
  transformer emits neither, so whatever draws here, the device shows a plain footer. A `fill` or
  a drop shadow on the footer itself does reach the device.
- **Invisible text defects.** Copy-pasted text carries empty paragraph lines and trailing spaces
  the preview does not show and the device does — one stray Enter produces a device-only vertical
  gap that is hard to trace. Deliberate gaps are separate Text and Spacing
  elements, never blank lines inside a rich-text value.
- **Prices are stubs or samples, everywhere short of a real app.** This page draws `$0.00`, the
  config's own `previewValues` or the samples you pass it, and the Adapty preview app's prices are
  mocks too
  — so no preview surface proves a price, an offer, or trial eligibility; only the
  client's own app does. An offer configured as a free trial resolves to 0 where it resolves at
  all.

## What the page draws over the screen, and a screen taller than the phone

**The render page can draw its own notices over the top of the screen** (a maintenance banner, a
toast), and a screenshot includes them. The file input hides everything drawn beside the screen's
own elements before the shot and names each (`hid something the page drew over the screen: "…"`);
it never touches what the flow draws, and it hid nothing on 41 real screens. The URL route
cannot hide anything: when a banner covers part of a screen there, render it through the file
input rather than reading around it.

**The phone frame is a window, not the whole screen.** When a screen scrolls, the file input also
writes `<shot>-scroll.png`: every scroll position, left to right, with docked elements where a phone
keeps them, and the strip uses it (`scrolls: 804pt of content in a 667pt screen`). Over 41
real screens, three scroll on `iphone-se-3` and one on `iphone-14`, and on the SE the first view
can hide a screen's body text under its docked button. The URL route shows the first view only.

## An element that fails to paint is not automatically yours to fix

**An element that fails to paint is not automatically yours to fix.** A `position: fixed` CTA
rendering as an empty band — laid out, occupying its height, painting nothing — is a known
renderer defect on this page, isolated to `props.position.type == "fixed"` on a
`schemaVersion` 9 flow. On a v10 config both docked forms
(`left`/`right` + `width: auto`, and `bottom` alone + a fixed width) paint correctly. So treat a
missing element as a question, not a verdict — render the *source* config and compare before you
restyle anything. Deleting a working `position` to make a screenshot look right is how a correct
config gets broken.

## The mismatch class is systemic, in both directions

Preview-vs-device disagreement is a standing class, not an anomaly, and
it runs **both ways**: a carousel that renders correctly in the builder preview and breaks on
device, and a deliberately device-correct config that "looks broken in the builder" — one config
cannot always look right on both. Margins, padding and borders can differ between preview and
real device, so do the final check on the device. Which is what phase 5's callout hands to the user.

## Four surfaces, and they do not agree

**A clean preview does not prove the builder will open the flow.** The preview page and the
Flow Builder's editor are different renderers, and a config that breaks the builder can render
cleanly here. So report a good screenshot as "this looked right at
this size", never as "the flow works".

**There are four surfaces and they do not agree.** Know which one you are quoting:

| Surface | What it tells you |
| :--- | :--- |
| `config preview` + a screenshot | fast, scriptable, and a *different renderer* — layout and spacing only |
| the **Adapty mobile app** | two things at once. The real **SDK** renderer — the only preview that reflects what a user gets, and therefore the one that would surface an `unsupported_…_setting` the transform service warned about. And the strictest *validator* you can reach: it runs the transform service, which `config update` does not, so on a newly authored flow it returns 422 for a missing `flowProductId` until the flow has been published once |
| the Flow Builder editor | whether the authoring tool can open it; where the user reviews and publishes |
| published and live | the truth, and the only state your users ever see |

You can reach the first. Everything below it belongs to the user, which is why the callout in phase 5
asks for the mobile-app preview explicitly rather than treating a screenshot as sign-off.

## Which layer owns the defect

The table above reads one way — what a surface proves. Read it the other way and the **pattern of
disagreement** narrows the cause down before you touch anything, which is the difference between a
diagnosis and a guess. Four layers can own a defect: the **config data** you are holding, the
**preview page** (Chromium and CSS), the **transform service** (config → SDK document), and the
**SDK renderer** (native). Route by what agrees with what:

| What you observe | The layer to suspect first |
| :--- | :--- |
| wrong in the preview **and** on the device | the **config data** — and that is the good case, because it is the only layer you can fix |
| right in the preview, wrong on the device | the **transformer or the SDK**. Check the known one-way blindnesses on this page before concluding it is a bug: an unsupported element type, a font, an id, an emoji. Then look for a shape both draw the same (an emoji gets a fixed box) and check it with a [native render](#native-renders-the-preview-against-a-device) |
| right on the device, wrong in the preview | the **preview page**. Do not restyle a config to make a screenshot look right — see the section above; that has broken working configs |
| the transform is green and the device is wrong | not a validation problem at all: the defect is in one of the two layers downstream of the document. Changing the config will not help, but publishing again will when the published build predates a transformer fix — a screen fill stack that draws only one of its layers on the device is that case |
| the flow will not open in the **builder** | the config data again, but a shape the *authoring tool* rejects rather than one the SDK does — a different renderer with its own failures, and a config that breaks it can render fine here |

Two rules that keep this honest:

- **A suspicious-looking shape in the JSON is not evidence of a bug, and a clean-looking one is
  not evidence of a fix.** The burden is on the claim, and the only thing that discharges it for
  the last two rows is a device or a [native render](#native-renders-the-preview-against-a-device).
- **Say which layer you are claiming, and say what would show it.** "The preview draws it and the
  device does not, and the schema flags that element type as having no mapper" is a diagnosis.
  "The layout looks broken" is a screenshot.

## Native renders: the preview against a device

`native-check.sh` orders one screen from the real iOS and Android SDKs and joins it with the web
preview of the same file: web preview, iOS, Android, left to right. When to run it is phase 4's
rule in SKILL.md; this is how to read what comes back.

**Compare the three as one look, element by element:** what is cut off, wraps to another line,
sits elsewhere, has another size or gap, or is missing. The phone sizes need not be the same, so
judge proportions and what fits, not pixels; a line that wraps on one phone only is a finding when
it leaves the layout uneven. These always differ and are never a finding:

- **products and prices**, which are placeholders on a native render;
- **app-set values:** a native render takes no preview values (neither the config's
  `previewValues` nor `SAMPLES`), so each app-set variable shows its Initial value, and an element
  shown only for a value the app sends is missing there. To see that look natively, order the
  render from a copy whose Initial value is that value; leave the condition as it is;
- **the status bar and the home indicator**, which only a device draws;
- **what moves**: a transition, a timer, an animation, a branch. A render is one still frame;
  those stay a check in the Adapty app on a phone ([the device-preview QR](#offering-the-device-preview-qr)).

**The target is the screen looking right, and the preview is where you got it right.** So a
device that differs is fixed in the config, by a shape that both draw the same, while the preview
keeps its look; [Which layer owns the defect](#which-layer-owns-the-defect) says where to look
first, and [What a render cannot show you](#what-a-render-cannot-show-you) lists the known
blindnesses. When the preview is the one that is wrong (a reference the device now matches, or a
plain preview bug), keep the device's look and leave the preview as it is. A difference is what a
device panel shows and the preview panel does not: look at the preview panel again before you
name one. A flaw all three show is your own preview miss, fixed like any other and no difference
for the note; every real difference goes into the feedback note by its shape and platform, fixed or not.

**Each call orders once, and the script never orders again on its own.** The account has a limit
(ten orders a minute), and a lost answer may still be an order. A render still running after the
wait prints a `RESUME=<id>` line: run that, never a new order. An image that did not download is
collected the same way.

## The mobile-app link, and why it is not the render URL

**You can hand the user a link straight into surface 2 instead of describing it.** The Flow
Builder's "Test on Device" button is a QR over a plain URL, and that URL is pure string
construction — no network, no auth, nothing from Adapty's servers:

```
https://mobile-app.adapty.io/flow-preview?app_id=<uuid>&flow_id=<uuid>&current_locale=en&locales=en,uk&cluster=us
```

[`mobile-preview.mjs`](mobile-preview.mjs) builds it and renders the QR. Everything it needs is
already in your hands by phase 5: the two ids, and `localization.locales` /
`localization.defaultLocale` off the config.

**It previews what is SAVED, not your local file — the exact opposite of `config preview`.** The app
opens the link and fetches the flow's current draft from Adapty. So it is a phase-5 tool that runs
*after* `config update`; built before the write, it shows the previous version and reads as "the
agent's edit did nothing". The upside of that fetch: one link stays valid across later writes, so
hand it over once rather than regenerating it per change.

**And it is the DRAFT it fetches — which is the first question to ask when the user says they
published and the device did not change.** The app has its own handle and does not need a publish;
the dashboard's own device preview shows the **published** version. So the two surfaces read two
different snapshots of the same flow, and the commonest cause of "I published and nothing changed"
is not propagation or caching but a comparison across that boundary. Establish which surface the
user is looking at *before* diagnosing anything downstream:

| What they are looking at | What it shows |
| :--- | :--- |
| the `mobile-app.adapty.io` link (this one, or the builder's Test on Device QR) | the current **draft** — your last `config update`, published or not |
| the dashboard's device preview | the **published** version — unchanged until they press publish |
| their own app, through the SDK | the **published** version, and the only one their users see |

Two consequences. A user who checks the link after your write sees the change *without publishing*,
which is what makes phase 5's callout honest — and also why nobody should read "it looks right on
my phone" as "it is live". And a user still on the dashboard preview will report your change as
missing until they publish, correctly.

**Do not leave the preview open while the flow is being edited.** The draft save and an open
preview contend for the same draft, and the symptom is a save conflict rather than a
stale render. If a write comes back conflicting, the fix is the one the lock already implies:
re-read the config and re-apply, never force.

**Print this URL freely.** At ~170 characters it is the opposite of the render URL above — every
part of it is meaningful and a human may well need to read it aloud or retype it.

Four details worth not rediscovering:

- **`localization.defaultLocale` holds a locale *id*, and the link wants a *code*.** The builder
  resolves id→code before building the URL. They are often equal, which is exactly why passing
  the id through would go unnoticed until the first flow where they differ.
- **The `locales` separator must be a literal comma.** Building the query with `URLSearchParams`
  percent-encodes it to `%2C`, and the app is only *known* to accept the builder's spelling. The
  script assembles the string by hand for that reason, and a rendered QR decodes back with the
  comma intact.
- **The link carries each code in the publish's casing: `es-MX`, `zh-Hans`, never the builder's
  `es-mx`.** The app matches `current_locale` and `locales` exactly against the published ids, so a
  code in the wrong casing opens the flow on its default locale. The script maps both. If the user
  scanned the builder's own Test on Device QR and a locale with a region or script opened on the
  default language, give them this script's QR with `--locale <code>`, and name both codes in the
  reply: the builder's QR sends `es-mx`, the app wants `es-MX`.
- **`cluster` is hardcoded `us`, and that is a real limitation, not an oversight.** The builder
  hardcodes it too, carrying a TODO to derive it from app config, and nothing on the developer API
  exposes an app's cluster. An EU or CN app therefore gets a US link from the dashboard and from
  this script alike. `--cluster` overrides it if you know better.

**What the link does not fix: the app is still the strictest validator you can reach.** On a newly
authored flow it returns 422 for a missing `flowProductId` until the flow has been published once —
see the surfaces table above. A link that opens to an error is the transform service talking, not a
broken link.

### The QR is a PNG, and there is no character-art form

`--qr` writes a 228x228 PNG (~4KB), opens it, and prints a markdown line to paste.

Without `--qr` the script prints the link and nothing else — no PNG, no window, and `qrcode` is
never even loaded — which is what to hand over when the user asks for the link itself (a reader on
the phone they want to preview on cannot scan their own screen). When to offer which is
[Offering the device-preview QR](#offering-the-device-preview-qr).

**Base that decision only on what the user said.** Keyed on something unobservable — `$TERM` to
guess whether images render, or "when the user is at a laptop and about to test on a device" — an
unevaluable condition does not become a default, it becomes a coin flip. You cannot see their desk. You can see their words: a QR they asked for, the link they
asked for, a QR they declined, or no signal, in which case offer in one line and let them answer.

That is a general rule for this file: **a condition written here has to be one an agent can actually
check.** If it cannot, it will be resolved by guessing, and the guess will read as considered
behaviour.

Emit the markdown line `--qr` prints whatever your surface is: where images render the reader scans it inline, and where they do not Claude Code's terminal
shows `Scan to preview on your phone (flow-preview-qr-b49806c9.png)` — one readable line.

**Why the script opens the PNG itself — the other forms leave work for the reader:**

| Form | What the reader gets |
| :--- | :--- |
| `file:///abs/path.png` | **not clickable in a terminal** — a path with seven useless characters in front of it |
| `open /abs/path.png` | reachable, but the reader still has to copy-paste before they can scan |
| **open it from the script** | a window with a code in it appears; nothing for them to do |

`flows config preview` already opens a browser on a TTY rather than handing over a URL, so this is
the established move in this skill rather than a new liberty. It is best-effort: headless hosts,
containers and `CI` have nothing to open with, so the script prints the opener command
(`open` / `xdg-open` / `start`) and the run is still fine. `--no-open` skips the attempt.

**Surface detection does not work, so do not attempt it.** `$TERM` and `tty` describe where your
*bash calls* run, not where your *answer* is rendered — a property of the subprocess against a
property of the reader's app, and they come apart over SSH, in containers, and in any client driving
a remote shell. A client with an empty `TERM` can render an inline
image perfectly, the heuristic pointing the wrong way.

Emitting both is safe precisely because the image line degrades to **one line** of alt text. That is
why the rule here inverts the one for character art, where the wrong surface produces 31 rows of
garbage and choosing correctly is the whole problem.

For the inline form the path must be **relative and inside the directory the client resolves from** —
an absolute one is refused with *"This file is outside the working directory. It
can't be opened here."* Pass `--md-base <that directory>`; the script warns instead if the image
landed outside it.

**Do not shrink the PNG further without a real phone.** 228px is ~0.9mm per module on a 110dpi
screen. What a camera needs is module size, and the matrix does not shrink just because the image
does — a 53-module code at 171px is 0.69mm and unproven.

#### Why there is no terminal QR

A half-block QR fails three ways, and any one of them is disqualifying:

**It cannot survive a rendered answer.** The grid packs two module rows into each text line, so those
rows must touch. Rasterizing the layout with a line gap inserted — which every markdown renderer's
line-height does — and decoding it:

| Module size | Line gap | Decodes |
| :--- | :--- | :--- |
| 6px | **0%** | **yes** |
| 6px | 8% of the line | no |
| 10px | 5% of the line | no |

Zero tolerance. That confines the form to a terminal, where cells are contiguous and the gap is 0.

**`qrcode`'s own `type: 'terminal'` is wrong in two ways, both invisible on a light theme.** Its last
row is emitted as `ESC[0m ESC[37m ▀` per cell, so the glyph lands on the terminal's *default*
background instead of the white one every other row sets — white-on-white and correct on a light
theme, a white stripe with no bottom quiet zone on a dark one. And its quiet zone is about 5 module
rows in total where the spec wants 4 **per side**. Render the block yourself; do not call that.

**And then it is simply too big, which is arithmetic rather than a bug.** A correctly rendered block
for this link is **31 rows x 61 cols**. The only lever is the payload, and it barely moves:

| Payload change | Lines | Cost |
| :--- | :--- | :--- |
| none | 31 | — |
| error correction L | 29 | less damage tolerance |
| drop `cluster` | 29 | the app must default it |
| drop `locales` too | 25 | the app must read them from the config it fetches |
| + uppercase UUIDs (alphanumeric mode) | 25 | the app must accept uppercase |
| + drop `https://` | 23 | breaks universal-link handling |

Stripping everything buys 31 to 23 lines for three unverifiable changes to a URL already confirmed
to scan on a device. A 173-character URL is a 53-module code, and 53 modules at two rows per line is
31 lines. **So the terminal answer is the `file://` link**, which is one line and opens something
that scans properly.

**Verified end to end**: the PNG decodes back to the exact URL with an independent decoder, and
scanned off a screen with a real phone it opens the flow in the Adapty app. The inline form renders
in a desktop client.

## When the render fails: the file input, not a smaller config

**Do not decide whether to preview from the file size.** The command's own help calls it a
quick-look escape hatch and mentions ~32KB of pretty-printed JSON as the point where the render page
gets slow. That is a symptom to watch for, **not a budget to check a config against** — and two
agents used it as grounds to skip previewing entirely, on configs that render fine. Measured:
a 171KB config renders, and so does a 143KB one; gzip in the fragment is very effective, so 56KB of
config yields a 6,349-character URL. Always try the preview. If the render comes back slow,
truncated or blank, *then* fall back to the dashboard.

**When the URL render fails, switch to the file input — do not shrink the config.** `preview` packs
the whole config into the URL fragment, and a page that long can draw its own "There's been a
glitch" page instead of the screen (it can happen at ~113K characters, and a 160K one can render
correctly). [`preview-with-playwright.mjs`](preview-with-playwright.mjs) opens the render
page on a **short** URL and hands the config to its file input
(`[data-testid="preview-config-input"]`) instead: same page, same renderer, no fragment, so the size
of the config, its image previews and its language count stop mattering. `shoot.sh` takes that route
first; the rest of this section is about the URL route it falls back to.

**Image previews and languages are what push the URL over.** Each `previewValue` is thousands of
characters, and every language repeats every text. Past ~100K characters `shoot.sh` renders a copy
without previews and with only the language the page draws, and says so. Measured byte-identical to
the full config's render; the one layout it can change is a sliding-sheet cover image with a `hug`
height, whose crop is decided from the preview
([patterns.md](patterns.md#a-hero-with-the-content-sliding-over-it-sliding-sheet)). A URL still too
long is rendered anyway with a warning to look at it, except on Windows, where a command line
cannot carry it.

**`--device` is not validated — a wrong value renders a page, not an error.** The flag accepts any
string, exits 0, and the render page answers an unrecognized id with the words
`Unknown device "…"` on a blank background. That screenshot carries a few hundred distinct colours
from text antialiasing, so it survives a naive "did anything draw" check and looks like a successful
preview. Take ids from the device table above; the file input reports that page as not rendered.

**Check that you screenshotted the flow at all.** The page answers a bad `--device` with
`Unknown device "…"` as a *page*, a broken fragment with an error page, and a wrong host with a
login screen — all of which are PNGs that pass a "did anything draw" test. Before you reason about
a render, confirm it shows the screen you asked for.

## The fidelity pass, when a reference image was given

**A reference raises the bar from "matches the request" to "matches the reference" — run the
fidelity pass before anything is written, every time one was given**: an image, a screen to copy,
a layout spelled out. In **Adapt** mode ([build.md](build.md#were-you-given-a-design-and-whose-is-it))
the list has two halves: structure against the reference, and colour, type, radii, icon style and
copy against the app's own style source — never against the reference. Not when you chose the
design yourself; a teardown grades that ([below](#grading-what-you-designed-the-teardown-pass)).
"Nothing jumped out" is not a result. **Produce a written per-element difference list — colour,
typeface, icon style, imagery, proportions — marking each one match, gap, or unreachable**, then
close every gap the format can reach and turn the rest into named asks. The list is the mechanism,
not the looking ([fidelity.md → why](fidelity.md#why-it-is-a-written-list-and-not-a-look)).

**Done means every remaining difference is on the ask list** — a user declining previews waives the
deliverable, not this pass. What to inventory and what to do with each gap:
[fidelity.md](fidelity.md).

## Never fake an element to make the screenshot look complete

**Never downgrade a correct element to a preview-visible lookalike to make the screenshot look
complete.** When an element is preview-blind — a `spinner` that draws nothing on this screen, a
`video`, a toggle's `selected` state, a progress bar's advance — the answer is to keep the real
element, say the preview cannot show it, and hand it to the device check; not to swap in something
the render *can* draw. Standing a static `icon` in for a `spinner` (or any impostor for the element
it mimics) ships a thing that passes the screenshot and does nothing on the device — the
[fake-footer](patterns.md#a-bar-that-stays-at-the-bottom-use-footer) mistake in a new
place, and no local gate catches it. A blank in the render is a reason to reach for a device (the
Adapty app), never a reason to author a fake. The loading-screen shape and the `spinner`'s two
non-guessable facts are in [patterns.md](patterns.md).

**And the rule is not only about preview-blind elements — it also forbids faking a fully
previewable element because building it properly looks hard.** A **`carousel`** renders in the
preview, so this is where the trap is easiest to rationalize: a static review card plus three
decorative dot `stack`s screenshots exactly like a testimonials slider and is one — one frozen
slide, no swipe, dead dots. The `carousel` is a real element with **built-in `dots`**, so the real
thing is usually *less* work than the fake, and the seed flow you already fetched often contains one
to copy. Resolve the request through the map in
[flow-schema.md](flow-schema.md#from-what-the-user-asks-for-to-what-the-json-calls-it)
before you reach for a lookalike — reviews, sliders, swipeable cards and dots all route to
`carousel`, never to hand-built dots. `component-catalog.json` ships a filled `reviews-carousel`
template and `flowkit.carousel()` builds one from scratch; `verify-config.py` **errors** on a
hand-built indicator row and warns on the dotless form. The same trap catches the **`progress-bar`**:
a static filled `stack` or a row of step `stack`s looks like progress and never advances — build the
real `components` entry and wire it per screen via `props.progressBar`, never a bar that cannot move.

## A screen that advances itself: ship the diagnostic

**The page never navigates and never runs On Appear,** so a screen that moves on by itself and an
element that appears after a wait look the same here working or not, and only the user's device
can tell. An On Appear wait needs no diagnostic: say it is a device check. What an On Appear
reveal shows is drawn by `SETTLED=1 shoot.sh`, never by a copy you edit by hand.

**A timer that moves the screen on (a wait over 5 s) ships its diagnostic with the first ask.** Give
the `timer` a child `text` carrying the `timer_minutes`/`timer_seconds` tokens: *digits never
appear or freeze* is the element not mounting, *digits reach zero and nothing happens* is the
trigger not firing. Without it a failed test returns one bit ("still spinning") and you guess
again. **The digits never leave the timer: a timer fires only when a text inside it shows its
digits** — a logo or plain copy as its only child does not fire. To hide them once the user has
checked, colour them like the background; never delete them. The device-verified shape is in
[patterns.md](patterns.md#a-timer-that-fires-an-action).

## When to take an App Store review screenshot

**An App Store review screenshot of a flow screen** is asked for by the user, `growth-advisor` or
`adapty-integration` for a product push; hand back the path of the file it writes. The push
carries it, and the server refuses it unless it is
PNG or JPEG, exactly one of Apple's screen sizes, and has no alpha channel. A browser's PNG always
carries an alpha channel, even with every pixel opaque, so it is refused. `--review-screenshot`
renders the screen as an iPhone 14 at 3x and writes a 1170×2532 JPEG; it fails rather than write
a file of any other size. Pick the screen that shows the products and the purchase button. It
needs the file input's `playwright-core` (above; `shoot.sh` installs it), and every path is
absolute because the command runs from the cache directory:

```bash
(cd ~/.cache/adapty-flow-playwright && node <absolute path to preview-with-playwright.mjs> \
  --config <absolute path>/flow.working.json --screen <screen_id> --review-screenshot \
  --out <absolute path>/review.jpg)
```

This is the flow as Adapty renders it, not the app around it. Whether it satisfies Apple's review
is Apple's call; a simulator screenshot of the real app showing the flow is closer, when one is
available.

## Grading what you designed: the teardown pass

**A render that matches the request can still be a weak screen — and a set of renders that each
match can still be a weak flow.** Every check above asks whether you built what was asked; none
asks whether it sells. **If you chose the design — no reference, no source screen — running the
teardown over what you built is part of the work, not a courtesy.** Same routing as phase 2: a
paywall goes to **`paywall-teardown`**, a sequence to **`onboarding-teardown`**, a flow that is both
to both. Hand it the render *and* the config (one shows what is visible, the other what is there),
then **apply** what it ranks *Fix first* or *High* and re-render. Findings on something you designed
are defects, not suggestions — handing it over with a list of the patterns you skipped is
unfinished — and this is the cheapest moment, a screenshot instead of a `config update`.
Skip it only on a literal edit: a typo fix, a locale add.

**A sequence is graded on the sequence, so give it every screen.** Render each one and pass the set
— `references/montage.py` joins them into a strip, which is what makes "screen 4 promises what
screen 5 doesn't deliver" visible at all. One screen out of six cannot show a seam.

## The flow map: when to open it

| When | Do |
| :--- | :--- |
| You built or rewired a flow of 10+ screens, or added or changed a branch | Open the map, one line: what it shows and what to check |
| The user asks how screens connect, where a button leads, or what a branch does | Open the map, answer in one line |
| No browser on this machine (a remote or headless session) | Paste `canvas.py draft.json --text` into the reply in a code block |

It reads the config only, so it runs before any write and on a fetched flow you did not change.
Render the screens with `shoot.sh` first and they show as thumbnails; without renders they draw as
cards listing their buttons. **Read its flags before you hand it over** — *nothing leads here* and
*no way out* are wiring defects to fix or name, not decoration.

## Offering the device-preview QR

**Offer the QR in slot 2; do not paste the preview link.** Make the QR only when the user says
yes. [`mobile-preview.mjs`](mobile-preview.mjs) builds it from the app id, the flow id
and the config's locales, with no network call and no auth:

```bash
(mkdir -p ~/.cache/adapty-flow-qr && cd ~/.cache/adapty-flow-qr && node <abs-path>/references/mobile-preview.mjs \
  --app <APP_UUID> --flow <FLOW_ID> --config <abs-path>/flow.working.json --qr --md-base <your working directory>)
```

**Run it after the write, never before.** The app fetches the *saved* draft, so a QR built over an
unsaved file previews the previous version and reads as "your edit did nothing". One QR survives
later writes, so make it once rather than per change. It writes a throwaway PNG into the working
tree and opens it; paste the `![...](...)` line it prints into your answer. Never commit the image.

| What they said | What you do |
| :--- | :--- |
| yes to the QR, or asked to scan or test on a device | `--qr`, and keep doing it for the session |
| asked for the link | give the link the script prints, bare on its own line, never in backticks |
| declined | drop the line, and **do not offer again** |
| nothing yet | the one-line offer in slot 2 |

Why the QR and the link work this way, the `--md-base` rule, and why there is no character-art QR:
[preview.md](preview.md#the-mobile-app-link-and-why-it-is-not-the-render-url).
