---
status: done
depends: [map-viewer]
specs:
  - specs/screens/map-viewer.md
pr: 26
---

# Plan: trains run all the way into the terminal

## Scope

A bug fix. In the map viewer at 60 times, a train coming in to Origin Terminal from Farebox Lane left the line about halfway between the two and reappeared on the platform. Make every vehicle that finishes a trip run along that trip's shape all the way to the last stop before it is drawn on its next trip.

Out: any change to the feeds. The feed was checked and is right.

## Implements

- `specs/screens/map-viewer.md`: a vehicle that finishes a trip runs all the way in; a vehicle whose new trip starts anywhere else is drawn there at once; a vehicle that leaves the feed is removed where the feed last put it.

## Approach

1. Reproduce at both levels. The feed, stepped every 5 seconds over the last stretch of every trip from 06:00 to 11:00 on a weekday under `realistic` and `baseline`, in every mode: each vehicle stays on its trip until its actual arrival, moves forward only, and at its arrival is on its next trip at the same point. The viewer, sampled in headless Chromium at 60 times: at each trip change the train was last drawn 200 to 840 m short of the terminal, then drawn at the terminal on its next trip.
2. In `Fleet.ingest`, when a vehicle's trip changed and its new position lies within 1 m of the rest of the old trip's shape, move it along the old shape to that point over the interval, and switch it to the new trip's shape at the next update.
3. Tests at both levels.

## Validation

- [x] A feed test: for every trip of a weekday under `baseline` and `realistic`, sampled at each update step from its last intermediate departure to its arrival, the vehicle is in the feed on that trip, its distance along the shape never decreases, and at its arrival it stands at the terminal on its next trip or is out of the feed.
- [x] A viewer test at 60 times: a Headway Line train coming in from Farebox Lane is drawn within 1 m of the line at every sample, never leaves the drawing while it is in the feed, and reaches Origin Terminal, where it is held.
- [x] A viewer test that replays the same arrival a simulated minute per update: the train reaches the end of its inbound shape, within 1 m, before it is drawn on its outbound trip. It fails on the old viewer.
- [x] In 40 seconds at 60 times from 07:30, all 98 trip changes in every mode took the new path, none was drawn at once, and the motion check found nothing off its shape, ahead of the latest update or behind the previous one.
- [x] `pytest`, `null-island validate`, the links check and `specops next` pass. No feed bytes changed: the frozen-history and CI baseline digests are untouched.

## Notes

- Every trip change in the seed service happens in place: across all 3,526 consecutive trip pairs of every block, the next trip's first stop is within 3 cm of the previous trip's last stop. So the 1 m join always holds today; the fallback to drawing at once is for a schedule where it does not.
- Both directions skipped the last interval of a trip. It showed inbound because Origin Terminal is downtown: 24 provisional buildings up to 44 m stand within 250 m of it, and vehicles are drawn below the buildings, so a train put on the platform at once was lost among them. At Headway Heights there are none, and the same jump read as a train arriving early.
- A vehicle that leaves the feed at the end of its block still vanishes where the feed last put it, which at 60 times can be short of the terminal. The feed never reports it at the terminal, and the viewer does not draw where the feed has not been.

## Follow-ups

None.
