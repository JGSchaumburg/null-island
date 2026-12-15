"""Dwell scatter (specs/behaviors/dwell-scatter.md), realistic and its dated entry, and the guarantees of
specs/behaviors/determinism.md#what-this-guarantees shown with a real factor.
"""
import calendar
import datetime
import hashlib
import math
import random
import shutil
import subprocess
import sys
import time
from collections import defaultdict

import pytest
from google.transit import gtfs_realtime_pb2 as rt

from conftest import REPO
from null_island import dwell_scatter, keyed_random, profiles, realtime, schedule, service, world
from test_realtime import decode, feed, off_shape, ts  # noqa: F401  (feed is a fixture)

STOPPED_AT = rt.VehiclePosition.STOPPED_AT
IN_TRANSIT_TO = rt.VehiclePosition.IN_TRANSIT_TO
MONDAY = datetime.date(2027, 3, 1).toordinal()
# A weekday and a weekend day, each period, and after midnight, all after realistic starts.
MOMENTS = ["2027-03-01T05:03:15", "2027-03-01T08:00:00", "2027-03-01T12:00:00", "2027-03-01T17:42:05",
           "2027-03-01T23:00:00", "2027-03-02T00:30:00", "2027-03-06T12:00:00", "2027-03-07T00:30:00"]


@pytest.fixture(scope="module")
def model():
    return realtime.Model(schedule.build(world.load(REPO)))


def feed_bytes(model, profile, moments=MOMENTS, seed=None, names=("vehicle-positions", "trip-updates")):
    if isinstance(profile, str):
        profile = profiles.parse(profile)
    return {(iso, n): realtime.feed(model, n, ts(iso), profile, seed) for iso in moments for n in names}


def day_runs(model, profile, seed, date=MONDAY, service_id="weekday"):
    p = realtime.Perturbation(profile, seed)
    on = (p, p.active(date))
    return [(b, list(model.runs(b, date, on))) for b in model.blocks[service_id]]


# -- the draws


VECTORS = [
    (0, "route/bus-7/weekday/0/073000", "20270301", 3, "bus", 1.0, 0.06397863608573662, -3.952960237661536, -4),
    (0, "route/bus-7/weekday/0/073000", "20270301", 4, "bus", 1.0, 0.8239738496615596, 12.372958955094283, 12),
    (1, "route/bus-7/weekday/0/073000", "20270301", 3, "bus", 1.0, 0.0542771561043639, -4.272406679542797, -4),
    (0, "route/bus-7/weekday/0/073000", "20270301", 4, "bus", 2.0, 0.8239738496615596, 24.745917910188567, 25),
    (0, "line/subway-v/weekday/0/073200", "20270301", 2, "subway", 1.0, 0.6509565706909921, 4.767061575837447, 5),
    (0, "line/rail-r1/weekday/0/073000", "20270301", 2, "rail", 1.0, 0.607376131392882, 6.635233053960484, 7),
    (0, "line/rail-r1/weekday/0/073000", "20270301", 2, "rail", 0.5, 0.607376131392882, 3.317616526980242, 3),
]


@pytest.mark.parametrize("row", VECTORS)
def test_vectors(row):
    seed, trip, date, seq, mode, scale, u0, x, delta = row
    u = keyed_random.uniform(seed, "dwell-scatter", trip, date, seq)
    assert u == u0
    assert keyed_random.Prefix(seed, "dwell-scatter", trip, date).uniforms(seq) == \
        keyed_random.uniforms(seed, "dwell-scatter", trip, date, seq)
    assert dwell_scatter.triangular(u, *dwell_scatter.bounds(mode, scale)) == x
    assert dwell_scatter.deviation(u, mode, scale) == delta


def test_the_subway_key_bytes():
    assert keyed_random.key(0, "dwell-scatter", "line/subway-v/weekday/0/073200", "20270301", 2).hex() == (
        "73000000136e756c6c2d69736c616e642f647261772f7631690000000000000000"
        "730000000d6477656c6c2d73636174746572"
        "730000001e6c696e652f7375627761792d762f7765656b6461792f302f303733323030"
        "73000000083230323730333031690000000000000002")


