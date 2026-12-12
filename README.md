# Null Island

Null Island is a small made-up island city with its city hall at latitude 0, longitude 0. Its transit agency, **SimTA** (the Sim Transit Authority), runs a subway, a rail network and buses, and will publish real GTFS Schedule and GTFS Realtime feeds.

It exists so transit data tools can be built, tested and demonstrated against a system a person can fully understand: small enough to hold in your head, big enough to be a real feed.

![Sketch map of Null Island: a round main island with a downtown grid, two subway lines crossing at City Hall, two rail lines, eight bus routes, and Epsilon Isle to the southwest](docs/images/sketch-map.png)

## Status

Just started. Nothing is published yet: no feed, no service, no map viewer. The seed world is in [`world/`](world/) and the design is written down as [specs](specs/README.md), with the work ahead in [plans](plans/README.md). Station, line and place names are provisional.

## The seed network

| Mode | Lines or routes | Stations or stops |
|---|---|---|
| Subway | 2 (Vermilion, Cerulean), crossing at City Hall | 14 stations |
| Rail | 2 (Headway Line, Epsilon Line) from a shared downtown terminal; the Epsilon Line crosses a 1 km bridge to Epsilon Isle | 9 stations |
| Bus | 8, including a ring route, shore routes, a downtown circulator and a shuttle on Epsilon Isle | 99 stops |

About 90 route km. Local time is UTC.

## Principles

- **One world for everyone.** The island is a static map, designed and extended by pull request.
- **One source of truth.** The base map and the transit system are defined as data in this repo. Feeds and maps are generated from it, never edited by hand.
- **Deterministic.** The state of the system at any moment is a function of time, scenario and seed, so any moment can be reproduced.
- **Perfect first.** The system starts out running exactly on schedule. Disruptions are layered on as named, seeded scenarios.
- **OpenStreetMap vocabulary.** Map features are tagged the way OSM tags them, so an OSM export is possible later. Nothing from here is ever uploaded to OpenStreetMap.
- **Display only.** The map shows the city. Nobody plays it.

The full statements are in [specs/principles.md](specs/principles.md).

## How to regenerate the sketch

With Python 3 and `shapely`, `matplotlib` and `pillow` installed, run `python tools/sketch/generate.py` then `python tools/sketch/verify.py`. See [tools/sketch](tools/sketch/README.md).

## How this repo works

This project is spec-driven. `specs/` says what should be true, and `plans/` tracks work in flight. The `specops` skill in `.agents/skills/specops` carries the method.

## License

Apache License 2.0. See [LICENSE](LICENSE).

A project of [Jarvus Innovations](https://jarv.us).
