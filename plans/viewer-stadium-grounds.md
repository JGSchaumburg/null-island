---
status: done
depends: [stadium]
specs:
  - specs/screens/map-viewer.md
pr: 42
---

# Plan: the stadium's pitch, plaza and gates in the viewer

## Scope

In: the viewer draws the stadium's `pitch` and `plaza` as flat fills under the building and its `entrance` points as small marks with their gate letters ([map](../specs/screens/map-viewer.md#map)). They are in `world/map.geojson` already and not drawn. Amended: the stadium's name is a label, with its capacity on hover, and every layer is chosen by tag, not by the stadium's id, so a second venue needs no viewer change.

Out: any change to the world, the feeds, the service or traffic. Independent of the traffic plans.

## Implements

- `specs/screens/map-viewer.md`: a venue's grounds, the stadium label and its details.

## Approach

1. Fill layers for any `leisure=pitch`, any `highway=pedestrian` area and the open centre of any `building=stadium` outline, under the roads. A line layer for a soccer pitch's markings, worked out in the browser from its four corners, from zoom 16.5.
2. A disc layer for any `entrance`, over the buildings, and a label layer for its `ref` from zoom 16.5.
3. The site's name as a label from zoom 13, and its capacity on hover or tap.
4. Pictures of the stadium from above, at the default pitch and in the context of downtown.

## Validation

- [x] The headless browser test finds the pitch, the plaza, the bowl floor, the markings and the four gates drawn at the stadium, with `A` to `D`, and the name and capacity from the served data.
- [x] Gate labels show only from zoom 16.5, markings only from 16.5, and the stadium's name from zoom 13, beside Easting's label.
- [x] The layer order test: grounds under the roads, vehicles under the buildings, entrances and labels over them.
- [x] Hiding the grounds layers changes no pixel outside the stadium site.
- [x] Every viewer test passes, and the frame time does not change.

## Risks / unknowns

- **Order.** A fill drawn over the road casing would hide the street edge. The plaza never overlaps a road (M9), so order among fills is enough.

## Notes

- The map endpoint was never the limit. `/world/map.geojson` serves `world/map.geojson` byte for byte, pitch, plaza, site and gates included. A mock-up made before the validator knew the `stadium`, `pitch`, `plaza` and `entrance` kinds failed rule F2 at startup, and the service refuses to start on a world with problems. That was fixed with the stadium plan. Nothing in the service changes here.
- The markings are worked out in the browser from the pitch's four corners and drawn from zoom 16.5. At 16 the pitch is about 45 pixels long and the lines blur into the fill.
- The open centre of the bowl is filled a darker green, from the hole of the `building=stadium` outline, so the turf runs from the pitch to the stands.
- Gate discs and labels are drawn over the buildings. Under them, a gate's wall hides its entrance from most angles.
- The stadium's label takes the centre first and moves beside the venue when Easting's label is in the way, as at zoom 13.6 over downtown and Eastport.
- The median frame time in the motion test is 33 or 50 ms both before and after on this machine (software WebGL, three runs each).
- `docs/images/viewer-island.png` is redrawn: the stadium's plaza and pitch show at that zoom. `viewer-downtown.png` does not reach the stadium and is unchanged.
