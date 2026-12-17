# World: streets

## Rule

The `road` features of the base map are the island's streets. The build cuts them into **segments** and finds their **intersections**, by geometry, from `world/map.geojson` alone. Nothing about segments or intersections is stored: their ids are derived from road slugs, so the same map always gives the same ids, in the same order. Every bus route pattern and every detour path is matched to the segments it runs on and the intersections it crosses, exactly, with no guess.

The street model is what [traffic](../behaviors/traffic.md) attaches speeds and waits to. It changes no feed on its own.

## Applies To

The `road` features of `world/map.geojson`, the bus alignments in `world/alignments.geojson`, the paths of `detours` records, the `level-crossing` points, the validator (rules [T1 to T4, T8 to T10 and D16](validation.md#streets)), the road scripts [`tools/world/roads.py`](../../tools/world/roads.py), [`tools/world/grid.py`](../../tools/world/grid.py) and [`tools/world/level_crossings.py`](../../tools/world/level_crossings.py), the `null_island.streets` module, bus deadhead paths (`null_island.deadheads`), the `null-island streets` command, and `/world/streets.geojson` ([endpoints](../api/endpoints.md#endpoint)).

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
- A bus deadhead's path is not drawn: it is found over the segments as the shortest path from a depot's gate to a stop, or back, and listed the same way, its runs and its crossings ([paths](../behaviors/non-revenue.md#the-vehicle-day)).
- Rail and subway alignments are not matched. They do not run on streets.

### Published

`/world/streets.geojson` holds the street model as GeoJSON in the [canonical form](format.md#canonical-geojson-form), the same under every profile:

| Feature | Id | Geometry | Properties |
|---|---|---|---|
| Intersection | `intersection/<id>` | Point | `id`, `roads` (world ids of its roads, in id order), `highway` (its class) |
| Segment | `segment/<id>` | LineString, the road's coordinates between its two ends | `id`, `road` (the road's world id), `name`, `highway`, `length_m` (one decimal), `from` and `to` (the world ids of the intersections at its start and end, left out at a road end) |

These ids name derived things. They are not world ids and appear in no world file.

The `null-island streets` command prints the counts, with `--route` a route's runs and crossings in each direction, and with `--depot` each pull-out and pull-in of a bus depot: its gate and stop, its length, its planned time and its runs and crossings ([the vehicle day](../behaviors/non-revenue.md#the-vehicle-day)).

### Roads out of downtown

Until 2026-12-14 no road joined the downtown grid to the rest of the island. The grid's streets ended 850 m short of Radius Road on each axis, and 187 m short of Northeast Boulevard at the grid's north-east corner. The owner decided that day that downtown is served from Waypoint Garage, over more roads ([decision 2](../behaviors/non-revenue.md#decisions)). Five roads now join the grid to the ring. Each is an existing road carried on from Radius Road to the grid's edge, as one feature from end to end with its own name and class, so no road is added. [`tools/world/roads.py`](../../tools/world/roads.py) writes them, and a second run writes the same bytes.

| Road | Carried from Radius Road to | Class | New stretch | Its segment |
|---|---|---|---|---|
| Equator Street East | East 8th Avenue, where Equator Street ends | `primary` | 850.5 m | `equator-street-east/grid-x+8--grid-y+0/radius-road` |
| Equator Street West | West 8th Avenue, where Equator Street ends | `primary` | 850.5 m | `equator-street-west/grid-x-8--grid-y+0/radius-road` |
| Meridian Avenue North | North 8th Street, where Meridian Avenue ends | `primary` | 850.5 m | `meridian-avenue-north/grid-x+0--grid-y+8/radius-road` |
| Meridian Avenue South | South 8th Street, where Meridian Avenue ends | `primary` | 850.5 m | `meridian-avenue-south/grid-x+0--grid-y-8/radius-road` |
| Northeast Boulevard | The grid's north-east corner, East 8th Avenue at North 8th Street | `primary` | 187.3 m | `northeast-boulevard/grid-x+8--grid-y+8/radius-road` |

- **Class.** Each stretch takes its road's class, `primary`, since a street is one class end to end. The grid streets they meet keep theirs: Equator Street and Meridian Avenue stay `residential` inside the grid. Typical speeds for the new segments come from the `primary` class records of the typical day ([T5](validation.md#streets)).
- **Where they meet.** Each stretch meets the grid at an intersection that was already there, on the grid's edge, and the ring at its intersection with Radius Road, also already there. No intersection is added. The five on the grid's edge gain a road, so their ids change: `grid-x+8--grid-y+0` is now `equator-street-east--grid-x+8--grid-y+0`, and so for the others. The 14 grid segments that end at them change id with them, by the [rule for ids](#ids-are-derived). Two of them carry buses. `grid-x-8/grid-y+0/grid-y+1`, the first block of West 8th Avenue north of Equator Street, which routes 9 and 11 run half of, is now `grid-x-8/equator-street-west--grid-y+0/grid-y+1`. `grid-y+8/grid-x+0/grid-x+1`, the first block of North 8th Street east of Meridian Avenue, which route 10 runs half of, is now `grid-y+8/grid-x+0--meridian-avenue-north/grid-x+1`. No record named any of the old ids.
- **What they keep clear of.** The new stretches cross no building, park, lake, venue site, parking lot or depot. Nil-Nil Stadium's site is 19 m south of Equator Street East's new stretch, at its east end. None crosses the R1 or R2 surface lines, so no level crossing is added. The subway runs under Equator Street and Meridian Avenue, and eight of its stations lie under the four straight stretches, at their ends or along them. Subway alignments are underground, so a road over one is not a crossing. Antipode Yard's lead runs in a tunnel under Equator Street East beyond the ring, which is not a crossing either ([M17](validation.md#map)).
- **Buses.** No route was moved: every bus alignment is byte for byte as before, and so is every route's list of runs except for the two renamed segments above. No bus route runs on a new stretch yet. They carry the downtown routes' pull-outs and pull-ins from Waypoint Garage ([deadheads](../behaviors/non-revenue.md#the-vehicle-day)).

### The grid to the ring

Until 2026-12-14 the downtown grid was a square, 3.2 km on a side, its streets ending at its 8th streets. Between it and Radius Road lay a band of open district, 850 m deep on the axes and about 200 m at the square's corners, crossed only by the five roads out of downtown. The owner asked that day to "fill out the grid to the ring", since "it's kind of weird just having that floating exact square of a downtown", and chose the option that carries the same 200 m grid out to the ring, with four new squares. [`tools/world/grid.py`](../../tools/world/grid.py) writes it, from the map with its own work taken off, so a second run, or a run after a rebase, writes the same bytes.

- **The lines.** The grid's streets lie on lines 200 m apart by [the distance rule](format.md#the-distance-rule), numbered out from Meridian Avenue and Equator Street. Every grid street is carried on in a straight line past the grid's edge, at both ends, until it meets Radius Road. It stays one feature, with its own name and class. Meridian Avenue and Equator Street already reach the ring by the roads out of downtown and are left alone. New streets lie on the lines further out, the 9th to the 11th on each side: `grid-x+9` is East 9th Avenue, `grid-y-10` South 10th Street.
- **No sliver along the ring.** A line becomes a street only where it lies more than 100 m inside Radius Road. The 12th lines lie no more than 50 m inside it, so every block beside them would be a sliver: they are left out.
- **Class.** A street is one class end to end, so the four 4th streets stay `secondary` out to the ring and every other carried or new street is `residential`. Typical speeds for the new segments come from those class records ([T5](validation.md#streets)).
- **Where a street stops.** A street stops where it meets a park, and 10 m short of a rail yard's site or its tracks and 30 m short of a surface rail station. It may run along a park's edge. Beyond such a stop the line carries on as a second feature with the same name, its slug the street's slug and the side it lies on: `grid-x+1-south` is East 1st Avenue south of Datum Park. For a new street, the stretch that crosses Meridian Avenue or Equator Street, or else the one nearest it, keeps the plain slug.
- **The stub rule** ([T10](validation.md#streets)). No segment is shorter than 60 m, and so no dead end is either, since a dead end's last stretch is a segment. A street that would run on less than 60 m past its last cross street, to the ring or to a stop, ends at that cross street. So does a dead end that would cross a rail line on its way to its stop: no level crossing leads nowhere. Where two streets would meet the ring less than 60 m apart, the one with the shorter last block ends at its last cross street. The script trims the shortest stub first, then the next, until none is left. At each corner of the old square the 9th streets and the 8th streets end where they meet, in an L, instead of running on 20 to 30 m to the ring.
- **Bearing Yard and Farebox Lane.** The Headway Line, the yard and Farebox Lane station lie in the band east of the grid. East 9th Avenue stops at North 2nd Street and starts again at North 3rd Street, beyond the line. East 10th Avenue stops at North 3rd Street and starts again at North 4th Street. North 3rd Street and North 4th Street stop at East 9th and East 10th Avenues and start again east of the yard, at East 10th and East 11th Avenues. East 11th Avenue stops at North 4th Street, and a stretch of it runs 89 m south from North 5th Street toward the station, one of the two dead ends the band has. No street crosses the line in the yard's stretch.
- **Datum Park.** The park lay across the old grid's south edge before this change: South 8th Street runs through it, and East 1st and 2nd Avenues end inside it. That is left as it was. Nothing new enters the park. East 1st and 2nd Avenues carry on south of it as `grid-x+1-south` and `grid-x+2-south`, East 3rd Avenue runs along its east edge, South 10th Street along its south edge, and South 9th Street stops at its west edge, 150 m past Meridian Avenue South, the band's other dead end, and carries on east of it as `grid-y-9-east`.
- **The squares.** Four parks, each two blocks, set back 11 m from the streets around them as Jarvus Square is ([named places](base-map.md#named-places)). The street between a square's two blocks stops at the square's edge, so by the stub rule it ends at the cross street on each side, and its other stretch is its own feature: West 3rd Avenue beyond Graticule Park is `grid-x-3-north`, North 3rd Street beyond Scale Bar Square `grid-y+3-west`, South 3rd Street beyond Isoline Square `grid-y-3-east`, East 5th Avenue south of Compass Green `grid-x+5-south`.
- **Level crossings.** West 7th and West 8th Avenues, carried south, cross the Epsilon Line at grade north-east of Bridgehead. They are level crossings ([level crossings](#level-crossings)). No other new stretch crosses a rail line.

The result: 24 new street features, all `residential`, 32.9 km, and the 32 other grid streets carried out, 32.8 km, 5.2 km of it the 4th streets, `secondary`. 65.6 km in all. The band has 155 blocks of the street model, each 200 m square or a part of one cut by the ring, Northeast Boulevard, the yard or a park. The street model gains 24 roads, 218 intersections and 414 segments, 56 of the intersections on Radius Road.

- **What changes id.** Inside the old square no id changes: the streets that now carry on meet the edge streets at the same intersections, and the segments there keep their ids. Radius Road is cut at 56 more places, so its segments between the five old corners are now 61, and the four straight roads out of downtown are cut where the 9th to 11th streets cross them. Every old id of those roads is gone, and no record named any of them.
- **Buses.** No bus route moved. Every alignment and `shapes.txt` is byte for byte as before. Route 1 runs the whole ring, so its 5 segments are now 61 and it crosses 60 intersections mid-trip instead of 4. Its path, its length and the place of every old cut are unchanged. No other route's runs or crossings change. Traffic is not simulated: a later `signals` record on the ring would make route 1 wait at them ([traffic](../behaviors/traffic.md#what-is-built)).

### Level crossings

A **level crossing** is a place where a road crosses a surface rail line at grade. It is mapped as OpenStreetMap maps one: a point tagged `railway=level_crossing`, the `level-crossing` kind of [base-map.md](base-map.md#level-crossings), written by [`tools/world/level_crossings.py`](../../tools/world/level_crossings.py) from the roads and the alignments of `rail` lines. [T9](validation.md#streets) keeps the two in step.

- A rail line that ends on a road is a terminus, not a crossing: both rail lines end on East 4th Avenue at Origin Terminal. A line carried over a road on a bridge is not at grade. Subway lines run underground, and a yard's lead in a tunnel is under the road.
- Where several roads cross one line within 1 m of each other, as at a street corner, that is one level crossing of all of them.
- A level crossing is not an intersection and does not cut a segment: the street model reads only roads. Traffic may later hold buses at one, as at an intersection.
- There are 32. 30 were there before the grid reached the ring, untagged: 17 where the Epsilon Line crosses the old grid's streets, 6 where the Headway Line does, and 7 outside downtown, where each line crosses Radius Road and Shore Road, the Headway Line crosses Northeast Boulevard and the Epsilon Line crosses Epsilon Loop Road twice. The other two are new, on West 7th and West 8th Avenues.

### Streets off the grid

Names go on features off the numbered grid ([names on the grid](base-map.md#names-on-the-grid)), and two of them are streets. **Wylie Way** (`road/wylie-way`) is a quiet local street, `residential`, one block from North 4th Street to North 5th Street along the east side of Four Square Park, 11 m from the park as Schrayer Street is on its west. It is written by [`tools/world/four_square_park.py`](../../tools/world/four_square_park.py), at longitude -0.0008, 199.3 m long.

- **Where it meets.** It ends on each street it meets, in a T: `grid-y+4--wylie-way` and `grid-y+5--wylie-way`. It is one segment, `wylie-way/grid-y+4/grid-y+5`. The two blocks it meets are cut in two, 111.3 m and 89.1 m, by the [rule for ids](#ids-are-derived): North 4th Street's `grid-y+4/grid-x-1/grid-x+0` is now `grid-y+4/grid-x-1/wylie-way` and `grid-y+4/wylie-way/grid-x+0`, and North 5th Street's the same. No record named either old id.
- **What it keeps clear of.** It crosses no rail line, park, building or alignment, so no level crossing is added. The provisional buildings keep clear of it as of any road.
- **Buses.** No route runs on it, and no bus moves differently for it. Route 7 runs through the T on North 4th Street: its path, its length and its stops are as before, and it has one more run, 33, and one more intersection mid-trip, 32, at 889 m. Every bus pull-out and pull-in keeps its path and planned time, and the three repositions that run along North 4th Street pass the T on the same path, length and time. The typical day is neutral and no record names the new ids, so nothing waits there. It is a street a deadhead may use: today none is shorter for it.

**Maeve's Crossing** (`road/maeves-crossing`) carries a road across Zero Lake on a causeway ([causeways](base-map.md#rules-per-kind)), `secondary`, tagged `embankment=yes`. It is one straight line along latitude -0.01556, 1,544.7 m, from Radius Road's south-east corner, a vertex of the ring at 0.01556, to Shore Road at 0.02944, with 632 m of it over the lake and the lake's middle under it. It is written by [`tools/world/maeves_crossing.py`](../../tools/world/maeves_crossing.py).

- **Class.** `secondary`: it links two `primary` roads across open country and the lake, a through road with nothing along it, as the four 4th streets link the grid. It is not `primary`, which here is the ring, the shore road and the roads out of downtown, and not `residential`, a grid street with houses on it, which the viewer draws only close in, so the causeway would vanish from the lake at the zoom the lake is seen.
- **Where it meets.** It ends on each road it meets, in a T: `maeves-crossing--radius-road` at Radius Road's vertex and `maeves-crossing--shore-road`, 0.3 m from Shore Road's line, within the 1 m of a meeting. It is one segment, `maeves-crossing/radius-road/shore-road`. The two segments it meets are cut in two by the [rule for ids](#ids-are-derived): Radius Road's `radius-road/grid-x+7/grid-y-7--2` is now `radius-road/grid-x+7/maeves-crossing` and `radius-road/maeves-crossing/grid-y-7--2`, 398.9 m each, and Shore Road's `shore-road/meridian-avenue-south/equator-street-east` is now `shore-road/meridian-avenue-south/maeves-crossing`, 3,912.5 m, and `shore-road/maeves-crossing/equator-street-east`, 2,055.0 m. No record named any of the old ids.
- **What it keeps clear of.** It crosses no rail line, park, building or alignment, so no level crossing is added. It runs through no district over the lake, so its segment's midpoint lies in none ([areas](../behaviors/traffic.md#the-typical-day)).
- **Buses.** No route runs on it, and no bus moves differently for it. Route 1 runs through its T on Radius Road, and route 4 through its T on Shore Road: their paths, lengths and stops are as before, and each has one more run and one more intersection mid-trip, route 1 at 13,380 m and route 4 at 4,428 m going one way and 3,987 m the other. Every bus pull-out, pull-in and reposition keeps its path, length and planned time. Four of them pass the T on Radius Road on the same path: Waypoint Garage's pull-out to and pull-in from `stop/bus-0020`, and the repositions between `stop/bus-0001` and `stop/bus-0020` each way. It is a road a deadhead may use: today none is shorter for it.

### One network per island

The roads on one island form one network: from any of them a bus can reach any other over segments and intersections ([T8](validation.md#streets)). A road is on an island when any of it lies within 2 m of that island. Today that is two networks, the main island and Epsilon Isle, where Epsilon Loop Road is alone and Epsilon Bridge carries rail only.

### The streets today

After the 4th Street cleanup of 2026-12-13 ([decision 6](../behaviors/traffic.md#decisions)), the stadium, the university, which added footways and no road, the downtown routes 9, 10 and 11 ([transit-network.md](transit-network.md#downtown-bus-routes)), the roads out of downtown of 2026-12-14, the airport's two roads, the grid carried out to the ring ([the grid to the ring](#the-grid-to-the-ring)), Wylie Way and Maeve's Crossing ([streets off the grid](#streets-off-the-grid)):

| Thing | Downtown grid, out to the ring | Other roads | Total |
|---|---|---|---|
| Road features | 58 grid street features: 54 `residential` and the four 4th streets, `secondary` end to end | 12: 8 `primary`, Epsilon Loop Road, Nanosecond Way and Maeve's Crossing, `secondary`, and Wylie Way, `residential` | 70 |
| Intersections | 434 of grid streets alone, and 17 where a grid street meets a road out of downtown: 5 on the old square's edge and 12 in the band | 69: 56 where a grid street meets Radius Road, 12 where a road meets Radius Road or Shore Road, Maeve's Crossing's two ends among them, Airport Way at Nanosecond Way, and Wylie Way's two ends on North 4th and North 5th Streets | 522 |
| Segments | 892 blocks, from 86 m at the ring to 210 m, two of them cut by Wylie Way | 96, from 84 m to about 6.2 km: Radius Road's 62, the roads out of downtown cut at the 9th to 11th streets, Shore Road's 6, Wylie Way's one block, Maeve's Crossing's one, and the rest | 988 |
| Segments with a scheduled bus on them | 76: 33 of route 7 and 43 of routes 9, 10 and 11 | 74, 62 of them route 1's on Radius Road | 150 |
| Segments with two or more bus routes | 8: six blocks of South 4th Street (routes 7 and 11), West 8th Avenue from Equator Street to the first street north (9 and 11), East 2nd Avenue from South 4th to South 5th Street (10 and 11) | 4 | 12 |
| Segments on a detour path | 22, 15 of them with no scheduled bus | none | 22 |

The intersections by class: 348 of two `residential` streets, 84 of a `residential` and a `secondary` street, 4 of two `secondary` streets (the corners of route 7's ring), 61 of a `primary` road and a `residential` street, 10 of a `primary` road and a `secondary` street, 9 of two `primary` roads, 1 of three `primary` roads (Shore Road, Northeast Boulevard and Airport Way), and 5 of a `primary` road and two `residential` streets, where the roads out of downtown meet the old square's edge. Of the 988 segments, 91 are `primary`, 99 `secondary` and 798 `residential`.

| Route | Length | Segments | Intersections crossed mid-trip | Stops at an intersection |
|---|---|---|---|---|
| 7 Downtown Circulator (loop) | 6,403 m | 33: blocks of about 200 m on the 4th streets, one of them cut in two by Wylie Way | 32, plus the corner where it starts and ends | 4, all at ring corners |
| 9 Crosstown | 3,798 m | 20: 16 blocks of North 2nd Street and 2 of each 8th Avenue, the first half of one of them | 19 | 5 |
| 10 East Second Avenue | 2,849 m | 15: 2 of North 8th Street, the first half of one of them, and 13 of East 2nd Avenue, the last 149 m of 199 | 14 | 6 |
| 11 Zero Market Connector | 3,049 m | 16: 5 of West 8th Avenue, the first half of one of them, 10 of South 4th Street and 149 m of one of East 2nd Avenue | 15 | 4, two of them route 7's ring corner and the crossing with route 10 |
| 1 Radius Loop (loop) | 15,291 m | 62: the whole of Radius Road, cut at every street that meets it | 61, plus the corner where it starts and ends | 12 within 5 m of one |
| 2 North Shore | 8,208 m | 3: Meridian Avenue North 1,875 m, Shore Road 6,161 m, Equator Street West 173 m | 2, plus one at each terminal | 4, both mid-trip intersections among them |

Every other bus route runs on 1 to 5 segments and crosses 0 to 5 intersections. Outside the ring a segment is kilometres long, so routes 7, 9, 10 and 11, and route 1 on the ring, are the routes whose traffic a tool can see block by block. The grid reaches Radius Road on every line ([the grid to the ring](#the-grid-to-the-ring)), and Epsilon Loop Road is alone on Epsilon Isle.

The stadium and the depots changed none of this, Antipode Yard included: its lead runs in a tunnel and its tracks are not streets. Its site, plaza and gates are not streets ([M9](validation.md#map) keeps the site and the plaza off every road), and its corner of Equator Street East and Radius Road is the intersection `equator-street-east--radius-road`. A depot's gate is not an intersection and its yard is not a street ([depots](base-map.md#depots)): a bus deadhead joins the streets at the point on its road nearest the gate.

The university changed none of it either. Its site keeps off every road ([M9](validation.md#map)), and its footways are not streets ([M12](validation.md#map)): none is a segment, none meets a road at an intersection, and it added nothing to the counts.

The airport added two roads. Airport Way runs 916 m from the corner of Shore Road and Northeast Boulevard, continuing the boulevard, to Nanosecond Way, the kerb in front of the terminal, which it meets 85 m south-east of the kerb's middle. That corner was `northeast-boulevard--shore-road` and is now `airport-way--northeast-boulevard--shore-road`, so the three segments that meet there take new ids: Shore Road's two, which route 5 runs on, are `shore-road/equator-street-east/airport-way--northeast-boulevard` and `shore-road/airport-way--northeast-boulevard/meridian-avenue-north`, and Northeast Boulevard's, which route 6 runs on, is `northeast-boulevard/radius-road/airport-way--shore-road`. Their lengths do not change, and no record named the old ids. The new segments are Airport Way's one and Nanosecond Way's two, of 246 m and 416 m. No bus runs on them yet ([airport-buses](../../plans/airport-buses.md)). The airport's runway, taxiways and apron are not streets: they lie inside its site, which touches no road ([M9](validation.md#map), [M19](validation.md#map)).

## Principles

**Inherited**
- [One source of truth](../principles.md#one-source-of-truth): segments and intersections are derived from the map, never stored beside it.
- [Legible over realistic](../principles.md#legible-over-realistic): an id says which street and which corners, and a person can find any segment on the map from its id.
- [OpenStreetMap vocabulary](../principles.md#openstreetmap-vocabulary): streets stay OSM ways tagged by `highway`. Junctions are found from geometry, as a router would find them from shared nodes.

## Open questions

1. Settled 2026-12-14 by the project owner: the downtown grid joins Radius Road by five roads ([roads out of downtown](#roads-out-of-downtown)). Whether a bus route runs on them is a later question.
2. Whether roads should share junction nodes in the map itself, which an OSM export would need ([base-map.md open question 2](base-map.md#open-questions)). The derived intersections give every junction's place, so an export could add the nodes.
3. The tolerances (1 m for roads to meet, 2 m for a path along a road, 5 m for a stop from a road) are first guesses from the seed.
4. Settled 2026-12-14, when the grid reached the ring and two new streets crossed the Epsilon Line: every place a road crosses a surface rail line at grade is mapped as a level crossing, a point tagged `railway=level_crossing` as OpenStreetMap tags one ([level crossings](#level-crossings)). That is the consistent answer, so the 30 crossings that were there before, untagged, are mapped too, not only the two new ones.
