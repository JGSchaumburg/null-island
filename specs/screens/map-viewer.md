# Screen: map viewer

## Route

`/` on the service, and the same page under a profile prefix at `/p/<profile>/` ([endpoints](../api/endpoints.md#the-profile-prefix)). The page's own files, the pinned libraries and glyphs, and the provisional buildings are served under `/viewer/` only, without a prefix ([Assets](#assets)).

The page passes `at`, `speed`, `profile` and `seed` from its own query string to the realtime feeds, as described in [endpoints](../api/endpoints.md#time-parameters). When `speed` is given, the viewer adds `from`, set to the real time the page loaded. It sends no other feed parameter. The camera position is kept in the URL hash as `#zoom/lat/lon/bearing/pitch`.

The profile ([choosing the profile](../api/endpoints.md#choosing-the-profile)):

- Under `/p/<profile>/` the page reads the feeds under the same prefix, so it shows that profile.
- On `/` with no `profile` in the URL, the `null-island-profile` cookie chooses the profile if the browser has one, as for any request from a page the service serves, and otherwise the default does. The viewer never sets or changes the cookie.
- The status line shows the profile and seed that produced the vehicles on screen, read from the feed's `Null-Island-Profile` and `Null-Island-Seed` headers, so a profile chosen by the cookie is never hidden.
- There is no control to choose a profile while `baseline` is the only one.

## Data Requirements

The viewer reads only public endpoints of the same service, the same ones any client could use:

| Data | From |
|---|---|
| Base map | `/world/map.geojson` |
| Stations, stops and line colours | `/gtfs/schedule.zip` (`stops.txt`, `routes.txt`) |
| Line and route alignments | `/world/alignments.geojson` |
| Trip shapes, headsigns and trip to shape lookups | `/gtfs/schedule.zip` (`trips.txt`, `shapes.txt`) |
| Vehicles | `/gtfs-rt/vehicle-positions` in protobuf, the public feed |
| Provisional buildings | `/viewer/buildings.geojson` ([Buildings](#buildings)) |

The viewer reads the schedule zip in the browser and unpacks only the files above. It never unpacks `stop_times.txt`, the largest file, which drawing does not need. It decodes VehiclePositions with protobuf.js and the official `gtfs-realtime.proto`, so the viewer proves the same bytes any client gets.

It makes no request to any other host: no third-party basemap, tile server, font service or analytics. Map glyphs and every script it loads are served by the service.

### Assets

| Path | What |
|---|---|
| `/` | The page |
| `/viewer/<file>` | The page's own script and style sheet, from the `null_island` package |
| `/viewer/vendor/<file>` | Pinned third-party files: MapLibre GL JS and its style sheet, the deck.gl core, layers and MapLibre modules, protobuf.js, fflate (to unzip), `gtfs-realtime.proto`, and the glyphs for the map labels |
| `/viewer/buildings.geojson` | The provisional buildings ([Buildings](#buildings)) |

- Every third-party file is pinned to an exact version and a SHA-384 hash in one manifest in the package. The page loads each script and style sheet with that hash as its subresource integrity.
- Third-party files are not committed. `null-island viewer-assets` downloads them from the URLs in the manifest into `dist/viewer/vendor/` under the repo root, checks every hash, and writes nothing that fails. The container image runs it when it is built, so the running service makes no network call ([architecture](../architecture.md#container-and-hosting)).
- The service loads the vendor files at startup and serves only those whose hash matches. Without them `/` still answers, and the page says the viewer's libraries are not installed and how to install them. The feeds are not affected.
- Unknown paths under `/viewer/` answer `404` like any unknown path.
- The page is always revalidated, and every file it loads from `/viewer/` is addressed by its content, `/viewer/<file>?v=<version>`, and cached forever ([caching](../api/endpoints.md#caching)). The page links its scripts and style sheets with their versions. The script fetches three kinds of file itself: `gtfs-realtime.proto`, `buildings.geojson` and the glyphs. It reads their versioned addresses from a JSON block in the page, `<script type="application/json" id="viewer-assets">`, and falls back to the plain addresses without it.

## Display Rules

### Map

- Rendered with MapLibre GL JS as vector data. No raster tiles and no images generated on the server.
- The target look sits between a flat toy map and a full city-sim: a tilted camera (default pitch 50 degrees) with extruded buildings, plain fills, few colours.
- Water is the background. Islands are land, districts are tinted by `landuse`, parks are green, lakes and straits are water.
- Roads are drawn by `highway` class, primary widest. Grid streets appear from about zoom 14.
- Buildings are extruded to their height ([base-map.md](../world/base-map.md)), in one plain colour under MapLibre's default light, with no shadows. A building with parts is drawn by its parts alone, each from its `min_height` to its `height`. A building or part with a `building:colour` is drawn in that colour; Null Island City Hall uses a warm pale stone for its block, a deeper stone for the upper tower and a muted blue-green for the cap, so it stands apart from the grey provisional boxes. World buildings are one extrusion layer, drawn after the provisional set. Where the base map has no building, the viewer draws the provisional set ([Buildings](#buildings)).
- Rail lines and the bridge are drawn at street level. Subway lines are drawn as thinner, lighter, dashed lines to show they run underground. Bus routes are drawn as thin solid lines.
- Lines use `route_color`. Stations are drawn at every zoom; bus stops from about zoom 15.
- Labels come from `name`: islands, districts, water, stations, then parks, streets and bus stops at higher zoom. Buildings take no label: the City Hall station's label already names Null Island City Hall's corner, and a second label beside it would repeat it.
- A fixed note says the city is fictional and the map is not for navigation, says the buildings are provisional while they are, and gives the project's license and a link to the repo.
- A legend lists every line and route with its colour, ref and name, grouped by mode, and shows the vehicle marker of each mode. On a narrow screen it starts folded.

### Buildings

The base map has one building so far, Null Island City Hall, and how the rest enter it is an open question in [base-map.md](../world/base-map.md#open-questions). Until they do, the service generates a provisional set so the tilted view has something to extrude, and serves it at `/viewer/buildings.geojson`. These buildings are not part of the world: they are never written to `world/`, never in a feed, and the note on the page says they are provisional.

- They are a pure function of the base map and the alignments: the same world gives byte-identical GeoJSON.
- They fill the downtown street grid: up to four boxes per 200 m block, set back from the streets. A block that holds any base-map building gets no boxes. A box is kept only if it lies on land, in one district, and touches no road, park, lake, rail or bus alignment, or other box. Subway alignments may pass under them.
- Heights are whole metres from 9 to 75, taller near City Hall, picked per box from a hash of its id. The cap keeps Null Island City Hall's tower the tallest thing downtown, at least twice the height of any box.
- Each is a `Polygon` feature with `id` `building/provisional-<column>-<row>-<n>`, `building=yes`, `height` and `provisional=true`, so they use the same style as real buildings.

### Vehicles

- Each vehicle in the feed is one marker in its line's colour with a white outline, pointed along its bearing, sized so a bus, a subway train and a rail train are told apart by shape or size.
- Motion is smooth between feed updates. The viewer polls VehiclePositions once per update step of real time (5 seconds at speed 1, scaled by `1 / speed`, but not more often than once per second), on a fixed cadence from the page load. A poll waits for the previous response. When a response comes back after the next poll was due, the viewer skips the polls it missed and waits for the next one on the cadence; it does not send the missed ones back to back.
- **The rule for smooth motion:** the viewer draws every vehicle at one drawn time, which runs about one update interval behind the newest update, so there is always a newer position to move toward. It never draws a vehicle where the feed has not been, and never ahead of the newest update.
- **Each update starts each vehicle from where it is drawn.** When an update arrives, each vehicle slides along its trip's shape from its drawn distance at that instant to its new position, at constant speed in drawn time, and reaches it when the drawn time reaches the update's `header.timestamp`. So a vehicle never jumps when an update arrives, and never moves backward along its shape.
- **The drawn time is paced by the updates, not by a constant.** It runs at the page's speed and is steered toward the newest update's `header.timestamp`, less one update interval, as that is estimated from the times updates actually arrive. The estimate follows the earliest arrivals: it drops at once to an update that comes in later than the estimate, and rises by a tenth of the difference per update that comes in earlier, so the usual spread of response times does not leave the vehicles waiting. Each update re-plans the drawn time to close its error over about two update intervals, running between half and twice the page's speed. It never runs backward and never passes the newest update's timestamp.
- **The bound.** A vehicle is never drawn moving faster than twice the fastest the feed has had it travel between two consecutive updates, times the page's speed. Each slide's pace is an average of the feed's own paces, and the drawn time runs at most twice the page's speed. At 60 times a rail train running at 50 km/h is drawn at no more than about 1.7 km per real second, 33 m in a 20 ms frame.
- When updates arrive unevenly:
  - **Early:** the slide in progress turns toward the newer position from where the vehicle is drawn. Nothing is cut short.
  - **Late:** the drawn time reaches the newest update's timestamp and stops there, so each vehicle reaches its newest position and waits. When the update comes, each vehicle starts again from there, and the drawn time runs faster until it is about one interval behind again.
  - **Missed** (a failed or skipped poll): as late. The next update is two or more intervals ahead, and the vehicles catch up along their shapes within the bound.
  - **A long gap:** when the newest update is more than four update intervals ahead of the drawn time (240 simulated seconds at 60 times, 20 at 1 time), as after a hidden tab, a machine that slept or a network that stopped, the viewer draws every vehicle at its newest position at once and the drawn time moves to the newest update's timestamp. Sliding across that much would show nothing true.
- Positions are placed on the shape by projecting the reported point onto the trip's shape, searching forward from the previous distance so a loop or a doubled-back shape does not make the vehicle jump.
- **A trip is finished before the next begins.** The feed reports a vehicle that has reached the last stop of its trip on its next trip, at that trip's first stop, which is the same place ([vehicles in service](../feeds/gtfs-realtime.md#vehicles-in-service)). So when a vehicle's trip changed between updates and its new position lies on the rest of its previous trip's shape (within 1 m), it slides along the previous trip's shape to that point, like any other update. It is drawn on its new trip only once it has been drawn at that point, however many updates that takes. An update that arrives while it is still running in changes the position waiting on its new trip and never cuts the run short. Once it is in, it slides along the new trip's shape from its first stop toward the newest position: held at the terminal while the feed holds it there, then moving along the new trip. At 60 times one update is 60 simulated seconds, enough for a train to cover most of a trip's last stretch, so drawing the new position early would take the vehicle off the line well short of the terminal.
- A vehicle whose new trip starts anywhere else is drawn at its new position without animation. A vehicle new to the feed appears; one gone from the feed is removed. A vehicle that leaves the feed at the end of its trip was last drawn where the feed last reported it, which at a high speed can be short of the terminal: the viewer does not draw it where the feed never put it.
- A response with the same `header.timestamp` as the latest one, or an earlier one, is not a new update and changes nothing.
- With `at` fixed and no `speed`, the feed never changes: the viewer reads it once and draws every vehicle where the feed puts it.
- When the feed has no vehicles, the panel says no vehicles are in service at that time. When a feed request fails, the panel shows the service's error message, and the viewer keeps polling.

### Details on hover or tap

Hovering over a vehicle, station or bus stop with a mouse, or tapping it, shows a read-only label. It changes nothing in the world or the feed.

- A vehicle: its label, its line or route (ref and name), its trip's headsign, whether it is stopped at or in transit to which stop (by name, from the feed's `current_status` and `stop_id`), and its vehicle and trip ids.
- A station: its name, its id and the lines that call there (from its platforms in `stops.txt`).
- A bus stop: its name and its id.

### Clock

A small clock shows the simulated date, weekday and time (UTC) of the vehicles as drawn, and the speed. It shows the drawn time ([the rule for smooth motion](#vehicles)), so the clock always matches the positions on screen. It updates with the animation. Beside it is the number of vehicles in the feed.

## Actions

- Pan, zoom, rotate and tilt the camera, by mouse, touch and keyboard.
- Choose the time the map shows. A small time form sets a date, a time of day and a speed (paused, 1, 10, 60 or 300 times), and loads the page with them in the URL: `?at=<date>T<time>:00Z` and, unless paused, `&speed=<n>`, keeping the page's path and its `profile` and `seed`. A **Now** button loads the page with no time parameters. The form starts filled with the time being shown. This is the only control besides the camera, and it only changes which moment is read from the feed ([Display only](../principles.md#display-only)).
- Hover or tap for details ([Details on hover or tap](#details-on-hover-or-tap)).
- Nothing else. There are no controls that change the world, the schedule or the vehicles.

## Navigation

The viewer is a single page. A link to the project repo sits beside the fictional-map note.

## Performance target

The target is 60 frames per second while animating a few hundred vehicles (the test load is 500) over the full base map, on a mid-range laptop and a mid-range phone. This is a target to validate, not a measured fact. If it cannot be met on the reference devices, this spec changes before the viewer ships.

### Vehicle layer

Vehicles are drawn with a deck.gl `IconLayer` interleaved in the MapLibre map (`MapboxOverlay` with `interleaved: true`), below the buildings. Each frame the viewer interpolates every vehicle along its shape on the CPU, by the rule for smooth motion above, and updates only the position and angle attributes. It does not rebuild a MapLibre GeoJSON source per frame, and it does not use a path layer timed on the GPU.

### What the motion prototype measured

The [motion prototype](../../prototypes/motion/README.md) ([plan](../../plans/motion-prototype.md)) drew the real base map and alignments, placeholder downtown buildings and 50 to 2000 simulated vehicles, with three vehicle layers, over a fixed 60 second camera path at pitch 50. It ran headless on a server with no GPU, where WebGL is drawn in software.

Measured, on that server only:

- With the target look (1280 x 800, antialiased, extruded buildings) every layer ran at 1 to 3 frames per second at every vehicle count. The cost was drawing the map in software, not the vehicles.
- With a cheaper look (640 x 400, no antialiasing, no buildings), the deck.gl icon layer and a MapLibre symbol layer reached about the same frame rate up to 500 vehicles (about 19 frames per second at 500). A deck.gl `TripsLayer` interpolating on the GPU was the slowest from 200 vehicles up (7.4 frames per second at 500).
- The deck.gl icon layer used about 3 ms of main thread per frame, flat from 100 to 2000 vehicles. The MapLibre symbol layer used 5 to 9 ms, plus worker time, and from 1000 vehicles fewer new positions reached the screen than frames were drawn.
- The rule for smooth motion held in every run: no vehicle was drawn off its shape or past its latest update.

The layer choice rests on the second and third points: the same frame rate as the MapLibre layer where the two could be told apart, less main-thread work, and new positions in every frame. The GPU path layer was slower, not faster.

Measured with the prototype on 2026-12-12, 500 vehicles, no dropped frames on either device: 60 frames per second on a phone (a Google Pixel 10a, device pixel ratio 2.625) and 120 on a laptop (Apple M4 Max, plugged in). The target is met on both. The rows are in the [prototype's results](../../prototypes/motion/README.md#device-results). Neither is a mid-range laptop, and the reference devices are still an open question below. Not yet measured, to be validated by the [map viewer plan](../../plans/map-viewer.md): the viewer itself on those devices, a mid-range laptop, and the cost of labels.

## Principles

**Inherited**
- [Display only](../principles.md#display-only): camera controls and the choice of time only. The details label reads; it never writes.
- [One source of truth](../principles.md#one-source-of-truth): the viewer reads the same public feeds as any client, never a private channel.
- [Legible over realistic](../principles.md#legible-over-realistic): plain looks, so the data stays readable.
- [Deterministic](../principles.md#deterministic): the URL says which moment is shown, so two people with the same URL see the same vehicles.

**Local**
- **Confirmed over current.** A vehicle is drawn one update late rather than drawn where it might be. A viewer used to check feed data must never show a position the feed did not report or pass through.

## Open questions

1. The reference devices for "mid-range laptop" and "mid-range phone". Until they are named, a result from any laptop or phone is recorded with its device name in the [prototype's results](../../prototypes/motion/README.md#device-results).
2. How the viewer offers a choice of profile once there is more than one, and whether choosing one sets the `null-island-profile` cookie or changes the URL.
