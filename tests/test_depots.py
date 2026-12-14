"""SimTA's depots on the base map (specs/world/base-map.md#depots, specs/behaviors/non-revenue.md#depots)."""
import hashlib
import importlib.util
import subprocess
import sys

import pytest
from shapely.geometry import LineString, Point, shape
from shapely.ops import unary_union

from conftest import REPO
from null_island import geojson, gtfs, streets, world
from null_island.viewer import buildings

M_PER_DEG = 111_320
GARAGE, OUTSTATION, YARD, SUBWAY_YARD = "waypoint-garage", "epsilon-outstation", "bearing-yard", "antipode-yard"

# The transit shapes as they stand on main at 16ccd7e, with routes 9, 10 and 11, the base the depots were last
# placed on. Placing them moved none of them.
ALIGNMENTS_SHA256 = "f10a8c9a0c610265c79b713fb01b008e7c370fc51276d748d517afad6582efc7"
SHAPES_TXT_SHA256 = "21954904bc4253d76cd225a89289477032be6b2ac21c62a8d10dffcd947e1f78"


@pytest.fixture(scope="module")
def w():
    return world.load(REPO)


@pytest.fixture(scope="module")
def by_id(w):
    return {f["id"]: f for f in w.map}


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("depots", REPO / "tools" / "world" / "depots.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def of(w, kind, slug):
    return [f for f in w.map if f["id"].startswith(f"{kind}/{slug}-")]


def m(a, b):
    return a.distance(b) * M_PER_DEG


def area_ha(g):
    return g.area * M_PER_DEG ** 2 / 10_000


def site(by_id, slug):
    return shape(by_id[f"depot/{slug}"]["geometry"])


def point(r):
    return Point(r["lon"], r["lat"])


def test_each_depot_is_tagged_named_and_sized(by_id):
    garage = by_id[f"depot/{GARAGE}"]["properties"]
    assert garage["name"] == "Waypoint Garage"
    assert (garage["landuse"], garage["industrial"], garage["depot"], garage["capacity"]) == \
        ("industrial", "depot", "bus", 92)
    out = by_id[f"depot/{OUTSTATION}"]["properties"]
    assert out["name"] == "Epsilon Outstation" and out["depot"] == "bus" and out["capacity"] == 4
    yard = by_id[f"depot/{YARD}"]["properties"]
    assert yard["name"] == "Bearing Yard"
    assert (yard["landuse"], yard["depot"], yard["capacity"]) == ("railway", "train", 12)
    assert "industrial" not in yard
    assert 2.0 <= area_ha(site(by_id, GARAGE)) <= 4.0
    assert 0.2 <= area_ha(site(by_id, OUTSTATION)) <= 1.0


def test_the_garage_has_a_maintenance_building_a_wash_a_fuel_canopy_an_apron_bays_and_gates(w, by_id):
    g = site(by_id, GARAGE)
    blds = {f["id"]: f["properties"] for f in of(w, "building", GARAGE)}
    assert blds[f"building/{GARAGE}-maintenance"]["building"] == "industrial"
    wash = blds[f"building/{GARAGE}-wash"]
    assert (wash["amenity"], wash["access"], wash["bus"]) == ("car_wash", "no", "designated")
    fuel = blds[f"building/{GARAGE}-fuel"]
    assert (fuel["building"], fuel["amenity"], fuel["access"]) == ("roof", "fuel", "private")
    for f in of(w, "building", GARAGE):
        assert g.covers(shape(f["geometry"])), f["id"]
        assert 5 <= f["properties"]["height"] <= 15, f["id"]
    apron = shape(by_id[f"parking/{GARAGE}-apron"]["geometry"])
    bays = of(w, "parking-space", GARAGE)
    assert len(bays) == 92
    for f in bays:
        b = shape(f["geometry"])
        assert apron.covers(b), f["id"]
        sides = sorted(s * M_PER_DEG for s in (b.bounds[2] - b.bounds[0], b.bounds[3] - b.bounds[1]))
        assert 4 <= sides[0] <= 5 and 13 <= sides[1] <= 16, f["id"]
    assert not unary_union([shape(f["geometry"]) for f in of(w, "building", GARAGE)]).intersects(apron)


def test_the_garage_gates_open_onto_equator_street_east_near_easting(w, by_id):
    road = shape(by_id["road/equator-street-east"]["geometry"])
    stop = next(point(r) for r in w.records("stops") if r["name"] == "Easting Station")
    gates = of(w, "gate", GARAGE)
    assert len(gates) == 2
    for f in gates:
        p = shape(f["geometry"])
        assert site(by_id, GARAGE).exterior.distance(p) * M_PER_DEG < 1, f["id"]
        assert m(road, p) <= 15, f["id"]
        assert m(stop, p) <= 400, f["id"]


def test_the_outstation_opens_onto_epsilon_loop_road_near_epsilon_landing(w, by_id):
    road = shape(by_id["road/epsilon-loop-road"]["geometry"])
    stop = next(point(r) for r in w.records("stops") if r["name"] == "Epsilon Landing Station")
    (gate,) = of(w, "gate", OUTSTATION)
    assert m(road, shape(gate["geometry"])) <= 15
    assert m(stop, shape(gate["geometry"])) <= 500
    assert shape(by_id["island/epsilon-isle"]["geometry"]).contains(site(by_id, OUTSTATION))


def test_the_yard_is_long_and_narrow_beside_the_headway_line(w, by_id):
    g = site(by_id, YARD)
    ring = list(g.exterior.coords)[:4]
    sides = sorted(LineString([a, b]).length * M_PER_DEG for a, b in zip(ring, ring[1:] + ring[:1]))
    assert 400 <= sides[-1] <= 900 and 40 <= sides[0] <= 100
    r1 = shape(next(f for f in w.alignments if f["id"] == "line/rail-r1")["geometry"])
    assert 10 <= m(g, r1) <= 30


def test_the_yard_has_a_lead_a_fan_of_storage_tracks_and_a_shop(w, by_id):
    g = site(by_id, YARD)
    tracks = {f["id"]: f for f in of(w, "track", YARD)}
    lead = tracks.pop(f"track/{YARD}-lead")
    assert lead["properties"]["joins"] == "line/rail-r1"
    r1 = shape(next(f for f in w.alignments if f["id"] == "line/rail-r1")["geometry"])
    c = lead["geometry"]["coordinates"]
    assert m(r1, Point(c[0])) <= 1 and g.covers(Point(c[-1]))
    storage = [f for i, f in tracks.items() if i[len(f"track/{YARD}-"):].isdigit()]
    assert len(storage) == 6
    for f in tracks.values():
        assert f["properties"]["railway"] == "rail" and f["properties"]["service"] == "yard"
        assert g.buffer(1 / M_PER_DEG).covers(shape(f["geometry"])), f["id"]
    assert all(300 <= shape(f["geometry"]).length * M_PER_DEG <= 500 for f in storage)
    shop = by_id[f"building/{YARD}-shop"]
    assert shop["properties"]["railway"] == "workshop" and g.covers(shape(shop["geometry"]))
    into = [f for i, f in tracks.items() if "-shop-" in i]
    assert len(into) == 2 and all(shape(f["geometry"]).intersects(shape(shop["geometry"])) for f in into)


@pytest.mark.parametrize("slug", [GARAGE, OUTSTATION, YARD, SUBWAY_YARD])
def test_each_site_clears_roads_alignments_stations_stops_parks_lakes_venues_and_lots(w, by_id, slug):
    g = site(by_id, slug)
    for f in w.map:
        kind = f["id"].partition("/")[0]
        if kind in ("road", "bridge"):
            assert m(g, shape(f["geometry"])) >= 10, f["id"]
        if kind in ("park", "water", "stadium", "university") or (kind == "depot" and not f["id"].endswith(slug)):
            assert not g.intersects(shape(f["geometry"])), f["id"]
        if kind == "parking" and not f["id"].startswith(f"parking/{slug}-"):
            assert m(g, shape(f["geometry"])) >= 10, f["id"]      # the stadium's lots lie across the street
    for f in w.alignments:
        if not f["id"].startswith("line/subway"):
            assert m(g, shape(f["geometry"])) >= 10, f["id"]
    for sheet in ("stations", "stops"):
        for r in w.records(sheet):
            assert m(g, point(r)) >= 20, r["id"]


def test_no_provisional_building_stands_on_a_depot(w, by_id):
    boxes = unary_union([shape(f["geometry"]) for f in buildings.features(w)])
    for slug in (GARAGE, OUTSTATION, YARD, SUBWAY_YARD):
        assert not boxes.intersects(site(by_id, slug)), slug


def test_transit_shapes_are_untouched(w):
    assert hashlib.sha256((REPO / world.ALIGNMENTS).read_bytes()).hexdigest() == ALIGNMENTS_SHA256
    assert hashlib.sha256(gtfs.files(w)["shapes.txt"].encode()).hexdigest() == SHAPES_TXT_SHA256


def test_the_street_model_is_unchanged(w, tool):
    """Depots add no street: a gate is not an intersection and a yard is not a road (specs/world/streets.md). Measured
    against the same map with the depots taken off, so it holds whatever road is added."""
    model = streets.build(w)
    bare = world.load(REPO)
    bare.geo[world.MAP].features = [f for f in bare.map if not tool.ours(f)]
    without = streets.build(bare)
    assert list(model.intersections) == list(without.intersections)
    assert list(model.segments) == list(without.segments)


def test_the_script_reproduces_the_committed_features_the_same_every_time(w, tool):
    committed = sorted((f for f in w.map if tool.ours(f)), key=lambda f: f["id"])
    new = sorted(tool.features(), key=lambda f: f["id"])
    assert committed == new
    assert geojson.dumps(new) == geojson.dumps(sorted(tool.features(), key=lambda f: f["id"]))


def test_the_script_check_passes():
    out = subprocess.run([sys.executable, str(REPO / "tools" / "world" / "depots.py"), "--check"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stderr
    assert "139 features match" in out.stdout


def test_renaming_is_one_line_each(tool):
    for slug, name in tool.NAMES.items():
        assert all(f["properties"]["name"].startswith(name) for f in tool.features()
                   if f["id"].partition("/")[2].startswith(slug))


# ---------------------------------------------------------------- Antipode Yard, the subway yard


def test_the_subway_yard_is_tagged_and_sized_for_the_subway_fleet(w, by_id):
    from null_island import schedule
    yard = by_id[f"depot/{SUBWAY_YARD}"]["properties"]
    assert yard["name"] == "Antipode Yard"
    assert (yard["landuse"], yard["depot"], yard["capacity"]) == ("railway", "subway", 28)
    assert "industrial" not in yard
    g = site(by_id, SUBWAY_YARD)
    ring = list(g.exterior.coords)[:4]
    sides = sorted(LineString([a, b]).length * M_PER_DEG for a, b in zip(ring, ring[1:] + ring[:1]))
    assert 480 <= sides[-1] <= 500 and 115 <= sides[0] <= 130
    # The peak is the most subway blocks on any service, the fleet a fifth more for spares
    # (specs/behaviors/non-revenue.md#the-fleet), and it fits.
    blocks = {}
    for t in schedule.build(w).trips:
        if t.route_id.startswith("line/subway-"):
            blocks.setdefault(t.service_id, set()).add(t.block_id)
    peak = max(len(b) for b in blocks.values())
    fleet = peak + -(-peak // 5)
    assert (peak, fleet) == (20, 24) and fleet <= yard["capacity"]


def test_the_subway_yard_has_a_tunnel_lead_to_a_portal_a_ladder_storage_tracks_and_a_shop(w, by_id):
    g = site(by_id, SUBWAY_YARD)
    tracks = {f["id"]: f for f in of(w, "track", SUBWAY_YARD)}
    lead = tracks.pop(f"track/{SUBWAY_YARD}-lead")
    p = lead["properties"]
    assert (p["joins"], p["railway"], p["service"], p["tunnel"], p["layer"]) == \
        ("line/subway-c", "subway", "yard", "yes", "-1")
    c = lead["geometry"]["coordinates"]
    easting = next(r for r in w.records("stations") if r["id"] == "easting")
    assert c[0] == [easting["lon"], easting["lat"]]                 # off the end of the Cerulean Line
    portal = Point(c[-1])
    assert g.covers(portal) and g.exterior.distance(portal) * M_PER_DEG < 20   # just inside the west fence
    assert 400 <= shape(lead["geometry"]).length * M_PER_DEG <= 600
    ladder = tracks.pop(f"track/{SUBWAY_YARD}-ladder")
    assert ladder["geometry"]["coordinates"][0] == c[-1]             # the yard's first surface track starts there
    storage = [f for i, f in tracks.items() if i[len(f"track/{SUBWAY_YARD}-"):].isdigit()]
    assert len(storage) == 14 and 2 * len(storage) == by_id[f"depot/{SUBWAY_YARD}"]["properties"]["capacity"]
    assert all(shape(f["geometry"]).length * M_PER_DEG >= 2 * 120 + 30 for f in storage)   # two trains each
    for f in tracks.values():
        assert f["properties"]["railway"] == "subway" and "tunnel" not in f["properties"], f["id"]
        assert g.buffer(1 / M_PER_DEG).covers(shape(f["geometry"])), f["id"]
    shop = by_id[f"building/{SUBWAY_YARD}-shop"]
    assert shop["properties"]["railway"] == "workshop" and g.covers(shape(shop["geometry"]))
    into = [f for i, f in tracks.items() if "-shop-" in i]
    assert len(into) == 2 and all(shape(f["geometry"]).intersects(shape(shop["geometry"])) for f in into)


def test_the_subway_yard_sits_east_of_the_garage_clear_of_the_street_and_its_stop(w, by_id):
    g = site(by_id, SUBWAY_YARD)
    assert 40 <= m(g, site(by_id, GARAGE)) <= 60
    assert site(by_id, GARAGE).bounds[2] < g.bounds[0]
    assert 30 <= m(g, shape(by_id["road/equator-street-east"]["geometry"])) <= 40
    stop = next(point(r) for r in w.records("stops") if r["name"] == "Equator Street East at Eastport")
    assert m(g, stop) >= 20
    assert m(g, site(by_id, YARD)) > 500
