#!/usr/bin/env python3
"""Write the university into the base map: its site, its buildings, the library in parts, greens, pitch, walks and gates.

    python tools/world/university.py          # rewrites world/map.geojson in canonical form
    python tools/world/university.py --check  # exits 1 if the committed features differ

The university (specs/world/base-map.md#universities) stands at Northing, west of Meridian Avenue North,
with Polaris Park behind it and its main gate facing Northing station at the end of the Vermilion Line.

The campus is six cells, three along its front and two deep, like six city blocks, with footpaths
between them. The front row holds the quad between two academic cells. The back row holds the
residence halls around a court, the library behind the quad, and the field with the sports centre.
The main gate is a pair of low pavilions at the quad's front. A side gate opens on the campus's
south side, towards Almanac.

The library is the campus's landmark, drawn in parts: a portico, a reading room, a book-stack wing,
a drum and a stepped dome with a lantern, 64 m to the lantern's top, on the quad's axis facing the
main gate.

Everything is laid out in a frame of whole units of 0.00001 degree (about 1.1 m), front edge at v = 0,
then turned a quarter turn to face east and moved to the site, so coordinates stay exact at 5
decimals and every face stays parallel to the streets.

Every feature this script writes has a slug that is SLUG or begins with SLUG and a hyphen. A run
removes every such feature from the map and writes the campus again, so running it twice changes
nothing.
"""
import argparse
import math
import sys
from pathlib import Path

from null_island import geojson, world

ROOT = Path(__file__).resolve().parents[2]

# Rename the university or its library here, then run this script. Ids do not change.
NAME = "University of Origin and Destination"
SHORT_NAME = "UOD"
LIBRARY = "The Legend"

SLUG = "northing-university"
NEAREST_STATION = "station/northing"
STUDENTS, STAFF, BEDS = 16000, 3500, 2500

# Where the frame's (0, 0) lands, in units: lon -0.00030, lat 0.02575. The front faces east.
ORIGIN = (-30, 2575)
US = [0, 200, 400, 600]      # the walks' centre lines across the campus
VS = [0, 200, 400]           # the walks' centre lines from front to back
SETBACK = 10                 # from a walk's centre line to a cell
ROWS = [["academic-a", "quad", "academic-b"], ["housing", "library", "field"]]
SIDE_GATE = ("academic-a", "left")   # the cell and the side of it the side gate opens on

BRICK, SAND, STONE, GLASS, SLATE = "#b0715a", "#c9b38c", "#d6cdb8", "#8fa3ad", "#8a8f96"
HOUSING, PAVILION, SPORT = "#c4906c", "#9c7f66", "#a7b3a0"
LIB_STONE, LIB_STACKS, DOME, LANTERN = "#e3d8bd", "#cbbd9c", "#5f9483", "#efe9d8"


def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _circle(cx, cy, r, n=32):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


class Cell:
    """A cell's interior in the frame, with fractions of its size as coordinates."""

    def __init__(self, x0, y0, x1, y1):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1

    def x(self, f):
        return round(self.x0 + f * (self.x1 - self.x0))

    def y(self, f):
        return round(self.y0 + f * (self.y1 - self.y0))

    def r(self, fx0, fy0, fx1, fy1):
        return _rect(self.x(fx0), self.y(fy0), self.x(fx1), self.y(fy1))

    @property
    def size(self):
        return min(self.x1 - self.x0, self.y1 - self.y0)


# Each fill returns items (kind, key, name, rings, tags, parts) in the frame. parts is a list of
# (part key, ring, min_height, height, colour) for a building drawn in parts.

