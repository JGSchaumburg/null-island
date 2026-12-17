# Principles

## Purpose

Null Island is a small fictional island city. Its transit agency is SimTA, the Sim Transit Authority. City Hall stands at latitude 0, longitude 0 (WGS84). The place being Null Island outranks a clean report from any tool: when a check flags a point for being near 0, 0, the project accepts that notice by name and the island does not move.

The project publishes realistic GTFS Schedule and GTFS Realtime feeds for SimTA, always on, and a display-only map of the city. Transit data tools can be developed, tested and demonstrated against it. The system is small enough to hold in your head and to match every row of data to something on the map. It is big enough to be a real feed.

## Future extensions

These are named so the design leaves room for them. Each is out of scope for the first specs and needs its own spec before it is built:

- disruption factors (delays, cancellations, detours, service alerts), chosen through [profiles](behaviors/determinism.md#profiles). The [disruption framework](behaviors/disruption.md) specifies them. Dwell scatter, running-time delays, cancellations, detours and alerts are built
- station pathways
- fares
- ridership and passenger events
- demand-response service
- an OpenStreetMap export
- a ferry as a fourth mode
- daylight-saving time, which would change the schedule feed and so is a change to the world, never a profile
- operational feeds (TODS, TIDES) with non-revenue movement and depots. [Depots and non-revenue movement](behaviors/non-revenue.md) designs them. The depots are on the map and the TODS export is built ([the operations feeds](behaviors/non-revenue.md#the-operations-feeds)). TIDES is planned

## How to read the principles

The principles below are decisive. Each one picks a side so that an implementer can settle a case no rule covers.

## One world for everyone

There is one Null Island. It is a static map, designed and extended by pull request. Nobody builds a private variant, and no feature exists to let a user generate their own city. When a tool needs something the world lacks, the world gains it through a reviewed change that everyone then shares.

## One source of truth

The base map, the transit network and the service definition are data files in this repo. Every feed, map and image is generated from them and is never edited by hand. If a generated output is wrong, the fix goes into the source data or the generator. A generated file in a pull request that does not match a regeneration from source is a defect.

## Deterministic

The state of the system is a pure function of time, profile and seed, for a given build. Any moment can be reproduced exactly and asked for directly, at any speed, without replaying earlier moments. No output depends on wall-clock time except through the time it was asked for, and nothing depends on hidden state, request order or randomness without a seed. Every random number is computed from a key naming what it is about, never taken from a stream. See [determinism](behaviors/determinism.md).

## Perfect first

The `baseline` profile runs exactly on schedule: every vehicle departs and arrives at its scheduled second. Disruptions come later as factors, enabled by profiles and driven by a pinned seed. Never add noise to the baseline to make it look real.

## OpenStreetMap vocabulary

Map features carry the tags OpenStreetMap uses for the same thing, so an OSM export can be generated later for tools that need a street network, such as trip planners and routers. Invent a property only when OSM has no tag for it, and list it in the schema. Nothing from this project is ever uploaded to OpenStreetMap.

## Display only

The map shows the city and its vehicles. It offers no player interaction: nobody can place, move, delay or control anything in the world from a client. A viewer may move the camera and choose the time and the profile it looks at. That is all. A profile chooses how the one world's service is reported; it changes nothing in the world.

## Legible over realistic

When realism and legibility conflict, legibility wins. A person should be able to look at any stop, trip or vehicle in the data and find it on the map, and predict the schedule from the service definition. Prefer round numbers, readable ids, regular headways and simple motion over detail that only makes the system harder to reason about. Realism enters through profiles, not through the base.
