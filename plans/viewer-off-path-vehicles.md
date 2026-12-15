---
status: done
depends: [viewer-loading-state, detours]
specs:
  - specs/screens/map-viewer.md
pr: 52
---

# Plan: A vehicle off every known path is drawn where it is reported

## Scope

In: a detoured bus whose detour's `Shape` the viewer has not read was projected onto its scheduled shape and drawn on its route, up to about 400 m from where the feed reports it, with nothing on screen saying so. Found when `test_the_motion_rule_holds_through_a_detour` failed once on a heavily loaded machine: the first trip updates read, which now gives up after 10 s ([viewer-loading-state](viewer-loading-state.md)), took longer than that, so the first draw had no detour.

Out: anything else about detours or the motion rule.

## Implements

- `specs/screens/map-viewer.md`: [a vehicle off every known path](../specs/screens/map-viewer.md#vehicles).

## Approach

1. Force it with Playwright route interception, on `main` and on the branch, at 2026-12-17 10:01 at 20 times: trip updates refused on every read, refused on the first only, and held 12 s on the first.
2. Spec: more than 15 m from its shape, a vehicle is drawn at its last reported position at or before the drawn time, stepping at each update, counted in the status line, and back on a shape at the first update that puts it within 15 m of one.
3. `Fleet.ingest` and `Fleet.place` test the distance and keep such a vehicle as a free record; `interpolate` draws it at the feed's point; `check` counts it and checks it is at a feed point.

## Validation

- [x] Forced on `main`: trip updates refused on every read drew the bus up to 377 m off its detour while its reported position was on it; a first read held 12 s was waited for, so it was drawn right. On the branch before this fix: 380 m when refused, and 89 m when the first read was held 12 s, past the new 10 s limit. That is the cause of the failure.
- [x] Browser test: trip updates refused, and held past the read limit: the bus is never more than 1 m from its detour, the status line says `Trip updates not read` and `1 vehicle drawn where reported: its path is not known`, and when the reads come back it is on its detour's shape and the lines clear.
- [x] Browser test: no vehicle is off its path when the feeds are read.
- [x] The detour contrast tests, which drove a fleet without the detour's shapes, now expect the bus drawn where reported (within 15 m) and counted off its path, in place of 300 m and 50 m off.
- [x] `null-island validate`, the suite with `--viewer` and `--gtfs-rt-js` (but for two load-only timing failures, see Notes), `gtfs`, `check_links.py`, `specops next` and `dag` pass.

## Notes

- In the full run after this change (load average 16 to 25 on the test machine), two timing tests failed, `test_a_train_runs_all_the_way_into_origin_terminal_at_a_multiple` (the page loaded too late to see the train leave Farebox Lane) and `test_pause_freezes_the_map_and_resume_plays_on_without_a_jump` (6 frames sampled, more than 10 wanted). Both passed alone twice. 1005 others passed. CI is the clean check.
