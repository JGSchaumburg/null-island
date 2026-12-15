"""What the public realtime feeds show of vehicles out of service, and the non-revenue flag
(specs/behaviors/non-revenue.md#what-each-public-feed-shows, specs/api/endpoints.md#the-non-revenue-flag).

The owner's rule, decided again on 2026-12-14: vehicles outside scheduled service are excluded from the public
realtime feeds, always, by default. The request flag non_revenue=1 adds those deadheading or laid over to
VehiclePositions, with vehicle, position and timestamp and no trip. Every other byte stays as it is.
"""
import datetime
import math
import re

import pytest
from starlette.testclient import TestClient

from conftest import REPO
from null_island import gtfs, profiles, realtime, schedule, service, vehicle_day, world
from test_realtime import decode, ts

MONDAY = datetime.date(2027, 3, 1).toordinal()          # no record of realistic is in force but dwell scatter
SLOW_MONDAY = datetime.date(2026, 12, 14).toordinal()    # the R1 slow zone's first weekday
TUESDAY = datetime.date(2026, 12, 15).toordinal()        # route 3's cancellations: repositions and layovers
M = 111_320
# Weekday moments: before the first trip, while the first pull-outs run, a peak, midday, evening, after midnight.
MOMENTS = ("2027-03-01T04:50:00", "2027-03-01T05:10:00", "2027-03-01T08:00:00", "2027-03-01T12:00:00",
           "2027-03-01T23:30:00", "2027-03-02T00:40:00", "2026-12-14T07:05:30", "2026-12-15T12:20:00",
           "2026-12-17T10:05:00", "2027-03-06T07:00:00")


@pytest.fixture(scope="module")
def model():
    return realtime.Model(schedule.build(world.load(REPO)))


def pairs():
    return [(iso, p) for iso in MOMENTS for p in (profiles.BASELINE, profiles.REALISTIC)]


# -- the rule, by default


def test_the_public_feeds_hold_only_vehicles_in_service(model):
    """Every vehicle in VehiclePositions is in service on its trip, and no vehicle out of service is in it, at every
    half hour of a weekday under baseline and at the moments above under realistic. A TripUpdate names a vehicle
    only while that vehicle is in service on its trip."""
    day = [f"2027-03-01T{h:02d}:{m:02d}:00" for h in range(24) for m in (0, 30)] + ["2027-03-02T00:30:00"]
    checks = [(iso, profiles.BASELINE) for iso in day] + [(iso, profiles.REALISTIC) for iso in MOMENTS]
    seen = set()
    for iso, profile in checks:
        st = model.state(ts(iso), profile)
        by_id = {model.unit(v.block, v.date)[0]: v for v in st.vehicles}
        assert len(by_id) == len(st.vehicles), "a unit is never out twice"
        vp = decode(realtime.encode(realtime.vehicle_positions(model, st)))
        ids = [e.id for e in vp.entity]
        for e in vp.entity:
            v = by_id[e.id]
            assert v.in_service and e.vehicle.HasField("trip") and e.vehicle.trip.trip_id == v.trip.trip.trip_id
        for v in st.vehicles:
            seen.add(v.activity)
            if not v.in_service:
                assert model.unit(v.block, v.date)[0] not in ids, (iso, v.block.block_id, v.activity)
        for e in decode(realtime.encode(realtime.trip_updates(model, st))).entity:
            if e.trip_update.HasField("vehicle"):
                v = by_id[e.trip_update.vehicle.id]
                trip = e.trip_update.trip       # a detour's modified trip names its trip by modified_trip
                assert v.in_service and v.trip.trip.trip_id in (trip.trip_id, trip.modified_trip.affected_trip_id)
    assert {realtime.DEADHEAD, realtime.LAID_OVER, realtime.IN_DEPOT} <= seen


# -- the flag


