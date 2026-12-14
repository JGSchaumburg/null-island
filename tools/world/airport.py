#!/usr/bin/env python3
"""Write the airport into the base map: new land off Headway Heights, its runway, taxiways, apron, terminal and gates.

    python tools/world/airport.py           # rewrites world/map.geojson in canonical form
    python tools/world/airport.py --check   # exits 1 if the committed features differ
    python tools/world/airport.py --facts   # prints the airport's numbers

Grace Hopper International Airport (specs/world/base-map.md#airports) stands on land reclaimed off the
Headway Heights shore in the north-east, beyond the end of the R1 Headway Line. No 2,800 m runway fits on
the island itself, so the script grows Null Island: it replaces one stretch of the north-east shore with
the shore of a new platform, and the new land becomes the Airport district. The rest of the coastline,
and every other district, keep their bytes.

Everything is laid out in one local frame. u runs along the runway towards its south-east end (runway 32's
threshold is there, at heading 315), v runs across it towards the land, and the runway's middle is (0, 0).
The runway lies at 135 degrees, exactly diagonal to the grid of coordinates, so a whole unit of u or v,
about 1.574 m, is a whole step of 0.00001 degree in both longitude and latitude: every corner of the
layout falls on a 5-decimal coordinate, and parts that share an edge share it exactly.

Landside, in order of v: the runway, the parallel taxiway, the apron with two piers and their gates, the
terminal hall with a wave roof and the control tower at its north-west end, the kerb road (Nanosecond
Way), and the parking. Airport Way runs from the kerb to the corner of Shore Road and Northeast Boulevard
in Headway Heights, continuing the boulevard. The corridor between the kerb and Headway Heights station,
at u = 0, is kept clear for the rail link (plans/airport-rail-link.md).

Features whose slug is SLUG or begins with it and a hyphen belong to the airport site (rule M13). The
lots, the roads and the district have their own slugs, listed in OTHER_IDS and LOT_SLUG, and a re-run
replaces exactly those features, the island and its coastline.
"""
import argparse
import json
import math
import sys
from pathlib import Path

from shapely.geometry import MultiPoint, Polygon

from null_island import geojson, world

ROOT = Path(__file__).resolve().parents[2]

# Rename the airport here, or change its code, then run this script. Ids do not change.
NAME = "Grace Hopper International Airport"
IATA = "NIL"                       # made up, IATA style (specs/world/base-map.md#airports)

SLUG = "headway-airport"           # the site and everything inside it
LOT_SLUG = "airport-lot"           # the lots lie outside the site, so their slug does not begin with SLUG
DISTRICT = "district/airport"
ROADS = {"road/airport-way": ("Airport Way", "primary"), "road/nanosecond-way": ("Nanosecond Way", "secondary")}
ISLAND = "island/null-island"
COASTLINE = "coastline/null-island"
OTHER_IDS = {DISTRICT, *ROADS}

# Demand: about 4 million passengers a year, about 11,000 a day, at 16 gates.
PASSENGERS_YEAR = 4_000_000
PASSENGERS_DAY = 11_000

# The frame. ORIGIN is the runway's middle, on the 5-decimal grid. A unit is 0.00001 degree of longitude and
# of latitude at once, along a diagonal: UNIT_M metres by the distance rule (specs/world/format.md).
M_PER_DEG = 111_320
UNIT_M = 0.00001 * M_PER_DEG * math.sqrt(2)
ORIGIN = (5152, 5152)              # in units of 0.00001 degree: lon 0.05152, lat 0.05152
BEARING = 135                      # the runway's heading from its north-west end, degrees true

