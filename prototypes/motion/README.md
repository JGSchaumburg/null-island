# Motion prototype

A throwaway page that answers one question with a measurement: can a browser draw a few hundred vehicles moving smoothly over Null Island's map, with the stack the [map viewer spec](../../specs/screens/map-viewer.md) names? It is evidence for [`plans/motion-prototype.md`](../../plans/motion-prototype.md), not product. The viewer itself is built by [`plans/map-viewer.md`](../../plans/map-viewer.md).

![The motion prototype: the downtown grid tilted at 50 degrees with placeholder buildings and vehicle arrows on the lines](../../docs/images/motion-prototype.png)

## What it does

- Loads the real base map (`world/map.geojson`) and the real alignments (`world/alignments.geojson`) from the working tree, and draws them with MapLibre GL JS at a 50 degree pitch. No tiles, no fonts, no basemap from another host.
- Draws 556 extruded boxes in the downtown grid. **They are placeholders for this test only**, generated in the page from a fixed seed and never written to `world/`. They exist so the measurement pays for the tilted, extruded look the spec asks for.
- Simulates vehicles rather than reading the realtime service, so N can go past the seed's vehicle count and every run is the same. N vehicles are spread over the lines and routes in proportion to their cycle time. Each runs its line's real stops at the mode's speed, dwells at each stop and lays over at the ends, as [service.md](../../specs/world/service.md#stop-times) builds stop times. The run is a function of the seed.
- Delivers positions as discrete feed updates every U seconds (default 5, the realtime update step). An update carries only what a VehiclePositions entity would: trip, point and bearing. The page projects each point onto the trip's shape, searching forward from the last distance, and draws each vehicle one update behind: between the two latest updates it moves along the shape at constant speed. It never draws a vehicle past the latest update.
- Draws the same vehicles with one of three layers:

| Layer | How it moves vehicles |
|---|---|
| `deck-icons` | deck.gl `IconLayer` interleaved in MapLibre. The page interpolates every vehicle on the CPU each frame and deck.gl re-uploads the position and angle attributes. This is the candidate the spec names. |
| `deck-trips` | deck.gl `TripsLayer`. Once per feed update the page gives each vehicle a short timed path along its shape; each frame only the current time changes and the GPU interpolates. Vehicles show as short bars, not arrows. |
| `maplibre-symbols` | MapLibre alone: a symbol layer over a GeoJSON source, with `setData` every frame. MapLibre re-tiles the source in its worker, so the page also counts how often new positions actually reach the screen. |

## Libraries

