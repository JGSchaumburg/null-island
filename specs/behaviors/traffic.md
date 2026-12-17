# Behavior: traffic on the streets

## Rule

Buses run on [streets](../world/streets.md), and streets have traffic. There is no traffic simulator. Traffic is two kinds of input, both data:

- a **speed** for buses on each street segment, by period and day type,
- a **wait** that holds buses at intersections, with a **frequency** (the share of passes held) and a **duration** range.

Each comes in two layers. The **typical day** is world data: what the streets are usually like. It writes the bus timetable. The **factor inputs**, `slowdowns` and `waits` records, are disruption records of the same family as `delays` ([disruption framework](disruption.md)): what a profile changes on chosen days. They change only what GTFS Realtime reports.

Bus motion follows from speeds, waits and dwell. A bus runs at the block's speed, stands at a red, and dwells at its stop. Trip updates and vehicle positions both come from that one timeline. The inputs and what they produced are published as ground truth, so a tester can score a tool against what was put in.

The owner set the scope on 2026-12-13: "I don't think we want to get into actually simulating traffic and queuing, those can just be baked into factor inputs that can apply slowdowns to segments and waits to intersections with durations+frequencies". So speeds and waits are inputs. The service never computes them from other buses or from cars.

## Applies To

Bus trips, and bus deadheads, which are planned at the typical day's speeds and expected waits ([the vehicle day](non-revenue.md#the-vehicle-day), built by `bus-deadhead-paths`) and, since `vehicle-day` put them in the timeline, take the slowdowns and waits a trip on the same street takes, with draws keyed by the deadhead ([factors on a deadhead](non-revenue.md#factors-on-a-deadhead), [decision 4](non-revenue.md#decisions)). They take them before trips do: trips take them with `traffic-motion`. The street model, the `world/traffic/` sheets, the `slowdowns` and `waits` disruption sheets, the bus timetable in the schedule feed, the realtime timeline of buses, VehiclePositions and TripUpdates for buses, the truth endpoints ([endpoints](../api/endpoints.md#ground-truth)), `tools/traffic_score.py`, the validator, and the `null-island traffic` command. Rail and subway do not run on streets. Traffic changes nothing for them, and their slow zones stay `delays` records.

## Details

### What is built

The design was accepted on 2026-12-13. Each part is built by one plan, in this order:

