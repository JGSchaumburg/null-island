---
status: done
depends: [running-time-delays, service-alerts]
specs:
  - specs/behaviors/disruption.md
pr: 33
---

# Plan: The factors skill for disruption records

## Scope

In:

- The `null-island-factors` skill covers authoring a running-time delay and an alert as records, with the windows rule and the frozen-history guard.
- `README.md` and `.claude/CLAUDE.md` where they describe factors, profiles and known limits.

Out:

- Cancellations and detours in the skill: with their plans.

## Validation

- [x] The skill says when a disruption is a record and when it is a new rule factor, and gives the record fields, an example and the commands that check it.
- [x] Every command it gives was run.
- [x] `tools/check_links.py` passes.

## Notes

- New reference: `.agents/skills/null-island-factors/references/disruption-records.md`. `SKILL.md`, `factor-types.md` and `rules.md` point to it.
