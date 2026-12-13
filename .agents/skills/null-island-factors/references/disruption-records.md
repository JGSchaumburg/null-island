# Disruption records: running-time delays and alerts

Most disruptions an analyst names are "this place, these hours, this much": a slow zone, a congested corridor, a notice to riders. Those are **records**, not code. Write one TOML file under `world/disruptions/`, run the checks, show the analyst. No spec of its own and no new module. The framework is in `specs/behaviors/disruption.md`. Read its sections on windows, running-time delays and service alerts before you write a record.

Write code (a new rule factor, the build steps in [build-steps.md](build-steps.md)) only when the disruption is a new **kind**: random everywhere by a rule (like dwell scatter), or something no record kind can say yet (cancellations, detours, bunching). See [factor-types.md](factor-types.md#what-the-framework-supports-today).

## Contents

- Which one it is
- The windows rule
- A running-time delay
- An alert
- Checks
- Show the analyst

## Which one it is

| The analyst says | Record |
|---|---|
| "Trains crawl between A and B in the peaks", "a slow order", "track work" | `delays`, with `between`, `periods`, often an `end` |
| "Route 7 gets stuck in traffic downtown every afternoon" | `delays`, scattered: `low_s` below `high_s` |
| "Tell riders about it" | an `alerts` record attached to the delay |
| "Post a notice for the holiday" with no change in service | a standalone `alerts` record |
| "Cancel trips", "skip a stop", "detour" | Not built yet: `plans/cancellations.md`, `plans/detours.md` |

## The windows rule

Tell the analyst this in one breath: "A disruption starts on a service date no earlier than today, and never changes what the feed already said about the past."

- `added` is the day the pull request merges. Set it to that day. If the review runs past it, move `added` and `start` later before merge.
- `start` is the first service date it applies to, no earlier than `added` (rule D3). Leave it out to start on `added`. A date a day or a few days out is safest.
- `end` is the first service date it no longer applies to. Leave it out for open-ended.
- Whole service days only. A trip after midnight belongs to the day before.
- `periods` (ids from `world/service/periods/`) narrow it to hours, by the scheduled departure of each segment. `services` (`weekday`, `weekend`) narrow it to days.
- Never edit a record that has started, except to set or move `end` to a date no earlier than the merge day. To change one, end it and add a new one.
- There are no corrections to the past.

## A running-time delay

`world/disruptions/delays/<id>.toml`. The id is the factor name: lower case, digits and hyphens, at most 32 characters, unique.

    added = "2026-12-13"
    between = ["transfer-hill", "peak-hour"]
    end = "2027-02-01"
    high_s = 120
    id = "r1-slow-zone"
    low_s = 60
    name = "Track work slow zone between Transfer Hill and Peak Hour"
    periods = ["am-peak", "pm-peak"]
    profiles = ["realistic"]
    routes = ["rail-r1"]
    services = ["weekday"]
    start = "2026-12-14"

- `routes`: line or route ids (`rail-r1`, `bus-7`).
- `between`: two station ids (lines) or bus stop ids (routes), each served once by every route listed. Both directions are covered. Leave it out for the whole route. A loop's first and last stop cannot be used.
- `direction`: `0` or `1` for one direction only.
- `low_s` and `high_s`: seconds added to **each segment** of the stretch. Equal means fixed. Different means a keyed draw from `low_s` to `high_s`, one per trip, day and segment.
- `profiles`: `["realistic"]` to put it in the default profile, `[]` to keep it for custom profiles only. Never `baseline`.

Ask the analyst for the per-segment number, and how many segments the stretch has. A 1 km slow zone at 15 km/h instead of 50 km/h costs about 170 s. Lateness carries down the trip and into the next trip of the vehicle, minus the layover.

## An alert

`world/disruptions/alerts/<id>.toml`. Attached to a record, it has no window of its own:

    attach = "r1-slow-zone"
    cause = "MAINTENANCE"
    description = "Track work through January. On weekdays from 7:00 to 9:30 and from 15:30 to 18:30, trains run slowly between Transfer Hill and Peak Hour. Allow up to 2 extra minutes."
    effect = "SIGNIFICANT_DELAYS"
    header = "Headway Line: slow zone between Transfer Hill and Peak Hour in the weekday peaks"
    id = "r1-slow-zone-alert"

- `cause` and `effect` are GTFS Realtime names (causes such as `MAINTENANCE`, `CONSTRUCTION` and `WEATHER`, effects such as `SIGNIFICANT_DELAYS`, `DETOUR` and `REDUCED_SERVICE`). The sheet config lists them all.
- Informed entities come from the record: its routes, and the stops of its stretch. Give `routes` or `stops` to override.
- Its active periods come from the record's window and periods: the windows within the next seven days. It appears from 00:00 on the start date, never before.
- A standalone alert has `name`, `added`, `profiles`, optional `start`, `end`, `services`, `periods`, and at least one of `routes` and `stops`.
- Write the header and description as the agency would: plain, what, where, when, what to do. Ask the analyst for the wording.

## Checks

    npx -y gitsheets check delays world/disruptions/delays/<id>.toml --fix
    npx -y gitsheets check alerts world/disruptions/alerts/<id>.toml --fix
    .venv/bin/null-island validate
    .venv/bin/pytest

Then add pins in `tests/test_frozen_history.py`, by its rules: a **forecast** pin for a moment after the start, for every feed under each named profile it joins, and nothing else changes. Every frozen pin must hold. If a forecast pin at a moment after your start changes, put the new digest in its own commit with the reason, as [rules.md](rules.md#4-history-is-frozen) says. `test_no_record_reaches_a_frozen_pin_it_was_not_part_of` refuses a record that reaches back into pinned history.

Tests that compare `realistic` with a custom profile at a future moment (`test_realistic_from_its_start_is_not` in `tests/test_dwell_scatter.py`, `EDGES` in `tests/test_disruption.py`) need the record's id added to the custom profile on the dates it applies. `/version` and `tests/test_service.py` list it among the factors.

## Show the analyst

- Statistics with and without it: `.venv/bin/python tools/factor_stats.py --profile realistic --against dwell-scatter --date <a date in its window>`.
- Its trips: `/gtfs-rt/trip-updates?at=<a moment in a period>Z&format=json`, the `delay` of the route's trips.
- Its alert: `/gtfs-rt/alerts?at=<a moment on or after the start>Z&format=json`.
- The record alone, before it joins a profile: `/p/<id>/?at=...&speed=60` in the viewer, or `profile=<id>` on any feed.
