---
status: in-progress
depends: [stadium]
specs:
  - specs/world/base-map.md
  - specs/world/validation.md
  - specs/world/streets.md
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

- [ ] `null-island validate` passes, and each of M9 to M13 fires on a world broken that way in `tests/test_rules.py`.
- [ ] A test checks the site's tags and size, that every ring is closed, every part lies inside the library, every campus building lies inside the site, nothing overlaps a road or a surface alignment, and the heights step up to the lantern.
- [ ] A test checks that the main gate faces Northing station within 80 m and that routes 2 and 5 stop within 150 m.
- [ ] A test checks that `world/alignments.geojson`, the schedule's `shapes.txt` and every detour path are byte-identical to `main`'s.
- [ ] A test checks that the street model still has 42 roads, 299 intersections, 560 segments and 48 with a bus, and that no footway is in it.
- [ ] A test checks that `tools/world/university.py` reproduces the committed features, that a second run changes nothing, and that the name and the library's name are set on one line each.
- [ ] The schedule zip differs from `main`'s only in `feed_version`. `tests/test_frozen_history.py` passes unedited.
- [ ] The viewer's headless browser test passes.

## Risks / unknowns

- **feed_version.** It hashes every file under `world/`, so the campus gives a new `feed_version` and a new zip digest. That is the spec working, as it was for the stadium.
- **Undrawn features.** The viewer draws no site outline, footpath, pitch or entrance yet, and no building label.
