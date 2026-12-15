"""The viewer's provisional buildings (specs/screens/map-viewer.md#buildings).

The base map has only its landmarks and depots as buildings so far. Until it has the rest, the viewer
draws these so the tilted view has something to extrude. They are not part of the world: they are
generated from it in memory, served at /viewer/buildings.geojson, never written to world/ and never in
a feed.

    from null_island import world
    from null_island.viewer import buildings
    text = buildings.provisional(world.load())   # canonical GeoJSON text, the same for the same world

Up to four boxes per 200 m cell of the downtown grid's lattice, set back from the grid's lines. The
lattice is the lines of the grid streets (the roads with ids road/grid-x... and road/grid-y..., a piece
past a park or a yard included), carried on one line at a time until it covers Radius Road. A cell that
holds a base-map building gets none. A box is kept only if it lies on land, inside Radius Road, in one
district, and touches no road, park, lake, rail or bus alignment, venue site, parking area, depot site,
yard track, surface rail station or other box. Heights are whole metres from 9 to 75, taller near City
Hall, picked from a hash of the box id, so City Hall's tower stays more than twice as tall as any box.
"""
import hashlib
import math
import re

import shapely
from shapely.geometry import Point, Polygon, box, shape
from shapely.ops import unary_union

from .. import geojson

M_PER_DEG = 111_320          # the distance rule, specs/world/format.md
SETBACK_DEG = 0.00025        # about 28 m from the street centre line to a box
GAP_DEG = 0.0001             # about 11 m between the boxes of one block
CLEARANCE_M = 8              # boxes keep this far from roads, surface alignments and yard tracks
STATION_CLEARANCE_M = 30     # and this far from a surface rail station
HEIGHT_MIN, HEIGHT_MAX = 9, 75
GRID = re.compile(r"^road/grid-([xy])([+-][0-9]+)(?:-(?:north|south|east|west))?$")
RING = "road/radius-road"


def _metres(g):
    return shapely.transform(g, lambda a: a * M_PER_DEG)


def _unit(ident):
    """A number in [0, 1) from the id, the same on every machine."""
    return int.from_bytes(hashlib.sha256(ident.encode()).digest()[:8], "big") / 2 ** 64


def _height(ident, cx, cy):
    r = math.hypot(cx, cy) * M_PER_DEG
    top = (HEIGHT_MAX - HEIGHT_MIN - 21) * math.exp(-r / 600) + 21
    return min(HEIGHT_MAX, HEIGHT_MIN + round(top * _unit(ident)))


def _cover(lines, lo, hi):
    """The lattice's lines carried on at their spacing until they reach past lo and hi."""
    step = lines[1] - lines[0]
    lines = list(lines)
    while lines[0] > lo:
        lines.insert(0, round(lines[0] - step, 5))
    while lines[-1] < hi:
        lines.append(round(lines[-1] + step, 5))
    return lines


def features(w):
    """The provisional buildings of a world, as GeoJSON features, none on a block with a base-map building."""
    kind = lambda f: f["id"].partition("/")[0]  # noqa: E731
    xs, ys = set(), set()
    for f in w.map:
        m = GRID.match(f["id"])
        if m:
            c = f["geometry"]["coordinates"]
            (xs if m[1] == "x" else ys).add(c[0][0] if m[1] == "x" else c[0][1])
    xs, ys = sorted(xs), sorted(ys)
    if len(xs) < 2 or len(ys) < 2:
        return []
    ring = next((Polygon(f["geometry"]["coordinates"]) for f in w.map if f["id"] == RING), None)
    if ring is not None:
        xs, ys = _cover(xs, ring.bounds[0], ring.bounds[2]), _cover(ys, ring.bounds[1], ring.bounds[3])
        ring = _metres(ring)

    polys = lambda k, **tags: [_metres(shape(f["geometry"])) for f in w.map  # noqa: E731
                               if kind(f) == k and all(f["properties"].get(t) == v for t, v in tags.items())]
    land = unary_union(polys("island")).difference(unary_union(polys("water", water="lake") or [shapely.Polygon()]))
    districts = polys("district")
    blocked = [unary_union(polys("park")), unary_union(polys("water"))]
    blocked += [unary_union(polys(k) or [shapely.Polygon()]) for k in ("stadium", "university", "parking", "depot")]
    lines = [_metres(shape(f["geometry"])) for f in w.map if kind(f) in ("road", "bridge")]
    lines += [_metres(shape(f["geometry"])) for f in w.map if kind(f) == "track" and f["properties"].get("tunnel") != "yes"]
    rail = {r["id"] for r in w.records("lines") if r.get("mode") == "rail"}
    for f in w.alignments:
        k, _, ident = f["id"].partition("/")
        if k == "route" or (k == "line" and ident in rail):
            lines.append(_metres(shape(f["geometry"])))
    blocked.append(unary_union(lines).buffer(CLEARANCE_M))
    stations = {r["station"] for r in w.records("line-stations") if r.get("line") in rail}
    blocked += [_metres(Point(r["lon"], r["lat"])).buffer(STATION_CLEARANCE_M)
                for r in w.records("stations") if r.get("id") in stations]
    blocked = unary_union([b for b in blocked if not b.is_empty])
    built = unary_union(polys("building") + polys("building-part") or [shapely.Polygon()])

    out = []
    for col, (x0, x1) in enumerate(zip(xs, xs[1:])):
        for row, (y0, y1) in enumerate(zip(ys, ys[1:])):
            bx0, by0, bx1, by1 = x0 + SETBACK_DEG, y0 + SETBACK_DEG, x1 - SETBACK_DEG, y1 - SETBACK_DEG
            if bx1 <= bx0 or by1 <= by0:
                continue
            if _metres(box(x0, y0, x1, y1)).intersection(built).area > 0:
                continue
            mx, my = (bx0 + bx1) / 2, (by0 + by1) / 2
            lots = ((bx0, by0, mx - GAP_DEG / 2, my - GAP_DEG / 2), (mx + GAP_DEG / 2, by0, bx1, my - GAP_DEG / 2),
                    (bx0, my + GAP_DEG / 2, mx - GAP_DEG / 2, by1), (mx + GAP_DEG / 2, my + GAP_DEG / 2, bx1, by1))
            for n, lot in enumerate(lots, 1):
                a, b, c, d = (round(v, 5) for v in lot)
                g = _metres(box(a, b, c, d))
                if not land.covers(g) or not any(dg.covers(g) for dg in districts) or g.intersects(blocked):
                    continue
                if ring is not None and not ring.covers(g):
                    continue
                ident = f"building/provisional-{col}-{row}-{n}"
                out.append({"type": "Feature", "id": ident,
                            "properties": {"id": ident, "building": "yes", "provisional": True,
                                           "height": _height(ident, (a + c) / 2, (b + d) / 2)},
                            "geometry": {"type": "Polygon",
                                         "coordinates": [[[a, b], [c, b], [c, d], [a, d], [a, b]]]}})
    return out


def provisional(w):
    """The provisional buildings as canonical GeoJSON text (specs/world/format.md)."""
    return geojson.dumps(features(w))
