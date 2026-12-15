"""The roads out of downtown (specs/world/streets.md#roads-out-of-downtown): five roads carried from Radius Road to
the downtown grid's edge by tools/world/roads.py, measured against the same map with the five stretches taken off,
so the checks hold whatever other road a later change adds. The grid carried out to the ring and the level crossings
(tests/test_grid.py) are taken off first by their own scripts, so these checks see the roads as they were added."""
import hashlib
import heapq
import importlib.util
import math
import subprocess
import sys

import pytest
from shapely.geometry import LineString, box, shape

from conftest import REPO
from null_island import geojson, gtfs, streets, traffic, validate, world
from null_island.viewer import buildings

M_PER_DEG = 111_320
EDGE = 0.01437

# The transit shapes as they stand on main at 22b087d. The roads move none of them.
ALIGNMENTS_SHA256 = "f10a8c9a0c610265c79b713fb01b008e7c370fc51276d748d517afad6582efc7"
SHAPES_TXT_SHA256 = "21954904bc4253d76cd225a89289477032be6b2ac21c62a8d10dffcd947e1f78"

# road -> (its new first point on the grid's edge, its point on Radius Road, the new stretch in metres,
#          the intersection on the grid's edge, the new segment)
ROADS = {
    "equator-street-east": ((EDGE, 0), (0.02201, 0), 850.5, "equator-street-east--grid-x+8--grid-y+0",
                            "equator-street-east/grid-x+8--grid-y+0/radius-road"),
    "equator-street-west": ((-EDGE, 0), (-0.02201, 0), 850.5, "equator-street-west--grid-x-8--grid-y+0",
                            "equator-street-west/grid-x-8--grid-y+0/radius-road"),
    "meridian-avenue-north": ((0, EDGE), (0, 0.02201), 850.5, "grid-x+0--grid-y+8--meridian-avenue-north",
                              "meridian-avenue-north/grid-x+0--grid-y+8/radius-road"),
    "meridian-avenue-south": ((0, -EDGE), (0, -0.02201), 850.5, "grid-x+0--grid-y-8--meridian-avenue-south",
                              "meridian-avenue-south/grid-x+0--grid-y-8/radius-road"),
    "northeast-boulevard": ((EDGE, EDGE), (0.01556, 0.01556), 187.3, "grid-x+8--grid-y+8--northeast-boulevard",
                            "northeast-boulevard/grid-x+8--grid-y+8/radius-road"),
}

# The derived ids the joins rename (specs/world/streets.md#ids-are-derived): the intersections on the grid's edge
# gain a road, and so do the names of the grid segments that end at them.
RENAMED_INTERSECTIONS = {
    "grid-x+8--grid-y+0": "equator-street-east--grid-x+8--grid-y+0",
    "grid-x-8--grid-y+0": "equator-street-west--grid-x-8--grid-y+0",
    "grid-x+0--grid-y+8": "grid-x+0--grid-y+8--meridian-avenue-north",
    "grid-x+0--grid-y-8": "grid-x+0--grid-y-8--meridian-avenue-south",
    "grid-x+8--grid-y+8": "grid-x+8--grid-y+8--northeast-boulevard",
}
RENAMED_SEGMENTS = {
    "grid-x+0/grid-y+7/grid-y+8": "grid-x+0/grid-y+7/grid-y+8--meridian-avenue-north",
    "grid-x+0/grid-y-8/grid-y-7": "grid-x+0/grid-y-8--meridian-avenue-south/grid-y-7",
    "grid-x+8/grid-y+0/grid-y+1": "grid-x+8/equator-street-east--grid-y+0/grid-y+1",
    "grid-x+8/grid-y+7/grid-y+8": "grid-x+8/grid-y+7/grid-y+8--northeast-boulevard",
    "grid-x+8/grid-y-1/grid-y+0": "grid-x+8/grid-y-1/equator-street-east--grid-y+0",
    "grid-x-8/grid-y+0/grid-y+1": "grid-x-8/equator-street-west--grid-y+0/grid-y+1",
    "grid-x-8/grid-y-1/grid-y+0": "grid-x-8/grid-y-1/equator-street-west--grid-y+0",
    "grid-y+0/grid-x+7/grid-x+8": "grid-y+0/grid-x+7/equator-street-east--grid-x+8",
    "grid-y+0/grid-x-8/grid-x-7": "grid-y+0/equator-street-west--grid-x-8/grid-x-7",
    "grid-y+8/grid-x+0/grid-x+1": "grid-y+8/grid-x+0--meridian-avenue-north/grid-x+1",
    "grid-y+8/grid-x+7/grid-x+8": "grid-y+8/grid-x+7/grid-x+8--northeast-boulevard",
    "grid-y+8/grid-x-1/grid-x+0": "grid-y+8/grid-x-1/grid-x+0--meridian-avenue-north",
    "grid-y-8/grid-x+0/grid-x+1": "grid-y-8/grid-x+0--meridian-avenue-south/grid-x+1",
    "grid-y-8/grid-x-1/grid-x+0": "grid-y-8/grid-x-1/grid-x+0--meridian-avenue-south",
}

