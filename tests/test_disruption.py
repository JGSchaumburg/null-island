"""The disruption framework (specs/behaviors/disruption.md): records, windows, composition, running-time
delays and service alerts, with the committed records of realistic and records written in tests.
"""
import calendar
import datetime

import pytest
from google.transit import gtfs_realtime_pb2 as rt

from conftest import REPO
from null_island import (disruptions, dwell_scatter, keyed_random, profiles, realtime, running_time, schedule,
                         service, world)
from test_realtime import decode, ts

IN_TRANSIT_TO = rt.VehiclePosition.IN_TRANSIT_TO
MONDAY = datetime.date(2026, 12, 14).toordinal()        # the first service date of the committed records
SLOW, CONGESTION, ALERT = "r1-slow-zone", "bus-7-west-congestion", "r1-slow-zone-alert"
SHORTAGE, CLOSURE = "bus-3-operator-shortage", "r2-bridgehead-closure"     # from 2026-12-15 (test_cancellations.py)
DETOUR = "bus-7-east-4th-closure"                                         # from 2026-12-16 (test_detours.py)
TEMP_DETOUR = "bus-7-west-4th-closure"                                    # from 2027-01-04 (test_detours.py)
PEAKS = ["2026-12-14T07:30:00", "2026-12-14T08:00:00", "2026-12-14T08:47:35", "2026-12-14T16:00:00",
         "2026-12-14T17:12:10", "2026-12-14T18:00:00"]


@pytest.fixture(scope="module")
def model():
    return realtime.Model(schedule.build(world.load(REPO)))


def parse(model, text):
    return profiles.parse(text, model.factors)


def feeds(model, profile, moments, seed=None, names=("vehicle-positions", "trip-updates", "alerts")):
    if isinstance(profile, str):
        profile = parse(model, profile)
    return {(iso, n): realtime.feed(model, n, ts(iso), profile, seed) for iso in moments for n in names}


def runs_of(model, profile, route_id, date=MONDAY, seed=0, service_id="weekday"):
    p = model.perturbation(parse(model, profile), seed)
    on = (p, p.active(date)) if p is not None and p.active(date) else None
    return [r for b in model.blocks[service_id] if b.trips[0].route_id == route_id
            for r in model.runs(b, date, on)]


# -- the draw


VECTORS = [
    (0, SLOW, "line/rail-r1/weekday/0/073000", "20261214", 3, 60, 120, 0.17210493118001413, 70),
    (1, SLOW, "line/rail-r1/weekday/0/073000", "20261214", 3, 60, 120, 0.9873414270869801, 120),
    (0, CONGESTION, "route/bus-7/weekday/0/160000", "20261214", 3, 10, 40, 0.980620934912125, 40),
]


@pytest.mark.parametrize("row", VECTORS)
def test_vectors(row):
    seed, rid, trip, date, seq, low, high, u0, secs = row
    u = keyed_random.uniform(seed, rid, trip, date, seq)
    assert u == u0
    assert running_time.seconds(u, low, high) == secs


def test_the_draw_covers_its_range_and_no_more():
    assert running_time.seconds(0.0, 10, 40) == 10
    assert running_time.seconds(0.9999999999999999, 10, 40) == 40
    assert {running_time.seconds(k / 1000, 0, 3) for k in range(1000)} == {0, 1, 2, 3}


def test_the_records_are_what_the_spec_says(model):
    d = model.disruptions
    slow = d.delays[SLOW]
    assert (slow.start, slow.end, slow.low, slow.high) == ("2026-12-14", "2027-02-01", 60, 120)
    assert slow.routes == {"line/rail-r1"} and slow.services == {"weekday"}
    assert slow.periods == ((7 * 3600, 9 * 3600 + 1800), (15 * 3600 + 1800, 18 * 3600 + 1800))
    bus = d.delays[CONGESTION]
    assert (bus.start, bus.end, bus.low, bus.high, bus.periods) == ("2026-12-14", None, 10, 40,
                                                                     ((15 * 3600 + 1800, 18 * 3600 + 1800),))
    assert d.alerts[ALERT].attach == SLOW
    assert d.factor_names() == [SHORTAGE, DETOUR, TEMP_DETOUR, CONGESTION, SLOW, CLOSURE]


