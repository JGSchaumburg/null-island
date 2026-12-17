#!/usr/bin/env python3
"""Write Maeve's Crossing, a causeway across Zero Lake from Radius Road to Shore Road, in the base map.

    python tools/world/maeves_crossing.py          # rewrites world/map.geojson in canonical form
    python tools/world/maeves_crossing.py --check  # exits 1 if the committed feature differs

Maeve's Crossing is a street off the numbered grid (specs/world/streets.md#streets-off-the-grid): one straight
line, west to east, along latitude -0.01556. Its west end is Radius Road's south-east corner, a vertex of the ring,
and its east end is on Shore Road, so it meets each in a T. Between them it crosses Zero Lake on a causeway, tagged
as OpenStreetMap tags a road raised on an embankment across water: `embankment=yes`. It is `secondary`, a link
between two primary roads, as the four 4th streets are links of the grid.

It crosses no rail line, so tools/world/level_crossings.py adds nothing for it. The street is one line below, and a
second run writes the same bytes.
"""
import argparse
import sys
from pathlib import Path

from null_island import geojson, world

ROOT = Path(__file__).resolve().parents[2]

STREET = ("road/maeves-crossing", "Maeve's Crossing", "secondary")
# lat, then west and east ends in degrees: Radius Road's vertex at (0.01556, -0.01556), and the 5-decimal point on
# Shore Road's line at that latitude, 0.02944 (the line passes about 0.3 m away, within the 1 m meeting).
STREET_LINE = (-0.01556, 0.01556, 0.02944)


def street():
    y, x0, x1 = STREET_LINE
    return {"type": "Feature", "id": STREET[0],
            "properties": {"embankment": "yes", "highway": STREET[2], "id": STREET[0], "name": STREET[1]},
            "geometry": {"type": "LineString", "coordinates": [[x0, y], [x1, y]]}}


def without(features):
    """The map with Maeve's Crossing taken off: its roads before the causeway came. Tests that count the street
    model use it."""
    return [f for f in features if f["id"] != STREET[0]]


def apply(features):
    """The map with the causeway written, whatever was there before."""
    return without(features) + [street()]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with world/map.geojson, write nothing")
    args = parser.parse_args()
    w = world.load(str(ROOT))
    new = apply(w.map)
    if args.check:
        if geojson.dumps(new) != geojson.dumps(w.map):
            sys.exit("world/map.geojson does not hold what tools/world/maeves_crossing.py writes")
        print("maeve's crossing: the causeway matches")
        return
    geojson.write(str(ROOT / world.MAP), new)
    print(f"maeve's crossing: wrote the causeway to {world.MAP}")


if __name__ == "__main__":
    main()
