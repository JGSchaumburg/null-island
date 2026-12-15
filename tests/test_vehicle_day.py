"""The vehicle day (specs/behaviors/non-revenue.md#the-day-as-it-runs): pull-outs timed to reach the first stop,
pull-ins from the last arrival, mid-day pull-ins, repositions after cancelled trips, the states, positions along a
deadhead, and the factors a deadhead takes, with the committed records of realistic and records written in tests.
"""
import datetime
import math

import pytest

from conftest import REPO
from null_island import keyed_random, profiles, realtime, running_time, schedule, vehicle_day, world
from test_realtime import decode, ts

MONDAY = datetime.date(2027, 3, 1).toordinal()          # no record of realistic is in force but dwell scatter
SLOW_MONDAY = datetime.date(2026, 12, 14).toordinal()    # the R1 slow zone's first weekday
TUESDAY = datetime.date(2026, 12, 15).toordinal()        # route 3's cancellations' first weekday
SATURDAY = datetime.date(2027, 3, 6).toordinal()
GARAGE = "depot/waypoint-garage"
M = 111_320


@pytest.fixture(scope="module")
def model():
    return realtime.Model(schedule.build(world.load(REPO)))


def on_for(model, profile, date, seed=None):
    p = profiles.parse(profile, model.factors) if isinstance(profile, str) else profile
    perturb = model.perturbation(p, p.pinned_seed if seed is None else seed)
    return (perturb, perturb.active(date)) if perturb is not None and perturb.active(date) else None


def walk(model, block, date, on=None):
    return list(model.walk(block, date, on))


def moves(items, kind=None):
    return [m for m in items if isinstance(m, vehicle_day.Move) and (kind is None or m.kind == kind)]


def running(items):
    return [r for r in items if isinstance(r, realtime.Run) and not r.cancelled]


def blocks(model, date):
    return [b for sid in model.active(date) for b in model.blocks[sid]]


# -- the plan


@pytest.mark.parametrize("date", [MONDAY, SATURDAY])
def test_pull_out_reaches_the_first_stop_pull_out_s_before_and_the_pull_in_leaves_at_the_last_arrival(model, date):
    """Under baseline, and under realistic on a day when nothing acts on a deadhead."""
    for profile in ("baseline", "realistic"):
        on = on_for(model, profile, date)
        for b in blocks(model, date):
            items = walk(model, b, date, on)
            out, last = items[0], items[-1]
            first, final = running(items)[0], running(items)[-1]
            assert out.kind == vehicle_day.PULL_OUT and out.way.frm == out.way.depot
            assert out.arr == out.planned_arr == first.x.dep[0] - b.pull_out
            assert out.dep == out.planned_dep == out.arr - model.plan.planned(out.way, b.trips[0].service_id, out.arr).planned
            assert first.late[0] == 0
            assert last.kind == vehicle_day.PULL_IN and last.dep == final.arr[-1] and last.way.to == last.way.depot
            if profile == "baseline":
                assert last.dep == b.end and last.arr == last.planned_arr


def test_the_planned_times_are_the_deadhead_modules(model):
    plan = model.plan
    for b in model.blocks["weekday"]:
        items = walk(model, b, MONDAY)
        out, back = items[0], items[-1]
        stop = b.trips[0].stop_times[0].stop.place
        if out.way.mode == "bus":
            want = plan.bus.pull_out_time(out.way.depot, stop, "weekday", b.start)
            assert out.arr - out.dep == want
            last = b.trips[-1].stop_times[-1].stop.place
            assert back.arr - back.dep == plan.bus.pull_in_time(back.way.depot, last, "weekday", b.end)
        else:
            assert out.arr - out.dep == plan.tracks.pull_out(out.way.depot, stop).time_s


def test_report_and_sign_off(model):
    b = next(b for b in model.blocks["weekday"] if b.block_id == "route/bus-6/weekday/1")
    d = model.day(b, MONDAY)
    out, back = d.spans[0].item, d.spans[-1].item
    assert d.report == out.dep - 900 and d.sign_off == back.arr + 600
    assert d.spans[0].start == out.dep and d.spans[-1].end == back.arr


