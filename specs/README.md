# Specs

This directory says what should be true about Null Island. Code is brought into line with it. If a spec and the code disagree, the code is wrong or the spec is changed first.

The method is carried by the `specops` skill in [`.agents/skills/specops`](../.agents/skills/specops/SKILL.md). Work in flight is tracked in [`plans/`](../plans/README.md).

## Layout

| Path | What it covers |
|---|---|
| [`principles.md`](principles.md) | The purpose of the project and the principles that settle cases no rule covers |
| [`architecture.md`](architecture.md) | Repo layout, what is source and what is generated, build, CI, container and hosting |
| [`world/format.md`](world/format.md) | World files: canonical GeoJSON, gitsheets records and how to write them, ids, coordinates, the distance rule |
| [`world/base-map.md`](world/base-map.md) | Base map schema and the OpenStreetMap tags it uses |
| [`world/streets.md`](world/streets.md) | Streets as segments and intersections, derived from the base map, and bus paths matched to them |
| [`world/transit-network.md`](world/transit-network.md) | The transit sheets (stations, stops, lines, routes, stop lists) and the alignments |
| [`world/service.md`](world/service.md) | The service sheets (services, periods, modes, headways), trips, stop times, vehicle blocks |
| [`world/validation.md`](world/validation.md) | Rules every world change must pass |
| [`feeds/gtfs-schedule.md`](feeds/gtfs-schedule.md) | The GTFS Schedule feed and its validator gate |
| [`feeds/gtfs-realtime.md`](feeds/gtfs-realtime.md) | The GTFS Realtime feeds and how vehicle state is computed |
| [`api/endpoints.md`](api/endpoints.md) | HTTP endpoints, time and profile parameters, the profile prefix and cookie, errors and caching |
| [`behaviors/determinism.md`](behaviors/determinism.md) | State as a function of time, profile and seed; profiles; dated entries of named profiles; keyed random draws |
| [`behaviors/dwell-scatter.md`](behaviors/dwell-scatter.md) | The first disruption factor: dwell scatter, how lateness carries, and the predictions |
| [`behaviors/disruption.md`](behaviors/disruption.md) | The disruption framework: factor kinds, disruption records, effective windows, composition, what each kind does to each feed |
| [`behaviors/traffic.md`](behaviors/traffic.md) | Traffic for buses: typical speeds and signal waits, slowdown and wait records, the motion model, ground truth, and the decisions of 2026-12-13 |
| [`behaviors/non-revenue.md`](behaviors/non-revenue.md) | Depots, the vehicle day, deadheads, the fleet, what each feed shows of non-revenue movement, the owner's decisions of 2026-12-14, and the TODS files they will fill |
| [`screens/map-viewer.md`](screens/map-viewer.md) | The browser map viewer |
| [`proposals/`](proposals/README.md) | Proposals for the owner to read. Not specs: nothing is built from one until it is accepted, and an accepted one becomes a pointer to the specs it moved into |

## Conventions

- Each spec states rules precisely enough to build and test against.
- Each spec ends with **Open questions**. An open question is not decided. Do not guess an answer in code; settle it in the spec first.
- Names of places, stations and lines are provisional. Ids are not.
- Times are UTC. Distances are metres unless a unit is given.
- Links between specs are relative. Principles are linked by their heading anchor in `principles.md`.
