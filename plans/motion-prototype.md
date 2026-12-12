---
status: done
depends: [seed-world]
specs:
  - specs/screens/map-viewer.md
pr: 14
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
- [x] The motion rule holds: no vehicle is drawn off its line or ahead of its latest synthetic update.
- [x] A vehicle layer is chosen, with the reason recorded.
- [ ] If 60 frames per second at 500 vehicles is not met on either device, the spec is amended in its own commit before the viewer plan starts.

## Risks / unknowns

- **The target is unproven.** 60 frames per second on a phone with a tilted map is a target, not a fact. This plan exists to find out.
- **Device choice.** Results depend on the reference devices, which are an open question in the spec.

## Notes

- The prototype is in [`prototypes/motion/`](../prototypes/motion/README.md). Neither this plan nor the architecture spec named a directory; `prototypes/` is now recorded in [architecture.md](../specs/architecture.md#repo-layout).
- **Measured only headless, on a server with no GPU.** WebGL was SwiftShader (software). The first criterion stays unchecked: no named laptop or phone was measured. The fourth stays unchecked too: whether 60 frames per second at 500 vehicles holds on a device is unknown, so there is nothing yet to amend. Both move to [`map-viewer`](map-viewer.md).
- Results, 60 s per cell at pitch 50, are in the [prototype README](../prototypes/motion/README.md#headless-results). With the target look every layer ran at 1 to 3 fps at every N: the map's software drawing was the cost. With a plain 640 x 400 look, deck.gl icons and MapLibre symbols matched up to 500 vehicles (18.8 and 19.2 fps at 500) and the deck.gl TripsLayer was slowest (7.4 fps). deck.gl icons used about 3 ms of main thread per frame against 5 to 9 ms for MapLibre symbols, whose position updates fell behind its frame rate from 1000 vehicles.
- **Chosen layer: deck.gl `IconLayer` interleaved in MapLibre, interpolated on the CPU each frame.** Reason: the same frame rate as MapLibre symbols where they could be told apart, half the main-thread time, and new positions in every frame. Recorded in [map-viewer.md](../specs/screens/map-viewer.md#vehicle-layer).
- The plan asked for 100, 300 and 500 vehicles. The headless run covered 50, 100, 200, 300, 500, 1000 and 2000. The device button runs 100, 300 and 500 for 9 s each, not 60 s, so a person gets a table in under two minutes; `bench.py --preset full` keeps the 60 s runs.
- The plan reports median and 5th percentile fps; the result JSON has both, plus mean, worst one-second window, frame time percentiles and dropped frames.
- Pins: MapLibre GL JS 5.24.1 and deck.gl 9.4.2 from jsDelivr with integrity hashes. MapLibre 6 ships only as ES modules with a separate worker file that a page cannot load across origins without extra setup, so the prototype stayed on 5.x. Playwright 1.66.0 for the headless scripts.
- The server was shared and busy (load average about 16 on 8 cores) during the runs, so single cells are noisy.

## Follow-ups

- Deferred to [`map-viewer`](map-viewer.md): measure the prototype on a named mid-range laptop and phone with the one-button run, and amend the performance target in [map-viewer.md](../specs/screens/map-viewer.md#performance-target) if 60 fps at 500 vehicles is not met.
