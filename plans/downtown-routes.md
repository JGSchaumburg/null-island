---
status: in-progress
depends: [street-model]
specs:
  - specs/world/transit-network.md
  - specs/world/service.md
  - specs/world/streets.md
  - specs/behaviors/traffic.md
  - specs/behaviors/determinism.md
---

# Plan: more bus routes across downtown

## Scope

Add routes 9, 10 and 11 on the downtown grid, beside route 7, so that traffic on the streets has more than one downtown route to compare: a corridor two routes share in one direction, crossings where riders change at a stop, and streets route 7 does not use ([downtown bus routes](../specs/world/transit-network.md#downtown-bus-routes)).

Out: any new road, any change to route 7 or the other existing routes, any disruption record, any viewer code.

## Implements

- `specs/world/transit-network.md`: the downtown bus routes and the network counts.
- `specs/world/service.md`: the headways of routes 9, 10 and 11 and their layover rule.
- `specs/world/streets.md`: the streets today, with the new routes' segments and the segments routes share.
- `specs/behaviors/traffic.md`: four routes on the grid for the test it enables.
- `specs/behaviors/determinism.md`: a deliberate change to past bytes under the world-building phase.

## Approach

1. Choose the streets. North 2nd Street east to west and East 2nd Avenue north to south, two blocks off the subway's streets. Route 11 joins route 7 on South 4th Street and meets route 10 one block from Zero Market. Termini mid-block beside stations. No stop on a detour path.
2. Fit each route's headway to its running time, so that every layover is 3 to 5 minutes in every period.
3. Records through hand-written TOML put in canonical form by `gitsheets check --fix`, alignments through `null_island.geojson`.
4. Prove the change additive against `main`: schedule rows and realtime entities of the old routes unchanged.
5. Move the realtime pins the new vehicles reach, in one commit, naming each.

## Validation

- [ ] `null-island validate` passes, rules T1 to T4 included.
- [ ] Tests check the new routes: shapes on roads, stops on shapes in order, headways, layovers of 180 to 300 s in every period, the transfers at the crossing stops, the shared corridor, no new stop on a detour path.
- [ ] Tests check the change is additive: every schedule row of the old routes, and every realtime entity of the old routes at two moments in all three feeds under both named profiles, is the same as before.
- [ ] Every moved pin is named in the pull request with its reason, and no pin is loosened or removed.
- [ ] The existing disruption tests pass unedited.
- [ ] The GTFS validator gate passes.
- [ ] The viewer shows the new routes in its legend and on the map from data alone, and its browser test passes.

## Risks / unknowns

- **Running times will change.** The layovers are fitted to 20 km/h. When the typical day of traffic rewrites bus times, the fit breaks and the headways need another look.
- **The block rule.** It reuses the bus that arrived first, so a route whose headway grows after a peak keeps its peak buses circulating with long layovers. The new routes avoid it by keeping one headway all day.
