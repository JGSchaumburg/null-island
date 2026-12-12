---
status: planned
depends: [seed-world]
specs:
  - specs/world/service.md
  - specs/world/validation.md
  - specs/feeds/gtfs-schedule.md
---

# Plan: Generate GTFS Schedule and pass the validator

## Scope

In:

- `world/service.yaml` with values for all 12 seed lines.
- Validator rules S1 to S5.
- The build step that turns the world into the GTFS Schedule zip in `dist/`, byte-deterministic.
- Running MobilityData's canonical GTFS validator, pinned, on the zip, and recording its report.

Out:

- Serving the zip: [`realtime-service`](realtime-service.md).
- Running the gate in CI: [`continuous-integration`](continuous-integration.md).

## Implements

- `specs/world/service.md`: the file, trips, stop times, vehicle blocks.
- `specs/world/validation.md`: rules S1 to S5.
- `specs/feeds/gtfs-schedule.md`: every file and field, byte determinism, feed version, the validator gate.

## Approach

1. Write `world/service.yaml`. Pick headways that read well on the map and in a timetable: round minutes, subway most frequent, rail every 10 to 20 minutes, buses every 10 to 30.
2. Build one schedule model (trips, stop times, blocks) from the world files. The realtime service will import the same model.
3. Write each GTFS file from the model with the CSV and zip rules from the spec.
4. Run the pinned validator on the zip and read its report.
5. Settle the open question on notices near 0, 0 with what the report actually says.

## Validation

- [ ] `world/service.yaml` passes S1 to S5.
- [ ] The zip holds exactly the eight files in the spec, with the ids, sort orders and formats it gives.
- [ ] Building twice from a clean checkout gives byte-identical zips.
- [ ] `feed_version` equals the first 12 hex digits of the SHA-256 of the three world files.
- [ ] Hand check: one departure of one bus line and one rail line computed by hand from `service.yaml` and the distance rule matches `stop_times.txt` to the second.
- [ ] The pinned validator reports zero errors, or the spec's open question on 0, 0 is settled and the result recorded in Notes.
- [ ] Every notice the validator reports is listed in Notes with its count.

## Risks / unknowns

- **Notices near 0, 0.** The validator may flag City Hall and nearby stops. See the first open question in [gtfs-schedule.md](../specs/feeds/gtfs-schedule.md#open-questions).
- **Slashes in ids.** Valid GTFS, but a validator or tool may warn.
- **Long calendar.** A calendar running to 2099 may draw a notice.

## Notes

## Follow-ups
