"""Routes 9, 10 and 11 across downtown (specs/world/transit-network.md#downtown-bus-routes): their streets, stops,
headways and layovers (specs/world/service.md#layovers-on-the-downtown-routes), the corridor they share, the stops
where they cross, and proof that adding them changed nothing for the routes that were there before."""
import calendar
import datetime
import shutil

import pytest
from google.transit import gtfs_realtime_pb2

from conftest import ALIGNMENTS, REPO
from null_island import gtfs, profiles, realtime, schedule, streets, world

NEW = ("bus-9", "bus-10", "bus-11")
NEW_IDS = tuple(f"route/{r}" for r in NEW)
NEW_STOPS = [f"bus-{n:04d}" for n in range(100, 116)]


@pytest.fixture(scope="module")
def built():
    w = world.load(REPO)
    return w, schedule.build(w), streets.build(w)


def metres(a, b):
    return streets._dist(streets._xy(a), streets._xy(b))


def route(s, rid):
    return next(r for r in s.routes if r.route_id == f"route/{rid}")


def stop_ids(s, rid, direction=0):
    return [x.stop_id for x in route(s, rid).patterns[direction].stops]


def test_the_routes(built):
    w, _, _ = built
    got = {r["id"]: (r["ref"], r["name"], r["colour"]) for r in w.records("routes") if r["id"] in NEW}
    assert got == {"bus-9": ("9", "Crosstown", "#e8a317"), "bus-10": ("10", "East Second Avenue", "#3a9e48"),
                   "bus-11": ("11", "Zero Market Connector", "#00acc1")}
    colours = [r["colour"] for r in w.records("routes")] + [r["colour"] for r in w.records("lines")]
    assert len(set(c for c in colours if c != "#2b2b2b")) == len(colours) - 2   # the two rail lines share one


def test_stops_and_their_order(built):
    _, s, _ = built
    assert stop_ids(s, "bus-9") == [f"stop/{x}" for x in
                                    ("bus-0100", "bus-0101", "bus-0102", "bus-0103", "bus-0104", "bus-0105", "bus-0106")]
    assert stop_ids(s, "bus-10") == [f"stop/{x}" for x in ("bus-0107", "bus-0108", "bus-0109", "bus-0104", "bus-0110",
                                                           "bus-0111", "bus-0112", "bus-0113")]
    assert stop_ids(s, "bus-11") == [f"stop/{x}" for x in
                                     ("bus-0100", "bus-0114", "bus-0115", "bus-0087", "bus-0088", "bus-0112", "bus-0113")]
    for rid in NEW:
        assert stop_ids(s, rid, 1) == stop_ids(s, rid)[::-1]
    # New stops take the next numbers; none of the old 99 moved or was renumbered.
    ids = sorted(r["id"] for r in world.load(REPO).records("stops"))
    assert ids == [f"bus-{n:04d}" for n in range(1, 116)]


def test_stops_two_to_three_blocks_apart(built):
    _, s, _ = built
    for rid in NEW:
        d = route(s, rid).patterns[0].dist
        gaps = [b - a for a, b in zip(d, d[1:])]
        # 400 to 800 m, except a terminus beside its station and route 9's gap past the detour path.
        odd = [round(g) for g in gaps if not 395 <= g <= 805]
        assert odd == {"bus-9": [1001], "bus-10": [149], "bus-11": [149]}[rid], rid


def test_shapes_on_roads_and_stops_on_shapes(built):
    _, s, st = built
    for rid in NEW:
        for d in (0, 1):
            p = st.patterns[f"route/{rid}/{d}"]
            assert p.runs and all(r.segment.startswith("grid-") for r in p.runs)
            pat = route(s, rid).patterns[d]
            assert pat.dist == sorted(pat.dist) and pat.dist[0] == 0
            assert abs(pat.dist[-1] - pat.shape_dist[-1]) < 0.01
    assert st.unmatched == {}


def test_termini_are_mid_block(built):
    _, s, st = built
    points = [i.point for i in st.intersections.values()]
    for rid in NEW:
        for stop in (route(s, rid).patterns[0].stops[0], route(s, rid).patterns[0].stops[-1]):
            far = min(metres((stop.lon, stop.lat), p) for p in points)
            assert far >= 50, (rid, stop.stop_id, far)


