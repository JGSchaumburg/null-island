# Designing common kinds of factor

For each kind of disruption an analyst is likely to ask for: the transit questions to ask, how it maps onto keyed draws, the hard part, what the feeds should report, and what the framework cannot do yet. Read the first section first: it decides whether a factor can be built now or needs framework work first.

## Contents

- What the framework supports today
- Signal or congestion delays
- Vehicle breakdowns and trip cancellations
- Bunching and headway interaction
- Detours and stop closures, with service alerts
- Operator shortage and missed pull-outs
- Weather days
- Writing up a framework change

## What the framework supports today

A rule factor is two functions, `extra` and `cap` ([rules.md](rules.md#8-what-a-factor-may-touch)): extra seconds of **dwell** at each stop of one trip on one service date. A `delays` record adds seconds of **running time** to chosen segments, a `cancellations` record cancels trips or skips stops, a `detours` record sends a bus route along another street path, and an `alerts` record posts a rider notice ([disruption-records.md](disruption-records.md)). The framework (`specs/behaviors/disruption.md`) turns dwell and running time into lateness that carries along the trip and through layovers, keeps vehicles in the feed while they are late, and writes predictions.

| Need | Today | What it would take |
|---|---|---|
| Extra time stopped at a stop | Yes | Nothing |
| Shorter dwells, down to zero | Yes, but never leaving before the scheduled departure | Nothing |
| Extra running time between stops | Yes, as a `delays` record: by route, stretch, direction, service and period, fixed or scattered | Nothing |
| Running early | No. Every stop is a timepoint; no departure before schedule | A spec decision on timepoints, then a change to `Model.runs` |
| A vehicle's state depending on another vehicle | No. Every block is computed alone | A shared, bounded rule over vehicles on a line, with its own spec (determinism.md, "Cause and effect between factors") |
| `SKIPPED` stops | Yes, as a `cancellations` record with `stops`: by route, direction, service, period and a share | Nothing |
| `CANCELED` trips | Yes, as a `cancellations` record without `stops`: by route, direction, service, period and a keyed share of trips. Not by block, and no spare covers the trip | A block-level draw for a run that never pulls out; depots for spares |
| Service alerts | Yes, as an `alerts` record, attached to a record or standing alone | Nothing |
| Detours along another street path, with stops not served and existing stops served instead | Yes, as a `detours` record: GTFS Realtime trip modifications, with a new shape in the trip updates feed | Nothing |
| Slower buses on chosen streets, longer waits at chosen corners | Records only: `slowdowns` and `waits` are read, checked and can carry an alert, but move no bus yet ([disruption-records.md](disruption-records.md#a-slowdown-or-a-wait-on-the-streets)) | Plan `traffic-motion`. Until then a bus corridor's congestion is a `delays` record |
| Temporary stops on a detour, at a corner that is not normally a stop | Yes, as a `temporary` replacement in a `detours` record: a realtime `Stop` entity in the trip updates feed | Nothing |
| Temporary stops outside a detour, added trips | No. Trip ids must all be in the schedule, and a stop outside the schedule exists only as a detour's replacement | Spec work on `NEW` trips |
| Depots, deadheads, pull-outs from a garage | No. There are no depots yet | World data (an operational extension in principles.md) |
| Different behaviour by time of day | Yes, from the trip's scheduled times (`x.arr`, `x.dep`) | Nothing |
| Per line, route or stop | Yes, from `x.trip.route_id` and `x.trip.stop_times` | Nothing; cite the list in the spec |
| A disruption lasting across midnight into the next service day | No. Nothing carries across service dates | Would break the bounded look-back; usually redesign instead |

If the analyst's factor needs a "No" row, see [Writing up a framework change](#writing-up-a-framework-change).

## Signal or congestion delays

**Ask:** Which lines and which segments? Rail and subway only, or bus corridors too? Peak only? How many seconds per segment, typically and at worst? Is it a background slowdown (every train loses a bit) or an incident (one signal failure, then everyone waits)? Do trains behind queue up?

**Keyed draws:** for a background slowdown, one draw per trip, service date and segment: key `(trip id, service date, stop sequence of the segment's start)`, drawn from a skewed distribution scaled by period. For an incident on a segment, draw per segment and time window, not per trip: key `(segment id, service date, window index)` with a `"onset"` and a `"length"` kind, so every train through that segment in that window sees the same incident.

**The hard part:** the delay is running time, not dwell. And an incident is shared by every vehicle through the segment, so the trains behind must queue: that is vehicle interaction, and the look-back must stay bounded (an incident window keyed by service date and index is bounded; "the train ahead's lateness" is not, unless capped).

**Feeds:** `delay` and predicted times in TripUpdates; vehicles crawl in VehiclePositions. For an incident, an alert with cause `TECHNICAL_PROBLEM` and effect `SIGNIFICANT_DELAYS` on the affected routes.

**Supported now:** a background slowdown on chosen segments and hours is a `delays` record, and its alert an `alerts` record ([disruption-records.md](disruption-records.md)). **Not supported yet:** shared incidents across vehicles, where the trains behind queue. A per-trip background slowdown that the analyst agrees can be held at stations (as extra dwell at the station before the slow segment) is buildable today, and some real systems do hold trains at stations for signals. Say this trade-off out loud.

## Vehicle breakdowns and trip cancellations

**Ask:** Which modes? How often, per vehicle per day or per thousand trips? Where does it happen: anywhere, mid-trip? What happens next: the vehicle sits for N minutes and goes on, or leaves service? Is the trip cancelled, the rest of the block, or covered by a spare? Does dispatch run a replacement?

**Keyed draws:** whether a block has a breakdown: Bernoulli on key `(block id, service date)`. Where and how long: uniforms 1 to 3 of the same key, or a `"where"` and `"length"` kind. Per trip instead: `(trip id, service date)`.

**The hard part:** a breakdown that only stops the vehicle for a while is extra dwell at one stop, buildable now. Leaving service means the block's later trips are cancelled or covered, which needs trip status. The vehicle behind on the same line may be blocked (subway, rail) or pass (bus): interaction.

**Feeds:** the trip `delay` grows while it sits; if cancelled, `schedule_relationship: CANCELED` on the TripUpdate and the vehicle leaves VehiclePositions. An alert with cause `TECHNICAL_PROBLEM`, effect `SIGNIFICANT_DELAYS` or `REDUCED_SERVICE`.

**Not supported yet:** cancellations, alerts, spares, blocking the line.

## Bunching and headway interaction

**Ask:** Which routes? How does it start (one late bus picks up more riders)? How strong is the effect: seconds of extra dwell per minute of headway gap? Does the bus behind catch up and run empty? Does dispatch hold buses to even headways, and where?

**Keyed draws:** none new, often. Bunching is a rule on top of existing draws: a bus's dwell grows with the gap ahead of it. The draws stay dwell scatter's; the rule reads other vehicles' timelines.

**The hard part:** this is pure vehicle interaction. A bus's dwell depends on the bus ahead, which depends on the one ahead of that, back to the start of service. To keep random access, the rule must be bounded: for example, only the vehicle immediately ahead on the same route and direction, on the same service date, with a cap on how much the gap can add. Prove the bound in the spec. dwell-scatter.md lists this as a future factor.

**Feeds:** delays in TripUpdates; vehicles close together in VehiclePositions; no alert.

**Not supported yet:** reading another block's timeline. Needs a framework plan with its own spec on the order of computation and the bound.

## Detours and stop closures, with service alerts

**Ask:** Which route, which stops are closed, between which dates and hours? Is it planned (construction) or sudden (an incident)? Does the bus take another path, and is it longer? Are there temporary stops? What does the rider-facing alert say?

**Build it as:** a closed stop on an unchanged path is a `cancellations` record with `stops`. A bus that takes another street is a `detours` record with its path, `delay_s` and an attached `DETOUR` alert ([disruption-records.md](disruption-records.md#a-detour)). A planned detour makes no draws. A random closure would be a new kind: Bernoulli on `(route id, service date, period)` or `(stop id, service date)`.

**Feeds:** for a detour, a `TripModifications` and a `Shape` entity in TripUpdates (experimental in GTFS Realtime), a `Stop` entity per temporary stop, an update by `modified_trip` and a fallback update with the stops not served `SKIPPED` per trip, the bus on the path in VehiclePositions, and the alert with cause `CONSTRUCTION` or `ACCIDENT`, effect `DETOUR`, informed entities on the route and stops not served, active periods, header and description text.

**Not supported yet:** a dwell at a temporary stop (the specification says departure equals arrival there), detours on rail and subway lines, random closures.

## Operator shortage and missed pull-outs

**Ask:** Which modes and depots? How many runs go out short on a bad day: a share of blocks, a number? Which ones are dropped first (the first trip of the day, peak trippers)? Is it announced?

**Keyed draws:** per block and service date: Bernoulli on `(block id, service date)` for "this run does not go out", maybe with a `"which trips"` kind.

**The hard part:** a block that does not pull out means all its trips are cancelled, and the vehicle never appears. Real agencies have depots and deadheads; this world has none yet.

**Feeds:** `CANCELED` TripUpdates for the block's trips; no vehicle in VehiclePositions; an alert with cause `STRIKE` or `OTHER_CAUSE`, effect `REDUCED_SERVICE`.

**Supported now:** cancelled trips by route, period and a share (`cancellations` records), and alerts. **Not supported yet:** a whole block that never pulls out, depots.

## Weather days

**Ask:** What kind of weather: snow, heavy rain, heat? How often per season, and which days? Which modes suffer most (buses in snow, rail in heat)? Everything slower by a share, or specific problems (switch failures, a closed bridge)? Do agencies run a reduced schedule? Is there an alert?

**Keyed draws:** whether a service date is a weather day: Bernoulli on `(service date)` alone, with a per-season rate. Severity from uniform 1 of the same key. Then per-trip effects keyed as usual, scaled by the day's severity.

**The hard part:** a whole-day effect is easy to key and keeps random access. Most of the effect is slower running, which needs the running-time hook. A reduced schedule is a different timetable, which the schedule feed cannot show (a world change, or cancellations).

**Feeds:** delays; an alert with cause `WEATHER` and effect `SIGNIFICANT_DELAYS` or `REDUCED_SERVICE` over the day.

**Not supported yet:** running time, alerts, reduced service. A "slow boarding in bad weather" variant (longer dwells on weather days) is buildable today.

## Writing up a framework change

When a factor needs a "No" row from the first table:

1. Name the missing capability in transit terms for the analyst, and what the factor can or cannot do without it.
2. Write `plans/<capability>.md` (`status: planned`), listing the specs it changes (usually `specs/feeds/gtfs-realtime.md`, `specs/behaviors/determinism.md`, and a new shared spec), the approach, and validation that includes every determinism guarantee, the bounded look-back, `baseline` unchanged and frozen history.
3. Make the factor's plan depend on it.
4. Prefer the smallest capability that serves this factor and the next likely ones. For example, a running-time hook (`extra_running(x, date, seed, settings)` with its own cap) serves signal delays and weather; trip status serves breakdowns and shortages.
5. Hand the decision on building it to the analyst and a maintainer. Do not reshape `realtime.py` quietly inside a factor's pull request.
