---
status: in-progress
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

## Approach

1. Spec first: [map-viewer.md](../specs/screens/map-viewer.md#disruptions) gains reading the feeds, disruptions and the vehicle card.
2. A `Disruptions` object in `viewer.js` reads the trip updates and alerts feeds: detours (modified shapes decoded once and kept by `shape_id`), delays, skipped stops, cancelled trips and alerts with their active periods.
3. `Fleet` asks it for each vehicle's shape, so a detoured bus slides along its modified shape by the same motion rule. A trip whose shape changes carries on where the two shapes agree.
4. Map layers for the detour path, the closed stretch, stops not served and the highlight, updated only when what is in force changes.
5. The alerts control, the cancellations line and the vehicle card in the panel.

## Validation

- [ ] The viewer's browser test shows the R1 slow zone alert at a weekday peak moment under `realistic`, and none under `baseline`.
- [ ] A detoured bus is drawn on its modified shape between updates, within a few metres of its feed position, and the shape appears and disappears with the detour.
- [ ] Alert counts at 2026-12-17T10:05Z, 2026-12-15T12:20Z and 2026-12-14T22:00Z, the list's content, a step across an alert's start, Show on map, the cancelled count, a vehicle card with a real delay and one detoured, a failed read, pause and copy link, and a phone screen, each in a browser test.
- [ ] Every existing viewer test passes, and the frame time in the performance check does not grow.

## Notes

- **What the viewer does until this plan is built.** It slides each vehicle along its trip's scheduled shape toward its newest feed position. A detoured route 7 bus on East 6th Avenue is up to about 400 m from that shape, so between updates it is drawn off its feed position. The detours plan measures how far, and no motion test fails or is loosened because of it.
- The vendored `gtfs-realtime.proto` must have `TripModifications` and `Shape` for the viewer to decode them. Check the pinned commit before building.
