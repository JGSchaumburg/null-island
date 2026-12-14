---
status: planned
depends: [vehicle-day, depot-records, fleet-numbers-in-realtime]
specs:
  - specs/behaviors/non-revenue.md
---

# Plan: a TODS export

## Scope

In: a TODS 2.1.0 zip of the files the spec lists: `trips_supplement.txt`, `routes_supplement.txt`, `stops_supplement.txt`, `stop_times_supplement.txt`, `vehicles.txt`, `vehicle_assignments.txt`, and `run_events.txt` with one run per block, labelled as such. Served beside the schedule zip, byte-deterministic.

Out: operators, `employee_run_dates.txt` and TIDES.

## Implements

- `specs/behaviors/non-revenue.md`: the operations feeds.

## Approach

1. Write each file from the vehicle day, the depots and the fleet.
2. Add the endpoint to `specs/api/endpoints.md` first.

## Validation

- [ ] The GTFS zip with the supplements applied is a valid GTFS feed under the pinned validator, with only the accepted notice.
- [ ] The export is byte-identical on two builds.

## Risks / unknowns

- TODS's supplement mechanism is "not yet formally adopted" for other files, and it has no shapes supplement, so deadhead paths are carried in stop times only.
