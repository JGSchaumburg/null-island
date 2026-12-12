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
| `world/` | Source | `map.geojson`, `alignments.geojson`, and the records under `transit/` and `service/` (see [world/format.md](world/format.md)) |
| `.gitsheets/` | Source | One config per sheet: root, path template, schema |
| `specs/` | Source | What should be true |
| `plans/` | Source | Work in flight |
| `docs/` | Source | Documentation and images. The sketch images are rendered from `world/` but committed as documentation. |
| `pyproject.toml`, `src/null_island/` | Source | The `null_island` Python package: the world reader and the world validator, and the build as later plans add it. It installs the `null-island` command. |
| `tests/` | Source | Tests for the package, run with pytest. They run offline and never change the committed world. |
| `tools/gtfs-validator/` | Source | The script that runs the pinned GTFS validator on a built zip ([feeds/gtfs-schedule.md](feeds/gtfs-schedule.md#validator-gate)). |
| `tools/sketch/` | Source, temporary | Sketch tooling that draws the images in `docs/images/` from the world. Replaced by the map viewer. |
| `dist/` | Generated | Build outputs. Ignored by git, never committed. |

Directories for build, service and viewer code are chosen by the plans that create them and recorded here when they land. Build code goes in the `null_island` package, and each build step is a subcommand of `null-island`, as `null-island validate` is.

## Source and generated

- Only files under `world/` and the sheet configs in `.gitsheets/` define the world. Everything a client can download is generated from them.
- Generated outputs are not committed, with one exception: documentation images in `docs/images/`, which are committed so the README renders on the forge. They must be reproducible by a documented command.
- The build is byte-deterministic: the same source and the same build code produce byte-identical outputs, including the GTFS zip.

## Technology

| Part | Choice | Why |
|---|---|---|
| Build and realtime service | Python 3.12 or later | The sketch tooling is Python with shapely. One language for build and service lets both share one schedule model. |
| World records | [gitsheets](https://github.com/JarvusInnovations/gitsheets): the `gitsheets` Python package for reading, validating and writing in tooling and the build; the `gitsheets` and `gitsheets-axi` command lines (`npx -y gitsheets`) for people and agents | Canonical, schema-checked records, one per file, in plain git. The Python package and the command line run the same engine and write the same bytes. The Python package version is pinned where tooling installs it. |
| GTFS Realtime encoding | The official `gtfs-realtime.proto`, compiled bindings | The feed must be what any client expects. |
| Map viewer | MapLibre GL JS in a static page, with a vehicle layer chosen by the [motion prototype](../plans/motion-prototype.md) (deck.gl is the candidate) | Vector rendering of our own data, no third-party basemap. |
| Schedule validation | MobilityData's canonical GTFS validator, pinned version | The common bar every consumer trusts. |
| CI | GitHub Actions | The repo lives on GitHub. |
| Container | One OCI image published to the GitHub Container Registry | Runs anywhere that runs containers. |

## Continuous integration

Every pull request and every push to `main` runs these checks. Any failure fails the run.

1. World GeoJSON files and records are in canonical form and records pass their schemas ([world/format.md](world/format.md)).
2. World files pass every rule in [world/validation.md](world/validation.md).
3. The build runs twice from a clean checkout and the outputs are byte-identical.
4. The GTFS Schedule zip passes the validator gate in [feeds/gtfs-schedule.md](feeds/gtfs-schedule.md). The validator report is kept as a run artifact.
5. Unit tests pass, including the vehicle state rules in [feeds/gtfs-realtime.md](feeds/gtfs-realtime.md) and the parameter rules in [api/endpoints.md](api/endpoints.md).
6. The container image builds, starts, and answers every endpoint in [api/endpoints.md](api/endpoints.md) with status 200 for a fixed `at`.
7. No generated file is committed outside `docs/images/`.
8. Every relative link in Markdown files resolves, and `specops dag` parses the plans.

On push to `main`, CI also publishes the container image tagged with the commit SHA and `main`.

## Container and hosting

The service must need nothing beyond a container runtime and plain HTTP:

- One image, one process, listening for plain HTTP on the port in the `PORT` environment variable, default `8080`. TLS is terminated outside it.
- No required environment variables, volumes, databases, queues or network calls. Everything it serves is in the image.
- Runs as a non-root user and works with a read-only root filesystem.
- `GET /healthz` answers 200 when the process can serve.
- Any number of replicas give identical answers to identical requests.
- Logs one line per request to standard output.

The maintainer runs the always-on instance in a Kubernetes cluster it operates. Nothing in this repo may depend on that cluster: no cluster-specific manifests, annotations, secrets or service names are required to run the image. Deployment manifests for a particular cluster live outside this repo.

## License

Apache License 2.0 for code and data. Jarvus Innovations maintains the project.

## Principles

**Inherited**
- [One source of truth](principles.md#one-source-of-truth): generated outputs are never committed and never patched; CI proves they regenerate.
- [Deterministic](principles.md#deterministic): byte-identical builds and stateless replicas.

## Open questions

1. Whether to also publish each `main` build's GTFS zip as a GitHub release asset, so a fixed version can be downloaded without the service.
2. The public hostname of the always-on instance.
3. Whether CI should also run the validator over a GTFS Realtime sample (MobilityData's realtime validator) or whether unit tests are enough at first.
