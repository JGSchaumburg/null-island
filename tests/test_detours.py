"""Detours as GTFS Realtime trip modifications (specs/behaviors/disruption.md#detours): the record, which trips,
the modified trip, the timeline and positions, the TripModifications, Shape and both TripUpdates, the alert,
composition, windows and validation, with the committed record of realistic and records written in tests.
"""
import datetime
import json
import math
import subprocess

import pytest
from google.transit import gtfs_realtime_pb2 as rt
from shapely.geometry import LineString, Point

from conftest import MAP, REPO
from null_island import detours, dwell_scatter, profiles, realtime, schedule, world
from test_realtime import JS, JS_VERSION, decode, ts

DETOUR, ALERT = "bus-7-east-4th-closure", "bus-7-east-4th-closure-alert"
ROUTE = "route/bus-7"
THURSDAY = datetime.date(2026, 12, 17).toordinal()
MOMENT = "2026-12-17T10:05:00"          # route 7 bus #2 is on East 6th Avenue, on the detour
SHAPE_ID = f"{ROUTE}/0/{DETOUR}"
TM_ID = f"{DETOUR}/0"
PATH = [(0.00719, -0.00719), (0.00719, -0.00359), (0.01078, -0.00359), (0.01078, 0.00359), (0.00719, 0.00359),
        (0.00719, 0.00719)]
M = 111_320
SKIPPED = rt.TripUpdate.StopTimeUpdate.SKIPPED
SCHEDULED = rt.TripUpdate.StopTimeUpdate.SCHEDULED
IN_TRANSIT_TO = rt.VehiclePosition.IN_TRANSIT_TO


@pytest.fixture(scope="module")
def model():
    return realtime.Model(schedule.build(world.load(REPO)))


def parse(model, text):
    return profiles.parse(text, model.factors)


def on_for(model, profile, date=THURSDAY, seed=0):
    p = model.perturbation(parse(model, profile) if isinstance(profile, str) else profile, seed)
    return (p, p.active(date)) if p is not None and p.active(date) else None


def runs_of(model, profile, route_id=ROUTE, date=THURSDAY, service_id="weekday"):
    on = on_for(model, profile, date)
    return [(b, r) for b in model.blocks[service_id] if b.trips[0].route_id == route_id
            for r in model.runs(b, date, on)]


def feed(model, name, iso, profile=profiles.REALISTIC):
    if isinstance(profile, str):
        profile = parse(model, profile)
    return decode(realtime.feed(model, name, ts(iso), profile))


def kind(e):
    return next(f.name for f, _ in e.ListFields() if f.name not in ("id", "is_deleted"))


def metres(points):
    return LineString([(x * M, y * M) for x, y in points])


def off(line, lon, lat):
    return line.distance(Point(lon * M, lat * M))


# -- the encoded polyline


def test_the_polyline_algorithm_example():
    # Google's own example, in (lon, lat) order.
    pts = [(-120.2, 38.5), (-120.95, 40.7), (-126.453, 43.252)]
    assert detours.encode_polyline(pts) == "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
    assert detours.decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@") == pts
    assert detours.encode_polyline([(0.00001, -0.00001), (0.00001, -0.00001), (0, 0)]) == detours.encode_polyline(
        [(0.00001, -0.00001), (0, 0)])


def test_the_shape_decodes_to_the_modified_shape(model):
    shapes = [e.shape for e in feed(model, "trip-updates", MOMENT).entity if kind(e) == "shape"]
    assert [s.shape_id for s in shapes] == [SHAPE_ID]
    got = detours.decode_polyline(shapes[0].encoded_polyline)
    plan = model.disruptions.impls[DETOUR].plan(model.trip_times["route/bus-7/weekday/0/100000"].trip.pattern)
    want = [p for k, p in enumerate(plan.shape.shape) if k == 0 or p != plan.shape.shape[k - 1]]
    assert len(got) == len(want)
    assert max(math.dist(a, b) * M for a, b in zip(got, want)) < 1
    # The whole trip: the loop from its first stop, out along the path, back at its last stop.
    line = metres(got)
    for p in PATH:
        assert off(line, *p) < 1
    assert metres(got).length == pytest.approx(plan.shape.shape_dist[-1], abs=2)


# -- the record and which trips


