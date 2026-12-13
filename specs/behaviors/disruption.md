# Behavior: the disruption framework

## Rule

A **factor** is one named source of disruption that a profile can switch on. Every factor changes only what the GTFS Realtime feeds report against the schedule. The framework gives all factors one shape:

- an **effective window** of service dates, `[start, end)`, outside which the factor does nothing,
- a **kind**, which fixes what the factor may change in the simulated timeline,
- **keyed draws** for anything random ([determinism](determinism.md#randomness-is-keyed-never-sequential)),
- one **composition order**, so several factors on one trip give one answer whatever order they are listed in.

There are two sources of factors:

- A **rule factor** is code with settings, such as [dwell scatter](dwell-scatter.md). It reaches a named profile through a dated entry in `profiles.py` ([dated entries](determinism.md#dated-entries)), and a custom profile through its name and settings.
- A **disruption record** is data: a gitsheets record under `world/disruptions/` that names where, when and how much. It reaches a named profile through its own `profiles` field, and a custom profile through its id.

Both kinds of factor share the window rule, the frozen-history rule and the composition order below.

**History is frozen.** A factor never changes what a feed said about a service date before the day the factor was added. As a testable sentence: for every disruption record `r` and every service date `D` before `r.start` (or `r.added` when there is no `start`), the feeds of every profile at every moment whose service dates are all before `r.start` are byte-identical with and without `r`.

## Applies To

The realtime state and the three GTFS Realtime feeds under every profile, the world validator, `/version`, and anyone writing a factor (the [factors skill](../../.agents/skills/null-island-factors/SKILL.md)). The GTFS Schedule feed is not changed by any factor.

## Details

### Kinds

| Kind | Source | What it changes in the timeline | Built |
|---|---|---|---|
| Dwell scatter | rule factor `dwell-scatter` | Seconds added to or taken from the dwell at each intermediate stop | Yes ([dwell-scatter.md](dwell-scatter.md)) |
| Running-time delay | `delays` records | Seconds added to the running time of chosen segments | Yes |
| Cancellation | `cancellations` records | A whole trip does not run, or chosen stops are skipped | Yes |
| Detour | `detours` records | A trip leaves its shape between two stops, skips the stops between and follows another path | No, [planned](../../plans/detours.md) |
| Service alert | `alerts` records | Nothing in the timeline. A rider-facing notice in the Alerts feed, alone or attached to a record of another kind | Yes |

Dwell scatter keeps its spec, its draws, its settings and its bytes. This framework only moves its window and composition onto the shared rules, which give the same results it gave before.

### The record sheets

Each record kind is one gitsheets sheet, declared by `.gitsheets/<sheet>.toml` like every other sheet ([format.md](../world/format.md#records)):

| Sheet | Root | Path template | Built |
|---|---|---|---|
| `delays` | `world/disruptions/delays` | `${{ id }}` | Yes |
| `alerts` | `world/disruptions/alerts` | `${{ id }}` | Yes |
| `cancellations` | `world/disruptions/cancellations` | `${{ id }}` | Yes |
| `detours` | `world/disruptions/detours` | `${{ id }}` | With its plan |

A record's `id` is its **factor name**. It follows the factor [name grammar](determinism.md#grammar) (at most 32 characters), it is unique across all four sheets, and it is not the name of a named profile or a rule factor. The id is the factor name field of every draw the record makes, so two records never share a draw.

Disruption records are not world ids: they have no `<kind>/<slug>` form and never appear in the GTFS Schedule feed.

### Fields common to every record but an attached alert

| Field | Type | Required | Rule |
|---|---|---|---|
| `id` | string | yes | the factor name, as above |
| `name` | string | yes | not empty. What an analyst would call it, for people only |
| `added` | string | yes | `YYYY-MM-DD`: the service date the record enters the world, no earlier than the day its pull request merges |
| `start` | string | no | `YYYY-MM-DD`: the first service date it applies to, no earlier than `added`. Without it, `added` |
| `end` | string | no | `YYYY-MM-DD`: the first service date it no longer applies to, after its start. Without it, open-ended |
| `profiles` | array of strings | yes | the named profiles it joins. It may be empty. Never `baseline` |
| `services` | array of strings | no | `services` ids. It applies only to trips of these services. Without it, every service |
| `periods` | array of strings | no | `periods` ids. It applies only within these periods ([below](#time-of-day)). Without it, the whole service day |

### Effective windows

- **Service dates, half open.** A record applies to a trip exactly when the trip's service date is in `[start, end)` and the trip's service is in `services` (when given). A rule factor's dated entry uses the same rule with its own `start` and `end`.
- **The time zone** is UTC (`Etc/UTC`), as for the whole world ([format.md](../world/format.md#local-time)). A service date's times count from 00:00:00Z on that date and may pass 24:00:00, as in GTFS.
- **A trip straddling midnight** follows its service date. A trip at 24:30 on 2026-12-14 belongs to 2026-12-14 and runs with every record whose window holds 2026-12-14, and without one that starts on 2026-12-15.
- **A whole service day** runs with a record or without it, never half and half, because lateness carries along a trip and into the next trip of its block, and a service date never splits a block ([determinism.md](determinism.md#dated-entries) gives the full reason).
- **No start** means the record starts on its `added` date. Unlike a rule factor's dated entry, a record has no "beginning of time": it was written on a day.

#### Time of day

Inside a service date, `periods` narrows a record to parts of the day, by the scheduled times of the schedule feed:

- A **running-time delay** applies to a segment when the segment's **scheduled departure** from its first stop is inside one of the periods, `[start, end)`. A trip straddling a period's edge gets the delay on the segments that depart inside it and not on the others.
- A **cancellation** applies to a trip when its scheduled first departure is inside one of the periods.
- A **detour** applies to a trip when its scheduled departure from the detour's first stop is inside one of the periods.
- Scheduled times decide, never actual ones, so whether a factor applies never depends on another factor's draws.

#### The frozen-history guard

1. Validation rule **D3** refuses a record whose `start` is before its `added`.
2. A pull request gives a new record an `added` no earlier than the day it merges, and never edits a record that has started, except to set or move its `end` to a date no earlier than the day it merges. A reviewer checks the date, as for dated entries today.
3. `tests/test_frozen_history.py` refuses a record that reaches a frozen pin it was not part of: for every frozen pin of a named profile pinned on day `P` at a moment on day `M`, every record in that profile with a start on or before `M` was added on or before `P`. It also checks every pinned digest, so a record that changes a pinned past fails twice.
4. There are no corrections. A past moment that was wrong stays wrong in the feed. The fix is a new record or an `end` from the day it merges. A correction would need its own rule for which pins may move, and a feed consumer could never trust a past moment again. Before the first public release, world changes keep their [one exception](determinism.md#open-questions), which does not extend to disruption records.

### Running-time delays

A `delays` record makes vehicles take longer between stops: a slow zone, a congested corridor, a speed restriction.

| Field | Type | Required | Rule |
|---|---|---|---|
| common fields | | | as above |
| `routes` | array of strings | yes | one or more line or route slugs, such as `rail-r1` or `bus-7` |
| `between` | array of 2 strings | no | two different station slugs (lines) or bus stop slugs (routes), both served by every route in `routes`. Without it, every segment of the route |
| `direction` | integer | no | `0` or `1`: only trips in that direction. Without it, both. A loop has only direction 0 |
| `low_s` | integer | yes | 0 to 900: the fewest seconds added to each segment |
| `high_s` | integer | yes | `low_s` to 900, and at least 1: the most seconds added to each segment |

**The stretch.** On a trip of a listed route in a listed direction, the stretch is the run of consecutive segments from the stop of the first `between` entry to the stop of the second, in whichever order the trip serves them. So one record covers both directions of a two-way line. A `between` stop may not be a loop's first and last stop, which is served twice. Without `between`, every segment of the trip is in the stretch.

**The draw.** For each segment `i` (from stop `i` to stop `i+1`) in the stretch whose scheduled departure is inside the record's periods:

- If `low_s == high_s`, the extra running time is `e_i = low_s`, and there is no draw.
- Otherwise there is one draw, keyed ([the key](determinism.md#the-key)) by the seed, the record id as the factor name, then:
  1. the trip id, a string,
  2. the service date, the string `YYYYMMDD`,
  3. the stop sequence of the segment's first stop, an integer (counting from 1).
- With `u` its uniform 0, `e_i = low_s + floor(u * (high_s - low_s + 1))`: a whole number of seconds, uniform from `low_s` to `high_s` inclusive. Only exact operations are used, so every language gets the same seconds.

Every other segment gets `e_i = 0`.

**Test vectors.** Computed by the reference module, `null_island.running_time`, and checked by its tests:

| Seed | Record | Trip id | Date | Stop sequence | Low | High | u0 | Seconds |
|---|---|---|---|---|---|---|---|---|
| 0 | `r1-slow-zone` | `line/rail-r1/weekday/0/073000` | `20261214` | 3 | 60 | 120 | 0.17210493118001413 | 70 |
| 1 | `r1-slow-zone` | `line/rail-r1/weekday/0/073000` | `20261214` | 3 | 60 | 120 | 0.9873414270869801 | 120 |
| 0 | `bus-7-west-congestion` | `route/bus-7/weekday/0/160000` | `20261214` | 3 | 10 | 40 | 0.980620934912125 | 40 |

**Settings.** A record has no settings but `seed`, the [factor seed override](determinism.md#factor-seed-override): `r1-slow-zone:seed=7` re-rolls that record alone.

**Bound.** The most a record adds to one trip is `high_s` times the number of its segments that can get a delay. The framework adds it to the trip's bound ([bounded computation](dwell-scatter.md#bounded-computation)), so a walk still starts at a trip that is certainly on time.

Example, `world/disruptions/delays/r1-slow-zone.toml`:

```toml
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
```

### Cancellations

A `cancellations` record takes whole trips out of service, or skips chosen stops: an operator shortage, a station closure.

| Field | Type | Required | Rule |
|---|---|---|---|
| common fields | | | as above |
| `routes` | array of strings | yes | line or route slugs |
| `direction` | integer | no | `0` or `1`: only trips in that direction. Without it, both. A loop has only direction 0 |
| `rate` | decimal | no | 0 to 1: the share of matching trips affected. Without it, `1`: every matching trip |
| `stops` | array of strings | no | station or bus stop slugs, each served once by every listed route and never its first or last stop. With it, the matching trips skip these stops and still run. Without it, the matching trips are cancelled whole |

**Which trips.** A trip **matches** a record when its route is in `routes`, its direction is `direction` (when given), its service date is in the window, its service is in `services` (when given) and its scheduled first departure is inside one of the `periods` (when given). With `stops`, a trip skips those of them it serves. A trip is chosen by these fields and the draw, never by trip id: a record names a pattern of service, not single trips.

**The draw.** When `rate` is below 1, one draw per matching trip, keyed ([the key](determinism.md#the-key)) by the seed, the record id as the factor name, then:

1. the trip id, a string,
2. the service date, the string `YYYYMMDD`.

The trip is affected when its uniform 0 is below the rate: `u0 < rate`, with `rate` read as the double nearest the decimal written. With `rate` 1 or without it there is no draw, and every matching trip is affected. So a share is the same trips at every moment of a service date, and other trips on other dates.

**Test vectors.** Computed by the reference module, `null_island.cancellations`, and checked by its tests:

| Seed | Record | Trip id | Date | u0 | Rate | Affected |
|---|---|---|---|---|---|---|
| 0 | `bus-3-operator-shortage` | `route/bus-3/weekday/0/121500` | `20261215` | 0.06747436669342655 | 0.1 | yes |
| 1 | `bus-3-operator-shortage` | `route/bus-3/weekday/0/121500` | `20261215` | 0.02096755786984328 | 0.1 | yes |
| 0 | `bus-3-operator-shortage` | `route/bus-3/weekday/0/120000` | `20261215` | 0.2790896342041713 | 0.1 | no |

**Settings.** A record has no settings but `seed`, the [factor seed override](determinism.md#factor-seed-override).

**In the timeline.**

- A **cancelled trip** has no timeline. Its block's vehicle is out of service from the actual last arrival of the trip before it that ran until `pull_out_s` before the scheduled first departure of the next trip that runs. It is parked, so it is not in VehiclePositions. It does not drive the cancelled trip's path, and it is never in a turnaround across a cancelled trip: the [in-feed rule](../feeds/gtfs-realtime.md#vehicles-in-service) puts it back only by the pull-out. It then appears at the next trip's first stop, which may be the far end of the cancelled trip. Every trip is longer than every mode's `pull_out_s`, so the vehicle is out of the feed for a while before it appears there. When no later trip of the block runs, the vehicle's day ends with the last trip that ran.
- Lateness carries into the next trip that runs, from the last trip that ran, through the whole scheduled gap between them: `c = max(0, L_n(last run) - (d_1(next) - a_n(last run)))`.
- A **skipped stop** has no dwell and is not a timepoint: the vehicle passes it without stopping, `D_i = A_i`, so its lateness after it is `L_i = α_i - w_i`, which may be below zero. The next stop it serves holds it to its scheduled departure as usual, so lateness is never below zero leaving a served stop. Arriving at the last stop it may be early. The vehicle is never `STOPPED_AT` a skipped stop. While it approaches one it is `IN_TRANSIT_TO` it, by the position table, and once past it, `IN_TRANSIT_TO` the stop after.
- **Bound.** A cancellation adds nothing to the bound. The bound of a block counts every trip as if it ran, which only overstates the carry across a cancelled trip, and a skipped stop only lowers lateness. So the resets stay sound, and a walk may still start at any of them.

**In TripUpdates.**

- A cancelled trip is listed while `t` is before its scheduled last arrival and its scheduled first departure is no more than 3,600 s after `t`. Its entity has the trip descriptor with `schedule_relationship CANCELED`, and `timestamp`. It has no `vehicle`, no `delay` and no `stop_time_update`.
- A skipped stop's update has `stop_sequence`, `stop_id` and `schedule_relationship SKIPPED`, and no `arrival` or `departure`.
- **Predictions with skipped stops.** The prediction projects as usual, with one change: the skip is known, so a skipped stop has no dwell in it. From the predicted delay `P` at the first stop not yet departed, stop by stop: a served stop is predicted to arrive at `a_i + P`, and departs at `d_i + max(0, P)`, after which `P` is `max(0, P)`. A skipped stop lowers `P` by its scheduled dwell `w_i`. The last stop arrives and departs at `a_n + P` and `d_n + P`. So a vehicle with no other factor is predicted to the second, a predicted `arrival.delay` may be below zero at the first served stop after a skipped one, and a predicted `departure.delay` at a served intermediate stop never is. Predicted times still never go backwards along a trip. The block's next trips carry `max(0, P_n - g)`, as for every factor.

**What the vehicle's block does next**, in short: the trips before a cancelled trip run as they would, the vehicle leaves the feed when the last of them ends, and the next trip that runs starts from its own first stop at its own scheduled time, with only the carry above. A cancelled trip leaves a gap in service, and nothing covers it.

Example, `world/disruptions/cancellations/bus-3-operator-shortage.toml`:

```toml
added = "2026-12-13"
id = "bus-3-operator-shortage"
name = "Midday trips dropped for operator shortage"
periods = ["midday"]
profiles = ["realistic"]
rate = 0.1
routes = ["bus-3"]
services = ["weekday"]
start = "2026-12-15"
```

Example with `stops`, `world/disruptions/cancellations/r2-bridgehead-closure.toml`:

```toml
added = "2026-12-13"
end = "2026-12-19"
id = "r2-bridgehead-closure"
name = "Bridgehead station closed for platform repairs"
profiles = ["realistic"]
routes = ["rail-r2"]
start = "2026-12-15"
stops = ["bridgehead"]
```

### Detours

A `detours` record sends trips off their shape between two stops. Not built yet. This is its design.

| Field | Type | Required | Rule |
|---|---|---|---|
| common fields | | | as above |
| `route` | string | yes | one line or route slug |
| `direction` | integer | no | `0` or `1`. Without it, both, with the path reversed for direction 1 |
| `leave` | string | yes | the station or stop slug where trips leave the shape |
| `rejoin` | string | yes | the station or stop slug where trips rejoin it, later than `leave` in direction 0 |
| `path` | string | yes | the id of a `detour/<slug>` feature in `world/detours.geojson`: a LineString from the `leave` stop to the `rejoin` stop, within 3 m of each, on land, in [canonical form](../world/format.md#canonical-geojson-form) |

**In the timeline.** The stops strictly between `leave` and `rejoin` are skipped, as for a cancellation's `stops`. The segments between them are replaced by one segment along the path, whose scheduled running time is the path's length by [the distance rule](../world/format.md#the-distance-rule) divided by the mode's `speed_kmh`, rounded half up. The difference from the scheduled time from `leave` to `rejoin` (which includes the skipped dwells) is added as running time, and may be negative: a shorter detour runs ahead and the `rejoin` stop holds it to its schedule. A detour makes no draws.

Example:

```toml
added = "2027-01-04"
end = "2027-01-18"
id = "bus-2-water-main"
leave = "bus-0021"
name = "Water main work on North Shore Road"
path = "detour/bus-2-water-main"
profiles = ["realistic"]
rejoin = "bus-0024"
route = "bus-2"
start = "2027-01-05"
```

### Service alerts

An `alerts` record is a rider-facing notice. It changes nothing in the timeline.

| Field | Type | Required | Rule |
|---|---|---|---|
| `id` | string | yes | as for every record |
| `attach` | string | no | the id of a `delays`, `cancellations` or `detours` record. With it, the alert is **attached** |
| `cause` | string | yes | a GTFS Realtime `Alert.Cause` name: `UNKNOWN_CAUSE`, `OTHER_CAUSE`, `TECHNICAL_PROBLEM`, `STRIKE`, `DEMONSTRATION`, `ACCIDENT`, `HOLIDAY`, `WEATHER`, `MAINTENANCE`, `CONSTRUCTION`, `POLICE_ACTIVITY` or `MEDICAL_EMERGENCY` |
| `effect` | string | yes | a GTFS Realtime `Alert.Effect` name: `NO_SERVICE`, `REDUCED_SERVICE`, `SIGNIFICANT_DELAYS`, `DETOUR`, `ADDITIONAL_SERVICE`, `MODIFIED_SERVICE`, `OTHER_EFFECT`, `UNKNOWN_EFFECT`, `STOP_MOVED`, `NO_EFFECT` or `ACCESSIBILITY_ISSUE` |
| `header` | string | yes | 1 to 120 characters, the one-line notice |
| `description` | string | yes | 1 to 1,000 characters |
| `url` | string | no | `https://` and at most 200 characters |
| `routes` | array of strings | no | informed routes, line or route slugs |
| `stops` | array of strings | no | informed stations or bus stops, slugs |
| `name`, `added`, `start`, `end`, `profiles`, `services`, `periods` | | standalone only | the common fields. A standalone alert must have `name`, `added`, `profiles` and at least one of `routes` and `stops` |

**Attached.** An attached alert has none of the common fields: it takes its window, profiles, services and periods from its record, and is on exactly when its record is on. A record has at most one attached alert. Without `routes` and `stops`, its informed entities come from its record (below).

**Informed entities.** One `EntitySelector` per informed route, with `route_id` only, in `route_id` order. Then, for an attached alert whose record has a stretch (`between`, `stops`, or a detour's skipped stops), one selector per route and stop in it, with `route_id` and `stop_id` (the platform's stop id for a line, such as `station/peak-hour/rail-r1`), in route then trip order of direction 0. An attached alert whose record is a cancellation with `stops` has no route-only selector unless it gives its own `routes` or `stops`: the route still runs, and a route-only selector would tell riders it does not. Its `NO_SERVICE` then means no service at those stops on those routes. A standalone alert's `stops` give one selector per stop with `stop_id` only, a platform per line serving the station, in `stop_id` order. Every id is one the schedule feed has.

**Active periods.** An alert's **windows** are, for each service date `D` in its window whose service matches:

- with `periods`, each period `p`: the instants `[D + p.start, D + p.end)`,
- without `periods`, the service day: `[D + 00:00:00, D + span)`, where `span` is the latest `end` of any `periods` record (25:00:00 today), so a service day covers its trips after midnight.

Each window is listed as it is. Windows of consecutive service dates without `periods` overlap by the hour after midnight, which GTFS Realtime allows.

- An alert is in the Alerts feed at `t` when `t` is at or after 00:00:00 on its start date and at least one of its windows ends after `t` and starts before `t + 604800` (seven days). It is never shown before its start date, so it never reaches a past that was frozen without it.
- Its `active_period` lists those windows, in order, each as `start` and `end` in Unix seconds. An alert with no `services` and no `periods` instead has one active period, from 00:00:00 on its start date to `span` after the start of its last service date, with no `end` when it is open-ended.
- So between two peak windows an alert stays in the feed, listing the windows to come, and a consumer reads from the active periods whether it is in force now.

**Text.** `header_text`, `description_text` and `url` are `TranslatedString`s with one translation, language `en`. The entity id is the alert's record id. Entities are sorted by id, as in every feed.

Example, attached, `world/disruptions/alerts/r1-slow-zone-alert.toml`:

```toml
attach = "r1-slow-zone"
cause = "MAINTENANCE"
description = "Track work through January. On weekdays from 7:00 to 9:30 and from 15:30 to 18:30, trains run slowly between Transfer Hill and Peak Hour. Allow up to 2 extra minutes."
effect = "SIGNIFICANT_DELAYS"
header = "Headway Line: slow zone between Transfer Hill and Peak Hour in the weekday peaks"
id = "r1-slow-zone-alert"
```

Example, standalone:

```toml
added = "2026-12-20"
cause = "HOLIDAY"
description = "Trains and buses run on the usual weekday schedule on 31 December. Expect crowds downtown after 22:00."
effect = "OTHER_EFFECT"
end = "2027-01-01"
header = "New Year's Eve: normal service, busy evening"
id = "new-years-eve-notice"
name = "New Year's Eve rider notice"
profiles = ["realistic"]
routes = ["subway-c", "subway-v"]
start = "2026-12-31"
```

### How profiles pick factors

- A **named profile** is its dated entries of rule factors in `profiles.py`, and every disruption record that lists it in `profiles`, each within its window. `baseline` has neither and makes no draws: it stays the schedule exactly.
- A **custom profile** names rule factors and record ids directly: `dwell-scatter,r1-slow-zone`. A rule factor it names is on for all time, as [determinism.md](determinism.md#profiles) says. A record it names is on within the record's own window, because the window is part of what the disruption is. An attached alert cannot be named alone: it comes with its record.
- `/version` lists the record ids among `factors` and each named profile's records among its entries, as `{"factor": id, "settings": {}, "start": start, "end": end}` after the rule factors' entries, in id order ([endpoints](../api/endpoints.md#version)).

**The seed.** Every draw's key starts with the factor's seed (the request's seed, or the factor's `seed` override) and the factor's name: `dwell-scatter` for dwell scatter, the record id for a record. Then each kind's own fields:

| Kind | Fields after seed and name |
|---|---|
| Dwell scatter | trip id, service date, stop sequence ([dwell-scatter.md](dwell-scatter.md#the-draws)) |
| Running-time delay | trip id, service date, stop sequence of the segment's first stop |
| Cancellation | trip id, service date |
| Detour | no draws |
| Service alert | no draws |

### Composition

When several factors apply to one trip on one service date, the framework applies them in this order. Within one step the result does not depend on the order of the factors, because each step either takes the first in a fixed order or adds whole seconds.

1. **Windows.** Each factor is on or off for the trip's service date, its service and (per segment or trip) its periods.
2. **Trip status.** If any cancellation cancels the trip whole, the trip is cancelled and steps 3 to 6 do nothing for it. The other factors' draws for it are still what their keys say, but they change nothing.
3. **Stops.** A stop skipped by any cancellation or detour is skipped.
4. **Path.** If several detours apply, the one whose id is first by bytes is taken and the others do nothing for this trip.
5. **Running time.** Each segment's extra running time is the sum of every running-time delay's `e_i` on it, plus a detour's difference on its replacement segment. A delay on a segment that a detour replaces does nothing.
6. **Dwell.** Each served intermediate stop's dwell deviation is the sum of every dwell factor's `δ_i`. A skipped stop has no dwell.
7. **Lateness.** One rule turns the sums into the actual timeline (below).

Alerts are computed apart from the timeline: an attached alert shows whenever its record is on, even for a trip that a cancellation has taken away.

#### The actual timeline

For a trip with stops `i = 1..n`, scheduled arrival `a_i`, departure `d_i`, scheduled dwell `w_i = d_i - a_i`, extra running time `e_i` on the segment from stop `i` to `i+1` and dwell deviation `δ_i`, the lateness arriving at stop `i` is `α_i` and leaving it `L_i`:

- `L_1 = c`, the lateness carried in ([dwell-scatter.md](dwell-scatter.md#propagation)): `c = max(0, L_n(previous trip) - g)`, with `g` the scheduled layover.
- `α_(i+1) = L_i + e_i`. The vehicle arrives as late as it left, plus the extra running time.
- At an intermediate stop, `L_i = max(0, α_i + max(δ_i, -w_i))`. No departure is ever before its scheduled time.
- At a skipped stop, `L_i = α_i - w_i`: it passes without stopping, `D_i = A_i` ([cancellations](#cancellations)).
- At the last stop, `L_n = α_n`.
- `A_i = a_i + α_i` and `D_i = d_i + L_i`. At the first stop `A_1 = D_1`.

With every `e_i = 0` this is the propagation of [dwell scatter](dwell-scatter.md#propagation), term for term. With every `δ_i = 0` and `c = 0` the lateness only grows along the stretch and stays flat after it.

**Recovery.** Within a trip, lateness from a running-time delay recovers only by short dwells, when dwell scatter is on. It recovers at the terminal: the scheduled layover absorbs it, up to the layover, and the rest carries into the next trip of the block. Nothing carries across service dates. There is no early running.

### What each kind does to each feed

| Kind | TripUpdates | VehiclePositions | Alerts | Schedule |
|---|---|---|---|---|
| Dwell scatter | Delays from its predictions ([dwell-scatter.md](dwell-scatter.md#predictions)) | Late vehicles, stopped longer or shorter | Nothing | Unchanged |
| Running-time delay | Non-zero `delay`, `arrival.delay` and `departure.delay`, carried down the trip and into the block's next trip | Vehicles crawl: in transit for longer between the affected stops, at lower speed | Nothing, unless an alert is attached | Unchanged |
| Cancellation | Whole trip: `schedule_relationship CANCELED`, no `stop_time_update`, listed until its scheduled last arrival. Skipped stops: those updates `SKIPPED` with no times, and the times after them without the skipped dwell | The vehicle is not in the feed from the end of the trip before a cancelled one until the pull-out of the next trip that runs. It passes a skipped stop and is never `STOPPED_AT` it | Nothing, unless attached | Unchanged |
| Detour | Skipped stops `SKIPPED`. Times at later stops carry the detour's difference | The vehicle is drawn along the detour path between `leave` and `rejoin`, `IN_TRANSIT_TO` the `rejoin` stop | Nothing, unless attached | Unchanged |
| Service alert | Nothing | Nothing | One entity, with cause, effect, informed entities, active periods and text | Unchanged |

The rules shared by all kinds:

- **TripUpdates** keeps its window: every trip whose vehicle has not finished it and whose scheduled first departure is no more than 3,600 s after `t` ([under a factor](../feeds/gtfs-realtime.md#under-a-factor)). A cancelled trip is listed while `t` is before its scheduled last arrival.
- **Predictions project, never prophesy** ([dwell-scatter.md](dwell-scatter.md#predictions)). The predicted delay `P` is the lateness the vehicle has now, carried forward with scheduled dwells and running times, and through layovers to the block's next trips (`P_j = max(0, P_(j-1) - g_j)`). One addition for running time: **in transit** from stop `k` to `k+1`, `P = α_(k+1) = L_k + e_k`. The vehicle is already crawling on that segment and its speed says so, so its arrival at the next stop is exact. Extra running time on segments it has not reached is not predicted.
- **VehiclePositions** reads the actual timeline ([under a factor](../feeds/gtfs-realtime.md#under-a-factor)): between `D_k` and `A_(k+1)` the vehicle moves along the shape at constant speed `(s_(k+1) - s_k) / (A_(k+1) - D_k)`. So a vehicle is where its trip update says it is: in transit to the stop of its first update, which is predicted to the second.
- **Vehicles not in service are excluded** from VehiclePositions, as today: the model keeps them, the output drops them.
- **The Schedule feed** is the same under every profile. A disruption record changes no trip, stop time or shape. Its file is under `world/`, so the schedule's `feed_version`, a digest of every world file ([feed_info.txt](../feeds/gtfs-schedule.md#feed_infotxt)), changes when a record is added, and nothing else in the zip does. Anything that changes the timetable itself is a world change, not a factor.

### Validation

`null-island validate` checks these rules with the rest of [validation.md](../world/validation.md#disruptions):

| Code | Rule |
|---|---|
| D1 | Every record id is a factor name, at most 32 characters, unique across the disruption sheets, and not the name of a named profile or a rule factor. |
| D2 | `added`, `start` and `end` are real dates `YYYY-MM-DD`. |
| D3 | `start` is not before `added`, and `end` is after the start (or after `added` when there is no `start`). |
| D4 | Every name in `profiles` is a named profile other than `baseline`, and none is listed twice. |
| D5 | Every name in `routes`, `services`, `periods` and `stops` names an existing record, with no repeats. |
| D6 | `between` names two different stations or stops, each served once by every listed route (so not a loop's first and last stop). A cancellation's `stops` are each served once by every listed route and are none of its first or last stops. A loop takes no `direction` 1. |
| D7 | `low_s` is not more than `high_s`. |
| D8 | An alert's `attach` names an existing `delays`, `cancellations` or `detours` record, and no record has two alerts. An attached alert has none of `name`, `added`, `start`, `end`, `profiles`, `services` and `periods`. A standalone alert has `name`, `added` and `profiles`, and at least one route or stop. |

The sheet schemas check types, required fields, ranges and the cause and effect names (R3).

### What the map viewer needs

Nothing for running-time delays: vehicles already move on the feeds' timeline. Follow-on work, in the [viewer plan](../../plans/disruption-viewer.md):

- an alert list, from `/gtfs-rt/alerts`, with the routes it informs highlighted,
- a cancelled trip shown as missing (no vehicle), and skipped stops marked on the vehicle's info,
- a detour path drawn while it is in force, from a new `/world/detours.geojson`.

## Principles

**Inherited**
- [Deterministic](../principles.md#deterministic): every random number is a keyed draw, and composition is a fixed order of sums and maxima.
- [Perfect first](../principles.md#perfect-first): `baseline` has no entries and no records, and validation forbids a record in it.
- [Display only](../principles.md#display-only): a profile chooses which disruptions are reported, and the world and the schedule stay one.
- [Legible over realistic](../principles.md#legible-over-realistic): a record says where, when and how much in plain fields, and a person can recompute any delay from the draws.
- [One source of truth](../principles.md#one-source-of-truth): disruptions are records in the world tree, changed by pull request like stops and headways.

**Local**
- **Data before code.** A disruption that is "this place, these hours, this much" is a record, not a new factor in code. Write code only for a new kind.
- **Fix forward.** A wrong past stays in the feed. New records and new ends start no earlier than the day they merge.
- **Scheduled times select, actual times report.** Whether a factor applies is decided on the schedule, so no factor's choice depends on another's draws.

## Open questions

1. **How the world changes without rewriting history.** This spec settles the rule for factors only: a factor starts no earlier than the day it is added and never edits its past. It does not settle world changes: a new stop, a new route or a new timetable still changes past output under every profile, `baseline` included, which the [pre-release exception](determinism.md#open-questions) allows today. Recommendation, not decided: after the first public release, a change to service takes effect from a service date, using the schedule's own calendar. A new timetable is a new `services` record whose `start_date` is the effective date, and the old service gets an `end_date` the day before, so the zip keeps the old trips for the old dates. Stops, stations and routes are only added, never removed or moved while a service uses them, and a change to a stop list or alignment becomes a new route pattern under the new service. The frozen pins then hold across world changes, at the cost of a bigger zip and a model that can hold two patterns per route.
2. **`feed_version` and disruption records.** Adding a record changes the zip's `feed_version` and nothing else in it. Recommendation: keep it so, because `feed_version` is in every realtime `ETag` and a record changes realtime answers. The other choice is to leave `world/disruptions/` out of the digest and add a second version to the `ETag`.
3. **Predictions of known delays ahead.** A slow zone is published, so a real prediction system might add it to the stops beyond it. Recommendation: keep predictions projected for now, as dwell scatter does, and revisit with detours, whose path is known.
4. **Detour shapes in the realtime feeds.** GTFS Realtime can carry a new shape (`TripProperties.shape_id` and the `Shape` entity), but those ids would not be in the schedule feed. Recommendation: publish detour paths in `/world/detours.geojson` for the viewer and keep realtime ids to the schedule's until validators support the new fields.
5. **Free hours.** `periods` is the only way to narrow a record within a day. Recommendation: keep it until an analyst needs a window that no period fits, then add `from` and `to` times.
6. **Checking `added` by machine.** A reviewer checks that `added` is no earlier than the merge day. Recommendation: a small CI check that a record new to the branch has an `added` no earlier than the date CI runs, in a follow-up.
7. **Shared incidents.** A signal failure that holds every train through a segment for a time, with queueing behind, is a delay shared by vehicles. Recommendation: a separate kind keyed by segment and time window, with its own bound, after cancellations.
