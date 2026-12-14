---
status: done
depends: [street-model]
specs:
  - specs/world/transit-network.md
  - specs/world/service.md
  - specs/world/streets.md
  - specs/behaviors/traffic.md
  - specs/behaviors/determinism.md
pr: 45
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

- [x] `null-island validate` passes, rules T1 to T4 included.
- [x] Tests check the new routes: shapes on roads, stops on shapes in order, headways, layovers of 180 to 300 s in every period, the transfers at the crossing stops, the shared corridor, no new stop on a detour path.
- [x] Tests check the change is additive: every schedule row of the old routes, and every realtime entity of the old routes at two moments in all three feeds under both named profiles, is the same as before.
- [x] Every moved pin is named in the pull request with its reason, and no pin is loosened or removed.
- [x] The existing disruption tests pass unedited.
- [x] The GTFS validator gate passes.
- [x] The viewer shows the new routes in its legend and on the map from data alone, and its browser test passes.

## Risks / unknowns

- **Running times will change.** The layovers are fitted to 20 km/h. When the typical day of traffic rewrites bus times, the fit breaks and the headways need another look.
- **The block rule.** It reuses the bus that arrived first, so a route whose headway grows after a peak keeps its peak buses circulating with long layovers. The new routes avoid it by keeping one headway all day.

## Notes

- Routes: 9 Crosstown (`#e8a317`), 7 stops, 3,798 m, 784 s one way, every 6 minutes, 296 s layover, 6 buses. 10 East Second Avenue (`#3a9e48`), 8 stops, 2,849 m, 633 s, every 15 minutes, 267 s, 2 buses. 11 Zero Market Connector (`#00acc1`), 7 stops, 3,049 m, 649 s, every 15 minutes, 251 s, 2 buses. Route 11 was indigo at first. Beside the Cerulean Line's blue it read as the same line, so it is cyan.
- One headway all day. A first try gave route 9 headways of 6, 9 and 18 minutes by period. The block rule kept the six peak buses in rotation after the peak, so route 9 laid over 14 minutes at midday and 41 at night. Route 7 has the same property today: 488 s in its peaks, where its loop just misses 24 minutes, and up to 53 minutes after them.
- Vehicles in service at 2027-03-01T08:00Z under `baseline`: 77 before, 87 after.
- The additive proof by hand covered seven moments under both named profiles (3,065 old entities, all byte-identical). The test keeps two.
- Pins: every VehiclePositions and TripUpdates digest moved, 12 frozen and 28 forecast, and the CI baseline digest with them. Every Alerts digest held.
- The GTFS validator 9.0.1 in CI: `point_near_origin` ERROR 338 times, allowed (163 stops and 175 shape points), and `service_extends_far_in_the_future` INFO 2. Nothing else. Docker and Java were not available locally.
- The stadium's and the 4th Street cleanup's tests pinned the whole alignments file. With routes 9, 10 and 11 set aside the file and `shapes.txt` give the same digests, which is what those tests now check.
- `factor_stats.py` on 2027-03-01 under `dwell-scatter`: bus 21,020 stop events, mean 37 s, 95th percentile 110 s, worst 215 s, 79% on time. The short new trips pull the bus mean down from 44 s.
- No road joins the grid to Radius Road: 850 m gaps on each axis and 187 m at the northeast corner to Northeast Boulevard.

## Follow-ups

- Deferred to [`downtown-traffic`](downtown-traffic.md): when bus times are rewritten from the typical day, refit the headways of routes 9, 10 and 11 so their layovers stay 3 to 5 minutes.
- [`viewer-shared-corridors`](viewer-shared-corridors.md): draw the lines of routes that share a street side by side, so route 11 shows on South 4th Street.

Ideas, not plans:

- **Timed transfers.** Meet routes 9 and 10 at East 2nd Avenue & North 2nd Street, and routes 10 and 11 at Zero Market, with arrivals a minute or two before the other route's departure, and the rail at Zero Market.
- **A road from the grid to Radius Road.** Meridian Avenue or Equator Street carried on 850 m to Radius Road, or North 8th Street joined to Northeast Boulevard, would let a downtown route reach the stations on Radius Road.
- **A university shuttle.** Once the campus is on the map, a route from it to Eichler or Compass Row.
- **A block rule that parks surplus buses**, so a route can run more often in the peaks without long layovers after them.
