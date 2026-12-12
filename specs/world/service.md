# World: service definition

## Rule

`world/service.yaml` says when and how often each line runs. Together with the transit network it fully determines the schedule: every trip, every stop time and every vehicle block follows from these two files by the rules below, with no hand-written trips.

## Applies To

The GTFS Schedule build, the realtime service, and anyone predicting a departure by hand.

## Details

### Why YAML

The service definition is nested: lines, then service days, then periods. YAML shows that nesting with indentation and allows comments next to the numbers they explain. TOML handles flat tables well but becomes hard to read at three levels of nesting. The file uses a plain subset of YAML: no anchors, aliases, tags or multi-document streams, and every time is a quoted string so no parser reads it as a number.

### Shape

```yaml
version: 1
calendar:
  start_date: "2026-01-01"
  end_date: "2099-12-31"
service_days:
  weekday: [monday, tuesday, wednesday, thursday, friday]
  saturday: [saturday]
  sunday: [sunday]
periods:
  early:   ["05:00:00", "07:00:00"]
  am_peak: ["07:00:00", "09:30:00"]
  midday:  ["09:30:00", "15:30:00"]
  pm_peak: ["15:30:00", "18:30:00"]
  evening: ["18:30:00", "22:00:00"]
  night:   ["22:00:00", "25:00:00"]
defaults:
  subway: {speed_kmh: 32, dwell_s: 30, layover_s: 240, pull_out_s: 300}
  rail:   {speed_kmh: 50, dwell_s: 45, layover_s: 300, pull_out_s: 300}
  bus:    {speed_kmh: 20, dwell_s: 20, layover_s: 180, pull_out_s: 300}
lines:
  line/subway-v:
    headways:
      weekday:  {early: 10, am_peak: 4, midday: 6, pm_peak: 4, evening: 8, night: 12}
      saturday: {early: 12, am_peak: 8, midday: 8, pm_peak: 8, evening: 10, night: 12}
      sunday:   {am_peak: 10, midday: 10, pm_peak: 10, evening: 12}
```

The numbers above show the form. The values in the committed file are set by the plan that creates it and changed by pull request.

### Fields

| Field | Meaning |
|---|---|
| `version` | Schema version of this file. Starts at 1. |
| `calendar.start_date`, `calendar.end_date` | First and last service date, `YYYY-MM-DD`. |
| `service_days` | Service ids and the weekdays each runs. A date has exactly one service id. Service ids are lowercase words. |
| `periods` | Named time ranges, `[start, end)`, as `HH:MM:SS` from midnight of the service date. Ends may pass `24:00:00` for service after midnight, as in GTFS. Periods do not overlap. |
| `defaults` | Per mode: `speed_kmh` running speed between stops, `dwell_s` time stopped at each intermediate stop, `layover_s` minimum time at a terminal before the next trip, `pull_out_s` how long a vehicle is shown at its first stop before its first trip. |
| `lines.<line id>` | One entry per line in the network. It may override any default and must give `headways`. |
| `lines.<line id>.headways.<service id>.<period>` | Minutes between departures. A period not listed has no service on that line. |
| `lines.<line id>.run_times` | Optional. Seconds of running time for named segments, keyed `"<from stop id> > <to stop id>"` in direction 0. Overrides the speed rule for that segment in both directions. |

Every line in the network has an entry, and every entry names a line in the network.

### Trips

For each line, service id, direction and listed period:

- Departures from the first stop are at the period start plus whole multiples of the headway, while before the period end.
- A loop has one direction (0). Other lines have directions 0 and 1, and both use the same departure times from their own first stop.

### Stop times

For a trip, walking its stops in order:

- Segment distance is the distance along the line geometry between the two stops, by [the distance rule](format.md#the-distance-rule).
- Segment running time is the `run_times` override if given, else the segment distance divided by the speed, in seconds, rounded to the nearest whole second (halves round up).
- Arrival at the first stop equals the departure. At each intermediate stop, departure is arrival plus `dwell_s`. At the last stop, departure equals arrival.
- Times are whole seconds and add up exactly: there is no rounding drift because each segment is rounded once and then summed.

### Vehicle blocks

Vehicles are assigned to trips by one fixed rule, per line and service id:

1. Take all trips in order of first departure, ties broken by direction.
2. For each trip, look for a vehicle that has finished a trip at this trip's first stop and has waited at least `layover_s`. If several qualify, take the one that arrived first. If none does, start a new block.
3. Number blocks in the order they are created, from 1.

A block id is `<line id>/<service id>/<n>`, for example `line/bus-7/weekday/3`. Blocks do not cross service dates.

## Principles

**Inherited**
- [Legible over realistic](../principles.md#legible-over-realistic): headways by period and one speed per mode make every departure predictable by hand.
- [One source of truth](../principles.md#one-source-of-truth): no trip list is ever written by hand; trips follow from this file.
- [Perfect first](../principles.md#perfect-first): the schedule is the baseline; nothing here adds variation.

## Open questions

1. The calendar range. A fixed range far into the future keeps the feed a pure function of the repo; a rolling window would look more like a real agency but makes the feed depend on the build date.
2. Whether holidays (service exceptions on named dates) belong in the baseline.
3. Whether speed should vary by segment type (downtown versus suburb) through a rule, rather than through `run_times` overrides.
4. Whether period boundaries should be smoothed so the gap at a change of headway is never shorter than the shorter headway.
