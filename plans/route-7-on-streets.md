---
status: planned
depends: [downtown-traffic]
specs:
  - specs/behaviors/traffic.md
  - specs/behaviors/disruption.md
---

# Plan: route 7's congestion on West 4th Avenue

## Scope

In: `bus-7-west-congestion` gets an `end`, and `west-4th-pm-slowdown` on `grid-x-4` starts the same day, both on the day the pull request merges. The old record's stretch also covered about 740 m of South 4th Street. The slowdown is on West 4th Avenue only.

Out: any other record.

## Implements

- `specs/behaviors/traffic.md`: the first typical day and profile, the last step.

## Approach

1. One record ended, one record added, through gitsheets, in one commit.
2. `factor_stats.py` before and after for route 7 in the weekday afternoon peak.

## Validation

- [ ] The frozen-history guard passes: the new record starts no earlier than it was added, and the old one is only given an `end`.
- [ ] D18 holds: the slowdown matches segments route 7 runs on.
- [ ] Forecast pins that the change reaches are updated with the reason.

## Risks / unknowns

- **The West 4th Avenue detour.** The `bus-7-west-4th-closure` detour takes route 7 off West 4th Avenue for a week. If the dates meet, the slowdown does nothing for route 7 on those days, which is right.