# -- which trips and segments a record touches


def test_the_stretch_in_both_directions(model):
    impl = model.disruptions.impls[SLOW]
    x0 = model.trip_times["line/rail-r1/weekday/0/073000"]
    x1 = model.trip_times["line/rail-r1/weekday/1/073000"]
    places0 = [st.stop.place for st in x0.trip.stop_times]
    places1 = [st.stop.place for st in x1.trip.stop_times]
    (k0,), (k1,) = impl.segments(x0), impl.segments(x1)
    assert {places0[k0], places0[k0 + 1]} == {"station/transfer-hill", "station/peak-hour"}
    assert {places1[k1], places1[k1 + 1]} == {"station/transfer-hill", "station/peak-hour"}
    assert impl.segments(model.trip_times["line/rail-r1/weekday/0/120000"]) == ()       # midday
    assert impl.segments(model.trip_times["line/rail-r2/weekday/0/073000"]) == ()       # another line
    assert impl.bound(x0) == 120


def test_a_period_edge_splits_a_trip(model):
    # A trip that runs across the edge of the pm peak gets the delay on the stretch's segments that depart
    # inside it, by the scheduled times, and not on the others.
    impl = model.disruptions.impls[CONGESTION]
    start, end = 15 * 3600 + 1800, 18 * 3600 + 1800
    mixed = 0
    for x in model.times["weekday"]:
        if x.trip.route_id != "route/bus-7":
            continue
        stretch = [k for k, on in enumerate(impl._stretch(x)) if on]
        segs = impl.segments(x)
        assert segs == tuple(k for k in stretch if start <= x.dep[k] < end)
        mixed += 0 < len(segs) < len(stretch)
    assert mixed > 0


def test_running_extra_is_zero_outside_the_stretch(model):
    x = model.trip_times["line/rail-r1/weekday/0/073000"]
    impl = model.disruptions.impls[SLOW]
    got = impl.running(x, "20261214", 0)
    (k,) = impl.segments(x)
    assert got[k] == 70 and sum(got) == 70


# -- windows


def test_the_window_by_service_date(model):
    p = model.perturbation(profiles.REALISTIC, 0)
    names = lambda date: {p.parts[k][0].factor for k in p.active(datetime.date.fromisoformat(date).toordinal())}
    assert names("2026-12-12") == set()
    assert names("2026-12-13") == {"dwell-scatter"}
    assert names("2026-12-14") == {"dwell-scatter", SLOW, CONGESTION}
    assert names("2026-12-15") == {"dwell-scatter", SLOW, CONGESTION, SHORTAGE, CLOSURE}
    assert names("2026-12-16") == {"dwell-scatter", SLOW, CONGESTION, SHORTAGE, CLOSURE, DETOUR}
    assert names("2026-12-18") == {"dwell-scatter", SLOW, CONGESTION, SHORTAGE, CLOSURE, DETOUR}
    assert names("2026-12-19") == {"dwell-scatter", SLOW, CONGESTION, SHORTAGE, DETOUR}
    assert names("2026-12-22") == {"dwell-scatter", SLOW, CONGESTION, SHORTAGE, DETOUR}
    assert names("2026-12-23") == {"dwell-scatter", SLOW, CONGESTION, SHORTAGE}
    assert names("2027-01-03") == {"dwell-scatter", SLOW, CONGESTION, SHORTAGE}
    assert names("2027-01-04") == {"dwell-scatter", SLOW, CONGESTION, SHORTAGE, TEMP_DETOUR}
    assert names("2027-01-08") == {"dwell-scatter", SLOW, CONGESTION, SHORTAGE, TEMP_DETOUR}
    assert names("2027-01-09") == {"dwell-scatter", SLOW, CONGESTION, SHORTAGE}
    assert names("2027-01-31") == {"dwell-scatter", SLOW, CONGESTION, SHORTAGE}
    assert names("2027-02-01") == {"dwell-scatter", CONGESTION, SHORTAGE}
    assert names("2030-06-03") == {"dwell-scatter", CONGESTION, SHORTAGE}


