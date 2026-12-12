# Building a factor, step by step

The repo is spec-driven: specs lead, code follows, every chunk of work is a plan that freezes to `done`. The `specops` skill carries the method; invoke it and follow it for the plan file, the spec shape and the closeout. This file adds what is particular to a factor. Paths and names below are as they are in the repo today; check them again before you rely on them, and update this file if they moved.

Throughout, `<factor>` is the factor's name (`signal-delays`) and `<module>` is the same with underscores (`signal_delays`).

## Contents

0. Set up
1. Branch and plan
2. The spec
3. The implementation
4. The tests
5. The profile entry
6. Every check, as CI runs it
7. Show the analyst
8. The pull request

## 0. Set up

From the repo root, once:

    python3 -m venv .venv
    .venv/bin/pip install -e '.[dev]'
    .venv/bin/null-island validate
    .venv/bin/null-island viewer-assets

Python 3.12 or later. `viewer-assets` downloads about 2.5 MB for the map viewer. Node.js is needed only for the plan graph check (`specops`) and for world edits; Java or Docker only for the GTFS Schedule validator, which a factor does not affect (CI runs it anyway).

## 1. Branch and plan

    git switch -c feat/<factor> main

Write `plans/<factor>.md` with the plan protocol's frontmatter (`status: in-progress`, `depends:` on any framework plan it needs, `specs:` listing every spec it changes) and body. Use `plans/first-disruption-factor.md` as the model. Its Validation section must include, as checkboxes:

- the factor's draws use exactly its listed key fields, through `keyed_random`;
- factor independence, entity independence, random access, reproducibility, the seed override;
- `baseline` byte-identical before and after; the schedule zip identical under every profile;
- the spec's test vectors reproduced; a setting out of range is a `400`;
- the statistics envelope for seeds 0, 1 and 2;
- feeds agree with each other and with the schedule; predictions monotonic and not in the past;
- the dated entry starts no earlier than the merge day, and earlier frozen digests hold (`plans/README.md` asks for this line);
- the peak request stays under 2 seconds.

Commit it: `chore(plans): add <factor>`.

## 2. The spec

Write `specs/behaviors/<factor>.md`, shaped like `specs/behaviors/dwell-scatter.md`: Rule, Applies To, Details, Principles, Open questions. Details must include:

| Section | What it says |
|---|---|
| Settings | Table: name, type, range, default, meaning. `seed` row as in dwell scatter. Which values are a `400`. |
| The draws | How many draws, about what. The key fields after seed and factor name, in order, with types. Which uniform(s) each draw uses. Kind fields if two draws would share fields. |
| The distribution | The formula from uniforms to seconds, step by step in IEEE 754 doubles, and the rounding. Parameters by mode or period in a table, each with the analyst's reason and source. |
| Test vectors | A table computed by **running your reference module**, never by hand: seed, key fields, mode, settings, u0, intermediate value, final seconds. Include at least one per mode the factor touches and one at a non-default setting. Give one key in hex (`keyed_random.key(...).hex()`). |
| Propagation | How its effect carries along the trip and to later trips, as fixed rules. If it only adds dwell, say it uses dwell scatter's propagation unchanged and link it. |
| Bounded computation | Its cap per stop, and why the look-back stays short. Measured request times. |
| What the feeds report | What changes in VehiclePositions, TripUpdates and Alerts, in GTFS Realtime field names. |
| Expected envelope | The `tools/factor_stats.py` table for a full weekday under the factor, and the ranges the tests will assert for seeds 0, 1 and 2. |

Also, in the same `docs(specs):` commits:

- `specs/behaviors/determinism.md`: the "Named profiles" table and the "Today" table of dated entries, if a named profile changes; the sentence that says which factors are built.
- `specs/feeds/gtfs-realtime.md`, "Under a factor": name the new factor if it changes the actual timeline.
- `specs/README.md`: a row in the layout table for the new spec.
- `specs/behaviors/dwell-scatter.md`, "Future factors": if the new factor is one listed there, link it.

Commit: `docs(specs): <factor>, the second disruption factor` (or similar).

Write the test vectors after step 3 has a working module, then come back and fill them in. The spec still leads: its formula is fixed before the code.

## 3. The implementation

Mirror `src/null_island/dwell_scatter.py`:

