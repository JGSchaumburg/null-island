# API: endpoints

## Endpoint

The service answers plain HTTP `GET` and `HEAD`. There is no authentication and no write endpoint.

| Path | Content type | Body |
|---|---|---|
| `/` | `text/html` | The map viewer ([map-viewer.md](../screens/map-viewer.md)), with its assets under `/viewer/` ([assets](../screens/map-viewer.md#assets)) |
| `/gtfs/schedule.zip` | `application/zip` | The GTFS Schedule feed ([gtfs-schedule.md](../feeds/gtfs-schedule.md)) |
| `/gtfs/tods.zip` | `application/zip` | The TODS 2.1.0 export: deadheads, depots, one run per block, the fleet and a week of vehicle assignments ([the operations feeds](../behaviors/non-revenue.md#the-operations-feeds), [below](#the-tods-export)) |
| `/gtfs-rt/vehicle-positions` | `application/x-protobuf` | VehiclePositions ([gtfs-realtime.md](../feeds/gtfs-realtime.md)) |
| `/gtfs-rt/trip-updates` | `application/x-protobuf` | TripUpdates, with the `TripModifications`, `Shape` and `Stop` entities of detours ([detours](../feeds/gtfs-realtime.md#detours)) |
| `/gtfs-rt/alerts` | `application/x-protobuf` | Alerts |
| `/world/map.geojson` | `application/geo+json` | The base map file from the build, byte for byte |
| `/world/alignments.geojson` | `application/geo+json` | The line and route alignments file from the build, byte for byte |
| `/world/streets.geojson` | `application/geo+json` | The [street model](../world/streets.md#published): every street segment and intersection, derived from the base map, in canonical form |
| `/version` | `application/json` | What would answer a realtime request with the same profile and seed ([below](#version)) |
| `/healthz` | `text/plain` | `ok` |

The page's files under `/viewer/` are listed in [the viewer's assets](../screens/map-viewer.md#assets). They are the viewer's, not feeds. One of them, `/viewer/schedule-tables.zip`, holds five of the schedule's files, each with the same bytes as in `/gtfs/schedule.zip`, so a phone can draw the map without downloading `stop_times.txt`. A consumer of the schedule reads `/gtfs/schedule.zip`.

The three `/gtfs-rt/` paths and `/version` are the **profiled endpoints**: what they answer depends on the [profile](../behaviors/determinism.md#profiles) and the seed.

### The TODS export

Built by `tods-export`. `/gtfs/tods.zip` serves the operations export of [the operations feeds](../behaviors/non-revenue.md#the-operations-feeds) beside the schedule: the supplement files that add the deadheads, the depots and their deadhead route to `/gtfs/schedule.zip`, the runs, the fleet, and the vehicle assignments of seven service dates. It is a function of the build and the start date. No profile or seed changes it: it is the planned day.

- It takes one parameter, `date=YYYY-MM-DD`, the first of the seven service dates in `vehicle_assignments.txt`. Every other file is the same whatever the date. Without `date` the start date is the UTC date of `now`, the one time the clock enters.
- A `date` that is not a real date in that form, or that falls outside the calendar range (the feed's `feed_start_date` to its `feed_end_date`), is a `400` with `parameter` `date`. Given twice, it is a `400`. Other parameters are ignored, `profile` among them, and the cookie is not read.
- Under the [profile prefix](#the-profile-prefix) it answers what it answers without it, as the schedule does: the profile is checked, and a bad one is a `400`.
- It carries an `ETag` of the feed version, the service version and the start date, `"<feed_version>-<service_version>-tods-<YYYYMMDD>"`. With `date` it carries `Cache-Control: public, max-age=86400`, since the bytes never change for a build. Without it, `public, max-age=<s>` with `<s>` the whole seconds to the next UTC midnight, at most 300.
- It is sent as it is, like the schedule zip: a zip is already compressed.
- The public schedule zip is unchanged by it. A reader applies the supplements to `/gtfs/schedule.zip` by the standard's rules to get the operations view.

### The profile prefix

Every path in the table except `/viewer/` and `/healthz` is also served under a profile prefix, `/p/<profile>`, for example `/p/baseline/gtfs-rt/vehicle-positions`. The prefix gives every profile a base URL that a consumer can store and append paths to, for a consumer that keeps a bare URL and cannot add query parameters.

- `<profile>` is one path segment, percent-decoded once, then read by the [profile grammar](../behaviors/determinism.md#grammar). `/p/dwell-scatter%2Csignal-delays/...` and `/p/dwell-scatter,signal-delays/...` are the same request.
- Under the prefix, a profiled endpoint answers for that profile.
- Under the prefix, `/gtfs/schedule.zip`, `/gtfs/tods.zip` and `/world/` answer exactly what they answer without it: the same bytes and the same headers, because no profile changes them. The profile is still checked, and a bad one is a `400`, so a stored base URL with a typo fails at once rather than pairing a good schedule with a realtime feed that fails.
- `/p/<profile>/` (and `/p/<profile>` without the slash) serves the map viewer page, which then reads the feeds under the same prefix ([map-viewer.md](../screens/map-viewer.md#route)). The profile is checked as for the schedule, and a bad one is a `400`. The viewer's files stay under `/viewer/` only.
- A path under the prefix that is not in the table is a `404`.

## Request

### Format

The three `/gtfs-rt/` paths accept `format=json`. The body is then the same FeedMessage in the protobuf JSON mapping with the original field names, content type `application/json`. It is for people and debugging; clients should use protobuf. `format=pb` or no `format` gives protobuf; any other value is a `400`.

### The non-revenue flag

Built with `non-revenue-realtime` ([the non-revenue flag](../behaviors/non-revenue.md#the-non-revenue-flag)). The three `/gtfs-rt/` paths accept `non_revenue`, with or without the profile prefix.

- `non_revenue=1` adds to VehiclePositions every vehicle that is out of its depot and not in service, deadheading or laid over, with `vehicle`, `position` and `timestamp` and no `trip`. Every other entity is unchanged.
- TripUpdates and Alerts accept it and answer the same bytes with it or without it, so the three feeds can share one query string.
- `non_revenue=0`, or no `non_revenue`, is the public feed. Its bytes and headers are exactly those of a request without the parameter. Any other value, an empty one included, is a `400` with `parameter` `non_revenue`, checked after `format` and before the calendar range. Given twice, it is a `400` like any parameter.
- The `ETag` of VehiclePositions with `non_revenue=1` differs from the one without it ([caching](#caching)). TripUpdates and Alerts keep the `ETag` they have without it, since their bytes are the same.
- The links this project publishes, in the README, this table and any documentation for feed consumers, show the feeds without the flag, and so does the map viewer's feeds list ([feeds](../screens/map-viewer.md#feeds)). The map viewer sets it on its own reads ([map viewer](../screens/map-viewer.md#map)).

### Time parameters

The three `/gtfs-rt/` paths accept these query parameters. They decide the simulated time `t` for the request.

| Parameter | Form | Meaning |
|---|---|---|
| `at` | ISO 8601 instant with `Z` or an offset (fractions of a second allowed), or whole Unix seconds | The simulated time at the real instant `from`. Without `speed`, the simulated time itself. |
| `from` | Same forms as `at` | A real instant that anchors a sped-up clock. Required when `speed` is given. |
| `speed` | Decimal, 0 to 1000 | Simulated seconds per real second. |
| `profile` | A profile string ([grammar](../behaviors/determinism.md#grammar)) | See [choosing the profile](#choosing-the-profile). |
| `seed` | Integer, 0 to 4294967295 | Default: the profile's pinned seed. |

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
- Parameters are checked in the order `at`, `from`, `speed`, `profile` (wherever it came from), `seed`, `format`, `non_revenue`, then the calendar range, and the first failure is the one reported.
- The calendar range runs from 00:00:00Z on the feed's `feed_start_date` up to, not including, 00:00:00Z on the day after its `feed_end_date`. It applies to the simulated time after rounding, whichever parameters produced it; a time outside it is reported against `at`.

A demo at ten times speed starting from 07:30 sets `from` to the real time the demo starts and keeps the same URL: `?at=2027-03-01T07:30:00Z&from=<start>&speed=10`. Every client with that URL sees the same moment, and any replica answers it.

### Choosing the profile

A profiled endpoint takes its profile from the first of these that the request has:

1. **The query parameter**, `profile=`. Example: `/gtfs-rt/vehicle-positions?profile=baseline`.
2. **The path prefix**, `/p/<profile>`. Example: `/p/baseline/gtfs-rt/vehicle-positions`.
3. **The cookie** `null-island-profile`, whose value is the profile string percent-encoded (as JavaScript's `encodeURIComponent` writes it, so `,` is `%2C`). Example: `Cookie: null-island-profile=baseline`.
4. Otherwise, the [default profile](../behaviors/determinism.md#profiles).

The query parameter and the prefix are **explicit**: they are in the URL. A request that gives both is a `400`, even when they agree. A URL that names its profile twice is ambiguous to the person reading it, and, as with `from` without `speed`, a URL should not carry a part that does nothing.

The cookie is read only when the URL names no profile, and never overrides it. It is meant for the map viewer in a browser, which can remember a profile for its own page without rewriting every URL. The service never sets a cookie. Since every response carries `Access-Control-Allow-Origin: *`, browsers send no cookie on cross-origin requests, so the cookie only reaches the service from pages it serves itself.

The seed is taken only from the `seed` query parameter, or is the profile's pinned seed.

`/gtfs/schedule.zip` and `/world/` take no parameters, and `/gtfs/tods.zip` takes only `date` ([the TODS export](#the-tods-export)). A `profile` query parameter there is ignored like any unknown parameter, and the cookie is not read.

### Version

`/version` takes `profile` and `seed` as the realtime paths do (query, prefix or cookie for the profile), checked in that order, and ignores other parameters. Its body:

| Field | Type | Value |
|---|---|---|
| `feed_version` | string | The schedule's `feed_version` |
| `service_version` | string | The version of the `null-island` package |
| `profile` | string | The resolved profile, in canonical form |
| `profile_source` | string | `query`, `path`, `cookie` or `default` |
| `seed` | integer | The resolved seed |
| `default_profile` | string | The default profile |
| `profiles` | [string] | The named profiles, sorted |
| `factors` | [string] | The factors this build knows, sorted: the rule factors and the disruption records a profile can name ([how profiles pick factors](../behaviors/disruption.md#how-profiles-pick-factors)) |
| `named_profiles` | object | Each named profile's committed definition ([dated entries](../behaviors/determinism.md#dated-entries)): the profile's name to `{"pinned_seed": integer, "entries": [{"factor": string, "settings": {name: string}, "start": "YYYY-MM-DD" or null, "end": "YYYY-MM-DD" or null}]}`, the rule factors' entries in their committed order, then the profile's disruption records in id order, each with its effective start and its end |

## Response

- `200` with the body above.
- `400` with `application/json` `{"error": "bad_parameter", "parameter": name, "message": text}` when a parameter is malformed or out of range, when `speed` is given without `from`, or when `at` falls outside the calendar range.
- `400` with `{"error": "bad_parameter", "parameter": "profile", "source": source, "message": text}` when the profile breaks the [grammar](../behaviors/determinism.md#grammar) or its rules, including a factor setting outside its range (`dwell-scatter:scale=3`), or is given both in the query and in the path. `source` is `query`, `path` or `cookie`, whichever held the bad profile.
- `400` with `{"error": "unknown_factor", "parameter": "profile", "source": source, "name": name, "message": text, "profiles": [string], "factors": [string]}` when the profile names something that is neither a named profile nor a known factor. `profiles` and `factors` list what this build knows, as in `/version`.
- `404` with `{"error": "not_found"}` for an unknown path.
- `405` with `{"error": "method_not_allowed"}` and `Allow: GET, HEAD` for any method other than `GET` and `HEAD`, on any path.

Every response carries `Access-Control-Allow-Origin: *` and `Access-Control-Expose-Headers: ETag, Null-Island-Profile, Null-Island-Profile-Source, Null-Island-Seed`, so a page on another origin can read what produced a response.

### What produced the response

Every `200` from a profiled endpoint carries:

| Header | Value |
|---|---|
| `Null-Island-Profile` | The resolved profile, in canonical form |
| `Null-Island-Profile-Source` | `query`, `path`, `cookie` or `default` |
| `Null-Island-Seed` | The resolved seed, in decimal |

So any response can be reproduced from its URL and these headers, whatever chose the profile.

## Notes

### Caching

- `/gtfs-rt/` responses whose time depends on `now` carry `Cache-Control: public, max-age=<s>`, where `<s>` is the whole number of real seconds until the next update step (the simulated seconds to it divided by the speed, which is 1 without `speed`), rounded down, at least 0.
- `/gtfs-rt/` responses for a fixed `at` without `speed`, or with `speed=0` and the `from` it requires, never change for a build and carry `Cache-Control: public, max-age=86400` and an `ETag` made from the feed version, the parameters and `t`: `"<feed_version>-<service_version>-<feed>-<profile>-<seed>-<format>-<t>"`, where `<feed>` is the last part of the path, `<profile>` the resolved profile in canonical form, `<seed>` the resolved seed and `<format>` `pb` or `json`. The service version is in it because a new build of the code with the same world can answer differently. VehiclePositions with the [non-revenue flag](#the-non-revenue-flag) adds `-non_revenue` after `<format>`: `"<feed_version>-<service_version>-vehicle-positions-<profile>-<seed>-<format>-non_revenue-<t>"`. No other `ETag` names the flag.
- A response with an explicit profile (query or prefix) is cached by the rules above and nothing else: the prefix and the query parameter are part of the URL that caches key on.
- A profiled response without an explicit profile could differ by the cookie, so it carries `Vary: Cookie`. When the cookie chose the profile, its `Cache-Control` is `private` in place of `public`, with the same `max-age`, so no shared cache keeps it. When no cookie was sent and the default profile answered, it stays `public`: a shared cache keys it on the absent cookie through `Vary`.
- `/version` carries no `Cache-Control`, and carries `Vary: Cookie` when the URL names no profile.
- `/gtfs/schedule.zip` and `/world/` files carry an `ETag` of the feed version and `Cache-Control: public, max-age=300`. `/gtfs/tods.zip` carries its own ([the TODS export](#the-tods-export)).
- The viewer page is always revalidated, and its files are addressed by content and cached forever. So a reload after a deploy runs the new viewer at once:
  - The page (`/`, `/p/<profile>/` and `/p/<profile>`) carries an `ETag` of its bytes and `Cache-Control: no-cache`, so a browser checks it on every load.
  - The page addresses every file it loads from `/viewer/` as `/viewer/<file>?v=<version>`, where `<version>` is the first 12 hex digits of the SHA-256 of the file's bytes, computed once when the service starts. A changed file has a changed address. The map label glyphs share one version, made from all of them, because the map library builds their addresses from one template.
  - A request for a `/viewer/` file whose `v` is the current version carries `Cache-Control: public, max-age=31536000, immutable`.
  - A request with no `v`, or with any other `v`, still answers `200` with the current bytes and `Cache-Control: public, max-age=300`, so a page loaded before a deploy keeps working. An old version is never a `404`.
  - Every `/viewer/` file also carries an `ETag` of its bytes. These rules do not change the caching of the feeds or the world files above.
- The page, `/viewer/` and `/world/` responses, and every `200` from the three `/gtfs-rt/` paths, also carry `Vary: Accept-Encoding` ([Compression](#compression)). A feed response that varies by the cookie carries `Vary: Cookie, Accept-Encoding`.

### Compression

The viewer page, every `/viewer/` file, every `/world/` file and the three GTFS Realtime feeds, in protobuf and JSON, are sent compressed with gzip to a client that accepts it, so a phone downloads a fraction of the bytes. Before this, on 2026-12-15, a phone downloaded the base map at 268,885 bytes, the buildings at 447,804 and MapLibre at 1,058,059, exactly as stored. Under `realistic` on a weekday at 08:01, TripUpdates was 151,401 bytes and VehiclePositions 13,578, also as computed.

- A response is compressed when the request's `Accept-Encoding` accepts `gzip` (a `q` of 0 refuses it), its status is `200`, its body is at least 1,024 bytes and its type is HTML, CSS, JavaScript, JSON, GeoJSON, plain text or protobuf (the map's glyphs and the feeds). It then carries `Content-Encoding: gzip` and the compressed `Content-Length`.
- Every `200` on those paths carries `Vary: Accept-Encoding`, compressed or not, so a shared cache keys on it. A small body, such as an empty Alerts feed, carries it too.
- The compressed bytes are the same every time for the same body (no file name and no time in the gzip header).
- The page, `/viewer/` and `/world/` bodies are fixed for the life of the service. Each is compressed once at level 9 and kept.
- A feed body changes every update step, so it is compressed at level 6 and kept in its own cache of the 64 most recently sent feed bodies, beside the feed cache of the same size. Clients that read the same feed at the same step share one compression. Level 6 makes TripUpdates about a sixth of its size in about 5 ms. Level 9 makes it 8% smaller again for five times the time ([compressed-feeds](../../plans/compressed-feeds.md)).
- The decoded bytes are exactly the bytes sent without compression. A client that sends no `Accept-Encoding`, or refuses gzip, gets the bytes and headers it got before, but for `Vary`.
- The `ETag` and `Cache-Control` stay as [Caching](#caching) says. The `ETag` names the content, not its encoding, so the compressed and the plain response of one feed at one fixed moment carry the same `ETag`. The service never answers a conditional request with `304`: a request with `If-None-Match` gets the `200` and the full body it would get without it. So no validator is reused across encodings.
- A `HEAD` carries the headers its `GET` would, the encoding and the length included.
- `/version`, `/healthz`, error bodies, `/gtfs/schedule.zip` and `/gtfs/tods.zip` are sent as they are. A zip is already compressed.

### Statelessness

Any replica answers any request the same way. The service holds no sessions, writes nothing and calls nothing. Every request is computed from the build data in the image, the URL, the profile cookie when the URL names no profile, and, when needed, `now`.

## Planned endpoints

Endpoints that are designed and not yet served. Nothing in the [endpoint table](#endpoint) depends on them.

### Ground truth

Planned with [traffic](../behaviors/traffic.md#ground-truth) (plan `traffic-truth`, [decision 4](../behaviors/traffic.md#decisions)). They are not served yet: until that plan is built, each of these paths is a `404` like any unknown path. When built, they are profiled endpoints, served only under the profile prefix, so a truth file always names the profile it is the truth of. Each takes `date=YYYY-MM-DD`, a service date in the calendar range, and the `seed` parameter. Each is a function of the build, the profile, the seed and the service date. Each carries the realtime `ETag` scheme, with `feed_version` and the service version, so a truth file and a feed from one build always agree. Past dates follow the same frozen-history rules as the feeds.

| Path | Content type | Holds |
|---|---|---|
| `/p/<profile>/truth/streets.geojson` | `application/geo+json` | Every segment with a bus on it, in canonical form: id, road, class, length, and per period its running speed, its travel speed with expected waits, its slowdown range and frequency, and the record that set it |
| `/p/<profile>/truth/signals.csv` | `text/csv` | One row per intersection and period: id, position, frequency, `low_s`, `high_s`, expected wait, the record that set it |
| `/p/<profile>/truth/waits.csv` | `text/csv` | One row per realised mid-trip pass: trip id, start date, vehicle id, intersection id, pass, arrival at the stop line in Unix seconds, wait |
| `/p/<profile>/truth/vehicle?at=&vehicle=` | `application/json` | One vehicle's exact state at a moment: segment, distance, running, held or dwelling, exact speed, and its lateness so far split into running, waits and dwell |

`vehicle` takes the time parameters of the feeds, with `at` required, and a vehicle id from VehiclePositions. A wrong date, time or vehicle is a `400`.

## Principles

**Inherited**
- [Deterministic](../principles.md#deterministic): the clock enters only as `now` in the table above; everything else is in the URL, or for the profile alone in the cookie, and the response headers say which.
- [Display only](../principles.md#display-only): nothing here changes the world. Choosing a time and a profile is the only control a client has, and a profile changes only what the realtime feeds report.

**Local**
- **The URL is the session.** Everything that makes two clients see the same moment can be in the URL, and a URL that names its profile is answered the same with or without any cookie. The one cookie the service reads is a client's own remembered choice of profile, used only when the URL names none and always reported back in the headers. Never add server-side sessions, never set a cookie from the service, and never let a cookie override the URL.

## Open questions

1. The upper bound of `speed`, and whether negative speeds (time running backward) are useful for demos.
2. Whether the realtime paths should also accept the `.pb` suffix that some consumers expect.
3. Whether `/world/` should serve the source files or a build product tuned for the viewer, if the viewer needs one.
4. Resolved: `/p/<profile>/` serves the map viewer, which reads the feeds under the same prefix, so a viewer link carries its profile in the path ([the profile prefix](#the-profile-prefix), [map viewer](../screens/map-viewer.md#route)).
5. Whether the cookie should also be able to carry a seed.
