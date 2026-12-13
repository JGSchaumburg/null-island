---
status: done
depends: [stadium, temporary-stops]
specs:
  - specs/world/streets.md
  - specs/world/base-map.md
  - specs/world/validation.md
  - specs/world/transit-network.md
  - specs/behaviors/disruption.md
  - specs/behaviors/traffic.md
  - specs/api/endpoints.md
pr: 40
---

# Plan: streets as segments and intersections

## Scope

The first plan of the accepted traffic design ([traffic](../specs/behaviors/traffic.md#what-is-built)). It gives the base map's roads a street model and changes no feed.

In:

- The ring overlap removed ([decision 6](../specs/behaviors/traffic.md#decisions)): the four `secondary` ring features are deleted, and `grid-x+4`, `grid-x-4`, `grid-y+4` and `grid-y-4` are `secondary` end to end.
- `null_island.streets`: segments and intersections derived from `world/map.geojson`, with the ids of [streets.md](../specs/world/streets.md), and every bus route pattern and detour path matched to them.
- Rules T1 to T4 and D16.
- `/world/streets.geojson` and `null-island streets`.

Out:

- Speeds, signals, slowdowns and waits: [traffic-records](traffic-records.md).
- Any change to a schedule time or a realtime output. Only `feed_version` changes, because `world/map.geojson` changes.

## Implements

- `specs/world/streets.md`: what a street is, intersections, segments, derived ids, matching a path, the published file and the command.
- `specs/world/base-map.md`: 42 roads, one feature per stretch of street, the 4th streets `secondary`.
- `specs/world/validation.md` and `specs/behaviors/disruption.md`: T1 to T4 and D16.
- `specs/world/transit-network.md`: bus alignments on streets, bus stops near a road.
- `specs/api/endpoints.md`: `/world/streets.geojson`.
- `specs/behaviors/traffic.md`: the accepted design, which the later plans build.

## Approach

1. Promote the accepted proposal into the specs, and leave the proposal as a pointer.
2. Write the plans of the design as one batch, to be worked through next.
3. Record the schedule zip, the provisional buildings and, for every bus alignment edge and detour path edge, the roads it lies along, before the cleanup. Delete the four ring features and set the four 4th streets to `secondary` with `null_island.geojson`. Record the same after it and compare.
4. Write `streets.py` with plane geometry only (no shapely), so ids and order come from exact float operations in a fixed order. Intersections: pairwise meetings within 1 m, joined where they share a road and lie within 1 m. Segments: each road cut at its intersections, closed roads cut around the loop. Matching: each path edge to the one road that holds it within 2 m, by an exact test of the edge against each road edge's 2 m capsule, then its runs and crossings in path order.
5. Rules T1 to T4 and D16 in `validate.py`, with a rule-break test each.
6. The service serves the model as `/world/streets.geojson`. The command prints counts and a route's runs and crossings.

## Validation

- [x] `null-island validate` passes, and each of T1, T2, T3, T4 and D16 fires on a world broken that way in `tests/test_rules.py`. T1 fires on the world as it was before the cleanup.
- [x] The street model has 42 roads, 299 intersections (289 on the grid: 225 four-way, 60 T, 4 corners), 560 segments (544 on the grid), 48 segments with a scheduled bus, route 7 with 32 segments and 31 mid-trip intersections, route 2 with 3 segments and 2 mid-trip intersections, and every detour path matched.
- [x] The same world gives the same ids in the same order, and adding a building or moving a stop renumbers nothing.
- [x] Route 7's and route 2's segment lists are pinned in a test, in both directions for route 2.
- [x] Before and after the cleanup, every bus alignment edge and every detour path edge lies along a road of the same name, and after it along exactly one road.
- [x] The schedule zip differs from `main`'s only in `feed_version`, the provisional buildings are byte-identical, and `tests/test_frozen_history.py` passes unedited.
- [x] The viewer still draws the four 4th streets, now as `secondary`, with their names, checked in the headless browser.
- [x] `/world/streets.geojson` is served in canonical form with and without the profile prefix, and the image check calls it.
- [x] The whole suite, the links check, `specops next` and `dag` pass.

## Risks / unknowns

- **feed_version.** It hashes every file under `world/`, so the cleanup gives a new `feed_version`. Nothing else in the zip may change.
- **Viewer styling.** The outer parts of the 4th streets now draw as `secondary`, a little wider and cased from zoom 11. That is the point of the change, and it is visible.
- **Validation time.** T3 and D16 test every edge against every road. The exact capsule test keeps it fast.

## Notes

- The counts match the proposal's exactly. It measured with the four ring features set aside, and the cleanup removed exactly that duplicate pavement. The stadium added no road. The two detour paths add 18 segments that carry no scheduled bus.
- After the cleanup the intersections are 225 residential with residential, 60 residential with secondary, 4 secondary corners and 10 primary. 65 segments are `secondary`.
- `feed_version` went from `23883a3ed3d7` to `3286383910bd`. Every other file in the zip, every realtime pin and the provisional buildings held.
- In the viewer, before the cleanup each 4th street was drawn twice inside the ring (secondary over residential) and residential outside it. After, once, `secondary`, end to end. All four names are labelled before and after, though a line label's place moved in one view.
- The proposal's D9 and D10 are D17 and D18. D16 (a detour path within 2 m of a road) is new, so that every detour path can be matched. T5 to T7, D17 and D18 check sheets that do not exist yet and are left to `traffic-records`.
- T4 follows from T3 and N4, and a failure of D11 implies one of D16, so their breaks in `tests/test_rules.py` name the implied rule as well.
- The test detour of `tests/test_detours.py` added a road over Meridian Avenue South and Shore Road. T1 refuses that, so it now covers only the leg no road covers.
- `/world/streets.geojson` is built here, as the proposal's plan list placed it.
- The `traffic` rule factor joins `realistic` in `downtown-traffic`, not in `traffic-motion` as the proposal listed, so the dated entry, the first real typical day and the timetable change land together, after the feeds can show a held bus. `traffic-records` lands a neutral typical day (20 km/h everywhere, no signals), so T5 holds and nothing moves until then.

## Follow-ups

- Deferred to [`traffic-records`](traffic-records.md): T5 to T7, D17 and D18, already in its scope.
