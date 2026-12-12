---
status: in-progress
depends: [realtime-service, motion-prototype]
specs:
  - specs/screens/map-viewer.md
  - specs/world/base-map.md
  - specs/architecture.md
---

# Plan: Map viewer

## Scope

In:

- The viewer page served at `/` with its assets under `/viewer/`, as in [map-viewer.md](../specs/screens/map-viewer.md).
- Base map styling, the vehicle layer chosen by [`motion-prototype`](motion-prototype.md), the clock and the camera hash.
- Self-hosted glyphs and scripts, with no requests to other hosts: pinned files fetched with hashes by `null-island viewer-assets`, never committed.
- Provisional generated buildings for the downtown blocks, served as their own file and labelled provisional, so the tilted look has something to extrude. Amended: the plan first put hand-made buildings in `world/map.geojson`, but how buildings enter the base map is still open ([base-map.md](../specs/world/base-map.md#open-questions)), so the viewer gets a stopgap that is not part of the world ([map-viewer.md](../specs/screens/map-viewer.md#buildings)).
- The time form, the legend and read-only details on hover or tap ([map-viewer.md](../specs/screens/map-viewer.md#actions)).
- A headless browser check of the viewer against the real service, as CI check 9 ([architecture.md](../specs/architecture.md#continuous-integration)).

Out:

- Any interaction beyond the camera, the time form and the details label.
- Buildings in the base map, and buildings outside downtown; they can follow by pull request once the base map spec settles how.
- A control to choose a profile in the viewer, while `baseline` is the only one.

## Implements

- `specs/screens/map-viewer.md`: route, data, assets, display rules, buildings, details, actions, performance target.
- `specs/world/base-map.md`: the note that the viewer's provisional buildings are not part of the world.
- `specs/architecture.md`: the viewer package, `dist/viewer/vendor/`, the image fetching the viewer's files at build, CI check 9.

## Approach

1. Generate the provisional buildings in Python from the base map and alignments with shapely, keeping the rules M4 and M6 would apply to real buildings, and serve them at `/viewer/buildings.geojson`.
2. Write the MapLibre style from the world files' tags.
3. Load the schedule zip in the browser for shapes and trips, and poll VehiclePositions in protobuf.
4. Animate with the chosen layer and the "one update behind" rule. The [motion prototype](motion-prototype.md) settled the layer: a deck.gl `IconLayer` interleaved in MapLibre (`MapboxOverlay`, `interleaved: true`), placed below the buildings, with positions interpolated along the shape on the CPU each frame and only the position and angle attributes updated ([map-viewer.md](../specs/screens/map-viewer.md#vehicle-layer)). Its projection, interpolation and motion check in [`prototypes/motion/motion.js`](../prototypes/motion/motion.js) can be carried over. Serve deck.gl from the service, as MapLibre is.
5. Pass `at`, `speed`, `profile` and `seed` through to the feed, with `from` set at page load. `scenario` was renamed `profile` by [`profiles-and-seeds`](profiles-and-seeds.md); the viewer spec still says `scenario` and is brought in line here, with whether the viewer remembers a profile in the `null-island-profile` cookie ([endpoints](../specs/api/endpoints.md#choosing-the-profile)). The service answers `400` for `from` without `speed`, so send `from` only with `speed`. Keep the passed names in one list. Serve the page under `/p/<profile>/` too and read the feeds under the same prefix; show the profile and seed from the response headers.
6. Add the `/` and `/viewer/` routes to `src/null_island/service.py`, which answers 404 there until then (deferred from [`realtime-service`](realtime-service.md)). Add them in one place, from the viewer package.
7. Before the viewer is built out, run the prototype's one-button benchmark on a named mid-range laptop and phone, record the results in its [device results](../prototypes/motion/README.md#device-results), and amend the performance target in the spec in its own commit if 60 frames per second at 500 vehicles is not met (deferred from [`motion-prototype`](motion-prototype.md)).

## Validation

- [ ] The browser's network log shows requests only to the service's own host.
- [ ] Every vehicle in a VehiclePositions response is drawn, in its line's colour, on its line.
- [ ] With `?at=` fixed, the view shows the same vehicles in the same places on every load.
- [ ] With `?speed=60`, vehicles move smoothly and never jump backward.
- [ ] Measured frame rate at the seed's peak vehicle count on the reference laptop and phone is recorded, against the target in the spec.
- [ ] The viewer offers no control that changes the world.
- [ ] `null-island serve` serves the viewer at `/` and its assets under `/viewer/` (deferred from [`realtime-service`](realtime-service.md)).
- [ ] `specs/screens/map-viewer.md` passes `profile`, not `scenario`, and says whether the viewer keeps a profile in the `null-island-profile` cookie (deferred from [`profiles-and-seeds`](profiles-and-seeds.md)).
- [ ] Provisional downtown buildings are served at `/viewer/buildings.geojson`, byte-identical for the same world, on land and clear of roads, parks, lakes, surface alignments and each other; nothing is written to `world/`.
- [ ] The headless check passes against the real service: no console errors, network layers present, as many vehicles drawn as the feed has at a weekday 08:00, motion between updates at a multiple, none at 03:00.
- [ ] The time form, legend and details label work on a phone-sized and a laptop-sized viewport.
- [ ] Screenshots of the whole island and of downtown at a weekday 08:00 are committed under `docs/images/`, each under 300 KB, and the README shows the first.
- [ ] The motion prototype's benchmark is recorded for a named laptop and a named phone, and the spec's performance target is amended first if 60 frames per second at 500 vehicles is not met on either (deferred from [`motion-prototype`](motion-prototype.md)).

## Risks / unknowns

- **Schedule zip size in the browser.** Parsing all stop times is unnecessary for drawing; read only the files the viewer needs, or settle the open question about a smaller build product.

## Notes

## Follow-ups
