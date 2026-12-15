# Feed: GTFS Realtime

## Rule

The service publishes three GTFS Realtime feeds: VehiclePositions, TripUpdates and Alerts. Each is computed per request from the schedule, the simulated time `t`, the profile and the seed ([determinism](../behaviors/determinism.md)), with no stored state. The rules below are written for the `baseline` profile, in which vehicles are exactly on schedule and Alerts is empty. Each disruption factor's spec says what it changes in them; see [under a factor](#under-a-factor).

A profile changes only what these feeds report against the schedule. It never changes the GTFS Schedule feed: every `trip_id`, `stop_id` and `route_id` in a realtime feed is one the schedule feed has, under every profile, and so is every scheduled time but a detour's modified ones. Two realtime ids are not in the schedule, both because the specification requires them to differ from it: a detour's `shape_id`, and a detour's temporary stop's `stop_id` ([detours](#detours)). A temporary `stop_id` appears only in the TripUpdates feed: in its `Stop` entity, in a `ReplacementStop` and in the modified trip's update. Never in VehiclePositions, a fallback update or an alert's informed entities, which the specification ties to `stops.txt`.

## Applies To

The realtime service, the viewer, tests, and every consumer of the `/gtfs-rt/` endpoints ([endpoints](../api/endpoints.md)).

## Details

### Common to all three feeds

- Encoded with the official `gtfs-realtime.proto`, version 2.0, through MobilityData's compiled bindings (the `gtfs-realtime-bindings` Python package), with protobuf's deterministic serialization.
- `header.gtfs_realtime_version` is `2.0`, `header.incrementality` is `FULL_DATASET`, `header.timestamp` is `t`.
- Every `timestamp` inside the feed is also `t`.
- `t` is the effective time: the requested time rounded down to a whole multiple of the **update step**, 5 seconds. A feed therefore changes at most once per 5 simulated seconds, like a real feed that updates on a cadence.
- Trip, route and stop ids in the feed are the GTFS ids from [gtfs-schedule.md](gtfs-schedule.md). A vehicle id is a unit of the fleet, which the schedule feed does not list ([vehicles in service](#vehicles-in-service)), and it is the same under every profile. `start_date` is the service date, `YYYYMMDD`. `start_time` is the trip's first departure, `HH:MM:SS`.
- Entities are sorted by entity id, compared as UTF-8 bytes, whatever their kind.

### Vehicles in service

Each block ([service.md](../world/service.md#vehicle-blocks)) is worked by one vehicle on each service date: the unit its depot's fleet assigns it that date ([fleet numbers](../behaviors/non-revenue.md#fleet-numbers-in-the-realtime-feeds)). Its `vehicle.id` is the unit id, `<mode>/<number>`, and its `vehicle.label` is the fleet number, for example `bus/1042` and `1042`. The unit is the same under every profile and seed, and a block keeps it all day, through a visit to its depot. Before `fleet-numbers-in-realtime` the id was the block id and the label `<ref> #<n>`, such as `7 #3`.

Times in a block count from midnight of its service date. At `t` the service checks every service date whose service runs that day by the calendar and whose blocks can still be on the road, so a trip after 24:00 is found on the previous date.

Only vehicles in service are in the feed. A vehicle not in service (parked before its first trip, between runs, or after its last trip) is left out, as in a real feed.

This is an output rule. The state keeps what every block's vehicle is doing at every moment of its day (in its depot, on a deadhead, laid over, waiting, turning around, on a trip, or done: [the states](../behaviors/non-revenue.md#the-day-as-it-runs)), and only the GTFS Realtime feeds filter it, because the planned operational feeds ([future extensions](../principles.md#future-extensions)) report non-revenue time too.

Built with `vehicle-day` ([depots and non-revenue movement](../behaviors/non-revenue.md#what-each-public-feed-shows)): the state holds each vehicle's day at its depot and its deadheads. The rule above does not change, and no byte of these feeds changes under `baseline`: a pull-out is planned to reach the first stop exactly `pull_out_s` before the first departure, when the rule already puts the vehicle there, and a pull-in starts at the last arrival, when the rule already takes it out. Under a profile whose factors make a pull-out late, the vehicle enters the feed when it reaches its first stop ([decision 4](../behaviors/non-revenue.md#decisions)). Built with `non-revenue-realtime`: the request flag `non_revenue=1` adds vehicles on deadheads and laid over at terminals to VehiclePositions, with `vehicle`, `position` and `timestamp` and no `trip`. Without the flag the feeds are exactly as this section says ([the non-revenue flag](../behaviors/non-revenue.md#the-non-revenue-flag)). Built with `fleet-numbers-in-realtime`: real fleet numbers replaced block ids as `vehicle.id` ([decision 5](../behaviors/non-revenue.md#decisions)), moving every realtime pin that names a vehicle once.

At `t`, a vehicle's trip is the first trip of its block whose last arrival is after `t`. If there is none, the block is done and the vehicle is not in service. Otherwise it is in service exactly when one of these holds:

- the trip is in progress: `d_1 <= t < a_n`,
- it is waiting for the trip, and the trip departs within `pull_out_s` of `t`: `d_1 - pull_out_s <= t`,
- it is waiting for the trip after a short turnaround: the block has an earlier trip, and the gap from that trip's last arrival to this trip's first departure is at most `max_turnaround_s`.

In every case the vehicle is at the trip's first stop or on the trip: a vehicle still on a deadhead to that stop, a late pull-out or reposition, is not in service until it arrives ([the day as it runs](../behaviors/non-revenue.md#the-day-as-it-runs)).

`max_turnaround_s` is **1,200 seconds** (20 minutes). It covers the mode's layover plus a peak or midday headway, so a vehicle turning around at a terminal stays in the feed, while a longer wait is a vehicle parked between runs.

So a vehicle appears `pull_out_s` before its block's first departure and before any trip that follows a long gap, stays through short turnarounds, and leaves at its block's last arrival or when a long gap starts. A waiting vehicle is on the trip it will start, at that trip's first stop. At the moment it reaches the last stop of a trip it is on its next trip, if it stays in service.

### Position along a trip

For the vehicle's trip, with stops `i = 1..n`, arrival `a_i`, departure `d_i` and distance along the shape `s_i` (the stop's `shape_dist_traveled` as written in `stop_times.txt`, one decimal, so anyone with the schedule feed gets the same numbers):

| When | Status | Stop | Distance along shape | Speed |
|---|---|---|---|---|
| `t < d_1` (waiting before the trip) | `STOPPED_AT` | stop 1 | `s_1` | 0 |
| `a_i <= t < d_i` | `STOPPED_AT` | stop `i` | `s_i` | 0 |
| `d_i <= t < a_(i+1)` | `IN_TRANSIT_TO` | stop `i+1` | `s_i + (s_(i+1) - s_i) * (t - d_i) / (a_(i+1) - d_i)` | `(s_(i+1) - s_i) / (a_(i+1) - d_i)` m/s |

Motion between stops is at constant speed. There is no acceleration curve.

The position is the point at that distance along the trip's shape, interpolated linearly within the shape segment that contains it, using [the distance rule](../world/format.md#the-distance-rule) on the shape's points. A distance past either end of the shape is held at that end. Bearing is the direction of that shape segment in degrees clockwise from north. At a shape point, the segment leaving it counts, so at a stop bearing is that of the segment leaving the stop, and at the end of the shape it is that of the last segment.

### VehiclePositions

One entity per vehicle in service, entity id = vehicle id, with:

- `trip`: `trip_id`, `route_id`, `direction_id`, `start_time`, `start_date`, `schedule_relationship=SCHEDULED`
- `vehicle`: `id`, `label`
- `position`: `latitude`, `longitude`, `bearing`, `speed`
- `current_stop_sequence`, `stop_id`, `current_status` from the table above
- `timestamp` = `t`

With the [non-revenue flag](../behaviors/non-revenue.md#the-non-revenue-flag), `non_revenue=1`, it also holds one entity per vehicle that is out of its depot and not in service, on a deadhead or laid over, with only `vehicle`, `position` and `timestamp`. Without the flag it holds exactly the entities above.

### TripUpdates

One entity per trip that is in progress at `t` or whose first departure is after `t` and no more than 3,600 seconds after it. Since `max_turnaround_s` and every `pull_out_s` are shorter than that window, the trip of every vehicle in VehiclePositions has a TripUpdate. Entity id is `<trip_id>@<start_date>`. Each has:

- `trip` as in VehiclePositions
- `vehicle` with the `id` and `label` of the block's unit, the same as in VehiclePositions, only when that vehicle is in VehiclePositions on this trip. A trip whose vehicle is not in service yet, or is still on an earlier trip, has no `vehicle`, as in real feeds.
- `timestamp` = `t`, `delay` = 0
- one `stop_time_update` per stop not yet departed, in `stop_sequence` order, each with `stop_sequence`, `stop_id`, `arrival.time` and `departure.time` as scheduled absolute times, `arrival.delay` and `departure.delay` 0, `schedule_relationship=SCHEDULED`

A stop counts as departed once `t >= d_i`.

### Under a factor

A factor can make a trip run at other times than scheduled: its **actual** arrival `A_i` and departure `D_i` at each stop. [Dwell scatter](../behaviors/dwell-scatter.md#the-state-at-t) and [running-time delays](../behaviors/disruption.md#running-time-delays) do, by the one [actual timeline](../behaviors/disruption.md#the-actual-timeline) of the disruption framework. Then:

- Every rule above about vehicles (which trip a vehicle is on, whether it is in service, the position table) reads `A_i` for `a_i` and `D_i` for `d_i`. The actual timeline decides, never the scheduled one. Under `baseline` the two are the same.
- A stop counts as departed once `t >= D_i`.
- TripUpdates holds every trip whose vehicle has not finished it at `t` (`t < A_n`) and whose scheduled first departure is no more than 3,600 seconds after `t`. Under `baseline` this is the rule above.
- `delay`, `arrival` and `departure` carry the predictions of the [disruption framework](../behaviors/disruption.md#what-each-kind-does-to-each-feed). `delay` is the predicted delay of the trip. Times stay absolute, and delays are predicted minus scheduled seconds.
- Between two stops a vehicle moves at constant speed over its actual running time, `(s_(i+1) - s_i) / (A_(i+1) - D_i)`, so a vehicle on a slowed segment crawls.
- Ids and `start_time` stay the schedule's.
- A [cancellation](../behaviors/disruption.md#cancellations) takes trips out of the vehicle rules: a vehicle's trip is the first trip of its block that runs and whose actual last arrival is after `t`, and the short-turnaround clause holds only when the earlier trip is the one just before it in the block. So after a cancelled trip the vehicle comes back `pull_out_s` before the next trip that runs. A cancelled trip is in TripUpdates as `CANCELED` while `t` is before its scheduled last arrival, and a skipped stop's update is `SKIPPED`.

### Detours

A [detour](../behaviors/disruption.md#detours) follows the GTFS Realtime trip modifications model. `TripModifications`, `Shape` and `Stop` are **experimental** in the specification and may change. This project carries them on purpose, so tools can be developed against a feed that has them. They need the `gtfs-realtime-bindings` 3.0.0 bindings or later, which compile a `gtfs-realtime.proto` that has them.

- The TripUpdates feed holds, besides its `trip_update` entities, one `trip_modifications` entity and one `shape` entity per detour and direction in force or coming within seven days, sorted with the rest by entity id. A detour with temporary stops adds one `stop` entity per temporary stop, with entity id its `stop_id`. The specification says a replacement stop may be "a new stop added using a GTFS-RT `Stop` message in the same GTFS-RT feed". The specification says the kinds of data "can be combined witin a single realtime feed", and the ids a modified trip's update refers to are entity ids "in the same GTFS-RT feed". There is no separate endpoint.
- A detoured trip has two updates: the modified trip's, whose `trip` has only `modified_trip` and `schedule_relationship`, numbered `1` to `m` over the modified trip, with a prediction at every replacement stop, temporary ones included, and the fallback on its own trip id, with the stops it does not serve `SKIPPED` and no replacement stop.
- VehiclePositions keeps every vehicle's own trip descriptor, with its `trip_id`. A detoured vehicle is on the detour path, up to hundreds of metres from its scheduled shape, which the best practices allow when an alert with effect `DETOUR` covers the trip.
- VehiclePositions and Alerts have no `trip_modifications`, `shape` or `stop` entities. A vehicle at a temporary stop is `IN_TRANSIT_TO` the stop where it rejoins its shape, because `VehiclePosition.stop_id` "must be the same as in stops.txt".

The disruption framework's [detours](../behaviors/disruption.md#detours) section gives every field and the specification sentence behind it.

### Buses on streets

Planned with [traffic](../behaviors/traffic.md) (plans `traffic-motion` and `traffic-feeds`). Until then a bus moves at constant speed between stops, as above. Once the `traffic` factor or a `slowdowns` or `waits` record applies to a bus trip, its motion between stops follows the [leg's pieces and waits](../behaviors/traffic.md#a-leg-of-a-trip):

| Moment | `current_status` | `stop_id` and `current_stop_sequence` | `speed` | Position |
|---|---|---|---|---|
| Running on a piece | `IN_TRANSIT_TO` | the next stop | the piece's speed, m/s | along the shape |
| Held at a signal | `IN_TRANSIT_TO` | the next stop | 0 | the stop line |
| Dwelling, including a merged wait | `STOPPED_AT` | this stop | 0 | the stop |

- A signal hold is never `STOPPED_AT`. A tool sees a bus at speed 0, mid-block, in transit, which is what a real feed shows at a red. Bearing follows the shape, as today.
- On a detoured trip the vehicle is `IN_TRANSIT_TO` the stop where it rejoins its route while on the path, as [above](#detours), also while held at a signal there.
- **Predictions** keep the framework's rule: they project, they never prophesy ([dwell-scatter.md](../behaviors/dwell-scatter.md#predictions)). In transit on a leg, the predicted arrival at the next stop is the rest of the current piece at the speed the bus shows, the rest of the leg at each segment's expected speed without its draw, each signal still ahead on the leg at its expected wait (frequency times mean duration), and while held, the expected rest of the wait given how long it has lasted. Later legs follow the schedule, as now.
- This replaces, for buses under traffic, the rule that a vehicle in transit has an exact arrival ([what each kind does to each feed](../behaviors/disruption.md#what-each-kind-does-to-each-feed)). That rule held because a delay's speed covered the whole leg. With signals the bus does not know its next red, and a prediction that did would be an oracle. Expected values keep predictions right on average, wrong pass by pass, and corrected as the bus runs, like a real feed.
- Rail, subway and `baseline` keep constant speed between stops and the exact arrival in transit.

### Alerts

A valid feed with the header and no entities in the baseline. Under a profile with [service alerts](../behaviors/disruption.md#service-alerts), one entity per alert in force or coming within seven days, with its cause, effect, informed entities, active periods and text, as the disruption framework says.

## Principles

**Inherited**
- [Deterministic](../principles.md#deterministic): every field is a function of `t`, the profile and the seed; see [determinism](../behaviors/determinism.md).
- [Perfect first](../principles.md#perfect-first): zero delay everywhere in the baseline; delays come only from a profile's factors.
- [Legible over realistic](../principles.md#legible-over-realistic): constant speed between stops, so a reader can compute any position by hand.

## Open questions

1. The update step. 5 seconds is close to many real feeds; 1 second would let tests ask for any second but makes caching less useful.
2. The TripUpdates window of one hour.
3. Whether to report `INCOMING_AT` shortly before a stop, as some real feeds do.
4. Whether waiting vehicles between trips should be reported on the trip they just finished or the next one. This spec says the next one.
