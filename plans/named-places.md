---
status: in-progress
depends: [seed-world, map-viewer]
specs:
  - specs/world/base-map.md
  - specs/screens/map-viewer.md
---

# Plan: named places downtown

## Scope

Add Jarvus Square beside City Hall, Transit Lake on Transfer Hill, and three street names on the downtown grid: Continuous GTFS Way, John Levin Boulevard and Soo Street. Map features only.

Out: any stop, station, line, route, trip or timetable change. Station names are a separate change because they change the schedule.

## Implements

- `specs/world/base-map.md`: the named places table, the note on named grid streets, and the seed counts for parks and water.
- `specs/screens/map-viewer.md`: parks and water are labelled. The viewer already drew both; no viewer code changes.

## Approach

1. `park/jarvus-square`: one block of the grid, northeast of City Hall, set in about 11 m from the street centre lines on every side, so it touches no road, alignment or station.
2. `water/transit-lake`: a small lake where Transfer Hill has no road, alignment, stop or park within about a kilometre. Transfer Hill gets the lake's ring as a hole, so districts and lakes still tile the island (M3) and the district stays on land (M4).
3. Rename `road/grid-y+1`, `road/grid-x+1` and `road/grid-y-1`. Ids stay, so the provisional building generator, which finds the grid by id, is unchanged.
4. The building generator already leaves parks and lakes clear. A test pins that for the new features.
5. Redraw the viewer screenshots and the sketch map.

## Validation

- [ ] `null-island validate` passes.
- [ ] A test checks the five names and their kinds, that the square lies in Origin, clear of roads, alignments and stations, that no provisional building touches the square or the lake, and that no stop, station, route or headsign uses the names.
- [ ] Every file in `null-island gtfs`'s zip but `feed_info.txt` is byte-identical to `main`'s, and `feed_info.txt` differs only in `feed_version`, which hashes the world files by design.
- [ ] `tests/test_frozen_history.py` passes unedited, and the baseline digest pinned in CI is unchanged.
- [ ] The viewer's headless browser test passes, and the downtown screenshot shows the square and its street labels.

## Risks / unknowns

- **feed_version.** It is the hash of every file under `world/`, so any map change gives a new `feed_version` and a new zip digest. That is the spec working, not a feed change.