def test_the_distribution_bounds_and_skew():
    for mode, (lo, hi) in dwell_scatter.RANGE.items():
        assert lo < 0 < hi and hi == -3 * lo
        assert dwell_scatter.deviation(0.0, mode, 1.0) == lo
        assert dwell_scatter.deviation(1 - 2**-53, mode, 1.0) == hi
        assert dwell_scatter.deviation(-lo / (hi - lo), mode, 1.0) == 0
        assert dwell_scatter.deviation(0.3, mode, 0.0) == 0
        assert dwell_scatter.cap(type("X", (), {"mode": mode})(), {"scale": "1.5"}) == math.floor(1.5 * hi + 0.5)
    assert dwell_scatter.RANGE["subway"][1] - dwell_scatter.RANGE["subway"][0] < \
        dwell_scatter.RANGE["bus"][1] - dwell_scatter.RANGE["bus"][0]


def test_draws_use_exactly_the_key_fields(model):
    x = model.trip_times["route/bus-7/weekday/0/073000"]
    got = dwell_scatter.extra(x, "20270301", 0, {})
    assert got[0] == got[-1] == 0 and len(got) == len(x.arr)
    for i in range(1, len(x.arr) - 1):
        u = keyed_random.uniform(0, "dwell-scatter", x.trip.trip_id, "20270301", i + 1)
        assert got[i] == dwell_scatter.deviation(u, "bus", 1.0)


def test_the_worked_trip(model):
    """Route 7's 07:30 trip on 2027-03-01 under realistic: the deviations and how lateness carries."""
    runs = dict((r.x.trip.trip_id, r) for _, rs in day_runs(model, profiles.REALISTIC, 0) for r in rs)
    r = runs["route/bus-7/weekday/0/073000"]
    assert dwell_scatter.extra(r.x, "20270301", 0, {}) == (0, -4, -4, 12, 1, 5, 9, 14, -2, 0)
    assert r.late == (0, 0, 0, 12, 13, 18, 27, 41, 39, 39)


# -- statistics on a full day


ENVELOPE = {   # mean, 95th percentile, max, share on time within 60 s: (low, high)
    "subway": ((7, 15), (22, 40), (0, 90), (0.99, 1.0)),
    "rail": ((7, 15), (22, 40), (0, 90), (0.99, 1.0)),
    "bus": ((35, 55), (95, 145), (0, 330), (0.64, 0.80)),
}


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_a_full_weekday_is_in_the_envelope(model, seed):
    events = defaultdict(list)
    for b, runs in day_runs(model, profiles.REALISTIC, seed):
        prev = None
        for r in runs:
            x = r.x
            n = len(x.arr)
            for i in range(n):
                assert r.dep[i] >= x.dep[i], "no departure before its schedule"
                assert r.dep[i] >= r.arr[i], "no negative dwell"
                assert r.arr[i] >= x.arr[i]
                assert r.late[i] == r.dep[i] - x.dep[i] >= 0
            for i in range(1, n):
                assert r.arr[i] - r.dep[i - 1] == x.arr[i] - x.dep[i - 1], "running time is the schedule's"
            carry = 0 if prev is None else max(0, prev.late[-1] - (x.dep[0] - prev.x.arr[-1]))
            assert r.late[0] == carry
            assert r.dep[0] == max(x.dep[0], prev.arr[-1] if prev else x.dep[0])
            bound = dwell_scatter.cap(x, {}) * (n - 2)
            assert max(r.late) <= carry + bound, "lateness within its carry and its bound"
            events[x.mode].extend(r.late)
            prev = r
    for mode, (mean, p95, mx, ontime) in ENVELOPE.items():
        v = sorted(events[mode])
        got = (sum(v) / len(v), v[int(0.95 * len(v))], v[-1], sum(1 for e in v if e <= 60) / len(v))
        for g, (lo, hi) in zip(got, (mean, p95, mx, ontime)):
            assert lo <= g <= hi, (mode, seed, got)


def test_scale_zero_is_the_baseline(model):
    assert feed_bytes(model, "dwell-scatter:scale=0") == feed_bytes(model, "baseline")


def test_scale_widens_the_scatter(model):
    def mean_late(text):
        lates = [e for _, rs in day_runs(model, profiles.parse(text), 0) for r in rs for e in r.late]
        return sum(lates) / len(lates)
    assert mean_late("dwell-scatter:scale=0.5") < mean_late("dwell-scatter") < mean_late("dwell-scatter:scale=2")


# -- the feeds under realistic


def every_15_minutes():
    t0 = ts("2027-03-01T04:30:00")
    return [t0 + k * 900 for k in range(0, 4 * 22)]


