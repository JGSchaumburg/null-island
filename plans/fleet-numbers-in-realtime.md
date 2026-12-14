---
status: planned
depends: [depot-records]
specs:
  - specs/behaviors/non-revenue.md
  - specs/feeds/gtfs-realtime.md
awaits:
  - "the owner's decision 5 in specs/behaviors/non-revenue.md: fleet numbers replace block ids as vehicle.id, or sit in label only"
---

# Plan: fleet numbers as vehicle ids

## Scope

In: `vehicle.id` the unit id and `label` its number in VehiclePositions and TripUpdates, as decision 5 recommends, or the alternative the owner picks.

Out: the ops export ([tods-export](tods-export.md)).

## Implements

- `specs/feeds/gtfs-realtime.md`: vehicles in service.
- `specs/behaviors/non-revenue.md`: the fleet.

## Approach

1. Read each block's unit for its date from `null_island.fleet`.
2. Update every pin it moves, named in the pull request, under the world-building phase.

## Validation

- [ ] Every realtime pin that moves is named with its reason. No other byte changes.
- [ ] A vehicle's id is the same in VehiclePositions and TripUpdates.

## Risks / unknowns

- Every consumer keyed on today's ids sees new ones once.
