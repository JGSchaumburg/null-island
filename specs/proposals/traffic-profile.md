# Proposal: a traffic profile for buses

Status: accepted by the owner on 2026-12-13, with the words "all of that sounds good, let's implement it". Every recommendation of its six decisions stands. Its rules now live in the specs:

| Part of the proposal | Where it lives now |
|---|---|
| Purpose, the owner's words and the scope ruling | [traffic.md](../behaviors/traffic.md#rule) |
| The test it enables | [traffic.md, the test it enables](../behaviors/traffic.md#the-test-it-enables) |
| The street model: what the map holds, counts, segments, intersections, ids, matching a bus shape | [streets.md](../world/streets.md) |
| The ring overlap removed (decision 6) | [streets.md, the streets today](../world/streets.md#the-streets-today) and [base-map.md](../world/base-map.md#the-seed) |
| The typical day, `street-speeds` and `signals` | [traffic.md, the typical day](../behaviors/traffic.md#the-typical-day) |
| The factor inputs, `slowdowns` and `waits` | [traffic.md](../behaviors/traffic.md#the-factor-inputs-slowdowns-and-waits) and [disruption.md](../behaviors/disruption.md#kinds) |
| Validation rules | [validation.md, streets](../world/validation.md#streets) and [disruptions](../world/validation.md#disruptions). The proposal's D9 and D10 are D17 and D18, because D9 to D15 went to detours and temporary stops. D16 is new: a detour path runs within 2 m of a road. |
| The motion model, composition and draws | [traffic.md, the motion model](../behaviors/traffic.md#the-motion-model) |
| Which times are the truth (decision 1) | [traffic.md](../behaviors/traffic.md#which-times-are-the-truth) and [gtfs-schedule.md](../feeds/gtfs-schedule.md#bus-running-times-from-the-typical-day) |
| What each feed shows | [gtfs-realtime.md, buses on streets](../feeds/gtfs-realtime.md#buses-on-streets) |
| Ground truth and scoring | [endpoints.md, ground truth](../api/endpoints.md#ground-truth) and [traffic.md](../behaviors/traffic.md#ground-truth) |
| The cost and the plans | [traffic.md, what is built](../behaviors/traffic.md#what-is-built) and the `street-model` and `traffic-*` plans in [plans/](../../plans/README.md) |
| What is left out | [traffic.md, what is left out](../behaviors/traffic.md#what-is-left-out) |
| The six decisions, decided | [traffic.md, decisions](../behaviors/traffic.md#decisions) |

The full text as the owner read it is in the history of this file.
