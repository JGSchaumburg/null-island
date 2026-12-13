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

In: the `street-speeds` and `signals` sheets under `world/traffic/`, the `slowdowns` and `waits` disruption sheets, the cascade that picks a segment's speed and an intersection's signal for a service and period, rules T5 to T7, D17 and D18, attached alerts on slowdowns and waits, and a neutral typical day: one `class` record per class at 20 km/h, the bus mode's speed, and no `signals` record.

Out: any use of the records in the schedule or the realtime timeline ([traffic-schedule](traffic-schedule.md), [traffic-motion](traffic-motion.md)). The real first typical day ([downtown-traffic](downtown-traffic.md)).

## Implements

- `specs/behaviors/traffic.md`: the typical day, the factor inputs, validation.
- `specs/behaviors/disruption.md`: the two new record sheets, D17 and D18, alerts attached to them.
- `specs/world/format.md`: `world/traffic/`.

## Approach

1. Sheet configs in `.gitsheets/`, records read by `world.py`, schemas with `additionalProperties = false`.
2. A `traffic` module answers, for a segment or intersection, a service and a period, the typical record and the factor records that match, by the cascade and the precedence rule.
3. The validator gains T5 to T7, D17 and D18. R1 lists the new sheets.

## Validation

- [ ] Each of T5, T6, T7, D17 and D18 fires on a world broken that way.
- [ ] The cascade picks `segments` over `streets` over `areas` over `class`, and the first id by bytes between equals, in tests.
- [ ] An attached alert on a slowdown informs the routes that run on its segments.
- [ ] Every realtime pin and the schedule zip except `feed_version` are unchanged.

## Risks / unknowns

- **Areas.** A segment's midpoint on a district edge could fall either side. The test pins which.
