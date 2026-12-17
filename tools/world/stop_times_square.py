#!/usr/bin/env python3
"""Name Wait For It Way, give North 7th Street its number, and write Stop Times Square, in the base map.

    python tools/world/stop_times_square.py          # rewrites world/map.geojson in canonical form
    python tools/world/stop_times_square.py --check  # exits 1 if the committed features differ

South 7th Street (road/grid-y-7) is named Wait For It Way, the one grid street other than a 1st street that carries
a name while it awaits the owner's decision (specs/world/base-map.md#names-on-the-grid). North 7th Street
(road/grid-y+7) carries its number. Each keeps its id and its line. Stop
Times Square is the block north-west of City Hall station, across Meridian Avenue from Jarvus Square and the
same size, set in about 11 m from the street centre lines.

Wait For It Way crosses the Epsilon Line at grade, so run tools/world/level_crossings.py after this script:
the crossing takes its road's name.

The names and the park are each one line below. A second run writes the same bytes.
"""
import argparse
import sys
from pathlib import Path

from null_island import geojson, world

ROOT = Path(__file__).resolve().parents[2]

NAMES = {"road/grid-y-7": "Wait For It Way", "road/grid-y+7": "North 7th Street"}
PARK = ("park/stop-times-square", "Stop Times Square")
# west, south, east, north in degrees: 0.0001 inside Schrayer Street (lon -0.0018), Equator Street (lat 0),
# Meridian Avenue (lon 0) and Continuous GTFS Way (lat 0.0018). Jarvus Square mirrored across Meridian Avenue.
BOUNDS = (-0.0017, 0.0001, -0.0001, 0.0017)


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
            sys.exit("world/map.geojson does not hold what tools/world/stop_times_square.py writes")
        print("stop times square: the names and the park match")
        return
    geojson.write(str(ROOT / world.MAP), new)
    print(f"stop times square: wrote the names and the park to {world.MAP}")


if __name__ == "__main__":
    main()