KINDS = {"turnaround": 2077, "layover": 578, "depot": 146}   # a weekday: the spec counts them


def test_every_gap_follows_the_gap_rules(model):
    plan = model.plan
    kinds = {}
    for b in model.blocks["weekday"]:
        depot = plan.depot(b.trips[0].route_id)
        for a, c in zip(b.trips, b.trips[1:]):
            link = plan.link(a, c)
            kinds[link.kind] = kinds.get(link.kind, 0) + 1
            g = c.departure - a.arrival
            here = a.stop_times[-1].stop.place == c.stop_times[0].stop.place
            win = plan.way(vehicle_day.PULL_IN, depot, a.stop_times[-1].stop.place, depot.id)
            wout = plan.way(vehicle_day.PULL_OUT, depot, depot.id, c.stop_times[0].stop.place)
            home = (plan.planned(win, "weekday", a.arrival).planned
                    + plan.planned(wout, "weekday", c.departure - b.pull_out).planned + b.pull_out + vehicle_day.MIN_LAYUP)
            if here and g <= vehicle_day.MAX_TURNAROUND:
                assert link.kind == vehicle_day.TURNAROUND
            elif g >= home:
                assert link.kind == vehicle_day.DEPOT and link.planned == (
                    plan.planned(win, "weekday", a.arrival).planned, plan.planned(wout, "weekday", c.departure - b.pull_out).planned)
            else:
                assert here and link.kind == vehicle_day.LAYOVER, "today's blocks never change terminal"
    assert kinds == KINDS