Loaded from jsDelivr at exact versions with subresource integrity hashes, nothing vendored, no build step: MapLibre GL JS 5.24.1 and deck.gl 9.4.2. MapLibre 6 ships only as ES modules with a separate worker file, which a page cannot load across origins without extra setup, so the prototype stays on the 5.x line. The viewer will serve its own scripts ([map-viewer.md](../../specs/screens/map-viewer.md#data-requirements)); a CDN is fine for a throwaway page.

## Run it

Needs Python 3.12 or later and nothing else. From the repo root:

    python3 prototypes/motion/serve.py

Open <http://127.0.0.1:8000/prototypes/motion/>. The panel sets the layer, N, U, the simulation speed and the seed; **Apply** reloads with them. The URL keeps them, and the camera is in the hash as `#zoom/lat/lon/bearing/pitch`. `serve.py` serves the repo root and builds `network.json` (the stops of each line and the mode timings) from the records on each request.

## Measure a laptop or a phone

One button, under two minutes, the same table the headless run makes.

1. On the laptop: `python3 prototypes/motion/serve.py --host 0.0.0.0`. It serves the repo on your network, so do this on a network you trust.
2. Open the page in the browser you want to measure, full screen or a normal window. For a phone, join the same network and open `http://<laptop address>:8000/prototypes/motion/`. Plug in both devices and close other tabs.
3. Press **Run benchmark**. It runs the three layers at 100, 300 and 500 vehicles, 9 seconds each after 1.5 seconds of warm-up, over the same scripted camera path: a circle around downtown at pitch 50 that zooms from 13.3 to 15.8 and back and turns 150 degrees. Do not touch the screen while it runs.
4. When it says Done, press **Download result JSON** or **Copy result JSON**, or read the table. Paste the table below with the device name, browser and date, and the JSON if you can.

What the columns mean: **mean fps** is frames over seconds. **5th pct fps** is the frame rate of the slowest 5 percent of frames (1000 divided by the 95th percentile frame time). **p99 ms** and **max ms** are frame times. **Dropped** counts frame slots missed against the display's own refresh, measured before the run. The JSON adds the median, the worst one-second window, the main-thread time per frame and, for `maplibre-symbols`, how many position updates per second reached the screen.

### Device results

Paste here. Keep the headless rows below as the floor.

| Device | Browser | Date | Layer | N | Mean fps | 5th pct fps | p99 ms | Dropped |
|---|---|---|---|---:|---:|---:|---:|---:|
| Google Pixel 10a (Mali-G715, pixel ratio 2.625, 60 Hz) | Chrome 159, Android | 2026-12-12 | deck-icons | 100 | 60 | 59.5 | 16.8 | 0 |
| Google Pixel 10a (Mali-G715, pixel ratio 2.625, 60 Hz) | Chrome 159, Android | 2026-12-12 | deck-trips | 100 | 60 | 59.5 | 16.8 | 0 |
| Google Pixel 10a (Mali-G715, pixel ratio 2.625, 60 Hz) | Chrome 159, Android | 2026-12-12 | maplibre-symbols | 100 | 60 | 59.5 | 16.8 | 0 |
| Google Pixel 10a (Mali-G715, pixel ratio 2.625, 60 Hz) | Chrome 159, Android | 2026-12-12 | deck-icons | 300 | 60 | 59.5 | 16.8 | 0 |
| Google Pixel 10a (Mali-G715, pixel ratio 2.625, 60 Hz) | Chrome 159, Android | 2026-12-12 | deck-trips | 300 | 60 | 59.5 | 16.8 | 0 |
| Google Pixel 10a (Mali-G715, pixel ratio 2.625, 60 Hz) | Chrome 159, Android | 2026-12-12 | maplibre-symbols | 300 | 60 | 59.5 | 16.8 | 0 |
| Google Pixel 10a (Mali-G715, pixel ratio 2.625, 60 Hz) | Chrome 159, Android | 2026-12-12 | deck-icons | 500 | 60 | 59.5 | 16.8 | 0 |
| Google Pixel 10a (Mali-G715, pixel ratio 2.625, 60 Hz) | Chrome 159, Android | 2026-12-12 | deck-trips | 500 | 60 | 59.5 | 16.8 | 0 |
| Google Pixel 10a (Mali-G715, pixel ratio 2.625, 60 Hz) | Chrome 159, Android | 2026-12-12 | maplibre-symbols | 500 | 60 | 59.5 | 16.8 | 0 |
| Apple laptop, M4 Max, built-in screen, on battery (pixel ratio 2, browser held to 30 Hz) | Chrome 158, macOS | 2026-12-12 | deck-icons | 100 | 30 | 29.2 | 34.4 | 0 |
| Apple laptop, M4 Max, built-in screen, on battery (pixel ratio 2, browser held to 30 Hz) | Chrome 158, macOS | 2026-12-12 | deck-trips | 100 | 30 | 29.4 | 34.3 | 0 |
| Apple laptop, M4 Max, built-in screen, on battery (pixel ratio 2, browser held to 30 Hz) | Chrome 158, macOS | 2026-12-12 | maplibre-symbols | 100 | 30 | 29.7 | 34.3 | 0 |
| Apple laptop, M4 Max, built-in screen, on battery (pixel ratio 2, browser held to 30 Hz) | Chrome 158, macOS | 2026-12-12 | deck-icons | 300 | 30 | 29.3 | 34.3 | 0 |
| Apple laptop, M4 Max, built-in screen, on battery (pixel ratio 2, browser held to 30 Hz) | Chrome 158, macOS | 2026-12-12 | deck-trips | 300 | 30 | 29.5 | 34.2 | 0 |
| Apple laptop, M4 Max, built-in screen, on battery (pixel ratio 2, browser held to 30 Hz) | Chrome 158, macOS | 2026-12-12 | maplibre-symbols | 300 | 30 | 29.2 | 34.3 | 0 |
| Apple laptop, M4 Max, built-in screen, on battery (pixel ratio 2, browser held to 30 Hz) | Chrome 158, macOS | 2026-12-12 | deck-icons | 500 | 30 | 29.2 | 34.4 | 0 |
| Apple laptop, M4 Max, built-in screen, on battery (pixel ratio 2, browser held to 30 Hz) | Chrome 158, macOS | 2026-12-12 | deck-trips | 500 | 30 | 29.4 | 34.2 | 0 |
| Apple laptop, M4 Max, built-in screen, on battery (pixel ratio 2, browser held to 30 Hz) | Chrome 158, macOS | 2026-12-12 | maplibre-symbols | 500 | 30 | 29.3 | 34.3 | 0 |
| Apple laptop, M4 Max, built-in screen, plugged in (pixel ratio 2, 120 Hz) | Chrome 158, macOS | 2026-12-12 | deck-icons | 100 | 120 | 109.9 | 9.3 | 0 |
| Apple laptop, M4 Max, built-in screen, plugged in (pixel ratio 2, 120 Hz) | Chrome 158, macOS | 2026-12-12 | deck-trips | 100 | 120 | 109.9 | 9.3 | 0 |
| Apple laptop, M4 Max, built-in screen, plugged in (pixel ratio 2, 120 Hz) | Chrome 158, macOS | 2026-12-12 | maplibre-symbols | 100 | 120 | 109.9 | 9.3 | 0 |
| Apple laptop, M4 Max, built-in screen, plugged in (pixel ratio 2, 120 Hz) | Chrome 158, macOS | 2026-12-12 | deck-icons | 300 | 120 | 112.4 | 9.3 | 0 |
| Apple laptop, M4 Max, built-in screen, plugged in (pixel ratio 2, 120 Hz) | Chrome 158, macOS | 2026-12-12 | deck-trips | 300 | 120 | 112.4 | 9.3 | 0 |
| Apple laptop, M4 Max, built-in screen, plugged in (pixel ratio 2, 120 Hz) | Chrome 158, macOS | 2026-12-12 | maplibre-symbols | 300 | 120 | 112.4 | 9.2 | 0 |
| Apple laptop, M4 Max, built-in screen, plugged in (pixel ratio 2, 120 Hz) | Chrome 158, macOS | 2026-12-12 | deck-icons | 500 | 120 | 112.4 | 9.2 | 0 |
| Apple laptop, M4 Max, built-in screen, plugged in (pixel ratio 2, 120 Hz) | Chrome 158, macOS | 2026-12-12 | deck-trips | 500 | 120 | 111.1 | 9.3 | 0 |
| Apple laptop, M4 Max, built-in screen, plugged in (pixel ratio 2, 120 Hz) | Chrome 158, macOS | 2026-12-12 | maplibre-symbols | 500 | 120 | 112.4 | 9.2 | 0 |

What these three runs show (quick preset, target look, 9 s per cell):

- **The phone meets the target.** 60 fps at 500 vehicles on every layer, no dropped frames, worst frame 16.9 ms, at most 0.4 ms of main-thread script per frame. With MapLibre symbols the position updates fell to 54.7 per second at 500 vehicles while frames held 60; the deck.gl layers did not slip.
- **The laptop meets the target with room to spare.** Plugged in, every cell ran at 120 fps, the screen's own rate, at 500 vehicles on every layer, with no dropped frames, a worst frame of 9.4 ms and 0.1 ms of script per frame.
- **On battery the same laptop was held to 30 Hz** by the browser or the system, before the run began: 30 fps in every cell, no dropped frames. That is a power setting, not the page. Measure plugged in.

## Headless results

Measured on 2026-12-12 on a shared server with no GPU: AMD EPYC 7601, 8 virtual cores, Linux, headless Chromium 160 driven by Playwright 1.66. WebGL reported `ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`: every pixel is drawn in software on the CPU. The machine was busy with other work (load average about 16 on 8 cores), so single cells are noisy. These numbers are a floor for this machine. They say nothing about a laptop or a phone with a GPU.

Settings: `--preset full`, seed 1, update every 5 s, speed 1, pitch 50, 3 s warm-up and 60 s over the camera path per cell, device pixel ratio 1, refresh measured as 16.7 ms. The motion check passed in every cell: no vehicle drawn more than 0.0003 m off its shape, none past its latest update. No console errors.

**Target look**: 1280 x 800, antialiased, 556 placeholder buildings. Mean fps / worst frame in ms:

| Layer | N=50 | N=100 | N=200 | N=300 | N=500 | N=1000 | N=2000 |
|---|---:|---:|---:|---:|---:|---:|---:|
| deck-icons | 1.3 / 1550 | 1.8 / 1250 | 1.6 / 1283 | 1.6 / 2167 | 1.6 / 1917 | 1.8 / 1700 | 2.7 / 1050 |
| deck-trips | 2.1 / 1000 | 1.4 / 2017 | 1.2 / 1850 | 1.5 / 2150 | 1.8 / 1750 | 2.2 / 1167 | 2.2 / 1167 |
| maplibre-symbols | 2.3 / 950 | 1.7 / 1500 | 1.4 / 1483 | 1.9 / 1350 | 1.9 / 1483 | 2.3 / 933 | 2.2 / 1233 |

**Plain look**: 640 x 400, no antialiasing, no buildings (`--look plain --size 640x400`), so less of each frame is software drawing. Mean fps / worst frame in ms:

| Layer | N=50 | N=100 | N=200 | N=300 | N=500 | N=1000 | N=2000 |
|---|---:|---:|---:|---:|---:|---:|---:|
| deck-icons | 8.8 / 383 | 23.2 / 167 | 22.7 / 167 | 23.2 / 183 | 18.8 / 217 | 19.1 / 217 | 11.3 / 283 |
| deck-trips | 12 / 367 | 19.8 / 200 | 15.1 / 317 | 13.9 / 367 | 7.4 / 533 | 8.1 / 717 | 6.6 / 700 |
| maplibre-symbols | 19.7 / 283 | 25.8 / 167 | 22.7 / 133 | 17.6 / 250 | 19.2 / 183 | 13.3 / 283 | 16.6 / 317 |

Main-thread time per frame in the plain look (median ms: the page's own work plus MapLibre's render pass, which includes deck.gl's draw), and how often new positions reached the screen with `maplibre-symbols`:

| | N=50 | N=100 | N=200 | N=300 | N=500 | N=1000 | N=2000 |
|---|---:|---:|---:|---:|---:|---:|---:|
| deck-icons ms | 7.5 | 3.2 | 3.1 | 3.2 | 3.2 | 3.2 | 3.5 |
| deck-trips ms | 3.4 | 3.1 | 3.0 | 3.5 | 3.4 | 3.0 | 3.2 |
| maplibre-symbols ms | 6.5 | 5.4 | 6.5 | 8.0 | 7.0 | 8.6 | 8.3 |
| maplibre-symbols position updates per s | 19.7 | 25.8 | 22.7 | 17.6 | 19.2 | 12.4 | 8.4 |

The first cell of each run (deck-icons at N=50) includes start-up work and reads low.

### What this shows

- **In software, the map is the cost, not the vehicles.** With the target look every layer runs at 1 to 3 fps at every N, and frame rate does not fall as N grows from 50 to 2000. This machine cannot tell the layers apart with the target look.
- **deck-trips is the slowest layer when drawing is cheaper.** In the plain look it falls to 7.4 fps at 500 vehicles against 18.8 for deck-icons and 19.2 for maplibre-symbols, and its worst frames are two to three times longer from 200 vehicles up. Its paths cost more to draw per vehicle than an icon. A real GPU may narrow this; nothing here shows it.
- **deck-icons and maplibre-symbols reach about the same frame rate up to 500 vehicles.** deck-icons is ahead at 1000 (19.1 against 13.3 fps) and behind at 2000 (11.3 against 16.6); with this much noise neither difference is firm.
- **deck-icons uses less of the main thread.** About 3 ms per frame, flat from 100 to 2000 vehicles, against 5 to 9 ms for maplibre-symbols, which also re-tiles the source in a worker that is not counted here. With maplibre-symbols, fewer new positions reach the screen than frames are drawn once N reaches 1000 (8.4 updates per second at 16.6 fps for 2000), so vehicles move in steps. With deck-icons every frame draws the new positions.
- **Not shown by the headless runs** (see [device results](#device-results) for a phone that reaches 60 fps at a pixel ratio of 2.625)**:** whether a laptop reaches 60 fps, and the cost of labels, which the prototype does not draw because the page loads no glyphs.

## Check it

`test_page.py` loads the page headless for each layer and checks that there are no console errors, that frames are drawn with vehicles, and that the drawn state keeps the motion rule. It is not part of the default `pytest` run, because it needs a browser and network access to the CDN:

    python3 -m venv .venv-motion
    .venv-motion/bin/pip install -r prototypes/motion/requirements.txt
    .venv-motion/bin/python -m playwright install chromium
    .venv-motion/bin/pytest prototypes/motion/test_page.py

`bench.py` runs the benchmark the same way and prints the table: `--preset full` is 60 seconds per run over N = 50 to 2000 (about 23 minutes), `--preset quick` is the one-button run, `--look plain --size 640x400` drops antialiasing and buildings, `--out` writes the JSON and `--gpu` uses a real GPU instead of SwiftShader. The tables above came from `bench.py --preset full` and `bench.py --preset full --look plain --size 640x400`. The image at the top comes from `bench.py --screenshot docs/images/motion-prototype.png`.

| File | What it is |
|---|---|
| `index.html`, `motion.js` | The page: simulation, the three layers, the camera path and the benchmark |
| `serve.py` | Static server for the repo root, plus `network.json` from the records |
| `bench.py` | Headless benchmark runner |
| `test_page.py` | Headless check, outside the default test run |
| `requirements.txt` | Pinned Playwright and pytest for the two scripts above |
