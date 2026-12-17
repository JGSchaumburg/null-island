"""The named places of the base map (specs/world/base-map.md#named-places)."""
import re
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
    "road/grid-x-1": ("Schrayer Street", {"highway": "residential"}),
    "road/wylie-way": ("Wylie Way", {"highway": "residential"}),
    "park/four-square-park": ("Four Square Park", {"leisure": "park"}),
    "park/stop-times-square": ("Stop Times Square", {"leisure": "park"}),
    "road/grid-y-7": ("Wait For It Way", {"highway": "residential"}),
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


# ---------------------------------------------------------------- names on the grid


GRID = re.compile(r"^road/grid-([xy])([+-][0-9]+)(?:-(?:north|south|east|west))?$")
SIDES = {"x": ("East", "West", "Avenue"), "y": ("North", "South", "Street")}
FIRST_STREETS = {"road/grid-x-1": "Schrayer Street", "road/grid-x+1": "John Levin Boulevard",
                 "road/grid-y+1": "Continuous GTFS Way", "road/grid-y-1": "Soo Street"}
AWAITING_A_DECISION = {"road/grid-y-7": "Wait For It Way"}


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def test_numbered_grid_streets_keep_their_numbers(w):
    """specs/world/base-map.md#names-on-the-grid: the four 1st streets are named, South 7th Street awaits a
    decision, and every other grid street carries its number."""
    seen = set()
    for f in w.map:
        m = GRID.match(f["id"])
        if not m or m[2] in ("+0", "-0"):
            continue
        base = f"road/grid-{m[1]}{m[2]}"
        seen.add(base)
        n = int(m[2])
        positive, negative, kind = SIDES[m[1]]
        numbered = f"{positive if n > 0 else negative} {ordinal(abs(n))} {kind}"
        # A stretch beyond a park is its own feature and keeps the number: East 1st Avenue south of Datum Park.
        want = FIRST_STREETS.get(f["id"]) or AWAITING_A_DECISION.get(f["id"]) or numbered
        assert f["properties"]["name"] == want, f["id"]
    assert set(FIRST_STREETS) | set(AWAITING_A_DECISION) <= seen


# ---------------------------------------------------------------- Four Square Park, Schrayer Street and Wylie Way


def test_schrayer_street_and_north_5th_street_meet_at_the_park_corner(by_id):
    schrayer = shape(by_id["road/grid-x-1"]["geometry"])
    fifth = shape(by_id["road/grid-y+5"]["geometry"])
    crossing = schrayer.intersection(fifth)
    assert crossing.geom_type == "Point"
    park = shape(by_id["park/four-square-park"]["geometry"])
    west, south, east, north = park.bounds
    # The park's north-west corner is about 11 m from the crossing on each street, as Jarvus Square sits.
    assert 10 < (west - crossing.x) * M_PER_DEG < 12
    assert 10 < (crossing.y - north) * M_PER_DEG < 12
    assert 9 < schrayer.distance(park) * M_PER_DEG < 12 and 9 < fifth.distance(park) * M_PER_DEG < 12


def test_wylie_way_is_one_block_on_the_parks_east_side_opposite_schrayer_street(by_id):
    wylie = shape(by_id["road/wylie-way"]["geometry"])
    schrayer = shape(by_id["road/grid-x-1"]["geometry"])
    park = shape(by_id["park/four-square-park"]["geometry"])
    west, south, east, north = park.bounds
    (x0, y0), (x1, y1) = wylie.coords
    assert x0 == x1 and y0 < y1, "a straight line south to north"
    # It runs along the park's whole east side, as far from it as Schrayer Street is on the west.
    assert y0 < south and north < y1
    assert abs((x0 - east) - (west - schrayer.coords[0][0])) < 1e-9
    assert 9 < wylie.distance(park) * M_PER_DEG < 12
    # One block: it ends on North 4th Street and on North 5th Street, and meets no other road.
    fourth, fifth = shape(by_id["road/grid-y+4"]["geometry"]), shape(by_id["road/grid-y+5"]["geometry"])
    assert fourth.distance(Point(x0, y0)) == 0 and fifth.distance(Point(x1, y1)) == 0
    assert 190 < wylie.length * M_PER_DEG < 210
    met = {i for i, f in by_id.items() if i.startswith("road/") and i != "road/wylie-way"
           and wylie.distance(shape(f["geometry"])) * M_PER_DEG < 1}
    assert met == {"road/grid-y+4", "road/grid-y+5"}
    assert not GRID.match("road/wylie-way"), "a street off the grid has no grid slug"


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
    assert not [n for n in names if "West 1st Avenue" in n or "Mr G Way" in n]
    assert [f["id"] for f in w.map if f["properties"].get("name") == "Wylie Way"] == ["road/wylie-way"]
    assert [f["id"] for f in w.map if f["properties"].get("name") == "Schrayer Street"] == ["road/grid-x-1"]


def test_the_four_square_park_script_check_passes():
    out = subprocess.run([sys.executable, str(REPO / "tools" / "world" / "four_square_park.py"), "--check"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stderr


# ---------------------------------------------------------------- Stop Times Square and Wait For It Way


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


def test_the_level_crossing_on_schrayer_street_takes_its_name(by_id):
    assert by_id["level-crossing/rail-r2-grid-x-1"]["properties"]["name"] == \
        "Schrayer Street level crossing of the Epsilon Line"


def test_the_seventh_streets_old_names_are_gone_from_the_map(w):
    names = [f["properties"].get("name", "") for f in w.map]
    assert not [n for n in names if "South 7th Street" in n or "University Fields pitch" in n]


def test_the_stop_times_square_script_check_passes():
    out = subprocess.run([sys.executable, str(REPO / "tools" / "world" / "stop_times_square.py"), "--check"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stderr