def test_headways(built):
    _, s, _ = built
    for rid, minutes in (("bus-9", 6), ("bus-10", 15), ("bus-11", 15)):
        for svc in ("weekday", "weekend"):
            for d in (0, 1):
                deps = sorted(t.departure for t in s.trips if t.route_id == f"route/{rid}" and t.service_id == svc
                              and t.direction_id == d)
                assert deps[0] == (5 if svc == "weekday" else 7) * 3600
                assert {b - a for a, b in zip(deps, deps[1:])} == {minutes * 60}, (rid, svc, d)
                assert deps[-1] < 25 * 3600


def test_layovers_from_3_to_5_minutes(built):
    _, s, _ = built
    want = {"bus-9": (784, 296, 6), "bus-10": (633, 267, 2), "bus-11": (649, 251, 2)}
    for rid, (run, layover, buses) in want.items():
        for svc in ("weekday", "weekend"):
            trips = [t for t in s.trips if t.route_id == f"route/{rid}" and t.service_id == svc]
            assert {t.arrival - t.departure for t in trips} == {run}
            blocks = {}
            for t in sorted(trips, key=lambda t: t.departure):
                blocks.setdefault(t.block_id, []).append(t)
            assert len(blocks) == buses
            waits = {b.departure - a.arrival for ts in blocks.values() for a, b in zip(ts, ts[1:])}
            assert waits == {layover} and 180 <= layover <= 300, (rid, svc, waits)


def test_the_shared_corridor(built):
    _, _, st = built
    seven = {r.segment: r.forward for r in st.patterns["route/bus-7/0"].runs}
    eleven = {r.segment: r.forward for r in st.patterns["route/bus-11/0"].runs}
    same = [seg for seg in eleven if seg in seven and seven[seg] == eleven[seg]]
    assert same == [f"grid-y-4/grid-x{a:+d}/grid-x{a + 1:+d}" for a in range(-4, 2)]
    assert all(seven[x] for x in same)   # eastbound, the road's coordinate order
    assert sum(st.segments[x].length for x in same) > 1190


def test_crossings_for_transfers(built):
    w, s, st = built
    served = {}
    for r in s.routes:
        for x in r.patterns[0].stops:
            served.setdefault(x.stop_id, set()).add(r.route_id)
    assert served["stop/bus-0104"] == {"route/bus-9", "route/bus-10"}
    assert served["stop/bus-0112"] == {"route/bus-10", "route/bus-11"}
    assert served["stop/bus-0113"] == {"route/bus-10", "route/bus-11"}
    assert served["stop/bus-0100"] == {"route/bus-9", "route/bus-11"}
    assert served["stop/bus-0087"] == served["stop/bus-0088"] == {"route/bus-7", "route/bus-11"}
    # At right angles: one route runs along a street there, the other along an avenue.
    for stop, a, b in (("bus-0104", "bus-9", "bus-10"), ("bus-0112", "bus-11", "bus-10")):
        x = next(r for r in w.records("stops") if r["id"] == stop)
        ia = next(i for i in st.intersections.values()
                  if metres(i.point, (x["lon"], x["lat"])) < 1)
        assert any(r.startswith("grid-x") for r in ia.roads) and any(r.startswith("grid-y") for r in ia.roads)
        for rid in (a, b):
            assert ia.id in st.patterns[f"route/{rid}/0"].intersections
    # Beside a station: Zero Market's bus stop is within 60 m of the rail station, Longitude's of the subway.
    stations = {r["id"]: r for r in w.records("stations")}
    stops = {r["id"]: r for r in w.records("stops")}
    for stop, station in (("bus-0113", "zero-market"), ("bus-0100", "longitude"), ("bus-0106", "compass-row"),
                          ("bus-0107", "plumb-street")):
        a, b = stops[stop], stations[station]
        assert metres((a["lon"], a["lat"]), (b["lon"], b["lat"])) < 105, stop


def test_no_new_stop_on_a_detour_path(built):
    w, _, _ = built
    paths = [d["path"] for d in w.records("detours")]
    stops = {r["id"]: r for r in w.records("stops")}
    for sid in NEW_STOPS:
        p = streets._xy((stops[sid]["lon"], stops[sid]["lat"]))
        for path in paths:
            xy = [streets._xy(c) for c in path]
            near = min(streets._project(p, a, b)[1] for a, b in zip(xy, xy[1:]))
            assert near > 20, sid


