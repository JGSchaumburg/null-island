"""Cancellations and skipped stops (specs/behaviors/disruption.md#cancellations): the draw, which trips a record
picks, the timeline, the feeds, the alerts, composition and validation, with the committed records of
realistic and records written in tests.
"""
import datetime

import pytest
from google.transit import gtfs_realtime_pb2 as rt

from conftest import REPO
from null_island import cancellations, dwell_scatter, keyed_random, profiles, realtime, schedule, world
from test_realtime import decode, ts

SHORTAGE, CLOSURE = "bus-3-operator-shortage", "r2-bridgehead-closure"
SHORTAGE_ALERT, CLOSURE_ALERT = f"{SHORTAGE}-alert", f"{CLOSURE}-alert"
TUESDAY = datetime.date(2026, 12, 15).toordinal()      # the first service date of both records
MOMENT = "2026-12-15T12:20:00"                         # a cancelled trip and a skipped stop, both in the feeds
CANCELED = rt.TripDescriptor.CANCELED
SKIPPED = rt.TripUpdate.StopTimeUpdate.SKIPPED
STOPPED_AT = rt.VehiclePosition.STOPPED_AT
BRIDGEHEAD = "station/bridgehead"


@pytest.fixture(scope="module")
def model():
    return realtime.Model(schedule.build(world.load(REPO)))


def parse(model, text):
    return profiles.parse(text, model.factors)


def on_for(model, profile, date=TUESDAY, seed=0):
    p = model.perturbation(parse(model, profile) if isinstance(profile, str) else profile, seed)
    return (p, p.active(date)) if p is not None and p.active(date) else None


def day(model, profile, date=TUESDAY, seed=0, service_id="weekday"):
    """[(block, [Run])] of every block of a service on a date."""
    on = on_for(model, profile, date, seed)
    return [(b, list(model.runs(b, date, on))) for b in model.blocks[service_id]]


def feed(model, name, iso, profile=profiles.REALISTIC, seed=None):
    if isinstance(profile, str):
        profile = parse(model, profile)
    return decode(realtime.feed(model, name, ts(iso), profile, seed))


def cancelled_ids(model, profile, date=TUESDAY, seed=0):
    return {r.x.trip.trip_id for _, runs in day(model, profile, date, seed) for r in runs if r.cancelled}


# -- the draw


VECTORS = [
    (0, "route/bus-3/weekday/0/121500", "20261215", 0.06747436669342655, True),
    (1, "route/bus-3/weekday/0/121500", "20261215", 0.02096755786984328, True),
    (0, "route/bus-3/weekday/0/120000", "20261215", 0.2790896342041713, False),
]


@pytest.mark.parametrize("row", VECTORS)
def test_vectors(row):
    seed, trip, date, u0, affected = row
    u = keyed_random.uniform(seed, SHORTAGE, trip, date)
    assert u == u0
    assert cancellations.picked(0.1, u) is affected


def test_the_records_are_what_the_spec_says(model):
    d = model.disruptions
    s, c = d.cancellations[SHORTAGE], d.cancellations[CLOSURE]
    assert (s.added, s.start, s.end, s.rate, s.stops, s.direction) == ("2026-12-13", "2026-12-15", None, 0.1, None, None)
    assert s.routes == {"route/bus-3"} and s.services == {"weekday"} and s.periods == ((9 * 3600 + 1800, 15 * 3600 + 1800),)
    assert (c.added, c.start, c.end, c.rate, c.stops) == ("2026-12-13", "2026-12-15", "2026-12-19", 1, ("bridgehead",))
    assert c.routes == {"line/rail-r2"} and c.services is None and c.periods is None
    assert d.alerts[SHORTAGE_ALERT].attach == SHORTAGE and d.alerts[CLOSURE_ALERT].attach == CLOSURE


def test_every_trip_is_longer_than_every_pull_out(model):
    # So the vehicle of a block with a cancelled trip is out of the feed for a while before it appears at the
    # next trip's first stop, even when that is the far end of the cancelled trip.
    longest = max(m["pull_out_s"] for m in model.schedule.modes.values())
    assert min(x.arr[-1] - x.dep[0] for x in model.trip_times.values()) > longest


