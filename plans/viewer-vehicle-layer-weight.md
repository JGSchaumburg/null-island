---
status: planned
depends: [viewer-lighter-start]
specs:
  - specs/screens/map-viewer.md
---

# Plan: A lighter vehicle layer, if it keeps the motion rules

## Scope

In: the weight of the vehicle layer on a phone's cold load. The deck.gl core, layers and MapLibre modules are 306,291 bytes compressed (1,117,407 as stored) of script for one icon layer, the largest part of a cold load after MapLibre itself. [viewer-lighter-start](viewer-lighter-start.md) measured the most any lighter layer could win, with the page served with no deck.gl at all and no vehicles drawn: on slow 3G at 6 times CPU throttling the map drew 7.8 s sooner (39.7 to 31.9 s, medians of three) and the clock ran 8.5 s sooner (55.2 to 46.7 s), and on 4G 1 to 2 s and 2 to 7 s sooner. A real layer would win less. This plan decides between:

- a MapLibre symbol layer, which the [motion prototype](motion-prototype.md) measured at 5 to 9 ms of main thread per frame against deck.gl's 3, and which fell behind from 1000 vehicles;
- a small WebGL layer of our own in MapLibre, not yet measured;
- deck.gl loaded after the map has drawn, so the map draws without waiting for it, with the loading line naming it while it loads;
- keeping deck.gl as it is.

Out: anything the map shows, the feeds and the motion rules, which stay as [vehicles](../specs/screens/map-viewer.md#vehicles) writes them.

## Implements

- `specs/screens/map-viewer.md`: the [vehicle layer](../specs/screens/map-viewer.md#vehicle-layer), the [loading line's steps](../specs/screens/map-viewer.md#loading-and-failures) if the layer loads after the map.

## Approach

1. Build each candidate behind the same `VehicleLayer` interface (`frame`, `pick`).
2. Measure each alone with the viewer-lighter-start harness: time to the map drawn and to the clock running, 4G and slow 3G at 4 and 6 times CPU throttling, three runs each, interleaved with `main`.
3. Measure main-thread time per frame at 500 vehicles with the motion prototype's camera path.
4. Keep a candidate only if it shortens the slow 3G, 6 times throttled load, costs no more main thread per frame than deck.gl's at 500 vehicles, and `fleet.check(...)` stays all zeros with deadheads showing.

## Validation

- [ ] Load times before and after for each candidate, under the four profiles, three runs each.
- [ ] Main thread per frame at 100, 500 and 1000 vehicles for each candidate.
- [ ] The motion check all zeros through the `--viewer` replays, with deadheads showing.
- [ ] Picking and the vehicle card work as before.
- [ ] No change to what the map shows.

## Risks / unknowns

- A symbol layer places icons in a worker: positions reach the screen a frame or more late, and from 1000 vehicles fewer new positions than frames reached the screen in the prototype.
- A custom WebGL layer is our own code to keep.
