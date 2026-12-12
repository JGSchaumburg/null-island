# World: validation

## Rule

Every change to the world files must pass every rule below. The validator checks them all, reports every failure with the feature id, and exits non-zero on any failure. CI runs it on every pull request.

## Applies To

`world/map.geojson`, `world/transit.geojson`, `world/service.yaml`.

## Details

Each rule has a stable code so reports and tests can name it.

### Form

| Code | Rule |
|---|---|
| F1 | Each GeoJSON world file is in canonical form ([format.md](format.md#canonical-geojson-form)). |
| F2 | Every id matches `<kind>/<slug>` with a known kind and a valid slug, and equals `properties.id`. |
| F3 | Ids are unique across all world files. |
| F4 | Every feature has a non-empty `name`. |
| F5 | Every feature's geometry type and tags match its kind's row in [base-map.md](base-map.md) or [transit-network.md](transit-network.md), and it has no tags the spec does not list. |
| F6 | Coordinates have at most 5 decimals and lie within -0.1 to 0.1. |
| F7 | Polygons are valid, closed, and follow the right-hand rule. |

### Map

| Code | Rule |
|---|---|
| M1 | `poi/city-hall` and `station/city-hall` are at exactly `[0,0]`. |
| M2 | Each island has a coastline equal to its exterior ring. |
| M3 | Districts on an island do not overlap by more than 1 m², and with lakes they cover the island except for at most 100 m² in all. The allowance absorbs slivers from rounding coordinates to 5 decimals. |
| M4 | Roads, parks, districts and buildings lie on land. |
| M5 | Each bridge crosses water and its `carries` names an existing line. |
| M6 | Buildings do not overlap each other, roads, or rail and bus lines. Subway lines run underground and may pass under buildings. |

### Network

| Code | Rule |
|---|---|
| N1 | Every station and bus stop is on land (inside an island and outside every lake). |
| N2 | Every line lies on land except within 10 m of a bridge that carries it. |
| N3 | Every id in a line's `stops` exists and has the right kind: stations for subway and rail, bus stops for bus. |
| N4 | Every listed stop lies within 3 m of its line, and the stops are in order along it. A loop's last stop is its first stop at the end of the geometry. |
| N5 | Every station and bus stop is served by at least one line. |
| N6 | `ref` is unique within a mode, and the line id is `line/<mode>-<ref in lowercase>`. |
| N7 | Each bus stop's `route_ref` equals the refs of the lines that list it. |
| N8 | Station names are unique within a mode. Two stations of different modes may share a name only if they are no more than 300 m apart. |
| N9 | Bus stop names are unique. |

### Service

| Code | Rule |
|---|---|
| S1 | `service.yaml` parses as the plain YAML subset and matches the shape in [service.md](service.md). |
| S2 | Every line in the network has an entry, and every entry names a line. |
| S3 | Periods do not overlap, and each headway names a known service id and period. |
| S4 | Service days cover each weekday exactly once. |
| S5 | Every `run_times` key names two consecutive stops of that line in direction 0. |

### Not rules

Counts of stations, stops and lines describe the seed. The validator may report them, but a count is never a failure.

## Principles

**Inherited**
- [One world for everyone](../principles.md#one-world-for-everyone): one bar for every contribution, checked by machine.
- [Legible over realistic](../principles.md#legible-over-realistic): rules N1 and N4 keep every stop where a reader expects it.

## Open questions

1. The tolerances (3 m for stops on lines, 10 m around bridges, 300 m for interchanges, 100 m² of district slivers) are first guesses from the seed and may need tuning.
2. Whether a minimum spacing between bus stops on a line should be a rule.
