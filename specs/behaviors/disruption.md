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

**Traffic** is a disruption-family factor input too ([traffic](traffic.md)). Its `slowdowns` and `waits` records are disruption records with the common fields, windows and guard of every record, and its typical day reaches `realistic` as the `traffic` rule factor. The owner's ruling of 2026-12-13 sets their scope: "I don't think we want to get into actually simulating traffic and queuing, those can just be baked into factor inputs that can apply slowdowns to segments and waits to intersections with durations+frequencies". Their records are read, windowed, picked by profiles, checked and can carry an attached alert. They act on bus deadheads ([factors on a deadhead](non-revenue.md#factors-on-a-deadhead), built by `vehicle-day`). What they do to trips is planned. [traffic.md](traffic.md#what-is-built) says which plan builds each part.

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
| Detour | `detours` records | A bus trip leaves its shape after one stop, follows another path, does not serve the stops before it rejoins, may serve replacement stops (existing bus stops or temporary stops), and runs later by a set delay | Yes |
| Service alert | `alerts` records | Nothing in the timeline. A rider-facing notice in the Alerts feed, alone or attached to a record of another kind | Yes |
| Typical traffic | rule factor `traffic` | A bus leg's running time from its segments' typical speeds and its signals' typical waits ([traffic](traffic.md#the-motion-model)) | No |
| Slowdown | `slowdowns` records | The speed of buses on chosen street segments, for a share of passes ([traffic](traffic.md#the-factor-inputs-slowdowns-and-waits)) | The records: read, windowed, picked, checked and alerted, and on bus deadheads ([factors on a deadhead](non-revenue.md#factors-on-a-deadhead)). Not yet on trips |
| Wait | `waits` records | A wait at chosen intersections, for a share of passes ([traffic](traffic.md#the-factor-inputs-slowdowns-and-waits)) | As for slowdowns |

Dwell scatter keeps its spec, its draws, its settings and its bytes. This framework only moves its window and composition onto the shared rules, which give the same results it gave before.

### The record sheets

Each record kind is one gitsheets sheet, declared by `.gitsheets/<sheet>.toml` like every other sheet ([format.md](../world/format.md#records)):

| Sheet | Root | Path template | Built |
|---|---|---|---|
| `delays` | `world/disruptions/delays` | `${{ id }}` | Yes |
| `alerts` | `world/disruptions/alerts` | `${{ id }}` | Yes |
| `cancellations` | `world/disruptions/cancellations` | `${{ id }}` | Yes |
| `detours` | `world/disruptions/detours` | `${{ id }}` | Yes |
| `slowdowns` | `world/disruptions/slowdowns` | `${{ id }}` | Yes |
| `waits` | `world/disruptions/waits` | `${{ id }}` | Yes |

A record's `id` is its **factor name**. It follows the factor [name grammar](determinism.md#grammar) (at most 32 characters), it is unique across all the disruption sheets, and it is not the name of a named profile or a rule factor. The id is the factor name field of every draw the record makes, so two records never share a draw.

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
- A **detour** applies to a trip when its scheduled departure from the stop where it leaves its shape is inside one of the periods.
- Scheduled times decide, never actual ones, so whether a factor applies never depends on another factor's draws.

#### The frozen-history guard

1. Validation rule **D3** refuses a record whose `start` is before its `added`.
2. A pull request gives a new record an `added` no earlier than the day it merges, and never edits a record that has started, except to set or move its `end` to a date no earlier than the day it merges. A reviewer checks the date, as for dated entries today.
3. `tests/test_frozen_history.py` refuses a record that reaches a frozen pin it was not part of: for every frozen pin of a named profile pinned on day `P` at a moment on day `M`, every record in that profile with a start on or before `M` was added on or before `P`. It also checks every pinned digest, so a record that changes a pinned past fails twice.
4. There are no corrections. A past moment that was wrong stays wrong in the feed. The fix is a new record or an `end` from the day it merges. A correction would need its own rule for which pins may move, and a feed consumer could never trust a past moment again. Before the first public release, world changes keep their [one exception](determinism.md#open-questions), which does not extend to disruption records.
5. **The world-building phase.** On 2026-12-13 the project owner ruled that the project is in a world-building phase: history may be changed where that keeps building fast, and the rule will be tightened after a first stable version ([determinism](determinism.md#the-world-building-phase)). The guard, rule D3 and the pins stay as they are, because they still catch accidents. The ruling changes what a pull request may do on purpose, not what the tests check by default.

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

**On a deadhead.** A record adds its seconds to each leg of its stretch that a pull-out, pull-in or reposition runs end to end, in the deadhead's own period, with the draw keyed by the deadhead and the leg's first stop instead of the trip and the stop sequence ([factors on a deadhead](non-revenue.md#factors-on-a-deadhead)). A train runs `r1-slow-zone` from Transfer Hill to Peak Hour on its way between Bearing Yard and Headway Heights.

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

**What the vehicle's block does next**, in short: the trips before a cancelled trip run as they would, the vehicle leaves the feed when the last of them ends, and the next trip that runs starts from its own first stop at its own scheduled time, with only the carry above. A cancelled trip leaves a gap in service, and nothing covers it. Since `vehicle-day` the vehicle repositions in that gap to the next trip's first stop, or pulls in to its depot when the gap is long enough, out of the feed either way, and arrives by the moment above ([non-revenue movement](non-revenue.md#what-each-public-feed-shows)).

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

A `detours` record sends bus trips off their shape for a stretch: a street closure, a water main repair, a parade. It follows the GTFS Realtime **trip modifications** model ([the specification](https://gtfs.org/documentation/realtime/feed-entities/trip-modifications/)): each detoured trip becomes a **modified trip** with a new shape, fewer stops, perhaps replacement stops, and later times after the detour.

`TripModifications`, `Shape` and `Stop` are **experimental** in the GTFS Realtime specification and may change. This project carries them on purpose, so tools can be developed against a feed that has them. If the specification changes them, this spec follows.

| Field | Type | Required | Rule |
|---|---|---|---|
| common fields | | | as above |
| `route` | string | yes | one bus route slug, such as `bus-7` |
| `direction` | integer | no | `0` or `1`: only trips in that direction. Without it, both, with the path reversed for direction 1. A loop has only direction 0 |
| `leave` | string | yes | the bus stop where trips in direction 0 leave their shape. It is served, and it is the **reference stop** of the modification |
| `rejoin` | string | yes | the bus stop where trips in direction 0 rejoin their shape: the first time the trip serves it after `leave`. At least one stop lies strictly between the two |
| `path` | array of `[lon, lat]` | yes | the street path the bus follows from `leave` to `rejoin` in direction 0, at least two points, coordinates rounded to 5 decimals. It starts within 3 m of the `leave` stop and ends within 3 m of the `rejoin` stop, and runs along streets of the base map ([D11](#validation)) |
| `delay_s` | integer | yes | 0 to 1,800: the seconds the detour adds to every stop from `rejoin` on, the modification's `propagated_modification_delay` |
| `replacements` | array of tables | no | the replacement stops, in the order the trip serves them, each an **existing stop** or a **temporary stop** ([below](#replacement-stops)). With it, `direction` is required, because the stops and times are for one direction |

In direction 1 the trip meets `rejoin` first: it leaves its shape there, follows the path reversed, and rejoins at `leave`. A record without `direction` on a two-way route covers both.

#### Replacement stops

A replacement stop is a stop the modified trip serves on the path. The specification says a `ReplacementStop`'s `stop_id` "May refer to a new stop added using a GTFS-RT `Stop` message in the same GTFS-RT feed, or to an existing stop defined in the (CSV) GTFS feed's `stops.txt`." So a replacement is one of two kinds:

| Field | Type | Kind | Rule |
|---|---|---|---|
| `stop` | string | existing | a bus stop slug, such as `bus-0047`: a stop the route does not serve, within 3 m of the path |
| `temporary` | string | temporary | a slug in the factor [name grammar](determinism.md#grammar), at most 32 characters, unique within the record. It names a stop that exists only while the detour does |
| `name` | string | temporary, required | 1 to 100 characters, the name riders see, such as `Temporary stop: West 5th Avenue at Equator Street` |
| `lat`, `lon` | number | temporary, required | where riders board. 5 decimals, on land, within 3 m of the path, within 10 m of a road of the base map, and more than 3 m from every bus stop of the world (an existing stop there is named by `stop` instead) |
| `travel_s` | integer | either, optional | 1 to 7,200: its scheduled arrival in seconds after the scheduled arrival at the stop where the trip leaves its shape (`leave` in direction 0, `rejoin` in direction 1). Without it, derived as below |

A replacement has exactly one of `stop` and `temporary`. It has `name`, `lat` and `lon` exactly when it has `temporary`.

**A temporary stop** is a bus stop that is not in the schedule feed. It is the realtime `Stop` entity of the specification, which "Represents a new Stop added to the feed dynamically", and whose `stop_id` "Must be different than any `stop_id` defined in the (CSV) GTFS."

- Its `stop_id` is `temporary/<record id>/<temporary>`, for example `temporary/bus-7-west-4th-closure/west-5th-at-equator`. Every schedule `stop_id` starts with `stop/` or `station/` ([stops.txt](../feeds/gtfs-schedule.md#stopstxt)), so no temporary `stop_id` can equal one. Two temporary stops never share one, because record ids are unique and a slug is unique within its record. The id depends only on the record, so it is the same at every moment.
- It is not a world id, and it never appears in the GTFS Schedule feed.
- It is a routable stop. The specification: "The location type of the new stop is `0` (routable stop)", and a replacement stop "MUST have `location_type=0` (routable stops)."

**The travel time.** The specification defines `travel_time_to_stop` as "The difference in seconds between the arrival time at this stop and the arrival time at the reference stop. The reference stop is the stop prior to start_stop_selector." It "MUST be monotonically increasing". A producer may leave it out ("consumers MAY interpolate or infer"), but this project always gives it, so every consumer reads the same times. A replacement without `travel_s` gets one derived from the path and the mode's speed, by the rule the schedule uses for its own [running times](../world/service.md#stop-times):

    travel_s = w_L + round_half_up(m / v)

Here `w_L` is the scheduled dwell at the stop where the trip leaves its shape, `m` is the metres along the path, in the direction's order, from its first point to the point of the path nearest the stop, by [the distance rule](../world/format.md#the-distance-rule), and `v` is the mode's `speed_kmh` in metres per second. So an author gives only where the stop is, and the bus reaches it at the mode's speed. Rule D12 checks the times, given or derived.

**No dwell.** The specification: "The `departure_time` always equals the `arrival_time`." So a replacement stop of either kind has no scheduled dwell, and none in the timeline either. The bus arrives and departs in the same second. The feeds cannot carry a dwell there, so this project does not invent one.

**Which trips.** A trip is **detoured** by a record when its route is `route`, its direction is `direction` (when given), its service date is in the window, its service is in `services` (when given), and its scheduled departure from the stop where it leaves its shape is inside one of the `periods` (when given). A record names a pattern of service, never single trips, and makes no draws. At most one detour applies to a trip on a service date: validation refuses two detours on one route whose windows can share a date (rule D13), because the specification says "On any given service date, a trip MUST NOT be assigned to more than one `TripModifications` object."

**The modified trip.** For a detoured trip with stops `i = 1..n`, the stop where it leaves its shape `L` and the stop where it rejoins `R` (`L < R - 1`), the modified trip is the trip with the stops `L+1 .. R-1` taken out, the replacement stops put in their place, and new times, exactly as the specification builds it from the `TripModifications` entity below:

- Stops `1..L` keep their scheduled times.
- Replacement stop `k` arrives and departs at `a_L + travel_s_k`, with `travel_s_k` given or derived. The specification: "The `departure_time` always equals the `arrival_time`." So a replacement stop has no scheduled dwell.
- Stops `R..n` keep their scheduled times plus `delay_s`.
- Stop sequences are `1` to `m`, the modified trip's own numbering. The specification: "`stop_sequence` for all stop times are replaced by a new value of 1 to n."
- The **modified shape** is the trip's shape up to the point at the `leave` stop's distance, then the path, then the trip's shape from the point at the `rejoin` stop's distance. Each stop's distance along it is its distance along the trip's shape before `L`, its distance along the path (the nearest point, plus the length before the path) for a replacement stop, and its distance minus the shape it no longer drives plus the path for a stop from `R` on, each with one decimal as `stop_times.txt` writes distances.

The stops `L+1 .. R-1` are not served. They are not skipped stops of the modified trip: they are not in it.

**Settings.** A record has no settings, and no draws, so its `seed` override does nothing.

**In the timeline.** A detoured trip runs as its modified trip: the [actual timeline](#the-actual-timeline) is computed over the modified trip's stops and scheduled times. So lateness is measured against the modified schedule. Its first stop is the trip's first stop, so a detour never moves a trip's first departure.

- Dwell scatter draws for a stop of the trip with the stop's original stop sequence, so a detour changes no draw. A replacement stop has no dwell and no draw.
- A running-time delay applies to a segment of the modified trip that is a segment of the original trip, with the original segment's seconds. A delay on a segment that the detour replaces does nothing.
- A stop skipped by a cancellation is skipped in the modified trip too, if it is still in it.
- Between `D_L` and `A_R` the vehicle moves along the path, at constant speed between consecutive stops of the modified trip, by the [position table](../feeds/gtfs-realtime.md#position-along-a-trip) over the modified shape. So its position is on the path.
- **Bound.** A detour adds `delay_s` to the bound of each trip it can detour, because the actual times of a detoured trip are later than the original schedule by up to `delay_s` plus its lateness against the modified schedule. Its other factors' bounds are unchanged.

**In TripUpdates.** The trip updates feed carries, for every detour in force or coming within seven days, one `TripModifications` entity and one `Shape` entity per direction it covers, one `Stop` entity per temporary stop, and for every detoured trip in the TripUpdates window two `TripUpdate` entities. The specification's [linkage rules](https://gtfs.org/documentation/realtime/feed-entities/trip-modifications/#linkage-to-tripupdates) decide each choice:

- **The feed.** `TripModifications` and `Shape` entities are in the TripUpdates feed. The specification says the three kinds of data "can be combined witin a single realtime feed", a `ModifiedTripSelector`'s `modifications_id` is "The 'id' from the `FeedEntity` in which the contained `TripModifications` object affects this trip", and `SelectedTrips.shape_id` "May refer to a new shape added using a `Shape` message in the same GTFS-RT feed". A consumer that reads the trip updates feed therefore finds every id it needs in the same message. There is no separate endpoint: it would hold entities that the trip updates refer to from another message.
- **`TripModifications`**, entity id `<record id>/<direction>`, for example `bus-7-east-4th-closure/0`:
  - `selected_trips`: one `SelectedTrips`, with `trip_ids` the detoured trips of that direction whose service runs on at least one of the `service_dates`, sorted by bytes, and `shape_id` the modified shape's id.
  - `service_dates`: every service date in the window, whose service matches, from the earliest service date whose blocks can still be on the road at `t` ([vehicles in service](../feeds/gtfs-realtime.md#vehicles-in-service)) to the last that starts before `t + 604800`, as `YYYYMMDD`. The specification: "Producers SHOULD only transmit detours occurring within the next week." The entity is in the feed only from 00:00:00 on the record's start date, as an alert is, so it never reaches a past frozen without it.
  - No `start_times`: no trip is frequency based.
  - `modifications`: one `Modification`, with `start_stop_selector` the first stop not served (`stop_sequence` and `stop_id`), `end_stop_selector` the last one, `propagated_modification_delay` the `delay_s`, `replacement_stops` each with `stop_id` (`stop/<slug>` for an existing stop, the temporary `stop_id` for a temporary one) and `travel_time_to_stop` the `travel_s`, given or derived, `service_alert_id` the attached alert's entity id, and `last_modified_time` 00:00:00Z on the record's `added` date. The specification: "The stop selector of the first stop_time of the original trip that is to be affected by this modification", "The selection is inclusive", and `travel_time_to_stop` is "The difference in seconds between the arrival time at this stop and the arrival time at the reference stop. The reference stop is the stop prior to start_stop_selector."
  - `last_modified_time` is "the moment when the modification has last been changed". A record is changed after it starts only to set its `end`, which changes `service_dates` and not the `Modification`, so its `added` date is that moment, it is the same at every `t`, and it is never after `t`.
- **`Shape`**, entity id equal to its `shape_id`, `<route_id>/<direction>/<record id>`, for example `route/bus-7/0/bus-7-east-4th-closure`. It differs from every schedule `shape_id`, which is `<route_id>/<direction>`: the specification says a realtime shape id "Must be different than any shape_id defined in the (CSV) GTFS." `encoded_polyline` is the whole modified shape, not only the path, because the polyline must "represent the full shape of the trip where it's used". It is encoded by [Google's polyline algorithm](https://developers.google.com/maps/documentation/utilities/polylinealgorithm) at precision 5 (1e-5 degrees), the world's own coordinate precision, from the modified shape's points rounded half away from zero to 5 decimals, with consecutive equal points written once.
- **`Stop`**, entity id equal to its `stop_id`, for example `temporary/bus-7-west-4th-closure/west-5th-at-equator`, one per temporary stop of a detour whose `TripModifications` entity is in the feed. It is in the same feed because the `ReplacementStop` names "a new stop added using a GTFS-RT `Stop` message in the same GTFS-RT feed", The next sentence reads "If it refers to a `Shape` entity in the real-time feed, the value of this field should be the one of the `stop_id` inside the entity, and _not_ the `id` of `FeedEntity`", where `Shape` plainly means `Stop`. The two ids are equal here, so either reading finds the stop. Its fields are those `stops.txt` gives a bus stop in the schedule ([stops.txt](../feeds/gtfs-schedule.md#stopstxt)), the ones the specification marks required: `stop_id`, `stop_name` (a `TranslatedString` with one translation, language `en`), `stop_lat` and `stop_lon` (the record's `lat` and `lon`, as the proto's 32-bit `float`, within 0.1 m of them). No other field is set: the specification gives `Stop` no `location_type`, because the new stop is always routable, and a bus stop of the schedule has no code, description, zone, parent or platform.
- **The modified trip's `TripUpdate`**, entity id `<trip_id>@<start_date>/<record id>`. Its `trip` has only `modified_trip` (`modifications_id` the `TripModifications` entity id, `affected_trip_id` the trip id, `start_date` the service date) and `schedule_relationship SCHEDULED`. The specification: "When providing a `ModifiedTripSelector`, the `trip_id`, `route_id`, `direction_id`, `start_time`, `start_date` fields of the `TripDescriptor` MUST be left empty." Its `vehicle`, `timestamp` and `delay` are as for every TripUpdate, `delay` against the modified schedule. One `stop_time_update` per stop of the modified trip not yet departed, numbered `1..m`, with times against the modified schedule, so a replacement stop has a prediction. A temporary stop's update has its temporary `stop_id` and its `stop_sequence` in the modified trip, as for any replacement stop: the specification says a consumer "should behave as if the static GTFS would have been modified with the TripModifications (e.g. `arrival_time`, `departure_time`, `stop_sequence`, `stop_id` on replacement stops)." Its `arrival.time` equals its `departure.time`.
- **The fallback `TripUpdate`**, entity id `<trip_id>@<start_date>` as for every trip, with the trip's own descriptor. The specification: producers "SHOULD also include a TripUpdate targeting clients that don't support TripModifications". Its stop time updates are the original trip's stops, numbered as the schedule numbers them: a stop not served is `SKIPPED` with no times, and listed until the vehicle departs `L`. Every other stop has the same predicted times as in the modified trip's update, with `arrival.delay` and `departure.delay` against the original schedule. Its `delay` is the modified update's `delay`, plus `delay_s` once the first stop not yet departed is `R` or later. A replacement stop is not in it: the specification says "Providing a TripUpdate with a `ModifiedTripSelector` is the only way to create predictions at replacement stops." A temporary stop cannot be in it at all. The fallback is read against the schedule alone, where a `stop_time_update`'s `stop_id` "Must be the same as in stops.txt in the corresponding GTFS feed", and the specification says a consumer without trip modifications support gets no prediction there: "no ETA would be available at the replacement stops". So the fallback update never names a temporary stop. A consumer without support sees the stops not served `SKIPPED`, later times from `R` on, and nothing about where to board instead. The alert text tells those riders.
- A **cancelled** trip is not detoured. It has one `TripUpdate`, `CANCELED`, on its own trip id, and no modified one. It may still be among a `TripModifications` entity's `trip_ids`, which select by trip id and date only. The specification: "If no such TripUpdate is found, TripUpdates for the original `trip_id` will apply to the modified trip", so the `CANCELED` update cancels the modified trip too.

**In VehiclePositions.** A detoured vehicle's `trip` is the trip's own descriptor, as for every vehicle, with `trip_id`, `route_id`, `direction_id`, `start_time` and `start_date`, never `modified_trip`. The best practices say that if separate VehiclePosition and TripUpdate feeds are provided, "ID values pairing should match between the two feeds", and a descriptor with `modified_trip` would have no `trip_id` to join on. So `current_stop_sequence` and `stop_id` are the original trip's: from its departure from `L` to its arrival at `R`, the vehicle is `IN_TRANSIT_TO` `R`, with `R`'s original stop sequence, also while it passes a replacement stop. At a temporary stop this is also the only choice the specification leaves: `VehiclePosition.stop_id` "Identifies the current stop. The value must be the same as in stops.txt in the corresponding GTFS feed", and a temporary stop is not in `stops.txt`. A replacement stop has no dwell, so the vehicle is never `STOPPED_AT` one in the state either: at the second it is there, it is `IN_TRANSIT_TO` `R` at the stop's point on the path. Its position, bearing and speed are on the modified shape, so it may be far from the scheduled shape. The best practices allow that: "The vehicle position should be within 200 meters of the GTFS `shapes.txt` data for the current trip unless there is an alert with the effect of `DETOUR` for this `trip_id`." Every detour has an attached alert with effect `DETOUR` (rule D8), and its route selector covers every trip of the route.

**Alerts.** The attached alert lists one selector for the route, then one per stop not served with `route_id` and `stop_id`, in the order of direction 0. Its window, and so its active periods, are the detour's. An informed entity cannot name a temporary stop: `EntitySelector.stop_id` is "The stop_id from the GTFS feed that this selector refers to." So the alert's `description` names each temporary stop by its `name`, word for word (rule D15), and says where it is. That is how a rider whose app reads only the schedule and the alerts learns where to board.

Example, `world/disruptions/detours/bus-7-east-4th-closure.toml`:

```toml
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
```

Route 7 is a loop, so the record covers its one direction. Trips leave East 4th Avenue at South 2nd Street, run along South 2nd Street, East 6th Avenue and North 2nd Street, and rejoin East 4th Avenue for their last stop. They do not serve Origin Terminal Station and East 4th Avenue at Origin.

Example with a temporary stop, `world/disruptions/detours/bus-7-west-4th-closure.toml`:

```toml
added = "2026-12-13"
delay_s = 60
direction = 0
end = "2027-01-09"
id = "bus-7-west-4th-closure"
leave = "bus-0085"
name = "Sewer repair on West 4th Avenue at Equator Street"
path = [[-0.00719, 0.00719], [-0.00898, 0.00719], [-0.00898, -0.00719], [-0.00719, -0.00719]]
profiles = ["realistic"]
rejoin = "bus-0087"
route = "bus-7"
start = "2027-01-04"

[[replacements]]
lat = 0
lon = -0.00898
name = "Temporary stop: West 5th Avenue at Equator Street"
temporary = "west-5th-at-equator"
```

West 4th Avenue is closed at Equator Street. Trips keep going west on North 4th Street past West 4th Avenue, run south on West 5th Avenue and east on South 4th Street, and rejoin their route at South 4th Street & West 4th Avenue. They do not serve West Equator Station. They stop instead at the corner of West 5th Avenue and Equator Street, one block west of it, where there is no bus stop in the schedule. That temporary stop has `stop_id` `temporary/bus-7-west-4th-closure/west-5th-at-equator`. It is 999.7 m along the path, so its derived `travel_s` is 20 + round_half_up(999.7 / 5.556) = 200 s. The path is 398.6 m longer than West 4th Avenue between the corners, about 72 s at 20 km/h, less the 20 s dwell at West Equator Station, so `delay_s` is 60. The attached alert says where to board:

```toml
attach = "bus-7-west-4th-closure"
cause = "CONSTRUCTION"
description = 'Sewer repair closes West 4th Avenue at Equator Street from Monday 4 January to Friday 8 January. Route 7 buses run along North 4th Street, West 5th Avenue and South 4th Street, and do not stop at West Equator Station. Board instead at the stop called "Temporary stop: West 5th Avenue at Equator Street", on the corner of West 5th Avenue and Equator Street, one block west of the station. Allow 1 extra minute.'
effect = "DETOUR"
header = "Route 7: detour via West 5th Avenue from 4 to 8 January, temporary stop at Equator Street"
id = "bus-7-west-4th-closure-alert"
```

### Service alerts

An `alerts` record is a rider-facing notice. It changes nothing in the timeline.

| Field | Type | Required | Rule |
|---|---|---|---|
| `id` | string | yes | as for every record |
| `attach` | string | no | the id of a `delays`, `cancellations` or `detours` record, or a `slowdowns` or `waits` record. With it, the alert is **attached** |
| `cause` | string | yes | a GTFS Realtime `Alert.Cause` name: `UNKNOWN_CAUSE`, `OTHER_CAUSE`, `TECHNICAL_PROBLEM`, `STRIKE`, `DEMONSTRATION`, `ACCIDENT`, `HOLIDAY`, `WEATHER`, `MAINTENANCE`, `CONSTRUCTION`, `POLICE_ACTIVITY` or `MEDICAL_EMERGENCY` |
| `effect` | string | yes | a GTFS Realtime `Alert.Effect` name: `NO_SERVICE`, `REDUCED_SERVICE`, `SIGNIFICANT_DELAYS`, `DETOUR`, `ADDITIONAL_SERVICE`, `MODIFIED_SERVICE`, `OTHER_EFFECT`, `UNKNOWN_EFFECT`, `STOP_MOVED`, `NO_EFFECT` or `ACCESSIBILITY_ISSUE` |
| `header` | string | yes | 1 to 120 characters, the one-line notice |
| `description` | string | yes | 1 to 1,000 characters |
| `url` | string | no | `https://` and at most 200 characters |
| `routes` | array of strings | no | informed routes, line or route slugs |
| `stops` | array of strings | no | informed stations or bus stops, slugs |
| `name`, `added`, `start`, `end`, `profiles`, `services`, `periods` | | standalone only | the common fields. A standalone alert must have `name`, `added`, `profiles` and at least one of `routes` and `stops` |

**Attached.** An attached alert has none of the common fields: it takes its window, profiles, services and periods from its record, and is on exactly when its record is on. A record has at most one attached alert. Without `routes` and `stops`, its informed entities come from its record (below).

**Informed entities.** One `EntitySelector` per informed route, with `route_id` only, in `route_id` order. Then, for an attached alert whose record has a stretch (`between`, `stops`, or a detour's stops not served), one selector per route and stop in it, with `route_id` and `stop_id` (the platform's stop id for a line, such as `station/peak-hour/rail-r1`), in route then trip order of direction 0. An attached alert whose record is a cancellation with `stops` has no route-only selector unless it gives its own `routes` or `stops`: the route still runs, and a route-only selector would tell riders it does not. Its `NO_SERVICE` then means no service at those stops on those routes. A standalone alert's `stops` give one selector per stop with `stop_id` only, a platform per line serving the station, in `stop_id` order. An attached alert of a slowdown or wait informs every bus route that uses one of its segments or intersections, route-only ([traffic](traffic.md#the-factor-inputs-slowdowns-and-waits)). Every id is one the schedule feed has.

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
| Typical traffic, wait | trip id, service date, intersection id, pass ([traffic](traffic.md#the-draws)) |
| Slowdown | trip id, service date, segment id, pass |
| Service alert | no draws |

### Composition

When several factors apply to one trip on one service date, the framework applies them in this order. Within one step the result does not depend on the order of the factors, because each step either takes the first in a fixed order or adds whole seconds.

1. **Windows.** Each factor is on or off for the trip's service date, its service and (per segment or trip) its periods.
2. **Trip status.** If any cancellation cancels the trip whole, the trip is cancelled and steps 3 to 6 do nothing for it. The other factors' draws for it are still what their keys say, but they change nothing.
3. **Stops.** A stop skipped by any cancellation is skipped.
4. **Path.** At most one detour applies (rule D13). If one does, the trip runs as its [modified trip](#detours) from here on: its stops not served are gone, its replacement stops are in, and its scheduled times are the modified ones. A stop skipped in step 3 stays skipped if it is still in the trip.
5. **Running time.** For a bus trip under traffic, planned, a step **streets** comes first: each leg's traffic time `T_i`, from the typical day, slowdowns and waits, replaces its scheduled running time, so `e_i` starts at `T_i - r_i` ([traffic](traffic.md#composition)). Each segment's extra running time is the sum of every running-time delay's `e_i` on it. On a modified trip, a segment that is a segment of the original trip keeps that segment's `e_i`, and a segment that the detour made gets none: a delay on a segment that a detour replaces does nothing. The detour's own delay is in the modified schedule, not in `e_i`.
6. **Dwell.** Each served intermediate stop's dwell deviation is the sum of every dwell factor's `δ_i`, drawn with the stop's original stop sequence. A skipped stop and a replacement stop have no dwell.
7. **Lateness.** One rule turns the sums into the actual timeline (below).

Alerts are computed apart from the timeline: an attached alert shows whenever its record is on, even for a trip that a cancellation has taken away.

#### The actual timeline

For a trip with stops `i = 1..n` (a detoured trip's modified stops and times), scheduled arrival `a_i`, departure `d_i`, scheduled dwell `w_i = d_i - a_i`, extra running time `e_i` on the segment from stop `i` to `i+1` and dwell deviation `δ_i`, the lateness arriving at stop `i` is `α_i` and leaving it `L_i`:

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
| Detour | A `TripModifications` and a `Shape` entity per direction, a `Stop` entity per temporary stop, and two updates per detoured trip: the modified trip by `modified_trip`, renumbered, with replacement stops and predictions at them, and the original trip with the stops not served `SKIPPED` and no replacement stop. Times from the `rejoin` stop on are later by `delay_s` | The vehicle keeps its trip's own descriptor and moves along the path between `leave` and `rejoin`, `IN_TRANSIT_TO` the `rejoin` stop, also at a temporary stop | Nothing, unless attached, and every detour has a `DETOUR` alert attached, whose text names its temporary stops | Unchanged |
| Service alert | Nothing | Nothing | One entity, with cause, effect, informed entities, active periods and text | Unchanged |
| Typical traffic, slowdown, wait (planned) | Delays from projected predictions, with expected speeds and waits ahead on the leg ([buses on streets](../feeds/gtfs-realtime.md#buses-on-streets)) | A bus runs at each piece's speed and stands at a stop line at speed 0, `IN_TRANSIT_TO` its next stop | Nothing, unless an alert is attached | Unchanged by records. The typical day writes the bus timetable as world data ([traffic](traffic.md#which-times-are-the-truth)) |

The rules shared by all kinds:

- **TripUpdates** keeps its window: every trip whose vehicle has not finished it and whose scheduled first departure is no more than 3,600 s after `t` ([under a factor](../feeds/gtfs-realtime.md#under-a-factor)). A cancelled trip is listed while `t` is before its scheduled last arrival.
- **Predictions project, never prophesy** ([dwell-scatter.md](dwell-scatter.md#predictions)). The predicted delay `P` is the lateness the vehicle has now, carried forward with scheduled dwells and running times, and through layovers to the block's next trips (`P_j = max(0, P_(j-1) - g_j)`). One addition for running time: **in transit** from stop `k` to `k+1`, `P = α_(k+1) = L_k + e_k`. The vehicle is already crawling on that segment and its speed says so, so its arrival at the next stop is exact. Extra running time on segments it has not reached is not predicted. Under traffic, planned, a bus in transit is predicted with expected speeds and waits for the rest of its leg instead, because it cannot know its next red ([buses on streets](../feeds/gtfs-realtime.md#buses-on-streets)).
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
| D8 | An alert's `attach` names an existing `delays`, `cancellations`, `detours`, `slowdowns` or `waits` record, and no record has two alerts. An attached alert has none of `name`, `added`, `start`, `end`, `profiles`, `services` and `periods`. A standalone alert has `name`, `added` and `profiles`, and at least one route or stop. Every detour has an attached alert, with effect `DETOUR`. |
| D9 | A detour's `route` is a bus route. Its `leave` and `rejoin` are stops of it: `leave` is served, and is not its last stop, and `rejoin` is served after it with at least one stop between. A loop takes no `direction` 1. A detour with `replacements` has a `direction`. |
| D10 | A detour's `path` has at least two points, no two consecutive points the same, every coordinate within -0.1 to 0.1 with at most 5 decimals, and no point more than 2 m off land. It starts within 3 m of the `leave` stop and ends within 3 m of the `rejoin` stop. |
| D11 | A detour's `path` runs along streets: no more than 1 m of it in all is farther than 10 m from every `road` of the base map. |
| D12 | Each replacement has exactly one of `stop` and `temporary`. An existing replacement stop is a bus stop that the route does not serve, within 3 m of the path, and listed once. Every replacement stop, existing or temporary, is in the order the trip meets them along the path. Their `travel_s`, given or derived, are strictly increasing, the first is more than the scheduled dwell at the stop where the trip leaves its shape, and the last is less than the scheduled time from that stop to the stop where it rejoins plus `delay_s`, so the modified trip's times only go forward. |
| D13 | No two detours on one route can apply on the same service date to the same direction: their date windows do not overlap, or their directions differ. |
| D14 | A temporary stop has a `temporary` slug in the factor name grammar, unique within its record, a `name` of 1 to 100 characters, and `lat` and `lon` within -0.1 to 0.1 with at most 5 decimals. It is no more than 2 m off land, within 3 m of the path, within 10 m of a `road` of the base map, and more than 3 m from every bus stop of the world. An existing replacement stop has no `name`, `lat` or `lon`. |
| D15 | The attached alert of a detour with temporary stops has each temporary stop's `name`, word for word, in its `description`. |
| D16 | Every edge of a detour's `path` lies within 2 m of one `road` of the base map along its whole length, so the path can be matched to [street segments](../world/streets.md#matching-a-path-to-the-streets). It is stricter than D11, which stays. |
| D17 | A slowdown or wait has exactly one of its place fields, and its `low_` is not above its `high_` ([traffic](traffic.md#validation)). |
| D18 | A slowdown or wait matches at least one segment or intersection that a bus route pattern or a detour path uses: a segment it runs on or an intersection it crosses mid-trip ([traffic](traffic.md#validation)). |

The sheet schemas check types, required fields, ranges and the cause and effect names (R3).

### What the map viewer needs

Nothing for running-time delays, slowdowns or waits: vehicles already move on the feeds' timeline. The viewer reads the trip updates and alerts feeds like any other client ([map viewer, disruptions](../screens/map-viewer.md#disruptions)):

- an alerts list from `/gtfs-rt/alerts`, filtered by the viewer's clock, with what each alert informs highlighted on request,
- cancelled trips counted per route in that list, never drawn, and skipped stops named on the vehicle's card,
- a detoured vehicle drawn along its modified shape, read from the `Shape` entity that the `TripModifications` entity in the trip updates feed names, with the detour path and the closed stretch drawn while it is in force, the stops not served marked, and each temporary stop drawn from its `Stop` entity in the same feed.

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
3. **Predictions of known delays ahead.** A slow zone is published, so a real prediction system might add it to the stops beyond it. Recommendation: keep predictions projected for now, as dwell scatter does. A detour is the exception that settles the pattern: its known delay is in the modified schedule, so the stops beyond it are predicted with it, and the fallback update shows it against the original schedule.
4. **Experimental entities.** `TripModifications`, `Shape`, `Stop` and `modified_trip` are experimental in GTFS Realtime. Recommendation: follow the specification as it changes, and say in each change which feeds move. A temporary stop's `stop_id` and a detour's `shape_id` are the only realtime trip, route, stop or shape ids not in the schedule feed, both because the specification requires them to differ from it. If the specification gives replacement stops a dwell, temporary stops get it then.
5. **Free hours.** `periods` is the only way to narrow a record within a day. Recommendation: keep it until an analyst needs a window that no period fits, then add `from` and `to` times.
6. **Checking `added` by machine.** A reviewer checks that `added` is no earlier than the merge day. Recommendation: a small CI check that a record new to the branch has an `added` no earlier than the date CI runs, in a follow-up.
7. **Shared incidents.** A signal failure that holds every train through a segment for a time, with queueing behind, is a delay shared by vehicles. Recommendation: a separate kind keyed by segment and time window, with its own bound, after cancellations.
