# Null Island

## What this is

Null Island is a made-up island city at latitude 0, longitude 0. Its transit agency, SimTA, runs a subway, rail and buses. This repo defines the world as data and produces a GTFS Schedule feed, GTFS Realtime feeds, a map viewer and a container image that serves them all. Every output is a pure function of (time, profile, seed): any moment can be asked for directly and gives the same bytes every time. The repo is public and pre-release. People read it in [README.md](../README.md); this file is for you.

## Where things live

- `world/`: the island. `map.geojson` and `alignments.geojson`, plus gitsheets records under `transit/` (the network and the `depots`), `service/`, `traffic/` (the typical day: street speeds and signals) and `disruptions/` (running-time delays, cancellations, detours, slowdowns, waits and alerts, picked by profiles), declared in `.gitsheets/`.
- `src/null_island/`: the package and the `null-island` command (`cli.py`). `world.py` and `validate.py` read and check the world, `geojson.py` writes canonical GeoJSON, `schedule.py` and `gtfs.py` build the schedule, `realtime.py` computes vehicle state and the feeds, `service.py` is the HTTP service, `profiles.py` holds named profiles and the factor registry, `keyed_random.py` makes every random draw, `disruptions.py` reads disruption records and computes alerts, `running_time.py` is the running-time delay, `cancellations.py` picks cancelled trips and skipped stops, `detours.py` builds detoured trips' modified trips and encodes their shapes, `dwell_scatter.py` is the first rule factor, `streets.py` derives street segments and intersections from the roads and matches bus paths to them, `traffic.py` resolves the typical day of traffic and the `slowdowns` and `waits` records for a segment or intersection, a period and a service date, `fleet.py` sizes each depot's fleet from its blocks and assigns its units to blocks each day, `tods.py` writes the TODS 2.1.0 export of the planned vehicle day and applies its supplements to the schedule, `tracks.py` finds each rail and subway yard's deadhead paths and times over the alignments and its lead, `deadheads.py` finds each bus depot's pull-out and pull-in paths over the streets and their planned times.
- `src/null_island/viewer/`: the map viewer page and script (`static/`), its pinned third-party manifest (`vendor.json`) and the provisional buildings.
- `tools/`: `check_links.py` (Markdown links), `factor_stats.py` (a day's lateness by mode), `gtfs-validator/` (the pinned validator and its gate), `image/check.py` (every endpoint of a running service), `viewer/screenshots.py`, `world/city_hall.py`, `world/stadium.py` and `world/university.py` (the landmarks), `world/depots.py` (the bus garages and the rail and subway yards), `world/airport.py` (the airport and its new land), `world/roads.py` (the roads out of downtown), `world/grid.py` (the grid carried out to the ring, and its four squares), `world/level_crossings.py` (every road crossing a surface rail line at grade; rerun after any road change), `sketch/` (old sketch images).
- `tests/`: pytest, offline. `test_frozen_history.py` pins past feed bytes.
- `specs/`: what should be true. Start at [specs/README.md](../specs/README.md).
- `plans/`: work in flight, one file per chunk of work ([plans/README.md](../plans/README.md)).
- `.agents/skills/`: the skills below, each linked into `.claude/skills/`.
- `Dockerfile`, `.github/workflows/ci.yml`: the image and CI. `dist/` is generated and never committed.

## Commands

Python 3.12 or later. From the repo root:

    python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
    .venv/bin/null-island validate          # every world rule; exits 1 on any problem
    .venv/bin/null-island gtfs              # writes dist/gtfs/schedule.zip, same bytes every time
    .venv/bin/null-island tods              # writes dist/gtfs/tods.zip, the TODS 2.1.0 export; --applied FILE for the validator
    .venv/bin/null-island viewer-assets     # fetches the viewer's pinned files once, about 2.5 MB
    .venv/bin/null-island streets --route bus-7   # the street model's counts and one route's segments
    .venv/bin/null-island streets --depot waypoint-garage   # a bus depot's pull-outs and pull-ins, their paths and planned times
    .venv/bin/null-island traffic --route bus-7 --period pm-peak   # the speed and wait in force on each block, and why
    .venv/bin/null-island serve             # http://127.0.0.1:8080; --port to change it
    .venv/bin/pytest

With the service running, open:

- `http://127.0.0.1:8080/?at=2027-03-01T08:00:00Z&speed=60`: the viewer, a weekday 08:00 at 60 times speed.
- `http://127.0.0.1:8080/p/baseline/`: the perfect schedule. `/p/realistic/` is the default profile.
- `/gtfs/schedule.zip`, `/gtfs/tods.zip?date=2027-03-01`, `/gtfs-rt/vehicle-positions?at=2027-03-01T07:30:00Z&format=json`, `/world/streets.geojson`, `/version`. All endpoints: [specs/api/endpoints.md](../specs/api/endpoints.md).

Opt-in tests, each also run by CI:

- `pytest tests/test_realtime.py --gtfs-rt-js -k another_library`: a second decoder. Needs Node.js and npm.
- `pytest tests/test_viewer_browser.py --viewer`: the viewer in headless Chromium. Needs `pip install -e '.[dev,browser]'`, `python -m playwright install chromium` and `viewer-assets`.
- `pytest tests/test_gtfs.py --gtfs-validator`, or `tools/gtfs-validator/run.sh` after `gtfs`: the pinned GTFS validator. Needs Docker, or Java 17+ with `GTFS_VALIDATOR_JAR`.

Plans: `.agents/skills/specops/scripts/specops next` and `specops dag` (Node.js 20+). A day's lateness: `.venv/bin/python tools/factor_stats.py --profile realistic --against baseline`.

Before you push, run what CI runs, in this order:

1. `.venv/bin/null-island validate`
2. `.venv/bin/pytest`, then `git status --porcelain` must print nothing
3. `.venv/bin/null-island gtfs`
4. `python3 tools/check_links.py`
5. `.agents/skills/specops/scripts/specops next` and `dag`
6. The opt-in tests above that your change touches

CI also checks every record with the gitsheets command line, builds the zip twice and compares, smoke-tests the service and runs the image read-only with no network ([checks 1 to 10](../specs/architecture.md#continuous-integration)).

## Rules that must not be broken

- **Specs lead.** Change the spec first, then the code. Spec, plan and code ride in one PR; never a spec-only PR. Drift between them is a bug.
- **A `done` plan is frozen.** Never edit one; follow-ups go in a new plan. A spec change ripples to its open plans: `grep -l '<spec-path>' plans/*.md`.
- **History is frozen.** A past moment under a named profile keeps its bytes, because people build on past feeds. During the world-building phase (the owner's ruling of 2026-12-13) a pull request may change history on purpose where that keeps building fast, naming the pins it moves and why. The guard and pins stay as they are and still catch accidents ([the world-building phase](../specs/behaviors/determinism.md#the-world-building-phase)). Named profiles are dated entries; a new or changed entry starts no earlier than the day its PR merges. Pinned digests in `tests/test_frozen_history.py` and CI are extended, never edited to make a test pass; only a forecast pin (a future moment) changes, with a dated entry and its reason. ([determinism](../specs/behaviors/determinism.md#history-is-frozen))
- **The one exception:** before the first public release, a world change may alter past output, and its PR says which outputs changed. ([open question 3](../specs/behaviors/determinism.md#open-questions))
- **`baseline` bytes never change.** It is the perfect schedule consumers test against. ([perfect first](../specs/principles.md#perfect-first))
- **Every random draw goes through `keyed_random`**, keyed by what it is about. Never `random`, `numpy.random` or the wall clock, so any moment replays on any machine. ([keyed randomness](../specs/behaviors/determinism.md#randomness-is-keyed-never-sequential))
- **Any moment is computable without replay, and the service keeps no state.** Replicas must agree and any request must be fast. ([purity](../specs/behaviors/determinism.md#what-purity-means-here))
- **A factor never changes the schedule feed.** Disruption shows only in realtime; the timetable is the promise. ([gtfs-realtime](../specs/feeds/gtfs-realtime.md#rule))
- **A disruption record starts no earlier than its `added` date, the day it merges, and a started record is only ever given an `end`.** No corrections to the past. ([the frozen-history guard](../specs/behaviors/disruption.md#the-frozen-history-guard))
- **Every realtime trip, route and stop id exists in the schedule**, so any consumer can join the two. The two exceptions are a detour's `shape_id` and a detour's temporary stop's `stop_id`, which GTFS Realtime requires to differ from the schedule's. A vehicle id is a unit of the fleet, such as `bus/1042`, the same under every profile ([fleet numbers](../specs/behaviors/non-revenue.md#fleet-numbers-in-the-realtime-feeds)).
- **Out-of-service vehicles are filtered at the output; the model keeps them**, because later operational feeds report them. ([vehicles in service](../specs/feeds/gtfs-realtime.md#vehicles-in-service))
- **World files change only through their tools** ([World files](#world-files)), so a change is a reviewable one-line diff. Disruption records are world files too.
- **Third-party code is pinned by hash, actions by full commit SHA**, so builds are reproducible and nothing changes under us.
- **Nothing private.** The repo is public: no private host, cluster name or credential, and no other private detail. The project's public address, `https://www.ridesimta.org`, is fine. ([container and hosting](../specs/architecture.md#container-and-hosting))

## World files

- GeoJSON stays in [canonical form](../specs/world/format.md#canonical-geojson-form). Write it with `null_island.geojson`, never by hand-formatting.
- Records are gitsheets TOML. Never hand-serialize TOML. After editing a record file by hand, run `npx -y gitsheets check <sheet> <file> --fix`. Put a bulk change in one gitsheets call, so it is one commit.
- gitsheets commits to the branch but does not update your files, so after a gitsheets write run `git checkout HEAD -- world/`. Records stay on the code branch ([how records are written](../specs/world/format.md#how-records-are-written)).
- Run `null-island validate` after any world change.

## Which skill to use

Invoke the matching skill before you start that kind of work. Each lives in `.agents/skills/<name>/` and is linked into `.claude/skills/`.

- **specops** (`.agents/skills/specops/`): spec-driven development and the plans protocol. Triggers: any spec, plan or build, starting a feature, closing out a plan. Use it instead of built-in plan mode.
- **gitsheets** (`.agents/skills/gitsheets/`): the git-backed record store and its command lines. Triggers: reading or writing any record under `world/transit/` or `world/service/`, or a `.gitsheets/` config.
- **null-island-factors** (`.agents/skills/null-island-factors/`): building and reviewing disruption factors, disruption records (slow zones, congestion, cancellations, skipped stops, alerts) and named profiles with a transit analyst. Triggers: any factor or profile work, including requests that never say "factor": delays, slow zones, alerts, bunching, breakdowns, "make it more realistic", tuning `realistic`.

A new skill added to `.agents/skills/` is added to this list in the same pull request.

## How to work here

- Work on a branch and open a pull request against `main`. Never commit or push to `main`. Never force-push a shared branch; bring your own up to date with `git rebase origin/main`.
- Never merge your own pull request unless the person you work for tells you to.
- Conventional commits, as the log uses them: `docs(specs):` first, then `chore(plans):`, then `feat(<area>):`, `fix(<area>):`, `test(<area>):`, `docs:`, `ci:`. Areas include `world`, `realtime`, `service`, `viewer`, `tools`. Keep commits small.
- A good PR body says what changed and why, links the plan and spec, lists the checks you ran, and names any changed digest or output with its reason.
- Wait for CI. Fix a failing check; never weaken, skip or delete a test to get green. When a check fails, say in a sentence what it protects.
- If you are stuck after an honest effort, stop. Write down where and why in the plan and the PR, and say a maintainer needs to look.

## Working with someone who does not write code

Transit analysts open this repo to design factors. Lead with the point. Use transit words, not software words: "the bus leaves 40 seconds late". Ask a few questions at a time, each with a default. Never hand them a stack trace or a diff. Before you call anything done, show it: the `factor_stats.py` table, viewer addresses to compare, or a screenshot. The full method is in the [null-island-factors skill](../.agents/skills/null-island-factors/SKILL.md).

## Known limits today

These change; check the specs before you promise anything.

- Factors can add or remove dwell at stops (dwell scatter), add running time on chosen segments and hours (`delays` records), cancel trips or skip stops (`cancellations` records), send a bus route along another street path as GTFS Realtime trip modifications, serving existing or temporary stops on it (`detours` records) and post rider alerts (`alerts` records). Early running (except after a skipped stop), spares, temporary stops outside a detour and vehicles affecting each other are not built. The viewer draws a detoured bus along its detour, draws the detour, its temporary stops and the stops not served, lists the alerts in force with cancelled trips counted per route, and gives a vehicle's delay on its card ([map viewer, disruptions](../specs/screens/map-viewer.md#disruptions)).
- The Alerts feed is empty under `baseline`. Under `realistic` it holds the R1 slow zone alert from service date 2026-12-14 to 2027-02-01, the route 3 operator shortage alert from 2026-12-15, the Bridgehead closure alert from 2026-12-15 to 2026-12-19, the route 7 East 4th Avenue detour alert from 2026-12-16 to 2026-12-23, and the route 7 West 4th Avenue detour alert, which names its temporary stop, from 2027-01-04 to 2027-01-09.
- Buildings are generated placeholders, except Null Island City Hall, Nil-Nil Stadium, the university's, the depots' and the airport's terminal. The viewer draws the stadium by its tags: its building parts, its pitch with markings close in, the floor of its bowl, its plaza, its gates and its name ([map](../specs/screens/map-viewer.md#map)). Its three surface lots are `parking` features, drawn as asphalt with stall rows close in. They are not streets.
- Grace Hopper International Airport (`NIL`) stands on land reclaimed off Headway Heights. The viewer draws any airport by its tags: apron, taxiways, the runway with its markings, gates, the terminal's parts, its name and a few parked aircraft as decoration. Its runway, taxiways and apron are not streets; Airport Way and Nanosecond Way are. No line or route serves it yet (plans `airport-rail-link`, `airport-express`, `airport-buses`, `airport-late-service`).
- The University of Origin and Destination stands at Northing. The viewer draws its buildings, the library's parts, its greens, its pitch and its gates by the same tags, not its site, footways or name, nor labels for the library or the gates (plan `viewer-campus-grounds`). Its shuttle and term calendar are planned, not built (`campus-shuttle`, `term-calendar`).
- Streets are segments and intersections ([streets](../specs/world/streets.md)), and every bus route runs on them. Traffic on them is partly built: the typical day is neutral (every street at 20 km/h, no signals), and `slowdowns` and `waits` records are read, checked and can carry an alert, but nothing moves a bus yet. Its plans, in order: `traffic-records` (built), `traffic-schedule`, `traffic-motion`, `traffic-feeds`, `traffic-truth`, `downtown-traffic`, `route-7-on-streets` ([traffic](../specs/behaviors/traffic.md#what-is-built)). Routes 7, 9, 10 and 11 are the bus routes on the downtown grid ([downtown bus routes](../specs/world/transit-network.md#downtown-bus-routes)).
- Depots are on the map (Waypoint Garage, Epsilon Outstation, Bearing Yard and Antipode Yard, the subway yard). The vehicle day is built in the realtime model (`null_island.vehicle_day`, `Model.walk` and `Model.day`): pull-outs, pull-ins, mid-day pull-ins, repositions after cancelled trips and a vehicle's position on a deadhead, with delays, slowdowns and waits acting on deadheads. The public feeds still show only vehicles in service, so a vehicle appears at its first stop and leaves at its last, unless a request sets the non-revenue flag. The fleet is built: each depot's `depots` record, its size from its peak blocks, units such as `bus/1042` and their daily assignment to blocks ([the fleet](../specs/behaviors/non-revenue.md#the-fleet)). The realtime feeds name each vehicle by its unit: `vehicle.id` `bus/1042`, `label` `1042` ([fleet numbers](../specs/behaviors/non-revenue.md#fleet-numbers-in-the-realtime-feeds)). Deadhead paths and planned times are built for every depot: buses over the streets at the typical day's speeds (`null_island.deadheads`, `null-island streets --depot waypoint-garage`), trains over the alignments and leads (`null_island.tracks`), and rule M23 counts the longest. The owner decided the design's five questions on 2026-12-14 ([decisions](../specs/behaviors/non-revenue.md#decisions)): deadheads stay out of the public feed, and the request flag `non_revenue=1` adds them, and vehicles laid over at terminals, to VehiclePositions with no trip (built). The map reads it and draws them ghosted, in their mode's grey, unless the legend's **Deadheads** box is off (`deadheads=0` in the URL) ([the viewer](../specs/behaviors/non-revenue.md#the-viewer)). Say deadhead, pull-out, pull-in and non-revenue. A vehicle on a trip with nobody aboard is in service. The TODS 2.1.0 export is built, `/gtfs/tods.zip` and `null-island tods`: the planned day's deadheads, the depots, one run per block (`block-run/<block_id>`, not a crew schedule), the fleet and a week of vehicle assignments, as supplement files that only add to the schedule ([the operations feeds](../specs/behaviors/non-revenue.md#the-operations-feeds)). No operators, so no `employee_run_dates.txt`, and no TIDES.
- The downtown grid runs out to Radius Road on every 200 m line ([the grid to the ring](../specs/world/streets.md#the-grid-to-the-ring)), and five primary roads join the old square's edge to it ([roads out of downtown](../specs/world/streets.md#roads-out-of-downtown)). No bus route runs in the band yet but route 1 on the ring. Level crossings are mapped but not drawn, and nothing holds a bus at one yet. A garage's apron is a `parking` feature drawn with its mapped bays, not worked-out stall rows.
- Viewer performance is measured on two devices only, with the motion prototype ([performance target](../specs/screens/map-viewer.md#performance-target)).
