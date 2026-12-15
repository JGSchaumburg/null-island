---
status: done
depends: [map-viewer, viewer-time-controls, viewer-cache-busting]
specs:
  - specs/screens/map-viewer.md
  - specs/api/endpoints.md
pr: 52
---

# Plan: The map shows when it is loading and when something failed

## Scope

In:

- It was reported that on a phone the viewer often sits with its clock not moving, paused or playing, sometimes for a long time and sometimes, it seemed, for good. Measure the live site under phone conditions first, then fix what the measurements show.
- A loading line from the first paint, with a ring turned by CSS, naming in plain words what the page waits on, gone once the clock runs or a paused moment is shown.
- A limit on every wait: requests that stall give up, drawing the map has a limit, and each failure is a plain message with **Retry**.
- `Reconnecting` once running, recovering by itself, with the clock's behaviour during the gap written down.
- Play and pause kept while loading, never lost.
- Reading again at once when the page comes back to the foreground.
- gzip for the page, the `/viewer/` files and the `/world/` files, with `Vary: Accept-Encoding`.

Out:

- Compressing the GTFS Realtime feeds: plan [compressed-feeds](compressed-feeds.md). It changes the feed headers the endpoints spec fixes and its tests check, so it is its own change.
- Fewer bytes before the map can draw (preloading the data files, splitting the buildings, a lighter vehicle layer): plan [viewer-lighter-start](viewer-lighter-start.md).
- Any change to feed bytes, routes, the schedule or the pinned realtime digests.

## Implements

- `specs/screens/map-viewer.md`: [Loading and failures](../specs/screens/map-viewer.md#loading-and-failures), the clock's status line, a failed positions read.
- `specs/api/endpoints.md`: [Compression](../specs/api/endpoints.md#compression) and the `Vary: Accept-Encoding` line under Caching.

## Approach

1. Measure the live site with Playwright in Chromium at a 390 by 844 phone viewport with a phone user agent, CPU throttled 4 and 6 times, network throttled to 4G (9 Mbit/s down, 85 ms) and slow 3G (400 kbit/s, 2 s), cold cache, three runs each, at the default address. Record every request, the map's first render and load, `ready`, the first update, the clock's first move and the long tasks. Then try to make it stall for good: hold a positions read, hold the first trip updates read, go offline, freeze the page.
2. Spec first: the loading line, the limits, the failure messages, Reconnecting, the foreground rule, play and pause while loading; compression in the endpoints spec.
3. Service: an ASGI wrapper compresses a `200` of a compressible type of 1 KB or more on the page, `/viewer/` and `/world/` paths when the request accepts gzip, once per body, with `mtime=0`; `Vary: Accept-Encoding` on every response there; a `HEAD` answered as its `GET`.
4. Viewer: `fetchBytes` reads a body chunk by chunk and gives up after 20 s (10 s for a feed read) with no answer or no new bytes. The files are read together and a failure names those that failed; Retry reads only those. The map has 60 s to load and the message goes if it loads later. A lost drawing context not given back in 3 s is a failure. A failed first read shows Retry; a failed read once running shows Reconnecting. Hidden stops the polling and gives up the read in flight; shown, back from the cache or online reads at once. A press of Pause or Space while loading is kept in `T.want` and applied when the first moment is shown.
5. Browser tests with Playwright route interception for every message, every Retry, Reconnecting, the presses while loading and the return from a hidden page; a service test for compression and its headers.
6. Measure the branch, served locally, under the same profiles, and compare.

## Validation

- [x] Measurements of the live site under the four profiles recorded, as numbers, in the pull request.
- [x] Browser tests: the loading line names each step and goes when the clock runs, and when a paused moment is shown; its ring is a running CSS animation of `transform` only.
- [x] Browser tests: each of the five files failing names what failed, and Retry reads only it; a stalled file times out into its message; the first positions read refused or stalled shows Retry on a paused page and recovers by itself while playing; the map drawing late clears its message.
- [x] Browser tests: a failed or stalled poll once running shows Reconnecting, the clock stops at the newest update, and both clear by themselves when the feed comes back.
- [x] Browser tests: a press of Pause, of Resume and of Space while loading is kept.
- [x] Browser tests: a read held while hidden is given up when the page is shown and the clock runs on at once; a failed step is retried on return.
- [x] Service tests: gzip and its headers on the page, `/viewer/` and `/world/` files, `q` values read, the feeds, `/version`, the zip and error bodies sent as they are, `HEAD` as `GET`.
- [x] The branch measured locally under the same four profiles, before and after compared in the pull request.
- [x] Every feed byte, header and pinned digest unchanged.
- [x] `null-island validate`, `pytest`, the `--viewer` and `--gtfs-rt-js` tests, `null-island gtfs`, `check_links.py`, `specops next` and `dag` pass after the last change; the checkout is clean after the tests.
- [x] Nothing private in the added lines.

## Notes

- Live, before (medians, seconds to the clock moving): 16.0 on 4G with 4x CPU, 18.7 with 6x, 95.3 on slow 3G with 4x, 101.8 with 6x. This branch served locally: 14.6, 16.7, 44.6, 46.3. A cold load fell from about 3.73 MB on the wire to 1,161,112 bytes.
- A stall that never ends was not reproduced on a real network. Holding a positions read froze the clock silently for as long as it was held, and holding the first trip updates read kept the page on `Reading the feed`; both now give up after 10 s.
- The feeds stay uncompressed: compressing them changes feed headers the spec fixes and its tests check (plan compressed-feeds).
- `test_the_motion_rule_holds_through_a_detour` failed once in a full run on a heavily loaded machine and passed alone twice and in the final full run.

## Follow-ups

- [compressed-feeds](compressed-feeds.md)
- [viewer-lighter-start](viewer-lighter-start.md)
