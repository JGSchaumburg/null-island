# Disruption records: running-time delays, cancellations, detours, slowdowns, waits and alerts

Most disruptions an analyst names are "this place, these hours, this much": a slow zone, a congested corridor, a notice to riders. Those are **records**, not code. Write one TOML file under `world/disruptions/`, run the checks, show the analyst. No spec of its own and no new module. The framework is in `specs/behaviors/disruption.md`. Read its sections on windows, running-time delays, cancellations, detours and service alerts before you write a record.

Write code (a new rule factor, the build steps in [build-steps.md](build-steps.md)) only when the disruption is a new **kind**: random everywhere by a rule (like dwell scatter), or something no record kind can say yet (bunching, spares). See [factor-types.md](factor-types.md#what-the-framework-supports-today).

## Contents

- Which one it is
- The windows rule
- A running-time delay
- A cancellation or a closed stop
- A detour
- A slowdown or a wait on the streets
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
| "Some trips do not run", "operator shortage", "we drop every tenth trip" | `cancellations` without `stops`, with a `rate` |
| "The station is closed", "trains run through X", "skip that stop" | `cancellations` with `stops`, usually with an `end` |
| "Detour", "the bus goes around", "street closed", "the stop is not served while they dig" | `detours`, with an attached `DETOUR` alert |
| "Buses crawl along West 4th Avenue in the afternoon", "the downtown core is slow at rush hour" | `slowdowns`, on street segments (records only for now, below) |
| "Buses sit at that corner for ages", "a long red", "a queue at the light" | `waits`, at intersections (records only for now, below) |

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

## A cancellation or a closed stop

`world/disruptions/cancellations/<id>.toml`. Without `stops` it cancels whole trips:

    added = "2026-12-13"
    id = "bus-3-operator-shortage"
    name = "Midday trips dropped for operator shortage"
    periods = ["midday"]
    profiles = ["realistic"]
    rate = 0.1
    routes = ["bus-3"]
    services = ["weekday"]
    start = "2026-12-15"

With `stops` the trips still run and pass those stops without stopping:

    added = "2026-12-13"
    end = "2026-12-19"
    id = "r2-bridgehead-closure"
    name = "Bridgehead station closed for platform repairs"
    profiles = ["realistic"]
    routes = ["rail-r2"]
    start = "2026-12-15"
    stops = ["bridgehead"]

- **Which trips.** A trip of a listed route matches when its direction is `direction` (if given), its service is in `services` and its **scheduled first departure** is in one of the `periods`. You cannot name single trips: a record is a pattern of service.
- `rate`: the share of matching trips affected, 0 to 1. Each trip gets one keyed draw per service date, so the same trips are cancelled all day and other trips on another day. Leave it out to affect every matching trip. About `rate` times the number of matching trips go each day: count them for the analyst with `factor_stats.py`, which has "Trips cancelled" and "Stops skipped" columns.
- `stops`: station ids (lines) or bus stop ids (routes), each served once by every listed route, never a first or last stop (rule D6).
- **What riders see.** A cancelled trip is `CANCELED` in TripUpdates, with no stop updates, from an hour before it would leave until it would have arrived. Its bus or train is not in VehiclePositions: it leaves the feed when its trip before ends and comes back five minutes (the mode's pull-out) before its next trip, at that trip's first stop. Nothing covers the trip. A skipped stop is `SKIPPED` with no times. The vehicle passes it without dwelling, so it runs early until the next stop it serves, which holds it to schedule. Predictions after the stop leave out its dwell.
- Delays on a cancelled trip do nothing. A delay on a trip with a skipped stop still counts, minus the dwell it no longer has.
- **Alerts.** Attach one so riders know. A trip cancellation usually takes `REDUCED_SERVICE` and informs the route. A closed stop takes `NO_SERVICE` and informs only the route and stop pairs, never the whole route, because the route still runs. Its active periods come from the record's window, like any attached alert.
- Pick windows that do not reach an existing forecast pin's moment if you can: a new record on a future date moves no pin.

## A detour

`world/disruptions/detours/<id>.toml`. A bus route leaves its street after one stop, follows a street path, and comes back at a later stop. The stops between are not served. It is a GTFS Realtime trip modification: the feed carries a `TripModifications` entity and a `Shape` entity, which the specification marks experimental, and two TripUpdates per trip.

    added = "2026-12-13"
    delay_s = 120
    end = "2026-12-23"
    id = "bus-7-east-4th-closure"
    leave = "bus-0089"
    name = "Water main work on East 4th Avenue near Origin"
    path = [[0.00719, -0.00719], [0.00719, -0.00359], [0.01078, -0.00359], [0.01078, 0.00359], [0.00719, 0.00359], [0.00719, 0.00719]]
    profiles = ["realistic"]
    rejoin = "bus-0083"
    route = "bus-7"
    start = "2026-12-16"

- `route`: one bus route. Rail and subway lines do not detour.
- `leave` and `rejoin`: the stop where the bus leaves its street and the stop where it is back, in direction 0. At least one stop lies between them. In direction 1 the bus meets `rejoin` first and drives the path backwards. On a loop, `rejoin` may be its last stop.
- `path`: the street path as `[lon, lat]` points, from the `leave` stop to the `rejoin` stop (within 3 m of each), 5 decimals, along roads of `world/map.geojson` (no more than 1 m in all farther than 10 m from a road, rule D11). Draw it corner to corner on the street grid. Read the road coordinates from the map file.
- `delay_s`: how much later the bus is at `rejoin` and every stop after it, 0 to 1,800. Work it out with the analyst: the extra distance at the mode's speed (buses run 20 km/h), less the dwell of the stops no longer served, plus something for the turns. Route 7's detour adds 800 m (144 s) and drops two 20 s dwells, so 120 s.
- `direction`: `0` or `1` for one direction only. A loop has only direction 0.
- `replacements`: the stops the bus serves on the path instead, in the order it meets them. Needs `direction`. Each is one of two kinds (below). The bus has no dwell at either kind: the specification says a replacement stop's departure equals its arrival.
- `services` and `periods` narrow it like any record, by the scheduled departure from the stop where the bus leaves its street.
- Only one detour per route at a time (rule D13). Every detour needs an attached alert with effect `DETOUR` (rule D8), which tells riders and lets the bus be far from its scheduled shape.
- **What riders see.** In TripUpdates, a `TripModifications` entity per direction lists the trips and service dates, the stops not served, the replacement stops and `delay_s`, and names a `Shape` entity with the whole new path as an encoded polyline. Each detoured trip has an update by `modified_trip`, renumbered over the new stop list, and a fallback update on its own trip id with the stops not served `SKIPPED`. In VehiclePositions the bus keeps its trip id and is drawn on the detour path, `IN_TRANSIT_TO` the `rejoin` stop. The map viewer reads the `Shape` entity too and slides the bus along the detour path, draws the path, the closed stretch and each temporary stop (an amber `T`), and marks the stops not served ([map viewer, disruptions](../../../../specs/screens/map-viewer.md#disruptions)).
- Dwell scatter and delays still apply to the stops and segments the bus keeps. A delay on a replaced segment does nothing. A cancelled trip is not detoured.

### Replacement stops

An **existing stop** is a bus stop of the world on the path (within 3 m) that the route does not serve:

    [[replacements]]
    stop = "bus-0047"

A **temporary stop** is a corner that is not normally a stop, where riders board only during the detour. Ask the analyst for the corner and the name riders will see, and write it in the record:

    [[replacements]]
    lat = 0
    lon = -0.00898
    name = "Temporary stop: West 5th Avenue at Equator Street"
    temporary = "west-5th-at-equator"

- `temporary`: a short slug, unique in the record. The feed's `stop_id` is `temporary/<record id>/<slug>`, which no schedule stop can have.
- `name`: what riders see in their app, 1 to 100 characters. Start it with "Temporary stop:" and name the two streets.
- `lat`, `lon`: the corner, 5 decimals, within 3 m of the path and within 10 m of a road (rule D14). Read the street coordinates from `world/map.geojson`: avenues run north and south at a fixed `lon`, streets east and west at a fixed `lat`, so a corner is one of each. If a bus stop of the world is within 3 m, name it with `stop` instead.
- The attached alert's `description` must contain the `name` word for word (rule D15), and say where the corner is. Riders whose app does not read trip modifications learn about the stop only from the alert.

Either kind may give `travel_s`, its scheduled arrival in seconds after the scheduled arrival at the stop where the bus leaves its street. Leave it out and it is derived: the dwell there (20 s for a bus) plus the metres along the path to the stop at 20 km/h. Leave it out unless the analyst has a reason, so nobody hand-tunes times. `null-island validate` checks that the times only go forward (rule D12).

Route 7's West 4th Avenue detour is the worked example: `world/disruptions/detours/bus-7-west-4th-closure.toml`. Its temporary stop is 999.7 m along the path, so it gets 20 + 180 = 200 s.

**What riders see at a temporary stop.** In TripUpdates, a `Stop` entity with its id, name and position (experimental in GTFS Realtime), the `ReplacementStop` that names it in the `TripModifications` entity, and a prediction at it in each trip's `modified_trip` update. The fallback update cannot name it, because it is not in the schedule: there the stops not served are `SKIPPED` and nothing more. In VehiclePositions a bus at the temporary stop is `IN_TRANSIT_TO` the `rejoin` stop, because a vehicle's `stop_id` must be in the schedule. Check it with `/gtfs-rt/trip-updates?at=<a moment in the window>Z&format=json`: look for the `stop` entity and the stop time update with its id.

## A slowdown or a wait on the streets

Bus traffic is inputs, never a simulation ([traffic](../../../../specs/behaviors/traffic.md)). A **slowdown** sets the speed of buses on chosen street segments. A **wait** holds buses at chosen intersections. A queue, a crowd or an incident is baked into a lower speed or a longer, more frequent wait for the hours it lasts. Rail and subway do not run on streets: their slow zones stay `delays` records.

**What works today.** The records are read, windowed, picked by profiles and checked, and an attached alert reaches the Alerts feed. They do not move a bus yet: the timeline under traffic is plan `traffic-motion`. Tell the analyst so before they write one, and offer a `delays` record if they need lateness in the feed now. The typical day under `world/traffic/` is neutral: every street at 20 km/h, the bus speed, and no signals. It is world data, not a factor, and changing it rewrites the bus timetable, so it is not yours to change from this skill.

**Names.** Places are street model ids, never coordinates. `null-island streets --route bus-7` lists a route's segments and the intersections it crosses. A segment id is `<road>/<from>/<to>`, such as `grid-x-4/grid-y+0/grid-y+1` (West 4th Avenue between two side streets). An intersection id is its roads joined by `--`, such as `grid-x-4--grid-y+1`. A street is a road slug, such as `grid-x-4`. An area is a district slug, such as `origin`: every segment whose midpoint, or every intersection whose point, is inside it.

A slowdown, `world/disruptions/slowdowns/<id>.toml`:

    added = "2027-01-04"
    high_kmh = 14
    id = "west-4th-pm-slowdown"
    low_kmh = 11
    name = "Afternoon traffic on West 4th Avenue"
    periods = ["pm-peak"]
    profiles = ["realistic"]
    services = ["weekday"]
    start = "2027-01-05"
    streets = ["grid-x-4"]

- Exactly one of `segments`, `streets` and `areas` (rule D17). It must cover a segment a bus route or a detour path runs on (rule D18), or it would do nothing.
- `low_kmh` and `high_kmh`: the slowed speed, 5 to 100 km/h. Equal means fixed. Different means a keyed draw per trip, day, segment and pass, once the motion is built.
- `frequency`: the share of passes slowed, 0 to 1. Leave it out to slow every pass.

A wait, `world/disruptions/waits/<id>.toml`:

    added = "2027-01-04"
    frequency = 0.8
    high_s = 75
    id = "w4th-soo-pm-wait"
    intersections = ["grid-x-4--grid-y-1"]
    low_s = 30
    name = "Long reds at West 4th Avenue and Soo Street"
    periods = ["pm-peak"]
    profiles = ["realistic"]
    services = ["weekday"]
    start = "2027-01-05"

- Exactly one of `intersections`, `streets` and `areas` (rule D17). It must cover an intersection a bus crosses mid-trip (rule D18): a corner where a trip only starts or ends never holds a bus.
- `frequency` (required): the share of passes held. `low_s` and `high_s`: how long, 0 to 300 s. A wait applies even where the typical day has no signal.

**How a record wins.** A record replaces the typical speed or signal where it matches, for the passes it affects. Between two records of one kind, the more specific wins (`segments` or `intersections`, then `streets`, then `areas`), then the first id by bytes. `periods` select by the scheduled departure of the leg, as for delays. The windows rule above holds as for every record.

**Check it before it affects anything.** Run, with the record's dates and period:

    .venv/bin/null-island traffic --route bus-7 --period pm-peak --date 2027-01-05

It prints every segment of the route with its speed and every intersection it crosses mid-trip with its wait, each with the record that decided it. Name a custom profile with `--profile <record id>` to see a record that joins no named profile yet. Read the lines back to the analyst in transit terms: "On West 4th Avenue between Soo Street and Equator Street, buses run 11 to 14 km/h on every afternoon peak pass, set by the slowdown."

**Alerts.** Congestion is not news by default. If the analyst wants one, attach an `alerts` record: it informs every bus route that uses the record's segments or intersections, route only.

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
    npx -y gitsheets check cancellations world/disruptions/cancellations/<id>.toml --fix
    npx -y gitsheets check detours world/disruptions/detours/<id>.toml --fix
    npx -y gitsheets check slowdowns world/disruptions/slowdowns/<id>.toml --fix
    npx -y gitsheets check waits world/disruptions/waits/<id>.toml --fix
    npx -y gitsheets check alerts world/disruptions/alerts/<id>.toml --fix
    .venv/bin/null-island validate
    .venv/bin/pytest

Then add pins in `tests/test_frozen_history.py`, by its rules: a **forecast** pin for a moment after the start, for every feed under each named profile it joins, and nothing else changes. Every frozen pin must hold. If a forecast pin at a moment after your start changes, put the new digest in its own commit with the reason, as [rules.md](rules.md#4-history-is-frozen) says. `test_no_record_reaches_a_frozen_pin_it_was_not_part_of` refuses a record that reaches back into pinned history.

Tests that compare `realistic` with a custom profile at a future moment (`test_realistic_from_its_start_is_not` in `tests/test_dwell_scatter.py`, `EDGES` in `tests/test_disruption.py`) need the record's id added to the custom profile on the dates it applies. `/version` and `tests/test_service.py` list it among the factors.

## Show the analyst

- Statistics with and without it: `.venv/bin/python tools/factor_stats.py --profile realistic --against dwell-scatter --date <a date in its window>`.
- Its trips: `/gtfs-rt/trip-updates?at=<a moment in a period>Z&format=json`, the `delay` of the route's trips, `CANCELED` trips and `SKIPPED` stops. For a detour, the `trip_modifications` and `shape` entities, and each detoured trip's two updates.
- A detour on a map: decode the `Shape` entity's polyline (`null_island.detours.decode_polyline`) and draw it, or check the bus in `/gtfs-rt/vehicle-positions` is on the path.
- Its alert: `/gtfs-rt/alerts?at=<a moment on or after the start>Z&format=json`.
- The record alone, before it joins a profile: `/p/<id>/?at=...&speed=60` in the viewer, or `profile=<id>` on any feed.