EDGES = {
    # moment: what realistic is then, as a custom profile
    "2026-12-11T17:00:00": "baseline",                                  # before every start
    "2026-12-13T23:30:00": "dwell-scatter",                             # service date 2026-12-13, the day before
    "2026-12-14T00:30:00": "dwell-scatter",                             # after midnight, still 2026-12-13's trips
    "2026-12-14T08:00:00": f"{CONGESTION},dwell-scatter,{SLOW}",        # at the start
    "2026-12-14T12:00:00": f"{CONGESTION},dwell-scatter,{SLOW}",        # the day before the cancellations
    "2026-12-15T12:00:00": f"{SHORTAGE},{CONGESTION},dwell-scatter,{SLOW},{CLOSURE}",
    "2027-01-29T17:00:00": f"{SHORTAGE},{CONGESTION},dwell-scatter,{SLOW}",   # the last weekday before the end
    "2027-02-01T08:00:00": f"{SHORTAGE},{CONGESTION},dwell-scatter",          # at the end: the slow zone is off
    "2027-02-02T17:00:00": f"{SHORTAGE},{CONGESTION},dwell-scatter",          # after it
}


@pytest.mark.parametrize("iso", sorted(EDGES))
def test_window_edges(model, iso):
    names = ("vehicle-positions", "trip-updates")
    assert feeds(model, "realistic", [iso], names=names) == feeds(model, EDGES[iso], [iso], names=names)


def test_the_slow_zone_shows_only_inside_its_window(model):
    def rail_delay(iso, profile=SLOW):
        tu = decode(realtime.feed(model, "trip-updates", ts(iso), parse(model, profile)))
        return max([e.trip_update.delay for e in tu.entity if e.trip_update.trip.route_id == "line/rail-r1"] + [0])
    assert rail_delay("2026-12-11T08:00:00") == 0          # before the start
    assert rail_delay("2026-12-14T08:00:00") > 0           # the first peak
    assert rail_delay("2026-12-14T12:00:00") == 0          # midday: no period, and the peak's lateness is gone
    assert rail_delay("2026-12-19T08:00:00") == 0          # Saturday: not a weekday
    assert rail_delay("2027-01-29T17:00:00") > 0           # the last peak
    assert rail_delay("2027-02-01T08:00:00") == 0          # the end


def test_no_start_means_the_added_date(w):
    path = "world/disruptions/delays/r1-slow-zone.toml"
    w.edit_record(path, lambda r: r.pop("start"))
    m = realtime.Model(schedule.build(world.load(w.root)))
    assert m.disruptions.delays[SLOW].start == "2026-12-13"


def test_baseline_has_no_parts_and_stays_on_schedule(model):
    assert model.perturbation(profiles.BASELINE, 0) is None
    for iso in PEAKS:
        tu = decode(realtime.feed(model, "trip-updates", ts(iso), profiles.BASELINE))
        assert all(e.trip_update.delay == 0 for e in tu.entity)
        assert all(u.arrival.delay == 0 and u.departure.delay == 0 for e in tu.entity for u in e.trip_update.stop_time_update)
        assert not decode(realtime.feed(model, "alerts", ts(iso), profiles.BASELINE)).entity


# -- the timeline


def test_lateness_grows_on_the_stretch_and_carries_down_the_trip(model):
    for r in runs_of(model, SLOW, "line/rail-r1"):
        impl = model.disruptions.impls[SLOW]
        segs = impl.segments(r.x)
        if not segs:
            continue
        (k,) = segs
        e = impl.running(r.x, "20261214", 0)[k]
        assert 60 <= e <= 120
        # Before the stretch, only what was carried in. After it, that plus e, to the end of the trip.
        assert all(late == r.late[0] for late in r.late[:k + 1])
        assert all(late == r.late[0] + e for late in r.late[k + 1:])
        assert r.arr[k + 1] - r.x.arr[k + 1] == r.late[k] + e


