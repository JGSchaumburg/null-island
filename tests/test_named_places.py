"""The named places of the base map (specs/world/base-map.md#named-places)."""
import pytest
from shapely.geometry import Point, shape
from shapely.ops import unary_union

from conftest import REPO
from null_island import world
from null_island.viewer import buildings

NAMED = {
    "park/jarvus-square": ("Jarvus Square", {"leisure": "park"}),
    "road/grid-y+1": ("Continuous GTFS Way", {"highway": "residential"}),
    "road/grid-x+1": ("John Levin Boulevard", {"highway": "residential"}),
    "road/grid-y-1": ("Soo Street", {"highway": "residential"}),
    "water/transit-lake": ("Transit Lake", {"natural": "water", "water": "lake"}),
    "building/city-hall": ("Null Island City Hall", {"building": "townhall"}),
    "stadium/eastport-stadium": ("Nil-Nil Stadium", {"leisure": "stadium"}),
}
M_PER_DEG = 111_320


@pytest.fixture(scope="module")
def w():
    return world.load(REPO)


@pytest.fixture(scope="module")
def by_id(w):
    return {f["id"]: f for f in w.map}


@pytest.mark.parametrize("ident", sorted(NAMED))
def test_named_place_exists_with_its_kind(by_id, ident):
    name, tags = NAMED[ident]
    p = by_id[ident]["properties"]
    assert p["name"] == name
    assert {k: p.get(k) for k in tags} == tags


def test_the_square_is_one_block_beside_city_hall_in_origin(by_id):
    square = shape(by_id["park/jarvus-square"]["geometry"])
    assert shape(by_id["district/origin"]["geometry"]).contains(square)
    city_hall = shape(by_id["poi/city-hall"]["geometry"])
    assert square.distance(city_hall) * M_PER_DEG < 20
    side = (square.bounds[2] - square.bounds[0]) * M_PER_DEG
    assert 150 < side < 200 and square.area * M_PER_DEG ** 2 > 150 ** 2


def test_the_square_is_clear_of_streets_alignments_stations_and_stops(w, by_id):
    square = shape(by_id["park/jarvus-square"]["geometry"])
    for f in w.map:
        if f["id"].partition("/")[0] in ("road", "bridge", "park", "water") and f["id"] != "park/jarvus-square":
            assert not square.intersects(shape(f["geometry"])), f["id"]
    for f in w.alignments:
        assert not square.intersects(shape(f["geometry"])), f["id"]
    for sheet in ("stations", "stops"):
        for r in w.records(sheet):
            assert not square.intersects(Point(r["lon"], r["lat"]).buffer(0.0001)), r["id"]


def test_transit_lake_is_a_hole_in_transfer_hill(by_id):
    lake = by_id["water/transit-lake"]["geometry"]["coordinates"]
    rings = by_id["district/transfer-hill"]["geometry"]["coordinates"]
    assert rings[1] == list(reversed(lake[0]))


@pytest.mark.parametrize("ident", ["park/jarvus-square", "water/transit-lake"])
def test_no_provisional_building_stands_on_it(w, by_id, ident):
    area = shape(by_id[ident]["geometry"])
    built = unary_union([shape(f["geometry"]) for f in buildings.features(w)])
    assert not built.intersects(area)


def test_no_transit_name_takes_a_new_place_name(w):
    names = [r["name"] for sheet in ("stations", "stops", "lines", "routes") for r in w.records(sheet)]
    for place, _ in NAMED.values():
        assert not [n for n in names if place in n], place


def test_eichler_station_keeps_its_id(w):
    station, = [r for r in w.records("stations") if r["name"] == "Eichler Station"]
    assert station["id"] == "plumb-street" and station["mode"] == "subway"
    assert not [r for sheet in ("stations", "stops") for r in w.records(sheet) if "Plumb" in r["name"]]
