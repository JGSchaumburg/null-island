"""Traffic records: the typical day, slowdowns and waits (specs/behaviors/traffic.md).

The sheets and their schemas, the cascade for segments and intersections, effective windows, attached alerts, the
neutral typical day, the `null-island traffic` check, and proof that the records change no feed: every realtime
feed under both named profiles at two pinned moments, and every file of the schedule zip but feed_info.txt, are
the bytes the world without them gives.
"""
import calendar
import datetime
import hashlib
import shutil

import pytest
from shapely.geometry import Point, shape

from conftest import MAP, REPO
from null_island import cli, disruptions, gtfs, profiles, realtime, schedule, streets, traffic, world
from test_frozen_history import PINS, guard

SPEEDS = "world/traffic/street-speeds"
SIGNALS = "world/traffic/signals"
SLOWDOWNS = "world/disruptions/slowdowns"
WAITS = "world/disruptions/waits"
MONDAY = "2027-03-01"
SATURDAY = "2027-03-06"

W4TH = "grid-x-4/grid-y+0/grid-y+1"          # West 4th Avenue, on route 7, in Origin
W4TH_OTHER = "grid-x-4/grid-y+1/grid-y+2"
N4TH = "grid-y+4/grid-x+2/grid-x+3"          # North 4th Street, on route 7, in Origin
LOOP = "epsilon-loop-road/end/end"           # secondary, in Epsilon
CORNER = "grid-x-4--grid-y+1"                # West 4th Avenue at a side street, crossed by route 7 mid-trip
RING = "grid-x+3--grid-y+4"                  # a residential street across North 4th Street, also crossed by route 7
SHORE = "meridian-avenue-north--shore-road"  # crossed by route 2 mid-trip


@pytest.fixture(scope="module")
def committed():
    w = world.load(REPO)
    return w, traffic.Traffic(w)


def speed(w, rid, kmh, **fields):
    w.write_record(f"{SPEEDS}/{rid}.toml", {"id": rid, "name": f"Test {rid}", "speed_kmh": kmh, **fields})


def signal(w, rid, **fields):
    w.write_record(f"{SIGNALS}/{rid}.toml", {"id": rid, "name": f"Test {rid}", **fields})


def slowdown(w, rid, **fields):
    w.write_record(f"{SLOWDOWNS}/{rid}.toml", {
        "added": MONDAY, "high_kmh": 14, "id": rid, "low_kmh": 11, "name": f"Test {rid}", "profiles": [], **fields})


def wait(w, rid, **fields):
    w.write_record(f"{WAITS}/{rid}.toml", {
        "added": MONDAY, "frequency": 0.8, "high_s": 75, "id": rid, "low_s": 30, "name": f"Test {rid}",
        "profiles": [], **fields})


def build(w):
    wl = world.load(w.root)
    return traffic.Traffic(wl, d=schedule.build(wl).disruptions)


# ---------------------------------------------------------------- the sheets


def test_the_sheets_are_read(committed):
    w, _ = committed
    for sheet in ("street-speeds", "signals", "slowdowns", "waits"):
        assert sheet in world.SHEETS and w.sheets[sheet].error is None
    assert w.sheets["street-speeds"].root == SPEEDS and w.sheets["signals"].root == SIGNALS
    assert w.sheets["slowdowns"].root == SLOWDOWNS and w.sheets["waits"].root == WAITS
    assert {"slowdowns", "waits"} <= set(disruptions.SHEETS)


@pytest.mark.parametrize("sheet,rel,record", [
    ("street-speeds", f"{SPEEDS}/fast.toml", {"id": "fast", "name": "Too fast", "class": "primary", "speed_kmh": 101}),
    ("street-speeds", f"{SPEEDS}/motorway.toml", {"id": "motorway", "name": "No such class", "class": "motorway",
                                                  "speed_kmh": 50}),
    ("signals", f"{SIGNALS}/extra.toml", {"id": "extra", "name": "A field no schema has", "frequency": 0.5,
                                          "low_s": 1, "high_s": 2, "intersections": [RING], "colour": "red"}),
    ("signals", f"{SIGNALS}/often.toml", {"id": "often", "name": "More than every pass", "frequency": 1.5,
                                          "low_s": 1, "high_s": 2, "intersections": [RING]}),
    ("slowdowns", f"{SLOWDOWNS}/crawl.toml", {"added": MONDAY, "high_kmh": 14, "id": "crawl", "low_kmh": 4,
                                              "name": "Below 5 km/h", "profiles": [], "streets": ["grid-x-4"]}),
    ("waits", f"{WAITS}/forever.toml", {"added": MONDAY, "frequency": 0.5, "high_s": 301, "id": "forever",
                                        "low_s": 10, "name": "Over 300 s", "profiles": [], "intersections": [CORNER]}),
    ("waits", f"{WAITS}/no-share.toml", {"added": MONDAY, "high_s": 30, "id": "no-share", "low_s": 10,
                                         "name": "A wait needs a frequency", "profiles": [], "intersections": [CORNER]}),
])
def test_the_schemas_refuse(w, sheet, rel, record):
    w.write_record(rel, record)
    assert "R3" in w.codes()


