# Worked example: dwell scatter

Dwell scatter is the first factor, built under `plans/first-disruption-factor.md`. Here it is traced through the whole method, so a new factor can copy the pattern. Its spec is `specs/behaviors/dwell-scatter.md`; its code is `src/null_island/dwell_scatter.py`; its tests are `tests/test_dwell_scatter.py`.

## The conversation it would have had

- **What happens on the street?** Vehicles spend a little more or less time at each stop than the timetable allows. A crowd, a wheelchair ramp, a runner holding the doors make it longer; an empty stop makes it shorter.
- **Where and when?** Every intermediate stop of every trip, all modes, all day. Not the first or last stop.
- **How often and how bad?** Every stop, a small amount. Most dwells are on time; long ones are three times as likely as short ones. Subway is tightest (level boarding, platform staff): 5 s short to 15 s long. Rail and bus are wider: 8 s short to 24 s long.
- **How does it clear?** A short dwell wins back lateness, but no vehicle leaves a stop early: every stop is a timepoint. Layover at the terminal absorbs lateness up to the scheduled gap; the rest carries into the next trip of the block. Nothing carries to the next day.
- **Other vehicles?** Out of scope. A late bus does not delay the one behind it. Listed as future factors.
- **What should the feeds say?** Delays in TripUpdates, vehicles later along their shapes. Predictions project the current lateness forward with scheduled dwells; they do not know the future. Every stop stays `SCHEDULED`; no alerts.
- **Settings?** One: `scale`, 0 to 2, default 1, multiplying both bounds.
- **Goes in?** `realistic`, from service date 2026-12-13, and `realistic` became the default profile.

