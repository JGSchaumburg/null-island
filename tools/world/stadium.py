#!/usr/bin/env python3
"""Write the stadium into the base map: its site, its bowl drawn in parts, its pitch, plaza, gates and parking.

    python tools/world/stadium.py          # rewrites world/map.geojson in canonical form
    python tools/world/stadium.py --check  # exits 1 if the committed features differ

The stadium (specs/world/base-map.md#stadiums) stands on open land in Eastport, in the corner between
Equator Street East and Radius Road, beside Easting station. Its bowl is a rounded rectangle, long side
east to west along Equator Street East. Three tiers step up and out from the open centre: a lower tier,
a middle tier and an upper tier. A roof canopy floats over each of the four stands. The four corners
are open, and each holds a low gate building that stands a little proud of the bowl. Each gate has an
entrance on its outer face. A paved plaza rings the bowl and reaches out to the street corner at
Easting station. The pitch lies open to the sky in the middle.

Three surface parking lots (specs/world/base-map.md#parking) lie on the open land east and south of the
stadium, away from Easting station and gate A, so the walk from transit stays the short one. Lot A and
Lot C face Equator Street East, Lot B faces Radius Road. Each has one vehicle entrance on its road, where
the driveway meets the street. The aisles are not in the map: a lot is not part of the street model.

Every size is a whole number of 0.00001 degree units (about 1.1 m), so the coordinates are exact at
5 decimals. Curves are sampled at whole degrees of one shared parameter, so parts that meet share
their corners exactly and never overlap.
"""
import argparse
import math
import sys
from pathlib import Path

from null_island import geojson, world

ROOT = Path(__file__).resolve().parents[2]

# Rename the stadium here, then run this script. Ids do not change.
NAME = "Nil-Nil Stadium"

SLUG = "eastport-stadium"
LOT_SLUG = "eastport-lot"  # a lot lies outside the stadium's site, so its slug does not begin with SLUG (rule M13)
CAPACITY = 32000
NEAREST_STATION = "station/easting"
SPORT = "soccer"

CENTRE = (2347, -143)     # the bowl's centre, in units of 0.00001 degree: lon 0.02347, lat -0.00143
OPEN = (60, 43)           # half-axes of the open centre, the bowl's inner edge
POWER = 4                 # the superellipse exponent: 2 is an ellipse, higher is squarer
PITCH = (47, 31)          # half the pitch: 105 by 69 m
APRON = 30                # the plaza's depth around the bowl
FORECOURT = (2213, -12)   # the plaza's corner at Equator Street East and Radius Road, by Easting station

# Rings out from the open centre, as distances from the inner edge.
LOWER, MIDDLE, UPPER, GATE = (0, 24), (24, 42), (42, 60), (24, 66)
ROOF = (20, 60)
BREAKS = sorted({*LOWER, *MIDDLE, *UPPER, *GATE})

# Parking: one space per four seats, at about 30 m² a space with its share of the aisles.
SEATS_PER_SPACE = 4
M2_PER_SPACE = 30
M_PER_DEG = 111_320       # the distance rule, specs/world/format.md
# Radius Road runs straight between these two points beside the stadium, and Equator Street East along
# latitude 0. Lots stand back ROAD_GAP units from them.
RADIUS_ROAD = ((2201, 0), (2033, -842))
ROAD_GAP = 20


def _radius_road_x(y):
    """Where Radius Road is at latitude y, in units, beside the stadium."""
    (x0, y0), (x1, y1) = RADIUS_ROAD
    return x0 + (x1 - x0) * (y - y0) / (y1 - y0)


# Each lot: its corners in units, and where its entrance meets its road.
LOTS = {
    "a": ([(2525, -ROAD_GAP), (2525, -290), (2760, -290), (2760, -ROAD_GAP)], (2640, 0)),
    "b": ([(round(_radius_road_x(-305)) + ROAD_GAP, -305), (round(_radius_road_x(-520)) + ROAD_GAP, -520),
           (2450, -520), (2450, -305)], (_radius_road_x(-412), -412)),
    "c": ([(2800, -ROAD_GAP), (2800, -290), (3040, -290), (3040, -ROAD_GAP)], (2920, 0)),
}

