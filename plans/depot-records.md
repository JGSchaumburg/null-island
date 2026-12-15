---
status: done
depends: [more-depots]
specs:
  - specs/behaviors/non-revenue.md
  - specs/world/transit-network.md
  - specs/world/validation.md
  - specs/behaviors/determinism.md
pr: 51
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

- [x] Fleet sizes match the spec's table. The assignment is the same for every profile and seed, and any date computes alone.
- [x] Test vectors for the fleet key in the spec and in tests.
- [x] Each new rule fires on a broken world.
- [x] No feed byte changes but `feed_version`.

## Risks / unknowns

- Waypoint Garage serves the downtown routes since the roads of `more-depots`: peak 59, fleet 71. Antipode Yard serves both subway lines: peak 20, fleet 24. The fleet follows from the blocks, so no number is written by hand.

## Notes

- Built in PR #51. Rules M21 (coverage and reach), M22 (capacity and unit numbers) and M23 (no unit on two blocks). The validator has 79 rules.
- The peaks were counted again on 2026-12-14, after routes 9 to 11, the roads out of downtown and the grid to the ring: Waypoint Garage 59, Epsilon Outstation 2, Bearing Yard 8, Antipode Yard 20. Fleets 71, 3, 10 and 24, as the Risks line said. No spec table changed.
- Units: `bus/1001` to `bus/1071`, `bus/8001` to `bus/8003`, `rail/201` to `rail/210`, `subway/301` to `subway/324`. Every record has `report_s` 900 and `sign_off_s` 600.
- Blocks take units in order of first departure, not pull-out time as the spec first said. The pull-out time depends on deadhead times, so the deadhead plans would have moved units. The spec was amended first.
- M23 counts deadhead times as 0 for now. The tightest margin is Waypoint Garage's weekday to weekday: 11,161 s, against deadheads of at most 24 minutes.
- `feed_version` changed from `73758d1606be` to `9151ae4ff412`. No other feed byte and no realtime pin moved.
- M21 and M22 stay quiet where M15, M16 or M17 report the cause. The T8 break also fires M21, and the downtown routes test takes routes 9 to 11 out of the garage's record too.

## Follow-ups

- Deferred to [`bus-deadhead-paths`](bus-deadhead-paths.md): rule M23 adds each bus depot's longest pull-out and pull-in.
- Deferred to [`rail-yard-leads`](rail-yard-leads.md): rule M23 adds each yard's longest pull-out and pull-in.