- `src/null_island/<module>.py` with a docstring naming its spec, and:
  - `NAME = "<factor>"`;
  - the parameter table as a constant (like `RANGE`), and setting bounds as strings (`SCALE_DEFAULT`, `SCALE_MIN`, `SCALE_MAX`);
  - the pure distribution function(s), testable without a model (like `triangular`, `deviation`);
  - `extra(x, date, seed, settings)`: `x` is a `realtime.TripTimes` (fields `trip`, `block`, `arr`, `dep`, `dist`, `mode`; `x.trip` has `trip_id`, `route_id`, `direction_id`, `departure`, `stop_times`), `date` is `YYYYMMDD`, `seed` is the factor's seed, `settings` a dict of canonical strings. Return a tuple of whole seconds, one per stop, 0 at the first and last. Draw with `keyed_random.Prefix(seed, NAME, x.trip.trip_id, date)` and `.uniforms(<stop sequence>)` or similar, exactly the spec's fields;
  - `cap(x, settings)`: the most `extra` can return at any one stop of `x`, a true upper bound;
  - optional `day_stats(runs)`: extra columns for `tools/factor_stats.py`, such as the number of incidents (see that script's docstring).
- `src/null_island/profiles.py`:
  - `from . import dwell_scatter, <module>`;
  - a `Factor` constant beside `DWELL_SCATTER`, with a `Setting(...)` per setting;
  - add it to the tuple in `FACTORS = {f.name: f for f in (DWELL_SCATTER, ...)}`.
- `realtime.py` should need no change for a dwell-only factor. If you find you need to change it, you are doing framework work: stop and see "When the framework is not ready" in `SKILL.md`.

Commit: `feat(realtime): <factor>`.

## 4. The tests

Write `tests/test_<module>.py`, copying the structure of `tests/test_dwell_scatter.py` (its fixtures `model`, `feed`, `sweep`, and helpers `feed_bytes`, `day_runs`, `entities`, `decode`, `ts`, `off_shape` from `test_realtime`). Required, each named for what it shows:

| Test | Shows |
|---|---|
| Test vectors | `keyed_random.uniform` gives the spec's u0; the module gives the spec's seconds; the hex key matches. |
| Draws use exactly the key fields | `extra` equals a recomputation from `keyed_random` with the spec's fields. |
| Distribution bounds | The lowest and highest u give the bounds; strength 0 gives 0; `cap` is never exceeded over a full day. |
| Independence from other factors | With `dwell-scatter` and a test-only factor (dwell scatter's `Holdups` pattern), this factor's draws and its effect on trips the other does not touch are byte-identical with and without it, in either order. |
| Independence from added or removed routes | Remove a route from a copy of the world (the `w` fixture); every other trip's draws and times are unchanged. |
| Order and process independence | The same moments computed alone, after a sweep, shuffled, and in fresh processes with different `PYTHONHASHSEED` give the same bytes. |
| Seeds | Request seed changes the bytes; `<factor>:seed=s` equal to the request seed is no override; another value re-rolls only this factor. |
| Baseline unchanged | Strength 0 (if it has one) gives `baseline` bytes; `baseline` bytes at fixed moments are unchanged. |
| Statistical envelope by mode | A full weekday under the factor, seeds 0, 1 and 2: mean, 95th percentile, worst and on-time share within the spec's ranges, per mode it touches; modes it does not touch unchanged. |
| Feeds agree with each other and the schedule | Every realtime id is in the schedule; vehicles are on their shapes; TripUpdates and VehiclePositions agree on stop and trip; predictions never decrease along a trip and are never before `t`. |
| Look-back is bounded | At the widest setting, every draw at its cap, no block runs into a whole extra day (dwell scatter's `test_the_lookback_covers_any_lateness`). |
| Performance | A weekday 08:00 request under the factor stays under 2 s. Measure and write the numbers in the spec. |
| Bad settings | Out-of-range and wrong-type values are a `400` from the service, with the range in the message. |
| Dated entry | The named profile before the start date gives the old bytes, including a trip after midnight on the day before; after it, the new ones. |

Then extend the existing tests:

- `tests/test_frozen_history.py`: add moments just before and just after the new start date under every named profile, with their digests. Never edit an existing digest to make it pass; see [rules.md](rules.md#4-history-is-frozen) for the one case that needs a maintainer.
- `tests/test_profiles.py` (`list(profiles.FACTORS)`) and `tests/test_service.py` (the `/version` body and the unknown-name body list the factors): add the new name.
- `tests/test_dwell_scatter.py`, `test_realistic_from_its_start_is_not`: if `realistic` changes, after the new start `realistic` equals the combined custom profile, not `dwell-scatter` alone.

Commit: `test: <factor>`.

## 5. The profile entry

Only if the analyst wants it in a named profile. In `profiles.py`, add a new `Entry` to `REALISTIC` (never edit the existing one):

    REALISTIC = named("realistic", (
        Entry(dwell_scatter.NAME, (), start="2026-12-13"),
        Entry(<module>.NAME, (), start="YYYY-MM-DD"),   # no earlier than the merge day
    ))

Settings in an entry are only those that differ from the defaults, as `(("name", "value"),)`, sorted. Update the tables in determinism.md and the README's paragraph on profiles in the same pull request. If the review runs past the start date, move it later before merge.

Until the entry starts, anyone can try the factor as a custom profile: `profile=<factor>` or `/p/dwell-scatter,<factor>/`.

## 6. Every check, as CI runs it

`.github/workflows/ci.yml` runs these. Run them all before you show the analyst or push:

    .venv/bin/null-island validate                    # the world still passes (it should be untouched)
    .venv/bin/pytest                                   # every unit test, including frozen history
    git status --porcelain                             # must print nothing after the tests: no generated files left
    python3 tools/check_links.py                       # every relative Markdown link resolves
    .agents/skills/specops/scripts/specops next        # the plans graph parses (needs Node.js)
    .agents/skills/specops/scripts/specops dag
    .venv/bin/null-island gtfs && sha256sum dist/gtfs/schedule.zip   # same digest as on main: the schedule did not change

The service smoke test, as CI does it (port 8080 by default; use `--port` if that is taken):

    .venv/bin/null-island serve &
    at=2027-03-01T08:00:00Z
    curl -fs "http://127.0.0.1:8080/p/baseline/gtfs-rt/vehicle-positions?at=$at" | sha256sum
    #   must be c16d175c0626e0df7631e86927d7bafd157f5dc464a2c11ea35cd5693dcb2feb, the pinned baseline
    curl -fs "http://127.0.0.1:8080/p/realistic/gtfs-rt/vehicle-positions?at=$at" | sha256sum   # must differ
    curl -s "http://127.0.0.1:8080/gtfs-rt/trip-updates?profile=<factor>:<setting>=<out of range>"  # a 400 naming the range
    kill %1

Optional, and CI covers them: `pytest tests/test_realtime.py --gtfs-rt-js -k another_library` (a second decoder, needs Node.js and npm); the headless viewer check (`pip install -e '.[dev,browser]'`, `python -m playwright install chromium`, `pytest tests/test_viewer_browser.py --viewer`); `tools/gtfs-validator/run.sh` (needs Docker, or Java and the jar).

Stop every server you start.

## 7. Show the analyst

Do this before the pull request, and again after each change of settings.

**(a) What it does**, in three to six plain sentences: what happens, where and when, how often and how bad, how it clears, what the feeds say. No code words.

**(b) The numbers.** A full weekday, by mode, with and without the factor:

    .venv/bin/python tools/factor_stats.py --profile <factor-or-profile> --against baseline
    .venv/bin/python tools/factor_stats.py --profile realistic --against baseline --date 2027-03-06   # a Saturday

It prints a Markdown table: trips, stop events, mean lateness, 95th percentile, worst, on time within 60 s, on time by the one minute early to five minutes late rule, trips ever five minutes late, and any columns the factor's `day_stats` adds. Use `--seed 1` and `--seed 2` to show it is not one lucky day. Paste the table to the analyst and say in one line what changed.

**(c) Watching it.** Start the service, then give these addresses (the time and speed are only a suggestion: pick a moment where the factor shows, such as a peak):

    .venv/bin/null-island serve
    http://127.0.0.1:8080/p/<profile>/?at=2027-03-01T07:45:00Z&speed=60
    http://127.0.0.1:8080/p/baseline/?at=2027-03-01T07:45:00Z&speed=60

Open both side by side. `<profile>` is `realistic` (once the entry has started at that date), or a custom profile like `dwell-scatter,<factor>`. The time form at the top changes date, time and speed; the status line shows the profile and seed. Hover a vehicle for its trip. Tell them what to look for: which line, which stretch, what a late vehicle looks like next to the on-time one. For the raw feed, add `/gtfs-rt/trip-updates?at=...&format=json` under the same `/p/<profile>` prefix and point at the `delay` values.

Then ask: **"Does this look like real service to you? What would you change?"** Turn their answer into a settings change or a spec change, rerun (b) and (c), and ask again. When the numbers change, the spec's envelope and the tests change with them, in that order.

## 8. The pull request

Close out per the `specops` skill: the plan's Validation boxes checked with evidence, Notes (measured times, the statistics, decisions), Follow-ups, `status: done`, in the last commit. Push the branch and open a pull request against `main`, not a draft unless it is waiting on framework work:

    git push -u origin feat/<factor>
    gh pr create --base main --title "<Plain title: what riders would see>" --body-file <file>

A body a non-coder can read:

    ## What this adds
    Two to four plain sentences: the disruption, where and when, how bad, what the feeds report.

    ## Who asked and why
    The analyst's goal in one or two sentences, and the source of the numbers.

    ## What it looks like
    The factor_stats table, with and without, for a weekday.
    Viewer addresses to compare.

    ## Where it applies
    The profile and the start date, or "custom profile only".
    Past feeds are unchanged.

    ## Checks
    What was run and passed. Any digest that changed, with its reason, at the top if there is one.

    ## Not in this change
    What was left out on purpose, and any framework work it waits on.

Never merge it. Tell the analyst the link and what happens next: a maintainer reviews, and may ask questions they can answer.
