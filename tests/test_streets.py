"""The street model (specs/world/streets.md): segments and intersections derived from the base map's roads, every
bus pattern and detour path matched to them, and the 4th Street cleanup of 2026-12-13 that removed the ring
features lying on the grid streets."""
import hashlib
import importlib.util
import json
import subprocess
import sys

import pytest

from conftest import ALIGNMENTS, MAP, REPO
from null_island import geojson, gtfs, streets, world
from null_island.viewer import buildings

GRID = [f"grid-{a}{n:+d}" for a in "xy" for n in range(-8, 9)]
FOURTH = ("road/grid-x+4", "road/grid-x-4", "road/grid-y+4", "road/grid-y-4")

# The four secondary ring features as they were on main before the cleanup, each on the middle half of a grid 4th
# street of the same name.
RING = [
    ("road/east-4th-avenue", "East 4th Avenue", [[0.00719, 0.00719], [0.00719, -0.0009], [0.00719, -0.00719]]),
    ("road/north-4th-street", "North 4th Street", [[-0.00719, 0.00719], [0.00054, 0.00719], [0.00719, 0.00719]]),
    ("road/south-4th-street", "South 4th Street", [[0.00719, -0.00719], [-0.00054, -0.00719], [-0.00719, -0.00719]]),
    ("road/west-4th-avenue", "West 4th Avenue", [[-0.00719, -0.00719], [-0.00719, 0.00054], [-0.00719, 0.00719]]),
]


def put_the_ring_back(w):
    """The base map as it was before the cleanup: the ring features back, the grid 4th streets residential."""
    feats = w.features(MAP)
    for f in feats:
        if f["id"] in FOURTH:
            f["properties"]["highway"] = "residential"
    for fid, name, coords in RING:
        feats.append({"type": "Feature", "id": fid, "properties": {"highway": "secondary", "id": fid, "name": name},
                      "geometry": {"type": "LineString", "coordinates": coords}})
    w.write_features(MAP, feats)


# The roads outside the grid that this file counts: main's on 2026-12-14, and the airport's two. A road another change adds is set aside
# when counting, so these counts hold until that change updates them (specs/world/streets.md#the-streets-today).
OUTSIDE = ("airport-way", "epsilon-loop-road", "equator-street-east", "equator-street-west", "meridian-avenue-north",
           "meridian-avenue-south", "nanosecond-way", "northeast-boulevard", "radius-road", "shore-road")


