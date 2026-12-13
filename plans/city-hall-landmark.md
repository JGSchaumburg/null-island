---
status: done
depends: [named-places, map-viewer]
specs:
  - specs/world/base-map.md
  - specs/world/validation.md
  - specs/screens/map-viewer.md
pr: 24
---

# Plan: a proper City Hall

## Scope

Put the first real building in the base map: Null Island City Hall, a courtyard block with a clock tower, on the block southeast of City Hall station. Its tower stands on the north side, facing Jarvus Square across Equator Street.

Out: any other building, a label for the building, and any change to stops, routes, trips or times.

## Implements

- `specs/world/base-map.md`: the `building-part` kind, the rules for parts, the named places row and the seed counts.
- `specs/world/validation.md`: M4 and M6 cover parts; new rules M7 (a part belongs to its building, sane heights, colours) and M8 (stacked parts share no height).
- `specs/screens/map-viewer.md`: parts drawn from `min_height` to `height` in their `building:colour`; no provisional boxes on a block with a base-map building; box heights capped at 75 m.

## Approach

1. A small committed script, `tools/world/city_hall.py`, writes `building/city-hall` and its parts into `world/map.geojson` in canonical form. The block is 178 m square, set in about 11 m from the street centre lines like the square. Four wings ring an open courtyard; four corner pavilions stand a little taller with stepped roofs; the east, south and west sides have an entrance pavilion over a portal; the north side's entrance carries the tower in six stages that narrow to a cap.
2. The validator learns the `building-part` kind and rules M7 and M8.
3. The building generator skips any block a base-map building touches, and its height cap drops from 130 to 75 m.
4. The viewer draws world buildings in one fill-extrusion layer with data-driven height, base and colour, and leaves out the outline of a building that has parts.
5. Redraw the viewer screenshots with City Hall and Jarvus Square in the downtown frame.

## Validation

- [x] `null-island validate` passes, and each of M7 and M8 fires on a world broken that way in `tests/test_rules.py`.
- [x] A test checks that City Hall exists with its parts, lies inside one block, clears the streets, the square and every alignment, that stacked parts agree on base and height, that the tower is the tallest structure in the building set, and that no provisional box touches its block.
- [x] A test checks that `tools/world/city_hall.py` reproduces the committed features.
- [x] `tests/test_frozen_history.py` passes unedited, and the baseline digest pinned in CI is unchanged.
- [x] The schedule zip differs from `main`'s only in `feed_version`.
- [x] The viewer's headless browser test passes, and the downtown screenshot shows City Hall's tower and Jarvus Square.

## Risks / unknowns

- **feed_version.** It hashes every file under `world/`, so the new building gives a new `feed_version` and a new zip digest. The project is pre-release and this is the spec working.
- **Z-fighting.** Stacked parts must not share a face. Rule M8 keeps their heights apart, and parts that touch side by side keep their faces in different planes.
- **Phone frame rate.** A few dozen extruded polygons in a layer the viewer already draws should not change it.

## Notes

- The spec already put buildings in `world/map.geojson`, and the viewer already had a layer for them, so City Hall lives there as an OSM Simple 3D Buildings outline and parts, not in a separate landmarks file.
- Parts: 4 wings at 32 m; 4 corner pavilions at 38 m with two slate roof steps to 49 m; entrance pavilions over 11 m portals at 42 m, with a slate roof to 47 m on three sides; the tower on the north entrance in seven stages to 158 m. 42 parts in all.
- The building takes no label: the City Hall station label sits on its corner, and a second one would repeat it.
- World buildings are drawn solid (opacity 1). At 0.9 the boxes behind showed through the tower.
- The provisional box cap went from 130 m to 75 m so the tower is more than twice any box. The tallest box is now 61 m.
- The schedule zip went from `07945f3e…7578` to `7dc9b7ac…de9b`: only `feed_version` changed (`0be419a59c75` to `3f31f4ae8f67`). The realtime digests held.
- The sketch maps draw no buildings, so they were not redrawn.

## Follow-ups

None.
