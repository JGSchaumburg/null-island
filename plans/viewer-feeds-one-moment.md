---
status: done
depends: [viewer-feeds-menu]
specs:
  - specs/screens/map-viewer.md
---

# Plan: one moment for the whole feeds list

## Scope

A fix to the feeds list ([`viewer-feeds-menu`](viewer-feeds-menu.md)), found by a CI run of the map viewer check that failed once: with the clock playing, a realtime row showed `at=…08:01:00Z` while its **JSON** link named `at=…08:01:05Z`. Both were read in one page evaluation, so the page itself had shown two moments in one row.

The cause: each write of the list asked the clock for the moment once for a row's path and again for its **JSON** link, and once more for every other row. A step of 5 seconds that fell between two of those readings split a row, or the list, until the next check a second later. **Copy** and **JSON** at a press read the clock again too, apart from the path shown.

Out: any other change to the list, the links' rules, a feed or a pinned digest.

## Implements

- `specs/screens/map-viewer.md`: [Feeds](../specs/screens/map-viewer.md#feeds), one sentence: one moment is taken for the whole list each time its links are written, by the check or at a press.

## Approach

1. The spec sentence.
2. `viewer.js`: the moment is taken once per write of the list, and every path, **JSON** link and file link of that write is made from it. A press on **Copy** or **JSON** rewrites the list at the moment of the press first, then copies or opens the row's link, so it is the link the row shows.
3. The browser test reads a row's values and the moment it checks them against in one evaluation, and checks the list again with the clock a whole step on at every reading of it, which splits a row every time on the old code.

## Validation

- [x] On the old code, the new check fails as CI did (`at=…08:27:00Z&format=json` against a path at `08:26:55Z`); with the fix it passes.
- [x] The feeds tests run 30 times in a row locally, all passing.
- [x] CI's map viewer check passes.
- [x] No pinned digest moved.
