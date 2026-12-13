---
status: done
depends: [disruption-framework]
specs:
  - specs/behaviors/disruption.md
  - specs/feeds/gtfs-realtime.md
pr: 33
---

# Plan: Service alerts

## Scope

In:

- The `alerts` sheet: attached and standalone alerts, rule D8.
- The Alerts feed: cause, effect, informed entities, active periods from the record's window and periods, text, entity order.
- One real alert attached to the R1 slow zone.

Out:

- Alerts attached to cancellations and detours: with those plans.
- Showing alerts in the viewer: [disruption-viewer](disruption-viewer.md).

## Implements

- `specs/behaviors/disruption.md`: service alerts.
- `specs/feeds/gtfs-realtime.md`: the Alerts feed under a profile.

## Approach

1. Compute the alerts in force at `t` from the records alone. They do not depend on the timeline.
2. Encode them with the bindings, with `TranslatedString` in `en`.

## Validation

- [x] The R1 alert is in the feed from 00:00 on its start date, lists the coming peak windows within seven days, and leaves after its last window.
- [x] Cause, effect, informed entities (the route, then the route and the stretch's platforms) and text are as the record says. Every id is in the schedule.
- [x] `baseline` Alerts stays empty, and `realistic` Alerts before the start is empty.
- [x] Alerts bytes are pinned in `tests/test_frozen_history.py`.

## Notes

- The R1 alert lists 11 windows over seven days at 2026-12-14T08:00Z, the current am peak first. It is absent at 2026-12-13T23:59:55Z, present from 00:00 on 2026-12-14, and leaves at 18:30 on 2027-01-29, the end of its last window.
- The JavaScript decoder reads the alert with the same cause, effect, periods and text.
