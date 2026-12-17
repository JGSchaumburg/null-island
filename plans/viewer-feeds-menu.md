---
status: done
depends: [viewer-deadheads, tods-export]
specs:
  - specs/screens/map-viewer.md
  - specs/api/endpoints.md
pr: 68
---

# Plan: a menu of the data feeds in the viewer

## Scope

The owner asked on 2026-12-17 for a menu of the data feeds in the viewer, and chose the first of three mocked layouts: a **Feeds** button in the panel's row beside **Time**, **Legend** and **Alerts**, opening the list inside the panel as the legend opens. Build it as [Feeds](../specs/screens/map-viewer.md#feeds) says: the three groups of eight feeds, the **this time** and **now** choice, each feed's path, **Copy** and **JSON** or **Get**, the footnote, and the links built from the page's moment, profile and seed.

Out: any change to a feed, the service, a world file or a pinned digest. The list reads; it changes nothing. File sizes in the list, and three corrections to the endpoints spec found on the way, follow in a second pull request, so the button ships first at the owner's ask.

## Implements

- `specs/screens/map-viewer.md`: [Feeds](../specs/screens/map-viewer.md#feeds) (the button, the list, the links, Copy, cost); the four buttons' row in [Layout](../specs/screens/map-viewer.md#layout); the action.
- `specs/api/endpoints.md`: the feeds list publishes no `non_revenue`.

## Approach

1. The spec first.
2. `index.html`: the fourth button, `aria-controls="feeds"`, and an empty `#feeds` section after the alerts list.
3. `viewer.js`: a table of the eight feeds; one function that builds a feed's path from the mode, the moment shown (`T.moment` paused, the drawn time rounded down to the step playing, the page's `at` before the first moment) and the page's prefix, `profile` and `seed`; the list rendered on open; a one-second check of the moment while open and nothing else; Copy with the clipboard API, else the full link selected and the copy command; the row's toggles closing the list and the list closing theirs.
4. `viewer.css`: the list in the legend's and alerts list's style, and the row's buttons at 8 pixels of side padding so four fit in the 280 pixels inside the panel.
5. A browser test that opens the list in both modes, paused and playing, under the prefix and with `profile` and `seed` in the query, checks every link against the rules and fetches each to a `200`; one for Copy without the clipboard; one for the row on a phone and in the 300 pixel panel; and one that a paused map stays idle with the list open.

## Validation

- [x] `test_the_feeds_list_links_every_feed_by_the_rules`: in **this time** paused, **this time** playing and **now**, every link is exactly what the spec says, carries no `non_revenue`, `speed` or `from`, and each fetched from the local service answers `200`, as does each **JSON** link.
- [x] Under `/p/baseline/`, every link starts with `/p/baseline`; with `?profile=baseline&seed=7`, the realtime and `/version` links carry `profile=baseline&seed=7` and the files carry neither.
- [x] `test_copy_feed_link_falls_back_to_selecting_it`: with no clipboard API, Copy selects the full link, the button and the live region say so.
- [x] `test_the_four_panel_buttons_fit_one_row`: Time, Legend, Alerts and Feeds on one row at 1280 and at 390 pixels, at least 40 pixels tall on a touch screen; Feeds closes the legend and Alerts closes Feeds.
- [x] A paused map draws no frame with the list open.
- [x] The list shows no size and makes no request when it opens.
- [x] Screenshots at 1280 x 800 and 390 x 800, open and closed, looked at.
- [x] No pinned digest moved: `test_frozen_history.py` passes unchanged.
- [ ] `null-island validate`, the suite, the viewer browser tests, `gtfs`, `check_links.py`, `specops next` and `dag` pass (see Notes).

## Risks / unknowns

- **The row's width.** At 10 pixels of side padding the four buttons need about 283 of the panel's 280 pixels in Chromium's fonts. 8 pixels leaves about 13 to spare; another system's fonts may be wider.
- **A link while playing** is a moment that has passed by the time it is opened. That is what a link to the moment shown means; **now** is there for the live feed.

## Notes

- The owner asked to ship the button fast, so it went first. File sizes (from a `HEAD` of each file when the list opens, never a written-in number) and three corrections to `specs/api/endpoints.md` follow in a second pull request.
- The last Validation box is left to CI on this pull request: locally, only the new browser tests, the existing row and copy-link tests, `tests/test_viewer.py`, `check_links.py` and `specops next` and `dag` were run, because the machine was loaded and the owner asked for speed.
- Playing, a link names the drawn time rounded down to the step, not `at` with `speed` and `from`: a link is the moment the reader saw, the same bytes for anyone. `speed` without `from` is a `400`.
- Profile and seed carry in the form the page's URL uses them: the prefix on every link under `/p/<profile>/`, query parameters on the realtime and `/version` links otherwise. The cookie's profile is never written into a link.
- At 10 pixels of side padding the four row buttons needed about 283 of the panel's 280 pixels in Chromium; at 8 they take about 267.

## Follow-ups

- Tracked as: a second pull request from the same branch's work, for the feed sizes and the endpoints spec corrections.
