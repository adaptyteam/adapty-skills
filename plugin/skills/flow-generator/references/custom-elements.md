# Custom elements: a view from the app, inside a flow screen

A **custom element** is a box on a flow screen that the app fills with its own native view. The
flow carries the box, a **Type**, an **ID** and, when the view needs them, its **Data**: values the
flow passes to the view and variables the view's message writes. The app's code matches the pair
and draws whatever it wants there: a Lottie or Rive animation, a map, an interactive chart, a
camera preview, any view the app already has. When the app does not draw it, the flow shows the
box's own children, the **fallback**.

Users rarely say "custom element". They ask for a thing the builder has no element for. This
file owns when that thing becomes a custom element, how to build one, and what to tell the user.
The per-use-case templates are in [custom-elements/](custom-elements/). Everything particular to
a platform comes from its docs pages, listed once in [Docs per platform](#docs-per-platform).

## When the request becomes a custom element

Read the request through this table before you call anything "not in the builder yet". The
first row that fits wins.

| The user wants | Build |
| :--- | :--- |
| a picture, or an animation that plays the same for everyone (confetti, a looping hero, a recorded demo) | a `video` (an animated WebP plays one frame), or an `image` for a still — no app code, and the file can change without an app release. **Not a custom element**, unless [the clip is too heavy](media.md#when-a-clip-will-not-do-offer-lottie) |
| an animation that reacts: fills to the user's number, answers a tap, follows a state (a plant that grows with the streak, a mascot that waves on tap) | a custom element: [lottie.md](custom-elements/lottie.md) or [rive.md](custom-elements/rive.md) |
| a map, places near the user | a custom element: [map.md](custom-elements/map.md) |
| a chart of the user's data, a chart the user drags along or taps | a custom element: [chart.md](custom-elements/chart.md) |
| the camera: a live preview, a scanner, a mirror | a custom element: [camera.md](custom-elements/camera.md) |
| any other view the app already has or can build: a 3D model, a native wheel, a game, a widget preview | a custom element with the generic shape below; no template |
| a native control whose value the flow uses: a picker, a slider, a scanner's result | a custom element with a `variable = field` row ([Data](#data-what-the-flow-passes-and-what-the-view-sends-back)), not an app message |
| something a button **does**: sign in, create an account, open the app's own screen | a custom action, not a custom element (a system permission: a `requestPermission` action). The element cannot run an action (below) |
| a native balance widget, spend button with a spinner, or native top-up control | a custom element: [coins.md](custom-elements/coins.md) |
| balance text that updates when the app reports a spend or purchase | an app-set String (a Number only for a condition that compares it): [trap 25](flow-schema.md#25-a-value-only-the-app-knows-is-an-app-set-variable) |
| a value the app knows, shown as text: a name, a streak number, a balance | an app-set variable (flow-schema.md trap 25), not a custom element |

A custom element and the other routes combine: the streak number as an app value in the title,
and the plant that grows to it as a custom element below.

## What it can and cannot do

What it is, read from the builder, the transformer and the SDKs:

- **The app draws everything inside the box.** The view reads the Type, the ID and the element's
  [Data](#data-what-the-flow-passes-and-what-the-view-sends-back): a text, a number, a true or
  false or an image set in the flow, and the live value of a flow variable. What the flow does not
  hold (a chart's series, the user's location) comes from the app's own code.
- **It acts on the flow only by writing a variable.** The element has no interactions: a tap
  inside the native view does not navigate, purchase or close. The builder offers no Interactions
  tab for it, and the transformer deletes any it finds. The view sends a value with the element's
  message, a `variable = field` row writes it to an app-set variable, and an On app value route on
  that variable ([trap 25](flow-schema.md#25-a-value-only-the-app-knows-is-an-app-set-variable))
  moves the flow. Keep every button with a flow action **outside** the box.
- **Taps inside the view stay inside the view.** A map pans, a chart answers a drag, a Rive
  mascot reacts. A link the view opens goes to the system browser.
- **The builder canvas shows the fallback, never the native view.** No render does, nor the
  Adapty mobile app's preview; only a device with an app build that serves the Type shows the
  real thing.
- **Users see the fallback** when their app version has no view for this Type, when their app's
  Adapty SDK is older than custom element support, when the Type or ID is spelled differently
  from the app's code, and when the app chooses not to draw (a missing file, a denied
  permission). So the flow can be published before the app release.
- **Platforms:** the native view is served by the Adapty SDK 4.4 and later on every platform. A
  React Native, Flutter, Unity, Kotlin Multiplatform or Capacitor app writes its views in its iOS
  and Android code, never as a component of its own framework
  ([Cross-platform apps](#cross-platform-apps)).
- **The native view changes only with an app release.** The fallback, the Type, the ID, the
  box's size and the Data values change with a flow publish; a field name the view reads is in the
  app's code, so a new name needs an app release.

## The shape

```json
"ce_plant": {
  "id": "ce_plant", "type": "custom-element",
  "props": {
    "customType": "lottie_animation", "customElementId": "streak_plant",
    "width": {"type": "fill"}, "height": {"type": "fixed", "value": 220},
    "layout": {"direction": "vertical", "alignH": "center", "alignV": "center",
               "distribution": {"type": "gap", "gap": 0}, "clipContent": false},
    "position": {"type": "relative"}
  }
}
```

The fallback is the element's ordinary hierarchy children, laid out by its `layout`:
`{"id": "ce_plant", "children": [{"id": "img_plant_still"}]}`. Build it with
`flowkit.custom_element()`, which enforces every rule below:

```python
fk.custom_element('lottie_animation', 'streak_plant', fixed_h=220,
                  fallback=[fk.image(fk.PLACEHOLDER, fixed_h=220, fit='fit')])
```

- **`customType`**: lowercase letters, digits and underscores only, never empty. Any other
  spelling stops the publish. Name it for the **kind** of view, so one app-side branch serves
  every box of it: `lottie_animation`, `map`, `line_chart`, `camera_preview`.
- **`customElementId`**: names **this** box, and the app may use it to pick the content: a
  Lottie file name, which chart. Use the same character set. Two boxes on one screen never share
  a Type and ID pair (the builder warns, and the app could not tell them apart); across screens
  and flows the same pair is the same view.
- **`customType` and `customElementId` live in base `props` only**, never in `propsByState`.
- **Height is `fixed`, unless the app's view sets its own.** A native view that sizes itself to
  its space, a map, a chart, a camera, collapses to almost nothing in a `hug` box. Take the height
  from the reference, or from the template. `hug` (`hug=True` in `flowkit`) is for a view the app
  gives a height of its own, such as an animation at a set size; ask the user when you cannot
  tell. Width is usually `fill`.
- **No `interactions`** on the element.
- **The fallback is required, and it is the design for every user the app does not serve.** A
  box with no children shows those users an empty area of its size. Make the fallback a finished
  piece: a still picture of the native view, styled to the box (`image` with the box's height and
  `objectFit`), or a short text block; for a picture nobody has a file for yet, the styled
  placeholder and ask from [media.md](media.md).
- **Fallback children are `relative` or `absolute`**, never `fixed`, and never a `bottom-sheet`,
  `sliding-sheet` or `footer`: the transformer refuses them and the whole box is dropped.
- **Keep essential UI outside the box.** Users see the native view **or** the fallback, never
  both: a Continue button or a price inside the fallback disappears for exactly the users whose
  app draws the view.
- **Not inside a carousel or another container that answers a swipe** when the view answers a
  drag (a map, a chart, a Rive mascot): one drag moves both.
- **Not inside a product card or another selectable element:** when the selection changes, the
  native view can lose its state (a played animation restarts, a map recentres).
- **`clipContent: true`** in `layout` clips the native view to the box's `borderRadius`. Set it
  whenever the box has rounded corners and the view fills it (a map, a camera).

`verify-config.py` reports each of these.

## Data: what the flow passes, and what the view sends back

Give the element Data when the view needs a value the flow decides (a title, a zoom level, a
mascot's picture, an answer from an earlier screen) or sends a value the flow uses (a picker's
choice, a slider's position). It has two parts, built with `flowkit` and passed to
`custom_element()`.

```python
name = fk.app_value('user_name', fallback='there')
age = fk.app_value('user_age', value_type='number', fallback=0)
zoom = fk.number_variable('map_zoom', 5)
fk.custom_element('map', 'gyms', fixed_h=240, fallback=[...],
    fixed_values=[
        fk.data_field('title', 'text', {'en': ['Gyms near ', fk.Var(name)],
                                        'de': ['Fitnessstudios bei ', fk.Var(name)]},
                      include_in_localizations=True),
        fk.data_field('pin', 'image', 'media/pin.json'),    # the upload's --json record
        fk.data_field('radius_km', 'number', 5),
        fk.data_field('dark', 'boolean', False)],
    variable_rows=[
        fk.data_row('zoom', zoom, 'toView'),                # zoom = map_zoom
        fk.data_row('age', age, 'toVariable'),              # user_age = age
    ])
```

- **Payload** (`props.fixedValues`) holds the fields the view reads from the published flow:
  `text` (plain text with flow variable tokens, no colour, font or link), `number`, `boolean` or
  `image` (a still image from `flows media upload`). A Text or Image field has its own catalog
  entry, `rich-string` or `image`, shared with nothing. Use a Text element to show Loader progress.
- **"Include in Localizations"** (`includeInLocalizations`, off when absent) is on a Text or Image
  field only. On, the field is a row of the Localizations panel and each language reaches the view;
  a language with no value shows the default one. Off, the view gets the default language only.
  Keep the saved translations when you turn the switch off.
- **Variables rows** (`props.variableRows`) tie a field name to a flow variable, String, Number or
  Boolean, and never create one. The receiver is on the left: `toView` is `field = variable`, the
  view reads the live value; `toVariable` is `variable = field`, the view's message writes the
  variable; `both` is `field <-> variable`, one name for both. A row the message writes needs an
  app-set variable (`app_value()`), since the write goes through the variable's name.
- **A `toView` row can also send a value the flow already has,** by its dotted id:
  `fk.data_row('price', 'plans.selectedProduct.prod_price', 'toView')`. The view reads it live,
  with this type:

  | Variable | Type the view reads |
  |---|---|
  | `<input customId>.value` | text for a text, email, password, number or phone input; a number for a wheel; a number (Unix milliseconds, no value until a pick) for a date, time or date-time picker |
  | `<input customId>.isValid` (not a number picker) | true or false |
  | `<single choice group>.selectedOptionId` | text: the option ID |
  | `<single choice group>.selectedOptionTitle` | text: the option's Title, `fk.selectable(..., custom_title='Rock')`; empty for an option with no Title, so give each option one (`verify-config.py` warns on one with none) |
  | `<toggle group>.isActive` | true or false |
  | `<loader customId>.isFinished` | true or false |
  | `<product group>.selectedProduct.<field>`, each product field | text in the store's locale and currency; true or false for `is_free_trial`, `is_pay_up_front`, `is_pay_as_you_go`, `is_monthly_plan`, `has_intro_price` |
  | `system.platform` (`ios` or `android`), `system.region`, `system.language` | text |

  A `selectedProduct` row reads the product group of its own screen, as a condition or a text
  does; in a reusable component, of each screen that places it. `verify-config.py` refuses it
  when one of those screens has no such group.
  The app reads each one with that type: on Android a true-or-false or number read of a text gets
  no value. Some values can be empty, and the view handles that: no region or language on the
  device, an `offer_*` field of a product with no offer, a product the store did not return, a
  per-period price with no subscription period (no value); an `intro_*` text with no intro phase
  (empty text). Not offered: loader progress, multi choice lists, progress bar values,
  `sdk.version`, a fixed product, and any of these on a row the message writes.
- **Names are the contract with the app's code.** Take each name from the developer, character for
  character: never empty, no space at either end. A field name is unique in the element across
  all value types; a row name is read by one row and written by one row.
- **A Text or Image field needs its default-language value**, also with the switch off, or the
  publish stops. Without the file for an Image field, ask for it ([media.md](media.md)).
- **A row the message writes** cannot sit in a reusable component, and its box's Type and ID are
  unique on the screen. When two rows for one variable receive valid values in the same message,
  the lower row wins. With `both`, the value the view writes comes back to it at the next redraw.
  The view ignores an equal value.
- **The message only writes.** To move the flow on what the view sent, add an On app value route
  for that variable to the screen. A value that app code outside the view sends (a balance, the
  layer of a cross-platform framework) stays an app message
  ([trap 25](flow-schema.md#25-a-value-only-the-app-knows-is-an-app-set-variable)).

`flowkit.config()` moves each Text and Image value into the catalog. In a fetched config, set the
two props on the element and run `fk.catalog_data(doc)`: `localization.py catalog` does not move
them. Run `verify-config.py` and the server validation in Phase 3 before saving the draft.

## What you tell the user

A custom element is a route the user takes **with an app release**, so the reply says so once,
in this shape. The shape to follow, not words to copy:

> The plant is a **custom element**: a box on the screen that your app fills with its own
> Lottie animation, so it can grow to each user's real streak. Flow Builder has no Lottie element
> of its own yet.
>
> - **In the flow now:** a 220 pt box on the Streak screen, Type `lottie_animation`, ID
>   `streak_plant`. Until your app draws it, users see a still picture of the plant there.
> - **In your app:** a view for that Type and ID that plays the Lottie file up to the streak.
>   It needs Adapty iOS SDK 4.4 or later and ships with your next app release; older versions keep
>   the picture. How it is set up: https://adapty.io/docs/custom-element-lottie-animation
>
> I can add that view to your app. Want me to?

- Name the **Type and ID** exactly: the user types them into code or sees them in the builder.
  With Variables rows, give each line `verify-config.py` prints under "Variables rows", as it is:
  a row on an Element, Product or System variable names the type the view reads.
- Say what users see until the app draws it (the fallback), and that it ships with an **app
  release**.
- Name the app's own SDK in the "In your app" line.
- Link the recipe for the app's platform from [Docs per platform](#docs-per-platform), or its
  setup page when the template has no recipe, without `.md`. With no app yet, link the general
  page https://adapty.io/docs/flow-custom-elements.
- **Offer the app code, and on a yes write it** (below). Never a snippet in the reply in place of
  the change.
- List the custom element in the phase 5 summary like any other element, and never call it
  "not possible": the builder has no element for the thing, the app can draw it.

## On a yes: the app's view

The app side is this skill's, like an app value's: `adapty-integration` gets the SDK into an
app, and a custom element comes later in the app's life. Read the Type and ID list off the bytes
you wrote, never from memory:

```bash
jq -r '[.screens[], (.components // {} | .[])] | .[] | (.elements.map // .map) | .[]
  | select(.type == "custom-element") | "\(.props.customType)\t\(.props.customElementId)"' flow.json
```

1. **Find the app's code.** Usually the workspace you are in; if no app project is reachable,
   ask for its path rather than guess one.
2. **Check the platform, and fetch its pages** from [Docs per platform](#docs-per-platform): the
   setup page, and the template's recipe when it has one. Fetch only that platform's column. The
   pages own every platform detail: the SDK version, the resolver and its registration, the
   library, where the file goes, the permission declaration, the device test. This file owns the
   rules they serve. A cross-platform app follows [Cross-platform apps](#cross-platform-apps). An app below the SDK version the setup page names
   needs the update first: say so, ask before touching the dependency, and on a yes apply the
   SDK update page.
3. **Find where the app shows flows.** None: the app does not render flows yet, which is SDK
   integration, so offer `adapty-integration` instead. Then pick where the view is registered:
   - **App-wide, once at launch: the default.** Every flow and A/B test that uses the Type then
     gets the view with no app release. Add a case to the app's existing app-wide registration
     when it has one.
   - **For one flow, when its configuration is fetched:** only when the view needs data the app
     has only when it opens that flow, such as answers from an earlier flow
     ([chart.md](custom-elements/chart.md)). Those values are fixed at the fetch, and this
     registration replaces the app-wide one in that flow, so it hands every other Type on to the
     app-wide one. A cross-platform app has no per-flow registration
     ([Cross-platform apps](#cross-platform-apps)).
4. **Write the view** the template's "What the app's view does" describes, in its own file, with
   the library the recipe names added the way the project adds packages; a template with no
   recipe uses the platform's usual library for it.
5. **Register it for the Type**, as the setup page says. Match the Type and ID letter for
   letter, return no view for any other pair and whenever the view's file or data is missing, so users see the fallback. A permission
   returns no view only when it was denied before the screen opened; when it is not answered
   yet, the view asks for it, and when the user denies it on the screen, the view stays and says
   how to allow it in Settings. The element's Data is read, and its message sent, as the setup
   page shows, under the field names of the flow. Data that comes from the app (the streak, the
   level) is read where the app already holds it, and the view observes it, so the screen shows
   the current value each time it opens; a value copied in at registration stays as it was. Ask
   when you cannot find the data, never pass a sample value.
6. **Build if the project lets you,** and show the diff in one line per file. Add any
   permission declaration the pages name.

Keep the change to the view, its registration and what they need. The app's models and its
other screens are not this skill's to edit.

## Docs per platform

Agents fetch these `.md` URLs; the user gets the same URL without `.md`. A recipe's Type, ID and
fallback conditions are the template's; its code is the platform's.

| Page | iOS | Android |
| :--- | :--- | :--- |
| Setup: the view, the resolver, app-wide or per-flow registration, the device test | https://adapty.io/docs/ios-flow-custom-elements.md | https://adapty.io/docs/android-flow-custom-elements.md |
| Recipe: [Lottie](custom-elements/lottie.md) | https://adapty.io/docs/custom-element-lottie-animation.md | https://adapty.io/docs/android-custom-element-lottie-animation.md |
| Recipe: [chart](custom-elements/chart.md) | https://adapty.io/docs/custom-element-interactive-chart.md | https://adapty.io/docs/android-custom-element-interactive-chart.md |
| Recipe: [map](custom-elements/map.md) | https://adapty.io/docs/custom-element-map.md | https://adapty.io/docs/android-custom-element-map.md |
| SDK update to 4.4 | https://adapty.io/docs/migration-to-ios-sdk-44.md | https://adapty.io/docs/migration-to-android-sdk-44.md |

A new native platform or recipe is a new column or row here, never a new file. Where a page does not
show a call, read the SDK source at the release tag the app depends on
([iOS](https://github.com/adaptyteam/AdaptySDK-iOS), [Android](https://github.com/adaptyteam/AdaptySDK-Android),
search it for "custom element") rather than guess a signature. What the pages do not say yet:

- **iOS:** flows need iOS 16, so an app that targets iOS 15 wraps its flow code in an
  availability check when it updates to 4.4.
- **Android camera:** CameraX returns the camera provider as a Guava future, and the Adapty UI
  module brings Guava at runtime only: add `com.google.guava:guava` (the `-android` version the
  Adapty UI module resolves to) as the app's own dependency, or the app does not compile.

### Cross-platform apps

A React Native, Flutter, Unity, Kotlin Multiplatform or Capacitor app on its Adapty SDK 4.4 or
later draws custom elements with the native resolver of each platform it ships: the views and the
resolver are Swift and Kotlin (Java in Unity) in its iOS and Android code, set once at launch for
every flow, with no per-flow registration. A component of the app's own framework cannot be a
custom element, and native code cannot read the framework's state: the app hands a value over the
way it already shares data with native code, before the flow opens. Its pages own the rest
(where each file goes, the Android UI library, the device test):

| Platform | Setup page (it links its recipes) |
| :--- | :--- |
| React Native | https://adapty.io/docs/react-native-flow-custom-elements.md |
| Flutter | https://adapty.io/docs/flutter-flow-custom-elements.md |
| Unity | https://adapty.io/docs/unity-flow-custom-elements.md |
| Kotlin Multiplatform | https://adapty.io/docs/kmp-flow-custom-elements.md |
| Capacitor | https://adapty.io/docs/capacitor-flow-custom-elements.md |

## Checking it

A render can confirm the box's size and the fallback's look, nothing else. When `flows config
preview` refuses a screen holding the box, render a copy with the box's `type` set to `stack` (its
props and children unchanged) to check the layout, and say the render is that stand-in. Say in the
honest-scope line what no render shows: the native
view is checked on a device, with a build that serves the Type, on a registered test device so
the published flow is not cached. The app-side checks, in plain words, are in each template.