Reflected back, in the shape from [conversation.md](conversation.md#reflect-it-back):

    Factor: dwell-scatter
    What happens: each vehicle dwells a little longer or shorter than scheduled at each stop
    Where and when: every intermediate stop, all modes, all day, every day
    How often and how bad: every stop; subway -5 to +15 s, rail and bus -8 to +24 s, most likely on time
    How it clears: short dwells recover, never early; layover absorbs; nothing crosses midnight
    Other vehicles: not affected; bunching is a later factor
    What the feeds say: delays and predictions in TripUpdates; no skipped stops, no alerts
    Settings: scale, 0 to 2, default 1
    Goes in: realistic from 2026-12-13
    Not in this factor: bunching, minimum recovery at terminals, busier stops scattering more

## Its key and distribution

One draw per intermediate stop. Key fields after the seed and `"dwell-scatter"`: trip id, service date `YYYYMMDD`, stop sequence. Uniform 0 goes through a triangular distribution with its mode at 0, bounds from the mode table times `scale`, rounded half up to whole seconds. Only exact operations and `sqrt`, so every language gets the same seconds.

The first test vector: seed 0, trip `route/bus-7/weekday/0/073000`, date `20270301`, stop sequence 3 gives u0 `0.06397863608573662`, x `-3.952960237661536`, so 4 seconds short. In code:

    from null_island import keyed_random, dwell_scatter
    u = keyed_random.uniform(0, "dwell-scatter", "route/bus-7/weekday/0/073000", "20270301", 3)
    dwell_scatter.deviation(u, "bus", 1.0)    # -4

That trip's deviations along its stops are `(0, -4, -4, 12, 1, 5, 9, 14, -2, 0)` and its lateness leaving each stop is `(0, 0, 0, 12, 13, 18, 27, 41, 39, 39)`: the two short dwells at the start recover nothing (it is on time), then lateness builds and one short dwell near the end wins back 2 seconds.

## Its cap and look-back

`cap` is the upper bound rounded half up: 24 s for bus at scale 1. A trip's worst case is its intermediate stops times 24 s, at most 576 s; most bus layovers are longer, so most trips start on time whatever the draws, and a request walks only one or two trips per vehicle. Measured: 60 ms for VehiclePositions and 90 ms for TripUpdates at weekday 08:00.

## Its code, and where it plugs in

- `dwell_scatter.py`: `NAME`, `RANGE` (the mode table), `SCALE_*`, `triangular`, `bounds`, `deviation`, `extra`, `cap`.
- `profiles.py`: `DWELL_SCATTER = Factor(dwell_scatter.NAME, (Setting("scale", "decimal", ...),), dwell_scatter)`, in `FACTORS`; `REALISTIC = named("realistic", (Entry(dwell_scatter.NAME, (), start="2026-12-13"),))`.
- `realtime.py`: `Perturbation` sums every active factor's `extra` and `cap`; `Model.runs` applies the propagation rules; `block_at` writes the predictions. These are shared and did not need to know which factor they were running.

## Its table

`tools/factor_stats.py`, Monday 2027-03-01, seed 0, realistic against baseline:

| Mode | Profile | Trips | Stop events | Mean | 95th pct | Worst | On time (60 s) | On time (-1 to +5 min) | Trips 5+ min late |
|---|---|---|---|---|---|---|---|---|---|
| subway | realistic | 788 | 5,910 | 11 s | 30 s | 48 s | 100% | 100% | 0 |
| subway | baseline | 788 | 5,910 | 0 s | 0 s | 0 s | 100% | 100% | 0 |
| rail | realistic | 320 | 1,600 | 10 s | 30 s | 50 s | 100% | 100% | 0 |
| rail | baseline | 320 | 1,600 | 0 s | 0 s | 0 s | 100% | 100% | 0 |
| bus | realistic | 1,062 | 15,820 | 44 s | 119 s | 215 s | 72% | 100% | 0 |
| bus | baseline | 1,062 | 15,820 | 0 s | 0 s | 0 s | 100% | 100% | 0 |

What an analyst would say about it: buses run under a minute late on average, almost never more than four minutes, and all within the usual one-early-five-late window. That is a well-run system on a calm day. Turning `scale` to 2 roughly doubles every number and pushes some buses past five minutes. The spec's envelope and the tests assert these ranges for seeds 0, 1 and 2.

## Watching it

    http://127.0.0.1:8080/p/realistic/?at=2027-03-01T07:45:00Z&speed=60
    http://127.0.0.1:8080/p/baseline/?at=2027-03-01T07:45:00Z&speed=60

Side by side, buses on route 7 (the downtown circulator) fall a few seconds behind their twins at each busy stop, and the gap grows along the trip. Subway trains look almost the same: their scatter is small.

## Its tests, by name

`test_vectors`, `test_the_subway_key_bytes`, `test_the_distribution_bounds_and_skew`, `test_draws_use_exactly_the_key_fields`, `test_the_worked_trip`, `test_a_full_weekday_is_in_the_envelope` (seeds 0, 1, 2), `test_scale_zero_is_the_baseline`, `test_scale_widens_the_scatter`, `test_predictions_are_monotonic_and_not_in_the_past`, `test_vehicles_are_on_their_shapes`, `test_every_realtime_id_is_in_the_schedule`, `test_trip_updates_and_vehicles_agree`, `test_vehicle_positions_follow_the_actual_times`, `test_predictions_project_current_lateness`, `test_a_long_dwell_pushes_the_predicted_departure_to_now`, `test_realistic_before_its_start_is_the_baseline`, `test_realistic_from_its_start_is_not`, `test_an_end_turns_the_factor_off`, `test_factors_are_independent` (with the test-only `Holdups` factor), `test_entities_are_independent` (route 8 removed from a copy of the world), `test_random_access_and_two_processes`, `test_a_service_restart_gives_the_same_bytes`, `test_seeds`, `test_the_lookback_covers_any_lateness`, `test_a_peak_request_is_fast`. Plus the digests in `tests/test_frozen_history.py`.

A new factor needs the same set, adapted. Where a test is specific to dwell scatter's rules (the worked trip, the long-dwell prediction), write the equivalent for the new factor's own rules.
