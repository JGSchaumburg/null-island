---
status: in-progress
depends: [detours]
specs:
  - specs/behaviors/disruption.md
  - specs/feeds/gtfs-realtime.md
  - specs/api/endpoints.md
  - specs/world/validation.md
  - specs/behaviors/determinism.md
---

# Plan: Temporary stops on detours

## Scope

In:

- A detour's `replacements` may each be an existing bus stop (`stop`) or a temporary stop defined in the record (`temporary`, `name`, `lat`, `lon`). `travel_s` becomes optional for both kinds and is derived from the path and the mode's speed when left out.
- The realtime `Stop` entity in the trip updates feed, one per temporary stop, with `stop_id` `temporary/<record id>/<slug>`. The `ReplacementStop` names it, the modified trip's update predicts it, the fallback update and VehiclePositions never name it.
- Rules D12 to D15 for both kinds, the sheet schema, and the alert text rule.
- One real detour in `realistic` with a temporary stop: route 7 off West 4th Avenue at Equator Street, 2027-01-04 to 2027-01-09, stopping at West 5th Avenue and Equator Street.

Out:

- A dwell at a replacement stop: the specification says "The `departure_time` always equals the `arrival_time`."
- Temporary stops outside a detour, and `NEW` or `REPLACEMENT` trips.
- The viewer drawing temporary stops: [disruption-viewer](disruption-viewer.md).

## Implements

- `specs/behaviors/disruption.md`: replacement stops, temporary stops, the derived travel time, the `Stop` entity, the updates and positions at a temporary stop, rules D12 to D15.
- `specs/feeds/gtfs-realtime.md`: the temporary `stop_id` as the second realtime id not in the schedule, and the `stop` entity.
- `specs/api/endpoints.md`: the trip updates body.
- `specs/world/validation.md`: D12 to D15.
- `specs/behaviors/determinism.md`: the records of `realistic`.

## Approach

1. Schema: `replacements` items are `oneOf` an existing stop table or a temporary stop table, `travel_s` optional in both.
2. `disruptions.DetourRecord.replacements` holds `(schedule.Stop, travel_s or None)`. A temporary stop becomes a `schedule.Stop` whose `stop_id` is its temporary id and whose `place` is `None`.
3. `detours.Plan` gains `rep_travel` (given or derived per pattern) and `temporary` (the temporary stops). `modified` and the `TripModifications` writer read `rep_travel`.
4. `realtime.trip_updates` writes one `stop` entity per temporary stop of each detour in the feed, sorted with the rest by entity id.
5. Validation: D12 reads both kinds and derived times, D14 checks a temporary stop, D15 the alert text.

## Validation

- [ ] The `Stop` entity carries `stop_id`, `stop_name` (one `en` translation), `stop_lat` and `stop_lon` within 0.1 m of the record, and nothing else.
- [ ] No temporary `stop_id` equals a schedule `stop_id`, and every one is unique in the feed.
- [ ] A temporary stop off the path, off the streets, off land or on an existing stop breaks D14. A replacement with both `stop` and `temporary` breaks R3. An alert that does not name the temporary stop breaks D15.
- [ ] `ReplacementStop` entries carry the temporary `stop_id` and increasing travel times, derived by the spec's rule when not given.
- [ ] The modified trip's update predicts the temporary stop by its `stop_id` and modified `stop_sequence`, arrival equal to departure. The fallback update never names it.
- [ ] VehiclePositions puts the bus at the temporary stop's point at its predicted time, `IN_TRANSIT_TO` the rejoin stop by its original stop sequence.
- [ ] Determinism, window edges, composition with delays, dwell scatter and cancellations.
- [ ] The JavaScript bindings decode a trip updates feed with a `Stop` entity.
- [ ] `baseline` unchanged. Every existing pin byte-identical. New forecast pins inside the new window for every feed under both profiles.

## Risks / unknowns

- `Stop` is experimental in GTFS Realtime and may change.
- Consumers without trip modifications support see only `SKIPPED` stops, so the alert text carries the temporary stop to them.
