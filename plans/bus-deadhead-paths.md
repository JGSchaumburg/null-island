---
status: in-progress
depends: [depot-records, traffic-records]
specs:
  - specs/behaviors/non-revenue.md
  - specs/world/streets.md
  - specs/behaviors/traffic.md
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

- [ ] Waypoint Garage's paths and times match the spec's table at 20 km/h, the downtown routes' over the roads of `more-depots` included.
- [ ] A path's ends are within 15 m of the gate and the stop.
- [ ] Paths and times are the same on every run and machine.
- [ ] M23 checks `a_n + D_in + sign_off_s < 86400 + d_1 - pull_out_s - D_out - report_s` with each bus depot's longest deadheads, and still passes (deferred from [`depot-records`](depot-records.md)).

## Risks / unknowns

- The spec's downtown rows were measured by `more-depots` over its new roads. A later road changes paths, and the table is measured again then.
