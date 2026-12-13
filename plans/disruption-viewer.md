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
- Detoured vehicles drawn along their modified shape. The viewer reads `/gtfs-rt/trip-updates`, finds the `TripModifications` entity whose `trip_ids` and `service_dates` hold the vehicle's trip, and decodes the `Shape` entity that its `selected_trips` name (an encoded polyline at precision 5). It slides the vehicle along that shape and marks the stops not served.
- The modified shape drawn while the detour is in force.

Out:

- Any control that changes the world or a disruption. The viewer stays display only.

## Implements

- `specs/screens/map-viewer.md`: the parts above, specified there first.

## Validation

- [ ] The viewer's browser test shows the R1 slow zone alert at a weekday peak moment under `realistic`, and none under `baseline`.
- [ ] A detoured bus is drawn on its modified shape between updates, within a few metres of its feed position, and the shape appears and disappears with the detour.

## Notes

- **What the viewer does until this plan is built.** It slides each vehicle along its trip's scheduled shape toward its newest feed position. A detoured route 7 bus on East 6th Avenue is up to about 400 m from that shape, so between updates it is drawn off its feed position. The detours plan measures how far, and no motion test fails or is loosened because of it.
- The vendored `gtfs-realtime.proto` must have `TripModifications` and `Shape` for the viewer to decode them. Check the pinned commit before building.