def _quad(c):
    out = [
        ("building", "founders-hall", "Founders Hall", [c.r(0, .14, .2, .9)], {"building": "university", "height": 22, "building:colour": SAND}, None),
        ("building", "projection-hall", "Projection Hall", [c.r(.8, .14, 1, .48)], {"building": "university", "height": 18, "building:colour": BRICK}, None),
        ("building", "scale-hall", "Scale Hall", [c.r(.8, .56, 1, .9)], {"building": "university", "height": 27, "building:colour": STONE}, None),
        ("building", "gate-south", "Main Gate south pavilion", [c.r(.3, 0, .43, .08)], {"building": "gatehouse", "height": 9, "building:colour": PAVILION}, None),
        ("building", "gate-north", "Main Gate north pavilion", [c.r(.57, 0, .7, .08)], {"building": "gatehouse", "height": 9, "building:colour": PAVILION}, None),
    ]
    # The quad: one lawn, with its walks and the round plaza at its centre cut out as one hole.
    gx0, gx1, gy0, gy1 = c.x(.26), c.x(.74), c.y(.14), c.y(1)
    hole = _plus_hole(c.x(.5), c.y(.57), 4, gx0 + 3, gy0 + 3, gx1 - 3, gy1 - 3, round(.09 * c.size))
    out.append(("park", "quad", "The Quad", [_rect(gx0, gy0, gx1, gy1), hole], {"leisure": "park"}, None))
    return out


def _plus_hole(mx, my, w, x0, y0, x1, y1, r):
    """A plus of walks w units wide from (x0..x1, y0..y1), crossing at (mx, my) in a round plaza of radius r."""
    from shapely.geometry import Polygon, box
    from shapely.ops import unary_union
    g = unary_union([box(mx - w, y0, mx + w, y1), box(x0, my - w, x1, my + w), Polygon(_circle(mx, my, r))])
    return [(round(x), round(y)) for x, y in g.exterior.coords[:-1]]


