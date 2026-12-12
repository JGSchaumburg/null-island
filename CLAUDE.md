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

## Disruption factors and profiles

To add, change, tune or review a factor or a named profile, use the **null-island-factors**
skill (`.agents/skills/null-island-factors/`). It is written for sessions with a transit analyst
who does not write code: the conversation first, then the spec, the build and the checks.

## World files

The base map and alignments (`world/*.geojson`) must stay in canonical form
(`specs/world/format.md`); edit them with a tool that writes that form
(`null_island.geojson` in `src/null_island/`). Transit and service data are gitsheets records under
`world/transit/` and `world/service/`, declared in `.gitsheets/`.

- Before editing transit or service records, read the **gitsheets** skill
  (`.agents/skills/gitsheets/`): never hand-serialize TOML, batch bulk writes into one
  commit, and run `gitsheets check <sheet> <file> --fix` after editing a record file.
- Records stay on the code branch (`specs/world/format.md`, How records are written).
  After a gitsheets write, run `git checkout HEAD -- world/`.
- Run `null-island validate` after any world change, and `pytest` after any code change.
  Install with `pip install -e '.[dev]'` in a venv.
