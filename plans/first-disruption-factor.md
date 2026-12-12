---
status: done
depends: [profiles-and-seeds]
specs:
  - specs/behaviors/determinism.md
  - specs/behaviors/dwell-scatter.md
  - specs/architecture.md
  - specs/feeds/gtfs-realtime.md
  - specs/api/endpoints.md
pr: 17
---

# Plan: The first disruption factor

## Scope

In:

- One disruption factor: **dwell scatter** ([its spec](../specs/behaviors/dwell-scatter.md)), with its settings, its key fields and what it changes in VehiclePositions and TripUpdates.
- The first entry in the factor registry, and the first rules for how its effect reaches later stops of the same trip and later trips of the same block.
- Dated entries for named profiles, so a factor added to a named profile changes nothing before its start ([dated entries](../specs/behaviors/determinism.md#dated-entries)), and the frozen-history test that pins past moments.
- The `realistic` named profile with its factors and pinned seed, and the switch of the default profile from `baseline` to `realistic`, as [determinism.md](../specs/behaviors/determinism.md#profiles) says.
- The tests that show the guarantees in [determinism.md](../specs/behaviors/determinism.md#what-this-guarantees). These are the first tests that can show them, because they need a factor.

Out:

- Effects between vehicles (a delayed vehicle delaying the one behind it) beyond what the first factor needs. Each gets its own plan and spec.
- Alerts. The first factor that would post one adds them.

## Implements

- `specs/behaviors/determinism.md`: the guarantees, made true for a real factor; `realistic` and the default profile.
- `specs/feeds/gtfs-realtime.md`: the factor's changes to delays and predicted times.
- `specs/api/endpoints.md`: the first non-empty `factors` in `/version`, `named_profiles`, and the first factor list that resolves.
- `specs/behaviors/dwell-scatter.md`: all of it.
- `specs/architecture.md`: CI check 10, frozen history and the two-profile smoke test.

## Approach

1. Write the factor's spec: its name, settings with types and defaults, its key fields, and the formula from draws to seconds of delay, rounded to whole seconds.
2. Draw only through `null_island.keyed_random`, with the factor's seed (the request's seed or its `seed` override) in the key.
3. Keep random access: the delay at stop `i` of a trip is computed from that trip's draws for stops 1 to `i` and the draws of earlier trips of its block, on its service date, never from earlier service dates. Walk a block from its last certain reset so a request stays cheap.
4. Define `realistic` as dated entries (dwell scatter from 2026-12-13) and switch the default. Note in the README that a consumer who wants on-schedule output names `baseline`.
5. Pin digests of past moments under `baseline` and `realistic`, and extend the CI smoke job to fetch both.

## Validation

- [x] The factor's spec lists its key fields, and its draws use exactly those fields through `keyed_random`.
- [x] **Factor independence.** With a second factor registered in tests, the first factor's draws and its effect on a trip that the second does not touch are byte-identical with and without the second, and in either order in the profile string.
- [x] **Entity independence.** Removing one trip or one route from a copy of the world leaves every other trip's draws unchanged.
- [x] **Random access.** The feeds at a moment computed alone equal the feeds at that moment computed after a sweep of earlier moments, in a fresh process and in a shuffled order.
- [x] **Reproducible.** Two processes give byte-identical feeds for the same `(t, profile, seed)`, and a different seed changes them.
- [x] **Seed override.** `<factor>:seed=<s>` with `s` equal to the request's seed gives the same bytes as no override; a different `s` changes only that factor's draws.
- [x] `baseline` still gives the schedule exactly, byte for byte as before this plan.
- [x] The GTFS Schedule zip is byte-identical under every profile.
- [x] `realistic` is the default, and `/version` reports it as `default_profile`.
- [x] The dwell scatter test vectors in its spec are reproduced, and a factor setting out of range is a `400`.
- [x] `dwell-scatter:scale=0` gives the `baseline` bytes.
- [x] Statistics of a full weekday at default settings fall in the spec's envelope for seeds 0, 1 and 2: no negative dwell, no departure before schedule, lateness within its bound.
- [x] Every prediction is monotonic along its trip and at or after `t`; every vehicle is on its shape; TripUpdates and VehiclePositions agree at the same moment; every realtime id is in the schedule feed.
- [x] `realistic` before 2026-12-13 gives the `baseline` bytes, including a trip after midnight of 2026-12-12; after it, other bytes. An entry's end turns the factor off again; overlapping entries do not load.
- [x] The frozen-history digests hold for `baseline` and `realistic`.
- [x] A weekday-peak request under `realistic` stays under 2 seconds, measured and reported against `baseline` before this plan.
- [x] The CI smoke job fetches `realistic` and `baseline`, finds them different, and finds the pinned `baseline` digest.

## Risks / unknowns

- **Bit-exact math across languages.** Open question 1 in [determinism.md](../specs/behaviors/determinism.md#open-questions): `ln` and `cos` may differ in the last bit between libraries. Prefer a factor that needs only uniforms, or settle the question first.
- **The default switch.** Consumers who stored a bare URL see delays after this plan merges. Name it in the release notes.

## Notes

- **Code.** `src/null_island/dwell_scatter.py` (draws, triangular deviation, cap), `profiles.py` (registry, `Entry`, `named`, `check_entries`, `REALISTIC`, `definitions()` for `/version`), `realtime.py` (`Perturbation`, `Model.runs`, `block_at`, `walk_start`), `keyed_random.Prefix` (hashes the shared part of many keys once; same numbers). `service.py` changed by one line, for `named_profiles`.
- **Boundary rule.** Dated entries apply per service date, so a block runs wholly with or without a factor and lateness never starts mid-trip. `realistic` starts on service date 2026-12-13; trips after midnight on 2026-12-13 belong to 2026-12-12 and run as scheduled.
- **Bounded walk.** A trip is a reset when its layover covers the most the trip before it can be late. A request walks each block from its last reset that has departed, so a weekday-peak request makes at most a few thousand draws. Without the resets, a 23:00 request took about 640 ms; with them about 60 ms.
- **Measured.** Weekday 08:00, median: `baseline` 9 ms (VehiclePositions) and 31 ms (TripUpdates) on `main` and on this branch; `realistic` 58 ms and 89 ms.
- **Baseline bytes.** 34 fixed requests through the app from a clean export of `main` and from this branch, before and after rebasing onto the merged map viewer: identical, total digest `44dd18ade24c2b8b5f7dd8df23c978038f77a9d9065c1a1b5da22e7ae6cc8701`. `null-island gtfs`: same zip, `9e62ad8511418b051ff62b259b1e2a6e0ac6c0d88e3939b621a70ceb8a606dc1`. `dwell-scatter:scale=0` also gives the baseline bytes, a cross-check of the perturbed path.
- **Statistics** (weekday 2027-03-01, seed 0): subway mean 11 s, p95 30 s, max 48 s, 100% within 60 s; rail 10, 30, 50, 100%; bus 44, 119, 215, 72%. Seeds 1 and 2 land within a few seconds.
- **The viewer's browser test** asserted the default profile `baseline`; it now asserts `realistic`. It was not run locally (Playwright's Chromium build was missing); CI runs it.
- **Tests.** 323 passed, 7 skipped (the opt-in validator, JavaScript decoder and viewer browser runs).

## Follow-ups

- Tracked as: `specs/screens/map-viewer.md` still says there is no profile control while `baseline` is the only one; now there are two. The viewer's owner decides on a control.
- Tracked as: open question 3 in [determinism.md](../specs/behaviors/determinism.md#open-questions), how world changes meet frozen history, and the open questions in [dwell-scatter.md](../specs/behaviors/dwell-scatter.md#open-questions).
- Tracked as: the future factors listed in [dwell-scatter.md](../specs/behaviors/dwell-scatter.md#future-factors), each its own plan when started.
