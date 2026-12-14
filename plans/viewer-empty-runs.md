---
status: planned
depends: [non-revenue-realtime]
specs:
  - specs/behaviors/non-revenue.md
  - specs/screens/map-viewer.md
---

# Plan: the viewer's empty runs toggle

## Scope

In: the **Empty runs** toggle, off by default, kept in the URL as `empty=1`. Hollow markers for vehicles with no trip, their card, and straight-line sliding between positions.

Out: any change to what the feeds say.

## Implements

- `specs/behaviors/non-revenue.md`: the viewer.
- `specs/screens/map-viewer.md`: the toggle.

## Approach

1. Add `non-revenue` to the profile the page reads while the toggle is on.
2. Draw vehicles with no trip by the spec's rule.

## Validation

- [ ] The headless browser test shows a pull-out leaving Waypoint Garage with the toggle on, and nothing with it off.
- [ ] A copied link keeps the toggle.

## Risks / unknowns

- A vehicle with no shape cannot follow a curve between updates. At 60 times speed a pull-out may cut a corner on screen. The rule that it is never drawn where the feed has not been still holds at each update.
