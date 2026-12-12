# Screen: map viewer

## Route

`/` on the service. Query parameters `at`, `speed`, `scenario` and `seed` are passed to the realtime feeds as described in [endpoints](../api/endpoints.md#time-parameters). When `speed` is given, the viewer sets `from` to the real time the page loaded. The camera position is kept in the URL hash as `#zoom/lat/lon/bearing/pitch`.

## Data Requirements

The viewer reads only public endpoints of the same service, the same ones any client could use:

| Data | From |
|---|---|
| Base map | `/world/map.geojson` |
| Stations, stops and line colours | `/gtfs/schedule.zip` (`stops.txt`, `routes.txt`) |
| Line and route alignments | `/world/alignments.geojson` |
| Trip shapes and trip to shape lookups | `/gtfs/schedule.zip` (`trips.txt`, `shapes.txt`) |
| Vehicles | `/gtfs-rt/vehicle-positions` in protobuf, the public feed |

It makes no request to any other host: no third-party basemap, tile server, font service or analytics. Map glyphs and every script it loads are served by the service.

## Display Rules

### Map

- Rendered with MapLibre GL JS as vector data. No raster tiles and no images generated on the server.
- The target look sits between a flat toy map and a full city-sim: a tilted camera (default pitch 50 degrees) with extruded buildings, plain fills, few colours.
- Water is the background. Islands are land, districts are tinted by `landuse`, parks are green, lakes and straits are water.
- Roads are drawn by `highway` class, primary widest. Grid streets appear from about zoom 14.
- Buildings are extruded to their height ([base-map.md](../world/base-map.md)). Until the base map has buildings, none are drawn.
- Rail lines and the bridge are drawn at street level. Subway lines are drawn as thinner, lighter lines to show they run underground.
- Lines use `route_color`. Stations are drawn at every zoom; bus stops from about zoom 15.
- Labels come from `name`: islands, districts, stations, then streets at higher zoom.
- A fixed note says the city is fictional and the map is not for navigation, with the project's license.

### Vehicles

- Each vehicle in the feed is one marker in its line's colour, pointed along its bearing, sized so a bus, a subway train and a rail train are told apart by shape or size.
- Motion is smooth between feed updates. The viewer polls VehiclePositions once per update step of real time (5 seconds at speed 1, scaled by `1 / speed`, but not more often than once per second).
- **The rule for smooth motion:** the viewer draws each vehicle one update behind the feed. Between the two most recent updates it moves the vehicle along its trip's shape from the earlier position to the later one, at constant speed over the update interval. It never draws a vehicle where the feed has not been.
- Positions are placed on the shape by projecting the reported point onto the trip's shape, searching forward from the previous distance so a loop or a doubled-back shape does not make the vehicle jump.
- A vehicle whose trip changed between updates is drawn at its new position without animation. A vehicle new to the feed appears; one gone from the feed is removed.

### Clock

A small clock shows the simulated time (UTC) and the speed. It updates with the animation.

## Actions

- Pan, zoom, rotate and tilt the camera, by mouse, touch and keyboard.
- Nothing else. There are no controls that change the world, the schedule or the vehicles. Changing the time means changing the URL.

## Navigation

The viewer is a single page. A link to the project repo sits beside the fictional-map note.

## Performance target

The target is 60 frames per second while animating a few hundred vehicles (the test load is 500) over the full base map, on a mid-range laptop and a mid-range phone. This is a target to validate, not a measured fact. The [motion prototype](../../plans/motion-prototype.md) measures it and picks the vehicle layer (deck.gl over MapLibre is the candidate). If the target cannot be met, this spec changes before the viewer is built.

## Principles

**Inherited**
- [Display only](../principles.md#display-only): camera controls only.
- [One source of truth](../principles.md#one-source-of-truth): the viewer reads the same public feeds as any client, never a private channel.
- [Legible over realistic](../principles.md#legible-over-realistic): plain looks, so the data stays readable.

**Local**
- **Confirmed over current.** A vehicle is drawn one update late rather than drawn where it might be. A viewer used to check feed data must never show a position the feed did not report or pass through.

## Open questions

1. The reference devices for "mid-range laptop" and "mid-range phone".
2. Whether hovering or tapping a vehicle or stop may show a read-only label with its ids. It changes nothing, but it is more than camera control.
3. How buildings are styled and whether they cast shadows or use lighting.
4. Whether the viewer should read the schedule zip in the browser or a smaller build product with only shapes and routes.
