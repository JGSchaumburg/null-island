---
status: done
depends: [garage-and-yard]
specs:
  - specs/behaviors/non-revenue.md
  - specs/world/base-map.md
  - specs/world/streets.md
  - specs/world/validation.md
pr: 48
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

- [x] `null-island validate` passes with 71 rules, and T8 and the new M17 checks each fire on a world broken that way in `tests/test_rules.py`.
- [x] A test checks each new road's geometry, class, length and its joins to the grid and the ring, that none crosses a surface rail line, and that the street model gains exactly five segments and no road or intersection, measured against the same map with the five stretches taken off, so the check holds whatever other road is added.
- [x] T1 to T4 pass. Every bus alignment and the schedule's `shapes.txt` are byte-identical to `main`'s, and every route's runs are the same apart from the two renamed segments, the first blocks of routes 9 and 11 on West 8th Avenue and of route 10 on North 8th Street.
- [x] Every new segment has a typical speed from the `primary` class records.
- [x] A test holds the garage-to-downtown distances of the spec's table.
- [x] A test checks Antipode Yard's tags, size, capacity, tracks, shop and tunnel lead, and that it clears roads, surface alignments, stations, stops, lots, the garage and Bearing Yard.
- [x] Both scripts reproduce the committed features, twice the same, and their `--check` passes.
- [x] A test checks that no file outside frozen plans uses the retired phrase.
- [x] `tests/test_frozen_history.py` passes unedited. The schedule zip differs from `main`'s only in `feed_version`.
- [x] The viewer's headless browser test shows the new roads and the yard.
- [x] `specops next` and `specops dag` are valid with the renamed plan.

## Risks / unknowns

- **A parallel airport branch** edits `world/map.geojson`, the validator, the base-map and validation specs and the street counts. Both scripts re-run after a rebase. The street-count tests measure this change against the map with the five stretches taken off, and rule ids follow whatever `main` holds.
- **Renamed derived ids.** Five intersections and 14 grid segments change id because a road now meets them. Ids are derived, and no record names them.

## Notes

- Built in PR #48. The island screenshot, which shows the new roads and the yard, was redrawn in the closeout PR, because #48 merged before it was pushed. `viewer-downtown.png` does not reach the new roads and is unchanged.
- Street model: 42 roads, 299 intersections and 560 segments became 42, 299 and 565. Segments with a scheduled bus stayed at 91. Five intersections on the grid's edge and 14 grid segments changed id. Two of those segments carry buses: the first block of West 8th Avenue (routes 9 and 11) and of North 8th Street (route 10).
- Waypoint Garage's west gate to the first stop of each downtown block's first trip: Compass Row 1,161 m, East 4th Avenue & North 4th Street 2,661 m, Zero Market 3,210 m, Eichler 3,808 m and Longitude 4,360 m. The estimate before the roads was 1,174 m to 4,374 m. Eichler is 365 m nearer by Northeast Boulevard.
- No level crossing was added. R1 and R2 already cross grid streets at grade downtown, untagged: streets open question 4.
- Antipode Yard is 490 m by 122 m, with fourteen storage tracks of 274 to 454 m, capacity 28. The subway's weekday peak is 20, so its fleet is 24. Its 497 m lead runs in a tunnel from Easting to a portal at the west fence.
- The schedule zip changed only in `feed_version`, `633a3fd768b5` to `6730fe5cae7f`. No realtime pin moved.
- The frozen `garage-and-yard` plan keeps the retired phrase. The terminology test skips done plans.
- Street-count tests count main's roads only, or measure against the map with the change taken off, so another branch's road does not break them. The rule count in `tests/test_rules.py` is a literal 71.

## Follow-ups

- The next plans in the depot chain: `depot-records`, then `bus-deadhead-paths` and `rail-yard-leads`, then `vehicle-day`, `non-revenue-realtime`, `fleet-numbers-in-realtime`, `viewer-deadheads` and `tods-export`.
- Streets open question 4: whether to map the grid's existing rail crossings as level crossings.
