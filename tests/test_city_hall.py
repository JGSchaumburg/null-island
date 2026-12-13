"""Null Island City Hall, the base map's first building (specs/world/base-map.md#named-places)."""
import importlib.util
import math

import pytest
from shapely.geometry import Point, box, shape
from shapely.ops import unary_union

from conftest import REPO
from null_island import world
from null_island.viewer import buildings

M_PER_DEG = 111_320
BLOCK = box(0, -0.0018, 0.0018, 0)          # southeast of City Hall station, between the street centre lines


@pytest.fixture(scope="module")
def w():
    return world.load(REPO)


@pytest.fixture(scope="module")
def hall(w):
    return next(f for f in w.map if f["id"] == "building/city-hall")


@pytest.fixture(scope="module")
def parts(w):
    return [f for f in w.map if f["id"].startswith("building-part/city-hall-")]


def heights(f):
    return f["properties"].get("min_height", 0), f["properties"]["height"]


def test_city_hall_is_a_named_townhall_drawn_in_parts(hall, parts):
    assert hall["properties"]["name"] == "Null Island City Hall"
    assert hall["properties"]["building"] == "townhall"
    assert 20 <= len(parts) <= 60
    assert all(f["properties"]["building:part"] == "yes" for f in parts)


def test_it_fills_one_block_with_an_open_courtyard(hall, parts):
    g = shape(hall["geometry"])
    assert BLOCK.contains(g)
    side = (g.bounds[2] - g.bounds[0]) * M_PER_DEG
    assert 150 < side < 200
    courtyard = Point(0.0009, -0.0009).buffer(0.0003)
    assert not g.intersects(courtyard) and len(hall["geometry"]["coordinates"]) == 2
    for f in parts:
        assert g.buffer(1e-6).covers(shape(f["geometry"])), f["id"]


def test_it_clears_streets_the_square_alignments_and_stations(w, hall):
    g = shape(hall["geometry"])
    for f in w.map:
        kind = f["id"].partition("/")[0]
        if kind in ("road", "bridge"):
            assert g.distance(shape(f["geometry"])) * M_PER_DEG > 10, f["id"]
        if kind in ("park", "water"):
            assert not g.intersects(shape(f["geometry"])), f["id"]
    for f in w.alignments:
        if f["id"] not in ("line/subway-v", "line/subway-c"):
            assert g.distance(shape(f["geometry"])) * M_PER_DEG > 10, f["id"]
    for sheet in ("stations", "stops"):
        for r in w.records(sheet):
            assert g.distance(Point(r["lon"], r["lat"])) * M_PER_DEG > 10, r["id"]


def test_the_tower_faces_jarvus_square(w, parts):
    square = shape(next(f for f in w.map if f["id"] == "park/jarvus-square")["geometry"])
    tower = shape(next(f for f in parts if f["id"].endswith("-tower-shaft"))["geometry"])
    assert tower.distance(square) * M_PER_DEG < 30
    assert tower.centroid.y > -0.0003 and abs(tower.centroid.x - square.centroid.x) < 1e-6


def test_stacked_stages_meet_exactly_and_narrow_upwards(parts):
    by = {f["id"].removeprefix("building-part/city-hall-"): f for f in parts}
    for f in parts:
        lo, hi = heights(f)
        assert 0 <= lo < hi, f["id"]
    stages = ["north-entrance", "tower-shaft", "tower-clock", "tower-upper", "tower-drum", "tower-dome",
              "tower-lantern", "tower-finial"]
    for below, above in zip(stages, stages[1:]):
        assert heights(by[below])[1] == heights(by[above])[0], (below, above)
        a, b = shape(by[below]["geometry"]), shape(by[above]["geometry"])
        assert a.covers(b) and b.area < a.area, (below, above)
    # Parts on the same ground never share a height, so no faces fight.
    for i, a in enumerate(parts):
        for b in parts[i + 1:]:
            (alo, ahi), (blo, bhi) = heights(a), heights(b)
            if shape(a["geometry"]).intersection(shape(b["geometry"])).area > 0:
                assert ahi <= blo or bhi <= alo, (a["id"], b["id"])


def test_the_tower_is_the_tallest_structure_by_far(w, hall, parts):
    top = max(heights(f)[1] for f in parts)
    assert top == hall["properties"]["height"] and 120 <= top <= 160
    boxes = buildings.features(w)
    tallest_box = max(f["properties"]["height"] for f in boxes)
    others = [heights(f)[1] for f in w.map if f["id"].partition("/")[0] in ("building", "building-part")
              and f["id"] != "building/city-hall" and not f["id"].startswith("building-part/city-hall-")]
    assert top >= 2 * max([tallest_box] + others)
    wings = [heights(f)[1] for f in parts if "-wing-" in f["id"]]
    pavilions = [heights(f)[1] for f in parts if f["id"].endswith("-pavilion")]
    assert 25 <= min(wings) and max(wings) < min(pavilions) <= 40


def test_no_provisional_box_stands_on_its_block(w):
    boxes = unary_union([shape(f["geometry"]) for f in buildings.features(w)])
    assert not boxes.intersects(BLOCK)


def test_the_script_reproduces_the_committed_features(w):
    spec = importlib.util.spec_from_file_location("city_hall", REPO / "tools" / "world" / "city_hall.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    committed = sorted((f for f in w.map if mod._ours(f)), key=lambda f: f["id"])
    assert committed == sorted(mod.features(), key=lambda f: f["id"])
    assert all(math.isfinite(c) for f in committed for ring in f["geometry"]["coordinates"] for p in ring for c in p)
