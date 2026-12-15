---
status: done
depends: [depot-records]
specs:
  - specs/behaviors/non-revenue.md
pr: 53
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

- [x] Bearing Yard's and Antipode Yard's paths and times match the spec's table.
- [x] Subway trains of both lines reach their yard through City Hall.
- [x] M23 checks `a_n + D_in + sign_off_s < 86400 + d_1 - pull_out_s - D_out - report_s` with each yard's longest deadheads, and still passes (deferred from [`depot-records`](depot-records.md)).

## Risks / unknowns

- A lead joins its line within 1 m, not exactly on it. The join is the nearest point of the line.

## Notes

- Built in PR #53. The module `null_island.tracks` builds each mode's track graph from the alignments and the yards' leads and plans every yard's pull-out to each terminal of its lines. A pull-in is the pull-out backwards in the same time. No new rule: M23 counts the yards' deadheads. The validator has 79 rules.
- Bearing Yard: 1,205 m and 103 s to Origin Terminal, 5,170 m and 388 s to Headway Heights, 8,876 m and 655 s to Epsilon Point. The lead is 94 m and joins the Headway Line 1,111 m from Origin Terminal.
- Antipode Yard: 497 m and 119 s to Easting, all of it on the lead. 5,297 m and 659 s to Westing and to Southing, 6,098 m and 749 s to Northing, each through City Hall.
- Times are the line at the mode's `speed_kmh` (rail 50, subway 32) and the lead at 15 km/h, summed exactly and rounded half up once.
- The spec's Bearing Yard rows were 2 m longer, from the design's throwaway script. The spec was corrected first. The times to the tenth of a minute did not change.
- M23's tightest yard margin is Antipode Yard's weekday to weekday: 11,012 s with 749 s each way, 12,510 s before. Waypoint Garage's 11,161 s is unchanged until `bus-deadhead-paths`.
- No world file changed, so `feed_version` stays `9151ae4ff412`. No feed byte and no realtime pin moved.
- Added to the spec: the tie rule for equal paths, by the bytes of their list of track ids, and that a pull-in runs the pull-out's path backwards. Neither changes a path today: each mode's graph is a tree.
- The lead at Bearing Yard faces Origin Terminal. A train to Headway Heights runs out onto the Headway Line and reverses there. No time is added for the change of ends.

## Follow-ups

- [`vehicle-day`](vehicle-day.md) reads `tracks.build(w)` once, then `pull_out(depot, station)` and `pull_in(depot, station)` by the terminal's `station/<id>` (a GTFS `stop_id` `station/<id>/<line>` less its line). Each deadhead has its pieces in travel order with their length and speed, for a position at any moment, and the stations it passes with their distance from the start, for running-time delays on a stretch between stations.
- Whether a change of ends at a lead takes time, if the owner wants it.