@pytest.fixture(scope="module")
def sweep(model):
    """VehiclePositions and TripUpdates under realistic every 15 minutes of a weekday."""
    return [(t, decode(realtime.feed(model, "vehicle-positions", t, profiles.REALISTIC)),
             decode(realtime.feed(model, "trip-updates", t, profiles.REALISTIC))) for t in every_15_minutes()]


def test_predictions_are_monotonic_and_not_in_the_past(sweep):
    late = 0
    for t, _, tu in sweep:
        for e in tu.entity:
            u = e.trip_update
            if u.trip.schedule_relationship == rt.TripDescriptor.CANCELED:
                # realistic's route 3 operator shortage from 2026-12-15 (tests/test_cancellations.py): no times.
                assert e.id.startswith("route/bus-3/") and not u.stop_time_update and not u.HasField("delay")
                continue
            times = []
            for s in u.stop_time_update:
                times += [s.arrival.time, s.departure.time]
                assert s.departure.time >= t and s.departure.delay == u.delay
                assert s.schedule_relationship == rt.TripUpdate.StopTimeUpdate.SCHEDULED
            assert times == sorted(times), e.id
            assert u.delay >= 0 and u.trip.schedule_relationship == rt.TripDescriptor.SCHEDULED
            late += u.delay > 0
    assert late > 100, "realistic has late trips"


def test_vehicles_are_on_their_shapes(sweep, feed):
    for t, vp, _ in sweep:
        for e in vp.entity:
            v = e.vehicle
            shape = feed["trips"][v.trip.trip_id]["shape_id"]
            assert off_shape(feed, shape, v.position.longitude, v.position.latitude) < 0.05


def test_every_realtime_id_is_in_the_schedule(model, sweep, feed):
    for t, vp, tu in sweep:
        for e in vp.entity:
            v = e.vehicle
            trip = feed["trips"][v.trip.trip_id]
            assert v.trip.route_id == trip["route_id"] and v.stop_id in feed["stops"]
            block = model.trip_times[v.trip.trip_id].block
            date = datetime.date(int(v.trip.start_date[:4]), int(v.trip.start_date[4:6]), int(v.trip.start_date[6:]))
            assert (e.id, v.vehicle.label) == model.unit(block, date.toordinal()) and e.id == v.vehicle.id
            assert v.trip.start_time == feed["stop_times"][v.trip.trip_id][0]["departure_time"]
        for e in tu.entity:
            u = e.trip_update
            rows = feed["stop_times"][u.trip.trip_id]
            assert u.trip.route_id == feed["trips"][u.trip.trip_id]["route_id"]
            for s in u.stop_time_update:
                assert s.stop_id == rows[s.stop_sequence - 1]["stop_id"]


def test_trip_updates_and_vehicles_agree(sweep):
    checked = 0
    for t, vp, tu in sweep:
        updates = {(e.trip_update.trip.trip_id, e.trip_update.trip.start_date): e.trip_update for e in tu.entity}
        for e in vp.entity:
            v = e.vehicle
            u = updates[(v.trip.trip_id, v.trip.start_date)]
            assert u.vehicle.id == v.vehicle.id
            first = u.stop_time_update[0]
            # In transit to k+1: updates start at k+1. Stopped at k: at k. Waiting: at the first stop.
            assert first.stop_sequence == v.current_stop_sequence
            if v.current_status == STOPPED_AT and v.current_stop_sequence > 1:
                assert first.arrival.time <= t < first.departure.time or first.departure.time == t
            checked += 1
    assert checked > 1000


def test_vehicle_positions_follow_the_actual_times(model):
    """Each vehicle in the feed is where its actual timeline puts it, by the position table."""
    t = ts("2027-03-01T08:00:00")
    s = t - realtime.day_midnight(MONDAY)
    vp = {e.id: e.vehicle for e in decode(realtime.feed(model, "vehicle-positions", t, profiles.REALISTIC)).entity}
    moved = 0
    for b, runs in day_runs(model, profiles.REALISTIC, 0):
        run = next((r for r in runs if r.arr[-1] > s), None)
        unit_id = model.unit(b, MONDAY)[0]
        if run is None or unit_id not in vp:
            continue
        v = vp[unit_id]
        assert v.trip.trip_id == run.x.trip.trip_id
        x = run.x
        if s < run.dep[0]:
            assert (v.current_status, v.current_stop_sequence) == (STOPPED_AT, 1)
            continue
        i = max(k for k in range(len(x.arr)) if run.arr[k] <= s)
        if s < run.dep[i]:
            assert (v.current_status, v.current_stop_sequence) == (STOPPED_AT, i + 1)
        else:
            assert (v.current_status, v.current_stop_sequence) == (IN_TRANSIT_TO, i + 2)
            assert v.position.speed == pytest.approx((x.dist[i + 1] - x.dist[i]) / (x.arr[i + 1] - x.dep[i]), abs=1e-4)
        moved += run.late[max(i - 1, 0)] > 0
    assert moved > 5


