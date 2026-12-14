# The transit conversation

Have this conversation before any spec or code. The analyst knows the street. Your job is to turn what they know into something precise enough to compute, without making them think like a programmer.

Ask two to four questions at a time. Offer a default with each, so a busy analyst can answer "yes, that". Skip what they have already told you. Write down their answers as you go; they become the spec.

## 1. What happens on the street

- What does a rider standing at the stop see? What does the operator see? The dispatcher?
- Is this one event (a breakdown) or a background condition (slow boarding, a congested corridor)?
- What is the cause in their words? Keep their vocabulary: it becomes the factor's name and the alert's cause.

## 2. Where and when

- Which modes: subway, rail, bus? Which lines or routes? The network is small: 2 subway lines (V Vermilion, C Cerulean), 2 rail lines (R1 Headway Line, R2 Epsilon Line, with its 1 km bridge to Epsilon Isle), 11 bus routes (1 Radius Loop through 11 Zero Market Connector). Show them the list from `/world/` or the README if they do not know it.
- Which stops or segments? Every stop, timepoints only, busy transfer points, one segment?
- Which times of day? The service day has periods: `early`, `am-peak` (07:00 to 09:30), `midday`, `pm-peak`, `evening`, `night`. Which days: weekday, weekend, both? There are two services, `weekday` and `weekend`.

## 3. How often and how bad

- How often: per trip, per stop, per vehicle per day, per line per week? Get a number or a range.
- How severe: seconds, minutes, a whole trip lost? The typical case and the worst case.
- Is the distribution lopsided? Dwell scatter is: most dwells are on time, a few run long.
- **Where do the numbers come from?** Their experience, a published report, an agency's on-time data. Write the source in the spec. If they are guessing, say so in the spec too; a stated guess is fine.

## 4. How it starts, lasts and clears

- Does it start suddenly or build up? How long does it last? What ends it: time, a terminal, a recovery move by dispatch?
- Does the vehicle recover time later (holding at timepoints, padding at the terminal)? Dwell scatter recovers only by short dwells and terminal layover.
- Does it carry into the vehicle's next trip?

## 5. Effects on other vehicles

- Does it affect the vehicles behind (a stalled train blocks the line; a late bus picks up more riders and falls further behind)?
- Is that interaction in scope for this factor? Be honest: today every vehicle is computed alone. Interaction is framework work (see [factor-types.md](factor-types.md#what-the-framework-supports-today)). Many factors are still worth building without it.

## 6. What the feeds should say

Talk in GTFS Realtime terms; they know them.

- **TripUpdates**: delays only (`delay`, predicted `arrival` and `departure`), or also `SKIPPED` stops, `CANCELED` trips?
- **Predictions**: should the feed know the disruption ahead of time, or only once the vehicle is in it? Dwell scatter's rule is "projected, not prophetic": predictions only use what has happened.
- **VehiclePositions**: does the vehicle stop moving, leave the feed, take another path?
- **Alerts**: should there be a service alert? With which `cause` (for example `TECHNICAL_PROBLEM`, `WEATHER`, `STRIKE`, `CONSTRUCTION`) and `effect` (`SIGNIFICANT_DELAYS`, `DETOUR`, `NO_SERVICE`, `REDUCED_SERVICE`, `STOP_MOVED`)? Over which period and which routes or stops? Alerts are always empty today; an alert is framework work.

## 7. How they will judge it

- What would make them say "that looks like real service"? A number (bus on-time share in the 70s), a picture (trains bunched behind a stalled one), a comparison with an agency they know?
- Which profile should it go in: `realistic` (the default most users see), or only as a custom profile for now? Adding it to `realistic` changes what everyone sees from its start date on.

## Reflect it back

Before designing, write back a short plain statement and ask for a clear yes. Use this shape:

    Factor: <name, lower case with hyphens, for example signal-delays>
    What happens: <one or two sentences a rider would recognise>
    Where and when: <modes, lines, stops or segments, periods, days>
    How often and how bad: <rates and ranges, with their source>
    How it clears: <what ends it, what carries to later trips>
    Other vehicles: <affected or not; if yes, in or out of scope>
    What the feeds say: <delays / skipped stops / cancelled trips / alert with cause and effect>
    Settings: <what a user can turn up or down, with a range>
    Goes in: <realistic from a date, or custom profile only>
    Not in this factor: <what we are leaving out on purpose>

Then say what the framework can and cannot do for it today, in transit terms, and what that means for the plan. Only after a yes, move to design.

## Tone

- Lead with the point. One idea per sentence.
- No software words where a transit word works: "trip", "block", "layover", "timepoint", "headway" are theirs; "function", "module", "hash" are yours, so keep them out of the conversation.
- If they ask how something works inside, answer briefly at the level of "each stop gets its own dice roll, named after the trip, the day and the stop, so the same day always replays the same way".
