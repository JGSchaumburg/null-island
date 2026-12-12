---
status: done
depends: [gtfs-schedule]
specs:
  - specs/architecture.md
  - specs/feeds/gtfs-schedule.md
pr: 4
---

# Plan: Continuous integration

## Scope

In:

- A GitHub Actions workflow that runs every check in [architecture.md](../specs/architecture.md#continuous-integration) on pull requests and pushes to `main`.
- The validator report and the built zip kept as run artifacts.

Out:

- Publishing the container image on `main`: [`always-on-deployment`](always-on-deployment.md).
- Checks for the realtime service and viewer that do not exist yet. Each later plan adds its own checks to the workflow.

## Implements

- `specs/architecture.md`: continuous integration checks 1 to 4, 7 and 8, and check 5 for the code that exists when this plan runs.
- `specs/feeds/gtfs-schedule.md`: the validator gate with its allowlist, and [Points near 0, 0](../specs/feeds/gtfs-schedule.md#points-near-0-0).

## Approach

1. One workflow, `.github/workflows/ci.yml`, one job per check group: world (validate and pytest, on Python 3.12 and the newest supported), records (`gitsheets check` on every record), GTFS (build twice and compare, then the validator gate), docs (links, `specops next` and `dag`, no generated files).
2. The world job installs the package with `pip install -e '.[dev]'` and runs `null-island validate` and `pytest` (deferred from [`seed-world`](seed-world.md)).
3. Pin every action and tool version.
4. The GTFS job builds with `null-island gtfs` and runs `tools/gtfs-validator/run.sh` with the release jar on a pinned Java, which holds the pinned version and the jar's SHA-256. Its exit code is the gate (deferred from [`gtfs-schedule`](gtfs-schedule.md)). Open question 1 is settled: `point_near_origin` is allowed by name. The validator cannot switch a rule off, so `tools/gtfs-validator/gate.py` (standard library only) reads the JSON report, ignores the codes in `tools/gtfs-validator/allowed-notices.txt`, prints a summary by severity and code, and exits 1 on any other ERROR or on a system error.
5. The docs job runs `tools/check_links.py` (standard library only), `specops next` and `specops dag`, and fails if a generated file is tracked.
6. Fail on the first error in each job but run all jobs, so one pull request shows every failure at once.

## Validation

- [x] A pull request that breaks canonical form, in a GeoJSON file or a record, fails the world job.
- [x] A pull request with a record that fails its sheet's schema fails the world job with rule R3 and the record path.
- [x] A pull request that moves a bus stop into the sea fails with rule N1 and the stop id.
- [x] A pull request that commits a file under `dist/` fails.
- [x] A clean pull request passes every job.
- [x] The world job runs `null-island validate` and `pytest` (deferred from [`seed-world`](seed-world.md)).
- [x] The validator report is downloadable from the run.
- [x] The GTFS validator job runs `tools/gtfs-validator/run.sh` on the built zip and fails on any ERROR the spec does not allow (deferred from [`gtfs-schedule`](gtfs-schedule.md)).
- [x] Unit tests of the gate script cover a clean report, only allowlisted errors, one other error, and warnings only.
- [x] A broken relative link in a Markdown file fails the docs job.
- [x] Every third-party action is pinned to a full commit SHA, and every workflow starts with `permissions: contents: read`.

## Risks / unknowns

- **Validator runtime.** The canonical validator needs Java; cache it so runs stay fast.

## Notes

- **The workflow.** `.github/workflows/ci.yml`, five jobs in parallel: `World and tests` on Python 3.12 and 3.15 (`null-island validate`, `pytest`, checkout unchanged afterwards), `Records` (`gitsheets check` on all 301 record files, gitsheets CLI 2.15.0), `GTFS Schedule` (build in the checkout and again from `git archive HEAD` at another path, `cmp`, then validator 9.0.1 and the gate; zip and reports uploaded as the `gtfs-schedule` artifact, 30 days), `Docs, plans and generated files` (`tools/check_links.py`, `specops next` and `dag`, no tracked `dist/`, `build/`, caches, egg-info or zips). Green run on the last implementation commit: 19 to 34 s per job, about 35 s wall time, with warm caches (pip, the npm cache, the validator jar).
- **Pins.** actions/checkout v7.0.1, actions/setup-python v7.1.0, actions/setup-node v7.2.0, actions/setup-java v6.3.0 (Temurin 21), actions/cache v6.1.0, actions/upload-artifact v7.0.2, each by commit SHA. Node 22 for gitsheets and specops. The gitsheets CLI is 2.15.0 because it was released with the Python package the repo pins, gitsheets 0.9.0 (same day); nothing in the repo pinned an npm version before. Validator 9.0.1 from its release jar, checked against the release asset's SHA-256 (now `JAR_SHA256` in `run.sh`); the jar is simpler to pin by digest than the image by tag.
- **The validator cannot disable a rule.** Checked in its 9.0.1 source and the newest `master`: no command line option (`cli/.../Arguments.java`), no config file, environment variable or system property; every `@GtfsValidator` class on the class path is loaded (`ClassGraphDiscovery.discoverValidators`, called from `ValidationRunner` with the default package), and the generated coordinate validators raise `point_near_origin` whenever `S2Earth.isNearOrigin` (1 degree on both axes) holds, with severity fixed at ERROR. Open upstream requests: MobilityData/gtfs-validator #215, #1441, #1564. So the gate is ours: `tools/gtfs-validator/gate.py` with `allowed-notices.txt`. The decision is in the spec ([Points near 0, 0](../specs/feeds/gtfs-schedule.md#points-near-0-0)) and in [principles](../specs/principles.md#purpose).
- **The gate also fails** on a system error from the validator and on a report from another validator version, and `run.sh` clears old reports first, so a crashed run cannot pass on a stale report.
- **Break tests**, each a throwaway draft pull request against this branch (#5 to #11 and #13), closed with its branch deleted after the run:
  - bus-0042 moved to 0.09, 0.09: both world jobs fail with `N1 stop/bus-0042: at lat 0.09, lon 0.09 is not on land` (and two N4 lines); the GTFS job fails too, because the build refuses a failing world. Records and docs pass.
  - a `shelter` field added to bus-0042: world jobs fail with `R3 world/transit/stops/bus-0042.toml: ... ('shelter' was unexpected)`; the records job fails with gitsheets' schema error; GTFS fails as above.
  - city-hall's keys out of order: world jobs fail with `R2 world/transit/stations/city-hall.toml: is not canonical`; the records job fails on the same file.
  - city-hall's `lat = 0` written `lat = 0.0`: only the records job fails (`... is not in canonical form`). `null-island validate` passes it: the Python binding reads `0.0` as a float and writes it back the same, so R2 does not see what the CLI rejects. This is why the records job exists.
  - a space added on line 2 of `world/map.geojson`: world jobs fail with `F1 world/map.geojson: is not in canonical form, first difference at line 2`.
  - `dist/gtfs/stray.txt` force-added: the docs job fails, naming the file.
  - a README link to `specs/NO-SUCH-FILE.md`: the docs job fails with `README.md:11: specs/NO-SUCH-FILE.md: no such file`.
  - a second validator error, by rewriting `agency_timezone` to `Mars/Olympus_Mons` in the built zip in a throwaway workflow step: the GTFS job fails with `gate: FAIL, ERROR notices not in the allowlist: invalid_timezone`, while `point_near_origin` 300 shows as allowed.
- **Gotcha.** The gitsheets command line reads every `GITSHEETS_*` environment variable as an option. A workflow variable named `GITSHEETS_NPM_VERSION` made every check fail with `Unknown argument: npmVersion`; it is now `PINNED_GITSHEETS_CLI`.
- **Gotcha.** `gitsheets check` takes one file per call and does not print the path on a schema failure, so the records job runs eight at a time and annotates each failing file itself.
- **Tests added.** `tests/test_gtfs_validator_gate.py` (13 tests on four fixture reports in `tests/fixtures/gtfs-validator/`: clean, only allowlisted errors, one other error, warnings only; plus system errors, version, malformed allowlist), `tests/test_check_links.py` (4). `test_pinned_validator_passes_the_gate` now asserts `run.sh` exits 0. 92 tests pass, 1 skipped (the optional validator test, run locally with `--gtfs-validator`).
- **Python 3.15** is the newest release (3.15.2 on the runner); shapely 2.2.0 and gitsheets 0.9.0 (abi3) have wheels for it.
- **Not in CI yet**: check 6 (the container) and the realtime and endpoint parts of check 5, which belong to plans not on `main` when this closed.

## Follow-ups

- Deferred to [`always-on-deployment`](always-on-deployment.md): the publish job lives in `.github/workflows/ci.yml`, runs only on push to `main`, and grants itself `packages: write`; the workflow keeps `contents: read` at the top.
- Tracked as: when the realtime service lands, its plan adds its unit tests to the world job (they run under `pytest` already if they live in `tests/`) and any service smoke test as its own job; when the viewer or motion prototype lands, its plan adds whatever build or lint it needs. Architecture check 5 names the realtime rules.
- Tracked as: rule R2 in `null-island validate` accepts a whole coordinate written as `0.0`, which `gitsheets check` rejects ([format.md](../specs/world/format.md#records)). CI catches it in the records job; closing the gap in the validator needs an issue.
- Tracked as: if MobilityData adds a way to exclude a notice (#215, #1441, #1564), the pull request that raises the pinned version may use it in place of the allowlist.
