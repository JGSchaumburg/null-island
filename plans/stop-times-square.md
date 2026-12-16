---
status: in-progress
depends: [two-named-streets, university]
specs:
  - specs/world/base-map.md
---

# Plan: Stop Times Square, Wait For It Way and Mr G Way

## Scope

In: four names on the map, after the owner's "Soooo much room for easter eggs". A square across Meridian Avenue from Jarvus Square, two old grid streets, and the university's pitch. Each name's reference is written in the named places table.

| Name | Id | Was |
|---|---|---|
| Stop Times Square | `park/stop-times-square` | new |
| Wait For It Way | `road/grid-y-7` | South 7th Street |
| Mr G Way | `road/grid-y+7` | North 7th Street |
| Conditionally Required Field | `pitch/northing-university` | University Fields pitch |

Out: any stop, station, line, route or headsign name, any change to a time, any viewer code, and any new kind or tag.

## Implements

- `specs/world/base-map.md`: four rows in the named places table, a sentence in the seed, and the park count, 13 to 14.

## Approach

1. Pick streets as `two-named-streets` did: old grid streets, one feature each, that carry only a numbered name, that no route runs on, and that no stop, station, disruption record, traffic record, test or spec names. North 7th Street and South 7th Street are the two left. `tools/world/grid.py` keeps an old street's properties, so its `--check` still holds.
2. `tools/world/stop_times_square.py` sets the two names and writes `park/stop-times-square`: the block north-west of City Hall station, with Jarvus Square's bounds mirrored across Meridian Avenue. `--check` exits 1 if the committed map differs.
3. South 7th Street crosses the Epsilon Line at grade. `tools/world/level_crossings.py` is run again, and the crossing takes its road's new name.
4. The pitch's name is one string in `tools/world/university.py`, which is run again.
5. Tests in `tests/test_named_places.py`: the four names and kinds, the square's bounds against Jarvus Square's, that it is clear of streets, alignments, stations, stops and provisional buildings, the level crossing's name, that the old names are gone, that no transit name takes the new names, and the script's `--check`.

## Validation

- [ ] `null-island validate` passes with every rule (79).
- [ ] The tests above pass, and every existing test passes.
- [ ] Every `tools/world/*.py --check` passes.
- [ ] `null-island gtfs` differs from `main`'s only in `feed_version`. `tests/test_frozen_history.py` passes unedited and no pin moves.
- [ ] The viewer draws the label Stop Times Square beside Jarvus Square, seen in the downtown screenshot.

## Risks / unknowns

- **feed_version.** Any map change gives a new `feed_version` and so a new zip digest, as it was for named places.
- **Each name is easy to drop.** A street name is one string in the script, and the square is one feature.
