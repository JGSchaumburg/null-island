# Architecture

## Overview

Three parts, one direction of flow:

1. **Source.** The world in `world/`: the base map and the line alignments as GeoJSON, the transit network and the service definition as gitsheets records, declared by the sheet configs in `.gitsheets/`. People edit these by pull request.
2. **Build.** A deterministic build reads the source, validates it, and writes the generated outputs: the GTFS Schedule zip, the vehicle schedule model the realtime service reads, and the base map data the viewer reads.
3. **Serve.** A small stateless HTTP service, shipped as one container image, serves the generated outputs, computes GTFS Realtime feeds per request, and serves the map viewer page.

Nothing flows back. No running component writes to the source or keeps state between requests.

## Repo layout

| Path | Kind | Contents |
|---|---|---|
| `world/` | Source | `map.geojson`, `alignments.geojson`, and the records under `transit/`, `service/`, `traffic/` and `disruptions/` (see [world/format.md](world/format.md)) |
| `.gitsheets/` | Source | One config per sheet: root, path template, schema |
| `specs/` | Source | What should be true |
| `plans/` | Source | Work in flight |
| `.claude/CLAUDE.md` | Source | The instructions a coding agent loads first: what the project is, its commands, the rules that must not be broken, and which skill to use when. The only such file; there is none at the repo root. |
| `.agents/skills/`, `.claude/skills/` | Source | The agent skills: `specops` and `gitsheets`, installed and pinned in `skills-lock.json`, and `null-island-factors`, written here. Each is linked into `.claude/skills/`. |
| `docs/` | Source | Documentation and images. The sketch images are rendered from `world/` but committed as documentation. |
| `pyproject.toml`, `src/null_island/` | Source | The `null_island` Python package: the world reader and the world validator, and the build as later plans add it. It installs the `null-island` command. |
| `tests/` | Source | Tests for the package, run with pytest. They run offline and never change the committed world. |
| `tools/gtfs-validator/` | Source | The script that runs the pinned GTFS validator on a built zip, the gate it applies to the report, and the allowlist of accepted notice codes, `allowed-notices.txt` ([feeds/gtfs-schedule.md](feeds/gtfs-schedule.md#validator-gate)). |
| `tools/check_links.py` | Source | Checks that every relative link in the repo's Markdown files resolves. |
| `tools/factor_stats.py` | Source | Prints a full service day's lateness by mode under a profile, against another, from the same actual timeline the realtime feeds report. For reviewing a disruption factor. |
| `.github/workflows/` | Source | The CI workflow, `ci.yml` ([Continuous integration](#continuous-integration)). |
| `src/null_island/realtime.py`, `src/null_island/service.py` | Source | The realtime state and its three feeds, a pure function of the schedule model, `t`, the profile and the seed; and the HTTP service over it, run by `null-island serve`. |
| `src/null_island/disruptions.py`, `src/null_island/running_time.py`, `src/null_island/dwell_scatter.py` | Source | The disruption framework: records, effective windows, composition and alerts ([disruption](behaviors/disruption.md)), and the running-time delay and dwell scatter factors. |
| `src/null_island/streets.py` | Source | The street model: segments and intersections derived from the base map's roads, and every bus pattern and detour path matched to them ([streets](world/streets.md)). |
| `src/null_island/traffic.py` | Source | The typical day of traffic and the `slowdowns` and `waits` records resolved by the cascade for a segment or intersection, a period and a service date ([traffic](behaviors/traffic.md#the-typical-day)). |
| `src/null_island/fleet.py` | Source | The fleet: each depot's size from its peak blocks, its numbered units and their daily keyed assignment to blocks ([the fleet](behaviors/non-revenue.md#the-fleet)). |
| `src/null_island/tracks.py` | Source | Rail and subway deadheads: each mode's track graph of alignments and yard leads, and each yard's shortest paths and planned running times to the terminals of its lines ([the vehicle day](behaviors/non-revenue.md#the-vehicle-day)). |
| `src/null_island/deadheads.py` | Source | Bus deadheads: the shortest path over the street model from each bus depot's gates to every terminal it serves and back, and their planned running times from the typical day ([the vehicle day](behaviors/non-revenue.md#the-vehicle-day)). |
| `src/null_island/tods.py` | Source | The TODS 2.1.0 export: the planned vehicle day, the depots and the fleet as supplement files, runs, vehicles and vehicle assignments, and the standard's rules for applying supplements to the schedule ([the operations feeds](behaviors/non-revenue.md#the-operations-feeds)). |
| `src/null_island/vehicle_day.py` | Source | The vehicle day: each block's deadheads around and between its trips, the gap rules, the factors a deadhead takes and its position at any moment ([the day as it runs](behaviors/non-revenue.md#the-day-as-it-runs)). |
| `src/null_island/profiles.py`, `src/null_island/keyed_random.py` | Source | Profile strings: grammar, canonical form and the registry of factors ([determinism](behaviors/determinism.md#profiles)); and the reference for keyed random draws ([determinism](behaviors/determinism.md#randomness-is-keyed-never-sequential)). |
| `src/null_island/viewer/` | Source | The map viewer: the page, its script and style sheet, the manifest of pinned third-party files, the provisional buildings generator, and the routes the service adds for them ([map-viewer.md](screens/map-viewer.md#assets)). Installed with the package. |
| `Dockerfile`, `.dockerignore` | Source | The service image ([Container and hosting](#container-and-hosting)). The build context holds only what the image needs: the package, the world and the sheet configs. |
| `tools/image/` | Source | `check.py` calls every endpoint of a running service and checks status, content type, the viewer's pinned files and the pinned `baseline` digest. CI runs it against the image ([check 6](#continuous-integration)). Standard library only, so it also runs inside the image. |
| `tools/viewer/` | Source | `screenshots.py` draws the map viewer images in `docs/images/` from the running service. |
| `tools/world/` | Source | `city_hall.py`, `stadium.py` and `depots.py` write Null Island City Hall, Nil-Nil Stadium and the depots into `world/map.geojson`. A test checks that each reproduces its committed features. |
| `tools/sketch/` | Source, temporary | Sketch tooling that draws the images in `docs/images/` from the world. Replaced by the map viewer. |
| `prototypes/` | Source, temporary | Throwaway pages that answer one question with a measurement. `prototypes/motion/` is the [motion prototype](../plans/motion-prototype.md). Never served by the service or shipped. |
| `dist/` | Generated | Build outputs. Ignored by git, never committed. `dist/viewer/vendor/` holds the viewer's third-party files, downloaded and checked by `null-island viewer-assets`. |

Directories for build, service and viewer code are chosen by the plans that create them and recorded here when they land. Build code goes in the `null_island` package, and each build step is a subcommand of `null-island`, as `null-island validate` is.

The service runs the build in memory when it starts: it reads the world, validates it, builds the schedule model and the GTFS zip, and serves those. It writes nothing to disk, and the zip it serves is byte for byte the one `null-island gtfs` writes. Startup takes a few seconds; nothing else is needed but the repo.

## Source and generated

- Only files under `world/` and the sheet configs in `.gitsheets/` define the world. Everything a client can download is generated from them.
- Generated outputs are not committed, with one exception: documentation images in `docs/images/`, which are committed so the README renders on the forge. They must be reproducible by a documented command.
- The build is byte-deterministic: the same source and the same build code produce byte-identical outputs, including the GTFS zip.

## Technology

| Part | Choice | Why |
|---|---|---|
| Build and realtime service | Python 3.12 or later | The sketch tooling is Python with shapely. One language for build and service lets both share one schedule model. |
| World records | [gitsheets](https://github.com/JarvusInnovations/gitsheets): the `gitsheets` Python package for reading, validating and writing in tooling and the build; the `gitsheets` and `gitsheets-axi` command lines (`npx -y gitsheets`) for people and agents | Canonical, schema-checked records, one per file, in plain git. The Python package and the command line run the same engine and write the same bytes. The Python package version is pinned where tooling installs it. |
| GTFS Realtime encoding | The official `gtfs-realtime.proto`, compiled bindings: MobilityData's `gtfs-realtime-bindings` Python package, pinned | The feed must be what any client expects. |
| HTTP service | Starlette on uvicorn, pinned | A small, well-known ASGI stack with a test client, and nothing the service does not use. |
| Map viewer | MapLibre GL JS in a static page, with vehicles in a deck.gl `IconLayer` interleaved in the map ([map-viewer.md](screens/map-viewer.md#vehicle-layer)); protobuf.js to decode the feed and fflate to unzip the schedule. Plain scripts, no build step: every third-party file is pinned by version and hash, fetched by `null-island viewer-assets` and served by the service. | Vector rendering of our own data, no third-party basemap. The [motion prototype](../plans/motion-prototype.md) chose the vehicle layer. Fetching pinned files keeps megabytes of other projects' code out of the repo without adding a JavaScript toolchain. |
| Schedule validation | MobilityData's canonical GTFS validator, pinned version | The common bar every consumer trusts. |
| CI | GitHub Actions | The repo lives on GitHub. |
| Container | One OCI image published to the GitHub Container Registry | Runs anywhere that runs containers. |

## Continuous integration

Every pull request and every push to `main` runs these checks. Any failure fails the run.

1. World GeoJSON files and records are in canonical form and records pass their schemas ([world/format.md](world/format.md)). `null-island validate` checks this (rules F1, R2 and R3), and `gitsheets check` checks every record file again with the gitsheets command line, at the version released with the pinned Python package.
2. World files pass every rule in [world/validation.md](world/validation.md): `null-island validate`.
3. The build runs twice, once in the checkout and once in a clean export of the same commit at another path, and the two zips are byte-identical. So does the TODS export, `null-island tods`, for its default start date.
4. The GTFS Schedule zip passes the validator gate in [feeds/gtfs-schedule.md](feeds/gtfs-schedule.md#validator-gate): the pinned validator runs from its release jar, checked against its SHA-256, and the gate allows only the notice codes in `tools/gtfs-validator/allowed-notices.txt`. So does the schedule with the TODS supplements applied by the standard's rules (`null-island tods --applied`, [the operations feeds](behaviors/non-revenue.md#the-operations-feeds)). The zips and the validator's JSON and HTML reports are kept as run artifacts.
5. Unit tests pass on the oldest and the newest Python version the package supports, including the vehicle state rules in [feeds/gtfs-realtime.md](feeds/gtfs-realtime.md) and the parameter rules in [api/endpoints.md](api/endpoints.md).
6. The container image builds from the repo's `Dockerfile` and runs the way [Container and hosting](#container-and-hosting) says it must, checked in two runs of the built image:
   - **As documented.** `docker run --read-only -p 8080:8080 <image>`: read-only root filesystem, no environment variables, no volume, no tmpfs, a port mapping only. From the runner, every endpoint in [api/endpoints.md](api/endpoints.md) answers status 200 with its content type for a fixed `at`: the three feeds, also as JSON and with `from` and `speed`; `/p/baseline/` and `/p/realistic/` in front of each profiled path; `/gtfs/schedule.zip`, `/gtfs/tods.zip` for a fixed `date`, `/world/map.geojson`, `/world/alignments.geojson`, `/world/streets.geojson`; `/version`; `/healthz`; the viewer page at `/` and under the prefix; `/viewer/viewer.js`, `/viewer/viewer.css`, `/viewer/buildings.geojson`; and every file in the viewer's manifest under `/viewer/vendor/`. The page references each of its own files with a `?v=` version, and a versioned file carries `immutable`. The `baseline` VehiclePositions bytes match the pinned digest of check 10. The process runs as a user other than root, the image's configured user is not root, and the log has no line about missing viewer files.
   - **With no network.** The same image with `--network none` and `PORT` set to another port, read-only, checked by the same script from a second container that shares only the first one's loopback interface. The service answers everything above on that port, so it needs no network at run time and honors `PORT`.
7. No generated file is committed outside `docs/images/`: nothing tracked under `dist/` or `build/`, no Python caches or package metadata. Running the build and the tests leaves the checkout unchanged.
8. Every relative link in Markdown files resolves, to a file and to a heading when it names one, outside the vendored skills (those `skills-lock.json` pins); the skills written here, `.claude/CLAUDE.md` and `AGENTS.md` are checked. And `specops next` and `specops dag` parse the plans.
9. The map viewer loads in headless Chromium from the real service with its pinned files, with no console errors and no request to another host; it draws as many vehicles as the feed has at a fixed weekday 08:00, moves them between updates when the clock runs faster, and draws none at 03:00. Playwright and its Chromium are pinned, and the check is its own job, run as parallel parts that each take a fixed share of the tests, so each part stays well inside its time limit as the tests grow. Every run prints the slowest tests, and the publish job waits for every part.
10. History is frozen ([determinism](behaviors/determinism.md#history-is-frozen)): fixed moments under every named profile, frozen and forecast pins, give their committed digests (part of the unit tests), and the service smoke test fetches `realistic` and `baseline` at a fixed moment after `realistic` starts, checks they differ, and checks the `baseline` bytes against a pinned digest.

The checks run as separate jobs in one workflow, `.github/workflows/ci.yml`, so a pull request shows every failure at once. The workflow follows these rules:

- Only GitHub-hosted runners. No secrets beyond the automatic `GITHUB_TOKEN`, which only the publish job uses to write.
- Read-only permissions (`contents: read`) by default. A job that needs more grants it to itself only.
- Every third-party action is pinned to a full commit SHA, with its version in a comment. Tool versions are pinned too.
- A new push to a pull request cancels the run still going for it.

On push to `main`, CI also publishes the container image, in its own job that runs only then and only after every check has passed. It pushes the image that check 6 built and tested, unchanged, not a rebuild. It is the only job with `packages: write`. Pull requests build and test the image but never push it.

## Container and hosting

The service must need nothing beyond a container runtime and plain HTTP:

- One image, one process, listening for plain HTTP on the port in the `PORT` environment variable, default `8080`. TLS is terminated outside it. Outside a container, `null-island serve` listens on `127.0.0.1` unless `--host` says otherwise; the image passes `--host 0.0.0.0`.
- No required environment variables, volumes, databases, queues or network calls. Everything it serves is in the image: the image build runs `null-island viewer-assets`, so the viewer's pinned third-party files are fetched once, when the image is built, and never at run time.
- Runs as a non-root user and works with a read-only root filesystem, with no tmpfs and no volume. Nothing is written at run time: the service builds the schedule and the GTFS zip in memory, the viewer's files are in the image, and Python's bytecode is compiled when the image is built.
- `GET /healthz` answers 200 when the process can serve.
- Any number of replicas give identical answers to identical requests.
- Logs one line per request to standard output.

The image is published to the GitHub Container Registry as `ghcr.io/jarvusinnovations/null-island`, public, for `linux/amd64`, with two tags:

- the full 40-character commit SHA of the `main` commit it was built from, which never moves;
- `main`, which moves to the newest published `main` commit.

The image's base is pinned by digest. It carries the OCI labels `org.opencontainers.image.source` (this repo), `licenses` (`Apache-2.0`), `revision` (the commit SHA) and `description`. It has no `HEALTHCHECK`: whatever runs it probes `/healthz`.

The maintainer runs the always-on instance in a Kubernetes cluster it operates. Nothing in this repo may depend on that cluster: no cluster-specific manifests, annotations, secrets or service names are required to run the image. Deployment manifests for a particular cluster live outside this repo.

The always-on instance is public at `https://www.ridesimta.org`. It runs a recent `main` image, so it tracks `main` closely but may lag a release.

## License

Apache License 2.0 for code and data. Jarvus Innovations maintains the project.

## Principles

**Inherited**
- [One source of truth](principles.md#one-source-of-truth): generated outputs are never committed and never patched; CI proves they regenerate.
- [Deterministic](principles.md#deterministic): byte-identical builds and stateless replicas.

## Open questions

1. Whether to also publish each `main` build's GTFS zip as a GitHub release asset, so a fixed version can be downloaded without the service.
2. Resolved: the always-on instance is public at `https://www.ridesimta.org` ([container and hosting](#container-and-hosting)).
3. Whether CI should also run the validator over a GTFS Realtime sample (MobilityData's realtime validator) or whether unit tests are enough at first.
