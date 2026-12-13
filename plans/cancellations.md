---
status: in-progress
depends: [disruption-framework]
specs:
  - specs/behaviors/disruption.md
  - specs/feeds/gtfs-realtime.md
  - specs/world/validation.md
---

# Plan: Cancellations and skipped stops

## Scope

In:

- The `cancellations` sheet, its draw (`rate`), and its rules.
- Trip status in the model: a cancelled trip has no timeline, its vehicle is parked and not in VehiclePositions, and lateness carries over the gap to the next trip that runs.
- Stop status: skipped stops with no dwell, `D_i = A_i`, and lateness that may be below zero until the next served stop.
- TripUpdates with `CANCELED` trips and `SKIPPED` stops. Alerts attached to a cancellation.

Out:

- Spares covering a cancelled trip, depots and deadheads.

## Implements

- `specs/behaviors/disruption.md`: cancellations, composition steps 2 and 3.

## Approach

1. Add a status to each run (running or cancelled) and to each stop (served or skipped).
2. Extend the bound and the reset rule to the longer gaps a cancellation makes.

## Validation

- [ ] A cancelled trip is `CANCELED` with no stop updates while `t` is before its scheduled last arrival, and its vehicle is not in VehiclePositions.
- [ ] A skipped stop is `SKIPPED` and the vehicle is never `STOPPED_AT` it.
- [ ] A delay on a cancelled trip does nothing. The next trip's carry follows the spec.
- [ ] Window edges, determinism and frozen history as for running-time delays.

## Risks / unknowns

- Negative lateness between a skipped stop and the next served stop is new to predictions. The monotonic-prediction test needs a stated exception.