def test_a_slowdown_and_a_wait_pass_every_rule(w):
    slowdown(w, "west-4th-pm", streets=["grid-x-4"], periods=["pm-peak"], services=["weekday"])
    wait(w, "w4th-corner", intersections=[CORNER], profiles=["realistic"], start="2027-03-02")
    signal(w, "ring-crossings", frequency=0.4, low_s=10, high_s=40, **{"class": ["secondary", "residential"]})
    signal(w, "fixed", frequency=0.5, cycle_s=60, offset_s=20, intersections=[SHORE])
    assert w.problems() == []


# ---------------------------------------------------------------- the neutral typical day


def test_the_neutral_day_is_three_class_records_at_the_bus_speed(committed):
    w, _ = committed
    bus = next(m for m in w.records("modes") if m["id"] == "bus")
    assert {r["id"]: (r["class"], r["speed_kmh"]) for r in w.records("street-speeds")} == {
        c: (c, bus["speed_kmh"]) for c in ("primary", "residential", "secondary")}
    assert bus["speed_kmh"] == 20
    assert w.records("signals") == [] and w.records("slowdowns") == [] and w.records("waits") == []


def test_the_neutral_day_resolves_to_20_kmh_and_no_waits_everywhere_a_bus_runs(committed):
    w, t = committed
    st = t.places.st
    paths = [*st.patterns.values(), *st.detours.values()]
    segs = {s for p in paths for s in p.segments}
    ints = {c.intersection for p in paths for c in p.crossings}
    # With a scheduled bus, route 1's 56 more on the ring, route 7's block that Wylie Way cuts in two, route 1's and
    # route 4's that Maeve's Crossing cuts in two, detours.
    assert len(segs) == 91 + 56 + 1 + 2 + 15 and len(ints) > 31
    picked = frozenset(schedule.build(w).disruptions.picked(profiles.REALISTIC, profiles.NAMED))
    for ymd in (MONDAY, SATURDAY):
        for period in sorted(p["id"] for p in w.records("periods")):
            for s in segs:
                got = t.segment(s, period, ymd, picked)
                assert got.typical == traffic.Speed(20, st.segments[s].highway, "class") and got.slowdown is None
            for i in ints:
                assert t.intersection(i, period, ymd, picked) == traffic.IntersectionTraffic(
                    i, "weekday" if ymd == MONDAY else "weekend", None, None)


# ---------------------------------------------------------------- the cascade


@pytest.fixture
def cascade(w):
    speed(w, "west-4th", 18, streets=["grid-x-4"])
    speed(w, "origin-pm-peak", 15, areas=["origin"], periods=["pm-peak"], services=["weekday"])
    speed(w, "one-block", 12, segments=[W4TH])
    assert w.problems() == []
    return build(w)


def test_segments_beat_streets_beat_areas_beat_class(cascade):
    t = cascade
    assert t.segment(W4TH, "pm-peak", MONDAY).typical == traffic.Speed(12, "one-block", "segments")
    assert t.segment(W4TH_OTHER, "pm-peak", MONDAY).typical == traffic.Speed(18, "west-4th", "streets")
    assert t.segment(N4TH, "pm-peak", MONDAY).typical == traffic.Speed(15, "origin-pm-peak", "areas")
    assert t.segment(LOOP, "pm-peak", MONDAY).typical == traffic.Speed(20, "secondary", "class")


def test_period_and_day_type_select(cascade):
    t = cascade
    assert t.segment(N4TH, "midday", MONDAY).typical == traffic.Speed(20, "secondary", "class")
    assert t.segment(N4TH, "pm-peak", SATURDAY).typical == traffic.Speed(20, "secondary", "class")
    assert t.segment(N4TH, "pm-peak", SATURDAY).service == "weekend"
    assert t.segment(W4TH_OTHER, "night", SATURDAY).typical == traffic.Speed(18, "west-4th", "streets")


