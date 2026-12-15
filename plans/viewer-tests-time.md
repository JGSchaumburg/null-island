---
status: done
depends: [viewer-deadheads]
specs:
  - specs/architecture.md
pr: 60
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

- [x] Every viewer test over 10 seconds is named with what it waits on, locally and on CI (Notes).
- [x] No assertion is removed or loosened.
- [x] The viewer job (or each of its parts) finishes in about half its limit or less on the pull request's own CI.
- [x] The publish job needs every viewer part.
- [x] CI prints the 15 slowest tests on every run.
- [ ] The viewer tests pass locally at least three times in a row after the last change.
- [ ] The whole suite (with `--viewer` and `--gtfs-rt-js`), `null-island validate`, `check_links.py`, `specops next` and `dag` pass.

## Risks / unknowns

- The machine the tests run on locally is shared and loaded, so local times are slower than CI's and vary. CI's own timings are the ones that count.
- A part split by a fixed rule can grow unevenly as tests are added. Printing the slowest tests on every run shows it early.

## Notes

Where the time goes. On CI the suite took 871.6 s in one job (PR #59). The same tests in three and then four parts, with `--durations=15`, name the slowest (seconds on CI, then on a local machine at load average 11 to 25):

| Test | CI | Local | What it waits on |
|---|---|---|---|
| `test_the_airport_is_drawn_by_its_tags` | 72 to 75 | 22 to 28 | One camera move, to the runway's 32 end at zoom 16, bearing 45, waits 61 s: the map renders continuously there on CI (625 frames in 60 s, tiles and sources loaded, not moving) and goes idle only when the stall check hides a layer. The other five moves take about 1 s each. Not seen locally (Notes below). |
| `test_a_detoured_bus_is_never_drawn_off_its_detour_when_trip_updates_are_missing[stalled]` | 44 | 50 | Each of five fixed moments waits out the trip updates read's 10 s limit, by design. |
| `test_no_vehicle_jumps_when_feed_responses_take_uneven_times` | 35 | 41 | A 30 s window at 60 times: the proof itself. |
| `test_no_vehicle_jumps_through_cancellations_and_a_skipped_stop` | 34 | 42 | A 30 s window at 60 times, 12:10 to 12:40, to cross the cancelled trips and Bridgehead. |
| `test_the_step_size_follows_the_speed` | 23 to 33 | 83 | Six page loads, one per speed. |
| `test_pause_and_copy_link_reopen_the_same_disruptions` | 18 to 23 | 52 | Two page loads and two settles. |
| `test_a_failed_trip_updates_or_alerts_read_leaves_motion_intact` | 19 to 21 | 30 | Two page loads, and reads refused until the status line says so. |
| `test_a_detoured_bus_is_drawn_where_the_feed_puts_it[10-10]` | 13 to 20 | 43 | 73 feed snapshots fetched one by one, each computed once by the service. |
| `test_the_address_bar_is_the_copied_link_and_opens_the_same_frame` | 16 to 18 | 54 | Two page loads. |
| `test_a_failed_poll_once_running_reconnects_by_itself[stalled]` | 18 | 33 | The positions read's 10 s limit, by design. |

Every other test is under 15 s on CI. What all of them pay:

- A page load: 3.5 to 7 s locally, most of it script and WebGL set-up in the page, not the network. One browser context shared across pages saved nothing (5.6, 3.6 and 4.6 s fresh against 5.1, 5.4 and 4.7 s shared), so each test keeps its own.
- The first hover or click on a page: deck.gl compiles its picking shaders in software WebGL, 4.8 s locally the first time and 0.2 to 0.4 s after.
- The service and the browser start once per module (per part on CI), already shared. A feed snapshot takes about 0.3 to 1.2 s to compute the first time and 2 ms after, so a replay's second pass over the same moments is cheap.

Fixed waits are few: the two 30 s windows and the 10 s read limits are what those tests prove. Two fixed waits of 1.5 s were shorter or longer than their condition and now wait on it: the weekday test counts three frames in the page, the City Hall test waits for the map to go idle at its camera. No test was removed or merged, and no assertion changed.

The split. `--viewer-part K/N` (tests/conftest.py) deals the browser tests out in collection order. Three parts ran 6m34s, 4m06s and 5m41s, then 7m12s, 3m51s and 5m20s: the airport, the stalled detour, the cancellations window and the six page loads fell in one part. Four parts ran 5m38s, 3m57s, 2m43s and 5m00s, then 5m39s, 3m59s, 3m48s and 4m35s. Each part spends about 45 s installing, so the slowest part is at about 28% of its 20 minute limit, where the one job sat at 65 to 80%. The timeout stays at 20 minutes. A test in `tests/test_viewer.py` checks that the parts the workflow lists collect every browser test once and evenly, that publish needs the viewer job, and that the command prints the 15 slowest.

The airport stall, not fixed here. On CI only, after the camera moves to the runway's 32 end at zoom 16 and bearing 45, the map does not go idle for 60 s while drawing about 10 frames a second, with every source loaded and nothing moving. Any style change ends it. Locally, at about a tenth of CI's frame rate, it goes idle in 3 to 4 s. A map that never settles there would keep a phone drawing. It needs a look in the viewer (perhaps label placement that keeps fading, at that camera). The test's stall check also leaves its layer-hiding loop running in the page after the late idle resolves the move, while the test goes on. The test now prints the map's state when this happens.

Local runs after the last change, on a shared machine at load average 20 to 30: the default suite with `--gtfs-rt-js` passed (1069 passed, 86 skipped), and `null-island validate`, `check_links.py`, `specops next` and `dag` passed. The browser suite was not clean three times in a row there. Run 1 (one commit before the last test change) failed three wall-clock tests and run 2 failed one, each a test this plan did not touch, failing because the page loaded or drew too slowly under that load: `test_a_train_runs_all_the_way_into_origin_terminal_at_a_multiple` (the page loaded after the train passed Farebox Lane, both runs), `test_a_failed_trip_updates_or_alerts_read_leaves_motion_intact` (4 frames sampled, more than 5 wanted), `test_pause_freezes_the_map_and_resume_plays_on_without_a_jump`. The baseline run before any change failed `test_coming_back_to_the_page_reads_at_once` the same way. Run 3 was stopped part way. Every part passed on CI on each of five pushes. The two validation lines left open are open for this reason.
