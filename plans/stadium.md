---
status: done
depends: [city-hall-landmark, named-places]
specs:
  - specs/world/base-map.md
  - specs/world/validation.md
pr: 37
---

# Plan: a stadium for event days

## Scope

Put a large sports stadium in the base map, placed and tagged so that event days can be modelled later: a surge of riders before and after a game, crowding at the nearest station, extra service, street closures with bus detours, and alerts. The stadium is Nil-Nil Stadium, on open land in Eastport beside Easting station.

Out: any event modelling, any change to stops, routes, trips, times or alignments, and any change to the viewer. The viewer draws the stadium's building parts already. Drawing the pitch, the plaza and the gates is viewer work for another plan.

## Implements

- `specs/world/base-map.md`: the `stadium`, `pitch`, `plaza` and `entrance` kinds, the `nearest_station` property, the Stadiums section, the named places row, the seed text and counts, and the open question on how buildings enter the map.
- `specs/world/validation.md`: M4 covers the new kinds; new rules M9 (a stadium site holds one stadium building and a pitch, has a capacity, and keeps off roads and surface alignments), M10 (entrances lie on a building's outline, a stadium has at least four) and M11 (`nearest_station` names the nearest station, within 800 m).

## Approach

1. Choose the site. Downtown blocks are 200 m, and only route 7 runs among them, so a downtown site has one bus route. The corner of Equator Street East and Radius Road has open land, Easting station, and three bus routes: route 1 on Radius Road, routes 4 and 5 on Equator Street East. The stadium fits there with no street removed.
2. A small committed script, `tools/world/stadium.py`, writes the site, the building and its parts, the pitch, the plaza and four gates into `world/map.geojson` in canonical form, as `tools/world/city_hall.py` does for City Hall.
3. The bowl is a superellipse ring, its long side along Equator Street East. Three tiers step up and out from the open centre. A roof floats over each stand. Each corner holds a gate building that stands out from the bowl, with an entrance on its face. The north stand, along Equator Street East, is the main stand and stands a little taller.
4. The validator learns the new kinds and rules M9 to M11.
5. Look at the stadium in the viewer from above, at the default pitch and in the context of downtown, and adjust until it reads as a stadium.

## Validation

- [x] `null-island validate` passes, and each of M9, M10 and M11 fires on a world broken that way in `tests/test_rules.py`.
- [x] A test checks the stadium's tags and capacity, that the site is 250 to 350 m across in Eastport, that the bowl is a ring around an open centre that holds the pitch, that every part is a closed ring inside the outline, that the tiers step up to a roof of 30 to 55 m, that the gates stand on the outline with gate A nearest Easting, that the site clears every road, surface alignment, station and stop by 10 m, that it sits beside the streets of routes 1, 4 and 5, and that no provisional box stands on it.
- [x] A test checks that `world/alignments.geojson` and the schedule's `shapes.txt` are byte-identical to `main`'s.
- [x] A test checks that `tools/world/stadium.py` reproduces the committed features and that the name is set on one line.
- [x] The schedule zip differs from `main`'s only in `feed_version`.
- [x] `tests/test_frozen_history.py` passes unedited, and the baseline digest pinned in CI is unchanged.
- [x] The viewer's headless browser test passes.

## Risks / unknowns

- **feed_version.** It hashes every file under `world/`, so the stadium gives a new `feed_version` and a new zip digest. The project is pre-release and this is the spec working.
- **Undrawn features.** The viewer draws buildings and parts, not pitches, plazas or entrances, so from above the open centre shows the district's colour. The bowl still reads as a stadium.
- **Rounding.** Curves rounded to 5 decimals could make neighbouring parts overlap. Every curve is sampled at whole degrees of one parameter, and every part's ends pass through the same ring points, so neighbours share corners exactly.

## Notes

- The site is the convex hull of the bowl's outer curve 33 m out and a forecourt corner by Easting station. It clears Equator Street East by 11 m and Radius Road by 14 m.
- The bowl is 267 m by 229 m. The pitch is 105 m by 69 m. Tiers: lower 12 m, middle 24 m, upper 36 m (40 m on the main stand), roofs 40 to 46 m (44 to 50 m on the main stand), gates 14 m. 20 parts in all.
- Capacity is 32,000, a mid-size ground for a city with two subway lines, two rail lines and eight bus routes.
- Gate A, the northwest gate, is 110 m from Easting station and 72 m from the Easting Station bus stop of routes 1, 4 and 5.
- To rename the stadium, change `NAME` in `tools/world/stadium.py` and run the script. Ids do not change.
- After rebasing on `main` at `c63afc7`, the schedule zip went from `317e99d4…6f16` to `7b401488…3568`: only `feed_version` changed (`adbb476d6f31` to `23883a3ed3d7`). The realtime digests held.
- `specs/screens/map-viewer.md` and the provisional building generator's docstring still say the base map has one building. They are viewer files, changed in parallel by other work, so they are left for the viewer's next plan.

## Follow-ups

Ideas the site makes possible, not plans:

- **Surge demand.** A crowd of up to 32,000 arriving over the two hours before a game and leaving in the 45 minutes after it, boarding at Easting and at the Easting Station and Equator Street East bus stops.
- **Extra service.** Event trains on the Cerulean Line turning at Easting, and extra or extended trips on routes 1, 4 and 5.
- **Closures and detours.** Closing Equator Street East beside the stadium before and after a game, with routes 4 and 5 detoured, and a Radius Road closure that detours route 1.
- **Alerts.** Event-day alerts on the routes and stations near the stadium.
- **Drawing it.** The viewer could draw the pitch, the plaza and the gates, and label the stadium.
