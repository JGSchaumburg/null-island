---
status: done
depends: [vehicle-day]
specs:
  - specs/behaviors/non-revenue.md
  - specs/feeds/gtfs-realtime.md
  - specs/api/endpoints.md
  - specs/behaviors/determinism.md
pr: 57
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

- [x] Default feeds: every pin holds, and a request with `non_revenue=0` gives the same bytes as one without it.
- [x] With `non_revenue=1` a deadheading vehicle's entity has `vehicle`, `position` and `timestamp` only, and both decoders read it. Every other entity is the same bytes as without the flag.
- [x] TripUpdates and Alerts are the same bytes with the flag and without it.
- [x] Any other value is a `400`, and the `ETag` with the flag differs from the one without it.
- [x] Every realtime id still exists in the schedule.
- [x] The README and the endpoint list show the feeds without the flag.

## Risks / unknowns

- Some consumers may drop a VehiclePosition with no trip. That is why the flag is off unless a request sets it.

## Notes

- Built in PR #57. `realtime.vehicle_positions` takes `non_revenue` and adds each vehicle whose state is a deadhead or laid over. `service.resolve_time` reads the flag after `format`. No new rule: 79.
- No feed byte changes without the flag. Every pin in `tests/test_frozen_history.py` holds unedited. Six new forecast pins hold the flagged VehiclePositions on Monday 2027-03-01 at 04:50, 12:00 and 23:30 under baseline and realistic.
- Entities without and with the flag on that Monday: 04:50 0 and 20, 12:00 68 and 84 (realistic 72 and 85), 23:30 34 and 56 (realistic 38 and 59).
- Decided in the spec: an added entity keeps the ids the vehicle has in service, today the block id and `7 #3`, so `fleet-numbers-in-realtime` changes both together. Only the VehiclePositions `ETag` names the flag, as `-non_revenue` after the format. TripUpdates and Alerts keep theirs, since their bytes do not change. An empty value is a `400`.
- Every deadhead's first and last instant and every hold, a train changing ends at its reversing point included, have a real position at speed 0 where it stands. Checked over a full weekday under baseline and two realistic days.
- Measured at a weekday 08:00 peak under realistic, through the app, median of 11 fresh requests, load 5.4 to 6.7 on 8 cores: 289 ms without the flag, 266 ms with it.