def _library(c):
    """The landmark, on the quad's axis, its portico facing the main gate at v = 0."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    mx = c.x(.5)
    portico = _rect(c.x(.36), c.y(0), c.x(.64), c.y(.08))
    hall = _rect(c.x(.18), c.y(.08), c.x(.82), c.y(.52))
    stacks = _rect(c.x(.3), c.y(.52), c.x(.7), c.y(.78))
    dy = (c.y(.08) + c.y(.52)) / 2
    s = c.size
    parts = [
        ("portico", portico, 0, 15, LIB_STONE),
        ("reading-room", hall, 0, 20, LIB_STONE),
        ("stacks", stacks, 0, 26, LIB_STACKS),
        ("drum", _circle(mx, dy, .16 * s), 20, 34, LIB_STONE),
        ("dome-1", _circle(mx, dy, .15 * s), 34, 41, DOME),
        ("dome-2", _circle(mx, dy, .125 * s), 41, 47, DOME),
        ("dome-3", _circle(mx, dy, .09 * s), 47, 52, DOME),
        ("dome-4", _circle(mx, dy, .05 * s), 52, 55, DOME),
        ("lantern", _circle(mx, dy, .025 * s, 16), 55, 64, LANTERN),
    ]
    outline = unary_union([Polygon(portico), Polygon(hall), Polygon(stacks)])
    ring = [(round(x), round(y)) for x, y in outline.exterior.coords[:-1]]
    return [
        ("building", "library", LIBRARY, [ring], {"building": "library", "height": 64}, parts),
        ("building", "isobar-theatre", "Isobar Lecture Theatre", [c.r(0, .64, .2, 1)], {"building": "university", "height": 14, "building:colour": BRICK}, None),
        ("building", "contour-theatre", "Contour Lecture Theatre", [c.r(.8, .64, 1, 1)], {"building": "university", "height": 16, "building:colour": SAND}, None),
    ]


def _academic_a(c):
    court = [c.r(.06, .06, .62, .62), list(reversed(c.r(.2, .2, .48, .48)))]
    return [
        ("building", "atlas-building", "Atlas Building", court, {"building": "university", "height": 18, "building:colour": BRICK}, None),
        ("building", "bearing-tower", "Bearing Tower", [c.r(.72, .08, .96, .4)], {"building": "university", "height": 44, "building:colour": GLASS}, None),
        ("building", "student-commons", "Student Commons", [c.r(.06, .74, .96, .94)], {"building": "university", "height": 13, "building:colour": SLATE}, None),
    ]


def _academic_b(c):
    ell = [(c.x(.06), c.y(.06)), (c.x(.92), c.y(.06)), (c.x(.92), c.y(.3)), (c.x(.32), c.y(.3)),
           (c.x(.32), c.y(.92)), (c.x(.06), c.y(.92))]
    return [
        ("building", "survey-hall", "Survey Hall", [ell], {"building": "university", "height": 24, "building:colour": STONE}, None),
        ("building", "triangulation-labs", "Triangulation Labs", [c.r(.44, .42, .94, .7)], {"building": "university", "height": 20, "building:colour": GLASS}, None),
        ("building", "compass-studios", "Compass Studios", [c.r(.44, .8, .94, .94)], {"building": "university", "height": 11, "building:colour": SAND}, None),
    ]


def _housing(c):
    return [
        ("building", "longitude-house", "Longitude House", [c.r(.04, .82, .96, .96)], {"building": "dormitory", "height": 24, "building:colour": HOUSING}, None),
        ("building", "latitude-house", "Latitude House", [c.r(.04, .12, .17, .7)], {"building": "dormitory", "height": 18, "building:colour": HOUSING}, None),
        ("building", "parallel-house", "Parallel House", [c.r(.83, .12, .96, .7)], {"building": "dormitory", "height": 18, "building:colour": HOUSING}, None),
        ("building", "tropic-house", "Tropic House", [c.r(.27, .02, .46, .26)], {"building": "dormitory", "height": 15, "building:colour": HOUSING}, None),
        ("building", "equinox-house", "Equinox House", [c.r(.54, .02, .73, .26)], {"building": "dormitory", "height": 15, "building:colour": HOUSING}, None),
        ("park", "residence-court", "Residence Court", [c.r(.25, .36, .75, .72)], {"leisure": "park"}, None),
    ]


def _field(c):
    return [
        ("park", "fields", "University Fields", [c.r(.06, .06, .94, .74)], {"leisure": "park"}, None),
        ("building", "sports-centre", "Sports Centre", [c.r(.14, .82, .86, .98)], {"building": "sports_centre", "height": 14, "building:colour": SPORT}, None),
    ]


FILLS = {"quad": _quad, "library": _library, "academic-a": _academic_a, "academic-b": _academic_b,
         "housing": _housing, "field": _field}


def _place(p):
    """A frame point (u, v) on the map, in units: a quarter turn so the front faces east, then moved."""
    u, v = p
    return ORIGIN[0] - v, ORIGIN[1] + u


def _deg(units):
    return round(units / 100000, 5)


def _close(points):
    """A closed counterclockwise ring in degrees from (x, y) points in units."""
    out = []
    for x, y in points:
        p = [_deg(round(x)), _deg(round(y))]
        if not out or out[-1] != p:
            out.append(p)
    if out[0] == out[-1]:
        out.pop()
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(out, out[1:] + out[:1]))
    if area < 0:
        out.reverse()
    return out + [out[0]]


def _polygon(rings):
    outer = _close([_place(p) for p in rings[0]])
    holes = [list(reversed(_close([_place(p) for p in h]))) for h in rings[1:]]
    return [outer] + holes


def _line(points):
    return [[_deg(x), _deg(y)] for x, y in map(_place, points)]


def _feature(ident, props, gtype, coordinates):
    return {"type": "Feature", "id": ident, "properties": {"id": ident, **props},
            "geometry": {"type": gtype, "coordinates": coordinates}}


def cells():
    """Each cell's role: its interior in the frame."""
    out = {}
    for j, row in enumerate(ROWS):
        for i, role in enumerate(row):
            out[role] = Cell(US[i] + SETBACK, VS[j] + SETBACK, US[i + 1] - SETBACK, VS[j + 1] - SETBACK)
    return out


def _gates(built):
    """(key, name, frame point) of each entrance: one at each main gate pavilion's inner face, then the side gate."""
    from shapely.geometry import Point, Polygon
    from shapely.ops import nearest_points
    q = cells()["quad"]
    gates = [("main-south", "Main Gate", "main", (q.x(.43), q.y(.04))),
             ("main-north", "Main Gate", "main", (q.x(.57), q.y(.04)))]
    role, side = SIDE_GATE
    c = cells()[role]
    aim = {"front": ((c.x0 + c.x1) / 2, c.y0 - 50), "left": (c.x0 - 50, (c.y0 + c.y1) / 2),
           "right": (c.x1 + 50, (c.y0 + c.y1) / 2), "back": ((c.x0 + c.x1) / 2, c.y1 + 50)}[side]
    best = min((Polygon(rings[0]) for r, kind, rings in built if r == role and kind == "building"),
               key=lambda g: g.distance(Point(aim)))
    p = nearest_points(best.exterior, Point(aim))[0]
    gates.append(("side", "Side Gate", "yes", (round(p.x), round(p.y))))
    return gates


