---
status: in-progress
depends: [viewer-time-controls, viewer-feeds-one-moment]
specs:
  - specs/screens/map-viewer.md
---

# Plan: land on the map at 60 times, with a note that offers the real time

## Scope

The owner, 2026-12-17: "let's have the site default to 60x time when you land", and "maybe show a toast when things fire up saying 'Starting from X:30pm island time @ 60x' and maybe with a 'switch to real time' button and it all fades out after a few seconds or is dismissable".

In: the page's landing speed, the **Now** button's speed, the landing note, their browser tests.

Out: any feed, any service default, the speeds the time form offers, the motion and polling rules, any pinned digest. The landing speed is the page's; `/gtfs-rt/` with no time parameters still answers the real time.

## Implements

- `specs/screens/map-viewer.md`:
  - [Route](../specs/screens/map-viewer.md#route): a page with neither `at` nor `speed` reads the feeds as `speed=60&from=<load time>`.
  - [Landing](../specs/screens/map-viewer.md#landing): the landing speed, what an address with `speed` or `at` keeps doing, reduced motion at 1 time, no saved speed, the clock past the real time and past midnight, the request rate.
  - [The landing note](../specs/screens/map-viewer.md#the-landing-note): when it shows, its words, its two actions, its 8 seconds, its accessibility and place.
  - [Clock](../specs/screens/map-viewer.md#clock): island time is UTC.
  - [Actions](../specs/screens/map-viewer.md#actions): **Now** at the form's speed.
  - [The address bar](../specs/screens/map-viewer.md#the-address-bar): a plain landing stays `/`; pausing it writes `resume=60`.

## Approach

1. The spec.
2. `viewer.js`: `LANDING` (neither `at` nor `speed` in the address) and the landing speed, 60, or 1 under `prefers-reduced-motion: reduce`. `SPEED` takes it, and the feed query adds `speed` and `from` for it, so the clock, the cadence, the steps, the status line, the time form and the pause address all follow from the code that already serves `?speed=60`. **Now** writes `speed=<n>` unless the form's speed is the landing speed.
3. The landing note: markup in `index.html`, style in `viewer.css`, shown from the check that clears the loading line, one timer that stops while hovered or focused, Escape and a close button, **Switch to real time** loading `?speed=1`.
4. Browser tests: a plain landing plays at 60 times, reads the feeds with `speed=60` and a `from`, keeps its address, shows `60x` in the time form and holds the motion check; each speed in the address is honoured; reduced motion lands at 1 time with no note; pausing writes `resume=60` and Copy link reopens the frame; Now at 1x and at the landing speed; the note's words, its absence on other addresses, its button, its close button, Escape, its timeout and its place clear of the panel, the zoom buttons and the fixed note at both sizes.

## Validation

- [ ] A plain landing plays at 60 times from the real time it loaded, with `60x` in the status line and the time form, and the address stays `/`.
- [ ] `?speed=0`, `?speed=1`, `?speed=10`, `?at=…` and `?at=…&speed=60` do what they did before.
- [ ] With reduced motion the landing plays at 1 time with no time parameters and no note.
- [ ] Pausing a landing writes `?at=<moment>&resume=60`, and opening that address shows the same frame and resumes at 60 times.
- [ ] The motion check reports nothing ahead, behind, too fast or off path from a cold landing.
- [ ] The landing note shows with the drawn time and `@ 60x`, closes by its button, its close button, Escape and its timeout, and covers neither the clock, the alerts badge, the zoom buttons nor the fixed note at 1280 by 800 and 390 by 800.
- [ ] The whole browser check passes locally and in CI.
- [ ] No pinned digest moved.
