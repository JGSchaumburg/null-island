# Proposal: a traffic profile for buses

Status: a proposal for the owner to read. It is not a spec, and nothing is built from it until the owner accepts it ([proposals](README.md)).

## Purpose

The owner's words: "i'm not sure we'll be able to escape building some basic level of traffic simulation in if we want our bus location feeds to look any kind of realistic. Traffic analysis is a common use case for RT consuming tools and it would be cool if they could be tested by putting a traffic profile into null-island and then seeing them reproduce it."

And, on how far to go: "yeah I don't think we want to get into actually simulating traffic and queuing, those can just be baked into factor inputs that can apply slowdowns to segments and waits to intersections with durations+frequencies".

So this proposal adds no simulator. It adds two factor inputs to the [disruption framework](../behaviors/disruption.md):

- a **slowdown** sets the speed of buses on street segments, by period and day type,
- a **wait** holds buses at intersections, with a **frequency** (how often a bus is held) and a **duration** range.

Bus motion follows from those two inputs plus dwell. A bus runs at the block's speed, sits at a red, and dwells at its stop. Trip updates and vehicle positions both come from that one timeline. The inputs are published as ground truth, so a tester can score a tool against what was put in.

### The test it enables

A tester picks a profile, reads its ground truth, runs a tool on the feeds and compares. Five analyses that real tools run on GTFS Realtime:

| Analysis | What the tool computes | What it should recover from the profile | How closely, at the 5 s update step |
|---|---|---|---|
| Segment speed | Time between positions along each block, from VehiclePositions | Each segment's speed by period | A downtown block is 200 m. At 15 to 25 km/h a bus takes 29 to 48 s, so 6 to 9 positions per pass. One pass is good to about 5 s, so 10 to 17%. A peak of 30 passes gives the mean to about 1 km/h. |
| Signal delay | Time a bus stands still near an intersection, IN_TRANSIT_TO a stop | Each signal's frequency and mean wait by period | Each wait to within 5 s. A wait under 5 s can fall between two positions, so the first profile uses waits of 10 s or more. Frequency over 30 passes to about 0.1. |
| Dwell and running time split | Time STOPPED_AT each stop, against time moving | The dwell scatter draws, and the running time from slowdowns and waits | Dwell to within 5 s per stop. A wait served at a near-side stop shows as dwell in the feed. The truth file separates the two, so a tool's error there is measurable. |
| Delay by corridor | Lateness at each stop from TripUpdates and VehiclePositions | The realised lateness, which follows from all the inputs | Each stop event to within 5 s, the mean of a corridor over a peak to a second or two. |
| Bunching and headways | Gaps between buses of one route at each stop | The realised headways | To 5 s. There is no interaction between buses, so bunching comes only from different waits and dwells. |

A consumer that polls every 30 s instead of every 5 s sees one or two positions per block per pass. It can still recover segment speeds over many passes, but not single signal waits.

## The street model

### What the base map holds today

`world/map.geojson` has 46 road features: 34 `residential`, 7 `primary` and 5 `secondary`.