RUNWAY_M = 2800
RUNWAY_WIDTH_M = 45
RUNWAY_REF = "14/32"
TAXIWAY_V = 180                    # the parallel taxiway's centreline
TAXIWAY_WIDTH_M = 23
LINKS = {"A1": -1400, "A2": -700, "A3": 0, "A4": 700, "A5": 1400}   # runway to parallel taxiway, by u
APRON = (-700, 700, 190, 560)      # u0, u1, v0, v1 in metres: it meets the parallel taxiway
HALL = (-330, 330, 560, 660)
ROOF_OVERHANG = 8
ROOF_STRIPS = 22
PIERS = {"a0": ("Pier A-0", "A", -230), "cobol": ("Pier COBOL", "C", 230)}   # slug: name, gate letter, centre u
PIER_WIDTH, PIER_END = 30, 300     # a pier runs from PIER_END to the hall
GATES_V = (495, 440, 385, 330)     # each pier's gates, from the hall outward, a pair at each
BRIDGE_LENGTH, BRIDGE_WIDTH = 18, 4
TOWER = (-344, 603, 14)            # the tower's centre (u, v) and half its base. 78 m tall: City Hall stays twice
                                   # the height of anything else (tests/test_city_hall.py)
KERB_V = 690                       # Nanosecond Way, along the terminal's landside face
ROAD_U = 85                        # Airport Way
SITE = (-1500, 1500, -160, 676)    # the airport site: the airfield and the terminal, short of the kerb
PAD_HALF = 1650                    # the new land runs this far along u either side of the middle
LOTS = {"a": ("Lot A", (105, 345, 705, 870), (ROAD_U, 790)),    # short stay, east of Airport Way
        "b": ("Lot B", (-500, -60, 705, 1000), (-200, KERB_V))}  # long stay, west of the rail corridor
M2_PER_SPACE = 30                  # as the stadium's lots (specs/world/base-map.md#parking)

# The north-east shore as it was before the land was reclaimed, from the first to the last vertex of the island's
# ring that the new shore keeps. The new land is the convex hull of this shore and the platform.
ORIGINAL_SHORE = [
    [0.05273, 0.03039], [0.05234, 0.0317], [0.05189, 0.033], [0.05138, 0.03427], [0.05081, 0.03552],
    [0.05018, 0.03674], [0.0495, 0.03793], [0.04875, 0.03908], [0.04795, 0.0402], [0.0471, 0.04127],
    [0.04619, 0.0423], [0.04523, 0.04329], [0.04422, 0.04422], [0.04317, 0.0451], [0.04207, 0.04593],
    [0.04093, 0.0467], [0.03976, 0.04741], [0.03855, 0.04807], [0.03732, 0.04866], [0.03606, 0.04919],
    [0.03477, 0.04966], [0.03347, 0.05008], [0.03215, 0.05043], [0.03082, 0.05072], [0.02948, 0.05095],
]
JUNCTION = [0.04186, 0.04078]      # Shore Road at Northeast Boulevard, where Airport Way begins

ASPHALT, GLASS, ROOF, PIER_COLOUR, BRIDGE = "#4a4c4f", "#8fb2c6", "#f3efe4", "#cdd6dc", "#666c72"
TOWER_COLOUR, CAB, CAP = "#d8d4cb", "#2c4757", "#f4f4f0"


def units(m):
    """Metres along u or v to whole units."""
    return round(m / UNIT_M)


def ll(u, v):
    """The [lon, lat] of a point in metres in the frame, snapped to whole units."""
    a, b = units(u), units(v)
    return [round((ORIGIN[0] + a - b) / 100000, 5), round((ORIGIN[1] - a - b) / 100000, 5)]


def uv(lon, lat):
    """A [lon, lat] back to metres in the frame."""
    x, y = lon * 100000 - ORIGIN[0], lat * 100000 - ORIGIN[1]
    return ((x - y) / 2 * UNIT_M, -(x + y) / 2 * UNIT_M)


def _ring(points):
    """A closed counterclockwise ring from [lon, lat] points, without repeats."""
    out = []
    for p in points:
        p = [round(p[0], 5), round(p[1], 5)]
        if not out or out[-1] != p:
            out.append(p)
    if out[0] == out[-1]:
        out.pop()
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(out, out[1:] + out[:1]))
    if area < 0:
        out.reverse()
    return out + [out[0]]


def rect(u0, u1, v0, v1):
    return _ring([ll(u0, v0), ll(u1, v0), ll(u1, v1), ll(u0, v1)])


def octagon(cu, cv, r):
    return _ring([ll(cu + r * math.cos(math.radians(22.5 + 45 * i)), cv + r * math.sin(math.radians(22.5 + 45 * i)))
                  for i in range(8)])


