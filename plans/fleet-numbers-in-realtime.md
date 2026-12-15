---
status: done
depends: [depot-records]
specs:
  - specs/behaviors/non-revenue.md
  - specs/feeds/gtfs-realtime.md
pr: 58
---

# Plan: fleet numbers as vehicle ids

## Scope

In: real fleet numbers, as the owner decided on 2026-12-14 (decision 5 in `specs/behaviors/non-revenue.md`): `vehicle.id` the unit id and `label` its number in VehiclePositions and TripUpdates, for vehicles in service and, with the non-revenue flag, for deadheading ones.

Out: the ops export ([tods-export](tods-export.md)).

## Implements

- `specs/feeds/gtfs-realtime.md`: vehicles in service.
- `specs/behaviors/non-revenue.md`: the fleet.

## Approach

1. Read each block's unit for its date from `null_island.fleet`.
2. Move every realtime pin once, deliberately, in this plan's pull request, named there with its reason, under the world-building phase. No earlier plan moves them.

## Validation

- [x] Every realtime pin that moves is named with its reason. No other byte changes.
- [x] A vehicle's id is the same in VehiclePositions and TripUpdates.

## Risks / unknowns

- Every consumer keyed on today's ids sees new ones once.

## Notes

- Built in PR #58. `Model.unit(block, date)` reads the block's unit from `null_island.fleet` for its service date, a few dates cached. `vehicle.id` is the unit, `label` the fleet number, and the VehiclePositions entity id the unit, so entities sort by unit id. No new rule: 79.
- Decided in the spec: a block keeps its unit all day, through a mid-day pull-in, and a block that runs past midnight keeps the unit of the date it started. On Monday 2027-03-01 `route/bus-5/weekday/1` is `bus/1026` from its 04:54 pull-out, through five pull-ins and pull-outs, to its 24:47 pull-in.
- The fleet refuses a date whose blocks outnumber a depot's units (`fleet.TooFewUnits`). With more than one service on a date, a depot's blocks share one order, so no unit works two blocks. Neither happens in today's world.
- 46 pins moved in one commit: every VehiclePositions and TripUpdates pin and the six non-revenue pins. The 12 Alerts pins held. Each old feed, relabelled by the fleet and sorted again by entity id, is byte for byte the new one.
- Found while building and added to the spec: a change to a depot's blocks, such as a new route, deals its units out again. The downtown routes test now compares the old routes' entities by trip, without the unit.
- The rule that every realtime id is in the schedule now names trip, route and stop ids. A vehicle id is a unit.
- The viewer needed no change. Its card's heading is the fleet number, `1018`, and it says `vehicle bus/1018`. Tests that named a block as a vehicle name its unit.
- Measured at a weekday 08:00 peak in process, median of 20 warm requests: realistic VehiclePositions 261 ms before and 244 ms after, TripUpdates 286 and 265 ms, at load 5.5 and 9 to 13 on 8 cores.

## Follow-ups

- `viewer-deadheads` can tell a bus from a train for a vehicle with no trip by the id's mode, `bus/`, `rail/` or `subway/`.
