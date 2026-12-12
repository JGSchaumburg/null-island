# Behavior: determinism and scenarios

## Rule

For a given build, the state of SimTA is a pure function of three inputs:

    state = f(t, scenario, seed)

- `t` is a simulated instant, a whole number of seconds since the Unix epoch, UTC.
- `scenario` is the name of a scenario. The only scenario today is `baseline`.
- `seed` is an unsigned 32-bit integer.

The state at `t` is every vehicle, what it is doing (in service or not), its trip, its position and its status, and every trip's predicted times. Every realtime output is computed from it, and nothing else.

## Applies To

The realtime service, the viewer (through the feeds), tests, and every future scenario.

## Details

### What purity means here

- The function reads only the build's generated data and its three inputs.
- It never reads the wall clock. The service reads the wall clock once per request, only to turn the request's time parameters into `t` ([endpoints](../api/endpoints.md#time-parameters)).
- It keeps no state between calls, and the order of calls has no effect.
- Computing the state at `t` must not require computing the state at any earlier time beyond the start of the service dates that are active at `t`. Any moment can be asked for directly.
- Identical inputs give identical outputs, byte for byte once encoded, on any machine and any replica.

### The baseline

`baseline` is the schedule exactly as published: every vehicle departs and arrives on its scheduled second, every trip runs, nothing is added. It ignores the seed: any seed gives the same state. Its pinned seed is `0`, so a request without a seed is the same request as one with `seed=0`.

### Scenarios

A scenario is a named rule that changes the baseline state. None exists yet; disruptions are the first planned ([future extensions](../principles.md#future-extensions)). When one is added, it must:

- be defined in this repo and listed in a scenario spec,
- be a pure function of the baseline schedule, `t` and the seed,
- draw any randomness only from a pseudo-random generator seeded from the scenario name, the seed, the service date and the id of the entity it affects, so that one trip's fate does not depend on how many others were computed first,
- have a pinned default seed, used when a request gives none,
- keep the property that any moment can be computed directly.

A scenario changes only realtime state. The GTFS Schedule feed is the same in every scenario.

### Builds

`f` is fixed for a build. A different world or different code is a different build and may give different answers; `feed_version` ([gtfs-schedule.md](../feeds/gtfs-schedule.md#feed_infotxt)) and the service version identify which build answered.

## Principles

**Inherited**
- [Deterministic](../principles.md#deterministic): this spec is that principle made exact.
- [Perfect first](../principles.md#perfect-first): the baseline adds nothing to the schedule.

**Local**
- **Random access over simulation.** When a future scenario would be easier to write as a step-by-step simulation, it must still be expressible as a direct function of `t`. If a behavior cannot be, it does not belong in a scenario.

## Open questions

1. The pseudo-random generator for scenarios and how a seed is mixed with names and ids. It must be specified exactly so other languages can reproduce it.
2. Whether scenarios carry their own version, so a changed scenario with the same name can be told apart.
3. Whether a scenario may ever change the schedule feed itself. A daylight-saving scenario would need to, and the rule above forbids it.
