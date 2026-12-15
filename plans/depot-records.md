---
status: in-progress
depends: [more-depots]
specs:
  - specs/behaviors/non-revenue.md
  - specs/world/transit-network.md
  - specs/world/validation.md
  - specs/behaviors/determinism.md
---

# Plan: depot records and the fleet

## Scope

In: the `depots` sheet (`.gitsheets/depots.toml`, records under `world/transit/depots/`) with `serves`, `report_s`, `sign_off_s` and `first_unit`. The fleet size of each depot from its peak blocks. Units numbered from `first_unit`. The daily keyed assignment of units to blocks. The rules that every route and line has one depot that reaches both its terminals, that capacity holds the fleet, and that no unit works two blocks at once.

Out: paths and times ([bus-deadhead-paths](bus-deadhead-paths.md), [rail-yard-leads](rail-yard-leads.md)).

## Implements

- `specs/behaviors/non-revenue.md`: depots, the fleet.
- `specs/world/transit-network.md`: the `depots` sheet.
- `specs/behaviors/determinism.md`: the `null-island/fleet/v1` key.

## Approach

1. Sheet config and records, one bulk gitsheets write.
2. `null_island.fleet`: fleet sizes and the assignment, with test vectors in the spec.
3. Validator rules for coverage, capacity and overlap.

## Validation

- [ ] Fleet sizes match the spec's table. The assignment is the same for every profile and seed, and any date computes alone.
- [ ] Test vectors for the fleet key in the spec and in tests.
- [ ] Each new rule fires on a broken world.
- [ ] No feed byte changes but `feed_version`.

## Risks / unknowns

- Waypoint Garage serves the downtown routes since the roads of `more-depots`: peak 59, fleet 71. Antipode Yard serves both subway lines: peak 20, fleet 24. The fleet follows from the blocks, so no number is written by hand.
