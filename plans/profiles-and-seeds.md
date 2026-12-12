---
status: in-progress
depends: [realtime-service]
specs:
  - specs/behaviors/determinism.md
  - specs/api/endpoints.md
  - specs/feeds/gtfs-realtime.md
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

- [ ] `keyed_random` reproduces every test vector in [determinism.md](../specs/behaviors/determinism.md#test-vectors), and rejects a bad seed, a bad factor name and a field that is neither a string nor an integer.
- [ ] Profile strings: canonical form is order-insensitive, sorts settings, drops defaults, writes numbers canonically; every grammar rule and the 256-character limit has a failing case; an unknown name is `unknown_factor`.
- [ ] `scenario` is no longer a parameter: `?scenario=storm` is ignored like any unknown parameter.
- [ ] The prefix serves every path the spec lists, the schedule and world files byte for byte with their usual headers; a bad prefix is a `400`; prefix and query together are a `400`.
- [ ] The cookie is read only when the URL names no profile; its responses carry `Vary: Cookie` and `private`; default responses carry `Vary: Cookie` and stay `public`; explicit ones carry no `Vary`.
- [ ] Every profiled `200` carries the three headers, and `/version` the new fields.
- [ ] The baseline's bytes for fixed requests are the same on `main` and on this branch, and `null-island gtfs` writes the same zip.
- [ ] The CI smoke job fetches a `/p/baseline/` path and checks the headers.

## Risks / unknowns

- **Cookie caching.** A shared cache that ignores `Vary` could serve a cookie response to another client. `private` on those responses covers it.

## Notes

## Follow-ups
