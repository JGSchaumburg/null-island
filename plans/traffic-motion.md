---
status: planned
depends: [traffic-records]
specs:
  - specs/behaviors/traffic.md
  - specs/behaviors/disruption.md
  - specs/behaviors/determinism.md
---

# Plan: bus motion on streets

## Scope

In: legs cut into pieces at segment boundaries and stop lines, waits at mid-trip signals, the keyed draws of the typical day, slowdowns and waits, the near-side merge, the streets step of composition, detoured trips on their path's segments, the bound, and a per-block cache. The `traffic` rule factor, usable in custom profiles.

Out: what the feeds show of a held bus ([traffic-feeds](traffic-feeds.md)). The factor in `realistic` ([downtown-traffic](downtown-traffic.md)).

## Implements

- `specs/behaviors/traffic.md`: the motion model, composition, the draws, the bound, performance.
- `specs/behaviors/disruption.md`: the new kinds and keys.

## Approach

1. `Model.runs` builds each bus leg from pieces and waits when traffic applies. `T_i` replaces the running time, `e_i = T_i - r_i`.
2. Draws keyed as the spec's table, with exact integer arithmetic for waits and speeds.
3. The bound adds each leg's worst case. The cache is keyed by block, date, canonical profile and seed.

## Validation

- [ ] Test vectors for each draw, in the spec and in tests.
- [ ] A held bus waits exactly its drawn seconds. A near-side stop's dwell is the larger of dwell and wait. A replacement or skipped stop never merges.
- [ ] Random access: any moment equals the same moment reached by walking. Adding a factor changes no other factor's draws.
- [ ] A weekday-peak request stays under 2 s.
- [ ] `baseline` and `realistic` bytes do not move.

## Risks / unknowns

- **Longer walks.** Route 7's bound passes its layover, so a walk can cover a block's day. The cache and the measured test watch it.