def _feature(ident, props, gtype, coordinates):
    return {"type": "Feature", "id": ident, "properties": {"id": ident, **props},
            "geometry": {"type": gtype, "coordinates": coordinates}}


# ---------------------------------------------------------------- the airfield


def airfield():
    h = RUNWAY_M / 2
    out = [_feature(f"runway/{SLUG}-14-32", {"name": f"{NAME} runway {RUNWAY_REF}", "aeroway": "runway",
                                             "ref": RUNWAY_REF, "surface": "asphalt", "width": RUNWAY_WIDTH_M},
                    "LineString", [ll(-h, 0), ll(h, 0)])]
    out.append(_feature(f"taxiway/{SLUG}-a", {"name": f"{NAME} taxiway A", "aeroway": "taxiway", "ref": "A",
                                              "surface": "asphalt", "width": TAXIWAY_WIDTH_M},
                        "LineString", [ll(-h, TAXIWAY_V), ll(h, TAXIWAY_V)]))
    for ref, u in LINKS.items():
        out.append(_feature(f"taxiway/{SLUG}-{ref.lower()}", {"name": f"{NAME} taxiway {ref}", "aeroway": "taxiway",
                                                              "ref": ref, "surface": "asphalt",
                                                              "width": TAXIWAY_WIDTH_M},
                            "LineString", [ll(u, 0), ll(u, TAXIWAY_V)]))
    out.append(_feature(f"apron/{SLUG}", {"name": f"{NAME} apron", "aeroway": "apron", "surface": "concrete"},
                        "Polygon", [rect(*APRON)]))
    return out


# ---------------------------------------------------------------- the terminal


def terminal_parts():
    """(part slug, part name, ring, min_height, height, colour) for every part of the terminal."""
    u0, u1, v0, v1 = HALL
    out = [("hall", "hall", rect(u0, u1, v0, v1), 0, 16, GLASS)]
    # The wave roof: strips across the hall, rising and falling one and a half times along its length.
    w = (u1 - u0) / ROOF_STRIPS
    for i in range(ROOF_STRIPS):
        top = 20 + 22 * (1 - math.cos(2 * math.pi * 1.5 * (i + 0.5) / ROOF_STRIPS)) / 2
        out.append((f"roof-{i:02d}", f"roof {i + 1}", rect(u0 + i * w, u0 + (i + 1) * w, v0 - ROOF_OVERHANG,
                                                          v1 + ROOF_OVERHANG), 16, round(top, 1), ROOF))
    for slug, (name, _, pu) in PIERS.items():
        out.append((f"pier-{slug}", name, rect(pu - PIER_WIDTH / 2, pu + PIER_WIDTH / 2, PIER_END, v0), 0, 11,
                    PIER_COLOUR))
        for ref, side, gv in gate_layout(slug):
            a, b = sorted((pu + side * PIER_WIDTH / 2, pu + side * (PIER_WIDTH / 2 + BRIDGE_LENGTH)))
            out.append((f"bridge-{ref.lower()}", f"jet bridge {ref}", rect(a, b, gv - BRIDGE_WIDTH / 2,
                                                                         gv + BRIDGE_WIDTH / 2), 4, 6.5, BRIDGE))
    cu, cv, r = TOWER
    out += [("tower-base", "control tower base", rect(cu - r, cu + r, cv - r, cv + r), 0, 12, TOWER_COLOUR),
            ("tower-shaft", "control tower shaft", rect(cu - 5, cu + 5, cv - 5, cv + 5), 12, 66, TOWER_COLOUR),
            ("tower-cab", "control tower cab", octagon(cu, cv, 12.5), 66, 75, CAB),
            ("tower-cap", "control tower cap", octagon(cu, cv, 13.5), 75, 78, CAP)]
    return out


def gate_layout(pier):
    """(ref, side, v) of each gate on a pier, numbered from 0 from the hall outward, left then right."""
    letter = PIERS[pier][1]
    return [(f"{letter}{2 * k + j}", side, gv) for k, gv in enumerate(GATES_V) for j, side in enumerate((-1, 1))]


def _grid(ring):
    return [(round(x * 100000), round(y * 100000)) for x, y in ring]


