---
status: planned
depends: [garage-and-yard]
specs:
  - specs/behaviors/non-revenue.md
  - specs/world/base-map.md
  - specs/world/streets.md
awaits:
  - "the owner's decision 2 in specs/behaviors/non-revenue.md: one bus garage with a road joining the downtown grid to the ring, or a second garage downtown"
  - "the owner's decision 3 in specs/behaviors/non-revenue.md: a subway yard of its own, as recommended, or one shared with rail"
---

# Plan: a depot for every route and line

## Scope

In: the answer to decision 2 for the downtown routes, either Equator Street East carried 850 m west to the grid (a road change, after `traffic-records` so the street-speed records name the new segment) or a downtown garage of about 2 ha, and the subway yard of decision 3, Antipode Yard, with its lead. Each placed by `tools/world/depots.py`.

Out: records, fleet and the vehicle day ([depot-records](depot-records.md)).

## Implements

- `specs/behaviors/non-revenue.md`: the depots table, decisions 2 and 3 recorded as decided.
- `specs/world/base-map.md`, `specs/world/streets.md`: the new depot or road, and the street counts if a road is added.

## Approach

1. Record the owner's decisions in the spec.
2. If a road: extend `road/equator-street-east` west to the grid, re-run the street model, and name every segment and intersection that changes. If a garage: a downtown block, its gates on two grid streets.
3. Antipode Yard north of Equator Street East beyond Waypoint Garage, its lead carrying the Cerulean Line's tunnel on to a portal, the tunnel part tagged `tunnel=yes`, `layer=-1`.

## Validation

- [ ] Every bus route's two terminals are reachable by road from one garage's gate, and every line's from one yard's lead.
- [ ] M15 to M17 pass. T1 to T4 pass, with the street counts in `streets.md` updated if a road is added.
- [ ] Alignments and shapes are byte-identical. Only `feed_version` changes in the schedule zip.

## Risks / unknowns

- Routes 9, 10 and 11 are built (PR #45). Downtown's weekday peak is 15 blocks (route 7 5, route 9 6, routes 10 and 11 2 each), a fleet of 18. With the road, Waypoint Garage's peak is 59 and its fleet 71, inside its 92 bays; without it, a downtown garage of about 1 ha holds 18.

- A road joining the grid changes Equator Street East's segments, which traffic records may name. Do it after `traffic-records` and before `downtown-traffic`.
