#!/usr/bin/env python3
"""Write Four Square Park, Schrayer Street on its west side and Wylie Way on its east, in the base map.

    python tools/world/four_square_park.py          # rewrites world/map.geojson in canonical form
    python tools/world/four_square_park.py --check  # exits 1 if the committed features differ

Grid streets keep their numbers, except the four 1st streets, which are named (specs/world/base-map.md#names-on-the-grid).
West 1st Avenue (road/grid-x-1) is Schrayer Street, and North 5th Street (road/grid-y+5) carries its number. Each
keeps its id and its line. Four Square Park is a pocket park in the corner of the two: the north-west quarter of
the block whose far corner is North Meridian station, set in about 11 m from the two streets as Jarvus Square is.
Wylie Way is a street of its own off the numbered grid: one block, North 4th Street to North 5th Street, along the
park's east side and set the same 11 m from it.

Schrayer Street crosses the Epsilon Line at grade, so run tools/world/level_crossings.py after this script: the
crossing takes its road's name.

The names, the park and the street are each one line below. A second run writes the same bytes.
"""
import argparse
import sys
from pathlib import Path

from null_island import geojson, world

ROOT = Path(__file__).resolve().parents[2]

NAMES = {"road/grid-x-1": "Schrayer Street", "road/grid-y+5": "North 5th Street"}
PARK = ("park/four-square-park", "Four Square Park")
# west, south, east, north in degrees: from 0.0001 inside Schrayer Street (lon -0.0018) to the block's middle
# (lon -0.0009), and from the block's middle (lat 0.00808) to 0.0001 inside North 5th Street (lat 0.00898).
BOUNDS = (-0.0017, 0.00808, -0.0009, 0.00888)
STREET = ("road/wylie-way", "Wylie Way", "residential")
# lon, then south and north ends in degrees: 0.0001 east of the park, from North 4th Street (lat 0.00719) to
# North 5th Street (lat 0.00898), so it ends on each and meets them in a T.
STREET_LINE = (-0.0008, 0.00719, 0.00898)


def park():
    x0, y0, x1, y1 = BOUNDS
    ring = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
    return {"type": "Feature", "id": PARK[0],
            "properties": {"id": PARK[0], "leisure": "park", "name": PARK[1]},
            "geometry": {"type": "Polygon", "coordinates": [ring]}}


def street():
    x, y0, y1 = STREET_LINE
    return {"type": "Feature", "id": STREET[0],
            "properties": {"highway": STREET[2], "id": STREET[0], "name": STREET[1]},
            "geometry": {"type": "LineString", "coordinates": [[x, y0], [x, y1]]}}


def without(features):
    """The map with Wylie Way taken off: its roads before the street came. Tests that count the street model use it."""
    return [f for f in features if f["id"] != STREET[0]]


def apply(features):
    """The map with the two names set and the park and the street written, whatever was there before."""
    out = []
    for f in features:
        if f["id"] in (PARK[0], STREET[0]):
            continue
        if f["id"] in NAMES:
            f = {**f, "properties": {**f["properties"], "name": NAMES[f["id"]]}}
        out.append(f)
    missing = set(NAMES) - {f["id"] for f in out}
    if missing:
        sys.exit(f"no such street: {sorted(missing)}")
    return out + [park(), street()]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with world/map.geojson, write nothing")
    args = parser.parse_args()
    w = world.load(str(ROOT))
    new = apply(w.map)
    if args.check:
        if geojson.dumps(new) != geojson.dumps(w.map):
            sys.exit("world/map.geojson does not hold what tools/world/four_square_park.py writes")
        print("four square park: the names, the park and the street match")
        return
    geojson.write(str(ROOT / world.MAP), new)
    print(f"four square park: wrote the names, the park and the street to {world.MAP}")


if __name__ == "__main__":
    main()
