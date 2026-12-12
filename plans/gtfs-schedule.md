---
status: done
depends: [seed-world]
specs:
  - specs/world/service.md
  - specs/feeds/gtfs-schedule.md
pr: 3
---

# Plan: Generate GTFS Schedule and pass the validator

## Scope

In:

- Tuning the provisional service records under `world/service/` (seeded by [`seed-world`](seed-world.md)) once the feed can be looked at.
- The build step that turns the world into the GTFS Schedule zip in `dist/`, byte-deterministic.
- Running MobilityData's canonical GTFS validator, pinned, on the zip, and recording its report.

Out:

- Serving the zip: [`realtime-service`](realtime-service.md).
- Running the gate in CI: [`continuous-integration`](continuous-integration.md).

## Implements

- `specs/world/service.md`: trips, stop times and vehicle blocks from the service records.
- `specs/feeds/gtfs-schedule.md`: every file and field, byte determinism, feed version, the validator gate.

## Approach

1. Read the world through `null_island.world`, the reader the validator uses (built by [`seed-world`](seed-world.md)). Add the build as a `null-island` subcommand in the `null_island` package ([architecture.md](../specs/architecture.md#repo-layout)).
2. Build one schedule model (trips, stop times, blocks) from the world. The realtime service will import the same model.
3. Write each GTFS file from the model with the CSV and zip rules from the spec.
4. Run the pinned validator on the zip and read its report.
5. Settle the open question on notices near 0, 0 with what the report actually says.

## Validation

- [x] The zip holds exactly the eight files in the spec, with the ids, sort orders and formats it gives.
- [x] Building twice from a clean checkout gives byte-identical zips.
- [x] `feed_version` equals the first 12 hex digits of the SHA-256 of the world manifest, as `find world .gitsheets -type f | LC_ALL=C sort | xargs sha256sum | sha256sum` prints it.
- [x] Hand check: one departure of one bus route and one rail line computed by hand from the service records and the distance rule matches `stop_times.txt` to the second.
- [x] Any change made to the provisional service values is recorded in Notes with the reason.
- [ ] The pinned validator reports zero errors, or the spec's open question on 0, 0 is settled and the result recorded in Notes.
- [x] Every notice the validator reports is listed in Notes with its count.

## Risks / unknowns

- **Notices near 0, 0.** The validator may flag City Hall and nearby stops. See the first open question in [gtfs-schedule.md](../specs/feeds/gtfs-schedule.md#open-questions).
- **Slashes in ids.** Valid GTFS, but a validator or tool may warn.
- **Long calendar.** A calendar running to 2099 may draw a notice.

## Notes

- **Command and output.** `null-island gtfs` validates the world, then writes `dist/gtfs/schedule.zip`. Code: `src/null_island/schedule.py` (the model) and `src/null_island/gtfs.py` (files and zip). Spec choices made on the way (command, column order, stop positions on direction 1, zip attributes, deflate level 9) are in the first commit of the PR, in `specs/feeds/gtfs-schedule.md` and `specs/world/service.md`.
- **Seed feed size.** 12 routes, 147 stops rows (23 parent stations, 25 platforms, 99 bus stops), 21 shapes with 153 points, 135 blocks. Weekday: 2,170 trips, 23,330 stop times. Weekend: 1,491 trips, 16,845 stop times. Zip 273.6 KB.
- **No service values changed.** The provisional records give a sensible feed as they are.
- **Hand check.** Bus 2's 05:00 weekday trip reaches bus-0026 after 752.70 m at 20 km/h, 135 s: 05:02:15, leaving 05:02:35. R1's 05:00 trip reaches Farebox Lane after 1756.99 m at 50 km/h, 126.503 s rounded to 127 s: 05:02:07, leaving 05:02:52. Both match `stop_times.txt`; `test_hand_check_one_bus_and_one_rail_departure` keeps them.
- **Byte identity.** Tested by building from two copies of the world at different paths. Deflate output depends on the zlib build; the spec says so.
- **Validator 9.0.1 notices** (seed world, 2026-12-12): ERROR `point_near_origin` 300 (every row of `stops.txt`, 147, and of `shapes.txt`, 153; the rule flags any point within 1 degree of 0, 0); INFO `service_extends_far_in_the_future` 2 (`weekday`, `weekend`, to 2099). No warnings. No other errors.
- **The zero-errors box stays open.** The only error is `point_near_origin`. The world was not moved to avoid it. Open question 1 in `specs/feeds/gtfs-schedule.md` now records the evidence and says the gate passes except that notice; whether to allowlist it or ask upstream is the project owner's decision.
- **Running the validator.** Docker was not usable on the machine that closed this plan, so the run used the 9.0.1 release jar on Java 21, which `tools/gtfs-validator/run.sh` supports through `GTFS_VALIDATOR_JAR`. Gotcha: the validator finds its rules by scanning the class path and skips jars in the Java installation's parent directory. With the jar beside a directory named `jre`, it loaded no tables and reported only `unknown_file` for all eight files.
- **Slashes in ids** drew no notice.

## Follow-ups

- Tracked as: open question 1 in [gtfs-schedule.md](../specs/feeds/gtfs-schedule.md#open-questions), the project owner's call on `point_near_origin` (allowlist or upstream ask).
- Deferred to [`continuous-integration`](continuous-integration.md): run `tools/gtfs-validator/run.sh` with the pinned image, and gate on the outcome of open question 1.
- Deferred to [`realtime-service`](realtime-service.md): build on `null_island.schedule` rather than deriving trips again.
