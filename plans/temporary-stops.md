---
status: done
depends: [detours]
specs:
  - specs/behaviors/disruption.md
  - specs/feeds/gtfs-realtime.md
  - specs/api/endpoints.md
  - specs/world/validation.md
  - specs/behaviors/determinism.md
pr: 38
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

- [x] The `Stop` entity carries `stop_id`, `stop_name` (one `en` translation), `stop_lat` and `stop_lon` within 0.1 m of the record, and nothing else.
- [x] No temporary `stop_id` equals a schedule `stop_id`, and every one is unique in the feed.
- [x] A temporary stop off the path, off the streets, off land or on an existing stop breaks D14. A replacement with both `stop` and `temporary` breaks R3. An alert that does not name the temporary stop breaks D15.
- [x] `ReplacementStop` entries carry the temporary `stop_id` and increasing travel times, derived by the spec's rule when not given.
- [x] The modified trip's update predicts the temporary stop by its `stop_id` and modified `stop_sequence`, arrival equal to departure. The fallback update never names it.
- [x] VehiclePositions puts the bus at the temporary stop's point at its predicted time, `IN_TRANSIT_TO` the rejoin stop by its original stop sequence.
- [x] Determinism, window edges, composition with delays, dwell scatter and cancellations.
- [x] The JavaScript bindings decode a trip updates feed with a `Stop` entity.
- [x] `baseline` unchanged. Every existing pin byte-identical. New forecast pins inside the new window for every feed under both profiles.

## Risks / unknowns

- `Stop` is experimental in GTFS Realtime and may change.
- Consumers without trip modifications support see only `SKIPPED` stops, so the alert text carries the temporary stop to them.

## Notes

- **The specification.** `Stop` "Represents a new Stop added to the feed dynamically", its `stop_id` "Must be different than any `stop_id` defined in the (CSV) GTFS", and a `ReplacementStop` may name "a new stop added using a GTFS-RT `Stop` message in the same GTFS-RT feed". So the `Stop` entity rides in the trip updates feed with the `TripModifications` and `Shape` entities. "The `departure_time` always equals the `arrival_time`", so a temporary stop has no dwell. The proto comment on `ReplacementStop.stop_id` says "If it refers to a `Shape` entity", which plainly means `Stop`.
- **The fallback.** It cannot name a temporary stop: its `stop_id` must be in `stops.txt`. The alert's description names it instead (rule D15).
- **Bindings.** `gtfs-realtime-bindings` 3.0.0 in Python and JavaScript have `Stop` and `FeedEntity.stop`. The viewer's pinned `gtfs-realtime.proto` has them too. No dependency changed.
- **Canonical records.** The gitsheets command line writes a whole coordinate as an integer (`lat = 0`), as specs/world/format.md says.
- **The derived travel time.** 20 s dwell plus 999.7 m at 20 km/h gives 200 s for the real temporary stop. `Pattern` now holds its mode's dwell and speed, and `Pattern.dwell(i)` is the one rule for scheduled dwell.
- **Where.** Only route 7 runs on the downtown grid, and the other routes' roads have no parallel street, so the real detour is a second route 7 window at another place, after the first ends (rule D13).
- **Measured** at 2027-01-06T10:05Z under `realistic`: 1 `Stop`, 1 `TripModifications`, 1 `Shape` and 6 `modified_trip` updates. The 10:00 trip is predicted at the temporary stop at 10:08:28Z, on time. At 13:23:40Z route 7 bus #1 is at the temporary stop's point, `IN_TRANSIT_TO` South 4th Street & West 4th Avenue, stop sequence 5.
- **Pins.** Every existing pin is unchanged. New forecast pins at 2027-01-06T10:05Z, all three feeds, both profiles.
- If the pull request merges after 2027-01-03, move the record's `added` to the merge day and its `start`, `end` and the 2027-01-06 forecast pins later.

## Follow-ups

- The viewer draws temporary stops from the `Stop` entity: [disruption-viewer](disruption-viewer.md).
