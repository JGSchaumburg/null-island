---
status: planned
depends: [viewer-stadium-grounds, university]
specs:
  - specs/screens/map-viewer.md
---

# Plan: the university's grounds in the viewer

## Scope

In: what the campus needs drawn beyond what `viewer-stadium-grounds` gave. That plan draws grounds by their tags, so the campus already gets, with no viewer change: its buildings and the library's parts, its three greens with their names, its `leisure=pitch` with soccer markings close in, and a disc for each of its three `entrance` points. What it does not get:

- the `university` site, so the campus reads as one place from above: a faint tint or a thin outline;
- the 9 `footway` features: thin pale lines under the buildings, from the zoom where buildings appear;
- the university's name: the stadium's label reads only a `leisure=stadium` site. A named `amenity=university` site needs the same, its `short_name` at low zoom and its `name` closer in, with its `demand:students` on hover as a stadium shows its capacity;
- a label for The Legend, the campus's landmark, an exception to "buildings take no label";
- labels for the gates: a gate's label comes from its `ref`, and the campus's gates carry none. A gate with no `ref` could take its `name`, or the generator could give them refs.

Also: `specs/screens/map-viewer.md` and the docstring of `src/null_island/viewer/buildings.py` say the base map has two buildings. It now has 22.

Out: any change to the world, the feeds or traffic. A general rule for building labels beyond the landmarks.

## Implements

- `specs/screens/map-viewer.md`: venue sites and footways, the university's label, The Legend's label, gate labels without a `ref`.

## Approach

1. One fill or line layer for any `amenity=university` site, one line layer for `highway=footway`, filtered by tag, ordered over the parks and under the roads.
2. The venue label reads either site tag. A label point for The Legend, added to the labels source.
3. Screenshots of the campus from above and at the default pitch.

## Validation

- [ ] The headless browser test finds the site, the 9 footways, the university's label, The Legend's label and the three gates' labels drawn at Northing.
- [ ] No footway is drawn as a road: the road layers' feature counts are unchanged.
- [ ] No other layer changes, and the viewer tests pass.

## Risks / unknowns

- **Clutter.** Labels for the university, the library, the quad and Northing station sit within 300 m. The station's label must win a collision.
