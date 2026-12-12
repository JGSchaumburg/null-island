# API: endpoints

## Endpoint

The service answers plain HTTP `GET` and `HEAD`. There is no authentication and no write endpoint.

| Path | Content type | Body |
|---|---|---|
| `/` | `text/html` | The map viewer ([map-viewer.md](../screens/map-viewer.md)) and its static assets under `/viewer/`. Until the viewer lands these answer `404`. |
| `/gtfs/schedule.zip` | `application/zip` | The GTFS Schedule feed ([gtfs-schedule.md](../feeds/gtfs-schedule.md)) |
| `/gtfs-rt/vehicle-positions` | `application/x-protobuf` | VehiclePositions ([gtfs-realtime.md](../feeds/gtfs-realtime.md)) |
| `/gtfs-rt/trip-updates` | `application/x-protobuf` | TripUpdates |
| `/gtfs-rt/alerts` | `application/x-protobuf` | Alerts |
| `/world/map.geojson` | `application/geo+json` | The base map file from the build, byte for byte |
| `/world/alignments.geojson` | `application/geo+json` | The line and route alignments file from the build, byte for byte |
| `/version` | `application/json` | `{"feed_version": string, "service_version": string, "scenarios": [string]}`. `service_version` is the version of the `null-island` package. |
| `/healthz` | `text/plain` | `ok` |

## Request

### Format

The three `/gtfs-rt/` paths accept `format=json`. The body is then the same FeedMessage in the protobuf JSON mapping with the original field names, content type `application/json`. It is for people and debugging; clients should use protobuf. `format=pb` or no `format` gives protobuf; any other value is a `400`.

### Time parameters

The three `/gtfs-rt/` paths accept these query parameters. They decide the simulated time `t` for the request.

| Parameter | Form | Meaning |
|---|---|---|
| `at` | ISO 8601 instant with `Z` or an offset (fractions of a second allowed), or whole Unix seconds | The simulated time at the real instant `from`. Without `speed`, the simulated time itself. |
| `from` | Same forms as `at` | A real instant that anchors a sped-up clock. Required when `speed` is given. |
| `speed` | Decimal, 0 to 1000 | Simulated seconds per real second. |
| `scenario` | Name | Default `baseline`. |
| `seed` | Integer, 0 to 4294967295 | Default: the scenario's pinned seed. |

With `now` the server's wall clock when the request arrives:

| Given | Simulated time |
|---|---|
| nothing | `now` |
| `at` | `at` |
| `speed` and `from` | `at + speed * (now - from)`, where `at` defaults to `from` |

The result is then rounded down to the update step ([gtfs-realtime.md](../feeds/gtfs-realtime.md#common-to-all-three-feeds)). The arithmetic is exact (rational, not floating point), so the same `now` always gives the same `t`.

More rules:

- `from` without `speed` is a `400`: it would have no effect, and a URL should not carry a parameter that does nothing.
- A parameter given twice is a `400`. Unknown parameters are ignored.
- Parameters are checked in the order `at`, `from`, `speed`, `scenario`, `seed`, `format`, then the calendar range, and the first failure is the one reported.
- The calendar range runs from 00:00:00Z on the feed's `feed_start_date` up to, not including, 00:00:00Z on the day after its `feed_end_date`. It applies to the simulated time after rounding, whichever parameters produced it; a time outside it is reported against `at`.

A demo at ten times speed starting from 07:30 sets `from` to the real time the demo starts and keeps the same URL: `?at=2027-03-01T07:30:00Z&from=<start>&speed=10`. Every client with that URL sees the same moment, and any replica answers it.

## Response

- `200` with the body above.
- `400` with `application/json` `{"error": "bad_parameter", "parameter": name, "message": text}` when a parameter is malformed or out of range, when `speed` is given without `from`, or when `at` falls outside the calendar range.
- `404` with `{"error": "unknown_scenario", ...}` for an unknown scenario, and `{"error": "not_found"}` for an unknown path.
- `405` with `{"error": "method_not_allowed"}` and `Allow: GET, HEAD` for any method other than `GET` and `HEAD`, on any path.

Every response carries `Access-Control-Allow-Origin: *`.

## Notes

### Caching

- `/gtfs-rt/` responses whose time depends on `now` carry `Cache-Control: public, max-age=<s>`, where `<s>` is the whole number of real seconds until the next update step (the simulated seconds to it divided by the speed, which is 1 without `speed`), rounded down, at least 0.
- `/gtfs-rt/` responses for a fixed `at` without `speed`, or with `speed=0`, never change for a build and carry `Cache-Control: public, max-age=86400` and an `ETag` made from the feed version, the parameters and `t`: `"<feed_version>-<service_version>-<feed>-<scenario>-<seed>-<format>-<t>"`, where `<feed>` is the last part of the path and `<format>` is `pb` or `json`. The service version is in it because a new build of the code with the same world can answer differently.
- `/gtfs/schedule.zip` and `/world/` files carry an `ETag` of the feed version and `Cache-Control: public, max-age=300`.

### Statelessness

Any replica answers any request the same way. The service holds no sessions, writes nothing and calls nothing. Every request is computed from the build data in the image, the parameters and, when needed, `now`.

## Principles

**Inherited**
- [Deterministic](../principles.md#deterministic): the clock enters only as `now` in the table above; everything else is in the URL.
- [Display only](../principles.md#display-only): nothing here changes the world. Choosing a time is the only control a client has.

**Local**
- **The URL is the session.** Everything that makes two clients see the same moment is in the query string. Never add server-side sessions or cookies to make a demo work.

## Open questions

1. The upper bound of `speed`, and whether negative speeds (time running backward) are useful for demos.
2. Whether the realtime paths should also accept the `.pb` suffix that some consumers expect.
3. Whether `/world/` should serve the source files or a build product tuned for the viewer, if the viewer needs one.
