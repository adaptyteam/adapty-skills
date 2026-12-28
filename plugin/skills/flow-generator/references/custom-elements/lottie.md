# Template: a Lottie animation that follows the user

Rules, shape and the reply: [custom-elements.md](../custom-elements.md). This file holds only what
is particular to Lottie.

Lottie earns a custom element when the animation is a designer's illustration **and** it changes
per user or answers a tap. Three shapes do that:

- **An illustration that grows to the user's number.** A plant that grows with the streak, a
  character that climbs to the user's level, a jar that fills with the coins they saved. The app
  plays the file from its start to the user's progress and stops there.
- **A segment per user.** One file with named markers, such as `calm`, `focused` and `energized`;
  the app plays the segment that matches what it knows about the user: their plan, their goal, an
  answer from an onboarding. An answer from earlier in the same flow reaches the view when a Set
  Variable writes it to a flow variable and a `field = variable` row passes that variable
  ([Data](../custom-elements.md#data-what-the-flow-passes-and-what-the-view-sends-back)).
- **An answer to a tap.** The app's view catches the tap and plays the file, or one marked segment
  of it, once: a bell that rings, a mascot that waves.

**Does not fit:**

- An animation that plays the same for everyone: a `video` (an animated WebP plays one frame).
  No app release, and the file can be replaced in the builder. The exception is a flat drawing
  [too heavy as a clip](../media.md#when-a-clip-will-not-do-offer-lottie): the app loops the file.
- A plain progress ring or bar: the app draws one natively in a few lines, with no Lottie file.
  It is still a custom element when the user asks for it, and the docs recipe below is one; say
  that a native view does the job, and build the box either way.

## The box

| Field | Value |
| :--- | :--- |
| Type | `lottie_animation`, for every Lottie box in the app |
| ID | the animation's name, which is also the file's name in the app, such as `streak_plant` for `streak_plant.json` |
| Height | fixed, from the reference; a square animation in a full-width box sits centred, so give the box `alignH`/`alignV` `center` |
| Width | `fill` |

```python
fk.custom_element('lottie_animation', 'streak_plant', fixed_h=260,
                  align_h='center', align_v='center',
                  fallback=[fk.image(fk.PLACEHOLDER, fixed_h=260, fit='fit')])
```

**Fallback:** a still frame of the illustration at a representative state (the plant half grown,
the mascot in its resting pose), as an `image` with `fit='fit'` at the box's height. Ask the user
for that frame with the other asset asks.

**Around the box:** the number the illustration shows (the streak, the level), in text beside it
as an app-set value. The text also reaches users who see the fallback.

## What the app's view does

Tell the user, in plain words; on a yes, this is what you write ([custom-elements.md](../custom-elements.md#on-a-yes-the-apps-view)):

- Adds Lottie to the app and the animation file to the app, named after the ID.
- **Grows to a number:** plays the file from the start to the user's progress (0 to 1) once and
  stops; the app works the progress out from its own data, and the view follows that data, so
  the screen shows the current streak each time it opens. The file needs nothing grown on its
  first frame, fully grown on its last, and a steady pace with no easing, or halfway through the
  file is not half the progress: say so to whoever makes the file.
- **A segment per user:** plays the segment between the markers named for the user's state, and a
  default segment when the app does not know it. The marker names are a contract between the file
  and the code: list them for the user.
- Draws nothing when the file is missing, so users see the fallback instead of an empty box.

Docs: the Lottie recipe in [Docs per platform](../custom-elements.md#docs-per-platform) (it fills
a streak ring; the setup is the same for any Lottie file).

## On the device

Open the screen at a few progress values (0, half, full), or once per segment, and check what
plays; remove the file from a build to see the fallback.
