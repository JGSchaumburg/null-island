---
status: done
depends: [viewer-loading-state]
specs:
  - specs/screens/map-viewer.md
  - specs/api/endpoints.md
pr: 63
---

# Plan: Fewer bytes and less waiting before the map draws

## Scope

In: the work that makes a cold load on a phone shorter once the responses are compressed ([viewer-loading-state](viewer-loading-state.md)). Measured on the live site on 2026-12-15 under a slow 3G profile, a cold load downloaded 3.73 MB before the map could draw, of which 2.45 MB is script (MapLibre 1.06 MB, the deck.gl core 0.86 MB, its layers 0.25 MB) and 1.07 MB is data (buildings 0.45 MB, schedule zip 0.35 MB, base map 0.27 MB). The data files are only requested after every script has arrived and run, so on a 2 second round trip their download starts about 55 seconds in. Each of these is its own decision:

- **Start the data early.** `<link rel="preload">` for the base map, the alignments, the buildings, the schedule and the proto, so they download beside the scripts. The script then reads them from the cache.
- **Split or slim the buildings.** 1,510 placeholder boxes as GeoJSON with 7 decimal places. Fewer decimals, a compact encoding, or one file per area loaded when the camera reaches it. They are provisional and drawn only from about zoom 14, so they need not block the first draw at all.
- **The schedule zip.** Once the rest is compressed, it is the largest data file on the wire (349,654 bytes, already a zip, against about 98 kB for the base map, alignments and buildings together). The viewer unpacks only stops, routes, trips, shapes and feed info, and never `stop_times.txt`. A viewer-only file of just those tables, or reading the zip's parts by range, would cut it.
- **The vehicle layer's weight.** deck.gl core and layers are 1.1 MB of script for one icon layer. The motion prototype chose it for main-thread time per frame ([vehicle layer](../specs/screens/map-viewer.md#vehicle-layer)); a lighter build, or a MapLibre layer, is a measured choice, not a guess.
- **Long tasks.** Under 6 times CPU throttling the main thread had 16 to 26 seconds of long tasks during a load, the longest 1.2 to 3.1 seconds. Find which are parsing scripts, `JSON.parse` of the GeoJSON, unzipping the schedule and building the style, and move what can move to a worker or after the first draw.

Also in: a map that keeps drawing with nothing moving. On CI only, `test_the_airport_is_drawn_by_its_tags` saw the map draw about 10 frames a second for 60 s at the runway's 32 end (zoom 16, bearing 45), with every source loaded, until the test's stall check hid a layer ([viewer-tests-time](viewer-tests-time.md)). Find what keeps it drawing and fix it if it is a defect of the page. Fix the stall check, whose layer-hiding loop kept running in the page after a late idle let the camera move pass.

Out: the loading line and failures, which are built.

## Implements

