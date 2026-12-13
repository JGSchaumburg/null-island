---
status: in-progress
depends: [first-disruption-factor]
specs:
  - specs/behaviors/disruption.md
  - specs/behaviors/determinism.md
  - specs/feeds/gtfs-realtime.md
  - specs/world/format.md
  - specs/world/validation.md
  - specs/api/endpoints.md
  - specs/architecture.md
---

# Plan: The disruption framework core

## Scope

In:

- Disruption records under `world/disruptions/`: the sheet loading, the common fields and rules D1 to D5 and D8 of [disruption.md](../specs/behaviors/disruption.md#validation).
- Effective windows by service date, with `added` as the default start, and time-of-day selection by `periods`.
- How profiles pick factors: records join named profiles by their `profiles` field and custom profiles by id, with `/version` listing them.
- The composition order and the one [actual timeline](../specs/behaviors/disruption.md#the-actual-timeline), with a per-segment running-time hook beside the per-stop dwell hook, and bounds that cover both.
- Dwell scatter moved onto the shared parts and windows without changing a byte.
- The frozen-history guard: rule D3 and the record check in `tests/test_frozen_history.py`.

Out:

- Any record kind beyond what [running-time-delays](running-time-delays.md) and [service-alerts](service-alerts.md) build. Trip and stop status for [cancellations](cancellations.md) and paths for [detours](detours.md).

## Implements

- `specs/behaviors/disruption.md`: the record sheets, common fields, effective windows, the guard, how profiles pick factors, composition, the actual timeline and the shared feed rules.
- `specs/behaviors/determinism.md`: records as factors, the custom-profile rule for records.
- `specs/feeds/gtfs-realtime.md`: speed on the actual running time.
- `specs/world/format.md` and `specs/world/validation.md`: the disruption sheets and the D rules.
- `specs/api/endpoints.md`: records among `factors` and `named_profiles`.

## Approach

1. Read the disruption sheets with the rest of the world. Validate them with the D rules.
2. Give the realtime model one list of **parts**: each rule factor's dated entry and each record that the profile picks, each with its window, its seed and two hooks, dwell per stop and running time per segment, and a bound per trip.
3. Generalize `Model.runs` to the actual timeline, which is term for term dwell scatter's propagation when every running-time extra is 0.
4. Prove dwell scatter's bytes did not move: every frozen and forecast pin, and a sweep of `realistic` against `dwell-scatter` on moments where no record applies.

## Validation

- [ ] Every existing frozen and forecast digest in `tests/test_frozen_history.py` and the CI smoke digest are unchanged.
- [ ] `baseline` gives the schedule exactly: no parts, no draws.
- [ ] A record with no `start` starts on `added`. A record applies on service dates in `[start, end)` and not outside, including a trip after midnight.
- [ ] Rules D1 to D5 and D8 each have a failing case, and the committed world passes.
- [ ] A record is a factor name in a custom profile, with the seed override. An attached alert alone is an unknown name.
- [ ] Composition: the result does not depend on the order of records, and the timeline equals the sum rule.
- [ ] The frozen-history record check holds for every pin and fails for a back-dated record.
- [ ] `pytest`, `null-island validate`, `null-island gtfs`, `tools/check_links.py`, `specops next` and `dag` pass, and the checkout is clean after the tests.

## Risks / unknowns

- **The look-back.** Running-time delays make blocks late for longer. The bound covers them, and the peak request test guards speed.
