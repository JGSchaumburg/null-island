---
status: done
depends: [trains-run-into-the-terminal]
specs:
  - specs/screens/map-viewer.md
pr: 31
---

# Plan: vehicles never jump when updates arrive unevenly

## Scope

A bug fix. In the map viewer at 60 times, vehicles jumped hundreds of metres along the line when feed responses took uneven times, and a train coming into Origin Terminal could leave the line partway in and reappear on the platform. Make the drawing continuous however updates arrive, and make every vehicle that finishes a trip run all the way in, however many updates that takes.

Out: any change to the feeds or the service. The feed was checked and is right.

## Implements

- `specs/screens/map-viewer.md`: each update starts each vehicle from where it is drawn; the drawn time is paced by the updates as they arrive; the bound; early, late, missed and long-gap updates; a trip is finished before the next begins; the poll cadence skips polls a slow response overran; the clock shows the drawn time.

## Approach

1. Reproduce. A headless browser against the local service, with feed responses delayed by a random 0.1 to 0.9 s: 17 jumps of 175 to 780 m in 32 s on the Headway Line trains alone; none without the delay.
2. Write the rule in the spec, then tests that fail on the old viewer.
3. In `Fleet`, replace the fixed interval after each arrival with a drawn-time clock re-planned at each update, slide each vehicle from its drawn distance, keep a pending next trip until the vehicle is drawn at the end of its old one, and snap after a long gap. Update `Fleet.check` to the new rule. Fix the poll loop's catch-up.

## Validation

- [x] A replay of real snapshots a simulated minute apart arriving 0.2 to 1.9 s apart, 07:44 to 08:06, sampled every 20 ms: no move beyond the bound, nothing backward on its trip, every trip change in place drawn within 3 m of the end of the old trip, among them two Headway Line arrivals at Origin Terminal and bus terminal trip changes. It fails on the old viewer with 573 moves beyond the bound.
- [x] A missed update and two missed in a row: the drawn time stops at the last update, then catches up within the bound.
- [x] A long gap of 18 simulated minutes: every vehicle drawn at its newest position at once.
- [x] The page at 60 times with each feed response held a seeded random 0.1 to 0.9 s: no jumps in 30 s, and `Fleet.check` finds nothing ahead, behind or over the bound.
- [x] The reproduction script, same seeded delays, before and after: 0, 17 and 7 jumps; then 0, 0 and 0.
- [x] The existing viewer tests pass, among them both trains-into-the-terminal tests. `pytest`, `null-island validate`, the links check and `specops next` pass. No feed bytes changed: the frozen-history and CI baseline digests are untouched.

## Notes

- The pacing is a clock, not a per-slide duration: one drawn time for every vehicle keeps the clock on screen true and makes "never ahead of the newest update" one comparison. It is re-planned only when an update arrives, so between updates it is a straight line in real time and the frame loop allocates nothing.
- The arrival estimate follows the earliest arrivals (it drops at once and rises a tenth of the gap per update). Following the mean instead would leave vehicles waiting at their targets whenever an update came later than average.
- The bound holds by construction: each slide's pace is a weighted average of the feed's own paces between updates, and the drawn time runs at most twice the page's speed.
- Some bus routes are loops whose next trip uses the same shape, so "never backward" is checked per trip, not per shape.

## Follow-ups

None.
