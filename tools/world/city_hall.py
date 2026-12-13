#!/usr/bin/env python3
"""Write Null Island City Hall into the base map: its outline and the parts it is drawn in.

    python tools/world/city_hall.py          # rewrites world/map.geojson in canonical form
    python tools/world/city_hall.py --check  # exits 1 if the committed features differ

A courtyard block with a clock tower (specs/world/base-map.md#named-places). The block is 178 m
square, on the block southeast of City Hall station, set in about 11 m from the street centre lines
like Jarvus Square. Four wings ring an open courtyard. Four corner pavilions stand a little taller,
each with a stepped roof. The east, south and west sides have an entrance pavilion over a portal into
the courtyard. The north side's entrance pavilion, facing Jarvus Square across Equator Street, carries
the tower: a square shaft, a narrower clock stage, an octagonal upper stage, a drum, a dome and a
finial. Parts that stack meet at exactly the same height and never share ground at the same height
(rule M8), so no two faces fight.

Every size is a whole number of 0.00001 degree units (about 1.1 m), so the coordinates are exact at
5 decimals. Round stages are polygons whose corners are rounded to that grid.
"""
import argparse
import math
import sys
from pathlib import Path

from null_island import geojson, world

ROOT = Path(__file__).resolve().parents[2]

CENTRE = (90, -90)        # the block's centre, in units of 0.00001 degree: lon 0.0009, lat -0.0009
OUTER = 80                # half the block: its outer walls stand 0.0001 degree in from the streets
COURT = 40                # half the courtyard
WING_FACE = 77            # wings stand 3 units behind the pavilions' street faces
PORTAL = 15               # half the width of an entrance pavilion
PASSAGE = 5               # half the width of the portal through it

STONE = "#e8d8b4"         # the block: a warm pale stone
TOWER = "#d9c08c"         # the tower's upper stages: a deeper stone
ROOF = "#66717a"          # the pavilions' roofs: a dark slate
CAP = "#6f9c8f"           # the dome: a muted blue-green
FINIAL = "#55796f"

WING_H, PAVILION_H, PIER_H, ENTRANCE_H = 32, 38, 14, 42
ROOF_STEPS = ((5, 38, 44, ROOF), (11, 44, 49, ROOF))   # (inset, min_height, height, colour): two roof steps


def _deg(units):
    return round(units / 100000, 5)


def _ring(points):
    """A closed counterclockwise ring in degrees from (x, y) offsets in units from the centre."""
    out = []
    for x, y in points:
        p = [_deg(CENTRE[0] + x), _deg(CENTRE[1] + y)]
        if not out or out[-1] != p:
            out.append(p)
    if out[0] == out[-1]:
        out.pop()
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(out, out[1:] + out[:1]))
    if area < 0:
        out.reverse()
    return out + [out[0]]


