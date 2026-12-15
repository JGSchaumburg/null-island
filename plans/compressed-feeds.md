---
status: in-progress
depends: [viewer-loading-state]
specs:
  - specs/api/endpoints.md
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

- [ ] Feeds with `Accept-Encoding: gzip` come back gzip-compressed, with `Vary: Accept-Encoding`, and decode to the same bytes as without.
- [ ] Without `Accept-Encoding`, the bytes and headers are as today but for `Vary`.
- [ ] Every pinned digest in `tests/test_frozen_history.py` and CI unchanged.
- [ ] The bytes a 4G and a slow 3G phone download per minute at 1 and 60 times, before and after, recorded in the pull request.

## Risks / unknowns

- **CPU per request.** Compressing every positions response costs the service time on its event loop; measure it at 60 times with several viewers before choosing the level.
- **Proxies.** A cache in front of the service must key on `Accept-Encoding`; `Vary` says so.
