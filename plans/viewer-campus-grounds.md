---
status: planned
depends: [viewer-stadium-grounds, university]
specs:
  - specs/screens/map-viewer.md
---

# Plan: the university's grounds in the viewer

## Scope

In: what the campus needs drawn beyond what `viewer-stadium-grounds` gives. That plan draws any `pitch`, any pedestrian area and any `entrance` with its `ref`. The campus also needs:

- the `university` site as a faint tint or a thin outline, so the campus reads as one place from above;
- `footway` features as thin pale dashed lines under the buildings, from the zoom where buildings appear;
- a label for the university, from its `short_name` at low zoom and its `name` closer in;
- a label for The Legend, the campus's landmark, and labels for the main and side gates, which carry no `ref`.

Out: any change to the world, the feeds or traffic. A general rule for building labels beyond the two landmarks.

## Implements

- `specs/screens/map-viewer.md`: the university's grounds, and an exception to "buildings take no label" for The Legend.

## Approach

1. One fill or line layer for the site, one line layer for footways, filtered by kind, ordered under the extrusions and over the parks.
2. Label points for the site and the library, added to the labels source; a gate label from `name` where there is no `ref`.
3. Screenshots of the campus from above and at the default pitch.

## Validation

- [ ] The headless browser test finds the site, the 9 footways, the university's label, The Legend's label and the three gates drawn at Northing.
- [ ] No footway is drawn as a road: the road layers' feature counts are unchanged.
- [ ] No other layer changes, and the viewer tests pass.

## Risks / unknowns

- **Clutter.** Labels for the university, the library, the quad and the station all sit within 300 m. The station's label must win a collision.
