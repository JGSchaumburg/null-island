---
status: done
depends: [disruption-framework]
specs:
  - specs/behaviors/disruption.md
  - specs/feeds/gtfs-realtime.md
  - specs/world/validation.md
pr: 34
---

# Plan: Cancellations and skipped stops

## Scope

In:

- The `cancellations` sheet, its draw (`rate`), and its rules.
- Trip status in the model: a cancelled trip has no timeline, its vehicle is parked and not in VehiclePositions, and lateness carries over the gap to the next trip that runs.
- Stop status: skipped stops with no dwell, `D_i = A_i`, and lateness that may be below zero until the next served stop.
- TripUpdates with `CANCELED` trips and `SKIPPED` stops. Alerts attached to a cancellation.
- Two real records in `realistic` from service date 2026-12-15: a route 3 weekday midday operator shortage (rate 0.1) and the closure of Bridgehead on the R2 from 2026-12-15 to 2026-12-18, each with an alert.

Out:

- Spares covering a cancelled trip, depots and deadheads.

## Implements

- `specs/behaviors/disruption.md`: cancellations, composition steps 2 and 3.

## Approach

1. Add a status to each run (running or cancelled) and to each stop (served or skipped).
2. Extend the bound and the reset rule to the longer gaps a cancellation makes. Done by proof, not code: the bound counts a cancelled trip as if it ran, which only overstates the carry, so the resets stay sound (spec, "Bound").

## Validation

- [x] A cancelled trip is `CANCELED` with no stop updates while `t` is before its scheduled last arrival, and its vehicle is not in VehiclePositions.
- [x] A skipped stop is `SKIPPED` and the vehicle is never `STOPPED_AT` it.
- [x] A delay on a cancelled trip does nothing. The next trip's carry follows the spec.
- [x] Window edges, determinism and frozen history as for running-time delays.

## Risks / unknowns

- Negative lateness between a skipped stop and the next served stop is new to predictions. Resolved in the spec: predicted times still never go backwards, and only `arrival.delay` at the next served stop may be below zero. The monotonic tests skip `SKIPPED` updates, which have no times.

## Notes

- **Measured.** At 2026-12-15T12:20Z `realistic` has 4 `CANCELED` trips and 9 `SKIPPED` stop time updates, and 55 vehicles against 54 in `baseline` and 56 without the two records. On 2026-12-15 the shortage cancels 7 of route 3's 48 midday trips, and the closure skips Bridgehead on all 160 R2 trips.
- **Pins.** Every existing pin is unchanged. New forecast pins at 2026-12-15T12:20Z, all three feeds, both profiles.
- **The vehicle's block.** It leaves the feed when the trip before the cancelled one ends and comes back by the pull-out of the next trip that runs. No turnaround across a cancelled trip.
- If the pull request merges after 2026-12-14, move both records' `added` to the merge day and, if that is after 2026-12-14, `start` to the next service date, and redo the 2026-12-15 forecast pins.
