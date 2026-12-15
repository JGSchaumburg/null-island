---
status: planned
depends: [airport-express]
specs:
  - specs/world/service.md
  - specs/feeds/gtfs-schedule.md
---

# Plan: late service to the airport

## Scope

In: a late period, about 25:00 to 26:30, that only the airport pattern of airport-express uses, so trains meet the last flights. It is service past midnight: departures after 24:00:00 on the service date before, as GTFS writes them.

Out: late service on any other line or route.

## Implements

- `specs/world/service.md`: a period that ends after 25:00, and which patterns or lines run in it.
- `specs/feeds/gtfs-schedule.md`: times past 24:00:00.

## Approach

1. A `late` period from 25:00:00 to 26:30:00 after `night`.
2. Headways for the R1 airport pattern only, every 30 minutes.
3. Check that realtime, the viewer's clock and the time controls handle a trip that starts after 24:00 on the service date before.

## Validation

- [ ] `null-island validate` passes, S3 among them.
- [ ] The feed has R1 airport trips from 25:00 to 26:30 on each service date, and none on other lines.
- [ ] The GTFS validator passes, the realtime feeds show the trips at the right moments, and the viewer draws them.
- [ ] The pull request names every pin it moves.

## Risks / unknowns

- **Overlap with the next day.** Two service dates are in force at once after midnight. Realtime already handles trips past 24:00 under `night`, so this should hold, but it is the first period to run so late.
