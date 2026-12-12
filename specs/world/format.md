# World: file format, ids and coordinates

## Rule

The world is three files under `world/`:

| File | Holds | Format |
|---|---|---|
| `world/map.geojson` | The base map ([base-map.md](base-map.md)) | GeoJSON, one feature per line |
| `world/transit.geojson` | Stations, stops and lines ([transit-network.md](transit-network.md)) | GeoJSON, one feature per line |
| `world/service.yaml` | When and how often vehicles run ([service.md](service.md)) | YAML |

These files are the only source of truth for the world. People edit them by pull request, by hand or with a tool, and every edit must leave them in the canonical form below.

## Applies To

Every reader and writer of world files: the build, the validator, the sketch tooling, and any editor script.

## Details

### Canonical GeoJSON form

A world GeoJSON file is a valid RFC 7946 FeatureCollection laid out so that a change to one feature changes one line.

- Encoding UTF-8 without a byte order mark. Line endings LF. The file ends with a newline.
- Line 1 is exactly `{"type":"FeatureCollection","features":[`.
- Then one feature per line. Every feature line but the last ends with a comma.
- The last line is exactly `]}`.
- Features are sorted by id, comparing the UTF-8 bytes.
- In a feature, keys appear in the order `type`, `id`, `properties`, `geometry`. Inside `properties` and `geometry`, and in any nested object, keys are sorted.
- No whitespace outside strings. Non-ASCII characters are written as themselves, not escaped.
- Numbers are written in plain decimal, never with an exponent, with no trailing zeros after the decimal point and no `-0`. Whole numbers have no decimal point.
- No foreign members at the collection level. The collection has no `name`, `crs` or `bbox`.

A file is canonical exactly when reading it and writing it back with these rules gives the same bytes. The validator checks this.

### Ids

Every feature has an id of the form `<kind>/<slug>`.

- `kind` is one of the kinds listed in [base-map.md](base-map.md) or [transit-network.md](transit-network.md).
- `slug` matches `[a-z0-9][a-z0-9+-]*`. It is readable: it says what the thing is, such as `station/city-hall`, `line/subway-v` or `road/radius-road`.
- Bus stops are numbered: `stop/bus-0001` and up, four digits. A new stop takes the next number never used before.
- The feature's `id` member and its `properties.id` are equal. The copy in properties is there because many tools drop the top-level id.
- Ids are stable. Renaming a feature does not change its id. An id is never reused for a different thing, even after its feature is removed.
- Ids are unique across all world files.

Ids flow through to every output unchanged. A GTFS `stop_id`, `route_id` or vehicle id can be traced to a world feature by reading it.

### Names

Every feature has a `name`. Names of places, stations and lines are provisional and may change by pull request without changing ids.

### Coordinates

- WGS84 longitude, latitude order, as RFC 7946 requires. No altitude.
- Rounded to 5 decimal places, about 1.1 m.
- Every coordinate lies within longitude and latitude -0.1 to 0.1, about 11 km from 0, 0 in each direction.
- City Hall (`poi/city-hall`) and City Hall station (`station/city-hall`) are at exactly `[0,0]`.
- Polygon rings are closed and follow the right-hand rule: exterior rings counterclockwise, holes clockwise.

### The distance rule

All distances, lengths and speeds in this project use one planar rule: one degree of longitude or latitude is 111,320 m. The distance between two points is the Euclidean distance after scaling both axes by that factor.

At the equator this is within 1 percent of the true geodesic distance across the whole island. One rule used everywhere matters more than that error: the build, the realtime service, the viewer and a person with a calculator all get the same numbers. At this scale, 0.001 degrees is 111.32 m.

### Local time

Null Island keeps UTC. The IANA time zone is `Etc/UTC`, with no daylight saving.

## Principles

**Inherited**
- [One source of truth](../principles.md#one-source-of-truth): the canonical form makes every change a reviewable line diff.
- [Legible over realistic](../principles.md#legible-over-realistic): readable ids that flow unchanged into every output, and a distance rule a person can check by hand.

## Open questions

1. Whether bus stops should move from numbered ids to readable ids, such as the stop's street and cross street, before the first published feed. Changing later breaks the stable id rule.
2. Whether the canonical form should be enforced by a formatter that rewrites files in place, in addition to the check.