def test_lateness_recovers_at_the_layover(model):
    seen = 0
    for b in model.blocks["weekday"]:
        if b.trips[0].route_id != "line/rail-r1":
            continue
        p = model.perturbation(parse(model, SLOW), 0)
        prev = None
        for r in model.runs(b, MONDAY, (p, p.active(MONDAY))):
            if prev is not None:
                gap = r.x.dep[0] - prev.x.arr[-1]
                assert r.late[0] == max(0, prev.late[-1] - gap)
                seen += prev.late[-1] > 0
            prev = r
    assert seen > 0


def test_composition_with_dwell_scatter_is_the_sum_rule(model):
    both = parse(model, f"dwell-scatter,{SLOW}")
    p = model.perturbation(both, 0)
    on = (p, p.active(MONDAY))
    impl = model.disruptions.impls[SLOW]
    checked = 0
    for b in model.blocks["weekday"]:
        if b.trips[0].route_id != "line/rail-r1":
            continue
        carry = 0
        prev = None
        for r in model.runs(b, MONDAY, on):
            x = r.x
            n = len(x.arr)
            if prev is not None:
                carry = max(0, prev.late[-1] - (x.dep[0] - prev.x.arr[-1]))
            delta = dwell_scatter.extra(x, "20261214", 0, {})
            e = impl.running(x, "20261214", 0)
            late = [carry]
            for i in range(1, n - 1):
                late.append(max(0, late[-1] + e[i - 1] + max(delta[i], x.arr[i] - x.dep[i])))
            late.append(late[-1] + e[n - 2])
            assert list(r.late) == late
            checked += 1
            prev = r
    assert checked > 50


def test_the_order_of_factors_does_not_matter(model):
    p = model.perturbation(parse(model, f"dwell-scatter,{SLOW},{CONGESTION}"), 0)
    q = model.perturbation(parse(model, f"dwell-scatter,{SLOW},{CONGESTION}"), 0)
    q.parts.reverse()
    for b in model.blocks["weekday"][:40]:
        assert list(model.runs(b, MONDAY, (p, p.active(MONDAY)))) == list(model.runs(b, MONDAY, (q, q.active(MONDAY))))


def test_the_bound_covers_every_trip(model):
    p = model.perturbation(profiles.REALISTIC, 0)
    active = p.active(MONDAY)
    for b in model.blocks["weekday"]:
        for r in model.runs(b, MONDAY, (p, active)):
            assert r.late[-1] - r.late[0] <= p.bound(r.x, active)


# -- determinism


def test_same_inputs_same_bytes(model):
    a = feeds(model, "realistic", PEAKS)
    b = feeds(realtime.Model(schedule.build(world.load(REPO))), "realistic", PEAKS)
    assert a == b


def test_the_seed_and_the_seed_override(model):
    base = feeds(model, SLOW, PEAKS[:2], seed=0)
    assert feeds(model, SLOW, PEAKS[:2], seed=1) != base
    assert feeds(model, f"{SLOW}:seed=0", PEAKS[:2], seed=0) == base
    # Re-rolling the slow zone leaves the congestion's draws alone, and the other way round.
    one = model.perturbation(parse(model, f"{CONGESTION},{SLOW}:seed=9"), 0)
    seeds = {part[0].factor: part[3] for part in one.parts}
    assert seeds == {CONGESTION: 0, SLOW: 9}


def test_a_record_does_not_change_another_records_draws(model):
    x = model.trip_times["route/bus-7/weekday/0/160000"]
    alone = model.perturbation(parse(model, CONGESTION), 0)
    with_slow = model.perturbation(parse(model, f"{CONGESTION},{SLOW}"), 0)
    assert alone.running(x, "20261214", alone.active(MONDAY)) == with_slow.running(x, "20261214", with_slow.active(MONDAY))


# -- the feeds