def test_predictions_project_current_lateness(model):
    """In transit, the next arrival is exact; later stops use the scheduled dwell, so they can be wrong."""
    t0 = ts("2027-03-01T08:00:00")
    midnight = realtime.day_midnight(MONDAY)
    actual = {r.x.trip.trip_id: r for _, rs in day_runs(model, profiles.REALISTIC, 0) for r in rs}
    vp = decode(realtime.feed(model, "vehicle-positions", t0, profiles.REALISTIC))
    tu = {e.trip_update.trip.trip_id: e.trip_update
          for e in decode(realtime.feed(model, "trip-updates", t0, profiles.REALISTIC)).entity}
    exact = wrong = 0
    for e in vp.entity:
        v = e.vehicle
        if v.current_status != IN_TRANSIT_TO or v.trip.start_date != "20270301":
            continue
        r, u = actual[v.trip.trip_id], tu[v.trip.trip_id]
        first = u.stop_time_update[0]
        assert first.arrival.time == midnight + r.arr[first.stop_sequence - 1]
        exact += 1
        last = u.stop_time_update[-1]
        wrong += last.arrival.time != midnight + r.arr[last.stop_sequence - 1]
    assert exact > 20 and wrong > 5


def test_a_long_dwell_pushes_the_predicted_departure_to_now(model):
    """A vehicle stopped longer than scheduled has its departure predicted at t, every step, until it leaves."""
    midnight = realtime.day_midnight(MONDAY)
    for b, runs in day_runs(model, profiles.REALISTIC, 0):
        for r in runs:
            x = r.x
            for i in range(1, len(x.arr) - 1):
                if r.dep[i] - r.arr[i] > x.dep[i] - x.arr[i] + 10 and r.dep[i] > x.dep[i] + 10:
                    s = r.dep[i] - 5 - (r.dep[i] - 5) % 5
                    if s < max(x.dep[i], r.arr[i] + x.dep[i] - x.arr[i]):
                        continue
                    t = midnight + s
                    tu = decode(realtime.feed(model, "trip-updates", t, profiles.REALISTIC))
                    u = next(e.trip_update for e in tu.entity if e.trip_update.trip.trip_id == x.trip.trip_id
                             and e.trip_update.trip.start_date == "20270301")
                    first = u.stop_time_update[0]
                    assert first.stop_sequence == i + 1 and first.departure.time == t
                    assert first.arrival.time == midnight + r.arr[i]
                    return
    pytest.fail("no long dwell found")


