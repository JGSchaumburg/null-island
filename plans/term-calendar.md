---
status: planned
depends: [university]
specs:
  - specs/world/service.md
  - specs/world/validation.md
  - specs/feeds/gtfs-schedule.md
---

# Plan: a term calendar beside the service calendar

## Scope

In: a dated `terms` sheet under `world/service/terms`, beside `services`. Each record is one term of the University of Origin and Destination: an id such as `2027-spring`, the `university` it belongs to (a world id), the dates teaching starts and ends, the exam weeks, and the break that follows. The schedule turns terms into service that runs only in term, so the campus shuttle and any extra trips run in term and not in a break.

Out: the shuttle itself ([campus-shuttle](campus-shuttle.md)), any change to the existing weekday and weekend services, holidays (open question 2 of the service spec).

## Implements

- `specs/world/service.md`: the `terms` sheet, its fields, and how a term becomes service.
- `specs/world/validation.md`: rules S6 and S7 below.
- `specs/feeds/gtfs-schedule.md`: term-time service in `calendar.txt` and `calendar_dates.txt`.

## Approach

1. Choose between two ways for a term to become service, and record the choice in the spec:
   - **A term-time service.** A `weekday-term` service in `calendar.txt` running Monday to Friday from the first term's start to the last term's end, with a `calendar_dates.txt` removal (`exception_type` 2) for each break day. Trips that run only in term use it. Simple for consumers, and one service id.
   - **Exceptions on the weekday service.** Term-only trips get their own service with no weekdays in `calendar.txt` and an addition (`exception_type` 1) for each teaching and exam day. More rows, but no service covers a break at all.
   The default is a term-time service: fewer rows and easier to read.
2. The `terms` sheet config in `.gitsheets/`, read by `world.py`, with a schema that has `additionalProperties = false`.
3. The schedule emits the term-time service and its exceptions, and `feed_info` dates still cover every service.

## Validation

- [ ] S6: every term names an existing university site, its dates are real, teaching starts before exams, exams end before the break, and the break ends before the next term starts. It fires on a world broken that way.
- [ ] S7: every term lies within the service calendar's range.
- [ ] The schedule zip gains the term-time service and its exceptions only when a trip uses it. With no trip on it, the zip is unchanged except `feed_version`.
- [ ] The GTFS validator passes with `calendar_dates.txt` present.
- [ ] Every realtime pin holds, or the pull request names each pin it moves under the world-building phase.

## Risks / unknowns

- **Past moments.** A term that starts before the merge day changes the past for any trip on it. Terms start no earlier than the day their pull request merges, as disruption records do.
- **Calendar range.** The service calendar's range is fixed (open question 1 of the service spec). Terms beyond it are cut at its end.