def test_between_equals_the_first_id_by_bytes(w):
    # A world that breaks T5 still has one answer: the first id by bytes at the most specific level.
    speed(w, "b-slow", 10, streets=["grid-x-4"])
    speed(w, "a-slow", 11, streets=["grid-x-4"])
    speed(w, "z-block", 9, segments=[W4TH_OTHER])
    assert w.codes() == {"T5"}
    t = build(w)
    assert t.segment(W4TH, "midday", MONDAY).typical == traffic.Speed(11, "a-slow", "streets")
    assert t.segment(W4TH_OTHER, "midday", MONDAY).typical == traffic.Speed(9, "z-block", "segments")


def test_a_signal_class_matches_in_any_order_and_no_signal_means_no_wait(w):
    signal(w, "ring-crossings", frequency=0.4, low_s=10, high_s=40, **{"class": ["secondary", "residential"]})
    signal(w, "busy-corner", frequency=0.6, low_s=15, high_s=45, intersections=[CORNER], periods=["pm-peak"])
    assert w.problems() == []
    t = build(w)
    assert t.signal(RING, "weekday", "midday") == traffic.Signal(0.4, 10, 40, None, None, "ring-crossings", "class")
    assert t.signal(CORNER, "weekday", "pm-peak") == traffic.Signal(0.6, 15, 45, None, None, "busy-corner",
                                                                    "intersections")
    assert t.signal(CORNER, "weekday", "midday").record == "ring-crossings"
    assert t.signal(SHORE, "weekday", "midday") is None


def test_areas_hold_a_midpoint_on_their_edge(w, committed):
    # Every midpoint and point is more than 1 m inside exactly one district today (traffic.md#the-typical-day), but
    # Maeve's Crossing's midpoint, which lies on Zero Lake and so in no district.
    cw, t = committed
    places = t.places
    causeway = "maeves-crossing/radius-road/shore-road"
    assert places.segment_areas[causeway] == set()
    assert all(len(a) == 1 for s, a in places.segment_areas.items() if s != causeway)
    assert all(len(a) == 1 for a in places.intersection_areas.values())
    edges = [shape(f["geometry"]).exterior for f in cw.map if f["id"].startswith("district/")]
    for p in [traffic.midpoint(s) for s in places.st.segments.values()] + \
             [i.point for i in places.st.intersections.values()]:
        assert min(e.distance(Point(p)) for e in edges) * streets.M_PER_DEG > 1
    # A district whose edge runs through a segment's midpoint holds it, with the district it is inside.
    x, y = traffic.midpoint(places.st.segments[N4TH])
    square = [[x, y], [x, y + 0.001], [x - 0.001, y + 0.001], [x - 0.001, y], [x, y]]
    w.add_feature(MAP, {"type": "Feature", "id": "district/edge-test",
                        "properties": {"id": "district/edge-test", "name": "Edge", "place": "suburb",
                                       "landuse": "commercial"},
                        "geometry": {"type": "Polygon", "coordinates": [square]}})
    moved = traffic.Places(world.load(w.root))
    assert moved.segment_areas[N4TH] == {"origin", "edge-test"}


def test_the_midpoint_is_halfway_along(committed):
    _, t = committed
    seg = t.places.st.segments[W4TH]
    (x0, y0), (x1, y1) = seg.coords[0], seg.coords[-1]
    mx, my = traffic.midpoint(seg)
    assert abs(mx - (x0 + x1) / 2) < 1e-12 and abs(my - (y0 + y1) / 2) < 1e-12


# ---------------------------------------------------------------- slowdowns and waits


@pytest.fixture
def factors(w):
    slowdown(w, "west-4th-pm", streets=["grid-x-4"], periods=["pm-peak"], services=["weekday"],
             start="2027-03-01", end="2027-03-08")
    slowdown(w, "one-block-crawl", segments=[W4TH], low_kmh=6, high_kmh=6, frequency=0.5)
    slowdown(w, "origin-slow", areas=["origin"], low_kmh=16, high_kmh=18)
    wait(w, "b-corner", intersections=[CORNER])
    wait(w, "a-corner", intersections=[CORNER], low_s=40, high_s=40, frequency=1)
    wait(w, "west-4th-waits", streets=["grid-x-4"], periods=["pm-peak"])
    assert w.problems() == []
    return build(w)


