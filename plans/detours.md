---
status: in-progress
depends: [cancellations, service-alerts]
specs:
  - specs/behaviors/disruption.md
  - specs/feeds/gtfs-realtime.md
  - specs/api/endpoints.md
  - specs/world/format.md
  - specs/world/validation.md
  - specs/behaviors/determinism.md
---

# Plan: Detours

## Scope

In:

- The `detours` sheet: `route`, `direction`, `leave`, `rejoin`, the street `path` as coordinates in the record, `delay_s` and optional `replacements`, with validation rules D9 to D13 and the `DETOUR` alert rule in D8.
- The modified trip of the GTFS Realtime trip modifications model: stops not served taken out, replacement stops put in, times from `rejoin` on later by `delay_s`, a modified shape. The timeline, positions and predictions run over it, composed with delays, dwell scatter and cancellations.
- In the trip updates feed: a `TripModifications` and a `Shape` entity per detour and direction, a `modified_trip` update and a fallback update per detoured trip. An attached `DETOUR` alert.
- One real detour in `realistic`: route 7 off East 4th Avenue near Origin, 2026-12-16 to 2026-12-23.

Out:

- Temporary stops (the realtime `Stop` entity): every realtime stop id stays in the schedule.
- Detours on rail and subway lines.
- The viewer drawing the modified shape: [disruption-viewer](disruption-viewer.md).

## Implements

- `specs/behaviors/disruption.md`: detours, composition steps 4 to 6, rules D8 to D13, the world-building phase.
- `specs/feeds/gtfs-realtime.md`: detours in the TripUpdates feed and VehiclePositions.
- `specs/api/endpoints.md`: the trip updates body.

## Approach

1. Read records into `DetourRecord`, and a `detours.Detour` impl per record that picks trips and builds each trip's modified trip once.
2. `Model.runs` swaps a detoured trip's `TripTimes` for its modified one after the cancellation step, mapping dwell draws, segment delays and skipped stops by original stop index.
3. The state lists the detours in force with their service dates and trip ids. `trip_updates` writes both updates per detoured trip and the two entities. `vehicle_positions` writes the original stop for a vehicle on a modified trip.
4. The polyline encoder is Google's algorithm at precision 5, with a decoder for tests.

## Validation

- [ ] The real detour: route 7 trips from 2026-12-16 to 2026-12-22 leave at East 4th Avenue & South 4th Street, run on the path and rejoin at their last stop 120 s later than scheduled. Origin Terminal Station and East 4th Avenue at Origin are not served.
- [ ] `TripModifications`, `Shape`, the `modified_trip` update and the fallback update carry every field the spec lists. The encoded polyline decodes to within 1 m of the modified shape.
- [ ] Positions lie on the path during the detour, more than 200 m from the scheduled shape at some point, and agree with the updates.
- [ ] Trip selection is consistent between `service_dates`, `trip_ids` and the updates present across the feed horizon.
- [ ] Composition with dwell scatter, delays and cancellations follows the spec. A cancelled trip is not detoured.
- [ ] Window edges, determinism, rule breaks D8 to D13. `baseline` unchanged. Every existing pin unchanged, new forecast pins inside the window.
- [ ] The JavaScript bindings decode a trip updates feed with the new entities. The viewer tests pass unchanged.

## Risks / unknowns

- `TripModifications` and `Shape` are experimental in GTFS Realtime and may change.
- The viewer draws vehicles along the scheduled shape, so a detoured bus is drawn off its feed position between updates until the viewer plan is built.
