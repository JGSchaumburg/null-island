---
status: planned
depends: [gtfs-schedule]
specs:
  - specs/architecture.md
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

## Approach

1. One workflow, one job per check group: world (form and validation), build (twice, compare), GTFS validator (pinned version, Java), docs (links, `specops dag`).
2. The world job installs the package with `pip install -e '.[dev]'` and runs `null-island validate` and `pytest` (deferred from [`seed-world`](seed-world.md)).
3. Pin every action and tool version.
4. The GTFS validator job builds with `null-island gtfs` and runs `tools/gtfs-validator/run.sh`, which holds the pinned version and runs the validator's container image. Its exit code is the gate, once open question 1 in [gtfs-schedule.md](../specs/feeds/gtfs-schedule.md#open-questions) settles how `point_near_origin` is treated (deferred from [`gtfs-schedule`](gtfs-schedule.md)).
5. Fail on the first error in each job but run all jobs, so one pull request shows every failure at once.

## Validation

- [ ] A pull request that breaks canonical form, in a GeoJSON file or a record, fails the world job.
- [ ] A pull request with a record that fails its sheet's schema fails the world job with rule R3 and the record path.
- [ ] A pull request that moves a bus stop into the sea fails with rule N1 and the stop id.
- [ ] A pull request that commits a file under `dist/` fails.
- [ ] A clean pull request passes every job.
- [ ] The world job runs `null-island validate` and `pytest` (deferred from [`seed-world`](seed-world.md)).
- [ ] The validator report is downloadable from the run.
- [ ] The GTFS validator job runs `tools/gtfs-validator/run.sh` on the built zip and fails on any ERROR the spec does not allow (deferred from [`gtfs-schedule`](gtfs-schedule.md)).

## Risks / unknowns

- **Validator runtime.** The canonical validator needs Java; cache it so runs stay fast.

## Notes

## Follow-ups
