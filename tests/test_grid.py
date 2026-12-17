"""The downtown grid carried out to the ring, with four squares (specs/world/streets.md#the-grid-to-the-ring), and the
level crossings (specs/world/base-map.md#level-crossings).

Measured against the same map with the band and the level crossings taken off by the scripts' own `without`, so
the checks hold whatever other road a later change adds: main's numbers plus these. Maeve's Crossing, a road that
came later and cuts the ring once more, is taken off both sides by its own `without` (tests/test_named_places.py)."""
import hashlib
import importlib.util
import io
import subprocess
import sys
import zipfile

import pytest
from shapely.geometry import LineString, Point, Polygon, box, shape
from shapely.ops import unary_union

from conftest import REPO
from null_island import geojson, gtfs, profiles, realtime, schedule, streets, traffic, validate, world
from null_island.viewer import buildings

M_PER_DEG = 111_320
EDGE = 0.01437
MIN_M = 60

# The transit shapes as they stand on main. The band moves none of them (tests/test_roads.py pins the same).
ALIGNMENTS_SHA256 = "f10a8c9a0c610265c79b713fb01b008e7c370fc51276d748d517afad6582efc7"
SHAPES_TXT_SHA256 = "21954904bc4253d76cd225a89289477032be6b2ac21c62a8d10dffcd947e1f78"

NEW_STREETS = {
    "grid-x+1-south", "grid-x+2-south", "grid-x+5-south", "grid-x+9", "grid-x+9-north", "grid-x+10",
    "grid-x+10-north", "grid-x+11", "grid-x+11-north", "grid-x-3-north", "grid-x-9", "grid-x-10", "grid-x-11",
    "grid-y+3-east", "grid-y+3-west", "grid-y+4-east", "grid-y+9", "grid-y+10", "grid-y+11", "grid-y-3-east",
    "grid-y-9", "grid-y-9-east", "grid-y-10", "grid-y-11"}
SQUARES = {"graticule-park": ("Graticule Park", -4, 9, -2, 10), "scale-bar-square": ("Scale Bar Square", -10, 2, -9, 4),
           "isoline-square": ("Isoline Square", 9, -4, 10, -2), "compass-green": ("Compass Green", 4, -10, 6, -9)}
# The street between each square's two blocks, and the cross streets it now ends at on each side.
CUT = {"graticule-park": ("grid-x-3", "grid-x-3-north", "grid-y+9", "grid-y+10"),
       "scale-bar-square": ("grid-y+3-west", "grid-y+3", "grid-x-10", "grid-x-9"),
       "isoline-square": ("grid-y-3", "grid-y-3-east", "grid-x+9", "grid-x+10"),
       "compass-green": ("grid-x+5-south", "grid-x+5", "grid-y-10", "grid-y-9-east")}
NEW_LEVEL_CROSSINGS = {"level-crossing/rail-r2-grid-x-7": [-0.01258, -0.01467],
                       "level-crossing/rail-r2-grid-x-8": [-0.01437, -0.01533]}


def load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "tools" / "world" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def grid():
    return load("grid")


@pytest.fixture(scope="module")
def crossings():
    return load("level_crossings")


@pytest.fixture(scope="module")
def w():
    return world.load(REPO)


@pytest.fixture(scope="module")
def maeves_crossing():
    return load("maeves_crossing")


def taken_off(grid, crossings, maeves_crossing=None):
    """The committed world with the band, its squares and the level crossings taken off: main's map before this.
    With maeves_crossing, that road is taken off too, for the street model's counts."""
    w0 = world.load(REPO)
    features = w0.map if maeves_crossing is None else maeves_crossing.without(w0.map)
    w0.geo[world.MAP].features = crossings.without(grid.without(features))
    return w0


@pytest.fixture(scope="module")
def before(grid, crossings, maeves_crossing):
    return streets.build(taken_off(grid, crossings, maeves_crossing))


@pytest.fixture(scope="module")
def after(maeves_crossing):
    # The committed world but for Maeve's Crossing, which counts its own (tests/test_named_places.py).
    w1 = world.load(REPO)
    w1.geo[world.MAP].features = maeves_crossing.without(w1.map)
    return streets.build(w1)


def roads(features):
    return {f["id"].partition("/")[2]: f for f in features if f["id"].startswith("road/")}