def without_the_new_routes(w):
    """The world as it was before routes 9, 10 and 11."""
    for rid in NEW:
        w.remove(f"world/transit/routes/{rid}.toml")
        shutil.rmtree(w.path(f"world/transit/route-stops/{rid}"))
    for sid in NEW_STOPS:
        w.remove(f"world/transit/stops/{sid}.toml")
    for sid in ("bus-0087", "bus-0088"):
        w.edit_record(f"world/transit/stops/{sid}.toml", lambda r: r["tags"].update(route_ref="7"))
    for rel, r in w.records("world/service/headways"):
        o = {k: v for k, v in r.get("overrides", {}).items() if k not in NEW}
        if o != r.get("overrides", {}):
            if o:
                r["overrides"] = o
            else:
                del r["overrides"]
            w.write_record(rel, r)
    w.remove_feature(ALIGNMENTS, "route/bus-9")
    w.remove_feature(ALIGNMENTS, "route/bus-10")
    w.remove_feature(ALIGNMENTS, "route/bus-11")
    w.edit_record("world/transit/depots/waypoint-garage.toml",
                  lambda r: r.update(serves=[x for x in r["serves"] if x not in NEW]))


def test_the_world_without_them_is_valid(w):
    without_the_new_routes(w)
    assert w.problems() == []


def is_new(row):
    """A CSV row of a new route, its trips or shapes, or a new stop."""
    return any(f"{n}," in row or f"{n}/" in row for n in NEW_IDS) or "stop/bus-01" in row


def test_schedule_rows_of_the_old_routes_are_unchanged(w):
    after = gtfs.files(world.load(REPO))
    without_the_new_routes(w)
    before = gtfs.files(world.load(w.root))
    for name in before:
        if name == "feed_info.txt":
            continue
        old, new = before[name].splitlines(), after[name].splitlines()
        assert [x for x in new if not is_new(x)] == old, name
        assert len(new) >= len(old)


def entities(model, name, iso, prof):
    t = calendar.timegm(datetime.datetime.fromisoformat(iso.replace("Z", "+00:00")).timetuple())
    msg = gtfs_realtime_pb2.FeedMessage()
    msg.ParseFromString(realtime.feed(model, name, t, profiles.parse(prof)))
    out = {}
    for e in msg.entity:
        rid = e.vehicle.trip.route_id or e.trip_update.trip.route_id
        key = e.id
        if e.HasField("vehicle"):
            # A vehicle is named by its unit, and adding a depot's routes deals its units out again
            # (specs/behaviors/non-revenue.md#fleet-numbers-in-the-realtime-feeds): key it by its trip, without the unit.
            key = f"{e.vehicle.trip.trip_id}@{e.vehicle.trip.start_date}"
            e.id = ""
            e.vehicle.vehicle.Clear()
        elif e.trip_update.HasField("vehicle"):
            e.trip_update.vehicle.Clear()
        out[key] = (rid in NEW_IDS or key.startswith(NEW_IDS), e.SerializeToString(deterministic=True))
    return msg.header.SerializeToString(deterministic=True), out


# A weekday morning peak and a weekday morning inside route 7's East 4th Avenue detour.
MOMENTS = ["2027-03-01T08:00:00Z", "2026-12-17T10:05:00Z"]


def test_realtime_entities_of_the_old_routes_are_unchanged(w):
    after = realtime.Model(schedule.build(world.load(REPO)))
    without_the_new_routes(w)
    before = realtime.Model(schedule.build(world.load(w.root)))
    for prof in ("baseline", "realistic"):
        for iso in MOMENTS:
            for name in ("vehicle-positions", "trip-updates", "alerts"):
                hb, b = entities(before, name, iso, prof)
                ha, a = entities(after, name, iso, prof)
                assert hb == ha
                assert not any(new for new, _ in b.values())
                old = {k: v for k, (new, v) in a.items() if not new}
                assert old == {k: v for k, (_, v) in b.items()}, (prof, iso, name)
                if name == "vehicle-positions":
                    assert sum(new for new, _ in a.values()) == 10
