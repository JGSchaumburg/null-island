---
status: planned
depends: [downtown-routes]
specs:
  - specs/screens/map-viewer.md
---

# Plan: route lines side by side where routes share a street

## Scope

Where two bus routes run on the same street, the viewer draws one route's line over the other's, so only one colour shows. Since [downtown-routes](downtown-routes.md), routes 7 and 11 share six blocks of South 4th Street, routes 9 and 11 half a block of West 8th Avenue, and routes 10 and 11 the block of East 2nd Avenue at Zero Market. On those blocks route 11's line is hidden. Its stops and buses show.

In: draw the lines of routes that share a stretch of street side by side, each in its own colour, from the data alone. The spec says how first.

Out: the subway, which runs under the streets and is drawn dashed, and any change to the feeds.

## Implements

- `specs/screens/map-viewer.md`: how lines that share a street are drawn.

## Approach

1. Find the stretches each route shares from the shapes in the schedule feed, as the street model does on the server.
2. Offset each route's line on a shared stretch by its rank among the routes there, a few pixels apart at every zoom.

## Validation

- [ ] From above at street zoom, South 4th Street between West 4th Avenue and East 2nd Avenue shows the colours of routes 7 and 11 side by side.
- [ ] A street with one route draws its line where it is drawn today.
- [ ] The viewer's browser test passes.

## Risks / unknowns

- **Corners.** An offset line must turn a corner without a gap or a loop where routes split.
