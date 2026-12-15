# World: service definition

## Rule

Four gitsheets sheets under `world/service/` say when and how often each line and route runs: `services`, `periods`, `modes` and `headways`. Together with the transit network they fully determine the schedule: every trip, every stop time and every vehicle block follows from the records by the rules below, with no hand-written trips.

The record form is in [format.md](format.md#records). The values in the seed are provisional (see [The seed service](#the-seed-service)).

## Applies To

The GTFS Schedule build, the realtime service, and anyone predicting a departure by hand.

## Details

### Sheets

| Sheet | Root | Path template | One record per | Feeds |
|---|---|---|---|---|
| `services` | `world/service/services` | `${{ id }}` | service id: a set of weekdays | `calendar.txt`, `trips.service_id`, `feed_info` dates |
| `periods` | `world/service/periods` | `${{ id }}` | named time range of the service day | trip departures |
| `modes` | `world/service/modes` | `${{ id }}` | mode: `subway`, `rail`, `bus` | `routes.route_type`, stop times, blocks |
| `headways` | `world/service/headways` | `${{ service }}/${{ period }}` | service and period | trip departures |

So the weekday morning peak is `world/service/headways/weekday/am-peak.toml`, and changing the weekday peak bus headway is one number in that file.

### Fields

**`services`**

| Field | Type | Required | Rule | GTFS |
|---|---|---|---|---|
| `id` | string | yes | lowercase word, `^[a-z]+$` | `service_id` |
| `name` | string | yes | not empty | none |
| `monday` to `sunday` | boolean | yes | seven fields; every weekday is `true` in exactly one service | `calendar.monday` to `sunday` as `1` or `0` |
| `start_date`, `end_date` | string | yes | `YYYY-MM-DD` | `calendar.start_date`, `end_date` as `YYYYMMDD` |

**`periods`**

| Field | Type | Required | Rule |
|---|---|---|---|
| `id` | string | yes | `^[a-z][a-z-]*$` |
| `name` | string | yes | not empty |
| `start`, `end` | string | yes | `HH:MM:SS` from midnight of the service date, `[start, end)`. `end` may pass `24:00:00` for service after midnight, as in GTFS. Periods do not overlap. |

**`modes`**

| Field | Type | Required | Rule |
|---|---|---|---|
| `id` | string | yes | `subway`, `rail` or `bus` |
| `route_type` | integer | yes | GTFS `route_type`: subway `1`, rail `2`, bus `3` |
| `speed_kmh` | integer | yes | running speed between stops |
| `dwell_s` | integer | yes | seconds stopped at each intermediate stop |
| `layover_s` | integer | yes | minimum seconds at a terminal before the next trip |
| `pull_out_s` | integer | yes | seconds a vehicle is shown at its first stop before its first trip. A planned pull-out from the depot reaches the first stop at this moment ([the vehicle day](../behaviors/non-revenue.md#the-vehicle-day)) |

**`headways`**

| Field | Type | Required | Rule |
|---|---|---|---|
| `service` | string | yes | the id of a `services` record |
| `period` | string | yes | the id of a `periods` record |
| `subway`, `rail`, `bus` | integer | no | minutes between departures for every line or route of that mode, 1 to 120 |
| `overrides` | table | no | keys are line or route ids, values are minutes, 1 to 120; replaces the mode's value for that line or route |

A line or route runs in a period of a service exactly when there is a `headways` record for that service and period, and it has an override or its mode has a value. A period with no record for a service has no service of any kind.

### Hours of operation

Hours follow from the periods with service: the first departure of a line on a service date is the start of the first period it runs in, and the last is the last departure that period rules allow in the last period it runs in. There is no separate first or last departure field.

### Trips

For each line or route, service, direction and period it runs in:

- Departures from the first stop are at the period start plus whole multiples of the headway, while before the period end.
- A loop has one direction (0). Other lines and routes have directions 0 and 1, and both use the same departure times from their own first stop.

### Stop times

For a trip, walking its stops in `sequence` order (reversed for direction 1):

- A stop's position along the alignment is the distance from the alignment's start to the point on it nearest the stop, by [the distance rule](format.md#the-distance-rule). A loop's last stop is at the alignment's full length. Direction 1 measures from its own start: the length minus the direction 0 position.
- Segment distance is the difference of the two stops' positions, unrounded.
- Segment running time is the `run_time_s` of the segment's direction 0 start record if given, else the segment distance divided by the mode's `speed_kmh`, in seconds, rounded to the nearest whole second (halves round up). A `run_time_s` applies to the same segment in both directions.
- Arrival at the first stop equals the departure. At each intermediate stop, departure is arrival plus `dwell_s`. At the last stop, departure equals arrival.
- Times are whole seconds and add up exactly: there is no rounding drift because each segment is rounded once and then summed.
- Planned: a bus segment's running time comes from the typical day of traffic instead of the mode's speed ([bus running times](../feeds/gtfs-schedule.md#bus-running-times-from-the-typical-day)). Rail and subway keep this rule.

### Vehicle blocks

Vehicles are assigned to trips by one fixed rule, per line or route and service:

1. Take all trips in order of first departure, ties broken by direction.
2. For each trip, look for a vehicle that has finished a trip at this trip's first stop and has waited at least `layover_s`. If several qualify, take the one that arrived first. If none does, start a new block.
3. Number blocks in the order they are created, from 1.

A block id is `<route_id>/<service id>/<n>`, for example `route/bus-7/weekday/3`. Blocks do not cross service dates.

Each block is one vehicle's day. Since `vehicle-day` the day starts with a pull-out from the block's depot and ends with a pull-in to it, with mid-day pull-ins in long gaps ([the vehicle day](../behaviors/non-revenue.md#the-vehicle-day)). That changes no trip, time or block.

### The seed service

The seed service is provisional. It exists so the first feed has something sensible to run, and its numbers will change by pull request once the feed can be looked at.

| Service | Days | Dates |
|---|---|---|
| `weekday` | Monday to Friday | 2026-01-01 to 2099-12-31 |
| `weekend` | Saturday and Sunday | 2026-01-01 to 2099-12-31 |

| Period | Hours |
|---|---|
| `early` | 05:00 to 07:00 |
| `am-peak` | 07:00 to 09:30 |
| `midday` | 09:30 to 15:30 |
| `pm-peak` | 15:30 to 18:30 |
| `evening` | 18:30 to 22:00 |
| `night` | 22:00 to 25:00 |

| Mode | `route_type` | Speed | Dwell | Layover | Pull-out |
|---|---|---|---|---|---|
| subway | 1 | 32 km/h | 30 s | 240 s | 300 s |
| rail | 2 | 50 km/h | 45 s | 300 s | 300 s |
| bus | 3 | 20 km/h | 20 s | 180 s | 300 s |

Headways in minutes, subway / rail / bus:

| Period | Weekday | Weekend |
|---|---|---|
| `early` | 10 / 20 / 20 | no service |
| `am-peak` | 4 / 10 / 10, route 7 every 6 | 8 / 20 / 15 |
| `midday` | 6 / 15 / 15 | 8 / 20 / 15 |
| `pm-peak` | 4 / 10 / 10, route 7 every 6 | 8 / 20 / 15 |
| `evening` | 8 / 20 / 20 | 10 / 30 / 20 |
| `night` | 12 / 30 / 30 | 15 / 30 / 30 |

The downtown routes 9, 10 and 11 ([transit-network.md](transit-network.md#downtown-bus-routes)) have overrides in every period they run. Route 9 runs every 6 minutes in every period of both services. Routes 10 and 11 run every 15 minutes in every period, so they need an override wherever the bus value is not 15.

So weekday service runs from 05:00 to the last departure before 01:00, and weekend service from 07:00. No segment has a `run_time_s` yet.

#### Layovers on the downtown routes

A layover is the time a bus waits at a terminal between arriving and starting its next trip. The rule for routes 9, 10 and 11: **every layover is from 3 to 5 minutes**, at least the bus mode's 180 s and at most 300 s, in every period. Three minutes is more than the 95th percentile of bus lateness under `realistic` on a weekday (113 s, `tools/factor_stats.py` on 2027-03-01), so a late bus still leaves on time. Five minutes keeps a bus from waiting as long as a headway.

The block rule sets the layover. Both directions leave at the same times, so a bus that arrives at a terminal takes the first departure there at least `layover_s` later. Its layover is that departure minus its arrival. So a route's headway is chosen to fit its running time: one-way running time plus layover is a whole number of headways.

| Route | One-way running time | Headway | Layover | Buses |
|---|---|---|---|---|
| 9 Crosstown | 784 s (13 min 4 s) | 6 min | 296 s | 6 |
| 10 East Second Avenue | 633 s (10 min 33 s) | 15 min | 267 s | 2 |
| 11 Zero Market Connector | 649 s (10 min 49 s) | 15 min | 251 s | 2 |

Each route keeps one headway all day, for two reasons:

- **The block rule keeps every bus in use.** It takes the bus that arrived first, so when a route's headway grows after a peak, the buses the peak needed stay in rotation and each waits longer. Route 9 at 6 minutes in the peaks and 9 at midday would lay over 14 minutes at midday, more than its headway. Route 7 shows both effects: its 1,312 s loop plus 180 s just misses 24 minutes, so it waits 488 s against its 6-minute peak headway, and after the peaks its buses wait up to 53 minutes.
- **A longer headway saves no bus.** At 30 minutes, route 10's buses would wait 19 minutes at each end, and it would still need 2 buses. At 15 minutes the same 2 buses run twice the trips.

Every headway used divides every period's length (120, 150, 180, 210 and 360 minutes), so departures keep their rhythm across period boundaries.

## Principles

**Inherited**
- [Legible over realistic](../principles.md#legible-over-realistic): headways by period and one speed per mode make every departure predictable by hand.
- [One source of truth](../principles.md#one-source-of-truth): no trip list is ever written by hand; trips follow from these records.
- [Perfect first](../principles.md#perfect-first): the schedule is the baseline; nothing here adds variation.

**Local**
- **Set it per mode, override per line.** A headway is stated once for a whole mode, and a line or route gets its own number only when it really differs. Fewer numbers make a timetable a person can hold in their head.

## Open questions

1. The calendar range. A fixed range far into the future keeps the feed a pure function of the repo; a rolling window would look more like a real agency but makes the feed depend on the build date.
2. Whether holidays (service exceptions on named dates) belong in the baseline.
3. Whether speed should vary by segment type (downtown versus suburb) through a rule, rather than through `run_time_s` overrides.
4. Whether period boundaries should be smoothed so the gap at a change of headway is never shorter than the shorter headway.
5. Whether periods should differ by service (a weekend without an early period is expressed today by having no headways for it).
