---
status: done
depends: [non-revenue-realtime]
specs:
  - specs/behaviors/non-revenue.md
  - specs/screens/map-viewer.md
pr: 59
---

# Plan: the viewer's ghosted deadheads

## Scope

In: deadheading vehicles drawn ghosted on the map, as the owner decided on 2026-12-14 (decision 1 in `specs/behaviors/non-revenue.md`). The viewer reads VehiclePositions with `non_revenue=1` and draws each vehicle with no trip as a lighter, translucent marker in its mode's grey. They are shown by default. A control in the legend, **Deadheads**, hides them, and is kept in the URL as `deadheads=0`. Their card, and straight-line sliding between positions.

Out: any change to what the feeds say, and any change to the public feed URLs the page shows a reader.

## Implements

- `specs/behaviors/non-revenue.md`: the viewer.
- `specs/screens/map-viewer.md`: ghosted deadheads and the control.

## Approach

1. Add `non_revenue=1` to the VehiclePositions requests while the control is on, and drop it while it is off.
2. Draw vehicles with no trip by the spec's rule.

## Validation

- [x] The headless browser test shows a ghosted pull-out leaving Waypoint Garage by default, and none with `deadheads=0` (`test_ghosted_pull_outs_leave_waypoint_garage_by_default`).
- [x] A copied link keeps the control off (`test_the_deadheads_control_hides_them_and_a_copied_link_keeps_it_off`).
- [x] With the control off, the page's VehiclePositions requests carry no `non_revenue`, and no trip updates or alerts read ever does.
- [x] The status line counts vehicles in service apart from those not in service, and the counts match the feed at every update of a replayed morning.
- [x] Replayed pull-outs from 04:48 to 05:25 at 60 times, arriving unevenly and sampled every 20 ms: at least 20 vehicles go from ghosted to in service under one id, with no move beyond the bound, no duplicate, nothing off its path and no read at 0, 0. Some go back out of service after a trip, the same way.
- [x] The live page at 60 times through pull-outs: no jump, and `fleet.check` finds nothing ahead, behind or too fast with deadheads showing.
- [x] Reconnecting clears by itself with the flag in the request, and positions are never read empty after an update through pull-outs.
- [x] The card says `Not in service`, the label, the speed from the feed and the vehicle id, and nothing about a trip.
- [x] Ghosted markers looked at, at the default pitch, over the depots, the roads and the downtown grid, beside vehicles in service.
- [x] `null-island validate`, the suite with `--viewer` and `--gtfs-rt-js`, `gtfs`, `check_links.py`, `specops next` and `dag` pass (see Notes).

## Risks / unknowns

- A vehicle with no shape cannot follow a curve between updates. At 60 times speed a pull-out may cut a corner on screen. The rule that it is never drawn where the feed has not been still holds at each update.
- Ghosted markers must stay legible against the depots' fills and the roads. Look at them at the default pitch before closing.

## Notes

- The greys started lighter (fill at 150 of 255): over the white roads they read as white outlines. Darker and more opaque (205), a ghosted rail train came close to the rail lines' near-black. The greys settled lighter than any route colour, at 200 of 255 with the outline at 120.
- Buses that leave Waypoint Garage together share one point until their paths part, so their markers overlap. That is the vehicle day's timing.
- In the full run with `--viewer` (load average 11 to 12), `test_a_failed_trip_updates_or_alerts_read_leaves_motion_intact` sampled 5 frames where it wants more than 5, a timing failure under load. It passed alone. `test_pause_and_copy_link_reopen_the_same_disruptions` read `vp.trip` on a vehicle with no trip and was fixed.
- The first CI run failed `test_the_motion_check_holds_with_deadheads_showing`: three vehicles went into service after 5 frames, where the test wanted more than 10 sampled. It now waits for both, on what the page reports.
