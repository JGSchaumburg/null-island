---
status: done
depends: [viewer-loading-state]
specs:
  - specs/api/endpoints.md
pr: 61
---

# Plan: Compressed GTFS Realtime feeds

## Scope

In: send the three GTFS Realtime feeds, in protobuf and JSON, gzip-compressed to a client that accepts gzip, as the page, `/viewer/` and `/world/` files already are ([compression](../specs/api/endpoints.md#compression)).

Why: the viewer reads trip updates on its first poll and about every sixth poll after. Under `realistic` on a weekday morning that response is about 150 kB as sent today (2027-03-01 08:01, measured 2026-12-15), about 3 seconds on a slow 3G link before it is decoded. Positions are about 16 kB a read. Protobuf of this kind usually compresses to a third or less.

Out: any change to feed bytes. A consumer that sends no `Accept-Encoding`, or refuses gzip, gets exactly the bytes it gets today.

## Implements

- `specs/api/endpoints.md`: Compression extended to `/gtfs-rt/`, and Caching's `Vary` lines.

## Approach

1. Amend the spec: feed responses carry `Vary: Accept-Encoding`, beside `Vary: Cookie` where they have it. Their `ETag` stays as Caching says.
2. Widen `service.compressed_path` to the feeds. Feed bodies change every step, so compress per response without the kept cache, or key the cache on the feed's own cache key (`name`, `t`, profile, seed, format) beside the existing `lru_cache`.
3. Update the header tests in `tests/test_service.py` that say a feed response has no `Vary` or only `Vary: Cookie`. These are the feed tests this change touches; no digest changes, since the tests read decoded bodies.
4. Check with both decoders (Python bindings and `--gtfs-rt-js`) through a client that sends `Accept-Encoding: gzip`.

## Validation

- [x] Feeds with `Accept-Encoding: gzip` come back gzip-compressed, with `Vary: Accept-Encoding`, and decode to the same bytes as without.
- [x] Without `Accept-Encoding`, the bytes and headers are as today but for `Vary`.
- [x] Every pinned digest in `tests/test_frozen_history.py` and CI unchanged.
- [x] The bytes a 4G and a slow 3G phone download per minute at 1 and 60 times, before and after, recorded in the pull request.

## Risks / unknowns

- **CPU per request.** Compressing every positions response costs the service time on its event loop; measure it at 60 times with several viewers before choosing the level.
- **Proxies.** A cache in front of the service must key on `Accept-Encoding`; `Vary` says so.

## Notes

- Built in PR #61. `service.Compress` covers `/gtfs-rt/` with and without the prefix. A feed body is compressed at level 6 and kept in its own cache of the 64 most recently sent bodies, so feeds never push the page, viewer or world files out. Keying on the body is keying on the feed's own cache key, since the feed cache hands back the same bytes object.
- Sizes on the wire under `realistic`, 2027-03-01 08:01, before and after: VehiclePositions 13,578 and 3,304 (JSON 53,638 and 4,231), TripUpdates 151,401 and 24,833 (JSON 823,827 and 29,705), Alerts 409 sent as it is (JSON 1,203 and 535).
- The level, from compression time alone on TripUpdates: 1.6 ms at level 1 (18.7%), 5.3 ms at level 6 (16.4%), 27.2 ms at level 9 (15.1%). Through the app the first gzip of a cached TripUpdates adds about 6 ms at level 6, against 300 to 600 ms to compute the feed at load average 18 to 20 on 8 cores.
- Six viewers at 60 times for a minute: service CPU per read 0.30 s plain and 0.29 to 0.30 s with gzip. Six independent viewers at that speed saturate the service on this machine either way, since each poll is a new step.
- A phone per minute, measured in a headless page: at 1x 462,528 bytes before and 88,737 after, at 60x 1,882,320 and 348,719 over the 46 reads the loaded machine managed (about 2.5 MB and 0.48 MB at the full cadence). The bytes are the same on 4G and slow 3G. At 60x they were about 83% of a slow 3G link and are now about 16%.
- Decided in the spec: the `ETag` names the content, not the encoding, as for the files, and the service still never answers `304`. A plain response keeps its headers in order, differing from before only by `Vary`.
- No feed byte and no pin changed.
- `test_the_loading_line_names_each_step_and_goes_when_the_clock_runs` failed locally at load average 20, the clock past 08:10 at 60x after a slow load. It fails the same way with `main`'s service code.
