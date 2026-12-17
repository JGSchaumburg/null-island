"""Each rule in specs/world/validation.md fires on a world broken in exactly that way, and only it fires."""
import importlib.util

import pytest
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from conftest import ALIGNMENTS, MAP, REPO
from null_island import validate

def _script(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "tools" / "world" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


BREAKS = {}
# Rules a break also fires because one rule implies another (specs/world/validation.md): a stop off every road is
# off its alignment (T4 and N4), a bus alignment off land is off the streets (N2 and T3), a detour path far from
# every road is not along one (D11 and D16), and a downtown cut off from the ring is out of its garage's reach (T8
# and M21).
ALSO = {}


def breaks(code, also=()):
    def register(fn):
        BREAKS.setdefault(code, []).append(fn)
        ALSO[fn] = set(also)
        return fn
    return register


def r5(x):
    return round(x, 5)


# ---------------------------------------------------------------- Form


@breaks("F1")
def map_not_one_feature_per_line(w):
    text = w.path(MAP).read_text(encoding="utf-8")
    w.path(MAP).write_text(text.replace("},\n{", "},{", 1), encoding="utf-8")


@breaks("F1")
def alignments_without_final_newline(w):
    text = w.path(ALIGNMENTS).read_text(encoding="utf-8")
    w.path(ALIGNMENTS).write_text(text.rstrip("\n"), encoding="utf-8")


@breaks("F2")
def properties_id_differs(w):
    w.edit_feature(MAP, "park/datum-park", lambda f: f["properties"].update(id="park/other"))


@breaks("F2")
def unknown_kind(w):
    def rename(f):
        f["id"] = f["properties"]["id"] = "garden/datum-park"
    w.edit_feature(MAP, "park/datum-park", rename)


@breaks("F3")
def duplicate_map_id(w):
    w.add_feature(MAP, w.feature(MAP, "park/datum-park"))


@breaks("F4")
def feature_without_name(w):
    w.edit_feature(MAP, "park/datum-park", lambda f: f["properties"].pop("name"))


@breaks("F5")
def road_with_wrong_highway(w):
    w.edit_feature(MAP, "road/radius-road", lambda f: f["properties"].update(highway="motorway"))


@breaks("F5")
def rail_station_with_subway_tags(w):
    w.edit_record("world/transit/stations/bridgehead.toml", lambda r: r["tags"].update(station="subway"))


@breaks("F6")
def map_point_out_of_range(w):
    w.edit_feature(MAP, "place/gulf-of-origin", lambda f: f["geometry"].update(coordinates=[0.12, -0.04132]))


@breaks("F6")
def stop_with_six_decimals(w):
    w.edit_record("world/transit/stops/bus-0001.toml", lambda r: r.update(lon=0.022011))


@breaks("F7")
def polygon_clockwise(w):
    w.edit_feature(MAP, "park/datum-park", lambda f: f["geometry"]["coordinates"][0].reverse())


# ---------------------------------------------------------------- Records


@breaks("R1")
def template_field_not_required(w):
    p = w.path(".gitsheets/route-stops.toml")
    text = p.read_text(encoding="utf-8")
    assert "required = ['route', 'sequence', 'stop']" in text
    p.write_text(text.replace("required = ['route', 'sequence', 'stop']", "required = ['route', 'stop']"),
                 encoding="utf-8")


@breaks("R2")
def record_not_canonical(w):
    p = w.path("world/transit/stops/bus-0001.toml")
    p.write_text("# a comment\n" + p.read_text(encoding="utf-8"), encoding="utf-8")


@breaks("R3")
def record_fails_schema(w):
    w.edit_record("world/transit/lines/rail-r1.toml", lambda r: r.update(colour="red"))


@breaks("R4")
def record_at_wrong_path(w):
    w.path("world/transit/stops/bus-0001.toml").rename(w.path("world/transit/stops/bus-0999.toml"))


@breaks("R5")
def stray_file_under_sheet(w):
    w.path("world/transit/stops/notes.txt").write_text("not a record\n", encoding="utf-8")


# ---------------------------------------------------------------- Map


@breaks("M1")
def city_hall_moved(w):
    w.edit_feature(MAP, "poi/city-hall", lambda f: f["geometry"].update(coordinates=[0.00001, 0]))


@breaks("M2")
def island_without_coastline(w):
    w.remove_feature(MAP, "coastline/epsilon-isle")


@breaks("M3")
def district_missing(w):
    w.remove_feature(MAP, "district/origin")


@breaks("M3")
def districts_overlap(w):
    f = w.feature(MAP, "district/origin")
    f["id"] = f["properties"]["id"] = "district/origin-two"
    w.add_feature(MAP, f)


@breaks("M4")
def park_in_the_sea(w):
    def move(f):
        f["geometry"]["coordinates"] = [[[x, r5(y - 0.06)] for x, y in ring] for ring in f["geometry"]["coordinates"]]
    w.edit_feature(MAP, "park/datum-park", move)


@breaks("M4")
def causeway_without_its_tag(w):
    # A road across a lake that is not tagged as a causeway is a road off land.
    w.edit_feature(MAP, "road/maeves-crossing", lambda f: f["properties"].pop("embankment"))


@breaks("M4")
def causeway_out_to_sea(w):
    # Carried on past Shore Road, the causeway leaves the island and ends in the sea.
    w.edit_feature(MAP, "road/maeves-crossing", lambda f: f["geometry"]["coordinates"][1].__setitem__(0, 0.036))


@breaks("M4")
def causeway_on_dry_land(w):
    # A road tagged as a causeway that crosses no lake is a road mistagged.
    w.edit_feature(MAP, "road/wylie-way", lambda f: f["properties"].update(embankment="yes"))


@breaks("M5")
def bridge_on_dry_land(w):
    f = w.feature(MAP, "bridge/epsilon-bridge")
    f["id"] = f["properties"]["id"] = "bridge/dry-bridge"
    f["properties"]["name"] = "Dry Bridge"
    f["geometry"]["coordinates"] = [[0.001, 0.003], [0.002, 0.003]]
    w.add_feature(MAP, f)


@breaks("M5")
def bridge_carries_nothing(w):
    f = w.feature(MAP, "bridge/epsilon-bridge")
    f["id"] = f["properties"]["id"] = "bridge/second-bridge"
    f["properties"].update(name="Second Bridge", carries="line/rail-r9")
    w.add_feature(MAP, f)


@breaks("M6")
def building_on_a_road(w):
    x, y = w.feature(MAP, "road/radius-road")["geometry"]["coordinates"][0]
    d = 0.00005
    ring = [[r5(x - d), r5(y - d)], [r5(x + d), r5(y - d)], [r5(x + d), r5(y + d)], [r5(x - d), r5(y + d)],
            [r5(x - d), r5(y - d)]]
    w.add_feature(MAP, {"type": "Feature", "id": "building/on-the-road",
                        "properties": {"id": "building/on-the-road", "name": "On The Road", "building": "yes",
                                       "height": "10"},
                        "geometry": {"type": "Polygon", "coordinates": [ring]}})


@breaks("M7")
def part_of_no_building(w):
    f = w.feature(MAP, "building-part/city-hall-tower-finial")
    f["id"] = f["properties"]["id"] = "building-part/town-hall-finial"
    w.add_feature(MAP, f)
    w.remove_feature(MAP, "building-part/city-hall-tower-finial")


@breaks("M7")
def part_base_above_its_top(w):
    w.edit_feature(MAP, "building-part/city-hall-tower-finial", lambda f: f["properties"].update(min_height=160))


@breaks("M7")
def part_colour_not_hex(w):
    w.edit_feature(MAP, "building-part/city-hall-tower-dome",
                   lambda f: f["properties"].update({"building:colour": "green"}))


@breaks("M8")
def stacked_parts_share_height(w):
    w.edit_feature(MAP, "building-part/city-hall-tower-clock", lambda f: f["properties"].update(min_height=80))


STADIUM = "stadium/eastport-stadium"


@breaks("M9")
def stadium_without_capacity(w):
    w.edit_feature(MAP, STADIUM, lambda f: f["properties"].update(capacity=0))


@breaks("M9")
def stadium_without_its_pitch(w):
    w.remove_feature(MAP, "pitch/eastport-stadium")


@breaks("M10")
def gate_off_the_outline(w):
    w.edit_feature(MAP, "entrance/eastport-stadium-gate-a",
                   lambda f: f["geometry"].update(coordinates=[0.0222, -0.0002]))


@breaks("M11")
def nearest_station_too_far(w):
    w.edit_feature(MAP, STADIUM, lambda f: f["properties"].update(nearest_station="station/compass-row"))


UNIVERSITY = "university/northing-university"


@breaks("M9")
def university_without_enrolment(w):
    w.edit_feature(MAP, UNIVERSITY, lambda f: f["properties"].update({"demand:students": 0}))


@breaks("M9")
def university_with_beds_as_text(w):
    w.edit_feature(MAP, UNIVERSITY, lambda f: f["properties"].update({"demand:beds": "2500"}))


@breaks("M9")
def university_site_over_a_road(w):
    """The site's front edge pushed east across Meridian Avenue North."""
    def widen(f):
        f["geometry"]["coordinates"][0] = [[0.0003 if x == -0.0002 else x, y]
                                           for x, y in f["geometry"]["coordinates"][0]]
    w.edit_feature(MAP, UNIVERSITY, widen)


@breaks("M10")
def university_without_a_main_gate(w):
    for side in ("north", "south"):
        w.edit_feature(MAP, f"entrance/northing-university-gate-main-{side}",
                       lambda f: f["properties"].update(entrance="yes"))


@breaks("M11")
def university_faces_the_wrong_station(w):
    w.edit_feature(MAP, UNIVERSITY, lambda f: f["properties"].update(nearest_station="station/almanac"))


@breaks("M12")
def footway_along_a_street(w):
    """A footway laid along Meridian Avenue North's first stretch, on the street itself."""
    along = w.feature(MAP, "road/meridian-avenue-north")["geometry"]["coordinates"][:2]
    w.add_feature(MAP, {"type": "Feature", "id": "footway/northing-sidewalk",
                        "properties": {"id": "footway/northing-sidewalk", "name": "Northing Sidewalk",
                                       "highway": "footway"},
                        "geometry": {"type": "LineString", "coordinates": along}})


@breaks("M12")
def footway_through_a_building(w):
    w.edit_feature(MAP, "footway/northing-university-cross-walk",
                   lambda f: f["geometry"].update(coordinates=[[-0.00175, 0.02795], [-0.00175, 0.02905]]))


@breaks("M13")
def campus_walk_outside_the_campus(w):
    w.edit_feature(MAP, "footway/northing-university-front-walk",
                   lambda f: f["geometry"]["coordinates"].append([-0.0002, 0.0325]))


LOT = "parking/eastport-lot-a"


@breaks("M10")
def lot_entrance_off_the_road(w):
    w.edit_feature(MAP, "entrance/eastport-lot-a", lambda f: f["geometry"].update(coordinates=[0.0264, -0.0001]))


@breaks("M14")
def lot_without_capacity(w):
    w.edit_feature(MAP, LOT, lambda f: f["properties"].update(capacity=0))


@breaks("M14")
def lot_without_an_entrance(w):
    w.remove_feature(MAP, "entrance/eastport-lot-a")


@breaks("M14")
def lot_over_the_road(w):
    w.edit_feature(MAP, LOT, lambda f: f["geometry"].update(
        coordinates=[[[0.02525, 0.0001], [0.02525, -0.0029], [0.0276, -0.0029], [0.0276, 0.0001], [0.02525, 0.0001]]]))


GARAGE = "depot/waypoint-garage"
YARD = "depot/bearing-yard"


@breaks("M15")
def depot_without_capacity(w):
    w.edit_feature(MAP, YARD, lambda f: f["properties"].update(capacity=0))


@breaks("M15")
def bus_depot_tagged_as_a_yard(w):
    w.edit_feature(MAP, "depot/epsilon-outstation", lambda f: f["properties"].update(landuse="railway"))


@breaks("M15", also=("M16",))
def depot_on_a_road(w):
    """Waypoint Garage's front fence moved 20 m south, across Equator Street East. Its gates are then off its
    outline, which M16 reports too."""
    w.edit_feature(MAP, GARAGE, lambda f: f["geometry"].update(
        coordinates=[[[x, -0.00006 if y == 0.00012 else y] for x, y in ring] for ring in f["geometry"]["coordinates"]]))


@breaks("M16")
def garage_capacity_not_its_bays(w):
    w.edit_feature(MAP, GARAGE, lambda f: f["properties"].update(capacity=100))


@breaks("M16")
def gate_far_from_the_road(w):
    """The west gate moved to the garage's back fence, 150 m from any road."""
    w.edit_feature(MAP, "gate/waypoint-garage-west", lambda f: f["geometry"].update(coordinates=[0.0239, 0.00147]))


@breaks("M16")
def bus_wash_outside_a_garage(w):
    w.edit_feature(MAP, "building/bearing-yard-shop", lambda f: f["properties"].update(amenity="car_wash"))


@breaks("M16")
def apron_capacity_not_its_bays(w):
    w.edit_feature(MAP, "parking/waypoint-garage-apron", lambda f: f["properties"].update(capacity=90))


@breaks("M17")
def lead_short_of_its_line(w):
    """The lead's first point pulled 20 m off the Headway Line."""
    def move(f):
        c = f["geometry"]["coordinates"]
        c[0] = [r5(c[0][0] + 0.00011), r5(c[0][1] - 0.00014)]
    w.edit_feature(MAP, "track/bearing-yard-lead", move)


@breaks("M17")
def lead_joins_a_subway_line(w):
    w.edit_feature(MAP, "track/bearing-yard-lead", lambda f: f["properties"].update(joins="line/subway-c"))


@breaks("M17")
def yard_track_in_a_tunnel(w):
    """A storage track of Antipode Yard tagged as in a tunnel: only a subway lead runs underground to its portal."""
    w.edit_feature(MAP, "track/antipode-yard-3", lambda f: f["properties"].update(tunnel="yes", layer="-1"))


@breaks("M17")
def rail_lead_in_a_tunnel(w):
    w.edit_feature(MAP, "track/bearing-yard-lead", lambda f: f["properties"].update(tunnel="yes", layer="-1"))


@breaks("M17")
def tunnel_lead_without_its_layer(w):
    w.edit_feature(MAP, "track/antipode-yard-lead", lambda f: f["properties"].update(layer="1"))


@breaks("M17")
def layer_without_a_tunnel(w):
    w.edit_feature(MAP, "track/bearing-yard-6", lambda f: f["properties"].update(layer="-1"))


@breaks("M17")
def subway_lead_above_ground_under_the_street(w):
    """Antipode Yard's lead without its tunnel: it runs along Equator Street East and crosses Radius Road."""
    def surface(f):
        del f["properties"]["tunnel"], f["properties"]["layer"]
    w.edit_feature(MAP, "track/antipode-yard-lead", surface)


@breaks("M17")
def yard_track_outside_its_yard(w):
    w.edit_feature(MAP, "track/bearing-yard-1", lambda f: f["geometry"]["coordinates"].append([0.0205, 0.008]))


AIRPORT = "aerodrome/headway-airport"
RUNWAY = "runway/headway-airport-14-32"
TERMINAL = "building/headway-airport-terminal"


@breaks("M9")
def airport_code_not_three_capitals(w):
    w.edit_feature(MAP, AIRPORT, lambda f: f["properties"].update(iata="nil"))


@breaks("M9")
def airport_without_passengers(w):
    w.edit_feature(MAP, AIRPORT, lambda f: f["properties"].update({"demand:passengers_day": 0}))


@breaks("M9", also=("M19",))
def airport_terminal_tagged_as_something_else(w):
    """A building's aeroway may only be terminal, and the site then holds no terminal, so its gates stand on no
    terminal's outline (M19)."""
    w.edit_feature(MAP, TERMINAL, lambda f: f["properties"].update(aeroway="hangar"))


@breaks("M11", also=("N5",))
def airport_names_no_station_with_one_at_the_kerb(w):
    """A station landside of the kerb, 150 m from the main entrance: the airport must now name it. A station no
    line serves is also N5."""
    w.write_record("world/transit/stations/airport.toml", {
        "id": "airport", "name": "Airport", "mode": "rail", "lat": 0.04644, "lon": 0.04644,
        "tags": {"public_transport": "station", "railway": "station", "train": "yes"}})


@breaks("M11")
def airport_names_a_far_station(w):
    w.edit_feature(MAP, AIRPORT, lambda f: f["properties"].update(nearest_station="station/peak-hour"))


@breaks("M18")
def runway_numbers_not_its_heading(w):
    w.edit_feature(MAP, RUNWAY, lambda f: f["properties"].update(ref="09/27"))


@breaks("M18")
def runway_numbers_swapped(w):
    w.edit_feature(MAP, RUNWAY, lambda f: f["properties"].update(ref="32/14"))


@breaks("M18")
def runway_with_a_bend(w):
    def bend(f):
        (a, b) = f["geometry"]["coordinates"]
        f["geometry"]["coordinates"] = [a, [r5((a[0] + b[0]) / 2), r5((a[1] + b[1]) / 2)], b]
    w.edit_feature(MAP, RUNWAY, bend)


@breaks("M18")
def runway_over_a_lot(w):
    """A second runway laid across Lot A, outside the site."""
    w.add_feature(MAP, {"type": "Feature", "id": "runway/airport-lot-strip",
                        "properties": {"id": "runway/airport-lot-strip", "name": "Strip", "aeroway": "runway",
                                       "ref": "18/36", "surface": "grass", "width": 20},
                        "geometry": {"type": "LineString", "coordinates": [[0.0475, 0.0462], [0.0475, 0.0446]]}})


@breaks("M19")
def taxiway_without_width(w):
    w.edit_feature(MAP, "taxiway/headway-airport-a3", lambda f: f["properties"].update(width=0))


@breaks("M19")
def taxiway_that_leads_nowhere(w):
    """Taxiway A3 cut short, so it touches neither the runway nor taxiway A."""
    def cut(f):
        (a, b) = f["geometry"]["coordinates"]
        f["geometry"]["coordinates"] = [[r5(a[0] + (b[0] - a[0]) * 0.3), r5(a[1] + (b[1] - a[1]) * 0.3)],
                                        [r5(a[0] + (b[0] - a[0]) * 0.7), r5(a[1] + (b[1] - a[1]) * 0.7)]]
    w.edit_feature(MAP, "taxiway/headway-airport-a3", cut)


@breaks("M19")
def two_gates_with_one_ref(w):
    w.edit_feature(MAP, "boarding-gate/headway-airport-c7", lambda f: f["properties"].update(ref="C6"))


@breaks("M19")
def gate_off_the_terminal(w):
    """Gate A7 moved 20 m out onto the apron, off the end of its jet bridge."""
    def move(f):
        x, y = f["geometry"]["coordinates"]
        f["geometry"]["coordinates"] = [r5(x - 0.00009), r5(y - 0.00009)]
    w.edit_feature(MAP, "boarding-gate/headway-airport-a7", move)


@breaks("M20")
def district_label_out_at_sea(w):
    w.edit_feature(MAP, "district/airport", lambda f: f["properties"].update(label_point=[0.06, 0.06]))


@breaks("M20")
def sea_label_on_land(w):
    w.edit_feature(MAP, "place/gulf-of-origin", lambda f: f["geometry"].update(coordinates=[0.03, 0.03]))



DEPOTS = "world/transit/depots"


def depot_record(slug):
    return f"{DEPOTS}/{slug}.toml"


@breaks("M21")
def depot_without_a_record(w):
    """Epsilon Outstation's record removed: the depot has none, and route 8 is served by no depot."""
    w.remove(depot_record("epsilon-outstation"))


@breaks("M21")
def record_without_a_depot(w):
    w.write_record(depot_record("nowhere-garage"), {"first_unit": 9001, "id": "nowhere-garage", "report_s": 900,
                                                    "serves": ["bus-8"], "sign_off_s": 600})


@breaks("M21")
def route_served_by_no_depot(w):
    w.edit_record(depot_record("waypoint-garage"), lambda r: r["serves"].remove("bus-11"))


@breaks("M21")
def bus_depot_that_changes_ends(w):
    w.edit_record(depot_record("waypoint-garage"), lambda r: r.update(reverse_s=300))


@breaks("M21")
def yard_serves_a_line_of_another_mode(w):
    w.edit_record(depot_record("bearing-yard"), lambda r: r["serves"].append("subway-c"))


@breaks("M21")
def garage_serves_a_route_it_cannot_reach(w):
    """Waypoint Garage also given route 8, on Epsilon Isle, which no road joins to the main island: route 8 has two
    depots, and the garage's gates are on another road network."""
    w.edit_record(depot_record("waypoint-garage"), lambda r: r["serves"].append("bus-8"))


@breaks("M21")
def rail_lines_no_longer_meet(w):
    """The Epsilon Line made to start 2.2 m south of Origin Terminal's point, still within reach of its platform: it
    no longer shares a point with the Headway Line, so Bearing Yard's lead, which joins the Headway Line, cannot
    reach it."""
    w.edit_feature(ALIGNMENTS, "line/rail-r2", lambda f: f["geometry"]["coordinates"].__setitem__(0, [0.00719, -0.00164]))


@breaks("M22")
def yard_too_small_for_its_fleet(w):
    """Bearing Yard's peak is 8 trains, a fleet of 10: room for 9 does not hold it."""
    w.edit_feature(MAP, "depot/bearing-yard", lambda f: f["properties"].update(capacity=9))


@breaks("M22")
def two_depots_share_unit_numbers(w):
    """Epsilon Outstation numbered from 1050, inside Waypoint Garage's bus/1001 to bus/1071."""
    w.edit_record(depot_record("epsilon-outstation"), lambda r: r.update(first_unit=1050))


@breaks("M23")
def operators_report_before_the_last_sign_off(w):
    """Waypoint Garage's operators report 3 h 30 min before the pull-out: the first report of a day falls before
    the last sign-off of the day before, so a unit could be on two blocks at once."""
    w.edit_record(depot_record("waypoint-garage"), lambda r: r.update(report_s=12600))


@breaks("M23")
def sign_off_runs_into_the_next_day(w):
    w.edit_record(depot_record("bearing-yard"), lambda r: r.update(sign_off_s=20000))


# Antipode Yard's tightest pair is weekday to weekday: 12,510 s between its last sign-off and its next first report
# before deadheads, 11,012 s after its longest pull-in and pull-out of 749 s each.
ANTIPODE_MARGIN_S = 11012


@breaks("M23")
def yard_sign_off_leaves_no_time_for_its_deadheads(w):
    """Antipode Yard's operators sign off 3 h 3 min after the pull-in: the sign-off would fit with deadheads of 0,
    but not with its trains' 749 s pull-in from Northing and 749 s pull-out to it."""
    w.edit_record(depot_record("antipode-yard"), lambda r: r.update(sign_off_s=r["sign_off_s"] + ANTIPODE_MARGIN_S))


def test_m23_holds_without_the_yards_deadheads(w, monkeypatch):
    """The same world passes M23 when the yards' deadheads count as 0, so the break above fires by them."""
    yard_sign_off_leaves_no_time_for_its_deadheads(w)
    monkeypatch.setattr(validate.tracks, "build", lambda world: validate.tracks.Tracks({}))
    assert not [p for p in w.problems() if p.code == "M23"]


def test_m23_tightest_yard_margin(w):
    """One second less than the margin passes: the tightest margin with deadheads is exactly 11,012 s."""
    w.edit_record(depot_record("antipode-yard"), lambda r: r.update(sign_off_s=r["sign_off_s"] + ANTIPODE_MARGIN_S - 1))
    assert not [p for p in w.problems() if p.code == "M23"]


@breaks("M23")
def the_longest_deadheads_close_the_gap(w):
    """Waypoint Garage's operators report 10,161 s before the pull-out: 1,000 s to spare with no deadheads, but its
    longest pull-out and pull-in, 1,152 s each to and from Headway Heights Station, use it up."""
    w.edit_record(depot_record("waypoint-garage"), lambda r: r.update(report_s=900 + 11161 - 1000))


# ---------------------------------------------------------------- Network


@breaks("N1")
def station_over_water(w):
    """A new rail station on the bridge, halfway across the water, in its place in the line."""
    rows = w.records("world/transit/line-stations/rail-r2")
    stations = {r["station"]: w.record(f"world/transit/stations/{r['station']}.toml") for _, r in rows}
    line = LineString(w.feature(ALIGNMENTS, "line/rail-r2")["geometry"]["coordinates"])
    land = unary_union([Polygon(w.feature(MAP, f"island/{i}")["geometry"]["coordinates"][0])
                        for i in ("null-island", "epsilon-isle")])
    mid = line.difference(land).interpolate(0.5, normalized=True)
    lon, lat = r5(mid.x), r5(mid.y)
    at = line.project(Point(lon, lat))
    after = next(r for _, r in rows
                 if line.project(Point(stations[r["station"]]["lon"], stations[r["station"]]["lat"])) > at)
    w.write_record("world/transit/stations/sound-view.toml",
                   {"id": "sound-view", "name": "Sound View", "mode": "rail", "lat": lat, "lon": lon,
                    "tags": {"railway": "station", "public_transport": "station", "train": "yes"}})
    w.write_record(f"world/transit/line-stations/rail-r2/{after['sequence'] - 5:03d}.toml",
                   {"line": "rail-r2", "sequence": after["sequence"] - 5, "station": "sound-view"})


@breaks("N2", also=("T3",))      # a bus alignment in the sea is off the streets too
def alignment_spike_into_the_sea(w):
    def spike(f):
        c = f["geometry"]["coordinates"]
        i = max(range(1, len(c) - 1), key=lambda k: c[k][0] ** 2 + c[k][1] ** 2)
        out = [r5(c[i][0] * 1.3), r5(c[i][1] * 1.3)]
        f["geometry"]["coordinates"] = c[:i + 1] + [out, c[i]] + c[i + 1:]
    w.edit_feature(ALIGNMENTS, "route/bus-2", spike)


@breaks("N3")
def stop_list_names_missing_line(w):
    w.write_record("world/transit/line-stations/subway-x/010.toml",
                   {"line": "subway-x", "sequence": 10, "station": "city-hall"})


@breaks("N4")
def stops_out_of_order(w):
    a, b = "world/transit/line-stations/subway-c/020.toml", "world/transit/line-stations/subway-c/030.toml"
    ra, rb = w.record(a), w.record(b)
    ra["station"], rb["station"] = rb["station"], ra["station"]
    w.write_record(a, ra)
    w.write_record(b, rb)


@breaks("N5")
def station_not_served(w):
    rows = w.records("world/transit/line-stations/subway-c")
    rel, _ = rows[1]
    w.remove(rel)


@breaks("N6")
def line_id_does_not_match_ref(w):
    w.edit_record("world/transit/lines/rail-r2.toml", lambda r: r.update(ref="R3"))


@breaks("N7")
def route_ref_wrong(w):
    w.edit_record("world/transit/stops/bus-0001.toml", lambda r: r["tags"].update(route_ref="1;4"))


@breaks("N8")
def duplicate_station_name(w):
    w.edit_record("world/transit/stations/longitude.toml", lambda r: r.update(name="Easting"))


@breaks("N8")
def interchange_too_far(w):
    w.edit_record("world/transit/stations/peak-hour.toml", lambda r: r.update(name="Longitude"))


@breaks("N9")
def duplicate_stop_name(w):
    name = w.record("world/transit/stops/bus-0001.toml")["name"]
    w.edit_record("world/transit/stops/bus-0002.toml", lambda r: r.update(name=name))


@breaks("N10")
def route_without_alignment(w):
    w.remove_feature(ALIGNMENTS, "route/bus-6")


@breaks("N11")
def run_time_on_last_stop(w):
    rel, _ = w.records("world/transit/route-stops/bus-2")[-1]
    w.edit_record(rel, lambda r: r.update(run_time_s=60))


# ---------------------------------------------------------------- Streets


@breaks("T1")
def two_roads_share_a_stretch(w):
    # A second feature on the middle of North 3rd Street, the overlap the 4th Street ring had.
    w.add_feature(MAP, {"type": "Feature", "id": "road/north-3rd-street-east", "properties": {
        "highway": "secondary", "id": "road/north-3rd-street-east", "name": "North 3rd Street"},
        "geometry": {"type": "LineString", "coordinates": [[0, 0.00539], [0.00359, 0.00539]]}})


@breaks("T1")
def a_ring_feature_back(w):
    w.add_feature(MAP, {"type": "Feature", "id": "road/west-4th-avenue", "properties": {
        "highway": "secondary", "id": "road/west-4th-avenue", "name": "West 4th Avenue"},
        "geometry": {"type": "LineString", "coordinates": [[-0.00719, -0.00719], [-0.00719, 0.00054], [-0.00719, 0.00719]]}})


@breaks("T2")
def road_slug_with_a_double_hyphen(w):
    def rename(f):
        f["id"] = f["properties"]["id"] = "road/epsilon--loop-road"
    w.edit_feature(MAP, "road/epsilon-loop-road", rename)


@breaks("T2")
def road_slug_of_digits(w):
    def rename(f):
        f["id"] = f["properties"]["id"] = "road/2"
    w.edit_feature(MAP, "road/epsilon-loop-road", rename)


@breaks("T3")
def bus_alignment_jogs_off_the_street(w):
    # Route 7 steps 6 m north of North 4th Street for 11 m, between two stops.
    def jog(f):
        c = f["geometry"]["coordinates"]
        i = c.index([0.00054, 0.00719])
        f["geometry"]["coordinates"] = c[:i + 1] + [[-0.003, 0.00719], [-0.003, 0.00724], [-0.0031, 0.00724],
                                                      [-0.0031, 0.00719]] + c[i + 1:]
    w.edit_feature(ALIGNMENTS, "route/bus-7", jog)


@breaks("T4", also=("N4",))
def bus_stop_off_its_street(w):
    # West Equator Station 7 m west of West 4th Avenue: off the street, and so off its alignment.
    w.edit_record("world/transit/stops/bus-0086.toml", lambda r: r.update(lon=r5(r["lon"] - 0.00006)))


SPEEDS = "world/traffic/street-speeds"
SIGNALS = "world/traffic/signals"


def speed(w, rid, **place):
    w.write_record(f"{SPEEDS}/{rid}.toml", {"id": rid, "name": "A test speed", "speed_kmh": 15, **place})


def signal(w, rid, **fields):
    w.write_record(f"{SIGNALS}/{rid}.toml", {"id": rid, "name": "A test signal", "frequency": 0.4, **fields})


@breaks("T5")
def no_speed_for_residential_streets(w):
    w.remove(f"{SPEEDS}/residential.toml")


@breaks("T5")
def no_speed_for_secondary_streets_at_night(w):
    w.edit_record(f"{SPEEDS}/secondary.toml", lambda r: r.update(periods=["early", "am-peak", "midday", "pm-peak",
                                                                          "evening"]))


@breaks("T5")
def two_class_speeds_for_secondary_streets(w):
    speed(w, "secondary-peak", **{"class": "secondary", "periods": ["pm-peak"]})


@breaks("T5")
def two_street_speeds_for_one_street(w):
    speed(w, "west-4th-a", streets=["grid-x-4"], services=["weekday"])
    speed(w, "west-4th-b", streets=["grid-x-4"], periods=["pm-peak"])


@breaks("T5")
def two_signals_for_one_class_of_corner(w):
    signal(w, "crossings-a", low_s=10, high_s=40, **{"class": ["residential", "secondary"]})
    signal(w, "crossings-b", low_s=15, high_s=45, **{"class": ["secondary", "residential"]})


@breaks("T6")
def speed_on_a_street_that_does_not_exist(w):
    speed(w, "nowhere", streets=["grid-x-99"])


@breaks("T6")
def speed_in_a_period_that_does_not_exist(w):
    speed(w, "west-4th-rush", streets=["grid-x-4"], periods=["rush"])


@breaks("T6")
def signal_names_a_corner_twice(w):
    signal(w, "twice", low_s=10, high_s=40, intersections=["grid-x+3--grid-y+4", "grid-x+3--grid-y+4"])


@breaks("T6")
def slowdown_on_a_segment_that_does_not_exist(w):
    w.write_record("world/disruptions/slowdowns/nowhere.toml", {
        "added": "2026-12-13", "high_kmh": 14, "id": "nowhere", "low_kmh": 11, "name": "Nowhere",
        "profiles": [], "segments": ["grid-x-4/grid-y-13/grid-y-12"]})   # the grid stops at the 11th streets


@breaks("T6")
def wait_in_a_district_that_does_not_exist(w):
    w.write_record("world/disruptions/waits/atlantis.toml", {
        "added": "2026-12-13", "areas": ["atlantis"], "frequency": 0.5, "high_s": 40, "id": "atlantis",
        "low_s": 10, "name": "Atlantis", "profiles": []})


@breaks("T7")
def speed_with_two_place_fields(w):
    speed(w, "two-places", streets=["grid-x-4"], segments=["grid-y+4/grid-x+3/grid-x+4"])


@breaks("T7")
def signal_drawn_and_cycled(w):
    signal(w, "both", low_s=10, high_s=40, cycle_s=60, intersections=["grid-x+3--grid-y+4"])


@breaks("T7")
def signal_with_no_wait(w):
    signal(w, "neither", intersections=["grid-x+3--grid-y+4"])


@breaks("T7")
def signal_low_above_high(w):
    signal(w, "upside-down", low_s=40, high_s=10, intersections=["grid-x+3--grid-y+4"])


@breaks("T7")
def signal_offset_past_its_cycle(w):
    signal(w, "late-offset", frequency=0.5, cycle_s=60, offset_s=60, intersections=["grid-x+3--grid-y+4"])


@breaks("T7")
def signal_red_not_whole_seconds(w):
    signal(w, "fractional-red", frequency=0.33, cycle_s=10, intersections=["grid-x+3--grid-y+4"])


@breaks("T8")
def a_road_joined_to_no_other(w):
    """A short lane on open land in Southing, between Radius Road and Shore Road, that meets no road."""
    w.add_feature(MAP, {"type": "Feature", "id": "road/lone-lane", "properties": {
        "highway": "residential", "id": "road/lone-lane", "name": "Lone Lane"},
        "geometry": {"type": "LineString", "coordinates": [[0.008, -0.0235], [0.0095, -0.0235]]}})


@breaks("T8", also={"M21"})
def downtown_cut_off_again(w):
    """The five roads out of downtown taken back to Radius Road and the grid taken back to its old square, with the two
    level crossings of its band: the grid is a network of its own again (and M21: Waypoint Garage no longer reaches
    the downtown routes' terminals)."""
    grid = _script("grid")
    w.write_features(MAP, [f for f in grid.without(w.features(MAP)) if f["id"] not in (
        "level-crossing/rail-r2-grid-x-7", "level-crossing/rail-r2-grid-x-8")])
    ends = {"equator-street-east": [0.02201, 0], "equator-street-west": [-0.02201, 0],
            "meridian-avenue-north": [0, 0.02201], "meridian-avenue-south": [0, -0.02201],
            "northeast-boulevard": [0.01556, 0.01556]}
    for slug, ring in ends.items():
        w.edit_feature(MAP, f"road/{slug}", lambda f, ring=ring: f["geometry"].update(
            coordinates=f["geometry"]["coordinates"][f["geometry"]["coordinates"].index(ring):]))


@breaks("T9")
def a_level_crossing_left_out(w):
    """West 7th Avenue still crosses the Epsilon Line at grade, with no level crossing mapped there."""
    w.remove_feature(MAP, "level-crossing/rail-r2-grid-x-7")


@breaks("T9")
def a_level_crossing_where_no_road_crosses_a_line(w):
    """A level crossing in the middle of a block, on no road and no line."""
    w.add_feature(MAP, {"type": "Feature", "id": "level-crossing/nowhere", "properties": {
        "id": "level-crossing/nowhere", "name": "Nowhere level crossing", "railway": "level_crossing"},
        "geometry": {"type": "Point", "coordinates": [-0.0027, 0.0027]}})


@breaks("T10")
def a_stub_shorter_than_60_m(w):
    """A 30 m lane north off Continuous GTFS Way, mid-block: a dead end shorter than the stub rule allows."""
    w.add_feature(MAP, {"type": "Feature", "id": "road/stub-lane", "properties": {
        "highway": "residential", "id": "road/stub-lane", "name": "Stub Lane"},
        "geometry": {"type": "LineString", "coordinates": [[-0.0027, 0.0018], [-0.0027, 0.00207]]}})


# ---------------------------------------------------------------- Service


@breaks("S1")
def override_for_missing_route(w):
    w.edit_record("world/service/headways/weekday/am-peak.toml", lambda r: r["overrides"].update({"bus-99": 5}))


@breaks("S2")
def rail_never_runs(w):
    for rel, r in w.records("world/service/headways"):
        r.pop("rail", None)
        w.write_record(rel, r)


@breaks("S3")
def periods_overlap(w):
    w.edit_record("world/service/periods/night.toml", lambda r: r.update(start="21:00:00"))


@breaks("S4")
def sunday_not_served(w):
    w.edit_record("world/service/services/weekend.toml", lambda r: r.update(sunday=False))


@breaks("S5")
def bus_route_type_wrong(w):
    w.edit_record("world/service/modes/bus.toml", lambda r: r.update(route_type=2))


# ---------------------------------------------------------------- Disruptions

SLOW = "world/disruptions/delays/r1-slow-zone.toml"


@breaks("D1")
def record_named_like_a_profile(w):
    w.write_record("world/disruptions/alerts/baseline.toml", {
        "attach": "bus-7-west-congestion", "cause": "OTHER_CAUSE", "description": "d", "effect": "OTHER_EFFECT",
        "header": "h", "id": "baseline"})


@breaks("D2")
def start_not_a_date(w):
    w.edit_record(SLOW, lambda r: r.update(start="2026-12-32"))


@breaks("D3")
def start_before_added(w):
    w.edit_record(SLOW, lambda r: r.update(start="2026-12-12"))


@breaks("D4")
def record_joins_baseline(w):
    w.edit_record(SLOW, lambda r: r.update(profiles=["baseline", "realistic"]))


@breaks("D5")
def unknown_service(w):
    w.edit_record(SLOW, lambda r: r.update(services=["holiday"]))


@breaks("D6")
def between_one_stop(w):
    w.edit_record(SLOW, lambda r: r.update(between=["transfer-hill", "transfer-hill"]))


@breaks("D7")
def low_above_high(w):
    w.edit_record(SLOW, lambda r: r.update(low_s=130))


@breaks("D8")
def alert_without_record_or_window(w):
    w.edit_record("world/disruptions/alerts/r1-slow-zone-alert.toml", lambda r: r.pop("attach"))


DETOUR = "world/disruptions/detours/bus-7-east-4th-closure.toml"


@breaks("D9")
def detour_loop_in_direction_1(w):
    w.edit_record(DETOUR, lambda r: r.update(direction=1))


@breaks("D10")
def detour_path_with_six_decimals(w):
    w.edit_record(DETOUR, lambda r: r["path"].__setitem__(3, [0.01078, 0.003591]))


@breaks("D11", also=("D16",))    # a path 10 m from every road is not on one
def detour_path_across_the_blocks(w):
    w.edit_record(DETOUR, lambda r: r.update(path=[[0.00719, -0.00719], [0.01078, 0], [0.00719, 0.00719]]))


@breaks("D12")
def detour_replacement_on_its_own_route(w):
    w.edit_record(DETOUR, lambda r: r.update(direction=0, replacements=[{"stop": "bus-0084", "travel_s": 60}]))


@breaks("D13")
def two_detours_at_once(w):
    r = w.record(DETOUR)
    r.update(id="bus-7-second-detour")
    w.write_record("world/disruptions/detours/bus-7-second-detour.toml", r)
    a = w.record("world/disruptions/alerts/bus-7-east-4th-closure-alert.toml")
    a.update(id="bus-7-second-detour-alert", attach="bus-7-second-detour")
    w.write_record("world/disruptions/alerts/bus-7-second-detour-alert.toml", a)


TEMP_DETOUR = "world/disruptions/detours/bus-7-west-4th-closure.toml"


@breaks("D14")
def temporary_stop_off_the_path(w):
    w.edit_record(TEMP_DETOUR, lambda r: r["replacements"][0].update(lon=-0.00928))     # 33 m west of West 5th


@breaks("D16")
def detour_path_beside_the_street(w):
    # East 6th Avenue, 6 m east of it: within D11's 10 m, but not on the street.
    def move(r):
        r["path"][2] = [0.01083, -0.00359]
        r["path"][3] = [0.01083, 0.00359]
    w.edit_record("world/disruptions/detours/bus-7-east-4th-closure.toml", move)


@breaks("D15")
def temporary_stop_not_in_the_alert(w):
    w.edit_record("world/disruptions/alerts/bus-7-west-4th-closure-alert.toml",
                  lambda r: r.update(description="Route 7 buses run along West 5th Avenue."))


def slowdown(w, rid, **fields):
    w.write_record(f"world/disruptions/slowdowns/{rid}.toml", {
        "added": "2026-12-13", "high_kmh": 14, "id": rid, "low_kmh": 11, "name": "A test slowdown",
        "profiles": ["realistic"], **fields})


def wait(w, rid, **fields):
    w.write_record(f"world/disruptions/waits/{rid}.toml", {
        "added": "2026-12-13", "frequency": 0.8, "high_s": 75, "id": rid, "low_s": 30, "name": "A test wait",
        "profiles": ["realistic"], **fields})


@breaks("D17")
def slowdown_with_two_place_fields(w):
    slowdown(w, "two-places", streets=["grid-x-4"], areas=["origin"])


@breaks("D17")
def slowdown_low_above_high(w):
    slowdown(w, "upside-down", streets=["grid-x-4"], low_kmh=20)


@breaks("D17")
def wait_low_above_high(w):
    wait(w, "upside-down", intersections=["grid-x-4--grid-y+1"], low_s=80)


@breaks("D17")
def wait_with_no_place(w):
    wait(w, "nowhere")


@breaks("D18")
def slowdown_where_no_bus_runs(w):
    slowdown(w, "empty-street", segments=["grid-x+0/grid-y+0/grid-y+1"])


@breaks("D18")
def wait_where_a_trip_only_starts(w):
    # Route 7 starts and ends at this corner and no path crosses it mid-trip: no bus is ever held there.
    wait(w, "terminal-corner", intersections=["grid-x+4--grid-y+4"])


CASES = [(code, fn) for code, fns in BREAKS.items() for fn in fns]


@pytest.mark.parametrize("code,brk", CASES, ids=[f"{c}-{fn.__name__}" for c, fn in CASES])
def test_rule_fires_alone(w, code, brk):
    brk(w)
    problems = w.problems()
    assert {p.code for p in problems} == {code} | ALSO[brk], "\n".join(map(str, problems))


def test_every_rule_has_a_break():
    assert set(BREAKS) == set(validate.RULES)
    assert len(validate.RULES) == 79
