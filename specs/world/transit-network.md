# World: transit network

## Rule

`world/transit.geojson` holds SimTA's network: stations, bus stops and lines. Each line lists its stops in order and carries the geometry vehicles follow.

## Applies To

The world files, the validator, the GTFS Schedule build, the realtime service and the viewer.

## Details

### Feature kinds

| Kind | Geometry | Required tags | Project properties |
|---|---|---|---|
| `station` (subway) | Point | `railway=station`, `public_transport=station`, `station=subway`, `subway=yes` | `mode=subway` |
| `station` (rail) | Point | `railway=station`, `public_transport=station`, `train=yes` | `mode=rail` |
| `stop` (bus) | Point | `highway=bus_stop`, `public_transport=platform`, `bus=yes`, `route_ref` | |
| `line` | LineString | `type=route`, `route=subway` or `train` or `bus`, `ref`, `colour`; subway also `railway=subway`, rail also `railway=rail` | `mode`, `stops` |

Every feature also has `id` and `name`.

- `mode` is `subway`, `rail` or `bus`. It is a project property, set from the OSM tags and stated once so readers need not decode them.
- `stops` is the ordered list of station or stop ids the line serves. It plays the part of the member list of an OSM route relation.
- `route_ref` on a bus stop is the OSM tag: the refs of the bus lines that list the stop, joined by `;` in numeric order. It is derived data and must match the lines.
- `colour` is `#` and six lowercase hex digits.

### Line ids

`line/<mode>-<ref in lowercase>`, for example `line/subway-v`, `line/rail-r1`, `line/bus-7`. A `ref` is unique within a mode.

### Line geometry and stops

- A line's geometry is the path its vehicles follow in direction 0, from its first stop to its last.
- Every stop in `stops` lies within 3 m of the geometry, and the stops appear in order along it.
- A line whose first and last stop are the same is a **loop**. Its geometry is closed: the first and last coordinates are equal. A loop runs in one direction only.
- Every other line runs in both directions. Direction 1 follows the same geometry and stops in reverse.
- Subway and rail lines list stations. Bus lines list bus stops.
- Every station and every bus stop is served by at least one line.

### Interchanges

Two stations of different modes that serve as one interchange are separate features with the same name and are no more than 300 m apart. In the seed, `station/origin-terminal` (rail) and `station/origin-terminal-subway` (subway) are 180 m apart.

### The seed network

| Mode | Lines | Stations or stops | Notes |
|---|---|---|---|
| Subway | 2: V Vermilion (north to south), C Cerulean (west to east) | 14 stations | A plus sign crossing at City Hall, the interchange |
| Rail | 2: R1 Headway Line, R2 Epsilon Line | 9 stations, 5 per line counting the shared terminal | Both start at Origin Terminal, a transfer to the subway. R2 crosses Epsilon Bridge (about 1.2 km, 1 km over water) to Epsilon Isle. |
| Bus | 8: 1 Radius Loop, 2 North Shore, 3 South Shore, 4 Eastport, 5 Heights Shore, 6 Northeast Boulevard, 7 Downtown Circulator, 8 Epsilon Shuttle | 99 stops | Lines 1, 7 and 8 are loops. Line 8 runs on Epsilon Isle. |

Route length is about 90 km: subway 10.4, rail 13.9, bus 65.8. These counts describe the seed. They are not rules, and they change when the network grows by pull request.

## Principles

**Inherited**
- [Legible over realistic](../principles.md#legible-over-realistic): one geometry per line, both directions on it, so every trip can be traced on the map.
- [OpenStreetMap vocabulary](../principles.md#openstreetmap-vocabulary): stations, stops and routes use OSM public transport tags.

## Open questions

1. Whether an interchange should become one station feature with several modes, so that GTFS gets one parent station, instead of two features with the same name.
2. Whether direction 1 ever needs its own geometry (one-way streets, platforms on opposite sides), and if so how a line declares it.
3. Whether loops should also run in the opposite direction as a second line.
