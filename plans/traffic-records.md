---
status: in-progress
depends: [street-model]
specs:
  - specs/behaviors/traffic.md
  - specs/behaviors/disruption.md
  - specs/world/validation.md
  - specs/world/format.md
---

# Plan: traffic records

## Scope

In: the `street-speeds` and `signals` sheets under `world/traffic/`, the `slowdowns` and `waits` disruption sheets, the cascade that picks a segment's speed and an intersection's signal for a service and period, rules T5 to T7, D17 and D18, attached alerts on slowdowns and waits, a neutral typical day: one `class` record per class at 20 km/h, the bus mode's speed, and no `signals` record, the `null-island traffic` command that prints the speed and wait in force along a route with the deciding records, and a section of the factors skill on writing a slowdown and a wait.

Out: any use of the records in the schedule or the realtime timeline ([traffic-schedule](traffic-schedule.md), [traffic-motion](traffic-motion.md)). The real first typical day ([downtown-traffic](downtown-traffic.md)).

## Implements

- `specs/behaviors/traffic.md`: the typical day, the factor inputs, validation.
- `specs/behaviors/disruption.md`: the two new record sheets, D17 and D18, alerts attached to them.
- `specs/world/format.md`: `world/traffic/`.

## Approach

1. Sheet configs in `.gitsheets/`, records read by `world.py`, schemas with `additionalProperties = false`.
2. A `traffic` module answers, for a segment or intersection, a service and a period, the typical record and the factor records that match, by the cascade and the precedence rule.
3. The validator gains T5 to T7, D17 and D18. R1 lists the new sheets.
4. `null-island traffic --route --period [--date] [--profile]` beside `null-island streets`, for an author to check a profile before it affects anything.
5. The factors skill gains how to author a slowdown and a wait, and says they move no bus yet.

## Validation

- [ ] Each of T5, T6, T7, D17 and D18 fires on a world broken that way.
- [ ] The cascade picks `segments` over `streets` over `areas` over `class`, and the first id by bytes between equals, in tests.
- [ ] An attached alert on a slowdown informs the routes that run on its segments.
- [ ] Every realtime pin and the schedule zip except `feed_version` are unchanged.
- [ ] The neutral typical day resolves every segment a bus or detour runs on to 20 km/h, with no signal and no wait, in every service and period.
- [ ] The frozen-history guard refuses a back-dated slowdown and wait.
- [ ] `null-island traffic --route bus-7 --period pm-peak` prints 32 segments and 31 intersections with their deciding records, in a test.
- [ ] The whole suite, the links check, `specops next` and `dag` pass.

## Risks / unknowns

- **Areas.** A segment's midpoint on a district edge could fall either side. The test pins which.
