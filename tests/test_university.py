"""The University of Origin and Destination, the base map's first university (specs/world/base-map.md#universities)."""
import hashlib
import importlib.util
import json

import pytest
from shapely.geometry import Point, shape
from shapely.ops import unary_union

from conftest import REPO
from null_island import geojson, gtfs, streets, world
from null_island.viewer import buildings

M_PER_DEG = 111_320
SLUG = "northing-university"

# The transit shapes and detour paths as they stood on main when the university was placed. It moved none.
ALIGNMENTS_SHA256 = "6124ec350f97a6f9b016a11dff3b08c664e2c5ce29b64b817217a62eaa7b00af"
SHAPES_TXT_SHA256 = "eeff02b10e7689ce08b57a34d01022fbe5ca93104caee55f3efc05e27846a6e5"
DETOUR_PATHS_SHA256 = "4073e17c6745eb0e5024f375c6ad3cbcda67ba1593321821430a22f6681d841b"


@pytest.fixture(scope="module")
def w():
    return world.load(REPO)


@pytest.fixture(scope="module")
def by_id(w):
    return {f["id"]: f for f in w.map}


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("university", REPO / "tools" / "world" / "university.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def site(by_id):
    return by_id[f"university/{SLUG}"]


@pytest.fixture(scope="module")
def campus(w):
    """Every feature of the campus but the site, by kind."""
    out = {}
    for f in w.map:
        kind, _, slug = f["id"].partition("/")
        if kind != "university" and (slug == SLUG or slug.startswith(f"{SLUG}-")):
            out.setdefault(kind, []).append(f)
    return out


def metres(g):
    return [(g.bounds[2] - g.bounds[0]) * M_PER_DEG, (g.bounds[3] - g.bounds[1]) * M_PER_DEG]


def station(w, ident):
    r = next(r for r in w.records("stations") if r["id"] == ident)
    return Point(r["lon"], r["lat"])


def test_it_is_a_named_university_with_its_numbers_and_its_station(site, by_id):
    p = site["properties"]
    assert p["name"] == "University of Origin and Destination" and p["short_name"] == "UOD"
    assert p["amenity"] == "university" and p["nearest_station"] == "station/northing"
    assert (p["demand:students"], p["demand:staff"], p["demand:beds"]) == (16000, 3500, 2500)
    assert by_id[f"building/{SLUG}-library"]["properties"]["name"] == "The Legend"


def test_the_campus_holds_what_was_chosen(campus):
    kinds = {k: len(v) for k, v in campus.items()}
    assert kinds == {"building": 20, "building-part": 9, "park": 3, "pitch": 1, "footway": 9, "entrance": 3}
    types = [f["properties"]["building"] for f in campus["building"]]
    assert {t: types.count(t) for t in set(types)} == {"university": 11, "dormitory": 5, "library": 1,
                                                       "sports_centre": 1, "gatehouse": 2}
    assert {f["properties"]["name"] for f in campus["park"]} == {"The Quad", "Residence Court", "University Fields"}


def test_the_site_is_about_32_hectares_at_northing_clear_of_polaris_park(site, by_id):
    g = shape(site["geometry"])
    assert 30 <= g.area * M_PER_DEG ** 2 / 1e4 <= 34
    assert all(400 <= side <= 700 for side in metres(g))
    assert shape(by_id["district/northing"]["geometry"]).contains(g)
    for f in by_id.values():
        if f["id"].partition("/")[0] in ("park", "water", "poi", "place", "stadium") and SLUG not in f["id"]:
            assert not g.intersects(shape(f["geometry"])), f["id"]
    assert g.distance(shape(by_id["park/polaris-park"]["geometry"])) * M_PER_DEG < 300


def test_every_ring_is_closed_and_everything_lies_inside_the_site(site, campus):
    g = shape(site["geometry"]).buffer(1e-6)
    for kind, fs in campus.items():
        for f in fs:
            if f["geometry"]["type"] == "Polygon":
                assert all(r[0] == r[-1] and len(r) >= 4 for r in f["geometry"]["coordinates"]), f["id"]
            assert g.covers(shape(f["geometry"])), f["id"]


def test_no_two_buildings_overlap_and_footways_pass_through_none(campus):
    bs = [(f["id"], shape(f["geometry"])) for f in campus["building"]]
    for i, (a, ag) in enumerate(bs):
        for b, bg in bs[i + 1:]:
            assert not ag.relate_pattern(bg, "T********"), (a, b)
    for f in campus["footway"]:
        for b, bg in bs:
            assert not shape(f["geometry"]).relate_pattern(bg, "T********"), (f["id"], b)


def test_the_library_is_drawn_in_parts_stepping_up_to_a_64_m_lantern(by_id, campus):
    lib = by_id[f"building/{SLUG}-library"]
    outline = shape(lib["geometry"]).buffer(1e-6)
    parts = {f["id"].removeprefix(f"building-part/{SLUG}-library-"): f for f in campus["building-part"]}
    assert set(parts) == {"portico", "reading-room", "stacks", "drum", "dome-1", "dome-2", "dome-3", "dome-4", "lantern"}
    for f in parts.values():
        assert outline.covers(shape(f["geometry"])), f["id"]
    h = lambda k: (parts[k]["properties"].get("min_height", 0), parts[k]["properties"]["height"])  # noqa: E731
    stack = ["drum", "dome-1", "dome-2", "dome-3", "dome-4", "lantern"]
    for lower, upper in zip(stack, stack[1:]):
        assert h(lower)[1] == h(upper)[0], (lower, upper)
        assert shape(parts[lower]["geometry"]).covers(shape(parts[upper]["geometry"])), (lower, upper)
    assert h("lantern")[1] == lib["properties"]["height"] == 64
    assert lib["properties"]["height"] > max(f["properties"]["height"] for f in campus["building"] if f is not lib)


def test_heights_are_whole_metres_within_reason(campus):
    for f in campus["building"] + campus["building-part"]:
        assert isinstance(f["properties"]["height"], int) and 5 <= f["properties"]["height"] <= 64, f["id"]


def test_it_clears_every_road_alignment_station_and_stop(w, site):
    g = shape(site["geometry"])
    for f in w.map:
        if f["id"].partition("/")[0] in ("road", "bridge"):
            assert g.distance(shape(f["geometry"])) * M_PER_DEG >= 10, f["id"]
    for f in w.alignments:
        assert g.distance(shape(f["geometry"])) * M_PER_DEG >= 10, f["id"]
    for sheet in ("stations", "stops"):
        for r in w.records(sheet):
            assert g.distance(Point(r["lon"], r["lat"])) * M_PER_DEG >= 10, r["id"]


def test_the_main_gate_faces_northing_and_routes_2_and_5_stop_near_it(w, campus):
    gates = {f["id"].removeprefix(f"entrance/{SLUG}-gate-"): f for f in campus["entrance"]}
    assert {k: f["properties"]["entrance"] for k, f in gates.items()} == {"main-north": "main", "main-south": "main",
                                                                          "side": "yes"}
    main = [shape(gates[k]["geometry"]) for k in ("main-north", "main-south")]
    assert min(g.distance(station(w, "northing")) for g in main) * M_PER_DEG < 80
    side = shape(gates["side"]["geometry"])
    assert side.distance(station(w, "almanac")) < min(g.distance(station(w, "almanac")) for g in main)
    routes = {}
    for r in w.records("routes"):
        for s in w.stop_list("route-stops", "route", r["id"]):
            routes.setdefault(s, set()).add(r["ref"])
    near = set().union(*(routes.get(r["id"], set()) for r in w.records("stops")
                         if min(g.distance(Point(r["lon"], r["lat"])) for g in main) * M_PER_DEG < 150))
    assert {"2", "5"} <= near


def test_footways_are_not_streets(w, campus):
    st = streets.build(w)
    # Measured against the same map with the footways taken off, so it holds whatever road is added.
    bare = world.load(REPO)
    bare.geo[world.MAP].features = [f for f in bare.map if not f["id"].startswith("footway/")]
    without = streets.build(bare)
    assert (list(st.intersections), list(st.segments)) == (list(without.intersections), list(without.segments))
    # 48, 43 of routes 9, 10 and 11, route 1's 56 more on the ring, route 7's block that Wylie Way cuts in two, and
    # route 1's block of Radius Road and route 4's stretch of Shore Road that Maeve's Crossing cuts in two
    assert len({s for p in st.patterns.values() for s in p.segments}) == 91 + 56 + 1 + 2
    walks = {f["id"].partition("/")[2] for f in campus["footway"]}
    assert not walks & set(st.roads)
    assert not any(w_ in i for i in st.intersections for w_ in walks)


def test_no_provisional_building_stands_on_the_site(w, site):
    assert not unary_union([shape(f["geometry"]) for f in buildings.features(w)]).intersects(shape(site["geometry"]))


# Routes 9, 10 and 11 came after the university (specs/world/transit-network.md#downtown-bus-routes). Set aside, the
# alignments and shapes are the bytes they were when the university was placed.
LATER_ROUTES = ("route/bus-9", "route/bus-10", "route/bus-11")


def test_transit_shapes_and_detour_paths_are_untouched(w):
    feats, _ = geojson.read(REPO / world.ALIGNMENTS)
    earlier = geojson.dumps([f for f in feats if f["id"] not in LATER_ROUTES])
    assert hashlib.sha256(earlier.encode()).hexdigest() == ALIGNMENTS_SHA256
    rows = gtfs.files(w)["shapes.txt"].splitlines(keepends=True)
    earlier = "".join(r for r in rows if not r.startswith(tuple(f"{x}/" for x in LATER_ROUTES)))
    assert hashlib.sha256(earlier.encode()).hexdigest() == SHAPES_TXT_SHA256
    paths = sorted((r["id"], r["path"]) for r in w.records("detours"))
    assert hashlib.sha256(json.dumps(paths).encode()).hexdigest() == DETOUR_PATHS_SHA256


def test_the_script_reproduces_the_committed_map_and_a_second_run_changes_nothing(w, tool):
    committed = sorted((f for f in w.map if tool.ours(f)), key=lambda f: f["id"])
    assert committed == sorted(tool.features(), key=lambda f: f["id"])
    text = (REPO / world.MAP).read_text(encoding="utf-8")
    once = geojson.dumps([f for f in w.map if not tool.ours(f)] + tool.features())
    twice = geojson.dumps([f for f in json.loads(once)["features"] if not tool.ours(f)] + tool.features())
    assert text == once == twice


def test_renaming_is_one_line_each(tool, site):
    lines = (REPO / "tools" / "world" / "university.py").read_text().splitlines()
    for key in ("NAME = ", "LIBRARY = ", "SHORT_NAME = "):
        assert sum(1 for line in lines if line.startswith(key)) == 1, key
    assert site["properties"]["name"] == tool.NAME
    assert {f["properties"]["name"] for f in tool.features() if f["id"].startswith("entrance/")
            and f["properties"]["entrance"] == "main"} == {f"{tool.NAME} Main Gate"}
