# Null Island

Null Island is a small made-up island city with its city hall at latitude 0, longitude 0. Its transit agency, **SimTA** (the Sim Transit Authority), runs a subway, a rail network and buses, and publishes real GTFS Schedule and GTFS Realtime feeds.

It exists so transit data tools can be built, tested and demonstrated against a system a person can fully understand: small enough to hold in your head, big enough to be a real feed.

## Status

Just started. Nothing is published yet. The design is being written down as specs before anything is built.

## Principles

- **One world for everyone.** The island is a static map, designed and extended by pull request.
- **One source of truth.** The base map and the transit system are defined as data in this repo. Feeds and maps are generated from it, never edited by hand.
- **Deterministic.** The state of the system at any moment is a function of time, scenario and seed, so any moment can be reproduced.
- **Perfect first.** The system starts out running exactly on schedule. Disruptions are layered on as named, seeded scenarios.
- **OpenStreetMap vocabulary.** Map features are tagged the way OSM tags them, so an OSM export is possible later. Nothing from here is ever uploaded to OpenStreetMap.

## How this repo works

This project is spec-driven. `specs/` says what should be true, and `plans/` tracks work in flight. The `specops` skill in `.agents/skills/specops` carries the method.

## License

Apache License 2.0. See [LICENSE](LICENSE).

A project of [Jarvus Innovations](https://jarv.us).
