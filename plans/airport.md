---
status: done
depends: [stadium, university, stadium-parking, garage-and-yard]
specs:
  - specs/world/base-map.md
  - specs/world/validation.md
  - specs/world/streets.md
  - specs/screens/map-viewer.md
pr: 47
---

# Plan: Grace Hopper International Airport

## Scope

The owner's words: "let's do A" for the site, and "what about Grace Hopper" for the name. Build the island's airport on land reclaimed off the Headway Heights shore, beyond the end of the R1 Headway Line, as Grace Hopper International Airport, code `NIL`. Put on it a runway, taxiways, an apron, a terminal in parts with two piers, gates and a control tower, an access road joined to Shore Road, parking and a new Airport district, and have the viewer draw any airport by its tags.

Out: any change to stations, stops, lines, routes, trips, times, alignments or detour paths. The rail link, express trains, airport buses and late service are their own plans, below.

## Implements

- `specs/world/base-map.md`: the `aerodrome`, `runway`, `taxiway`, `apron` and `boarding-gate` kinds, `aeroway=terminal` on a building, the `demand:passengers_year` and `demand:passengers_day` tags, changing the coastline, the Airports section, the seed text and the named places.
- `specs/world/validation.md`: M4 covers the new kinds, M9, M10, M11 and M13 count an aerodrome as a venue site (M11 lets an airport leave out `nearest_station` until a station is within 800 m), and new rules M18 (runways), M19 (taxiways, aprons and gates) and M20 (water and labels stay where they were when the coastline moves).
- `specs/world/streets.md`: the new counts and the renamed corner.
- `specs/screens/map-viewer.md`: the apron, taxiways, runway markings, gates, label, details and decorative aircraft.

## Approach

1. `tools/world/airport.py` lays the airport out in one frame turned to the runway's 135 degree heading. A unit along the frame is exactly 0.00001 degree of longitude and latitude, so every corner is a 5-decimal coordinate and parts share edges exactly.
2. The script replaces one stretch of Null Island's ring, kept in the script as the shore before reclamation, with the shore of the convex hull of that shore and the platform. The rest of the ring keeps its bytes. The new land is the Airport district.
3. The validator learns the kinds and rules. Existing venue rules are widened to aerodromes rather than copied.
4. The viewer draws aeroways by their tags. Runway markings, gate labels, stand lines and parked aircraft are worked out in the browser.
5. Pictures in 3D, from above and of the whole island, and adjust until the airport reads as one.

## Validation

- [x] `null-island validate` passes, and M18, M19 and M20 and the new clauses of M9 and M11 each fire on a world broken that way in `tests/test_rules.py`.
- [x] `tests/test_airport.py` checks the tags, the runway's length (2,800 m within 5 m) and heading (135 degrees), the 16 gates, the parts inside the terminal's outline, the new land joining the island with no gap or overlap, the districts tiling the island, the shore changed only in its stretch, nothing overlapping a road or an alignment, and the parking.
- [x] The script reproduces the committed features, writes the same bytes twice, and a second run over its own output changes nothing.
- [x] `world/alignments.geojson`, `shapes.txt` and every detour path are byte-identical to `main`'s, checked by digest.
- [x] The street model's counts are 44 roads, 300 intersections and 568 segments (42, 299 and 565 on `main` at 9b57fa6), and T1 to T4 pass.
- [x] The schedule zip differs from `main`'s only in `feed_version`, and `tests/test_frozen_history.py` passes unedited.
- [x] The browser tests find the aeroway layers at the airport, the label with the name and the code and the details card, and hiding the airport's layers changes no pixel outside its site.
- [x] Every test passes.

## Risks / unknowns

- **feed_version.** It hashes every file under `world/`, so the airport gives a new `feed_version`.
- **The corner of Shore Road and Northeast Boulevard.** Airport Way joins it, so the corner's id and the three segments that meet there take new ids. No record named them.

## Notes

- Sites B (out into the Gulf of Origin off Southing) and C (an islet beyond Epsilon Point) were the other options. A won: it is the true end of a rail line, R1 needs only 0.8 km more track, and it keeps clear of the stadium, the university and Eastport. The script keeps only site A.
- The aerodrome's slug is `headway-airport`, not `airport`: `district/airport` would otherwise belong to the site by its slug (M13). The lots are `airport-lot-a` and `-b`, outside the site.
- The kind for gates is `boarding-gate`, since `gate` is a depot's `barrier=gate`.
- No `ele`: the map has no heights of the ground. The runway numbers are true headings: the map has no magnetic variation.
- Naming touches, each one line in the script or the spec: Nanosecond Way (the kerb), Pier A-0 and Pier COBOL, and gates numbered from 0.
- Parked aircraft are drawn by the viewer at gates whose ref ends in 0, 3 or 6: six aircraft. They are decoration, not world features.
- Garage and yard (PR 44) merged first and took M15 to M17. Roads out of downtown (PR 48) merged next and added T8. The airport's rules are M18 to M20, rebased on `main` at 9b57fa6.

## Follow-ups

- [airport-rail-link](airport-rail-link.md), [airport-express](airport-express.md), [airport-buses](airport-buses.md), [airport-late-service](airport-late-service.md).
