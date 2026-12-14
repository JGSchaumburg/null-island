---
status: done
depends: [stadium]
specs:
  - specs/world/base-map.md
  - specs/world/validation.md
  - specs/world/streets.md
pr: 43
---

# Plan: a university at Northing

## Scope

Put a university in the base map, placed and tagged so that term-time demand can be modelled later: students and staff arriving each weekday of term, a subway terminus at the gate, a shuttle and extra trips. The university is the University of Origin and Destination (UOD), at Northing, west of Meridian Avenue North, facing Northing station. Its library is The Legend.

Out: any change to stops, routes, trips, times, roads or alignments, any demand modelling, and any change to the viewer. The viewer draws the campus's buildings, parts and greens already. The site outline, the footpaths and labels for the library and the gates are viewer work for plan `viewer-campus-grounds`.

## Implements

- `specs/world/base-map.md`: the `university` and `footway` kinds, the `demand:` keys, venue sites, the Universities section, the named places rows, the seed text and counts, and the open question on how buildings enter the map.
- `specs/world/validation.md`: M4 covers the new kinds. M9, M10 and M11 are generalised from stadiums to venue sites and keep their ids. New rules M12 (a footway is not a street) and M13 (a venue's features lie inside its site).
- `specs/world/streets.md`: a footway is not a street, and the street model's counts hold.

## Approach

1. Choose the site. The owner chose site B of three: Northing, a quiet district with a subway terminus at the gate, on the opposite side of the island from the stadium. Nothing stands there today, and no road or shape moves.
2. A small committed script, `tools/world/university.py`, writes the site, 20 buildings, the library's 9 parts, 3 greens, the pitch, 9 footways and 3 gates into `world/map.geojson`, as `tools/world/stadium.py` does for the stadium. Every feature's slug begins with `northing-university`, so a run replaces them all.
3. The validator learns the new kinds and rules.
4. Look at the campus in the viewer from the main gate, from above and in the context of the whole island.

## Validation

- [x] `null-island validate` passes, and each of M9 to M13 fires on a world broken that way in `tests/test_rules.py`.
- [x] A test checks the site's tags and size, that every ring is closed, every part lies inside the library, every campus building lies inside the site, nothing overlaps a road or a surface alignment, and the heights step up to the lantern.
- [x] A test checks that the main gate faces Northing station within 80 m and that routes 2 and 5 stop within 150 m.
- [x] A test checks that `world/alignments.geojson`, the schedule's `shapes.txt` and every detour path are byte-identical to `main`'s.
- [x] A test checks that the street model still has 42 roads, 299 intersections, 560 segments and 48 with a bus, and that no footway is in it.
- [x] A test checks that `tools/world/university.py` reproduces the committed features, that a second run changes nothing, and that the name and the library's name are set on one line each.
- [x] The schedule zip differs from `main`'s only in `feed_version`. `tests/test_frozen_history.py` passes unedited.
- [x] The viewer's headless browser test passes.

## Risks / unknowns

- **feed_version.** It hashes every file under `world/`, so the campus gives a new `feed_version` and a new zip digest. That is the spec working, as it was for the stadium.
- **Undrawn features.** The viewer draws no site outline, footpath, pitch or entrance yet, and no building label.

## Notes

- Site B of three. The other two were six downtown blocks between West 4th and West 7th Avenue, and Epsilon Isle by the north shore. The generator keeps only site B: the others live in the owner's options work, not here.
- The site is 32.3 ha, 620 m by 690 m before rounding, and clears Meridian Avenue North by 55 m. Polaris Park lies behind it and does not touch it.
- The main gate is 54 m from Northing station. Routes 2 and 5 stop 113 m away at Northing Station. The side gate is 511 m from Almanac.
- 46 features: the site, 20 buildings (11 `university`, 5 `dormitory`, 1 `library`, 1 `sports_centre`, 2 `gatehouse`), the library's 9 parts, 3 greens, 1 pitch, 9 footways and 3 entrances. No provisional building stood on the site, since it lies outside the downtown grid.
- M11 now measures from a venue's main entrances, not from a stadium's building. Gate A is 110 m from Easting, so the stadium still passes.
- After rebasing on `main` at `84ce6f5`, the schedule zip differs only in `feed_info.txt`'s `feed_version`, `bad61b93a4e2` to `faa7691c6912`. No realtime pin moved.
- `viewer-stadium-grounds` merged first. It draws any pitch and any entrance by tag, so the campus's pitch and gate discs draw with no viewer change. `viewer-campus-grounds` was narrowed to the rest.
- `docs/images/viewer-island.png` is redrawn: the campus shows at Northing. `viewer-downtown.png` does not reach it and is unchanged.
- The stadium grounds' browser test took every pitch and entrance in the world to be the stadium's. It now takes the stadium's own by its slug, since the camera at the stadium does not reach the campus.
