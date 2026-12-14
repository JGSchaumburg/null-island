---
status: planned
depends: [airport]
specs:
  - specs/world/transit-network.md
  - specs/world/streets.md
---

# Plan: buses to the airport

## Scope

In: route 5 Heights Shore and route 6 Northeast Boulevard extended to the terminal along Airport Way to a stop on Nanosecond Way, the kerb. Route 6 runs straight on from Northeast Boulevard. Route 5 leaves Shore Road at the corner and comes back to it, so it serves the airport as a branch out and back, or a new short pattern, decided in this plan.

It needs:

- **Alignments** along Airport Way and Nanosecond Way, every edge within 2 m of one road (T3).
- **A stop** at the terminal on Nanosecond Way within 5 m of it (T4), named for the airport, and the stops' `route_ref` (N7).
- **Running times** by the bus mode's rules, and layovers of 3 to 5 minutes at the airport.

Out: express buses, any change to other routes.

## Implements

- `specs/world/transit-network.md`: the two routes' new ends and stop.
- `specs/world/streets.md`: the routes' segments and the counts with a bus.

## Validation

- [ ] `null-island validate` passes, T3, T4, N4 and N7 among them.
- [ ] `null-island streets --route bus-6` lists Airport Way and Nanosecond Way and no unmatched edge.
- [ ] The GTFS validator passes. The pull request names every pin it moves.

## Risks / unknowns

- **Route 5's loop.** Route 5 is not a loop today, but a branch makes its two directions differ. The plan must keep one shape per direction.
