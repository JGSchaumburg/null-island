---
status: in-progress
depends: [depot-records]
specs:
  - specs/behaviors/non-revenue.md
  - specs/feeds/gtfs-realtime.md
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

- [ ] Every realtime pin that moves is named with its reason. No other byte changes.
- [ ] A vehicle's id is the same in VehiclePositions and TripUpdates.

## Risks / unknowns

- Every consumer keyed on today's ids sees new ones once.