- **Streets are not split at intersections.** Each of the 34 downtown grid streets is one two-point LineString across the whole grid, 3.2 km long. No feature has a vertex where another crosses it.
- **Intersections are implicit.** They are found only by geometry. Where two grid streets cross, the coordinates agree exactly, because the grid uses the same rounded values (steps of about 0.0018 degrees, 200 m) on both axes.
- **Four features overlap others.** `road/east-4th-avenue`, `road/west-4th-avenue`, `road/north-4th-street` and `road/south-4th-street` are the `secondary` ring that route 7 runs on. Each lies exactly on the middle half of a grid street (`grid-x+4`, `grid-x-4`, `grid-y+4`, `grid-y-4`), which is `residential` and has the same name. So the same pavement is two features with two classes.
- **The downtown grid is not connected to the outer roads.** The grid ends 1.6 km from City Hall. Radius Road is at 2.45 km. No road joins them. Epsilon Loop Road is alone on Epsilon Isle.
- **No class tells a main street downtown.** Every grid street is `residential`, including Meridian Avenue and Equator Street. Only the 4th Street ring is `secondary`.
- **There is no traffic data.** No signals, lanes, `maxspeed` or turn rules. [base-map.md open question 2](../world/base-map.md#open-questions) already names shared junction nodes as missing.

### Counts from the data

Measured by a script over the committed files, with the four overlapping ring features set aside:

| Thing | Downtown grid | Outside the grid | Total |
|---|---|---|---|
| Road features | 34 grid streets, plus the 4 ring duplicates | 8 | 46 |
| Intersections (two features meet within 1 m) | 289: 225 four-way, 60 T on the edge, 4 corners | 10, all on Radius Road or Shore Road | 299 |
| Segments (a feature cut at its intersections) | 544 blocks of about 200 m | 16, from 172 m to about 6.2 km | 560 |
| Segments with a bus on them | 32, all route 7 | 16 | 48 |

Two bus routes in detail:

| Route | Length | Segments on its path | Intersections it crosses mid-trip | Stops | Stops at an intersection |
|---|---|---|---|---|---|
| 7 Downtown Circulator (loop) | 6,403 m | 32 blocks of 200 m on the 4th Street ring | 31, plus the corner where it starts and ends | 9 | 4, all at ring corners |
| 2 North Shore | 8,208 m | 3: Meridian Avenue North 1,875 m, Shore Road 6,161 m, Equator Street West 172 m | 2, plus one at each terminal | 16 | 4, both mid-trip intersections among them |

Every other bus route has 1 to 5 segments and 0 to 5 intersections. So outside downtown a "block" is kilometres long, and route 7 is the only route that shows street-level traffic. A tool tested here has one downtown route to look at. To give it more, the world needs more bus routes on the grid, or roads that join the grid to Radius Road. Either is a world change by pull request, apart from this proposal.

### Segments and intersections

- **First, remove the overlap.** Delete the four ring features and make `grid-x+4`, `grid-x-4`, `grid-y+4` and `grid-y-4` `secondary` along their whole length. This changes `map.geojson` and the schedule's `feed_version`. It changes no stop, shape or time. The other choice is to split each of the four grid streets into three features, which keeps the outer parts `residential` but adds eight features.
- **An intersection** is a point where two road features touch or cross within 1 m. The build finds them. Its id is the two road slugs, sorted by bytes, joined by `--`: `grid-x+3--grid-y+4` is East 3rd Avenue at North 4th Street. Two roads that met twice would add `--2` to the second meeting, in the first road's coordinate order. None do today.
- **A segment** is a road feature between two consecutive intersections, or between an intersection and the road's end. Its id is the road slug and the two roads that bound it, in the road's coordinate order: `grid-y+4/grid-x+3/grid-x+4` is North 4th Street from East 3rd to East 4th Avenue. A road end with no intersection is `end`. Route 2's three are `meridian-avenue-north/radius-road/shore-road`, `shore-road/meridian-avenue-north/equator-street-west` and `equator-street-west/radius-road/shore-road`.
- **Ids are derived, not stored.** They stay stable when an unrelated street changes. A new street that crosses a segment splits it, which is the right answer.
- **Published** as `/world/streets.geojson`: every segment as a LineString with its road, class and length, and every intersection as a Point. Same under every profile, in canonical form.

### Matching a bus shape to the streets

The data supports exact matching by geometry. All 65 vertices of the eight bus alignments are road vertices, and every alignment edge lies along a road within 2 m. Nothing records which road a shape runs on, and nothing needs to.

- The build walks each bus pattern's shape and lists, in order, the segments it runs on and the intersections it crosses, with their distance along the shape.
- A **stop line** is 10 m before an intersection's centre in the direction of travel.
- New validation rules (below) refuse a bus alignment that leaves the street grid, so the match never needs a guess.

Rail and subway do not run on streets. Traffic changes nothing for them. Their slow zones stay `delays` records, as today.

## The record format

Two layers. The **typical day** is world data: what the streets are usually like. The **factor inputs** are disruption records: what a profile changes on chosen days. Both are gitsheets records in the style of [format.md](../world/format.md#records).

### The typical day: `street-speeds` and `signals`

Two new sheets under `world/traffic/`, read by the schedule build (see [decision 1](#decisions-for-the-owner)) and by the `traffic` rule factor.

| Field | Sheet | Type | Required | Rule |
|---|---|---|---|---|
| `id` | both | string | yes | slug |
| `name` | both | string | yes | for people |
| `class` | `street-speeds` | string | one of four | `primary`, `secondary` or `residential` |
| `class` | `signals` | array of 2 strings | one of four | the two classes that meet, sorted, such as `["residential", "secondary"]` |
| `streets` | both | array of strings | one of four | road slugs. Every segment on them, or every intersection on them |
| `segments` | `street-speeds` | array of strings | one of four | segment ids |
| `intersections` | `signals` | array of strings | one of four | intersection ids |
| `areas` | both | array of strings | one of four | district slugs. Every segment or intersection whose midpoint is inside |
| `services` | both | array of strings | no | `services` ids. Without it, every day type |
| `periods` | both | array of strings | no | `periods` ids. Without it, the whole day |
| `speed_kmh` | `street-speeds` | integer | yes | 5 to 100 |
| `frequency` | `signals` | decimal | yes | 0 to 1: the share of passes held |
| `low_s`, `high_s` | `signals` | integer | yes, unless `cycle_s` | 0 to 300: the shortest and longest wait |
| `cycle_s`, `offset_s` | `signals` | integer | no | a fixed cycle, below |

**The cascade.** For a segment on a service date and period, the speed is the one from the most specific matching record: `segments`, then `streets`, then `areas`, then `class`. The same holds for an intersection's signal. An intersection that no `signals` record matches has no signal and no wait.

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

### The factor inputs: `slowdowns` and `waits`

Two new disruption sheets, `world/disruptions/slowdowns` and `world/disruptions/waits`. They are the same family as `delays`: the [common fields](../behaviors/disruption.md#fields-common-to-every-record-but-an-attached-alert) (`id`, `name`, `added`, `start`, `end`, `profiles`, `services`, `periods`), the same effective windows and the same frozen-history guard. They can carry an attached alert.

| Field | Sheet | Type | Required | Rule |
|---|---|---|---|---|
| common fields | both | | | as for `delays` |
| `segments`, `streets`, `areas` | `slowdowns` | array of strings | exactly one | where |
| `intersections`, `streets`, `areas` | `waits` | array of strings | exactly one | where |
| `low_kmh`, `high_kmh` | `slowdowns` | integer | yes | 5 to 100, `low_kmh` not above `high_kmh`: the slowed speed range |
| `frequency` | both | decimal | no | 0 to 1. The share of passes affected. Without it, `1` for a slowdown and required for a wait |
| `low_s`, `high_s` | `waits` | integer | yes | 0 to 300: the duration range |

A record **replaces** the typical value where it matches, for the passes it affects. When two records match one segment or intersection in one period, the more specific one wins (segments over streets over areas), then the first id by bytes, as for two detours.

Example, the route 7 afternoon congestion moved onto its street:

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

New codes, with the rest of [validation.md](../world/validation.md):

| Code | Rule |
|---|---|
| T1 | No two road features share more than a point. (Fails today on the four ring features.) |
| T2 | No road slug contains `--`. |
| T3 | Every edge of a bus alignment lies within 2 m of one road feature along its whole length. A shape that leaves the street grid fails here. |
| T4 | Every bus stop lies within 5 m of a road. |
| T5 | `street-speeds` has a `class` record for every class, service and period, so every segment has a speed. No two records at one level of the cascade match the same segment, service and period. The same for `signals`, for intersections. |
| T6 | Every name in `streets`, `segments`, `intersections` and `areas` is an existing road, derived id or district. |
| T7 | A `signals` record has `low_s` and `high_s` or `cycle_s`, never both. `offset_s` is below `cycle_s`, and `frequency × cycle_s` is a whole number. |
| D9 | A slowdown or wait has exactly one of its place fields, and `low_` is not above `high_`. |
| D10 | A slowdown or wait matches at least one segment or intersection that a bus route uses, so a record never does nothing by mistake. |

## The motion model

### Which times are the truth

The schedule's running time between stops today is distance at the bus mode's 20 km/h. Two ways for traffic to meet it:

| | A. Keep the schedule | B. Write the schedule from the typical day |
|---|---|---|
| The timetable | Unchanged | Each stop-to-stop time is the typical day's expected time for the trip's period: lengths at typical speeds, plus each signal's expected wait (frequency times mean duration), rounded half up |
| `baseline` | Unchanged bytes | Still exactly on schedule, but on the new schedule, so its bytes change once |
| `realistic` with typical traffic | Late wherever typical traffic is slower than 20 km/h, early and holding at stops where it is faster | Roughly on time. Lateness comes from the spread of waits and dwells, and from slowdown records |
| Route 7 off-peak | Typical running about 1,218 s against 1,152 s scheduled: about a minute late per loop, carried into the next | On time on average |
| Route 7 weekday pm-peak, core at 15 km/h | Running about 2,040 s against 1,152 s: about 15 minutes late per loop, more than the layover absorbs, so lateness grows through the peak | The schedule allows about 2,040 s, and the block builder adds buses for the peak, as an agency would |
| Rules touched | None | "A factor never changes the schedule" still holds: the typical day is world data, not a factor. `baseline` bytes change once, under the pre-release exception |

Under either choice `baseline` keeps its simple motion: constant speed between stops, no waits, no draws. Street motion appears only when a profile turns traffic on.

Recommendation: **B**. A real agency writes its timetable from observed running times. A feed whose buses are fifteen minutes late every evening tests nothing a tool cares about. Under B a "bad day" is a slowdown record, and lateness means what it means in a real feed.

The cost of B is history. It is the one part of this proposal that changes past output: every bus trip's times, `baseline` included, for every date. The owner's ruling allows it ("we're in an initial world-building mode so we can be fast and loose with building things out and not worry about history. bookmark this as something to get stricter about post-v1"). The pull request says which outputs changed and updates the pinned `baseline` digest with its reason. After v1 a change to the typical day would be a timetable change, made by the dated services that [disruption.md open question 1](../behaviors/disruption.md#open-questions) recommends: a new `services` record from a start date, the old one ended, both trip sets in the zip.

### A leg of a trip

A leg is the run from stop `i` to stop `i+1`. Its period is the one that holds its scheduled departure from stop `i`, as for running-time delays. The leg's path is cut into pieces at segment boundaries and stop lines.

- **Running.** Each piece takes its length divided by its segment's speed. Speed is constant on a piece. There is no acceleration: a bus goes from its speed to 0 at a stop line and back. That is the simplest motion that still shows a clear stop at a red, since the feed samples every 5 s.
- **Waiting.** At each signal on the leg the bus stops at the stop line for the drawn wait, which may be 0.
- **The total.** The leg's running time is the sum of its pieces and waits, rounded half up to whole seconds. The last running piece absorbs the rounding, under half a second.
- **A near-side stop.** A stop within 20 m before a signal's centre, or at it, serves the wait during its dwell. The bus leaves when both are done: its dwell becomes the larger of the dwell and the wait. Three of route 7's stops, at ring corners, and both of route 2's mid-trip intersections are like this. A far-side stop does not merge: the bus waits at the stop line, crosses, then dwells.

### Composition

The leg's traffic time `T_i` replaces the schedule's running time in the [actual timeline](../behaviors/disruption.md#the-actual-timeline): `e_i = T_i - r_i`, plus every running-time delay on the leg. Under B, `e_i` is often negative: a bus that meets no red runs ahead. It arrives early and holds at the stop until its scheduled departure, because every stop is a timepoint. Lateness never goes below zero leaving a stop.

The framework's order gains one step, before running time: **streets**, which computes each leg's `T_i` from slowdowns, waits and the typical day. Dwell scatter is unchanged and adds to the dwell. Running-time delays stay valid for buses, for causes tied to a route rather than a street. New bus congestion should be a slowdown, and the route 7 record moves onto streets (below). Layover recovery is unchanged: the scheduled layover absorbs lateness up to its length, and the rest carries into the next trip.

### The draws

| Draw | Key fields after seed and name | Uses |
|---|---|---|
| Typical signal wait, factor `traffic` | trip id, service date, intersection id, pass | u0 against `frequency`, u1 for the duration |
| Wait record | the same, with the record id as the name | the same |
| Slowdown record | trip id, service date, segment id, pass | u0 against `frequency`, u1 for the speed |

- A bus is held when `u0 < frequency`. The wait is `low_s + floor(u1 * (high_s - low_s + 1))` seconds. A slowed speed is `low_kmh + floor(u1 * (high_kmh - low_kmh + 1))` km/h. Only exact operations, as for running-time delays.
- **Pass** is an integer: 1 the first time the trip's path crosses that intersection or runs that segment, 2 the second. No route crosses one twice today.
- The trip id and service date name the vehicle, since a trip belongs to one block. So the same vehicle at the same intersection on the same pass always gets the same wait.
- Typical speeds are not drawn. A typical block has one speed per period, so a tester knows it exactly.

## What each feed shows

### VehiclePositions

| Moment | `current_status` | `stop_id` and `current_stop_sequence` | `speed` | Position |
|---|---|---|---|---|
| Running on a piece | `IN_TRANSIT_TO` | the next stop | the piece's speed, m/s | along the shape |
| Held at a signal | `IN_TRANSIT_TO` | the next stop | 0 | the stop line |
| Dwelling, including a merged wait | `STOPPED_AT` | this stop | 0 | the stop |

A signal hold is never `STOPPED_AT`. A tool sees a bus at speed 0, mid-block, in transit, which is what a real feed shows at a red. Bearing follows the shape, as today.

### TripUpdates

Predictions keep the framework's rule: they project, they never prophesy ([dwell-scatter.md](../behaviors/dwell-scatter.md#predictions)). In transit on a leg, the predicted arrival at the next stop is:

- the rest of the current piece at the speed the bus shows,
- the rest of the leg at each segment's expected speed, without its draw,
- each signal still ahead on the leg at its expected wait, frequency times mean duration,
- while held, the expected rest of the wait given how long it has lasted.

Later legs follow the schedule, as now. This replaces today's rule that a bus in transit has an exact arrival. That rule held because a delay's speed covered the whole leg. With signals the bus does not know its next red, and a prediction that did would be an oracle. Expected values keep predictions honest: right on average, wrong pass by pass, corrected as the bus runs, like a real feed.

### Alerts

Nothing by default. Congestion is not news to riders. A congestion alert stays an explicit `alerts` record, attached to a slowdown or wait, or standing alone.

### The update step

The feed's 5 s step bounds what a tool can recover, as in the table at the top. The step stays 5 s. A tester who wants a coarser feed polls less often.

## Ground truth

The inputs are published so a tool can be scored. Each file is a function of the build, the profile, the seed and the service date, served under the profile prefix like the feeds: `/p/<profile>/truth/...?date=YYYY-MM-DD`. Each carries the realtime `ETag` scheme, with `feed_version` and the service version, so a truth file and a feed from one build always agree. Past dates follow the same frozen-history rules as the feeds.

| Path | Format | Holds |
|---|---|---|
| `/truth/streets.geojson` | GeoJSON, canonical form | Every segment with a bus on it: id, road, class, length, and per period its running speed, its travel speed (with expected waits), its slowdown range and frequency, and the record that set it |
| `/truth/signals.csv` | CSV | One row per intersection and period: id, position, frequency, `low_s`, `high_s`, expected wait, source record |
| `/truth/waits.csv` | CSV | One row per realised pass: trip id, start date, vehicle id, intersection id, pass, arrival at the stop line (Unix seconds), wait |
| `/truth/vehicle?at=&vehicle=` | JSON | One vehicle's exact state at a moment: segment, distance, running, held or dwelling, exact speed, and its lateness so far split into running, waits and dwell |

If every crossing a bus uses has a signal, a weekday's `waits.csv` has about 5,000 rows, 3,162 of them route 7's.

### Scoring

A small tool, `tools/traffic_score.py`, reads a tool's output in a plain CSV and the truth files, and prints:

1. **Segment speed error**: mean absolute error of segment speed by period, km/h, over segments with at least 10 passes.
2. **Signal wait error**: mean absolute error of mean wait per intersection and period, seconds, and how many signals the tool found of those with a frequency of 0.2 or more.
3. **Corridor delay error**: mean absolute error of mean lateness by route, direction and period, seconds.

## What it costs to build

### Proposed plans, in order

| Plan | Depends on | Scope |
|---|---|---|
| `street-model` | none | Remove the ring overlap. Derive segments and intersections. Match bus shapes. Rules T1 to T4. `/world/streets.geojson` |
| `traffic-records` | `street-model` | The `street-speeds`, `signals`, `slowdowns` and `waits` sheets, the cascade, rules T5 to T7, D9 and D10 |
| `traffic-schedule` | `traffic-records` | The schedule from the typical day (decision 1). New pinned digests, with the reason |
| `traffic-motion` | `traffic-records` | Legs, pieces, waits, draws, near-side merge, bound, cache. The `traffic` rule factor in `realistic` from a dated entry |
| `traffic-feeds` | `traffic-motion` | Positions held at stop lines, predictions with expected waits |
| `traffic-truth` | `traffic-motion` | The truth endpoints and `tools/traffic_score.py` |
| `downtown-traffic` | `traffic-schedule`, `traffic-motion` | The first profile (decision 5), with `factor_stats.py` tables |
| `route-7-on-streets` | `downtown-traffic` | End `bus-7-west-congestion`, add `west-4th-pm-slowdown` the same day |

The viewer needs no plan. It already moves vehicles along their shapes from the feeds (below).

### What changes in the code

- `world.py` and `validate.py`: read the new sheets, derive segments and intersections, check the new rules.
- `schedule.py`: under B, stop-to-stop times from the typical day in place of distance at `speed_kmh`. `run_time_s` overrides still win.
- `realtime.py`: `Model.runs` builds each bus leg from pieces and waits. `_vehicle` places a bus on a piece or at a stop line, with its status and speed. `block_at` predicts with expected waits. `Perturbation` gains the street step, and its bound adds each leg's worst case.
- `disruptions.py` and `profiles.py`: the two new record kinds and the `traffic` rule factor.
- `service.py`: the truth endpoints.

### Performance

The service computes any moment on demand, so the timeline must stay cheap.

- **Pieces are per pattern.** A pattern's segments, intersections and stop lines are fixed for a build, computed once at start.
- **More draws.** A route 7 trip makes 8 dwell draws today. With traffic it adds 31 wait draws. A weekday-peak request adds a few thousand keyed draws, each one SHA-256.
- **A longer walk.** The bound of a route 7 trip grows by up to 31 waits of 40 s, about 1,240 s, more than its layover. Few route 7 trips stay resets, so a walk may cover a block's whole day: about 20 trips and 800 draws per block.
- **A cache.** Each block's runs are cached per service date, canonical profile and seed, in memory and least recently used. The function stays pure, so replicas agree with or without the cache. The existing test that holds a weekday-peak request under 2 s stays, and the plan measures it.

### The viewer's motion rule

The [rule for smooth motion](../screens/map-viewer.md#vehicles) slides a vehicle between reported positions at constant speed. It needs no change and stays true: the viewer never draws a vehicle where the feed has not been. At 1 times speed a wait of 5 s or more shows as a bus standing at the stop line across updates. At 60 times one update is a minute, so a red inside it is not seen, and the bus looks like it crawls through the block. A signal layer from `/world/streets.geojson` could come later. It is not needed for this.

## What is left out

In the owner's words: "I don't think we want to get into actually simulating traffic and queuing, those can just be baked into factor inputs that can apply slowdowns to segments and waits to intersections with durations+frequencies". So speeds and waits are inputs. The service never computes them from other buses or from cars.

| Left out | Why | What adding it would need |
|---|---|---|
| Cars and queues that grow | A queue depends on what arrived before, which breaks random access and makes the result uncheckable | An author bakes a queue into a longer, more frequent wait or a lower speed for the hours it lasts |
| Bunching from interaction | A bus that slows the next one makes every vehicle depend on others | A cause-and-effect rule ([determinism.md](../behaviors/determinism.md#cause-and-effect-between-factors)) on scheduled times, after this is built |
| Transit signal priority | It needs the signal to know the bus is late, so the wait depends on lateness | A wait whose frequency falls with the bus's lateness. Possible, because lateness at a signal is known by then |
| Incidents that block a lane | A one-off event with a start, an end and a place | A slowdown or wait record with free hours ([disruption.md open question 5](../behaviors/disruption.md#open-questions)) |
| Acceleration curves | They add little at a 5 s step | A fixed rate in each piece, if a tool's speed traces need it |
| Turn penalties and lanes | The base map has no lanes or turns | Lane and turn tags on roads, then a wait at turns |
| Traffic for rail and subway | They do not run on streets | Nothing. Slow zones stay `delays` |

## Decisions for the owner

1. **The schedule.** Recommend B: write bus stop-to-stop times from the typical day, so `realistic` is roughly on time and a slowdown makes it late. It changes every past bus time once, `baseline` included, under the pre-release exception. With A the schedule and `baseline` stay untouched, but route 7 runs about 15 minutes late every weekday evening and buses hold at stops wherever typical traffic is faster than 20 km/h.
2. **Where speeds are set at first.** Recommend by class, with the downtown core as one area (the Origin district) in the pm peak. Per-segment speeds stay possible but unused at first. The alternative, a speed on each of route 7's 32 blocks, is more to review and tells a tool little more.
3. **Signals at first.** Recommend by class of intersection: every crossing of a secondary street, with one or two per-intersection wait records for a busy corner. The alternative, all 31 of route 7's crossings by hand, is a long first change for the same feed.
4. **The ground truth format.** Recommend GeoJSON for segments, CSV for signals and realised waits, and JSON for one vehicle, served by the service under the profile prefix. The alternative, committed static files, cannot follow profiles and seeds.
5. **The first profile.** Recommend a weekday with a slow downtown core in the pm peak: secondary streets 25 km/h, residential 20, primary 35, the Origin district 15 km/h in the weekday pm peak, ring crossings held 40% of passes for 10 to 40 s (60% for 15 to 45 s in the pm peak). Then the route 7 slowdown on West 4th Avenue as a `realistic` record. The alternative, starting with the outer routes, shows little: their segments are kilometres long.
6. **The ring overlap.** Recommend deleting the four `secondary` ring features and making the four grid 4th streets `secondary` end to end. It changes no feed output but `feed_version`. The alternative, splitting each into three features, keeps the outer parts `residential` and adds eight features.

Two notes for the owner, not decisions:

- The current route 7 record, `bus-7-west-congestion`, is named for West 4th Avenue, but its stretch from `bus-0085` to `bus-0088` also covers about 740 m of South 4th Street. Moving it onto streets fixes that.
- Every other part of this proposal keeps history as it is. Records start no earlier than the day they merge, and the old route 7 record ends the day its replacement starts.