def ring(w):
    return LineString(roads(w.map)["radius-road"]["geometry"]["coordinates"])


def g(k):
    return round(k * 200 / M_PER_DEG, 5)


# ---------------------------------------------------------------- the streets


def test_the_new_streets_and_the_lengthened_ones(w, grid, crossings):
    now, was = roads(w.map), roads(taken_off(grid, crossings).map)
    assert set(now) - set(was) == NEW_STREETS
    longer = {s for s in was if now[s] != was[s]}
    assert longer == {f"grid-{a}{k:+d}" for a in "xy" for k in range(-8, 9) if k}
    for s in longer:
        # The old street is untouched: it gains points beyond the grid's edge, at one end or both.
        c, old = now[s]["geometry"]["coordinates"], was[s]["geometry"]["coordinates"]
        i = c.index(old[0])
        assert c[i:i + len(old)] == old and len(c) > len(old), s
        assert now[s]["properties"] == was[s]["properties"], s
    added = sum(LineString(now[s]["geometry"]["coordinates"]).length for s in now) - sum(
        LineString(was[s]["geometry"]["coordinates"]).length for s in was)
    assert round(added * M_PER_DEG / 1000, 1) == 65.6


@pytest.mark.parametrize("slug", sorted(NEW_STREETS))
def test_each_new_street_lies_on_its_grid_line_with_its_name_and_class(w, slug):
    f = roads(w.map)[slug]
    axis, k = slug[5], int(slug[6:].split("-")[0] if slug[6] == "+" else "-" + slug[7:].split("-")[0])
    c = f["geometry"]["coordinates"]
    assert len(c) == 2 and all(p[0 if axis == "x" else 1] == g(k) for p in c)
    side = ("East" if k > 0 else "West") if axis == "x" else ("North" if k > 0 else "South")
    n = abs(k)
    ordinal = f"{n}{'th' if 10 <= n <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
    assert f["properties"] == {"highway": "residential", "id": f"road/{slug}",
                               "name": f"{side} {ordinal} {'Avenue' if axis == 'x' else 'Street'}"}


def test_every_band_street_lies_inside_the_ring_and_ends_on_it_or_at_a_cross_street(w, after):
    r = ring(w)
    inside = Polygon(r.coords).buffer(1 / M_PER_DEG)
    band = [s for s, f in roads(w.map).items() if s in NEW_STREETS or (s.startswith("grid-") and len(
        f["geometry"]["coordinates"]) > 2)]
    ends = 0
    for s in band:
        line = LineString(roads(w.map)[s]["geometry"]["coordinates"])
        assert inside.covers(line), s
        for p in (line.coords[0], line.coords[-1]):
            if Point(p).distance(r) * M_PER_DEG < 1:
                ends += 1
    # 56 new places on the ring, each its own intersection
    ring_x = [i for i in after.intersections.values() if "radius-road" in i.roads]
    assert len(ring_x) == 61 and ends == 56


def test_the_twelfth_lines_are_left_out(w):
    """They lie within 50 m of Radius Road, so every block beside them would be a sliver."""
    xs = {f["geometry"]["coordinates"][0][0] for s, f in roads(w.map).items() if s.startswith("grid-x")}
    ys = {f["geometry"]["coordinates"][0][1] for s, f in roads(w.map).items() if s.startswith("grid-y")}
    assert max(abs(x) for x in xs) == max(abs(y) for y in ys) == g(11)


def test_the_stub_rule(after):
    """No segment, the last stretch of a dead end included, is shorter than 60 m, and only two dead ends are left
    in the band: East 11th Avenue facing Farebox Lane station, and South 9th Street at Datum Park."""
    assert min(s.length for s in after.segments.values()) >= MIN_M
    dead = sorted(s.id for s in after.segments.values() if s.road.removeprefix("road/").startswith("grid-")
                  and (s.start is None) != (s.end is None))
    assert dead == ["grid-x+11-north/end/grid-y+5", "grid-y-9/meridian-avenue-south/end"]


