"""The realtime state and its feeds: the rules of specs/feeds/gtfs-realtime.md, checked against the GTFS
Schedule feed the same world builds, and the determinism contract of specs/behaviors/determinism.md.

The checks against the schedule recompute everything they expect from the published CSV files, not from
the model, so they test the realtime code against what a consumer of both feeds would see.
"""
import bisect
import calendar
import csv
import datetime
import hashlib
import io
import json
import math
import random
import subprocess
import sys
import zipfile
from collections import defaultdict

import pytest
from google.protobuf import json_format
from google.transit import gtfs_realtime_pb2 as rt

from conftest import REPO
from null_island import fleet, gtfs, profiles, realtime, schedule, world, vehicle_day

M = 111_320
STOPPED_AT = rt.VehiclePosition.STOPPED_AT
IN_TRANSIT_TO = rt.VehiclePosition.IN_TRANSIT_TO


def ts(iso):
    """Unix seconds of a UTC 'YYYY-MM-DDTHH:MM:SS'."""
    return calendar.timegm(datetime.datetime.fromisoformat(iso).timetuple())


def decode(data):
    msg = rt.FeedMessage()
    msg.ParseFromString(data)
    return msg


# Moments to check: weekday and weekend, each period, and the hour after midnight on each day type.
# 2027-03-01 is a Monday; 2027-03-05 a Friday; 2027-03-06 a Saturday; 2027-03-07 a Sunday.
MOMENTS = [
    "2027-03-01T03:00:00", "2027-03-01T04:56:40", "2027-03-01T05:03:15", "2027-03-01T08:00:00",
    "2027-03-01T12:00:00", "2027-03-01T17:42:05", "2027-03-01T23:00:00", "2027-03-02T00:30:00",
    "2027-03-06T00:30:00", "2027-03-06T12:00:00", "2027-03-06T22:15:00", "2027-03-07T00:30:00",
    "2027-03-08T00:30:00",
]


@pytest.fixture(scope="module")
def model():
    return realtime.Model(schedule.build(world.load(REPO)))


@pytest.fixture(scope="module")
def feed():
    """The published schedule, parsed from the zip the same world builds."""
    w = world.load(REPO)
    with zipfile.ZipFile(io.BytesIO(gtfs.build(w))) as z:
        t = {n: list(csv.DictReader(io.StringIO(z.read(n).decode()))) for n in z.namelist()}
    trips = {r["trip_id"]: r for r in t["trips.txt"]}
    st = defaultdict(list)
    for r in t["stop_times.txt"]:
        st[r["trip_id"]].append(r)
    for rows in st.values():
        rows.sort(key=lambda r: int(r["stop_sequence"]))
    shapes = defaultdict(list)
    for r in t["shapes.txt"]:
        shapes[r["shape_id"]].append(r)
    shape_pts = {}
    for sid, rows in shapes.items():
        rows.sort(key=lambda r: int(r["shape_pt_sequence"]))
        pts = [(float(r["shape_pt_lon"]), float(r["shape_pt_lat"])) for r in rows]
        cum = [0.0]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            cum.append(cum[-1] + math.hypot((x1 - x0) * M, (y1 - y0) * M))
        shape_pts[sid] = (pts, cum)
    routes = {r["route_id"]: r for r in t["routes.txt"]}
    stops = {r["stop_id"]: r for r in t["stops.txt"]}
    cal = {r["service_id"]: r for r in t["calendar.txt"]}
    modes = {m["route_type"]: m for m in world.load(REPO).records("modes")}
    blocks = defaultdict(list)
    for tid, r in trips.items():
        blocks[r["block_id"]].append(tid)
    for b in blocks.values():
        b.sort(key=lambda tid: st[tid][0]["departure_time"])
    depots = {}
    for r in world.load(REPO).records("depots"):
        for s in r["serves"]:
            depots[f"route/{s}" if f"route/{s}" in routes else f"line/{s}"] = r
    return {"trips": trips, "stop_times": st, "shapes": shape_pts, "routes": routes, "stops": stops,
            "calendar": cal, "modes": modes, "blocks": blocks, "depots": depots}


# -- independent expectations from the CSV


def runs_on(feed, service_id, date):
    c = feed["calendar"][service_id]
    day = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")[date.weekday()]
    ymd = date.strftime("%Y%m%d")
    return c[day] == "1" and c["start_date"] <= ymd <= c["end_date"]


def times(feed, tid):
    rows = feed["stop_times"][tid]
    return ([schedule.secs(r["arrival_time"]) for r in rows], [schedule.secs(r["departure_time"]) for r in rows],
            [float(r["shape_dist_traveled"]) for r in rows])


