---
status: planned
depends: [university, term-calendar, traffic-schedule]
specs:
  - specs/world/transit-network.md
  - specs/world/service.md
  - specs/world/streets.md
---

# Plan: a campus shuttle, the ninth bus route

## Scope

In: a ninth bus route, the campus shuttle, from Northing station at the university's main gate south along Meridian Avenue North to Almanac, then along Radius Road to Farebox Lane, about 3.6 km each way. It links the campus with the Vermilion Line at both ends of its walk and with rail line R1 at Farebox Lane. It runs on the term-time service of [term-calendar](term-calendar.md), so it runs only in term.

It needs:

- **A route record** with a free `ref`, its colour and name, and an alignment along the two roads that passes T3: every edge within 2 m of Meridian Avenue North or Radius Road.
- **Stops.** The existing Northing Station, Almanac Station and Radius Road stops where the route passes them, a new stop at the university's side gate on Meridian Avenue North, and a stop at Farebox Lane station. New stops lie within 5 m of a road (T4) and keep N9's unique names.
- **A schedule.** Headways by period on term weekdays: every 5 minutes at the morning and evening peaks, every 10 minutes midday, every 15 minutes in the evening, none at night or on weekends.
- **Running times** from the traffic work's typical day on the segments the route runs on: `meridian-avenue-north/...` and the Radius Road segment to Farebox Lane, by period, once [traffic-schedule](traffic-schedule.md) computes running times from it.

Out: demand modelling, crowding, event-day service, any change to the existing eight routes.

## Implements

- `specs/world/transit-network.md`: the route, its alignment and stops, the route count.
- `specs/world/service.md`: its headways on the term-time service.
- `specs/world/streets.md`: the segments it runs on, and the counts with a bus.

## Approach

1. Draw the alignment from the road coordinates of Meridian Avenue North and Radius Road, as the other routes' alignments are drawn, so the street model matches it exactly.
2. Add the stops and the route through gitsheets, one call.
3. Add headways on the term-time service.
4. Take running times from the typical day.

## Validation

- [ ] `null-island validate` passes: T3, T4, N4, N7 and S2 hold for the new route.
- [ ] `null-island streets --route` lists its runs on Meridian Avenue North and Radius Road, and no unmatched edge.
- [ ] The schedule has trips on it only on term weekdays, and none in a break.
- [ ] Its running times between stops equal the typical day's times on its segments, by period.
- [ ] The GTFS validator passes.
- [ ] The pull request names every pin it moves. A new route changes the schedule and the `baseline` digests, which the project's rules forbid outside the world-building phase. It needs the owner's word under that phase, or a dated entry that starts it on its merge day.

## Risks / unknowns

- **Baseline.** Adding a route to `baseline` changes its bytes. If the world-building phase has ended, the shuttle must start on a future service date only.
- **Radius Road segment.** The Radius Road segment from Almanac to Farebox Lane is kilometres long, so its running time is one number per period, not block by block.
