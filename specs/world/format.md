# World: file format, ids and coordinates

## Rule

The world is two GeoJSON files and a set of gitsheets sheets, all under `world/`:

| Path | Holds | Format |
|---|---|---|
| `world/map.geojson` | The base map ([base-map.md](base-map.md)) | GeoJSON, one feature per line |
| `world/alignments.geojson` | The path of each line and bus route ([transit-network.md](transit-network.md#alignments)) | GeoJSON, one feature per line |
| `world/transit/<sheet>/` | Stations, stops, lines, routes and their stop lists ([transit-network.md](transit-network.md)) | gitsheets records |
| `world/service/<sheet>/` | When and how often vehicles run ([service.md](service.md)) | gitsheets records |
| `world/traffic/<sheet>/` | The typical day of traffic on the streets: speeds and signals. Planned ([traffic](../behaviors/traffic.md#the-typical-day)) | gitsheets records |
| `world/disruptions/<sheet>/` | Disruption records: running-time delays, cancellations, detours and service alerts, chosen through profiles ([disruption.md](../behaviors/disruption.md#the-record-sheets)) | gitsheets records |

Each sheet is declared by `.gitsheets/<sheet>.toml` at the repo root: its root directory, its path template and its schema. These files and the sheet configs are the only source of truth for the world. People change them by pull request, and every change must leave them in the canonical forms below.

Geometry stays in GeoJSON because it is geometry: polygons and long lines read best in map tools. Everything else about the transit system is a table of small records, and one record per file is what gitsheets gives: one thing to find, one file to edit, one line in a diff.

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

A file is canonical exactly when reading it and writing it back with these rules gives the same bytes. The validator checks this. The `null_island.geojson` module writes this form. It does not round: rounding to 5 decimals is the editor's job, and the validator checks it ([F6](validation.md#form)).

### Records

Transit and service data are [gitsheets](https://github.com/JarvusInnovations/gitsheets) records: one TOML file per record, at the path the sheet's template renders from the record's own fields, under the sheet's root.

- Each sheet's config, `.gitsheets/<sheet>.toml`, holds `[gitsheet] root`, `[gitsheet] path` and a `[gitsheet.schema]` JSON Schema with `additionalProperties = false`. The sheets, their templates and their fields are listed in [transit-network.md](transit-network.md#sheets) and [service.md](service.md#sheets).
- A record file is canonical when it is exactly the bytes gitsheets writes for that record: keys sorted, TOML as gitsheets serializes it. gitsheets defines the form; this project does not restate it.
- A record is valid when it passes its sheet's schema and sits at the path its template renders.
- Counts, minutes and seconds are TOML integers. Coordinates are TOML numbers: a float, except that a whole value is written as an integer (`lat = 0`, not `lat = 0.0`). That is how the gitsheets command line writes them, and `gitsheets check` rejects `0.0` as not canonical. The Python binding keeps an integer and a float apart, so tooling that writes through it must pass a whole coordinate as an integer.

### How records are written

Records live on the code branch, in the same tree as the specs and the build, and travel in the same pull request as any spec or code change they go with. They are not kept on a separate data branch or submodule, though gitsheets supports both: the world is small, changes to it are reviewed like code, and the build must read the world and the code from one commit.

There are two ways to change a record. Both end in the same canonical bytes.

1. **Through gitsheets.** `gitsheets upsert`, `gitsheets-axi upsert` or `patch`, or the Python binding's `transact`. Each call validates every record, writes canonical bytes and makes one commit on the checked-out branch. Pass a conventional commit message with `--message`. gitsheets writes the commit, not the working tree, so run `git checkout HEAD -- world/` afterwards to bring the files up to date. A bulk change goes in one call, so it is one commit.
2. **By hand.** Edit the TOML file, then run `gitsheets check <sheet> <file> --fix`, which validates it and rewrites it in canonical form. Commit it like any other file.

Sheet configs are read from the committed tree, so a change to `.gitsheets/` must be committed before gitsheets reads records with it.

### Ids

Every thing in the world has a world id of the form `<kind>/<slug>`.

- In GeoJSON files the id is the feature's `id`, and `properties.id` repeats it because many tools drop the top-level id. `kind` is one of the kinds in [base-map.md](base-map.md), or `line` or `route` in the alignments file.
- In a sheet the record's `id` field is the slug, and the kind is fixed by the sheet: `stations` gives `station`, `stops` gives `stop`, `lines` gives `line`, `routes` gives `route`. The record at `world/transit/stops/bus-0042.toml` has the world id `stop/bus-0042`. Records that only join or configure other records (stop lists, service records) have no world id.
- A field that refers to another record holds its slug: `station = "city-hall"`, `route = "bus-7"`.
- `slug` matches `[a-z0-9][a-z0-9+-]*`. It is readable: it says what the thing is, such as `city-hall`, `subway-v` or `radius-road`. Transit slugs do not use `+`.
- Bus stops are numbered: `bus-0001` and up, four digits. A new stop takes the next number never used before. A stop's street can change when it moves; its number cannot, so the number is the id.
- Ids are stable. Renaming a thing does not change its id. An id is never reused for a different thing, even after it is removed.
- World ids are unique across all world files and sheets.

World ids flow through to every output unchanged. A GTFS `stop_id`, `route_id` or vehicle id can be traced to a feature or record by reading it.

### Names

Every feature and every station, stop, line and route record has a `name`. Names of places, stations and lines are provisional and may change by pull request without changing ids.

### Coordinates

- GeoJSON: WGS84 longitude, latitude order, as RFC 7946 requires. No altitude.
- Records: separate `lat` and `lon` fields. A detour's `path` is the one record field that holds a line: an array of `[lon, lat]` pairs in GeoJSON order, because it is a short street path that belongs with the rest of the detour.
- Rounded to 5 decimal places, about 1.1 m.
- Every coordinate lies within longitude and latitude -0.1 to 0.1, about 11 km from 0, 0 in each direction.
- City Hall (`poi/city-hall`) and City Hall station (`station/city-hall`) are at exactly 0, 0.
- Polygon rings are closed and follow the right-hand rule: exterior rings counterclockwise, holes clockwise.

### The distance rule

All distances, lengths and speeds in this project use one planar rule: one degree of longitude or latitude is 111,320 m. The distance between two points is the Euclidean distance after scaling both axes by that factor.

At the equator this is within 1 percent of the true geodesic distance across the whole island. One rule used everywhere matters more than that error: the build, the realtime service, the viewer and a person with a calculator all get the same numbers. At this scale, 0.001 degrees is 111.32 m.

### Local time

Null Island keeps UTC. The IANA time zone is `Etc/UTC`, with no daylight saving.

## Principles

**Inherited**
- [One source of truth](../principles.md#one-source-of-truth): canonical GeoJSON and canonical records make every change a reviewable line diff.
- [Legible over realistic](../principles.md#legible-over-realistic): readable ids that flow unchanged into every output, and a distance rule a person can check by hand.

**Local**
- **Geometry in GeoJSON, tables in sheets.** A thing that is mostly coordinates (a district, a road, an alignment) is a GeoJSON feature. A thing that is mostly fields (a stop, a line, a headway) is a record. A stop's position is two fields, so it is a record.

## Open questions

1. Whether the two GeoJSON files should get an in-place formatter like `gitsheets check --fix`, in addition to the check. Records already have one.
