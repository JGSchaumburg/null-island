#!/usr/bin/env python3
"""Write the roads that join the downtown grid to the rest of the island into the base map.

    python tools/world/roads.py          # rewrites world/map.geojson in canonical form
    python tools/world/roads.py --check  # exits 1 if the committed roads differ

The downtown grid ends at its 8th streets, 1.6 km out from City Hall. The ring, Radius Road, is at about
2.45 km. Four primary roads start at the ring and run out to Shore Road: Equator Street East and West and
Meridian Avenue North and South. Northeast Boulevard starts at the ring on the diagonal and runs to Headway
Heights. Each of the five is carried in to the grid's edge (specs/world/streets.md#roads-out-of-downtown):

- Equator Street East from Radius Road west to East 8th Avenue, where Equator Street ends.
- Equator Street West from Radius Road east to West 8th Avenue, where Equator Street ends.
- Meridian Avenue North from Radius Road south to North 8th Street, where Meridian Avenue ends.
- Meridian Avenue South from Radius Road north to South 8th Street, where Meridian Avenue ends.
- Northeast Boulevard from Radius Road south-west to the grid's north-east corner.

A street is one feature from end to end (specs/world/base-map.md#rules-per-kind), so each extension is the
same road feature with one more point at its start: the point on the grid's edge. Its name and its class,
primary, are the road's own. Nothing else of the road moves. The script keeps a road's coordinates from its
point on the ring onward as they are, so a road that someone else extends further out is left alone, and a
second run writes the same bytes.
"""
import argparse
import sys
from pathlib import Path

from null_island import geojson, world

ROOT = Path(__file__).resolve().parents[2]
EDGE = 0.01437   # the grid's 8th streets, 1.6 km out (specs/world/base-map.md#the-seed)

# road slug -> (the point on the grid's edge it now starts from, its point on Radius Road)
LINKS = {
    "equator-street-east": ((EDGE, 0), (0.02201, 0)),
    "equator-street-west": ((-EDGE, 0), (-0.02201, 0)),
    "meridian-avenue-north": ((0, EDGE), (0, 0.02201)),
    "meridian-avenue-south": ((0, -EDGE), (0, -0.02201)),
    "northeast-boulevard": ((EDGE, EDGE), (0.01556, 0.01556)),
}


def _from_ring(f):
    """The road's coordinates from its point on Radius Road onward."""
    slug = f["id"].partition("/")[2]
    ring = list(LINKS[slug][1])
    coords = f["geometry"]["coordinates"]
    if ring not in coords:
        sys.exit(f"{f['id']} does not pass through its point on Radius Road, {ring}")
    return coords[coords.index(ring):]


def ours(f):
    return f["id"].partition("/")[2] in LINKS and f["id"].startswith("road/")


def extended(f):
    """The road with its extension to the grid's edge."""
    slug = f["id"].partition("/")[2]
    out = {**f, "geometry": {**f["geometry"], "coordinates": [list(LINKS[slug][0])] + _from_ring(f)}}
    return out


def without(f):
    """The road as it was before the extension: from Radius Road outward. Tests use it to measure the change."""
    return {**f, "geometry": {**f["geometry"], "coordinates": _from_ring(f)}}


def apply(features, fn=extended):
    return [fn(f) if ours(f) else f for f in features]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with world/map.geojson, write nothing")
    args = parser.parse_args()
    w = world.load(str(ROOT))
    found = sorted(f["id"] for f in w.map if ours(f))
    if found != sorted(f"road/{s}" for s in LINKS):
        sys.exit(f"world/map.geojson lacks some of the roads: {found}")
    new = apply(w.map)
    if args.check:
        if geojson.dumps(new) != geojson.dumps(w.map):
            sys.exit("world/map.geojson does not hold what tools/world/roads.py writes")
        print(f"roads: {len(LINKS)} roads match")
        return
    geojson.write(str(ROOT / world.MAP), new)
    print(f"roads: wrote {len(LINKS)} roads to {world.MAP}")


if __name__ == "__main__":
    main()
