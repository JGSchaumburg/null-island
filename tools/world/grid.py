#!/usr/bin/env python3
"""Carry the downtown street grid out to Radius Road, with four new squares, in the base map.

    python tools/world/grid.py          # rewrites world/map.geojson in canonical form
    python tools/world/grid.py --check  # exits 1 if the committed grid differs

The grid's 34 streets end at its 8th streets, 1.6 km out from City Hall, and Radius Road is at about 2.45 km.
This script fills the band between them (specs/world/streets.md#the-grid-to-the-ring):

- Every grid street is carried on, in a straight line, from the grid's edge to Radius Road at both ends. It
  stays one feature with its own name and class. Meridian Avenue and Equator Street already reach the ring by
  the roads out of downtown, so they are left alone.
- New streets lie on the same 200 m lines further out, the 9th to the 11th, named by the grid's numbering and
  `residential`. A line becomes a street only where it lies more than 100 m inside Radius Road, so no block
  along the ring is a sliver: the 12th lines lie within 50 m of it and are left out.
- A street stops where it meets a park, short of Bearing Yard and its tracks by 10 m, and short of a surface
  rail station by 30 m. Beyond such a stop, the line carries on as a second feature with the same name and a
  slug that adds the side it lies on, such as `grid-x+1-south`.
- The stub rule: no segment and no dead end is shorter than 60 m. A street that would run on less than 60 m
  past its last cross street, to the ring or to a stop, ends at that cross street. So does a dead end that
  would cross a rail line on its way to its stop: no level crossing leads nowhere. Where two streets would meet
  the ring less than 60 m apart, the one with the shorter last block ends at its last cross street. The
  shortest stub goes first, then the next, until none is left.
- Four squares, each two blocks set back 11 m from the streets around them as Jarvus Square is: Graticule
  Park, Scale Bar Square, Isoline Square and Compass Green. The street between a square's two blocks stops at
  the square's edge, so by the stub rule it ends at the cross street on each side.

The script starts from the map with all of this taken off (`without`), so a second run, or a run after a rebase
that changed other roads, writes the same bytes.
"""
import argparse
import re
import sys
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from null_island import geojson, world

ROOT = Path(__file__).resolve().parents[2]
M_PER_DEG = 111_320                  # the distance rule (specs/world/format.md#the-distance-rule)
STEP = 200 / M_PER_DEG               # one block
EDGE = 0.01437                       # the grid's 8th streets (specs/world/base-map.md#the-seed)
OLD = 8                              # the grid ran from the -8th to the 8th street
FURTHEST = 12                        # lines tried beyond the old grid, up to this one
INSIDE_M = 100                       # a line becomes a street only where it lies more than this inside the ring
MIN_M = 60                           # the stub rule: no segment and no dead end shorter than this
YARD_CLEAR_M = 10                    # streets stop this far short of a rail yard and its tracks
STATION_CLEAR_M = 30                 # and this far short of a surface rail station
SQUARE_INSET = 0.0001                # about 11 m from a square to the street centre lines around it, as Jarvus Square
FAR = 0.03                           # beyond the ring on every side
EPS = 1e-9

# slug -> (name, west, south, east, north), the bounds in grid lines (specs/world/base-map.md#named-places)
SQUARES = {
    "graticule-park": ("Graticule Park", -4, 9, -2, 10),
    "scale-bar-square": ("Scale Bar Square", -10, 2, -9, 4),
    "isoline-square": ("Isoline Square", 9, -4, 10, -2),
    "compass-green": ("Compass Green", 4, -10, 6, -9),
}
SIDES = {"x": ("south", "north"), "y": ("west", "east")}
OURS = re.compile(r"^road/grid-([xy])([+-][0-9]+)(?:-(north|south|east|west))?$")


def g(k):
    """The coordinate of the k-th grid line, 200 m apart by the distance rule."""
    return round(k * STEP, 5) + 0.0


