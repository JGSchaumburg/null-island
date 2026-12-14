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

In: the vehicle states in the realtime model (in the depot, on a deadhead, waiting, on a trip, turning around, laid over, done), report and sign-off, pull-outs planned to reach the first stop at `d_1 - pull_out_s`, pull-ins from the last arrival, mid-day pull-ins by `min_layup_s`, repositions after cancelled trips, and a vehicle's position along a deadhead at any moment, by random access. Deadheads under the same factors as trips in service on the same street or track (decision 4 in `specs/behaviors/non-revenue.md`, 2026-12-14): slowdowns, waits, signal draws and running-time delays on a stretch they run, with draws keyed by the deadhead. A late pull-out enters the feed when it reaches its first stop and makes the first trip late only by what it lost beyond `pull_out_s`.

Out: the non-revenue flag ([non-revenue-realtime](non-revenue-realtime.md)) and fleet numbers ([fleet-numbers-in-realtime](fleet-numbers-in-realtime.md)).

## Implements

- `specs/behaviors/non-revenue.md`: the vehicle day, running times under a profile, disruptions.
- `specs/behaviors/determinism.md`: a factor's draws keyed by a deadhead.
- `specs/feeds/gtfs-realtime.md`: the state's new states.

## Approach

1. Extend the block walk with the deadheads around and between trips, on the actual timeline.
2. Positions along a deadhead's path at constant speed per piece.
3. Each factor that acts on a place acts on a deadhead that passes it, as it does on a trip. List each factor's rule in the spec.

## Validation

- [ ] Every `baseline` pin in `tests/test_frozen_history.py` holds unedited. Any pin of another profile that moves because a factor made a pull-out late is named in the pull request with its reason, under the world-building phase.
- [ ] Under a profile with a slowdown on a deadhead's path, the deadhead is late by the slowdown's draw, keyed by the deadhead, and the same on every run.
- [ ] A block's pull-out arrives at `d_1 - pull_out_s` and its pull-in leaves at `a_n`, under `baseline` and `realistic`.
- [ ] After a cancelled trip the reposition arrives by `d - pull_out_s` in every case in a full weekday under `realistic`.
- [ ] A weekday-peak request stays under 2 s.

## Risks / unknowns

- More state per block. The walk already covers a block's day, and deadheads add a few pieces.
