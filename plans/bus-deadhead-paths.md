---
status: planned
depends: [depot-records, traffic-records]
specs:
  - specs/behaviors/non-revenue.md
  - specs/world/streets.md
  - specs/behaviors/traffic.md
---

# Plan: bus deadhead paths on the streets

## Scope

In: the shortest path by length over street segments from a garage's gates to each terminal it serves and back, with the tie rule, matched to segments and intersections like a detour path. Running times from the typical day's speeds and expected waits for the period of departure. Reads the street-speed and signal records that `traffic-records` built. On today's neutral day every segment is 20 km/h with no signals. When `downtown-traffic` lands its first typical day, deadhead times change with it, with no change here.

Out: the timeline ([vehicle-day](vehicle-day.md)).

## Implements

- `specs/behaviors/non-revenue.md`: paths and running times for buses.

## Approach

1. A graph of segments from `null_island.streets`, Dijkstra by length, ties by the bytes of the segment id list.
2. Pieces and expected waits as the typical day gives them for trips (`traffic-schedule`).
3. `null-island streets --depot <slug>` prints each deadhead's segments, length and time.

## Validation

- [ ] Waypoint Garage's paths and times match the spec's table at 20 km/h.
- [ ] A path's ends are within 15 m of the gate and the stop.
- [ ] Paths and times are the same on every run and machine.

## Risks / unknowns

- A road added by `more-depots` changes paths. The spec's table is regenerated then.
