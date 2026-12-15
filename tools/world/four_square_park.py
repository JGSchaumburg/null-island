#!/usr/bin/env python3
"""Name Wylie Way and Schrayer Street, and write Four Square Park at their crossing, in the base map.

    python tools/world/four_square_park.py          # rewrites world/map.geojson in canonical form
    python tools/world/four_square_park.py --check  # exits 1 if the committed features differ

Two old grid streets take names (specs/world/base-map.md#named-places): West 1st Avenue becomes Wylie Way and
North 5th Street becomes Schrayer Street. Each keeps its id and its line. They cross one block west and one
block north of North Meridian station. Four Square Park is a pocket park on the south-east corner of the
crossing: the north-west quarter of the block whose far corner is the station, set in about 11 m from the two
streets as Jarvus Square is. Its other two sides face the rest of the block.

The names and the park are each one line below. A second run writes the same bytes.
"""
import argparse
import sys
from pathlib import Path

from null_island import geojson, world

ROOT = Path(__file__).resolve().parents[2]

NAMES = {"road/grid-x-1": "Wylie Way", "road/grid-y+5": "Schrayer Street"}
PARK = ("park/four-square-park", "Four Square Park")
# west, south, east, north in degrees: from 0.0001 inside Wylie Way (lon -0.0018) to the block's middle
# (lon -0.0009), and from the block's middle (lat 0.00808) to 0.0001 inside Schrayer Street (lat 0.00898).
BOUNDS = (-0.0017, 0.00808, -0.0009, 0.00888)


def park():
    x0, y0, x1, y1 = BOUNDS
    ring = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
    return {"type": "Feature", "id": PARK[0],
            "properties": {"id": PARK[0], "leisure": "park", "name": PARK[1]},
            "geometry": {"type": "Polygon", "coordinates": [ring]}}


def apply(features):
    """The map with the two names set and the park written, whatever was there before."""
    out = []
    for f in features:
        if f["id"] == PARK[0]:
            continue
        if f["id"] in NAMES:
            f = {**f, "properties": {**f["properties"], "name": NAMES[f["id"]]}}
        out.append(f)
    missing = set(NAMES) - {f["id"] for f in out}
    if missing:
        sys.exit(f"no such street: {sorted(missing)}")
    return out + [park()]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with world/map.geojson, write nothing")
    args = parser.parse_args()
    w = world.load(str(ROOT))
    new = apply(w.map)
    if args.check:
        if geojson.dumps(new) != geojson.dumps(w.map):
            sys.exit("world/map.geojson does not hold what tools/world/four_square_park.py writes")
        print("four square park: the names and the park match")
        return
    geojson.write(str(ROOT / world.MAP), new)
    print(f"four square park: wrote the names and the park to {world.MAP}")


if __name__ == "__main__":
    main()
