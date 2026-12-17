---
status: done
depends: [two-named-streets, stop-times-square]
specs:
  - specs/world/base-map.md
  - specs/world/streets.md
pr: 67
---

# Plan: Numbered streets keep their numbers, and Wylie Way moves beside Four Square Park

## Scope

In: the owner's ruling of 2026-12-16 and 2026-12-17 on names and the numbered grid. He does not "love replacing numbered streets and breaking the grid", and wants "to hold the number streets constant as a principal", which "leaves the non numbered streets (and everything else)". He is "ok with not having 1st Street". He asked for Schrayer Street on the opposite side of Four Square Park from Wylie Way, then for "the one block street" and to "make that one Wylie Way", and to "drop Mr g way".

| Feature | Id | Was | Now |
|---|---|---|---|
| The first avenue west of Meridian Avenue | `road/grid-x-1` | Wylie Way | Schrayer Street, one of the four named 1st streets |
| The fifth street north of Equator Street | `road/grid-y+5` | Schrayer Street | North 5th Street |
| The seventh street north of Equator Street | `road/grid-y+7` | Mr G Way | North 7th Street |
| A one-block street on the park's east side | `road/wylie-way` | new | Wylie Way |
| The level crossing on `road/grid-x-1` | `level-crossing/rail-r2-grid-x-1` | Wylie Way level crossing of the Epsilon Line | Schrayer Street level crossing of the Epsilon Line |

The rule is written down: grid streets keep their numbers, the four 1st streets are named, and any other name goes off the numbered grid.

Out: South 7th Street, Wait For It Way, which awaits the owner's decision; any stop, station, line, route or headsign name; any change to a time; any viewer code; any new tag.

## Implements

- `specs/world/base-map.md`: a section, names on the grid; the named places table (Schrayer Street, Wylie Way and Four Square Park rewritten, Mr G Way gone); the seed; the road count, 68 to 69.
- `specs/world/streets.md`: a section, streets off the grid, for Wylie Way; the counts of the streets today and route 7's row.
- `specs/behaviors/traffic.md`: the count of midpoints and points in the areas rule.

## Approach

1. `tools/world/four_square_park.py` sets `road/grid-x-1` to Schrayer Street and `road/grid-y+5` to North 5th Street, and writes `road/wylie-way`: a straight `residential` line at longitude -0.0008, from North 4th Street (latitude 0.00719) to North 5th Street (0.00898). The park's west side is 0.0001 east of Schrayer Street, so its east side, at -0.0009, gets the same gap. Its slug is not a `grid-` slug, so the grid's lattice, `tools/world/grid.py` and the provisional buildings never take it for a grid line.
2. `tools/world/stop_times_square.py` sets `road/grid-y+7` back to North 7th Street and still names South 7th Street.
3. `tools/world/level_crossings.py` is run again, and the crossing on `road/grid-x-1` takes its new name.
4. Check that no bus moves differently: every bus route pattern and detour path, every bus pull-out, pull-in and reposition with its path, length and planned time in every service and period, and every realtime feed (VehiclePositions, TripUpdates, Alerts and VehiclePositions with the non-revenue flag) under `baseline` and `realistic` every 30 minutes of two days, compared between `main` and the branch.
5. Tests in `tests/test_named_places.py`: the names, that every numbered grid street carries its number but the four 1st streets and South 7th Street, that Wylie Way is one block on the park's east side opposite Schrayer Street and meets only North 4th and North 5th Streets, the level crossing's name, that the old names are gone, and the scripts' `--check`. Counts of the street model and of the provisional buildings move where they are asserted.

## Validation

- [x] `null-island validate` passes with every rule (79).
- [x] The tests above pass, and every existing test passes.
- [x] Every `tools/world/*.py --check` passes.
- [x] `null-island gtfs` differs from `main`'s only in `feed_version`. `tests/test_frozen_history.py` passes unedited and no pin moves.
- [x] No bus route's path or length, no deadhead's path, length or planned time and no realtime feed changes (step 4).
- [x] The viewer draws the labels Wylie Way, Schrayer Street, North 5th Street and Four Square Park around the park at zoom 17.4, at 1280 by 800 and at 390 by 800.

## Risks / unknowns

- **feed_version.** Any map change gives a new `feed_version` and so a new zip digest, by design.
- **A new street can move a deadhead.** A deadhead takes the shortest path over the streets, with ties broken by segment ids, and a new street changes ids. The comparison in step 4 is what shows none moved.
- **A one-block label.** A 199 m street's name may not draw where longer streets take the room. The screenshots show it.

## Notes

- The schedule zip changed only in `feed_version`, `ef84bef45634` to `f203b20e212c`. No realtime pin moved, and the TODS export is byte for byte `main`'s.
- Step 4 found no change: 24 pull-outs and pull-ins and 110 repositions with the same lengths and planned times, every pull-out and pull-in on the same coordinates, and 768 realtime feeds the same. Three repositions along North 4th Street gain a vertex at Wylie Way's T, on the same line. Route 7 runs 33 segments and crosses 32 intersections mid-trip, at 889 m the new one.
- Wylie Way took the two placeholder boxes on the east half of the park's block, so the count in `tests/test_grid.py` went from 1,505 to 1,503. Four count tests move with route 7's extra block, and the street count from the airport's day takes Wylie Way off with the script's `without()`.
- East 1st Avenue south of Datum Park, `road/grid-x+1-south`, is a feature of its own and keeps its number; the spec says so.
- The four labels draw at `#17.4/0.0083/-0.0012/0/30` at 1280 by 800 and at 390 by 800 with no change to the label rules. The README's screenshots were redrawn.

## Follow-ups

- South 7th Street, Wait For It Way, awaits the owner's decision.
