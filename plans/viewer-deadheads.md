---
status: in-progress
depends: [non-revenue-realtime]
specs:
  - specs/behaviors/non-revenue.md
  - specs/screens/map-viewer.md
---

# Plan: the viewer's ghosted deadheads

## Scope

In: deadheading vehicles drawn ghosted on the map, as the owner decided on 2026-12-14 (decision 1 in `specs/behaviors/non-revenue.md`). The viewer reads VehiclePositions with `non_revenue=1` and draws each vehicle with no trip as a lighter, translucent marker in its mode's grey. They are shown by default. A control in the legend, **Deadheads**, hides them, and is kept in the URL as `deadheads=0`. Their card, and straight-line sliding between positions.

Out: any change to what the feeds say, and any change to the public feed URLs the page shows a reader.

## Implements

- `specs/behaviors/non-revenue.md`: the viewer.
- `specs/screens/map-viewer.md`: ghosted deadheads and the control.

## Approach

1. Add `non_revenue=1` to the VehiclePositions requests while the control is on, and drop it while it is off.
2. Draw vehicles with no trip by the spec's rule.

## Validation

- [ ] The headless browser test shows a ghosted pull-out leaving Waypoint Garage by default, and none with `deadheads=0`.
- [ ] A copied link keeps the control off.
- [ ] With the control off, the page's VehiclePositions requests carry no `non_revenue`.

## Risks / unknowns

- A vehicle with no shape cannot follow a curve between updates. At 60 times speed a pull-out may cut a corner on screen. The rule that it is never drawn where the feed has not been still holds at each update.
- Ghosted markers must stay legible against the depots' fills and the roads. Look at them at the default pitch before closing.
