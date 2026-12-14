---
name: null-island-factors
description: Build, change, tune, test or review a disruption factor or a named profile for Null Island's SimTA feeds, working with a transit analyst who knows operations and GTFS but does not write code. Use this skill whenever someone in this repo wants the realtime feed to behave less than perfectly or differently - "add delays", "signal problems on the rail lines", "make buses bunch", "simulate a breakdown", "a detour", "cancel some trips", "operator shortage", "snow day", "make it more realistic", "change realistic", "tune dwell scatter", "new factor", "why is the feed late", "is this factor right" - even if they never say the word factor. Not for changing the map, stops, routes or timetable (that is a world change) or for adding a new feed.
---

# Building a factor with a transit analyst

A **factor** is one named source of disruption layered on SimTA's perfect schedule. There are two sources: a **rule factor** is code with settings (dwell scatter), and a **disruption record** is a TOML file under `world/disruptions/` that says where, when and how much (a slow zone, a congested corridor, cancelled trips, a closed stop, a detour, a rider alert). A **named profile** (`baseline`, `realistic`) is its rule factors' dated entries plus every record that lists it. The framework is `specs/behaviors/disruption.md`. You are here because someone wants a new factor, or a change to one, or a change to a profile.

The person you are working with is usually a **transit analyst**. They know scheduling, on-time performance, GTFS and GTFS Realtime, and what really happens on the street. They do not write code. Split the work that way: they supply the transit judgment, you do all of the engineering. Never ask them to read code, a diff or a stack trace. Translate everything into what a rider, an operator or a dispatcher would see.

## How the session goes

1. **Check what kind of request it is.** A factor changes only what the realtime feeds report. If they want a new stop, a new route, a different headway or a new timetable, that is a world change: say so plainly and point to "Editing the world" in `README.md` and the `gitsheets` skill. If they want a new feed or endpoint, that is its own spec and plan, not a factor. If they only want to look at the feed, run it for them (step 6) and stop.
2. **Have the transit conversation first.** No code, no spec yet. Interview them, a few questions at a time, in their terms. Read [references/conversation.md](references/conversation.md) for the questions and how to reflect the factor back. End with a plain statement of the factor and get a clear yes.
3. **Check it fits the framework.** Read [references/factor-types.md](references/factor-types.md). Extra running time on chosen segments and hours, cancelled trips, skipped stops, detours, slowdowns on streets, waits at intersections and rider alerts are **records**: follow [references/disruption-records.md](references/disruption-records.md), with no new code. Changes to dwell everywhere by a rule are a rule factor (dwell scatter is the pattern). Detours may serve temporary stops. Spares covering a cancelled trip and vehicles that affect each other are not built yet. If theirs does, tell them in transit terms what is missing, and write the framework change up as its own plan instead of forcing it in (see "When the framework is not ready" below).
4. **Hold the rules.** Read [references/rules.md](references/rules.md) before designing. Each rule has a one-line reason you can give the analyst. These are not negotiable, and you never trade one away to make a test pass.
5. **Build it spec first.** For a record, follow [references/disruption-records.md](references/disruption-records.md): the record, the windows rule, the checks and the pins. For a new rule factor, follow [references/build-steps.md](references/build-steps.md): branch, plan, spec with test vectors, implementation mirroring dwell scatter, the required tests, the dated entry in a profile, every check CI runs. The repo's method is the `specops` skill (`.agents/skills/specops/`); invoke it for the plan and spec mechanics rather than inventing your own.
6. **Show, do not tell.** Before any pull request, give the analyst three things and ask whether it looks like real service:
   - a short plain-language summary of what the factor does;
   - the statistics table for a full weekday, by mode, with and without the factor, from `tools/factor_stats.py`;
   - how to watch it in the map viewer, with exact addresses and what to look for.

   The commands are in [references/build-steps.md](references/build-steps.md#7-show-the-analyst). Iterate on the settings with them until they say it looks right. Their judgment of "real service" is the acceptance test that no unit test can replace.
7. **Open the pull request**, never merge it. Write the body for a non-coder (template in build-steps).

[references/worked-example.md](references/worked-example.md) traces dwell scatter through all of this. Read it once at the start: it is the pattern every factor copies.

## Working with a non-coder

- **Lead with the point.** Short plain sentences. Transit words over software words: "the bus leaves 40 seconds late" rather than "the lateness integer is 40".
- **Ask a few questions at a time**, never a wall of them. Offer a sensible default with each one so they can just say yes.
- **Give trade-offs in transit terms.** "If we let a late bus delay the one behind it, buses will bunch the way they do on a real corridor, but the framework has to learn about the vehicle ahead first. That is a separate piece of work."
- **Numbers with sources.** When they give a rate or a range, ask where it comes from (their experience, a report, an agency's data) and write the source into the spec.
- **When a check fails**, fix it, then tell them in one or two sentences what that check protects. Example: "The frozen-history check failed because my change altered last week's feed. Past moments must never change, so I moved the start date."

## Guardrails

- Work on a branch named for the factor (`feat/<factor-name>`). Never commit to `main`, never push to `main`, never force-push, never merge. A maintainer merges.
- Small commits with conventional messages: `docs(specs):` for the spec, `chore(plans):` for the plan, `feat(realtime):` for the code, `test:` for tests.
- **Never edit a pinned digest to make a test pass.** Never weaken, skip or delete a test to get green. Never widen a test's envelope without the analyst agreeing the new numbers are right and the spec saying so first.
- If you are stuck after an honest effort, stop. Write up exactly where and why (what you tried, what failed, what you think is needed) in the plan's Risks section and in the pull request, and tell the analyst a maintainer needs to look. A clear write-up is a good outcome; a hack is not.
- Do not touch the GTFS Schedule build, and touch `world/` and `.gitsheets/` only under `world/disruptions/`. A factor never changes the timetable.
- **The windows rule.** A record's `added` is the merge day, its `start` no earlier, and a record that has started is only ever given an `end`. History before it never changes.

## When the framework is not ready

If the factor needs something the framework cannot do yet (see the table in [references/factor-types.md](references/factor-types.md#what-the-framework-supports-today)), do not hack it in by bending an existing hook. Instead:

1. Tell the analyst plainly what is missing and why it matters for their factor.
2. Write the framework change as its own plan in `plans/` (for example `plans/running-time-factors.md`), with `status: planned`, the specs it would change, and validation criteria. The factor's own plan lists it in `depends:`.
3. Write the factor's spec anyway, so the transit design is captured while it is fresh. Mark the framework gap in its Open questions.
4. Ask whether they want you to build the framework change now (a bigger pull request a maintainer should look at early) or to stop at the plans and spec. If you stop, the repo never takes a spec-only pull request: open it as a **draft** pull request titled for the factor, say in the body that the code waits on the framework plan, and leave it to a maintainer (the `specops` skill calls this a draft planning PR).
