---
status: done
depends: [viewer-feeds-menu]
specs:
  - specs/screens/map-viewer.md
  - specs/api/endpoints.md
pr: 69
---

# Plan: file sizes in the feeds list, and three endpoints corrections

## Scope

The second half of the owner's feeds menu, held back so the button could ship first ([`viewer-feeds-menu`](viewer-feeds-menu.md)): each file in the list shows its size, read from the service when the list first opens, never written into the page.

While writing the feeds list's links, three statements in `specs/api/endpoints.md` were found not to match the service. Each is corrected in its own commit, confirmed against the code and a local `null-island serve`:

- the planned ground-truth paths sat among the served endpoints, though each is a `404` today;
- the caching notes called `at` with `speed=0` a fixed moment, though `speed` without `from` is a `400`;
- open question 4 asked whether `/p/<profile>/` should serve the map viewer, which it does.

Out: any change to a feed, the service, a world file or a pinned digest.

## Implements

- `specs/screens/map-viewer.md`: [Feeds](../specs/screens/map-viewer.md#feeds), sizes; the `HEAD` requests in Data Requirements; the list's cost.
- `specs/api/endpoints.md`: the three corrections.

## Approach

1. The endpoints corrections, then the spec for sizes.
2. `viewer.js`: on the list's first opening, one `HEAD` per file at the link shown, with the page's stall limit; the `Content-Length` in kB, `gzipped` when the answer was compressed; nothing on failure.
3. A browser assertion that all five sizes appear in that form, and that the page asked for each file once, and only by `HEAD`.

## Validation

- [x] The ground-truth paths answer `404` from a local serve; `at` with `speed=0` and no `from` answers `400` and with `from` is cached as a fixed moment; `/p/baseline/` serves the viewer.
- [x] `test_the_feeds_list_links_every_feed_by_the_rules` sees five sizes of the form `350 kB` or `36 kB gzipped`, and exactly one `HEAD` per file across opening the list three times.
- [x] Screenshots of the open list at 1280 x 800 and 390 x 800 looked at.
- [x] No pinned digest moved.
- [ ] The suite and the viewer browser tests pass (see Notes).

## Notes

- The last Validation box is left to CI on this pull request. Locally, the 15 feeds, row and copy browser tests, `test_frozen_history.py`, `test_check_links.py` and `specops dag` passed; the full suite was not run on the loaded machine.
- A size is what the browser downloads: the GeoJSON files come gzipped to a browser, so their `Content-Length` is the compressed size and is labelled `gzipped`. The zips are sent as they are.
- Open question 4 in the endpoints spec keeps its number, marked resolved, because the done plan `profiles-and-seeds` cites questions 4 and 5 by number.

## Follow-ups

None.
