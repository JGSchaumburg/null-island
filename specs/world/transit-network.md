# World: transit network

## Rule

SimTA's network is seven gitsheets sheets under `world/transit/` and one GeoJSON file of alignments, `world/alignments.geojson`. Stations, bus stops, lines and bus routes are one record each. The ordered stops of each line and route are one record per stop. Each line and route follows one alignment, keyed by its world id.

The file forms are in [format.md](format.md). The sheet configs in `.gitsheets/` are the machine-readable form of the tables below; if they disagree, this spec is right and the config is fixed.

## Applies To

The world records, the validator, the GTFS Schedule build, the realtime service and the viewer.

## Details

### Sheets

| Sheet | Root | Path template | One record per | World id | Feeds |
|---|---|---|---|---|---|
| `stations` | `world/transit/stations` | `${{ id }}` | subway or rail station | `station/<id>` | `stops.txt`: a parent station, and one platform per line that serves it |
| `stops` | `world/transit/stops` | `${{ id }}` | bus stop | `stop/<id>` | `stops.txt` |
| `lines` | `world/transit/lines` | `${{ id }}` | subway or rail line | `line/<id>` | `routes.txt` |
| `routes` | `world/transit/routes` | `${{ id }}` | bus route | `route/<id>` | `routes.txt` |
| `line-stations` | `world/transit/line-stations` | `${{ line }}/${{ String(sequence).padStart(3, "0") }}` | station on a line, in order | none | `stop_times.txt` (through trips), platforms in `stops.txt` |
| `route-stops` | `world/transit/route-stops` | `${{ route }}/${{ String(sequence).padStart(3, "0") }}` | stop on a bus route, in order | none | `stop_times.txt` (through trips) |
| `depots` | `world/transit/depots` | `${{ id }}` | depot | none: the depot's world id is its map feature's, `depot/<id>` | none |

So City Hall station is `world/transit/stations/city-hall.toml`, bus stop 42 is `world/transit/stops/bus-0042.toml`, the third stop of bus route 7 is `world/transit/route-stops/bus-7/030.toml`, and Waypoint Garage's record is `world/transit/depots/waypoint-garage.toml`.