def test_trip_updates_and_vehicles_agree_on_the_actual_timeline(model):
    for iso in PEAKS:
        t = ts(iso)
        st = model.state(t, profiles.REALISTIC)
        vp = realtime.vehicle_positions(model, st)
        tu = {e.trip_update.trip.trip_id: e.trip_update for e in realtime.trip_updates(model, st).entity}
        midnight = realtime.day_midnight(MONDAY)
        checked = 0
        for e in vp.entity:
            v = e.vehicle
            u = tu[v.trip.trip_id]
            assert u.stop_time_update[0].stop_sequence == v.current_stop_sequence
            if v.current_status == IN_TRANSIT_TO and v.trip.route_id in ("line/rail-r1", "route/bus-7"):
                # The predicted arrival at the next stop is the actual one, and the vehicle covers the rest of
                # the segment in exactly the time left.
                block = next(b for b in model.blocks["weekday"] if b.block_id == v.vehicle.id)
                p = model.perturbation(profiles.REALISTIC, 0)
                run = next(r for r in model.runs(block, MONDAY, (p, p.active(MONDAY)))
                           if r.x.trip.trip_id == v.trip.trip_id)
                k = v.current_stop_sequence - 1
                assert u.stop_time_update[0].arrival.time == midnight + run.arr[k]
                left = (run.x.dist[k] - run.x.dist[k - 1]) * (midnight + run.arr[k] - t) / (run.arr[k] - run.dep[k - 1])
                assert v.position.speed * (midnight + run.arr[k] - t) == pytest.approx(left, abs=0.01)
                checked += 1
        assert checked > 0, iso


def test_real_delays_on_the_affected_routes(model):
    delays = {}
    for iso in PEAKS:
        tu = decode(realtime.feed(model, "trip-updates", ts(iso), profiles.REALISTIC))
        for e in tu.entity:
            delays.setdefault(e.trip_update.trip.route_id, []).append(e.trip_update.delay)
    alone = {}
    for iso in PEAKS:
        tu = decode(realtime.feed(model, "trip-updates", ts(iso), parse(model, "dwell-scatter")))
        for e in tu.entity:
            alone.setdefault(e.trip_update.trip.route_id, []).append(e.trip_update.delay)
    assert max(delays["line/rail-r1"]) >= 60 > max(alone["line/rail-r1"])
    assert sum(delays["route/bus-7"]) > sum(alone["route/bus-7"])
    assert delays["line/rail-r2"] == alone["line/rail-r2"]


def test_predictions_are_monotonic_and_not_in_the_past(model):
    for iso in PEAKS:
        t = ts(iso)
        tu = decode(realtime.feed(model, "trip-updates", t, profiles.REALISTIC))
        for e in tu.entity:
            times = [x for u in e.trip_update.stop_time_update for x in (u.arrival.time, u.departure.time)]
            assert times == sorted(times)
            assert all(u.departure.time >= t for u in e.trip_update.stop_time_update)


# -- alerts


def alert_at(model, iso, profile=profiles.REALISTIC):
    return decode(realtime.feed(model, "alerts", ts(iso), profile)).entity


def test_the_alert(model):
    (e,) = alert_at(model, "2026-12-14T08:00:00")
    a = e.alert
    assert e.id == ALERT
    assert a.cause == rt.Alert.MAINTENANCE and a.effect == rt.Alert.SIGNIFICANT_DELAYS
    assert [(s.route_id, s.stop_id) for s in a.informed_entity] == [
        ("line/rail-r1", ""), ("line/rail-r1", "station/transfer-hill/rail-r1"),
        ("line/rail-r1", "station/peak-hour/rail-r1")]
    assert a.header_text.translation[0].text.startswith("Headway Line: slow zone between Transfer Hill and Peak Hour")
    assert a.header_text.translation[0].language == "en"
    assert "Allow up to 2 extra minutes." in a.description_text.translation[0].text
    monday = ts("2026-12-14T00:00:00")
    periods = [(p.start, p.end) for p in a.active_period]
    # The current am peak first, then every weekday peak within seven days: Monday to Friday, then Monday.
    assert periods[0] == (monday + 7 * 3600, monday + 9 * 3600 + 1800)
    assert periods[1] == (monday + 15 * 3600 + 1800, monday + 18 * 3600 + 1800)
    assert len(periods) == 11 and periods == sorted(periods)
    assert all(start >= monday for start, _ in periods)


