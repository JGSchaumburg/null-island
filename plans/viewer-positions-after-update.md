---
status: done
depends: [viewer-off-path-vehicles]
specs:
  - specs/screens/map-viewer.md
pr: 56
---

# Plan: Vehicle positions are never read empty after an update

## Scope

In: after PR 52, `main`'s CI failed three browser tests in two attempts on a busy runner, among them `test_the_motion_rule_holds_through_a_detour` with the detoured bus 800.4 m off its detour, the same figure as before PR 52. Find the cause, fix it, and make the three tests steady without weakening them.

Out: any other change to motion, detours or loading.

## Implements

- `specs/screens/map-viewer.md`: drawn positions worked out before anything reads them ([vehicle layer](../specs/screens/map-viewer.md#vehicle-layer)); the off-path distance at 3 m ([vehicles](../specs/screens/map-viewer.md#vehicles)).

## Approach

1. 800.4 m is the distance from 0, 0 to the detour. `Fleet.adopt()` replaces the position arrays with empty ones and they stay at 0, 0 until the next frame. A test read between an update and a slow frame saw that.
2. `Fleet.ingest` and `Fleet.place` interpolate once they have adopted the new list.
3. Off path from 3 m: every reported position lies on its shape except a detoured bus's.
4. The off-path test steps through fixed moments with bounded waits; loading waits get 120 s; a timed-out wait reports what the page showed; every route a loading test depends on is set before the page opens.

## Validation

- [x] `0, 0` to the route 7 detour's modified shape measured: 800.4 m.
- [x] A new test reading positions right after two updates and a fixed moment fails on `main`'s viewer and passes with the fix.
- [x] Reported positions over three days under `baseline` and `realistic` lie on their shapes (0.0 m), except detoured buses (up to 399.6 m).
- [x] The three tests and the new one pass 20 runs of 20 under a load average of 12 to 18.
- [x] The whole suite with `--viewer` and `--gtfs-rt-js`: 1072 passed, and one service test that this change does not touch failed once under load and passed alone three times.

## Notes

- The first CI run of this pull request failed `test_a_stalled_file_times_out_into_its_message`: the new wait message showed the page running, because the test set its route after opening the page and the schedule request had already gone out. Routes are now set before the page opens in every loading test that depends on one, and the shortened stall limit is 5 s so no other file trips it on a busy runner.