def test_the_record_is_what_the_spec_says(model):
    r = model.disruptions.detours[DETOUR]
    assert (r.added, r.start, r.end, r.route, r.direction, r.leave, r.rejoin, r.delay, r.replacements) == (
        "2026-12-13", "2026-12-16", "2026-12-23", ROUTE, None, "bus-0089", "bus-0083", 120, ())
    assert list(r.path) == PATH
    assert r.window.profiles == ("realistic",) and r.services is None and r.periods is None
    assert model.disruptions.alerts[ALERT].attach == DETOUR


def test_every_route_7_trip_is_detoured_and_no_other(model):
    impl = model.disruptions.impls[DETOUR]
    for sid in ("weekday", "weekend"):
        for x in model.times[sid]:
            assert impl.applies(x) == (x.trip.route_id == ROUTE)


def test_selectors(w):
    # Direction, services and periods narrow the trips, by the scheduled departure from the leave stop.
    w.write_record("world/disruptions/detours/test-detour.toml", detour_record(
        route="bus-3", leave="bus-0040", rejoin="bus-0043", direction=1, services=["weekday"], periods=["midday"],
        path=[[-0.02229, -0.00435], [-0.02101, -0.0087], [-0.01674, -0.01674]]))
    m = realtime.Model(schedule.build(world.load(w.root)))
    impl = m.disruptions.impls["test-detour"]
    got = {x.trip.trip_id for sid in m.times for x in m.times[sid] if impl.applies(x)}
    want = set()
    for x in m.times["weekday"]:
        if x.trip.route_id == "route/bus-3" and x.trip.direction_id == 1:
            i = [st.stop.place for st in x.trip.stop_times].index("stop/bus-0043")
            if 9 * 3600 + 1800 <= x.dep[i] < 15 * 3600 + 1800:
                want.add(x.trip.trip_id)
    assert got == want and want


# -- the modified trip


def test_the_modified_trip(model):
    x = model.trip_times["route/bus-7/weekday/0/100000"]
    y = model.disruptions.impls[DETOUR].modified(x, lambda **kw: realtime.TripTimes(x.trip, x.block, mode=x.mode, **kw))
    places = [st.stop.place for st in x.trip.stop_times]
    assert [s.place for s in y.stops] == places[:7] + places[9:]
    assert y.orig == (0, 1, 2, 3, 4, 5, 6, 9)
    assert y.arr == x.arr[:7] + (x.arr[9] + 120,) and y.dep == x.dep[:7] + (x.dep[9] + 120,)
    assert y.dist[:7] == x.dist[:7]
    # The last stop is further along: the path is 800 m longer than East 4th Avenue between the corners.
    assert y.dist[7] == pytest.approx(x.dist[9] + 2400.1 - 1600.8, abs=0.2)
    assert y.mod.rejoin == 7 and y.mod.plan.first == 6 and y.mod.plan.last == 9
    assert [s.stop_id for s in y.mod.plan.not_served] == ["stop/bus-0090", "stop/bus-0091"]


# -- the timeline and positions


def test_the_detour_alone_runs_the_modified_schedule(model):
    for _, r in runs_of(model, DETOUR):
        assert r.x.mod is not None and r.x.base.trip is r.x.trip
        assert r.dep[6] == r.x.dep[6] and r.arr[7] == r.x.base.arr[9] + 120 + r.late[0]


