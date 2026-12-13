---
status: done
depends: [factors-skill]
specs:
  - specs/architecture.md
pr: 27
---

# Plan: Agent instructions

## Scope

In:

- Rewrite the agent instructions so a coding agent in a fresh clone knows what the project is, where things live, how to run and check it, the rules that must not be broken, which skill to use when, how to work here, how to work with someone who does not write code, and what the framework cannot do yet.
- Move them from the repo root to `.claude/CLAUDE.md`, one file only, and keep every reference to them true.
- `AGENTS.md` at the root: a one-line pointer to `.claude/CLAUDE.md`, for agent tools that read that name.

Out:

- Any change to code, tests, the world or the installed skills.

## Implements

- `specs/architecture.md`: `.claude/CLAUDE.md` and the skills in the layout table.

## Approach

1. Read the specs, plans, skills, CI workflow, `pyproject.toml`, tools and tests the file points to.
2. Run every command the file gives, in a fresh venv.
3. Keep the old file's substance (the specops rules, the world-file rules) and fold it into the new shape, pointing to specs and skills rather than repeating them.

## Validation

- [x] Every command in the file was run and works, except `tools/gtfs-validator/run.sh` and `pytest --gtfs-validator`, which need Docker or Java; CI runs them.
- [x] `tools/check_links.py` passes with the moved file in scope; every spec anchor it links resolves.
- [x] `pytest`, `null-island validate`, `specops next` and `dag` pass; the checkout is clean after the tests.
- [x] Every skill under `.agents/skills/` is named in the file, with its `.claude/skills/` link.
- [x] Nothing private in the added files.

## Notes

- The factor skill's rules cite the file's "World files" section, so that heading stays and the citation names the new path.
- `plans/factors-skill.md` names the old path. It is done and frozen, so it stays.

## Follow-ups

- None.
