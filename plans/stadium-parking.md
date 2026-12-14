---
status: in-progress
depends: [stadium, viewer-stadium-grounds]
specs:
  - specs/world/base-map.md
  - specs/world/validation.md
  - specs/screens/map-viewer.md
---

# Plan: a giant parking lot for the stadium

## Scope

The owner's words: "the stadium needs a giant parking lot". Give Nil-Nil Stadium surface parking sized for 32,000 seats, with vehicle entrances on the roads its buses use, and have the viewer draw any parking area by its tags.

Out: any event modelling, any change to roads, stops, routes, trips, times or alignments, and any aisle or driveway in the street model.

## Implements

- `specs/world/base-map.md`: the `parking` kind, the Parking section, the entrance count and the seed text.
- `specs/world/validation.md`: M4 covers parking areas, M10 places a lot's entrance on a road beside its lot, and new rule M12.
- `specs/screens/map-viewer.md`: the parking fill, stall rows, label and entrance markers, and their order.

## Approach

1. `tools/world/stadium.py` writes three lots and one entrance each, sized at one space per four seats and 30 m² a space.
2. The validator learns the `parking` kind, M12 and the amended M10.
3. The viewer draws any `amenity=parking` area, its stall rows worked out in the browser, a `P` label, and its entrances as blue discs.
4. Pictures of the lots at the default pitch, from above and in the context of downtown.

## Validation

- [ ] `null-island validate` passes, and M10 and M12 each fire on a world broken that way in `tests/test_rules.py`.
- [ ] A test checks the lots' tags, capacity and size, that they clear the site, roads, alignments, stations and stops, that they lie east and south of the stadium away from Easting, and that each entrance is on Radius Road or Equator Street East beside routes 1, 4 or 5.
- [ ] The script reproduces the committed features. The alignments and `shapes.txt` are byte-identical to `main`, and the street model's counts are unchanged.
- [ ] The schedule zip differs from `main`'s only in `feed_version`, and `tests/test_frozen_history.py` passes unedited.
- [ ] The headless browser test finds the parking layer, its labels and entrances at the stadium, and hiding the parking layers changes no pixel outside the lots.
- [ ] Every test passes, and the frame time does not change.

## Risks / unknowns

- **feed_version.** It hashes every file under `world/`, so the lots give a new `feed_version`.
- **Other work on the map.** Other branches add features in Eastport. The lots come from the stadium's script, so a rebase is a re-run.