# -- which trips

def test_the_shortage_picks_a_share_of_route_3_midday_weekday_trips(model):
    picked = cancelled_ids(model, "realistic")
    assert picked and all(t.startswith("route/bus-3/weekday/") for t in picked)
    for t in picked:
        x = model.trip_times[t]
        assert 9 * 3600 + 1800 <= x.dep[0] < 15 * 3600 + 1800
    midday = [x for x in model.times["weekday"] if x.trip.route_id == "route/bus-3"
              and 9 * 3600 + 1800 <= x.dep[0] < 15 * 3600 + 1800]
    assert len(midday) == 48 and len(picked) == 7
    # Over twenty weekdays the share is near the rate, and a different day picks other trips.
    weekdays = [TUESDAY + k for k in range(28) if datetime.date.fromordinal(TUESDAY + k).weekday() < 5][:20]
    counts = [len(cancelled_ids(model, SHORTAGE, d)) for d in weekdays]
    assert 0.05 < sum(counts) / (48 * len(weekdays)) < 0.15
    assert cancelled_ids(model, SHORTAGE, TUESDAY + 1) != picked


def test_the_draw_follows_the_spec(model):
    impl = model.disruptions.impls[SHORTAGE]
    for x in model.times["weekday"]:
        if x.trip.route_id != "route/bus-3" or not 9 * 3600 + 1800 <= x.dep[0] < 15 * 3600 + 1800:
            assert not impl.cancels(x, "20261215", 0)
            continue
        assert impl.cancels(x, "20261215", 0) == (keyed_random.uniform(0, SHORTAGE, x.trip.trip_id, "20261215") < 0.1)


def test_the_seed_and_the_seed_override(model):
    base = cancelled_ids(model, SHORTAGE, seed=0)
    assert cancelled_ids(model, SHORTAGE, seed=1) != base
    assert cancelled_ids(model, f"{SHORTAGE}:seed=0", seed=1) == base


def cancel_record(**over):
    r = {"added": "2026-12-20", "id": "test-cancel", "name": "A test cancellation", "profiles": ["realistic"],
         "routes": ["rail-r1"]}
    r.update(over)
    return {k: v for k, v in r.items() if v is not None}


def test_selectors(w):
    # Every matching trip without a rate; only one direction, one service and one period when given.
    w.write_record("world/disruptions/cancellations/test-cancel.toml",
                   cancel_record(direction=1, services=["weekend"], periods=["am-peak"], start="2026-12-26",
                                 end="2026-12-28"))
    assert w.problems() == []
    m = realtime.Model(schedule.build(world.load(w.root)))
    saturday = datetime.date(2026, 12, 26).toordinal()
    got = {r.x.trip.trip_id for _, runs in day(m, "test-cancel", saturday, service_id="weekend") for r in runs
           if r.cancelled}
    want = {x.trip.trip_id for x in m.times["weekend"] if x.trip.route_id == "line/rail-r1"
            and x.trip.direction_id == 1 and 7 * 3600 <= x.dep[0] < 9 * 3600 + 1800}
    assert got == want and want
    assert not {r.x.trip.trip_id for _, runs in day(m, "test-cancel", saturday + 2, service_id="weekend")
                for r in runs if r.cancelled}                                   # 2026-12-28: after the end


# -- windows


def test_windows(model):
    def names(date):
        p = model.perturbation(profiles.REALISTIC, 0)
        return {p.parts[k][0].factor for k in p.active(datetime.date.fromisoformat(date).toordinal())}
    assert not {SHORTAGE, CLOSURE} & names("2026-12-14")
    assert {SHORTAGE, CLOSURE} <= names("2026-12-15") and {SHORTAGE, CLOSURE} <= names("2026-12-18")
    assert SHORTAGE in names("2026-12-19") and CLOSURE not in names("2026-12-19")
    assert not cancelled_ids(model, "realistic", TUESDAY - 1)
    skipped = lambda date: sum(1 for _, runs in day(model, "realistic", date) for r in runs if r.skip)
    assert skipped(TUESDAY - 1) == 0 and skipped(TUESDAY) == skipped(TUESDAY + 3) == 160
    assert skipped(TUESDAY + 6) == 0                                            # Monday 2026-12-21