# The stands run from gate to gate, as ranges of the curve parameter in degrees: 0 is east, 90 north.
STANDS = {"north": (45, 135), "west": (135, 225), "south": (225, 315), "east": (315, 405)}
GATES = {"a": 135, "b": 45, "c": 315, "d": 225}   # A faces Easting station, then clockwise
GATE_HALF = 7             # half a gate's width in degrees
ROOF_INSET = 6            # each roof stops this many degrees short of its gates

SEATS = "#3f7f8c"         # the tiers: a muted teal
UPPER_SEATS = "#5b97a2"
ROOF_COLOUR = "#eceeea"   # the canopies: an off-white membrane
GATE_COLOUR = "#7d6f63"   # the gates: a warm dark grey

# (min_height, height) of each tier, the north stand being the main stand.
HEIGHTS = {"lower": (0, 12), "middle": (0, 24), "upper": (0, 36), "roof": (40, 46), "gate": (0, 14)}
MAIN = {"upper": (0, 40), "roof": (44, 50)}


def _deg(units):
    return round(units / 100000, 5)


def _close(points):
    """A closed counterclockwise ring in degrees from (x, y) points in units."""
    out = []
    for x, y in points:
        p = [_deg(x), _deg(y)]
        if not out or out[-1] != p:
            out.append(p)
    if out[0] == out[-1]:
        out.pop()
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(out, out[1:] + out[:1]))
    if area < 0:
        out.reverse()
    return out + [out[0]]


def _at(d, t):
    """The point at parameter t degrees on the curve d units out from the bowl's inner edge, in units."""
    r = math.radians(t)
    c, s = math.cos(r), math.sin(r)
    e = 2 / POWER
    x = (OPEN[0] + d) * math.copysign(abs(c) ** e, c)
    y = (OPEN[1] + d) * math.copysign(abs(s) ** e, s)
    return (CENTRE[0] + round(x), CENTRE[1] + round(y))


def _band(d0, d1, t0, t1):
    """The ring segment between curves d0 and d1, from t0 to t1 degrees, as a closed ring.

    Its ends pass through every ring between d0 and d1, so a part that meets it end to end across
    several rings shares those corners and the two never overlap."""
    ts = range(t0, t1 + 1)
    between = sorted(d for d in BREAKS if d0 < d < d1)
    return _close([_at(d0, t) for t in ts] + [_at(d, t1) for d in between]
                  + [_at(d1, t) for t in reversed(ts)] + [_at(d, t0) for d in reversed(between)])


def parts():
    """(slug, ring, min_height, height, colour) for every part of the bowl."""
    out = []
    for side, (t0, t1) in STANDS.items():
        h = {**HEIGHTS, **(MAIN if side == "north" else {})}
        a, b = t0 + GATE_HALF, t1 - GATE_HALF          # the lower tier runs on past the gates' inner ends
        out.append((f"lower-{side}", _band(*LOWER, t0, t1), *h["lower"], SEATS))
        out.append((f"middle-{side}", _band(*MIDDLE, a, b), *h["middle"], SEATS))
        out.append((f"upper-{side}", _band(*UPPER, a, b), *h["upper"], UPPER_SEATS))
        out.append((f"roof-{side}", _band(*ROOF, a + ROOF_INSET, b - ROOF_INSET), *h["roof"], ROOF_COLOUR))
    for gate, t in GATES.items():
        out.append((f"gate-{gate}", _band(*GATE, t - GATE_HALF, t + GATE_HALF), *HEIGHTS["gate"], GATE_COLOUR))
    return out


def _outline():
    """The building's outline: the bowl's outer edge with the gates standing out, and the open centre."""
    outer = []
    for t in range(0, 360):
        near = [g for g in GATES.values() if abs((t - g + 180) % 360 - 180) <= GATE_HALF]
        if near and abs((t - near[0] + 180) % 360 - 180) == GATE_HALF:
            g = near[0]
            # Step out to the gate's face at its first edge and back at its second.
            if (t - g + 180) % 360 - 180 < 0:
                outer += [_at(UPPER[1], t), _at(GATE[1], t)]
            else:
                outer += [_at(GATE[1], t), _at(UPPER[1], t)]
        else:
            outer.append(_at(GATE[1] if near else UPPER[1], t))
    hole = _close([_at(LOWER[0], t) for t in range(0, 360)])
    return [_close(outer), list(reversed(hole))]


def _entrance(gate):
    return [_deg(c) for c in _at(GATE[1], GATES[gate])]


