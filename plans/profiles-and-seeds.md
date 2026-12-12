---
status: done
depends: [realtime-service]
specs:
  - specs/behaviors/determinism.md
  - specs/api/endpoints.md
  - specs/feeds/gtfs-realtime.md
pr: 15
---

# Plan: Profiles and salted seeds

## Scope

In:

- The rename of the realtime parameter `scenario` to `profile`, everywhere, with no alias.
- Profile strings: the grammar, the canonical form, validation, the `400` for unknown names, and an empty registry of factors for later plans to fill.
- Choosing the profile by query parameter, by the `/p/<profile>` path prefix and by the `null-island-profile` cookie, with the caching rule for the cookie.
- The `Null-Island-Profile`, `Null-Island-Profile-Source` and `Null-Island-Seed` headers, the new `/version` fields and the profile in the `ETag`.
- `null_island.keyed_random`, the reference for keyed draws, with the spec's test vectors as unit tests.
- One `/p/baseline/` request and the headers in the CI smoke job.

Out:

- Any disruption factor, and the `realistic` profile: [`first-disruption-factor`](first-disruption-factor.md).
- The viewer's use of the cookie and the rename in the viewer spec: [`map-viewer`](map-viewer.md).

## Implements

- `specs/behaviors/determinism.md`: profiles, the grammar and canonical form, the default profile, the key encoding and the distributions (as a reference module; no factor draws yet).
- `specs/api/endpoints.md`: the `profile` parameter, the prefix, the cookie, the headers, `/version`, the errors, the caching rules.
- `specs/feeds/gtfs-realtime.md`: the feeds under `baseline`, unchanged.

## Approach

1. Add `null_island.keyed_random`: typed, length-prefixed key fields, SHA-256, four 53-bit uniforms per key, Box-Muller and inversion. Test it against the spec's vectors.
2. Add `null_island.profiles`: named profiles (`baseline`), a factor registry that starts empty, a parser that returns a profile with its canonical form, and errors for syntax and unknown names. Factor settings are typed (integer, decimal, word) so the canonical form can be tested with a factor registered only in tests.
3. In `realtime`, take a resolved profile in place of a scenario name. Only the empty profile can be computed; nothing else can be built until a factor exists.
4. In `service`, resolve the profile from the query, the prefix or the cookie, in the spec's check order; serve every data path under the prefix; set the headers, `Vary` and `private` for the cookie; report the profile in `/version`; expose the headers to other origins.
5. Prove the baseline's bytes did not change: build the feeds for fixed requests from `main` and from this branch and compare.

## Validation

- [x] `keyed_random` reproduces every test vector in [determinism.md](../specs/behaviors/determinism.md#test-vectors), and rejects a bad seed, a bad factor name and a field that is neither a string nor an integer.
- [x] Profile strings: canonical form is order-insensitive, sorts settings, drops defaults, writes numbers canonically; every grammar rule and the 256-character limit has a failing case; an unknown name is `unknown_factor`.
- [x] `scenario` is no longer a parameter: `?scenario=storm` is ignored like any unknown parameter.
- [x] The prefix serves every path the spec lists, the schedule and world files byte for byte with their usual headers; a bad prefix is a `400`; prefix and query together are a `400`.
- [x] The cookie is read only when the URL names no profile; its responses carry `Vary: Cookie` and `private`; default responses carry `Vary: Cookie` and stay `public`; explicit ones carry no `Vary`.
- [x] Every profiled `200` carries the three headers, and `/version` the new fields.
- [x] The baseline's bytes for fixed requests are the same on `main` and on this branch, and `null-island gtfs` writes the same zip.
- [x] The CI smoke job fetches a `/p/baseline/` path and checks the headers.

## Risks / unknowns

- **Cookie caching.** A shared cache that ignores `Vary` could serve a cookie response to another client. `private` on those responses covers it.

## Notes

- **Code.** `src/null_island/keyed_random.py` (the key, SHA-256, uniforms, normal, exponential, Bernoulli), `src/null_island/profiles.py` (grammar, canonical form, `NAMED`, the empty `FACTORS`), and the resolution in `src/null_island/service.py`. `realtime.state` takes a profile and refuses one with factors, since none is built.
- **Byte comparison.** 30 fixed requests through the app (three feeds in protobuf and JSON at four moments, one with `seed=17`, one on the moving clock, the schedule zip), built from a clean export of `main` and from this branch: identical, digest `01f94e4a422f7513be1f9a0e01492f27dd6bf2dfc6b3835477f147463fb8d399`. On the branch each realtime request also gave the same bytes by query, by prefix and by cookie. `null-island gtfs` wrote the same zip from both, SHA-256 `9e62ad8511418b051ff62b259b1e2a6e0ac6c0d88e3939b621a70ceb8a606dc1`.
- **The baseline ETag did not change**: its format only renamed the scenario slot, and the slot still holds `baseline`.
- **Error order.** A profile string is checked against the grammar as a whole before any name is looked up, so `a,,b` is a syntax error, not an unknown `a`. This went into the spec as its own commit.
- **Prefix and query together** is a 400 even when they agree, reported with `source: path`.
- **Tests.** 247 passed, 2 skipped (the opt-in validator and JavaScript decoder runs).

## Follow-ups

- Deferred to [`map-viewer`](map-viewer.md): bring `specs/screens/map-viewer.md` from `scenario` to `profile`, and decide whether the viewer remembers a profile in the cookie.
- Deferred to [`first-disruption-factor`](first-disruption-factor.md): the tests of the keyed-draw guarantees, which need a factor.
- Tracked as: open questions 1 to 3 in [determinism.md](../specs/behaviors/determinism.md#open-questions) and 4 and 5 in [endpoints.md](../specs/api/endpoints.md#open-questions).
