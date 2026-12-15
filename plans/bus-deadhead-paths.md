---
status: done
depends: [depot-records, traffic-records]
specs:
  - specs/behaviors/non-revenue.md
  - specs/world/streets.md
  - specs/behaviors/traffic.md
pr: 54
---

# Plan: bus deadhead paths on the streets

## Scope

In: the shortest path by length over street segments from a garage's gates to each terminal it serves and back, with the tie rule, matched to segments and intersections like a detour path. Planned running times from the typical day's speeds and expected waits for the period of departure, as the owner decided on 2026-12-14 (decision 4 in `specs/behaviors/non-revenue.md`). Under a profile the same factors as trips act on them, in [vehicle-day](vehicle-day.md). Reads the street-speed and signal records that `traffic-records` built. On today's neutral day every segment is 20 km/h with no signals. When `downtown-traffic` lands its first typical day, deadhead times change with it, with no change here.

Out: the timeline ([vehicle-day](vehicle-day.md)).

## Implements

- `specs/behaviors/non-revenue.md`: paths and running times for buses.

## Approach

1. A graph of segments from `null_island.streets`, Dijkstra by length, ties by the bytes of the segment id list.
2. Pieces and expected waits as the typical day gives them for trips (`traffic-schedule`).
3. `null-island streets --depot <slug>` prints each deadhead's segments, length and time.
4. Rule M23 counts deadhead times: each bus depot's longest pull-out and pull-in join its report and sign-off (deferred from [`depot-records`](depot-records.md)).

## Validation

- [x] Waypoint Garage's paths and times match the spec's table at 20 km/h, the downtown routes' over the roads of `more-depots` included.
- [x] A path's ends are within 15 m of the gate and the stop.
- [x] Paths and times are the same on every run and machine.
- [x] M23 checks `a_n + D_in + sign_off_s < 86400 + d_1 - pull_out_s - D_out - report_s` with each bus depot's longest deadheads, and still passes (deferred from [`depot-records`](depot-records.md)).

## Risks / unknowns

- The spec's downtown rows were measured by `more-depots` over its new roads. A later road changes paths, and the table is measured again then.

## Notes

- Built in PR #54. `null_island.deadheads`, `null-island streets --depot`, and M23's deadhead terms. No new rule: 79.
- Lengths are compared in whole millimetres, each piece rounded half up, so equal grid paths tie exactly and the segment id rule decides. A piece of no length, where a stop sits on an intersection, is left out of the id list. The spec says both now.
- A pull-out takes the period that holds its arrival, since it is timed back from it and its departure depends on its own time. A pull-in takes the period of its departure. The spec says so now.
- Waypoint Garage's 11 terminals all go by the west gate: 210 m and 38 s to Easting Station up to 6,401 m and 1,152 s to Headway Heights Station. Epsilon Outstation: 392 m and 70 s.
- The spec's table was measured again. The downtown rows held. The others were 13 to 15 m too long, about the gate's 13.4 m to its road. Westing Station went from 7,869 m to 5,111 m, straight through downtown on Equator Street, so Headway Heights Station is now the longest. The spec was corrected first.
- M23's tightest margin went from 11,161 s to 8,857 s: Waypoint Garage, weekday to weekday and Sunday to Monday.
- Rebased on `rail-yard-leads` (PR #53), which had already made M23 count the yards' deadheads. M23 now takes a yard's from `null_island.tracks` and a bus depot's from `null_island.deadheads`. With both, Waypoint Garage is still the tightest, 8,857 s, and Antipode Yard next, 11,012 s.
- No feed byte changed: `feed_version` stays `9151ae4ff412`, and no pin moved.

## Follow-ups

- [`vehicle-day`](vehicle-day.md) uses `pull_out_time`, `pull_in_time`, `between` for repositions, and each deadhead's runs and points for positions.
