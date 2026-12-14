---
status: planned
depends: [airport]
specs:
  - specs/world/transit-network.md
  - specs/world/service.md
  - specs/world/base-map.md
---

# Plan: R1 to the airport

## Scope

In: the R1 Headway Line extended 0.8 km past Headway Heights, its terminus today, to a new Airport station at Grace Hopper International Airport's terminal. The ground for it is kept clear: straight out from Headway Heights station along the frame's u = 0, between Lot B and Airport Way, to beyond Nanosecond Way.

It needs:

- **The alignment.** `line/rail-r1` lengthened from Headway Heights station to the Airport station, about 800 m, every point on land (N2).
- **The station.** `station/airport`, rail tags, within 300 m of the terminal's main entrance and so within 800 m of it, and a station building with `building=train_station` landside of Nanosecond Way, clear of it (M6). The aerodrome then names `nearest_station = "station/airport"`, which M11 requires once a station is that near.
- **Stops and times.** A `line-stations` record for the new station after Headway Heights. Headway Heights stops being the terminus. At the mode's 50 km/h and 45 s a stop, an all-stops trip from Origin Terminal takes 11:23 to the airport. The schedule rule sets every time: no hand-written trips.
- **The crossing of Shore Road.** The track leaves Headway Heights station across Shore Road near its corner with Northeast Boulevard and Airport Way. A level crossing or a short bridge, decided in this plan, and said in the spec.

Out: express trains (airport-express), buses (airport-buses), service after midnight (airport-late-service).

## Implements

- `specs/world/transit-network.md`: R1's stations and length.
- `specs/world/base-map.md`: the station building and the aerodrome's `nearest_station`.
- `specs/world/service.md`: nothing new: the existing rules give the times.

## Approach

1. Draw the extension from the station's point straight along the kept corridor.
2. Add the station and its line-stations record in one gitsheets call.
3. Set `nearest_station` in `tools/world/airport.py`, and the station building there too.

## Validation

- [ ] `null-island validate` passes, M11 among them with `nearest_station` set.
- [ ] The schedule has R1 trips to and from Airport, and the all-stops run from Origin Terminal is 11:23.
- [ ] The GTFS validator passes.
- [ ] The pull request names every pin it moves, under the world-building phase.

## Risks / unknowns

- **Rail yard lead.** Bearing Yard's lead joins R1 between the downtown grid and Farebox Lane, far from this end. The extension must not change where it joins.
- **Pins.** R1's trips change, so its shapes, stop times and realtime pins change. This is world-building and needs the owner's word.
