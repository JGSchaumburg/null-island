"""Grace Hopper International Airport on new land off Headway Heights (specs/world/base-map.md#airports)."""
import hashlib
import shutil
import importlib.util
import math
import subprocess
import sys

import pytest
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import unary_union

from conftest import REPO, WithoutAirportRoads
from null_island import geojson, gtfs, streets, validate, world
from null_island.viewer import buildings

M_PER_DEG = 111_320
SLUG = "headway-airport"

# The transit shapes and detour records as they stand on main at 9b57fa6, the base the airport was last placed on.
# Placing it moved none of them.
ALIGNMENTS_SHA256 = "f10a8c9a0c610265c79b713fb01b008e7c370fc51276d748d517afad6582efc7"
SHAPES_TXT_SHA256 = "21954904bc4253d76cd225a89289477032be6b2ac21c62a8d10dffcd947e1f78"
DETOURS_SHA256 = "28710ac4a2e0568ff51fda95554034c4865d4a60f96e4e0c2abda4046ad0f97c"

# The street model before and after: Airport Way and Nanosecond Way (specs/world/streets.md#the-streets-today).
STREETS_BEFORE = {"roads": 42, "intersections": 299, "segments": 565}
STREETS_AFTER = {"roads": 44, "intersections": 300, "segments": 568}


@pytest.fixture(scope="module")
def w():
    return world.load(REPO)


