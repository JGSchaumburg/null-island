# Behavior: determinism, profiles and keyed randomness

## Rule

For a given build, the state of SimTA is a pure function of three inputs:

    state = f(t, profile, seed)

- `t` is a simulated instant, a whole number of seconds since the Unix epoch, UTC.
- `profile` is a set of enabled disruption factors with their settings, in [canonical form](#canonical-form). `baseline` is the empty set.
- `seed` is an unsigned 32-bit integer, one per request.

The state at `t` is every vehicle, what it is doing (in service or not), its trip, its position and its status, and every trip's predicted times. Every realtime output is computed from it, and nothing else.

Randomness is salted and keyed, never sequential: every random number a factor uses is computed from a hash of the seed, the factor's name, and the thing and moment it applies to. No random stream exists anywhere.

## Applies To

The realtime service, the viewer (through the feeds), tests, and every disruption factor.

## Details

### What purity means here

- The function reads only the build's generated data and its three inputs.
- It never reads the wall clock. The service reads the wall clock once per request, only to turn the request's time parameters into `t` ([endpoints](../api/endpoints.md#time-parameters)).
- It keeps no state between calls, and the order of calls has no effect.
- Computing the state at `t` must not require computing the state at any earlier time beyond the start of the service dates that are active at `t`. Any moment can be asked for directly.
- Identical inputs give identical outputs, byte for byte once encoded, on any machine and any replica.
- A request chooses only how the state is shown, never what it is: `format`, and the planned non-revenue flag, which adds to VehiclePositions vehicles the state already holds ([the non-revenue flag](non-revenue.md#the-non-revenue-flag)).

### Profiles

A profile is a named set of enabled factors with their settings. A **factor** is one source of disruption, such as dwell scatter, a slow zone or a service alert. The [disruption framework](disruption.md) defines the kinds of factor, their effective windows and how they compose. A factor is either a **rule factor**, code with its own spec such as [dwell scatter](dwell-scatter.md), or a **disruption record**, a record under `world/disruptions/` whose id is its factor name ([records](disruption.md#the-record-sheets)). Each rule factor declares:

- its name, which follows the [name grammar](#grammar),
- its settings, each with a name, a type (an integer or decimal range, or a list of words) and a default,
- the key fields of every draw it makes ([the key](#the-key)),
- the rules by which its effect reaches other vehicles and trips, if any ([cause and effect](#cause-and-effect-between-factors)).

Named profiles:

| Name | Factors | Pinned seed |
|---|---|---|
| `baseline` | none | `0` |
| `realistic` | `dwell-scatter` at its default settings, from service date 2026-12-13 ([dated entries](#dated-entries)), and every disruption record that lists `realistic` ([how profiles pick factors](disruption.md#how-profiles-pick-factors)) | `0` |

`baseline` is the schedule exactly as published: every vehicle departs and arrives on its scheduled second, every trip runs, nothing is added. It makes no draws, so it ignores the seed: any seed gives the same state. Its pinned seed is `0`, so a request without a seed is the same request as one with `seed=0`.

The **default profile** is the one used when a request names none. It is `realistic`, since the first factor is built. A consumer that needs on-schedule output for good names `baseline` explicitly.

A **custom profile** names factors directly, for example `dwell-scatter,signal-delays`. Its pinned seed is `0`. A custom profile string carries no dates: each rule factor it names is on for all time, at the settings it gives. A disruption record it names is on within the record's own window, which is part of what the disruption is. It is the caller's explicit choice, and the URL says all of it.

#### Dated entries

A named profile is defined in this repo as a list of **dated entries**. Each entry names one factor, its settings (only those that differ from the defaults), and an optional `start` and `end`, each a date `YYYY-MM-DD`:

- The entry applies to a trip exactly when the trip's **service date** is in `[start, end)`. No `start` means from the beginning of time; no `end` means open-ended.
- So a whole service day runs either with the entry or without it. A trip after midnight follows its service date, as everything else does ([gtfs-realtime.md](../feeds/gtfs-realtime.md#vehicles-in-service)): a trip at 00:30 on the start date belongs to the day before and runs without the entry.
- Entries of one factor in one profile never overlap: they are listed in order of `start`, and each one but the last has an `end` no later than the next one's `start`. Every entry has `start` before `end` when both are given. A definition that breaks this, names an unknown factor or gives a setting that is not declared, not canonical or equal to its default, does not load.
- Changing a factor's settings in a named profile ends its current entry and starts a new one; an entry that has started is never edited. Taking a factor out sets its entry's `end`.

The boundary is per service date, not per moment, because lateness carries along a trip and into the next trip of the block. A factor switched on at an instant would start in the middle of trips and blocks, and the state just after it would depend on a rule for half-perturbed trips. A service date never splits a block ([service.md](../world/service.md#vehicle-blocks)), so with this rule every block runs wholly with an entry or wholly without it, and any moment is still a pure function of `(t, profile, seed)`.

The committed definitions are reported by `/version` ([endpoints](../api/endpoints.md#version)). Today:

| Profile | Factor | Settings | Start | End |
|---|---|---|---|---|
| `realistic` | `dwell-scatter` | defaults | 2026-12-13 | none |

Disruption records join named profiles by their own `profiles` field and carry their own window ([effective windows](disruption.md#effective-windows)). Today `realistic` has six: `r1-slow-zone` (2026-12-14 to 2027-02-01) and `bus-7-west-congestion` (from 2026-12-14), `bus-3-operator-shortage` (from 2026-12-15) and `r2-bridgehead-closure` (2026-12-15 to 2026-12-19), and the detours `bus-7-east-4th-closure` (2026-12-16 to 2026-12-23) and `bus-7-west-4th-closure` (2027-01-04 to 2027-01-09, with a temporary stop), with five attached alerts.

So every moment before service date 2026-12-13 gives the same bytes under `realistic` as under `baseline`. On service date 2026-12-13, VehiclePositions and TripUpdates under `realistic` are those of `dwell-scatter` alone.

#### History is frozen

A named profile's past does not change. A moment that has happened gives the bytes under a named profile that it gave when it happened:

- A pull request that adds a factor to a named profile, changes a named profile's settings, or takes a factor out gives the change a `start` (or `end`) **no earlier than the day it merges**, and never edits an entry that has started.
- The tests pin the bytes of fixed moments under every named profile as committed digests (`tests/test_frozen_history.py`), in two groups. A **frozen** pin is a moment on or before the day it was pinned: it never changes, and a change to it is a change to history that needs its own reason, stated in the pull request. A **forecast** pin is a moment after the day it was pinned: it is expected to change when a named profile gains a dated entry that reaches it, and is then updated in the same pull request, with the reason.
- A change to the world or to a factor's code that would change those bytes is a change to history too. Prefer a new dated entry, or a new factor, over changing what an existing one does.
- A disruption record keeps the same rule through its `added` date: it starts no earlier than the day it merges, and a record that has started is edited only to set its `end` ([the frozen-history guard](disruption.md#the-frozen-history-guard)).

##### The world-building phase

On 2026-12-13 the project owner ruled that the project is in a world-building phase. History may be changed where that keeps building fast, and the rule will be tightened after a first stable version. Until then:

- The rules above stay the default, and the tests keep checking them: the frozen and forecast pins, the frozen-history guard and rule D3 catch a change nobody meant.
- A pull request may change a past moment on purpose. It says which pins move and why, and updates them in the same pull request.
- The ruling changes what is allowed deliberately, not what the tests do by default. No pin is loosened, skipped or removed because of it.

A profile changes only what GTFS Realtime reports. The GTFS Schedule feed and the world files are the same under every profile.

#### Grammar

A profile string is either the name of a named profile or a factor list:

    profile  = name | item *( "," item )
    item     = name *( ":" setting )
    setting  = name "=" value
    name     = lower *( lower / digit ) *( "-" 1*( lower / digit ) )    ; at most 32 characters
    value    = 1*32( lower / digit / "." / "-" )
    lower    = %x61-7A        ; a to z
    digit    = %x30-39        ; 0 to 9

- The whole string is at most 256 characters. Only the characters above are allowed: no upper case, no spaces, no empty items.
- Named profiles and factors share one namespace: no factor has the name of a named profile.
- A named profile stands alone. It takes no settings and is not combined with factors (`baseline,dwell-scatter` and `baseline:seed=1` are errors).
- A factor appears at most once, and a setting at most once per factor.
- Every factor accepts the setting `seed`, an integer from 0 to 4294967295: the [factor seed override](#factor-seed-override). Any other setting must be one the factor declares, with a value of its type and range.
- An empty string is an error.

Deadheads are not a factor and take no place in a profile string: a request adds them to VehiclePositions with the non-revenue flag ([the non-revenue flag](non-revenue.md#the-non-revenue-flag)). Every named profile stands alone. Since `vehicle-day`, a factor that acts on a deadhead keys its draws by the deadhead where it keys a trip's by the trip: its block id, its service date, its kind and the trip it serves, then the place ([factors on a deadhead](non-revenue.md#factors-on-a-deadhead)).

Examples: `baseline`; `dwell-scatter`; `signal-delays,dwell-scatter:scale=1.5`; `breakdowns:seed=7,dwell-scatter`.

#### Canonical form

Order does not matter: `signal-delays,dwell-scatter` and `dwell-scatter,signal-delays` are the same profile. Every profile has one canonical form, and that form is what responses report and what caches key on:

- A named profile's canonical form is its name.
- A factor list's canonical form lists the factors sorted by name, compared as bytes, and each factor's settings sorted by setting name.
- A setting equal to its default is left out. `seed` has no default and is kept when given.
- Integers are written in decimal without leading zeros (`7`, not `007`). Decimals are written without leading zeros before the point except a single `0`, without trailing zeros after it, and without the point when nothing follows it (`1.5`, `0.25`, `2`).

A factor list is canonical as a list even when it has the same factors as a named profile; the two strings name the same state.

#### Unknown names and bad strings

A name that is neither a named profile nor a known factor is an error the service answers with `400` and a JSON body naming it and listing what is known ([endpoints](../api/endpoints.md#response)). A string that breaks the grammar or the rules above is a `400` too, and so is a setting outside its range. The whole string is checked against the grammar before any name is looked up, so a syntax error anywhere is reported before an unknown name.

### Randomness is keyed, never sequential

There is one seed per request: the `seed` parameter, or the profile's pinned seed. A factor never draws from a shared generator. Each draw is computed from a **key**: the seed, the factor's name, the identity of the thing the draw applies to, and the moment or index it applies to. For example, the dwell scatter of trip `T` on service date `D` at stop sequence `i` is the draw for the key

    (seed, "dwell-scatter", T, D, i)

#### The key

The key is a sequence of fields, encoded one after another:

1. the string `null-island/draw/v1` (the encoding's domain and version),
2. the seed, as an integer,
3. the factor's name, as a string,
4. the factor's own fields, in the order its spec gives.

Each field is a one-byte type tag followed by its value:

| Field | Tag | Value |
|---|---|---|
| String | `s` (0x73) | The length of its UTF-8 bytes as a 4-byte unsigned big-endian integer, then the bytes. No Unicode normalization. |
| Integer | `i` (0x69) | 8 bytes, signed two's complement, big-endian. Range -2^63 to 2^63-1. |

Every field says its own length, so two different field sequences never encode to the same bytes, and a field can never run into the next one.

The daily assignment of fleet units to blocks hashes a key in the same encoding under its own domain, `null-island/fleet/v1`, with no seed and no factor name: the domain string, then the depot's world id, the service date and the unit id, all strings, such as `("null-island/fleet/v1", "depot/epsilon-outstation", "20270301", "bus/8001")`. It orders units by their digests and draws no number. It is world data, the same under every profile and seed. Its test vectors are in [the fleet](non-revenue.md#test-vectors). Built by `depot-records`.

What the fields hold:

- Ids (trip, stop, route, block, vehicle) are strings, written exactly as in the GTFS Schedule feed.
- A service date is the string `YYYYMMDD`, as GTFS writes it. Trip ids repeat every service day, so a draw about a trip carries its service date.
- A moment is an integer of Unix seconds. A sequence number or index is an integer.

A factor's spec lists its fields, for example "dwell scatter: trip id, service date, stop sequence". Two kinds of draw in one factor that would share fields add a string field naming the kind, for example `"dwell"` and `"door"`.

#### From key to numbers

- Hash the key bytes with **SHA-256**. SHA-256 is in the standard library of every mainstream language and in browsers' Web Crypto, so any client can reproduce a draw with no extra dependency.
- The 32-byte digest is four 64-bit words: word `k` is bytes `8k` to `8k+7`, read as an unsigned big-endian integer.
- Uniform `k` is word `k` shifted right by 11 bits (its top 53 bits), divided by 2^53. It lies in [0, 1) and is exact in an IEEE 754 double. Most draws use uniform 0. A draw needing more than four uniforms adds an integer index field to its key.

Standard distributions are derived from the uniforms of one key, in IEEE 754 double arithmetic:

| Distribution | Method | Formula |
|---|---|---|
| Uniform on [a, b) | Scaling | `a + (b - a) * u0` |
| Bernoulli(p) | Comparison | true when `u0 < p` |
| Exponential with mean `m` | Inversion | `-m * ln(1 - u0)` |
| Normal with mean `μ` and standard deviation `σ` | Box-Muller, cosine branch only | `μ + σ * sqrt(-2 * ln(1 - u0)) * cos(TWO_PI * u1)`, where `TWO_PI` is the double nearest 2π, `6.283185307179586` |

`1 - u0` is exact and never 0, so the logarithm is always defined. A factor rounds what it derives to the precision the feed carries (whole seconds for times) before using it.

#### Test vectors

Computed by the reference module, `null_island.keyed_random`, and checked by its tests. Quoted fields are strings, bare numbers are integers.

The key of the first row, in hex (106 bytes; the line breaks and spaces are for reading only):

    73000000136e756c6c2d69736c616e642f647261772f7631 690000000000000000
    730000000d6477656c6c2d73636174746572
    730000001c726f7574652f6275732d372f7765656b6461792f302f303733303030
    73000000083230323730333031 690000000000000003

| Seed | Factor | Fields | SHA-256 of the key | u0 | u1 | Normal(0, 1) | Exponential, mean 1 |
|---|---|---|---|---|---|---|---|
| 0 | `dwell-scatter` | `"route/bus-7/weekday/0/073000", "20270301", 3` | `1060e765a184472275d91ce74e4e2099813c08624c97e3600f07e197ad83319e` | 0.06397863608573662 | 0.46034413001171304 | -0.3524101711365178 | 0.06611697807029855 |
| 0 | `dwell-scatter` | `"route/bus-7/weekday/0/073000", "20270301", 4` | `d2eff3410e3d12e4406b8223ab1038c42f7d3b659180eba048b48faecde54c0d` | 0.8239738496615596 | 0.25164044733816204 | -0.0192116523410946 | 1.7371227135127072 |
| 1 | `dwell-scatter` | `"route/bus-7/weekday/0/073000", "20270301", 3` | `0de51b92635c7d747189800bd33175e85d6b478cbfaef27ab5cceac366257b5f` | 0.0542771561043639 | 0.44350433624930985 | -0.313254931134855 | 0.05580572971086915 |
| 0 | `signal-delays` | `"route/bus-7/weekday/0/073000", "20270301", 3` | `43772f7c68decb6e094e1131d627cce2e780e81727ceffda5fd679cba307080c` | 0.2635373762831207 | 0.03634746042931092 | 0.7618631923352447 | 0.30589679288467714 |
| 4294967295 | `breakdowns` | `"line/subway-v/weekday/3", "20270301", 1803972600` | `595dca66137c10a187cc53332a2c9c70cbe8d909dc57f90859291f3d4c7ef4a9` | 0.34908738128750394 | 0.5304615020669864 | -0.9097712830109965 | 0.42937987203080275 |
| 0 | `dwell-scatter` | none | `234c899146a661e8dd0272d7a3937e81f0faee9580b0bbc2dde2267e6a39bde8` | 0.13788661762978327 | 0.8633186127149893 | 0.3559033779930769 | 0.14836848289611435 |

The first three rows are real draws of [dwell scatter](dwell-scatter.md#test-vectors). The other factor names are examples; they are not built.

#### Factor seed override

A factor list may give one factor its own seed: `dwell-scatter:seed=7`. That factor's keys then carry `7` in the seed field instead of the request's seed, and every other factor keeps the request's seed. So one factor can be re-rolled alone, and a factor seed equal to the request's seed gives the same draws as no override.

#### What this guarantees

These hold for every factor, and each factor's tests must show them:

- **Factors are independent in their draws.** Adding, removing or re-ordering a factor in a profile changes no other factor's draws, because no factor's key holds anything about another factor.
- **Entities are independent in their draws.** Adding or removing a route, trip, stop or vehicle changes no other entity's draws, because a key holds only the identity of the thing it is about.
- **Random access.** The draw for any moment is computed from its key alone, without computing earlier moments.
- **Reproducible.** The same `(t, profile, seed)` gives the same bytes, every time, on every replica.

#### Cause and effect between factors

Keyed draws make the random inputs independent. They do not make the outcomes independent. A vehicle delayed by one factor delays the vehicle behind it, holds a connection, or shortens a turnaround. These effects are computed by fixed, documented rules downstream of the draws, in the factor's spec or in a spec shared by factors, never by drawing again. A rule like that must keep random access: the effect at `t` is computed from draws keyed to moments no earlier than the start of the service dates active at `t`.

### Builds and versions

`f` is fixed for a build. A different world or different code is a different build and may give different answers; `feed_version` ([gtfs-schedule.md](../feeds/gtfs-schedule.md#feed_infotxt)) and the service version identify which build answered. A changed factor keeps its name and is told apart by the service version, which every cacheable realtime response carries in its `ETag` and `/version` reports. The key encoding carries its own version in its first field, `null-island/draw/v1`; a change to the encoding is a new domain string.

## Principles

**Inherited**
- [Deterministic](../principles.md#deterministic): this spec is that principle made exact.
- [Perfect first](../principles.md#perfect-first): the baseline adds nothing to the schedule and makes no draws.
- [Display only](../principles.md#display-only): a profile changes what is reported, never the world, and a dated entry changes it only from its start.

**Local**
- **Random access over simulation.** When a future factor would be easier to write as a step-by-step simulation, it must still be expressible as a direct function of `t`. If a behavior cannot be, it is not a factor.
- **Keys over streams.** A draw is named by what it is about, never by when it was asked for. If two draws could ever be computed in a different order, they must already have different keys.
- **History is frozen.** A named profile changes from a date forward, never backward. When a change could be made either by editing what an entry does or by adding a dated entry, add the entry.

## Open questions

1. Bit-exact distributions across languages. Uniforms are exact, and IEEE 754 rounds `sqrt` correctly, but it does not require `ln` and `cos` to be correctly rounded, so another language's math library may differ in the last bit. Rounding to whole seconds hides this except at a rounding boundary. Options: require a correctly rounded math library, or use formulas built only from exact operations. Dwell scatter avoids the question: it uses only exact operations and `sqrt`.
2. Whether a custom profile may start from a named one, for example `realistic,breakdowns` or `realistic,-signal-delays`.
3. How a change to the world (a new route, a new headway) meets [frozen history](#history-is-frozen). The [disruption framework](disruption.md#open-questions) settles it for factors and recommends a rule for the world. Today it changes past bytes under every profile, `baseline` included, and the frozen digests must be updated in that pull request. A world with dated changes would keep the past, at the cost of a bigger model. Before the first public release, world changes may alter past output; the pull request that makes one says which outputs changed.