def unit(feed, block_id, date):
    """The unit that works a block on a service date, from the published schedule and the depots records by the
    rule of specs/behaviors/non-revenue.md#the-fleet: the depot's blocks of the day in order of first departure
    and block id, taking its units in the order of their keyed hash. Returns (unit id, fleet number)."""
    route_id = feed["trips"][feed["blocks"][block_id][0]]["route_id"]
    rec = feed["depots"][route_id]
    mine = [b for b, tids in feed["blocks"].items() if feed["depots"][feed["trips"][tids[0]]["route_id"]] is rec]
    service = lambda b: feed["trips"][feed["blocks"][b][0]]["service_id"]
    peak = max(sum(1 for b in mine if service(b) == sid) for sid in {service(b) for b in mine})
    mode = {"3": "bus", "2": "rail", "1": "subway"}[feed["routes"][route_id]["route_type"]]
    units = [f"{mode}/{n}" for n in range(rec["first_unit"], rec["first_unit"] + peak + -(-peak // 5))]
    first = lambda b: schedule.secs(feed["stop_times"][feed["blocks"][b][0]][0]["departure_time"])
    today = sorted((b for b in mine if runs_on(feed, service(b), date)), key=lambda b: (first(b), b.encode()))
    got = dict(zip(today, fleet.order(f"depot/{rec['id']}", date.strftime("%Y%m%d"), units)))[block_id]
    return got, got.split("/")[1]


def expected(feed, t):
    """What the feeds must hold at t, from the published schedule alone.

    Returns ({block_id: (trip_id, date, status, stop index, dist, speed)}, {(trip_id, date)}).
    """
    vehicles, trips = {}, set()
    day = datetime.datetime.fromtimestamp(t, datetime.timezone.utc).date()
    for back in (2, 1, 0):
        date = day - datetime.timedelta(days=back)
        midnight = calendar.timegm(date.timetuple())
        s = t - midnight
        for block_id, tids in feed["blocks"].items():
            service = feed["trips"][tids[0]]["service_id"]
            if not runs_on(feed, service, date):
                continue
            route_type = feed["routes"][feed["trips"][tids[0]]["route_id"]]["route_type"]
            pull_out = feed["modes"][int(route_type)]["pull_out_s"]
            first = times(feed, tids[0])[1][0]
            last = times(feed, tids[-1])[0][-1]
            for tid in tids:
                a, d, _ = times(feed, tid)
                if d[0] <= s < a[-1] or d[0] > s and d[0] - s <= 3600:
                    trips.add((tid, date))
            if not first - pull_out <= s < last:
                continue
            k = next(n for n, x in enumerate(tids) if times(feed, x)[0][-1] > s)
            tid = tids[k]
            a, d, dist = times(feed, tid)
            if s < d[0]:
                gap = d[0] - times(feed, tids[k - 1])[0][-1] if k else math.inf
                if s < d[0] - pull_out and gap > 1200:
                    continue                      # parked between runs
                vehicles[block_id] = (tid, date, STOPPED_AT, 0, dist[0], 0.0)
                continue
            i = max(k for k in range(len(a)) if a[k] <= s)
            if s < d[i]:
                vehicles[block_id] = (tid, date, STOPPED_AT, i, dist[i], 0.0)
            else:
                span = a[i + 1] - d[i]
                vehicles[block_id] = (tid, date, IN_TRANSIT_TO, i + 1,
                                      dist[i] + (dist[i + 1] - dist[i]) * (s - d[i]) / span,
                                      (dist[i + 1] - dist[i]) / span)
    return vehicles, trips


def along(feed, shape_id, dist):
    """(lon, lat, bearing) at dist metres along a published shape."""
    pts, cum = feed["shapes"][shape_id]
    dist = min(max(dist, 0.0), cum[-1])
    j = min(bisect.bisect_right(cum, dist) - 1, len(pts) - 2)
    (x0, y0), (x1, y1) = pts[j], pts[j + 1]
    f = (dist - cum[j]) / (cum[j + 1] - cum[j])
    return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, math.degrees(math.atan2(x1 - x0, y1 - y0)) % 360


def off_shape(feed, shape_id, lon, lat):
    """Metres from a point to a published shape."""
    pts, _ = feed["shapes"][shape_id]
    px, py = lon * M, lat * M
    best = math.inf
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        ax, ay, bx, by = x0 * M, y0 * M, x1 * M, y1 * M
        dx, dy = bx - ax, by - ay
        f = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(px - ax - f * dx, py - ay - f * dy))
    return best


# -- the feeds against the schedule


@pytest.mark.parametrize("iso", MOMENTS)
def test_vehicle_positions_follow_the_schedule(model, feed, iso):
    t = ts(iso)
    msg = decode(realtime.feed(model, "vehicle-positions", t))
    want, _ = expected(feed, t)
    units = {unit(feed, b, w[1])[0]: b for b, w in want.items()}
    assert len(units) == len(want), "one unit per vehicle"
    assert [e.id for e in msg.entity] == sorted(units, key=str.encode), "sorted by entity id, the unit id"
    got = {e.id: e.vehicle for e in msg.entity}
    for unit_id, vp in got.items():
        block_id = units[unit_id]
        tid, date, status, i, dist, speed = want[block_id]
        trip = feed["trips"][tid]
        rows = feed["stop_times"][tid]
        assert vp.trip.trip_id == tid
        assert vp.trip.route_id == trip["route_id"] and vp.trip.route_id in feed["routes"]
        assert vp.trip.direction_id == int(trip["direction_id"])
        assert vp.trip.start_date == date.strftime("%Y%m%d")
        assert vp.trip.start_time == rows[0]["departure_time"]
        assert vp.trip.schedule_relationship == rt.TripDescriptor.SCHEDULED
        assert trip["block_id"] == block_id
        assert (vp.vehicle.id, vp.vehicle.label) == unit(feed, block_id, date) == (unit_id, unit_id.split("/")[1])
        assert vp.current_status == status
        assert vp.current_stop_sequence == i + 1 == int(rows[i]["stop_sequence"])
        assert vp.stop_id == rows[i]["stop_id"] and vp.stop_id in feed["stops"]
        assert vp.timestamp == t
        lon, lat, bearing = along(feed, trip["shape_id"], dist)
        assert math.hypot((vp.position.longitude - lon) * M, (vp.position.latitude - lat) * M) < 0.05
        assert off_shape(feed, trip["shape_id"], vp.position.longitude, vp.position.latitude) < 0.05
        assert abs((vp.position.bearing - bearing + 180) % 360 - 180) < 0.001
        assert vp.position.speed == pytest.approx(speed, abs=1e-4)


@pytest.mark.parametrize("iso", MOMENTS)
def test_trip_updates_follow_the_schedule(model, feed, iso):
    t = ts(iso)
    msg = decode(realtime.feed(model, "trip-updates", t))
    vehicles, want = expected(feed, t)
    on = {(tid, d.strftime("%Y%m%d")): (block, d) for block, (tid, d, *_) in vehicles.items()}
    got = {e.id: e.trip_update for e in msg.entity}
    assert set(got) == {f"{tid}@{d.strftime('%Y%m%d')}" for tid, d in want}
    for eid, tu in got.items():
        tid, ymd = eid.split("@")
        trip = feed["trips"][tid]
        rows = feed["stop_times"][tid]
        midnight = calendar.timegm(datetime.datetime.strptime(ymd, "%Y%m%d").timetuple())
        assert runs_on(feed, trip["service_id"], datetime.datetime.strptime(ymd, "%Y%m%d").date())
        assert (tu.trip.trip_id, tu.trip.route_id, tu.trip.start_date, tu.trip.start_time) == (
            tid, trip["route_id"], ymd, rows[0]["departure_time"])
        if (tid, ymd) in on:
            block, d = on[(tid, ymd)]
            assert trip["block_id"] == block
            assert (tu.vehicle.id, tu.vehicle.label) == unit(feed, block, d)
        else:
            assert not tu.HasField("vehicle"), "a trip whose vehicle is not on it has no vehicle descriptor"
        assert tu.timestamp == t and tu.delay == 0 and tu.HasField("delay")
        left = [r for r in rows if midnight + schedule.secs(r["departure_time"]) > t]
        assert [u.stop_sequence for u in tu.stop_time_update] == [int(r["stop_sequence"]) for r in left]
        for u, r in zip(tu.stop_time_update, left):
            assert u.stop_id == r["stop_id"]
            assert u.arrival.time == midnight + schedule.secs(r["arrival_time"])
            assert u.departure.time == midnight + schedule.secs(r["departure_time"])
            assert u.arrival.delay == 0 and u.departure.delay == 0 and u.arrival.HasField("delay")
            assert u.schedule_relationship == rt.TripUpdate.StopTimeUpdate.SCHEDULED


@pytest.mark.parametrize("iso", MOMENTS)
def test_vehicles_and_trip_updates_agree(model, iso):
    t = ts(iso)
    vp = decode(realtime.feed(model, "vehicle-positions", t))
    tu = decode(realtime.feed(model, "trip-updates", t))
    updates = {(e.trip_update.trip.trip_id, e.trip_update.trip.start_date): e.trip_update for e in tu.entity}
    for e in vp.entity:
        key = (e.vehicle.trip.trip_id, e.vehicle.trip.start_date)
        assert key in updates, "every vehicle's trip has a TripUpdate"
        assert updates[key].vehicle.id == e.vehicle.vehicle.id
        assert updates[key].vehicle.label == e.vehicle.vehicle.label
    vehicles = {(e.vehicle.trip.trip_id, e.vehicle.trip.start_date) for e in vp.entity}
    for key, u in updates.items():
        first = u.stop_time_update[0]
        if first.stop_sequence > 1:
            assert key in vehicles, "every trip in progress has a vehicle"


def test_headers_order_and_ids(model):
    for iso in MOMENTS:
        t = ts(iso)
        for name in realtime.FEEDS:
            msg = decode(realtime.feed(model, name, t))
            assert msg.header.gtfs_realtime_version == "2.0"
            assert msg.header.incrementality == rt.FeedHeader.FULL_DATASET
            assert msg.header.timestamp == t
            ids = [e.id for e in msg.entity]
            assert ids == sorted(ids, key=str.encode) and len(set(ids)) == len(ids)


def test_alerts_is_a_valid_empty_feed(model):
    data = realtime.feed(model, "alerts", ts("2027-03-01T08:00:00"))
    msg = decode(data)
    assert msg.IsInitialized() and len(msg.entity) == 0
    assert msg.header.timestamp == ts("2027-03-01T08:00:00")


def test_after_midnight_belongs_to_the_previous_service_date(model):
    for iso, prev, service in (("2027-03-02T00:30:00", "20270301", "weekday"),
                               ("2027-03-06T00:30:00", "20270305", "weekday"),
                               ("2027-03-07T00:30:00", "20270306", "weekend"),
                               ("2027-03-08T00:30:00", "20270307", "weekend")):
        msg = decode(realtime.feed(model, "vehicle-positions", ts(iso)))
        assert msg.entity, iso
        for e in msg.entity:
            assert e.vehicle.trip.start_date == prev
            assert f"/{service}/" in e.vehicle.trip.trip_id


def test_no_service_in_the_small_hours(model):
    for iso in ("2027-03-01T03:00:00", "2027-03-06T05:30:00", "2027-03-07T06:00:00"):
        assert len(decode(realtime.feed(model, "vehicle-positions", ts(iso))).entity) == 0


# -- each row of the position table, at any second


def block_of(model, block_id):
    service = block_id.split("/")[2]
    return next(b for b in model.blocks[service] if b.block_id == block_id)


DATE = datetime.date(2027, 3, 1).toordinal()


@pytest.mark.parametrize("block_id", ["route/bus-7/weekday/1", "line/subway-v/weekday/1", "line/rail-r1/weekday/1"])
def test_position_table_rows(model, block_id):
    b = block_of(model, block_id)
    pull_out = b.trips[0].departure - b.start
    x = model.trip_times[b.trips[0].trip_id]
    pattern = b.trips[0].pattern

    # From pull-out: waiting at stop 1. (Not in service before it: test_vehicle_positions_follow_the_schedule.)
    v = model.vehicle_at(b, DATE, b.start)
    assert (v.trip.trip.trip_id, v.status, v.stop, v.speed) == (x.trip.trip_id, STOPPED_AT, 0, 0.0)
    assert v.dist == x.dist[0] and pull_out in (240, 300)
    # Each stop: dwelling from arrival to departure, then moving at constant speed to the next.
    for i in range(len(x.arr) - 1):
        if x.dep[i] > x.arr[i]:
            for s in (x.arr[i], x.dep[i] - 1):
                v = model.vehicle_at(b, DATE, s)
                assert (v.status, v.stop, v.dist, v.speed) == (STOPPED_AT, i, x.dist[i], 0.0)
        span = x.arr[i + 1] - x.dep[i]
        for s in (x.dep[i], x.dep[i] + span // 2, x.arr[i + 1] - 1):
            v = model.vehicle_at(b, DATE, s)
            assert (v.status, v.stop) == (IN_TRANSIT_TO, i + 1)
            assert v.dist == pytest.approx(x.dist[i] + (x.dist[i + 1] - x.dist[i]) * (s - x.dep[i]) / span)
            assert v.speed == pytest.approx((x.dist[i + 1] - x.dist[i]) / span)
            lon, lat, bearing = realtime.point_along(pattern, v.dist)
            assert (v.lon, v.lat, v.bearing) == (lon, lat, bearing)
    # The last stop: moving towards it until the arrival; then on the next trip, waiting at its first stop.
    v = model.vehicle_at(b, DATE, x.arr[-1] - 1)
    assert (v.status, v.stop) == (IN_TRANSIT_TO, len(x.arr) - 1)
    v = model.vehicle_at(b, DATE, x.arr[-1])
    assert b.trips[1].departure - x.arr[-1] <= realtime.MAX_TURNAROUND
    assert v.trip.trip.trip_id == b.trips[1].trip_id and (v.status, v.stop) == (STOPPED_AT, 0)
    # After the block's last arrival: out of service.
    assert b.end == b.trips[-1].arrival
    v = model.vehicle_at(b, DATE, b.end - 1)
    assert v.trip.trip.trip_id == b.trips[-1].trip_id and v.status == IN_TRANSIT_TO


def gaps(model, service="weekday"):
    """(block, index of the trip after the gap, gap seconds) for every wait between trips."""
    for b in model.blocks[service]:
        for k in range(1, len(b.trips)):
            yield b, k, b.trips[k].departure - b.trips[k - 1].arrival


def test_short_turnarounds_stay_in_the_feed(model):
    short = [(b, k, g) for b, k, g in gaps(model) if g <= realtime.MAX_TURNAROUND]
    assert len(short) > 100
    for b, k, g in short:
        for s in range(b.trips[k - 1].arrival, b.trips[k].departure):
            v = model.vehicle_at(b, DATE, s)
            assert v.in_service and v.activity == realtime.TURNAROUND and v.trip.trip.trip_id == b.trips[k].trip_id and v.status == STOPPED_AT


def test_long_gaps_lay_the_vehicle_over_or_send_it_to_the_depot(model):
    long = [(b, k, g) for b, k, g in gaps(model) if g > realtime.MAX_TURNAROUND]
    assert long
    depot = 0
    for b, k, g in long:
        before, dep = b.trips[k - 1].arrival, b.trips[k].departure
        link = model.plan.link(b.trips[k - 1], b.trips[k])
        v = model.vehicle_at(b, DATE, before)
        if link.kind == vehicle_day.DEPOT:
            depot += 1
            assert v.activity == realtime.DEADHEAD and v.move.kind == vehicle_day.PULL_IN or dep - before <= b.pull_out
            out = model.vehicle_at(b, DATE, dep - b.pull_out - 1)
            assert (out.activity, out.in_service, out.move.kind) == (realtime.DEADHEAD, False, vehicle_day.PULL_OUT)
            assert out.move.trip.trip.trip_id == b.trips[k].trip_id, "the model knows where a deadhead is going"
        else:
            assert link.kind == vehicle_day.LAYOVER
            assert v.activity == realtime.LAID_OVER or dep - before <= b.pull_out
            parked = model.vehicle_at(b, DATE, dep - b.pull_out - 1)
            assert (parked.activity, parked.in_service) == (realtime.LAID_OVER, False) or g <= b.pull_out
            assert parked.trip.trip.trip_id == b.trips[k].trip_id, "the model still knows where a laid-over vehicle is"
        v = model.vehicle_at(b, DATE, dep - b.pull_out)
        assert v.activity == realtime.WAITING and v.trip.trip.trip_id == b.trips[k].trip_id and (v.status, v.stop, v.speed) == (STOPPED_AT, 0, 0.0)
    assert depot


def test_the_feed_filters_the_state(model):
    """The state keeps every vehicle of the day, parked ones included; only the serializers hide them."""
    t = ts("2027-03-01T12:00:00")
    st = model.state(t)
    parked = [v for v in st.vehicles if not v.in_service]
    assert parked and all(v.activity in (realtime.LAID_OVER, realtime.IN_DEPOT, realtime.DEADHEAD) for v in parked)
    ids = {e.id for e in decode(realtime.feed(model, "vehicle-positions", t)).entity}
    assert ids == {model.unit(v.block, v.date)[0] for v in st.vehicles if v.in_service}
    for p in st.trips:
        if p.vehicle is not None and not p.vehicle.in_service:
            entity = next(e for e in decode(realtime.feed(model, "trip-updates", t)).entity
                          if e.id == realtime.trip_entity_id(p))
            assert not entity.trip_update.HasField("vehicle")
            break


def test_not_in_service_before_the_first_trip_or_after_the_last(model):
    for b in model.blocks["weekday"]:
        v = model.vehicle_at(b, DATE, b.start - 1)
        assert (v.activity, v.move.kind, v.in_service) == (realtime.DEADHEAD, vehicle_day.PULL_OUT, False)
        assert model.vehicle_at(b, DATE, b.start).activity == realtime.WAITING
        assert model.vehicle_at(b, DATE, b.end - 1).activity == realtime.ON_TRIP
        v = model.vehicle_at(b, DATE, b.end)
        assert (v.activity, v.in_service) == (realtime.DEADHEAD, False) and v.move.kind == vehicle_day.PULL_IN


@pytest.mark.parametrize("route_id", ["route/bus-7", "line/subway-c", "line/rail-r2", "route/bus-1"])
def test_position_at_each_departure_is_the_stop(model, route_id):
    """At each stop's departure, the vehicle stands at the stop: the stop's point on the shape, which N4
    keeps within 3 m of the stop's coordinates."""
    b = next(b for b in model.blocks["weekday"] if b.block_id.startswith(route_id + "/"))
    x = model.trip_times[b.trips[1].trip_id]
    for i, st in enumerate(x.trip.stop_times[:-1]):
        v = model.vehicle_at(b, DATE, x.dep[i])
        lon, lat, _ = realtime.point_along(x.trip.pattern, x.dist[i])
        assert (v.lon, v.lat) == (lon, lat)
        assert math.hypot((v.lon - st.stop.lon) * M, (v.lat - st.stop.lat) * M) <= 3.0, st.stop.stop_id
    v = model.vehicle_at(b, DATE, x.arr[-1] - 1)
    last = x.trip.stop_times[-1].stop
    assert math.hypot((v.lon - last.lon) * M, (v.lat - last.lat) * M) <= 3.0 + v.speed


def test_bearing_at_vertices_and_ends(model):
    p = model.blocks["weekday"][0].trips[0].pattern
    for j in range(len(p.shape) - 1):
        (x0, y0), (x1, y1) = p.shape[j], p.shape[j + 1]
        want = math.degrees(math.atan2(x1 - x0, y1 - y0)) % 360
        assert realtime.point_along(p, p.shape_dist[j])[2] == want, "a shape point takes the leaving segment"
    assert realtime.point_along(p, p.shape_dist[-1])[2] == want, "the end takes the last segment"
    assert realtime.point_along(p, p.shape_dist[-1] + 5)[:2] == tuple(p.shape[-1])
    assert realtime.point_along(p, -5)[:2] == tuple(p.shape[0])


def test_blocks_move_continuously(model):
    """Sweep the longest block of each line and route every 5 seconds of its day: no jumps, including
    from one trip to the next."""
    fastest = max(m["speed_kmh"] for m in model.schedule.modes.values()) / 3.6
    longest = {}
    for b in model.blocks["weekday"]:
        r = b.trips[0].route_id
        if r not in longest or b.end - b.start > longest[r].end - longest[r].start:
            longest[r] = b
    for b in longest.values():
        prev = None
        for s in range(b.start, b.end, 5):
            v = model.vehicle_at(b, DATE, s)
            if not v.in_service:
                prev = None                      # parked between runs: out of the feed
                continue
            if prev is not None:
                jump = math.hypot((v.lon - prev.lon) * M, (v.lat - prev.lat) * M)
                assert jump <= fastest * 5 * 1.5 + 0.5, (b.block_id, s)
            prev = v


# -- determinism


def all_bytes(model, moments, fmts=("pb", "json")):
    return {(iso, name, f): realtime.feed(model, name, ts(iso), fmt=f)
            for iso in moments for name in realtime.FEEDS for f in fmts}


def test_same_inputs_same_bytes(model):
    a = all_bytes(model, MOMENTS)
    b = all_bytes(model, MOMENTS)
    assert a == b


def test_order_of_requests_does_not_matter(model):
    forward = all_bytes(model, MOMENTS, ("pb",))
    fresh = realtime.Model(schedule.build(world.load(REPO)))
    shuffled = list(MOMENTS)
    random.Random(7).shuffle(shuffled)
    backward = all_bytes(fresh, list(reversed(MOMENTS)) + shuffled, ("pb",))
    assert forward == {k: backward[k] for k in forward}


def test_the_seed_does_not_change_the_baseline(model):
    t = ts("2027-03-01T08:00:00")
    for name in realtime.FEEDS:
        assert realtime.feed(model, name, t, seed=0) == realtime.feed(model, name, t, seed=4294967295)
        assert realtime.feed(model, name, t, "baseline", 7) == realtime.feed(model, name, t, profiles.BASELINE)
    with pytest.raises(profiles.UnknownName):
        model.state(t, "storm")


DIGEST = """
import hashlib, sys
from null_island import realtime, schedule, world
m = realtime.Model(schedule.build(world.load(sys.argv[1])))
h = hashlib.sha256()
for t in map(int, sys.argv[2:]):
    for name in realtime.FEEDS:
        for f in ("pb", "json"):
            h.update(realtime.feed(m, name, t, fmt=f))
print(h.hexdigest())
"""


def test_two_processes_give_the_same_bytes(model):
    moments = [str(ts(iso)) for iso in MOMENTS[:6]]
    h = hashlib.sha256()
    for t in map(int, moments):
        for name in realtime.FEEDS:
            for f in ("pb", "json"):
                h.update(realtime.feed(model, name, t, fmt=f))
    run = [sys.executable, "-c", DIGEST, str(REPO), *moments]
    one = subprocess.run(run, capture_output=True, text=True, check=True, env={"PYTHONHASHSEED": "1"})
    two = subprocess.run(run, capture_output=True, text=True, check=True, env={"PYTHONHASHSEED": "2"})
    assert one.stdout.strip() == two.stdout.strip() == h.hexdigest()


def test_past_present_and_future_work_alike(model):
    """The same weekday and time in 2026, now and 2098 give the same trips in the same places; only the dates,
    the timestamps and the units that work the blocks differ, since the fleet's assignment is drawn for each
    date. Nothing is replayed to get there."""
    now = int(datetime.datetime.now(datetime.timezone.utc).timestamp())
    today = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).date()
    monday = today - datetime.timedelta(days=today.weekday())
    days = [datetime.date(2026, 3, 2), monday, datetime.date(2098, 3, 3)]
    assert all(d.weekday() == 0 for d in days)
    seen = []
    for d in days:
        t = calendar.timegm(d.timetuple()) + 8 * 3600
        fresh = realtime.Model(schedule.build(world.load(REPO))) if d is days[0] else model
        msg = decode(realtime.feed(fresh, "vehicle-positions", t))
        seen.append(sorted((e.vehicle.trip.trip_id, e.vehicle.position.latitude, e.vehicle.position.longitude,
                            e.vehicle.current_status, e.vehicle.stop_id) for e in msg.entity))
        assert msg.header.timestamp == t
        assert {e.vehicle.trip.start_date for e in msg.entity} == {d.strftime("%Y%m%d")}
    assert seen[0] and seen[0] == seen[1] == seen[2]


def test_json_is_the_same_message(model):
    t = ts("2027-03-01T08:00:00")
    for name in realtime.FEEDS:
        pb = decode(realtime.feed(model, name, t))
        js = json_format.Parse(realtime.feed(model, name, t, fmt="json").decode(), rt.FeedMessage())
        assert js == pb


def test_calendar_range(model):
    assert not model.in_range(ts("2025-12-31T23:59:55"))
    assert model.in_range(ts("2026-01-01T00:00:00"))
    assert model.in_range(ts("2099-12-31T23:59:55"))
    assert not model.in_range(ts("2100-01-01T00:00:00"))
    # The first service date has no trips from the day before it.
    assert len(decode(realtime.feed(model, "vehicle-positions", ts("2026-01-01T00:30:00"))).entity) == 0


JS_VERSION = "3.0.0"
JS = """
const fs = require("fs");
const { transit_realtime } = require("gtfs-realtime-bindings");
const out = {};
for (const path of process.argv.slice(2)) {
  const msg = transit_realtime.FeedMessage.decode(fs.readFileSync(path));
  out[path] = transit_realtime.FeedMessage.toObject(msg, { longs: String, enums: String });
}
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif("not config.getoption('--gtfs-rt-js')", reason="needs --gtfs-rt-js, node and npm")
def test_feeds_decode_with_another_library(model, tmp_path):
    """MobilityData's JavaScript bindings (protobuf.js) read the feeds the Python bindings wrote."""
    subprocess.run(["npm", "install", "--prefix", str(tmp_path), "--no-save", "--silent",
                    f"gtfs-realtime-bindings@{JS_VERSION}"], check=True)
    (tmp_path / "decode.js").write_text(JS)
    t = ts("2026-12-14T08:00:00")            # a weekday peak with realistic's slow zone alert
    paths = {}
    for name in realtime.FEEDS:
        paths[name] = tmp_path / f"{name}.pb"
        paths[name].write_bytes(realtime.feed(model, name, t, profiles.REALISTIC))
    out = subprocess.run(["node", str(tmp_path / "decode.js"), *map(str, paths.values())], cwd=tmp_path,
                         capture_output=True, text=True, check=True).stdout
    decoded = json.loads(out)
    for name, path in paths.items():
        js = decoded[str(path)]
        py = decode(path.read_bytes())
        assert js["header"]["gtfsRealtimeVersion"] == "2.0" and js["header"]["timestamp"] == str(t)
        assert [e["id"] for e in js.get("entity", [])] == [e.id for e in py.entity]
    vp = decoded[str(paths["vehicle-positions"])]["entity"][0]["vehicle"]
    py = decode(paths["vehicle-positions"].read_bytes()).entity[0].vehicle
    assert vp["trip"]["tripId"] == py.trip.trip_id and vp["currentStatus"] in ("STOPPED_AT", "IN_TRANSIT_TO")
    assert vp["position"]["latitude"] == pytest.approx(py.position.latitude)
    al = decoded[str(paths["alerts"])]["entity"][0]["alert"]
    py_al = decode(paths["alerts"].read_bytes()).entity[0].alert
    assert al["cause"] == "MAINTENANCE" and al["effect"] == "SIGNIFICANT_DELAYS"
    assert al["headerText"]["translation"][0]["text"] == py_al.header_text.translation[0].text
    assert len(al["activePeriod"]) == len(py_al.active_period) and len(al["informedEntity"]) == 3
    tu = decoded[str(paths["trip-updates"])]["entity"][0]["tripUpdate"]
    first = decode(paths["trip-updates"].read_bytes()).entity[0].trip_update
    assert len(tu["stopTimeUpdate"]) == len(first.stop_time_update)


JS_GZIP = """
const fs = require("fs");
const zlib = require("zlib");
const { transit_realtime } = require("gtfs-realtime-bindings");
const out = {};
for (const path of process.argv.slice(2)) {
  const msg = transit_realtime.FeedMessage.decode(zlib.gunzipSync(fs.readFileSync(path)));
  out[path] = transit_realtime.FeedMessage.toObject(msg, { longs: String, enums: String });
}
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif("not config.getoption('--gtfs-rt-js')", reason="needs --gtfs-rt-js, node and npm")
def test_compressed_feeds_decode_with_another_library(tmp_path):
    """The feeds as the service sends them to a client that accepts gzip, read by Node's gunzip and the JavaScript
    bindings, and by Python's gzip and bindings: the same entities as the uncompressed feed
    (specs/api/endpoints.md#compression)."""
    import gzip
    from starlette.testclient import TestClient
    from null_island import service
    subprocess.run(["npm", "install", "--prefix", str(tmp_path), "--no-save", "--silent",
                    f"gtfs-realtime-bindings@{JS_VERSION}"], check=True)
    (tmp_path / "decode.js").write_text(JS_GZIP)
    client = TestClient(service.create_app(REPO))
    paths, plain = {}, {}
    for name, query in (("vehicle-positions", ""), ("vehicle-positions", "&non_revenue=1"), ("trip-updates", ""),
                        ("alerts", "&format=json")):
        url = f"/gtfs-rt/{name}?at=2027-03-01T12:00:00Z{query}"
        with client.stream("GET", url, headers={"Accept-Encoding": "gzip"}) as r:
            assert r.headers["content-encoding"] == "gzip" and "Accept-Encoding" in r.headers["vary"], url
            wire = b"".join(r.iter_raw())
        plain[url] = client.get(url, headers={"Accept-Encoding": "identity"}).content
        assert gzip.decompress(wire) == plain[url], url
        if "format=json" in url:
            continue
        paths[url] = tmp_path / f"{len(paths)}.pb.gz"
        paths[url].write_bytes(wire)
    out = subprocess.run(["node", str(tmp_path / "decode.js"), *map(str, paths.values())], cwd=tmp_path,
                         capture_output=True, text=True, check=True).stdout
    decoded = json.loads(out)
    for url, path in paths.items():
        js, py = decoded[str(path)], decode(plain[url])
        assert js["header"]["timestamp"] == str(py.header.timestamp), url
        assert [e["id"] for e in js.get("entity", [])] == [e.id for e in py.entity] and py.entity, url


@pytest.mark.skipif("not config.getoption('--gtfs-rt-js')", reason="needs --gtfs-rt-js, node and npm")
def test_cancellations_decode_with_another_library(model, tmp_path):
    """The JavaScript bindings read a CANCELED trip and a SKIPPED stop as the Python bindings wrote them."""
    subprocess.run(["npm", "install", "--prefix", str(tmp_path), "--no-save", "--silent",
                    f"gtfs-realtime-bindings@{JS_VERSION}"], check=True)
    (tmp_path / "decode.js").write_text(JS)
    t = ts("2026-12-15T12:20:00")            # route 3 trips cancelled and Bridgehead skipped under realistic
    path = tmp_path / "trip-updates.pb"
    path.write_bytes(realtime.feed(model, "trip-updates", t, profiles.REALISTIC))
    out = subprocess.run(["node", str(tmp_path / "decode.js"), str(path)], cwd=tmp_path,
                         capture_output=True, text=True, check=True).stdout
    js = {e["id"]: e["tripUpdate"] for e in json.loads(out)[str(path)]["entity"]}
    py = {e.id: e.trip_update for e in decode(path.read_bytes()).entity}
    assert list(js) == list(py)
    cancelled = [k for k, u in js.items() if u["trip"].get("scheduleRelationship") == "CANCELED"]
    assert cancelled and all("stopTimeUpdate" not in js[k] and "vehicle" not in js[k] for k in cancelled)
    skipped = [s for u in js.values() for s in u.get("stopTimeUpdate", []) if s.get("scheduleRelationship") == "SKIPPED"]
    assert skipped and all("arrival" not in s and "departure" not in s for s in skipped)
    assert {s["stopId"] for s in skipped} == {"station/bridgehead/rail-r2"}


@pytest.mark.skipif("not config.getoption('--gtfs-rt-js')", reason="needs --gtfs-rt-js, node and npm")
def test_the_non_revenue_flag_decodes_with_another_library(model, tmp_path):
    """The JavaScript bindings read a deadheading vehicle's entity, with no trip, as the Python bindings wrote it
    (specs/behaviors/non-revenue.md#the-non-revenue-flag)."""
    subprocess.run(["npm", "install", "--prefix", str(tmp_path), "--no-save", "--silent",
                    f"gtfs-realtime-bindings@{JS_VERSION}"], check=True)
    (tmp_path / "decode.js").write_text(JS)
    t = ts("2027-03-01T12:00:00")            # in service, laid over and deadheading
    path = tmp_path / "vehicle-positions.pb"
    path.write_bytes(realtime.feed(model, "vehicle-positions", t, profiles.REALISTIC, non_revenue=True))
    out = subprocess.run(["node", str(tmp_path / "decode.js"), str(path)], cwd=tmp_path,
                         capture_output=True, text=True, check=True).stdout
    js = {e["id"]: e["vehicle"] for e in json.loads(out)[str(path)]["entity"]}
    py = {e.id: e.vehicle for e in decode(path.read_bytes()).entity}
    assert list(js) == list(py)
    out_of_service = [k for k, v in py.items() if not v.HasField("trip")]
    assert out_of_service and len(out_of_service) < len(py)
    for k in out_of_service:
        assert sorted(js[k]) == ["position", "timestamp", "vehicle"]
        assert js[k]["vehicle"] == {"id": py[k].vehicle.id, "label": py[k].vehicle.label}
        assert js[k]["timestamp"] == str(t)
        assert js[k]["position"]["latitude"] == pytest.approx(py[k].position.latitude)
        assert js[k]["position"]["longitude"] == pytest.approx(py[k].position.longitude)
