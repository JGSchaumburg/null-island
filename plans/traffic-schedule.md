---
status: planned
depends: [traffic-records]
specs:
  - specs/feeds/gtfs-schedule.md
  - specs/world/service.md
  - specs/behaviors/traffic.md
---

# Plan: bus timetable from the typical day

## Scope

In: the schedule build writes each bus stop-to-stop running time from the typical day of the leg's period: pieces at typical speeds plus mid-trip signals' expected waits, rounded half up ([decision 1](../specs/behaviors/traffic.md#decisions)). `run_time_s` still wins. Rail and subway unchanged.

Out: changing the typical day ([downtown-traffic](downtown-traffic.md)). On the neutral day of [traffic-records](traffic-records.md) the build gives today's bytes.

## Implements

- `specs/feeds/gtfs-schedule.md`: bus running times from the typical day.
- `specs/world/service.md`: the planned stop-times rule.

## Approach

1. Per pattern, the pieces between consecutive stops from the street model, computed once.
2. Each leg's period from its scheduled departure, which depends on the legs before it, so legs are computed in order.
3. Expected wait of a signal: frequency times the mean of `low_s` and `high_s`, or for a fixed cycle the mean wait over the cycle.

## Validation

- [ ] On the neutral typical day the schedule zip is byte-identical to `main`'s, and every realtime pin holds.
- [ ] On a test world with a slower class, a signal and a `run_time_s`, bus times follow the rule and rail times do not move.
- [ ] Times only go forward and add up exactly, as today.

## Risks / unknowns

- **Rounding at a half second.** Summing pieces then rounding once must match today's single division. A test pins it on every bus leg.