def ordinal(n):
    n = abs(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def street_name(axis, k):
    if axis == "x":
        return f"{'East' if k > 0 else 'West'} {ordinal(k)} Avenue"
    return f"{'North' if k > 0 else 'South'} {ordinal(k)} Street"


def slug(axis, k, side=None):
    return f"grid-{axis}{k:+d}" + (f"-{side}" if side else "")


def kind(f):
    return f["id"].partition("/")[0]


# ---------------------------------------------------------------- taking it off


def ours(f):
    """A feature this script writes outright: a street beyond the old grid, a piece past a stop, or a square."""
    m = OURS.match(f["id"])
    if m:
        return abs(int(m[2])) > OLD or m[3] is not None
    return f["id"] in {f"park/{s}" for s in SQUARES}


def old_street(f):
    m = OURS.match(f["id"])
    return bool(m) and abs(int(m[2])) <= OLD and m[3] is None and int(m[2]) != 0


def cut_back(f):
    """An old grid street as it was: only its coordinates on the old grid, from -8th to 8th street."""
    axis = OURS.match(f["id"])[1]
    i = 1 if axis == "x" else 0
    coords = [c for c in f["geometry"]["coordinates"] if abs(c[i]) <= EDGE + EPS]
    return {**f, "geometry": {**f["geometry"], "coordinates": coords}}


def without(features):
    """The map with the grid's band taken off: main's map before this change. Tests use it to measure the change."""
    return [cut_back(f) if old_street(f) else f for f in features if not ours(f)]


# ---------------------------------------------------------------- the band


class Piece:
    """A stretch of one grid line: `lo` and `hi` are positions along it (y for an avenue, x for a street)."""

    def __init__(self, axis, k, lo, hi, side=None, joined=None):
        self.axis, self.k, self.lo, self.hi, self.side = axis, k, lo, hi, side
        self.joined = joined      # for an old street's extension, "lo" or "hi": its own end that meets the old street

    @property
    def v(self):
        return g(self.k)

    def at(self, t):
        return (self.v, t) if self.axis == "x" else (t, self.v)

    def line(self):
        return LineString([self.at(self.lo), self.at(self.hi)])

    @property
    def length_m(self):
        return (self.hi - self.lo) * M_PER_DEG

    def key(self):
        return (slug(self.axis, self.k, self.side), self.lo)


def _obstacles(base, w, squares):
    """Where a street stops: parks (their insides, so a street may run along a park's edge), rail yards and their
    tracks with 10 m to spare, surface rail stations with 30 m."""
    shapes = []
    for f in base:
        k = kind(f)
        geom = f["geometry"]
        if k == "park" or (k == "water" and f["properties"].get("water") == "lake") or k in (
                "stadium", "university", "parking"):
            shapes.append(Polygon(geom["coordinates"][0], geom["coordinates"][1:]).buffer(-0.5 / M_PER_DEG))
        elif k == "depot" and f["properties"].get("depot") in ("train", "subway"):
            shapes.append(Polygon(geom["coordinates"][0]).buffer(YARD_CLEAR_M / M_PER_DEG))
        elif k == "track" and f["properties"].get("tunnel") != "yes":
            shapes.append(LineString(geom["coordinates"]).buffer(YARD_CLEAR_M / M_PER_DEG))
    shapes += [s.buffer(-0.5 / M_PER_DEG) for s in squares.values()]
    rail = {r["id"] for r in w.records("lines") if r.get("mode") == "rail"}
    rail_stations = {r["station"] for r in w.records("line-stations") if r.get("line") in rail}
    for r in w.records("stations"):
        if r["id"] in rail_stations:
            shapes.append(Point(r["lon"], r["lat"]).buffer(STATION_CLEAR_M / M_PER_DEG))
    return unary_union(shapes)


def _square_polygons():
    out = {}
    for s, (_, x0, y0, x1, y1) in SQUARES.items():
        out[s] = box(round(g(x0) + SQUARE_INSET, 5), round(g(y0) + SQUARE_INSET, 5),
                     round(g(x1) - SQUARE_INSET, 5), round(g(y1) - SQUARE_INSET, 5))
    return out


def _spans(geom, axis):
    """The (lo, hi) positions of the line pieces of a geometry along a grid line."""
    i = 1 if axis == "x" else 0
    parts = getattr(geom, "geoms", [geom])
    out = []
    for p in parts:
        if p.is_empty or p.geom_type != "LineString" or p.length * M_PER_DEG < 0.01:
            continue
        a, b = p.coords[0][i], p.coords[-1][i]
        if abs(b - a) * M_PER_DEG >= MIN_M:   # a shorter stretch is all stub: the stub rule would drop it
            out.append((min(a, b), max(a, b)))
    return sorted(out)


def pieces(base, w):
    """Every stretch of the band before the stub rule, and the ring as a polygon."""
    roads = {f["id"]: f for f in base if kind(f) == "road"}
    ring_line = LineString(roads["road/radius-road"]["geometry"]["coordinates"])
    ring = Polygon(ring_line.coords)
    inner = ring.buffer(-INSIDE_M / M_PER_DEG)
    squares = _square_polygons()
    blocked = _obstacles(base, w, squares)
    out = []
    for axis in "xy":
        for k in [*range(-FURTHEST, 0), *range(1, FURTHEST + 1)]:
            v = g(k)
            full = LineString([(v, -FAR), (v, FAR)] if axis == "x" else [(-FAR, v), (FAR, v)]).intersection(ring)
            if full.is_empty or not full.intersects(inner):
                continue   # the line never lies more than 100 m inside the ring
            (lo, hi), = _spans(full, axis)
            if abs(k) <= OLD:
                f = roads[f"road/{slug(axis, k)}"]
                i = 1 if axis == "x" else 0
                old = [c[i] for c in f["geometry"]["coordinates"]]
                if min(old) != -EDGE or max(old) != EDGE:
                    sys.exit(f"{f['id']} does not run from one edge of the grid to the other")
                for end, (a, b) in (("lo", (lo, -EDGE)), ("hi", (EDGE, hi))):
                    if b - a < EPS:
                        continue
                    stretch = Piece(axis, k, a, b).line().difference(blocked)
                    for s0, s1 in _spans(stretch, axis):
                        touches = (end == "lo" and abs(s1 + EDGE) < EPS) or (end == "hi" and abs(s0 - EDGE) < EPS)
                        side = None if touches else SIDES[axis][0 if end == "lo" else 1]
                        # the piece's own end that meets the old street: its hi end at the old street's lo end
                        meets = ("hi" if end == "lo" else "lo") if touches else None
                        out.append(Piece(axis, k, s0, s1, side, meets))
            else:
                spans = _spans(Piece(axis, k, lo, hi).line().difference(blocked), axis)
                # The stretch that crosses the axis keeps the plain slug, or else the one nearest it.
                main = min(spans, key=lambda s: (0 if s[0] <= 0 <= s[1] else min(abs(s[0]), abs(s[1])), s))
                for s in spans:
                    side = None if s == main else SIDES[axis][0 if s[1] <= main[0] else 1]
                    out.append(Piece(axis, k, s[0], s[1], side))
    return out, ring_line, squares


def _crossings(p, others):
    """Positions along a piece where another road meets it, its own ends included where something meets them."""
    line = p.line()
    i = 1 if p.axis == "x" else 0
    found = set()
    for o in others:
        x = line.intersection(o)
        for q in getattr(x, "geoms", [x]):
            if q.is_empty:
                continue
            for c in (q.coords if q.geom_type != "Point" else [q.coords[0]]):
                found.add(round(c[i], 9))
    return sorted(found)


def stub_rule(band, fixed, ring_line, rail):
    """Trim the pieces until no segment and no dead end is shorter than MIN_M, the shortest stub first."""
    min_deg = MIN_M / M_PER_DEG
    while True:
        lines = {id(p): p.line() for p in band}
        worst = None      # (metres, key, piece, new lo or hi, which end)
        ring_ends = []    # (position along the ring, piece, end)
        for p in band:
            xs = _crossings(p, fixed + [lines[id(q)] for q in band if q is not p])
            if p.joined:
                xs = sorted(set(xs) | {p.lo if p.joined == "lo" else p.hi})
            for a, b in zip(xs, xs[1:]):
                if b - a < min_deg - EPS:
                    sys.exit(f"{p.key()[0]} has a block of {(b - a) * M_PER_DEG:.0f} m between two cross streets")
            for end, at in (("lo", p.lo), ("hi", p.hi)):
                if any(abs(x - at) < EPS for x in xs):
                    continue   # this end is at a cross street, or where an extension meets its old street
                near = [x for x in xs if abs(x - at) > EPS]
                last = (min(near) if end == "lo" else max(near)) if near else None
                if last is None:
                    cand = (p.length_m, p.key(), p, None, end)   # it meets no cross street: dropped
                elif abs(at - last) < min_deg - EPS or (
                        Point(p.at(at)).distance(ring_line) * M_PER_DEG >= 1
                        and LineString([p.at(last), p.at(at)]).intersects(rail)):
                    # a stub, or a dead end that would cross a rail line to lead nowhere
                    cand = (abs(at - last) * M_PER_DEG, p.key(), p, last, end)
                else:
                    cand = None
                if cand and (worst is None or cand[:2] < worst[:2]):
                    worst = cand
                pt = Point(p.at(at))
                if pt.distance(ring_line) * M_PER_DEG < 1:
                    ring_ends.append((ring_line.project(pt), p, end, last))
        # Two ends on the ring closer than MIN_M: the piece with the shorter last block gives way.
        ring_pts = sorted([(ring_line.project(Point(c)), None) for c in _ring_meetings(fixed, ring_line)]
                          + [(s, (p, end, last)) for s, p, end, last in ring_ends], key=lambda t: t[0])
        total = ring_line.length
        for j, (s, who) in enumerate(ring_pts):
            s2, who2 = ring_pts[(j + 1) % len(ring_pts)]
            gap = (s2 - s) % total
            if gap >= min_deg - EPS or (who is None and who2 is None):
                continue
            options = []
            for wv in (who, who2):
                if wv is None:
                    continue
                p, end, last = wv
                at = p.lo if end == "lo" else p.hi
                if last is None:
                    options.append((p.length_m, p.key(), p, None, end))
                else:
                    options.append((abs(at - last) * M_PER_DEG, p.key(), p, last, end))
            cand = min(options, key=lambda o: o[:2])
            cand = (gap * M_PER_DEG,) + cand[1:]
            if worst is None or cand[:2] < worst[:2]:
                worst = cand
        if worst is None:
            return band
        _, _, p, last, end = worst
        if last is None:
            band = [q for q in band if q is not p]
        elif end == "lo":
            p.lo = last
        else:
            p.hi = last
        band = [q for q in band if q.hi - q.lo > EPS]


def _ring_meetings(fixed, ring_line):
    """Where the roads that are not the band's meet the ring."""
    out = []
    for o in fixed:
        x = o.intersection(ring_line)
        for q in getattr(x, "geoms", [x]):
            if not q.is_empty and q.geom_type == "Point":
                out.append(q.coords[0])
    return out


def _round_on(p, t, ring_line):
    """The 5-decimal position along a piece for t, nearest the ring when that end lies on it."""
    r = round(t, 5)
    if Point(p.at(t)).distance(ring_line) * M_PER_DEG < 1:
        options = [round(t, 5), round(t + 0.000005, 5), round(t - 0.000005, 5)]
        r = min(options, key=lambda u: (Point(p.at(u)).distance(ring_line), u))
    return r + 0.0


def apply(w):
    """The map of a world with the band, its squares included, drawn in."""
    base = without(w.map)
    band, ring_line, squares = pieces(base, w)
    # The roads that are not the band's, the ring aside: the band's cross streets among them.
    fixed = [LineString(f["geometry"]["coordinates"]) for f in base if kind(f) == "road" and f["id"] != "road/radius-road"]
    rail_lines = {f"line/{r['id']}" for r in w.records("lines") if r.get("mode") == "rail"}
    rail = unary_union([LineString(f["geometry"]["coordinates"]) for f in w.alignments if f["id"] in rail_lines])
    band = stub_rule(band, fixed, ring_line, rail)
    names = [p.key()[0] for p in band if not p.joined]
    if len(names) != len(set(names)):
        sys.exit(f"two stretches would take one slug: {sorted(n for n in names if names.count(n) > 1)}")

    by_id = {f["id"]: f for f in base}
    out = [f for f in base]
    ext = {}
    for p in band:
        lo, hi = _round_on(p, p.lo, ring_line), _round_on(p, p.hi, ring_line)
        if p.joined:
            # A piece that meets its old street at its own hi end carries the old street on at the street's lo end.
            end = "lo" if p.joined == "hi" else "hi"
            ext.setdefault(slug(p.axis, p.k), {})[end] = list(p.at(lo if end == "lo" else hi))
            continue
        ident = f"road/{slug(p.axis, p.k, p.side)}"
        out.append({"type": "Feature", "id": ident,
                    "properties": {"highway": "residential", "id": ident, "name": street_name(p.axis, p.k)},
                    "geometry": {"type": "LineString", "coordinates": [list(p.at(lo)), list(p.at(hi))]}})
    for s, ends in ext.items():
        f = by_id[f"road/{s}"]
        coords = ([ends["lo"]] if "lo" in ends else []) + f["geometry"]["coordinates"] + (
            [ends["hi"]] if "hi" in ends else [])
        out[out.index(f)] = {**f, "geometry": {**f["geometry"], "coordinates": coords}}
    for s, poly in squares.items():
        x0, y0, x1, y1 = poly.bounds
        ident = f"park/{s}"
        ring = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
        out.append({"type": "Feature", "id": ident,
                    "properties": {"id": ident, "leisure": "park", "name": SQUARES[s][0]},
                    "geometry": {"type": "Polygon", "coordinates": [[[c + 0.0 for c in xy] for xy in ring]]}})
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with world/map.geojson, write nothing")
    args = parser.parse_args()
    w = world.load(str(ROOT))
    new = apply(w)
    count = sum(1 for f in new if ours(f) and f["id"].startswith("road/"))
    if args.check:
        if geojson.dumps(new) != geojson.dumps(w.map):
            sys.exit("world/map.geojson does not hold what tools/world/grid.py writes")
        print(f"grid: the band matches, {count} new street features and {len(SQUARES)} squares")
        return
    geojson.write(str(ROOT / world.MAP), new)
    print(f"grid: wrote the band to {world.MAP}")


if __name__ == "__main__":
    main()