@pytest.mark.parametrize("iso,profile", pairs())
def test_the_flag_adds_the_vehicles_out_of_service_and_changes_nothing_else(model, iso, profile):
    t = ts(iso)
    st = model.state(t, profile)
    plain = decode(realtime.feed(model, "vehicle-positions", t, profile))
    flagged = decode(realtime.feed(model, "vehicle-positions", t, profile, non_revenue=True))
    assert flagged.header == plain.header
    ids = [e.id for e in flagged.entity]
    assert ids == sorted(ids, key=str.encode) and len(set(ids)) == len(ids)
    before = {e.id: e.SerializeToString(deterministic=True) for e in plain.entity}
    added = {model.unit(v.block, v.date)[0]: v for v in st.vehicles if v.activity in realtime.NON_REVENUE}
    assert set(ids) == set(before) | set(added) and not set(before) & set(added)
    for e in flagged.entity:
        if e.id in before:
            assert e.SerializeToString(deterministic=True) == before[e.id], "an entity in service changed"
            continue
        v, vp = added[e.id], e.vehicle
        assert [f.name for f, _ in e.ListFields()] == ["id", "vehicle"]
        assert [f.name for f, _ in vp.ListFields()] == ["position", "timestamp", "vehicle"]
        assert not vp.HasField("trip") and not vp.HasField("stop_id")
        assert not vp.HasField("current_stop_sequence") and not vp.HasField("current_status")
        assert (e.id, vp.vehicle.id, vp.vehicle.label) == (model.unit(v.block, v.date)[0],) + model.unit(v.block, v.date)
        assert [f.name for f, _ in vp.vehicle.ListFields()] == ["id", "label"]
        assert [f.name for f, _ in vp.position.ListFields()] == ["latitude", "longitude", "bearing", "speed"]
        assert vp.timestamp == t
        assert_a_position(vp.position)
        if v.activity == realtime.LAID_OVER:
            assert vp.position.speed == 0


def assert_a_position(pos):
    """A real place on the island: never unset, never 0, 0, never off the map."""
    lat, lon = pos.latitude, pos.longitude
    assert math.isfinite(lat) and math.isfinite(lon) and (lat, lon) != (0.0, 0.0)
    assert abs(lat) < 0.2 and abs(lon) < 0.2
    assert math.isfinite(pos.bearing) and 0 <= pos.bearing < 360 and math.isfinite(pos.speed) and pos.speed >= 0


def test_counts_at_three_weekday_moments(model):
    """04:50, before any trip, has only pull-outs; midday and 23:30 have layovers and deadheads too."""
    got = {}
    for iso in ("2027-03-01T04:50:00", "2027-03-01T12:00:00", "2027-03-01T23:30:00"):
        plain = decode(realtime.feed(model, "vehicle-positions", ts(iso)))
        flagged = decode(realtime.feed(model, "vehicle-positions", ts(iso), non_revenue=True))
        got[iso[11:16]] = (len(plain.entity), len(flagged.entity))
    assert got["04:50"][0] == 0 and got["04:50"][1] > 0
    assert all(f > p for p, f in got.values())


def entity_of(model, v, t):
    """The VehiclePositions entity the flag gives a vehicle on its own, through the feed's own writer."""
    msg = realtime.vehicle_positions(model, realtime.State(t, (v,), ()), non_revenue=True)
    assert len(msg.entity) == 1
    return msg.entity[0].vehicle