# Waypoint Garage to the first stop of each downtown block's first trip, by road, in metres
# (specs/behaviors/non-revenue.md#the-vehicle-day).
GARAGE_TO_DOWNTOWN = {
    "Compass Row Station": 1161,
    "East 4th Avenue & North 4th Street": 2587,
    "Zero Market Station": 3067,
    "Eichler Station": 3775,
    "Longitude Station": 4360,
}


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("roads", REPO / "tools" / "world" / "roads.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _script(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "tools" / "world" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main_world():
    """The committed world with the grid's band, its squares and the level crossings taken off."""
    w0 = world.load(REPO)
    w0.geo[world.MAP].features = _script("level_crossings").without(_script("grid").without(w0.map))
    return w0


@pytest.fixture(scope="module")
def w():
    return main_world()


def taken_off(tool):
    """The committed world with the five stretches taken off: main's roads before this change."""
    w0 = main_world()
    w0.geo[world.MAP].features = tool.apply(w0.map, tool.without)
    return w0


@pytest.fixture(scope="module")
def before(tool):
    return streets.build(taken_off(tool))


@pytest.fixture(scope="module")
def after(w):
    return streets.build(w)


def road(w, slug):
    return next(f for f in w.map if f["id"] == f"road/{slug}")


# ---------------------------------------------------------------- the roads


@pytest.mark.parametrize("slug", sorted(ROADS))
def test_each_road_starts_on_the_grids_edge_and_runs_on_through_the_ring(w, tool, slug):
    edge, ring, length, _, _ = ROADS[slug]
    f = road(w, slug)
    c = f["geometry"]["coordinates"]
    assert tuple(c[0]) == edge and tuple(c[1]) == ring
    assert f["properties"]["highway"] == "primary"
    assert round(LineString(c[:2]).length * M_PER_DEG, 1) == length
    # The road beyond the ring is as it was: the script only puts the grid's edge point in front.
    assert tool.without(f)["geometry"]["coordinates"] == c[1:]


def test_the_names_are_the_roads_own(w):
    assert {s: road(w, s)["properties"]["name"] for s in ROADS} == {
        "equator-street-east": "Equator Street East", "equator-street-west": "Equator Street West",
        "meridian-avenue-north": "Meridian Avenue North", "meridian-avenue-south": "Meridian Avenue South",
        "northeast-boulevard": "Northeast Boulevard"}


@pytest.mark.parametrize("slug", sorted(ROADS))
def test_each_road_meets_the_grid_and_the_ring_at_real_intersections(after, slug):
    _, ring, length, at_edge, segment = ROADS[slug]
    s = after.segments[segment]
    assert (s.highway, round(s.length, 1)) == ("primary", length)
    assert s.start == at_edge and s.end == f"{slug}--radius-road"
    edge = after.intersections[at_edge]
    assert slug in edge.roads and len(edge.roads) == 3 and "primary" in edge.highway
    assert after.intersections[f"{slug}--radius-road"].point == ring


def test_no_new_stretch_crosses_a_surface_rail_line_or_anything_off_the_street(w):
    """No level crossing is added. The stretches cross no building, park, lake, venue, lot, depot or yard track."""
    stretches = {s: LineString(ROADS[s][:2]) for s in ROADS}
    rail = [shape(f["geometry"]) for f in w.alignments if f["id"].startswith("line/rail")]
    for slug, g in stretches.items():
        assert all(g.distance(r) * M_PER_DEG > 100 for r in rail), slug
        for f in w.map:
            kind = f["id"].partition("/")[0]
            if kind in ("building", "building-part", "park", "water", "stadium", "university", "plaza", "pitch",
                        "parking", "depot", "parking-space") or (
                    kind == "track" and f["properties"].get("tunnel") != "yes"):
                assert not g.intersects(shape(f["geometry"])), (slug, f["id"])


def test_no_provisional_building_in_the_old_grid_moves(w, tool):
    """The placeholder buildings fill out to the ring (specs/screens/map-viewer.md#buildings), so the five stretches
    keep boxes off their own ground in the band. In the old square, which they never entered, nothing moves."""
    old = box(-EDGE, -EDGE, EDGE, EDGE)
    inside = lambda fs: [f for f in fs if old.contains(shape(f["geometry"]))]  # noqa: E731
    assert inside(buildings.features(w)) == inside(buildings.features(taken_off(tool)))


# ---------------------------------------------------------------- the street model


def test_the_street_model_gains_five_segments_and_no_road_or_intersection(before, after):
    assert len(after.roads) == len(before.roads)
    assert len(after.intersections) == len(before.intersections)
    assert len(after.segments) == len(before.segments) + 5
    assert set(after.intersections) - set(before.intersections) == set(RENAMED_INTERSECTIONS.values())
    assert set(before.intersections) - set(after.intersections) == set(RENAMED_INTERSECTIONS)
    assert set(before.segments) - set(after.segments) == set(RENAMED_SEGMENTS)
    assert set(after.segments) - set(before.segments) == (set(RENAMED_SEGMENTS.values())
                                                         | {ROADS[s][4] for s in ROADS})
    for old, new in RENAMED_SEGMENTS.items():
        a, b = before.segments[old], after.segments[new]
        assert (a.road, a.length, a.coords) == (b.road, b.length, b.coords)


def main_roads_only(w):
    """The world with only the 42 roads main had, so the counts hold whatever road another change adds."""
    keep = {f"grid-{a}{n:+d}" for a in "xy" for n in range(-8, 9)} | {
        "epsilon-loop-road", "radius-road", "shore-road", *ROADS}
    w.geo[world.MAP].features = [f for f in w.map if not f["id"].startswith("road/")
                                 or f["id"].partition("/")[2] in keep]
    return w


def test_the_counts_main_had_plus_these(tool):
    """Main's 42 roads, 299 intersections and 560 segments, and 91 segments with a bus, plus five segments."""
    for w_, want in ((taken_off(tool), (42, 299, 560, 91)), (main_world(), (42, 299, 565, 91))):
        st = streets.build(main_roads_only(w_))
        used = {s for p in st.patterns.values() for s in p.segments}
        assert (len(st.roads), len(st.intersections), len(st.segments), len(used)) == want


def test_every_route_runs_where_it_ran(before, after):
    """No route is moved: the same runs, the renamed segment aside, and the same crossings with renamed ids."""
    assert set(after.patterns) == set(before.patterns)
    for pid, p in before.patterns.items():
        q = after.patterns[pid]
        assert [RENAMED_SEGMENTS.get(r.segment, r.segment) for r in p.runs] == [r.segment for r in q.runs], pid
        assert [(r.forward, r.start_m, r.end_m) for r in p.runs] == [(r.forward, r.start_m, r.end_m) for r in q.runs]
        assert [RENAMED_INTERSECTIONS.get(c.intersection, c.intersection) for c in p.crossings] == \
            [c.intersection for c in q.crossings], pid
    renamed = {pid for pid, p in after.patterns.items() if set(p.segments) & set(RENAMED_SEGMENTS.values())}
    assert renamed == {f"route/bus-{n}/{d}" for n in (9, 10, 11) for d in (0, 1)}
    assert not {ROADS[s][4] for s in ROADS} & {s for p in after.patterns.values() for s in p.segments}


def test_alignments_and_shapes_are_byte_identical(w):
    assert hashlib.sha256((REPO / world.ALIGNMENTS).read_bytes()).hexdigest() == ALIGNMENTS_SHA256
    assert hashlib.sha256(gtfs.files(w)["shapes.txt"].encode()).hexdigest() == SHAPES_TXT_SHA256


def test_the_new_segments_have_typical_speeds(w, after):
    t = traffic.Traffic(w, after)
    for slug in ROADS:
        for service in ("weekday", "weekend"):
            for period in sorted(p["id"] for p in w.records("periods")):
                assert t.speed(ROADS[slug][4], service, period) == traffic.Speed(20, "primary", "class")


def test_t1_to_t4_and_t8_pass(w):
    assert not {p.code for p in validate.run(w)} & {"T1", "T2", "T3", "T4", "T8"}


def test_without_them_the_grid_is_cut_off(tool):
    t8 = [p for p in validate.run(taken_off(tool)) if p.code == "T8"]
    assert len(t8) == 1 and "island/null-island" in t8[0].message


# ---------------------------------------------------------------- the garage's pull-outs downtown


def _locate(st, lon, lat):
    """(segment, metres from its start) of the point on the nearest road nearest a point."""
    p = streets._xy((lon, lat))
    best = None
    for r in st.roads.values():
        for i in range(len(r.xy) - 1):
            a, b = r.xy[i], r.xy[i + 1]
            L = streets._dist(a, b)
            t = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L / L))
            q = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            key = (streets._dist(p, q), r.slug.encode())
            if best is None or key < best[0]:
                best = (key, r, r.cum[i] + t * L)
    _, r, s = best
    seg = streets._segment_of(st, r, s)
    cuts = {i: c for c, i in st.cuts[r.slug]}
    at = s - (0.0 if seg.start is None else cuts[seg.start])
    return seg, at + r.length if at < 0 else at