def test_alert_edges(model):
    def slow(iso):
        return [e for e in alert_at(model, iso) if e.id == ALERT]
    assert not alert_at(model, "2026-12-13T23:59:55")              # before its start date
    assert slow("2026-12-14T00:00:00")                             # from 00:00 on its start date
    (e,) = slow("2027-01-29T18:29:55")                             # in the last window
    assert len(e.alert.active_period) == 1
    assert not slow("2027-01-29T18:30:00")                         # after the last window
    assert not alert_at(model, "2026-12-14T08:00:00", parse(model, "dwell-scatter"))
    assert alert_at(model, "2026-12-14T08:00:00", parse(model, SLOW))  # it comes with its record


def test_an_attached_alert_cannot_be_named_alone(model):
    with pytest.raises(profiles.UnknownName):
        parse(model, ALERT)


def test_a_standalone_alert(w):
    w.write_record("world/disruptions/alerts/new-years-eve-notice.toml", {
        "added": "2026-12-20", "cause": "HOLIDAY", "description": "Normal service, busy evening.",
        "effect": "OTHER_EFFECT", "end": "2027-01-01", "header": "New Year's Eve", "id": "new-years-eve-notice",
        "name": "New Year's Eve rider notice", "profiles": ["realistic"], "routes": ["subway-c"],
        "start": "2026-12-31", "stops": ["city-hall"]})
    assert w.problems() == []
    m = realtime.Model(schedule.build(world.load(w.root)))
    (e,) = [x for x in alert_at(m, "2026-12-31T12:00:00") if x.id == "new-years-eve-notice"]
    assert [(p.start, p.end) for p in e.alert.active_period] == [(ts("2026-12-31T00:00:00"), ts("2027-01-01T01:00:00"))]
    ents = [(s.route_id, s.stop_id) for s in e.alert.informed_entity]
    assert ents[0] == ("line/subway-c", "")
    assert {sid for _, sid in ents[1:]} == {"station/city-hall/subway-c", "station/city-hall/subway-v"}
    assert not [x for x in alert_at(m, "2026-12-30T12:00:00") if x.id == "new-years-eve-notice"]
    assert "new-years-eve-notice" in m.factors


# -- validation


def delay(**over):
    r = {"added": "2026-12-20", "high_s": 30, "id": "test-delay", "low_s": 10, "name": "A test delay",
         "profiles": ["realistic"], "routes": ["bus-7"]}
    r.update(over)
    return {k: v for k, v in r.items() if v is not None}


BAD = [
    ("D1", "delays", delay(id="realistic")),
    ("D1", "delays", delay(id="dwell-scatter")),
    ("D1", "alerts", {"attach": CONGESTION, "cause": "OTHER_CAUSE", "description": "d", "effect": "OTHER_EFFECT",
                      "header": "h", "id": SLOW}),                          # the slow zone's id, in another sheet
    ("D2", "delays", delay(start="2026-02-30")),
    ("D3", "delays", delay(start="2026-12-19")),
    ("D3", "delays", delay(start="2026-12-21", end="2026-12-21")),
    ("D3", "delays", delay(end="2026-12-20")),
    ("D4", "delays", delay(profiles=["baseline"])),
    ("D4", "delays", delay(profiles=["storm"])),
    ("D4", "delays", delay(profiles=["realistic", "realistic"])),
    ("D5", "delays", delay(routes=["bus-99"])),
    ("D5", "delays", delay(services=["holiday"])),
    ("D5", "delays", delay(periods=["lunch"])),
    ("D6", "delays", delay(between=["bus-0085", "bus-0085"])),
    ("D6", "delays", delay(between=["bus-0083", "bus-0086"])),           # route 7's first and last stop
    ("D6", "delays", delay(between=["bus-0001", "bus-0086"])),           # not on route 7
    ("D6", "delays", delay(direction=1)),                                 # route 7 is a loop
    ("D7", "delays", delay(low_s=40, high_s=30)),
    ("D8", "alerts", {"attach": "nothing", "cause": "OTHER_CAUSE", "description": "d", "effect": "OTHER_EFFECT",
                      "header": "h", "id": "test-alert"}),
    ("D8", "alerts", {"attach": SLOW, "cause": "OTHER_CAUSE", "description": "d", "effect": "OTHER_EFFECT",
                      "header": "h", "id": "test-alert"}),                # a second alert on the slow zone
    ("D8", "alerts", {"attach": CONGESTION, "cause": "OTHER_CAUSE", "description": "d", "effect": "OTHER_EFFECT",
                      "header": "h", "id": "test-alert", "start": "2027-01-01"}),
    ("D8", "alerts", {"cause": "OTHER_CAUSE", "description": "d", "effect": "OTHER_EFFECT", "header": "h",
                      "id": "test-alert", "name": "n", "added": "2026-12-20", "profiles": ["realistic"]}),
    ("R3", "alerts", {"attach": CONGESTION, "cause": "BAD_LUCK", "description": "d", "effect": "OTHER_EFFECT",
                      "header": "h", "id": "test-alert"}),
    ("R3", "delays", delay(high_s=901)),
]