ALL = frozenset({"west-4th-pm", "one-block-crawl", "origin-slow", "a-corner", "b-corner", "west-4th-waits"})


def test_a_slowdown_replaces_the_typical_speed_by_its_own_cascade(factors):
    t = factors
    got = t.segment(W4TH, "pm-peak", MONDAY, ALL)
    assert got.typical == traffic.Speed(20, "secondary", "class")
    assert got.slowdown == traffic.Slowdown(6, 6, 0.5, "one-block-crawl", "segments")
    assert t.segment(W4TH_OTHER, "pm-peak", MONDAY, ALL).slowdown == traffic.Slowdown(11, 14, 1, "west-4th-pm",
                                                                                      "streets")
    assert t.segment(N4TH, "pm-peak", MONDAY, ALL).slowdown == traffic.Slowdown(16, 18, 1, "origin-slow", "areas")
    assert t.segment(LOOP, "pm-peak", MONDAY, ALL).slowdown is None


def test_a_wait_replaces_where_there_is_no_signal_and_ties_go_to_the_first_id(factors):
    t = factors
    got = t.intersection(CORNER, "midday", MONDAY, ALL)
    assert got.typical is None
    assert got.wait == traffic.Wait(1, 40, 40, "a-corner", "intersections")
    assert t.intersection("grid-x-4--grid-y+2", "pm-peak", MONDAY, ALL).wait.record == "west-4th-waits"
    assert t.intersection("grid-x-4--grid-y+2", "midday", MONDAY, ALL).wait is None


def test_a_record_needs_a_profile_to_pick_it(factors):
    t = factors
    assert t.segment(W4TH_OTHER, "pm-peak", MONDAY).slowdown is None
    assert t.segment(W4TH_OTHER, "pm-peak", MONDAY, frozenset({"origin-slow"})).slowdown.record == "origin-slow"


@pytest.mark.parametrize("ymd,period,applies", [
    ("2027-02-26", "pm-peak", False),   # the Friday before its start
    ("2027-03-01", "pm-peak", True),    # its start
    ("2027-03-05", "pm-peak", True),    # the last weekday before its end
    ("2027-03-06", "pm-peak", False),   # a Saturday inside the window: not a weekday
    ("2027-03-08", "pm-peak", False),   # its end, which is not in the window
    ("2027-03-01", "midday", False),    # not its period
])
def test_the_window_edges(factors, ymd, period, applies):
    got = factors.segment(W4TH_OTHER, period, ymd, frozenset({"west-4th-pm"})).slowdown
    assert (got is not None) is applies


def test_answers_are_deterministic(factors, w):
    again = build(w)
    for seg in (W4TH, W4TH_OTHER, N4TH, LOOP):
        for ymd in (MONDAY, SATURDAY):
            assert factors.segment(seg, "pm-peak", ymd, ALL) == again.segment(seg, "pm-peak", ymd, ALL)
    for i in (CORNER, RING, SHORE):
        assert factors.intersection(i, "pm-peak", MONDAY, ALL) == again.intersection(i, "pm-peak", MONDAY, ALL)
    # The same answers from a copy of the world at another path.
    other = w.root.parent / "other"
    shutil.copytree(w.root, other)
    moved = build(type(w)(other))
    assert moved.segment(W4TH, "pm-peak", MONDAY, ALL) == factors.segment(W4TH, "pm-peak", MONDAY, ALL)
    assert moved.places.segment_areas == factors.places.segment_areas


def test_records_join_profiles_and_custom_profiles_name_them(w):
    slowdown(w, "west-4th-pm", streets=["grid-x-4"], profiles=["realistic"], start="2027-03-02")
    wait(w, "w4th-corner", intersections=[CORNER])
    d = schedule.build(world.load(w.root)).disruptions
    assert set(d.slowdowns) == {"west-4th-pm"} and set(d.waits) == {"w4th-corner"}
    assert "west-4th-pm" in d.picked(profiles.REALISTIC, profiles.NAMED)
    assert "w4th-corner" not in d.picked(profiles.REALISTIC, profiles.NAMED)
    assert {"west-4th-pm", "w4th-corner"} <= set(d.factor_names())
    model = realtime.Model(schedule.build(world.load(w.root)))
    custom = profiles.parse("w4th-corner", model.factors)
    assert set(d.picked(custom, profiles.NAMED)) == {"w4th-corner"}
    assert {"factor": "west-4th-pm", "settings": {}, "start": "2027-03-02", "end": None} in d.definitions("realistic")