@pytest.mark.parametrize("profile,date", [("baseline", MONDAY), ("realistic", SLOW_MONDAY), ("realistic", TUESDAY)])
def test_every_deadhead_has_a_position_from_its_first_instant_to_its_last(model, profile, date):
    """At a deadhead's departure the vehicle is at the start of its path, at its last second just short of the
    end, standing to change ends at the reversing point at speed 0, and held at a crossing at speed 0. It is a
    real place at every one of them, and so is every laid-over vehicle."""
    p = profiles.parse(profile, model.factors)
    perturb = model.perturbation(p, p.pinned_seed)
    on = (perturb, perturb.active(date)) if perturb is not None and perturb.active(date) else None
    holds = laid = 0
    midnight = realtime.day_midnight(date)
    for sid in model.active(date):
        for b in model.blocks[sid]:
            d = model.day(b, date, profile)
            for sp in d.spans:
                if sp.activity == realtime.LAID_OVER:
                    for s in (sp.start, sp.end - 1):
                        v = model.vehicle_at(b, date, s, on)
                        assert v.activity == realtime.LAID_OVER and v.speed == 0
                        first = v.trip.trip.stop_times[0].stop
                        assert math.hypot((v.lon - first.lon) * M, (v.lat - first.lat) * M) < 10
                        assert_a_position(entity_of(model, v, midnight + s).position)
                        laid += 1
                if sp.activity != realtime.DEADHEAD:
                    continue
                m = sp.item
                moments = {m.dep: 0.0, m.arr - 1: None}
                for t0, t1, s0, s1 in m.steps:
                    if s0 == s1 and t1 > t0:     # standing: a change of ends, or held at a crossing
                        moments[math.ceil(t0)] = s0
                        moments[math.floor(t1) - 1 if math.floor(t1) > math.ceil(t0) else math.ceil(t0)] = s0
                        holds += 1
                for s, at in moments.items():
                    v = model.vehicle_at(b, date, s, on)
                    assert v.activity == realtime.DEADHEAD and v.move.kind == m.kind, (b.block_id, s)
                    vp = entity_of(model, v, midnight + s)
                    assert_a_position(vp.position)
                    lon, lat, _ = realtime.point_along(m.way, v.dist)
                    assert (vp.position.longitude, vp.position.latitude) == pytest.approx((lon, lat), abs=1e-7)
                    if at is not None:
                        assert v.dist == pytest.approx(at, abs=1e-6)
                        if at > 0 or s != m.dep:
                            assert vp.position.speed == 0, (b.block_id, m.kind, s)
                    if s == m.dep:
                        start = m.way.shape[0]
                        assert math.hypot((v.lon - start[0]) * M, (v.lat - start[1]) * M) < 0.01
    assert laid > 0
    if date == MONDAY:
        assert holds > 0, "the R1 trains change ends at the join of Bearing Yard's lead"


def test_a_train_changing_ends_stands_at_the_reversing_point(model):
    b = next(b for b in model.blocks["weekday"] if b.block_id == "line/rail-r1/weekday/2")
    out = next(it for it in model.walk(b, MONDAY) if isinstance(it, vehicle_day.Move))
    (t0, t1, s0, _), = [st for st in out.steps if st[2] == st[3] and st[1] > st[0]]
    assert t1 - t0 == pytest.approx(300)
    for s in range(math.ceil(t0), math.floor(t1), 25):
        vp = entity_of(model, model.vehicle_at(b, MONDAY, s), realtime.day_midnight(MONDAY) + s)
        lon, lat, _ = realtime.point_along(out.way, s0)
        assert vp.position.speed == 0 and (vp.position.longitude, vp.position.latitude) == pytest.approx((lon, lat))


# -- fleet numbers (specs/behaviors/non-revenue.md#fleet-numbers-in-the-realtime-feeds)


def test_a_block_keeps_its_unit_all_day_through_a_depot_visit(model):
    """Out of its depot, on its trips and with the flag on its deadheads, a block's vehicle carries one id all day:
    its unit's, through a mid-day pull-in and the pull-out after it."""
    visits = 0
    for sid, date in (("weekday", MONDAY), ("weekday", TUESDAY)):
        for b in model.blocks[sid]:
            d = model.day(b, date)
            pulls = [sp for sp in d.spans if sp.activity == realtime.DEADHEAD and sp.item.kind == vehicle_day.PULL_IN]
            if len(pulls) < 2:
                continue
            want = model.unit(b, date)
            visits += 1
            for sp in d.spans:
                v = model.vehicle_at(b, date, sp.start)
                if v.activity in realtime.NON_REVENUE or v.in_service:
                    vp = entity_of(model, v, realtime.day_midnight(date) + sp.start)
                    assert (vp.vehicle.id, vp.vehicle.label) == want, (b.block_id, sp.activity)
    assert visits > 0, "some block pulls in mid-day"