@pytest.mark.parametrize("code, sheet, record", BAD, ids=[f"{c}-{i}" for i, (c, _, _) in enumerate(BAD)])
def test_bad_records(w, code, sheet, record):
    w.write_record(f"world/disruptions/{sheet}/{record['id']}.toml", record)
    assert code in w.codes()


def test_good_records(w):
    w.write_record("world/disruptions/delays/test-delay.toml",
                   delay(between=["bus-0085", "bus-0088"], services=["weekday"], periods=["midday"], start="2026-12-21",
                         end="2027-01-04", low_s=20, high_s=20))
    w.write_record("world/disruptions/alerts/test-alert.toml",
                   {"attach": "test-delay", "cause": "CONSTRUCTION", "description": "d", "effect": "SIGNIFICANT_DELAYS",
                    "header": "h", "id": "test-alert", "url": "https://www.ridesimta.org"})
    assert w.problems() == []
    m = realtime.Model(schedule.build(world.load(w.root)))
    x = m.trip_times["route/bus-7/weekday/0/120000"]
    # A fixed delay makes no draw: 20 s on each of the three segments of the stretch.
    assert m.disruptions.impls["test-delay"].running(x, "20261221", 0).count(20) == 3


# -- the service


def test_version_lists_the_records():
    svc = service.Service(REPO)
    from starlette.testclient import TestClient
    body = TestClient(service.create_app(REPO)).get("/version").json()
    assert body["factors"] == sorted(["dwell-scatter", CONGESTION, SLOW, SHORTAGE, CLOSURE, DETOUR, TEMP_DETOUR])
    entries = body["named_profiles"]["realistic"]["entries"]
    assert entries == [
        {"factor": "dwell-scatter", "settings": {}, "start": "2026-12-13", "end": None},
        {"factor": SHORTAGE, "settings": {}, "start": "2026-12-15", "end": None},
        {"factor": DETOUR, "settings": {}, "start": "2026-12-16", "end": "2026-12-23"},
        {"factor": TEMP_DETOUR, "settings": {}, "start": "2027-01-04", "end": "2027-01-09"},
        {"factor": CONGESTION, "settings": {}, "start": "2026-12-14", "end": None},
        {"factor": SLOW, "settings": {}, "start": "2026-12-14", "end": "2027-02-01"},
        {"factor": CLOSURE, "settings": {}, "start": "2026-12-15", "end": "2026-12-19"}]
    assert body["named_profiles"]["baseline"]["entries"] == []
    assert svc.model.factors.keys() == {"dwell-scatter", CONGESTION, SLOW, SHORTAGE, CLOSURE, DETOUR, TEMP_DETOUR}


def test_a_record_in_a_custom_profile_over_http():
    from starlette.testclient import TestClient
    c = TestClient(service.create_app(REPO))
    r = c.get(f"/p/{SLOW}/gtfs-rt/alerts?at=2026-12-14T08:00:00Z&format=json")
    assert r.status_code == 200 and r.headers["Null-Island-Profile"] == SLOW
    assert r.json()["entity"][0]["id"] == ALERT
    r = c.get(f"/gtfs-rt/alerts?at=2026-12-14T08:00:00Z&profile={ALERT}")
    assert r.status_code == 400 and r.json()["error"] == "unknown_factor" and SLOW in r.json()["factors"]
