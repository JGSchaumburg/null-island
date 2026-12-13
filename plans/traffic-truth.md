---
status: planned
depends: [traffic-motion]
specs:
  - specs/api/endpoints.md
  - specs/behaviors/traffic.md
---

# Plan: ground truth for traffic

## Scope

In: `/p/<profile>/truth/streets.geojson`, `signals.csv`, `waits.csv` and `vehicle` ([ground truth](../specs/api/endpoints.md#ground-truth), [decision 4](../specs/behaviors/traffic.md#decisions)), and `tools/traffic_score.py`.

Out: any change to the feeds.

## Implements

- `specs/api/endpoints.md`: ground truth.
- `specs/behaviors/traffic.md`: ground truth and scoring.

## Approach

1. Each file is computed from the same timeline the feeds read, for one service date.
2. The scoring tool reads a tool's CSV and the truth files and prints the three errors.

## Validation

- [ ] Each endpoint answers with its content type and the realtime `ETag` scheme, and a bad date or vehicle is a `400`.
- [ ] `waits.csv` agrees with VehiclePositions sampled every 5 s, to within one step, on a test day.
- [ ] The scoring tool scores the truth against itself as zero error.
- [ ] The image check calls every new path.

## Risks / unknowns

- **Size.** A weekday's `waits.csv` is about 5,000 rows. It is computed per request and cached like a feed.
