---
status: in-progress
depends: [depot-records]
specs:
  - specs/behaviors/non-revenue.md
---

# Plan: rail and subway deadheads over the leads

## Scope

In: the track graph of each mode, its alignments joined at shared points and each yard's lead joined to its line, Antipode Yard's tunnel lead off the end of the Cerulean Line included. Under a profile, the same factors as trains in service on the same track act on a rail or subway deadhead, in [vehicle-day](vehicle-day.md) (decision 4 in `specs/behaviors/non-revenue.md`). Shortest paths from each yard's throat to each terminal of the lines it serves. Running times at the mode's speed on the line and 15 km/h on the lead.

Out: the timeline ([vehicle-day](vehicle-day.md)).

## Implements

- `specs/behaviors/non-revenue.md`: paths and running times for rail and subway.

## Approach

1. Build the graph from `world/alignments.geojson` and the depots' `track` features with `joins`.
2. Paths and times, cached per build.
3. Rule M23 counts deadhead times: each yard's longest pull-out and pull-in join its report and sign-off (deferred from [`depot-records`](depot-records.md)).

## Validation

- [ ] Bearing Yard's and Antipode Yard's paths and times match the spec's table.
- [ ] Subway trains of both lines reach their yard through City Hall.
- [ ] M23 checks `a_n + D_in + sign_off_s < 86400 + d_1 - pull_out_s - D_out - report_s` with each yard's longest deadheads, and still passes (deferred from [`depot-records`](depot-records.md)).

## Risks / unknowns

- A lead joins its line within 1 m, not exactly on it. The join is the nearest point of the line.