def _walks():
    """(key, name, frame points) of the footpaths: the walks between the cells, the main walk from the gate
    to the library, and the cross walk over the quad."""
    q = cells()["quad"]
    across = ["South Walk", "Founders Walk", "Scale Walk", "North Walk"]      # front to back, south to north
    deep = ["Front Walk", "Middle Walk", "Back Walk"]                         # along the front, east to west
    out = [(n.lower().replace(" ", "-"), n, [(u, VS[0]), (u, VS[-1])]) for n, u in zip(across, US)]
    out += [(n.lower().replace(" ", "-"), n, [(US[0], v), (US[-1], v)]) for n, v in zip(deep, VS)]
    out.append(("main-walk", "Main Walk", [(q.x(.5), VS[0]), (q.x(.5), q.y(1))]))
    out.append(("cross-walk", "Cross Walk", [(q.x(.26), q.y(.57)), (q.x(.74), q.y(.57))]))
    return out


def features():
    """The site, the buildings and parts, the greens, the pitch, the footpaths and the gates."""
    out, built = [], []
    for role, c in cells().items():
        for kind, key, name, rings, props, parts in FILLS[role](c):
            built.append((role, kind, rings))
            out.append(_feature(f"{kind}/{SLUG}-{key}", {"name": name, **props}, "Polygon", _polygon(rings)))
            for pkey, ring, lo, hi, colour in parts or []:
                pp = {"name": f"{name} {pkey.replace('-', ' ')}", "building:part": "yes", "height": hi,
                      "building:colour": colour}
                if lo:
                    pp["min_height"] = lo
                out.append(_feature(f"building-part/{SLUG}-{key}-{pkey}", pp, "Polygon", _polygon([ring])))
    for key, name, entrance, p in _gates(built):
        x, y = _place(p)
        out.append(_feature(f"entrance/{SLUG}-gate-{key}", {"name": f"{NAME} {name}", "entrance": entrance},
                            "Point", [_deg(x), _deg(y)]))
    site = _rect(US[0] - SETBACK, VS[0] - SETBACK, US[-1] + SETBACK, VS[-1] + SETBACK)
    out.append(_feature(f"university/{SLUG}", {
        "name": NAME, "short_name": SHORT_NAME, "amenity": "university", "nearest_station": NEAREST_STATION,
        "demand:students": STUDENTS, "demand:staff": STAFF, "demand:beds": BEDS}, "Polygon", _polygon([site])))
    for key, name, points in _walks():
        out.append(_feature(f"footway/{SLUG}-{key}", {"name": name, "highway": "footway"}, "LineString", _line(points)))
    f = cells()["field"]
    cx, cy = (f.x(.06) + f.x(.94)) // 2, (f.y(.06) + f.y(.74)) // 2
    a, b = 47, 31   # half a 105 by 69 m pitch
    if f.x(.94) - f.x(.06) < 2 * a + 4:
        a, b = b, a
    out.append(_feature(f"pitch/{SLUG}", {"name": "Conditionally Required Field", "leisure": "pitch", "sport": "soccer"},
                        "Polygon", _polygon([_rect(cx - a, cy - b, cx + a, cy + b)])))
    return out


def ours(f):
    kind, _, slug = f["id"].partition("/")
    return slug == SLUG or slug.startswith(f"{SLUG}-")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with world/map.geojson, write nothing")
    args = parser.parse_args()
    w = world.load(str(ROOT))
    current = sorted((f for f in w.map if ours(f)), key=lambda f: f["id"])
    new = sorted(features(), key=lambda f: f["id"])
    if args.check:
        if geojson.dumps(current) != geojson.dumps(new):
            sys.exit("world/map.geojson does not hold what tools/world/university.py writes")
        print(f"university: {len(new)} features match")
        return
    geojson.write(str(ROOT / world.MAP), [f for f in w.map if not ours(f)] + new)
    print(f"university: wrote {len(new)} features to {world.MAP}")


if __name__ == "__main__":
    main()
