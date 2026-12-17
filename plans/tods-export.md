---
status: done
depends: [vehicle-day, depot-records, fleet-numbers-in-realtime]
specs:
  - specs/behaviors/non-revenue.md
  - specs/api/endpoints.md
pr: 66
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

- [x] The GTFS zip with the supplements applied is a valid GTFS feed under the pinned validator, with only the accepted notice.
- [x] The export is byte-identical on two builds.

## Risks / unknowns

- TODS's supplement mechanism is "not yet formally adopted" for other files, and it has no shapes supplement, so deadhead paths are carried in stop times only.

## Notes

- Built in PR #66 to TODS **2.1.0**, read from the specification's repository at commit `c9f577b7050b412d63414a293d1db9d0d1c7b3e2` (`docs/en/spec/index.md`, "last updated on 2025-04-16 (v2.1.0)"). The repository has no tags.
- Where the standard decided for us: it defines `TODS_trip_type`, `TODS_location_type` and `event_type` as free text with no values, so the export uses those of its own examples. Its example calls a pull-in a `pull-back`, so the file does too (the spec keeps saying pull-in). Depots are `garage` or `yard`; gates and lead junctions have no `TODS_location_type`, as its example's garage waypoint has none. An added supplement row must carry every field GTFS requires, so each added stop has a name, a point and `location_type` 0, and each deadhead route a long name and a type.
- The spec's table before this plan said a gate "or lead end" is a stop, `TODS_trip_type` `pull-in`, and one row per date and block in `vehicle_assignments.txt`. Corrected in the spec in this pull request: the stop is the lead's junction with its line, the type is `pull-back`, and the assignments cover seven service dates from a start date, since the calendar runs to 2099.
- The export is the planned day, as `baseline` runs it, from `Model.walk` with no profile: 470 deadheads on a weekday and 226 on a weekend day, no repositions (only a cancellation makes one). A train standing to change ends shows at the junction: Bearing Yard to Headway Heights arrives at the junction at 04:43:55 and leaves at 04:48:55.
- Only gates a deadhead uses are stops: Waypoint Garage's east gate is on no shortest path, and the validator warned of it as a stop without stop times.
- Two builds, one in the checkout and one from a clean `git archive` at another path, both from 2027-03-01: sha256 `83ceccea54e33ccde0ad6e7bc6159d1f01021b018e7cbaf632129e1ade179f2d`, 104,959 bytes. The service answers `/gtfs/tods.zip?date=2027-03-01` with the same bytes.
- The supplements were applied to the schedule by `null_island.tods.apply`, which follows the standard's evaluation rules (its own example is a test), and the pinned validator 9.0.1 ran on the result through `tools/gtfs-validator/run.sh` with the release jar: `ERROR point_near_origin` (allowed), `WARNING duplicate_trips` 82 (two blocks of different routes pulling out to one stop at one moment, such as routes 10 and 11), `INFO service_extends_far_in_the_future` 2, `INFO unknown_column` 2 (`TODS_trip_type`, `TODS_location_type`). Gate: pass.
- No pinned digest moved. The schedule zip is byte for byte what `main` builds (sha256 `d552b33c…`), and no realtime byte changes: the export is a new file.
- Left out on purpose: operators and `employee_run_dates.txt`, the calendar supplements (no service is added), TIDES, `license_plate`, and shapes for deadheads (TODS has no shapes supplement).

## Follow-ups

- Tracked as: a runs model, if the owner wants crew schedules, would replace one run per block (spec, what is left out).
- Tracked as: TIDES needs its own spec (`specs/principles.md`, future extensions).
