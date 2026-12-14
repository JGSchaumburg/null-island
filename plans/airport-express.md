---
status: planned
depends: [airport-rail-link]
specs:
  - specs/world/transit-network.md
  - specs/world/service.md
  - specs/feeds/gtfs-schedule.md
---

# Plan: express trains to the airport

## Scope

In: the first trips that do not stop everywhere. A `patterns` sheet per line: named patterns, each listing the stations it stops at, with its own headways by service and period. Each pattern becomes separate GTFS trips on the same route, with its own `trip_headsign` (`Airport Express`) and its own `shape_id` only if its path differs, which on R1 it does not.

The R1 airport express stops at Origin Terminal, Farebox Lane, Headway Heights and Airport. At the mode's 50 km/h and 45 s a stop it takes 8:23 from Origin Terminal to the airport, against 11:23 all stops.

Out: overtaking. The express runs between all-stops trains on one track pair, so its headways are chosen so it never catches the train ahead. Anything that changes the all-stops pattern's times.

## Implements

- `specs/world/transit-network.md`: the `patterns` sheet, its schema and rules.
- `specs/world/service.md`: how a pattern's trips and times are made, and its headways.
- `specs/feeds/gtfs-schedule.md`: separate trips on the same route, the headsign.

## Approach

1. Design the sheet: a pattern id, its line, its stations in order, and headways like `headways`.
2. The schedule rule: a pattern's running time between its stops is the sum of the segments it passes, at the mode's speed, with the dwell only where it stops.
3. Validator rules for patterns, with the next free ids.
4. One R1 express pattern every 30 minutes from 06:00 to 22:00.

## Validation

- [ ] `null-island validate` passes, and each new rule fires on a broken world.
- [ ] Express trips run Origin Terminal to Airport in 8:23 and never reach a station within one minimum headway of the all-stops train ahead.
- [ ] The GTFS validator passes, and the viewer draws express trains on R1's shape.
- [ ] The pull request names every pin it moves.

## Risks / unknowns

- **Realtime.** Every factor must handle trips that skip stations by design, which is not a skipped stop and must never say so.
