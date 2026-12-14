---
status: planned
depends: [bus-deadhead-paths, rail-yard-leads]
specs:
  - specs/behaviors/non-revenue.md
  - specs/feeds/gtfs-realtime.md
  - specs/behaviors/disruption.md
---

# Plan: the vehicle day in the timeline

## Scope

In: the vehicle states in the realtime model (in the depot, on a deadhead, waiting, on a trip, turning around, laid over, done), report and sign-off, pull-outs timed to reach the first stop at `d_1 - pull_out_s`, pull-ins from the last arrival, mid-day pull-ins by `min_layup_s`, repositions after cancelled trips, and a vehicle's position along a deadhead at any moment, by random access.

Out: any change to a public feed ([non-revenue-realtime](non-revenue-realtime.md)).

## Implements

- `specs/behaviors/non-revenue.md`: the vehicle day, disruptions.
- `specs/feeds/gtfs-realtime.md`: the state's new states.

## Approach

1. Extend the block walk with the deadheads around and between trips, on the actual timeline.
2. Positions along a deadhead's path at constant speed per piece.

## Validation

- [ ] Every frozen and forecast pin in `tests/test_frozen_history.py` holds unedited: no public byte changes.
- [ ] A block's pull-out arrives at `d_1 - pull_out_s` and its pull-in leaves at `a_n`, under `baseline` and `realistic`.
- [ ] After a cancelled trip the reposition arrives by `d - pull_out_s` in every case in a full weekday under `realistic`.
- [ ] A weekday-peak request stays under 2 s.

## Risks / unknowns

- More state per block. The walk already covers a block's day, and deadheads add a few pieces.
