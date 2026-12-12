---
status: planned
depends: [seed-world]
specs:
  - specs/screens/map-viewer.md
---

# Plan: Motion prototype

## Scope

In:

- A throwaway browser page that draws the seed base map with MapLibre GL JS and animates synthetic vehicles along the seed lines with the "one update behind" rule from [map-viewer.md](../specs/screens/map-viewer.md#vehicles).
- Measured frame rates for 100, 300 and 500 vehicles on a mid-range laptop and a mid-range phone, for each vehicle layer tried.
- A decision on the vehicle layer: deck.gl over MapLibre (the candidate) or MapLibre's own layers.

Out:

- Reading the real realtime feed, the clock, labels and the finished look: [`map-viewer`](map-viewer.md).
- Shipping the prototype. It is evidence, not product.

## Implements

- `specs/screens/map-viewer.md`: the performance target and the smooth motion rule, as a measurement.

## Approach

1. Load `world/map.geojson` and `world/alignments.geojson` directly. No server beyond a static file server.
2. Generate synthetic vehicles in the browser: N vehicles spread along the lines, each moving at a constant speed, with a fake feed update every 5 seconds that the animation trails by one update.
3. Build the vehicle layer twice: deck.gl overlaid on MapLibre, and MapLibre symbol or circle layers updated per frame.
4. Measure frame times over 60 seconds with the camera tilted to 50 degrees and slowly rotating. Report median and 5th percentile frames per second.
5. Write the results and the chosen layer into this plan's Notes, and change [map-viewer.md](../specs/screens/map-viewer.md#performance-target) if the target needs to move.

## Validation

- [ ] Frame rates measured and recorded for 100, 300 and 500 vehicles, for each layer, on a named laptop and a named phone.
- [ ] The motion rule holds: no vehicle is drawn off its line or ahead of its latest synthetic update.
- [ ] A vehicle layer is chosen, with the reason recorded.
- [ ] If 60 frames per second at 500 vehicles is not met on either device, the spec is amended in its own commit before the viewer plan starts.

## Risks / unknowns

- **The target is unproven.** 60 frames per second on a phone with a tilted map is a target, not a fact. This plan exists to find out.
- **Device choice.** Results depend on the reference devices, which are an open question in the spec.

## Notes

## Follow-ups
