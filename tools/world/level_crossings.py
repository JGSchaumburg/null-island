#!/usr/bin/env python3
"""Write a level crossing wherever a road crosses a surface rail line at grade, into the base map.

    python tools/world/level_crossings.py          # rewrites world/map.geojson in canonical form
    python tools/world/level_crossings.py --check  # exits 1 if the committed level crossings differ

A level crossing is a `level-crossing` point tagged `railway=level_crossing`, as OpenStreetMap tags the node
where a road and a railway cross at grade (specs/world/base-map.md#level-crossings). The rail lines are the
alignments of `rail` lines. The subway runs underground and crosses nothing. A place where a line ends on a road,
as both rail lines do at Origin Terminal, is a terminus and not a crossing, and a place where a bridge carries
the line is not at grade.

Where several roads meet one line within 1 m, as at a street corner, that is one level crossing of all of them.
Its slug is the line's slug and its roads' slugs, sorted by their bytes and joined by hyphens, with `-2`, `-3`
for a second or third crossing of the same line and roads, in the line's coordinate order. Its point is where the
first of those roads meets the line, rounded to 5 decimals, or, where several roads meet it, the 5-decimal point
nearest all their meetings. Its name says which roads and which line.

The script takes every level crossing off and derives them again from the roads and the lines, so it is run after
any change to a road or a rail line, and a second run writes the same bytes.
"""
import argparse
import sys
from pathlib import Path

from shapely.geometry import LineString, Point

from null_island import geojson, world

ROOT = Path(__file__).resolve().parents[2]
M_PER_DEG = 111_320   # the distance rule (specs/world/format.md#the-distance-rule)
MEET_M = 1            # a road and a line meet where they come within this of each other, as two roads do
KIND = "level-crossing"


def crossings(w, features=None):
    """[(line id, [road ids], (lon, lat), metres along the line)] for every place a road crosses a rail line."""
    features = w.map if features is None else features
    rail = {f"line/{r['id']}": r for r in w.records("lines") if r.get("mode") == "rail"}
    roads = sorted((f for f in features if f["id"].startswith("road/")), key=lambda f: f["id"].encode())
    bridges = [LineString(f["geometry"]["coordinates"]) for f in features if f["id"].startswith("bridge/")]
    out = []
    for a in sorted((f for f in w.alignments if f["id"] in rail), key=lambda f: f["id"].encode()):
        line = LineString(a["geometry"]["coordinates"])
        ends = (Point(line.coords[0]), Point(line.coords[-1]))
        meets = []   # (metres along the line, road id, point)
        for f in roads:
            road = LineString(f["geometry"]["coordinates"])
            if road.distance(line) * M_PER_DEG > MEET_M:
                continue
            x = road.intersection(line)
            pts = [q for q in getattr(x, "geoms", [x]) if not q.is_empty and q.geom_type == "Point"]
            for q in pts:
                if min(q.distance(e) for e in ends) * M_PER_DEG <= MEET_M:
                    continue   # the line ends on the road: a terminus
                if any(q.distance(b) * M_PER_DEG <= MEET_M for b in bridges):
                    continue   # carried on a bridge
                meets.append((line.project(q) * M_PER_DEG, f["id"], q))
        meets.sort(key=lambda m: (m[0], m[1].encode()))
        groups = []
        for m in meets:
            if groups and m[0] - groups[-1][-1][0] <= MEET_M:
                groups[-1].append(m)
            else:
                groups.append([m])
        for grp in groups:
            ids = sorted({m[1] for m in grp}, key=str.encode)
            first = next(m for m in grp if m[1] == ids[0])
            # The 5-decimal point nearest all the group's meetings: where one of them is, or halfway between them.
            pts = [m[2] for m in grp]
            mid = Point(sum(p.x for p in pts) / len(pts), sum(p.y for p in pts) / len(pts))
            options = [(round(p.x, 5) + 0.0, round(p.y, 5) + 0.0) for p in [first[2], *pts, mid]]
            best = min(options, key=lambda c: (max(Point(c).distance(p) for p in pts), options.index(c)))
            out.append((a["id"], ids, best, first[0]))
    return out


def features_for(w, features=None):
    rail = {f"line/{r['id']}": r for r in w.records("lines") if r.get("mode") == "rail"}
    names = {f["id"]: f["properties"].get("name", f["id"]) for f in (w.map if features is None else features)}
    out, seen = [], {}
    for line, roads, (lon, lat), _ in crossings(w, features):
        base = "-".join([line.partition("/")[2]] + [r.partition("/")[2] for r in roads])
        seen[base] = seen.get(base, 0) + 1
        slug = base if seen[base] == 1 else f"{base}-{seen[base]}"
        ident = f"{KIND}/{slug}"
        road_names = " and ".join(names[r] for r in roads)
        out.append({"type": "Feature", "id": ident,
                    "properties": {"id": ident, "name": f"{road_names} level crossing of the {rail[line]['name']}",
                                   "railway": "level_crossing"},
                    "geometry": {"type": "Point", "coordinates": [lon, lat]}})
    return out


def without(features):
    return [f for f in features if not f["id"].startswith(f"{KIND}/")]


def apply(w, features=None):
    """The map with its level crossings derived again from its roads and the rail lines."""
    base = without(w.map if features is None else features)
    return base + features_for(w, base)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with world/map.geojson, write nothing")
    args = parser.parse_args()
    w = world.load(str(ROOT))
    new = apply(w)
    count = sum(1 for f in new if f["id"].startswith(f"{KIND}/"))
    if args.check:
        if geojson.dumps(new) != geojson.dumps(w.map):
            sys.exit("world/map.geojson does not hold what tools/world/level_crossings.py writes")
        print(f"level crossings: {count} match")
        return
    geojson.write(str(ROOT / world.MAP), new)
    print(f"level crossings: wrote {count} to {world.MAP}")


if __name__ == "__main__":
    main()