@pytest.mark.parametrize("profile", ["baseline", "realistic"])
def test_every_vehicle_runs_its_last_stretch_into_the_terminal(model, profile):
    """For every trip of a weekday, every route and direction, sampled at each update step from its last
    intermediate departure to just after its arrival: the vehicle is in the feed on that trip the whole
    way, never goes back along the shape, and at its arrival stands at the terminal, on its next trip or
    out of the feed. The actual timeline decides, so a late vehicle stays on its trip until it arrives."""
    p = profiles.parse(profile)
    on = None
    if p.entries:
        pert = realtime.Perturbation(p, p.pinned_seed)
        on = (pert, pert.active(MONDAY))
    seen = set()
    late = 0
    for b in model.blocks["weekday"]:
        for run in model.runs(b, MONDAY, on):
            x = run.x
            n = len(x.arr)
            seen.add((x.trip.route_id, x.trip.direction_id))
            late += run.arr[-1] > x.arr[-1]
            first = -(-run.dep[n - 2] // realtime.STEP) * realtime.STEP
            last = None
            for s in range(first, run.arr[-1], realtime.STEP):
                v = model.vehicle_at(b, MONDAY, s, on)
                assert v.in_service and v.trip is x, (x.trip.trip_id, s, v.activity)
                assert v.stop == n - 1 and v.dist <= x.dist[-1]
                assert last is None or v.dist >= last, (x.trip.trip_id, s)
                last = v.dist
            end = realtime.point_along(x.trip.pattern, x.dist[-1])
            v = model.vehicle_at(b, MONDAY, run.arr[-1], on)
            if v.in_service:
                assert v.trip is not x and v.stop == 0
                assert math.hypot(v.lon - end[0], v.lat - end[1]) * 111320 < 1, x.trip.trip_id
    routes = {(x.trip.route_id, x.trip.direction_id) for x in model.times["weekday"]}
    assert seen == routes and len(routes) > 20
    assert (late > 100) == bool(on)


# -- realistic and its dated entry


def test_realistic_before_its_start_is_the_baseline(model):
    before = ["2026-12-12T08:00:00", "2026-12-12T23:30:00", "2026-12-13T00:30:00", "2026-12-13T04:00:00"]
    assert feed_bytes(model, "realistic", before) == feed_bytes(model, "baseline", before)
    # 2026-12-13T00:30 is service date 2026-12-12 (a Saturday): its trips after midnight run as scheduled.
    vp = decode(realtime.feed(model, "vehicle-positions", ts("2026-12-13T00:30:00"), profiles.REALISTIC))
    assert vp.entity and {e.vehicle.trip.start_date for e in vp.entity} == {"20261212"}


def test_realistic_from_its_start_is_not(model):
    # realistic is dwell scatter from 2026-12-13, and from 2026-12-14 also its disruption records
    # (specs/behaviors/disruption.md#how-profiles-pick-factors): the slow zone ends on 2027-02-01.
    now = {"2026-12-13T12:00:00": "dwell-scatter",
           "2026-12-14T08:00:00": "bus-7-west-congestion,dwell-scatter,r1-slow-zone",
           "2027-03-01T08:00:00": "bus-7-west-congestion,dwell-scatter"}
    for iso, same in now.items():
        assert feed_bytes(model, "realistic", [iso]) != feed_bytes(model, "baseline", [iso]), iso
        assert feed_bytes(model, "realistic", [iso]) == feed_bytes(model, profiles.parse(same, model.factors), [iso])
    # After midnight, trips of the start date's service run with the factor: some are late.
    t = ts("2026-12-14T00:30:00")
    tu = decode(realtime.feed(model, "trip-updates", t, profiles.REALISTIC))
    dates = {e.trip_update.trip.start_date for e in tu.entity}
    assert "20261213" in dates
    assert any(e.trip_update.delay > 0 for e in tu.entity if e.trip_update.trip.start_date == "20261213")


def test_an_end_turns_the_factor_off(model):
    windowed = profiles.named("windowed", (profiles.Entry("dwell-scatter", (), "2027-03-01", "2027-03-02"),))
    later = profiles.named("later", (
        profiles.Entry("dwell-scatter", (), "2027-03-01", "2027-03-02"),
        profiles.Entry("dwell-scatter", (("scale", "2"),), "2027-03-02"),
    ))
    on = ["2027-03-01T08:00:00", "2027-03-01T23:00:00"]
    off = ["2027-02-28T12:00:00", "2027-03-02T08:00:00"]
    assert feed_bytes(model, windowed, on) == feed_bytes(model, "dwell-scatter", on)
    assert feed_bytes(model, windowed, off) == feed_bytes(model, "baseline", off)
    # 00:30 on the end date is still the last service date inside the window.
    assert feed_bytes(model, windowed, ["2027-03-02T00:30:00"]) == feed_bytes(model, "dwell-scatter", ["2027-03-02T00:30:00"])
    # A second entry with other settings takes over at its start.
    assert feed_bytes(model, later, on) == feed_bytes(model, "dwell-scatter", on)
    assert feed_bytes(model, later, ["2027-03-02T08:00:00"]) == feed_bytes(model, "dwell-scatter:scale=2", ["2027-03-02T08:00:00"])


# -- the guarantees of determinism.md


class Holdups:
    """A factor that exists only in these tests: up to 20 s more dwell at each stop of route 1."""

    @staticmethod
    def extra(x, date, seed, settings):
        out = [0] * len(x.arr)
        if x.trip.route_id == "route/bus-1":
            for i in range(1, len(x.arr) - 1):
                out[i] = math.floor(20 * keyed_random.uniform(seed, "test-holdups", x.trip.trip_id, date, i + 1))
        return tuple(out)

    @staticmethod
    def cap(x, settings):
        return 20 if x.trip.route_id == "route/bus-1" else 0


@pytest.fixture
def holdups(monkeypatch):
    monkeypatch.setitem(profiles.FACTORS, "test-holdups", profiles.Factor("test-holdups", (), Holdups))


def entities(model, profile, iso, seed=None, keep=lambda e: True):
    out = {}
    for name in ("vehicle-positions", "trip-updates"):
        for e in decode(realtime.feed(model, name, ts(iso), profiles.parse(profile), seed)).entity:
            if keep(e):
                out[(name, e.id)] = e.SerializeToString(deterministic=True)
    return out


def not_route_1(e):
    trip = e.vehicle.trip if e.HasField("vehicle") else e.trip_update.trip
    return trip.route_id != "route/bus-1"


def test_factors_are_independent(model, holdups):
    # The draws of dwell scatter are the same whatever else is in the profile.
    one = realtime.Perturbation(profiles.parse("dwell-scatter"), 0)
    two = realtime.Perturbation(profiles.parse("test-holdups,dwell-scatter"), 0)
    for x in list(model.trip_times.values())[::37]:
        assert one.parts[0][1].extra(x, "20270301", 0, {}) == dwell_scatter.extra(x, "20270301", 0, {})
        k = next(i for i, p in enumerate(two.parts) if p[0].factor == "dwell-scatter")
        assert two.parts[k][1].extra(x, "20270301", two.parts[k][3], two.parts[k][2]) == \
            dwell_scatter.extra(x, "20270301", 0, {})
    assert profiles.parse("test-holdups,dwell-scatter") == profiles.parse("dwell-scatter,test-holdups")
    for iso in ("2027-03-01T08:00:00", "2027-03-01T17:42:05"):
        alone = entities(model, "dwell-scatter", iso, keep=not_route_1)
        both = entities(model, "dwell-scatter,test-holdups", iso, keep=not_route_1)
        other = entities(model, "test-holdups,dwell-scatter", iso, keep=not_route_1)
        assert alone == both == other and len(alone) > 50
        # Route 1 itself does change.
        assert entities(model, "dwell-scatter", iso) != entities(model, "dwell-scatter,test-holdups", iso)


def test_entities_are_independent(model, w):
    """Removing route 8 from a copy of the world changes no other trip's draws, times or feed entities."""
    w.remove("world/transit/routes/bus-8.toml")
    shutil.rmtree(w.path("world/transit/route-stops/bus-8"))
    w.remove_feature("world/alignments.geojson", "route/bus-8")
    smaller = realtime.Model(schedule.build(world.load(w.root)))
    assert not any(k.startswith("route/bus-8/") for k in smaller.trip_times)
    assert len(smaller.trip_times) < len(model.trip_times)
    for trip_id, x in smaller.trip_times.items():
        assert dwell_scatter.extra(x, "20270301", 0, {}) == dwell_scatter.extra(model.trip_times[trip_id], "20270301", 0, {})
    full = {r.x.trip.trip_id: r.late for _, rs in day_runs(model, profiles.REALISTIC, 0) for r in rs}
    part = {r.x.trip.trip_id: r.late for _, rs in day_runs(smaller, profiles.REALISTIC, 0) for r in rs}
    assert all(full[k] == v for k, v in part.items())

    def not_route_8(e):
        trip = e.vehicle.trip if e.HasField("vehicle") else e.trip_update.trip
        return trip.route_id != "route/bus-8"
    for iso in ("2027-03-01T08:00:00", "2027-03-01T23:00:00"):
        assert entities(model, "realistic", iso, keep=not_route_8) == entities(smaller, "realistic", iso)


DIGEST = """
import hashlib, sys
from null_island import profiles, realtime, schedule, world
m = realtime.Model(schedule.build(world.load(sys.argv[1])))
h = hashlib.sha256()
for t in map(int, sys.argv[3:]):
    for name in realtime.FEEDS:
        h.update(realtime.feed(m, name, t, profiles.parse(sys.argv[2])))
print(h.hexdigest())
"""


def digest_here(model, profile, moments):
    h = hashlib.sha256()
    for t in moments:
        for name in realtime.FEEDS:
            h.update(realtime.feed(model, name, t, profiles.parse(profile)))
    return h.hexdigest()


def test_random_access_and_two_processes(model):
    """A moment gives the same bytes computed alone in a fresh process, after a sweep, and in any order."""
    moments = [ts(iso) for iso in MOMENTS]
    want = digest_here(model, "realistic", moments)
    shuffled = list(moments)
    random.Random(3).shuffle(shuffled)
    fresh = realtime.Model(schedule.build(world.load(REPO)))
    for t in range(moments[1] - 3600, moments[1], 300):          # a sweep of earlier moments first
        realtime.feed(fresh, "vehicle-positions", t, profiles.REALISTIC)
    got = {t: [realtime.feed(fresh, n, t, profiles.REALISTIC) for n in realtime.FEEDS] for t in shuffled}
    h = hashlib.sha256()
    for t in moments:
        for b in got[t]:
            h.update(b)
    assert h.hexdigest() == want
    run = [sys.executable, "-c", DIGEST, str(REPO), "realistic"]
    one = subprocess.run(run + [str(t) for t in moments], capture_output=True, text=True, check=True,
                         env={"PYTHONHASHSEED": "1"})
    two = subprocess.run(run + [str(t) for t in reversed(moments)], capture_output=True, text=True, check=True,
                         env={"PYTHONHASHSEED": "2"})
    alone = subprocess.run(run + [str(moments[4])], capture_output=True, text=True, check=True)
    assert one.stdout.strip() == want
    assert two.stdout.strip() == digest_here(model, "realistic", list(reversed(moments)))
    assert alone.stdout.strip() == digest_here(model, "realistic", [moments[4]])


def test_a_service_restart_gives_the_same_bytes():
    from starlette.testclient import TestClient
    paths = ["/gtfs-rt/vehicle-positions?at=2027-03-01T08:00:00Z", "/gtfs-rt/trip-updates?at=2027-03-01T23:00:00Z",
             "/p/realistic/gtfs-rt/trip-updates?at=2027-03-01T08:00:00Z&seed=9"]
    first = TestClient(service.create_app(REPO))
    a = {p: first.get(p).content for p in paths}
    second = TestClient(service.create_app(REPO))
    b = {p: second.get(p).content for p in reversed(paths)}
    assert a == b


def test_seeds(model, holdups):
    same = feed_bytes(model, "realistic", seed=0)
    assert same == feed_bytes(model, "realistic")
    assert feed_bytes(model, "realistic", seed=5) != same
    # The factor seed override equal to the request's seed is no override.
    assert feed_bytes(model, "dwell-scatter:seed=0", seed=0) == feed_bytes(model, "dwell-scatter", seed=0)
    assert feed_bytes(model, "dwell-scatter:seed=5", seed=0) == feed_bytes(model, "dwell-scatter", seed=5)
    # Another factor seed re-rolls only that factor: the other factor's draws stay.
    p = realtime.Perturbation(profiles.parse("dwell-scatter:seed=5,test-holdups"), 0)
    seeds = {part[0].factor: part[3] for part in p.parts}
    assert seeds == {"dwell-scatter": 5, "test-holdups": 0}
    x = model.trip_times["route/bus-1/weekday/0/070000"]
    q = realtime.Perturbation(profiles.parse("dwell-scatter,test-holdups"), 0)
    assert p.extra(x, "20270301", (1,)) == q.extra(x, "20270301", (1,))      # test-holdups alone
    assert p.extra(x, "20270301", (0,)) != q.extra(x, "20270301", (0,))      # dwell-scatter re-rolled


def test_the_lookback_covers_any_lateness(model):
    """Even every draw at its cap at the widest scale cannot keep a vehicle out for a whole extra day."""
    p = realtime.Perturbation(profiles.parse("dwell-scatter:scale=2"), 0)
    every = tuple(range(len(p.parts)))
    latest = max(b.end + p.bounds(model, b, every)[0] for bs in model.blocks.values() for b in bs)
    assert latest < (model.back + 1) * realtime.DAY


def test_a_peak_request_is_fast(model):
    """Measured about 60 ms (VehiclePositions) and 90 ms (TripUpdates) under realistic at 08:00, against 9 and
    31 ms under baseline. The bound is generous so a slow runner passes."""
    t = ts("2027-03-01T08:00:00")
    for name in ("vehicle-positions", "trip-updates"):
        start = time.perf_counter()
        realtime.feed(model, name, t, profiles.REALISTIC)
        assert time.perf_counter() - start < 2.0, name
