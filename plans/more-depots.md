---
status: in-progress
depends: [garage-and-yard]
specs:
  - specs/behaviors/non-revenue.md
  - specs/world/base-map.md
  - specs/world/streets.md
  - specs/world/validation.md
---

# Plan: roads out of downtown, a subway yard, and the deadhead decisions

## Scope

In: the owner's five decisions of 2026-12-14 written into `specs/behaviors/non-revenue.md` and the plans they change. The words are deadhead, pull-out, pull-in and non-revenue, as the owner put it: the design's earlier phrase is retired everywhere but in frozen plans, and the viewer's plan is renamed `viewer-deadheads`. For decision 2, five roads that join the downtown grid to the ring, written by a new script, `tools/world/roads.py`: Equator Street East and West and Meridian Avenue North and South carried from Radius Road to the grid's edge, and Northeast Boulevard to the grid's north-east corner. Rule T8, one road network per island. For decision 3, Antipode Yard, the subway yard, placed by `tools/world/depots.py`, with its lead in a tunnel to a portal, and M17 extended for tunnel tracks.

Out: the vehicle day, the fleet, deadhead paths and times in code, the non-revenue flag, fleet numbers in the feeds and the map's ghosted deadheads ([depot-records](depot-records.md), [bus-deadhead-paths](bus-deadhead-paths.md), [rail-yard-leads](rail-yard-leads.md), [vehicle-day](vehicle-day.md), [non-revenue-realtime](non-revenue-realtime.md), [fleet-numbers-in-realtime](fleet-numbers-in-realtime.md), [viewer-deadheads](viewer-deadheads.md)). No route, stop, trip, time or alignment changes, and no realtime byte.

## Implements

- `specs/behaviors/non-revenue.md`: the decisions, the road networks, Antipode Yard in the depots and fleet tables, the downtown deadheads measured over the new roads, the non-revenue flag, ghosted deadheads, deadheads under the same factors as trips.
- `specs/world/streets.md`: roads out of downtown, one network per island, the counts.
- `specs/world/base-map.md`: the portal of a subway lead, Antipode Yard in the seed and the named places, the seed counts.
- `specs/world/validation.md`: T8, and M17 for tracks in a tunnel.

## Approach

1. Record the decisions in the specs, in neutral words, and carry each into the plans it changes.
2. `tools/world/roads.py` keeps each of the five roads from its point on Radius Road outward and puts the grid's edge point in front, so a rerun after any rebase writes the same bytes and leaves a road extended further out alone.
3. Re-run the street model. Name every segment and intersection whose id changes, and check the street-speed and disruption records name none of them.
4. Antipode Yard in its own compass-square frame in `tools/world/depots.py`: a 490 m by 122 m site east of Waypoint Garage, fourteen storage tracks of two trains, a two-track shop, and a lead in a tunnel from the end of the Cerulean Line at Easting under Equator Street East to a portal at the west fence.
5. T8 by union of roads over the street model's intersections. M17 checks `tunnel` and `layer`.
6. Measure the downtown deadheads from Waypoint Garage by a shortest path over the new street model, as a test that holds the spec's table.

## Validation

- [ ] `null-island validate` passes with 71 rules, and T8 and the new M17 checks each fire on a world broken that way in `tests/test_rules.py`.
- [ ] A test checks each new road's geometry, class, length and its joins to the grid and the ring, that none crosses a surface rail line, and that the street model gains exactly five segments and no road or intersection, measured against the same map with the five stretches taken off, so the check holds whatever other road is added.
- [ ] T1 to T4 pass. Every bus alignment and the schedule's `shapes.txt` are byte-identical to `main`'s, and every route's runs are the same apart from the two renamed segments, the first blocks of routes 9 and 11 on West 8th Avenue and of route 10 on North 8th Street.
- [ ] Every new segment has a typical speed from the `primary` class records.
- [ ] A test holds the garage-to-downtown distances of the spec's table.
- [ ] A test checks Antipode Yard's tags, size, capacity, tracks, shop and tunnel lead, and that it clears roads, surface alignments, stations, stops, lots, the garage and Bearing Yard.
- [ ] Both scripts reproduce the committed features, twice the same, and their `--check` passes.
- [ ] A test checks that no file outside frozen plans uses the retired phrase.
- [ ] `tests/test_frozen_history.py` passes unedited. The schedule zip differs from `main`'s only in `feed_version`.
- [ ] The viewer's headless browser test shows the new roads and the yard.
- [ ] `specops next` and `specops dag` are valid with the renamed plan.

## Risks / unknowns

- **A parallel airport branch** edits `world/map.geojson`, the validator, the base-map and validation specs and the street counts. Both scripts re-run after a rebase. The street-count tests measure this change against the map with the five stretches taken off, and rule ids follow whatever `main` holds.
- **Renamed derived ids.** Five intersections and 14 grid segments change id because a road now meets them. Ids are derived, and no record names them.
