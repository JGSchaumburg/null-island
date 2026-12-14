---
status: in-progress
depends: [stadium, street-model]
specs:
  - specs/behaviors/non-revenue.md
  - specs/world/base-map.md
  - specs/world/validation.md
  - specs/screens/map-viewer.md
---

# Plan: a bus garage, a rail yard, and the design for empty runs

## Scope

Design non-revenue movement for SimTA: depots, the vehicle day with its pull-outs, pull-ins and deadheads, the fleet, what each public feed shows of it, the TODS files it will fill and the viewer's toggle. Then place the depots that need no decision on the map: Waypoint Garage for routes 1 to 6, Epsilon Outstation for route 8, and Bearing Yard for the two rail lines. The rest of the build is the plans this one writes, in order.

Out: any change to stops, routes, trips, times, alignments, roads or feeds, apart from `feed_version`. No vehicle moves differently. The downtown routes' depot and the subway yard wait for the owner's decisions 2 and 3.

## Implements

- `specs/behaviors/non-revenue.md`: the whole design, and built from it the depots on the map and rules M12 to M14.
- `specs/world/base-map.md`: the `depot`, `parking`, `parking-space`, `gate` and `track` kinds, the depot tags on buildings, the `joins` property, the Depots section, the seed text and the named places.
- `specs/world/validation.md`: M4 covers the new kinds. New rules M12 to M14.
- `specs/screens/map-viewer.md`: depots drawn by their tags.

## Approach

1. Read the network for where blocks start and end, and which roads join. The roads are three networks that do not meet: the ring, the downtown grid and Epsilon Isle. Subway and rail share no point.
2. Choose sites by the design's rules: near the termini served, on a road of the right network or beside the line with room for a lead, on open land, the right size.
3. A small committed script, `tools/world/depots.py`, writes each depot in its own frame into `world/map.geojson`, as `tools/world/stadium.py` does for the stadium.
4. The validator learns the kinds and rules M12 to M14. The viewer draws the depots by their tags.
5. Look at each depot in the viewer close up and in the context of the island, and adjust until the garage reads as a bus garage and the yard as a rail yard.

## Validation

- [ ] `null-island validate` passes, and each of M12, M13 and M14 fires on a world broken that way in `tests/test_rules.py`.
- [ ] A test checks each depot's tags, size, capacity, buildings, bays, gates and tracks, that each clears roads, surface alignments, stations, stops, parks, lakes and the stadium, that Waypoint Garage's gates are on Equator Street East within 400 m of the Easting Station stop, that Bearing Yard's lead ends on the Headway Line, and that no provisional box stands on a depot.
- [ ] A test checks that `tools/world/depots.py` reproduces the committed features, twice the same.
- [ ] A test checks that `world/alignments.geojson` and the schedule's `shapes.txt` are byte-identical to `main`'s, and that the street model's counts are unchanged.
- [ ] The schedule zip differs from `main`'s only in `feed_version`.
- [ ] `tests/test_frozen_history.py` passes unedited.
- [ ] The viewer's headless browser test passes.
- [ ] `specops next` and `specops dag` are valid with the new plans.

## Risks / unknowns

- **feed_version.** It hashes every file under `world/`, so the depots give a new `feed_version` and a new zip digest. Nothing else in any feed changes.
- **Parallel work.** Other branches add downtown routes and campus features to `world/map.geojson`. The depots are written by their script, so a rebase re-runs it.
- **Rotated frames.** Epsilon Outstation and Bearing Yard lie along a road and a line, so their corners are rounded to 5 decimals. The rules allow 1 m.

## Notes

## Follow-ups
