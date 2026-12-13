---
status: done
depends: [map-viewer, always-on-deployment, agent-instructions]
specs:
  - specs/api/endpoints.md
  - specs/screens/map-viewer.md
  - specs/architecture.md
  - specs/behaviors/determinism.md
pr: 28
---

# Plan: Reloading the viewer always gets the current script

## Scope

In:

- After a deploy, a reload of the viewer kept running the old script for up to five minutes, because the page named `/viewer/viewer.js` and its other files by fixed addresses with `max-age=300`. Fix it: the page is always revalidated, and every file it loads from `/viewer/` is addressed by its content and cached forever.
- The public address of the always-on instance, `https://www.ridesimta.org`, in the README and in the architecture spec, and the agent instructions' "nothing private" rule worded so the two agree.
- The link check reads the skill written here and skips only the vendored skills that `skills-lock.json` pins.
- The history pins split into frozen and forecast groups.

Out:

- The caching of the feeds and the world files, which does not change.
- Any change to feed bytes.

## Implements

- `specs/api/endpoints.md`: the caching rules for the page and its `/viewer/` files.
- `specs/screens/map-viewer.md`: versioned addresses in the page and in the `viewer-assets` block the script reads.
- `specs/architecture.md`: the public address, check 6 and check 8's scope.
- `specs/behaviors/determinism.md`: frozen and forecast pins.

## Approach

1. `Viewer` computes each file's version once at start, the first 12 hex digits of the SHA-256 of its bytes; the glyphs share one version made from all of them. The page links every script and style sheet with `?v=` and carries a JSON block with the versioned addresses of the proto, the buildings and the glyph template.
2. The page answers with `Cache-Control: no-cache` and its `ETag`. A `/viewer/` file answers `public, max-age=31536000, immutable` when `v` is current, and `public, max-age=300` with the same bytes otherwise.
3. `viewer.js` reads the block and falls back to the plain addresses.
4. `tools/image/check.py` and the browser test check that the page's references are versioned.
5. `tools/check_links.py` reads `skills-lock.json` for the skills to skip.
6. `tests/test_frozen_history.py` holds `FROZEN` (by the day each pin was added) and `FORECAST`, with a test that no frozen pin's moment is after its pin day.

## Validation

- [x] Unit tests: the page is `no-cache`; a versioned file is `immutable`; no version and a stale version answer 200 with `max-age=300`; every reference in the page carries the current version; changing a file's bytes in a temporary copy changes its reference.
- [x] The browser test checks that every `/viewer/` request the page makes carries the current version.
- [x] Against a local service, curl shows the three header cases and the page's versioned references.
- [x] The link check covers `.agents/skills/null-island-factors/`, `.claude/CLAUDE.md` and `AGENTS.md`, and passes.
- [x] Every history digest, the CI baseline digest and the schedule zip are unchanged.
- [x] `null-island validate`, `pytest`, `null-island gtfs`, `check_links.py`, `specops next` and `dag`, and the `--viewer` browser test pass; the checkout is clean after the tests.
- [x] Nothing private in the added lines.

## Notes

- Version form: a `?v=` query string with the first 12 hex digits of the file's SHA-256, chosen over a hashed path so old and plain addresses keep working with no new routes.
- Unversioned vendor files now get `max-age=300` like every other unversioned `/viewer/` file, in place of `86400`.
- The glyphs share one version made from all glyph files, because MapLibre builds their addresses from one template.
- All existing pins were added on 2026-12-12, so `FROZEN` holds the 2026-12-01 and 2026-12-12 moments and `FORECAST` the 2026-12-13 and 2027-03-01 ones, `baseline` included. `baseline` never gains an entry, so its forecast pins hold like frozen ones.
- The link check found one broken anchor in the factors skill once it was in scope: `#show-the-analyst` is `#7-show-the-analyst`.
- `plans/always-on-deployment.md` still calls the hostname an open question. It is done and frozen, so it stays.

## Follow-ups

- None.
