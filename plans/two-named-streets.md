---
status: done
depends: [named-places, grid-to-the-ring]
specs:
  - specs/world/base-map.md
pr: 62
---

# Plan: Wylie Way, Schrayer Street and Four Square Park

## Scope

In: the owner's ask, "add a Wylie Way and Schrayer Street somewhere", and his follow-up, "ideally have them intersect at a small Four Square Park". Two grid streets that cross take the names Wylie Way and Schrayer Street, and a pocket park named Four Square Park sits on a corner of their crossing.

Out: any stop, station, line, route or headsign name, any change to a time, any viewer code, and any new tag. The names are the owner's choice. The spec says only that, and says nothing about where they come from.

## Implements

- `specs/world/base-map.md`: three rows in the named-places table, a sentence in the seed, and the park count, 12 to 13.

## Approach

1. Pick two streets that cross, carry only a numbered name and are named by no stop, station, disruption record, traffic record, test or spec, so no feed byte but `feed_version` changes. West 1st Avenue (`road/grid-x-1`) and North 5th Street (`road/grid-y+5`) qualify. Both are old grid streets, each one feature from Radius Road to Radius Road, and `tools/world/grid.py` keeps an old street's properties, so its `--check` still holds. They cross one block west and one block north of North Meridian station.
2. `tools/world/four_square_park.py` sets the two names and writes `park/four-square-park`: the north-west quarter of the block whose south-east corner is North Meridian station, set in about 11 m from the two streets as Jarvus Square is, about 89 m square. `--check` exits 1 if the committed map differs. The provisional building generator already leaves parks clear.
3. Tests in `tests/test_named_places.py`: the three names and kinds, that the two streets cross at the park's corner, the park's size and that it is clear of streets, alignments, stations and stops and of provisional buildings, that no transit name takes the new names, and the script's `--check`.

## Validation

- [x] `null-island validate` passes with every rule (79).
- [x] The tests above pass, and every existing test passes.
- [x] `null-island gtfs` differs from `main`'s only in `feed_version`, which hashes the world files by design. `tests/test_frozen_history.py` passes unedited and no pin moves.
- [x] The viewer draws the labels Wylie Way, Schrayer Street and Four Square Park at the crossing, seen in a screenshot.

## Risks / unknowns

- **feed_version.** Any map change gives a new `feed_version` and so a new zip digest. That is the spec working, as it was for named places.
- **Label room.** A small park's label may be hidden where the street labels take the room. The screenshot shows it.

## Notes

- The schedule zip changed only in `feed_version`, `f4006826e3cc` to `d22ad277ba60` before the rebase on the compressed feeds. No realtime pin moved.
- The level crossing `level-crossing/rail-r2-grid-x-1` takes the new street name by its own script: "Wylie Way level crossing of the Epsilon Line".
- The park took one provisional box off its quarter block, so the count in `tests/test_grid.py` went from 1,510 to 1,509.
- At 1280 by 800 and at 390 by 800, `#17.4/0.0085/-0.0013/-45/30` looks north-west over the park to the crossing, and all three labels read.
