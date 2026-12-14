---
status: done
depends: [street-model]
specs:
  - specs/behaviors/traffic.md
  - specs/behaviors/disruption.md
  - specs/world/validation.md
  - specs/world/format.md
pr: 41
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

- [x] Each of T5, T6, T7, D17 and D18 fires on a world broken that way.
- [x] The cascade picks `segments` over `streets` over `areas` over `class`, and the first id by bytes between equals, in tests.
- [x] An attached alert on a slowdown informs the routes that run on its segments.
- [x] Every realtime pin and the schedule zip except `feed_version` are unchanged.
- [x] The neutral typical day resolves every segment a bus or detour runs on to 20 km/h, with no signal and no wait, in every service and period.
- [x] The frozen-history guard refuses a back-dated slowdown and wait.
- [x] `null-island traffic --route bus-7 --period pm-peak` prints 32 segments and 31 intersections with their deciding records, in a test.
- [x] The whole suite, the links check, `specops next` and `dag` pass.

## Risks / unknowns

- **Areas.** A segment's midpoint on a district edge could fall either side. The test pins which.

## Notes

- Areas use a segment's midpoint, halfway along its length, and a district holds a point on its edge. Today every midpoint and intersection point is more than 1 m inside exactly one district, so the edge rule decides nothing yet. A test pins both facts.
- "Uses" means a segment a path runs on or an intersection it crosses mid-trip, for D18 and for an attached alert. A wait at a corner where a trip only starts or ends would never hold a bus. An attached alert also informs the route of a detour whose path uses the record, so a slowdown on a detour-only street still informs someone.
- T5 asks for `class` speeds only of the three classes a road may have, so a road with a bad `highway` is F5's alone. It needs no `signals` record.
- T7 also asks for exactly one place field on the typical sheets and `low_s` not above `high_s`, and T6 also checks the typical sheets' `services` and `periods`. D5 already did that for the factor sheets.
- `feed_version` went from `3286383910bd` to `bad61b93a4e2`, because the new sheet configs and records are in the world manifest. Every other file of the zip and every realtime pin held, checked against `main`'s own code at three moments in both profiles.
- The gitsheets check in CI passes on an empty sheet root, so `signals`, `slowdowns` and `waits` need no placeholder file.
- The viewer test `test_the_motion_rule_holds_through_a_detour` failed once in a 36-minute local run of the whole suite and passed alone. No feed it reads changed.

## Follow-ups

- None. The use of the records in the timetable and the timeline is already planned in [`traffic-schedule`](traffic-schedule.md) and [`traffic-motion`](traffic-motion.md).