def _rect(x0, y0, x1, y1):
    return _ring([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def _round(cx, cy, r, sides):
    """A regular polygon with flat sides facing the axes, its corners on the unit grid."""
    step = 2 * math.pi / sides
    return _ring([(round(cx + r * math.cos(step * (i + 0.5))), round(cy + r * math.sin(step * (i + 0.5))))
                  for i in range(sides)])


def _turn(points, side):
    """Rotate offsets drawn for the south side to another side of the block."""
    return [{"south": (x, y), "east": (-y, x), "north": (-x, -y), "west": (y, -x)}[side] for x, y in points]


def _side_rect(side, x0, y0, x1, y1):
    return _ring(_turn([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], side))


def parts():
    """(slug, ring, min_height, height, colour) for every part, the tower last."""
    out = []
    for side in ("south", "east", "north", "west"):
        corner = {"south": "southwest", "east": "southeast", "north": "northeast", "west": "northwest"}[side]
        # Each side as if it were the south side: the street is at y = -OUTER, the courtyard at -COURT.
        out.append((f"{corner}-pavilion", _side_rect(side, -OUTER, -OUTER, -COURT, -COURT), 0, PAVILION_H, STONE))
        for step, (inset, lo, hi, colour) in enumerate(ROOF_STEPS, 1):
            out.append((f"{corner}-roof-{step}", _side_rect(side, -OUTER + inset, -OUTER + inset,
                                                             -COURT - inset, -COURT - inset), lo, hi, colour))
        out.append((f"{side}-wing-1", _side_rect(side, -COURT, -WING_FACE, -PORTAL, -COURT), 0, WING_H, STONE))
        out.append((f"{side}-wing-2", _side_rect(side, PORTAL, -WING_FACE, COURT, -COURT), 0, WING_H, STONE))
        out.append((f"{side}-pier-1", _side_rect(side, -PORTAL, -OUTER, -PASSAGE, -COURT), 0, PIER_H, STONE))
        out.append((f"{side}-pier-2", _side_rect(side, PASSAGE, -OUTER, PORTAL, -COURT), 0, PIER_H, STONE))
        out.append((f"{side}-entrance", _side_rect(side, -PORTAL, -OUTER, PORTAL, -COURT), PIER_H, ENTRANCE_H, STONE))
        if side != "north":
            inset = ROOF_STEPS[0][0]
            out.append((f"{side}-entrance-roof", _side_rect(side, -PORTAL + inset, -OUTER + inset, PORTAL - inset,
                                                             -COURT - inset), ENTRANCE_H, ENTRANCE_H + 5, ROOF))
    # The tower, on the north entrance pavilion, its shaft flush with the street face.
    shaft = 13
    cy = OUTER - shaft
    out += [
        ("tower-shaft", _rect(-shaft, OUTER - 2 * shaft, shaft, OUTER), ENTRANCE_H, 86, STONE),
        ("tower-clock", _rect(-11, cy - 11, 11, cy + 11), 86, 104, TOWER),
        ("tower-upper", _round(0, cy, 9, 8), 104, 122, TOWER),
        ("tower-drum", _round(0, cy, 7, 16), 122, 134, TOWER),
        ("tower-dome", _round(0, cy, 5, 16), 134, 144, CAP),
        ("tower-lantern", _round(0, cy, 3, 8), 144, 150, CAP),
        ("tower-finial", _rect(-1, cy - 1, 1, cy + 1), 150, 158, FINIAL),
    ]
    return out


def features():
    """The outline and the parts, as base map features."""
    from shapely.geometry import Polygon, mapping
    from shapely.ops import unary_union

    ps = parts()
    out = []
    for slug, ring, lo, hi, colour in ps:
        ident = f"building-part/city-hall-{slug}"
        props = {"id": ident, "name": f"Null Island City Hall {slug.replace('-', ' ')}",
                 "building:part": "yes", "height": hi, "building:colour": colour}
        if lo:
            props["min_height"] = lo
        out.append({"type": "Feature", "id": ident, "properties": props,
                    "geometry": {"type": "Polygon", "coordinates": [ring]}})
    shape = unary_union([Polygon(r) for _, r, _, _, _ in ps]).simplify(0)
    rings = mapping(shape.normalize())["coordinates"]
    rings = [_ring([(round(x * 100000) - CENTRE[0], round(y * 100000) - CENTRE[1]) for x, y in r[:-1]])
             for r in rings]
    rings = [rings[0]] + [list(reversed(r)) for r in rings[1:]]   # holes clockwise
    out.append({"type": "Feature", "id": "building/city-hall",
                "properties": {"id": "building/city-hall", "name": "Null Island City Hall", "building": "townhall",
                               "height": max(hi for _, _, _, hi, _ in ps)},
                "geometry": {"type": "Polygon", "coordinates": rings}})
    return out


def _ours(f):
    return f["id"] == "building/city-hall" or f["id"].startswith("building-part/city-hall-")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with world/map.geojson, write nothing")
    args = parser.parse_args()
    w = world.load(str(ROOT))
    current = sorted((f for f in w.map if _ours(f)), key=lambda f: f["id"])
    new = sorted(features(), key=lambda f: f["id"])
    if args.check:
        if geojson.dumps(current) != geojson.dumps(new):
            sys.exit("world/map.geojson does not hold what tools/world/city_hall.py writes")
        print(f"city hall: {len(new)} features match")
        return
    geojson.write(str(ROOT / world.MAP), [f for f in w.map if not _ours(f)] + new)
    print(f"city hall: wrote {len(new)} features to {world.MAP}")


if __name__ == "__main__":
    main()