def _node(rings):
    """Each ring with every other ring's corners that lie on its edges added as corners of its own, so parts that
    share an edge share its corners and never overlap. Worked in whole grid steps, where lying on an edge is exact."""
    grids = [_grid(r) for r in rings]
    corners = {p for g in grids for p in g}
    out = []
    for g in grids:
        ring = []
        for (x0, y0), (x1, y1) in zip(g, g[1:]):
            on = [(x, y) for x, y in corners if (x1 - x0) * (y - y0) == (y1 - y0) * (x - x0)
                  and min(x0, x1) <= x <= max(x0, x1) and min(y0, y1) <= y <= max(y0, y1)
                  and (x, y) not in ((x0, y0), (x1, y1))]
            ring += [(x0, y0)] + sorted(on, key=lambda p: abs(p[0] - x0) + abs(p[1] - y0))
        out.append([[x / 100000, y / 100000] for x, y in ring + [g[-1]]])
    return out


def _outline(rings):
    """The union of the parts' footprints, worked in whole grid steps so that it is exact."""
    from shapely.ops import unary_union
    shape = unary_union([Polygon(_grid(r)) for r in rings]).simplify(0)
    assert shape.geom_type == "Polygon" and not shape.interiors, "the terminal is one piece"
    return _ring([[x / 100000, y / 100000] for x, y in shape.exterior.coords[:-1]])


def terminal():
    parts = terminal_parts()
    parts = [(p[0], p[1], ring, *p[3:]) for p, ring in zip(parts, _node([p[2] for p in parts]))]
    slug = f"{SLUG}-terminal"
    out = [_feature(f"building/{slug}", {"name": NAME, "building": "transportation", "aeroway": "terminal",
                                         "height": max(p[4] for p in parts)},
                    "Polygon", [_outline([p[2] for p in parts])])]
    for part, name, ring, lo, hi, colour in parts:
        props = {"name": f"{NAME} {name}", "building:part": "yes", "height": hi, "building:colour": colour}
        if lo:
            props["min_height"] = lo
        out.append(_feature(f"building-part/{slug}-{part}", props, "Polygon", [ring]))
    for pier, (_, _, pu) in PIERS.items():
        for ref, side, gv in gate_layout(pier):
            out.append(_feature(f"boarding-gate/{SLUG}-{ref.lower()}", {"name": f"{NAME} gate {ref}",
                                                                        "aeroway": "gate", "ref": ref},
                                "Point", ll(pu + side * (PIER_WIDTH / 2 + BRIDGE_LENGTH), gv)))
    out.append(_feature(f"entrance/{slug}-main", {"name": f"{NAME} main entrance", "entrance": "main"},
                        "Point", ll(0, HALL[3] + ROOF_OVERHANG)))
    return out


def site():
    return _feature(f"aerodrome/{SLUG}", {"name": NAME, "aeroway": "aerodrome", "aerodrome:type": "international",
                                          "iata": IATA, "demand:passengers_year": PASSENGERS_YEAR,
                                          "demand:passengers_day": PASSENGERS_DAY},
                    "Polygon", [rect(*SITE)])


# ---------------------------------------------------------------- landside


def _area_m2(ring):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))) / 2 * M_PER_DEG ** 2


