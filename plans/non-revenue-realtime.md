---
status: planned
depends: [vehicle-day]
specs:
  - specs/behaviors/non-revenue.md
  - specs/feeds/gtfs-realtime.md
  - specs/behaviors/determinism.md
---

# Plan: empty runs in VehiclePositions, by choice

## Scope

In: tests that hold the owner's rule, vehicles not in service are excluded from the realtime feed by default. The `non-revenue` rule factor, which adds vehicles on deadheads and laid over at terminals to VehiclePositions with no trip descriptor. `realistic,non-revenue` as the one way a named profile takes a factor.

Out: adding `non-revenue` to `realistic`, which is the owner's decision 1 and one dated entry if he wants it.

## Implements

- `specs/behaviors/non-revenue.md`: what each public feed shows, inclusion by profile.
- `specs/feeds/gtfs-realtime.md`, `specs/behaviors/determinism.md`: the factor and the grammar.

## Approach

1. The factor in the registry, no draws, setting `seed` only.
2. The VehiclePositions writer adds the out-of-service vehicles outside their depots under it.

## Validation

- [ ] Default feeds: every pin holds.
- [ ] Under `non-revenue` an empty run's entity has `vehicle`, `position` and `timestamp` only, and both decoders read it.
- [ ] Every realtime id still exists in the schedule.

## Risks / unknowns

- Some consumers may drop a VehiclePosition with no trip. That is the point of offering it by choice.