# ---------------------------------------------------------------- attached alerts


def alert(w, rid, attach, **fields):
    w.write_record(f"world/disruptions/alerts/{rid}.toml", {
        "attach": attach, "cause": "OTHER_CAUSE", "description": "Expect delays.", "effect": "SIGNIFICANT_DELAYS",
        "header": "Traffic", "id": rid, **fields})


def at(iso):
    return calendar.timegm(datetime.datetime.fromisoformat(iso).timetuple())


def test_an_attached_alert_informs_the_routes_that_use_the_record(w):
    slowdown(w, "west-4th-pm", streets=["grid-x-4"], periods=["pm-peak"], services=["weekday"], start="2027-03-02")
    alert(w, "west-4th-pm-alert", "west-4th-pm")
    wait(w, "shore-corner", intersections=[SHORE])
    alert(w, "shore-corner-alert", "shore-corner")
    wait(w, "own-routes", intersections=[CORNER])
    alert(w, "own-routes-alert", "own-routes", routes=["bus-3"])
    assert w.problems() == []
    model = realtime.Model(schedule.build(world.load(w.root)))
    d = model.disruptions
    assert d.alerts["west-4th-pm-alert"].entities == (("route/bus-7", ""),)
    assert d.alerts["shore-corner-alert"].entities == (("route/bus-2", ""), ("route/bus-5", ""))   # both cross it
    assert d.alerts["own-routes-alert"].entities == (("route/bus-3", ""),)
    assert d.alerts["west-4th-pm-alert"].window == d.slowdowns["west-4th-pm"].window
    profile = profiles.parse("west-4th-pm", model.factors)
    picked = model.perturbation(profile, None).picked
    assert [a.id for a, _ in d.alerts_at(at("2027-03-02T16:00:00"), picked, model.active)] == ["west-4th-pm-alert"]
    # From 00:00 on its start date, never before, as for every attached alert.
    assert d.alerts_at(at("2027-03-01T23:59:59"), picked, model.active) == []
    periods = d.alerts_at(at("2027-03-02T00:00:00"), picked, model.active)[0][1]
    assert periods[0] == (at("2027-03-02T15:30:00"), at("2027-03-02T18:30:00"))
    assert b"Traffic" in realtime.feed(model, "alerts", at("2027-03-02T16:00:00"), profile)
    assert b"Traffic" not in realtime.feed(model, "alerts", at("2027-03-02T16:00:00"), profiles.REALISTIC)


def test_an_alert_on_a_detour_only_segment_informs_the_detoured_route(w):
    st = streets.build(world.load(w.root))
    used = {s for p in st.patterns.values() for s in p.segments}
    only = sorted(set(st.detours["bus-7-east-4th-closure"].segments) - used, key=str.encode)[0]
    slowdown(w, "detour-street", segments=[only])
    alert(w, "detour-street-alert", "detour-street")
    assert w.problems() == []
    d = schedule.build(world.load(w.root)).disruptions
    assert d.alerts["detour-street-alert"].entities == (("route/bus-7", ""),)


# ---------------------------------------------------------------- the frozen-history guard


def test_the_guard_covers_slowdowns_and_waits(w):
    # Back-dated into the pinned past of realistic: the guard refuses each new kind, whatever added says.
    slowdown(w, "back-dated", streets=["grid-x-4"], profiles=["realistic"], added="2026-12-13", start="2026-12-11")
    assert "D3" in w.codes()
    assert any("back-dated" in g for g in guard(schedule.build(world.load(w.root)).disruptions))
    w.remove(f"{SLOWDOWNS}/back-dated.toml")
    wait(w, "back-dated-wait", intersections=[CORNER], profiles=["realistic"], added="2026-12-13", start="2026-12-10")
    assert "D3" in w.codes()
    assert any("back-dated-wait" in g for g in guard(schedule.build(world.load(w.root)).disruptions))
    w.remove(f"{WAITS}/back-dated-wait.toml")
    wait(w, "on-time", intersections=[CORNER], profiles=["realistic"], added="2026-12-13", start="2026-12-14")
    slowdown(w, "custom-only", streets=["grid-x-4"], added="2026-12-14")
    assert guard(schedule.build(world.load(w.root)).disruptions) == []


# ---------------------------------------------------------------- no feed changed