def landside():
    out = [_feature("road/airport-way", {"name": ROADS["road/airport-way"][0], "highway": ROADS["road/airport-way"][1]},
                    "LineString", [ll(ROAD_U, KERB_V), JUNCTION]),
           _feature("road/nanosecond-way", {"name": ROADS["road/nanosecond-way"][0],
                                            "highway": ROADS["road/nanosecond-way"][1]},
                    "LineString", [ll(HALL[0], KERB_V), ll(HALL[1], KERB_V)])]
    for letter, (ref, box, entrance) in LOTS.items():
        ring = rect(*box)
        name = f"{NAME} {ref}"
        out.append(_feature(f"parking/{LOT_SLUG}-{letter}", {"name": name, "amenity": "parking", "parking": "surface",
                                                            "access": "customers", "ref": ref,
                                                            "capacity": int(_area_m2(ring) // M2_PER_SPACE) // 10 * 10},
                            "Polygon", [ring]))
        out.append(_feature(f"entrance/{LOT_SLUG}-{letter}", {"name": f"{name} entrance", "entrance": "yes", "ref": ref},
                            "Point", ll(*entrance)))
    return out


# ---------------------------------------------------------------- the new land


def platform():
    """The reclaimed platform: past both runway ends, out to sea beyond the runway, in to the old shore."""
    h = PAD_HALF
    return [ll(-h + 220, -320), ll(h - 220, -320), ll(h, -100), ll(h, 960), ll(-h, 960), ll(-h, -100)]


def new_shore():
    """The new shore from the first to the last vertex of ORIGINAL_SHORE, round the seaward side of the platform."""
    hull = MultiPoint(platform() + ORIGINAL_SHORE).convex_hull
    ring = [list(p) for p in hull.exterior.coords[:-1]]
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) < 0:
        ring.reverse()                   # counterclockwise, as the island's ring runs
    first, last = ORIGINAL_SHORE[0], ORIGINAL_SHORE[-1]
    i = ring.index(first)
    ring = ring[i:] + ring[:i]
    return ring[:ring.index(last) + 1]


def land(island):
    """The island with its new shore, its coastline, and the Airport district, from the island as it stands."""
    old = island["geometry"]["coordinates"][0][:-1]
    i, j = old.index(ORIGINAL_SHORE[0]), old.index(ORIGINAL_SHORE[-1])
    assert i < j, "the shore's stretch does not wrap round the ring's start"
    shore = new_shore()
    ring = old[:i] + shore + old[j + 1:] + [old[0]]
    district = _ring(shore + list(reversed(ORIGINAL_SHORE[1:-1])))
    lp = ll(1000, 700)
    return [{**island, "geometry": {"type": "Polygon", "coordinates": [ring]}},
            _feature(COASTLINE, {"name": island["properties"]["name"], "natural": "coastline"}, "LineString", ring),
            _feature(DISTRICT, {"name": "Airport", "place": "suburb", "landuse": "industrial", "label_point": lp},
                     "Polygon", [district])]


# ---------------------------------------------------------------- the script


def ours(f):
    kind, _, slug = f["id"].partition("/")
    return (slug == SLUG or slug.startswith((f"{SLUG}-", f"{LOT_SLUG}-")) or f["id"] in OTHER_IDS
            or f["id"] in (ISLAND, COASTLINE))


def features(w):
    island = next(f for f in w.map if f["id"] == ISLAND)
    return land(island) + [site()] + airfield() + terminal() + landside()


def facts(feats):
    by = {f["id"]: f for f in feats}
    shore = new_shore()
    added = Polygon(by[DISTRICT]["geometry"]["coordinates"][0])
    (a, b) = by[f"runway/{SLUG}-14-32"]["geometry"]["coordinates"]
    length = math.dist(a, b) * M_PER_DEG
    heading = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360
    return {"new_land_km2": round(added.area * M_PER_DEG ** 2 / 1e6, 2), "new_shore_vertices": len(shore),
            "runway_m": round(length, 1), "runway_heading": round(heading, 2),
            "buildings": sum(f["id"].startswith("building/") for f in feats),
            "parts": sum(f["id"].startswith("building-part/") for f in feats),
            "gates": sum(f["id"].startswith("boarding-gate/") for f in feats),
            "spaces": {f["properties"]["ref"]: f["properties"]["capacity"] for f in feats if f["id"].startswith("parking/")},
            "features": len(feats)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with world/map.geojson, write nothing")
    parser.add_argument("--facts", action="store_true", help="print the airport's numbers, write nothing")
    args = parser.parse_args()
    w = world.load(str(ROOT))
    new = sorted(features(w), key=lambda f: f["id"])
    if args.facts:
        print(json.dumps(facts(new), indent=1))
        return
    current = sorted((f for f in w.map if ours(f)), key=lambda f: f["id"])
    if args.check:
        if geojson.dumps(current) != geojson.dumps(new):
            sys.exit("world/map.geojson does not hold what tools/world/airport.py writes")
        print(f"airport: {len(new)} features match")
        return
    geojson.write(str(ROOT / world.MAP), [f for f in w.map if not ours(f)] + new)
    print(f"airport: wrote {len(new)} features to {world.MAP}")


if __name__ == "__main__":
    main()
