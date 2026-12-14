"""Nil-Nil Stadium, the base map's first stadium (specs/world/base-map.md#stadiums)."""
import hashlib
import importlib.util

import pytest
from shapely.geometry import Point, shape
from shapely.ops import unary_union

from conftest import REPO
from null_island import geojson, gtfs, streets, world
from null_island.viewer import buildings

M_PER_DEG = 111_320
SLUG = "eastport-stadium"

# The transit shapes as they stood on main when the stadium was placed. Placing it moved none of them.
ALIGNMENTS_SHA256 = "6124ec350f97a6f9b016a11dff3b08c664e2c5ce29b64b817217a62eaa7b00af"
SHAPES_TXT_SHA256 = "eeff02b10e7689ce08b57a34d01022fbe5ca93104caee55f3efc05e27846a6e5"


@pytest.fixture(scope="module")
def w():
    return world.load(REPO)


@pytest.fixture(scope="module")
def by_id(w):
    return {f["id"]: f for f in w.map}


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("stadium", REPO / "tools" / "world" / "stadium.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def site(by_id):
    return by_id[f"stadium/{SLUG}"]


@pytest.fixture(scope="module")
def bowl(by_id):
    return by_id[f"building/{SLUG}"]


@pytest.fixture(scope="module")
def parts(w):
    return [f for f in w.map if f["id"].startswith(f"building-part/{SLUG}-")]


@pytest.fixture(scope="module")
def gates(w):
    return [f for f in w.map if f["id"].startswith(f"entrance/{SLUG}-gate-")]


def heights(f):
    return f["properties"].get("min_height", 0), f["properties"]["height"]


def metres(g):
    return [(g.bounds[2] - g.bounds[0]) * M_PER_DEG, (g.bounds[3] - g.bounds[1]) * M_PER_DEG]


def test_it_is_a_named_stadium_with_a_capacity_and_its_station(site, bowl, by_id):
    p = site["properties"]
    assert p["name"] == bowl["properties"]["name"] == "Nil-Nil Stadium"
    assert p["leisure"] == "stadium" and p["capacity"] == 32000
    assert p["nearest_station"] == "station/easting"
    assert bowl["properties"]["building"] == "stadium"
    pitch = by_id[f"pitch/{SLUG}"]["properties"]
    assert pitch["leisure"] == "pitch" and pitch["sport"] == "soccer"
    plaza = by_id[f"plaza/{SLUG}"]["properties"]
    assert plaza["highway"] == "pedestrian" and plaza["area"] == "yes"


def test_the_site_is_a_large_footprint_on_open_land_in_eastport(site, by_id):
    g = shape(site["geometry"])
    assert shape(by_id["district/eastport"]["geometry"]).contains(g)
    assert all(250 <= side <= 350 for side in metres(g))
    for f in by_id.values():
        if f["id"].partition("/")[0] in ("park", "water", "poi", "place"):
            assert not g.intersects(shape(f["geometry"])), f["id"]


def test_the_bowl_is_a_ring_of_tiers_around_an_open_centre(bowl, parts, by_id):
    g = shape(bowl["geometry"])
    rings = bowl["geometry"]["coordinates"]
    assert len(rings) == 2 and all(r[0] == r[-1] for r in rings)
    assert all(220 <= side <= 300 for side in metres(g))
    centre = shape({"type": "Polygon", "coordinates": [rings[1]]})
    pitch = shape(by_id[f"pitch/{SLUG}"]["geometry"])
    assert centre.contains(pitch) and not g.intersects(pitch.buffer(-1e-6))
    assert 100 <= metres(pitch)[0] <= 110 and 64 <= metres(pitch)[1] <= 75
    assert 16 <= len(parts) <= 40
    for f in parts:
        assert f["geometry"]["coordinates"][0][0] == f["geometry"]["coordinates"][0][-1], f["id"]
        assert g.buffer(1e-6).covers(shape(f["geometry"])), f["id"]
    assert unary_union([shape(f["geometry"]) for f in parts]).buffer(1e-7).covers(g)


def test_the_tiers_step_up_and_out_under_a_roof(parts, bowl):
    by = {f["id"].removeprefix(f"building-part/{SLUG}-"): f for f in parts}
    for side in ("north", "east", "south", "west"):
        lower, middle, upper, roof = (heights(by[f"{tier}-{side}"]) for tier in ("lower", "middle", "upper", "roof"))
        assert lower[1] < middle[1] < upper[1] <= roof[0] < roof[1], side
        assert 30 <= roof[1] <= 55, side
    assert max(heights(f)[1] for f in parts) == bowl["properties"]["height"]
    assert len([f for f in parts if "-gate-" in f["id"]]) >= 4
    assert len({f["properties"]["building:colour"] for f in parts}) >= 3


def test_its_gates_stand_on_the_outline_and_gate_a_faces_easting(w, bowl, gates):
    outline = shape(bowl["geometry"]).exterior
    assert len(gates) >= 4
    for f in gates:
        assert f["properties"]["entrance"] == "main"
        assert outline.distance(shape(f["geometry"])) * M_PER_DEG < 1, f["id"]
    easting = next(r for r in w.records("stations") if r["id"] == "easting")
    at = Point(easting["lon"], easting["lat"])
    nearest = min(gates, key=lambda f: shape(f["geometry"]).distance(at))
    assert nearest["properties"]["ref"] == "A"
    assert shape(nearest["geometry"]).distance(at) * M_PER_DEG < 150


def test_it_clears_every_road_alignment_station_and_stop(w, site, by_id):
    g = shape(site["geometry"])
    for f in w.map:
        if f["id"].partition("/")[0] in ("road", "bridge"):
            assert g.distance(shape(f["geometry"])) * M_PER_DEG >= 10, f["id"]
    for f in w.alignments:
        if f["id"] != "line/subway-c":   # the subway runs underground, along Equator Street to Easting
            assert g.distance(shape(f["geometry"])) * M_PER_DEG >= 10, f["id"]
    for sheet in ("stations", "stops"):
        for r in w.records(sheet):
            assert g.distance(Point(r["lon"], r["lat"])) * M_PER_DEG >= 10, r["id"]


def test_it_sits_beside_two_streets_that_carry_three_bus_routes(w, site, by_id):
    """A closure of Equator Street East or Radius Road beside the stadium must detour buses."""
    g = shape(site["geometry"])
    for road in ("road/equator-street-east", "road/radius-road"):
        assert g.distance(shape(by_id[road]["geometry"])) * M_PER_DEG < 30, road
    beside = sorted(f["id"] for f in w.alignments
                    if f["id"].startswith("route/") and g.distance(shape(f["geometry"])) * M_PER_DEG < 30)
    assert beside == ["route/bus-1", "route/bus-4", "route/bus-5"]


def test_no_provisional_building_stands_on_the_site(w, site):
    assert not unary_union([shape(f["geometry"]) for f in buildings.features(w)]).intersects(shape(site["geometry"]))


# Routes 9, 10 and 11 came after the stadium (specs/world/transit-network.md#downtown-bus-routes). Set aside, the
# alignments and shapes are the bytes they were when the stadium was placed.
LATER_ROUTES = ("route/bus-9", "route/bus-10", "route/bus-11")


def test_transit_shapes_are_untouched(w):
    feats, _ = geojson.read(REPO / world.ALIGNMENTS)
    earlier = geojson.dumps([f for f in feats if f["id"] not in LATER_ROUTES])
    assert hashlib.sha256(earlier.encode()).hexdigest() == ALIGNMENTS_SHA256
    rows = gtfs.files(w)["shapes.txt"].splitlines(keepends=True)
    earlier = "".join(r for r in rows if not r.startswith(tuple(f"{x}/" for x in LATER_ROUTES)))
    assert hashlib.sha256(earlier.encode()).hexdigest() == SHAPES_TXT_SHA256


def test_the_script_reproduces_the_committed_features(w, tool):
    committed = sorted((f for f in w.map if tool.ours(f)), key=lambda f: f["id"])
    assert committed == sorted(tool.features(), key=lambda f: f["id"])


def test_renaming_is_one_line(tool):
    assert sum(1 for line in (REPO / "tools" / "world" / "stadium.py").read_text().splitlines()
               if line.startswith("NAME = ")) == 1
    assert {f["properties"]["name"].startswith(tool.NAME) for f in tool.features()} == {True}


# The stadium's parking (specs/world/base-map.md#parking).
SEATS_PER_SPACE = 4
M2_PER_SPACE = 30


@pytest.fixture(scope="module")
def lots(w):
    return sorted((f for f in w.map if f["id"].startswith("parking/eastport-lot-")), key=lambda f: f["id"])


def area_m2(f):
    return shape(f["geometry"]).area * M_PER_DEG ** 2


def test_the_lots_are_tagged_as_osm_tags_a_surface_lot(lots, site):
    assert [f["properties"]["ref"] for f in lots] == ["Lot A", "Lot B", "Lot C"]
    for f in lots:
        p = f["properties"]
        assert (p["amenity"], p["parking"], p["access"]) == ("parking", "surface", "customers")
        assert p["name"] == f"{site['properties']['name']} {p['ref']}"
        assert p["capacity"] == int(area_m2(f) // M2_PER_SPACE) // 10 * 10, f["id"]


def test_the_lots_are_giant_one_space_per_four_seats(lots, site):
    spaces = sum(f["properties"]["capacity"] for f in lots)
    assert abs(spaces - site["properties"]["capacity"] / SEATS_PER_SPACE) <= 100, spaces
    assert 22 <= sum(area_m2(f) for f in lots) / 10_000 <= 26
    assert all(area_m2(f) >= 60_000 for f in lots), "each lot is at least 6 hectares"
    # Together the lots cover more than twice the stadium's whole site.
    assert sum(area_m2(f) for f in lots) > 2 * area_m2(site)


def test_the_lots_lie_east_and_south_away_from_easting(w, lots, site, by_id):
    g = shape(site["geometry"])
    easting = next(r for r in w.records("stations") if r["id"] == "easting")
    at = Point(easting["lon"], easting["lat"])
    for f in lots:
        lot = shape(f["geometry"])
        assert shape(by_id["district/eastport"]["geometry"]).contains(lot), f["id"]
        east, south = lot.bounds[0] >= g.bounds[2], lot.bounds[3] <= g.bounds[1]
        assert east or south, f["id"]
        # The walk from Easting to the stadium stays the short one.
        assert lot.distance(at) > 2 * g.distance(at) + 200 / M_PER_DEG, f["id"]


def test_the_lots_clear_the_site_roads_alignments_stations_and_stops(w, lots):
    for f in lots:
        g = shape(f["geometry"])
        for o in w.map:
            if o["id"].partition("/")[0] in ("road", "bridge", "stadium", "plaza", "building", "building-part", "park",
                                             "water") or (o["id"].startswith("parking/") and o["id"] != f["id"]):
                assert g.distance(shape(o["geometry"])) * M_PER_DEG >= 10, (f["id"], o["id"])
        for o in w.alignments:
            if o["id"] != "line/subway-c":   # underground
                assert g.distance(shape(o["geometry"])) * M_PER_DEG >= 10, (f["id"], o["id"])
        for sheet in ("stations", "stops"):
            for r in w.records(sheet):
                assert g.distance(Point(r["lon"], r["lat"])) * M_PER_DEG >= 10, (f["id"], r["id"])


def test_each_lot_has_an_entrance_on_a_road_that_carries_buses(w, lots, by_id):
    """Where event traffic would queue and slow routes 1, 4 and 5."""
    routes = {f["id"]: shape(f["geometry"]) for f in w.alignments if f["id"].startswith("route/")}
    passing = {}
    for f in lots:
        entrance = by_id[f["id"].replace("parking/", "entrance/")]
        assert entrance["properties"]["entrance"] == "yes" and entrance["properties"]["ref"] == f["properties"]["ref"]
        at = shape(entrance["geometry"])
        road = min(("road/equator-street-east", "road/radius-road"), key=lambda r: shape(by_id[r]["geometry"]).distance(at))
        assert shape(by_id[road]["geometry"]).distance(at) * M_PER_DEG < 1, f["id"]
        assert shape(f["geometry"]).distance(at) * M_PER_DEG <= 40, f["id"]
        passing[f["properties"]["ref"]] = sorted(r for r, g in routes.items() if g.distance(at) * M_PER_DEG < 3)
    assert passing == {"Lot A": ["route/bus-4", "route/bus-5"], "Lot B": ["route/bus-1"],
                       "Lot C": ["route/bus-4", "route/bus-5"]}


def test_the_lots_add_nothing_to_the_street_model(w):
    """Measured against the same map with the lots and their entrances taken off, so it holds whatever road is added."""
    st = streets.build(w)
    bare = world.load(REPO)
    bare.geo[world.MAP].features = [f for f in bare.map if not f["id"].startswith(("parking/eastport-lot",
                                                                                   "entrance/eastport-lot"))]
    without = streets.build(bare)
    assert (list(st.intersections), list(st.segments)) == (list(without.intersections), list(without.segments))
    assert not any(f["id"].startswith("road/") and "lot" in f["id"] for f in w.map)


def test_the_script_writes_the_same_lots_every_time(tool):
    assert geojson.dumps(tool.features()) == geojson.dumps(tool.features())
