# Null Island

## Spec-driven development (specops)

This project uses spec-driven development. `specs/` is the source of truth for what
should be true; `plans/` is the work-in-flight DAG that bridges specs to merged code.
The **specops** skill (`.agents/skills/specops/`) carries the full methodology. Invoke it
before writing specs, planning, or building.

- **Specs lead.** Before changing behavior, change the spec; bring code into conformance
  after. Spec and code drift is a bug, not debt.
- **Never a spec-only PR.** Open the branch and PR for the feature, start it with the
  `docs(specs):` commits and the plan, add the implementation on the same branch, and
  merge only when the plan is complete.
- **`plans/` is the planning system.** Every chunk of work lands as a file in `plans/`
  that freezes to `done` as the record of what got built. The issue tracker is the backlog.
- **A spec change ripples to its plans.** After editing a spec, review the plans that
  implement it (`grep -l '<spec-path>' plans/*.md`).

Query the DAG: `.agents/skills/specops/scripts/specops next` and
`.agents/skills/specops/scripts/specops dag`.

## World files

`world/*.geojson` must stay in canonical form (`specs/world/format.md`). Edit them with a
tool that writes that form, then run `tools/sketch/verify.py` until the real validator lands.