| Part | Plan | Built |
|---|---|---|
| Streets as segments and intersections, bus patterns and detour paths matched to them, `/world/streets.geojson`, rules T1 to T4 and D16 ([streets](../world/streets.md)) | `street-model` | Yes |
| The `street-speeds`, `signals`, `slowdowns` and `waits` sheets, the cascade, rules T5 to T7, D17 and D18, attached alerts on slowdowns and waits, the `null-island traffic` check, and a neutral typical day: every class at the bus mode's 20 km/h and no signals, so nothing moves yet | `traffic-records` | Yes |
| The bus timetable from the typical day ([decision 1](#decisions)). On the neutral day it gives today's bytes | `traffic-schedule` | No |
| Legs, pieces, waits, draws, the near-side merge, the bound, the cache, and the `traffic` rule factor in custom profiles | `traffic-motion` | No |
| Vehicles held at stop lines, predictions with expected waits | `traffic-feeds` | No |
| The truth endpoints and `tools/traffic_score.py` | `traffic-truth` | No |
| The first typical day ([decision 5](#decisions)), which rewrites the bus timetable once, and the `traffic` factor in `realistic` from a dated entry, with `factor_stats.py` tables | `downtown-traffic` | No |
| Route 7's afternoon congestion moved onto West 4th Avenue as a slowdown | `route-7-on-streets` | No |

Until a part is built, the rules below for it describe what it will do, and the code does what the other specs say today.

### The test it enables

A tester picks a profile, reads its ground truth, runs a tool on the feeds and compares. Five analyses that real tools run on GTFS Realtime:

| Analysis | What the tool computes | What it should recover from the profile | How closely, at the 5 s update step |
|---|---|---|---|
| Segment speed | Time between positions along each block, from VehiclePositions | Each segment's speed by period | A downtown block is 200 m. At 15 to 25 km/h a bus takes 29 to 48 s, so 6 to 9 positions per pass. One pass is good to about 5 s, so 10 to 17%. A peak of 30 passes gives the mean to about 1 km/h. |
| Signal delay | Time a bus stands still near an intersection, `IN_TRANSIT_TO` a stop | Each signal's frequency and mean wait by period | Each wait to within 5 s. A wait under 5 s can fall between two positions, so the first profile uses waits of 10 s or more. Frequency over 30 passes to about 0.1. |
| Dwell and running time split | Time `STOPPED_AT` each stop, against time moving | The dwell scatter draws, and the running time from speeds and waits | Dwell to within 5 s per stop. A wait served at a near-side stop shows as dwell in the feed. The truth separates the two, so a tool's error there is measurable. |
| Delay by corridor | Lateness at each stop from TripUpdates and VehiclePositions | The realised lateness, which follows from all the inputs | Each stop event to within 5 s, the mean of a corridor over a peak to a second or two. |
| Bunching and headways | Gaps between buses of one route at each stop | The realised headways | To 5 s. Buses do not affect each other, so bunching comes only from different waits and dwells. |

A consumer that polls every 30 s instead of every 5 s sees one or two positions per block per pass. It can still recover segment speeds over many passes, but not single signal waits.

Four bus routes run on the downtown grid: route 7 on the ring and routes 9, 10 and 11 across it ([the streets today](../world/streets.md#the-streets-today), [downtown bus routes](../world/transit-network.md#downtown-bus-routes)). Routes 7 and 11 share six blocks of South 4th Street in one direction, so a tool can compare one segment's speed across two routes. Outside downtown a segment is kilometres long.

### The typical day

Two sheets under `world/traffic/`, in the style of [format.md](../world/format.md#records), each declared by `.gitsheets/<sheet>.toml`:

| Sheet | Root | Path template |
|---|---|---|
| `street-speeds` | `world/traffic/street-speeds` | `${{ id }}` |
| `signals` | `world/traffic/signals` | `${{ id }}` |

They are read by the schedule build ([decision 1](#decisions)) and by the `traffic` rule factor. They are world data, not factors: a change to them is a change to the world and to the timetable.

| Field | Sheet | Type | Required | Rule |
|---|---|---|---|---|
| `id` | both | string | yes | slug |
| `name` | both | string | yes | for people |
| `class` | `street-speeds` | string | one of four | `primary`, `secondary` or `residential`: every segment of that class |
| `class` | `signals` | array of strings | one of four | an intersection's class: its roads' classes, one per road, sorted, such as `["residential", "secondary"]` |
| `streets` | both | array of strings | one of four | road slugs. Every segment on them, or every intersection on them |
| `segments` | `street-speeds` | array of strings | one of four | segment ids |
| `intersections` | `signals` | array of strings | one of four | intersection ids |
| `areas` | both | array of strings | one of four | district slugs. Every segment or intersection whose midpoint or point is inside the district |
| `services` | both | array of strings | no | `services` ids. Without it, every day type |
| `periods` | both | array of strings | no | `periods` ids. Without it, the whole day |
| `speed_kmh` | `street-speeds` | integer | yes | 5 to 100 |
| `frequency` | `signals` | decimal | yes | 0 to 1: the share of passes held |
| `low_s`, `high_s` | `signals` | integer | yes, unless `cycle_s` | 0 to 300: the shortest and longest wait |
| `cycle_s`, `offset_s` | `signals` | integer | no | a fixed cycle, below |

"One of four" means each record has exactly one of the four place fields.

**The cascade.** For a segment on a service date and period, the speed is the one from the most specific matching record: `segments`, then `streets`, then `areas`, then `class`. The same holds for an intersection's signal. An intersection that no `signals` record matches has no signal and no wait. A segment's period is the one that holds the leg's scheduled departure ([a leg of a trip](#a-leg-of-a-trip)).

- A record matches a segment or intersection, a service and a period when its place field names it, and its `services` and `periods`, where given, hold that service and period. The service is the one that runs on the service date by the calendar. A typical record has no dates of its own.
- A `signals` record's `class` matches an intersection whose class has the same classes, in any order.
- **Areas.** A segment's **midpoint** is the point halfway along its length. A segment or intersection is in a district when the district's polygon holds its midpoint or point, its edge included. Today every one of the 988 midpoints and 522 points lies more than 1 m inside exactly one district, but one. The nearest to a district's edge, since the grid reached the ring, is an intersection 1.27 m inside, so the rule holds as it stands and no district moved. The one is Maeve's Crossing's segment, whose midpoint lies on Zero Lake, which no district covers: it is in no district, so an `areas` record never reaches it, and a `segments` or `streets` record does ([streets off the grid](../world/streets.md#streets-off-the-grid)). A test keeps both.
- Rule T5 allows no two records at one level for the same place, service and period, so the cascade always has one answer. Should a world break T5, the first id by bytes wins, as for factor records.

**The neutral typical day.** Until [the first typical day](#the-first-typical-day-and-profile), `world/traffic/` holds one `street-speeds` record per class, `primary`, `secondary` and `residential`, each at 20 km/h, the bus mode's speed, and no `signals` record. Every bus segment resolves to 20 km/h and no intersection has a wait, so the records change no output but `feed_version`.

**Checking a profile.** `null-island traffic --route <route> --period <period>` prints, for each direction of a bus route in order along its path, each segment's typical speed and each mid-trip intersection's signal, each with the record that decided it, and the `slowdowns` and `waits` records of a profile that replace them on a service date. `--profile` defaults to `realistic` and `--date` to 2027-03-01, a Monday, as for `tools/factor_stats.py`. An author runs it before a record or a typical day affects anything.

**A fixed cycle.** With `cycle_s`, nothing is drawn. The red is the first `frequency × cycle_s` seconds of each cycle, counted from `offset_s` after the service date's midnight. A bus that reaches the stop line in the red waits until it ends. Offsets that grow by a block's running time make a green wave. Equal offsets make every signal red at once. This is optional, and the first profile does not use it.

Examples:

```toml
# world/traffic/street-speeds/secondary.toml
class = "secondary"
id = "secondary"
name = "Secondary streets, usual speed"
speed_kmh = 25
```

```toml
# world/traffic/street-speeds/origin-pm-peak.toml
areas = ["origin"]
id = "origin-pm-peak"
name = "Downtown core in the weekday afternoon peak"
periods = ["pm-peak"]
services = ["weekday"]
speed_kmh = 15
```

```toml
# world/traffic/signals/ring-crossings.toml
class = ["residential", "secondary"]
frequency = 0.4
high_s = 40
id = "ring-crossings"
low_s = 10
name = "Signals where a side street crosses a secondary street"
```

### The factor inputs: slowdowns and waits

Two disruption sheets, `slowdowns` (root `world/disruptions/slowdowns`) and `waits` (root `world/disruptions/waits`), path template `${{ id }}`. They are the same family as `delays`: the [common fields](disruption.md#fields-common-to-every-record-but-an-attached-alert) (`id`, `name`, `added`, `start`, `end`, `profiles`, `services`, `periods`), the same [effective windows](disruption.md#effective-windows), the same [frozen-history guard](disruption.md#the-frozen-history-guard), and an attached alert if the author wants one. A record's id is its factor name, unique across every disruption sheet.

| Field | Sheet | Type | Required | Rule |
|---|---|---|---|---|
| common fields | both | | | as for `delays` |
| `segments`, `streets`, `areas` | `slowdowns` | array of strings | exactly one | where |
| `intersections`, `streets`, `areas` | `waits` | array of strings | exactly one | where |
| `low_kmh`, `high_kmh` | `slowdowns` | integer | yes | 5 to 100, `low_kmh` not above `high_kmh`: the slowed speed range |
| `frequency` | both | decimal | no for a slowdown, yes for a wait | 0 to 1: the share of passes affected. Without it, a slowdown affects every pass |
| `low_s`, `high_s` | `waits` | integer | yes | 0 to 300: the duration range |

- A record matches a segment or intersection as a typical record does: its `segments` or `intersections`, every segment or intersection of its `streets`, or every one in its `areas`, then its `services` and `periods`. It also needs its window to hold the service date and a profile to pick it.
- A bus route **uses** a segment it runs on and an intersection it crosses mid-trip. A crossing at a path's first or last point never holds a bus ([the draws](#the-draws)), so it does not count.
- A record **replaces** the typical value where it matches, for the passes it affects. A slowdown sets the segment's speed for that pass. A wait sets the intersection's wait for that pass, also where the typical day has no signal.
- When two records of one sheet match one segment or intersection in one period, the more specific one wins (`segments` or `intersections`, then `streets`, then `areas`), then the first id by bytes, as for two detours.
- `periods` selects by the leg's scheduled departure, as for running-time delays ([time of day](disruption.md#time-of-day)).
- **An attached alert** of a slowdown or a wait informs, unless it gives its own `routes` or `stops`, every bus route with a pattern that uses one of its segments or intersections, and the route of every detour whose path does, one route-only selector each in `route_id` order. Rule D18 makes the list never empty. A slowdown or wait has no stretch of stops, so it adds no stop selectors. Congestion is not news to riders by default, so a record has no alert unless its author adds one.

Example, the route 7 afternoon congestion moved onto its street. The dates are those of the day its pull request merges:

```toml
# world/disruptions/slowdowns/west-4th-pm-slowdown.toml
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
```

Example, a busy corner, its queue baked into a longer and more frequent wait:

```toml
# world/disruptions/waits/w4th-soo-pm-wait.toml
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
```

### Validation

The rules, with the rest of [validation.md](../world/validation.md#streets):

| Code | Rule | Built |
|---|---|---|
| T1 | No two road features share more than a point. | Yes |
| T2 | No road slug contains `--` or is digits alone. | Yes |
| T3 | Every edge of a bus alignment lies within 2 m of one road feature along its whole length. | Yes |
| T4 | Every bus stop lies within 5 m of a road. T3 and N4 imply it. | Yes |
| T5 | `street-speeds` has a `class` record for every class a segment has, every service and every period, so every segment has a speed. No two records at one level of the cascade match the same segment, service and period. The same for `signals` and intersections, except that no `signals` record is needed: an intersection with none has no signal. | Yes |
| T6 | Every name in `streets`, `segments`, `intersections` and `areas` is an existing road, derived id or district, in the typical sheets and the factor sheets. Every name in a typical record's `services` and `periods` is an existing record. No list names one thing twice. | Yes |
| T7 | A `street-speeds` or `signals` record has exactly one of its place fields. A `signals` record has `low_s` and `high_s` or `cycle_s`, never both, and its `low_s` is not above its `high_s`. `offset_s` is given only with `cycle_s` and is below it, and `frequency × cycle_s` is a whole number. | Yes |
| D16 | Every edge of a detour's path lies within 2 m of one road feature along its whole length. | Yes |
| D17 | A slowdown or wait has exactly one of its place fields, and its `low_` is not above its `high_`. | Yes |
| D18 | A slowdown or wait matches at least one segment or intersection that a bus route pattern or a detour path uses, so a record never does nothing by mistake. | Yes |

### The motion model

#### Which times are the truth

The bus timetable is written from the typical day ([decision 1](#decisions)). Each stop-to-stop running time is the typical day's expected time for the trip's period: the lengths of its pieces at their typical speeds, plus each signal's expected wait (frequency times mean duration), rounded half up to whole seconds. A `run_time_s` override still wins. Rail and subway keep distance at the mode's `speed_kmh` ([stop times](../world/service.md#stop-times)).

- `baseline` keeps its simple motion: constant speed between stops, no waits, no draws, exactly on the schedule. It is on the new schedule, so its bytes change once, when the timetable is first written this way, as the [world-building phase](determinism.md#the-world-building-phase) allows. The pull request that does it names every pin it moves.
- Under `realistic` with typical traffic a bus is roughly on time. Lateness comes from the spread of waits and dwells, and from slowdown and wait records.
- Route 7 off-peak runs about 1,218 s of typical traffic, against 1,152 s at 20 km/h today. In the weekday afternoon peak, with the downtown core at 15 km/h, it runs about 2,040 s, and the block builder adds buses for the peak, as an agency would.
- "A factor never changes the schedule" still holds. The typical day is world data, not a factor.
- After the first stable version a change to the typical day is a timetable change, made by dated services as [disruption.md open question 1](disruption.md#open-questions) recommends: a new `services` record from a start date, the old one ended, both trip sets in the zip.

Street motion appears only when a profile turns traffic on.

#### A leg of a trip

A leg is the run from stop `i` to stop `i+1`. Its period is the one that holds its scheduled departure from stop `i`, as for running-time delays. Its path is the trip's shape between the two stops, or the modified shape for a detoured trip. The leg's path is cut into **pieces** at segment boundaries and stop lines ([streets](../world/streets.md#matching-a-path-to-the-streets)).

- **Running.** Each piece takes its length divided by its segment's speed. Speed is constant on a piece. There is no acceleration: a bus goes from its speed to 0 at a stop line and back. That is the simplest motion that still shows a clear stop at a red, since the feed samples every 5 s.
- **Waiting.** At each signal on the leg the bus stops at the stop line for the wait it draws, which may be 0.
- **The total.** The leg's running time `T_i` is the sum of its pieces and waits, rounded half up to whole seconds. The last running piece absorbs the rounding, under half a second.
- **A near-side stop.** A stop within 20 m before a signal's point, or at it, serves the wait during its dwell. The bus leaves when both are done: its dwell becomes the larger of the dwell and the wait. Three of route 7's stops, at ring corners, and both of route 2's mid-trip intersections are like this. A far-side stop does not merge: the bus waits at the stop line, crosses, then dwells.
- **A stop with no dwell** never merges a wait. A replacement stop of a detour, existing or temporary, has no dwell ([replacement stops](disruption.md#replacement-stops)), and a skipped stop has none either. A bus there waits at the stop line as it would between stops.

#### Detours and cancellations

- A detoured trip runs its modified trip. Its legs on the detour path run on the path's segments and cross the path's intersections, which the street model matches for every detour ([streets](../world/streets.md#matching-a-path-to-the-streets)). Speeds and waits there follow the same cascade and records as anywhere else. The modified trip's scheduled times stay the record's (`travel_s` and `delay_s`), because a detour is a factor and never changes the timetable.
- A skipped stop is passed without a dwell. A signal next to it is a stop-line wait.
- A cancelled trip has no timeline, so it draws no waits and no speeds.

#### Composition

The leg's traffic time `T_i` replaces the schedule's running time in the [actual timeline](disruption.md#the-actual-timeline): `e_i = T_i - r_i`, where `r_i` is the scheduled running time, plus every running-time delay on the leg. `e_i` may be negative: a bus that meets no red runs ahead. It arrives early and holds at the stop until its scheduled departure, because every stop is a timepoint. Lateness never goes below zero leaving a served stop.

The framework's [composition order](disruption.md#composition) gains one step, before running time: **streets**, which computes each leg's `T_i` from the typical day, slowdowns and waits. Dwell scatter is unchanged and adds to the dwell. Running-time delays stay valid for buses, for causes tied to a route rather than a street. New bus congestion is a slowdown. Layover recovery is unchanged: the scheduled layover absorbs lateness up to its length, and the rest carries into the next trip.

#### The draws

| Draw | Key fields after seed and name | Uses |
|---|---|---|
| Typical signal wait, factor `traffic` | trip id, service date, intersection id, pass | u0 against `frequency`, u1 for the duration |
| Wait record | the same, with the record id as the name | the same |
| Slowdown record | trip id, service date, segment id, pass | u0 against `frequency`, u1 for the speed |

- A bus is held when `u0 < frequency`. The wait is `low_s + floor(u1 * (high_s - low_s + 1))` seconds. A slowed speed is `low_kmh + floor(u1 * (high_kmh - low_kmh + 1))` km/h. Only exact operations, as for running-time delays.
- **Pass** is an integer: 1 the first time the trip's path crosses that intersection mid-trip or runs that segment, 2 the second. No route crosses one twice today.
- Only mid-trip crossings hold a bus ([streets](../world/streets.md#matching-a-path-to-the-streets)). A trip begins or ends at an intersection at its first or last point, so it draws no wait there. Route 7, a loop, starts and ends at one corner and draws 31 waits.
- The trip id and service date name the vehicle, since a trip belongs to one block. So the same vehicle at the same intersection on the same pass always gets the same wait.
- Typical speeds are not drawn. A typical block has one speed per period, so a tester knows it exactly.
- A record with `frequency` 1 and `low_` equal to `high_` makes no draw.

#### The bound

A leg's worst case is every signal on it held for its longest wait at the slowest speed of every record that can apply. The framework adds it to the trip's [bound](dwell-scatter.md#bounded-computation), so a walk still starts at a trip that is certainly on time. A route 7 trip's bound grows by up to 31 waits of 40 s, about 1,240 s, more than its layover, so a walk may cover a block's whole day: about 20 trips and 800 draws per block.

#### Performance

The service computes any moment on demand, so the timeline stays cheap.

- **Pieces are per pattern.** A pattern's segments, intersections and stop lines are fixed for a build, computed once at start.
- **More draws.** A route 7 trip makes 8 dwell draws today. With traffic it adds 31 wait draws. A weekday-peak request adds a few thousand keyed draws, each one SHA-256.
- **A cache.** Each block's runs are cached per service date, canonical profile and seed, in memory and least recently used. The function stays pure, so replicas agree with or without the cache. The test that holds a weekday-peak request under 2 s stays.

### What each feed shows

- **VehiclePositions**: a bus held at a signal is `IN_TRANSIT_TO` its next stop at speed 0 at the stop line, never `STOPPED_AT` ([buses on streets](../feeds/gtfs-realtime.md#buses-on-streets)).
- **TripUpdates**: in transit, the prediction uses expected speeds and expected waits ahead on the leg, never the draws ([buses on streets](../feeds/gtfs-realtime.md#buses-on-streets)).
- **Alerts**: nothing by default. A congestion alert is an explicit `alerts` record, attached to a slowdown or wait, or standing alone.
- **The schedule**: bus times from the typical day ([bus running times](../feeds/gtfs-schedule.md#bus-running-times-from-the-typical-day)). Slowdown and wait records change nothing in it, as for every factor.
- **The update step** stays 5 s. A tester who wants a coarser feed polls less often.
- **The map viewer** needs no change. It slides a vehicle between reported positions at constant speed and never draws a vehicle where the feed has not been ([vehicles](../screens/map-viewer.md#vehicles)). At 1 times speed a wait of 5 s or more shows as a bus standing at the stop line across updates. At 60 times one update is a minute, so a red inside it is not seen, and the bus looks like it crawls through the block. A signal layer from `/world/streets.geojson` could come later.

### Ground truth

The inputs and what they produced are served under the profile prefix ([ground truth](../api/endpoints.md#ground-truth)): segment speeds as GeoJSON, signals and realised waits as CSV, one vehicle's exact state as JSON. If every crossing a bus uses has a signal, a weekday's realised waits are about 5,000 rows, 3,162 of them route 7's.

**Scoring.** `tools/traffic_score.py` reads a tool's output in a plain CSV and the truth files, and prints:

1. **Segment speed error**: mean absolute error of segment speed by period, km/h, over segments with at least 10 passes.
2. **Signal wait error**: mean absolute error of mean wait per intersection and period, seconds, and how many signals the tool found of those with a frequency of 0.2 or more.
3. **Corridor delay error**: mean absolute error of mean lateness by route, direction and period, seconds.

### The first typical day and profile

- Typical speeds by class: `primary` 35 km/h, `secondary` 25, `residential` 20. The Origin district at 15 km/h in the weekday afternoon peak (`pm-peak`), as one `areas` record.
- Typical signals by class of intersection: every crossing of a `secondary` street (`["residential", "secondary"]` and `["secondary", "secondary"]`) held 40% of passes for 10 to 40 s, and 60% for 15 to 45 s in the weekday afternoon peak. One or two `waits` records for a busy corner.
- The `traffic` rule factor joins `realistic` by a dated entry from the day its pull request merges, in the same pull request as this typical day.
- Then route 7's congestion moves onto its street: `bus-7-west-congestion` gets an `end`, and `west-4th-pm-slowdown` starts the same day. The old record is named for West 4th Avenue, but its stretch from `bus-0085` to `bus-0088` also covers about 740 m of South 4th Street. The slowdown on `grid-x-4` fixes that.

### What is left out

| Left out | Why | What adding it would need |
|---|---|---|
| Cars and queues that grow | A queue depends on what arrived before, which breaks random access and makes the result uncheckable | An author bakes a queue into a longer, more frequent wait or a lower speed for the hours it lasts |
| Bunching from interaction | A bus that slows the next one makes every vehicle depend on others | A cause-and-effect rule ([determinism.md](determinism.md#cause-and-effect-between-factors)) on scheduled times, after this is built |
| Transit signal priority | It needs the signal to know the bus is late, so the wait depends on lateness | A wait whose frequency falls with the bus's lateness. Possible, because lateness at a signal is known by then |
| Incidents that block a lane | A one-off event with a start, an end and a place | A slowdown or wait record with free hours ([disruption.md open question 5](disruption.md#open-questions)) |
| Acceleration curves | They add little at a 5 s step | A fixed rate in each piece, if a tool's speed traces need it |
| Turn penalties and lanes | The base map has no lanes or turns | Lane and turn tags on roads, then a wait at turns |
| Traffic for rail and subway | They do not run on streets | Nothing. Slow zones stay `delays` |

### Decisions

The owner accepted the design on 2026-12-13: "all of that sounds good, let's implement it". Each of the six is decided as recommended:

1. **The schedule.** Bus stop-to-stop times are written from the typical day's speeds plus expected waits. Every past bus time changes once, `baseline` included, under the [world-building phase](determinism.md#the-world-building-phase). `traffic-schedule` builds the rule. The times change when `downtown-traffic` lands the first typical day that differs from 20 km/h.
2. **Where speeds are set at first.** By street class, with the downtown core, the Origin district, as one area in the weekday afternoon peak. Per-segment speeds stay possible but unused at first.
3. **Signals at first.** By class of intersection: every crossing of a secondary street, with one or two per-intersection wait records for a busy corner.
4. **The ground truth format.** GeoJSON for segments, CSV for signals and realised waits, JSON for one vehicle, served by the service under the profile prefix.
5. **The first profile.** A weekday with a slow downtown core in the afternoon peak, numbers [above](#the-first-typical-day-and-profile), then route 7's congestion moved onto West 4th Avenue as a slowdown record.
6. **The ring overlap.** The four `secondary` ring features are deleted, and the four grid 4th streets are `secondary` end to end. Done with the street model on 2026-12-13. It changed no feed output but `feed_version`.

## Principles

**Inherited**
- [Deterministic](../principles.md#deterministic): every wait and slowed speed is a keyed draw on the trip, the date, the place and the pass.
- [Perfect first](../principles.md#perfect-first): `baseline` keeps constant speed between stops, exactly on its schedule.
- [Legible over realistic](../principles.md#legible-over-realistic): speeds and waits are inputs a tester can read, never the output of a simulation.
- [One source of truth](../principles.md#one-source-of-truth): the typical day is world data that writes the timetable, and records change only realtime.

**Local**
- **Inputs, not simulation.** A queue, a crowd or an incident is baked into a speed or a wait for the hours it lasts.
- **The truth is published.** Every input that moves a bus can be read back, so a tool can be scored.

## Open questions

1. Whether the bus timetable should be rounded to a coarser step, such as whole minutes, as agencies publish, at the cost of more holding at stops.
2. Whether a signal's wait should depend on the direction a bus crosses it. Today one intersection has one signal for every direction.
3. Whether a typical day should also vary by day of the year, such as school holidays. Today it varies by service and period only.
