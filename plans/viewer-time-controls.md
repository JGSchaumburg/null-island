---
status: done
depends: [smooth-motion-under-jitter]
specs:
  - specs/screens/map-viewer.md
pr: 32
---

# Plan: step, pause and copy-link controls for the viewer's clock

## Scope

The project owner asked for a left, a pause and resume, and a right button in the time controls, the left and right moving back and forward in time one frame at a time, scaled to the speed, and a button to copy a link to the moment shown while paused. Add them to the map viewer as an always visible time bar, with keys, and keep the address bar in step with the frame.

Out: any change to the feeds, the service or pinned digests. The viewer reads fixed moments the way it already does.

## Implements

- `specs/screens/map-viewer.md`: the `resume` parameter; `feed_info.txt` for the calendar range; [Time controls](../specs/screens/map-viewer.md#time-controls): pause and resume, steps and their size, the address bar, copy link, keyboard and layout; the status line while paused; the time form's speed while paused.

## Approach

1. The spec first.
2. In `Fleet`, make the speed a property instead of the page constant, so one page can pause and play. Add `freeze` (stop the drawn time), `place` (show a fixed moment, sliding each vehicle there in 250 ms of real time by the step rules) and `play` (run the drawn time again from where it stands).
3. A small controller in the page: pause, resume, step and copy; one request per step with an `AbortController` and a sequence number; a polling loop that stops when paused; `history.replaceState` for the address.
4. The bar in the panel, its icons, its styles at 390 px, the key handler and the hint.
5. Browser tests for each behaviour, then the committed screenshots.

## Validation

- [x] Pause freezes the clock and every drawn position across two seconds.
- [x] Resume plays on from the paused moment: no vehicle jumps, and `Fleet.check` finds nothing behind, ahead or over the bound.
- [x] Step forward then step back returns every vehicle to the same position and the clock to the same moment.
- [x] The step size is 5 s at 1 time, 10 s at 10, 1 min at 60, and 5 s on a page loaded paused.
- [x] After pause and after each step the address bar equals the copied link, and opening it in a fresh page draws the same clock and positions.
- [x] Copy link is disabled while playing and enabled when paused; the fallback field works when the clipboard is missing.
- [x] Space, comma and full stop work; arrows step only on the bar.
- [x] At 390 by 844 the bar fits on one row, its buttons are at least 40 px tall and the legend toggle stays in view.
- [x] Every existing viewer test passes, among them the four uneven-timing tests. `pytest`, `null-island validate`, the links check and `specops next` pass. No feed bytes change.

## Notes

- The paused moment is the drawn time rounded down to the feed's 5 s step, not the drawn time itself. Between updates the drawn positions are the viewer's own slide; no link can bring them back, and the feed answers every second of a step the same. So Pause settles each vehicle onto the feed's position at that moment in the step's 250 ms slide.
- The resume speed lives in the URL as `resume` while paused, so a reload or a shared link resumes at the same speed. Without it, 1, which makes a page loaded paused step 5 s.
- Comma and full stop step, as in video players. The arrows belong to the map, which pans with them, except when the focus is on the bar.
- `Fleet` now holds its speed, so one page can pause and play. The four uneven-timing tests still drive a fresh `Fleet` at the page's speed.

## Follow-ups

None.
