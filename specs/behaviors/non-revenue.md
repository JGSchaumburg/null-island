# Behavior: depots and non-revenue movement

## Rule

Every vehicle has a working day. It starts at a **depot**, makes a **pull-out** to the first stop of its block, runs its trips, and makes a **pull-in** back. Between trips it may lay over at a terminal, drive to the next trip's first stop, or go back to the depot for a while. Each drive outside scheduled service is a **deadhead**: a pull-out from the depot, a pull-in to it, or a reposition between trips. A deadhead is **non-revenue** movement: no rider may board. A vehicle on a trip is in service even when nobody happens to be on board. A deadhead has a path on the network, a running time and a time to leave. A depot is a bus garage or a rail yard on the map, with a gate or a lead where its vehicles join the network.

The vehicle day is world data. It follows from the blocks, the depots and the network by the rules below, with no hand-written run. It changes nothing in the public feeds by default: vehicles not in service are excluded from the realtime feed, as they are today. The day is there for the operations feed that carries it ([TODS](#the-operations-feeds)), for the map viewer, which shows deadheading vehicles ghosted ([the viewer](#the-viewer)), and for anyone who asks the realtime feed for them with the non-revenue flag ([the flag](#the-non-revenue-flag)).

The project owner agreed to the item on 2026-12-13: "A bus garage and a rail yard. Today vehicles appear at their first stop and vanish at their last. Real feeds have pull-outs, pull-ins and deadheads, and the operations standards we work with are built around them." His standing rule, kept here: vehicles not in service are excluded from the realtime feed. He decided the design's five open questions on 2026-12-14 ([decisions](#decisions)).

## Applies To

The base map (depot features, [base-map.md](../world/base-map.md#depots)), the `depots` sheet ([transit-network.md](../world/transit-network.md#sheets)), the validator (rules [M15 to M17 and M21 to M23](../world/validation.md#map)), the realtime state, VehiclePositions with the non-revenue flag, the map viewer, and the TODS export ([the operations feeds](#the-operations-feeds)). Not the GTFS Schedule feed, which keeps its `block_id` and gains nothing.

## Details

### What is built

The design was written on 2026-12-13 and the owner decided its open questions on 2026-12-14 ([decisions](#decisions)). Each part is built by one plan, in this order:

| Part | Plan | Built |
|---|---|---|
| This design, the depot kinds and rules M15 to M17, and three depots on the map: Waypoint Garage, Epsilon Outstation and Bearing Yard | `garage-and-yard` | Yes |
| The roads that join the downtown grid to the ring ([decision 2](#decisions)) and Antipode Yard, the subway yard ([decision 3](#decisions)), so every route and line has a depot | `more-depots` | Yes |
| The `depots` sheet, fleet sizes, numbered units and their daily assignment, and rules M21 to M23 | `depot-records` | Yes |
| Bus deadhead paths over the street model, at typical speeds ([decision 4](#decisions)), in the module `null_island.deadheads` and `null-island streets --depot` | `bus-deadhead-paths` | Yes |
| Rail and subway deadhead paths over the alignments and the leads | `rail-yard-leads` | Yes |
| The vehicle day in the realtime state: report, pull-out, pull-in, mid-day pull-ins, repositions, and the factors a deadhead takes ([decision 4](#decisions)), in the module `null_island.vehicle_day` | `vehicle-day` | Yes |
| The realtime rule checked, and the non-revenue flag that adds deadheading vehicles to VehiclePositions ([decision 1](#decisions)) | `non-revenue-realtime` | Yes |
| Fleet numbers as vehicle ids in the realtime feeds ([decision 5](#decisions)) | `fleet-numbers-in-realtime` | Yes |
| The viewer's ghosted deadheads and the control that hides them ([decision 1](#decisions)) | `viewer-deadheads` | Yes |
| The TODS 2.1.0 export, `/gtfs/tods.zip` and `null-island tods` ([the operations feeds](#the-operations-feeds)) | `tods-export` | Yes |

Until a part is built, the rules below for it describe what it will do, and the code does what the other specs say today. The GTFS Schedule feed already has `block_id` on every trip ([trips.txt](../feeds/gtfs-schedule.md#tripstxt)), so no plan adds it.

### Depots

A depot is where vehicles are kept, cleaned, fuelled and repaired, and where operators report for work. It has two halves:

- **On the map**, its ground: a `depot` site with its buildings, and for a bus garage its parking apron, its bays and its gates, for a rail yard its tracks and the lead that joins a line ([base-map.md](../world/base-map.md#depots)). Drawn by a committed script, [`tools/world/depots.py`](../../tools/world/depots.py).
- **In a record** of the `depots` sheet ([transit-network.md](../world/transit-network.md#sheets)), its operations: which routes or lines it serves, when operators report and sign off, and the first number of its fleet. Built by `depot-records`.

**The site rules.** A depot serves routes or lines of one mode. A bus garage's gates open onto a road of the same road network as the termini of every route it serves, since a bus deadhead runs on roads. A rail yard's lead joins an alignment of its mode, and every line it serves is reachable from there over the mode's alignments. The site lies close to the termini it serves, so deadheads are short, and on open land: not on a park, a lake, a station, a venue site (the stadium or the university) or another depot.

**The road networks today.** The roads of the base map form two networks that do not meet, one on each island ([streets](../world/streets.md#roads-out-of-downtown)):

| Network | Roads | Bus routes |
|---|---|---|
| The main island | Radius Road, Shore Road, Equator Street East and West, Meridian Avenue North and South, Northeast Boulevard and the 34 grid streets | 1 to 7, 9, 10 and 11 |
| Epsilon Isle | Epsilon Loop Road | 8 |

Until 2026-12-14 the downtown grid was a third network: no road joined it to the ring. Since [decision 2](#decisions) five roads do: Equator Street East and West and Meridian Avenue North and South run on from Radius Road to the grid's edge, and Northeast Boulevard runs on to the grid's north-east corner. So Waypoint Garage reaches every bus route on the main island. Epsilon Isle has no road link at all: Epsilon Bridge carries rail only.

**Rail and subway.** The subway runs underground and its alignments share no point with the rail alignments, so subway and rail cannot share a yard without a new connecting track. The rail lines share Origin Terminal, and the two subway lines share City Hall, so one yard per mode can serve both of its lines.

**The depots today.** Built by `garage-and-yard`, and Antipode Yard by `more-depots`:

| Depot | Id | Mode | Serves | Where | Size | Capacity |
|---|---|---|---|---|---|---|
| Waypoint Garage | `depot/waypoint-garage` | bus | routes 1 to 7 and 9 to 11 | Eastport, north side of Equator Street East, 180 m east of Radius Road. Two gates onto Equator Street East, 224 m and 357 m from the Easting Station bus stop where routes 1, 4 and 5 start | 200 m by 150 m, 3.0 ha | 92 bays |
| Epsilon Outstation | `depot/epsilon-outstation` | bus | route 8 | Epsilon Isle, inside the loop of Epsilon Loop Road, one gate 405 m from Epsilon Landing | 78 m by 49 m, 0.4 ha | 4 bays |
| Bearing Yard | `depot/bearing-yard` | rail | R1 and R2 | Beside the Headway Line between East 8th Avenue and Farebox Lane. The lead leaves the line 1.1 km from Origin Terminal, where both lines start | 517 m by 63 m, 3.3 ha, six storage tracks and a two-track shop | 12 trains |
| Antipode Yard | `depot/antipode-yard` | subway | C and V | Eastport, north side of Equator Street East, 44 m east of Waypoint Garage. Its lead carries the Cerulean Line's tunnel on from Easting, the line's eastern end, under Equator Street East to a portal at the yard's west fence, 497 m long | 490 m by 122 m, 6.0 ha, fourteen storage tracks of 274 to 454 m and a two-track shop | 28 trains |

Why each site:

- **Waypoint Garage.** Easting is the busiest bus terminal: 16 of the 44 weekday blocks of routes 1 to 6 start there, and 16 of 59 with the downtown routes, which the garage serves since [decision 2](#decisions). Eastport is the industrial district, and the open land across Equator Street East from Nil-Nil Stadium is on the ring's network, 180 m from Radius Road. It is not on the stadium site, a park or a station, and it keeps clear of the stadium's three lots: Equator Street East lies between the garage and Lot A, 36 m away at the nearest, and Lot A's entrance is 145 m east of the garage's east gate. It left Equator Street East between the downtown grid and Radius Road clear for the road of [decision 2](#decisions), now built.
- **Epsilon Outstation.** Route 8's buses cannot reach the main island by road, so they are kept on the isle, beside the road their route runs on, next to Epsilon Landing where every route 8 block starts and ends.
- **Bearing Yard.** Both rail lines start at Origin Terminal, so a yard near it serves both with short pull-outs. Downtown has no room for a yard 500 m long, so it lies beside the Headway Line just past the grid's east edge, on open land between the line and Equator Street, 140 m from the grid's last avenue and 110 m from Radius Road, with room for its lead to leave the line before the yard.
- **Antipode Yard.** Its site follows from the subway's ends. Easting, the Cerulean Line's eastern end, is the only subway terminus with open industrial land beside it: Westing lies 214 m from Shore Road in a residential district, Northing faces the university, and Southing is residential too. The yard stands east of Waypoint Garage on the north side of Equator Street East, clear of the stadium's lots across the street, of the garage by 44 m, of Bearing Yard and of every road. Its fence keeps 33 m from the street's centre line, so the Equator Street East at Eastport stop is more than 20 m away. The lead runs on from the end of the line, the tail track a terminus already has, under the street for about 350 m and then up a ramp to a portal inside the fence: room for the climb from the tunnel, and short enough that a train reaches Easting in about two minutes at yard speed. Trains of the Vermilion Line reach it through City Hall and the Cerulean Line.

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
4. Otherwise it **repositions**: it leaves at once and deadheads to the next trip's first stop, and waits there.

Under today's block rule ([service.md](../world/service.md#vehicle-blocks)) every trip of a block starts where the one before it ended, so case 4 arises only when trips are taken out by a [cancellation](#disruptions-detours-and-traffic). A later block rule that strings trips of different routes or termini together gets repositions from case 4 with no other change.

The seed has many long gaps. On a weekday 724 gaps between trips are longer than 20 minutes, and route 7's longest is 128 minutes. Routes 9, 10 and 11 add none: their buses run all day with gaps of 5 minutes at most. Rule 2 sends the long ones home: 146 of the 724 are long enough for a mid-day pull-in and pull-out, and the other 578 are layovers. Four R1 gaps at Headway Heights are layovers only because the change of ends makes the trip to Bearing Yard and back too long. The other 2,077 gaps are turnarounds.

**Paths.**

- A **bus** deadhead runs on roads, over the [street model](../world/streets.md): the shortest path by length over segments from the point on its road nearest the gate to the point on its road nearest the stop, or the reverse. It may turn at any intersection and run a segment either way. Of two paths of equal length, the one whose list of segment ids is first by bytes wins. A garage with two gates uses the one whose path is shorter, then the first by id.
  - A gate's or a stop's road is the road nearest it, then the first slug by bytes. A gate lies within 15 m of its road ([M16](../world/validation.md#map)) and a stop within 5 m ([T4](../world/validation.md#streets)), so a path's ends are that close to them.
  - Lengths are compared in whole millimetres: each piece, a whole segment or the part of one at an end, rounded half up, then summed. So two paths that are the same length on the grid are equal, on every machine.
  - A piece of no length, where a gate's or a stop's point lies on an intersection, is not in the list of segment ids.
  - A path is matched to the streets like a detour path: its runs, and the intersections it crosses ([matching](../world/streets.md#matching-a-path-to-the-streets)).
  - A depot's **terminals** are the first and last stops of every pattern of the routes it serves. Each has one pull-out and one pull-in. A pull-in is planned from the stop to the gate. It is the same length as the pull-out, and may differ from it only where two paths tie.
- A **rail or subway** deadhead runs on track: the shortest path over the alignments of its mode, joined where two of them share a point within 1 m (Origin Terminal for rail, City Hall for the subway), and the depot's lead, joined to its line at the point of the line nearest the lead's end. A pull-out starts at the lead's yard end, the end inside its depot, and ends at a terminal station of a line the yard serves, where the station lies on its line. A pull-in runs the same path backwards. Of two paths of equal length, the one whose list of track ids is first by bytes wins. It passes stations without stopping. Built by `rail-yard-leads`, in the module `null_island.tracks`.
  - A path **reverses** where its heading turns by more than 135 degrees from the end of one piece of track to the start of the next. There the train stops while the driver changes ends, for its yard's `reverse_s` ([transit-network.md](../world/transit-network.md#sheets)). Only Bearing Yard's path to and from Headway Heights reverses: its lead faces Origin Terminal, so the train runs off the lead onto the Headway Line and reverses at the join, a turn of 173 degrees. The subway's paths through City Hall turn 90 degrees from one line to the other, which is not a reversal. Added with `vehicle-day` ([decision 6](#decisions)).
- Moves inside a depot are not modelled. A vehicle is in its depot from its pull-in's arrival to its next pull-out's departure.

**Running times.** Whole seconds, rounded half up once per deadhead.

- A bus deadhead runs each piece at its segment's typical speed for the period that holds the deadhead's departure, plus the expected wait at each signal it crosses mid-path, as a timetabled trip does ([traffic](traffic.md#which-times-are-the-truth)). The typical day built by `traffic-records` is neutral: every segment at 20 km/h, the bus mode's `speed_kmh`, with no signals. When `downtown-traffic` lands the first typical day that differs, deadhead times change with it. A deadhead does not stop.
  - A pull-out, a mid-day one included, is timed back from its arrival at `d - pull_out_s`, so its departure depends on its own running time. Its period is the one that holds its arrival. A pull-in's and a reposition's is the one that holds its departure.
  - A moment before the first period takes the first period, one after the last the last, and one in a gap between two the one before it. Today the periods run from 05:00:00 to 25:00:00 with no gap.
  - A signal's expected wait is its frequency times its mean duration, `(low_s + high_s) / 2`. A fixed cycle is red for its first `frequency × cycle_s` seconds, so its expected wait is `frequency × frequency × cycle_s / 2`. Today no intersection has a signal.
- A rail or subway deadhead runs on the line at its mode's `speed_kmh` and on depot track (the lead) at **15 km/h**, a yard speed, and stands for its yard's `reverse_s` at each reversal. Both yards have `reverse_s` 300 today. It is a starting value for the owner to adjust.

These are the **planned** times: what the vehicle day is timed from. Under a profile, a deadhead is then subject to the same factors as a trip in service on the same street or track at the same moment ([decision 4](#decisions)):

- A record that slows a place slows a deadhead that passes that place in its window, as it slows a trip: a `slowdowns` record on a segment, a `waits` record at an intersection, a signal's draw, and a running-time delay on a stretch of line or street the deadhead runs end to end. Its draws are keyed by the deadhead (its block, service date and kind, and the place) where a trip's are keyed by the trip, so a deadhead's lateness replays like a trip's.
- Factors about stops, riders or a trip's own timetable have nothing to act on, since a deadhead has no stops and carries no riders: dwell scatter, skipped stops, cancellations and alerts. A cancellation still changes the vehicle day, by the rules for [a cancelled trip's vehicle](#disruptions-detours-and-traffic).
- Each factor's rule is in [factors on a deadhead](#factors-on-a-deadhead). A factor added later says in its own spec whether and how it acts on a deadhead, by this rule.
- Under `baseline` every deadhead runs on its planned time.

**Repositions.** A bus reposition runs the shortest path over the street model from the point on its road nearest the last stop to the point on its road nearest the next trip's first stop, by the rule for a pull-out. A rail or subway reposition runs the shortest path over the mode's track graph from one station to the other, by the rule for a yard's path, passing stations without stopping. Its planned time is taken in the period that holds its departure, the scheduled last arrival of the trip before it.

#### The day as it runs

The case of each gap is decided once, on scheduled times and planned deadheads, among the trips that run on that service date. Lateness never changes a vehicle's plan, only its times.

- A **pull-out** leaves the depot at its planned time, `d_1 - pull_out_s - D_out`. A **mid-day pull-out** leaves at the later of its planned time and the moment the pull-in before it reached the depot.
- A **pull-in** and a **reposition** leave when the trip before them actually ends, at its actual last arrival.
- A deadhead's **actual running time** is its pieces under the profile's factors ([factors on a deadhead](#factors-on-a-deadhead)): their exact seconds summed and rounded half up once, plus the whole seconds of each running-time delay on it. Its lateness is the actual time less the planned one. It may be below 0 where a slowdown is faster than the typical speed.
- A deadhead that reaches the next trip's first stop early waits there, laid over, out of the feed.
- The trip after a deadhead leaves at the later of its scheduled first departure and the deadhead's arrival: late by `max(0, arrival - d_1)`. So a pull-out loses nothing in the feed until it is more than `pull_out_s` late. After a turnaround or a layover, lateness carries into the next trip as before ([the actual timeline](disruption.md#the-actual-timeline)).
- Report is the first pull-out's planned departure less `report_s`, and sign-off the last pull-in's actual arrival plus `sign_off_s`. A mid-day pull-in has neither: the world has one operator per block ([what is left out](#what-is-left-out)).

**The states.** The model keeps a vehicle's state at every moment of its day. Only the realtime feeds filter it ([vehicles in service](../feeds/gtfs-realtime.md#vehicles-in-service)).

| State | When | In the public feed |
|---|---|---|
| In the depot | Before its first pull-out leaves, and from a mid-day pull-in's arrival to the next pull-out's departure | No |
| On a deadhead | From a pull-out's, pull-in's or reposition's departure to its arrival | No |
| Laid over | At the next trip's first stop, out of service: a long gap at a terminal, or a deadhead that arrived early | No |
| Waiting | At the next trip's first stop, within `pull_out_s` of its actual departure | Yes |
| Turning around | At the next trip's first stop after a short gap, as the [in-service rule](../feeds/gtfs-realtime.md#vehicles-in-service) says | Yes |
| On a trip | From the trip's actual first departure to its actual last arrival | Yes |
| Done | From its last pull-in's arrival | No |

A vehicle on a block whose every trip is cancelled stays in the depot all day.

**Position along a deadhead.** A deadhead's path is its points: a bus's from the point on its road nearest the gate or stop it leaves to the one nearest where it goes, a train's from its lead's yard end or a station. Its **pieces** are a bus's runs, all or part of one segment each, and a train's stretches of one track between two stations or a station and the lead. Each piece runs at constant speed over its time: its length at its speed, a slowdown's speed where one holds the pass, and its share by length of each running-time delay on the leg it is part of. A bus held at a crossing stands at the crossing's point at speed 0 for the wait: a drawn wait under a profile, else the typical signal's expected wait, which is 0 today. The last piece takes the rounding to whole seconds. Distances are by [the distance rule](../world/format.md#the-distance-rule) on the path's points, with each piece's length scaled to their total. Bearing is the direction of the path where the vehicle is, as along a shape ([position along a trip](../feeds/gtfs-realtime.md#position-along-a-trip)), and speed the piece's, in metres per second.

#### Factors on a deadhead

A deadhead reads every factor in its own period: the period of its planned time, the one that holds a pull-out's planned arrival or a pull-in's or reposition's departure. Its service is its block's. Each draw is keyed ([the key](determinism.md#the-key)) by the seed, the record id or factor name, then the deadhead: its block id, its service date `YYYYMMDD`, its kind (`pull-out`, `pull-in` or `reposition`) and the trip it serves (the trip a pull-out or a reposition leads to, the trip a pull-in follows), all strings, and then the place, as the table says. So a deadhead's lateness replays like a trip's, and two deadheads of one block never share a draw.

| Factor | On a deadhead | Place fields of its draw |
|---|---|---|
| Running-time delay (`delays`) | Adds its seconds to each leg of its stretch that the deadhead runs end to end, when the deadhead's service and period are the record's. A leg is two stops in a row of a pattern of one of its routes, in its direction when it has one. A train runs it when it passes the leg's two stations one after the other on the route's own line. A bus runs it when it runs every segment of the leg, in the same order and direction, with none between. A leg two of its routes share is counted once | The station or stop id of the leg's first stop, such as `station/transfer-hill` |
| Slowdown (`slowdowns`) | Sets a bus's speed on each segment it matches, for the passes it affects, by the [cascade](traffic.md#the-factor-inputs-slowdowns-and-waits): `u0 < frequency`, then `low_kmh + floor(u1 * (high_kmh - low_kmh + 1))` km/h | The segment id, then the pass, an integer |
| Wait (`waits`) | Holds a bus at each intersection it crosses mid-path that the record matches, for the passes it affects: `u0 < frequency`, then `low_s + floor(u1 * (high_s - low_s + 1))` seconds, in place of the typical expected wait | The intersection id, then the pass |
| Typical traffic (`traffic`) | Planned with `traffic-motion`. Until then a deadhead takes the typical day's expected waits with no draw | The intersection id, then the pass |
| Dwell scatter, skipped stops, alerts | Nothing: a deadhead has no stops and no riders | None |
| Cancellations | No draw. They change the day by the [gap rules](#the-vehicle-day) | None |
| Detours | Nothing ([left out](#what-is-left-out)) | None |

Slowdowns and waits act on deadheads before they act on trips. Their effect on a trip is built with `traffic-motion` ([traffic](traffic.md#what-is-built)), with the same draws keyed by the trip. No `slowdowns` or `waits` record exists today.

**The bound.** The realtime walk of a block starts at a trip that certainly starts on time ([bounded computation](dwell-scatter.md#bounded-computation)). A deadhead's worst case is every delay on its path at its longest, every matched segment at its slowest slowed speed and every matched wait at its longest. A trip after a deadhead is certain to start on time when that worst case, carried with the lateness the trip before it can bring, still reaches its first stop by its departure. A block that an active cancellation can touch is always walked from its first trip, since its repositions depend on which trips run.

**Test vectors.** Computed by `null_island.vehicle_day` and checked by its tests.

| Seed | Record | Block | Date | Kind | Trip | Place | u0 | Seconds |
|---|---|---|---|---|---|---|---|---|
| 0 | `r1-slow-zone` | `line/rail-r1/weekday/4` | `20261214` | `pull-out` | `line/rail-r1/weekday/1/071000` | `station/transfer-hill` | 0.8783167110682073 | 113 |
| 1 | `r1-slow-zone` | `line/rail-r1/weekday/4` | `20261214` | `pull-out` | `line/rail-r1/weekday/1/071000` | `station/transfer-hill` | 0.6328852198079564 | 98 |

So under `realistic` on Monday 2026-12-14, the R1 train of block 4 leaves Bearing Yard at 06:53:32 for Headway Heights, reversing at the lead's join for 300 s,, planned to arrive at 07:05:00, five minutes before its 07:10:00 trip. Its pull-out runs from Transfer Hill to Peak Hour in the morning peak, so the slow zone adds 113 s: it reaches Headway Heights at 07:06:53 and enters the feed then, and its trip leaves on time.

**Deadheads today**, planned, from the depots on the map, at 20 km/h for buses, 50 km/h on the rail line, 32 km/h on the subway and 15 km/h on a lead. Waypoint Garage reaches the downtown routes 7, 9, 10 and 11 over the roads of [decision 2](#decisions). Their rows were measured on 2026-12-14 by a shortest-path run over the street model, from the point on Equator Street East nearest the garage's west gate, the nearer by road, to the point on its road nearest the first stop of each block's first trip. Before the roads were built the design estimated 1,174 m to 4,374 m for them, with Equator Street East alone; Eichler Station is now 365 m nearer by Northeast Boulevard. When the grid reached the ring the same day ([the grid to the ring](../world/streets.md#the-grid-to-the-ring)), three came nearer again by the new streets: East 4th Avenue & North 4th Street by 74 m, Zero Market Station by 143 m and Eichler Station by 33 m.

The bus rows are what `null_island.deadheads` computes, and `null-island streets --depot <slug>` prints, on the neutral typical day: every pull-out leaves Waypoint Garage by its west gate, and each pull-in has the same length and time as its pull-out. `bus-deadhead-paths` measured them all again on 2026-12-14. The downtown rows held. The design's other bus rows were 13 to 15 m longer than the rule gives, about the 13.4 m from each gate to its road, which the design's throwaway script counted and the rule does not: Easting Station is 210 m, not 224 m, and Epsilon Landing 392 m, not 405 m. Westing Station lost 2,758 m more. Since Equator Street joins the ring at both ends, a bus runs straight through downtown to it instead of round the ring, so Headway Heights Station is now the longest:

| Depot | To | Path | Time |
|---|---|---|---|
| Waypoint Garage | Easting Station (routes 1, 4, 5) | 210 m | 0.6 min |
| Waypoint Garage | Northeast Boulevard & Radius Road (route 6) | 2,121 m | 6.4 min |
| Waypoint Garage | Almanac Station (routes 2 and 5) | 4,033 m | 12.1 min |
| Waypoint Garage | Southing Station (routes 3 and 4) | 4,034 m | 12.1 min |
| Waypoint Garage | Westing Station (routes 2 and 3), by Equator Street through downtown | 5,111 m | 15.3 min |
| Waypoint Garage | Headway Heights Station (route 6), the longest | 6,401 m | 19.2 min |
| Waypoint Garage | Compass Row Station (route 9, 3 blocks) | 1,161 m | 3.5 min |
| Waypoint Garage | East 4th Avenue & North 4th Street (route 7, 5 blocks) | 2,587 m | 7.8 min |
| Waypoint Garage | Zero Market Station (routes 10 and 11, a block each) | 3,067 m | 9.2 min |
| Waypoint Garage | Eichler Station (route 10, a block), by Northeast Boulevard and the grid | 3,775 m | 11.3 min |
| Waypoint Garage | Longitude Station (route 9, 3 blocks, and route 11, a block), the longest downtown | 4,360 m | 13.1 min |
| Epsilon Outstation | Epsilon Landing Station (route 8) | 392 m | 1.2 min |
| Bearing Yard | Origin Terminal (R1 and R2) | 1,205 m, 94 m of it on the lead | 1.7 min |
| Bearing Yard | Headway Heights (R1), reversing at the lead's join, the longest | 5,170 m | 11.5 min |
| Bearing Yard | Epsilon Point (R2) | 8,876 m | 10.9 min |
| Antipode Yard | Easting (C) | 497 m, all of it on the lead | 2.0 min |
| Antipode Yard | Westing (C), and Southing (V) through City Hall | 5,297 m each | 11.0 min |
| Antipode Yard | Northing (V) through City Hall, the longest | 6,098 m | 12.5 min |

The rail and subway rows are computed by `null_island.tracks` and checked by its tests. The design's throwaway script had put Bearing Yard's three rows 2 m longer, at 1,207 m, 5,171 m and 8,878 m. The times to the tenth of a minute did not change. A pull-in takes the same time as its pull-out. In whole seconds, with each yard's `reverse_s` of 300:

| Yard | To or from | Running | Reversals | Time |
|---|---|---|---|---|
| Bearing Yard | Origin Terminal | 103 s | 0 | 103 s |
| Bearing Yard | Headway Heights | 388 s | 1 | 688 s |
| Bearing Yard | Epsilon Point | 655 s | 0 | 655 s |
| Antipode Yard | Easting | 119 s | 0 | 119 s |
| Antipode Yard | Westing | 659 s | 0 | 659 s |
| Antipode Yard | Southing | 659 s | 0 | 659 s |
| Antipode Yard | Northing | 749 s | 0 | 749 s |

So Headway Heights is now Bearing Yard's longest deadhead, 688 s against 655 s to Epsilon Point. Before the change of ends was counted it took 388 s.

### The fleet

Built by `depot-records`, in the module `null_island.fleet`.

- **Size.** A depot's peak is the most blocks its routes or lines have on any one service: each block is one vehicle for its day. Its fleet is the peak plus a fifth of it for spares, rounded up: `peak + ceil(peak / 5)`. A 20 per cent spare ratio is a common planning figure for a bus fleet. The fleet is computed from the blocks every time it is needed. No record holds it. The fleet fits in the depot: capacity is at least the fleet.
- **Units.** Each vehicle is a numbered **unit**, `<mode>/<number>`, such as `bus/1042`. The mode is `bus`, `rail` or `subway`, the mode of the lines or routes the depot serves. A depot's record gives its first number, `first_unit`, and its units count up from there: a fleet of 71 from 1001 is `bus/1001` to `bus/1071`. A unit added to a fleet takes the next number, so no unit is renumbered. Two depots of one mode never share a number.
- **Assignment.** On each service date, a depot's blocks of the service that runs that day, in order of first departure and then block id by bytes, take its units in the order of a keyed hash: the SHA-256 of the key `("null-island/fleet/v1", depot id, service date, unit id)` in the [key encoding](determinism.md#the-key), smallest first by bytes. The first block takes the first unit, and so on. The units left over are that day's spares. The fleet is world, not a factor: the assignment is the same under every profile and seed, `baseline` included, and any date is computed alone.
- The blocks are ordered by first departure rather than by pull-out time. A block's pull-out leaves its first departure less `pull_out_s` and the pull-out's running time, and that running time changes with the deadhead paths of `bus-deadhead-paths` and `rail-yard-leads` and with every new typical day. The first departure changes only with the timetable, so those plans move no unit.
- A unit is never on two blocks at once. Within a service date each block takes its own unit. Across dates, a depot's last sign-off of a service date is before its first report of the next date, so whichever unit a block takes, it is back and signed off before any block of the next date needs it. Rule M23 checks it for every pair of services that run on consecutive days, with the depot's longest pull-out as `D_out` and its longest pull-in as `D_in`: the first report is `d_1 - pull_out_s - D_out - report_s` and the last sign-off `a_n + D_in + sign_off_s`. A rail or subway yard's are its planned deadhead times since `rail-yard-leads`, with the change of ends since `vehicle-day`: 688 s each way for Bearing Yard, to and from Headway Heights, and 749 s for Antipode Yard, to and from Northing. A bus depot's are its longest planned deadheads over every terminal it serves, every service and every period, since `bus-deadhead-paths`: 1,152 s each way for Waypoint Garage, to and from Headway Heights Station, and 70 s for Epsilon Outstation.

The records. Every depot has `report_s` 900 and `sign_off_s` 600: operators report 15 minutes before the pull-out and sign off 10 minutes after the pull-in.

| Depot | Serves | Peak (weekday blocks) | Fleet | Units | Capacity |
|---|---|---|---|---|---|
| Waypoint Garage | routes 1 to 7 and 9 to 11 | 59: route 1 6, route 2 8, route 3 6, route 4 8, route 5 12, route 6 4, and downtown route 7 5, route 9 6, route 10 2, route 11 2 | 71 | `bus/1001` to `bus/1071` | 92 |
| Epsilon Outstation | route 8 | 2 | 3 | `bus/8001` to `bus/8003` | 4 |
| Bearing Yard | R1 and R2 | 8: R1 4, R2 4 | 10 | `rail/201` to `rail/210` | 12 |
| Antipode Yard | C and V | 20: C 10, V 10 | 24 | `subway/301` to `subway/324` | 28 |

The peaks were counted again from the schedule on 2026-12-14, after routes 9, 10 and 11, the roads out of downtown and the grid to the ring: they are the figures above, unchanged. Every depot peaks on the weekday. At weekends Waypoint Garage has 44 blocks, Epsilon Outstation 2, Bearing Yard 8 and Antipode Yard 12. The fleets are `59 + ceil(59 / 5) = 59 + 12 = 71`, `2 + 1 = 3`, `8 + 2 = 10` and `20 + 4 = 24`. Antipode Yard's 28 is fourteen storage tracks of two trains each. A storage track is at least 274 m, room for two trains of up to 120 m with clearance. The shop's two tracks are not counted.

Across dates, the tightest depot is the one whose last arrival is latest against the next day's first departure. Every service's last arrival is before 25:24:00 and every first departure at 05:00:00 or later, so each depot has more than three hours between its last sign-off and its next first report before its deadheads are counted. With every depot's deadheads counted, the tightest is Waypoint Garage, from one weekday to the next and from a Sunday to a Monday: 8,857 s. Antipode Yard's weekday to weekday is next, 11,012 s. Bearing Yard's is 12,337 s, 12,403 s before the change of ends was counted.

#### Test vectors

Computed by `null_island.fleet` and checked by its tests. The key of the first row, in hex (80 bytes; the line breaks and spaces are for reading only):

    73000000146e756c6c2d69736c616e642f666c6565742f7631
    73000000186465706f742f657073696c6f6e2d6f757473746174696f6e
    73000000083230323730333031
    73000000086275732f38303031

| Depot | Service date | Unit | SHA-256 of the key |
|---|---|---|---|
| `depot/epsilon-outstation` | `20270301` | `bus/8001` | `7b6210582ab41d481fc2f54b8b83d4cb56bd1654ab0538ca3c617c0fd4f760e3` |
| `depot/epsilon-outstation` | `20270301` | `bus/8002` | `61a5fea401891ba2c6fc882ebcee8e6a5015e83f3780750cac4d3a6f9f406645` |
| `depot/epsilon-outstation` | `20270301` | `bus/8003` | `6dad0516f9d24ef223d87bee6119cf9c2ab6adeb2e76da19fe6aa0a7800c72a2` |
| `depot/epsilon-outstation` | `20270306` | `bus/8001` | `8edf2eeea18e02e1aa69e6381b9b357d69578181792489e46fcb8cb50addba8d` |
| `depot/epsilon-outstation` | `20270306` | `bus/8002` | `5a0b49383d0a370444b479253920a7330d1feb4395f847cfa8f7f3dac3bc129d` |
| `depot/epsilon-outstation` | `20270306` | `bus/8003` | `3ae35671bb6cf7603c552acc42d0744de71fc630f58786012ee9884f10954259` |

So on Monday 2027-03-01 the units in hash order are `bus/8002`, `bus/8003`, `bus/8001`. Route 8's weekday blocks, `route/bus-8/weekday/1` (first departure 05:00) and `route/bus-8/weekday/2` (07:10), take `bus/8002` and `bus/8003`, and `bus/8001` is the spare. On Saturday 2027-03-06 the order is `bus/8003`, `bus/8002`, `bus/8001`: `route/bus-8/weekend/1` (07:00) takes `bus/8003`, `route/bus-8/weekend/2` (07:15) takes `bus/8002`, and `bus/8001` is the spare again.

#### Fleet numbers in the realtime feeds

Built by `fleet-numbers-in-realtime` ([decision 5](#decisions)). A block is a day's work, not a vehicle. The reference says a vehicle `id` is the "Internal system identification of the vehicle. Should be unique per vehicle, and is used for tracking the vehicle as it proceeds through the system", and the best practices ask that it "uniquely and stably identify a vehicle over the entire trip duration". So the realtime feeds name the unit that works a block, not the block. The block stays in the schedule feed, joined through `trip_id`.

- **A block's unit.** A block's unit on a service date is the one [the assignment](#the-fleet) gives it on that date: its depot's units in the order of the keyed hash, taken by the depot's blocks in order of first departure. The service date is the one the block's times count from, so a block that runs past midnight keeps the unit of the date it started. The unit follows from the date, the timetable and the `depots` records alone. It is the same under every profile and seed, `baseline` included, and any date is computed alone. A change to a depot's blocks, such as a new route or a new timetable, deals its units out again, so the blocks of the routes it already served can take other units from then on. Their trips and positions do not change.
- **`vehicle.id`** is the unit id, `bus/1042`. **`label`** is its fleet number, the unit id after the slash, `1042`. The two are the same in VehiclePositions and in a TripUpdate's `vehicle`, so a reader joins the two feeds on the vehicle as well as on the trip. On Monday 2027-03-01 the block `route/bus-8/weekday/1` is `bus/8002`, label `8002` ([test vectors](#test-vectors)).
- **The entity id** of a vehicle's VehiclePositions entity is its vehicle id, the unit id, in service and, with the [non-revenue flag](#the-non-revenue-flag), out of it. Entities are sorted by entity id as bytes, so they follow the unit ids. A TripUpdate's entity id stays `<trip_id>@<start_date>`.
- **One block a day.** Within a service date each block has its own unit, so a unit works at most one block that day. A unit can work a block on one date and another block on the next. Rule M23 holds that a depot's last sign-off of a date is before its first report of the next, so the two days never overlap and a unit is never in a feed twice.
- **A depot visit keeps the unit.** A block keeps its unit for its whole day: through a mid-day pull-in and the pull-out after it, and through a reposition. No block changes units at a depot visit, and the spares stay in the depot. A breakdown that swaps a unit is [left out](#what-is-left-out).
- **Too few units.** When a depot's blocks on a date outnumber its units, the fleet refuses the date as an error rather than leave a block without a unit or invent one. A world that passes the validator never does this: one service runs each day, and rule M22 holds every depot's fleet at least its peak.
- **The mode.** The id begins with the unit's mode, `bus`, `rail` or `subway`, so a reader can tell a bus from a train for a vehicle with no trip. The label alone is unique only within a mode. The id is unique.
- Every realtime pin that names a vehicle moved once, in the pull request of `fleet-numbers-in-realtime`, under the [world-building phase](determinism.md#the-world-building-phase). The owner, asked whether that was worth it: "yeah real fleet numbers, i don't care about changing pinned digests at this stage". Only the ids and labels changed, and the order of VehiclePositions entities, which follows them.

### What each public feed shows

**GTFS Schedule.** No change. `trips.txt` keeps `block_id`, which GTFS defines as identifying "the block to which the trip belongs. A block consists of a single trip or many sequential trips made using the same vehicle". No depot, deadhead or unit is in it: GTFS has no place for a location riders never use.

**GTFS Realtime, by default.** Vehicles not in service are excluded from the public realtime feeds, always, unless a request sets the [non-revenue flag](#the-non-revenue-flag). The vehicle day changes no byte of them under `baseline`: a vehicle is in VehiclePositions exactly when the [in-service rule](../feeds/gtfs-realtime.md#vehicles-in-service) holds, as today.

- **Around a pull-out**, the vehicle leaves the gate at `d_1 - pull_out_s - D_out`, out of the feed. It enters the feed when it reaches its first stop, at `d_1 - pull_out_s`, which is the moment the 300 s rule puts it there today. The pull-out is planned to end then, so the rule and the drive agree by construction. Under a profile whose factors make the pull-out late ([decision 4](#decisions)), it reaches the stop after `d_1 - pull_out_s`, and the vehicle enters the feed when it gets there. The wait at the first stop absorbs the delay, and the first trip leaves late only by what the pull-out lost beyond `pull_out_s`.
- **Around a pull-in**, the vehicle leaves the feed at its last arrival `a_n`, as today, the moment its pull-in starts.
- **A mid-day pull-in** leaves the feed at the trip's last arrival and comes back `pull_out_s` before the next trip, as a long gap does today.
- **After a cancelled trip** the vehicle is out of the feed from the last arrival of the trip before it that ran until `pull_out_s` before the next trip that runs, as the [cancellation rule](disruption.md#cancellations) says. It now repositions in that gap, and always arrives in time: the gap holds the cancelled trip's scheduled running time and at least two layovers, the reposition's path is no longer than the cancelled trip's path and runs with no stops under the same factors as the trip would have, and two layovers are at least `pull_out_s` for every mode (bus 360 s, subway 480 s, rail 600 s against 300 s).

The model keeps every state, and only the realtime feeds filter it ([vehicles in service](../feeds/gtfs-realtime.md#vehicles-in-service)). The states a vehicle can be in become: in its depot, on a deadhead (pull-out, pull-in or reposition), waiting at a trip's first stop, on a trip, turning around, laid over at a terminal, and done for the day.

#### The non-revenue flag

The owner decided on 2026-12-14 that deadheads stay out of the public feeds and that a person can still ask to see them ([decision 1](#decisions)). It is the same feed, with one request flag. Built by `non-revenue-realtime`.

- **The flag** is the query parameter `non_revenue=1`, on the same realtime paths, with or without the [profile prefix](../api/endpoints.md#the-profile-prefix): `/gtfs-rt/vehicle-positions?non_revenue=1`. `non_revenue=0`, or no `non_revenue`, is the public feed, byte for byte what it is without the parameter. Any other value is a `400` ([endpoints](../api/endpoints.md#the-non-revenue-flag)).
- **VehiclePositions** with the flag also holds every vehicle that is outside its depot and not in service: on a deadhead (a pull-out, a pull-in or a reposition) or laid over at a terminal. A vehicle in its depot is not in the feed. Every other entity is exactly as without the flag.
- Such an entity has `vehicle` (`id`, `label`), `position` (`latitude`, `longitude`, `bearing`, `speed`) and `timestamp`, and **no `trip`**, no `stop_id`, no `current_stop_sequence` and no `current_status`. Its entity id is the vehicle id. It is sorted with the others by entity id.
- **Its ids.** `vehicle.id` and `label` are the ones the vehicle carries in service: its unit id, `bus/1042`, and its fleet number, `1042` ([fleet numbers](#fleet-numbers-in-the-realtime-feeds)). A vehicle is never in the feed twice, in service and out of it, so the entity id stays unique.
- **Its position.** On a deadhead, its [position along the deadhead](#the-day-as-it-runs), with the bearing of the path where it is and the speed of its piece. Standing while the driver changes ends, it is at the reversing point at speed 0. Held at a crossing, it is at the crossing at speed 0. At the moment a deadhead leaves, the vehicle is at the start of its path. At the moment it arrives it is in its next state: laid over, waiting, in service or in its depot. Laid over, it is at its next trip's first stop, where it will wait, at speed 0, with the bearing of that trip's shape leaving the stop, as a waiting vehicle has. Every such entity has a position: there is no entity without one.
- **Its timestamp** is `t`, as for every entity.
- **TripUpdates and Alerts** take the flag and ignore it: they are the same bytes with it or without it. A deadhead has no trip, so it has no TripUpdate, and a TripUpdate names its vehicle only while that vehicle is on its trip. The three feeds therefore share one query string, which is how the map reads them.
- The flag works under every profile and seed, `baseline` included. It changes no time and no draw: a deadhead's position is the vehicle day's, the same with the flag or without it. It is part of the request, like `format`, so the output stays a function of the time, the profile, the seed and the request ([purity](determinism.md#what-purity-means-here)), and the VehiclePositions `ETag` names it ([caching](../api/endpoints.md#caching)).
- **Published links show the feed without the flag.** The README, the endpoint list, the GTFS Schedule feed's `feed_info.txt` and any consumer documentation point at the public feed. The flag is documented where the map viewer and operations tooling are, as a view for people who choose to see non-revenue movement, not as a feed for riders' apps.
- The specification allows such an entity. In VehiclePosition, `trip` is optional: "The Trip that this vehicle is serving. Can be empty or partial if the vehicle can not be identified with a given trip instance." A partial descriptor would be wrong here: "If the TripDescriptor does not resolve to a single trip instance (i.e., it resolves to zero or multiple trip instances), it is considered an error and the entity containing the erroneous TripDescriptor may be discarded by consumers." No `schedule_relationship` fits a deadhead: `NEW` is "An extra trip unrelated to any existing trips, for example, to respond to sudden passenger load", whose stops and times "must be specified via `StopTimeUpdate`s", and `UNSCHEDULED` "should not be used to describe trips not defined in GTFS frequencies.txt". So a deadheading vehicle carries no trip descriptor at all.
- Neither the reference nor the best practices say whether a vehicle out of service belongs in a feed. Every realtime id still exists in the schedule, because the entity names no trip, route or stop.
- With fleet numbers ([decision 5](#decisions)) a vehicle keeps one id across the deadhead and the trips, so a reader tracks it out of the depot and onto its first trip.
- It is not a profile factor. The design of 2026-12-13 offered a `non-revenue` factor and a named profile combined with it. The flag replaces both: no profile string changes, and no named profile gains an entry for it.

### The operations feeds

Built by `tods-export`, in the module `null_island.tods`. The Transit Operational Data Standard ([TODS](https://tods-transit.org/), [specification](https://github.com/MobilityData/transit-operational-data-standard)) "leverages the existing General Transit Feed Specification (GTFS) and extends it to include information about personnel and non-revenue service". The export follows TODS **2.1.0**, "last updated on 2025-04-16", as its reference reads at commit `c9f577b` of the specification's repository. Every TODS file is optional.

Version 2.0.0 removed the files `deadheads.txt`, `ops_locations.txt` and `deadhead_times.txt` of version 1. Deadheads are now trips added to the GTFS files by **supplement** files. A supplement row is paired with a GTFS row by the GTFS file's primary key: with `TODS_delete` `1` it deletes that row, otherwise its non-empty fields update it, and a row whose key the GTFS file lacks is added whole. An added row "must define every field marked Required in the corresponding GTFS file". The standard says the supplement mechanism for files other than its own is "not yet formally adopted into the specification and remains subject to change".

**What the export is.** One zip, `/gtfs/tods.zip` ([endpoints](../api/endpoints.md#the-tods-export)), beside the schedule zip, and `null-island tods` writes the same bytes. It is the **planned** vehicle day: every block's day on its scheduled times with its deadheads on their planned times, the same under every profile and seed, as `baseline` runs it. A factor never changes it, as a factor never changes the schedule ([perfect first](../principles.md#perfect-first)). It changes nothing in `/gtfs/schedule.zip` or the realtime feeds: the supplements only add rows, so the public feed stays the riders' feed and a reader who wants the operations view applies the supplements to it.

- **The files**, in the order of the standard's table of files: `trips_supplement.txt`, `stops_supplement.txt`, `stop_times_supplement.txt`, `routes_supplement.txt`, `run_events.txt`, `vehicles.txt`, `vehicle_assignments.txt`. Each is UTF-8 CSV with a header row, LF line endings and fields quoted only when they must be, its rows sorted by its primary key, as the schedule's files are ([gtfs-schedule.md](../feeds/gtfs-schedule.md)). The zip is written the way the schedule zip is: entries in that order, a fixed timestamp and attributes, deflate at a fixed level. So the same world and the same start date give the same bytes on any machine.
- **The command.** `null-island tods` checks the world, then writes the zip to `dist/gtfs/tods.zip` under the repo root, or to `--out`. `--date YYYY-MM-DD` is the start date, 2027-03-01 by default, a Monday, so two builds of one commit are byte-identical without naming one. `--applied FILE` also writes the schedule zip with the supplements applied, for the validator.
- **No supplement deletes or changes a GTFS row.** No `TODS_delete` column is written. Every supplement row adds a row whose key the schedule does not have.
- **The dates.** Every file but `vehicle_assignments.txt` holds a service's day, the same on every date it runs. `vehicle_assignments.txt` covers **seven** service dates from a start date, one week so that every service appears. The calendar runs to 2099, so a file of every date would hold more than two million rows. The standard allows it: "Not every block and date combo needs to have a vehicle specified."

The files, field by field, with the counts on the start date 2027-03-01, a Monday:

| File | Rows | What each row is |
|---|---|---|
| `trips_supplement.txt` | 696 | A deadhead |
| `stops_supplement.txt` | 8 | A depot, a bus gate or a yard's lead junction |
| `stop_times_supplement.txt` | 2,088 | A deadhead at one of its three stops |
| `routes_supplement.txt` | 3 | The deadheads of one mode |
| `run_events.txt` | 6,035 | One event of a block's run |
| `vehicles.txt` | 108 | A unit |
| `vehicle_assignments.txt` | 577 | A block's unit on a date |

**`routes_supplement.txt`.** One non-public route per mode that the deadheads belong to, as the standard's example puts all its deadheads on one route: `route_id` `deadheads/bus`, `deadheads/rail` and `deadheads/subway`, `agency_id` `simta`, `route_long_name` `Bus deadheads`, `Rail deadheads` and `Subway deadheads`, and `route_type` the mode's, 3, 2 and 1. It has no short name, colour or URL.

**`stops_supplement.txt`.** The places a deadhead starts, ends or passes that the schedule lacks. Each added row has `stop_id`, `stop_name`, `stop_lat`, `stop_lon` and `location_type` `0`, the fields GTFS requires of a stop.

- **A depot**: `stop_id` its world id, `depot/waypoint-garage`, its name, the centroid of its site to seven decimals, and `TODS_location_type` `garage` for a bus depot or `yard` for a rail or subway yard. Where `TODS_location_type` is set, the standard says the GTFS `location_type` "shall be ignored".
- **A bus gate** that a deadhead passes: its world id, `gate/waypoint-garage-west`, its name from the map and its point. Waypoint Garage's east gate is on no deadhead's shortest path, so it is not in the file.
- **A yard's lead junction**, where the lead meets its line and the path of every deadhead of the yard joins the line: `junction/<lead>`, `junction/bearing-yard-lead`, named `Bearing Yard lead junction`, at the end of the lead's first piece. Antipode Yard's lead runs on from the end of the Cerulean Line, so its junction is at Easting.
- A gate and a junction have no `TODS_location_type`, as the standard's example leaves its garage waypoint without one: they are points on the deadhead's way, not depots.

**`trips_supplement.txt`.** One trip per deadhead of each block's planned day: its pull-out, each mid-day pull-in and pull-out, and its pull-in. Fields: `route_id` its mode's deadhead route; `service_id` its block's; `trip_id` `deadhead/<block_id>/<type>/<HHMMSS of its departure>`, such as `deadhead/route/bus-8/weekday/1/pull-out/045350`, which leaves Epsilon Outstation at 04:53:50, which no schedule trip id can be; `trip_headsign` the name of where it goes, a stop, a station or a depot; `block_id` its block's, so the deadheads and the trips of a block are one vehicle's work in GTFS's own terms; and `TODS_trip_type`. It has no `direction_id` and no `shape_id`: TODS has no supplement for `shapes.txt` yet, so the path is in the stop times only.

- **`TODS_trip_type`** is free text in the standard ("Defines the type of the trip if distinct from a standard revenue trip"), which lists no values. The export uses the ones the standard's examples use: `pull-out` for a pull-out, `pull-back` for a pull-in and `deadhead` for a reposition. This spec says pull-in. The file says `pull-back`, the word a TODS reader has seen.
- **Today** a weekday has 470 deadheads, 89 pull-outs and 89 pull-ins and 146 mid-day pull-ins each followed by a pull-out, and a weekend day 226. No planned day has a reposition: under today's block rule every trip starts where the one before it ended, and repositions come only from cancelled trips, a factor, which the plan never takes.

**`stop_times_supplement.txt`.** Each deadhead's times at three stops, with `trip_id`, `arrival_time`, `departure_time`, `stop_id`, `stop_sequence` 1 to 3 and `timepoint` 1, its planned times being exact. No `shape_dist_traveled`, since a deadhead has no shape.

- A **bus pull-out**: the depot and its gate at the planned departure, then the first stop of its block's next trip at the planned arrival, `pull_out_s` before that trip. A move inside a depot is not modelled, so the depot and the gate share a time. A **bus pull-in** is the same backwards: the last stop at the trip's last arrival, then the gate and the depot at the planned arrival.
- A **rail or subway pull-out**: the yard at the planned departure, the lead junction when its lead piece ends, and the terminal's platform, `station/<id>/<line>`, at the planned arrival. Where the path reverses at the junction, as Bearing Yard's to and from Headway Heights does, the train stands there for the yard's `reverse_s`, and the junction's departure is that much after its arrival. A pull-in is the same backwards.
- A reposition, should a block rule ever plan one, would be its two ends: the stop where it leaves and the stop where it arrives.
- Each time is the planned one in whole seconds, rounded half up, in GTFS time past 24:00 where it falls after midnight, as the schedule's are.

**`run_events.txt`.** One run per block, **plainly a block's run, not a crew schedule**. The world has no operators, no meal breaks and no reliefs, so a run here is what one operator would do if one operator worked the whole block. Its `run_id` says so: `block-run/<block_id>`. Each row has:

- `service_id` the block's, `run_id`, `event_sequence` 10, 20, 30 and on, as the standard's examples count, and `block_id` the block's;
- `job_type` `Operator`;
- `event_type`, `trip_id`, `start_location`, `start_time`, `end_location`, `end_time`, by the event, below;
- `start_mid_trip` and `end_mid_trip` `2`, "does not start mid-trip", on an event with a trip, and empty on one without.

The events of a run, in order:

| Event | `event_type` | `trip_id` | Starts | Ends |
|---|---|---|---|---|
| Report | `Report Time` | none | the depot, at the first pull-out's planned departure less the depot's `report_s` | the same, a point in time |
| A pull-out | `Pull-Out` | the deadhead's | the depot, at its departure | its stop, at its arrival |
| A trip | `Operator` | the trip's | its first stop, at its departure | its last stop, at its arrival |
| A pull-in | `Pull-Back` | the deadhead's | its stop, at its departure | the depot, at its arrival |
| Sign-off | `Sign-Off` | none | the depot, at the last pull-in's planned arrival plus `sign_off_s` | the same, a point in time |

A mid-day pull-in and pull-out are a `Pull-Back` and a `Pull-Out` between two trips. The standard leaves `event_type` free text and asks that values be consistent; these are its first example's, with `Sign-Off` for the event it has no example of. Events with a trip touch and never overlap, as the standard requires: a pull-out ends `pull_out_s` before the trip it serves, and a pull-in starts at the trip's last arrival. Today a weekday has 3,538 events over 89 runs, every one of its 2,890 trips in exactly one run, and a weekend day 2,497 over 66.

**`vehicles.txt`.** One row per unit of every depot's fleet: `vehicle_id` the unit id, `bus/1042`, equal to the realtime `vehicle.id` as the standard recommends, and `vehicle_label` its fleet number, `1042`, the realtime `label` ([fleet numbers](#fleet-numbers-in-the-realtime-feeds)). Spares included: 71 + 3 + 10 + 24 = 108 units. No `license_plate`: the world has none.

**`vehicle_assignments.txt`.** One row per block on each of the seven service dates from the start date: `date` `YYYYMMDD`, `service_id` the block's, `block_id` and `vehicle_id` the unit [the assignment](#the-fleet) gives it that day, the same unit the realtime feeds name. The standard requires `service_id` only when a block id is used by trips of more than one service. No block id is, and the export writes it anyway. A date outside the calendar has no rows. A week from a Monday has 5 × 89 + 2 × 66 = 577 rows.

**What it leaves out.** On purpose:

| TODS 2.1.0 file | Why it is not in the export |
|---|---|
| `employee_run_dates.txt` | The world has no operators, so no employee works a run |
| `calendar_supplement.txt`, `calendar_dates_supplement.txt` | A deadhead runs on its block's service and a run on its block's, so no service is added |

TIDES, the other standard named in the [future extensions](../principles.md#future-extensions), records what happened rather than the plan. It needs its own spec.

**Checked.** The schedule zip with the supplements applied by the standard's rules is a valid GTFS feed under the pinned validator: no `ERROR` notice but the accepted `point_near_origin` ([validator gate](../feeds/gtfs-schedule.md#validator-gate)). `null-island tods --applied FILE` writes that feed. The added rows bring a `WARNING`, `duplicate_trips`, where two blocks of different routes pull out to the same stop at the same moment, as routes 10 and 11 do, and an `INFO`, `unknown_column`, for `TODS_trip_type` and `TODS_location_type`, which GTFS does not know. CI builds the export twice and compares the bytes, and runs the gate on the applied feed ([continuous integration](../architecture.md#continuous-integration)).

### The viewer

Built with `garage-and-yard`: the viewer draws the depots by their tags, like the stadium ([map viewer](../screens/map-viewer.md#map)).

Built by `viewer-deadheads` ([decision 1](#decisions)): the map shows vehicles not in service **ghosted**, while they stay out of the public feed.

- The viewer reads VehiclePositions with the [non-revenue flag](#the-non-revenue-flag) by default, and draws each vehicle with no trip ghosted: a vehicle on a deadhead, and a vehicle laid over at a terminal, which the flag adds too. It is drawn with its mode's marker and size, its mode found from its id (`bus/`, `rail/` or `subway/`), in its mode's grey, translucent, with a fainter white outline, so it reads as present but not in service. It has no route colour, because it carries no route. The greys are a cool grey for a bus, a blue grey for a subway train and a warm grey for a rail train, each at about two thirds opacity, darker than the roads, the aprons and the depots' fills so it does not vanish over them, and with none of a route's colour so it is never taken for a vehicle in service ([map viewer](../screens/map-viewer.md#vehicles)). Ghosted vehicles are drawn under the vehicles in service.
- A control in the legend, **Deadheads**, a checkbox on by default, hides them. Off, the viewer reads the feed without the flag, and they leave the map at once. It is in the URL as `deadheads=0`, so a reload and a copied link keep it off. On, the URL has no `deadheads`. The flag is only ever on the positions reads: the trip updates and alerts feeds ignore it, and the page's own address and every link it shows carry `deadheads=0` at most, never `non_revenue`.
- Depot names are labelled from zoom 13 either way.
- A ghosted vehicle's card gives its label (its fleet number), its mode and `Not in service`, what the feed gives for it (`Moving at 20 km/h` from its `speed`, or `Standing` below 0.5 m/s) and its vehicle id. It says nothing about a trip, a route or a stop, and nothing the feed does not give: not whether it is pulling out, pulling in or laid over.
- It slides along a straight line from where it is drawn when an update arrives to its newly reported position, which it reaches when the drawn time reaches the update, since it has no shape. The rule that a vehicle is never drawn where the feed has not been holds at each update. Standing (a line of no length), it points the way the feed's `bearing` says.
- **Into service.** When the feed first reports it on a trip, at its first stop at the end of a pull-out or a layover, it keeps its id, so it is one marker throughout. It takes its route's colour at that update and slides in a straight line from where it is drawn to its reported point on the trip's shape, then takes up its trip there, as a vehicle that has run in to its next trip does. It never jumps and is never drawn twice.
- **Out of service.** When the feed first reports it with no trip, after its last stop, it is drawn ghosted from that update. It runs on along the rest of its trip's shape: to the reported point if that lies on the rest of the shape (laid over at its terminal), else to the shape's end, its last stop, where its pull-in starts, and from there in a straight line to the reported point.
- The status line counts vehicles in service apart from vehicles not in service: `41 vehicles in service · 12 not in service`, or `No vehicles in service at this time · 20 not in service`. The second count shows only while there are ghosted vehicles on the map.
- **The motion check** (`fleet.check`) treats a ghosted vehicle like any other, along the path it is drawn on: its straight line, which each update replaces. It is on that path, never ahead of its newest update, never back along the line, and no faster than twice the fastest the feed has had it travel, times the speed, where the feed's travel is the straight distance between two reports, or, when a trip ends, the rest of the trip's shape and the straight line on from its end. The check also reports how many vehicles are ghosted, as `notInService`.
- A vehicle with no shape cannot follow a curve between updates: at 60 times a pull-out cuts the corners of its path on screen between reported positions.

### Disruptions, detours and traffic

- **A cancelled trip's vehicle** repositions when the next trip that runs starts elsewhere, pulls in when the gap is long enough by the rule above, and otherwise lays over where it is. When no later trip of its block runs, it pulls in after the last trip that ran. It never drives the cancelled trip as a trip.
- **A skipped stop** changes nothing here.
- **Detours.** A deadhead's path is planned from the world, and a detour is a factor on a route, so in the first build a detour does not move a deadhead. A deadhead that crosses a closed stretch is a known gap ([left out](#what-is-left-out)).
- **Traffic.** Deadhead plans come from the typical day, which is world data. Under a profile a deadhead takes the same slowdowns, waits and other factors as a trip on the same street at the same moment ([decision 4](#decisions)), with draws keyed by the deadhead. So a pull-out can make a first trip late, by what it lost beyond `pull_out_s`.
- **Frozen history and the world-building phase.** The flag adds entities only to requests that set it, so it moves no pin. Under `baseline` the vehicle day changes no realtime byte. Under a profile whose factors slow a pull-out, a vehicle can enter the feed at its first stop later than today, and its first trip can leave later. The `vehicle-day` plan names the pins that moves, under the [world-building phase](determinism.md#the-world-building-phase). Fleet numbers moved every realtime pin that names a vehicle once, in the pull request of `fleet-numbers-in-realtime`. A depot added or moved, or a new typical day, changes deadhead plans for every date.
- **Baseline.** The vehicle day under `baseline` is exactly the planned one: every deadhead on its planned time.

### Validation

Built with `garage-and-yard`, in [validation.md](../world/validation.md#map):

- **M15.** A depot site has a whole-number `capacity` above 0 and the tags of its `depot` type. It overlaps no road, surface alignment, park, lake, venue site, parking lot outside it or other depot, and no station or bus stop lies within 20 m of it.
- **M16.** A bus depot holds a parking apron and at least one gate, and its capacity and its apron's are the number of its bays. Every bay, gate and depot building lies in a depot. A gate lies on its depot's outline and within 15 m of a road. The apron is a parking area under [M14](../world/validation.md#map), the stadium's parking rule, whose entrance its depot's gates serve.
- **M17.** A rail or subway depot has at least one lead, and its tracks are of its mode. A track lies inside its depot, except a lead, which runs from inside its depot to a point within 1 m of the alignment it `joins`, a line of the same mode. No track crosses a road, except one in a tunnel. A track in a tunnel is a subway lead with `tunnel=yes` and `layer=-1`, and its end inside the yard is the portal. Extended with `more-depots`.

Built with `depot-records`, in [validation.md](../world/validation.md#map):

- **M21.** Every depot has one record and every record one depot. A depot serves lines or routes of its own mode, and every line and route is served by exactly one depot. A bus depot has a gate on a road of the same network as the roads nearest both terminal stops of each route it serves. A rail or subway yard has a lead that joins an alignment of its mode from which each line it serves is reachable over the mode's alignments, joined where two share a point.
- **M22.** A depot's capacity is at least its fleet, and no two depots of one mode share a unit number.
- **M23.** A unit is never on two blocks at once: for every pair of services that run on consecutive days, a depot's last sign-off of the first is before its first report of the second, its longest pull-in and pull-out counted ([the fleet](#the-fleet)). The deadheads were added by `rail-yard-leads` for the yards and `bus-deadhead-paths` for the bus depots.

### What is left out

| Left out | Why | What adding it would need |
|---|---|---|
| Moves inside a depot | No feed carries them | Yard tracks and bays as places in the state |
| Operators, runs, breaks and reliefs | The world has no people. `run_events.txt` gives one run per block, labelled `block-run/<block_id>` | A runs model, for real runs in `run_events.txt` and for `employee_run_dates.txt` |
| Deadheads around a detour's closed streets | A detour is a factor and a deadhead is planned | A rule that re-plans a deadhead when its path meets a closed stretch, under the profile |
| Interlining routes in one block | Today's block rule keeps a block on one route | A block rule across routes. Repositions handle it |
| A vehicle breaking down and a spare going out | Spares are counted, not used | A breakdown factor that swaps a unit |

## Decisions

The design of 2026-12-13 left five questions for the project owner. He decided all five on 2026-12-14. A sixth arose while the vehicle day was built, and he decided it on 2026-12-15:

1. **Realtime inclusion or exclusion.** Vehicles outside scheduled service are deadheads, and they are excluded from the public GTFS Realtime feeds, always, by default. A vehicle in service with no riders on board is in service. The map shows deadheads ghosted while they stay out of the public feed. The map draws from the realtime feed, so the same feed takes one request flag, `non_revenue=1`, that adds deadheading vehicles ([the flag](#the-non-revenue-flag)). Published links show the feed without it. The map sets it by default and offers a control to hide them ([the viewer](#the-viewer)), and draws vehicles laid over at terminals, which the flag also adds, ghosted the same way. This replaces the recommended `non-revenue` profile factor. Built by `non-revenue-realtime` and `viewer-deadheads`.
2. **One bus garage or two.** One garage and more roads. Five roads join the downtown grid to the ring ([streets](../world/streets.md#roads-out-of-downtown)), and Waypoint Garage serves the downtown routes 7, 9, 10 and 11 with routes 1 to 6: peak 59, fleet 71, inside its 92 bays. Epsilon Outstation stays for route 8. Built by `more-depots`.
3. **Whether subway and rail share a yard.** A separate subway yard: Antipode Yard, beside the Cerulean Line's end at Easting, its lead in tunnel to a portal, serving both subway lines through City Hall. Peak 20, fleet 24, capacity 28. Built by `more-depots`.
4. **Whether deadheads use the traffic speeds.** Yes. A deadhead is planned at typical traffic speeds, and runs subject to the same factors as trips in service: slowdowns, waits and whatever else applies to a vehicle of its mode on those streets or that track ([running times](#the-vehicle-day)). This reverses the design's earlier recommendation that a deadhead never take a profile's draws. Built by `bus-deadhead-paths` and `vehicle-day`.
5. **Whether fleet numbers replace today's vehicle ids in the realtime feed.** Yes. `vehicle.id` becomes the unit id and `label` the fleet number. Every realtime pin moves once, deliberately, in the plan that builds it, `fleet-numbers-in-realtime`, and no sooner. Asked again on 2026-12-15, since it changes every pinned feed digest: "yeah real fleet numbers, i don't care about changing pinned digests at this stage". Built by `fleet-numbers-in-realtime`.
6. **Whether a train that reverses takes time to change ends.** Yes: "yeah model that turn around delay". A train leaving Bearing Yard for Headway Heights reverses on the line, and it stands there while the driver changes ends. The time is a field of the yard's record, `reverse_s`, 300 s for both yards to start with. Built by `vehicle-day`.

## Principles

**Inherited**
- [One source of truth](../principles.md#one-source-of-truth): the vehicle day follows from the blocks, the depots and the network. Nobody writes a run by hand.
- [Deterministic](../principles.md#deterministic): every deadhead and every unit assignment is a function of the world and the date, keyed where it is spread out, never streamed.
- [Perfect first](../principles.md#perfect-first): `baseline` runs every deadhead on its planned time, and the vehicle day changes no byte of its public feeds.
- [Legible over realistic](../principles.md#legible-over-realistic): shortest paths, one yard speed, one spare ratio and one layup threshold, so a person can work out a vehicle's day by hand.
- [OpenStreetMap vocabulary](../principles.md#openstreetmap-vocabulary): depots are drawn with OSM's tags for depots, yards, parking, gates and workshops.

**Local**
- **Riders' feeds stay riders' feeds.** A vehicle that cannot be boarded is not in the public realtime feed. Deadheads are for the operations feeds, the map, and people who ask with the flag.
- **Plan, then report.** A deadhead is planned to end exactly when the realtime rules already put the vehicle at its stop, so on its planned time it changes no public byte. When a factor makes it late, it shows as lateness, as it would for a trip.

## Open questions

1. Whether a deadhead should ever stop at a revenue stop to drop an operator, as some agencies do.
2. Whether `report_s` and `sign_off_s` belong to the depot, to the mode, or to a future runs model.
3. Whether a rail deadhead should wait for revenue trains on shared track. Today vehicles do not affect each other.
4. Whether the subway's deadheads through City Hall need a connecting track drawn on the map, or whether two alignments sharing a point is enough.
