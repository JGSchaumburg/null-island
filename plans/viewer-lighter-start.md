---
status: planned
depends: [viewer-loading-state]
specs:
  - specs/screens/map-viewer.md
  - specs/api/endpoints.md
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

- [ ] Time to the map drawn and to the clock running, before and after each change, under 4G and slow 3G at 4 and 6 times CPU throttling, three runs each.
- [ ] No change to what the map shows.
- [ ] The `--viewer` browser tests pass.
- [ ] The cause of the map drawing at the runway's 32 end found, and a browser test that a paused map draws no frame there or at the default view.
- [ ] The stall check stops hiding layers once it has its answer, and a stall fails the test with what it found.
- [ ] Any viewer-only data file is specced, built the same way every time, and leaves `/gtfs/schedule.zip` unchanged byte for byte.
- [ ] The motion check all zeros with deadheads showing, and every pinned digest unchanged.
