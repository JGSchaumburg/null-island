# Null Island

Null Island is a small made-up island city with its city hall at latitude 0, longitude 0. Its transit agency, **SimTA** (the Sim Transit Authority), runs a subway, a rail network and buses, and will publish real GTFS Schedule and GTFS Realtime feeds.

It exists so transit data tools can be built, tested and demonstrated against a system a person can fully understand: small enough to hold in your head, big enough to be a real feed.

**Try it:** [https://www.ridesimta.org](https://www.ridesimta.org) is a public instance that is always on. It tracks `main` closely but may lag a release.

- A weekday morning at 60 times speed: [https://www.ridesimta.org/?at=2027-03-01T08:00:00Z&speed=60](https://www.ridesimta.org/?at=2027-03-01T08:00:00Z&speed=60)
- GTFS Realtime vehicle positions: `https://www.ridesimta.org/gtfs-rt/vehicle-positions`
- GTFS Schedule: `https://www.ridesimta.org/gtfs/schedule.zip`

![The map viewer at 08:01 on a weekday: Null Island tilted, with the subway, rail and bus lines in their colours, stations, district names, downtown buildings, and 77 vehicles from the realtime feed. A legend on the left lists every line and route.](docs/images/viewer-island.png)

## Status

Early. The service builds the GTFS Schedule feed, serves GTFS Realtime computed from it, and draws it all in a map viewer. Its container image is built and published from every commit to `main` ([Run the image](#run-the-image)), and an always-on instance runs it at `https://www.ridesimta.org`. The seed world is in [`world/`](world/) and the design is written down as [specs](specs/README.md), with the work ahead in [plans](plans/README.md). Station, line and place names are provisional.

## The seed network

| Mode | Lines or routes | Stations or stops |
|---|---|---|
| Subway | 2 (Vermilion, Cerulean), crossing at City Hall | 14 stations |
| Rail | 2 (Headway Line, Epsilon Line) from a shared downtown terminal; the Epsilon Line crosses a 1 km bridge to Epsilon Isle | 9 stations |
| Bus | 11, including a ring route, shore routes, a downtown circulator, three routes across downtown and a shuttle on Epsilon Isle | 115 stops |

About 100 route km. Local time is UTC.

## Run the image

The service is published as a public container image, `ghcr.io/jarvusinnovations/null-island`, built from every commit to `main`. It needs no configuration: no environment variables, volumes or network access. It runs as a non-root user and works with a read-only root filesystem.

    docker run --rm -p 8080:8080 ghcr.io/jarvusinnovations/null-island:main

It takes a few seconds to build the schedule, then open:

- <http://127.0.0.1:8080/> for the map viewer, or <http://127.0.0.1:8080/p/baseline/> for the perfect schedule
- <http://127.0.0.1:8080/gtfs/schedule.zip> for the GTFS Schedule feed
- <http://127.0.0.1:8080/gtfs/tods.zip> for the operations export in [TODS](https://tods-transit.org/) 2.1.0: deadheads, depots, one run per block, the fleet and a week of vehicle assignments (add `?date=2027-03-01` for another week)
- <http://127.0.0.1:8080/gtfs-rt/vehicle-positions>, `/gtfs-rt/trip-updates` and `/gtfs-rt/alerts` for GTFS Realtime (add `?format=json` to read them)
- <http://127.0.0.1:8080/version> and <http://127.0.0.1:8080/healthz>

The full list, with the time and profile parameters, is in [specs/api/endpoints.md](specs/api/endpoints.md). The `main` tag moves with `main`; each commit is also tagged with its full SHA, which never moves. Set `PORT` to listen on another port inside the container.

## Principles

- **One world for everyone.** The island is a static map, designed and extended by pull request.
- **One source of truth.** The base map and the transit system are defined as data in this repo. Feeds and maps are generated from it, never edited by hand.
- **Deterministic.** The state of the system at any moment is a function of time, profile and seed, so any moment can be reproduced. Random draws are keyed by what they are about, never taken from a stream.
- **Perfect first.** The system starts out running exactly on schedule, the `baseline` profile. Disruptions are layered on as seeded factors, chosen by profile. A named profile changes only from a dated start forward, so past moments keep their bytes.
- **OpenStreetMap vocabulary.** Map features are tagged the way OSM tags them, so an OSM export is possible later. Nothing from here is ever uploaded to OpenStreetMap.
- **Display only.** The map shows the city. Nobody plays it.

The full statements are in [specs/principles.md](specs/principles.md).

## Editing the world

The world is in [`world/`](world/). The base map is [`world/map.geojson`](world/map.geojson) and the path of each line and route is [`world/alignments.geojson`](world/alignments.geojson). Everything else about the transit system is [gitsheets](https://github.com/JarvusInnovations/gitsheets) records, one small TOML file each, declared by the sheet configs in [`.gitsheets/`](.gitsheets/):

| What | Where |
|---|---|
| Stations, bus stops | `world/transit/stations/<id>.toml`, `world/transit/stops/bus-NNNN.toml` |
| Subway and rail lines, bus routes | `world/transit/lines/<id>.toml`, `world/transit/routes/bus-N.toml` |
| The stops of a line or route, in order | `world/transit/line-stations/<line>/<sequence>.toml`, `world/transit/route-stops/<route>/<sequence>.toml` |
| Service days, periods, mode speeds, headways | `world/service/services/`, `periods/`, `modes/`, `headways/<service>/<period>.toml` |

The layout is specified in [specs/world/format.md](specs/world/format.md). The commands below need Node.js for `npx`.

**Move a stop by hand.** Edit `lat` and `lon` in `world/transit/stops/bus-0042.toml`, then let gitsheets check it and put it in canonical form, and commit it as usual:

    npx -y gitsheets check stops world/transit/stops/bus-0042.toml --fix

**Change a headway through gitsheets.** This validates the record, writes it and commits it on your branch in one step. gitsheets writes the commit, not your files, so refresh them afterwards:

    npx -y gitsheets upsert headways '{"service":"weekday","period":"am-peak","bus":12}' --patch \
      --message "feat(world): run weekday peak buses every 12 minutes"
    git checkout HEAD -- world/

**Run the checks** before you push. The validator checks every rule in [specs/world/validation.md](specs/world/validation.md). It reads the working tree, so it sees uncommitted edits too. It prints one line per problem, with the rule code and the id or path, and exits 1 on any:

    python3 -m venv .venv
    .venv/bin/pip install -e '.[dev]'
    .venv/bin/null-island validate
    .venv/bin/pytest

CI runs these and the other checks in [specs/architecture.md](specs/architecture.md#continuous-integration) on every pull request ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

**Build the GTFS Schedule feed.** This checks the world first, then writes `dist/gtfs/schedule.zip`, the same bytes every time for the same world. `tools/gtfs-validator/run.sh` runs the pinned MobilityData validator on it (with Docker, or with the validator's jar and Java) and applies the gate: no errors except the one notice accepted by name in [`tools/gtfs-validator/allowed-notices.txt`](tools/gtfs-validator/allowed-notices.txt), because the island is at 0, 0 on purpose. The feed is generated output and is never committed. See [specs/feeds/gtfs-schedule.md](specs/feeds/gtfs-schedule.md).

    .venv/bin/null-island gtfs
    tools/gtfs-validator/run.sh

**Run the realtime service.** This checks the world, builds the schedule in memory (a few seconds), then serves GTFS Realtime computed from the schedule and the clock, with the schedule zip and the world files, on port 8080. Add `?at=2027-03-01T07:30:00Z` to see any moment, or `&from=<now>&speed=10` to run it ten times faster. The endpoints are in [specs/api/endpoints.md](specs/api/endpoints.md).

    .venv/bin/null-island serve
    curl 'http://127.0.0.1:8080/gtfs-rt/vehicle-positions?at=2027-03-01T07:30:00Z&format=json'

The feed has two named profiles. `baseline` runs exactly on schedule. `realistic`, the default, adds [dwell scatter](specs/behaviors/dwell-scatter.md): vehicles dwell a little longer or shorter at each stop and drift a little behind the timetable, and TripUpdates carry predictions. `realistic` starts on service date 2026-12-13, so every moment before that is the same as `baseline`. From service date 2026-12-14 it also has two [disruption records](specs/behaviors/disruption.md) under `world/disruptions/`: a slow zone for track work on the R1 Headway Line between Transfer Hill and Peak Hour in the weekday peaks, until 2027-02-01, with a service alert, and afternoon traffic on route 7 along West 4th Avenue on weekdays. From service date 2026-12-15 it has two cancellations, each with an alert: an operator shortage that cancels about one in ten route 3 trips leaving between 9:30 and 15:30 on weekdays, and the closure of Bridgehead station on the R2 Epsilon Line from 15 to 18 December, when trains pass it without stopping. A cancelled trip is `CANCELED` in TripUpdates and its bus is not in VehiclePositions, and a skipped stop is `SKIPPED`. From 16 to 22 December route 7 runs a detour with an alert: water main work closes East 4th Avenue near Origin, and buses run along South 2nd Street, East 6th Avenue and North 2nd Street, without stopping at Origin Terminal Station or East 4th Avenue at Origin, about 2 minutes later. TripUpdates then carries the detour as GTFS Realtime trip modifications: a `TripModifications` entity, a `Shape` entity with the new path, and two updates per detoured trip, one by `modified_trip` and one on the trip's own id with the stops not served `SKIPPED`. From 4 to 8 January route 7 runs a second detour: sewer repair closes West 4th Avenue at Equator Street, buses run along West 5th Avenue, and instead of West Equator Station they stop at a temporary stop on the corner of West 5th Avenue and Equator Street. The temporary stop is a realtime `Stop` entity in TripUpdates, named by the detour's `TripModifications` and predicted in each `modified_trip` update. It is not in the schedule, and the alert names it for riders whose app reads only the schedule. `TripModifications`, `Shape` and `Stop` are experimental in GTFS Realtime, and the feed carries them on purpose so tools can be built against them. If you need on-schedule output, name `baseline`: add `profile=baseline`, or put `/p/baseline` in front of the path. Response headers say which profile and seed answered, and `/version` lists each named profile's dated entries.

**See the streets.** The build cuts the roads of the base map into segments and intersections, with ids made from road slugs, and matches every bus route and detour path to them ([specs/world/streets.md](specs/world/streets.md)). `null-island streets --route bus-7` prints the counts and route 7's 33 segments and 32 crossings. The service serves the model at `/world/streets.geojson`. It is the base for traffic on bus routes, whose design is accepted and being built in steps ([specs/behaviors/traffic.md](specs/behaviors/traffic.md)). `null-island traffic --route bus-7 --period pm-peak` prints the speed and the wait in force on each block and corner of a route, with the record that set each. Today every street is at 20 km/h with no signals, so nothing in the feeds changes yet.

    .venv/bin/null-island streets --route bus-7

**Open the map viewer.** Fetch the viewer's pinned third-party files once (MapLibre, deck.gl, protobuf.js, fflate, the official `gtfs-realtime.proto` and label glyphs, about 2.5 MB, each checked against its SHA-384 hash into `dist/viewer/vendor/`), then serve and open <http://127.0.0.1:8080/>:

    .venv/bin/null-island viewer-assets
    .venv/bin/null-island serve

It reads the same public endpoints as any client and draws every vehicle in VehiclePositions, moving along its trip's shape one feed update behind. **Time** picks a date, a time of day and a speed (try a weekday at 08:00, 60x); the choice goes in the URL, so `/?at=2027-03-01T08:00:00Z&speed=60` can be shared. The buttons under the clock pause and resume, step back or forward one update at a time (a minute at 60x), and copy a link to the paused moment; Space, comma and full stop do the same. Hover or tap a vehicle or station for what it is. Vehicles not in service, on their way to or from a depot or laid over at a terminal, are drawn grey and faint. The **Deadheads** box in the legend hides them, and `deadheads=0` in the URL keeps them hidden. Try `/?at=2027-03-01T04:50:00Z&speed=60` to watch the first buses and trains leave their depots before service starts. `/p/<profile>/` shows a profile. Null Island City Hall, a courtyard block with a clock tower beside Jarvus Square, is the base map's first building. The grey boxes around it are provisional, generated until the base map has the rest. It is display only: nothing in it changes the world. See [specs/screens/map-viewer.md](specs/screens/map-viewer.md).

![Downtown in the map viewer at 08:02 on a weekday: Null Island City Hall with its courtyard and clock tower, Jarvus Square beyond it, and grey provisional buildings on the street grid](docs/images/viewer-downtown.png)

The headless check of the viewer needs the `browser` extra and Playwright's Chromium: `.venv/bin/pip install -e '.[dev,browser]'`, `.venv/bin/python -m playwright install chromium`, then `.venv/bin/pytest tests/test_viewer_browser.py --viewer`. `tools/viewer/screenshots.py` redraws the two viewer images.

If you moved something on the map, redraw the images and commit them. That needs the `render` extra: `.venv/bin/pip install -e '.[render]'`, then `.venv/bin/python tools/sketch/render.py`. See [tools/sketch](tools/sketch/README.md).

## Adding a factor

A factor is one kind of disruption layered on the perfect schedule, such as dwell scatter. A slow zone, a congested corridor, cancelled trips, a closed stop, a detour or a rider alert is a small record under `world/disruptions/` rather than new code ([disruption framework](specs/behaviors/disruption.md)). You can design either without writing code. You bring the transit knowledge. Claude Code does the engineering, guided by the [null-island-factors skill](.agents/skills/null-island-factors/SKILL.md) in this repo.

You need:

- git
- Python 3.12 or later. On Debian or Ubuntu, also the `python3-venv` package.
- [Claude Code](https://claude.com/claude-code)
- macOS or Linux. On Windows, use WSL.

You do not need Node.js to run the service. Claude Code may ask for it to check the plans. Java or Docker is needed only for the GTFS Schedule validator, which matters when the world changes, not for a factor. CI runs it either way.

Get the repo running once:

    git clone https://github.com/JarvusInnovations/null-island.git
    cd null-island
    python3 -m venv .venv
    .venv/bin/pip install -e '.[dev]'
    .venv/bin/null-island viewer-assets
    .venv/bin/null-island serve

Open <http://127.0.0.1:8080/p/realistic/?at=2027-03-01T07:45:00Z&speed=60> to watch a weekday morning peak under `realistic` at 60 times speed. Put `baseline` in place of `realistic` to see the perfect schedule. Stop the service with Ctrl-C.

Then open Claude Code in the `null-island` folder and say what you want, in your own words. For example: "I want to add signal delays on the rail lines", or "buses should bunch on the shore routes in the afternoon peak". It asks what happens on the street, how often and how bad, and what the feeds should say, before it builds anything. It shows you a table of lateness by mode, with and without your factor, and viewer addresses to compare, and asks whether it looks like real service. When you agree, it opens a pull request for a maintainer to review. It never merges.

## How this repo works

This project is spec-driven. `specs/` says what should be true, and `plans/` tracks work in flight. The `specops` skill in `.agents/skills/specops` carries the method.

## License

Apache License 2.0. See [LICENSE](LICENSE).

A project of [Jarvus Innovations](https://jarv.us).