def _script(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "tools" / "world" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def counted(w, *extra):
    """A loaded world with only the grid streets, the roads in OUTSIDE and any extra road slugs. The grid carried out
    to the ring is taken off first by its own script, so the grid streets are the 34 of the old square: the band's
    numbers are main's plus these, in tests/test_grid.py."""
    keep = {f"road/{s}" for s in (*GRID, *OUTSIDE, *extra)}
    feats = _script("level_crossings").without(_script("grid").without(w.map))
    w.geo[world.MAP].features = [f for f in feats if not f["id"].startswith("road/") or f["id"] in keep]
    return w


def build(root, *extra):
    return streets.build(counted(world.load(root), *extra))


@pytest.fixture(scope="module")
def st():
    return build(REPO)


def y(n):
    return f"grid-y{n:+d}"


def x(n):
    return f"grid-x{n:+d}"


def route_7_segments():
    """North 4th Street west, West 4th Avenue south, South 4th Street east, East 4th Avenue north."""
    return ([f"{y(4)}/{x(n - 1)}/{x(n)}" for n in range(4, -4, -1)]
            + [f"{x(-4)}/{y(n - 1)}/{y(n)}" for n in range(4, -4, -1)]
            + [f"{y(-4)}/{x(n)}/{x(n + 1)}" for n in range(-4, 4)]
            + [f"{x(4)}/{y(n)}/{y(n + 1)}" for n in range(-4, 4)])


def route_7_intersections():
    ring = ([(n, 4) for n in range(4, -4, -1)] + [(-4, n) for n in range(4, -4, -1)]
            + [(n, -4) for n in range(-4, 4)] + [(4, n) for n in range(-4, 4)] + [(4, 4)])
    return [f"{x(a)}--{y(b)}" for a, b in ring]


# ---------------------------------------------------------------- counts


def test_the_counts(st):
    assert len(st.roads) == 44                 # 42, and the airport's Airport Way and Nanosecond Way
    assert len(st.intersections) == 300
    assert len(st.segments) == 568
    grid = [i for i in st.intersections.values() if set(i.roads) <= set(GRID)]
    assert len(grid) == 284
    ends = {}
    for s in st.segments.values():
        for i in (s.start, s.end):
            if i:
                ends[i] = ends.get(i, 0) + 1
    assert sorted(ends[i.id] for i in grid).count(4) == 225
    assert sorted(ends[i.id] for i in grid).count(3) == 56
    assert sorted(ends[i.id] for i in grid).count(2) == 3
    outside = [i for i in st.intersections.values() if i not in grid]
    joins = [i for i in outside if set(i.roads) & set(GRID)]
    assert sorted(ends[i.id] for i in joins) == [3, 4, 4, 4, 4]      # the roads out of downtown meet the grid's edge
    rest = [i for i in outside if i not in joins]
    assert len(rest) == 11
    assert [i.id for i in rest if not {"radius-road", "shore-road"} & set(i.roads)] == ["airport-way--nanosecond-way"]
    assert sum(1 for s in st.segments.values() if s.road in GRID) == 544
    out = sorted(round(s.length) for s in st.segments.values() if s.road not in GRID)
    assert len(out) == 24 and out[0] == 173 and out[-1] == 6161


def test_classes(st):
    by = {}
    for i in st.intersections.values():
        by[i.highway] = by.get(i.highway, 0) + 1
    assert by == {("residential", "residential"): 220, ("residential", "secondary"): 60,
                  ("secondary", "secondary"): 4, ("primary", "primary"): 9, ("primary", "primary", "primary"): 1, ("primary", "secondary"): 1,
                  ("primary", "residential", "residential"): 5}
    assert sum(1 for s in st.segments.values() if s.highway == "secondary") == 67   # and Nanosecond Way's two
    assert sum(1 for s in st.segments.values() if s.highway == "primary") == 21   # and Airport Way


def test_bus_segments(st):
    used = {s for p in st.patterns.values() for s in p.segments}
    assert len(used) == 91
    assert sum(1 for s in used if s.startswith("grid-")) == 75   # route 7's 32 and 43 of routes 9, 10 and 11
    detour = {s for p in st.detours.values() for s in p.segments}
    assert len(detour) == 22 and len(detour - used) == 15
    assert st.unmatched == {}


def test_every_bus_pattern_and_detour_is_matched(st):
    w = world.load(REPO)
    want = set()
    for r in w.records("routes"):
        want.add(f"route/{r['id']}/0")
        if r["id"] not in ("bus-1", "bus-7", "bus-8"):
            want.add(f"route/{r['id']}/1")
    assert set(st.patterns) == want
    assert set(st.detours) == {r["id"] for r in w.records("detours")}
    for path in [*st.patterns.values(), *st.detours.values()]:
        # The runs cover the path end to end, with no gap or overlap.
        assert path.runs[0].start_m == 0
        assert abs(path.runs[-1].end_m - path.length) < 1e-6
        assert all(abs(a.end_m - b.start_m) < 1e-6 for a, b in zip(path.runs, path.runs[1:]))


# ---------------------------------------------------------------- routes 7 and 2


def test_route_7(st):
    p = st.patterns["route/bus-7/0"]
    assert list(p.segments) == route_7_segments()
    assert len(p.segments) == 32
    assert [r.forward for r in p.runs] == [False] * 16 + [True] * 16
    assert list(p.intersections) == route_7_intersections()
    assert len(p.mid_trip()) == 31
    assert p.crossings[0].at_m == 0 and p.crossings[-1].intersection == p.crossings[0].intersection
    assert round(p.length) == 6403
    assert all(195 < r.end_m - r.start_m < 205 for r in p.runs)


def test_route_2(st):
    there = ["meridian-avenue-north/radius-road/shore-road", "shore-road/meridian-avenue-north/equator-street-west",
             "equator-street-west/radius-road/shore-road"]
    corners = ["meridian-avenue-north--radius-road", "meridian-avenue-north--shore-road",
               "equator-street-west--shore-road", "equator-street-west--radius-road"]
    p0, p1 = st.patterns["route/bus-2/0"], st.patterns["route/bus-2/1"]
    assert list(p0.segments) == there and list(p1.segments) == there[::-1]
    assert list(p0.intersections) == corners and list(p1.intersections) == corners[::-1]
    assert [r.forward for r in p0.runs] == [True, True, False]
    assert [r.forward for r in p1.runs] == [True, False, False]
    assert len(p0.mid_trip()) == len(p1.mid_trip()) == 2
    assert [round(r.end_m - r.start_m) for r in p0.runs] == [1875, 6161, 173]
    assert round(p0.length) == round(p1.length) == 8208


def test_the_detour_paths(st):
    west = st.detours["bus-7-west-4th-closure"]
    assert list(west.segments) == ([f"{y(4)}/{x(-5)}/{x(-4)}"] + [f"{x(-5)}/{y(n - 1)}/{y(n)}" for n in range(4, -4, -1)]
                                   + [f"{y(-4)}/{x(-5)}/{x(-4)}"])
    assert [r.forward for r in west.runs] == [False] * 9 + [True]
    east = st.detours["bus-7-east-4th-closure"]
    assert east.segments[0] == f"{x(4)}/{y(-4)}/{y(-3)}" and east.segments[-1] == f"{x(4)}/{y(3)}/{y(4)}"
    assert f"{x(6)}/{y(0)}/{y(1)}" in east.segments and len(east.segments) == 12


def test_ids_by_the_spec(st):
    s = st.segments["grid-y+4/grid-x+3/grid-x+4"]
    assert (s.road, s.name, s.highway, s.start, s.end) == ("grid-y+4", "North 4th Street", "secondary",
                                                          "grid-x+3--grid-y+4", "grid-x+4--grid-y+4")
    assert round(s.length, 1) == 200.4
    assert st.segments["epsilon-loop-road/end/end"].start is None
    i = st.intersections["grid-x+3--grid-y+4"]
    assert i.roads == ("grid-x+3", "grid-y+4") and i.point == (0.00539, 0.00719)
    assert i.highway == ("residential", "secondary")
    assert list(st.segments) == sorted(st.segments, key=str.encode)
    assert list(st.intersections) == sorted(st.intersections, key=str.encode)


# ---------------------------------------------------------------- determinism and stable ids


def snapshot(st):
    return (list(st.intersections.items()), list(st.segments.items()), list(st.patterns.items()),
            list(st.detours.items()))


def test_the_same_world_gives_the_same_model(st):
    assert snapshot(build(REPO)) == snapshot(st)
    assert build(REPO).geojson() == st.geojson()


def test_the_same_in_another_process():
    st = streets.build(world.load(REPO))
    code = ("import hashlib; from null_island import streets, world; "
            "print(hashlib.sha256(streets.build(world.load(%r)).geojson().encode()).hexdigest())" % str(REPO))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
    assert out == hashlib.sha256(st.geojson().encode()).hexdigest()


def test_a_building_renumbers_nothing(w, st):
    w.add_feature(MAP, {"type": "Feature", "id": "building/test-kiosk", "properties": {
        "building": "kiosk", "height": 3, "id": "building/test-kiosk", "name": "Test Kiosk"},
        "geometry": {"type": "Polygon", "coordinates": [[[0.0009, 0.0009], [0.001, 0.0009], [0.001, 0.001],
                                                        [0.0009, 0.001], [0.0009, 0.0009]]]}})
    w.edit_record("world/transit/stops/bus-0086.toml", lambda r: r.update(lat=0.00063))
    assert snapshot(build(w.root)) == snapshot(st)


def test_a_new_street_splits_only_what_it_crosses(w, st):
    # A short street across the middle of the block east of City Hall station, from Equator Street to Soo Street.
    w.add_feature(MAP, {"type": "Feature", "id": "road/test-lane", "properties": {
        "highway": "residential", "id": "road/test-lane", "name": "Test Lane"},
        "geometry": {"type": "LineString", "coordinates": [[0.0009, 0], [0.0009, -0.0018]]}})
    after = build(w.root, "test-lane")
    gone = set(st.segments) - set(after.segments)
    assert gone == {"grid-y+0/grid-x+0/grid-x+1", "grid-y-1/grid-x+0/grid-x+1"}
    new = set(after.segments) - set(st.segments)
    assert new == {"grid-y+0/grid-x+0/test-lane", "grid-y+0/test-lane/grid-x+1", "grid-y-1/grid-x+0/test-lane",
                   "grid-y-1/test-lane/grid-x+1", "test-lane/grid-y+0/grid-y-1"}
    assert set(after.intersections) - set(st.intersections) == {"grid-y+0--test-lane", "grid-y-1--test-lane"}
    assert snapshot(after)[2:] == snapshot(st)[2:]


# ---------------------------------------------------------------- the published file


def test_the_published_file(st):
    text = st.geojson()
    feats = json.loads(text)["features"]
    assert geojson.dumps(feats) == text
    assert len(feats) == 300 + 568
    seg = next(f for f in feats if f["id"] == "segment/grid-y+4/grid-x+3/grid-x+4")
    assert seg["properties"] == {"id": "segment/grid-y+4/grid-x+3/grid-x+4", "road": "road/grid-y+4",
                                 "name": "North 4th Street", "highway": "secondary", "length_m": 200.4,
                                 "from": "intersection/grid-x+3--grid-y+4", "to": "intersection/grid-x+4--grid-y+4"}
    assert seg["geometry"]["coordinates"] == [[0.00539, 0.00719], [0.00719, 0.00719]]
    loop = next(f for f in feats if f["id"] == "segment/epsilon-loop-road/end/end")
    assert "from" not in loop["properties"] and loop["geometry"]["coordinates"][0] == loop["geometry"]["coordinates"][-1]


def test_the_command():
    out = subprocess.run([sys.executable, "-m", "null_island.cli", "streets", "--root", str(REPO), "--route", "bus-7"],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    full = streets.build(world.load(REPO))
    grid = sum(1 for i in full.intersections.values() if all(r.startswith("grid-") for r in i.roads))
    assert out.stdout.splitlines()[0] == (f"streets: {len(full.roads)} roads; {len(full.intersections)} intersections, "
                                          f"{grid} on the downtown grid; {len(full.segments)} segments; "
                                          f"{91 + 56 + 1 + 2} with a scheduled bus, 15 more on detour paths")
    # Route 1 on the ring's 56 new cuts, route 7's block of North 4th Street that Wylie Way cuts in two, and
    # Maeve's Crossing's two Ts: route 1's block of Radius Road and route 4's stretch of Shore Road, each cut in two.
    assert "  route/bus-7/0: 33 segments, 32 intersections mid-trip, 6403 m" in out.stdout
    assert "     889.4 m  intersection grid-y+4--wylie-way" in out.stdout
    assert "     200.4 m  segment grid-y+4/grid-x+2/grid-x+3 (against its coordinates)" in out.stdout


# ---------------------------------------------------------------- the cleanup


def edges(w, st):
    """For every bus alignment edge and detour path edge, the (name, class) of each road it lies along."""
    out = {}
    paths = [(f["id"], f["geometry"]["coordinates"]) for f in w.alignments if f["id"].startswith("route/")]
    paths += [(f"detour/{r['id']}", r["path"]) for r in w.records("detours")]
    for pid, cs in paths:
        for k in range(len(cs) - 1):
            p, q = streets._xy(cs[k]), streets._xy(cs[k + 1])
            out[(pid, k)] = {(r.name, r.highway) for r in st.roads.values() if streets.edge_along_road(p, q, r)}
    return out


def test_no_route_lost_its_street(w, st):
    after = edges(world.load(REPO), st)
    put_the_ring_back(w)
    old = world.load(w.root)
    before = edges(old, streets.build(old))
    assert after.keys() == before.keys() and len(after) == 73   # 65, and 8 edges of routes 9, 10 and 11
    for key in after:
        assert len(after[key]) == 1, key                               # one road under every edge now
        assert {n for n, _ in after[key]} <= {n for n, _ in before[key]}, key   # a road of the same name as before
    # Before, the ring and its grid street both lay under each of route 7's edges.
    assert all(len(before[("route/bus-7", k)]) == 2 for k in range(8))
    assert {c for v in after.values() for _, c in v if v} >= {"secondary"}
    assert all(after[("route/bus-7", k)] == {(n, "secondary") for n, _ in after[("route/bus-7", k)]} for k in range(8))


def test_the_ring_broke_t1_and_doubled_the_pavement(w, st):
    put_the_ring_back(w)
    assert w.codes() == {"T1"}
    old = streets.build(world.load(w.root))
    assert len(old.roads) == len(streets.build(world.load(REPO)).roads) + 4
    # With the four ring features set aside, the proposal's counts: the cleanup changed no segment or intersection
    # id, only the class of the 4th streets.
    w.write_features(MAP, [f for f in w.features(MAP) if f["id"] not in {r[0] for r in RING}])
    aside = build(w.root)
    assert list(aside.segments) == list(st.segments) and list(aside.intersections) == list(st.intersections)
    assert {p: v.segments for p, v in aside.patterns.items()} == {p: v.segments for p, v in st.patterns.items()}


def test_the_cleanup_changed_only_feed_version(w):
    now = gtfs.files(world.load(REPO))
    put_the_ring_back(w)
    then = gtfs.files(world.load(w.root))
    assert then.keys() == now.keys()
    assert [n for n in now if now[n] != then[n]] == ["feed_info.txt"]
    a, b = now["feed_info.txt"].splitlines(), then["feed_info.txt"].splitlines()
    assert a[0] == b[0] and a[1].split(",")[:5] == b[1].split(",")[:5] and a[1].split(",")[6:] == b[1].split(",")[6:]


def test_the_provisional_buildings_did_not_move(w):
    now = geojson.dumps(buildings.features(world.load(REPO)))
    put_the_ring_back(w)
    assert geojson.dumps(buildings.features(world.load(w.root))) == now


def test_streets_never_include_the_stadium(st):
    w = world.load(REPO)
    assert "equator-street-east--radius-road" in st.intersections
    full = streets.build(w)   # every road of the map is a street, and nothing else is
    assert {"road/" + r for r in full.roads} == {f["id"] for f in w.map if f["id"].startswith("road/")}


def test_alignments_unchanged_shape(st):
    # The cleanup changed the map only: the bus alignments are the same file as when the stadium was placed, with
    # routes 9, 10 and 11, which came later, set aside.
    feats, _ = geojson.read(REPO / ALIGNMENTS)
    earlier = geojson.dumps([f for f in feats if f["id"] not in ("route/bus-9", "route/bus-10", "route/bus-11")])
    assert hashlib.sha256(earlier.encode()).hexdigest() == \
        "6124ec350f97a6f9b016a11dff3b08c664e2c5ce29b64b817217a62eaa7b00af"
