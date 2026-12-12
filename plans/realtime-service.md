---
status: in-progress
depends: [gtfs-schedule]
specs:
  - specs/feeds/gtfs-realtime.md
  - specs/api/endpoints.md
  - specs/behaviors/determinism.md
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

- [ ] Unit tests cover each row of the position table in [gtfs-realtime.md](../specs/feeds/gtfs-realtime.md#position-along-a-trip), including waiting before a trip and the last stop.
- [ ] For a fixed `at`, two requests to two separate processes return byte-identical bodies.
- [ ] A vehicle's position at a stop's scheduled departure is that stop's coordinates, for every stop of one full trip of each mode.
- [ ] Every vehicle in VehiclePositions has a trip in TripUpdates, and every trip in progress has a vehicle.
- [ ] Each parameter rule in [endpoints.md](../specs/api/endpoints.md#time-parameters) has a test, including `speed` without `from` giving 400.
- [ ] Alerts is a valid empty FeedMessage.
- [ ] The service reads trips and blocks from `null_island.schedule`, the model the GTFS build writes, and does not derive them again (deferred from [`gtfs-schedule`](gtfs-schedule.md)).
- [ ] The feeds decode with a standard GTFS Realtime library other than the one used to write them.
- [ ] The image runs with a read-only root filesystem and no environment variables, and `/healthz` answers 200.

## Risks / unknowns

- **Request cost.** Computing every vehicle per request may be slow at high request rates. The update step makes responses cacheable; measure before optimizing.
- **Service dates across midnight.** Trips after 24:00 belong to the previous service date; test the hour after midnight on each day type.

## Notes

## Follow-ups
