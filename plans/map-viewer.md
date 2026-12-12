---
status: planned
depends: [realtime-service, motion-prototype]
specs:
  - specs/screens/map-viewer.md
  - specs/world/base-map.md
---

# Plan: Map viewer

## Scope

In:

- The viewer page served at `/` with its assets under `/viewer/`, as in [map-viewer.md](../specs/screens/map-viewer.md).
- Base map styling, the vehicle layer chosen by [`motion-prototype`](motion-prototype.md), the clock and the camera hash.
- Self-hosted glyphs and scripts, with no requests to other hosts.
- Buildings for the downtown blocks, added to `world/map.geojson`, so the tilted look has something to extrude.

Out:

- Any interaction beyond the camera.
- Buildings outside downtown; they can follow by pull request.

## Implements

- `specs/screens/map-viewer.md`: route, data, display rules, actions, performance target.
- `specs/world/base-map.md`: the `building` kind.

## Approach

1. Settle how buildings are made (the open question in [base-map.md](../specs/world/base-map.md#open-questions)) and add them to the world with validator rules M4 and M6 passing.
2. Write the MapLibre style from the world files' tags.
3. Load the schedule zip in the browser for shapes and trips, and poll VehiclePositions in protobuf.
4. Animate with the chosen layer and the "one update behind" rule.
5. Pass `at`, `speed`, `scenario` and `seed` through to the feed, with `from` set at page load. The service answers `400` for `from` without `speed`, so send `from` only with `speed`.
6. Add the `/` and `/viewer/` routes to `src/null_island/service.py`, which answers 404 there until then (deferred from [`realtime-service`](realtime-service.md)).

## Validation

- [ ] The browser's network log shows requests only to the service's own host.
- [ ] Every vehicle in a VehiclePositions response is drawn, in its line's colour, on its line.
- [ ] With `?at=` fixed, the view shows the same vehicles in the same places on every load.
- [ ] With `?speed=60`, vehicles move smoothly and never jump backward.
- [ ] Measured frame rate at the seed's peak vehicle count on the reference laptop and phone is recorded, against the target in the spec.
- [ ] The viewer offers no control that changes the world.
- [ ] `null-island serve` serves the viewer at `/` and its assets under `/viewer/` (deferred from [`realtime-service`](realtime-service.md)).
- [ ] Downtown buildings exist in `world/map.geojson` and pass validation.

## Risks / unknowns

- **Schedule zip size in the browser.** Parsing all stop times is unnecessary for drawing; read only the files the viewer needs, or settle the open question about a smaller build product.

## Notes

## Follow-ups
