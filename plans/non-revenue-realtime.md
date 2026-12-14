---
status: planned
depends: [vehicle-day]
specs:
  - specs/behaviors/non-revenue.md
  - specs/feeds/gtfs-realtime.md
  - specs/api/endpoints.md
  - specs/behaviors/determinism.md
---

# Plan: deadheads in VehiclePositions, by a request flag

## Scope

In: tests that hold the owner's rule, decided again on 2026-12-14 (decision 1 in `specs/behaviors/non-revenue.md`): vehicles outside scheduled service are excluded from the public realtime feeds, always, by default. The request flag `non_revenue=1` on the same feed URLs, which adds vehicles on deadheads and laid over at terminals to VehiclePositions with `vehicle`, `position` and `timestamp` and no trip descriptor. TripUpdates and Alerts accept the flag and ignore it.

Out: any profile factor or profile grammar for deadheads, which the flag replaces. The map's use of the flag ([viewer-deadheads](viewer-deadheads.md)).

## Implements

- `specs/behaviors/non-revenue.md`: what each public feed shows, the non-revenue flag.
- `specs/feeds/gtfs-realtime.md`: vehicles in service.
- `specs/api/endpoints.md`: the flag, its values, its check order and its `ETag`.
- `specs/behaviors/determinism.md`: a request chooses how the state is shown, never what it is.

## Approach

1. Read `non_revenue` with the other request parameters, after `format`.
2. The VehiclePositions writer adds the out-of-service vehicles outside their depots when it is `1`.
3. The `ETag` names the flag.

## Validation

- [ ] Default feeds: every pin holds, and a request with `non_revenue=0` gives the same bytes as one without it.
- [ ] With `non_revenue=1` a deadheading vehicle's entity has `vehicle`, `position` and `timestamp` only, and both decoders read it. Every other entity is the same bytes as without the flag.
- [ ] TripUpdates and Alerts are the same bytes with the flag and without it.
- [ ] Any other value is a `400`, and the `ETag` with the flag differs from the one without it.
- [ ] Every realtime id still exists in the schedule.
- [ ] The README and the endpoint list show the feeds without the flag.

## Risks / unknowns

- Some consumers may drop a VehiclePosition with no trip. That is why the flag is off unless a request sets it.