The `depots` sheet keys one record by the slug of each `depot` feature in the base map. It says which routes or lines the depot serves, when operators report and sign off, and the first number of its fleet ([non-revenue movement](../behaviors/non-revenue.md#the-fleet)). It feeds no public feed: no GTFS file has a place for a depot.

Lines and routes are separate sheets because they serve different things: a line lists stations, which get platforms in GTFS; a route lists bus stops. Both become rows of `routes.txt`.

### Fields

Every sheet's schema sets `additionalProperties = false`: a field not listed here is rejected on write.

**`stations`**

| Field | Type | Required | Rule | GTFS |
|---|---|---|---|---|
| `id` | string | yes | slug, `^[a-z0-9][a-z0-9-]*$` | `stop_id` = `station/<id>` |
| `name` | string | yes | not empty | `stop_name` |
| `mode` | string | yes | `subway` or `rail` | which lines may list it |
| `lat` | number | yes | -0.1 to 0.1, 5 decimals | `stop_lat` |
| `lon` | number | yes | -0.1 to 0.1, 5 decimals | `stop_lon` |
| `tags` | table | yes | OSM tags, below | none |

**`stops`**

| Field | Type | Required | Rule | GTFS |
|---|---|---|---|---|
| `id` | string | yes | `^bus-[0-9]{4}$` | `stop_id` = `stop/<id>` |
| `name` | string | yes | not empty, unique among stops | `stop_name` |
| `lat`, `lon` | number | yes | as for stations | `stop_lat`, `stop_lon` |
| `tags` | table | yes | OSM tags, below | none |

**`lines`**

| Field | Type | Required | Rule | GTFS |
|---|---|---|---|---|
| `id` | string | yes | `<mode>-<ref in lowercase>`, for example `subway-v`, `rail-r1` | `route_id` = `line/<id>` |
| `mode` | string | yes | `subway` or `rail` | `route_type` from the mode ([service.md](service.md#fields)) |
| `ref` | string | yes | `^[0-9A-Z]+$`, unique within the mode | `route_short_name` |
| `name` | string | yes | not empty | `route_long_name` |
| `colour` | string | yes | `#` and six lowercase hex digits | `route_color` |
| `tags` | table | yes | OSM tags, below | none |

**`routes`**

| Field | Type | Required | Rule | GTFS |
|---|---|---|---|---|
| `id` | string | yes | `bus-<ref in lowercase>`, for example `bus-7` | `route_id` = `route/<id>` |
| `ref` | string | yes | `^[0-9A-Z]+$`, unique among routes | `route_short_name` |
| `name` | string | yes | not empty | `route_long_name` |
| `colour` | string | yes | `#` and six lowercase hex digits | `route_color` |
| `tags` | table | yes | OSM tags, below | none |

A route's mode is always `bus`.

**`line-stations`** and **`route-stops`**

| Field | Type | Required | Rule | GTFS |
|---|---|---|---|---|
| `line` or `route` | string | yes | the id of a record in `lines` or `routes` | `trip.route_id` |
| `sequence` | integer | yes | 1 to 999, unique within the line or route | the order of `stop_times` rows |
| `station` or `stop` | string | yes | the id of a record in `stations` or `stops` | `stop_times.stop_id` (a station's platform for lines) |
| `run_time_s` | integer | no | at least 1; not on the last record | overrides the running time to the next stop ([service.md](service.md#stop-times)) |

Records are ordered by `sequence`, not by file name. Sequences are written in steps of 10 (10, 20, 30) so a stop can be added between two others without renumbering. The template pads the sequence to three digits so the files list in order.

**`depots`**

| Field | Type | Required | Rule |
|---|---|---|---|
| `id` | string | yes | slug, `^[a-z0-9][a-z0-9-]*$`; the slug of a `depot` feature in the base map |
| `serves` | array of strings | yes | at least one id of a record in `lines` (a rail or subway yard) or `routes` (a bus depot), once each |
| `report_s` | integer | yes | 0 or more: seconds from an operator's report to the pull-out |
| `sign_off_s` | integer | yes | 0 or more: seconds from the pull-in's arrival to the operator's sign-off |
| `first_unit` | integer | yes | 1 or more: the number of the depot's first unit |
| `reverse_s` | integer | no | 0 or more, on a rail or subway yard only: seconds a train stands where its deadhead reverses, while the driver changes ends ([the vehicle day](../behaviors/non-revenue.md#the-vehicle-day)). Without it, 0. Both yards have 300, a starting value for the owner to adjust |

The record holds no fleet size and no name. The fleet follows from the blocks, and the name and capacity are on the map feature ([the fleet](../behaviors/non-revenue.md#the-fleet)). Rules [M21 to M23](validation.md#map) check the records against the map and the schedule.

### OSM tags

Stations, stops, lines and routes keep their OpenStreetMap tags in a `tags` table. `name`, `ref` and `colour` are OSM tags too, but they are also read by the build, so they are named fields and are not repeated in `tags`. An OSM export writes `tags` plus `name`, `ref` and `colour`, unchanged.

A table rather than named fields, because the tags are OSM's vocabulary, not this project's: a table keeps them together, keeps their OSM spelling (including keys like `public_transport`), and lets the schema list exactly the allowed keys and values.

| Sheet | Allowed tags and values |
|---|---|
| `stations`, `mode = "subway"` | `railway = "station"`, `public_transport = "station"`, `station = "subway"`, `subway = "yes"` |
| `stations`, `mode = "rail"` | `railway = "station"`, `public_transport = "station"`, `train = "yes"` |
| `stops` | `highway = "bus_stop"`, `public_transport = "platform"`, `bus = "yes"`, `route_ref` |
| `lines`, `mode = "subway"` | `type = "route"`, `route = "subway"`, `railway = "subway"` |
| `lines`, `mode = "rail"` | `type = "route"`, `route = "train"`, `railway = "rail"` |
| `routes` | `type = "route"`, `route = "bus"` |

The schema allows the union of a sheet's rows. The validator checks that a station's or line's tags match its mode exactly.

`route_ref` on a bus stop is the OSM tag: the refs of the routes that list the stop, joined by `;` in numeric order. It is derived data, kept so the stop record is a complete OSM node, and it must match the routes.

### Alignments

`world/alignments.geojson` holds one LineString feature per line and route, in the canonical GeoJSON form of [format.md](format.md#canonical-geojson-form).

| Kind | Id | Geometry | Properties |
|---|---|---|---|
| `line` | `line/<line id>`, for example `line/subway-v` | LineString | `id` only |
| `route` | `route/<route id>`, for example `route/bus-7` | LineString | `id` only |

The alignment carries geometry only. Name, colour and everything else are in the record.

- Every line and route has exactly one alignment, and every alignment has a line or route.
- An alignment is the path vehicles follow in direction 0, from the first stop to the last.
- Every station or stop in the stop list lies within 3 m of the alignment, and they appear in `sequence` order along it.
- A line or route whose first and last stop are the same is a **loop**. Its alignment is closed: the first and last coordinates are equal. A loop runs in one direction only.
- Every other line or route runs in both directions. Direction 1 follows the same alignment and stops in reverse.
- Lines list stations of their own mode. Routes list bus stops.
- A bus alignment runs along streets: every edge of it lies within 2 m of one road ([T3](validation.md#streets)), so it can be matched to [street segments](streets.md#matching-a-path-to-the-streets). Every bus stop lies within 5 m of a road ([T4](validation.md#streets)).
- Every station and every bus stop is served by at least one line or route.
- The rail bridge in the base map carries an alignment: its `carries` tag names the alignment id, `line/rail-r2` in the seed ([base-map.md](base-map.md)).

### Interchanges

Two stations of different modes that serve as one interchange are separate records with the same name and are no more than 300 m apart. In the seed, `station/origin-terminal` (rail) and `station/origin-terminal-subway` (subway) are 180 m apart.

### The seed network

| Mode | Lines or routes | Stations or stops | Notes |
|---|---|---|---|
| Subway | 2: V Vermilion (north to south), C Cerulean (west to east) | 14 stations | A plus sign crossing at City Hall, the interchange |
| Rail | 2: R1 Headway Line, R2 Epsilon Line | 9 stations, 5 per line counting the shared terminal | Both start at Origin Terminal, a transfer to the subway. R2 crosses Epsilon Bridge (about 1.2 km, 1 km over water) to Epsilon Isle. |
| Bus | 11: 1 Radius Loop, 2 North Shore, 3 South Shore, 4 Eastport, 5 Heights Shore, 6 Northeast Boulevard, 7 Downtown Circulator, 8 Epsilon Shuttle, 9 Crosstown, 10 East Second Avenue, 11 Zero Market Connector | 115 stops | Routes 1, 7 and 8 are loops. Route 8 runs on Epsilon Isle. Routes 7, 9, 10 and 11 run on the downtown grid ([below](#downtown-bus-routes)). |

Route length is about 100 km: subway 10.4, rail 13.9, bus 75.4. These counts describe the network today. They are not rules, and they change when the network grows by pull request.

### Downtown bus routes

Four bus routes run on the downtown grid. Route 7 circles the ring of the 4th streets. Routes 9, 10 and 11, added on 2026-12-13, cross it, so that traffic on the streets has more than one route to compare ([traffic](../behaviors/traffic.md#the-test-it-enables)).

| Route | Colour | Streets | Termini | Stops | Length |
|---|---|---|---|---|---|
| 9 Crosstown | `#e8a317` amber | West 8th Avenue, North 2nd Street, East 8th Avenue | Longitude Station on West 8th Avenue and Compass Row Station on East 8th Avenue, each half a block north of Equator Street | 7 | 3,798 m |
| 10 East Second Avenue | `#3a9e48` green | North 8th Street, East 2nd Avenue | Eichler Station on North 8th Street, half a block east of Meridian Avenue, and Zero Market Station on East 2nd Avenue, 50 m from the rail station | 8 | 2,849 m |
| 11 Zero Market Connector | `#00acc1` cyan | West 8th Avenue, South 4th Street, East 2nd Avenue | Longitude Station and Zero Market Station, shared with routes 9 and 10 | 7 | 3,049 m |

- **East to west and north to south.** Route 9 crosses the grid east to west on North 2nd Street, two blocks north of Equator Street. Route 10 runs north to south on East 2nd Avenue, two blocks east of Meridian Avenue. Both are streets route 7 does not use, and both stay off Meridian Avenue and Equator Street, where the subway already runs.
- **A shared corridor.** Route 11 runs on South 4th Street from West 4th Avenue to East 2nd Avenue, six blocks, eastbound in its direction 0 as route 7 is, and serves route 7's stops `bus-0087` and `bus-0088` (South Meridian Station). Two routes on one street make segment speeds comparable across routes, and make bunching between them possible.
- **Crossings for transfers.** Routes 9 and 10 cross at right angles at the stop East 2nd Avenue & North 2nd Street (`bus-0104`). Routes 10 and 11 meet at right angles at East 2nd Avenue & South 4th Street (`bus-0112`), one block from Zero Market rail station, and both end at Zero Market Station (`bus-0113`). Routes 9 and 11 both end at Longitude Station (`bus-0100`), beside the subway station.
- **Termini.** Every terminus is a stop along a block, at least 50 m from an intersection, so a bus can lay over at the kerb. Each is beside a subway or rail station.
- **Stops** are two to three blocks apart. Route 9 has none between East 2nd and East 7th Avenue, because North 2nd Street there is the path of route 7's East 4th Avenue detour, and a stop on it would be a stop the detoured route 7 passes without serving. No new stop lies on a detour path, and none is near the West 4th Avenue detour's temporary stop.
- **Roads out of downtown.** When the routes were added, no road joined the grid to the rest of the island. Since 2026-12-14 five do: Equator Street East and West and Meridian Avenue North and South run on from Radius Road to the grid's edge, and Northeast Boulevard to its north-east corner ([streets](streets.md#roads-out-of-downtown)). Every downtown route still stays on the grid. The roads carry the downtown routes' pull-outs and pull-ins from Waypoint Garage ([depots](../behaviors/non-revenue.md#depots)).

Their service is in [service.md](service.md#the-seed-service).

Adding them added trips to every service date, past ones included, so it changed the bytes of past realtime feeds under every profile, `baseline` too. That is a deliberate change under the [world-building phase](../behaviors/determinism.md#the-world-building-phase). It is only additive: every schedule row and every realtime entity of the routes that were there before is unchanged.

## Principles

**Inherited**
- [Legible over realistic](../principles.md#legible-over-realistic): one alignment per line, both directions on it, so every trip can be traced on the map.
- [OpenStreetMap vocabulary](../principles.md#openstreetmap-vocabulary): stations, stops and routes keep OSM public transport tags, verbatim, in `tags`.

**Local**
- **One thing, one file.** Moving a stop is one record. Adding a stop to a route is one new record in its stop list. A reviewer reads the diff and sees exactly what changed.

## Open questions

1. Whether an interchange should become one station record with several modes, so that GTFS gets one parent station, instead of two records with the same name.
2. Whether direction 1 ever needs its own alignment (one-way streets, platforms on opposite sides), and if so how a line declares it.
3. Whether loops should also run in the opposite direction as a second route.
4. Whether `route_ref` should leave the stop records and be computed by the OSM export, so that changing a route never means editing its stops.