def _plaza_outer():
    """The plaza's outer edge: the convex hull of the bowl's curve APRON units out and the forecourt."""
    from shapely.geometry import MultiPoint
    pts = [_at(UPPER[1] + APRON, t) for t in range(0, 360)] + [FORECOURT]
    hull = MultiPoint(pts).convex_hull
    return _close([(round(x), round(y)) for x, y in hull.exterior.coords[:-1]])


def _pitch():
    x, y = CENTRE
    a, b = PITCH
    return _close([(x - a, y - b), (x + a, y - b), (x + a, y + b), (x - a, y + b)])


def _area_m2(ring):
    """A ring's area in square metres by the distance rule, from its coordinates in degrees."""
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))) / 2 * M_PER_DEG ** 2


def lots():
    """(letter, ring in degrees, capacity, entrance in degrees) for every lot. A lot holds one space per
    M2_PER_SPACE square metres, rounded down to ten."""
    out = []
    for letter, (corners, (ex, ey)) in LOTS.items():
        ring = _close(corners)
        out.append((letter, ring, int(_area_m2(ring) // M2_PER_SPACE) // 10 * 10, [_deg(ex), _deg(ey)]))
    return out


def _feature(ident, props, gtype, coordinates):
    return {"type": "Feature", "id": ident, "properties": {"id": ident, **props},
            "geometry": {"type": gtype, "coordinates": coordinates}}


def features():
    """The site, the outline, the parts, the pitch, the plaza, the entrances and the lots, as base map features."""
    ps = parts()
    out = []
    for slug, ring, lo, hi, colour in ps:
        props = {"name": f"{NAME} {slug.replace('-', ' ')}", "building:part": "yes", "height": hi,
                 "building:colour": colour}
        if lo:
            props["min_height"] = lo
        out.append(_feature(f"building-part/{SLUG}-{slug}", props, "Polygon", [ring]))
    outline = _outline()
    out.append(_feature(f"building/{SLUG}", {"name": NAME, "building": "stadium",
                                            "height": max(hi for _, _, _, hi, _ in ps)}, "Polygon", outline))
    plaza = _plaza_outer()
    out.append(_feature(f"stadium/{SLUG}", {"name": NAME, "leisure": "stadium", "capacity": CAPACITY,
                                           "nearest_station": NEAREST_STATION}, "Polygon", [plaza]))
    out.append(_feature(f"plaza/{SLUG}", {"name": f"{NAME} plaza", "highway": "pedestrian", "area": "yes"},
                        "Polygon", [plaza, list(reversed(outline[0]))]))
    out.append(_feature(f"pitch/{SLUG}", {"name": f"{NAME} pitch", "leisure": "pitch", "sport": SPORT},
                        "Polygon", [_pitch()]))
    for gate in GATES:
        out.append(_feature(f"entrance/{SLUG}-gate-{gate}", {"name": f"{NAME} gate {gate.upper()}",
                                                            "entrance": "main", "ref": gate.upper()},
                            "Point", _entrance(gate)))
    for letter, ring, capacity, entrance in lots():
        lot = f"{LOT_SLUG}-{letter}"
        name = f"{NAME} Lot {letter.upper()}"
        out.append(_feature(f"parking/{lot}", {"name": name, "amenity": "parking", "parking": "surface",
                                               "access": "customers", "capacity": capacity,
                                               "ref": f"Lot {letter.upper()}"}, "Polygon", [ring]))
        out.append(_feature(f"entrance/{lot}", {"name": f"{name} entrance", "entrance": "yes",
                                                "ref": f"Lot {letter.upper()}"}, "Point", entrance))
    return out


def ours(f):
    kind, _, slug = f["id"].partition("/")
    return slug == SLUG or slug.startswith((f"{SLUG}-", f"{LOT_SLUG}-"))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with world/map.geojson, write nothing")
    args = parser.parse_args()
    w = world.load(str(ROOT))
    current = sorted((f for f in w.map if ours(f)), key=lambda f: f["id"])
    new = sorted(features(), key=lambda f: f["id"])
    if args.check:
        if geojson.dumps(current) != geojson.dumps(new):
            sys.exit("world/map.geojson does not hold what tools/world/stadium.py writes")
        print(f"stadium: {len(new)} features match")
        return
    geojson.write(str(ROOT / world.MAP), [f for f in w.map if not ours(f)] + new)
    print(f"stadium: wrote {len(new)} features to {world.MAP}")


if __name__ == "__main__":
    main()