def test_the_corners_end_in_an_l_not_a_sliver(w):
    """At each corner of the old grid the 9th and 8th streets end where they meet, in an L, at two corners each."""
    r = roads(w.map)

    def ends(axis, k):
        pre = f"grid-{axis}{k:+d}"
        return [tuple(f["geometry"]["coordinates"][i]) for s, f in r.items()
                if s == pre or s.startswith(pre + "-") for i in (0, -1)]

    for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
        for kx, ky in ((9, 8), (8, 9)):
            corner = (g(sx * kx), g(sy * ky))
            assert corner in ends("x", sx * kx) and corner in ends("y", sy * ky), corner


def test_streets_stop_short_of_bearing_yard_and_farebox_lane(w):
    yard = shape(next(f for f in w.map if f["id"] == "depot/bearing-yard")["geometry"])
    tracks = unary_union([shape(f["geometry"]) for f in w.map if f["id"].startswith("track/bearing-yard")])
    farebox = Point(0.01976, 0.00791)
    for s, f in roads(w.map).items():
        line = shape(f["geometry"])
        assert line.distance(yard) * M_PER_DEG >= 10 - 0.6, s
        assert line.distance(tracks) * M_PER_DEG >= 10 - 0.6, s
        assert line.distance(farebox) * M_PER_DEG >= 30 - 0.6, s


def test_datum_park_is_crossed_by_no_new_street(w, grid, crossings):
    """South 8th Street ran through it and East 1st and 2nd Avenues ended inside it before this change. They are
    left as they were, and nothing new enters the park: East 1st and 2nd carry on south of it as their own features,
    and South 9th Street stops at its west edge and carries on east of it."""
    park = shape(next(f for f in w.map if f["id"] == "park/datum-park")["geometry"]).buffer(-0.5 / M_PER_DEG)
    was = roads(taken_off(grid, crossings).map)
    for s, f in roads(w.map).items():
        g_ = shape(f["geometry"])
        old = shape(was[s]["geometry"]) if s in was else LineString()
        assert g_.intersection(park).length == pytest.approx(old.intersection(park).length, abs=1e-9), s
    r = roads(w.map)
    assert r["grid-x+1-south"]["geometry"]["coordinates"][-1][1] == g(-10)
    assert r["grid-x+2-south"]["geometry"]["coordinates"][-1][1] == g(-10)


# ---------------------------------------------------------------- the squares


@pytest.mark.parametrize("slug", sorted(SQUARES))
def test_each_square_is_two_blocks_clear_of_the_streets_rail_and_stations(w, slug):
    name, x0, y0, x1, y1 = SQUARES[slug]
    f = next(f for f in w.map if f["id"] == f"park/{slug}")
    assert f["properties"] == {"id": f"park/{slug}", "leisure": "park", "name": name}
    sq = shape(f["geometry"])
    assert sq.equals(box(round(g(x0) + 0.0001, 5), round(g(y0) + 0.0001, 5), round(g(x1) - 0.0001, 5),
                         round(g(y1) - 0.0001, 5)))
    assert (x1 - x0) * (y1 - y0) == 2
    assert Polygon(ring(w).coords).contains(sq)
    for r, rf in roads(w.map).items():
        assert shape(rf["geometry"]).distance(sq) * M_PER_DEG > 10, (slug, r)
    rail = [shape(a["geometry"]) for a in w.alignments if a["id"].startswith("line/rail")]
    assert min(sq.distance(r) for r in rail) * M_PER_DEG > 200
    for kind in ("depot", "track", "building", "parking"):
        assert not any(sq.intersects(shape(o["geometry"])) for o in w.map if o["id"].startswith(f"{kind}/"))
    for st in w.records("stations"):
        assert sq.distance(Point(st["lon"], st["lat"])) * M_PER_DEG > 100
    for stop in w.records("stops"):
        assert sq.distance(Point(stop["lon"], stop["lat"])) * M_PER_DEG > 20


@pytest.mark.parametrize("slug", sorted(SQUARES))
def test_the_street_between_its_blocks_ends_at_the_cross_streets(after, slug):
    a, b, ya, yb = CUT[slug]
    ends_a = {s.start or "" for s in after.segments.values() if s.road == f"road/{a}" or s.road == a} | {
        s.end or "" for s in after.segments.values() if s.road == f"road/{a}" or s.road == a}
    ends_b = {s.start or "" for s in after.segments.values() if s.road == f"road/{b}" or s.road == b} | {
        s.end or "" for s in after.segments.values() if s.road == f"road/{b}" or s.road == b}
    cross = {ya, yb}
    assert any(set(i.split("--")) & cross and a in i.split("--") for i in ends_a)
    assert any(set(i.split("--")) & cross and b in i.split("--") for i in ends_b)


