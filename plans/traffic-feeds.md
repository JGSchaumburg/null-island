---
status: planned
depends: [traffic-motion]
specs:
  - specs/feeds/gtfs-realtime.md
  - specs/behaviors/traffic.md
---

# Plan: held buses and honest predictions

## Scope

In: VehiclePositions with a bus at a piece's speed, held at a stop line at speed 0 and `IN_TRANSIT_TO` its next stop, and TripUpdates that predict a bus in transit with expected speeds and waits for the rest of its leg ([buses on streets](../specs/feeds/gtfs-realtime.md#buses-on-streets)).

Out: the truth endpoints ([traffic-truth](traffic-truth.md)).

## Implements

- `specs/feeds/gtfs-realtime.md`: buses on streets.

## Approach

1. `_vehicle` places a bus on a piece, at a stop line or at a stop, with its status and speed.
2. `block_at` predicts the current leg from the piece, the expected rest of a wait and the expected legs ahead.

## Validation

- [ ] A held bus is `IN_TRANSIT_TO` at speed 0 at the stop line, never `STOPPED_AT`, also on a detour path.
- [ ] Predictions never use a draw ahead of the bus, and predicted times never go backwards.
- [ ] The second decoder and the viewer's headless test pass.

## Risks / unknowns

- **Viewer motion.** The viewer slides between positions. At high speed a red inside one update is not seen. The spec accepts it.