def test_a_mid_day_pull_in_and_pull_out(model):
    b = next(b for b in model.blocks["weekday"] if b.block_id.startswith("route/bus-7/")
             and any(model.plan.link(a, c).kind == vehicle_day.DEPOT for a, c in zip(b.trips, b.trips[1:])))
    items = walk(model, b, MONDAY)
    pin = next(m for m in moves(items, vehicle_day.PULL_IN) if m is not items[-1])
    k = items.index(pin)
    pout, nxt = items[k + 1], items[k + 2]
    assert pout.kind == vehicle_day.PULL_OUT and isinstance(nxt, realtime.Run)
    assert pin.dep == items[k - 1].arr[-1] and pin.arr <= pout.dep
    assert pout.arr == nxt.x.dep[0] - b.pull_out
    assert pout.dep - pin.arr >= vehicle_day.MIN_LAYUP
    v = model.vehicle_at(b, MONDAY, (pin.arr + pout.dep) // 2)
    assert v.activity == realtime.IN_DEPOT and not v.in_service and v.lat is None


# -- states


@pytest.mark.parametrize("block_id", ["route/bus-7/weekday/1", "line/rail-r1/weekday/4", "line/subway-v/weekday/3",
                                      "route/bus-8/weekday/1"])
def test_the_day_and_the_vehicle_agree_at_every_moment(model, block_id):
    b = next(b for sid in model.blocks for b in model.blocks[sid] if b.block_id == block_id)
    for profile, date in (("baseline", MONDAY), ("realistic", SLOW_MONDAY)):
        on = on_for(model, profile, date)
        d = model.day(b, date, profile)
        assert all(a.end == c.start for a, c in zip(d.spans, d.spans[1:])), "the spans cover the day"
        for sp in d.spans:
            for s in sorted({sp.start, (sp.start + sp.end) // 2, sp.end - 1}):
                v = model.vehicle_at(b, date, s, on)
                assert v.activity == sp.activity, (profile, s, sp)
                assert v.in_service == (sp.activity in realtime.IN_SERVICE)
        assert model.vehicle_at(b, date, d.spans[0].start - 1, on).activity == realtime.IN_DEPOT
        assert model.vehicle_at(b, date, d.spans[-1].end, on).activity == realtime.DONE


def test_the_state_holds_deadheads_and_the_feed_leaves_them_out(model):
    seen = set()
    for iso in ("2027-03-01T05:10:00", "2027-03-01T10:30:00", "2027-03-01T23:55:00", "2026-12-14T07:05:30"):
        for profile in (profiles.BASELINE, profiles.REALISTIC):
            st = model.state(ts(iso), profile)
            ids = {e.id for e in realtime.vehicle_positions(model, st).entity}
            for v in st.vehicles:
                seen.add(v.activity)
                assert (model.unit(v.block, v.date)[0] in ids) == v.in_service
                if v.activity == realtime.DEADHEAD:
                    assert v.trip is None and v.move is not None and v.lat is not None
    assert {realtime.DEADHEAD, realtime.IN_DEPOT, realtime.WAITING, realtime.ON_TRIP} <= seen
    assert realtime.DONE not in seen, "a vehicle back in its depot for the night is not out"


# -- positions


def test_a_deadhead_runs_its_path_from_end_to_end(model):
    fastest = 50 / 3.6
    for b in model.blocks["weekday"][::7]:
        items = walk(model, b, MONDAY)
        for m in (items[0], items[-1]):
            way = m.way
            assert model.vehicle_at(b, MONDAY, m.dep).dist == pytest.approx(0, abs=1e-6) or m.dep == m.arr
            prev = None
            for s in range(m.dep, m.arr, 5):
                v = model.vehicle_at(b, MONDAY, s)
                assert v.activity == realtime.DEADHEAD and v.move.kind == m.kind
                lon, lat, bearing = realtime.point_along(way, v.dist)
                assert (v.lon, v.lat, v.bearing) == (lon, lat, bearing)
                if prev is not None:
                    jump = math.hypot((v.lon - prev.lon) * M, (v.lat - prev.lat) * M)
                    assert jump <= fastest * 5 + 0.5, (b.block_id, m.kind, s)
                prev = v
            dist, speed = m.at(m.arr)
            assert dist == pytest.approx(way.shape_dist[-1])
        # The pull-out ends beside the first stop, the pull-in starts beside the last.
        first = b.trips[0].stop_times[0].stop
        end = items[0].way.shape[-1]
        assert math.hypot((end[0] - first.lon) * M, (end[1] - first.lat) * M) <= (5 if b.block_id.startswith("route/") else 3)


def test_a_train_passes_stations_at_its_speeds(model):
    b = next(b for b in model.blocks["weekday"] if b.block_id == "line/rail-r1/weekday/4")
    out = walk(model, b, MONDAY)[0]
    assert out.way.to == "station/headway-heights"
    lead = out.way.pieces[0]
    assert lead.ident.startswith("track/") and lead.speed_kmh == 15
    v = model.vehicle_at(b, MONDAY, out.dep + 10)
    assert v.speed == pytest.approx(15 / 3.6, rel=1e-3)
    on_line = model.vehicle_at(b, MONDAY, out.arr - 10)
    assert on_line.speed == pytest.approx(50 / 3.6, rel=1e-2)
    # It stands at the lead's join for 300 s while the driver changes ends, on its deadhead at speed 0.
    (t0, t1, s0, s1), = [st for st in out.steps if st[2] == st[3]]
    assert t1 - t0 == 300 and s0 == pytest.approx(lead.s1)
    v = model.vehicle_at(b, MONDAY, int(t0) + 150)
    assert (v.activity, v.speed, v.move.kind) == (realtime.DEADHEAD, 0.0, vehicle_day.PULL_OUT)
    assert out.arr - out.dep == 688
    # It passes each station at the time its pieces give, without stopping.
    for sid, at, k in out.way.stations:
        t = next((t0 for t0, t1, s0, s1 in out.steps if s1 > s0 and s0 == pytest.approx(at)), out.arr)
        assert out.at(t)[0] == pytest.approx(at)


# -- factors on a deadhead


def test_the_slow_zone_slows_the_pull_out_by_its_draw(model):
    """The spec's test vector: block 4 of R1 runs the slow zone on its way to Headway Heights in the morning peak."""
    on = on_for(model, "realistic", SLOW_MONDAY)
    b = next(b for b in model.blocks["weekday"] if b.block_id == "line/rail-r1/weekday/4")
    out = walk(model, b, SLOW_MONDAY, on)[0]
    trip = out.trip.trip.trip_id
    assert trip == "line/rail-r1/weekday/1/071000"
    u = keyed_random.uniform(0, "r1-slow-zone", b.block_id, "20261214", "pull-out", trip, "station/transfer-hill")
    assert u == 0.8783167110682073 and running_time.seconds(u, 60, 120) == 113
    assert keyed_random.uniform(1, "r1-slow-zone", b.block_id, "20261214", "pull-out", trip,
                                "station/transfer-hill") == 0.6328852198079564
    assert (out.dep, out.planned_arr, out.arr, out.late) == (24812, 25500, 25613, 113)
    first = running(walk(model, b, SLOW_MONDAY, on))[0]
    assert first.late[0] == 0, "it lost less than pull_out_s"
    # It enters the feed when it reaches Headway Heights, not at 07:05:00.
    unit_id = model.unit(b, SLOW_MONDAY)[0]
    for s, inside in ((25500, False), (25610, False), (25615, True)):
        ids = {e.id for e in decode(realtime.feed(model, "vehicle-positions", ts("2026-12-14T00:00:00") + s,
                                                  profiles.REALISTIC)).entity}
        assert (unit_id in ids) == inside, s
        assert unit_id in {e.id for e in decode(realtime.feed(
            model, "vehicle-positions", ts("2026-12-14T00:00:00") + s, profiles.BASELINE)).entity}
    # The same on every run, and with the record's seed it re-rolls.
    assert walk(model, b, SLOW_MONDAY, on)[0] == out
    other = walk(model, b, SLOW_MONDAY, on_for(model, "r1-slow-zone:seed=1", SLOW_MONDAY))[0]
    assert other.late == 98


def test_a_pull_out_off_peak_or_away_from_the_zone_is_on_time(model):
    on = on_for(model, "realistic", SLOW_MONDAY)
    late = []
    for b in model.blocks["weekday"]:
        for m in moves(walk(model, b, SLOW_MONDAY, on)):
            planned = m.planned_arr - m.planned_dep
            if m.arr - m.dep != planned:
                late.append((b.block_id, m.kind, m.way.frm, m.way.to))
                assert b.block_id.startswith("line/rail-r1/") and "station/headway-heights" in (m.way.frm, m.way.to)
                assert 60 <= m.arr - m.dep - planned <= 120
    assert ("line/rail-r1/weekday/4", "pull-out", "depot/bearing-yard", "station/headway-heights") in late


def slowdown(w, rid, **fields):
    w.write_record(f"world/disruptions/slowdowns/{rid}.toml", {
        "added": "2027-02-27", "id": rid, "name": "A test slowdown", "start": "2027-03-01", "profiles": ["realistic"],
        **fields})


def wait(w, rid, **fields):
    w.write_record(f"world/disruptions/waits/{rid}.toml", {
        "added": "2027-02-27", "id": rid, "name": "A test wait", "start": "2027-03-01", "profiles": ["realistic"],
        **fields})


SEGMENT = "equator-street-east/radius-road/shore-road"   # from Waypoint Garage's gate to Radius Road
CORNER = "grid-y+1--radius-road--2"   # where Radius Road meets the grid's first line north, crossed by route 1


def test_a_slowdown_on_a_deadheads_path_makes_it_late_by_its_draw(w):
    slowdown(w, "test-slowdown", segments=[SEGMENT], low_kmh=5, high_kmh=10)
    assert w.problems() == []
    m = realtime.Model(schedule.build(world.load(w.root)))
    on = on_for(m, "test-slowdown", MONDAY)
    checked = 0
    for b in m.blocks["weekday"]:
        if m.plan.depot(b.trips[0].route_id).id != GARAGE:
            continue
        out = walk(m, b, MONDAY, on)[0]
        piece = out.way.pieces[0]
        assert piece.ident[0] == SEGMENT, "every pull-out from the garage starts on it"
        u0, u1, _, _ = keyed_random.uniforms(0, "test-slowdown", b.block_id, "20270301", "pull-out",
                                             out.trip.trip.trip_id, SEGMENT, 1)
        kmh = 5 + math.floor(u1 * 6)
        base = m.plan.planned(out.way, "weekday", out.planned_arr)
        exact = 0.0
        for t in (piece.length / (kmh / 3.6),) + base.piece_s[1:] + base.hold_s:
            exact += t
        assert u0 < 1 and out.arr - out.dep == vehicle_day.round_half_up(exact)
        assert out.late == out.arr - out.dep - base.planned > 0
        assert out.dep == out.planned_dep, "it leaves on its planned time"
        first = running(walk(m, b, MONDAY, on))[0]
        assert first.late[0] == max(0, out.late - b.pull_out)
        v = m.vehicle_at(b, MONDAY, out.dep + 5, on)
        assert v.speed == pytest.approx(kmh / 3.6 * (piece.s1 - piece.s0) / piece.length, rel=1e-2)
        assert walk(m, b, MONDAY, on)[0] == out, "the same on every run"
        checked += 1
    assert checked == 59
    # The same with the slowdown on a fresh model, and nothing under baseline.
    fresh = realtime.Model(schedule.build(world.load(w.root)))
    b = m.blocks["weekday"][-1]
    assert walk(fresh, b, MONDAY, on_for(fresh, "test-slowdown", MONDAY)) == walk(m, b, MONDAY, on)
    assert walk(m, b, MONDAY) == walk(fresh, b, MONDAY)


def test_a_wait_holds_the_pull_out_and_makes_the_first_trip_late_beyond_pull_out_s(w):
    # No draw in either: every pass held for 300 s at the corner and slowed to 5 km/h before it.
    wait(w, "test-wait", intersections=[CORNER], low_s=300, high_s=300, frequency=1)
    slowdown(w, "test-slowdown", segments=[SEGMENT], low_kmh=5, high_kmh=5)
    assert w.problems() == []
    m = realtime.Model(schedule.build(world.load(w.root)))
    on = on_for(m, "test-slowdown,test-wait", MONDAY)
    held = 0
    for b in m.blocks["weekday"]:
        items = walk(m, b, MONDAY, on)
        out = items[0]
        if out.way.mode != "bus" or CORNER not in [i for _, i in out.way.crossings]:
            continue
        held += 1
        base = m.plan.planned(out.way, "weekday", out.planned_arr)
        exact = 0.0
        for t in (out.way.pieces[0].length / (5 / 3.6),) + base.piece_s[1:] + (300.0,):
            exact += t
        assert out.late == vehicle_day.round_half_up(exact) - base.planned > b.pull_out
        first = running(items)[0]
        assert first.late[0] == out.late - b.pull_out, "late only by what it lost beyond pull_out_s"
        assert first.dep[0] == out.arr
        s = next(t0 for t0, t1, s0, s1 in out.steps if s0 == s1 and t1 - t0 == 300) + 200
        v = m.vehicle_at(b, MONDAY, s, on)
        assert (v.activity, v.speed) == (realtime.DEADHEAD, 0.0)
        # Its trip is predicted from the planned rest of its way while it is held, and late once it is there.
        _, preds = m.block_at(b, MONDAY, s, on)
        assert preds[0].trip.trip is first.x.trip
        assert preds[0].delay == max(0, vehicle_day.round_half_up(s + out.rest(s)) - first.x.dep[0])
        _, preds = m.block_at(b, MONDAY, out.arr, on)
        assert preds[0].delay == first.late[0]
        assert not m.vehicle_at(b, MONDAY, out.arr - 1, on).in_service
        assert m.vehicle_at(b, MONDAY, out.arr, on).activity == realtime.ON_TRIP, "it leaves as soon as it is there"
    assert held


def test_draws_are_keyed_by_the_deadhead(w):
    wait(w, "test-wait", intersections=[CORNER], low_s=10, high_s=60, frequency=0.5)
    m = realtime.Model(schedule.build(world.load(w.root)))
    got = {}
    for date in (MONDAY, MONDAY + 1):
        on = on_for(m, "test-wait", date)
        for b in m.blocks["weekday"]:
            for mv in moves(walk(m, b, date, on)):
                if CORNER in [i for _, i in mv.way.crossings]:
                    u0, u1, _, _ = keyed_random.uniforms(0, "test-wait", b.block_id, realtime.start_date(date),
                                                         mv.kind, mv.trip.trip.trip_id, CORNER, 1)
                    want = 10 + math.floor(u1 * 51) if u0 < 0.5 else 0
                    assert mv.arr - mv.dep - (mv.planned_arr - mv.planned_dep) == want
                    got[(b.block_id, mv.kind, mv.trip.trip.trip_id, date)] = mv.late
    assert len(set(got.values())) > 10, "the draws differ by deadhead and date"


# -- cancellations and repositions


def cancel(w, rid, **fields):
    w.write_record(f"world/disruptions/cancellations/{rid}.toml", {
        "added": "2027-02-27", "id": rid, "name": "A test cancellation", "start": "2027-03-01",
        "profiles": ["realistic"], **fields})


def arrives_in_time(model, date, on):
    """(repositions, depot visits, cancelled) of a date's walk, checking that every vehicle reaches the next trip's
    first stop by pull_out_s before its departure after a cancelled trip."""
    reps = depots = cancelled = 0
    for b in blocks(model, date):
        items = walk(model, b, date, on)
        after = False
        for k, it in enumerate(items):
            if isinstance(it, realtime.Run) and it.cancelled:
                cancelled += 1
                after = True
            elif isinstance(it, realtime.Run):
                if after and k and isinstance(items[k - 1], vehicle_day.Move):
                    m = items[k - 1]
                    assert m.arr <= it.x.dep[0] - b.pull_out, (b.block_id, m.kind)
                    reps += m.kind == vehicle_day.REPOSITION
                    depots += m.kind == vehicle_day.PULL_OUT
                after = False
    return reps, depots, cancelled


def test_after_a_cancelled_trip_the_vehicle_arrives_in_time_under_realistic(model):
    """A full weekday of route 3's cancellations: each gap is long enough to go back to the garage."""
    reps, depots, cancelled = arrives_in_time(model, TUESDAY, on_for(model, "realistic", TUESDAY))
    assert cancelled == 7 and reps == 0 and depots == 7


def test_after_a_cancelled_trip_the_vehicle_repositions_in_time(w):
    """Route 9's trips are short: a cancelled one leaves too short a gap for the garage, so the bus repositions."""
    cancel(w, "test-cancel", routes=["bus-9"], rate=0.3, services=["weekday"])
    assert w.problems() == []
    m = realtime.Model(schedule.build(world.load(w.root)))
    on = on_for(m, "test-cancel", MONDAY)
    reps, depots, cancelled = arrives_in_time(m, MONDAY, on)
    assert reps > 20 and cancelled > reps
    b, rep, nxt = next((b, it, items[k + 1]) for b in m.blocks["weekday"]
                       for items in [walk(m, b, MONDAY, on)] for k, it in enumerate(items)
                       if isinstance(it, vehicle_day.Move) and it.kind == vehicle_day.REPOSITION)
    assert rep.way.frm != rep.way.to and rep.way.to == nxt.x.trip.stop_times[0].stop.place
    for s in range(rep.dep, rep.arr, 5):
        v = m.vehicle_at(b, MONDAY, s, on)
        assert v.activity == realtime.DEADHEAD and v.move.kind == vehicle_day.REPOSITION and not v.in_service
    v = m.vehicle_at(b, MONDAY, rep.arr, on)
    assert v.activity in (realtime.LAID_OVER, realtime.WAITING) and v.trip.trip.trip_id == nxt.x.trip.trip_id


def test_a_walk_from_any_reset_gives_the_same_day(model):
    for profile, date in (("realistic", SLOW_MONDAY), ("realistic", TUESDAY), ("realistic", MONDAY)):
        on = on_for(model, profile, date)
        for b in blocks(model, date):
            full = list(model.runs(b, date, on))
            for k in on[0].bounds(model, b, on[1])[1]:
                assert list(model.runs(b, date, on, k)) == full[k:], (b.block_id, k)


def test_any_date_alone(model):
    fresh = realtime.Model(schedule.build(world.load(REPO)))
    b = next(b for b in model.blocks["weekday"] if b.block_id == "line/rail-r1/weekday/4")
    assert fresh.day(b, SLOW_MONDAY, "realistic") == model.day(b, SLOW_MONDAY, "realistic")
