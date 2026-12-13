---
status: planned
depends: [service-alerts, cancellations, detours]
specs:
  - specs/screens/map-viewer.md
  - specs/behaviors/disruption.md
---

# Plan: Disruptions in the map viewer

## Scope

In:

- An alert list from `/gtfs-rt/alerts`, with the informed routes highlighted while an alert is in force.
- Cancelled trips and skipped stops in the vehicle and stop information.
- Detour paths drawn while in force, from `/world/detours.geojson`.

Out:

- Any control that changes the world or a disruption. The viewer stays display only.

## Implements

- `specs/screens/map-viewer.md`: the parts above, specified there first.

## Validation

- [ ] The viewer's browser test shows the R1 slow zone alert at a weekday peak moment under `realistic`, and none under `baseline`.
- [ ] A detour path appears and disappears with its window.