def test_a_unit_is_the_same_under_every_profile_and_seed(model):
    t = ts("2027-03-01T08:00:00")
    def ids(profile, seed=None):
        tu = decode(realtime.feed(model, "trip-updates", t, profile, seed))
        return {e.id: e.trip_update.vehicle.id for e in tu.entity if e.trip_update.HasField("vehicle")}
    base = ids(profiles.BASELINE)
    for profile, seed in ((profiles.REALISTIC, None), (profiles.REALISTIC, 7)):
        got = ids(profile, seed)
        both = set(base) & set(got)
        assert len(both) > 50 and all(base[k] == got[k] for k in both)


def test_the_flag_changes_no_other_feed(model):
    for iso, profile in pairs():
        for name in ("trip-updates", "alerts"):
            assert realtime.feed(model, name, ts(iso), profile, non_revenue=True) == \
                realtime.feed(model, name, ts(iso), profile)


def test_the_flagged_feed_is_a_pure_function(model):
    """The same bytes twice, from a fresh model, and in either order with the public feed."""
    t = ts("2027-03-01T23:30:00")
    a = realtime.feed(model, "vehicle-positions", t, profiles.REALISTIC, non_revenue=True)
    realtime.feed(model, "vehicle-positions", t, profiles.REALISTIC)
    fresh = realtime.Model(schedule.build(world.load(REPO)))
    assert realtime.feed(fresh, "vehicle-positions", t, profiles.REALISTIC, non_revenue=True) == a
    assert realtime.feed(model, "vehicle-positions", t, profiles.REALISTIC, non_revenue=True) == a


def test_every_realtime_id_is_still_in_the_schedule(model):
    """An added entity names no trip, route or stop, and its vehicle id is a unit of the fleet."""
    s = model.schedule
    units = {u for d in model.plan.fleet.depots for u in d.units}
    trips, routes = {t.trip_id for t in s.trips}, {r.route_id for r in s.routes}
    stops = {st.stop.stop_id for t in s.trips for st in t.stop_times}
    for iso, profile in pairs():
        for e in decode(realtime.feed(model, "vehicle-positions", ts(iso), profile, non_revenue=True)).entity:
            vp = e.vehicle
            assert e.id == vp.vehicle.id and vp.vehicle.id in units
            if vp.HasField("trip"):
                assert vp.trip.trip_id in trips and vp.trip.route_id in routes and vp.stop_id in stops


# -- the request (specs/api/endpoints.md#the-non-revenue-flag)

AT = "2027-03-01T04:50:00Z"
RT = ["/gtfs-rt/vehicle-positions", "/gtfs-rt/trip-updates", "/gtfs-rt/alerts"]


@pytest.fixture(scope="module")
def app():
    return service.create_app(REPO, clock=lambda: ts("2027-03-01T04:50:02") * 1_000_000_000)


@pytest.fixture(scope="module")
def client(app):
    return TestClient(app)


def bad(r, parameter):
    assert r.status_code == 400, r.text
    body = r.json()
    assert body["error"] == "bad_parameter" and body["parameter"] == parameter and body["message"], body


def test_zero_or_no_flag_is_the_public_feed_byte_for_byte(client):
    for path in RT + [f"/p/baseline{p}" for p in RT]:
        for extra in ({}, {"format": "json"}, {"seed": "7"}):
            plain = client.get(path, params={"at": AT, **extra})
            zero = client.get(path, params={"at": AT, "non_revenue": "0", **extra})
            assert plain.status_code == zero.status_code == 200
            assert zero.content == plain.content and dict(zero.headers) == dict(plain.headers)


