# World: base map

## Rule

`world/map.geojson` holds everything on the map that is not the transit network: land, water, districts, parks, roads, the rail bridge, named places, buildings and the stadium. Each feature is tagged the way OpenStreetMap tags the same thing, plus `id` and `name`. It stays GeoJSON in the canonical form of [format.md](format.md#canonical-geojson-form). The transit network is in gitsheets records and its alignments in `world/alignments.geojson` ([transit-network.md](transit-network.md)).

The rendered seed map is at [`docs/images/sketch-map.png`](../../docs/images/sketch-map.png).

## Applies To

`world/map.geojson`, the validator, the base map data the viewer reads, and a future OSM export.

## Details

### Feature kinds

| Kind | Geometry | Required tags | Optional tags | Seed count |
|---|---|---|---|---|
| `island` | Polygon | `place=island` | | 2 |
| `coastline` | LineString | `natural=coastline` | | 2 |
| `district` | Polygon | `place=suburb`, `landuse=residential` or `commercial` or `industrial` | `label_point` | 9 |
| `water` | Polygon | `natural=water`, `water=lake` or `strait` | `label_point` | 3 |
| `park` | Polygon | `leisure=park` | | 5 |
| `place` | Point | `place=sea` | | 1 |
| `poi` | Point | `amenity=townhall`, `townhall:type=city` | | 1 |
| `road` | LineString | `highway=primary`, `secondary` or `residential` | | 42 |
| `bridge` | LineString | `bridge=yes`, `layer=1`, `railway=rail`, `carries` | | 1 |
| `building` | Polygon | `building=*` and either `height` or `building:levels` | `roof:shape`, `building:colour` | 2 |
| `building-part` | Polygon | `building:part=yes`, `height` | `min_height`, `roof:shape`, `building:colour` | 62 |
| `stadium` | Polygon | `leisure=stadium`, `capacity`, `nearest_station` | | 1 |
| `pitch` | Polygon | `leisure=pitch`, `sport` | | 1 |
| `plaza` | Polygon | `highway=pedestrian`, `area=yes` | | 1 |
| `entrance` | Point | `entrance=main` or `yes` | `ref` | 4 |

Every feature also has `id` and `name`. Tags not in this table are not allowed until this spec lists them.

### Tags that are not OSM tags

| Property | On | Meaning |
|---|---|---|
| `id` | every feature | Copy of the feature id ([format.md](format.md#ids)). |
| `label_point` | `district`, `water` | `[lon, lat]` where a map should put the label, when the centroid is a poor spot. |
| `carries` | `bridge` | The id of the alignment the bridge carries, such as `line/rail-r2` ([transit-network.md](transit-network.md#alignments)). |
| `nearest_station` | `stadium` | The world id of the station nearest the stadium's building, such as `station/easting`. Event-day modelling reads it to know where the crowd boards. |

An OSM export drops these four.

### Rules per kind

- **Islands.** The land is the union of all `island` polygons minus every `water=lake` polygon. Every island has a `coastline` feature whose coordinates are the island's exterior ring, counterclockwise, so land is on the left as in OSM.
- **Districts** tile each island: they do not overlap, and together with the lakes they cover the island. Each district lies within one island.
- **Water.** Lakes lie inside an island. Straits and the sea lie outside all islands.
- **Roads** lie on land. A road is one named way from end to end. A street with two named halves is two features. Two roads never share more than a point ([T1](validation.md#streets)), so a stretch of street is one feature with one class. The build derives segments and intersections from roads ([streets](streets.md)).
- **Bridges** cross water and are the only place an alignment may leave land.
- **Buildings** lie on land, inside one district, and do not overlap each other, roads, or rail and bus alignments, so each stands inside one block. Subway alignments run underground and may pass under them. Height is in metres. Where only `building:levels` is given, height is 3 m per level. `building:colour` is a colour as `#rrggbb`.
- **Building parts.** A building with more than one height is drawn in parts, as in OpenStreetMap's Simple 3D Buildings. The `building` feature is the outline: it carries the name and the full height. Each `building-part` is one block of it, standing from `min_height` (0 when absent) to `height`. A part's slug is its building's slug, a hyphen and a word for the part, so `building-part/city-hall-tower-clock` belongs to `building/city-hall`. A part lies inside its building, and its height is no more than its building's. Two parts of one building may cover the same ground only if one starts at or above the height where the other ends, so stacked parts never share a face. A map draws a building with parts by its parts alone.

### Stadiums

A stadium is a venue for events that draw a crowd. It is drawn as OpenStreetMap draws one:

- **The site** is a `stadium` feature, `leisure=stadium`: the whole venue, its building and the paved ground around it. It carries the venue's name, its seated `capacity` as a whole number, and `nearest_station`. It touches no road and no rail or bus alignment, so closing a street beside it is a choice an event makes, not something the map has already done.
- **The building** is a `building` with `building=stadium`, drawn in parts. Its outline is the bowl's outer edge with the open centre as a hole. Its parts are the tiers of seating, stepping up from the open centre, a roof over the stands, and the gates.
- **The pitch** is a `pitch` feature, `leisure=pitch` with `sport`, inside the site and open to the sky: under no building or part.
- **The plaza** is a `plaza` feature, `highway=pedestrian` and `area=yes`: the paved apron between the building and the streets, where a crowd gathers and queues. It lies inside the site, with the building's outline as a hole.
- **Entrances** are `entrance` points, `entrance=main` for a public gate and `entrance=yes` for any other door, each on its building's outline, with the gate's letter as `ref`. A stadium has at least four, and the main gates face the nearest station and bus stops.

A stadium is a landmark, drawn by a small committed script like City Hall. The provisional building generator leaves it alone, as it does any block with a base-map building.

### The seed

The seed is the compact grid layout. A roughly round main island about 10 km across has a 200 m street grid downtown, 34 grid streets in all. A second, smaller island, Epsilon Isle, lies to the southwest across Epsilon Sound. The four 4th streets, 800 m out from Meridian Avenue and Equator Street, are `secondary` from end to end, the ring route 7 runs on. The other grid streets are `residential`. A ring road (Radius Road) circles City Hall at about 2.45 km and a shore road follows the coast. Zero Lake sits in the east. The seed has two buildings. Null Island City Hall is a courtyard block with a clock tower, drawn in parts, on the block southeast of the City Hall station. Its tower faces Jarvus Square across Equator Street. Nil-Nil Stadium stands on open land in Eastport, in the corner of Equator Street East and Radius Road, beside Easting station. Everywhere else downtown the viewer draws a provisional generated set that is not part of the world ([map-viewer.md](../screens/map-viewer.md#buildings)).

Grid streets are numbered out from Meridian Avenue and Equator Street, except where a street carries a name instead. A renamed street keeps its id.

### Named places

| Name | Id | Where | About |
|---|---|---|---|
| Jarvus Square | `park/jarvus-square` | The block northeast of City Hall | The civic square, named for Jarvus, who keep the island's maps. |
| Continuous GTFS Way | `road/grid-y+1` | The first street north of Equator Street, along the square's north side | Named for keeping the timetables current. |
| John Levin Boulevard | `road/grid-x+1` | The first avenue east of Meridian Avenue, along the square's east side | A boulevard named in honor of John Levin. |
| Soo Street | `road/grid-y-1` | The first street south of Equator Street | A downtown street. |
| Transit Lake | `water/transit-lake` | Transfer Hill, inside the district | The island's second lake, after Zero Lake. |
| Null Island City Hall | `building/city-hall` | The block southeast of City Hall station, across Equator Street from Jarvus Square | The seat of the city: a courtyard block with a clock tower, the tallest thing downtown. |
| Nil-Nil Stadium | `stadium/eastport-stadium` | Eastport, south of Equator Street East and east of Radius Road, beside Easting station | The city's stadium, 32,000 seats. A goalless draw, and the island's coordinates. |

No stop, station, line, route or headsign takes its name from these.

## Principles

**Inherited**
- [OpenStreetMap vocabulary](../principles.md#openstreetmap-vocabulary): OSM tags first, invented properties only when listed here.
- [One world for everyone](../principles.md#one-world-for-everyone): new kinds and tags arrive by changing this spec, then the data.

## Open questions

1. How buildings get into the base map: drawn by hand, or produced by a committed generator whose output is committed as source. Either way they must be reviewable and stable. Null Island City Hall is drawn by a small committed script, [`tools/world/city_hall.py`](../../tools/world/city_hall.py), and Nil-Nil Stadium by [`tools/world/stadium.py`](../../tools/world/stadium.py), each with its output committed in `world/map.geojson`; that answers it for landmarks, not for the rest of downtown. The viewer's provisional buildings are a stopgap, not an answer to this question.
2. Whether roads need more OSM detail (`oneway`, `lanes`, `maxspeed`, junction nodes shared between ways) before an OSM export is useful to routers. The [street model](streets.md) derives every junction's place, so shared nodes could be added from it.
3. Whether districts should use `place=neighbourhood` for the downtown blocks and `place=suburb` only for outer districts.
