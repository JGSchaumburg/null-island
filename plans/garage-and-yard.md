---
status: done
depends: [stadium, street-model]
specs:
  - specs/behaviors/non-revenue.md
  - specs/world/base-map.md
  - specs/world/validation.md
  - specs/screens/map-viewer.md
pr: 44
---

# Plan: a bus garage, a rail yard, and the design for empty runs

## Scope

Design non-revenue movement for SimTA: depots, the vehicle day with its pull-outs, pull-ins and deadheads, the fleet, what each public feed shows of it, the TODS files it will fill and the viewer's toggle. Then place the depots that need no decision on the map: Waypoint Garage for routes 1 to 6, Epsilon Outstation for route 8, and Bearing Yard for the two rail lines. The rest of the build is the plans this one writes, in order.

Out: any change to stops, routes, trips, times, alignments, roads or feeds, apart from `feed_version`. No vehicle moves differently. The downtown routes' depot and the subway yard wait for the owner's decisions 2 and 3.

## Implements

- `specs/behaviors/non-revenue.md`: the whole design, and built from it the depots on the map and rules M15 to M17.
- `specs/world/base-map.md`: the `depot`, `parking`, `parking-space`, `gate` and `track` kinds, the depot tags on buildings, the `joins` property, the Depots section, the seed text and the named places.
- `specs/world/validation.md`: M4 covers the new kinds. New rules M15 to M17, and M14, the stadium's parking rule, lets a depot's gates serve its apron.
- `specs/screens/map-viewer.md`: depots drawn by their tags.

## Approach

1. Read the network for where blocks start and end, and which roads join. The roads are three networks that do not meet: the ring, the downtown grid and Epsilon Isle. Subway and rail share no point.
2. Choose sites by the design's rules: near the termini served, on a road of the right network or beside the line with room for a lead, on open land, the right size.
3. A small committed script, `tools/world/depots.py`, writes each depot in its own frame into `world/map.geojson`, as `tools/world/stadium.py` does for the stadium.
4. The validator learns the kinds and rules M15 to M17. The viewer draws the depots by their tags.
5. Look at each depot in the viewer close up and in the context of the island, and adjust until the garage reads as a bus garage and the yard as a rail yard.

## Validation

- [x] `null-island validate` passes, and each of M15, M16 and M17 fires on a world broken that way in `tests/test_rules.py`.
- [x] A test checks each depot's tags, size, capacity, buildings, bays, gates and tracks, that each clears roads, surface alignments, stations, stops, parks, lakes, the stadium and the university, that Waypoint Garage's gates are on Equator Street East within 400 m of the Easting Station stop, that Bearing Yard's lead ends on the Headway Line, and that no provisional box stands on a depot.
- [x] A test checks that `tools/world/depots.py` reproduces the committed features, twice the same.
- [x] A test checks that `world/alignments.geojson` and the schedule's `shapes.txt` are byte-identical to `main`'s, and that the street model's counts are unchanged.
- [x] The schedule zip differs from `main`'s only in `feed_version`.
- [x] `tests/test_frozen_history.py` passes unedited.
- [x] The viewer's headless browser test passes.
- [x] `specops next` and `specops dag` are valid with the new plans.

## Risks / unknowns

- **feed_version.** It hashes every file under `world/`, so the depots give a new `feed_version` and a new zip digest. Nothing else in any feed changes.
- **Parallel work.** Other branches add downtown routes and campus features to `world/map.geojson`. The depots are written by their script, so a rebase re-runs it.
- **Rotated frames.** Epsilon Outstation and Bearing Yard lie along a road and a line, so their corners are rounded to 5 decimals. The rules allow 1 m.

## Notes

- The roads are three networks that do not meet: the ring (routes 1 to 6), the downtown grid (routes 7, 9, 10 and 11) and Epsilon Isle (route 8). So no one garage reaches every route by road, and the downtown routes' depot waits for decision 2. Their weekday peak is 15 blocks, a fleet of 18. With the road recommended in decision 2, Waypoint Garage serves them too: peak 59, fleet 71, pull-outs downtown 1,174 m to 4,374 m. Subway and rail share no point, so the subway yard waits for decision 3.
- Waypoint Garage is 200 m by 150 m (3.0 ha) with 92 bays in four rows, a 100 m maintenance building, a bus wash and a fuel canopy. Its gates are 224 m and 357 m by road from the Easting Station stop. Weekday peak 44 blocks, fleet 53.
- Epsilon Outstation is 78 m by 49 m with a shed and 4 bays, 405 m from Epsilon Landing. Peak 2, fleet 3.
- Bearing Yard is 517 m by 63 m: a 94 m lead off the Headway Line, a ladder, six storage tracks of 345 to 456 m and two tracks into a 133 m by 16 m shop. The lead is 1,113 m along the line from Origin Terminal. Peak 8, fleet 10.
- Deadheads were measured with a throwaway shortest-path script over the road features and the rail alignments, at 20 km/h for buses, 50 km/h on the rail line and 15 km/h on the lead. `bus-deadhead-paths` and `rail-yard-leads` compute them for real.
- OSM tags were checked on the wiki on 2026-12-13. `landuse=depot` is only proposed, and its own page suggests `landuse=industrial` with `industrial=depot`, so a bus garage uses that with `depot=bus`. `landuse=railway`, `service=yard`, `railway=workshop`, `amenity=car_wash` with `bus=designated`, `amenity=parking_space` and `barrier=gate` are in use.
- TODS 2.0.0 removed `deadheads.txt`, `ops_locations.txt` and `deadhead_times.txt`. The design uses the 2.1.0 supplement files.
- The schedule zip differs from `main`'s only in `feed_version`, `faa7691c6912` to `8f7e2539c4b6`, after rebasing on `main` at `1268786` (traffic records and the university). The university took rules M12 and M13 first, so the depot rules are M14 to M16. The realtime pins held.

## Follow-ups

- Decisions 1 to 5 in `specs/behaviors/non-revenue.md`, for the owner.
- The plans this one wrote, in order: `more-depots`, `depot-records`, `bus-deadhead-paths`, `rail-yard-leads`, `vehicle-day`, `non-revenue-realtime`, `fleet-numbers-in-realtime`, `viewer-empty-runs`, `tods-export`.