@pytest.mark.parametrize("iso", ["2026-12-14T23:30:00", "2026-12-15T00:30:00"])
def test_the_day_before_runs_without_them(model, iso):
    # Service date 2026-12-14, before and after midnight: realistic is what it was without the records.
    before = parse(model, "bus-7-west-congestion,dwell-scatter,r1-slow-zone")
    for name in ("vehicle-positions", "trip-updates"):
        assert realtime.feed(model, name, ts(iso), profiles.REALISTIC) == realtime.feed(model, name, ts(iso), before)


# -- the timeline


def test_a_cancelled_trip_has_no_timeline_and_the_next_carries_over_the_gap(model):
    seen = 0
    for _, runs in day(model, "realistic"):
        last = None
        for r in runs:
            if r.cancelled:
                assert (r.arr, r.dep) == (r.x.arr, r.x.dep) and r.skip is None
                seen += 1
                continue
            carry = 0 if last is None else max(0, last.late[-1] - (r.x.dep[0] - last.x.arr[-1]))
            assert r.late[0] == carry
            last = r
    assert seen == 7


def test_the_vehicle_leaves_the_feed_for_a_cancelled_trip_and_comes_back_for_the_next(model):
    on = on_for(model, "realistic")
    checked = 0
    for block, runs in day(model, "realistic"):
        for k, r in enumerate(runs):
            if not r.cancelled or k == 0 or k + 1 == len(runs) or runs[k - 1].cancelled or runs[k + 1].cancelled:
                continue
            before, after = runs[k - 1], runs[k + 1]
            back = after.x.dep[0] - block.pull_out
            for s in range(-(-before.arr[-1] // 5) * 5, after.dep[0] + 5, 5):
                v = model.vehicle_at(block, TUESDAY, s, on)
                assert v.trip is not r.x, "never on the cancelled trip"
                if s < back:
                    # On its way to the next trip's first stop, by the depot or a reposition, or laid over there.
                    assert not v.in_service and v.activity in (
                        realtime.DEADHEAD, realtime.IN_DEPOT, realtime.LAID_OVER), (block.block_id, s)
                else:
                    assert v.in_service and v.trip is after.x and v.activity in (realtime.WAITING, realtime.ON_TRIP)
            v = model.vehicle_at(block, TUESDAY, back, on)
            assert v.stop == 0 and (v.lon, v.lat) == realtime.point_along(after.x.trip.pattern, after.x.dist[0])[:2]
            checked += 1
    assert checked >= 5


def test_a_skipped_stop_has_no_dwell(model):
    seen = 0
    for _, runs in day(model, CLOSURE):
        for r in runs:
            x = r.x
            if x.trip.route_id != "line/rail-r2":
                assert r.skip is None
                continue
            (i,) = [k for k, on in enumerate(r.skip) if on]
            assert x.trip.stop_times[i].stop.place == BRIDGEHEAD
            assert r.arr[i] == r.dep[i] == x.arr[i]
            w = x.dep[i] - x.arr[i]
            assert w > 0 and r.late[i] == -w                         # early leaving it
            assert r.late[i + 1] == 0 and r.arr[i + 1] == x.arr[i + 1] - w   # early to the next, which holds it
            seen += 1
    assert seen == 160


def test_composition_a_delay_on_a_cancelled_trip_does_nothing(w):
    w.write_record("world/disruptions/delays/test-delay.toml", {
        "added": "2026-12-13", "high_s": 90, "id": "test-delay", "low_s": 30, "name": "A test delay",
        "profiles": ["realistic"], "routes": ["bus-3"], "start": "2026-12-15"})
    m = realtime.Model(schedule.build(world.load(w.root)))
    both = {(b.block_id, r.x.trip.trip_id): r for b, runs in day(m, f"dwell-scatter,{SHORTAGE},test-delay") for r in runs}
    alone = {(b.block_id, r.x.trip.trip_id): r for b, runs in day(m, f"dwell-scatter,{SHORTAGE}") for r in runs}
    cancelled = {k for k, r in alone.items() if r.cancelled}
    assert cancelled and {k for k, r in both.items() if r.cancelled} == cancelled
    assert all(both[k] == alone[k] for k in cancelled)
    # The delay shows on the trips that run, and carries from the last one that ran.
    assert any(both[k].late != alone[k].late for k in both if k not in cancelled and k[1].startswith("route/bus-3/"))


def test_composition_a_skipped_stop_with_a_delay_is_the_sum_rule(w):
    w.write_record("world/disruptions/delays/test-delay.toml", {
        "added": "2026-12-13", "high_s": 90, "id": "test-delay", "low_s": 30, "name": "A test delay",
        "profiles": ["realistic"], "routes": ["rail-r2"], "start": "2026-12-15"})
    m = realtime.Model(schedule.build(world.load(w.root)))
    delay = m.disruptions.impls["test-delay"]
    checked = 0
    for _, runs in day(m, f"dwell-scatter,{CLOSURE},test-delay"):
        last = None
        for r in runs:
            x = r.x
            if x.trip.route_id != "line/rail-r2":
                continue
            delta = dwell_scatter.extra(x, "20261215", 0, {})
            e = delay.running(x, "20261215", 0)
            late = [0 if last is None else max(0, last.late[-1] - (x.dep[0] - last.x.arr[-1]))]
            for i in range(1, len(x.arr) - 1):
                alpha = late[-1] + e[i - 1]
                w_i = x.dep[i] - x.arr[i]
                late.append(alpha - w_i if r.skip[i] else max(0, alpha + max(delta[i], -w_i)))
            late.append(late[-1] + e[-1])
            assert list(r.late) == late
            last = r
            checked += 1
    assert checked == 160


def test_the_order_of_factors_does_not_matter(model):
    p = model.perturbation(parse(model, f"dwell-scatter,{SHORTAGE},{CLOSURE}"), 0)
    q = model.perturbation(parse(model, f"dwell-scatter,{SHORTAGE},{CLOSURE}"), 0)
    q.parts.reverse()
    for b in model.blocks["weekday"]:
        assert list(model.runs(b, TUESDAY, (p, p.active(TUESDAY)))) == list(model.runs(b, TUESDAY, (q, q.active(TUESDAY))))


def test_the_bound_still_covers_every_trip_and_every_walk_start(model):
    on = on_for(model, "realistic")
    p, active = on
    for block, runs in day(model, "realistic"):
        for r in runs:
            assert r.late[-1] - r.late[0] <= p.bound(r.x, active)
        # A walk from any reset gives the same runs as a walk from the first trip.
        for k in p.bounds(model, block, active)[1]:
            assert list(model.runs(block, TUESDAY, on, k)) == runs[k:]


# -- the feeds


def test_a_canceled_trip_update(model):
    tu = feed(model, "trip-updates", MOMENT)
    got = {e.id: e for e in tu.entity}
    e = got["route/bus-3/weekday/0/121500@20261215"]
    u = e.trip_update
    assert u.trip.schedule_relationship == CANCELED and u.trip.start_time == "12:15:00" and u.trip.start_date == "20261215"
    assert u.timestamp == ts(MOMENT) and not u.stop_time_update
    assert not u.HasField("vehicle") and not u.HasField("delay")
    cancelled = sorted(k for k, e in got.items() if e.trip_update.trip.schedule_relationship == CANCELED)
    assert cancelled == ["route/bus-3/weekday/0/121500@20261215", "route/bus-3/weekday/0/131500@20261215",
                         "route/bus-3/weekday/1/124500@20261215", "route/bus-3/weekday/1/131500@20261215"]


def test_a_cancelled_trip_is_listed_until_its_scheduled_last_arrival(model):
    x = model.trip_times["route/bus-3/weekday/0/121500"]
    midnight = ts("2026-12-15T00:00:00")
    eid = "route/bus-3/weekday/0/121500@20261215"

    def listed(s):
        return eid in {e.id for e in decode(realtime.feed(model, "trip-updates", s, profiles.REALISTIC)).entity}
    assert not listed(midnight + x.dep[0] - realtime.WINDOW - 5)
    assert listed(midnight + x.dep[0] - realtime.WINDOW)
    assert listed(midnight + (x.arr[-1] - 1) // 5 * 5)                  # the last step before it
    assert not listed(midnight + -(-x.arr[-1] // 5) * 5)


def test_the_vehicle_is_absent_for_a_cancelled_trip_and_present_for_its_blocks_next(model):
    x = model.trip_times["route/bus-3/weekday/0/121500"]
    block = x.block
    k = block.trips.index(x.trip)
    nxt = model.trip_times[block.trips[k + 1].trip_id]
    midnight = ts("2026-12-15T00:00:00")

    def vehicles(s, profile=profiles.REALISTIC):
        return {e.id: e.vehicle for e in decode(realtime.feed(model, "vehicle-positions", s, profile)).entity}
    during = midnight + x.dep[0] + 300
    unit_id = model.unit(block, datetime.date(2026, 12, 15).toordinal())[0]
    assert unit_id in vehicles(during, profiles.BASELINE)
    assert unit_id not in vehicles(during)
    assert all(v.trip.trip_id != x.trip.trip_id for v in vehicles(during).values())
    v = vehicles(midnight + nxt.dep[0] - block.pull_out)[unit_id]
    assert v.trip.trip_id == nxt.trip.trip_id and v.current_stop_sequence == 1 and v.current_status == STOPPED_AT
    tu = {e.id: e.trip_update for e in decode(realtime.feed(model, "trip-updates", midnight + nxt.dep[0] + 60,
                                                             profiles.REALISTIC)).entity}
    assert tu[f"{nxt.trip.trip_id}@20261215"].vehicle.id == unit_id


def test_a_skipped_stop_update(model):
    tu = feed(model, "trip-updates", MOMENT)
    seen = 0
    for e in tu.entity:
        for u in e.trip_update.stop_time_update:
            if u.stop_id == "station/bridgehead/rail-r2":
                assert u.schedule_relationship == SKIPPED
                assert not u.HasField("arrival") and not u.HasField("departure")
                seen += 1
            else:
                assert u.schedule_relationship == rt.TripUpdate.StopTimeUpdate.SCHEDULED
    assert seen == 9


def test_never_stopped_at_a_skipped_stop(model):
    on = on_for(model, "realistic")
    for block in model.blocks["weekday"]:
        if block.trips[0].route_id != "line/rail-r2":
            continue
        runs = list(model.runs(block, TUESDAY, on))
        for r in runs[20:30]:
            (i,) = [k for k, s in enumerate(r.skip) if s]
            for s in range(r.dep[i - 1] // 5 * 5, r.arr[i + 1] + 5, 5):
                v = model.vehicle_at(block, TUESDAY, s, on)
                if v.trip is r.x:
                    assert not (v.stop == i and v.status == STOPPED_AT)


def test_positions_and_updates_agree_around_a_skipped_stop(model):
    # With the closure alone every prediction of the vehicle's trip is the actual time, and the vehicle is in
    # transit to the stop of its first update.
    on = on_for(model, CLOSURE)
    midnight = ts("2026-12-15T00:00:00")
    checked = skipped_first = early = 0
    for s in range(12 * 3600, 13 * 3600, 35):
        s -= s % 5
        st = model.state(midnight + s, parse(model, CLOSURE))
        tu = {e.trip_update.trip.trip_id: e.trip_update for e in realtime.trip_updates(model, st).entity}
        for e in realtime.vehicle_positions(model, st).entity:
            v = e.vehicle
            if v.trip.route_id != "line/rail-r2" or v.trip.trip_id not in tu:
                continue
            u = tu[v.trip.trip_id]
            assert u.stop_time_update[0].stop_sequence == v.current_stop_sequence
            skipped_first += u.stop_time_update[0].schedule_relationship == SKIPPED
            block = model.trip_times[v.trip.trip_id].block
            run = next(r for r in model.runs(block, TUESDAY, on) if r.x.trip.trip_id == v.trip.trip_id)
            for su in u.stop_time_update:
                i = su.stop_sequence - 1
                if su.schedule_relationship == SKIPPED:
                    continue
                if not (v.current_status == STOPPED_AT and i == v.current_stop_sequence - 1):
                    assert su.arrival.time == midnight + run.arr[i]
                assert su.departure.time == midnight + run.dep[i]
                early += su.arrival.delay < 0
                assert su.departure.delay >= 0 or i == len(run.arr) - 1
            checked += 1
    assert checked > 30 and skipped_first > 0 and early > 0


def test_predicted_times_never_go_backwards(model):
    for iso in (MOMENT, "2026-12-15T08:00:00", "2026-12-16T17:00:00"):
        t = ts(iso)
        for e in feed(model, "trip-updates", iso).entity:
            us = [u for u in e.trip_update.stop_time_update if u.schedule_relationship != SKIPPED]
            times = [x for u in us for x in (u.arrival.time, u.departure.time)]
            assert times == sorted(times)
            assert all(u.departure.time >= t for u in us)


def test_same_inputs_same_bytes(model):
    moments = [MOMENT, "2026-12-16T11:00:00", "2026-12-18T14:45:00"]
    a = {(iso, n): realtime.feed(model, n, ts(iso), profiles.REALISTIC) for iso in moments for n in realtime.FEEDS}
    other = realtime.Model(schedule.build(world.load(REPO)))
    b = {(iso, n): realtime.feed(other, n, ts(iso), profiles.REALISTIC) for iso in moments for n in realtime.FEEDS}
    assert a == b


def test_baseline_stays_on_schedule(model):
    for iso in (MOMENT, "2026-12-16T11:00:00"):
        tu = feed(model, "trip-updates", iso, profiles.BASELINE)
        assert all(e.trip_update.trip.schedule_relationship == rt.TripDescriptor.SCHEDULED for e in tu.entity)
        assert all(u.schedule_relationship == rt.TripUpdate.StopTimeUpdate.SCHEDULED and u.arrival.delay == 0
                   for e in tu.entity for u in e.trip_update.stop_time_update)
        assert not feed(model, "alerts", iso, profiles.BASELINE).entity


# -- alerts


def test_the_alerts(model):
    got = {e.id: e.alert for e in feed(model, "alerts", MOMENT).entity}
    assert set(got) == {"r1-slow-zone-alert", SHORTAGE_ALERT, CLOSURE_ALERT}
    a = got[SHORTAGE_ALERT]
    assert a.cause == rt.Alert.OTHER_CAUSE and a.effect == rt.Alert.REDUCED_SERVICE
    assert [(s.route_id, s.stop_id) for s in a.informed_entity] == [("route/bus-3", "")]
    assert a.header_text.translation[0].text == "Route 3 South Shore: some weekday midday trips are cancelled"
    tuesday = ts("2026-12-15T00:00:00")
    periods = [(p.start, p.end) for p in a.active_period]
    # Today's midday, then each weekday midday that starts within seven days: Wednesday to Friday, Monday and
    # next Tuesday.
    assert periods[0] == (tuesday + 9 * 3600 + 1800, tuesday + 15 * 3600 + 1800) and len(periods) == 6
    c = got[CLOSURE_ALERT]
    assert c.cause == rt.Alert.CONSTRUCTION and c.effect == rt.Alert.NO_SERVICE
    assert [(s.route_id, s.stop_id) for s in c.informed_entity] == [("line/rail-r2", "station/bridgehead/rail-r2")]
    assert c.header_text.translation[0].text == "Epsilon Line: trains do not stop at Bridgehead from 15 to 18 December"
    assert [(p.start, p.end) for p in c.active_period] == [(tuesday, ts("2026-12-19T01:00:00"))]


def test_alert_edges(model):
    def ids(iso):
        return {e.id for e in feed(model, "alerts", iso).entity}
    assert not {SHORTAGE_ALERT, CLOSURE_ALERT} & ids("2026-12-14T23:59:55")
    assert {SHORTAGE_ALERT, CLOSURE_ALERT} <= ids("2026-12-15T00:00:00")
    assert CLOSURE_ALERT in ids("2026-12-19T00:59:55") and CLOSURE_ALERT not in ids("2026-12-19T01:00:00")
    assert SHORTAGE_ALERT in ids("2027-06-01T12:00:00")
    assert not {e.id for e in feed(model, "alerts", MOMENT, "dwell-scatter").entity}
    assert {e.id for e in feed(model, "alerts", MOMENT, CLOSURE).entity} == {CLOSURE_ALERT}


# -- validation


BAD = [
    ("D3", cancel_record(start="2026-12-19")),
    ("D5", cancel_record(stops=["nowhere"])),
    ("D6", cancel_record(stops=["origin-terminal"])),                  # the R1's first stop
    ("D6", cancel_record(stops=["headway-heights"])),                  # its last
    ("D6", cancel_record(stops=["bridgehead"])),                       # not on the R1
    ("D6", cancel_record(routes=["bus-7"], direction=1)),              # route 7 is a loop
    ("D6", cancel_record(routes=["bus-7"], stops=["bus-0083"])),       # route 7's first and last stop
    ("R3", cancel_record(rate=1.5)),
    ("R3", cancel_record(rate=-0.1)),
    ("R3", cancel_record(between=["farebox-lane", "peak-hour"])),     # a delay's field
]


@pytest.mark.parametrize("code, record", BAD, ids=[f"{c}-{i}" for i, (c, _) in enumerate(BAD)])
def test_bad_records(w, code, record):
    w.write_record(f"world/disruptions/cancellations/{record['id']}.toml", record)
    assert code in w.codes()


def test_bad_alert_and_duplicate_id(w):
    w.write_record("world/disruptions/alerts/test-alert.toml", {
        "attach": SHORTAGE, "cause": "OTHER_CAUSE", "description": "d", "effect": "OTHER_EFFECT", "header": "h",
        "id": "test-alert"})
    assert "D8" in w.codes()                                           # the shortage already has its alert
    w.remove("world/disruptions/alerts/test-alert.toml")
    w.write_record("world/disruptions/cancellations/r1-slow-zone.toml", cancel_record(id="r1-slow-zone"))
    assert "D1" in w.codes()


def test_good_records(w):
    w.write_record("world/disruptions/cancellations/test-cancel.toml",
                   cancel_record(stops=["farebox-lane", "peak-hour"], direction=0, rate=0.5, periods=["midday"],
                                 services=["weekday"], start="2026-12-21", end="2027-01-04"))
    w.write_record("world/disruptions/alerts/test-alert.toml", {
        "attach": "test-cancel", "cause": "CONSTRUCTION", "description": "d", "effect": "NO_SERVICE", "header": "h",
        "id": "test-alert"})
    assert w.problems() == []
    m = realtime.Model(schedule.build(world.load(w.root)))
    a = m.disruptions.alerts["test-alert"]
    assert a.entities == (("line/rail-r1", "station/farebox-lane/rail-r1"), ("line/rail-r1", "station/peak-hour/rail-r1"))
    x = m.trip_times["line/rail-r1/weekday/0/120000"]
    impl = m.disruptions.impls["test-cancel"]
    got = [impl.skips(x, f"202612{d}", 0) for d in range(21, 32)]
    assert {g for g in got if g} == {(False, True, False, True, False)} and None in got
    assert impl.skips(m.trip_times["line/rail-r1/weekday/1/120000"], "20261221", 0) is None    # direction 1
