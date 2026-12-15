---
status: in-progress
depends: [viewer-deadheads]
specs:
  - specs/architecture.md
---

# Plan: The map viewer check well inside its time limit

## Scope

In: the time the CI job "Map viewer (headless browser)" takes. It runs `pytest tests/test_viewer_browser.py --viewer -s` with a 20 minute limit. The suite has grown to 85 tests. The job took about 13 minutes, then 16 on a pull request, and on `main` after PR #59 it was cancelled at 20 minutes partway through, so no image was published until a re-run passed in 13 minutes 24 seconds. A cancelled `main` run blocks deploys. This plan measures where the time goes, cuts what proves nothing, splits the job into parallel parts if it is still long, and prints the slowest tests on every run.

Out: any change to the viewer, the feeds, the specs of behaviour or the pinned digests. A real viewer bug found on the way is reported, not fixed here.

## Implements

- `specs/architecture.md`: check 9, the map viewer, which is its own job. It may run as several parallel parts, and the publish job waits for every part.

## Approach

1. Measure. Run the viewer suite locally with `--durations=0`, read CI's own timings from recent runs, and name every test over 10 seconds with what it waits on: page loads, fixed waits, replays at wall-clock speed, server start, software WebGL frame time.
2. Cut waste that proves nothing: waits longer than the condition they wait for, set-up repeated where a shared one is safe, replays that can cross the same events at a higher speed or over a shorter window. Every assertion stays. A test that is redundant with another is named with why before it goes, and at most a few go.
3. If the suite is still long, split the job into parallel parts, each far inside its limit, with the publish job needing all of them.
4. Add `--durations=15` to the CI command.

Tests keep their style: set up before the page opens, step through fixed moments, and wait on what the page reports rather than on sleeps.

## Validation

- [ ] Every viewer test over 10 seconds is named with what it waits on, locally and on CI (Notes).
- [ ] No assertion is removed or loosened.
- [ ] The viewer job (or each of its parts) finishes in about half its limit or less on the pull request's own CI.
- [ ] The publish job needs every viewer part.
- [ ] CI prints the 15 slowest tests on every run.
- [ ] The viewer tests pass locally at least three times in a row after the last change.
- [ ] The whole suite (with `--viewer` and `--gtfs-rt-js`), `null-island validate`, `check_links.py`, `specops next` and `dag` pass.

## Risks / unknowns

- The machine the tests run on locally is shared and loaded, so local times are slower than CI's and vary. CI's own timings are the ones that count.
- A part split by a fixed rule can grow unevenly as tests are added. Printing the slowest tests on every run shows it early.