# ---------------------------------------------------------------- level crossings


def test_level_crossings(w, grid, crossings):
    lc = {f["id"]: f for f in w.map if f["id"].startswith("level-crossing/")}
    assert len(lc) == 32
    for ident, at in NEW_LEVEL_CROSSINGS.items():
        assert lc[ident]["geometry"]["coordinates"] == at and lc[ident]["properties"]["railway"] == "level_crossing"
    # The other 30 are where main's roads already crossed a rail line at grade.
    main = crossings.features_for(taken_off(grid, crossings))
    assert {f["id"] for f in main} == set(lc) - set(NEW_LEVEL_CROSSINGS)
    assert lc["level-crossing/rail-r2-grid-x-7"]["properties"]["name"] == \
        "West 7th Avenue level crossing of the Epsilon Line"
    # A rail line that ends on a road is a terminus, not a crossing: Origin Terminal on East 4th Avenue.
    assert not any("grid-x+4" in i for i in lc)


def test_t1_to_t4_and_t8_to_t10_pass(w):
    assert not {p.code for p in validate.run(w)} & {"T1", "T2", "T3", "T4", "T8", "T9", "T10"}


# ---------------------------------------------------------------- the street model


def test_main_plus_these(before, after):
    """Main's street model plus 24 roads, 218 intersections and 414 segments."""
    assert (len(after.roads) - len(before.roads), len(after.intersections) - len(before.intersections),
            len(after.segments) - len(before.segments)) == (24, 218, 414)
    # No intersection or segment of main's changed id except the ring's, which the new streets split.
    assert set(before.intersections) <= set(after.intersections)
    gone = set(before.segments) - set(after.segments)
    assert all(s.startswith(("radius-road/", "equator-street-", "meridian-avenue-")) for s in gone)
    for sid in set(before.segments) & set(after.segments):
        a, b = before.segments[sid], after.segments[sid]
        assert (round(a.length, 6), a.coords) == (round(b.length, 6), b.coords), sid


def test_only_route_1_runs_on_more_segments_and_its_shape_and_metres_do_not_move(before, after):
    used0 = {s for p in before.patterns.values() for s in p.segments}
    used1 = {s for p in after.patterns.values() for s in p.segments}
    assert len(used1) - len(used0) == 56
    assert set(after.patterns) == set(before.patterns)
    for pid, p in before.patterns.items():
        q = after.patterns[pid]
        if pid != "route/bus-1/0":
            assert [(r.segment, r.forward, r.start_m, r.end_m) for r in p.runs] == \
                [(r.segment, r.forward, r.start_m, r.end_m) for r in q.runs], pid
            assert [(c.intersection, c.at_m) for c in p.crossings] == [(c.intersection, c.at_m) for c in q.crossings]
            continue
        # Route 1 runs the same ring, now cut at 56 more corners: the same length, every old cut still a cut.
        assert (len(p.segments), len(q.segments)) == (5, 61)
        assert p.runs[0].start_m == q.runs[0].start_m and p.runs[-1].end_m == q.runs[-1].end_m
        assert {round(r.end_m, 6) for r in p.runs} <= {round(r.end_m, 6) for r in q.runs}
        assert all(r.forward == p.runs[0].forward for r in q.runs)
        assert {c.intersection for c in p.crossings} <= {c.intersection for c in q.crossings}


def test_the_new_segments_take_their_class_speed(w, before, after):
    t = traffic.Traffic(w, after)
    for sid in sorted(set(after.segments) - set(before.segments)):
        s = after.segments[sid]
        assert t.speed(sid, "weekday", "am-peak") == traffic.Speed(20, s.highway, "class"), sid


def test_every_midpoint_and_point_lies_more_than_1_m_inside_one_district(w, after):
    districts = [shape(f["geometry"]) for f in w.map if f["id"].startswith("district/")]
    pts = [LineString(s.coords).interpolate(0.5, normalized=True) for s in after.segments.values()]
    pts += [Point(i.point) for i in after.intersections.values()]
    for p in pts:
        holders = [d for d in districts if d.covers(p)]
        assert len(holders) == 1 and holders[0].exterior.distance(p) * M_PER_DEG > 1, p