def _road_distance(st, a, b):
    """The shortest distance by road between two points, over the street model's segments."""
    graph = {}

    def link(u, v, d):
        graph.setdefault(u, []).append((d, v))
        graph.setdefault(v, []).append((d, u))

    for s in st.segments.values():
        if s.start and s.end:
            link(s.start, s.end, s.length)
    (sa, at_a), (sb, at_b) = _locate(st, *a), _locate(st, *b)
    for name, seg, at in (("from", sa, at_a), ("to", sb, at_b)):
        for node, d in ((seg.start, at), (seg.end, seg.length - at)):
            if node:
                link(name, node, d)
    best = abs(at_a - at_b) if sa.id == sb.id else math.inf
    dist, todo = {"from": 0.0}, [(0.0, "from")]
    while todo:
        d, u = heapq.heappop(todo)
        if d > dist.get(u, math.inf):
            continue
        for e, v in graph.get(u, []):
            if d + e < dist.get(v, math.inf):
                dist[v] = d + e
                heapq.heappush(todo, (d + e, v))
    return min(best, dist.get("to", math.inf))


def test_the_garage_reaches_every_downtown_blocks_first_stop():
    """Over the whole street model as committed, the grid's band included (specs/behaviors/non-revenue.md)."""
    w = world.load(REPO)
    after = streets.build(w)
    from null_island import schedule
    gates = [f["geometry"]["coordinates"] for f in w.map if f["id"].startswith("gate/waypoint-garage-")]
    first = {}
    for t in sorted(schedule.build(w).trips, key=lambda t: t.departure):
        if t.service_id == "weekday" and t.route_id in ("route/bus-7", "route/bus-9", "route/bus-10", "route/bus-11"):
            first.setdefault(t.block_id, t.stop_times[0].stop)
    got = {}
    for stop in first.values():
        got[stop.name] = round(min(_road_distance(after, g, (stop.lon, stop.lat)) for g in gates))
    assert got == GARAGE_TO_DOWNTOWN
    assert len(first) == 15


# ---------------------------------------------------------------- the script


def test_the_script_writes_the_same_bytes_every_time(w, tool):
    once = tool.apply(w.map)
    assert geojson.dumps(once) == geojson.dumps(w.map)
    assert geojson.dumps(tool.apply(once)) == geojson.dumps(once)
    assert geojson.dumps(tool.apply(tool.apply(w.map, tool.without))) == geojson.dumps(w.map)


def test_the_script_check_passes():
    out = subprocess.run([sys.executable, str(REPO / "tools" / "world" / "roads.py"), "--check"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stderr
    assert "5 roads match" in out.stdout


def test_a_road_carried_further_out_is_left_alone(w, tool):
    """Only the stretch inside the ring is the script's: a point added beyond the far end stays."""
    f = road(w, "meridian-avenue-south")
    longer = {**f, "geometry": {**f["geometry"], "coordinates": f["geometry"]["coordinates"] + [[0.0001, -0.027]]}}
    assert tool.extended(longer)["geometry"]["coordinates"][-1] == [0.0001, -0.027]
    assert tool.extended(longer)["geometry"]["coordinates"][0] == [0, -EDGE]