def test_one_adds_vehicles_to_vehicle_positions_only(client, app):
    svc = app.app.state.service
    v = f"{svc.feed_version}-{svc.service_version}"
    for prefix in ("", "/p/baseline"):
        plain = client.get(f"{prefix}/gtfs-rt/vehicle-positions", params={"at": AT})
        flagged = client.get(f"{prefix}/gtfs-rt/vehicle-positions", params={"at": AT, "non_revenue": "1"})
        assert flagged.status_code == 200 and flagged.headers["content-type"] == "application/x-protobuf"
        assert len(decode(flagged.content).entity) > len(decode(plain.content).entity) == 0
        profile = "baseline" if prefix else profiles.DEFAULT
        assert plain.headers["etag"] == f'"{v}-vehicle-positions-{profile}-0-pb-{ts(AT[:-1])}"'
        assert flagged.headers["etag"] == f'"{v}-vehicle-positions-{profile}-0-pb-non_revenue-{ts(AT[:-1])}"'
        assert flagged.headers["cache-control"] == plain.headers["cache-control"]
        js = client.get(f"{prefix}/gtfs-rt/vehicle-positions", params={"at": AT, "non_revenue": "1", "format": "json"})
        assert js.headers["etag"] == f'"{v}-vehicle-positions-{profile}-0-json-non_revenue-{ts(AT[:-1])}"'
        assert '"trip"' not in js.text and '"vehicle"' in js.text
        for path in RT[1:]:
            a = client.get(f"{prefix}{path}", params={"at": AT})
            b = client.get(f"{prefix}{path}", params={"at": AT, "non_revenue": "1"})
            assert b.content == a.content and dict(b.headers) == dict(a.headers)
    # A moving clock: no ETag either way, and the same max-age.
    moving = client.get("/gtfs-rt/vehicle-positions", params={"non_revenue": "1"})
    assert moving.status_code == 200 and "etag" not in moving.headers


def test_any_other_value_is_a_400(client):
    for path in RT:
        for value in ("2", "true", "yes", "", "01", " 1", "on"):
            bad(client.get(path, params={"at": AT, "non_revenue": value}), "non_revenue")
        bad(client.get(f"{path}?at={AT}&non_revenue=1&non_revenue=1"), "non_revenue")
    r = client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "non_revenue": "true"})
    assert r.json() == {"error": "bad_parameter", "parameter": "non_revenue",
                        "message": "non_revenue must be 1 to add vehicles out of service, or 0 or absent"}


def test_the_flag_is_checked_after_format_and_before_the_calendar_range(client):
    bad(client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "format": "xml", "non_revenue": "x"}), "format")
    bad(client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "seed": "x", "non_revenue": "x"}), "seed")
    bad(client.get("/gtfs-rt/vehicle-positions", params={"at": "2100-01-01T00:00:00Z", "non_revenue": "x"}),
        "non_revenue")
    bad(client.get("/gtfs-rt/vehicle-positions", params={"at": "2100-01-01T00:00:00Z", "non_revenue": "1"}), "at")
    assert client.get("/version", params={"non_revenue": "x"}).status_code == 200, "/version ignores it"


# -- published links


def test_published_links_show_the_feeds_without_the_flag():
    """The README, the endpoint table and feed_info.txt point at the public feed."""
    assert "non_revenue" not in (REPO / "README.md").read_text(encoding="utf-8")
    endpoints = (REPO / "specs" / "api" / "endpoints.md").read_text(encoding="utf-8")
    table = endpoints.split("## Endpoint", 1)[1].split("### ", 1)[0]
    assert "/gtfs-rt/vehicle-positions" in table and "non_revenue" not in table
    w = world.load(REPO)
    info = gtfs.tables(schedule.build(w), gtfs.feed_version(w.root))["feed_info.txt"]
    assert "non_revenue" not in repr(info)
    links = re.findall(r"\S*gtfs-rt\S*", (REPO / "README.md").read_text(encoding="utf-8"))
    assert links and all("non_revenue" not in link for link in links)
