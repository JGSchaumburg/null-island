# Behavior: dwell scatter

## Rule

Dwell scatter is the first disruption factor, a rule factor of the [disruption framework](disruption.md). Each vehicle dwells a little longer or a little shorter than scheduled at each intermediate stop. Extra dwell makes it late. Lateness carries along the trip and into the next trip of the same vehicle, by the fixed rules below. Running time between stops stays the schedule's.

The factor's name is `dwell-scatter`. It is the only factor in the `realistic` profile ([determinism](determinism.md#profiles)).

## Applies To

The realtime state and the GTFS Realtime feeds under any profile that enables `dwell-scatter` ([gtfs-realtime.md](../feeds/gtfs-realtime.md)). The GTFS Schedule feed does not change.

## Details

### Settings

| Setting | Type | Range | Default | Meaning |
|---|---|---|---|---|
| `scale` | decimal | 0 to 2 | `1` | Multiplies both bounds of the deviation. `0` turns the scatter off. `2` doubles it. |
| `seed` | integer | 0 to 4294967295 | the request's seed | The [factor seed override](determinism.md#factor-seed-override), as for every factor. |

A value outside its range, or of the wrong type, is a `400` ([endpoints](../api/endpoints.md#response)), for example `dwell-scatter:scale=2.5` or `dwell-scatter:scale=-1`.

### The draws

One draw per intermediate stop of each trip on each service date. The first and last stops of a trip have no dwell and no draw.

The key fields, after the seed and the factor name ([the key](determinism.md#the-key)), in this order:

1. the trip id, a string, as in `trips.txt`,
2. the service date, the string `YYYYMMDD`,
3. the stop sequence, an integer, as in `stop_times.txt` (counting from 1).

The draw uses uniform 0 of the key.

### The distribution

The deviation from the scheduled dwell follows a **triangular distribution** with its lower bound `lo`, its mode at `0` and its upper bound `hi`. The bounds depend on the mode of the line or route, times the `scale` setting:

| Mode | Shortest (`lo` at scale 1) | Longest (`hi` at scale 1) | Scheduled dwell |
|---|---|---|---|
| subway | -5 s | +15 s | 30 s |
| rail | -8 s | +24 s | 45 s |
| bus | -8 s | +24 s | 20 s |

Why these numbers:

- **The mode is 0.** The single most likely dwell is the scheduled one.
- **Right-skewed.** The upper bound is three times the lower one in every mode, so 75% of dwells run long and 25% run short. Doors can close a few seconds early when nobody is boarding; a crowd, a ramp or a late runner holds them much longer.
- **Subway is tightest.** Subway dwells are short, level boarding with platform staff; the range is 20 s.
- **Rail and bus are wider.** Rail boards with luggage and long trains; buses take fares and deploy ramps. Both get a 32 s range.
- **Bounded.** The deviation never passes the upper bound, and the dwell never goes below zero (see below). With the seed service's dwells no deviation can shorten a dwell by more than half.

A new mode adds a row to this table in the same change.

### From the draw to seconds

With `u` uniform 0 of the key and `lo = scale * shortest`, `hi = scale * longest` in IEEE 754 double arithmetic:

    if lo == hi:            x = 0
    else if u < (0 - lo) / (hi - lo):
                            x = lo + sqrt(u * (hi - lo) * (0 - lo))
    else:                   x = hi - sqrt((1 - u) * (hi - lo) * hi)

Each line is evaluated left to right, in doubles. The deviation is `δ = floor(x + 0.5)`, whole seconds, halves rounding up. The **cap** of a stop is `floor(hi + 0.5)`, the largest `δ` can be.

Only exact operations and a square root are used. IEEE 754 requires a correctly rounded square root, so every language that follows these steps gets the same seconds. This factor does not depend on [open question 1 in determinism.md](determinism.md#open-questions).

### Test vectors

Computed by the reference module, `null_island.dwell_scatter`, and checked by its tests. The first three keys are the dwell scatter rows of [determinism.md's test vectors](determinism.md#test-vectors).

| Seed | Trip id | Date | Stop sequence | Mode | Scale | u0 | x | δ |
|---|---|---|---|---|---|---|---|---|
| 0 | `route/bus-7/weekday/0/073000` | `20270301` | 3 | bus | 1 | 0.06397863608573662 | -3.952960237661536 | -4 |
| 0 | `route/bus-7/weekday/0/073000` | `20270301` | 4 | bus | 1 | 0.8239738496615596 | 12.372958955094283 | 12 |
| 1 | `route/bus-7/weekday/0/073000` | `20270301` | 3 | bus | 1 | 0.0542771561043639 | -4.272406679542797 | -4 |
| 0 | `route/bus-7/weekday/0/073000` | `20270301` | 4 | bus | 2 | 0.8239738496615596 | 24.745917910188567 | 25 |
| 0 | `line/subway-v/weekday/0/073200` | `20270301` | 2 | subway | 1 | 0.6509565706909921 | 4.767061575837447 | 5 |
| 0 | `line/rail-r1/weekday/0/073000` | `20270301` | 2 | rail | 1 | 0.607376131392882 | 6.635233053960484 | 7 |
| 0 | `line/rail-r1/weekday/0/073000` | `20270301` | 2 | rail | 0.5 | 0.607376131392882 | 3.317616526980242 | 3 |

The key of the subway row, in hex (the line breaks and spaces are for reading only):

    73000000136e756c6c2d69736c616e642f647261772f7631 690000000000000000
    730000000d6477656c6c2d73636174746572
    730000001e6c696e652f7375627761792d762f7765656b6461792f302f303733323030
    73000000083230323730333031 690000000000000002

### Propagation

For one trip with stops `i = 1..n`, scheduled arrival `a_i` and departure `d_i`, scheduled dwell `w_i = d_i - a_i` and running time `r_i = a_(i+1) - d_i`. The trip's **lateness** leaving stop `i` is `L_i`, in whole seconds, never negative. Actual times are `A_i` and `D_i`.

**Along a trip:**

- Leaving the first stop: `L_1 = c`, the lateness carried in (below). `D_1 = d_1 + c`.
- Arriving at stop `i > 1`: `A_i = D_(i-1) + r_(i-1)`. Running time is fixed, so a vehicle arrives exactly as late as it left.
- Leaving an intermediate stop `1 < i < n`: the vehicle dwells `max(0, w_i + δ_i)`, and never leaves before its scheduled departure: `D_i = max(d_i, A_i + max(0, w_i + δ_i))`. Equivalently `L_i = max(0, L_(i-1) + max(δ_i, -w_i))`.
- At the last stop: `D_n = A_n = a_n + L_(n-1)`. The trip's end lateness is `L_n = L_(n-1)`.

**Recovery.** A short dwell (`δ_i < 0`) recovers lateness, but only down to zero: **no departure is ever before its scheduled time**. Real operators hold early vehicles at timepoints; here every stop is a timepoint. Nothing else recovers lateness within a trip.

**Into the next trip of the block.** The scheduled layover of trip `j` is `g_j = d_1(j) - a_n(j-1)`, the gap between the previous trip's scheduled arrival and this trip's scheduled departure. The turnaround absorbs lateness up to `g_j`, and the rest carries over:

    c_j = max(0, L_n(j-1) - g_j),     c_1 = 0 for the first trip of the block

So `D_1(j) = max(d_1(j), A_n(j-1))`: a vehicle leaves its terminal at the scheduled time, or as soon as it has arrived if it is later than that. There is no minimum recovery time. Blocks do not cross service dates ([service.md](../world/service.md#vehicle-blocks)), so nothing carries from one service date to the next.

**No interaction between vehicles.** A late vehicle does not delay the one behind it, nobody holds for a connection, and vehicles may come closer together than scheduled. Every vehicle is computed alone. Interaction is out of scope for this factor (see [future factors](#future-factors)).

### Bounded computation

Lateness at a stop depends on the draws at earlier stops of the same trip and on earlier trips of the same block on the same service date, and on nothing else. So the state at `t` needs, for each block, at most a walk of that block's trips on its service date, from its first trip to the trip the vehicle is on. The service keeps no state between requests and never looks at an earlier service date.

That walk is short in practice, and is cut shorter without changing any result:

- The **bound** of a trip is the most it can add to lateness: its intermediate stops times their cap. The bound of the block's end lateness follows by the carry rule with every draw at its cap. A block whose scheduled last arrival plus that bound is at or before `t` is finished for certain and needs no draws.
- A trip is a **reset** when the bound of the lateness carried into it is zero: its layover is at least the most the trip before it can be late. A reset starts on time whatever the draws. A walk may start at the last reset whose scheduled departure is at or before `t`: every earlier trip has finished by then.

With the seed service at scale 1, the bound of one trip is at most 24 stops × 24 s = 576 s, while bus layovers are at least 204 s and their median is 891 s, so most trips are resets and a walk covers one or two trips: at most a few dozen draws per vehicle, and a few thousand per request.

**Measured.** On the reference implementation, a full weekday-peak request (08:00) takes about 60 ms for VehiclePositions and 90 ms for TripUpdates under `realistic`, against 9 ms and 31 ms under `baseline` before this factor (and the same after). The [tests](#expected-envelope) hold a weekday-peak request under 2 seconds.

### The state at t

Every rule of [gtfs-realtime.md](../feeds/gtfs-realtime.md#vehicles-in-service) about vehicles applies to the **actual timeline**: each `a_i` and `d_i` in those rules is read as `A_i` and `D_i`. So:

- A vehicle's trip is the first trip of its block whose actual last arrival is after `t`.
- It is in service by the in-feed rule on actual times: the trip is in progress (`D_1 <= t < A_n`), or it departs within `pull_out_s` (`D_1 - pull_out_s <= t`), or it follows a short turnaround (`D_1(j) - A_n(j-1) <= max_turnaround_s`). A block's pull-out is its first trip's scheduled departure minus `pull_out_s`, since the first trip carries nothing in; it leaves the feed at its actual last arrival.
- Its position and status follow the position table on actual times. It moves along the same shape at the same speed between stops as scheduled, only later.

### Predictions

Predictions **project current lateness forward with the scheduled dwells**. They do not know future draws. Like real predictions they can be wrong, and they correct themselves as the vehicle runs. A prediction that already knew the future would be a perfect oracle, which no real feed is, and tools built on this feed would never see a prediction change.

For each trip in TripUpdates, the **predicted delay** `P`:

| The block's vehicle at `t` | `P` |
|---|---|
| On this trip, in transit from stop `k` to `k+1` (`D_k <= t < A_(k+1)`) | `L_k`, the lateness it left stop `k` with |
| On this trip, stopped at an intermediate stop `k` (`A_k <= t < D_k`) | `max(d_k, A_k + w_k, t) - d_k`: the scheduled dwell from its actual arrival, never before the scheduled departure and never before now |
| Waiting at this trip's first stop (`t < D_1`), or not out yet | `c`, the carry into this trip, which is known exactly: the trips before it have finished |
| On an earlier trip | Projected through each layover: `P_j = max(0, P_(j-1) - g_j)`, from the trip the vehicle is on |

Each stop not yet departed (`t < D_i`) gets a `stop_time_update` with:

- departure time `d_i + P`, departure delay `P`,
- arrival time `a_i + P`, arrival delay `P`, except at the stop the vehicle is stopped at, where the arrival is the actual `A_k` and its delay `A_k - a_k`; at the first stop arrival equals departure, as in the schedule.

The TripUpdate's `delay` is `P`. Every `schedule_relationship` stays `SCHEDULED`: no trip or stop is added, skipped or cancelled.

What follows:

- Predicted times along a trip never decrease, and every predicted departure is at or after `t`.
- In transit, the predicted arrival at the next stop is exact, since running time is fixed. Later stops are off by the draws still to come.
- A vehicle stopped longer than its scheduled dwell has its departure predicted at `t`, then `t` plus the step, and so on, until it leaves.
- TripUpdates and VehiclePositions agree: a vehicle in transit to stop `k+1` has updates from `k+1`; one stopped at `k` has updates from `k`; one waiting has updates from the first stop.

### Expected envelope

A full weekday (2027-03-01) under `dwell-scatter` at seed 0 (on that day `realistic` also has route 7's afternoon [congestion record](disruption.md#running-time-delays), which adds about a second to the bus mean), over every **stop event**: the departure lateness at each stop but the last, and the arrival lateness at the last. Measured on the reference implementation, with seeds 1 and 2 inside the same envelope:

| Mode | Stop events | Mean | 95th percentile | Max | On time within 60 s |
|---|---|---|---|---|---|
| subway | 5,910 | 11 s | 30 s | 48 s | 100% |
| rail | 1,600 | 10 s | 30 s | 50 s | 100% |
| bus | 21,020 | 37 s | 110 s | 215 s | 79% |

The bus row counts routes 9, 10 and 11, added on 2026-12-13 ([downtown bus routes](../world/transit-network.md#downtown-bus-routes)). Their short trips run less late, so the bus mean fell from 44 s over 15,820 stop events, with a 95th percentile of 119 s and 72% on time.

The tests assert, for seeds 0, 1 and 2: subway and rail mean from 7 to 15 s, 95th percentile from 22 to 40 s, max at most 90 s, at least 99% on time; bus mean from 35 to 55 s, 95th percentile from 95 to 145 s, max at most 330 s, on time from 64% to 80%. No dwell is negative, no departure is before its schedule, and every trip's lateness stays within its carry plus its bound.

### Future factors

Out of scope here, each its own factor and spec, with the cause-and-effect rules [determinism.md](determinism.md#cause-and-effect-between-factors) asks for:

- **Headway interaction and bunching**: a late vehicle picks up more riders and falls further behind, and the one behind catches up; holding at timepoints to even headways.
- **Signal delays**: extra running time between stations on rail and subway, shared by the vehicles behind. Extra running time on chosen segments is now a [running-time delay record](disruption.md#running-time-delays). Delays shared by the vehicles behind remain future work.
- **Breakdowns**: a vehicle stops for a while or leaves service; its trips are cancelled or covered.
- **Detours with alerts**: skipped stops and the Alerts that announce them, specified in the [disruption framework](disruption.md#detours).
- **Minimum recovery at terminals** and early running between timepoints, if a later factor needs them.

## Principles

**Inherited**
- [Deterministic](../principles.md#deterministic): every draw is keyed, and lateness follows by fixed rules from draws on the same service date.
- [Legible over realistic](../principles.md#legible-over-realistic): one distribution with three numbers per mode, one carry rule, no interaction; a person can recompute a trip by hand from the draws.
- [Perfect first](../principles.md#perfect-first): `baseline` makes no draws and is unchanged; dwell scatter is reached only through a profile.

**Local**
- **Projected, not prophetic.** Predictions use only what has happened by `t` and the schedule. When a choice would make predictions better by using a draw the vehicle has not reached yet, do not make it.

## Open questions

1. Whether busier stops (transfer stations, downtown) should scatter more than quiet ones, through a rule or a per-stop record.
2. Whether a minimum recovery time at terminals belongs in this factor or in the schedule's layover.
