# Feed: GTFS Realtime

## Rule

The service publishes three GTFS Realtime feeds: VehiclePositions, TripUpdates and Alerts. Each is computed per request from the schedule and the simulated time `t`, with no stored state, by the rules below. In the baseline, vehicles are exactly on schedule and Alerts is empty.

## Applies To

The realtime service, the viewer, tests, and every consumer of the `/gtfs-rt/` endpoints ([endpoints](../api/endpoints.md)).

## Details

### Common to all three feeds

- Encoded with the official `gtfs-realtime.proto`, version 2.0, through MobilityData's compiled bindings (the `gtfs-realtime-bindings` Python package), with protobuf's deterministic serialization.
- `header.gtfs_realtime_version` is `2.0`, `header.incrementality` is `FULL_DATASET`, `header.timestamp` is `t`.
- Every `timestamp` inside the feed is also `t`.
- `t` is the effective time: the requested time rounded down to a whole multiple of the **update step**, 5 seconds. A feed therefore changes at most once per 5 simulated seconds, like a real feed that updates on a cadence.
- Ids in the feed are the GTFS ids from [gtfs-schedule.md](gtfs-schedule.md). `start_date` is the service date, `YYYYMMDD`. `start_time` is the trip's first departure, `HH:MM:SS`.
- Entities are sorted by entity id, compared as UTF-8 bytes.

### Vehicles in service

Each block ([service.md](../world/service.md#vehicle-blocks)) is one vehicle. Its `vehicle.id` is the block id and its `vehicle.label` is `<ref> #<n>`, where `<ref>` is the line's or route's `ref` and `<n>` the block number, for example `7 #3`.

Times in a block count from midnight of its service date. At `t` the service checks every service date whose service runs that day by the calendar and whose blocks can still be on the road, so a trip after 24:00 is found on the previous date.

A vehicle is in service at `t` from `pull_out_s` before the first departure of its block, inclusive, until the last arrival of its block, exclusive. While in service it is always on exactly one trip:

- its current trip, if the trip is in progress: `d_1 <= t < a_n`,
- otherwise its next trip in the block, waiting at that trip's first stop.

So at the moment a vehicle reaches the last stop of a trip it is already on its next trip, waiting at the same place, and after its block's last arrival it is gone. A wait between trips can be long (more than two hours at night in the seed); the vehicle stays in service and waits at the terminal.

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

### TripUpdates

One entity per trip that is in progress at `t`, that a vehicle in service is waiting to start, or whose first departure is after `t` and no more than 3,600 seconds after it. So every vehicle's trip has a TripUpdate, however long it waits. Entity id is `<trip_id>@<start_date>`. Each has:

- `trip` as in VehiclePositions, and `vehicle` with the block's `id` and `label`
- `timestamp` = `t`, `delay` = 0
- one `stop_time_update` per stop not yet departed, in `stop_sequence` order, each with `stop_sequence`, `stop_id`, `arrival.time` and `departure.time` as scheduled absolute times, `arrival.delay` and `departure.delay` 0, `schedule_relationship=SCHEDULED`

A stop counts as departed once `t >= d_i`.

### Alerts

A valid feed with the header and no entities in the baseline.

## Principles

**Inherited**
- [Deterministic](../principles.md#deterministic): every field is a function of `t`; see [determinism](../behaviors/determinism.md).
- [Perfect first](../principles.md#perfect-first): zero delay everywhere in the baseline.
- [Legible over realistic](../principles.md#legible-over-realistic): constant speed between stops, so a reader can compute any position by hand.

## Open questions

1. The update step. 5 seconds is close to many real feeds; 1 second would let tests ask for any second but makes caching less useful.
2. The TripUpdates window of one hour.
3. Whether to report `INCOMING_AT` shortly before a stop, as some real feeds do.
4. Whether waiting vehicles between trips should be reported on the trip they just finished or the next one. This spec says the next one.
5. Whether a vehicle that waits a long time between trips should leave service and come back with a new pull-out. Today a block is in service from its first pull-out to its last arrival, so the peak fleet waits at terminals all day: at weekday 12:00 in the seed, 20 subway vehicles are in service and 10 of them are moving.
