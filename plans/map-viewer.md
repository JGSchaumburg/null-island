---
status: done
depends: [realtime-service, motion-prototype]
specs:
  - specs/screens/map-viewer.md
  - specs/world/base-map.md
  - specs/architecture.md
pr: 16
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

- [x] The browser's network log shows requests only to the service's own host.
- [x] Every vehicle in a VehiclePositions response is drawn, in its line's colour, on its line.
- [x] With `?at=` fixed, the view shows the same vehicles in the same places on every load.
- [x] With `?speed=60`, vehicles move smoothly and never jump backward.
- [ ] Measured frame rate at the seed's peak vehicle count on the reference laptop and phone is recorded, against the target in the spec.
- [x] The viewer offers no control that changes the world.
- [x] `null-island serve` serves the viewer at `/` and its assets under `/viewer/` (deferred from [`realtime-service`](realtime-service.md)).
- [x] `specs/screens/map-viewer.md` passes `profile`, not `scenario`, and says whether the viewer keeps a profile in the `null-island-profile` cookie (deferred from [`profiles-and-seeds`](profiles-and-seeds.md)).
- [x] Provisional downtown buildings are served at `/viewer/buildings.geojson`, byte-identical for the same world, on land and clear of roads, parks, lakes, surface alignments and each other; nothing is written to `world/`.
- [x] The headless check passes against the real service: no console errors, network layers present, as many vehicles drawn as the feed has at a weekday 08:00, motion between updates at a multiple, none at 03:00.
- [x] The time form, legend and details label work on a phone-sized and a laptop-sized viewport.
- [x] Screenshots of the whole island and of downtown at a weekday 08:00 are committed under `docs/images/`, each under 300 KB, and the README shows the first.
- [ ] The motion prototype's benchmark is recorded for a named laptop and a named phone, and the spec's performance target is amended first if 60 frames per second at 500 vehicles is not met on either (deferred from [`motion-prototype`](motion-prototype.md)).

## Risks / unknowns

- **Schedule zip size in the browser.** Parsing all stop times is unnecessary for drawing; read only the files the viewer needs, or settle the open question about a smaller build product.

## Notes

- **Two validation criteria stay open: no laptop or phone was measured.** This server has no GPU; WebGL ran in software (SwiftShader). The headless check measured a median frame time of about 33 ms at 1024 x 700 with the 77 vehicles of a weekday 08:00, a floor for this machine only. The spec's performance target is unchanged because nothing yet shows it is missed. Approach step 7 (measure before building out) could not be done here. The protocol for a person: the one-button run in [the prototype README](../prototypes/motion/README.md#measure-a-laptop-or-a-phone) on a named laptop and phone, results in its device table, then the same devices on the viewer at `/?at=2027-03-01T08:00:00Z&speed=60`, and amend the target in [map-viewer.md](../specs/screens/map-viewer.md#performance-target) first if 60 frames per second at 500 vehicles is not met.
- Verified by `tests/test_viewer_browser.py --viewer` against the real service: 77 vehicles drawn at `2027-03-01T08:00:00Z` against 77 entities in the feed, none at 03:00, motion between updates at 60x with nothing drawn ahead of the latest update or behind the previous one and nothing more than 0.5 m off its shape, no console errors, no request to another host, `/p/baseline/` read under the prefix, a 390 x 844 viewport. Two loads of the same fixed `at` drew identical positions (checked by hand with the same browser).
- Decisions now in the specs: pinned third-party files fetched by `null-island viewer-assets` and never committed ([assets](../specs/screens/map-viewer.md#assets)); provisional generated buildings as their own file ([buildings](../specs/screens/map-viewer.md#buildings)), amended into this plan in its own commit; the time form only rewrites the URL; read-only details on hover or tap; `/p/<profile>/` serves the page ([endpoints](../specs/api/endpoints.md#the-profile-prefix)); the viewer never sets the profile cookie.
- Pins: MapLibre GL JS 5.24.1, deck.gl 9.4.2 as the core, layers and mapbox modules (1.1 MB against 2.1 MB for the full bundle), protobufjs 7.6.6 (full build, to parse the `.proto`), fflate 0.8.2, `gtfs-realtime.proto` from google/transit at `474750a`, Noto Sans Regular and Medium glyphs (0-255 only; every name is ASCII) from protomaps/basemaps-assets at `028c18f`. Playwright 1.66.0.
- Gotcha: MapLibre writes the camera into the URL hash as soon as the map is made, so "did the URL bring a camera" must be read before that.
- The provisional set has 922 boxes over the whole 16 x 16 downtown grid and takes about 1 s to generate at startup.
- Rebased over [`profiles-and-seeds`](profiles-and-seeds.md) (PR #15) before closing.
- The Docker image was not built here (no Docker access); see the follow-up.

## Follow-ups

- Deferred to [`always-on-deployment`](always-on-deployment.md): build the image, which now runs `null-island viewer-assets` at build time, and check the viewer's page and files answer from it read-only with no network.
- Tracked as: device measurement on a named laptop and phone, by the protocol in Notes; needs a person with the devices.
- Tracked as: a profile switcher in the viewer once a second profile exists (open question 2 in [map-viewer.md](../specs/screens/map-viewer.md#open-questions)).
