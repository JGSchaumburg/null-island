---
status: done
depends: [seed-world, map-viewer]
specs:
  - specs/world/base-map.md
  - specs/screens/map-viewer.md
  - specs/behaviors/determinism.md
pr: 23
---

# Plan: named places downtown

## Scope

Add Jarvus Square beside City Hall, Transit Lake on Transfer Hill, and three street names on the downtown grid: Continuous GTFS Way, John Levin Boulevard and Soo Street. Rename the subway station Plumb Street to Eichler Station, keeping its id.

Out: adding or removing stops, routes or trips, and any change to a time.

## Implements

- `specs/world/base-map.md`: the named places table, the note on named grid streets, and the seed counts for parks and water.
- `specs/screens/map-viewer.md`: parks and water are labelled. The viewer already drew both; no viewer code changes.
- `specs/behaviors/determinism.md`: before the first public release, a world change may alter past output and its pull request says which.

## Approach

1. `park/jarvus-square`: one block of the grid, northeast of City Hall, set in about 11 m from the street centre lines on every side, so it touches no road, alignment or station.
2. `water/transit-lake`: a small lake where Transfer Hill has no road, alignment, stop or park within about a kilometre. Transfer Hill gets the lake's ring as a hole, so districts and lakes still tile the island (M3) and the district stays on land (M4).
3. Rename `road/grid-y+1`, `road/grid-x+1` and `road/grid-y-1`. Ids stay, so the provisional building generator, which finds the grid by id, is unchanged.
4. The building generator already leaves parks and lakes clear. A test pins that for the new features.
5. Rename `station/plumb-street` through gitsheets. Its stop and platform ids stay, so only two `stop_name` values change in the schedule.
6. Redraw the viewer screenshots.

## Validation

- [x] `null-island validate` passes.
- [x] A test checks the five names and their kinds, that the square lies in Origin, clear of roads, alignments and stations, that no provisional building touches the square or the lake, and that no stop, station, line or route uses the names, and that Eichler Station keeps the id `plumb-street`.
- [x] `null-island gtfs` differs from `main`'s only in two `stop_name` values in `stops.txt` and in `feed_version`, which hashes the world files by design. The validator gate passes.
- [x] `tests/test_frozen_history.py` passes unedited, and the baseline digest pinned in CI is unchanged.
- [x] The viewer's headless browser test passes, and the downtown screenshot shows the square and its street labels.

## Risks / unknowns

- **feed_version.** It is the hash of every file under `world/`, so any map change gives a new `feed_version` and a new zip digest. That is the spec working.
- **Realtime bytes.** The realtime feeds carry ids, not names, so the frozen digests should hold. The test proves it.

## Notes

- The schedule zip went from `9e62ad85…6dc1` to `07945f3e…7578`: two `stop_name` values for Eichler Station and `feed_version` (`1fe81a594bda` to `0be419a59c75`). The realtime digests held.
- The building generator needed no change: it already skipped parks and lakes. The square's block lost its four boxes.
- Transit Lake first sat where its label collided with the Transfer Hill label and was hidden; it moved about 560 m north.
- `tools/sketch/render.py` does not reproduce the committed sketch images byte for byte with this machine's matplotlib, so the redrawn sketches also carry small drawing differences.
- Eichler Station is two stops north of City Hall on the Vermilion Line, with North Meridian between.
