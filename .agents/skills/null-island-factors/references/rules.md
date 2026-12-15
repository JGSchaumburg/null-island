# The rules a factor must keep

Each rule comes from a spec. The source is named so you can read the full text; the "why" line is what you tell the analyst when a rule shapes their design. None of these is traded away to make a test pass.

## Contents

1. Every draw is keyed
2. Any moment, directly, with a bounded look-back
3. The baseline never changes
4. History is frozen
5. The schedule feed never changes
6. Every realtime id is in the schedule
7. Who is in the feed, and the model and output split
8. What a factor may touch
9. Settings have ranges; a bad value is a 400
10. Cause and effect are fixed rules, never new draws
11. The world is out of scope

## 1. Every draw is keyed

Source: `specs/behaviors/determinism.md`, "Randomness is keyed, never sequential", "The key", "From key to numbers".

- Every random number comes from `null_island.keyed_random` (`uniform`, `uniforms`, `normal`, `exponential`, `bernoulli`, or `Prefix` for many keys sharing their leading fields).
- The key is the seed, the factor's name, then the factor's own fields in the order its spec lists them: ids as strings exactly as in the GTFS Schedule feed, the service date as the string `YYYYMMDD`, moments as integer Unix seconds, sequence numbers as integers.
- A draw about a trip carries its service date, because trip ids repeat every day.
- Two kinds of draw in one factor that would share fields add a string field naming the kind (`"onset"`, `"length"`).
- More than four uniforms from one key: add an integer index field.
- Never Python's `random`, never `numpy.random`, never `time.time()`, `datetime.now()` or anything else that reads the clock, never a counter or a generator that remembers its last value.
- Prefer formulas with only exact operations and `sqrt` (dwell scatter's triangular distribution). `ln` and `cos` can differ in the last bit between languages (open question 1 in determinism.md). If you need them, round to whole seconds and say so in the spec.

Why: "Each roll of the dice is named after what it is about: this trip, this day, this stop. So any moment replays exactly, in any order, on any machine, and adding a route or another factor never changes anyone else's dice."

## 2. Any moment, directly, with a bounded look-back

Source: determinism.md, "What purity means here"; dwell-scatter.md, "Bounded computation".

- The state at a moment `t` is computed from scratch for each request. The service keeps nothing between requests and never looks at an earlier service date than the ones active at `t`.
- Everything a factor needs at `t` must come from draws keyed to the service dates active at `t`. A vehicle's history is a short walk of its block on that service date, never a replay of the day before.
- The framework relies on each factor's `cap`: the most it can add at any one stop. It uses the cap to skip finished blocks and to start a block's walk at the last trip that certainly starts on time (a "reset"). If `cap` is ever smaller than what `extra` really returns, the walk starts too late and answers change depending on when you ask. Keep `cap` a true upper bound and test it.
- A factor that adds a lot of time makes walks longer and requests slower. The peak request test (under 2 seconds at 08:00 on a weekday) is the guard.

Why: "Anyone can ask for 8:00 am next Tuesday and get it at once, without the server simulating the whole day. That is also why a disruption cannot carry over from yesterday."

## 3. The baseline never changes

Source: principles.md, "Perfect first"; determinism.md, "Profiles".

- `baseline` makes no draws and runs exactly on the schedule. A factor is reached only through a profile.
- No factor's code path may run when its profile has no entries. `baseline`'s bytes must be identical before and after your branch.
- Setting a factor's strength to zero (if it has such a setting, like `scale=0`) should give the baseline's bytes. That is a cheap, strong cross-check.

Why: "People test their tools against the perfect schedule. If it drifts, every one of their tests breaks."

## 4. History is frozen

Source: determinism.md, "Dated entries" and "History is frozen"; `plans/README.md`; `tests/test_frozen_history.py`.

- A factor enters a named profile as a **new dated entry** in `profiles.py` with a `start` date **no earlier than the day the pull request merges**. Pick a date a few days out, and move it later if the review runs past it.
- Entries apply per **service date**, so a whole service day runs with the entry or without it. A trip after midnight belongs to the day before.
- An entry that has started is never edited. Changing a factor's settings in a profile ends its entry (`end`) and adds a new one. Taking a factor out sets `end`.
- `tests/test_frozen_history.py` pins digests of fixed moments under every named profile. **Add** new moments (for example one just before and one just after your start date). Never edit a digest to get a test green.
- One honest exception to watch for: a pinned moment that is **after your new start date and still in the future** will change, because your factor now runs then. That moment was not history yet. Do not just overwrite it. Put the digest change in its own commit whose message gives the reason, say it at the top of the pull request, and let a maintainer decide. determinism.md asks for exactly this: "A change to them is a change to history and needs its own reason, stated in the pull request." Every pinned moment before your start must keep its digest; if one changes, your entry is wrong.
- Other tests that compare `realistic` with a single factor at a future date (for example `test_realistic_from_its_start_is_not` in `tests/test_dwell_scatter.py`) need the new combination after your start date. Update them to say what `realistic` now is; do not delete them.
- The CI smoke test pins the `baseline` digest at 2027-03-01 08:00. It must not change.

Why: "A feed for last Tuesday is a fact. Someone may have built a report on it. We only change the future."

## 5. The schedule feed never changes

Source: determinism.md, "History is frozen" (last paragraph); gtfs-realtime.md, "Rule".

- A profile changes only what GTFS Realtime reports. `schedule.zip` and the world files are byte-identical under every profile, and `null-island gtfs` gives the same bytes before and after your branch.

Why: "The timetable is the promise. A disruption is the service failing to keep it, so it shows in the realtime feeds, never in the timetable."

## 6. Every realtime id is in the schedule

Source: gtfs-realtime.md, "Rule" and "Under a factor".

- Every `trip_id`, `route_id`, `stop_id` and `start_time` in a realtime feed is one the schedule has, under every profile. A vehicle id is a unit of the fleet, such as `bus/1042`, and a factor never changes which unit works a block. Ids and `start_time` stay the schedule's. The two exceptions are a detour's `shape_id` and a detour's temporary stop's `stop_id`, which GTFS Realtime requires to differ from every schedule shape and stop. A temporary `stop_id` appears only in the trip updates feed: its `Stop` entity, the `ReplacementStop` and the modified trip's update.
- No added trips, and no new stops outside a detour. A detour may serve a temporary stop, written in its record. A replacement trip needs framework and spec work first (GTFS Realtime has `NEW` trips, but this project has not specified them).

Why: "Any consumer must be able to join each realtime row to the timetable."

## 7. Who is in the feed, and the model and output split

Source: gtfs-realtime.md, "Vehicles in service" and "Under a factor".

- The state model (`realtime.Model`) keeps every block's vehicle and what it is doing at every moment: on a trip, turning around, pulling out, parked, out of service. Only the GTFS Realtime serializers filter it down to vehicles in service. Keep that split: a factor changes the model's timeline, never the serializer's filter.
- The **in-feed rule** reads the actual timeline: a vehicle is in the feed when its trip is under way, when it pulls out within `pull_out_s` of its first departure, or after a short turnaround (at most 1,200 s). A factor that makes vehicles late automatically keeps them in the feed longer; do not special-case it.
- TripUpdates holds every trip whose vehicle has not finished it and whose scheduled first departure is within an hour of `t`.

Why: "Later feeds will report non-revenue time too, so the model knows everything and each feed decides what to show."

## 8. What a factor may touch

Source: realtime.py's `Perturbation` and `Model.runs`; dwell-scatter.md, "Propagation".

Today a factor is a module with two functions, called by `realtime.Perturbation`:

- `extra(x, date, seed, settings)`: whole seconds added to the scheduled dwell at each stop of one trip on one service date, as a tuple (0 at the first and last stop).
- `cap(x, settings)`: the most it adds at any one stop of that trip.

The framework then applies the shared rules: running time between stops is the schedule's, no departure before its scheduled time, lateness carries along the trip and into the next trip of the block minus the layover, predictions project current lateness. Several factors' extras are summed.

So a rule factor may decide **extra dwell per stop**, and a `delays` record **extra running time per segment** (`running_time.Delay`: `running` and `bound`, summed by `Perturbation.running`). A `cancellations` record cancels whole trips or skips stops (`cancellations.Cancel`: `cancels` and `skips`, combined by `Perturbation.status`), and an `alerts` record posts a notice. None of them may, without framework work: make a vehicle early except after a skipped stop, add a trip, move a vehicle off its shape or delay another vehicle. See [factor-types.md](factor-types.md#what-the-framework-supports-today).

A factor never reads another factor's draws or results, and never changes `keyed_random`, the key encoding, or another factor's module.

Why: "Each factor is a separate cause. Keeping them apart means you can switch one off and the others behave exactly as before."

## 9. Settings have ranges; a bad value is a 400

Source: determinism.md, "Grammar" and "Canonical form"; endpoints.md, "Response".

- Each setting has a name, a type (integer, decimal or a list of words), a range and a default, declared as a `profiles.Setting` and listed in the factor's spec with its meaning.
- Every factor also accepts `seed` (the factor seed override); the framework handles it.
- A value out of range or of the wrong type is a `400` from the service, with a message naming the range. Test one.
- Settings reach `extra` as canonical strings in a dict; convert them yourself.
- Names: lower case, digits and single hyphens, at most 32 characters. A factor name must not be a named profile's name.
- Keep settings few. One "strength" setting (like `scale`) plus at most a couple of others is usually right. Legible over realistic.

Why: "A setting is part of a URL anyone can share, so it has to be checked and written one way."

## 10. Cause and effect are fixed rules, never new draws

Source: determinism.md, "Cause and effect between factors".

- Keyed draws make the random inputs independent. Effects that spread (a late vehicle delaying the next trip of its block, one train holding the one behind) are computed by fixed rules written in the spec, downstream of the draws. They never draw again, and they keep the bounded look-back of rule 2.

Why: "The dice say what went wrong. The rules say what that does to everything else, the same way every time."

## 11. The world is out of scope

Source: principles.md, "One world for everyone" and "Display only"; `.claude/CLAUDE.md`, "World files".

- A factor never edits the timetable: nothing under `world/transit/`, `world/service/` or their sheet configs. Disruption records under `world/disruptions/` are the one part of the world a factor writes, and they change only the realtime feeds of the profiles that pick them. Any other world change is its own pull request, and changes history under every profile (open question 3 in determinism.md and open question 1 in disruption.md).
- If a factor needs data the world lacks (a list of signal segments, a depot), stop and discuss it with the analyst and a maintainer: it may belong in the world as new records, which is a separate change, or in the factor's own constants, cited in its spec. Dwell scatter keeps its per-mode table in its own module and spec.

Why: "There is one island for everyone. A disruption changes how the service runs, not the map."
