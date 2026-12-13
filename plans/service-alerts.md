---
status: in-progress
depends: [disruption-framework]
specs:
  - specs/behaviors/disruption.md
  - specs/feeds/gtfs-realtime.md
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

- [ ] The R1 alert is in the feed from 00:00 on its start date, lists the coming peak windows within seven days, and leaves after its last window.
- [ ] Cause, effect, informed entities (the route, then the route and the stretch's platforms) and text are as the record says. Every id is in the schedule.
- [ ] `baseline` Alerts stays empty, and `realistic` Alerts before the start is empty.
- [ ] Alerts bytes are pinned in `tests/test_frozen_history.py`.
