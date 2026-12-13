---
status: in-progress
depends: [stadium]
specs:
  - specs/screens/map-viewer.md
---

# Plan: the stadium's pitch, plaza and gates in the viewer

## Scope

In: the viewer draws the stadium's `pitch` and `plaza` as flat fills under the building and its `entrance` points as small marks with their gate letters ([map](../specs/screens/map-viewer.md#map)). They are in `world/map.geojson` already and not drawn.

Out: any change to the world, the feeds or traffic. Independent of the traffic plans.

## Implements

- `specs/screens/map-viewer.md`: the stadium's grounds.

## Approach

1. Two fill layers and one symbol layer from the `world` source, filtered by kind, ordered under the extrusions.
2. A screenshot of the stadium from above and at the default pitch.

## Validation

- [ ] The headless browser test finds the pitch, the plaza and the four gates drawn at the stadium, with `A` to `D`.
- [ ] No other layer changes, and the viewer tests pass.

## Risks / unknowns

- **Order.** A fill drawn over the road casing would hide the street edge. The plaza never overlaps a road (M9), so order among fills is enough.