def test_positions_lie_on_the_path_and_far_from_the_scheduled_shape(model):
    on = on_for(model, "realistic")
    path = metres(PATH)
    sched = metres(model.trip_times["route/bus-7/weekday/0/100000"].trip.pattern.shape)
    far, checked = 0.0, 0
    for block in model.blocks["weekday"]:
        if block.trips[0].route_id != ROUTE:
            continue
        runs = list(model.runs(block, THURSDAY, on))
        for r in runs[10:14]:
            for s in range(-(-r.dep[6] // 5) * 5, r.arr[7], 5):
                v = model.vehicle_at(block, THURSDAY, s, on)
                assert v.trip is r.x and v.status == IN_TRANSIT_TO and v.stop == 7
                assert off(path, v.lon, v.lat) < 1
                far = max(far, off(sched, v.lon, v.lat))
                checked += 1
    assert checked > 300 and 390 < far < 410


def test_the_feed_position_is_on_the_path_and_agrees_with_the_updates(model):
    st = model.state(ts(MOMENT), profiles.REALISTIC)
    vp = [e.vehicle for e in realtime.vehicle_positions(model, st).entity if e.vehicle.trip.route_id == ROUTE]
    tu = {e.id: e.trip_update for e in realtime.trip_updates(model, st).entity if kind(e) == "trip_update"}
    on_path = 0
    for v in vp:
        fallback = tu[f"{v.trip.trip_id}@{v.trip.start_date}"]
        modified = tu[f"{v.trip.trip_id}@{v.trip.start_date}/{DETOUR}"]
        assert v.trip.trip_id and not v.trip.HasField("modified_trip")
        assert fallback.stop_time_update[0].stop_sequence == v.current_stop_sequence
        assert fallback.vehicle.id == modified.vehicle.id == v.vehicle.id
        if off(metres(PATH), v.position.longitude, v.position.latitude) < 3 and v.current_status == IN_TRANSIT_TO \
                and v.current_stop_sequence == 10:
            on_path += 1
            assert off(metres(model.trip_times[v.trip.trip_id].trip.pattern.shape),
                       v.position.longitude, v.position.latitude) > 200
            # The rejoin arrival is the same instant in both updates, and the vehicle covers the rest of the
            # path in exactly the time left.
            assert fallback.stop_time_update[0].arrival.time == modified.stop_time_update[0].arrival.time
            t = ts(MOMENT)
            left = v.position.speed * (fallback.stop_time_update[0].arrival.time - t)
            x = model.trip_times[v.trip.trip_id]
            y = next(r.x for _, r in runs_of(model, "realistic") if r.x.trip is x.trip)
            here = next(p for p in st.trips if p.trip is y)
            assert left == pytest.approx(y.dist[7] - here.vehicle.dist, abs=0.5)
    assert on_path == 1


# -- the feeds


def test_the_trip_modifications_entity(model):
    tu = feed(model, "trip-updates", MOMENT)
    (e,) = [e for e in tu.entity if kind(e) == "trip_modifications"]
    assert e.id == TM_ID
    tm = e.trip_modifications
    (sel,) = tm.selected_trips
    assert sel.shape_id == SHAPE_ID
    assert list(sel.trip_ids) == sorted(list(sel.trip_ids), key=str.encode)
    assert set(sel.trip_ids) == {x.trip.trip_id for sid in ("weekday", "weekend") for x in model.times[sid]
                                  if x.trip.route_id == ROUTE}
    # From Wednesday, the day before (whose blocks can still run), to the end of the window: never more than a
    # week ahead.
    assert list(tm.service_dates) == ["20261216", "20261217", "20261218", "20261219", "20261220", "20261221",
                                      "20261222"]
    assert not tm.start_times
    (m,) = tm.modifications
    assert (m.start_stop_selector.stop_sequence, m.start_stop_selector.stop_id) == (8, "stop/bus-0090")
    assert (m.end_stop_selector.stop_sequence, m.end_stop_selector.stop_id) == (9, "stop/bus-0091")
    assert m.propagated_modification_delay == 120 and not m.replacement_stops
    assert m.service_alert_id == ALERT
    assert m.last_modified_time == ts("2026-12-13T00:00:00")
    # The schedule's stop_times agree with the selectors.
    x = model.trip_times["route/bus-7/weekday/0/100000"]
    assert x.trip.stop_times[7].stop.stop_id == "stop/bus-0090" and x.trip.stop_times[8].stop.stop_id == "stop/bus-0091"


def test_the_shape_id_is_not_a_schedule_shape(model):
    assert SHAPE_ID not in {p.shape_id for r in model.schedule.routes for p in r.patterns}


def test_the_modified_trip_update(model):
    tu = {e.id: e.trip_update for e in feed(model, "trip-updates", MOMENT).entity if kind(e) == "trip_update"}
    mods = {k: u for k, u in tu.items() if u.trip.HasField("modified_trip")}
    assert len(mods) == 6
    for k, u in mods.items():
        d = u.trip
        for f in ("trip_id", "route_id", "direction_id", "start_time", "start_date"):
            assert not d.HasField(f), f
        assert d.schedule_relationship == rt.TripDescriptor.SCHEDULED
        assert d.modified_trip.modifications_id == TM_ID
        assert k == f"{d.modified_trip.affected_trip_id}@{d.modified_trip.start_date}/{DETOUR}"
        assert d.modified_trip.start_date == "20261217" and not d.modified_trip.HasField("start_time")
        seqs = [s.stop_sequence for s in u.stop_time_update]
        assert seqs == list(range(seqs[0], 9)) and seqs[-1] == 8
        ids = [s.stop_id for s in u.stop_time_update]
        assert "stop/bus-0090" not in ids and "stop/bus-0091" not in ids
        x = model.trip_times[d.modified_trip.affected_trip_id]
        midnight = realtime.day_midnight(THURSDAY)
        last = u.stop_time_update[-1]
        assert last.stop_id == "stop/bus-0083"
        assert last.arrival.time - last.arrival.delay == midnight + x.arr[9] + 120     # against the modified schedule
        assert all(s.schedule_relationship == SCHEDULED for s in u.stop_time_update)


def test_the_fallback_update(model):
    tu = {e.id: e.trip_update for e in feed(model, "trip-updates", MOMENT).entity if kind(e) == "trip_update"}
    seen_skipped = 0
    for k, u in tu.items():
        if u.trip.route_id != ROUTE or u.trip.schedule_relationship == rt.TripDescriptor.CANCELED:
            continue
        mod = tu[f"{k}/{DETOUR}"]
        x = model.trip_times[u.trip.trip_id]
        midnight = realtime.day_midnight(THURSDAY)
        by_seq = {s.stop_sequence: s for s in mod.stop_time_update}
        for s in u.stop_time_update:
            if s.stop_id in ("stop/bus-0090", "stop/bus-0091"):
                assert s.schedule_relationship == SKIPPED and not s.HasField("arrival") and not s.HasField("departure")
                seen_skipped += 1
                continue
            i = s.stop_sequence - 1
            m = by_seq[s.stop_sequence if s.stop_sequence <= 7 else s.stop_sequence - 2]    # renumbered
            assert m.stop_id == s.stop_id
            assert (s.arrival.time, s.departure.time) == (m.arrival.time, m.departure.time)
            assert s.arrival.delay == s.arrival.time - midnight - x.arr[i]                 # against the original schedule
        # The stops not served are listed until the vehicle leaves East 4th Avenue.
        departed_leave = mod.stop_time_update[0].stop_sequence > 7
        assert any(s.schedule_relationship == SKIPPED for s in u.stop_time_update) != departed_leave
        assert u.delay == mod.delay + (120 if departed_leave else 0)
    assert seen_skipped > 0


@pytest.mark.parametrize("iso", ["2026-12-16T04:30:00", "2026-12-17T10:05:00", "2026-12-19T23:45:00",
                                 "2026-12-22T23:55:00", "2026-12-23T00:30:00"])
def test_trip_selection_is_consistent_across_the_horizon(model, iso):
    tu = feed(model, "trip-updates", iso)
    tms = [e for e in tu.entity if kind(e) == "trip_modifications"]
    pairs = set()
    for e in tms:
        for sel in e.trip_modifications.selected_trips:
            pairs |= {(t, d) for t in sel.trip_ids for d in e.trip_modifications.service_dates}
    updates = [e.trip_update for e in tu.entity if kind(e) == "trip_update"]
    modified = {(u.trip.modified_trip.affected_trip_id, u.trip.modified_trip.start_date) for u in updates
                if u.trip.HasField("modified_trip")}
    plain = {(u.trip.trip_id, u.trip.start_date) for u in updates
             if not u.trip.HasField("modified_trip") and u.trip.schedule_relationship != rt.TripDescriptor.CANCELED}
    assert modified and modified <= pairs and modified <= plain
    assert {p for p in plain if p in pairs} == modified
    assert {e.id for e in tu.entity if kind(e) == "shape"} == {s.shape_id for e in tms
                                                               for s in e.trip_modifications.selected_trips}


def test_the_alert(model):
    got = {e.id: e.alert for e in feed(model, "alerts", MOMENT).entity}
    a = got[ALERT]
    assert a.cause == rt.Alert.CONSTRUCTION and a.effect == rt.Alert.DETOUR
    assert [(s.route_id, s.stop_id) for s in a.informed_entity] == [
        (ROUTE, ""), (ROUTE, "stop/bus-0090"), (ROUTE, "stop/bus-0091")]
    assert a.header_text.translation[0].text == "Route 7: detour via East 6th Avenue from 16 to 22 December"
    assert [(p.start, p.end) for p in a.active_period] == [(ts("2026-12-16T00:00:00"), ts("2026-12-23T01:00:00"))]


# -- windows


@pytest.mark.parametrize("iso, there", [("2026-12-15T23:59:55", False), ("2026-12-16T00:00:00", True),
                                        ("2026-12-23T00:30:00", True), ("2026-12-24T12:00:00", False)])
def test_window_edges(model, iso, there):
    tu = feed(model, "trip-updates", iso)
    assert any(kind(e) == "trip_modifications" for e in tu.entity) == there
    assert any(kind(e) == "shape" for e in tu.entity) == there
    assert (ALERT in {e.id for e in feed(model, "alerts", iso).entity}) == (iso < "2026-12-23T01:00:00" and there)


def test_the_window_by_service_date(model):
    for date, want in (("2026-12-15", False), ("2026-12-16", True), ("2026-12-22", True), ("2026-12-23", False)):
        ordinal = datetime.date.fromisoformat(date).toordinal()
        sid = model.active(ordinal)[0]
        assert all((r.x.mod is not None) == want for _, r in runs_of(model, "realistic", date=ordinal, service_id=sid))


def test_the_day_before_runs_without_it(model):
    # Service date 2026-12-15, before and after midnight: realistic is what it was without the detour.
    before = parse(model, "bus-3-operator-shortage,bus-7-west-congestion,dwell-scatter,r1-slow-zone,r2-bridgehead-closure")
    for iso in ("2026-12-15T23:30:00", "2026-12-16T00:30:00"):
        for name in ("vehicle-positions", "trip-updates"):
            if iso.startswith("2026-12-16") and name == "trip-updates":
                continue                 # the TripModifications entity is in the feed from 00:00 on its start
            assert realtime.feed(model, name, ts(iso), profiles.REALISTIC) == realtime.feed(model, name, ts(iso), before)


# -- composition


def test_composition_with_dwell_scatter_keeps_the_draws(model):
    for _, r in runs_of(model, f"dwell-scatter,{DETOUR}")[:30]:
        x, y = r.x.base, r.x
        delta = dwell_scatter.extra(x, "20261217", 0, {})
        late = [r.late[0]]
        for k in range(1, len(y.arr) - 1):
            alpha = late[-1]
            w_k = y.dep[k] - y.arr[k]
            late.append(max(0, alpha + max(delta[y.orig[k]], -w_k)))
        late.append(late[-1])
        assert list(r.late) == late


def test_composition_a_delay_on_a_replaced_segment_does_nothing(w):
    w.write_record("world/disruptions/delays/test-delay.toml", {
        "added": "2026-12-13", "high_s": 30, "id": "test-delay", "low_s": 30, "name": "A test delay",
        "profiles": ["realistic"], "routes": ["bus-7"], "start": "2026-12-16"})
    m = realtime.Model(schedule.build(world.load(w.root)))
    for _, r in runs_of(m, f"{DETOUR},test-delay")[:20]:
        # Seven original segments before the leave stop each get 30 s; the detour's one segment gets none.
        assert list(r.late) == [r.late[0] + 30 * k for k in range(7)] + [r.late[0] + 30 * 6]


def test_composition_a_cancelled_trip_is_not_detoured(w):
    w.write_record("world/disruptions/cancellations/test-cancel.toml", {
        "added": "2026-12-13", "id": "test-cancel", "name": "A test cancellation", "profiles": ["realistic"],
        "routes": ["bus-7"], "rate": 0.5, "start": "2026-12-16"})
    w.write_record("world/disruptions/cancellations/test-skip.toml", {
        "added": "2026-12-13", "id": "test-skip", "name": "A test closure", "profiles": ["realistic"],
        "routes": ["bus-7"], "stops": ["bus-0084"], "start": "2026-12-16"})
    m = realtime.Model(schedule.build(world.load(w.root)))
    runs = [r for _, r in runs_of(m, f"{DETOUR},test-cancel,test-skip")]
    cancelled = [r for r in runs if r.cancelled]
    assert cancelled and all(r.x.mod is None for r in cancelled)
    for r in runs:
        if not r.cancelled:
            assert r.x.mod is not None and r.skip == (False, True, False, False, False, False, False, False)
    t = ts("2026-12-17T10:05:00")
    tu = decode(realtime.feed(m, "trip-updates", t, parse(m, f"{DETOUR},test-cancel,test-skip")))
    ids = {e.id for e in tu.entity}
    for e in tu.entity:
        if kind(e) == "trip_update" and e.trip_update.trip.schedule_relationship == rt.TripDescriptor.CANCELED:
            assert f"{e.id}/{DETOUR}" not in ids


def test_the_bound_covers_every_trip(model):
    p = model.perturbation(profiles.REALISTIC, 0)
    active = p.active(THURSDAY)
    for b in model.blocks["weekday"]:
        for r in model.runs(b, THURSDAY, (p, active)):
            base = r.x.base or r.x
            assert (r.dep[-1] - base.dep[-1]) - r.late[0] <= p.bound(base, active)
        for k in p.bounds(model, b, active)[1]:
            assert list(model.runs(b, THURSDAY, (p, active), k)) == list(model.runs(b, THURSDAY, (p, active)))[k:]


# -- determinism and baseline


def test_same_inputs_same_bytes(model):
    other = realtime.Model(schedule.build(world.load(REPO)))
    for iso in (MOMENT, "2026-12-20T15:00:00"):
        for name in realtime.FEEDS:
            assert realtime.feed(model, name, ts(iso), profiles.REALISTIC) == realtime.feed(
                other, name, ts(iso), profiles.REALISTIC)


def test_baseline_is_unchanged_and_on_schedule(model):
    for iso in (MOMENT, "2026-12-20T15:00:00"):
        tu = feed(model, "trip-updates", iso, profiles.BASELINE)
        assert {kind(e) for e in tu.entity} == {"trip_update"}
        assert all(not e.trip_update.trip.HasField("modified_trip") and e.trip_update.delay == 0 for e in tu.entity)
        assert all(u.schedule_relationship == SCHEDULED and u.arrival.delay == 0
                   for e in tu.entity for u in e.trip_update.stop_time_update)
        assert not feed(model, "alerts", iso, profiles.BASELINE).entity


# -- replacement stops


def detour_record(**over):
    r = {"added": "2026-12-20", "delay_s": 60, "id": "test-detour", "name": "A test detour",
         "profiles": ["realistic"], "route": "bus-7", "leave": "bus-0089", "rejoin": "bus-0083",
         "path": [list(p) for p in PATH]}
    r.update(over)
    return {k: v for k, v in r.items() if v is not None}


def alert_record(**over):
    r = {"attach": "test-detour", "cause": "CONSTRUCTION", "description": "d", "effect": "DETOUR", "header": "h",
         "id": "test-detour-alert"}
    r.update(over)
    return r


REPLACED_PATH = [[0, -0.02201], [0, -0.02664], [0.00596, -0.02771], [0.0108, -0.01874]]


def replacement_world(w, **over):
    """Route 1 leaves Radius Road at Southing Station for Meridian Avenue South and the shore, serving two stops
    of routes 3 and 4 there, and rejoins at Radius Road at Southing (2). A test road covers the last leg."""
    w.add_feature(MAP, {"type": "Feature", "id": "road/test-detour", "properties": {
        "highway": "residential", "id": "road/test-detour", "name": "Test Detour Road"},
        "geometry": {"type": "LineString", "coordinates": REPLACED_PATH}})
    w.write_record("world/disruptions/detours/test-detour.toml", detour_record(
        route="bus-1", leave="bus-0020", rejoin="bus-0022", direction=0, delay_s=300, path=REPLACED_PATH,
        replacements=[{"stop": "bus-0047", "travel_s": 115}, {"stop": "bus-0048", "travel_s": 240}],
        start="2026-12-21", end="2026-12-28", **over))
    w.write_record("world/disruptions/alerts/test-detour-alert.toml", alert_record())


def test_replacement_stops(w):
    replacement_world(w)
    assert w.problems() == []
    m = realtime.Model(schedule.build(world.load(w.root)))
    monday = datetime.date(2026, 12, 21).toordinal()
    on = on_for(m, "test-detour", monday)
    block = next(b for b in m.blocks["weekday"] if b.trips[0].route_id == "route/bus-1")
    r = next(r for r in m.runs(block, monday, on) if r.x.mod is not None)
    y, x = r.x, r.x.base
    places = [s.place for s in y.stops]
    i = places.index("stop/bus-0020")
    assert places[i:i + 4] == ["stop/bus-0020", "stop/bus-0047", "stop/bus-0048", "stop/bus-0022"]
    assert y.orig[i + 1:i + 3] == (None, None)
    assert (y.arr[i + 1], y.arr[i + 2]) == (x.arr[i] + 115, x.arr[i] + 240)
    assert y.dep[i + 1] == y.arr[i + 1] and y.dep[i + 2] == y.arr[i + 2]
    assert y.dist[i] < y.dist[i + 1] < y.dist[i + 2] < y.dist[i + 3]
    # In the feed: the replacement stops with their travel times, predictions at them in the modified update, and
    # none in the fallback, which skips Radius Road at Southing.
    midnight = realtime.day_midnight(monday)
    t = midnight + x.dep[0] + 60
    t -= t % 5
    tu = decode(realtime.feed(m, "trip-updates", t, parse(m, "test-detour")))
    (tm,) = [e.trip_modifications for e in tu.entity if kind(e) == "trip_modifications"]
    (mod,) = tm.modifications
    assert [(s.stop_id, s.travel_time_to_stop) for s in mod.replacement_stops] == [("stop/bus-0047", 115),
                                                                                   ("stop/bus-0048", 240)]
    assert (mod.start_stop_selector.stop_id, mod.end_stop_selector.stop_id) == ("stop/bus-0021", "stop/bus-0021")
    assert mod.start_stop_selector.stop_sequence == mod.end_stop_selector.stop_sequence == i + 2
    us = {e.id: e.trip_update for e in tu.entity if kind(e) == "trip_update"}
    tid = f"{x.trip.trip_id}@20261221"
    upd, fall = us[f"{tid}/test-detour"], us[tid]
    seqs = {s.stop_id: s.stop_sequence for s in upd.stop_time_update}
    assert seqs["stop/bus-0047"] == i + 2 and seqs["stop/bus-0048"] == i + 3 and seqs["stop/bus-0022"] == i + 4
    rep = next(s for s in upd.stop_time_update if s.stop_id == "stop/bus-0047")
    assert rep.arrival.time == rep.departure.time
    assert "stop/bus-0047" not in {s.stop_id for s in fall.stop_time_update}
    assert next(s for s in fall.stop_time_update if s.stop_id == "stop/bus-0021").schedule_relationship == SKIPPED


# -- validation


BAD = [
    ("R3", detour_record(route="rail-r1")),                                     # not a bus route
    ("R3", detour_record(delay_s=-1)),
    ("D9", detour_record(route="bus-3")),                                       # not its stops
    ("D9", detour_record(leave="bus-0090", rejoin="bus-0091")),                # no stop between
    ("D9", detour_record(leave="bus-0083", rejoin="bus-0089", direction=1)),   # a loop
    ("D9", detour_record(replacements=[{"stop": "bus-0047", "travel_s": 60}])),  # no direction
    ("D10", detour_record(path=[[0.00719, -0.00719]])),
    ("D10", detour_record(path=[[0.00719, -0.00719], [0.00719, -0.00719], [0.00719, 0.00719]])),
    ("D10", detour_record(path=[[0.00719, -0.00719], [0.01078, -0.003591], [0.00719, 0.00719]])),
    ("D10", detour_record(path=[[0.00719, -0.00689], [0.00719, 0.00719]])),    # starts 33 m from bus-0089
    ("D10", detour_record(path=[[0.00719, -0.00719], [0.00719, 0.00689]])),    # ends 33 m from bus-0083
    ("D11", detour_record(path=[[0.00719, -0.00719], [0.01078, 0], [0.00719, 0.00719]])),  # across the blocks
    ("D12", detour_record(direction=0, replacements=[{"stop": "bus-0047", "travel_s": 60}])),  # far from the path
    ("D12", detour_record(direction=0, replacements=[{"stop": "bus-0084", "travel_s": 60}])),  # route 7's own
    ("R3", detour_record(direction=0, replacements=[{"stop": "bus-0084"}])),
]


@pytest.mark.parametrize("code, record", BAD, ids=[f"{c}-{i}" for i, (c, _) in enumerate(BAD)])
def test_bad_records(w, code, record):
    w.write_record("world/disruptions/detours/test-detour.toml", record)
    w.write_record("world/disruptions/alerts/test-detour-alert.toml", alert_record())
    assert code in w.codes()


def test_the_alert_rule(w):
    w.write_record("world/disruptions/detours/test-detour.toml", detour_record(start="2027-01-04"))
    assert "D8" in w.codes()                                                    # no alert
    w.write_record("world/disruptions/alerts/test-detour-alert.toml", alert_record(effect="SIGNIFICANT_DELAYS"))
    assert "D8" in w.codes()                                                    # not DETOUR
    w.write_record("world/disruptions/alerts/test-detour-alert.toml", alert_record())
    assert w.problems() == []


def test_two_detours_on_one_route_cannot_overlap(w):
    w.write_record("world/disruptions/detours/test-detour.toml", detour_record(start="2026-12-20", end="2026-12-24"))
    w.write_record("world/disruptions/alerts/test-detour-alert.toml", alert_record())
    assert "D13" in w.codes()                                                   # meets the real one on 20 to 22
    w.write_record("world/disruptions/detours/test-detour.toml", detour_record(start="2026-12-23"))
    assert w.problems() == []


@pytest.mark.parametrize("times, ok", [([115, 240], True), ([10, 240], False), ([240, 115], False),
                                       ([115, 7000], False)])
def test_replacement_times_go_forward(w, times, ok):
    replacement_world(w)
    w.edit_record("world/disruptions/detours/test-detour.toml", lambda r: r.update(
        replacements=[{"stop": "bus-0047", "travel_s": times[0]}, {"stop": "bus-0048", "travel_s": times[1]}]))
    assert ("D12" in w.codes()) != ok


def test_replacement_order_along_the_path(w):
    replacement_world(w)
    w.edit_record("world/disruptions/detours/test-detour.toml", lambda r: r.update(
        replacements=[{"stop": "bus-0048", "travel_s": 115}, {"stop": "bus-0047", "travel_s": 240}]))
    assert "D12" in w.codes()


# -- another decoder


@pytest.mark.skipif("not config.getoption('--gtfs-rt-js')", reason="needs --gtfs-rt-js, node and npm")
def test_detours_decode_with_another_library(model, tmp_path):
    """The JavaScript bindings read the TripModifications, Shape and modified_trip the Python bindings wrote."""
    subprocess.run(["npm", "install", "--prefix", str(tmp_path), "--no-save", "--silent",
                    f"gtfs-realtime-bindings@{JS_VERSION}"], check=True)
    (tmp_path / "decode.js").write_text(JS)
    path = tmp_path / "trip-updates.pb"
    path.write_bytes(realtime.feed(model, "trip-updates", ts(MOMENT), profiles.REALISTIC))
    out = subprocess.run(["node", str(tmp_path / "decode.js"), str(path)], cwd=tmp_path,
                         capture_output=True, text=True, check=True).stdout
    js = {e["id"]: e for e in json.loads(out)[str(path)]["entity"]}
    py = decode(path.read_bytes())
    assert list(js) == [e.id for e in py.entity]
    tm = js[TM_ID]["tripModifications"]
    assert tm["selectedTrips"][0]["shapeId"] == SHAPE_ID and tm["serviceDates"][0] == "20261216"
    assert tm["modifications"][0]["propagatedModificationDelay"] == 120
    assert tm["modifications"][0]["startStopSelector"] == {"stopSequence": 8, "stopId": "stop/bus-0090"}
    shape = js[SHAPE_ID]["shape"]
    assert shape["encodedPolyline"] == next(e.shape.encoded_polyline for e in py.entity if e.id == SHAPE_ID)
    mods = [e["tripUpdate"] for e in js.values() if "tripUpdate" in e and "modifiedTrip" in e["tripUpdate"]["trip"]]
    assert len(mods) == 6 and all("tripId" not in u["trip"] for u in mods)
    assert all(u["trip"]["modifiedTrip"]["modificationsId"] == TM_ID for u in mods)
