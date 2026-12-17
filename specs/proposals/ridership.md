# Proposal: ridership and a TIDES export

Status: a proposal for the owner to read. It is not a spec, and nothing is built from it until the owner accepts it ([proposals](README.md)).

## Purpose

SimTA publishes what it plans to run (GTFS Schedule, and the TODS export for the operations view) and where its vehicles are (GTFS Realtime). It does not say who rode. The owner has asked for ridership so SimTA can also publish [TIDES](https://tides-transit.org/), the standard for what a transit system actually did: trips performed, stop visits with boardings and alightings, and station entries and exits. TIDES is the last of the operational feeds named in the [future extensions](../principles.md#future-extensions), and the [TODS export](../behaviors/non-revenue.md#the-operations-feeds) already says it needs its own spec.

This proposal adds two things:

- **demand**, a small set of numbers on the map that say how many people each place sends and draws, by period,
- **a TIDES export**, built from the service SimTA ran under a profile plus the riders that demand puts on it.

Ridership is reported, not simulated. A rider has no route choice, no transfer and no memory. A boarding is a count at a stop on a trip, the way an automatic passenger counter records it, and TIDES records counts the same way.

### The test it enables

| Analysis | What a tool computes from TIDES | What it should recover |
| --- | --- | --- |
| Ridership by route and period | Sum of boardings | The demand the map puts on that route, within the scatter of the draws |
| Load profile | Load along a trip, stop by stop | Where riders board and alight: the busy stops are the ones near the places that draw people |
| Busiest stops and stations | Boardings and alightings, entries and exits | The venues and districts with the most demand |
| Schedule against actual | Planned times against actual times in `trips_performed` and `stop_visits` | The profile's delays and cancellations, which the realtime feeds already report |
| A venue's effect | Boardings at the university's and the airport's stops | The venue's demand numbers |

Every count follows from numbers in the repo, so a tester can check a tool's answer against them.

## Demand

The map already holds the start of this. The university carries `demand:students`, `demand:staff` and `demand:beds`, the airport `demand:passengers_day`, and the stadium its seated `capacity`. The [base map](../world/base-map.md) says "later demand modelling reads it". What is missing is the rest of the city: the ten districts have a land use and no numbers.

- **Each district gains two keys**: `demand:residents` and `demand:jobs`, whole numbers. Residential districts weigh to residents, Origin and the industrial districts to jobs. The numbers are round and chosen by pull request, like every other part of the world.
- **Each stop and station serves the places nearest it.** A district's demand is shared among the stops inside it, and a venue's goes to its `nearest_station` and the stops at its edge. This is computed, not stored.
- **Periods shape the day.** The six service periods already exist. Each gets a share of the day's trips, with residents leaving home in the morning peak and returning in the evening, jobs the other way round, and the university and airport spread wider.
- **A trip's riders.** At each stop a trip boards a count drawn around the stop's rate for that period, divided among the trips that serve it. Each rider alights at a later stop on the trip, weighted by what draws people there. Load is boardings less alightings, stop by stop.

Every count is a keyed draw on the service date, the trip and the stop, so any trip on any date is computed alone, without replaying the day ([determinism](../behaviors/determinism.md)). Demand is the same under every profile. A profile changes which trips run and when, so a trip it cancels carries no riders, and its riders are not moved to another trip.

## The TIDES export

It sits beside the TODS export and follows its pattern: one zip, written by a command and served by the API, the same bytes on any machine for the same world, profile, seed and date.

- **One service date per zip.** TIDES is organised by service date. A weekday has 2,890 trips and 28,530 stop visits, so a day is small enough to serve.
- **Under a profile.** TIDES says what happened, so the export takes the profile prefix like the realtime feeds: `/p/realistic/tides.zip?date=2027-03-01`. Under `baseline` it matches the schedule to the second.
- **Packaged as TIDES asks**: CSV files and a `datapackage.json`, the [Frictionless](https://frictionlessdata.io/) format the standard uses.

The first tables:

| Table | One row per | From |
| --- | --- | --- |
| `trips_performed` | Trip run on the date, deadheads included | The vehicle day, with actual start and end from the profile |
| `stop_visits` | Trip at a stop | Actual arrival and departure from the profile, boardings, alightings and load from demand |
| `station_activities` | Station and 15-minute period | Entries and exits, from the boardings and alightings of every trip at its platforms |
| `vehicles` | Unit of the fleet | The same units, ids and labels as the TODS export and the realtime feeds |

Ids join to everything SimTA already publishes: `trip_id_scheduled`, `route_id` and `stop_id` to the schedule, `vehicle_id` to the realtime feeds and TODS.

## What is left out

| Left out | Why | What adding it would need |
| --- | --- | --- |
| `vehicle_locations` | A day at the realtime step of 5 s is well over a million rows | A coarser step, or a separate file per route |
| Passenger events (individual boardings and alightings) | The counts in `stop_visits` carry the same information for most tools | One row per rider, drawn from the same counts |
| `fare_transactions` | SimTA has no fares | The fares extension, with its own spec |
| Operators | The world has no operators, as in the TODS export | Operators and runs |
| Crowding and pass-ups | Vehicles have no seated or standing capacity today | Capacity on each unit, and a rule for riders left behind |
| Boardings that lengthen dwell | Dwell comes from its own factor, and coupling the two would change today's realtime feeds | A factor that reads the counts |
| Occupancy in GTFS Realtime | It would change every existing realtime response | A later plan, perhaps behind a request flag like the [non-revenue flag](../api/endpoints.md#the-non-revenue-flag) |
| Counting error | SimTA publishes true data | Nothing now |

## What it costs to build

| Plan | Depends on | Scope |
| --- | --- | --- |
| `district-demand` | none | The two keys on every district, their rule in validation, the numbers |
| `ridership` | `district-demand` | The demand model, its keyed draws and a command that prints a route's riders by period |
| `tides-export` | `ridership` | The four tables, the zip, the command and the endpoint, checked against the standard's schemas |

## Decisions for the owner

1. **Which TIDES version.** v1.0 is the stable release, tagged 2025-12-26. v2.0-alpha.1 is a pre-release from 2026-12-15 that renames tables (`passenger_events` becomes `device_events`, `operators` becomes `crew`) and changes every enumeration from Title Case to snake_case. Recommend v1.0, pinned the way the TODS export pins 2.1.0, and a later plan to move to 2.0 when it is released. The alternative is to build to v2.0 now and track it as it changes.
2. **Where demand comes from.** Recommend district and venue numbers on the map, so every count traces to a place you can see. The alternative is a rate on each stop in its own record, which is less to design and harder to reason about.
3. **The size of the city.** Recommend round totals that make the counts easy to check by hand, chosen in `district-demand` with a table of what each gives a weekday. The alternative is numbers sized to a real city, which read as more real and are harder to check.
4. **Profile or not.** Recommend that the export follows the profile, since TIDES reports what happened. The alternative is a planned-only export like TODS, which would carry no actual times.
5. **The first tables.** Recommend the four above. The alternative adds `vehicle_locations` at a coarse step from the start.
