---
status: in-progress
depends: [gtfs-schedule]
specs:
  - specs/architecture.md
  - specs/feeds/gtfs-schedule.md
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

- [ ] A pull request that breaks canonical form, in a GeoJSON file or a record, fails the world job.
- [ ] A pull request with a record that fails its sheet's schema fails the world job with rule R3 and the record path.
- [ ] A pull request that moves a bus stop into the sea fails with rule N1 and the stop id.
- [ ] A pull request that commits a file under `dist/` fails.
- [ ] A clean pull request passes every job.
- [ ] The world job runs `null-island validate` and `pytest` (deferred from [`seed-world`](seed-world.md)).
- [ ] The validator report is downloadable from the run.
- [ ] The GTFS validator job runs `tools/gtfs-validator/run.sh` on the built zip and fails on any ERROR the spec does not allow (deferred from [`gtfs-schedule`](gtfs-schedule.md)).
- [ ] Unit tests of the gate script cover a clean report, only allowlisted errors, one other error, and warnings only.
- [ ] A broken relative link in a Markdown file fails the docs job.
- [ ] Every third-party action is pinned to a full commit SHA, and every workflow starts with `permissions: contents: read`.

## Risks / unknowns

- **Validator runtime.** The canonical validator needs Java; cache it so runs stay fast.

## Notes

## Follow-ups
