---
status: done
depends: []
specs:
  - specs/world/format.md
  - specs/world/base-map.md
  - specs/world/transit-network.md
  - specs/world/service.md
  - specs/world/validation.md
  - specs/architecture.md
pr: 2
---

# Plan: Seed world and its validator

## Scope

In:

- The seed world, converted from the chosen compact grid sketch: the base map in `world/map.geojson`, the line and route alignments in `world/alignments.geojson`, and the transit network as gitsheets records under `world/transit/`, ids kept from the sketch.
- The ten sheet configs in `.gitsheets/`, including the four service sheets, and a first provisional service definition as records under `world/service/`.
- The sketch tooling in `tools/sketch/` that reads the world, checks it (`verify.py`) and draws its images (`render.py`).
- The sketch map images in `docs/images/` for the README and specs.
- The world validator: every rule in [validation.md](../specs/world/validation.md), with stable rule codes, a report naming each failing feature or record, and a non-zero exit on failure.

Out:

- Trips, stop times and blocks built from the service records: [`gtfs-schedule`](gtfs-schedule.md).
- Buildings: [`map-viewer`](map-viewer.md).
- Running the validator in CI: [`continuous-integration`](continuous-integration.md).

## Implements

- `specs/world/format.md`: canonical GeoJSON, records and how they are written, ids, coordinates, the distance rule.
- `specs/world/base-map.md`: the seed base map and its tags.
- `specs/world/transit-network.md`: the transit sheets, the alignments, the seed stations, stops, lines and routes.
- `specs/world/service.md`: the service sheets and the seed service records.
- `specs/world/validation.md`: rules F1 to F7, R1 to R5, M1 to M6, N1 to N11, S1 to S5.

## Approach

1. Done in the first pull request: adapt the sketch generator to write the world through a small canonical writer (`tools/sketch/world_io.py`), split by kind. Check that converting the original sketch file gives the same bytes as regenerating.
2. Done in the first pull request: trim the sketch tooling to the chosen layout and remove anything machine-specific.
3. Done in the first pull request: move the transit network into gitsheets. Declare the ten sheets, write every transit and service record in one gitsheets transaction from the Python binding, move the alignments to `world/alignments.geojson`, and remove `world/transit.geojson` and the generator. Point `verify.py` and the image renderer at the new layout through one reader (`tools/sketch/world.py`).
4. Next: write the validator as a module of the build with one function per rule code, reading the world through one shared reader. Reuse the checks from `verify.py`, then retire `verify.py`.
5. Fix any seed data the full rule set rejects, keeping ids.

## Validation

- [x] `world/map.geojson` and `world/alignments.geojson` are canonical: reading and rewriting them gives the same bytes.
- [x] Converting the original sketch gave the first world files byte for byte (202 features, same ids).
- [x] Every record passes `gitsheets check` for its sheet (301 record files), and reading every record and offering it back through gitsheets changes nothing.
- [x] `tools/sketch/verify.py` passes on the gitsheets layout: City Hall at 0, 0; 14 subway stations, 9 rail stations, 99 bus stops; every stop on land and on its alignment in order; alignments on land except the bridge; unique ids; every referenced id exists; route km 90.0, as before the move.
- [x] `tools/sketch/render.py` draws the sketch images from the gitsheets layout byte for byte the same as before.
- [x] The validator implements every rule code F1 to F7, R1 to R5, M1 to M6, N1 to N11 and S1 to S5, each with a failing test fixture.
- [x] The validator passes on the seed world.
- [x] `verify.py` is retired or reduced to the image check.

## Risks / unknowns

- **Sliver gaps.** Rounding to 5 decimals leaves about 41 m² of gaps between districts on the main island. Rule M3 allows 100 m²; if a later edit grows the gaps, fix the data rather than the tolerance.
- **No generator.** The seed generator was removed when the transit network moved into records. Large layout changes (respacing every bus stop) are now edits to records, or a one-off script whose output is written through gitsheets.
- **Grid street ids.** Grid streets have ids like `road/grid-x+3`. The `+` is allowed by the id rule but is unusual.
- **Whole-number coordinates.** The Python binding writes a float `0.0` where the gitsheets command line writes `0` and calls `0.0` not canonical. Tooling that writes records passes whole coordinates as integers ([format.md](../specs/world/format.md#records)).

## Notes

- The move to gitsheets kept every world id except the bus lines, which became bus routes: `line/bus-7` is now `route/bus-7`. Nothing had been published, so no consumer saw the old ids.
- 2026-12-12, what was built in the second pull request: the `null_island` package (`src/null_island/`, `pyproject.toml`) with one reader (`null_island.world`), the validator (`null_island.validate`, one function per rule code, 34 rules) and the `null-island validate` command. The canonical GeoJSON writer moved into the package as `null_island.geojson`. `render.py` reads through the package; `verify.py`, `world.py`, `world_io.py` and `tools/sketch/requirements.txt` are gone. 48 pytest tests, 46 of them one break per rule. The seed passes as committed: no data fixes. `gitsheets check` passes on all 301 record files. The images render byte for byte the same.
- Spec changes, made first: the package, command and `tests/` in [architecture.md](../specs/architecture.md#repo-layout); how the validator runs and reports, and what R1 means, in [validation.md](../specs/world/validation.md); F4 no longer applies to alignment features, which carry only an id; M4 allows 2 m off land, because seven seed districts reach up to 0.7 m past the coast from rounding; the GeoJSON writer no longer rounds ([format.md](../specs/world/format.md#canonical-geojson-form)).
- Deviation: `specs/architecture.md` is added to this plan's `specs:` because it now names the package and command.
- Deviation: the seed-only checks in `verify.py` are not ported. The seed counts are reported, never failed, as validation.md says. The image-open check and "rail lines share a terminal" are seed facts, not rules. The first and last departure report belongs to the schedule build.
- The validator reads the working tree, not a commit, so tests run on a plain copy of `world/` and `.gitsheets/` with no git repository.
- No JSON report: the spec does not ask for one.

## Follow-ups

- Deferred to [`continuous-integration`](continuous-integration.md): run `null-island validate` and `pytest` in the world job, installed with `pip install -e '.[dev]'`.
