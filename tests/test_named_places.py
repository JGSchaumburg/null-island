"""The named places of the base map (specs/world/base-map.md#named-places)."""
import subprocess
import sys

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
    "road/grid-x-1": ("Wylie Way", {"highway": "residential"}),
    "road/grid-y+5": ("Schrayer Street", {"highway": "residential"}),
    "park/four-square-park": ("Four Square Park", {"leisure": "park"}),
    "park/stop-times-square": ("Stop Times Square", {"leisure": "park"}),
    "road/grid-y-7": ("Wait For It Way", {"highway": "residential"}),
    "road/grid-y+7": ("Mr G Way", {"highway": "residential"}),
    "pitch/northing-university": ("Conditionally Required Field", {"leisure": "pitch", "sport": "soccer"}),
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


@pytest.mark.parametrize("ident", ["park/jarvus-square", "water/transit-lake", "park/four-square-park", "park/stop-times-square"])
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


# ---------------------------------------------------------------- Wylie Way, Schrayer Street and Four Square Park


def test_wylie_way_and_schrayer_street_cross_at_the_park_corner(by_id):
    wylie = shape(by_id["road/grid-x-1"]["geometry"])
    schrayer = shape(by_id["road/grid-y+5"]["geometry"])
    crossing = wylie.intersection(schrayer)
    assert crossing.geom_type == "Point"
    park = shape(by_id["park/four-square-park"]["geometry"])
    west, south, east, north = park.bounds
    # The park's north-west corner is about 11 m from the crossing on each street, as Jarvus Square sits.
    assert 10 < (west - crossing.x) * M_PER_DEG < 12
    assert 10 < (crossing.y - north) * M_PER_DEG < 12
    assert 9 < wylie.distance(park) * M_PER_DEG < 12 and 9 < schrayer.distance(park) * M_PER_DEG < 12


def test_four_square_park_is_a_small_park_one_block_from_north_meridian_station(w, by_id):
    park = shape(by_id["park/four-square-park"]["geometry"])
    west, south, east, north = park.bounds
    assert 80 < (east - west) * M_PER_DEG < 100 and 80 < (north - south) * M_PER_DEG < 100
    station, = [r for r in w.records("stations") if r["id"] == "north-meridian"]
    assert park.distance(Point(station["lon"], station["lat"])) * M_PER_DEG < 150
    assert shape(by_id["district/origin"]["geometry"]).contains(park)


def test_four_square_park_is_clear_of_streets_alignments_stations_and_stops(w, by_id):
    park = shape(by_id["park/four-square-park"]["geometry"])
    for f in w.map:
        if f["id"].partition("/")[0] in ("road", "bridge", "park", "water", "building", "level-crossing") \
                and f["id"] != "park/four-square-park":
            assert not park.intersects(shape(f["geometry"])), f["id"]
    for f in w.alignments:
        assert not park.intersects(shape(f["geometry"])), f["id"]
    for sheet in ("stations", "stops"):
        for r in w.records(sheet):
            assert not park.intersects(Point(r["lon"], r["lat"]).buffer(0.0001)), r["id"]


def test_the_old_names_are_gone_from_the_map(w):
    names = [f["properties"].get("name", "") for f in w.map]
    assert not [n for n in names if "West 1st Avenue" in n or "North 5th Street" in n]


def test_the_four_square_park_script_check_passes():
    out = subprocess.run([sys.executable, str(REPO / "tools" / "world" / "four_square_park.py"), "--check"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stderr


# ---------------------------------------------------------------- Stop Times Square, Wait For It Way and Mr G Way


def test_stop_times_square_is_jarvus_square_mirrored_across_meridian_avenue(by_id):
    square = shape(by_id["park/stop-times-square"]["geometry"])
    jarvus = shape(by_id["park/jarvus-square"]["geometry"])
    west, south, east, north = square.bounds
    assert (west, south, east, north) == (-jarvus.bounds[2], jarvus.bounds[1], -jarvus.bounds[0], jarvus.bounds[3])
    assert shape(by_id["district/origin"]["geometry"]).contains(square)


def test_stop_times_square_is_clear_of_streets_alignments_stations_and_stops(w, by_id):
    square = shape(by_id["park/stop-times-square"]["geometry"])
    for f in w.map:
        if f["id"].partition("/")[0] in ("road", "bridge", "park", "water", "building", "level-crossing") \
                and f["id"] != "park/stop-times-square":
            assert not square.intersects(shape(f["geometry"])), f["id"]
    for f in w.alignments:
        assert not square.intersects(shape(f["geometry"])), f["id"]
    for sheet in ("stations", "stops"):
        for r in w.records(sheet):
            assert not square.intersects(Point(r["lon"], r["lat"]).buffer(0.0001)), r["id"]


def test_the_level_crossing_on_wait_for_it_way_takes_its_name(by_id):
    assert by_id["level-crossing/rail-r2-grid-y-7"]["properties"]["name"] == \
        "Wait For It Way level crossing of the Epsilon Line"


def test_the_seventh_streets_old_names_are_gone_from_the_map(w):
    names = [f["properties"].get("name", "") for f in w.map]
    assert not [n for n in names if "North 7th Street" in n or "South 7th Street" in n or "University Fields pitch" in n]


def test_the_stop_times_square_script_check_passes():
    out = subprocess.run([sys.executable, str(REPO / "tools" / "world" / "stop_times_square.py"), "--check"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stderr
