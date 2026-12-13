---
status: planned
depends: [cancellations, service-alerts]
specs:
  - specs/behaviors/disruption.md
  - specs/world/format.md
  - specs/api/endpoints.md
---

# Plan: Detours

## Scope

In:

- The `detours` sheet and `world/detours.geojson` with `detour/<slug>` features, in canonical form, with their validation.
- Skipped stops between `leave` and `rejoin`, the replacement segment's running time, and the vehicle drawn on the path.
- `/world/detours.geojson` for the viewer. Alerts attached to a detour.

Out:

- Detour shapes in the realtime feeds (open question 4 in the spec).
- Temporary stops.

## Implements

- `specs/behaviors/disruption.md`: detours, composition step 4.

## Approach

1. Reuse skipped stops from [cancellations](cancellations.md).
2. Position along the detour path by the distance rule, between the actual departure from `leave` and arrival at `rejoin`.

## Validation

- [ ] A detoured vehicle is on its path, `IN_TRANSIT_TO` the `rejoin` stop, and rejoins its shape at that stop.
- [ ] Skipped stops are `SKIPPED`. Later stops carry the detour's difference.
- [ ] Two detours on one trip: the first by id applies.
- [ ] Window edges, determinism and frozen history as for running-time delays.
