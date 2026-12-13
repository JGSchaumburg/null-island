---
status: done
depends: [disruption-framework]
specs:
  - specs/behaviors/disruption.md
  - specs/behaviors/determinism.md
pr: 33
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

- [x] The test vectors in the spec are reproduced.
- [x] Same inputs give the same bytes, and a different seed or seed override changes only that record's draws.
- [x] Window edges: the last service date before `start` and the service date of `end` run without the record. The first service date and the last one in the window run with it.
- [x] Delay propagates down the trip, never decreases along it without short dwells, and recovers at the layover by the carry rule.
- [x] Trip updates and vehicle positions agree: a vehicle in transit is predicted to arrive at its next stop when it actually does.
- [x] Composition with dwell scatter: the timeline under both equals the sum rule.
- [x] The two real records give non-zero delays on R1 and route 7 in their periods and none elsewhere. `baseline` stays all zero.
- [x] The feeds pass the decoders and the checks the repo already runs.

## Notes

- **Measured.** Weekday 2026-12-14 against `dwell-scatter` alone: rail mean 20 s against 10 s, 95th percentile 107 s against 32 s, worst 156 s against 51 s, on time within 60 s 90% against 100%. Bus mean 44 s against 43 s. At 2026-12-14T17:00Z, R1 trip updates reach 130 s and route 7 96 s. `baseline` is all zero.
- **Pins.** Frozen pins for 2026-12-11T17:00Z under both profiles, and forecast pins for 2026-12-14T08:00Z and 17:00Z, all three feeds.
- The slow zone ends on 2027-02-01 and the congestion is pm peak only, so the 2027-03-01T08:00Z forecast pins hold.
- If the pull request merges after 2026-12-14, move both records' `added` and `start` to the merge day and redo the forecast pins.
