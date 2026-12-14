---
status: planned
depends: [traffic-schedule, traffic-motion, traffic-feeds]
specs:
  - specs/behaviors/traffic.md
  - specs/behaviors/determinism.md
  - specs/feeds/gtfs-schedule.md
---

# Plan: the first typical day downtown

## Scope

In: the first real typical day ([decision 5](../specs/behaviors/traffic.md#the-first-typical-day-and-profile)): `primary` 35 km/h, `secondary` 25, `residential` 20, the Origin district at 15 km/h in the weekday afternoon peak, every crossing of a secondary street held 40% of passes for 10 to 40 s and 60% for 15 to 45 s in the weekday afternoon peak, and one or two waits records for a busy corner. The bus timetable is rewritten from it once. The `traffic` rule factor joins `realistic` by a dated entry from the day the pull request merges.

Out: moving route 7's congestion ([route-7-on-streets](route-7-on-streets.md)).

## Implements

- `specs/behaviors/traffic.md`: the first typical day and profile, decisions 1, 2, 3 and 5.
- `specs/behaviors/determinism.md`: a deliberate change to history under the world-building phase.

## Approach

1. The typical-day records, then the timetable, then the dated entry.
2. `factor_stats.py` tables against `baseline` and against `main`, and viewer addresses to compare, in the pull request.
3. Refit the headways of routes 9, 10 and 11 to their new running times by the layover rule ([service.md](../specs/world/service.md#layovers-on-the-downtown-routes)), deferred from [downtown-routes](downtown-routes.md).

## Validation

- [ ] `factor_stats.py` shows route 7 roughly on time off-peak and in the peak under `realistic`, with the spread of waits.
- [ ] Every pin that moves is named with its reason: bus times change for every date, `baseline` included, once.
- [ ] The dated entry starts no earlier than the merge day.
- [ ] The layovers of routes 9, 10 and 11 stay from 3 to 5 minutes on the new times, or their headways are refitted (deferred from [downtown-routes](downtown-routes.md)).

## Risks / unknowns

- **Blocks.** Longer peak running times need more buses. The block rule adds them, and the pull request says how many.
