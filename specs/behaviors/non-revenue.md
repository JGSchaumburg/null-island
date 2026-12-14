# Behavior: depots and non-revenue movement

## Rule

Every vehicle has a working day. It starts at a **depot**, drives empty to the first stop of its block, runs its trips, and drives empty back. Between trips it may lay over at a terminal, drive empty to the next trip's first stop, or go back to the depot for a while. Each empty drive is a **deadhead**: a pull-out from the depot, a pull-in to it, or a reposition between trips. A deadhead has a path on the network, a running time and a time to leave. A depot is a bus garage or a rail yard on the map, with a gate or a lead where its vehicles join the network.

The vehicle day is world data. It follows from the blocks, the depots and the network by the rules below, with no hand-written run. It changes nothing in the public feeds by default: vehicles not in service are excluded from the realtime feed, as they are today. The day is there for the operations feeds that will carry it ([TODS](#the-operations-feeds)), for the map viewer when asked ([the viewer](#the-viewer)), and for a profile that asks to see empty runs ([inclusion](#inclusion-by-profile)).

The project owner agreed to the item on 2026-12-13: "A bus garage and a rail yard. Today vehicles appear at their first stop and vanish at their last. Real feeds have pull-outs, pull-ins and deadheads, and the operations standards we work with are built around them." His standing rule, kept here: vehicles not in service are excluded from the realtime feed.

## Applies To

The base map (depot features, [base-map.md](../world/base-map.md#depots)), the validator (rules [M15 to M17](../world/validation.md#map)), a planned `depots` sheet, the realtime state, VehiclePositions under a profile that includes empty runs, the map viewer, and planned operations exports. Not the GTFS Schedule feed, which keeps its `block_id` and gains nothing.

## Details

### What is built

The design was written on 2026-12-13 and waits for the owner's [decisions](#open-decisions-for-the-owner). Each part is built by one plan, in this order:

| Part | Plan | Built |
|---|---|---|
| This design, the depot kinds and rules M15 to M17, and three depots on the map: Waypoint Garage, Epsilon Outstation and Bearing Yard | `garage-and-yard` | Yes |
| The downtown answer ([decision 2](#open-decisions-for-the-owner)) and a subway yard ([decision 3](#open-decisions-for-the-owner)), so every route and line has a depot | `more-depots` | No |
| The `depots` sheet, fleet sizes, numbered units and their daily assignment | `depot-records` | No |
| Bus deadhead paths over the street model, at typical speeds | `bus-deadhead-paths` | No |
| Rail and subway deadhead paths over the alignments and the leads | `rail-yard-leads` | No |
| The vehicle day in the realtime state: report, pull-out, pull-in, mid-day pull-ins, repositions | `vehicle-day` | No |
| The realtime rule checked, and the `non-revenue` factor that includes empty runs | `non-revenue-realtime` | No |
| Fleet numbers as vehicle ids in the realtime feeds ([decision 5](#open-decisions-for-the-owner)) | `fleet-numbers-in-realtime` | No |
| The viewer's empty runs toggle | `viewer-empty-runs` | No |
| A TODS export | `tods-export` | No |

Until a part is built, the rules below for it describe what it will do, and the code does what the other specs say today. The GTFS Schedule feed already has `block_id` on every trip ([trips.txt](../feeds/gtfs-schedule.md#tripstxt)), so no plan adds it.

### Depots

A depot is where vehicles are kept, cleaned, fuelled and repaired, and where operators report for work. It has two halves:

- **On the map**, its ground: a `depot` site with its buildings, and for a bus garage its parking apron, its bays and its gates, for a rail yard its tracks and the lead that joins a line ([base-map.md](../world/base-map.md#depots)). Drawn by a committed script, [`tools/world/depots.py`](../../tools/world/depots.py).
- **In a record** (planned, plan `depot-records`), its operations: which routes or lines it serves, when operators report, and its fleet.

**The site rules.** A depot serves routes or lines of one mode. A bus garage's gates open onto a road of the same road network as the termini of every route it serves, since a bus deadhead runs on roads. A rail yard's lead joins an alignment of its mode, and every line it serves is reachable from there over the mode's alignments. The site lies close to the termini it serves, so deadheads are short, and on open land: not on a park, a lake, a station, a venue site (the stadium or the university) or another depot.

**The road networks today.** The roads of the base map form three networks that do not meet ([streets](../world/streets.md#the-streets-today)):

| Network | Roads | Bus routes |
|---|---|---|
| The ring | Radius Road, Shore Road, Equator Street East and West, Meridian Avenue North and South, Northeast Boulevard | 1 to 6 |
| The downtown grid | the 34 grid streets | 7, 9, 10 and 11 |
| Epsilon Isle | Epsilon Loop Road | 8 |

So no one garage can reach every bus route by road today. Epsilon Isle has no road link at all: Epsilon Bridge carries rail only.

**Rail and subway.** The subway runs underground and its alignments share no point with the rail alignments, so subway and rail cannot share a yard without a new connecting track. The rail lines share Origin Terminal, and the two subway lines share City Hall, so one yard per mode can serve both of its lines.

**The depots today.** Built by `garage-and-yard`:

| Depot | Id | Mode | Serves | Where | Size | Capacity |
|---|---|---|---|---|---|---|
| Waypoint Garage | `depot/waypoint-garage` | bus | routes 1 to 6 | Eastport, north side of Equator Street East, 180 m east of Radius Road. Two gates onto Equator Street East, 224 m and 357 m from the Easting Station bus stop where routes 1, 4 and 5 start | 200 m by 150 m, 3.0 ha | 92 bays |
| Epsilon Outstation | `depot/epsilon-outstation` | bus | route 8 | Epsilon Isle, inside the loop of Epsilon Loop Road, one gate 405 m from Epsilon Landing | 78 m by 49 m, 0.4 ha | 4 bays |
| Bearing Yard | `depot/bearing-yard` | rail | R1 and R2 | Beside the Headway Line between East 8th Avenue and Farebox Lane. The lead leaves the line 1.1 km from Origin Terminal, where both lines start | 517 m by 63 m, 3.3 ha, six storage tracks and a two-track shop | 12 trains |

Why each site:

- **Waypoint Garage.** Easting is the busiest bus terminal: 16 of the 44 weekday blocks of routes 1 to 6 start there, and 16 of 59 if the downtown routes join them ([decision 2](#open-decisions-for-the-owner)). Eastport is the industrial district, and the open land across Equator Street East from Nil-Nil Stadium is on the ring's network, 180 m from Radius Road. It is not on the stadium site, a park or a station, and it keeps clear of the stadium's three lots: Equator Street East lies between the garage and Lot A, 36 m away at the nearest, and Lot A's entrance is 145 m east of the garage's east gate. It leaves Equator Street East between the downtown grid and Radius Road clear for [decision 2](#open-decisions-for-the-owner).
- **Epsilon Outstation.** Route 8's buses cannot reach the main island by road, so they are kept on the isle, beside the road their route runs on, next to Epsilon Landing where every route 8 block starts and ends.
- **Bearing Yard.** Both rail lines start at Origin Terminal, so a yard near it serves both with short pull-outs. Downtown has no room for a yard 500 m long, so it lies beside the Headway Line just past the grid's east edge, on open land between the line and Equator Street, 140 m from the grid's last avenue and 110 m from Radius Road, with room for its lead to leave the line before the yard.

### The vehicle day

A vehicle's day is its block's trips in order, framed by deadheads. Times are seconds from midnight of the block's service date, as for the trips.

| Moment | When |
|---|---|
| Report | the gate departure minus the depot's `report_s` |
| Pull-out leaves the depot | `d_1 - pull_out_s - D_out` |
| Pull-out reaches the first stop | `d_1 - pull_out_s` |
| Trips | as the block and the actual timeline say |
| Pull-in leaves the last stop | `a_n`, the last trip's last arrival |
| Pull-in reaches the depot | `a_n + D_in` |
| Sign-off | the depot arrival plus the depot's `sign_off_s` |

`d_1` is the block's first departure and `a_n` its last arrival, actual ones under a factor. `D_out` and `D_in` are the deadheads' running times. `pull_out_s` is the mode's ([service.md](../world/service.md#fields)): the vehicle still waits at its first stop for that long before its first trip, as today.

**Between trips.** For a gap `g` from a trip's last arrival to the next trip's first departure:

1. When the next trip starts where the vehicle is and `g` is at most `max_turnaround_s` (1,200 s), it turns around at the terminal, as today.
2. When `g` is at least `D_in + D_out + pull_out_s + min_layup_s`, it **pulls in** at once and **pulls out** again to reach the next trip's first stop at `d - pull_out_s`. `min_layup_s` is **1,800 s**: a shorter stay at the depot is not worth the drive.
3. Otherwise, when the next trip starts where the vehicle is, it **lays over** at the terminal, parked and out of the public feed, as today.
4. Otherwise it **repositions**: it leaves at once and drives empty to the next trip's first stop, and waits there.

Under today's block rule ([service.md](../world/service.md#vehicle-blocks)) every trip of a block starts where the one before it ended, so case 4 arises only when trips are taken out by a [cancellation](#disruptions-detours-and-traffic). A later block rule that strings trips of different routes or termini together gets repositions from case 4 with no other change.

The seed has many long gaps. On a weekday 724 gaps between trips are longer than 20 minutes, and route 7's longest is 128 minutes. Routes 9, 10 and 11 add none: their buses run all day with gaps of 5 minutes at most. Rule 2 sends the long ones home.

**Paths.**

- A **bus** deadhead runs on roads, over the [street model](../world/streets.md): the shortest path by length over segments from the point on its road nearest the gate to the point on its road nearest the stop, or the reverse. It may turn at any intersection and run a segment either way. Of two paths of equal length, the one whose list of segment ids is first by bytes wins. A garage with two gates uses the one whose path is shorter, then the first by id.
- A **rail or subway** deadhead runs on track: the shortest path over the alignments of its mode, joined where two of them share a point (Origin Terminal for rail, City Hall for the subway), and the depot's lead, joined to its line where the lead's end lies. It starts at the lead's yard end. It passes stations without stopping.
- Moves inside a depot are not modelled. A vehicle is in its depot from its pull-in's arrival to its next pull-out's departure.

**Running times.** Whole seconds, rounded half up once per deadhead.

- A bus deadhead runs each piece at its segment's typical speed for the period that holds the deadhead's departure, plus the expected wait at each signal it crosses mid-path, as a timetabled trip does ([traffic](traffic.md#which-times-are-the-truth)). The typical day built by `traffic-records` is neutral: every segment at 20 km/h, the bus mode's `speed_kmh`, with no signals. When `downtown-traffic` lands the first typical day that differs, deadhead times change with it. A deadhead does not stop.
- A rail or subway deadhead runs on the line at its mode's `speed_kmh` and on depot track (the lead) at **15 km/h**, a yard speed.

**Deadheads today**, from the depots on the map, at 20 km/h for buses, 50 km/h on the rail line and 15 km/h on the lead. No depot reaches the downtown routes 7, 9, 10 and 11 by road today; the rows marked *decision 2* are Waypoint Garage's pull-outs to them if Equator Street East is carried 850 m west to the grid, as recommended:

| Depot | To | Path | Time |
|---|---|---|---|
| Waypoint Garage | Easting Station (routes 1, 4, 5) | 224 m | 0.7 min |
| Waypoint Garage | Northeast Boulevard & Radius Road (route 6) | 2,135 m | 6.4 min |
| Waypoint Garage | Almanac Station and Southing Station (routes 2 to 5) | 4,047 m each | 12.1 min |
| Waypoint Garage | Headway Heights Station (route 6) | 6,416 m | 19.2 min |
| Waypoint Garage | Westing Station (routes 2 and 3), the longest | 7,869 m | 23.6 min |
| Waypoint Garage, *decision 2* | Compass Row Station (route 9) | 1,174 m | 3.5 min |
| Waypoint Garage, *decision 2* | East 4th Avenue & North 4th Street (route 7) | 2,674 m | 8.0 min |
| Waypoint Garage, *decision 2* | Zero Market Station (routes 10 and 11) | 3,224 m | 9.7 min |
| Waypoint Garage, *decision 2* | Eichler Station (route 10) | 4,173 m | 12.5 min |
| Waypoint Garage, *decision 2* | Longitude Station (routes 9 and 11), the longest downtown | 4,374 m | 13.1 min |
| Epsilon Outstation | Epsilon Landing Station (route 8) | 405 m | 1.2 min |
| Bearing Yard | Origin Terminal (R1 and R2) | 1,207 m, 94 m of it on the lead | 1.7 min |
| Bearing Yard | Headway Heights (R1) | 5,171 m | 6.5 min |
| Bearing Yard | Epsilon Point (R2), the longest | 8,878 m | 10.9 min |

### The fleet

- **Size.** A depot's peak is the most blocks its routes or lines have on any one service: each block is one vehicle for its day. Its fleet is the peak plus a fifth of it for spares, rounded up: `peak + ceil(peak / 5)`. A 20 per cent spare ratio is a common planning figure for a bus fleet. The fleet fits in the depot: capacity is at least the fleet.
- **Units.** Each vehicle is a numbered **unit**, `<mode>/<number>`, such as `bus/1042`. A depot's record gives its first number, and its units count up from there. A unit added to a fleet takes the next number, so no unit is renumbered.
- **Assignment.** On each service date, a depot's blocks, in order of pull-out time and then block id by bytes, take its units in the order of a keyed hash: the SHA-256 of the key `("null-island/fleet/v1", depot id, service date, unit id)` in the [key encoding](determinism.md#the-key), smallest first. The units left over are that day's spares. The fleet is world, not a factor: the assignment is the same under every profile and seed, `baseline` included, and any date is computed alone.
- A unit is never on two blocks at once: a depot's last sign-off of a service date is before its first report of the next date (rule planned with `depot-records`).

| Depot | Peak (weekday blocks) | Fleet | Capacity |
|---|---|---|---|
| Waypoint Garage | 44: route 1 6, route 2 8, route 3 6, route 4 8, route 5 12, route 6 4 | 53 | 92 |
| Epsilon Outstation | 2 | 3 | 4 |
| Bearing Yard | 8: R1 4, R2 4 | 10 | 12 |
| Downtown (decision 2) | 15: route 7 5, route 9 6, route 10 2, route 11 2 | 18 | |
| Waypoint Garage with downtown, if decision 2 goes as recommended | 59: the 44 above and the 15 downtown | 71 | 92 |
| Subway yard (decision 3) | 20: V 10, C 10 | 24 | |

**Vehicle ids in the realtime feed.** Today a vehicle's `vehicle.id` is its block id, `route/bus-7/weekday/3`, and its `label` is `7 #3` ([vehicles in service](../feeds/gtfs-realtime.md#vehicles-in-service)). A block is a day's work, not a vehicle. The reference says a vehicle `id` is the "Internal system identification of the vehicle. Should be unique per vehicle, and is used for tracking the vehicle as it proceeds through the system", and the best practices ask that it "uniquely and stably identify a vehicle over the entire trip duration". After [decision 5](#open-decisions-for-the-owner), as recommended, `vehicle.id` is the unit id and `label` its number, `1042`. The block stays in the schedule feed, joined through `trip_id`.

### What each public feed shows

**GTFS Schedule.** No change. `trips.txt` keeps `block_id`, which GTFS defines as identifying "the block to which the trip belongs. A block consists of a single trip or many sequential trips made using the same vehicle". No depot, deadhead or unit is in it: GTFS has no place for a location riders never use.

**GTFS Realtime, by default.** No change to any byte. Vehicles not in service are excluded from the realtime feed: a vehicle is in VehiclePositions exactly when the [in-service rule](../feeds/gtfs-realtime.md#vehicles-in-service) holds, as today.

- **Around a pull-out**, the vehicle leaves the gate at `d_1 - pull_out_s - D_out`, out of the feed. It enters the feed when it reaches its first stop, at `d_1 - pull_out_s`, which is the moment the 300 s rule puts it there today. The pull-out is planned to end then, so the rule and the drive agree by construction.
- **Around a pull-in**, the vehicle leaves the feed at its last arrival `a_n`, as today, the moment its pull-in starts.
- **A mid-day pull-in** leaves the feed at the trip's last arrival and comes back `pull_out_s` before the next trip, as a long gap does today.
- **After a cancelled trip** the vehicle is out of the feed from the last arrival of the trip before it that ran until `pull_out_s` before the next trip that runs, as the [cancellation rule](disruption.md#cancellations) says. It now repositions in that gap, and always arrives in time: the gap holds the cancelled trip's scheduled running time and at least two layovers, the reposition's path is no longer than the cancelled trip's path and runs no slower and with no stops, and two layovers are at least `pull_out_s` for every mode (bus 360 s, subway 480 s, rail 600 s against 300 s).

The model keeps every state, and only the realtime feeds filter it ([vehicles in service](../feeds/gtfs-realtime.md#vehicles-in-service)). The states a vehicle can be in become: in its depot, on a deadhead (pull-out, pull-in or reposition), waiting at a trip's first stop, on a trip, turning around, laid over at a terminal, and done for the day.

#### Inclusion by profile

Inclusion is a profile choice that costs little. A rule factor, **`non-revenue`**, puts empty runs in VehiclePositions. It makes no draws, changes no time and no other factor's output, and takes no setting but `seed`. Planned with `non-revenue-realtime`.

- Under it, VehiclePositions also holds every vehicle that is outside its depot and not in service: on a deadhead or laid over at a terminal. A vehicle in its depot is not in the feed.
- Such an entity has `vehicle` (`id`, `label`), `position` (`latitude`, `longitude`, `bearing`, `speed`) and `timestamp`, and **no `trip`**, no `stop_id`, no `current_stop_sequence` and no `current_status`. Its entity id is the vehicle id.
- The specification allows it. In VehiclePosition, `trip` is optional: "The Trip that this vehicle is serving. Can be empty or partial if the vehicle can not be identified with a given trip instance." A partial descriptor would be wrong here: "If the TripDescriptor does not resolve to a single trip instance (i.e., it resolves to zero or multiple trip instances), it is considered an error and the entity containing the erroneous TripDescriptor may be discarded by consumers." No `schedule_relationship` fits a deadhead: `NEW` is "An extra trip unrelated to any existing trips, for example, to respond to sudden passenger load", whose stops and times "must be specified via `StopTimeUpdate`s", and `UNSCHEDULED` "should not be used to describe trips not defined in GTFS frequencies.txt". So a deadheading vehicle carries no trip descriptor at all.
- Neither the reference nor the best practices say whether a vehicle out of service belongs in the feed. The best practices say "Feeds should cover the vast majority of trips included in the companion static GTFS dataset", which a feed meets either way. Every realtime id still exists in the schedule, because the entity names no trip, route or stop.
- TripUpdates and Alerts do not change. A TripUpdate names its vehicle only while that vehicle is in VehiclePositions on its trip, as today, so a deadheading vehicle is never named on one.
- With [decision 5](#open-decisions-for-the-owner) a vehicle keeps one id across the deadhead and the trips, so a consumer tracks it out of the depot and onto its first trip.
- A custom profile can name it today (`non-revenue`, or `dwell-scatter,non-revenue`). To see a named profile with empty runs, `realistic,non-revenue` would need a named profile to combine with a factor, which [determinism open question 2](determinism.md#open-questions) leaves open. The `non-revenue-realtime` plan answers it for this factor alone: since the factor changes no time, it may follow a named profile. If the owner wants empty runs in the default feed, `non-revenue` joins `realistic` by a dated entry from the day its pull request merges, so no past moment changes ([decision 1](#open-decisions-for-the-owner)).

### The operations feeds

Planned, not built. The Transit Operational Data Standard ([TODS](https://tods-transit.org/), [specification](https://github.com/MobilityData/transit-operational-data-standard)) "leverages the existing General Transit Feed Specification (GTFS) and extends it to include information about personnel and non-revenue service". It was last updated on 2025-04-16, version 2.1.0. Every file is optional.

Version 2.0.0 removed the files `deadheads.txt`, `ops_locations.txt` and `deadhead_times.txt` of version 1. Deadheads are now trips added to the GTFS files by **supplement** files, which match a GTFS row by its primary key and add, change or delete it.

| TODS 2.1.0 file | What this design gives it | What is still missing |
|---|---|---|
| `trips_supplement.txt` | One trip per deadhead: pull-outs, pull-ins and repositions, each with its block's `block_id`, its service, and `TODS_trip_type` (`pull-out`, `pull-in` or `deadhead`) | A shape: TODS has no supplement for `shapes.txt` yet, so the path is in the stop times only |
| `routes_supplement.txt` | One non-public route per mode that the deadhead trips belong to, as the TODS example does | Nothing |
| `stops_supplement.txt` | Each depot and each gate or lead end as a non-public stop, with `TODS_location_type` | Nothing |
| `stop_times_supplement.txt` | Each deadhead's times at the depot, at the gate, and at the first or last stop | Times at points along the path, if a consumer wants them |
| `calendar_supplement.txt`, `calendar_dates_supplement.txt` | Not needed: a deadhead runs on its block's service | Nothing |
| `vehicles.txt` | One row per unit, with `vehicle_id` equal to the realtime `vehicle.id` as TODS recommends, and `vehicle_label` | Nothing |
| `vehicle_assignments.txt` | One row per date and block, with its unit | Nothing |
| `run_events.txt` | Report, pull-out, each trip, pull-in and sign-off, if one operator works each block | Runs. The world has no operators, no meal breaks and no reliefs, so a run is not a block. A first export can say one run per block, plainly labelled |
| `employee_run_dates.txt` | Nothing | Operators |

TIDES, the other standard named in the [future extensions](../principles.md#future-extensions), records what happened rather than the plan. It needs its own spec.

### The viewer

Built with `garage-and-yard`: the viewer draws the depots by their tags, like the stadium ([map viewer](../screens/map-viewer.md#map)).

Planned with `viewer-empty-runs`: a toggle, **Empty runs**, in the legend, off by default.

- When on, the viewer reads VehiclePositions with `non-revenue` added to the profile it shows, and draws each vehicle with no trip as a hollow marker: a white fill with a ring in its mode's grey, the same shape and size as its mode's marker. It has no route colour, because it carries no route.
- Depot names are labelled from zoom 13 whether the toggle is on or off.
- A deadheading vehicle's card says `Not in service`, its vehicle id and its label, and nothing about a trip.
- It slides along a straight line between two reported positions, since it has no shape. The rule that a vehicle is never drawn where the feed has not been holds.
- The toggle is in the URL as `empty=1`, so a copied link keeps it.

### Disruptions, detours and traffic

- **A cancelled trip's vehicle** repositions when the next trip that runs starts elsewhere, pulls in when the gap is long enough by the rule above, and otherwise lays over where it is. When no later trip of its block runs, it pulls in after the last trip that ran. It never drives the cancelled trip as a trip.
- **A skipped stop** changes nothing here.
- **Detours.** A deadhead's path is planned from the world, and a detour is a factor, so in the first build a detour does not move a deadhead. A deadhead that crosses a closed stretch is a known gap ([left out](#what-is-left-out)).
- **Traffic.** Deadhead times come from the typical day, which is world data. Under the `traffic` factor a deadhead runs its planned times and makes no draws, so a pull-out never makes a first trip late. Slowdown and wait records do not touch it.
- **Frozen history and the world-building phase.** By default no realtime byte changes, so no pin moves. The vehicle day changes only the state, the planned operations exports and the viewer when asked. A depot added or moved, or a new typical day, changes deadhead times for every date, which only those outputs show. If `non-revenue` joins `realistic`, it starts from a dated entry. If fleet numbers replace block ids in the feeds, every realtime pin moves once, in that plan's pull request, under the [world-building phase](determinism.md#the-world-building-phase), which names the pins.
- **Baseline.** The vehicle day under `baseline` is exactly the planned one: every deadhead on its planned time.

### Validation

Built with `garage-and-yard`, in [validation.md](../world/validation.md#map):

- **M15.** A depot site has a whole-number `capacity` above 0 and the tags of its `depot` type. It overlaps no road, surface alignment, park, lake, venue site, parking lot outside it or other depot, and no station or bus stop lies within 20 m of it.
- **M16.** A bus depot holds a parking apron and at least one gate, and its capacity and its apron's are the number of its bays. Every bay, gate and depot building lies in a depot. A gate lies on its depot's outline and within 15 m of a road. The apron is a parking area under [M14](../world/validation.md#map), the stadium's parking rule, whose entrance its depot's gates serve.
- **M17.** A rail or subway depot has at least one lead, and its tracks are of its mode. A track lies inside its depot, except a lead, which runs from inside its depot to a point within 1 m of the alignment it `joins`, a line of the same mode. No track crosses a road.

Planned with `depot-records`: every route and line is served by exactly one depot, whose gates or lead reach both its terminals over its network, and a unit is never on two blocks at once.

### What is left out

| Left out | Why | What adding it would need |
|---|---|---|
| Moves inside a depot | No feed carries them | Yard tracks and bays as places in the state |
| Operators, runs, breaks and reliefs | The world has no people | A runs model, for `run_events.txt` and `employee_run_dates.txt` |
| Deadheads around a detour's closed streets | A detour is a factor and a deadhead is planned | A rule that re-plans a deadhead when its path meets a closed stretch, under the profile |
| Late pull-outs | A pull-out runs its planned time | Draws on the deadhead, carried into the first trip |
| Interlining routes in one block | Today's block rule keeps a block on one route | A block rule across routes. Repositions handle it |
| A vehicle breaking down and a spare going out | Spares are counted, not used | A breakdown factor that swaps a unit |

## Open decisions for the owner

1. **Realtime inclusion or exclusion.** Recommended: keep excluding vehicles not in service from the realtime feed by default, as the owner ruled, and offer `non-revenue` in custom profiles, with `realistic,non-revenue` allowed. If the owner prefers empty runs in the default feed, `non-revenue` joins `realistic` by a dated entry, one line.
2. **One bus garage or two.** Routes 7, 9, 10 and 11 run on the downtown grid, which no road joins to the ring. Their weekday peak is 15 blocks (route 7 5, route 9 6, routes 10 and 11 2 each), a fleet of 18. Recommended: one garage for the main island, Waypoint Garage, and a road that joins the grid to the ring: Equator Street East carried west 850 m from Radius Road to the grid's east edge, where Equator Street ends today. It is the [streets open question 1](../world/streets.md#open-questions) and gives downtown a road out. The downtown pull-outs are then 1.2 to 4.4 km (3.5 to 13.1 minutes at 20 km/h): route 9's at Compass Row 1,174 m, route 7's 2,674 m, the longest 4,374 m to Longitude Station, all shorter than the ring's longest, 7,869 m to Westing. Waypoint Garage's peak becomes 59 blocks and its fleet 71, inside its 92 bays, and Easting, with 16 of the 59 blocks starting there, stays the busiest terminal. It changes the street model (one new segment and intersection, Equator Street East split at Radius Road), so it is its own pull request after the traffic records. The alternative is a second garage on a downtown block, about 1 ha for a fleet of 18, which keeps the networks apart. Epsilon Outstation stays either way.
3. **Whether subway and rail share a yard.** Recommended: no. The subway is underground and shares no point with the rail lines, so sharing would need a new connecting track. A subway yard, Antipode Yard, at grade beyond Easting on the north side of Equator Street East east of Waypoint Garage, with a lead carrying the Cerulean Line's tunnel on under the street to a portal, serves both subway lines through City Hall. Its peak is 20 trains, its fleet 24.
4. **Whether deadheads use the traffic speeds.** Recommended: yes, the typical day's speeds and expected waits, as the timetable does, so a deadhead and a trip on the same street agree. Until the typical day lands that is 20 km/h, and it never uses a profile's draws.
5. **Whether fleet numbers replace today's vehicle ids in the realtime feed.** Recommended: replace. `vehicle.id` becomes the unit id and `label` the fleet number, which is what the specification means by a vehicle, and what TODS `vehicles.txt` joins to. It is a feed change that moves every realtime pin once, which the world-building phase allows. The alternative is to keep the block id as `vehicle.id`, put the fleet number in `label`, and carry units only in the operations feeds.

## Principles

**Inherited**
- [One source of truth](../principles.md#one-source-of-truth): the vehicle day follows from the blocks, the depots and the network. Nobody writes a run by hand.
- [Deterministic](../principles.md#deterministic): every deadhead and every unit assignment is a function of the world and the date, keyed where it is spread out, never streamed.
- [Perfect first](../principles.md#perfect-first): `baseline` runs every deadhead on its planned time, and the public feeds do not change.
- [Legible over realistic](../principles.md#legible-over-realistic): shortest paths, one yard speed, one spare ratio and one layup threshold, so a person can work out a vehicle's day by hand.
- [OpenStreetMap vocabulary](../principles.md#openstreetmap-vocabulary): depots are drawn with OSM's tags for depots, yards, parking, gates and workshops.

**Local**
- **Riders' feeds stay riders' feeds.** A vehicle that cannot be boarded is not in the public realtime feed unless a profile asks for it. Empty runs are for operations feeds and for people who choose to see them.
- **Plan, then report.** A deadhead is planned to end exactly when the realtime rules already put the vehicle at its stop, so adding the vehicle day changes no public byte.

## Open questions

1. Whether a deadhead should ever stop at a revenue stop to drop an operator, as some agencies do.
2. Whether `report_s` and `sign_off_s` belong to the depot, to the mode, or to a future runs model.
3. Whether a rail deadhead should wait for revenue trains on shared track. Today vehicles do not affect each other.
4. Whether the subway's deadheads through City Hall need a connecting track drawn on the map, or whether two alignments sharing a point is enough.
