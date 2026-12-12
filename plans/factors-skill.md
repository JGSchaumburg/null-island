---
status: done
depends: [first-disruption-factor]
specs:
  - specs/architecture.md
pr: 18
---

# Plan: A skill for building factors with an analyst

## Scope

In:

- An agent skill, `null-island-factors`, authored in this repo, for building, changing, tuning and reviewing disruption factors and named profiles with a transit analyst who does not write code.
- `tools/factor_stats.py`: a full service day's lateness by mode under a profile, against another, for showing an analyst what a factor does.
- A README section for the analyst, and a line in `CLAUDE.md` naming the skill.

Out:

- Any change to a factor, a profile, the framework or the world.
- Evals of the skill, by request.

## Implements

- `specs/architecture.md`: `tools/factor_stats.py` in the layout table.

## Approach

1. Read the specs, the dwell scatter code and tests, and run the service, so every command in the skill is one that was run.
2. Write the skill as a lean `SKILL.md` with references: the conversation, the rules with their reasons, the build steps, design notes by kind of factor with what the framework cannot do yet, and dwell scatter as the worked example.
3. Write the statistics script with a test, and check it reproduces the dwell scatter envelope.
4. Verify the README's setup in a fresh clone.

## Validation

- [x] The skill's frontmatter is valid and `.claude/skills/null-island-factors` resolves, linked as the other two skills are.
- [x] `tools/factor_stats.py` reproduces the dwell scatter envelope (bus 44 s, 119 s, 215 s, 72%; subway 11 s, 30 s, 48 s, 100%), and its test covers the table, an added column and bad input.
- [x] Every command the skill and the README give was run and works, the README's from a fresh clone.
- [x] `pytest`, `null-island validate`, `tools/check_links.py`, `specops next` and `dag` pass; the checkout is clean after the tests.
- [x] Nothing private in the added files.

## Notes

- The framework today lets a factor add or remove dwell at stops only. The skill sends anything else (running time, skipped stops, cancellations, alerts, vehicle interaction) to its own framework plan.
- `tests/test_frozen_history.py` pins `realistic` at 2027-03-01, still in the future. The first factor added to `realistic` before then changes that digest. The skill has the agent put that change in its own commit with the reason and flag it for a maintainer, as determinism.md asks.

## Follow-ups

- Tracked as: whether the frozen-history test should pin only past moments, so adding a factor to `realistic` never touches an existing digest (see Notes).
