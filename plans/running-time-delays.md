---
status: in-progress
depends: [disruption-framework]
specs:
  - specs/behaviors/disruption.md
  - specs/behaviors/determinism.md
---

# Plan: Running-time delays

## Scope

In:

- The `delays` sheet and its rules D6 and D7.
- The draw, the stretch, the time-of-day rule, the bound, and the in-transit prediction rule of [running-time delays](../specs/behaviors/disruption.md#running-time-delays).
- Two real records in `realistic`: a weekday-peak slow zone on the R1 Headway Line between Transfer Hill and Peak Hour, and weekday afternoon congestion on bus route 7 between North 4th Street & West 4th Avenue and South Meridian Station, both from service date 2026-12-14.

Out:

- Delays shared by the vehicles behind (incidents with queueing). Open question 7 in the spec.

## Implements

- `specs/behaviors/disruption.md`: running-time delays, their test vectors, the in-transit prediction rule, and what they do in TripUpdates and VehiclePositions.

## Approach

1. A reference module, `null_island.running_time`, with the uniform integer draw and the stretch.
2. Records loaded as parts of the framework. Each adds seconds per segment.
3. Pins: new forecast moments on 2026-12-14 in the peaks, and a frozen moment before the start.

## Validation

- [ ] The test vectors in the spec are reproduced.
- [ ] Same inputs give the same bytes, and a different seed or seed override changes only that record's draws.
- [ ] Window edges: the last service date before `start` and the service date of `end` run without the record. The first service date and the last one in the window run with it.
- [ ] Delay propagates down the trip, never decreases along it without short dwells, and recovers at the layover by the carry rule.
- [ ] Trip updates and vehicle positions agree: a vehicle in transit is predicted to arrive at its next stop when it actually does.
- [ ] Composition with dwell scatter: the timeline under both equals the sum rule.
- [ ] The two real records give non-zero delays on R1 and route 7 in their periods and none elsewhere. `baseline` stays all zero.
- [ ] The feeds pass the decoders and the checks the repo already runs.