# ---------------------------------------------------------------- no transit change


def test_alignments_and_shapes_are_byte_identical(w):
    assert hashlib.sha256((REPO / world.ALIGNMENTS).read_bytes()).hexdigest() == ALIGNMENTS_SHA256
    assert hashlib.sha256(gtfs.files(w)["shapes.txt"].encode()).hexdigest() == SHAPES_TXT_SHA256


def test_the_schedule_is_the_same_but_for_feed_version(w, grid, crossings):
    """Every schedule file is the same with the band or without it. feed_version is the hash of the world's files on
    disk, which both share here, so it moves with the commit, not in this comparison."""
    now, was = gtfs.files(w), gtfs.files(taken_off(grid, crossings))
    assert set(now) == set(was)
    assert [n for n in now if now[n] != was[n]] == []


@pytest.mark.parametrize("moment", ["2027-03-01T08:00:00Z", "2026-12-16T17:30:00Z"])
def test_no_realtime_byte_moves(grid, crossings, moment):
    import datetime
    t = int(datetime.datetime.fromisoformat(moment.replace("Z", "+00:00")).timestamp())
    m1 = realtime.Model(schedule.build(world.load(REPO)))
    m0 = realtime.Model(schedule.build(taken_off(grid, crossings)))
    for name in ("vehicle-positions", "trip-updates", "alerts"):
        p = profiles.parse("realistic")
        assert realtime.feed(m1, name, t, p) == realtime.feed(m0, name, t, p), name


# ---------------------------------------------------------------- the placeholder buildings


def test_the_placeholder_buildings_fill_the_band_inside_the_ring(w):
    boxes = buildings.features(w)
    shapes_ = [shape(f["geometry"]) for f in boxes]
    old = box(-EDGE, -EDGE, EDGE, EDGE)
    band = [s for s in shapes_ if not old.contains(s)]
    # 1,510 with the band, then 1,509: Four Square Park took the one box on its quarter block.
    # Then 1,505: Stop Times Square took the four boxes on its block.
    # Then 1,503: Wylie Way took the two boxes on the east side of Four Square Park's block.
    assert len(boxes) == 1503 and len(band) == 597
    inside = Polygon(ring(w).coords)
    assert all(inside.contains(s) for s in shapes_)
    clear = 8 / M_PER_DEG
    keep_off = [shape(f["geometry"]).buffer(clear) for f in w.map if f["id"].startswith(("road/", "track/"))]
    keep_off += [shape(f["geometry"]) for f in w.map if f["id"].startswith(("park/", "depot/", "water/"))]
    keep_off += [Point(st["lon"], st["lat"]).buffer(30 / M_PER_DEG) for st in w.records("stations")
                 if st["id"] in {"farebox-lane", "bridgehead", "origin-terminal", "zero-market"}]
    blocked = unary_union(keep_off)
    assert not any(s.intersects(blocked) for s in band)
    # Every block of the band whose cell has room holds at least one box: nothing new is left bare by mistake.
    assert sum(1 for s in band if s.within(box(g(-11), g(-11), g(11), g(11)))) > 400


def test_the_placeholder_buildings_are_the_same_twice(w):
    assert buildings.provisional(w) == buildings.provisional(world.load(REPO))


# ---------------------------------------------------------------- the scripts


@pytest.mark.parametrize("name", ["grid", "level_crossings"])
def test_the_scripts_check_passes(name):
    out = subprocess.run([sys.executable, str(REPO / "tools" / "world" / f"{name}.py"), "--check"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stderr


def test_the_scripts_write_the_same_bytes_every_time(w, grid, crossings):
    once = crossings.apply(w, grid.apply(w))
    assert geojson.dumps(once) == geojson.dumps(w.map)
    w2 = world.load(REPO)
    w2.geo[world.MAP].features = once
    assert geojson.dumps(crossings.apply(w2, grid.apply(w2))) == geojson.dumps(once)
    w0 = taken_off(grid, crossings)
    assert geojson.dumps(crossings.apply(w0, grid.apply(w0))) == geojson.dumps(w.map)
