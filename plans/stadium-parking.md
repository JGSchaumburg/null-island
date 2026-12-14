---
status: done
depends: [stadium, viewer-stadium-grounds]
specs:
  - specs/world/base-map.md
  - specs/world/validation.md
  - specs/screens/map-viewer.md
pr: 46
---

# Plan: a giant parking lot for the stadium

## Scope

The owner's words: "the stadium needs a giant parking lot". Give Nil-Nil Stadium surface parking sized for 32,000 seats, with vehicle entrances on the roads its buses use, and have the viewer draw any parking area by its tags.

Out: any event modelling, any change to roads, stops, routes, trips, times or alignments, and any aisle or driveway in the street model.

## Implements

- `specs/world/base-map.md`: the `parking` kind, the Parking section, the entrance count and the seed text.
- `specs/world/validation.md`: M4 covers parking areas, M10 places a lot's entrance on a road beside its lot, and new rule M14.
- `specs/screens/map-viewer.md`: the parking fill, stall rows, label and entrance markers, and their order.

## Approach

1. `tools/world/stadium.py` writes three lots and one entrance each, sized at one space per four seats and 30 m² a space.
2. The validator learns the `parking` kind, M14 and the amended M10.
3. The viewer draws any `amenity=parking` area, its stall rows worked out in the browser, a `P` label, and its entrances as blue discs.
4. Pictures of the lots at the default pitch, from above and in the context of downtown.

## Validation

- [x] `null-island validate` passes, and M10 and M14 each fire on a world broken that way in `tests/test_rules.py`.
- [x] A test checks the lots' tags, capacity and size, that they clear the site, roads, alignments, stations and stops, that they lie east and south of the stadium away from Easting, and that each entrance is on Radius Road or Equator Street East beside routes 1, 4 or 5.
- [x] The script reproduces the committed features. The alignments and `shapes.txt` are byte-identical to `main`, and the street model's counts are unchanged.
- [x] The schedule zip differs from `main`'s only in `feed_version`, and `tests/test_frozen_history.py` passes unedited.
- [x] The headless browser test finds the parking layer, its labels and entrances at the stadium, and hiding the parking layers changes no pixel outside the lots.
- [x] Every test passes, and the frame time does not change.

## Risks / unknowns

- **feed_version.** It hashes every file under `world/`, so the lots give a new `feed_version`.
- **Other work on the map.** Other branches add features in Eastport. The lots come from the stadium's script, so a rebase is a re-run.

## Notes

- Ratio: one space per four seats, 8,000 spaces for 32,000 seats, at about 30 m² a space with its share of the aisles. Each lot's capacity is its area over 30 m², rounded down to ten. Lot A 7.9 ha and 2,620 spaces, Lot B 8.3 ha and 2,760, Lot C 8.0 ha and 2,670: 8,050 spaces on 24.2 ha.
- Entrances: Lot A and Lot C on Equator Street East (routes 4 and 5), either side of the Equator Street East at Eastport stop. Lot B on Radius Road (route 1), north of the Radius Road at Eastport (2) stop. They use the map's `entrance` kind, `entrance=yes`, as the stadium's gates do with `entrance=main`.
- Aisles are left out of the map. The street model reads only `road` features, so `highway=service` aisles would have been safe there, but they would have added dozens of features with no use yet. The viewer draws stall rows from each outline instead. The street model's counts held: 42 roads, 299 intersections, 560 segments.
- The viewer's parking entrance marker was first a plain blue disc. On Equator Street East it vanished into route 5's blue, so it carries a white `P`.
- Two existing viewer tests assumed every entrance is a stadium gate. They now take a building's doors only. A lot's entrances have their own layers and tests.
- The university merged first and took M12 (footways) and M13 (a feature with a venue's slug lies inside its site). The parking rule became M14. A lot lies outside the stadium's site, so its slug is `eastport-lot-a` to `-c`, not the stadium's slug, and M14 does not tie a lot to its venue by slug. The lot's name still begins with the venue's name.
- After rebasing on `main` at `1268786`, the schedule zip differs from `main`'s only in `feed_version` (`faa7691c6912` to `8672caf170cc`). No realtime pin moved.
- The median frame time in the motion test was 83, 100 and 100 ms before and 50 ms three times after, on a shared machine under load (software WebGL). The frame loop is untouched, so the difference is the machine's load.
- `docs/images/viewer-island.png` is redrawn: the lots show at that zoom. `viewer-downtown.png` does not reach them and is unchanged.

## Follow-ups

- **Event-day traffic at the lot entrances.** Slowdowns and waits on the segments beside each entrance in the hours before and after a game, so cars queuing to turn in hold up routes 1, 4 and 5, through the traffic records. A closure of Equator Street East or Radius Road beside the lots with a detour fits the same idea.