- `specs/screens/map-viewer.md`: what loads before the first draw, and the loading line's steps if they change.
- `specs/api/endpoints.md`: any new viewer asset.
- `specs/screens/map-viewer.md`: the [vehicle layer](../specs/screens/map-viewer.md#vehicle-layer) asks for a frame only when something it draws has changed.

## Approach

Measure each change alone with the same harness and profiles as viewer-loading-state, and keep only what shortens the time to the map and to the clock running on a slow 3G, 6 times throttled profile.

## Validation

- [x] Time to the map drawn and to the clock running, before and after each change, under 4G and slow 3G at 4 and 6 times CPU throttling, three runs each.
- [x] No change to what the map shows.
- [x] The `--viewer` browser tests pass.
- [x] The cause of the map drawing at the runway's 32 end found, and a browser test that a paused map draws no frame there or at the default view.
- [x] The stall check stops hiding layers once it has its answer, and a stall fails the test with what it found.
- [x] Any viewer-only data file is specced, built the same way every time, and leaves `/gtfs/schedule.zip` unchanged byte for byte.
- [x] The motion check all zeros with deadheads showing, and every pinned digest unchanged.

## Notes

Measured with viewer-loading-state's harness (Playwright, Chromium with software WebGL, 390 by 844, a phone user agent, cold cache, the default address), served locally from copies of `main` and of each change, three runs each. The machine is shared and its load moved between 14 and 26 over the afternoon, so the first runs, one variant after another, were not comparable: the same `main` measured 17.6 s and 24.8 s to the clock on 4G at 4 times. Every decision below rests on runs interleaved with `main`, one run of each in turn. Medians in seconds, map drawn (MapLibre `load`) / clock running.

| Change, measured alone against what it was added to | Slow 3G, CPU 6x | Slow 3G, CPU 4x | 4G, CPU 6x | 4G, CPU 4x | Kept |
|---|---|---|---|---|---|
| `main` | 36.4 / 47.8 | 36.0 / 45.8 | 9.5 / 18.8 | 13.8 / 31.3 | |
| Schedule tables, 24 kB in place of 350 kB | 30.9 / 45.7 | 32.4 / 45.0 | 9.8 / 19.7 | 14.8 / 35.0 | yes |
| Data asked for beside the scripts, on top of the tables | 27.2 / 38.9 | 28.0 / 38.3 | 10.6 / 20.3 | 11.8 / 28.5 | yes |
| First read beside drawing, decoded after it | 37.3 / 45.1 | 36.6 / 44.1 | 10.2 / 17.3 | 10.6 / 20.4 | yes |
| Vehicle layer asks for frames only on a change | 36.4 / 50.8 | 36.7 / 47.3 | 9.9 / 19.6 | 11.5 / 27.1 | yes, as a fix |

From a second interleaved set (`main`: 39.7 / 55.2, 39.2 / 50.3, 13.7 / 30.2, 11.2 / 24.8):

| Change | Slow 3G, CPU 6x | Slow 3G, CPU 4x | 4G, CPU 6x | 4G, CPU 4x | Kept |
|---|---|---|---|---|---|
| Default camera before the first frame | 36.7 / 51.0 | 37.6 / 48.1 | 12.9 / 23.9 | 11.3 / 25.1 | yes |
| First read beside drawing, decoded during it | 39.3 / 46.2 | 39.1 / 46.1 | 15.1 / 25.0 | 14.3 / 21.9 | no: it drew the map later on 4G; decoded after drawing, above, it does not |
| No deck.gl at all, no vehicles drawn: the most a lighter layer could win | 31.9 / 46.7 | 31.6 / 43.2 | 12.6 / 23.5 | 9.5 / 23.1 | not a change: [viewer-vehicle-layer-weight](viewer-vehicle-layer-weight.md) |

Everything kept, against `main`, interleaved, after the last change to loading:

| Profile | Map drawn, before / after | Clock running, before / after |
|---|---|---|
| Slow 3G, CPU 6x | 35.9 / 26.1 | 50.1 / 35.6 |
| Slow 3G, CPU 4x | 34.7 / 24.6 | 44.6 / 30.5 |
| 4G, CPU 6x | 6.7 / 5.8 | 14.6 / 10.0 |
| 4G, CPU 4x | 6.1 / 5.3 | 14.4 / 10.0 |

Bytes downloaded before the first draw: 1,165,374 before, 840,660 after. Long tasks during a slow 3G, 6 times throttled load: 19 to 20 s in total before, 10 to 12 s after. The trip updates feed is sent as it was in these runs (about 70 kB); [compressed-feeds](compressed-feeds.md) merged while this was measured and shortens the first read further.

- The first try at asking for the data early was `<link rel="preload">`. It measured the same, but under Playwright's request interception a preload that failed was not taken by the script's first request and was then matched by the Retry's, so Retry showed the same failure again. The page now asks for the data itself, from a short inline script after its deferred scripts, and the script takes each answer once.
- Only the default view's glyphs are preloaded (`Noto Sans Medium`): the default view never asks for `Noto Sans Regular`, so preloading it would add 46 kB to the slow start.
- The buildings were not split or slimmed: they are 31 kB on the wire, and the long tasks that remained were MapLibre building the map and deck.gl setting up, not parsing them.
- The vehicle layer was not replaced. Without deck.gl at all the map drew 7.8 s and the clock ran 8.5 s sooner on slow 3G at 6 times, but that is with no vehicles drawn; a replacement has to keep the motion rules and the main-thread cost per frame, so it is its own plan.
- The default view after a cold load is the same picture before and after, byte for byte at a 390 by 844 phone viewport, paused at 2027-03-01 08:00.

The airport redraw had two causes. First, the viewer gave deck.gl new layer props with a changed update trigger every animation frame, and deck.gl's interleaved overlay answers each with `map.triggerRepaint()`, so every page drew continuously, paused or not: 115 frames in 15 s paused at the default view locally, 0 after. MapLibre's `idle` still fired between frames, which is why tests waiting on it passed. Second, with that fixed, CI still failed: after the airport test's moves the map at the runway's 32 end drew 631 frames in 60 s with `loaded()` false. MapLibre's placement committed a change every 300 ms, because the gate labels' copies in two neighbouring tiles were dropped and carried in turn: their layer starts at zoom 16.5, MapLibre builds its buckets from zoom 16 but places it only from 16.5, and the label fade kept carrying the dropped copies. Locally this stuck in about one load in five (and never with the fade off, 16 loads of 16). Labels now come and go with no fade. On CI the airport test took 7.4 s, from 68 to 75 s.

Local runs after the last code change, at load average 13 to 16: `null-island validate`, the whole suite with `--viewer` and `--gtfs-rt-js` (1172 passed, 1 skipped, no failure), `null-island gtfs`, `check_links.py`, `specops next` and `dag` all passed, and the checkout was clean after the tests. CI ran the four viewer parts in 5m49s, 3m39s, 3m17s and 5m17s.

## Follow-ups

- [viewer-vehicle-layer-weight](viewer-vehicle-layer-weight.md)
