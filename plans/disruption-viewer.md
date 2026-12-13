---
status: done
depends: [service-alerts, cancellations, detours]
specs:
  - specs/screens/map-viewer.md
  - specs/behaviors/disruption.md
pr: 39
---

# Plan: Disruptions in the map viewer

## Scope

In:

- An alert list from `/gtfs-rt/alerts`, with the informed routes highlighted while an alert is in force.
- Cancelled trips and skipped stops in the vehicle and stop information.
- Detoured vehicles drawn along their modified shape. The viewer reads `/gtfs-rt/trip-updates`, finds the `TripModifications` entity whose `trip_ids` and `service_dates` hold the vehicle's trip, and decodes the `Shape` entity that its `selected_trips` name (an encoded polyline at precision 5). It slides the vehicle along that shape and marks the stops not served.
- The modified shape drawn while the detour is in force, and a detour's temporary stops from their `Stop` entities.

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

- [x] The viewer's browser test shows the R1 slow zone alert at a weekday peak moment under `realistic`, and none under `baseline`.
- [x] A detoured bus is drawn on its modified shape between updates, within a few metres of its feed position, and the shape appears and disappears with the detour.
- [x] Alert counts at 2026-12-17T10:05Z, 2026-12-15T12:20Z and 2026-12-14T22:00Z, the list's content, a step across an alert's start, Show on map, the cancelled count, a vehicle card with a real delay and one detoured, a failed read, pause and copy link, and a phone screen, each in a browser test.
- [x] A temporary stop is drawn only while its detour is in force, and the bus on that detour is drawn on its path.
- [x] Every existing viewer test passes, and the frame time in the performance check does not grow.

## Notes

- **What the viewer does until this plan is built.** It slides each vehicle along its trip's scheduled shape toward its newest feed position. A detoured route 7 bus on East 6th Avenue is up to about 400 m from that shape, so between updates it is drawn off its feed position. The detours plan measures how far, and no motion test fails or is loosened because of it.
- The vendored `gtfs-realtime.proto` must have `TripModifications` and `Shape` for the viewer to decode them. Check the pinned commit before building.
- **Measured, the detour.** Route 7 bus #2 through the East 6th Avenue detour on 2026-12-17, replayed one update a real second: drawn against its feed position when the drawn time reaches each update, 399.6 m on the scheduled shape and 0.00 m on the modified shape at 10 times and at 60 times. Between updates, from the detour street, 399.6 m and 398.5 m before, 0.00 m after. On the West 5th Avenue detour on 2027-01-06, 199.3 m before and 0.00 m after.
- **Measured, the alerts.** In force: 3 at 2026-12-17T10:05Z (route 3, route 7 detour, Bridgehead), 2 at 2026-12-15T12:20Z, 0 at 2026-12-14T22:00Z (the slow zone alert is in the feed for the next morning but not in force after 18:30), 1 at 2026-12-14T17:00Z (the slow zone), 0 under `baseline`. The brief named 22:00 as a slow zone moment; the test uses 17:00 for the slow zone, as this plan's first check asks, and keeps 22:00 as a moment with none.
- **Measured, the cancellations.** At 2026-12-15T12:20Z, route 3: 1 trip cancelled now and 3 more in the next hour.
- **Bytes.** Positions 10 to 14 kB a read, trip updates 60 to 135 kB, alerts 0.4 to 2 kB. Trip updates are read every fifth poll from 10 times up and every sixth at 1 time, alerts once a simulated day. At 60 times that is about 31 kB a poll on average against 11 kB before. Reading trip updates every poll doubled the service's and the browser's work on a loaded test machine, so they are read every 5 real seconds instead.
- **Frame time.** The frame loop is unchanged: disruptions are redrawn from a 200 ms timer and after reads, only when what is in force changes. Paired headless runs of `main` and this branch at 60 times on the same loaded server gave medians of 200 to 708 ms and 233 to 458 ms, within the machine's noise.
- **No tint for late vehicles.** The card carries the delay. A tint would compete with route colours, which are the only way to tell routes apart.
