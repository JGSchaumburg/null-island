---
status: done
depends: [gtfs-schedule]
specs:
  - specs/feeds/gtfs-realtime.md
  - specs/api/endpoints.md
  - specs/behaviors/determinism.md
pr: 12
---

# Plan: Realtime service

## Scope

In:

- The stateless HTTP service: every endpoint in [endpoints.md](../specs/api/endpoints.md) except `/` and `/viewer/`, which arrive with [`map-viewer`](map-viewer.md).
- VehiclePositions, TripUpdates and Alerts computed from the schedule model and `t`, baseline scenario only.
- Time parameters, errors, caching headers and CORS.
- A Dockerfile that builds the image with the world inside it; the service builds its outputs in memory at startup ([architecture.md](../specs/architecture.md#repo-layout)).

Out:

- Publishing the image and running it always on: [`always-on-deployment`](always-on-deployment.md).
- Any scenario other than `baseline`.

## Implements

- `specs/feeds/gtfs-realtime.md`: vehicles in service, position along a trip, the three feeds, the update step.
- `specs/api/endpoints.md`: paths, parameters, responses, caching, statelessness.
- `specs/behaviors/determinism.md`: the pure function of `t`, scenario and seed, with `baseline` ignoring the seed.

## Approach

1. Write the state function as a pure module: input the schedule model (`null_island.schedule`, built by [`gtfs-schedule`](gtfs-schedule.md): trips, stop times and block ids) and `t`, output vehicles and trip predictions. No clock and no I/O inside it.
2. Index trips by service date and time so any `t` is answered without scanning the whole day.
3. Encode with compiled bindings of the official proto. Sort entities by id.
4. Put a thin HTTP layer on top that turns parameters into `t`, calls the function, and sets headers.
5. Add the Dockerfile: copy the package and the world into a small image that runs `null-island serve` as non-root on `PORT`. The service runs the build in memory when it starts, so the image holds no generated file that could drift from its world.

## Validation

- [x] Unit tests cover each row of the position table in [gtfs-realtime.md](../specs/feeds/gtfs-realtime.md#position-along-a-trip), including waiting before a trip and the last stop.
- [x] For a fixed `at`, two requests to two separate processes return byte-identical bodies.
- [x] A vehicle's position at a stop's scheduled departure is that stop's coordinates, for every stop of one full trip of each mode.
- [x] Every vehicle in VehiclePositions has a trip in TripUpdates, and every trip in progress has a vehicle.
- [x] Each parameter rule in [endpoints.md](../specs/api/endpoints.md#time-parameters) has a test, including `speed` without `from` giving 400.
- [x] Alerts is a valid empty FeedMessage.
- [x] The service reads trips and blocks from `null_island.schedule`, the model the GTFS build writes, and does not derive them again (deferred from [`gtfs-schedule`](gtfs-schedule.md)).
- [x] The feeds decode with a standard GTFS Realtime library other than the one used to write them.
- [ ] The image runs with a read-only root filesystem and no environment variables, and `/healthz` answers 200.

## Risks / unknowns

- **Request cost.** Computing every vehicle per request may be slow at high request rates. The update step makes responses cacheable; measure before optimizing.
- **Service dates across midnight.** Trips after 24:00 belong to the previous service date; test the hour after midnight on each day type.

## Notes

- **Code.** `src/null_island/realtime.py` is the pure state function and the encoders; `src/null_island/service.py` is the Starlette app; `null-island serve` runs it on uvicorn. Spec choices made on the way are in the first and third commits of the PR, in `gtfs-realtime.md`, `endpoints.md`, `determinism.md` and `architecture.md`.
- **Pins.** `gtfs-realtime-bindings==3.0.0` (MobilityData's compiled bindings of the official proto, as the architecture asks), `protobuf==7.37.0`, `starlette==1.10.0`, `uvicorn==0.56.0`. Starlette 1.10's test client warns on `httpx` and wants `httpx2`, so the dev extra names `httpx2`.
- **Who is in the feed.** On the project owner's decision (open question 5, now closed), only vehicles in service are in the feed: on a trip, within `pull_out_s` of a trip that starts the block or follows a long gap, or in a turnaround of at most `max_turnaround_s`, 1,200 s. Seed blocks wait up to 7,688 s between trips (bus 7, weekday night); those vehicles are now parked and out of the feed. It is an output rule: the state keeps each block's activity (`on_trip`, `turnaround`, `pulling_out`, `parked`, `out_of_service`) for the planned operational feeds, and only the serializers filter. The one-hour TripUpdates window covers every vehicle's trip again, so the earlier extra clause for waiting vehicles was dropped; a TripUpdate carries `vehicle` only when that vehicle is in the feed on the trip.
- **Stop positions.** The criterion "position at a stop's departure is that stop's coordinates" was checked as: the vehicle is at the stop's point on the shape (`s_i` along it), which validation rule N4 keeps within 3 m of the stop's coordinates. Every stop of one full trip of a subway, rail, bus and loop bus route passed.
- **Counts** (Monday 2027-03-01 and Saturday 2027-03-06), in service / moving per mode: weekday 08:00 subway 18/14, rail 8/6, bus 51/42; 12:00 20/10, 6/4, 32/32; 23:00 6/6, 4/4, 16/16; 03:00 none; weekend 12:00 12/4, 2/2, 36/32. For every line and direction the moving count is the floor or ceiling of run time over headway. The rest are in short turnarounds. Subway at midday keeps 10 vehicles turning around: the block rule takes the vehicle that arrived first, so the whole peak fleet rotates and each waits about 15 minutes, under the 20-minute threshold.
- **Performance**, on a shared, loaded machine: startup to the first `/healthz` 2.8 s; a first request for a `t` 20 to 30 ms for VehiclePositions and 30 to 60 ms for TripUpdates; a repeat about 3 ms from a 64-entry memo of the pure function. Weekday 08:00 sizes: VehiclePositions 14,130 B, TripUpdates 138,795 B, Alerts 15 B.
- **Other decoder.** `pytest --gtfs-rt-js` installs the npm `gtfs-realtime-bindings` 3.0.0 (protobuf.js) and decodes all three feeds. It passed; it is opt-in because it needs npm and the network.
- **The image box stays open.** Docker was not usable on the machine that closed this plan, so the Dockerfile was written but never built or run. `always-on-deployment` builds and runs it.
- **CI.** A `realtime` job in `.github/workflows/ci.yml` starts `null-island serve`, fetches every endpoint with a fixed `at` and one with `speed`, and runs the JavaScript decoder test. The unit tests run in the existing world job.
- **Logs.** uvicorn writes one access line per request to standard output and its startup lines to standard error.

## Follow-ups

- Deferred to [`always-on-deployment`](always-on-deployment.md): build the `Dockerfile` for the first time and prove it runs read-only, as non-root, with `/healthz` 200.
- Deferred to [`map-viewer`](map-viewer.md): add the `/` and `/viewer/` routes to `src/null_island/service.py`; they answer 404 until then.
- Tracked as: the block rule in [service.md](../specs/world/service.md#vehicle-blocks) rotates the whole peak fleet through midday, so subway vehicles turn around for about 15 minutes each; a rule that retires surplus vehicles would bring the midday subway count closer to the moving count.
- Tracked as: open question 3 in [architecture.md](../specs/architecture.md#open-questions), a GTFS Realtime validator in CI, still open.
- Tracked as: the service sends an `ETag` but does not answer `If-None-Match` with 304; the endpoints spec does not ask for it.
