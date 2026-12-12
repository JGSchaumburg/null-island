# Plans

Specs say what should be true. Plans say how the work gets there next. Each plan is one file, `plans/<slug>.md`, with its status, dependencies, the specs it implements and the checks that prove it done. A plan freezes when it is done.

The protocol is in [`.agents/skills/specops/references/plans-protocol.md`](../.agents/skills/specops/references/plans-protocol.md).

A plan merges `done`, with two exceptions that merge `planned`: a batch of plans written together to be worked through next, and a plan that holds a promise a merged spec makes before any code can show it, such as the guarantees of keyed random draws, which need a disruption factor to test.

This file keeps no status table and no graph. Ask the plan files instead:

    .agents/skills/specops/scripts/specops next
    .agents/skills/specops/scripts/specops dag

A plan that adds a factor to a named profile, changes a named profile's settings or takes a factor out of one gives the change a dated entry that starts no earlier than the day its pull request merges, and says so in Validation. Past moments keep their bytes ([history is frozen](../specs/behaviors/determinism.md#history-is-frozen)).