def without_traffic(w):
    """The world as it was before the traffic records: no world/traffic/ and none of the four sheet configs."""
    shutil.rmtree(w.path("world/traffic"))
    for sheet in ("street-speeds", "signals", "slowdowns", "waits"):
        w.remove(f".gitsheets/{sheet}.toml")
    return w


MOMENTS = ("2026-12-14T17:00:00Z", "2027-01-06T10:05:00Z")
FEEDS = ("vehicle-positions", "trip-updates", "alerts")


@pytest.fixture(scope="module")
def before(tmp_path_factory):
    from conftest import WorldCopy
    root = tmp_path_factory.mktemp("before") / "repo"
    root.mkdir()
    shutil.copytree(REPO / "world", root / "world")
    shutil.copytree(REPO / ".gitsheets", root / ".gitsheets")
    return without_traffic(WorldCopy(root))


@pytest.fixture(scope="module")
def models(before):
    return realtime.Model(schedule.build(world.load(REPO))), realtime.Model(schedule.build(world.load(before.root)))


@pytest.mark.parametrize("profile", ["baseline", "realistic"])
@pytest.mark.parametrize("moment", MOMENTS)
@pytest.mark.parametrize("name", FEEDS)
def test_every_realtime_feed_is_byte_identical(models, profile, moment, name):
    now, then = models
    t = at(moment.rstrip("Z"))
    a = realtime.feed(now, name, t, profiles.parse(profile))
    assert a == realtime.feed(then, name, t, profiles.parse(profile))
    assert hashlib.sha256(a).hexdigest() == PINS[(profile, moment, name)]


def test_the_schedule_differs_only_in_feed_version(before):
    now = gtfs.files(world.load(REPO))
    then = gtfs.files(world.load(before.root))
    assert then.keys() == now.keys()
    assert [n for n in now if now[n] != then[n]] == ["feed_info.txt"]
    a, b = now["feed_info.txt"].splitlines(), then["feed_info.txt"].splitlines()
    assert a[0] == b[0] and a[1].split(",")[:5] == b[1].split(",")[:5] and a[1].split(",")[6:] == b[1].split(",")[6:]
    assert a[1].split(",")[5] != b[1].split(",")[5]


# ---------------------------------------------------------------- the check command


def test_the_traffic_command_on_the_neutral_day(capsys):
    assert cli.main(["traffic", "--root", str(REPO), "--route", "bus-7", "--period", "pm-peak"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "traffic: bus-7 in pm-peak on 2027-03-01 (weekday), profile realistic"
    assert out[1] == ("route/bus-7/0: 33 segments at 20 km/h, 0 slowed; 32 intersections mid-trip, 0 with a signal, "
                      "0 with a wait")
    assert out[2] == "       0.0 m  segment grid-y+4/grid-x+3/grid-x+4: 20 km/h, street-speeds/secondary (class)"
    assert out[3] == "     200.4 m  intersection grid-x+3--grid-y+4: no signal"
    assert len(out) == 2 + 33 + 32


def test_the_traffic_command_names_the_deciding_records(w, capsys):
    speed(w, "origin-pm-peak", 15, areas=["origin"], periods=["pm-peak"], services=["weekday"])
    signal(w, "ring-crossings", frequency=0.4, low_s=10, high_s=40, **{"class": ["residential", "secondary"]})
    slowdown(w, "west-4th-pm", streets=["grid-x-4"], periods=["pm-peak"], frequency=0.25)
    wait(w, "w4th-corner", intersections=[CORNER])
    assert cli.main(["traffic", "--root", str(w.root), "--route", "bus-7", "--period", "pm-peak",
                     "--profile", "west-4th-pm,w4th-corner"]) == 0
    out = capsys.readouterr().out
    assert "profile w4th-corner,west-4th-pm" in out
    assert ("segment grid-x-4/grid-y+0/grid-y+1: 15 km/h, street-speeds/origin-pm-peak (areas); slowed to 11 to "
            "14 km/h on 25% of passes, slowdowns/west-4th-pm (streets)") in out
    assert ("intersection grid-x-4--grid-y+1: signal, held 40% of passes for 10 to 40 s, signals/ring-crossings "
            "(class); held 80% of passes for 30 to 75 s instead, waits/w4th-corner (intersections)") in out
    assert cli.main(["traffic", "--root", str(w.root), "--route", "bus-99", "--period", "pm-peak"]) == 2
    assert cli.main(["traffic", "--root", str(w.root), "--route", "bus-7", "--period", "rush"]) == 2
