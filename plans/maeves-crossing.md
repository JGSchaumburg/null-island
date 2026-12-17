---
status: done
depends: [schrayer-street-by-the-park]
specs:
  - specs/world/base-map.md
  - specs/world/streets.md
  - specs/world/validation.md
  - specs/behaviors/traffic.md
  - specs/screens/map-viewer.md
pr: 70
---

# Plan: Maeve's Crossing across Zero Lake, and South 7th Street gets its number back

## Scope

In: the owner's choice, of three sites shown for a new honorific place name, of the first: a causeway across Zero Lake from Radius Road to Shore Road, named Maeve's Crossing. With it, the grid's one exception left by the last plan is settled by the rule that plan wrote, numbered grid streets keep their numbers.

| Feature | Id | Was | Now |
|---|---|---|---|
| A causeway across Zero Lake | `road/maeves-crossing` | new | Maeve's Crossing, `secondary`, `embankment=yes` |
| The seventh street south of Equator Street | `road/grid-y-7` | Wait For It Way | South 7th Street |
| The level crossing on `road/grid-y-7` | `level-crossing/rail-r2-grid-y-7` | Wait For It Way level crossing of the Epsilon Line | South 7th Street level crossing of the Epsilon Line |

A road over a lake is new to the map. Roads lie on land ([M4](../specs/world/validation.md#map)), and the map's one `bridge` carries rail. A causeway is a road on an embankment, which OpenStreetMap tags `embankment=yes` on the way, not a bridge, so the road kind gains that one optional tag and M4 lets a road so tagged cross a lake, never the sea, with both ends on land.

Out: any stop, station, line, route, headsign or schedule change; any bus route on the crossing; any viewer code; a bridge or `layer` tag.

## Implements

- `specs/world/base-map.md`: the road kind's optional `embankment=yes` and its count, 69 to 70; causeways in the rules per kind; the seed; names on the grid, where the exception list is now empty; the named places table, Maeve's Crossing in and Wait For It Way out.
- `specs/world/validation.md`: M4 for a causeway.
- `specs/world/streets.md`: Maeve's Crossing in streets off the grid; the streets today and route 1's row.
- `specs/behaviors/traffic.md`: the areas rule's counts, and the one segment in no district.
- `specs/screens/map-viewer.md`: a causeway is drawn as any road of its class.

## Approach

1. Spec first, as above.
2. `src/null_island/validate.py`: `embankment` is an optional road tag (F5), and M4 checks a road with `embankment=yes` against its island with its lakes, its ends against land, and that it crosses a lake.
3. `tools/world/maeves_crossing.py` writes `road/maeves-crossing`: a straight `secondary` line at latitude -0.01556 from Radius Road's south-east vertex (0.01556) to Shore Road (0.02944, 0.3 m from its line), with a `without()` that takes it off for tests that count the street model.
4. `tools/world/stop_times_square.py` sets `road/grid-y-7` to South 7th Street, and `tools/world/level_crossings.py` is run again so its crossing takes the name.
5. Check that no bus moves differently: every bus route pattern's length and every pull-out, pull-in and reposition between terminals with its path, length and planned time in every service and period, compared between `main` and the branch; the schedule zip file by file; the TODS export; and the realtime feeds as JSON under `realistic` and `baseline` at 2027-03-01 08:00 and 17:30 and 2026-12-17 10:00, VehiclePositions also with the non-revenue flag.
6. Tests in `tests/test_named_places.py`: the name and tags, the ends on Radius Road and Shore Road, the middle in Zero Lake, that it meets only those two roads, the script's `--check`, South 7th Street's number and its level crossing's name, and the old name gone. Validator tests in `tests/test_rules.py` for a causeway. Counts of the street model move where they are asserted, each with a comment.
7. Screenshots of Zero Lake with the crossing and its label at 1280 by 800 and 390 by 800, and of South 7th Street's label; the README's screenshots redrawn if they show the lake.

## Validation

- [x] `null-island validate` passes with every rule (79).
- [x] The tests above pass, and every existing test passes.
- [x] Every `tools/world/*.py --check` passes.
- [x] `null-island gtfs` differs from `main`'s only in `feed_version`. `tests/test_frozen_history.py` passes unedited.
- [x] No bus route's path or length, no deadhead's path, length or planned time and no realtime feed changes (step 5).
- [x] The viewer draws Maeve's Crossing over Zero Lake with its label at 1280 by 800 and 390 by 800, and South 7th Street's label.

## Risks / unknowns

- **feed_version.** Any map change gives a new `feed_version` and so a new zip digest, by design.
- **A new road can shorten a deadhead.** A causeway between the ring and the shore road is a new way round the south-east. Step 5 shows whether any deadhead takes it.
- **A segment over water.** The causeway's midpoint lies on the lake, which no district covers, so the areas rule of the typical day holds it in no district.

## Notes

- The schedule zip changed only in `feed_version`, `f203b20e212c` to `28be90517754`: every other file is byte for byte `main`'s. The TODS export is byte for byte `main`'s. `tests/test_frozen_history.py` passes unedited.
- Step 5 found no change: 158 pull-outs, pull-ins and repositions between terminals with the same coordinates, lengths and planned times in every service and period, and 24 realtime feeds the same entity for entity, headers included. Four deadheads pass the T on Radius Road on the same path and gain a run and a crossing: Waypoint Garage's pull-out to and pull-in from `stop/bus-0020`, and the repositions between `stop/bus-0001` and `stop/bus-0020`. The first two are in the pinned deadhead digest, which lists segment ids, so it moved in a commit of its own.
- Route 1 runs 62 segments and crosses 61 intersections mid-trip, the new one at 13,380 m. Route 4 runs 4 and crosses 3, at 4,428 m one way and 3,987 m the other. Both keep their paths and lengths.
- The street model has 70 roads, 522 intersections and 988 segments, 150 with a scheduled bus. Three count tests gain the two cut blocks, the grid's and the airport's tests take the crossing off with the script's `without()`, and the areas test names the causeway's segment, whose midpoint is on the lake and so in no district.
- No viewer code changed. Roads draw over the lake fill, so the causeway draws as a `secondary` road across the water, and its label from zoom 15, at `#15/-0.0153/0.0225` at 1280 by 800 and at 390 by 800. South 7th Street's label draws at zoom 16. The README's island screenshot was redrawn; the downtown one does not show the lake.
