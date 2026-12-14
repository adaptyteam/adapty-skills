# Template: a chart of the user's data

Rules, shape and the reply: [custom-elements.md](../custom-elements.md). This file holds only what
is particular to a chart.

**Fits** a chart drawn from the user's own numbers: a projected weight, savings over time, sleep
by night, progress to a goal. The user can drag along it or tap a point to read a value.

**Does not fit** an illustrative curve that is the same for everyone: a picture, as an `image`
([media.md](../media.md) draws one when there is no file).

## Where the numbers come from

A Data field holds one value, never a list, so the flow cannot hand the chart a series. The usual
case is an onboarding that asks for the numbers and a paywall that shows the chart; then:

1. The **onboarding flow** asks with inputs (a `number-input` per value, format `integer` so the
   app reads the same digits in every locale), each with a `customId` the app reads.
2. The **app** collects the answers from the flow's events, works out the series, and holds it.
3. The **paywall** is a separate flow with the chart, and the app hands its view the series
   when it fetches the paywall's configuration, the one case for registering the view for one
   flow. The series is fixed from that fetch, so the app fetches after the onboarding closes.
   A cross-platform app has no per-flow registration: it hands the series to its native code
   before showing the paywall ([Cross-platform apps](../custom-elements.md#cross-platform-apps)).

When the inputs are in the same flow as the chart and the view draws its curve from a few numbers
(the current and the goal weight), a Set Variable copies each answer into a Number variable and a
`field = variable` row passes it to the view
([Data](../custom-elements.md#data-what-the-flow-passes-and-what-the-view-sends-back)). A series
the app works out keeps the two flows, onboarding then paywall.

## The box

| Field | Value |
| :--- | :--- |
| Type | `line_chart`, `bar_chart`, or one Type per kind of chart the app draws |
| ID | the series, such as `weight_goal` |
| Height | fixed, never `hug`; 200–260 pt |
| Width | `fill` |

```python
fk.custom_element('line_chart', 'weight_goal', fixed_h=240,
                  fallback=[fk.image(fk.PLACEHOLDER, fixed_h=240, fit='fit')])
```

**Fallback:** a sample chart of the same kind, as an `image`. The number that matters (the goal
weight, the date it is reached) goes in text **outside** the box as an app-set value, so it reaches
users who see the fallback too.

**Placement:** never inside a `carousel` when the user drags along the chart.

## What the app's view does

- Draws the chart with the app's chart library from the series the app holds.
- Answers a drag or a tap by marking the point and showing its value.
- Draws nothing when the series is missing, so the fallback shows.

Docs: the chart recipe in [Docs per platform](../custom-elements.md#docs-per-platform).

## On the device

Finish the onboarding with real values and check the line starts and ends where they say; drag
along it and read a few weeks.
