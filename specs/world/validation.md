# World: validation

## Rule

Every change to the world must pass every rule below. The validator checks them all, reports every failure with the world id or record path, and exits non-zero on any failure. CI runs it on every pull request.

The validator is the `null-island validate` command ([architecture.md](../architecture.md#repo-layout)). It reads the files in the working tree, not a commit, so it sees uncommitted edits too. It prints one line per failure, `<code> <world id or record path>: <what is wrong>`, then a summary line, and exits 1 if any rule fails and 0 if none does.

## Applies To

`world/map.geojson`, `world/alignments.geojson`, every sheet config in `.gitsheets/`, and every record under `world/transit/`, `world/service/` and `world/disruptions/` and `world/traffic/`.

## Details

Each rule has a stable code so reports and tests can name it. A rule marked planned is part of the contract now and is checked from the pull request of the plan that builds it.

### Form

| Code | Rule |
|---|---|
| F1 | Each GeoJSON world file is in canonical form ([format.md](format.md#canonical-geojson-form)). |
| F2 | Every GeoJSON id matches `<kind>/<slug>` with a known kind and a valid slug, and equals `properties.id`. |
| F3 | World ids are unique across all world files and sheets. |
| F4 | Every base map feature, and every station, stop, line and route record, has a non-empty `name`. Alignment features carry only an id ([transit-network.md](transit-network.md#alignments)) and have no name. |
| F5 | Every feature's geometry type and tags match its kind's row in [base-map.md](base-map.md) or [transit-network.md](transit-network.md#alignments), and it has no tags the spec does not list. Every station's and line's `tags` match its mode exactly ([transit-network.md](transit-network.md#osm-tags)). |
| F6 | Coordinates have at most 5 decimals and lie within -0.1 to 0.1. |
| F7 | Polygons are valid, closed, and follow the right-hand rule. |

### Records

| Code | Rule |
|---|---|
| R1 | Every sheet config named in [transit-network.md](transit-network.md#sheets), [service.md](service.md#sheets), [traffic.md](../behaviors/traffic.md#the-typical-day) and [disruption.md](../behaviors/disruption.md#the-record-sheets) (the built sheets) exists and gitsheets opens it: it parses, gives `root`, `path` and `schema`, the path template and the schema compile, and every field the template uses is required by the schema. |
| R2 | Every record file is canonical: gitsheets serializes the parsed record to the same bytes. |
| R3 | Every record passes its sheet's schema. |
| R4 | Every record sits at the path its sheet's template renders from it. |
| R5 | No file under a sheet's root is anything but a record of that sheet. |

`gitsheets check <sheet> <file>` checks R2 and R3 for one file.

### Map

| Code | Rule |
|---|---|
| M1 | `poi/city-hall` and `station/city-hall` are at exactly 0, 0. |
| M2 | Each island has a coastline equal to its exterior ring. |
| M3 | Districts on an island do not overlap by more than 1 m², and with lakes they cover the island except for at most 100 m² in all. The allowance absorbs slivers from rounding coordinates to 5 decimals. |
| M4 | Roads, parks, districts, buildings, building parts, venue sites, pitches, plazas, footways, entrances, parking areas, depot sites, parking spaces, gates, depot tracks, runways, taxiways, aprons and boarding gates lie on land: no point of them is more than 2 m off land. The allowance absorbs slivers along the coast from rounding coordinates to 5 decimals. A causeway, a road tagged `embankment=yes`, may cross a lake instead: no point of it is more than 2 m off its island, lakes included, both its ends are on land within the same 2 m, and some of it is off land, since a causeway that crosses no lake is a road mistagged ([causeways](base-map.md#rules-per-kind)). |
| M5 | Each bridge crosses water and its `carries` names an existing alignment. |
| M6 | Buildings do not overlap each other, roads, or rail and bus alignments. Subway alignments run underground and may pass under buildings. |
| M7 | Every building part belongs to a building: its slug is that building's slug, a hyphen and more, and it lies inside that building with at most 1 m to spare. Its `height` is a number above its `min_height`, which is 0 or more, and no more than its building's `height` or 300 m. Every `building:colour` is `#rrggbb`. |
| M8 | Two parts of one building that cover the same ground do not overlap in height: one's `min_height` is at or above the other's `height`. |
| M9 | Each stadium site has a `capacity` that is a whole number above 0 and holds exactly one building tagged `building=stadium` and at least one pitch, each within 1 m. Each university site has a non-empty `short_name`, `demand:students` and `demand:staff` that are whole numbers above 0 and a `demand:beds`, when present, that is a whole number of 0 or more, and holds at least one building tagged `building=university`, within 1 m. Each aerodrome site has an `iata` of three capital letters and `demand:passengers_year` and `demand:passengers_day` that are whole numbers above 0, and holds exactly one building tagged `aeroway=terminal` and at least one runway's paved surface, within 1 m. A building's `aeroway`, when present, is `terminal`. A venue site (a stadium, a university or an aerodrome) and a plaza overlap no road and no rail or bus alignment. Every pitch and plaza lies inside a venue site, within 1 m, and under no building or building part. |
| M10 | Every entrance lies within 1 m of a building's outline, except a parking area's entrance: one whose slug is a parking area's slug, or that slug, a hyphen and more. That one lies within 2 m of a road and no more than 40 m from its parking area. Every building tagged `building=stadium` has at least four entrances on its outline, and every venue site holds at least one entrance tagged `entrance=main`. |
| M11 | A venue site's `nearest_station` is the world id of a station no more than 800 m from the nearest of the site's main entrances (`entrance=main`, inside the site within 1 m), and no other station is nearer to them: the station the venue faces. An aerodrome may leave it out while no station is within 800 m of its main entrances, and must name it once one is: an airport names the station that serves it once one exists. |
| M12 | A footway is not a street. No more than 1 m of it lies within 1 m of a road, so it may cross a street but never runs along one, and it crosses no building's interior. The street model reads only `road` features, so no footway is a segment or meets a road at an intersection. |
| M13 | Every feature whose slug is a venue site's slug, or begins with that slug and a hyphen, lies inside that site, within 1 m. |
| M14 | Each parking area has a `capacity` that is a whole number above 0 and at least one entrance, except a depot's apron (a parking area inside a depot site, within 1 m), which its depot's gates serve. It overlaps no road, footway, rail or bus alignment, venue site, building, building part, pitch, plaza, park, lake or other parking area, and lies at least 10 m from every station and stop. |
| M15 | Each depot site has a `capacity` that is a whole number above 0. A `depot=bus` site is `landuse=industrial` with `industrial=depot`, and a `depot=train` or `depot=subway` site is `landuse=railway` with no `industrial`. A site overlaps no road, no rail or bus alignment, no park, lake, venue site, parking area outside it or other depot, and no station or bus stop lies within 20 m of it. |
| M16 | A `depot=bus` site holds a parking apron and at least one gate, and its `capacity` equals the number of parking spaces in it and the apron's `capacity`. Every parking space lies inside a depot site, within 1 m, and inside a parking apron. Every gate lies within 1 m of a bus depot's outline and within 15 m of a road. A building tagged `amenity` (`car_wash` or `fuel`) lies inside a bus depot, and one tagged `railway=workshop` inside a train or subway depot. |
| M17 | A `depot=train` or `depot=subway` site has at least one lead: a track with `joins`. A track's `railway` is `rail` in a train depot and `subway` in a subway depot. Every track lies inside a depot site, within 1 m, except a lead, which has one end inside its depot site and the other within 1 m of the alignment it `joins`, a line of the same mode. No track crosses a road, unless it is `tunnel=yes`. A track with `tunnel` is a subway lead with `tunnel=yes` and `layer=-1`, whose end inside its depot site is the portal, and a track has `layer` only with `tunnel=yes`. |
| M18 | A runway is one straight line with a `width` in metres above 0. Its `ref` is two runway numbers from `01` to `36` as `NN/NN`, the first at its first point and the second at its last, each within 5 degrees of the heading along the runway from that end, in tens of degrees. Its paved surface, the line widened by half its width on each side and square at the ends, lies inside an aerodrome site within 1 m, and overlaps no road, building, building part, parking area or other runway's paved surface. |
| M19 | A taxiway has a `width` in metres above 0, its paved surface lies inside an aerodrome site within 1 m, and it touches a runway's or another taxiway's paved surface within 1 m. An apron lies inside an aerodrome site within 1 m and touches a taxiway's paved surface within 1 m. A gate lies inside an aerodrome site, within 1 m of the outline of a building tagged `aeroway=terminal` and within 1 m of an apron, and no two gates in one aerodrome share a `ref`. A taxiway and an apron are not streets: they lie inside a site that touches no road ([M9](#map)), and the street model reads only `road` features. |
| M20 | No strait and no sea's label lies on land, more than 2 m from the shore, and every `label_point` lies inside the feature it labels, so a changed coastline leaves the water and the labels where a reader expects them. |
| M21 | Every `depot` feature has one `depots` record and every record names a `depot` feature. A depot serves only lines or routes of its own mode: a `depot=bus` site routes, a `depot=train` site rail lines, a `depot=subway` site subway lines. Every line and route is served by exactly one depot. A bus depot has a gate on a road of the same network as the roads nearest the first and last stops of each route it serves. A rail or subway yard has a lead that joins an alignment from which each line it serves is reachable over the alignments of its mode, joined where two share a point within 1 m ([depots](../behaviors/non-revenue.md#depots)). A bus depot's record has no `reverse_s`: a bus does not change ends. |
| M22 | A depot's `capacity` is at least its fleet, the peak of its blocks plus a fifth of it rounded up, and no two depots of one mode have unit numbers in common ([the fleet](../behaviors/non-revenue.md#the-fleet)). |
| M23 | A unit is never on two blocks at once. For every two services that run on consecutive days, the first on a day and the second on the next, a depot's last sign-off of the first is before its first report of the second: `a_n + D_in + sign_off_s < 86400 + d_1 - pull_out_s - D_out - report_s`, with the last arrival `a_n` over its blocks of the first service, the first departure `d_1` over its blocks of the second, and `D_in` and `D_out` the planned running times of the depot's longest pull-in and pull-out. A bus depot's are its longest over every terminal it serves, every service and every period ([the vehicle day](../behaviors/non-revenue.md#the-vehicle-day), [the fleet](../behaviors/non-revenue.md#the-fleet)). |

### Network

| Code | Rule |
|---|---|
| N1 | Every station and bus stop is on land (inside an island and outside every lake). |
| N2 | Every alignment lies on land except within 10 m of a bridge that carries it. |
| N3 | Every `line` and `station` in `line-stations`, and every `route` and `stop` in `route-stops`, names an existing record. A line lists only stations of its own mode. |
| N4 | Every listed stop lies within 3 m of its alignment, and the stops are in `sequence` order along it. A loop's last stop is its first stop at the end of the alignment. |
| N5 | Every station and bus stop is served by at least one line or route. |
| N6 | `ref` is unique within a mode; a line's id is `<mode>-<ref in lowercase>` and a route's is `bus-<ref in lowercase>`. |
| N7 | Each bus stop's `tags.route_ref` equals the refs of the routes that list it. |
| N8 | Station names are unique within a mode. Two stations of different modes may share a name only if they are no more than 300 m apart. |
| N9 | Bus stop names are unique. |
| N10 | Every line and route has exactly one alignment, every alignment has a line or route, and every line and route has at least two stops. |
| N11 | `run_time_s` is not set on the last record of a line or route. |

### Streets

The rules of the [street model](streets.md) and of [traffic](../behaviors/traffic.md#validation):

| Code | Rule |
|---|---|
| T1 | No two road features share more than a point: no more than 1 m of one lies within 1 m of the other. |
| T2 | No road slug contains `--` or is digits alone, so every [intersection id](streets.md#intersections) is unambiguous. |
| T3 | Every edge of a bus alignment lies within 2 m of one road feature along its whole length. A shape that leaves the streets fails here. |
| T4 | Every bus stop lies within 5 m of a road. T3 and N4 imply it, since a stop lies within 3 m of an alignment that lies within 2 m of a road. It is checked on its own so that a stop off its street is reported as one. |
| T5 | `street-speeds` has a `class` record for every class a segment has, every service and every period, so every segment has a speed. No two records at one level of the cascade match the same segment, service and period. The same for `signals` and intersections, except that no `signals` record is needed: an intersection with none has no signal. |
| T6 | Every name in `streets`, `segments`, `intersections` and `areas` of a `street-speeds`, `signals`, `slowdowns` or `waits` record is an existing road, derived segment or intersection id, or district. Every name in a `street-speeds` or `signals` record's `services` and `periods` is an existing record. No list names one thing twice. |
| T7 | A `street-speeds` or `signals` record has exactly one of its place fields. A `signals` record has `low_s` and `high_s` or `cycle_s`, never both, and its `low_s` is not above its `high_s`. `offset_s` is given only with `cycle_s` and is below it, and `frequency × cycle_s` is a whole number. |
| T8 | The roads on each island form one network: every road that lies within 2 m of an island is joined to every other such road through the street model's intersections ([one network per island](streets.md#one-network-per-island)). |
| T9 | Every place where a road crosses the alignment of a `rail` line, other than where the line ends or within 1 m of a bridge, has exactly one `level-crossing` point within 1 m of it, and every `level-crossing` point lies within 1 m of such a place ([level crossings](base-map.md#level-crossings)). |
| T10 | The stub rule: no segment of the street model is shorter than 60 m, so no dead end is either ([the grid to the ring](streets.md#the-grid-to-the-ring)). |

### Service

| Code | Rule |
|---|---|
| S1 | Every `headways` record names an existing service and period, and each key in its `overrides` names an existing line or route. |
| S2 | Every line and route runs in at least one period of at least one service. |
| S3 | Periods do not overlap, and each starts before it ends. |
| S4 | Services cover each weekday exactly once, and each `start_date` is on or before its `end_date`. |
| S5 | There is one `modes` record for each of `subway`, `rail` and `bus`, with the `route_type` given in [service.md](service.md#fields). |

### Disruptions

The rules D1 to D18 of the [disruption framework](../behaviors/disruption.md#validation), for every record under `world/disruptions/`:

| Code | Rule |
|---|---|
| D1 | Every record id is a factor name, unique across the disruption sheets, and not a named profile or rule factor. |
| D2 | `added`, `start` and `end` are real dates. |
| D3 | `start` is not before `added`, and `end` is after the start. |
| D4 | `profiles` names named profiles other than `baseline`, once each. |
| D5 | `routes`, `services`, `periods` and `stops` name existing records, once each. |
| D6 | `between` names two different stops served once by every listed route. A cancellation's `stops` are served once by every listed route and are not its first or last stop. A loop takes no direction 1. |
| D7 | `low_s` is not more than `high_s`. |
| D8 | Alerts are attached to an existing record, at most one per record, with no fields of their own window, or stand alone with a window, profiles and an informed entity. Every detour has an attached `DETOUR` alert. |
| D9 | A detour's route is a bus route, and its `leave` and `rejoin` stops are served in that order with a stop between. |
| D10 | A detour's path has at least two points, on land, rounded to 5 decimals, from within 3 m of `leave` to within 3 m of `rejoin`. |
| D11 | A detour's path runs along streets: at most 1 m of it is farther than 10 m from every road. |
| D12 | Replacement stops are existing bus stops the route does not serve or temporary stops, existing ones within 3 m of the path, all in the order the trip meets them, with times, given or derived, that only go forward. |
| D13 | No two detours on one route can apply to the same direction on the same service date. |
| D14 | A temporary stop has a slug, a name and a position on land, within 3 m of the path, within 10 m of a road and more than 3 m from every bus stop. |
| D15 | A detour's alert names each of its temporary stops in its description. |
| D16 | Every edge of a detour's path lies within 2 m of one road along its whole length. |
| D17 | A slowdown or wait has exactly one place field, and its low is not above its high. |
| D18 | A slowdown or wait matches a segment or intersection that a bus route or detour path uses: a segment it runs on or an intersection it crosses mid-trip. |

### Not rules

Counts of stations, stops and lines describe the seed. The validator may report them, but a count is never a failure.

## Principles

**Inherited**
- [One world for everyone](../principles.md#one-world-for-everyone): one bar for every contribution, checked by machine.
- [Legible over realistic](../principles.md#legible-over-realistic): rules N1 and N4 keep every stop where a reader expects it.

## Open questions

1. The tolerances (1 m for two roads to meet, 2 m for a bus alignment or detour path along a road, 5 m from a bus stop to a road, 3 m for stops on alignments and for a detour path's ends and replacement stops, existing or temporary, 10 m from a road for a detour path, 10 m around bridges, 300 m for interchanges, 100 m² of district slivers, 2 m off land, 800 m from a venue's main entrances to its nearest station, 20 m from a depot to a station or stop, 15 m from a gate to its road, 1 m from a lead to its line, 1 m for an aeroway outside its site or from what it touches, 5 degrees for a runway number, 1 m from a level crossing to its road and line, 60 m for the shortest segment, 1 m for two alignments of a mode to join for a yard's reach) are first guesses from the seed and may need tuning.
2. Whether a minimum spacing between bus stops on a route should be a rule.
