# World: streets

## Rule

The `road` features of the base map are the island's streets. The build cuts them into **segments** and finds their **intersections**, by geometry, from `world/map.geojson` alone. Nothing about segments or intersections is stored: their ids are derived from road slugs, so the same map always gives the same ids, in the same order. Every bus route pattern and every detour path is matched to the segments it runs on and the intersections it crosses, exactly, with no guess.

The street model is what [traffic](../behaviors/traffic.md) attaches speeds and waits to. It changes no feed on its own.

## Applies To

The `road` features of `world/map.geojson`, the bus alignments in `world/alignments.geojson`, the paths of `detours` records, the validator (rules [T1 to T4 and D16](validation.md#streets)), the `null_island.streets` module, the `null-island streets` command, and `/world/streets.geojson` ([endpoints](../api/endpoints.md#endpoint)).

## Details

### What a street is

- A street is a `road` feature ([base-map.md](base-map.md#feature-kinds)). Nothing else is: a `plaza` (`highway=pedestrian`, `area=yes`), a `footway` (`highway=footway`), a bridge, a coastline or an alignment is not a street, and an `entrance` is not an intersection.
- A street is one feature from end to end. Two road features never share more than a point ([T1](validation.md#streets)). A street with two named halves is two features that meet at a point, as [base-map.md](base-map.md#rules-per-kind) says.
- A street's class is its `highway` tag: `primary`, `secondary` or `residential`.
- All distances use [the distance rule](format.md#the-distance-rule).

### Intersections

- An **intersection** is a place where two or more roads meet: they touch or cross within 1 m of each other. Where two roads meet at several points within 1 m of each other, that is one place. Where meetings of different pairs of roads lie within 1 m of each other and share a road, they are one intersection of all those roads.
- Its **id** is the slugs of its roads, sorted by their UTF-8 bytes and joined by `--`. `grid-x+3--grid-y+4` is East 3rd Avenue at North 4th Street. When the same roads meet in more than one place, the second place adds `--2`, the third `--3`, in the order of the first road's coordinates. No roads meet twice today.
- Its **point** is where the roads meet, rounded to 5 decimals. Where a road has a vertex at the meeting, that vertex is the point.
- Its **class** is the classes of its roads, one per road, sorted: `["residential", "secondary"]` where a side street crosses a 4th street.
- A road slug never contains `--` and is never digits alone ([T2](validation.md#streets)), so an intersection id is never ambiguous.

### Segments

- A **segment** is the part of one road between two consecutive intersections on it, or between an intersection and the road's end. An intersection within 1 m of a road's end is that end, so no segment is shorter than 1 m at an end.
- A road whose first and last coordinates are the same is **closed** (Radius Road, Shore Road, Epsilon Loop Road). It has no ends. Its segments run between consecutive intersections around the loop, and the one that passes its first coordinate is one segment. A closed road with no intersection is one segment.
- Its **id** is the road slug, the name of the intersection at its start and the name of the intersection at its end, joined by `/`, in the road's coordinate order. The name of an intersection here is its id without the segment's own road. A road end with no intersection is `end`. `grid-y+4/grid-x+3/grid-x+4` is North 4th Street from East 3rd to East 4th Avenue. Route 2's three segments are `meridian-avenue-north/radius-road/shore-road`, `shore-road/meridian-avenue-north/equator-street-west` and `equator-street-west/radius-road/shore-road`. Epsilon Loop Road is `epsilon-loop-road/end/end`.
- It has its road, the road's `name` and class, its **length** in metres, and the intersections at its start and end.

### Ids are derived

- Ids come from road slugs and from where roads meet. A change to anything that is not a road (a building, a stop, a district) changes no id and no segment. A change to one road changes only the segments and intersections of that road and the roads it meets.
- A new street that crosses a segment splits it in two, with two new ids. That is the right answer: the old block is now two blocks.
- Renaming a street changes no id, as for every world id ([format.md](format.md#ids)).
- Segments and intersections are listed in id order, by bytes.

### Matching a path to the streets

A **path** is a bus alignment in the direction a trip runs it, or a detour's `path` in direction 0. Every bus route pattern is matched: a pattern is a route and a direction, named by the schedule's `shape_id`, `route/<route id>/<direction>` ([shapes.txt](../feeds/gtfs-schedule.md#shapestxt)). Direction 1 is the alignment reversed. Every detour path is matched under its record id.

- Each edge of a path, between two consecutive points, lies along one road: every point of the edge is within 2 m of that road ([T3](validation.md#streets) for alignments, [D16](validation.md#disruptions) for detour paths). When more than one road holds an edge, as a very short edge at a corner can, the road nearest the edge's middle wins, then the first slug by bytes.
- The match lists, in path order, the **runs**: each segment the path runs along, whether it runs in the road's coordinate order, and where it starts and ends in metres along the path. A path that runs on through a vertex in the middle of a segment, as route 7 does on East 4th Avenue, has one run there, not two.
- It lists, in path order, the **crossings**: each intersection the path passes through or touches, with its distance along the path, the intersection's point projected onto the path. An intersection at the first or last point of a path is a crossing at its start or end. A crossing strictly inside the path, more than 1 m from either end, is **mid-trip**.
- A loop's start and end are one place, so it lists that intersection twice, at 0 and at its length.
- A **stop line** is 10 m before an intersection's point, in the direction of travel. [Traffic](../behaviors/traffic.md#a-leg-of-a-trip) holds buses there. It is planned with the motion model.
- Rail and subway alignments are not matched. They do not run on streets.

### Published

`/world/streets.geojson` holds the street model as GeoJSON in the [canonical form](format.md#canonical-geojson-form), the same under every profile:

| Feature | Id | Geometry | Properties |
|---|---|---|---|
| Intersection | `intersection/<id>` | Point | `id`, `roads` (world ids of its roads, in id order), `highway` (its class) |
| Segment | `segment/<id>` | LineString, the road's coordinates between its two ends | `id`, `road` (the road's world id), `name`, `highway`, `length_m` (one decimal), `from` and `to` (the world ids of the intersections at its start and end, left out at a road end) |

These ids name derived things. They are not world ids and appear in no world file.

The `null-island streets` command prints the counts, and with `--route` a route's runs and crossings in each direction.

### The streets today

After the 4th Street cleanup of 2026-12-13 ([decision 6](../behaviors/traffic.md#decisions)), the stadium, the university, which added footways and no road, the downtown routes 9, 10 and 11 ([transit-network.md](transit-network.md#downtown-bus-routes)) and the airport's two roads:

| Thing | Downtown grid | Outside the grid | Total |
|---|---|---|---|
| Road features | 34 grid streets: 30 `residential` and the four 4th streets, `secondary` end to end | 10: 8 `primary`, and Epsilon Loop Road and Nanosecond Way, `secondary` | 44 |
| Intersections | 289: 225 four-way, 60 where a street ends on the edge, 4 corners | 11: 10 where a road meets Radius Road or Shore Road, and Airport Way at Nanosecond Way | 300 |
| Segments | 544 blocks of about 200 m | 19, from 173 m to about 6.2 km | 563 |
| Segments with a scheduled bus on them | 75: 32 of route 7 and 43 of routes 9, 10 and 11 | 16 | 91 |
| Segments with two or more bus routes | 8: six blocks of South 4th Street (routes 7 and 11), West 8th Avenue from Equator Street to the first street north (9 and 11), East 2nd Avenue from South 4th to South 5th Street (10 and 11) | 4 | 12 |
| Segments on a detour path | 22, 15 of them with no scheduled bus | none | 22 |

The intersections by class: 225 of two `residential` streets, 60 of a `residential` and a `secondary` street, 4 of two `secondary` streets (the ring's corners), 9 of two `primary` roads, 1 of three `primary` roads (Shore Road, Northeast Boulevard and Airport Way) and 1 of a `primary` and a `secondary` road (Airport Way at Nanosecond Way).

| Route | Length | Segments | Intersections crossed mid-trip | Stops at an intersection |
|---|---|---|---|---|
| 7 Downtown Circulator (loop) | 6,403 m | 32 blocks of about 200 m on the 4th streets | 31, plus the corner where it starts and ends | 4, all at ring corners |
| 9 Crosstown | 3,798 m | 20: 16 blocks of North 2nd Street and 2 of each 8th Avenue, the first half of one of them | 19 | 5 |
| 10 East Second Avenue | 2,849 m | 15: 2 of North 8th Street, the first half of one of them, and 13 of East 2nd Avenue, the last 149 m of 199 | 14 | 6 |
| 11 Zero Market Connector | 3,049 m | 16: 5 of West 8th Avenue, the first half of one of them, 10 of South 4th Street and 149 m of one of East 2nd Avenue | 15 | 4, two of them route 7's ring corner and the crossing with route 10 |
| 2 North Shore | 8,208 m | 3: Meridian Avenue North 1,875 m, Shore Road 6,161 m, Equator Street West 173 m | 2, plus one at each terminal | 4, both mid-trip intersections among them |

Every other bus route runs on 1 to 5 segments and crosses 0 to 5 intersections. Outside downtown a segment is kilometres long, so routes 7, 9, 10 and 11 are the routes whose traffic a tool can see block by block. The downtown grid does not reach Radius Road: no road joins them, and Epsilon Loop Road is alone on Epsilon Isle. The gaps are 850 m on each axis, from the grid's edge to where Meridian Avenue North and South and Equator Street East and West begin at Radius Road, and 187 m from the grid's northeast corner to Northeast Boulevard.

The stadium and the depots changed none of this. Its site, plaza and gates are not streets ([M9](validation.md#map) keeps the site and the plaza off every road), and its corner of Equator Street East and Radius Road is the intersection `equator-street-east--radius-road`. A depot's gate is not an intersection and its yard is not a street ([depots](base-map.md#depots)): a bus deadhead joins the streets at the point on its road nearest the gate.

The university changed none of it either. Its site keeps off every road ([M9](validation.md#map)), and its footways are not streets ([M12](validation.md#map)): none is a segment, none meets a road at an intersection, and it added nothing to the counts.

The airport added two roads. Airport Way runs 916 m from the corner of Shore Road and Northeast Boulevard, continuing the boulevard, to Nanosecond Way, the kerb in front of the terminal, which it meets 85 m south-east of the kerb's middle. That corner was `northeast-boulevard--shore-road` and is now `airport-way--northeast-boulevard--shore-road`, so the three segments that meet there take new ids: Shore Road's two, which route 5 runs on, are `shore-road/equator-street-east/airport-way--northeast-boulevard` and `shore-road/airport-way--northeast-boulevard/meridian-avenue-north`, and Northeast Boulevard's, which route 6 runs on, is `northeast-boulevard/radius-road/airport-way--shore-road`. Their lengths do not change, and no record named the old ids. The new segments are Airport Way's one and Nanosecond Way's two, of 246 m and 416 m. No bus runs on them yet ([airport-buses](../../plans/airport-buses.md)). The airport's runway, taxiways and apron are not streets: they lie inside its site, which touches no road ([M9](validation.md#map), [M19](validation.md#map)).

## Principles

**Inherited**
- [One source of truth](../principles.md#one-source-of-truth): segments and intersections are derived from the map, never stored beside it.
- [Legible over realistic](../principles.md#legible-over-realistic): an id says which street and which corners, and a person can find any segment on the map from its id.
- [OpenStreetMap vocabulary](../principles.md#openstreetmap-vocabulary): streets stay OSM ways tagged by `highway`. Junctions are found from geometry, as a router would find them from shared nodes.

## Open questions

1. Whether the downtown grid should join Radius Road, so that a route can run from downtown to the rest of the island. More routes on the grid came first, on 2026-12-13.
2. Whether roads should share junction nodes in the map itself, which an OSM export would need ([base-map.md open question 2](base-map.md#open-questions)). The derived intersections give every junction's place, so an export could add the nodes.
3. The tolerances (1 m for roads to meet, 2 m for a path along a road, 5 m for a stop from a road) are first guesses from the seed.