@pytest.fixture(scope="module")
def by_id(w):
    return {f["id"]: f for f in w.map}


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("airport", REPO / "tools" / "world" / "airport.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def site(by_id):
    return by_id[f"aerodrome/{SLUG}"]


def g(f):
    return shape(f["geometry"])


def m(a, b):
    return a.distance(b) * M_PER_DEG


def of(w, kind, prefix=SLUG):
    return [f for f in w.map if f["id"].startswith(f"{kind}/{prefix}")]


def heights(f):
    return f["properties"].get("min_height", 0), f["properties"]["height"]


# ---------------------------------------------------------------- the site and its tags


def test_the_site_is_tagged_as_osm_tags_an_aerodrome(site):
    p = site["properties"]
    assert p["name"] == "Grace Hopper International Airport"
    assert (p["aeroway"], p["aerodrome:type"], p["iata"]) == ("aerodrome", "international", "NIL")
    assert p["demand:passengers_year"] == 4_000_000 and p["demand:passengers_day"] == 11_000
    assert abs(p["demand:passengers_day"] - p["demand:passengers_year"] / 365) < 100
    assert "nearest_station" not in p, "no station serves it yet (plans/airport-rail-link.md)"


def test_the_runway_is_2800_m_on_heading_135_out_over_water_at_both_ends(w, by_id):
    rw = by_id[f"runway/{SLUG}-14-32"]
    p = rw["properties"]
    assert (p["ref"], p["surface"], p["width"]) == ("14/32", "asphalt", 45)
    (a, b) = rw["geometry"]["coordinates"]
    assert abs(math.dist(a, b) * M_PER_DEG - 2800) <= 5
    assert abs(math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360 - 135) < 0.05
    # Both approaches over open water: the sea lies within 500 m past each end, along the runway.
    old_land = unary_union([g(f) for f in w.map if f["id"].startswith("island/")])
    for p0, p1 in ((a, b), (b, a)):
        ux, uy = (p0[0] - p1[0]), (p0[1] - p1[1])
        n = math.hypot(ux, uy)
        out = Point(p0[0] + ux / n * 500 / M_PER_DEG, p0[1] + uy / n * 500 / M_PER_DEG)
        assert not old_land.contains(out)


def test_taxiways_apron_and_the_parallel_taxiway(w, by_id):
    taxiways = of(w, "taxiway")
    assert sorted(f["properties"]["ref"] for f in taxiways) == ["A", "A1", "A2", "A3", "A4", "A5"]
    assert all(f["properties"]["width"] == 23 for f in taxiways)
    rw = g(by_id[f"runway/{SLUG}-14-32"])
    assert abs(m(g(by_id[f"taxiway/{SLUG}-a"]), rw) - 180) < 2
    apron = by_id[f"apron/{SLUG}"]
    assert apron["properties"]["surface"] == "concrete" and 0.5 <= g(apron).area * M_PER_DEG ** 2 / 1e6 <= 0.6


def test_the_terminal_is_drawn_in_parts_with_two_piers_and_a_tower(w, by_id):
    term = by_id[f"building/{SLUG}-terminal"]
    assert (term["properties"]["aeroway"], term["properties"]["building"]) == ("terminal", "transportation")
    parts = of(w, "building-part", f"{SLUG}-terminal-")
    outline = g(term).buffer(1 / M_PER_DEG)
    assert all(outline.covers(g(f)) for f in parts)
    names = {f["properties"]["name"].removeprefix("Grace Hopper International Airport ") for f in parts}
    assert {"hall", "Pier A-0", "Pier COBOL", "control tower cab"} <= names
    # The tower is the tall element; the wave roof rises and falls.
    tops = {f["id"].rpartition("-terminal-")[2]: heights(f)[1] for f in parts}
    assert max(tops, key=tops.get) == "tower-cap" and tops["tower-cap"] == term["properties"]["height"]
    roof = [tops[f"roof-{i:02d}"] for i in range(22)]
    assert min(roof) >= 20 and max(roof) <= 42 and sum(1 for x, y in zip(roof, roof[1:]) if (x < y)) >= 6
    # Parts that share ground never share height (M8), checked here on the airport alone.
    for i, a in enumerate(parts):
        for b in parts[i + 1:]:
            if g(a).relate_pattern(g(b), "T********"):
                (alo, ahi), (blo, bhi) = heights(a), heights(b)
                assert alo >= bhi or blo >= ahi, (a["id"], b["id"])


def test_sixteen_gates_on_the_piers_numbered_from_zero(w, by_id):
    gates = of(w, "boarding-gate")
    refs = sorted(f["properties"]["ref"] for f in gates)
    assert refs == [f"A{i}" for i in range(8)] + [f"C{i}" for i in range(8)]
    ring = g(by_id[f"building/{SLUG}-terminal"]).exterior
    apron = g(by_id[f"apron/{SLUG}"])
    assert all(m(ring, g(f)) < 0.5 and apron.covers(g(f)) for f in gates)


def test_the_main_entrance_faces_the_kerb(by_id):
    door = g(by_id[f"entrance/{SLUG}-terminal-main"])
    assert by_id[f"entrance/{SLUG}-terminal-main"]["properties"]["entrance"] == "main"
    assert m(door, g(by_id["road/nanosecond-way"])) < 25


# ---------------------------------------------------------------- the new land


def test_the_new_land_joins_the_island_with_no_gap_or_overlap(by_id, tool):
    island, district = g(by_id["island/null-island"]), g(by_id["district/airport"])
    old = Polygon(island.exterior.coords).difference(district)
    # The island is the old island and the district, and the two meet along the old shore only.
    assert old.intersection(district).area * M_PER_DEG ** 2 < 1
    assert abs(unary_union([old, district]).area - island.area) * M_PER_DEG ** 2 < 1
    assert 5.3 <= district.area * M_PER_DEG ** 2 / 1e6 <= 5.6
    shared = LineString(tool.ORIGINAL_SHORE)
    assert district.exterior.buffer(0.5 / M_PER_DEG).covers(shared)


def test_the_ring_changes_only_along_its_stretch(by_id, tool):
    ring = by_id["island/null-island"]["geometry"]["coordinates"][0]
    assert by_id["coastline/null-island"]["geometry"]["coordinates"] == ring
    i, j = ring.index(tool.ORIGINAL_SHORE[0]), ring.index(tool.ORIGINAL_SHORE[-1])
    assert ring[i:j + 1] == tool.new_shore()
    assert ring[0] == [0.05025, 0.00719], "the ring keeps its first point"


def test_the_districts_still_tile_the_island(w, by_id):
    island = g(by_id["island/null-island"])
    lakes = [g(f) for f in w.map if f["id"].startswith("water/") and f["properties"]["water"] == "lake"]
    districts = [g(f) for f in w.map if f["id"].startswith("district/") and island.contains(g(f).representative_point())]
    cover = unary_union(districts + lakes)
    assert island.difference(cover).area * M_PER_DEG ** 2 < 100   # M3's allowance for slivers
    assert by_id["district/airport"]["properties"]["name"] == "Airport"
    assert g(by_id["district/airport"]).covers(Point(by_id["district/airport"]["properties"]["label_point"]))


def test_every_airport_feature_is_on_the_new_land_or_its_road(w, by_id, site):
    district = g(by_id["district/airport"]).buffer(2 / M_PER_DEG)
    for f in w.map:
        s = f["id"].partition("/")[2]
        if s.startswith((SLUG, "airport-lot")):
            assert district.covers(g(f)), f["id"]
    assert g(by_id["district/airport"]).buffer(1 / M_PER_DEG).covers(g(site))


def test_nothing_overlaps_a_road_or_an_alignment(w, by_id, site):
    ours = [f for f in w.map if f["id"].partition("/")[2].startswith((SLUG, "airport-lot"))
            and f["geometry"]["type"] == "Polygon"]
    roads = [g(f) for f in w.map if f["id"].startswith("road/")]
    ways = [g(f) for f in w.alignments]
    for f in ours:
        for o in roads + ways:
            assert not g(f).intersects(o), f["id"]
    # The site keeps 10 m from every road and alignment, so the kerb and Airport Way stay outside it.
    for o in roads + ways:
        assert m(g(site), o) >= 10


def test_the_rail_corridor_to_headway_heights_is_kept_clear(w, by_id, tool):
    """Straight out from Headway Heights station to beyond the kerb, along u = 0: no lot, no building."""
    st = next(r for r in w.records("stations") if r["id"] == "headway-heights")
    corridor = LineString([(st["lon"], st["lat"]), tool.ll(0, 820)]).buffer(30 / M_PER_DEG)
    for f in w.map:
        if f["id"].startswith(("parking/", "building/", "building-part/")):
            assert not corridor.intersects(g(f)), f["id"]


def test_the_lots(w, by_id):
    lots = [by_id[f"parking/airport-lot-{x}"] for x in "ab"]
    for f in lots:
        p = f["properties"]
        assert (p["amenity"], p["parking"], p["access"]) == ("parking", "surface", "customers")
        assert p["name"].startswith("Grace Hopper International Airport ")
        assert p["capacity"] == int(g(f).area * M_PER_DEG ** 2 // 30) // 10 * 10
    assert 5000 <= sum(f["properties"]["capacity"] for f in lots) <= 6000
    assert m(g(by_id["entrance/airport-lot-a"]), g(by_id["road/airport-way"])) < 1
    assert m(g(by_id["entrance/airport-lot-b"]), g(by_id["road/nanosecond-way"])) < 1


def test_no_provisional_building_stands_on_the_new_land(w, by_id):
    boxes = unary_union([g(f) for f in buildings.features(w)])
    assert not boxes.intersects(g(by_id["district/airport"]))


# ---------------------------------------------------------------- streets, shapes and feeds


def test_airport_way_continues_northeast_boulevard_from_shore_road(by_id):
    way = by_id["road/airport-way"]["geometry"]["coordinates"]
    assert way[-1] == by_id["road/northeast-boulevard"]["geometry"]["coordinates"][-1] == [0.04186, 0.04078]
    assert way[-1] in by_id["road/shore-road"]["geometry"]["coordinates"]


def test_the_street_model_has_the_two_new_roads():
    # With the grid's band, Wylie Way, Maeve's Crossing and the level crossings taken off by their own scripts: main's numbers when
    # the airport came, whatever the band adds (tests/test_grid.py).
    w = world.load(REPO)
    tools = {}
    for name in ("grid", "level_crossings", "four_square_park", "maeves_crossing"):
        spec = importlib.util.spec_from_file_location(name, REPO / "tools" / "world" / f"{name}.py")
        tools[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tools[name])
    w.geo[world.MAP].features = tools["level_crossings"].without(
        tools["grid"].without(tools["four_square_park"].without(tools["maeves_crossing"].without(w.map))))
    st = streets.build(w)
    assert {"roads": len(st.roads), "intersections": len(st.intersections), "segments": len(st.segments)} == STREETS_AFTER
    assert sorted(i for i in st.intersections if "airport-way" in i) == [
        "airport-way--nanosecond-way", "airport-way--northeast-boulevard--shore-road"]
    assert sorted(s for s in st.segments if s.startswith(("airport-way/", "nanosecond-way/"))) == [
        "airport-way/nanosecond-way/northeast-boulevard--shore-road", "nanosecond-way/airport-way/end",
        "nanosecond-way/end/airport-way"]
    assert st.unmatched == {}
    # Without them, the street model is the one main had.
    before = WithoutAirportRoads(w)
    old = streets.build(before)
    assert {"roads": len(old.roads), "intersections": len(old.intersections), "segments": len(old.segments)} == STREETS_BEFORE


def test_t1_to_t4_pass(w):
    problems = [p for p in validate.run(w) if p.code in ("T1", "T2", "T3", "T4")]
    assert problems == []


def test_aeroways_are_not_streets(w):
    st = streets.build(w)
    ours = {f["id"].partition("/")[2] for f in w.map if f["id"].startswith(("runway/", "taxiway/", "apron/"))}
    assert not ours & set(st.roads)
    assert not any(s.startswith(SLUG) for s in st.segments)


def test_transit_shapes_and_detours_are_untouched(w):
    assert hashlib.sha256((REPO / world.ALIGNMENTS).read_bytes()).hexdigest() == ALIGNMENTS_SHA256
    assert hashlib.sha256(gtfs.files(w)["shapes.txt"].encode()).hexdigest() == SHAPES_TXT_SHA256
    h = hashlib.sha256()
    for f in sorted((REPO / "world" / "disruptions" / "detours").rglob("*.toml")):
        h.update(str(f.relative_to(REPO)).encode())
        h.update(f.read_bytes())
    assert h.hexdigest() == DETOURS_SHA256


# ---------------------------------------------------------------- the script


def test_the_script_reproduces_the_committed_features_the_same_every_time(w, tool):
    committed = sorted((f for f in w.map if tool.ours(f)), key=lambda f: f["id"])
    new = sorted(tool.features(w), key=lambda f: f["id"])
    assert committed == new
    assert geojson.dumps(new) == geojson.dumps(sorted(tool.features(w), key=lambda f: f["id"]))


def test_a_second_run_changes_nothing(tmp_path):
    """Run over a copy of the world twice: the second run writes the same bytes as the first."""
    root = tmp_path / "repo"
    (root / "tools" / "world").mkdir(parents=True)
    for d in ("world", ".gitsheets"):
        shutil.copytree(REPO / d, root / d)
    (root / "tools" / "world" / "airport.py").write_bytes((REPO / "tools" / "world" / "airport.py").read_bytes())
    before = (root / "world" / "map.geojson").read_bytes()
    for _ in range(2):
        out = subprocess.run([sys.executable, str(root / "tools" / "world" / "airport.py")], capture_output=True,
                             text=True, cwd=root)
        assert out.returncode == 0, out.stderr
        assert (root / "world" / "map.geojson").read_bytes() == before


def test_the_script_check_passes():
    out = subprocess.run([sys.executable, str(REPO / "tools" / "world" / "airport.py"), "--check"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stderr
    assert "81 features match" in out.stdout


def test_renaming_and_the_code_are_one_line_each(w, tool):
    text = (REPO / "tools" / "world" / "airport.py").read_text().splitlines()
    assert sum(1 for line in text if line.startswith("NAME = ")) == 1
    assert sum(1 for line in text if line.startswith("IATA = ")) == 1
    named = [f for f in tool.features(w) if f["id"].partition("/")[2].startswith((SLUG, "airport-lot"))]
    assert all(f["properties"]["name"].startswith(tool.NAME) for f in named)
