# World: base map

## Rule

`world/map.geojson` holds everything on the map that is not the transit network: land, water, districts, parks, roads, the rail bridge, named places, buildings, the stadium and its parking, the university, the depots and the airport. Each feature is tagged the way OpenStreetMap tags the same thing, plus `id` and `name`. It stays GeoJSON in the canonical form of [format.md](format.md#canonical-geojson-form). The transit network is in gitsheets records and its alignments in `world/alignments.geojson` ([transit-network.md](transit-network.md)).

The rendered seed map is at [`docs/images/sketch-map.png`](../../docs/images/sketch-map.png).

## Applies To

`world/map.geojson`, the validator, the base map data the viewer reads, and a future OSM export.

## Details

### Feature kinds

| Kind | Geometry | Required tags | Optional tags | Seed count |
|---|---|---|---|---|
| `island` | Polygon | `place=island` | | 2 |
| `coastline` | LineString | `natural=coastline` | | 2 |
| `district` | Polygon | `place=suburb`, `landuse=residential` or `commercial` or `industrial` | `label_point` | 10 |
| `water` | Polygon | `natural=water`, `water=lake` or `strait` | `label_point` | 3 |
| `park` | Polygon | `leisure=park` | | 14 |
| `place` | Point | `place=sea` | | 1 |
| `poi` | Point | `amenity=townhall`, `townhall:type=city` | | 1 |
| `road` | LineString | `highway=primary`, `secondary` or `residential` | `embankment=yes` on a causeway | 70 |
| `bridge` | LineString | `bridge=yes`, `layer=1`, `railway=rail`, `carries` | | 1 |
| `building` | Polygon | `building=*` and either `height` or `building:levels` | `roof:shape`, `building:colour`, in a depot `amenity`, `access`, `bus`, `railway`, and on an airport terminal `aeroway=terminal` | 28 |
| `building-part` | Polygon | `building:part=yes`, `height` | `min_height`, `roof:shape`, `building:colour` | 116 |
| `stadium` | Polygon | `leisure=stadium`, `capacity`, `nearest_station` | | 1 |
| `university` | Polygon | `amenity=university`, `short_name`, `nearest_station`, `demand:students`, `demand:staff` | `demand:beds` | 1 |
| `pitch` | Polygon | `leisure=pitch`, `sport` | | 2 |
| `plaza` | Polygon | `highway=pedestrian`, `area=yes` | | 1 |
| `footway` | LineString | `highway=footway` | | 9 |
| `entrance` | Point | `entrance=main` or `yes` | `ref` | 13 |
| `parking` | Polygon | `amenity=parking`, `parking=surface`, `access=yes`, `customers`, `permissive` or `private`, `capacity` | `ref` | 7 |
| `depot` | Polygon | `depot=bus` with `landuse=industrial` and `industrial=depot`, or `depot=train` or `subway` with `landuse=railway`, and `capacity` | | 4 |
| `parking-space` | Polygon | `amenity=parking_space`, `access=private` | | 96 |
| `gate` | Point | `barrier=gate`, `access=private` | | 3 |
| `track` | LineString | `railway=rail` or `subway`, `service=yard` | `joins`, `tunnel=yes` with `layer=-1` | 28 |
| `aerodrome` | Polygon | `aeroway=aerodrome`, `iata`, `demand:passengers_year`, `demand:passengers_day` | `aerodrome:type`, `nearest_station` | 1 |
| `runway` | LineString | `aeroway=runway`, `ref`, `surface`, `width` | | 1 |
| `taxiway` | LineString | `aeroway=taxiway`, `width` | `ref`, `surface` | 6 |
| `apron` | Polygon | `aeroway=apron` | `surface` | 1 |
| `boarding-gate` | Point | `aeroway=gate`, `ref` | | 16 |
| `level-crossing` | Point | `railway=level_crossing` | | 32 |

Every feature also has `id` and `name`. Tags not in this table are not allowed until this spec lists them.

### Tags that are not OSM tags

| Property | On | Meaning |
|---|---|---|
| `id` | every feature | Copy of the feature id ([format.md](format.md#ids)). |
| `label_point` | `district`, `water` | `[lon, lat]` where a map should put the label, when the centroid is a poor spot. |
| `carries` | `bridge` | The id of the alignment the bridge carries, such as `line/rail-r2` ([transit-network.md](transit-network.md#alignments)). |
| `nearest_station` | `stadium`, `university`, `aerodrome` | The world id of the station nearest the venue's main entrances, the station it faces, such as `station/easting`. Event-day and term-time modelling read it to know where the crowd boards. An airport names it once a station serves it ([M11](validation.md#map)). |
| `demand:students` | `university` | Students enrolled, a whole number. Later demand modelling reads it. |
| `demand:staff` | `university` | Staff, academic and other, a whole number. |
| `demand:beds` | `university` | Beds in the residence halls, a whole number. Students who live on campus make no trip to reach it. |
| `joins` | `track` | The id of the alignment a depot's lead joins, such as `line/rail-r1` ([depots](#depots)). A track with `joins` is a lead. |
| `demand:passengers_year` | `aerodrome` | Passengers through the airport in a year, arriving and departing, a whole number. |
| `demand:passengers_day` | `aerodrome` | Passengers through the airport on an average day, a whole number. Later demand modelling reads it. |

The `demand:` keys are this map's own namespace, not OpenStreetMap's: OSM has no agreed key for a university's enrolment or an airport's passengers. An OSM export drops `id`, `label_point`, `carries`, `nearest_station`, `joins` and every `demand:` key.

### Rules per kind

- **Islands.** The land is the union of all `island` polygons minus every `water=lake` polygon. Every island has a `coastline` feature whose coordinates are the island's exterior ring, counterclockwise, so land is on the left as in OSM.
- **Changing the coastline.** Land is added or taken away by changing an island's exterior ring, and its `coastline` changes with it in the same commit, to the same coordinates ([M2](validation.md#map)). The changed stretch is replaced in place: the ring keeps its first point and every point outside the stretch, so the diff shows only the shore that moved. The districts still tile the land ([M3](validation.md#map)): new land becomes a district of its own, or part of one beside it, and an old district's outline does not change unless its land does. A strait and a sea's label stay off land and every `label_point` stays inside its own feature ([M20](validation.md#map)). Every coordinate stays inside the world's bounds ([F6](validation.md#form)).
- **Districts** tile each island: they do not overlap, and together with the lakes they cover the island. Each district lies within one island.
- **Water.** Lakes lie inside an island. Straits and the sea lie outside all islands.
- **Roads** lie on land, except a causeway. A road is one named way from end to end. The roads on one island form one network ([T8](validation.md#streets)): the five roads out of downtown join the grid to the ring ([streets](streets.md#roads-out-of-downtown)), written by [`tools/world/roads.py`](../../tools/world/roads.py), and the grid itself reaches the ring on every line ([the grid to the ring](streets.md#the-grid-to-the-ring)), written by [`tools/world/grid.py`](../../tools/world/grid.py). A street with two named halves is two features. Two roads never share more than a point ([T1](validation.md#streets)), so a stretch of street is one feature with one class. The build derives segments and intersections from roads ([streets](streets.md)).
- **Footways** are paths for people on foot, `highway=footway`. A footway is not a street: the street model reads only `road` features ([streets](streets.md#what-a-street-is)), so a footway is never a segment, never meets a road at an intersection and never carries a bus. A footway may cross a street but never runs along one, and it passes through no building ([M12](validation.md#map)).
- **Causeways.** A road may cross a lake on a causeway, a road raised on an embankment across the water, as Maeve's Crossing crosses Zero Lake ([streets off the grid](streets.md#streets-off-the-grid)). It is tagged as OpenStreetMap tags a way on an embankment, `embankment=yes`, OSM's tag for a road "raised onto an embankment", which OSM calls a causeway where it crosses water. It is not a bridge: no `bridge` or `layer` tag, since water does not pass under it. A causeway lies on its island, lakes and all, ends on land at both ends, and crosses a lake; it never crosses a strait or the sea ([M4](validation.md#map)). It is a road like any other in the street model ([streets](streets.md#what-a-street-is)), and a map draws it over the lake.
- **Bridges** cross water and are the only place an alignment may leave land.
- **Buildings** lie on land, inside one district, and do not overlap each other, roads, or rail and bus alignments, so each stands inside one block. Subway alignments run underground and may pass under them. Height is in metres. Where only `building:levels` is given, height is 3 m per level. `building:colour` is a colour as `#rrggbb`.
- **Building parts.** A building with more than one height is drawn in parts, as in OpenStreetMap's Simple 3D Buildings. The `building` feature is the outline: it carries the name and the full height. Each `building-part` is one block of it, standing from `min_height` (0 when absent) to `height`. A part's slug is its building's slug, a hyphen and a word for the part, so `building-part/city-hall-tower-clock` belongs to `building/city-hall`. A part lies inside its building, and its height is no more than its building's. Two parts of one building may cover the same ground only if one starts at or above the height where the other ends, so stacked parts never share a face. A map draws a building with parts by its parts alone.

### Venue sites

A venue is a place that draws a crowd to one spot: a stadium, a university or an airport. Its **site** is one polygon, a `stadium`, `university` or `aerodrome` feature, that holds the venue's ground. A site names the station its main entrances face as `nearest_station` ([M11](validation.md#map)). It touches no road and no rail or bus alignment ([M9](validation.md#map)), so closing a street beside it is a choice an event makes, not something the map has already done. Every feature whose slug is the site's slug, or begins with it and a hyphen, belongs to the venue and lies inside the site: its buildings, parts, greens, pitch, plaza, footways, entrances, runways, taxiways, aprons and gates ([M13](validation.md#map)). That shared prefix is also how the venue's script finds its own features to replace them.

### Stadiums

A stadium is a venue for events that draw a crowd. It is drawn as OpenStreetMap draws one:

- **The site** is a `stadium` feature, `leisure=stadium`: the whole venue, its building and the paved ground around it. It carries the venue's name, its seated `capacity` as a whole number, and `nearest_station`.
- **The building** is a `building` with `building=stadium`, drawn in parts. Its outline is the bowl's outer edge with the open centre as a hole. Its parts are the tiers of seating, stepping up from the open centre, a roof over the stands, and the gates.
- **The pitch** is a `pitch` feature, `leisure=pitch` with `sport`, inside the site and open to the sky: under no building or part.
- **The plaza** is a `plaza` feature, `highway=pedestrian` and `area=yes`: the paved apron between the building and the streets, where a crowd gathers and queues. It lies inside the site, with the building's outline as a hole.
- **Entrances** are `entrance` points, `entrance=main` for a public gate and `entrance=yes` for any other door, each on its building's outline, with the gate's letter as `ref`. A stadium has at least four, and the main gates face the nearest station and bus stops.

A stadium is a landmark, drawn by a small committed script like City Hall. The provisional building generator leaves it alone, as it does any block with a base-map building.

### Universities

A university is a campus that draws students and staff every day of term. It is drawn as OpenStreetMap draws one:

- **The site** is a `university` feature, `amenity=university`: the whole campus. It carries the university's `name`, its `short_name`, `nearest_station`, and the numbers later demand modelling reads: `demand:students`, `demand:staff` and, where it houses students, `demand:beds`.
- **Buildings** are `building` features inside the site: `building=university` for teaching and offices, `building=dormitory` for residence halls, `building=library`, `building=sports_centre` and `building=gatehouse` for a gate's pavilions. Each carries its own name. A landmark among them is drawn in parts, as City Hall is.
- **Greens** are `park` features inside the site, each named: the quad, a residence court, the playing fields.
- **The pitch** is a `pitch` feature, `leisure=pitch` with `sport`, inside the site and under no building.
- **Footways** are `footway` features inside the site: the walks between the buildings.
- **Entrances** are `entrance` points on a building's outline, `entrance=main` at the main gate, which faces `nearest_station`, and `entrance=yes` for a side gate.

A university is drawn by a small committed script, like the stadium. The provisional building generator leaves alone any block with a base-map building.

### Airports

An airport is a venue that draws travellers every day of the year. It is drawn as OpenStreetMap draws one:

- **The site** is an `aerodrome` feature, `aeroway=aerodrome`: the airfield and the terminal, up to the kerb. It carries the airport's `name`, its `iata` code (three capital letters), `aerodrome:type` (`international`), and the numbers later demand modelling reads: `demand:passengers_year` and `demand:passengers_day`. It names `nearest_station` once a station serves it, and until then it may not ([M11](validation.md#map)). The map has no heights of the ground, so no `ele`. Like any venue site it touches no road and no alignment ([M9](validation.md#map)): the kerb road, the access road and the parking lie outside it.
- **A runway** is a `runway` feature, `aeroway=runway`: its centreline from threshold to threshold, one straight line, with its `width` in metres and its `surface`. Its `ref` is its two runway numbers, `14/32`: each is the heading an aircraft flies along the runway from that end, in tens of degrees, rounded, so the two differ by 18. The map has no magnetic variation, so the headings are true. Its paved surface, the line widened by half its width each side, lies inside an aerodrome site and overlaps no road, building, building part, parking area or other runway ([M18](validation.md#map)).
- **Taxiways** are `taxiway` features, `aeroway=taxiway`: centrelines with their `width`, a `ref` (`A`, `A1`) and a `surface`. Each touches a runway or another taxiway. **An apron** is an `apron` feature, `aeroway=apron`: the paved area where aircraft park at the gates, with its `surface`. It touches a taxiway ([M19](validation.md#map)).
- **A taxiway or an apron is not a street.** Only `road` features are streets ([streets](streets.md#what-a-street-is)). Both lie inside the site, which touches no road, so none of them is a segment or meets a road at an intersection, and the street model's counts do not change when one is added.
- **The terminal** is a `building` with `aeroway=terminal` and `building=transportation`, a landmark drawn in parts: a main hall with a wave roof, two piers out onto the apron, a jet bridge at each gate, and the control tower as its tall element. An aerodrome site holds exactly one ([M9](validation.md#map)). Its `entrance=main` is on its landside face, toward the kerb.
- **Gates** are `boarding-gate` points, `aeroway=gate`, with their `ref`, unique in the airport. Each stands at the end of its jet bridge, on the terminal's outline, and on the apron ([M19](validation.md#map)).
- **Parking** is surface lots outside the site, as the stadium's are ([Parking](#parking)), named for the airport.

An airport is drawn by a small committed script, like the stadium.

Grace Hopper International Airport is the island's airport, written by [`tools/world/airport.py`](../../tools/world/airport.py). Its code is `NIL`. The code is made up for this map: it is not an assignment by IATA, and it is the airport's code here only. The name and the code are each one line at the top of the script.

- **Where.** On land reclaimed off the Headway Heights shore in the north-east, beyond Headway Heights station at the outer end of the R1 Headway Line, so the line's true end can become the airport ([airport-rail-link](../../plans/airport-rail-link.md)). No 2,800 m runway fits on the island: the new land is 5.44 km², and it keeps the airport clear of the stadium, the university and Eastport. The new land is the convex hull of the old shore and a platform that runs 250 m past each end of the runway, so both approaches are over open water. It is the Airport district.
- **The airfield.** One runway, 14/32, 2,799 m by 45 m of asphalt, at 135 degrees, 1,150 m off the old shore. A parallel taxiway, A, 180 m from it on the land side, joins it at both ends and at three points between, taxiways A1 to A5. The apron, 1,400 m by 370 m of concrete, lies between taxiway A and the terminal.
- **The terminal.** A glass hall 660 m by 100 m and 16 m high under a white roof that rises and falls one and a half times along it, to 42 m. Two piers run 260 m out onto the apron, Pier A-0 and Pier COBOL, each with eight gates on jet bridges: A0 to A7 and C0 to C7, numbered from 0. The control tower stands at the hall's north-west end, 78 m to its cap, so City Hall's tower stays twice as tall as anything else on the island.
- **Landside.** Nanosecond Way is the kerb along the hall's landside face. Airport Way joins it and runs 920 m to the corner of Shore Road and Northeast Boulevard in Headway Heights, continuing the boulevard. Lot A (1,310 spaces) lies east of Airport Way, Lot B (4,320 spaces) to the west, 5,630 spaces at 30 m² a space. The ground between them, straight out from Headway Heights station, is kept clear for the rail link and its station.
- **Demand.** About 4 million passengers a year, about 11,000 a day, at 16 gates: `demand:passengers_year=4000000`, `demand:passengers_day=11000`.

### Parking

A venue that draws a crowd by car has surface parking beside its site, drawn as OpenStreetMap draws it:

- **A lot** is a `parking` feature, `amenity=parking` and `parking=surface`, with `access` (`customers` for a venue's own lot), its `capacity` in spaces as a whole number, and its `name`. `ref` is the lot's short name as its signs give it, such as `Lot A`. A lot that serves a venue is named for it: its name begins with the venue's name. A lot lies outside the venue's site, so its slug does not begin with the venue's slug ([M13](validation.md#map)): Nil-Nil Stadium's lots are `parking/eastport-lot-a` to `-c`.
- **A lot keeps clear** of every road, footway, rail or bus alignment, venue site, building, building part, pitch, plaza, park and lake, and of every other lot, and lies at least 10 m from every station and stop ([M14](validation.md#map)).
- **A lot is not a street.** Only `road` features are streets ([streets](streets.md)). A lot's aisles are not in the map, so no segment or intersection comes from a lot and the street model's counts do not change when one is added. A map may draw stall rows inside a lot from its outline.
- **Vehicle entrances** are `entrance` points, `entrance=yes`, as a building's other doors are, with the lot's `ref`. A lot's entrance has the lot's slug, or that slug, a hyphen and more. It stands where the driveway meets the street: within 2 m of a road and no more than 40 m from its lot. Every lot has at least one.

Nil-Nil Stadium has three lots, written by the stadium's own script. They are sized the way a North American venue whose crowd mostly drives is sized: one space per four seats, 8,000 spaces for 32,000 seats, at about 30 m² a space with its share of the aisles, about 24 hectares. Each lot's `capacity` is its area divided by 30 m², rounded down to ten: 8,050 spaces on 24.2 hectares in all. The lots lie on the open land east and south of the stadium, away from Easting station and gate A, so the walk from transit stays the short one and the station side stays open:

| Lot | Where | Area | Spaces | Entrance |
|---|---|---|---|---|
| Lot A | East of the stadium, facing Equator Street East | 7.9 ha | 2,620 | Equator Street East, between the Easting Station and Equator Street East at Eastport stops (routes 4 and 5) |
| Lot B | South of the stadium, facing Radius Road | 8.3 ha | 2,760 | Radius Road, north of the Radius Road at Eastport (2) stop (route 1) |
| Lot C | East of Lot A, past the Equator Street East at Eastport stop | 8.0 ha | 2,670 | Equator Street East, just east of that stop (routes 4 and 5) |

The entrances are where event traffic would meet the buses. Later work can use them, and none of it is built: slowdowns and waits on the street segments beside each entrance before and after a game, as cars queue to turn in or wait to leave, holding up routes 1, 4 and 5 ([traffic](../behaviors/traffic.md)), and a closure of Equator Street East or Radius Road beside the lots, with a detour for the routes that run there.

### Depots

A depot is where SimTA keeps its vehicles: a bus garage or a rail yard ([non-revenue movement](../behaviors/non-revenue.md#depots)). It is drawn as OpenStreetMap draws one:

- **The site** is a `depot` feature: the whole depot, fence to fence. A bus garage is `landuse=industrial`, `industrial=depot` and `depot=bus`. `landuse=depot` is only a proposal in OSM, whose wiki suggests "landuse=industrial with industrial=depot" instead. A rail yard is `landuse=railway`, OSM's "area of land dedicated to train operation or support", with `depot=train`, or `depot=subway` for a subway yard. `depot=*` is OSM's key "to specify what is stored in a depot". The site carries the depot's `capacity`: buses for a garage, trains for a yard. It touches no road, no rail or bus alignment, no park, lake, venue site, parking lot or other depot, and keeps 20 m from every station and bus stop.
- **A bus garage** holds a parking apron, `amenity=parking` with `parking=surface` and `access=private`, and its bays inside it, each an `amenity=parking_space` sized for one bus. The garage's `capacity` and its apron's are its number of bays. The apron is a parking area like a lot and keeps clear the same way, but it has no `entrance` of its own: its depot's gates serve it ([M14](validation.md#map)). Its buildings are `building=industrial`: a maintenance building, a bus wash tagged `amenity=car_wash`, `access=no` and `bus=designated`, as OSM tags a bus-only wash, and a fuel canopy, `building=roof` with `amenity=fuel` and `access=private`. Its **gates** are `barrier=gate` points with `access=private`, on the site's outline within 15 m of the road they open onto: where its buses join the street network.
- **A rail yard** holds its tracks, `railway=rail` (or `subway`) with `service=yard`, OSM's "Tracks within railway company operated marshalling or maintenance yards": storage tracks, a ladder, and tracks into its shop. Its shop is a building with `railway=workshop`, OSM's "Workshop for a railway". Its **lead** is a yard track with `joins`, the alignment it leaves: it runs from inside the site to the line and ends within 1 m of it, which is where trains join the network. A subway yard is at the surface and its line is underground, so its lead runs in a tunnel: the lead carries `tunnel=yes` and `layer=-1`, as OpenStreetMap tags a way in a tunnel, from the line to a **portal** inside the yard. The portal is the lead's last point, where the tunnel way ends and the yard's first surface track begins, as OSM splits a way at a tunnel's mouth. No other track is in a tunnel ([M17](validation.md#map)). A track in a tunnel may pass under a road. A map does not draw it.
- Features of a depot take the depot's slug, a hyphen and a word: `parking-space/waypoint-garage-017`, `track/bearing-yard-lead`.

A depot is drawn by a small committed script, [`tools/world/depots.py`](../../tools/world/depots.py), as the stadium and City Hall are. Depots are not streets: a gate is not an intersection, and the paths inside a depot are not roads ([streets](streets.md#what-a-street-is)).

### Level crossings

A level crossing is a place where a road crosses a surface rail line at grade. It is drawn as OpenStreetMap draws one, a node tagged `railway=level_crossing`: here a `level-crossing` point, with `id` and `name` and no other tag. OSM puts that node on both ways. This map has no shared nodes ([open question 2](#open-questions)), so the point lies within 1 m of the road and of the line, where they cross ([T9](validation.md#streets)).

- There is one wherever a road crosses the alignment of a `rail` line, and nowhere else. A line that ends on a road, as both rail lines do at Origin Terminal, is a terminus. A line on a bridge is not at grade. Subway lines run underground.
- Where several roads cross a line within 1 m of each other, as at a street corner, one point serves them all.
- Its slug is the line's slug and its roads' slugs, joined by hyphens, with `-2` for a second crossing of the same line and roads: `level-crossing/rail-r2-grid-x-7`. Its `name` says which roads and which line: `West 7th Avenue level crossing of the Epsilon Line`.
- A level crossing is not an intersection and not a street ([streets](streets.md#level-crossings)). The viewer does not draw it yet.

[`tools/world/level_crossings.py`](../../tools/world/level_crossings.py) derives them from the roads and the lines, and is run after any change to either.

### The seed

The seed is the compact grid layout. A roughly round main island about 10 km across has a 200 m street grid downtown. It began as a square of 34 grid streets, 3.2 km on a side, and since 2026-12-14 runs out to Radius Road on every line: the old streets carried out and new ones on the 9th to 11th lines, 58 grid street features in all ([the grid to the ring](streets.md#the-grid-to-the-ring)). A second, smaller island, Epsilon Isle, lies to the southwest across Epsilon Sound. The four 4th streets, 800 m out from Meridian Avenue and Equator Street, are `secondary` from end to end, the ring route 7 runs on. The other grid streets are `residential`. A ring road (Radius Road) circles City Hall at about 2.45 km and a shore road follows the coast. Zero Lake sits in the east. The seed has two buildings. Null Island City Hall is a courtyard block with a clock tower, drawn in parts, on the block southeast of the City Hall station. Its tower faces Jarvus Square across Equator Street. Nil-Nil Stadium stands on open land in Eastport, in the corner of Equator Street East and Radius Road, beside Easting station, with three surface parking lots east and south of it. The University of Origin and Destination stands at Northing, west of Meridian Avenue North, its main gate facing Northing station at the end of the Vermilion Line. Everywhere else downtown the viewer draws a provisional generated set that is not part of the world ([map-viewer.md](../screens/map-viewer.md#buildings)). Three depots stand outside downtown. Waypoint Garage, the main bus garage, is on the north side of Equator Street East in Eastport, across the street from the stadium. Epsilon Outstation is a small bus shed inside the loop of Epsilon Loop Road. Bearing Yard, the rail yard, lies beside the Headway Line between the downtown grid and Farebox Lane. Antipode Yard, the subway yard, lies east of Waypoint Garage on the north side of Equator Street East, its lead in a tunnel from the end of the Cerulean Line at Easting. Five primary roads join the old grid's edge to the ring: Equator Street East and West, Meridian Avenue North and South and Northeast Boulevard. Four squares stand in the grid between the old square and the ring: Graticule Park, Scale Bar Square, Isoline Square and Compass Green. Four Square Park, a pocket park, sits one block north-west of North Meridian station, between Schrayer Street on its west side and Wylie Way, a one-block street of its own, on its east side. They are written by [`tools/world/four_square_park.py`](../../tools/world/four_square_park.py). Stop Times Square is the block across Meridian Avenue from Jarvus Square. It is written by [`tools/world/stop_times_square.py`](../../tools/world/stop_times_square.py), which also gives North and South 7th Streets their numbers. Maeve's Crossing carries a road across Zero Lake on a causeway, from Radius Road to Shore Road, written by [`tools/world/maeves_crossing.py`](../../tools/world/maeves_crossing.py). Grace Hopper International Airport stands on land reclaimed off Headway Heights in the north-east, with its runway out to sea beyond the end of the Headway Line.

### Names on the grid

Grid streets are numbered out from Meridian Avenue and Equator Street, and they keep their numbers. The owner holds the numbered streets constant as a principle, because a name in place of a number breaks the grid a rider reads the city by.

- **The four 1st streets are named**, one on each side of the old square's middle: Schrayer Street (West 1st Avenue), John Levin Boulevard (East 1st Avenue), Continuous GTFS Way (North 1st Street) and Soo Street (South 1st Street). There is no plain 1st Street on the grid. East 1st Avenue's stretch south of Datum Park is a feature of its own, `road/grid-x+1-south`, and keeps the number.
- **Every other grid street carries its number.** A new name never replaces one. It goes on a feature off the numbered grid instead: a park or a square, a building, a pitch, or a street of its own, as Wylie Way runs one block on the east side of Four Square Park and Maeve's Crossing runs across Zero Lake.
- **No exception is left.** South 7th Street (`road/grid-y-7`), which carried the name Wait For It Way while it awaited the owner's decision, carries its number again since 2026-12-17.
- A renamed street keeps its id, and so does one given its number back. A street off the grid has an id of its own that is not a `grid-` slug, such as `road/wylie-way` or `road/maeves-crossing`, so the grid's lattice and its scripts never take it for a grid line.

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
| University of Origin and Destination (UOD) | `university/northing-university` | Northing, west of Meridian Avenue North, with Polaris Park behind, facing Northing station | The city's university, about 16,000 students and 3,500 staff. Every trip has one of each. |
| The Legend | `building/northing-university-library` | On the university's quad, facing the main gate | The university library, a domed reading room 64 m to its lantern. A map's legend explains it. |
| Waypoint Garage | `depot/waypoint-garage` | Eastport, north side of Equator Street East, across from the stadium | The main bus garage, 92 bays. A waypoint is a point a route passes through, and every bus passes through here twice a day. |
| Epsilon Outstation | `depot/epsilon-outstation` | Epsilon Isle, inside the loop of Epsilon Loop Road, west of Epsilon Landing | Route 8's bus shed, 4 bays. |
| Bearing Yard | `depot/bearing-yard` | Beside the Headway Line, between East 8th Avenue and Farebox Lane | The rail yard, 12 trains. A bearing is a direction on a map and a part every train runs on. |
| Antipode Yard | `depot/antipode-yard` | Eastport, north side of Equator Street East, east of Waypoint Garage | The subway yard, 28 trains. The antipode of 0, 0 is the point on the far side of the Earth, at longitude 180: where the subway's trains go when they are out of sight. |
| Grace Hopper International Airport (NIL) | `aerodrome/headway-airport` | On reclaimed land off Headway Heights, beyond the end of the Headway Line | The island's airport, about 4 million passengers a year. Named in honor of Grace Hopper, who wrote A-0, one of the first compilers, and helped to make COBOL. |
| Airport | `district/airport` | The reclaimed land in the north-east | The district the airport stands in. |
| Airport Way | `road/airport-way` | From Shore Road at Northeast Boulevard to the terminal | The airport's access road. |
| Nanosecond Way | `road/nanosecond-way` | Along the terminal's landside face | The kerb. Grace Hopper handed out lengths of wire, about 30 cm, to show how far light goes in a nanosecond. The kerb is a short road. |
| Pier A-0 | `building-part/headway-airport-terminal-pier-a0` | The terminal's north-west pier, gates A0 to A7 | Named for A-0, her first compiler. Its gates count from 0, as a computer counts. |
| Pier COBOL | `building-part/headway-airport-terminal-pier-cobol` | The terminal's south-east pier, gates C0 to C7 | Named for COBOL, the language she helped to make. |
| Graticule Park | `park/graticule-park` | Two blocks between West 4th and West 2nd Avenues and North 9th and North 10th Streets, north-west of the old square | A green square. A graticule is the grid of lines of latitude and longitude drawn on a map, and this one sits on the grid. |
| Scale Bar Square | `park/scale-bar-square` | Two blocks between West 10th and West 9th Avenues and North 2nd and North 4th Streets, west of the old square | A green square. A scale bar is the ruled line on a map that tells a reader how far 200 m is. |
| Isoline Square | `park/isoline-square` | Two blocks between East 9th and East 10th Avenues and South 4th and South 2nd Streets, east of the old square | A green square. An isoline joins the points of a map where something is equal, as a contour line joins equal heights. |
| Compass Green | `park/compass-green` | Two blocks between East 4th and East 6th Avenues and South 10th and South 9th Streets, south-east of the old square | A green square. A map's compass rose shows which way north is. |
| Schrayer Street | `road/grid-x-1` | The first avenue west of Meridian Avenue, from Radius Road to Radius Road, along Four Square Park's west side | Named by the owner. Once West 1st Avenue, then Wylie Way. |
| Wylie Way | `road/wylie-way` | One block from North 4th Street to North 5th Street, along Four Square Park's east side, 11 m from it as Schrayer Street is on its west | A quiet local street off the numbered grid, about 199 m. Named by the owner. |
| Four Square Park | `park/four-square-park` | Between Schrayer Street and Wylie Way, at North 5th Street: the north-west quarter of the block whose far corner is North Meridian station | A pocket park, about 90 m square. Named by the owner. |
| Stop Times Square | `park/stop-times-square` | The block northwest of City Hall station, across Meridian Avenue from Jarvus Square | A downtown square, the size of Jarvus Square. `stop_times.txt` is the largest file in the schedule feed. |
| Maeve's Crossing | `road/maeves-crossing` | Across Zero Lake on a causeway, from Radius Road's south-east corner to Shore Road, along latitude -0.01556 | A road off the numbered grid, about 1,545 m, 632 m of it over the lake. Named by the owner. |
| Conditionally Required Field | `pitch/northing-university` | On University Fields | The university's football pitch. A GTFS field is required, optional or conditionally required, and this one is required when there is a match. |

No stop, station, line, route or headsign takes its name from these.

## Principles

**Inherited**
- [OpenStreetMap vocabulary](../principles.md#openstreetmap-vocabulary): OSM tags first, invented properties only when listed here.
- [One world for everyone](../principles.md#one-world-for-everyone): new kinds and tags arrive by changing this spec, then the data.

## Open questions

1. How buildings get into the base map: drawn by hand, or produced by a committed generator whose output is committed as source. Either way they must be reviewable and stable. Null Island City Hall is drawn by a small committed script, [`tools/world/city_hall.py`](../../tools/world/city_hall.py), Nil-Nil Stadium by [`tools/world/stadium.py`](../../tools/world/stadium.py), the University of Origin and Destination by [`tools/world/university.py`](../../tools/world/university.py) and Grace Hopper International Airport by [`tools/world/airport.py`](../../tools/world/airport.py), each with its output committed in `world/map.geojson`; that answers it for landmarks, not for the rest of downtown. The viewer's provisional buildings are a stopgap, not an answer to this question.
2. Whether roads need more OSM detail (`oneway`, `lanes`, `maxspeed`, junction nodes shared between ways) before an OSM export is useful to routers. The [street model](streets.md) derives every junction's place, so shared nodes could be added from it.
3. Whether districts should use `place=neighbourhood` for the downtown blocks and `place=suburb` only for outer districts.
