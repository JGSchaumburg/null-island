---
status: in-progress
depends: [more-depots, street-model]
specs:
  - specs/world/streets.md
  - specs/world/base-map.md
  - specs/world/validation.md
  - specs/behaviors/traffic.md
  - specs/screens/map-viewer.md
---

# Plan: the downtown grid carried out to the ring, with four squares

## Scope

In: the owner's choice of 2026-12-14, after "it's kind of weird just having that floating exact square of a downtown": the downtown grid filled out to Radius Road on the same 200 m lines, with four new squares. A committed script, `tools/world/grid.py`, carries every grid street out to the ring, adds the 9th to 11th streets, stops streets at parks, Bearing Yard and Farebox Lane station, applies a stub rule and places Graticule Park, Scale Bar Square, Isoline Square and Compass Green. A second script, `tools/world/level_crossings.py`, maps every place a road crosses a surface rail line at grade as a `level-crossing` point tagged `railway=level_crossing`, which settles streets open question 4. Rules T9 (level crossings) and T10 (the stub rule). The viewer's placeholder buildings fill the new blocks inside the ring.

Out: any route, stop, trip, time, alignment or shape change, and any realtime byte. No street-speed or signal record. The viewer does not draw level crossings yet. Datum Park's old oddity, South 8th Street through it and East 1st and 2nd Avenues ending inside it, is left as it was and noted. Moving it is a change to the old grid's streets and to main's counts, not part of filling the band.

## Implements

- `specs/world/streets.md`: the grid to the ring, the stub rule, level crossings and the streets today; open question 4 settled.
- `specs/world/base-map.md`: the `level-crossing` kind, the seed's grid, the four squares as named places.
- `specs/world/validation.md`: T9 and T10.
- `specs/behaviors/traffic.md`: the district rule for areas holds for the new midpoints and points.
- `specs/screens/map-viewer.md`: placeholder buildings fill the lattice out to Radius Road and keep off yards, tracks, venue sites, lots and surface rail stations.

## Approach

1. Specs first: the rules for the band, the stub rule, level crossings and the squares, in neutral words.
2. `tools/world/grid.py` starts from the map with its own work taken off (`without`), so a rerun after a rebase writes the same bytes. Each grid line is clipped to the ring. A line becomes a street only where it lies more than 100 m inside the ring. Obstacles cut it into stretches. The stub rule trims the shortest stub first until none is left. Old streets keep their features and gain points at their ends.
3. `tools/world/level_crossings.py` derives every crossing from the roads and the rail alignments, so it is rerun after any road change.
4. T9 and T10 in the validator, each shown to fire in `tests/test_rules.py`.
5. Tests measure the change against the map with both scripts' work taken off, so the counts are main's plus these, whatever another change adds.
6. The placeholder generator extends its lattice to cover the ring and clips to it.
7. Measure the viewer's load and idle before and after, take pictures, redraw the committed screenshots last.

## Validation

- [ ] `null-island validate` passes, with T9 and T10 each firing on a world broken that way.
- [ ] Tests check the new and lengthened streets, their lines, names and classes, that every band street lies inside the ring, the 12th lines left out, the stub rule, the corners, the yard and Farebox Lane clearances, and that nothing new enters Datum Park.
- [ ] Tests check the four squares' tags, size, place and clearances, and that the street between each square's blocks ends at the cross streets.
- [ ] Tests check the 32 level crossings: two new on West 7th and West 8th Avenues, 30 where main's roads already crossed, none at Origin Terminal.
- [ ] The street model is main's plus 24 roads, 218 intersections and 414 segments. Only route 1's runs change: the same ring cut at 56 more corners, its length and direction unchanged.
- [ ] Every new segment takes its class's typical speed, and every midpoint and point lies more than 1 m inside one district.
- [ ] Alignments and `shapes.txt` are byte-identical to main's. The schedule changes only in `feed_info.txt`, and realtime feeds are byte-identical at the moments tested. `tests/test_frozen_history.py` passes unedited.
- [ ] Placeholder buildings fill the band inside the ring and keep off roads, tracks, yards, parks, water and surface rail stations, the same twice.
- [ ] Both scripts reproduce the committed map, twice the same, and their `--check` passes.
- [ ] The viewer's headless browser test shows the new streets, squares and buildings, and the default and ring-edge views reach idle.
- [ ] `specops next` and `specops dag` are valid.

## Risks / unknowns

- **Viewer performance.** The placeholder buildings grow by about two thirds. Load and idle are measured before and after.
- **Route 1 on the ring.** It now crosses 56 more intersections. Traffic is neutral today, so nothing moves. A later signals record on the ring would make it wait at them.
