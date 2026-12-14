# Template: a camera preview

Rules, shape and the reply: [custom-elements.md](../custom-elements.md). This file holds only what
is particular to the camera.

**Fits** a live camera on a screen: a preview before a body or skin scan, a mirror, a barcode or
document scanner, a "point at your plant" step in an onboarding.

**A result the flow branches on** (a scanned code, a detected skin type) goes back in the
element's message: a `variable = field` row writes it to an app-set String, and an On app value
route on that variable moves the flow
([Data](../custom-elements.md#data-what-the-flow-passes-and-what-the-view-sends-back)).

## The box

| Field | Value |
| :--- | :--- |
| Type | `camera_preview` |
| ID | what it is for, such as `skin_scan` |
| Height | fixed, never `hug`; usually tall (360–480 pt) or a square |
| Width | `fill`, with `borderRadius` and `clip=True` |

```python
fk.custom_element('camera_preview', 'skin_scan', fixed_h=420, corner=fk.radius(24), clip=True,
                  fallback=[fk.image(fk.PLACEHOLDER, fixed_h=420, fit='cover',
                                     corner=fk.radius(24))])
```

**Fallback:** a photo or an illustration of what the camera would show.

**Around the box:** one line that says why the app wants the camera, above the box. The system
camera prompt appears when the view opens.

## What the app's view does

- Asks for camera access when it appears, only if the user has not answered yet.
- Starts the camera session when the view appears and **stops it when the view disappears**: the
  view goes away when the user moves to the next screen, and a session left running keeps the
  camera on.
- Draws nothing when the user denied camera access before the screen opened, so the fallback
  shows. When the user denies it on the screen, the view stays and says how to allow it in
  Settings.

Docs: no recipe yet; the setup page in [Docs per platform](../custom-elements.md#docs-per-platform).

## On the device

Allow the camera, check the preview fills the rounded box; go to the next screen and check the
camera indicator goes off; deny the camera in Settings and reopen to see the fallback.
