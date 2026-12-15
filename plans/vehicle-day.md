---
status: done
depends: [bus-deadhead-paths, rail-yard-leads]
specs:
  - specs/behaviors/non-revenue.md
  - specs/feeds/gtfs-realtime.md
  - specs/behaviors/disruption.md
pr: 55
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

- [x] Every `baseline` pin in `tests/test_frozen_history.py` holds unedited. Any pin of another profile that moves because a factor made a pull-out late is named in the pull request with its reason, under the world-building phase.
- [x] Under a profile with a slowdown on a deadhead's path, the deadhead is late by the slowdown's draw, keyed by the deadhead, and the same on every run.
- [x] A block's pull-out arrives at `d_1 - pull_out_s` and its pull-in leaves at `a_n`, under `baseline` and `realistic`.
- [x] After a cancelled trip the reposition arrives by `d - pull_out_s` in every case in a full weekday under `realistic`.
- [x] A weekday-peak request stays under 2 s.

## Risks / unknowns

- More state per block. The walk already covers a block's day, and deadheads add a few pieces.

## Notes

- Built in PR #55. The module `null_island.vehicle_day` plans each gap once on scheduled times and runs each deadhead under the profile. `Model.walk` gives a block's day as trips and deadheads, `Model.day` its states from report to sign-off. No new rule: 79.
- A weekday's 2,801 gaps are 2,077 turnarounds, 578 layovers and 146 mid-day pull-ins and pull-outs. The spec says so now.
- No pin moved, `baseline` or `realistic`. The only deadhead a factor of realistic slows is R1 block 4's pull-out to Headway Heights in the morning peak while the slow zone is in force: 113 s on 2026-12-14. It leaves the yard at 06:53:32, enters the feed at 07:06:53, and its trip leaves on time. No pin is at that moment.
- Route 3's seven cancelled trips on a weekday each leave a gap long enough for the garage, so realistic has no repositions. The test of repositions arriving in time uses a cancellation on route 9 written in the test.
- Decided in the spec: a deadhead reads every factor in its own period, and its draws name the trip it serves, since a block has several deadheads of one kind. A delay's seconds are spread over the leg by length. A trip after a deadhead leaves at the later of its departure and the arrival. A block an active cancellation can touch is walked from its first trip.
- Slowdowns and waits act on bus deadheads now and on trips with `traffic-motion`. None exists.
- The owner decided on 2026-12-15 to model the change of ends ("yeah model that turn around delay"), which this plan had left open. A rail or subway deadhead reverses where its heading turns by more than 135 degrees between two pieces of track, and the train stands there on its deadhead, speed 0, for its yard's `reverse_s`. The field is new on the depots sheet, 300 s for both yards to start with, and rule M21 refuses it on a bus depot. Only Bearing Yard's path to and from Headway Heights reverses: 388 s becomes 688 s, Bearing Yard's longest. The subway's turns at City Hall are 90 degrees and do not count. M23's Bearing Yard margin went from 12,403 s to 12,337 s, and the tightest is still Waypoint Garage's 8,857 s. Four R1 gaps at Headway Heights became layovers instead of trips to the yard. No pin moved. `feed_version` changes with the two records.
- Measured on a loaded machine (load about 14 on 8 cores): a weekday-peak VehiclePositions and TripUpdates pair under realistic took about 725 ms against 600 ms on main.

## Follow-ups

- Rule D18 refuses a slowdown or wait that only a deadhead passes. Whether to count deadhead paths there.
